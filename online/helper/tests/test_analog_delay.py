#!/usr/bin/env python3
"""Per player: a change of a seat's delay stays smooth for a moving stick.  /usr/bin/python3 -m unittest -v test_analog_delay"""

import unittest

import per_player_sim as pp

sb = pp.sb
RALLY, DUKE, BOMBERMAN = 0x77759515, 0x3155C7D5, 0x3C247F6C
A = 0x04000000


def steady(r):
    """A stick that moves one value a run, and a press of one run now and then."""
    return (r & 0xFFFF) | (A if r % 23 == 11 else 0)


def steps(pads):
    """How far the stick moves from each frame to the next."""
    at = [p & 0xFFFF for p in pads]
    return [b - a for a, b in zip(at, at[1:])]


def standstill(pads):
    most = n = 0
    for d in steps(pads):
        n = n + 1 if d == 0 else 0
        most = max(most, n)
    return most


def presses(pads):
    return sum(1 for a, b in zip([0] + pads, pads) if b & A and not a & A)


def pressed(pads):
    """The presses its console sent between the first and the last of these."""
    return sum(r % 23 == 11 for r in range(pads[0] & 0xFFFF, (pads[-1] & 0xFFFF) + 1))


class OneSeat(unittest.TestCase):
    """The host's own seat, its console a run a frame; the pads it decides."""

    def seat(self, delay, pads=steady, stick=True, width=4):
        self.e, self.pads, self.r = sb.EdgeSession(0, 2, delay, host=True, width=width, stick=stick), pads, 0
        self.run_on(100)

    def run_on(self, n):
        first = self.e.decided + 1
        for self.r in range(self.r, self.r + n):
            self.e.own(self.r, self.pads(self.r))
        self.r += 1
        return [self.e.pads[0][f] for f in range(max(first - 1, 0), self.e.decided + 1)]

    def lag(self):
        return self.e.decided - self.e.last_run

    def smooth(self, pads, sent):
        self.assertEqual(standstill(pads), 1)
        self.assertEqual(max(steps(pads)), 2 if sent < 0 else 1)
        self.assertGreaterEqual(min(steps(pads)), 0)
        odd = [i for i, d in enumerate(steps(pads)) if d != 1]
        self.assertGreaterEqual(min(b - a for a, b in zip(odd, odd[1:])), sb.EDGE_EASE)

    def test_a_raise_by_the_schedule(self):
        self.seat(6)
        self.e.schedule(0, 0, 12)
        self.smooth(self.run_on(200), 1)
        self.assertEqual(self.lag(), 12)

    def test_a_raise_by_its_own_helper(self):
        self.seat(6)
        self.e.floor = 12
        self.smooth(self.run_on(100), 1)
        self.assertEqual(self.lag(), 12)

    def lowered(self, pads):
        self.assertEqual(standstill(pads), 0)
        self.assertEqual(max(steps(pads)), 2)
        self.assertEqual(self.lag(), 6)

    def test_a_lowering(self):
        self.seat(12)
        self.e.lower(0, 6)
        self.lowered(self.run_on(200))

    def test_a_lowering_by_its_own_helper_is_done_within_a_second(self):
        self.seat(6)
        self.e.floor = 12
        self.run_on(100)
        self.e.floor = 0
        self.lowered(self.run_on(30))

    def test_no_press_is_lost_or_doubled(self):
        self.seat(6)
        pads = []
        for k in range(46):                     # a press at every distance from a change
            self.e.floor = 0 if k % 2 else 12
            pads += self.run_on(70)[1:]
        self.assertEqual(presses(pads), pressed(pads))

    def test_a_masher_with_a_stick_comes_down_without_a_jump(self):
        self.seat(12, lambda r: (r & 0xFFFF) | (A if r & 1 else 0))
        self.e.lower(0, 6)
        self.lowered(self.run_on(300))

    def test_a_pad_without_a_stick_goes_on_as_it_was(self):
        for width in (2, 4):
            self.seat(6, lambda r: r & 0xFFFF, False, width)
            self.e.floor = 12
            self.assertEqual(standstill(self.run_on(20)), 6)


class WholeGame(unittest.TestCase):
    """Two helpers, two consoles and their modem lines: seat 2's line goes bad for a while."""

    def test_a_line_that_changes_keeps_the_stick_moving(self):
        bad = lambda t, s: 0.110 if s == 1 and 1020 < t < 1045 else 0.050     # noqa: E731
        sim = pp.Sim(shape=[("run", 3000, 30.0)], line=bad, pads=lambda s: steady, game=RALLY, width=4).play()
        k, same = sim.same()
        self.assertTrue(same)
        pads = [int.from_bytes(bytes(row[4:8]), "big") for row in sim.cons[1].played][300:2900]
        lag = [f - (p & 0xFFFF) for f, p in enumerate(pads, 300)]
        self.assertGreaterEqual(max(lag) - min(lag), 2)            # it did go up and come down
        self.assertLess(lag[-1], max(lag))
        self.assertEqual((standstill(pads), max(steps(pads)), min(steps(pads))), (1, 2, 0))
        self.assertEqual(presses(pads), pressed(pads))

    def test_which_games_have_a_stick(self):
        self.assertEqual([sb.game_stick(g) for g in (RALLY, DUKE, BOMBERMAN, 1)], [True, False, False, False])


if __name__ == "__main__":
    unittest.main()
