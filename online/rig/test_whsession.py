#!/usr/bin/env python3
"""whsession.py and whverdict.py without an emulator.   /usr/bin/python3 -m unittest -v test_whsession   (from rig/)

WH_EVIDENCE=DIR: a two-seat adaptive session of whactive's (cN/sbhelper.log, cN/watch.log) through ski jumping and into a
second turn change; without it the verdict's tests are skipped."""

import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import whsession as ws  # noqa: E402
import whverdict as wv  # noqa: E402

REAL = os.environ.get("WH_EVIDENCE")
SLEEP = "import time\ntime.sleep(300)\n"
# a stand-in for whactive.py: it starts a console as macemu.py does (a session of its own, its folder in the command)
ROOT = """import subprocess, sys, time
d = sys.argv[1]
subprocess.run([sys.executable, "-c", "import subprocess,sys;subprocess.Popen(sys.argv[1:], start_new_session=True)",
                sys.executable, %r, d + "/c1/discs.m3u"])
subprocess.Popen([sys.executable, %r], start_new_session=True)
print("up", flush=True)
time.sleep(%s)
"""


def alive(p):
    return p.poll() is None


class Bench(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.dlink, self.mm = self.tmp / "dlink.py", self.tmp / "fakemm.py"
        for f in (self.dlink, self.mm):
            f.write_text(SLEEP)
        self.others = [subprocess.Popen(c, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for c in (       # someone else's console, and a reader of our own log
            [sys.executable, str(self.dlink), "/elsewhere/c1/discs.m3u"],
            ["tail", "-f", str(self.tmp / "ev/dlink.py/x"), "/dev/null"])]
        self.addCleanup(self.end_others)

    def end_others(self):
        for p in self.others:
            p.kill()
            p.wait()

    def root(self, secs):
        (self.tmp / "whactive.py").write_text(ROOT % (str(self.dlink), str(self.mm), secs))

    def left(self):
        me = str(self.tmp)
        return [c for p, (_, _, c) in ws.ps().items() if me in c and p not in {o.pid for o in self.others} and
                re.search(r"dlink|fakemm|whactive", c) and "whsession" not in c]

    def driver(self, secs="300", sessions="turns"):
        code = ("import sys; from pathlib import Path; sys.path.insert(0, %r); import whsession as w\n"
                "w.preflight = lambda *a, **k: [(True, 'stand-in')]\nw.HERE = Path(%r)\n"
                "w.SESSIONS = dict((k, ([], %s)) for k in w.SESSIONS)\n"
                "sys.argv = ['whsession.py', 'run', %r, '--sessions', %r]\nsys.exit(w.main())" % (
                    str(HERE), str(self.tmp), secs, str(self.tmp / "ev"), sessions))
        return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True)

    def up(self):
        end = time.monotonic() + 20
        while time.monotonic() < end and len(self.left()) < 3:
            time.sleep(0.2)
        self.assertGreaterEqual(len(self.left()), 3)
        time.sleep(1.5)

    def check_clean(self, out):
        self.assertEqual(self.left(), [], out)
        self.assertTrue(all(map(alive, self.others)), "it ended a process that is not its own")
        self.assertIn("left running of ours: nothing", out)
        self.assertEqual(len(list((self.tmp / "ev").glob("*/RESULT.txt"))), 1)

    def test_ctrl_c_and_term_end_only_its_own(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(sig=sig):
                shutil.rmtree(str(self.tmp / "ev"), True)
                self.root(300)
                p = self.driver()
                self.up()
                p.send_signal(sig)
                out = p.communicate(timeout=60)[0]
                self.assertEqual(p.returncode, 130, out)
                self.check_clean(out)

    def test_a_hang_ends_at_its_time(self):
        self.root(300)
        p = self.driver(secs="4")
        out = p.communicate(timeout=90)[0]
        self.assertEqual(p.returncode, 4, out)
        self.assertIn("timed out", out)
        self.check_clean(out)

    def test_a_session_with_no_evidence_is_not_a_pass(self):
        self.root(2)
        p = self.driver(sessions="turns,skier,waiter")
        out = p.communicate(timeout=120)[0]
        self.assertEqual(p.returncode, 2, out)
        self.assertEqual(len(re.findall(r"^\S+ NOT SEEN  both consoles started", out, re.M)), 3, out)
        self.assertFalse(re.search(r"^\S+ PASS ", out, re.M), out)
        self.check_clean(out)

    def test_what_a_killed_run_left_is_ended_by_clean(self):
        self.root(300)
        p = self.driver()
        self.up()
        p.kill()
        p.communicate()
        d = next((self.tmp / "ev").iterdir())
        r = subprocess.run([sys.executable, str(HERE / "whsession.py"), "clean", str(d)], stdout=subprocess.PIPE,
                           universal_newlines=True)
        left = self.left()
        subprocess.run(["pkill", "-f", str(self.mm)])       # its matchmaker names no folder of the run's
        self.assertEqual((r.returncode, [c for c in left if "fakemm" not in c]), (0, []))
        self.assertTrue(all(map(alive, self.others)))


class Preflight(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def refused(self, table=None, **k):
        return [w for ok, w in ws.preflight(k.pop("online", self.tmp), self.tmp, table=table or {}, **k) if not ok]

    def test_no_disc_and_a_wrong_one(self):
        self.assertTrue(any("is missing" in w for w in self.refused()))
        d = self.tmp / ws.CARD_DIR / "Winter Heat (Aether)"
        d.mkdir(parents=True)
        (d / "x.bin").write_bytes(b"\0" * 2352 * 20)
        (d / "Winter Heat (Aether).cue").write_text('FILE "x.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
        got = self.refused()
        self.assertTrue(any("match id is none (want %s)" % ws.pinned_id("SBWH4") in w for w in got) and
                        any("Track 01 md5" in w for w in got), got)

    def test_a_bench_in_use(self):
        py = "/Library/Python.app/Contents/MacOS/Python "
        for c in (py + "/x/emu/dlink.py a.m3u", py + "/Users/x/helper/sbhelper.py --room -1", "/x/beetle-modem/w a.cue",
                  py + "sbhelper-main.py", "/Applications/RetroArch.app/Contents/MacOS/RetroArch", py + "rig/twocon.py"):
            with self.subTest(c=c):
                got = [w for w in self.refused({77: (1, "t", c)}) if "in use, left alone" in w]
                self.assertEqual(len(got), 1)
                self.assertFalse([w for w in self.refused({77: (1, "t", c)}, allowed=[77]) if "in use, left" in w])
        for c in ("less /x/emu/dlink.py", "/bin/zsh -c python rig/twocon.py", "git diff sbhelper.py", py + "-m unittest"):
            with self.subTest(c=c):
                self.assertFalse([w for w in self.refused({77: (1, "t", c)}) if "in use, left" in w])

    def test_a_port_in_use(self):
        for kind, name in ((socket.SOCK_STREAM, "18991/TCP"), (socket.SOCK_DGRAM, "22191/UDP")):
            with socket.socket(socket.AF_INET, kind) as s:
                s.bind(("127.0.0.1", int(name.split("/")[0])))
                if kind == socket.SOCK_STREAM:
                    s.listen(1)
                self.assertTrue([w for w in self.refused() if w == "ports in use: " + name])

    def test_disk_tree_hook_and_age(self):
        with mock.patch.object(ws.shutil, "disk_usage", return_value=mock.Mock(free=1e9)):
            self.assertTrue([w for w in self.refused() if "1 GB free" in w])
        with mock.patch.object(ws, "git", side_effect=lambda *a: (1, "M online/helper/sbhelper.py")):
            got = self.refused()
            self.assertTrue([w for w in got if "or later" in w] and [w for w in got if "as committed: M" in w], got)
        with mock.patch.object(ws, "HOOK", "0"):
            self.assertTrue([w for w in self.refused() if "build.sh" in w])

    def test_a_refusal_starts_nothing(self):
        with mock.patch.object(ws, "play", side_effect=AssertionError), mock.patch.object(ws, "say"):
            a = mock.Mock(evidence=str(self.tmp / "e"), online=str(self.tmp), allow_pid=(), sessions=["turns"])
            self.assertEqual(ws.run(a), 3)
        self.assertEqual(list((self.tmp / "e").iterdir()), [])


@unittest.skipUnless((HERE.parent / "patches/winter-heat/build/hook.sym").exists(), "needs build/ (build.sh)")
class EventsStop(unittest.TestCase):
    def test_it_ends_when_the_games_second_event_is_left(self):
        import whactive as wa
        turn = {"0": "00000000", "1": "01000000", "2": "00010000", "h": "01010000"}
        game = [("0000", "0000", "0"), ("0001", "0002", "0"), ("0001", "000a", "h"), ("0001", "000e", "h"),
                ("0001", "0006", "h"), ("0001", "000a", "1"), None, ("0001", "000a", "2"), ("0001", "000a", "1"),
                ("0001", "000c", "1")]
        rig = dict(shots=[], players=[mock.Mock(ctl=k, own=5) for k in (1, 2)])
        rig["players"][0].turn = lambda: [k for k in range(4) if now and turn[now[2]][2 * k:2 * k + 2] == "01"]
        got = []
        with mock.patch.object(wa, "peek", lambda c, addr, n: now and {wa.STATE: now[0], wa.STEP: now[1]}[addr]), \
                mock.patch.object(wa.padserver, "ctl", lambda c, w, timeout: w[1]):
            for now in game:
                got.append(wa.events_over(rig, 2))
        self.assertEqual(got, [False] * 9 + [True])
        self.assertEqual(rig["shots"], ["turn1_c1", "turn1_c2", "turn2_c1", "turn2_c2"])


@unittest.skipUnless(REAL, "WH_EVIDENCE not set")
class Verdict(unittest.TestCase):
    """A real session passes; the same one with one thing broken does not."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.text = {(i, n): wv.find(Path(REAL), i, n).read_text(errors="replace")
                     for i in (1, 2) for n in ("sbhelper.log", "watch.log")}
        self.sub(1, r"^.*seat \d \(\w+\) (plays|played) its own pad .*(frame|frames) \d{1,3}[-:, ].*\n", "")     # its menus'

    NOT_WATCHED = ("seat 1's menu presses each read once", "seat 2's menu presses each read once")  # by that session

    def judge(self, kind="turns", **k):
        for (i, n), t in self.text.items():
            (self.tmp / ("c%d" % i)).mkdir(exist_ok=True)
            (self.tmp / ("c%d" % i) / n).write_text(t)
        return {name: (st, why) for st, name, why in wv.verdict(self.tmp, kind, **k)}

    def sub(self, i, pat, new, name="sbhelper.log", count=0):
        t, n = re.subn(pat, new, self.text[i, name], count, re.M)
        self.assertTrue(n, pat)
        self.text[i, name] = t

    def not_ok(self, got, name, want):
        self.assertEqual(got[name][0], want, got[name])

    def test_the_real_one_passes(self):
        got = self.judge()
        self.assertEqual({k for k, v in got.items() if v[0] != wv.PASS} - set(self.NOT_WATCHED), set())
        self.not_ok(self.judge(game="12345678"), "the test disc on both", wv.FAIL)

    def test_a_grant_in_a_menu(self):
        self.text[1, "sbhelper.log"] += ("2026-12-22 05:00:00,000 sbhelper INFO lockstep 1: seat 2 (WHA2) plays its own pad "
                                         "at once from frame 400: the one player competing\n")
        self.not_ok(self.judge(), "no grant in a menu", wv.FAIL)

    def test_a_desync(self):
        self.sub(1, r"; desyncs 0", "; desyncs 3 (first at frame 5000: {0: 1, 1: 2})")
        self.not_ok(self.judge(), "no desync", wv.FAIL)

    def test_a_differing_digest(self):
        t = self.text[2, "sbhelper.log"]
        at = t.index(" digest ", t.index("bundles 0-5399")) + 8
        self.text[2, "sbhelper.log"] = t[:at] + ("0" if t[at] != "0" else "1") + t[at + 1:]
        self.not_ok(self.judge(), "bundle digests equal", wv.FAIL)

    def test_digests_that_stop_early(self):
        self.sub(2, r"^.*bundles 0-\d{4,} digest.*\n", "")
        self.not_ok(self.judge(), "bundle digests equal", wv.UNSEEN)

    def spans(self):
        return [x for x in wv.Session(Path(REAL)).spans if x[2] - x[1] > 300 and x[1] > 3000]

    def test_a_turn_with_no_grant(self):
        a, b = self.spans()[1][1:3]
        self.sub(1, r"^.*(from frame %d:|for frames %d-%d ).*\n" % (a, a, b), "")
        got = self.judge()
        self.not_ok(got, "every turn granted and closed", wv.FAIL)

    def test_a_grant_never_closed(self):
        for x in self.spans()[:3]:
            self.sub(1, r"^.*for frames %d-%d .*\n" % x[1:3], "")
        got = self.judge()
        self.not_ok(got, "every turn granted and closed", wv.FAIL)
        self.not_ok(got, "each grant closes", wv.FAIL)

    def test_a_grant_ended_by_a_start(self):
        a, b = self.spans()[0][1:3]
        self.sub(1, r"(for frames %d-%d )\(.*\)" % (a, b), r"\1(a waiting player's START)")
        self.not_ok(self.judge(), "every turn granted and closed", wv.FAIL)

    def test_a_grant_refused_in_the_event(self):
        a = self.spans()[1][1]
        line = "2026-12-22 05:00:00,000 sbhelper INFO lockstep 1: seat 2 (WHA2) "
        self.text[1, "sbhelper.log"] += (line + "plays its own pad at once from frame %d: the one player competing\n" % a +
                                         line + "played its own pad for frames %d-%d (its game ended the turn)\n" % (a, a - 1))
        self.not_ok(self.judge(), "no grant refused in an event", wv.FAIL)

    def test_a_grant_in_a_heat(self):
        line = "2026-12-22 05:00:00,000 sbhelper INFO lockstep 1: seat 2 (WHA2) "
        self.text[1, "sbhelper.log"] += (line + "plays its own pad at once from frame 2500: the one player competing\n" +
                                         line + "played its own pad for frames 2500-2600 (its game ended the turn)\n")
        self.not_ok(self.judge(), "no grant outside a turn", wv.FAIL)

    def cut(self, i, run, now=""):
        """Console i's watch stops after this run; its helper's log at that time. Returns the time."""
        t = self.text[i, "watch.log"]
        at = t.index(" run=%08x" % run)
        at = t.index("\n", at) + 1
        when = float(t[:at].splitlines()[-1].split()[0])
        self.text[i, "watch.log"] = t[:at]
        self.log_cut(i, when, now)
        return when

    def log_cut(self, i, when, now):
        out = []
        for line in self.text[i, "sbhelper.log"].splitlines(True):
            s = wv.stamp(line)
            if s is not None and s > when:
                break
            out.append(line)
        self.text[i, "sbhelper.log"] = "".join(out) + now

    def test_a_session_cut_after_one_change(self):
        for i in (1, 2):
            self.cut(i, self.spans()[1][1] + 200)
        got = self.judge()
        self.not_ok(got, "the turn changed both ways", wv.UNSEEN)
        self.not_ok(got, "ski jumping played through", wv.UNSEEN)

    def test_bad_packets_a_traceback_and_a_lost_log(self):
        self.sub(2, r"\d+ bad packets", "2 bad packets")
        self.text[1, "sbhelper.log"] += "Traceback (most recent call last):\n"
        got = self.judge()
        self.not_ok(got, "no bad packets", wv.FAIL)
        self.not_ok(got, "no helper error", wv.FAIL)
        self.text[1, "watch.log"] = self.text[2, "watch.log"] = ""
        got = self.judge()
        for k in ("every turn granted and closed", "skier's press to action", "no grant in a menu",
                  "pause at a change of skier", "the bench kept full speed", "no grant outside a turn"):
            self.not_ok(got, k, wv.UNSEEN)

    def leave(self, seat, still):
        """The real session made into one where seat 2 stops in a turn of `seat`'s and seat 1 stands still for `still` s
        (the lines are the ones an earlier three-seat leave logged)."""
        turn = next(x for x in self.spans() if x[0] == seat)
        run = turn[1] + 150
        when = self.cut(2, run)
        said = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(when)) + ",%03d sbhelper INFO lockstep" % (when % 1 * 1000)
        self.text[2, "sbhelper.log"] += (said + ": our player pressed A+B+C+Start at run %d: leaving the game\n" % run + said +
                                         " 1: our player leaves; the others play on with an idle pad in our port\n")
        t = self.text[1, "watch.log"].splitlines(True)
        k = next(i for i, x in enumerate(t) if " run=%08x" % (run + 1) in x)
        self.text[1, "watch.log"] = "".join(t[:k] + [
            "%.4f %s" % (float(x.split(" ", 1)[0]) + still, x.split(" ", 1)[1]) for x in t[k:]])
        host = []
        for x in self.text[1, "sbhelper.log"].splitlines(True):
            m = re.search(r"seat 2 \(\w+\) (?:plays|played) .*?(?:frame|frames) (\d+)", x)
            if not m or int(m.group(1)) <= run:
                if seat == 2 and "for frames %d-%d " % turn[1:3] in x:
                    x = re.sub(r"-\d+ \(.*\)", "-%d (its console is gone)" % (run - 1), x)
                host.append(x)
        self.text[1, "sbhelper.log"] = "".join(host) + (
            "x lockstep 1: seat 2 (WHA2): left (WHA2#1(0 127.0.0.1:1)) at frame %d; it plays on as an idle pad\n" % run)

    def test_the_skier_leaves(self):
        self.leave(2, 8.0)
        self.assertEqual({k for k, v in self.judge("skier").items() if v[0] != wv.PASS} - set(self.NOT_WATCHED), set())
        self.not_ok(self.judge("waiter"), "it left in the middle of seat 1's turn", wv.UNSEEN)

    def test_the_waiting_player_leaves(self):
        self.leave(1, 1.0)
        self.assertEqual({k for k, v in self.judge("waiter").items() if v[0] != wv.PASS} - set(self.NOT_WATCHED), set())

    def test_presses_on_a_console_that_has_left_are_not_the_sessions(self):
        self.leave(2, 8.0)
        t = float(self.text[2, "watch.log"].splitlines()[-1].split()[0])
        junk = ["%.4f 9 0 run=00000000 st=0000 step=0000 turn=00000000 p1=0000 p2=0000 stalls=0000" % (t + 1)]
        junk += ["%.4f 9 %d run=%08x" % (t + 2 + k * 0.5, k % 2 * 256, k) for k in range(100)]
        self.text[2, "watch.log"] += "\n".join(junk) + "\n"
        name = "seat 2's menu presses each read once"
        words = [" p1=ffff p2=ffff", " p1=ffff p2=ffff"]
        for i in (1, 2):                                                # (that evidence watched no pad words)
            self.text[i, "watch.log"] = self.text[i, "watch.log"].replace(" run=", words[i - 1] + " run=", 1)
        self.assertNotEqual(self.judge("skier").get(name, (wv.PASS,))[0], wv.FAIL)
        self.assertEqual({k for k, x in self.judge("skier").items() if x[0] != wv.PASS} - set(self.NOT_WATCHED), set())
        with mock.patch.object(wv, "span", lambda log: (None, None)):   # the mutation: every line is the session's
            self.assertEqual(self.judge("skier")[name][0], wv.FAIL)

    def test_a_slow_mac_is_told_from_a_fault(self):
        for i in (1, 2):                                                # the same session, at 24 runs a second
            t = self.text[i, "watch.log"].splitlines(True)
            t0 = float(t[0].split()[0])
            self.text[i, "watch.log"] = "".join("%.4f %s" % (t0 + (float(x.split(" ", 1)[0]) - t0) * 1.25, x.split(" ", 1)[1])
                                                for x in t)
            self.text[i, "sbhelper.log"] = re.sub(r"(?m)^(\S+ \S+?),(\d+)(.*our Saturn said GO)", self.text_go(t0), self.text[
                i, "sbhelper.log"])
        got = self.judge()
        self.assertEqual({k for k, x in got.items() if x[0] == wv.SLOW},
                         {"the bench kept full speed", "pause at a change of skier", "skier's press to action"})
        self.assertNotIn(wv.FAIL, {x[0] for x in got.values()})
        self.assertEqual(wv.show([(x[0], k, x[1]) for k, x in got.items()]), 5)
        self.sub(1, r"; desyncs 0", "; desyncs 1")
        self.assertEqual(wv.show([(x[0], k, x[1]) for k, x in self.judge().items()]), 1)

    @staticmethod
    def text_go(t0):
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0)) + r",000\3"

    def test_seat_1_does_not_carry_on(self):
        self.leave(2, 30.0)
        self.not_ok(self.judge("skier"), "seat 1 carried on", wv.FAIL)

    def test_seat_1_stops_soon_after(self):
        run = next(x for x in self.spans() if x[0] == 2)[1] + 150
        self.leave(2, 8.0)
        left = self.text[1, "sbhelper.log"].splitlines(True)[-1]
        self.cut(1, run + 100, left)
        self.not_ok(self.judge("skier"), "seat 1 carried on", wv.FAIL)

    def test_nobody_left(self):
        got = self.judge("skier")
        for k in ("seat 2 left the game", "it left in the middle of seat 2's turn", "seat 1 carried on",
                  "seat 1's presses still reach its game"):
            self.not_ok(got, k, wv.UNSEEN)


class LoadLines(unittest.TestCase):
    def test_a_session_says_what_else_used_the_mac_and_never_itself(self):
        busy = subprocess.Popen([sys.executable, "-c", "while 1: pass"])
        mine = ws.Mine("/nowhere/run")
        try:
            load = ws.Load(mine, 1.0, 0.5)
            time.sleep(4)
            lines = load.stop()
            self.assertEqual([re.search(r"as it (\w+)", x).group(1) for x in lines], ["began", "ended"])
            self.assertIn("(%d)" % busy.pid, lines[1])
            mine.add(busy.pid)
            self.assertNotIn("(%d)" % busy.pid, ws.others(mine, 99))
            self.assertIn("not looked at", ws.Load(mine).stop()[0])
        finally:
            mine.stop.set()
            busy.kill()
            busy.wait()


class Watched(unittest.TestCase):
    """The menus' presses and the census, on watch logs made here."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def write(self, i, rows):
        """rows: run -> {word: value}, `b` the held button; the menus until run 1000, 60 a second."""
        d = self.tmp / ("c%d" % i)
        d.mkdir(exist_ok=True)
        out, held = ["0.0 0 0 run=00000001 st=0000 step=0000 scr=0012 turn=00000000 p1=ffff p2=ffff fpf=01"], "0"
        for run in range(2, 1100):
            kv = dict(rows.get(run, {}))
            held = kv.pop("b", held)
            if run == 1000:
                kv.update(st="0001")
            out.append("%.4f %d %s run=%08x%s" % (run / 60.0, run, held, run, "".join(" %s=%s" % x for x in kv.items())))
        (d / "watch.log").write_text("\n".join(out) + "\n")
        (d / "sbhelper.log").write_text("")

    def menu(self, made, read):
        """Presses each console made and those seat 1's game read, by run; 4 runs each."""
        rows = [{}, {}]
        for i in (0, 1):
            for r in made[i]:
                rows[i].setdefault(r, {})["b"], rows[i].setdefault(r + 4, {})["b"] = "10", "0"
            for r in read[i]:
                rows[0].setdefault(r, {})["p%d" % (i + 1)] = "dfff"
                rows[0].setdefault(r + 4, {})["p%d" % (i + 1)] = "ffff"
        for i in (0, 1):
            self.write(i + 1, rows[i])
        got = {name: (st, why) for st, name, why in wv.verdict(self.tmp, "turns")}
        return [got["seat %d's menu presses each read once" % s] for s in (1, 2)]

    def test_presses_made_and_read_are_counted_for_each_pad(self):
        a, b = list(range(100, 500, 40)), list(range(110, 500, 30))
        late = lambda v, n: [x + n for x in v]                          # noqa: E731
        one, two = self.menu((a + [980], b), (late(a, 10) + [990], late(b, 10)))
        self.assertEqual((one[0], two[0]), (wv.PASS, wv.PASS), (one, two))
        self.assertIn("10 made, 10 read; median 167", one[1])
        one, two = self.menu((a, b), (late(a, 10)[1:], late(b, 10) + [495]))      # one lost, one doubled
        self.assertEqual((one[0], two[0]), (wv.FAIL, wv.FAIL), (one, two))
        one, two = self.menu((a[:3], b), (late(a, 10)[:3], []))
        self.assertEqual((one[0], two[0]), (wv.UNSEEN, wv.FAIL), (one, two))

    def test_the_census_counts_each_events_fields_and_runs(self):
        out, t = ["0.0 0 0 run=00000001 st=0001 step=0002 fpf=01"], 0.0
        for n, (fps, fpf) in enumerate(((30, "02"), (20, "03"))):
            for k in range(200):
                t += 1.0 / fps
                out.append("%.4f 1 0 run=%08x step=000a fpf=%s" % (t, 1000 * (n + 1) + k, fpf))
            out.append("%.4f 1 0 step=000e fpf=01" % t)
        (self.tmp / "c1").mkdir()
        (self.tmp / "c1/watch.log").write_text("\n".join(out) + "\n")
        got = wv.census(self.tmp / "c1/watch.log")
        self.assertEqual([(e[0], e[1], e[2]) for e in got], [("speed skiing", (1000, 1199), {"02": 200}),
                                                             ("ski jumping", (2000, 2199), {"03": 200})])
        self.assertAlmostEqual(got[0][3][0], 30, delta=0.5)
        self.assertAlmostEqual(got[1][3][0], 20, delta=0.5)
        self.assertEqual(wv.census_text(self.tmp)[-1], "2 of 11 events reached")


if __name__ == "__main__":
    unittest.main()
