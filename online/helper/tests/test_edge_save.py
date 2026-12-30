#!/usr/bin/env python3
"""Per player: datagrams of the host's save are lost on the way to one console. It still gets the whole save, takes its
START and plays, beside a host or a seat whose helper has not learned this.
/usr/bin/python3 -m unittest -v test_edge_save"""

import unittest

import test_edge_checks

sb = test_edge_checks.sb
BM = test_edge_checks.BM
SAVE = bytes(range(256)) * 9                # 2,304 bytes: five datagrams
ONE, SHORT, LONG = "one", 0.02, 8.0         # one datagram, once; all of them for this many seconds


def old_host(l):
    """A host's helper that takes a console's first D_LS_EDGE for the answer to its START."""
    real = l.ls.per_player.on_pads

    def on_edge(p, body):
        if l.ls.host and l.ls.edge is not None and body[:4] == l.ls.sid.to_bytes(4, "big"):
            l.ls.acked.add(p.hid)
        real(p, body)
    l.ls.per_player.on_pads = on_edge


def old_seat(l):
    """A seat's helper that sends D_LS_EDGE while it still waits for the save."""
    real = l.ls.per_player.tick

    def tick(now):
        sid, buf, l.ls.shared_save.buf = l.ls.sid, l.ls.shared_save.buf, None
        real(now)
        if l.ls.sid == sid:
            l.ls.shared_save.buf = buf
    l.ls.per_player.tick = tick


class Lost(test_edge_checks.Game):
    def start(self, names, loss, watch=(), old=None):
        """The last of the names loses the save's datagrams. Every Saturn says GO once its helper offers the START."""
        ls = self.room(names, watch)
        a, last = ls[0], ls[-1]
        for l, make in (old or {}).items():
            make(next(x for x in ls if x.name == l))
        a.my_save, a.my_save_game = SAVE, BM
        real, self.lost, self.sent = a._send, [], []

        def send(dtype, body, p):
            if dtype == sb.D_LS_SAVE:
                self.sent.append(self.clock())
                if p.name == last.name:
                    first = self.lost[0] if self.lost else self.clock()
                    if not self.lost if loss == ONE else self.clock() - first <= loss:
                        self.lost.append(self.clock())
                        return
            real(dtype, body, p)
        a._send = send
        self.assertEqual(a.rooms.host_start.press()[0], 0)
        self.advance(sb.START_COUNT_S + 1.0)
        for l in ls:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD)
        self.cons = []
        went = set()
        for _ in range(int(((0 if loss == ONE else loss) + 10.0) / 0.05)):
            for l in ls:
                if l.name not in went and l.ls.boot.pending and not l.ls.shared_save.waiting:
                    self.assertTrue(l.ls.boot.go(BM), l.name)
                    went.add(l.name)
                    self.cons.append(test_edge_checks.Console(l, l.ls.src, l.ls.seats))
            self.play(0.05)
        self.assertTrue(self.lost)
        self.assertEqual(went, set(names), "each console's helper offered it the START")
        return ls

    def one_game(self, ls):
        """All play the same game from its first frame, nobody was given up on, and the host sends the save no more."""
        for l in ls:
            self.assertEqual(l.ls.shared_save.data, SAVE, l.name)
        k = min(len(c.frames) for c in self.cons)
        self.assertGreater(k, 120)
        for c in self.cons:
            self.assertEqual(c.frames[:k], self.cons[0].frames[:k], c.l.name)
        a = ls[0].ls
        self.assertEqual([e for e in a.edge.sched if e[2] == sb.EDGE_DROP], [])
        self.assertEqual((a.relay.dead, a.relay.desync), (set(), 0))
        self.assertLess(self.sent[-1], self.clock() - 3.0)

    def each(self, loss, old=None):
        for names, watch in ((("A", "B"), ()), (("A", "B", "C"), ()), (("A", "B", "W"), ("W",))):
            with self.subTest(names=names):
                self.one_game(self.start(names, loss, watch, {names[i]: f for i, f in (old or {}).items()}))
            self.tearDown()
            self.setUp()

    def test_one_datagram_lost_once(self):
        self.each(ONE)

    def test_lost_for_20_ms(self):
        self.each(SHORT)

    def test_lost_for_8_s(self):
        self.each(LONG)

    def test_beside_a_host_without_the_fix(self):
        for loss in (ONE, SHORT, LONG):
            self.each(loss, {0: old_host})

    def test_a_seat_without_the_fix(self):
        for loss in (ONE, SHORT, LONG):
            self.each(loss, {-1: old_seat})

    def test_a_seat_that_waits_for_the_save_says_nothing_to_the_others(self):
        ls = self.room(("A", "B", "C"))
        a, c = ls[0], ls[-1]
        a.my_save, a.my_save_game = SAVE, BM
        real, said, send = a._send, [], c._send
        a._send = lambda d, body, p: None if d == sb.D_LS_SAVE and p.name == "C" else real(d, body, p)
        c._send = lambda d, body, p: (said.append(d), send(d, body, p))[1]
        a.rooms.host_start.press()
        self.advance(sb.START_COUNT_S + 1.0)
        for l in ls:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD)
        self.advance(4.0, dt=0.05)
        self.assertTrue(c.ls.shared_save.waiting)
        self.assertNotIn(sb.D_LS_EDGE, said)


if __name__ == "__main__":
    unittest.main()
