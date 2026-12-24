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


class Checks(cases.Checks, cases.Seed, unittest.TestCase):
    EDITS, BASE, HOOK_C = EDITS, mkfm.GAME_BASE, (HERE / "hook.c").read_text()


if __name__ == "__main__":
    unittest.main()
