#!/usr/bin/env python3
"""satboot.c (the Satiator path's BIOS boot: authenticate, read the IP, put it back) on the host against fakecd.c's CD
block: a drive spinning up from standby, a Play answered WAIT, a Play taken and dropped, a disc that never gives a sector.
/usr/bin/python3 -m unittest -v test_satboot"""

import os
import tempfile
import unittest

from test_cdread import SB, build, line, run, tags

SATBOOT = os.environ.get("SATBOOT_UNDER_TEST") or os.path.join(SB, "satboot.c")


class Boot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = build(cls.tmp.name, SATBOOT, "csatboot_main.c", link_src=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def boot(self, **kw):
        return run(self.exe, **kw)

    def test_a_spinning_drive_reads_the_ip_at_once(self):
        self.assertEqual(self.boot()[:2], (0, "ok"))

    def test_a_good_boot_leaves_its_record(self):
        said = []
        self.assertEqual(self.boot(report=said)[0], 0)
        self.assertEqual(tags(said), ["CA600601", "CB600601", "CC600601", "CE600601"])
        self.assertEqual(line(said, "CA")[:2], ["00012100", "41010100"])

    def test_a_drive_in_standby_spins_up_first(self):
        for ms in (3000, 8000, 20000):
            r, data, secs = self.boot(spinup_ms=ms)
            self.assertEqual((r, data), (0, "ok"), ms)
            self.assertGreaterEqual(secs, ms / 1000.0)

    def test_a_play_answered_wait_is_sent_again(self):
        self.assertEqual(self.boot(wait_plays=3)[:2], (0, "ok"))

    def test_a_dropped_play_is_sent_again(self):
        self.assertEqual(self.boot(drop_plays=2)[:2], (0, "ok"))

    def test_an_answer_that_follows_cmok_late_is_read_whole(self):
        self.assertEqual(self.boot(late_ns=10000, wait_plays=3)[:2], (0, "ok"))

    def test_no_sector_ever_fails_in_bounded_time(self):
        said = []
        r, data, secs = self.boot(sectors=0, report=said)
        self.assertEqual(tags(said), ["CA675103", "CB675103", "CC675103", "CD675101", "CD675103", "CE675103"])
        self.assertEqual(r, -14)
        self.assertLess(secs, 90.0)


if __name__ == "__main__":
    unittest.main()
