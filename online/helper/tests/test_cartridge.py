#!/usr/bin/env python3
"""A game that needs the 4 MB cartridge: who has none is in the room, not in a seat, not Ready and not in the game.
/usr/bin/python3 -m unittest -v test_cartridge"""

import json
import unittest
from pathlib import Path
from unittest import mock

import menu_consoles

sb, BM, MENU, DISC = menu_consoles.sb, menu_consoles.BM, menu_consoles.MENU, menu_consoles.DISC
NEEDS = "needs the 4 MB cartridge"


class Cartridge(menu_consoles.MenuConsoles):
    """Saturn Bomberman's disc stands for a game with "needs": "ram4"."""

    def setUp(self):
        super().setUp()
        p = mock.patch.dict(sb.ROOM_NEEDS, {"SATURN BOMBERMAN": "ram4"})
        p.start()
        self.addCleanup(p.stop)

    def people(self, *names, without=()):
        cs = self.room(*names)
        for c in cs:
            if c.l.name not in without:
                c.menu_caps, c.disc_caps = MENU | sb.CAP_RAM4, DISC | sb.CAP_RAM4
            c.off()
            c.up(0)
        self.advance(4.0)
        return cs

    def seated(self, c):
        r = c.l.rooms.room()
        return [c.l.rooms.name_of(s[0], r) for s in r.seats[:c.l.rooms.seating.used(r)] if s]

    def test_with_it_everybody_plays_as_ever(self):
        a, b = self.people("A", "B")
        self.assertEqual(self.seated(a), ["A", "B"])
        self.assertEqual(a.l.rooms.host_start.press(), (0, 2))

    def test_a_guest_without_it_is_in_the_room_and_in_no_seat(self):
        a, b, c = self.people("A", "B", "C", without="C")
        for x in (a, b, c):
            self.assertEqual((self.seated(x), len(x.l.rooms.room().members)), (["A", "B"], 3))
        self.assertIn(NEEDS, a.l.versions.member_line(a.l.rooms.room(), c.l.hid))
        self.assertIn("If yours is in, start the game's disc", c.l.versions.member_line(c.l.rooms.room(), c.l.hid))
        self.assertTrue(a.l.versions.status_bits(a.l.rooms.room(), c.l.hid) & sb.W_CANT_START)
        self.assertEqual(c.l.rooms.seat(c.l.hid, 2)[0], sb.E_DISC)
        self.assertEqual(c.l.news.now(short=True)[1], "Have the 4 MB cartridge? Start its disc")
        self.assertEqual(a.l.rooms.seat(c.l.hid, 2)[0], sb.E_DISC)
        self.advance(1.0)
        self.assertEqual([x.l.news.now(short=True)[1] for x in (a, b)], ["C " + NEEDS] * 2)

    def test_neither_a_player_nor_a_watcher_without_it_is_started(self):
        a, b, c = self.people("A", "B", "C", without="C")
        self.assertEqual(a.l.rooms.host_start.press(), (0, 2))
        st = a.l.rooms.room().start
        self.assertNotIn(c.l.hid, sb.StartLoading.included(st))
        self.advance(20.0)
        self.assertEqual((a.game, b.game, c.game, c.loads), (BM, BM, 0, []))

    def test_it_cannot_be_ready(self):
        a, b, c = self.people("A", "B", "C", without="C")
        c.l.rooms.set_ready(True)
        b.l.rooms.set_ready(True)
        self.advance(1.0)
        self.assertEqual(a.l.rooms.room().ready, [b.l.hid])
        self.assertEqual(a.l.rooms.set_ready(True), (0, 0))

    def test_a_host_without_it_cannot_be_ready_either(self):
        a, b = self.people("A", "B", without="A")
        self.assertEqual(a.l.rooms.set_ready(True)[0], sb.E_DISC)

    def test_the_games_own_disc_settles_it(self):
        """A menu of today can't say it; the disc can."""
        a, b = self.people("A", "B", without="AB")
        a.disc_caps |= sb.CAP_RAM4
        for x in (a, b):
            x.off()
            x.up(BM)
        self.advance(4.0)
        self.assertEqual(self.seated(a), ["A"])
        self.assertEqual(b.l.versions.own_line(b.l.rooms.room(), sb.G_RAM4)[1], "You need the 4 MB cartridge")

    def test_ready_for_another_game_it_is_not_for_this_one(self):
        a, b, c = self.people("A", "B", "C", without="C")
        a.l.rooms.set_game(menu_consoles.test_rooms.DH)
        self.advance(1.0)
        c.l.rooms.set_ready(True)
        self.advance(1.0)
        self.assertEqual(a.l.rooms.room().ready, [c.l.hid])
        a.l.rooms.set_game(BM)
        self.advance(1.0)
        self.assertEqual(a.l.rooms.room().ready, [])

    def test_a_host_without_it_has_the_room_and_the_others_play(self):
        a, b, c = self.people("A", "B", "C", without="A")
        self.assertEqual(self.seated(a), ["B", "C"])
        self.assertEqual(a.l.rooms.host_start.press(), (0, 2))
        self.advance(20.0)
        self.assertEqual((a.game, a.loads, b.game, c.game), (0, [], BM, BM))

    def test_it_sits_once_it_says_that_it_has_it(self):
        a, b = self.people("A", "B", without="B")
        self.assertEqual(self.seated(a), ["A"])
        b.menu_caps |= sb.CAP_RAM4
        b.off()
        b.up(0)
        self.advance(4.0)
        self.assertEqual(self.seated(a), ["A", "B"])

    def test_a_start_of_a_host_that_does_not_know_the_need_is_not_loaded(self):
        a, b = self.people("A", "B", without="B")
        with mock.patch.object(type(a.l.versions), "lacks", lambda v, r, h: v.L is b.l and h == b.l.hid):
            self.advance(2.0)
            a.l.rooms.seat(b.l.hid, 1)
            a.l.rooms.host_start.press()
            self.assertIn(b.l.hid, a.l.rooms.room().start["plays"])
            self.advance(20.0)
        self.assertEqual((b.game, b.loads, b.l.rooms.our_start.current), (0, [], None))
        self.assertEqual(a.l.rooms.room().phase, sb.PH_IDLE)        # its "cannot load" ends a start of two

    def test_an_older_helper_says_nothing_and_counts_as_without(self):
        a, b = self.people("A", "B")
        self.assertTrue(a.l.peers[b.l.hid].ram4)
        info = []
        send = b.l._send
        b.l._send = lambda t, body, p: send(t, body, p) if t != sb.D_INFO else info.append(body) or send(t, body[:-1], p)
        self.advance(5.0)
        self.assertTrue(info)
        self.assertFalse(a.l.peers[b.l.hid].ram4)

    def test_other_games_ask_for_nothing(self):
        a, b = self.people("A", "B", without="AB")
        with mock.patch.dict(sb.ROOM_NEEDS, clear=True):
            self.advance(1.0)
            self.assertEqual(self.seated(a), ["A", "B"])


class Feed(unittest.TestCase):
    def test_the_helpers_table_is_the_feeds(self):
        feed = json.loads((Path(__file__).resolve().parents[2] / "games.json").read_text())
        needs = {d["disc_title"]: d["needs"] for d in feed["discs"] if d.get("needs")}
        self.assertEqual({t: n for t, n in sb.ROOM_NEEDS.items() if t in {d["disc_title"] for d in feed["discs"]}}, needs)
        self.assertLessEqual(set(sb.ROOM_NEEDS.values()), {"ram4"})


if __name__ == "__main__":
    unittest.main()
