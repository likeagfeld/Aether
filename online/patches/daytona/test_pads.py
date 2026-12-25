#!/usr/bin/env python3
"""pads.h: every pad comes off the line as it went on, a 3D pad's wheel and triggers reach their ends and middle.
  /usr/bin/python3 -m unittest test_pads"""
import ctypes
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = """typedef unsigned int ls_pad;
#define LS_PAD_SYNC 0xFFFFFFFFu
#define LS_PAD_ABSENT 0xFFFFFFFEu
#include "%s"
unsigned int up(int id, int data, int x, int y, int r, int l) { struct rec p = {data, 0, 0, 0, x, y, r, l}; return pack(&p, id); }
void down(unsigned int v, int *o)
{ struct rec p; o[0] = unpack(&p, v); o[1] = p.held; o[2] = p.x; o[3] = p.y; o[4] = p.r; o[5] = p.l; }
"""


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
        o = (ctypes.c_int * 6)()
        self.lib.down(ctypes.c_uint(self.lib.up(*pad)), o)
        return tuple(o)

    def test_every_button_of_a_digital_pad(self):
        for bit in range(3, 16):
            self.assertEqual(self.over(2, 1 << bit, 0x80, 0x80, 0, 0), (2, 1 << bit, 128, 128, 0, 0))

    def test_a_3d_pad_keeps_its_ends_its_middle_and_its_buttons(self):
        for x, r, l in ((0, 0, 255), (128, 255, 0), (254, 0, 0)):
            self.assertEqual(self.over(0x16, 0xFFF8, x, 10, r, l), (0x16, 0xFFF8, x, 128, r, l))

    def test_a_wheel_has_its_axis_alone(self):
        for x in (0, 128, 254):
            self.assertEqual(self.over(0x13, 0x0100, x, 0, 0, 0), (0x13, 0x0100, x, 128, 0, 0))

    def test_the_wheel_is_one_and_a_trigger_eight_steps_off_at_most(self):
        for v in range(256):
            _, _, x, _, r, l = self.over(0x16, 0, v, 0, v, v)
            self.assertLessEqual(abs(x - v), 1)
            self.assertLessEqual(max(abs(r - v), abs(l - v)), 8)

    def test_no_pad_and_the_helpers_own_words_are_no_buttons(self):
        self.assertEqual(self.lib.up(0xFF, 0, 0, 0, 0, 0), 0)
        for v in (0, 0xFFFFFFFF, 0xFFFFFFFE):
            o = (ctypes.c_int * 6)()
            self.lib.down(ctypes.c_uint(v), o)
            self.assertEqual(tuple(o)[:2], (2, 0))

    def test_no_pad_a_player_can_hold_is_the_helpers_own(self):
        self.assertLess(self.lib.up(0x16, 0xFFFF, 255, 255, 255, 255), 0xFFFFFFFE)


if __name__ == "__main__":
    unittest.main()
