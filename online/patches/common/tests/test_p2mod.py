"""The compiled module (common/p2mod/build.sh) on an SH-2: what an interrupt in the middle of a visit changes is not written back as it was.
The host test cannot show it: its compiler sees the interrupt's code. Without a build of such a game there is nothing to test."""
import os
import unittest
from pathlib import Path

import sh2cpu

BUILD = os.path.join(os.path.dirname(sh2cpu.HERE), "p2mod/build")
NONE, CAME, ON = 7, 5, 6              # p2hook.h: P2H.none, ls_p2_v[0].came and on


def games():
    for g in sorted(os.listdir(BUILD)) if os.path.isdir(BUILD) else ():
        flags = os.path.join(BUILD, g, "p2mod.flags")
        if os.path.exists(flags) and "LS_P2_INSIDE=1" in Path(flags).read_text():
            yield g


@unittest.skipUnless(list(games()), "no module of a game with LS_P2_INSIDE is built")
class P2Mod(unittest.TestCase):
    def test_a_packet_inside_a_visit_starts_the_count_anew(self):
        lib = sh2cpu.library()
        for g in games():
            for packet in (0, 1):
                with self.subTest(game=g, packet=packet):
                    self.assertEqual(self.visit(lib, g, packet, 8), 4 if packet else 12)

    def visit(self, lib, g, packet, count):
        """P2H.none after a V-BLANK-IN whose visit lasts past V-blank."""
        at = {}
        for l in Path(BUILD, g, "p2mod.sym").read_text().splitlines():
            a, _, n = l.split()
            at[n.lstrip("_").split(".")[0]] = int(a, 16)
        cpu = sh2cpu.Cpu(lib)
        for a, b in sh2cpu.sections(Path(BUILD, g, "p2mod.elf").read_bytes()):
            cpu.put(a, b)
        v, h, made = at["ls_p2_v"], at["P2H"], []

        def pump(c):
            made.append(1)
            if packet:
                c.put(h + NONE, b"\0")
            return 0
        cpu.traps.update({at["p2_pump"]: pump, at["ls_p2_room"]: lambda c: 1, at["ls_p2_vblank"]: lambda c: not made, at["p2_left"]: lambda c: 1})
        cpu.put(v + CAME, b"\x88")
        cpu.put(v + ON, b"\1")
        cpu.set_word(v + 8, IDLE.get(g, 0))
        cpu.put(h + NONE, bytes([count]))
        cpu.call(at["ls_p2_isr_c"], v)
        self.assertTrue(made, "no visit")
        return cpu.get(h + NONE, 1)[0]


IDLE = {"warcraft-ii": 0x06004628}      # what it interrupts: the game's idle code (tools/adapterfile.py)

if __name__ == "__main__":
    unittest.main()
