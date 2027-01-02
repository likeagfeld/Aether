#!/usr/bin/env python3
"""The hook's rules (host_test.c over bc_logic.h), its source rules, and mkbc.py against the retail files.

  /usr/bin/python3 -m unittest -v test_bc          (from patches/blast-chamber; needs a host cc)
  BC_CUE="Blast Chamber (USA).cue" /usr/bin/python3 -m unittest -v test_bc      (+ the retail files and mkbc.py)
  /usr/bin/python3 prove_fail.py                   (every mutation must fail its case)
"""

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
sys.path.insert(0, str(REPO / "tools"))

SRC = ("host_test.c", "bc_logic.h")
START, ABCS = 0x0800, 0x0F00
CUE = os.environ.get("BC_CUE")


def local_of(idb, hi, lo):
    """The model: this console's wire pad from SGL's record: a digital device's (type 0: the pad, 0x02) or an analog
    device's (type 1: the wheel 0x13, the Mission Stick 0x15, a 3D pad in analog mode 0x16) first two data bytes, the
    standard buttons in both formats (SMPC manual ST-169-R1, tables 3.10 and 3.11), active high, bits 0-2 clear; a
    pointing device, a keyboard, an empty port or anything else no buttons. An id whose size nibble is under 2 has no
    two button bytes: a record still all zeros (SGL's table before its first fill) is no pad, never every button
    held, which would be A+B+C+Start."""
    if idb & 0xE0 or not idb & 0x0E:
        return 0
    return ~(hi << 8 | lo) & 0xFFF8


def game_of(pad):
    if pad in (0xFFFF, 0xFFFE):
        return 0
    return pad & 0xFFF8


def record_of(k, seats, pad):
    """Record k of the session's table: seats on port 1's tap connectors 0-5, a digital pad; else no pad."""
    if k >= seats or k >= 6:
        return bytes([0xFF, 0, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF]) + bytes(16)
    d = ~game_of(pad) & 0xFFFF
    return bytes([0x02, 0, d >> 8, d & 0xFF, 0xFF, 0xFF, 0xFF, 0xFF]) + bytes(16)


def run_host(script, edits=None):
    tmp = Path(tempfile.mkdtemp())
    try:
        for f in SRC:
            text = (HERE / f).read_text().replace("\r\n", "\n")
            if edits and f in edits:
                old, new = edits[f]
                assert text.count(old) == 1, (f, old)
                text = text.replace(old, new)
            (tmp / f).write_text(text)
        flags = ["-w"] if edits else ["-Wall", "-Wextra", "-Werror"]
        cc = subprocess.run([shutil.which("cc"), "-std=c99", "-O1"] + flags + ["-o", str(tmp / "t"),
                            str(tmp / "host_test.c")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True)
        if cc.returncode:
            if not edits:
                raise AssertionError("host_test.c does not build with -Werror:\n" + cc.stdout)
            return None
        return subprocess.run([str(tmp / "t")], input=script, stdout=subprocess.PIPE, universal_newlines=True,
                              check=True).stdout.splitlines()
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)


def plan():
    """(case, command, expected line)."""
    out = []
    for r in [(0x02, 0xFF, 0xFF), (0x02, 0xFB, 0xFF), (0x02, 0x7F, 0xFF), (0x02, 0xFF, 0x7F), (0x02, 0x00, 0x00),
              (0x02, 0xF0, 0xFF), (0x15, 0xFB, 0xFF), (0x16, 0xFB, 0xFF), (0xFF, 0x00, 0x00), (0x00, 0xFB, 0xFF),
              (0x02, 0xFF, 0xF8), (0x02, 0xFF, 0xFA), (0xF1, 0x00, 0x00), (0x16, 0xF0, 0xFF), (0x16, 0xFF, 0xFF),
              (0x13, 0xFB, 0xFF), (0x1F, 0xFB, 0xFF), (0x20, 0xFB, 0xFF), (0x23, 0xFB, 0xFF),
              (0x34, 0xFB, 0xFF), (0xE3, 0xFB, 0xFF), (0x25, 0xFB, 0xFF), (0x00, 0x00, 0x00),
              (0x01, 0x00, 0x00), (0x10, 0x00, 0x00), (0x11, 0xFB, 0xFF), (0x12, 0xFB, 0xFF), (0x03, 0xFB, 0xFF)]:
        out.append(("local", "local %x %x %x" % r, "%04x" % local_of(*r)))
    for p in (0, 0xFFFF, 0xFFFE, 0x0F00, 0x0F80, 0x0E00, 0x0B00, 0x0700, 0x0807, 0x8400, 0xFFF8, 0xFFFD, 0x0F07,
              0x4000, 0x0008, 0x0800):
        out.append(("game", "game %x" % p, "%04x" % game_of(p)))
    for k in (0, 1, 3, 4, 5, 6, 14, 15, 20):
        for seats in (1, 2, 4, 8):
            for pad in (0, 0x8400, 0xFFFF, 0xFFFE, 0x0F00):
                out.append(("record", "record %x %x %x" % (k, seats, pad), record_of(k, seats, pad).hex()))
    return out


CASES = sorted({c for c, _, _ in plan()})


def logic_failures(edits=None):
    """{case: (command, expected, got)} for every case the host build gets wrong (a build that fails: all)."""
    cases = plan()
    got = run_host("".join(cmd + "\n" for _, cmd, _ in cases), edits)
    if got is None:
        return {c: ("build", "", None) for c in CASES}
    bad = {}
    for (case, cmd, exp), line in zip(cases, got + [None] * len(cases)):
        if line != exp:
            bad.setdefault(case, (cmd, exp, line))
    return bad


@unittest.skipUnless(shutil.which("cc"), "no host cc")
class Logic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bad = logic_failures()

    def check(self, name):
        self.assertNotIn(name, self.bad, self.bad.get(name))


for _name in CASES:
    setattr(Logic, "test_" + _name, lambda self, n=_name: self.check(n))


class Wire(unittest.TestCase):
    """Our pad on the wire is what the helper and lsnet read."""

    def test_leave_is_lsnets(self):
        text = (REPO / "patches" / "common" / "lsnet.h").read_text()
        self.assertIn("#define LS_ABCS       0x0F00", text)


    def test_only_a_stall_brings_a_lost_bundle_back(self):
        """The helper's own feed: bundle 20 is lost on the way. Pads for run 20 bring nothing for ten seconds; one
        STALL brings bundle 20 again."""
        sys.path.insert(0, str(REPO / "helper"))
        import sbhelper as sb
        t = [100.0]
        f = sb.LsFeed(0, 2, 8, clock=lambda: t[0], width=2)

        def up(run, info):
            b = [0xA4, run & 0xFF, 0, 0, info, 0x60]
            c = 0x5A
            for x in b[1:]:
                c = ((c << 1 | c >> 7) & 0xFF) ^ x
            f.feed(bytes(b + [c]))

        up(0, sb.LS_STALL)
        for run in range(21):
            f.add(run, bytes([0, run & 1, 0, 0]))   # every pad changes, so every bundle is its own packet
        for run in range(21):
            t[0] += 0.05
            up(run, 0)
            f.out()
        self.assertEqual(f.sent, 21)
        for _ in range(150):
            t[0] += 4 / 60.0
            up(20, 0)
            f.out()                             # its rate packet at most
            self.assertEqual((f.sent, f.resent), (21, 0))
        up(20, sb.LS_STALL)
        self.assertEqual((f.sent, f.resent), (20, 1))
        f.out()
        self.assertEqual(f.sent, 21)


HOOK_SRC = None                     # prove_fail.py's mutated hook.c


def hook_src():
    return HOOK_SRC if HOOK_SRC is not None else (HERE / "hook.c").read_text().replace("\r\n", "\n")


def body(src, head):
    """The text of the function whose definition line contains head, to its closing brace."""
    i = src.index(head)
    j = src.index("\n}\n", i)
    return src[i:j]


class Source(unittest.TestCase):
    """hook.c's rules that the host build cannot run."""

    def test_the_table_is_word_aligned(self):
        """The game reads the table's words (0x06041054 mov.w @(2)): an odd table is an address error."""
        self.assertRegex(hook_src(), r"unsigned char fake\[BC_RECS \* BC_REC\] __attribute__\(\(aligned\(4\)\)\)")

    def test_session_table_literals(self):
        """Every game literal of SGL's table pointer, pointed at G.per in a session."""
        src = hook_src()
        lits = re.search(r"per_lit\[NPER\] = \{([^}]*)\}", src).group(1)
        self.assertEqual([int(x, 16) for x in re.findall(r"0x[0-9A-F]+", lits)],
                         [0x060237C0, 0x060328D0, 0x06041114, 0x0020B0A0, 0x002107C4, 0x00210828, 0x00210868])
        self.assertIn("    G.per = G.fake;\n    per_point((unsigned long)&G.per);", body(src, "static void __attribute__((noinline)) table(void)"))
        self.assertNotIn("per_point", body(src, "static void __attribute__((noinline)) arm(void)"))      # through table()

    def test_a_lost_call_goes_back_to_the_room(self):
        """ls_next never comes back without the run's bundle (test_lsnet): a step has no way to play on alone."""
        src = hook_src()
        self.assertIn("#define LS_DROP_RESETS", src)
        self.assertIn("    ls_next();\n    take();", body(src, "static void __attribute__((noinline)) step_with(ls_pad pad)"))

    def test_a_run_is_after_slsynch(self):
        b = body(src := hook_src(), "void hook_synch(void)")
        self.assertLess(b.index("SYNCH();"), b.index("step();"))

    def test_the_clock_moves_by_frames(self):
        """In a session NOW advances by the frame's nominal fields, never by the vblank count."""
        b = body(hook_src(), "static void limit(long fields)")
        self.assertIn("NOW = PREV + fields;", b)
        self.assertNotIn("NOW = VBLANKS", b)
        self.assertIn("limit(3 + PLAY_ADJ);", body(hook_src(), "void hook_limit_play(void)"))
        self.assertIn("limit(1 - MENU_ADJ);", body(hook_src(), "void hook_limit_menu(void)"))

    def test_arm_starts_the_clock_at_zero_and_seeds_rand(self):
        b = body(hook_src(), "static void __attribute__((noinline)) arm(void)")
        self.assertIn("G.clock = NOW = PREV = IDLE_STAMP = 0;", b)
        self.assertIn("*(volatile unsigned long *)(RAND_REENT + 48) = G.seed;", b)
        self.assertIn("*(volatile unsigned long *)CLOCK_LIT = (unsigned long)&G.clock;", b)

    def test_no_attract_online(self):
        """The menus' idle stamp never lets NOW pass it by the attract's 0x708."""
        src = hook_src()
        self.assertLess(int(re.search(r"#define IDLE_MAX\s+(0x[0-9A-F]+)", src).group(1), 16), 0x708)
        self.assertIn("if (NOW - IDLE_STAMP > IDLE_MAX)", body(src, "void hook_limit_menu(void)"))

    def test_a_movie_never_waits(self):
        """A movie steps a run only when its bundle is in, at most once a field, and never calls the wait."""
        b = body(hook_src(), "static long movie_pad(long (*stock)(void))")
        self.assertNotIn("ls_next", b)
        self.assertNotIn("ls_wait", b)
        i = b.index("    if (G.stopped || now == G.field || !ls_ask(now))\n        return 0;\n")
        self.assertLess(i, b.index("    take();\n"))

    def test_a_session_arms_before_its_first_movie(self):
        """The boot movies are the first thing the game shows: bundles exist from the first one's first poll, so either
        player's Start skips it on every console. Nothing else arms, and with no session every movie is the stock one."""
        src = hook_src()
        self.assertEqual(src.count("        arm();"), 1)
        b = body(src, "long hook_movie(long a")
        self.assertLess(b.index("    if (S.seats && !S.armed)\n        arm();\n"), b.index("MOVIE_PLAY("))
        self.assertIn("    if (!S.armed)\n        return stock();\n", body(src, "static long movie_pad(long (*stock)(void))"))

    def test_a_skip_is_every_consoles(self):
        """The game asks after a boot movie whether Start was down at its last poll (then no more of them): every console
        answers from the session's pads, also one whose own movie had ended before the press."""
        b = body(hook_src(), "long hook_movie(long a")
        loop = b[b.index("    do {\n"):b.index("    } while (more);\n")]
        self.assertLess(loop.index("step_with(LS_PAD_SYNC);"), loop.index("        G.stopped |= POLL_A();\n"))
        self.assertIn("    MOVIE_PADS[0] = G.stopped;\n", b[b.index("    } while (more);\n"):])
        self.assertIn("    return G.stopped = stock();", body(hook_src(), "static long movie_pad(long (*stock)(void))"))

    def test_a_movie_asks_for_its_bundle(self):
        """ls_ask (test_lsnet's MovieAsk) after the run's pad is offered, on a clock that counts while the run is held."""
        b = body(hook_src(), "static long movie_pad(long (*stock)(void))")
        self.assertLess(b.index("        ls_offer();\n"), b.index("ls_ask(now)"))
        self.assertLess(b.index("    now = VBLANKS;\n"), b.index("ls_ask(now)"))

    def test_a_dead_uart_is_a_lost_call(self):
        """lsnet's bound on the UART's read loops (test_lsnet's cases), as the other hooks set it."""
        self.assertIn("#define LS_LSR_GONE 120 ", hook_src())

    def test_a_movie_ends_together(self):
        b = body(hook_src(), "long hook_movie(long a")
        self.assertIn("step_with(LS_PAD_SYNC);", b)
        self.assertIn("more |= S.q[(S.run - 1) % LS_QN][k] < LS_PAD_ABSENT;", b)
        self.assertIn("} while (more);", b)
        self.assertIn("#define LS_SENDS_SYNC", hook_src())

    def test_no_bundle_has_all_four_buttons(self):
        """bc_game has no filter for them: ls_send drops the Start of every seat's pad (test_lsnet), unless the game keeps
        the four or plays alone (the helper then puts a kept Start back)."""
        for o in ("LS_ABCS_PLAY", "LS_ACTIVE", "LS_LEAVE_OWN"):
            self.assertNotIn(o, hook_src())
        text = (HERE.parent / "common" / "lsnet.h").read_text()
        self.assertIn("#if !defined(LS_LEAVE_OWN) && !defined(LS_ACTIVE)\n    if ((b & 0x0F) == 0x0F\n"
                      "#ifdef LS_SENDS_SYNC\n        && b != 0xFF ", text)     # FF: all four directions too, no pad's

    def test_resets_leave_in_a_session(self):
        b = body(hook_src(), "static void hook_reset(void)")
        self.assertIn("if (S.seats)\n        ls_sysres();", b)
        self.assertIn("ls_leave_watch((local_pad() & LS_LEAVE) == LS_LEAVE);", body(hook_src(), "void hook_vbl(void)"))

    def test_the_boot_wait_takes_an_analog_pad_in_a_session(self):
        """The game's first screens wait for a pad in port 1 (0x0020B078: id 0x02 or 0x15) and refuse any other device
        (0x002107D4), with no frame step and before the first movie, where the session arms: on the console's real
        table a 3D pad in analog mode (0x16) held a session's console there for ever (two Saturns, 2026-12-23; Beetle,
        2026-12-24). In a session the vblank puts the session's table (every seat a digital pad) in place once 2NDPROG's
        last literal of SGL's table is loaded: low RAM before that is not ours, and the file loads upwards. Never
        without a session: offline the disc is the stock game."""
        src = hook_src()
        b = body(src, "void hook_vbl(void)")
        self.assertIn("    if (S.seats && *(volatile unsigned long *)per_lit[NPER - 1] == SGL_PER)\n        table();\n", b)
        self.assertLess(b.index("GAME_VBL();"), b.index("table();"))
        lits = [int(x, 16) for x in re.findall(r"0x[0-9A-F]+", re.search(r"per_lit\[NPER\] = \{([^}]*)\}", src).group(1))]
        self.assertEqual(lits[-1], max(x for x in lits if x < 0x06000000))       # 2NDPROG's, in low RAM
        self.assertEqual(src.count("table();"), 2)
        a = body(src, "static void __attribute__((noinline)) arm(void)")         # the second net: a literal loaded
        self.assertLess(a.index("    table();\n"), a.index("ls_arm();"))          # late or again is right from arming

    def test_boot_moves_save_and_text2_before_zeroing(self):
        b = body(hook_src(), "void hook_boot(void)")
        save, t2 = b.index("(unsigned long *)SAVE_FROM"), b.index("for (to = text2; to < text2_end; )")
        zero_hi = b.index("zero((unsigned long *)0x060572E0")
        self.assertLess(save, zero_hi)
        self.assertLess(t2, zero_hi)
        self.assertIn("LS_SAVE->magic = 0;", b)

    def test_boot_calls_no_text2_code(self):
        """.text2 is copied by hook_boot: nothing it calls may live there."""
        src = hook_src()
        t2 = set(re.findall(r"^T2 [^(]*?(\w+)\(", src, re.M))
        b = body(src, "void hook_boot(void)")
        self.assertEqual([f for f in t2 if f + "(" in b], [])


@unittest.skipUnless(CUE, "needs BC_CUE (the retail Redump image)")
class Retail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mkdisc import Track, find, parse_cue
        cue = Path(CUE)
        t1 = Track(cue.parent / parse_cue(cue)[0])
        pvd = t1.user(16)
        root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
        cls.files = {n: t1.extent(*find(t1, *root, n)[2:4]) for n in ("1STPROG.BIN", "2NDPROG.BIN")}

    def word(self, addr):
        name, base = ("1STPROG.BIN", 0x06004000) if addr >= 0x06000000 else ("2NDPROG.BIN", 0x00200100)
        return struct.unpack(">I", self.files[name][addr - base:addr - base + 4])[0]

    def test_table_literals_are_sgls(self):
        lits = re.search(r"per_lit\[NPER\] = \{([^}]*)\}", hook_src()).group(1)
        for a in re.findall(r"0x[0-9A-F]+", lits):
            self.assertEqual(self.word(int(a, 16)), 0x0600C5A0, a)

    def test_the_boot_checks_read_the_table_by_the_literals(self):
        """0x0020B078, the wait's test: extu.b r1,r0; cmp/eq #2,r0; bt (a pad); cmp/eq #21,r0; bf (the next connector)."""
        self.assertEqual(self.word(0x0020B082), 0x601C8802)
        self.assertEqual(self.word(0x0020B086), 0x89018815)
        self.assertEqual(self.word(0x0020B0A0), 0x0600C5A0)
        self.assertEqual(self.word(0x0020E348), 0x0020B078)     # the first screen's loop calls it
        self.assertEqual(self.word(0x0020E600), 0x002107D4)     # and the scan that refuses a device, by the next literal
        self.assertEqual(self.word(0x00210828), 0x0600C5A0)

    def test_clock_literal(self):
        self.assertEqual(self.word(int(re.search(r"#define CLOCK_LIT (0x[0-9A-F]+)", hook_src()).group(1), 16)),
                         0x0605A818)

    def test_text2_fits_the_last_sector(self):
        n = len(self.files["1STPROG.BIN"])
        self.assertEqual(n, 340704)
        self.assertGreaterEqual(-(-n // 2048) * 2048 - n, 1312)

    def test_the_release_boot_enters_the_loader(self):
        """The online-disc layout's system IP: the BIOS's first read and the IP's own last jsr both go to LOADER.BIN (the
        first build left the jsr on the game's entry: a SEGA logo forever)."""
        if not (HERE / "build" / "hook.bin").exists():
            self.skipTest("no build/hook.bin")
        from mkdisc import Track, parse_cue
        out = tempfile.mkdtemp(prefix="bc-")
        try:
            subprocess.run([sys.executable, str(HERE / "mkbc.py"), CUE, out, "--name", "T"], check=True,
                           stdout=subprocess.DEVNULL)
            cue = Path(out, "T.cue")
            t = Track(cue.parent / parse_cue(cue)[0])
            ip = t.user(0) + t.user(1)
            self.assertEqual(struct.unpack(">I", ip[0xF0:0xF4])[0], 0x00280000)
            self.assertEqual(struct.unpack(">I", ip[0xFE0:0xFE4])[0], 0x00280000)
            # The game's GFS sees only the root's first 40 records: every game file and directory is among them
            # (the first build put the online-disc entries first and SOUND fell out: LOW_MEM load failure, a crash).
            from mkdisc import records
            pvd = t.user(16)
            seen = [r[1] for r in records(t, struct.unpack("<I", pvd[158:162])[0],
                                          struct.unpack("<I", pvd[166:170])[0])][:40]
            for n in ("SOUND", "SSOUND", "THUMBS2", "VIEWS", "SINGLE75.AVS", "1STPROG.BIN"):
                self.assertIn(n, seen)
        finally:
            shutil.rmtree(out, ignore_errors=True)

    def test_mkbc_builds_both_layouts(self):
        if not (HERE / "build" / "hook.bin").exists():
            self.skipTest("no build/hook.bin")
        for extra in ([], ["--plain"]):
            out = tempfile.mkdtemp(prefix="bc-")
            r = subprocess.run([sys.executable, str(HERE / "mkbc.py"), CUE, out] + extra, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, universal_newlines=True)
            self.assertEqual(r.returncode, 0, r.stdout)
            shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
