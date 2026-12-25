"""Two consoles on the host: the rig's build of the hook (build-harness/hook.elf) on common/tests/sh2cpu.c, over a stand-in
for A0SYS.BIN that has the words the hook patches and a short pad read, in one session of the helper's own relay and feeds.
A field is SLICE instructions of each console, then the line. test_session.py's games are generators: `yield` is a field."""

import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SWB = HERE.parent.parent
sys.path[:0] = [str(HERE.parent / "common" / "tests"), str(SWB / "helper")]
import sbhelper as sb  # noqa: E402
import sh2cpu  # noqa: E402

ELF = HERE / "build-harness" / "hook.elf"
MB = 0x060FE000
GAME, MAIN_CALL, MAIN_BACK, PAD_READ, PER_GET = 0x060B0000, 0x060B09C2, 0x060B09C8, 0x060B804C, 0x060DFD98
SOUND_CMD, DISC_TICK, GUARD = 0x060B91C0, 0x060B41BC, 0x060003C0
LOAD, VOICE, PAUSE, IDLE = 0x060B1478, 0x060B8E78, 0x060B8A88, 0x060B43B4
SCENE_CLEAR, SCENE_SET, SCENE_FLAG = 0x060B2FF8, 0x060B3560, 0x060D2ED4
SLICE = 20000
SCRATCH = 0x060D0000            # the library's answer: data, info
DATA_AT, INFO_AT = 0x060DC6B0, 0x060DC6AC      # where the pad read keeps the two pointers


def stock_words():
    """hook.c's own table of the words it expects."""
    src = (HERE / "hook.c").read_text()
    names = dict((n, int(v, 16)) for n, v in re.findall(r"^#define (\w+) +(0x[0-9A-F]+)", src, re.M))
    out = []
    for at, v in re.findall(r"\{ ([A-Z_0-9]+(?: [+-] \d+)?), (\w+) \}", src[src.index("stock[][2]"):src.index("static void divert")]):
        out.append((eval(at, {}, names), names[v] if v in names else int(v, 16)))
    return out


class Console:
    def __init__(self, lib, seat, pads=None, image=None):
        self.c, self.seat, self.pads = sh2cpu.Cpu(lib), seat, pads or (lambda run: 0)
        self.kind, self.plugged = 0, 1
        self.asked = 0                  # times the hook asked the library
        self.field, self.ticks, self.sounds, self.tx = 0, 0, [], 0
        self.taken = {}                 # run -> both pads as the game's pad read got them
        for a, data in sh2cpu.sections(ELF.read_bytes()):
            self.c.put(a, data)
        self.sym = dict((w[2], int(w[0], 16)) for w in (l.split() for l in (ELF.parent / "hook.sym").read_text().splitlines())
                        if len(w) == 3)
        if image:
            self.c.put(GAME, image)
        else:
            for a, v in stock_words():
                self.c.set_word(a, v)
            # the main loop's call, then the pad read: both pointers' addresses, the library's literal, jmp
            self.c.put(MAIN_CALL, struct.pack(">3H", 0xD31E, 0x0303, 0x0009))
            self.c.put(PAD_READ, struct.pack(">6H", 0xD404, 0xD505, 0xD32B, 0x432B, 0x0009, 0x0009))
            self.c.put(PAD_READ + 0x14, struct.pack(">II", DATA_AT, INFO_AT))
        self.c.set_word(0x0600026C, GUARD)

    def u32(self, a):
        return self.c.word(a)

    @property
    def run_no(self):
        return self.u32(self.sym["_S"])

    @property
    def seats(self):
        return self.c.get(self.sym["_S"] + 4, 1)[0]

    def boot(self, seats=2):
        """hook_boot, to its jump into the game."""
        seed = sb.ls_start_seed(seats, 2) if seats else 0
        self.c.put(0x06003FF8, struct.pack(">II", 0x1234567, seed))
        for _ in self.call(self.sym["_hook_boot"], end=GAME, sp=0x06002000):
            pass

    def call(self, f, *args, end=sh2cpu.RETURN, sp=0x06001F00):
        """A generator: f(*args) to `end`; it yields once a field while f runs on. Its value: r0."""
        s = self.c.s
        for i, a in enumerate(args):
            s.r[4 + i] = a
        s.r[15], s.pr, s.pc = sp, end, f
        for i, a in enumerate((end, PER_GET, SOUND_CMD, DISC_TICK, GUARD)):
            s.stop[i] = a
        s.nstop = 5
        while True:
            x = self.c.lib.sh2_run(sh2cpu.ctypes.byref(s), SLICE)
            if x == 0xFFFFFFFF:
                yield
                continue
            assert not x, "%08X at %08X" % (x, s.pc)
            if s.pc == end:
                return s.r[0]
            if s.pc == PER_GET:
                self.asked += 1
                p = self.pads(self.run_no) & 0xFFFF
                self.c.put(SCRATCH, struct.pack(">BBH4x", self.kind, 2, ~p & 0xFFFF) + bytes([0xF1, self.plugged, 0xF0, 0]))
                self.c.set_word(s.r[4], SCRATCH)
                self.c.set_word(s.r[5], SCRATCH + 8)
            elif s.pc == SOUND_CMD:
                self.sounds.append(self.c.get(s.r[4], 1)[0])
            elif s.pc == DISC_TICK:
                self.ticks += 1
                self.tick()
            elif s.pc == GUARD:
                raise Left()
            else:
                raise AssertionError("stopped at %08X" % s.pc)
            s.r[0], s.pc = 0, s.pr

    def tick(self):
        pass

    def step(self):
        """One pass's pad read, from the main loop (after a movie: the last of several runs)."""
        yield from self.call(MAIN_CALL, end=MAIN_BACK)
        self.taken[self.run_no - 1] = self.game_pads()

    def vblank(self):
        """One field of a movie: its interrupt calls the pad read."""
        yield from self.call(PAD_READ)

    def game_pads(self):
        """What the pad read would take: (kind, size, buttons) of each port, or None with nothing plugged in."""
        d, i = self.u32(DATA_AT), self.c.get(self.u32(INFO_AT), 4)
        out = []
        for p in range(2):
            b = self.c.get(d + 4 * p, 4)
            out.append((b[0], b[1], ~(b[2] << 8 | b[3]) & 0xFFFF) if i[2 * p + 1] else None)
        return tuple(out)


class Left(Exception):
    """The hook went to Aether's guard."""


class Session:
    """Both consoles and the helper between them. games: a generator function per console. late: {seat: fields} the bytes
    to that console wait."""

    def __init__(self, consoles, games, delay=6, late=None):
        self.t = 0
        clock = lambda: self.t * sb.LS_FIELD_S        # noqa: E731
        self.cs, self.late, self.left = consoles, late or {}, set()
        self.relay = sb.LsRelay(2, delay, clock=clock, width=2)
        self.relay.consoles = {0, 1}
        self.feeds = [sb.LsFeed(k, 2, delay, clock=clock, width=2) for k in (0, 1)]
        self.queue = [[], []]
        self.runs = [g(c) for g, c in zip(games, consoles)]
        self.done = [False, False]
        self.said = [{}, {}]            # frame -> each console's pad as it went up

    def line(self, k):
        c, feed = self.cs[k], self.feeds[k]
        head, data = c.c.get(MB + 2, 1)[0], b""
        while c.tx != head:
            data += c.c.get(MB + 0x90 + c.tx, 1)
            c.tx = (c.tx + 1) & 0x3F
        for frame, pad in feed.feed(data):
            self.said[k][frame - feed.delay] = pad
            self.relay.put(k, frame, pad)
        for frame, h in feed.hashes:
            self.relay.put_hash(k, frame, h)
        feed.hashes = []

    def field(self):
        self.t += 1
        for k, g in enumerate(self.runs):
            if not self.done[k]:
                try:
                    next(g)
                except StopIteration:
                    self.done[k] = True
                except Left:
                    self.done[k] = True
                    self.left.add(k)
        for k in (0, 1):
            if k not in self.left:
                self.line(k)
            else:                       # its helper plays an idle pad on, as after a leave
                n = max(self.said[k], default=0) + 1
                if n < self.cs[1 - k].run_no + 40:
                    self.said[k][n] = 0
                    self.relay.put(k, n + self.feeds[k].delay, 0)
        for f in self.relay.emit():
            for k in (0, 1):
                self.feeds[k].add(f, self.relay.bundles[f])
        for k in (0, 1):
            self.queue[k].append((self.t + self.late.get(k, 0), self.feeds[k].out()))
            while self.queue[k] and self.queue[k][0][0] <= self.t:
                self.send(k, self.queue[k].pop(0)[1])

    def send(self, k, out):
        c = self.cs[k].c
        rh = c.get(MB, 1)[0]
        for b in out:
            c.put(MB + 0x10 + rh, bytes([b]))
            rh = (rh + 1) & 0x7F
        c.put(MB, bytes([rh]))

    def play(self, fields=20000):
        while not all(self.done):
            self.field()
            assert self.t < fields, "no end after %d fields, at runs %s" % (fields, [c.run_no for c in self.cs])
        return self
