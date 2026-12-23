#!/usr/bin/env python3
"""turn.h on the host: whom the hook says competes, by the game's state, step and whose-turn bytes.
/usr/bin/python3 -m unittest -v test_turn      (needs a host cc)"""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = """
#include <stdio.h>
static unsigned st, step, half; static unsigned char b[4];
static unsigned rd(unsigned long a)
{
    return a == 0x060601B4 ? st : a == 0x060601B6 ? step : a == 0x060FFC12 ? half : b[a - 0x060601F9];
}
#define B(a) rd(a)
#define W(a) rd(a)
#define PLAYERS 4
#define T2
#include "%s"
int main(void)
{
    unsigned m;
    while (scanf("%%x %%x %%x %%x", &st, &step, &half, &m) == 4) {
        for (int i = 0; i < 4; i++)
            b[i] = m >> i & 1;
        printf("%%lx\\n", turn());
    }
    return 0;
}
"""
EVENT, NAMES, RESULTS, CARD, HOW = 0xA, 0xC, 0xE, 6, 7


class Turn(unittest.TestCase):
    def says(self, *runs):
        """turn() at each (step, bytes) in order, in a mode at one field a frame."""
        cc = shutil.which("cc")
        if not cc:
            self.skipTest("no host cc")
        with tempfile.TemporaryDirectory() as d:
            c, exe = os.path.join(d, "t.c"), os.path.join(d, "t")
            with open(c, "w") as f:
                f.write(SRC % os.environ.get("TURN_UNDER_TEST", os.path.join(HERE, "turn.h")))
            subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-o", exe, c])
            text = "".join("%x %x %x %x\n" % (r if len(r) == 4 else (1, r[0], 1, r[1])) for r in runs)
            return [int(x, 16) for x in subprocess.check_output([exe], input=text.encode()).split()]

    def test_the_turns_of_an_event(self):
        self.assertEqual(self.says((HOW, 0), (EVENT, 0), (EVENT, 1), (EVENT, 1), (EVENT, 0), (EVENT, 2), (EVENT, 1),
                                   (EVENT, 1)), [0, 0, 1, 1, 0, 2, 1, 1])

    def test_nobody_on_the_shared_screens_though_the_last_skiers_byte_stays_set(self):
        self.assertEqual(self.says((EVENT, 0), (EVENT, 2), (0xB, 2), (NAMES, 2), (RESULTS, 2), (CARD, 2), (HOW, 2)),
                         [0, 2, 0, 0, 0, 0, 0])

    def test_a_byte_left_from_the_event_before_is_nobodys_turn_until_the_bytes_change(self):
        self.assertEqual(self.says((RESULTS, 2), (EVENT, 2), (EVENT, 2), (EVENT, 3), (EVENT, 3)), [0, 0, 0, 3, 3])
        self.assertEqual(self.says((RESULTS, 2), (EVENT, 2), (EVENT, 0), (EVENT, 1), (EVENT, 2)), [0, 0, 0, 1, 2])
        self.assertEqual(self.says((RESULTS, 1), (EVENT, 1), (EVENT, 0), (EVENT, 1)), [0, 0, 0, 1])

    def test_two_or_more_are_a_heat_even_when_the_heat_before_left_the_same(self):
        self.assertEqual(self.says((RESULTS, 3), (EVENT, 3), (EVENT, 3), (EVENT, 0), (EVENT, 1)), [0, 3, 3, 0, 1])

    def test_the_front_end_is_a_menu_whatever_the_bytes_and_two_fields_a_frame_are_said(self):
        self.assertEqual(self.says((0, EVENT, 1, 3), (1, EVENT, 2, 0), (1, EVENT, 2, 4), (1, CARD, 2, 4)),
                         [0x10, 0x20, 0x24, 0x20])


if __name__ == "__main__":
    unittest.main()
