#!/usr/bin/env python3
"""A player's own A+B+C+Start in a lockstep game (the hook's LEAD bit 80): the room's host ends the game for everyone
at one frame and every console goes back to the room; anyone else leaves alone and its port plays on as an idle pad.
Each leaving console is held as returning for LOAD_HOLD_S, and its last step depends on what its helper knows: a
MiSTer loads the lobby disc (or its game's own), a Satiator's switchboard is sent back to the menu, any other console is reset.
Simulated internet (test_rooms).  /usr/bin/python3 -m unittest -v test_leave"""

import errno
import os
import struct
import unittest

import test_rooms
import test_switch
from test_lockstep import pad_of

sb = test_switch.sb
BM, GH, GAMES, LEAD = test_switch.BM, test_switch.GH, test_switch.GAMES, test_switch.LEAD
LEAVE = LEAD | sb.LS_LEAD_LEAVE
SLOW_LOAD_S = 75.0                                          # a slow but healthy boot to the game's first run
MENU = 0x5F | sb.CAP_ROOMS | sb.CAP_LOADS_DISCS            # Aether and the Satiator menu: HELLO game 0
DISC = 0x5F | sb.CAP_ROOMS | sb.CAP_MENU_RETURN             # a game disc's switchboard from this branch on


class Leave(test_rooms.Rooms):
    play, bundles = test_switch.Switch.play, test_switch.Switch.bundles

    def room3(self, names=("A", "B", "C"), game=BM, launcher=(), count=0.0):
        ls = test_switch.Switch.room3(self, names, game, launcher, count)
        self.lobby_loads = []
        for l in ls:
            l.leave_to_room = (lambda l: lambda: l.name in launcher and not self.lobby_loads.append(l.name))(l)
        return ls

    def send(self, l, pad, lead, stall=0):
        """l's hook's packet for its next run."""
        r = self.runs[l.name]
        l.ls.from_saturn(sb.ls_up(r, pad, stall, v2=True, lead=lead))
        self.runs[l.name] = r + 1

    def press(self, l, lead=LEAVE):
        """l's player presses A+B+C+Start and lets go: its next two runs (Bomberman's pad: St A C B low)."""
        self.send(l, 0x0F, lead)
        self.send(l, 0, LEAD)

    def hold(self, ls, held, secs, upto=None):
        """secs of play, each field one run on every console, held's pad A+B+C+Start (upto: as Switch.play)."""
        for _ in range(int(secs * 20)):
            for i, l in enumerate(ls):
                r = self.runs[l.name]
                if upto is not None and r > upto:
                    continue
                stall = sb.LS_STALL if upto is not None and r == upto else 0
                self.send(l, *((0x0F, LEAVE) if l is held else (pad_of(i)(r), LEAD)), stall=stall)
            self.advance(0.05, dt=0.05)

    def until_waiting(self, l, cond, secs, what):
        """until() with l in a wait, its combo held: its hook repeats that run's STALL every 0.5 s (lsnet.h, ls_wait)."""
        r, end = self.runs[l.name] - 1, self.clock() + secs
        while not cond():
            self.assertLess(self.clock(), end, what)
            l.ls.from_saturn(sb.ls_up(r, 0x0F, sb.LS_STALL, v2=True, lead=LEAVE))
            for _ in range(2):
                if not cond():
                    self.advance(0.25)

    def test_the_hosts_leave_stops_every_console_at_one_frame_and_all_go_back_to_the_room(self):
        a, b, c = ls = self.room3(launcher=("A",))
        self.play(ls, 40)
        self.advance(0.5)
        sid, start = a.ls.sid, a.rooms.room().start["stamp"]
        t0 = self.clock()
        self.press(a)
        stop = a.ls.leaving.stop["frame"]
        self.assertEqual(a.ls.leaving.stop["game"], sb.LOBBY_PICK)
        self.until(lambda: b.ls.leaving.stop is not None and c.ls.leaving.stop is not None, 3, "every console hears the stop")
        self.assertEqual((b.ls.leaving.stop["frame"], c.ls.leaving.stop["frame"]), (stop, stop))
        self.play(ls, 80, upto=stop)
        self.until(lambda: a.ls.sid is None, 3, "the host ends the session once every console is at the frame")
        self.assertLess(self.clock() - t0, sb.LS_STOP_S)
        self.advance(1.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, r.start["stamp"]), (sb.PH_IDLE, start))      # back in the room: no next start
        for l in ls:
            self.assertNotEqual(l.ls.sid, sid, l.name)
            self.assertEqual(l.partner.want, 0, l.name)
            self.assertTrue(l.presence.returning, l.name)
        rows = {l.name: self.bundles(l.name) for l in ls}
        self.assertEqual({n: len(v) for n, v in rows.items()}, {"A": stop, "B": stop, "C": stop})
        reset = sb.ls_reset()
        self.assertTrue(self.out["B"].endswith(reset) and self.out["C"].endswith(reset))
        self.assertNotIn(reset, bytes(self.out["A"]))                   # a MiSTer: its helper loads the lobby disc
        self.assertEqual(self.lobby_loads, ["A"])
        self.assertIn("A ended the game - back to the room", b.news.now()[1])

    def test_anyone_elses_leave_takes_only_that_console_out(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.advance(0.5)
        sid = a.ls.sid
        self.press(b)
        self.assertIsNone(b.ls.sid)
        self.assertTrue(self.out["B"].endswith(sb.ls_reset()))
        self.assertEqual((a.presence.returning, b.presence.returning, c.presence.returning), (False, True, False))
        self.advance(1.0)
        before = len(self.bundles("A"))
        self.play([a, c], 40)
        self.advance(1.0)
        rows = self.bundles("A")
        self.assertGreater(len(rows), before + 30)                      # the others play on
        self.assertEqual(a.ls.sid, sid)
        self.assertEqual({row[1] for row in rows[before:]}, {0})        # B's port: an idle pad
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertIn("B left", c.news.now()[1])
        self.assertNotIn(sb.ls_reset(), bytes(self.out["A"]) + bytes(self.out["C"]))

    def test_a_held_leave_resets_the_console_only_once_released(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.hold(ls, b, 2.0)                                           # a reset now: the BIOS CD player
        self.assertIsNotNone(b.ls.sid)
        self.assertNotIn(sb.ls_reset(), bytes(self.out["B"]))
        self.assertEqual({row[1] for row in self.bundles("A")[-20:]}, {0})     # its pad idle meanwhile
        self.send(b, 0, LEAD)
        self.assertIsNone(b.ls.sid)
        self.assertTrue(self.out["B"].endswith(sb.ls_reset()))

    def test_the_hosts_held_leave_stops_the_game_once_released(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.hold(ls, a, 2.0)
        self.assertEqual((a.ls.sid is not None, a.ls.leaving.stop), (True, None))
        self.assertFalse(any(sb.ls_reset() in bytes(v) for v in self.out.values()))
        self.send(a, 0, LEAD)
        stop = a.ls.leaving.stop["frame"]
        self.play(ls, 80, upto=stop)
        self.until(lambda: a.ls.sid is None, 3, "the host ends the session once every console is at the frame")
        self.assertTrue(all(self.out[n].endswith(sb.ls_reset()) for n in "ABC"))

    def test_a_leave_never_released_acts_after_ls_leave_hold_s(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        t0 = self.clock()
        self.hold(ls, b, sb.LS_LEAVE_HOLD_S - 0.5)                      # a console in a wait resends one run's pad
        self.assertIsNotNone(b.ls.sid)
        self.until(lambda: b.ls.sid is None, 1.0, "the leave acts at the cap")
        self.assertGreaterEqual(self.clock() - t0, sb.LS_LEAVE_HOLD_S)
        self.assertTrue(self.out["B"].endswith(sb.ls_reset()))

    def test_the_hosts_end_waits_for_a_seat_still_holding_its_leave(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        t0 = self.clock()
        self.send(b, 0x0F, LEAVE)
        self.press(a)                                                   # the host ends the game while B holds
        stop = a.ls.leaving.stop["frame"]
        self.until(lambda: b.ls.leaving.stop is not None and c.ls.leaving.stop is not None, 3, "every console hears the stop")
        self.hold(ls, b, 1.5, upto=stop)
        self.until(lambda: c.ls.sid is None, 3, "the host's end reaches C")
        self.assertIsNotNone(b.ls.sid)
        self.assertNotIn(sb.ls_reset(), bytes(self.out["B"]))
        self.until_waiting(b, lambda: b.ls.sid is None, sb.LS_LEAVE_HOLD_S, "B ends at the cap")
        self.assertGreaterEqual(self.clock() - t0, sb.LS_LEAVE_HOLD_S)
        self.assertTrue(self.out["B"].endswith(sb.ls_reset()))

    def test_a_switch_waits_for_the_hosts_own_held_leave(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        t0 = self.clock()
        self.send(a, 0x0F, LEAVE)
        self.assertEqual(a.rooms.our_start.switch(GH), (0, 0))                    # the panel switches while A's player holds
        stop = a.ls.leaving.stop["frame"]
        self.until(lambda: b.ls.leaving.stop is not None and c.ls.leaving.stop is not None, 3, "every console hears the stop")
        self.hold(ls, a, 2.0, upto=stop)
        self.assertIsNotNone(a.ls.sid)
        self.assertFalse(any(sb.ls_reset() in bytes(v) for v in self.out.values()))
        self.until_waiting(a, lambda: a.ls.sid is None, sb.LS_LEAVE_HOLD_S, "the switch goes on at the cap")
        self.assertGreaterEqual(self.clock() - t0, sb.LS_LEAVE_HOLD_S)
        self.assertTrue(self.out["A"].endswith(sb.ls_reset()))

    def test_the_hosts_end_of_the_game_waits_for_a_held_leave(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.send(b, 0x0F, LEAVE)
        self.assertEqual(a.rooms.our_start.end_game(), (0, 0))
        self.hold(ls, b, 1.0)
        self.assertEqual((a.ls.sid, c.ls.sid), (None, None))
        self.assertIsNotNone(b.ls.sid)                                  # its MiSTer's lobby reload waits too
        self.send(b, 0, LEAD)
        self.assertIsNone(b.ls.sid)

    def test_without_the_leave_bit_nothing_leaves(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.press(b, lead=LEAD)                                        # an older hook: the pad alone says nothing
        self.press(a, lead=LEAD)
        self.advance(1.0)
        self.assertTrue(all(l.ls.sid is not None and l.ls.leaving.stop is None and not l.presence.returning for l in ls))

    def test_a_leaving_console_is_held_240_s_and_others_see_it_returning(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.press(b)
        b.presence.set_here(False)                                            # reset: its switchboard is not back yet
        c.ls.end("its call ended")                                      # C says BYE and goes: the 120 s rule
        c.presence.said_bye = True
        c.presence.set_here(False)
        self.advance(1.0)
        self.assertEqual(self.row(a, "B")[0][0], sb.W_RETURNING)
        self.assertEqual(a.view.row_where(a.peers[b.hid], True, True), (sb.W_RETURNING, 0))
        self.advance(sb.GONE_LEAVE_S + 10)
        self.assertTrue(b.lobby.joined)
        self.assertFalse(c.lobby.joined)
        self.assertIn(b.hid, a.rooms.room().members)
        self.assertEqual(self.row(a, "B")[0][0], sb.W_OFFLINE)          # past RETURN_SAY_S
        self.advance(sb.LOAD_HOLD_S - sb.GONE_LEAVE_S)
        self.assertFalse(b.lobby.joined)                                    # 240 s and not back: the away rule again
        self.assertFalse(b.presence.returning)

    def test_an_older_helper_without_the_returning_byte_reads_as_not_returning(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.press(b)
        self.advance(1.0)
        p = a.peers[b.hid]
        self.assertTrue(p.xflags & sb.X_RETURNING)
        b._send = (lambda send: lambda t, body, q: send(t, body[:-5] if t == sb.D_INFO else body, q))(b._send)
        b._info_all()
        self.advance(1.0)
        self.assertEqual(p.xflags, 0)
        self.assertTrue(p.lflags & sb.L_LOADING)                        # what an older helper holds a seat for


class LeaveSilent(test_rooms.Rooms):
    """The hook resets its console by itself on the second field of a held A+B+C+Start, so no packet shows the release:
    the leave bit seen, then nothing for LS_LEAVE_GONE_S, is a console that has gone. Nobody waits for it, and it is
    sent no RESET (one landing while the combo is held boots the BIOS CD player); one that proves alive after all is
    reset once released, or LS_LEAVE_HOLD_S after it spoke again."""
    play, bundles, room3, send = test_switch.Switch.play, test_switch.Switch.bundles, Leave.room3, Leave.send
    SOON = sb.LS_LEAVE_GONE_S + 1.0

    def resets(self, name):
        return bytes(self.out[name]).count(sb.ls_reset())

    def left(self, l):
        """l's player presses A+B+C+Start: its hook says so once, then nothing. Returns when."""
        self.send(l, 0x0F, LEAVE)
        return self.clock()

    def play_out(self, ls, secs, done):
        """ls play whatever bundles they hold for up to secs, then wait for the next, until done(). Returns when it was."""
        for _ in range(int(secs / 0.05)):
            for i, l in enumerate(ls):
                r = self.runs[l.name]
                if l.ls.feed is not None and r <= l.ls.feed.have:
                    self.send(l, pad_of(i)(r), LEAD, stall=sb.LS_STALL if r == l.ls.feed.have else 0)
                    self.runs[l.name] = min(r + 1, l.ls.feed.have)
            self.advance(0.05, dt=0.05)
            if done():
                return self.clock()
        self.fail("not within %.1f s" % secs)

    def test_a_silent_host_ends_the_game_for_the_others_in_about_2_s(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        t0 = self.left(a)
        t1 = self.play_out([b, c], 20, lambda: b.ls.sid is None and c.ls.sid is None)
        self.assertGreaterEqual(t1 - t0, sb.LS_LEAVE_GONE_S)
        self.assertLess(t1 - t0, self.SOON)
        self.assertIsNone(a.ls.sid)
        self.assertEqual([self.resets(n) for n in "ABC"], [0, 3, 3])
        self.assertEqual((a.presence.returning, b.presence.returning, c.presence.returning), (True, True, True))

    def test_a_silent_guest_is_an_idle_pad_for_the_others_in_about_2_s(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        t0, before = self.left(b), self.runs["A"]
        t1 = self.play_out([a, c], 20, lambda: self.runs["A"] > before + 20)
        self.assertLess(t1 - t0, self.SOON + 1.5)
        self.assertIsNone(b.ls.sid)
        self.assertIsNotNone(a.ls.sid)
        self.assertEqual([self.resets(n) for n in "ABC"], [0, 0, 0])
        self.assertTrue(b.presence.returning)

    def stall_cancels(self, leaver):
        ls = self.room3()
        l = ls[leaver]
        self.play(ls, 40)
        self.left(l)
        self.advance(1.5)
        self.send(l, 0x0F, LEAVE, stall=sb.LS_STALL)                # a hook in a wait: it is still in the game
        self.advance(1.5)
        self.assertIsNotNone(l.ls.sid)
        self.assertFalse(l.ls.leaving.left)
        self.advance(1.0)
        self.assertTrue(l.ls.sid is None or l.ls.leaving.left)              # 2 s from that STALL
        self.assertEqual(self.resets(l.name), 0)

    def test_a_hosts_stall_at_1500_ms_cancels_the_shortcut(self):
        self.stall_cancels(0)

    def test_a_guests_stall_at_1500_ms_cancels_the_shortcut(self):
        self.stall_cancels(1)

    def test_two_leavers_the_host_does_not_wait_for_the_silent_guest(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        t0 = self.left(a)
        self.advance(1.0)
        self.left(b)
        t1 = self.play_out([c], 20, lambda: c.ls.sid is None)
        self.assertLess(t1 - t0, 1.0 + self.SOON)
        self.assertEqual([self.resets(n) for n in "ABC"], [0, 0, 3])

    def load(self, l, secs):
        """l presses and goes into a load of secs, silent; the others have been let go meanwhile."""
        self.left(l)
        end = self.clock() + secs
        while self.clock() < end:
            self.advance(0.25)
        self.assertIsNone(l.ls.sid)
        self.assertEqual(self.resets(l.name), 0)

    def heard_released(self, l):
        """l's load is over and its buttons are up."""
        self.assertEqual(self.resets(l.name), 0)
        for _ in range(2):
            self.send(l, 0, LEAD)
            self.advance(0.5)
            self.assertEqual(self.resets(l.name), 3)                # one RESET (three copies), not one a packet

    def test_a_hosts_load_with_the_combo_released_is_reset_when_it_is_heard_again(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.left(a)
        self.play_out([b, c], 5, lambda: a.ls.sid is None)
        self.advance(7.0)
        self.heard_released(a)

    def test_a_guests_load_with_the_combo_released_is_reset_when_it_is_heard_again(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.load(b, 9.6)
        self.heard_released(b)

    def test_a_load_with_the_combo_still_held_gets_no_reset_until_it_is_released(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.load(b, 9.6)                                   # longer than LS_LEAVE_HOLD_S from the press
        for _ in range(6):
            self.send(b, 0x0F, LEAVE, stall=sb.LS_STALL)
            self.advance(0.5)
            self.assertEqual(self.resets("B"), 0)
        self.send(b, 0, LEAD)
        self.advance(0.5)
        self.assertEqual(self.resets("B"), 3)

    def test_a_load_in_the_session_with_the_combo_held_counts_the_hold_from_its_return(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.left(a)
        self.advance(5.0)                                           # nobody reaches the stop frame: the host waits
        self.assertIsNotNone(a.ls.leaving.stop)
        for _ in range(10):                                         # past LS_LEAVE_HOLD_S from the press, and the stop's
            self.send(a, 0x0F, LEAVE, stall=sb.LS_STALL)
            self.advance(0.5)
            self.assertEqual(self.resets("A"), 0)
        self.send(a, 0, LEAD)
        self.advance(0.5)
        self.assertIsNone(a.ls.sid)
        self.assertEqual(self.resets("A"), 3)

    def test_a_wait_that_never_shows_the_release_is_reset_8_s_after_it_is_heard_again(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.load(b, 5.0)
        t0 = self.clock()
        while not self.resets("B") and self.clock() - t0 < 12:
            self.send(b, 0x0F, LEAVE, stall=sb.LS_STALL)
            self.advance(0.5)
        self.assertTrue(self.resets("B"))
        self.assertGreaterEqual(self.clock() - t0, sb.LS_LEAVE_HOLD_S)

    def reset_after_heard_again(self, every, limit=58.0):
        """B pressed, was silent 5 s (counted as gone), and is then in a wait with the combo held, its STALL for the
        same run heard every `every` s (lsnet's own is 0.5 s; a bad line or a slow wait makes it longer). When its
        RESET goes out, counted from the first of those packets; None if none does within limit."""
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.load(b, 5.0)
        r, t0, n = self.runs["B"] - 1, self.clock(), 0
        while self.clock() - t0 < limit:
            if self.clock() - t0 >= n * every - 1e-6:
                n += 1
                b.ls.from_saturn(sb.ls_up(r, 0x0F, sb.LS_STALL, v2=True, lead=LEAVE))
            if self.resets("B"):
                return self.clock() - t0
            self.advance(0.1, dt=0.1)
        return None

    def hold_restarts_once(self, every):
        t = self.reset_after_heard_again(every)
        self.assertIsNotNone(t, "a console heard every %.1f s is never reset" % every)
        self.assertGreaterEqual(t, sb.LS_LEAVE_HOLD_S - 0.05)
        self.assertLessEqual(t, sb.LS_LEAVE_HOLD_S + every + 0.3)

    def test_a_wait_heard_every_500_ms_is_reset_8_s_after_it_is_heard_again(self):
        self.hold_restarts_once(0.5)

    def test_a_wait_heard_every_1900_ms_is_reset_8_s_after_it_is_heard_again(self):
        self.hold_restarts_once(1.9)

    def test_a_wait_heard_every_2200_ms_is_reset_8_s_after_it_is_heard_again(self):
        """Each gap of LS_LEAVE_GONE_S or more counted it as gone again: the hold restarts once a leave, not a gap."""
        self.hold_restarts_once(2.2)

    def test_a_wait_heard_every_3_s_is_reset_8_s_after_it_is_heard_again(self):
        self.hold_restarts_once(3.0)

    def test_a_console_heard_once_that_then_resets_itself_is_never_sent_a_reset(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.load(b, 5.0)
        self.send(b, 0x0F, LEAVE)                                   # still held: its hook's vblank check takes it now
        self.advance(20.0)
        self.assertEqual(self.resets("B"), 0)

    def test_a_mister_loads_its_lobby_disc_only_once_the_hold_is_over(self):
        a, b, c = ls = self.room3(launcher=("B",))
        self.play(ls, 40)
        t0 = self.left(b)
        self.advance(sb.LS_LEAVE_HOLD_S - 0.5)
        self.assertIsNone(b.ls.sid)                                 # the others play on
        self.assertEqual(self.lobby_loads, [])
        self.until(lambda: self.lobby_loads, 1.5, "the load at the cap")
        self.assertGreaterEqual(self.clock() - t0, sb.LS_LEAVE_HOLD_S)
        self.advance(2.0)
        self.assertEqual((self.lobby_loads, self.resets("B")), (["B"], 0))

    def test_silence_while_this_helper_was_held_up_is_not_counted(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.left(b)
        self.clock.t += 3.0
        b.ls.tick()
        self.assertIsNotNone(b.ls.sid)

    def test_a_transport_games_leave_is_never_cut_short(self):
        """WarCraft II says it leaves and stays in the game until the helper's RESET: it does not reset itself."""
        t = [0.0]
        for width, gone in ((sb.LS_TRANSPORT, False), (2, True)):
            f = sb.LsFeed(0, 2, 4, lambda: t[0], width)
            f.feed(sb.ls_up(0, 0, 0, width, v2=True, lead=LEAVE))
            t[0] += sb.LS_LEAVE_GONE_S + 0.1
            self.assertEqual((f.leave_gone(t[0]), f.leave_held(t[0])), (gone, not gone))
            t[0] = 0.0

    def test_a_leave_by_ctl_is_not_the_hooks_own(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        b.debug_remote = True
        self.assertTrue(b.ls.remote_pad.hold(sb.PAD_ABCS, 30, "menu").startswith("ok"))
        self.send(b, 0, LEAD)
        self.advance(3.0)                                           # its hook saw no combo: silent is a load
        self.assertIsNotNone(b.ls.sid)


class LeaveQuiet(test_rooms.Rooms):
    """A hook that keeps alive (Saturn Bomberman, Fire Pro Wrestling S, Keriotosse, Three Dirty Dwarves) silent
    LS_QUIET_S was reset, which ends its session before LS_LEAVE_GONE_S. When its leave bit was seen it reset itself
    with the combo possibly held: no RESET then, and it is watched as any console counted as gone. Without the leave
    bit that end is what it always was."""
    play, bundles, room3, send = test_switch.Switch.play, test_switch.Switch.bundles, Leave.room3, Leave.send
    resets, left, play_out, heard_released = (LeaveSilent.resets, LeaveSilent.left, LeaveSilent.play_out,
                                              LeaveSilent.heard_released)

    def alive(self, l):
        """l's hook sends a keepalive (an old run), as in a load."""
        l.ls.from_saturn(sb.ls_up(self.runs[l.name] - 2, 0, 0, v2=True, lead=LEAD))
        self.assertTrue(l.ls.feed.keepalive)

    def quiet(self, leaver, press):
        """A room of three in play, the leaver's hook one that keeps alive: it presses (or not) and goes silent.
        Returns the helpers and how long the leaver's session lasted."""
        ls = self.room3()
        l = ls[leaver]
        self.play(ls, 40)
        self.alive(l)
        if press:
            self.send(l, 0x0F, LEAVE)
        t0 = self.clock()
        t1 = self.play_out([x for x in ls if x is not l], 20, lambda: l.ls.sid is None)
        self.assertGreaterEqual(t1 - t0, sb.LS_QUIET_S)
        self.assertLess(t1 - t0, sb.LS_LEAVE_GONE_S)                # the quiet end, not the leave's own 2 s
        return ls

    def test_a_host_that_pressed_and_went_quiet_is_sent_no_reset(self):
        a, b, c = self.quiet(0, True)
        self.play_out([b, c], 5, lambda: b.ls.sid is None and c.ls.sid is None)
        self.advance(1.0)
        self.assertEqual([self.resets(n) for n in "ABC"], [0, 3, 3])
        self.assertTrue(a.presence.returning)
        self.advance(20.0)
        self.assertEqual(self.resets("A"), 0)                       # never heard again: never reset

    def test_a_host_that_pressed_went_quiet_and_was_only_loading_is_reset_when_heard_released(self):
        a, b, c = self.quiet(0, True)
        self.advance(8.0)
        self.heard_released(a)

    def test_a_host_that_pressed_went_quiet_and_still_holds_gets_no_reset_until_it_is_released(self):
        a, b, c = self.quiet(0, True)
        self.advance(8.0)
        for _ in range(6):
            self.send(a, 0x0F, LEAVE, stall=sb.LS_STALL)
            self.advance(0.5)
            self.assertEqual(self.resets("A"), 0)
        self.send(a, 0, LEAD)
        self.advance(0.5)
        self.assertEqual(self.resets("A"), 3)

    def test_a_guest_that_pressed_and_went_quiet_is_sent_no_reset(self):
        a, b, c = self.quiet(1, True)
        self.assertIsNotNone(a.ls.sid)                              # the others play on
        self.assertTrue(b.presence.returning)
        self.advance(20.0)
        self.assertEqual([self.resets(n) for n in "ABC"], [0, 0, 0])

    def test_a_guest_that_pressed_went_quiet_and_was_only_loading_is_reset_when_heard_released(self):
        a, b, c = self.quiet(1, True)
        self.advance(8.0)
        self.heard_released(b)

    def test_a_guest_that_pressed_went_quiet_and_still_holds_gets_no_reset_until_it_is_released(self):
        a, b, c = self.quiet(1, True)
        self.advance(8.0)
        for _ in range(6):
            self.send(b, 0x0F, LEAVE, stall=sb.LS_STALL)
            self.advance(0.5)
            self.assertEqual(self.resets("B"), 0)
        self.send(b, 0, LEAD)
        self.advance(0.5)
        self.assertEqual(self.resets("B"), 3)

    def test_a_mister_that_pressed_and_went_quiet_loads_its_lobby_disc_only_once_the_hold_is_over(self):
        a, b, c = ls = self.room3(launcher=("A",))
        self.play(ls, 40)
        self.alive(a)
        t0 = self.left(a)
        self.advance(sb.LS_LEAVE_HOLD_S - 0.5)
        self.assertIsNone(a.ls.sid)
        self.assertEqual(self.lobby_loads, [])
        self.until(lambda: self.lobby_loads, 1.5, "the load at the cap")
        self.assertEqual((self.lobby_loads, self.resets("A")), (["A"], 0))

    def test_a_host_that_went_quiet_without_the_leave_bit_is_reset_at_once_as_before(self):
        a, b, c = self.quiet(0, False)
        self.assertEqual(self.resets("A"), 3)
        self.assertIsNone(a.ls.leaving.leaver)

    def test_a_guest_that_went_quiet_without_the_leave_bit_is_left_as_before(self):
        a, b, c = self.quiet(1, False)
        self.assertIsNone(b.ls.leaving.leaver)
        self.assertFalse(b.presence.returning)
        self.advance(8.0)
        for _ in range(3):
            self.send(b, 0, LEAD)
            self.advance(0.5)
        self.assertEqual(self.resets("B"), 0)


class Ctl(test_rooms.Rooms):
    """--debug-remote in a lockstep game (unattended runs): ctl pad ORs its buttons into our own seat's pad at the runs
    it names, before the pad leaves our helper, so every console's bundles carry it; ctl menu holds A+B+C+Start, our
    player's leave."""
    play, bundles, room3, send = test_switch.Switch.play, test_switch.Switch.bundles, Leave.room3, Leave.send

    def ctl(self, l, pad, fields, remote=True):
        l.debug_remote = remote
        return l.ls.remote_pad.hold(pad, fields, "pad %s %d" % (sb.pad_names(pad), fields))

    def test_a_ctl_pad_is_in_every_bundle_at_its_runs_on_our_seat_only(self):
        a, b, c = ls = self.room3()
        self.play(ls, 30)
        self.advance(0.5)
        got = self.ctl(b, sb.PAD_BITS["A"], 10)
        first = self.runs["B"]
        self.assertTrue(got.startswith("ok"), got)
        self.assertIn("runs %d-%d" % (first, first + 9), got)
        self.play(ls, 60)
        self.advance(1.0)
        rows = {l.name: self.bundles(l.name) for l in ls}
        n = min(len(v) for v in rows.values())
        d = a.ls.delay
        self.assertGreater(n, first + 10 + d)
        self.assertEqual(rows["B"][:n], rows["A"][:n])
        self.assertEqual(rows["C"][:n], rows["A"][:n])
        for i, l in enumerate(ls):
            s = l.ls.seat
            for r in range(n - d):
                held = l is b and first <= r < first + 10
                self.assertEqual(rows["A"][r + d][s], sb.ls_pad(pad_of(i)(r) | (0x04 if held else 0)), (l.name, r))

    def test_ctl_menu_is_our_players_leave_acted_on_once_released(self):
        a, b, c = ls = self.room3()
        self.play(ls, 40)
        self.advance(0.5)
        sid = a.ls.sid
        got = self.ctl(b, sb.PAD_ABCS, sb.PAD_COMBO_FIELDS)
        self.assertTrue(got.startswith("ok"), got)
        self.play(ls, sb.PAD_COMBO_FIELDS - 2)
        self.assertIsNotNone(b.ls.sid)                                  # held: a reset now boots the CD player
        self.assertNotIn(sb.ls_reset(), bytes(self.out["B"]))
        self.play(ls, 3)
        self.assertIsNone(b.ls.sid)
        self.assertTrue(self.out["B"].endswith(sb.ls_reset()))          # the hook's reset, as for the player's own
        self.assertEqual((a.presence.returning, b.presence.returning, c.presence.returning), (False, True, False))
        self.advance(1.0)
        before = len(self.bundles("A"))
        self.play([a, c], 40)
        self.advance(1.0)
        rows = self.bundles("A")
        self.assertEqual(a.ls.sid, sid)
        self.assertGreater(len(rows), before + 30)
        self.assertEqual({row[1] for row in rows[before:]}, {0})        # B's port: an idle pad

    def test_without_debug_remote_nothing_is_held(self):
        a, b, c = ls = self.room3()
        self.play(ls, 30)
        self.advance(0.5)
        got = self.ctl(b, sb.PAD_BITS["A"], 10, remote=False)
        self.assertTrue(got.startswith("error"), got)
        self.assertIsNone(b.ls.remote_pad.held)
        got = self.ctl(b, sb.PAD_ABCS, sb.PAD_COMBO_FIELDS, remote=False)
        self.assertTrue(got.startswith("error"), got)
        self.play(ls, 60)
        self.advance(1.0)
        self.assertIsNotNone(b.ls.sid)
        rows = self.bundles("A")
        d = a.ls.delay
        for r in range(len(rows) - d):
            self.assertEqual(rows[r + d][b.ls.seat], sb.ls_pad(pad_of(1)(r)), r)


class Method(test_rooms.Rooms):
    """The last step after a leave, from what the helper knows: no probing of the CD block."""
    helper = test_switch.Loads.helper

    def leave(self, h, l):
        h.game, l.local["game"] = BM, BM
        l.presence.set_returning(True)
        self.assertFalse(h.launch.leave_to_room())

    def poll(self, h, call):
        return sb.Decoder().feed(h.handle(call, sb.T_POLL, 2, bytes([0, 0])))[0]

    def hello_game(self, h, call, game, caps):
        body = bytes([5]) + struct.pack(">I", caps) + struct.pack(">I", game) + bytes([2]) + b"SB"
        return sb.Decoder().feed(h.handle(call, sb.T_HELLO, 1, body))[0][0]

    def test_a_satiator_menu_launch_sends_the_disc_back_to_the_menu(self):
        (a,) = self.group("A", games=GAMES)
        h = self.helper(a)
        self.hello_game(h, h.new_call(), 0, MENU)                       # Aether (title AETHER) or our satiator-menu
        self.leave(h, a)
        call = h.new_call()                                             # the reset console's switchboard
        self.hello_game(h, call, BM, DISC)
        t, _, body = self.poll(h, call)
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (sb.LOBBY_PICK, sb.LOAD_RETURN)))
        h.handle(call, sb.T_LOADING, 3, struct.pack(">IB", sb.LOBBY_PICK, 0))
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertTrue(a.presence.returning)                                    # held until the menu calls back
        self.assertEqual(h.pick, 0)
        call = h.new_call()                                             # the menu did not load: the disc calls again
        self.hello_game(h, call, BM, DISC)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)             # not sent round again
        self.assertFalse(a.presence.returning)

    def test_the_menu_calling_back_ends_the_return(self):
        (a,) = self.group("A", games=GAMES)
        h = self.helper(a)
        self.hello_game(h, h.new_call(), 0, MENU)
        self.leave(h, a)
        call = h.new_call()
        self.hello_game(h, call, BM, DISC)
        self.poll(h, call)
        h.handle(call, sb.T_LOADING, 3, struct.pack(">IB", sb.LOBBY_PICK, 0))
        call = h.new_call()
        self.hello_game(h, call, 0, MENU)                               # Aether is back
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertFalse(a.presence.returning)

    def test_a_switchboard_that_found_its_satiator_goes_back_too(self):
        (a,) = self.group("A", games=GAMES)
        h = self.helper(a)
        self.leave(h, a)
        call = h.new_call()
        self.hello_game(h, call, BM, DISC | sb.CAP_LOADS_DISCS)
        self.assertEqual(self.poll(h, call)[0], sb.T_LOAD)

    def test_a_cd_console_is_back_in_the_room_on_its_first_poll(self):
        (a,) = self.group("A", games=GAMES)
        h = self.helper(a)
        self.hello_game(h, h.new_call(), 0, 0x5F | sb.CAP_ROOMS)       # the lobby disc: not a Satiator
        self.leave(h, a)
        call = h.new_call()
        self.hello_game(h, call, BM, DISC)
        self.assertTrue(a.presence.returning)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertFalse(a.presence.returning)

    def test_an_older_switchboard_is_never_sent_the_return(self):
        (a,) = self.group("A", games=GAMES)
        h = self.helper(a)
        self.hello_game(h, h.new_call(), 0, MENU)
        self.leave(h, a)
        call = h.new_call()
        self.hello_game(h, call, BM, DISC & ~sb.CAP_MENU_RETURN)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)

    def test_a_mister_with_the_lobby_disc_loads_it(self):
        (a,) = self.group("A", games=GAMES)

        class Shelf:
            busy, lobby = False, "/online/SBLOBBY/SBLOBBY.cue"

            def mgl_path(self, cue):
                return cue

            def refresh(self):
                pass

        class Launcher:
            mgl = "/tmp/x.mgl"

            def __init__(self):
                self.written = []

            def available(self):
                return True

            def write_mgl(self, path):
                self.written.append(path)
        h = self.helper(a, launcher=Launcher())
        h.shelf = Shelf()
        self.assertTrue(a.leave_to_room())
        self.assertEqual((h.launcher.written, h.launch.lobby != 0), (["/online/SBLOBBY/SBLOBBY.cue"], True))
        h.our_games.from_saturn = dict(GAMES)                                    # serving a Satiator menu: never a MiSTer load
        self.assertFalse(a.leave_to_room())


class NoLobbyDisc(test_rooms.Rooms):
    """A console whose helper swaps discs leaves its game, or its game ends: the helper loads the lobby disc or, with
    none on its shelf, the game's own disc again, whose switchboard is a lobby panel."""
    play, bundles, room3, send = test_switch.Switch.play, test_switch.Switch.bundles, Leave.room3, Leave.send
    left, play_out, resets = LeaveSilent.left, LeaveSilent.play_out, LeaveSilent.resets
    hello_game, poll = Method.hello_game, Method.poll
    bm_room, on_disc = test_rooms.StartFlow.bm_room, test_rooms.StartFlow.on_disc
    LOBBY = "/online/SBLOBBY/SBLOBBY.cue"
    RESET = "Game over: press Reset"
    OLD = DISC & ~sb.CAP_ROOMS                                  # a switchboard from before rooms

    def console(self, l, lobby=False, mister=True, **kw):
        """l's helper, its Saturn on a call in Bomberman."""
        launcher, shelf = NoShow.mister(self)
        self.own = os.path.join(self.dir, "BM.cue")
        open(self.own, "w").close()
        shelf.lobby = self.LOBBY if lobby else None
        shelf.find = lambda game: {"cue": self.own, "title": "SATURN BOMBERMAN"} if game == BM else None
        launcher.available = lambda: mister
        h = sb.Helper(os.path.join(self.dir, l.name + ".txt"), l, shelf, launcher, self.clock, **kw)
        l.set_local(name=l.name)
        self.call = h.new_call()
        self.call["hello"], h.game = True, BM
        h.set_presence(True)
        self.h = h
        return h

    def fresh(self):
        self.tearDown()
        self.setUp()

    def disc(self, lobby):
        return self.LOBBY if lobby else self.own

    def status(self):
        return sb.Companion(self.h)._mine()

    def run_for(self, secs):
        end = self.clock() + secs
        while self.clock() < end:
            self.advance(0.25)
            self.h.tick()

    def loads(self):
        return self.h.launcher.loads

    def back(self, l, secs=25, game=BM, caps=DISC):
        """The load drops the call; secs later the loaded disc calls in and polls."""
        self.h.call_ended(self.call)
        self.h.set_presence(False)
        self.run_for(secs)
        self.call = self.h.new_call()
        self.assertEqual(self.hello_game(self.h, self.call, game, caps), sb.T_WELCOME)
        self.h.set_presence(True)
        self.assertEqual(self.poll(self.h, self.call)[0], sb.T_STATE)

    def leave(self, who, lobby=False, release=True, **kw):
        """A room of three in play; who presses A+B+C+Start. Returns the helpers and who's."""
        ls = self.room3()
        l = ls[who]
        self.console(l, lobby, **kw)
        self.play(ls, 40)
        self.rid = l.rooms.room().rid
        self.left(l)
        if release:
            self.send(l, 0, LEAD)
        if who == 0:
            self.play_out(ls if release else ls[1:], 20, lambda: l.ls.sid is None)
        return ls, l

    def leaves_and_is_back(self, who, lobby):
        ls, l = self.leave(who, lobby)
        self.assertEqual(self.status(), "Returning to the room")
        self.run_for(1.0)
        self.assertEqual((self.loads(), self.h.launcher.written), (1, [self.disc(lobby)]))
        self.assertEqual(self.resets(l.name), 0)
        self.assertEqual((l.presence.loading, l.presence.returning), (False, True))       # a return, not a start's load
        self.assertEqual(self.status(), "Returning to the room")
        self.back(l, game=0 if lobby else BM, caps=0x5F | sb.CAP_ROOMS if lobby else DISC)
        self.assertFalse(l.presence.returning)
        self.run_for(10.0)
        self.assertEqual(self.loads(), 1)
        r = l.rooms.room()
        self.assertEqual((r.rid, l.hid in r.members, r.seat_of(l.hid)), (self.rid, True, ls.index(l)))
        self.assertNotIn("Reset", self.status())

    def test_the_host_leaves_with_a_lobby_disc(self):
        self.leaves_and_is_back(0, True)

    def test_the_host_leaves_without_a_lobby_disc(self):
        self.leaves_and_is_back(0, False)

    def test_a_guest_leaves_with_a_lobby_disc(self):
        self.leaves_and_is_back(1, True)

    def test_a_guest_leaves_without_a_lobby_disc(self):
        self.leaves_and_is_back(1, False)

    def loads_after_the_hold(self, who):
        ls = self.room3()
        l = ls[who]
        self.console(l)
        self.play(ls, 40)
        t0 = self.left(l)                                               # its hook reset it: the release is never seen
        if who == 0:
            self.play_out(ls[1:], 5, lambda: l.ls.sid is None)          # the host's session waits for the stop frame
        while self.clock() - t0 < sb.LS_LEAVE_HOLD_S - 0.5:
            self.run_for(0.25)
            self.assertEqual(self.h.launcher.written, [])
        self.run_for(2.5)
        self.assertEqual((self.loads(), self.h.launcher.written, self.resets(l.name)), (1, [self.own], 0))

    def test_a_silent_hosts_own_disc_loads_only_once_the_hold_is_over(self):
        self.loads_after_the_hold(0)

    def test_a_silent_guests_own_disc_loads_only_once_the_hold_is_over(self):
        self.loads_after_the_hold(1)

    def test_a_console_back_in_its_switchboard_before_the_hold_is_over_is_not_loaded_again(self):
        ls, b = self.leave(1, release=False)
        self.run_for(3.0)
        self.assertIsNone(b.ls.sid)
        self.back(b, secs=2)
        self.run_for(20.0)
        self.assertEqual(self.h.launcher.written, [])

    def ends(self, lobby, how):
        a, b, c = ls = self.room3()
        self.console(b, lobby)
        self.play(ls, 40)
        rid = b.rooms.room().rid
        how(a, b)
        self.until(lambda: b.ls.sid is None, 3, "B's session ends")
        self.run_for(sb.LOBBY_RETURN_S + 0.5)
        self.assertEqual((self.loads(), self.h.launcher.written), (1, [self.disc(lobby)]))
        self.assertIn(self.status(), ("Loading the lobby", "Returning to the room"))
        self.back(b, game=0 if lobby else BM)
        self.run_for(10.0)
        self.assertEqual((self.loads(), b.rooms.room().rid, b.presence.returning), (1, rid, False))

    def test_the_host_ends_the_game_with_a_lobby_disc(self):
        self.ends(True, lambda a, b: a.rooms.our_start.end_game())

    def test_the_host_ends_the_game_without_a_lobby_disc(self):
        self.ends(False, lambda a, b: a.rooms.our_start.end_game())

    def test_a_game_over_with_a_lobby_disc(self):
        self.ends(True, lambda a, b: b.ls.end("the host is gone"))

    def test_a_game_over_without_a_lobby_disc(self):
        self.ends(False, lambda a, b: b.ls.end("the host is gone"))

    def test_a_call_that_ends_in_the_game_loads_no_own_disc(self):
        a, b, c = ls = self.room3()                                     # its player may be on to another core
        self.console(b)
        self.play(ls, 40)
        self.h.call_ended(self.call)
        self.h.set_presence(False)
        self.run_for(20.0)
        self.assertEqual(self.h.launcher.written, [])

    def test_the_own_disc_calling_back_before_its_load_goes_out_ends_the_return(self):
        for caps in (DISC, self.OLD):
            with self.subTest(caps="%X" % caps):
                self.fresh()
                ls, b = self.leave(1)
                self.assertIsNotNone(self.h.launch.at)
                self.back(b, secs=0, caps=caps)
                self.run_for(20.0)
                self.assertEqual((self.loads(), b.presence.returning, self.h.launch.at), (0, False, None))

    def test_an_older_switchboard_is_loaded_once_not_in_a_loop(self):
        a, b, c = ls = self.room3()
        self.console(b)
        self.play(ls, 40)
        b.ls.end("the host is gone")
        self.run_for(sb.LOBBY_RETURN_S + 0.5)
        for _ in range(3):
            self.back(b, caps=self.OLD)
            self.run_for(10.0)
        self.assertEqual(self.loads(), 1)

    def test_a_reset_in_the_game_back_in_any_switchboard_loads_nothing(self):
        for caps in (DISC, self.OLD):
            with self.subTest(caps="%X" % caps):
                self.fresh()
                a, b, c = ls = self.room3()
                self.console(b)
                self.play(ls, 40)
                self.hello_game(self.h, self.call, BM, caps)            # the HELLO itself ends the session
                self.assertIsNone(b.ls.sid)
                self.run_for(20.0)
                self.assertEqual(self.h.launcher.written, [])

    def fails(self, breaks, secs):
        """The own disc's load goes wrong, after a leave and after a game over: "press Reset", then the reset works."""
        for over in (False, True):
            with self.subTest(over=over):
                self.fresh()
                a, b, c = ls = self.room3()
                breaks(self.console(b).launcher)
                self.play(ls, 40)
                with self.assertLogs(sb.log, "WARNING") as logs:
                    if over:
                        b.ls.end("the host is gone")
                    else:
                        self.left(b)
                        self.send(b, 0, LEAD)
                    self.run_for(secs)
                self.assertTrue(any("our player must press Reset" in x for x in logs.output))
                self.assertEqual(self.status(), self.RESET)
                self.assertIsNone(self.h.launch.at)
                seen = b.presence.returning
                self.back(b)
                self.assertFalse(b.presence.returning)
                self.assertNotIn("Reset", self.status())
                self.assertIsNotNone(b.rooms.room())
                if not over:
                    yield seen

    @staticmethod
    def error(code):
        def fail(*_):
            raise OSError(code, os.strerror(code))
        return fail

    def test_the_mgl_cannot_be_written(self):
        for seen in self.fails(lambda x: setattr(x, "write_mgl", self.error(errno.ENOSPC)), 1.0):
            self.assertFalse(seen)

    def test_mister_cmd_never_gets_a_reader(self):
        for seen in self.fails(lambda x: setattr(x, "load", self.error(errno.ENXIO)),
                               sb.LOBBY_RETURN_S + sb.LAUNCH_WAIT_S + 1):
            self.assertFalse(seen)

    def test_mister_cmd_fails(self):
        for seen in self.fails(lambda x: setattr(x, "load", self.error(errno.EIO)), sb.LOBBY_RETURN_S + 1):
            self.assertFalse(seen)

    def test_the_disc_never_calls_back(self):
        for seen in self.fails(lambda x: None, sb.LOBBY_RETURN_S + sb.PICK_S + 1):
            self.assertTrue(seen)                                       # its seat is held on for a late one
        self.fresh()
        ls, b = self.leave(1)
        self.run_for(sb.LOAD_HOLD_S + 1)
        self.assertFalse(b.presence.returning)
        self.assertEqual(self.status(), self.RESET)

    def test_a_game_not_on_the_shelf_is_reset_by_its_hook_as_before(self):
        def forget(h):
            h.shelf.find = lambda game: None

        def delete(h):
            os.remove(self.own)
        for gone in (forget, delete):
            with self.subTest(gone=gone.__name__):
                self.fresh()
                a, b, c = ls = self.room3()
                h = self.console(b)
                gone(h)
                self.play(ls, 40)
                self.left(b)
                self.send(b, 0, LEAD)
                self.run_for(sb.LAUNCH_WAIT_S)
                self.assertEqual((h.launcher.written, self.resets("B")), ([], 3))
                h.launch.game_over(BM, "over")
                self.assertEqual((h.launcher.written, h.launch.at), ([], None))

    def test_any_other_console_is_reset_by_its_hook_as_before(self):
        cases = {"no launcher": (dict(mister=False), lambda h: None),
                 "lobby return off": (dict(lobby_return=False), lambda h: None),
                 "a game list": ({}, lambda h: setattr(h.our_games, "from_saturn", dict(GAMES))),
                 "a Satiator menu": ({}, lambda h: setattr(h.loads, "from_menu", True)),
                 "a Satiator disc": ({}, lambda h: setattr(h, "saturn_caps", DISC | sb.CAP_LOADS_DISCS))}
        for name, (kw, change) in cases.items():
            with self.subTest(name):
                self.fresh()
                a, b, c = ls = self.room3()
                h = self.console(b, **kw)
                change(h)
                self.play(ls, 40)
                self.left(b)
                self.send(b, 0, LEAD)
                h.launch.game_over(BM, "over")
                self.run_for(sb.LOBBY_RETURN_S + 1)
                self.assertEqual((h.launcher.written, h.launch.at, self.resets("B")), ([], None, 3))
                self.assertTrue(b.presence.returning)
                self.assertEqual(self.status(), "Returning to the room")

    def test_lab_mode_loads_no_own_disc(self):
        a, = self.group("A", games=GAMES)
        h = self.console(a)
        a.set_local(where=sb.W_PLAYING)
        h.lab = object()
        self.assertFalse(h.launch.leave_to_room())
        h.launch.game_over(BM, "over")
        self.assertEqual((h.launcher.written, h.launch.at), ([], None))

    def cancelled(self, lobby):
        a, b = self.bm_room("A", "B")
        self.console(b, lobby)
        a.rooms.host_start.press()
        self.on_disc(a, b)
        self.advance(1.0)
        self.assertEqual(a.rooms.host_start.decide(sb.DEC_CANCEL), (0, 0))
        self.run_for(2.0)
        return b

    def test_a_cancelled_start_without_a_lobby_disc_loads_nothing(self):
        b = self.cancelled(False)
        self.assertEqual((self.h.launcher.written, b.presence.returning), ([], False))
        self.assertNotIn("Reset", self.status())

    def test_a_cancelled_start_with_a_lobby_disc_loads_it(self):
        b = self.cancelled(True)
        self.assertEqual((self.h.launcher.written, b.presence.returning), ([self.LOBBY], True))

    def test_a_start_for_the_disc_that_is_coming_back_loads_it_once(self):
        for sent in (False, True):
            with self.subTest(sent=sent):
                self.fresh()
                ls, b = self.leave(1)
                if sent:
                    self.run_for(1.0)
                self.assertEqual(self.loads(), int(sent))
                b.partner.want = BM
                self.h.launch.for_start(BM, "the room's start")
                self.run_for(3.0)
                self.assertEqual((self.loads(), self.h.launcher.written), (1, [self.own]))
                self.assertTrue(b.presence.loading and b.partner.want_launch)            # the room waits for it

    def test_a_start_that_ends_leaves_the_return_loading(self):
        ls, b = self.leave(1)
        self.h.launch.for_start(BM, "the room's start")
        self.h.launch.start_ended(BM)
        self.run_for(1.0)
        self.assertEqual(self.loads(), 1)

    def test_a_room_that_closed_meanwhile_leaves_the_console_in_the_lobby(self):
        a, b = self.bm_room("A", "B")
        self.console(b)
        b.set_local(where=sb.W_PLAYING, game=BM)
        b.presence.set_returning(True)
        self.assertTrue(self.h.launch.leave_to_room())
        a.rooms.leave_all("gone")
        b.rooms.leave_all("the room closed")
        self.back(b)
        self.assertIsNone(b.rooms.room())
        self.assertEqual((b.presence.returning, b.lobby.joined), (False, True))
        self.assertEqual(b.rooms.create()[0], 0)


class NoShow(test_rooms.Rooms):
    """A console whose game never boots after GO: its helper loads the disc again once, and the host plays on
    without it."""
    room3, bundles = Leave.room3, Leave.bundles

    def helper(self, l, launcher=None, shelf=None):
        h = test_switch.Loads.helper(self, l, launcher)
        if shelf is not None:
            h.shelf = shelf
        return h

    def hello_game(self, h, call, game, caps):
        return Method.hello_game(self, h, call, game, caps)

    def poll(self, h, call):
        return Method.poll(self, h, call)

    def run_runs(self, ls, n, hashes=None):
        """n runs on each console, hashes: {name: value} sent on every 4th run."""
        for _ in range(n):
            for l in ls:
                r = self.runs[l.name]
                info = sb.LS_VALID | hashes[l.name] if hashes and r % 4 == 0 else 0
                l.ls.from_saturn(sb.ls_up(r, pad_of("ABC".index(l.name))(r), info, l.ls.width, v2=True, lead=LEAD))
                self.runs[l.name] = r + 1
            self.advance(0.05, dt=0.05)

    def wait(self, secs, *hs):
        end = self.clock.t + secs
        while self.clock.t < end:
            self.step(0.25)
            for h in hs:
                h.tick()

    def mister(self):
        class Shelf:
            busy, lobby = False, None

            def find(self, game):
                return {"cue": "/online/BM/BM.cue", "title": "SATURN BOMBERMAN"} if game == BM else None

            def mgl_path(self, cue):
                return cue

            def refresh(self):
                pass

            def listing(self):
                return [(BM, "SATURN BOMBERMAN")]

            def plain(self):
                return False

        class Launcher:
            mgl, cmd = "/tmp/x.mgl", "/dev/MiSTer_cmd"

            def __init__(self):
                self.written, self.loads = [], 0

            def available(self):
                return True

            def loading(self):
                return False

            def write_mgl(self, path):
                self.written.append(path)

            def load(self):
                self.loads += 1
        return Launcher(), Shelf()

    def test_the_host_plays_on_without_a_seat_whose_game_never_sent_a_run(self):
        a, b, c = ls = self.room3()
        self.run_runs([a, b], 20)                                       # C's game never boots
        self.advance(SLOW_LOAD_S)
        self.assertEqual(self.bundles("A"), [])                         # a slow load is still waited for
        self.advance(sb.LS_NO_SHOW_S + 5 - SLOW_LOAD_S)
        self.run_runs([a, b], 60)
        rows = self.bundles("A")
        self.assertGreater(len(rows), 40)
        self.assertEqual({row[2] for row in rows}, {0})                 # C's port: an idle pad
        self.assertEqual(self.bundles("B"), rows[:len(self.bundles("B"))])
        self.assertIn(2, a.ls.relay.dead)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertIn("C didn't load - playing on without them", a.news.last[1])
        self.assertIn("C didn't load: playing on", b.news.now()[1])

    def test_the_no_show_clock_starts_with_the_session_not_the_countdown(self):
        self.addCleanup(setattr, sb, "START_COUNT_S", sb.START_COUNT_S)
        sb.START_COUNT_S = 30.0
        a, b, c = ls = self.room3(count=sb.START_COUNT_S)
        self.run_runs([a, b], 20)
        self.advance(sb.LS_NO_SHOW_S - 15)
        self.run_runs([a, b], 20)
        self.assertEqual(a.ls.relay.dead, set())                        # Start pressed + 90 s: still waited for
        self.advance(15)
        self.run_runs([a, b], 20)
        self.assertIn(2, a.ls.relay.dead)
        self.assertIn("C didn't load - playing on without them", a.news.last[1])

    def test_a_slow_load_and_a_later_stall_are_never_given_up_on(self):
        a, b, c = ls = self.room3()
        self.run_runs([a, b], 20)
        self.advance(SLOW_LOAD_S)
        self.run_runs([c], 20)                                          # C's run 0 at last: every console lines up
        self.run_runs(ls, 20)
        self.run_runs([a, b], int((sb.LS_NO_SHOW_S + 10) * 20))        # then C loads, silent, mid-game
        self.run_runs(ls, 40)
        rows = self.bundles("A")
        self.assertGreater(len(rows), 40)
        self.assertNotEqual({row[2] for row in rows}, {0})              # C's pads play
        self.assertEqual(a.ls.relay.dead, set())

    def test_the_hosts_own_console_is_left_to_its_boot_retry(self):
        a, b, c = ls = self.room3()
        self.run_runs([b, c], 20)
        self.advance(sb.LS_NO_SHOW_S + 10)
        self.assertEqual(a.ls.relay.dead, set())

    def test_nobody_is_given_up_on_while_no_game_has_run(self):
        a, b, c = ls = self.room3()
        self.advance(sb.LS_NO_SHOW_S + 10)
        self.assertEqual(a.ls.relay.dead, set())
        self.run_runs(ls, 40)
        self.assertNotEqual({row[2] for row in self.bundles("A")}, {0})

    def test_a_late_game_after_the_give_up_stays_an_idle_pad(self):
        a, b, c = ls = self.room3()
        self.run_runs([a, b], 30, hashes={"A": 1, "B": 1})
        self.advance(sb.LS_NO_SHOW_S + 5)
        self.run_runs([a, b], 30, hashes={"A": 1, "B": 1})
        self.assertIn(2, a.ls.relay.dead)
        self.run_runs([c], 40, hashes={"C": 2})                         # its game boots after all, out of step
        self.run_runs([a, b], 20, hashes={"A": 1, "B": 1})
        self.assertEqual({row[2] for row in self.bundles("A")}, {0})
        self.assertEqual(self.bundles("C"), [])                         # no bundles: it never joins mid-game
        self.assertIsNone(c.ls.sid)                                     # it goes back to the room
        r = a.ls.relay
        frame = max(f for f, row in r.hashes.items() if len(row) == 2)
        r.put_hash(2, frame, 2)                                         # a check of its that was still on its way
        self.assertEqual((r.desync, 2 in r.consoles), (0, False))

    def test_a_mister_loads_the_disc_again_once_and_the_seat_plays(self):
        a, b, c = ls = self.room3()
        launcher, shelf = self.mister()
        h = self.helper(c, launcher, shelf)
        h.game = BM                                                     # its switchboard said GO (room3)
        self.run_runs([a, b], 10)
        self.wait(sb.LS_BOOT_RETRY_S - 5, h)
        self.assertEqual(launcher.loads, 0)
        self.wait(10, h)
        self.assertEqual((launcher.loads, launcher.written), (1, ["/online/BM/BM.cue"]))
        call = h.new_call()                                             # the disc's switchboard is back
        self.assertEqual(self.hello_game(h, call, BM, DISC), sb.T_WELCOME)
        sid = c.ls.sid
        t, _, body = self.poll(h, call)
        self.assertEqual((t, c.ls.sid, body), (sb.T_START, sid, c.ls.boot.start_body))
        h.handle(call, sb.T_GO, 4, bytes([0]) + struct.pack(">I", BM))
        self.assertTrue(c.ls.active)
        self.run_runs([c], 10)
        self.run_runs(ls, 40)
        rows = self.bundles("A")
        self.assertGreater(len(rows), 30)
        self.assertNotEqual({row[2] for row in rows}, {0})              # C plays
        self.assertEqual(a.ls.relay.dead, set())
        self.wait(sb.LS_BOOT_RETRY_S * 2, h)
        self.assertEqual(launcher.loads, 1)

    def test_the_boot_retry_counts_from_go_not_from_the_sessions_start(self):
        a, b, c = ls = self.room3(count=10.0)                           # its GO comes 13 s into the session
        launcher, shelf = self.mister()
        h = self.helper(c, launcher, shelf)
        h.game = BM
        self.wait(sb.LS_BOOT_RETRY_S - 1, h)                            # 42 s after the start, 29 s after its GO
        self.assertEqual(launcher.loads, 0)
        self.wait(2, h)
        self.assertEqual(launcher.loads, 1)

    def test_the_discs_hello_pair_after_the_retry_still_gets_start(self):
        a, b, c = ls = self.room3()
        launcher, shelf = self.mister()
        h = self.helper(c, launcher, shelf)
        h.game = BM
        self.wait(sb.LS_BOOT_RETRY_S + 1, h)
        self.assertEqual(launcher.loads, 1)
        sid = c.ls.sid
        call = h.new_call()
        self.assertEqual(self.hello_game(h, call, BM, DISC), sb.T_WELCOME)
        self.assertEqual(self.hello_game(h, call, BM, DISC | sb.CAP_LOADS_DISCS), sb.T_WELCOME)   # the probe's HELLO
        t, _, body = self.poll(h, call)
        self.assertEqual((t, c.ls.sid, body), (sb.T_START, sid, c.ls.boot.start_body))

    def test_a_satiator_is_sent_load_again_once_its_switchboard_calls_back(self):
        a, b, c = ls = self.room3()
        h = self.helper(c)
        call = h.new_call()
        call["hello"], h.game, h.saturn_caps = True, BM, DISC | sb.CAP_LOADS_DISCS     # its switchboard said GO
        self.wait(sb.LS_BOOT_RETRY_S + 1, h)
        sid = c.ls.sid
        h.call_ended(call)                                              # its player resets the console
        self.assertEqual(c.ls.sid, sid)                                 # the session waits for it
        call = h.new_call()
        self.hello_game(h, call, 0, MENU)                               # the Satiator menu calls back
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)             # it reads its room first
        t, _, body = self.poll(h, call)
        self.assertEqual((t, struct.unpack(">I", body[:4])[0]), (sb.T_LOAD, BM))
        h.handle(call, sb.T_LOADING, 5, struct.pack(">IB", BM, 0))
        call = h.new_call()
        self.hello_game(h, call, 0, MENU)                               # the load failed: not sent round again
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)             # nor once it has read its room
        call = h.new_call()
        self.hello_game(h, call, BM, DISC | sb.CAP_LOADS_DISCS)
        self.assertEqual(self.poll(h, call)[0], sb.T_START)

    def mister_back_after(self, back):
        a, b, c = ls = self.room3()
        launcher, shelf = self.mister()
        h = self.helper(c, launcher, shelf)
        call = h.new_call()
        call["hello"], h.game = True, BM
        self.run_runs([a, b], 10)
        self.wait(sb.LS_BOOT_RETRY_S + 1, h)
        self.assertEqual(launcher.loads, 1)
        sid = c.ls.sid
        h.call_ended(call)                                              # load_core drops the call
        self.wait(back, h)                                              # core + disc boot + dial
        self.assertEqual(c.ls.sid, sid)
        call = h.new_call()
        self.hello_game(h, call, BM, DISC)
        t, _, body = self.poll(h, call)
        self.assertEqual((t, body), (sb.T_START, c.ls.boot.start_body))

    def test_a_mister_whose_call_drops_on_the_retry_gets_start_25s_later(self):
        self.mister_back_after(25)

    def test_a_mister_whose_call_drops_on_the_retry_gets_start_40s_later(self):
        self.mister_back_after(40)

    def satiator_back_after(self, back):
        a, b, c = ls = self.room3()
        h = self.helper(c)
        call = h.new_call()
        call["hello"], h.game, h.saturn_caps = True, BM, DISC | sb.CAP_LOADS_DISCS
        self.wait(sb.LS_BOOT_RETRY_S + 1, h)
        sid = c.ls.sid
        h.call_ended(call)                                              # its player resets the console
        self.wait(back, h)                                              # menu boot + Online + dial
        self.assertEqual(c.ls.sid, sid)
        call = h.new_call()
        self.hello_game(h, call, 0, MENU)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)             # it reads its room first
        t, _, body = self.poll(h, call)
        self.assertEqual((t, struct.unpack(">I", body[:4])[0]), (sb.T_LOAD, BM))

    def test_a_satiator_reset_slowly_after_the_retry_gets_load_25s_later(self):
        self.satiator_back_after(25)

    def test_a_satiator_reset_slowly_after_the_retry_gets_load_40s_later(self):
        self.satiator_back_after(40)

    def test_a_retried_seat_that_never_comes_back_is_still_let_go(self):
        a, b, c = ls = self.room3()
        launcher, shelf = self.mister()
        h = self.helper(c, launcher, shelf)
        call = h.new_call()
        call["hello"], h.game = True, BM
        self.wait(sb.LS_BOOT_RETRY_S + 1, h)
        h.call_ended(call)
        self.wait(50, h)
        call = h.new_call()                                             # back, then gone again before its GO
        self.hello_game(h, call, BM, DISC)
        h.call_ended(call)
        self.wait(sb.LS_NO_SHOW_S - 60, h)
        self.assertIsNotNone(c.ls.sid)
        self.wait(15, h)                                                # the wait counts from the retry
        self.assertIsNone(c.ls.sid)

    def test_a_console_back_without_the_retry_leaves_as_before(self):
        a, b, c = ls = self.room3()
        launcher, shelf = self.mister()
        h = self.helper(c, launcher, shelf)
        h.game = BM
        self.run_runs([c], 5)
        self.wait(sb.LS_BOOT_RETRY_S + 1, h)
        self.assertEqual(launcher.loads, 0)                             # its game ran: no retry
        self.hello_game(h, h.new_call(), BM, DISC)
        self.assertIsNone(c.ls.sid)

    def test_a_seat_is_given_up_on_at_ls_no_show_s(self):
        a, b, c = ls = self.room3()                                     # Bomberman
        self.run_runs([a, b], 20)
        with self.assertLogs(sb.log, "INFO") as logs:
            self.advance(sb.LS_NO_SHOW_S + 5)
            self.run_runs([a, b], 20)
        self.assertIn(2, a.ls.relay.dead)
        self.assertTrue(any("no sign of its console in 90 s" in m for m in logs.output))

    def edge2(self, game):
        """A and B in a --sync edge room playing game; both said GO."""
        a, b = self.group("A", "B", games=GAMES)
        for l in (a, b):
            l.sync = "edge"
            l._info_all()
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        self.advance(2.0)
        a.rooms.create()
        a.rooms.set_game(game)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        self.assertEqual(a.rooms.host_start.press()[0], 0)
        self.advance(1.0)
        for l in (a, b):
            l.set_local(game=game, where=sb.W_SWITCHBOARD, title=GAMES[game])
        self.advance(2.0)
        for l in (a, b):
            self.assertTrue(l.ls.boot.go(game), l.name)
            self.assertIsNotNone(l.ls.edge, l.name)
        return a, b

    def edge_unheard(self, game, secs):
        """--sync edge: B's helper never heard by the host (A) for secs while A plays; is B's seat dropped?"""
        a, b = self.edge2(game)
        for run in range(int(secs / 0.05)):
            a.ls.edge.heard.pop(1, None)
            a.ls.from_saturn(sb.ls_up(run, pad_of(0)(run), width=a.ls.width, v2=True, lead=LEAD))
            self.advance(0.05, dt=0.05)
        return a.ls.edge.gone(1)

    def test_with_sync_edge_a_seat_never_heard_is_waited_for_until_ls_no_show_s(self):
        self.assertFalse(self.edge_unheard(BM, sb.LS_NO_SHOW_S - 5))

    def test_with_sync_edge_a_seat_never_heard_is_dropped_after_ls_no_show_s(self):
        self.assertTrue(self.edge_unheard(BM, sb.LS_NO_SHOW_S + sb.LS_LOST_S + 2))

    # The no-show clock runs from the last sign of life of the seat's console (its GO, a reload, any byte from it), as
    # its helper reports it in LS_IN, not from the session's start
    def booting(self, c, secs, every=10, others=()):
        """secs (whole) with no first run from c, its Saturn sending a byte every `every` s (None: nothing) while the
        others run. Returns when its last byte went."""
        last = None
        for i in range(int(secs)):
            if every is not None and i % every == 0:
                c.ls.from_saturn(b"\0")
                last = self.clock()
            self.run_runs(list(others), 1)
            self.advance(0.95)
        return last

    def test_a_seat_booting_150_s_while_its_console_shows_life_is_waited_for(self):
        a, b, c = ls = self.room3()                                     # Bomberman: LS_NO_SHOW_S
        with self.assertLogs(sb.log, "INFO") as logs:
            self.booting(c, 150, others=(a, b))
        self.assertEqual(a.ls.relay.dead, set())
        said = [m for m in logs.output if "still booting" in m]
        self.assertEqual(len(said), 1, said)                            # once, when the old rule would have dropped it
        self.assertIn("C has no first run 9", said[0])
        self.run_runs([c], 20)
        self.run_runs(ls, 40)
        self.assertEqual(a.ls.relay.dead, set())
        self.assertNotEqual({row[2] for row in self.bundles("A")}, {0})  # C's pads play

    def test_a_seat_whose_console_goes_silent_is_given_up_on_the_bound_after_its_last_sign(self):
        a, b, c = ls = self.room3()
        last = self.booting(c, 61, others=(a, b))                       # its last byte 60 s in
        self.booting(c, last + sb.LS_NO_SHOW_S - 3 - self.clock(), every=None, others=(a, b))
        self.assertEqual(a.ls.relay.dead, set())
        with self.assertLogs(sb.log, "INFO") as logs:
            self.booting(c, 6, every=None, others=(a, b))
        self.assertIn(2, a.ls.relay.dead)
        self.assertTrue(any("no sign of its console in 90 s" in m for m in logs.output))
        self.assertIn("C didn't load - playing on without them", a.news.last[1])

    def test_an_older_seat_helper_is_judged_from_the_session_start_as_before(self):
        a, b, c = ls = self.room3()
        send = c._send

        def old(dtype, body, p):                                        # LS_IN without the life trailer (flags 08)
            if dtype == sb.D_LS_IN:                                     # and the ask's time after it (flags 10)
                body = bytearray(body[:-4])
                body[-16] &= ~0x18
            return send(dtype, bytes(body), p)
        c._send = old
        self.booting(c, sb.LS_NO_SHOW_S + 5, others=(a, b))
        self.assertIn(2, a.ls.relay.dead)

    def test_an_old_hook_silent_until_its_first_run_is_waited_for_the_bound_from_its_go(self):
        a, b, c = ls = self.room3()
        self.booting(c, sb.LS_NO_SHOW_S - 10, every=None, others=(a, b))
        self.run_runs([c], 20)                                          # its first run, nothing before it
        self.run_runs(ls, 40)
        self.assertEqual(a.ls.relay.dead, set())
        self.assertNotEqual({row[2] for row in self.bundles("A")}, {0})

    def test_a_reloaded_seats_boot_is_waited_for_from_its_new_go(self):
        a, b, c = ls = self.room3()
        launcher, shelf = self.mister()
        h = self.helper(c, launcher, shelf)
        call = h.new_call()
        call["hello"], h.game = True, BM
        self.run_runs([a, b], 10)
        self.wait(sb.LS_BOOT_RETRY_S + 1, h)
        self.assertEqual(launcher.loads, 1)
        h.call_ended(call)                                              # load_core drops the call
        self.wait(65, h)                                                # back past its first GO + LS_NO_SHOW_S
        call = h.new_call()
        self.hello_game(h, call, BM, DISC)
        self.assertEqual(self.poll(h, call)[0], sb.T_START)
        h.handle(call, sb.T_GO, 4, bytes([0]) + struct.pack(">I", BM))
        self.assertTrue(c.ls.active)
        for _ in range(6):                                              # its game boots 60 s from its new GO
            self.run_runs([a, b], 10)
            self.wait(9.5, h)
        self.assertEqual(a.ls.relay.dead, set())                        # ~160 s into the session
        self.run_runs([c], 10)
        self.run_runs(ls, 40)
        self.assertEqual(a.ls.relay.dead, set())
        self.assertNotEqual({row[2] for row in self.bundles("A")}, {0})

    def satiator_silent_after_go(self):
        a, b, c = ls = self.room3()
        h = self.helper(c)
        call = h.new_call()
        call["hello"], h.game, h.saturn_caps = True, BM, DISC | sb.CAP_LOADS_DISCS     # its switchboard said GO
        for _ in range(3):
            self.run_runs([a, b], 10)
            self.wait(sb.LS_BOOT_RETRY_S / 3 + 0.5, h)
        self.assertIsNotNone(c.ls.boot.retry)                           # retried: LOAD waits for its call back
        return a, b, c, h, call

    def test_a_silent_satiator_is_let_go_from_its_last_sign_not_its_deferred_retry(self):
        a, b, c, h, call = self.satiator_silent_after_go()
        for _ in range(10):                                             # hung in the CD player, its call still up
            self.run_runs([a, b], 10)
            self.wait(5, h)
        self.assertNotIn(2, a.ls.relay.dead)                            # ~88 s after the session's start
        for _ in range(4):
            self.run_runs([a, b], 10)
            self.wait(5, h)
        self.assertIn(2, a.ls.relay.dead)                               # by ~110 s, not the retry + 90 s

    def test_a_satiator_menu_calling_back_after_the_retry_is_life(self):
        a, b, c, h, call = self.satiator_silent_after_go()
        h.call_ended(call)
        self.wait(40, h)                                                # its player resets: the menu boots
        call = h.new_call()
        self.hello_game(h, call, 0, MENU)                               # ~72 s in: its menu calls back
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)             # it reads its room first
        self.assertEqual(self.poll(h, call)[0], sb.T_LOAD)
        h.handle(call, sb.T_LOADING, 5, struct.pack(">IB", BM, 0))
        h.call_ended(call)
        for _ in range(7):                                              # the disc boots slowly
            self.run_runs([a, b], 10)
            self.wait(4.5, h)
        self.assertNotIn(2, a.ls.relay.dead)                            # ~110 s in, 35 s after the call back
        call = h.new_call()
        self.hello_game(h, call, BM, DISC | sb.CAP_LOADS_DISCS)
        self.assertEqual(self.poll(h, call)[0], sb.T_START)

    def test_a_console_sending_bytes_is_not_loaded_again_until_it_goes_silent(self):
        a, b, c = ls = self.room3()
        launcher, shelf = self.mister()
        h = self.helper(c, launcher, shelf)
        h.game = BM
        for _ in range(6):
            c.ls.from_saturn(b"\0")
            self.wait(10, h)
        self.assertEqual(launcher.loads, 0)
        self.wait(sb.LS_BOOT_RETRY_S - 5, h)
        self.assertEqual(launcher.loads, 1)


class CancelledStart(test_rooms.Rooms):
    """A Satiator disc booted for a room start that was cancelled goes back to the menu (LOADING of LOBBY_PICK); the
    reason waits for the menu's first ROOM? instead of lapsing while the console resets and redials."""
    bm_room, on_disc = test_rooms.StartFlow.bm_room, test_rooms.StartFlow.on_disc
    helper = test_rooms.Saturn.helper

    def news_on(self, h, call, text=b"A cancelled the start"):
        t, _, body = sb.Decoder().feed(h.handle(call, sb.T_ROOM_Q, 40, b"\0"))[0]
        self.assertEqual(t, sb.T_ROOM)
        return text in body

    def cancelled(self, back, during=None):
        a, b = self.bm_room("A", "B")
        hb, cb = self.helper(b)
        a.rooms.host_start.press()
        self.on_disc(a, b)
        self.advance(1.0)
        self.assertEqual(a.rooms.host_start.decide(sb.DEC_CANCEL), (0, 0))
        self.advance(1.0)
        self.assertTrue(self.news_on(hb, cb))                       # what B's disc reads before it leaves
        if back:
            hb.handle(cb, sb.T_LOADING, 41, struct.pack(">IB", sb.LOBBY_PICK, 0))
        hb.call_ended(cb)
        self.advance(10.0, dt=1.0)                                  # SYSRES, Aether boots and redials
        if during:
            during(a)
        self.advance(30.0, dt=1.0)
        call = hb.new_call()
        hello = bytes([5]) + struct.pack(">II", MENU, 0) + bytes([2]) + b"AE"
        self.assertEqual(sb.Decoder().feed(hb.handle(call, sb.T_HELLO, 42, hello))[0][0], sb.T_WELCOME)
        return hb, call

    def test_the_reason_reaches_the_menu_the_disc_went_back_to(self):
        hb, call = self.cancelled(back=True)
        self.assertTrue(self.news_on(hb, call))
        self.assertTrue(self.news_on(hb, call))                     # read twice: still there
        self.advance(sb.NEWS_S + 1, dt=1.0)
        self.assertFalse(self.news_on(hb, call))                    # then it lapses as any news does

    def test_news_told_while_the_console_returns_waits_too(self):
        # the host's no-show line (Leaving.seat_left) told after B's LOADING of the menu
        hb, call = self.cancelled(back=True, during=lambda a: a.rooms.game_news(
            "C didn't load - playing on without them", "C didn't load: playing on"))
        self.assertTrue(self.news_on(hb, call, b"C didn't load"))
        self.advance(sb.NEWS_S + 1, dt=1.0)
        self.assertFalse(self.news_on(hb, call, b"C didn't load"))

    def test_without_the_return_the_news_lapses_as_before(self):
        hb, call = self.cancelled(back=False)
        self.assertFalse(self.news_on(hb, call))


class ResetButton(test_rooms.Rooms):
    """The console's RESET in a game started from a Satiator menu: the disc boots again without the menu's guard (no
    CAP_MENU_RETURN) and is sent back to the menu as after a game, once. No other disc is."""
    helper, poll, hello_game = test_switch.Loads.helper, Method.poll, Method.hello_game
    play = test_switch.Switch.play
    room3 = Leave.room3
    BARE = DISC & ~sb.CAP_MENU_RETURN | sb.CAP_SAVE             # the same disc after RESET, and any Lite disc
    BACK = struct.pack(">IB", sb.LOBBY_PICK, sb.LOAD_RETURN)
    BOOT_S = 35.0                                               # RESET to the disc's HELLO

    def fresh(self):
        self.tearDown()
        self.setUp()

    def launched(self, l, game=BM, menu=MENU, caps=DISC):
        """l's helper and call: the menu's HELLO, then the disc's it launched."""
        h = self.helper(l)
        h.our_games.from_saturn = dict(GAMES)
        self.hello_game(h, h.new_call(), 0, menu)
        call = h.new_call()
        self.hello_game(h, call, game, caps)
        return h, call

    def playing(self, l):
        """l's Saturn, launched from Aether, in the room's running game."""
        h = self.helper(l)
        h.our_games.from_saturn = dict(GAMES)
        call = h.new_call()
        call.update(hello=True, hello_game=BM, caps=DISC)
        h.game, h.saturn_caps, h.loads.from_menu, h.loads.menu_disc = BM, DISC, True, [BM, sb.RESET_LOADS]
        return h, call

    def gone(self, h, call, secs, kept=True):
        """Our Saturn falls silent, and secs pass; the call its disc speaks on next (kept: the same line)."""
        h.call_ended(call)
        h.set_presence(True)
        h.set_presence(False)
        if secs:
            self.advance(secs)
        return dict(h.new_call(), kept_line=True) if kept else h.new_call()

    def is_back(self, h, call, yes=True):
        t, _, body = self.poll(h, call)
        self.assertEqual(t == sb.T_LOAD and body[:5] == self.BACK, yes, (t, body))
        self.assertEqual(h.links.presence.returning, yes)

    def loading(self, h, call, bye=True):
        h.handle(call, sb.T_LOADING, 3, struct.pack(">IB", sb.LOBBY_PICK, 0))
        if bye:
            h.handle(call, sb.T_BYE, 4, bytes([sb.BYE_KEEP]))

    def my_games(self, h, call):
        body = bytes([1, 0, 1, 0, 1]) + struct.pack(">I", BM) + b"\x02SB"
        return sb.Decoder().feed(h.handle(call, sb.T_MY_GAMES, 5, body))[0][::2]

    def test_a_reset_disc_goes_back_to_its_menu_on_the_same_call_and_on_the_kept_line(self):
        for kept in (False, True):
            with self.subTest(kept=kept):
                self.fresh()
                (a,) = self.group("A", games=GAMES)
                h, call = self.launched(a)
                self.is_back(h, call, False)
                if kept:
                    call = self.gone(h, call, 200.0)            # however long: a power switch would have cut the line
                self.hello_game(h, call, BM, self.BARE)
                with self.assertLogs(sb.log, "INFO") as logs:
                    self.is_back(h, call)
                self.assertIn("our Saturn was RESET on %08X" % BM, "\n".join(logs.output))

    def test_a_redial_counts_only_soon_after_the_silence(self):
        for secs, yes in ((sb.RESET_REDIAL_S - 5, True), (sb.RESET_REDIAL_S + 5, False)):
            with self.subTest(secs):
                self.fresh()
                (a,) = self.group("A", games=GAMES)
                h, call = self.launched(a)
                call = self.gone(h, call, secs, kept=False)
                self.hello_game(h, call, BM, self.BARE)
                self.is_back(h, call, yes)

    def test_discs_no_satiator_menu_launched_are_never_sent_back(self):
        cases = {"a Lite disc": (MENU, self.BARE, BM),
                 "a disc another menu or a CD started": (MENU & ~sb.CAP_LOADS_DISCS, DISC, BM),
                 "another game's disc": (MENU, DISC, GH)}
        for name, (menu, caps, game) in cases.items():
            with self.subTest(name):
                self.fresh()
                (a,) = self.group("A", games=GAMES)
                h, call = self.launched(a, game, menu, caps)
                self.hello_game(h, call, BM, self.BARE)
                self.is_back(h, call, False)
                self.assertEqual(self.my_games(h, call), (sb.T_OK, bytes([0, 1])))
                self.assertEqual(h.our_games.from_saturn, {BM: "SB"})            # its library, as today

    def test_a_menu_or_a_goodbye_in_between_ends_it(self):
        (a,) = self.group("A", games=GAMES)
        h, call = self.launched(a)
        self.hello_game(h, call, 0, MENU)
        self.hello_game(h, call, BM, self.BARE)
        self.is_back(h, call, False)
        h, call = self.launched(a)
        h.handle(call, sb.T_BYE, 4, bytes([sb.BYE_KEEP]))               # back to the menu by itself
        call = self.gone(h, call, 0)
        self.hello_game(h, call, BM, self.BARE)
        self.is_back(h, call, False)

    def test_the_second_hello_that_found_the_satiator_is_no_reset(self):
        (a,) = self.group("A", games=GAMES)
        h, call = self.launched(a)
        self.hello_game(h, call, BM, DISC | sb.CAP_LOADS_DISCS)
        self.is_back(h, call, False)

    def test_a_leave_keeps_its_own_way_back(self):
        (a,) = self.group("A", games=GAMES)
        h, call = self.launched(a)
        a.presence.set_returning(True)
        self.assertFalse(h.launch.leave_to_room())
        call = self.gone(h, call, self.BOOT_S)
        with self.assertLogs(sb.log, "INFO") as logs:
            self.hello_game(h, call, BM, DISC)                          # its hook's reset kept the guard
            self.is_back(h, call)
        self.assertNotIn("RESET", "\n".join(logs.output))

    def test_a_disc_whose_menu_did_not_load_keeps_its_own_lobby(self):
        for bye in (True, False):                                       # False: its goodbye was lost on the line
            with self.subTest(bye=bye):
                self.fresh()
                (a,) = self.group("A", games=GAMES)
                h, call = self.launched(a)
                self.hello_game(h, call, BM, self.BARE)
                self.is_back(h, call)
                self.loading(h, call, bye)
                call = self.gone(h, call, 20.0)
                self.hello_game(h, call, BM, self.BARE)
                self.my_games(h, call)
                self.is_back(h, call, False)
                self.assertEqual(h.our_games.from_saturn, {BM: "SB"})

    def test_a_disc_that_never_takes_the_load_keeps_its_own_lobby(self):
        (a,) = self.group("A", games=GAMES)
        h, call = self.launched(a)
        for n in range(sb.RESET_LOADS):
            if n % 2 == 0:                                              # it comes back again and again, too
                self.hello_game(h, call, BM, self.BARE)
            self.is_back(h, call)
        self.is_back(h, call, False)
        self.hello_game(h, call, BM, self.BARE)
        self.is_back(h, call, False)

    def test_its_one_game_does_not_replace_the_cards_list(self):
        (a,) = self.group("A", games=GAMES)
        h, call = self.launched(a)
        self.hello_game(h, call, BM, self.BARE)
        self.assertEqual(self.my_games(h, call), (sb.T_OK, bytes([0, 1])))
        self.assertEqual(h.our_games.from_saturn, GAMES)

    def reset_in_the_game(self, i):
        """Console i of three is RESET in the running game; its seat, and what the others see, until Aether is back."""
        ls = self.room3()
        l, others = ls[i], [x for j, x in enumerate(ls) if j != i]
        h, call = self.playing(l)
        self.play(ls, 40)
        LeaveQuiet.alive(self, l)
        self.until(lambda: l.ls.sid is None, sb.LS_QUIET_S + 1, "its silence ends its game")
        call = self.gone(h, call, self.BOOT_S)
        self.assertEqual(others[0].ls.sid is not None, i != 0)          # the others play on without a guest
        self.assertEqual(self.hello_game(h, call, BM, self.BARE), sb.T_WELCOME)
        self.is_back(h, call)
        self.assertEqual(l.news.now()[1], "Reset pressed: back to the room")
        self.advance(1.0)
        for x in others:
            self.assertEqual(x.view.status_of(l.hid)[0], sb.W_RETURNING, x.name)
        self.loading(h, call)
        call = self.gone(h, call, 0)
        end = self.clock() + 2 * sb.GONE_LEAVE_S - 40                   # a slow way back, within LOAD_HOLD_S
        while self.clock() < end:
            self.advance(5.0)
            for x in ls:
                self.assertEqual(x.rooms.room().seat_of(l.hid), i, x.name)
                self.assertEqual(x.rooms.room().host, ls[0].hid, x.name)
        self.hello_game(h, call, 0, MENU)
        self.assertEqual(self.poll(h, call)[0], sb.T_STATE)
        self.assertFalse(l.presence.returning)
        self.assertEqual(l.rooms.room().seat_of(l.hid), i)
        self.advance(1.0)
        self.assertEqual(l.news.now()[1],         # held for the menu; the host's word on a guest comes after it
                         "B is back" if i else "Reset pressed: back to the room")
        self.assertEqual(h.our_games.from_saturn, GAMES)

    def test_a_guest_reset_in_the_game_is_back_in_its_seat_and_the_others_play_on(self):
        self.reset_in_the_game(1)

    def test_a_host_reset_in_the_game_is_back_in_its_seat(self):
        self.reset_in_the_game(0)


class Feed(unittest.TestCase):
    def test_the_leave_pad_never_goes_on_and_the_rest_are_idle(self):
        f = sb.LsFeed(0, 2, 4)
        got = f.feed(b"".join(sb.ls_up(r, pad_of(0)(r), 0, v2=True, lead=LEAD) for r in range(3)))
        self.assertEqual(got, [(r + 4, pad_of(0)(r)) for r in range(3)])
        got = f.feed(sb.ls_up(3, 0x0F, 0, v2=True, lead=LEAVE) + sb.ls_up(5, 0x3B, 0, v2=True, lead=LEAD))
        self.assertEqual(got, [(7, 0), (8, 0), (9, 0)])
        self.assertTrue(f.leaving)

    def test_only_a_current_runs_packet_releases_the_leave(self):
        t = [0.0]
        f = sb.LsFeed(0, 2, 4, clock=lambda: t[0])
        f.feed(sb.ls_up(0, 0, 0, v2=True, lead=LEAD) + sb.ls_up(1, 0x0F, 0, v2=True, lead=LEAVE))
        self.assertTrue(f.leave_held(t[0]))
        f.feed(sb.ls_up(0, 0, 0, v2=True, lead=LEAD))                  # a keepalive's old run: pad 0
        self.assertTrue(f.leave_held(t[0]))
        f.feed(sb.ls_up(2, 0x0F, sb.LS_STALL, v2=True, lead=LEAVE))
        t[0] = sb.LS_LEAVE_HOLD_S
        self.assertFalse(f.leave_held(t[0]))
        t[0] = 0.0
        f.feed(sb.ls_up(3, 0, 0, v2=True, lead=LEAD))
        self.assertFalse(f.leave_held(t[0]))
        self.assertTrue(f.leaving)


if __name__ == "__main__":
    unittest.main()
