#!/usr/bin/env python3
"""A player on another disc of the room's game (the same title, another id) reads who needs which disc, and the others read it
too: a disc this helper knows that is not on the list (ROOM_PROGRAMS) is an older one. Every other lack reads as before.
/usr/bin/python3 -m unittest -v test_older_disc"""

import struct
import unittest
from unittest import mock

import test_lite
import test_remade_discs
import test_room_versions
import test_rooms

sb = test_rooms.sb
TITLE = "SATURN BOMBERMAN"
OLD, NEW = test_remade_discs.REMADE[TITLE]
OLDEST, UNKNOWN, WINTER_HEAT = 0x20EB4DDD, 0x12345678, test_rooms.WH4
YOU_NEED, C_NEEDS, A_NEEDS = "You need the new disc", "C needs the new disc", "A needs the new disc"
YOU_MATCH, C_MATCHES = "You need the same disc", "C needs the same disc"
YOU_LACK, C_LACKS = "You don't have SATURN BOMBERMAN", "C doesn't have SATURN BOMBERMAN"


class OtherDisc(test_rooms.Rooms):
    people, join = test_remade_discs.RemadeDiscs.people, test_remade_discs.RemadeDiscs.join
    fresh = test_room_versions.Versions.fresh

    def setUp(self):
        super().setUp()
        self.on_the_list(NEW)

    def on_the_list(self, *games):
        rows = mock.patch.dict(sb.ROOM_PROGRAMS, {g: ((1, 2, 3, "newest", "v1", "1.0"),) for g in games}, clear=True)
        rows.start()
        self.addCleanup(rows.stop)

    def room(self, host, other, title=TITLE, lite=False):
        """A hosts, B has the same disc, C the other one. lite: C's console is on it and lists nothing."""
        self.fresh()
        a, b, c = self.people(TITLE, host, host, other)
        test_rooms.lists(c, {other: title})
        if lite:
            test_lite.plain(c)
            c.set_local(game=other, title=title)
        c._info_all()
        for l in (a, b):
            l.peers[c.hid].games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        a.rooms.create()
        self.assertEqual(a.rooms.set_game(host), (0, 0))
        self.join(a, b, c)
        return a, b, c

    def reads(self, a, b, c, ours, theirs):
        """On the page and on the Saturn; B hears it from the host."""
        for l, line in ((c, ours), (a, theirs)):
            self.assertEqual((l.news.now()[1], l.news.now(short=True)[1]), (line, line), l.name)
        self.assertEqual(b.news.now(short=True)[1], theirs)

    def test_a_start_says_who_needs_which_disc(self):
        for what, host, other, kw, ours, theirs in (
                ("the player's is the older one", NEW, OLD, {}, YOU_NEED, C_NEEDS),
                ("... the disc the console is on", NEW, OLD, {"lite": True}, YOU_NEED, C_NEEDS),
                ("... though the room's is one this helper does not know", UNKNOWN, OLD, {}, YOU_NEED, C_NEEDS),
                ("the player's is one this helper does not know", NEW, UNKNOWN, {"title": "Saturn Bomberman"}, YOU_MATCH, C_MATCHES),
                ("the room's is", UNKNOWN, NEW, {}, YOU_MATCH, C_MATCHES),
                ("the host's is the older one", OLD, NEW, {}, A_NEEDS, A_NEEDS),
                ("both are older", OLD, OLDEST, {}, YOU_NEED, C_NEEDS),
                ("another game", NEW, WINTER_HEAT, {"title": "WINTER HEAT"}, YOU_LACK, C_LACKS)):
            with self.subTest(what):
                a, b, c = self.room(host, other, **kw)
                self.assertEqual(a.rooms.host_start.press(), (0, 2))
                self.advance(1.0)
                self.reads(a, b, c, ours, theirs)

    def test_no_disc_of_the_title_is_on_the_list(self):
        self.on_the_list(WINTER_HEAT)
        a, b, c = self.room(NEW, OLD)
        self.assertEqual(a.rooms.host_start.press(), (0, 2))
        self.advance(1.0)
        self.reads(a, b, c, YOU_MATCH, C_MATCHES)

    def test_two_discs_on_the_list_say_nothing_of_age(self):
        self.on_the_list(NEW, OLD)
        a, b, c = self.room(NEW, OLD)
        self.assertEqual((a.rooms.who_plays.other_disc(c.hid, NEW, TITLE), c.rooms.who_plays.other_disc(c.hid, NEW, TITLE)), (0, 0))

    def test_a_menu_that_reports_no_such_disc(self):
        for other, title, ours, theirs in ((OLD, TITLE, YOU_NEED, C_NEEDS), (WINTER_HEAT, "WINTER HEAT", YOU_LACK, C_LACKS)):
            with self.subTest(title):
                a, b, c = self.room(NEW, other, title=title)
                c.versions.report(struct.pack(">BI", sb.PK_NO_GAME, NEW) + bytes(64))
                self.advance(2.0)
                self.assertEqual(c.versions.gate(c.rooms.room(), c.hid), sb.G_NO_GAME)
                self.reads(a, b, c, ours, theirs)

    def test_the_host_cannot_pick_the_game_and_reads_why(self):
        for others, line in (((NEW, OLD), C_NEEDS), ((OLD, OLD), "2 players need the new disc")):
            self.fresh()
            a, b, c = self.people(TITLE, NEW, *others)
            a.rooms.create()
            self.join(a, b, c)
            self.assertEqual(a.rooms.set_game(NEW)[0], sb.E_NOT_IN_GAME)
            self.assertEqual(a.news.now(short=True)[1], line)


if __name__ == "__main__":
    unittest.main()
