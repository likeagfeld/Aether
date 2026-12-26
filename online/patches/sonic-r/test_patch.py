#!/usr/bin/env python3
"""mksonr: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mksonr


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        places = [a for a, _, _ in mksonr.LITS]
        self.assertEqual(len(places), len(set(places)))
        self.assertEqual([a % 4 for a in places], [0] * len(places))

    def test_another_program_is_refused(self):
        with self.assertRaises(SystemExit):
            mksonr.patch_lits(bytearray(0x40000), mksonr.EXE_BASE, mksonr.LITS, {n: 0x06003480 for _, _, n in mksonr.LITS})


if __name__ == "__main__":
    unittest.main()
