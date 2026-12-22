"""online/tools/test_mkdisc_ownboot.py -- mkdisc.py --own-boot: the payload names the disc's files instead of carrying
copies, the old launcher, library and descriptions leave the disc and its tree, the image is AETHER/SB.BIN, and
AETHER.DSC describes it."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "helper"))
import mkdisc  # noqa: E402
import oldnet  # noqa: E402
import mkonline  # noqa: E402
import sbhelper  # noqa: E402
from mkcue import mode1_sector  # noqa: E402

USER = 2048
SIZE = struct.calcsize(mkdisc.PAYLOAD_FMT)
LIB, IP, FLD, GAME, DAT = (bytes((i * k + 3) & 0xFF or 1 for i in range(n)) for k, n in ((5, 3000), (7, 0x2000), (11, 77),
                                                                                           (13, 2100), (17, 900)))


def rec(name, lba, size, is_dir=False):
    n = name.encode()
    r = bytearray(33 + len(n) + (len(n) + 1) % 2)
    r[0] = len(r)
    r[2:10] = struct.pack("<I", lba) + struct.pack(">I", lba)
    r[10:18] = struct.pack("<I", size) + struct.pack(">I", size)
    r[25] = 2 if is_dir else 0
    r[32] = len(n)
    r[33:33 + len(n)] = n
    return bytes(r)


def xbmap():
    m = bytearray(68)
    for k, s in enumerate((b"GAME", b"XBINFO", b"GAMEINFO.BIN")):
        m[4 + 16 * k:4 + 16 * k + len(s)] = s
    m[52] = 1
    return bytes(m)


def gameinfo():
    info = bytearray(288)
    info[0:4] = struct.pack(">I", 0x10004)
    info[8:8 + 9] = b"TEST GAME"
    info[0xC8:0xC8 + 8], info[0xD8:0xD8 + 9] = b"XBIP.BIN", b"XBLIB.BIN"
    return bytes(info)


DSC = b"AETHER DISC 1\ntitle TEST GAME\nid 00010004\ngame GAME\ninfo XBINFO\nip XBIP.BIN\ntrack 1\nlib XBLIB.BIN\n" \
      b"launcher FLD_KNL.BIN\n"


def path_table(big, dirs):
    return b"".join(bytes([len(n), 0]) + struct.pack(">I" if big else "<I", lba) + struct.pack(">H" if big else "<H", par) +
                    n + bytes(len(n) & 1) for n, lba, par in dirs)


DIRS = ((b"\0", 18, 1), (b"GAME", 20, 1), (b"XBAND", 21, 1), (b"XBINFO", 19, 1))


def track01(described=False):
    """Root 18 (FLD_KNL.BIN, GAME/, XBAND/, XBINFO/, XBIP.BIN, XBMAP.BIN), XBINFO/ 19 (GAMEINFO.BIN, XBLIB.BIN), GAME/ 20
    (0.BIN), XBAND/ 21 (XBAND.BIN with room for COVER.BIN, XBAND.DAT), path tables 22 and 23. described: AETHER.DSC in
    XBMAP.BIN's place and no GAMEINFO."""
    files = {"XBMAP.BIN": DSC if described else xbmap(), "GAMEINFO.BIN": gameinfo(), "XBLIB.BIN": LIB, "XBIP.BIN": IP,
             "FLD_KNL.BIN": FLD, "0.BIN": GAME, "XBAND.BIN": b"#121#\x00".ljust(40 * USER, b"X"), "XBAND.DAT": DAT}
    if described:
        del files["GAMEINFO.BIN"]
    at, lba = {}, 24
    for n, b in files.items():
        at[n] = lba
        lba += -(-len(b) // USER)
    r = lambda n: rec(n + ";1", at[n], len(files[n]))  # noqa: E731
    root = (rec("\0", 18, USER, True) + rec("\1", 18, USER, True) + r("FLD_KNL.BIN") + rec("GAME", 20, USER, True) +
            rec("XBAND", 21, USER, True) + rec("XBINFO", 19, USER, True) + r("XBIP.BIN") +
            (rec("AETHER.DSC;1", at["XBMAP.BIN"], len(DSC)) if described else r("XBMAP.BIN")))
    sub = lambda me, names: (rec("\0", me, USER, True) + rec("\1", 18, USER, True) +  # noqa: E731
                             b"".join(r(n) for n in names))
    info = ("XBLIB.BIN",) if described else ("GAMEINFO.BIN", "XBLIB.BIN")
    sectors = {18: root, 19: sub(19, info), 20: sub(20, ("0.BIN",)), 21: sub(21, ("XBAND.BIN", "XBAND.DAT")),
               22: path_table(False, DIRS), 23: path_table(True, DIRS)}
    pvd = bytearray(USER)
    pvd[0], pvd[1:6], pvd[6] = 1, b"CD001", 1
    size = len(sectors[22])
    pvd[132:140], pvd[140:144], pvd[148:152] = struct.pack("<I", size) + struct.pack(">I", size), struct.pack("<I", 22), \
        struct.pack(">I", 23)
    pvd[156:156 + 34] = rec("\0", 18, USER, True)
    sectors[16] = bytes(pvd)
    sectors[17] = b"\xffCD001"
    for n, lb in at.items():
        for k in range(0, len(files[n]), USER):
            sectors[lb + k // USER] = files[n][k:k + USER]
    return b"".join(bytes(mode1_sector(n, sectors.get(n, b"").ljust(USER, b"\0"))) for n in range(lba + 2)), at


class Disc(unittest.TestCase):
    MKDISC = os.path.join(HERE, "mkdisc.py")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ownboot-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.image = self.tmp / "switchboard.bin"
        self.image.write_bytes(b"SWITCHBOARD".ljust(1000, b"\x5a"))

    def build(self, *args, described=False, mkdisc_py=None, name="T"):
        src = self.tmp / ("src-" + name)
        src.mkdir()
        t1, self.at = track01(described)
        (src / "T (Track 1).bin").write_bytes(t1)
        (src / "T.cue").write_text('FILE "T (Track 1).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
        out = self.tmp / ("out-" + name)
        r = subprocess.run([sys.executable, "-I", mkdisc_py or self.MKDISC, str(src / "T.cue"), str(out), "--image",
                            str(self.image), "--mailbox", "06003FFC", *args], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.cue = out / "T SWITCHBOARD.cue"
        return mkdisc.Track(out / "T SWITCHBOARD (Track 01).bin")

    def root(self, t):
        pvd = t.user(16)
        return struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]

    def blob(self, t):
        return t.extent(*mkdisc.front_image(t)[1][2:4])

    def names(self, t, *path):
        d = self.root(t)
        for p in path:
            d = mkdisc.find(t, *d, p)[2:4]
        return [r[1] for r in mkdisc.records(t, *d)]

    def payload(self, t):
        blob = self.blob(t)
        at = blob.index(b"FDP3")
        v = struct.unpack(mkdisc.PAYLOAD_FMT, blob[at:at + SIZE])
        return v, blob[at + SIZE + 4:]


class OwnBoot(Disc):
    def test_the_payload_names_the_ip_on_the_disc_and_carries_no_copies(self):
        t = self.build("--own-boot")
        v, rest = self.payload(t)
        self.assertEqual(v[-3:], (0, 0, 28))
        self.assertEqual(rest, b"AOF1" + struct.pack(">6I", self.at["XBIP.BIN"], len(IP), 0, 0, 0, 0))
        for old in (LIB, IP, FLD):
            self.assertNotIn(old[:64], self.blob(t))

    def test_the_image_and_its_folder_take_our_names(self):
        t = self.build("--own-boot")
        self.assertEqual(self.names(t, "AETHER"), [".", "..", "SB.BIN"])
        self.assertEqual(mkdisc.front_image(t)[1][2], self.at["XBAND.BIN"])
        self.assertNotIn(b"XBAND", b"".join(t.user(k) for k in (18, 21, 22, 23)))

    def test_no_old_launcher_library_description_or_front_end_file_is_left(self):
        t = self.build("--own-boot")
        for n, b in (("FLD_KNL.BIN", FLD), ("XBLIB.BIN", LIB), ("GAMEINFO.BIN", gameinfo()), ("XBAND.DAT", DAT)):
            self.assertEqual(t.extent(self.at[n], len(b)), bytes(len(b)), n)
        self.assertNotIn(xbmap()[4:52], t.data)
        self.assertEqual(self.names(t), [".", "..", "GAME", "AETHER", "XBIP.BIN", "AETHER.DSC", "COVER.BIN"])
        self.assertEqual(t.user(19), bytes(USER))

    def test_the_path_tables_follow_the_tree(self):
        t = self.build("--own-boot")
        want = ((b"\0", 18, 1), (b"AETHER", 21, 1), (b"GAME", 20, 1))
        pvd = t.user(16)
        n = struct.unpack("<I", pvd[132:136])[0]
        self.assertEqual((t.user(22)[:n], t.user(23)[:n]), (path_table(False, want), path_table(True, want)))

    def test_the_description_takes_the_old_maps_place(self):
        t = self.build("--own-boot")
        d = mkdisc.find(t, *self.root(t), "AETHER.DSC")
        self.assertEqual(d[2], self.at["XBMAP.BIN"])
        self.assertEqual(mkdisc.desc_parse(t.extent(*d[2:4])),
                         dict(title="TEST GAME", id=0x10004, game="GAME", info=None, ip="XBIP.BIN", track=1,
                              lib=None, launcher=None))

    def test_the_payload_counts_the_game_directory_in_the_new_root(self):
        t = self.build("--own-boot")
        v, _ = self.payload(t)
        self.assertEqual((v[3], self.names(t)[v[3]]), (2, "GAME"))

    def test_the_match_id_is_the_old_files_crc(self):
        a, b = self.build(name="a"), self.build("--own-boot", name="b")
        self.assertEqual(self.payload(a)[0][2], self.payload(b)[0][2])
        self.assertEqual(self.payload(b)[0][2], zlib.crc32(gameinfo() + IP + LIB + GAME))

    def test_the_helper_reads_its_ids(self):
        self.build("--own-boot")
        got = sbhelper.read_disc_ids(str(self.cue))
        self.assertEqual(got[:2], (zlib.crc32(gameinfo() + IP + LIB + GAME), "TEST GAME"))

    def test_a_second_pass_changes_nothing(self):
        t = self.build("--own-boot")
        tree = mkdisc.Track(self.cue.parent / "T SWITCHBOARD (Track 01).bin")
        desc, _, old = mkdisc.disc_desc(tree, self.root(tree))
        before = bytes(tree.data)
        mkdisc.own_tree(tree, desc, old, False)
        self.assertEqual(bytes(tree.data), before)
        self.assertEqual(old, [])
        self.assertTrue(t)

    def test_a_library_named_in_the_description_or_the_file_block_is_found(self):
        """oldnet.names_a_library, gate 3's check of every lockstep disc in the feed."""
        t = self.build("--own-boot")
        self.assertEqual(oldnet.names_a_library(t), [])
        d = mkdisc.find(t, *self.root(t), "AETHER.DSC")
        sb = mkdisc.front_image(t)[1]
        for rec, old, new, why in ((d, b"lib -", b"lib X", "AETHER.DSC names lib X"),
                                   (d, b"launcher -", b"launcher X", "AETHER.DSC names launcher X")):
            keep = t.user(rec[2])
            t.write_user(rec[2], keep.replace(old, new))
            self.assertEqual(oldnet.names_a_library(t), [why])
            t.write_user(rec[2], keep)
        end = sb[3] - 28
        for k, why in ((12, "the AOF1 block has a library"), (20, "the AOF1 block has a launcher")):
            lba, off = sb[2] + (end + k) // USER, (end + k) % USER
            keep = t.user(lba)
            t.write_user(lba, keep[:off] + b"\0\0\0\1" + keep[off + 4:])
            self.assertEqual(oldnet.names_a_library(t), [why])
            t.write_user(lba, keep)
        lba, off = sb[2] + end // USER, end % USER
        t.write_user(lba, t.user(lba)[:off] + b"XXXX" + t.user(lba)[off + 4:])
        self.assertEqual(oldnet.names_a_library(t), ["no AOF1 block: the image carries its own copies"])

    def test_the_named_ip_is_the_descriptions_not_the_boot_sectors(self):
        t = self.build("--own-boot")
        self.assertEqual(oldnet.named_ip(t), IP)
        self.assertNotEqual(t.user(0)[:64], IP[:64])

    def test_keep_retail_keeps_the_discs_own_files_unreferenced(self):
        """The user (2026-12-21): a retail disc's own old files stay on the disc, untouched and unreferenced: nothing
        loads its library or boots its old launcher (rule 1). The launcher slot is ours (size 0), the library none."""
        t = self.build("--own-boot", "--keep-retail")
        v, rest = self.payload(t)
        self.assertEqual(rest, b"AOF1" + struct.pack(">6I", self.at["XBIP.BIN"], len(IP), 0, 0, 0, 0))
        d = mkdisc.find(t, *self.root(t), "AETHER.DSC")
        self.assertIsNone(mkdisc.desc_parse(t.extent(*d[2:4]))["launcher"])
        self.assertIsNone(mkdisc.desc_parse(t.extent(*d[2:4]))["lib"])
        self.assertEqual(t.extent(self.at["XBLIB.BIN"], len(LIB)), LIB)
        self.assertEqual(t.extent(self.at["FLD_KNL.BIN"], len(FLD)), FLD)
        self.assertEqual(t.extent(self.at["XBAND.DAT"], len(DAT)), DAT)
        self.assertEqual(self.names(t, "XBINFO"), [".", "..", "XBLIB.BIN"])
        self.assertEqual(self.names(t, "AETHER"), [".", "..", "SB.BIN", "XBAND.DAT"])


class Described(Disc):
    def test_a_disc_with_our_description_needs_no_old_files(self):
        for args in ((), ("--own-boot",)):
            t = self.build(*args, described=True, name="d%d" % len(args))
            v, rest = self.payload(t)
            self.assertEqual((v[1], v[3], v[4], v[6].rstrip(b"\0")), (0x10004, 3 - len(args), 1, b"TEST GAME"))
            self.assertEqual(v[2], zlib.crc32(DSC + IP + LIB + GAME))


class Unchanged(Disc):
    def test_without_own_boot_the_disc_is_the_old_mkdisc_s(self):
        old = self.tmp / "mkdisc_old.py"
        src = subprocess.run(["git", "-C", REPO, "show", "306d94dd1:online/tools/mkdisc.py"], stdout=subprocess.PIPE,
                             check=True).stdout
        old.write_bytes(src)
        shutil.copy(os.path.join(HERE, "mkcue.py"), str(self.tmp / "mkcue.py"))
        a, b = self.build(name="new"), self.build(mkdisc_py=str(old), name="old")
        self.assertEqual(a.data, b.data)


class OnlineSwitch(unittest.TestCase):
    """Every lockstep disc mkonline makes boots on our own chain; there is no other build of one."""
    LOCKSTEP = [n for n, g in mkonline.GAMES.items() if "--mailbox" in g.args]

    def test_every_lockstep_disc_boots_with_ours(self):
        self.assertGreater(len(self.LOCKSTEP), 20)
        for name in self.LOCKSTEP:
            self.assertEqual(mkonline.boot_args(name)[:3], ["--loader", mkonline.LOADER, "--own-boot"], name)

    def test_lockstep_discs_laid_out_with_the_old_files_drop_them(self):
        for name in ("SBGAREG", "SBFV", "SBVF2", "SBGH", "SBBLAST", "SBBR", "SBWC2", "SBRSG"):
            self.assertEqual(mkonline.boot_args(name), ["--loader", mkonline.LOADER, "--own-boot"], name)

    def test_retail_files_are_kept(self):
        self.assertEqual(mkonline.boot_args("SBBOMB"), ["--loader", mkonline.LOADER, "--own-boot", "--keep-retail"])

    def test_patch_steps_take_our_loader_never_a_library(self):
        for name in self.LOCKSTEP:
            got = mkonline.patch_args(name)
            self.assertFalse(any("{lib}" in g or "LOADER.BIN" in g for g in got), (name, got))
            self.assertEqual(got, ["--loader", mkonline.LOADER], name)

    def test_relay_discs_keep_their_own(self):
        for name in ("SBVON", "SBPB3", "SBDAY"):
            self.assertEqual(mkonline.boot_args(name), [], name)


if __name__ == "__main__":
    unittest.main()
