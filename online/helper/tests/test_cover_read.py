#!/usr/bin/env python3
"""aether/cover.c's CD read on the host against fakecd.c: what it tells the helper (cdfail.h, C9).
/usr/bin/python3 -m unittest -v test_cover_read"""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")


class CoverRead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "a.out")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DCDREAD_HOST", "-I", os.path.join(HERE, "stub"),
                               "-I", HERE, "-I", SB, "-o", cls.exe, os.path.join(HERE, "ccover_main.c"), os.path.join(HERE, "fakecd.c"),
                               os.path.join(SB, "aether", "cover.c")])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, sectors=1, late_ns=0, spinup_ms=0):
        out, self.left, line = subprocess.run([self.exe, str(spinup_ms), "0", "0", str(sectors), "1", str(late_ns), "0"], stdout=subprocess.PIPE,
                                   universal_newlines=True, check=True, timeout=120).stdout.splitlines()
        return out.split(), line.split()

    def test_a_read_that_works_says_so(self):
        """fakecd's sector 16 is no volume descriptor: the read works, there is no cover to find."""
        out, line = self.read()
        self.assertEqual(line[0], "C9280100")                   # no cover file; one read worked; not drawn
        self.assertLess(int(line[3][4:], 16), 10)

    def test_a_late_answer_is_read_whole(self):
        self.assertEqual(self.read(late_ns=10000)[1][0], "C9280100")

    def test_no_sector_ever_gives_up_at_the_limit(self):
        out, line = self.read(sectors=0)
        self.assertEqual(line[0], "C9250000")
        self.assertEqual(line[3][:4], "0000")
        self.assertAlmostEqual(int(line[3][4:], 16), 90, delta=2)
        self.assertLess(float(out[2]), 1.7)
        self.assertEqual(self.left, "left 0 01")                # the play it gave up on is paused, and said so

    def test_a_clean_up_that_fails_is_told(self):
        out, line = self.read(spinup_ms=60000)                  # a drive that stays busy
        self.assertEqual((self.left[:7], line[0]), ("left -4", "C9250040"))
        self.assertLess(float(out[2]), 2.6)                     # the read and two clean-ups


if __name__ == "__main__":
    unittest.main()
