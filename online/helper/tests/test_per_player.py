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


if __name__ == "__main__":
    unittest.main()
