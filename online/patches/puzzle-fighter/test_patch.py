#!/usr/bin/env python3
"""mkspf: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mkspf


class Patch(unittest.TestCase):
    PARTS = ((mkspf.LITS, mkspf.EXE_BASE, mkspf.EXE_SIZE), (mkspf.MAIN_LITS, mkspf.MAIN_BASE, 0x40000))

    def test_no_place_is_named_twice(self):
        for lits, base, size in self.PARTS:
            places = [a for a, _, _ in lits]
            self.assertEqual(len(places), len(set(places)))
            self.assertTrue(all(a % 4 == 0 and base <= a < base + size for a in places))

    def test_another_program_is_refused(self):
        for lits, base, size in self.PARTS:
            with self.assertRaises(SystemExit):
                mkspf.patch_lits(bytearray(size), base, lits, {n: 0x06080000 for _, _, n in lits})

    def test_nothing_new_lies_where_aethers_return_code_is(self):
        self.assertFalse([a for _, a, _ in mkspf.LITS + mkspf.MAIN_LITS if 0x06002800 <= a < 0x06002D48])

    def test_the_saves_names_are_as_long(self):
        self.assertEqual(len(mkspf.SAVE[1]), len(mkspf.SAVE[2]))


if __name__ == "__main__":
    unittest.main()
