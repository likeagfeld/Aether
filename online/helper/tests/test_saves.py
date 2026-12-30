#!/usr/bin/env python3
"""A session's shared save from one console's backup RAM to every console: saves.c and sbc.c built for the host
(csaves_main.c) against real Helpers in a room, over a line that loses, repeats, delays and damages answers. What must
hold: every console starts with the host's save, or does not start. Both exchanges, the plain one of the discs already made
and the packed one, in every mix of old and new; and the packed form itself (savepack.c) against sbhelper.py's twin.
  /usr/bin/python3 -m unittest -v test_saves      (from helper/tests; needs a host cc)"""

import os
import random
import select
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest import mock

import test_lobby
from test_bupraw import image
from test_rooms import BM, Rooms, StartWindow

HERE = os.path.dirname(os.path.abspath(__file__))
SB = test_lobby.SB
sb = test_lobby.sb
NAME, MAX = "BOMBERSO_01", 36 + 0x3000
CAPS = StartWindow.CAPS | sb.CAP_DEBUG
PACKED = CAPS | sb.CAP_SAVE_PACKED
UNDER_TEST = {"saves.c": "SAVES_UNDER_TEST", "savepack.c": "SAVEPACK_UNDER_TEST", "sbc.c": "SBC_UNDER_TEST", "bupraw.c": "BUPRAW_UNDER_TEST"}
SOURCES = ["saves.c", "savepack.c", "sbc.c", "sbframe.c", "bupraw.c"]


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
    return sb.encode(t, seq, bytes(sb.SAVE_Z_HEAD if t == sb.T_SAVE_Z else 5))


def refused(reply):
    return sb.encode(sb.T_ERROR, sb.Decoder().feed(reply)[0][1], bytes([sb.E_BUSY, 0]))


class OldHelper(sb.Helper):
    """A helper before SAVE_HAVE: it does not know the capability, nor ever hears the new messages."""

    def handle(self, call, ftype, seq, body):
        assert ftype not in (sb.T_SAVE_HAVE, sb.T_SAVE_ZPUT, sb.T_SAVE_ZQ), "%02X to an older helper" % ftype
        if ftype == sb.T_HELLO:
            caps = struct.unpack(">I", body[1:5])[0] & ~sb.CAP_SAVE_PACKED
            body = body[:1] + struct.pack(">I", caps) + body[5:]
        return super().handle(call, ftype, seq, body)


class Base(Rooms):
    HOST = bytes((i * 7 + 3) & 0xFF for i in range(290))
    GUEST = b"another player's file " * 12
    CAPS = CAPS                                         # what a disc says ...
    ODD = {}                                            # ... but for these names' ...
    OLD = ()                                            # ... and the names whose helper is an older one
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
        h = (OldHelper if l.name in self.OLD else sb.Helper)(pf, links=l, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        h.call, h.seq = h.new_call(), 0
        c = Console(self.exe, h, self.dir)
        self.addCleanup(c.close)
        c.ram(data)
        self.assertEqual(c("hello %X %X SATURN BOMBERMAN" % (self.caps_of(l) if caps is None else caps, BM))[:2], "ok")
        return c

    def caps_of(self, l):
        return self.ODD.get(l.name, self.CAPS)

    def packed(self, l):
        return bool(self.caps_of(l) & sb.CAP_SAVE_PACKED) and l.name not in self.OLD

    def send(self, c, ok=1):
        self.assertEqual(c("send %s %d" % (NAME, MAX)).split()[0], str(ok))

    def room(self, *names, saves=None, caps=None, watch=()):
        """A room's start on the disc, every save up, every session open: ([links], [consoles])."""
        ls = self.bm_room(*names)
        for l in ls:
            if l.name in watch:
                ls[0].rooms.seat(l.hid, None)
        self.advance(1.0)
        ls[0].rooms.host_start.press()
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
        a.rooms.host_start.press()
        ca, cb = self.console(a, self.HOST), self.console(b, None)
        self.send(cb)
        ca.arm(lambda i, t, bd, r: [None] if i % 2 else [r])        # every other answer lost
        self.send(ca)
        self.assertEqual((a.my_save, a.save_due), (self.file(self.HOST), False))
        ca.arm(lambda i, t, bd, r: [None] if i < 6 else [r])        # six lost: two whole tries
        self.send(ca)
        self.assertEqual(a.my_save, self.file(self.HOST))
        self.assertEqual(ca("hello %X %X SATURN BOMBERMAN" % (self.caps_of(a), BM))[:2], "ok")
        ca.arm(lambda i, t, bd, r: [None])
        self.send(ca, ok=0)

    def test_a_file_of_the_same_length_changed_since_is_neither_taken_nor_written(self):
        """The host's file is not the one that went up; a guest's is as long as the host's."""
        ls, cs = self.room("A", "B", saves=[self.HOST, self.HOST[::-1]])
        cs[0].ram(self.HOST[:-1] + b"!")
        self.start(*cs)
        self.assertEqual([c.take() for c in cs], [(326, 0, self.file(self.HOST))] * 2)

    def test_a_save_that_is_not_this_discs_is_no_start(self):
        ls, cs = self.room("A", "B")
        good = ls[0].ls.shared_save.data
        for bad in (b"OTHERGAME_1" + good[11:], good[:28] + struct.pack(">I", 289) + good[32:], good[:30]):
            for l in ls:
                l.ls.shared_save.data, l.ls.shared_save.packed = bad, None
            self.start(*cs)
            self.assertEqual([c.take() for c in cs], [(-1, 0, b"")] * 2, bad[:12])


class ExchangePacked(Exchange):
    """The same, packed."""
    CAPS = PACKED

    def test_the_host_reads_only_the_head_and_a_guest_the_packed_save(self):
        ls, cs = self.room("A", "B", saves=[bytes(3000), None])
        self.start(*cs)
        for c in cs:
            c.sent.clear()
            self.assertEqual(c.take(), (3036, int(c is cs[0]), self.file(bytes(3000))))
        self.assertEqual(cs[0].sent, [(sb.T_SAVE_ZQ, b"\0\0\0")])
        self.assertEqual([t for t, _ in cs[1].sent], [sb.T_SAVE_ZQ])             # one piece: 3,036 bytes in under 115

    def test_a_save_the_helper_has_is_not_sent_again_and_a_changed_one_is(self):
        a, b = self.bm_room("A", "B")
        c = self.console(a, self.HOST)

        def went(data, game=BM):
            c.ram(data)
            c("hello %X %X SATURN BOMBERMAN" % (self.CAPS, game))
            self.assertTrue(a.save_due)
            c.sent.clear()
            self.send(c)
            self.assertEqual((a.my_save, a.save_due), (b"" if data is None else self.file(data), False))
            return [t for t, _ in c.sent]
        first = went(self.HOST)
        self.assertEqual((first[0], set(first[1:])), (sb.T_SAVE_HAVE, {sb.T_SAVE_ZPUT}))
        self.assertEqual(went(self.HOST), [sb.T_SAVE_HAVE])
        self.assertEqual(went(None), [sb.T_SAVE_HAVE])
        self.assertIn(sb.T_SAVE_ZPUT, went(self.HOST[:-1] + b"!"))      # as long, not the same
        self.assertEqual(went(self.HOST[:-1] + b"!"), [sb.T_SAVE_HAVE])
        self.assertIn(sb.T_SAVE_ZPUT, went(self.HOST))                  # the older one is no longer kept
        for game in (1, 2, 3):
            self.assertIn(sb.T_SAVE_ZPUT, went(self.HOST, game))        # another game's is asked for
        self.assertEqual(went(self.HOST), [sb.T_SAVE_HAVE])
        for game in range(1, 5):
            went(self.GUEST, game)
        self.assertEqual(len(c.h.saves.kept), 4)
        self.assertIn(sb.T_SAVE_ZPUT, went(self.HOST))

    def test_a_save_that_does_not_pack_goes_plain(self):
        noise = random.Random(5).randbytes(700) if hasattr(random.Random, "randbytes") else os.urandom(700)
        ls, cs = self.room("A", "B", saves=[noise, None])
        self.assertEqual(ls[0].ls.shared_save.packed, ls[0].ls.shared_save.data)
        self.start(*cs)
        self.assertEqual([c.take() for c in cs], [(736, own, self.file(noise)) for own in (1, 0)])

    def answer(self, c, change):
        """The guest's take with every SAVE_Z's body rewritten, its frame whole."""
        def fault(i, t, b, r):
            _, seq, body = sb.Decoder().feed(r)[0]
            return [sb.encode(sb.T_SAVE_Z, seq, change(body))]
        c.arm(fault)
        got = c.take()
        c.arm(None)
        return got

    def test_a_packed_save_damaged_in_a_good_frame_is_no_start(self):
        ls, cs = self.room("A", "B", saves=[self.HOST, None])
        self.start(cs[1])
        g = cs[1]
        self.assertEqual(self.answer(g, lambda b: b)[0], 326)
        size = len(ls[1].ls.shared_save.packed)
        for at in list(range(0, size, 7)) + [size - 1]:                 # one bit of the packed bytes
            def flip(b):
                off, n = struct.unpack(">H", b[9:11])[0], len(b) - 11
                if off <= at < off + n:
                    b = b[:11 + at - off] + bytes([b[11 + at - off] ^ 1]) + b[12 + at - off:]
                return b
            self.assertEqual(self.answer(g, flip), (-1, 0, b""), at)
        for at in range(1, 11):                                         # one of each byte of the head past `has`
            self.assertEqual(self.answer(g, lambda b: b[:at] + bytes([b[at] ^ 1]) + b[at + 1:]), (-1, 0, b""), at)
        self.assertEqual(self.answer(g, lambda b: b[:-1]), (-1, 0, b""))
        self.assertEqual(self.answer(g, lambda b: b + b"x" if len(b) < 126 else b), (-1, 0, b""))
        self.assertEqual(self.answer(g, lambda b: b[:11]), (-1, 0, b""))
        self.assertEqual(self.answer(g, lambda b: b[:10]), (-1, 0, b""))
        self.assertEqual(self.answer(g, lambda b: bytes(11) if b[9:11] != b"\0\0" else b), (-1, 0, b""))   # none, half way

    def serve(self, c, total, crc, packed, size=None, more=b""):
        """The guest's take from a helper that serves these packed bytes under this head; more: past the last one."""
        def change(b):
            off = struct.unpack(">H", b[9:11])[0]
            return struct.pack(">BHIHH", 1, total, crc, len(packed) if size is None else size, off) + (packed[off:off + 115] + (more if off + 115 >= len(packed) else b""))[:115]
        return self.answer(c, change)

    def test_no_head_a_helper_can_send_writes_past_the_save(self):
        ls, cs = self.room("A", "B", saves=[self.HOST, None])
        self.start(cs[1])
        g, good = cs[1], ls[0].ls.shared_save.data
        crc = sb.save_crc(good)
        self.assertEqual(self.serve(g, 326, crc, good), (326, 0, good))                 # plain
        cap, big = "take %s %%d" % NAME, bytes(range(256)) * 48

        def under(total, crc, packed, size=None, room=326, more=b""):                              # a disc whose save is 326 bytes
            took, g.take = g.take, lambda: g(cap % room).split()[:3]
            try:
                return self.serve(g, total, crc, packed, size, more)
            finally:
                g.take = took
        self.assertEqual(under(326, crc, good), ["326", "0", "0"])
        self.assertEqual(under(326, crc, good, room=325), ["-1", "0", "0"])
        self.assertEqual(under(326, crc, good, more=b"past the end"), ["-1", "0", "0"])
        for total, packed in ((len(big), big), (327, big[:327]), (326, big), (326, big[:327]), (20, big[:400]),
                              (326, b"\0A" + b"\xFF\0\1" * 90), (326, b"\xFF\0\1"), (326, b"\x7F" * 129 * 3),
                              (65535, big), (326, b"")):
            for c in (crc, sb.save_crc(packed)):
                self.assertEqual(under(total, c, packed), ["-1", "0", "0"], (total, len(packed)))
        short = sb.save_pack(good)
        self.assertEqual(self.serve(g, 400, crc, short)[0], -1)                         # it stands for fewer than it says

    def test_pieces_of_two_saves_are_never_one(self):
        """The head changes between pieces, whichever of them is the right one."""
        ls, cs = self.room("A", "B", saves=[self.HOST, None])
        self.start(cs[1])
        other = bytes(ls[1].ls.shared_save.data[:-1]) + b"!"
        for first in (True, False):
            self.assertEqual(self.answer(cs[1], lambda b: b if (b[9:11] == b"\0\0") == first else
                                         b[:3] + struct.pack(">I", sb.save_crc(other)) + b[7:]), (-1, 0, b""))

    def test_the_helper_refuses_a_save_that_is_not_what_it_said(self):
        a, b = self.bm_room("A", "B")
        c = self.console(a, None)
        save = self.file(self.HOST)
        packed, crc = sb.save_pack(save), sb.save_crc(save)
        self.assertLess(len(packed), len(save))

        def put(total, crc, packed, size=None):
            out = None
            for off in range(0, len(packed), 116):
                out = self.ask(c.h, sb.T_SAVE_ZPUT, struct.pack(">HIHH", total, crc, len(packed) if size is None else size,
                                                                off) + packed[off:off + 116])
            return out[0]
        for bad in ((len(save), crc ^ 1, packed), (len(save) + 1, crc, packed), (len(save), crc, packed[:-1]),
                    (len(save), crc, b"\x80\0\1" + packed[3:]), (sb.SAVE_MAX + 1, crc, packed),
                    (len(save), crc, packed + bytes(300)), (0, crc, packed), (len(save), crc, packed, 0)):
            self.assertEqual(put(*bad), sb.T_ERROR, bad[:2])
            self.assertTrue(a.save_due and a.my_save is None)
        self.assertEqual(self.ask(c.h, sb.T_SAVE_ZPUT, struct.pack(">HIHH", len(save), crc, len(packed), 200) + b"x")[0],
                         sb.T_ERROR)                                    # a piece past one that never came
        for body in (b"", bytes(5), struct.pack(">HI", sb.SAVE_MAX + 1, crc)):
            self.assertEqual(self.ask(c.h, sb.T_SAVE_HAVE, body)[0], sb.T_ERROR)
        self.assertEqual(self.ask(c.h, sb.T_SAVE_ZQ, b"\0\0")[0], sb.T_ERROR)
        self.assertEqual(put(len(save), crc, packed), sb.T_OK)
        self.assertEqual((a.my_save, a.save_due), (save, False))

    def test_a_packed_save_the_helper_does_not_take_goes_plain(self):
        a, b = self.bm_room("A", "B")
        a.rooms.host_start.press()
        ca, cb = self.console(a, self.HOST), self.console(b, None)
        self.send(cb)
        with mock.patch.dict(ca.h.answers, {sb.T_SAVE_ZPUT: lambda call, seq, body: ca.h.error(seq, sb.E_BAD_BODY)}):
            self.send(ca)
        self.assertEqual(a.my_save, self.file(self.HOST))
        self.assertEqual(ca.sent[-1][0], sb.T_SAVE_PUT)

    def test_an_older_disc_is_told_nothing_new(self):
        a, b = self.bm_room("A", "B")
        c = self.console(a, None, caps=CAPS)
        self.assertFalse(int(c("hello %X %X X" % (CAPS, BM)).split()[1], 16) & sb.CAP_SAVE_PACKED)
        self.assertTrue(int(c("hello %X %X X" % (PACKED, BM)).split()[1], 16) & sb.CAP_SAVE_PACKED)
        self.assertEqual((sb.CAP_SAVE_PACKED, c.sent[-1][1][1], c.h.saturn_caps), (1 << 24, 1, PACKED))

    def test_the_start_waits_from_the_last_packed_piece(self):
        """The window of test_rooms.StartWindow, by the new messages: up, then down."""
        (a, b), cs = self.room("A", "B", saves=[self.HOST, None])
        self.start(*cs)
        self.advance(sb.LS_PENDING_S - 3, dt=0.5)
        self.ask(cs[0].h, sb.T_SAVE_ZQ, b"\0\0\0")
        self.ask(cs[1].h, sb.T_SAVE_ZPUT, struct.pack(">HIHH", 900, 1, 300, 0) + b"x")
        self.advance(sb.LS_PENDING_S - 3, dt=0.5)
        self.assertTrue(a.ls.boot.pending and b.ls.boot.pending)
        self.advance(5, dt=0.5)
        self.assertIsNone(a.ls.sid)


class ExchangeOlderHelper(Exchange):
    """New discs on helpers before SAVE_HAVE: the plain exchange."""
    CAPS, OLD = PACKED, ("A", "B", "C", "D")


class ExchangeMixed(Exchange):
    """A new disc and helper host; an older disc, a new disc on an older helper and another new one with them."""
    CAPS, ODD, OLD = PACKED, {"B": CAPS}, ("C",)


class ExchangeOlderHost(Exchange):
    CAPS, ODD = PACKED, {"A": CAPS}


class Codec(unittest.TestCase):
    """savepack.c and sbhelper.py's save_pack / save_unpack: each reads what the other wrote."""

    @classmethod
    def setUpClass(cls):
        build(cls, "csavepack", "csavepack_main.c", ["savepack.c"])
        cls.p = subprocess.Popen([cls.exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    @classmethod
    def tearDownClass(cls):
        cls.p.stdin.close()
        cls.p.wait()
        cls.p.stdout.close()
        shutil.rmtree(cls.bin)

    def c(self, what, data, room):
        self.p.stdin.write(("%s %d %s\n" % (what, room, data.hex())).encode())
        self.p.stdin.flush()
        r = self.p.stdout.readline().decode().split()
        self.assertNotEqual(r[0], "READ", "bytes past the input were read, or the last save's places used")
        self.assertEqual(r[1], "0", "written past the buffer")
        return bytes.fromhex(r[2]) if len(r) > 2 else b"" if r[0] == "0" else None

    def saves(self):
        rnd = random.Random(11)
        some = lambda n, top=255: bytes(rnd.randint(0, top) for _ in range(n))      # noqa: E731
        for n in (1, 2, 3, 4, 5, 35, 36, 37, 127, 128, 129, 131, 132, 133, 256, 257, 4000, sb.SAVE_MAX - 1, sb.SAVE_MAX):
            yield bytes(n)
            yield some(n)
            yield some(n, 1)
            yield (b"abcdefg" * n)[:n]
            yield (some(97) * (n // 97 + 1))[:n]
        for _ in range(40):                     # as a save is: tables, runs and noise side by side
            out = bytearray()
            while len(out) < 3000:
                k = rnd.randint(1, 300)
                out += rnd.choice((bytes(k), some(k), some(k, 3), struct.pack(">HH", 7, 500) * (k // 4), b"\xFF" * k))
            yield bytes(out[:rnd.randint(1, len(out))])
        packed = sb.save_pack((some(40) + bytes(400)) * 5)
        yield packed                            # already packed

    def test_each_reads_what_the_other_packed(self):
        for save in self.saves():
            n = len(save)
            mine, its = sb.save_pack(save), self.c("pack", save, n - 1)
            self.assertLessEqual(len(mine), n)
            if mine != save:
                self.assertEqual(self.c("unpack", mine, n), save, n)
            if its:
                self.assertLess(len(its), n)
                self.assertEqual(sb.save_unpack(its, n), save, n)
                self.assertEqual(self.c("unpack", its, n), save, n)
                self.assertIsNone(self.c("unpack", its, n - 1))
                self.assertIsNone(sb.save_unpack(its, n - 1))
                self.assertIsNone(sb.save_unpack(its, n + 1))
                self.assertEqual(self.c("pack", save, len(its)), its)       # just enough room, and one byte less
                self.assertEqual(self.c("pack", save, len(its) - 1), b"")

    def test_the_format_by_hand(self):
        for packed, save in ((b"\x05ABCDEF\x82\0\3", b"ABCDEFDEFDEF"), (b"\0\0\xFF\0\1", bytes(132)), (b"\2abc", b"abc"),
                             (b"", b"")):
            self.assertEqual(self.c("unpack", packed, 200), save)
            self.assertEqual(sb.save_unpack(packed, len(save)), save)
        self.assertEqual(self.c("pack", bytes(132), 131), b"\0\0\xFF\0\1")
        self.assertEqual(sb.save_pack(bytes(132)), b"\0\0\xFF\0\1")
        self.assertEqual(sb.save_pack(b""), b"")
        self.assertEqual(self.c("pack", b"", 0), b"")

    def test_one_over_the_longest_is_not_packed(self):
        self.assertEqual(self.c("pack", bytes(sb.SAVE_MAX + 1), sb.SAVE_MAX), b"")

    def broken(self):
        rnd = random.Random(12)
        for x in (b"\x05ABCDE", b"\0", b"\x80", b"\0A\x80\0", b"\0A\x80\0\2", b"\0A\x80\0\0", b"\x80\0\1",
                  (b"\x7F" + bytes(128)) * 2 + b"\x80\0", b"\0A\xFF\xFF\xFF", b"\x7F" + bytes(127)):
            yield x
        good = [sb.save_pack(s) for s in list(self.saves())[:40]]
        for g in good:
            if len(g) < 600:
                for cut in range(0, len(g), 5):
                    yield g[:cut]
                for _ in range(20):
                    x = bytearray(g)
                    for _ in range(rnd.randint(1, 4)):
                        x[rnd.randrange(len(x))] = rnd.choice((0, 0x7F, 0x80, 0xFF, rnd.randint(0, 255)))
                    yield bytes(x)
        for _ in range(500):
            yield bytes(rnd.randint(0, 255) for _ in range(rnd.randint(1, 200)))

    def test_broken_bytes_are_refused_alike_and_never_leave_the_buffer(self):
        refused = taken = 0
        for x in self.broken():
            for room in (0, 1, 130, 326, 5000):
                out = self.c("unpack", x, room)
                if out is None:
                    refused += 1
                    self.assertIsNone(sb.save_unpack(x, room))
                else:
                    taken += 1
                    self.assertEqual(sb.save_unpack(x, len(out)), out)
        self.assertGreater(refused, 1000)
        self.assertGreater(taken, 300)

    def test_a_refused_step_in_front_of_the_buffers_end(self):
        """The last byte that fits, and the first that does not, for both kinds of step."""
        for x, n in ((b"\x03ABCD", 4), (b"\x03ABCD\x84\0\4", 12)):
            self.assertEqual(len(self.c("unpack", x, n)), n)
            self.assertIsNone(self.c("unpack", x, n - 1))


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
        self.assertTrue(c.ls.boot.pending)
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
        self.assertTrue(b.presence.returning)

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
        a.rooms.host_start.press()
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


class StartPacked(Start):
    CAPS = PACKED


class NoneIsNone(Base):
    """"No save" only when every console of the session is told so."""

    def held(self, l):
        """l's helper never gets the host's save."""
        l.ls.shared_save.on_save = lambda p, body: None

    def test_a_helper_still_waiting_for_the_save_says_neither_none_nor_go(self):
        a, b = self.bm_room("A", "B")
        self.held(b)
        a.rooms.host_start.press()
        ca, cb = self.console(a, self.HOST), self.console(b, None)
        self.send(ca)
        self.send(cb)
        self.until(lambda: b.ls.boot.pending, 10, "B's session opens")
        self.assertTrue(b.ls.shared_save.waiting)
        self.assertEqual(cb("poll")[0], "1")                    # no START
        for t in (sb.T_SAVE_Q, sb.T_SAVE_ZQ):
            self.assertEqual(self.ask(cb.h, t, b"\0\0\x73"), (sb.T_ERROR, bytes([sb.E_BUSY, 0])))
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
        ls.shared_save.data = b"another session's save"
        self.assertEqual(cs[1].take()[0], -1)
        self.assertEqual(self.go(cs[1].h)[0], sb.T_ERROR)
        self.assertFalse(ls.active)
        self.start(cs[1])
        self.assertEqual(self.go(cs[1].h)[0], sb.T_GO_ACK)

    def test_a_session_that_ended_is_no_go(self):
        (a, b), cs = self.room("A", "B")
        self.start(cs[1])
        a.rooms.our_start.end_game()
        self.advance(1.0)
        self.assertEqual(cs[1].take()[0], 0)
        self.assertEqual(self.go(cs[1].h)[0], sb.T_ERROR)

    def test_a_host_that_sends_another_save_later_changes_nothing(self):
        (a, b), cs = self.room("A", "B")
        self.start(cs[1])
        sid = a.ls.sid
        cs[0].ram(self.GUEST)
        self.assertEqual(cs[0]("hello %X %X SATURN BOMBERMAN" % (self.caps_of(a), BM))[:2], "ok")
        self.send(cs[0])
        self.assertEqual(a.ls.sid, sid)
        self.start(cs[0])
        self.assertEqual([c.take() for c in cs], [(326, 0, self.file(self.HOST))] * 2)      # nor is the new file written

    def test_a_save_longer_than_a_helper_takes_is_no_start(self):
        a, b = self.bm_room("A", "B")
        start = a.ls.shared_save.start_tail
        a.ls.shared_save.start_tail = lambda: struct.pack(">HI", sb.SAVE_MAX + 1, 0) if a.ls.shared_save.data else start()
        a.rooms.host_start.press()
        ca, cb = self.console(a, self.HOST), self.console(b, None)
        self.send(ca)
        self.send(cb)
        self.until(lambda: b.ls.boot.pending, 10, "B's session opens")
        self.assertEqual(cb("poll")[0], "1")
        self.assertEqual(self.go(cb.h)[0], sb.T_ERROR)
        p = next(p for p in b.peers.values() if p.hid == a.hid)
        b.ls.shared_save.on_save(p, struct.pack(">IHH", b.ls.sid, 0, 0))   # nor does an empty piece make it whole
        self.assertTrue(b.ls.shared_save.waiting)


class NoneIsNonePacked(NoneIsNone):
    CAPS = PACKED


if __name__ == "__main__":
    unittest.main()
