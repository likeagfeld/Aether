#!/usr/bin/env python3
"""aether_service.py -- runs the Aether Online helper (sbhelper.py, beside this file: Rudger's switchboard helper, unmodified,
at the commit Aether pins) as a service, and keeps it current.

  python3 aether_service.py run [-- helper arguments]   what the service runs (systemd, launchd, a Scheduled Task)
  python3 aether_service.py add-dial-code CONFIG         add the [server:7926] block to a netlink_config.ini
  python3 aether_service.py remove-dial-code CONFIG [--backup]   our blocks out again (the file as it was before)
  python3 aether_service.py ensure-routes CONFIG [--old] [--backup] [--dry-run] [--status FILE] [--restart-if-idle]
                                                         our routes in place (a DreamPi's routes service runs it at
                                                         boot and whenever netlink.py rewrites the file, its timer
                                                         every 15 minutes); prints helper=ours|shared|refuse, port=N,
                                                         then what it does. --status: the last check and the last
                                                         route put back, as JSON; --restart-if-idle: DreamPi is
                                                         restarted when a route was put back and no call is up
  python3 aether_service.py status [--dir DIR]           what the Card Manager's setup shows, as JSON

run starts the helper, starts it again if it stops, and every 15 minutes checks for a new helper: by default the channel's (below); with update_source "aether", it reads Aether's switchboard pin on GitHub
(online/switchboard.json: its "helper" names the version, SHA-256 and URL of switchboard's helper at the pinned commit,
the helper Aether carries as online/helper/sbhelper.py). A new sbhelper.py is downloaded, checked against
that SHA-256, and swapped in (the old one kept as sbhelper.py.prev); the
helper is restarted only while its status file (sbhelper_status.json) says idle, never in a call or a game. A new
helper that stops, or says nothing for HEALTH_S seconds, is rolled back (and why is logged), and that release is not
tried again. Each check is written to aether_service_status.json.

On Windows, where the Card Manager runs its own copy of eaudunord's NetLink tunnel beside this service (<root>\\tunnel
beside <root>\\helper), the same check also follows eaudunord's Netlink main (TunnelUpdater): checked files, swapped
only while the helper is idle, used from the tunnel's next start (a running tunnel is never restarted for it), and
rolled back when the tunnel does not come up on them.

Where updates come from (run --source, else the one word in update_source beside this file, else "channel"):
  channel The default. The channel file (online/channel.json on Aether's main, CHANNEL_URL; kept beside this file as
          channel.json, the built-in DEFAULT_CHANNEL when neither can be read) names a branch of likeagfeld/Aether and
          the helper's path there. A new file is used only when its git blob SHA matches the one GitHub's API gives
          for that commit, it compiles (py_compile), and it passes a self-test: started alone in a temporary folder on
          spare loopback ports, it must say idle within SELFTEST_S seconds.
  aether  the helper at Aether's switchboard pin (above).
  r11     was Rudger's switchboard repository, archived: read as channel, and update_source rewritten to say so.
Python 3.5+, stdlib only.
"""
import argparse
import hashlib
import json
import logging
import logging.handlers
import os
import py_compile
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

MANIFEST_URL = "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/switchboard.json"   # its "helper"
HELPER = "sbhelper.py"
STATUS_FILE = "sbhelper_status.json"     # written by sbhelper.py beside its state file
REFUSED = "sbhelper.refused"             # the SHA-256 of a release that was rolled back
SERVICE_STATUS = "aether_service_status.json"    # the last update check (the Card Manager's setup reads it)
ROUTES_STATUS = "routes_status.json"     # ensure-routes --status: the last check, the last route put back
ROOT_ROUTES_STATUS = "/var/lib/aether-online/" + ROUTES_STATUS   # a DreamPi's root jobs write it (install.sh's ROOTSTATE)
SOURCE_FILE = "update_source"            # one word beside this file: channel (default), r11 or aether
SOURCES = ("channel", "aether", "r11")
# the default (the user, 2026-12-14): R11's main, through incompatible(), so a helper fix reaches every install without
# an Aether release; "aether" (Aether's pin) only when an update_source file says so
DEFAULT_SOURCE = "channel"              # 2026-12-15, the merge: the channel's branch of Aether (r11 and aether opt-ins)
# R11's switchboard helper on his main branch: the r11 source, ahead of Aether's pin
R11_REPO = "R11/switchboard"
R11_BRANCH = "main"
R11_HELPER_PATH = "helper/sbhelper.py"
GITHUB_API = "https://api.github.com/repos/"
GITHUB_RAW = "https://raw.githubusercontent.com/"
# the channel: which branch of Aether the helper (and the Card Manager's feed) is read from, and its path there
AETHER_REPO = "likeagfeld/Aether"
CHANNEL_URL = GITHUB_RAW + AETHER_REPO + "/main/online/channel.json"
CHANNEL_FILE = "channel.json"            # the last channel that read, beside this file
DEFAULT_CHANNEL = {"format": 1, "branch": "AO", "feed": "online/aether/games.json", "patches": "online/aether/patches/",
                   "helper": "online/helper/sbhelper.py", "games": "online/games.json"}     # online/channel.json
# eaudunord's Netlink tunnel, the Card Manager's own copy on Windows (TunnelUpdater; OwnTunnel.cs installs it)
TUNNEL_REPO = "eaudunord/Netlink"
TUNNEL_BRANCH = "main"
TUNNEL_FILES = ("netlink.py", "tunnel.py", "modemClass.py", "dial-tone.wav")    # OwnTunnel.FileNames
TUNNEL_COMMIT = "INSTALLED_COMMIT"
TUNNEL_PENDING = "AETHER_PENDING"        # ours -> the Card Manager: new files, not run yet (its next start is a trial)
TUNNEL_FAILED = "AETHER_FAILED"          # the Card Manager -> ours: the tunnel on new files did not come up (why)
TUNNEL_REFUSED = "AETHER_REFUSED"        # the four blob SHAs of tunnel files rolled back (not tried again)
SELFTEST_S = 20
# What a helper must still serve before it replaces the running one (the r11 source: users' helpers follow R11's main,
# and a change there must never break the Aether build on their cards): Aether's Saturn protocol version (online/sbc.h
# SB_VERSION), the helper version with rooms, and AETHER_COMPAT, the number R11's helper is asked to carry (#20) and
# bump on any change Aether has to follow (protocol, HELLO, match ids, the ctl/companion API, the delay table)
AETHER_SATURN_VERSION = 5
AETHER_HELPER_MIN = 7
AETHER_COMPAT = 1
CHECK_S = 900
HEALTH_S = 30
BACKOFF_S = 5
TICK_S = 2
HELPER_ARGS = ["--host", "127.0.0.1", "--port", "20011", "--udp-port", "20011", "--room", "-1",
               "--web-port", "7926", "--web-host", "auto",   # the companion page: a home-network address only
               "--keep-line", "60"]                          # the call held across a launch and a return (no redial)
CODE, PORT = "7926", 20011              # one household helper shared with Rudger's switchboard (Issue 5): his number, port
OLD_CODE = "199469"                     # Aether's number before; discs made then still dial it (repointed, kept)
NAME = "Aether Online"
BLOCK_FMT = "\n[server:%s]\nname = " + NAME + "\nhost = 127.0.0.1\nport = %d\nhandler = transparent\n"
BLOCK = BLOCK_FMT % (CODE, PORT)

log = logging.getLogger("aether")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def parse_manifest(raw):
    """{"version", "sha256", "url"}, or a switchboard pin whose "helper" is that; anything else is refused (ValueError)."""
    try:
        m = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError("manifest is not JSON: %s" % e)
    if isinstance(m, dict) and isinstance(m.get("helper"), dict):
        m = m["helper"]
    if not isinstance(m, dict) or "version" not in m:
        raise ValueError("manifest has no version")
    if not re.fullmatch(r"[0-9a-f]{64}", str(m.get("sha256", ""))):
        raise ValueError("manifest sha256 is not 64 lower-case hex digits")
    if not str(m.get("url", "")).startswith("https://"):
        raise ValueError("manifest url is not https")
    return {"version": m["version"], "sha256": m["sha256"], "url": m["url"]}


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "aether-sbhelper-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def read_file(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def write_file(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


class Updater:
    def __init__(self, folder, manifest_url=MANIFEST_URL, fetch=fetch):
        self.dir, self.url, self.fetch = folder, manifest_url, fetch
        self.path = os.path.join(folder, HELPER)

    def check(self, busy):
        """'swapped' when a new helper is in place (the caller restarts it), else why not."""
        try:
            m = parse_manifest(self.fetch(self.url))
        except (OSError, ValueError) as e:
            log.info("update: no manifest from %s (%s)", self.url, e)
            return "no manifest"
        if m["sha256"] == sha256(read_file(self.path) or b""):
            return "current"
        refused = read_file(os.path.join(self.dir, REFUSED))
        if refused and refused.decode("ascii", "replace").strip() == m["sha256"]:
            return "refused before"
        if busy():
            log.info("update: version %s waits: the helper is in a call or a game", m["version"])
            return "busy"
        try:
            data = self.fetch(m["url"])
        except OSError as e:
            log.info("update: download of %s failed (%s)", m["url"], e)
            return "download failed"
        if sha256(data) != m["sha256"]:
            log.warning("update: %s does not match the manifest's SHA-256: not used", m["url"])
            return "sha mismatch"
        return self.swap(data, m["version"])

    def swap(self, data, version):
        old = read_file(self.path)
        if old is not None:
            write_file(self.path + ".prev", old)
        write_file(self.path, data)
        log.info("update: sbhelper.py version %s in place (the previous one is sbhelper.py.prev)", version)
        return "swapped"

    def rollback(self, why="it did not come up"):
        prev = read_file(self.path + ".prev")
        if prev is None:
            log.warning("update: the new helper failed (%s) and there is no sbhelper.py.prev to go back to", why)
            return False
        bad = read_file(self.path) or b""
        write_file(os.path.join(self.dir, REFUSED), sha256(bad).encode() + b"\n")
        write_file(self.path, prev)
        log.warning("update: the new helper failed (%s): sbhelper.py rolled back", why)
        return True

    def refused(self, data):
        r = read_file(os.path.join(self.dir, REFUSED))
        return bool(r) and r.decode("ascii", "replace").strip() == sha256(data)


def _int_const(data, name):
    m = re.search(rb"(?m)^" + name.encode() + rb" = (\d+)\b", data)
    return int(m.group(1)) if m else None


def incompatible(data):
    """Why this helper would not serve the Aether build on the card (None: it does): MIN_SATURN_VERSION above Aether's,
    LOBBY_SATURN_VERSION above it (the lobby Aether speaks), VERSION below AETHER_HELPER_MIN or missing, or an
    AETHER_COMPAT that is not ours (none yet: the versions decide)."""
    v = _int_const(data, "VERSION")
    if v is None or v < AETHER_HELPER_MIN:
        return "VERSION %s, Aether needs %d or later" % (v, AETHER_HELPER_MIN)
    lo = _int_const(data, "MIN_SATURN_VERSION")
    if lo is not None and lo > AETHER_SATURN_VERSION:
        return "MIN_SATURN_VERSION %d is above Aether's %d" % (lo, AETHER_SATURN_VERSION)
    lobby = _int_const(data, "LOBBY_SATURN_VERSION")
    if lobby is not None and lobby > AETHER_SATURN_VERSION:
        return "LOBBY_SATURN_VERSION %d is above Aether's %d" % (lobby, AETHER_SATURN_VERSION)
    c = _int_const(data, "AETHER_COMPAT")
    if c is not None and c != AETHER_COMPAT:
        return "AETHER_COMPAT %d, this Aether is %d" % (c, AETHER_COMPAT)
    return None


def git_blob_sha(data):
    """git's object id of a file (GitHub's contents API calls it sha): sha1 of b"blob <length>\\0" + its bytes."""
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def compiles(data):
    """None when the bytes compile as Python, else why not."""
    d = tempfile.mkdtemp(prefix="aether-compile-")
    try:
        p = os.path.join(d, HELPER)
        write_file(p, data)
        py_compile.compile(p, cfile=os.path.join(d, "x.pyc"), doraise=True)
        return None
    except py_compile.PyCompileError as e:
        lines = str(e.msg).strip().splitlines()
        return lines[-1] if lines else "it does not compile"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def self_test(data, timeout=SELFTEST_S, popen=None, clock=time.time, sleep=time.sleep):
    """None when the helper, started alone in a temporary folder on spare loopback ports (no lobby, no companion page,
    no games), says idle in its status file within `timeout` seconds; else why not. The running helper is not touched
    (never a connection to its port: the dial code's handler is transparent, so that would look like a call)."""
    d = tempfile.mkdtemp(prefix="aether-selftest-")
    child = None
    try:
        p = os.path.join(d, HELPER)
        write_file(p, data)
        cmd = [sys.executable, "-u", p, "--host", "127.0.0.1", "--port", "0", "--udp-host", "127.0.0.1",
               "--udp-port", "0", "--web-port", "0", "--lobby", "off", "--lobby-return", "off",
               "--lan-addr", "127.0.0.1", "--stun", "127.0.0.1:9", "--matchmaker", "http://127.0.0.1:9/",
               "--player-file", os.path.join(d, "netlink_player.txt"), "--state-file", os.path.join(d, "state.json"),
               "--games", d, "--mister-cmd", os.path.join(d, "no-mister"), "--mgl-dir", d]
        child = (popen or (lambda c, cwd: spawn(c, cwd, log=False)))(cmd, d)
        until = clock() + timeout
        st_path = os.path.join(d, STATUS_FILE)
        while True:
            st = read_json(st_path)
            if st and st.get("state") == "idle":
                return None
            code = child.poll()
            if code is not None:
                return "the self-test helper stopped (exit %s)" % code
            if clock() >= until:
                return "the self-test helper said nothing for %d s" % timeout
            sleep(0.2)
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        shutil.rmtree(d, ignore_errors=True)


class R11Updater(Updater):
    """R11's helper from his repository's main branch, verified before it is used: the file's git blob SHA must match
    the commit's (GitHub's API), it must compile, and it must pass self_test."""

    def __init__(self, folder, fetch=fetch, repo=R11_REPO, path=R11_HELPER_PATH, branch=R11_BRANCH,
                 selftest=self_test):
        Updater.__init__(self, folder, GITHUB_API + repo + "/commits/" + branch, fetch)
        self.repo, self.file, self.branch, self.selftest = repo, path, branch, selftest
        self.who = "Rudger's"

    def _json(self, url):
        return json.loads(self.fetch(url).decode("utf-8"))

    def check(self, busy):
        try:
            commit = str(self._json(self.url).get("sha", ""))
            if not re.fullmatch(r"[0-9a-f]{40}", commit):
                raise ValueError("no commit sha")
            meta = self._json("%s%s/contents/%s?ref=%s" % (GITHUB_API, self.repo, self.file, commit))
            blob = str(meta.get("sha", ""))
            if not re.fullmatch(r"[0-9a-f]{40}", blob):
                raise ValueError("no blob sha for %s" % self.file)
        except (OSError, ValueError, AttributeError) as e:
            log.info("update: %s %s on %s not found (%s)", self.who, self.file, self.branch, e)
            return "no manifest"
        if blob == git_blob_sha(read_file(self.path) or b""):
            return "current"
        if busy():
            log.info("update: %s %s at %s waits: the helper is in a call or a game", self.who, self.file, commit[:7])
            return "busy"
        raw = "%s%s/%s/%s" % (GITHUB_RAW, self.repo, commit, self.file)
        try:
            data = self.fetch(raw)
        except OSError as e:
            log.info("update: download of %s failed (%s)", raw, e)
            return "download failed"
        if git_blob_sha(data) != blob:
            log.warning("update: %s does not match commit %s's blob %s: not used", raw, commit[:7], blob[:7])
            return "blob mismatch"
        if self.refused(data):
            return "refused before"
        why = incompatible(data)
        if why:
            log.warning("update: %s %s at %s would not serve Aether (%s): not used", self.who, self.file, commit[:7], why)
            return "incompatible"
        why = compiles(data)
        if why:
            log.warning("update: %s %s at %s does not compile (%s): not used", self.who, self.file, commit[:7], why)
            return "compile failed"
        why = self.selftest(data)
        if why:
            log.warning("update: %s %s at %s failed its self-test (%s): not used", self.who, self.file, commit[:7], why)
            return "self-test failed"
        return self.swap(data, "%s %s" % (self.repo, commit[:7]))


_CH_BRANCH = re.compile(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$")
_CH_PATH = re.compile(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*/?$")


def _ch_safe(s, rx):
    return isinstance(s, str) and bool(rx.match(s)) and not any(p in (".", "..") for p in s.split("/"))


def parse_channel(raw):
    """The channel when it reads (format 1, every path inside the repository, the patches inside the feed's folder), else
    None (the Card Manager's Channel.Parse and omsat.aetherfeed.parse_channel the same)."""
    try:
        c = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return None
    keys = ("branch", "feed", "patches", "helper", "games")
    if not isinstance(c, dict) or c.get("format") != 1 or isinstance(c.get("format"), bool) or not all(k in c for k in keys):
        return None
    if not _ch_safe(c["branch"], _CH_BRANCH) or not all(_ch_safe(c[k], _CH_PATH) for k in keys[1:]):
        return None
    if not c["patches"].endswith("/") or any(c[k].endswith("/") for k in ("feed", "helper", "games")):
        return None
    if not c["patches"].startswith(c["feed"].rsplit("/", 1)[0] + "/"):
        return None
    out = {"format": 1}
    out.update((k, c[k]) for k in keys)
    return out


class ChannelUpdater(R11Updater):
    """The helper at the channel's branch of Aether: the channel from main (kept beside this file when it reads), else
    the kept one, else DEFAULT_CHANNEL; then R11Updater's checks on that branch's head and the channel's helper path."""

    def __init__(self, folder, fetch=fetch, selftest=self_test):
        R11Updater.__init__(self, folder, fetch=fetch, repo=AETHER_REPO, path=DEFAULT_CHANNEL["helper"],
                            branch=DEFAULT_CHANNEL["branch"], selftest=selftest)
        self.who = "the channel's"

    def channel(self):
        kept = os.path.join(self.dir, CHANNEL_FILE)
        try:
            raw = self.fetch(CHANNEL_URL)
            c = parse_channel(raw)
            if c is not None:
                if read_file(kept) != raw:
                    write_file(kept, raw)
                return c
            log.info("update: the channel at %s does not read: not used", CHANNEL_URL)
        except OSError as e:
            log.info("update: no channel from %s (%s)", CHANNEL_URL, e)
        return parse_channel(read_file(kept) or b"") or dict(DEFAULT_CHANNEL)

    def check(self, busy):
        c = self.channel()
        self.branch, self.file = c["branch"], c["helper"]
        self.url = GITHUB_API + self.repo + "/commits/" + self.branch
        return R11Updater.check(self, busy)


class TunnelUpdater:
    """The Card Manager's own NetLink tunnel on Windows (<root>\\tunnel beside this service's <root>\\helper, written by
    OwnTunnel.cs) follows eaudunord's Netlink main as OwnTunnel.cs installs it: main's one current commit, each of
    TUNNEL_FILES checked against its git blob SHA in that commit's tunnel/ folder, nothing written unless all check
    out (and the .py files compile). Swapped only while the helper is idle, the previous files kept as <name>.prev
    (the last files that ran: a second update before the tunnel ran the first keeps them). netlink_config.ini is never
    read or written here: netlink.py merges a newer upstream config itself at start-up, and the Card Manager puts dial
    code 7926 back before every tunnel start (OwnTunnel.EnsureDialCode).
    A running tunnel is never restarted for an update: a classic NetLink call through it to another dial code
    does not show in busy(). The files are replaced in place (the running tunnel holds none of them open: Python reads
    its .py files at import, modemClass.py reads dial-tone.wav whole and closes it), and TUNNEL_PENDING tells the Card
    Manager (TunnelSupervisor) that its next start of the tunnel runs new files. When that one stops within its trial
    the supervisor writes TUNNEL_FAILED; rollback() puts the previous files back, refuses those files, then takes
    TUNNEL_FAILED, and the supervisor starts the tunnel again once it is gone. Active only when <root>\\tunnel holds
    INSTALLED_COMMIT; GitHub API requests: 1 a check (main's commit), 2 when it is new."""

    def __init__(self, folder, fetch=fetch, repo=TUNNEL_REPO, branch=TUNNEL_BRANCH):
        self.dir = os.path.join(os.path.dirname(os.path.abspath(folder)), "tunnel")
        self.fetch, self.repo, self.branch = fetch, repo, branch

    def _p(self, name):
        return os.path.join(self.dir, name)

    def active(self):
        return os.path.isfile(self._p(TUNNEL_COMMIT))

    def installed(self):
        return (read_file(self._p(TUNNEL_COMMIT)) or b"").decode("ascii", "replace").strip()

    def _json(self, url):
        return json.loads(self.fetch(url).decode("utf-8"))

    @staticmethod
    def _key(blobs):
        return " ".join("%s=%s" % (n, blobs[n]) for n in TUNNEL_FILES)

    def check(self, busy):
        if not self.active():
            return "no tunnel"
        api = GITHUB_API + self.repo
        try:
            commit = str(self._json("%s/commits/%s" % (api, self.branch)).get("sha", ""))
            if not re.fullmatch(r"[0-9a-f]{40}", commit):
                raise ValueError("no commit sha")
            if commit == self.installed():
                return "current"
            listing = self._json("%s/contents/tunnel?ref=%s" % (api, commit))
            blobs = {str(e.get("name")): str(e.get("sha", "")) for e in listing
                     if isinstance(e, dict) and e.get("type") == "file"}
            for n in TUNNEL_FILES:
                if not re.fullmatch(r"[0-9a-f]{40}", blobs.get(n, "")):
                    raise ValueError("no blob sha for tunnel/%s" % n)
        except (OSError, ValueError, AttributeError, TypeError) as e:
            log.info("tunnel: eaudunord's Netlink on %s not found (%s)", self.branch, e)
            return "no manifest"
        if all(git_blob_sha(read_file(self._p(n)) or b"") == blobs[n] for n in TUNNEL_FILES):
            write_file(self._p(TUNNEL_COMMIT), (commit + "\n").encode())    # nothing of the tunnel changed
            return "current"
        refused = read_file(self._p(TUNNEL_REFUSED))
        if refused and refused.decode("ascii", "replace").strip() == self._key(blobs):
            return "refused before"
        if busy():
            log.info("tunnel: Netlink %s waits: the helper is in a call or a game", commit[:7])
            return "busy"
        got = {}
        for n in TUNNEL_FILES:
            raw = "%s%s/%s/tunnel/%s" % (GITHUB_RAW, self.repo, commit, n)
            try:
                got[n] = self.fetch(raw)
            except OSError as e:
                log.info("tunnel: download of %s failed (%s)", raw, e)
                return "download failed"
            if git_blob_sha(got[n]) != blobs[n]:
                log.warning("tunnel: %s does not match commit %s's blob %s: nothing used", raw, commit[:7],
                            blobs[n][:7])
                return "blob mismatch"
        for n in TUNNEL_FILES:
            why = compiles(got[n]) if n.endswith(".py") else None
            if why:
                log.warning("tunnel: Netlink %s's %s does not compile (%s): nothing used", commit[:7], n, why)
                return "compile failed"
        first = not os.path.isfile(self._p(TUNNEL_PENDING))    # else .prev already holds the last files that ran
        names = TUNNEL_FILES + (TUNNEL_COMMIT,)
        current = {n: read_file(self._p(n)) for n in names}
        try:
            if first:
                for n in names:
                    if current[n] is not None:
                        write_file(self._p(n + ".prev"), current[n])
            for n in TUNNEL_FILES:
                write_file(self._p(n), got[n])
            write_file(self._p(TUNNEL_COMMIT), (commit + "\n").encode())
            write_file(self._p(TUNNEL_PENDING), (commit + "\n").encode())
        except OSError as e:
            for n in names:                                     # the set as it was, whole
                try:
                    if current[n] is not None:
                        write_file(self._p(n), current[n])
                except OSError:
                    pass
                if first:
                    _remove(self._p(n + ".prev"))
                _remove(self._p(n + ".tmp"))
            log.warning("tunnel: Netlink %s could not be put in place (%s): the files stay as they were", commit[:7], e)
            return "swap failed"
        log.info("tunnel: eaudunord's Netlink %s in place (the previous files are *.prev); it runs from the tunnel's "
                 "next start", commit[:7])
        return "swapped"

    def failed(self):
        """Why the tunnel the Card Manager started on new files did not come up (TUNNEL_FAILED), else None. rollback()
        takes it, last."""
        raw = read_file(self._p(TUNNEL_FAILED))
        if raw is None:
            return None
        return raw.decode("utf-8", "replace").strip() or "it did not come up"

    def rollback(self, why):
        try:
            return self._rollback(why)
        finally:
            _remove(self._p(TUNNEL_FAILED))                     # the Card Manager starts the tunnel again now

    def _rollback(self, why):
        _remove(self._p(TUNNEL_PENDING))
        if read_file(self._p(TUNNEL_FILES[0] + ".prev")) is None:
            # the files already rolled back to fail too (no modem on the port, say): it was not the new files, so
            # they are not refused any longer
            _remove(self._p(TUNNEL_REFUSED))
            log.warning("tunnel: it did not come up (%s) and there are no previous files to go back to", why)
            return False
        bad = {n: git_blob_sha(read_file(self._p(n)) or b"") for n in TUNNEL_FILES}
        write_file(self._p(TUNNEL_REFUSED), (self._key(bad) + "\n").encode())
        for n in TUNNEL_FILES + (TUNNEL_COMMIT,):
            prev = read_file(self._p(n + ".prev"))
            if prev is not None:
                write_file(self._p(n), prev)
                os.remove(self._p(n + ".prev"))
        log.warning("tunnel: the new tunnel did not come up (%s): rolled back to %s", why, self.installed()[:7])
        return True


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def updater_for(source, folder, manifest_url=MANIFEST_URL, fetch=fetch):
    if source in ("channel", "r11"):            # r11: Rudger's repository is archived, its installs follow the channel
        return ChannelUpdater(folder, fetch=fetch)
    return Updater(folder, manifest_url, fetch)


def configured_source(folder, arg=None):
    """--source, else update_source beside this file, else DEFAULT_SOURCE. Anything unknown is DEFAULT_SOURCE. r11
    (Rudger's archived repository) is the channel now: its update_source file is rewritten to say so."""
    s = arg
    path = os.path.join(folder, SOURCE_FILE)
    if not s:
        raw = read_file(path)
        s = raw.decode("ascii", "replace").strip().lower() if raw else ""
        if s == "r11":
            try:
                with open(path, "w") as f:
                    f.write("channel\n")
            except OSError:
                pass
    if s == "r11":
        return "channel"
    return s if s in SOURCES else DEFAULT_SOURCE


def room_of(args):
    for i, a in enumerate(args):
        if a == "--room" and i + 1 < len(args):
            return args[i + 1]
        if a.startswith("--room="):
            return a.split("=", 1)[1]
    return "-1"


def read_json(path):
    raw = read_file(path)
    try:
        v = json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        return None
    return v if isinstance(v, dict) else None


def write_json(path, obj):
    try:
        write_file(path, (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode())
    except OSError as e:
        log.warning("cannot write %s: %s", path, e)


def helper_status_path(folder, args):
    """Where sbhelper.py writes its status: beside its state file (default: beside its player file, beside it)."""
    base = folder
    for flag in ("--player-file", "--state-file"):
        for i, a in enumerate(args):
            if a == flag and i + 1 < len(args):
                base = os.path.dirname(os.path.abspath(args[i + 1]))
            elif a.startswith(flag + "="):
                base = os.path.dirname(os.path.abspath(a.split("=", 1)[1]))
    return os.path.join(base, STATUS_FILE)


class Runner:
    def __init__(self, folder, args, updater, popen=None, clock=time.time, interval=CHECK_S, source="aether",
                 tunnel=None):
        self.dir, self.args, self.updater, self.source = folder, list(args), updater, source
        self.tunnel = tunnel                    # TunnelUpdater: the Card Manager's own tunnel beside us, when there
        self.popen = popen or spawn
        self.clock, self.interval = clock, interval
        self.status_path = helper_status_path(folder, self.args)
        self.child = None
        self.started = self.died = None
        self.next_check = clock() + 60          # first check a minute after start
        self.pending = False                    # a new helper is in place; restart when idle
        self.health_until = None                # after an update's restart: until it says it is up

    def write_status(self, result=None, rollback=None, tunnel=None, tunnel_rollback=None):
        """aether_service_status.json: where updates come from, the last check and what it found, the last rollback;
        the same for the own tunnel ("tunnel", "tunnel_rollback") when there is one."""
        path = os.path.join(self.dir, SERVICE_STATUS)
        st = read_json(path) or {}
        st.update({"source": self.source, "args": self.args, "room": room_of(self.args)})
        if result is not None:
            st.update({"last_check": self.clock(), "result": result})
        if rollback is not None:
            st["last_rollback"] = {"t": self.clock(), "why": rollback}
        if tunnel is not None:
            st["tunnel"] = {"last_check": self.clock(), "result": tunnel, "commit": self.tunnel.installed()}
        if tunnel_rollback is not None:
            st["tunnel_rollback"] = {"t": self.clock(), "why": tunnel_rollback}
        write_json(path, st)

    def status(self):
        raw = read_file(self.status_path)
        try:
            return json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            return None

    def alive(self):
        return self.child is not None and self.child.poll() is None

    def busy(self):
        if not self.alive():
            return False
        st = self.status()
        return not (st and st.get("state") == "idle")

    def start(self):
        try:
            os.remove(self.status_path)         # a dead helper's last word is not the new one's
        except OSError:
            pass
        exe = sys.executable
        console = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.basename(exe).lower() == "pythonw.exe" and os.path.isfile(console):
            exe = console                       # the task runs pythonw; the helper's output comes through a pipe
        cmd = [exe, "-u", os.path.join(self.dir, HELPER)] + self.args
        self.child = self.popen(cmd, self.dir)
        self.started, self.died = self.clock(), None
        log.info("helper started: %s", " ".join(cmd))

    def stop(self):
        c, self.child = self.child, None
        if c is None or c.poll() is not None:
            return
        c.terminate()
        try:
            c.wait(10)
        except subprocess.TimeoutExpired:
            c.kill()
            c.wait()

    def tick(self):
        now = self.clock()
        if self.tunnel is not None:
            why = self.tunnel.failed()
            if why is not None:
                done = self.tunnel.rollback(why)
                self.write_status(tunnel_rollback=why if done else why + " (no previous files to go back to)")
        if self.child is None:
            self.start()
            return
        if self.health_until is not None:
            st = self.status()
            if not self.alive() or (now >= self.health_until and not (st and st.get("t", 0) >= self.started)):
                why = ("it stopped (exit %s)" % self.child.poll() if not self.alive() else
                       "it said nothing for %d s" % HEALTH_S)
                self.health_until = None
                self.stop()
                self.write_status(rollback=why)
                if self.updater.rollback(why):
                    self.start()
                    return
            elif st and st.get("t", 0) >= self.started:
                self.health_until = None
                log.info("update: the new helper is up")
        if not self.alive():
            if self.died is None:
                self.died = now
                log.warning("helper stopped (exit %s); starting it again in %d s",
                            self.child.poll() if self.child else None, BACKOFF_S)
            if now - self.died >= BACKOFF_S:
                self.start()
                if self.pending:                # it starts the new helper: watch it as an update's restart
                    self.pending = False
                    self.health_until = self.started + HEALTH_S
            return
        if now >= self.next_check:
            self.next_check = now + self.interval
            if not self.pending:
                res = self.updater.check(self.busy)
                self.write_status(result=res)
                if res == "swapped":
                    self.pending = True
            if self.tunnel is not None and self.tunnel.active():
                self.write_status(tunnel=self.tunnel.check(self.busy))
        if self.pending and not self.busy():
            self.pending = False
            log.info("update: restarting the helper")
            self.stop()
            self.start()
            self.health_until = self.started + HEALTH_S


# ---- the child process: its output goes to sbhelper.log; on Windows it dies with us (a job object) ----

def _job_object():
    """A job whose handle closes when this process ends however it ends (a Scheduled Task's End is TerminateProcess,
    which runs no handler), so the helper it holds is killed too, not left holding port 20011."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.OpenProcess.restype = wintypes.HANDLE
    job = k32.CreateJobObjectW(None, None)

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t),
                    ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("i", ctypes.c_size_t * 4)]

    info = Extended()
    info.basic.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
        return None, None                   # 9: JobObjectExtendedLimitInformation
    return k32, job


_JOB = None


def spawn(cmd, cwd, log=True):
    global _JOB
    out = subprocess.PIPE if log else subprocess.DEVNULL
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000    # CREATE_NO_WINDOW
    p = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
    if os.name == "nt":
        try:
            if _JOB is None:
                _JOB = _job_object()
            k32, job = _JOB
            if job:
                from ctypes import wintypes
                h = k32.OpenProcess(0x0101, False, p.pid)       # PROCESS_SET_QUOTA | PROCESS_TERMINATE
                k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h))
                k32.CloseHandle(wintypes.HANDLE(h))
        except (OSError, AttributeError) as e:
            logging.getLogger("aether").warning("no job object: %s", e)
    if log:
        hl = logging.getLogger("aether.helper")
        threading.Thread(target=lambda: [hl.info("%s", line.decode("utf-8", "replace").rstrip())
                                         for line in iter(p.stdout.readline, b"")], daemon=True).start()
    return p


def setup_logging(folder):
    fmt = logging.Formatter("%(asctime)s %(name)s %(message)s")
    root = logging.getLogger("aether")
    root.setLevel(logging.INFO)
    fh = logging.handlers.RotatingFileHandler(os.path.join(folder, "aether_service.log"), maxBytes=2000000,
                                              backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stdout is not None:              # pythonw has none
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        root.addHandler(sh)


def run(folder, args, manifest_url, source=None):
    setup_logging(folder)
    source = configured_source(folder, source)
    r = Runner(folder, args or HELPER_ARGS, updater_for(source, folder, manifest_url), source=source,
               tunnel=TunnelUpdater(folder))
    r.write_status()
    stop = []

    def on_signal(*_):
        stop.append(1)
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, on_signal)
    log.info("aether service in %s; updates from %s every %d s", folder,
             manifest_url if source == "aether" else "Rudger's %s (%s)" % (R11_HELPER_PATH, R11_REPO) if source == "r11"
             else "the channel (%s): its branch of %s" % (CHANNEL_URL, AETHER_REPO), CHECK_S)
    try:
        while not stop:
            r.tick()
            time.sleep(TICK_S)
    finally:
        r.stop()
        log.info("aether service stopped")
    return 0


# ---- the dial codes in netlink_config.ini ----
# netlink.py routes a dialled code to a [server:CODE] section. Ours ("name = Aether Online", a local host, transparent)
# send 7926 (and 199469, Aether's number before, for discs made then) to the household's one helper. A 7926 section
# that is not ours (R11's switchboard installer writes "Switchboard helper" -> 127.0.0.1:20011) is that helper: it is
# reused, never changed. Only our own sections are ever edited or removed.

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def ini_sections(data):
    """(lines, [[name, first line, end line, {key: value}]]): data split keeping line ends; keys lower-cased."""
    lines = data.splitlines(True)
    out, cur = [], None
    for i, ln in enumerate(lines):
        s = ln.strip()
        m = re.match(br"^\[([^\]]+)\]$", s)
        if m:
            if cur:
                cur[2] = i
                out.append(cur)
            cur = [m.group(1).decode("latin-1").strip(), i, len(lines), {}]
        elif cur is not None and s and not s.startswith((b";", b"#")):
            kv = re.match(br"^([^=:]+?)\s*[=:]\s*(.*)$", s)
            if kv:
                cur[3][kv.group(1).decode("latin-1").strip().lower()] = kv.group(2).decode("latin-1").strip()
    if cur:
        out.append(cur)
    return lines, out


def server_code(name):
    for p in ("server:", "server."):
        if name.startswith(p):
            return name[len(p):].strip()
    return None


def is_ours(keys):
    return keys.get("name") == NAME and keys.get("host") in LOCAL_HOSTS and keys.get("handler") == "transparent"


def _routes(data):
    lines, secs = ini_sections(data or b"")
    by = {}
    for sec in secs:
        code = server_code(sec[0])
        if code is not None:
            by.setdefault(code, []).append(sec)
    return lines, by


def route_plan(data, keep_old=None):
    """What ensure_routes does to a netlink_config.ini (data: its bytes, None when there is none).
    keep_old: also keep [server:199469] (True), not (False), or only when ours is there now (None).
    {"helper": "ours" (our helper answers 7926) | "shared" (another local helper's 7926 route, reused) | "refuse"
    (7926 goes to another host: nothing is changed), "port": the helper's port, "data": the new bytes or None when
    nothing changes, "changes": [what is done], "notes": [what is left as it is]}."""
    lines, by = _routes(data)
    nl = b"\r\n" if data and b"\r\n" in data else b"\n"
    plan = {"helper": "ours", "port": PORT, "data": None, "changes": [], "notes": []}
    theirs = [s for s in by.get(CODE, []) if not is_ours(s[3])]
    if theirs:
        k = theirs[0][3]
        port = int(k["port"]) if k.get("port", "").isdigit() else None
        if k.get("host") not in LOCAL_HOSTS or port is None:
            plan["helper"] = "refuse"
            plan["notes"].append("[%s] goes to %s:%s (%s), not a helper on this host: nothing changed" %
                                 (theirs[0][0], k.get("host", "?"), k.get("port", "?"), k.get("name", "no name")))
            return plan
        plan["helper"], plan["port"] = "shared", port
        plan["notes"].append("[%s] (%s) -> %s:%d is the household's helper: reused, left as it is" %
                             (theirs[0][0], k.get("name", "no name"), k.get("host"), port))
    if keep_old is None:
        keep_old = any(is_ours(s[3]) for s in by.get(OLD_CODE, []))
    plan["old"] = keep_old
    codes = ([] if theirs else [CODE]) + ([OLD_CODE] if keep_old else [])
    repoint, add = {}, []
    for code in codes:
        secs = by.get(code, [])
        if not secs:
            add.append(code)
            plan["changes"].append("add [server:%s] -> 127.0.0.1:%d" % (code, plan["port"]))
            continue
        for sec in secs:
            if not is_ours(sec[3]):
                plan["notes"].append("[%s] (%s) is not ours: left as it is" % (sec[0], sec[3].get("name", "no name")))
            elif sec[3].get("port") != str(plan["port"]):
                for i in range(sec[1] + 1, sec[2]):
                    m = re.match(br"^(\s*port\s*[=:]\s*)[^\r\n]*(\r?\n?)$", lines[i], re.I)
                    if m:
                        repoint[i] = m.group(1) + str(plan["port"]).encode() + m.group(2)
                plan["changes"].append("repoint [%s] from port %s to %d" % (sec[0], sec[3].get("port"), plan["port"]))
    if not repoint and not add:
        return plan
    out = b"".join(repoint.get(i, ln) for i, ln in enumerate(lines))
    for code in add:
        out += (BLOCK_FMT % (code, plan["port"])).encode().replace(b"\n", nl)
    plan["data"] = out
    return plan


def remove_plan(data, codes=(CODE, OLD_CODE)):
    """Our sections for those codes taken out: exactly what route_plan appended when it is still there, else the
    section's lines (netlink.py's own config update rewrites the file). None when there is none of ours."""
    if not data:
        return None
    found = False
    for code in codes:
        ports = {PORT} | {int(s[3]["port"]) for s in _routes(data)[1].get(code, [])
                          if is_ours(s[3]) and s[3].get("port", "").isdigit()}
        for port in sorted(ports):
            blk = (BLOCK_FMT % (code, port)).encode()
            for b in (blk.replace(b"\n", b"\r\n"), blk):
                i = data.rfind(b)
                if i >= 0:
                    data, found = data[:i] + data[i + len(b):], True
                    break
    lines, secs = ini_sections(data)
    drop = [s for s in secs if server_code(s[0]) in codes and is_ours(s[3])]
    if not drop:
        return data if found else None
    gone, heads = set(), {s[1] for s in drop}
    for s in drop:
        gone.update(range(s[1], s[2]))
    out = []
    for i, ln in enumerate(lines):
        if i in gone:
            if i in heads:
                while out and not out[-1].strip():
                    out.pop()
                if out and not out[-1].endswith(b"\n"):
                    out[-1] += b"\n"
            continue
        out.append(ln)
    if out and lines and lines[-1].strip() == b"" and out[-1].strip():
        out.append(lines[-1])
    return b"".join(out)


def write_in_place(path, data):
    """The same file, owner and mode (netlink.py's; a root job may write it); a new file only when there is none."""
    try:
        with open(path, "r+b") as f:
            f.write(data)
            f.truncate()
    except FileNotFoundError:
        write_file(path, data)


def backup_file(path):
    if not os.path.isfile(path):
        return None
    b = "%s.bak-aether-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "rb") as src, open(b, "wb") as dst:
        dst.write(src.read())
    return b


def ensure_routes(path, keep_old=None, backup=False, dry=False):
    """Our routes in place (route_plan); a backup of the file first when asked and something changes."""
    plan = route_plan(read_file(path), keep_old)
    if plan["data"] is not None and not dry:
        if backup:
            plan["backup"] = backup_file(path)
        write_in_place(path, plan["data"])
    return plan


def run_cmd(cmd):
    """(exit code, stdout); 127 when the command is not there."""
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


def dreampi_busy(run=run_cmd):
    """install.sh's dreampi_busy: pppd up, or DreamPi's process holding a TCP connection or a UDP socket."""
    if run(["pgrep", "-x", "pppd"])[0] == 0:
        return True
    pid = run(["systemctl", "show", "-p", "MainPID", "--value", "dreampi"])[1].strip()
    if not pid or pid == "0":
        return False
    for cmd in (["ss", "-Htnp", "state", "established"], ["ss", "-Hunp"]):
        if ("pid=%s," % pid) in run(cmd)[1]:
            return True
    return False


def restart_dreampi_if_idle(run=run_cmd):
    """DreamPi reads its routes when it starts: restarted after a route was put back, only when it runs and is idle."""
    if run(["systemctl", "is-active", "--quiet", "dreampi"])[0] != 0:
        return "not running"
    if dreampi_busy(run):
        return "call up"
    return "restarted" if run(["systemctl", "restart", "dreampi.service"])[0] == 0 else "restart failed"


def write_routes_status(path, plan, restart=None, clock=time.time):
    """routes_status.json: the last check, and the last time a route was put back (what, and DreamPi's restart)."""
    st = read_json(path) or {}
    now = clock()
    st.update({"last_check": now, "helper": plan["helper"], "ok": plan["helper"] != "refuse"})
    if plan["changes"]:
        st.update({"last_restore": now, "restored": plan["changes"]})
        if restart is not None:
            st["restart"] = restart
    write_json(path, st)
    return st


def service_status(folder):
    """What the Card Manager's setup shows: the helper's version and state, the last update check, the routes."""
    data = read_file(os.path.join(folder, HELPER)) or b""
    v = re.search(br"(?m)^VERSION = (\d+)", data)
    return {"helper_version": int(v.group(1)) if v else None,
            "helper": read_json(os.path.join(folder, STATUS_FILE)),
            "service": read_json(os.path.join(folder, SERVICE_STATUS)),
            "routes": read_json(ROOT_ROUTES_STATUS) or read_json(os.path.join(folder, ROUTES_STATUS)),
            "source": configured_source(folder)}


def add_dial_code(path, backup=False):
    """[server:7926] once (and a 199469 of ours repointed to the same helper). False when nothing changed. backup: a dated
    copy of the user's file first (netlink_config.ini.bak-aether-<time>), only when something changes."""
    return ensure_routes(path, backup=backup)["data"] is not None


def remove_dial_code(path, backup=False):
    """Our sections out (the file as it was before them; a file left empty is removed). False when there is none."""
    data = read_file(path)
    new = remove_plan(data)
    if new is None:
        return False
    if backup:
        backup_file(path)
    if new:
        write_in_place(path, new)
    else:
        os.remove(path)
    drop_same_backups(path, new)
    return True


def drop_same_backups(path, data):
    """Our install-time copies (PATH.bak-aether-*) that hold exactly the file as now restored: no longer needed. Any
    other backup, and every file not of ours, is left alone."""
    d, name = os.path.split(os.path.abspath(path))
    for n in os.listdir(d or "."):
        if n.startswith(name + ".bak-aether-"):
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                same = f.read() == data
            if same:
                os.remove(p)


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    argv = list(sys.argv[1:] if argv is None else argv)
    helper_args = []
    if "--" in argv:
        i = argv.index("--")
        argv, helper_args = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description="Aether Online helper service")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run")
    r.add_argument("--dir", default=here)
    r.add_argument("--manifest", default=MANIFEST_URL)
    r.add_argument("--source", choices=SOURCES, help="where updates come from (default: the word in %s beside this "
                   "file, else channel)" % SOURCE_FILE)
    st = sub.add_parser("status")
    st.add_argument("--dir", default=here)
    ad = sub.add_parser("add-dial-code")
    ad.add_argument("config")
    ad.add_argument("--backup", action="store_true", help="a dated copy of the file before a change")
    rm = sub.add_parser("remove-dial-code")
    rm.add_argument("config")
    rm.add_argument("--backup", action="store_true", help="a dated copy of the file before a change")
    e = sub.add_parser("ensure-routes")
    e.add_argument("config")
    e.add_argument("--old", action="store_true", help="keep [server:%s] too (repointed to the helper)" % OLD_CODE)
    e.add_argument("--backup", action="store_true", help="a dated copy of the file before a change")
    e.add_argument("--dry-run", action="store_true")
    e.add_argument("--status", help="write the last check and the last route put back to this JSON file")
    e.add_argument("--restart-if-idle", action="store_true",
                   help="restart DreamPi when a route was put back and no call is up (the 15-minute timer)")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        return run(os.path.abspath(a.dir), helper_args, a.manifest, a.source)
    if a.cmd == "status":
        print(json.dumps(service_status(os.path.abspath(a.dir)), sort_keys=True))
        return 0
    if a.cmd == "ensure-routes":
        plan = ensure_routes(a.config, keep_old=True if a.old else None, backup=a.backup, dry=a.dry_run)
        print("helper=%s" % plan["helper"])
        print("port=%d" % plan["port"])
        print("old=%s" % ("yes" if plan.get("old") else "no"))
        for c in plan["changes"]:
            print("%s: %s" % ("would" if a.dry_run else "done", c))
        for n in plan["notes"]:
            print("note: %s" % n)
        if plan.get("backup"):
            print("backup: %s" % plan["backup"])
        restart = None
        if a.restart_if_idle and plan["changes"] and not a.dry_run:
            restart = restart_dreampi_if_idle()
            print("dreampi: %s" % restart)
        if a.status and not a.dry_run:
            write_routes_status(a.status, plan, restart)
        if not plan["changes"] and plan["helper"] != "refuse":
            print("unchanged: %s has our routes" % a.config)
        return 3 if plan["helper"] == "refuse" else 0
    if a.cmd == "add-dial-code":
        print("added [server:%s] to %s" % (CODE, a.config) if add_dial_code(a.config, a.backup) else
              "%s already routes %s" % (a.config, CODE))
        return 0
    if a.cmd == "remove-dial-code":
        print("removed our [server:...] blocks from %s" % a.config if remove_dial_code(a.config, a.backup) else
              "none of ours in %s" % a.config)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
