"""online/tools/test_delaylog.py -- delaylog.py reads sbhelper's own lockstep log lines."""
import io
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import delaylog  # noqa: E402

SID = "7A3AE9D7"


def at(sec, text, day="2026-12-22", base=(15, 11, 0)):
    s = base[0] * 3600 + base[1] * 60 + base[2] + sec
    return "%s %02d:%02d:%02d,%03d sbhelper INFO %s" % (day, s // 3600 % 24, s // 60 % 60, s % 60,
                                                          round(s % 1 * 1000), text)


def health(sec, delay, rtt="113 ms", loop="194 ms", bad=0, stalls=0, desync=0, sid=SID, fps=15):
    return at(sec, "lockstep %s: %d frames/s, Saturn link 135 B/s up 61 B/s down; frame 509, delay %d; our Saturn: "
              "run 504, 508 packets, 4611 B up, 2130 B down, lead 3.8, 1 runs began before their bundle was sent, "
              "0 go-backs (0 bundles resent), 1 runs filled, %d bad packets, round trip %s, loop %s, hook A4 (queue "
              "32, every run, bundles held over the last 100 runs: fewest 2, median 2, most 4); its counts: stalls "
              "%d, drops 0, rx errors 0; desyncs %d; seats given up none; late pads 59; last pad in by seat 332/147; "
              "seats 1:0/0/0 2:6/0/0" % (sid, fps, delay, bad, rtt, loop, stalls, desync))


def log(*more):
    return [at(0, "lockstep %s: seat 1 of 2, delay 4, game 91E8401E, 4-byte pads; we are the host; START waits for "
               "our Saturn's POLL" % SID),
            at(1, "lockstep %s: our Saturn said GO" % SID),
            at(10, "lockstep %s: input delay 4 -> 6 frames at frame 5 (asks: A 0, B 8)" % SID),
            at(20, "lockstep %s: 60 runs/s -> 20: input delay 6 -> 3 frames at frame 50 (150 ms)" % SID)] + list(more)


class Parse(unittest.TestCase):
    def one(self, lines):
        s = delaylog.parse(lines, "x")
        self.assertEqual(len(s), 1)
        return s[0]

    def test_the_delay_is_weighted_by_time_and_divided_by_the_rate_held_then(self):
        s = self.one(log(at(61, "lockstep %s ended (done): x" % SID)))
        # GO at 1 s: 9 s of 4 runs at 60/s, 10 s of 6 at 60/s, then 3 at 20/s; the first 30 s end at 31 s
        want = (9 * 4 / 60.0 + 10 * 6 / 60.0 + 11 * 3 / 20.0) * 1000 / 30.0
        self.assertAlmostEqual(delaylog.mean_delay_ms(s, s.go, s.go + 30), want, places=6)
        self.assertAlmostEqual(delaylog.rows(s)[0]["held_ms"], want, places=6)

    def test_the_played_rate_is_the_health_lines_and_what_they_do_not_cover_counts_for_nothing(self):
        s = self.one(log(health(11, 4, fps=20), health(21, 3, fps=10), health(31, 3, fps=0),
                         at(41, "lockstep %s ended (done): x" % SID)))
        # GO at 1: 4 runs to 10 s, 6 to 20 s, 3 after; line 11 (20/s) covers 1-11, line 21 (10/s) 11-21, line 31 reads 0
        r = delaylog.rows(s)[0]
        want = (9 * 4 * 1000 / 20.0 + 1 * 6 * 1000 / 20.0 + 9 * 6 * 1000 / 10.0 + 1 * 3 * 1000 / 10.0) / 20.0
        self.assertAlmostEqual(r["delay_ms"], want, places=6)
        self.assertAlmostEqual(r["held_ms"], (9 * 4 / 60.0 + 10 * 6 / 60.0 + 11 * 3 / 20.0) * 1000 / 30.0, places=6)
        self.assertAlmostEqual(r["runs"], (9 * 4 + 10 * 6 + 11 * 3) / 30.0, places=6)
        self.assertIsNone(delaylog.rows(s)[1]["delay_ms"])          # 31-41 s: only a 0 reading, so nothing is known
        self.assertIsNotNone(delaylog.rows(s)[1]["held_ms"])

    def test_the_table_has_the_played_the_held_and_the_runs_columns(self):
        out = delaylog.table(delaylog.parse(log(health(11, 4, fps=20)), "x"))
        self.assertIn("delay ms  at held rate  delay runs", out)

    def test_changes_are_counted_by_the_stretch_they_fall_in(self):
        s = self.one(log(at(100, "lockstep %s: input delay 3 -> 4 frames at frame 290 (asks: A 8, B 4)" % SID),
                         health(130, 4)))
        self.assertEqual([x["changes"] for x in delaylog.rows(s)], [2, 1, 0])

    def test_round_trip_and_loop_are_the_median_of_the_stretchs_health_lines(self):
        s = self.one(log(health(11, 4, rtt="100 ms", loop="190 ms"), health(21, 3, rtt="120 ms", loop="200 ms"),
                         health(31, 3, rtt="130 ms", loop="210 ms"), health(41, 3, rtt="150 ms", loop="230 ms"),
                         health(51, 3, rtt="unknown", loop="unknown")))
        r = delaylog.rows(s)
        self.assertEqual((r[0]["rtt"], r[0]["loop"]), (110, 195))
        self.assertEqual((r[1]["rtt"], r[1]["loop"]), (140, 220))
        self.assertIsNone(r[2]["rtt"])

    def test_counters_are_what_the_stretch_gained(self):
        s = self.one(log(health(11, 4, stalls=1, bad=2), health(21, 3, stalls=3, bad=2, desync=0),
                         health(41, 3, stalls=4, bad=5, desync=1), health(61, 3, stalls=4, bad=5, desync=1)))
        r = delaylog.rows(s)
        self.assertEqual((r[0]["stalls"], r[0]["bad"], r[0]["desync"]), (3, 2, 0))
        self.assertEqual((r[1]["stalls"], r[1]["bad"], r[1]["desync"]), (1, 3, 1))
        self.assertIsNone(r[2]["stalls"])

    def guest(self, *more):
        return [at(0, "lockstep %s: seat 2 of 2, delay 4, game 91E8401E, 4-byte pads; host 1A2B3C4D; START waits for "
                   "our Saturn's POLL" % SID), at(1, "lockstep %s: our Saturn said GO" % SID)] + list(more)

    def test_a_log_that_is_not_the_hosts_uses_the_delay_in_its_health_lines(self):
        """Only the host logs the changes: the other helper's log read 372 ms where its own 10 s lines said 257 ms."""
        s = self.one(self.guest(health(11, 4, fps=20), health(21, 6, fps=20), health(31, 8, fps=10), health(141, 8)))
        r = delaylog.rows(s)
        self.assertAlmostEqual(r[0]["runs"], (4 + 6 + 8) / 3.0, places=6)
        self.assertAlmostEqual(r[0]["delay_ms"], (200 + 300 + 800) / 3.0, places=6)
        self.assertIsNone(r[0]["held_ms"])
        self.assertIsNone(r[0]["changes"])                      # not logged, so not 0
        self.assertIsNone(r[1]["runs"])                         # 31-131 s: no line covers it
        s = self.one(self.guest(health(11, 4), at(21, "lockstep %s: input delay 6 -> 9 frames at frame 5 (asks: A 9)"
                                                  % SID), at(31, "lockstep %s ended (done): x" % SID)))
        self.assertAlmostEqual(delaylog.rows(s)[0]["runs"], (10 * 4 + 10 * 9) / 20.0, places=6)   # became the host
        s = self.one(log(health(11, 9), health(31, 9)))
        self.assertAlmostEqual(delaylog.rows(s)[0]["runs"], (9 * 4 + 10 * 6 + 11 * 3) / 30.0, places=6)  # the host's

    def test_a_log_without_the_start_has_no_baseline_for_one_reading(self):
        s = self.one([health(11, 4, stalls=7), at(12, "lockstep %s: input delay 4 -> 5 frames at frame 5 (asks: A 5)"
                                                    % SID)])
        self.assertIsNone(delaylog.rows(s)[0]["stalls"])
        self.assertEqual(delaylog.rows(s)[0]["held_ms"], delaylog.mean_delay_ms(s, s.t0(), s.t0() + 30))

    def test_what_the_log_does_not_say_prints_a_dash(self):
        out = delaylog.table(delaylog.parse(log(health(11, 4, rtt="unknown", loop="unknown")), "x"))
        rows = [ln.split() for ln in out.splitlines()[2:5]]
        self.assertEqual(rows[0][-6:], ["2", "-", "-", "0", "0", "0"])      # stretch 1: no rtt, loop; counters seen
        self.assertEqual(rows[1][-7:], ["-"] * 7)                         # the log ends before stretch 2
        self.assertNotIn("nan", out)

    def test_journalctl_prefix_and_midnight(self):
        pre = "Dec 22 23:59:%02d dreampi python3[44]: "
        lines = [pre % 50 + at(-10, "lockstep %s: seat 1 of 2, delay 4, game 91E8401E, 4-byte pads; x" % SID,
                               base=(23, 59, 60)),
                 pre % 55 + at(-5, "lockstep %s: our Saturn said GO" % SID, base=(23, 59, 60)),
                 "Dec 23 00:00:20 dreampi python3[44]: " + at(20, "lockstep %s: input delay 4 -> 8 frames at frame 9 (asks: A 8)"
                                                              % SID, base=(23, 59, 60)).replace("2026-12-22", "2026-12-23")]
        s = self.one(lines)
        self.assertAlmostEqual(s.last - s.go, 25.0, places=3)
        nodate = [re.sub(r"\d{4}-\d\d-\d\d ", "", ln) for ln in lines]
        t = self.one(nodate)
        self.assertAlmostEqual(t.last - t.go, 25.0, places=3)

    def test_two_sessions_are_told_apart(self):
        a = log() + [ln.replace(SID, "11111111") for ln in log()]
        self.assertEqual([s.sid for s in delaylog.parse(a, "")], [SID, "11111111"])


class Cli(unittest.TestCase):
    def run_cli(self, argv, stdin=""):
        return subprocess.run([sys.executable, "-B", os.path.join(HERE, "delaylog.py")] + argv, input=stdin,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=30)

    def test_stdin_and_labels_side_by_side(self):
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d)
        a, b = os.path.join(d, "a.log"), os.path.join(d, "b.log")
        for p, delay in ((a, 4), (b, 2)):
            with open(p, "w") as f:
                f.write("\n".join(log(health(11, delay))) + "\n")
        p = self.run_cli(["--label", "default", a, "--label", "comp_off", b])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.count("stretch 0-30 s"), 1)
        self.assertIn("default", p.stdout)
        self.assertIn("comp_off", p.stdout)
        q = self.run_cli([], "\n".join(log(health(11, 4))))
        self.assertEqual(q.returncode, 0, q.stderr)
        self.assertIn("session %s" % SID, q.stdout)

    CALLS = """2026-12-22 15:00:00  wrapper started
2026-12-22 15:10:00  to 2026-12-22 15:12:30  comp_off        ec lapm  comp none  CONNECT 57600/V32B/LAPM  [%C0 OK]
2026-12-22 15:13:00  to now                  no setting      ec lapm  comp v42bis  CONNECT 57600/V32B/LAPM/V42B
"""

    def label(self, calls, start, last, **kw):
        s = delaylog.parse([at(0, "lockstep %s: our Saturn said GO" % SID, base=start, **kw),
                            at(last, "lockstep %s ended (done): x" % SID, base=start, **kw)], "by hand")[0]
        return delaylog.call_label(s, *delaylog.read_calls(calls.splitlines()))

    def test_a_session_is_labelled_by_the_call_it_was_played_on(self):
        self.assertEqual(self.label(self.CALLS, (15, 11, 0), 60), "comp_off")
        self.assertEqual(self.label(self.CALLS, (15, 14, 0), 60), "no setting")
        self.assertEqual(self.label(self.CALLS, (15, 12, 0), 120), "comp_off+no setting")      # it spans two calls
        self.assertEqual(self.label(self.CALLS, (15, 5, 0), 60), "?")               # the wrapper ran, no call is known
        self.assertEqual(self.label(self.CALLS, (14, 30, 0), 60), "no setting")     # before the wrapper
        ended = self.CALLS.replace("to now                ", "to 2026-12-22 15:20:00") + \
            "2026-12-22 15:20:00  wrapper ended (timeout): DreamPi answers alone, no setting\n"
        self.assertEqual(self.label(ended, (15, 21, 0), 60), "no setting")
        self.assertEqual(self.label(self.CALLS, (15, 11, 0), 60, day=""), "?")      # a log with no date
        self.assertEqual(self.label(self.CALLS.replace("to now", "to ?  "), (15, 14, 0), 60), "?")     # end not known
        no = self.CALLS.replace("[%C0 OK]", "[%C0 ERROR]  !!! NOT TAKEN BY THE MODEM: %C0 ERROR")
        self.assertEqual(self.label(no, (15, 11, 0), 60), "comp_off(refused)")
        self.assertEqual(self.label("no answered calls\n", (15, 11, 0), 60), "?")

    def test_calls_labels_beat_the_hand_given_ones(self):
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d)
        a, c = os.path.join(d, "a.log"), os.path.join(d, "calls")
        with open(a, "w") as f:
            f.write("\n".join(log(health(11, 4))) + "\n")
        with open(c, "w") as f:
            f.write(self.CALLS)
        for argv in (["--calls", c, "--label", "wrong", a], ["--label", "wrong", a, "--calls=" + c]):
            p = self.run_cli(argv)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("(comp_off)", p.stdout)
            self.assertNotIn("wrong", p.stdout)
        self.assertEqual(self.run_cli(["--calls", os.path.join(d, "none"), a]).returncode, 1)

    def test_the_calls_play_modem_prints_are_the_ones_read(self):
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "helper"))
        import json
        import tempfile
        import play_modem
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d)
        p = os.path.join(d, "out.jsonl")
        with open(p, "w") as f:
            for e in (dict(ev="start", t=100), dict(ev="answered", setup="today_comp_off", t=200, lines=["CONNECT 14400"]),
                      dict(ev="restore", setup="today_comp_off", t=300, result="OK", cmd="ATZ", lines=[]),
                      dict(ev="answered", setup=None, t=400, lines=[]), dict(ev="end", t=500, why="x")):
                f.write(json.dumps(e) + "\n")
        calls, wrapper = delaylog.read_calls(play_modem.calls(p, False))
        self.assertEqual([(b - a, n) for a, b, n in calls], [(100, "today_comp_off"), (100, "no setting")])
        self.assertEqual([w for _, w in wrapper], ["started", "ended"])

    def test_no_session_is_an_error(self):
        p = self.run_cli([], "nothing here\n")
        self.assertEqual(p.returncode, 1)


if __name__ == "__main__":
    unittest.main()
