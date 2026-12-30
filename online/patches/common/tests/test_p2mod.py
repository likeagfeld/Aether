"""The compiled module (common/p2mod/build.sh) on an SH-2: what an interrupt in the middle of a visit changes is not written back as it was.
The host test cannot show it: its compiler sees the interrupt's code. Without a build of such a game there is nothing to test."""
import os
import unittest
from pathlib import Path

import sh2cpu

BUILD = os.path.join(os.path.dirname(sh2cpu.HERE), "p2mod/build")
NONE, CAME, ON = 7, 5, 6              # p2hook.h: P2H.none, ls_p2_v[0].came and on


def games(what="LS_P2_INSIDE=1"):
    for g in sorted(os.listdir(BUILD)) if os.path.isdir(BUILD) else ():
        flags = os.path.join(BUILD, g, "p2mod.flags")
        if os.path.exists(flags) and what in Path(flags).read_text():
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


@unittest.skipUnless(list(games("LS_P2_PAST=1")), "no module of a game with LS_P2_PAST is built")
class Past(unittest.TestCase):
    def test_v_blank_in_goes_straight_to_the_games_routine(self):
        """Die Hard Arcade: the hook's read of the modem stood before it, and the game's erase of its picture came a line too late"""
        lib = sh2cpu.library()
        for g in games("LS_P2_PAST=1"):
            for k, stub in enumerate(("ls_p2_isr", "ls_p2_out")):
                with self.subTest(game=g, vector=k):
                    self.assertEqual(self.interrupt(lib, g, k, stub), ["the game's", "ours"])

    def interrupt(self, lib, g, k, stub):
        at, ran = {}, []
        for l in Path(BUILD, g, "p2mod.sym").read_text().splitlines():
            a, _, n = l.split()
            at[n.lstrip("_").split(".")[0]] = int(a, 16)
        cpu = sh2cpu.Cpu(lib)
        for a, b in sh2cpu.sections(Path(BUILD, g, "p2mod.elf").read_bytes()):
            cpu.put(a, b)
        hook, own, orig, rte = 0x06080000, 0x06080100, 0x06080200, 0x06080300
        cpu.put(rte, b"\x00\x2B\x00\x09")
        cpu.set_word(orig, own)
        v = at["ls_p2_v"] + 16 * k
        cpu.set_word(v, own if k else hook)         # as adapterfile.py fills them in: the hook's chain is in V-BLANK-IN only
        cpu.set_word(v + 12, 0 if k else orig)

        def routine(name):
            def run(c):
                ran.append(name)
                c.s.pr = rte                        # it ends with an rte, into the stub's frame
                return c.s.r[0]
            return run
        cpu.traps.update({hook: routine("the hook's"), own: routine("the game's"), at["ls_p2_isr_c"]: lambda c: ran.append("ours")})
        cpu.s.r[15] = 0x060FFAF8                    # the interrupt's frame
        cpu.set_word(0x060FFAF8, sh2cpu.RETURN)
        cpu.set_word(0x060FFAFC, 0)
        kept = [0x1000 + i for i in range(15)]
        for i, r in enumerate(kept):
            cpu.s.r[i] = r
        cpu.s.pc = at[stub]
        cpu.run()
        self.assertEqual((cpu.s.pc, cpu.s.r[15]), (sh2cpu.RETURN, 0x060FFB00))
        self.assertEqual([cpu.s.r[i] for i in range(15)], kept)
        return ran


IDLE = {"warcraft-ii": 0x06004628}      # what it interrupts: the game's idle code (tools/adapterfile.py)

if __name__ == "__main__":
    unittest.main()
