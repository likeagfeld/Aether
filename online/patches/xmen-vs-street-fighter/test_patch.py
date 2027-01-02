#!/usr/bin/env python3
"""The places hook_main and hook_boot change, against the stock program when XVSF_RAM names a dump of high RAM in a fight, and mkxvsf.
  /usr/bin/python3 -m unittest test_patch"""
import os
import re
import struct
import unittest
from pathlib import Path

import mkxvsf

SRC = (Path(__file__).resolve().parent / "hook.c").read_text()
DEF = {n: int(v, 16) for n, v in re.findall(r"#define (\w+) +(0x[0-9A-F]{8})\b", SRC)}
TABLE = SRC[SRC.index("edits[] = {"):SRC.index("};", SRC.index("edits[] = {"))]
EDITS = [(int(a, 16), DEF[w] if w in DEF else int(w, 16)) for a, w in re.findall(r"\{ (0x[0-9A-F]{8}), (\w+), ", TABLE)]


class Patch(unittest.TestCase):
    def test_every_edit_is_read(self):
        self.assertEqual(len(EDITS), TABLE.count("{ 0x"))

    def test_no_place_is_named_twice(self):
        places = [a for a, _ in EDITS]
        self.assertEqual(len(places), len(set(places)))
        self.assertTrue(all(a % 4 == 0 and 0x06008000 <= a < 0x060AC000 for a in places))

    def test_the_jobs_calls_in_the_assembler_are_the_ones_in_the_table(self):
        for n in ("JOB_MAKE", "JOB_COPY", "JOB_ASK"):
            self.assertIn(".long 0x%08X" % DEF[n], SRC)

    def test_the_hook_lies_in_the_boot_program(self):
        ld = (Path(__file__).resolve().parent / "hook.ld").read_text()
        end = mkxvsf.EXE_BASE + mkxvsf.EXE_SIZE
        self.assertIn("_text2 = .;", ld[ld.index(". = 0x%08X;" % end):])
        self.assertLess(mkxvsf.SAVE_NAME, 0x0600E500)

    @unittest.skipUnless(os.environ.get("XVSF_RAM"), "XVSF_RAM: 1 MB from 0x06000000")
    def test_the_stock_program_has_those_words(self):
        ram = Path(os.environ["XVSF_RAM"]).read_bytes()
        for at, was in EDITS + [(DEF["BOOT_JUMP"], DEF["GAME_ENTRY"]), (0x06009848, 0x06000354), (0x060099F0, 0x06000354),
                                (0x06009830, 0x06000358)]:
            self.assertEqual(struct.unpack_from(">I", ram, at - 0x06000000)[0], was, "%08X" % at)


if __name__ == "__main__":
    unittest.main()
