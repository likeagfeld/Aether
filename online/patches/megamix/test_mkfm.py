#!/usr/bin/env python3
"""mkfm.py's edits of 1ST_READ.DAT, run on the host SH-2 (common/tests/sh2cpu.py) from the words it checks and writes.

  /usr/bin/python3 -m unittest -v test_mkfm        (needs a host cc)
  /usr/bin/python3 prove_fail.py                   (every mutation must fail)"""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common" / "tests"))
import mkfm  # noqa: E402
import sh2cpu  # noqa: E402

LIB = sh2cpu.library()
GBR, STACK, LIST = 0x060FFC00, 0x060FFB00, 0x060A0000
NEXT_JOB = GBR + 72                                     # where the next job for the slave SH-2 goes (SGL)
P1, P2, COLI = 0x060654D8, 0x060672D8, 0x06069118       # the fighters and the collision task's object
RETAIL, OURS = 1, 2


def cpu(side):
    c = sh2cpu.Cpu(LIB)
    for e in mkfm.EDITS:
        c.put(e[0], bytes.fromhex(e[side]))
    c.set_word(NEXT_JOB, LIST)
    c.s.gbr, c.s.r[15] = GBR, STACK
    return c


def run(c, start, end, traps):
    """From start to end, the calls on the way answered by traps."""
    c.traps, c.s.pc = {**traps, end: None}, start
    c.run()
    assert c.s.pc == end, "%08X" % c.s.pc
    return c.word(NEXT_JOB) - LIST                      # bytes of jobs left for the slave


@unittest.skipUnless(LIB, "no host cc")
class Fight(unittest.TestCase):
    def walls(self, side):
        c, done = cpu(side), []
        c.s.r[12:15] = P1, P2, COLI

        def p2(c):                                      # 0x0601F618 sets the three for P2 and goes on into 0x0601F61E
            c.s.r[12:15] = P2, P1, COLI
            done.append("P2")

        def half(c):
            self.assertEqual(tuple(c.s.r[12:15]), (P1, P2, COLI))
            done.append("P1")
        jobs = run(c, 0x0601F5DE, 0x0601F5F0, {0x0601F61E: half, 0x0601F618: p2})
        return done, jobs, tuple(c.s.r[12:15]), c.s.r[15]

    def test_the_master_does_both_walls_p1_first(self):
        self.assertEqual(self.walls(OURS), (["P1", "P2"], 0, (P1, P2, COLI), STACK))

    def test_the_retail_code_leaves_p2_to_the_slave(self):
        self.assertEqual(self.walls(RETAIL), (["P1"], 12, (P1, P2, COLI), STACK))

    def spheres(self, side):
        c, done = cpu(side), []
        def p2(c):
            done.append("P2 with r0 %X r1 %08X" % (c.s.r[0], c.s.r[1]))
        run(c, 0x06004A6A, 0x06004A78, {0x0600476C: p2})
        return done, c.word(NEXT_JOB) - LIST, c.s.r[15]

    def test_p2s_hit_spheres_are_done_before_p1s_and_the_test(self):
        """After 0x11 (on, purge) went to the cache's register at 0xFFFFFE90 + 2, as the game's hit test does it."""
        self.assertIn("8012 BE7B", mkfm.EDITS[1][OURS])                    # mov.b r0,@(2,r1), then P2's spheres
        self.assertEqual(self.spheres(OURS), (["P2 with r0 11 r1 FFFFFE90"], 0, STACK))

    def test_the_retail_code_leaves_p2s_spheres_to_the_slave(self):
        self.assertEqual(self.spheres(RETAIL), ([], 12, STACK))


class Checks(unittest.TestCase):
    def game(self):
        g = bytearray(0x60000)
        for at, old, _ in mkfm.EDITS:
            g[at - mkfm.GAME_BASE:at - mkfm.GAME_BASE + len(bytes.fromhex(old))] = bytes.fromhex(old)
        return g

    def test_every_edit_is_written_over_its_stock_words(self):
        g = self.game()
        mkfm.edit(g, mkfm.EDITS)
        for at, _, new in mkfm.EDITS:
            self.assertEqual(g[at - mkfm.GAME_BASE:][:len(bytes.fromhex(new))], bytes.fromhex(new))

    def test_one_wrong_word_anywhere_writes_nothing(self):
        for at, old, _ in mkfm.EDITS:
            for off in (0, len(bytes.fromhex(old)) - 1):
                g = self.game()
                g[at - mkfm.GAME_BASE + off] ^= 1
                before = bytes(g)
                with self.assertRaises(SystemExit):
                    mkfm.edit(g, mkfm.EDITS)
                self.assertEqual(bytes(g), before)


if __name__ == "__main__":
    unittest.main()
