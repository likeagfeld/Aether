#!/usr/bin/env python3
"""COVER.BIN: every switchboard disc carries a zero-filled 53,248-byte cover slot in the last sectors of XBAND.BIN's
old extent, named in the root, past XBAND.BIN's record (which still ends at the payload); the Card Manager fills it on
a Lite disc. It is out of the match id and both disc ids. /usr/bin/python3 -m unittest -v test_cover"""

import contextlib
import io
import os
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))
import mkdisc  # noqa: E402
import mkonline  # noqa: E402
import test_games  # noqa: E402
import test_lobby  # noqa: E402
import test_mkonline  # noqa: E402
from mkcue import mode1_sector  # noqa: E402

sb = test_lobby.sb
SECTOR, USER = 2352, 2048


def root_records(t1):
    pvd = t1[16 * SECTOR + 16:16 * SECTOR + 16 + USER]
    tr = mkdisc.Track.__new__(mkdisc.Track)
    tr.data = bytearray(t1)
    return tr, list(mkdisc.records(tr, struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]))


class Built(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sb-cover-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        _, self.redump, md5 = test_mkonline.make_sets(self.tmp)
        image = Path(self.tmp, "switchboard.bin")
        image.write_bytes(b"SWITCHBOARD IMAGE".ljust(1024, b"\x5a"))
        game = mkonline.Game("Test Game (USA)", "Test Game (USA), test", md5, None, ["--dial", "#121#", "--wait", "#021#"], None)
        for name, value in (("IMAGE", image), ("GAMES", {"SBTEST": game}), ("known_image", lambda md5: md5 == game.md5)):
            old = getattr(mkonline, name)
            setattr(mkonline, name, value)
            self.addCleanup(setattr, mkonline, name, old)
        out = Path(self.tmp, "out")
        out.mkdir()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(mkonline.make("SBTEST", str(self.redump), str(out)))
        self.cue = mkonline.disc_cue(out / "AetherOnlineGames", "SBTEST")
        self.t1 = mkonline.first_file(self.cue)

    def test_the_root_names_a_zero_cover_at_the_end_of_front_end_bins_old_extent(self):
        tr, recs = root_records(self.t1.read_bytes())
        cover = next(r for r in recs if r[1] == "COVER.BIN")
        self.assertEqual(recs[-1], cover)                       # appended: every other file keeps its id
        self.assertEqual(cover[3], mkdisc.COVER_SIZE)
        self.assertEqual(mkdisc.COVER_SIZE, 53248)
        xdir = next(r for r in recs if r[1] == "XBAND")
        xb = mkdisc.find(tr, xdir[2], xdir[3], "XBAND.BIN")
        self.assertEqual(cover[2] + mkdisc.COVER_SIZE // USER, xb[2] + 40)      # the fixture's XBAND.BIN: 40 sectors
        self.assertGreaterEqual(cover[2], xb[2] + -(-xb[3] // USER))           # XBAND.BIN's record ends before it
        self.assertEqual(tr.extent(cover[2], cover[3]), bytes(mkdisc.COVER_SIZE))

    def test_a_filled_cover_moves_no_id(self):
        before = sb.read_disc_ids(self.cue)
        self.assertIsNotNone(before)
        t = bytearray(self.t1.read_bytes())
        tr, recs = root_records(bytes(t))
        cover = next(r for r in recs if r[1] == "COVER.BIN")
        for k in range(mkdisc.COVER_SIZE // USER):
            t[(cover[2] + k) * SECTOR:(cover[2] + k + 1) * SECTOR] = mode1_sector(cover[2] + k, b"AECV".ljust(USER, b"\x5a"))
        self.t1.write_bytes(bytes(t))
        self.assertEqual(sb.read_disc_ids(self.cue), before)


class TooSmall(unittest.TestCase):
    def test_an_extent_without_room_for_the_cover_is_refused(self):
        self.assertRaises(SystemExit, mkdisc.cover_at, 15 * USER + 1, 40 * USER)
        self.assertEqual(mkdisc.cover_at(14 * USER, 40 * USER), 14 * USER)


class Overlap(unittest.TestCase):
    def test_a_slot_another_file_names_is_refused(self):
        files = {"XBAND/XBAND.BIN": (100, 40 * USER), "XBAND/DRAMDB.BIN": (140, 5 * USER), "A.BIN": (130, USER)}
        self.assertEqual(mkdisc.cover_clashes(files, 114), ["A.BIN"])
        del files["A.BIN"]
        self.assertEqual(mkdisc.cover_clashes(files, 114), [])
        self.assertEqual(mkdisc.cover_clashes(files, 115), ["XBAND/DRAMDB.BIN"])
        files["RSG/ST31.CDA"] = (110, 1589 * USER)          # an audio track's placeholder (Radiant Silvergun): no data here
        self.assertEqual(mkdisc.cover_clashes(files, 114), [])


class HelperIds(unittest.TestCase):
    def test_the_helper_reads_a_disc_with_a_cover_as_without(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        a = sb.read_disc_ids(test_games.make_disc(os.path.join(d, "a"), "X", 0x1234))
        b = sb.read_disc_ids(test_games.make_disc(os.path.join(d, "b"), "X", 0x1234, cover=True))
        c = sb.read_disc_ids(test_games.make_disc(os.path.join(d, "c"), "X", 0x1234, cover=b"\x77"))
        self.assertIsNotNone(a)
        self.assertEqual((a, a), (b, c))


if __name__ == "__main__":
    unittest.main()
