#!/usr/bin/env python3
"""A start whose host's Saturn goes, or comes back to Aether's menu without the game, ends or goes on: that menu shows no
question, and its Start is all the player has. From a room that stood still on a real Saturn, 2027-01-02.
/usr/bin/python3 -m unittest -v test_stuck_start"""

import struct
import unittest
from unittest import mock

import test_room_versions
import test_rooms

sb = test_rooms.sb
BM = test_rooms.BM
BACK_TO_MENU = bytes([sb.BYE_KEEP])


class StuckStart(test_rooms.Rooms):
    bm_room, on_disc = test_rooms.StartFlow.bm_room, test_rooms.StartFlow.on_disc
    hello, MENU = test_rooms.HangUp.call, test_rooms.HangUp.MENU
    fresh = test_room_versions.Versions.fresh

    def setUp(self):
        super().setUp()
        count = mock.patch.object(sb, "START_COUNT_S", 5.0)
        count.start()
        self.addCleanup(count.stop)

    def room(self, *names):
        """The host's Saturn is on Aether's menu, on its call; the others' are on the game's disc."""
        ls = self.bm_room(*names)
        self.on_disc(*ls[1:])
        self.h, self.call = self.hello(ls[0])
        self.seq = 20
        self.advance(1.0)
        return ls

    def start(self):
        t, _, body = sb.Decoder().feed(self.h.handle(self.call, sb.T_ROOM_DO, self.seq, struct.pack(
            ">BBI", sb.RO_START, 0, 0)))[0]
        self.seq += 1
        return t, body[-1]

    def says(self, ftype, body):
        t = sb.Decoder().feed(self.h.handle(self.call, ftype, 9, body))[0][0]
        self.assertEqual(t, sb.T_OK)

    def off_the_call(self):
        self.h.call_ended(self.call)
        self.h.links.presence.set_here(False)

    def reset(self):
        self.says(sb.T_BYE, BACK_TO_MENU)
        self.off_the_call()

    def loads_and_comes_back(self):
        """LOADING, and 16 s later the menu again instead of the disc."""
        self.says(sb.T_LOADING, struct.pack(">IB", BM, 0))
        self.off_the_call()
        self.advance(16.0)
        self.again()

    def again(self):
        self.h.in_hello, self.call = False, self.h.new_call()
        hello = bytes([6]) + struct.pack(">II", self.MENU, 0) + b"\x06AETHER"
        self.assertEqual(sb.Decoder().feed(self.h.handle(self.call, sb.T_HELLO, 1, hello))[0][0], sb.T_WELCOME)
        self.advance(1.0)

    def test_a_host_that_resets_in_the_countdown_stops_the_start(self):
        a, b = self.room("A", "B")
        self.assertEqual(self.start(), (sb.T_OK, 2))
        self.advance(0.25)
        self.reset()
        self.advance(sb.START_COUNT_S + 1)
        self.assertEqual((a.rooms.room().phase, a.rooms.room().count_end, b.partner.want), (sb.PH_IDLE, None, 0))
        self.assertEqual(b.news.now(short=True)[1], "The start stopped: A is away")
        self.again()
        self.assertEqual(self.start(), (sb.T_OK, 2))
        self.advance(sb.START_COUNT_S + 1)
        self.assertEqual((a.rooms.room().phase, b.partner.want), (sb.PH_LOADING, BM))

    def test_a_host_back_on_the_menu_before_the_countdown_ends_goes_on(self):
        for off in (True, False):                           # its call dropped meanwhile, or not
            a, b = self.room("A%d" % off, "B%d" % off)
            self.start()
            self.says(sb.T_BYE, BACK_TO_MENU)
            if off:
                self.off_the_call()
            self.advance(1.0)
            self.again()
            self.advance(sb.START_COUNT_S)
            self.assertEqual(a.rooms.room().phase, sb.PH_LOADING)
            self.fresh()

    def test_a_host_on_its_way_back_from_its_game_is_waited_for(self):
        a, b = self.room("A", "B")
        self.start()
        a.presence.set_returning(True)
        self.reset()
        self.advance(sb.START_COUNT_S + 1)
        self.assertEqual(a.rooms.room().phase, sb.PH_LOADING)

    def loading(self, *names):
        ls = self.room(*names)
        self.start()
        self.advance(sb.START_COUNT_S + 1)
        self.assertEqual(ls[0].rooms.room().phase, sb.PH_LOADING)
        return ls

    def test_a_host_whose_disc_does_not_load_ends_the_start_and_can_start_again(self):
        for waits in (0.0, sb.START_LOAD_S - 15):           # before the question is due, and as it stands
            with self.subTest(waits=waits):
                a, b = self.loading("A", "B")
                self.advance(waits)
                self.loads_and_comes_back()
                self.assertEqual((a.rooms.room().phase, b.partner.want), (sb.PH_IDLE, 0))
                for l in (a, b):
                    self.assertEqual(l.news.now(short=True)[1], "A's disc did not load", l.name)
                self.assertEqual(self.start(), (sb.T_OK, 2))
                self.assertIsNotNone(a.rooms.room().count_end)
                self.fresh()

    def test_start_while_the_host_is_asked_about_itself_starts_anew(self):
        a, b = self.loading("A", "B")
        self.advance(sb.START_LOAD_S + 2, dt=1.0)           # its menu never took the LOAD
        r = a.rooms.room()
        self.assertEqual((r.phase, a.rooms.start_loading.missing(r)), (sb.PH_WAITING, [a.hid]))
        self.assertEqual(self.start(), (sb.T_OK, 2))
        self.assertEqual((a.rooms.room().phase, a.rooms.room().count_end is None), (sb.PH_IDLE, False))
        self.assertEqual(a.news.now(short=True)[1], "Starting in 5 s")

    def test_start_on_the_menu_while_others_are_missing_goes_without_them(self):
        a, b, c = self.room("A", "B", "C")
        c.set_local(game=0)
        a.games_source = lambda: (9, [], False)             # A sits out: its menu is where it stays
        a._info_all()
        self.start()
        self.advance(sb.START_COUNT_S + 1)
        self.advance(sb.START_LOAD_S + 2, dt=1.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, a.rooms.start_loading.missing(r)), (sb.PH_WAITING, [c.hid]))
        self.assertEqual(self.start()[0], sb.T_OK)
        self.assertEqual((a.rooms.room().phase, a.rooms.room().start["go"]), (sb.PH_LOADING, True))

    def test_start_while_it_loads_says_who_is_waited_for(self):
        a, b = self.loading("A", "B")
        stamp = a.rooms.room().start["stamp"]
        self.assertEqual(self.start(), (sb.T_OK, 2))
        self.assertEqual((a.rooms.room().start["stamp"], a.news.now(short=True)[1]), (stamp, "Waiting for A to load"))

    def test_on_the_games_disc_start_leaves_the_question_to_its_answer(self):
        a, b, c = self.bm_room("A", "B", "C")
        a.rooms.host_start.press()
        self.advance(sb.START_COUNT_S + 1)
        self.on_disc(a, b)
        self.advance(sb.START_LOAD_S + 2, dt=1.0)
        self.assertEqual(a.rooms.host_start.press(), (0, 3))
        self.assertEqual(a.rooms.room().phase, sb.PH_WAITING)


if __name__ == "__main__":
    unittest.main()
