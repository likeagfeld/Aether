#!/usr/bin/env python3
"""mksexy: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import re
import unittest
from pathlib import Path

import mksexy

HOOK = (Path(__file__).resolve().parent / "hook.c").read_text()


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        places = [a for a, _, _ in mksexy.LITS] + [a for a, _ in mksexy.SESSION]
        self.assertEqual(len(places), len(set(places)))
        self.assertTrue(all(a % 4 == 0 and mksexy.EXE_BASE <= a < mksexy.EXE_BASE + mksexy.EXE_SIZE for a in places))

    def test_another_program_is_refused(self):
        with self.assertRaises(SystemExit):
            mksexy.patch_lits(bytearray(mksexy.EXE_SIZE), mksexy.EXE_BASE, mksexy.LITS,
                              {n: mksexy.HOOK_BASE for _, _, n in mksexy.LITS})

    def test_the_builder_checks_every_place_hook_boot_changes(self):
        boot = HOOK[HOOK.index("void hook_boot"):]
        checked = {a for a, _ in mksexy.SESSION} | set(mksexy.SESSION_W)
        named = {int(x, 16) for x in re.findall(r"0x060[0-2][0-9A-F]{4}|0x0605[0-9A-F]{4}|0x06062[0-9A-F]{3}", boot)}
        self.assertEqual(named, checked)

    def test_the_fresh_save_is_open(self):
        for off, old, new in mksexy.UNLOCK:
            self.assertEqual(len(old), len(new))
            self.assertFalse(any(off <= a - mksexy.EXE_BASE < off + len(old) for a, _, _ in mksexy.LITS))

    def test_nothing_lies_where_aethers_return_code_is(self):
        self.assertGreater(mksexy.HOOK_BASE, 0x06002D48)

    def test_the_saves_names_are_as_long(self):
        self.assertEqual(len(mksexy.SAVE[1]), len(mksexy.SAVE[2]))


if __name__ == "__main__":
    unittest.main()
