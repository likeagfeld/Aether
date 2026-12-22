#!/usr/bin/env python3
"""The one player competing plays its own pad at once (lsnet.h LS_ACTIVE, LsRelay.loc): a Winter Heat room's helpers
(real Lockstep objects on test_lobby's internet), each with a console that is patches/common/lsnet.h built for the
host (patches/common/tests/lsactive_host.c), on modem lines with a latency. Every console must play the same row at
every run, whatever is lost on the way.   /usr/bin/python3 -m unittest -v test_active      (needs a host cc)"""

import os
import random
import shutil
import struct
import subprocess
import tempfile
import unittest

import test_rooms

sb = test_rooms.sb
WH4 = test_rooms.WH4
HOST_C = os.path.join(os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(test_rooms.test_lobby.HERE)),
                      "patches", "common", "tests", "lsactive_host.c")
FRAME = 1 / 30.0            # an event's step
START, A = 0x0800, 0x0400


def build(tmp):
    """lsactive_host built in tmp (LSNET_UNDER_TEST: another lsnet.h, for prove_fail.py)."""
    cc = shutil.which("cc")
    if not cc:
        raise unittest.SkipTest("no host cc")
    exe = os.path.join(tmp, "lsactive")
    h = os.environ.get("LSNET_UNDER_TEST")
    subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-o", exe, HOST_C] +
                          (['-DLSNET_H="%s"' % h] if h else []))
    return exe


class Console:
    """One lsactive_host process: a game stepping at 30 runs a second whose rows are what lsnet.h queued."""

    def __init__(self, exe, seats, phase):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True)
        self.rows, self.times, self.sent = [], [], []
        self.waiting = self.dropped = False
        self.next_step, self.last_tick, self.phase = 0.0, 0.0, phase
        self.cmd("seats %d" % seats)

    def cmd(self, line):
        """A command; what it sent goes to self.sent, a run played to self.rows."""
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        played = False
        while True:
            w = self.p.stdout.readline().split()
            if not w:
                raise RuntimeError("the console ended")
            if w[0] == "T":
                self.sent.append(bytes.fromhex(w[1]))
            elif w[0] == "B":
                assert int(w[1]) == len(self.rows)
                self.rows.append(w[2])
                played = True
            elif w[0] == "D":
                self.dropped = True
            elif w[0] == "W":
                self.waiting = True
                return played
            elif w[0] == ".":
                self.waiting = False
                return played

    def close(self):
        self.p.stdin.close()
        self.p.stdout.close()
        self.p.wait()


class Line:
    """Bytes that arrive `lat` s after a 14400 bps line could have sent them, in order."""

    def __init__(self, lat):
        self.lat, self.q, self.free = lat, [], 0.0

    def put(self, now, data):
        self.free = max(self.free, now) + len(data) / 1440.0
        self.q.append((self.free + self.lat, bytes(data)))

    def get(self, now):
        out = b""
        while self.q and self.q[0][0] <= now:
            out += self.q.pop(0)[1]
        return out


class Session(test_rooms.Rooms):
    """A started Winter Heat room: helper i hosts console i's call; helper 0 is the lockstep host."""
    LAT = 0.055             # one way on a modem line, s
    turns = ()              # (first run, a bit per player competing from there on), in order
    press = {}              # (seat, run) -> a pad that console's player holds at that run, over mash()
    up_lose = None          # (seat, packet) -> True: that up packet is lost on the line

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = build(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def tearDown(self):
        for c in self.cons:
            c.close()
        super().tearDown()

    def start(self, n, names="ABCD"):
        self.ls = ls = self.group(*names[:n], games={WH4: "WINTER HEAT"})
        self.up = [Line(self.LAT) for _ in ls]
        self.down = [Line(self.LAT) for _ in ls]
        self.udp, self.udp_loss, self.udp_late, self.up_drop, self.down_flip = [], 0.0, 0.0, set(), {}
        self.events, self.live = [], list(range(n))
        for i, l in enumerate(ls):
            l.ls = sb.Lockstep(l)
            l.ls.deliver = (lambda k: lambda data: self.down[k].put(self.clock.t, data) or True)(i)
        a = ls[0]
        a.rooms.create()
        a.rooms.set_game(WH4)
        self.advance(2.5)
        for l in ls[1:]:
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == n, 5, "joined")
        self.assertEqual(a.rooms.start(), (0, n))
        for l in ls:
            l.set_local(game=WH4, where=sb.W_SWITCHBOARD, title="WINTER HEAT")
        self.advance(2.0)
        for l in ls:
            self.assertTrue(l.ls.go(WH4), l.name)
        seats, self.relay = a.ls.seats, a.ls.relay
        self.cons = [Console(self.exe, seats, i * FRAME / (n + 1)) for i in range(n)]
        tell = a.ls._local_tell
        a.ls._local_tell = lambda resend=False: (self.events.extend(a.ls.relay.loc_events), tell(resend))[1]
        deliver = self.net.deliver

        def lossy(src, data, dst):
            r = random.random()
            if r < self.udp_loss:
                return
            if r < self.udp_loss + self.udp_late:
                self.udp.append((self.clock.t + random.uniform(0.02, 0.12), src, data, dst))
            else:
                deliver(src, data, dst)
        self.net.deliver, self.net_deliver = lossy, deliver
        return ls

    def turn(self, run, half=sb.LS_TURN_HALF):
        """The hook's LS_TURN at a run: who competes, and that these consoles step 30 times a second."""
        v = 0
        for first, mask in self.turns:
            if run >= first:
                v = mask
        return v | half

    def mash(self, seat, run):
        """What seat's player holds when its console is at `run`: A in bursts, a direction now and then."""
        k = (run + 7 * seat) // (2 + seat)
        return self.press.get((seat, run), (A if k % 2 else 0) | (0x8000 if k % 11 == 3 else 0))

    def play(self, secs, dt=1 / 240.0):
        end = self.clock.t + secs
        while self.clock.t < end:
            self.step(dt)
            now = self.clock.t
            for item in [x for x in self.udp if x[0] <= now]:
                self.udp.remove(item)
                self.net_deliver(*item[1:])
            for i in self.live:
                c, l = self.cons[i], self.ls[i]
                data = self.up[i].get(now)
                if data:
                    l.ls.from_saturn(data)
                data = bytearray(self.down[i].get(now))
                for k in [k for k in self.down_flip.get(i, ()) if k[0] <= now]:
                    self.down_flip[i].remove(k)
                    if data:
                        data[len(data) // 2] ^= 0x10     # a damaged byte: the hook's check refuses the packet
                if data:
                    c.cmd("rx " + data.hex())
                elif c.waiting and now - c.last_tick >= 0.03:
                    c.last_tick = now
                    c.cmd("tick")
                if not c.waiting and now >= c.next_step:
                    run = len(c.rows)
                    c.last_tick = now
                    c.next_step = (int((now - c.phase) / FRAME) + 1) * FRAME + c.phase
                    c.cmd("step %x %x" % (self.mash(i, run), self.turn(run)))
                if len(c.times) < len(c.rows):
                    c.times.append(now)
                for pkt in c.sent:
                    if (i, len(c.rows)) in self.up_drop and pkt[0] in (sb.LS_UPLOCAL, sb.LS_UPSYNC3):
                        continue                # lost on the line, whole
                    if self.up_lose is not None:        # what one step sent, packet by packet
                        size, parts = {sb.LS_UPSYNC3: 7, sb.LS_UPLOCAL: 11, 0xA5: 6, 0xA6: 6}, []
                        while pkt:
                            parts.append(pkt[:size[pkt[0]]])
                            pkt = pkt[len(parts[-1]):]
                        pkt = b"".join(x for x in parts if not self.up_lose(i, x))
                    self.up[i].put(now, pkt)
                c.sent = []

    def once(self, frames, after):
        """One press: the frame after the stretch, or (a delay longer than the limit: its own pad frames were still
        ahead) the tap's own three frames, within the delay of it."""
        self.assertTrue(frames and frames == list(range(frames[0], frames[-1] + 1)) and len(frames) <= 3, frames)
        self.assertLess(after, frames[0])
        self.assertLessEqual(frames[0], after + 1 + (self.relay.delay_now() if len(frames) > 1 else 0))
        return frames[-1]

    def same(self, least, who=None):
        """Every console played the same row at every run both have reached; returns those rows, per seat."""
        cons = [self.cons[i] for i in (who if who is not None else self.live)]
        k = min(len(c.rows) for c in cons)
        self.assertGreaterEqual(k, least)
        for c in cons[1:]:
            for f in range(k):
                self.assertEqual(c.rows[f], cons[0].rows[f], "run %d" % f)
        self.assertEqual(self.relay.desync, 0)
        return [[int(r[4 * s:4 * s + 4], 16) for s in range(len(r) // 4)] for r in cons[0].rows[:k]]

    def spans(self):
        """(seat, first frame, last frame) of each local stretch the host has ended."""
        return [(port, x, frame - 1) for what, _, port, x, frame, _ in self.events if what == "end"]


class Stretch(Session):
    turns = ((300, 1), (600, 2), (900, 3), (1100, 0))

    def test_each_skier_plays_its_own_pad_at_once_and_every_console_plays_the_same_rows(self):
        self.start(2)
        self.play(45)
        rows = self.same(1150)
        spans = self.spans()
        self.assertEqual([s for s, _, _ in spans], [0, 1])              # none while both compete, or in the menus
        (_, x0, y0), (_, x1, y1) = spans
        self.assertLess(x0, 300 + 40)
        self.assertIn(y0, (599, 600))                                   # where its own game ended the turn, not the limit
        self.assertLess(x1, 600 + 12)                                   # ... and the next skier's once the host knows
        self.assertIn(y1, (899, 900))
        for seat, x, y in spans:
            for f in range(x, y + 1):                                   # its pad of that very run; the other pad idle
                self.assertEqual(rows[f], [self.mash(0, f), 0] if seat == 0 else [0, self.mash(1, f)], "frame %d" % f)
        d = self.ls[0].ls.relay.delay_now()
        for f in list(range(150, 280)) + list(range(y1 + 2 * d + 2, 1140)):     # as ever outside: delay runs late
            for seat in (0, 1):
                self.assertIn(rows[f][seat], [self.mash(seat, f - k) for k in range(2, 20)], "frame %d" % f)

    def test_the_followers_trail_and_the_outgoing_console_waits_once(self):
        self.start(2)
        self.play(45)
        self.same(1150)
        (_, x0, y0), (_, x1, y1) = self.spans()
        a, b = self.cons
        gap = lambda c, f: c.times[f + 1] - c.times[f]                 # noqa: E731
        late = [b.times[f] - a.times[f] for f in range(x0 + 30, y0 - 5)]
        self.assertGreater(min(late), 0.05)                             # B gets A's frames a line and a half later
        self.assertLess(max(late), 0.30)
        self.assertLess(max(gap(a, f) for f in range(x0 - 5, y0 - 1)), 2.5 * FRAME)    # the skier never waits
        self.assertLess(max(gap(a, f) for f in range(y0, y0 + 3)), 0.6)                # ... then once, for the next
        self.assertLess(max(gap(b, f) for f in range(x1 - 3, y1 - 1)), 2.5 * FRAME)

    def test_a_wait_in_a_stretch_asks_for_no_delay(self):
        self.start(2)
        self.play(15)
        a, at = self.ls[0].ls, self.relay.next
        self.assertEqual(self.relay.loc["src"], 0)
        before, links = self.relay.delay_now(), a._console_links

        def waited():                   # B stood still 0.3 s when A's stretch began, and its helper timed that
            cons, l = links()
            if cons is not None:
                l[1] = dict(l[1], need=19, ask=0.3, waits=(l[1]["waits"] or 0) ^ 0x80, wait_run=at)
            return cons, l
        a._console_links = waited
        self.play(30)
        self.same(1150)
        self.assertEqual(len(self.spans()), 2)
        self.assertLessEqual(self.relay.delay_now(), before)

    def test_three_and_four_seats(self):
        for n in (3, 4):
            with self.subTest(seats=n):
                self.turns = ((300, 1), (500, 2), (700, 4), (900, 1 << n - 1), (1100, 0))
                self.start(n)
                self.play(45)
                rows = self.same(1150)
                self.assertEqual([s for s, _, _ in self.spans()], sorted({0, 1, 2, n - 1}))
                for seat, x, y in self.spans():
                    for f in range(x, y + 1):
                        self.assertEqual(rows[f], [self.mash(seat, f) if s == seat else 0 for s in range(n)])
                self.tearDown()
                self.setUp()
                self.cons = []


class Faults(Session):
    turns = ((300, 1), (700, 2), (1000, 0))

    def test_datagrams_lost_and_late(self):
        self.start(3)
        self.play(8)
        self.udp_loss, self.udp_late = 0.15, 0.25
        self.play(60)
        self.same(1100)
        self.assertEqual([s for s, _, _ in self.spans()][:1], [0])

    def test_one_lost_up_packet_is_covered_by_the_next_and_the_skier_does_not_wait(self):
        self.start(2)
        self.up_drop = {(0, r) for r in range(400, 640, 7)}
        self.play(40)
        rows = self.same(1050)
        (_, x, y) = self.spans()[0]
        self.assertGreater(y, 640)
        a = self.cons[0]
        self.assertLess(max(a.times[f + 1] - a.times[f] for f in range(395, 645)), 2.5 * FRAME)
        for f in range(x, y + 1):
            self.assertEqual(rows[f], [self.mash(0, f), 0])

    def test_a_burst_of_lost_up_packets_is_sent_again_from_the_wait(self):
        self.start(2)
        self.up_drop = {(0, r) for r in range(450, 458)} | {(1, r) for r in range(800, 809)}
        self.play(45)
        rows = self.same(1050)
        for seat, x, y in self.spans():
            for f in range(x, y + 1):
                self.assertEqual(rows[f][seat], self.mash(seat, f))

    def test_damaged_bytes_on_the_way_down(self):
        self.start(2)
        self.play(8)
        t = self.clock.t
        self.down_flip = {i: [[t + 0.37 * k + 0.11 * i] for k in range(1, 90)] for i in (0, 1)}
        self.play(50)
        self.same(1050)
        self.assertGreaterEqual(len(self.spans()), 2)

    def test_a_signal_that_says_one_competes_while_another_plays_costs_only_that_ones_input(self):
        self.turns = ((300, 1), (700, 0))
        self.start(2)
        self.play(35)
        rows = self.same(800)
        (_, x, y) = self.spans()[0]
        self.assertTrue(any(self.mash(1, f) for f in range(x, y)))      # B was pressing all along
        self.assertEqual({rows[f][1] for f in range(x, y + 1)}, {0})    # ... and nobody played it

    def test_a_waiting_players_start_ends_the_stretch_and_is_played_once(self, lat=None):
        self.turns = ((300, 1), (900, 0))
        self.press = {(1, r): START for r in range(500, 503)}           # a tap
        self.LAT = lat or self.LAT
        self.start(2)
        self.play(40)
        rows = self.same(950)
        first = self.spans()[0]
        self.assertEqual(self.events[1][5], "a waiting player's START")
        self.assertLess(first[2], 560 + (20 if lat else 0))
        self.once([f for f in range(400, 900) if rows[f][1] & START], first[2])
        self.assertEqual(len(self.spans()), 2)                          # and the skier plays alone again after it

    def test_a_waiting_players_start_on_a_slow_line_whose_pad_frames_the_stretch_has_passed(self):
        self.test_a_waiting_players_start_ends_the_stretch_and_is_played_once(lat=0.13)

    def test_a_turn_that_ends_and_comes_back_inside_the_old_limit_is_a_new_stretch(self):
        self.turns = ((300, 1), (600, 0), (604, 1), (900, 0))
        self.start(2)
        self.play(40)
        rows = self.same(950)
        (_, x0, y0), (_, x1, y1) = self.spans()
        self.assertIn(y0, (599, 600))
        self.assertGreaterEqual(x1, 604)
        for x, y in ((x0, y0), (x1, y1)):
            for f in range(x, y + 1):
                self.assertEqual(rows[f], [self.mash(0, f), 0], "frame %d" % f)

    def test_the_word_that_the_turn_ended_lost_on_the_line_the_stretch_ends_at_its_limit(self):
        self.turns = ((300, 1), (600, 0))
        self.start(2)
        ended = lambda pkt: pkt[0] == sb.LS_UPSYNC3 and not pkt[4] & sb.LS_VALID and pkt[4] & sb.LS_CAP_ENDED  # noqa: E731
        self.up_lose = lambda i, pkt: bool(ended(pkt))
        self.play(35)
        self.same(900)
        (_, x, y), = self.spans()
        self.assertGreater(y, 600)

    def test_the_skiers_console_gone_the_others_play_on(self):
        self.turns = ((300, 2), (2000, 0))                              # B's turn; then its call drops
        self.start(3)
        self.play(20)
        self.assertEqual(self.relay.loc["src"], 1)
        at = len(self.cons[0].rows)
        self.live.remove(1)
        self.ls[1].ls.end("our Saturn went quiet", over=False)
        self.play(10)
        rows = self.same(at + 200, who=(0, 2))
        self.assertEqual(self.events[-1][5], "its console is gone")
        self.assertEqual({r[1] for r in rows[at + 30:]}, {0})           # an idle pad in its port, as ever

    def test_the_host_skiing_when_a_follower_drops(self):
        self.turns = ((300, 1), (2000, 0))
        self.start(3)
        self.play(18)
        at = len(self.cons[0].rows)
        self.live.remove(2)
        self.ls[2].ls.end("our Saturn went quiet", over=False)
        self.play(10)
        rows = self.same(at + 200, who=(0, 1))
        for f in range(at, at + 200):
            self.assertEqual(rows[f], [self.mash(0, f), 0, 0])

    def test_a_stop_during_a_stretch_stops_every_console_at_one_frame(self):
        self.turns = ((300, 1), (2000, 0))
        self.start(2)
        self.play(18)
        a = self.ls[0].ls
        frame = a.stop_all(sb.LOBBY_PICK, None)
        self.assertGreaterEqual(frame, len(self.cons[0].rows))          # past what the skier had already played
        self.play(3)
        self.assertEqual([len(c.rows) for c in self.cons], [frame, frame])
        self.same(frame)

    def test_the_skiers_leave_combo_is_played_by_no_console_and_the_rest_play_on(self):
        self.turns = ((300, 2), (2000, 0))
        self.press = {(1, r): 0x0F00 for r in range(500, 502)}          # its console resets itself two fields in
        self.start(3)
        self.play(30)
        self.assertTrue(self.ls[1].ls.sid is None)                      # its helper left the game
        for f in range(480, 502):
            self.assertEqual(self.cons[1].rows[f], self.cons[0].rows[f], "run %d" % f)
        rows = self.same(700, who=(0, 2))
        self.assertEqual({r[1] for r in rows[500:]}, {0})
        self.assertEqual(self.events[-1][5], "its console is gone")


    def test_a_waiting_players_leave_combo_leaves_and_the_skier_plays_on_alone(self):
        self.turns = ((300, 1), (2000, 0))
        self.press = {(1, r): 0x0F00 for r in range(500, 502)}
        self.start(3)
        self.play(30)
        self.assertTrue(self.ls[1].ls.sid is None)
        rows = self.same(700, who=(0, 2))
        self.assertEqual((self.relay.loc["src"], [e[0] for e in self.events]), (0, ["begin"]))
        for f in range(480, 700):
            self.assertEqual(rows[f], [self.mash(0, f), 0, 0])


class Menu(Session):
    """A menu any pad moves (LS_TURN_MENU): the console of the pad last pressed plays alone; another pad's button
    ends that, is played once, and takes the next stretch."""
    turns = ((200, sb.LS_TURN_MENU), (1000, 0))
    DOWN = 0x2000
    alone = False           # only seat 1's player presses

    def mash(self, seat, run):
        """Seat 1's player moves the cursor until 520; seat 2's taps once at its run 500 and moves it from 560."""
        mine = (run < 520 or self.alone) if seat == 0 else run >= 560 and seat == 1 and not self.alone
        return self.press.get((seat, run), self.DOWN if mine and run % 20 < 3 else 0)

    def test_the_last_pad_pressed_plays_its_own_pad_at_once_and_another_pads_button_is_played_once(self):
        self.press = {(1, r): self.DOWN for r in range(500, 503)}
        self.start(2)
        self.play(40)
        rows = self.same(1050)
        spans = self.spans()
        self.assertEqual([s for s, _, _ in spans], [0, 1])
        (_, x0, y0), (_, x1, y1) = spans
        self.assertLess(x0, 200 + 40)
        self.assertEqual(self.events[1][5], "another pad in the menu")
        self.assertLess(y0, 560)
        last = self.once([f for f in range(x0, x1) if rows[f][1]], y0)
        self.assertEqual(x1, last + 1)                                  # frames as ever between them: the tap's
        self.assertEqual(rows[last][1], self.DOWN)
        for seat, x, y in spans:
            for f in range(x, y + 1):
                self.assertEqual(rows[f], [self.mash(0, f), 0] if seat == 0 else [0, self.mash(1, f)], "frame %d" % f)
        a = self.cons[0]
        self.assertLess(max(a.times[f + 1] - a.times[f] for f in range(x0 + 5, y0 - 30)), 2.5 * FRAME)

    def test_a_menu_nobody_else_presses_in_stays_the_first_seats_and_four_seats_play_the_same_rows(self):
        self.alone = True
        self.start(4)
        self.play(40)
        rows = self.same(1050)
        (seat, x, y), = self.spans()
        self.assertEqual(seat, 0)
        self.assertGreater(y, 990)
        for f in range(x, y + 1):
            self.assertEqual(rows[f], [self.mash(0, f), 0, 0, 0])

    def test_the_other_pads_start_in_a_menu_is_played_once_and_no_two_seconds_pass_before_the_next_stretch(self):
        self.press = {(1, r): START for r in range(500, 503)}
        self.start(2)
        self.play(40)
        rows = self.same(1050)
        (_, x0, y0), (_, x1, y1) = self.spans()
        self.assertEqual(x1, self.once([f for f in range(400, 900) if rows[f][1] & START], y0) + 1)


    def test_a_seat_sends_a_button_for_a_pad_frame_the_host_has_passed_twice(self):
        self.alone = True
        self.start(2)
        self.play(12)
        b, sent = self.ls[1].ls, []
        send = b.L._send
        b.L._send = lambda t, body, p: (sent.append(body) if t == sb.D_LS_IN else None, send(t, body, p))[1]
        done = b.host_next if b.host_pnext is None else b.host_pnext
        b.inputs.clear()
        b.inputs.update({done - 3: 0, done - 2: self.DOWN, done - 1: 0, done: 0})
        for _ in range(3):
            b._send_in()
        firsts = [struct.unpack(">IBIIB", body[:14])[3:] for body in sent[-3:]]
        self.assertEqual(firsts, [(done - 2, 3), (done - 2, 3), (done, 1)])     # the idle one before it never


class MenuSlowLine(Menu):
    """The same on lines slow enough that a trailing console's pad frames are behind the host's when they arrive."""
    LAT = 0.13


class Rate(Session):
    """The hook says the step rate with the turn (LS_TURN_HALF): the delay is that time in runs at the new rate from
    the report on, not two measured seconds later, and in a stretch too."""
    HALF = sb.LS_TURN_HALF
    turns = ((300, 1 | HALF), (700, 3 | HALF), (1000, 0))

    def turn(self, run):
        return super().turn(run, 0)     # a 60 runs/s screen, says the hook, until run 300 and from 1000

    def test_the_delay_is_counted_at_the_rate_the_hook_says_from_its_report_and_the_skier_plays_alone(self):
        self.start(2)
        a = self.ls[0].ls
        self.play(9.5)
        self.assertEqual((a.feed.rate, a._step_rate()), (60.0, 60.0))   # as the hook says, whatever a second measured
        before = self.relay.delay_now()
        self.play(1.5)                                                  # run 300 is a second ago
        self.assertEqual(self.relay.loc["src"], 0)                      # LS_TURN_HALF is no player's bit
        self.assertEqual(a._step_rate(), 30.0)
        self.assertLessEqual(self.relay.delay_now(), (before + 1) // 2)     # in the stretch: for the frames after it
        self.play(28)
        rows = self.same(1050)
        (_, x, y), = self.spans()
        self.assertIn(y, (699, 700))
        c = self.cons[0]
        self.assertLess(max(c.times[f + 1] - c.times[f] for f in range(x + 5, y - 1)), 2.5 * FRAME)
        for f in range(x, y + 1):
            self.assertEqual(rows[f], [self.mash(0, f), 0])
        d = self.relay.delay_now()
        for f in range(720 + 2 * d, 990):                               # the heat of two: both pads, the new delay late
            for seat in (0, 1):
                self.assertIn(rows[f][seat], [self.mash(seat, f - k) for k in range(1, d + 3)], "frame %d" % f)


class Hook(unittest.TestCase):
    """lsnet.h alone: one console, its bytes by hand."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = build(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def console(self, rows):
        """A 2-seat console that has been sent these rows as bundles 0-."""
        c = Console(self.exe, 2, 0)
        self.addCleanup(c.close)
        prev = bytes(4)
        for f, row in enumerate(rows):
            c.cmd("rx " + sb.ls_down(f, prev, sb.ls_row(row, 2), 2).hex())
            prev = sb.ls_row(row, 2)
        return c, prev

    def test_a_bundle_half_in_when_the_row_is_made_here_is_dropped(self):
        c, prev = self.console([[1, 2], [3, 4], [5, 6]])
        c.cmd("rx " + sb.ls_local(10, 7, 0).hex())                      # runs 3-9 are this console's own
        for _ in range(3):
            c.cmd("step 0 1")
        late = sb.ls_down(3, prev, sb.ls_row([0x8000, 0x0010], 2), 2)   # the helper's copy of run 3, for a wait
        c.cmd("rx " + late[:3].hex())
        c.cmd("step 400 1")
        c.cmd("rx " + late[3:].hex())
        c.cmd("step 100 1")
        self.assertFalse(c.waiting)
        self.assertEqual(c.rows, ["00010002", "00030004", "00050006", "04000000", "01000000"])

    def test_a_run_whose_bundle_is_already_in_is_played_from_it(self):
        c, _ = self.console([[1, 2], [3, 4], [5, 6], [7, 8]])
        c.cmd("rx " + sb.ls_local(8, 6, 0).hex())                       # runs 2-7, and bundles 2 and 3 are in
        for _ in range(6):
            c.cmd("step 400 1")
        self.assertEqual(c.rows, ["00010002", "00030004", "00050006", "00070008", "04000000", "04000000"])

    def test_a_run_inside_the_limit_is_not_played_alone_once_its_game_ends_its_turn_and_the_wait_says_so(self):
        c, _ = self.console([[1, 2]])
        c.cmd("rx " + sb.ls_local(10, 9, 0).hex())                      # runs 1-9
        for _ in range(3):
            c.cmd("step 400 1")
        c.sent = []
        c.cmd("step 400 0")                                             # run 3: the game says nobody competes
        self.assertEqual((c.waiting, len(c.rows)), (True, 3))
        ups = [(up[0], up[2]) for pkt in c.sent for up in sb.LsUpParser(2).feed(pkt) if not up[2] & sb.LS_VALID]
        self.assertTrue(ups and all(r == 3 and info & sb.LS_CAP_ENDED for r, info in ups), ups)
        row = sb.ls_row([0x0400, 0], 2)
        c.cmd("rx " + sb.ls_down(3, row, row, 2).hex())
        c.cmd("rx " + sb.ls_local(12, 11, 0).hex())                     # that stretch's limit again, late
        c.cmd("step 400 1")                                             # run 4: its turn again, says the game
        self.assertEqual((c.waiting, len(c.rows)), (True, 4))           # ... but that LOCAL ended at run 3
        c.cmd("rx " + (sb.ls_down(4, row, row, 2) + sb.ls_local(12, 7, 0)).hex())       # a later stretch, runs 5-11
        c.cmd("step 400 1")
        self.assertEqual((c.waiting, len(c.rows)), (False, 6))

    def test_a_menus_turn_is_any_granted_consoles(self):
        c, _ = self.console([[1, 2]])
        c.cmd("rx " + sb.ls_local(10, 9, 1).hex())
        for _ in range(4):
            c.cmd("step 400 %x" % sb.LS_TURN_MENU)
        self.assertEqual((c.waiting, c.rows[1:]), (False, ["00000400"] * 3))

    def test_a_local_with_a_bad_check_is_not_taken(self):
        c, _ = self.console([[1, 2]])
        bad = bytearray(sb.ls_local(10, 9, 0))
        bad[1] ^= 0x10
        c.cmd("rx " + bytes(bad).hex())
        c.cmd("step 0 0")
        c.cmd("step 400 0")
        self.assertTrue(c.waiting)                                      # run 1 waits for its bundle, as ever
        self.assertEqual(len(c.rows), 1)

    def test_a_turn_change_goes_up_in_its_slot_though_the_pad_did_not_change(self):
        c, _ = self.console([[0, 0]])
        c.cmd("rx " + (sb.ls_span(1, 0) + sb.ls_rate(1, sb.LS_UPK) + sb.ls_span(1, 60)).hex())
        for run in range(30):
            c.cmd("step 0 %x" % (2 if run >= 12 else 0))
        ups = [(r, info) for pkt in c.sent for r, _, info, _ in sb.LsUpParser(2).feed(pkt) if info & sb.LS_VALID]
        self.assertLess(len(ups), 16)                                   # a rare sender
        self.assertIn((14, sb.LS_VALID | 2), ups)                       # 14: the first slot (run % 4 == 2) past 12
        self.assertEqual([i & 0x3F for r, i in ups if r % 4 == 2 and r < 12], [0])

    def test_a_wait_at_the_limit_sends_the_last_runs_again(self):
        c, _ = self.console([[0, 0], [0, 0], [0, 0]])
        c.cmd("rx " + sb.ls_local(7, 4, 1).hex())
        for run in range(8):
            c.cmd("step %x 2" % (0x100 + run))
        self.assertTrue(c.waiting)
        c.sent = []
        for _ in range(4):
            c.cmd("tick")
        got = {}
        for pkt in c.sent:
            for up in sb.LsUpParser(2).feed(pkt):
                if up.hist is not None:
                    got.update({up[0] - k: x for k, x in enumerate((up[1],) + up.hist)})
        self.assertEqual({r: got.get(r) for r in range(3, 7)}, {3: 0x103, 4: 0x104, 5: 0x105, 6: 0x106})


class Wire(unittest.TestCase):
    def test_a_local_packet_and_the_three_pad_up_packet_survive_the_codecs(self):
        p = sb.LsDownParser(4, 2)
        p.feed(sb.ls_local(0x1234, 12, 2) + sb.ls_down(0, bytes(8), bytes([0, 1] + [0] * 6), 2))
        self.assertEqual((p.locals, p.next), ([(0x34, 12, 2)], 1))
        u = sb.LsUpParser(2)
        got = u.feed(b"\x00" + sb.ls_up_local(7, [0x0400, 0x8000, 0x0001], info=0x41, lead=0x5F) + sb.ls_up(8, 2, width=2))
        self.assertEqual([tuple(x) for x in got], [(7, 0x0400, 0x41, 0x5F), (8, 2, 0, None)])
        self.assertEqual((got[0].hist, got[1].hist), ((0x8000, 0x0001), None))

    def test_the_window_is_a_time_in_runs(self):
        self.assertEqual([sb.ls_local_window(r) for r in (20.0, 30.0, 60.0)], [8, 12, 24])


class Feed(unittest.TestCase):
    def feed(self):
        clock = test_rooms.test_lobby.Clock()
        f = sb.LsFeed(0, 4, 6, clock, 2)
        f.feed(sb.ls_up(0, 0, width=2, lead=sb.LS_LEAD_NONE))
        return f, clock

    def test_a_turn_report_says_the_step_rate_and_a_measured_second_does_not_move_it(self):
        f, clock = self.feed()
        f.turns = True
        f.feed(sb.ls_up(2, 0, info=sb.LS_VALID | sb.LS_TURN_HALF | 1, width=2, lead=sb.LS_LEAD_NONE))
        self.assertEqual((f.rate, f.turn), (30.0, (2, sb.LS_TURN_HALF | 1)))
        for r in range(3, 200):                                         # three seconds at 60 runs a second
            clock.t += 1 / 60.0
            f.feed(sb.ls_up(r, 0, info=sb.LS_VALID if r % 4 != 2 else sb.LS_VALID | sb.LS_TURN_HALF, width=2,
                            lead=sb.LS_LEAD_NONE))
            self.assertEqual(f.rate, 30.0, r)                           # not for one run: a change moves the delay
        f.feed(sb.ls_up(202, 0, info=sb.LS_VALID | sb.LS_TURN_MENU, width=2, lead=sb.LS_LEAD_NONE))
        self.assertEqual(f.rate, 60.0)

    def test_the_turn_comes_every_fourth_run_and_the_drops_with_the_bad_bytes_slot(self):
        f, _ = self.feed()
        f.turns = True
        for r, v in ((1, 0), (2, 1), (3, 0), (5, 0), (6, 2), (7, 5), (11, 0), (15, 9)):
            f.feed(sb.ls_up(r, 0, info=sb.LS_VALID | v, width=2, lead=sb.LS_LEAD_NONE))
        self.assertEqual((f.turn, f.aux["drops"], f.aux["rx_bad"]), ((6, 2), 4, 0))

    def test_a_wait_that_says_the_game_ended_the_turn_names_its_run(self):
        f, _ = self.feed()
        f.turns = True
        f.feed(sb.ls_up(1, 0, info=sb.LS_STALL | sb.LS_CAP_ENDED, width=2, lead=sb.LS_LEAD_NONE))
        self.assertIsNone(f.ended)                                      # no LOCAL: nothing of ours to end
        f.local(0, 2, 12)
        f.feed(sb.ls_up(2, 0, info=sb.LS_STALL | sb.LS_CAP_TURN | sb.LS_CAP_ENDED, width=2, lead=sb.LS_LEAD_NONE))
        self.assertEqual(f.ended, 2)

    def test_a_pad_is_exact_only_from_a_packet_that_carried_it(self):
        f, _ = self.feed()
        f.feed(sb.ls_up(1, 0x0400, width=2, lead=sb.LS_LEAD_NONE))
        f.feed(sb.ls_up(4, 0x0100, width=2, lead=sb.LS_LEAD_NONE))       # runs 2 and 3: not sent, or lost
        self.assertEqual(dict(f.exact), {0: 0, 1: 0x0400, 4: 0x0100})
        f.local(1, 5, 20)                                               # runs before 5 were rows it was sent
        f.feed(sb.ls_up_local(6, [1, 2, 3]))
        self.assertEqual({r: f.exact.get(r) for r in range(2, 7)}, {2: None, 3: None, 4: None, 5: 2, 6: 1})

    def test_the_limit_goes_down_once_when_it_moves_and_never_one_the_console_is_past(self):
        f, clock = self.feed()
        f.v2 = True
        f.local(1, 3, 20)
        self.assertIn(sb.ls_local(20, 17, 1), f.out())
        self.assertNotIn(bytes([sb.LS_LOCAL]), f.out())
        f.local(1, 3, 15)                                               # an older word from the host, late
        self.assertEqual(f.loc, (1, 3, 20))
        f.local(1, 3, 22)
        clock.t += 0.1
        self.assertIn(sb.ls_local(22, 19, 1), f.out())
        f.run = 22
        clock.t += 1
        self.assertNotIn(bytes([sb.LS_LOCAL]), f.out())

    def test_bundles_for_runs_it_played_alone_are_not_sent_it(self):
        f, clock = self.feed()
        f.v2 = True
        f.local(0, 1, 13)
        for r in range(1, 6):
            f.feed(sb.ls_up_local(r, [r, max(r - 1, 0), max(r - 2, 0)]))
            f.add(r - 1, sb.ls_row([r - 1, 0, 0, 0], 2))
        clock.t += 1
        self.assertEqual(f.sent, 6)
        self.assertEqual(sb.LsDownParser(4, 2).feed(f.out()), [])

    def test_a_wait_the_limit_may_have_ended_times_no_round_trip(self):
        f, clock = self.feed()
        f.v2 = True
        for run, lim in ((1, 20), (2, 2)):                              # run 1 is inside the limit; run 2 is at it
            f.loc = (0, 1, lim)
            f.add(run - 1, bytes(8))
            f.add(run, bytes(8))
            f.feed(sb.ls_up(run, 0, info=sb.LS_STALL, width=2, lead=sb.LS_LEAD_NONE))
            f.sent_at[run] = clock.t
            clock.t += 0.05
            f.feed(sb.ls_up(run, 0, width=2, lead=sb.LS_LEAD_NONE))
            self.assertEqual(len(f.rtt_samples), run - 1)

    def test_the_hooks_own_leave_idles_its_pad_from_that_run_and_a_ctl_leave_does_not(self):
        f, _ = self.feed()
        f.leaving = True                                                # --debug-remote's leave: the hook never saw it
        f.feed(sb.ls_up(1, 0x0400, width=2, lead=sb.LS_LEAD_NONE))
        f.feed(sb.ls_up(2, 0x0F00, width=2, lead=sb.LS_LEAD_NONE | sb.LS_LEAD_LEAVE))
        f.feed(sb.ls_up(3, 0x0400, width=2, lead=sb.LS_LEAD_NONE))
        self.assertEqual([f.exact[r] for r in (1, 2, 3)], [0x0400, 0, 0])


class Relay(unittest.TestCase):
    def relay(self, delay=3):
        r = sb.LsRelay(2, delay, test_rooms.test_lobby.Clock(), 2)
        for f in range(delay, delay + 40):
            for s in (0, 1):
                r.put(s, f, 0x10 + s)
        r.emit()
        return r

    def test_a_stretch_ends_at_its_limit_never_sooner(self):
        r = self.relay()
        n = r.next
        r.loc_want, r.loc_w = (0, 0), 12
        r.emit()
        self.assertEqual((r.loc["x"], r.loc["lim"]), (n, n + 12))
        for run in range(n, n + 5):
            r.lput(0, run, 0x0400 + run)
        self.assertEqual(r.emit(), list(range(n, n + 5)))
        self.assertEqual(r.loc["lim"], n + 17)
        r.loc_want = None
        r.emit()
        self.assertEqual(r.loc["y"], n + 17)                            # its console may have played to there
        self.assertEqual(r.remap([1, 0]), n + 17)                       # ... and no port changes sooner
        for run in range(n + 5, n + 30):
            r.lput(0, run, 0x0400 + run)
        for f in range(r.delay + 40, r.delay + 80):
            for s in (0, 1):
                r.put(s, f, 0x10 + s)
        r.emit()
        self.assertEqual(r.bundles[n + 16], sb.ls_row([0x0400 + n + 16, 0], 2))
        self.assertEqual(r.bundles[n + 17], sb.ls_row([0x11, 0], 2))    # the ports swapped there, and not before

    def test_in_a_menu_another_pads_button_ends_the_stretch_and_only_there(self):
        for menu in (False, True):
            r = self.relay()
            n, d = r.next, r.delay
            r.loc_want, r.loc_w, r.loc_any = (0, 0), 8, menu
            r.emit()
            r.put(1, n + d + 2, 0x2000)
            if not menu:
                self.assertIsNone(r.loc["y"])                           # an event: only START does
                continue
            self.assertEqual((r.loc["y"], r.loc_want, r.loc_owner), (n + 8, (1, 1), 1))
            for run in range(n, n + 8):
                r.lput(0, run, 0x0400)
            for f in range(n + d + 3, n + d + 40):
                for s in (0, 1):
                    r.put(s, f, 0)
            r.put(0, n + d + 2, 0)
            r.emit()
            y = n + 8
            self.assertEqual(r.bundles[y], sb.ls_row([0, 0x2000], 2))   # the frame after the stretch plays it
            self.assertEqual((r.loc["src"], r.loc["x"]), (1, y + 1))    # ... and the next stretch is that pad's

    def test_a_start_that_comes_for_a_frame_the_stretch_has_passed_is_still_played_once(self):
        r = self.relay()
        n = r.next
        r.loc_want, r.loc_w, r.loc_cool_n = (0, 0), 8, 60
        r.emit()
        for run in range(n, n + 6):
            r.lput(0, run, 0x0400)
        r.emit()
        self.assertEqual(r.pnext, n + 6)
        r.put(1, n - 1, 0x0800)                                         # a pad from before the stretch, sent again
        self.assertIsNone(r.loc["y"])
        r.put(1, n + 2, 0x0800)                                         # B trails A: its pad frame is behind already
        self.assertEqual(r.loc["y"], n + 14)
        for run in range(n + 6, n + 14):
            r.lput(0, run, 0x0400)
        for f in range(n + 6, n + 40):
            for s in (0, 1):
                r.put(s, f, 0)
        r.emit()
        self.assertEqual([f for f in range(n, r.next) if r.bundles[f][2] & 0x08], [n + 14])

    def test_a_pad_sampled_in_the_stretch_is_played_there_and_never_again(self):
        r = self.relay()
        n, d = r.next, r.delay
        r.loc_want, r.loc_w = (0, 0), 8
        r.emit()
        for run in range(n, n + 8):
            r.lput(0, run, 0x0400)
        r.loc_want = None
        for f in range(n + d, n + d + 60):
            for s in (0, 1):
                r.put(s, f, 0x0400 if s == 0 else 0x10)
        r.emit()
        y = n + 8
        self.assertEqual([r.bundles[f][:2] for f in range(y, y + d)], [bytes(2)] * d)
        self.assertEqual(r.bundles[y + d][:2], b"\x04\x00")


if __name__ == "__main__":
    unittest.main()
