#!/usr/bin/env python3
"""Keriotosse's VS stage select in Beetle: walks it several ways, on several builds and visits, and at every stop checks
VDP1 VRAM, colour RAM, the texture table and the VDP1 list against the retail disc's files.

  kerstages.py build --work W --cue RETAIL.cue [--fix COMMIT]     the discs (docker; no emulator)
  kerstages.py run --work W --build a|a5|b13|b|c|d [--boot cold|menu|online] [--visits N] [--match quit|play] [--quick]
                   [--away] [--cd-delay MS:RND]                   --away: only the moves away from stage 9
  kerstages.py two --work W --build b|c|d                         two consoles in one session, the first visit
  kerstages.py table --work W                                     every run so far, colour RAM against build a's
  kerstages.py estimate                                           the length of each run
  kerstages.py selftest                                           made-up data and a made-up select; no emulator

run, two and selftest need the kit's Python and RIG set (rig/kit.py). Builds: a the retail disc; a5 the same with the
unlock byte held at 5 in RAM (as after a finished story: eight stages); b13, b what players had (the discs of 13 and
17 December: --players13, --players17); b also builds v0.3-beta5's hook for its sessions; c 2f2f48c41; d --fix.
Output: W/runs/BUILD-BOOT/: result.json, table.txt, log.txt, a contact sheet per visit and path, shots/."""

import argparse
import collections
import ctypes
import importlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SBEMU = Path("/Users/r11/sbemu/sd")
COMMITS = {"b": "646bdc2bc", "c": "2f2f48c41"}
RIG_TREE = "upstream/claude/movie-skip-keriotosse"          # lsharness's ker entry and twocon.py

VRAM, BOARD, BLOCK, END = 0x25C00000, 0x25C3EB80, 0x25C63780, 0x25C6F640
SIZE, SIGN, SECT = 0xBEC0, 0x6A60, 24 * 2048
MENU, TABLE_ROM, TABLE_RAM = 0x0601D000, 0x0604F718, 0x0604EEA0
IDS = list(range(0xB2, 0xD8)) + [0xFB]                       # the select's textures
BANKS = ((0x000, 0x06034B5C), (0x200, 0x06033F5C), (0x400, 0x0603415C))     # MENU 0x0601FF16: CRAM offset, its colours
BANK = 0x200                                                 # the board's and sign's: colour bank 0x100
IDX, LIST6, UNLOCK = 0x06018C01, 0x06016D10, 0x06018BA8
G1_STATE, G1_EXIT = 0x0603E4BC, 0x0609FC22                   # GAME1's state (3 plays, 0 leaves) and its way out
STEP = {1: "up", -1: "down"}


class Stuck(Exception):
    pass


# ---------------------------------------------------------------------------------------------------- the checks --

class Disc:
    """What the select's memory should hold, from the retail files."""

    def __init__(self, stage, menu, title):
        self.stage, self.menu, self.title = stage, menu, title
        self.board = stage[8 * SECT:]

    def block(self, k):
        return self.stage[k * SECT:k * SECT + SIZE]

    def at(self, a, n):
        return self.menu[a - MENU:a - MENU + n]

    def whole(self):
        """Every block the screen may hold: the nine reads, build d's ninth and its plain picture."""
        return [self.block(k) for k in range(9)] + [self.drawn_ninth(), self.drawn_ninth(False)]

    def drawn_ninth(self, title=True):
        """Build d's ninth stage, worked out apart from ker4_stage.h; without TITLE its picture for a failed read."""
        line = self.title[8 * 14336 + 82 * 128:8 * 14336 + 95 * 128]
        px = []
        for y in range(90):
            for x in range(120):
                v = (0xB129 if x in (4, 115) or y in (4, 85) else 0x9042) if 4 <= x <= 115 and 4 <= y <= 85 else 0
                t = line[(y - 38) * 128 + x + 4] if title and 38 <= y < 51 else 0
                px.append((0xFFFF if t == 88 else 0xB9CE) if t else v)
        return bytes(SIGN) + struct.pack(">10800H", *px)


def differ(got, want, base):
    """(bytes that differ, the first run of them) with 16 equal bytes ending a run."""
    if got == want:
        return 0, None
    bad = [i for i in range(len(want)) if got[i] != want[i]]
    end = bad[0]
    for i in bad:
        if i - end > 16:
            break
        end = i
    return len(bad), "%08X-%08X" % (base + bad[0], base + end)


def vdp1_list(vram, table):
    """(sprites drawn from the select's textures, findings): each one's source, size and colour mode in the table."""
    known = {(cga, hsize): n for n, (_, _, cga, hsize) in table.items()}
    at, ret, n, found = 0, None, 0, []
    for _ in range(2048):
        ctrl, link, pmod, colr, srca, size = struct.unpack_from(">6H", vram, at)
        if ctrl & 0x8000:
            return n, found
        if not ctrl & 0x4000 and ctrl & 15 in (0, 1, 2) and BOARD - VRAM <= srca * 8 < END - VRAM:
            n += 1
            tex, mode = known.get((srca, size)), pmod >> 3 & 7
            if tex is None:
                found.append("list %05X: source %08X size %04X is no texture of the select" % (
                    at, VRAM + srca * 8, size))
            elif tex not in (0xD7, 0xFB) and (mode, colr) != (4, 0x100):
                found.append("list %05X: texture %02X in colour mode %d, bank %04X" % (at, tex, mode, colr))
            elif tex == 0xD7 and mode != 5:
                found.append("list %05X: the picture in colour mode %d" % (at, mode))
        jump = ctrl >> 12 & 3
        if jump == 1:
            at, nxt = link * 8, None
        elif jump == 2:
            ret, at = at + 32, link * 8
        elif jump == 3 and ret is not None:
            at, ret = ret, None
        else:
            at += 32
        if at > len(vram) - 32:
            break
    found.append("the list has no end")
    return n, found


def textures(raw):
    return {n: struct.unpack_from(">4H", raw, n * 8) for n in IDS}


def check(disc, vram, cram, table_raw, stage, fixed):
    """One stop's findings. STAGE: the stage it should show; FIXED: a build that draws its own ninth."""
    o, r = BLOCK - VRAM, dict(stage=stage)
    block = vram[o:o + SIZE]
    want = disc.drawn_ninth() if stage == 8 and fixed else disc.block(stage)
    r["pic_bytes"], r["pic_at"] = differ(block, want, BLOCK)
    r["holds"] = next((k for k in range(9) if block == disc.block(k)), 8 if block == disc.drawn_ninth() else None)
    r["pic_ok"] = r["pic_bytes"] == 0 and (stage != 8 or fixed)        # the ninth of the others: the board's graphics
    b = vram[BOARD - VRAM:BOARD - VRAM + len(disc.board)]
    r["board_bytes"], r["board_at"] = differ(b, disc.board, BOARD)
    r["palettes"] = [differ(cram[c:c + 0x200], disc.at(a, 0x200), 0x25F00000 + c)[0] for c, a in BANKS]
    r["pal_ok"] = r["palettes"][1] == 0
    r["cram"] = cram.hex()
    want_t, got_t = textures(disc.at(TABLE_ROM, 0x7E0)), textures(table_raw)
    r["textures"] = ["%02X" % n for n in IDS if want_t[n] != got_t[n]]
    r["sprites"], r["list"] = vdp1_list(vram, want_t)
    return r


# ----------------------------------------------------------------------------------------------- the emulator --

class Core:
    """VDP1 VRAM and CRAM of a running core, by its symbols' addresses; checked once against a save state."""

    def __init__(self, sat, lib):
        self.sat = sat
        sym = {}
        for line in subprocess.run(["nm", str(lib)], stdout=subprocess.PIPE, universal_newlines=True, check=True,
                                   stdin=subprocess.DEVNULL).stdout.splitlines():
            w = line.split()
            if len(w) == 3 and w[2] in ("_retro_run", "_VDP1_VRAM", "_CRAM", "_CRAM_Mode"):
                sym[w[2]] = int(w[0], 16)
        slide = ctypes.cast(sat.core.retro_run, ctypes.c_void_p).value - sym["_retro_run"]
        self.addr = {k: v + slide for k, v in sym.items()}
        self.verified = False

    @staticmethod
    def swap(b):
        out = bytearray(len(b))
        out[0::2], out[1::2] = b[1::2], b[0::2]
        return bytes(out)

    def raw(self, name, off, n):
        return ctypes.string_at(self.addr[name] + off, n)

    def vram(self):
        return self.swap(self.raw("_VDP1_VRAM", 0, 0x80000))

    def cram(self):
        w = self.swap(self.raw("_CRAM", 0, 0x1000))
        if ctypes.c_uint8.from_address(self.addr["_CRAM_Mode"]).value < 2:
            return w
        return b"".join(w[k:k + 2] for i in range(0x800) for k in [((i >> 1 & 0x3FF) | (i & 1) << 10) * 2])

    def verify(self):
        n = self.sat.core.retro_serialize_size()
        b = ctypes.create_string_buffer(n)
        if not self.sat.core.retro_serialize(b, n):
            raise SystemExit("no save state to check the VRAM reader against")
        for section, name, sym, size in (("VDP1", "VRAM", "_VDP1_VRAM", 0x80000), ("VDP2", "CRAM", "_CRAM", 0x1000)):
            if state_var(b.raw, section, name) != self.raw(sym, 0, size):
                raise SystemExit("%s: the reader and the save state disagree" % name)
        self.verified = True


def state_var(b, section, name):
    """A variable of a save state (mednafen/state.c: 32-byte sections, then length-prefixed names)."""
    at = b.index(b"MDFNSVST") + 32
    while at < len(b) - 36:
        sec, n = b[at:at + 32].rstrip(b"\0").decode("latin1"), struct.unpack_from("<I", b, at + 32)[0]
        at += 36
        if sec == section:
            p = at
            while p < at + n:
                ln = b[p]
                var, size = b[p + 1:p + 1 + ln].decode("latin1"), struct.unpack_from("<I", b, p + 1 + ln)[0]
                p += 5 + ln
                if var == name:
                    return b[p:p + size]
                p += size
        at += n
    raise SystemExit("no %s.%s in the save state" % (section, name))


class Offline:
    """A console with no session: the retail disc, or a build with no START seed."""

    def __init__(self, cue, out):
        from beetle import KIT, Saturn
        self.s, self.fields = Saturn(cue, out, pads=1), 0
        self.core = Core(self.s, KIT / "core-source/mednafen_saturn_libretro.dylib")

    def step(self, buttons=()):
        self.s.run(1, {0: list(buttons)} if buttons else None)
        self.fields += 1

    def peek(self, a, n):
        return self.s.peek(a, n)

    def poke(self, a, b):
        self.s.poke(a, b)

    def region(self):
        """The select's VRAM as the core holds it: compared from field to field."""
        o = BOARD - VRAM
        return self.core.raw("_VDP1_VRAM", o, BLOCK - BOARD), self.core.raw("_VDP1_VRAM", BLOCK - VRAM, SIZE)

    def select_regs(self, count):
        """(stage, animation step) of the select's loop (r9, r10; r13 the count) while it is in slSynch, else None."""
        g = self.s.core.retro_winter_audit_reg
        g.restype = ctypes.c_uint32
        pc, r9, r10, r13 = g(0, 16), g(0, 9), g(0, 10), g(0, 13)
        return (r9, r10) if 0x0601217A <= pc < 0x06012270 and r13 == count and r9 < count and r10 < 32 else None

    def shot(self, name):
        return self.s.shot(name)

    def cd_delay(self, spec):
        """MS:RND of lsharness.py's cd_delay, seed 7."""
        harness().cd_delay(self.s, spec + ":7")

    def stop(self):
        pass


class Online(Offline):
    """One console in a session of one or more seats (lsharness.py: the HARNESS=1 hook, the helper's relay and feed);
    the other seats are idle pads."""

    def __init__(self, cue, out, bdir, seats=1):
        L = harness()
        self.h = L.Harness("ker", cue, out, 6, seats=seats, bdir=bdir)
        self.h.bot = lambda f, seat=1: 0
        from beetle import KIT
        self.s, self.fields = self.h.s, 0
        self.core = Core(self.s, KIT / "core-source/mednafen_saturn_libretro.dylib")

    def step(self, buttons=()):
        self.h.field({0: list(buttons)} if buttons else None)
        self.fields += 1


def harness():
    L = importlib.import_module("lsharness")
    L.GAMES.setdefault("ker", dict(dir="keriotosse", hook_base=0x060F6000, mailbox=0x060F3BF8, boot=()))
    return L


# -------------------------------------------------------------------------------------------------- the driver --

class Walk:
    def __init__(self, rig, disc, out, build, boot, log=print, delay=None):
        self.rig, self.disc, self.out, self.build, self.boot, self.log = rig, disc, Path(out), build, boot, log
        self.fixed = build.startswith("d")
        self.count = 9 if build[0] in "bcd" else 8 if build == "a5" else 3
        self.stage, self.visit, self.path = 0, 0, ""
        self.stops, self.sheets = [], collections.OrderedDict()
        self.last, self.stray = None, []
        self.reads = []                 # each press: its field, the first and last field its picture's memory changed
        self.delay = delay              # the drive's MS:RND while the select is up, and its longest in fields
        self.slow = sum(int(x) for x in delay.split(":")) * 60 // 1000 if delay else 0
        self.board_raw = Core.swap(disc.board)
        self.whole = {zlib.crc32(Core.swap(b)) for b in disc.whole()}
        self.held = []                  # the blocks shown, one after the other
        self.partial = []               # [first field, fields] with a mix of two pictures in the block on screen
        (self.out / "shots").mkdir(parents=True, exist_ok=True)

    # fields

    def idx(self):
        return self.rig.peek(IDX, 1)[0]

    def field(self, *buttons):
        if self.build == "a5" and self.idx() <= 7:
            self.rig.poke(UNLOCK, b"\x05")
        self.rig.step(buttons)

    def press(self, *buttons, hold=3, after=0):
        for _ in range(hold):
            self.field(*buttons)
        for _ in range(after):
            self.field()

    def until(self, what, cond, limit, press=(), every=40, each=None):
        """Fields until COND, pressing each of PRESS in turn every EVERY fields."""
        n = 0
        while not cond():
            if n >= limit:
                self.rig.shot("shots/stuck.png")
                raise Stuck("no %s after %d fields (module %d): shots/stuck.png" % (what, limit, self.idx()))
            if each:
                each()
            b = press[(n // every) % len(press)] if press and n % every < 3 else None
            self.field(*([b] if b else []))
            n += 1
        self.log("field %6d  %s" % (self.rig.fields, what))

    # to the select

    def board_in(self):
        """The board's graphics are in VRAM: the select has made its first read (and nothing else loads them)."""
        return self.rig.region()[0] == self.board_raw

    def boot_up(self):
        if self.boot == "online":
            return self.characters()
        self.until("title module", lambda: self.idx() == 3, 14000, ("start",), 30)
        if self.boot == "cold":         # as the hook's ker_cold_vs: MENU enters at the VS select, not the title
            def vs():
                self.rig.poke(LIST6, struct.pack(">I", 0x06016B70))
                self.rig.poke(IDX, b"\x06")
            vs()
            for _ in range(20):
                self.field()
                if self.idx() == 3:
                    vs()
            self.characters()
            self.rig.poke(LIST6, struct.pack(">I", 0x06016B88))
        else:
            self.main_menu()

    def main_menu(self):
        """From the title or a match's Main Menu: Start, then the sign one down (VS), A."""
        want = self.disc.at(TABLE_ROM, 0x7E0)
        for _ in range(60):
            self.field()                # the module index goes ahead of its load
        self.until("main menu", lambda: self.rig.peek(TABLE_RAM, 0x7E0) == want, 6000, ("start",), 40)
        self.wait(150)
        self.press("down", after=90)
        self.press("a", after=60)
        self.characters()

    def wait(self, n):
        for _ in range(n):
            self.field()

    def characters(self):
        """The character select: Start joins, A picks, then A takes 30 off the timer; the CPU fills the rest."""
        self.until("stage select", self.board_in, 9000, ("start", "a", "a", "a"), 24)

    def enter(self):
        self.stage = 0
        self.visit += 1
        self.last = None
        self.settle()
        if not getattr(self.rig.core, "verified", True):
            self.rig.core.verify()

    # in the select

    def watch(self):
        """Every field: a change of the board's graphics is never the select's own."""
        board, block = self.rig.region()
        now = zlib.crc32(board), zlib.crc32(block)
        if self.last is None:
            self.before = now[1]                # what the block held before the visit's first picture
        if self.held[-1:] != [now[1]]:
            self.held.append(now[1])
        if now[1] not in self.whole and now[1] != self.before:
            if self.partial and sum(self.partial[-1]) == self.rig.fields:
                self.partial[-1][1] += 1
            else:
                self.partial.append([self.rig.fields, 1])
                if self.fixed:
                    self.stray.append(dict(field=self.rig.fields, visit=self.visit, path=self.path,
                                           what="part of a picture in the block on screen"))
        if self.last and now[0] != self.last[0]:
            self.stray.append(dict(field=self.rig.fields, visit=self.visit, path=self.path, what="board's graphics"))
        changed = self.last is not None and now[1] != self.last[1]
        self.last = now
        if changed and self.reads:
            self.reads[-1][1 if self.reads[-1][1] is None else 2] = self.rig.fields
        return changed

    def settle(self, quiet=110, limit=1500):
        """Until the picture's memory has not changed for QUIET fields: past the read and the opening animation."""
        n = still = 0
        while still < quiet + self.slow:
            self.field()
            still = 0 if self.watch() else still + 1
            n += 1
            if n > limit + 8 * self.slow:
                raise Stuck("the picture's memory still changes after %d fields" % limit)

    def where(self):
        for _ in range(12):
            r = self.rig.select_regs(self.count)
            if r:
                return r
            self.field()
            self.watch()
        return None

    def move(self, d, hold=4, gap=0):
        self.reads.append([self.rig.fields, None, None])
        for _ in range(hold):
            self.field(STEP[d])
            self.watch()
        for _ in range(gap):
            self.field()
            self.watch()
        self.stage = (self.stage + d) % self.count

    def go(self, d):
        """One stage on, sure of it: a press during a read is lost on the game."""
        was = self.where()
        for _ in range(3):
            self.move(d)
            self.settle(quiet=24)
            now = self.where()
            if not was or not now or now[0] != was[0]:
                return
            self.stage = was[0]

    def stop(self, note=""):
        """Settled: read everything, take the picture."""
        self.settle()
        regs = self.where()
        if regs and regs[0] != self.stage:          # a press the select did not take (or took twice)
            note = ("%s; moved to %d, not %d" % (note, regs[0] + 1, self.stage + 1)).strip("; ")
            self.stage = regs[0]
        r = check(self.disc, self.rig.core.vram(), self.rig.core.cram(), self.rig.peek(TABLE_RAM, 0x7E0), self.stage,
                  self.fixed)
        r.update(visit=self.visit, path=self.path, regs=regs, field=self.rig.fields, note=note)
        name = "shots/v%d-%s-%02d-stage%d.png" % (self.visit, self.path, len(self.stops), self.stage + 1)
        r["shot"] = str(self.rig.shot(name))
        self.stops.append(r)
        self.sheet(r["shot"], "stage %d%s" % (self.stage + 1, "" if r["pic_ok"] and r["pal_ok"] and not r["board_bytes"]
                                               else " WRONG"))
        self.log("field %6d  %s" % (self.rig.fields, line(r)))

    def sheet(self, shot, label):
        self.sheets.setdefault((self.visit, self.path), []).append((shot, label))

    def during(self, fields, every=4, most=18, buttons=()):
        """The screen while pictures come in: each different one."""
        seen = getattr(self, "seen", set())
        for k in range(fields):
            self.field(*buttons)
            self.watch()
            if k % every == 0 and len(seen) < most:
                p = self.rig.shot("shots/v%d-%s-during-%05d.png" % (self.visit, self.path, self.rig.fields))
                crc = zlib.crc32(Path(p).read_bytes())
                if crc in seen:
                    Path(p).unlink()
                else:
                    seen.add(crc)
                    self.sheet(str(p), "field %d" % self.rig.fields)
        self.seen = seen

    def to(self, k):
        """The short way to stage k, without stopping."""
        up = (k - self.stage) % self.count
        d, n = (1, up) if up <= self.count - up else (-1, self.count - up)
        for _ in range(n):
            self.go(d)

    def begin(self, path):
        self.path, self.seen = path, set()

    def away(self):
        """Stage 9, then 8 and 1: each different screen of the move, and the block goes from the one to the other."""
        self.begin("away-from-9")
        self.stop("the first")
        for k, d in ((7, -1), (0, 1)):
            self.to(8)
            self.stop("on 9")
            self.seen, self.held = set(), []
            self.move(d)
            self.during(150, every=4, most=40)
            self.stop("away")
            if self.fixed and len(self.held) != 2:
                self.stray.append(dict(field=self.rig.fields, visit=self.visit, path=self.path, what="the block on "
                                       "screen held %d pictures on the way from 9 to %d" % (len(self.held), k + 1)))

    def walk(self, quick=False, away=False):
        n, last = self.count, self.count - 1
        if n == 9:
            self.away()
            self.to(0)
        if away:
            return
        self.begin("forwards")
        self.stop("the first")
        for _ in range(n):
            self.go(1)
            self.stop()
        self.begin("back")                      # highlight one, go back
        for _ in range(n):
            self.go(1)
            self.stop("highlighted")
            self.go(-1)
            self.stop("and back")
            self.go(1)
        self.begin("field-by-field")            # the same once, every different screen of each move
        for d in (1, -1):
            self.seen = set()
            self.move(d, hold=0)
            for k in range(44):
                self.during(1, every=1, most=44, buttons=(STEP[d],) if k < 4 else ())
            self.stop()
        if quick:
            return
        self.begin("backwards")
        for _ in range(n):
            self.go(-1)
            self.stop()
        self.begin("from-last")                 # the last one (the ninth) and back to each other one
        for k in range(last):
            self.to(last)
            self.stop("the last")
            self.to(k)
            self.stop("from the last")
        self.begin("quick")
        for steps, gap in (((1,) * 12, 6), ((-1,) * 12, 6), ((1, -1) * 6, 3), ((1, -1), 14), ((-1, 1), 14)):
            for d in steps:
                self.move(d)
                self.during(gap, every=3, most=12)
            self.during(40, every=3, most=24)
            self.stop("after %d quick" % len(steps))
        self.begin("held")
        for d in (1, -1):
            for _ in range(150):                # past the pad reader's own repeat
                self.field(STEP[d])
                self.watch()
            self.stop("held %s" % STEP[d])

    # a match, and back

    def match(self, how, exit_to):
        """Stage 1, then back to a select: 'quit' ends GAME1 as its own end does (its state 0 and its way out: 3 this
        select, 4 the characters), 'play' plays until it leaves by itself."""
        self.path = "match"
        self.to(0)
        self.settle()
        self.until("match", lambda: 11 <= self.idx() <= 19, 1200, ("a",), 60)
        if self.idx() != 11:
            raise Stuck("stage 1 was wanted, module %d runs" % self.idx())
        self.until("play", lambda: self.rig.peek(G1_STATE, 4) == b"\0\0\0\3", 4000, ("a",), 40)
        self.rig.shot("shots/v%d-match.png" % self.visit)
        for k in range(600):
            self.field(*(["a"] if k % 20 < 3 else []))
        if how == "play":
            self.until("the match's own end", lambda: self.idx() != 11, 60000, ("a",), 20)
            if self.idx() == 5:
                return self.main_menu()
            if self.idx() not in (6, 7):
                raise Stuck("the match ended into module %d" % self.idx())
        else:
            def leave():
                self.rig.poke(G1_EXIT, bytes([exit_to]))
                self.rig.poke(G1_STATE, bytes(4))
            self.until("the way back", lambda: self.idx() != 11, 900, each=leave)
        if self.idx() == 7:
            self.until("stage select", self.board_in, 3000)
        else:
            self.characters()

    def run(self, visits=3, match="quit", quick=False, away=False):
        t, f = time.time(), self.rig.fields
        try:
            self.boot_up()
            for v in range(visits):
                self.enter()
                if self.delay:
                    self.rig.cd_delay(self.delay)
                self.walk(quick, away)
                if self.delay:
                    self.rig.cd_delay("0:0")
                if v + 1 < visits:
                    self.match(match, 3 + v % 2)
        except Stuck as e:
            self.log("STUCK: %s" % e)
            self.stray.append(dict(field=self.rig.fields, visit=self.visit, path=self.path, what="stuck: %s" % e))
        self.save(time.time() - t, self.rig.fields - f)

    def save(self, secs, fields):
        name = "%s %s" % (self.build, self.boot)
        text = table(name, self.stops, self.stray)
        took = sorted(r[2] - r[1] + 1 for r in self.reads if r[2])
        if took:
            first = sorted(r[1] - r[0] for r in self.reads if r[2])
            text += "\n%d reads: the picture's memory changes over %d-%d fields, from %d-%d fields after the press" % (
                len(took), took[0], took[-1], first[0], first[-1])
        if self.partial:
            n = sorted(p[1] for p in self.partial)
            text += "\n%d times the block on screen held part of a picture, for %d-%d fields" % (len(n), n[0], n[-1])
        text += "\n%d fields in %.0f s (%.0f a second)" % (fields, secs, fields / secs if secs else 0)
        (self.out / "table.txt").write_text(text + "\n")
        (self.out / "result.json").write_text(json.dumps(dict(
            build=self.build, boot=self.boot, stops=self.stops, stray=self.stray, reads=self.reads,
            partial=self.partial, delay=self.delay, fields=fields, seconds=secs)))
        for (v, path), shots in self.sheets.items():
            contact(shots, self.out / ("visit%d-%s.png" % (v, path)), "%s, visit %d, %s" % (name, v, path))
        self.log(text)


def line(r):
    pic = "ok" if r["pic_ok"] else "KNOWN (the board's graphics)" if r["stage"] == 8 and not r["pic_bytes"] else \
        "WRONG %d bytes from %s%s" % (r["pic_bytes"], r["pic_at"], "" if r["holds"] is None else
                                      ", it is stage %d's" % (r["holds"] + 1))
    out = "v%d %-10s stage %d  picture %-6s palette %s" % (r["visit"], r["path"], r["stage"] + 1, pic,
                                                           "ok" if r["pal_ok"] else "WRONG %d" % r["palettes"][1])
    if r["board_bytes"]:
        out += "  BOARD %d bytes from %s" % (r["board_bytes"], r["board_at"])
    if r["palettes"][0] or r["palettes"][2]:
        out += "  (other banks %d, %d)" % (r["palettes"][0], r["palettes"][2])
    if r["textures"]:
        out += "  TEXTURES %s" % " ".join(r["textures"])
    return out + "".join("  " + x for x in r["list"][:2]) + ("  [%s]" % r["note"] if r["note"] else "")


def table(name, stops, stray):
    bad = [r for r in stops if not (r["pic_ok"] or r["stage"] == 8 and not r["pic_bytes"]) or not r["pal_ok"] or
           r["board_bytes"] or r["textures"] or r["list"]]
    out = ["build %s: %d stops, %d with a finding" % (name, len(stops), len(bad))]
    out += ["%s  %s" % (name, line(r)) for r in stops]
    out += ["%s  field %d visit %d %s: %s" % (name, s["field"], s["visit"], s["path"], s["what"]) for s in stray]
    return "\n".join(out)


def contact(shots, path, title):
    from PIL import Image, ImageDraw
    w, h, cols = 320, 240, 5
    im = Image.new("RGB", (cols * (w + 6) + 6, ((len(shots) + cols - 1) // cols) * (h + 20) + 24), (32, 32, 32))
    d = ImageDraw.Draw(im)
    d.text((6, 6), title, fill=(255, 255, 255))
    for k, (shot, label) in enumerate(shots):
        x, y = 6 + k % cols * (w + 6), 24 + k // cols * (h + 20)
        im.paste(Image.open(shot).convert("RGB").resize((w, h)), (x, y))
        d.text((x, y + h + 2), label, fill=(255, 90, 90) if "WRONG" in label else (200, 200, 200))
    im.save(path)


# --------------------------------------------------------------------------------------------------- the builds --

def sh(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, stdin=subprocess.DEVNULL, **kw)


RIG_KNOBS = """#if defined(HARNESS) && !defined(LS_MB)
#define LS_MB     0x26002800
#define LS_PADLOG
#define LS_NO_GUARD
#endif
#include "lsnet.h"
"""


def tree(commit, dst):
    """COMMIT's online folder under DST, put there again if DST holds another commit's."""
    sha = subprocess.run(["git", "-C", str(REPO), "rev-parse", commit + "^{commit}"], check=True,
                         stdout=subprocess.PIPE, universal_newlines=True).stdout
    if dst.exists() and (not (dst / "COMMIT").exists() or (dst / "COMMIT").read_text() != sha):
        shutil.rmtree(str(dst))
    if not dst.exists():
        dst.mkdir(parents=True)
        a = subprocess.run(["git", "-C", str(REPO), "archive", commit, "online/patches", "online/tools",
                            "online/helper", "online/rig", "online/sb"], check=True, stdout=subprocess.PIPE).stdout
        subprocess.run(["tar", "x", "-C", str(dst)], input=a, check=True)
        (dst / "COMMIT").write_text(sha)
    return dst / "online"


def build(a):
    w, cue = Path(a.work).resolve(), Path(a.cue).resolve()
    tree(RIG_TREE, w / "src" / "rig")
    for name, commit in list(COMMITS.items()) + [("d", a.fix)]:
        t = tree(commit, w / "src" / name) / "patches" / "keriotosse"
        sh([t / "build.sh"])
        src = (t / "hook.c").read_text()
        if "define LS_MB" not in src:           # the rig's mailbox in place of the UART, in this scratch copy only
            assert src.count('#include "lsnet.h"\n') == 1
            (t / "hook.c").write_text(src.replace('#include "lsnet.h"\n', RIG_KNOBS))
        sh([t / "build.sh"], env=dict(os.environ, HARNESS="1"))
        (t / "hook.c").write_text(src)
        for kind, out in (("build", name), ("build-harness", name + "-online")):
            sh([sys.executable, __file__, "_disc", t, cue, t / kind / "hook.bin", w / "disc" / out])
    for name, player in (("b", a.players17), ("b13", a.players13)):
        if Path(player).exists():
            sh([sys.executable, __file__, "_player", w / "src" / "b" / "online" / "patches" / "keriotosse", cue, player,
                w / "disc" / name])
    sh([sys.executable, __file__, "_files", w / "src" / "c" / "online" / "patches" / "keriotosse", cue, w / "disc"])
    (w / "disc" / "retail.txt").write_text(str(cue))


def helper_step(cmd, args):
    """One build's own mkker4.py per process."""
    sys.path.insert(0, args[0])
    import mkker4 as mk
    cue = Path(args[1])
    names = mk.parse_cue(cue)
    t1 = mk.Track(cue.parent / names[0])
    recs = [r for r in mk.records(t1, *mk._root(t1)) if r[1] not in (".", "..")]
    if cmd == "_files":
        f = mk.read_files(cue, ["STAGE.SPR", "MENU.BIN", "GAMETTL.SPR"])
        for n, b in f.items():
            (Path(args[2]) / n).write_bytes(b)
        return
    ip = b"".join(t1.user(n) for n in range(16))
    last = max(r[2] + max(1, -(-r[3] // mk.USER)) for r in recs)
    kernel = None
    if cmd == "_player":                        # the kernel with the hook after it, and the IP, off a player's disc
        f = mk.read_files(args[2], ["KERI/0", "KERIIP.BIN", "KERI/MENU.BIN", "KERI/STAGE.SPR"])
        r = mk.read_files(cue, ["MENU.BIN", "STAGE.SPR"])
        print("the player's MENU.BIN and STAGE.SPR are retail:", all(f["KERI/" + n] == r[n] for n in r))
        kernel, kip, out = f["KERI/0"], bytearray(f["KERIIP.BIN"][:0x2000]), Path(args[3])
        mine = out.parent / "b.kernel"
        if mine.exists():
            print("%s: KERI/0 %d bytes, %s v0.3-beta5's hook as built here" % (
                out.name, len(kernel), "the same as" if mine.read_bytes() == kernel else "not"))
    else:
        hook, out = Path(args[2]), Path(args[3])
        sym = mk.symbols(hook.with_suffix(".sym"))
        tail, text2 = mk.split_hook(hook.read_bytes(), sym)
        if hasattr(mk, "hook_file"):
            blob = mk.hook_file(tail, sym)
            kip = bytearray(mk.keri_ip(ip, text2, sym, last, len(blob), zlib.crc32(blob)))
        else:
            kernel = mk.patch_kernel(mk.read_files(cue, ["0"])["0"], tail, sym)
            kip = bytearray(mk.keri_ip(ip, text2, sym))
            if out.name == "b":
                out.parent.mkdir(parents=True, exist_ok=True)
                (out.parent / "b.kernel").write_bytes(kernel)
    kip[0xE0:0xE4] = (0x2000).to_bytes(4, "big")                # the BIOS loads all of it, hook_boot too
    blob = kernel or blob
    data = bytearray(t1.data)

    def put(lba, b):
        for k in range(-(-len(b) // mk.USER)):
            u = b[k * mk.USER:(k + 1) * mk.USER].ljust(mk.USER, b"\0")
            data[(lba + k) * mk.SECTOR:(lba + k + 1) * mk.SECTOR] = mk.mode1_sector(lba + k, u)
    assert not any(any(t1.user(last + k)) for k in range(-(-len(blob) // mk.USER)))      # the empty postgap
    put(0, bytes(kip))
    put(last, blob)
    if kernel:                                  # the root's `0` is this kernel
        r = next(r for r in recs if r[1] == "0")
        sec = bytearray(t1.user(r[5]))
        sec[r[6] + 2:r[6] + 10] = struct.pack("<I", last) + struct.pack(">I", last)
        sec[r[6] + 10:r[6] + 18] = struct.pack("<I", len(kernel)) + struct.pack(">I", len(kernel))
        put(r[5], bytes(sec))
    out.mkdir(parents=True, exist_ok=True)
    (out / "KER (Track 01).bin").write_bytes(data)
    for n in names[1:]:
        if not (out / n).exists():
            (out / n).symlink_to(cue.parent / n)
    (out / "KER.cue").write_text(cue.read_text().replace(names[0], "KER (Track 01).bin"))


# ----------------------------------------------------------------------------------------------------- the runs --

def rig_path(w):
    src = w / "src" / "rig" / "online"
    sys.path[:0] = [str(src / "rig"), str(src / "patches" / "bomberman"), str(src / "helper")]


def load_disc(w):
    return Disc(*((w / "disc" / n).read_bytes() for n in ("STAGE.SPR", "MENU.BIN", "GAMETTL.SPR")))


def logger(out):
    f = open(str(out / "log.txt"), "w", buffering=1)

    def log(s):
        print(s, flush=True)
        f.write(s + "\n")
    return log


def lengths(visits, quick, count, away=False, slow=0):
    """Fields of a run: about 170 a stop (a read, the animation, 110 quiet); SLOW: the drive's longest delay."""
    n, stop = count, 170 + 2 * slow
    first = 5 * stop + 440 if n == 9 else 0
    if away:
        return 6000 + visits * first + (visits - 1) * 3500
    walk = first + (1 + n) * stop + n * (2 * stop + 60) + 2 * stop
    walk += 0 if quick else n * stop + (n - 1) * (2 * stop + 150) + 2200 + 700
    return 6000 + visits * walk + (visits - 1) * 3500


def estimate(a=None):
    print("minutes at 60 and at 120 fields a second (the run prints its own rate; the kit's is not known here)")
    f = lengths(1, False, 9, True)
    print("  %-13s %-8s 1 visit   %6d fields  %4.0f  %4.0f" % ("b13, b, c, d", "--away", f, f / 3600.0, f / 7200.0))
    for b, count in (("a", 3), ("a5", 8), ("b13, b, c, d", 9)):
        for quick in (True, False):
            f = lengths(3, quick, count)
            print("  %-13s %-8s 3 visits  %6d fields  %4.0f  %4.0f" % (b, "--quick" if quick else "all", f, f / 3600.0,
                                                                         f / 7200.0))


def run(a):
    w = Path(a.work).resolve()
    if a.cd_delay and not re.fullmatch(r"\d+:\d+", a.cd_delay):
        raise SystemExit("--cd-delay MS:RND")
    if a.away and a.build in ("a", "a5"):
        raise SystemExit("--away: a build with stage 9")
    rig_path(w)
    if a.boot == "online" and a.build not in ("b", "c", "d"):
        raise SystemExit("sessions: builds b, c and d")
    out = w / "runs" / "-".join([a.build, a.boot] + ["play"] * (a.match == "play") + ["away"] * a.away +
                                ["slow"] * bool(a.cd_delay))
    if out.exists():
        shutil.rmtree(str(out))
    out.mkdir(parents=True)
    log = logger(out)
    count = {"a": 3, "a5": 8}.get(a.build, 9)
    walk = Walk(None, load_disc(w), out, a.build, a.boot, log, a.cd_delay)
    f = lengths(a.visits, a.quick, count, a.away, walk.slow)
    log("%s %s: about %d fields, %.0f min at 60 a second, %.0f at 120" % (a.build, a.boot, f, f / 3600.0, f / 7200.0))
    if a.build in ("a", "a5"):
        cue = (w / "disc" / "retail.txt").read_text()
    else:
        cue = w / "disc" / (a.build + ("-online" if a.boot == "online" else "")) / "KER.cue"
    if a.boot == "online":
        walk.rig = Online(cue, out, w / "src" / a.build / "online" / "patches" / "keriotosse" / "build-harness")
    else:
        walk.rig = Offline(cue, out)
    walk.run(a.visits, a.match, a.quick, a.away)


class Seat(Offline):
    """One of two consoles (twocon.py): seat 0 moves, seat 1 is an idle pad; both check at each stop."""

    def __init__(self, args, seat, out, pipe):
        import twocon
        rig = self

        class C(twocon.Console):
            def pad_at(self, run):
                return rig.want if seat == 0 else 0

            def check(self, key):
                rig.told.append((key, self.peer_logic[key]))

        self.want, self.told, self.keys = 0, collections.deque(), 0
        self.h = C(args, seat, out, pipe)
        from beetle import KIT
        self.s, self.fields = self.h.s, 0
        self.core = Core(self.s, KIT / "core-source/mednafen_saturn_libretro.dylib")
        self.bits = harness().PAD_BITS

    def step(self, buttons=()):
        self.want = sum(self.bits[b] for b in buttons)
        self.h.field()
        self.fields += 1

    def tell(self, what):
        self.keys += 1
        self.h.out_msgs.append(("logic", self.keys, what))


def two_seat(a, seat, pipe, w):
    rig_path(w)
    import twocon
    out = w / "runs" / ("%s-two" % a.build) / ("seat%d" % seat)
    out.mkdir(parents=True, exist_ok=True)
    base = w / "src" / a.build / "online" / "patches" / "keriotosse" / "build-harness"
    args = argparse.Namespace(game="ker", cue=str(w / "disc" / (a.build + "-online") / "KER.cue"), delay=8, jitter="0",
                              window=None, rare=False, seed=1, cache="full", bdir=str(base), latency=5, trace=None,
                              trace_fields=None, press=None, add=None, fifo=False, line=110, lose=None, hold=False,
                              hold_from=0)
    twocon.SCRIPT = lambda r, s: 0
    rig = Seat(args, seat, out, pipe)
    walk = Walk(rig, load_disc(w), out, a.build, "two", logger(out))
    if seat == 0:
        old = walk.stop

        def stop(note=""):
            old(note)
            rig.tell(["stop", walk.stage, walk.path, note])
            walk.wait(60)
        walk.stop = stop
        walk.boot = "online"
        walk.run(1, quick=a.quick)
        rig.tell(["end"])
        try:
            walk.wait(20)
        except (EOFError, OSError):             # the other console has ended
            pass
        return
    walk.boot = "online"
    walk.visit = 1
    t = time.time()
    while rig.fields < 60000:
        walk.field()
        if not rig.told:
            continue
        what = rig.told.popleft()[1]
        if what[0] == "end":
            break
        r = check(walk.disc, rig.core.vram(), rig.core.cram(), rig.peek(TABLE_RAM, 0x7E0), what[1], walk.fixed)
        r.update(visit=1, path=what[2], regs=None, field=rig.fields, note=what[3])
        r["shot"] = str(rig.shot("shots/%s-%03d-stage%d.png" % (what[2], len(walk.stops), what[1] + 1)))
        walk.path = what[2]
        walk.stops.append(r)
        walk.sheet(r["shot"], "stage %d%s" % (what[1] + 1, "" if r["pic_ok"] and r["pal_ok"] else " WRONG"))
    walk.save(time.time() - t, rig.fields)


def two(a):
    import multiprocessing as mp
    w = Path(a.work).resolve()
    ctx = mp.get_context("spawn")
    p, q = ctx.Pipe()
    ps = [ctx.Process(target=two_seat, args=(a, k, x, w)) for k, x in ((0, p), (1, q))]
    for x in ps:
        x.start()
    p.close()
    q.close()
    while any(x.is_alive() for x in ps):
        time.sleep(1)
        if any(x.exitcode for x in ps):         # one failed: the other would wait for it for ever
            for x in ps:
                x.terminate()
            raise SystemExit("a console failed: see runs/%s-two/seat*/log.txt" % a.build)


def tables(a):
    w = Path(a.work).resolve()
    runs = [(p.parent, json.loads(p.read_text())) for p in sorted(w.glob("runs/**/result.json"))]
    ref = {}
    for _, r in runs:
        if r["build"] in ("a", "a5"):
            for s in r["stops"]:
                ref.setdefault(s["stage"], bytes.fromhex(s["cram"]))
    for p, r in runs:
        print(table("%s %s" % (r["build"], r["boot"]), r["stops"], r["stray"]))
        first = {}
        for s in r["stops"]:
            c = bytes.fromhex(s["cram"])
            for what, want in (("build a's", ref.get(s["stage"])), ("the first visit's", first.get(s["stage"]))):
                if want and c[BANK:BANK + 0x200] != want[BANK:BANK + 0x200]:
                    print("  PALETTE: visit %d %s stage %d is not %s" % (s["visit"], s["path"], s["stage"] + 1, what))
                elif want and c != want:
                    print("  colour RAM: visit %d %s stage %d, %d bytes outside the board's bank are not %s" % (
                        s["visit"], s["path"], s["stage"] + 1, sum(x != y for x, y in zip(c, want)), what))
            first.setdefault(s["stage"], c)
        print("  sheets: %s/visit*.png\n" % p)


# ------------------------------------------------------------------------------------------------- the self-check --

class FakeCore:
    verified = True

    def __init__(self, rig):
        self.rig = rig

    def vram(self):
        return bytes(self.rig.v)

    def cram(self):
        return bytes(self.rig.c)


class Fake:
    """A made-up console: boot, character select, stage select and GAME1 as Walk sees them. FAULT plants one."""

    def __init__(self, disc, out, count, ninth, fault=None):
        self.disc, self.out, self.count, self.ninth, self.fault = disc, Path(out), count, ninth, fault
        self.v, self.c, self.ram = bytearray(0x80000), bytearray(0x1000), {}
        self.fields, self.t, self.mode, self.was, self.held = 0, 0, "logo", (), 0
        self.k, self.busy, self.came, self.late, self.next = 0, 0, 0, 0, 4000
        self.core = FakeCore(self)
        self.poke(IDX, b"\0")
        self.poke(LIST6, bytes(4))
        self.poke(G1_STATE, bytes(4))
        self.poke(TABLE_RAM, bytes(0x7E0))

    def peek(self, a, n):
        return bytes(self.ram.get(a + i, 0) for i in range(n))

    def poke(self, a, b):
        for i, x in enumerate(b):
            self.ram[a + i] = x

    def region(self):
        o, p = BOARD - VRAM, BLOCK - VRAM
        return Core.swap(bytes(self.v[o:p])), Core.swap(bytes(self.v[p:p + SIZE]))

    def select_regs(self, count):
        return (self.k, 20) if self.mode == "select" and not self.busy else None

    def shot(self, name):
        from PIL import Image
        p = self.out / name
        Image.new("RGB", (32, 24), (20 * self.k, self.fields % 251, 90)).save(p)
        return p

    def cd_delay(self, spec):
        self.late = sum(int(x) for x in spec.split(":")) * 60 // 1000

    def picture(self, n):
        """N of 6 parts of the stage's block in; a build with its own ninth shows it only whole."""
        if n < 1 or n < 6 and self.ninth and self.fault not in ("part", "third"):
            return
        o, want = BLOCK - VRAM, self.ninth if self.k == 8 and self.ninth else self.disc.block(self.k)
        if n < 6 and self.fault == "third":
            want, n = self.disc.block(4), 6
        e = SIZE * n // 6
        self.v[o:o + e] = want[:e]
        if n == 6 and self.fault == "back" and self.came < 0 and self.k == 2:
            self.v[o + 0x7000:o + 0x7040] = b"\x99" * 64

    def step(self, buttons=()):
        self.fields += 1
        self.t += 1
        new = [b for b in buttons if b not in self.was]
        self.held = self.held + 1 if buttons and not new else 0
        self.was = tuple(buttons)
        idx = self.peek(IDX, 1)[0]
        if self.mode == "logo" and "start" in new:
            self.poke(IDX, b"\3")
            self.mode, self.t = "load", 0
        elif self.mode == "load" and self.t > 40:
            self.poke(TABLE_RAM, bytes(0x7E0))
            self.mode, self.t = {3: "title", 6: "chars", 7: "enter"}[idx], 0
            if idx in (6, 7):
                self.poke(TABLE_RAM, self.disc.at(TABLE_ROM, 0x7E0))
        elif self.mode == "title" and "start" in new:
            self.poke(TABLE_RAM, self.disc.at(TABLE_ROM, 0x7E0))
            self.mode, self.sign = "signs", 0
        elif self.mode == "signs":
            self.sign += "down" in new
            if "a" in new:
                assert self.sign % 3 == 1, "the wrong sign was taken"
                self.mode, self.t = "chars", 0
        elif self.mode == "chars" and self.t > 300 and "a" in new:
            self.mode = "enter"
        elif self.mode == "enter":
            o = BOARD - VRAM
            self.v[o:o + len(self.disc.board)] = self.disc.board
            for c, a in BANKS:
                self.c[c:c + 0x200] = self.disc.at(a, 0x200)
            if self.fault == "palette" and self.peek(LIST6 + 8, 1) == b"\1":
                self.c[0x2A0] ^= 0x40
            self.sprite(0xD7, 5, 0)
            self.mode, self.k, self.busy = "select", 0, 6
        elif self.mode == "select":
            if self.busy:
                self.busy -= 1
                self.picture(6 - self.busy)
                return
            if self.held and self.held % 16 == 0:
                new = list(buttons)
            d = ("up" in new) - ("down" in new)
            if d:
                self.k, self.busy, self.came = (self.k + d) % self.count, 6 + self.late, d
            if self.fault == "stray" and self.fields >= self.next:
                self.next += 4000
                self.v[BOARD - VRAM + 5000] ^= 1
            if "a" in new:
                self.poke(IDX, bytes([11 + self.k]))
                self.poke(G1_STATE, b"\0\0\0\3")
                self.mode = "game"
        elif self.mode == "game" and self.peek(G1_STATE, 4) == bytes(4):
            self.poke(IDX, bytes([{3: 7, 4: 6}[self.peek(G1_EXIT, 1)[0]]]))
            self.poke(LIST6 + 8, b"\1")
            self.mode, self.t = "load", 0

    def sprite(self, tex, mode, colr, at=0):
        _, _, cga, hsize = textures(self.disc.at(TABLE_ROM, 0x7E0))[tex]
        struct.pack_into(">6H", self.v, at, 0, 0, mode << 3, colr, cga, hsize)
        struct.pack_into(">H", self.v, at + 32, 0x8000)


def made_up():
    stage = b"".join(bytes(((k * 37 + i * 11 + (i >> 7)) & 0xFF) for i in range(2048)) for k in range(265))
    stage += bytes(1024)
    menu = bytearray(bytes((i * 3 + (i >> 8)) & 0xFF for i in range(0x33000)))
    for n in range(0xFC):
        struct.pack_into(">4H", menu, TABLE_ROM - MENU + 8 * n, 80, 20, (0x3EB80 + n * 0x280) // 8, 0x0A14)
    title = bytes(88 if (i % 128) % 3 == 0 and 9 <= i % 128 <= 118 else 0 for i in range(9 * 14336))
    return Disc(stage, bytes(menu), title)


def selftest(a=None):
    import tempfile
    disc, n = made_up(), 0

    def ok(cond, what):
        nonlocal n
        n += 1
        print("%-6s %s" % ("ok" if cond else "FAILED", what))
        if not cond:
            raise SystemExit(1)

    f = Fake(disc, ".", 9, None)
    f.mode = "enter"
    for _ in range(9):
        f.step()
    tab = disc.at(TABLE_ROM, 0x7E0)

    def at(v=None, c=None, t=tab, stage=0, fixed=False):
        return check(disc, bytes(v or f.v), bytes(c or f.c), t, stage, fixed)

    r = at()
    ok(r["pic_ok"] and r["pal_ok"] and r["sprites"] == 1 and not (r["board_bytes"] or r["textures"] or r["list"]),
       "a right stop has no finding")
    v = bytearray(f.v)
    v[BLOCK - VRAM + 0x7001] ^= 1
    r = at(v)
    ok(not r["pic_ok"] and r["pic_bytes"] == 1 and r["pic_at"] == "%08X-%08X" % ((BLOCK + 0x7001,) * 2),
       "one wrong byte of the picture, where")
    ok(not at(stage=3)["pic_ok"] and at(stage=3)["holds"] == 0, "another stage's picture, and whose")
    v = bytearray(f.v)
    v[BOARD - VRAM + 9] ^= 1
    ok(at(v)["board_bytes"] == 1 and at(v)["pic_ok"], "one wrong byte of the board's graphics")
    c = bytearray(f.c)
    c[0x3FF] ^= 1
    ok(not at(c=c)["pal_ok"] and at(c=c)["pic_ok"], "one wrong byte of the board's palette")
    t = bytearray(tab)
    t[0xD7 * 8 + 5] ^= 1
    ok(at(t=bytes(t))["textures"] == ["D7"], "a changed texture table entry")
    f.sprite(0xC0, 4, 0x200)
    ok(len(at()["list"]) == 1, "a sprite of the board in another colour bank")
    f.sprite(0xC0, 4, 0x100)
    struct.pack_into(">H", f.v, 10, 0x0A15)
    ok("no texture" in at()["list"][0], "a sprite of another size")
    struct.pack_into(">H", f.v, 32, 0x1000)
    struct.pack_into(">H", f.v, 34, 0)
    ok(at()["list"][-1] == "the list has no end", "a list without an end")

    state = b"RZ" * 4 + b"MDFNSVST" + bytes(24)
    for sec, name, blob in ((b"SCSP", b"VRAM", b"no"), (b"VDP1", b"VRAM", b"yes!")):
        var = b"\1x" + struct.pack("<I", 2) + b"zz" + bytes([len(name)]) + name + struct.pack("<I", len(blob)) + blob
        state += sec.ljust(32, b"\0") + struct.pack("<I", len(var)) + var
    ok(state_var(state + bytes(64), "VDP1", "VRAM") == b"yes!", "a variable of a save state")

    def walk(build, boot, fault=None, visits=2, quick=False, away=False, delay=None):
        with tempfile.TemporaryDirectory() as d:
            count, ninth = {"a": 3, "a5": 8}.get(build, 9), disc.drawn_ninth() if build == "d" else None
            w = Walk(Fake(disc, d, count, ninth, fault), disc, d, build, boot, lambda s: None, delay)
            w.run(visits, quick=quick, away=away)
            sheets = len(list(Path(d).glob("visit*.png")))
            return w, sheets, table(build, w.stops, w.stray)

    for build, boot in (("a", "menu"), ("a5", "cold"), ("c", "cold"), ("d", "cold")):
        w, sheets, text = walk(build, boot)
        seen = {r["stage"] for r in w.stops}
        ok(" 0 with a finding" in text and not w.stray and seen == set(range(w.count)) and
           sheets == (16 if w.count == 9 else 14),
           "build %s, %s boot: %d stops on %d stages in 2 visits, %d fields, nothing found" % (
               build, boot, len(w.stops), len(seen), w.rig.fields))
        ok(all(r["regs"][0] == r["stage"] and (r["path"] in ("quick", "held") or "moved" not in r["note"])
               for r in w.stops), "  every settled move was the one meant")
    ninth = [r for r in walk("c", "cold", visits=1, quick=True)[0].stops if r["stage"] == 8]
    ok(ninth and all("KNOWN" in line(r) for r in ninth), "build c's ninth is told as the known one")
    w, _, text = walk("c", "cold", "back", 1)
    bad = [r for r in w.stops if r["pic_bytes"]]
    ok(bad and all(r["stage"] == 2 and r["pic_bytes"] for r in bad) and "WRONG" in text and
       not any(r["pic_bytes"] for r in w.stops if r["path"] == "forwards"),
       "a picture wrong only on the way back is found")
    w, _, text = walk("b", "cold", "palette")
    ok({r["visit"] for r in w.stops if not r["pal_ok"]} == {2}, "a palette wrong only after a match is found")
    ok(walk("c", "cold", "stray", 1)[0].stray, "a write into the board's graphics between stops is found")
    for build, delay in (("c", None), ("c", "400:800"), ("d", None), ("d", "400:800")):
        w, sheets, text = walk(build, "cold", visits=1, away=True, delay=delay)
        ok(" 0 with a finding" in text and not w.stray and [r["stage"] for r in w.stops] == [0, 8, 7, 8, 0] and
           sheets == 1 and bool(w.partial) == (build == "c") and w.rig.late == 0 and
           (w.reads[-1][2] or w.reads[-1][1]) - w.reads[-1][0] >= w.slow,
           "build %s, away from 9%s: %d times part of a picture" % (
               build, ", the drive slow" if delay else "", len(w.partial)))
    w = walk("d", "cold", "part", 1, away=True)[0]
    ok(w.partial and "part of a picture" in w.stray[0]["what"], "build d: part of a picture on screen is found")
    w = walk("d", "cold", "third", 1, away=True)[0]
    ok(not w.partial and any("held 3 pictures" in s["what"] for s in w.stray),
       "build d: another whole picture between the two is found")
    print("%d checks" % n)


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("_disc", "_player", "_files"):
        return helper_step(sys.argv[1], sys.argv[2:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("build")
    p.add_argument("--work", required=True)
    p.add_argument("--cue", required=True)
    p.add_argument("--fix", default="claude/ker-stage-picture")
    p.add_argument("--players13", default=str(SBEMU / "online/Keriotosse (Aether)/Keriotosse (Aether).cue"))
    p.add_argument("--players17", default=str(SBEMU / "AetherOnlineGames/Keriotosse (Aether)/Keriotosse (Aether).cue"))
    p = sub.add_parser("run")
    p.add_argument("--work", required=True)
    p.add_argument("--build", required=True, choices=("a", "a5", "b13", "b", "c", "d"))
    p.add_argument("--boot", default="cold", choices=("cold", "menu", "online"))
    p.add_argument("--visits", type=int, default=3, help="the first; after a match by 'stage select'; by 'characters'")
    p.add_argument("--match", default="quit", choices=("quit", "play"))
    p.add_argument("--quick", action="store_true", help="only away from 9, forwards and one-and-back")
    p.add_argument("--away", action="store_true", help="only away from 9")
    p.add_argument("--cd-delay", help="MS:RND: while the select is up every CD seek takes MS ms longer, and up to RND")
    p = sub.add_parser("two")
    p.add_argument("--work", required=True)
    p.add_argument("--build", required=True, choices=("b", "c", "d"))
    p.add_argument("--quick", action="store_true")
    p = sub.add_parser("table")
    p.add_argument("--work", required=True)
    sub.add_parser("estimate")
    sub.add_parser("selftest")
    a = ap.parse_args()
    if not a.cmd:
        ap.error("a command is needed")
    dict(build=build, run=run, two=two, table=tables, estimate=estimate, selftest=selftest)[a.cmd](a)


if __name__ == "__main__":
    main()
