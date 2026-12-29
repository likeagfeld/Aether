#!/usr/bin/env python3
"""launch.c's session record (the 0x80 bytes a relay disc's library reads at 0x06002F00), built on the host and checked
against the field table written out here, and the Reset button's hook against a model of the BIOS start, of the discs'
SYS_INIT and of Reset.  /usr/bin/python3 -m unittest -v test_launch"""

import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
LAUNCH = os.environ.get("LAUNCH_UNDER_TEST") or os.path.join(REPO, "sb", "launch.c")
LIB, REDIAL, INIT = 0x06002F00, 0x002E2F80, 0x002E2E00


def expected(seed, game, master, keep, local, remote, dial):
    rec = bytearray(0x80)
    rec[0:8] = struct.pack(">II", seed, game)
    rec[0x1C:0x20] = struct.pack(">I", REDIAL if dial else 0)
    rec[0x20:0x28] = struct.pack(">II", LIB + 0x30, LIB + 0x31 + len(local))
    rec[0x28:0x2C] = bytes((2, master, 0 if keep else 1, 4))
    rec[0x2C:0x30] = struct.pack(">I", INIT)
    if 0x31 + len(local) + len(remote) + 1 <= 0x80:
        rec[0x30:0x30 + len(local)] = local.encode()
        rec[0x31 + len(local):0x31 + len(local) + len(remote)] = remote.encode()
    return bytes(rec)


class Host(unittest.TestCase):
    """claunch_main.c with the launch.c under test."""
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "claunch")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DLAUNCH_HOST", "-I",
                               os.path.join(REPO, "sb"), "-o", cls.exe, os.path.join(HERE, "claunch_main.c"), LAUNCH])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()


class Record(Host):
    def rec(self, *a):
        args = ["%08x" % a[0], "%08x" % a[1], str(int(a[2])), str(int(a[3])), a[4], a[5], a[6] or "-"]
        return bytes.fromhex(subprocess.run([self.exe] + args, stdout=subprocess.PIPE, universal_newlines=True,
                                            check=True).stdout.strip())

    def test_every_field(self):
        for case in ((0x1234ABCD, 0x00475201, 1, 0, "SATURN-IO", "PEER", "ATDT7926"),
                     (0xFFFFFFFF, 0x00010004, 0, 1, "A", "BBBBBBBBBBBB", None),
                     (1, 2, 1, 1, "X" * 40, "Y" * 40, "D")):
            self.assertEqual(self.rec(*case), expected(*case), case)


HOME, HOOK, ROM_N = 0x06000D00, 0x00002650, 0x1120
# {longs, to, from} at 0x344 and 0x35C, *0x06000260 and *0x060002DC: the same in the US 1.00a and the Japanese 1.01 ROM
ROM_WORDS = {0x344: 0x238, 0x348: 0x06000220, 0x34C: 0x20000820, 0x35C: 8, 0x360: 0x060002C0, 0x364: 0x20001100,
             0x860: HOME, 0x111C: HOOK}
FORMS = (22, 21)            # SYS_INIT's patch in longs, the word it keeps in the last: +0x54, +0x50


def rom_image(**change):
    rom = bytearray((i * 7 + 3) & 0xFF for i in range(ROM_N))
    for at, v in ROM_WORDS.items():
        struct.pack_into(">I", rom, at, v)
    for at, v in change.items():
        struct.pack_into(">I", rom, int(at[1:], 16), v)
    return bytes(rom)


class Reset(Host):
    """The Reset button's NMI calls *0x060002DC. SYS_INIT copies its patch to *0x06000260, keeps the old *0x060002DC in
    the copy's last long and points the cell at the copy, which calls the word it kept."""

    def setUp(self):
        self.rom, self.hw = rom_image(), bytearray(0x1000)

    def word(self, a):
        return struct.unpack_from(">I", self.hw, a - 0x06000000)[0]

    def put(self, a, v):
        struct.pack_into(">I", self.hw, a - 0x06000000, v)

    def bios_start(self):
        self.hw[:] = b"\xEE" * len(self.hw)
        self.hw[0x220:0x220 + 0x8E0] = self.rom[0x820:0x820 + 0x8E0]
        self.hw[0x2C0:0x2E0] = self.rom[0x1100:0x1120]

    def sys_init(self, longs):
        home, old = self.word(0x06000260), self.word(0x060002DC)
        self.put(home, 4 * (longs - 1))                 # the model's own: where this copy keeps its word
        self.put(home + 4 * (longs - 1), old)
        self.put(0x060002DC, home)

    def hooked(self, cell, rom):
        out = subprocess.run([self.exe], input=struct.pack(">I", cell) + rom, stdout=subprocess.PIPE, check=True).stdout
        w = [int(x, 16) for x in out.split()]
        self.assertEqual((w[0], w[2]), (0xA5A5A5A5, 0xA5A5A5A5))
        return w[1]

    def launch(self):
        self.put(0x060002DC, self.hooked(self.word(0x060002DC), self.rom))

    def reset_calls(self):
        """The patches called before the ROM's own routine; None: the chain never ends."""
        at = self.word(0x060002DC)
        for n in range(8):
            if at == HOOK:
                return n
            self.assertTrue(0x06000C00 <= at < 0x06001000, hex(at))
            at = self.word(at + self.word(at))
        return None

    def test_reset_ends_in_the_rom_after_a_start_from_the_room(self):
        for disc in FORMS:
            for game in FORMS:
                self.bios_start()
                self.sys_init(disc)
                self.assertEqual(self.reset_calls(), 1)         # in the room
                self.sys_init(game)
                self.assertIsNone(self.reset_calls())           # the fault, with nothing written between
                self.bios_start()
                self.sys_init(disc)
                self.launch()
                self.sys_init(game)
                self.assertEqual(self.reset_calls(), 1, (disc, game))

    def test_a_disc_a_menu_started_on_top_of_its_own_patch(self):
        self.bios_start()
        self.sys_init(22)
        self.sys_init(22)
        self.launch()
        self.sys_init(21)
        self.assertEqual(self.reset_calls(), 1)

    def test_no_sys_init_in_the_disc_or_in_the_game(self):
        self.bios_start()
        was = bytes(self.hw)
        self.launch()
        self.assertEqual(bytes(self.hw), was)                   # the disc's boot has none: the cell is the ROM's already
        self.sys_init(22)
        self.assertEqual(self.reset_calls(), 1)
        self.launch()
        self.assertEqual(self.reset_calls(), 0)                 # the game has none

    def test_another_rom_writes_nothing(self):
        self.assertEqual(self.hooked(HOME, self.rom), HOOK)
        for at in (0x344, 0x348, 0x34C, 0x35C, 0x360, 0x364):
            for bit in (1, 4, 0x01000000):
                rom = rom_image(**{"x%x" % at: ROM_WORDS[at] ^ bit})
                self.assertEqual(self.hooked(HOME, rom), HOME, (hex(at), hex(bit)))
        for hook in (0, 0x3FE, 0x2651, 0x80000, HOME, 0x20002650):
            self.assertEqual(self.hooked(0x06000E00, rom_image(x111c=hook)), 0x06000E00, hex(hook))
        for hook in (0x400, 0x7FFFE):
            self.assertEqual(self.hooked(HOME, rom_image(x111c=hook)), hook)
        self.assertEqual(self.hooked(HOME, bytes(ROM_N)), HOME)

    def test_every_start_writes_it_just_before_the_games_ip(self):
        with open(LAUNCH) as f:
            src = f.read()
        body = re.sub(r"/\*.*?\*/", "", src[src.index("void launch_game("):], flags=re.S)
        last = [x.strip() for x in body[:body.index("\n}\n")].split("\n") if x.strip()][-6:]
        self.assertEqual(last, [
            "if (p->lockstep) igr_diag_launch();",
            "p2bus_end();",
            "s_gone();",
            "launch_reset_hook((volatile uint32_t*)RESET_HOOK, (const volatile uint32_t*)BIOS_ROM);",
            "U8(CCR) = (uint8_t)(U8(CCR) | 0x10);",
            "enter_ip();"])
        self.assertIn("#define BIOS_ROM         0x20000000u\n", src)
        with open(os.path.join(REPO, "sb", "launch.h")) as f:
            self.assertIn("#define RESET_HOOK      0x060002DCu\n", f.read())

    def test_the_card_stands_until_nothing_is_left_to_read(self):
        with open(LAUNCH) as f:
            src = f.read()
        self.assertIn("if (r) { s_gone(); EXECDMP(); }", src)   # a read that failed: the menu, not over our card
        sorry = src[src.index("!p2file_apply()) {"):]           # the adapter's part of the disc is not good: a message of the launcher's
        self.assertLess(sorry.index("s_gone();"), sorry.index("LAUNCHER_SORRY"))
        self.assertEqual(src.count("s_gone();"), 3)
        self.assertGreater(src.rindex("s_gone();"), src.rindex("put_file("))
        with open(os.path.join(REPO, "sb", "main.c")) as f:
            main = f.read()
        self.assertEqual(main.count("screen_off"), 1)
        self.assertIn(".gone = screen_off,", main)


if __name__ == "__main__":
    unittest.main()
