#!/usr/bin/env python3
"""Per player with a broken link between two guests: the host passes their pads on.
/usr/bin/python3 -m unittest -v test_edge_via"""

import unittest

import per_player_sim as pp
import test_edge_checks

sb = pp.sb


def between(a, b, when):
    return lambda t, x, y: (x, y) == (a, b) and when(t - 1000.5)


class Broken(unittest.TestCase):
    """Whole games; helpers 1 and 2 are the guests (0 is the host)."""

    def play(self, cut, secs=40, n=3, **kw):
        s = pp.Sim(n=n, cut=cut, shape=[("run", secs * 60, 60.0)], **kw)
        s.play(limit=secs + 20)
        self.assertEqual([c.run for c in s.cons], [secs * 60] * n)
        self.assertTrue(s.same()[1])
        return s

    def waited(self, s, a, b=1e9):
        return max(sum(w for t, w, _ in c.waits if a <= t - s.t0 < b) for c in s.cons)

    def test_the_game_goes_on_and_only_the_two_seats_delays_cover_the_way_round(self):
        s = self.play(between(1, 2, lambda t: t > 12), net=0.040)
        before = [d for t, d in s.delays if t < s.t0 + 12][-1]
        end = s.delays[-1][1]
        self.assertEqual(end[0], before[0])
        for x in (1, 2):
            self.assertIn(end[x] - before[x], (2, 3, 4, 5))
        self.assertLess(self.waited(s, 12, 25), 1.0)
        self.assertLess(self.waited(s, 25), 0.05)

    def test_the_way_round_is_in_the_delays_at_once(self):
        """Not only some 10 s later, when the delays rise without it too."""
        s = self.play(between(1, 2, lambda t: t > 12), secs=20, net=0.060)
        before = [d for t, d in s.delays if t < s.t0 + 12][-1]
        soon = [d for t, d in s.delays if t < s.t0 + 16][-1]
        self.assertEqual(soon[0], before[0])
        for x in (1, 2):
            self.assertIn(soon[x] - before[x], (4, 5, 6), (before, soon))

    def test_from_the_first_frame_with_loss_and_between_more_than_two(self):
        self.assertLess(self.waited(self.play(between(1, 2, lambda t: True)), 12), 0.1)
        self.play(between(1, 2, lambda t: t > 10), loss=0.03)
        s = self.play(lambda t, a, b: a > 0 and t > 1010.5, n=4)     # nobody but the host has a link left
        self.assertLess(self.waited(s, 25), 0.1)

    def test_to_a_watcher_too_whose_way_is_nobodys_delay(self):
        s = self.play(between(1, 2, lambda t: t > 10), watch=1, net=0.040)
        self.assertTrue(s.ls[0].per_player.via.raised)
        self.assertEqual([d for t, d in s.delays if t > s.t0 + 10], [])

    def test_a_whole_link_is_passed_nothing(self):
        s = self.play(lambda t, a, b: False, secs=15, loss=0.02)
        v = s.ls[0].per_player.via
        self.assertEqual((v.via, v.tries, v.raised), ({}, {}, {}))

    def test_a_moment_without_it_raises_no_delay(self):
        s = self.play(between(1, 2, lambda t: 10 < t < 10.6))
        v = s.ls[0].per_player.via
        self.assertTrue(v.tries)
        self.assertEqual((v.via, v.raised), ({}, {}))
        self.assertEqual([d for t, d in s.delays if t > s.t0 + 10], [])

    def test_a_link_that_comes_and_goes_moves_each_delay_once(self):
        for gap, every in ((3, 15), (2, 4)):
            s = self.play(between(1, 2, lambda t: t > 10 and t % every < gap), secs=120)
            late = [d for t, d in s.delays if t > s.t0 + 10]
            self.assertLessEqual(len(late), 2, late)
            self.assertLess(self.waited(s, 40), 1.0)

    def test_it_is_tried_again_only_while_both_say_they_are_linked(self):
        starts = []
        look = sb.EdgeVia.look

        def counted(v, e, now, *a):
            had = dict(v.via)
            out = look(v, e, now, *a)
            starts.extend(k for k in v.via if k not in had)
            return out
        sb.EdgeVia.look = counted
        self.addCleanup(setattr, sb.EdgeVia, "look", look)
        self.play(between(1, 2, lambda t: 5 < t < 80), secs=120)
        self.assertLessEqual(len(starts), 8)                        # each way: at first, after 1 s, 8 s ...
        self.assertGreaterEqual(len(starts), 4)

    def test_it_ends_once_the_link_is_back(self):
        s = self.play(between(1, 2, lambda t: 10 < t < 40), secs=150, net=0.040)
        self.assertEqual(s.ls[0].per_player.via.via, {})
        self.assertGreater(s.t, max(s.ls[0].per_player.via.raised.values()))
        before = [d for t, d in s.delays if t < s.t0 + 10][-1]
        self.assertLessEqual(max(a - b for a, b in zip(s.delays[-1][1], before)), 1)    # as far as a delay comes down

    def test_a_long_break_piles_up_no_pads(self):
        s = self.play(between(1, 2, lambda t: t > 5), secs=60)
        for ls in s.ls:
            self.assertLess(max(len(p) for p in ls.edge.pads), sb.LS_KEEP + 100)


class Taken(unittest.TestCase):
    """What a guest takes, and what a helper can make the host send."""

    def guest(self, **kw):
        e = sb.EdgeSession(2, 3, 2, width=2, **kw)
        return e

    def body(self, e, seat, relay, horizon=0):
        return sb.edge_pack(dict(seat=seat, first=0, pads=[], have=[-1] * e.nsrc, horizon=horizon, budget=None,
                                 nsched=len(e.sched), s0=0, sched=[], relay=relay), 2)

    def test_a_living_seats_pads_only_from_the_host(self):
        e = self.guest()
        e.receive(self.body(e, 1, [(0, 0, [7, 7])]), 0.0)
        self.assertEqual(e.have[0], -1)
        e.receive(self.body(e, 0, [(1, 0, [7, 7]), (2, 0, [9, 9])]), 0.0)
        self.assertEqual(e.have[1], 1)
        self.assertNotIn(0, e.pads[2])                              # never our own seat's

    def test_none_too_far_ahead_and_a_pad_we_hold_stays(self):
        e = self.guest()
        e.receive(self.body(e, 0, [(1, sb.EDGE_FAR - 1, [5, 5])]), 0.0)
        self.assertEqual(sorted(e.pads[1]), [sb.EDGE_FAR - 1])
        e._put(1, 0, 3)
        e.receive(self.body(e, 0, [(1, 0, [5])]), 0.0)
        self.assertEqual(e.pads[1][0], 3)

    def test_a_dropped_seats_pads_end_at_its_drop(self):
        e = self.guest()
        e.sched.append((1, 1, sb.EDGE_DROP))
        e.receive(self.body(e, 0, [(1, 0, [5, 5, 5])]), 0.0)
        self.assertEqual(sorted(e.pads[1]), [0])

    def host(self):
        """The host holds 500 of seat 1's pads; seat 2 has said it holds none of them, for a second."""
        e, v = sb.EdgeSession(0, 3, 2, host=True, width=2), sb.EdgeVia()
        e.horizon = 1000
        for f in range(500):
            e._put(1, f, f & 0xFF)
        e._fill()
        e.peer_have[2] = [-1, -1, -1]
        for t in range(20):
            e.words.add(2)
            v.look(e, t / 10.0)
        return e, v

    def test_no_more_than_64_pads_at_once_and_none_twice_within_a_resend(self):
        e, v = self.host()
        (s, first, pads), = v.passed(e, 2, 2.0)
        self.assertEqual((s, first, len(pads)), (1, 0, sb.EDGE_VIA_PADS))
        self.assertEqual(v.passed(e, 2, 2.0), [])
        self.assertEqual(len(v.passed(e, 2, 2.01 + sb.LS_RESEND_S)), 1)
        self.assertEqual(v.passed(e, 1, 9.0), [])                   # nobody else

    def test_a_helper_that_says_it_holds_nothing_makes_the_host_send_a_bounded_number(self):
        e, v = self.host()
        e.horizon, n = 20000, 0
        for k in range(10000):                                      # 10 s: a new pad to pass on every ms, and no word
            e._put(1, e.have[1] + 1, 0)                             # of any having come
            e._fill()
            e.peer_have[2] = [-1, e.have[1] - 5, -1]
            n += bool(v.passed(e, 2, 2.0 + k / 1000.0, True))
        self.assertLessEqual(n, 10 * sb.LS_BUNDLE_FPS + sb.LS_BUNDLE_BURST)
        self.assertGreater(n, 10 * sb.LS_BUNDLE_FPS - 2)

    def test_passes_with_nothing_to_pass_on_cost_nothing(self):
        e, v = self.host()
        e.peer_have[2] = [-1, 499, -1]
        for k in range(1000):
            self.assertEqual(v.passed(e, 2, 2.0 + k / 1000.0, True), [])
        for k in range(20):                                         # then a pad every ms: none has to wait
            e._put(1, e.have[1] + 1, 0)
            e._fill()
            self.assertTrue(v.passed(e, 2, 3.0 + k / 1000.0, True), k)

    def test_the_way_to_a_dropped_seat_is_nobodys_delay(self):
        e, v = self.host()
        for t in range(9):
            v.way(t / 10.0, 2, 0.080)
        v.raised[2, 1] = 1e18
        self.assertEqual(v.extra(e, 1, 3.0), 0.040)
        self.assertEqual(v.extra(e, 2, 3.0), 0.0)
        e.sched.append((0, 2, sb.EDGE_DROP))
        self.assertEqual(v.extra(e, 1, 3.0), 0.0)

    def test_an_older_helper_is_passed_nothing(self):
        e, v = sb.EdgeSession(0, 3, 2, host=True, width=2), sb.EdgeVia()
        e.horizon = 100
        e._put(1, 0, 1)
        e._fill()
        e.peer_have[2] = [-1, -1, -1]
        for t in range(30):
            e.words.add(2)
            v.look(e, t / 10.0, takes=lambda p: False)
        self.assertEqual(v.via, {})


class Helpers(test_edge_checks.Game):
    """Real helpers in a room."""

    def cut(self, ls, *names):
        """The links between every two of `names` carry nothing from now on."""
        for l in ls:
            if l.name in names:
                no = {p.addr for p in l.peers.values() if p.name in names}
                l._sendto = (lambda s, no: lambda data, addr: None if addr in no else s(data, addr))(l._sendto, no)

    def test_it_is_announced_and_the_game_goes_on(self):
        ls = self.game(("A", "B", "C"))
        for l in ls:
            self.assertTrue(all(p.xflags & sb.X_VIA for p in l.peers.values()))
        self.play(10)
        self.cut(ls, "B", "C")
        was = [c.run for c in self.cons]
        self.play(40)
        for c, r in zip(self.cons, was):
            self.assertGreater(c.run, r + 1500)
        k = min(len(c.frames) for c in self.cons)
        self.assertEqual(self.cons[1].frames[:k], self.cons[0].frames[:k])
        self.assertEqual(self.cons[2].frames[:k], self.cons[0].frames[:k])
        self.assertEqual((ls[0].ls.relay.desync, ls[0].ls.relay.unchecked()), (0, {}))
        self.assertEqual(len(self.lines.having("we pass them on")), 2)

    def same(self, *cons):
        k = min(len(c.frames) for c in cons)
        self.assertGreater(k, 600)
        for c in cons:
            self.assertEqual(c.frames[:k], cons[0].frames[:k])
        return cons[0].frames[:k]

    def test_guests_who_were_never_linked_start_and_play(self):
        ls = self.room(("A", "B", "C"))
        self.cut(ls, "B", "C")
        self.advance(sb.LOSS_S + 2)
        a = ls[0]
        self.assertIsNone(a.rooms.who_plays.apart([l.hid for l in ls], a.hid))
        self.assertFalse(a.peers[ls[1].hid].members & {ls[2].hid})
        self.assertEqual(a.rooms.host_start.press()[0], 0)
        self.advance(sb.START_COUNT_S + 1.0)
        for l in ls:
            l.set_local(game=test_edge_checks.BM, where=sb.W_SWITCHBOARD)
        self.advance(2.0)
        self.cons = []
        for l in ls:
            self.assertTrue(l.ls.boot.go(test_edge_checks.BM), l.name)
            self.cons.append(test_edge_checks.Console(l, l.ls.src, l.ls.seats))
        self.play(30)
        self.same(*self.cons)
        self.assertEqual(a.ls.relay.desync, 0)

    def older(self, ls, *names):
        for l in ls:
            if l.name in names:
                l.xcaps &= ~sb.X_VIA
                l.ls.leaving.cut_home = lambda *a: None                                # nor does it leave by itself once it was dropped
        self.advance(1.5)

    def test_with_an_older_helper_the_later_seat_goes_after_3_s_and_the_others_play_on(self):
        for old in ("B", "C", "BC"):
            ls = self.game(("A", "B", "C"))
            self.older(ls, *old)
            self.play(10)
            self.cut(ls, "B", "C")
            self.play(2.5)
            self.assertFalse(ls[0].ls.edge.gone(2), old)
            self.play(2.5)
            self.assertTrue(ls[0].ls.edge.gone(2), old)
            self.assertIn("C is out: no link to B, and %s's DreamPi or PC is too old to play without one" % old[-1],
                          ls[0].news.last[1].replace("and B's", "and C's") if old == "BC" else ls[0].news.last[1])
            self.assertEqual(ls[1].news.now()[1], "C is out: no link to B")
            run = self.cons[0].run
            self.play(20)
            self.assertGreater(self.cons[0].run, run + 700)
            self.assertEqual({row[2] for row in self.same(self.cons[0], self.cons[1])[-300:]}, {0})
            self.assertEqual((ls[2].ls.sid, self.cons[2].reset_at is not None), (None, True))     # back in the room
            self.assertEqual(ls[0].ls.relay.desync, 0)
            self.assertEqual(len(self.lines.having("goes back to the room, an idle pad")), 1)
            self.tearDown()
            self.setUp()

    def test_the_later_seat_is_the_one_whose_port_is_later(self):
        ls = self.game(("A", "B", "C"))
        self.older(ls, "B")
        self.play(6)
        self.assertEqual(ls[0].rooms.seat(ls[1].hid, 2)[0], 0)                  # B and C swap ports
        self.play(6)
        self.cut(ls, "B", "C")
        self.play(6)
        self.assertEqual([ls[0].ls.edge.gone(s) for s in range(3)], [False, True, False])

    def test_an_older_watcher_waits_alone(self):
        ls = self.game(("A", "B", "C"), watch=("C",))
        self.older(ls, "C")
        self.play(6)
        self.cut(ls, "B", "C")
        run = self.cons[0].run
        self.play(20)
        self.assertGreater(self.cons[0].run, run + 700)
        self.assertFalse(ls[0].ls.edge.gone(1))
        self.assertEqual(self.lines.having("goes back to the room"), [])

    def test_the_short_line_fits_the_rooms_news_with_the_longest_names(self):
        ls = self.game(("A", "B", "C"))
        ls[0].ls._src_name = lambda s: "N" * 12
        ls[0].ls.per_player._no_link(1, 2)
        self.assertEqual(ls[0].rooms.room().news[1], "N" * 12 + " is an idle pad now")


if __name__ == "__main__":
    unittest.main()
