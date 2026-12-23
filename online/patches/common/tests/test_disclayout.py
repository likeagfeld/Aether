#!/usr/bin/env python3
"""disclayout.py on a small made-up disc: each layout's tree, tables, sizes and sectors, and every check it makes with
a disc that must fail it.
  /usr/bin/python3 -m unittest -v test_disclayout"""

import argparse
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

COMMON = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(COMMON))
import disclayout as dl  # noqa: E402
import front  # noqa: E402
from mkdisc import SECTOR, USER, mode1_sector, records  # noqa: E402

DATE = bytes((96, 7, 1, 12, 0, 0, 36))
TRACK, ROOT = 40, 20            # sectors in the retail Track 01; its root directory
FILES = (("0GAME.BIN", 24, b"GAME" * 700), ("DATA.BIN", 26, b"DATA" * 100))
AUDIO = ("BGM.DA", TRACK + 150, 5000)


def u32le(b, off):
    return struct.unpack_from("<I", b, off)[0]


def track01(subdirs=()):
    """subdirs: (name, lba), each one sector with one file, 30 on."""
    user = {n: bytes(USER) for n in range(TRACK)}
    user[0] = b"SEGA SEGASATURN ".ljust(USER, b"\0")
    pvd = bytearray(USER)
    pvd[0:6] = b"\x01CD001"
    pvd[80:88] = dl.both(TRACK + 150)
    pvd[132:140] = dl.both(10)
    struct.pack_into("<I", pvd, 140, 18)
    struct.pack_into(">I", pvd, 148, 19)
    pvd[156:190] = dl.dir_record("\0", ROOT, USER, True, DATE)
    user[16], user[17] = bytes(pvd), b"\xffCD001".ljust(USER, b"\0")
    raws = []
    for name, lba, data in FILES:
        raws.append(dl.dir_record(name, lba, len(data), False, DATE))
        for k in range(-(-len(data) // USER)):
            user[lba + k] = data[k * USER:(k + 1) * USER].ljust(USER, b"\0")
    for name, lba in subdirs:
        raws.append(dl.dir_record(name, lba, USER, True, DATE))
        user[lba] = dl.pack_dir(lba, USER, ROOT, USER, [dl.dir_record("IN.BIN", 26, 400, False, DATE)], DATE)
    raws.append(dl.dir_record(*AUDIO, False, DATE))
    user[ROOT] = dl.pack_dir(ROOT, USER, ROOT, USER, raws, DATE)
    return b"".join(bytes(mode1_sector(n, user[n])) for n in range(TRACK))


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="disclayout-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        (self.tmp / "loader.bin").write_bytes(b"OURS" * 300)
        ap = argparse.ArgumentParser()
        front.args(ap)
        self.args = ap.parse_args(["--loader", str(self.tmp / "loader.bin")])
        self.blobs = front.blobs(self.args)
        self.ip = bytearray(b"OUR IP".ljust(0x2000, b"\0"))

    def disc(self, data=None):
        (self.tmp / "src.bin").write_bytes(data or track01())
        (self.tmp / "audio.bin").write_bytes(b"AUDIO")
        (self.tmp / "src.cue").write_text('FILE "src.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                                          'FILE "audio.bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:02:00\n')
        return dl.Disc(self.tmp / "src.cue")

    def lay_out(self, d, **kw):
        d.cut()
        d.lay_out(self.blobs, "GAME", "GAMEINF", "GIP.BIN", self.ip, 0x47414D01, "A GAME", **kw)
        return d

    def fails(self, message, call, *args, **kw):
        with self.assertRaises(SystemExit) as e:
            call(*args, **kw)
        self.assertEqual(str(e.exception), message)


class Layout(Case):
    OURS = ["FLD_KNL.BIN", "GAME", "GAMEINF", "GIP.BIN", "XBAND", "XBMAP.BIN"]
    STOCK = ["0GAME.BIN", "DATA.BIN", "BGM.DA"]

    def check(self, d, names):
        """What holds in every layout; names: the new root's."""
        self.assertEqual(d.names(), names)
        self.assertEqual(d.names("GAME"), self.STOCK)
        self.assertEqual(d.dir("GAME")[0], ROOT)
        self.assertEqual(d.file("0")[1], self.blobs["LOADER.BIN"])
        self.assertEqual(d.file("GIP.BIN")[1], self.ip)
        self.assertEqual(d.names("XBAND"), ["DRAMDB.BIN", "XBAND.BIN", "XBAND.DAT"])
        self.assertEqual(d.names("GAMEINF"), ["GAMEINFO.BIN", "XBLIBNET.BIN"])
        for name, lba, data in FILES:
            rec, got = d.file(name, "GAME")
            self.assertEqual((rec[2], got), (lba, data))
        self.assertEqual((d.moved, d.record("BGM.DA", "GAME")[2]), (1, AUDIO[1] + d.delta))
        self.assertEqual(d.sectors(), TRACK + d.delta)
        self.assertEqual(d.sectors(), d.end + 150)
        pvd = d.t1.user(16)
        self.assertEqual(u32le(pvd, 80), TRACK + 150 + d.delta)
        self.assertEqual((u32le(pvd, 158), u32le(pvd, 166)), d.root)
        for r in records(d.t1, *d.root):
            if r[4] and r[1] not in (".", ".."):
                up = [x[2:4] for x in records(d.t1, *r[2:4]) if x[1] == ".."]
                self.assertEqual(up, [d.root], r[1])
        for n in range(d.last, d.sectors()):
            d.check_ecc(n)
        self.assertFalse(any(any(d.t1.user(n)) for n in range(d.sectors() - 150, d.sectors())))

    def table(self, d, at, big):
        pvd = d.t1.user(16)
        raw = d.t1.user(struct.unpack_from(">I" if big else "<I", pvd, at)[0])
        out, i = [], 0
        while i < u32le(pvd, 132):
            n = raw[i]
            lba, up = struct.unpack_from(">IH" if big else "<IH", raw, i + 2)
            out.append((raw[i + 8:i + 8 + n].decode(), lba, up))
            i += 8 + n + (n & 1)
        self.assertFalse(any(raw[i:]))
        return out

    def check_tables(self, d, subdirs=()):
        want = [("\0", d.root[0], 1)] + [(n, d.dir(n)[0], 1) for n in ("GAME", "GAMEINF", "XBAND")] + \
            [(n, lba, 2) for n, lba in subdirs]
        self.assertEqual(self.table(d, 140, False), want)
        self.assertEqual(self.table(d, 148, True), want)

    def test_our_files_alone_in_the_root(self):
        d = self.lay_out(self.disc())
        self.check(d, ["0"] + self.OURS)
        self.check_tables(d)
        self.assertEqual((d.last, d.root), (27, (27, USER)))
        self.assertEqual(u32le(d.t1.user(16), 140), 18)

    def test_the_retail_files_in_the_root_after_ours_or_before(self):
        d = self.lay_out(self.disc(), order=lambda ours, stock: ["0"] + ours + stock)
        self.check(d, ["0"] + self.OURS + self.STOCK)
        self.assertEqual(d.root[1], 2 * USER)
        d = self.lay_out(self.disc(), order=lambda ours, stock: ["0"] + stock + ours)
        self.check(d, ["0"] + self.STOCK + self.OURS)
        self.check_tables(d)

    def test_new_path_tables_before_the_root_and_folders_under_the_games(self):
        subdirs = (("BB", 30), ("AA", 31))
        d = self.disc(track01(subdirs))
        self.STOCK = ["0GAME.BIN", "DATA.BIN", "BB", "AA", "BGM.DA"]
        self.lay_out(d, new_tables=True)
        self.assertEqual((d.last, d.root[0]), (32, 34))
        self.assertEqual([struct.unpack_from(f, d.t1.user(16), o)[0] for f, o in
                          (("<I", 140), ("<I", 144), (">I", 148), (">I", 152))], [32, 0, 33, 0])
        self.check_tables(d, sorted(subdirs))
        d = self.lay_out(self.disc(track01(subdirs)), order=lambda ours, stock: ["0"] + ours + stock)
        self.assertEqual(d.names(), ["0"] + self.OURS + self.STOCK)
        self.check_tables(d, sorted(subdirs))                       # listed in the root too, once in the tables

    def test_the_games_own_new_files(self):
        """A program grown into new sectors before the layout's, and one more file in the root."""
        d = self.disc()
        d.cut()
        big = b"GAME" * 1000
        rec = d.record("0GAME.BIN")
        d.set_extent(rec, d.append(big), len(big))
        d.lay_out(self.blobs, "GAME", "GAMEINF", "GIP.BIN", self.ip, 1, "A GAME", extra=[("HOOK.BIN", b"HOOK")])
        self.assertEqual(d.names(), ["0", "FLD_KNL.BIN", "GAME", "GAMEINF", "GIP.BIN", "HOOK.BIN", "XBAND", "XBMAP.BIN"])
        got, data = d.file("0GAME.BIN", "GAME")
        self.assertEqual((got[2], got[3], data), (27, 4000, big))
        self.assertEqual((d.root[0], d.record("HOOK.BIN")[2], d.record("0")[2]), (29, 32, 33))
        self.assertEqual(d.names("GAME"), self.STOCK)
        cue = d.write(self.tmp / "out", "NAME")
        self.assertEqual(dl.read_files(cue, ["HOOK.BIN", "GAME/0GAME.BIN"]), {"HOOK.BIN": b"HOOK", "GAME/0GAME.BIN": big})
        got = dl.listing(cue)
        self.assertEqual((got["GAME"], got["GAME/0GAME.BIN"]), ((ROOT, USER, 3 + 1), (27, 4000, 2)))
        self.assertEqual(dl.system_area(cue)[:15], b"SEGA SEGASATURN")

    def test_new_sectors_in_the_retail_layout(self):
        """append and close alone: the retail root as it was, the audio record moved with the track."""
        d = self.disc()
        d.cut()
        self.assertEqual((d.append(b"X" * 2049), d.append(b""), d.append(b"Y")), (27, 29, 30))
        d.close()
        self.assertEqual((d.end, d.delta, d.sectors()), (31, 141, 181))
        self.assertEqual((d.root, d.names()), ((ROOT, USER), self.STOCK))
        self.assertEqual(d.record("BGM.DA")[2:4], (AUDIO[1] + 141, AUDIO[2]))
        self.assertEqual(u32le(d.t1.user(16), 80), TRACK + 150 + 141)
        for n in range(d.sectors()):
            d.check_ecc(n)

    def test_finish_leaves_our_tree_and_reads_the_disc_back(self):
        d = self.lay_out(self.disc())
        cue = d.write(self.tmp / "out", "NAME")
        self.assertEqual(cue.read_text(), (self.tmp / "src.cue").read_text().replace("src.bin", "NAME (Track 01).bin"))
        self.assertEqual((self.tmp / "out" / "audio.bin").read_bytes(), b"AUDIO")
        self.assertEqual((self.tmp / "src.bin").read_bytes(), track01())             # never written
        c = dl.finish(self.args, cue, self.blobs, "GIP.BIN", self.ip, "GAME", "0GAME.BIN")
        self.assertEqual(c.names(), ["0", "GAME", "GIP.BIN", "AETHER", "AETHER.DSC"])
        self.assertIn(b"title A GAME\nid 47414D01\ngame GAME\n", bytes(c.file("AETHER.DSC")[1]))


class Checks(Case):
    def test_a_disc_whose_sectors_we_cannot_rebuild(self):
        d = self.disc()
        d.check_ecc(24)
        d.t1.data[24 * SECTOR + 2070] ^= 1
        self.fails("EDC/ECC rebuild does not reproduce the original sector; refusing", d.check_ecc, 24)

    def test_a_retail_root_with_folders(self):
        self.disc().check_flat()
        self.fails("the source root has directories; this layout expects the flat stock disc",
                   self.disc(track01([("SUB", 30)])).check_flat)

    def test_data_after_the_last_file(self):
        for lba, kw, message in ((TRACK - 1, {}, "sectors after the last file are not empty"),
                                 (27, {"full": "another"}, "another"), (TRACK - 3, {"runout": 2},
                                                                        "sectors after the last file are not empty")):
            d = self.disc()
            d.t1.write_user(lba, b"\1" + bytes(USER - 1))
            self.fails(message, d.cut, **kw)
        d = self.disc()
        d.t1.write_user(TRACK - 2, b"\1" + bytes(USER - 1))
        d.cut(runout=2)
        self.assertEqual((d.last, d.sectors()), (27, 27))

    def test_a_folder_too_small_for_its_records(self):
        raws = [dl.dir_record("F%d.BIN" % k, 24, 4, False, DATE) for k in range(60)]
        self.fails("directory needs 2594 bytes, has 2048", dl.pack_dir, ROOT, USER, ROOT, USER, raws, DATE)
        two = dl.pack_dir(ROOT, 2 * USER, ROOT, USER, raws, DATE)
        self.assertEqual(two[USER], len(raws[0]))                   # a record starts the second sector, none straddles

    def test_path_tables_past_a_sector(self):
        d = self.disc()
        pvd = bytearray(d.t1.user(16))
        pvd[132:140] = dl.both(USER + 1)
        d.t1.write_user(16, bytes(pvd))
        self.fails("path table does not fit one sector", self.lay_out, d)
        old, dl.path_tables = dl.path_tables, lambda t: sys.exit("the path table grows past its sectors")
        try:
            self.fails("path table does not fit one sector", self.lay_out, self.disc())
        finally:
            dl.path_tables = old

    def test_a_file_bigger_than_its_sectors(self):
        d = self.disc()
        dl.rewrite_file(d.t1, d.record("DATA.BIN"), b"X" * USER)
        self.assertEqual(d.file("DATA.BIN")[1], b"X" * USER)
        before = bytes(d.t1.data)
        self.fails("DATA.BIN: 2049 bytes do not fit the extent", dl.rewrite_file, d.t1, d.record("DATA.BIN"),
                   b"X" * (USER + 1))
        self.assertEqual(bytes(d.t1.data), before)

    def test_a_literal_that_is_not_the_stock_one(self):
        blob = bytearray(struct.pack(">II", 0x1234, 0x5678))
        lits = ((0x1000, 0x1234, "_a"), (0x1004, 0x5678, "_b"))
        self.fails("literal at 00001004 is not 00005679", dl.patch_lits, blob, 0x1000,
                   (lits[0], (0x1004, 0x5679, "_b")), {"_a": 1, "_b": 2})
        self.assertEqual(blob, struct.pack(">II", 0x1234, 0x5678))
        dl.patch_lits(blob, 0x1000, lits, {"_a": 1, "_b": 2})
        self.assertEqual(blob, struct.pack(">II", 1, 2))

    def test_a_hook_that_is_not_its_link_maps(self):
        sym = {"_hook_start": 0x1000, "_image_end": 0x1010, "_text2": 0x2000, "_text2_end": 0x2004}
        self.assertEqual(dl.split_hook(b"I" * 12 + b"BOOT", sym), (b"I" * 12, b"BOOT"))
        for hook, change in ((b"I" * 17 + b"BOOT", {}), (b"BOOT", {}), (b"I" * 12, {"_text2_end": 0x2000})):
            s = dict(sym, **change)
            self.fails("hook.bin does not match its hook.sym (.text2 %d bytes, image 16)" % (s["_text2_end"] - 0x2000),
                       dl.split_hook, hook, s)

    def test_an_ip_tail_in_use(self):
        ip = bytearray(64)
        dl.put_hook(ip, 32, b"HOOK")
        self.assertEqual(ip[32:36], b"HOOK")
        ip = bytearray(64)
        ip[20] = 1
        dl.put_hook(bytearray(ip), 32, b"HOOK")
        self.fails("IP tail is not empty", dl.put_hook, ip, 32, b"HOOK", 16)
        ip[63] = 1
        self.fails("IP tail is not empty", dl.put_hook, ip, 32, b"HOOK")

    def test_a_written_disc_that_is_not_what_we_laid_out(self):
        cue = self.lay_out(self.disc()).write(self.tmp / "out", "NAME")
        for want, ip, game, blobs in (("LOADER first", self.ip, "0GAME.BIN", dict(self.blobs, **{"LOADER.BIN": b"X"})),
                                      ("GAME/OTHER.BIN first", self.ip, "OTHER.BIN", self.blobs),
                                      ("GIP.BIN", self.ip[:-1] + b"X", "0GAME.BIN", self.blobs)):
            with self.assertRaises(AssertionError) as e:
                dl.finish(self.args, cue, blobs, "GIP.BIN", ip, "GAME", game)
            self.assertEqual(str(e.exception), "verify failed (%s)" % want)


if __name__ == "__main__":
    unittest.main()
