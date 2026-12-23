#!/usr/bin/env python3
"""play_modem.py and lab/play_modem.sh: the answering modem's setting for normal play, on the lab's wrapper.
python3 -m unittest -v test_play_modem"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import dreampi_lab  # noqa: E402
import play_modem  # noqa: E402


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
        self.assertTrue(play_modem.show(self.path, now, os.getuid()).startswith("ec_off (answer_at AT+MR=2 "))
        self.assertTrue(play_modem.show(self.path, now + 61, os.getuid()).startswith("none"))

    def test_a_setting_that_would_change_the_modem_for_good_is_never_written(self):
        c = dict(play_modem.ctl("default", 1), answer_at=["AT&W"])
        with self.assertRaises(ValueError):
            play_modem.write(self.path, c)
        self.assertFalse(os.path.exists(self.path))


class Runner(unittest.TestCase):
    """lab/play_modem.sh (and the real lab/dreampi_lab.sh under it) with systemctl, systemd-run, chown, id, logger,
    pgrep, ss and journalctl stubbed on PATH; every call is logged except the is-active and show queries."""

    def run_sh(self, *args, **opt):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        self.dir = os.path.join(d, "lab")
        log = os.path.join(d, "calls")
        open(log, "w").close()
        stubs = {
            "systemctl": 'case "$1" in is-active) exit %d ;; show) exit 0 ;; esac\necho "systemctl $*" >> "%s"\n'
                         % (0 if opt.get("active") else 3, log),
            "timeout": 'shift; exec "$@"\n',
            "systemd-run": 'echo "systemd-run $*" >> "%s"\n' % log,
            "chown": 'exit 0\n',
            "id": 'if [ "$1 $2" = "-u pi" ]; then echo 1000; else echo %d; fi\n' % opt.get("uid", 0),
            "logger": 'echo "logger $*" >> "%s"\n' % log,
            "pgrep": 'exit 1\n',
            "ss": 'echo "%s"\n' % opt.get("ss", ""),
            "journalctl": 'echo "INFO <LISTENING>"\n',
        }
        for tool, body in stubs.items():
            p = os.path.join(d, tool)
            with open(p, "w") as f:
                f.write("#!/bin/sh\n" + body)
            os.chmod(p, 0o755)
        if opt.get("ctl"):
            os.makedirs(self.dir)
            play_modem.write(os.path.join(self.dir, "ctl.json"), play_modem.ctl(opt["ctl"], time.time() + 60))
        sh = os.path.join(os.path.dirname(HERE), "lab", "play_modem.sh")
        env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], SB_LAB_DIR=self.dir, SB_LAB_STOP_S="1",
                   SB_PLAY_PYTHON=sys.executable)
        p = subprocess.run(["sh", sh] + list(args), env=env, timeout=30, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True)
        self.out = p.stdout
        with open(log) as f:
            return p.returncode, f.read().splitlines()

    def ctl(self):
        try:
            with open(os.path.join(self.dir, "ctl.json")) as f:
                return json.load(f)
        except OSError:
            return None

    def test_a_setting_starts_the_wrapper_bounded_and_logs_it(self):
        rc, calls = self.run_sh("ec_off", "3600")
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(calls[0], "systemctl stop dreampi.service")
        self.assertIn("RuntimeMaxSec=3600", calls[1])
        self.assertIn("dreampi_lab.py --no-daemon", calls[1])
        self.assertIn("logger -t sb-play-modem -- modem setting ec_off (wrapper started for 3600 s)", calls)
        self.assertIn("logger -t sb-play-modem -- sb-lab-dreampi listening", calls)
        self.assertEqual(self.ctl()["answer_at"][-1], "AT\\N0")

    def test_with_the_wrapper_running_only_the_control_file_changes(self):
        rc, calls = self.run_sh("v32b", active=1, ss="ESTAB 0 0 127.0.0.1:20011 127.0.0.1:40000")
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(calls, ["logger -t sb-play-modem -- modem setting v32b (from the next call; the wrapper was "
                                 "running)"])
        self.assertEqual(self.ctl()["answer_at"][-1], "AT+MS=V32B")

    def test_a_call_up_is_never_cut_by_starting_the_wrapper(self):
        rc, calls = self.run_sh("ec_off", ss="ESTAB 0 0 127.0.0.1:20011 127.0.0.1:40000")
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [])
        self.assertIsNone(self.ctl())

    def test_off_stops_the_wrapper_and_removes_the_setting(self):
        rc, calls = self.run_sh("off", active=1, ctl="ec_off")
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(calls[0], "systemctl stop sb-lab-dreampi.service")
        self.assertIn("logger -t sb-play-modem -- modem setting off (DreamPi alone)", calls)
        self.assertIsNone(self.ctl())

    def test_off_with_a_call_up_changes_nothing(self):
        rc, calls = self.run_sh("off", active=1, ctl="ec_off", ss="ESTAB 0 0 127.0.0.1:20011 127.0.0.1:40000")
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [])
        self.assertEqual(self.ctl()["setup"], "ec_off")

    def test_an_unknown_setting_touches_no_service(self):
        rc, calls = self.run_sh("ecoff")
        self.assertEqual(rc, 2)
        self.assertEqual(calls, [])

    def test_calls_prints_the_wrappers_calls_and_usage_offers_comp_off(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        sh = os.path.join(os.path.dirname(HERE), "lab", "play_modem.sh")
        with open(os.path.join(d, "out.jsonl"), "w") as f:
            f.write(json.dumps(dict(ev="answered", setup="comp_off", connect=True, t=5.0,
                                    lines=["+DR: NONE", "CONNECT 14400/LAPM"])) + "\n")
        env = dict(os.environ, SB_LAB_DIR=d, SB_PLAY_PYTHON=sys.executable)
        p = subprocess.run(["sh", sh, "calls"], env=env, timeout=30, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertIn("comp_off", p.stdout)
        self.assertIn("comp none", p.stdout)
        with open(sh) as f:
            self.assertIn("|comp_off|", f.read().split("usage:")[1])

    def test_only_root(self):
        rc, calls = self.run_sh("default", uid=1000)
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [])


class Calls(unittest.TestCase):
    def events(self, setup, connect, er, dr):
        return [dict(ev="answer_at", setup=setup, cmd="AT+ER=1", result="OK", lines=[]),
                dict(ev="answer", setup=setup, t=1.0),
                dict(ev="answered", setup=setup, connect=True, t=1000.0,
                     lines=[er, dr, connect] if er else [connect]),
                dict(ev="restore", setup=setup, cmd="ATZ", result="OK", lines=[])]

    def write(self, evs, junk=False):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        p = os.path.join(d, "out.jsonl")
        with open(p, "w") as f:
            for e in evs:
                f.write(json.dumps(e) + "\n")
            if junk:
                f.write("{torn\n")
        return p

    def test_one_line_per_answered_call_with_what_the_modem_said(self):
        evs = (self.events("comp_off", "CONNECT 14400/LAPM", "+ER: LAPM", "+DR: NONE") +
               self.events("default", "CONNECT 14400/LAPM/V42BIS", "+ER: LAPM", "+DR: V42BIS"))
        out = play_modem.calls(self.write(evs, junk=True))
        self.assertEqual(len(out), 2)
        self.assertIn("comp_off", out[0])
        self.assertIn("CONNECT 14400/LAPM", out[0])
        self.assertTrue(out[0].endswith("ec lapm  comp none"), out[0])
        self.assertTrue(out[1].endswith("ec lapm  comp v42bis"), out[1])

    def test_a_modem_that_said_nothing_is_unknown_not_none(self):
        out = play_modem.calls(self.write(self.events("comp_off", "CONNECT 14400", None, None)))
        self.assertTrue(out[0].endswith("ec unknown  comp unknown"), out[0])

    def test_a_call_that_never_answered_is_not_listed(self):
        evs = [dict(ev="answer_at", setup="x", cmd="AT", result="OK", lines=[]), dict(ev="answer", setup="x", t=1.0)]
        self.assertEqual(play_modem.calls(self.write(evs)), [])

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
