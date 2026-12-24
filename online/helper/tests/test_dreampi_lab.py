#!/usr/bin/env python3
"""dreampi_lab.py: the lab-only answer wrapper (#20). Upstream is a stand-in of DreamPi's netlink on a fake clock,
under dreampi_answer's patch as dreampi_lab.py's hook applies it.
python3 -m unittest -v test_dreampi_lab"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import types
import unittest
from unittest import mock
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import dreampi_answer  # noqa: E402
import dreampi_lab as lab  # noqa: E402
import fake_systemd  # noqa: E402
from fake_systemd import D, W, Pi  # noqa: E402


UID = os.getuid() if hasattr(os, "getuid") else None   # the test files are ours, not root's


class Clock(object):
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Port(object):
    """A modem port: each written command gets the scripted reply lines (default OK); ATA gets CONNECT."""

    def __init__(self, replies=None):
        self.tx, self.rx, self.replies = [], b"", dict(replies or {})

    def write(self, b):
        self.tx.append(b)
        cmd = b.strip().decode("ascii")
        if cmd == "ATA":
            self.rx += (self.replies.get(cmd, "CONNECT 14400") + "\r\n").encode("ascii")
        else:
            self.rx += (self.replies.get(cmd, "OK") + "\r\n").encode("ascii")

    def read(self, n=1):
        c, self.rx = self.rx[:n], self.rx[n:]
        return c

    @property
    def in_waiting(self):
        return len(self.rx)


def upstream():
    m = types.ModuleType("netlink")

    class Modem(object):
        def __init__(self, ser):
            self._serial = ser

    class Netlink(object):
        def __init__(self, ser, dial):
            self.modem, self.dial_string, self.resets = Modem(ser), dial, 0

        def modem_answer(self):
            return True

        def reset(self):
            self.resets += 1

    m.Modem, m.Netlink = Modem, Netlink
    return m


class Core(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.ctl, self.out = os.path.join(self.d, "ctl.json"), os.path.join(self.d, "out.jsonl")
        self.clock = Clock()
        saved = dreampi_answer.now, dreampi_answer.pause
        self.addCleanup(setattr, dreampi_answer, "pause", saved[1])
        self.addCleanup(setattr, dreampi_answer, "now", saved[0])
        dreampi_answer.now, dreampi_answer.pause = self.clock, self.clock.sleep

    def wrap(self, m):
        """As dreampi_lab's hook does: dreampi_answer's patch, then the lab's on top."""
        dreampi_answer.patch(m)
        return lab.patch_lab(m, self.ctl, self.out, self.clock, self.clock.sleep, UID)

    def write_ctl(self, **kw):
        c = dict(setup="ec_off", answer_at=["AT\\N0", "AT%C0"], stats_at=["AT&V1"], deadline=self.clock.t + 600)
        c.update(kw)
        with open(self.ctl, "w") as f:
            json.dump(c, f)

    def events(self):
        with open(self.out) as f:
            return [json.loads(line) for line in f]

    def test_setup_commands_go_alone_before_ata_and_are_recorded(self):
        self.write_ctl()
        m = upstream()
        self.assertTrue(self.wrap(m))
        port = Port({"AT%C0": "ERROR"})
        self.assertTrue(m.Netlink(port, "7926").modem_answer())
        self.assertEqual([b.strip() for b in port.tx], [b"AT\\N0", b"AT%C0", b"ATA"])
        ev = [e for e in self.events() if e["ev"] == "answer_at"]
        self.assertEqual([(e["cmd"], e["result"]) for e in ev], [("AT\\N0", "OK"), ("AT%C0", "ERROR")])
        self.assertEqual(ev[0]["setup"], "ec_off")

    def test_the_answer_is_timed_from_ata_to_connect(self):
        """#20 step 2: the modem's connect time on the DreamPi's side, ATA to CONNECT (its training), beside the
        disc's ATD to CONNECT; logged for a lab setup's call only."""
        self.write_ctl()
        m = upstream()
        self.wrap(m)
        port = Port()
        orig = port.write

        def write(b):                           # the answering modem trains 14 s before CONNECT
            if b.strip() == b"ATA":
                self.clock.t += 14.0
            orig(b)
        port.write = write
        self.assertTrue(m.Netlink(port, "7926").modem_answer())
        ev = [e for e in self.events() if e["ev"] in ("answer", "answered")]
        self.assertEqual([e["ev"] for e in ev], ["answer", "answered"])
        self.assertEqual((ev[1]["connect"], ev[0]["setup"]), (True, "ec_off"))
        self.assertEqual(ev[1]["lines"], ["CONNECT 14400"])
        self.assertGreaterEqual(ev[1]["t"] - ev[0]["t"], 14.0)

    def test_the_modulation_the_answer_reported_is_recorded(self):
        self.write_ctl(setup="report", answer_at=["AT+MR=2"])
        m = upstream()
        self.wrap(m)
        port = Port({"ATA": "+MCR: V32B\r\n+MRR: 14400\r\nCONNECT 14400"})
        self.assertTrue(m.Netlink(port, "7926").modem_answer())
        ans = [e for e in self.events() if e["ev"] == "answered"][0]
        self.assertEqual(ans["lines"], ["+MCR: V32B", "+MRR: 14400", "CONNECT 14400"])

    def test_no_control_is_the_plain_answer(self):          # the A/A control's wrapper half
        m = upstream()
        self.wrap(m)
        port = Port()
        m.Netlink(port, "7926").modem_answer()
        self.assertEqual([b.strip() for b in port.tx], [b"AT+MS=" + dreampi_answer.MS.encode("ascii"), b"ATA"])

    def test_a_live_setup_replaces_the_default_modulation(self):
        self.write_ctl()
        m = upstream()
        self.wrap(m)
        port = Port()
        n = m.Netlink(port, "7926")
        n.modem_answer()
        self.assertEqual([b.strip() for b in port.tx], [b"AT\\N0", b"AT%C0", b"ATA"])
        os.remove(self.ctl)
        port.tx = []
        n.modem_answer()
        self.assertEqual([b.strip() for b in port.tx], [b"AT+MS=" + dreampi_answer.MS.encode("ascii"), b"ATA"])

    def test_a_setup_may_keep_the_usual_modulation(self):
        """play_modem's settings: production's AT+MS goes last before ATA, and its result is on file; empty: none."""
        self.write_ctl(answer_at=["AT%C0"], usual_ms=True)
        m = upstream()
        self.wrap(m)
        port = Port()
        m.Netlink(port, "7926").modem_answer()
        self.assertEqual([b.strip() for b in port.tx], [b"AT%C0", b"AT+MS=V32B", b"ATA"])
        self.assertEqual([(e["cmd"], e["result"]) for e in self.events() if e["ev"] == "answer_at"],
                         [("AT%C0", "OK"), ("AT+MS=V32B", "OK")])
        self.addCleanup(setattr, dreampi_answer, "MS", dreampi_answer.MS)
        dreampi_answer.MS = ""
        port.tx = []
        m.Netlink(port, "7926").modem_answer()
        self.assertEqual([b.strip() for b in port.tx], [b"AT%C0", b"ATA"])

    def test_a_switchboard_call_with_no_setting_is_on_file(self):
        m = upstream()
        self.wrap(m)
        n = m.Netlink(Port(), "7926")
        n.modem_answer()
        n.reset()
        n.reset()
        self.assertEqual([(e["ev"], e["setup"]) for e in self.events()], [("answered", None), ("hangup", None)])
        self.assertEqual((self.events()[0]["lines"], n.resets), (["CONNECT 14400"], 2))
        m.Netlink(Port(), "1234").modem_answer()                    # another code's call is not ours to note
        self.assertEqual(len(self.events()), 2)

    def test_expired_control_is_ignored(self):
        self.write_ctl(deadline=self.clock.t - 1)
        m = upstream()
        self.wrap(m)
        port = Port()
        m.Netlink(port, "7926").modem_answer()
        self.assertEqual([b.strip() for b in port.tx], [b"AT+MS=" + dreampi_answer.MS.encode("ascii"), b"ATA"])

    def test_other_dial_codes_are_untouched(self):
        self.write_ctl()
        m = upstream()
        self.wrap(m)
        port = Port()
        self.assertTrue(m.Netlink(port, "1234").modem_answer())
        self.assertEqual(port.tx, [])                       # upstream's own answer (the stand-in writes nothing)

    def test_after_a_lab_call_stats_then_atz_then_dreampi_reset(self):
        self.write_ctl()
        m = upstream()
        self.wrap(m)
        port = Port({"AT&V1": "TERMINATION REASON.......... LOSS OF CARRIER\r\nOK"})
        n = m.Netlink(port, "7926")
        n.modem_answer()
        port.tx = []
        n.reset()
        self.assertEqual([b.strip() for b in port.tx], [b"AT&V1", b"ATZ"])
        self.assertEqual(n.resets, 1)
        st = [e for e in self.events() if e["ev"] == "stats"]
        self.assertEqual(st[0]["cmd"], "AT&V1")
        self.assertIn("TERMINATION REASON.......... LOSS OF CARRIER", st[0]["lines"])
        self.assertEqual([e["result"] for e in self.events() if e["ev"] == "restore"], ["OK"])
        port.tx = []
        n.reset()                                           # the next reset, with no lab call before it, is DreamPi's
        self.assertEqual((port.tx, n.resets), ([], 2))

    def test_a_plain_call_resets_as_dreampi_alone(self):
        m = upstream()
        self.wrap(m)
        port = Port()
        n = m.Netlink(port, "7926")
        n.modem_answer()
        port.tx = []
        n.reset()
        self.assertEqual(port.tx, [])
        self.assertEqual(n.resets, 1)

    def test_check_fails_closed(self):
        m = upstream()
        del m.Netlink.reset
        self.assertIn("reset", lab.check(m))
        m = upstream()
        m.Netlink.modem_answer = lambda self, x: True
        self.assertIn("modem_answer", lab.check(m))
        self.assertIn("Netlink", lab.check(types.ModuleType("netlink")))
        self.assertIsNone(lab.check(upstream()))

    def test_dreampi_reset_runs_even_if_the_lab_half_fails(self):
        self.write_ctl()
        m = upstream()
        self.wrap(m)
        port = Port()
        n = m.Netlink(port, "7926")
        n.modem_answer()

        def broken(b):
            raise IOError("port gone")
        port.write = broken
        with self.assertLogs("dreampi", "ERROR"):
            n.reset()
        self.assertEqual(n.resets, 1)

    def test_a_setup_that_fails_part_way_still_answers_and_is_restored(self):
        self.write_ctl()
        m = upstream()
        self.wrap(m)
        port = Port()
        write = port.write

        def flaky(b):
            if b.strip() == b"AT%C0":
                raise IOError("write failed")
            write(b)
        port.write = flaky
        n = m.Netlink(port, "7926")
        with self.assertLogs("dreampi", "ERROR"):
            self.assertTrue(n.modem_answer())
        port.tx = []
        n.reset()
        self.assertEqual([b.strip() for b in port.tx], [b"AT&V1", b"ATZ"])   # AT\N0 went through: it is undone
        self.assertEqual(n.resets, 1)


class Guards(unittest.TestCase):
    """The control file is trusted only from root (or the lab user) and never asks for AT&W."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.ctl = os.path.join(self.d, "ctl.json")

    def write(self, answer_at, stats_at=()):
        with open(self.ctl, "w") as f:
            json.dump(dict(setup="s", answer_at=list(answer_at), stats_at=list(stats_at), deadline=2e9), f)
        os.chmod(self.ctl, 0o600)

    def test_at_w_anywhere_refuses_the_whole_file(self):
        for bad in (["AT&W"], ["AT\\N0&w0"], ["at&W1"]):
            self.write(bad)
            self.assertIsNone(lab.read_control(self.ctl, 1000.0, UID), bad)
        self.write(["AT\\N0"], ["at&w"])
        self.assertIsNone(lab.read_control(self.ctl, 1000.0, UID))
        self.write(["AT\\N0", "AT%C0"], ["AT&V1"])
        self.assertIsNotNone(lab.read_control(self.ctl, 1000.0, UID))

    def test_no_command_that_changes_the_modem_for_good(self):
        for bad in ("AT&Y0", "at&z0=123", "AT**", "AT%!0AFF01", "ATS0=1%!0a0f", "AT& W", "AT* *", "AT%!0A 1234", "AT	&	w"):
            self.assertTrue(lab.refused(bad), bad)
        for ok in ("AT%!0A", "AT%L", "AT%Q", "AT&V1", "AT%C0", "ATZ"):
            self.assertFalse(lab.refused(ok), ok)

    @unittest.skipUnless(hasattr(os, "getuid"), "owners and modes are POSIX")
    def test_a_group_or_world_writable_file_is_refused(self):
        self.write(["AT\\N0"])
        os.chmod(self.ctl, 0o666)
        self.assertIsNone(lab.read_control(self.ctl, 1000.0, UID))

    @unittest.skipUnless(hasattr(os, "getuid") and os.getuid() != 0, "needs a non-root owner")
    def test_a_file_from_another_user_is_refused(self):
        self.write(["AT\\N0"])
        self.assertIsNone(lab.read_control(self.ctl, 1000.0, None))     # only root trusted without the lab uid


class Entry(unittest.TestCase):
    def run_lab(self, netlink_src):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        with open(os.path.join(d, "netlink.py"), "w") as f:
            f.write(netlink_src)
        with open(os.path.join(d, "dreampi.py"), "w") as f:
            f.write("import sys, netlink\nprint('%s %s' % ('WRAPPED' if getattr(netlink, '_sb_lab', False) else 'PLAIN',"
                    " ' '.join(sys.argv[1:])))\n")
        env = dict(os.environ, SB_DREAMPI=os.path.join(d, "dreampi.py"), SB_LAB_CTL=os.path.join(d, "c"),
                   SB_LAB_OUT=os.path.join(d, "o"), PYTHONDONTWRITEBYTECODE="1")
        p = subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), "dreampi_lab.py"), "--no-daemon"],
                           env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                           timeout=30)
        with open(os.path.join(d, "o")) as f:
            self.assertEqual([json.loads(ln)["ev"] for ln in f], ["start"])
        return p.returncode, p.stdout, p.stderr

    def test_wraps_a_matching_netlink(self):
        rc, out, _ = self.run_lab(textwrap.dedent('''
            class Netlink(object):
                def modem_answer(self): return True
                def reset(self): pass
        '''))
        self.assertEqual((rc, out.strip()), (0, "WRAPPED --no-daemon"))

    def test_refuses_a_changed_netlink(self):
        rc, out, err = self.run_lab("class Netlink(object):\n    def modem_answer(self, x): return True\n")
        self.assertEqual(rc, 3)
        self.assertIn("lab:", err)
        self.assertNotIn("PLAIN", out)


class Runner(unittest.TestCase):
    """lab/dreampi_lab.sh on fake_systemd's stand-ins, whose unit manager runs the unit's own commands."""

    def go(self, *args, **o):
        self.pi = Pi(self, **o)
        self.pi.calls()
        t0 = time.monotonic()
        r = self.pi.run("dreampi_lab.sh", *args)
        self.secs = time.monotonic() - t0
        return r

    def back(self, most=20):
        """dreampi.service alone, no control file, and never two DreamPis on the way."""
        self.assertTrue(self.pi.wait(lambda: self.pi.state(W) == "inactive", most), self.pi.state(W))
        self.assertEqual(self.pi.state(D), "active")
        self.assertIsNone(self.pi.ctl())
        self.assertNotIn("BOTH", self.pi.read(self.pi.log))

    def test_the_script_only_asks_for_the_unit_which_does_the_rest(self):
        rc, calls = self.go("start", "600")
        self.assertEqual(rc, 0, self.pi.out)
        self.assertEqual([c.split(" --")[0] for c in calls],
                         ["systemd-run", "accepted", "systemctl stop dreampi.service"])
        for want in ("--unit=sb-lab-dreampi ", "--collect", "RuntimeMaxSec=2400", "TimeoutStopSec=40",
                     "-p ExecStartPre=/bin/sh %s.sh pre 600 " % self.pi.dir,
                     "-p ExecStopPost=-/bin/systemctl --no-block start dreampi.service "
                     "-p ExecStopPost=/bin/sh %s.sh post " % self.pi.dir, "dreampi_lab.py --no-daemon"):
            self.assertIn(want, calls[0])
        self.assertNotIn("Conflicts", calls[0])         # an ordering against dreampi.service could deadlock the unit
        self.assertNotIn("After", calls[0])
        self.assertEqual((self.pi.state(W), self.pi.state(D)), ("active", "inactive"))
        self.assertEqual(self.pi.read(self.pi.dir + "/end").split(), ["1600", "3400"])

    def test_a_second_start_is_refused_while_the_lab_runs(self):
        rc, calls = self.go("start", active=1)
        self.assertEqual((rc, calls), (1, []))           # dreampi.service untouched, no second DreamPi on the modem

    def test_dreampis_own_environment_is_passed_through(self):
        rc, calls = self.go("start", env="SB_DREAMPI=/home/pi/dreampi/dreampi.py SB_ANSWER_CODES=7926 "
                                         "SB_ANSWER_MS=V34 SB_ANSWER_S=30 OTHER=1")
        self.assertEqual(rc, 0, self.pi.out)
        for kv in ("SB_ANSWER_CODES=7926", "SB_DREAMPI=/home/pi/dreampi/dreampi.py", "SB_ANSWER_MS=V34",
                   "SB_ANSWER_S=30", "SB_LAB_UID=%d" % UID):
            self.assertIn("--setenv=%s " % kv, calls[0])
        self.assertNotIn("OTHER=1", calls[0])
        rc, calls = self.go("start", env="SB_ANSWER_MS=")               # empty: DreamPi sends no +MS
        self.assertIn("--setenv=SB_ANSWER_MS= ", calls[0])

    def test_what_could_not_be_put_back_is_not_taken(self):
        for o in (dict(LOADSTATE="not-found"), dict(locked=1), dict(SYSTEMD="232")):
            rc, calls = self.go("start", **o)
            self.assertEqual((rc, calls), (1, []), o)
            self.assertIn("nothing was changed", self.pi.out)
        self.pi = Pi(self)
        self.pi.put(self.pi.root + "/run/sbtest/state.env", "")
        self.assertEqual(self.pi.run("dreampi_lab.sh", "start"), (1, []))

    def test_a_dreampi_that_hangs_on_stop_is_killed_within_the_bound(self):
        """#20 (B, 2026-12-09): `systemctl restart dreampi` with a call up hung ~72 min. Every stop is bounded
        (SB_LAB_STOP_S), then the unit is killed and stopped again."""
        rc, calls = self.go("start", "600", hang="dreampi.service")
        self.assertEqual(rc, 0, self.pi.out)
        self.assertLess(self.secs, 10)
        self.assertEqual(calls[2:], ["systemctl stop dreampi.service", "systemctl kill -s KILL dreampi.service",
                                     "systemctl stop dreampi.service"])

    def test_dreampi_comes_back_however_the_unit_ends(self):
        self.go("start", "600", active=1, ctl="ec_off")
        self.pi.kill_main()                                                 # kill -9 of the wrapper
        self.back()
        self.go("start", "600", MAIN_S="0")                                 # it dies at import
        self.back()
        self.go("start", "1", SB_LAB_GRACE_S="1")                           # RuntimeMaxSec
        self.back()
        rc, _ = self.go("start", "600", SB_LAB_NEXT="/nowhere/ctl.json")    # ExecStartPre fails
        self.assertNotEqual(rc, 0)
        self.back()
        rc, _ = self.go("stop", active=1, ctl="ec_off")
        self.assertEqual(rc, 0, self.pi.out)
        self.back()

    def test_a_unit_systemd_refuses_leaves_dreampi_untouched(self):
        rc, calls = self.go("start", NO_WRAPPER="1")
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(calls), 1, calls)
        self.back()

    def test_a_dreampi_that_fails_its_first_starts_is_started_until_it_holds(self):
        self.go("status", active=1, fails=3)
        self.pi.kill_main()
        self.back()
        self.assertGreaterEqual(self.pi.calls().count("systemctl --no-block start dreampi.service"), 4)

    def test_the_wrappers_end_is_recorded_and_its_control_file_goes(self):
        self.go("status", active=1, ctl="ec_off")
        self.pi.put(self.pi.dir + "/out.jsonl", "")
        self.pi.kill_main()
        self.back()
        e = json.loads(self.pi.read(self.pi.dir + "/out.jsonl"))
        self.assertEqual((e["ev"], e["why"]), ("end", "success"))
        self.assertAlmostEqual(e["t"], time.time(), delta=5)

    def test_stop_ends_with_dreampi_running_whatever_it_finds(self):
        for o in (dict(active=1), dict(), dict(dreampi="inactive"), dict(dreampi="failed"),
                  dict(dreampi="failed", fails=3), dict(dreampi="failed", dies=1)):
            rc, _ = self.go("stop", **o)
            self.assertEqual(rc, 0, (o, self.pi.out))
            for _ in range(4):                          # and it stays: one that dies after 3 looks was not "back"
                subprocess.check_call(["systemctl", "show", "-p", "ActiveState", "--value", D], env=self.pi.env,
                                      stdout=subprocess.DEVNULL)
            self.back(1)

    def test_stop_that_cannot_bring_dreampi_back_says_what_to_type_and_fails(self):
        rc, _ = self.go("stop", dreampi="failed", fails=9999)
        self.assertEqual(rc, 1)
        self.assertIn("DREAMPI IS NOT RUNNING", self.pi.out)
        self.assertIn("type:  sudo systemctl start dreampi.service   or  sudo reboot", self.pi.out)

    def test_stop_never_starts_a_second_dreampi_beside_the_test_kits(self):
        pi = Pi(self, dreampi="inactive")
        pi.put(pi.root + "/run/sbtest/state.env", "")
        rc, calls = pi.run("dreampi_lab.sh", "stop")
        self.assertEqual((rc, calls), (1, []))
        self.assertIn("sudo sh sbtest.sh stop", pi.out)


class Killed(unittest.TestCase):
    """kill -9 after every command of a start, of the script alone (its child goes on) and of all it started: what is
    left is either a DreamPi nobody touched or the live unit, with its end and a true status; and `off` ends both."""

    @classmethod
    def setUpClass(cls):
        cls.beside = subprocess.Popen(["/bin/sleep", "3000"])       # not the stand-ins': it must outlive them all

    @classmethod
    def tearDownClass(cls):
        alive = cls.beside.poll() is None
        cls.beside.kill()
        cls.beside.wait()
        assert alive, "a stand-in killed a process that is not its own"

    def left(self, pi, when):
        live = pi.state(W) == "active"
        log = pi.read(pi.log).splitlines()
        self.assertNotIn("BOTH", log, when)
        self.assertLessEqual(sum(c.startswith("systemd-run ") for c in log), 1, when)
        self.assertEqual(pi.state(D), "inactive" if live else "active", when)
        self.assertEqual("accepted" in log, live, when)
        self.assertEqual(sum("stop dreampi.service" in c for c in log), int(live), when)
        if live:
            self.assertTrue(os.path.exists(pi.dir + "/end"), when)
        return live

    def each(self, one, count):
        """one(how, k) for both ways of killing and every command, a few at a time."""
        with ThreadPoolExecutor(10) as ex:
            return list(ex.map(lambda x: one(*x), [(h, k) for h in ("top", "group") for k in range(1, count + 1)]))

    def every_step(self, script, setting, *args):
        count = len(Pi(self).step(0, "", script, *args))
        self.assertGreater(count, 15)

        def one(how, k):
            when = "%s killed (%s) after command %d" % (script, how, k)
            pi = Pi(self)
            pi.step(k, how, script, *args)
            live = self.left(pi, when)
            self.assertEqual(pi.ctl() is not None, live and setting, when)
            rc, _ = pi.run("play_modem.sh", "status")
            self.assertEqual(rc, 0, when)
            self.assertEqual("comp_off is live until" in pi.out, live and setting, (when, pi.out))
            self.assertEqual("wrapper: running until" in pi.out, live, (when, pi.out))
            rc, calls = pi.run("play_modem.sh", "off")
            self.assertEqual((rc, pi.state(W), pi.state(D), pi.ctl()), (0, "inactive", "active", None), when)
            self.assertNotIn("BOTH", calls, when)
            return live
        self.assertEqual(set(self.each(one, count)), {True, False})         # both outcomes were seen

    def test_play_modem_killed_at_every_command(self):
        self.every_step("play_modem.sh", True, "comp_off", "600")

    def test_dreampi_lab_killed_at_every_command(self):
        self.every_step("dreampi_lab.sh", False, "start", "600")

    def test_off_killed_at_every_command_and_typed_again(self):
        count = len(Pi(self, active=1, ctl="comp_off").step(0, "", "play_modem.sh", "off"))

        def one(how, k):
            pi = Pi(self, active=1, ctl="comp_off")
            pi.step(k, how, "play_modem.sh", "off")
            self.assertIn((pi.state(W), pi.state(D)), (("active", "inactive"), ("inactive", "active")), (how, k))
            rc, calls = pi.run("play_modem.sh", "off")
            self.assertEqual((rc, pi.state(W), pi.state(D)), (0, "inactive", "active"), (how, k, pi.out))
            self.assertNotIn("BOTH", calls)
        self.each(one, count)

    def test_killed_while_the_unit_is_still_stopping_dreampi(self):
        pi = Pi(self, hang="dreampi.service")
        p = subprocess.Popen(["sh", os.path.join(os.path.dirname(HERE), "lab", "play_modem.sh"), "comp_off", "600"],
                             env=dict(pi.env), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        self.assertTrue(pi.wait(lambda: "systemctl stop dreampi.service" in pi.read(pi.log)))
        self.assertEqual(pi.state(W), "activating")
        fake_systemd.kill_tree(p)
        p.wait(20)
        self.assertTrue(pi.wait(lambda: pi.state(W) == "active"))
        self.assertEqual((pi.state(D), pi.ctl()["setup"]), ("inactive", "comp_off"))
        self.assertEqual(pi.run("play_modem.sh", "off")[0], 0)
        self.assertEqual((pi.state(W), pi.state(D)), ("inactive", "active"))

    def test_no_start_of_ours_is_still_to_come_once_off_has_the_lock(self):
        """play_modem.sh killed with its child about to ask for the unit: off waits for that child (it holds the
        lock), then ends what it started."""
        pi = Pi(self, UNIT_ENV="", hang="dreampi.service")
        p = subprocess.Popen(["sh", os.path.join(os.path.dirname(HERE), "lab", "play_modem.sh"), "comp_off", "600"],
                             env=dict(pi.env), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        self.assertTrue(pi.wait(lambda: "systemd-run" in pi.read(pi.log)))
        p.kill()                                        # the script alone; systemd-run waits for the unit's start
        p.wait(20)
        rc, calls = pi.run("play_modem.sh", "off")
        self.assertEqual((rc, pi.state(W), pi.state(D)), (0, "inactive", "active"), pi.out)
        time.sleep(1)
        self.assertEqual((pi.state(W), pi.calls()), ("inactive", []))


class Guard(unittest.TestCase):
    """The stand-ins signal only what the test itself started; anything else raises and lives on."""

    def child(self, *args):
        p = subprocess.Popen(list(args))
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def refused(self, pid, root, start=None):
        sent = []
        with mock.patch.object(fake_systemd.os, "kill", lambda *a: sent.append(a)):
            with self.assertRaises(fake_systemd.NotOurs):
                fake_systemd.signal_ours(pid, root, 9, start)
        self.assertEqual(sent, [])

    def test_only_a_proven_descendant_is_signalled(self):
        root, other = self.child("/bin/sleep", "60"), self.child("/bin/sleep", "60")
        gone = subprocess.Popen(["/bin/sleep", "0"])
        gone.wait()
        for pid in (0, 1, -1, -root.pid, None, "", str(root.pid), True, os.getpid(), os.getppid(), other.pid, gone.pid):
            self.refused(pid, root)
        self.refused(root.pid, root, "another start time")              # the pid was given to another process
        self.refused(root.pid, gone)                                    # its proof has ended
        self.assertIsNone(other.poll())
        self.assertIsNone(root.poll())
        fake_systemd.signal_ours(root.pid, root, 9, fake_systemd.table()[root.pid][1])
        self.assertEqual(root.wait(5), -9)

    def test_kill_tree_takes_all_of_it_and_nothing_beside_it(self):
        other = self.child("/bin/sleep", "60")
        root = self.child("/bin/sh", "-c", "(/bin/sleep 61; :) & /bin/sleep 62 | /bin/cat; :")
        end = time.monotonic() + 10
        mine = []
        while len(mine) < 5 and time.monotonic() < end:
            t = fake_systemd.table()
            mine = [p for p in t if root.pid in fake_systemd.line_of(t, p)]
        self.assertGreaterEqual(len(mine), 5)
        fake_systemd.kill_tree(root)
        self.assertEqual(root.wait(5), -9)
        while time.monotonic() < end and any(p in t and not t[p][2] for p in mine):
            t = fake_systemd.table()
        self.assertFalse([p for p in mine if p in t and not t[p][2]])
        self.assertIsNone(other.poll())

    def test_kill_tree_with_commands_that_end_all_the_time(self):
        """Linux: a short command was listed, ended before its SIGSTOP took, and the kill then found it gone."""
        for _ in range(15):
            root = self.child("/bin/sh", "-c", "while :; do /bin/echo a | /bin/cat >/dev/null; "
                                               "(/bin/echo b) >/dev/null; x=$(/bin/echo c); done & while :; do /bin/echo d >/dev/null; done")
            time.sleep(0.05)
            t = fake_systemd.table()
            mine = [p for p in t if root.pid in fake_systemd.line_of(t, p)]
            fake_systemd.kill_tree(root)
            self.assertEqual(root.wait(5), -9)
            time.sleep(0.05)
            t = fake_systemd.table()
            self.assertFalse([p for p in mine if p in t and not t[p][2] and t[p][0] == 1])

    def test_an_orphan_is_never_signalled_blindly(self):
        root, other = self.child("/bin/sleep", "60"), self.child("/bin/sleep", "60")
        real, start = fake_systemd.table, fake_systemd.table()[other.pid][1]
        with self.assertRaises(fake_systemd.NotOurs):           # alive, same start time, not under root
            fake_systemd.stop(other.pid, root, start)
        self.assertFalse(real()[other.pid][3])
        self.assertTrue(fake_systemd.ended(real(), other.pid, "another start"))

    def test_where_no_pid_can_be_proven_nothing_is_killed_and_it_says_so(self):
        root = self.child("/bin/sleep", "60")
        with mock.patch.object(fake_systemd.os.path, "exists", lambda p: False):       # no /proc, no ps
            for f in (lambda: fake_systemd.kill_tree(root), lambda: fake_systemd.signal_ours(root.pid, root, 9)):
                with self.assertRaisesRegex(RuntimeError, "cannot run"):
                    f()
        self.assertIsNone(root.poll())


class Limit(unittest.TestCase):
    """limit_watch: the wrapper leaves once its time is past and the busy check says idle."""

    def watch(self, answers, end="100 200", up=150.0):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        path, script = os.path.join(d, "end"), os.path.join(d, "busy.sh")
        if end is not None:
            with open(path, "w") as f:
                f.write(end + "\n")
        with open(script, "w") as f:            # each call takes the next exit code
            f.write('n=$(cat "$0.n" 2>/dev/null || echo 0); echo $((n + 1)) > "$0.n"\n'
                    'set -- $1 %s; shift; shift $n; exit $1\n' % " ".join(str(a) for a in answers))
        naps, left = [], []

        class Enough(BaseException):
            pass

        def nap(s):
            naps.append(s)
            if len(naps) > 6:
                raise Enough()
        try:
            with self.assertLogs("dreampi", "INFO"):
                lab.log.info("x")
                lab.limit_watch(path, script, lambda: left.append(len(naps)), lambda: up, nap)
        except Enough:
            pass
        return left

    def test_it_leaves_when_the_call_is_over(self):
        self.assertEqual(self.watch([0, 0, 3]), [3])

    def test_not_before_its_time_and_never_on_a_doubt(self):
        self.assertEqual(self.watch([3] * 9, up=99.0), [])
        self.assertEqual(self.watch([1, 2, 127, 0, 1, 1, 1, 1]), [])        # only 3 is "idle"
        self.assertEqual(self.watch([3] * 9, end=None), [])
        self.assertEqual(self.watch([3] * 9, end="torn"), [])


class Busy(unittest.TestCase):
    """dreampi_lab.sh busy: exit 0 with why if a call is up or it cannot tell, 3 when every look says idle."""

    def busy(self, **o):
        pi = Pi(self, **o)
        rc, _ = pi.run("dreampi_lab.sh", "busy")
        self.assertIn(rc, (0, 3), pi.out)
        return pi.out.strip() if rc == 0 else None

    def test_an_idle_dreampi(self):
        self.assertIsNone(self.busy())
        self.assertIsNone(self.busy(active=1))
        self.assertIsNone(self.busy(marks=["INFO Detecting connection and modem..."]))      # not listening yet
        for cg in ("systemd", "unified"):                                   # cgroup v1 and hybrid
            self.assertIsNone(self.busy(cgroup=cg))

    def test_what_an_idle_dreampi_keeps_is_no_call(self):
        """Kazade/dreampi's fetch_updates.py (Popen, never waited for: a zombie), what it runs while starting up, and
        the UDP socket netlink.py's getWanIP leaves bound when a match was not found."""
        self.assertIsNone(self.busy(procs={
            200: "", 201: "python /home/pi/dreampi/updater/fetch_updates.py",
            202: "/usr/bin/python /usr/local/bin/dreampi --no-daemon", 203: "sudo iptables -t nat"}))
        udp = 'UNCONN 0 0 0.0.0.0:20001 0.0.0.0:* users:((python,pid=100,fd=9))'
        self.assertIsNone(self.busy(ss_udp=udp))
        self.assertIn("UDP", self.busy(ss_udp=udp, marks=["INFO <LISTENING>", "INFO Dial prefix: None, number: 01"]))
        self.assertIsNone(self.busy(ss_udp=udp.replace("pid=100", "pid=1001"), marks=["INFO x"]))   # another program's

    def test_its_update_fetch_may_have_a_connection(self):
        self.assertIsNone(self.busy(procs={200: "python /home/pi/dreampi/updater/fetch_updates.py"},
                                    ss_tcp="0 0 1.1.1.1:5 2.2.2.2:443 users:((python,pid=200,fd=4))"))

    def test_the_wrappers_own_look_is_no_call(self):
        """limit_watch runs `busy` inside the unit, in a session of its own: neither it nor what it runs counts."""
        pi = Pi(self, procs={200: "/bin/sh /run/sb-lab.sh busy", 201: "journalctl -b", 202: "cat x"})
        own = ('for p in 200 201 202 $$; do echo "$p (a b) S 1 1 $$ 0" > "$SB_LAB_ROOT/proc/$p/stat"; done; '
               'exec sh "$0" busy')
        script = os.path.join(os.path.dirname(HERE), "lab", "dreampi_lab.sh")
        run = 'mkdir -p "$SB_LAB_ROOT/proc/$$"; ' + own
        p = subprocess.run(["sh", "-c", run, script], env=pi.env, stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual((p.returncode, p.stdout), (3, ""))
        pi.put(pi.root + "/proc/201/stat", "201 (dcnet) S 1 100 100 0\n")
        p = subprocess.run(["sh", "-c", run.replace("200 201", "200"), script], env=pi.env, stdout=subprocess.PIPE)
        self.assertEqual(p.returncode, 0)               # a real call's program beside it still does

    def test_every_program_a_call_runs_is_seen(self):
        for unit in (0, 1):
            for cmd in ("/home/pi/dreampi/dcnet.rpi -t /dev/ttyACM0 -b 115200 -p 7654", "/usr/sbin/pppd /dev/ttyACM0",
                        "/bin/sh /usr/bin/pon dreamcast", "tail -F /var/log/messages -n 1", "/opt/some-new-thing"):
                self.assertIn("DreamPi runs", self.busy(active=unit, procs={200: cmd}) or "", cmd)
        self.assertIn("pppd", self.busy(pgrep=0))

    def test_sockets_and_an_answer_under_way(self):
        self.assertIn("helper", self.busy(ss_helper="0 0 127.0.0.1:20011 127.0.0.1:4000"))
        self.assertIn("TCP", self.busy(ss_tcp="0 0 1.1.1.1:5 2.2.2.2:4821 users:((python,pid=100,fd=9))"))
        self.assertIn("UDP", self.busy(ss_udp="ESTAB 0 0 1.1.1.1:5 2.2.2.2:6 users:((python,pid=100,fd=9))"))
        self.assertIn("answered a call", self.busy(marks=["INFO <LISTENING>", "INFO Heard: 7926", "INFO ATA"]))
        self.assertIsNone(self.busy(marks=["INFO Heard: 7926", "INFO <LISTENING>"]))

    def test_a_look_that_fails_or_says_nothing_is_never_idle(self):
        for active in (0, 1):
            for tool, hows in (("grep", (2, 127, "killed")), ("tr", (1, 127, "killed")), ("ss", (1, 127, "killed")),
                               ("pgrep", (2, 127, "killed", "empty")), ("cat", (1, 127, "empty")),
                               ("journalctl", (1, 127, "killed", "empty")),
                               ("systemctl", (1, 127, "killed", "empty")), ("timeout", (127, "killed", "empty")),
                               ("id", (1, "empty"))):
                for how in hows:
                    pi = Pi(self, active=active, procs={200: "sudo true"})
                    pi.broken(tool, how)
                    rc, _ = pi.run("dreampi_lab.sh", "busy")
                    self.assertNotEqual(rc, 3, (tool, how, active, pi.out))
        for when, o in (("*pid=*", dict(marks=["x"], ss_udp="UNCONN 0 0 *:20001 *:* users:((python,pid=100,fd=9))")),
                        ("*Heard*", dict(marks=["INFO Heard: 7926"]))):         # each grep on its own
            pi = Pi(self, **o)
            pi.broken("grep", 127, when)
            self.assertEqual(pi.run("dreampi_lab.sh", "busy")[0], 0, when)
            self.assertIn("grep failed", pi.out)
        self.assertIn("lacks its main process", self.busy(NO_MAIN="1", procs={200: "sudo true"}) or "")
        self.assertIn("only root", self.busy(uid=1000) or "")
        pi = Pi(self, procs={200: "sudo true"})
        os.remove(pi.root + "/proc/200/cmdline")
        self.assertEqual(pi.run("dreampi_lab.sh", "busy")[0], 0)
        self.assertIn("cannot be read", pi.out)

    def test_status_never_calls_a_failed_look_none(self):
        for tool, how in (("grep", 127), ("ss", "killed"), ("journalctl", "empty"), ("pgrep", "parent")):
            pi = Pi(self)
            pi.broken(tool, how)
            pi.run("play_modem.sh", "status")
            self.assertIn("call: cannot tell", pi.out)
            self.assertNotIn("call: none", pi.out)

    def test_what_it_cannot_tell_is_busy(self):
        for o in (dict(ss_fails="*sport?=*"), dict(ss_fails="*sport?!=*"),
                  dict(ss_fails="*-Hunap*"), dict(journal_rc=1), dict(pgrep=3), dict(cgroup="elsewhere"), dict(dreampi="unknown")):
            self.assertIn("cannot tell", self.busy(**o) or "", o)


if __name__ == "__main__":
    unittest.main()
