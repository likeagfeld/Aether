#!/usr/bin/env python3
"""cdread.c (the loader's, the launcher's and launch.c's disc reads) on the host against ccdread_main.c's fake CD block:
a drive spinning up from standby, a Play answered WAIT, a Play taken and dropped, and a disc that never gives a sector.
/usr/bin/python3 -m unittest -v test_cdread"""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")
CDREAD = os.environ.get("CDREAD_UNDER_TEST") or os.path.join(SB, "cdread.c")     # prove_fail.py: a mutated copy


class Read(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "ccdread")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DCDREAD_HOST",
                               "-I", os.path.join(HERE, "stub"), "-I", SB, "-o", cls.exe,
                               os.path.join(HERE, "ccdread_main.c"), CDREAD])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, spinup_ms=0, wait_plays=0, drop_plays=0, sectors=1):
        out = subprocess.run([self.exe, str(spinup_ms), str(wait_plays), str(drop_plays), str(sectors)],
                             stdout=subprocess.PIPE, universal_newlines=True, check=True, timeout=120).stdout.split()
        return int(out[1]), out[2], float(out[3])

    def test_a_spinning_drive_reads_at_once(self):
        self.assertEqual(self.read()[:2], (0, "ok"))

    def test_a_drive_in_standby_spins_up_first(self):
        for ms in (3000, 8000):
            r, data, secs = self.read(spinup_ms=ms)
            self.assertEqual((r, data), (0, "ok"), ms)
            self.assertGreaterEqual(secs, ms / 1000.0)

    def test_a_play_answered_wait_is_sent_again(self):
        self.assertEqual(self.read(wait_plays=3)[:2], (0, "ok"))

    def test_a_dropped_play_is_sent_again(self):
        self.assertEqual(self.read(drop_plays=2)[:2], (0, "ok"))

    def test_no_sector_ever_fails_in_bounded_time(self):
        r, data, secs = self.read(sectors=0)
        self.assertEqual(r, -1)
        self.assertLess(secs, 60.0)


if __name__ == "__main__":
    unittest.main()
