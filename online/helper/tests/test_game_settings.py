#!/usr/bin/env python3
"""A room's Delay and Ping limit go with its game: the host's last choice there, else the game's default.
/usr/bin/python3 -m unittest -v test_game_settings"""

import json
import os
import unittest

import test_rooms

sb = test_rooms.sb
RALLY, BOMB, HEAT, RELAY = 0xD00E85D1, 0xA3215DBE, 0x7D2AEB53, test_rooms.DH
GAMES = {RALLY: "SEGA RALLY CHAMP. PLUS", BOMB: "SATURN BOMBERMAN", HEAT: "WINTER HEAT", RELAY: "DIE HARD ARCADE"}
ADAPTIVE, FIXED, BREAKS, EDGE = range(4)


class Settings(test_rooms.Rooms):
    def room(self, *names, game=0):
        self.ls = ls = self.group(*names, games=GAMES)
        for l in ls:
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
            l.known.file = os.path.join(self.dir, l.name + ".json")
        self.a = ls[0]
        self.a.rooms.create()
        if game:
            self.pick(game)
        self.advance(2.5)
        for l in ls[1:]:
            l.rooms.join(self.room_of(l, self.a).rid)
            self.advance(0.5)
        self.until(lambda: len(self.a.rooms.room().members) == len(ls), 5, "joined")
        return ls

    def pick(self, game, l=None):
        self.assertEqual((l or self.a).rooms.set_game(game), (0, 0))
        self.advance(1.0)

    def shown(self):
        """(delay, ping limit) as every member's room has them."""
        got = {(l.rooms.room().dmode, l.rooms.room().ping_max) for l in self.ls if l.rooms.room()}
        self.assertEqual(len(got), 1)
        return got.pop()

    def reads(self, l):
        return l.news.now(short=True)[1]

    def test_each_game_starts_with_its_default_and_everybody_reads_it(self):
        a, b = self.room("A", "B", game=HEAT)
        for game, mode, line in ((RALLY, EDGE, "Delay for this game: Per player"),
                                 (BOMB, ADAPTIVE, "Delay for this game: Adaptive"), (RALLY, EDGE, None)):
            self.pick(game)
            self.assertEqual(self.shown(), (mode, 0))
            for l in (a, b) if line else ():
                self.assertEqual(self.reads(l), line)
        self.assertEqual(a.known.room_settings, {})

    def test_what_the_host_chose_is_there_again_with_that_game_alone(self):
        a, b = self.room("A", "B", game=BOMB)
        a.rooms.set_delay_mode(BREAKS)
        a.rooms.set_ping_limit(20)
        self.pick(HEAT)
        self.assertEqual(self.shown(), (ADAPTIVE, 0))
        self.assertEqual(self.reads(b), "Delay Adaptive, no ping limit")
        self.pick(BOMB)
        self.assertEqual(self.shown(), (BREAKS, 200))
        self.assertEqual(self.reads(b), "Delay At breaks, ping limit 200 ms")
        a.rooms.leave()
        a.rooms.create()
        self.pick(BOMB)                                         # another room, and another disc of the game
        self.assertEqual((a.rooms.room().dmode, a.rooms.room().ping_max), (BREAKS, 200))
        a.rooms.room().game = 0x3BA70E21
        self.assertEqual(a.rooms.game_settings._key(a.rooms.room()), "SATURN BOMBERMAN")

    def test_the_longest_line_fits(self):
        self.assertLessEqual(len("Delay Per player, ping limit 300 ms"), sb.NEWS_MAX)

    def test_a_choice_that_is_the_default_is_not_kept(self):
        a, b = self.room("A", "B", game=RALLY)
        a.rooms.set_delay_mode(FIXED)
        self.assertEqual(a.known.room_settings, {"SEGA RALLY CHAMP. PLUS": {"delay": FIXED}})
        a.rooms.set_delay_mode(EDGE)
        self.assertEqual(a.known.room_settings, {})

    def test_the_host_reads_the_default_while_choosing(self):
        a, b = self.room("A", "B", game=RALLY)
        for mode in (FIXED, BREAKS, EDGE):
            a.rooms.set_delay_mode(mode)
            self.assertEqual(self.reads(a), "Default here: Per player")

    def test_chosen_before_the_game_it_goes_to_the_first_one(self):
        a, b = self.room("A", "B")
        a.rooms.set_delay_mode(FIXED)
        a.rooms.set_ping_limit(15)
        self.pick(HEAT)
        self.assertEqual(self.shown(), (FIXED, 150))
        self.pick(BOMB)
        self.assertEqual(self.shown(), (ADAPTIVE, 0))
        self.pick(HEAT)
        self.assertEqual(self.shown(), (FIXED, 150))

    def test_it_is_in_the_state_file_and_a_damaged_entry_is_left_out(self):
        a, b = self.room("A", "B", game=HEAT)
        a.rooms.set_delay_mode(EDGE)
        a.rooms.set_ping_limit(30)
        with open(a.known.file) as f:
            d = json.load(f)
        self.assertEqual(d["room_settings"], {"WINTER HEAT": {"delay": "edge", "ping": 300}})
        d["room_settings"].update({"X": {"delay": "sideways", "ping": 7}, "Y": 3, "Z": {"delay": "fixed", "ping": []}})
        with open(a.known.file, "w") as f:
            json.dump(d, f)
        k = sb.KnownPeers(a, a.known.file)
        self.assertEqual(k.load(), a.hid)
        self.assertEqual(k.room_settings, {"WINTER HEAT": {"delay": EDGE, "ping": 300}, "Z": {"delay": FIXED}})
        for damaged in (None, [], "x"):
            self.assertEqual(sb.GameSettings.load(damaged), {})

    def test_the_next_host_keeps_the_room_as_it_is_until_another_game(self):
        a, b = self.room("A", "B", game=BOMB)
        b.known.room_settings = {"SATURN BOMBERMAN": {"delay": FIXED}, "WINTER HEAT": {"delay": EDGE}}
        a.rooms.set_delay_mode(BREAKS)
        self.advance(1.0)
        a.rooms.leave()
        self.until(b.rooms.hosting, 5, "B hosts")
        self.assertEqual(b.rooms.room().dmode, BREAKS)
        self.pick(HEAT, b)
        self.assertEqual(b.rooms.room().dmode, EDGE)

    def old(self, l):
        for p in self.a.peers.values():
            if p.hid == l.hid:
                p.ver = sb.PER_PLAYER_VERSION - 1

    def test_a_default_that_cannot_run_gives_way_for_one_game(self):
        a, b = self.room("A", "B", game=RALLY)
        self.old(b)
        self.advance(1.0)
        self.assertEqual(a.rooms.host_start.press(), (0, 2))
        self.advance(1.0)
        self.assertEqual((a.rooms.room().phase, a.rooms.room().start["dmode"], self.shown()[0]), (sb.PH_LOADING, ADAPTIVE, ADAPTIVE))
        self.assertEqual([self.reads(l) for l in (a, b)], ["This game runs in Adaptive"] * 2)
        self.assertIn("B needs an update", a.news.now()[1])
        a.rooms.our_start.end_game()
        self.advance(1.0)
        self.assertEqual((self.shown()[0], a.known.room_settings), (EDGE, {}))

    def test_chosen_by_the_host_it_is_refused_as_before(self):
        a, b = self.room("A", "B", game=BOMB)
        a.rooms.set_delay_mode(EDGE)
        self.old(b)
        self.assertEqual(a.rooms.host_start.press()[0], sb.E_OLD_HELPER)

    def test_the_saturn_gets_the_default_after_the_ping_limit(self):
        a, b = self.room("A", "B", game=RALLY)
        a.pings_client = True
        before = a.rooms.screen._room_tail()
        a.links_client = True
        for game, default in ((RALLY, EDGE), (HEAT, ADAPTIVE), (RELAY, 0xFF)):
            self.pick(game)
            a.rooms.set_ping_limit(15)
            tail = a.rooms.screen._room_tail()
            self.assertEqual(tail[-2:], bytes([15, default]))
        self.assertLess(len(before), len(tail))


if __name__ == "__main__":
    unittest.main()
