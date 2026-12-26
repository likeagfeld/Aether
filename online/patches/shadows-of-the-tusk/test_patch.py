#!/usr/bin/env python3
"""mktusk: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mktusk


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        for lits in [mktusk.LITS] + list(mktusk.OVERLAYS.values()):
            places = [a for a, _, _ in lits]
            self.assertEqual(len(places), len(set(places)))
            self.assertEqual([a % 4 for a in places], [0] * len(places))

    def test_another_program_is_refused(self):
        sym = {n: 0x06003000 for lits in mktusk.OVERLAYS.values() for _, _, n in lits}
        for name, lits in mktusk.OVERLAYS.items():
            with self.assertRaises(SystemExit, msg=name):
                mktusk.patch_lits(bytearray(0x70000), mktusk.OVERLAY_BASE, lits, sym)


if __name__ == "__main__":
    unittest.main()
