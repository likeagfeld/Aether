#!/usr/bin/env python3
"""A room starts in Per player, or in its game's own default (games.json default_delay), until its host picks a mode;
where Per player cannot run it starts in Adaptive and says why.  /usr/bin/python3 -m unittest -v test_default_delay"""

import unittest

import test_edge_checks
import test_rooms

sb = test_rooms.sb
BM, WH4, WC2, DH = test_rooms.BM, test_rooms.WH4, 0x0B92CDD7, test_rooms.DH
GAMES = {BM: "SATURN BOMBERMAN", WH4: "WINTER HEAT", WC2: "WARCRAFT II", DH: "DIE HARD ARCADE"}
ADAPTIVE, EDGE = sb.DM_ADAPTIVE, sb.DM_EDGE


class Default(test_edge_checks.Game):
    def group(self, *names, **kw):
        return super().group(*names, games=GAMES)

    def room(self, names, game=BM, mode=None):
        """Everyone in A's room, seated in order; nobody has picked a mode unless mode says so."""
        self.ls = ls = self.group(*names)
        for l in ls:
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        self.a = a = ls[0]
        a.rooms.create()
        if game:
            a.rooms.set_game(game)
        if mode is not None:
            a.rooms.set_delay_mode(mode)
        self.advance(2.5)
        for l in ls[1:]:
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == len(ls), 5, "joined")
        self.advance(1.0)
        return ls

    def modes(self):
        """The mode every member's room shows."""
        got = {l.rooms.room().dmode for l in self.ls if l.rooms.room() is not None}
        self.assertEqual(len(got), 1)
        return got.pop()

    def start(self, there=None):
        """The start, every console (or only `there`) on the disc. The mode each helper's game really has."""
        self.assertEqual(self.a.rooms.start()[0], 0)
        self.advance(1.0)
        up = [l for l in self.ls if there is None or l.name in there]
        for l in up:
            l.set_local(game=self.a.rooms.room().game, where=sb.W_SWITCHBOARD)
        self.advance(2.0)
        if there is not None:
            self.a.rooms.room().deadline = self.clock()
            self.a.rooms.decide(sb.DEC_GO)
            self.advance(2.0)
        got = {l.ls.edge is not None for l in up}
        self.assertEqual(len(got), 1)
        return EDGE if got.pop() else ADAPTIVE

    def says(self, text, l=None):
        return any(text in m for m in self.lines.having("news: ")) and (
            l is None or text in l.rooms.news_now()[1] + l.rooms.news_now(short=True)[1])

    def old(self, l):
        for x in self.ls:
            for p in x.peers.values():
                if p.hid == l.hid:
                    p.ver = sb.PER_PLAYER_VERSION - 1

    def apart(self, x, y):
        for p, q in ((x, y), (y, x)):
            self.a.peers[p.hid].members = self.a.peers[p.hid].members - {q.hid}

    # -- the default --

    def test_a_new_room_is_in_per_player_and_starts_in_it(self):
        self.room("AB", game=0)
        self.assertEqual(self.modes(), EDGE)
        self.a.rooms.set_game(BM)
        self.advance(1.0)
        self.assertEqual((self.modes(), self.a.rooms.room_tail()[-1]), (EDGE, EDGE))
        self.assertEqual(self.start(), EDGE)
        self.assertFalse(self.says("Adaptive"))

    def test_a_game_with_its_own_default_starts_in_that_and_the_next_game_in_its_own(self):
        self.room("AB", game=WH4)
        for game, mode in ((WH4, ADAPTIVE), (BM, EDGE), (WC2, ADAPTIVE), (0, EDGE), (WH4, ADAPTIVE)):
            self.a.rooms.set_game(game)
            self.advance(1.0)
            self.assertEqual(self.modes(), mode, GAMES.get(game))
        self.assertIsNone(self.a.rooms.room().why)
        self.assertEqual(self.start(), ADAPTIVE)
        self.assertFalse(self.says("Adaptive"))

    def test_the_games_after_one_start_in_their_own_default_too(self):
        self.room("AB")
        self.assertEqual(self.start(), EDGE)
        self.a.rooms.do("end")
        self.advance(3.0)
        self.assertEqual(self.a.rooms.room().phase, sb.PH_IDLE)
        self.a.rooms.set_game(WH4)
        self.advance(1.0)
        self.assertEqual(self.modes(), ADAPTIVE)

    # -- the host picks --

    def test_a_mode_picked_by_hand_stands_whatever_the_game(self):
        self.room("AB", game=WH4)
        self.a.rooms.set_delay_mode(EDGE)
        self.advance(1.0)
        self.assertEqual(self.modes(), EDGE)
        self.assertEqual(self.start(), EDGE)                        # Winter Heat too

    def test_a_pick_outlives_a_change_of_game_also_of_the_mode_it_was_in(self):
        for pick in range(len(sb.DELAY_MODES)):
            self.room("AB")
            self.a.rooms.set_delay_mode(pick)
            for game in (WH4, BM, WC2):
                self.a.rooms.set_game(game)
                self.advance(1.0)
                self.assertEqual(self.modes(), pick, GAMES[game])
            self.tearDown()
            self.setUp()

    # -- where Per player cannot run --

    def test_an_old_helper_means_adaptive_and_the_start_says_so(self):
        a, b, c = self.room("ABC")
        self.old(c)
        self.advance(1.5)
        self.assertEqual(self.modes(), ADAPTIVE)
        self.assertFalse(self.says("too old for Per player"))       # shown, and said when a game starts
        self.assertEqual(self.start(), ADAPTIVE)
        self.assertTrue(self.says("This game runs in Adaptive: C's DreamPi or PC is too old for Per player: update it"))
        self.assertTrue(self.says("Update C's DreamPi or PC"))
        self.assertEqual({l.ls.rcfg["dmode"] for l in self.ls}, {ADAPTIVE})

    def test_it_is_per_player_again_once_the_old_helper_is_gone(self):
        a, b, c = self.room("ABC")
        self.old(c)
        self.advance(1.5)
        self.assertEqual(self.modes(), ADAPTIVE)
        c.rooms.leave()
        self.advance(1.5)
        self.assertEqual((self.modes(), a.rooms.room().why), (EDGE, None))

    def test_an_old_helper_that_would_not_be_in_the_game_changes_nothing(self):
        a, b, c = self.room("ABC")
        self.old(c)
        test_rooms.lists(c, {DH: GAMES[DH]})
        for l in (a, b):
            l.peers[c.hid].games = {DH: GAMES[DH]}
        a.rooms.has_game = lambda h, g: h != c.hid
        a.rooms._can_play = lambda h: h != c.hid
        self.advance(1.5)
        self.assertEqual(self.modes(), EDGE)

    def test_guests_not_linked_to_each_other_start_in_adaptive_at_once_and_it_is_said(self):
        a, b, c = self.room("ABC")
        self.assertEqual(self.modes(), EDGE)
        c.xcaps &= ~sb.X_VIA                                        # C's helper is too old to play without that link
        self.advance(1.5)
        a.peers[b.hid].members = a.peers[c.hid].members = {a.hid}
        self.assertEqual(self.start(), ADAPTIVE)
        self.assertTrue(self.says("This game runs in Adaptive: B and C are not linked to each other") or
                        self.says("This game runs in Adaptive: C and B are not linked to each other"))
        self.assertEqual({l.ls.rcfg["dmode"] for l in self.ls}, {ADAPTIVE})     # every helper has the same
        self.a.rooms.do("end")
        self.advance(3.0)
        self.assertEqual(self.modes(), EDGE)                        # linked by now: the next game

    def test_an_empty_seat_between_players_shows_before_the_start(self):
        a, b, c = self.room("ABC")
        a.rooms.seat(b.hid, None)
        self.advance(1.0)
        self.assertEqual((self.modes(), a.rooms.room().why[0]), (ADAPTIVE, "P2 is empty"))
        a.rooms.seat(b.hid, 1)
        self.advance(1.0)
        self.assertEqual(self.modes(), EDGE)
        a.rooms.seat(b.hid, None)
        self.advance(1.0)
        self.assertEqual(self.start(), ADAPTIVE)

    def test_picked_by_hand_an_empty_seat_or_a_missing_console_is_said_as_the_game_starts(self):
        a, b, c = self.room("ABC", mode=EDGE)
        a.rooms.seat(b.hid, None)
        self.assertEqual((self.start(), self.modes()), (ADAPTIVE, EDGE))
        self.assertTrue(self.says("This game runs in Adaptive: empty seat 2"))
        self.assertEqual(c.rooms.room().news[1], "P2 is empty: Adaptive")
        self.tearDown()
        self.setUp()
        a, b, c = self.room("ABC")
        self.assertEqual(self.start(there="AB"), ADAPTIVE)
        self.assertTrue(self.says("This game runs in Adaptive: not on the disc: C"))
        self.assertEqual(b.rooms.room().news[1], "C not there: Adaptive")

    def test_nothing_moves_while_a_game_loads_or_plays(self):
        a, b, c = self.room("ABC")
        self.assertEqual(self.start(), EDGE)
        self.old(c)
        self.advance(3.0)
        self.assertEqual((self.modes(), a.rooms.room().playing), (EDGE, True))

    # -- the room's next host --

    def test_the_next_host_keeps_the_mode_and_whether_it_was_picked(self):
        for pick, then in ((None, ADAPTIVE), (sb.DM_BREAKS, sb.DM_BREAKS)):
            a, b, c = self.room("ABC", mode=pick)
            a.rooms.leave()
            self.advance(1.5)
            self.ls = [b, c]
            host = next(l for l in (b, c) if l.rooms.room().host == l.hid)
            if pick is None:
                self.assertEqual((self.modes(), host.rooms.room().why[0]), (ADAPTIVE, "P1 is empty"))
            host.rooms.seat(host.hid, 0)
            for l in (b, c):
                if l is not host:
                    host.rooms.seat(l.hid, 1)
            self.advance(1.0)
            self.assertEqual(self.modes(), EDGE if pick is None else pick)
            host.rooms.set_game(WH4)
            self.advance(1.0)
            self.assertEqual(self.modes(), then)
            self.tearDown()
            self.setUp()

    def test_a_room_taken_over_from_an_older_host_stays_in_its_mode(self):
        a, b, c = self.room("ABC")
        pack = sb.room_pack

        def older(r, now):                                          # its room says nothing of who picked the mode
            body = bytearray(pack(r, now))
            if r.host == a.hid:
                body[16] &= ~sb.RF_FOLLOWS
            return bytes(body)
        sb.room_pack = older
        self.addCleanup(setattr, sb, "room_pack", pack)
        a.rooms.set_delay_mode(ADAPTIVE)
        self.advance(1.5)
        a.rooms.leave()
        self.advance(1.5)
        self.ls = [b, c]
        self.assertEqual(self.modes(), ADAPTIVE)

    def test_the_flag_is_no_flag_an_older_helper_knows(self):
        self.assertEqual(sb.RF_FOLLOWS & (sb.RF_PRIVATE | sb.RF_PLAYING | sb.RF_MINE | sb.RF_HOST | sb.RF_INVITED |
                                          sb.RF_CLOSED), 0)


if __name__ == "__main__":
    unittest.main()
