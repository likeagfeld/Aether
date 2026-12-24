#!/usr/bin/env python3
"""mkfm.py's edits of 1ST_READ.DAT, run on the host SH-2 (common/tests/fightcode_cases.py).

  /usr/bin/python3 -m unittest -v test_mkfm        (needs a host cc)
  /usr/bin/python3 prove_fail.py                   (every mutation must fail)"""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common" / "tests"))
import fightcode_cases as cases  # noqa: E402
import mkfm  # noqa: E402

EDITS = mkfm.edits({"_G": cases.OWN})


@unittest.skipUnless(cases.LIB, "no host cc")
class Fight(cases.Walls, cases.Spheres, cases.Random, unittest.TestCase):
    EDITS = EDITS
    P1, P2, COLI = 0x060654D8, 0x060672D8, 0x06069118
    WALLS, WALL_REGS = (0x0601F5DE, 0x0601F5F0, 0x0601F61E, 0x0601F618), {12: P1, 13: P2, 14: COLI}
    SPHERES = (0x06004A6A, 0x06004A78, 0x0600476C)
    SLRANDOM = 0x0605B6F8


class Checks(cases.Checks, cases.Seed, unittest.TestCase):
    EDITS, BASE, HOOK_C = EDITS, mkfm.GAME_BASE, (HERE / "hook.c").read_text()


if __name__ == "__main__":
    unittest.main()
