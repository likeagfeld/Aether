#!/usr/bin/env python3
"""The helper says when its own loop ran late in a game, seldom, and nothing when it did not.
/usr/bin/python3 -m unittest -v test_loop_late"""

import os
import shutil
import tempfile
import time
import types
import unittest

import test_e2e

sb = test_e2e.sb


class Loop(unittest.TestCase):
    def setUp(self):
        self.t, self.lines = 100.0, []
        keep, sb.log.info = sb.log.info, lambda m, *a: self.lines.append(m % a)
        self.addCleanup(setattr, sb.log, "info", keep)
        self.w = sb.LoopWatch(lambda: self.t)

    def turn(self, timeout=0.05, over=0.0, work=0.001, sid=0xAB):
        """One turn: a wait that ends `over` past its timeout, then its work."""
        def select(x):
            self.t += (x or 0.0) + over
            return ["got"]
        self.assertEqual(self.w.wait(select, timeout, sid), ["got"])
        self.t += work

    def test_a_clean_loop_says_nothing(self):
        for _ in range(2000):
            self.turn(over=0.02, work=0.03)
        self.assertEqual(self.lines, [])

    def test_late_waits_and_long_turns_are_one_line_in_10_s_with_the_count_and_the_longest(self):
        t0 = self.t
        while self.t < t0 + 60.0:
            k = int(self.t - t0)
            self.turn(over=0.31 if k % 5 == 0 else 0.0, work=0.12 if k % 7 == 0 else 0.0)
        self.assertTrue(4 <= len(self.lines) <= 6, self.lines)
        self.assertRegex(self.lines[0], r"^lockstep 000000AB: this helper ran late, \d+ time\(s\) in 10 s, at most 310 ms "
                                        r"\(late waits: \d+, long turns: \d+\)$")

    def test_out_of_a_game_nothing_is_counted_and_a_games_last_ones_are_said_at_its_end(self):
        for _ in range(100):
            self.turn(over=0.3, sid=None)
        self.assertEqual(self.lines, [])
        self.turn()
        self.turn(over=0.2)
        self.turn(sid=None)
        self.assertEqual(self.lines, ["this helper ran late, 1 time(s) in 1 s, at most 200 ms (late waits: 1, long turns: 0)"])
        self.turn(sid=None)
        self.assertEqual(len(self.lines), 1)

    def test_a_wait_with_no_end_and_one_that_ends_early_are_not_late(self):
        def early(x):
            self.t += 0.01
            return []
        self.w.wait(early, None, 1)
        self.w.wait(early, 5.0, 1)
        self.t += 0.001
        self.w.wait(early, 0.0, 1)
        self.assertEqual((self.w.n, self.lines), ([0, 0], []))


class InTheServer(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "p.txt"), shelf=sb.GameShelf(folders=[])), "127.0.0.1", 0)
        self.addCleanup(self.srv.saturn.lsock.close)

    def test_the_servers_own_loop_is_watched_in_a_game_only(self):
        ls = types.SimpleNamespace(sid=7, active=True, leaver_may_hold=lambda: False)
        real, slow = self.srv.sel.select, lambda t: (time.sleep(0.09), [])[1]
        for active, links, n in ((True, True, 1), (False, True, 0), (True, False, 0)):
            ls.active, self.srv.loop = active, sb.LoopWatch()
            self.srv.links = types.SimpleNamespace(ls=ls, next_due=lambda: 0.01, tick=lambda: None) if links else None
            self.srv.sel.select = slow
            try:
                self.srv._line_chores = lambda: None
                self.srv.helper.next_due = lambda: 0.01
                self.srv.step(0.01)
            finally:
                self.srv.sel.select, self.srv.links = real, None
            self.assertEqual(self.srv.loop.n[0], n, (active, links))

    def test_it_costs_a_few_microseconds_a_turn(self):
        w, n = sb.LoopWatch(), 20000
        select = lambda t: []           # noqa: E731
        t = time.perf_counter()
        for _ in range(n):
            select(0.05)
        bare = time.perf_counter() - t
        t = time.perf_counter()
        for _ in range(n):
            w.wait(select, 0.05, 1)
        self.assertLess((time.perf_counter() - t - bare) / n, 50e-6)


if __name__ == "__main__":
    unittest.main()
