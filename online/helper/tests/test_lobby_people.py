#!/usr/bin/env python3
"""Who has the game, beside the newer leave, redial and hang-up rules: lists that are not here yet.
Simulated internet (test_rooms).  /usr/bin/python3 -m unittest -v test_lobby_people"""

import os
import struct
import unittest

import test_leave
import test_rooms

sb = test_rooms.sb
BM, DH = test_rooms.BM, test_rooms.DH
GAMES = {DH: "DIE HARD ARCADE", BM: "SATURN BOMBERMAN"}
MENU = test_leave.MENU
LITE = 0x5F | sb.CAP_ROOMS | sb.CAP_SAVE | sb.CAP_ROSTER | sb.CAP_DEBUG | sb.CAP_PINGS


class People(test_leave.Leave):
    """Test helpers; test_leave's own tests are not run again here."""

    def menu(self, l, ver=6, caps=MENU, game=0, title=b"AETHER", games=GAMES):
        """l's Saturn says HELLO; games None: before its MY_GAMES."""
        pf = os.path.join(self.dir, l.name + ".txt")
        with open(pf, "w") as f:
            f.write(l.name + "\n")
        h = sb.Helper(pf, links=l, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        h.keep_line = True
        l.games_source = h.games_source
        h.client_games = None if games is None else dict(games)
        call = h.new_call()
        self.ask(h, call, sb.T_HELLO, bytes([ver]) + struct.pack(">II", caps, game) + bytes([len(title)]) + title,
                 sb.T_WELCOME)
        return h, call

    def ask(self, h, call, t, body, want):
        got = sb.Decoder().feed(h.handle(call, t, 5, body))[0]
        self.assertEqual(got[0], want)
        return bytes(got[2])

    def my_games(self, h, call, games):
        body = bytes([1, 0, len(games), 0, len(games)])
        for g, t in games.items():
            body += struct.pack(">I", g) + bytes([len(t)]) + t.encode()
        self.ask(h, call, sb.T_MY_GAMES, body, sb.T_OK)


for _n in [n for n in dir(People) if n.startswith("test_")]:
    setattr(People, _n, None)


class Lists(People):
    """No list from a menu yet (not fetched, or a plain helper whose Saturn announced game 0): nothing is started for
    it, but its seat is a player's and the room starts once the list is here."""

    def newcomer(self, ls, l, **kw):
        """l's Saturn comes on with a new helper: nobody has its list."""
        h, call = self.menu(l, **kw)
        for o in ls:
            p = o.peers[l.hid]
            p.games = p.games_have = None
        l._info_all()
        return h, call

    def test_a_menu_about_to_send_its_list_joins_as_a_player_and_the_room_starts(self):
        a, b, c = self.group("A", "B", "C")
        a.rooms.create()
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        h, call = self.newcomer((a, c), b, games=None)
        self.advance(2.5)
        self.assertEqual((a.peers[b.hid].lflags & sb.L_PLAIN, a.peers[b.hid].game), (sb.L_PLAIN, 0))
        c.rooms.join(self.room_of(c, a).rid, watch=True)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "joined")
        self.assertEqual(self.seats(a)[:3], ["A", "B", None])                   # P2, not a seat past the game's
        self.assertEqual(a.rooms.start(), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.rooms.news_now()[1], "B doesn't have SATURN BOMBERMAN")
        self.my_games(h, call, GAMES)
        self.advance(sb.GAMES_ASK_S + 2)
        self.assertEqual(self.seats(a)[:3], ["A", "B", None])
        self.assertEqual(a.rooms.start(), (0, 2))
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, b.hid])

    def unread(self):
        """A's room with its game; B, a menu whose list A has not read yet, in it."""
        a, b = self.group("A", "B")
        a.rooms.create()
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.advance(2.5)
        self.newcomer((a,), b)
        a.peers[b.hid].games_asked = self.clock() + 3.0                         # its question or the answer was lost
        self.advance(0.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 2, "joined")
        self.assertIsNone(a.peers[b.hid].games)
        return a, b

    def test_a_list_not_read_yet_is_said_as_that_not_as_a_missing_game(self):
        a, b = self.unread()
        self.assertEqual(self.seats(a)[:2], ["A", "B"])
        self.assertFalse(a.rooms.room().mflags[b.hid] & sb.M_NO_GAME)
        self.assertEqual(a.rooms.start(), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.rooms.news_now()[1], "No game list from B yet: try again")
        self.assertEqual(a.rooms.news_now(short=True)[1], "No game list from B yet")
        self.assertEqual(a.rooms.set_game(DH), (sb.E_NOT_IN_GAME, 1))
        self.advance(8.0)
        self.assertEqual(a.rooms.start(), (0, 2))

    def count(self, secs):
        self.addCleanup(setattr, sb, "START_COUNT_S", sb.START_COUNT_S)
        sb.START_COUNT_S = secs

    def test_the_start_counts_down_while_a_list_is_on_its_way(self):
        self.count(10.0)
        a, b = self.unread()
        self.assertEqual(a.rooms.start(), (0, 2))
        self.assertIsNotNone(a.rooms.room().count_end)
        self.advance(11.0)
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, b.hid])

    def test_a_list_that_turns_out_to_lack_the_game_stops_the_countdown_by_name(self):
        self.count(10.0)
        a, b = self.unread()
        b.games_source = lambda: (9, [(DH, GAMES[DH])], False)
        self.assertEqual(a.rooms.start(), (0, 2))
        self.advance(11.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, r.start, r.count_end), (sb.PH_IDLE, None, None))
        self.assertEqual(a.rooms.news_now()[1], "B doesn't have SATURN BOMBERMAN")

    def playing_until(self, ls, cond, what):
        for _ in range(100):
            if cond():
                return
            self.play(ls, 10)
        self.fail(what)

    def late(self):
        """A, B and C play Bomberman; D, whose card does not have it, joined the room after the start."""
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        d = self.make("D", game=0, stagger=0)
        test_rooms.lists(d, {DH: GAMES[DH]})
        d.rooms_client = True
        self.playing_until(ls, lambda: self.room_of(d, a) and a.peers[d.hid].games is not None, "D sees the room")
        self.assertEqual(d.rooms.join(self.room_of(d, a).rid, watch=True)[0], 0)
        self.playing_until(ls, lambda: d.hid in a.rooms.room().members, "D joined")
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        return a, b, c, d

    def test_a_late_joiner_without_the_game_does_not_block_restart_and_is_left_out(self):
        a, b, c, d = self.late()
        old = a.rooms.room().start["stamp"]
        self.assertEqual(a.rooms.switch(0), (0, 0))
        stop = a.ls.stop["frame"]
        self.until(lambda: b.ls.stop is not None and c.ls.stop is not None, 3, "every console hears the stop")
        self.play([a, b, c], 80, upto=stop)
        self.until(lambda: a.rooms.room().start["stamp"] != old, 5, "it starts again")
        st = a.rooms.room().start
        self.assertEqual((st["game"], st["plays"]), (BM, [a.hid, b.hid, c.hid]))
        self.assertNotIn(d.hid, st["watchers"])
        self.assertEqual(a.rooms.news_now()[1], "D doesn't have SATURN BOMBERMAN")
        self.advance(1.0)
        self.assertEqual((b.want, c.want, d.want), (BM, BM, 0))

    def not_stopped(self, a, *others):
        self.advance(1.0)
        self.assertEqual((a.rooms.switching, a.rooms.room().phase), (None, sb.PH_PLAYING))
        for l in (a,) + others:
            self.assertTrue(l.ls.active and l.ls.stop is None, l.name)

    def test_a_switch_to_a_game_the_late_joiner_lacks_is_refused_and_nobody_is_stopped(self):
        a, b, c, d = self.late()
        self.assertEqual(a.rooms.switch(test_leave.GH), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.rooms.news_now()[1], "D doesn't have GUARDIAN HEROES")
        self.not_stopped(a, b, c)

    def test_a_seated_player_who_lacks_the_game_now_blocks_restart(self):
        for disc in (False, True):
            if disc:
                self.setUp()
            a, b, c, d = self.late()
            if disc:                                    # C left the game and put in another disc, which sends no list
                self.press(c)
                c.games_source = lambda: (9, [], True)
                c.set_local(game=DH, where=sb.W_SWITCHBOARD, title=GAMES[DH])
            else:                                       # C's card is another one
                test_rooms.lists(c, {DH: GAMES[DH]})
                c.games_source = lambda: (9, [(DH, GAMES[DH])], False)
            c._info_all()
            for p in a.peers.values():
                p.games_asked = 0
            self.playing_until([a, b] if disc else [a, b, c], lambda: not a.rooms.has_game(c.hid, BM), "A knows")
            self.assertEqual(a.rooms.switch(0), (sb.E_NOT_IN_GAME, 1), disc)
            self.assertEqual(a.rooms.news_now()[1], "C doesn't have SATURN BOMBERMAN")
            self.not_stopped(a, b)

    def test_a_saturn_reads_the_refusal_with_no_name_cut(self):
        names = ("HOST", "TWELVELETTER", "ANOTHERNAME2", "THIRDPLAYER3")
        a, b, c, d = self.group(*names)
        a.rooms.create()
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.advance(2.5)
        for l in (b, c, d):
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 4, 5, "joined")
        want = ("TWELVELETTER doesn't have it", "TWELVELETTER, ANOTHERNAME2 don't have it", "3 players don't have it")
        for n, short in enumerate(want, 1):
            for l in (b, c, d)[:n]:
                test_rooms.lists(l, {DH: GAMES[DH]})
                l.games_source = lambda n=n: (20 + n, [(DH, GAMES[DH])], False)
                l._info_all()
            self.until(lambda: sum(a.rooms.has_game(l.hid, BM) for l in (b, c, d)) == 3 - n, 8, "A knows")
            self.assertEqual(a.rooms.start(), (sb.E_NOT_IN_GAME, n))
            self.assertEqual(a.rooms.news_now()[1], "%s %s have SATURN BOMBERMAN" % (
                ", ".join(names[1:n + 1]), "doesn't" if n == 1 else "don't"))   # the page: all of it
            self.assertEqual(a.rooms.news_now(short=True)[1], short)
            self.assertLessEqual(len(short), sb.NEWS_MAX)
            self.until(lambda: d.rooms.news_now()[1] == short, 5, "the others read it too")

    def test_a_menus_old_list_stands_while_its_new_one_is_fetched(self):
        a, b = self.group("A", "B")
        self.assertTrue(a.rooms.has_game(b.hid, BM))
        p = a.peers[b.hid]
        p.games_gen = (p.games_gen + 1) & 0xFF
        self.assertTrue(a.rooms.has_game(b.hid, BM))
        p.game = DH                                                             # a disc is in: only that one, now
        self.assertEqual((a.rooms.has_game(b.hid, BM), a.rooms.has_game(b.hid, DH)), (False, True))

    def test_an_announced_game_0_is_no_game(self):
        a, b = self.group("A", "B")
        for l in (a, b):
            l.games_source = lambda: (1, [], True)
            l._info_all()
        self.advance(1.5)
        for l in (a, b):
            self.assertEqual([l.rooms.has_game(x.hid, g) for x in (a, b) for g in (0, BM)], [False] * 4, l.name)

    def test_a_disc_with_no_list_is_offered_its_own_game_in_its_room(self):
        """A version 5 Lite disc on a DreamPi sends no list: its room's GAMES row for its game is HERE and PLAYABLE."""
        a, b = self.group("A", "B")
        h, call = self.menu(a, ver=5, caps=LITE, game=BM, title=b"SATURN BOMBERMAN", games=None)
        a.rooms.create()
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        rows = {g: fl for g, fl, _ in h.room_rows()}
        self.assertEqual(rows, {BM: sb.GAME_HERE | sb.GAME_THEIRS | sb.GAME_PLAYABLE, DH: sb.GAME_THEIRS})


if __name__ == "__main__":
    unittest.main()
