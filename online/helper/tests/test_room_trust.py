#!/usr/bin/env python3
"""What a linked helper may do to us with a room it sends: list it, nothing more, unless we asked to be in it; and a
room's host changes only by the hand-over.  /usr/bin/python3 -m unittest -v test_room_trust"""

import types
import unittest

import test_rooms

sb = test_rooms.sb
DH, BM = test_rooms.DH, test_rooms.BM
RID = 0x00C0FFEF


class Trust(test_rooms.Rooms):
    def forged(self, host, members, rid=RID, ver=1, loading=None, closed=False):
        """A D_ROOM body as host's helper could send it; loading: the game a start in its loading phase names."""
        now = self.clock()
        r = sb.Room(rid, host.hid, now)
        r.ver, r.closed = ver, closed
        r.members = [m.hid for m in members]
        r.seats = [(h, 0) for h in r.members] + [None] * (sb.ROOM_SEATS_MAX - len(r.members))
        r.names = {m.hid: m.name for m in members}
        if loading:
            r.game, r.title, r.stamp, r.phase, r.playing = loading, "DIE HARD ARCADE", 1, sb.PH_LOADING, True
            r.start = dict(stamp=1, sid=0x1234, game=loading, kind=sb.K_RELAY, delay=0, pad=0, lshost=host.hid,
                           plays=list(r.members[:2]), watchers=[], go=False)
            r.expires = now + 60
        return sb.room_pack(r, now)

    def send(self, frm, to, body):
        to.rooms.messages.on_room(to.peers[frm.hid], body)

    def room3(self):
        a, b, c, d = self.group("A", "B", "C", "D")
        a.rooms.create()
        a.rooms.set_game(BM)
        self.advance(2.5)
        for l in (b, c):
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "joined")
        return a, b, c, d

    # -- membership --

    def test_a_room_that_lists_us_unasked_is_listed_and_nothing_else(self):
        v, x = self.group("V", "X")
        v.rooms.create()
        mine = v.rooms.mine
        self.send(x, v, self.forged(x, [x, v], loading=DH))
        self.advance(3.0)
        self.assertEqual((v.rooms.mine, v.rooms.hosting()), (mine, True))       # still in our own room
        self.assertEqual((v.partner.want, v.rooms.our_start.current), (0, None))                      # and our console loads nothing
        r = v.rooms.rooms.get(RID)
        self.assertIsNotNone(r)                                                 # the lobby still lists it
        self.assertNotIn(v.hid, r.members)

    def test_out_of_a_room_we_are_not_put_in_one(self):
        v, x = self.group("V", "X")
        for ver in (1, 2, 3):
            self.send(x, v, self.forged(x, [x, v], ver=ver, loading=DH))
            self.advance(1.0)
        self.assertEqual((v.rooms.mine, v.partner.want, v.rooms.our_start.current), (None, 0, None))

    def test_we_are_not_made_the_host_of_a_room_we_are_not_in(self):
        v, x = self.group("V", "X")
        self.send(x, v, self.forged(x, [x]))
        self.send(x, v, self.forged(v, [v], ver=2))                             # x "hands" its room to us
        self.advance(3.0)
        self.assertIsNone(v.rooms.mine)
        self.assertEqual([r.rid for r in v.rooms.rooms.values() if r.host == v.hid], [])

    def test_a_host_that_lists_us_unasked_is_told_we_are_not_in(self):
        a, b = self.group("A", "B")
        a.rooms.create()
        self.advance(2.5)
        r = a.rooms.room()
        a.rooms.add(r, b.hid)
        a.rooms.changed(r)
        self.until(lambda: b.hid not in a.rooms.room().members, 5, "A drops B")
        self.assertIsNone(b.rooms.mine)

    def test_asking_two_rooms_in_a_row_ends_in_the_second_only(self):
        a, b, c = self.group("A", "B", "C")
        a.rooms.create()
        c.rooms.create()
        self.advance(2.5)
        b.rooms.join(a.rooms.mine)
        b.rooms.join(c.rooms.mine)
        self.until(lambda: b.rooms.mine == c.rooms.mine, 5, "B is in C's room")
        self.until(lambda: a.rooms.room().members == [a.hid], 5, "and not in A's")
        self.assertEqual(b.rooms.mine, c.rooms.mine)

    # -- the host --

    def test_a_member_cannot_take_a_room_whose_host_is_there(self):
        a, b, c, d = self.room3()
        rid, ver = a.rooms.mine, a.rooms.room().ver
        for thief, others in ((c, [c, b]), (d, [d, b, c]), (b, [b, c])):    # not next, not a member, next in line
            for to in (a, b, c):
                if to is not thief:
                    self.send(thief, to, self.forged(thief, others, rid=rid, ver=ver + 50))
            self.advance(1.0)
            self.assertTrue(a.rooms.hosting(), thief.name)
            self.assertEqual([l.rooms.room().host for l in (b, c)], [a.hid, a.hid], thief.name)
            self.assertEqual([l.rooms.mine for l in (a, b, c)], [rid] * 3, thief.name)
        self.assertEqual(a.rooms.set_game(DH), (0, 0))                          # the room goes on under its host
        self.until(lambda: b.rooms.room().game == DH and c.rooms.room().game == DH, 5, "B and C follow A")

    def test_a_member_cannot_close_a_room_it_does_not_host(self):
        a, b, c, d = self.room3()
        rid, ver = a.rooms.mine, a.rooms.room().ver
        for to in (a, b):
            self.send(c, to, self.forged(c, [c], rid=rid, ver=ver + 50, closed=True))
        self.advance(1.0)
        self.assertEqual([l.rooms.mine for l in (a, b)], [rid, rid])

    def test_only_the_next_in_line_follows_a_host_that_is_gone(self):
        a, b, c, d = self.room3()
        rid, ver = a.rooms.mine, a.rooms.room().ver
        for l in (b, c):
            l.peers[a.hid].state = "lost"                                       # A's helper died; no tick has run yet
        self.send(c, b, self.forged(c, [c, b], rid=rid, ver=ver + 50))          # C is behind B in the line
        self.send(d, c, self.forged(d, [d, c], rid=rid, ver=ver + 50))          # D is not in the room
        self.assertEqual([l.rooms.room().host for l in (b, c)], [a.hid, a.hid])
        self.send(b, c, self.forged(b, [b, c], rid=rid, ver=ver + 50))          # B is next
        self.assertEqual((c.rooms.room().host, c.rooms.mine), (b.hid, rid))

    def test_the_host_handing_its_room_to_a_member_is_followed(self):
        a, b, c, d = self.room3()
        rid, ver = a.rooms.mine, a.rooms.room().ver
        self.send(a, b, self.forged(d, [b, c], rid=rid, ver=ver + 1))           # to someone who is not in it: no
        self.assertEqual(b.rooms.room().host, a.hid)
        self.send(a, b, self.forged(c, [b, c], rid=rid, ver=ver + 1))
        self.assertEqual((b.rooms.room().host, b.rooms.mine), (c.hid, rid))

    def test_a_room_handed_to_a_helper_we_are_not_linked_to_is_not_followed(self):
        v, x = self.group("V", "X")
        ghost = types.SimpleNamespace(hid=b"\x77" * 8, name="G")
        self.send(x, v, self.forged(x, [x, ghost]))
        self.send(x, v, self.forged(ghost, [ghost], ver=2))
        self.assertEqual(v.rooms.rooms[RID].host, x.hid)


if __name__ == "__main__":
    unittest.main()
