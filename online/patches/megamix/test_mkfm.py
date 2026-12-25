#!/usr/bin/env python3
"""mkfm.py's edits of 1ST_READ.DAT, run on the host SH-2 (common/tests/fightcode_cases.py).

  /usr/bin/python3 -m unittest -v test_mkfm        (needs a host cc; FM_CUE=<the disc's cue> adds the game's own hit test)
  /usr/bin/python3 prove_fail.py                   (every mutation must fail)"""

import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common" / "tests"))
import apart_cases  # noqa: E402
import fightcode_cases as cases  # noqa: E402
import mkfm  # noqa: E402

EDITS = mkfm.edits({"_G": cases.OWN})


@unittest.skipUnless(cases.LIB, "no host cc")
class Fight(cases.Walls, cases.Spheres, cases.OwnRows, cases.WholeHits, cases.Random, unittest.TestCase):
    EDITS = EDITS
    P1, P2, COLI = 0x060654D8, 0x060672D8, 0x06069118
    WALLS, WALL_REGS = (0x0601F5DE, 0x0601F5F0, 0x0601F61E, 0x0601F618), {12: P1, 13: P2, 14: COLI}
    SPHERES = (0x06004A6A, 0x06004A78, 0x0600476C)
    ROWS, RADII, COLUMNS, RESULT = 0x060E1134, 0x06008AE8, 0x060E10DC, 0x06069A74
    FIRST_ROWS, SECOND, MERGE = (80, 84), (0x06007DCC, 0x06007E40), (0x06007D44, 0x06007D4A)
    SLRANDOM = 0x0605B6F8


@unittest.skipUnless(cases.LIB, "no host cc")
@unittest.skipUnless(os.environ.get("FM_CUE"), "needs FM_CUE")
class HitsOfTheDisc(cases.TwoSh2s, unittest.TestCase):
    EDITS, BASE, SEEDS = EDITS, mkfm.GAME_BASE, 150
    ROWS, COLUMNS, RADII, RESULTS = 0x060E1134, 0x060E10DC, (0x06008A90, 0x06008AE8), (0x06069A74, 0x06069A78, 0x06069AA4)
    FIRST, SECOND_PASS, WAIT, IN_OR = (0x06007C00, cases.sh2cpu.RETURN), 0x06007D00, 0x06007D20, 0x06007F84
    STATE = ((0x060E11E4, 0x060E1604, 0x5000), (0x06069138, 0x06069148, 0), (0x06069A84, 0x06069A8C, 0))
    FLAGS, MODE = (Fight.P1, Fight.P2), Fight.COLI + 12

    @classmethod
    def setUpClass(cls):
        cls.GAME = bytes(mkfm.Disc(os.environ["FM_CUE"]).file(mkfm.GAME_FILE)[1])


@unittest.skipUnless(cases.LIB, "no host cc")
class Apart(apart_cases.Apart, unittest.TestCase):
    APART, LABELS, GAME, SIZE = mkfm.APART, mkfm.APART_LABELS, mkfm.STEPS, 0x1E00
    # From the code, and from fights run on two host SH-2s.
    READS = (0x4, 0xC, 0x14, 0x2E, 0x50, 0x52, 0x70, 0xE0, 0xE4, 0xE8, 0xF8, 0xFC, 0x100, 0x56C, 0x65D, 0x65E, 0x19BC, 0x19C0,
             0x19C4, 0x19C8, 0x19CC, 0x19D0, 0x19D4, 0x19D8, 0x19DC, 0x19E0, 0x19E4, 0x19E8, 0x19EC, 0x19F0, 0x19F4, 0x19F8,
             0x19FC, 0x1A04, 0x1A06, 0x1A08, 0x1A0C, 0x1A0E, 0x1A29)
    WRITES = (0x20, 0x28, 0x65E)                         # 0x060105B2/B4, 0x0600FD70
    LOOK = (0xF8, 0xFC, 0x100, 0x103)
    HEAP, WINDOWS = (0x0606C770, 0x0606E770), 0x4C0


@unittest.skipUnless(cases.LIB, "no host cc")
class Kept(apart_cases.Kept, unittest.TestCase):
    """The start-up (0x06020404) resets the text windows' heap and fills it with zeros."""

    EDITS, HEAP, WINDOWS, HEAP_TOP = EDITS, Apart.HEAP, Apart.WINDOWS, 0x0606C768
    START_UP = {0x0600CC88: "4F22 D008 D108 2102 E000 D108 2102 D405 E500 9605 D006 400B 0009 4F26 000B 0009 2000 0000 0606 C770"
                            "0606 C768 0606 C76C 0600 4084",
                0x06004084: "346C 4609 4610 8FFD 2456 000B 0009"}

    def test_the_windows_part_of_the_heap_is_still_cleared(self):
        self.assertEqual(self.test_the_start_up_leaves_every_edit_as_written().word(self.HEAP[0]), 0)


@unittest.skipUnless(cases.LIB, "no host cc")
@unittest.skipUnless(os.environ.get("FM_CUE"), "needs FM_CUE")
class KeptOnTheDisc(Kept):
    @classmethod
    def setUpClass(cls):
        game = mkfm.Disc(os.environ["FM_CUE"]).file(mkfm.GAME_FILE)[1]
        cls.START_UP = {**Kept.START_UP, mkfm.GAME_BASE: game.hex()}


@unittest.skipUnless(cases.LIB, "no host cc")
class StateCheck(unittest.TestCase):
    """The state check covers both fighters in a fight."""

    def check(self, words):
        c = cases.sh2cpu.Cpu(cases.LIB)
        at, _, new = mkfm.EDITS[-1]
        c.put(at, bytes.fromhex(new))
        for a, v in words.items():
            c.set_word(a, v)
        for i in range(8, 15):
            c.s.r[i] = i
        c.s.r[15], c.s.pr, c.s.pc = cases.STACK, cases.sh2cpu.RETURN, at
        c.run()
        self.assertEqual(tuple(c.s.r[8:16]), tuple(range(8, 15)) + (cases.STACK,))
        return c.s.r[0]

    def test_it_sums_what_the_hook_did_and_in_a_fight_both_fighters(self):
        base = {0x060FFF3C: 0x89ABCDEF, 0x060E1070: 0x1234}
        for mode in (0, 7, 8, 9):
            words = dict(base)
            words[0x060E105C] = mode
            want = 0x89ABCDEF ^ 0x1234 ^ mode << 24
            for p, times in zip(mkfm.FIGHTERS, (1, 3)):
                for k, off in enumerate((0xC, 0x14, 0x50)):
                    words[p + off] = 0x01010101 * (3 + k) + times
                    if mode == 8:
                        want += times * words[p + off]
            self.assertEqual(self.check(words), want & 0xFFFFFFFF, mode)

    def test_the_hook_calls_it_there_and_it_reads_past_the_cache(self):
        self.assertIn("#define FIGHT_STATE ((unsigned long (*)(void))0x%08X)" % mkfm.STATE_AT, (HERE / "hook.c").read_text())
        self.assertIn("    unsigned long v = FIGHT_STATE();\n", (HERE / "hook.c").read_text())
        for p in mkfm.FIGHTERS:
            self.assertIn("%08x" % (p + 0x20000000), mkfm.EDITS[-1][2])
        self.assertGreater(mkfm.STATE_AT, mkfm.APART[-1][0] + len(mkfm.APART[-1][2]) // 2)
        self.assertLess(mkfm.STATE_AT + len(mkfm.EDITS[-1][2]) // 2, mkfm.STEPS["copies"][0] + 0x19B0)


class Checks(cases.Checks, cases.Seed, unittest.TestCase):
    EDITS, BASE, HOOK_C = EDITS, mkfm.GAME_BASE, (HERE / "hook.c").read_text()


if __name__ == "__main__":
    unittest.main()
