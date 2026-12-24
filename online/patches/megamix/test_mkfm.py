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
SHARED, OWN = GBR + 828, 0x06002200                     # slRandom's state, and the slave's (hook.c's G)
RAND, RAND_STOCK = 0x0605B6F8, "D172 C6CF 031A 0017 D16F 001A 301C C2CF 6109 4029 431A 4100 E100 000B 301E"
EDITS = mkfm.edits({"_G": OWN})


def cpu(side):
    c = sh2cpu.Cpu(LIB)
    for e in EDITS:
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


@unittest.skipUnless(LIB, "no host cc")
class Random(unittest.TestCase):
    def draw(self, side, slave, shared, own):
        """slRandom once: what it returns, both states and the registers a caller may count on."""
        c = sh2cpu.Cpu(LIB)
        c.put(RAND, bytes.fromhex(RAND_STOCK))
        c.set_word(0x0605B8C0, 0x3039)
        for e in EDITS:
            c.put(e[0], bytes.fromhex(e[side]))
        c.set_word(SHARED, shared)
        c.set_word(OWN, own)
        for i in range(2, 15):
            c.s.r[i] = 0x1000 + i
        c.s.gbr, c.s.r[15], c.s.macl, c.s.pr, c.s.pc = GBR, STACK, 0xCAFE, sh2cpu.RETURN, RAND
        if slave and side == OURS:                      # BCR1 (0xFFFFFFE0) reads 83F0 there; here it reads 0
            c.traps = {0x060040AC: None}
            c.run()
            c.traps, c.s.r[0] = {}, 0x83F0
        c.run()
        self.assertEqual(c.s.pc, sh2cpu.RETURN)
        keep = tuple(c.s.r[2:3]) + tuple(c.s.r[4:16]) + (c.s.macl,)
        return c.s.r[0], c.word(SHARED), c.word(OWN), keep

    def test_the_master_draws_as_the_retail_code_does(self):
        for s in (0, 1, 0x7FFF8000, 0x4C53C0DE, 0xFFFFFFFF):
            self.assertEqual(self.draw(OURS, False, s, 0x55), self.draw(RETAIL, False, s, 0x55))

    def test_the_slave_draws_the_same_numbers_from_its_own_state(self):
        for s in (0, 1, 0x7FFF8000, 0x4C53C0DE, 0xFFFFFFFF):
            number, state, _, keep = self.draw(RETAIL, False, s, 0x55)
            self.assertEqual(self.draw(OURS, True, 0x55, s), (number, 0x55, state, keep))

    def test_the_slaves_state_is_the_sessions_seed_past_the_cache(self):
        """hook_boot sets G.seed on every console from START and the title's init only reads it."""
        src = (HERE / "hook.c").read_text()
        self.assertRegex(src, r"static struct \{\n    unsigned long seed;")
        self.assertEqual(src.count("G.seed"), 2)
        self.assertIn("        G.seed = MAILBOX[0];\n", src)
        self.assertIn("        RNG_STATE = G.seed;\n", src)
        self.assertEqual(EDITS[-1][2], "26002200")


class Checks(unittest.TestCase):
    def game(self):
        g = bytearray(0x60000)
        for at, old, _ in EDITS:
            g[at - mkfm.GAME_BASE:at - mkfm.GAME_BASE + len(bytes.fromhex(old))] = bytes.fromhex(old)
        return g

    def test_every_edit_is_written_over_its_stock_words(self):
        g = self.game()
        mkfm.edit(g, EDITS)
        for at, _, new in EDITS:
            self.assertEqual(g[at - mkfm.GAME_BASE:][:len(bytes.fromhex(new))], bytes.fromhex(new))

    def test_one_wrong_word_anywhere_writes_nothing(self):
        for at, old, _ in EDITS:
            for off in (0, len(bytes.fromhex(old)) - 1):
                g = self.game()
                g[at - mkfm.GAME_BASE + off] ^= 1
                before = bytes(g)
                with self.assertRaises(SystemExit):
                    mkfm.edit(g, EDITS)
                self.assertEqual(bytes(g), before)


if __name__ == "__main__":
    unittest.main()
