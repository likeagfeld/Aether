#!/usr/bin/env python3
"""mkvfr: the soft reset's branch goes where the game's own does when nobody holds it; other code is refused.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mkvfr


class Patch(unittest.TestCase):
    def test_the_soft_reset_is_passed_by(self):
        at, stock, new = [c for c in mkvfr.CODE if c[0] == 0x06013EBC][0]
        self.assertEqual((int(stock, 16) >> 8, int(new, 16) >> 12), (0x8B, 0xA))       # bf -> bra
        self.assertEqual(at + 4 + (int(stock, 16) & 0xFF) * 2, 0x06013F1C)
        self.assertEqual(at + 4 + (int(new, 16) & 0xFFF) * 2, 0x06013F1C)

    def test_other_code_is_refused(self):
        exe = bytearray(524104)
        syms = {n: 0x06003000 for _, _, n in mkvfr.LITS}
        with self.assertRaises(SystemExit):
            mkvfr.patch_exe(exe, syms)


if __name__ == "__main__":
    unittest.main()
