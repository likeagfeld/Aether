#!/usr/bin/env python3
"""mkstreet: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mkstreet as mk


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        for lits, base in ((mk.LITS, mk.EXE_BASE), (mk.MAPS_LITS, mk.MAPS_BASE)):
            places = [a for a, _, _ in lits]
            self.assertEqual(len(places), len(set(places)))
            self.assertEqual([a % 4 for a in places], [0] * len(places))
            self.assertTrue(all(a >= base for a in places))

    def test_no_literal_lies_in_the_code_written_over(self):
        for at, stock, _ in mk.ENTRIES:
            self.assertEqual((at % 4, len(bytes.fromhex(stock))), (0, 12))
            self.assertFalse([a for a, _, _ in mk.LITS if at - 4 < a < at + 12])

    def test_another_program_is_refused(self):
        for size, base, lits in ((mk.EXE_SIZE, mk.EXE_BASE, mk.LITS), (mk.MAPS_SIZE, mk.MAPS_BASE, mk.MAPS_LITS)):
            with self.assertRaises(SystemExit):
                mk.patch_lits(bytearray(size), base, lits, {n: 0x06004000 for _, _, n in lits})
        with self.assertRaises(SystemExit):
            mk.patch_entries(bytearray(mk.EXE_SIZE), mk.EXE_BASE, mk.ENTRIES, {n: 0x06004000 for _, _, n in mk.ENTRIES})


if __name__ == "__main__":
    unittest.main()
