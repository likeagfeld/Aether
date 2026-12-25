"""A console for test_hook_saves.py: a game's built hook (build/hook.elf) on sh2cpu.py, a BIOS backup RAM that holds
files by name, and what the switchboard leaves in RAM."""

import os
import re
import struct
import sys

from sh2cpu import Cpu, sections

PATCHES = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(PATCHES), "tools"))
from mkonline import GAMES  # noqa: E402

PATCHED = ("cotton-boomerang", "street-fighter-alpha", "three-dirty-dwarves")   # no session without the game's own words
DISCS = {"blast-chamber": "SBBLAST", "burning-rangers": "SBBR", "guardian-heroes": "SBGH", "megamix": "SBMEGA",
         "radiant-silvergun": "SBRSG", "death-tank": "SBTANK", "winter-heat": "SBWH4", "fighting-vipers": "SBFV",
         "battle-garegga": "SBGAREG", "dodonpachi": "SBDDP", "guardian-force": "SBGFORCE", "virtua-fighter-2": "SBVF2",
         "cotton-boomerang": "SBCOTTON", "street-fighter-alpha": "SBSFA", "legend-of-oasis": "SBOASIS",
         "three-dirty-dwarves": "SBTDD3", "decathlete": "SBDEC"}
STAT, WRITE, READ, DELETE, DIR, VERIFY, SETDATE = 3, 4, 5, 6, 7, 8, 10
BIOS_TBL, SESSION = 0x06000400, 0x5A5A1234
LIB, WORK, CFG, NAME, BUF, OUT, TB = 0x002A0000, 0x002A4000, 0x002A6000, 0x002A6100, 0x002A8000, 0x002B0000, 0x002A6200


def bupdir(name, size, date=0x123456):
    return name.ljust(12, b"\0") + b"comment".ljust(11, b"\0") + b"\1" + struct.pack(">IIHH", date, size, 0, 0)


class Console:
    def __init__(self, lib, game, build=None):
        self.game = game
        base = os.path.join(PATCHES, game)
        build = build or os.path.join(base, "build")
        args = GAMES[DISCS[game]].args
        self.name, at, size = args[args.index("--save") + 1].split(":")
        self.name, self.stage, self.max = self.name.encode(), int(at, 16), int(size, 16)
        self.mailbox = int(args[args.index("--mailbox") + 1], 16)
        with open(os.path.join(build, "hook.elf"), "rb") as f:
            self.code = sections(f.read())
        with open(os.path.join(build, "hook.sym")) as f:
            self.sym = {w[2]: int(w[0], 16) for w in (line.split() for line in f) if len(w) == 3}
        with open(os.path.join(base, "hook.c")) as f:
            src = f.read()
        self.padw = 4 if game == "burning-rangers" else 2
        home = re.search(r"#define LS_SAVE_AT\s+(0x\w+)", src)
        self.home = int(home.group(1), 16) if home else self.sym["_save_head"]
        self.files, self.writes = {}, []        # the console's own backup RAM, and each write or Delete that reached it
        self.cart = None                        # its cartridge (device 1): None, or files too
        self.cpu = Cpu(lib)

    def bios(self, op):
        def call(c):
            dev, b, data, d = c.s.r[4], c.s.r[5], c.s.r[6], c.s.r[7]
            if op == SETDATE:
                return 0x777
            files = self.cart if dev == 1 else self.files if not dev else None
            if files is None:
                return 1
            if op == STAT:
                c.put(data, struct.pack(">6I", 0x8000, 0x200, 0x40, 1000, 20, 5))
                return 0
            name = c.get(b, 12).split(b"\0")[0]
            if op == WRITE:
                self.writes.append((dev, name))
                if d and name in files:
                    return 6
                files[name] = c.get(data, struct.unpack(">I", c.get(b + 28, 4))[0])
                return 0
            if name not in files:
                return 0 if op == DIR else 5
            if op == READ:
                c.put(data, files[name])
            elif op == DELETE:
                self.writes.append((dev, name))
                del files[name]
            elif op == DIR:
                c.put(d, bupdir(name, len(files[name])))
                return 1
            return 0
        return call

    def bup_init(self, c):
        c.set_word(0x06000354, BIOS_TBL)
        c.put(c.s.r[6], struct.pack(">6H", 1, 1, 2 * (self.cart is not None), self.cart is not None, 0, 0))

    def boot(self, seats, save=None, own=0):
        """The hook's boot with START's seed for seats (0: no session) and the switchboard's block (save None: no block
        written, what RAM held stays)."""
        c = self.cpu
        c.ranges("fixed", [])
        for at, data in self.code:
            c.put(at, data)
        for op in range(11):
            c.set_word(BIOS_TBL + 4 * op, 0x100 + 4 * op)
            c.traps[0x100 + 4 * op] = self.bios(op)
        c.traps[0x200] = self.bup_init
        c.set_word(0x06000358, 0x200)
        if self.game == "megamix":              # its hook passes on to SBL's own wrappers
            for at, op in zip((0x060536A0, 0x060536F0, 0x06053748, 0x06053798, 0x060537E0, 0x060538CC),
                              (STAT, WRITE, READ, DELETE, DIR, SETDATE)):
                c.traps[at] = self.bios(op)
        c.set_word(self.mailbox - 4, SESSION)
        c.set_word(self.mailbox, 0x4C530000 | seats << 8 | self.padw if seats else 0)
        if save is not None:
            c.put(self.stage, b"SAV1" + struct.pack(">HH", len(save), own) + (bupdir(self.name, len(save)) + save if save else b""))
        code = [(at, at + len(data)) for at, data in self.code]
        c.ranges("fixed", code)                 # hook_boot copies some of them from the game's files, not here
        c.ranges("inside", code)
        c.s.r[15], c.s.pc = 0x06001F00, self.sym["_hook_boot"]
        c.run()                                 # to the game's entry
        c.ranges("fixed", [])
        c.ranges("inside", [])
        if self.game == "guardian-heroes":      # the boot's srand takes the seed
            c.call(self.sym["_hook_srand"], 1)
        if self.game == "burning-rangers":      # the game's entry clears this (NOTES.md, The host's save)
            c.put(0x060DC000, bytes(0x24000))
        self.init()

    def init(self):
        if self.game != "megamix" and self.game not in PATCHED:         # Megamix: BUP_Init is the game's own
            self.cpu.call(self.cpu.word(self.sym["_hook_bup_init_ptr"]), LIB, WORK, CFG)

    def call(self, op, *args):
        c = self.cpu
        if self.game in PATCHED:
            return c.call(self.sym["_ls_bup"], *((args + (0, 0, 0, 0))[:4] + (op,)))
        if self.game == "megamix":
            f = self.sym["_hook_bup_" + {STAT: "stat", WRITE: "write", READ: "read", DELETE: "delete", DIR: "dir",
                                         SETDATE: "setdate"}[op]]
        else:
            f = c.word(c.word(self.sym["_hook_bup_tbl"]) + 4 * op)
        return c.call(f, *args)

    def read(self, dev=0, name=None):
        """The game's Read of its save, or of another device or name: (the answer, the bytes)."""
        self.cpu.put(NAME, (name or self.name).ljust(12, b"\0"))
        self.cpu.put(OUT, bytes(self.max))
        r = self.call(READ, dev, NAME, OUT, 0)
        return r, self.cpu.get(OUT, self.max)

    def write(self, data, dev=0):
        """The game saves: BUP_Init, SetDate, Write, as its own save routine does."""
        self.init()
        date = self.call(SETDATE, NAME)
        self.cpu.put(NAME, bupdir(self.name, len(data), date & 0xFFFFFFFF))
        self.cpu.put(BUF, data)
        return self.call(WRITE, dev, NAME, BUF, 0)

    def delete(self, dev=0):
        self.cpu.put(NAME, self.name.ljust(12, b"\0"))
        return self.call(DELETE, dev, NAME)

    def stat(self):
        self.cpu.put(TB, bytes(24))
        return self.call(STAT, 0, self.max, TB), self.cpu.get(TB, 24)

    def drop(self):
        """The call is lost: lsnet.h's S as the hook's disarm leaves it."""
        self.cpu.put(self.seats_at, bytes(2))

    def stage_directly(self, save, own):
        """A PATCHED game: the block at its home and S.seats 2 (its first counts are 4 bytes), as its hook_boot leaves them."""
        c = self.cpu
        for at, data in self.code:
            c.put(at, data)
        for op in range(11):
            c.set_word(BIOS_TBL + 4 * op, 0x100 + 4 * op)
            c.traps[0x100 + 4 * op] = self.bios(op)
        c.set_word(0x06000354, BIOS_TBL)
        c.put(self.home, b"SAV1" + struct.pack(">HH", len(save), own) + (bupdir(self.name, len(save)) + save if save else bytes(36)))
        c.put(self.sym.get("_t_seats", self.sym["_S"] + 4), b"\0\0\0\2" if "_t_seats" in self.sym else b"\2")

    def find_seats(self):
        """S.seats: the byte of S that START's seat count changes."""
        s, seen = self.sym["_S"], []
        for n in (1, 2):
            self.boot(n, b"")
            seen.append(self.cpu.get(s, 0x400))
        at = [i for i in range(0x400) if (seen[0][i], seen[1][i]) == (1, 2)]
        assert len(at) == 1, at
        self.seats_at = s + at[0]
