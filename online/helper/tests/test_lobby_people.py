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

    def go(self, *ls):
        """Their switchboards say GO and the game's first runs come in."""
        for l in ls:
            self.assertTrue(l.ls.go(BM), l.name)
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
        for b in viewer.rooms.room_rows():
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
        b.set_present(False)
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
        b.set_present(True)                                                     # back in time: its room, its seat
        self.advance(1.5)
        self.assertEqual(self.seen(a, b), (sb.W_IN_ROOM, sb.W_IN_ROOM))
        b.set_present(False)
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
        b.set_present(False)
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
        b.set_present(False)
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
        self.assertEqual(a.rooms.start(), (0, 3))
        for l in (a, c):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title=GAMES[BM])
        self.advance(1.5)
        self.assertEqual(self.seen(a, b), (sb.W_LOADING, sb.W_LOADING))
        a.rooms.decide(sb.DEC_GO)                                               # the host starts without B
        self.advance(1.0)
        self.go(a, c)
        self.assertEqual(c.rooms.room().phase, sb.PH_PLAYING)
        self.assertEqual(self.seen(c, b), (sb.W_IN_ROOM, sb.W_IN_ROOM))         # on its menu, the others playing

    def test_a_player_who_hangs_up_from_the_menu_is_out_of_the_room_at_once(self):
        a, b, c = self.group("A", "B", "C")
        self.room(a, b, c)
        h, call = self.menu(b)
        self.advance(1.0)
        self.assertEqual(self.seen(a, b), (sb.W_IN_ROOM, sb.W_IN_ROOM))
        self.ask(h, call, sb.T_BYE, b"\0", sb.T_OK)                             # Disconnect
        h.call_ended(call)
        b.set_present(False)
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


class OlderMenuBytes(People):
    """WELCOME, STATE, ROOMS and ROOM to a version 5 menu and a version 5 Lite disc through one evening: byte for byte
    what the helper before the status codes sent."""

    def evening(self, caps, game, title):
        out = []
        names = ("V", "A", "B", "C", "D", "E")
        v, a, b, c, d, e = ls = [self.make(n, hid=i + 1) for i, n in enumerate(names)]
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
        h.client_games = dict(GAMES)
        call = h.new_call()
        hello = bytes([5]) + struct.pack(">II", caps, game) + bytes([len(title)]) + title

        def snap(what):
            start = total = 0
            while start <= total:                           # a menu told to LOAD gets no STATE: asked of Links
                body = v.state_body(True, 0, 5, start)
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
        c.set_present(False)
        self.advance(4.0)
        snap("C dropped 4 s")
        self.advance(sb.RECONNECT_SAY_S)
        snap("C reconnecting")
        self.advance(30.0)
        snap("C gone 40 s")
        c.set_present(True)
        e.saturn_bye = True
        e.set_present(False)                                # not in a room, hung up
        self.advance(2.0)
        snap("E off the call")
        self.advance(30.0)
        snap("E off for long")
        a.rooms.start()
        self.advance(1.0)
        snap("the start stands")
        b.loading = True
        b.set_present(False)
        self.advance(1.5)
        snap("B loads")
        b.loading = False
        b.set_present(True)
        for l in (a, b, c):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title=GAMES[BM])
        self.advance(1.5)
        snap("on their disc")
        a.rooms.decide(sb.DEC_GO)                           # V, a watcher, never loads
        self.advance(1.0)
        self.go(a, b, c)
        self.assertEqual(v.rooms.room().phase, sb.PH_PLAYING)
        snap("they play")
        c.set_local(where=sb.W_SWITCHBOARD)                 # C leaves the running game
        c.set_returning(True)
        self.advance(1.5)
        snap("C returns")
        c.set_returning(False)
        c.set_local(game=0, title="SATURN ONLINE")
        self.advance(1.5)
        snap("C is back")
        c.rooms.leave_all("our player hung up")
        c.saturn_bye = True
        c.set_present(False)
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
