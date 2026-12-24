#!/usr/bin/env python3
"""emu/modemline.py's damaged frames (--line BPS,MS,ERR,SEED).   /usr/bin/python3 -m unittest -v test_modemline"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modemline import ModemLine  # noqa: E402


def play(err, seed, n=1500, size=11):
    """A console's up packets, one a field, through the line: [(time, bytes taken)], the line."""
    line, got = ModemLine(14400, 0.015, err, seed), []
    for k in range(n + 120):
        t = k / 60.0
        if k < n:
            line.push("up", bytes([k & 255]) * size, t)
        line.tick(t)
        got.append((t, line.take("up")))
    return got, line


class Damaged(unittest.TestCase):
    def test_no_byte_is_lost_and_none_passes_another(self):
        got, line = play(0.05, 3)
        data = b"".join(d for _, d in got)
        self.assertEqual(data, b"".join(bytes([k & 255]) * 11 for k in range(1500)))
        self.assertGreater(line.again["up"], 30)

    def test_the_same_seed_gives_the_same_line_and_another_seed_another(self):
        a, b, c = play(0.05, 3)[0], play(0.05, 3)[0], play(0.05, 4)[0]
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_a_damaged_frame_comes_a_round_trip_and_its_own_time_late_and_a_clean_line_never_does(self):
        late = lambda got: [t - k / 60.0 for k in range(1500)                    # noqa: E731
                            for t, d in got if d and d[0] == k & 255 and abs(t - k / 60.0) < 1.0][:1500]
        clean, bad = play(0.0, 3), play(0.05, 3)
        self.assertEqual(clean[1].again["up"], 0)
        self.assertLess(max(late(clean[0])), 0.040)
        self.assertGreater(max(late(bad[0])), 0.045)                    # 15 ms out, 30 ms for the word back, the frame


if __name__ == "__main__":
    unittest.main()
