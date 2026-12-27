#!/usr/bin/env python3
"""The rig's hook build (HARNESS=1 ./build.sh) on the host's SH-2 (common/tests/sh2cpu.py), its line the mailbox's rings: the
start, the step, what waits for the drive, the leave buttons, and with ELEV_BIN=<retail AAAAAAAA.BIN> the game's own save calls.
  ELEV_BIN=... /usr/bin/python3 -m unittest test_hook"""
import os
import re
import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common" / "tests"))
import mkelev  # noqa: E402
from sh2cpu import Cpu, library, sections  # noqa: E402

BUILD = HERE / "build-harness"
BIN = os.environ.get("ELEV_BIN")
MB, MAILBOX, STAGE, PADS, OPEN, FILES = 0x060FFD00, 0x06003FF8, 0x002FC000, 0x0606F850, 0x060504CC, 0x0609EAAC
SEED, MODE, IN_GAME, DRIVE = 0x5A5A1235, 0x0609FD04, 0x0609FD08, 0x060C98FC
START, XYZS, ABCS = 0x0800, 0x0870, 0x0F00


def chk(a, b):
    return ((a << 1 | a >> 7) ^ b) & 0xFF


class Sh2(Cpu):
    def call(self, f, *args):
        """On the game's main stack: Cpu's own would run into the hook."""
        for i, a in enumerate(args):
            self.s.r[4 + i] = a & 0xFFFFFFFF
        self.s.r[15], self.s.pr, self.s.pc = 0x06003FF0, 0x0FFE, f
        self.run()
        return self.s.r[0] - (self.s.r[0] >> 31 << 32)


class Console:
    def __init__(self, lib, seats=2, save=None, own=0):
        self.c = c = Sh2(lib)
        for a, data in sections((BUILD / "hook.elf").read_bytes()):
            c.put(a, data)
        self.sym = {w[2]: int(w[0], 16) for w in map(str.split, (BUILD / "hook.sym").read_text().splitlines()) if len(w) == 3}
        if BIN:
            exe = bytearray(Path(BIN).read_bytes())
            mkelev.change(exe, self.sym)
            c.put(mkelev.EXE_BASE, exe)
        c.put(MAILBOX, struct.pack(">II", SEED, 0x4C530002 | seats << 8 if seats else 0))
        if save is not None:
            c.put(STAGE, save)
        self.pads, self.run, self.files, self.started = 0, 0, {}, 0
        c.traps = {0x06004000: lambda c: setattr(self, "started", c.word(0x060A5860)), PADS: self.per, OPEN: lambda c: 0,
                   0x060082A0: lambda c: 0}
        c.call(self.sym["_hook_boot"])
        c.put(self.sym["_S"] + 5, b"\1")         # armed: ls_arm would drop the ring's first bundle
        c.set_word(self.sym["_S"] + 36, 0xFFFFFFFF)

    def per(self, c):
        c.put(0x00280000, bytes((0xF0, 1, 0xF0, 0, 0, 2, ~self.pads >> 8 & 0xFF, ~self.pads & 0xFF)))
        c.set_word(c.s.r[4], 0x00280004)
        c.set_word(c.s.r[5], 0x00280000)
        return 0

    def bundle(self, a, b):
        out = [0xA5, self.run & 0xFF, 3, a >> 8, a & 0xFF, b >> 8, b & 0xFF]
        c = 0x5A
        for x in out[1:]:
            c = chk(c, x)
        head = self.c.get(MB, 1)[0]
        for x in out + [c]:
            self.c.put(MB + 0x10 + head, bytes((x, )))
            head = head + 1 & 0x7F
        self.c.put(MB, bytes((head, )))

    def step(self, a=0, b=0):
        """One step whose bundle is a, b; the two pads the game reads, active high."""
        self.bundle(a, b)
        self.run += 1
        self.c.call(self.sym["_hook_pads"], 0x00280100, 0x00280104)
        data, ports = struct.unpack(">II", self.c.get(0x00280100, 8))
        assert self.c.get(ports, 4) == b"\0\1\0\1"
        return tuple(~x & 0xFFF8 for x in struct.unpack(">2xH2xH", self.c.get(data, 8)))

    def sent(self):
        """The pad of the last packet that went up."""
        t = self.c.get(MB + 2, 1)[0]
        ring = bytes(self.c.get(MB + 0x90 + (t - n & 0x3F), 1)[0] for n in range(64, 0, -1))
        at = max(ring.rfind(bytes((s, self.run - 1 & 0xFF))) for s in (0xA4, 0xA5, 0xA6))
        return ring[at + 2] << 8 | ring[at + 3]


@unittest.skipUnless((BUILD / "hook.elf").exists(), "no HARNESS=1 build")
class Hook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = library()

    def test_a_session_starts_from_the_rooms_value_and_changes_the_program(self):
        k = Console(self.lib)
        self.assertEqual(k.started, SEED)
        ptr = {v: k.c.word(a) for a, v in mkelev.SESSION}
        self.assertEqual(ptr[0x06008CBC], k.sym["_hook_yield"])
        self.assertTrue(all(0x06002100 <= ptr[v] < 0x06002800 for v in (0x0609EAB5, 0x060C98FC, 0x0609FD14)))

    def test_without_a_session_the_program_stays_as_it_is(self):
        k = Console(self.lib, seats=0)
        if BIN:
            self.assertTrue(all(k.c.word(a) == v for a, v in mkelev.SESSION))
            self.assertEqual(k.started, 0)
        k.pads = 0x0400
        k.c.call(k.sym["_hook_pads"], 0x00280100, 0x00280104)
        self.assertEqual(k.c.word(0x00280100), 0x00280004)          # the console's own

    def test_a_step_gives_the_game_the_shared_pads(self):
        k = Console(self.lib)
        k.pads = 0x8400
        self.assertEqual(k.step(0x1000, 0x0200), (0x1000, 0x0200))
        k.step()
        self.assertEqual(k.sent() & 0xFFF8, 0x8400)

    def test_a_read_is_over_at_the_step_whose_pads_all_say_so(self):
        k = Console(self.lib)
        k.step()
        loading = next(k.c.word(a) for a, v in mkelev.SESSION if v == 0x0609EAB5)
        k.c.call(k.sym["_hook_open"], 0, 0, 0)
        k.c.call(k.sym["_hook_open"], 0, 0, 0)
        k.c.set_word(FILES, 2)
        k.step()
        self.assertEqual(k.sent() & 7, 7)
        k.c.set_word(FILES, 0)
        for a, b, on in ((0, 0, 1), (7, 7, 1), (1, 7, 1), (7, 1, 1), (1, 1, 0)):
            k.step(a, b)
            self.assertEqual(k.sent() & 7, 1)
            self.assertEqual(k.c.get(loading, 1)[0], on)
        k.step()
        self.assertEqual(k.sent() & 7, 0)

    def test_a_player_who_left_holds_no_read(self):
        k = Console(self.lib)
        k.step()
        loading = next(k.c.word(a) for a, v in mkelev.SESSION if v == 0x0609EAB5)
        k.c.call(k.sym["_hook_open"], 0, 0, 0)
        for _ in range(125):
            k.step(1, 0xFFFE)
        self.assertEqual(k.c.get(loading, 1)[0], 0)

    def test_start_on_the_title_drops_a_read(self):
        k = Console(self.lib)
        k.step()
        loading = next(k.c.word(a) for a, v in mkelev.SESSION if v == 0x0609EAB5)
        k.c.call(k.sym["_hook_open"], 0, 0, 0)
        k.c.call(k.sym["_hook_stop"])
        self.assertEqual((k.c.get(loading, 1)[0], k.c.get(0x0609EAB4, 1)[0]), (0, 1))
        k.step()
        self.assertEqual(k.sent() & 7, 0)

    def test_a_seek_is_waited_for_and_the_yield_keeps_every_register(self):
        k = Console(self.lib)
        k.step()
        seek = next(k.c.word(a) for a, v in mkelev.SESSION if v == 0x060C98FC)
        s, seen = k.c.s, []
        self.assertEqual(k.c.get(seek, 1)[0], 4)

        def yielded(c):
            seen.append([c.s.r[i] for i in range(16) if i != 13])
            return c.s.r[0]
        k.c.traps[0x06008CBC] = yielded
        for i in range(15):
            s.r[i] = 0x1000 + i
        s.r[15], s.pr, s.pc = 0x060A2F00, 0x0FFE, k.sym["_hook_yield"]
        k.c.run()
        self.assertEqual(seen, [[0x1000 + i for i in range(15) if i != 13] + [0x060A2F00]])
        self.assertEqual(s.pc, 0x0FFE)
        k.c.put(DRIVE, b"\4")
        k.step()
        self.assertEqual((k.sent() & 7, k.c.get(seek, 1)[0]), (7, 4))
        k.c.put(DRIVE, b"\1")
        k.step()
        self.assertEqual((k.sent() & 7, k.c.get(seek, 1)[0]), (1, 4))
        k.step(1, 1)
        self.assertEqual(k.c.get(seek, 1)[0], 0)
        k.step()
        self.assertEqual(k.c.get(seek, 1)[0], 4)

    def test_the_vblank_runs_on_its_own_stack(self):
        k = Console(self.lib)
        k.step()
        k.c.put(0x060A2000, b"\xEE" * 0xF00)
        s = k.c.s
        for i in range(8, 15):
            s.r[i] = 0x2000 + i
        s.r[15], s.pr, s.pc = 0x060A2F00, 0x0FFE, k.sym["_hook_vblank"]
        k.c.run()
        self.assertEqual([s.r[i] for i in range(8, 16)], [0x2000 + i for i in range(8, 15)] + [0x060A2F00])
        self.assertEqual(k.c.get(0x060A2000, 0xF00 - 8), b"\xEE" * (0xF00 - 8))

    def test_the_games_own_reset_is_x_y_z_start(self):
        k = Console(self.lib)
        k.c.put(MODE, b"\0\0")
        k.c.put(IN_GAME, b"\1")
        self.assertEqual(k.step(XYZS), (0, 0))                      # the title: it would leave the disc
        k.step()
        for mode, game in ((0, 0xFF), (3, 1)):
            k.c.put(MODE, bytes((0, mode)))
            k.c.put(IN_GAME, bytes((game, )))
            self.assertEqual([k.step(0, XYZS)[1] for _ in range(3)], [0x0700, ABCS, ABCS])
            self.assertEqual(k.step(START, 0), (START, 0))
            self.assertEqual(k.step(ABCS, 0), (0, 0))

    @unittest.skipUnless(BIN, "ELEV_BIN is not set")
    def test_the_games_own_save_calls(self):
        """0x06050718 reads at the start, 0x060507B0 writes: a session sees the host's file under our name, and nothing else."""
        written = []

        def bup_init(c):
            c.set_word(0x06000354, 0x06000400)
            c.put(c.s.r[6], struct.pack(">6H", 1, 1, 1, 1, 0, 0))
        for i, own in enumerate((1, 0)):
            k = Console(self.lib)
            for op in range(11):
                k.c.set_word(0x06000400 + 4 * op, 0x00000800 + 16 * op)
            k.c.set_word(0x06000358, 0x00000900)
            k.c.set_word(0x060F0D20, 0x00280200)                    # the clock, for the file's date
            k.c.traps.update({0x900: bup_init, 0x800 + 16 * 4: lambda c: written.append(c.get(c.s.r[5], 11)) or 0})
            save = next(a for n, a in k.sym.items() if n.startswith("_save_at"))
            k.c.put(save + 6, struct.pack(">H", own))
            self.assertEqual(k.c.call(k.sym["_hook_save_read"]), -1)            # none: RECORD is off, as at home
            self.assertEqual(k.c.get(0x0609FD11, 2), b"\1\1")
            self.assertEqual(k.c.call(k.sym["_hook_save_write"]), 0)
            self.assertEqual(k.c.get(save + 8, 11), b"ELEVATOR_ON")
            self.assertEqual(struct.unpack(">H", k.c.get(save + 4, 2))[0], 0xFA)
            self.assertEqual(written, [b"ELEVATOR_ON"])
            staged = k.c.get(save, 44 + 0xFA)
            n = Console(self.lib, save=staged)
            n.c.set_word(0x06000358, 0x00000900)
            n.c.traps[0x900] = bup_init
            n.c.put(0x0609FD12, b"\0")
            self.assertEqual(n.c.call(n.sym["_hook_save_read"]), 0)
            self.assertEqual(n.c.get(0x0609FD12, 1), b"\1")

    def test_the_vblank_reads_no_pads_while_the_save_is_written(self):
        src = (HERE / "hook.c").read_text()
        for f in ("hook_save_read", "hook_save_write"):
            body = src[src.index("long %s(void)" % f):]
            self.assertRegex(body[:body.index("\n}")], re.compile(r"G\.hold = 1;.*SAVE_\w+\(\);.*G\.hold = 0;", re.S))


if __name__ == "__main__":
    unittest.main()
