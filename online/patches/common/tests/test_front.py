#!/usr/bin/env python3
"""front.py: a patch step needs no library: our loader, an empty image slot and mkdisc.py own_tree's tree (AETHER/SB.BIN,
AETHER.DSC, no old records); --plain leaves the tree as the step wrote it.
  /usr/bin/python3 -m unittest -v test_front"""

import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
COMMON = os.path.dirname(HERE)
TOOLS = os.path.join(os.path.dirname(os.path.dirname(COMMON)), "tools")
sys.path.insert(0, COMMON)
sys.path.insert(0, TOOLS)
import front  # noqa: E402
import mkdisc  # noqa: E402
import test_mkdisc_ownboot as fixture  # noqa: E402


def parse(*argv):
    ap = argparse.ArgumentParser()
    front.args(ap)
    ap.add_argument("--plain", action="store_true")
    return ap.parse_args(list(argv))


class Front(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="front-"))
        self.loader = self.tmp / "loader.bin"
        self.loader.write_bytes(b"OURS" * 300)

    def test_no_library_is_read(self):
        b = front.blobs(parse("--loader", str(self.loader)))
        self.assertEqual(sorted(b), sorted(front.OLD))
        self.assertEqual(b["LOADER.BIN"], self.loader.read_bytes() + bytes(4 * 2048 - 1200))
        self.assertEqual(b["XBAND.BIN"], bytes(front.SB_SLOT))
        self.assertFalse(any(any(v) for k, v in b.items() if k != "LOADER.BIN"))

    def test_a_loader_has_four_sectors(self):
        self.loader.write_bytes(bytes(8192))
        self.assertEqual(len(front.blobs(parse("--loader", str(self.loader)))["LOADER.BIN"]), 8192)
        self.loader.write_bytes(bytes(8193))
        with self.assertRaises(SystemExit) as e:
            front.blobs(parse("--loader", str(self.loader)))
        self.assertEqual(str(e.exception), "the loader (8193 bytes) is bigger than its 4 sectors")

    def test_no_library_option_and_a_missing_loader_says_so(self):
        with self.assertRaises(SystemExit):
            parse("--lib", "x")
        with self.assertRaises(SystemExit):
            front.blobs(parse("--loader", str(self.tmp / "none.bin")))

    def test_finish_leaves_our_tree_and_description(self):
        t1, at = fixture.track01()
        p = self.tmp / "t.bin"
        p.write_bytes(t1)
        front.finish(parse(), p)
        t = mkdisc.Track(p)
        root = mkdisc.root_of(t)
        self.assertEqual([r[1] for r in mkdisc.records(t, *root)], [".", "..", "GAME", "AETHER", "XBIP.BIN", "AETHER.DSC"])
        self.assertEqual(mkdisc.front_image(t)[1][1], "SB.BIN")
        self.assertEqual(mkdisc.disc_desc(t, root)[0]["lib"], None)

    def test_finish_does_nothing_on_a_plain_disc(self):
        t1, _ = fixture.track01()
        p = self.tmp / "t.bin"
        p.write_bytes(t1)
        front.finish(parse("--plain"), p)
        self.assertEqual(p.read_bytes(), t1)


if __name__ == "__main__":
    unittest.main()
