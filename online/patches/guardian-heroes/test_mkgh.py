#!/usr/bin/env python3
"""mkgh.py against the retail disc, on the host: what the online disc unlocks.

  ./build.sh && GH_CUE="Guardian Heroes (USA).cue" /usr/bin/python3 -m unittest -v test_mkgh
(skipped without GH_CUE or build/hook.bin; Moved needs the same). Never writes to GH_CUE's folder."""

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
sys.path.insert(0, str(HERE))
import mkdisc  # noqa: E402
import mkgh  # noqa: E402

CUE = os.environ.get("GH_CUE")


def disc_file(t, name):
    pvd = t.user(16)
    root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    rec = next(r for r in mkdisc.records(t, *root) if r[1] == name)
    return t.extent(*rec[2:4])


def word(blob, base, at):
    return struct.unpack(">H", blob[at - base:at - base + 2])[0]


@unittest.skipUnless(CUE and (HERE / "build" / "hook.bin").exists(), "needs GH_CUE and ./build.sh")
class Unlocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gh-test-")
        for f in mkdisc.parse_cue(Path(CUE))[1:]:
            (Path(cls.tmp) / f).touch()     # the audio tracks: never read here
        subprocess.run(["/usr/bin/python3", "-I", str(HERE / "mkgh.py"), CUE, cls.tmp, "--plain", "--name", "T",
                        "--hook", str(HERE / "build" / "hook.bin")], check=True, stdout=subprocess.DEVNULL)
        cls.t = mkdisc.Track(Path(cls.tmp) / "T (Track 01).bin")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_fresh_save_stores_1_for_every_unlock(self):
        """0x06004B1C: the roster, the 16 versus stage bytes, the 7 endings and the option tier take r14 (1)."""
        krnl = disc_file(self.t, "0KRNL.BIN")
        for at in (0x06004B60, 0x06004B68, 0x06004B6E, 0x06004B88, 0x06004B90, 0x06004BA0):
            self.assertEqual(word(krnl, mkgh.KRNL_BASE, at), 0x25E0, "%08X" % at)      # mov.b r14,@r5
        self.assertEqual(word(krnl, mkgh.KRNL_BASE, 0x06004B52), 0x21E0)               # mov.b r14,@r1 (0x0601D7CE)

    def test_every_versus_stage_and_the_option_tier_whatever_the_save(self):
        """A save made before this disc: VSTART's stage steps and OPTION's tier no longer read the save's locks."""
        vs = disc_file(self.t, "VSTART.BIN")
        for at in (0x06064946, 0x06064970):
            self.assertEqual(word(vs, mkgh.OVERLAY_BASE, at), 0xE001)                 # mov #1,r0
            self.assertEqual(word(vs, mkgh.OVERLAY_BASE, at + 2), 0x2008)             # tst r0,r0: the step takes it
        self.assertEqual(word(disc_file(self.t, "OPTION.BIN"), mkgh.OVERLAY_BASE, 0x060607F8), 0xE101)    # mov #1,r1

    def test_the_movie_steps_and_text2_rides_on_bup_chk(self):
        """DEMO.BIN's vblank-in calls hook_step for its pad step; BUP_CHK.BIN ends with the hook's .text2 (copied to
        0x06002E00 by hook_ovl)."""
        sym = mkgh.symbols(HERE / "build" / "hook.sym")
        demo = disc_file(self.t, "DEMO.BIN")
        self.assertEqual(struct.unpack(">I", demo[0x53C:0x540])[0], sym["_hook_step"])
        hook = (HERE / "build" / "hook.bin").read_bytes()
        text2 = hook[sym["_hook_end"] - mkgh.HOOK_BASE:]
        self.assertEqual(len(text2), sym["_text2_end"] - sym["_text2"])
        self.assertEqual(disc_file(self.t, "BUP_CHK.BIN")[mkgh.BUPCHK_SIZE:], text2)


def tree(t):
    """Every extent of the disc's tree as (path, first sector, sectors), and the sectors the volume itself holds."""
    pvd = t.user(16)
    out, todo = [], [("", struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0])]
    held = set(range(17)) | {struct.unpack("<I", pvd[140:144])[0], struct.unpack(">I", pvd[148:152])[0]}
    while todo:
        path, lba, size = todo.pop()
        out.append((path or "/", lba, -(-size // mkdisc.USER)))
        for r in mkdisc.records(t, lba, size):
            if r[1] in (".", ".."):
                continue
            if r[4]:
                todo.append((path + "/" + r[1], r[2], r[3]))
            else:
                out.append((path + "/" + r[1], r[2], max(1, -(-r[3] // mkdisc.USER))))
    return out, held


@unittest.skipUnless(CUE and (HERE / "build" / "hook.bin").exists(), "needs GH_CUE and ./build.sh")
class Moved(unittest.TestCase):
    """.text2 padded to its RAM limit (1,196 bytes) is past BUP_CHK.BIN's last sector."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="gh-test-"))
        build = HERE / "build"
        sym = (build / "hook.sym").read_text().splitlines()
        sym = [l for l in sym if not l.endswith(" _text2_end")] + ["%08x T _text2_end" % (mkgh.TEXT2 + 1196)]
        hook = build / "hook.bin"
        cls.pad = bytes(range(251)) * 5
        (cls.tmp / "wide.sym").write_text("\n".join(sym) + "\n")
        n = mkgh.symbols(build / "hook.sym")
        body = hook.read_bytes()[:n["_hook_end"] - mkgh.HOOK_BASE]
        cls.text2 = hook.read_bytes()[n["_hook_end"] - mkgh.HOOK_BASE:] + cls.pad[:1196 - (n["_text2_end"] - n["_text2"])]
        (cls.tmp / "wide.bin").write_bytes(body + cls.text2)
        (cls.tmp / "loader.bin").write_bytes(bytes(64))
        cls.src = mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(Path(CUE))[0])
        cls.out = {}
        for layout in ("plain", "online"):
            d = cls.tmp / layout
            d.mkdir()
            for f in mkdisc.parse_cue(Path(CUE))[1:]:
                (d / f).touch()
            subprocess.run(["/usr/bin/python3", "-I", str(HERE / "mkgh.py"), CUE, str(d), "--name", "T", "--hook",
                            str(cls.tmp / "wide.bin"), "--loader", str(cls.tmp / "loader.bin")] +
                           (["--plain"] if layout == "plain" else []), check=True, stdout=subprocess.DEVNULL)
            cls.out[layout] = mkdisc.Track(d / "T (Track 01).bin")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_file_reads_back_whole_through_its_record(self):
        for layout, t in self.out.items():
            b = disc_file(t, "BUP_CHK.BIN")
            self.assertEqual(len(b), mkgh.BUPCHK_SIZE + 1196, layout)
            self.assertEqual(b[mkgh.BUPCHK_SIZE:], self.text2, layout)
            self.assertEqual(b[:0x160], disc_file(self.src, "BUP_CHK.BIN")[:0x160])

    def test_no_other_file_changes_and_no_two_extents_overlap(self):
        patched = ("0KRNL.BIN", "VSTART.BIN", "OPTION.BIN", "DEMO.BIN", "BUP_CHK.BIN")
        stock = [r[1] for r in mkdisc.records(self.src, 20, 22528) if r[1] not in (".", "..") and r[1] not in patched]
        self.assertGreater(len(stock), 20)
        for layout, t in self.out.items():
            for name in stock:
                self.assertEqual(disc_file(t, name), disc_file(self.src, name), "%s %s" % (layout, name))
            extents, held = tree(t)
            moved = [e for e in extents if e[0].endswith("/BUP_CHK.BIN")][0]
            self.assertGreaterEqual(moved[1], 32784, layout)
            claimed = {}
            for path, lba, n in extents:
                for s in range(lba, lba + n):
                    self.assertNotIn(s, held, "%s %s" % (layout, path))
                    other = claimed.setdefault(s, path)
                    self.assertTrue(other == path or {other.rpartition("/")[2], path.rpartition("/")[2]} == {"0KRNL.BIN"} or
                                    other == "/GH" and path == "/0KRNL.BIN", "%s: %s and %s share %d" % (layout, other, path, s))

    def test_the_moved_sectors_and_their_record_carry_a_right_edc_and_ecc(self):
        for layout, t in self.out.items():
            pvd = t.user(16)
            rec = next(r for r in mkdisc.records(t, struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0])
                       if r[1] == "BUP_CHK.BIN")
            for lba in [rec[5]] + list(range(rec[2], rec[2] + -(-rec[3] // mkdisc.USER))):
                self.assertEqual(mkdisc.mode1_sector(lba, t.user(lba)), bytes(t.data[lba * mkdisc.SECTOR:(lba + 1) * mkdisc.SECTOR]), layout)

    def test_the_audio_tracks_keep_their_place(self):
        plain = (self.tmp / "plain" / "T.cue").read_text()
        self.assertEqual(plain, Path(CUE).read_text().replace(mkdisc.parse_cue(Path(CUE))[0], "T (Track 01).bin", 1))
        self.assertEqual(len(self.out["plain"].data), len(self.src.data))

    def test_a_disc_with_no_room_after_the_last_file_stops(self):
        disc = mkgh.Disc(CUE)
        last = max(r[2] + max(1, -(-r[3] // mkdisc.USER)) for r in disc.entries())
        disc.t1.data = disc.t1.data[:(last + 3) * mkdisc.SECTOR]
        with self.assertRaises(SystemExit) as e:
            mkgh.move_file(disc, disc.record("BUP_CHK.BIN"), bytes(6580))
        self.assertIn("no room", str(e.exception))

    def test_a_text2_that_fits_leaves_the_file_where_it_is(self):
        t = mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(Path(CUE))[0])
        stock = next(r for r in mkdisc.records(t, 20, 22528) if r[1] == "BUP_CHK.BIN")
        d = self.tmp / "fits"
        d.mkdir()
        for f in mkdisc.parse_cue(Path(CUE))[1:]:
            (d / f).touch()
        body = len((self.tmp / "wide.bin").read_bytes()) - 1196
        (self.tmp / "slim.bin").write_bytes((self.tmp / "wide.bin").read_bytes()[:body + 760])
        (self.tmp / "slim.sym").write_text((self.tmp / "wide.sym").read_text().replace(
            "%08x T _text2_end" % (mkgh.TEXT2 + 1196), "%08x T _text2_end" % (mkgh.TEXT2 + 760)))
        subprocess.run(["/usr/bin/python3", "-I", str(HERE / "mkgh.py"), CUE, str(d), "--plain", "--name", "T", "--hook",
                        str(self.tmp / "slim.bin")], check=True, stdout=subprocess.DEVNULL)
        got = next(r for r in mkdisc.records(mkdisc.Track(d / "T (Track 01).bin"), 20, 22528) if r[1] == "BUP_CHK.BIN")
        self.assertEqual(got[2], stock[2])


if __name__ == "__main__":
    unittest.main()
