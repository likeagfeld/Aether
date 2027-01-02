#!/usr/bin/env python3
"""A console that Aether's menu started goes home to it when its start or its room is over, and is in its room again there.
/usr/bin/python3 -m unittest -v test_menu_home"""

import unittest
from unittest import mock

import menu_consoles

sb, BM, MENU, DISC = menu_consoles.sb, menu_consoles.BM, menu_consoles.MENU, menu_consoles.DISC
HOME = "Back to Aether's menu"
TRIP_S = 8.0                            # the reason, the line, and a poll


class MenuHome(menu_consoles.MenuConsoles):
    def on_discs(self, *names, late=(), **k):
        """Started, and everybody but `late` is on the game's disc, which has not taken its START yet."""
        cs = self.started(*names, **k)
        for c in cs:
            c.BOOT_S = 14.0 if c.l.name not in late else 1000.0
        self.until(lambda: all(c.game == BM for c in cs if c.l.name not in late), 40, "on the disc")
        for c in cs:
            del c.loads[:], c.news[:]
        return cs

    def home(self, c, said=None, secs=TRIP_S):
        """c reads why and where it goes, is told once to load the menu, and is there."""
        c.BOOT_S = 14.0
        self.until(lambda: c.loads, secs, "told to go home")
        self.assertEqual(c.loads[0][1][-2 if said else -1:], [said, HOME] if said else [HOME])
        self.until(lambda: c.boots is None and c.game == 0, 30, "the menu is up")
        self.advance(3.0)
        self.assertEqual((c.game, [g for g, _ in c.loads]), (0, [sb.LOBBY_PICK]))
        self.assertNotEqual(c.l.news.now(short=True)[1], HOME)

    def stays(self, c, secs=30):
        self.advance(secs)
        self.assertEqual((c.game, c.loads, HOME in c.news), (BM, [], False))

    def test_a_cancelled_start_takes_everybody_home_into_the_room(self):
        a, b, c = self.on_discs("A", "B", "C", late="C")
        a.l.rooms.host_start.decide(sb.DEC_CANCEL)
        self.home(b, "A cancelled the start")
        self.home(a, "Start cancelled")
        for x in (a, b):
            self.assertEqual(self.seats(x.l)[:3], ["A", "B", "C"])
        self.assertEqual(b.l.news.now(short=True)[1], "A cancelled the start")     # read on the menu too

    def test_not_while_the_host_is_asked_nor_when_it_waits(self):
        a, b, c = self.on_discs("A", "B", "C", late="C")
        self.until(lambda: a.l.rooms.room().phase == sb.PH_WAITING, 90, "asked")
        self.stays(a)
        a.l.rooms.host_start.decide(sb.DEC_WAIT)
        self.stays(b)

    def test_a_console_that_missed_the_start_goes_home(self):
        a, b, c = self.on_discs("A", "B", "C", late="C")
        for x in (a, b):
            x.plays = True
        self.until(lambda: a.l.rooms.room().phase == sb.PH_WAITING, 90, "asked")
        a.l.rooms.host_start.decide(sb.DEC_GO)
        self.until(lambda: a.l.rooms.room().phase == sb.PH_PLAYING, 10, "it plays")
        c.up(BM)
        del c.loads[:]
        self.home(c, "The game began without you", 15)
        self.assertEqual(self.seats(a.l)[:3], ["A", "B", "C"])
        self.assertEqual((a.loads, b.loads, c.l.rooms.room().phase), ([], [], sb.PH_PLAYING))

    def test_a_disc_that_comes_up_after_its_start_is_over_goes_home(self):
        a, b, c = self.on_discs("A", "B", "C", late="C")
        a.l.rooms.host_start.decide(sb.DEC_CANCEL)
        self.advance(40)
        c.up(BM)
        self.home(c, "The start was cancelled")

    def test_leaving_the_room_on_the_disc(self):
        a, b = self.on_discs("A", "B")
        self.do(b, sb.RO_LEAVE)
        self.home(b, secs=5)
        self.assertIsNone(b.l.rooms.mine)
        self.assertEqual(b.l.news.now(short=True)[1], "")

    def test_the_host_leaving_hands_the_room_on_and_goes_home(self):
        a, b, c = self.on_discs("A", "B", "C", late="C")
        self.do(a, sb.RO_LEAVE)
        self.home(a, secs=5)
        self.home(b)
        self.assertEqual((b.l.rooms.hosting(), self.seats(b.l)[:3]), (True, [None, "B", "C"]))

    def test_a_room_that_closes(self):
        a, b = self.on_discs("A", "B")
        r = a.l.rooms.room()
        r.closed = True
        a.l.rooms.messages.send(r)
        self.home(b, "The room has closed")

    def test_a_player_put_out_of_the_room(self):
        a, b = self.on_discs("A", "B")
        a.l.rooms.kick(b.l.hid)
        self.home(b)
        self.assertIsNone(b.l.rooms.mine)

    def test_a_hosts_helper_that_is_gone_for_good(self):
        a, b = self.on_discs("A", "B")
        self.net.down.add(a.l.sock)
        self.consoles.remove(a)
        self.home(b, secs=150)

    def test_a_new_start_for_this_disc_keeps_it_there(self):
        a, b = self.on_discs("A", "B")
        a.l.rooms.host_start.decide(sb.DEC_CANCEL)
        self.advance(1.0)
        count = mock.patch.object(sb, "START_COUNT_S", 5.0)
        count.start()
        self.addCleanup(count.stop)
        self.assertEqual(a.l.rooms.host_start.press(), (0, 2))
        self.advance(sb.START_COUNT_S + 5)
        self.assertEqual([(x.game, x.loads) for x in (a, b)], [(BM, [])] * 2)
        self.assertEqual(b.l.rooms.room().phase, sb.PH_LOADING)

    def test_another_room_joined_at_once_keeps_it_there(self):
        a, b, d = self.on_discs("A", "B", "D")
        self.do(d, sb.RO_LEAVE)
        self.advance(0.5)
        d.l.rooms.create()
        self.advance(20)
        self.assertEqual((d.game, d.loads), (BM, []))

    def test_no_menu_to_go_to(self):
        """A disc started from a CD or another drive's menu, or whose way back is not in memory."""
        for menu, disc in ((MENU & ~sb.CAP_LOADS_DISCS, DISC), (MENU, DISC & ~sb.CAP_MENU_RETURN)):
            a, b = self.room("A", "B")
            for x in (a, b):
                x.menu_caps, x.disc_caps = menu, disc
                x.up(0)
                x.off()
                x.up(BM)
            self.advance(1.0)
            a.l.rooms.host_start.press()
            self.advance(2.0)
            a.l.rooms.host_start.decide(sb.DEC_CANCEL)
            self.stays(b)
            self.do(b, sb.RO_LEAVE)
            self.stays(b)
            self.tearDown()
            self.setUp()

    def test_a_console_without_a_menu_hears_of_a_start_cancelled_before_its_go(self):
        """A MiSTer's helper loads the lobby disc then."""
        a, b = self.bm_room("A", "B")
        told = []
        b.start_cancelled = lambda game, why: told.append(game)
        a.rooms.host_start.press()
        self.advance(1.0)
        for l in (a, b):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.until(lambda: b.ls.boot.pending, 10, "the session opens")
        a.rooms.our_start.end_game()
        self.advance(1.0)
        self.assertEqual(told, [BM])

    def test_a_menu_that_does_not_load_is_said_once_and_it_stays(self):
        a, b = self.on_discs("A", "B")
        b.menu_lost = True
        a.l.rooms.host_start.decide(sb.DEC_CANCEL)
        self.until(lambda: b.loads, TRIP_S, "told to go home")
        self.until(lambda: b.boots is None, 30, "the disc again")
        self.advance(60)
        self.assertEqual((len(b.loads), b.game, b.news.count("The menu didn't load")), (1, BM, 1))
        self.do(b, sb.RO_LEAVE)
        self.advance(30)
        self.assertEqual(len(b.loads), 1)

    def test_a_disc_that_does_not_take_it_is_left_alone(self):
        a, b = self.on_discs("A", "B")
        b.takes = False
        a.l.rooms.host_start.decide(sb.DEC_CANCEL)
        self.advance(TRIP_S + sb.HOME_TAKE_S + 2)
        n = len(b.loads)
        self.assertGreater(n, 1)
        self.advance(30)
        self.assertEqual((len(b.loads), b.news[-1], b.l.presence.returning), (n, "The menu didn't load", False))


if __name__ == "__main__":
    unittest.main()
