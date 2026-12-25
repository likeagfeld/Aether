#!/usr/bin/env python3
"""mkpb3: a literal is found where the SH-2 takes it from, and NO at CONTINUE branches to the rematch.
  /usr/bin/python3 -m unittest test_patch"""
import unittest

import mkpb3


class Patch(unittest.TestCase):
    def exe(self, **words):
        blob = bytearray(0x100)
        for at, word in words.items():
            at = int(at[1:], 16)
            blob[at:at + 2] = bytes.fromhex(word)
        return blob

    def test_a_literal_is_counted_from_the_instruction_rounded_down(self):
        exe = self.exe(x10="d203", x12="d203")
        self.assertEqual(mkpb3.literal(exe, mkpb3.EXE_BASE + 0x10), mkpb3.EXE_BASE + 0x20)
        self.assertEqual(mkpb3.literal(exe, mkpb3.EXE_BASE + 0x12), mkpb3.EXE_BASE + 0x20)

    def test_anything_else_is_refused(self):
        with self.assertRaises(SystemExit):
            mkpb3.literal(self.exe(x10="6203"), mkpb3.EXE_BASE + 0x10)

    def test_no_goes_where_two_yes_go(self):
        at, _, new = [c for c in mkpb3.CODE if c[0] == 0x06043510][0]
        op = int(new[:4], 16)
        self.assertEqual(op >> 12, 0xA)
        self.assertEqual(at + 4 + (op & 0xFFF) * 2, 0x0604357C)


if __name__ == "__main__":
    unittest.main()
