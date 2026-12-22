#!/usr/bin/env python3
"""cdread.c (the loader's, the launcher's and launch.c's disc reads) on the host against fakecd.c's CD block:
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
CDWAIT = os.environ.get("CDWAIT_UNDER_TEST") or os.path.join(SB, "cdwait.h")


def build(tmp, src, main, link_src=True):
    """src and cdwait.h copied beside each other, so a mutated cdwait.h is the one included."""
    cc = shutil.which("cc")
    if not cc:
        raise unittest.SkipTest("no host cc")
    for f in (src, CDWAIT):
        shutil.copy(f, os.path.join(tmp, os.path.basename(f)))
    exe = os.path.join(tmp, "a.out")
    subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DCDREAD_HOST", "-I", tmp,
                           "-I", os.path.join(HERE, "stub"), "-I", HERE, "-I", SB, "-o", exe,
                           os.path.join(HERE, main), os.path.join(HERE, "fakecd.c")]
                          + ([os.path.join(tmp, os.path.basename(src))] if link_src else []))
    return exe


def run(exe, spinup_ms=0, wait_plays=0, drop_plays=0, sectors=1, late_ns=0, zero_op=0, report=None):
    out = subprocess.run([exe, str(spinup_ms), str(wait_plays), str(drop_plays), str(sectors), "1", str(late_ns), str(zero_op)],
                         stdout=subprocess.PIPE, universal_newlines=True, check=True, timeout=120).stdout.split()
    if report is not None:
        report[:] = out[4:]                  # step, command, its answer, the play's, early answers, WAIT answers
    return int(out[1]), out[2], float(out[3])


class Read(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = build(cls.tmp.name, CDREAD, "ccdread_main.c")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, **kw):
        return run(self.exe, **kw)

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

    def test_an_answer_that_follows_cmok_late_is_read_whole(self):
        """The answer registers read zeros for a while after CMOK (seen on the MiSTer's CD block): a count of sectors read too early is 0 for ever, a WAIT answer read too early looks taken."""
        self.assertEqual(self.read(late_ns=10000)[:2], (0, "ok"))
        self.assertEqual(self.read(late_ns=10000, wait_plays=3)[:2], (0, "ok"))

    def test_no_sector_ever_fails_in_bounded_time(self):
        said = []
        r, data, secs = self.read(sectors=0, report=said)
        self.assertEqual(r, -1)
        self.assertLess(secs, 60.0)
        self.assertEqual(said[:4], ["7", "51", "0300000000000000", "01004101"])

    def test_zeros_are_no_success_where_the_command_reports_the_drive(self):
        for op, step in ((0x10, "6"), (0x48, "1"), (0x60, "2"), (0x30, "3"), (0x46, "4"), (0x63, "8")):
            said = []
            r, data, secs = self.read(zero_op=op, report=said)
            self.assertEqual((r, said[:3]), (-1, [step, "%02X" % op, "0" * 16]))
            self.assertLess(secs, 60.0)

    def test_the_report_tells_wait_and_early_zeros_apart(self):
        said = []
        self.assertEqual(self.read(wait_plays=1 << 30, report=said)[0], -1)
        self.assertEqual((said[:2], said[2][0]), (["6", "10"], "8"))
        self.assertGreater(int(said[5]), 0)
        self.assertEqual(self.read(late_ns=10000, report=said)[0], 0)
        self.assertGreater(int(said[4]), 0)
        self.assertEqual(self.read(report=said)[0], 0)
        self.assertEqual(said[4:], ["0", "0"])


if __name__ == "__main__":
    unittest.main()
