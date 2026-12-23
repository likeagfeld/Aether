#!/usr/bin/env python3
"""hook.c, fvsave.h and mkfv.py against each other and against the disc, on the host.

  /usr/bin/python3 -m unittest -v test_mkfv      (from patches/fighting-vipers; needs a host cc)
  FV_CUE="Fighting Vipers (USA) (6S).cue" /usr/bin/python3 -m unittest -v test_mkfv
FV_CUE adds the disc tests (mkfv.py --plain, and the online-disc layout);
the hook layout tests need ./build.sh. Neither writes to FV_CUE's folder."""

import os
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
import mkfv  # noqa: E402
import mkdisc  # noqa: E402
from mkonline import GAMES, MATCH_IDS  # noqa: E402

CUE = os.environ.get("FV_CUE")
SRC = (HERE / "hook.c").read_text()
SAVE_H = (HERE / "fvsave.h").read_text()


def define(name, src=SRC):
    return int(re.search(r"#define %s\s+\(?(?:\([^)]*\))?\(?(0x[0-9A-Fa-f]+)" % name, src).group(1), 16)


def table(name):
    body = re.search(r"%s\[[A-Z0-9_]*\] = \{(.*?)\};" % name, SRC, re.S).group(1)
    return [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", body)]


def patch_rows():
    body = re.search(r"patch_val\[2\]\[NPATCH\] = \{(.*?)\};", SRC, re.S).group(1)
    return [[int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", row)] for row in re.findall(r"\{([^}]*)\}", body)]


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
SHARED = 0x060FFC00 + 828          # slRandom's state, GBR+828
STOCK_RAND = """
_stock: mov.l stock_mul,r1
  mov.l @(828,gbr),r0
  sts macl,r3
  mul.l r1,r0
  mov.l stock_inc,r1
  sts macl,r0
  add r1,r0
  mov.l r0,@(828,gbr)
  swap.w r0,r1
  shlr16 r0
  lds r3,macl
  shll r1
  mov #0,r1
  rts
  addc r1,r0
stock_mul: .long 0x41C64E6D
stock_inc: .long 0x3039
"""                                # the disc's slRandom, 0x06057D04-0x06057D21 (Disc checks its bytes)
STOCK_RAND_HEX = "d172c6cf031a0017d16f001a301cc2cf61094029431a4100e100000b301e"


RNG_NEXT = int(re.search(r"#define RNG_NEXT .*\)(0x[0-9A-Fa-f]+)\)", SRC).group(1), 16)    # slRandom


def asm_block(label):
    """The text of hook.c's __asm__ block that defines `label`."""
    for body in re.findall(r"__asm__\((.*?)\);", SRC, re.S):
        text = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', body)).replace("\\n", "\n")
        if re.search(r"^%s:" % label, text, re.M):
            return text
    raise AssertionError("no __asm__ block defines %s" % label)


class Sh2:
    """Runs the few SH-2 instructions slRandom and hook.c's fv_rand use, from their assembly text, one at a time.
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


def function(name):
    return re.search(r"\n[a-z ]*\b%s\(void\)\n\{(.*?)\n\}" % name, SRC, re.S).group(1)


class Tables(unittest.TestCase):
    """hook.c's session patch against mkfv.py's list of stock values (which mkfv.py checks on the disc)."""

    def test_the_session_words_are_mkfvs_with_their_stock_values(self):
        at = table("patch_at")
        session, stock = patch_rows()
        self.assertEqual(list(zip(at, stock)), [tuple(w) for w in mkfv.SESSION_WORDS])
        self.assertEqual(len(session), len(at))

    def test_each_session_branch_goes_where_the_stock_one_did(self):
        session, stock = patch_rows()
        at = table("patch_at")
        title = at.index(0x06029112)
        self.assertEqual(bra_target(at[title], session[title]), bra_target(at[title], stock[title]))
        self.assertEqual(bra_target(0x060228F0, session[at.index(0x060228F0)]), 0x06022970)  # the "no reset" return
        self.assertEqual(session[at.index(0x060228F2)], 0xE000)     # its delay slot: mov #0,r0
        self.assertEqual((session[at.index(0x0603109C)], session[at.index(0x0603109E)]), (0x000B, 0x0009))  # rts; nop

    def test_the_session_literals_are_mkfvs(self):
        lits = dict(mkfv.SESSION_LITS)
        vl, pl = table("vlit"), table("plit")
        self.assertEqual(len(set(vl)), len(vl))
        self.assertEqual(sorted(a for a, v in lits.items() if v == define("VBLANKS")), sorted(vl))
        self.assertEqual(sorted(a for a, v in lits.items() if v == define("SGL_PER_VAR")), sorted(pl))
        self.assertEqual(sorted(a for a, v in lits.items() if v == define("EDSR_VAR")),
                         sorted((define("EDSR_STORE"), define("EDSR_GET"))))
        self.assertEqual(len(lits), len(mkfv.SESSION_LITS))

    def test_stock_words_flags_a_wrong_disc(self):
        game = bytearray(0x00060000)
        sele = bytearray(0x7000)
        words = mkfv.SESSION_WORDS + mkfv.BOOT_WORDS
        for at, v in words + mkfv.SESSION_LITS + mkfv.BOOT_LITS:
            blob, base = (sele, mkfv.SELEPROG_BASE) if at < mkfv.GAME_BASE else (game, mkfv.GAME_BASE)
            n = 2 if (at, v) in words else 4
            blob[at - base:at - base + n] = v.to_bytes(n, "big")
        self.assertEqual(mkfv.stock_words(game, sele), [])
        sele[0x05C79888 - mkfv.SELEPROG_BASE] ^= 1
        game[0x06057C38 - mkfv.GAME_BASE + 1] ^= 1
        self.assertEqual(mkfv.stock_words(game, sele), [0x06057C38, 0x05C79888])
        for at, _ in mkfv.BOOT_WORDS + mkfv.BOOT_LITS:
            bad = bytearray(game)
            bad[at - mkfv.GAME_BASE + 1] ^= 1
            self.assertIn(at, mkfv.stock_words(bad, sele))

    def test_the_random_split_is_mkfvs_with_its_stock_values(self):
        """slRandom's second instruction becomes jmp @r1 and its multiplier literal fv_rand: r1 holds that literal
        at the jump, and the stock third instruction (sts macl,r3) is the jump's delay slot."""
        entry = RNG_NEXT
        self.assertEqual(mkfv.BOOT_WORDS, ((define("RAND_JMP"), 0xC6CF),))        # mov.l @(828,gbr),r0
        self.assertEqual(mkfv.BOOT_LITS, ((define("RAND_LIT"), MUL),))
        self.assertEqual(define("RAND_JMP"), entry + 2)
        self.assertEqual(define("RAND_JMP_WORD"), 0x412B)                          # jmp @r1
        stock = bytes.fromhex(STOCK_RAND_HEX)
        first = int.from_bytes(stock[0:2], "big")                                  # mov.l @(disp,pc),r1
        self.assertEqual(first >> 8, 0xD1)
        self.assertEqual((entry + 4 & ~3) + 4 * (first & 0xFF), define("RAND_LIT"))
        self.assertEqual(stock[2:6], bytes.fromhex("c6cf031a"))                    # the word replaced, sts macl,r3
        self.assertEqual(SHARED, define("RNG_STATE"))

    def test_the_random_split_is_set_at_a_sessions_boot_and_never_put_back(self):
        """The slave SH-2 keeps its own copy of the code it has run: the split goes in before the game starts the
        slave, only in a session, and no later patch touches it."""
        boot = function("hook_boot")
        session = boot[boot.index("if (S.seats) {"):boot.index("GAME_ENTRY();")]
        self.assertIn("rand_split();", session[:session.index("}")])
        split = function("rand_split")
        self.assertLess(split.index("lit(RAND_LIT, (unsigned long)fv_rand);"), split.index("*RAND_JMP = RAND_JMP_WORD;"))
        self.assertIn("SLAVE_RNG = 0;", split)
        self.assertEqual(SRC.count("rand_split()"), 1)                             # the boot's call, no other
        self.assertEqual(SRC.count("RAND_LIT"), 2)
        self.assertEqual(SRC.count("RAND_JMP"), 4)
        self.assertNotIn("RAND", re.search(r"static void patch\(int stock\)\n\{(.*?)\n\}", SRC, re.S).group(1))
        self.assertIn("SLAVE_RNG = ~G.seed;", function("hook_title_init"))
        # both SH-2s reach the slave's state past their caches
        self.assertRegex(SRC, r"#define SLAVE_RNG\s+\(\*\(volatile unsigned long \*\)"
                              r"\(\(unsigned long\)&fv_slave_rng \+ 0x20000000\)\)")


class Save(unittest.TestCase):
    """One name, address and size for the session's save, everywhere it is written down."""

    def test_the_save_is_named_staged_and_sized_alike(self):
        args = GAMES["SBFV"].args
        name, addr, size = args[args.index("--save") + 1].split(":")
        self.assertEqual(name.encode(), mkfv.SAVE_NAME)
        self.assertEqual(re.search(r'#define FV_SAVE_NAME "(\w+)"', SAVE_H).group(1).encode(), mkfv.SAVE_NAME)
        self.assertEqual(int(addr, 16), mkfv.SAVE_STAGE)
        self.assertEqual(int(addr, 16), define("SAVE_STAGE"))
        self.assertEqual(int(size, 16), mkfv.SAVE_MAX)
        self.assertEqual(int(size, 16), define("LS_SAVE_MAX"))
        self.assertEqual(int(args[args.index("--mailbox") + 1], 16), mkfv.MAILBOX + 4)
        self.assertLessEqual(len(mkfv.SAVE_NAME), len(mkfv.RETAIL_SAVE))

    def test_the_stage_and_the_session_copy_sit_where_nothing_else_is(self):
        end = 8 + 36 + mkfv.SAVE_MAX
        self.assertLessEqual(mkfv.SAVE_STAGE + end, 0x00300000)              # low RAM, zeroed after the move
        at = define("LS_SAVE_AT")
        self.assertGreaterEqual(at, 0x0609D7E4)                               # the game's bss ends here
        self.assertLessEqual(at + end, 0x060A4000)                            # its first buffer (the staff roll)

    def test_mkonline_pins_the_match_id(self):
        self.assertEqual(MATCH_IDS["SBFV"], "F9E61558")
        self.assertIsNone(GAMES["SBFV"].ref)
        self.assertTrue(GAMES["SBFV"].retail)


class FvSave(unittest.TestCase):
    """fvsave.h over lssave.h, built for the host and driven call by call."""

    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.tmp, "fvsave")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(HERE), "-o", cls.exe,
                               str(HERE / "fvsave_host.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_(self, *cmds):
        out = subprocess.run([self.exe], input="\n".join(cmds) + "\n", stdout=subprocess.PIPE,
                             universal_newlines=True, timeout=10, check=True).stdout.split("\n")
        return [l for l in out if l]

    def test_a_session_keeps_only_the_online_save(self):
        out = self.run_("session 1", "own 1", "none", "write FVIPER_ON 0102", "write FVIPER_RP1 0a0b0c",
                        "write FVIPER_ONX 01", "read FVIPER_RP1", "dump")
        self.assertEqual([l for l in out if l[0] in "=R"], ["R 4", "= 0", "= 4", "= 4", "= 5"])
        self.assertEqual(out[-1], "S 2 1 FVIPER_ON")

    def test_a_guest_refuses_a_replay_as_the_host_does(self):
        out = self.run_("session 1", "own 0", "none", "write FVIPER_SB2 0a", "dump")
        self.assertEqual(out, ["= 4", "S 0 0 "])

    def test_date_conversion_is_the_consoles_own_in_a_session_too(self):
        self.assertEqual(self.run_("session 1", "none", "getdate"), ["R 9", "= 119"])
        self.assertEqual(self.run_("session 0", "getdate"), ["R 9", "= 119"])

    def test_outside_a_session_every_call_is_the_consoles_own(self):
        out = self.run_("session 0", "write FVIPER_RP1 0a", "read FVIPER_MAST", "stat")
        self.assertEqual(out, ["R 4", "= 119", "R 5", "= 119", "R 3", "= 119"])


@unittest.skipUnless((HERE / "build" / "hook.sym").exists(), "needs ./build.sh")
class LeaveInLoads(unittest.TestCase):
    """A+B+C+Start during a load (no main-loop pass, so no step): the game's own vblank list calls hook_vbl in the
    play-time callback's place, every field, and lsnet's ls_leave_field watches this console's real record once the
    steps have stopped."""

    def body(self, name):
        return SRC.split("void %s(void)\n{" % name)[1].split("\n}\n")[0]

    def test_the_vblank_list_gets_hook_vbl_in_the_play_time_callbacks_place(self):
        self.assertIn((0x06022B90, 0x0603109C, "_hook_vbl"), mkfv.LITS)
        self.assertIn("#define PLAY_TIME  ((void (*)(void))0x0603109C)", SRC)
        self.assertIn((0x0603109C, 0xD10B), mkfv.SESSION_WORDS)     # still rts in a session: hook_vbl calls it

    def test_a_sessions_every_backup_ram_call_goes_through_the_hold(self):
        """The vblank can leave between steps, so never inside a backup RAM write: in a session the game's table is
        always bup_fake (with no shared save too: ls_bup passes each call on through ls_save_real, which holds the
        leave off; patches/common/tests/test_lssave.py LeaveHeldOff)."""
        self.assertIn("    hook_bup_tbl = S.seats || LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;", SRC)
        self.assertEqual(SRC.count("BIOS_BUP_TBL;"), 1)
        self.assertIn('_bup_fake: .long _bup_e1,_bup_e1,_bup_e2,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e8,_bup_e9,'
                      '_bup_e10\\n', SRC)
        self.assertLess(SRC.index('#include "lsnet.h"'), SRC.index('#include "lssave.h"'))

    def test_hook_vbl_watches_the_real_record_in_a_session_and_always_runs_the_play_time(self):
        v = self.body("hook_vbl")
        self.assertIn("    if (S.armed)\n        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n", v)
        self.assertTrue(v.rstrip().endswith("PLAY_TIME();"), v)
        self.assertNotIn("if", v.split("ls_leave_field")[1])       # the play time is not inside the session test
        pad = SRC.split("static unsigned short local_pad(void)\n{")[1].split("\n}\n")[0]
        self.assertIn("*r = SGL_PER;", pad)                         # SGL's own record, never the session's fake one
        self.assertNotIn("FAKE", pad)

    def test_the_step_counts_as_before_and_starts_the_quiet_fields_again(self):
        p = self.body("hook_pad")
        self.assertIn("    ls_leave_step((S.local & LS_LEAVE) == LS_LEAVE);\n    ls_next();", p)
        self.assertEqual(SRC.count("ls_leave_watch("), 0)
        self.assertEqual(SRC.count("ls_leave_step("), 1)
        self.assertEqual(SRC.count("ls_leave_field("), 1)

    def test_the_quiet_fields_are_longer_than_a_slow_frame_and_shorter_than_a_short_press(self):
        q = int(re.search(r"#define LS_LEAVE_QUIET\s+(\d+)", SRC).group(1))
        self.assertLess(SRC.index("#define LS_LEAVE_QUIET"), SRC.index('#include "lsnet.h"'))
        self.assertGreaterEqual(q, 16)          # a step every 13 fields was seen in Virtua Fighter 2 (the same loop)
        self.assertLessEqual(q + 2, 30)         # a half-second press wholly inside a load still has two watched fields

    def test_hook_vbl_touches_no_smpc_or_uart_register(self):
        lst = (HERE / "build" / "hook.lst").read_text().split("<_hook_vbl>:")[1].split("\n\n")[0]
        self.assertNotRegex(lst, r"(?i)\b(20100|25895|25825)[0-9a-f]{3}\b")
        self.assertIn("603109c", lst.lower())


@unittest.skipUnless((HERE / "build" / "hook.sym").exists(), "needs ./build.sh")
class Random(unittest.TestCase):
    """hook.c's fv_rand, run from its assembly text: slRandom for the master SH-2, the same generator on the slave's
    own state for the slave, so that neither loses the other's draws."""

    SLAVE = 0x26002300              # any address: the test's own symbol value for fv_slave_rng, cache-through

    def cpu(self, mem, slave, text=None, entry="_fv_rand"):
        c = Sh2(text or asm_block("_fv_rand"), entry, mem, slave, {"_fv_slave_rng": self.SLAVE - 0x20000000})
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
        starts. With fv_rand the master's three and the slave's three always land, each on its own state."""
        stock = set(self.interleaved(STOCK_RAND, "_stock", lead)[0] for lead in range(0, 40))
        self.assertGreater(len(stock), 1)                                          # the disc's own routine: it varies
        s3 = lcg(lcg(lcg(0x600D5EED)))
        v3 = lcg(lcg(lcg(0x0BADF00D)))
        for lead in range(0, 40):
            self.assertEqual(self.interleaved(None, "_fv_rand", lead), (s3, v3), lead)

    def test_the_literal_for_the_slaves_state_is_cache_through(self):
        text = asm_block("_fv_rand")
        self.assertRegex(text, r"\.long _fv_slave_rng \+ 0x20000000")
        self.assertEqual(len(re.findall(r"_fv_slave_rng", text)), 1)


class Layout(unittest.TestCase):
    """The release build's regions against what the game and the switchboard use."""

    def setUp(self):
        self.sym = mkfv.symbols(HERE / "build" / "hook.sym")

    def test_a_reset_returns_through_aethers_guard(self):
        """A+B+C+Start's leave (the helper's RESET) takes Aether's quick return, keeping the call, not SYSRES."""
        self.assertNotIn("#define LS_NO_GUARD", SRC)
        lst = (HERE / "build" / "hook.lst").read_text().split("<_ls_sysres>:")[1].split("\n\n")[0]
        self.assertIn("jmp", lst)

    def test_the_hook_sits_in_the_ip_tail_below_the_mailbox(self):
        self.assertEqual(self.sym["_hook_pad"], mkfv.HOOK_BASE)
        self.assertLessEqual(self.sym["_hook_end"], mkfv.MAILBOX)

    def test_bss_clears_the_fake_records_and_aethers_stub(self):
        per, port2 = define("FAKE_PER"), define("PORT2")
        self.assertGreaterEqual(per, 0x06002100)                              # past the IP header GFS reads
        self.assertGreaterEqual(self.sym["_bss_start"], per + port2 + 6)
        self.assertLessEqual(self.sym["_bss_end"], 0x06002800)

    def test_the_built_random_routine_reaches_the_slaves_state_past_the_cache(self):
        hook = (HERE / "build" / "hook.bin").read_bytes()
        self.assertEqual(self.sym["_fv_rand"] % 2, 0)
        self.assertGreaterEqual(self.sym["_fv_slave_rng"], self.sym["_bss_start"])
        self.assertLess(self.sym["_fv_slave_rng"], self.sym["_bss_end"])
        self.assertEqual(self.sym["_fv_slave_rng"] % 4, 0)
        at = self.sym["_fv_rand"] - mkfv.HOOK_BASE
        self.assertEqual(hook[at:at + 8], bytes.fromhex("e0e0600240284000"))   # BCR1 as the BIOS reads it: T = slave
        self.assertGreaterEqual(hook.count(struct.pack(">I", self.sym["_fv_slave_rng"] | 0x20000000)), 2)  # routine, C
        self.assertEqual(hook.count(struct.pack(">I", self.sym["_fv_slave_rng"])), 0)


@unittest.skipUnless(CUE, "needs FV_CUE")
class Disc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="fv-test-")
        cls.src = mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(Path(CUE))[0])
        cls.game, cls.sele = disc_file(cls.src, "AAFV.BIN"), disc_file(cls.src, "SELEPROG.BIN")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def build(self, *extra):
        out = Path(tempfile.mkdtemp(dir=self.tmp))
        for f in mkdisc.parse_cue(Path(CUE))[1:]:
            (out / f).touch()                   # the audio tracks: mkfv.py links them, these tests never read them
        subprocess.run(["/usr/bin/python3", "-I", str(HERE / "mkfv.py"), CUE, str(out), "--hook",
                        str(HERE / "build" / "hook.bin")] + list(extra), check=True, stdout=subprocess.DEVNULL)
        return mkdisc.Track(out / "SBFV (Track 01).bin")

    def test_the_source_holds_every_stock_value_the_session_restores(self):
        self.assertEqual(mkfv.stock_words(self.game, self.sele), [])
        g = lambda a: int.from_bytes(self.game[a - mkfv.GAME_BASE:a - mkfv.GAME_BASE + 2], "big")  # noqa: E731
        self.assertEqual(bra_target(0x06022938, g(0x06022938)), 0x06022970)  # the check's own "no reset" exit
        rand = RNG_NEXT - mkfv.GAME_BASE
        self.assertEqual(self.game[rand:rand + 30].hex(), STOCK_RAND_HEX)      # slRandom, as STOCK_RAND writes it
        lit = lambda at: int.from_bytes(self.game[at - mkfv.GAME_BASE:at - mkfv.GAME_BASE + 4], "big")  # noqa: E731
        self.assertEqual((lit(0x06057ED0), lit(0x06057ECC)), (MUL, INC))
        # the multiplier literal has that one reader: no other mov.l @(disp,pc) in its reach names it
        users = [a_ for a_ in range(0x06057ED0 - 1020, 0x06057ED0, 2)
                 if self.game[a_ - mkfv.GAME_BASE] >> 4 == 0xD
                 and (a_ + 4 & ~3) + 4 * self.game[a_ - mkfv.GAME_BASE + 1] == 0x06057ED0]
        self.assertEqual(users, [RNG_NEXT])

    def check_game(self, t):
        sym = mkfv.symbols(HERE / "build" / "hook.sym")
        game = disc_file(t, "AAFV.BIN")
        changed = [i for i in range(len(game)) if game[i] != self.game[i]]
        for lit, old, name in mkfv.LITS:
            off = lit - mkfv.GAME_BASE
            self.assertEqual(int.from_bytes(game[off:off + 4], "big"), sym[name], hex(lit))
        name_at = mkfv.SAVE_NAME_AT - mkfv.GAME_BASE
        self.assertEqual(game[name_at:name_at + 12], b"FVIPER_ON\0\0\0")
        allowed = set(range(name_at, name_at + 11))
        for lit, _, _ in mkfv.LITS:
            allowed |= set(range(lit - mkfv.GAME_BASE, lit - mkfv.GAME_BASE + 4))
        self.assertTrue(set(changed) <= allowed)
        bup = disc_file(t, "BACKUP.BIN")
        stock = disc_file(self.src, "BACKUP.BIN")
        self.assertEqual(bup[0x80:0x82], b"\x87\xff")                         # Mahler, bit 9, Kumachan, B.M.
        self.assertEqual(int.from_bytes(bup[0x48:0x4C], "big"), 200)
        self.assertEqual(int.from_bytes(bup[0xAF0:0xAF2], "big"), 300)
        self.assertEqual(sum(a != b for a, b in zip(bup, stock)), 4)          # 00FF->87FF, 00->C8, 0000->012C
        self.assertEqual(disc_file(t, "SELEPROG.BIN"), self.sele)             # patched in RAM only, in a session

    def test_plain_boots_the_stock_ip_with_the_hook_in_its_tail(self):
        t = self.build("--plain")
        ip = b"".join(t.user(n) for n in range(4))
        self.assertEqual(int.from_bytes(ip[mkfv.IP_JUMP_LIT:mkfv.IP_JUMP_LIT + 4], "big"),
                         mkfv.symbols(HERE / "build" / "hook.sym")["_hook_boot"])
        self.check_game(t)

    def test_the_online_layout_lists_our_boot_files_first_and_the_game_twice(self):
        t = self.build()
        pvd = t.user(16)
        root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
        names = [r[1] for r in mkdisc.records(t, *root) if r[1] not in (".", "..")]
        stock_pvd = self.src.user(16)
        sroot = struct.unpack("<I", stock_pvd[158:162])[0], struct.unpack("<I", stock_pvd[166:170])[0]
        stock = [r[1] for r in mkdisc.records(self.src, *sroot) if r[1] not in (".", "..")]
        self.assertEqual(names, ["0", "FV", "FVIP.BIN", "AETHER", "AETHER.DSC"] + stock)   # our boot chain's tree
        self.assertLessEqual(len(names) + 2, 256)                             # the game's GFS_Init table
        fv = mkdisc.find(t, *root, "FV")
        self.assertEqual([r[1] for r in mkdisc.records(t, fv[2], fv[3]) if r[1] not in (".", "..")], stock)
        self.assertEqual(disc_file(t, "AAFV.BIN", "FV"), disc_file(t, "AAFV.BIN"))
        self.check_game(t)


if __name__ == "__main__":
    unittest.main()
