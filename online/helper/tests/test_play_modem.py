#!/usr/bin/env python3
"""play_modem.py and lab/play_modem.sh: the answering modem's setting for normal play, on the lab's wrapper.
python3 -m unittest -v test_play_modem"""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import dreampi_lab  # noqa: E402
import play_modem  # noqa: E402
from fake_systemd import D, W, Pi  # noqa: E402


class Ctl(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.path = os.path.join(self.d, "ctl.json")

    def test_each_play_setting_is_the_labs_answer_commands(self):
        rep = play_modem.lab_matrix.EC_REPORT_AT
        self.assertEqual(play_modem.ctl("default", 1)["answer_at"], rep)
        self.assertEqual(play_modem.ctl("ec_off", 1)["answer_at"], rep + ["AT\\N0"])
        self.assertEqual(play_modem.ctl("comp_off", 1)["answer_at"], rep + ["AT%C0"])
        self.assertEqual(play_modem.ctl("v32b", 1)["answer_at"], rep + ["AT+MS=V32B"])
        self.assertEqual(play_modem.ctl("v32b", 1)["stats_at"], ["AT&V", "AT&V1", "AT%L", "AT%Q", "AT+MS?", "AT#UD"])
        self.assertEqual(play_modem.ctl("report", 1)["answer_at"], rep)
        self.assertEqual(play_modem.ctl("v34", 1)["answer_at"], rep + ["AT+MS=V34"])
        self.assertEqual(play_modem.ctl("v34_ecoff", 1)["answer_at"], rep + ["AT+MS=V34", "AT\\N0"])
        self.assertEqual(play_modem.ctl("v34_only", 1)["answer_at"], rep + ["AT+MS=V34,0"])
        self.assertEqual(play_modem.ctl("v32", 1)["answer_at"], rep + ["AT+MS=V32"])
        self.assertEqual(play_modem.ctl("v22b", 1)["answer_at"], rep + ["AT+MS=V22B"])
        self.assertEqual(play_modem.ctl("direct", 1)["answer_at"], rep + ["AT\\N1"])

    def test_no_command_is_sent_twice(self):
        for name in play_modem.lab_matrix.SETUPS:
            a = play_modem.ctl(name, 1)["answer_at"]
            self.assertEqual(len(a), len(set(a)), name)

    def test_every_setting_is_one_the_wrapper_takes(self):
        now = time.time()
        for name in play_modem.lab_matrix.SETUPS:
            play_modem.write(self.path, play_modem.ctl(name, now + 60))
            self.assertEqual(dreampi_lab.read_control(self.path, now, os.getuid())["setup"], name)

    def test_an_unknown_setting_is_refused(self):
        with self.assertRaises(ValueError):
            play_modem.ctl("ec_of", 1)

    def test_the_wrapper_takes_the_written_file_at_an_answer(self):
        now = time.time()
        play_modem.write(self.path, play_modem.ctl("ec_off", now + 60))
        c = dreampi_lab.read_control(self.path, now, os.getuid())
        self.assertEqual((c["setup"], c["answer_at"][-1]), ("ec_off", "AT\\N0"))
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o644)
        self.assertIsNone(dreampi_lab.read_control(self.path, now + 61, os.getuid()))
        self.assertRegex(play_modem.show(self.path, now, os.getuid()), "^ec_off is live until .*AT.N0, then DreamPi's")
        self.assertIn("no live control file", play_modem.show(self.path, now + 61, os.getuid()))
        self.assertIn("the wrapper is not running", play_modem.show(self.path, now, os.getuid(), up=False))

    def test_only_a_setting_that_names_no_modulation_keeps_the_usual_one(self):
        usual = [n for n in play_modem.lab_matrix.SETUPS if play_modem.ctl(n, 1)["usual_ms"]]
        self.assertEqual(sorted(usual), ["comp_off", "default", "direct", "ec_comp_off", "ec_off", "report"])

    def test_a_setting_that_would_change_the_modem_for_good_is_never_written(self):
        c = dict(play_modem.ctl("default", 1), answer_at=["AT&W"])
        with self.assertRaises(ValueError):
            play_modem.write(self.path, c)
        self.assertFalse(os.path.exists(self.path))


class Runner(unittest.TestCase):
    """lab/play_modem.sh, and the real lab/dreampi_lab.sh under it, on fake_systemd's stubs."""

    def go(self, *args, **o):
        self.pi = Pi(self, **o)
        self.pi.calls()
        return self.pi.run("play_modem.sh", *args)

    def test_a_setting_comes_with_the_wrapper_and_is_reported_once_it_listens(self):
        rc, calls = self.go("ec_off", "3600")
        self.assertEqual(rc, 0, self.pi.out)
        self.assertIn("RuntimeMaxSec=5400", calls[0])
        self.assertEqual(calls[1:], ["accepted", "systemctl stop dreampi.service",
                                     "logger -t sb-play-modem -- modem setting ec_off (wrapper started for 3600 s, "
                                     "listening)"])
        c = self.pi.ctl()
        self.assertEqual((c["answer_at"][-1], c["usual_ms"]), ("AT\\N0", True))
        self.assertAlmostEqual(c["deadline"], time.time() + 3600, delta=30)

    def test_the_default_limit_is_two_hours(self):
        rc, calls = self.go("default")
        self.assertIn("RuntimeMaxSec=9000", calls[0])
        self.assertAlmostEqual(self.pi.ctl()["deadline"], time.time() + 7200, delta=30)

    def test_a_wrapper_that_ends_at_once_is_never_reported_as_a_live_setting(self):
        rc, calls = self.go("comp_off", "600", MAIN_S="0.2", marks=["ImportError: x"])
        self.assertNotEqual(rc, 0)
        self.assertIn("ImportError: x", self.pi.out)
        self.assertNotIn("logger", " ".join(calls))
        self.assertIsNone(self.pi.ctl())
        self.assertEqual((self.pi.state(W), self.pi.state(D)), ("inactive", "active"))

    def test_a_wrapper_that_never_listens_is_taken_down_again(self):
        fake = os.path.join(tempfile.mkdtemp(), "py")
        self.addCleanup(shutil.rmtree, os.path.dirname(fake))
        with open(fake, "w") as f:              # play_modem.py listening says no
            f.write('#!/bin/sh\n[ "$2" != listening ] || exit 1\nexec "%s" "$@"\n' % sys.executable)
        os.chmod(fake, 0o755)
        rc, calls = self.go("comp_off", "600", SB_PLAY_PYTHON=fake, marks=["no internet"])
        self.assertNotEqual(rc, 0)
        self.assertIn("did not come up", self.pi.out)
        self.assertIn("no internet", self.pi.out)
        self.assertIsNone(self.pi.ctl())
        self.assertEqual((self.pi.state(W), self.pi.state(D)), ("inactive", "active"))

    def test_a_unit_that_is_refused_leaves_no_setting_and_dreampi_untouched(self):
        rc, calls = self.go("comp_off", "600", NO_WRAPPER="1")
        self.assertNotEqual(rc, 0)
        self.assertEqual((len(calls), self.pi.state(D)), (1, "active"))
        self.assertEqual([f for f in os.listdir(self.pi.dir) if f.startswith("ctl")], [])

    def test_with_the_wrapper_running_only_the_control_file_changes_and_the_time_counts_from_now(self):
        rc, calls = self.go("v32b", "900", active=1, ss_helper="ESTAB 0 0 127.0.0.1:20011 127.0.0.1:40000")
        self.assertEqual(rc, 0, self.pi.out)
        self.assertEqual(calls, ["logger -t sb-play-modem -- modem setting v32b for 900 s (from the next call; the "
                                 "wrapper was running)"])
        c = self.pi.ctl()
        self.assertEqual((c["answer_at"][-1], c["usual_ms"]), ("AT+MS=V32B", False))
        self.assertAlmostEqual(c["deadline"], time.time() + 900, delta=30)
        up = int(self.pi.read(self.pi.root + "/proc/uptime").split()[0])
        self.assertEqual(self.pi.read(self.pi.dir + "/end").split(), [str(up + 900), str(up + 2400)])

    def test_a_time_past_the_wrappers_own_end_is_capped_and_says_so(self):
        rc, calls = self.go("v32b", "7200", active=1, hard=1000)
        self.assertEqual(rc, 0, self.pi.out)
        self.assertIn("capped to 1000 s, until ", self.pi.out)
        self.assertIn("v32b for 1000 s", calls[-1])
        self.assertAlmostEqual(self.pi.ctl()["deadline"], time.time() + 1000, delta=30)

    def test_a_call_up_is_never_cut_by_starting_the_wrapper(self):
        for o in (dict(ss_helper="ESTAB 0 0 127.0.0.1:20011 127.0.0.1:40000"),
                  dict(ss_tcp='0 0 10.0.0.70:5000 1.2.3.4:4821 users:((python,pid=100,fd=9))'),
                  dict(procs={200: "/home/pi/dreampi/dcnet.rpi -t /dev/ttyACM0"}), dict(pgrep=0)):
            rc, calls = self.go("ec_off", **o)
            self.assertEqual((rc, calls), (1, []), o)
            self.assertIn("a call is up (", self.pi.out)
            self.assertIsNone(self.pi.ctl())
        rc, calls = self.go("ec_off", SB_PLAY_FORCE="1", pgrep=0)
        self.assertEqual(rc, 0, self.pi.out)

    def test_only_the_checks_3_means_no_call(self):
        """A check that fails (exit 1, 2, 127) or is killed is no answer: off and a start refuse as with a call up."""
        lab = os.path.join(tempfile.mkdtemp(), "lab")
        self.addCleanup(shutil.rmtree, os.path.dirname(lab))
        os.mkdir(lab)
        src = os.path.dirname(HERE)
        for f in os.listdir(src):
            if f.endswith(".py"):
                os.symlink(os.path.join(src, f), os.path.join(os.path.dirname(lab), f))
        play = os.path.join(lab, "play_modem.sh")
        shutil.copy(os.path.join(src, "lab", "play_modem.sh"), play)
        for how, code in (("exit 1", 1), ("exit 2", 2), ("exit 127", 127), ("kill -9 $$", 137), ("exit 3", None)):
            with open(os.path.join(lab, "dreampi_lab.sh"), "w") as f:
                f.write('[ "$1" != busy ] || { %s; }\nexec sh "%s" "$@"\n' % (
                    how, os.path.join(src, "lab", "dreampi_lab.sh")))
            for args, o in ((("ec_off", "600"), {}), (("off",), dict(active=1, ctl="comp_off"))):
                pi = Pi(self, **o)
                pi.calls()
                before = pi.state(W), pi.state(D), pi.ctl()
                rc, calls = pi.run(play, *args)
                if code is None:
                    self.assertEqual(rc, 0, pi.out)
                    continue
                self.assertEqual((rc, calls), (1, []), (how, args, pi.out))
                self.assertIn("a call is up (cannot tell: the check failed, exit %d)" % code, pi.out)
                self.assertEqual((pi.state(W), pi.state(D), pi.ctl()), before)
                self.assertEqual(pi.run(play, *args, SB_PLAY_FORCE="1")[0], 0, pi.out)

    def test_another_start_under_way_changes_nothing(self):
        rc, calls = self.go("ec_off", locked=1)
        self.assertEqual((rc, calls), (1, []))
        steps = self.pi.step(0, "", "play_modem.sh", "ec_off")
        self.assertTrue(steps[-1].startswith("flock"), steps[-1])       # its own look at the lock, not its child's
        self.assertIsNone(self.pi.ctl())

    def test_off_stops_the_wrapper_and_removes_the_setting(self):
        rc, calls = self.go("off", active=1, ctl="ec_off")
        self.assertEqual(rc, 0, self.pi.out)
        self.assertEqual(calls[:2], ["systemctl stop sb-lab-dreampi.service",
                                     "systemctl --no-block start dreampi.service"])      # the unit's ExecStopPost
        self.assertIn("logger -t sb-play-modem -- modem setting off (DreamPi alone)", calls)
        self.assertIsNone(self.pi.ctl())
        self.assertEqual(self.pi.state(D), "active")

    def test_off_with_no_wrapper_and_dreampi_down_brings_dreampi_back(self):
        """The review's 1: start cut between the stop of dreampi.service and systemd-run; off said "the wrapper was not
        running", exit 0, with DreamPi down."""
        rc, calls = self.go("off", dreampi="inactive", ctl="ec_off")
        self.assertEqual(rc, 0, self.pi.out)
        self.assertIn("systemctl --no-block start dreampi.service", calls)
        self.assertEqual(self.pi.state(D), "active")
        self.assertIsNone(self.pi.ctl())

    def test_off_that_cannot_bring_dreampi_back_is_loud_and_fails(self):
        for o in (dict(dreampi="failed"), dict(active=1)):
            rc, calls = self.go("off", fails=9999, **o)
            self.assertNotEqual(rc, 0, o)
            self.assertIn("DREAMPI IS NOT RUNNING", self.pi.out)
            self.assertIn("sudo systemctl start dreampi.service", self.pi.out)
            self.assertNotIn("logger", " ".join(calls))

    def test_off_with_a_call_up_changes_nothing_and_fails(self):
        rc, calls = self.go("off", active=1, ctl="ec_off", ss_helper="ESTAB 0 0 127.0.0.1:20011 127.0.0.1:40000")
        self.assertEqual((rc, calls), (1, []))
        self.assertIn("off", self.pi.out)
        self.assertEqual(self.pi.ctl()["setup"], "ec_off")

    def test_an_unknown_setting_or_time_touches_no_service(self):
        for args in (("ecoff",), ("ec_off", "2h"), ("ec_off", "0"), ("ec_off", "-5")):
            rc, calls = self.go(*args)
            self.assertEqual((rc, calls), (2, []), args)

    def test_status_says_what_is_live_and_until_when(self):
        rc, _ = self.go("status", active=1, ctl="comp_off")
        self.assertEqual(rc, 0, self.pi.out)
        self.assertIn("comp_off is live until ", self.pi.out)
        self.assertRegex(self.pi.out, r"wrapper: running until \d\d:\d\d:\d\d; a call up then may finish, until ")
        rc, _ = self.go("status", ctl="comp_off")
        self.assertIn("no setting is live: the wrapper is not running", self.pi.out)
        self.assertNotIn("is live until", self.pi.out)
        rc, _ = self.go("status", dreampi="failed")
        self.assertEqual(rc, 1)
        self.assertIn("DREAMPI IS NOT RUNNING", self.pi.out)

    def test_calls_needs_no_root_and_says_when_nothing_is_live(self):
        self.pi = pi = Pi(self, uid=1000)
        os.mkdir(pi.dir)
        with open(os.path.join(pi.dir, "out.jsonl"), "w") as f:
            f.write(json.dumps(dict(ev="answered", setup="comp_off", connect=True, t=5.0,
                                    lines=["+DR: NONE", "CONNECT 14400/LAPM"])) + "\n")
        rc, _ = pi.run("play_modem.sh", "calls")
        self.assertEqual(rc, 0, pi.out)
        self.assertRegex(pi.out, "comp_off +ec lapm  comp none")
        self.assertIn("The wrapper is not running: no setting is live", pi.out)
        with open(os.path.join(os.path.dirname(HERE), "lab", "play_modem.sh")) as f:
            self.assertIn("|comp_off|", f.read().split("SETTINGS=")[1])

    def test_only_root(self):
        rc, calls = self.go("default", uid=1000)
        self.assertEqual((rc, calls), (1, []))


class Listening(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, play_modem.lab_mode, "journal_listening", play_modem.lab_mode.journal_listening)

    def heard(self, v):
        play_modem.lab_mode.journal_listening = lambda mode, since: v

    def test_listening_and_still_active(self):
        self.heard(True)
        self.assertIsNotNone(play_modem.listening("sb-lab-dreampi", 0, up=lambda u: True))
        self.assertIsNone(play_modem.listening("sb-lab-dreampi", 0, up=lambda u: False))    # listened, then ended

    def test_dreampis_own_service_may_take_a_few_looks_to_be_up(self):
        self.heard(True)
        looks = [False, False, True]
        self.assertIsNotNone(play_modem.listening("dreampi", 0, poll=0.01, up=lambda u: looks.pop(0)))
        self.assertEqual(looks, [])
        self.assertIsNone(play_modem.listening("dreampi", 0, poll=0.01, up=lambda u: False))

    def test_a_wrapper_that_ended_is_not_waited_for(self):
        self.heard(False)
        t0 = time.monotonic()
        self.assertIsNone(play_modem.listening("sb-lab-dreampi", 0, up=lambda u: False))
        self.assertLess(time.monotonic() - t0, 1)

    def test_never_listening_ends_at_the_limit(self):
        self.heard(False)
        self.assertIsNone(play_modem.listening("sb-lab-dreampi", 0, 0.05, 0.01, up=lambda u: True))


class Calls(unittest.TestCase):
    def events(self, setup, connect, er, dr, own=("AT%C0", "OK"), t=1000.0):
        return [dict(ev="answer_at", setup=setup, cmd="AT+ER=1", result="OK", lines=[]),
                dict(ev="answer_at", setup=setup, cmd=own[0], result=own[1], lines=[]),
                dict(ev="answer", setup=setup, t=t - 15),
                dict(ev="answered", setup=setup, connect=True, t=t, lines=[er, dr, connect] if er else [connect]),
                dict(ev="restore", setup=setup, cmd="ATZ", result="OK", lines=[], t=t + 60)]

    def calls(self, evs, junk=False, up=True):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        p = os.path.join(d, "out.jsonl")
        with open(p, "w") as f:
            for e in evs:
                f.write(json.dumps(e) + "\n")
            if junk:
                f.write("{torn\n7\n")
        return play_modem.calls(p, up)

    def test_one_line_per_answered_call_with_what_the_modem_said(self):
        evs = (self.events("comp_off", "CONNECT 57600/V32B/LAPM/NONE/14400", None, None) +
               self.events("default", "CONNECT 14400/LAPM/V42BIS", "+ER: LAPM", "+DR: V42BIS", ("AT+MS=V32B", "OK")))
        out = self.calls(evs, junk=True)
        self.assertEqual(len(out), 2)
        self.assertRegex(out[0], r"  comp_off +ec lapm  comp none  CONNECT 57600/V32B/LAPM/NONE/14400  \[%C0 OK\]$")
        self.assertRegex(out[1], r"  default +ec lapm  comp v42bis  CONNECT 14400/LAPM/V42BIS  \[\+MS=V32B OK\]$")

    def test_the_times_are_this_devices_local_time(self):
        out = self.calls(self.events("comp_off", "CONNECT", None, None))
        when = [time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) for t in (1000, 1060)]
        self.assertTrue(out[0].startswith("%s  to %s  " % tuple(when)), out[0])

    def test_a_refused_command_is_flagged_loudly(self):
        out = self.calls(self.events("comp_off", "CONNECT 14400/LAPM", None, None, ("AT%C0", "ERROR")))
        self.assertIn("[%C0 ERROR]  !!! NOT TAKEN BY THE MODEM: %C0 ERROR: this call is not this setting", out[0])
        evs = self.events("comp_off", "CONNECT 14400/LAPM", None, None)
        self.assertNotIn("!!!", self.calls(evs)[0])
        evs[0]["result"] = "ERROR"
        self.assertTrue(self.calls(evs)[0].endswith("(no report from: +ER=1)"))

    def test_the_wrappers_start_and_end_and_a_call_without_a_setting_are_shown(self):
        evs = [dict(ev="start", t=900.0)] + self.events("comp_off", "CONNECT", None, None)[:-1] + [
            dict(ev="answered", setup=None, connect=True, t=2000.0, lines=["CONNECT 14400"]),
            dict(ev="end", t=3000.0, why="timeout")]
        out = self.calls(evs, up=False)
        self.assertEqual(len(out), 5)
        self.assertIn("wrapper started", out[0])
        self.assertIn("  to %s  comp_off" % time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(2000)), out[1])
        self.assertIn("  to %s  no setting  " % time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(3000)), out[2])
        self.assertIn("wrapper ended (timeout): DreamPi answers alone, no setting", out[3])
        self.assertIn("The wrapper is not running: no setting is live", out[4])

    def test_a_call_still_up_ends_now_only_while_the_wrapper_runs(self):
        evs = self.events("comp_off", "CONNECT", None, None)[:-1]
        self.assertIn("  to now  ", self.calls(evs)[0])
        self.assertIn("  to ?  ", self.calls(evs, up=False)[0])

    def test_a_modem_that_said_nothing_is_unknown_not_none(self):
        out = self.calls(self.events("comp_off", "CONNECT 14400", None, None))
        self.assertIn("ec unknown  comp unknown  CONNECT 14400", out[0])

    def test_a_call_that_never_answered_is_not_listed(self):
        evs = [dict(ev="answer_at", setup="x", cmd="AT", result="OK", lines=[]), dict(ev="answer", setup="x", t=1.0)]
        self.assertEqual(self.calls(evs), [])

    def test_the_extended_connect_text_still_answers(self):
        import dreampi_answer

        class Ser:
            data = b"+ER: LAPM\r\n+DR: NONE\r\nCONNECT 14400/LAPM\r\n"

            def write(self, b):
                pass

            def read(self, n):
                c, self.data = self.data[:n], self.data[n:]
                return c
        self.assertTrue(dreampi_answer.answer(Ser(), 5))
        self.assertEqual(dreampi_answer.LAST[-1], "CONNECT 14400/LAPM")


if __name__ == "__main__":
    unittest.main()
