#!/usr/bin/env python3
"""The hook's rules (host_test.c over ast_logic.h and ast_gate.h), its entries in the tools and the helper, and its
addresses against the retail files.

  /usr/bin/python3 -m unittest -v test_astal        (from patches/astal; Logic and Gate need a host cc)
  ASTAL_CUE="Astal (USA) (3S).cue" /usr/bin/python3 -m unittest -v test_astal      (+ the retail files)
  /usr/bin/python3 prove_fail.py                    (every mutation must fail its test)
test_session.py runs the built hook, two consoles in one session."""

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
for _d in (REPO / "helper", REPO / "tools", HERE.parent / "common", HERE):
    sys.path.insert(0, str(_d))
import mkastal  # noqa: E402
import sbhelper as sb  # noqa: E402

START, ABCS = 0x0800, 0x0F00
CUE = os.environ.get("ASTAL_CUE")
LOAD, SCENE, VOICE, PAUSE, IDLE = range(5)
SYNC, ABSENT = 0xFFFF, 0xFFFE


def text(name):
    return (HERE / name).read_text().replace("\r\n", "\n")


def define(name, src=None):
    return int(re.search(r"^#define %s\s+[^0\n]*(0x[0-9A-Fa-f]+|\d+)" % name, src or text("hook.c"), re.M).group(1), 0)


class Host(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()
        cc = subprocess.run([shutil.which("cc"), "-std=c99", "-O1", "-Wall", "-Wextra", "-Werror", "-o", cls.tmp + "/t",
                             str(HERE / "host_test.c")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        assert cc.returncode == 0, cc.stdout
        cls.p = subprocess.Popen([cls.tmp + "/t"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True)

    @classmethod
    def tearDownClass(cls):
        cls.p.stdin.close()
        cls.p.stdout.close()
        cls.p.wait()
        shutil.rmtree(cls.tmp)

    def do(self, *words):
        self.p.stdin.write(" ".join(w if isinstance(w, str) else "%x" % w for w in words) + "\n")
        self.p.stdin.flush()
        return self.p.stdout.readline().strip()


class Pads(Host):
    def local(self, port1, port2=(0, 0, 0xFF, 0xFF), in1=1, in2=0):
        return int(self.do("local", *port1, *port2, 0xF1, in1, 0xF1, in2), 16)

    def test_a_pad_is_taken_as_the_game_takes_it(self):
        for kind in range(256):
            want = 0x8480 if kind in (0x00, 0x10, 0x30) else 0
            self.assertEqual(self.local((kind, 2, 0x7B, 0x7F)), want, "kind %02X" % kind)

    def test_the_second_port_serves_when_the_first_has_no_pad(self):
        two = (0, 2, 0xFB, 0xFF)
        self.assertEqual(self.local((0, 0, 0, 0), two, 0, 1), 0x0400)
        self.assertEqual(self.local((0x20, 2, 0, 0), two, 1, 1), 0x0400)         # a mouse in the first
        self.assertEqual(self.local((0, 2, 0xFF, 0xFF), two, 1, 1), 0)
        self.assertEqual(self.local((0, 0, 0, 0), two, 0, 0), 0)

    def test_no_pad_is_ever_a_message_of_ours(self):
        for lo in range(256):
            for hi in (0, 0x07, 0xFF, 0xCF, 0xDF, 0xEF, 0x8F):
                v = self.local((0, 2, hi, lo))
                self.assertFalse(v & 7)
                self.assertNotEqual(v & 0x3000, 0x3000)
                for bits in range(7):
                    self.assertNotIn(v | bits, (SYNC, ABSENT))

    def test_the_game_gets_a_digital_pad_that_is_always_there(self):
        for pad in (0, 0x8000, 0x0400, 0xFFF8 & ~0x3800, 0x0078, SYNC, ABSENT, 0x0407):
            want = 0 if pad >= ABSENT else pad & 0xFFF8
            self.assertEqual(self.do("put", pad), "0002%04x" % (~want & 0xFFFF))

    def test_the_game_never_sees_its_own_reset(self):
        """0x060B09CC: A, B and C held and Start newly pressed, on either pad."""
        for extra in (0, 0x8000, 0x0010):
            self.assertEqual(self.do("put", ABCS | extra), "0002%04x" % (~(ABCS & ~START | extra) & 0xFFFF))


class Gate(Host):
    """Two consoles' gates with a pad's way from one to the other: what one says at a run is in the bundle DELAY on."""

    DELAY = 8

    def setUp(self):
        self.do("gate")
        self.said = [[], []]
        self.run_no = 0

    def step(self, asks, gone=()):
        """One run: each console's game asks its (question, own answer)s, then the exchange. [what each ask answered]"""
        out = [[self.do("ask", k, q, int(yes)) == "1" for q, yes in asks[k]] for k in (0, 1)]
        for k in (0, 1):
            self.said[k].append(0 if k in gone else int(self.do("say", k), 16))
        row = [s[self.run_no - self.DELAY] if self.run_no >= self.DELAY else 0 for s in self.said]
        for k in (0, 1):
            self.do("take", k, 2, row[0], row[1])
        self.run_no += 1
        return out

    def until(self, q, ready, gone=(), most=600):
        """Both ask q every run, console k's own answer yes from its run ready[k] on: the run it opened at."""
        for n in range(most):
            a = self.step([[(q, n >= ready[k])] for k in (0, 1)], gone)
            if any(any(x) for k, x in enumerate(a) if k not in gone):
                self.assertTrue(all(all(x) for k, x in enumerate(a) if k not in gone), "one console only, at run %d" % n)
                return n
        self.fail("question %d never opened" % q)

    def test_it_opens_at_one_run_once_every_console_says_yes(self):
        for q in range(5):
            for a, b in ((0, 0), (0, 40), (40, 0), (13, 90)):
                self.setUp()
                n = self.until(q, (a, b))
                self.assertEqual(n, max(a, b) + self.DELAY + 1)

    def test_an_answer_still_on_its_way_opens_no_later_question(self):
        for q in (LOAD, VOICE):
            self.until(q, (0, 0))
            for _ in range(4):
                self.assertGreaterEqual(self.until(q, (0, 30)), 30 + self.DELAY)

    def test_an_answer_that_wavers_holds_the_gate(self):
        """Scenery reads come and go: what a console says now counts, not what it said once."""
        for n in range(200):
            a = self.step([[(IDLE, n >= 20)], [(IDLE, n < 5 or n >= 100)]])
            if a[0][0]:
                break
        self.assertEqual(n, 100 + self.DELAY + 1)

    def test_two_questions_in_one_pass_are_answered_one_after_the_other(self):
        got = {}
        for n in range(200):
            a = self.step([[(q, True) for q in (SCENE, PAUSE) if q not in got] for _ in (0, 1)])
            self.assertEqual(a[0], a[1])
            for q, x in zip([q for q in (SCENE, PAUSE) if q not in got], a[0]):
                if x:
                    got[q] = n
            if len(got) == 2:
                break
        self.assertEqual(sorted(got), [SCENE, PAUSE])
        self.assertLess(got[SCENE], got[PAUSE])

    def test_a_question_asked_now_and_then_opens_too(self):
        for n in range(300):
            ask = n % 40 == 0
            a = self.step([[(VOICE, True)] if ask else [] for _ in (0, 1)])
            if ask and a[0][0]:
                self.assertTrue(a[1][0])
                return
        self.fail("never opened")

    def test_a_question_nobody_asks_any_more_frees_the_next(self):
        for _ in range(20):
            self.step([[(LOAD, False)]] * 2)
        self.assertLess(self.until(PAUSE, (0, 0)), 64 + 3 * self.DELAY)

    def test_a_player_who_left_holds_nobody(self):
        self.assertLess(self.until(LOAD, (30, 0), gone=(1,)), 30 + 120 + 2 * self.DELAY)

    def test_one_seat_alone_opens_on_its_own_word(self):
        for n in range(40):
            a = self.do("ask", 0, LOAD, 1)
            if a == "1":
                break
            bits = int(self.do("say", 0), 16)
            self.do("take", 0, 1, bits, 0)
        self.assertEqual(n, 1)

    def test_a_marker_says_nothing(self):
        for _ in range(3):                                  # a marker's low bits read as a yes at one turn of three
            self.do("ask", 0, LOAD, 1)
            bits = int(self.do("say", 0), 16)
            for pad in (SYNC, ABSENT):
                self.do("take", 0, 2, pad, pad)
                self.assertEqual(self.do("ask", 0, LOAD, 1), "0")
            self.do("take", 0, 2, bits, bits)
            self.assertEqual(self.do("ask", 0, LOAD, 1), "1")

    def test_any_order_of_asks_and_answers_stays_in_step(self):
        """Both games ask the same questions at the same runs; each console's own answers come at their own time."""
        r = random.Random(7)
        for _ in range(12):
            self.setUp()
            live = {}
            for n in range(400):
                for q in range(5):
                    if q not in live and r.random() < 0.02:
                        live[q] = [n + r.randrange(60), n + r.randrange(60)]
                asks = [q for q in sorted(live) if r.random() < 0.8]
                a = self.step([[(q, n >= live[q][k]) for q in asks] for k in (0, 1)])
                self.assertEqual(a[0], a[1], "run %d" % n)
                for q, x in zip(asks, a[0]):
                    if x:
                        self.assertGreaterEqual(n, max(live[q]))
                        del live[q]


class Tables(unittest.TestCase):
    def test_the_disc_the_helper_and_the_hook_agree(self):
        import mkonline
        g = mkonline.GAMES["SBASTAL"]
        self.assertEqual(g.md5, mkastal.RETAIL_MD5)
        self.assertEqual(g.args[g.args.index("--mailbox") + 1], "%08X" % (mkastal.MAILBOX + 4))
        self.assertNotIn("--save", g.args)                  # the game has no save
        self.assertFalse(g.retail)                          # in no release, and not in the feed, yet
        self.assertEqual(sb.ROOM_GAME_IDS[int(mkonline.pinned_id("SBASTAL"), 16)], mkastal.TITLE)
        self.assertEqual(mkonline.TITLES["SBASTAL"], mkastal.TITLE)
        self.assertEqual(define("MAILBOX"), mkastal.MAILBOX)
        self.assertEqual(define("GAME_ENTRY"), mkastal.EXE_BASE)
        seats, wire = [(x[1], x[3]) for x in sb.ROOM_GAMES if x[0] == mkastal.TITLE][0]
        self.assertEqual((seats, wire), (define("LS_SEATS"), define("LS_PADW")))

    def test_the_rig_knows_it(self):
        sys.path.insert(0, str(REPO / "rig"))
        import lsharness
        g = lsharness.GAMES["ast"]
        self.assertEqual((g["dir"], g["hook_base"], g["mailbox"]), (HERE.name, mkastal.HOOK_BASE, mkastal.MAILBOX))
        self.assertEqual(g["mb"] | 0x20000000, define("LS_MB"))
        for run in range(9000):
            for seat in (0, 1):
                v = lsharness.ast_bits(run, seat)
                self.assertFalse(v & 7 or v & ABCS == ABCS or v >= ABSENT, (run, seat))

    def test_the_hook_sits_behind_the_program(self):
        ld = text("hook.ld")
        self.assertIn(". = 0x%08X;" % mkastal.HOOK_BASE, ld)
        self.assertIn("_hook_max = 0x%08X;" % mkastal.HOOK_MAX, ld)
        self.assertEqual(mkastal.EXE_BASE + mkastal.EXE_SIZE, mkastal.HOOK_BASE)

    def test_every_diverted_function_has_its_stock_words_checked(self):
        src = text("hook.c")
        table = src[src.index("stock[][2]"):src.index("static void divert")]
        body = src[src.index("static int patch_game(void)"):src.index("extern unsigned long bss_start")]
        for name in set(re.findall(r"\b([A-Z]+_(?:POLL|POST|LIT\d?))\b", body)):
            self.assertRegex(table, r"\{ %s[ ,+-]" % name)

    def test_aethers_return_code_is_the_one_it_keeps(self):
        igr = (REPO.parent / "menu" / "launcher" / "igr.h").read_text()
        self.assertEqual(define("IGR_HOME"), define("OM_IGR_STUB", igr))
        self.assertEqual(define("IGR_HOME") + 4 * define("IGR_LONGS"), define("OM_IGR_STUB_END", igr))
        self.assertEqual(define("IGR_SEAL"), define("OM_IGR_SEAL", igr))


@unittest.skipUnless(CUE, "needs ASTAL_CUE (the retail Redump image)")
class Retail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disc = mkastal.Disc(CUE)
        cls.exe = bytes(cls.disc.file(mkastal.EXE)[1])
        cls.stages = dict((r[1][:3], bytes(cls.disc.file(r[1])[1])) for r in cls.disc.entries()
                          if re.fullmatch(r"R\d\d\.BIN", r[1]))

    def at(self, a, n=4):
        return int.from_bytes(self.exe[a - mkastal.EXE_BASE:a - mkastal.EXE_BASE + n], "big")

    def test_every_word_the_hook_expects_is_there(self):
        import ast_sim
        for a, v in ast_sim.stock_words():
            self.assertEqual("%08X" % self.at(a), "%08X" % v, "%08X" % a)

    def test_the_patched_literals_have_one_reader_each(self):
        for name in ("FADE_LIT", "VBL_LIT", "PAD_LIT", "PER_LIT", "SCENE_LIT0", "SCENE_LIT1"):
            a = define(name)
            readers = [x for x in range(mkastal.EXE_BASE, a, 2) if self.at(x, 2) >> 12 == 0xD and
                       (x & ~3) + 4 + 4 * (self.at(x, 2) & 255) == a]
            self.assertEqual(len(readers), 1, name)
        for name, to in (("PAD", "PAD_READ"), ("FADE", "FADE_POST")):
            self.assertEqual(self.at(define(name + "_BSRF"), 2), 0x0303)        # bsrf r3
            self.assertEqual(define(name + "_BSRF") + 4 + self.at(define(name + "_LIT")), define(to))
        out = define("VBL_BASE") + self.at(define("VBL_LIT"))           # the vblank-out handler: a jump to VBL_OUT
        self.assertEqual(self.at((out & ~3) + 4 + 4 * (self.at(out, 2) & 0xFF)), define("VBL_OUT"))
        self.assertEqual(self.at(out + 2, 2), 0x432B)

    def test_nothing_on_the_disc_names_the_free_memory(self):
        end = mkastal.HOOK_BASE
        for r in self.disc.entries():
            if not r[1].endswith(".BIN") or re.search("CG|TGIN|TKIN|PIC|SCLMP", r[1]):
                continue
            b = bytes(self.disc.file(r[1])[1])
            for o in range(0, len(b) - 3, 4):
                v = struct.unpack_from(">I", b, o)[0]
                self.assertFalse(end <= v & 0xDFFFFFFF < 0x06100000, "%s+%X %08X" % (r[1], o, v))

    def test_the_bird_goes_back_after_the_same_count_in_every_stage(self):
        """0x0603EA2C in R11.BIN: at 1800 passes without a button the computer has the bird again (NOTES.md)."""
        self.assertEqual(len(self.stages), 25)
        for name, b in self.stages.items():
            at = [m.start() + 2 for m in re.finditer(b"\x63\xE1\x92.\x63\x3D\x33\x23\x8B", b, re.S) if not m.start() & 1]
            self.assertEqual(len(at), 1, name)
            lit = at[0] + 4 + 2 * b[at[0] + 1]
            self.assertEqual(int.from_bytes(b[lit:lit + 2], "big"), 1800, name)


if __name__ == "__main__":
    unittest.main()
