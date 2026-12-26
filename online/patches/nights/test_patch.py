#!/usr/bin/env python3
"""mknights: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mknights


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        places = [a for a, _, _ in mknights.LITS]
        self.assertEqual([a % 4 for a in places], [0] * len(places))
        places += [a for a, _, _ in mknights.CODE] + [a for a, _, _ in mknights.SAVES]
        self.assertEqual(len(places), len(set(places)))

    def test_another_program_is_refused(self):
        with self.assertRaises(SystemExit):
            mknights.patch_lits(bytearray(0x70000), mknights.EXE_BASE, mknights.LITS, {n: 0x06071580 for _, _, n in mknights.LITS})


if __name__ == "__main__":
    unittest.main()
