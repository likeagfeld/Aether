#!/usr/bin/env python3
"""Per player with watchers: how much one datagram holds, and a watcher that lags holds nobody up.
/usr/bin/python3 -m unittest -v test_edge_watch"""

import unittest

import test_edge_checks

sb = test_edge_checks.sb
MTU = 1472 - 32             # of a datagram's payload, less the link's own header and tag


class Mesh:
    """n helpers, the last `watch` of them watching (sources too); a console runs once it has its run's bundle. A
    datagram takes 20 ms, over 2,048 bytes it is lost, as recvfrom cuts it, and lost(a, b, t) says which else are."""

    def __init__(self, n, watch=1, width=2, delay=12, lost=lambda a, b, t: False, old=()):
        self.n, self.watch, self.lost, self.old, self.width = n, watch, lost, old, width
        self.e = [sb.EdgeSession(s, n - watch, delay, host=s == 0, width=width, nsrc=n) for s in range(n)]
        self.run, self.rows, self.t, self.air = [0] * n, [[] for _ in range(n)], 0.0, []
        self.most, self.sent = 0, [0] * n

    def go(self, secs):
        end = self.t + secs
        while self.t < end:
            self.t += 1 / 60.0
            for x in [x for x in self.air if x[0] <= self.t]:
                self.air.remove(x)
                self.e[x[2]].receive(x[3], self.t)
            for s, e in enumerate(self.e):
                if len(self.rows[s]) > self.run[s] or self.run[s] == 0:
                    e.own(self.run[s], (self.run[s] * 37 + s * 11 + 1) & ((1 << 8 * min(self.width, 4)) - 1))
                    self.run[s] += 1
                own = e.laggards(self.t) if hasattr(e, "laggards") and s not in self.old else []
                d = e.send(self.t)
                for to, body in own + ([(x, d) for x in range(self.n) if x != s] if d is not None else []):
                    self.most, self.sent[to] = max(self.most, len(body)), self.sent[to] + len(body)
                    if len(body) + 4 + 32 <= 2048 and not self.lost(s, to, self.t):
                        self.air.append((self.t + 0.020, len(self.air), to, body))
                self.rows[s] += [row for _, row in e.release()]
        return self

    def same(self, *who):
        k = min(len(self.rows[s]) for s in who)
        return all(self.rows[s][:k] == self.rows[who[0]][:k] for s in who)


class Size(unittest.TestCase):
    def test_a_watcher_out_of_touch_makes_no_datagram_too_long(self):
        for n, width in ((3, 12), (3, 4), (6, 2), (11, 1)):
            for away in (1.0, 2.9, 4.0):
                m = Mesh(n, width=width, lost=lambda a, b, t: n - 1 in (a, b) and 5 < t < 5 + away).go(14)
                self.assertLessEqual(m.most, sb.EDGE_BODY, (n, width, away))
                self.assertGreater(min(m.run[:-1]), 800, (n, width, away))
                self.assertGreater(len(m.rows[-1]), 780, (n, width, away))          # and its helper has caught up
                self.assertTrue(m.same(*range(n)))

    def test_with_its_tail_it_is_not_split_on_the_way(self):
        self.assertLessEqual(4 + sb.EDGE_BODY + 6 + 255, MTU)

    def test_players_who_lack_much_get_it_in_parts(self):
        """Both ways cut for less than a drop takes, the schedule and a dropped seat's pads in it too."""
        m = Mesh(3, watch=0, width=12, delay=60)
        m.go(3)
        for f in range(200, 330):
            m.e[0].schedule(f, 1, 60 - f % 2)
        m.lost = lambda a, b, t: t < 5.5
        m.go(2.5)
        m.lost = lambda a, b, t: False
        run = min(m.run)
        m.go(4)
        self.assertLessEqual(m.most, sb.EDGE_BODY)
        self.assertGreater(min(m.run), run + 200)
        self.assertTrue(m.same(0, 1, 2))

    def test_a_dropped_seats_and_passed_on_pads_fit_too(self):
        for width in (1, 2, 12):
            e = sb.EdgeSession(0, 8, 12, host=True, width=width)
            for r in range(300):
                e.own(r, r & 0xFF)
            for f in range(250):
                e._put(1, f, 5)
            e._fill()
            e.peer_have[2], e.heard[2] = [290, -1] + [290] * 6, 0.0
            e.drop(1)
            m = sb.edge_unpack(e.send(0.1), 8, width)
            self.assertEqual((m["relay"][0][:2], len(m["pads"]) > 0), ((1, 0), True))
            self.assertLessEqual(len(e.send(0.2) or b""), sb.EDGE_BODY)
            self.assertLessEqual(len(sb.edge_pack(e._message([2]), width)), sb.EDGE_BODY, width)
            body = e.send_via(0.2, [(s, 0, [1] * 64) for s in range(3, 8)])
            self.assertLessEqual(len(body), sb.EDGE_BODY, width)
            self.assertGreater(len(body), min(sb.EDGE_BODY - 6 - 2 * width, 300), width)

    def test_a_leavers_last_words_fit_too(self):
        m = Mesh(3, width=12, lost=lambda a, b, t: 2 in (a, b) and t > 2).go(8)
        last, first, pads = m.e[1].last_words()
        self.assertLessEqual(len(pads) * 12, sb.EDGE_BODY)
        self.assertEqual((first + len(pads) - 1, None in pads), (last, False))
        self.assertIsNotNone(m.e[0].leave(1, last, first, pads))


class Lags(unittest.TestCase):
    """A watcher whose link works in one direction only: it is heard and hears nobody."""

    def deaf(self, n, frm=5.0, to=1e9, **kw):
        return Mesh(n, lost=lambda a, b, t: b == n - 1 and frm < t < to, **kw)

    def test_the_players_play_on(self):
        for n, width in ((3, 12), (4, 4), (7, 2), (7, 1)):
            m = self.deaf(n, width=width).go(30)
            self.assertGreater(min(m.run[:-1]), 30 * 60 - 60, (n, width))
            self.assertTrue(m.same(*range(n - 1)))

    def test_it_gets_what_it_lacks_once_it_hears_again(self):
        for old in ((), (3,)):                                          # a helper from before this one watches
            m = self.deaf(4, to=17.0, old=old).go(30)
            self.assertGreater(len(m.rows[3]), 30 * 60 - 60, old)
            self.assertTrue(m.same(0, 1, 2, 3))

    def test_its_own_datagrams_are_few_and_end(self):
        m = self.deaf(4).go(20)
        n = m.sent[3]
        m.go(10)
        self.assertLess((m.sent[3] - n) / 10, 3 * (20 * sb.EDGE_BODY + 60 * 120))
        self.assertTrue(m.e[0].too_far(3))
        m.go(20)
        for e in m.e[:3]:
            self.assertLess(max(len(p) for p in e.pads), sb.EDGE_WATCH_FAR + sb.LS_KEEP + 100)

    def host(self):
        """2,000 frames in: seat 1 has all but the last few, the watcher (2) has said 1,900 and nothing since."""
        e = sb.EdgeSession(0, 2, 6, host=True, width=2, nsrc=3)
        for f in range(1, 201):
            e.sched.append((f, 1, 6 + f % 2))
        for r in range(2000):
            e.own(r, r & 0xFF)
        e.next_rel = 1990
        e.peer_have, e.peer_nsched = {1: [1995, 1995, 1995], 2: [1900, 1900, 1900]}, {1: 201, 2: 100}
        e.heard = {1: 0.0, 2: 0.0}
        return e

    def test_only_a_watcher_is_ever_too_far(self):
        e = self.host()
        e.peer_have = {1: [100] * 3, 2: [100] * 3}
        self.assertEqual([e.too_far(1), e.too_far(2)], [False, True])

    def test_the_common_datagram_starts_where_the_players_need_it(self):
        m = sb.edge_unpack(self.host().send(0.1), 3, 2)
        self.assertEqual((m["first"], m["s0"]), (1996, 201))
        e = self.host()
        e.peer_have[2] = [1995] * 3                                     # it has the pads, and lacks the schedule
        m = sb.edge_unpack(e.send(0.1), 3, 2)
        self.assertEqual((m["first"], m["s0"]), (1996, 201))
        self.assertEqual([s for s, _ in e.laggards(0.1)], [2])

    def test_its_own_come_20_times_a_second_until_it_is_too_far(self):
        e = self.host()
        got = [d for k in range(1000) for d in e.laggards(k / 1000.0)]
        self.assertTrue(18 <= len(got) <= 21, len(got))
        m = sb.edge_unpack(got[0][1], 3, 2)
        self.assertEqual((got[0][0], m["first"], m["s0"]), (2, 1901, 100))
        e.peer_have[2] = [100] * 3
        self.assertEqual(e.laggards(2.0), [])

    def test_a_short_gap_needs_no_datagram_of_its_own(self):
        m = Mesh(4, lost=lambda a, b, t: b == 3 and 5 < t < 5.3).go(8)
        self.assertEqual([e.apart for e in m.e], [{}] * 4)


class Room(test_edge_checks.Game):
    def test_after_a_gap_it_catches_up(self):
        ls = self.game(("A", "B", "W"), watch=("W",))
        self.play(6)
        w = ls[2].ls
        real, w.per_player.on_pads = w.per_player.on_pads, lambda p, body: None
        self.play(10)
        self.assertGreater(ls[0].ls.edge.next_rel - w.edge.next_rel, 300)
        w.per_player.on_pads = real
        self.play(4)
        self.assertLess(ls[0].ls.edge.next_rel - w.edge.next_rel, 20)

    def test_it_goes_back_to_the_room_and_everyone_is_told(self):
        ls = self.game(("A", "B", "W"), watch=("W",))
        self.play(6)
        w = ls[2]
        w.ls.per_player.on_pads = lambda p, body: None                            # nothing of the game reaches it
        run = self.cons[0].run
        self.play(15)
        self.assertIsNotNone(w.ls.sid)
        self.play(25)
        self.assertGreater(min(c.run for c in self.cons[:2]), run + 1500)       # 40 runs a second here
        self.assertIsNone(w.ls.sid)                                     # back in the room
        self.assertIn("W stopped watching: its link does not keep up", ls[0].rooms.news[1] + str(self.lines.msgs))
        self.assertEqual(len(self.lines.having("frames behind the game: it goes back")), 1)
        self.assertEqual((ls[0].ls.relay.desync, ls[0].ls.edge.gone(1)), (0, False))


if __name__ == "__main__":
    unittest.main()
