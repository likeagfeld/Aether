#!/usr/bin/env python3
"""mkvr: every place it changes is another one, and a program that is not the one it was written for is refused. hook.c: the
places it changes in a session are none of those. pads.h: every pad comes off the line as it went on, as the game keeps it.
  /usr/bin/python3 -m unittest test_patch"""
import ctypes
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import mkvr

HERE = Path(__file__).resolve().parent
SRC = """typedef unsigned int ls_pad;
#include "%s"
unsigned int up(int kind, int hi, int lo, int x)
{ unsigned char p[4] = {kind, hi, lo, x}; return pack(p); }
void down(unsigned int v, unsigned char *q) { unpack(q, v); }
"""


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        lits = [a for a, _, _ in mkvr.LITS + mkvr.LITS_LO]
        self.assertEqual([a % 4 for a in lits], [0] * len(lits))
        inside = [int(a, 16) for a in re.findall(r"P\((0x[0-9A-F]{8})\)", (HERE / "hook.c").read_text())]
        self.assertGreater(len(inside), 30)
        places = lits + inside + [a + k for a in mkvr.WAITS + mkvr.WAITS_LO for k in (0, 2, 4)]
        self.assertEqual(len(places), len(set(places)))

    def test_another_program_is_refused(self):
        with self.assertRaises(SystemExit):
            mkvr.patch_lits(bytearray(mkvr.EXE_SIZE), mkvr.EXE_BASE, mkvr.LITS, {n: 0 for _, _, n in mkvr.LITS})
        with self.assertRaises(SystemExit):
            mkvr.waits(bytearray(mkvr.LO_SIZE), mkvr.LO_BASE, mkvr.WAITS_LO)

    def test_a_wait_keeps_its_test_behind_the_trap(self):
        blob = bytearray.fromhex("0009" "612121188bfc" "0009")
        mkvr.waits(blob, 0, (2,))
        self.assertEqual(blob.hex(), "0009" "c32261212118" "0009")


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
        q = (ctypes.c_ubyte * 4)()
        self.lib.down(ctypes.c_uint(self.lib.up(*pad)), q)
        return tuple(q)

    def test_every_button_of_a_digital_pad(self):
        for bit in range(3, 16):
            data = 0xFFFF & ~(1 << bit)
            self.assertEqual(self.over(2, data >> 8, data & 0xFF, 0), (2, data >> 8, data & 0xFF, 0))

    def test_a_wheel_keeps_its_turn_and_its_buttons(self):
        for x in (0, 1, 128, 255):
            self.assertEqual(self.over(0x13, 0xFE, 0xFF, x), (0x13, 0xFE, 0xFF, x))

    def test_no_pad_can_be_the_helpers_own(self):
        self.assertLess(self.lib.up(0x13, 0, 0, 255) | 0x1E, 0xFFFFFFFE)


if __name__ == "__main__":
    unittest.main()
