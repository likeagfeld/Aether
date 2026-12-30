#!/usr/bin/env python3
"""Aether Online Lite (#20): a game disc booted from anything but Aether (a CD-R, an ODE, a Satiator on another menu)
is its own online client. It shows its game's rooms; leaving the game reboots the same disc, whose switchboard calls
back into the same room. Its HELLO has no menu to go back to (no CAP_MENU_RETURN, no CAP_LOADS_DISCS).
Simulated internet (test_rooms).  /usr/bin/python3 -m unittest -v test_lite"""

import struct
import unittest

import test_leave
import test_rooms
import test_switch

sb = test_rooms.sb
BM, GH, GAMES = test_switch.BM, test_switch.GH, test_switch.GAMES
SB_CAPS = 0x03 | sb.CAP_PEERS | sb.CAP_PLAY | sb.CAP_GAMES | sb.CAP_LOBBY | sb.CAP_ROSTER | sb.CAP_DEBUG
LITE = SB_CAPS | sb.CAP_ROOMS | sb.CAP_SAVE | sb.CAP_PINGS
REBOOT_S = 30.0                     # SYSRES, the BIOS's disc boot, the switchboard's dial: generous


def plain(l):
    """l's helper sees no discs (a DreamPi): every game counts as its player's."""
    l.games_source = lambda: (1, [], True)


class Lite(test_rooms.Rooms):
    def refetch(self, *ls):
        for l in ls:
            for p in l.peers.values():
                p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)

    room3, bundles, play, press = test_leave.Leave.room3, test_leave.Leave.bundles, test_leave.Leave.play, \
        test_leave.Leave.press
    send = test_leave.Leave.send
    helper, poll, hello_game = test_switch.Loads.helper, test_leave.Method.poll, test_leave.Method.hello_game

    def lite(self, l):
        """l's helper, with l's switchboard on the call and in its game (it said GO)."""
        h = self.helper(l)
        call = h.new_call()
        call["hello"], h.game, h.saturn_caps = True, BM, LITE
        h.our_games.from_saturn = {BM: GAMES[BM]}                                # its switchboard's MY_GAMES: its one game
        return h, call

    def gone(self, h, call):
        """Its line drops: the call ends and its Saturn is away (as Server.step finds it)."""
        h.call_ended(call)
        h.links.presence.set_here(False)

    def reboot(self, h, call):
        """The hook's one SYSRES: the line drops, the disc boots, its switchboard dials and says HELLO."""
        self.gone(h, call)
        self.advance(REBOOT_S)
        call = h.new_call()
        self.assertEqual(self.hello_game(h, call, BM, LITE), sb.T_WELCOME)
        return call

    def test_two_lite_consoles_create_seat_and_start(self):
        a, b = self.group("A", "B", games=GAMES)
        for l in (a, b):
            test_rooms.lists(l, {BM: GAMES[BM]})                        # each switchboard's MY_GAMES: its one game
            l._info_all()
        self.refetch(a, b)
        self.assertEqual(a.rooms.create()[0], 0)
        self.assertEqual(a.rooms.set_game(BM), (0, 0))                 # nobody lacks it
        self.advance(2.5)
        self.assertEqual(b.rooms.join(self.room_of(b, a).rid), (0, 0))
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "B joined")
        self.assertEqual(a.rooms.host_start.press(), (0, 2))
        self.advance(1.0)
        self.assertEqual((a.partner.want, b.partner.want), (BM, BM))

    def test_a_lite_console_reset_mid_game_is_back_in_its_room_and_never_restarted(self):
        a, b, c = ls = self.room3()
        h, call = self.lite(b)
        self.play(ls, 40)
        sid = a.ls.sid
        call = self.reboot(h, call)                                     # its player's A+B+C+Start: no leave bit
        self.play([a, c], 40)
        for _ in range(5):
            self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
            self.advance(1.0)
        self.assertEqual(a.ls.sid, sid)                                 # the others play on
        self.assertIn(b.hid, a.rooms.room().members)
        self.assertIsNotNone(b.rooms.room())
        self.assertEqual(h.loads.next_load, None)

    def test_after_the_hosts_end_a_lite_console_returns_to_the_room_and_plays_again(self):
        a, b, c = ls = self.room3()
        h, call = self.lite(b)
        self.play(ls, 40)
        self.advance(0.5)
        self.press(a)                                                   # the host ends it for everyone
        stop = a.ls.leaving.stop["frame"]
        self.until(lambda: b.ls.leaving.stop is not None and c.ls.leaving.stop is not None, 3, "every console hears the stop")
        self.play(ls, 80, upto=stop)
        self.until(lambda: a.ls.sid is None, 3, "the session ends")
        self.assertTrue(self.out["B"].endswith(sb.ls_reset()))         # B's hook reboots its disc
        call = self.reboot(h, call)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertFalse(b.presence.returning)
        self.assertEqual(a.rooms.room().phase, sb.PH_IDLE)
        self.assertIn(b.hid, a.rooms.room().members)
        self.assertEqual(b.rooms.room().seat_of(b.hid), 1)              # its seat kept
        self.assertEqual(a.rooms.host_start.press()[0], 0)                         # play again
        self.advance(1.0)
        for l in (a, c):                                                # their consoles are back in the game too
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title=GAMES[BM])
        self.advance(2.0)
        got = None
        for _ in range(8):
            got = self.poll(h, call)
            if got[0] == sb.T_START:
                break
            self.advance(0.5)
        self.assertEqual(got[0], sb.T_START)

    def test_a_lite_reboot_slower_than_gone_leave_s_keeps_its_seat(self):
        a, b, c = ls = self.room3()
        h, call = self.lite(b)
        self.play(ls, 40)
        self.press(b)                                                   # its player's leave: B's hook reboots its disc
        self.assertTrue(self.out["B"].endswith(sb.ls_reset()))
        self.gone(h, call)
        self.play([a, c], 40)
        self.advance(sb.GONE_LEAVE_S + 30)                              # a slow drive, or a disc swap and back
        self.assertIn(b.hid, a.rooms.room().members)
        call = h.new_call()
        self.assertEqual(self.hello_game(h, call, BM, LITE), sb.T_WELCOME)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertFalse(b.presence.returning)
        self.assertEqual(b.rooms.room().seat_of(b.hid), 1)

    def test_a_lite_console_that_swaps_discs_keeps_its_seat_and_is_asked_for_the_rooms_disc(self):
        a, b, c = ls = self.room3()
        h, call = self.lite(b)
        self.play(ls, 40)
        self.advance(0.5)
        self.press(a)                                                   # the host ends it for everyone
        stop = a.ls.leaving.stop["frame"]
        self.play(ls, 80, upto=stop)
        self.until(lambda: a.ls.sid is None, 3, "the session ends")
        self.gone(h, call)
        self.advance(60.0)
        call = h.new_call()                                             # its player put in another game's disc
        self.assertEqual(self.hello_game(h, call, GH, LITE), sb.T_WELCOME)
        h.our_games.from_saturn = {GH: GAMES[GH]}
        b._info_all()
        self.refetch(a)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertEqual(b.rooms.room().seat_of(b.hid), 1)
        self.assertEqual(a.rooms.host_start.press()[0], sb.E_NOT_IN_GAME)          # its library is the disc in now
        self.gone(h, call)
        self.advance(20.0)
        call = h.new_call()                                             # Bomberman back in: the start reaches it
        self.assertEqual(self.hello_game(h, call, BM, LITE), sb.T_WELCOME)
        h.our_games.from_saturn = {BM: GAMES[BM]}
        b._info_all()
        self.refetch(a)
        self.assertEqual(a.rooms.host_start.press()[0], 0)
        self.advance(1.0)
        for l in (a, c):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title=GAMES[BM])
        got = None
        for _ in range(8):
            got = self.poll(h, call)
            if got[0] == sb.T_START:
                break
            self.advance(0.5)
        self.assertEqual(got[0], sb.T_START)

    def test_a_lite_switchboard_is_never_sent_to_a_menu(self):
        (a,) = self.group("A", games=GAMES)
        h = self.helper(a)
        h.game, a.local["game"] = BM, BM
        a.presence.set_returning(True)
        self.assertFalse(h.launch.leave_to_room())
        call = h.new_call()
        self.hello_game(h, call, BM, LITE)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertFalse(a.presence.returning)


class Libraries(test_rooms.Rooms):
    """A start needs everyone to have the game: a Lite disc's library is its one game, an unknown one has none."""
    helper, hello_game, lite, refetch = Lite.helper, Lite.hello_game, Lite.lite, Lite.refetch

    def my_games(self, h, call, games):
        body = bytes([1, 0, len(games), 0, len(games)])
        for g, t in games.items():
            body += struct.pack(">I", g) + bytes([len(t)]) + t.encode()
        return sb.Decoder().feed(h.handle(call, sb.T_MY_GAMES, 3, body))[0][0]

    def test_a_lite_switchboards_one_game_is_its_library(self):
        a, b = self.group("A", "B", games=GAMES)
        h, call = self.lite(b)
        self.assertEqual(self.hello_game(h, call, BM, LITE), sb.T_WELCOME)
        self.assertEqual(self.my_games(h, call, {BM: GAMES[BM]}), sb.T_OK)
        b._info_all()
        self.refetch(a)
        self.assertTrue(a.rooms.who_plays.has_game(b.hid, BM))
        self.assertFalse(a.rooms.who_plays.has_game(b.hid, GH))

    def test_an_unknown_library_has_no_game(self):
        a, b = self.group("A", "B", games=GAMES)
        plain(b)                                                        # a DreamPi whose Saturn sent no list
        b._info_all()
        self.refetch(a)
        self.assertFalse(a.rooms.who_plays.has_game(b.hid, BM))
        self.assertFalse(b.rooms.who_plays.has_game(b.hid, BM))
        self.assertTrue(a.rooms.who_plays.has_game(a.hid, BM))

    def test_a_disc_that_sends_no_list_owns_the_game_it_announced(self):
        """Beta 6's Lite discs send no MY_GAMES: on a helper with no online folder the disc the Saturn announced at
        HELLO is its one game, so a room can pick and start it."""
        a, b = self.group("A", "B", games=GAMES)
        plain(b)
        h = self.helper(b)
        self.assertEqual(self.hello_game(h, h.new_call(), BM, LITE), sb.T_WELCOME)
        self.assertIsNone(h.our_games.from_saturn)
        b._info_all()
        self.refetch(a)
        for l in (a, b):
            self.assertTrue(l.rooms.who_plays.has_game(b.hid, BM), l.name)
            self.assertFalse(l.rooms.who_plays.has_game(b.hid, GH), l.name)
            self.assertFalse(l.rooms.who_plays.has_game(b.hid, 0), l.name)
        self.assertEqual(a.rooms.create()[0], 0)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "B joined")
        self.assertEqual(a.rooms.set_game(GH), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.assertEqual(a.rooms.host_start.press(), (0, 2))

    def room_of_three(self, c_games):
        a, b, c = self.group("A", "B", "C", games=GAMES)
        self.assertEqual(a.rooms.create()[0], 0)
        self.advance(2.5)
        for l in (b, c):
            l.rooms.join(self.room_of(l, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "both joined")
        if c_games is not None:
            test_rooms.lists(c, c_games)
            c._info_all()
            self.refetch(a, b)
        return a, b, c

    def test_the_room_list_offers_only_games_every_member_has(self):
        a, b, c = self.room_of_three({BM: GAMES[BM]})
        h = self.helper(a)
        h.our_games.from_saturn = dict(GAMES)
        rows = {g: fl for g, fl, _ in h.our_games.room_rows()}
        self.assertTrue(rows[BM] & sb.GAME_PLAYABLE)
        self.assertFalse(rows[GH] & sb.GAME_PLAYABLE)
        self.assertEqual(a.rooms.set_game(GH), (sb.E_NOT_IN_GAME, 1))  # C lacks it: refused, named
        self.assertIn("C doesn't have", a.news.now()[1])
        self.assertEqual(a.rooms.room().game, 0)
        self.assertEqual(a.rooms.set_game(BM), (0, 0))

    def test_a_watcher_without_the_game_blocks_it_too(self):
        a, b, c = self.room_of_three(None)
        c.rooms.leave()
        self.advance(1.0)
        c.rooms.join(self.room_of(c, a).rid, watch=True)
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "C watches")
        plain(c)
        c._info_all()
        self.refetch(a)
        self.assertEqual(a.rooms.set_game(BM), (sb.E_NOT_IN_GAME, 1))

    def test_a_start_with_a_seat_that_lacks_the_game_is_refused_and_names_them(self):
        a, b, c = self.room_of_three(None)
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])
        plain(c)                                                        # C's Saturn: a Lite disc of another game
        c.set_local(game=GH, title=GAMES[GH])
        c._info_all()
        self.refetch(a)
        self.assertEqual(a.rooms.host_start.press(), (sb.E_NOT_IN_GAME, 1))
        r = a.rooms.room()
        self.assertEqual((r.phase, r.count_end, r.start), (sb.PH_IDLE, None, None))
        self.assertEqual(r.news[1], "C doesn't have SATURN BOMBERMAN")
        self.advance(1.0)
        self.assertEqual((b.partner.want, c.partner.want), (0, 0))
        self.until(lambda: b.news.now()[1] == "C doesn't have SATURN BOMBERMAN", 5, "B reads why")

    def test_a_switch_to_a_game_someone_lacks_is_refused(self):
        a, b, c = self.room_of_three({BM: GAMES[BM]})
        self.assertEqual(a.rooms.set_game(BM), (0, 0))
        self.assertEqual(a.rooms.our_start.switch(GH), (sb.E_NOT_IN_GAME, 1))
        self.assertEqual(a.rooms.room().game, BM)


if __name__ == "__main__":
    unittest.main()
