#!/usr/bin/env python3
"""Who is where, and who has the game, beside the newer leave, redial and hang-up rules: a version 6 menu's STATE and
ROOM codes, and a version 5 client's bytes, which must stay those of the helper before the status codes
(older_menu_bytes.txt, written by running this file's OlderMenuBytes against that helper with OLDER_MENU_RECORD=FILE).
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
BYTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "older_menu_bytes.txt")


class People(test_leave.Leave):
    """Test helpers; test_leave's own tests are not run again here."""

    def menu(self, l, ver=6, caps=MENU, game=0, title=b"AETHER", games=GAMES):
        """l's Saturn says HELLO; games None: before its MY_GAMES."""
        pf = os.path.join(self.dir, l.name + ".txt")
        with open(pf, "w") as f:
            f.write(l.name + "\n")
        h = sb.Helper(pf, links=l, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        listed = None if games is None else dict(games)
        if hasattr(h, "our_games"):
            h.line.keep_s, h.our_games.from_saturn, l.games_source = 60.0, listed, h.our_games.source
        else:                           # an older helper (test_room_versions)
            h.keep_line, h.client_games, l.games_source = True, listed, h.games_source
        call = h.new_call()
        self.ask(h, call, sb.T_HELLO, bytes([ver]) + struct.pack(">II", caps, game) + bytes([len(title)]) + title,
                 sb.T_WELCOME)
        return h, call

    def ask(self, h, call, t, body, want):
        got = sb.Decoder().feed(h.handle(call, t, 5, body))[0]
        self.assertEqual(got[0], want)
        return bytes(got[2])

    def go(self, *ls):
        """Their switchboards say GO and the game's first runs come in."""
        for l in ls:
            self.assertTrue(l.ls.boot.go(BM), l.name)
        for run in range(10):
            for l in ls:
                l.ls.from_saturn(sb.ls_up(run, 0))
            self.advance(0.05, dt=0.05)
        self.advance(1.5)

    def my_games(self, h, call, games):
        body = bytes([1, 0, len(games), 0, len(games)])
        for g, t in games.items():
            body += struct.pack(">I", g) + bytes([len(t)]) + t.encode()
        self.ask(h, call, sb.T_MY_GAMES, body, sb.T_OK)

    def seen(self, viewer, l):
        """(where in viewer's STATE, where in its ROOM row or None) for l, as a version 6 menu reads them."""
        viewer.status_client = True
        row, _ = self.row(viewer, l.name)
        rows = {}
        for b in viewer.rooms.screen._room_rows():
            rows[bytes(b[6:6 + b[5]]).decode()] = b[4]
        return row[0] if row else None, rows.get(l.name)

    def page(self, viewer, l):
        """(in the players' list, in the room's seats) on viewer's page; None: not there."""
        pf, source = os.path.join(self.dir, viewer.name + ".txt"), viewer.games_source
        with open(pf, "w") as f:
            f.write(viewer.name + "\n")
        st = sb.Companion(sb.Helper(pf, links=viewer, clock=self.clock)).state()[0]
        viewer.games_source = source
        lobby = {p["name"]: p["status"] for p in st["players"]}
        room = {p["name"]: p["status"] for p in (st["room"]["seats"] + st["room"]["watching"] if st["room"] else [])
                if "name" in p}
        return lobby.get(l.name), room.get(l.name)


for _n in [n for n in dir(People) if n.startswith("test_")]:
    setattr(People, _n, None)


class Status(People):
    def test_a_dropped_member_reads_offline_after_the_grace_while_its_seat_is_still_held(self):
        a, b, c = self.group("A", "B", "C")
        self.room(a, b, c)
        b.presence.set_here(False)
        self.advance(sb.RECONNECT_SAY_S + 2)
        self.assertEqual(self.seen(a, b), (sb.W_RECONNECTING, sb.W_RECONNECTING))
        self.assertEqual(self.page(a, b), ("Reconnecting", "Reconnecting"))
        self.advance(sb.AWAY_GRACE_S - sb.RECONNECT_SAY_S)
        for l in (a, c):
            self.assertEqual(self.seen(l, b), (sb.W_OFFLINE, sb.W_OFFLINE), l.name)
        self.assertEqual(self.page(a, b), ("Offline", "Offline"))
        self.assertEqual(self.page(b, b), ("Offline", "Offline"))
        self.assertEqual(self.row(a, "B", ver=5)[0][0], sb.W_RETURNING)
        self.advance(sb.GONE_LEAVE_S - sb.AWAY_GRACE_S - 10)
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])                    # held until GONE_LEAVE_S
        self.assertEqual(self.seen(a, b), (sb.W_OFFLINE, sb.W_OFFLINE))
        b.presence.set_here(True)                                                     # back in time: its room, its seat
        self.advance(1.5)
        self.assertEqual(self.seen(a, b), (sb.W_IN_ROOM, sb.W_IN_ROOM))
        b.presence.set_here(False)
        self.advance(sb.GONE_LEAVE_S + 5)
        self.assertEqual(self.seats(a)[:3], ["A", None, "C"])
        self.assertEqual(self.seen(a, b), (sb.W_GONE, None))                    # a menu lists no W_GONE

    def room(self, a, *others):
        a.rooms.create()
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.advance(2.5)
        for l in others:
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 1 + len(others), 5, "joined")
        self.advance(1.0)

    def test_a_member_who_leaves_the_running_game_reads_returning_then_in_the_room(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.advance(1.0)
        self.assertIn(self.seen(a, b)[0], (sb.W_WITH_ME, sb.W_WITH_OTHER))
        self.assertEqual(self.seen(a, b)[1], sb.W_PLAYING)
        self.press(b)                                                           # A+B+C+Start
        b.presence.set_here(False)
        self.advance(1.5)
        for l in (a, c):
            self.assertEqual(self.seen(l, b), (sb.W_RETURNING, sb.W_RETURNING), l.name)
        self.advance(20.0)
        h, call = self.menu(b, games=GAMES)                                     # Aether is back and polls
        self.ask(h, call, sb.T_POLL, b"\0\0", sb.T_STATE)
        self.play([a, c], 20)
        self.advance(1.5)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        for l in (a, c):
            self.assertEqual(self.seen(l, b), (sb.W_IN_ROOM, sb.W_IN_ROOM), l.name)
            self.assertEqual(self.seen(l, a if l is c else c)[1], sb.W_PLAYING, l.name)
        self.assertEqual(self.page(b, b)[1], "In the room")

    def test_a_lite_disc_back_from_the_running_game_reads_in_the_room(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.advance(1.0)
        self.press(b)
        b.presence.set_here(False)
        self.advance(20.0)
        h, call = self.menu(b, caps=LITE, game=BM, title=b"SATURN BOMBERMAN", games={BM: GAMES[BM]})   # its disc again
        self.ask(h, call, sb.T_POLL, b"\0\0", sb.T_STATE)
        self.play([a, c], 20)
        self.advance(1.5)
        for l in (a, c):
            self.assertEqual(self.seen(l, b), (sb.W_IN_ROOM, sb.W_IN_ROOM), l.name)

    def test_a_member_whose_game_never_ran_is_not_loading_for_the_whole_game(self):
        a, b, c = self.group("A", "B", "C")
        for l in (a, b, c):
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        self.room(a, b, c)
        self.assertEqual(a.rooms.host_start.press(), (0, 3))
        for l in (a, c):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title=GAMES[BM])
        self.advance(1.5)
        self.assertEqual(self.seen(a, b), (sb.W_LOADING, sb.W_LOADING))
        a.rooms.host_start.decide(sb.DEC_GO)                                               # the host starts without B
        self.advance(1.0)
        self.go(a, c)
        self.assertEqual(c.rooms.room().phase, sb.PH_PLAYING)
        self.assertEqual(self.seen(c, b), (sb.W_IN_ROOM, sb.W_IN_ROOM))         # on its menu, the others playing

    def test_our_own_row_says_loading_returning_and_a_member_we_are_not_linked_to_reads_offline(self):
        a, b, c = self.group("A", "B", "C")
        self.room(a, b, c)
        own = lambda: self.seen(b, b)[1]
        self.assertEqual(own(), sb.W_IN_ROOM)
        b.presence.loading, b.partner.want = True, BM
        self.assertEqual((own(), b.view.status_of(b.hid)), (sb.W_LOADING, (sb.W_LOADING, BM)))
        b.presence.loading = False
        b.presence.set_returning(True)
        self.assertEqual((own(), b.view.status_of(b.hid)), (sb.W_RETURNING, (sb.W_RETURNING, 0)))
        b.presence.set_returning(False)
        del a.peers[c.hid]
        self.assertEqual(self.seen(a, c), (None, sb.W_OFFLINE))

    def test_who_played_is_forgotten_once_that_start_or_room_is_over(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.advance(1.0)
        self.assertEqual({k[2] for k in a.played}, {a.hid, b.hid, c.hid})
        self.assertEqual({k[2] for k in c.played}, {a.hid, b.hid, c.hid})
        self.assertEqual(a.rooms.our_start.end_game(), (0, 0))
        self.advance(1.5)
        for l in ls:
            self.assertEqual(l.played, set(), l.name)
        c.played = {(1, 1, b.hid)}                                              # a room that is gone
        self.advance(1.0)
        self.assertEqual(c.played, set())

    def test_a_player_who_hangs_up_from_the_menu_is_out_of_the_room_at_once(self):
        a, b, c = self.group("A", "B", "C")
        self.room(a, b, c)
        h, call = self.menu(b)
        self.advance(1.0)
        self.assertEqual(self.seen(a, b), (sb.W_IN_ROOM, sb.W_IN_ROOM))
        self.ask(h, call, sb.T_BYE, b"\0", sb.T_OK)                             # Disconnect
        h.call_ended(call)
        b.presence.set_here(False)
        self.advance(1.5)
        for l in (a, c):
            where, member = self.seen(l, b)
            self.assertIsNone(member, l.name)
            self.assertNotIn(where, (sb.W_IN_ROOM, sb.W_RETURNING, sb.W_SWITCHBOARD), l.name)
        self.advance(sb.AWAY_GRACE_S)
        self.assertEqual(self.seen(a, b), (sb.W_OFFLINE, None))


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
        self.assertEqual(a.rooms.host_start.press(), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.news.now()[1], "B's games are not read yet")
        self.my_games(h, call, GAMES)
        self.advance(sb.GAMES_ASK_S + 2)
        self.assertEqual(self.seats(a)[:3], ["A", "B", None])
        self.assertEqual(a.rooms.host_start.press(), (0, 2))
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
        self.assertEqual(a.rooms.host_start.press(), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.news.now()[1], "B's games are not read yet")
        self.assertEqual(a.rooms.set_game(DH), (sb.E_NOT_IN_GAME, 1))
        self.advance(8.0)
        self.assertEqual(a.rooms.host_start.press(), (0, 2))

    def count(self, secs):
        self.addCleanup(setattr, sb, "START_COUNT_S", sb.START_COUNT_S)
        sb.START_COUNT_S = secs

    def test_the_start_counts_down_while_a_list_is_on_its_way(self):
        self.count(10.0)
        a, b = self.unread()
        self.assertEqual(a.rooms.host_start.press(), (0, 2))
        self.assertIsNotNone(a.rooms.room().count_end)
        self.advance(11.0)
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, b.hid])

    def test_a_list_that_turns_out_to_lack_the_game_stops_the_countdown_by_name(self):
        self.count(10.0)
        a, b = self.unread()
        b.games_source = lambda: (9, [(DH, GAMES[DH])], False)
        self.assertEqual(a.rooms.host_start.press(), (0, 2))
        self.advance(11.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, r.start, r.count_end), (sb.PH_IDLE, None, None))
        self.assertEqual(a.news.now()[1], "B doesn't have SATURN BOMBERMAN")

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
        self.assertEqual(a.rooms.our_start.switch(0), (0, 0))
        stop = a.ls.leaving.stop["frame"]
        self.until(lambda: b.ls.leaving.stop is not None and c.ls.leaving.stop is not None, 3, "every console hears the stop")
        self.play([a, b, c], 80, upto=stop)
        self.until(lambda: a.rooms.room().start["stamp"] != old, 5, "it starts again")
        st = a.rooms.room().start
        self.assertEqual((st["game"], st["plays"]), (BM, [a.hid, b.hid, c.hid]))
        self.assertNotIn(d.hid, st["watchers"])
        self.assertEqual(a.news.now()[1], "D doesn't have SATURN BOMBERMAN")
        self.advance(1.0)
        self.assertEqual((b.partner.want, c.partner.want, d.partner.want), (BM, BM, 0))

    def not_stopped(self, a, *others):
        self.advance(1.0)
        self.assertEqual((a.rooms.our_start.switching, a.rooms.room().phase), (None, sb.PH_PLAYING))
        for l in (a,) + others:
            self.assertTrue(l.ls.active and l.ls.leaving.stop is None, l.name)

    def test_a_switch_to_a_game_the_late_joiner_lacks_is_refused_and_nobody_is_stopped(self):
        a, b, c, d = self.late()
        self.assertEqual(a.rooms.our_start.switch(test_leave.GH), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.news.now()[1], "D doesn't have GUARDIAN HEROES")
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
            self.playing_until([a, b] if disc else [a, b, c], lambda: not a.rooms.who_plays.has_game(c.hid, BM), "A knows")
            self.assertEqual(a.rooms.our_start.switch(0), (sb.E_NOT_IN_GAME, 1), disc)
            self.assertEqual(a.news.now()[1], "C doesn't have SATURN BOMBERMAN")
            self.not_stopped(a, b)

    def test_burning_rangers_discs_from_before_and_after_a_new_id_never_start_together(self):
        t = "BURNING RANGERS"
        for old, new in ((0xEF512B0B, 0xA20FF819), (0xC0392131, 0xF174B014)):
            for host, guest in ((old, new), (new, old), (new, new)):
                with self.subTest(host="%08X" % host, guest="%08X" % guest):
                    self.setUp()
                    a, b = self.group("A", "B")
                    for l, g in ((a, host), (b, guest)):
                        test_rooms.lists(l, {g: t})
                        l.games_source = lambda g=g: (9, [(g, t)], False)
                        l.rooms.title_of = {g: t}.get        # the helper's own list names it
                        l._info_all()
                    for l in (a, b):
                        for p in l.peers.values():
                            p.games_asked = 0
                    self.advance(sb.GAMES_ASK_S + 2)
                    a.rooms.create()
                    self.until(lambda: self.room_of(b, a), 5, "B sees the room")
                    b.rooms.join(self.room_of(b, a).rid)
                    self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
                    if host == guest:
                        self.assertEqual(a.rooms.set_game(host), (0, 0))
                        self.assertEqual(a.rooms.host_start.press(), (0, 2))
                        continue
                    self.assertEqual(a.rooms.set_game(host), (sb.E_NOT_IN_GAME, 1))
                    self.assertRegex(a.news.now()[1], "^[AB] needs the (new|same) disc$")      # test_older_disc
                    self.assertIsNone(a.rooms.room().start)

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
            self.until(lambda: sum(a.rooms.who_plays.has_game(l.hid, BM) for l in (b, c, d)) == 3 - n, 8, "A knows")
            self.assertEqual(a.rooms.host_start.press(), (sb.E_NOT_IN_GAME, n))
            self.assertEqual(a.news.now()[1], "%s %s have SATURN BOMBERMAN" % (
                ", ".join(names[1:n + 1]), "doesn't" if n == 1 else "don't"))   # the page: all of it
            self.assertEqual(a.news.now(short=True)[1], short)
            self.assertLessEqual(len(short), sb.NEWS_MAX)
            self.until(lambda: d.news.now()[1] == short, 5, "the others read it too")

    def test_a_menus_old_list_stands_while_its_new_one_is_fetched(self):
        a, b = self.group("A", "B")
        self.assertTrue(a.rooms.who_plays.has_game(b.hid, BM))
        p = a.peers[b.hid]
        p.games_gen = (p.games_gen + 1) & 0xFF
        self.assertTrue(a.rooms.who_plays.has_game(b.hid, BM))
        p.game = DH                                                             # a disc is in: only that one, now
        self.assertEqual((a.rooms.who_plays.has_game(b.hid, BM), a.rooms.who_plays.has_game(b.hid, DH)), (False, True))

    def test_an_announced_game_0_is_no_game(self):
        a, b = self.group("A", "B")
        for l in (a, b):
            l.games_source = lambda: (1, [], True)
            l._info_all()
        self.advance(1.5)
        for l in (a, b):
            self.assertEqual([l.rooms.who_plays.has_game(x.hid, g) for x in (a, b) for g in (0, BM)], [False] * 4, l.name)

    def test_a_seated_player_who_is_reconnecting_is_not_asked_at_start(self):
        a, b, c = self.group("A", "B", "C")
        a.rooms.create()
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.advance(2.5)
        for l in (b, c):
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        b.games_source = lambda: (9, [(DH, GAMES[DH])], False)                  # another card, and then its call drops
        b._info_all()
        self.until(lambda: not a.rooms.who_plays.has_game(b.hid, BM), 8, "A knows")
        self.assertEqual(a.rooms.host_start.press(), (sb.E_NOT_IN_GAME, 1))
        b.presence.set_here(False)
        self.advance(sb.RECONNECT_SAY_S + 1.5)
        self.assertEqual(a.rooms.host_start.press(), (0, 2))
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, None, c.hid])

    def test_two_discs_with_no_list_share_the_game_both_announced(self):
        """The room's rows and a pair's pick list, on helpers with no folder."""
        a, b = self.group("A", "B")
        ha, _ = self.menu(a, ver=5, caps=LITE, game=BM, title=b"SATURN BOMBERMAN", games=None)
        self.menu(b, ver=5, caps=LITE, game=BM, title=b"SATURN BOMBERMAN", games=None)
        self.advance(1.5)
        a.partner.peer = lambda: a.peers[b.hid]
        self.assertEqual(ha.our_games.pick_list()[0], [(BM, sb.GAME_HERE | sb.GAME_THEIRS | sb.GAME_PLAYABLE, "SATURN BOMBERMAN")])
        a.rooms.create()
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        self.assertEqual(ha.our_games.pick_list()[0], [(BM, sb.GAME_HERE | sb.GAME_THEIRS | sb.GAME_PLAYABLE, "SATURN BOMBERMAN")])

    def test_a_disc_with_no_list_is_offered_its_own_game_in_its_room(self):
        """A version 5 Lite disc on a DreamPi sends no list: its room's GAMES row for its game is HERE and PLAYABLE."""
        a, b = self.group("A", "B")
        h, call = self.menu(a, ver=5, caps=LITE, game=BM, title=b"SATURN BOMBERMAN", games=None)
        a.rooms.create()
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        rows = {g: fl for g, fl, _ in h.our_games.room_rows()}
        self.assertEqual(rows, {BM: sb.GAME_HERE | sb.GAME_THEIRS | sb.GAME_PLAYABLE, DH: sb.GAME_THEIRS})


class NoGames(Lists):
    """A player whose card has no online games: never counted for a pick, a Start or a Restart, never in a seat the game
    uses. A menu says so with an empty list; one of version 5 sends nothing, and LIST_WAIT_S decides."""

    def empty(self, l, others, sends):
        """l's Saturn comes on with an empty card. sends: its menu says so (a list of 0 games)."""
        h, call = self.newcomer(others, l, games=None, ver=6 if sends else 5)
        if sends:
            self.my_games(h, call, {})
        return h, call

    def joined(self, a, *ls, **kw):
        for l in ls:
            l.rooms.join(self.room_of(l, a).rid, **kw)
            self.until(lambda: l.hid in a.rooms.room().members, 5, "joined")

    def hosting(self, *names, game=BM):
        ls = self.group(*names)
        ls[0].rooms.create()
        if game:
            self.assertEqual(ls[0].rooms.set_game(game), (0, 0))
        self.advance(2.5)
        return ls

    def plays(self, a, *who):
        """Start takes who, in that order, and nobody else."""
        self.assertEqual(a.rooms.host_start.press(), (0, len(who)))
        st = a.rooms.room().start
        self.assertEqual(([h for h in st["plays"] if h], st["watchers"]), ([l.hid for l in who], []))

    def test_joining_a_room_that_has_a_game_the_start_goes_without_it(self):
        for sends in (False, True):
            for wait in (0.0, 120.0):
                self.setUp()
                self.count(5.0)
                a, b, c, d = self.hosting("A", "B", "C", "D", game=DH)          # two seats
                self.empty(b, (a, c, d), sends)
                self.joined(a, b, c)
                self.advance(wait)
                self.assertEqual(a.rooms.host_start.press(), (0, 2), (sends, wait))
                self.advance(sb.LIST_WAIT_S + 1.0)                              # the count waits for the list, if it must
                self.assertEqual(self.seats(a)[:2], ["A", "C"], (sends, wait))  # C has the seat B held
                self.assertEqual(a.rooms.room().start["plays"], [a.hid, c.hid])
                self.assertNotIn(b.hid, a.rooms.room().start["watchers"])
                self.assertEqual(b.news.now(short=True)[1], "No online games on your card")
                self.assertIn(b.hid, a.rooms.room().members)

    def test_watching_a_room_with_no_game_it_stops_no_pick(self):
        for sends in (False, True):
            self.setUp()
            a, b, c = self.hosting("A", "B", "C", game=0)
            ha, _ = self.menu(a)
            self.empty(b, (a, c), sends)
            self.joined(a, c)
            self.joined(a, b, watch=True)
            self.advance(sb.LIST_WAIT_S + 1.0)
            self.assertEqual({g: bool(fl & sb.GAME_PLAYABLE) for g, fl, _ in ha.our_games.room_rows()}, {BM: True, DH: True})
            for game in (BM, DH, BM):
                self.assertEqual(a.rooms.set_game(game), (0, 0), sends)
            self.assertEqual(b.news.now()[1], "No online games on your card")
            self.plays(a, a, c)

    def test_there_before_any_game_is_picked_it_is_out_of_the_games_seats_at_the_pick(self):
        for sends in (False, True):
            self.setUp()
            a, b, c = self.hosting("A", "B", "C", game=0)
            self.empty(b, (a, c), sends)
            self.joined(a, b, c)
            self.advance(sb.LIST_WAIT_S + 1.0)
            self.assertEqual(a.rooms.set_game(DH), (0, 0), sends)
            self.assertEqual(self.seats(a)[:3], ["A", "C", "B"])
            self.assertTrue(a.rooms.room().mflags[b.hid] & sb.M_NO_GAME)
            self.plays(a, a, c)

    def test_it_leaves_its_seat_when_this_becomes_known_and_the_host_reads_who(self):
        a, b, c = self.hosting("A", "B", "C")
        self.empty(b, (a, c), False)
        self.joined(a, b, c)
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])
        self.until(lambda: self.seats(a)[:3] == ["A", None, "C"], sb.LIST_WAIT_S + 1.5, "B is out of P2")
        self.assertEqual(a.rooms.room().seat_of(b.hid), a.rooms.seating.used(a.rooms.room()))
        self.assertEqual(a.news.now()[1], "B has no online games")
        self.until(lambda: b.news.now()[1] == "No online games on your card", 2, "B reads why")
        for text in list(sb.OUT_ME.values()) + [sb.NO_GAMES_HERE]:
            self.assertLessEqual(len(text), sb.NEWS_MAX)
        self.assertEqual(c.rooms.seat(c.hid, 1)[0], 0)                          # P2 is free for C
        self.until(lambda: self.seats(a)[:3] == ["A", "C", None], 3, "C sits there")
        b.rooms.seat(b.hid, 2)                                                  # it takes a seat again: out again
        self.advance(3.0)
        self.assertEqual(self.seats(a)[:3], ["A", "C", None])

    def test_the_first_room_sent_with_the_new_game_has_it_out_of_its_seat(self):
        a, b, c = self.hosting("A", "B", "C", game=0)
        self.empty(b, (a, c), True)
        self.joined(a, b, c)
        self.advance(2.0)
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])
        sent, pack = [], sb.room_pack
        self.addCleanup(setattr, sb, "room_pack", pack)
        sb.room_pack = lambda r, now: (sent.append([s and s[0] for s in r.seats[:3]]), pack(r, now))[1]
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.assertEqual(sent[-1], [a.hid, None, c.hid])
        self.assertEqual(self.seats(a)[:3], ["A", None, "C"])

    def test_a_player_whose_games_go_while_the_room_loads_keeps_its_seat(self):
        a, b, c = self.hosting("A", "B", "C")
        h, call = self.menu(b)
        self.joined(a, b, c)
        self.advance(sb.GAMES_ASK_S + 2)
        self.plays(a, a, b, c)
        self.my_games(h, call, {})
        self.until(lambda: a.lists.no_games(b.hid), 5, "B's empty list is read")
        self.advance(2.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, r.playing), (sb.PH_LOADING, True))
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])

    def test_with_games_later_it_counts_and_plays_again(self):
        a, b = self.hosting("A", "B")
        h, call = self.empty(b, (a,), True)
        self.joined(a, b)
        self.advance(4.0)
        self.assertEqual(self.seats(a)[:2], ["A", None])
        self.assertEqual(a.rooms.host_start.press(), (sb.E_NOBODY, 0))
        self.my_games(h, call, {DH: GAMES[DH]})
        self.advance(sb.GAMES_ASK_S + 2)
        self.assertEqual(a.rooms.set_game(BM), (sb.E_NOT_IN_GAME, 1))           # some games: today's rule
        self.assertEqual(a.news.now()[1], "B doesn't have that game")
        self.my_games(h, call, {})
        self.advance(sb.GAMES_ASK_S + 2)
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.my_games(h, call, GAMES)
        self.advance(sb.GAMES_ASK_S + 2)
        self.assertEqual(self.seats(a)[:2], ["A", "B"])                         # back in the game's seats
        self.plays(a, a, b)

    def test_two_such_players(self):
        a, b, c, d = self.hosting("A", "TWELVELETTER", "ANOTHERNAME2", "D")
        self.empty(b, (a, c, d), False)
        self.empty(c, (a, b, d), False)
        self.joined(a, b, c, d)
        self.assertEqual(self.seats(a)[:4], ["A", "TWELVELETTER", "ANOTHERNAME2", "D"])
        self.advance(sb.LIST_WAIT_S + 2.0)
        self.assertEqual(self.seats(a)[:4], ["A", None, None, "D"])
        self.assertEqual(a.news.now()[1], "TWELVELETTER, ANOTHERNAME2 have no online games")
        self.assertEqual(a.news.now(short=True)[1], "2 players have no online games")
        self.assertEqual(a.rooms.set_game(DH), (0, 0))
        self.assertEqual(self.seats(a)[:2], ["A", "D"])
        self.plays(a, a, d)

    def test_the_host_may_be_such_a_player(self):
        for sends in (False, True):
            self.setUp()
            a, b, c = self.hosting("A", "B", "C", game=0)
            ha, _ = self.empty(a, (b, c), sends)
            self.joined(a, b, c)
            self.advance(sb.LIST_WAIT_S + 1.0)
            rows = {g: fl for g, fl, _ in ha.our_games.room_rows()}
            self.assertEqual(rows, {g: sb.GAME_THEIRS | sb.GAME_PLAYABLE for g in (BM, DH)})
            self.assertEqual(a.rooms.set_game(DH), (0, 0), sends)
            self.assertEqual(sorted(self.seats(a)[:2]), ["B", "C"])
            self.advance(1.0)
            self.assertEqual(a.news.now()[1], "No online games on your card")
            self.assertEqual(a.rooms.host_start.press(), (0, 2))
            self.assertEqual(sorted(a.rooms.room().start["plays"]), sorted([b.hid, c.hid]))
            self.assertEqual(a.partner.want, 0)

    def test_nobody_with_games_has_no_playable_row(self):
        a, b = self.hosting("A", "B", game=0)
        ha, _ = self.empty(a, (b,), True)
        self.empty(b, (a,), True)
        self.joined(a, b)
        self.advance(5.0)
        self.assertEqual((a.rooms.who_plays.counted(a.rooms.room()), ha.our_games.room_rows()), ([], []))
        a.peers[b.hid].games = {}
        a.rooms.title_of = lambda g: GAMES[g]
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.assertEqual(a.rooms.host_start.press(), (sb.E_NOBODY, 0))

    def test_restart_and_a_switch_do_not_ask_it(self):
        for game in (0, test_leave.GH):
            self.setUp()
            a, b, c = ls = self.room3()
            self.play(ls, 40)
            d = self.make("D", game=0, stagger=0)
            d.rooms_client = True
            self.playing_until(ls, lambda: self.room_of(d, a) and all(d.hid in l.peers for l in ls), "D is linked")
            self.empty(d, ls, False)
            d.rooms.join(self.room_of(d, a).rid)
            self.playing_until(ls, lambda: d.hid in a.rooms.room().members and a.lists.no_games(d.hid), "A knows")
            old = a.rooms.room().start["stamp"]
            self.assertEqual(a.rooms.our_start.switch(game), (0, 0))
            stop = a.ls.leaving.stop["frame"]
            self.until(lambda: b.ls.leaving.stop is not None and c.ls.leaving.stop is not None, 3, "every console hears the stop")
            self.play(ls, 80, upto=stop)
            self.until(lambda: a.rooms.room().start["stamp"] != old, 5, "it starts")
            st = a.rooms.room().start
            self.assertEqual((st["game"], st["plays"], st["watchers"]), (game or BM, [a.hid, b.hid, c.hid], []))

    def test_a_player_whose_card_is_empty_now_does_not_block_restart(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.press(b)                                                           # back to its menu, another card in
        b.games_source = lambda: (9, [], False)
        b.set_local(game=0, title="AETHER", where=sb.W_SWITCHBOARD)
        self.playing_until([a, c], lambda: a.lists.no_games(b.hid), "A knows")
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])                    # no seat moves while they play
        old = a.rooms.room().start["stamp"]
        self.assertEqual(a.rooms.our_start.switch(0), (0, 0))
        stop = a.ls.leaving.stop["frame"]
        self.play([a, c], 80, upto=stop)
        self.until(lambda: a.rooms.room().start["stamp"] != old, 5, "it starts")
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, None, c.hid])

    def test_a_disc_in_the_drive_is_a_game(self):
        a, b = self.hosting("A", "B")
        self.menu(b, ver=5, caps=LITE, game=BM, title=b"SATURN BOMBERMAN", games=None)
        self.joined(a, b)
        self.advance(sb.LIST_WAIT_S + 5.0)
        self.assertFalse(a.lists.no_games(b.hid) or b.lists.no_games(b.hid))
        self.plays(a, a, b)
        a.peers[b.hid].games, a.peers[b.hid].games_have = {}, a.peers[b.hid].games_gen
        a.peers[b.hid].lflags &= ~sb.L_PLAIN                                    # its menu's empty list, and a disc in
        self.assertTrue(a.rooms.who_plays.has_game(b.hid, BM))

    def test_a_menu_first_seen_late_has_its_whole_wait(self):
        """The wait counts from the menu, not from the helper's start or its Saturn's absence."""
        a, b = self.group("A", "B")
        b.presence.set_here(False)
        self.advance(1.5)
        self.empty(b, (a,), False)
        b.presence.set_here(False)
        b.lists.listless.clear()
        a.lists.listless.clear()
        self.advance(3 * sb.LIST_WAIT_S)
        self.assertFalse(b.lists.no_games(b.hid))
        b.presence.set_here(True)
        self.advance(sb.LIST_WAIT_S - 2.0)
        self.assertFalse(a.lists.no_games(b.hid) or b.lists.no_games(b.hid))
        self.advance(4.0)
        self.assertTrue(a.lists.no_games(b.hid) and b.lists.no_games(b.hid))


for _n in [n for n in dir(NoGames) if n.startswith("test_") and n not in vars(NoGames)]:
    setattr(NoGames, _n, None)


class WhyNot(NoGames):
    """Why a player is not counted, as it reads it, as the host does and on the page: no online games, a card that did
    not answer (the menu's MY_GAMES says so), or a list that never came."""

    def unread(self, h, call):
        self.ask(h, call, sb.T_MY_GAMES, bytes([1, 2, 0, 0, 0]), sb.T_OK)

    def silent(self, l, others):
        """l's Saturn comes on with a card that does not answer."""
        h, call = self.newcomer(others, l, games=None)
        self.unread(h, call)
        return h, call

    def picks(self, h):
        """The page's words where the host picks a game and its own list is empty."""
        room = sb.Companion(h).state()[0]["room"]
        return None if room["games"] else room["no_games"]

    def test_a_card_that_does_not_answer_is_said_as_that_and_at_once(self):
        a, b, c = self.hosting("A", "B", "C")
        self.joined(a, b, c)
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])
        h, call = self.silent(b, (a, c))
        self.advance(2.5)                                                       # not LIST_WAIT_S
        self.assertTrue(a.rooms.room().mflags[b.hid] & sb.M_NO_GAME)
        self.assertEqual(self.seats(a)[:3], ["A", None, "C"])
        self.assertEqual(a.news.now()[1], "B's SD card isn't answering")
        self.assertEqual(b.news.now()[1], "The SD card isn't answering")
        for game in (DH, BM):
            self.assertEqual(a.rooms.set_game(game), (0, 0))
        self.plays(a, a, c)
        self.assertEqual(a.rooms.room().news[1], "B's SD card isn't answering")
        self.advance(1.0)
        self.assertEqual(c.news.now()[1], "B's SD card isn't answering")
        self.assertEqual(b.news.now()[1], "The SD card isn't answering")

    def test_the_card_answers_later_and_its_player_plays(self):
        a, b, c = self.hosting("A", "B", "C")
        h, call = self.silent(b, (a, c))
        self.joined(a, b, c)
        self.advance(4.0)
        self.assertEqual(self.seats(a)[:3], ["A", None, "C"])
        self.ask(h, call, sb.T_MY_GAMES, bytes([1, 0, 9, 0, 0]), sb.T_OK)
        self.assertEqual(b.lists.no_games(b.hid), sb.OUT_CARD)                        # until the whole list is here
        self.my_games(h, call, GAMES)
        self.advance(sb.GAMES_ASK_S + 2)
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])
        self.plays(a, a, b, c)

    def test_a_host_whose_card_does_not_answer(self):
        a, b = self.hosting("A", "B", game=0)
        h, call = self.silent(a, (b,))
        self.joined(a, b)
        self.advance(1.5)
        self.assertEqual((a.news.now()[1], self.picks(h)), ("The SD card isn't answering",) * 2)
        self.my_games(h, call, {})
        self.advance(1.5)
        self.assertEqual((a.news.now()[1], self.picks(h)), ("No online games on your card",) * 2)
        self.my_games(h, call, GAMES)
        self.assertIsNone(self.picks(h))

    def test_a_redial_with_the_card_silent_drops_the_list_it_sent_before(self):
        a, b = self.hosting("A", "B")
        h, call = self.menu(b, games=GAMES)
        self.joined(a, b)
        self.advance(1.5)
        self.assertFalse(a.lists.no_games(b.hid))
        hello = bytes([6]) + struct.pack(">II", MENU, 0) + b"\6AETHER"
        self.ask(h, call, sb.T_HELLO, hello, sb.T_WELCOME)
        self.assertFalse(b.lists.no_games(b.hid))                                     # the list stands until the menu says
        self.unread(h, call)
        self.assertIsNone(h.our_games.from_saturn)
        self.advance(1.5)
        self.assertEqual((a.lists.no_games(b.hid), b.lists.no_games(b.hid)), (sb.OUT_CARD,) * 2)
        self.ask(h, call, sb.T_HELLO, hello, sb.T_WELCOME)
        self.assertEqual(b.lists.no_games(b.hid), sb.OUT_CARD)                        # and so does this
        self.ask(h, call, sb.T_HELLO, b"\5" + hello[1:], sb.T_WELCOME)          # a version 5 menu never says it
        self.assertFalse(b.card_unread)
        self.unread(h, call)
        self.ask(h, call, sb.T_MY_GAMES, bytes([1, 1, 0, 0, 0]), sb.T_OK)       # its list given up: the folder's again
        self.assertFalse(b.card_unread)

    def test_a_helpers_own_folder_does_not_stand_in_for_a_card_that_does_not_answer(self):
        a, b = self.hosting("A", "B")
        h, call = self.newcomer((a,), b, games=None)
        h.shelf.listing, h.shelf.plain = lambda: [(BM, GAMES[BM])], lambda: False
        self.unread(h, call)
        self.assertEqual((h.our_games.mine(), b.lists.no_games(b.hid)), (([], True), sb.OUT_CARD))

    def test_a_list_that_lost_a_page_is_not_read_never_no_games(self):
        a, b, c = self.hosting("A", "B", "C")
        h, call = self.newcomer((a, c), b, games=None)
        page = bytes([1, 0, 2, 0, 1]) + struct.pack(">I", BM) + bytes([16]) + b"SATURN BOMBERMAN"
        self.ask(h, call, sb.T_MY_GAMES, page, sb.T_OK)                         # one game of two
        self.joined(a, b, c)
        self.advance(sb.LIST_WAIT_S + 2.0)
        self.assertEqual(a.news.now()[1], "B's games are not read yet")
        self.assertEqual(b.news.now()[1], "Your games are not read yet")
        self.plays(a, a, c)
        self.assertEqual(a.rooms.room().news[1], "B's games are not read yet")
        self.my_games(h, call, GAMES)                                           # sent again, whole
        self.advance(sb.GAMES_ASK_S + 2)
        self.assertFalse(a.lists.no_games(b.hid))

    def test_a_helper_with_no_list_now_answers_no_empty_one(self):
        a, b = self.hosting("A", "B")
        self.joined(a, b)
        h, call = self.menu(b, games=None)                                      # its list is gone; A asked for it before
        p = a.peers[b.hid]
        p.games = None
        b.peers[a.hid].games_answered = 0
        a._send(sb.D_GAMES_Q, b"\0", p)
        for _ in range(4):
            self.advance(0.1, dt=0.05)
            self.assertFalse(p.games is not None or a.lists.no_games(b.hid))

    def test_a_page_from_the_call_before_completes_no_list(self):
        a, b = self.hosting("A", "B")
        h, call = self.newcomer((a,), b, games=None)
        name = bytes([16]) + b"SATURN BOMBERMAN"
        self.ask(h, call, sb.T_MY_GAMES, bytes([1, 0, 2, 1, 1]) + struct.pack(">I", DH) + name, sb.T_OK)
        self.ask(h, call, sb.T_HELLO, bytes([6]) + struct.pack(">II", MENU, 0) + b"\6AETHER", sb.T_WELCOME)
        self.ask(h, call, sb.T_MY_GAMES, bytes([1, 0, 2, 0, 1]) + struct.pack(">I", BM) + name, sb.T_OK)
        self.assertIsNone(h.our_games.from_saturn)

    def test_a_folder_not_read_in_time_is_said_as_that(self):
        a, b = self.group("A", "B")
        a.rooms.create()
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.advance(2.5)
        a.peers[b.hid].games = a.peers[b.hid].games_have = None                 # its own folder's list, never answered
        a.peers[b.hid].games_asked = self.clock() + 60.0
        self.joined(a, b)
        self.until(lambda: self.seats(a)[:2] == ["A", None], sb.LIST_WAIT_S + 2, "B is out of P2")
        self.assertEqual(a.news.now()[1], "B's games are not read yet")
        a.peers[b.hid].games_asked = 0
        self.until(lambda: self.seats(a)[:2] == ["A", "B"], 5, "read: B is back")

    def test_a_lobby_disc_with_no_folder_has_no_card(self):
        a, b = self.hosting("A", "B")
        h, call = self.newcomer((a,), b, games=None, caps=LITE, title=b"SATURN ONLINE")
        self.joined(a, b)
        self.advance(sb.LIST_WAIT_S + 2.0)
        self.assertEqual(b.news.now()[1], "No online games on this console")
        self.assertEqual(a.news.now()[1], "B has no online games")

    def test_start_says_why_each_player_is_left_out(self):
        for who, line, short in (
                ("B", "BEN has no online games", None),
                ("BC", "BEN has no online games; CARA's SD card isn't answering", "2 players can't play"),
                ("CD", "CARA's, DAN's SD cards aren't answering", None),
                ("CDE", "CARA's, DAN's, TWELVELETTER's SD cards aren't answering",
                 "3 players' SD cards aren't answering")):
            self.setUp()
            a, b, c, d, e, f = ls = self.hosting("ANNA", "BEN", "CARA", "DAN", "TWELVELETTER", "F")
            if "B" in who:
                self.empty(b, [l for l in ls if l is not b], True)
            for l, n in ((c, "C"), (d, "D"), (e, "E")):
                if n in who:
                    self.silent(l, [o for o in ls if o is not l])
            self.joined(a, f)
            self.joined(a, *[l for l, n in ((b, "B"), (c, "C"), (d, "D"), (e, "E")) if n in who], watch=True)
            self.advance(2.0)
            self.plays(a, a, f)
            self.assertEqual(a.news.now()[1], line)
            self.assertEqual(a.rooms.room().news[1], short or line)

    def test_a_pick_names_a_player_who_only_watches(self):
        a, b, c = self.hosting("A", "B", "C", game=0)
        test_rooms.lists(c, {BM: GAMES[BM]})
        c._info_all()
        self.joined(a, b)
        self.joined(a, c, watch=True)
        self.advance(sb.GAMES_ASK_S + 2)
        a.rooms.title_of = GAMES.get
        self.assertEqual(a.rooms.set_game(DH), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.news.now(short=True)[1], "C doesn't have DIE HARD ARCADE")

    def test_a_saturn_reads_each_reason_whole(self):
        for why in sb.OUT_ME:
            for n in (1, 2, 20):
                short = sb.WhoPlays._out_line(["TWELVELETTER"] * n, why)[1]
                self.assertLessEqual(len(short), sb.NEWS_MAX)
                self.assertEqual(short.startswith("TWELVELETTER"), n == 1)

    def counted_down(self, a):
        """The seconds from A's Start to the load."""
        t = self.clock()
        self.assertEqual(a.rooms.host_start.press()[0], 0)
        self.until(lambda: a.rooms.room().start, 30, "the load begins")
        return self.clock() - t

    def test_the_countdown_does_not_wait_for_a_menu_that_sends_no_empty_list(self):
        """Seen half a second before Start: a version 5 menu, a version 6 one's empty list, a silent card."""
        for how in ("version 5", "empty", "silent"):
            self.setUp()
            self.count(5.0)
            a, b, c = self.hosting("A", "B", "C")
            self.joined(a, b, c)
            if how == "silent":
                self.silent(b, (a, c))
            else:
                self.empty(b, (a, c), how == "empty")
            self.advance(0.5)
            self.assertLess(self.counted_down(a), 5.5, how)
            self.assertEqual(a.rooms.room().start["plays"], [a.hid, None, c.hid], how)
            self.advance(0.5)
            self.assertEqual(b.news.now()[1], "The SD card isn't answering" if how == "silent" else
                             "No online games on your card", how)

    def test_the_countdown_still_waits_for_a_list_that_is_sure_to_come(self):
        self.count(5.0)
        a, b, c = self.hosting("A", "B", "C")
        self.joined(a, b, c)
        h, call = self.newcomer((a, c), b, games=None)
        self.advance(0.5)
        self.assertEqual(a.rooms.host_start.press(), (0, 3))
        self.advance(4.5)
        self.assertEqual({l.news.now()[1] for l in (a, b, c)}, {"Starting in 5 s"})
        self.advance(1.5)
        self.assertIsNone(a.rooms.room().start)
        self.assertEqual({l.news.now()[1] for l in (a, b, c)}, {"B's games are not read yet"})
        said = a.news.last[0], a.rooms.room().news
        self.advance(2.0)
        self.assertIsNone(a.rooms.room().start)
        self.assertEqual((a.news.last[0], a.rooms.room().news), said)          # once
        self.my_games(h, call, GAMES)
        self.until(lambda: a.rooms.room().start, 5, "the load begins")
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, b.hid, c.hid])

    def test_each_countdown_says_whose_list_it_waits_for(self):
        self.count(5.0)
        self.wait_long(60.0)
        a, b = self.hosting("A", "B")
        self.joined(a, b)
        self.newcomer((a,), b, games=None)
        self.advance(0.5)
        for _ in range(2):
            self.assertEqual(a.rooms.host_start.press(), (0, 2))
            self.advance(6.0)
            self.assertEqual(b.news.now()[1], "B's games are not read yet")
            self.assertEqual(a.rooms.host_start.decide(sb.DEC_CANCEL), (0, 0))
            self.advance(1.0)
            self.assertEqual(b.news.now()[1], "A cancelled the start")

    def wait_long(self, secs):
        self.addCleanup(setattr, sb, "LIST_WAIT_S", sb.LIST_WAIT_S)
        sb.LIST_WAIT_S = secs

    def test_the_countdown_does_not_wait_for_a_player_past_the_games_seats(self):
        self.count(5.0)
        self.wait_long(60.0)
        a, b, c = self.hosting("A", "B", "C", game=DH)                          # two seats
        self.joined(a, c, b)
        self.newcomer((a, c), b, games=None)
        self.advance(1.0)
        self.assertEqual(self.seats(a)[:3], ["A", "C", "B"])
        self.assertTrue(a.lists.due(b.hid) and a.lists.sends_list(b.hid))
        self.assertLess(self.counted_down(a), 5.5)

    def test_the_countdown_does_not_wait_for_a_player_who_is_reconnecting(self):
        self.count(5.0)
        self.wait_long(60.0)
        a, b, c = self.hosting("A", "B", "C")
        self.joined(a, b, c)
        self.newcomer((a, c), b, games=None)
        self.advance(1.0)
        b.presence.set_here(False)
        self.advance(sb.RECONNECT_SAY_S + 1.5)
        self.assertTrue(a.lists.due(b.hid) and a.rooms.reconnecting(b.hid))
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])
        self.assertLess(self.counted_down(a), 5.5)
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, None, c.hid])

    def test_the_player_is_told_once_not_at_every_tick(self):
        a, b = self.hosting("A", "B")
        self.empty(b, (a,), True)
        self.joined(a, b)
        self.advance(3.0)
        seq = b.news.last[0]
        self.assertEqual(b.news.now()[1], "No online games on your card")
        self.advance(4.0)
        self.assertEqual(b.news.last[0], seq)

    def test_with_every_seat_taken_it_watches(self):
        a, b, c = self.hosting("A", "B", "C", game=DH)
        self.joined(a, b, c)
        r = a.rooms.room()
        r.seats[2:] = [(c.hid, i) for i in range(len(r.seats) - 2)]
        self.empty(b, (a, c), True)
        self.advance(2.0)
        self.assertIsNone(r.seat_of(b.hid))
        self.assertTrue(r.detached(b.hid))
        self.assertIn("B", self.watching(a))

    def test_the_host_is_not_named_to_itself(self):
        a, b, c = self.hosting("A", "B", "C")
        self.joined(a, b, c)
        said = []
        tell, a.news.tell = a.news.tell, lambda text, short=None: (said.append(text), tell(text, short))
        self.empty(a, (b, c), True)
        self.empty(b, (a, c), True)
        self.advance(2.0)
        self.assertEqual(sorted(said), ["B has no online games", "No online games on your card"])

    def test_the_page_names_only_counted_players_as_lacking_a_game(self):
        a, b, c = self.hosting("A", "B", "C", game=0)
        ha, _ = self.menu(a)
        self.empty(b, (a, c), True)
        test_rooms.lists(c, {BM: GAMES[BM]})
        c._info_all()
        self.joined(a, b, c)
        self.advance(sb.GAMES_ASK_S + 2)
        games = {g["title"]: g["without"] for g in sb.Companion(ha).state()[0]["room"]["games"]}
        self.assertEqual(games, {GAMES[DH]: ["C"], GAMES[BM]: []})


for _n in [n for n in dir(WhyNot) if n.startswith("test_") and n not in vars(WhyNot)]:
    setattr(WhyNot, _n, None)


class NeedsPlayers(Lists):
    """A player alone in a room with a game picked reads why nothing starts."""

    LINE = "SATURN BOMBERMAN needs 2 players"

    def alone(self):
        a, b = self.group("A", "B")
        a.rooms.create()
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.advance(2.5)
        return a, b

    def test_the_line_stays_with_one_sequence_while_it_is_true(self):
        a, b = self.alone()
        seq, text = a.news.now()
        self.assertEqual(text, self.LINE)
        self.assertEqual(a.news.now(short=True), (seq, self.LINE))
        self.assertEqual(sb.NEWS_S, 15.0)
        for _ in range(12):
            self.advance(5.0)
            self.assertEqual(a.news.now(), (seq, self.LINE))

    def test_a_second_player_removes_it_and_leaving_brings_it_back(self):
        a, b = self.alone()
        seq = a.news.now()[0]
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        self.advance(sb.NEWS_S + 1)
        self.assertEqual(a.news.now(), (0, ""))
        b.rooms.leave()
        self.until(lambda: len(a.rooms.room().members) == 1, 5, "left")
        self.advance(sb.NEWS_S + 1)
        again = a.news.now()
        self.assertEqual(again[1], self.LINE)
        self.assertNotEqual(again[0], seq)

    def test_other_news_shows_first_and_the_line_returns_once(self):
        a, b = self.alone()
        seq = a.news.now()[0]
        a.news.tell("Something happened")
        news = a.news.now()
        self.assertEqual(news[1], "Something happened")
        self.advance(sb.NEWS_S - 1.0)
        self.assertEqual(a.news.now(), news)
        self.advance(2.0)
        back = a.news.now()
        self.assertEqual(back[1], self.LINE)
        self.assertNotIn(back[0], (seq, news[0]))
        for _ in range(5):
            self.advance(7.0)
            self.assertEqual(a.news.now(), back)
        a.news.tell("And again")
        self.assertEqual(a.news.now()[1], "And again")

    def test_no_game_picked_no_line_and_unpicking_removes_it(self):
        a, b = self.alone()
        self.assertEqual(a.rooms.set_game(0)[0], 0)
        self.assertEqual(a.news.now(), (0, ""))
        a.rooms.set_game(BM)
        self.assertEqual(a.news.now()[1], self.LINE)
        a.rooms.set_game(DH)
        self.assertEqual(a.news.now()[1], "DIE HARD ARCADE needs 2 players")
        a.rooms.leave()
        self.assertEqual(a.news.now(), (0, ""))

    def test_none_for_a_player_with_no_games_of_their_own(self):
        a, b = self.alone()
        a.games_source = lambda: (0, [], False)
        a.local["game"] = 0
        self.assertTrue(a.lists.no_games(a.hid))
        self.assertEqual(a.news.now(), (0, ""))

    def test_none_while_the_start_counts_down_or_the_game_plays(self):
        a, b = self.alone()
        self.assertEqual(a.news.now()[1], self.LINE)
        a.rooms.room().count_end = self.clock() + 5
        self.assertEqual(a.news.now(), (0, ""))
        a.rooms.room().count_end = None
        a.rooms.room().playing, a.rooms.room().phase = True, sb.PH_PLAYING
        self.assertEqual(a.news.now(), (0, ""))

    def test_enough_people_who_cannot_play_get_the_lines_that_say_so(self):
        a, b = self.unread()
        self.assertEqual(a.rooms.host_start.press()[0], sb.E_NOT_IN_GAME)
        self.assertEqual(a.news.now()[1], "B's games are not read yet")
        self.advance(sb.NEWS_S + 1)
        self.assertEqual(a.news.now(), (0, ""))

    def test_a_title_too_long_reads_needs_2_players(self):
        a, b = self.alone()
        a.rooms.room().title = "A GAME WITH A VERY LONG TITLE INDEED"
        self.assertEqual(a.news.now(short=True)[1], "Needs 2 players")
        self.assertEqual(a.news.now()[1], "A GAME WITH A VERY LONG TITLE INDEED needs 2 players")

    def test_a_watcher_alone_with_us_does_not_count(self):
        a, b = self.alone()
        b.rooms.join(self.room_of(b, a).rid, watch=True)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        self.advance(sb.NEWS_S + 1)
        self.assertEqual(a.news.now()[1], self.LINE)

    def test_the_page_shows_it(self):
        a, b = self.alone()
        pf = os.path.join(self.dir, "A.txt")
        with open(pf, "w") as f:
            f.write("A\n")
        h = sb.Helper(pf, links=a, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        self.assertEqual(sb.Companion(h).state()[0]["news"], self.LINE)


for _n in [n for n in dir(NeedsPlayers) if n.startswith("test_") and n not in vars(NeedsPlayers)]:
    setattr(NeedsPlayers, _n, None)


class OlderMenuBytes(People):
    """WELCOME, STATE, ROOMS and ROOM to a version 5 menu and a version 5 Lite disc through one evening: byte for byte
    what the helper before the status codes sent."""

    def evening(self, caps, game, title):
        out = []
        names = ("V", "A", "B", "C", "D", "E")
        v, a, b, c, d, e = ls = [self.make(n, hid=i + 1) for i, n in enumerate(names)]
        v.line.ms = 0                                       # it never says how long its line takes: no number anywhere
        self.until(lambda: self.meshed(ls), 60, "linked")
        for l in ls:
            test_rooms.lists(l, GAMES)
            l.rooms_client = True
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
            l.set_local(game=0, title="SATURN ONLINE")
            l._info_all()
        for l in ls:
            for p in l.peers.values():
                p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        pf = os.path.join(self.dir, "V.txt")
        with open(pf, "w") as f:
            f.write("V\n")
        h = sb.Helper(pf, links=v, clock=self.clock)
        h.our_games.from_saturn = dict(GAMES)
        call = h.new_call()
        hello = bytes([5]) + struct.pack(">II", caps, game) + bytes([len(title)]) + title

        def snap(what):
            start = total = 0
            while start <= total:                           # a menu told to LOAD gets no STATE: asked of Links
                body = v.view.state_body(True, 0, 5, start)
                out.append("%08X %s STATE %s" % (caps, what, body.hex()))
                total = body[2 + 20 * body[1]] - 1
                start += max(body[1], 1)
            for t, name in ((sb.T_ROOMS_Q, "ROOMS"), (sb.T_ROOM_Q, "ROOM")):
                got = sb.Decoder().feed(h.handle(call, t, 7, b"\0"))[0]
                out.append("%08X %s %s %s" % (caps, what, name, bytes(got[2]).hex()))
        got = sb.Decoder().feed(h.handle(call, sb.T_HELLO, 1, hello))[0]
        out.append("%08X hello WELCOME %s" % (caps, bytes(got[2]).hex()))
        self.advance(1.5)
        snap("everyone in the lobby")
        d.rooms.create()                                    # another room
        d.rooms.set_game(DH)
        a.rooms.create()
        a.rooms.set_game(BM)
        self.advance(2.5)
        snap("two rooms")
        for l in (b, c, v):
            l.rooms.join(self.room_of(l, a).rid, watch=l is v)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 4, 5, "joined")
        self.advance(1.5)
        snap("in the room")
        c.presence.set_here(False)
        self.advance(4.0)
        snap("C dropped 4 s")
        self.advance(sb.RECONNECT_SAY_S)
        snap("C reconnecting")
        self.advance(30.0)
        snap("C gone 40 s")
        c.presence.set_here(True)
        e.presence.said_bye = True
        e.presence.set_here(False)                                # not in a room, hung up
        self.advance(2.0)
        snap("E off the call")
        self.advance(30.0)
        snap("E off for long")
        a.rooms.host_start.press()
        self.advance(1.0)
        snap("the start stands")
        b.presence.loading = True
        b.presence.set_here(False)
        self.advance(1.5)
        snap("B loads")
        b.presence.loading = False
        b.presence.set_here(True)
        for l in (a, b, c):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title=GAMES[BM])
        self.advance(1.5)
        snap("on their disc")
        a.rooms.host_start.decide(sb.DEC_GO)                           # V, a watcher, never loads
        self.advance(1.0)
        self.go(a, b, c)
        self.assertEqual(v.rooms.room().phase, sb.PH_PLAYING)
        snap("they play")
        c.set_local(where=sb.W_SWITCHBOARD)                 # C leaves the running game
        c.presence.set_returning(True)
        self.advance(1.5)
        snap("C returns")
        c.presence.set_returning(False)
        c.set_local(game=0, title="SATURN ONLINE")
        self.advance(1.5)
        snap("C is back")
        c.rooms.leave_all("our player hung up")
        c.presence.said_bye = True
        c.presence.set_here(False)
        self.advance(1.5)
        snap("C hung up")
        v.peers[b.hid].state = "lost"
        snap("B's helper lost")
        return out

    def test_a_version_5_client_reads_the_bytes_it_always_did(self):
        got = []
        for caps, game, title in ((MENU, 0, b"AETHER"), (LITE, BM, b"SATURN BOMBERMAN")):
            for l in self.all:
                l.close()
            self.setUp()
            got += self.evening(caps, game, title)
        record = os.environ.get("OLDER_MENU_RECORD")
        if record:
            with open(record, "w") as f:
                f.write("\n".join(got) + "\n")
        with open(BYTES) as f:
            want = f.read().split("\n")[:-1]
        self.assertEqual(len(got), len(want))
        for g, w in zip(got, want):
            self.assertEqual(g, w)


if __name__ == "__main__":
    unittest.main()
