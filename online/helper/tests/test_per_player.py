#!/usr/bin/env python3
"""Per player's delay is a time: a load does not raise it, and a change of the game's speed keeps it.
/usr/bin/python3 -m unittest -v test_per_player"""

import unittest
import unittest.mock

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
        seats.evaluate = lambda now, run, b, d, run_s=None, *more: (
            seen.append(round(run_s, 5)), real(now, run, b, d, run_s, *more))[1]
        s.play()
        self.assertEqual(set(seen), {round(F, 5), round(1 / 30.0, 5)})


class Lead(unittest.TestCase):
    """A LEAD sample is a round trip only at the step that finds a newer bundle: the same one again only grew older."""

    def feed(self, runs):
        """A hook at 30 runs a second that is sent bundles 0-19 at once, has them 150 ms later, and is sent no more:
        another console has stopped the game."""
        clock = pp.types.SimpleNamespace(t=0.0)
        f = sb.LsFeed(0, 2, 0, lambda: clock.t, 2)
        f.fast = True
        for r in range(runs):
            clock.t = r / 30.0
            f.feed(sb.ls_up(r, 0, sb.LS_VALID, 2, lead=(20 - r if clock.t >= 0.150 else 31) | sb.LS_LEAD_EVERY))
            if not r:
                for fr in range(20):
                    f.add(fr, bytes(4), fr)
                self.assertTrue(f.out())
        return f, clock

    def test_a_queue_that_only_drains_is_no_line_getting_slower(self):
        f, _ = self.feed(16)
        self.assertEqual([round(x, 3) for _, x in f.lead_samples], [0.167])

    def test_a_newer_bundle_is_measured_again(self):
        f, clock = self.feed(8)
        f.add(20, bytes([1]) * 4, 20)
        self.assertTrue(f.out())
        for r in range(8, 14):
            clock.t = r / 30.0
            f.feed(sb.ls_up(r, 0, sb.LS_VALID, 2, lead=(20 if r < 13 else 21) - r | sb.LS_LEAD_EVERY))
        self.assertEqual([round(x, 3) for _, x in f.lead_samples], [0.167, 0.200])


Console = pp.Console


class Boot(Console):
    """A console from its first run on, as lsnet.h: A5 until the helper's first span, then A6, a pad every LS_UPK runs,
    and A4 (LEAD) once a RATE came. alive: its hook sends an old run every so often in a load, from run 2 on."""
    alive = False

    def __init__(self, *a):
        Console.__init__(self, *a)
        self.upk, self.up_pad, self.waited_now, self.sent_t = 0, None, False, self.sim.t0

    def tx(self, run, pad, info, lead=None):
        rate = self.hook.rate
        if rate is not None:
            if lead is None:
                lead, self.held = min(self.held, 31), 31
            lead |= sb.LS_LEAD_EVERY * (rate == 1)
        data = sb.ls_up(run, pad, info, 2, v2=self.hook.v2, lead=None if rate is None else lead)
        self.sent_t = self.sim.t
        t = self.up_free = max(self.up_free, self.sim.t) + len(data) * pp.UP_S
        self.up_in = max(self.up_in, t + self.line(self.sim.t))
        self.sim.at(self.up_in, self.sim.up, self.s, data)

    def send(self, info, pad=None):
        if info & sb.LS_VALID:
            pad, due = self.pads(self.run), not self.upk or self.waited_now or self.hook.next <= self.run
            self.upk = (self.upk + 1) % sb.LS_UPK
            if self.hook.v2 and self.hook.rate != 1 and not due and pad == self.up_pad:
                return
            self.up_pad, self.waited_now = pad, False
        elif not info & sb.LS_STALL:
            self.waited_now = True
            if not self.hook.v2:
                return
        self.tx(self.run, self.up_pad, info)

    def tick(self, t):
        if t < self.load_until:
            for d in self.inbox:
                self.played += [row for _, row in self.hook.feed(d)]
            self.inbox.clear()
            if self.alive and self.run >= 2 and t - self.sent_t >= (30 if self.hook.v2 else 8) / 60.0:
                self.tx(self.run - 2, 0, 0, lead=31)
        Console.tick(self, t)


class Start(unittest.TestCase):
    """Battle Garegga, 2026-12-23: a load of 2.4 / 2.7 s after a game's first runs read as path; both seats 6 -> 20."""

    def game(self, runs, pause, alive=False, **kw):
        pp.Console = type("C", (Boot,), dict(alive=alive))
        try:
            s = pp.Sim(shape=[("run", runs, 60.0), ("load", pause), ("run", 600, 60.0)], **kw)
        finally:
            pp.Console = Console
        for ls in s.ls:
            ls.feed.fast = False
        s.play()
        self.assertTrue(s.same()[1])
        return s, [max([0.0] + [x for d in ls.edge_delay.legs.values() for _, x in d]) for ls in s.ls]

    def test_a_silent_hooks_load_in_its_first_runs_is_in_no_leg(self):
        for runs, pause in ((1, 2.4), (3, 2.4), (7, 2.4), (1, 0.45), (3, 0.45), (7, 0.45)):
            s, most = self.game(runs, pause)
            self.assertLess(max(most), 0.3, (runs, pause))
            self.assertLess(max(max(d) for _, d in s.delays), 16, (runs, pause))

    def test_nor_is_a_hooks_that_says_it_is_alive(self):
        for runs in (1, 3, 7):
            s, most = self.game(runs, 2.4, alive=True)
            for ls in s.ls:                 # the 12 frames of its start go out at once: the last waits 128 ms, for nobody
                self.assertLess(max([0] + [x for _, x in ls.edge_delay.legs["fifo"]]), 0.03, runs)
            self.assertLess(max(most), 1.0, runs)
            self.assertLess(max(max(d) for _, d in s.delays), 16, runs)

    def test_a_line_bad_from_the_first_second_is_covered_within_3_s(self):
        s, _ = self.game(1, 2.4, line=lambda t, s: 0.130 if s else 0.055)
        t0 = max(b for _, _, b in s.loads)
        self.assertGreaterEqual([d for t, d in s.delays if t < t0 + 3][-1][1], 17)


class CatchUp(unittest.TestCase):
    """A delay that drops 14 -> 7 at one frame, by what the seat's player does then."""

    def drop(self, pads, to=7, start=14, runs=600, at=200, width=2):
        """(the pads played, the seat's session, the frames another helper waited for it past those before the drop)."""
        host = sb.EdgeSession(0, 2, start, host=True, width=width)
        peer = sb.EdgeSession(1, 2, start, width=width)
        rows, late = [], 0
        for r in range(runs):
            if r == at:
                self.frame = host.schedule(0, 0, to)
                host.schedule(0, 1, to)
            host.own(r, pads(r))
            peer.own(r, 0)
            for a, b in ((host, peer), (peer, host)):
                d = a.send(r / 30.0)
                if d is not None:
                    b.receive(d, r / 30.0)
            rows += [row[0] for _, row in peer.release()]
            host.release()
            late += r >= start and len(rows) < r + to     # frame r + to is due once run r is in
        return rows, host, late

    def presses(self, rows, bit=pp.A):
        return sum(1 for a, b in zip([0] + rows, rows) if b & bit and not a & bit)

    def test_taps_a_masher_and_a_held_button_lose_no_press(self):
        for name, pads in (("a tap every 9 runs", lambda r: pp.A if r % 9 < 2 else 0),
                           ("10 presses a second", lambda r: pp.A if r % 3 < 2 else 0),
                           ("2 down, 2 up", lambda r: pp.A if r % 4 < 2 else 0),
                           ("a tap of one run at the drop", lambda r: pp.A if r in (246, 249, 252, 255) else 0),
                           ("held through it", lambda r: pp.A if 150 <= r < 400 else 0)):
            rows, seat, late = self.drop(pads)
            x = [pads(r) for r in range(len(rows) - 7)]
            self.assertEqual(self.presses(rows), self.presses(x), name)
            self.assertEqual(late, 0, name)
            self.assertEqual(rows[-200:], [pads(r) for r in range(len(rows) - 207, len(rows) - 7)], name)   # at 7
            self.assertLess(seat.last_run, seat.own_next)

    def test_a_player_who_never_sends_two_equal_pads_is_at_the_delay_after_the_bound(self):
        pads = lambda r: pp.A * (r % 2)     # noqa: E731
        rows, _, late = self.drop(pads)
        self.assertEqual(late, 0)
        end = self.frame + sb.EDGE_CATCH_RUNS
        num = lambda r: r + 1               # noqa: E731    every run's pad another one: what each frame played
        played, _, _ = self.drop(num)
        self.assertEqual([f + 1 - x for f, x in enumerate(played) if self.frame <= f < end], [14] * sb.EDGE_CATCH_RUNS)
        self.assertEqual({f + 1 - x for f, x in enumerate(played) if f >= end}, {7})

    def test_a_games_own_protocol_loses_no_slot(self):
        """WarCraft II's 12 bytes: a new message in every run, then in some of them, then none."""
        slot = lambda r: r + 1 if r < 400 else r + 1 if r < 500 and r % 3 else 0      # noqa: E731
        rows, seat, late = self.drop(slot, width=sb.LS_TRANSPORT)
        sent = [slot(r) for r in range(len(rows) - 14) if slot(r)]
        self.assertEqual([x for a, x in zip([0] + rows, rows) if x and x != a][:len(sent)], sent)
        self.assertEqual((late, rows[-1]), (0, 0))
        self.assertIsNone(seat.behind)                  # and in the quiet its delay came down

    def test_an_idle_player_is_there_in_as_many_frames_as_it_dropped(self):
        rows, seat, _ = self.drop(lambda r: pp.A if r >= 260 else 0)
        self.assertEqual(rows.index(pp.A), 260 + 7)

    def test_a_raise_still_repeats_and_the_next_lowering_starts_afresh(self):
        rows, seat, late = self.drop(lambda r: pp.A if r % 9 < 2 else 0, to=16)
        self.assertEqual(self.presses(rows), self.presses([pp.A if r % 9 < 2 else 0 for r in range(len(rows) - 16)]))
        self.assertIsNone(seat.behind)


class Longest(unittest.TestCase):
    def test_the_delay_lines_name_the_longest_leg_on_the_seats_own_helper(self):
        for leg, name in (("fifo", "FIFO wait"), ("internet", "helper to helper"), ("modem", "a wait's modem round trip")):
            lines = []
            log = pp.sb.log
            keep, log.info = log.info, lambda m, *a: lines.append(m % a)
            try:
                def late(s, t, done=[]):
                    if t >= s.t0 + 10 and not getattr(s, "done", None):
                        s.done = True
                        for ls in s.ls:
                            for k in range(8):
                                getattr(ls.edge_delay, leg)(t, 1.0 * (2 if leg == "internet" else 1))
                pp.Sim(shape=[("run", 900, 60.0)], hook=late).play()
            finally:
                log.info = keep
            host = [m for m in lines if "--sync edge: seat 1's delay" in m]
            seat = [m for m in lines if "our delay (seat 2)" in m]
            self.assertRegex(host[-1], r"seat 1's delay \d+ -> \d+ from frame \d+ \(its path \d+ ms, \d+ runs/s\); longest leg: "
                                       r"%s 1000 ms \(8 of \d+ samples\)$" % name)
            self.assertRegex(seat[-1], r"\d+ -> \d+; longest leg: %s 1000 ms" % name)
            self.assertNotIn("longest", [m for m in lines if "--sync edge: seat 2's delay" in m][-1])

    def test_a_sample_left_out_of_the_path_is_not_named(self):
        for leg, half in (("lead", 1), ("internet", 2), ("fifo", 1), ("modem", 1)):
            e = sb.EdgeDelay(reads=2, width=2, window=20.0)
            for i in range(40):
                e.lead(i * 0.03, 0.170)
                getattr(e, leg)(i * 0.03, 0.100)
            path = e.budget(1.2, 6, F)
            getattr(e, leg)(1.2, 2.5 * half)
            self.assertAlmostEqual(e.budget(1.21, 6, F), path, delta=0.002)
            self.assertRegex(e.longest(1.21), r"^longest leg: modem round trip 170 ms \(40 of \d+ samples\)$")
            getattr(e, leg)(1.22, 2.5 * half)
            self.assertRegex(e.longest(1.23), r" 2500 ms \(2 of \d+ samples\)$")


class Odd(unittest.TestCase):
    """One sample far above the rest of its leg is an accident; more are the line."""

    def game(self, leg, n, secs=4.7):
        def hook(s, t):
            k = getattr(s, "odd", 0)
            if k < n and t >= s.t0 + 20 + 0.7 * k:
                s.odd = k + 1
                for ls in s.ls:
                    getattr(ls.edge_delay, leg)(t, secs)
        s = pp.Sim(shape=[("run", 2100, 60.0)], hook=hook).play()
        was = [d for t, d in s.delays if t < s.t0 + 20][-1]
        return max(x - y for t, d in s.delays if t >= s.t0 + 20 for x, y in zip(d, was)) if s.delays[-1][0] > s.t0 + 20 else 0

    def test_one_late_echo_between_the_helpers_moves_nothing_and_two_do(self):
        self.assertEqual(self.game("internet", 1), 0)
        self.assertGreater(self.game("internet", 2), 5)

    def test_one_long_round_trip_at_the_start_moves_nothing(self):
        for leg in ("lead", "modem"):
            e = sb.EdgeDelay(reads=2, width=2, window=20.0)
            for i in range(40):
                getattr(e, leg)(i * 0.03, 0.170)
            b = e.budget(1.2, 6, F)
            getattr(e, leg)(1.2, 2.5)
            self.assertAlmostEqual(e.budget(1.21, 6, F), b, delta=0.002)
            getattr(e, leg)(1.22, 2.5)
            e.floor = None
            self.assertGreater(e.budget(1.23, 6, F), 2.0)

    def test_a_wait_for_the_input_buffer_that_spans_a_load_is_no_sample(self):
        """pieces() with these pads left one of 5.9 s, its console's load."""
        taps = lambda s: lambda r: pp.A if (r + 3 * s) % 9 < 2 else 0       # noqa: E731
        s, seen = pp.Sim(shape=pp.pieces(), pads=taps), []
        for ls in s.ls:
            real = ls.edge_delay.fifo
            ls.edge_delay.fifo = lambda t, x, real=real: (seen.append(x), real(t, x))
        s.play()
        self.assertGreater(len(seen), 5000)
        self.assertLess(max(seen), 0.5)


class Left(unittest.TestCase):
    def test_a_dropped_seats_helper_is_no_part_of_the_path(self):
        """Its helper lives on in the room, on a line that has got bad; the other seat's still counts."""
        def hook(s, t):
            if t >= s.t0 + 8:
                s.ls[2]._edge_tick, s.ls[2].pump = lambda now: None, lambda: None       # it left: silent for the session
                s.cons[2].end = 0
                for ls in s.ls[:2]:
                    ls.L.peers[bytes([3]) * 8].rtt_samples.append((t, 0.9))
        s = pp.Sim(n=3, shape=[("run", 1800, 60.0)], hook=hook)
        tick = s.cons[2].tick
        s.cons[2].tick = lambda t: tick(t) if t < s.t0 + 8 else None
        s.play(limit=45)
        for ls in s.ls[:2]:
            self.assertTrue(ls.edge.gone(2))
            got = [(t, x) for t, x in ls.edge_delay.legs["internet"] if t > s.t0 + 12]
            self.assertGreater(len(got), 10)
            self.assertLess(max(x for _, x in got), 0.1)


class Watcher(unittest.TestCase):
    """A far watcher's helper: nobody plays its pads, so its way is nobody's delay until it has a seat."""

    def game(self, far, join=None):
        def hook(s, t):
            if join and t >= s.t0 + join and s.ls[0].relay.ports == [0, 1]:
                h = s.ls[0]
                h.relay.remap([0, 2])
                h.edge.remap(h.relay.ports, h._edge_join_delays(h.relay.ports))
        s = pp.Sim(n=3, watch=1, far={2: far}, shape=[("run", 1800, 60.0)], hook=hook)
        s.play(limit=45)
        self.assertTrue(s.same()[1])
        return s

    def test_its_way_is_not_in_the_players_delays(self):
        near, far = self.game(0.0), self.game(0.12)
        self.assertEqual(far.delays[-1][1], near.delays[-1][1])
        self.assertLessEqual(max(far.delays[-1][1][:2]), 13)

    def test_with_a_seat_it_counts_at_once_from_what_was_measured_before(self):
        s = self.game(0.12, join=15)
        was = [d for t, d in s.delays if t < s.t0 + 15][-1]
        now = [d for t, d in s.delays if t < s.t0 + 16.5][-1]
        self.assertGreaterEqual(min(now[:2]), was[0] + 5)
        self.assertEqual(s.delays[-1][1], now)
        for c in s.cons:
            self.assertLess(sum(w for t, w, _ in c.waits if t > s.t0 + 15), 0.5)


class InRate(unittest.TestCase):
    """watch-host-end takes 300 of a peer's datagrams a second at most (LS_IN_S), and a D_LS_EDGE with two or more new
    pads goes twice."""

    def game(self, length, loss, seats=6, secs=14):
        """Passes of `length` s: what comes in the meantime is read in the next one. (the most datagrams of one peer in
        any second, the least a peer had left of its allowance, those refused)"""
        class S(pp.Sim):
            def dgram(self, to, frm, dtype, body):
                self.box[to].append((pp.Sim.dgram, (to, frm, dtype, body)))

            def up(self, s, data):
                self.box[s].append((pp.Sim.up, (s, data)))

            def woken(self, s):
                pass

            def tick(self):
                for s in range(self.n):
                    if self.t >= self.next[s]:
                        self.next[s] = self.t + length
                        got, self.box[s] = self.box[s], []
                        for fn, a in got:
                            fn(self, *a)
                        self.ls[s]._edge_tick(self.t)
                        self.ls[s].pump()
                self.at(self.t + 0.001, self.tick)
        S.box, S.next = [[] for _ in range(seats)], [0.002 * s for s in range(seats)]
        heard, left, refused, take = {}, [], [], sb.Bucket.take

        def spy(b, now):
            ok = take(b, now)
            heard.setdefault(b, []).append(now)
            left.append(b.left)
            if not ok:
                refused.append(now)
            return ok
        with unittest.mock.patch.object(sb.Bucket, "take", spy):
            s = S(n=seats, shape=[("run", int(secs * 60), 60.0)], loss=loss, apart=(0.0,) * seats)
            s.play(limit=secs + 10)
        self.assertTrue(s.same()[1])
        self.assertGreater(min(c.run for c in s.cons), secs * 60 - 60)
        most = max(sum(1 for x in ts[i:i + 400] if x < t + 1.0) for ts in heard.values() for i, t in enumerate(ts))
        return most, min(left), len(refused)

    def test_six_seats_are_never_refused_and_stay_far_from_it(self):
        for length in (0.002, 0.034, 0.075):
            for loss in (0.0, 0.02):
                most, left, refused = self.game(length, loss)
                self.assertEqual(refused, 0)
                self.assertLess(most, sb.LS_IN_S / 2, (length, loss))
                self.assertGreater(left, sb.LS_IN_S * 0.9, (length, loss))


class Steps(unittest.TestCase):
    def test_a_drop_is_made_of_single_runs_two_frames_apart(self):
        h = sb.EdgeSession(0, 2, 12, host=True, width=2)
        for r in range(100):
            h.own(r, 0)
        x = h.lower(1, 6)
        self.assertEqual(x, h.horizon)
        self.assertEqual([h.delay_at(x + k, 1) for k in range(-1, 12)], [12, 11, 11, 10, 10, 9, 9, 8, 8, 7, 7, 6, 6])
        self.assertEqual((h.last_delay(1), h.delay_at(x, 0)), (6, 12))
        self.assertEqual(h.schedule(h.horizon, 1, 9), x + 11)                   # a raise lands after them

    def test_an_old_seat_loses_no_two_run_tap(self):
        """Seat 2's helper skips pads blindly, as version 8 did before _catch_up: 2 of 312 taps lost, 6 runs at once."""
        taps = lambda s: lambda r: pp.A if (r + 3 * s) % 9 < 2 else 0       # noqa: E731
        for line in (0.055, 0.090):
            s = pp.Sim(shape=pp.wh(12, 25), pads=taps, line=line)
            s.ls[1].edge._catch_up = lambda f, r: r
            s.play()
            self.assertTrue(s.same()[1])
            rows = [int.from_bytes(row[2:4], "big") for row in s.cons[0].played]
            count = lambda x: sum(1 for a, b in zip([0] + x, x) if b and not a)     # noqa: E731
            last = s.ls[0].edge.sample(len(rows) - 1, 1)
            self.assertEqual(count(rows), count([taps(1)(r) for r in range(last + 1)]))


class OwnPath(unittest.TestCase):
    def test_a_long_path_beside_a_short_one_does_not_make_everyone_wait(self):
        """Seat 2's line is 130 ms, the host's 55: held to the host's ask + 2 it was late at every other run."""
        s = pp.Sim(shape=[("run", 1800, 60.0)], line=lambda t, s: 0.130 if s else 0.055).play()
        self.assertTrue(s.same()[1])
        self.assertLess(max(sum(w[1] for w in c.waits if w[0] > s.t0 + 6.0) for c in s.cons), 0.3)
        self.assertGreater(s.delays[-1][1][1], s.delays[-1][1][0] + 2)


class Word(unittest.TestCase):
    def test_a_hook_that_says_30_on_a_60_screen_costs_no_waits(self):
        """The hook's word is for the active player, which a Per player game has not: the measured rate stands."""
        out = []
        for wrong, left in ((False, False), (True, False), (True, True)):
            s = pp.Sim(shape=[("run", 1800, 60.0)], says=True)
            for c in s.cons:
                def send(info, pad=None, c=c, real=c.send):
                    if wrong and info & sb.LS_VALID and c.run % 4 == 2:
                        info |= sb.LS_TURN_HALF
                    return real(info, pad)
                c.send = send
            if left:
                s.ls[0]._emit()         # as a seat that leaves does
            s.play()
            self.assertEqual(s.ls[0].feed.rate, 60.0)
            out.append(([c.played for c in s.cons], s.delays, [c.waits for c in s.cons]))
        self.assertEqual(out[1:], out[:1] * 2)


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

    def test_a_start_delay_no_path_is_known_for_is_no_time(self):
        """6 frames counted at 20 runs a second, a load's, were 300 ms, and 18 frames at 60."""
        e = sb.EdgeSeats(1, 0.0, v2=sb.EDGE_V2)
        self.assertEqual(e.evaluate(0.1, 0, [None], [6], 1 / 20.0), [])
        self.assertEqual(e.evaluate(0.2, 0, [None], [6], F), [])
        self.assertEqual(e.evaluate(0.7, 0, [0.175], [6], F), [(0, 11)])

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
            self.assertLess(event, menu + 80)       # 6 or 7 runs are 200 or 233 ms
            self.assertLess([r["settle"] for r in s.table() if r["seat"] == 1][1], 8.0)       # 42 before

    def test_a_rate_that_was_only_a_slow_spell_costs_short_waits_and_is_put_right(self):
        """A 60 runs/s game at 30 for 2.5 s: long enough to be believed, over when the delay has halved."""
        s = pp.Sim(shape=[("run", 1800, 60.0), ("run", 75, 30.0), ("run", 900, 60.0)]).play()
        self.assertTrue(s.same()[1])
        c = s.cons[0]
        back = c.stepped[1875]
        was = [d for a, d in s.delays if a < c.stepped[1800]][-1]
        self.assertLess(min(d[0] for a, d in s.delays if a > back), was[0])
        w = [x for x in c.waits if x[0] > c.stepped[1800]]
        self.assertLess(sum(x[1] for x in w), 0.7)
        self.assertLess(max([x[1] for x in w] or [0]), 0.06)
        self.assertLess(max([x[0] for x in w] or [0]), back + 4.0)
        self.assertGreaterEqual(s.delays[-1][1][0], was[0] - 1)

    def test_a_raise_does_not_wait_for_a_second_fast_second(self):
        e = self.seats([6], 0.175)
        e.evaluate(0.6, 0, [0.175], [6], 1 / 30.0)
        self.assertEqual(e.evaluate(2.0, 0, [0.175], [6], 1 / 30.0, False, F), [(0, 11)])
        self.assertEqual(e.evaluate(3.0, 0, [0.175], [11], 1 / 30.0, False, F), [])
        self.assertEqual(e.evaluate(4.0, 0, [0.175], [11], F), [])                  # the rate follows: it stands
        self.assertEqual(e.evaluate(5.0, 0, [0.100], [11], F), [])      # ... and is lowered as any other

    def test_a_fast_second_the_rate_does_not_follow_is_put_back_at_once(self):
        e = self.seats([6], 0.175)
        e.evaluate(0.6, 0, [0.175], [6], 1 / 30.0)
        self.assertEqual(e.evaluate(2.0, 0, [0.175], [6], 1 / 30.0, False, F), [(0, 11)])
        self.assertEqual(e.evaluate(3.0, 0, [0.175], [11], 1 / 30.0), [(0, 6)])
        self.assertEqual(e.evaluate(4.0, 0, [0.175], [6], 1 / 30.0), [])
        t = 3.0                                                 # another has to wait, longer each time
        for rest in (30.0, 60.0, 120.0, 240.0, 240.0):
            self.assertEqual(e.evaluate(t + rest - 0.1, 0, [0.175], [6], 1 / 30.0, False, F), [])
            self.assertEqual(e.evaluate(t + rest, 0, [0.175], [6], 1 / 30.0, False, F), [(0, 11)])
            t += rest + 1.0
            self.assertEqual(e.evaluate(t, 0, [0.175], [11], 1 / 30.0), [(0, 6)])
        self.assertEqual(e.evaluate(t + 1.0, 0, [0.175], [6], F), [(0, 11)])    # until the speed does change
        e.evaluate(t + 2.0, 0, [0.175], [11], 1 / 30.0)
        self.assertEqual(e.evaluate(t + 3.0, 0, [0.175], [6], 1 / 30.0, False, F), [])
        self.assertEqual(e.evaluate(t + 300.0, 0, [0.175], [6], 1 / 30.0, False, F), [(0, 11)])
        self.assertEqual(e.evaluate(t + 301.0, 0, [0.300], [11], 1 / 30.0), [(0, 10)])     # no lower than its path asks
        self.assertEqual(e.evaluate(t + 331.0, 0, [0.300], [10], 1 / 30.0, False, F), [(0, 19)])    # 30 s again

    def test_a_steady_speed_no_screen_has_seldom_moves_the_delay(self):
        for mean, spread in ((23, 2.0), (35, 1.5), (38, 2.0), (42, 2.0), (45, 2.5)):
            for seed in (1, 2):
                s = pp.Sim(shape=pp.between(mean, spread, 60, seed)).play()
                self.assertTrue(s.same()[1])
                self.assertLessEqual(max(s.busiest(0), s.busiest(1)), 3, (mean, seed, s.delays))    # 14 before

    def test_a_wobbling_speed_is_counted_at_its_fastest(self):
        """50 runs/s, then 42: no conversion, no slow lowering, and no raise to a 60 it is near anyway."""
        e = sb.EdgeSeats(1, 0.0, v2=sb.EDGE_V2)
        self.assertEqual(e.evaluate(1.0, 0, [0.175], [6], 1 / 50.0), [(0, 10)])
        for t in range(2, 40):
            self.assertEqual(e.evaluate(float(t), 0, [0.175], [10], 1 / 42.0, False, F if t % 7 == 0 else None), [], t)
        self.assertEqual(e.evaluate(41.0, 0, [0.175], [10], 1 / 30.0), [(0, 6)])

    def test_the_seconds_of_the_real_run_it_flipped_in(self):
        """2026-12-23 13:35, a busy Mac: 8, 12, 8, 12 ... with the path unchanged."""
        v = [37, 37.6, 34.9, 36.2, 11.8, 41.8, 35.3, 39.4, 37.9, 38, 39.9, 42.3, 39.8, 38.5, 39.3, 11, 18.9, 35.4, 38.6,
             40.4, 36.6, 36.4, 34.8, 20.7, 35.8, 35.4, 32.7, 35, 37.8, 35.3, 36.1, 35.3, 35.9, 37.8]
        s = pp.Sim(shape=[("run", int(round(x)), x) for x in v * 2]).play()
        self.assertLessEqual(s.busiest(0), 3)                   # 10 before

    def test_a_console_that_runs_fast_for_a_moment_after_a_pause(self):
        """45 runs at 60 a second in a 30 runs/s event: how high the delay goes, and for how long."""
        s = pp.Sim(shape=[("run", 900, 30.0), ("load", 1.0), ("run", 45, 60.0), ("run", 900, 30.0)]).play()
        self.assertTrue(s.same()[1])
        t = s.cons[0].stepped
        was = s.delay_of(0, 890)[0]
        high = [f for f in range(901, 1800) if s.delay_of(0, f)[0] > was + 1]
        if high:
            self.assertLess(t[high[-1]] - t[high[0]], 4.0)
            self.assertLessEqual(max(s.delay_of(0, f)[0] for f in high), 14)
        self.assertLessEqual(s.delays[-1][1][0], was + 1)

    def test_a_raise_at_the_first_fast_second_saves_waits(self):
        """The same games with and without it (0.39 and 0.56 s of waits after 30 -> 60, over eight of them), the seats'
        own word (EdgeOwn: 0.10 s) off."""
        lost = []
        for lend in (True, False):
            sum_s = 0.0
            for k in (0, 8, 16):                # the change at another point of the host's measured second
                s = pp.Sim(shape=[("run", 1200, 60.0), ("load", 4.7), ("run", 1200 + k, 30.0), ("run", 600, 60.0)])
                seats = s.ls[0].edge_seats
                for ls in s.ls:
                    ls.edge_own = None
                if not lend:
                    real = seats.evaluate
                    seats.evaluate = lambda now, run, b, d, run_s=None, loading=False, up_s=None, real=real: real(
                        now, run, b, d, run_s, loading)
                s.play()
                up = s.cons[0].stepped[2400 + k]
                sum_s += max(sum(w[1] for w in c.waits if w[0] > up) for c in s.cons)
            lost.append(sum_s / 3)
        self.assertLess(lost[0], lost[1] - 0.1)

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
