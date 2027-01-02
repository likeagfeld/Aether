#!/usr/bin/env python3
"""A player's console says that it cannot load the room's game: the room knows at once. From Daytona on a real Saturn, 2027-01-02 01:26.
/usr/bin/python3 -m unittest -v test_cannot_load"""

import unittest
from unittest import mock

import menu_consoles

sb, BM = menu_consoles.sb, menu_consoles.BM
WHY = "CARD can't load the game"
HOME = "Back to Aether's menu"


class CannotLoad(menu_consoles.MenuConsoles):
    def start(self, *names):
        """The host's start; CARD's console has the game on its list and not on its card, the others take 35 s."""
        cs = self.room(*names)
        for c in cs:
            c.BOOT_S = 35.0
            c.next_poll = self.clock()
            c.lacks = (BM,) if c.l.name == "CARD" else ()
        return cs

    def press(self, host):
        host.l.rooms.host_start.press()
        self.t0 = self.clock()

    def phase(self, c):
        return c.l.rooms.room().phase

    def test_the_night_of_daytona(self):
        a, b = self.start("HOST", "CARD")
        self.press(a)
        self.until(lambda: a.boots and b.loads, 3, "the host's disc loads, CARD's does not")
        self.until(lambda: self.phase(a) == self.phase(b) == sb.PH_IDLE, 1.5, "the start is over")
        self.assertEqual([c.l.news.now(short=True)[1] for c in (a, b)], [WHY] * 2)
        self.until(lambda: a.game == BM, 40, "the host's disc is up")
        self.until(lambda: a.game == 0, 50, "and its menu again")
        self.assertEqual(a.news[-2:], [WHY, HOME])
        self.advance(3.0)
        self.assertEqual((self.seats(a.l)[:2], b.game, len(b.loads)), (["HOST", "CARD"], 0, 1))

    def test_a_console_that_has_not_begun_to_load_does_not_begin(self):
        a, b = self.start("HOST", "CARD")
        a.next_poll = self.clock() + 4.0
        self.press(a)
        self.advance(8.0)
        self.assertEqual((a.loads, a.game, self.phase(a)), ([], 0, sb.PH_IDLE))
        self.assertEqual(a.l.news.now(short=True)[1], WHY)

    def test_the_host_s_own_console(self):
        a, b, c = self.start("CARD", "B", "C")
        self.press(a)
        self.advance(3.0)
        self.assertEqual([self.phase(x) for x in (a, b, c)], [sb.PH_IDLE] * 3)
        self.assertEqual([x.l.news.now(short=True)[1] for x in (a, b, c)], [WHY] * 3)

    def test_with_more_players_the_host_is_asked_at_once(self):
        a, b, c = self.start("HOST", "CARD", "C")
        self.press(a)
        self.advance(3.0)
        self.assertEqual([self.phase(x) for x in (a, b, c)], [sb.PH_WAITING] * 3)
        self.assertEqual([x.l.news.now(short=True)[1] for x in (a, b, c)], [WHY] * 3)
        self.until(lambda: a.game == c.game == BM, 40, "the others are on the disc")
        self.advance(1.0)
        self.assertEqual(a.l.rooms.host_start.decide(sb.DEC_GO), (0, 1))
        self.until(lambda: a.last == c.last == sb.T_START, 10, "they start without CARD")

    def test_a_slow_console_keeps_its_time(self):
        a, b, c = self.start("HOST", "B", "C")
        b.BOOT_S = 80.0
        self.press(a)
        self.advance(sb.START_LOAD_S - 2)
        self.assertEqual(self.phase(a), sb.PH_LOADING)
        self.advance(4.0)
        self.assertEqual(self.phase(a), sb.PH_WAITING)

    def test_an_older_helper_says_nothing_and_the_host_is_asked_after_a_minute(self):
        a, b = self.start("HOST", "CARD")
        with mock.patch.object(b.l.rooms.messages, "ask", lambda *k: 0):
            self.press(a)
            self.advance(sb.START_LOAD_S - 2)
            self.assertEqual(self.phase(a), sb.PH_LOADING)
            self.advance(4.0)
        self.assertEqual(self.phase(a), sb.PH_WAITING)


if __name__ == "__main__":
    unittest.main()
