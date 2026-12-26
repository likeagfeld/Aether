#!/usr/bin/env python3
"""mkduke: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mkduke


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        places = [a for a, _, _ in mkduke.LITS]
        self.assertEqual(len(places), len(set(places)))
        self.assertEqual([a % 4 for a in places], [0] * len(places))

    def test_another_program_is_refused(self):
        sym = {n: 0x06003000 for _, _, n in mkduke.LITS}
        with self.assertRaises(SystemExit):
            mkduke.patch_lits(bytearray(0x70000), mkduke.GAME_BASE, mkduke.LITS, sym)


if __name__ == "__main__":
    unittest.main()
