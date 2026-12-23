#!/usr/bin/env python3
"""Everyone in a room plays the same disc: what each helper knows of its player's (the menu's disc report, a Lite disc's
own ids, the disc file here), how helpers tell each other, who may sit, and the check when the discs have loaded.
Simulated internet (test_rooms).  /usr/bin/python3 -m unittest -v test_room_versions"""

import os
import random
import struct
import types
import unittest
import zlib

import test_games
import test_leave
import test_lobby
import test_lobby_people
import test_rooms

sb = test_rooms.sb
BM, DH = test_rooms.BM, test_rooms.DH
MENU, LITE = test_lobby_people.MENU, test_lobby_people.LITE
V1, V2, V3 = (0xD0000001, 0xB0000001), (0xD0000001, 0xB0000002), (0xD0000001, 0xB0000003)
DEV = (0xD0000009, 0xB0000009)                      # a pair no list has
ROW1 = V1 + (0x11111111, "newest", "v0.9", "1.1")
ONE = {BM: (ROW1,)}
TWO = {BM: (V1 + (0x11111111, "fine", "v0.9", "1.1"), V2 + (0x22222222, "newest", "v0.9", "1.2"))}
GONE = {BM: (V1 + (0x11111111, "retired", "v0.9", "1.1"), V2 + (0x22222222, "newest", "v0.9", "1.2"))}
THREE = {BM: TWO[BM][:1] + (V2 + (0x22222222, "fine", "v0.9", "1.2"), V3 + (0x33333333, "newest", "v0.9", "1.3"))}


def stamp(game=BM, pair=V1, room=0x11111111):
    b = struct.pack(">4sHHIIII16s20x", b"AOID", 1, 60, game, pair[0], pair[1], room, b"\x05" * 16)
    return b + struct.pack(">I", zlib.crc32(b))


def report(status=0, game=BM, field=None):
    return struct.pack(">BI", status, game) + (field if field is not None else bytes(64) if status else stamp(game))


class Versions(test_lobby_people.People):
    LIST = ONE

    def setUp(self):
        super(Versions, self).setUp()
        self.listed(self.LIST)

    def listed(self, rows):
        for m in [sb] + [m for m in [getattr(self, "old", None)] if m is not None and hasattr(m, "ROOM_PROGRAMS")]:
            was = m.ROOM_PROGRAMS
            m.ROOM_PROGRAMS = rows
            self.addCleanup(setattr, m, "ROOM_PROGRAMS", was)

    def do(self, l, op, a=0, b=0, disc=None, want=sb.T_OK):
        """l's Saturn sends a ROOM_DO; disc: the pair its card's stamp has, a whole report, or None (an old menu)."""
        body = struct.pack(">BBI", op, a, b)
        if disc is not None:
            body += disc if isinstance(disc, bytes) else report(field=stamp(BM, disc))
        self.seq = getattr(self, "seq", 0) + 1
        got = sb.Decoder().feed(l.h.handle(l.call, sb.T_ROOM_DO, self.seq & 0xFF, body))[0]
        self.assertEqual(got[0], want, got)
        return bytes(got[2])

    def people(self, *names):
        """Helpers linked, each with a menu that has GAMES on its card."""
        ls = self.group(*names)
        for l in ls:
            l.h, l.call = self.menu(l)
            l._info_all()
        for l in ls:
            for p in l.peers.values():
                p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        return ls

    def host(self, a, disc=V1):
        """a's room with Bomberman picked; disc: do()'s."""
        self.do(a, sb.RO_CREATE)
        self.do(a, sb.RO_GAME, b=BM, disc=disc)
        self.advance(2.5)

    def join(self, l, host, disc=V1, watch=0):
        self.do(l, sb.RO_JOIN, l.rooms.handle(self.room_of(l, host).rid), watch, disc)
        self.advance(1.0)
        self.assertIn(l.hid, host.rooms.room().members)

    def news(self, l):
        """(on its Saturn, on its page)"""
        return l.rooms.news_now(short=True)[1], l.rooms.news_now()[1]


class Stamp(unittest.TestCase):
    def test_a_good_stamp_is_the_match_id_and_the_pair_the_disc_sends(self):
        self.assertEqual(sb.read_stamp(stamp(BM, V2)), (BM, V2))

    def test_anything_wrong_with_it_is_no_stamp(self):
        good = stamp()
        for i in range(64):
            b = bytearray(good)
            b[i] ^= 0x40
            self.assertIsNone(sb.read_stamp(bytes(b)), i)
        for b in (b"", good[:63], good + b"\0", bytes(64), b"\xff" * 64):
            self.assertIsNone(sb.read_stamp(b))

    def test_a_stamp_whose_sum_is_right_but_not_its_fields(self):
        def summed(**k):
            f = dict(tag=b"AOID", ver=1, n=60, ids=(BM,) + V1)
            f.update(k)
            b = struct.pack(">4sHHIIII16s20x", f["tag"], f["ver"], f["n"], *(f["ids"] + (7, b"\x05" * 16)))
            return b + struct.pack(">I", zlib.crc32(b))
        self.assertIsNotNone(sb.read_stamp(summed()))
        for k in (dict(tag=b"AOIE"), dict(ver=2), dict(n=56), dict(ids=(0,) + V1), dict(ids=(BM, 0, 5)),
                  dict(ids=(BM, 5, 0))):
            self.assertIsNone(sb.read_stamp(summed(**k)), k)

    @unittest.skipUnless(os.path.exists(os.path.join(test_lobby.REPO, "tools", "roomdisc.py")), "no roomdisc.py here")
    def test_it_is_read_as_the_discs_own_tool_reads_it(self):
        import sys
        sys.path.insert(0, os.path.join(test_lobby.REPO, "tools"))
        import roomdisc
        ids = roomdisc.parse_stamp(stamp())
        self.assertEqual(sb.read_stamp(stamp()), (ids.match_id, (ids.data_crc, ids.whole_crc)))
        for b in (stamp()[:-1] + b"\0", bytes(64)):
            self.assertIsNone(roomdisc.parse_stamp(b))


class Known(Versions):
    """Each source of a player's pair, and the bytes that carry it."""

    def test_a_report_on_each_op_and_on_its_own(self):
        a, b = self.people("A", "B")
        self.do(a, sb.RO_CREATE)
        self.do(a, sb.RO_GAME, b=BM, disc=V1)
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_OK, V1))
        self.do(a, sb.RO_SWITCH, b=BM, disc=V2, want=sb.T_ERROR)        # refused (alone in it), but the card was read
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_OK, V2))
        self.do(a, sb.RO_DISC, disc=V1)
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_OK, V1))
        a.rooms.invite(b.hid)
        self.advance(2.5)
        self.do(b, sb.RO_ANSWER, b.rooms.handle(a.rooms.mine), 1, V1)
        self.advance(1.0)
        self.assertIn(b.hid, a.rooms.room().members)
        self.assertEqual(a.versions.pick_of(b.hid, BM), (sb.PK_OK, V1))

    def test_what_is_wrong_with_a_report_is_unknown_never_an_id(self):
        a, = self.people("A")
        bad = bytearray(stamp())
        bad[20] ^= 1
        for rep, want in ((report(0, BM, bytes(bad)), sb.PK_NO_STAMP), (report(0, BM, stamp(DH)), sb.PK_NO_STAMP),
                          (report(1), sb.PK_NO_STAMP), (report(2), sb.PK_NO_CARD), (report(3), sb.PK_NO_GAME),
                          (report(9), sb.PK_NO_STAMP), (report(1, BM, stamp()), sb.PK_NO_STAMP)):
            self.do(a, sb.RO_DISC, disc=rep)
            self.assertEqual(a.versions.my_pick(BM), (want, None), rep)

    def test_op_22_without_its_bytes_is_refused_and_does_not_count_as_a_touch(self):
        a, = self.people("A")
        self.do(a, sb.RO_DISC, want=sb.T_ERROR)
        self.advance(sb.IDLE_S + 1)
        self.do(a, sb.RO_DISC, disc=V1)
        self.assertTrue(a._lflags(False) & sb.L_IDLE)

    def test_welcome_says_reports_are_taken_to_a_version_6_client(self):
        a, = self.people("A")
        for ver in (5, 6):
            w = self.ask(a.h, a.h.new_call(), sb.T_HELLO, bytes([ver]) + struct.pack(">II", MENU, 0) + b"\x06AETHER",
                         sb.T_WELCOME)
            self.assertEqual(bool(struct.unpack(">I", w[1:5])[0] & 0x400000), ver == 6)

    def test_a_menu_that_never_reports_is_told_from_one_that_has_not_yet(self):
        a, = self.people("A")
        self.assertEqual(a.versions.my_pick(BM)[0], sb.PK_WAIT)
        self.do(a, sb.RO_CREATE)
        self.do(a, sb.RO_GAME, b=BM)
        self.assertEqual(a.versions.my_pick(BM)[0], sb.PK_CANT)
        self.do(a, sb.RO_DISC, disc=report(0, DH, stamp(DH)))
        self.assertEqual(a.versions.my_pick(BM)[0], sb.PK_WAIT)

    def test_a_lite_discs_own_ids_are_its_pair(self):
        a, b = self.people("A", "B")
        self.host(a)
        h, call = self.menu(b, caps=LITE, game=BM, title=b"SATURN BOMBERMAN", games=None)
        self.assertEqual(b.versions.my_pick(BM), (sb.PK_NO_STAMP, None))       # it sent none
        b.set_disc(BM, V2, (0, 0))
        self.assertEqual(b.versions.my_pick(BM), (sb.PK_OK, V2))
        b.set_local(game=0)
        self.assertEqual(b.versions.my_pick(BM)[0], sb.PK_WAIT)         # off that disc its ids say nothing

    def test_a_disc_put_in_after_the_menus_report_is_what_counts(self):
        a, = self.people("A")
        self.do(a, sb.RO_DISC, disc=V1)
        a.set_local(game=BM)
        a.set_disc(BM, V1, (0, 0))
        self.assertEqual(a.versions.reports[BM], (sb.PK_OK, V1))        # the same disc: the report stands
        a.set_disc(BM, V2, (0, 0))
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_OK, V2))

    def test_a_helper_that_loads_discs_reads_the_file_when_the_game_is_picked(self):
        a, b = self.people("A", "B")
        folder = os.path.join(self.dir, "online")
        test_games.make_disc(os.path.join(folder, "BM"), "BM", BM, "SATURN BOMBERMAN", image=b"FDP2" + b"\x11" * 400)
        shelf = sb.GameShelf(folders=[folder])
        shelf.scan()
        h = a.h = sb.Helper(os.path.join(self.dir, "A.txt"), links=a, shelf=shelf, clock=self.clock)
        first = tuple(shelf.find(BM)["disc"])
        a.rooms.create()
        a.rooms.set_game(BM)
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_OK, first))
        cue = test_games.make_disc(os.path.join(folder, "BM"), "BM", BM, "SATURN BOMBERMAN", image=b"FDP2" + b"\x22" * 500)
        os.utime(sb._cue_track1(cue), (5, 5))
        second = sb.read_disc_ids(cue)[2:]
        self.assertNotEqual(first, second)
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_OK, first))
        a.rooms.set_game(BM)                                            # picked again: read as it is now, unscanned
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_OK, second))
        gen = shelf.gen
        shelf.scan()
        self.assertEqual((tuple(shelf.find(BM)["disc"]), shelf.gen), (second, gen))     # the list itself is the same
        h.saturn_caps = sb.CAP_LOADS_DISCS                              # a Satiator's menu: its card, not our folder
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_WAIT, None))

    def test_the_request_carries_it_after_todays_six_bytes(self):
        a, b = self.people("A", "B")
        self.host(a)
        sent = []
        send = b._send
        b._send = lambda t, body, p: (sent.append((t, body)), send(t, body, p))
        self.join(b, a, V2)
        reqs = [x for t, x in sent if t == sb.D_ROOM_REQ]
        self.assertEqual(reqs, [struct.pack(">IBB", a.rooms.mine, sb.RQ_JOIN, 0) +
                                struct.pack(">IBII", BM, 0, *V2)] * 3)
        self.assertIn(struct.pack(">IBII", BM, 0, *V2), [x for t, x in sent if t == sb.D_PICK])

    def test_a_change_goes_out_at_once_and_a_lost_one_goes_again(self):
        a, b = self.people("A", "B")
        self.host(a)
        self.join(b, a)
        a.peers[b.hid].picks.clear()
        self.advance(sb.DISC_RESEND_S + 1)
        self.assertEqual(a.peers[b.hid].picks, {BM: (sb.PK_OK, V1)})
        self.do(b, sb.RO_DISC, disc=V2)
        self.advance(0.5)
        self.assertEqual(a.peers[b.hid].picks, {BM: (sb.PK_OK, V2)})

    def test_what_a_peer_sends_is_bounded_and_never_an_id_of_0(self):
        a, b = self.people("A", "B")
        p = a.peers[b.hid]
        for body in (b"", bytes(12), struct.pack(">IBII", DH, 0, 1, 2), struct.pack(">IBII", 0, 0, 1, 2)):
            a.versions.on_pick(p, body)
        self.assertEqual(p.picks, {})                                   # cut short, or not a game on the list
        for body, want in ((struct.pack(">IBII", BM, 0, 0, 5), 1), (struct.pack(">IBII", BM, 0, 5, 0), 1),
                           (struct.pack(">IBII", BM, 7, 5, 5), 1), (struct.pack(">IBII", BM, 255, 5, 5), 1),
                           (struct.pack(">IBII", BM, 2, 5, 5), 2)):
            a.versions.on_pick(p, body)
            self.assertEqual(p.picks, {BM: (want, None)})
        rnd = random.Random(3)
        for _ in range(500):
            a.versions.on_pick(p, bytes(rnd.randrange(256) for _ in range(rnd.randrange(40))))
        self.assertEqual(list(p.picks), [BM])


class Empty(Versions):
    """The list as it ships: nothing is sent, kept or shown that was not before."""

    LIST = {}

    def test_no_byte_moves_whatever_the_menus_report(self):
        out = []
        for disc in (None, V2):
            self.all, self.net, self.mm = [], test_lobby.Net(), test_lobby.LocalMM(self.clock)
            a, b = self.people("A", "B")
            sent = []
            for l in (a, b):
                l._send = lambda t, body, p, l=l, send=l._send: (sent.append((l.name, t, body)), send(t, body, p))
            self.host(a, disc)
            self.join(b, a, disc)
            self.assertEqual({t for _, t, _ in sent} - {sb.D_INFO, sb.D_ROOM, sb.D_ROOM_REQ, sb.D_GAMES, sb.D_GAMES_Q,
                                                        sb.D_INTRO}, set())
            self.assertEqual({len(x) for _, t, x in sent if t == sb.D_ROOM_REQ}, {6})
            self.assertEqual((a.versions.reports, a.peers[b.hid].picks), ({}, {}))
            self.assertEqual(self.seats(a)[:2], ["A", "B"])
            a.status_client = True
            out.append([r[1:] for r in a.rooms.room_rows()])
        self.assertEqual(out[0], out[1])


if __name__ == "__main__":
    unittest.main()
