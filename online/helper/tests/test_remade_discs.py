#!/usr/bin/env python3
"""A game whose disc was made again under a new match id: a console with the old disc and one with the new never start
together, and the other one's player reads why.  Simulated internet (test_rooms).
/usr/bin/python3 -m unittest -v test_remade_discs"""

import random
import unittest
from unittest import mock

import test_lobby
import test_rooms

sb = test_lobby.sb
REMADE = {      # title: (the id until now, the new one)
    "FIGHTERS MEGAMIX": (0x39CE2DDA, 0xFD74A9D3),
    "FIGHTING VIPERS": (0x3A4F6FA5, 0x56E4E852),
    "VIRTUA FIGHTER 2": (0xD919D43A, 0x991AD689),
    "GUARDIAN HEROES": (0xC3E6AFEA, 0x3FCA5FFB),
    "DODONPACHI": (0x59DAEF15, 0xFB760DF2),
    "SATURN BOMBERMAN": (0x3BA70E21, 0x36E71D08),
}


class RemadeDiscs(test_rooms.Rooms):
    def setUp(self):
        super().setUp()
        # by match id alone: which room program each disc has is test_room_versions' subject
        rows = mock.patch.dict(sb.ROOM_PROGRAMS, clear=True)
        rows.start()
        self.addCleanup(rows.stop)

    def people(self, title, *ids):
        ls = self.group(*"ABC"[:len(ids)])
        for l, game in zip(ls, ids):
            test_rooms.lists(l, {game: title})
            l._info_all()
        for l in ls:
            for p in l.peers.values():
                p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        return ls

    def join(self, a, *others):
        self.advance(2.5)
        for l in others:
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 1 + len(others), 5, "joined")
        self.advance(1.0)

    def each(self, check):
        """check(title, the host's id, the other id) for each game, the host on the new disc and on the old one."""
        for title, (old, new) in REMADE.items():
            for host, other in ((new, old), (old, new)):
                random.seed(7)              # as setUp: with other draws a lobby may take longer to link
                with self.subTest(title, host="%08X" % host):
                    try:
                        check(title, host, other)
                    finally:
                        for l in self.all:
                            l.close()
                        self.all, self.net, self.mm = [], test_lobby.Net(), test_lobby.LocalMM(self.clock)

    def test_two_players_with_one_of_each_never_start(self):
        def check(title, host, other):
            a, b = self.people(title, host, other)
            a.rooms.create()
            self.assertEqual(a.rooms.set_game(host), (0, 0))
            self.join(a, b)
            self.assertTrue(b.rooms.room().mflags[b.hid] & sb.M_NO_GAME)
            self.assertNotEqual(a.rooms.host_start.press()[0], 0)
            self.advance(2.0)
            self.assertEqual((a.partner.want, b.partner.want), (0, 0))
            self.assertEqual(a.rooms.room().phase, sb.PH_IDLE)
        self.each(check)

    def test_a_third_player_with_the_other_disc_is_left_out_and_told(self):
        def check(title, host, other):
            a, b, c = self.people(title, host, host, other)
            a.rooms.create()
            self.assertEqual(a.rooms.set_game(host), (0, 0))
            self.join(a, b, c)
            self.assertEqual(a.rooms.host_start.press(), (0, 2))
            st = a.rooms.room().start
            self.assertEqual([h for h in st["plays"] if h], [a.hid, b.hid])
            self.assertNotIn(c.hid, st["watchers"])
            self.assertEqual((st["kind"], st["pad"]), sb.game_seats(title, REMADE[title][0])[1:3])
            self.advance(1.0)
            self.assertEqual((a.partner.want, b.partner.want, c.partner.want), (host, host, 0))
            self.assertEqual(c.news.now()[1], "You need the same disc")
            self.assertEqual(a.news.now()[1], "C needs the same disc")
        self.each(check)

    def test_the_game_cannot_be_picked_with_the_other_disc_in_the_room(self):
        def check(title, host, other):
            a, b = self.people(title, host, other)
            a.rooms.create()
            self.join(a, b)
            self.assertEqual(a.rooms.set_game(host), (sb.E_NOT_IN_GAME, 1))
            self.assertTrue(a.news.now()[1].startswith("B needs the same disc"))
        self.each(check)

    def test_both_discs_play_by_the_same_rules(self):
        for title, (old, new) in REMADE.items():
            self.assertEqual(sb.game_seats(title, old), sb.game_seats(title, new), title)
            self.assertNotEqual(sb._room_game(title, new), None, title)


if __name__ == "__main__":
    unittest.main()
