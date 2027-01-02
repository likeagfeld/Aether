#!/usr/bin/env python3
"""Players we share no game with: marked in the menu's rows and not invited.
/usr/bin/python3 -m unittest -v test_shared_games"""

import unittest

import test_rooms
import test_web

sb, BM, DH = test_rooms.sb, test_rooms.BM, test_rooms.DH
HEAT, OLD_BM = 0x7D2AEB53, 0x20EB4DDD


class Lists(test_rooms.Rooms):
    def players(self, theirs, ours=None):
        """A with both games (or ours), B with theirs: (A, B, A's peer B)."""
        a, b = self.group("A", "B")
        for l, games in ((a, ours), (b, theirs)):
            if games is not None:
                l.games_source = lambda rows=sorted(games.items()): (77, rows, False)
                l._info_all()
        for l in (a, b):
            for p in l.peers.values():
                p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        return a, b, a.peers[b.hid]

    def flags(self, l, p):
        return l.view._state_row(p, False, True, None, self.clock(), sb.STATUS_SATURN_VERSION)[7]


class NoneShared(Lists):
    def check(self, a, p, none):
        self.assertEqual(self.flags(a, p), sb.R_NONE_SHARED if none else 0)
        self.assertEqual(a.rooms.invite(p.hid), (sb.E_NOT_IN_GAME, 0) if none else (0, 0))
        self.assertEqual(a.rooms.room() is None, none)          # refused: no private room is made for it

    def test_no_game_in_both_lists(self):
        a, b, p = self.players({HEAT: "WINTER HEAT"})
        self.check(a, p, True)
        self.assertEqual(a.news.now(short=True)[1], "You and B share no game")
        self.assertEqual(self.flags(b, b.peers[a.hid]), sb.R_NONE_SHARED)

    def test_one_shared_is_enough(self):
        a, b, p = self.players({HEAT: "WINTER HEAT", DH: "DIE HARD ARCADE"})
        self.check(a, p, False)

    def test_another_disc_of_the_same_game_is_shared(self):
        a, b, p = self.players({OLD_BM: "BOMBERMAN OLD"})
        self.check(a, p, False)

    def test_a_disc_in_the_drive_that_is_ours_too_is_shared(self):
        a, b, p = self.players({HEAT: "WINTER HEAT"})
        b.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        self.assertEqual(self.flags(a, p), 0)

    def test_an_empty_list_shares_nothing(self):
        a, b, p = self.players({})
        self.check(a, p, True)

    def test_a_list_not_known_marks_nobody(self):
        a, b, p = self.players({HEAT: "WINTER HEAT"})
        p.games, kept = None, p.games
        self.assertEqual(self.flags(a, p), 0)
        p.games, p.xflags = kept, p.xflags | sb.X_NO_CARD
        self.assertEqual(self.flags(a, p), 0)
        p.xflags &= ~sb.X_NO_CARD
        for ours in ((0, [], False), (0, [], True)):
            a.games_source = lambda: ours
            self.check(a, p, False)
            a.rooms.leave()


class OnThePage(test_web.Page):
    def test_the_page_says_why(self):
        (a, b), (wa, wb) = self.pages("A", "B")
        a.games_source = lambda: (77, [(HEAT, "WINTER HEAT")], False)
        self.assertEqual(self.do(wa, op="invite", player=b.hid.hex()),
                         (409, {"ok": False, "error": "You and B share no game."}))


if __name__ == "__main__":
    unittest.main()
