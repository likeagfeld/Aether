#!/usr/bin/env python3
"""A room whose host only watches: the game ends for everyone once nobody plays it, a watcher may take the last player's
place first, and a player that sends pads far too fast holds nobody up.
Simulated internet (test_rooms) and real helpers.  /usr/bin/python3 -m unittest -v test_watch_host"""

import ctypes
import os
import re
import socket
import threading
import time
import unittest

import test_e2e
import test_games
import test_rooms
from test_edge_end import LEAD, Console
from test_lockstep import LsSaturn, pad_of

sb = test_rooms.sb
BM = test_rooms.BM
OVER = "the game is over for everyone"
EMPTY_S = getattr(sb, "LS_EMPTY_S", 5.0)            # a helper from before them is judged by these tests too
HANDOVER_S = getattr(sb, "LS_HANDOVER_S", 30.0)
BUNDLE_FPS = getattr(sb, "LS_BUNDLE_FPS", 120.0)
BURST = getattr(sb, "LS_BUNDLE_BURST", 128)
IN_S = getattr(sb, "LS_IN_S", 300.0)


class Hung(BaseException):
    """The helper never came back. Not an Exception: its handlers would catch it and hang again."""


class Room(test_rooms.Rooms):
    HANG_S = 20         # of this process's own time, so a busy machine is no hang

    def setUp(self):
        super().setUp()

        done, until, me = threading.Event(), time.process_time() + self.HANG_S, threading.get_ident()

        def watch():                    # a thread, not a timer signal: Windows has none
            while not done.wait(0.25):
                if time.process_time() > until:
                    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(me), ctypes.py_object(Hung))
                    return
        w = threading.Thread(target=watch, daemon=True)
        w.start()
        self.addCleanup(w.join)
        self.addCleanup(done.set)

    def room(self, players, watchers=1, edge=False, ready=None, go=None):
        """A (the host) and watchers - 1 more watch; `players` play. ready: the names whose disc's switchboard comes
        up; go: those whose game starts (None: all)."""
        names = "ABCDE"[:players + watchers]
        self.ls = ls = self.group(*names)
        self.players, self.watchers = ls[1:players + 1], ls[:1] + ls[players + 1:]
        for l in ls:
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        a = self.a = ls[0]
        a.rooms.create()
        a.rooms.set_game(BM)
        if edge:
            a.rooms.set_delay_mode(sb.DM_EDGE)
        self.advance(2.5)
        for l in ls[1:]:
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == len(ls), 5, "joined")
        for l in self.watchers:
            a.rooms.seat(l.hid, None)
        for i, l in enumerate(self.players):
            a.rooms.seat(l.hid, i)
        self.begin(ready, go)
        self.assertEqual(a.ls.edge is not None, edge)

    def begin(self, ready=None, go=None):
        a = self.a
        self.assertEqual(a.rooms.host_start.press(), (0, len(self.players)))
        self.advance(1.0)
        up = [l for l in self.ls if ready is None or l.name in ready]
        for l in up:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD)
        if len(up) < len(self.ls):
            self.advance(sb.START_LOAD_S + 1, dt=0.5)
            self.assertEqual(a.rooms.host_start.decide(sb.DEC_GO)[0], 0)
        self.advance(2.0)
        self.cons = {}
        for l in up:
            if (go is None or l.name in go) and l.ls.sid is not None:
                self.assertTrue(l.ls.boot.go(BM), l.name)
                src = (self.players + self.watchers).index(l)
                self.cons[l.name] = Console(l, src, len(self.players))

    def play(self, secs, skip=(), until=None):
        end = self.clock.t + secs
        while self.clock.t < end and not (until and until()):
            for l in self.ls:
                if l.name in self.cons and l not in skip:
                    self.cons[l.name].tick(max_runs=3)
            self.advance(0.05, dt=0.05, skip=skip)

    def leave(self, l):
        """l's player presses A+B+C+Start and its hook resets the console."""
        c = self.cons[l.name]
        l.ls.from_saturn(sb.ls_up(c.sent, 0, lead=LEAD | sb.LS_LEAD_LEAVE))
        c.quiet = True

    def assert_over(self, logs, back, news):
        """The game ended once for everyone and `back` are in the room, idle; then the room plays another."""
        a = self.a
        self.assertEqual([l.name for l in self.ls if l.ls.sid is not None], [])
        self.assertEqual(sum(OVER in x for x in logs.output), 1)
        for l in back:
            self.assertIn(a.hid, l.rooms.room().members, l.name)
            self.assertEqual(l.rooms.room().phase, sb.PH_IDLE, l.name)
            self.assertIn(news, l.news.last[1], l.name)
        for l in back:
            if l.name in self.cons and not self.cons[l.name].quiet:
                self.assertIsNotNone(self.cons[l.name].reset_at, "%s's console is sent back" % l.name)
        gone = [l for l in self.ls if l not in back]
        self.advance(sb.LOSS_S + sb.ROOM_LOST_S + 2, skip=gone)
        self.advance(sb.NEWS_S)
        for l in self.ls:                       # those that dropped are back in the lobby, and join again
            l.set_local(game=0, where=sb.W_SWITCHBOARD, partner=sb.NO_HID)
        self.advance(60, dt=0.5)
        out = [l for l in self.ls if l.hid not in a.rooms.room().members]
        for _ in out:                           # the room they went on with once ours was out of their hearing
            for l in out:
                if l.rooms.room() is not None:
                    l.rooms.leave()
            self.advance(1.0)
        for l in self.ls:
            if l in out:
                self.until(lambda: self.room_of(l, a) is not None, 30, "the room is listed")
                self.assertEqual(l.rooms.join(self.room_of(l, a).rid), (0, 0))
                self.advance(1.0)
        self.players, self.watchers = self.ls[:2], self.ls[2:]
        for l in self.ls:
            a.rooms.seat(l.hid, None)
        for i, l in enumerate(self.players):
            self.assertEqual(a.rooms.seat(l.hid, i), (0, 0))
        self.begin()
        self.play(3)
        self.assertGreater(min(c.run for c in self.cons.values()), 60, "the next game runs")


class NobodyPlays(Room):
    def leaves(self, players, edge=False):
        self.room(players, edge=edge)
        self.play(3)
        with self.assertLogs(sb.log, "INFO") as logs:
            for l in self.players:
                self.leave(l)
            self.play(sb.LS_LEAVE_GONE_S + 1)
            self.assertIsNotNone(self.a.ls.sid, "a watcher has a moment to take the place")
            self.assertEqual(self.a.rooms.room().news[1], "%s left: nobody plays" % self.players[-1].name)
            at = self.a.ls.relay.next
            self.play(1)
            if not edge:
                self.assertEqual(self.a.ls.relay.next, at, "no frame is released with nobody playing")
            self.play(EMPTY_S + sb.LS_STOP_S + 1, until=lambda: self.a.ls.sid is None)
            self.play(1)
        self.assert_over(logs, self.ls, "%s left - the game is over" % self.players[-1].name)

    def drops(self, players, edge=False):
        self.room(players, edge=edge)
        self.play(3)
        with self.assertLogs(sb.log, "INFO") as logs:
            self.play(sb.LS_LOST_S + EMPTY_S + sb.LS_STOP_S + 1, skip=self.players, until=lambda: self.a.ls.sid is None)
            self.assertIsNone(self.a.ls.sid)
            self.play(sb.LOSS_S + 5)            # their helpers are heard again: the session is not
        self.assert_over(logs, self.ls[:1], "left - the game is over")

    def test_the_one_player_leaves(self):
        self.leaves(1)

    def test_both_players_leave(self):
        self.leaves(2)

    def test_per_player_the_one_player_leaves(self):
        self.leaves(1, edge=True)

    def test_per_player_both_players_leave(self):
        self.leaves(2, edge=True)

    def test_the_one_player_drops(self):
        self.drops(1)

    def test_both_players_drop(self):
        self.drops(2)

    def test_per_player_both_players_drop(self):
        self.drops(2, edge=True)

    def ends_in(self, edge):
        """Both players' helpers fall silent: the seconds from the last of them given up on to the end."""
        self.room(2, edge=edge)
        self.play(3)
        a = self.a
        self.play(sb.LS_LOST_S + 2, skip=self.players, until=lambda: not a.ls._players())
        self.assertEqual(a.ls._players(), [])
        t = self.clock.t
        with self.assertLogs(sb.log, "INFO") as logs:
            self.play(60, skip=self.players, until=lambda: a.ls.sid is None)
        self.assertFalse([x for x in logs.output if "did not reach frame" in x])
        return self.clock.t - t

    def test_the_end_waits_for_no_console_that_dropped(self):
        self.assertLess(self.ends_in(False), EMPTY_S + 1)

    def test_per_player_the_end_waits_for_no_console_that_dropped(self):
        self.assertLess(self.ends_in(True), EMPTY_S + 3)        # the stop frame is sb.EDGE_AHEAD runs off

    def stop_waits(self, edge):
        """A stop with everybody there waits for the console that is behind."""
        self.room(2, edge=edge)
        self.play(3)
        slow = self.cons.pop("C")
        self.a.ls.leaving.stop_all(sb.LOBBY_PICK, None)
        self.play(4)
        self.assertIsNotNone(self.a.ls.sid, "C has not reached the stop frame")
        self.cons["C"] = slow
        self.play(3, until=lambda: self.a.ls.sid is None)
        self.assertIsNone(self.a.ls.sid)

    def test_a_stop_waits_for_every_console_there(self):
        self.stop_waits(False)

    def test_per_player_a_stop_waits_for_every_console_there(self):
        self.stop_waits(True)

    def never_loads(self, players):
        """The host starts without them: nobody is left to play."""
        with self.assertLogs(sb.log, "INFO") as logs:
            self.room(players, ready="A")
            self.play(3)
        self.assert_over(logs, self.ls, "The start stopped: nobody to play")

    def never_runs(self, players):
        """Their Saturns said GO and showed no life since."""
        with self.assertLogs(sb.log, "INFO") as logs:
            self.room(players)
            for l in self.players:
                self.cons[l.name].quiet = True
            self.play(sb.LS_NO_SHOW_S - 10)
            self.assertIsNotNone(self.a.ls.sid)
            self.play(10 + EMPTY_S + 4, until=lambda: self.a.ls.sid is None)
            self.play(1)
        self.assert_over(logs, self.ls, "the game is over")

    def test_the_one_player_never_loads(self):
        self.never_loads(1)

    def test_neither_player_loads(self):
        self.never_loads(2)

    def test_the_one_players_game_never_runs(self):
        self.never_runs(1)

    def test_neither_players_game_runs(self):
        self.never_runs(2)


class PlayGoesOn(Room):
    def goes_on(self, secs=20):
        a = self.a
        was = {n: c.run for n, c in self.cons.items() if not c.quiet}
        self.play(secs)
        self.assertIsNotNone(a.ls.sid)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        for n, run in was.items():
            self.assertGreater(self.cons[n].run, run + 30 * secs / 2, n)

    def takes_the_place(self, edge):
        self.room(1, watchers=2, edge=edge)
        self.play(3)
        self.leave(self.players[0])
        self.play(sb.LS_LEAVE_GONE_S + 2)
        self.assertEqual(self.a.rooms.seat(self.watchers[1].hid, 0), (0, 0))
        self.goes_on()

    def port_between_players(self, edge):
        """The room's host takes the one player out and, a while later, gives its port to another."""
        self.room(1, watchers=2, edge=edge)
        self.play(3)
        self.assertEqual(self.a.rooms.seat(self.players[0].hid, None), (0, 0))
        self.play(EMPTY_S + 5)
        self.assertEqual(self.a.rooms.seat(self.watchers[1].hid, 0), (0, 0))
        self.goes_on()

    def test_a_watcher_takes_the_last_players_place(self):
        self.takes_the_place(False)

    def test_per_player_a_watcher_takes_the_last_players_place(self):
        self.takes_the_place(True)

    def test_a_port_empty_for_a_while_between_two_players_ends_nothing(self):
        self.port_between_players(False)

    def test_per_player_a_port_empty_for_a_while_between_two_players_ends_nothing(self):
        self.port_between_players(True)

    def test_a_game_whose_every_port_stays_empty_is_over(self):
        self.room(1, watchers=2)
        self.play(3)
        with self.assertLogs(sb.log, "INFO") as logs:
            self.a.rooms.seat(self.players[0].hid, None)
            self.play(HANDOVER_S + 4, until=lambda: self.a.ls.sid is None)
            self.play(1)
        self.assert_over(logs, self.ls, "Nobody is playing - the game is over")

    def test_one_of_two_players_stays(self):
        self.room(2)
        self.play(3)
        self.leave(self.players[0])
        self.goes_on()
        self.assertIn("idle pad", self.a.news.last[1])


class Guard(unittest.TestCase):
    def relay(self, dead=(), ports=None):
        r = sb.LsRelay(2, 4, width=1, sources=3)
        for f in range(4, 40):
            for s in (0, 1):
                r.put(s, f, 0)
        r.emit()
        r.dead.update(dead)
        if ports:
            r.remap(ports)
        return r

    def test_no_frame_is_released_with_nobody_playing(self):
        for r in (self.relay(dead=(0, 1)), self.relay(ports=[None, None]), self.relay(ports=[None, 1], dead=(1,))):
            r.hold = r.next + 1000              # what ends the loop without the guard
            self.assertEqual(r.emit(), [])

    def test_a_check_of_a_run_far_ahead_is_not_kept(self):
        r = self.relay()
        for i in range(5000):
            r.put_hash(1, r.next + 4 * i, 7)
        self.assertLessEqual(len(r.hashes), sb.LS_KEEP // 4)

    def test_a_recording_needs_no_player(self):
        r = sb.LsRelay(2, 4, width=1, sources=3)
        r.replay = [b"\1\2"] * 10
        r.dead.update((0, 1))
        self.assertEqual(r.emit(), list(range(10)))


class Flood(Room):
    PADS_S, SECS = 2000, 6

    def flood(self, edge=False, deaf=()):
        """B sends 2,000 pads a second; A (the host) and C watch and run at 60; C's helper hears nothing in the steps
        `deaf`. Returns the frames bundled."""
        self.room(1, watchers=2, edge=edge)
        a, (b,), c = self.a, self.players, self.watchers[1]
        self.play(1)
        run, runs, late = self.cons["B"].sent, {}, 0
        cons = [self.cons["A"], self.cons["C"]]
        relay, t0, at = a.ls.relay, self.clock.t, a.ls.relay.next
        self.took, self.held = 0.0, {}
        for i in range(self.SECS * 60):
            for _ in range(self.PADS_S // 300):
                b.ls.from_saturn(b"".join(sb.ls_up(run + k, pad_of(0)(run + k), lead=LEAD) for k in range(5)))
                run += 5
            for x in cons:
                x.tick(max_runs=1)
            t = time.process_time()
            self.advance(1 / 60.0, dt=1 / 60.0, skip=(c,) if i in deaf else ())
            self.took = max(self.took, time.process_time() - t)
            held = dict(bundles=len(relay.bundles), pads=len(relay.pads), hashes=len(relay.hashes))
            self.held = {k: max(v, self.held.get(k, 0)) for k, v in held.items()}
        self.secs = self.clock.t - t0
        for x in cons:
            self.assertGreater(x.run, 60 * self.SECS * 0.9, "%s is fed on time" % x.l.name)
        n = min(len(x.frames) for x in cons)
        self.assertEqual(cons[0].frames[:n], cons[1].frames[:n])
        self.assertIsNotNone(b.ls.sid, "the fast player is not thrown out")
        self.assertEqual(relay.dead, set())
        return relay.next - at

    def test_a_flood_is_bundled_at_no_more_than_the_hosts_rate_and_nobody_waits(self):
        n = self.flood()
        a, c = self.a, self.watchers[1]
        self.assertLessEqual(n, BURST + BUNDLE_FPS * self.secs + 1)
        self.assertGreater(n, 60 * self.SECS)
        self.assertLessEqual(self.held["bundles"], sb.LS_KEEP)
        self.assertLessEqual(self.held["pads"], sb.LS_KEEP)
        self.assertLessEqual(self.held["hashes"], 2 * sb.LS_KEEP)
        for l in (a, c):
            f = l.ls.feed
            self.assertLessEqual(len(f.bundles), f.have - f.run + sb.LS_KEEP, "only what %s may still ask for" % l.name)
            self.assertGreaterEqual(f.have, a.ls.relay.next - 32, "%s lost no frame" % l.name)
        self.assertLess(self.took, 0.25, "one step of the helpers")

    def test_a_watcher_that_misses_the_start_of_a_flood_loses_no_frame(self):
        self.flood(deaf=range(45))
        self.assertGreaterEqual(self.watchers[1].ls.feed.have, self.a.ls.relay.next - 32)

    def test_per_player_a_flood_goes_no_further_than_the_hosts_own_runs(self):
        self.flood(edge=True)
        e = self.a.ls.edge
        self.assertLessEqual(e.next_rel, self.a.ls.feed.run + sb.EDGE_AHEAD + 1)
        self.assertLessEqual(max(len(p) for p in e.pads), sb.EDGE_FAR + 3 * sb.LS_KEEP)
        self.assertLess(self.took, 0.25, "one step of the helpers")

    def test_a_burst_after_a_stall_is_played_at_once(self):
        self.room(1)
        self.play(3)
        a, b = self.a, self.players[0]
        a.ls.bundles.pace.left = 0.0
        self.play(2)                                # at 60 runs a second the credit is back
        at = a.ls.relay.next
        b.ls.from_saturn(b"".join(sb.ls_up(r, 0, lead=LEAD) for r in range(b.ls.feed.run + 1, b.ls.feed.run + 61)))
        self.advance(0.05, dt=0.05)
        self.assertGreaterEqual(a.ls.relay.next, at + 55)

    def test_a_saturn_far_behind_costs_no_more_per_frame(self):
        def cost(n):
            f = sb.LsFeed(0, 2, 4)              # its game never ran: every bundle is kept for it
            for i in range(n):
                f.add(i, b"\0\0")
            t = time.process_time()
            for i in range(n, n + 200):
                f.add(i, b"\0\0")
            return time.process_time() - t
        few, many = min(cost(100) for _ in range(3)), min(cost(20000) for _ in range(2))
        self.assertLess(many, 10 * few + 0.002)


class Reads(test_rooms.Rooms):
    def test_a_socket_that_never_empties_gives_the_saturn_its_turn(self):
        l = self.make("A")
        got = []

        class Endless:
            def close(self):
                real.close()

            def recvfrom(self, n):
                got.append(n)
                if len(got) > 5000:
                    raise BlockingIOError()
                return b"junk", ("203.0.113.9", 9)
        l.on_readable(l.udp)
        real, l.udp = l.udp, Endless()
        l.on_readable(l.udp)
        self.assertLessEqual(len(got), getattr(sb, "UDP_READS", 64))

    def test_a_peers_pads_past_the_rate_are_as_lost_ones(self):
        a, b = self.group("A", "B")
        a.ls = ls = sb.Lockstep(a)
        ls.sid, seen = 1, []
        ls.bundles.on_pads = lambda p, body: seen.append(p)
        ls._on_end = None
        p = a.peers[b.hid]
        for _ in range(2000):
            ls.on_datagram(sb.D_LS_IN, p, b"")
        self.assertEqual(len(seen), IN_S)
        self.clock.t += 0.5
        for _ in range(2000):
            ls.on_datagram(sb.D_LS_IN, p, b"")
        self.assertEqual(len(seen), IN_S * 1.5)


class FloodE2E(test_rooms.E2E):
    """Real helpers: the host's Saturn watches, one player floods, a member of the room stays in the lobby."""

    test_a_public_room_starts_three_seats_and_a_watcher_in_one_lockstep_game = None

    def test_the_hosts_saturn_and_the_room_are_answered_through_a_flood(self):
        games = os.path.join(self.dir, "online")
        test_games.make_disc(os.path.join(games, "SBBM"), "SBBM", BM, "SATURN BOMBERMAN")
        hs, ss = [], []
        for i, nm in enumerate(("HOST", "FAST", "LOBBY")):
            h = test_e2e.HelperProc("w%d" % i, self.dir, self.mm, self.stun, nm, self.lan + ["--games", games],
                                    udp=self.ports[i])
            self.helpers.append(h)
            hs.append(h)
            ss.append(test_e2e.LobbySaturn(h, 0, b"SATURN ONLINE", keep=True, ver=sb.STATUS_SATURN_VERSION))
            self.saturns.append(ss[-1])
        for s in ss:
            self.rooms(s)
        self.wait(lambda: all(len(s.state()[0]) == 2 for s in ss), 60, "all linked", hs[0])
        self.assertEqual(self.room_do(ss[0], sb.RO_CREATE, 0)[0], 0)
        self.assertEqual(self.room_do(ss[0], sb.RO_GAME, 0, BM)[0], 0)
        room = self.wait(lambda: self.rooms(ss[1]), 10, "the room is listed", hs[0])[0]
        self.assertEqual(self.room_do(ss[1], sb.RO_JOIN, room["handle"], 0)[0], 0)
        self.wait(lambda: len(self.seat_rows(ss[0])) == 2, 10, "FAST joined", hs[0])
        self.assertEqual(self.room_do(ss[0], sb.RO_SEAT, sb.SEAT_NONE)[0], 0)
        self.assertEqual(self.room_do(ss[1], sb.RO_SEAT, 0)[0], 0)
        self.wait(lambda: sorted(self.seat_rows(ss[0])) == [("FAST", 0), ("HOST", sb.SEAT_NONE)], 10, "seated", hs[0])
        self.assertEqual(self.room_do(ss[0], sb.RO_START), (0, 1))
        self.wait(lambda: all(s.state()[1]["want"] == BM for s in ss[:2]), 10, "told to load", hs[0])
        ls = []
        for i in (0, 1):
            ss[i].stop_polling()
            ss[i].close()
            ls.append(LsSaturn(hs[i]))
            self.saturns.append(ls[-1])
        ts = [threading.Thread(target=x.start) for x in ls]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        host, fast = ls
        stop = threading.Event()

        def flood():
            run = 0
            while not stop.is_set():
                fast.s.sendall(b"".join(sb.ls_up(run + k, 0) for k in range(20)))
                run += 20
                time.sleep(0.01)

        def drain():
            while not stop.is_set():
                try:
                    if not fast.s.recv(4096):
                        return
                except OSError:
                    pass
        ts = [threading.Thread(target=f, daemon=True) for f in (flood, drain)]
        self.addCleanup(stop.set)
        for t in ts:
            t.start()
        time.sleep(8)                           # the host's Saturn still loads
        waits = []
        for r in range(180):                    # then runs at 60 a second: each packet brings it the next bundle
            t = time.monotonic()
            n = len(host.bundles)
            host.s.sendall(sb.ls_up(r, 0))
            while len(host.bundles) == n and time.monotonic() - t < 1:
                try:
                    host.bundles += [b for _, b in host.down.feed(host.s.recv(4096))]
                except socket.timeout:
                    pass
            waits.append(time.monotonic() - t)
            self.assertLess(waits[-1], 1.0, "the host's Saturn's wait at run %d" % r)
            time.sleep(max(0.0, 1 / 60.0 - waits[-1]))
        room = self.wait(lambda: self.rooms(ss[2]), 5, "the room is listed", hs[2])[0]
        t = time.monotonic()
        self.assertEqual(self.room_do(ss[2], sb.RO_JOIN, room["handle"], 0)[0], 0)
        self.wait(lambda: any(n == "LOBBY" for n, _ in self.seat_rows(ss[2])), 5, "LOBBY joins mid-flood", hs[0])
        joined = time.monotonic() - t
        stop.set()
        waits.sort()
        self.assertLess(waits[-10], 0.1, "the host's Saturn waits")
        self.assertLess(joined, 3.0, "a member's join")
        log = hs[0].log()
        last = max([0] + [int(x) for x in re.findall(r"bundles 0-(\d+) digest", log)])
        began = re.search(r"call \d+: lockstep mode", log)
        self.assertIsNotNone(began)
        self.assertLess(last, 40 * BUNDLE_FPS)
        self.assertNotIn("its helper silent", log)
        self.assertNotIn("FAST left", log)


if __name__ == "__main__":
    unittest.main()
