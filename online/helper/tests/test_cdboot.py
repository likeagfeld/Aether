#!/usr/bin/env python3
"""patches/common/cdboot.h (a hook's own read of HOOK.BIN) on the host against fakecd.c's CD block, as test_cdread's
cases for cdread.c.  /usr/bin/python3 -m unittest -v test_cdboot"""

import os
import shutil
import subprocess
import tempfile
import unittest

from test_cdread import line, tags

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
        shutil.copy(os.path.join(REPO, "patches", "common", "cdfail.h"), cls.tmp.name)
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DCDB_HOST", "-I", cls.tmp.name, "-I",
                               os.path.join(HERE, "stub"), "-I", HERE, "-o", cls.exe,
                               os.path.join(cls.tmp.name, "ccdboot_main.c"), os.path.join(HERE, "fakecd.c")])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, spinup_ms=0, wait_plays=0, drop_plays=0, sectors=1, late_ns=0, zero_op=0):
        out, *lines = subprocess.run([self.exe] + [str(x) for x in (spinup_ms, wait_plays, drop_plays, sectors, 1, late_ns, zero_op)],
                             stdout=subprocess.PIPE, universal_newlines=True, check=True, timeout=120).stdout.splitlines()
        out = out.split()
        self.report, self.secs = [l.split() for l in lines], float(out[3])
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

    def test_a_good_read_tells_the_drive_before_its_first_command(self):
        self.assertEqual(self.read(), (0, "ok"))
        self.assertEqual(tags(self.report), ["CA400601", "CB400601", "CC400601", "CE400601"])
        self.assertEqual(line(self.report, "CA"), ["00012100", "41010100", "00A602C1"])
        self.assertEqual(line(self.report, "CB"), ["02000100", "00960200", "01000096"])
        self.assertEqual(line(self.report, "CC")[:2], ["02004101", "01000096"])

    def test_a_try_that_failed_before_a_good_one_is_told(self):
        self.assertEqual(self.read(drop_plays=1), (0, "ok"))
        self.assertEqual(tags(self.report), ["CA400602", "CB400602", "CC400602", "CD475101", "CE400602"])

    def test_the_first_sectors_wait_is_told_in_fields(self):
        self.assertEqual(self.read(spinup_ms=3000), (0, "ok"))
        self.assertAlmostEqual(int(line(self.report, "CC")[2], 16), 180, delta=3)

    def test_no_sector_ever_fails_in_bounded_time_and_says_so(self):
        self.assertEqual(self.read(sectors=0)[0], -1)
        self.assertLess(self.secs, 60.0)
        self.assertEqual(tags(self.report), ["CA475103", "CB475103", "CC475103", "CD475101", "CD475103", "CE475103"])
        for l in self.report[3:5]:
            self.assertEqual(l[1][4:] + l[2] + l[3], "0300" + "00000000" + "00000003")
        self.assertEqual(self.report[2][1:3], ["02004101", "01000096"])         # the first try's play was taken
        self.assertGreaterEqual(int(self.report[2][3], 16), 600)

    def test_zeros_for_a_play_or_a_selector_reset_are_not_success(self):
        for op, first in ((0x10, "CD461001"), (0x48, "CD414801"), (0x63, "CD486301")):
            self.assertEqual(self.read(zero_op=op)[0], -1, hex(op))
            self.assertLess(self.secs, 60.0)
            f = self.report[3]
            self.assertEqual(f[0], first)
            self.assertEqual(f[1][4:] + f[2] + f[3][:4], "0" * 16)

    def test_wait_for_ever_is_named(self):
        self.assertEqual(self.read(wait_plays=1 << 30)[0], -1)
        self.assertEqual((self.report[3][0], self.report[3][1][4]), ("CD461001", "8"))
        self.assertGreater(int(line(self.report, "CE")[2][4:], 16), 0)


if __name__ == "__main__":
    unittest.main()
