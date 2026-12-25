#!/usr/bin/env python3
"""Per player: how much one D_LS_EDGE holds when a watcher, or a player, lacks many pads.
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
                self.assertGreater(min(m.run[:-1]), 700, (n, width, away))
                self.assertGreater(len(m.rows[-1]), 700, (n, width, away))          # and its helper has caught up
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


if __name__ == "__main__":
    unittest.main()
