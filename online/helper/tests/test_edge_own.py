#!/usr/bin/env python3
"""Per player: a seat's own helper sees to its delay at once: at a faster screen, a start, after a lowering that brought
waits.  /usr/bin/python3 -m unittest -v test_edge_own"""

import unittest

import per_player_sim as pp

sb = pp.sb
F = sb.EDGE_FIELD_S
PATH = 0.19                 # 12 runs at 60 a second, 7 at 30


class Own(unittest.TestCase):
    def setUp(self):
        self.o, self.t = sb.EdgeOwn(), 100.0

    def play(self, runs, fps, bunch=1, waits=0.0, path=PATH, known=True, rate=None, cap=None, sched=2):
        """Runs at fps, read `bunch` at a time, each after a wait of `waits` s. The delays asked."""
        got = []
        for r in range(runs):
            self.t += 1.0 / fps
            if (r + 1) % bunch == 0:
                for _ in range(bunch):
                    self.o.ran(self.t)
                if waits:
                    self.o.waited(self.t, waits)
                got.append(self.o.delay(self.t, path, known, rate or fps, cap, sched))
        return got

    def ask(self, **kw):
        return self.o.delay(self.t, *[kw.get(k, d) for k, d in (("path", PATH), ("known", True), ("rate", 60.0),
                                                                ("cap", None), ("sched", 2))])

    def test_a_faster_screen_is_seen_in_its_first_runs(self):
        self.assertEqual(self.play(60, 30.0)[-1], 7)
        got = self.play(20, 60.0, rate=30.0)
        self.assertEqual(got[-1], 12)
        self.assertLessEqual(got.index(12), sb.EDGE_FAST_RUNS)

    def test_a_line_that_bunches_the_runs_is_no_faster_screen(self):
        self.play(40, 30.0)
        for bunch in (3, 5):
            self.assertEqual(set(self.play(120, 30.0, bunch=bunch)), {7})

    def test_a_speed_between_two_screens_does_not_flip_it(self):
        self.play(100, 38.0)
        got = []
        for k in range(30):                                             # 12 runs at 58 a second, 12 at 38, ...
            got += self.play(12, 58.0, rate=38.0) + self.play(12, 38.0)
        self.assertLessEqual(sum(a != b for a, b in zip(got, got[1:])), 1)

    def test_after_a_pause_it_does_for_any_screen_until_that_one_is_known(self):
        self.play(60, 30.0)
        self.t += 0.5
        self.assertEqual(self.ask(rate=30.0), 12)
        got = self.play(30, 30.0)
        self.assertEqual((got[0], got[-1]), (12, 7))
        self.t += 0.5
        self.assertEqual(self.ask(rate=30.0, cap=30.0), 7)              # its game says how fast it is

    def test_a_start_takes_a_modems_path_or_its_last_ones_until_the_line_is_known(self):
        self.o.ran(self.t)
        self.assertEqual(self.ask(path=None, known=False), 13)          # with a budget's margin, as the others have it
        self.assertEqual(self.ask(path=0.05, known=False), 13)
        self.assertEqual(self.ask(path=0.25, known=False), 16)
        self.assertEqual(self.ask(path=0.05), 4)
        self.o = sb.EdgeOwn(0.10)
        self.o.ran(self.t)
        self.assertEqual(self.ask(path=None, known=False), 7)

    def lowered(self, waits, n=3):
        """The schedule's 12 becomes 11 on a path of 10; then n waits."""
        self.play(200, 60.0, path=0.155, sched=12)
        self.assertLess(self.ask(path=0.155, sched=11), 11)
        self.play(n, 60.0, waits=waits, path=0.155, sched=11)
        return self.ask(path=0.155, sched=11)

    def test_a_lowering_that_brings_waits_is_taken_back_and_each_time_for_longer(self):
        self.assertLess(self.lowered(0.004, 2), 12)
        held = []
        for _ in range(3):
            self.assertEqual(self.lowered(0.004), 12)
            t = self.t
            while self.ask(path=0.155, sched=11) == 12 and self.t - t < 1000:
                self.play(60, 60.0, path=0.155, sched=11)
            held.append(self.t - t)
        self.assertTrue(110 < held[0] < 125 and 230 < held[1] < 250 and 470 < held[2] < 490, held)

    def test_waits_that_cost_pictures_ask_for_a_little_more_and_not_for_ever(self):
        self.play(200, 60.0)
        self.assertEqual(self.play(5, 60.0, waits=0.030)[-1], 14)
        self.assertEqual(max(self.play(400, 60.0, waits=0.030)), 12 + sb.EDGE_MORE)
        self.assertEqual(self.play(60 * 60 * 6, 60.0, bunch=6)[-1], 12)

    def test_a_faster_clocks_short_waits_ask_for_nothing(self):
        self.play(200, 60.0)
        self.assertEqual(set(self.play(2000, 60.0, waits=0.003)), {12})
        for _ in range(20):                                             # 0.2 % fast: a picture every 8 s
            self.play(1, 60.0, waits=0.016)
            self.assertEqual(set(self.play(480, 60.0)), {12})

    def test_a_wait_for_anothers_load_or_after_our_own_is_no_line(self):
        self.play(200, 60.0)
        self.assertEqual(set(self.play(10, 60.0, waits=0.4)), {12})
        self.t += 1.0
        self.assertEqual(set(self.play(60, 60.0, waits=0.1)), {12})

    def test_another_screen_forgets_what_the_last_one_asked_for(self):
        self.play(200, 30.0)
        self.assertGreater(self.play(3, 30.0, waits=0.060)[-1], 7)
        self.assertEqual(self.play(20, 60.0, rate=30.0)[-1], 12)


class Pads(unittest.TestCase):
    """What the seat's pads do then, against another helper that knows nothing of it."""

    def play(self, pads, floors, runs=400, width=2, start=6):
        """floors: run -> the floor from there on. (what the other plays, the frames it had in hand after each run)"""
        us, far = sb.EdgeSession(1, 2, start, width=width), sb.EdgeSession(0, 2, start, host=True, width=width)
        rows, ahead = [], []
        for r in range(runs):
            up, us.floor = floors.get(r, us.floor) > us.floor, floors.get(r, us.floor)
            if up:
                us._decide()
            us.own(r, pads(r))
            far.own(r, 0)
            for a, b in ((us, far), (far, us)):
                d = a.send(r / 60.0)
                if d is not None:
                    b.receive(d, r / 60.0)
            rows += [row[1] for _, row in far.release()]
            ahead.append(far.have[1] - r)
        return rows, ahead, us

    def test_a_raise_is_in_play_at_the_next_frame(self):
        num = lambda r: r + 1       # noqa: E731    every run's pad another one
        rows, ahead, us = self.play(num, {100: 12})
        self.assertEqual((ahead[99], ahead[100]), (6, 12))
        self.assertEqual(rows[:105], [max(0, f - 6 + 1) for f in range(105)])
        self.assertEqual(rows[-50:], [f - 12 + 1 for f in range(len(rows) - 50, len(rows))])
        self.assertEqual(rows, sorted(rows))                                    # each in its turn, none lost
        self.assertEqual(sorted(set(rows)), list(range(max(rows) + 1)))

    def test_and_down_again_without_losing_a_press(self):
        A = pp.A
        for name, pads in (("taps", lambda r: A if r % 9 < 2 else 0), ("a masher", lambda r: A if r % 3 < 2 else 0)):
            rows, ahead, us = self.play(pads, {100: 12, 200: 0})
            ups = lambda x: sum(1 for a, b in zip([0] + x, x) if b & A and not a & A)   # noqa: E731
            self.assertEqual(ups(rows), ups([pads(r) for r in range(len(rows) - 6)]), name)
            self.assertEqual(ahead[-1], 6)

    def test_a_games_own_protocol_loses_no_slot(self):
        slot = lambda r: r + 1 if r < 300 else 0        # noqa: E731
        rows, ahead, us = self.play(slot, {50: 12, 100: 0}, width=sb.LS_TRANSPORT)
        self.assertEqual([x for a, x in zip([0] + rows, rows) if x and x != a], list(range(1, 301)))


class Games(unittest.TestCase):
    """Whole games, two modem lines."""
    TITLE = [("run", 300, 30.0), ("load", 1.8), ("run", 900, 60.0)]

    def play(self, shape, off=(), **kw):
        s = pp.Sim(shape=shape, **kw)
        for i in off:
            s.ls[i].per_player.own = None
        s.play(limit=60)
        self.assertTrue(s.same()[1])
        return s

    def waited(self, s, run, secs=4.0):
        """The most a console waited in the secs from its run on, the wait for the others' load not counted."""
        return max(sum(x for t, x, _ in c.waits if c.stepped[run] <= t < c.stepped[run] + secs and x < 0.2) for c in s.cons)

    def test_start_on_the_title_goes_from_30_to_60_without_a_burst(self):
        for kw in (dict(), dict(n=4), dict(loss=0.02)):
            now, was = self.play(self.TITLE, **kw), self.play(self.TITLE, off=range(kw.get("n", 2)), **kw)
            self.assertLess(self.waited(now, 301), 0.12, kw)
            self.assertGreater(self.waited(was, 301), 0.25, kw)

    def test_the_frames_for_it_go_out_while_the_screen_loads(self):
        got = []

        def hook(s, t):
            if s.cons[1].load_until - 0.3 < t < s.cons[1].load_until:
                got.append(s.ls[1].edge.decided - s.cons[1].run)
        self.play(self.TITLE, hook=hook)
        self.assertGreaterEqual(min(got), 11)

    def test_with_no_pause_between_it_is_covered_in_half_a_second(self):
        s = self.play([("run", 300, 30.0), ("run", 900, 60.0)])
        up = s.cons[0].stepped[300]
        self.assertEqual([x for c in s.cons for x in c.waits if x[0] > up + 1.0], [])
        self.assertLess(self.waited(s, 300), 0.2)

    def test_a_game_that_starts_at_60(self):
        now, was = self.play([("run", 600, 60.0)]), self.play([("run", 600, 60.0)], off=(0, 1))
        self.assertLess(self.waited(now, 20), 0.1)
        self.assertGreater(self.waited(was, 20), 0.2)

    def test_a_short_line_comes_down_once_it_is_known(self):
        s = self.play([("run", 900, 60.0)], line=lambda t, x: 0.004)
        self.assertEqual([ls.edge.floor < 8 for ls in s.ls], [True, True])
        self.assertLess(s.ls[0].edge.decided - s.cons[0].run, 9)

    def test_the_log_says_which_waits_may_cost_a_picture(self):
        s = self.play(self.TITLE, off=(0, 1))
        for ls, c in zip(s.ls, s.cons):
            n = sum(x >= sb.EDGE_PICTURE_S for _, x, _ in c.waits)
            self.assertGreater(n, 3)
            self.assertLess(n, len(c.waits))
            got = int(ls.session_log.summary().split("waits of 12 ms or more ")[1].split(" ")[0])
            self.assertTrue(n / 2 <= got <= (n + len(c.waits)) / 2, (got, n, len(c.waits)))     # as the line brings them

    def test_a_budget_is_the_path_and_one_field_more(self):
        """At 60 runs a second one run more; at 30 half a run, so one more or none."""
        s = self.play([("run", 1500, 60.0)])
        e = s.ls[0].edge
        for ls in s.ls:
            path = ls.per_player.path_delay.budget(s.t, None, F)
            self.assertAlmostEqual(ls.edge.budget, path + F, delta=0.004)
            self.assertAlmostEqual(ls.L.edge_own[1], path + F, delta=0.004)
            own = sb.EdgeDelay.fields(path, F) + 1
            self.assertLessEqual(abs(max(ls.edge.floor, e.last_delay(ls.edge.seat)) - own), 1)
            self.assertGreaterEqual(ls.edge.floor, own - ls.per_player.own.more - 1)
        at30 = [sb.EdgeDelay.fields(p / 1000.0 + F, 1 / 30.0) - sb.EdgeDelay.fields(p / 1000.0, 1 / 30.0)
                for p in range(100, 300)]
        self.assertEqual(set(at30), {0, 1})
        self.assertTrue(90 < sum(at30) < 110)

    def test_beside_an_older_helper(self):
        for off in ((0,), (1,)):
            self.play(self.TITLE, off=off, loss=0.02)

    def test_its_line_is_remembered_for_the_next_game(self):
        s = self.play([("run", 900, 60.0)], line=lambda t, x: 0.004)
        t, b = s.ls[1].L.edge_own
        self.assertLess(b, 0.10)
        self.assertGreater(t, s.t - 2.5)


if __name__ == "__main__":
    unittest.main()
