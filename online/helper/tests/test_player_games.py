#!/usr/bin/env python3
"""GAMES? with a player's number: that player's games, the shared ones first, for the card the menu shows.
/usr/bin/python3 -m unittest -v test_player_games"""

import struct
import unittest

import menu_consoles
import test_rooms

sb, BM, DH = test_rooms.sb, test_rooms.BM, test_rooms.DH
HEAT, RALLY, OLD_BM = 0x7D2AEB53, 0xD00E85D1, 0x20EB4DDD
SHARED = sb.GAME_HERE | sb.GAME_THEIRS | sb.GAME_PLAYABLE


class Card(menu_consoles.MenuConsoles):
    def people(self, games):
        """A and B on the menu, B's list being games: (A's console, B's console, A's peer B)."""
        a, b = self.room("A", "B")
        b.h.our_games.from_saturn = dict(games)
        b.l._info_all()
        p = a.l.peers[b.l.hid]
        p.games_asked = 0
        self.until(lambda: p.games == dict(games), 20, "A's helper has B's list")
        return a, b, p

    def page(self, c, *body):
        """(gen, flags, total, start, rows) of one GAMES answer."""
        t, r = c.ask(sb.T_GAMES_Q, bytes(body))
        self.assertEqual(t, sb.T_GAMES)
        rows, off = [], 5
        for _ in range(r[4]):
            gid, fl, n = struct.unpack(">IBB", r[off:off + 6])
            rows.append((gid, fl, r[off + 6:off + 6 + n].decode()))
            off += 6 + n
        return r[0], r[1], r[2], r[3], rows

    def test_shared_first_then_the_rest_each_by_title(self):
        a, b, p = self.people({RALLY: "SEGA RALLY", BM: "SATURN BOMBERMAN", HEAT: "WINTER HEAT", DH: "DIE HARD ARCADE",
                               0x1234: "ATHLETE KINGS"})
        gen, flags, total, start, rows = self.page(a, 0, p.idx)
        self.assertEqual((flags, total, start), (0, 5, 0))
        more = self.page(a, len(rows), p.idx)
        self.assertEqual((more[0], more[3]), (gen, len(rows)))
        self.assertEqual(rows + more[4], [
            (DH, SHARED, "DIE HARD ARCADE"), (BM, SHARED, "SATURN BOMBERMAN"), (0x1234, sb.GAME_THEIRS, "ATHLETE KINGS"),
            (RALLY, sb.GAME_THEIRS, "SEGA RALLY"), (HEAT, sb.GAME_THEIRS, "WINTER HEAT")])

    def test_our_games_that_player_lacks_are_not_on_the_card(self):
        a, b, p = self.people({HEAT: "WINTER HEAT"})
        self.assertEqual(self.page(a, 0, p.idx)[2:], (1, 0, [(HEAT, sb.GAME_THEIRS, "WINTER HEAT")]))

    def test_the_list_as_today_without_a_number(self):
        a, b, p = self.people({HEAT: "WINTER HEAT"})
        today = self.page(a, 0)
        self.assertEqual({gid for gid, _, _ in today[4]}, {DH, BM, HEAT})
        self.assertEqual(self.page(a, 0, 0), today)
        self.page(a, 0, p.idx)
        self.assertEqual(self.page(a, 0), today)                # its gen stands: the menu does not read it again

    def test_its_gen_moves_when_that_list_does(self):
        a, b, p = self.people({HEAT: "WINTER HEAT"})
        gen = self.page(a, 0, p.idx)[0]
        self.assertEqual(self.page(a, 0, p.idx)[0], gen)
        p.games = {RALLY: "SEGA RALLY"}
        self.assertNotEqual(self.page(a, 0, p.idx)[0], gen)

    def test_a_list_still_on_its_way_says_so(self):
        a, b, p = self.people({HEAT: "WINTER HEAT"})
        p.games = None
        a.l.lists.listless[p.hid] = self.clock()
        self.assertEqual(self.page(a, 0, p.idx)[1:], (sb.F_GAMES_BUSY, 0, 0, []))
        a.l.lists.listless[p.hid] = self.clock() - sb.LIST_WAIT_S
        self.assertEqual(self.page(a, 0, p.idx)[1:], (0, 0, 0, []))

    def test_while_that_player_is_in_a_game_its_menus_list_stands(self):
        a, b, p = self.people({HEAT: "WINTER HEAT", BM: "SATURN BOMBERMAN"})
        p.game, p.title, p.games_gen = BM, "SATURN BOMBERMAN", p.games_gen + 1
        self.assertEqual([r[0] for r in self.page(a, 0, p.idx)[4]], [BM, HEAT])

    def test_nobody_has_that_number(self):
        a, b, p = self.people({HEAT: "WINTER HEAT"})
        self.assertEqual(self.page(a, 0, p.idx + 1)[1:], (0, 0, 0, []))

    def test_welcome_says_that_the_helper_can(self):
        a, b = self.room("A", "B")
        for ver, said in ((sb.STATUS_SATURN_VERSION, True), (sb.STATUS_SATURN_VERSION - 1, False)):
            _, body = a.ask(sb.T_HELLO, bytes([ver]) + struct.pack(">II", a.menu_caps, 0) + b"\x06AETHER")
            self.assertEqual(bool(struct.unpack(">I", body[1:5])[0] & sb.CAP_PLAYER_GAMES), said)


if __name__ == "__main__":
    unittest.main()
