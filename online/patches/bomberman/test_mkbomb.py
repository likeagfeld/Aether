#!/usr/bin/env python3
"""Rule 1 for Saturn Bomberman: the hook is its own file and RAM, Hudson's library is never loaded, no retail file is
written (mkbomb.py, bomb_sites.h, hook.ld, the built disc).

  BOMB_CUE="Saturn Bomberman (USA) (1S).cue" /usr/bin/python3 -m unittest -v test_mkbomb      (from patches/bomberman,
                                                                    after ./build.sh; skipped without BOMB_CUE)
"""

import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONLINE = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ONLINE / "tools"))
import mkdisc  # noqa: E402
import mkonline  # noqa: E402
from harness import boot_sites  # noqa: E402

CUE = os.environ.get("BOMB_CUE")
BUILD = HERE / "build"
LIB_LO, LIB_HI = 0x06002F00, 0x06006000      # where the retail disc keeps Hudson's library: nothing loads it now
KRNL = 0x06006000


def symbols():
    return dict((w[2], int(w[0], 16)) for w in (ln.split() for ln in (BUILD / "hook.sym").read_text().splitlines())
                if len(w) == 3)


def retail():
    t = mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(Path(CUE))[0])
    root = mkdisc.root_of(t)
    bom = mkdisc.find(t, *root, "BOMSS")
    return t, t.extent(*mkdisc.find(t, bom[2], bom[3], "0KRNL.BIN")[2:4])


@unittest.skipUnless(CUE and (BUILD / "hook.sym").is_file(), "BOMB_CUE and build/hook.bin")
class Sites(unittest.TestCase):
    def test_every_library_literal_in_the_kernel_names_our_table(self):
        sym = symbols()
        _, k = retail()
        want = sorted(KRNL + o for o in range(0, len(k) - 3, 4) if LIB_LO <= struct.unpack_from(">I", k, o)[0] < LIB_LO + 0x80)
        got = sorted(a for a, w, old, new in boot_sites(sym) if LIB_LO <= old < LIB_LO + 0x80)
        self.assertEqual(len(want), 26)
        self.assertEqual(got, want)
        for a, w, old, new in boot_sites(sym):
            if LIB_LO <= old < LIB_LO + 0x80:
                self.assertEqual(new, sym["_bomb_lib"] + old - LIB_LO)

    def test_every_site_reads_its_retail_value_in_the_kernel(self):
        sym = symbols()
        _, k = retail()
        for table in ("bomb_boot", "bomb_session"):
            for a, w, old, new in boot_sites(sym, table):
                self.assertEqual(int.from_bytes(k[a - KRNL:a - KRNL + w], "big"), old, "%s %08X" % (table, a))

    def test_no_word_names_the_old_librarys_table(self):
        sym = symbols()
        for table in ("bomb_boot", "bomb_session"):
            for a, w, old, new in boot_sites(sym, table):
                self.assertFalse(LIB_LO <= new < LIB_LO + 0x80, "%s %08X -> %08X" % (table, a, new))
                self.assertTrue(new < LIB_LO or sym["_hook_start"] <= new < sym["_image_end"] or new >= LIB_HI,
                                "%s %08X -> %08X" % (table, a, new))


@unittest.skipUnless(CUE, "BOMB_CUE")
class Movies(unittest.TestCase):
    def test_what_the_hook_clears_is_what_every_movie_writes(self):
        """The player's buffer is a ring of its size less 0xB000; a chunk that crosses its end is copied on past it."""
        t, k = retail()
        word = lambda a: struct.unpack_from(">I", k, a - KRNL)[0]
        work, size, ring, total = word(0x0600B570), 0x3190, word(0x0600B574), word(0x0600B578)
        self.assertEqual(struct.unpack_from(">H", k, 0x0600B550 - KRNL)[0], size)
        main = total - ((total & 0x7FF) + 0xB000)
        tails = []
        bom = mkdisc.find(t, *mkdisc.root_of(t), "BOMSS")
        for r in mkdisc.records(t, bom[2], bom[3]):
            if r[1].endswith(".CPK"):
                h = t.extent(r[2], 0x20000)
                data, tab = struct.unpack_from(">I", h, 4)[0], h.index(b"STAB")
                chunks = [struct.unpack_from(">2I", h, tab + 16 + 16 * i)
                          for i in range(struct.unpack_from(">I", h, tab + 12)[0])]
                self.assertGreater(r[3], 2 * main, r[1])
                tails.append(max((data + o) % main + n - main for o, n in chunks))
        self.assertEqual(len(tails), 3)
        src = re.search(r"MOVIE_RAM.*?= (.*?);", (HERE / "hook.c").read_text()).group(1)
        self.assertEqual([int(x, 16) for x in re.findall(r"0x\w+", src)], [work, work + size, ring, ring + main + min(tails)])


@unittest.skipUnless((BUILD / "hook.sym").is_file(), "build/hook.bin")
class Home(unittest.TestCase):
    def test_the_hook_lives_in_ram_the_game_never_writes(self):
        """Where the retail disc keeps the library the game calls every field (so the game never writes there): not
        the LWRAM a game over's load fills (test_hook's save case), and clear of hook_boot, which runs while it reads."""
        sym = symbols()
        self.assertTrue(LIB_LO <= sym["_text2"] < sym["_text2_end"] <= sym["_hook_start"] < sym["_hook_end"] <=
                        sym["_bomb_seed"] - 4 < LIB_HI)
        self.assertEqual(mkonline.GAMES["SBBOMB"].args[mkonline.GAMES["SBBOMB"].args.index("--mailbox") + 1],
                         "%08X" % sym["_bomb_seed"])

    def test_the_session_never_loads_a_library(self):
        self.assertEqual(mkonline.boot_args("SBBOMB"), ["--loader", mkonline.LOADER, "--own-boot", "--keep-retail"])


@unittest.skipUnless(CUE and (BUILD / "hook.sym").is_file() and Path(mkonline.LOADER).is_file(),
                     "BOMB_CUE, build/hook.bin and sb/build/loader.bin")
class Disc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name)
        r = subprocess.run([sys.executable, str(HERE / "mkbomb.py"), CUE, str(out / "p"), "--name", "T",
                            "--loader", mkonline.LOADER], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True)
        assert r.returncode == 0, r.stdout
        r = subprocess.run([sys.executable, str(ONLINE / "tools" / "mkdisc.py"), str(out / "p" / "T.cue"),
                            str(out / "d"), "--image", str(mkonline.IMAGE)] + mkonline.GAMES["SBBOMB"].args +
                           mkonline.boot_args("SBBOMB"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True)
        assert r.returncode == 0, r.stdout
        cls.log = r.stdout
        cls.t = mkdisc.Track(next((out / "d").glob("*(Track 01).bin")))
        cls.src, _ = retail()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_no_retail_file_is_written_or_moved(self):
        files = mkdisc.iso_extents(self.src.data)[0]
        self.assertGreater(len(files), 400)
        for p, (lb, sz) in files.items():
            self.assertEqual(self.t.extent(lb, sz), self.src.extent(lb, sz), p)

    def test_the_retail_tree_is_all_there_and_the_old_launcher_kept_by_name(self):
        got = mkdisc.iso_extents(self.t.data)[0]
        for p, ext in mkdisc.iso_extents(self.src.data)[0].items():
            self.assertEqual(got.get("OLDBOOT/0" if p == "0" else p), ext, p)

    def test_our_loader_is_the_roots_first_file(self):
        first = next(r for r in mkdisc.records(self.t, *mkdisc.root_of(self.t)) if r[1] not in (".", ".."))
        self.assertEqual((first[0], first[1]), (2, "0"))
        self.assertEqual(self.t.extent(*first[2:4]), Path(mkonline.LOADER).read_bytes())

    def test_no_file_id_moves_in_the_root(self):
        old = [r[1] for r in mkdisc.records(self.src, *mkdisc.root_of(self.src))]
        new = [r[1] for r in mkdisc.records(self.t, *mkdisc.root_of(self.t))]
        self.assertEqual(new[:len(old)], old)

    def test_the_description_names_no_library_and_the_payload_loads_none(self):
        d = mkdisc.find(self.t, *mkdisc.root_of(self.t), "AETHER.DSC")
        desc = mkdisc.desc_parse(self.t.extent(*d[2:4]))
        self.assertEqual((desc["ip"], desc["lib"], desc["launcher"], desc["game"]), ("BOMBIP.BIN", None, None, "BOMSS"))
        self.assertIn("no library", self.log)
        img = mkdisc.find(self.t, *mkdisc.find(self.t, *mkdisc.root_of(self.t), "AETHER")[2:4], "SB.BIN")
        blob = self.t.extent(*img[2:4])
        aof = blob.rindex(b"AOF1")
        self.assertEqual(struct.unpack(">6I", blob[aof + 4:aof + 28])[2:], (0, 0, 0, 0))

    def test_hook_boot_reads_and_checks_hook_bin(self):
        sym = symbols()
        root = mkdisc.root_of(self.t)
        ip = self.t.extent(*mkdisc.find(self.t, *root, "BOMBIP.BIN")[2:4])
        hf = mkdisc.find(self.t, *root, "HOOK.BIN")
        body = self.t.extent(*hf[2:4])
        self.assertEqual(struct.unpack_from(">I", ip, 0xEA8)[0], sym["_hook_boot"])
        d = sym["_bomb_hookfile"] - 0x06002000
        self.assertEqual(struct.unpack_from(">III", ip, d), (hf[2], len(body), zlib.crc32(body)))
        self.assertEqual(len(body), sym["_image_end"] - sym["_hook_start"])
        self.assertEqual(ip[:0xF00], self.src.extent(*mkdisc.find(self.src, *mkdisc.root_of(self.src),
                                                                  "SAMPLEIP.BIN")[2:4])[:0xEA8] + ip[0xEA8:0xEAC] +
                         self.src.extent(*mkdisc.find(self.src, *mkdisc.root_of(self.src), "SAMPLEIP.BIN")[2:4])[0xEAC:])


@unittest.skipUnless((BUILD / "hook.lst").is_file(), "build/hook.bin")
class Source(unittest.TestCase):
    def test_nothing_in_the_hook_calls_the_old_library(self):
        src = (HERE / "hook.c").read_text()
        code = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
        self.assertEqual(re.findall(r"0x0600(?:2F|3[0-9A-F]|4[0-9A-F]|5[0-9A-F])[0-9A-F]{2}", code, re.I), [])


if __name__ == "__main__":
    unittest.main()
