#!/usr/bin/env python3
"""Everyone in a room plays the same disc: what each helper knows of its player's (the menu's disc report, a Lite disc's
own ids, the disc file here), how helpers tell each other, who may sit, and the check when the discs have loaded.
Simulated internet (test_rooms).  /usr/bin/python3 -m unittest -v test_room_versions"""

import importlib.util
import os
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from unittest import mock

import test_games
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


OTHER_GAME = report(0, DH, stamp(DH))


def part(whole, name):
    """whole's part, or whole itself: an older helper (OldHelper) has no parts."""
    return getattr(whole, name, whole)



class Versions(test_lobby_people.People):
    LIST = ONE

    def setUp(self):
        super(Versions, self).setUp()
        self.addCleanup(setattr, sb, "ROOM_PROGRAMS", sb.ROOM_PROGRAMS)
        sb.ROOM_PROGRAMS = self.LIST

    def do(self, l, op, a=0, b=0, disc=None, want=sb.T_OK):
        """l's Saturn sends a ROOM_DO; disc: the pair its card's stamp has, a whole report, or None (an old menu)."""
        body = struct.pack(">BBI", op, a, b)
        if disc is not None:
            body += disc if isinstance(disc, bytes) else report(field=stamp(BM, disc))
        self.seq = getattr(self, "seq", 0) + 1
        got = sb.Decoder().feed(l.h.handle(l.call, sb.T_ROOM_DO, self.seq & 0xFF, body))[0]
        self.assertEqual(got[0], want, got)
        return bytes(got[2])

    def fresh(self):
        """Another run in one test: nobody online."""
        random.seed(7)                  # as setUp: with other draws a lobby may take longer to link than group() waits
        for l in self.all:
            l.close()
        self.all, self.net, self.mm = [], test_lobby.Net(), test_lobby.LocalMM(self.clock)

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
        self.do(l, sb.RO_JOIN, part(l.rooms, "screen").handle(self.room_of(l, host).rid), watch, disc)
        self.advance(1.0)
        self.assertIn(l.hid, host.rooms.room().members)

    def seated(self, a, *names):
        n = part(a.rooms, "seating").used(a.rooms.room())
        self.assertEqual([x for x in self.seats(a)[:n] if x], list(names))

    def bits(self, viewer, l):
        """The two high bits of l's status byte in viewer's ROOM."""
        return self.seen(viewer, l)[1] & 0xC0

    def news(self, l):
        """(on its Saturn, on its page)"""
        now = l.news.now if hasattr(l, "news") else l.rooms.news_now
        return now(short=True)[1], now()[1]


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
        self.do(b, sb.RO_ANSWER, b.rooms.screen.handle(a.rooms.mine), 1, V1)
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
            self.fresh()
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
            out.append([r[1:] for r in a.rooms.screen._room_rows()])
        self.assertEqual(out[0], out[1])


class Seat(Versions):
    """The host's helper seats a player only with the host's disc; each player reads what to do."""

    def pair(self, host, guest, rows=TWO):
        sb.ROOM_PROGRAMS = rows
        a, b, c = self.people("ADA", "BEN", "CAT")
        self.host(a, host)
        self.join(c, a, host)
        self.join(b, a, guest)
        self.advance(1.0)
        return a, b, c

    def test_the_same_disc_sits_newest_or_not(self):
        a, b, c = self.pair(V1, V1)
        self.seated(a, "ADA", "CAT", "BEN")
        self.assertEqual([self.bits(a, l) for l in (a, b)], [sb.W_UPDATE] * 2)
        self.assertEqual(self.do(a, sb.RO_START)[1], 3)

    def test_an_older_one_stays_in_the_room_and_everyone_reads_it(self):
        a, b, c = self.pair(V2, V1)
        self.seated(a, "ADA", "CAT")
        self.assertIn(b.hid, a.rooms.room().members)
        self.assertEqual(self.news(b), ("You need to update SATURN BOMBERMAN",) * 2)
        self.assertEqual(self.news(a), ("BEN needs to update SATURN BOMBERMAN",) * 2)
        self.assertEqual(self.news(c), ("BEN needs to update SATURN BOMBERMAN",) * 2)
        for l in (a, b, c):
            self.assertEqual([self.bits(l, x) for x in (a, b, c)], [0, sb.W_CANT_START | sb.W_UPDATE, 0], l.name)
        self.advance(sb.NEWS_S + 5)
        self.assertEqual(self.news(b)[0], "You need to update SATURN BOMBERMAN")         # it stands while it is so
        self.assertEqual(self.news(a)[0], "BEN needs to update SATURN BOMBERMAN")
        self.assertEqual(self.do(a, sb.RO_START)[1], 2)                                 # the host starts without BEN
        self.advance(1.0)
        self.assertEqual((a.partner.want, b.partner.want, c.partner.want), (BM, 0, BM))

    def test_the_host_behind_is_told_to_update_and_the_guest_whom_it_waits_for(self):
        a, b, c = self.pair(V1, V2)
        self.seated(a, "ADA", "CAT")
        self.assertEqual(self.news(b), ("Waiting for ADA to update it", "Waiting for ADA to update SATURN BOMBERMAN"))
        self.assertEqual(self.news(a), ("Update SATURN BOMBERMAN to play with BEN",) * 2)
        self.assertEqual(self.news(c)[0], "BEN has a newer version")
        self.assertEqual((self.bits(a, a), self.bits(a, b)), (sb.W_UPDATE, sb.W_CANT_START))

    def test_a_pair_the_list_does_not_have(self):
        a, b, c = self.pair(V1, DEV)
        self.seated(a, "ADA", "CAT")
        self.assertEqual(self.news(b)[1], "ADA has another version of SATURN BOMBERMAN")
        self.assertEqual(self.news(a), ("BEN has another version", "BEN has another version of SATURN BOMBERMAN"))
        self.do(a, sb.RO_GAME, b=BM, disc=DEV)                         # the host takes the same one: BEN sits, CAT not
        self.advance(1.0)
        self.seated(a, "ADA", "BEN")
        self.assertEqual(self.news(c)[0], "ADA has another version")

    def test_a_retired_one_sits_nowhere_even_with_its_like(self):
        a, b, c = self.pair(V1, V1, GONE)
        self.seated(a)
        self.advance(sb.NEWS_S)                                         # past "BEN joined the room"
        self.assertEqual((self.news(a)[0], self.news(b)[0]), ("You need to update SATURN BOMBERMAN",) * 2)
        self.do(a, sb.RO_START, want=sb.T_ERROR)

    def test_a_host_with_a_retired_one_seats_nobody_until_it_reports_another(self):
        a, b, c = self.pair(V1, V2, GONE)
        self.seated(a)
        self.assertEqual(self.news(b)[0], "Waiting for ADA to update it")
        self.do(a, sb.RO_DISC, disc=V2)
        self.advance(1.0)
        self.seated(a, "ADA", "BEN")

    def test_a_card_that_does_not_answer_keeps_nobody_out_while_one_room_program_is_out(self):
        for host, guest in ((V1, report(2)), (report(2), V1), (report(2), report(2))):
            self.fresh()
            a, b, c = self.pair(host, guest, ONE)
            self.seated(a, "ADA", "CAT", "BEN")
            self.assertEqual([self.bits(a, l) for l in (a, b)], [0, 0])
            self.assertEqual(self.do(a, sb.RO_START)[1], 3)

    def test_a_card_that_does_not_answer_keeps_its_player_out_once_two_are_out(self):
        a, b, c = self.pair(V2, report(2))
        self.seated(a, "ADA", "CAT")
        self.assertEqual((self.news(b)[0], self.news(a)[0]), ("Your card did not answer", "BEN's card did not answer"))
        self.do(b, sb.RO_DISC, disc=V2)                                 # it answered the next time
        self.advance(1.0)
        self.seated(a, "ADA", "CAT", "BEN")

    def test_a_host_whose_card_does_not_answer_once_two_are_out(self):
        a, b, c = self.pair(report(2), V2)
        self.seated(a)
        self.assertEqual(self.news(b)[0], "No answer from ADA")

    def test_a_disc_that_is_not_there_does_not_sit_whatever_the_list_holds(self):
        for rows in (ONE, TWO):
            self.fresh()
            a, b, c = self.pair(V1, report(3), rows)
            self.seated(a, "ADA", "CAT")
            self.assertEqual(self.news(b)[0], "You don't have SATURN BOMBERMAN")

    def test_a_stamp_that_is_not_valid_does_not_sit_whatever_the_list_holds(self):
        for rows in (ONE, TWO):
            self.fresh()
            a, b, c = self.pair(V1, report(1), rows)
            self.seated(a, "ADA", "CAT")
            self.assertEqual(self.news(b)[0], "You need to update SATURN BOMBERMAN")
            self.assertEqual(self.bits(a, b), sb.W_CANT_START)
            self.do(b, sb.RO_DISC, disc=V1)
            self.advance(1.0)
            self.seated(a, "ADA", "CAT", "BEN")
            self.assertEqual(self.bits(a, b), sb.W_UPDATE if rows is TWO else 0)

    def test_a_menu_that_cannot_say_sits_while_there_is_one_room_program_and_not_with_two(self):
        a, b, c = self.pair(V1, None, ONE)
        self.seated(a, "ADA", "CAT", "BEN")
        self.assertEqual(self.bits(a, b), 0)
        self.assertNotIn("card", self.news(b)[0])
        sb.ROOM_PROGRAMS = TWO
        self.advance(1.0)
        self.seated(a, "ADA", "CAT")
        self.assertEqual(self.news(b)[0], "Update your card in the Card Manager")
        self.assertEqual(self.news(a), ("BEN needs to update the card", "BEN needs to update the card in the Card Manager"))

    def test_a_host_whose_menu_cannot_say(self):
        a, b, c = self.pair(None, V1)
        self.seated(a)
        self.advance(sb.NEWS_S)
        self.assertEqual(self.news(a)[0], "Update your card in the Card Manager")
        self.assertEqual(self.news(b)[0], "Waiting for ADA to update it")

    def test_no_way_into_a_seat(self):
        a, b, c = self.pair(V2, V1)
        at_a = a.peers[b.hid].idx
        self.assertEqual(self.do(b, sb.RO_SEAT, 5, 0, want=sb.T_ERROR)[0], sb.E_DISC)       # it takes one
        self.assertEqual(self.do(b, sb.RO_REQUEST, 0, want=sb.T_ERROR)[0], sb.E_DISC)       # ... or asks for one
        self.assertEqual(self.do(a, sb.RO_SEAT, 5, at_a, want=sb.T_ERROR)[0], sb.E_DISC)    # it is given one
        self.assertEqual(self.news(a)[0], "BEN needs to update SATURN BOMBERMAN")
        a.rooms.room().requests[b.hid] = 3
        self.assertEqual(self.do(a, sb.RO_GRANT, at_a, 1, want=sb.T_ERROR)[0], sb.E_DISC)
        self.do(a, sb.RO_SEAT, 11, at_a)                                                    # one that sits out: yes
        self.assertEqual(self.do(a, sb.RO_SEAT, 11, 0, want=sb.T_ERROR)[0], sb.E_DISC)      # a swap that brings it in
        b._send(sb.D_ROOM_REQ, struct.pack(">IBB", a.rooms.mine, sb.RQ_TAKE, 6), b.peers[a.hid])   # past its own helper
        self.advance(1.0)
        self.seated(a, "ADA", "CAT")
        self.assertEqual((b.rooms.note[0], self.news(b)[0]), (sb.E_DISC, "You need to update SATURN BOMBERMAN"))

    def test_one_that_joins_without_saying_what_it_has_does_not_sit_until_it_does(self):
        sb.ROOM_PROGRAMS = TWO
        a, b = self.people("ADA", "BEN")
        self.host(a, V2)
        self.join(b, a, report(3, 0, bytes(64)))                        # its menu had not seen the room's game yet
        self.seated(a, "ADA")
        self.do(b, sb.RO_DISC, disc=V2)
        self.advance(1.0)
        self.seated(a, "ADA", "BEN")

    def test_a_player_the_host_cannot_seat_reads_it_as_you_again(self):
        a, b, c = self.pair(V2, V1)
        self.advance(sb.NEWS_S + 1)
        a.rooms.say(a.rooms.room(), "SOMETHING ELSE")
        self.advance(1.0)
        self.assertEqual(self.news(b)[0], "SOMETHING ELSE")
        self.do(a, sb.RO_SEAT, 5, a.peers[b.hid].idx, want=sb.T_ERROR)
        self.advance(1.0)
        self.assertEqual(a.rooms.room().news[1], "BEN needs to update SATURN BOMBERMAN")
        self.assertEqual(self.news(b)[0], "You need to update SATURN BOMBERMAN")

    def test_a_watcher_is_checked_when_it_takes_a_seat(self):
        sb.ROOM_PROGRAMS = TWO
        a, b, c = self.people("ADA", "BEN", "CAT")
        self.host(a, V2)
        self.join(c, a, V2)
        self.join(b, a, V1, watch=1)
        self.assertEqual(self.do(a, sb.RO_SEAT, 4, a.peers[b.hid].idx, want=sb.T_ERROR)[0], sb.E_DISC)
        self.do(b, sb.RO_DISC, disc=V2)
        self.advance(1.0)
        self.assertEqual(self.watching(a), ["BEN"])                     # it watches by its own choice
        self.do(b, sb.RO_SEAT, 4, 0)
        self.advance(1.0)
        self.seated(a, "ADA", "CAT", "BEN")

    def test_a_watcher_who_differs_is_left_out_of_the_start(self):
        sb.ROOM_PROGRAMS = TWO
        a, b, c = self.people("ADA", "BEN", "CAT")
        self.host(a, V2)
        self.join(c, a, V2)
        self.join(b, a, V1, watch=1)
        self.do(a, sb.RO_START)
        self.advance(1.0)
        self.assertEqual((a.partner.want, b.partner.want, c.partner.want), (BM, 0, BM))
        self.assertEqual(self.news(a)[0], "BEN needs to update SATURN BOMBERMAN")

    def test_the_wait_line_passes_over_it(self):
        a, b, c = self.pair(V2, V1)
        r = a.rooms.room()
        r.line = [b.hid]
        a.rooms.seating.rotate(r)
        self.assertNotIn(b.hid, [s[0] for s in r.seats[:a.rooms.seating.used(r)] if s])

    def test_an_invite_accepted(self):
        sb.ROOM_PROGRAMS = TWO
        a, b = self.people("ADA", "BEN")
        self.host(a, V2)
        a.rooms.invite(b.hid)
        self.advance(1.0)
        self.do(b, sb.RO_ANSWER, b.rooms.screen.handle(a.rooms.mine), 1, V1)
        self.advance(1.0)
        self.seated(a, "ADA")
        self.assertEqual(self.news(b)[0], "You need to update SATURN BOMBERMAN")

    def test_two_who_cannot_play_are_one_line(self):
        a, b, c = self.pair(V2, V1)
        self.do(c, sb.RO_DISC, disc=report(2))
        self.advance(1.0)
        self.assertEqual(self.news(a), ("2 players can't play",
                                        "CAT's card did not answer; BEN needs to update SATURN BOMBERMAN"))
        self.assertEqual(self.news(c)[0], "Your card did not answer")

    def test_a_game_not_on_the_list_is_not_looked_at(self):
        a, b, c = self.pair(V2, V1)
        self.do(a, sb.RO_GAME, b=DH, disc=OTHER_GAME)
        self.advance(1.0)
        self.assertEqual(self.bits(a, b), 0)
        self.do(a, sb.RO_SEAT, 1, a.peers[b.hid].idx)
        self.assertIn("BEN", self.seats(a)[:2])


class HostsFault(Versions):
    """The host's disc is what keeps the others from a seat: the room still changes for them, and every line has words."""
    LIST = TWO

    def room(self, why):
        a, b, c = self.people("A", "B", "C")
        self.host(a)
        self.join(b, a)
        if why == sb.G_NO_HOST:
            self.do(a, sb.RO_DISC, b=BM, disc=report(sb.PK_NO_CARD))
        else:                                                                   # as with a helper from before the picks
            for l in (b, c):
                real = l.versions._own_fault
                l.versions._own_fault = lambda r, h, real=real: sb.G_OLD if h == r.host else real(r, h)
        self.advance(2.5)
        self.assertEqual(b.versions.gate(b.rooms.room(), b.hid), why)
        return a, b, c

    def test_the_room_goes_on_changing_for_a_guest(self):
        for why, words in ((sb.G_NO_HOST, "No answer from A"), (sb.G_OLD_HOST, "A's DreamPi or PC is out of date")):
            a, b, c = self.room(why)
            self.join(c, a)
            self.advance(1.0)
            r = b.rooms.room()
            self.assertIn(c.hid, r.members, why)
            self.assertEqual(self.news(b), ("C joined the room",) * 2)
            for h in (b.hid, c.hid):                                            # on the page: about itself, and about C
                self.assertTrue(b.versions.member_line(r, h).endswith(words), (why, b.versions.member_line(r, h)))
            self.fresh()

    def test_the_host_reads_that_it_is_its_own_card(self):
        a, b, c = self.room(sb.G_NO_HOST)
        out = a.rooms.seating.used(a.rooms.room()) + 1
        a.rooms.seating.move(a.rooms.room(), b.hid, out)
        self.assertEqual(a.rooms.seat(b.hid, 1), (sb.E_DISC, 0))
        self.assertEqual(self.news(a)[1], "Your card did not answer")
        self.assertEqual(a.rooms.room().news[1], "No answer from A")
        self.assertEqual(b.versions.line(b.rooms.room(), {b.hid: sb.G_NO_HOST, c.hid: sb.G_NO_HOST}, False)[0], "No answer from A")

    def test_every_reason_has_words_that_fit(self):
        a, b, c = self.room(sb.G_NO_HOST)
        for l in (a, b):
            r = l.rooms.room()
            l.rooms.name_of = lambda h, r=None: "N" * 12
            for why in [sb.G_WAIT] + list(range(sb.G_BEHIND, sb.G_PING + 1)):
                for line in (l.versions.own_line(r, why), l.versions.line(r, {b.hid: why}, True),
                             l.versions.line(r, {b.hid: why, c.hid: why}, False)):
                    self.assertTrue(line[0] and 0 < len(line[1]) <= sb.NEWS_MAX, (why, line))


class NewHost(Versions):
    """A host whose helper checks is never taken for an old one because its pick is late or lost."""

    LIST = TWO

    def lossy(self, l, lose):
        """l's D_PICKs that lose() says go missing on the way."""
        l._send = lambda t, body, p, send=l._send: None if t == sb.D_PICK and lose() else send(t, body, p)

    def test_a_room_joined_the_moment_it_is_listed(self):
        for lost in (0, 1, 2):
            self.fresh()
            a, b = self.people("ADA", "BEN")
            left = [lost * len(a.peers)]

            def lose():
                left[0] -= 1
                return left[0] >= 0
            self.lossy(a, lose)
            self.do(a, sb.RO_CREATE)
            self.do(a, sb.RO_GAME, b=BM, disc=V2)
            self.until(lambda: self.room_of(b, a) is not None and self.room_of(b, a).game == BM, 5, "listed")
            self.assertEqual(BM in b.peers[a.hid].picks, lost == 0)
            self.join(b, a, V2)
            self.advance(8.0)
            self.assertEqual(b.rooms.mine, a.rooms.mine, "%d lost" % lost)
            self.seated(a, "ADA", "BEN")
            self.assertNotIn("out of date", self.news(b)[0])

    def test_a_hosts_lost_pick_comes_again_with_its_next_room(self):
        a, b = self.people("ADA", "BEN")
        self.host(a, V2)
        b.peers[a.hid].picks.clear()
        self.advance(sb.ROOM_S + 0.5)
        self.assertEqual(b.peers[a.hid].picks, {BM: (sb.PK_OK, V2)})

    def test_a_start_whose_pick_is_late_is_loaded_once_it_comes(self):
        a, b = self.people("ADA", "BEN")
        self.host(a, V2)
        self.join(b, a, V2)
        dead = [True]
        self.lossy(a, lambda: dead[0])
        b.peers[a.hid].picks.clear()
        self.do(a, sb.RO_START)
        self.advance(0.5)
        self.assertEqual((b.partner.want, b.rooms.mine), (0, a.rooms.mine))     # not loaded, and not left
        dead[0] = False
        self.advance(sb.ROOM_S + 0.5)
        self.assertEqual([getattr(l, "partner", l).want for l in (a, b)], [BM, BM])       # an older helper has none


class Promised(Versions):
    """What the menu's side was told a report does."""

    NOTHING = report(3, 0, bytes(64))

    def test_a_join_to_a_room_with_no_game_says_only_that_this_menu_reports(self):
        a, b = self.people("ADA", "BEN")
        self.do(a, sb.RO_CREATE)
        self.advance(2.5)
        self.join(b, a, self.NOTHING)
        self.assertEqual((b.versions.menu_reports, b.versions.reports, a.peers[b.hid].picks), (True, {}, {}))
        self.do(a, sb.RO_GAME, b=BM, disc=V1)
        self.assertEqual(b.versions.my_pick(BM), (sb.PK_WAIT, None))    # asked for, not "cannot say"

    def test_a_declined_invite_without_a_report_is_not_a_menu_that_cannot_say(self):
        a, b = self.people("ADA", "BEN")
        self.host(a)
        for before in (None, True):
            b.versions.menu_reports = before
            a.rooms.invite(b.hid)
            self.advance(1.0)
            self.do(b, sb.RO_ANSWER, b.rooms.screen.handle(a.rooms.mine), 0)
            self.advance(1.0)
            self.assertIs(b.versions.menu_reports, before)
        a.rooms.invite(b.hid)
        self.advance(1.0)
        self.do(b, sb.RO_ANSWER, b.rooms.screen.handle(a.rooms.mine), 1)       # accepted without one: an old menu
        self.assertIs(b.versions.menu_reports, False)

    def test_a_stamp_of_another_game_is_no_valid_stamp(self):
        a, b = self.people("ADA", "BEN")
        self.host(a)
        self.join(b, a, report(0, BM, stamp(DH)))
        self.assertEqual(a.versions.pick_of(b.hid, BM), (sb.PK_NO_STAMP, None))
        self.seated(a, "ADA")

    def test_a_watchers_report_is_taken(self):
        a, b = self.people("ADA", "BEN")
        self.host(a)
        self.join(b, a, None, watch=1)
        self.do(b, sb.RO_DISC, disc=V2)
        self.advance(1.0)
        self.assertEqual((self.watching(a), a.versions.pick_of(b.hid, BM)), (["BEN"], (sb.PK_OK, V2)))

    def test_a_card_that_answers_the_next_time_replaces_its_silence(self):
        a, b = self.people("ADA", "BEN")
        self.host(a)
        self.join(b, a, report(2))
        self.assertEqual(a.versions.pick_of(b.hid, BM), (sb.PK_NO_CARD, None))
        self.do(b, sb.RO_DISC, disc=V1)
        self.advance(1.0)
        self.assertEqual(a.versions.pick_of(b.hid, BM), (sb.PK_OK, V1))

    def test_the_same_report_twice_does_nothing(self):
        a, b = self.people("ADA", "BEN")
        self.host(a)
        self.join(b, a)
        self.advance(sb.DISC_RESEND_S + 1)
        self.do(b, sb.RO_DISC, disc=V1)
        self.advance(0.5)
        r = a.rooms.room()
        was, sent = (r.ver, a.news.last, b.news.last, self.seats(a)), []
        b._send = lambda t, body, p, send=b._send: (sent.append(t), send(t, body, p))
        self.do(b, sb.RO_DISC, disc=V1)
        self.assertEqual(sent, [])
        self.advance(0.5)
        self.assertEqual((r.ver, a.news.last, b.news.last, self.seats(a)), was)


class MenuC(Versions):
    """The menu's own client (online/sbc.c) sends the reports, to a real Helper."""

    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.bin = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.bin, "cmenu")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Werror", "-D_POSIX_C_SOURCE=200809L",
                               "-I", os.path.join(test_lobby.HERE, "stub"), "-I", test_lobby.REPO, "-o", cls.exe,
                               os.path.join(test_lobby.HERE, "cmenu_main.c"),
                               os.environ.get("MENU_SBC_UNDER_TEST") or os.path.join(test_lobby.REPO, "sbc.c"),
                               os.path.join(test_lobby.REPO, "sbframe.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.bin)

    def client(self, l):
        c = test_lobby.CClient(self.exe, l.h)
        self.addCleanup(c.close)
        l.h.call = l.h.new_call()
        got = c("hello %X 0 AETHER" % MENU).split()
        self.assertEqual(got[:2], ["ok", l.name])
        self.assertTrue(int(got[2], 16) & 0x00400000)
        if hasattr(l.h, "our_games"):
            l.h.our_games.from_saturn = dict(test_lobby_people.GAMES)
        else:
            l.h.client_games = dict(test_lobby_people.GAMES)    # OLD_HELPER's
        return c

    def disc(self, c, op, a=0, b=0, rep=None):
        return c("disc %d %d %X %s" % (op, a, b, (rep or report()).hex()))

    def test_game_join_answer_and_op_22_with_a_report(self):
        a, b = self.people("ADA", "BEN")
        ca, cb = self.client(a), self.client(b)
        self.advance(1.0)
        self.assertEqual(ca("do %d 0 0" % sb.RO_CREATE).split()[1], "0")
        self.assertEqual(self.disc(ca, sb.RO_GAME, 0, BM), "0 0")
        self.assertEqual(ca.sent[-1], (sb.T_ROOM_DO, struct.pack(">BBI", sb.RO_GAME, 0, BM) + report()))
        self.assertEqual(a.versions.my_pick(BM), (sb.PK_OK, V1))
        self.advance(2.5)
        rid = a.rooms.mine
        self.assertEqual(self.disc(cb, sb.RO_JOIN, b.rooms.screen.handle(rid)), "0 0")
        self.advance(1.0)
        self.seated(a, "ADA", "BEN")
        self.assertEqual(self.disc(cb, sb.RO_DISC, rep=report(2)), "0 0")
        self.assertEqual(b.versions.my_pick(BM), (sb.PK_NO_CARD, None))
        self.assertEqual(cb("do %d 0 0" % sb.RO_LEAVE), "0 0")
        self.advance(1.0)
        a.rooms.invite(b.hid)
        self.advance(1.0)
        self.assertEqual(self.disc(cb, sb.RO_ANSWER, b.rooms.screen.handle(rid), 1), "0 0")
        self.advance(1.0)
        self.assertEqual(a.versions.pick_of(b.hid, BM), (sb.PK_OK, V1))

    def test_a_refusal_is_minus_1_with_its_code(self):
        a, = self.people("ADA")
        c = self.client(a)
        self.assertEqual(self.disc(c, sb.RO_JOIN, 77), "-1 %d" % sb.E_NO_ROOM)
        self.assertEqual(c("do %d 0 0" % sb.RO_DISC), "-1 %d" % sb.E_BAD_BODY)  # op 22 with nothing after it

    def test_an_unanswered_one_is_sent_three_times_with_one_seq_and_is_never_stepped(self):
        a, = self.people("ADA")
        c = self.client(a)
        c("step 1")
        c.mute = True
        n = len(c.sent)
        self.assertEqual(self.disc(c, sb.RO_DISC), "-1 256")                    # no answer, not 258: pending
        self.assertEqual((len(c.sent) - n, len(set(c.seqs[n:]))), (3, 1))
        c.mute = False
        self.assertEqual(self.disc(c, sb.RO_DISC, rep=report(1)), "0 0")
        self.assertNotEqual(c.seqs[-1], c.seqs[-2])

    def test_a_request_without_a_report_is_the_bytes_it_was(self):
        a, = self.people("ADA")
        c = self.client(a)
        c("do %d 1 A0B0C0D" % sb.RO_CREATE)
        self.assertEqual(c.sent[-1], (sb.T_ROOM_DO, bytes([sb.RO_CREATE, 1, 0x0A, 0x0B, 0x0C, 0x0D])))


class GameChange(Versions):
    """The host picks another game: each player's menu says what it has, or its time to say so ends."""

    LIST = TWO

    def setUp(self):
        super(GameChange, self).setUp()
        self.addCleanup(setattr, sb, "START_COUNT_S", sb.START_COUNT_S)
        sb.START_COUNT_S = 5.0
        self.ls = a, b, c = self.people("ADA", "BEN", "CAT")
        self.do(a, sb.RO_CREATE)
        self.do(a, sb.RO_GAME, b=DH, disc=OTHER_GAME)
        self.advance(2.5)
        for l in (b, c):
            self.join(l, a, OTHER_GAME)
        self.do(a, sb.RO_GAME, b=BM, disc=V2)
        self.advance(0.5)

    def test_a_seated_player_keeps_its_seat_while_it_is_asked_and_the_start_waits(self):
        a, b, c = self.ls
        self.seated(a, "ADA", "BEN", "CAT")
        self.do(b, sb.RO_DISC, disc=V2)
        self.do(a, sb.RO_START)
        self.advance(6.0)
        self.assertEqual((a.rooms.room().phase, self.news(a)[0]), (sb.PH_IDLE, "Checking CAT's disc"))
        self.do(c, sb.RO_DISC, disc=V2)
        self.advance(1.0)
        self.assertEqual((a.rooms.room().phase, len(a.rooms.room().start["plays"])), (sb.PH_LOADING, 3))

    def test_the_one_who_never_answers_is_named_and_the_host_starts_without_it(self):
        a, b, c = self.ls
        self.do(b, sb.RO_DISC, disc=V2)
        self.do(a, sb.RO_START)
        self.advance(sb.PICK_WAIT_S + 1)
        self.assertEqual(self.news(a), ("No answer from CAT",) * 2)
        self.assertEqual((a.rooms.room().count_end, a.rooms.room().phase), (None, sb.PH_IDLE))      # the host decides
        self.seated(a, "ADA", "BEN")
        self.do(a, sb.RO_START)
        self.advance(6.0)
        self.assertEqual([h for h in a.rooms.room().start["plays"] if h], [a.hid, b.hid])

    def test_a_late_answer_seats_it_again(self):
        a, b, c = self.ls
        self.do(b, sb.RO_DISC, disc=V2)
        self.advance(sb.PICK_WAIT_S + 1)
        self.seated(a, "ADA", "BEN")
        self.do(c, sb.RO_DISC, disc=V2)
        self.advance(1.0)
        self.seated(a, "ADA", "BEN", "CAT")

    def test_one_that_answers_with_another_version_stops_the_count(self):
        a, b, c = self.ls
        self.do(b, sb.RO_DISC, disc=V2)
        self.do(a, sb.RO_START)
        self.advance(1.0)
        self.do(c, sb.RO_DISC, disc=V1)
        self.advance(8.0)
        self.assertEqual((a.rooms.room().count_end, a.rooms.room().phase), (None, sb.PH_IDLE))
        self.assertEqual(self.news(a)[0], "CAT needs to update SATURN BOMBERMAN")
        self.seated(a, "ADA", "BEN")

    def test_a_player_away_from_its_menu_has_longer_and_not_for_ever(self):
        a, b, c = self.ls
        self.do(b, sb.RO_DISC, disc=V2)
        c.presence.loading = True                                                # on its way back from the game before
        c._info_all()
        self.advance(sb.PICK_WAIT_S + 5)
        self.seated(a, "ADA", "BEN", "CAT")
        self.advance(sb.PICK_MAX_S - sb.PICK_WAIT_S)
        self.seated(a, "ADA", "BEN")
        self.assertEqual(self.news(a)[0], "No answer from CAT")

    def test_a_host_that_never_answers(self):
        a, b, c = self.ls
        self.do(b, sb.RO_DISC, disc=V2)
        self.do(a, sb.RO_GAME, b=DH, disc=OTHER_GAME)
        a.versions.reports.clear()
        a.rooms.set_game(BM)                                            # from its page: its menu should say, and does not
        self.advance(sb.PICK_WAIT_S + 2)
        self.seated(a)
        self.assertEqual((self.news(a)[0], self.news(b)[0]), ("Your card did not answer", "No answer from ADA"))

    def test_the_host_goes_back_to_a_game_everyone_has(self):
        a, b, c = self.ls
        self.do(c, sb.RO_DISC, disc=V1)
        self.advance(1.0)
        self.do(a, sb.RO_GAME, b=DH, disc=OTHER_GAME)
        self.advance(1.0)
        self.assertEqual(sorted(x for x in self.seats(a) if x), ["ADA", "BEN", "CAT"])
        self.assertEqual(self.bits(a, c), 0)


class AtLoad(Versions):
    """Play starts only with discs that sent the same ids, each what it was reported to be."""

    DISC = 0x5F | sb.CAP_ROSTER | sb.CAP_DEBUG | sb.CAP_MENU_RETURN       # a game disc its menu launched

    def boots(self, l, pair, caps=DISC):
        """l's Saturn is in Bomberman's switchboard; pair: what the disc sends, None: no ids."""
        title = b"SATURN BOMBERMAN"
        l.call = l.h.new_call()
        self.ask(l.h, l.call, sb.T_HELLO, bytes([5]) + struct.pack(">II", caps, BM) + bytes([len(title)]) + title +
                 (struct.pack(">II", *pair) if pair else b""), sb.T_WELCOME)

    def poll(self, l):
        t, _, body = sb.Decoder().feed(l.h.handle(l.call, sb.T_POLL, 7, b"\0\0"))[0]
        return t, bytes(body)

    def start(self, rows, *discs, **k):
        """The host's room with one player per disc report, started; k: watch, the names that watch."""
        self.fresh()
        sb.ROOM_PROGRAMS = rows
        ls = self.people(*["ADA", "BEN", "CAT"][:len(discs)])
        self.host(ls[0], discs[0])
        for l, d in zip(ls[1:], discs[1:]):
            self.join(l, ls[0], d, watch=int(l.name in k.get("watch", ())))
        self.do(ls[0], sb.RO_START)
        self.advance(1.0)
        return ls

    def playing(self, *ls):
        sids = {l.ls.sid if l.ls else None for l in ls}
        return len(sids) == 1 and None not in sids

    def test_the_same_discs_play(self):
        for rows, discs in ((ONE, (V1,) * 3), (TWO, (V2,) * 3), (ONE, (V1, None, V1)), ({}, (None,) * 3)):
            ls = self.start(rows, *discs)
            for l in ls:
                self.boots(l, discs[0] or V1)
            self.advance(2.0)
            self.assertTrue(self.playing(*ls), rows)
            self.assertEqual({self.poll(l)[0] for l in ls}, {sb.T_START})

    def test_an_empty_list_starts_discs_that_differ_as_it_always_did(self):
        ls = self.start({}, None, None)
        self.boots(ls[0], V1)
        self.boots(ls[1], V2)
        self.advance(2.0)
        self.assertTrue(self.playing(*ls))

    def test_two_that_differ_go_back_and_the_next_start_does_not_load_them_again(self):
        a, b, c = self.start(ONE, V1, None, V1)                         # BEN's menu cannot say
        self.boots(a, V1)
        with self.assertLogs("sbhelper", "WARNING") as logs:
            self.boots(b, DEV)
            self.advance(1.0)
        self.assertIn("NOT THE SAME DISC: ADA disc D0000001 build B0000001, BEN disc D0000009 build B0000009",
                      "\n".join(logs.output))
        self.assertEqual((a.rooms.room().phase, a.rooms.our_start.current, b.rooms.our_start.current, c.partner.want), (sb.PH_IDLE, None, None, 0))
        self.assertFalse(self.playing(a, b))
        self.assertEqual(self.poll(b)[1][:5], struct.pack(">IB", sb.LOBBY_PICK, sb.LOAD_RETURN))    # back to its menu
        self.assertEqual(self.news(a)[0], "BEN has another version")
        self.assertEqual(self.news(b)[0], "ADA has another version")
        self.seated(a, "ADA", "CAT")
        b.h, b.call = self.menu(b)                                      # off that disc: what it sent is remembered
        self.advance(2.0)
        self.seated(a, "ADA", "CAT")
        self.do(a, sb.RO_START)
        self.advance(1.0)
        self.assertEqual([h for h in a.rooms.room().start["plays"] if h], [a.hid, c.hid])

    def test_a_player_who_joins_again_is_looked_at_again(self):
        a, b, c = self.start(ONE, V1, None, V1)
        self.boots(a, V1)
        self.boots(b, DEV)
        self.advance(1.0)
        b.h, b.call = self.menu(b)
        self.do(b, sb.RO_LEAVE)
        self.advance(1.0)
        self.join(b, a, None)
        self.seated(a, "ADA", "BEN", "CAT")

    def test_a_disc_that_is_not_its_stamp_is_out_until_another_stamp_is_reported(self):
        for who in (0, 1):
            ls = self.start(TWO, V2, V2, V2)
            a, b, c = ls
            bad = ls[who]
            with self.assertLogs("sbhelper", "WARNING") as logs:
                for l in ls:
                    self.boots(l, V1 if l is bad else V2)
                self.advance(1.0)
            self.assertIn("reported as disc D0000001 build B0000002", "\n".join(logs.output))
            self.assertEqual((a.rooms.room().phase, self.playing(*ls)), (sb.PH_IDLE, False))
            for l in ls:
                l.h, l.call = self.menu(l)
            self.advance(2.0)
            self.seated(a, *([] if bad is a else ["ADA", "CAT"]))
            self.assertEqual(self.news(bad)[0], "Your disc has changed: make it again")
            if bad is b:
                self.assertEqual(self.news(a)[0], "BEN needs to make SATURN BOMBERMAN again")
            self.do(bad, sb.RO_DISC, disc=V2)                           # the same stamp again changes nothing
            self.advance(1.0)
            self.assertNotIn(bad.name, self.seats(a)[:a.rooms.seating.used(a.rooms.room())])
            self.do(bad, sb.RO_DISC, disc=V1 if bad is b else V3)
            self.advance(1.0)
            self.assertNotEqual(a.versions.pick_of(bad.hid, BM)[0], sb.PK_BAD)
            self.do(bad, sb.RO_DISC, disc=V2)
            self.advance(1.0)
            self.assertIn(bad.name, self.seats(a)[:a.rooms.seating.used(a.rooms.room())])

    def test_discs_that_are_the_same_and_not_what_was_reported_do_not_play(self):
        """The whole path between two helpers: stamps V2, discs that both send V1."""
        a, b = ls = self.start(TWO, V2, V2)
        self.assertEqual(a.versions.claims, {a.hid: V2, b.hid: V2})
        with self.assertLogs("sbhelper", "WARNING") as logs:
            for l in ls:
                self.boots(l, V1)
            self.advance(1.0)
        said = "disc D0000001 build B0000001 (reported as disc D0000001 build B0000002)"
        self.assertTrue([m for m in logs.output if "NOT THE SAME DISC" in m and "ADA " + said in m and "BEN " + said in m])
        self.assertEqual((a.rooms.room().phase, a.rooms.our_start.current, b.rooms.our_start.current), (sb.PH_IDLE, None, None))
        self.assertFalse(self.playing(a, b))
        for l in ls:
            self.assertEqual(self.poll(l)[1][:5], struct.pack(">IB", sb.LOBBY_PICK, sb.LOAD_RETURN))
            l.h, l.call = self.menu(l)
            self.do(l, sb.RO_DISC, disc=V2)                             # the same stamps again
        self.advance(1.0)
        self.seated(a)
        self.do(a, sb.RO_START, want=sb.T_ERROR)
        for l in ls:
            self.assertEqual(self.news(l)[0], "Your disc has changed: make it again")
            self.do(l, sb.RO_DISC, disc=V1)                             # made again, or the card read again
        self.advance(1.0)
        self.seated(a, "ADA", "BEN")
        self.do(a, sb.RO_START)
        self.advance(1.0)
        for l in ls:
            self.boots(l, V1)
        self.advance(2.0)
        self.assertTrue(self.playing(a, b))

    def test_an_old_game_disc_id_from_before_the_start_does_not_count(self):
        a, b = self.start(ONE, V1, V1)
        b.peers[a.hid].disc = a.peers[b.hid].disc = None
        self.assertIsNone(a.versions.sent(b.hid, BM))
        a.rooms.our_start.end_game()
        a.peers[b.hid].disc = (BM, V1, (0, 0))                          # what BEN's disc sent a game ago
        self.advance(1.0)
        self.do(a, sb.RO_START)
        self.assertIsNone(a.versions.sent(b.hid, BM))

    def test_a_watcher_who_differs_leaves_the_start_and_the_others_play(self):
        a, b, c = self.start(ONE, V1, V1, None, watch=("CAT",))
        self.assertEqual(a.rooms.room().start["watchers"], [c.hid])
        self.boots(c, DEV)
        self.boots(a, V1)
        self.advance(1.0)
        self.assertEqual((a.rooms.room().phase, a.rooms.room().start["watchers"], c.rooms.our_start.current), (sb.PH_LOADING, [], None))
        self.assertEqual(self.news(a)[0], "CAT has another version")
        self.boots(b, V1)
        self.advance(1.0)
        self.assertTrue(self.playing(a, b))
        self.assertEqual(self.poll(c)[0], sb.T_LOAD)

    def test_a_disc_that_never_says_what_it_is_ends_with_the_host_deciding(self):
        a, b, c = self.start(ONE, V1, V1, V1)
        for l, pair in ((a, V1), (b, V1), (c, None)):
            self.boots(l, pair)
        self.advance(sb.START_LOAD_S - 5)
        self.assertEqual((a.rooms.room().phase, self.playing(a, b)), (sb.PH_LOADING, False))
        self.advance(6.0)
        self.assertEqual((a.rooms.room().phase, self.news(a)[0]), (sb.PH_WAITING, "No answer from CAT"))
        self.do(a, sb.RO_DECIDE, sb.DEC_GO)
        self.advance(1.0)
        self.assertTrue(self.playing(a, b))
        self.assertEqual((c.rooms.our_start.current, c.ls.sid), (None, None))

    def test_a_silent_watcher_is_left_out_and_nobody_is_asked(self):
        a, b, c = self.start(ONE, V1, V1, V1, watch=("CAT",))
        for l, pair in ((a, V1), (b, V1), (c, None)):
            self.boots(l, pair)
        self.advance(sb.START_LOAD_S + 1)
        self.assertEqual(a.rooms.room().start["watchers"], [])
        self.assertTrue(self.playing(a, b))

    def test_the_hosts_own_disc_that_never_says(self):
        a, b = self.start(ONE, V1, V1)
        self.boots(a, None)
        self.boots(b, V1)
        self.advance(sb.START_LOAD_S + 1)
        self.assertEqual(self.news(b)[0], "No answer from ADA")
        self.do(a, sb.RO_DECIDE, sb.DEC_GO)
        self.advance(1.0)
        self.assertEqual((a.rooms.room().phase, self.playing(a, b)), (sb.PH_IDLE, False))

    def test_one_that_loads_after_the_host_went_without_it_ends_nobodys_game(self):
        a, b, c = self.start(ONE, V1, V1, None)
        self.boots(a, V1)
        self.boots(b, V1)
        self.advance(sb.START_LOAD_S + 1)
        self.do(a, sb.RO_DECIDE, sb.DEC_GO)
        self.advance(1.0)
        self.assertTrue(self.playing(a, b))
        self.boots(c, DEV)
        self.advance(1.0)
        self.assertTrue(self.playing(a, b))
        self.assertIsNone(c.rooms.our_start.current)

    def test_a_lite_room_with_the_same_disc_starts_without_loading_it_again(self):
        self.fresh()
        a, b = self.people("ADA", "BEN")
        for l, pair in ((a, V1), (b, V1)):
            l.h.our_games.from_saturn = None
            self.boots(l, pair, LITE & ~sb.CAP_SAVE)
        self.advance(2.0)
        a.rooms.create()
        a.rooms.set_game(BM)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.advance(1.0)
        self.seated(a, "ADA", "BEN")
        a.rooms.host_start.press()
        self.advance(1.0)
        self.assertTrue(self.playing(a, b))                             # already on the disc, whose ids are known

    def test_a_lite_player_with_another_disc_does_not_sit(self):
        self.fresh()
        a, b = self.people("ADA", "BEN")
        for l, pair in ((a, V1), (b, DEV)):
            l.h.our_games.from_saturn = None
            self.boots(l, pair, LITE)
        self.advance(2.0)
        a.rooms.create()
        a.rooms.set_game(BM)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.advance(1.0)
        self.seated(a, "ADA")
        self.assertEqual(self.news(b)[0], "ADA has another version")


class Said(AtLoad):
    """The log, the players' page and --allow-unknown-disc."""

    def test_one_line_per_player_at_the_start_with_the_version_in_words(self):
        a, b = self.start(THREE, V2, V2)
        with self.assertLogs("sbhelper", "INFO") as logs:
            for l in (a, b):
                self.boots(l, V2)
            self.advance(1.0)
        for who in ("P1 ADA", "P2 BEN"):
            line = "%s: disc D0000001 build B0000002, Game v0.9, lobby 1.2, newest 1.3 (its Saturn's)" % who
            self.assertEqual(sum(1 for m in logs.output if line in m), 2, logs.output)      # once on each helper
        self.assertEqual(a.versions.words(BM, V3), "Game v0.9, lobby 1.3")
        self.assertEqual(a.versions.words(BM, DEV), "a version not on the list, newest 1.3")
        sb.ROOM_PROGRAMS = GONE
        self.assertEqual(a.versions.words(BM, V1), "Game v0.9, lobby 1.1, newest 1.2 (retired)")
        self.assertEqual(a.versions.words(DH, V1), "")

    def shown(self, l):
        st = sb.Companion(l.h).state()[0]["room"]
        return {p["name"]: p.get("disc") for p in st["seats"] + st["watching"] if "name" in p}

    def test_the_page_says_each_members_version_and_what_is_wrong(self):
        sb.ROOM_PROGRAMS = TWO
        a, b, c = self.people("ADA", "BEN", "CAT")
        self.host(a, V2)
        self.join(b, a, V1)
        self.join(c, a, None)
        self.assertEqual(self.shown(a), {
            "ADA": "Game v0.9, lobby 1.2",
            "BEN": "Game v0.9, lobby 1.1, newest 1.2. BEN needs to update SATURN BOMBERMAN",
            "CAT": "CAT needs to update the card in the Card Manager"})
        self.assertEqual(self.shown(b)["BEN"], "Game v0.9, lobby 1.1, newest 1.2. You need to update SATURN BOMBERMAN")
        sb.ROOM_PROGRAMS = {}
        self.assertEqual(set(self.shown(a).values()), {None})

    def test_an_unknown_disc_sits_only_with_the_switch_and_each_use_is_logged(self):
        for on in (False, True):
            self.fresh()
            sb.ROOM_PROGRAMS = TWO
            a, b, c = self.people("ADA", "BEN", "CAT")
            for l in (a, b, c):
                l.versions.allow_unknown = l.versions.allow_unknown or on
            log = self.assertLogs("sbhelper", "WARNING") if on else mock.MagicMock()
            with log as logs:
                self.host(a, V2)
                self.join(b, a, None)
                self.join(c, a, V1)
                self.advance(1.0)
            self.seated(a, *(["ADA", "BEN"] if on else ["ADA"]))            # CAT's is known, and differs
            if on:
                said = [m for m in logs.output if "--allow-unknown-disc: room" in m and "BEN's disc" in m]
                self.assertEqual(len(said), 2)                              # the host's helper and its own
                with self.assertLogs("sbhelper", "WARNING") as logs:
                    self.do(a, sb.RO_START)
                    self.advance(1.0)
                self.assertTrue([m for m in logs.output if "BEN's disc" in m])

    def test_the_switch_leaves_the_check_at_load_and_a_wrong_stamp_alone(self):
        self.fresh()
        sb.ROOM_PROGRAMS = TWO
        a, b = self.people("ADA", "BEN")
        for l in (a, b):
            l.versions.allow_unknown = True
        self.host(a, V2)
        self.join(b, a, None)
        self.do(a, sb.RO_START)
        self.advance(1.0)
        self.boots(a, V2)
        self.boots(b, V1)
        self.advance(1.0)
        self.assertEqual((a.rooms.room().phase, self.playing(a, b)), (sb.PH_IDLE, False))
        self.seated(a, "ADA")
        self.do(b, sb.RO_DISC, disc=V2)
        b.h, b.call = self.menu(b)
        self.advance(2.0)
        self.do(a, sb.RO_START)
        self.advance(1.0)
        self.boots(a, V2)
        self.boots(b, V1)
        self.advance(1.0)
        b.h, b.call = self.menu(b)
        self.advance(2.0)
        self.seated(a, "ADA")
        self.assertEqual(self.news(b)[0], "Your disc has changed: make it again")

    def test_with_the_switch_an_old_host_is_joined(self):
        sb.ROOM_PROGRAMS = TWO
        a, b = self.people("ADA", "BEN")
        self.host(a, V1)
        a.versions.send = lambda *x, **k: None                          # it says nothing, as an old helper
        b.peers[a.hid].picks.clear()
        self.advance(sb.OLD_HOST_S + sb.ROOM_S)
        rid = self.room_of(b, a).rid
        self.do(b, sb.RO_JOIN, b.rooms.screen.handle(rid), 0, V1, want=sb.T_ERROR)
        b.versions.allow_unknown = True
        self.do(b, sb.RO_JOIN, b.rooms.screen.handle(rid), 0, V1)

    def test_the_switch_is_off_unless_given(self):
        self.assertFalse(sb.build_parser().parse_args([]).allow_unknown_disc)
        self.assertTrue(sb.build_parser().parse_args(["--allow-unknown-disc"]).allow_unknown_disc)
        a, = self.people("ADA")
        self.assertFalse(a.versions.allow_unknown)


for _n in [n for n in dir(AtLoad) if n.startswith("test_")]:
    setattr(Said, _n, None)             # AtLoad's own tests are not run again


class SaveMoves(AtLoad):
    """The check at load beside a save that is moving (test_rooms.SaveWait): neither loosens nor hurries the other."""

    EXTRA = 2 * 11468 / 400.0

    def started(self, *discs, **k):
        ls = self.start(ONE, *discs, **k)
        self.t0, self.said = ls[0].rooms.room().start_t, []
        self.ls = ls
        return ls

    def step(self, dt=0.25, skip=()):
        super(SaveMoves, self).step(dt, skip)
        r = self.ls[0].rooms.room() if getattr(self, "ls", None) else None
        if r is not None and r.news[1] and self.said[-1:] != [r.news[1]]:
            self.said.append(r.news[1])

    def saving(self, a):
        """The host's Saturn is still sending its save up."""
        a.save_total, a.save_due = 11468, True

    def at(self, secs):
        self.advance(self.t0 + secs - self.clock.t)

    def asked(self, a):
        return a.rooms.room().phase == sb.PH_WAITING

    def test_a_console_in_the_game_whose_disc_said_nothing_is_not_loaded(self):
        a, b, c = self.started(V1, V1, V1)
        for l, pair in ((a, V1), (b, V1), (c, None)):
            self.boots(l, pair)
        self.advance(1.0)
        c.set_local(where=sb.W_PLAYING, partner=a.hid)                  # some lockstep host let it in
        self.advance(1.0)
        r = a.rooms.room()
        self.assertTrue(a.rooms.start_loading.ready(c.hid, r.start, r.start_t))
        self.assertEqual(a.rooms.start_loading.missing(r), [c.hid])
        self.assertEqual(r.mflags[c.hid] & (sb.M_LOADED | sb.M_LOADING), sb.M_LOADING)
        self.assertFalse(self.playing(a, b))
        self.at(sb.START_LOAD_S + 1)
        self.assertEqual((self.asked(a), r.news[1]), (True, "No answer from CAT"))

    def test_a_console_in_the_game_whose_disc_differs_ends_the_start(self):
        a, b, c = self.started(V1, V1, None)
        for l, pair in ((a, V1), (b, V1), (c, None)):
            self.boots(l, pair)
        self.advance(1.0)
        c.set_local(where=sb.W_PLAYING, partner=a.hid)
        self.advance(1.0)
        c.set_disc(BM, DEV, (0, 0))
        self.advance(1.0)
        self.assertEqual((a.rooms.room().phase, a.rooms.room().news[1]), (sb.PH_IDLE, "CAT has another version"))

    def test_a_disc_that_says_nothing_is_asked_about_at_60_s_whatever_the_save(self):
        a, b, c = self.started(V1, V1, V1)
        for l, pair in ((a, V1), (b, V1), (c, None)):
            self.boots(l, pair)
        self.saving(a)
        self.at(sb.START_LOAD_S - 1)
        self.assertEqual((a.rooms.room().start["save_s"], self.asked(a)), (self.EXTRA, False))
        self.at(sb.START_LOAD_S + 1)
        self.assertEqual((self.asked(a), self.said[-1]), (True, "No answer from CAT"))
        self.assertNotIn("Sending ADA's save", self.said)
        self.do(a, sb.RO_DECIDE, sb.DEC_WAIT)
        self.advance(sb.START_LOAD_S - 1)
        self.assertFalse(self.asked(a))
        self.advance(2.0)
        self.assertTrue(self.asked(a))

    def test_a_disc_that_came_in_late_has_its_time_to_say_which_it_is(self):
        for answers in (False, True):
            a, b, c = self.started(V1, V1, V1)
            self.boots(a, V1)
            self.boots(b, V1)
            self.saving(a)
            self.at(sb.START_LOAD_S - 4)
            self.boots(c, None)
            self.at(sb.START_LOAD_S + 4)
            self.assertFalse(self.asked(a))
            self.assertNotIn("Sending ADA's save", self.said)           # the disc is what play waits for
            if answers:
                c.set_disc(BM, V1, (0, 0))
            self.at(sb.START_LOAD_S + 8)
            self.assertEqual(self.asked(a), not answers)
            self.assertEqual("No answer from CAT" in self.said, not answers)

    def test_a_silent_watcher_does_not_bring_the_question_about_the_others_forward(self):
        a, b, c = self.started(V1, V1, V1, watch=("CAT",))
        self.boots(a, V1)
        self.boots(c, None)
        self.saving(a)
        self.at(sb.START_LOAD_S + 1)
        self.assertEqual((a.rooms.room().start["watchers"], self.asked(a)), ([], False))
        self.at(sb.START_LOAD_S + self.EXTRA - 1)
        self.assertFalse(self.asked(a))                                 # BEN's disc may still come
        self.at(sb.START_LOAD_S + self.EXTRA + 1)
        self.assertTrue(self.asked(a))

    def test_a_disc_that_differs_is_said_over_the_saves_line(self):
        a, b, c = self.started(V1, V1, None, watch=("CAT",))
        self.boots(a, V1)
        self.boots(b, V1)
        self.saving(a)
        self.at(sb.START_LOAD_S + 2)
        self.assertEqual(self.said[-1], "Sending ADA's save")
        self.boots(c, DEV)
        self.advance(1.0)
        self.assertEqual((self.said[-1], self.news(b)[0]), ("CAT has another version",) * 2)

    def test_the_saves_line_waits_until_the_discs_has_been_read(self):
        a, b, c = self.started(V1, V1, None, watch=("CAT",))
        self.boots(a, V1)
        self.boots(b, V1)
        self.saving(a)
        self.at(sb.START_LOAD_S - 2)
        self.boots(c, DEV)
        self.at(sb.START_LOAD_S + 5)
        self.assertEqual(self.said[-1], "CAT has another version")
        self.at(sb.START_LOAD_S + sb.NEWS_S)
        self.assertEqual(self.said[-1], "Sending ADA's save")


for _n in [n for n in dir(AtLoad) if n.startswith("test_")]:
    setattr(SaveMoves, _n, None)


AO = "d56f850e6a1fc94dcfca74eef422966eec2b81e2"


def ao_helper():
    """sbhelper.py as AO had it before room versions (SB_AO_HELPER: a file instead), as a module; None: not here."""
    path = os.environ.get("SB_AO_HELPER")
    if not path:
        try:
            got = subprocess.run(["git", "show", AO + ":online/helper/sbhelper.py"], cwd=test_lobby.REPO,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
        except (OSError, subprocess.CalledProcessError):        # no git (py37.sh's container), or a shallow clone
            return None
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False) as f:
            f.write(got.stdout)
        path = f.name
    spec = importlib.util.spec_from_file_location("sbhelper_ao", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if not os.environ.get("SB_AO_HELPER"):
        os.unlink(path)
    m.START_COUNT_S = 0
    return m


class OldHelper(Versions):
    """Against the helper AO has today, as the host and as a guest."""

    @classmethod
    def setUpClass(cls):
        cls.ao = ao_helper()
        if cls.ao is None:
            if os.environ.get("CI"):        # a runner has git: a skip there hid these tests behind a shallow checkout
                raise RuntimeError("no AO helper on a runner: git show %s needs the whole history" % AO[:9])
            raise unittest.SkipTest("no AO helper here (git show %s, or SB_AO_HELPER)" % AO[:9])

    def make(self, name, *a, **k):
        with mock.patch.object(test_lobby, "sb", self.ao if name.startswith("OLD") else sb):
            return super(OldHelper, self).make(name, *a, **k)

    def menu(self, l, *a, **k):
        with mock.patch.object(test_lobby_people, "sb", self.ao if l.name.startswith("OLD") else sb):
            return super(OldHelper, self).menu(l, *a, **k)

    def together(self, host, guest, rows, hdisc=V1):
        self.fresh()
        sb.ROOM_PROGRAMS = rows
        a, b = self.people(host, guest)
        self.host(a, hdisc)
        return a, b

    def test_an_old_guest_plays_as_today_with_an_empty_list_and_with_one(self):
        for rows in ({}, ONE):
            a, b = self.together("NEW", "OLDIE", rows)
            self.join(b, a, None)
            self.advance(sb.PICK_WAIT_S + 2)
            self.seated(a, "NEW", "OLDIE")
            self.do(a, sb.RO_START)
            self.advance(1.0)
            self.assertEqual([getattr(l, "partner", l).want for l in (a, b)], [BM, BM])       # an older helper has none

    def test_an_old_host_is_played_with_as_today_with_an_empty_list_and_with_one(self):
        for rows in ({}, ONE):
            a, b = self.together("OLDIE", "NEW", rows, hdisc=None)
            self.join(b, a, V1)
            self.advance(sb.PICK_WAIT_S + 2)
            self.seated(a, "OLDIE", "NEW")
            self.do(a, sb.RO_START)
            self.advance(1.0)
            self.assertEqual([getattr(l, "partner", l).want for l in (a, b)], [BM, BM])       # an older helper has none

    def test_an_old_guest_does_not_sit_once_two_are_out_and_reads_it_as_news(self):
        a, b = self.together("NEW", "OLDIE", TWO)
        self.join(b, a, None)
        self.advance(1.0)
        self.seated(a, "NEW")
        self.assertEqual((self.news(a)[0], self.news(b)[0]), ("OLDIE's DreamPi or PC is out of date",) * 2)
        b._send(sb.D_ROOM_REQ, struct.pack(">IBB", a.rooms.mine, sb.RQ_TAKE, 3), b.peers[a.hid])
        self.advance(1.0)
        self.seated(a, "NEW")

    def test_an_old_host_is_refused_once_two_are_out(self):
        a, b = self.together("OLDIE", "NEW", TWO, hdisc=None)
        self.advance(sb.OLD_HOST_S + sb.ROOM_S)
        got = self.do(b, sb.RO_JOIN, b.rooms.screen.handle(self.room_of(b, a).rid), 0, V1, want=sb.T_ERROR)
        self.assertEqual((got[0], self.news(b)[0]), (sb.E_DISC, "OLDIE's DreamPi or PC is out of date"))
        self.advance(1.0)
        self.assertNotIn(b.hid, a.rooms.room().members)

    def test_an_old_host_joined_before_it_is_known_to_be_one_is_left_again(self):
        a, b = self.together("OLDIE", "NEW", TWO, hdisc=None)
        self.do(b, sb.RO_JOIN, b.rooms.screen.handle(self.room_of(b, a).rid), 0, V1)
        self.advance(sb.OLD_HOST_S + 2 * sb.ROOM_S)
        self.assertEqual((b.rooms.mine, self.news(b)[0]), (None, "OLDIE's DreamPi or PC is out of date"))
        self.assertNotIn(b.hid, a.rooms.room().members)

    def change(self):
        """b joined an old host's room with another game, which then picks the listed one."""
        a, b = self.together("OLDIE", "NEW", TWO, hdisc=None)
        a.rooms.set_game(DH)
        self.advance(2.5)
        self.join(b, a, OTHER_GAME)
        a.rooms.set_game(BM)
        self.advance(1.0)
        self.assertIn(b.hid, a.rooms.room().members)
        return a, b

    def test_an_old_host_that_starts_such_a_game_is_left_and_nothing_loads(self):
        a, b = self.change()
        self.do(a, sb.RO_START)
        for _ in range(32):                                             # until it is known to be old, and after
            self.advance(0.25)
            self.assertEqual(b.partner.want, 0)
        self.assertEqual((b.rooms.mine, self.news(b)[0]), (None, "OLDIE's DreamPi or PC is out of date"))
        self.assertNotIn(b.hid, a.rooms.room().members)

    def test_an_old_host_that_only_picks_it_is_left_too(self):
        a, b = self.change()
        self.advance(sb.PICK_WAIT_S + 2)
        self.assertEqual((b.rooms.mine, self.news(b)[0]), (None, "OLDIE's DreamPi or PC is out of date"))

    def test_the_longest_name_is_whole_on_the_saturn(self):
        name = "OLD123456789"
        said, short = "%s's DreamPi or PC is out of date" % name, "Update %s's DreamPi or PC" % name
        a, b = self.together("NEW", name, TWO)
        self.join(b, a, None)
        self.advance(1.0)
        self.assertEqual((a.news.now()[1], self.news(a)[0], self.news(b)[0]), (said, short, short))
        a, b = self.together(name, "NEW", TWO, hdisc=None)
        self.advance(sb.OLD_HOST_S + sb.ROOM_S)
        self.do(b, sb.RO_JOIN, b.rooms.screen.handle(self.room_of(b, a).rid), 0, V1, want=sb.T_ERROR)
        self.assertEqual((b.news.now()[1], self.news(b)[0]), (said, short))

    def test_an_old_helper_on_a_lite_disc_is_known_by_what_its_disc_sent(self):
        a, b = self.together("NEW", "OLDIE", TWO)
        b.set_local(game=BM)
        b.set_disc(BM, V1, (0, 0))
        self.advance(1.0)
        self.join(b, a, None)
        self.advance(1.0)
        self.seated(a, "NEW", "OLDIE")


if __name__ == "__main__":
    unittest.main()
