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
        real, w.ls.seat_pads.on_bundle = w.ls.seat_pads.on_bundle, lambda p, body: None       # heard all the time, and hears no bundle
        said, w.ls.session_log.on_health = w.ls.session_log.on_health, lambda p, body: None
        self.play(12)
        w.ls.seat_pads.on_bundle, w.ls.session_log.on_health = real, said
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
        real, w.ls.seat_pads.on_bundle = w.ls.seat_pads.on_bundle, lambda p, body: None
        self.play(4)
        w.ls.seat_pads.on_bundle = real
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

    def test_a_console_still_starting_that_was_given_up_on_leaves_once_its_game_runs(self):
        a, b, w = self.start(sb.DM_ADAPTIVE)
        self.play(3, skip=lambda i, c: c.seat == 2)
        a.ls.relay.dead.add(2)                                              # as after LS_NO_SHOW_S with no sign of life
        self.play(3, skip=lambda i, c: c.seat == 2)
        self.assertIsNotNone(w.ls.sid)                                      # nothing on it could take a RESET yet
        self.play(3)
        self.assertIsNone(w.ls.sid)
        self.assertIsNotNone(self.cons[2].reset_at)

    def one_way(self, mode, who, back=False):
        """A game in which nothing of player who's helper gets out any more, while it hears everybody."""
        ls = self.start(mode)
        self.play(6)
        out = ls[who]
        real, out._sendto = out._sendto, lambda data, addr: None
        self.play(sb.LS_LOST_S + (0 if back else 6))
        out._sendto = real
        return ls, out

    def test_a_console_dropped_while_it_still_hears_the_others_goes_back_to_the_room_and_reads_why(self):
        for mode in MODES:
            for who in (1, 2):
                if mode is None and who == 2:
                    continue                                                # Per player: a watcher waits for nobody's word
                ls, out = self.one_way(mode, who)
                self.assertIsNone(out.ls.sid, (mode, who))
                self.assertIsNotNone(self.cons[who].reset_at, (mode, who))
                self.assertEqual(out.rooms.news_now(True)[1], "Your link broke: back in the room", (mode, who))
                self.assertIsNotNone(ls[0].ls.sid)
                self.runs_on_without(who)
                self.tearDown()
                self.setUp()

    def runs_on_without(self, who):
        left = [c for i, c in enumerate(self.cons[:2]) if i != who]
        was = [c.run for c in left]
        self.play(3)
        self.assertGreater(min(c.run - w for c, w in zip(left, was)), 90)

    def test_a_watcher_whose_words_get_lost_watches_on_in_per_player(self):
        ls, out = self.one_way(None, 2)
        self.assertIsNotNone(out.ls.sid)
        self.play(3)
        self.assertLess(ls[0].ls.edge.next_rel - out.ls.edge.next_rel, 30)

    def test_a_step_that_ends_the_session_is_the_last_of_that_session(self):
        for where in ("step", "drain"):
            a, b, w = self.start(None)
            self.play(6)
            end = lambda *x: b.ls.end("our Saturn's line is dead")          # noqa: E731
            if where == "step":
                b.ls.deliver = end                                          # its next bundle finds the call gone
            else:
                b.line.drain, b.ls.feed.keepalive = end, True             # as what it reads of a silent Saturn may
                b.ls.feed.last_rx = self.clock.t - sb.LS_QUIET_WAIT_S - 1
                b.ls.per_player.tick = lambda now: None
            for _ in range(40):
                self.cons[0].tick()
                self.advance(0.05, dt=0.05, skip=(b,))
                b.ls.tick()                                                 # raises nothing
                if b.ls.sid is None:
                    break
            self.assertIsNone(b.ls.sid, where)
            self.tearDown()
            self.setUp()

    def test_a_short_break_of_the_way_in_sends_nobody_home(self):
        a, b, w = self.start(sb.DM_ADAPTIVE)
        self.play(6)
        real, b.ls.seat_pads.on_bundle = b.ls.seat_pads.on_bundle, lambda p, body: None       # reports come, bundles do not
        self.play(sb.LS_LOST_S - 0.5)
        b.ls.seat_pads.on_bundle = real
        self.play(5)
        self.assertIsNotNone(b.ls.sid)
        self.runs_on()

    def test_a_room_host_outside_the_game_gets_its_ports_once_the_console_is_ready(self):
        a, b, w = self.start(sb.DM_ADAPTIVE)
        self.play(1, skip=lambda i, c: c.seat == 2)
        a.ls.live_seats.asked([a.hid, w.hid])
        self.play(0.5, skip=lambda i, c: c.seat == 2)
        self.assertEqual(a.ls.relay.ports, [0, 1])
        self.play(1)                                                        # it starts, a second and a half behind
        self.assertEqual((a.ls.relay.ports, a.ls.live_seats.due), ([0, 2], None))
        self.runs_on()


if __name__ == "__main__":
    unittest.main()
