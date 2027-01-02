#!/usr/bin/env python3
"""The hook's rules (host_test.c vs the helper's encoders), its source rules, mkker4.py and the built disc.

  /usr/bin/python3 -m unittest -v test_k4p        (from patches/keriotosse; needs a host cc)
  KER4_CUE="Keriotosse! (Japan).cue" KER4_DISC="OUT/AetherOnlineGames/Keriotosse (Aether)/Keriotosse (Aether).cue" /usr/bin/python3 -m unittest -v test_k4p    (+ disc)
  /usr/bin/python3 prove_fail.py                   (every mutation must fail its case)
"""

import hashlib
import importlib.util
import json
import os
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("KER4_REPO") or HERE.parent.parent)
_spec = importlib.util.spec_from_file_location("sbhelper", str(REPO / "helper" / "sbhelper.py"))
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)

W = 2
SRC = {"host_test.c": HERE, "ker4_logic.h": HERE, "ker4_movie.h": HERE, "lsnet.h": REPO / "patches" / "common",
       "cdboot.h": REPO / "patches" / "common", "cdfail.h": REPO / "patches" / "common"}


def h(b):
    return bytes(b).hex()


def up(pad, leave, info=None, lead=True):
    """An expectation: the bytes are one up packet of this pad, LEAD 0x80 exactly when leaving (no LEAD byte before the
    rate), as the helper's LsUpParser reads them."""
    def ok(got):
        if not got or got == "-":
            return False
        p = sb.LsUpParser(W).feed(bytes.fromhex(got))
        if len(p) != 1 or p[0][1] != pad or (info is not None and p[0][2] != info):
            return False
        if not lead:
            return p[0][3] is None
        return p[0][3] is not None and bool(p[0][3] & sb.LS_LEAD_LEAVE) == leave and p[0][3] & sb.LS_LEAD_RESET
    ok.what = "pad %04x leave %d" % (pad, leave)
    return ok


def case_seats():
    out = [("seats %x" % sb.ls_start_seed(n, 2), str(n)) for n in (1, 2, 3, 4)]
    out += [("seats %x" % sb.ls_start_seed(5, 2), "0"), ("seats %x" % sb.ls_start_seed(4, 1), "0"),
            ("seats %x" % (0x12340402), "0"), ("seats 0", "0")]
    return out


def case_local():
    return [("local ff 0 ff 0", "0000"), ("local ff ffff 02 7fff", "8000"), ("local 02 fffe 02 0000", "0000"),
            ("local e0 0000 15 fbff", "0400")]


def case_padmap():
    """Console k's pad is seat k and player k; an absent seat at run 0 and seats past the session have no buttons."""
    A = "%x" % sb.LS_ABSENT[2]
    return [("present 4 0 8000 4000 2000 1000 0", "f"),
            ("buttons f 8000 4000 2000 1000", "8000 4000 2000 1000"),
            ("present 4 0 8000 %s 2000 1000 0" % A, "d"),
            ("present 4 1 8000 4000 2000 1000 d", "d"),          # later runs keep the run-0 mask
            ("buttons d 8000 4000 2000 1000", "8000 0000 2000 1000"),
            ("present 2 0 0400 0800 0 0 0", "3"),
            ("buttons 3 0400 0800 0100 0200", "0400 0800 0000 0000"),
            ("buttons f ffff 0 0 0", "0000 0000 0000 0000"),     # a sync mark is no buttons
            ("buttons f 0 0807 0 0", "0000 0800 0000 0000")]     # bits below L are never a button


def case_steppad():
    """A step's pad: every press since the last step, but never A+B+C+Start unless one field held all four."""
    return [("init 4", "4"), ("step 0800 0700", "0000 0"), ("step 0c00 8300", "8000 0"), ("step 0f08 0", "0008 0"),
            ("step 0400 0300", "0700 0"), ("step 0 0f00", "0f00 1"), ("step 0800 0700", "0f00 1"),
            ("step 0 0", "0000 1")]


def case_leave():
    """Through k4_field/k4_step_pad and lsnet's ls_offer, read back with the helper's parser: all four in one field go
    up without Start, presses in different fields never as all four, and no pad is a leave by itself (LEAD 0x80 is
    ls_leave_watch's)."""
    rows, out = [sb.ls_row([0] * 4, W)], [("init 4", "4"), ("rx " + h(sb.ls_rate(0, 1)), "ok")]

    def step(acc, pad, sent, leave):
        f = len(rows) - 1
        rows.append(sb.ls_row([sent, 0, 0, 0], W))
        out.append(("rx " + h(sb.ls_down(f, rows[-2], rows[-1], W)), "ok"))
        out.append(("send %x %x" % (acc, pad), up(sent, leave)))

    step(0, 0x0800, 0x0800, False)
    step(0x0C00, 0x0300, 0, False)              # the four over two fields: no leave, the four never go up
    step(0, 0x0708, 0x0708, False)              # three of them
    step(0x0F08, 0, 0x0008, False)
    out += [("field 0 0700", "0700 0"), ("field 0700 0800", "0f00 0")]
    step(0, 0x8F08, 0x8708, False)              # one field with all four
    step(0, 0, 0, False)
    out.append(("keepalive 30", up(0, False, info=0)))
    out += [("init 2", "2"), ("send 0 0f00", up(0x0700, False, lead=False))]       # before the rate: no LEAD byte
    return out


def helper_quiet(info):
    """What the helper's LsFeed makes of a keepalive with this info for the run it last had (the hook's run before a
    load went unsent): (go-backs, waits measured, input delay asked)."""
    t = [0.0]
    f = sb.LsFeed(0, 4, 4, clock=lambda: t[0], width=W)
    for r in range(11):
        t[0] = r / 60.0
        f.feed(sb.ls_up(r, 0x0400, sb.LS_VALID, W, v2=True))
    f.sent_at.update((r, r / 60.0) for r in range(16))
    f.sent, f.trips.rtt, f.trips.t, f.fps = 16, 0.05, t[0], 60.0
    need = f.trips.need
    for k in range(4):
        t[0] = 0.7 + 0.5 * k
        f.feed(sb.ls_up(10, 0, info, W, v2=True))
    t[0] = 2.3
    f.feed(sb.ls_up(12, 0x0400, sb.LS_VALID, W, v2=True))
    return f.naks, f.trips.waits, f.trips.need - need


def keepalive_ok(got):
    """An old run with pad 0 and no leave, which the helper takes as a keepalive only: no go-back, no wait, no delay."""
    if not got or got == "-":
        return False
    p = sb.LsUpParser(W).feed(bytes.fromhex(got))
    return len(p) == 1 and p[0][1] == 0 and not (p[0][3] or 0) & sb.LS_LEAD_LEAVE and helper_quiet(p[0][2]) == (0, 0, 0)


keepalive_ok.what = "a keepalive the helper ignores"


def case_keepalive():
    """The VBL's keepalive after 30 quiet fields (v2): run - 2, pad 0. Its info is 0: with LS_STALL the helper, when that
    run is the last it had, takes it as a wait, goes back and measures the load as a round trip (input delay)."""
    rows, out = [sb.ls_row([0] * 4, W)], [("init 4", "4"), ("rx " + h(sb.ls_span(0, 0)), "ok")]
    for f in range(3):                          # v2: run 0 goes up, runs 1 and 2 (unchanged, bundle in) do not
        rows.append(sb.ls_row([0x0400, 0, 0, 0], W))
        out += [("rx " + h(sb.ls_down(f, rows[-2], rows[-1], W)), "ok"),
                ("send 0 0400", up(0x0400, False, lead=False) if f == 0 else "-")]
    out += [("keepalive 29", "-"), ("keepalive 1", keepalive_ok)]
    assert helper_quiet(0) == (0, 0, 0) and helper_quiet(sb.LS_STALL) != (0, 0, 0)    # the check can fail
    return out


def movie(run, stop, *pads):
    """A pass of the intro's loop leaves the hook at this run, stopped or not, and sends these (run, pad, STALL?)."""
    def ok(got):
        if not got:
            return False
        r, s, b = got.split()
        p = [] if b == "-" else sb.LsUpParser(W).feed(bytes.fromhex(b))
        return (int(r), int(s)) == (run, stop) and [(x[0], x[1], bool(x[2] & sb.LS_STALL)) for x in p] == list(pads)
    ok.what = "run %d, stop %d, %r" % (run, stop, pads)
    return ok


def case_movie():
    """The intro movie: one run a field, never a wait; a bundle that does not come is asked for at once and every 30
    fields, then the closing packet; any seat's Start stops it, at that run, for good."""
    rows = [sb.ls_row([0] * 4, W)]

    def down(*pads):
        rows.append(sb.ls_row(list(pads), W))
        return ("rx " + h(sb.ls_down(len(rows) - 2, rows[-2], rows[-1], W)), "ok")

    out = [("init 4", "4"), ("rx " + h(sb.ls_span(0, 0)), "ok"), down(0, 0, 0, 0),
           ("movie 1 0", movie(1, 0, (0, 0, False))), ("movie 1 0", movie(1, 0)),       # the same field: no second run
           ("movie 2 0100", movie(1, 0, (1, 0x0100, False), (1, 0x0100, True))),        # not in: offered, asked for
           ("movie 3 0800", movie(1, 0)), ("movie 31 0", movie(1, 0)),                  # the loop goes on
           ("movie 32 0", movie(1, 0, (1, 0x0100, True))), down(0x0100, 0, 0, 0),
           ("movie 33 0", movie(2, 0, (1, 0x0100, False))),                             # in: the closing packet, the run
           down(0, 0, 0, 0),
           ("movie 34 0", movie(3, 0, (2, 0x0800, False))),                             # the press made in the hold
           down(0, 0, 0x0800, 0), ("movie 35 0", movie(4, 1, (3, 0, False))),           # the third seat's Start
           down(0, 0, 0x0800, 0), ("movie 35 0", movie(4, 1)), ("movie 36 0", movie(5, 1))]
    return out


def ref_sum(rec):
    """MENU's record checksum 0x06021804: the 92 bytes summed with byte 9 (where it is kept) left out, plus 26."""
    return (sum(rec) - rec[9] + 26) & 0xFF


def rec_hex(rec):
    return bytes(rec).hex()


def case_save():
    """The shared save is played only when MENU's loader would take it; else MENU's defaults."""
    a = [(i * 37 + 5) & 0xFF for i in range(92)]
    b = [0xFF] * 92
    c = [0] * 92
    out = []
    for r in (a, b, c):
        out.append(("savesum " + rec_hex(r), "%02x" % ref_sum(r)))
    good = list(a)
    good[9] = ref_sum(good)
    bad = list(good)
    bad[9] = (bad[9] + 1) & 0xFF
    out += [("saveok 53415631 92 " + rec_hex(good), "1"),
            ("saveok 53415630 92 " + rec_hex(good), "0"),       # no block (magic)
            ("saveok 53415631 91 " + rec_hex(good), "0"),       # another size
            ("saveok 53415631 0 " + rec_hex(good), "0"),        # the host has none
            ("saveok 53415631 92 " + rec_hex(bad), "0")]        # its checksum is wrong
    return out


MAILBOX_KEEP = (0x060F3BF0, 0x060F3C00)                     # the lockstep mailbox's 16 bytes
AETHER_KEEP = ((0x06000034, 0x06000038), (0x0600026C, 0x06000270), (0x060003C0, 0x06000400),
               (0x06002800, 0x06002D48))                    # guard home, SYS_EXECDMP, guard, IGR stub
K10A_ZERO = [(0x00200000, 0x100000), (0x060170E8, 0xCAF18), (0x060E2FC0, 0xBC40), (0x060EF000, 0x4C00),
             (0x060F5DB0, 0x250), (0x060FB790, 0x4870)]     # K10a's stub zero table (measured from the K10a disc)


def boot_ok(image_end, sp):
    """hook_boot's zero pass covers what K10a's stub zeroed and never the mailbox, image, IP, kernel, guard or stack."""
    def ok(got):
        if not got or got == "-":
            return False
        try:
            rs = [tuple(int(x, 16) for x in p.split("-")) for p in got.split()]
        except ValueError:
            return False
        if any(len(r) != 2 or r[0] >= r[1] for r in rs):
            return False
        keep = [MAILBOX_KEEP, (0x060F6000, image_end), (0x06002000, 0x060170E8)] + list(AETHER_KEEP)
        if any(lo < b and a < hi for lo, hi in rs for a, b in keep):
            return False
        if any(lo < sp and ((sp - 0x400) & ~3) < hi for lo, hi in rs):     # the 1 KB under the stack pointer
            return False
        must = [(a, a + n) for a, n in K10A_ZERO] + [(0x060E2000, 0x060E2FC0), (0x060EEC00, 0x060EF000),
                                                     (0x060F3C00, 0x060F5DB0), (image_end, 0x060FB790)]
        cut = (sp - 0x400) & ~3                     # the stack hook_boot runs on, and what lies above it
        for a, b in must:                           # every 16 bytes of it zeroed, less the mailbox and that stack
            for x in range(a, b, 0x10):
                if MAILBOX_KEEP[0] <= x < MAILBOX_KEEP[1] or (a <= sp <= b and x >= cut):
                    continue
                if not any(lo <= x < hi for lo, hi in rs):
                    return False
        return True
    ok.what = "zero ranges for image end %08X, sp %08X" % (image_end, sp)
    return ok


def case_boot():
    return [("bootzero 060F8200 06001FF0", boot_ok(0x060F8200, 0x06001FF0)),
            ("bootzero 060F8200 002FF800", boot_ok(0x060F8200, 0x002FF800)),    # a launch that left sp in LWRAM
            ("bootzero 060F9000 060FFF00", boot_ok(0x060F9000, 0x060FFF00))]    # or at the top of HWRAM


def case_crc():
    """hook_boot's check of the hook file (cdboot.h cdb_crc32) is zlib's CRC-32, which mkker4 writes into the IP."""
    blobs = [b"\x00", b"123456789", bytes((i * 37 + 11) & 0xFF for i in range(300)), b"\xff" * 7]
    return [("crc " + b.hex(), "%08X" % zlib.crc32(b)) for b in blobs]


CASES = {"seats": case_seats, "local": case_local, "padmap": case_padmap, "steppad": case_steppad,
         "leave": case_leave, "keepalive": case_keepalive, "movie": case_movie,
         "save": case_save, "boot": case_boot, "crc": case_crc}


def plan():
    """Every case's (name, command, expectation), in order."""
    return [(name, cmd, exp) for name, fn in CASES.items() for cmd, exp in fn()]


def run_host(script, edits=None):
    """Builds host_test.c (with edits: {file: (old, new)}, each old text found once) and feeds it the script; returns
    its output lines, or None when a mutated build failed. The unedited build is -Werror and raises if it fails."""
    tmp = Path(tempfile.mkdtemp(prefix="ker4-host-"))
    try:
        for f, d in SRC.items():
            text = (d / f).read_text().replace("\r\n", "\n")
            if edits and f in edits:
                old, new = edits[f]
                assert text.count(old) == 1, (f, old)
                text = text.replace(old, new)
            (tmp / f).write_text(text)
        flags = ["-w"] if edits else ["-Wall", "-Wextra", "-Werror"]
        cc = subprocess.run([shutil.which("cc"), "-std=c99", "-O1"] + flags +
                            ["-o", str(tmp / "t"), str(tmp / "host_test.c")], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True)
        if cc.returncode:
            if not edits:
                raise AssertionError("host_test.c does not build with -Werror:\n" + cc.stdout)
            return None
        return subprocess.run([str(tmp / "t")], input=script, stdout=subprocess.PIPE, universal_newlines=True,
                              check=True).stdout.splitlines()
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)


def failures(lines, cases):
    """Case names whose lines differ from the expected ones."""
    bad = {}
    lines = lines or []
    for (case, cmd, exp), got in zip(cases, lines + [None] * (len(cases) - len(lines))):
        if not (exp(got) if callable(exp) else got == exp):
            bad.setdefault(case, (cmd[:60], getattr(exp, "what", exp), got))
    return bad


@unittest.skipUnless(shutil.which("cc"), "no host cc")
class Logic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()
        cls.bad = failures(run_host("".join(cmd + "\n" for _, cmd, _ in cls.plan)), cls.plan)

    def check(self, name):
        self.assertNotIn(name, self.bad, self.bad.get(name))


for _name in CASES:
    setattr(Logic, "test_" + _name, lambda self, n=_name: self.check(n))


def body(src, head):
    """A function's body in hook.c, from its definition line to the first closing brace in column 0."""
    return src.split(head, 1)[1].split("\n}\n", 1)[0]


def hook_src():
    return (HERE / "hook.c").read_text().replace("\r\n", "\n")


def shipped_src():
    """hook.c without its #ifdef HARNESS lines."""
    return re.sub(r"(?ms)^#ifdef HARNESS\n.*?^#endif\n", "", hook_src())


class Source(unittest.TestCase):
    """hook.c's rules that the host build cannot run."""

    def test_config_is_the_host_builds(self):
        """The LS_ knobs host_test.c tests with are hook.c's (less the interrupt mask, which a host build has not)."""
        def knobs(text):
            return sorted(set(re.findall(r"^#define (LS_\w+)(?:[ \t]+([^/\n]*?))?\s*(?:/\*.*)?$", text, re.M)) -
                          {("LS_HOST", ""), ("LS_TX_MASKED", "")})
        host = (HERE / "host_test.c").read_text().replace("\r\n", "\n")
        self.assertEqual(knobs(shipped_src()), knobs(host))
        self.assertIn("\n#define LS_TX_MASKED ", hook_src())
        self.assertIn(("LS_KEEPALIVE", ""), knobs(hook_src()))
        self.assertNotIn("LS_KEEPALIVE_INFO", [k for k, _ in knobs(hook_src())])
        self.assertIn(("LS_DROP_RESETS", ""), knobs(hook_src()))

    def test_vbl_leaves_the_uart_to_a_wait(self):
        """lsnet is not reentrant: the VBL does no UART work while the main context is in ls_wait, and the main context
        says so before it unmasks for the wait and until it masks again."""
        vbl, step = body(hook_src(), "u32 ker_vbl_core(void)"), body(hook_src(), "static void ker_step(void)")
        self.assertLess(vbl.index("if (k4_in_wait)\n        return 0;"), vbl.index("ls_rx();"))
        self.assertLess(vbl.index("if (k4_in_wait)"), vbl.index("ls_keepalive();"))
        seq = ["k4_in_wait = 1;", "ls_unmask_irq(sr);", "ls_wait();", "sr = ls_mask_irq();", "k4_in_wait = 0;"]
        at = [step.find(x, step.find("ls_offer();")) for x in seq]
        self.assertTrue(all(a >= 0 for a in at) and at == sorted(at), at)
        self.assertEqual(step.count("ls_wait();"), 1)

    def test_a_bundle_never_ends_the_step(self):
        """The leave is the helper's (LEAD 0x80): no bundle's pads end the game in the step."""
        step = body(hook_src(), "static void ker_step(void)")
        self.assertEqual([w for w in ("ker_end", "sysres", "quit") if w in step], [])

    def test_the_vbl_and_the_step_judge_each_field(self):
        src = hook_src()
        self.assertEqual(src.count("k4_field(&k4_leave, "), 1)          # ker_vbl_core
        self.assertEqual(src.count("k4_step_pad(&k4_leave, "), 1)       # own_pad: ker_step's and the movie's

    def test_every_console_leaves_the_movie_at_one_run(self):
        """A console whose movie is over steps on, a run a field, with LS_PAD_SYNC up until the bundle that has every
        seat's; then LOGO's successor is set, and the vblank chained again if LOGO moved it."""
        src = hook_src()
        end = body(src, "static void ker_logo_exit(void)")
        self.assertLess(end.index("ker_movie_end();"), end.index("ker_logo_flags("))
        # LOGO's own next module (3, 0x0601D0BC) would differ from a console still in its movie: the check samples it
        self.assertLess(end.index("*(volatile u8 *)KER_MODIDX = KER_IDX_LOGO;"), end.index("ker_movie_end();"))
        b = body(src, "static void ker_movie_end(void)")
        self.assertRegex(b, r"vbl_install\(\);\n    k4_sync = 1;\n    do \{\n        for \(f = k4_fields; f == k4_fields; \)"
                            r"\n            ;\n        ker_step\(\);\n    \} while \(!k4_all\);\n    k4_sync = 0;")
        self.assertIn("S.local = k4_sync ? LS_PAD_SYNC : own_pad();", body(src, "static void ker_step(void)"))
        self.assertIn("k4_fields++;", body(src, "u32 ker_vbl_core(void)"))

    def test_the_first_split_says_what_split(self):
        """The check word is the lockstep RNG; part 1 the module and its flags, part 2 the chosen characters."""
        self.assertIn("ls_part_at[3] = { KER_FLAGS, KER_SEL_CHARS, 0 };", hook_src())


CUE, DISC = os.environ.get("KER4_CUE"), os.environ.get("KER4_DISC")
BUILD = HERE / "build"


@unittest.skipUnless((BUILD / "hook.sym").exists(), "needs build/")
class Shipped(unittest.TestCase):
    def test_no_bench_code(self):
        """build/hook.bin is the shipping build: lsnet's DIAG dump is not in it (a DIAG=1 build is redone clean)."""
        sym = (BUILD / "hook.sym").read_text()
        self.assertNotIn("_ls_dump", sym)
        self.assertNotIn("_ls_put", sym)


R1_POOLS = {0x0602260C: 0x060225C0, 0x060226D0: 0x06022670}    # GAME5 VBL hook's slRandom pool word -> its sole loader


def game5_table():
    """ker_game5_online's KER_R1_FIX entries: {addr: (orig, value)}."""
    t = (HERE / "ker_patches.h").read_text().split("/* @table ker_game5_online ", 1)[1].split("/* @end */", 1)[0]
    r1 = t.split("#ifdef KER_R1_FIX", 1)[1].split("#endif", 1)[0] if "#ifdef KER_R1_FIX" in t else ""
    out = {}
    for line in r1.splitlines():
        if line.strip().startswith("KP("):
            a, w, o, v = (x.strip() for x in line.split("KP(", 1)[1].split(")", 1)[0].split(","))
            out[int(a, 16)] = (int(w), int(o, 16), v)
    return out


class R1Fix(unittest.TestCase):
    """K11's GAME5 fix: GAME5's per-VBL lightning hook draws a private LCG online, never the lockstep RNG (0x060FFF3C,
    the check word)."""

    def test_game5_table_redirects_both_vbl_draws(self):
        self.assertEqual(game5_table(), {a: (4, 0x06012270, "KV_G5RAND") for a in R1_POOLS})
        self.assertIn("#define KV_G5RAND  ((u32)ker_g5_rand)", (HERE / "ker_patches.h").read_text())

    def test_built_with_the_fix(self):
        mk = (HERE / "Makefile").read_text()
        self.assertEqual(mk.count("-DKER_R1_FIX"), 2, "HOOK_CFLAGS and HOOK_ASFLAGS (ker_asm.o)")

    @unittest.skipUnless((BUILD / "hook.lst").exists(), "needs build/")
    def test_g5_rand_no_call_macl_kept_private_state(self):
        lst = (BUILD / "hook.lst").read_text().split("<_ker_g5_rand>:", 1)[1].split(chr(10) * 2, 1)[0]
        ins = [" ".join(ln.split(chr(9))[2:]).strip() for ln in lst.splitlines() if ln.count(chr(9)) >= 2]
        body_ = ins[:ins.index("rts") + 2]
        ops = [x.split()[0] for x in body_]
        for op in ("jsr", "bsr", "jmp", "braf", "bsrf", "trapa"):
            self.assertNotIn(op, ops)
        self.assertFalse([x for x in body_ if "mach" in x or "gbr" in x], body_)
        self.assertEqual([x for x in body_ if "macl" in x], ["sts macl,r3", "sts macl,r0", "lds r3,macl"])
        self.assertIn("<_ker_g5_seed>", lst)
        self.assertNotIn("60fff3c", lst.lower())
        sym = {ln.split()[2]: int(ln.split()[0], 16) for ln in (BUILD / "hook.sym").read_text().splitlines()
               if len(ln.split()) == 3}
        self.assertEqual(sym["_ker_g5_seed"] & 3, 0)

    @unittest.skipUnless(CUE, "needs KER4_CUE (the retail cue)")
    def test_orig_on_the_retail_disc_and_sole_loaders(self):
        g5 = mkker4().read_files(CUE, ["GAME5.BIN"])["GAME5.BIN"]
        base = 0x0601D000
        for a in R1_POOLS:
            self.assertEqual(struct.unpack_from(">I", g5, a - base)[0], 0x06012270)
        loads = {a: [] for a in R1_POOLS}
        for o in range(0, len(g5) - 1, 2):
            op = (g5[o] << 8) | g5[o + 1]
            if op >> 12 == 0xD:
                t = ((base + o + 4) & ~3) + (op & 0xFF) * 4
                if t in loads:
                    loads[t].append(base + o)
        self.assertEqual(loads, {a: [ld] for a, ld in R1_POOLS.items()})


def mkker4():
    sys.path.insert(0, str(HERE))
    import mkker4 as mk
    return mk


def syms():
    return mkker4().symbols(BUILD / "hook.sym")


RETAIL_MD5 = "dbad4a2f0025e096b9b1033c0fe44d8e"   # Redump Keriotosse! (Japan) T-30306G V1.003, Track 01
K10A_MD5 = "d0fc4bbcf3741c69739ef2a160dfa4fd"


def fake_ip():
    """A retail-like IP: the header's fields mkker4 reads, the AIP's jsr literal, code to IP+0x12AB, zeros after."""
    b = bytearray(0x8000)
    b[0:16] = b"SEGA SEGASATURN "
    b[0x40:0x50] = b"J".ljust(16)
    struct.pack_into(">I", b, 0xE0, 0x1800)
    struct.pack_into(">I", b, 0xF0, 0x06004000)
    for o in range(0x100, 0x12AC):
        b[o] = (o * 7 + 1) & 0xFF or 1
    b[0xE00:0xE20] = b"\xa0\x0e\x00\x09For JAPAN.".ljust(0x20, b" ")
    struct.pack_into(">I", b, 0xFB4, 0x06004000)
    return bytes(b)


def fake_sym(mk, tail_len=0x100, text2_len=0x40):
    return {"_hook_start": 0x060F6000, "_image_end": 0x060F6000 + tail_len, "_hook_end": 0x060F6000 + tail_len + 0x80,
            "_text2": mk.TEXT2, "_text2_end": mk.TEXT2 + text2_len, "_hook_boot": mk.TEXT2,
            "_ker_hookfile": mk.TEXT2 + text2_len - 12}


class Retail(unittest.TestCase):
    """mkker4.py makes the disc from the vanilla Redump Track 01 only, never from K10a or any classic build."""

    def test_only_the_redump_track01(self):
        mk = mkker4()
        self.assertEqual(mk.RETAIL_MD5, RETAIL_MD5)
        mk.check_source(RETAIL_MD5)
        for other in (K10A_MD5, "b64aef883ceef277aa764575357b142b", "0" * 32):     # K10a, val6 rc r2, anything
            with self.assertRaises(SystemExit):
                mk.check_source(other)
        self.assertNotIn("--force", (HERE / "mkker4.py").read_text())

    def test_the_kernel_stays_retail_and_the_hook_is_its_own_file(self):
        """No byte of /0 changes (a file the old-bytes scanner flags: SDK code it shares with the old boot files); the
        kernel's three hook words are a RAM table hook_boot applies, and the image is HOOK.BIN, padded to _image_end."""
        mk = mkker4()
        for gone in ("HOOKS", "patch_kernel", "IMAGE_SRC"):
            self.assertFalse(hasattr(mk, gone), gone)
        self.assertEqual(table("ker_kernel_boot"), [(0x060040A4, 4, 0x0600B024, "KV_EARLY"),
                                                    (0x060042E0, 4, 0x06012570, "KV_MAINTOP"),
                                                    (0x060042FC, 4, 0x0601D000, "KV_DISPATCH")])
        self.assertEqual(tables()["ker_kernel_boot"][:2], ("0", 0x06004000))
        self.assertNotIn("ker_boot", tables())                  # K10a's load barrier: gone with its trampoline
        self.assertNotIn("ker_load_orig", (HERE / "ker_asm.S").read_text())
        sym = fake_sym(mk)
        tail = bytes(range(1, 0xF1))                            # .data ends unaligned: padded to _image_end
        self.assertEqual(mk.hook_file(tail, sym), tail + bytes(0x10))
        with self.assertRaises(SystemExit):
            mk.hook_file(tail + bytes(0x11), sym)
        with self.assertRaises(SystemExit):                     # another link address
            mk.hook_file(tail, dict(sym, _hook_start=0x060F6100))
        self.assertEqual(mk.HOOK_NAME, "HOOK.BIN")

    def test_keriip_is_the_retail_ip_with_hook_boot(self):
        mk = mkker4()
        ip = fake_ip()
        sym = fake_sym(mk)
        t2 = b"\x00\x09" * 0x1A + bytes(12)
        k = mk.keri_ip(ip, t2, sym, 36600, 0x2200, 0x89ABCDEF)
        self.assertEqual(len(k), 0x2000)
        self.assertEqual(mk.u32(k, 0xFB4), sym["_hook_boot"])
        o = mk.TEXT2 - 0x06002000
        d = sym["_ker_hookfile"] - 0x06002000
        self.assertEqual(k[o:d], t2[:d - o])
        self.assertEqual(struct.unpack(">III", k[d:d + 12]), (36600, 0x2200, 0x89ABCDEF))   # HOOK.BIN: lba, size, crc
        diff = [i for i in range(0x2000) if k[i] != ip[i]]
        self.assertTrue(all(0xFB4 <= i < 0xFB8 or o <= i < o + len(t2) for i in diff), diff[:8])
        with self.assertRaises(SystemExit):                     # the descriptor's home is not zero in the build
            mk.keri_ip(ip, t2[:-1] + b"\x01", sym, 36600, 0x2200, 1)
        s = mk.SAVE_ADDR - 0x06002000
        self.assertEqual(k[s:s + 8 + 36 + mk.SAVE_MAX], bytes(8 + 36 + mk.SAVE_MAX))   # the shared save's home
        self.assertGreaterEqual(mk.SAVE_ADDR, 0x060032B4)       # past the AIP's RAM words 0x060032B0/2
        self.assertLessEqual(mk.SAVE_ADDR + 8 + 36 + mk.SAVE_MAX, mk.TEXT2)
        bad = bytearray(ip)
        struct.pack_into(">I", bad, 0xFB4, 0x06004004)
        with self.assertRaises(SystemExit):
            mk.keri_ip(bytes(bad), t2, sym, 1, 1, 1)
        bad = bytearray(ip)
        bad[0x1500] = 1                                         # the tail is not empty
        with self.assertRaises(SystemExit):
            mk.keri_ip(bytes(bad), t2, sym, 1, 1, 1)

    def test_system_ip_boots_every_region_into_the_loader(self):
        """The boot IP is K10a's (area JTUBKAEL) with the retail security code."""
        mk = mkker4()
        ip = fake_ip()
        s = mk.system_ip(ip)
        self.assertEqual(len(s), 0x8000)
        self.assertEqual(s[0x40:0x50], b"JTUBKAEL".ljust(16))
        self.assertEqual(mk.u32(s, 0xE0), 0x1000)
        self.assertEqual(mk.u32(s, 0xF0), 0x00280000)
        self.assertEqual(s[0x100:0xE00], ip[0x100:0xE00])
        areas = [s[0xE00 + 0x20 * k:0xE20 + 0x20 * k] for k in range(8)]
        self.assertTrue(all(a[:4] == b"\xa0\x0e\x00\x09" for a in areas))
        self.assertEqual([a[4:8] for a in areas], [b"For "] * 8)
        self.assertEqual(areas[0], ip[0xE00:0xE20])
        self.assertEqual(s[0xF00:0xF0C], bytes.fromhex("d001402b0009000900280000"))
        self.assertEqual(s[0xF0C:], bytes(0x8000 - 0xF0C))
        hdr = [i for i in range(0x100) if s[i] != ip[i]]
        self.assertTrue(all(0x40 <= i < 0x50 or 0xE0 <= i < 0xE4 or 0xF0 <= i < 0xF4 for i in hdr), hdr)

    def test_hook_split(self):
        mk = mkker4()
        sym = fake_sym(mk, 0x100, 0x40)
        tail, t2 = mk.split_hook(bytes(0xF0) + b"\x01" * 0x40, sym)
        self.assertEqual((len(tail), t2), (0xF0, b"\x01" * 0x40))
        with self.assertRaises(SystemExit):
            mk.split_hook(bytes(0x200), sym)

    @unittest.skipUnless((BUILD / "hook.sym").exists(), "needs build/")
    def test_the_built_hook(self):
        mk = mkker4()
        sym = syms()
        tail, t2 = mk.split_hook((BUILD / "hook.bin").read_bytes(), sym)
        hf = mk.hook_file(tail, sym)
        mk.keri_ip(fake_ip(), t2, sym, 36600, len(hf), zlib.crc32(hf))

    @unittest.skipUnless(CUE, "needs KER4_CUE (the retail cue)")
    def test_the_retail_cue(self):
        mk = mkker4()
        self.assertEqual(mk.track01_md5(CUE), RETAIL_MD5)
        f = mk.read_files(CUE, ["0"])
        self.assertEqual(len(f["0"]), mk.KERNEL_SIZE)
        self.assertEqual(hashlib.md5(f["0"]).hexdigest(), mk.KERNEL_MD5)


class Boot(unittest.TestCase):
    """hook_boot: called by the AIP in place of the kernel; reads HOOK.BIN, checks its CRC, zeroes, takes the save,
    puts the kernel's three hook words in RAM, enters the kernel."""

    def test_order(self):
        b = body(hook_src(), "void T2 hook_boot(void)")
        at = [b.find(x) for x in ("cdb_read(", "cdb_crc32(", "EXECDMP", "k4_zero_range(", "ker_take_save(",
                                  "APPLY(ker_kernel_boot);", "g_kernel()")]
        self.assertTrue(all(a >= 0 for a in at) and at == sorted(at), at)
        self.assertIn("#define T2 __attribute__((section(\".text2\")", hook_src())
        self.assertIn('#include "cdboot.h"', hook_src())
        for f in ("hook.c", "keriotosse.h", "ker4_logic.h", "mkker4.py"):
            self.assertNotIn("IMAGE_SRC", (HERE / f).read_text(), f)

    @unittest.skipUnless((BUILD / "hook.lst").exists(), "needs build/")
    def test_built(self):
        sym = syms()
        self.assertEqual(sym["_text2"], 0x06003400)
        self.assertLessEqual(sym["_text2_end"], 0x06004000)
        self.assertTrue(sym["_text2"] <= sym["_hook_boot"] < sym["_text2_end"])
        self.assertEqual(sym["_hook_start"], 0x060F6000)
        self.assertLessEqual(sym["_image_end"], sym["_hook_end"])
        self.assertLessEqual(sym["_hook_end"], 0x060FB790)
        lst = (BUILD / "hook.lst").read_text().split("<_hook_boot>:", 1)[1].split("\n\n", 1)[0]
        ops = [ln.split("\t")[2].split()[0] for ln in lst.splitlines() if ln.count("\t") >= 2]
        self.assertIn("6004000", lst)
        self.assertNotIn("260170e8", lst.lower())
        for s in ("_cdb_read", "_cdb_crc32", "_cdb_cmd", "_cdb_wait", "_cdf_line", "_ker_hookfile"):     # what runs before the image
            self.assertTrue(sym["_text2"] <= sym[s] < sym["_text2_end"], s)
        self.assertEqual(sym["_ker_hookfile"] + 12, sym["_text2_end"])


SAVE_NAME = "KERIOTOSSO0"


def table(name):
    """An @table's entries: [(addr, width, orig, value text)]."""
    t = (HERE / "ker_patches.h").read_text().split("/* @table %s " % name, 1)[1].split("/* @end */", 1)[0]
    out = []
    for line in t.splitlines():
        if line.strip().startswith("KP("):
            a, w, o, v = (x.strip() for x in line.split("KP(", 1)[1].split(")", 1)[0].split(",", 3))
            out.append((int(a, 16), int(w), int(o, 16), v))
    return out


def tables():
    """Every @table: name -> (file, base, entries)."""
    src = (HERE / "ker_patches.h").read_text()
    out = {}
    for m in re.finditer(r"/\* @table (\w+) /(\S+) (0x[0-9A-Fa-f]+) \*/", src):
        out[m.group(1)] = (m.group(2), int(m.group(3), 16), table(m.group(1)))
    return out


class Save(unittest.TestCase):
    """Online saves are the host's KERIOTOSSO0 (as SBBOMB v0.2); the retail KERIOTOSSE0 is never written."""

    def test_menu_table(self):
        t = {a: (w, o, v) for a, w, o, v in table("ker_menu_online")}
        self.assertEqual(t[0x06021850], (2, 0x5345, "0x534F"))                    # "KERIOTOSSE0" -> "KERIOTOSSO0"
        for pool in (0x0601F6A8, 0x0601FDF4, 0x06021B48):                         # the writer 0x06021924's callers
            self.assertEqual(t[pool], (4, 0x06021924, "KV_SAVEWRAP"))
        self.assertEqual(t[0x06021A60], (4, 0x06021B58, "KV_BUPNOOP"))            # its failure dialog
        self.assertEqual(t[0x0601D24C], (4, 0x06021778, "KV_MENUBUP"))
        self.assertEqual(b"KERIOTOSSE0"[:8] + struct.pack(">H", 0x534F) + b"0", SAVE_NAME.encode())

    def test_switchboard_save_block(self):
        src = hook_src()
        self.assertIn("#define SAVE ((struct shared_save *)0x06003300)", src)
        self.assertRegex(src, r"#define SAVE_MAX\s+0x5C\b")
        self.assertIn('"--save", "%s:06003300:5C"' % SAVE_NAME, (REPO / "tools" / "mkonline.py").read_text())
        mk = mkker4()
        self.assertEqual((mk.SAVE_ADDR, mk.SAVE_MAX), (0x06003300, 0x5C))

    def test_bup_wrap(self):
        b = body(hook_src(), "void ker_menu_bup_wrap(void)")
        online = b.split("if (!k4_active) {", 1)[1].split("\n    }\n", 1)[1]
        self.assertEqual(online.count("g_bupinit();"), 1)
        self.assertLess(online.index("if (ker_save_own)"), online.index("g_bupinit();"))
        self.assertLess(online.index("g_bupinit();"), online.index("k4_save_ok("))
        self.assertIn("KER_SAVE_DEFAULTS", online)
        self.assertIn("KER_FLAG_NOSAVE", online)

    def test_writer_wrap(self):
        b = body(hook_src(), "u32 ker_menu_save_wrap(void)")
        self.assertEqual(b.count("g_writer();"), 2)          # offline as the game; online on the host only
        self.assertIn("    r = 0;\n    if (!k4_active)\n        r = g_writer();\n    else if (ker_save_own) {", b)
        host = b.split("else if (ker_save_own) {", 1)[1].split("\n    }\n", 1)[0]
        at = [host.find(x) for x in ("KER_SAVE_REC + K4_SAVE_SUM)", "&= ~KER_FLAG_NOSAVE", "g_writer();",
                                     "|= KER_FLAG_NOSAVE", "KER_SAVE_REC + K4_SAVE_SUM) = sum")]
        self.assertTrue(all(a >= 0 for a in at) and at == sorted(at), at)
        self.assertIn("return r;", b)


class Customisations(unittest.TestCase):
    """The user's K10a choices, all on (the disc is online only)."""

    def test_all_characters_and_stages_and_game9(self):
        t = table("ker_menu_always")
        unlock = [a for a, w, o, v in t if (w, o, v) == (2, 0x6110, "0xE105")]
        self.assertEqual(unlock, [0x0601FEDA, 0x0601FEFC, 0x060202E4, 0x06020B0E, 0x06021348])
        self.assertIn((0x06020B12, 2, 0x7D03, "0x7D04"), t)     # VS stages: unlock 5 + 4 = 9, GAME9 (index 19)

    def test_select_timer_and_expiry(self):
        t = {a: (w, o, v) for a, w, o, v in table("ker_menu_online")}
        self.assertEqual(t[0x06020404], (2, 0x0258, "0x0708"))
        self.assertEqual(t[0x060204EE], (2, 0x0258, "0x0708"))
        self.assertEqual(t[0x060204EC], (2, 0x0257, "0x0707"))
        self.assertEqual(t[0x0602048A], (2, 0x8D02, "0xA002"))
        self.assertEqual(t[0x06020850], (4, 0x0601217A, "KV_SELSYNC"))
        self.assertEqual(t[0x06020FB0], (4, 0x060202C4, "KV_SELWRAP"))

    def test_the_intro_plays_in_step(self):
        """LOGO runs in a session with its skip test (0x0601E84C, this console's pad) on the hook; then the VS select."""
        self.assertEqual(table("ker_logo_online"), [(0x0601D508, 4, 0x0601E84C, "KV_LOGOSKIP")])
        core = body((HERE / "ker_logic.h").read_text().replace("\r\n", "\n"),
                    "static inline void ker_dispatch_core(kl_u32 idx, const struct ker_dispatch_ops *o)")
        self.assertRegex(core, r"if \(idx == KER_IDX_LOGO\) \{\s+o->logo_enter\(\);\s+o->vbl_reinstall\(\);\s+"
                               r"o->call_module\(\);\s+o->logo_exit\(\);\s+return;")

    def test_vs_boot_movie_splash_quit(self):
        self.assertEqual(table("ker_cold_vs"), [(0x06016D10, 4, 0x06016B88, "0x06016B70")])
        self.assertEqual(table("ker_chek_splash_skip"), [(0x0601D070, 2, 0x410B, "0x0009")])
        logic = (HERE / "ker_logic.h").read_text()
        self.assertIn("if (idx <= 2 || idx == 9 || idx == 10)", logic)
        self.assertIn("ker_end();", body(hook_src(), "void ker_main_top(void *fn)"))

    def test_atan2_and_game5(self):
        n = sum(1 for name, (_, _, e) in tables().items() if name.startswith("ker_game")
                for _, _, _, v in e if v == "KV_ATAN2")
        self.assertEqual(n, 9)
        self.assertEqual(len([1 for name, (_, _, e) in tables().items() for _, _, o, v in e if o == 0x44118D02]), 9)
        self.assertEqual(game5_table(), {a: (4, 0x06012270, "KV_G5RAND") for a in R1_POOLS})
        self.assertIn("-DKER_ATAN2_FIX", (HERE / "Makefile").read_text())

    @unittest.skipUnless(CUE, "needs KER4_CUE (the retail cue)")
    def test_every_table_reads_its_orig_on_retail(self):
        mk = mkker4()
        ts = tables()
        files = mk.read_files(CUE, sorted({f for f, _, _ in ts.values()}))
        n = 0
        for name, (f, base, entries) in ts.items():
            for a, w, o, _ in entries:
                got = int.from_bytes(files[f][a - base:a - base + w], "big")
                self.assertEqual(got, o, "%s %08X: %X, not %X" % (name, a, got, o))
                n += 1
        self.assertGreaterEqual(n, 150)
        menu = files["MENU.BIN"]
        self.assertEqual(menu[0x06021848 - 0x0601D000:0x06021853 - 0x0601D000], b"KERIOTOSSE0")
        self.assertEqual(menu[0x06020F74 - 0x0601D000:0x06020F76 - 0x0601D000], b"\x73\x0b")   # module = stage + 11


STAGE_BLOCK, STAGE_SIZE, STAGE_SIGN = 0x25C63780, 0xBEC0, 0x6A60
STAGE_WAIT, STAGE_TRIES = 300, 2                 # fields without a byte that end a try, and the tries (ker4_stage.h)


def stage_files():
    """Made-up STAGE.SPR (8 blocks of 24 sectors, then the board's graphics) and GAMETTL.SPR (9 blocks of 7 sectors);
    stage 9's line in rows 82-94 of its block's 128-byte rows, in columns 9-118."""
    stage = b"".join(bytes(((k * 31 + i * 7 + (i >> 8)) & 0xFF) | 1 for i in range(2048)) for k in range(265))
    ttl = bytearray(bytes((i * 5 + (i >> 9)) & 0xFF for i in range(9 * 14336)))
    for y in range(82, 95):
        for x in range(128):
            on = 9 <= x <= 118 and (x * 7 + y * 3) % 5 < 2 or x in (9, 118)
            ttl[8 * 14336 + y * 128 + x] = (88 if (x + y) % 3 else 87) if on else 0
    return stage, bytes(ttl)


def run_stage(stage, ttl, reads):
    """host_stage.c over ker4_stage.h: [(result, tries, fields, GFS_Load into the picture, the ninth's sector read,
    checksum outside the block, open handles, the block, what the screen's block showed)] for each (name, sector, dst,
    size, tries); the last: (times a field found it changed, written before the read's end, or while VDP1 drew, work
    RAM-L changed elsewhere)."""
    tmp = Path(tempfile.mkdtemp(prefix="ker4-stage-"))
    try:
        for f in ("host_stage.c", "ker4_stage.h"):
            shutil.copy(str(HERE / f), str(tmp / f))
        (tmp / "S").write_bytes(stage)
        (tmp / "G").write_bytes(ttl)
        subprocess.run([shutil.which("cc"), "-std=c99", "-O1", "-Wall", "-Wextra", "-Werror", "-o", str(tmp / "t"),
                        str(tmp / "host_stage.c")], check=True)
        cmds = "".join("read %s %d %X %d %s\ndump %s\n" % (r + (tmp / ("b%d" % k),)) for k, r in enumerate(reads))
        out = subprocess.run([str(tmp / "t"), str(tmp / "S"), str(tmp / "G")], input=cmds, stdout=subprocess.PIPE,
                             universal_newlines=True, check=True).stdout.splitlines()
        got = []
        for k in range(len(reads)):
            v = out[2 * k].split()
            got.append((int(v[0]), int(v[1]), int(v[2]), int(v[3]), int(v[4]), v[5], int(v[6]),
                        (tmp / ("b%d" % k)).read_bytes(), tuple(int(x) for x in v[7:11])))
        return got
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)


def plain_picture(line):
    """The drawn picture, worked out here: LINE is None or the 13 rows of 128 bytes."""
    out = []
    for y in range(90):
        for x in range(120):
            inside = 4 <= x <= 115 and 4 <= y <= 85
            v = (0xB129 if x in (4, 115) or y in (4, 85) else 0x9042) if inside else 0
            if line and 38 <= y < 51 and line[(y - 38) * 128 + x + 4]:
                v = 0xFFFF if line[(y - 38) * 128 + x + 4] == 88 else 0xB9CE
            out.append(v)
    return bytes(STAGE_SIGN) + struct.pack(">10800H", *out)


@unittest.skipUnless(shutil.which("cc"), "no host cc")
class Stage(unittest.TestCase):
    """The VS stage select's pictures (ker4_stage.h, the hook's own code): STAGE.SPR has eight."""

    @classmethod
    def setUpClass(cls):
        cls.stage, cls.ttl = stage_files()

    def reads(self, sector, tries):
        return run_stage(self.stage, self.ttl, [("STAGE.SPR", sector, STAGE_BLOCK, STAGE_SIZE, t) for t in tries])

    def test_other_reads_pass_through(self):
        got = run_stage(self.stage, self.ttl, [("STAGE.SPR", 192, 0x25C3EB80, -1, "e"),
                                               ("STAGE.SPR", 24, STAGE_BLOCK, 2048, "e"),
                                               ("STAGE.SPR", 24, 0x25C3EB80, STAGE_SIZE, "e")])
        self.assertEqual([g[:3] for g in got], [(1234, 0, 0), (2048, 0, 0), (STAGE_SIZE, 0, 0)])
        self.assertEqual([g[3] for g in got], [0, 1, 0])

    def test_a_failed_read_is_tried_again(self):
        """Each way a read ends or fails: the disc's picture as soon as a try works, whatever came before."""
        tries = ("o", "O", "p", "d", "eo", "no", "ho", "so")
        for k in range(8):
            want = self.stage[24 * k * 2048:24 * k * 2048 + STAGE_SIZE]
            for t, g in zip(tries, self.reads(24 * k, tries)):
                self.assertEqual((t, g[1]), (t, len(t)))
                self.assertTrue(g[7] == want, (k, t))

    def test_it_gives_up_with_the_plain_picture(self):
        for t, g in zip("ensh", self.reads(72, "ensh")):
            self.assertEqual(g[1], STAGE_TRIES, t)
            self.assertLessEqual(g[2], STAGE_TRIES * (STAGE_WAIT + 10) + 5, t)
            self.assertTrue(g[7] == plain_picture(None), t)

    def test_only_a_silent_drive_ends_a_try(self):
        """A try lasts as long as bytes come, however slowly; without one it lasts STAGE_WAIT fields, half way too."""
        slow, silent, half = self.reads(72, ("d", "s", "h"))
        self.assertEqual(slow[1], 1)
        self.assertGreater(slow[2], 5000)
        self.assertGreaterEqual(silent[2], STAGE_TRIES * STAGE_WAIT)
        self.assertGreaterEqual(half[2], STAGE_TRIES * (STAGE_WAIT + 4))        # its bytes come in the fifth field

    def test_nothing_half_read_is_shown(self):
        """The block on screen changes once, from the old one to the new one within a field: after the last read has
        ended and VDP1 has drawn. The rest of work RAM-L is not touched."""
        tries = ("o", "p", "d", "ho", "e", "n", "h")
        for sector in (0, 168, 192):
            for t, g in zip(tries, self.reads(sector, tries)):
                self.assertEqual((sector, t) + g[8], (sector, t, 1, 0, 0, 0))

    def test_the_same_state_and_answer_whatever_the_disc_did(self):
        """Lockstep: the answer, all memory outside the block (the kernel's error word, the RNG) and no handle left open
        are the same for no failure, some, and all; and the code takes no step and draws no random number."""
        for sector in (0, 168, 192):
            got = self.reads(sector, ("o", "O", "d", "eo", "ho", "e", "n", "s", "h"))
            self.assertEqual({(g[0], g[5], g[6]) for g in got}, {(STAGE_SIZE, got[0][5], 0)})
        src = (HERE / "ker4_stage.h").read_text()
        src += body(hook_src(), "long ker_stage_read(long fid, long sct, u32 dst, long size)")
        for w in ("ker_step", "ker_synch", "slrandom", "ls_", "S.run", "KER_RNG"):
            self.assertNotIn(w, src)

    def test_the_ninth_is_drawn(self):
        """Every byte of the block is ours, the sign is empty, and the whole line is in it; without the line's sector
        the plain picture."""
        line = self.ttl[8 * 14336 + 82 * 128:8 * 14336 + 95 * 128]
        ok, late, never = self.reads(192, ("o", "eo", "e"))
        self.assertTrue(ok[7] == plain_picture(line))
        self.assertTrue(late[7] == ok[7])
        self.assertTrue(never[7] == plain_picture(None))
        self.assertEqual([g[3:5] for g in (ok, late, never)], [(0, 0)] * 3)     # never STAGE.SPR's sector 192
        pic = struct.unpack(">10800H", ok[7][STAGE_SIGN:])
        self.assertEqual(sum(v in (0xFFFF, 0xB9CE) for v in pic), sum(v != 0 for v in line))

    def test_the_patch(self):
        self.assertIn((0x06020CA8, 4, 0x06004BE8, "KV_STAGERD"), table("ker_menu_always"))
        self.assertIn("#define KV_STAGERD ((u32)ker_stage_read)", (HERE / "ker_patches.h").read_text())
        b = body(hook_src(), "long ker_stage_read(long fid, long sct, u32 dst, long size)")
        self.assertLess(b.index("KER_MAC_SAVE;"), b.index("ks_stage_read("))
        self.assertLess(b.index("ks_stage_read("), b.index("KER_MAC_RESTORE;"))

    @unittest.skipUnless(CUE, "needs KER4_CUE (the retail cue)")
    def test_retail(self):
        """The literal's only two loaders are the select's; the discs' own files give the picture and the whole line."""
        f = mkker4().read_files(CUE, ["MENU.BIN", "STAGE.SPR", "GAMETTL.SPR"])
        menu, base = f["MENU.BIN"], 0x0601D000
        loads = [base + o for o in range(0, len(menu) - 1, 2) if menu[o] >> 4 == 0xD and
                 ((base + o + 4) & ~3) + menu[o + 1] * 4 == 0x06020CA8]
        self.assertEqual(loads, [0x06020B16, 0x06020B5A])
        line = f["GAMETTL.SPR"][8 * 14336 + 82 * 128:8 * 14336 + 95 * 128]
        self.assertEqual(set(line), {0, 87, 88})
        self.assertEqual([min(i % 128 for i, v in enumerate(line) if v), max(i % 128 for i, v in enumerate(line) if v)],
                         [9, 118])
        got = run_stage(f["STAGE.SPR"], f["GAMETTL.SPR"], [("STAGE.SPR", 24 * k, STAGE_BLOCK, STAGE_SIZE, "o")
                                                           for k in range(9)])
        for k in range(8):
            self.assertTrue(got[k][7] == f["STAGE.SPR"][24 * k * 2048:24 * k * 2048 + STAGE_SIZE], k)
        self.assertTrue(got[8][7] == plain_picture(line))

    @unittest.skipUnless(CUE, "needs KER4_CUE (the retail cue)")
    def test_the_spare_block_is_free(self):
        """The kernel loads each module's files by a list (0x06016CF8, by module). MENU for a VS select (6, 7) loads
        nothing into work RAM-L; the modules that use it load it themselves, and a match's (11-19) lies below ours."""
        src = (HERE / "ker4_stage.h").read_text()
        spare = int(re.search(r"#define KS_SPARE +0x20([0-9A-F]{6})UL", src).group(1), 16)
        f = mkker4().read_files(CUE, ["0", "MENU.SPR", "GAME.WIN"])

        def word(a):
            return struct.unpack_from(">I", f["0"], a - 0x06004000)[0]
        low = {}
        for m in range(20):
            a = word(0x06016CF8 + 4 * m)
            while word(a):
                if 0x00200000 <= word(a + 4) & 0x0FFFFFFF < 0x00300000:
                    o = word(a) - 0x06004000
                    low.setdefault(m, []).append((f["0"][o:o + 8], word(a + 4)))
                a += 8
        self.assertEqual(low, dict([(m, [(b"MENU.SPR", 0x00200000)]) for m in (3, 4, 5)] +
                                   [(m, [(b"GAME.WIN", 0x00290000)]) for m in range(11, 20)]))
        self.assertGreaterEqual(spare, 0x00290000 + len(f["GAME.WIN"]))
        self.assertLessEqual(spare + STAGE_SIZE, 0x00300000)


class Guard(unittest.TestCase):
    """The return goes through Aether's guard (lsnet.h ls_sysres), not plain SYSRES."""

    def test_no_bypass(self):
        self.assertNotIn("LS_NO_GUARD", shipped_src())
        self.assertIn("ls_sysres();", body(hook_src(), "static void __attribute__((noreturn)) ker_end(void)"))

    def test_igr_ranges_covers_this_hook(self):
        t = REPO / "patches" / "common" / "tests" / "test_igr_ranges.py"
        self.assertIn("keriotosse", runpy.run_path(str(t))["GAMES"])

    @unittest.skipUnless((BUILD / "hook.lst").exists(), "needs build/")
    def test_built(self):
        lst = (BUILD / "hook.lst").read_text().split("<_ls_sysres>:", 1)[1].split("\n\n", 1)[0]
        self.assertIn("60003c0", lst)


class Online(unittest.TestCase):
    def test_mkonline_entry(self):
        src = (REPO / "tools" / "mkonline.py").read_text()
        e = src.split('"SBKER4": Game(', 1)[1].split('\n    "', 1)[0]
        self.assertIn('"%s"' % RETAIL_MD5, e)
        self.assertIn('("keriotosse/mkker4.py", "ker4", [])', e)
        self.assertIn('"--mailbox", "060F3BFC"', e)
        self.assertNotIn("K10a", e)
        self.assertIn("None),", e)              # in the release (retail)
        self.assertIn('"SBKER4": "%s"' % json.loads((REPO / "tools" / "pins_adapter.json").read_text())["SBKER4"]["id"],     # the built disc's
                      src.split("MATCH_IDS = {", 1)[1].split("}", 1)[0])


@unittest.skipUnless(DISC and CUE and (BUILD / "hook.sym").exists(),
                     "needs KER4_CUE (the retail cue), KER4_DISC (the SBKER4 cue mkonline.py made) and build/")
class Layout(unittest.TestCase):
    """The built disc against the retail one."""

    @classmethod
    def setUpClass(cls):
        cls.mk = mkker4()
        cls.sym = syms()
        cls.retail = cls.mk.listing(CUE)
        cls.built = cls.mk.listing(DISC)

    def test_every_retail_file_in_keri_at_its_lba_unchanged(self):
        """All 67 retail files, the kernel included, byte for byte at their retail LBAs: the patch writes no retail
        file (the old-bytes scanner flags /0 and the modules for SDK code they share with the old boot files)."""
        r, b = self.retail, self.built
        names = [n for n in r if "/" not in n]
        self.assertEqual(len(names), 67)
        for n in names:
            self.assertEqual(b["KERI/" + n][:2], r[n][:2], n)
        self.assertEqual(sorted(n for n in b if n.startswith("KERI/")), sorted("KERI/" + n for n in r))
        rf, bf = self.mk.read_files(CUE, names), self.mk.read_files(DISC, ["KERI/" + n for n in names])
        self.assertEqual([n for n in names if rf[n] != bf["KERI/" + n]], [])

    def test_hook_file_and_ip(self):
        mk = self.mk
        f = mk.read_files(DISC, [mk.HOOK_NAME, "KERIIP.BIN", "0"])
        tail, t2 = mk.split_hook((BUILD / "hook.bin").read_bytes(), self.sym)
        hf = mk.hook_file(tail, self.sym)
        self.assertEqual(f[mk.HOOK_NAME], hf)
        lba = self.built[mk.HOOK_NAME][0]
        ip = mk.system_area(CUE)
        self.assertEqual(f["KERIIP.BIN"], mk.keri_ip(ip, t2, self.sym, lba, len(hf), zlib.crc32(hf)))
        self.assertEqual(mk.system_area(DISC), mk.system_ip(ip))
        self.assertEqual(f["0"], (REPO / "sb" / "build" / "loader.bin").read_bytes())       # our loader
        self.assertEqual(self.built["KERI/0"][2], 2)          # the game directory's first file (after . and ..)

    def test_audio_tracks_untouched(self):
        mk = self.mk
        r, b = mk.parse_cue(CUE), mk.parse_cue(DISC)
        self.assertEqual(len(r), len(b))
        for x, y in zip(r[1:], b[1:]):
            self.assertEqual(Path(CUE).parent.joinpath(x).read_bytes(), Path(DISC).parent.joinpath(y).read_bytes())


if __name__ == "__main__":
    unittest.main()
