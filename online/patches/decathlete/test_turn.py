#!/usr/bin/env python3
"""turn.h on the host: whom the hook says competes, by the game's mode, step, event, field event state and players.
/usr/bin/python3 -m unittest -v test_turn      (needs a host cc)"""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = """
#include <stdio.h>
static unsigned mode, step, event, state, who, half;
static unsigned rd(unsigned long a)
{
    return a == 0x0604C9FC ? mode : a == 0x0604C9FE ? step : a == 0x0604C4FE ? event : a == 0x0604C500 ? state :
           a == 0x06046D14 ? (who & 1 ? 0x81 : 0x01) : a == 0x06046ED0 ? (who & 2 ? 0xC0 : 0x40) :
           a == 0x060FFC12 ? half : 0xDEAD;
}
#define B(a) rd(a)
#define W(a) rd(a)
#define FPF 0x060FFC12
#define T2
#include "%s"
int main(void)
{
    while (scanf("%%x %%x %%x %%x %%x %%x", &mode, &step, &event, &state, &who, &half) == 6)
        printf("%%lx\\n", turn());
    return 0;
}
"""
TRACK, FIELD = (0, 4, 5, 9), (1, 2, 3, 6, 7, 8)


class Turn(unittest.TestCase):
    def says(self, *runs):
        """turn() at each (event, state, who), or (mode, step, event, state, who, fields per frame)."""
        cc = shutil.which("cc")
        if not cc:
            self.skipTest("no host cc")
        with tempfile.TemporaryDirectory() as d:
            c, exe = os.path.join(d, "t.c"), os.path.join(d, "t")
            with open(c, "w") as f:
                f.write(SRC % os.environ.get("TURN_UNDER_TEST", os.path.join(HERE, "turn.h")))
            subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-o", exe, c])
            text = "".join("%x %x %x %x %x %x\n" % (r if len(r) == 6 else (1, 9) + r + (1,)) for r in runs)
            return [int(x, 16) for x in subprocess.check_output([exe], input=text.encode()).split()]

    def test_a_field_event_is_one_players_at_a_time_and_nobodys_between_the_tries(self):
        for e in FIELD:
            self.assertEqual(self.says(*[(e, k, 3) for k in range(12)]), [1, 0, 2, 0] * 3, e)

    def test_a_track_event_is_everybodys(self):
        for e in TRACK:
            self.assertEqual(self.says(*[(e, k, 3) for k in range(4)]), [3] * 4, e)

    def test_only_who_takes_part(self):
        self.assertEqual(self.says((1, 0, 1), (1, 2, 1), (1, 0, 2), (1, 2, 2), (0, 0, 1), (0, 0, 2)), [1, 0, 0, 2, 1, 2])

    def test_nobody_outside_an_event_and_any_pad_in_the_menus(self):
        self.assertEqual(self.says((1, 8, 1, 0, 3, 1), (1, 10, 1, 0, 3, 1), (0, 9, 1, 0, 3, 1), (4, 1, 0, 0, 0, 1)),
                         [0, 0, 0x10, 0x10])

    def test_half_speed_is_said(self):
        self.assertEqual(self.says((1, 9, 1, 0, 3, 2), (1, 9, 0, 0, 3, 2)), [0x21, 0x23])


if __name__ == "__main__":
    unittest.main()
