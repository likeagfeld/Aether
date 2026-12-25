#!/usr/bin/env python3
"""mkpuyo: the soft reset is passed by, the mode menu's checks all ask for entry 0, other code is refused.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mkpuyo


class Patch(unittest.TestCase):
    def test_the_soft_reset_is_passed_by(self):
        at, _, new = [c for c in mkpuyo.CODE if c[0] == 0x0604458E][0]
        op = int(new[:4], 16)
        self.assertEqual(op >> 12, 0xA)
        self.assertEqual(at + 4 + (op & 0xFFF) * 2, 0x060445F4)

    def test_the_menu_stops_at_its_first_entry_alone(self):
        checks = [(stock, new) for _, stock, new in mkpuyo.CODE if stock.startswith("1341f2")]
        self.assertEqual([s for s, _ in checks], ["1341f201", "1341f202"] * 2)
        self.assertEqual({n for _, n in checks}, {"1341f200"})

    def test_other_code_is_refused(self):
        with self.assertRaises(SystemExit):
            mkpuyo.patch_exe(bytearray(593792), {n: 0x06003000 for _, _, n in mkpuyo.LITS + ((0, 0, "_hook_synch"),)})


if __name__ == "__main__":
    unittest.main()
