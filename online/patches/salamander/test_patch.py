#!/usr/bin/env python3
"""mksala: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import re
import unittest
from pathlib import Path

import mksala

HERE = Path(__file__).resolve().parent
HOOK = (HERE / "hook.c").read_text()
IDS = {"A.BIN": "MENU", "SALA/S_SALA1.BIN": "SALA", "SALA/S_LIFE.BIN": "LIFE", "SALA2/SALA2.BIN": "SALA2"}
GUARD = 0x06002800, 0x06002D48          # Aether's return code


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        for name, (base, size, lits, save, session) in mksala.PROGRAMS.items():
            places = [a for a, _, _ in lits] + [a for a, _ in session]
            self.assertEqual(len(places), len(set(places)), name)
            self.assertTrue(all(a % 4 == 0 and base <= a < base + size for a in places), name)

    def test_another_program_is_refused(self):
        sym = {n: 0x002FDC00 for p in mksala.PROGRAMS.values() for _, _, n in p[2]}
        for name, program in mksala.PROGRAMS.items():
            for size in (program[1], program[1] + 4):
                with self.assertRaises(SystemExit):
                    mksala.change(bytearray(size), program, sym)

    def test_the_builder_checks_every_place_the_hook_changes(self):
        table = HOOK[HOOK.index("SESSION[] = {"):]
        named = set(re.findall(r"\{ (\w+), 0x([0-9A-F]{8}),", table[:table.index("};")]))
        checked = {(IDS[n], "%08X" % a) for n, p in mksala.PROGRAMS.items() for a, _ in p[4]}
        self.assertEqual(named, checked)

    def test_the_fresh_save_is_open(self):
        self.assertEqual(set(mksala.UNLOCK), set(IDS))
        for name, pokes in mksala.UNLOCK.items():
            base, size, lits = mksala.PROGRAMS[name][:3]
            for a, old, new in pokes:
                self.assertEqual(len(old), len(new))
                self.assertTrue(base <= a < base + size)
                self.assertFalse(any(b <= a < b + 4 for b, _, _ in lits))

    def test_the_hook_stays_out_of_aethers_return_code(self):
        self.assertGreaterEqual(mksala.HOOK_BASE, GUARD[1])
        self.assertLessEqual(mksala.HOOK_BASE + 0x2000, mksala.MENU_FIRST)
        self.assertIn("#define LS_GUARD_PREP() igr_put()", HOOK)        # the games lie over it: put back for a leave

    def test_a_lost_call_goes_back_to_the_room(self):
        self.assertRegex(HOOK, r"(?m)^#define LS_DROP_RESETS")

    def test_the_saves_names_are_as_long(self):
        self.assertEqual(len(mksala.SAVE[0]), len(mksala.SAVE[1]))


if __name__ == "__main__":
    unittest.main()
