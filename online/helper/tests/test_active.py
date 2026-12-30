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
from unittest import mock

import test_rooms

sb = test_rooms.sb
WH4 = test_rooms.WH4
HOST_C = os.path.join(os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(test_rooms.test_lobby.HERE)),
                      "patches", "common", "tests", "lsactive_host.c")
FRAME = 1 / 30.0            # an event's step
START, A = 0x0800, 0x0400


def build(tmp, active=True):
    """lsactive_host built in tmp (LSNET_UNDER_TEST: another lsnet.h, for prove_fail.py); not active: a hook without it."""
    cc = shutil.which("cc")
    if not cc:
        raise unittest.SkipTest("no host cc")
    exe = os.path.join(tmp, "lsactive" if active else "lsplain")
    h = os.environ.get("LSNET_UNDER_TEST")
    subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-o", exe, HOST_C] +
                          (['-DLSNET_H="%s"' % h] if h else []) + ([] if active else ["-DNO_ACTIVE"]))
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
    FRAME = FRAME
    turns = ()              # (first run, a bit per player competing from there on), in order
    press = {}              # (seat, run) -> a pad that console's player holds at that run, over mash()
    up_lose = None          # (seat, packet) -> True: that up packet is lost on the line

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe, cls.plain = build(cls.tmp.name), build(cls.tmp.name, False)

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
        self.assertEqual(a.rooms.host_start.press(), (0, n))
        for l in ls:
            l.set_local(game=WH4, where=sb.W_SWITCHBOARD, title="WINTER HEAT")
        self.advance(2.0)
        for l in ls:
            self.assertTrue(l.ls.boot.go(WH4), l.name)
        seats, self.relay = a.ls.seats, a.ls.relay
        self.cons = [Console(self.exe, seats, i * self.FRAME / (n + 1)) for i in range(n)]
        tell = a.ls.own_turn.tell
        a.ls.own_turn.tell = lambda resend=False: (self.events.extend(a.ls.relay.loc_events), tell(resend))[1]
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

    def step_s(self, run):
        """The time this run's step takes the game, s."""
        return self.FRAME

    def trace(self, on, secs, active=True, seats=2):
        """A whole session with the switch on or off (active False: consoles whose hook has no active player):
        (rows, runs per console, delay changes [(frame, runs)], stretches)."""
        self.setUp()
        self.cons, exe = [], self.exe
        self.exe = exe if active else self.plain
        with mock.patch.object(sb.Links, "active_player", on):
            self.start(seats)
            delays, end = [], self.clock.t + secs
            while self.clock.t < end:
                self.play(0.1)
                d = self.relay.delay_now()
                if not delays or delays[-1][1] != d:
                    delays.append((self.relay.next, d))
            got = self.same(10), [len(c.rows) for c in self.cons], delays, self.spans()
            self.tearDown()
        self.setUp()
        self.cons, self.exe = [], exe
        return got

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
                    l.ls.bundles.flush()               # the main loop's tick follows in the same pass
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
                    step = self.step_s(run)
                    c.next_step = (int((now - c.phase) / step + 1e-9) + 1) * step + c.phase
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
        before, links = self.relay.delay_now(), a.host_delay.console_links

        def waited():                   # B stood still 0.3 s when A's stretch began, and its helper timed that
            cons, l = links()
            if cons is not None:
                l[1] = dict(l[1], need=19, ask=0.3, waits=(l[1]["waits"] or 0) ^ 0x80, wait_run=at)
            return cons, l
        a.host_delay.console_links = waited
        most = 0
        for _ in range(60):                                             # (a raise would come down again by the end)
            self.play(0.5)
            most = max(most, self.relay.delay_now())
        self.same(1150)
        self.assertEqual(len(self.spans()), 2)
        self.assertLessEqual(most, before)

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

    def test_the_word_that_the_turn_ended_lost_on_the_line_no_frame_is_bundled_alone_until_it_comes(self):
        self.turns = ((300, 1), (600, 3), (900, 0))                     # a heat of two from the run the turn ends at
        self.press = {(1, r): A | 0x0100 for r in range(600, 640, 4)}
        self.start(2)
        ended = lambda pkt: pkt[0] == sb.LS_UPSYNC3 and not pkt[4] & sb.LS_VALID and pkt[4] & sb.LS_CAP_ENDED  # noqa: E731
        lost = []
        self.up_lose = lambda i, pkt: bool(ended(pkt)) and len(lost) < 2 and not lost.append(1)   # the first two
        self.play(38)
        rows = self.same(950)
        (_, x, y), = self.spans()
        self.assertEqual((len(lost), y), (2, 599))                      # not at the limit: no frame of the heat alone
        a = self.cons[0]
        self.assertLess(a.times[600] - a.times[599], 1.5)               # one wait, for the word sent again
        self.assertEqual(len([f for f in range(600, 700) if rows[f][1] & 0x0100]), 10)   # every tap of the racer's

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
        frame = a.leaving.stop_all(sb.LOBBY_PICK, None)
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
        self.assertEqual((rows[500][1], {r[1] for r in rows[501:]}), (0x0700, {0}))     # held one field yet, without Start
        self.assertEqual(self.events[-1][5], "its console is gone")


    def test_all_four_for_one_field_alone_is_no_leave_and_every_console_plays_what_went_up(self):
        self.turns = ((300, 2), (2000, 0))
        self.press = {(1, 500): 0x0F00}
        self.start(3)
        self.play(30)
        self.assertFalse(self.ls[1].ls.sid is None)
        rows = self.same(700)
        self.assertEqual([r[1] for r in rows[500:503]], [0x0700, self.mash(1, 501), self.mash(1, 502)])

    def test_every_packet_of_a_run_says_the_same_leave(self):
        """The leave can settle in a vblank between a run's packets: that run's pad has gone up already."""
        c = Console(self.exe, 2, 0)
        self.cons = [c]
        c.cmd("rx " + sb.ls_rate(0, 1).hex())
        c.cmd("step 0 0")
        c.cmd("rx " + sb.ls_down(0, bytes(4), bytes(4), 2).hex())
        c.sent = []
        c.cmd("step 0f00 0")
        for _ in range(40):
            c.cmd("tick")
        got = [(r, bool(lead & sb.LS_LEAD_LEAVE)) for r, _, _, lead in sb.LsUpParser(2).feed(b"".join(c.sent))]
        self.assertGreater(len(got), 1)
        self.assertEqual(set(got), {(1, False)})
        c.cmd("rx " + sb.ls_span(1, 1).hex())
        c.sent = []
        c.cmd("step 0f00 0")
        self.assertEqual([bool(p[3] & sb.LS_LEAD_LEAVE) for p in sb.LsUpParser(2).feed(b"".join(c.sent))][:1], [True])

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


class Concurrent(Session):
    """A wrong grant while two or more race costs a racing player's input: there is none. By the game's own turn at
    each run (what every console's game says there): a frame is one console's alone only where exactly that player
    competes, and every pad a player samples while two or more compete is played."""
    TAG = 0x0100            # a button mash() never holds: one run of it is one tap

    def many(self, run):
        m = self.turn(run, 0) & 0x0F
        return bool(m & (m - 1))

    def taps(self, runs, seats=(0, 1)):
        """Each seat's player taps TAG for one run at each of these of its console's runs."""
        self.press = dict(self.press)
        for k, r in enumerate(runs):
            self.press[(seats[k % len(seats)], r)] = A | self.TAG

    def start(self, n, names="ABCD"):
        """As Session.start; self.begun: at each stretch's begin, (its port, the latest turn the host had been told)."""
        ls = super().start(n, names)
        self.begun, host, tell = [], ls[0].ls, ls[0].ls.own_turn.tell

        def told(resend=False):
            self.begun += [(e[2], max(host.own_turn.turns.values())[1] & ~sb.LS_TURN_HALF)
                           for e in host.relay.loc_events if e[0] == "begin"]
            return tell(resend)
        host.own_turn.tell = told
        return ls

    def check(self, rows, who=None):
        """Returns the stretches. No stretch begun on a report of two or more, no frame alone outside its player's
        own turn (or a menu), and no tap a racing player made lost."""
        for port, mask in self.begun:
            self.assertIn(mask, (1 << port, sb.LS_TURN_MENU), "a stretch begun on turn %02X" % mask)
        for seat, x, y in self.spans():
            for f in range(x, y + 1):
                self.assertIn(self.turn(f, 0), (1 << seat, sb.LS_TURN_MENU), "frame %d played alone" % f)
        for seat in who if who is not None else self.live:
            runs = sorted(r for (s, r), pad in self.press.items()
                          if s == seat and pad & self.TAG and self.many(r) and r < len(rows) - 40)
            frames = [f for f in range(len(rows)) if rows[f][seat] & self.TAG]
            for r in runs:                                              # each has a frame of its own, in order
                frames = [f for f in frames if f >= r]
                self.assertTrue(frames and frames[0] < r + 40, "seat %d's tap at its run %d was not played (%s)" % (
                    seat + 1, r, frames[:3]))
                frames.pop(0)
        return self.spans()

    def test_a_one_at_a_time_event_then_a_heat_of_two_and_back(self):
        self.turns = ((300, 1), (500, 2), (700, 3), (1000, 1), (1200, 0))
        self.taps(list(range(700, 760, 3)) + list(range(800, 1000, 7)))
        self.start(2)
        self.play(50)
        spans = self.check(self.same(1250))
        self.assertEqual([s for s, _, _ in spans], [0, 1, 0])
        self.assertEqual(spans[1][2], 699)                              # the stretch open at the change ends on its run
        self.assertGreaterEqual(spans[2][1], 1000)

    def test_two_turn_bytes_set_for_one_run_end_the_stretch_there_and_that_runs_pads_are_played(self):
        self.turns = ((300, 1), (650, 3), (651, 1), (900, 0))
        self.taps([650], seats=(1,))
        self.taps([650 + 2], seats=(0,))
        self.start(2)
        self.play(40)
        rows = self.same(950)
        spans = self.check(rows)
        self.assertEqual([(s, y) for s, _, y in spans][0], (0, 649))
        self.assertTrue(any(rows[f][1] & self.TAG for f in range(650, 690)))
        refused = [x for _, x, y in spans[1:] if y < x]                 # begun on a report that missed the run of two
        self.assertLessEqual(len(refused), 1)
        (_, x, y), = [sp for sp in spans[1:] if sp[2] >= sp[1]]
        self.assertGreaterEqual(x, 650 + sb.LS_RACE_RUNS)               # and then none until its pads are all played
        self.assertEqual(y, 899)

    def staggered(self, lag):
        """A heat whose turn bytes are set one after another: player 1's `lag` runs before player 2's."""
        self.turns = ((600, 1), (600 + lag, 3), (900, 0))
        self.taps(range(600 + lag, 600 + lag + 40, 2))                  # both race from the heat's first run
        self.start(2)
        self.play(38)
        rows = self.same(950)
        for seat, x, y in self.check(rows):
            self.assertLess(y, max(x, 600 + lag))                       # (y < x: begun on the old report, no frame of it)
        for seat in (0, 1):                                             # and as ever through the heat
            for f in range(700, 890):
                self.assertIn(rows[f][seat], [self.mash(seat, f - k) for k in range(1, 20)], "frame %d" % f)

    def test_a_heat_whose_turn_bytes_are_set_a_run_apart(self):
        self.staggered(1)

    def test_a_heat_whose_turn_bytes_are_set_3_runs_apart(self):
        self.staggered(3)

    def test_a_heat_whose_turn_bytes_are_set_6_runs_apart(self):
        self.staggered(6)

    def test_a_heat_whose_turn_bytes_are_set_14_runs_apart(self):
        self.staggered(14)

    def test_a_heat_run_again_and_a_turn_taken_again(self):
        self.turns = ((300, 3), (450, 0), (470, 3), (650, 0), (670, 1), (800, 0), (815, 1), (950, 3), (1100, 0))
        self.taps(list(range(300, 450, 9)) + list(range(470, 650, 9)) + list(range(950, 1100, 5)))
        self.start(2)
        self.play(48)
        spans = self.check(self.same(1150))
        self.assertEqual([s for s, _, _ in spans], [0, 0])
        self.assertEqual([y for _, _, y in spans], [799, 949])

    def test_a_seat_leaves_in_a_heat_and_no_console_plays_alone_after_it(self):
        self.turns = ((300, 7), (800, 4), (950, 3), (1150, 0))           # then the turn of the one who left
        self.taps(range(320, 760, 11), seats=(0, 1, 2))
        self.taps(range(960, 1140, 7))
        self.start(3)
        self.play(18)
        self.assertEqual(self.events, [])
        self.live.remove(2)
        self.ls[2].ls.end("our Saturn went quiet", over=False)
        self.play(45)
        self.assertEqual(self.check(self.same(1200, who=(0, 1)), who=(0, 1)), [])
        self.assertEqual(self.events, [])

    def test_ports_swapped_in_a_heat_the_next_turn_is_the_console_now_on_that_port(self):
        self.turns = ((300, 3), (700, 1), (900, 3), (1100, 0))
        self.start(2)
        a, b = self.ls
        self.play(17)
        self.assertEqual(self.events, [])
        at = a.ls.live_seats.seat_ports([b.hid, a.hid])                            # B's console plays port 1 from here
        self.assertIsNotNone(at)
        self.play(33)
        rows = self.same(1150)
        (port, x, y), = self.spans()
        self.assertEqual((port, self.relay.ports, y), (0, [1, 0], 899))
        for f in range(x, y + 1):
            self.assertEqual(rows[f], [self.mash(1, f), 0], "frame %d" % f)
        for f in range(920, 1090):                                      # the heat after it: both pads, swapped
            self.assertIn(rows[f][0], [self.mash(1, f - k) for k in range(1, 20)], "frame %d" % f)
            self.assertIn(rows[f][1], [self.mash(0, f - k) for k in range(1, 20)], "frame %d" % f)

    def test_a_seat_taken_off_its_port_in_its_own_turn_ends_the_stretch_and_none_follows(self):
        self.turns = ((300, 2), (2000, 0))
        self.start(3)
        a, b, c = self.ls
        self.play(15)
        self.assertEqual(self.relay.loc["src"], 1)
        at = a.ls.live_seats.seat_ports([a.hid, None, c.hid])
        self.assertGreaterEqual(at, self.relay.next)
        self.play(15)
        rows = self.same(800)
        (port, x, y), = self.spans()
        self.assertEqual((port, y), (1, at - 1))
        self.assertIsNone(self.relay.loc)
        self.assertEqual({r[1] for r in rows[at:]}, {0})

    def shuffled(self, seed):
        """Menus, turns and heats in a seeded order, some a run long, both players tapping through every heat."""
        rnd = random.Random(seed)
        run, turns = 250, []
        while run < 1150:
            turns.append((run, rnd.choice((0, 1, 2, 3, 3, 1, 2, sb.LS_TURN_MENU))))
            run += rnd.choice((1, 1, 2, 3, 5, 12, 40, 90, 160))
        self.turns = tuple(turns) + ((1150, 0),)
        self.taps([r for r in range(250, 1150) if self.many(r) and rnd.random() < 0.3])
        self.start(2)
        self.play(60)
        self.check(self.same(1200))

    def test_turns_in_any_order_1(self):
        self.shuffled(1)

    def test_turns_in_any_order_2(self):
        self.shuffled(2)

    def test_turns_in_any_order_3(self):
        self.shuffled(3)


def presses(rows, seat):
    """The frames a button of this seat's goes from up to down at, and how long it stays down."""
    v = [row[seat] for row in rows] + [0]
    return [(f, next(k for k in range(f, len(v)) if not v[k]) - f) for f in range(1, len(v)) if v[f] and not v[f - 1]]


class Menu(Session):
    """A menu any pad moves (LS_TURN_MENU): nobody plays alone, whatever two pads press."""
    PATTERNS = (("4 runs of 24, 12 apart", 60, (24, 24), 4, (0, 12)), ("5 runs of 46 and of 62", 60, (46, 62), 5, (0, 0)),
                ("6 runs of 80, 40 apart", 60, (80, 80), 6, (0, 40)), ("2 runs of 12, 6 apart", 30, (12, 12), 2, (0, 6)))

    def turn(self, run):
        return sb.LS_TURN_MENU

    def mash(self, seat, run):
        return (A, 0x2000)[seat] if run >= 60 and (run - self.off[seat]) % self.per[seat] < self.hold else 0

    def test_two_pads_pressing_play_as_with_the_switch_off_press_for_press_and_run_for_run(self):
        for name, rate, self.per, self.hold, self.off in self.PATTERNS:
            with self.subTest(name):
                self.FRAME = 1.0 / rate
                off, on = self.trace(False, 40), self.trace(True, 40)
                self.assertEqual(on, off)
                self.assertEqual(on[3], [])
                self.assertGreater(on[1][0], 39 * rate)
                for seat in (0, 1):
                    made = sum(1 for q in range(60, on[1][seat] - 20) if self.mash(seat, q) and not self.mash(seat, q - 1))
                    self.assertAlmostEqual(len(presses(on[0], seat)), made, delta=1)
                    self.assertGreater(made, 25)


class TwoPads(Session):
    """Presses during a turn, and across its start and end: what the switch may change, and nothing else."""
    BOUNDS = (300, 600, 900)
    turns = ((300, 1), (600, 2), (900, 1), (1100, 0))
    holds = ()              # (seat, first run, runs, button)

    def mash(self, seat, run):
        return next((k for s, a, n, k in self.holds if s == seat and a <= run < a + n), 0)

    def on(self):
        return self.trace(True, 45)[0]

    def test_a_button_the_skier_holds_as_its_turn_ends_is_one_press(self):
        for key in (A, START):
            self.holds = [(0, 560, 80, key), (1, 860, 100, key)]
            rows = self.on()
            for seat, first, length in ((0, 560, 80), (1, 860, 49)):    # (the second is cut by the next turn's start)
                (f, n), = presses(rows, seat)
                self.assertEqual(f, first)                              # at once, in its own turn
                self.assertGreaterEqual(n, min(length, 40 + self.d))    # ... and held until its later pads come round

    d = 6

    def test_a_start_held_by_the_waiting_player_is_one_press(self):
        self.holds = [(1, 585, 55, START), (1, 880, 50, START), (1, 1080, 50, START)]
        self.assertEqual([f >= a and f <= a + 20 for (f, _), a in zip(presses(self.on(), 1), (585, 880, 1080))], [True] * 3)
        self.assertEqual(len(presses(self.on(), 1)), 3)

    # the switch's known costs, each with its bound: a change that widens one fails here
    LOST = range(1, 7)          # runs into its own turn a new skier's tap is lost at (0.03 to 0.2 s)
    START_LATE = 10             # runs (0.33 s) a waiting player's START may act later than with the switch off
    OWN_TURN = 10               # runs into its own turn a button held from before it is a press by

    def both(self, holds):
        self.holds = holds
        return self.trace(False, 45)[0], self.trace(True, 45)[0]

    def late(self, rows, seat, run):
        """How long after `run` a press made then is played, in runs: [] (never) or one per time it is."""
        return [f - run for f, _ in presses(rows, seat) if -2 <= f - run < 90]

    def test_known_cost_a_new_skiers_tap_in_the_first_6_runs_of_its_turn_is_lost_and_no_other(self):
        for key in (A, START):
            for k in range(-1, 10):
                self.holds = [(0, 300 + k, 3, key), (1, 600 + k, 3, key), (0, 900 + k, 3, key)]
                rows = self.on()
                for seat, first, _, _ in self.holds:
                    got = self.late(rows, seat, first)
                    if k in self.LOST:
                        self.assertLessEqual(len(got), 1, (key, k, got))
                    else:
                        self.assertEqual(len(got), 1, "%04X %d runs into the turn at %d: %s" % (key, k, first - k, got))
                        self.assertLessEqual(got[0], 7)

    def test_known_cost_a_waiting_players_start_acts_up_to_10_runs_later_and_always_once(self):
        for k in (-150, -16, -9, -3):
            for hold in (3, 60):
                holds = [(1, 600 + k, hold, START), (1, 1100 + k, hold, START)]
                off, on = self.both(holds)
                for _, first, _, _ in holds:
                    (a,), (b,) = self.late(off, 1, first), self.late(on, 1, first)
                    self.assertLessEqual(0, b - a + 1, (k, hold, a, b))
                    self.assertLessEqual(b - a, self.START_LATE, (k, hold, a, b))

    def test_a_waiting_players_tap_in_anothers_turn_is_played_as_with_the_switch_off_or_not_at_all(self):
        for k in (-30, -9, -8, -7, -4, 0):
            holds = [(1, 600 + k, 3, A), (0, 900 + k, 3, A), (1, 1100 + k, 3, A)]
            off, on = self.both(holds)
            for seat, first, _, _ in holds:
                (a,), got = self.late(off, seat, first), self.late(on, seat, first)
                self.assertEqual(len(got), k > -7, (seat, first, got))      # the delay is 6 runs: later, its frame is after
                self.assertLessEqual(max(got + [a]) - a, 1, (seat, first, a, got))      # (the delays differ by a run)

    def test_a_button_held_over_the_end_of_anothers_turn_is_no_press_when_no_turn_of_its_own_follows(self):
        self.turns = ((300, 1), (600, 0), (700, 1), (1000, 0))
        for seats in (2, 3, 4):
            for k in (-200, -30, -9):
                self.holds = [(s, 600 + k, 50 - k, A) for s in range(1, seats)] + [(s, 800, 280, A) for s in range(1, seats)]
                rows = self.trace(True, 45, seats=seats)[0]
                for s in range(1, seats):
                    self.assertEqual(presses(rows, s), [], (seats, k, s))

    def test_known_cost_a_button_held_into_its_own_turn_is_one_press_in_the_turns_first_10_runs(self):
        for k in (-200, -30, -9):
            self.holds = [(1, 600 + k, 60 - k, A)]
            (f, n), = presses(self.on(), 1)
            self.assertTrue(600 <= f <= 600 + self.OWN_TURN, (k, f))
            self.assertEqual(f + n, 660)


class Trailing(Session):
    turns = ((200, 1),)

    def test_a_seat_sends_a_start_for_a_pad_frame_the_host_has_passed_twice(self):
        self.start(2)
        self.play(12)
        b, sent = self.ls[1].ls, []
        send = b.L._send
        b.L._send = lambda t, body, p: (sent.append(body) if t == sb.D_LS_IN else None, send(t, body, p))[1]
        done = b.seat_pads.host_next if b.seat_pads.host_pnext is None else b.seat_pads.host_pnext
        b.seat_pads.inputs.clear()
        b.seat_pads.inputs.update({done - 3: A, done - 2: START, done - 1: 0, done: 0})
        for _ in range(3):
            b.seat_pads.send()
        firsts = [struct.unpack(">IBIIB", body[:14])[3:] for body in sent[-3:]]
        self.assertEqual(firsts, [(done - 2, 3), (done - 2, 3), (done - 1, 2)])     # the A before it never; one before


class SlowPasses(Session):
    """Helpers that read only every 20 to 70 ms, and now and then after a stall: a stretch's own pads, a waiting player's
    START, held buttons and the end of a turn meet in one pass of the main loop."""

    def step(self, dt=0.25, skip=()):
        if not self.live or self.due is None:
            return super().step(dt, skip)
        self.clock.t += dt
        for i, l in enumerate(self.ls):
            if self.clock.t >= self.due[i]:
                self.due[i] = self.clock.t + (self.rng.uniform(0.15, 0.4) if self.rng.random() < 0.03 else
                                              self.rng.uniform(0.02, 0.07))
                l.on_readable(l.udp)
                data = self.late_up[i].get(self.clock.t)
                if data:
                    l.ls.from_saturn(data)
                l.finder.take_events()
                l.tick()

    def turn(self, run):
        return next(m for first, m in reversed(self.plan) if run >= first) | sb.LS_TURN_HALF

    def mash(self, seat, run):
        return self.held[seat][run]

    def test_every_console_plays_the_same_and_a_stretch_its_players_own_pads(self):
        starts = 0
        for seed, seats, loss in ((1, 2, 0.0), (2, 2, 0.02), (3, 3, 0.02), (4, 4, 0.02)):
            self.setUp()
            self.cons, self.live, self.due, self.rng = [], [], None, random.Random(seed)
            rng, self.plan, self.held = self.rng, [(0, 0)], []
            while self.plan[-1][0] < 1300:
                self.plan.append((self.plan[-1][0] + rng.choice((4, 5, 8, 30, 60, 120, 150)),
                                  rng.choice([1 << s for s in range(seats)] * 2 + [0, 3])))
            for _ in range(seats):
                h = []
                while len(h) < 2000:
                    h += [rng.choice((0, 0, A, 0x8000, A | 0x4000, START if rng.random() < 0.25 else 0))] * \
                        rng.choice((1, 1, 2, 3, 8, 40))
                self.held.append(h)
            self.start(seats)
            # play()'s own lines hand over nothing: the bytes wait here for the helper's next pass
            self.late_up, self.up = self.up, [mock.Mock(put=u.put, get=lambda now: b"") for u in self.up]
            self.udp_loss = self.udp_late = loss
            self.due = [self.clock.t] * seats
            self.play(38)
            rows = self.same(600)
            for port, x, last in self.spans():
                self.assertEqual([r[port] for r in rows[x:last + 1]], self.held[port][x:min(last + 1, len(rows))], (seed, x))
            self.assertGreater(len(self.spans()), 0)
            starts += sum(e[0] == "end" and e[5] == "a waiting player's START" for e in self.events)
            self.due = None
            self.tearDown()
        self.setUp()
        self.cons = []
        self.assertGreater(starts, 0)


class SaidRate(unittest.TestCase):
    def feed(self, said=30.0):
        t = [1000.0]
        f = sb.LsFeed(0, 2, 6, lambda: t[0], 2)
        f.use_said, f.said = True, said
        return f

    def seconds(self, f, *fps):
        for x in fps:
            f.fps = x
            f._rate_in()

    def test_a_word_proved_wrong_stays_dropped_after_a_slow_second(self):
        f = self.feed()
        self.seconds(f, *[60.0] * sb.LS_SAID_OVER)
        self.assertIsNone(f.cap)
        self.seconds(f, 20.0)
        self.assertIsNone(f.cap)


class Heat(Session):
    """A heat nobody plays alone in, from the session's first run: the switch must cost it no delay."""
    word = 3 | sb.LS_TURN_HALF

    def turn(self, run):
        return self.word

    def both(self, lat, fps, secs):
        """(delay changes, runs, stalls) with the switch off and on."""
        self.LAT, self.FRAME, out = lat, 1.0 / fps, []
        for on in (False, True):
            stalls = []
            end = self.tearDown
            self.tearDown = lambda: (stalls.extend(l.ls.feed.aux["stalls"] for l in self.ls), end())
            try:
                _, runs, delays, spans = self.trace(on, secs)
            finally:
                self.tearDown = end
            self.assertEqual(spans, [])
            out.append((delays, runs, stalls))
        return out

    def test_a_heat_has_the_same_delay_and_stalls_on_and_off_on_every_line(self):
        for lat in (0.03, 0.055, 0.09):
            for fps in (15, 20, 30):
                with self.subTest(lat=lat, fps=fps):
                    off, on = self.both(lat, fps, 45)
                    self.assertEqual(on, off)

    def test_a_word_of_30_on_a_screen_that_steps_60_times_a_second_is_dropped_once(self):
        for lat in (0.055, 0.09):
            with self.assertLogs("sbhelper", "INFO") as log:
                (d0, runs0, _), (d1, runs1, _) = self.both(lat, 60, 60)
            self.assertGreater(runs1[0], 0.985 * runs0[0], (lat, runs0, runs1))
            self.assertEqual(d1[-1][1], d0[-1][1], (lat, d0, d1))
            rates = [m.split(": ")[1] for m in log.output if "runs/s ->" in m]
            self.assertEqual(rates, ["60 runs/s -> 30", "30 runs/s -> 60"], (lat, d1))  # its word is not taken up again


class HeatAfterMenus(Heat):
    """A 60 runs/s menu, then the heat at 30: the shape Winter Heat has."""
    M = 600
    turn = lambda self, run: sb.LS_TURN_MENU if run < self.M else self.word          # noqa: E731
    step_s = lambda self, run: 1 / 60.0 if run < self.M else 1 / 30.0                # noqa: E731
    test_a_word_of_30_on_a_screen_that_steps_60_times_a_second_is_dropped_once = None

    def test_a_heat_has_the_same_delay_and_stalls_on_and_off_on_every_line(self):
        for lat in (0.03, 0.055, 0.09):
            with self.subTest(lat=lat):
                (d0, _, stalls0), (d1, _, stalls1) = self.both(lat, 60, 60)
                self.assertEqual((d1[-1][1], stalls1), (d0[-1][1], stalls0), (d0, d1))
                at = lambda d, run: [x for f, x in d if f <= run][-1]                # noqa: E731
                for run in range(self.M + 20, self.M + 1200, 20):
                    self.assertLessEqual(at(d1, run), at(d0, run), (run, d0, d1))


class Switch(Session):
    """--active-player off, the lockstep host's: no stretch, and the delay a hook without the active player gets."""
    HALF = sb.LS_TURN_HALF
    turns = ((300, 1 | HALF), (600, 2 | HALF), (900, 3 | HALF), (1100, 0))

    def turn(self, run):
        return super().turn(run, 0)

    def step_s(self, run):
        return 1 / 30.0 if self.turn(run) & self.HALF else 1 / 60.0

    def test_off_gives_no_stretch_and_the_delays_of_a_hook_without_it(self):
        off, plain, on = self.trace(False, 40), self.trace(True, 40, active=False), self.trace(True, 40)
        self.assertEqual((off[3], plain[3], len(on[3])), ([], [], 2))
        self.assertEqual([d for _, d in off[2]], [d for _, d in plain[2]])
        self.assertLessEqual(max(abs(a - b) for (a, _), (b, _) in zip(off[2], plain[2])), 2)    # a turn change is a packet
        self.assertLessEqual(abs(off[1][0] - plain[1][0]), 2)
        self.assertNotEqual(on[2], off[2])

    def test_the_hosts_switch_decides_and_a_running_game_follows_it(self):
        self.start(2)
        self.ls[1].active_player = False                                # a guest's own is nobody's
        self.play(8)
        self.assertIsNotNone(self.relay.loc)
        self.ls[0].active_player = False
        self.play(2)
        self.assertIsNone(self.relay.loc)
        f = self.ls[0].ls.feed
        f.measured = f.said + 5                                         # ... the said rate caps nothing any more
        self.assertEqual(f.rate, f.said + 5)
        f.measured = f.said
        self.play(20)
        self.same(700)
        self.assertEqual(len(self.spans()), 1)

    def test_it_is_logged_once_a_session_by_the_host(self):
        for on in (True, False):
            with mock.patch.object(sb.Links, "active_player", on), self.assertLogs("sbhelper", "INFO") as log:
                self.start(2)
                self.play(3)
            said = [m for m in log.output if "active player" in m]
            self.assertEqual(len(said), 1, said)
            self.assertIn("active player %s:" % ("on" if on else "off"), said[0])
            self.tearDown()
            self.setUp()
            self.cons = []


class Unplugged(Session):
    """A port nobody had at the start: unplugged on every console, in a stretch too."""
    turns = ((300, 1), (600, 2), (900, 0))

    def test_a_port_with_nobody_stays_unplugged_through_a_stretch_on_every_console(self):
        self.start(3)
        self.relay.absent.add(2)
        self.live = [0, 1]
        self.play(40)
        rows = self.same(950)
        self.assertEqual([s for s, _, _ in self.spans()], [0, 1])
        self.assertEqual({row[2] for row in rows}, {sb.LS_ABSENT[2]})


class LateWord(Session):
    turns = ((300, 1), (600, 2), (900, 1), (1100, 0))

    def test_a_word_of_a_stretch_that_is_over_is_not_taken_when_it_comes_late(self):
        self.start(2)
        b, host = self.ls[1].ls, self.ls[1].peers[self.ls[0].hid]
        words, take = [], b.own_turn.on_local
        b.own_turn.on_local = lambda p, body: (words.append(body), take(p, body))
        self.play(33)
        self.assertEqual(self.relay.loc["src"], 0)                      # seat 1's second turn: seat 2 has none now
        self.assertIsNone(b.feed.loc)
        old = next(w for w in words if struct.unpack(">IBBIII", w[:18])[4])
        take(host, old)
        self.assertEqual((b.feed.loc, b.own_turn.need), (None, None))


class Rate(Session):
    """The hook says the step rate with the turn (LS_TURN_HALF): the delay is that time in runs at the new rate from
    the report on, not two measured seconds later, and in a stretch too."""
    HALF = sb.LS_TURN_HALF
    turns = ((300, 1 | HALF), (700, 3 | HALF), (1000, 0))

    def turn(self, run):
        return super().turn(run, 0)     # a 60 runs/s screen, says the hook, until run 300 and from 1000

    def step_s(self, run):
        return 1 / 30.0 if self.turn(run) & self.HALF else 1 / 60.0

    def test_the_delay_is_counted_at_the_rate_the_hook_says_from_its_report_and_the_skier_plays_alone(self):
        self.start(2)
        a = self.ls[0].ls
        self.play(4.5)
        self.assertEqual((a.feed.rate, a.host_delay.step_rate()), (60.0, 60.0))
        before = self.relay.delay_now()
        while len(self.cons[0].rows) < 320:                             # run 300 is under a second ago
            self.play(0.1)
        self.assertEqual(a.feed.measured, 60.0)
        self.assertEqual(self.relay.loc["src"], 0)                      # LS_TURN_HALF is no player's bit
        self.assertEqual(a.host_delay.step_rate(), 30.0)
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

    def console(self, rows, seats=2):
        """A console of a room of `seats` that has been sent these rows as bundles 0-."""
        c = Console(self.exe, seats, 0)
        self.addCleanup(c.close)
        prev = bytes(2 * seats)
        for f, row in enumerate(rows):
            c.cmd("rx " + sb.ls_down(f, prev, sb.ls_row(row, 2), 2).hex())
            prev = sb.ls_row(row, 2)
        return c, prev

    def test_a_local_for_a_seat_the_room_has_not_is_refused(self):
        menu = sb.LS_TURN_MENU                                          # any seat's to play alone, as far as the turn goes
        for seats, seat in [(2, s) for s in (2, 3, 9, 40, 200, 255)] + [(3, 3), (3, 4), (4, 4), (4, 5), (4, 255)]:
            with self.subTest(seats=seats, seat=seat):
                c, prev = self.console([list(range(1, seats + 1))], seats)
                c.cmd("rx " + sb.ls_local(10, 9, seat).hex())
                c.cmd("step 0 %x" % menu)
                c.cmd("step 400 %x" % menu)
                self.assertEqual((c.waiting, len(c.rows)), (True, 1))   # run 1 waits for its bundle, none played alone
                row = sb.ls_row([0x0100 * k for k in range(1, seats + 1)], 2)
                c.cmd("rx " + sb.ls_down(1, prev, row, 2).hex())        # ... which the parser, idle again, reads
                self.assertEqual((c.waiting, c.rows[1:]), (False, [row.hex()]))

    def test_a_local_for_no_seat_leaves_the_stretch_before_it_as_it_was(self):
        menu = sb.LS_TURN_MENU
        for seats, seat in ((2, 2), (2, 255), (3, 3), (4, 4), (4, 200)):
            with self.subTest(seats=seats, seat=seat):
                c, _ = self.console([[0] * seats], seats)
                last = seats - 1
                c.cmd("rx " + sb.ls_local(5, 4, last).hex())            # runs 1-4, the last seat's own
                c.cmd("step 0 %x" % menu)
                c.cmd("step 400 %x" % menu)
                c.cmd("rx " + sb.ls_local(20, 19, seat).hex())
                for _ in range(3):
                    c.cmd("step 400 %x" % menu)
                mine = "0000" * last + "0400"
                self.assertEqual((c.waiting, c.rows[1:]), (False, [mine] * 4))
                c.cmd("step 400 %x" % menu)
                self.assertTrue(c.waiting)                              # and it still ends at run 5

    def test_a_local_for_each_seat_the_room_has_is_taken(self):
        for seats in (2, 3, 4):
            for seat in range(seats):
                with self.subTest(seats=seats, seat=seat):
                    c, _ = self.console([[0] * seats], seats)
                    c.cmd("rx " + sb.ls_local(10, 9, seat).hex())
                    c.cmd("step 0 %x" % (1 << seat))
                    for _ in range(3):
                        c.cmd("step 400 %x" % (1 << seat))
                    row = "0000" * seat + "0400" + "0000" * (seats - 1 - seat)
                    self.assertEqual((c.waiting, c.rows[1:]), (False, [row] * 3))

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

    def test_a_local_that_comes_while_two_compete_gives_no_run_alone_then_or_for_the_race_window_after(self):
        c, _ = self.console([[1, 2]])
        row = sb.ls_row([0x0400, 0], 2)
        prev = sb.ls_row([1, 2], 2)

        def step(run, turn):                                            # a run: is it played before its bundle is in?
            c.cmd("step 400 %x" % turn)
            alone = not c.waiting
            if c.waiting:
                c.cmd("rx " + sb.ls_down(run, prev if run == 1 else row, row, 2).hex())
            self.assertEqual((c.waiting, len(c.rows)), (False, run + 1), run)
            return alone
        c.cmd("step 0 0")                                               # run 0, from its bundle
        c.cmd("rx " + sb.ls_local(60, 59, 0).hex())                     # runs 1-59, says the host
        c.sent = []
        self.assertFalse(step(1, 3))                                    # two compete: not this console's alone
        ups = [(up[0], up[2]) for pkt in c.sent for up in sb.LsUpParser(2).feed(pkt) if not up[2] & sb.LS_VALID]
        self.assertTrue(ups and all(r == 1 and info & sb.LS_CAP_ENDED for r, info in ups), ups)
        self.assertFalse(step(2, 3))
        last = 2                                                        # the last run two competed at
        for run in range(3, last + sb.LS_RACE_RUNS + 6):
            if run == 8:
                c.cmd("rx " + sb.ls_local(70, 62, 0).hex())             # a new stretch, runs 8-69: its turn, says the game
            alone = step(run, 1)
            self.assertEqual(alone, run >= max(8, last + sb.LS_RACE_RUNS), run)
            if not alone and run >= 8:                                  # each refusal ends that LOCAL: the host's next
                c.cmd("rx " + sb.ls_local(70, 70 - run - 1, 0).hex())

    def test_two_compete_for_one_run_outside_any_local_and_the_window_holds_all_the_same(self):
        c, _ = self.console([[1, 2]])
        row, prev = sb.ls_row([0, 0], 2), sb.ls_row([1, 2], 2)
        c.cmd("step 0 0")
        for run in range(1, 5):                                         # run 3: two bytes set, this once
            c.cmd("step 0 %x" % (3 if run == 3 else 0))
            c.cmd("rx " + sb.ls_down(run, prev if run == 1 else row, row, 2).hex())
        c.cmd("rx " + sb.ls_local(60, 55, 0).hex())                     # runs 5-59
        for run in range(5, 3 + sb.LS_RACE_RUNS + 3):
            c.cmd("step 400 1")
            if c.waiting:
                self.assertLess(run, 3 + sb.LS_RACE_RUNS, run)
                c.cmd("rx " + (sb.ls_down(run, row, row, 2) + sb.ls_local(60, 60 - run - 1, 0)).hex())
            else:
                self.assertGreaterEqual(run, 3 + sb.LS_RACE_RUNS, run)

    def test_a_menus_turn_is_any_granted_consoles(self):
        c, _ = self.console([[1, 2]])
        c.cmd("rx " + sb.ls_local(10, 9, 1).hex())
        for _ in range(4):
            c.cmd("step 400 %x" % sb.LS_TURN_MENU)
        self.assertEqual((c.waiting, c.rows[1:]), (False, ["00000400"] * 3))

    def test_a_local_with_a_bad_check_is_not_taken(self):
        c, _ = self.console([[1, 2]])
        bad = bytearray(sb.ls_local(10, 9, 0))
        bad[2] ^= 4                                                     # taken, it would still cover run 1
        c.cmd("rx " + bytes(bad).hex())
        c.cmd("step 0 1")
        c.cmd("step 400 1")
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

    def test_a_turn_report_caps_the_measured_step_rate_and_never_stands_for_it(self):
        def play(f, clock, r, rate, secs, half):
            for _ in range(int(rate * secs)):
                r += 1
                clock.t += 1.0 / rate
                f.feed(sb.ls_up(r, 0, info=sb.LS_VALID | (half if r % 4 == 2 else 0), width=2, lead=sb.LS_LEAD_NONE))
            return r
        for on in (True, False):
            f, clock = self.feed()
            f.turns, f.use_said = True, on
            r = play(f, clock, 0, 60, 4, sb.LS_TURN_MENU)
            self.assertEqual((f.said, f.rate), (60.0, 60.0))
            r = play(f, clock, r, 30, 0.2, sb.LS_TURN_HALF | 1)
            self.assertEqual((f.said, f.measured, f.rate), (30.0, 60.0, 30.0 if on else 60.0))     # at its word
            r = play(f, clock, r, 17, 4, sb.LS_TURN_HALF | 1)
            self.assertAlmostEqual(f.rate, 17.0, delta=0.5)             # a game under its nominal rate counts as it runs
            r = play(f, clock, r, 40, 2, sb.LS_TURN_HALF | 1)           # faster than it said, two seconds: still its word
            self.assertEqual(f.rate, min(30.0, f.measured) if on else f.measured)
            r = play(f, clock, r, 40, 3, sb.LS_TURN_HALF | 1)           # ... and on: the word is wrong
            self.assertAlmostEqual(f.rate, 40.0, delta=1)
            r = play(f, clock, r, 30, 3, sb.LS_TURN_HALF | 1)           # at its word's rate again: wrong stays wrong
            self.assertIsNone(f.cap)
            play(f, clock, r, 60, 4, sb.LS_TURN_HALF | 1)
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
        self.assertEqual(dict(f.exact), {0: 0, 1: 0x0400})              # run 4's is not known to be played yet
        f.feed(sb.ls_up(4, 0x0100, info=sb.LS_STALL | sb.LS_CAP_TURN, width=2, lead=sb.LS_LEAD_NONE))
        self.assertNotIn(4, f.exact)                                    # it waits there
        f.feed(sb.ls_up(4, 0x0100, info=sb.LS_CAP_TURN, width=2, lead=sb.LS_LEAD_NONE))
        self.assertEqual(dict(f.exact), {0: 0, 1: 0x0400, 4: 0x0100})   # the wait is over: played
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
            self.assertEqual(len(f.trips.samples), run - 1)

    def test_the_hooks_own_leave_idles_its_pad_from_that_run_and_a_ctl_leave_does_not(self):
        f, _ = self.feed()
        f.leaving = True                                                # --debug-remote's leave: the hook never saw it
        f.feed(sb.ls_up(1, 0x0400, width=2, lead=sb.LS_LEAD_NONE))
        f.feed(sb.ls_up(2, 0x0F00, width=2, lead=sb.LS_LEAD_NONE | sb.LS_LEAD_LEAVE))
        f.feed(sb.ls_up(3, 0x0400, width=2, lead=sb.LS_LEAD_NONE))
        f.feed(sb.ls_up(4, 0x0400, width=2, lead=sb.LS_LEAD_NONE))
        self.assertEqual([f.exact[r] for r in (1, 2, 3)], [0x0400, 0, 0])

    def test_the_pad_of_the_run_its_game_ends_the_turn_at_is_never_one_it_played_alone(self):
        f, _ = self.feed()
        f.local(0, 1, 20)
        f.feed(sb.ls_up_local(3, [0x0400, 0x0400, 0]))
        f.feed(sb.ls_up(4, 0x0100, info=sb.LS_VALID | 5, width=2, lead=sb.LS_LEAD_NONE))   # run 4's first packet
        self.assertEqual(sorted(f.exact), [0, 1, 2, 3])                 # ... says nothing yet of who plays run 4
        f.feed(sb.ls_up(4, 0x0100, info=sb.LS_STALL | sb.LS_CAP_TURN | sb.LS_CAP_ENDED, width=2,
                        lead=sb.LS_LEAD_NONE))
        self.assertEqual((f.ended, sorted(f.exact)), (4, [0, 1, 2, 3]))
        f.feed(sb.ls_up(4, 0x0100, info=sb.LS_CAP_TURN | sb.LS_CAP_ENDED, width=2, lead=sb.LS_LEAD_NONE))
        f.feed(sb.ls_up(5, 0x0100, width=2, lead=sb.LS_LEAD_NONE))       # played from its bundle, and on
        self.assertEqual(sorted(f.exact), [0, 1, 2, 3])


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
        self.assertEqual(r.bundles[n + 17], sb.ls_row([0, 0x0400 + n + 16], 2))    # the ports swapped, and not before (seat 2 held)

    def test_only_a_start_pressed_in_the_stretch_ends_it(self):
        r = self.relay()
        n, d = r.next, r.delay
        for f in range(n, n + d):                                       # START already down as the stretch begins
            r.put(0, f, 0)
            r.put(1, f, START)
        r.emit()
        n = r.next
        r.loc_want, r.loc_w = (0, 0), 8
        r.emit()
        for f in (n, n + 1, n):                                         # (the same hold, the first one sent again)
            r.put(1, f, START)
        r.put(1, n + 3, 0x2000)
        self.assertIsNone(r.loc["y"])
        r.put(1, n + 5, START)                                          # let go, and pressed again
        self.assertEqual((r.loc["y"], r.latch), (n + 8, {1: n + 5}))

    def test_a_start_in_for_a_frame_to_come_is_played_before_a_stretch_begins(self):
        r = self.relay()
        n = r.next
        r.put(1, n + 2, START)
        r.loc_want, r.loc_w = (0, 0), 8
        for f in range(n, n + 6):
            r.put(0, f, 0)
            if f != n + 2:
                r.put(1, f, 0)
            r.emit()
        self.assertEqual((r.loc["x"], r.bundles[n + 2]), (n + 3, sb.ls_row([0, START], 2)))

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
            r.lput(0, run, 0x0200 if run == n + 7 else 0x0100)
        r.loc_want = None
        for f in range(n + d, n + d + 60):
            for s in (0, 1):
                r.put(s, f, 0x0400 if s == 0 else 0x10)
        r.emit()
        y = n + 8
        self.assertEqual([r.bundles[f][:2] for f in range(y, y + d)], [b"\x02\x00"] * d)     # its last pad, held
        self.assertEqual(r.bundles[y + d][:2], b"\x04\x00")

    def test_a_stretch_that_ends_at_its_first_run_idles_no_pad_and_none_begins_for_the_race_window(self):
        r = self.relay()
        n = r.next
        for f in range(n, n + 10):                                      # seat 1's pads as ever, sampled before it
            r.put(0, f, 0x0400)
            r.put(1, f, 0x10)
        r.loc_want, r.loc_w = (0, 0), 8
        r.emit()
        self.assertEqual(r.loc["x"], n)
        r.lend(0, n)                                                    # its game says two compete at that very run
        r.loc_want = (0, 0)                                             # (the reports have not caught up)
        r.emit()
        self.assertIsNone(r.loc)
        self.assertEqual((r.next, r.loc_from), (n + 10, n + sb.LS_RACE_RUNS))
        self.assertEqual([r.bundles[f][:2] for f in range(n, n + 4)], [b"\x04\x00"] * 4)     # none of its pads idled

    def stretch(self, r, n, others, y=8):
        """Frames n to n + y - 1 are seat 1's alone while the others' pads for them are others(frame, source)."""
        r.loc_want, r.loc_w = (0, 0), y
        r.emit()
        self.assertEqual(r.loc["x"], n)
        for k in range(y):
            for s in range(1, r.nsrc):
                r.put(s, r.pnext + k, others(n + k, s))
        for k in range(y):
            r.lput(0, n + k, 0)
        r.lend(0, n + y)
        r.loc_want = None
        r.emit()

    def after(self, r, n, pads):
        """The frames from n on, every source's pads[k][source] in for them: the rows bundled."""
        for k, row in enumerate(pads):
            for s, pad in enumerate(row):
                r.put(s, r.pnext, pad)
            r.emit()
        return [[int.from_bytes(r.bundles[n + k][2 * p:2 * p + 2], "big") for p in range(r.seats)] for k in range(len(pads))]

    def fresh(self, seats=2):
        r = sb.LsRelay(seats, 3, test_rooms.test_lobby.Clock(), 2)
        for f in range(3, 23):
            for s in range(seats):
                r.put(s, f, 0)
        r.emit()
        return r, r.next

    B = 0x0100

    def test_a_held_button_is_idle_until_it_is_let_go_bit_by_bit_and_a_new_press_plays_in_the_next_frame(self):
        A, B = 0x0400, self.B
        for seats in (2, 3, 4):
            r, n = self.fresh(seats)
            self.stretch(r, n, lambda f, s: A | B)
            rows = self.after(r, n + 8, [[0] + [x] * (seats - 1) for x in (A | B, A | B | 0x10, A, A | B, 0, A, A | B)])
            for s in range(1, seats):
                self.assertEqual([row[s] for row in rows], [0, 0x10, 0, B, 0, A, A | B], seats)

    def test_a_button_pressed_at_the_first_frame_after_a_stretch_plays(self):
        r, n = self.fresh()
        self.stretch(r, n, lambda f, s: 0)
        self.assertEqual([x[1] for x in self.after(r, n + 8, [[0, 0x0400], [0, 0x0400]])], [0x0400, 0x0400])

    def test_a_button_is_a_hold_only_when_the_pad_just_before_is_known(self):
        r, n = self.fresh()
        r.loc_want, r.loc_w = (0, 0), 8
        r.emit()
        r.put(1, r.pnext + 1, 0x0400)                                   # the only one of its pads that came in time
        for k in range(8):
            r.lput(0, n + k, 0)
        r.lend(0, n + 8)
        r.loc_want = None
        r.emit()
        self.assertEqual([x[1] for x in self.after(r, n + 8, [[0, 0x0400]])], [0x0400])

    def test_a_seats_own_stretch_ends_the_idling_of_its_button(self):
        r, n = self.fresh()
        self.stretch(r, n, lambda f, s: 0x0400)
        self.assertEqual([x[1] for x in self.after(r, n + 8, [[0, 0x0400]])], [0])
        r.loc_want, r.loc_w = (1, 1), 8
        r.emit()
        for k in range(8):
            r.lput(1, n + 9 + k, 0x0400)
        r.lend(1, n + 17)
        r.loc_want = None
        r.emit()
        self.assertEqual([x[1] for x in self.after(r, n + 17, [[0, 0x0400]] * 5)], [0x0400] * 5)

    def test_a_hold_across_two_stretches_stays_idle_and_a_release_between_them_counts(self):
        r, n = self.fresh()
        self.stretch(r, n, lambda f, s: 0x0400)
        self.assertEqual([x[1] for x in self.after(r, n + 8, [[0, 0x0400]] * 3)], [0] * 3)
        self.stretch(r, n + 11, lambda f, s: 0x0400)
        self.assertEqual([x[1] for x in self.after(r, n + 19, [[0, 0x0400]] * 2 + [[0, 0], [0, 0x0400]])], [0, 0, 0, 0x0400])
        self.stretch(r, n + 23, lambda f, s: 0)                         # let go in the stretch: the next press is new
        self.assertEqual([x[1] for x in self.after(r, n + 31, [[0, 0x0400]])], [0x0400])

    def test_the_start_that_ended_the_stretch_is_played_and_one_that_did_not_reach_it_is_not_lost(self):
        for at in (2, 7):                                               # the last: its stretch is ending already
            r, n = self.fresh()
            self.stretch(r, n, lambda f, s: START | 0x0400 if f >= n + at else 0x0400)
            rows = self.after(r, r.next, [[0, START | 0x0400]] * 3 + [[0, 0], [0, START]])
            self.assertEqual([x[1] for x in rows], [START] * 3 + [0, START], at)

    def test_a_start_whose_pad_comes_in_as_the_stretch_is_over_is_played(self):
        r, n = self.fresh()
        r.loc_want, r.loc_w = (0, 0), 8
        r.emit()
        for k in range(8):
            r.lput(0, n + k, 0)
        r.lend(0, n + 8)
        r.loc_want = None
        r.emit()
        self.assertIsNone(r.loc)
        for f in (r.pnext - 2, r.pnext - 1):
            r.put(1, f, START)
        self.assertEqual([x[1] for x in self.after(r, n + 8, [[0, START], [0, 0], [0, START]])], [START, 0, START])

    def test_unplugged_and_sync_pads_are_left_alone(self):
        r, n = self.fresh(3)
        r.absent.add(2)
        self.stretch(r, n, lambda f, s: 0x0400 if s == 1 else 0)
        sync = sb.LS_SYNC[2]
        r.consoles = {0, 1}
        self.assertEqual(self.after(r, n + 8, [[sync, sync, 0], [0, 0x0400, 0]])[0][1], sync)
        self.assertEqual(r.bundles[n + 9][4:], sb.LS_ABSENT[2].to_bytes(2, "big"))

    def test_after_a_stretch_shorter_than_the_delay_only_the_pads_sampled_in_it_are_not_played_again(self):
        r = self.relay(6)
        n, d = r.next, r.delay
        for f in range(n, n + 20):
            r.put(0, f, 0x0400)
            r.put(1, f, 0x10)
        r.loc_want, r.loc_w = (0, 0), 8
        r.emit()
        for run in range(n, n + 3):
            r.lput(0, run, 0x0100)
        r.lend(0, n + 3)
        r.emit()
        got = [r.bundles[f][:2] for f in range(n + 3, n + 12)]
        self.assertEqual(got, [b"\x04\x00"] * 3 + [b"\x01\x00"] * 3 + [b"\x04\x00"] * 3)   # runs n-3..n-1, n..n+2, then on

    def test_no_stretch_begins_before_the_frame_the_host_names(self):
        r = self.relay()
        n = r.next
        r.loc_want, r.loc_w, r.loc_from = (0, 0), 8, n + 5
        for f in range(r.delay + 40, r.delay + 60):
            for s in (0, 1):
                r.put(s, f, 0x10 + s)
        r.emit()
        self.assertEqual((r.loc["x"], r.next), (n + 5, n + 5))


class Want(unittest.TestCase):
    """OwnTurn.want alone: what the host does with a turn report."""

    def host(self, mask, run=500):
        ls = sb.Lockstep(type("L", (), {"view": type("V", (), {"title_for": staticmethod(lambda game: "WINTER HEAT")}), "active_player": True})())
        ls.relay = sb.LsRelay(2, 6, test_rooms.test_lobby.Clock(), 2)
        ls.own_turn.turns, ls.game = {0: (run, mask), 1: (run - 4, 0)}, WH4
        return ls

    def test_one_player_competing_is_wanted_and_two_or_a_mixed_report_never(self):
        for mask, want in ((1, (0, 0)), (2, (1, 1)), (sb.LS_TURN_MENU, None), (0, None), (3, None), (4, None),
                           (sb.LS_TURN_MENU | 1, None), (1 | sb.LS_TURN_HALF, (0, 0)), (3 | sb.LS_TURN_HALF, None)):
            ls = self.host(mask)
            self.assertEqual(ls.own_turn.want(), want, "turn %02X" % mask)
            self.assertEqual(ls.relay.loc_from, 500 + 3 + sb.LS_RACE_RUNS if mask & 3 == 3 else 0, "turn %02X" % mask)

    def test_a_console_that_reports_no_turn_is_never_let_play_alone(self):
        ls = self.host(2)
        self.assertEqual(ls.own_turn.want(), (1, 1))
        del ls.own_turn.turns[1]                                                 # its hook has no active player: seat 1's says so
        self.assertIsNone(ls.own_turn.want())

    def test_after_a_report_of_two_none_begins_for_the_race_window_past_the_next_report(self):
        ls = self.host(3, 500)
        self.assertIsNone(ls.own_turn.want())
        ls.own_turn.turns[0] = (504, 1)                                          # the heat ended at run 501, 502 or 503
        self.assertEqual(ls.own_turn.want(), (0, 0))                      # wanted, and the relay holds it back:
        self.assertEqual(ls.relay.loc_from, 503 + sb.LS_RACE_RUNS)      # no console plays alone before (lsnet.h)


if __name__ == "__main__":
    unittest.main()
