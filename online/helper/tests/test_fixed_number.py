#!/usr/bin/env python3
"""Fixed as a number the host chooses: the game plays at it, the room shows it, and it is there again with the game.
/usr/bin/python3 -m unittest -v test_fixed_number"""

import json
import struct
import unittest

import menu_consoles
import test_delay_live
import test_game_settings

sb, BOMB, HEAT = test_game_settings.sb, test_game_settings.BOMB, test_game_settings.HEAT
ADAPTIVE, FIXED = sb.DM_ADAPTIVE, sb.DM_FIXED


class Number(test_game_settings.SettingsRoom):
    def test_every_member_has_it_and_it_is_kept_with_the_game(self):
        a, b = self.room("A", "B", game=BOMB)
        self.assertEqual(a.rooms.set_delay_mode(FIXED, 8), (0, FIXED))
        self.advance(1.0)
        self.assertEqual([(l.rooms.room().dmode, l.rooms.room().fix) for l in (a, b)], [(FIXED, 8)] * 2)
        self.pick(HEAT)
        self.assertEqual((a.rooms.room().dmode, a.rooms.room().fix, b.rooms.room().fix), (ADAPTIVE, 0, 0))
        self.pick(BOMB)
        self.assertEqual((a.rooms.room().dmode, a.rooms.room().fix), (FIXED, 8))
        self.assertEqual(self.reads(b), "Delay for this game: Fixed 8")
        with open(a.known.file) as f:
            self.assertEqual(json.load(f)["room_settings"], {"SATURN BOMBERMAN": {"delay": "fixed", "fix": 8}})
        self.assertEqual(sb.GameSettings.load({"X": {"delay": "fixed", "fix": 8}, "Y": {"delay": "fixed", "fix": 99},
                                               "Z": {"delay": "breaks", "fix": 8}}),
                         {"X": {"delay": FIXED, "fix": 8}, "Y": {"delay": FIXED}, "Z": {"delay": sb.DM_BREAKS}})

    def test_measured_again_and_another_choice_take_it_away(self):
        a, b = self.room("A", "B", game=BOMB)
        for mode in (FIXED, sb.DM_BREAKS):
            a.rooms.set_delay_mode(FIXED, 12)
            a.rooms.set_delay_mode(mode)
            self.assertEqual((a.rooms.room().dmode, a.rooms.room().fix), (mode, 0))
            self.assertNotIn("fix", a.known.room_settings["SATURN BOMBERMAN"])

    def test_only_6_to_20_and_only_with_fixed(self):
        a, b = self.room("A", "B", game=BOMB)
        for mode, n in ((FIXED, 5), (FIXED, 21), (FIXED, 0x01000008), (ADAPTIVE, 8)):
            self.assertEqual(a.rooms.set_delay_mode(mode, n), (sb.E_BAD_BODY, 0))
        self.assertEqual((a.rooms.room().dmode, a.rooms.room().fix), (ADAPTIVE, 0))

    def test_the_next_host_has_it_too(self):
        a, b = self.room("A", "B", game=BOMB)
        a.rooms.set_delay_mode(FIXED, 15)
        self.advance(1.0)
        a.rooms.leave()
        self.until(b.rooms.hosting, 5, "B hosts")
        self.assertEqual(b.rooms.room().fix, 15)

    def test_an_older_helper_reads_the_room_without_it(self):
        a, b = self.room("A", "B", game=BOMB)
        a.rooms.set_delay_mode(FIXED, 9)
        body = sb.room_pack(a.rooms.room(), self.clock())
        self.assertEqual(body[-1], 9)
        r = sb.room_unpack(body[:-1], self.clock())
        self.assertEqual((r.dmode, r.ping_max, r.fix), (FIXED, 0, 0))

    def test_chosen_before_the_game_it_goes_to_the_first_one(self):
        a, b = self.room("A", "B")
        a.rooms.set_delay_mode(FIXED, 8)
        self.pick(HEAT)
        self.assertEqual((a.rooms.room().dmode, a.rooms.room().fix), (FIXED, 8))


class OnTheSaturn(menu_consoles.MenuConsoles):
    def test_room_do_16_takes_it_and_room_gives_it_back(self):
        a, b = self.room("A", "B")
        a.l.links_client = a.l.pings_client = True
        for n, mode in ((8, FIXED), (0, FIXED), (0, ADAPTIVE)):
            self.assertEqual(self.do(a, sb.RO_DELAY, mode, n)[0], sb.T_OK)
            self.assertEqual(a.l.rooms.screen._room_tail()[-2:], bytes([ADAPTIVE, n]))
        self.assertEqual(self.do(a, sb.RO_DELAY, FIXED, 30), (sb.T_ERROR, bytes([sb.E_BAD_BODY, 0])))


class InTheGame(test_delay_live.Live):
    def host(self, n):
        ls, ws = self.room(("A", "B"))
        ls[0].rooms.set_delay_mode(FIXED, n)
        self.start(ls, ws)
        return ls, ws, ls[0].ls.host_delay

    def test_it_plays_at_the_number_from_the_start_and_never_measures(self):
        ls, ws, d = self.host(14)
        self.runs(2)
        self.assertEqual(ls[0].ls.relay.delay_now(), 14)
        ls[0].ls.t_first = self.clock() - 100
        self.runs(60)
        self.assertEqual((ls[0].ls.relay.delay_now(), d.fixed, d.method_view()["n"]), (14, None, 14))
        self.assertEqual(ls[1].ls.rcfg["fix"], 14)
        self.same(ls, 2)

    def test_a_change_while_it_plays_counts_at_once(self):
        ls, ws, d = self.host(14)
        self.runs(60)
        ls[0].rooms.set_delay_mode(FIXED, 9)
        self.runs(20)
        self.assertEqual(ls[0].ls.relay.delay_now(), 9)
        ls[0].rooms.set_delay_mode(sb.DM_EDGE)              # for the next game: this one keeps its number
        self.runs(20)
        self.assertEqual((d.chosen(), ls[0].ls.relay.delay_now()), ((FIXED, 9), 9))
        self.same(ls, 2)

    def test_no_more_than_every_disc_can_hold(self):
        ls, ws, d = self.host(14)
        d.console_links = lambda: ([0, 1], {s: dict(queue=12) for s in (0, 1)})
        d.adapt()
        self.assertEqual(ls[0].ls.relay.delay_now(), 10)

    def test_a_number_typed_on_the_page_is_the_rooms_if_the_saturn_offers_it(self):
        ls, ws, d = self.host(0)
        self.runs(60)
        for typed, kept in ((12, 12), (25, 0)):
            self.assertEqual(self.do(ws[0], op="method", mode="fixed", n=typed)[0], 200)
            self.runs(20)
            self.assertEqual((ls[0].rooms.room().fix, ls[0].ls.relay.delay_now()), (kept, typed))
            self.assertEqual(self.get(ws[0])["room"]["delay_fix"], kept)


if __name__ == "__main__":
    unittest.main()
