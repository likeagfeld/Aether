#!/usr/bin/env python3
"""mkvon.swap: a change goes where it belongs and nowhere else, and only over the code it was written for.
  /usr/bin/python3 -m unittest test_swap"""
import unittest

import mkvon


class Swap(unittest.TestCase):
    def test_the_change_and_nothing_beside_it(self):
        blob = bytearray(range(16))
        mkvon.swap(blob, 0x1000, 0x1004, b"\x04\x05", b"\xAA\xBB")
        self.assertEqual(blob, bytes((0, 1, 2, 3, 0xAA, 0xBB)) + bytes(range(6, 16)))

    def test_other_code_is_refused_and_left_alone(self):
        blob = bytearray(range(16))
        with self.assertRaises(SystemExit):
            mkvon.swap(blob, 0x1000, 0x1004, b"\x04\x06", b"\xAA\xBB")
        self.assertEqual(blob, bytes(range(16)))

    def test_the_jump_over_the_settings_trade_fits_its_place(self):
        self.assertEqual(len(mkvon.JUMP) + 4, len(mkvon.CONFIG_STOCK))
        self.assertEqual(mkvon.CONFIG % 4, 2)


if __name__ == "__main__":
    unittest.main()
