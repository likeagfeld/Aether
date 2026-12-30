#!/usr/bin/env python3
"""Per player: a player who leaves says its last frame and pads, and the others play on at once; without them its
helper's silence drops it, as before.  /usr/bin/python3 -m unittest -v test_edge_leave"""

import struct
import unittest

import test_edge_checks
from test_leave import LEAVE

sb = test_edge_checks.sb


class Leave(test_edge_checks.Game):
    def leave(self, names, who, watch=(), how=None, before=None, secs=8.0):
        """The names play, `who` leaves; the longest time one of the others stood still from then on."""
        ls = self.game(names, watch)
        self.play(6)
        l = next(x for x in ls if x.name == who)
        if before:
            before(ls, l)
        left = self.cons[ls.index(l)]
        self.stay = [c for c in self.cons if c is not left]
        self.src, self.ls = l.ls.src, ls
        still = dict((c, 0.0) for c in self.stay)
        t0, was, since = self.clock(), dict((c, c.run) for c in self.stay), dict((c, self.clock()) for c in self.stay)
        (how or (lambda x, c: x.ls.leaving.our_player_left()))(l, left)
        skip = (l,) if how == self.dies else ()
        while self.clock() < t0 + secs:
            for c in self.stay if how == self.dies else self.cons:
                c.tick()
            self.advance(0.05, dt=0.05, skip=skip)
            for c in self.stay:
                if c.run != was[c]:
                    was[c], since[c] = c.run, self.clock()
                still[c] = max(still[c], self.clock() - since[c])
        self.one_game(ls)
        return max(still.values())

    def one_game(self, ls):
        """Those who stayed play on, with the same bundles; the leaver's port is idle at last."""
        k = min(len(c.frames) for c in self.stay)
        self.assertGreater(min(c.run for c in self.stay), 300)
        for c in self.stay:
            self.assertEqual(c.frames[:k], self.stay[0].frames[:k], c.l.name)
            self.assertIsNotNone(c.l.ls.sid, c.l.name)
        if self.src < ls[0].ls.seats:
            self.assertEqual({row[self.src] for row in self.stay[0].frames[k - 60:k]}, {0})
        self.assertEqual(ls[0].ls.relay.desync, 0)

    def quiet(self, l, c):
        c.quiet = True

    def dies(self, l, c):
        pass

    def drops(self):
        return [e for e in self.ls[0].ls.edge.sched if e[1] == self.src and e[2] == sb.EDGE_DROP]

    def test_the_others_play_on_at_once(self):
        for names in (("A", "B"), ("A", "B", "C"), ("A", "B", "C", "D")):
            for who in (names[1], names[-1]):
                self.assertLess(self.leave(names, who), 0.4, (names, who))
                self.assertEqual(len(self.drops()), 1)
                self.tearDown()
                self.setUp()

    def test_a_player_leaves_beside_a_watcher(self):
        for names, who in ((("A", "B", "W"), "B"), (("A", "B", "C", "W"), "C")):
            self.assertLess(self.leave(names, who, watch=("W",)), 0.4, names)
            self.assertEqual(len(self.drops()), 1)
            self.tearDown()
            self.setUp()

    def filtered(self, dtype, to, act, secs=0.0):
        """before(): the leaver's datagrams of a type to one helper go through act(send) for `secs`, then it leaves."""
        def before(ls, l):
            real = l._send

            def send(d, body, p):
                if d == dtype and (to is None or p.name == to):
                    act(lambda: real(d, body, p))
                else:
                    real(d, body, p)
            l._send = send
            self.play(secs)
        return before

    def test_its_last_pads_lost_on_the_way_to_the_host_alone(self):
        for n in (3, 4):
            names = ("A", "B", "C", "D")[:n]
            seen = []

            def before(ls, l, lost=self.filtered(sb.D_LS_EDGE, "A", lambda send: None, 0.2)):
                lost(ls, l)
                seen.append([x.ls.edge.have[l.ls.src] for x in ls[:2]])
            still = self.leave(names, names[-1], before=before)
            self.assertGreater(seen[0][1], seen[0][0])          # B holds pads of it that the host does not
            self.assertGreater(self.drops()[0][0], seen[0][1])  # ... and it is dropped after them
            self.assertLess(still, 0.4)
            self.tearDown()
            self.setUp()

    def test_its_last_pads_late_to_the_host_alone(self):
        late = []
        still = self.leave(("A", "B", "C"), "C", before=self.filtered(sb.D_LS_EDGE, "A", late.append, 0.2))
        self.assertLess(still, 0.4)
        sched = list(self.ls[0].ls.edge.sched)
        rows = len(self.stay[0].frames)
        for send in late:
            send()
        self.play(3)
        self.assertEqual(self.ls[0].ls.edge.sched, sched)
        self.assertGreater(len(self.stay[0].frames), rows)
        self.one_game(self.ls)

    def test_its_notice_lost(self):
        still = self.leave(("A", "B", "C"), "C", before=self.filtered(sb.D_LS_END, None, lambda send: None))
        self.assertTrue(sb.LS_LOST_S - 0.3 < still < sb.LS_LOST_S + 0.5, still)

    def test_one_copy_of_the_notice_is_enough(self):
        n = []
        still = self.leave(("A", "B"), "B", before=self.filtered(
            sb.D_LS_END, None, lambda send: (n.append(1), send() if len(n) == 3 else None)))
        self.assertLess(still, 0.4)

    def test_an_older_helpers_notice(self):
        def before(ls, l):
            l.ls._last_words = lambda: b""
        still = self.leave(("A", "B", "C"), "C", before=before)
        self.assertTrue(sb.LS_LOST_S - 0.3 < still < sb.LS_LOST_S + 0.5, still)

    def test_a_helper_that_dies_is_dropped_by_the_silence(self):
        still = self.leave(("A", "B", "C"), "C", how=self.dies, secs=10.0)
        self.assertTrue(sb.LS_LOST_S - 0.3 < still < sb.LS_LOST_S + 0.5, still)

    def test_a_console_that_was_reset_is_dropped_when_its_helper_says_so(self):
        still = self.leave(("A", "B", "C"), "C", how=self.quiet, secs=10.0)
        self.assertTrue(sb.LS_QUIET_S - 0.5 < still < sb.LS_QUIET_S + 0.5, still)
        self.assertEqual(len(self.drops()), 1)

    def test_a_console_that_is_only_silent_is_not_dropped(self):
        """A long load: a hook that never keeps alive says nothing for 6 s; one that does sends an old run meanwhile."""
        for keeps in (False, True):
            ls = self.game(("A", "B", "C"))
            self.play(6)
            c, l = self.cons[2], ls[2]
            l.ls.feed.keepalive = keeps
            for i in range(120):
                for x in self.cons[:2]:
                    x.tick()
                if keeps and i % 8 == 0:
                    l.ls.from_saturn(sb.ls_up(c.run - 2, 0, lead=test_edge_checks.LEAD))
                self.advance(0.05, dt=0.05)
            self.assertIsNotNone(l.ls.sid, keeps)
            self.assertFalse(ls[0].ls.edge.gone(2), keeps)
            run = c.run
            self.play(4)
            self.assertGreater(min(x.run for x in self.cons), run + 60, keeps)
            k = min(len(x.frames) for x in self.cons)
            self.assertEqual(c.frames[:k], self.cons[0].frames[:k])
            self.tearDown()
            self.setUp()

    def test_a_watcher_leaves(self):
        self.assertLess(self.leave(("A", "B", "W"), "W", watch=("W",)), 0.2)
        self.assertEqual(self.drops(), [])

    def test_a_watcher_that_was_given_a_seat_leaves(self):
        def before(ls, l):
            h = ls[0].ls
            self.assertIsNotNone(h.live_seats.seat_ports([ls[0].hid, l.hid]))
            self.play(4)
        self.assertLess(self.leave(("A", "B", "W"), "W", watch=("W",), before=before), 0.4)
        self.assertEqual(len(self.drops()), 1)

    def test_the_host_leaving_ends_the_game_for_everyone_as_before(self):
        ls = self.game(("A", "B"))
        self.play(6)
        sent = []
        real = ls[0]._send
        ls[0]._send = lambda d, body, p: (sent.append((d, len(body))), real(d, body, p))
        ls[0].ls.leaving.our_player_left()
        self.play(5)
        self.assertEqual([l.ls.sid for l in ls], [None, None])
        self.assertTrue(all(c.reset_at is not None for c in self.cons))
        self.assertEqual({n for d, n in sent if d == sb.D_LS_END}, {9})


class NeverRan(test_edge_checks.Game):
    """A console that said GO but whose game never sends a run: given up on as when the host bundles."""

    def start(self, names, dead, watch=()):
        self.ls = self.game(names, watch)
        self.h = self.ls[0].ls
        self.dead = [self.cons[names.index(n)] for n in dead]
        return self.ls

    def on(self, secs):
        self.play(secs, skip=lambda i, c: c in self.dead)

    def news(self, l):
        return l.news.now()[1]

    def test_the_others_wait_90_s_and_play_on_without_it(self):
        a, b, c = self.start(("A", "B", "C"), "C")
        self.on(sb.LS_NO_SHOW_S - 5)
        self.assertLess(self.cons[0].run, 20)
        self.assertFalse(self.h.edge.gone(2))
        self.on(10)
        self.assertIn("C didn't load - playing on without them", a.news.last[1])
        self.assertEqual(self.news(b), "C didn't load: playing on")
        self.on(15)
        x, y = self.cons[0], self.cons[1]
        self.assertGreater(min(x.run, y.run), 400)
        k = min(len(x.frames), len(y.frames))
        self.assertEqual(x.frames[:k], y.frames[:k])
        self.assertEqual({f[2] for f in x.frames}, {0})
        self.assertEqual((self.h.relay.dead, self.h.relay.desync), ({2}, 0))
        self.assertEqual(len(self.lines.having("no sign of its console in 90 s")), 1)

    def test_two_consoles(self):
        self.start(("A", "B"), "B")
        self.on(sb.LS_NO_SHOW_S + 15)
        self.assertGreater(self.cons[0].run, 200)

    def test_one_still_booting_is_waited_for_and_plays(self):
        a, b, c = self.start(("A", "B", "C"), "C")
        for _ in range(15):
            c.ls.from_saturn(b"\0")                    # a byte from its console every 10 s
            self.on(10)
        self.assertEqual(self.h.relay.dead, set())
        self.assertEqual(len(self.lines.having("C has no first run 9")), 1)
        self.dead = []
        self.on(20)
        self.assertGreater(min(x.run for x in self.cons), 400)
        self.assertNotEqual({f[2] for f in self.cons[0].frames}, {0})
        self.assertEqual(self.h.relay.dead, set())

    def test_its_last_sign_of_life_starts_the_90_s(self):
        a, b, c = self.start(("A", "B", "C"), "C")
        self.on(60)
        c.ls.from_saturn(b"\0")
        self.on(sb.LS_NO_SHOW_S - 5)
        self.assertEqual(self.h.relay.dead, set())
        self.on(10)
        self.assertEqual(self.h.relay.dead, {2})

    def test_an_older_helper_is_judged_from_the_start(self):
        a, b, c = self.start(("A", "B", "C"), "C")
        send = c._send
        c._send = lambda t, body, p: None if t == sb.D_LS_IN else send(t, body, p)
        for _ in range(10):
            c.ls.from_saturn(b"\0")
            self.on(10)
        self.assertEqual(self.h.relay.dead, {2})
        self.assertGreater(self.cons[0].run, 100)

    def test_nobody_is_given_up_on_for_the_hosts_own_console(self):
        self.start(("A", "B", "C"), "A")
        self.on(sb.LS_NO_SHOW_S + 20)
        self.assertEqual(self.h.relay.dead, set())
        self.dead = []
        self.on(10)
        self.assertGreater(min(x.run for x in self.cons), 200)

    def test_nobody_is_given_up_on_while_no_game_has_run(self):
        self.start(("A", "B", "C"), "ABC")
        self.on(sb.LS_NO_SHOW_S + 20)
        self.assertEqual(self.h.relay.dead, set())

    def test_a_host_that_watches(self):
        self.start(("A", "B", "C"), "C", watch=("A",))
        self.on(sb.LS_NO_SHOW_S + 15)
        self.assertGreater(self.cons[1].run, 200)
        self.assertEqual(self.h.relay.dead, {self.ls[2].ls.src})

    def test_its_game_never_joins_in_the_middle_and_its_helper_keeps_no_bundles_for_it(self):
        a, b, c = self.start(("A", "B", "C"), "C")
        self.on(sb.LS_NO_SHOW_S + 60)
        self.assertLess(len(c.ls.feed.bundles), 20)
        self.dead = []
        self.on(20)
        self.assertLess(self.cons[2].run, 20)
        self.assertGreater(self.cons[0].run, 2000)
        self.assertEqual(self.h.relay.desync, 0)

    def test_a_word_before_the_first_run_is_not_taken_for_a_console_that_never_ran_at_a_stop(self):
        self.start(("A", "B"), "")
        self.on(5)
        self.assertEqual(self.h.bundles.runs, {})


class Stop(test_edge_checks.Game):
    """The host's stop is a frame ahead of everyone: who sends no more pads must not keep the others from it."""

    def ends_in(self, how, dead=(), secs=12.0):
        """Seconds until every session is over; the consoles that stay stop at the same frame."""
        ls = self.game(("A", "B", "C"))
        dead = [self.cons[i] for i in dead]
        self.play(6, skip=lambda i, c: c in dead)
        how(ls)
        stop, t = ls[0].ls.leaving.stop, self.clock()
        while any(l.ls.sid is not None for l in ls):
            self.assertLess(self.clock() - t, secs)
            for c in self.cons:
                if c not in dead:
                    c.tick()
            self.advance(0.05, dt=0.05)
            stop = stop or ls[0].ls.leaving.stop
        self.assertEqual({len(c.frames) for c in self.cons if c not in dead and not c.quiet}, {stop["frame"]})
        return self.clock() - t

    def test_a_console_that_never_ran(self):
        self.assertLess(self.ends_in(lambda ls: ls[0].rooms.our_start.switch(0), dead=(2,)), 3)

    def test_the_hosts_own_console_reset_itself_and_its_hook_sends_no_keepalive(self):
        def leave(ls):
            ls[0].ls._saturn_quiet = lambda now: False
            ls[0].ls.from_saturn(sb.ls_up(self.cons[0].run, 0x0F, lead=LEAVE))
            self.cons[0].quiet = True
        self.assertLess(self.ends_in(leave), sb.LS_LEAVE_GONE_S + 2.5)

    def test_every_console_there_is_waited_for_with_its_pads(self):
        self.assertLess(self.ends_in(lambda ls: ls[0].rooms.our_start.switch(0)), 3)
        self.assertNotEqual({f[1] for f in self.cons[0].frames[-40:]}, {0})
        self.assertFalse(self.lines.having("sends no more pads"))


class Words(unittest.TestCase):
    """The host takes last words only as far as they fit what it knows."""

    def host(self, hold=20):
        h = sb.EdgeSession(0, 3, 6, host=True, width=2)
        for r in range(60):
            h.own(r, 0)
        h.peer_have = {1: [30, 40, 25], 2: [30, 35, 40]}
        for f in range(hold + 1):
            h._put(1, f, 7)
        h._fill()
        return h

    def test_words_that_fit(self):
        h = self.host()
        self.assertEqual(h.leave(1, 42, 15, [9] * 28), 43)
        self.assertEqual((h.pads[1][20], h.pads[1][21], h.have[1] >= 42), (7, 9, True))   # a pad held already stays
        self.assertTrue(h.gone(1))
        n = len(h.sched)
        self.assertIsNone(h.leave(1, 42, 15, [9] * 28))             # the second copy
        self.assertEqual(len(h.sched), n)

    def test_a_second_copy_with_its_last_frame_at_the_horizon(self):
        h = self.host()
        last = h.horizon - 1
        self.assertEqual(h.leave(1, last, 15, [9] * (last - 14)), last + 1)
        self.assertIsNone(h.leave(1, last, 15, [9] * (last - 14)))

    def test_a_watching_source_is_not_dropped(self):
        h = sb.EdgeSession(0, 2, 6, host=True, width=2, nsrc=3)
        for r in range(60):
            h.own(r, 0)
        self.assertIsNone(h.leave(2, h.have[2], h.have[2] + 1, []))
        self.assertTrue(h.watching(2))

    def test_words_that_do_not_fit_change_nothing(self):
        for last, first, n, why in ((39, 15, 25, "under a frame another helper holds"), (42, 25, 18, "a hole"),
                                    (42, 15, 27, "a pad short"), (42, 15, 29, "a pad over"), (500, 15, 486, "no such frame"),
                                    (42, 0, 0, "no pads for frames the host lacks"), (-5, 0, 0, "before the first")):
            h = self.host()
            was = list(h.sched), h.have[1], len(h.pads[1])
            self.assertIsNone(h.leave(1, last, first, [9] * n), why)
            self.assertEqual((list(h.sched), h.have[1], len(h.pads[1])), was, why)
        h = self.host()
        for seat in (-1, 3, 200):
            self.assertIsNone(h.leave(seat, 42, 15, [9] * 28))


class Notice(test_edge_checks.Game):
    def test_a_cut_or_padded_notice_is_the_old_one(self):
        ls = self.game(("A", "B"))
        self.play(6)
        h, b = ls[0].ls, ls[1].ls
        tail = b._last_words()
        head = struct.pack(">IB", h.sid, 0)
        sched = list(h.edge.sched)
        for t in (b"", tail[:8], tail[:-1], tail + b"\0", tail[:8] + b"\xff" + tail[9:]):
            h.leaving.seat_leaves(1, head + t)
            self.assertEqual(h.edge.sched, sched)
        h.leaving.seat_leaves(1, head + tail)
        self.assertEqual(len(h.edge.sched), len(sched) + 1)

    def test_a_seat_is_only_its_own_peers_to_give_up(self):
        ls = self.game(("A", "B", "C"))
        self.play(6)
        h, b, c = ls[0].ls, ls[1], ls[2]
        body = struct.pack(">IB", h.sid, 0) + b.ls._last_words()
        c._send(sb.D_LS_END, body, [p for p in c.peers.values() if p.name == "A"][0])
        self.advance(0.05, dt=0.05)
        self.assertFalse(h.edge.gone(1))

    def test_every_seats_end_line_has_its_own_delay(self):
        ls = self.game(("A", "B"))
        self.play(6)
        h = ls[0].ls.edge
        for l in ls:
            l.ls.per_player.own, l.ls.edge.floor = None, 0
        h.schedule(0, 1, 11)
        self.play(3)
        self.assertRegex(ls[0].ls.session_log.summary(), r"^frame \d{3}, delay %d; our Saturn" % h.delay_at(h.horizon, 0))
        self.assertRegex(ls[1].ls.session_log.summary(), r"^frame \d{3}, delay %d; our Saturn" % h.delay_at(h.horizon, 1))


if __name__ == "__main__":
    unittest.main()
