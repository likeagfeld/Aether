#!/usr/bin/env python3
"""The hook in Beetle against the helper's own feed and relay (rig/lsharness.py, one process per run).

  HARNESS=1 ./build.sh && ASTAL_CUE="Astal (USA) (3S).cue" /usr/bin/python3 -m unittest -v test_hook
(skipped without ASTAL_CUE or the kit; two consoles against each other: rig/twocon.py ast, NOTES.md)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "rig"))
from kit import kit  # noqa: E402
import lsharness  # noqa: E402

CUE = os.environ.get("ASTAL_CUE")
RUNS = 6000                         # the opening skipped, the title, GAME START, stage 1-1 with both players


@unittest.skipUnless(CUE and (kit() / ".venv/bin/python").exists() and (HERE / "build-harness/hook.bin").exists(),
                     "needs ASTAL_CUE, the kit and HARNESS=1 ./build.sh")
class Hook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cue = lsharness.plain_disc("ast", CUE, tempfile.mkdtemp(prefix="ast-plain-"))

    def check(self, st, runs):
        self.assertGreaterEqual(st["run"], runs)
        self.assertEqual((st["up_bad"], st["aux"]["rx_bad"], st["naks"]), (0, 0, 0))

    def test_stage_1_1_is_played_and_the_free_memory_stays_free(self):
        """An address pattern in the RAM no program names, from the session's start: unchanged."""
        st = lsharness.run("ast", self.cue, "--runs", RUNS, "--scripted", "--canary", "060F9000:060FE000", "--canary-late",
                           "--peek", "060DBB82:8")
        self.check(st, RUNS)
        self.assertEqual(st["peek_060dbb82"][:8], "00050002")           # the main loop in a stage
        self.assertEqual(st["canary_changed"], [])

    def test_a_slow_line_loses_no_pad(self):
        st = lsharness.run("ast", self.cue, "--runs", 1500, "--rare", "--jitter", 0.3)
        self.check(st, 1500)
        self.assertEqual(st["pad_bad"], 0, st["first_bad"])

    def test_a_leave_in_the_stage_enters_aethers_code(self):
        """The stage's program is over 0x06002800 by then; the guard stand-in checks the seal."""
        st = lsharness.run("ast", self.cue, "--runs", RUNS, "--scripted", "--plant", "stub", "--press", "%d:0:60" % (RUNS - 500),
                           "--peek", "060003F8:4")
        self.assertIsNotNone(st["left"])
        self.assertEqual(bytes.fromhex(st["peek_060003f8"]), b"STUB")   # SRES: the seal was broken, the console reset


if __name__ == "__main__":
    unittest.main()
