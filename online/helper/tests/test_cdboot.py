#!/usr/bin/env python3
"""patches/common/cdboot.h (a hook's own read of HOOK.BIN) on the host against fakecd.c's CD block, as test_cdread's
cases for cdread.c.  /usr/bin/python3 -m unittest -v test_cdboot"""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
CDBOOT = os.environ.get("CDBOOT_UNDER_TEST") or os.path.join(REPO, "patches", "common", "cdboot.h")


class Read(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "a.out")
        shutil.copy(CDBOOT, os.path.join(cls.tmp.name, "cdboot.h"))
        shutil.copy(os.path.join(HERE, "ccdboot_main.c"), cls.tmp.name)
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DCDB_HOST", "-I", cls.tmp.name, "-I",
                               os.path.join(HERE, "stub"), "-I", HERE, "-o", cls.exe,
                               os.path.join(cls.tmp.name, "ccdboot_main.c"), os.path.join(HERE, "fakecd.c")])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, spinup_ms=0, wait_plays=0, drop_plays=0, sectors=1, late_ns=0, zero_op=0):
        out = subprocess.run([self.exe] + [str(x) for x in (spinup_ms, wait_plays, drop_plays, sectors, 1, late_ns, zero_op)],
                             stdout=subprocess.PIPE, universal_newlines=True, check=True, timeout=120).stdout.split()
        self.report, self.secs = out[4:], float(out[3])
        return int(out[1]), out[2]

    def test_a_spinning_drive_reads_at_once(self):
        self.assertEqual(self.read(), (0, "ok"))

    def test_a_drive_in_standby_spins_up_first(self):
        for ms in (3000, 8000):
            self.assertEqual(self.read(spinup_ms=ms), (0, "ok"), ms)

    def test_a_play_answered_wait_or_dropped_is_sent_again(self):
        self.assertEqual(self.read(wait_plays=3), (0, "ok"))
        self.assertEqual(self.read(drop_plays=2), (0, "ok"))

    def test_an_answer_that_follows_cmok_late_is_read_whole(self):
        self.assertEqual(self.read(late_ns=10000), (0, "ok"))
        self.assertEqual(self.read(late_ns=10000, wait_plays=3), (0, "ok"))

    def test_no_sector_ever_fails_in_bounded_time_and_says_so(self):
        self.assertEqual(self.read(sectors=0)[0], -1)
        self.assertLess(self.secs, 60.0)
        self.assertEqual(self.report[0], "CD475103")                 # HOOK.BIN, no sector came (0x51), three tries
        self.assertEqual(self.report[1][4:] + self.report[2] + self.report[3], "0300" + "00000000" + "00000003")
        self.assertEqual(self.report[4], "CE475103")
        self.assertEqual(self.report[6], "01004101")                 # the play was taken, the drive paused before it
        self.assertEqual(self.report[7], "00000000")

    def test_zeros_for_a_play_or_a_selector_reset_are_not_success(self):
        for op, first in ((0x10, "CD461003"), (0x48, "CD414803"), (0x63, "CD486303")):
            self.assertEqual(self.read(zero_op=op)[0], -1, hex(op))
            self.assertLess(self.secs, 60.0)
            self.assertEqual(self.report[0], first)
            self.assertEqual(self.report[1][4:] + self.report[2] + self.report[3][:4], "0" * 16)

    def test_wait_for_ever_is_named(self):
        self.assertEqual(self.read(wait_plays=1 << 30)[0], -1)
        self.assertEqual(self.report[0], "CD461003")
        self.assertEqual(self.report[1][4], "8")
        self.assertGreater(int(self.report[7][4:], 16), 0)


if __name__ == "__main__":
    unittest.main()
