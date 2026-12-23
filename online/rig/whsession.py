#!/usr/bin/env python3
"""Winter Heat's active player on two Beetle consoles, unattended: preflight, three sessions of rig/whactive.py, a
verdict for each (rig/whverdict.py), clean-up.

  whsession.py run EVIDENCE_DIR [--online DIR] [--sessions turns,skier,waiter] [--allow-pid N,N]
  whsession.py run EVIDENCE_DIR --sessions census   (about 45 minutes: each event's fields a frame and runs a second)
  whsession.py run EVIDENCE_DIR --sessions presses --retail CUE [--events 2]   (rig/whpresses.py: per event, do the
                                                 presses the active player drops or delays do anything? 2 events: about
                                                 11 min, at most 32; 11 events: about 70 min, at most 122)
  whsession.py preflight [--online DIR]          the checks alone; starts nothing
  whsession.py clean EVIDENCE_DIR/RUN            ends what a run killed outright left behind

turns: 11 EVENT HEAT through speed skiing and all of ski jumping (seats 1, 2, 1, 2), both pads in the main menu
first, in turn and at once.
skier: seat 2 leaves in its own first jump. waiter: seat 2 leaves in seat 1's first jump. Every press follows the
games' own run count and state words. Results go to EVIDENCE_DIR/<date>-winter-heat-two-consoles/: RESULT.txt, and a
folder a session with whactive's report.json, each console's logs and screenshots.
Ctrl-C or SIGTERM ends it cleanly. Exit 0: all passed; 1: a check failed; 2: a check was not seen; 3: preflight
refused; 4: a session timed out or died; 5: the Mac was too slow for the times measured, run it again; 130: stopped.
RESULT.txt names what else used the Mac as each session began and ended."""

import argparse
import ast
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONLINE = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ONLINE / "tools"))
sys.path.insert(0, str(ONLINE / "helper"))
import sbhelper  # noqa: E402
import whpresses  # noqa: E402
import whverdict  # noqa: E402
from kit import PROBE_SRC, kit, runnable  # noqa: E402
from macemu import NLB  # noqa: E402
from mkonline import CARD_DIR, disc_cue, first_file, md5, pinned_id  # noqa: E402

BASE = "d0d43c6a6"                  # the hook the disc carries
TRACK01 = "dac89189960729231ce3ec5b1679c09c"
HOOK = "11dc6d619570f0218ebaa4c2fd7f7a35"
ROOM_GB = 2
SESSIONS = {
    "turns": (["--menu", "8", "--other", "3", "--both", "16", "--events", "2", "--presses", "100000", "--secs", "900"], 1500),
    "skier": (["--menu", "6", "--leave", "2,5,90,2", "--events", "9", "--presses", "100000", "--secs", "900"], 1500),
    "waiter": (["--menu", "6", "--leave", "2,5,90,1", "--events", "9", "--presses", "100000", "--secs", "900"], 1500),
    "census": (["--menu", "2", "--both", "12", "--events", "11", "--presses", "100000", "--secs", "3600"], 4500),
    "presses": (None, None),            # rig/whpresses.py limit_s, and two minutes to end by itself
}
BUSY = re.compile(r"(?:^|[/\s])(?:dlink|beetle_probe|worker_probe|macemu|lsharness|twocon|whactive|whsession|whpresses|fakemm|sbemu|"
                  r"netlink_bridge|sbhelper[\w-]*)\.py\b|/beetle-modem/|retroarch|mednafen|kronos|yabause", re.I)
SCRIPT = re.compile(r"^\S*/Python\s+")     # the interpreter, left out of a message
VIEWERS = {"zsh", "bash", "sh", "ssh", "ps", "grep", "less", "tail", "vim", "nvim", "code", "git", "claude", "node", "awk",
           "sed", "cat", "rg", "docker", "caffeinate", "sleep", "find"}
OURS = re.compile(r"(?:dlink|beetle_probe|worker_probe|macemu|fakemm|whactive|whpresses|sbhelper|sbdiag)\.py\b")


def say(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def ps():
    """pid -> (ppid, start time, command)."""
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,lstart=,command="], stdout=subprocess.PIPE,
                         universal_newlines=True, errors="replace").stdout
    t = {}
    for line in out.splitlines():
        w = line.split(None, 7)
        if len(w) == 8:
            t[int(w[0])] = (int(w[1]), " ".join(w[2:7]), w[7])
    return t


def busy(table, allowed=()):
    """Other emulators and rig or game helpers: [(pid, command)]. Not this process or its parents."""
    mine, p = set(allowed), os.getpid()
    while p in table and p not in mine:
        mine.add(p)
        p = table[p][0]
    return [(pid, c) for pid, (_, _, c) in sorted(table.items())
            if pid not in mine and BUSY.search(c) and os.path.basename(c.split()[0].lstrip("-")) not in VIEWERS]


def ports():
    src = (HERE / "whactive.py").read_text()
    got = re.search(r"^PORTS = (\(.*?\))\s+#", src, re.M | re.S).group(1)
    http, stun = re.search(r"^MM_HTTP, MM_STUN = (\d+), (\d+)", src, re.M).groups()
    return [int(p) for row in ast.literal_eval(got)[:2] for p in row] + [int(http), int(stun)]


def taken(want):
    out = []
    for p in want:
        for kind, name in ((socket.SOCK_STREAM, "TCP"), (socket.SOCK_DGRAM, "UDP")):
            with socket.socket(socket.AF_INET, kind) as s:
                if kind == socket.SOCK_STREAM:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)     # a session's own TIME_WAIT is free
                try:
                    s.bind(("127.0.0.1", p))
                except OSError:
                    out.append("%d/%s" % (p, name))
    return out


def git(*a):
    r = subprocess.run(["git", "-C", str(ONLINE)] + list(a), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                       universal_newlines=True)
    return r.returncode, r.stdout.strip()


def preflight(online, room, allowed=(), table=None):
    """[(ok, what)]"""
    out = []
    add = lambda ok, what: out.append((bool(ok), what))         # noqa: E731
    want = pinned_id("SBWH4")
    cue = disc_cue(Path(online) / CARD_DIR, "SBWH4")
    if not cue.is_file():
        add(False, "the disc: %s is missing (tools/mkonline.py SBWH4)" % cue)
    else:
        got = sbhelper.read_disc_ids(str(cue))
        got = "%08X" % got[0] if got else "none"
        add(got == want, "the disc's match id is %s (want %s)" % (got, want))
        t1 = md5(first_file(cue))
        add(t1 == TRACK01, "the disc's Track 01 md5 is %s%s" % (t1, "" if t1 == TRACK01 else ", want " + TRACK01))
    h = ONLINE / "patches/winter-heat/build/hook.bin"
    got = md5(h) if h.is_file() and h.with_suffix(".sym").is_file() else "not built"
    add(got == HOOK, "patches/winter-heat/build (the watch reads hook.sym): %s%s" % (
        got, "" if got == HOOK else ", want %s: run patches/winter-heat/build.sh" % HOOK))
    head = git("rev-parse", "--short", "HEAD")[1]
    add(git("merge-base", "--is-ancestor", BASE, "HEAD")[0] == 0, "both helpers are this tree's: %s, %s or later" % (head, BASE))
    dirty = git("status", "--porcelain", "--", "helper", "rig", "emu")[1]
    add(not dirty, "helper/, rig/ and emu/ are as committed%s" % (": " + dirty.replace("\n", "; ") if dirty else ""))
    k = kit()
    add(runnable(k) and PROBE_SRC.is_file(), "the Beetle kit %s has its core, BIOS and .venv" % k)
    add(NLB.is_dir(), "the modem bridge %s is there" % NLB)
    found = busy(ps() if table is None else table, allowed)
    add(not found, "the bench is free" if not found else "the bench is in use, left alone: " + "; ".join(
        "pid %d %s" % (p, SCRIPT.sub("", c)[:150]) for p, c in found[:8]) + (" and %d more" % (len(found) - 8) if len(found) > 8 else ""))
    t = taken(ports())
    add(not t, "the ports are free" if not t else "ports in use: " + ", ".join(t))
    free = shutil.disk_usage(str(room)).free / 1e9
    add(free >= ROOM_GB, "%.0f GB free in %s (want %d)" % (free, room, ROOM_GB))
    return out


class Mine:
    """The processes a session started, found while they ran: descendants of its root, and rig programs whose command
    names the run's own folder (a console's outlive the process that started them). Nothing else is ever signalled."""

    def __init__(self, marker):
        self.marker, self.known, self.roots, self.lock = str(marker), {}, set(), threading.Lock()
        self.stop = threading.Event()
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        while not self.stop.wait(1.0):
            self.look()

    def add(self, pid):
        self.roots.add(pid)
        self.look()

    def look(self):
        t = ps()
        with self.lock:
            live = {p for p, (start, _) in self.known.items() if p in t and t[p][1] == start}
            live |= {p for p in self.roots if p in t and p not in self.known and t[p][0] == os.getpid()}
            grew = True
            while grew:
                more = {p for p, (pp, _, _) in t.items() if pp in live and p not in live}
                live |= more
                grew = bool(more)
            live |= {p for p, (_, _, c) in t.items() if self.marker + "/" in c and OURS.search(c) and p != os.getpid()}
            for p in live:
                self.known[p] = t[p][1:]
        return {p: self.known[p][1] for p in live}

    def end(self, wait=8.0):
        """TERM, then KILL, to what is still ours. Returns what is left."""
        for sig, secs in ((signal.SIGTERM, wait), (signal.SIGKILL, 3.0)):
            for p in self.look():
                try:
                    os.kill(p, sig)
                except (ProcessLookupError, PermissionError):
                    pass
            stop = time.monotonic() + secs
            while self.look() and time.monotonic() < stop:
                time.sleep(0.3)
            if not self.look():
                break
        return self.look()


def others(mine, n=6):
    """The processes using the most CPU that are not ours: "85% name (pid)"."""
    ours = mine.look()
    rows = subprocess.run(["ps", "-Aro", "pid=,pcpu=,command="], stdout=subprocess.PIPE, universal_newlines=True,
                          errors="replace").stdout.splitlines()
    out = []
    for line in rows:
        w = line.split(None, 2)
        if len(w) == 3 and int(w[0]) not in ours and int(w[0]) != os.getpid() and float(w[1]) >= 5:
            out.append("%s%% %s (%s)" % (w[1], SCRIPT.sub("", w[2])[:70], w[0]))
    return "; ".join(out[:n]) or "nothing over 5%"


class Load:
    """What else used the Mac while a session ran: 20 s in, and the last look before it ended (one each 15 s)."""

    def __init__(self, mine, first=20.0, every=15.0):
        self.mine, self.first, self.every, self.done = mine, first, every, threading.Event()
        self.seen = []
        self.t = threading.Thread(target=self._look, daemon=True)
        self.t.start()

    def _look(self):
        wait = self.first
        while not self.done.wait(wait):
            self.seen[1:] = [(time.strftime("%H:%M:%S"), "%.1f" % os.getloadavg()[0], others(self.mine))]
            wait = self.every

    def stop(self):
        self.done.set()
        self.t.join(5)
        if not self.seen:
            return ["   what else used the Mac: not looked at, the session was over in %.0f s" % self.first]
        return ["   what else used the Mac, %s (%s, load %s): %s" % ((what,) + x) for what, x in zip(
            ("as it began", "as it ended"), (self.seen[0], self.seen[-1]))]


NOHUP = signal.getsignal(signal.SIGHUP) == signal.SIG_IGN


class Stopped(Exception):
    pass


def on_signal(num, _):
    raise Stopped(signal.Signals(num).name)


def quiet(on):
    """While cleaning up another Ctrl-C is not heard."""
    for s in (signal.SIGINT, signal.SIGTERM) + (() if NOHUP else (signal.SIGHUP,)):
        signal.signal(s, signal.SIG_IGN if on else on_signal)


def play(cmd, log, secs, mine, grace=60.0):
    """Runs cmd in a session of its own; on its end, the timeout or a signal, everything it started is ended.
    ("done" | "timed out", exit code, what is left)."""
    p, how = None, "done"
    try:
        with open(str(log), "w") as f:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                 start_new_session=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        mine.add(p.pid)
        try:
            p.wait(secs)
        except subprocess.TimeoutExpired:
            how = "timed out"
    finally:
        quiet(True)
        if p is not None and p.poll() is None:
            p.terminate()                       # whactive stops its consoles and writes its report
            try:
                p.wait(grace)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        left = mine.end()
        if left:
            say("LEFT RUNNING: %s" % left)
        quiet(False)
    return how, p.returncode, left


def run(a):
    top = Path(a.evidence).resolve()
    top.mkdir(parents=True, exist_ok=True)
    out = top / (time.strftime("%Y-%m-%d-%H%M%S") + "-winter-heat-two-consoles")
    lines, codes = [], set()

    def tell(m):
        say(m)
        lines.append(m)

    def ready():
        got = preflight(a.online, top, a.allow_pid)
        for ok, what in got:
            tell("%s  %s" % ("ok     " if ok else "REFUSED", what))
        return all(ok for ok, _ in got)
    if not ready():
        say("preflight refused: nothing was started")
        return 3
    out.mkdir()
    mine = Mine(out)
    quiet(False)
    code = 4
    try:
        tell("helper md5 %s, load %.1f %.1f %.1f, allowed pids %s" % (
            (md5(ONLINE / "helper/sbhelper.py"),) + os.getloadavg() + (a.allow_pid or "none",)))
        for k, name in enumerate(a.sessions):
            if k:
                time.sleep(5)
                if not ready():
                    tell("%s: not started" % name)
                    codes.add(3)
                    break
            args, secs = SESSIONS[name]
            secs = secs or whpresses.limit_s(a.events) + 120
            tell("== %s: started, at most %d min" % (name, secs // 60))
            t0, d = time.monotonic(), out / name
            cmd = ["/usr/bin/python3", str(HERE / "whactive.py"), str(d), "--online",
                   str(Path(a.online).resolve() / CARD_DIR), "--mode", "adaptive", "--delay", "6"] + (args or [])
            if name == "presses":
                cmd = ["/usr/bin/python3", str(HERE / "whpresses.py"), a.retail, str(d), "--events", str(a.events)]
            load = Load(mine)
            how, rc, left = play(cmd, out / ("%s.log" % name), secs, mine)
            for line in load.stop():
                tell(line)
            tell("== %s: %s after %.0f min, exit %s%s" % (name, how, (time.monotonic() - t0) / 60, rc,
                                                          "; LEFT RUNNING %s" % left if left else ""))
            if how != "done" or rc or left:
                codes.add(4)
                tell("   last lines: %s" % " | ".join((out / ("%s.log" % name)).read_text(errors="replace").splitlines()[-3:]))
            v = whpresses.verdict(d) if name == "presses" else whverdict.verdict(d, name, pinned_id("SBWH4"))
            for line in whverdict.census_text(d) if name == "census" else ():
                tell(line)
            for st, what, why in v:
                tell("%-8s  %-38s %s" % (st, what, why[:600]))
            codes |= {1} if any(x[0] == whverdict.FAIL for x in v) else set()
            codes |= {2} if any(x[0] == whverdict.UNSEEN for x in v) else set()
            codes |= {5} if any(x[0] == whverdict.SLOW for x in v) else set()
        code = next((c for c in (1, 4, 3, 5, 2) if c in codes), 0)
        tell("RESULT %d: %s" % (code, {0: "every check passed", 1: "a check FAILED", 2: "a check was NOT SEEN",
                                       3: "the bench was not free for every session", 4: "a session timed out or died",
                                       5: "RUN AGAIN: the Mac was too slow, so the times are not the game's; nothing "
                                          "else failed"}[code]))
    except Stopped as e:
        code = 130
        tell("stopped by %s: this run proves nothing" % e)
    finally:
        quiet(True)
        mine.stop.set()
        left = mine.end()
        tell("left running of ours: %s" % (left or "nothing"))
        (out / "RESULT.txt").write_text("\n".join(lines) + "\n")
        say("results in %s" % out)
    return code if not left else code or 4


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("run", "preflight", "clean"))
    ap.add_argument("evidence", nargs="?")
    ap.add_argument("--online", default=str(ONLINE.parent / "tmp_wh_test"), help="tools/mkonline.py's OUTDIR with the test disc")
    ap.add_argument("--sessions", default="turns,skier,waiter", type=lambda v: v.split(","))
    ap.add_argument("--retail", help="presses: Winter Heat (USA)'s own .cue")
    ap.add_argument("--events", type=int, default=2, help="presses: this many events (2: up to ski jumping)")
    ap.add_argument("--allow-pid", default=(), type=lambda v: [int(x) for x in v.split(",")], metavar="N,N",
                    help="processes the free-bench check passes over (it still never touches them)")
    a = ap.parse_args()
    if a.cmd == "preflight":
        got = preflight(a.online, Path.home(), a.allow_pid)
        for ok, what in got:
            print("%s  %s" % ("ok     " if ok else "REFUSED", what))
        return 0 if all(ok for ok, _ in got) else 3
    if not a.evidence or any(s not in SESSIONS for s in a.sessions):
        ap.error("an evidence folder, and sessions among %s" % ", ".join(SESSIONS))
    if "presses" in a.sessions and not (a.retail and Path(a.retail).is_file()):
        ap.error("--sessions presses needs --retail, the game's own .cue")
    if "presses" in a.sessions and not (ONLINE / "patches/winter-heat/build-harness/hook.bin").is_file():
        ap.error("--sessions presses needs the test hook: HARNESS=1 patches/winter-heat/build.sh")
    if a.cmd == "clean":
        d = Path(a.evidence).resolve()
        if not d.name.endswith("-winter-heat-two-consoles"):
            ap.error("%s is not a run's folder" % d)
        left = Mine(d).end()
        print("left: %s" % (left or "nothing"))
        return 1 if left else 0
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
