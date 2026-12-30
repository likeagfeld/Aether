#!/usr/bin/env python3
"""What is sent again: bundles to our Saturn after a go-back, each where its hook takes it; and an unanswered datagram, on
time.  /usr/bin/python3 -m unittest -v test_resend"""

import random
import unittest

import test_edge_checks

sb = test_edge_checks.sb
F = 1 / 60.0


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


class Line:
    """A console on its helper over a modem line that stops now and then, with all that is on it. It plays run r once
    bundle r is in, a run a field, and asks as lsnet.h's ls_wait: at once, then every 0.5 s."""

    DOWN, UP, STEP = 0.045, 0.035, 0.002

    def __init__(self, seed, change=0.0, delay=10, width=1, seats=2):
        self.rng, self.clock = random.Random(seed), Clock()
        self.f = sb.LsFeed(0, seats, 0, self.clock, width)
        self.f.queue_v2 = self.f.queue = sb.LS_QUEUE2
        self.f.trips.fast = True
        self.hook = sb.LsDownParser(seats, width)
        self.change, self.width, self.delay = change, width, delay
        self.wire, self.n, self.sent = [], 0, bytearray()
        self.rows, self.got = [bytes(seats * width)], []
        self.run, self.asked, self.waits = 0, None, []
        self.stopped = 0.0
        self.release(delay)
        self.up(sb.ls_up(0, 0, 0, width, v2=True, lead=sb.LS_LEAD_NONE | sb.LS_LEAD_EVERY))

    def release(self, upto):
        while len(self.rows) <= upto:
            row = self.rows[-1]
            if self.rng.random() < self.change:
                row = bytes(self.rng.randrange(0x40) for _ in row)
            self.rows.append(row)
        while self.f.have < upto:
            self.f.add(self.f.have, self.rows[self.f.have])

    def up(self, data):
        self.n += 1
        self.wire.append((self.clock.t + self.UP, self.n, "up", data))

    def pump(self):
        out = self.f.out()
        if out:
            self.sent += out
            self.n += 1
            self.wire.append((self.clock.t + self.DOWN, self.n, "down", out))

    def turn(self):
        self.clock.t += self.STEP
        if self.stopped > 0:                # helper and line stand; the console plays what it holds
            self.stopped -= self.STEP
            self.wire = [(t + self.STEP, *x) for t, *x in self.wire]
        else:
            for x in sorted(w for w in self.wire if w[0] <= self.clock.t):
                self.wire.remove(x)
                if x[2] == "down":
                    self.got += [r for _, r in self.hook.feed(x[3])]
                else:
                    self.f.feed(x[3])
            self.pump()
            self.release(max(self.f.run, 0) + self.delay)
        due = self.next_step if hasattr(self, "next_step") else self.clock.t
        if self.hook.next > self.run:
            if self.clock.t >= due:
                if self.asked is not None:
                    self.waits.append(self.clock.t - self.asked[0])
                    self.asked = None
                self.run += 1
                self.next_step = self.clock.t + F
                self.up(sb.ls_up(self.run, 0, 0, self.width, v2=True,
                                 lead=min(self.hook.next - self.run, 30) | sb.LS_LEAD_EVERY))
        elif self.clock.t >= due and (self.asked is None or self.clock.t - self.asked[1] >= 0.5):
            self.asked = (self.asked[0] if self.asked else self.clock.t, self.clock.t)
            self.up(sb.ls_up(self.run, 0, sb.LS_STALL, self.width, v2=True, lead=sb.LS_LEAD_NONE | sb.LS_LEAD_EVERY))

    def play(self, secs):
        end = self.clock.t + secs
        while self.clock.t < end:
            self.turn()


class GoBack(unittest.TestCase):
    def test_stops_of_the_line_cost_their_time_and_no_wait_after_it(self):
        """Bundles late for 0.4 s and more: the helper goes back, the late ones arrive after all, and the console needs
        one from the middle of what was sent (#15 8153135251)."""
        for change in (0.0, 0.1, 0.5):
            backs = 0
            for seed in range(12):
                x = Line(seed, change)
                x.play(2.0)
                for _ in range(12):
                    x.stopped = x.rng.uniform(0.35, 0.65)
                    n = len(x.waits)
                    x.play(x.stopped + 1.6)
                    self.assertLess(max(x.waits[n:] or [0.0]), 0.65 + 0.35, (change, seed))
                self.assertEqual(x.got, x.rows[:len(x.got)])
                self.assertGreater(len(x.got), 1100)
                self.assertEqual(x.hook.bad, 0)
                backs += x.f.naks
            self.assertGreater(backs, 5, change)

    def feed(self, n, seats=2, change=()):
        """n bundles sent once and lost, the console at run 0; change: those that differ from the one before."""
        c = Clock()
        f = sb.LsFeed(0, seats, 0, c)
        f.queue_v2 = f.queue = sb.LS_QUEUE2
        f.feed(sb.ls_up(0, 0, 0, v2=True, lead=sb.LS_LEAD_NONE | sb.LS_LEAD_EVERY))
        row = bytes(seats)
        for i in range(n):
            if i in change:
                row = bytes([i + 2]) * seats        # none whose check reads as a sync byte (AA) to who skips it
            f.add(i, row)
        first = self.drain(f, c)
        c.t += 1.0
        f.feed(sb.ls_up(0, 0, sb.LS_STALL, v2=True, lead=sb.LS_LEAD_NONE | sb.LS_LEAD_EVERY))
        self.assertEqual((f.naks, f.sent), (1, 0))
        return f, c, first, row

    def drain(self, f, c, secs=1.0):
        """(when, bytes) of each send"""
        out = []
        for _ in range(int(secs / 0.001)):
            c.t += 0.001
            x = f.out()
            if x:
                out.append((c.t, x))
        return [x for x in out if x[1][0] != sb.LS_RATE or len(x[1]) > 4]

    def test_a_console_that_moved_on_takes_the_resend_from_any_bundle(self):
        for change in ((), (3, 9), (0, 7, 8)):
            for held in range(12):
                f, c, _, row = self.feed(12, change=change)
                for i in range(12, 16):             # and four that were never sent
                    f.add(i, row)
                hook = sb.LsDownParser(2)
                hook.next, hook.last = held, f.bundles[held - 1] if held else bytes(2)
                got = hook.feed(b"".join(x for _, x in self.drain(f, c)))
                self.assertEqual(got, [(i, f.bundles[i]) for i in range(held, 16)], (change, held))

    def test_what_was_never_sent_still_goes_together(self):
        f, c, first, row = self.feed(12)
        self.assertEqual(sum(x.count(bytes([sb.LS_SPAN])) for _, x in first), 1)
        for i in range(12, 30):
            f.add(i, row)
        out = b"".join(x for _, x in self.drain(f, c))
        self.assertTrue(out.endswith(sb.ls_span(11, 1) + sb.ls_span(12, 18)))

    def test_the_longest_resend_keeps_the_modems_pace_and_ahead_of_the_game(self):
        """Every bundle a hook can hold, sent again one by one: never over the FIFO's bytes in its window, the asked one at
        once, and each before a game at 60 steps a second plays it."""
        f, c, _, _ = self.feed(sb.LS_QUEUE2)
        out = self.drain(f, c)
        t0, n, last = out[0][0], 0, 0.0
        for i, (t, x) in enumerate(out):
            self.assertLessEqual(sum(len(y) for u, y in out if t <= u < t + sb.LS_FIFO_WIN_S - 1e-6), sb.LS_FIFO)
            last = t - t0
            n += len(x)
            self.assertLessEqual(last, (n - len(x)) / 5.0 * F + 1e-6)
        self.assertLessEqual(n, 5 * sb.LS_QUEUE2 + 5)
        self.assertLess(last, 0.25)


class OnTime(test_edge_checks.Game):
    def turns(self, a, secs, wakes):
        """A's own loop for secs: it sleeps what next_due says, and is woken every `wakes` s by something else."""
        end, wake = self.clock.t + secs, self.clock.t + wakes
        n = 0
        while self.clock.t < end:
            due = min(a.ls.next_due(), wake - self.clock.t)
            if self.clock.t + due >= wake - 1e-9:
                wake += wakes
            self.clock.t += max(due, 0.0)
            a.ls.tick()
            n += 1
        return n

    def standing(self, mode):
        """A game whose last player's console and helper stand still: when A's datagrams to B went out."""
        ls = a, b = self.game(("A", "B"), mode=mode)
        self.play(3)
        for l in ls:
            l.sock.inbox.clear()
        said, real = [], a._send
        kind = sb.D_LS_EDGE if mode is None else sb.D_LS_BUNDLE
        a._send = lambda d, body, p: (said.append(self.clock.t) if d == kind else None, real(d, body, p))[1]
        self.turns(a, 0.3, 1.0)
        del said[:]
        return a, said

    def test_an_unanswered_datagram_goes_again_after_50_ms_whatever_wakes_the_loop(self):
        for mode in (None, sb.DM_ADAPTIVE):
            for wakes in (0.037, 0.02, 0.049, 1.0):
                a, said = self.standing(mode)
                n = self.turns(a, 1.0, wakes)
                gaps = [y - x for x, y in zip(said, said[1:]) if y > x]
                self.assertGreater(len(gaps), 15, (mode, wakes))
                self.assertLessEqual(max(gaps), sb.LS_RESEND_S + 0.003, (mode, wakes))
                self.assertGreaterEqual(min(gaps), sb.LS_RESEND_S - 1e-6, (mode, wakes))
                self.assertLess(n, 2 / sb.LS_RESEND_S + 1.0 / wakes + 10)
                self.tearDown()
                self.setUp()

    def test_a_helper_that_sends_nothing_does_not_spin(self):
        """A seat that waits for the host's save says nothing in the game."""
        a, _ = self.standing(None)
        a.ls.shared_save.buf = bytearray(8)
        self.turns(a, 0.2, 1.0)
        self.assertLess(self.turns(a, 0.5, 1.0), 15)


if __name__ == "__main__":
    unittest.main()
