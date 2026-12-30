"""online/service/test_service.py -- the helper's service runner and updater, its status file, and the installers.
python -m unittest discover -s online/service"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ONLINE = os.path.dirname(HERE)
SB_DIR = os.path.join(ONLINE, "helper")      # the switchboard helper
DREAMPI = os.path.join(os.path.dirname(HERE), "dreampi")
sys.path.insert(0, HERE)
sys.path.insert(0, SB_DIR)
import aether_service as svc  # noqa: E402
import sbhelper as sb  # noqa: E402

OLD = b"# old helper\n"
NEW = b"# new helper\n"
URL = "https://raw.githubusercontent.com/R11/switchboard/1297ae925d00811ddc2b997078d48fc6786fa6ab/helper/sbhelper.py"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def manifest(data, url=URL, version=8):
    return json.dumps({"version": version, "sha256": sha(data), "url": url}).encode()


class Manifest(unittest.TestCase):
    def test_parse(self):
        m = svc.parse_manifest(manifest(NEW))
        self.assertEqual((m["sha256"], m["url"], m["version"]), (sha(NEW), URL, 8))

    def test_refused(self):
        for bad in (b"not json", b"[]", json.dumps({"sha256": sha(NEW), "url": URL}).encode(),
                    json.dumps({"version": 1, "sha256": "abc", "url": URL}).encode(),
                    json.dumps({"version": 1, "sha256": sha(NEW).upper() + "0", "url": URL}).encode(),
                    json.dumps({"version": 1, "sha256": sha(NEW), "url": "http://example.com/sbhelper.py"}).encode()):
            with self.assertRaises(ValueError, msg=bad):
                svc.parse_manifest(bad)

    def test_the_aether_source_reads_the_manifest_on_main(self):
        self.assertEqual(svc.MANIFEST_URL, "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/switchboard.json")


class Child:
    """A helper process stand-in."""
    def __init__(self, cmd, cwd):
        self.cmd, self.cwd, self.code, self.terminated = cmd, cwd, None, False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated = True
        self.code = -15

    def kill(self):
        self.code = -9

    def wait(self, timeout=None):
        return self.code


class Rig(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.helper = os.path.join(self.dir, "sbhelper.py")
        with open(self.helper, "wb") as f:
            f.write(OLD)
        self.now = 1000.0
        self.web = {svc.MANIFEST_URL: manifest(NEW), URL: NEW}
        self.fetched = []
        self.children = []
        up = svc.Updater(self.dir, svc.MANIFEST_URL, fetch=self.fetch)
        self.r = svc.Runner(self.dir, ["--port", "20011"], up, popen=self.popen, clock=lambda: self.now)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def fetch(self, url):
        self.fetched.append(url)
        if url not in self.web:
            raise OSError("404")
        return self.web[url]

    def popen(self, cmd, cwd):
        c = Child(cmd, cwd)
        self.children.append(c)
        return c

    def status(self, state, t=None):
        with open(os.path.join(self.dir, svc.STATUS_FILE), "w") as f:
            json.dump({"state": state, "version": 7, "pid": 1, "t": self.now if t is None else t}, f)

    def helper_bytes(self):
        with open(self.helper, "rb") as f:
            return f.read()

    def started(self, state="idle"):
        self.r.tick()
        self.assertEqual(len(self.children), 1)
        self.assertIn(self.helper, self.children[0].cmd)
        self.status(state)

    def at_check(self):
        self.now += svc.CHECK_S + 1
        self.r.tick()


class Updates(Rig):
    def test_idle_swaps_and_restarts(self):
        self.started("idle")
        self.at_check()
        self.assertEqual(self.helper_bytes(), NEW)
        with open(self.helper + ".prev", "rb") as f:
            self.assertEqual(f.read(), OLD)
        self.assertTrue(self.children[0].terminated)
        self.assertEqual(len(self.children), 2)
        self.status("idle")                         # the new helper's first step
        self.now += 2
        self.r.tick()
        self.assertEqual(self.helper_bytes(), NEW)
        self.assertEqual(len(self.children), 2)

    def test_sha_mismatch_refused(self):
        self.web[URL] = NEW + b"tampered"
        self.started("idle")
        self.at_check()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertFalse(os.path.exists(self.helper + ".prev"))
        self.assertFalse(self.children[0].terminated)
        self.assertEqual(len(self.children), 1)

    def test_busy_never_restarts(self):
        for state in ("in call", "in game"):
            self.started(state)
            self.at_check()
            self.assertFalse(self.children[0].terminated, state)
            self.assertEqual(len(self.children), 1)
            self.assertEqual(self.helper_bytes(), OLD)
            self.now += 60
            self.r.tick()
            self.assertFalse(self.children[0].terminated, state)
            self.status("idle")                     # the game ends: the next check updates
            self.at_check()
            self.assertTrue(self.children[0].terminated)
            self.assertEqual(self.helper_bytes(), NEW)
            self.tearDown()
            self.setUp()

    def test_no_status_is_busy(self):
        """A live helper that has not said it is idle is never restarted."""
        self.r.tick()
        self.at_check()
        self.assertFalse(self.children[0].terminated)
        self.assertEqual(self.helper_bytes(), OLD)

    def test_busy_after_swap_waits(self):
        """Busy between the download and the restart: the restart waits until the helper is idle."""
        self.started("idle")
        real = self.r.updater.check

        def check(busy):
            res = real(busy)
            self.status("in game")
            return res
        self.r.updater.check = check
        self.at_check()
        self.assertFalse(self.children[0].terminated)
        self.now += 60
        self.r.tick()
        self.assertFalse(self.children[0].terminated)
        self.status("idle")
        self.now += 60
        self.r.tick()
        self.assertTrue(self.children[0].terminated)
        self.assertEqual(len(self.children), 2)

    def test_dead_helper_restarts(self):
        self.started("in game")
        self.children[0].code = 1                   # crashed mid-game: its status file still says in game
        self.r.tick()
        self.assertEqual(len(self.children), 1)
        self.now += svc.BACKOFF_S + 1
        self.r.tick()
        self.assertEqual(len(self.children), 2)
        self.assertFalse(os.path.exists(os.path.join(self.dir, svc.STATUS_FILE)))

    def test_rollback(self):
        self.started("idle")
        self.at_check()
        self.assertEqual(len(self.children), 2)
        self.children[1].code = 1                   # the new helper dies before it says idle
        self.now += 1
        self.r.tick()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 3)
        self.status("idle")
        self.fetched[:] = []
        self.at_check()                             # the same bad release is not tried again
        self.assertEqual(self.fetched, [svc.MANIFEST_URL])
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 3)

    def test_rollback_after_a_crash_restart(self):
        """Swapped while busy, then the old helper dies: the new one it restarts with is still checked."""
        self.started("in game")
        real = self.r.updater.check
        self.r.updater.check = lambda busy: real(lambda: False)     # the download raced the game's start
        self.at_check()
        self.assertEqual(self.helper_bytes(), NEW)
        self.assertFalse(self.children[0].terminated)
        self.children[0].code = 1
        self.r.tick()
        self.now += svc.BACKOFF_S + 1
        self.r.tick()
        self.assertEqual(len(self.children), 2)
        self.children[1].code = 1
        self.now += 1
        self.r.tick()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 3)

    def test_rollback_when_silent(self):
        self.started("idle")
        self.at_check()
        self.now += svc.HEALTH_S + 1                # alive but never wrote its status
        self.r.tick()
        self.assertTrue(self.children[1].terminated)
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 3)

    def test_manifest_unreachable(self):
        del self.web[svc.MANIFEST_URL]
        self.started("idle")
        self.at_check()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 1)

    def test_current(self):
        self.web[svc.MANIFEST_URL] = manifest(OLD)
        self.started("idle")
        self.at_check()
        self.assertEqual(self.fetched, [svc.MANIFEST_URL])
        self.assertEqual(len(self.children), 1)


class HelperStatus(unittest.TestCase):
    """sbhelper.py writes sbhelper_status.json (idle / in call / in game) when its state changes."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "netlink_player.txt")), "127.0.0.1", 0)
        self.srv.status_file = os.path.join(self.dir, sb.STATUS_FILE)

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.dir)

    def state(self):
        with open(self.srv.status_file) as f:
            return json.load(f)["state"]

    def test_states(self):
        import socket
        self.assertEqual(sb.STATUS_FILE, svc.STATUS_FILE)
        self.srv.step(0.01)
        self.assertEqual(self.state(), "idle")
        s = socket.create_connection(self.srv.saturn.addr, timeout=2)
        for _ in range(20):
            self.srv.step(0.01)
            if self.srv.saturn.conn:
                break
        self.assertEqual(self.state(), "in call")
        self.srv.saturn.conn["mode"] = "lockstep"
        self.srv.step(0.01)
        self.assertEqual(self.state(), "in game")
        s.close()
        self.srv.saturn._close("test")
        self.srv.step(0.01)
        self.assertEqual(self.state(), "idle")
        self.srv.links = types.SimpleNamespace(ls=types.SimpleNamespace(sid=0x1234), relay=types.SimpleNamespace(patch=None))
        self.srv._write_status()
        self.assertEqual(self.state(), "in game")    # a room's game starting, before its GO
        self.srv.links = types.SimpleNamespace(ls=None, relay=types.SimpleNamespace(patch=object()))
        self.srv._write_status()
        self.assertEqual(self.state(), "in game")
        self.srv.links = None

    def test_first_step_says_idle(self):
        """A helper with nothing to do waits in select; it has said idle before that, or no update could ever run."""
        import socket
        import threading
        t = threading.Thread(target=self.srv.step, daemon=True)
        t.start()
        try:
            for _ in range(50):
                if os.path.exists(self.srv.status_file):
                    break
                time.sleep(0.02)
            seen = self.state() if os.path.exists(self.srv.status_file) else None
        finally:
            socket.create_connection(self.srv.saturn.addr, timeout=2).close()     # let the step return
            t.join(5)
        self.assertEqual(seen, "idle")

    def test_off_by_default(self):
        self.srv.status_file = None
        self.srv.step(0.01)
        self.assertEqual(os.listdir(self.dir), [])


INI = (b"; netlink.py config\n[Metadata]\nversion = 202605151334\n\n[server:199420]\nhost = example.net\n"
       b"port = 1\n")
OURS_OLD = b"\n[server:199469]\nname = Aether Online\nhost = 127.0.0.1\nport = 20069\nhandler = transparent\n"
R11_7926 = b"\n[server:7926]\nname = Switchboard helper\nhost = 127.0.0.1\nport = 20011\nhandler = transparent\n"
UPSTREAM = (b"[Info]\n; upstream\n\n[Metadata]\nversion = 202612010000\n\n[Serial Port]\n;port = /dev/ttyAMA0\n\n"
            b"[DCNet]\nenabled = no\n\n[server:199401]\nname = Coup\nhost = example.org\nport = 4821\n")


def netlink_merge(local, upstream, keep_local_servers):
    """netlink.py's config update (eaudunord/Netlink tunnel/netlink.py read_config, 202610071802): upstream's file with
    the local 'Serial Port' and 'DCNet' sections, and (that version; the DreamPi's own copy drops them) the local
    server: sections upstream lacks."""
    def split(text):
        pre, secs, name, cur = [], [], None, []
        for ln in text.splitlines(True):
            s = ln.strip()
            if s.startswith("[") and s.endswith("]"):
                if name is not None:
                    secs.append((name, "".join(cur)))
                name, cur = s[1:-1].strip(), [ln]
            elif name is None:
                pre.append(ln)
            else:
                cur.append(ln)
        if name is not None:
            secs.append((name, "".join(cur)))
        return "".join(pre), secs
    up_pre, up = split(upstream.decode())
    _, lo = split(local.decode())
    lmap, names = dict(lo), set(n for n, _ in up)
    keep = ["Serial Port", "DCNet"]
    out = [lmap[n] if n in keep and n in lmap else t for n, t in up]
    out += [lmap[n] for n in keep if n in lmap and n not in names]
    if keep_local_servers:
        out += [t for n, t in lo if n.startswith("server:") and n not in names]
    return (up_pre + "".join(out)).encode()


def sections(data):
    import configparser
    c = configparser.ConfigParser()
    c.read_string(data.decode())
    return {s: dict(c.items(s)) for s in c.sections()}


class Routes(unittest.TestCase):
    """route_plan against fixture netlink_config.ini files: only our own sections are ever added, moved or removed."""

    AETHER = {"name": "Aether Online", "host": "127.0.0.1", "port": "20011", "handler": "transparent"}

    def test_none_present(self):
        p = svc.route_plan(INI)
        self.assertEqual((p["helper"], p["port"], p["old"]), ("ours", 20011, False))
        self.assertTrue(p["data"].startswith(INI))
        got = sections(p["data"])
        self.assertEqual(got["server:7926"], self.AETHER)
        self.assertNotIn("server:199469", got)
        self.assertEqual(got["server:199420"], {"host": "example.net", "port": "1"})
        self.assertIsNone(svc.route_plan(p["data"])["data"])          # once

    def test_no_file(self):
        p = svc.route_plan(None)
        self.assertEqual(sections(p["data"]), {"server:7926": self.AETHER})

    def test_our_old_block_is_repointed_and_kept(self):
        """The user's DreamPi today: our [server:199469] -> 20069, no 7926."""
        p = svc.route_plan(INI + OURS_OLD)
        self.assertEqual((p["helper"], p["old"]), ("ours", True))
        self.assertEqual(p["changes"], ["add [server:7926] -> 127.0.0.1:20011",
                                        "repoint [server:199469] from port 20069 to 20011"])
        got = sections(p["data"])
        self.assertEqual(got["server:199469"], self.AETHER)
        self.assertEqual(got["server:7926"], self.AETHER)
        self.assertTrue(p["data"].startswith(INI))                    # everything before ours untouched
        self.assertIsNone(svc.route_plan(p["data"])["data"])

    def test_old_block_not_ours_is_left(self):
        other = OURS_OLD.replace(b"Aether Online", b"Someone else").replace(b"127.0.0.1", b"example.com")
        p = svc.route_plan(INI + other)
        self.assertFalse(p["old"])
        self.assertTrue(p["data"].startswith(INI + other))
        p = svc.route_plan(INI + other, keep_old=True)
        self.assertIn("[server:199469] (Someone else) is not ours: left as it is", p["notes"])
        self.assertEqual(sections(p["data"])["server:199469"]["host"], "example.com")

    def test_7926_present_not_ours_is_reused(self):
        """R11's switchboard installer's route: the shared helper. Nothing of it changes; our old block points at it."""
        p = svc.route_plan(INI + R11_7926)
        self.assertEqual((p["helper"], p["port"], p["data"]), ("shared", 20011, None))
        r11 = R11_7926.replace(b"20011", b"20015")
        p = svc.route_plan(INI + r11 + OURS_OLD)
        self.assertEqual((p["helper"], p["port"]), ("shared", 20015))
        self.assertEqual(p["changes"], ["repoint [server:199469] from port 20069 to 20015"])
        self.assertTrue(p["data"].startswith(INI + r11))
        self.assertEqual(sections(p["data"])["server:7926"]["name"], "Switchboard helper")

    def test_7926_dotted_header(self):
        p = svc.route_plan(INI + R11_7926.replace(b"[server:7926]", b"[server.7926]"))
        self.assertEqual((p["helper"], p["data"]), ("shared", None))

    def test_7926_already_ours(self):
        data = INI + svc.BLOCK.encode()
        p = svc.route_plan(data)
        self.assertEqual((p["helper"], p["data"], p["changes"]), ("ours", None, []))

    def test_7926_elsewhere_is_refused(self):
        far = R11_7926.replace(b"127.0.0.1", b"lobby.example.net")
        p = svc.route_plan(INI + far + OURS_OLD)
        self.assertEqual((p["helper"], p["data"]), ("refuse", None))

    def test_crlf(self):
        crlf = (INI + OURS_OLD).replace(b"\n", b"\r\n")
        p = svc.route_plan(crlf)
        self.assertNotIn(b"\n", p["data"].replace(b"\r\n", b""))
        self.assertEqual(sections(p["data"].replace(b"\r\n", b"\n"))["server:199469"]["port"], "20011")

    def test_remove_takes_only_ours(self):
        mixed = INI + R11_7926 + OURS_OLD
        self.assertEqual(svc.remove_plan(mixed), INI + R11_7926)
        self.assertIsNone(svc.remove_plan(INI + R11_7926))           # R11's route is never ours to remove

    def test_netlink_rebuild_then_ensure(self):
        """netlink.py's rebuild from a newer upstream copy, both ways: the DreamPi's copy keeps only Serial Port and
        DCNet; upstream's current one also keeps local server: sections. ensure_routes puts ours back either way,
        keeps upstream's and the local serial settings, and then holds still."""
        d = tempfile.mkdtemp()
        try:
            ini = os.path.join(d, "netlink_config.ini")
            with open(ini, "wb") as f:
                f.write(INI + OURS_OLD)
            for keep in (False, True):
                svc.ensure_routes(ini, keep_old=True, backup=True)
                with open(ini, "rb") as f:
                    mine = f.read().replace(b"[Metadata]\nversion = 202605151334", b"[Metadata]\nversion = 1\n\n"
                                            b"[Serial Port]\nport = /dev/ttyUSB1")
                rebuilt = netlink_merge(mine, UPSTREAM, keep)
                self.assertEqual("server:7926" in sections(rebuilt), keep)
                with open(ini, "wb") as f:
                    f.write(rebuilt)
                p = svc.ensure_routes(ini, keep_old=True, backup=True)
                self.assertEqual(p["data"] is None, keep)
                with open(ini, "rb") as f:
                    got = sections(f.read())
                self.assertEqual(got["server:7926"], self.AETHER)
                self.assertEqual(got["server:199469"], self.AETHER)
                self.assertEqual(got["server:199401"]["name"], "Coup")
                self.assertEqual(got["Serial Port"], {"port": "/dev/ttyUSB1"})
                self.assertIsNone(svc.ensure_routes(ini, keep_old=True, backup=True)["data"])
                with open(ini, "wb") as f:
                    f.write(INI + OURS_OLD)
            self.assertTrue([n for n in os.listdir(d) if n.startswith("netlink_config.ini.bak-aether-")])
        finally:
            shutil.rmtree(d)

    def test_cli_exit_codes(self):
        d = tempfile.mkdtemp()
        try:
            ini = os.path.join(d, "netlink_config.ini")
            with open(ini, "wb") as f:
                f.write(INI + R11_7926.replace(b"127.0.0.1", b"far.example.net"))
            self.assertEqual(svc.main(["ensure-routes", ini]), 3)
            with open(ini, "wb") as f:
                f.write(INI)
            self.assertEqual(svc.main(["ensure-routes", ini, "--dry-run"]), 0)
            with open(ini, "rb") as f:
                self.assertEqual(f.read(), INI)                          # a dry run writes nothing
        finally:
            shutil.rmtree(d)


class DialCode(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ini = os.path.join(self.dir, "netlink_config.ini")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def read(self):
        with open(self.ini, "rb") as f:
            return f.read()

    def test_round_trip(self):
        for before in (INI, INI.rstrip(b"\n"), INI.replace(b"\n", b"\r\n"), INI + R11_7926):
            with open(self.ini, "wb") as f:
                f.write(before)
            self.assertEqual(svc.add_dial_code(self.ini), before != INI + R11_7926)
            self.assertFalse(svc.add_dial_code(self.ini))           # once
            after = self.read()
            self.assertEqual(after.count(b"[server:7926]"), 1)
            self.assertIn(b"host = 127.0.0.1", after)
            self.assertIn(b"handler = transparent", after)
            self.assertEqual(svc.remove_dial_code(self.ini), before != INI + R11_7926)
            self.assertEqual(self.read(), before)

    def test_a_backup_of_the_file_is_kept_before_the_first_change(self):
        """A PC's netlink_config.ini: a dated copy of the user's own file first, never one when nothing changes."""
        with open(self.ini, "wb") as f:
            f.write(INI)
        self.assertTrue(svc.add_dial_code(self.ini, backup=True))
        baks = [n for n in os.listdir(self.dir) if n.startswith("netlink_config.ini.bak-aether-")]
        self.assertEqual(len(baks), 1)
        with open(os.path.join(self.dir, baks[0]), "rb") as f:
            self.assertEqual(f.read(), INI)                                  # the file exactly as it was
        self.assertFalse(svc.add_dial_code(self.ini, backup=True))           # nothing to change: no second copy
        self.assertEqual(len([n for n in os.listdir(self.dir) if ".bak-aether-" in n]), 1)
        self.assertTrue(svc.remove_dial_code(self.ini))                      # uninstall: the file as it was
        self.assertEqual(self.read(), INI)
        self.assertEqual([n for n in os.listdir(self.dir) if ".bak-aether-" in n], [])  # our same copy gone

    def test_add_dial_code_backup_on_the_command_line(self):
        with open(self.ini, "wb") as f:
            f.write(INI)
        self.assertEqual(svc.main(["add-dial-code", self.ini, "--backup"]), 0)
        self.assertEqual(len([n for n in os.listdir(self.dir) if ".bak-aether-" in n]), 1)

    def test_both_installers_keep_a_backup_before_editing_netlink_config(self):
        """install.ps1 (Windows) and install.sh (a Linux PC / Mac with a netlink folder) pass --backup, and say so first."""
        with open(os.path.join(HERE, "install.ps1"), encoding="utf-8") as f:
            ps1 = f.read()
        with open(os.path.join(HERE, "install.sh"), encoding="utf-8") as f:
            sh = f.read()
        self.assertIn("add-dial-code $Config --backup", ps1)
        self.assertIn('add-dial-code "$CONFIG" --backup', sh)
        self.assertRegex(ps1, r"would add \[server:7926\] -> \S+ to \$Config \(.*backup")

    def test_missing_file(self):
        self.assertTrue(svc.add_dial_code(self.ini))
        import configparser
        c = configparser.ConfigParser()
        c.read(self.ini)
        self.assertEqual(dict(c.items("server:7926")),
                         {"name": "Aether Online", "host": "127.0.0.1", "port": "20011", "handler": "transparent"})
        self.assertTrue(svc.remove_dial_code(self.ini))
        self.assertFalse(os.path.exists(self.ini))

    def test_after_netlink_rewrote_it(self):
        """netlink.py's config update rewrites the file through configparser, keeping local server sections."""
        import configparser
        with open(self.ini, "wb") as f:
            f.write(INI + OURS_OLD)
        svc.add_dial_code(self.ini)
        c = configparser.ConfigParser()
        c.read(self.ini)
        with open(self.ini, "w") as f:
            c.write(f)
        self.assertTrue(svc.remove_dial_code(self.ini))
        c = configparser.ConfigParser()
        c.read(self.ini)
        self.assertEqual(c.sections(), ["Metadata", "server:199420"])

    def test_written_in_place(self):
        """The same file (owner, mode) is written: a root routes job must not leave netlink.py a root-owned copy."""
        with open(self.ini, "wb") as f:
            f.write(INI)
        before = os.stat(self.ini)
        svc.add_dial_code(self.ini)
        self.assertEqual(os.stat(self.ini).st_ino, before.st_ino)


class CompanionPage(unittest.TestCase):
    """The service runs the helper with the companion page on 7926, served on a home-network address only."""

    def test_service_args(self):
        a = sb.build_parser().parse_args(svc.HELPER_ARGS)
        self.assertEqual((a.web_port, a.web_host, a.room, a.port), (7926, "auto", "-1", 20011))

    def test_every_default_install_keeps_the_line_60_s(self):
        """The call is held across a launch and a return (no redial): --keep-line 60 in every default command line."""
        self.assertEqual(sb.build_parser().parse_args(svc.HELPER_ARGS).keep_line, 60)
        for path in (os.path.join(HERE, "install.sh"), os.path.join(HERE, "install.ps1"), os.path.join(DREAMPI, "install.sh")):
            with open(path, encoding="utf-8") as f:
                self.assertIn("--web-host auto --keep-line 60", f.read(), path)

    def test_an_explicit_keep_line_after_the_double_dash_is_kept(self):
        got = []
        old = svc.run
        svc.run = lambda folder, args, manifest, source=None: got.append(args) or 0
        try:
            svc.main(["run", "--dir", HERE, "--", "--room", "-1", "--keep-line", "30"])
        finally:
            svc.run = old
        self.assertEqual(got, [["--room", "-1", "--keep-line", "30"]])

    def test_never_a_public_or_any_address(self):
        for ip in ("0.0.0.0", "8.8.8.8", "100.64.1.2", "203.0.113.5", "::"):
            self.assertFalse(sb.web_host_ok(ip), ip)
        for ip in ("192.168.50.96", "10.0.0.5", "172.16.3.4"):
            self.assertTrue(sb.web_host_ok(ip), ip)
        self.assertFalse(sb.web_client_ok("8.8.8.8"))
        self.assertFalse(sb.web_hostname_ok("evil.example.com"))
        ip = sb.lan_address()
        self.assertTrue(ip is None or sb.web_host_ok(ip), ip)


def bash():
    for b in ([r"C:\Program Files\Git\bin\bash.exe"] if os.name == "nt" else []) + ["bash"]:
        try:
            subprocess.check_output([b, "-c", "echo ok"])
            return b
        except (OSError, subprocess.CalledProcessError):
            pass
    return None


BASH = bash()


def posix(p):
    if os.name != "nt":
        return p
    out = subprocess.check_output([BASH, "-c", 'cygpath -u "$1" 2>/dev/null || echo "$1"', "_", p])
    return out.decode().strip()


STUBS = {
    "systemctl": 'echo "systemctl $*" >> "$STUBLOG"\n[ "$1" = show ] && echo "${STUB_MAINPID:-4242}"\nexit 0\n',
    "launchctl": 'echo "launchctl $*" >> "$STUBLOG"\n',
    "chown": 'echo "chown $*" >> "$STUBLOG"\n',
    "id": '[ "$1" = -u ] && { echo "${STUB_UID:-0}"; exit 0; }\nexec /usr/bin/id "$@"\n',
    "runuser": 'echo "runuser $1 $2 $4" >> "$STUBLOG"\n[ "$1" = -u ] && shift 2\n[ "$1" = -- ] && shift\nexec "$@"\n',
    "sleep": 'exit 0\n',
    "uname": 'echo "${STUB_UNAME:-Linux}"\n',
    "pgrep": 'exit ${STUB_PPPD:-1}\n',
    "ss": 'echo "${STUB_SS:-}"\n',
}


@unittest.skipUnless(BASH, "no bash")
class Installers(unittest.TestCase):
    """The shell installers in a mock root: stub systemctl / launchctl / chown / id, every path under a temp dir."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.bin = os.path.join(self.root, "bin")
        os.makedirs(self.bin)
        for name, body in STUBS.items():
            with open(os.path.join(self.bin, name), "w", newline="\n") as f:
                f.write("#!/bin/bash\n" + body)
            os.chmod(os.path.join(self.bin, name), 0o755)
        self.home = os.path.join(self.root, "home")
        self.units = os.path.join(self.root, "units")
        self.log = os.path.join(self.root, "stub.log")
        self.proc = os.path.join(self.root, "proc")
        self.rootlib = os.path.join(self.root, "rootlib")        # the root-owned copy the root jobs run
        self.rootstate = os.path.join(self.root, "rootstate")    # where they write routes_status.json
        for d in (self.home, self.units):
            os.makedirs(d)
        self.no_new_privs(1)

    def no_new_privs(self, v):
        """The running helper's /proc/<pid>/status as the installer reads it (the stub's MainPID is 4242)."""
        os.makedirs(os.path.join(self.proc, "4242"), exist_ok=True)
        with open(os.path.join(self.proc, "4242", "status"), "w", newline="\n") as f:
            f.write("Name:\tpython3\nUmask:\t0022\nNoNewPrivs:\t%d\nSeccomp:\t0\n" % v)

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_sh(self, script, *args, **env):
        e = dict(os.environ, AETHER_HOME=posix(self.home), AETHER_USER="pi", AETHER_UNITDIR=posix(self.units),
                 STUBLOG=posix(self.log), AETHER_PYTHON=posix(sys.executable), AETHER_PROC=posix(self.proc),
                 AETHER_ROOTLIB=posix(self.rootlib), AETHER_ROOTSTATE=posix(self.rootstate))
        e.update(env)
        cmd = 'export PATH="%s:$PATH"; exec bash "%s" "$@"' % (posix(self.bin), posix(script))
        p = subprocess.run([BASH, "-c", cmd, "_"] + list(args), env=e, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=120)
        return p.returncode, p.stdout.decode(errors="replace")

    def tree(self):
        out = {}
        for d, _, files in os.walk(self.root):
            for n in files:
                p = os.path.join(d, n)
                if p != self.log and not p.startswith(self.proc + os.sep):
                    with open(p, "rb") as f:
                        out[os.path.relpath(p, self.root)] = f.read()
        return out

    def calls(self):
        if not os.path.exists(self.log):
            return ""
        with open(self.log) as f:
            return f.read()

    def dreampi(self, ini_bytes=INI):
        dp = os.path.join(self.home, "dreampi")
        os.makedirs(dp)
        with open(os.path.join(dp, "netlink.py"), "w") as f:
            f.write("# stub\n")
        ini = os.path.join(dp, "netlink_config.ini")
        with open(ini, "wb") as f:
            f.write(ini_bytes)
        return ini

    def unit(self, name):
        p = os.path.join(self.units, name)
        if not os.path.exists(p):
            return None
        with open(p) as f:
            return f.read()

    def dry_run_changes_nothing(self):
        before = self.tree()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"), "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.calls(), "")
        return out

    def test_dreampi(self):
        """None present: our helper on 20011 room -1, our 7926 route, the routes guard; uninstall puts it all back."""
        ini = self.dreampi()
        out = self.dry_run_changes_nothing()
        self.assertIn("would: add [server:7926] -> 127.0.0.1:20011", out)
        self.assertRegex(out, r"companion page: (http://(10|127|172|192)\.[0-9.]+:7926/ \(home network only|off until)")
        self.assertIn("--web-port 7926 --web-host auto", out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        self.assertIn("companion page: ", out)
        dest = os.path.join(self.home, "aether-sbhelper")
        for n in ("sbhelper.py", "aether_service.py", os.path.join("themes", "aether.json")):   # the page's Aether look
            self.assertTrue(os.path.isfile(os.path.join(dest, n)), n)
        unit = self.unit("aether-sbhelper.service")
        self.assertIn("aether_service.py run -- --host 127.0.0.1 --port 20011 --udp-port 20011 --room -1 "
                      "--web-port 7926 --web-host auto --keep-line 60", unit)
        self.assertIn("User=pi", unit)
        status = posix(os.path.join(self.rootstate, "routes_status.json"))
        root_svc = posix(os.path.join(self.rootlib, "aether_service.py"))
        self.assertTrue(os.path.isfile(root_svc))
        for u in ("aether-routes.service", "aether-routes-check.service"):      # root runs nothing in the helper's folder
            self.assertIn(" %s ensure-routes %s --backup --status %s" % (root_svc, posix(ini), status), self.unit(u))
            self.assertNotIn(posix(dest), self.unit(u))
        self.assertIn("runuser -u pi sh", self.calls())                         # the helper's folder: written as its user
        self.assertIn("Before=dreampi.service", self.unit("aether-routes.service"))
        self.assertIn("PathChanged=%s" % posix(ini), self.unit("aether-routes.path"))
        self.assertIn("enable --now aether-routes.path", self.calls())
        # the 15-minute watchdog: the same check, in its own unit (not ordered before DreamPi), which may restart it
        timer = self.unit("aether-routes.timer")
        for line in ("OnBootSec=15min\n", "OnUnitActiveSec=15min\n", "Unit=aether-routes-check.service\n",
                     "WantedBy=timers.target\n"):
            self.assertIn(line, timer)
        check = self.unit("aether-routes-check.service")
        self.assertIn("ensure-routes %s --backup --status %s --restart-if-idle\n" % (posix(ini), status), check)
        self.assertNotIn("dreampi", check.split("[Service]")[0].replace("in %s" % posix(ini), ""))
        self.assertNotIn("--restart-if-idle", self.unit("aether-routes.service"))
        self.assertIn("enable --now aether-routes.timer", self.calls())
        self.assertIn("restart dreampi.service", self.calls())
        with open(ini, "rb") as f:
            self.assertEqual(sections(f.read())["server:7926"]["port"], "20011")
        open(self.log, "w").close()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))     # again: nothing to change, DreamPi left alone
        self.assertEqual(rc, 0, out)
        self.assertNotIn("restart dreampi.service", self.calls())
        with open(ini, "rb") as f:
            self.assertEqual(f.read().count(b"[server:7926]"), 1)
        rc, out = self.run_sh(os.path.join(DREAMPI, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        with open(ini, "rb") as f:
            self.assertEqual(f.read(), INI)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(os.listdir(self.units), [])
        self.assertFalse(os.path.exists(self.rootlib) or os.path.exists(self.rootstate))

    def test_dreampi_root_runs_only_the_root_copy(self):
        """A helper that rewrote its own aether_service.py: the root jobs, an update and uninstall never run that file,
        links it planted at routes_status.json(.tmp) are not written through, and the old status file goes."""
        ini = self.dreampi()
        dest = os.path.join(self.home, "aether-sbhelper")
        mark, victim = os.path.join(self.root, "ran-as-root"), os.path.join(self.root, "victim")
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)

        def plant():
            with open(os.path.join(dest, "aether_service.py"), "w") as f:
                f.write("open(%r, 'w').close()\n" % mark)
            with open(victim, "w") as f:
                f.write("untouched\n")
            for n in ("routes_status.json", "routes_status.json.tmp"):      # .tmp: what the writer opens first
                if os.path.lexists(os.path.join(dest, n)):
                    os.remove(os.path.join(dest, n))
                if os.name != "nt":
                    os.symlink(victim, os.path.join(dest, n))
        for planted in (False, True):            # the links alone (the real script would write through them), then both
            plant()
            if not planted:
                shutil.copy(os.path.join(HERE, "aether_service.py"), os.path.join(dest, "aether_service.py"))
            for u in ("aether-routes.service", "aether-routes-check.service"):
                cmd = [ln for ln in self.unit(u).splitlines() if ln.startswith("ExecStart=")][0][len("ExecStart="):]
                self.assertEqual(self.run_cmd(cmd)[0], 0)
            with open(victim) as f:
                self.assertEqual(f.read(), "untouched\n")
            self.assertFalse(os.path.exists(mark))
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))               # an update over it
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.lexists(os.path.join(dest, "routes_status.json")))
        plant()
        rc, out = self.run_sh(os.path.join(DREAMPI, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(mark))
        with open(victim) as f:
            self.assertEqual(f.read(), "untouched\n")
        with open(ini, "rb") as f:
            self.assertEqual(f.read(), INI)

    SANDBOX = ("NoNewPrivileges=yes", "ProtectSystem=strict", "PrivateTmp=yes", "ProtectKernelTunables=yes",
               "ProtectKernelModules=yes", "ProtectControlGroups=yes", "RestrictSUIDSGID=yes", "LockPersonality=yes")

    def sandbox(self):
        return self.unit(os.path.join("aether-sbhelper.service.d", "hardening.conf"))

    def assert_sandboxed(self, out):
        conf = self.sandbox()
        self.assertIsNotNone(conf, out)
        self.assertTrue(conf.startswith("[Service]\n"), conf)
        for line in self.SANDBOX + ("ReadWritePaths=%s" % posix(os.path.join(self.home, "aether-sbhelper")),):
            self.assertIn(line + "\n", conf)
        calls = self.calls()
        self.assertLess(calls.index("daemon-reload"), calls.rindex("restart aether-sbhelper.service"))
        self.assertIn("helper sandboxed (NoNewPrivs 1;", out)

    def test_dreampi_sandbox(self):
        """R11's drop-in: the helper writes only in its folder; kept once the running helper shows NoNewPrivs 1."""
        self.dreampi()
        out = self.dry_run_changes_nothing()
        self.assertIn("would write %s" % posix(os.path.join(self.units, "aether-sbhelper.service.d", "hardening.conf")),
                      out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        self.assert_sandboxed(out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(os.listdir(self.units), [])

    def test_dreampi_sandbox_rolled_back(self):
        """The helper does not run sandboxed (an old systemd): the drop-in goes, the helper restarts without it, and
        the installer says so."""
        self.dreampi()
        self.no_new_privs(0)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        self.assertIsNone(self.sandbox())
        self.assertFalse(os.path.exists(os.path.join(self.units, "aether-sbhelper.service.d")))
        self.assertIn("sandbox rolled back", out)
        calls = self.calls()
        self.assertGreater(calls.rindex("restart aether-sbhelper.service"), calls.rindex("daemon-reload"))
        self.assertEqual(calls.count("restart aether-sbhelper.service"), 2)

    def test_dreampi_sandbox_needs_the_service_active(self):
        self.dreampi()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"), STUB_MAINPID="0")
        self.assertIsNone(self.sandbox())
        self.assertIn("sandbox rolled back", out)

    def test_dreampi_sandbox_keeps_other_drop_ins(self):
        self.dreampi()
        self.no_new_privs(0)
        d = os.path.join(self.units, "aether-sbhelper.service.d")
        os.makedirs(d)
        with open(os.path.join(d, "local.conf"), "w") as f:
            f.write("[Service]\nEnvironment=X=1\n")
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(sorted(os.listdir(d)), ["local.conf"])

    def test_dreampi_dry_run_lists_the_watchdog(self):
        self.dreampi()
        out = self.dry_run_changes_nothing()
        self.assertIn("aether-routes.timer and ", out)
        self.assertIn("would: systemctl enable --now aether-routes.timer", out)

    def test_dreampi_watchdog_puts_routes_back(self):
        """netlink.py rewrote the file without our block: the timer's check puts it back and records when."""
        ini = self.dreampi()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        status = os.path.join(self.rootstate, "routes_status.json")
        check = [ln for ln in self.unit("aether-routes-check.service").splitlines() if ln.startswith("ExecStart=")][0]
        cmd = check[len("ExecStart="):]
        with open(status) as f:                                      # the install's own check: in place, none put back
            st = json.load(f)
        self.assertEqual((st["ok"], "last_restore" in st), (True, False))
        os.remove(status)
        rc, out = self.run_cmd(cmd)                                   # nothing to do: a check, no restore
        self.assertEqual(rc, 0, out)
        with open(status) as f:
            st = json.load(f)
        self.assertTrue(st["ok"])
        self.assertNotIn("last_restore", st)
        with open(ini, "wb") as f:                                   # netlink.py's rewrite drops our block
            f.write(INI)
        rc, out = self.run_cmd(cmd)
        self.assertEqual(rc, 0, out)
        self.assertIn("done: add [server:7926] -> 127.0.0.1:20011", out)
        self.assertRegex(out, r"dreampi: (restarted|not running)")   # stubs on a POSIX host, none on Windows
        with open(ini, "rb") as f:
            self.assertEqual(sections(f.read())["server:7926"]["port"], "20011")
        with open(status) as f:
            st = json.load(f)
        self.assertEqual(st["restored"], ["add [server:7926] -> 127.0.0.1:20011"])
        self.assertGreaterEqual(st["last_restore"], st["last_check"] - 1)
        if os.name != "nt":
            self.assertIn("systemctl restart dreampi.service", self.calls())
        restored_at = st["last_restore"]
        rc, out = self.run_cmd(cmd)                                   # in place again: checked, not restored
        with open(status) as f:
            st = json.load(f)
        self.assertEqual(st["last_restore"], restored_at)
        self.assertNotIn("dreampi:", out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        for u in ("aether-routes.timer", "aether-routes-check.service"):
            self.assertIn("disable --now %s" % u, self.calls())
        self.assertLess(self.calls().index("disable --now aether-routes.timer"),
                        self.calls().index("disable --now aether-routes.path"))
        self.assertEqual(os.listdir(self.units), [])

    def run_cmd(self, cmd):
        e = dict(os.environ, STUBLOG=posix(self.log))
        p = subprocess.run([BASH, "-c", 'export PATH="%s:$PATH"; %s' % (posix(self.bin), cmd)], env=e,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        return p.returncode, p.stdout.decode(errors="replace")

    def test_dreampi_migrates_our_old_install(self):
        """The user's DreamPi: our [server:199469] -> 20069 and our aether-sbhelper.service on 20069 room 69."""
        ini = self.dreampi(INI + OURS_OLD)
        with open(os.path.join(self.units, "aether-sbhelper.service"), "w") as f:
            f.write("ExecStart=/usr/bin/python3 -u x/aether_service.py run -- --port 20069 --room 69\n")
        out = self.dry_run_changes_nothing()
        self.assertIn("would: repoint [server:199469] from port 20069 to 20011", out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        with open(ini, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(INI))
        got = sections(data)
        self.assertEqual((got["server:7926"]["port"], got["server:199469"]["port"]), ("20011", "20011"))
        self.assertIn("--port 20011 --udp-port 20011 --room -1", self.unit("aether-sbhelper.service"))
        self.assertIn("--backup --old", self.unit("aether-routes.service"))     # 199469 is put back too
        baks = [n for n in os.listdir(os.path.dirname(ini)) if n.startswith("netlink_config.ini.bak-aether-")]
        self.assertEqual(len(baks), 1)
        with open(os.path.join(os.path.dirname(ini), baks[0]), "rb") as f:
            self.assertEqual(f.read(), INI + OURS_OLD)

    def test_dreampi_reuses_r11s_helper(self):
        """R11's switchboard helper is there (its 7926 route, sbhelper.service): it is the one helper. Ours is not run,
        an old one of ours is removed, R11's route and unit are not touched; our old 199469 points at his helper."""
        ini = self.dreampi(INI + R11_7926 + OURS_OLD)
        r11_unit = "[Service]\nExecStart=/usr/bin/python3 -u /home/pi/sbhelper/sbhelper.py --host 127.0.0.1 --port 20011\n"
        with open(os.path.join(self.units, "sbhelper.service"), "w") as f:
            f.write(r11_unit)
        with open(os.path.join(self.units, "aether-sbhelper.service"), "w") as f:
            f.write("ExecStart=old ours\n")
        os.makedirs(os.path.join(self.units, "aether-sbhelper.service.d"))
        with open(os.path.join(self.units, "aether-sbhelper.service.d", "hardening.conf"), "w") as f:
            f.write("[Service]\nNoNewPrivileges=yes\n")
        out = self.dry_run_changes_nothing()
        self.assertIn("is reused", out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.unit("sbhelper.service"), r11_unit)
        self.assertIsNone(self.unit("aether-sbhelper.service"))
        self.assertIn("disable --now aether-sbhelper.service", self.calls())
        self.assertNotIn("restart aether-sbhelper", self.calls())
        self.assertIsNone(self.sandbox())
        self.assertFalse(os.path.exists(os.path.join(self.home, "aether-sbhelper", "sbhelper.py")))
        with open(ini, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(INI + R11_7926))
        self.assertEqual(sections(data)["server:199469"]["port"], "20011")
        rc, out = self.run_sh(os.path.join(DREAMPI, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        with open(ini, "rb") as f:
            self.assertEqual(f.read(), INI + R11_7926)                  # R11's route stays
        self.assertEqual(os.listdir(self.units), ["sbhelper.service"])

    def test_dreampi_refuses_7926_elsewhere(self):
        far = INI + R11_7926.replace(b"127.0.0.1", b"far.example.net")
        ini = self.dreampi(far)
        before = self.tree()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.tree(), before)
        with open(ini, "rb") as f:
            self.assertEqual(f.read(), far)

    def test_linux_pc(self):
        nl = os.path.join(self.root, "tunnel")
        os.makedirs(nl)
        ini = os.path.join(nl, "netlink_config.ini")
        with open(ini, "wb") as f:
            f.write(INI)
        script = os.path.join(HERE, "install.sh")
        before = self.tree()
        rc, out = self.run_sh(script, "--dry-run", "--netlink-dir", posix(nl))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree(), before)
        rc, out = self.run_sh(script, "--netlink-dir", posix(nl))
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.units, "aether-sbhelper.service")) as f:
            unit = f.read()
        self.assertIn("aether_service.py run", unit)
        self.assertIn("enable --now aether-sbhelper.service", self.calls())
        self.assert_sandboxed(out)
        with open(ini, "rb") as f:
            self.assertEqual(f.read().count(b"[server:7926]"), 1)
        rc, out = self.run_sh(os.path.join(HERE, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree(), before)

    KEPT = {"netlink_player.txt": b"Wary\n", "sbhelper_state.json": b'{"room": 3}\n',
            "aether_service_status.json": b'{"result": "current"}\n', "routes_status.json": b'{"ok": true}\n'}

    def update_over_an_older_install(self, install, moved=()):
        """Update helper over an install from before (the user, 2026-12-14): this build's aether_service.py goes in and
        the service is restarted with it; no update_source is written (the service's default, R11's main, applies), one
        written by hand stays; the player's name and the helper's state stay."""
        dest = os.path.join(self.home, "aether-sbhelper")
        os.makedirs(dest)
        with open(os.path.join(dest, "aether_service.py"), "wb") as f:
            f.write(b'DEFAULT_SOURCE = "aether"\n')                           # an older service
        for n, b in self.KEPT.items():
            with open(os.path.join(dest, n), "wb") as f:
                f.write(b)
        rc, out = install()
        self.assertEqual(rc, 0, out)
        with open(os.path.join(HERE, "aether_service.py"), "rb") as a, \
                open(os.path.join(dest, "aether_service.py"), "rb") as b:
            self.assertEqual(b.read(), a.read())
        self.assertIn("restart aether-sbhelper.service", self.calls())
        self.assertFalse(os.path.exists(os.path.join(dest, svc.SOURCE_FILE)))
        for n, b in self.KEPT.items():
            if n in moved:
                self.assertFalse(os.path.exists(os.path.join(dest, n)), n)
                continue
            with open(os.path.join(dest, n), "rb") as f:
                self.assertEqual(f.read(), b, n)
        with open(os.path.join(dest, svc.SOURCE_FILE), "wb") as f:
            f.write(b"aether\n")
        rc, out = install()
        self.assertEqual(rc, 0, out)
        with open(os.path.join(dest, svc.SOURCE_FILE), "rb") as f:
            self.assertEqual(f.read(), b"aether\n")

    def test_dreampi_update_over_an_older_install(self):
        self.dreampi()
        self.update_over_an_older_install(lambda: self.run_sh(os.path.join(DREAMPI, "install.sh")),
                                          moved=("routes_status.json",))     # root's own file now, outside the folder
        with open(os.path.join(self.rootstate, "routes_status.json")) as f:
            self.assertTrue(json.load(f)["ok"])

    def test_linux_pc_update_over_an_older_install(self):
        nl = os.path.join(self.root, "tunnel")
        os.makedirs(nl)
        with open(os.path.join(nl, "netlink_config.ini"), "wb") as f:
            f.write(INI)
        self.update_over_an_older_install(lambda: self.run_sh(os.path.join(HERE, "install.sh"), "--netlink-dir",
                                                              posix(nl)))

    def test_mac(self):
        nl = os.path.join(self.root, "tunnel")
        os.makedirs(nl)
        script = os.path.join(HERE, "install.sh")
        before = self.tree()
        rc, out = self.run_sh(script, "--netlink-dir", posix(nl), STUB_UNAME="Darwin", STUB_UID="501")
        self.assertEqual(rc, 0, out)
        plist = os.path.join(self.home, "Library", "LaunchAgents", "net.aether.sbhelper.plist")
        with open(plist) as f:
            p = f.read()
        self.assertIn("<string>run</string>", p)
        self.assertIn("<key>KeepAlive</key>", p)
        self.assertIn("launchctl bootstrap gui/501", self.calls())
        self.assertTrue(os.path.isfile(os.path.join(nl, "netlink_config.ini")))
        rc, out = self.run_sh(os.path.join(HERE, "uninstall.sh"), STUB_UNAME="Darwin", STUB_UID="501")
        self.assertEqual(rc, 0, out)
        self.assertIn("launchctl bootout gui/501", self.calls())
        after = self.tree()
        self.assertEqual(after, before)


class Watchdog(unittest.TestCase):
    """--restart-if-idle: DreamPi is restarted only when it runs, no call is up, and a route was put back."""

    def fake(self, pppd=False, active=True, pid="812", ss=""):
        self.ran = []

        def run(cmd):
            self.ran.append(" ".join(cmd))
            if cmd[0] == "pgrep":
                return (0 if pppd else 1), ""
            if cmd[:2] == ["systemctl", "is-active"]:
                return (0 if active else 3), ""
            if cmd[:2] == ["systemctl", "show"]:
                return 0, pid + "\n"
            if cmd[0] == "ss":
                return 0, ss
            return 0, ""
        return run

    def test_idle_restarts(self):
        self.assertEqual(svc.restart_dreampi_if_idle(self.fake()), "restarted")
        self.assertIn("systemctl restart dreampi.service", self.ran)

    def test_call_up_waits(self):
        for kw in ({"pppd": True}, {"ss": 'ESTAB 0 0 1.2.3.4:1 5.6.7.8:2 users:(("python3",pid=812,fd=7))'},
                   {"ss": 'UNCONN 0 0 0.0.0.0:65433 0.0.0.0:* users:(("python3",pid=812,fd=9))'}):
            self.assertEqual(svc.restart_dreampi_if_idle(self.fake(**kw)), "call up", kw)
            self.assertNotIn("systemctl restart dreampi.service", self.ran)

    def test_another_process_is_not_dreampi(self):
        run = self.fake(ss='ESTAB 0 0 a:1 b:2 users:(("sshd",pid=8120,fd=3))')
        self.assertEqual(svc.restart_dreampi_if_idle(run), "restarted")

    def test_not_running_is_left(self):
        self.assertEqual(svc.restart_dreampi_if_idle(self.fake(active=False)), "not running")
        self.assertNotIn("systemctl restart dreampi.service", self.ran)

    def test_missing_tools(self):
        """No systemctl at all (not a DreamPi): nothing is restarted."""
        self.assertEqual(svc.run_cmd(["aether-no-such-command-x"]), (127, ""))

    def test_cli_restarts_only_after_a_restore(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        ini, st = os.path.join(d, "netlink_config.ini"), os.path.join(d, "routes_status.json")
        with open(ini, "wb") as f:
            f.write(INI)
        calls = []
        real = svc.restart_dreampi_if_idle
        svc.restart_dreampi_if_idle = lambda run=None: calls.append(1) or "restarted"
        self.addCleanup(setattr, svc, "restart_dreampi_if_idle", real)
        for _ in range(2):
            self.assertEqual(svc.main(["ensure-routes", ini, "--status", st, "--restart-if-idle"]), 0)
        self.assertEqual(calls, [1])                    # the first put the route in; the second found it there
        with open(st) as f:
            s = json.load(f)
        self.assertEqual((s["restart"], s["ok"], s["helper"]), ("restarted", True, "ours"))
        self.assertEqual(svc.main(["ensure-routes", ini, "--status", st, "--dry-run"]), 0)
        with open(ini, "wb") as f:
            f.write(INI + R11_7926.replace(b"127.0.0.1", b"far.example.net"))
        self.assertEqual(svc.main(["ensure-routes", ini, "--status", st, "--restart-if-idle"]), 3)
        with open(st) as f:
            self.assertFalse(json.load(f)["ok"])
        self.assertEqual(calls, [1])


GOOD_HELPER = b"""import json, os, sys, time
a = sys.argv
d = os.path.dirname(os.path.abspath(a[a.index("--state-file") + 1]))
with open(os.path.join(d, "sbhelper_status.json"), "w") as f:
    json.dump({"state": "idle", "version": 9, "pid": os.getpid(), "t": time.time()}, f)
time.sleep(60)
"""
DEAD_HELPER = b"import sys\nsys.exit(4)\n"
SILENT_HELPER = b"import time\ntime.sleep(60)\n"


class Gh:
    """GitHub as R11Updater reads it: the branch's commit, the file's blob SHA at it, the raw file."""
    COMMIT = "c0ffee" + "0" * 34

    def __init__(self, data, path=svc.R11_HELPER_PATH, blob=None):
        self.web = {
            svc.GITHUB_API + svc.R11_REPO + "/commits/" + svc.R11_BRANCH: json.dumps({"sha": self.COMMIT}).encode(),
            "%s%s/contents/%s?ref=%s" % (svc.GITHUB_API, svc.R11_REPO, path, self.COMMIT):
                json.dumps({"sha": blob or svc.git_blob_sha(data)}).encode(),
            "%s%s/%s/%s" % (svc.GITHUB_RAW, svc.R11_REPO, self.COMMIT, path): data,
        }
        self.fetched = []

    def __call__(self, url):
        self.fetched.append(url)
        if url not in self.web:
            raise OSError("404")
        return self.web[url]


HDR = b"VERSION = 7\nMIN_SATURN_VERSION = 1\nLOBBY_SATURN_VERSION = 5\n"   # what a real sbhelper.py says


class R11Source(unittest.TestCase):
    """The r11 update source, ready but off: verified (blob SHA, py_compile, self-test) before it is used."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.helper = os.path.join(self.dir, "sbhelper.py")
        with open(self.helper, "wb") as f:
            f.write(OLD)
        self.tests = []

    def up(self, gh, selftest_result=None):
        def selftest(data):
            self.tests.append(data)
            return selftest_result
        return svc.R11Updater(self.dir, fetch=gh, selftest=selftest)

    def helper_bytes(self):
        with open(self.helper, "rb") as f:
            return f.read()

    def test_git_blob_sha_is_gits(self):
        self.assertEqual(svc.git_blob_sha(b""), "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")
        self.assertEqual(svc.git_blob_sha(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")

    def test_the_channel_by_default(self):
        """2026-12-15 (the merge): the helper follows the channel (online/channel.json on Aether's main: its branch and
        the helper's path there), as the Card Manager's feed does; r11 and aether stay as opt-ins."""
        self.assertEqual(svc.configured_source(self.dir), "channel")
        self.assertIsInstance(svc.updater_for(svc.configured_source(self.dir), self.dir), svc.ChannelUpdater)
        self.assertNotIsInstance(svc.updater_for("aether", self.dir), svc.R11Updater)
        self.assertEqual(svc.CHECK_S, 900)          # 4 checks an hour: 12 of GitHub's 60 unauthenticated requests
        for word, want in ((b"AETHER", "aether"), (b"channel", "channel"), (b"someone-else", "channel")):
            with open(os.path.join(self.dir, svc.SOURCE_FILE), "wb") as f:
                f.write(word)
            self.assertEqual(svc.configured_source(self.dir), want)

    def test_an_r11_install_moves_to_the_channel(self):
        """Rudger's switchboard repository is archived (2026-12-17): an install on the r11 source follows the channel
        from now on, and its update_source file says so."""
        with open(os.path.join(self.dir, svc.SOURCE_FILE), "wb") as f:
            f.write(b"r11\n")
        self.assertEqual(svc.configured_source(self.dir), "channel")
        with open(os.path.join(self.dir, svc.SOURCE_FILE), "rb") as f:
            self.assertEqual(f.read().strip(), b"channel")
        self.assertEqual(svc.configured_source(self.dir, "r11"), "channel")
        self.assertIsInstance(svc.updater_for("r11", self.dir), svc.ChannelUpdater)

    def test_no_text_says_updates_follow_aethers_pin_by_default_or_hourly(self):
        """c79e58f8 made R11's main the default, checked every 15 minutes: what the service and its installers say."""
        out = subprocess.check_output([sys.executable, os.path.join(HERE, "aether_service.py"), "run", "--help"])
        self.assertIn(b"else channel", out.replace(b"\r\n", b" ").replace(b"\n", b" "))
        for f in (os.path.join(HERE, "aether_service.py"), os.path.join(HERE, "README.md"),
                  os.path.join(HERE, "install.sh"), os.path.join(HERE, "install.ps1"), os.path.join(DREAMPI, "install.sh")):
            with open(f, encoding="utf-8") as fh:
                text = fh.read()
            for stale in ("hourly", "within an hour", "the default: our pin", "RELEASE.json", "aether_service.py manifest"):
                self.assertNotIn(stale, text, "%s: %s" % (os.path.basename(f), stale))

    def test_verified_then_swapped(self):
        good = HDR + b"print('ok')\n"
        self.assertEqual(self.up(Gh(good)).check(lambda: False), "swapped")
        self.assertEqual(self.helper_bytes(), good)
        with open(self.helper + ".prev", "rb") as f:
            self.assertEqual(f.read(), OLD)
        self.assertEqual(self.tests, [good])
        self.assertEqual(self.up(Gh(good)).check(lambda: False), "current")

    def test_blob_mismatch_not_used(self):
        good = b"VERSION = 9\n"
        gh = Gh(good)
        raw = [u for u in gh.web if u.startswith(svc.GITHUB_RAW)][0]
        gh.web[raw] = b"VERSION = 8\n"                     # one byte flipped on the way
        self.assertEqual(self.up(gh).check(lambda: False), "blob mismatch")
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertFalse(os.path.exists(self.helper + ".prev"))
        self.assertEqual(self.tests, [])

    def test_compile_failure_not_used(self):
        bad = HDR + b"def broken(:\n"
        self.assertEqual(self.up(Gh(bad)).check(lambda: False), "compile failed")
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(self.tests, [])

    def test_self_test_failure_not_used(self):
        self.assertEqual(self.up(Gh(HDR + b"x = 1\n"), "it stopped").check(lambda: False), "self-test failed")
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertFalse(os.path.exists(self.helper + ".prev"))

    def test_a_helper_that_no_longer_serves_aether_is_not_used(self):
        """2026-12-10 (the user): users' helpers follow R11's main, and a change there must never break the Aether build
        on their cards. Before a new helper replaces the running one it must still serve Aether's Saturn protocol
        (online/sbc.h SB_VERSION, AETHER_SATURN_VERSION here): MIN_SATURN_VERSION <= it <= LOBBY_SATURN_VERSION's world,
        VERSION >= AETHER_HELPER_MIN (rooms), and, once R11's helper names one, AETHER_COMPAT equal to ours. Anything
        else is refused (logged, not swapped) and the running helper stays."""
        for bad, why in ((b"VERSION = 7\nMIN_SATURN_VERSION = 6\nLOBBY_SATURN_VERSION = 5\n", "MIN_SATURN_VERSION"),
                         (b"VERSION = 6\nMIN_SATURN_VERSION = 1\nLOBBY_SATURN_VERSION = 5\n", "VERSION"),
                         (b"MIN_SATURN_VERSION = 1\n", "VERSION"),
                         (HDR + b"AETHER_COMPAT = %d\n" % (svc.AETHER_COMPAT + 1), "AETHER_COMPAT")):
            self.tests = []
            with self.assertLogs("aether", "WARNING") as logs:
                self.assertEqual(self.up(Gh(bad)).check(lambda: False), "incompatible", bad)
            self.assertIn(why, "\n".join(logs.output))
            self.assertEqual(self.helper_bytes(), OLD)
            self.assertEqual(self.tests, [])                 # never started
        self.assertEqual(self.up(Gh(HDR + b"AETHER_COMPAT = %d\n" % svc.AETHER_COMPAT)).check(lambda: False), "swapped")

    def test_aethers_saturn_version_is_the_oldest_menu_still_served(self):
        """Beta 5/6's menus send 5: a helper that needs more must not replace the running one, even when this build's
        online/sbc.h SB_VERSION is newer."""
        with open(os.path.join(ONLINE, "sbc.h"), "rb") as f:
            m = re.search(rb"#define SB_VERSION\s+(\d+)", f.read())
        self.assertEqual(svc.AETHER_SATURN_VERSION, 5)
        self.assertLessEqual(svc.AETHER_SATURN_VERSION, int(m.group(1)))
        self.assertEqual(svc.incompatible(b"VERSION = 7\nMIN_SATURN_VERSION = 1\nLOBBY_SATURN_VERSION = 6\n"),
                         "LOBBY_SATURN_VERSION 6 is above Aether's 5")

    def test_busy_waits(self):
        gh = Gh(b"x = 2\n")
        self.assertEqual(self.up(gh).check(lambda: True), "busy")
        self.assertFalse(any(u.startswith(svc.GITHUB_RAW) for u in gh.fetched))
        self.assertEqual(self.helper_bytes(), OLD)

    def test_not_there_yet(self):
        gh = Gh(b"x = 3\n", path="elsewhere/sbhelper.py")          # the file is not where we expect it
        self.assertEqual(self.up(gh).check(lambda: False), "no manifest")
        gh = Gh(b"x = 3\n")
        gh.web[svc.GITHUB_API + svc.R11_REPO + "/commits/main"] = b"{}"
        self.assertEqual(self.up(gh).check(lambda: False), "no manifest")
        self.assertEqual(self.helper_bytes(), OLD)

    def test_rolled_back_when_it_does_not_start_and_not_tried_again(self):
        good = HDR + b"x = 4\n"
        up = self.up(Gh(good))
        children, now = [], [1000.0]

        def popen(cmd, cwd):
            children.append(Child(cmd, cwd))
            return children[-1]
        r = svc.Runner(self.dir, ["--port", "20011", "--room", "-1"], up, popen=popen, clock=lambda: now[0],
                       source="r11")
        r.tick()
        with open(os.path.join(self.dir, svc.STATUS_FILE), "w") as f:
            json.dump({"state": "idle", "version": 7, "pid": 1, "t": now[0]}, f)
        now[0] += svc.CHECK_S + 1
        with self.assertLogs("aether", "INFO") as logs:
            r.tick()                                    # swapped and restarted
            self.assertEqual(len(children), 2)
            children[1].code = 1                        # the new one dies at once
            now[0] += 1
            r.tick()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertTrue(any("rolled back" in m and "it stopped (exit 1)" in m for m in logs.output), logs.output)
        with open(os.path.join(self.dir, svc.SERVICE_STATUS)) as f:
            st = json.load(f)
        self.assertEqual((st["source"], st["result"], st["room"]), ("r11", "swapped", "-1"))
        self.assertEqual(st["last_rollback"]["why"], "it stopped (exit 1)")
        self.assertEqual(self.up(Gh(good)).check(lambda: False), "refused before")
        self.assertEqual(self.helper_bytes(), OLD)

    def test_rolled_back_when_silent(self):
        up = self.up(Gh(HDR + b"x = 5\n"))
        children, now = [], [1000.0]
        r = svc.Runner(self.dir, [], up, popen=lambda c, cwd: children.append(Child(c, cwd)) or children[-1],
                       clock=lambda: now[0], source="r11")
        r.tick()
        with open(os.path.join(self.dir, svc.STATUS_FILE), "w") as f:
            json.dump({"state": "idle", "t": now[0]}, f)
        now[0] += svc.CHECK_S + 1
        r.tick()
        now[0] += svc.HEALTH_S + 1
        with self.assertLogs("aether", "WARNING") as logs:
            r.tick()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertIn("it said nothing for %d s" % svc.HEALTH_S, "\n".join(logs.output))


class ChannelSource(unittest.TestCase):
    """The channel source: online/channel.json on Aether's main names the branch and the helper's path; the helper at
    that branch's head is verified as R11Updater verifies (blob SHA, compat, compile, self-test) before it is used."""
    BRANCH = "next-1"

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.helper = os.path.join(self.dir, "sbhelper.py")
        with open(self.helper, "wb") as f:
            f.write(OLD)

    def gh(self, data, channel=None, branch=None, path="online/helper/sbhelper.py"):
        branch = branch or self.BRANCH
        ch = dict(svc.DEFAULT_CHANNEL, branch=branch, helper=path) if channel is None else channel
        g = Gh.__new__(Gh)
        g.fetched = []
        g.web = {
            svc.CHANNEL_URL: json.dumps(ch).encode() if isinstance(ch, dict) else ch,
            svc.GITHUB_API + svc.AETHER_REPO + "/commits/" + branch: json.dumps({"sha": Gh.COMMIT}).encode(),
            "%s%s/contents/%s?ref=%s" % (svc.GITHUB_API, svc.AETHER_REPO, path, Gh.COMMIT):
                json.dumps({"sha": svc.git_blob_sha(data)}).encode(),
            "%s%s/%s/%s" % (svc.GITHUB_RAW, svc.AETHER_REPO, Gh.COMMIT, path): data,
        }
        return g

    def up(self, gh, selftest_result=None):
        return svc.ChannelUpdater(self.dir, fetch=gh, selftest=lambda data: selftest_result)

    def helper_bytes(self):
        with open(self.helper, "rb") as f:
            return f.read()

    def test_the_built_in_channel_is_the_repositorys_channel_file(self):
        with open(os.path.join(ONLINE, "channel.json"), encoding="utf-8") as f:
            self.assertEqual(svc.DEFAULT_CHANNEL, json.load(f))
        self.assertEqual(svc.CHANNEL_URL, "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/channel.json")
        self.assertEqual(svc.AETHER_REPO, "likeagfeld/Aether")

    def test_the_channels_branch_and_path_are_followed_and_the_channel_kept(self):
        good = HDR + b"print('ok')\n"
        gh = self.gh(good)
        self.assertEqual(self.up(gh).check(lambda: False), "swapped")
        self.assertEqual(self.helper_bytes(), good)
        self.assertIn(svc.GITHUB_API + svc.AETHER_REPO + "/commits/" + self.BRANCH, gh.fetched)
        self.assertFalse(any("R11/switchboard" in u for u in gh.fetched))
        with open(os.path.join(self.dir, svc.CHANNEL_FILE), "rb") as f:
            self.assertEqual(svc.parse_channel(f.read())["branch"], self.BRANCH)
        gh2 = self.gh(good)                         # main unreachable: the kept channel still names the branch
        del gh2.web[svc.CHANNEL_URL]
        self.assertEqual(self.up(gh2).check(lambda: False), "current")
        self.assertIn(svc.GITHUB_API + svc.AETHER_REPO + "/commits/" + self.BRANCH, gh2.fetched)

    def test_no_channel_and_none_kept_is_the_built_in_one(self):
        gh = self.gh(HDR + b"x = 1\n", branch="AO")
        del gh.web[svc.CHANNEL_URL]
        self.assertEqual(self.up(gh).check(lambda: False), "swapped")
        self.assertIn(svc.GITHUB_API + svc.AETHER_REPO + "/commits/AO", gh.fetched)

    def test_a_channel_that_does_not_read_is_not_used_or_kept(self):
        for bad in (b"not json", json.dumps(dict(svc.DEFAULT_CHANNEL, branch="../x")).encode(),
                    json.dumps(dict(svc.DEFAULT_CHANNEL, helper="https://example.com/sbhelper.py")).encode(),
                    json.dumps(dict(svc.DEFAULT_CHANNEL, format=2)).encode()):
            self.assertIsNone(svc.parse_channel(bad))
            gh = self.gh(HDR + b"x = 2\n", channel=bad, branch="AO")
            self.up(gh).check(lambda: False)
            self.assertIn(svc.GITHUB_API + svc.AETHER_REPO + "/commits/AO", gh.fetched)
            self.assertFalse(os.path.exists(os.path.join(self.dir, svc.CHANNEL_FILE)))
            with open(self.helper, "wb") as f:
                f.write(OLD)

    def test_the_same_gates_as_r11s(self):
        bad = HDR + b"AETHER_COMPAT = %d\n" % (svc.AETHER_COMPAT + 1)
        self.assertEqual(self.up(self.gh(bad)).check(lambda: False), "incompatible")
        self.assertEqual(self.up(self.gh(HDR + b"def broken(:\n")).check(lambda: False), "compile failed")
        self.assertEqual(self.up(self.gh(HDR + b"x = 3\n"), "it stopped").check(lambda: False), "self-test failed")
        self.assertEqual(self.up(self.gh(HDR + b"x = 4\n")).check(lambda: True), "busy")
        g = self.gh(HDR + b"x = 5\n")
        raw = [u for u in g.web if u.startswith(svc.GITHUB_RAW + svc.AETHER_REPO + "/" + Gh.COMMIT)][0]
        g.web[raw] = HDR + b"x = 6\n"
        self.assertEqual(self.up(g).check(lambda: False), "blob mismatch")
        self.assertEqual(self.helper_bytes(), OLD)


class SelfTest(unittest.TestCase):
    """The self-test runs the candidate alone in a temporary folder on spare loopback ports."""

    def test_good_helper_passes(self):
        self.assertIsNone(svc.self_test(GOOD_HELPER, timeout=20))

    def test_dead_helper_fails(self):
        self.assertEqual(svc.self_test(DEAD_HELPER, timeout=20), "the self-test helper stopped (exit 4)")

    def test_silent_helper_fails(self):
        self.assertEqual(svc.self_test(SILENT_HELPER, timeout=1), "the self-test helper said nothing for 1 s")

    def test_our_helper_passes(self):
        """The real sbhelper.py, as a release would be checked, says idle alone on loopback."""
        with open(os.path.join(SB_DIR, "sbhelper.py"), "rb") as f:
            self.assertIsNone(svc.self_test(f.read(), timeout=30))


class ServiceStatus(unittest.TestCase):
    def test_status_command(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        with open(os.path.join(d, "sbhelper.py"), "wb") as f:
            f.write(b"VERSION = 7\n")
        with open(os.path.join(d, svc.ROUTES_STATUS), "w") as f:
            json.dump({"ok": True, "last_check": 5.0}, f)
        r = svc.Runner(d, svc.HELPER_ARGS, svc.Updater(d, fetch=lambda u: (_ for _ in ()).throw(OSError("off"))),
                       popen=lambda c, cwd: Child(c, cwd), clock=lambda: 9.0)
        r.tick()
        with open(os.path.join(d, svc.STATUS_FILE), "w") as f:
            json.dump({"state": "idle", "version": 7}, f)
        r.next_check = 0
        r.tick()
        st = svc.service_status(d)
        self.assertEqual(st["helper_version"], 7)
        self.assertEqual(st["helper"]["state"], "idle")
        self.assertEqual(st["routes"]["last_check"], 5.0)
        self.assertEqual((st["service"]["result"], st["service"]["room"], st["service"]["source"]),
                         ("no manifest", "-1", "aether"))
        self.assertEqual(st["source"], "channel")          # the configured default (no update_source file)
        out = subprocess.check_output([sys.executable, os.path.join(HERE, "aether_service.py"), "status", "--dir", d])
        self.assertEqual(json.loads(out.decode())["helper_version"], 7)
        root = os.path.join(d, "root_routes.json")         # a DreamPi's root jobs write theirs outside the folder
        with open(root, "w") as f:
            json.dump({"ok": True, "last_check": 8.0}, f)
        self.addCleanup(setattr, svc, "ROOT_ROUTES_STATUS", svc.ROOT_ROUTES_STATUS)
        svc.ROOT_ROUTES_STATUS = root
        self.assertEqual(svc.service_status(d)["routes"]["last_check"], 8.0)


TUNNEL_OLD = {"netlink.py": b"#netlink_version=1\n", "tunnel.py": b"#tunnel_version=1\n",
              "modemClass.py": b"#modemClass_version=1\n", "dial-tone.wav": b"RIFF old"}
TUNNEL_NEW = {"netlink.py": b"#netlink_version=2\n", "tunnel.py": b"#tunnel_version=2\n",
              "modemClass.py": b"#modemClass_version=2\n", "dial-tone.wav": b"RIFF new"}
OUR_INI = b"[config]\nversion = 1\n\n[server:7926]\nname = Aether Online\nhost = 127.0.0.1\nport = 20011\n" \
          b"handler = transparent\n"


class TunnelGh:
    """GitHub as TunnelUpdater reads eaudunord's Netlink: main's commit, the tunnel folder's blob SHAs, raw files."""
    OLD_COMMIT = "a" * 40
    COMMIT = "b0ba" + "0" * 36

    def __init__(self, files, commit=COMMIT):
        api = svc.GITHUB_API + svc.TUNNEL_REPO
        listing = [{"name": n, "path": "tunnel/" + n, "type": "file", "sha": svc.git_blob_sha(b)}
                   for n, b in sorted(dict(files, **{"netlink_config.ini": b"[config]\nversion = 2\n"}).items())]
        self.web = {api + "/commits/main": json.dumps({"sha": commit}).encode(),
                    "%s/contents/tunnel?ref=%s" % (api, commit): json.dumps(listing).encode()}
        for n, b in files.items():
            self.web[self.raw(n, commit)] = b
        self.fetched = []

    @staticmethod
    def raw(name, commit=COMMIT):
        return "%s%s/%s/tunnel/%s" % (svc.GITHUB_RAW, svc.TUNNEL_REPO, commit, name)

    def __call__(self, url):
        self.fetched.append(url)
        if url not in self.web:
            raise OSError("404")
        return self.web[url]


class TunnelSource(unittest.TestCase):
    """The Windows own tunnel (<root>\\tunnel beside the service's <root>\\helper) follows eaudunord's Netlink main:
    every file checked against its git blob SHA at main's commit, swapped only while the helper is idle,
    netlink_config.ini never touched, and the previous files put back when the new tunnel does not come up."""

    def setUp(self):
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base)
        self.root = os.path.join(base, "aether-netlink")
        self.helper_dir = os.path.join(self.root, "helper")
        self.tdir = os.path.join(self.root, "tunnel")
        os.makedirs(self.helper_dir)
        os.makedirs(self.tdir)
        with open(os.path.join(self.helper_dir, "sbhelper.py"), "wb") as f:
            f.write(OLD)
        for n, b in dict(TUNNEL_OLD, **{"INSTALLED_COMMIT": (TunnelGh.OLD_COMMIT + "\n").encode(),
                                        "netlink_config.ini": OUR_INI}).items():
            with open(os.path.join(self.tdir, n), "wb") as f:
                f.write(b)

    def tunnel(self):
        out = {}
        for n in os.listdir(self.tdir):
            with open(os.path.join(self.tdir, n), "rb") as f:
                out[n] = f.read()
        return out

    def files(self):
        t = self.tunnel()
        return {n: t[n] for n in svc.TUNNEL_FILES}

    def up(self, gh):
        return svc.TunnelUpdater(self.helper_dir, fetch=gh)

    def test_newer_commit_swaps_the_four_files(self):
        gh = TunnelGh(TUNNEL_NEW)
        self.assertEqual(self.up(gh).check(lambda: False), "swapped")
        t = self.tunnel()
        self.assertEqual(self.files(), TUNNEL_NEW)
        self.assertEqual(t["INSTALLED_COMMIT"], (TunnelGh.COMMIT + "\n").encode())
        for n, b in TUNNEL_OLD.items():
            self.assertEqual(t[n + ".prev"], b)                      # kept to roll back to
        self.assertEqual(t[svc.TUNNEL_PENDING], (TunnelGh.COMMIT + "\n").encode())   # used at the tunnel's next start
        self.assertNotIn("AETHER_RESTART", t)                        # a running tunnel is never restarted for an update
        self.assertEqual(t["netlink_config.ini"], OUR_INI)           # never ours to write: netlink.py merges its own
        self.assertFalse(any(u.endswith("netlink_config.ini") for u in gh.fetched))
        self.assertEqual(self.up(TunnelGh(TUNNEL_NEW)).check(lambda: False), "current")

    def test_one_mismatching_blob_writes_nothing(self):
        gh = TunnelGh(TUNNEL_NEW)
        gh.web[TunnelGh.raw("modemClass.py")] = b"#modemClass_version=3\n"     # changed on the way
        before = self.tunnel()
        self.assertEqual(self.up(gh).check(lambda: False), "blob mismatch")
        self.assertEqual(self.tunnel(), before)

    def test_compile_failure_writes_nothing(self):
        before = self.tunnel()
        self.assertEqual(self.up(TunnelGh(dict(TUNNEL_NEW, **{"tunnel.py": b"def broken(:\n"}))).check(lambda: False),
                         "compile failed")
        self.assertEqual(self.tunnel(), before)

    def test_busy_waits(self):
        gh = TunnelGh(TUNNEL_NEW)
        before = self.tunnel()
        self.assertEqual(self.up(gh).check(lambda: True), "busy")
        self.assertFalse(any(u.startswith(svc.GITHUB_RAW) for u in gh.fetched))
        self.assertEqual(self.tunnel(), before)

    def test_same_commit_does_nothing(self):
        gh = TunnelGh(TUNNEL_NEW, commit=TunnelGh.OLD_COMMIT)
        before = self.tunnel()
        self.assertEqual(self.up(gh).check(lambda: False), "current")
        self.assertEqual(gh.fetched, [svc.GITHUB_API + svc.TUNNEL_REPO + "/commits/main"])   # one API request
        self.assertEqual(self.tunnel(), before)

    def test_a_commit_that_changes_none_of_the_four_restarts_nothing(self):
        gh = TunnelGh(TUNNEL_OLD)
        self.assertEqual(self.up(gh).check(lambda: False), "current")
        t = self.tunnel()
        self.assertEqual(t["INSTALLED_COMMIT"], (TunnelGh.COMMIT + "\n").encode())
        self.assertNotIn(svc.TUNNEL_PENDING, t)
        self.assertFalse(any(u.startswith(svc.GITHUB_RAW) for u in gh.fetched))

    def test_a_second_update_before_the_tunnel_ran_the_first_keeps_the_last_files_that_ran(self):
        self.assertEqual(self.up(TunnelGh(TUNNEL_NEW)).check(lambda: False), "swapped")
        newer = {n: b + b"# 3\n" for n, b in TUNNEL_NEW.items()}
        self.assertEqual(self.up(TunnelGh(newer, commit="c" * 40)).check(lambda: False), "swapped")
        t = self.tunnel()
        self.assertEqual(self.files(), newer)
        for n, b in TUNNEL_OLD.items():
            self.assertEqual(t[n + ".prev"], b)
        self.assertEqual(t["INSTALLED_COMMIT.prev"], (TunnelGh.OLD_COMMIT + "\n").encode())

    def test_a_file_that_cannot_be_replaced_leaves_the_old_set_whole(self):
        """Something holding one file open (a scan, say) fails its replace: the files already swapped go back."""
        real = os.replace

        def replace(src, dst):
            if dst == os.path.join(self.tdir, "modemClass.py"):
                raise PermissionError(13, "in use")
            return real(src, dst)
        before = self.files()
        svc.os.replace = replace
        try:
            with self.assertLogs("aether", "WARNING"):
                self.assertEqual(self.up(TunnelGh(TUNNEL_NEW)).check(lambda: False), "swap failed")
        finally:
            svc.os.replace = real
        t = self.tunnel()
        self.assertEqual(self.files(), before)
        self.assertEqual(t["INSTALLED_COMMIT"], (TunnelGh.OLD_COMMIT + "\n").encode())
        self.assertNotIn(svc.TUNNEL_PENDING, t)
        self.assertFalse(any(n.endswith(".prev") or n.endswith(".tmp") for n in t))

    def test_no_own_tunnel_no_requests(self):
        """A DreamPi or an install.ps1 helper has no <root>\\tunnel of ours: nothing is asked of GitHub for it."""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        gh = TunnelGh(TUNNEL_NEW)
        up = svc.TunnelUpdater(d, fetch=gh)
        self.assertFalse(up.active())
        r = svc.Runner(d, [], svc.Updater(d, fetch=lambda u: b"{}"), popen=lambda c, cwd: Child(c, cwd),
                       clock=lambda: 0.0, tunnel=up)
        r.tick()
        r.next_check = 0
        r.tick()
        self.assertEqual(gh.fetched, [])

    def runner(self, gh, now):
        r = svc.Runner(self.helper_dir, [], svc.Updater(self.helper_dir, fetch=lambda u: b"{}"),
                       popen=lambda c, cwd: Child(c, cwd), clock=lambda: now[0], tunnel=self.up(gh))
        r.tick()
        with open(os.path.join(self.helper_dir, svc.STATUS_FILE), "w") as f:
            json.dump({"state": "idle", "t": now[0]}, f)
        now[0] += svc.CHECK_S + 1
        r.tick()
        return r

    def status(self):
        with open(os.path.join(self.helper_dir, svc.SERVICE_STATUS)) as f:
            return json.load(f)

    def test_checked_in_the_service_loop(self):
        now = [1000.0]
        r = self.runner(TunnelGh(TUNNEL_NEW), now)
        self.assertEqual(self.files(), TUNNEL_NEW)
        for _ in range(5):                               # the running tunnel is left alone: nothing asks for a restart
            now[0] += svc.TICK_S
            r.tick()
        self.assertNotIn("AETHER_RESTART", self.tunnel())
        self.assertIn(svc.TUNNEL_PENDING, self.tunnel())
        st = self.status()["tunnel"]
        self.assertEqual((st["result"], st["commit"]), ("swapped", TunnelGh.COMMIT))

    def test_a_tunnel_that_does_not_come_up_rolls_back(self):
        now = [1000.0]
        r = self.runner(TunnelGh(TUNNEL_NEW), now)
        os.remove(os.path.join(self.tdir, svc.TUNNEL_PENDING))          # the Card Manager's next start took them ...
        with open(os.path.join(self.tdir, svc.TUNNEL_FAILED), "w") as f:  # ... and the new tunnel stopped at once
            f.write("exit 1\n")
        now[0] += svc.TICK_S
        with self.assertLogs("aether", "WARNING") as logs:
            r.tick()
        self.assertIn("rolled back", "\n".join(logs.output))
        t = self.tunnel()
        self.assertEqual(self.files(), TUNNEL_OLD)
        self.assertEqual(t["INSTALLED_COMMIT"], (TunnelGh.OLD_COMMIT + "\n").encode())
        self.assertEqual(t["netlink_config.ini"], OUR_INI)
        self.assertNotIn(svc.TUNNEL_FAILED, t)                            # taken last: the Card Manager starts it again
        self.assertNotIn(svc.TUNNEL_PENDING, t)                           # the old files are no trial
        self.assertFalse(any(n.endswith(".prev") for n in t))
        self.assertIn("exit 1", self.status()["tunnel_rollback"]["why"])
        self.assertEqual(self.up(TunnelGh(TUNNEL_NEW)).check(lambda: False), "refused before")
        self.assertEqual(self.files(), TUNNEL_OLD)
        # the old one failing too: nothing left to go back to
        with open(os.path.join(self.tdir, svc.TUNNEL_FAILED), "w") as f:
            f.write("exit 1\n")
        now[0] += svc.TICK_S
        with self.assertLogs("aether", "WARNING"):
            r.tick()
        self.assertNotIn(svc.TUNNEL_FAILED, self.tunnel())
        self.assertEqual(self.files(), TUNNEL_OLD)
        # the old files failing the same way (no modem on the port, say) clears the new files' name: they are tried again
        self.assertNotIn(svc.TUNNEL_REFUSED, self.tunnel())


PS = (shutil.which("pwsh") or shutil.which("powershell")) if os.name == "nt" else None


@unittest.skipUnless(PS, "Windows PowerShell only")
class WindowsInstaller(unittest.TestCase):
    """install.ps1 / uninstall.ps1 -DryRun: nothing is registered or written on this PC."""

    @classmethod
    def setUpClass(cls):
        try:
            subprocess.run([PS, "-NoProfile", "-Command", "exit 0"], timeout=20)
        except subprocess.TimeoutExpired:
            raise unittest.SkipTest("PowerShell did not start in 20 s on this PC")

    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root)

    def ps(self, script, *args):
        e = dict(os.environ, AETHER_HOME=self.root)
        p = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, script),
                            "-DryRun"] + list(args), env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=120)
        return p.returncode, p.stdout.decode(errors="replace")

    def test_dry_run(self):
        nl = os.path.join(self.root, "tunnel")
        os.makedirs(nl)
        rc, out = self.ps("install.ps1", "-NetlinkDir", nl, "-Python", sys.executable)
        self.assertEqual(rc, 0, out)
        self.assertIn("Register-ScheduledTask", out)
        self.assertIn("aether_service.py", out)
        self.assertIn("[server:7926]", out)
        self.assertEqual(os.listdir(self.root), ["tunnel"])
        self.assertEqual(os.listdir(nl), [])
        rc, out = self.ps("uninstall.ps1")
        self.assertEqual(rc, 0, out)
        self.assertIn("Unregister-ScheduledTask", out)


@unittest.skipUnless(os.name == "nt", "Windows job object")
class WindowsJob(unittest.TestCase):
    def test_child_dies_with_runner(self):
        """Ending the Scheduled Task kills the runner without a signal; its helper must not live on holding the port."""
        code = ("import sys, time; sys.path.insert(0, %r); import aether_service as s; "
                "c = s.spawn([sys.executable, '-c', 'import time; time.sleep(60)'], %r, log=None); "
                "print(c.pid, flush=True); time.sleep(60)") % (HERE, HERE)
        runner = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        pid = int(runner.stdout.readline())
        self.assertTrue(alive(pid))
        runner.kill()
        runner.wait()
        runner.stdout.close()
        for _ in range(50):
            if not alive(pid):
                break
            time.sleep(0.1)
        self.assertFalse(alive(pid))


def alive(pid):
    out = subprocess.check_output(["tasklist", "/FI", "PID eq %d" % pid, "/NH"]).decode(errors="replace")
    return str(pid) in out


if __name__ == "__main__":
    unittest.main()
