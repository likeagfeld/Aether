#!/usr/bin/env python3
"""tools/adapterfile.py's adapter block read back by the room program's own sb/p2file.c on the host: a hook in the IP and one in
HOOK.BIN, a file that is damaged, another disc's or for another IP. A made-up hook and module: no build is needed.

  python -m unittest -v test_adapterfile      (from patches/common/tests; needs a host cc: CC, else cc or gcc)"""

import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools"))
import adapterfile  # noqa: E402

CC = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")
BASE, ID = 0x06001010, 0x12345678
RD, WR, SYS = (bytes(range(k, k + 24)) for k in (0x10, 0x40, 0x80))


@unittest.skipUnless(CC, "no host C compiler")
class AdapterFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.exe = cls.tmp / "host.exe"
        subprocess.run([CC, "-O1", "-Wall", "-Wextra", "-Werror", "-o", str(cls.exe), str(HERE / "p2file_host.c")], check=True)
        game = cls.tmp / "patches/thegame/build"
        mod = cls.tmp / "patches/common/p2mod/build/thegame"
        game.mkdir(parents=True), mod.mkdir(parents=True)
        cls.hook = b"\xAA" * 8 + RD + WR + b"\xBB" * 40 + SYS + b"\xCC" * 8
        at = 0x06003000
        cls.elf = game / "hook.elf"
        cls.elf.write_bytes(cls.an_elf(at, cls.hook))
        (game / "hook.sym").write_text("%08x T _hook_start\n%08x t _ls_rd\n%08x t _ls_wr\n%08x t _ls_sysres\n" % (
            at, at + 8, at + 32, at + 96))
        cls.module = bytearray(bytes(range(200)) + bytes(20))
        cls.module[140:148] = struct.pack(">4H", 0xA000 | (0 - 140 - 4) // 2 & 0xFFF, 0x2F06, 0xA000 | (60 - 144 - 4) // 2 & 0xFFF, 0x2F06)     # p2m_rd0, p2m_wr0
        cls.module = bytes(cls.module)
        (mod / "p2mod.bin").write_bytes(cls.module)
        (mod / "p2mod.sym").write_text("".join("%08x T _%s\n" % (BASE + a, n) for a, n in (
            (0, "p2m_rd"), (60, "p2m_wr"), (120, "p2m_sysres"), (140, "p2m_rd0"), (144, "p2m_wr0"), (200, "p2m_par"))))
        cls.keep = adapterfile.PATCHES, dict(adapterfile.GAMES)
        adapterfile.PATCHES = cls.tmp / "patches"
        adapterfile.GAMES["thegame"] = adapterfile.Game(BASE, BASE + 224, 4, 24, 8, 0x06007000, 0x40, movie=("ls_wr", 5, 0x06008000))
        (mod / "p2mod.flags").write_text(adapterfile.flags("thegame") + "\n")
        cls.game = game / "hook.bin"

    @classmethod
    def tearDownClass(cls):
        adapterfile.PATCHES = cls.keep[0]
        adapterfile.GAMES.clear()
        adapterfile.GAMES.update(cls.keep[1])
        shutil.rmtree(cls.tmp)

    @staticmethod
    def an_elf(at, code):
        """One section of code at the address at, and before it one that takes no memory."""
        head = bytearray(52)
        struct.pack_into(">I", head, 32, 52), struct.pack_into(">H", head, 48, 2)
        return bytes(head) + struct.pack(">10I", 0, 1, 0, at, 0, len(code), 0, 0, 0, 0) + \
            struct.pack(">10I", 0, 1, 6, at, 132, len(code), 0, 0, 4, 0) + code

    def put(self, data, ip, match_id=ID):
        (self.tmp / "f").write_bytes(data), (self.tmp / "ip").write_bytes(ip)
        out = subprocess.run([str(self.exe), str(self.tmp / "f"), "%X" % match_id, str(self.tmp / "ip"), str(self.tmp / "o")],
                             stdout=subprocess.PIPE, check=True).stdout.decode().strip()
        return out, (self.tmp / "o").read_bytes() if out == "ok" else None

    @staticmethod
    def head(n):
        """The IP's first n bytes: where it reads the first file to, and its last call."""
        ip = bytearray(n)
        ip[0xF0:0xF4], ip[0xDB8:0xDBC] = struct.pack(">I", 0x06004000), struct.pack(">I", 0x5EC)
        return bytes(ip)

    def ip(self):
        return self.head(0x1000) + self.hook + bytes(0x200)

    def test_a_hook_in_the_ip(self):
        ip = self.ip()
        a = adapterfile.Adapter(self.game, ip)
        self.assertIsNone(a.hookfile)
        said, ram = self.put(a.block(ID, 0), ip)
        self.assertEqual(said, "ok")
        want = bytearray(ip)
        for at, entry in ((0x1008, 0), (0x1020, 60), (0x1060, 120)):
            want[at:at + 12] = adapterfile.jump(BASE + entry)
        self.assertEqual(ram[0x2000:0x2000 + len(ip)], bytes(want))
        self.assertFalse(any(ram[:0x2000]))                     # the module is the launcher's to place
        base, n, early, late = struct.unpack_from(">4I", a.block(ID, 0), 16)
        self.assertEqual((base, n, early, late), (BASE, len(self.module), 3, 0))
        self.assertEqual(a.block(ID, 0)[32:32 + n], self.module[:200] + struct.pack(">I", 0x06003060) + SYS[:12] +
                         struct.pack(">I", 0x06003025) +
                         self.module[220:])

    def test_a_hook_in_its_own_file(self):
        rec = struct.pack(">3I", 777, len(self.hook), zlib.crc32(self.hook))
        ip = self.head(0xF00) + rec + bytes(100)
        a = adapterfile.Adapter(self.game, ip, (777, self.hook))
        self.assertEqual(len(a.block(ID)), len(a.block(1, 4321)))
        self.assertEqual(len(a.hookfile), len(self.hook))
        self.assertEqual([i for i in range(len(self.hook)) if a.hookfile[i] != self.hook[i] and not
                          any(k <= i < k + 12 for k in (8, 32, 96))], [])
        said, ram = self.put(a.block(ID, 4321), ip)
        self.assertEqual(said, "ok")
        self.assertEqual(ram[0x2F00:0x2F0C], struct.pack(">3I", 4321, len(self.hook), zlib.crc32(a.hookfile)))

    def test_a_module_past_the_games_free_ram_ends_the_build(self):
        was = adapterfile.GAMES["thegame"]
        self.addCleanup(adapterfile.GAMES.__setitem__, "thegame", was)
        adapterfile.GAMES["thegame"] = was._replace(end=BASE + 216)
        with self.assertRaises(SystemExit):
            adapterfile.Adapter(self.game, self.ip())

    def test_a_module_built_for_other_values_ends_the_build(self):
        was = adapterfile.GAMES["thegame"]
        self.addCleanup(adapterfile.GAMES.__setitem__, "thegame", was)
        adapterfile.GAMES["thegame"] = was._replace(until=100)
        with self.assertRaises(SystemExit):
            adapterfile.Adapter(self.game, self.ip())

    def chained(self, vector):
        """The hook with a chain of its own into a vector: its isr's address in two literal pools."""
        isr, orig = 0x06003008, 0x06003090
        code = self.hook + b"\xD1" * 12 + struct.pack(">I", isr) + b"\xD2" * 24 + struct.pack(">I", isr) + b"\xD3" * 16
        game = self.tmp / "patches/chain/build"
        game.mkdir(parents=True, exist_ok=True)
        (game / "hook.elf").write_bytes(self.an_elf(0x06003000, code))
        (game / "hook.sym").write_text((self.elf.with_suffix(".sym")).read_text() + "%08x T _ls_vbl_isr\n%08x B _ls_vbl_orig\n" % (isr, orig))
        build = self.tmp / "patches/common/p2mod/build"
        shutil.copytree(build / "thegame", build / "chain", dirs_exist_ok=True)
        sym = build / "chain/p2mod.sym"
        was = sym.read_text()
        sym.write_text(was + "%08x T _ls_p2_isr\n%08x T _ls_p2_out\n%08x D _ls_p2_v\n" % (BASE + 20, BASE + 24, BASE + 140))
        self.addCleanup(adapterfile.GAMES.pop, "chain", None)
        adapterfile.GAMES["chain"] = adapterfile.GAMES["thegame"]._replace(chain=vector)
        return game / "hook.bin", code

    def test_a_hook_with_a_chain_puts_the_modules_stub_there(self):
        for vector in (0, 1):
            hook, code = self.chained(vector)
            ip = self.head(0x1000) + code + bytes(0x200)
            a = adapterfile.Adapter(hook, ip)
            said, ram = self.put(a.block(ID, 0), ip)
            self.assertEqual(said, "ok")
            n, stub = len(self.hook), struct.pack(">I", BASE + 20 + 4 * vector)
            self.assertEqual([ram[0x3000 + n + k:0x3000 + n + k + 4] for k in (12, 40)], [stub, stub])
            at = 140 + 16 * vector
            self.assertEqual(struct.unpack_from(">I8xI", a.module, at), (0x06003008, 0x06003090))
            f = adapterfile.Adapter(hook, self.head(0xF00) + struct.pack(">3I", 777, len(code), zlib.crc32(code)) + bytes(100), (777, code))
            self.assertEqual([f.hookfile[n + k:n + k + 4] for k in (12, 40)], [stub, stub])

    def test_the_address_the_ip_reads_the_hooks_file_to_is_no_vector(self):
        """The chain's routine stands first in HOOK.BIN: the part in the IP that reads the file has the same address, and keeps it."""
        hook, code = self.chained(1)
        game, isr = hook.parent, struct.pack(">I", 0x06003000)
        code = code.replace(struct.pack(">I", 0x06003008), isr)
        reads = b"\xE1" * 8 + isr + b"\xE2" * 12
        (game / "hook.elf").write_bytes(self.an_elf(0x06002F40, reads + bytes(0xC0 - 24) + code))
        sym = game / "hook.sym"
        sym.write_text(sym.read_text().replace("%08x T _ls_vbl_isr" % 0x06003008, "%08x T _ls_vbl_isr" % 0x06003000))
        ip = self.head(0xF00) + struct.pack(">3I", 777, len(code), zlib.crc32(code)) + bytes(52) + reads + bytes(100)
        a = adapterfile.Adapter(hook, ip, (777, code))
        said, ram = self.put(a.block(ID, 4321), ip)
        self.assertEqual(said, "ok")
        self.assertEqual(ram[0x2F40:0x2F58], reads)
        self.assertEqual([a.hookfile[len(self.hook) + k:][:4] for k in (12, 40)], [struct.pack(">I", BASE + 24)] * 2)
        with self.assertRaises(SystemExit):             # another routine's address in the IP would be a vector set there: not known, no disc
            adapterfile.Adapter(self.chained(1)[0], ip, (777, code))

    def own(self, body, name, **kw):
        """The hook with a function NAME of these bytes behind it, and the module's entry for a hang-up."""
        code = self.hook + body
        game = self.tmp / "patches/own/build"
        game.mkdir(parents=True, exist_ok=True)
        (game / "hook.elf").write_bytes(self.an_elf(0x06003000, code + bytes(range(0xE0, 0x100))))
        (game / "hook.sym").write_text(self.elf.with_suffix(".sym").read_text() + "%08x t _%s\n%08x T _hook_end\n" % (
            0x06003000 + len(self.hook), name, 0x06003000 + len(code)))
        build = self.tmp / "patches/common/p2mod/build"
        shutil.copytree(build / "thegame", build / "own", dirs_exist_ok=True)
        (build / "own/p2mod.sym").write_text((build / "thegame/p2mod.sym").read_text() + "%08x T _p2m_hang\n%08x T _p2m_zero\n" % (BASE + 160, BASE + 164))
        self.addCleanup(adapterfile.GAMES.pop, "own", None)
        adapterfile.GAMES["own"] = adapterfile.GAMES["thegame"]._replace(**kw)
        (build / "own/p2mod.flags").write_text(adapterfile.flags("own") + "\n")
        ip = self.head(0x1000) + code + bytes(range(0xE0, 0x100)) + bytes(0x200)
        a = adapterfile.Adapter(game / "hook.bin", ip)
        said, ram = self.put(a.block(ID, 0), ip)
        self.assertEqual(said, "ok")
        return ram[0x3000 + len(self.hook):0x3000 + len(code)]

    def test_a_wait_that_asks_for_the_pads_itself(self):
        code = bytes(range(0x30, 0x3C)) + bytes.fromhex("8032E00AE700") + bytes(range(0x50, 0x5E))
        self.assertEqual(self.own(code, "ls_wait_leave", ask=1), code.replace(b"\xE0\x0A", b"\xE0\x08"))
        for bad in (code.replace(b"\xE0\x0A", b"\xE0\x0B"), code + code[12:16]):
            with self.assertRaises(SystemExit):
                self.own(bad, "ls_wait_leave", ask=1)

    def test_a_place_in_the_hook_by_its_function(self):
        code = bytes(range(0x30, 0x4C))
        new = "3435363701020304" + "3C3D3E3F"
        want = code[:8] + bytes.fromhex("01020304") + code[12:]
        self.assertEqual(self.own(code, "waiting", code=(("waiting", 4, code[4:16].hex(), new),)), want)
        for name, off, old in (("waiting", 8, code[4:16].hex()), ("waiting", 2, code[2:14].hex()), ("another", 4, code[4:16].hex())):
            with self.assertRaises(SystemExit):
                self.own(code, "waiting", code=((name, off, old, new),))

    def test_a_hook_without_functions_of_its_own_for_the_modem(self):
        """As Guardian Heroes': its reads and writes stand in other functions, and GAMES names each place, with the module's address in it:
        p2m_rd0 and p2m_wr0, for p2m_rd takes r0 from the stack, where only the jump puts it."""
        code = bytes(range(0x30, 0x4C))
        there = (("waiting", 4, code[4:8].hex(), "{p2m_rd}"), ("waiting", 12, code[12:16].hex(), "{p2m_wr}"))
        want = code[:4] + struct.pack(">I", BASE + 140) + code[8:12] + struct.pack(">I", BASE + 144) + code[16:]
        self.assertEqual(self.own(code, "waiting", code=there), want)
        self.assertIn("-DLS_P2_DIRECT=1", adapterfile.flags("own"))
        hook = self.tmp / "patches/own/build/hook.bin"
        sym = hook.with_suffix(".sym")
        sym.write_text("".join(x for x in sym.read_text().splitlines(True) if "ls_rd" not in x and "ls_wr" not in x))
        ip = self.head(0x1000) + self.hook + code + bytes(range(0xE0, 0x100)) + bytes(0x200)
        for places, good in ((there, 1), (there[:1], 0), ((), 0)):
            adapterfile.GAMES["own"] = adapterfile.GAMES["own"]._replace(code=places, movie=None)
            (self.tmp / "patches/common/p2mod/build/own/p2mod.flags").write_text(adapterfile.flags("own") + "\n")
            if good:
                a = adapterfile.Adapter(hook, ip)
                self.assertEqual(self.put(a.block(ID, 0), ip)[1][0x3000:0x3000 + len(self.hook) + len(code)],
                                 self.hook[:96 + 0] + a.jumps[0][2] + self.hook[96 + len(a.jumps[0][2]):] + want)
            else:
                with self.assertRaises(SystemExit):
                    adapterfile.Adapter(hook, ip)
        adapterfile.GAMES["own"] = adapterfile.GAMES["own"]._replace(code=there)
        (self.tmp / "patches/common/p2mod/build/own/p2mod.flags").write_text(adapterfile.flags("own") + "\n")
        adapterfile.Adapter(hook, ip)
        wrong = bytearray(self.module)
        wrong[141] += 0x38                                  # the linker's own mistake with a global symbol
        (self.tmp / "patches/common/p2mod/build/own/p2mod.bin").write_bytes(wrong)
        with self.assertRaises(SystemExit):
            adapterfile.Adapter(hook, ip)

    def test_a_hook_that_clears_the_modules_place(self):
        """As Astal's: its boot calls zero() by an address in its pool, and the module's own comes there, which knows the module's range."""
        code = bytes(range(0x30, 0x3C)) + struct.pack(">I", 0x06003010) + b"\x77" * 8
        want = code[:12] + struct.pack(">I", BASE + 164) + code[16:]
        self.assertEqual(self.own(code, "hook_boot", code=(("hook_boot", 12, "06003010", "{p2m_zero}"),)), want)
        g = adapterfile.GAMES["own"]
        self.assertIn("-DLS_P2_ZERO=0x%08X -DLS_P2_ZERO_N=%d" % (g.base, g.end - g.base), adapterfile.flags("own"))
        self.assertNotIn("LS_P2_DIRECT", adapterfile.flags("own"))

    def test_a_hook_that_hangs_up_by_the_register_itself(self):
        """As WarCraft II's: mov.l lit,r3; mov.b @r3,r0; and #-2,r0; mov.b r0,@r3; mov.l lit2,r3 ... lit."""
        code = bytes.fromhex("E301 2932 E700 D304 6030 C9FE 2300 D303 2320 000B 0009 0009") + struct.pack(">2I", 0x25895011, 0x2582503D) + b"\x77" * 8
        want = bytearray(code)
        want[8:14], want[24:28] = bytes.fromhex("430B 0009 0009"), struct.pack(">I", BASE + 160)
        self.assertEqual(self.own(code, "hangup", hang="hangup"), bytes(want))
        for bad in (code.replace(b"\xC9\xFE", b"\xC9\xFF"), code.replace(b"\xD3\x04\x60", b"\xD3\x05\x60")):
            with self.assertRaises(SystemExit):
                self.own(bad, "hangup", hang="hangup")

    def test_a_game_that_sets_port_2_itself(self):
        """Its own writes to the port's registers, in its first file, go while the adapter is there: each byte is checked against the disc."""
        game = bytes(range(64))
        was = adapterfile.GAMES["thegame"]
        self.addCleanup(adapterfile.GAMES.__setitem__, "thegame", was)
        word = 0x06004000 + 0x20
        adapterfile.GAMES["thegame"] = was._replace(port=((word, "20212223", "00092223"),))
        a = adapterfile.Adapter(self.game, self.ip(), None, game)
        self.assertEqual(a.late, [(word, bytes.fromhex("20212223"), bytes.fromhex("00092223"))])
        self.assertEqual(struct.unpack_from(">2I", a.block(ID), 24), (3, 1))
        for bad in (game[:0x21] + b"\x99" + game[0x22:], game[:0x22], None):
            with self.assertRaises(SystemExit):
                adapterfile.Adapter(self.game, self.ip(), None, bad)

    def pieces(self, more=((0x06000D00, 0x06000D40, ("p2_x",)), (0x060D3000, 0x060D3010, ("p2_y",))), codes=(b"\x11" * 60, b"\x22" * 16), root=0):
        """A game whose module lies in three places; its first file (at 06004000) holds the hook."""
        build = self.tmp / "patches/common/p2mod/build"
        game = self.tmp / "patches/split/build"
        game.mkdir(parents=True, exist_ok=True)
        for f in ("hook.elf", "hook.sym"):
            shutil.copy(self.elf.parent / f, game / f)
        shutil.copytree(build / "thegame", build / "split", dirs_exist_ok=True)
        self.addCleanup(adapterfile.GAMES.pop, "split", None)
        g = adapterfile.GAMES["thegame"]
        adapterfile.GAMES["split"] = g._replace(pieces=((g.base, g.end, ()),) + tuple(more), root=root)
        for i, code in enumerate((self.module,) + tuple(codes)):
            (build / ("split/p2mod.%d" % i)).write_bytes(code)
        (build / "split/p2mod.flags").write_text(adapterfile.flags("split") + "\n")
        (build / "split/p2mod.ld").write_text(adapterfile.script("split"))
        self.ld = build / "split/p2mod.ld"
        return adapterfile.Adapter(game / "hook.bin", self.head(0x1000), None, bytes(0x100) + self.hook)

    def test_a_module_in_pieces(self):
        a = self.pieces()
        good = a.block(ID)
        self.assertEqual(struct.unpack_from(">4s7I", good), (b"P2A2", ID, len(good), zlib.crc32(good[16:]), 3, 0, 3, 0))
        at, got = 32, []
        for _ in range(3):
            to, n = struct.unpack_from(">2I", good, at)
            got.append((to, good[at + 8:at + 8 + n]))
            at += 8 + n
        self.assertEqual(got, [(BASE, a.module), (0x06000D00, b"\x11" * 60), (0x060D3000, b"\x22" * 16)])
        self.assertEqual(good[at:at + 4], struct.pack(">I", 0x06004108))
        self.assertEqual(self.put(good, self.head(0x1000)), ("ok", bytes(0x2000) + self.head(0x1000) + bytes(0xD000)))
        one = adapterfile.Adapter(self.game, self.ip()).block(ID)
        self.assertEqual(self.put(good + one, self.ip())[0], "bad")        # two modules for one disc

    def test_a_block_in_pieces_that_is_not_right_writes_nothing(self):
        good, ip = self.pieces().block(ID), self.head(0x1000)
        second = 32 + 8 + len(self.module) + (-len(self.module) % 4)
        for at, v in ((16, 0), (16, 2), (16, 4), (16, 5), (16, 0xFFFFFFFF), (20, 1), (20, 0xFFFFFFFD), (24, 2), (24, 4), (28, 1),
                      (32, BASE + 2), (32, 0x06000C00), (32, 0x060FFFF0), (32, 0x05FFFFF0), (32, 0xFFFFFFF0), (32, 0x06004100), (32, 0x06000D20),
                      (second, BASE + 216), (second, BASE), (second, 0x06004128), (second + 4, 0), (second + 4, 58), (second + 4, 64), (second + 4, 0xFFFFFFFC)):
            bad = bytearray(good)
            struct.pack_into(">I", bad, at, v)
            self.assertEqual(self.put(adapterfile.sealed(bytes(bad)), ip)[0], "bad", (at, "%X" % v))
        for at in (at for at in range(4, len(good), 7)):
            bad = bytearray(good)
            bad[at] ^= 0x40
            self.assertEqual(self.put(bytes(bad), ip)[0], "bad", at)

    def test_no_piece_over_the_games_directory(self):
        """0x06000CCC: the disc's directory the game reads its files from, for a game whose files are not in the root as well."""
        y = (0x060D3000, 0x060D3010, ("p2_y",))
        for at, root, right in ((0x06000CC0, 0, False), (0x06000CCC, 0, False), (0x06000CD0, 0, True), (0x06000CC0, 1, True)):
            build = lambda: self.pieces(((at, at + 64, ("p2_x",)), y), root=root)
            if right:
                build()
            else:
                self.assertRaises(SystemExit, build)

    def test_pieces_that_are_not_right_end_the_build(self):
        y = (0x060D3000, 0x060D3010, ("p2_y",))
        for more, codes in ((((0x06000D00, 0x06000D38, ("p2_x",)), y), (b"\x11" * 60, b"\x22" * 16)),       # longer than its range
                            (((0x06000D00, 0x06000D40, ("p2_x",)), y), (b"\x11" * 58, b"\x22" * 16)),
                            (((BASE + 200, BASE + 300, ("p2_x",)), y), (b"\x11" * 60, b"\x22" * 16)),         # over the first
                            (((0x06004100, 0x06004140, ("p2_x",)), y), (b"\x11" * 60, b"\x22" * 16)),         # in the first file, over a patch
                            ((y,) * 4, (b"\x22" * 16,) * 4)):
            with self.assertRaises(SystemExit):
                self.pieces(more, codes)
        ip = bytearray(self.head(0x1000))
        ip[0xE60:0xE68] = bytes.fromhex("060002dc06000260")        # an IP that writes 0x06000D00-0x06000D57 at its start: NiGHTS, Guardian Heroes
        for at, right in ((0x06000CC4, False), (0x06000D54, False), (0x06000CC0, True), (0x06000D58, True)):
            self.pieces(((at, at + 64, ("p2_x",)), y), (b"\x11" * 64, b"\x22" * 16), root=1)
            build = lambda: adapterfile.Adapter(self.tmp / "patches/split/build/hook.bin", bytes(ip), None, bytes(0x100) + self.hook)
            if right:
                build()
            else:
                self.assertRaises(SystemExit, build)
        a = self.pieces()
        a.late.append((0x060D3004, bytes(4), bytes(4)))
        with self.assertRaises(SystemExit):
            a.block(ID)
        self.ld.write_text("another")
        with self.assertRaises(SystemExit):
            adapterfile.Adapter(self.tmp / "patches/split/build/hook.bin", self.head(0x1000), None, bytes(0x100) + self.hook)

    def test_a_chain_nobody_named_ends_the_build(self):
        hook, code = self.chained(None)
        with self.assertRaises(SystemExit):
            adapterfile.Adapter(hook, self.head(0x1000) + code + bytes(0x200))

    def test_past_the_hook_is_for_one_that_stands_in_v_blank_in(self):
        for vector in (0, 1, None):
            self.chained(vector)
            adapterfile.GAMES["chain"] = adapterfile.GAMES["chain"]._replace(past=1)
            with self.subTest(chain=vector):
                if vector == 0:
                    self.assertIn("-DLS_P2_PAST=1", adapterfile.flags("chain"))
                else:
                    self.assertRaises(SystemExit, adapterfile.flags, "chain")

    def test_a_second_chain_has_the_modules_stub_too(self):
        """Keriotosse, WarCraft II and Batsugun have a chain under another name. Unknown, it and the module's each take the vector's front again,
        call one another for ever, and the stack runs over."""
        hook, code = self.chained(1)
        n, isr, orig = len(code), 0x06003010, 0x060030A0
        code += b"\xD4" * 12 + struct.pack(">I", isr) + b"\xD5" * 16
        hook.with_suffix(".elf").write_bytes(self.an_elf(0x06003000, code))
        with open(hook.with_suffix(".sym"), "a") as f:
            f.write("%08x T _my_vbl_isr\n%08x B _my_vbl_orig\n%08x b _my_isr\n" % (isr, orig, 0x060030B0))
        ip = self.head(0x1000) + code + bytes(0x200)
        with self.assertRaises(SystemExit):
            adapterfile.Adapter(hook, ip)
        adapterfile.GAMES["chain"] = adapterfile.GAMES["chain"]._replace(own=((0, "my_vbl_isr", "my_vbl_orig"),))
        a = adapterfile.Adapter(hook, ip)
        said, ram = self.put(a.block(ID, 0), ip)
        self.assertEqual(said, "ok")
        k = 0x3000 + len(self.hook)
        self.assertEqual([ram[at:at + 4] for at in (k + 12, k + 40, 0x3000 + n + 12)], [struct.pack(">I", BASE + x) for x in (24, 24, 20)])
        self.assertEqual(struct.unpack_from(">I8xI", a.module, 140), (isr, orig))
        self.assertEqual(struct.unpack_from(">I8xI", a.module, 156), (0x06003008, 0x06003090))

    def test_the_pad_width_is_the_hooks(self):
        """A wrong one and the visit comes in the middle of a packet, or not at all."""
        here = Path(__file__).resolve().parents[2]
        for name, game in self.keep[1].items():
            if not game.padw:
                continue
            text = "".join(p.read_text(encoding="utf-8") for p in sorted((here / name).glob("*.[ch]")))
            said = dict(re.findall(r"^#define\s+(\w*PADW)\s+(\w+)", text, re.M))
            width = said["LS_PADW"]
            self.assertEqual(game.padw, int(said.get(width, width)), name)

    def test_the_pattern_of_visits_is_the_measured_one(self):
        """What decides when a visit comes and how long it takes. Loads, long steps and the movie were measured with exactly these:
        another value here needs those runs again, on both lines, before it changes this list."""
        common = Path(__file__).resolve().parents[1]
        text = "".join((common / f).read_text(encoding="utf-8") for f in ("p2link.h", "p2hook.h", "p2mod/p2mod.c"))
        said = {}
        for name, value in re.findall(r"^\s*#define\s+(\w+)\s+(\d+)\b", text, re.M):
            said.setdefault(name, set()).add(int(value))
        want = dict(P2_START=100, P2_SETUP=25, P2_CALM=40, P2_LEAST=10, P2_CHUNK=16, P2_RING=64, P2_VISITS=1, LS_P2_LAST=110, LS_P2_UNTIL=100, LS_P2_PADS=160,
                    LS_P2_NONE=3)
        self.assertEqual({k: said.get(k) for k in want}, {k: {v} for k, v in want.items()})
        self.assertEqual((said["P2_DEAD"], said["LS_P2_POLL"], said["LS_P2_LATE"]), ({400, 300}, {0, 100}, {0, 1}))    # a hook's; the module's own
        for part in ("n = P2_VISITS, most = LS_P2_UNTIL < 50 ? 1 : 3;", "P2.hold < P2_CALM ? P2_CALM : 100;", "if (!(P2.visits & 63))",
                     "P2.on = 1;\n    P2.hold = P2_LEAST;", "        return 3;\n#endif\n    return p2_left() > P2_CHUNK;"):
            self.assertEqual(text.count(part), 1, part)
        games = self.keep[1]
        self.assertEqual([tuple(games[g])[2:9] for g in ("bomberman", "cotton-boomerang")],
                         [(1, 100, 16, 0x06006000, 0x1400, None, ("G", 12, 0x060BB92C)), (2, 100, 16, 0x060370D8, 0x7390, None, None)])

    def test_a_hook_that_reports_its_disc_reads(self):
        """cdf_line writes to the NetLink's address and waits for it, at every start: nothing on the adapter."""
        sym = self.game.with_suffix(".sym")
        was = sym.read_text()
        self.addCleanup(sym.write_text, was)
        sym.write_text(was + "%08x t _cdf_line\n" % (0x06003000 + 56))
        line = bytes(range(0xB0, 0xC8))
        hook = self.hook[:56] + line + self.hook[80:]
        self.addCleanup(self.elf.write_bytes, self.elf.read_bytes())
        self.elf.write_bytes(self.an_elf(0x06003000, hook))
        rec = struct.pack(">3I", 777, len(hook), zlib.crc32(hook))
        a = adapterfile.Adapter(self.game, self.head(0xF00) + rec + bytes(100), (777, hook))
        self.assertEqual(a.hookfile[56:80], bytes.fromhex("000B0009") + line[4:])

    def test_a_report_in_the_ip_of_a_hook_in_its_own_file(self):
        """The part of the hook that reads HOOK.BIN stands in the IP and reports too."""
        sym = self.game.with_suffix(".sym")
        was = sym.read_text()
        self.addCleanup(sym.write_text, was)
        sym.write_text(was + "%08x t _cdf_line\n" % 0x06002F40)
        line = bytes(range(0xB0, 0xC8))
        self.addCleanup(self.elf.write_bytes, self.elf.read_bytes())
        self.elf.write_bytes(self.an_elf(0x06002F40, line + bytes(0xC0 - 24) + self.hook))
        rec = struct.pack(">3I", 777, len(self.hook), zlib.crc32(self.hook))
        ip = self.head(0xF00) + rec + bytes(52) + line + bytes(100)
        a = adapterfile.Adapter(self.game, ip, (777, self.hook))
        said, ram = self.put(a.block(ID, 4321), ip)
        self.assertEqual(said, "ok")
        self.assertEqual(ram[0x2F00:0x2F0C], struct.pack(">3I", 4321, len(self.hook), zlib.crc32(a.hookfile)))
        self.assertEqual(ram[0x2F40:0x2F58], adapterfile.RTS + line[len(adapterfile.RTS):])

    def test_a_hook_behind_the_first_program(self):
        ip = self.head(0x1000)
        first = bytes(0x5000) + self.hook
        a = adapterfile.Adapter(self.game, ip, None, first)
        said, ram = self.put(a.block(ID, 0), ip)
        self.assertEqual((said, ram[0x2000:0x3000]), ("ok", ip))
        want = b""
        for at, entry, code in ((0x9008, 0, RD), (0x9020, 60, WR), (0x9060, 120, SYS)):
            want += struct.pack(">2I", 0x06000000 + at, 12) + code[:12] + adapterfile.jump(BASE + entry)
        self.assertEqual(struct.unpack_from(">2I", a.block(ID, 0), 24), (0, 3))
        self.assertEqual(a.block(ID, 0)[32 + len(self.module):], want)

    def test_what_is_not_the_discs_is_refused(self):
        ip = self.ip()
        good = adapterfile.Adapter(self.game, ip).block(ID)
        self.assertEqual(self.put(good, ip)[0], "ok")
        self.assertEqual(self.put(good, ip, ID + 1)[0], "bad")
        for at in range(4):                                     # another mark is another kind of block
            self.assertEqual(self.put(bytes(good[:at]) + b"!" + bytes(good[at + 1:]), ip)[0], "none", at)
        for at in range(4, len(good), 7):                       # its head and the CRC: any one byte
            bad = bytearray(good)
            bad[at] ^= 0x40
            self.assertEqual(self.put(bytes(bad), ip)[0], "bad", at)
        self.assertEqual(self.put(good[:-4], ip)[0], "bad")
        self.assertEqual(self.put(bytes(2048), ip)[0], "bad")
        for size, said in ((adapterfile.MAX, "ok"), (adapterfile.MAX + 4, "bad")):     # right but for its length
            w = list(struct.unpack(">%dI" % (len(good) // 4), good))
            more = size // 4 - len(w)
            w[2], w[3], w[5] = size, 0, w[5] + more * 4
            w[8:8] = [0] * more
            self.assertEqual(self.put(adapterfile.sealed(struct.pack(">%dI" % len(w), *w)), ip)[0], said)
        swapped = good[:40] + good[44:48] + good[40:44] + good[48:]         # a sum does not see it
        self.assertNotEqual(swapped, good)
        self.assertEqual(self.put(swapped, ip)[0], "bad")
        for at in (0x1008, 0x1022, 0x1062):                     # whichever place it is, none was written
            other = bytearray(ip)
            other[at] ^= 1
            self.assertEqual(self.put(good, bytes(other))[0], "no", at)

    def test_blocks_of_other_kinds_are_passed_over(self):
        ip = self.ip()
        good = adapterfile.Adapter(self.game, ip).block(ID)
        want = self.put(good, ip)
        other = b"ZZZ9" + struct.pack(">3I", ID, 16 + 8000, 5) + bytes(range(250)) * 32
        for blocks in (other + good, good + other, other + good + other):
            self.assertEqual(self.put(blocks, ip), want)
        self.assertEqual(self.put(b"", ip)[0], "none")
        self.assertEqual(self.put(other, ip)[0], "none")
        self.assertEqual(self.put(other + other, ip)[0], "none")
        self.assertEqual(self.put(good + good, ip)[0], "bad")
        bad = bytearray(good)
        bad[60] ^= 1
        self.assertEqual(self.put(other + bytes(bad), ip)[0], "bad")
        for n in (0, 12, 15, 17, 16 + 8001, 16 + 8004, 0xFFFFFFFC, 0xFFFFFFFF):          # a length that is not right: nothing behind it is trusted
            wrong = other[:8] + struct.pack(">I", n) + other[12:]
            self.assertEqual((self.put(wrong + good, ip)[0], self.put(good + wrong, ip)[0]), ("bad", "bad"), n)

    def test_a_patch_that_is_not_in_its_file_or_over_another_ends_the_build(self):
        a, b = bytes(12), bytes(range(12))
        adapterfile.check_places([(0x06002010, a, b), (0x06002000, a, b), (0x0600200C, a[:4], b[:4])], 0x06002000, 0x1C, "x")
        for places, why in (([(0x06001FFC, a, b)], "outside"), ([(0x06002014, a, b)], "outside"), ([(0x06002010, a, b), (0x06002008, a, b)], "overlaps"),
                            ([(0x06002000, a, b), (0x06002000, a, b)], "overlaps"), ([(0x06002002, a, b)], "whole longs"), ([(0x06002000, a, b[:8])], "whole longs"),
                            ([(0x06002000, b"", b"")], "whole longs")):
            with self.assertRaises(SystemExit) as e:
                adapterfile.check_places(places, 0x06002000, 0x1C, "x")
            self.assertIn(why, str(e.exception))

    def test_the_block_checks_its_places(self):
        a = adapterfile.Adapter(self.game, self.ip())
        a.jumps.append((a.jumps[0][0] + 4, *a.jumps[1][1:]))
        with self.assertRaises(SystemExit):
            a.block(ID)
        a = adapterfile.Adapter(self.game, self.head(0x1000), None, bytes(0x5000) + self.hook)
        a.late.append((0x06004000 + 0x5000 + len(self.hook), a.late[0][1], a.late[0][2]))
        with self.assertRaises(SystemExit):
            a.block(ID)

    def test_each_count_of_patches_is_bounded_by_itself(self):
        """Counts whose sum wraps to the right one, under a right CRC: the first alone would run far past the block."""
        ip = self.ip()
        good = adapterfile.Adapter(self.game, ip).block(ID)
        a, b = struct.unpack_from(">2I", good, 24)
        for more in (1, 2, 0x7FFFFFFF):
            for x, y in ((a - more, b + more), (a + more, b - more)):
                bad = good[:24] + struct.pack(">2I", x & 0xFFFFFFFF, y & 0xFFFFFFFF) + good[32:]
                if x >= 0 and y >= 0:
                    continue
                self.assertEqual(self.put(adapterfile.sealed(bad), ip)[0], "bad", (x, y))

    def test_a_hook_that_cannot_be_found_ends_the_build(self):
        for ip in (self.head(0x1000), self.ip() + self.hook, self.head(0x1002) + self.hook, bytes(0x1000) + self.hook):
            with self.assertRaises(SystemExit):
                adapterfile.Adapter(self.game, ip)

    def test_a_first_file_over_the_launcher_or_the_module_ends_the_build(self):
        for to in (0x00201000, 0x06000800):
            ip = bytearray(self.ip())
            ip[0xF0:0xF4] = struct.pack(">I", to)
            with self.assertRaises(SystemExit):
                adapterfile.Adapter(self.game, bytes(ip), None, bytes(0x3000))


class FirstFile(unittest.TestCase):
    def test_a_piece_lies_in_it_only_where_it_has_zeros(self):
        first = b"\x09" * 64 + bytes(32) + b"\x09" * 32
        adapterfile.clear_of_first(0x06004000, first, [(0x06004040, bytes(32)), (0x06001010, bytes(64)), (0x06004080, bytes(8))])
        for at, n in (0x0600403C, 8), (0x0600405C, 8), (0x06003FFC, 8), (0x0600407C, 8):
            with self.subTest(hex(at)), self.assertRaises(SystemExit):
                adapterfile.clear_of_first(0x06004000, first, [(at, bytes(n))])
        with self.assertRaises(SystemExit):
            adapterfile.clear_of_first(adapterfile.STATE - 4, bytes(16), [])



class Limits(unittest.TestCase):
    """LS_P2_UNTIL is a line of the picture, and a picture of 240 lines begins 0.96 ms sooner after V-BLANK-IN than one of 224."""
    BEGINS = {224: 2415, 240: 1460}     # the picture, in us after V-BLANK-IN
    FULL = 2330                         # us of an exchange with 8 bytes each way (emulated)
    # lines of the picture, and the latest a V-BLANK-IN visit began in play or in menus, us after V-BLANK-IN: the game's own routine runs first
    MEASURED = {"street-racer": (240, 1060)}
    # tried with 24 as they are, few exchanges cut: Cho Aniki 5 of 5,527, Manx TT 8 of 10,811, Guardian Heroes 83 of 5,570, all in loads
    TRIED = {"cho-aniki", "manx-tt", "nights", "street-fighter-alpha", "sonic-r", "three-dirty-dwarves", "burning-rangers", "guardian-heroes",
             "virtua-racing", "fire-pro-s", "dodonpachi"}
    # 24 and 8 put in, and nobody has said yet how many lines they show: a name leaves this list for MEASURED or TRIED, never without a play
    OPEN = {"puzzle-fighter", "daytona", "puyo-puyo-sun", "puzzle-bobble-3",
            "shadows-of-the-tusk", "virtua-fighter-remix", "worldwide-soccer-98"}

    def test_a_short_limit_leaves_room_for_a_whole_exchange(self):
        short = {n for n, g in adapterfile.GAMES.items() if g.until < 50}
        self.assertEqual(short, set(self.MEASURED) | self.TRIED | self.OPEN)
        for name, (lines, latest) in self.MEASURED.items():
            with self.subTest(name):
                ends = self.BEGINS[lines] + adapterfile.GAMES[name].until * 63.56
                self.assertGreaterEqual(ends, latest + self.FULL + 300)
                self.assertLess(ends, 4000)     # the time after V-BLANK-IN that a game with its own draw end routine is known to do without

    def test_a_game_that_counts_the_smpcs_answers_gets_them_in_a_visit(self):
        """Virtua Racing asks for status and pads at once and tells them apart by counting: the first has to come before V-BLANK-OUT."""
        self.assertLessEqual({"winter-heat", "virtua-racing"}, {n for n, g in adapterfile.GAMES.items() if g.lets})
        self.assertIn("-DLS_P2_LETS=1", adapterfile.flags("virtua-racing"))

    def test_the_first_answer_after_a_changed_request_meets_no_visit(self):
        """asks: the first request with 08H is still answered right behind V-BLANK-OUT. Let in, that comes in the middle of a visit, and port 2 is the
        adapter for one field (WarCraft II, three plays of three)."""
        self.assertEqual([n for n, g in adapterfile.GAMES.items() if g.asks and g.lets], [])

    def test_a_full_frame_is_all_only_where_a_bundle_never_outgrows_one(self):
        """LS_P2_FULL 0: the other seat's pad, sync, run, mask and check in one frame. A third seat would need a second frame a step."""
        self.assertEqual([n for n, g in adapterfile.GAMES.items() if not g.full], ["warcraft-ii"])
        for name in ("warcraft-ii",):
            src = "".join(p.read_text(encoding="utf-8") for p in sorted((adapterfile.PATCHES / name).glob("*.c")) if p.name != "host_test.c")
            self.assertEqual(re.findall(r"#define LS_SEATS +(\d+)", src), ["2"])
            g = adapterfile.GAMES[name]
            self.assertLessEqual(g.padw + 4, g.chunk)
            self.assertIn("-DLS_P2_FULL=0", adapterfile.flags(name))

    def test_a_packet_written_in_the_middle_of_a_visit_waits_for_the_next(self):
        """Fire Pro Wrestling S answers the pads in there: with time for a second exchange the packet went at once, for 33 lines of the main program's time in every field."""
        self.assertLess(adapterfile.GAMES["fire-pro-s"].until, 43)

    def test_a_game_that_needs_two_exchanges_a_field_has_the_time_for_the_second(self):
        """Manx TT steps every field before a race: with other interrupts let in the second exchange came too late in the picture, and 60 steps took 63 fields."""
        self.assertNotIn("-DLS_P2_LETS=1", adapterfile.flags("manx-tt"))

    def test_a_game_that_orders_the_frame_change_between_v_blanks_has_its_visit_behind_them(self):
        """Sega Rally's loops tell V-BLANK-OUT to change the frame once V-BLANK-IN is done: a visit in between kept every second frame back."""
        self.assertIn("-DLS_P2_AFTER=1", adapterfile.flags("sega-rally"))

    def test_a_visit_behind_v_blank_out_needs_the_place_of_the_scrolls_write(self):
        g = adapterfile.GAMES["battle-garegga"]
        try:
            for after, more, ok in (((0x0601B888, "in"), {}, 1), ((0x0601B888, 0x0020636C, "in"), {}, 1), (("in",), {}, 0), (1, {}, 0), ((1, "in"), {}, 0), ((0x0602D38A, "out"), {}, 0), ((0x0601B888, "in"), {"until": 24}, 0), ((0x0601B888, "in"), {"until": 48}, 0),
                                    ((0x0601B888, "in"), {"movie": ("G", 0, 0x0600603C)}, 0)):
                with self.subTest(after=after, **more):
                    adapterfile.GAMES["battle-garegga"] = g._replace(after=after, **more)
                    if ok:
                        self.assertIn("-DLS_P2_AFTER=1", adapterfile.flags("battle-garegga"))
                    else:
                        self.assertRaises(SystemExit, adapterfile.flags, "battle-garegga")
        finally:
            adapterfile.GAMES["battle-garegga"] = g


if __name__ == "__main__":
    unittest.main()
