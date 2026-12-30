#!/usr/bin/env python3
"""In a running lockstep game the lobby and the rooms are looked over 10 times a second, not in every pass of the main
loop; whatever is to be answered at once still is.  /usr/bin/python3 -m unittest -v test_chores"""

import types
import unittest

import test_edge_checks
import test_edge_pass

sb = test_edge_checks.sb
BM = test_edge_checks.BM


def counted(l):
    """The times l's chores ran, as they come."""
    ran, real = [], l._chores
    l._chores = lambda now: (ran.append(now), real(now))[1]
    return ran


class InARoom(test_edge_checks.Game):
    def pass_of(self, l, dt=0.001):
        self.clock.t += dt
        l.on_readable(l.udp)
        l.tick()

    def played(self, mode=None, names=("A", "B", "C")):
        ls = self.game(names, mode=mode)
        self.play(3)
        self.assertEqual(ls[0].rooms.room().phase, sb.PH_PLAYING)
        return ls

    def rate(self, mode):
        ls = self.played(mode)
        for l in ls:
            l.sock.inbox.clear()
            l.tick()
            ran, t = counted(l), self.clock.t
            for _ in range(95):                     # nothing comes: only the clock runs
                self.pass_of(l, 0.005)
            self.assertLessEqual(len(ran), 5, l.name)
            self.assertGreaterEqual(len(ran), 4, l.name)
            self.assertLessEqual(max(b - a for a, b in zip([t] + ran, ran)), sb.CHORES_S + 0.0051)
        a = ls[0]
        self.assertIsNotNone(a.ls.leaving.stop_all(sb.LOBBY_PICK, None))    # the game stops: every pass from here on
        ran = counted(a)
        for _ in range(20):
            self.pass_of(a)
        self.assertEqual(len(ran), 20)
        self.play(5)
        self.assertIsNone(a.ls.sid)
        ran = counted(a)
        for _ in range(20):
            self.pass_of(a)
        self.assertEqual(len(ran), 20)

    def test_ten_times_a_second_in_a_per_player_game_and_every_pass_otherwise(self):
        self.rate(None)

    def test_and_in_an_adaptive_one(self):
        self.rate(sb.DM_ADAPTIVE)

    def at_once(self, l, what, act):
        l.sock.inbox.clear()
        self.pass_of(l)
        self.pass_of(l)
        ran = counted(l)
        self.pass_of(l)
        self.assertEqual(ran, [], what)                 # one had just run
        act()
        self.pass_of(l)
        self.assertEqual(len(ran), 1, what)

    def test_what_is_to_be_answered_is_answered_in_the_same_pass(self):
        ls = self.played()
        a, b, c = ls
        self.at_once(a, "a member's INFO", b._info_all)
        self.at_once(a, "a member asks for something", lambda: b._send(sb.D_ROOM_REQ, bytes(12), b.peers[a.hid]))
        self.at_once(b, "the host changes the room", lambda: a.rooms._changed(a.rooms.room()))
        self.at_once(a, "our own player does", lambda: a.rooms.game_news("x", "x"))
        self.at_once(a, "our Saturn's menu", lambda: a.set_local(where=sb.W_AWAY))
        self.at_once(a, "our Saturn went away", lambda: a.presence.set_here(not a.presence.here))
        self.at_once(a, "the matchmaker answers", lambda: a.on_readable(a.wake_r))
        self.at_once(a, "a player goes silent", lambda: setattr(a.peers[c.hid], "last_rx", self.clock.t - sb.LOSS_S - 1))
        self.at_once(a, "and is heard again", lambda: c._send(sb.D_LS_EDGE, sb.struct.pack(">I", 1), c.peers[a.hid]))
        self.at_once(a, "a player hangs up", lambda: c._bye(c.peers[a.hid]))

    def test_the_games_own_packets_are_no_reason_to_look(self):
        a, b, _ = self.played()
        for dtype in (sb.D_LS_EDGE, sb.D_LS_IN):
            a.sock.inbox.clear()
            self.pass_of(a)
            self.pass_of(a)
            ran = counted(a)
            for _ in range(5):
                b._send(dtype, sb.struct.pack(">I", 1), b.peers[a.hid])
                self.pass_of(a)
            self.assertEqual(ran, [], dtype)

    def test_the_next_wait_ends_at_the_next_look_and_never_spins(self):
        a = self.played()[0]
        ran, waits, end = counted(a), [], self.clock.t + 1.0
        a.ls._saturn_quiet = lambda now: False
        a.ls.next_due = lambda: 0.07                    # else the lockstep's own 0.05 s is always the nearer
        while self.clock.t < end:
            due = a.next_due()
            waits.append(due)
            self.assertLessEqual(self.clock.t + due, max(a.chores_t, self.clock.t) + 1e-9)
            self.pass_of(a, due)
        self.assertLess(len(waits), 60)
        self.assertLess(sum(1 for x in waits if x == 0), 3)
        self.assertLessEqual(max(y - x for x, y in zip(ran, ran[1:])), sb.CHORES_S + 1e-6)

    def test_a_member_gone_for_good_leaves_the_room_on_time(self):
        ls = self.played()
        a, b, c = ls
        lost = None
        while c.hid in a.rooms.room().members:
            for x in self.cons[:2]:
                x.tick()
            self.step(0.02, skip=(c,))
            if lost is None and a.peers[c.hid].state == "lost":
                lost = self.clock.t
            self.assertLess(self.clock.t, 1e9 if lost is None else lost + sb.ROOM_LOST_S + 0.2)
        self.assertGreaterEqual(self.clock.t, lost + sb.ROOM_LOST_S)
        self.assertLessEqual(self.clock.t, lost + sb.ROOM_LOST_S + sb.CHORES_S + 0.021)


class InTheServer(test_edge_pass.test_links.LinkTest):
    server, wake, rows, far_runs = (getattr(test_edge_pass.Pass, k) for k in ("server", "wake", "rows", "far_runs"))

    def test_the_page_and_ctl_are_answered_in_the_pass_that_reads_them(self):
        srv = self.server(True)
        idle = types.SimpleNamespace(on_event=lambda *a: None, tick=lambda: None, pump=lambda: None, next_due=lambda: None)
        srv.web = srv.debug = idle
        self.wake(self.us.udp)
        ran = counted(self.us)
        for part, n in (("web", 1), ("ctl", 1), (None, 0)):
            del ran[:]
            self.far_runs(1)
            srv.sel.select = lambda timeout: [(types.SimpleNamespace(fileobj=self.us.udp if part is None else object(),
                                                                    data=part and (part, None)), 1)]
            srv.step(0)
            self.assertEqual(len(ran), n, part)


if __name__ == "__main__":
    unittest.main()
