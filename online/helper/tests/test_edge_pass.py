#!/usr/bin/env python3
"""One pass of the helper's main loop runs one edge step (Per player) or bundles once (Adaptive's host), after everything
that waited has been read, and what it completes goes out in that same pass.  /usr/bin/python3 -m unittest -v test_edge_pass"""

import os
import select
import shutil
import socket
import tempfile
import time
import types
import unittest

import test_links

sb = test_links.sb
GAME = test_links.GAME_A
LEAD = sb.LS_LEAD_EVERY | sb.LS_LEAD_RESET
DELAY = 4


class Pass(test_links.LinkTest):
    """Two linked helpers in a game; one is run by a real Server, whose waits the test answers."""

    def server(self, host, edge=True):
        a, b = self.make("HOST"), self.make("SEAT")
        self.link(a, b)
        for i, l in enumerate((a, b)):
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        us, self.far = (a, b) if host else (b, a)
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        srv = sb.Server(sb.Helper(os.path.join(d, "p.txt"), us, shelf=sb.GameShelf(folders=[]), clock=self.clock),
                        "127.0.0.1", 0, clock=self.clock)
        self.addCleanup(srv.saturn.lsock.close)
        self.sat, ours = socket.socketpair()
        self.addCleanup(self.sat.close)
        self.addCleanup(ours.close)
        self.sat.setblocking(False)
        srv.sel.register(ours, 1)
        srv.saturn.conn = {"sock": ours, "dec": sb.Decoder(), "ls_dec": sb.Decoder(), "call": srv.helper.new_call(), "n": 1,
                    "mode": "lockstep", "last_rx": self.clock(), "hold": None, "go": (None, None), "go_until": 0.0,
                    "last_frame": self.clock()}
        for l, seat in ((a, 0), (b, 1)):
            l.ls.rcfg = dict(sid=7, dmode=sb.DM_EDGE if edge else sb.DM_ADAPTIVE, plays=[a.hid, b.hid], watchers=[],
                             game=GAME, lshost=a.hid, pad=1, delay=DELAY, t=0)
            l.ls._begin(7, GAME, 2, DELAY, seat, a.hid, 1, [a.hid, b.hid], edge=edge)
            l.ls.recv = {b.hid: 1} if l is a else {}
            l.ls.per_player.own = None        # the schedule's delay alone: these count single pads
            self.assertTrue(l.ls.boot.go(GAME))
        self.srv, self.us, self.steps, self.sent, self.down = srv, us, [], [], sb.LsDownParser(2)
        step, send = us.ls.per_player.tick, us._send

        def ticked(now):
            self.steps.append(now)
            step(now)

        def sending(dtype, body, p):
            self.sent += [bytes(body)] * (dtype == (sb.D_LS_EDGE if edge else sb.D_LS_BUNDLE))
            return send(dtype, body, p)
        us.ls.per_player.tick, us._send = ticked, sending
        self.wake()
        self.far.on_readable(self.far.udp)      # the host's horizon, whichever it is
        self.rows()
        return srv

    def wake(self, *socks):
        """One pass, woken by these."""
        time.sleep(0.02)                # localhost has it
        keys = [(types.SimpleNamespace(fileobj=s, data=None), 1) for s in socks]
        self.steps, self.sent = [], []
        self.srv.sel.select = lambda timeout: keys
        self.srv.step(0)

    def rows(self):
        try:
            return len(self.down.feed(self.sat.recv(65536)))
        except BlockingIOError:
            return 0

    def saturn(self, *runs):
        self.sat.sendall(b"".join(sb.ls_up(r, 0, lead=LEAD) for r in runs))

    def far_runs(self, *runs):
        """The other console's runs, a check at every 4th, a D_LS_EDGE each."""
        for r in runs:
            self.far.ls.from_saturn(sb.ls_up(r, 0, 0 if r % 4 else sb.LS_VALID | 5, lead=LEAD))
            self.far.ls.per_player.tick(self.clock())

    def test_one_edge_step_a_pass_however_many_datagrams_waited(self):
        for host in (False, True):
            srv = self.server(host)
            self.far_runs(*range(12))
            self.saturn(*range(12))
            self.wake(self.us.udp, srv.saturn.conn["sock"])
            self.assertEqual(len(self.steps), 1, "host" if host else "seat")
            self.assertEqual((len(self.sent), len(set(self.sent))), (2, 1))     # one body, twice: many new pads
            self.assertEqual(self.us.ls.edge.have, [11 + DELAY] * 2)            # every one of them was read
            self.assertEqual(self.us.ls.edge.next_rel, 12 + DELAY)
            self.assertGreater(self.rows(), 0)          # and the console has the bundles before the next wait

    def test_our_saturns_bytes_alone_go_out_in_the_pass_that_read_them(self):
        srv = self.server(False)
        self.far_runs(0)                                # the host's horizon
        self.wake(self.us.udp)
        self.saturn(0, 1, 2)
        self.wake(srv.saturn.conn["sock"])
        self.assertEqual((len(self.steps), len(set(self.sent))), (1, 1))
        self.far.on_readable(self.far.udp)
        self.assertEqual(self.far.ls.edge.have[1], 2 + DELAY)

    def pads(self):
        """What the pass sent: (datagrams, pads of ours in each)."""
        got = [len(sb.edge_unpack(x[4:], 2, 1)["pads"]) for x in self.sent]
        self.assertLessEqual(len(set(self.sent)), 1)
        return len(got), max(got or [0])

    def test_two_or_more_new_pads_go_twice_and_anything_else_once(self):
        for host in (False, True):
            srv = self.server(host)
            self.far_runs(0)
            self.saturn(0)
            self.wake(self.us.udp, srv.saturn.conn["sock"])
            self.far.on_readable(self.far.udp)
            self.far_runs(1)                            # it holds all we sent, and says so
            self.wake(self.us.udp)
            self.saturn(1)
            self.wake(srv.saturn.conn["sock"])
            self.assertEqual(self.pads(), (1, 1))       # one new
            self.saturn(2)
            self.wake(srv.saturn.conn["sock"])
            self.assertEqual(self.pads(), (1, 2))       # one new, one repeated
            self.saturn(3, 4)
            self.wake(srv.saturn.conn["sock"])
            self.assertEqual(self.pads(), (2, 4))       # two new
            self.clock.t += 1.1 * sb.LS_RESEND_S
            self.wake()
            self.assertEqual(self.pads(), (1, 4))       # none new: all repeated
            self.far.on_readable(self.far.udp)
            self.far_runs(2)
            self.wake(self.us.udp)
            self.clock.t += 1.1 * sb.LS_RESEND_S
            self.wake()
            self.assertEqual(self.pads(), (1, 0))       # none at all

    def test_the_second_copy_carries_the_same_tail_and_changes_nothing_where_it_arrives(self):
        for host in (False, True):
            srv = self.server(host)
            self.far_runs(*range(6))
            self.saturn(0)
            self.sat.sendall(sb.ls_up(4, 0, sb.LS_VALID | 5, lead=LEAD) + sb.ls_up(5, 0, lead=LEAD))
            self.wake(self.us.udp, srv.saturn.conn["sock"])
            self.assertEqual((len(self.sent), len(set(self.sent))), (2, 1))
            self.assertTrue(sb.edge_unpack(self.sent[0][4:], 2, 1).get("tail"))         # checks, or the word of them
            f, p = self.far.ls, self.far.peers[self.us.hid]

            def state():
                e = {k: v for k, v in vars(f.edge).items() if not k.startswith("_")}
                return repr((e, f.state_checks.next, f.state_checks.due, f.state_checks.ack, f.feed.hashes, f.relay and f.relay.hashes,
                             f.relay and f.relay.checked, p.rtt, list(p.rtt_samples), f.per_player.drops))
            seen = []
            for body in self.sent:
                f.on_datagram(sb.D_LS_EDGE, p, body)
                seen.append(state())
            self.assertEqual(seen[0], seen[1])

    def test_what_is_read_before_our_saturn_is_called_quiet_goes_out_in_the_same_pass(self):
        """_saturn_quiet reads the line after the pass's own edge step."""
        for host in (False, True):
            srv = self.server(host)
            self.far_runs(*range(8))
            self.saturn(0, 1, 2, 1)                     # an old run: its hook keeps alive
            self.wake(self.us.udp, srv.saturn.conn["sock"])
            self.assertTrue(self.us.ls.feed.keepalive)
            t = self.clock.t
            while self.clock.t < t + sb.LS_QUIET_S - 0.26:
                self.clock.t += 0.25
                self.far_runs(7)
                self.wake(self.us.udp)
            self.rows()
            self.clock.t += 0.25
            self.saturn(3, 4, 5)                        # in between this pass's wait and its tick
            self.wake()
            self.assertIsNotNone(self.us.ls.sid)
            self.assertEqual(self.us.ls.edge.own_next, 6)
            self.assertEqual(len(self.steps), 2, "host" if host else "seat")
            self.far.on_readable(self.far.udp)
            self.assertEqual(self.far.ls.edge.have[self.us.ls.src], 5 + DELAY)
            self.assertGreater(self.rows(), 0)

    def far_in(self, *runs, pad=0):
        """The other console's runs, a D_LS_IN each."""
        for r in runs:
            self.far.ls.from_saturn(sb.ls_up(r, pad, lead=LEAD))

    def test_adaptives_host_bundles_once_a_pass(self):
        srv, r = self.server(True, edge=False), self.us.ls.relay
        for first, end in ((0, 1), (1, 13)):
            self.far_in(*range(first, end))
            self.saturn(*range(first, end))
            self.wake(self.us.udp, srv.saturn.conn["sock"])
            self.assertEqual((r.next, len(self.sent)), (end + DELAY, 1))
            self.assertGreater(self.rows(), 0)
        self.saturn(13)
        self.wake(srv.saturn.conn["sock"])
        self.assertEqual(self.sent, [])
        n = r.last[1]
        self.far_in(13, 14)
        self.wake(self.us.udp)                          # the first completes a frame
        self.assertEqual((r.next, len(self.sent), r.last[1]), (14 + DELAY, 1, n + 1))
        self.saturn(14, 15, 16)
        self.wake(srv.saturn.conn["sock"])
        n = r.last[1]
        self.far_in(15, 16)                             # ... and here each does, none bundled in between
        self.wake(self.us.udp)
        self.assertEqual((r.next, len(self.sent), r.last[1]), (17 + DELAY, 1, n + 2))

    def test_adaptives_host_bundles_what_it_reads_before_it_calls_our_saturn_quiet(self):
        srv, r = self.server(True, edge=False), self.us.ls.relay
        self.far_in(*range(8))
        self.saturn(0, 1, 2, 1)                         # an old run: its hook keeps alive
        self.wake(self.us.udp, srv.saturn.conn["sock"])
        self.assertTrue(self.us.ls.feed.keepalive)
        for _ in range(int(sb.LS_QUIET_S / 0.25) - 1):
            self.clock.t += 0.25
            self.far_in(7)
            self.wake(self.us.udp)
        self.clock.t += 0.25
        self.saturn(3, 4, 5)
        self.wake()
        self.assertIsNotNone(self.us.ls.sid)
        self.assertEqual(r.next, 6 + DELAY)
        self.assertGreater(self.rows(), 0)

    def test_pads_in_before_a_stop_a_leave_or_a_port_change_in_one_pass_are_played(self):
        for what in ("stop", "leave", "ports"):
            srv, us = self.server(True, edge=False), self.us
            self.far_in(*range(6), pad=0x04)
            self.saturn(*range(6))
            time.sleep(0.02)
            srv.saturn._read()
            if what == "leave":
                self.far.ls.end("left")                 # behind its pads in the same read
            time.sleep(0.02)
            us.on_readable(us.udp)
            r = us.ls.relay
            if what == "stop":
                self.assertEqual(us.ls.leaving.stop_all(sb.LOBBY_PICK, None), 6 + DELAY)
            elif what == "ports":
                self.assertEqual(us.ls.live_seats.seat_ports([self.far.hid, us.hid]), 6 + DELAY)
            self.assertEqual(r.next, 6 + DELAY, what)
            self.assertEqual([b[1] for f, b in r.bundles.items() if f >= DELAY], [0x04] * 6, what)

    def test_a_burst_reaches_the_other_seat_whole_in_the_pass_that_read_it(self):
        for n in (3, 8, 10, 40):
            srv, us = self.server(True, edge=False), self.us
            self.far_in(0)
            self.saturn(0)
            self.wake(us.udp, srv.saturn.conn["sock"])
            self.far.on_readable(self.far.udp)
            self.saturn(*range(1, n + 1))
            self.wake(srv.saturn.conn["sock"])
            us.ls.next_send = self.clock.t + sb.LS_RESEND_S         # the resend is no help here
            self.far_in(*range(1, n + 1))
            self.wake(us.udp)
            self.far.on_readable(self.far.udp)
            self.assertEqual((us.ls.relay.next, self.far.ls.feed.have), (n + 1 + DELAY,) * 2, n)
            self.assertEqual(len(self.sent), 1 + (n > 25))

    def test_a_burst_repairs_the_datagram_lost_before_it(self):
        for n in (1, 7, 8, 10):
            srv, us = self.server(True, edge=False), self.us
            for r in range(8):
                self.far_in(r)
                self.saturn(r)
                self.wake(us.udp, srv.saturn.conn["sock"])
                if r < 7:
                    self.far.on_readable(self.far.udp)
            self.assertEqual(len(self.sent), 1)
            while select.select([self.far.udp], [], [], 0)[0]:
                self.far.udp.recvfrom(2048)             # the last one is lost
            self.saturn(*range(8, 8 + n))
            self.wake(srv.saturn.conn["sock"])
            us.ls.next_send = self.clock.t + sb.LS_RESEND_S
            self.far_in(*range(8, 8 + n))
            self.wake(us.udp)
            self.far.on_readable(self.far.udp)
            self.assertEqual((us.ls.relay.next, self.far.ls.feed.have), (8 + n + DELAY,) * 2, n)

    def test_a_stop_that_waits_goes_on_when_our_line_dies_and_once_when_it_is_reached(self):
        for dead in (True, False):
            srv, us, done = self.server(True, edge=False), self.us, []
            self.far_in(0, 1, 2)
            self.saturn(0, 1, 2)
            self.wake(us.udp, srv.saturn.conn["sock"])
            self.assertEqual(us.ls.leaving.stop_all(GAME, lambda: done.append(1)), 3 + DELAY)
            self.assertEqual(done, [])                  # the consoles are not there yet
            if dead:
                srv.saturn._close("the line")
            else:
                self.clock.t += sb.LS_STOP_S
                self.wake()
            self.assertEqual((us.ls.sid, done), (None, [1]))

    def test_our_saturns_line_found_dead_by_the_last_bundles_ends_the_game_once(self):
        def leave(us):
            self.far.ls.end("left")
            time.sleep(0.02)
            us.on_readable(us.udp)

        def quiet(us):
            us.ls.bundles.flush = lambda real=us.ls.bundles.flush: (setattr(us.ls.bundles, "flush", real), real())[1]
            us.ls.feed.keepalive, us.ls.feed.last_rx = True, self.clock.t - sb.LS_QUIET_WAIT_S - 1
            self.assertFalse(us.ls._saturn_quiet(self.clock.t))
        done = []
        for name, way in (("end", lambda us: us.ls.end("test")), ("leave", leave), ("quiet", quiet),
                          ("stop", lambda us: self.assertIsNone(us.ls.leaving.stop_all(sb.LOBBY_PICK, lambda: done.append(1)))),
                          ("ports", lambda us: self.assertIsNone(us.ls.live_seats.seat_ports([self.far.hid, us.hid]))),
                          ("tick", lambda us: us.tick())):
            srv, us = self.server(True, edge=False), self.us
            self.far_in(0, 1, 2)
            self.saturn(0, 1, 2, 3)
            self.wake(us.udp, srv.saturn.conn["sock"])
            over, reset = [], us.ls._reset
            us.ls._reset = lambda reset=reset, over=over: (over.append(1), reset())[1]
            self.sat.close()
            self.far_in(3)                              # completes a frame: its bundle finds the line dead
            time.sleep(0.02)
            us.on_readable(us.udp)
            way(us)
            self.assertEqual((us.ls.sid, over, us.stats["dgram_errors"]), (None, [1], 0), name)
        self.assertEqual(done, [1])                     # what waited for the stop goes on

    def test_per_players_line_found_dead_in_a_step_raises_nothing(self):
        srv, us = self.server(True), self.us
        self.far_runs(0, 1)
        self.saturn(0, 1)
        self.wake(us.udp, srv.saturn.conn["sock"])
        self.saturn(2)
        self.wake(srv.saturn.conn["sock"])
        self.sat.close()
        self.far_runs(2)
        self.wake(us.udp)
        self.assertIsNone(us.ls.sid)

    def test_what_a_pass_read_is_bundled_before_the_session_ends(self):
        srv, us = self.server(True, edge=False), self.us
        self.far_in(0, 1, 2)
        self.saturn(0, 1, 2)
        time.sleep(0.02)
        srv.saturn._read()
        us.on_readable(us.udp)
        r, self.sent = us.ls.relay, []
        us.ls.end("test")
        self.assertEqual((r.next, len(self.sent)), (3 + DELAY, 1))

    def test_a_fault_in_the_lobby_stops_no_game(self):
        def broken(now):
            raise RuntimeError("the lobby")
        for edge in (False, True):
            srv, us = self.server(True, edge=edge), self.us
            srv.keep_running, us.discs.tick = True, broken
            with self.assertLogs("sbhelper", "ERROR"):
                for r in range(20):
                    (self.far_runs if edge else self.far_in)(r)
                    self.saturn(r)
                    self.wake(us.udp, srv.saturn.conn["sock"])
            us.discs.tick = lambda now: None
            self.assertEqual(us.ls.edge.next_rel if edge else us.ls.relay.next, 20 + DELAY)


if __name__ == "__main__":
    unittest.main()
