#!/usr/bin/env python3
"""The host's room does not reach a guest for a long time while all else of the host's does: the guest stays, in a start and in
a running game. It leaves, as ever, once the host is silent altogether or holds the room no more.
/usr/bin/python3 -m unittest -v test_room_lost"""

import unittest

import test_edge_checks

sb = test_edge_checks.sb
BM = test_edge_checks.BM


class Lost(test_edge_checks.Game):
    def cut(self, a, b, kinds=(sb.D_ROOM,)):
        """These datagrams from a do not reach b any more, until this is undone: the callable."""
        real, self.lost = a._send, 0

        def send(dtype, body, p):
            if dtype in kinds and p.hid == b.hid:
                self.lost += 1
            else:
                real(dtype, body, p)
        a._send = send
        return lambda: setattr(a, "_send", real)

    def one_game(self, ls):
        k = min(len(c.frames) for c in self.cons)
        for c in self.cons:
            self.assertEqual(c.frames[:k], self.cons[0].frames[:k])
            self.assertIsNotNone(c.l.ls.sid, c.l.name)
        self.assertEqual(ls[0].ls.relay.desync, 0)
        return k

    def held(self, ls):
        """Every member still sees the first one's room."""
        for l in ls:
            self.assertEqual((l.rooms.room() or l).__dict__.get("host"), ls[0].hid, l.name)

    def test_a_running_game_goes_on(self):
        for names, watch, mode in ((("A", "B"), (), None), (("A", "B"), (), sb.DM_ADAPTIVE), (("A", "B", "C"), (), None),
                                   (("A", "B", "W"), ("W",), None)):
            with self.subTest(names=names, mode=mode):
                ls = self.game(names, watch, mode)
                self.play(3)
                back = self.cut(ls[0], ls[-1])
                self.play(4 * sb.ROOM_LOST_S)
                self.assertGreater(self.lost, 15)
                self.held(ls)
                self.assertGreater(self.one_game(ls), 600)
                back()
                self.play(sb.ROOM_S + 0.5)          # and the next room is taken as if nothing had been
                self.held(ls)
                self.assertEqual(ls[-1].rooms.room().phase, sb.PH_PLAYING)
                self.assertLess(self.clock() - ls[-1].rooms.room().heard, sb.ROOM_S + 0.5)
            self.tearDown()
            self.setUp()

    def test_a_room_asked_for_is_sent_at_once(self):
        a, b = self.in_game()
        real = a.rooms.messages.send
        a.rooms.messages.send = lambda r, to=None: real(r, to) if to else None     # none by itself
        t0 = self.clock()
        self.play(sb.ROOM_LOST_S + 1.0)
        self.assertLess(self.clock() - b.rooms.room().heard, sb.ROOM_ASK_S + sb.ROOM_S)
        self.assertGreater(b.rooms.room().heard, t0 + sb.ROOM_ASK_S - sb.ROOM_S)
        self.held((a, b))

    def started(self, names):
        ls = self.room(names)
        self.assertEqual(ls[0].rooms.host_start.press()[0], 0)
        self.until(lambda: all(l.rooms.our_start.current for l in ls), 10, "every helper has the start", dt=0.05)
        return ls

    def test_a_start_goes_on_and_its_game_too(self):
        """The guest's room says "loading" all the time, past the time a start lapses in."""
        real = sb.START_EXPIRE_S
        self.addCleanup(setattr, sb, "START_EXPIRE_S", real)
        sb.START_EXPIRE_S = 40.0
        for names in (("A", "B"), ("A", "B", "C")):
            ls = self.started(names)
            b = ls[-1]
            self.cut(ls[0], b)
            self.advance(2 * sb.ROOM_LOST_S, dt=0.05)           # the discs load
            self.held(ls)
            self.assertIsNotNone(b.rooms.our_start.current)
            for l in ls:
                l.set_local(game=BM, where=sb.W_SWITCHBOARD)
            self.advance(2.0, dt=0.05)
            self.cons = []
            for l in ls:
                self.assertTrue(l.ls.boot.go(BM), l.name)
                self.cons.append(test_edge_checks.Console(l, l.ls.src, l.ls.seats))
            self.play(sb.START_EXPIRE_S + sb.ROOM_LOST_S)
            self.held(ls)
            self.assertGreater(self.one_game(ls), 600)
            self.tearDown()
            self.setUp()

    def gone(self, b, a, least, most, t0):
        self.until(lambda: b.rooms.room() is None or b.rooms.room().host != a.hid, most + 1, "the guest gives the host up", dt=0.05)
        self.assertGreaterEqual(self.clock() - t0, least)
        self.assertLessEqual(self.clock() - t0, most)
        self.advance(1.0, dt=0.05)
        self.assertIsNone(b.rooms.our_start.current)
        self.assertIsNone(b.ls.sid)

    def in_game(self, names=("A", "B"), loading=False):
        if loading:
            return self.started(names)
        ls = self.game(names)
        self.play(3)
        return ls

    def test_a_host_silent_altogether_is_gone_after_10_s(self):
        for loading in (False, True):
            a, b = self.in_game(loading=loading)
            self.net.down.add(a.sock)
            self.gone(b, a, sb.ROOM_LOST_S - sb.ROOM_S, sb.ROOM_LOST_S + 1.0, self.clock())
            self.tearDown()
            self.setUp()

    def test_a_host_that_holds_the_room_no_more_is_gone_though_it_is_heard(self):
        """No D_ROOM of its reaches the guest, so only its answer says so."""
        def restarted(a):
            a.rooms, a.news = sb.Rooms(a), sb.PlayerNews(a)
            a.ls = sb.Lockstep(a)
            a.ls.deliver = lambda data: True

        def left(a):
            a.rooms.leave()

        def elsewhere(a):
            a.rooms.leave()
            a.rooms.create()

        for how in (restarted, left, elsewhere):
            for loading in (False, True):
                for names in (("A", "B"), ("A", "B", "C")):
                    with self.subTest(how=how.__name__, loading=loading, names=names):
                        ls = self.in_game(names, loading)
                        a, b = ls[0], ls[1]
                        for l in ls[1:]:                        # nor does the end of its game
                            self.cut(a, l, (sb.D_ROOM, sb.D_LS_STOP, sb.D_LS_END))
                        t0 = self.clock()
                        how(a)
                        self.gone(b, a, sb.ROOM_LOST_S - sb.ROOM_S, sb.ROOM_LOST_S + sb.ROOM_S + 1.0, t0)
                        self.assertEqual(a.peers[b.hid].state, "linked")
                        self.assertLess(self.clock() - b.peers[a.hid].last_rx, 2.5)     # it was heard all the time
                        self.advance(sb.ROOM_LOST_S + sb.ROOM_S, dt=0.05)
                        self.assertEqual({l.rooms.room().host for l in ls[1:]}, {b.hid})        # one new host for all
                    self.tearDown()
                    self.setUp()

    def test_a_host_whose_helper_stops_is_gone_at_once(self):
        a, b = self.in_game()
        self.cut(a, b)
        t0 = self.clock()
        a.shutdown()
        self.net.down.add(a.sock)
        self.gone(b, a, 0.0, 2.0, t0)

    def test_a_guest_put_out_of_the_room_hears_it_by_asking(self):
        a, b, c = self.in_game(("A", "B", "C"))
        self.cut(a, b)
        a.rooms.remove(a.rooms.room(), b.hid, "put out")
        self.play(sb.ROOM_ASK_S - 1.0)
        self.assertIsNotNone(b.rooms.room())
        told = []
        a._send = lambda d, body, p: (told.append(p.name) if d == sb.D_ROOM else None, sb.Links._send(a, d, body, p))
        a.rooms.messages.send = lambda r, to=None: to and sb.RoomMessages.send(a.rooms, r, to)      # only what is asked for
        self.until(lambda: b.rooms.room() is None, 2 * sb.ROOM_S + 1.5, "B hears it is out", dt=0.05)
        self.assertEqual(set(told), {"B"})

    def test_beside_a_host_that_does_not_know_the_question(self):
        """It answers for a room it does not hold, and says nothing for one it does."""
        a, b = self.in_game()
        real = a.rooms.messages.on_request

        def on_req(p, body):
            r = a.rooms.by_id.get(int.from_bytes(body[:4], "big"))
            if body[4] != sb.RQ_ASK or r is None or r.host != a.hid or r.closed or p.hid not in r.members:
                real(p, body)
        a.rooms.messages.on_request = on_req
        self.cut(a, b, (sb.D_ROOM, sb.D_LS_STOP, sb.D_LS_END))
        self.play(3 * sb.ROOM_LOST_S)
        self.held((a, b))
        t0 = self.clock()
        a.rooms.leave()
        self.gone(b, a, 0.0, sb.ROOM_S + 1.0, t0)

    def test_another_member_is_not_followed_while_the_host_is_here(self):
        a, b, c = self.in_game(("A", "B", "C"))
        self.cut(a, c)
        self.play(sb.ROOM_LOST_S + 2.0)
        claim = sb.room_unpack(sb.room_pack(c.rooms.room(), self.clock()), self.clock())
        claim.host, claim.ver, claim.ended = b.hid, claim.ver + 50, claim.start["stamp"]
        b._send(sb.D_ROOM, sb.room_pack(claim, self.clock()), b.peers[c.hid])
        self.play(1.0)
        self.held((a, c))
        self.assertIsNotNone(c.ls.sid)

    def test_a_flood_of_questions_is_one_answer_a_second_and_holds_up_nobodys_room(self):
        a, b, c = self.in_game(("A", "B", "C"))
        n, real = [], a._send
        a._send = lambda d, body, p: (n.append(p.name) if d == sb.D_ROOM else None, real(d, body, p))
        body = sb.struct.pack(">IBB", a.rooms.room().rid, sb.RQ_ASK, 0)
        for _ in range(100):
            b._send(sb.D_ROOM_REQ, body, b.peers[a.hid])
            self.play(0.05)
        self.assertLessEqual(n.count("B"), 5 + 1 + 3)
        self.assertGreaterEqual(n.count("C"), 2)


if __name__ == "__main__":
    unittest.main()
