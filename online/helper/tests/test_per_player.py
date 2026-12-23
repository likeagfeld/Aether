#!/usr/bin/env python3
"""Per player's delay is a time: a load does not raise it, and a change of the game's speed keeps it.
/usr/bin/python3 -m unittest -v test_per_player"""

import unittest

import per_player_sim as pp

sb = pp.sb
F = sb.EDGE_FIELD_S


class Budget(unittest.TestCase):
    """What a seat asks for with few samples in its window (a load, the start)."""

    def delay(self, n, rtt, t0=0.0, e=None):
        e = e or sb.EdgeDelay(reads=2, width=2, window=20.0)
        for i in range(n):
            e.lead(t0 + i * 0.03, rtt)
        return e

    def test_the_real_logs_numbers(self):
        """2026-12-23, Winter Heat: a path of 175 ms read as 389 ms (delay 12) and 1049 ms (11) after loads."""
        e = self.delay(600, 0.170)
        path = e.budget(18.0, 12, F)
        self.assertAlmostEqual(path, 0.175, delta=0.003)
        self.delay(60, 0.170, 60.0, e)
        for d, run_s in ((12, 1 / 29.5), (11, 0.1), (14, 1 / 29.7)):
            self.assertAlmostEqual(e.budget(62.0, d, run_s), path, delta=0.003)

    def test_before_a_full_window_the_first_delay_is_a_time_fixed_at_the_rate_then(self):
        e = self.delay(60, 0.050)
        first = e.budget(2.0, 12, F)
        self.assertAlmostEqual(first, 11.5 * F, delta=0.002)
        for d, run_s in ((12, 0.1), (6, 1 / 30.0), (20, 1 / 30.0)):
            self.assertEqual(e.budget(2.0, d, run_s), first)

    def test_before_a_full_window_it_asks_no_less_than_it_did(self):
        e = self.delay(40, 0.300)
        b = e.budget(2.0, 6, F)
        self.assertGreater(b, 0.300)
        self.delay(60, 0.100, 40.0, e)
        self.assertEqual(e.budget(42.0, 19, F), b)

    def test_a_line_gone_bad_raises_a_thin_window(self):
        e = self.delay(600, 0.100)
        good = e.budget(18.0, 7, F)
        self.delay(40, 0.260, 60.0, e)
        self.assertGreater(e.budget(62.0, 7, F), good + 0.150)

    def test_the_next_full_window_replaces_a_bad_one(self):
        e = self.delay(600, 0.300)
        bad = e.budget(18.0, 19, F)
        self.delay(60, 0.100, 60.0, e)
        self.assertEqual(e.budget(62.0, 19, F), bad)            # thin: as the last full one
        self.delay(200, 0.100, 62.0, e)
        good = e.budget(68.5, 19, F)
        self.assertLess(good, 0.110)
        self.delay(60, 0.090, 120.0, e)
        self.assertEqual(e.budget(122.0, 19, F), good)


class Rate(unittest.TestCase):
    def test_paths_are_counted_at_the_step_rate_never_at_a_loads_slow_second(self):
        s = pp.Sim(shape=[("run", 900, 60.0), ("load", 4.7), ("run", 600, 30.0)])
        seats, seen = s.ls[0].edge_seats, []
        real = seats.evaluate
        seats.evaluate = lambda now, run, b, d, run_s=None, loading=False: (
            seen.append(round(run_s, 5)), real(now, run, b, d, run_s, loading))[1]
        s.play()
        self.assertEqual(set(seen), {round(F, 5), round(1 / 30.0, 5)})


class Convert(unittest.TestCase):
    """A change of the game's step rate keeps each seat's delay as the time it was."""

    def seats(self, delays, b=0.175):
        e = sb.EdgeSeats(len(delays), 0.0, v2=sb.EDGE_V2)
        self.assertEqual(e.evaluate(0.1, 0, [b] * len(delays), delays, F), [])
        return e

    def test_to_a_slower_screen_and_back(self):
        e = self.seats([12, 14])
        self.assertEqual(e.evaluate(0.2, 0, [0.175] * 2, [12, 14], 1 / 30.0), [(0, 6), (1, 7)])
        self.assertEqual(e.evaluate(0.3, 0, [0.175] * 2, [6, 7], 1 / 30.0), [])
        self.assertEqual(e.evaluate(0.4, 0, [0.175] * 2, [6, 7], F), [(0, 11), (1, 11)])    # no more than its path asks

    def test_an_odd_delay_there_and_back_does_not_creep(self):
        e, d = self.seats([13], 0.3), 13
        for k in range(20):
            for run_s in (1 / 30.0, F):
                got = e.evaluate(0.2 + k * 0.01, 0, [0.3], [d], run_s)
                d = got[0][1] if got else d
            self.assertEqual(d, 13)

    def test_a_seat_whose_path_is_unknown_and_one_that_was_dropped(self):
        e = self.seats([12, 12, sb.EDGE_DROP])
        self.assertEqual(e.evaluate(0.2, 0, [None, 0.175, None], [12, 12, sb.EDGE_DROP], 1 / 30.0), [(0, 6), (1, 6)])

    def test_within_the_caps(self):
        e = self.seats([3], 0.020)
        self.assertEqual(e.evaluate(0.2, 0, [0.020], [3], 1 / 15.0), [(0, sb.LS_DELAY_MIN)])
        e = self.seats([20], None)
        e.evaluate(0.2, 0, [None], [20], 1 / 20.0)
        self.assertEqual(e.evaluate(0.3, 0, [None], [20], F), [])       # set at 20 a second: 60 runs, past the cap

    def test_every_console_makes_it_at_one_frame_and_the_time_holds(self):
        for kw in (dict(), dict(n=4), dict(loss=0.02)):
            s = pp.Sim(shape=[("run", 1800, 60.0), ("load", 4.7), ("run", 900, 30.0)], **kw).play()
            self.assertTrue(s.same()[1])
            for ls in s.ls[1:]:
                self.assertEqual(ls.edge.sched, s.ls[0].edge.sched)
            menu, event = [r["mean"] for r in s.table() if r["seat"] == 1]
            self.assertLess(event, menu + 60)
            self.assertLess([r["settle"] for r in s.table() if r["seat"] == 1][1], 6.0)

    def test_a_faster_screen_is_covered_again_within_5_s(self):
        s = pp.Sim(shape=[("run", 900, 30.0), ("run", 1200, 60.0)]).play()
        up = s.cons[0].stepped[900]
        self.assertEqual([w for c in s.cons for w in c.waits if w[0] > up + 5.0 and w[1] > 0.05], [])


class Load(unittest.TestCase):
    def test_a_load_in_pieces_raises_no_delay(self):
        s = pp.Sim(shape=pp.pieces()).play()
        self.assertTrue(s.same()[1])
        t = min(a for _, a, _ in s.loads)
        was = [d for a, d in s.delays if a < t][-1]
        for a, d in s.delays:
            if a >= t:
                self.assertTrue(all(x <= y + 2 for x, y in zip(d, was)), "%s -> %s %.0f s after" % (was, d, a - t))
        self.assertLessEqual(max(d), 10)        # at 30 runs a second: 12-14 before

if __name__ == "__main__":
    unittest.main()
