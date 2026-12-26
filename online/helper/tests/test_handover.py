#!/usr/bin/env python3
"""A port goes only to a console that is in the game and up to date, and one that can never catch up goes back to the
room: the others' game never stands still for either.  /usr/bin/python3 -m unittest -v test_handover"""

import unittest

import test_edge_checks

sb = test_edge_checks.sb
MODES = (None, sb.DM_ADAPTIVE)          # Per player; the host bundles


class Handover(test_edge_checks.Game):
    def start(self, mode):
        return self.game(("A", "B", "W"), watch=("W",), mode=mode)

    def loads(self, i, c):
        """Its disc loads: its hook only says that it is alive (an old run)."""
        if i % 10 == 0:
            c.l.ls.from_saturn(sb.ls_up(c.run - 2, 0, lead=test_edge_checks.LEAD))
        return True

    def runs_on(self, secs=5):
        """A and B play on for secs, at the 40 runs a second of these consoles."""
        was = [c.run for c in self.cons[:2]]
        self.play(secs)
        self.assertGreater(min(c.run - w for c, w in zip(self.cons, was)), 0.8 * 40 * secs)

    def test_a_watcher_that_lost_a_bundle_for_good_goes_back_to_the_room(self):
        a, b, w = self.start(sb.DM_ADAPTIVE)
        self.play(6)
        real, w.ls._on_bundle = w.ls._on_bundle, lambda p, body: None       # heard all the time, and hears no bundle
        self.play(12)
        w.ls._on_bundle = real
        self.play(3)
        self.assertIsNone(w.ls.sid)
        self.assertIsNotNone(self.cons[2].reset_at)                         # its console left the game
        self.assertIn("W stopped watching: bad link", str(a.rooms.room().news))
        self.assertIn("W stopped watching: bad link", str(w.rooms.room().news))
        self.assertEqual(a.rooms.seat(w.hid, 1), (sb.E_NOT_IN_GAME, 0))
        self.runs_on()

    def test_a_shorter_gap_is_filled(self):
        a, b, w = self.start(sb.DM_ADAPTIVE)
        self.play(6)
        real, w.ls._on_bundle = w.ls._on_bundle, lambda p, body: None
        self.play(4)
        w.ls._on_bundle = real
        self.play(3)
        self.assertLess(a.ls.relay.next - w.ls.feed.have, 20)
        self.assertEqual(a.ls.relay.dead, set())

    def test_a_console_given_up_on_goes_back_to_the_room_once_it_is_heard_again(self):
        for who in (1, 2):
            ls = self.start(sb.DM_ADAPTIVE)
            self.play(6)
            out = ls[who]
            real, out._sendto = out._sendto, lambda data, addr: None
            self.play(sb.LS_LOST_S + 1)
            self.assertIn(who, ls[0].ls.relay.dead)
            out._sendto = real
            self.play(3)
            self.assertIsNone(out.ls.sid, out.name)
            self.assertIsNotNone(self.cons[who].reset_at)
            self.assertIsNotNone(ls[0].ls.sid)
            self.tearDown()
            self.setUp()

    def test_a_console_still_starting_is_given_no_port(self):
        for mode in MODES:
            a, b, w = self.start(mode)
            self.play(6, skip=lambda i, c: c.seat == 2)
            self.assertEqual(a.rooms.seat(w.hid, 1), (sb.E_NOT_READY, 0), mode)
            self.assertEqual(a.rooms.room().seats[1][0], b.hid)
            self.assertEqual(a.rooms.refusal, "W's game is still starting: no port for it now.")
            was = [c.run for c in self.cons[:2]]
            self.play(5, skip=lambda i, c: c.seat == 2)
            self.assertGreater(min(c.run - x for c, x in zip(self.cons, was)), 160, mode)
            self.assertIn("W's game is still starting", str(w.rooms.room().news))
            self.tearDown()
            self.setUp()

    def test_a_console_far_behind_is_given_no_port(self):
        for mode in MODES:
            a, b, w = self.start(mode)
            self.play(3)
            self.play(6, skip=lambda i, c: c.seat == 2 and self.loads(i, c))
            self.play(1)
            self.assertEqual(a.rooms.seat(w.hid, 1), (sb.E_NOT_READY, 0), mode)
            self.assertIn("W's game is too far behind", str(a.rooms.room().news))
            self.runs_on()
            self.tearDown()
            self.setUp()

    def test_a_console_up_to_date_takes_the_port_and_gives_it_back(self):
        for mode in MODES:
            a, b, w = self.start(mode)
            self.play(6)
            self.assertEqual(a.rooms.seat(w.hid, 1), (0, 0), mode)
            self.runs_on()
            self.assertEqual((a.ls.port_of(w.hid), a.ls.port_of(b.hid)), (1, None), mode)
            self.assertEqual(a.rooms.seat(b.hid, 1), (0, 0), mode)
            self.runs_on()
            self.assertEqual((a.ls.port_of(b.hid), a.ls.relay.desync), (1, 0), mode)
            self.tearDown()
            self.setUp()

    def test_a_room_host_outside_the_game_gets_its_ports_once_the_console_is_ready(self):
        a, b, w = self.start(sb.DM_ADAPTIVE)
        self.play(1, skip=lambda i, c: c.seat == 2)
        a.ls._seat_asked([a.hid, w.hid])
        self.play(0.5, skip=lambda i, c: c.seat == 2)
        self.assertEqual(a.ls.relay.ports, [0, 1])
        self.play(1)                                                        # it starts, a second and a half behind
        self.assertEqual((a.ls.relay.ports, a.ls.seat_due), ([0, 2], None))
        self.runs_on()


if __name__ == "__main__":
    unittest.main()
