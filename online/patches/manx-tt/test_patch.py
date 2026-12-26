#!/usr/bin/env python3
"""mkmanx: every place it changes is another one, and a program that is not the one it was written for is refused. pads.h:
every pad comes off the line as it went on, as the game keeps it.
  /usr/bin/python3 -m unittest test_patch"""
import ctypes
import subprocess
import tempfile
import unittest
from pathlib import Path

import mkmanx

HERE = Path(__file__).resolve().parent
SRC = """typedef unsigned int ls_pad;
#define LS_PAD_ABSENT 0xFFFFFFFEu
#include "%s"
unsigned int up(int id, int hi, int lo, int x, int r, int l)
{ unsigned char p[8] = {id & 0xF0, id & 0x0F, hi, lo, x, 128, r, l}; return pack(p); }
int down(unsigned int v, unsigned long *q) { return unpack(q, v); }
"""


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        places = [a for a, _, _ in mkmanx.LITS]
        self.assertEqual([a % 4 for a in places], [0] * len(places))
        places += [a for a, _, _ in mkmanx.SAVES] + [mkmanx.MODEL, mkmanx.MODEL + 4, mkmanx.MODEL + 8]
        self.assertEqual(len(places), len(set(places)))

    def test_another_program_is_refused(self):
        with self.assertRaises(SystemExit):
            mkmanx.patch_lits(bytearray(mkmanx.EXE_SIZE), mkmanx.EXE_BASE, mkmanx.LITS, {n: 0 for _, _, n in mkmanx.LITS})


class Pads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        c, so = Path(cls.tmp.name) / "p.c", Path(cls.tmp.name) / "p.so"
        c.write_text(SRC % (HERE / "pads.h"))
        subprocess.run(["cc", "-shared", "-fPIC", "-o", str(so), str(c)], check=True)
        cls.lib = ctypes.CDLL(str(so))
        cls.lib.up.restype = ctypes.c_uint

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def over(self, *pad):
        q = (ctypes.c_ulong * 6)()
        kind = self.lib.down(ctypes.c_uint(self.lib.up(*pad)), q)
        return (kind, *q[:5])

    def test_every_button_of_a_digital_pad(self):
        for bit in range(3, 16):
            data = 0xFFFF & ~(1 << bit)
            self.assertEqual(self.over(2, data >> 8, data & 0xFF, 0, 0, 0)[:2], (0, 1 << bit))

    def test_a_3d_pad_keeps_its_ends_its_middle_and_its_buttons(self):
        for x, r, l in ((0, 0, 255), (128, 255, 0), (254, 0, 0)):
            self.assertEqual(self.over(0x16, 0xFE, 0xFF, x, r, l), (6, 0x0100, x, 128, l, r))

    def test_no_pad_is_no_button_and_none_can_be_the_helpers_own(self):
        self.assertEqual(self.lib.up(0xFF, 0, 0, 0, 0, 0), 0)
        self.assertLess(self.lib.up(0x16, 0, 0, 255, 255, 255), 0xFFFFFFFE)


if __name__ == "__main__":
    unittest.main()
