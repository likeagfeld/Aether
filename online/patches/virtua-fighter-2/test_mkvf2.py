#!/usr/bin/env python3
"""hook.c, vf2save.h and mkvf2.py against each other and against the disc, on the host.

  /usr/bin/python3 -m unittest -v test_mkvf2      (from patches/virtua-fighter-2; needs a host cc)
  VF2_CUE="Virtua Fighter 2 (USA) (RE).cue" /usr/bin/python3 -m unittest -v test_mkvf2
  VF2_GAME=AAAVF2.BIN (that disc's file alone) adds only the game's own hit test
VF2_CUE adds the disc tests (mkvf2.py --plain, and the online-disc layout); the hook layout tests need ./build.sh. Neither writes to VF2_CUE's folder."""

import json
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(HERE.parent / "common" / "tests"))
import apart_cases  # noqa: E402
import fightcode_cases as cases  # noqa: E402
import mkvf2  # noqa: E402
import mkdisc  # noqa: E402
from mkonline import GAMES, MATCH_IDS  # noqa: E402

CUE = os.environ.get("VF2_CUE")
SRC = (HERE / "hook.c").read_text()
SAVE_H = (HERE / "vf2save.h").read_text()


def define(name, src=SRC):
    return int(re.search(r"#define %s\s+\(?(?:\([^)]*\))?\(?(0x[0-9A-Fa-f]+)" % name, src).group(1), 16)


def table(name):
    body = re.search(r"%s\[[A-Z0-9_]*\] = \{(.*?)\};" % name, SRC, re.S).group(1)
    body = re.sub(r"/\*.*?\*/", "", body)
    return [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", body)]


def patch_rows():
    body = re.search(r"patch_val\[2\]\[NPATCH\] = \{(.*?)\};", SRC, re.S).group(1)
    return [[int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", row)] for row in re.findall(r"\{([^}]*)\}", body)]


def function(name):
    return re.search(r"\n[a-z ]*\b%s\(void\)\n\{(.*?)\n\}" % name, SRC, re.S).group(1)


def bra_target(at, word):
    """Where a bra (Axxx) or bt/bf (89xx/8Bxx) at `at` goes."""
    if word >> 12 == 0xA:
        d = word & 0xFFF
        d -= 0x1000 if d & 0x800 else 0
    else:
        d = word & 0xFF
        d -= 0x100 if d & 0x80 else 0
    return at + 4 + 2 * d


def disc_file(track, name, sub=None):
    pvd = track.user(16)
    root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    if sub:
        root = mkdisc.find(track, *root, sub)[2:4]
    return track.extent(*mkdisc.find(track, *root, name)[2:4])


MUL, INC = 0x41C64E6D, 0x3039
BCR1 = 0xFFFFFFE0                  # bit 15 reads 1 on the slave SH-2 (the BIOS's reset entry tests it, offset 0x204)
SHARED = 0x060FFC00 + 820          # slRandom's state, GBR+820
STOCK_RAND = """
_stock: mov.l stock_mul,r1
  mov.l @(820,gbr),r0
  sts macl,r3
  mul.l r1,r0
  mov.l stock_inc,r1
  sts macl,r0
  add r1,r0
  mov.l r0,@(820,gbr)
  swap.w r0,r1
  shlr16 r0
  lds r3,macl
  shll r1
  mov #0,r1
  rts
  addc r1,r0
stock_mul: .long 0x41C64E6D
stock_inc: .long 0x3039
"""                                # the disc's slRandom, 0x0604D3A0-0x0604D3BD (Disc checks its bytes)
STOCK_RAND_HEX = "d16fc6cd031a0017d16c001a301cc2cd61094029431a4100e100000b301e"


RNG_NEXT = int(re.search(r"#define RNG_NEXT .*\)(0x[0-9A-Fa-f]+)\)", SRC).group(1), 16)    # slRandom


def asm_block(label):
    """The text of hook.c's __asm__ block that defines `label`."""
    for body in re.findall(r"__asm__\((.*?)\);", SRC, re.S):
        text = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', body)).replace("\\n", "\n")
        if re.search(r"^%s:" % label, text, re.M):
            return text
    raise AssertionError("no __asm__ block defines %s" % label)


class Sh2:
    """Runs the few SH-2 instructions slRandom and hook.c's vf2_rand use, from their assembly text, one at a time.
    Memory is a dict of longs shared between CPUs; `slave` is what BCR1 says."""

    def __init__(self, text, entry, mem, slave, syms=None):
        self.code, self.label, self.lit = [], {}, {}
        syms = syms or {}
        for line in text.split("\n"):
            line = line.split("!")[0].strip()
            m = re.match(r"([.\w]+):\s*(.*)", line)
            if m:
                name, line = m.group(1), m.group(2).strip()
                self.label[name] = len(self.code)
                d = re.match(r"\.(long|word)\s+(.*)", line)
                if d:
                    self.lit[name] = sum(syms[t] if t in syms else int(t, 0)
                                         for t in re.split(r"\s*\+\s*", d.group(2))) & 0xFFFFFFFF
                    continue
            if line and not line.startswith("."):
                self.code.append(line)
        self.r = [0x1000 + i for i in range(16)]
        self.t, self.macl, self.gbr, self.mem, self.slave = 0, 0, 0x060FFC00, mem, slave
        self.pc, self.next, self.done, self.wrote, self.read = self.label[entry], None, False, [], []

    def reg(self, s):
        return int(re.fullmatch(r"r(\d+)", s).group(1))

    def load(self, at):
        self.read.append(at)
        if at == BCR1:
            return 0x03F0 | (0x8000 if self.slave else 0)
        return self.mem[at]

    def store(self, at, v):
        self.wrote.append(at)
        self.mem[at] = v & 0xFFFFFFFF

    def step(self):
        """One instruction; a branch's delay slot is the next step."""
        op, _, args = self.code[self.pc].partition(" ")
        a = [x.strip() for x in args.split(",")] if args else []
        r, pc, jump = self.r, self.pc, self.next
        self.pc, self.next = (jump if jump is not None else pc + 1), None
        if jump == "end":
            self.done = True
        m = 0xFFFFFFFF
        if op == "mov" and a[0].startswith("#"):
            r[self.reg(a[1])] = int(a[0][1:], 0) & m
        elif op == "mov.l" and a[0].startswith("@(") and "gbr" in args:
            r[0] = self.load(self.gbr + int(re.match(r"@\((\d+)", a[0]).group(1)))
        elif op == "mov.l" and "gbr" in args:
            self.store(self.gbr + int(re.search(r"@\((\d+)", args).group(1)), r[0])
        elif op == "mov.l" and a[0].startswith("@"):
            r[self.reg(a[1])] = self.load(r[self.reg(a[0][1:])])
        elif op == "mov.l" and a[1].startswith("@"):
            self.store(r[self.reg(a[1][1:])], r[self.reg(a[0])])
        elif op in ("mov.l", "mov.w"):
            r[self.reg(a[1])] = self.lit[a[0]]
        elif op == "shll16":
            r[self.reg(a[0])] = r[self.reg(a[0])] << 16 & m
        elif op == "shlr16":
            r[self.reg(a[0])] >>= 16
        elif op == "shll":
            self.t = r[self.reg(a[0])] >> 31
            r[self.reg(a[0])] = r[self.reg(a[0])] << 1 & m
        elif op == "swap.w":
            v = r[self.reg(a[0])]
            r[self.reg(a[1])] = (v >> 16 | v << 16) & m
        elif op == "mul.l":
            self.macl = r[self.reg(a[0])] * r[self.reg(a[1])] & m
        elif op == "sts":
            r[self.reg(a[1])] = self.macl
        elif op == "lds":
            self.macl = r[self.reg(a[0])]
        elif op == "add":
            r[self.reg(a[1])] = (r[self.reg(a[1])] + r[self.reg(a[0])]) & m
        elif op == "addc":
            v = r[self.reg(a[1])] + r[self.reg(a[0])] + self.t
            self.t, r[self.reg(a[1])] = v >> 32, v & m
        elif op in ("bt", "bf"):
            if self.t == (op == "bt"):
                self.pc = self.label[a[0]]
        elif op == "bra":
            self.next = self.label[a[0]]
        elif op == "rts":
            self.next = "end"
        elif op != "nop":
            raise AssertionError("instruction not modelled: %s" % self.code[pc])

    def call(self):
        while not self.done:
            self.step()
        return self.r[0]


def lcg(s):
    return (s * MUL + INC) & 0xFFFFFFFF


def rand_of(s):
    """What slRandom returns for the new state s."""
    return (s >> 16) + (s >> 15 & 1)


class Tables(unittest.TestCase):
    """hook.c's session patch against mkvf2.py's list of stock values (which mkvf2.py checks on the disc)."""

    def test_the_session_words_are_mkvf2s_with_their_stock_values(self):
        at = table("patch_at")
        session, stock = patch_rows()
        self.assertEqual(list(zip(at, stock)), [tuple(w) for w in mkvf2.SESSION_WORDS])
        self.assertEqual(len(session), len(at))

    def test_each_session_word_does_what_it_is_for(self):
        session, stock = patch_rows()
        at = table("patch_at")
        s = dict(zip(at, session))
        self.assertEqual(bra_target(0x0602F18A, s[0x0602F18A]), bra_target(0x0602F18A, stock[at.index(0x0602F18A)]))
        self.assertEqual(s[0x0602F18A] >> 12, 0xA)                     # always, not only when the count is nonzero
        self.assertEqual(bra_target(0x06004344, s[0x06004344]), 0x060043CA)    # the check's "no reset" return
        self.assertEqual(s[0x06004346], 0xE000)                        # its delay slot: mov #0,r0
        self.assertEqual(s[0x0604D2C8], 0x0009)                        # slSynch's bsr slRandom: nop
        self.assertEqual(bra_target(0x0604D2C8, stock[at.index(0x0604D2C8)] & 0x0FFF | 0xA000), 0x0604D3A0)  # bsr
        self.assertEqual((s[0x06037830], s[0x06037832]), (0x000B, 0x0009))    # rts; nop
        # the draw's sts mach,r0 (each task's FRT time): mov #0,r0, as the hair/spark update skips on that time
        self.assertEqual((s[0x06004898], stock[at.index(0x06004898)]), (0xE000, 0x000A))
        self.assertLess(at.index(0x06004346), at.index(0x06004344))   # the slot before the branch
        self.assertLess(at.index(0x06037832), at.index(0x06037830))

    def test_the_session_literals_are_mkvf2s(self):
        lits = dict(mkvf2.SESSION_LITS)
        vl, pl, cl = table("vlit"), table("plit"), table("clit")
        self.assertEqual(len(set(vl)), len(vl))
        for n, t in (("NVLIT", vl), ("NPLIT", pl), ("NCLIT", cl)):
            self.assertEqual(len(t), int(re.search(r"#define %s (\d+)" % n, SRC).group(1)))
        self.assertEqual(sorted(a for a, v in lits.items() if v in (0x060FFC22, 0x060FFC23)), sorted(vl))
        self.assertEqual([a for a, v in lits.items() if v == 0x060FFC23], [0x0603DF48])
        self.assertIn("(vlit[i] == 0x0603DF48)", SRC)                 # the byte reader gets the low byte
        self.assertEqual(sorted(a for a, v in lits.items() if v == define("SGL_PER_VAR")), sorted(pl))
        self.assertEqual([lits[a] for a in cl], [define("SGL_PER_VAR") + 6, define("SGL_PER_VAR") + 7])
        self.assertEqual(len(lits), len(mkvf2.SESSION_LITS))

    def test_stock_words_flags_a_wrong_disc(self):
        game = bytearray(0x00060000)
        words = mkvf2.SESSION_WORDS + mkvf2.BOOT_WORDS
        for at, v in words + mkvf2.SESSION_LITS + mkvf2.BOOT_LITS:
            n = 2 if (at, v) in words else 4
            game[at - mkvf2.GAME_BASE:at - mkvf2.GAME_BASE + n] = v.to_bytes(n, "big")
        self.assertEqual(mkvf2.stock_words(game), [])
        game[0x0603DF48 - mkvf2.GAME_BASE + 3] ^= 1
        game[0x0604D2C8 - mkvf2.GAME_BASE + 1] ^= 1
        self.assertEqual(mkvf2.stock_words(game), [0x0604D2C8, 0x0603DF48])
        for at, _ in mkvf2.BOOT_WORDS + mkvf2.BOOT_LITS:
            bad = bytearray(game)
            bad[at - mkvf2.GAME_BASE + 1] ^= 1
            self.assertIn(at, mkvf2.stock_words(bad))

    def test_the_random_split_is_mkvf2s_with_its_stock_values(self):
        """slRandom's second instruction becomes jmp @r1 and its multiplier literal vf2_rand: r1 holds that literal
        at the jump, and the stock third instruction (sts macl,r3) is the jump's delay slot."""
        entry = RNG_NEXT
        self.assertEqual(mkvf2.BOOT_WORDS, ((define("RAND_JMP"), 0xC6CD),))        # mov.l @(820,gbr),r0
        self.assertEqual(mkvf2.BOOT_LITS, ((define("RAND_LIT"), MUL),))
        self.assertEqual(define("RAND_JMP"), entry + 2)
        self.assertEqual(define("RAND_JMP_WORD"), 0x412B)                          # jmp @r1
        stock = bytes.fromhex(STOCK_RAND_HEX)
        first = int.from_bytes(stock[0:2], "big")                                  # mov.l @(disp,pc),r1
        self.assertEqual(first >> 8, 0xD1)
        self.assertEqual((entry + 4 & ~3) + 4 * (first & 0xFF), define("RAND_LIT"))
        self.assertEqual(stock[2:6], bytes.fromhex("c6cd031a"))                    # the word replaced, sts macl,r3
        self.assertEqual(SHARED, define("RNG_STATE"))

    def test_the_random_split_is_set_at_a_sessions_boot_and_never_put_back(self):
        """The slave SH-2 keeps its own copy of the code it has run: the split goes in before the game starts the
        slave, only in a session, and no later patch touches it."""
        boot = function("hook_boot")
        session = boot[boot.index("if (S.seats) {"):boot.index("GAME_ENTRY();")]
        self.assertIn("rand_split();", session[:session.index("}")])
        split = function("rand_split")
        self.assertLess(split.index("lit(RAND_LIT, (unsigned long)vf2_rand);"), split.index("*RAND_JMP = RAND_JMP_WORD;"))
        self.assertIn("SLAVE_RNG = 0;", split)
        self.assertEqual(SRC.count("rand_split()"), 1)                             # the boot's call, no other
        self.assertEqual(SRC.count("RAND_LIT"), 2)
        self.assertEqual(SRC.count("RAND_JMP"), 4)
        self.assertNotIn("RAND", re.search(r"static void set_stock\(int stock\)\n\{(.*?)\n\}", SRC, re.S).group(1))
        self.assertIn("SLAVE_RNG = ~G.seed;", function("hook_title_init"))
        # both SH-2s reach the slave's state past their caches
        self.assertRegex(SRC, r"#define SLAVE_RNG\s+\(\*\(volatile unsigned long \*\)"
                              r"\(\(unsigned long\)&vf2_slave_rng \+ 0x20000000\)\)")

    def test_lockstep_starts_from_one_state_on_every_console(self):
        body = function("hook_title_init")
        for want in ("set_stock(0)", "RNG_STATE = G.seed", "TBL_RNG[0] =", "TBL_RNG[1] =", "PAD_BLOCK[i] = PAD_BLOCK[12 + i] = 0",
                     "vf2_title()", "TASKS[i][4] = TASKS[i][5] = 0", "ls_arm()"):
            self.assertIn(want, body)
        self.assertEqual(define("TBL_RNG"), 0x06091D94)
        self.assertEqual(define("TASKS"), 0x060A96D0)
        self.assertEqual(define("PAD_BLOCK"), 0x060AE9B0)
        pad = function("hook_pad")
        self.assertIn("RNG_NEXT();", pad)
        self.assertIn("G.vblanks++;", pad)
        self.assertIn("COUNTDOWN = 1", pad)


class Random(unittest.TestCase):
    """hook.c's vf2_rand, run from its assembly text: slRandom for the master SH-2, the same generator on the slave's
    own state for the slave, so that neither loses the other's draws."""

    SLAVE = 0x26002300              # any address: the test's own symbol value for vf2_slave_rng, cache-through

    def cpu(self, mem, slave, text=None, entry="_vf2_rand"):
        c = Sh2(text or asm_block("_vf2_rand"), entry, mem, slave, {"_vf2_slave_rng": self.SLAVE - 0x20000000})
        c.macl = c.r[3] = 0xCAFE0000 | slave       # the patched entry's delay slot: sts macl,r3
        return c

    def test_the_master_draws_as_slRandom_does(self):
        for s in (0, 1, 0x7FFF, 0x8000, 0xFFFFFFFF, 0x12345678, 0xF5BABE58):
            want = {SHARED: s, self.SLAVE: 0x1111}
            ref = self.cpu(want, 0, STOCK_RAND, "_stock")
            ref.call()
            mem = {SHARED: s, self.SLAVE: 0x1111}
            c = self.cpu(mem, 0)
            before = list(c.r)
            self.assertEqual(c.call(), rand_of(lcg(s)))
            self.assertEqual(mem, {SHARED: lcg(s), self.SLAVE: 0x1111})
            self.assertEqual(mem, want)
            self.assertEqual((c.r[0], c.r[1], c.macl), (ref.r[0], ref.r[1], ref.macl))
            self.assertEqual(c.macl, 0xCAFE0000)                                   # the caller's MACL (SHC keeps it)
            self.assertEqual(c.r[2:], before[2:])                                  # slRandom changes r0, r1 only
            self.assertEqual(c.wrote, [SHARED])

    def test_the_slave_draws_from_its_own_state_and_leaves_the_shared_one(self):
        for s in (0, 0x8000, 0xFFFFFFFF, 0x2DACAD6C):
            mem = {SHARED: 0x2222, self.SLAVE: s}
            c = self.cpu(mem, 1)
            before = list(c.r)
            self.assertEqual(c.call(), rand_of(lcg(s)))
            self.assertEqual(mem, {SHARED: 0x2222, self.SLAVE: lcg(s)})
            self.assertEqual(c.macl, 0xCAFE0001)
            self.assertEqual(c.r[2:], before[2:])
            self.assertEqual(c.wrote, [self.SLAVE])
            self.assertNotIn(SHARED, c.read)
            self.assertEqual(c.read[0], BCR1)

    def interleaved(self, text, entry, lead, n=3):
        """n draws by each CPU, the slave starting `lead` master instructions late: the two states after."""
        mem = {SHARED: 0x600D5EED, self.SLAVE: 0x0BADF00D}
        cpus = [[self.cpu(mem, k, text, entry) for _ in range(n)] for k in (0, 1)]
        clock = 0
        while any(not c.done for cs in cpus for c in cs):
            for k in (0, 1):
                if k and clock < lead:
                    continue
                c = next((c for c in cpus[k] if not c.done), None)
                if c:
                    c.step()
            clock += 1
        return mem[SHARED], mem[self.SLAVE]

    def test_the_two_cpus_drawing_at_once_lose_no_draw(self):
        """The fault: with slRandom itself, how many advances the shared state takes depends on when the slave
        starts. With vf2_rand the master's three and the slave's three always land, each on its own state."""
        stock = set(self.interleaved(STOCK_RAND, "_stock", lead)[0] for lead in range(0, 40))
        self.assertGreater(len(stock), 1)                                          # the disc's own routine: it varies
        s3 = lcg(lcg(lcg(0x600D5EED)))
        v3 = lcg(lcg(lcg(0x0BADF00D)))
        for lead in range(0, 40):
            self.assertEqual(self.interleaved(None, "_vf2_rand", lead), (s3, v3), lead)

    def test_the_literal_for_the_slaves_state_is_cache_through(self):
        text = asm_block("_vf2_rand")
        self.assertRegex(text, r"\.long _vf2_slave_rng \+ 0x20000000")
        self.assertEqual(len(re.findall(r"_vf2_slave_rng", text)), 1)


class LeaveInLoads(unittest.TestCase):
    """A+B+C+Start during a load (no main-loop pass, so no step): the game's own vblank list calls hook_vbl in the
    play-time callback's place, every field, and lsnet's ls_leave_field watches this console's real record once the
    steps have stopped."""

    def body(self, name):
        return SRC.split("void %s(void)\n{" % name)[1].split("\n}\n")[0]

    def test_the_vblank_list_gets_hook_vbl_in_the_play_time_callbacks_place(self):
        for lit in (0x0600457C, 0x06029C34):                        # both registrations of the callback
            self.assertIn((lit, 0x06037830, "_hook_vbl"), mkvf2.LITS)
        self.assertIn("#define PLAY_TIME  ((void (*)(void))0x06037830)", SRC)
        self.assertIn((0x06037830, 0xD10B), mkvf2.SESSION_WORDS)    # still rts in a session: hook_vbl calls it

    def test_a_sessions_every_backup_ram_call_goes_through_the_hold(self):
        """The vblank can leave between steps, so never inside a backup RAM write: in a session the game's table is
        always bup_fake (with no shared save too: ls_bup passes each call on through ls_save_real, which holds the
        leave off; patches/common/tests/test_lssave.py LeaveHeldOff)."""
        self.assertIn("    hook_bup_tbl = S.seats || LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;", SRC)
        self.assertEqual(SRC.count("BIOS_BUP_TBL;"), 1)
        self.assertIn('_bup_fake: .long _bup_e1,_bup_e1,_bup_e2,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e8,_bup_e9,'
                      '_bup_e10\\n', SRC)
        self.assertLess(SRC.index('#include "lsnet.h"'), SRC.index('#include "vf2save.h"'))

    def test_hook_vbl_watches_the_real_record_in_a_session_and_always_runs_the_play_time(self):
        v = self.body("hook_vbl")
        self.assertIn("    if (S.armed)\n        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n", v)
        self.assertTrue(v.rstrip().endswith("PLAY_TIME();"), v)
        self.assertNotIn("if", v.split("ls_leave_field")[1])       # the play time is not inside the session test
        pad = SRC.split("static unsigned short local_pad(void)\n{")[1].split("\n}\n")[0]
        self.assertIn("*r = SGL_PER;", pad)                         # SGL's own record, never the session's fake one
        self.assertNotIn("fake", pad)
        self.assertEqual(define("SGL_PER"), 0x060F9C5C)

    def test_the_step_counts_as_before_and_starts_the_quiet_fields_again(self):
        p = self.body("hook_pad")
        self.assertIn("    ls_leave_step((S.local & LS_LEAVE) == LS_LEAVE);\n    ls_next();", p)
        self.assertEqual(SRC.count("ls_leave_watch("), 0)
        self.assertEqual(SRC.count("ls_leave_step("), 1)
        self.assertEqual(SRC.count("ls_leave_field("), 1)

    def test_the_quiet_fields_are_longer_than_a_slow_frame_and_shorter_than_a_short_press(self):
        q = int(re.search(r"#define LS_LEAVE_QUIET\s+(\d+)", SRC).group(1))
        self.assertLess(SRC.index("#define LS_LEAVE_QUIET"), SRC.index('#include "lsnet.h"'))
        self.assertGreaterEqual(q, 18)          # a step every 17 fields was seen in a session (NOTES.md)
        self.assertLessEqual(q + 2, 30)         # a half-second press wholly inside a load still has two watched fields

    def test_hook_vbl_touches_no_smpc_or_uart_register(self):
        lst = HERE / "build" / "hook.lst"
        if not lst.exists():
            self.skipTest("no build/hook.lst (./build.sh)")
        lst = lst.read_text().split("<_hook_vbl>:")[1].split("\n\n")[0]
        self.assertNotRegex(lst, r"(?i)\b(20100|25895|25825)[0-9a-f]{3}\b")
        self.assertIn("6037830", lst.lower())


class Save(unittest.TestCase):
    """One name, address and size for the session's save, everywhere it is written down."""

    def test_the_save_is_named_staged_and_sized_alike(self):
        args = GAMES["SBVF2"].args
        name, addr, size = args[args.index("--save") + 1].split(":")
        self.assertEqual(name.encode(), mkvf2.SAVE_NAME)
        self.assertEqual(re.search(r'#define VF2_SAVE_NAME "(\w+)"', SAVE_H).group(1).encode(), mkvf2.SAVE_NAME)
        self.assertEqual(int(addr, 16), mkvf2.SAVE_STAGE)
        self.assertEqual(int(addr, 16), define("SAVE_STAGE"))
        self.assertEqual(int(size, 16), mkvf2.SAVE_MAX)
        self.assertEqual(int(size, 16), define("LS_SAVE_MAX", SAVE_H))
        self.assertEqual(define("VF2_SAVE_BUF", SAVE_H), mkvf2.SAVE_BUF)
        self.assertEqual(int(args[args.index("--mailbox") + 1], 16), mkvf2.MAILBOX + 4)
        self.assertEqual(len(mkvf2.SAVE_NAME), len(mkvf2.RETAIL_SAVE))

    def test_the_stage_and_the_session_copy_sit_where_nothing_else_is(self):
        end = 8 + 36 + mkvf2.SAVE_MAX
        self.assertLessEqual(mkvf2.SAVE_STAGE + end, 0x00300000)              # low RAM, zeroed after the take
        at = define("VF2_DATA_AT")
        self.assertGreaterEqual(at, 0x060C6000 + 0x2000)                      # BUP_Init's work area (8 KB)
        self.assertLessEqual(at, 0x060C8000)                                  # the boot's probe Read buffer

    def test_mkonline_pins_the_match_id(self):
        self.assertEqual(MATCH_IDS["SBVF2"], json.loads((REPO / "tools" / "pins_adapter.json").read_text())["SBVF2"]["id"])    # the built disc's
        self.assertIsNone(GAMES["SBVF2"].ref)
        self.assertTrue(GAMES["SBVF2"].retail)


class Vf2Save(unittest.TestCase):
    """vf2save.h over lssave.h, built for the host and driven call by call."""

    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.tmp, "vf2save")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(HERE), "-I",
                               str(HERE.parent / "common"), "-o", cls.exe, str(HERE / "vf2save_host.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_(self, *cmds):
        out = subprocess.run([self.exe], input="\n".join(cmds) + "\n", stdout=subprocess.PIPE,
                             universal_newlines=True, timeout=10, check=True).stdout.split("\n")
        return [l for l in out if l]

    FULL = "%d a1b2c3d4" % mkvf2.SAVE_MAX       # the host's save; the game's defaults read DEFA1701
    BOOT = ["debug 0 = 5", "stat 0 = 0", "stat 1 = 1", "stat 2 = 1"]
    READS = BOOT + ["probe 0 = 0", "read 0 = 0", "read 0 = 0", "boots, plays a1b2c3d4"]
    FRESH = BOOT + ["probe 0 = 5", "write 0 = 0", "read 0 = 0", "read 0 = 0", "boots, plays defa1701"]

    def test_the_boot_reads_the_hosts_save_twice_and_writes_nothing(self):
        """The game's boot call by call (vf2save_host.c boot): a second Read answered "not found" deletes the save and
        writes the defaults, on the host over its own file."""
        for own in "10":
            out = self.run_("file " + self.FULL, "stage 1 %s %s" % (own, self.FULL), "boot", "own")
            self.assertEqual(out, ["T 0"] + self.READS + ["F 11432 a1b2c3d4"], own)

    def test_after_the_title_a_write_reaches_the_host_only(self):
        for own, passed, file in (("1", ["R 4"], "01020304"), ("0", [], "0a0b0c0d")):
            out = self.run_("file 11432 0a0b0c0d", "stage 1 %s %s" % (own, self.FULL), "boot", "title", "save 01020304",
                            "own", "dump")
            self.assertEqual(out[9:], passed + ["write 0 = 0", "F 11432 " + file, "S 11432 %s VFIGHTER_ON 0 a1b2c3d4" % own])

    def test_no_write_reaches_backup_ram_before_the_title(self):
        """With a host's save staged: whatever the boot does, its defaults and a write after a Delete included."""
        for more in (["save 01020304"], ["write VFIGHTER_ON 0102"], ["boot", "save 01020304"]):
            out = self.run_("file " + self.FULL, "stage 1 1 " + self.FULL, "boot", *more, "own")
            self.assertEqual([l for l in out if l[0] in "RF"], ["F 11432 a1b2c3d4"], more)

    def test_a_failed_read_ends_the_hosts_writes(self):
        """The title's drop, then the game's Read into its image (its device choice, state 36) and what it does next."""
        out = self.run_("file " + self.FULL, "stage 1 1 " + self.FULL, "boot", "title", "read VFIGHTER_ON game",
                        "save defa1701", "save 01020304", "own")
        self.assertEqual(out[9:], ["= 5 00000000", "write 0 = 0", "write 0 = 0", "F 11432 a1b2c3d4"])
        out = self.run_("file " + self.FULL, "stage 1 1 " + self.FULL, "read VFIGHTER_OM game", "boot", "title",
                        "save 01020304", "own")
        self.assertNotIn("R 4", out)                    # a failure before the title is not forgotten at it

    def test_a_host_with_no_save_creates_one_at_boot_and_a_guest_does_not(self):
        out = self.run_("stage 1 1 0 00", "boot", "own", "title", "save 01020304", "own")
        self.assertEqual([l for l in out if l[0] != "R"], ["T 0"] + self.FRESH + ["F 11432 defa1701", "write 0 = 0",
                                                                               "F 11432 01020304"])
        self.assertEqual([l for l in out if l[0] == "R"], ["R 4 new", "R 4"])
        out = self.run_("stage 1 0 0 00", "boot", "title", "save 01020304", "own")
        self.assertEqual(out, ["T 0"] + self.FRESH + ["write 0 = 0", "F 0 00000000"])

    def test_a_host_whose_file_was_not_shared_keeps_it(self):
        """No save came with the session but the host has a file (a broken one, or it was lost on the way): neither the
        boot's fresh one nor a later write goes over it."""
        out = self.run_("file " + self.FULL, "stage 1 1 0 00", "boot", "title", "save 01020304", "own")
        self.assertEqual([l for l in out if l[0] != "R"], ["T 0"] + self.FRESH + ["write 0 = 0", "F 11432 a1b2c3d4"])
        self.assertEqual([l for l in out if l[0] == "R"], ["R 4 new"])

    def test_a_save_of_another_size_is_never_written_back(self):
        for n, boot in ((4, self.READS), (mkvf2.SAVE_MAX + 1, self.FRESH), (0xFFFF, self.FRESH)):
            for own in "10":
                out = self.run_("file " + self.FULL, "stage 1 %s %d a1b2c3d4" % (own, n), "boot", "title",
                                "save 01020304", "own")
                self.assertEqual(out, ["T 0"] + boot + ["write 0 = 0", "F 11432 a1b2c3d4"], (n, own))

    def test_once_the_session_ends_a_guest_still_writes_nowhere(self):
        """The image in RAM is the host's until the reset: a guest's own file is not replaced with it."""
        for own, file in (("1", "01020304"), ("0", "0a0b0c0d")):
            out = self.run_("file 11432 0a0b0c0d", "stage 1 %s %s" % (own, self.FULL), "boot", "title", "end",
                            "save 01020304", "own")
            self.assertEqual(out[-1], "F 11432 " + file, own)

    def test_every_console_gets_the_same_answers(self):
        """Host or guest, with whatever each has in its own backup RAM, through the boot, the title and the end."""
        for save in (self.FULL, "0 00", "4 a1b2c3d4", "%d a1b2c3d4" % (mkvf2.SAVE_MAX + 1)):
            seen = set()
            for own in "10":
                for mine in ([], ["file 11432 0a0b0c0d"], ["file 11432 0a0b0c0d", "cart 11432 0e0f"]):
                    seen.add(tuple(self.run_("quiet", *mine, "stage 1 %s %s" % (own, save), "setdate", "boot", "title",
                                             "save 01020304", "read VFIGHTER_ON game", "save 05060708", "stat", "setdate",
                                             "end", "save 01020304", "stat")))
            self.assertEqual(len(seen), 1, seen)

    def test_a_session_keeps_only_the_online_save(self):
        out = self.run_("stage 1 1 0 00", "write VF2_VWM__GZ 0a0b", "read VF2_VWM__GZ probe", "write VFIGHTER_OM 01",
                        "write VFIGHTER_ON 0102", "dump")
        self.assertEqual([l for l in out if l[0] in "=R"], ["= 4", "= 5", "= 4", "R 4 new", "= 0"])
        self.assertEqual(out[-1], "S 2 0 VFIGHTER_ON 1 01020000")

    def test_with_no_session_or_no_stage_the_save_is_the_consoles_own(self):
        self.assertEqual(self.run_("stage 0 1 " + self.FULL, "dump"), ["T 1", "S -1 0  0 00000000"])
        out = self.run_("file 11432 0a0b0c0d", "stage 0 0 0 00", "quiet", "boot", "save 01020304", "own")
        self.assertEqual(out[-3:], ["boots, plays 0a0b0c0d", "write 0 = 0", "F 11432 01020304"])
        out = self.run_("stage 0 0 0 00", "write VFIGHTER2_X 0a", "stat", "getdate")
        self.assertEqual(out[1:], ["R 4", "= 4", "R 3", "= 0", "R 9", "= 119"])

    def test_date_conversion_is_the_consoles_own(self):
        self.assertEqual(self.run_("stage 1 0 0 00", "getdate"), ["T 0", "R 9", "= 119"])

    def test_with_no_save_the_sessions_date_is_not_a_consoles_leftover(self):
        """The switchboard writes 8 bytes of the block for no save; the rest is what each console's RAM held."""
        self.assertEqual(self.run_("stage 1 1 0 00", "setdate"), ["T 0", "= 0"])

    def test_the_boots_second_bup_init_keeps_the_sessions_table(self):
        """BUP_Init runs again between the boot's two Reads, and with every later write."""
        body = SRC.split("static void hook_bup_init(")[1].split("\n}\n")[0]
        self.assertIn("LS_SAVE_ON()", body)
        self.assertNotIn("S.seats", SAVE_H)


@unittest.skipUnless(cases.LIB, "no host cc")
class Hits(cases.WholeHits, unittest.TestCase):
    EDITS = mkvf2.EDITS
    ROWS, RADII, COLUMNS, RESULT, MERGE = 0x060E00F8, 0x06098278, 0x060E00A0, 0x06025248, (0x06026BFC, 0x06026C02)
    CALL, LOOP = (0x06025882, 0x06025888), 0x060046FA

    def test_the_slaves_place_is_read_past_the_cache(self):
        self.assertTrue(mkvf2.EDITS[1][2].endswith("%08X" % (cases.NEXT_JOB - 4 + 0x20000000)))

    def test_the_first_pass_ends_when_the_slave_has_done_every_job(self):
        c, done = self.cpu(cases.OURS), []
        c.put(self.CALL[0], bytes.fromhex("D011 400B 0009"))

        def half(c):
            c.set_word(cases.NEXT_JOB, cases.LIST + 12)
            done.append(c.s.pr)

        def run(*stops):
            c.traps = {0x06026B0C: half, **{s: None for s in stops}}
            c.run()
            return c.s.pc
        c.set_word(cases.NEXT_JOB - 4, cases.LIST)
        c.s.pc = self.CALL[0]
        for _ in range(3):
            self.assertEqual((run(self.LOOP, self.CALL[1]), run(self.LOOP + 4, self.CALL[1])), (self.LOOP, self.LOOP + 4))
        c.set_word(cases.NEXT_JOB - 4, cases.LIST + 12)
        self.assertEqual((run(self.CALL[1]), len(done), c.s.r[15]), (self.CALL[1], 1, cases.STACK))


@unittest.skipUnless(cases.LIB, "no host cc")
@unittest.skipUnless(CUE or os.environ.get("VF2_GAME"), "needs VF2_CUE or VF2_GAME")
class HitsOfTheDisc(cases.TwoSh2s, unittest.TestCase):
    EDITS, BASE, SEEDS = mkvf2.EDITS, mkvf2.GAME_BASE, 150
    ROWS, COLUMNS, RADII, RESULTS = Hits.ROWS, Hits.COLUMNS, (0x06027260,), (0x06025248, 0x0602524C, 0x0602526C)
    SECOND_PASS, WAIT, IN_OR = 0x06026BBC, 0x06026BD8, 0x06026E46
    STATE = ((0x060E01A8, 0x060E05C8, 0x5000), (0x060E0150, 0x060E01A8, None), (0x060642A8, 0x060642B0, 0),
             (0x06025258, 0x06025260, 0))
    FIRST, MODE = Hits.CALL + (Hits.LOOP,), 0x06064294

    @classmethod
    def setUpClass(cls):
        if CUE:
            cls.GAME = disc_file(mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(Path(CUE))[0]), "AAAVF2.BIN")
        else:
            cls.GAME = Path(os.environ["VF2_GAME"]).read_bytes()


@unittest.skipUnless(cases.LIB, "no host cc")
class Apart(cases.Code, unittest.TestCase):
    """Each step reads the other fighter in a copy from before both."""

    EDITS = mkvf2.EDITS
    P1, P2, OF_1, OF_2 = 0x06062088, 0x06063188, mkvf2.OF_1, mkvf2.OF_2
    DONE, POINTER = 0x060FFFE2, 0xFD8
    # What an instruction of the two steps reads of the other fighter (from the code, and from fights run on two host SH-2s).
    READS = (0, 4, 0xC, 0x10, 0x14, 0x1A, 0x11C, 0x124, 0x12C, 0x12E, 0x135, 0x178, 0x17C, 0x180, 0x190, 0x194, 0x198, 0x620,
             0x636, 0x638, 0x6EC, 0x6EE, 0x70C, 0x70D, 0x70E, 0x731)

    def at(self, literal):
        return int(next(e[2] for e in self.EDITS if e[0] == literal), 16)

    def fighters(self, move=0x29, flags=0x80, seed=1):
        c, rng = self.cpu(cases.OURS), random.Random(seed)
        for p in (self.P1, self.P2):
            c.put(p, bytes(rng.randrange(256) for _ in range(0x1100)))
        c.put(self.P1 + 0x12C, move.to_bytes(2, "big") + (7).to_bytes(2, "big"))
        c.set_word(self.P1, flags)
        c.s.r[12], c.s.r[13], c.s.pr = self.P1, self.P2, cases.sh2cpu.RETURN
        return c

    def call(self, c, routine, traps):
        c.traps, c.s.pc = traps, routine
        c.run()

    def copied(self, literal, **fighter):
        c = self.fighters(**fighter)

        def before(c):                                  # the game's work before the steps: seen by the copies
            self.assertEqual((c.s.r[12], c.s.r[13]), (self.P1, self.P2))
            c.set_word(self.P2 + 0x124, 0x12345678)
        c.set_word(mkvf2.IS_SET_UP, 1)
        self.call(c, self.at(literal), {0x060083E0: before})
        self.assertEqual((c.s.pc, c.s.r[12], c.s.r[13], c.s.r[15]), (cases.sh2cpu.RETURN, self.P1, self.OF_2, cases.STACK))
        return c

    def test_the_copies_hold_all_that_a_step_reads_of_the_other(self):
        for literal in (0x06008210, 0x06007DF4):        # a step's, and a round's first
            c = self.copied(literal)
            for off in self.READS:
                a, n = off & ~3, 4
                self.assertEqual(c.get(self.OF_2 + a, n), c.get(self.P2 + a, n), hex(off))
                if a != 0x12C:
                    self.assertEqual(c.get(self.OF_1 + a, n), c.get(self.P1 + a, n), hex(off))
            self.assertEqual(c.word(self.OF_2 + 0x124), 0x12345678)
            self.assertEqual((c.word(self.P1 + self.POINTER), c.word(self.P2 + self.POINTER)), (self.OF_2, self.OF_1))

    def test_player_2_sees_player_1s_frame_number_counted_as_his_step_counts_it(self):
        for move, flags, frame in ((0x29, 0x80, 8), (0x29, 0xFFFFFF7F, 7), (0, 0x80, 7)):
            c = self.copied(0x06008210, move=move, flags=flags)
            self.assertEqual(c.word(self.OF_1 + 0x12C), move << 16 | frame)
            self.assertEqual(c.word(self.P1 + 0x12C), move << 16 | 7)

    def test_the_slaves_player_1_is_the_copy(self):
        self.assertEqual(self.at(0x06008250), self.OF_1)

    def test_the_copies_and_the_routines_lie_in_the_heap_apart(self):
        end = mkvf2.APART_AT + len(bytes.fromhex(self.EDITS[-1][2]))
        self.assertLess(0x06066B04 + 0xC00, mkvf2.REPLAY_AT)                # room for the windows' own
        self.assertLessEqual(mkvf2.REPLAY_AT + len(bytes.fromhex(self.EDITS[-2][2])), mkvf2.APART_AT)
        self.assertLessEqual(end, self.OF_1)
        self.assertLessEqual(self.OF_1 + 0x740, self.OF_2)
        self.assertLessEqual(self.OF_2 + 0x740, mkvf2.IS_SET_UP - 0x20000000)
        self.assertLess(mkvf2.IS_SET_UP - 0x20000000 + 4, 0x06068B04)

    def test_player_1s_step_waits_for_player_2s_then_puts_the_pointers_back(self):
        for literal in (0x06008220, 0x06007DF8):
            c, ran = self.fighters(), []
            c.s.r[13] = self.OF_2
            wait = mkvf2.assemble(mkvf2.APART_AT, mkvf2.APART)[1]["done"]
            c.put(self.DONE, b"\0")
            c.set_word(self.P1 + self.POINTER, self.OF_2)
            self.call(c, self.at(literal), {0x06008260: lambda c: ran.append((c.s.r[12], c.s.r[13])), wait: None})
            self.assertEqual((c.s.pc, ran), (wait, [(self.P1, self.OF_2)]))
            for _ in range(3):
                self.call(c, wait, {wait + 2: None})
                self.call(c, wait + 2, {wait: None, cases.sh2cpu.RETURN: None})
                self.assertEqual((c.s.pc, c.word(self.P1 + self.POINTER)), (wait, self.OF_2))
            c.put(self.DONE, b"\1")
            self.call(c, wait, {})
            self.assertEqual((c.s.pc, c.s.r[15]), (cases.sh2cpu.RETURN, cases.STACK))
            self.assertEqual((c.word(self.P1 + self.POINTER), c.word(self.P2 + self.POINTER)), (self.P2, self.P1))

    def test_in_a_replay_the_pose_turns_to_the_copy_and_the_pointer_comes_back(self):
        for p, other, copy in ((self.P1, self.P2, self.OF_2), (self.P2, self.P1, self.OF_1)):
            c, seen = self.fighters(), []
            c.s.r[12] = c.s.r[14] = p
            c.set_word(p + self.POINTER, other)
            self.call(c, self.at(0x06024714), {0x060115E0: lambda c: seen.append((c.s.r[14], c.word(p + self.POINTER)))})
            self.assertEqual((seen, c.word(p + self.POINTER)), ([(p, copy)], other))
            self.assertEqual((c.s.pc, c.s.r[12], c.s.r[15]), (cases.sh2cpu.RETURN, p, cases.STACK))

    def test_after_a_replays_step_the_copies_hold_what_the_next_pose_reads(self):
        c, ran = self.fighters(), []
        before = {of: c.get(of, 0x740) for of in (self.OF_1, self.OF_2)}
        self.call(c, self.at(0x060244C4), {0x06024758: lambda c: ran.append(c.get(self.OF_1, 0x740) == before[self.OF_1])})
        self.assertEqual((ran, c.s.pc, c.s.r[15]), ([True], cases.sh2cpu.RETURN, cases.STACK))
        for p, of in ((self.P1, self.OF_1), (self.P2, self.OF_2)):
            self.assertEqual(c.get(of + 0x12C, 0x70), c.get(p + 0x12C, 0x70))
            self.assertEqual((c.get(of, 0x12C), c.get(of + 0x19C, 0x5A4)), (before[of][:0x12C], before[of][0x19C:]))

    def test_a_rounds_first_step_waits_until_player_2_is_set_up(self):
        c, order = self.fighters(), []
        wait = mkvf2.assemble(mkvf2.APART_AT, mkvf2.APART)[1]["wait"]
        self.call(c, self.at(0x06007DF4), {0x060083E0: lambda c: order.append("before"), wait: None})
        self.call(c, wait, {wait + 2: None})
        self.call(c, wait + 2, {wait: None, 0x060083E0: lambda c: order.append("before")})
        self.assertEqual((c.s.pc, order), (wait, []))
        slave = self.cpu(cases.OURS)
        slave.s.pr = cases.sh2cpu.RETURN
        slave.set_word(mkvf2.IS_SET_UP, 5)
        self.call(slave, self.at(0x06007E24), {0x06007E2C: lambda c: order.append(c.word(mkvf2.IS_SET_UP))})
        self.assertEqual((order, slave.word(mkvf2.IS_SET_UP)), ([0], 1))
        c.set_word(mkvf2.IS_SET_UP, 1)
        self.call(c, wait, {0x060083E0: lambda c: order.append("before")})
        self.assertEqual((c.s.pc, order, c.word(mkvf2.IS_SET_UP)), (cases.sh2cpu.RETURN, [0, "before"], 0))


@unittest.skipUnless(cases.LIB, "no host cc")
class Kept(apart_cases.Kept, unittest.TestCase):
    """The start-up resets the text windows' heap (0x06006878) but writes nothing into it."""

    EDITS, HEAP, WINDOWS, HEAP_TOP = mkvf2.EDITS, (0x06066B04, 0x06068B04), 0xC00, 0x06066AFC
    START_UP = {0x06006878: "D003 D104 2102 E000 D103 2102 000B 0009 0606 6B04 0606 6AFC 0606 6B00"}


class StateCheck(unittest.TestCase):
    """The state check covers both fighters in a fight: a split there showed in no check before."""

    def test_it_takes_both_fighters_in_a_fight_only_and_past_the_cache(self):
        body = SRC.split("static unsigned long ls_hash(void)\n{")[1].split("\n}\n")[0]
        self.assertIn("    if (MODE == FIGHT_MODE)\n        v += FIGHTER(FIGHTER_1) + 3 * FIGHTER(FIGHTER_2);\n", body)
        self.assertEqual([define("FIGHTER_1"), define("FIGHTER_2")], [p + 0x20000000 for p in (Apart.P1, Apart.P2)])


class Checks(cases.Checks, unittest.TestCase):
    EDITS, BASE = mkvf2.EDITS, mkvf2.GAME_BASE


@unittest.skipUnless((HERE / "build" / "hook.sym").exists(), "needs ./build.sh")
class Layout(unittest.TestCase):
    """The release build's regions against what the game and the switchboard use."""

    def setUp(self):
        self.sym = mkvf2.symbols(HERE / "build" / "hook.sym")

    def test_a_reset_returns_through_aethers_guard(self):
        """A+B+C+Start's leave (the helper's RESET) takes Aether's quick return, keeping the call, not SYSRES."""
        self.assertNotIn("#define LS_NO_GUARD", SRC)
        lst = (HERE / "build" / "hook.lst").read_text().split("<_ls_sysres>:")[1].split("\n\n")[0]
        self.assertIn("jmp", lst)

    def test_the_hook_sits_in_the_ip_tail_below_the_mailbox(self):
        self.assertEqual(self.sym["_hook_pad"], mkvf2.HOOK_BASE)
        self.assertLessEqual(self.sym["_hook_end"], mkvf2.MAILBOX)

    def test_bss_clears_the_fake_records_and_aethers_stub(self):
        per, port2 = define("FAKE_PER"), define("PORT2")
        self.assertGreaterEqual(per, 0x06002100)                              # past the IP header GFS reads
        self.assertGreaterEqual(self.sym["_bss_start"], per + port2 + 6)
        self.assertLessEqual(self.sym["_bss_end"], 0x06002800)
        self.assertEqual(self.sym["_save_head"] % 4, 0)                       # lssave.h reads its date as a long


    def test_the_built_random_routine_reaches_the_slaves_state_past_the_cache(self):
        hook = (HERE / "build" / "hook.bin").read_bytes()
        self.assertEqual(self.sym["_vf2_rand"] % 2, 0)
        self.assertGreaterEqual(self.sym["_vf2_slave_rng"], self.sym["_bss_start"])
        self.assertLess(self.sym["_vf2_slave_rng"], self.sym["_bss_end"])
        self.assertEqual(self.sym["_vf2_slave_rng"] % 4, 0)
        at = self.sym["_vf2_rand"] - mkvf2.HOOK_BASE
        self.assertEqual(hook[at:at + 8], bytes.fromhex("e0e0600240284000"))   # BCR1 as the BIOS reads it: T = slave
        self.assertGreaterEqual(hook.count(struct.pack(">I", self.sym["_vf2_slave_rng"] | 0x20000000)), 2)  # routine, C
        self.assertEqual(hook.count(struct.pack(">I", self.sym["_vf2_slave_rng"])), 0)


@unittest.skipUnless(CUE, "needs VF2_CUE")
class Disc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="vf2-test-")
        cls.src = mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(Path(CUE))[0])
        cls.game = disc_file(cls.src, "AAAVF2.BIN")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def build(self, *extra):
        out = Path(tempfile.mkdtemp(dir=self.tmp))
        for f in mkdisc.parse_cue(Path(CUE))[1:]:
            (out / f).touch()                   # the audio tracks: mkvf2.py links them, these tests never read them
        subprocess.run(["/usr/bin/python3", "-I", str(HERE / "mkvf2.py"), CUE, str(out), "--hook",
                        str(HERE / "build" / "hook.bin")] + list(extra), check=True, stdout=subprocess.DEVNULL)
        return mkdisc.Track(out / "SBVF2 (Track 01).bin")

    def test_the_source_holds_every_stock_value_the_session_restores(self):
        self.assertEqual(mkvf2.stock_words(self.game), [])
        g = lambda a: int.from_bytes(self.game[a - mkvf2.GAME_BASE:a - mkvf2.GAME_BASE + 2], "big")  # noqa: E731
        self.assertEqual(g(0x060043CA), 0x4F26)                               # lds.l @r15+,pr: the check's exit
        self.assertEqual(g(0x0604D2C8 + 2), 0x0009)                           # the bsr's own delay slot
        name = mkvf2.SAVE_NAME_AT - mkvf2.GAME_BASE
        self.assertEqual(self.game[name:name + 12], mkvf2.RETAIL_SAVE + b"\0")
        rand = RNG_NEXT - mkvf2.GAME_BASE
        self.assertEqual(self.game[rand:rand + 30].hex(), STOCK_RAND_HEX)      # slRandom, as STOCK_RAND writes it
        lit = lambda at: int.from_bytes(self.game[at - mkvf2.GAME_BASE:at - mkvf2.GAME_BASE + 4], "big")  # noqa: E731
        self.assertEqual((lit(0x0604D560), lit(0x0604D55C)), (MUL, INC))
        # the multiplier literal has that one reader: no other mov.l @(disp,pc) in its reach names it
        users = [a_ for a_ in range(0x0604D560 - 1020, 0x0604D560, 2)
                 if self.game[a_ - mkvf2.GAME_BASE] >> 4 == 0xD
                 and (a_ + 4 & ~3) + 4 * self.game[a_ - mkvf2.GAME_BASE + 1] == 0x0604D560]
        self.assertEqual(users, [RNG_NEXT])

    def check_game(self, t):
        sym = mkvf2.symbols(HERE / "build" / "hook.sym")
        game = disc_file(t, "AAAVF2.BIN")
        changed = [i for i in range(len(game)) if game[i] != self.game[i]]
        for lit, old, name in mkvf2.LITS:
            off = lit - mkvf2.GAME_BASE
            self.assertEqual(int.from_bytes(game[off:off + 4], "big"), sym[name], hex(lit))
        name_at = mkvf2.SAVE_NAME_AT - mkvf2.GAME_BASE
        self.assertEqual(game[name_at:name_at + 12], b"VFIGHTER_ON\0")
        allowed = set(range(name_at, name_at + 11))
        for lit, _, _ in mkvf2.LITS:
            allowed |= set(range(lit - mkvf2.GAME_BASE, lit - mkvf2.GAME_BASE + 4))
        for at, _, new in mkvf2.EDITS:
            off, new = at - mkvf2.GAME_BASE, bytes.fromhex(new)
            self.assertEqual(game[off:off + len(new)], new, hex(at))
            allowed |= set(range(off, off + len(new)))
        self.assertTrue(set(changed) <= allowed)
        self.assertEqual(disc_file(t, "BACKUP.BIN"), disc_file(self.src, "BACKUP.BIN"))   # nothing to unlock

    def test_plain_boots_the_stock_ip_with_the_hook_in_its_tail(self):
        t = self.build("--plain")
        ip = b"".join(t.user(n) for n in range(4))
        self.assertEqual(int.from_bytes(ip[mkvf2.IP_JUMP_LIT:mkvf2.IP_JUMP_LIT + 4], "big"),
                         mkvf2.symbols(HERE / "build" / "hook.sym")["_hook_boot"])
        self.check_game(t)

    def test_the_online_layout_lists_our_boot_files_first_and_the_game_twice(self):
        t = self.build()
        pvd = t.user(16)
        root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
        names = [r[1] for r in mkdisc.records(t, *root) if r[1] not in (".", "..")]
        stock_pvd = self.src.user(16)
        sroot = struct.unpack("<I", stock_pvd[158:162])[0], struct.unpack("<I", stock_pvd[166:170])[0]
        stock = [r[1] for r in mkdisc.records(self.src, *sroot) if r[1] not in (".", "..")]
        self.assertEqual(names, ["0", "VF", "VF2IP.BIN", "AETHER", "AETHER.DSC"] + stock)   # our boot chain's tree
        self.assertLessEqual(len(names) + 2, mkvf2.GFS_DIR_MAX)              # the game's directory table
        vf = mkdisc.find(t, *root, "VF")
        self.assertEqual(vf[0], 3)                                            # the game directory's record (our launcher)
        self.assertEqual([r[1] for r in mkdisc.records(t, vf[2], vf[3]) if r[1] not in (".", "..")], stock)
        self.assertEqual(disc_file(t, "AAAVF2.BIN", "VF"), disc_file(t, "AAAVF2.BIN"))
        self.check_game(t)


if __name__ == "__main__":
    unittest.main()
