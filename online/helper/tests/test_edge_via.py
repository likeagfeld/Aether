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

    def test_from_the_first_frame_with_loss_and_between_more_than_two(self):
        self.assertLess(self.waited(self.play(between(1, 2, lambda t: True)), 12), 0.1)
        self.play(between(1, 2, lambda t: t > 10), loss=0.03)
        s = self.play(lambda t, a, b: a > 0 and t > 1010.5, n=4)     # nobody but the host has a link left
        self.assertLess(self.waited(s, 25), 0.1)

    def test_to_a_watcher_too_whose_way_is_nobodys_delay(self):
        s = self.play(between(1, 2, lambda t: t > 10), watch=1, net=0.040)
        self.assertTrue(s.ls[0].edge_via.raised)
        self.assertEqual([d for t, d in s.delays if t > s.t0 + 10], [])

    def test_a_whole_link_is_passed_nothing(self):
        s = self.play(lambda t, a, b: False, secs=15, loss=0.02)
        v = s.ls[0].edge_via
        self.assertEqual((v.via, v.tries, v.raised), ({}, {}, {}))

    def test_a_moment_without_it_raises_no_delay(self):
        s = self.play(between(1, 2, lambda t: 10 < t < 10.6))
        v = s.ls[0].edge_via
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
        self.assertEqual(s.ls[0].edge_via.via, {})
        self.assertGreater(s.t, max(s.ls[0].edge_via.raised.values()))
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
                l._send = (lambda s, me: lambda t, body, p: None if p.name in names and p.name != me else s(t, body, p))(
                    l._send, l.name)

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


if __name__ == "__main__":
    unittest.main()
