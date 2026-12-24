#!/usr/bin/env python3
"""A session's shared save from one console's backup RAM to every console: saves.c and sbc.c built for the host
(csaves_main.c) against real Helpers in a room, over a line that loses, repeats, delays and damages answers. What must
hold: every console starts with the host's save, or does not start.
  /usr/bin/python3 -m unittest -v test_saves      (from helper/tests; needs a host cc)"""

import os
import select
import shutil
import struct
import subprocess
import tempfile
import unittest

import test_lobby
from test_bupraw import image
from test_rooms import BM, Rooms, StartWindow

HERE = os.path.dirname(os.path.abspath(__file__))
SB = test_lobby.SB
sb = test_lobby.sb
NAME, MAX = "BOMBERSO_01", 36 + 0x3000
CAPS = StartWindow.CAPS | sb.CAP_DEBUG
UNDER_TEST = {"saves.c": "SAVES_UNDER_TEST", "sbc.c": "SBC_UNDER_TEST", "bupraw.c": "BUPRAW_UNDER_TEST"}
SOURCES = ["saves.c", "sbc.c", "sbframe.c", "bupraw.c"]


def build(cls, out="csaves", main="csaves_main.c", sources=SOURCES):
    cc = shutil.which("cc")
    if not cc:
        raise unittest.SkipTest("no host cc")
    cls.bin = tempfile.mkdtemp()
    cls.exe = os.path.join(cls.bin, out)
    subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                           "-D_POSIX_C_SOURCE=200809L", "-I", os.path.join(HERE, "stub"), "-I", SB, "-o", cls.exe,
                           os.path.join(HERE, main)] +
                          [os.environ.get(UNDER_TEST.get(s, "")) or os.path.join(SB, s) for s in sources])


def backup(data, name=NAME):
    """A console's backup RAM with this save (None: without)."""
    if data is None:
        return image([])
    blocks, k = [2], 1
    while 30 + 60 * (k - 1) < 2 * (k - 1) + 2 + len(data):
        k += 1
        blocks.append(k + 1)
    return image([(name.encode(), b"COMMENT", 1, 0x01785B03, data, blocks)])


class Console(test_lobby.CClient):
    """One console's room program on a Helper. fault(n, type, body, reply) -> the byte strings that reach the Saturn for
    its n-th request since arm() (None: the reply alone)."""

    def __init__(self, exe, helper, dirname):
        super().__init__(exe, helper)
        self.dir, self.fault, self.n = dirname, None, 0

    def arm(self, fault):
        self.fault, self.n = fault, 0

    def ram(self, data, name=NAME):
        p = os.path.join(self.dir, "ram-%s.bin" % self.h.links.name)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) and len(data) == 32768 else backup(data, name))
        assert self("img " + p) == "ok"

    def __call__(self, line):
        self.p.stdin.write((line + "\n").encode())
        self.p.stdin.flush()
        out = self.p.stdout.fileno()
        while True:
            ready = select.select([out, self.c_out], [], [], 20)[0]
            if not ready:
                raise AssertionError("no answer to " + line)
            if self.c_out in ready:
                for t, seq, body in self.dec.feed(os.read(self.c_out, 65536)):
                    self.sent.append((t, body))
                    reply = self.h.handle(self.h.call, t, seq, body)
                    for x in [reply] if self.fault is None else self.fault(self.n, t, body, reply):
                        if x:
                            os.write(self.c_in, x)
                    self.n += 1
            elif out in ready:
                return self.p.stdout.readline().decode().strip()

    def take(self):
        """(saves_take's length, own, the bytes); nothing was written past the buffer."""
        r = self("take %s %d" % (NAME, MAX)).split()
        assert r[2] == "0", r[:3]
        return int(r[0]), int(r[1]), bytes.fromhex(r[3]) if len(r) > 3 else b""


def damaged(reply):
    x = bytearray(reply)
    x[len(x) // 2] ^= 0x10
    return bytes(x)


def none(reply):
    """The answer that says the session has no save."""
    t, seq, _ = sb.Decoder().feed(reply)[0]
    return sb.encode(t, seq, bytes(5))


def refused(reply):
    return sb.encode(sb.T_ERROR, sb.Decoder().feed(reply)[0][1], bytes([sb.E_BUSY, 0]))


class Base(Rooms):
    HOST = bytes((i * 7 + 3) & 0xFF for i in range(290))
    GUEST = b"another player's file " * 12
    CAPS = CAPS
    bm_room, ask, go, opened = StartWindow.bm_room, StartWindow.ask, StartWindow.go, StartWindow.opened

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build(cls)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.bin)
        super().tearDownClass()

    def console(self, l, data, caps=None):
        """l's Saturn on the room's disc, its own file `data`: HELLO, then its save goes up."""
        pf = os.path.join(self.dir, l.name + ".txt")
        with open(pf, "w") as f:
            f.write(l.name + "\n")
        h = sb.Helper(pf, links=l, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        h.call, h.seq = h.new_call(), 0
        c = Console(self.exe, h, self.dir)
        self.addCleanup(c.close)
        c.ram(data)
        self.assertEqual(c("hello %X %X SATURN BOMBERMAN" % (self.CAPS if caps is None else caps, BM))[:2], "ok")
        return c

    def send(self, c, ok=1):
        self.assertEqual(c("send %s %d" % (NAME, MAX)).split()[0], str(ok))

    def room(self, *names, saves=None, caps=None, watch=()):
        """A room's start on the disc, every save up, every session open: ([links], [consoles])."""
        ls = self.bm_room(*names)
        for l in ls:
            if l.name in watch:
                ls[0].rooms.seat(l.hid, None)
        self.advance(1.0)
        ls[0].rooms.start()
        saves = saves or [self.HOST] + [self.GUEST] * (len(ls) - 1)
        cs = [self.console(l, s, (caps or {}).get(l.name)) for l, s in zip(ls, saves)]
        for c in cs:
            self.send(c)
        self.opened(*ls)
        return ls, cs

    def start(self, *cs):
        for c in cs:
            self.assertEqual(c("poll")[:10], "2 %08X" % BM)

    def file(self, data):
        """The save as every console must hold it: its BupDir and data."""
        return (NAME.encode() + b"\0" + b"COMMENT\0\0\0\0" + b"\1" + struct.pack(">II", 0x01785B03, len(data)) +
                struct.pack(">H", len(backup_blocks(data))) + b"\0\0" + data)


def backup_blocks(data):
    k = 1
    while 30 + 60 * (k - 1) < 2 * (k - 1) + 2 + len(data):
        k += 1
    return range(k)


class Exchange(Base):
    """One room's exchange, each answer of it lost, late, repeated or damaged in turn."""

    def test_every_console_a_watcher_too_has_the_hosts_save_and_only_the_host_may_write(self):
        ls, cs = self.room("A", "B", "C", "D", watch=("D",))
        self.assertIsNone(ls[3].ls.seat)
        self.start(*cs)
        self.assertEqual([c.take() for c in cs], [(36 + 290, own, self.file(self.HOST)) for own in (1, 0, 0, 0)])
        self.assertEqual([c("go %X" % BM)[0] for c in cs], ["1"] * 4)

    def test_a_host_with_no_save_and_every_console_plays_without_one(self):
        ls, cs = self.room("A", "B", saves=[None, self.GUEST])
        self.start(*cs)
        self.assertEqual([c.take() for c in cs], [(0, 1, b""), (0, 0, b"")])       # the host's game may make its file

    def test_a_host_whose_file_is_broken_shares_none_and_never_writes(self):
        broken = bytearray(backup(self.HOST))
        broken[2 * 64 + 34:2 * 64 + 36] = struct.pack(">H", 600)        # its block list runs off the device
        ls, cs = self.room("A", "B", saves=[bytes(broken), self.GUEST])
        self.start(*cs)
        self.assertEqual([c.take() for c in cs], [(0, 0, b""), (0, 0, b"")])

    def steps(self, c):
        """The requests an undisturbed take makes."""
        c.arm(None)
        good = c.take()
        self.assertGreater(good[0], 0)
        return c.n, good

    def test_one_bad_answer_at_any_step_changes_nothing(self):
        ls, cs = self.room("A", "B")
        self.start(*cs)
        for c in cs:
            n, good = self.steps(c)
            self.assertGreaterEqual(n, 1)
            for k in range(n):
                late = []
                for what, fault in (
                        ("lost", lambda i, t, b, r: [None if i == k else r]),
                        ("twice", lambda i, t, b, r: [r, r] if i == k else [r]),
                        ("damaged", lambda i, t, b, r: [damaged(r) if i == k else r]),
                        ("cut off", lambda i, t, b, r: [r[:-3] if i == k else r]),
                        ("noise before it", lambda i, t, b, r: [b"\xA5\x7E\x33\xA5\xA5" + r if i == k else r]),
                        ("late", lambda i, t, b, r: late.append(r) or [None] if i == k else [late.pop(), r]
                                if late else [r])):
                    c.arm(fault)
                    self.assertEqual(c.take(), good, "%s at step %d" % (what, k))

    def test_an_answer_that_never_comes_or_is_a_refusal_is_no_start(self):
        ls, cs = self.room("A", "B")
        self.start(*cs)
        for c in cs:
            n, good = self.steps(c)
            for k in range(n):
                c.arm(lambda i, t, b, r: [r] if i < k else [None])
                self.assertEqual(c.take(), (-1, 0, b""), "silent from step %d" % k)
                c.arm(lambda i, t, b, r: [r if i < k else refused(r)])
                self.assertEqual(c.take(), (-1, 0, b""), "refused at step %d" % k)
                c.arm(lambda i, t, b, r: [r if i < k else none(r)])
                self.assertEqual(c.take(), (-1 if k else 0, 0, b""), "none from step %d on" % k)
            c.arm(None)
            self.assertEqual(c.take(), good)                     # offered again: whole

    def test_a_save_that_goes_up_over_a_bad_line_is_whole_or_holds_the_start(self):
        a, b = self.bm_room("A", "B")
        a.rooms.start()
        ca, cb = self.console(a, self.HOST), self.console(b, None)
        self.send(cb)
        ca.arm(lambda i, t, bd, r: [None] if i % 2 else [r])        # every other answer lost
        self.send(ca)
        self.assertEqual((a.my_save, a.save_due), (self.file(self.HOST), False))
        ca.arm(lambda i, t, bd, r: [None] if i < 6 else [r])        # six lost: two whole tries
        self.send(ca)
        self.assertEqual(a.my_save, self.file(self.HOST))
        self.assertEqual(ca("hello %X %X SATURN BOMBERMAN" % (self.CAPS, BM))[:2], "ok")
        ca.arm(lambda i, t, bd, r: [None])
        self.send(ca, ok=0)

    def test_a_save_that_is_not_this_discs_is_no_start(self):
        ls, cs = self.room("A", "B")
        good = ls[0].ls.shared
        for bad in (b"OTHERGAME_1" + good[11:], good[:28] + struct.pack(">I", 289) + good[32:], good[:30]):
            for l in ls:
                l.ls.shared, l.ls.packed = bad, None
            self.start(*cs)
            self.assertEqual([c.take() for c in cs], [(-1, 0, b"")] * 2, bad[:12])


class Start(Base):
    """What the rest of the room sees, by the helper's own limits."""

    def playing(self, *ls):
        return [bool(l.ls.active) for l in ls]

    def fails(self, c, offers=3):
        """main.c's start_save on a line that loses every SAVE: three offers, 3 s of tries each."""
        c.arm(lambda i, t, b, r: [None])
        for _ in range(offers):
            c.fault = None
            self.assertEqual(c("poll")[0], "2")                 # the helper offers the start again by itself
            c.fault = lambda i, t, b, r: [None]
            self.assertEqual(c.take()[0], -1)
            self.advance(3.5, dt=0.5)
        c.fault = None

    def test_a_guest_that_fails_three_times_never_starts_and_the_rest_play_on(self):
        (a, b, c), cs = self.room("A", "B", "C")
        self.start(*cs)
        for x in cs[:2]:
            self.assertGreater(x.take()[0], 0)
            self.assertEqual(x("go %X" % BM)[0], "1")
        self.fails(cs[2])
        self.assertTrue(c.ls.pending)
        self.assertNotIn(a.ls.recv[c.hid], a.ls.relay.dead)     # held for it meanwhile
        t0 = self.clock.t
        self.until(lambda: c.ls.sid is None, sb.LS_PENDING_S + 1, "C's session ends 20 s after its last SAVE?")
        self.assertGreater(self.clock.t - t0, sb.LS_PENDING_S - 5)
        self.advance(1.0)
        self.assertIn(2, a.ls.relay.dead)
        self.assertEqual(self.playing(a, b, c), [True, True, False])

    def test_a_host_that_fails_three_times_sends_everyone_back(self):
        (a, b), cs = self.room("A", "B")
        self.start(*cs)
        self.assertGreater(cs[1].take()[0], 0)
        self.assertEqual(cs[1]("go %X" % BM)[0], "1")
        self.fails(cs[0])
        self.advance(sb.LS_PENDING_S + 3, dt=0.5)
        self.assertEqual((a.ls.sid, b.ls.sid), (None, None))
        self.assertEqual(a.rooms.room().phase, sb.PH_IDLE)
        self.assertTrue(b.returning)

    def test_a_save_that_comes_on_the_third_offer_starts(self):
        (a, b), cs = self.room("A", "B")
        self.start(*cs)
        self.fails(cs[1], 2)
        self.start(cs[1])
        self.assertEqual(cs[1].take(), (326, 0, self.file(self.HOST)))
        self.assertEqual(cs[1]("go %X" % BM)[0], "1")
        self.assertTrue(b.ls.active)

    def test_a_host_whose_save_never_went_up_starts_nobody(self):
        """No session opens without its save: nobody has one the others lack; the room gives the start up."""
        a, b = self.bm_room("A", "B")
        a.rooms.start()
        ca, cb = self.console(a, self.HOST), self.console(b, None)
        self.send(cb)
        ca.arm(lambda i, t, bd, r: [None] if i else [r])
        self.send(ca, ok=0)
        ca.arm(None)
        self.advance(100, dt=0.5)
        self.assertEqual((a.ls.sid, b.ls.sid), (None, None))
        self.assertEqual([c("poll")[0] for c in (ca, cb)], ["1", "1"])
        self.advance(sb.START_EXPIRE_S - 90, dt=0.5)
        self.assertEqual(a.rooms.room().phase, sb.PH_IDLE)


class NoneIsNone(Base):
    """"No save" only when every console of the session is told so."""

    def held(self, l):
        """l's helper never gets the host's save."""
        l.ls._on_save = lambda p, body: None

    def test_a_helper_still_waiting_for_the_save_says_neither_none_nor_go(self):
        a, b = self.bm_room("A", "B")
        self.held(b)
        a.rooms.start()
        ca, cb = self.console(a, self.HOST), self.console(b, None)
        self.send(ca)
        self.send(cb)
        self.until(lambda: b.ls.pending, 10, "B's session opens")
        self.assertTrue(b.ls.save_wait)
        self.assertEqual(cb("poll")[0], "1")                    # no START
        self.assertEqual(self.ask(cb.h, sb.T_SAVE_Q, b"\0\0\x79"), (sb.T_ERROR, bytes([sb.E_BUSY, 0])))
        self.assertEqual(cb.take()[0], -1)
        self.assertEqual(self.go(cb.h), (sb.T_ERROR, bytes([sb.E_NO_MATCH, 0])))
        self.advance(sb.LS_PENDING_S + 1, dt=0.5)
        self.assertIsNone(b.ls.sid)

    def test_a_session_begun_again_is_offered_again_first(self):
        """Its START was the last session's: neither the save nor the GO goes to the new one."""
        (a, b), cs = self.room("A", "B")
        self.start(cs[1])
        ls = b.ls
        ls._begin(ls.sid ^ 0x10, BM, ls.seats, ls.delay, ls.src, a.hid, ls.width, ls.srcs)
        ls.shared = b"another session's save"
        self.assertEqual(cs[1].take()[0], -1)
        self.assertEqual(self.go(cs[1].h)[0], sb.T_ERROR)
        self.assertFalse(ls.active)
        self.start(cs[1])
        self.assertEqual(self.go(cs[1].h)[0], sb.T_GO_ACK)

    def test_a_session_that_ended_is_no_go(self):
        (a, b), cs = self.room("A", "B")
        self.start(cs[1])
        a.rooms.end_game()
        self.advance(1.0)
        self.assertEqual(cs[1].take()[0], 0)
        self.assertEqual(self.go(cs[1].h)[0], sb.T_ERROR)

    def test_a_host_that_sends_another_save_later_changes_nothing(self):
        (a, b), cs = self.room("A", "B")
        self.start(cs[1])
        sid = a.ls.sid
        cs[0].ram(self.GUEST)
        self.assertEqual(cs[0]("hello %X %X SATURN BOMBERMAN" % (self.CAPS, BM))[:2], "ok")
        self.send(cs[0])
        self.assertEqual(a.ls.sid, sid)
        self.start(cs[0])
        self.assertEqual([c.take() for c in cs], [(326, 0, self.file(self.HOST))] * 2)      # nor is the new file written

    def test_a_save_longer_than_a_helper_takes_is_no_start(self):
        a, b = self.bm_room("A", "B")
        start = a.ls.save_start
        a.ls.save_start = lambda: struct.pack(">HI", sb.SAVE_MAX + 1, 0) if a.ls.shared else start()
        a.rooms.start()
        ca, cb = self.console(a, self.HOST), self.console(b, None)
        self.send(ca)
        self.send(cb)
        self.until(lambda: b.ls.pending, 10, "B's session opens")
        self.assertEqual(cb("poll")[0], "1")
        self.assertEqual(self.go(cb.h)[0], sb.T_ERROR)
        p = next(p for p in b.peers.values() if p.hid == a.hid)
        b.ls._on_save(p, struct.pack(">IHH", b.ls.sid, 0, 0))   # nor does an empty piece make it whole
        self.assertTrue(b.ls.save_wait)


if __name__ == "__main__":
    unittest.main()
