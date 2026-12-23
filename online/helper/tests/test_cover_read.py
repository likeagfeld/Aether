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

    def read(self, sectors=1, late_ns=0):
        out, line = subprocess.run([self.exe, "0", "0", "0", str(sectors), "1", str(late_ns), "0"], stdout=subprocess.PIPE,
                                   universal_newlines=True, check=True, timeout=120).stdout.splitlines()
        return out.split(), line.split()

    def test_a_read_that_works_says_so(self):
        """fakecd's sector 16 is no volume descriptor: the read works, there is no cover to find."""
        out, line = self.read()
        self.assertEqual(out[1], "0")
        self.assertEqual(line[0], "C9280100")                   # no cover file; one read worked; not drawn
        self.assertEqual(line[3][4:], "FFFF")

    def test_no_sector_ever_names_the_sector_wait(self):
        out, line = self.read(sectors=0)
        self.assertEqual(line[0], "C9250000")
        self.assertEqual(line[2], "00000000")
        self.assertEqual(line[3][:4], "0000")                   # none in the partition either

    def test_a_late_answer_leaves_the_sector_it_never_saw_in_the_partition(self):
        out, line = self.read(late_ns=10000)
        self.assertEqual(line[0], "C9250000")
        self.assertEqual(line[3][:4], "0001")                   # the settled answer: one sector was there


if __name__ == "__main__":
    unittest.main()
