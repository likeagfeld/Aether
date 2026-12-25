#!/usr/bin/env python3
"""mkfm.py's edits of 1ST_READ.DAT, run on the host SH-2 (common/tests/sh2cpu.py) from the words it checks and writes.

  /usr/bin/python3 -m unittest -v test_mkfm        (needs a host cc; FM_CUE=<the disc's cue> adds the game's own hit test)
  /usr/bin/python3 prove_fail.py                   (every mutation must fail)"""

import os
import random
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common" / "tests"))
import apart_cases  # noqa: E402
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


class HitTest:
    """The game's: EDITS; ROWS (a long per sphere of P2: its hits by P1's), RADII (P2's), COLUMNS (a long per sphere of P1),
    RESULT, FIRST_ROWS (the first row each SH-2 writes in the first pass, as a byte offset), SECOND (where each starts the
    second pass: its row and that row's bit), MERGE (from the wait's end to the merge)."""

    def test_each_sh2_reads_the_rows_it_wrote_itself(self):
        def rows(side):
            out = []
            for at in self.SECOND:
                c = cpu(side)
                run(c, at, at + 4, {})
                self.assertEqual(c.s.r[11], 1 << c.s.r[13] // 4)
                out.append(c.s.r[13])
            return tuple(out)
        self.assertEqual(rows(OURS), self.FIRST_ROWS)
        self.assertEqual(rows(RETAIL), self.FIRST_ROWS[::-1])

    def merge(self, side, rows, radii, columns):
        c = cpu(side)
        for at, longs in ((self.ROWS, rows), (self.RADII, radii), (self.COLUMNS, columns)):
            for i, v in enumerate(longs):
                c.set_word(at + 4 * i, v)
        c.s.r[8:15] = range(8, 15)
        self.assertEqual(run(c, self.MERGE[0], self.MERGE[1], {}), 0)
        self.assertEqual((c.s.r[1], tuple(c.s.r[8:16])), (self.RESULT, tuple(range(8, 15)) + (STACK,)))
        return [c.word(self.COLUMNS + 4 * i) for i in range(22)]

    def test_a_hit_the_other_sh2s_write_took_back_is_set_again(self):
        rng = random.Random(1)
        for _ in range(50):
            rows = [rng.getrandbits(22) & rng.getrandbits(22) for _ in range(22)] + [0xFFFFFFFF]
            radii = [rng.choice((0, 1, 0x8000)) for _ in range(22)] + [1]
            whole = [sum(1 << r for r in range(22) if radii[r] and rows[r] >> c & 1) for c in range(22)]
            some = [v & rng.getrandbits(22) for v in whole]
            self.assertEqual(self.merge(OURS, rows, radii, some), whole)
            self.assertEqual(self.merge(OURS, rows, radii, whole), whole)


@unittest.skipUnless(LIB, "no host cc")
class Hits(HitTest, unittest.TestCase):
    EDITS = EDITS
    ROWS, RADII, COLUMNS, RESULT = 0x060E1134, 0x06008AE8, 0x060E10DC, 0x06069A74
    FIRST_ROWS, SECOND, MERGE = (80, 84), (0x06007DCC, 0x06007E40), (0x06007D44, 0x06007D4A)



REGS = ("pc", "pr", "gbr", "vbr", "mach", "macl", "sr", "t", "q", "m")


class TwoSh2s:
    """The game's own hit test, both passes, on two SH-2s that share the memory. The game's: EDITS, GAME (its program file),
    BASE; FIRST, SECOND_PASS (the functions), WAIT (in the second, the call of its half done), IN_OR (between the read
    and the write of a hit's column), STATE (spans to set at random), FLAGS (each fighter's first long), MODE (a byte)."""

    def fight(self, side, seed, order):
        """order: "in turn"; "late": the slave starts the first pass when the master has done both; "at once": the slave's
        second pass between the master's read and write of its first hit's column. -> the memory both leave."""
        c, rng = cpu(side), random.Random(seed)
        game = bytearray(self.GAME)
        if side == OURS:
            for at, _, new in self.EDITS:
                game[at - self.BASE:at - self.BASE + len(bytes.fromhex(new))] = bytes.fromhex(new)
        c.put(self.BASE, game)
        for lo, hi, top in self.STATE:
            for a in range(lo, hi, 4):
                c.set_word(a, rng.randrange(-top, top) & 0xFFFFFFFF if top else rng.getrandbits(32))
        for at in self.RADII:
            for i in range(22):
                c.set_word(at + 4 * i, rng.choice((0, 0x3000, 0x6000, 0x9000)))
        for a in range(self.COLUMNS, self.COLUMNS + 176, 4):
            c.set_word(a, 0)
        for a in self.FLAGS:
            c.set_word(a, rng.choice((0, 8, 8)))
        c.put(self.MODE, bytes([rng.choice((0, 2, 5, 6))]))
        jobs = []

        def switch(to):                                 # to a processor's registers; the memory stays
            old = [getattr(c.s, n) for n in REGS], list(c.s.r)
            for n, v in zip(REGS, to[0]):
                setattr(c.s, n, v)
            c.s.r[:] = to[1]
            return old

        def slave():
            mine = [getattr(c.s, n) for n in REGS], list(c.s.r)
            while len(jobs) < (c.word(NEXT_JOB) - LIST) // 12:
                f = c.word(LIST + 12 * len(jobs) + 4)
                jobs.append(f)
                c.s.r[15], c.s.pr, c.s.pc, c.traps = STACK - 0x800, sh2cpu.RETURN, f, {}
                c.run()
            switch(mine)

        def master(start, *stops):
            c.s.pc, c.traps = start, {s: None for s in stops}
            c.run()

        c.s.pr = sh2cpu.RETURN
        master(self.FIRST)
        if order != "late":
            slave()
        c.s.pr = sh2cpu.RETURN
        if order == "at once":
            master(self.SECOND_PASS, self.IN_OR, self.WAIT)
        else:
            master(self.SECOND_PASS, self.WAIT)
        slave()
        master(c.s.pc)
        self.assertEqual((c.s.pc, len(jobs)), (sh2cpu.RETURN, 2))
        return [c.word(a) for a in list(range(self.COLUMNS, self.ROWS + 88, 4)) + list(self.RESULTS)]

    def test_the_retail_result_in_turn_whatever_the_slaves_timing(self):
        lost, late, hits = 0, 0, 0
        for seed in range(self.SEEDS):
            want = self.fight(RETAIL, seed, "in turn")
            hits += any(want[:22])
            for order in ("in turn", "late", "at once"):
                self.assertEqual(self.fight(OURS, seed, order), want, (seed, order))
            late += self.fight(RETAIL, seed, "late") != want
            lost += self.fight(RETAIL, seed, "at once") != want
        self.assertGreater(hits, self.SEEDS // 3)
        self.assertGreater(min(late, lost), 0, "the retail code's own races do not show: %d %d" % (late, lost))


@unittest.skipUnless(LIB, "no host cc")
@unittest.skipUnless(os.environ.get("FM_CUE"), "needs FM_CUE")
class HitsOfTheDisc(TwoSh2s, unittest.TestCase):
    EDITS, BASE, SEEDS = EDITS, mkfm.GAME_BASE, 150
    ROWS, COLUMNS, RADII, RESULTS = 0x060E1134, 0x060E10DC, (0x06008A90, 0x06008AE8), (0x06069A74, 0x06069A78, 0x06069AA4)
    FIRST, SECOND_PASS, WAIT, IN_OR = 0x06007C00, 0x06007D00, 0x06007D20, 0x06007F84
    STATE = ((0x060E11E4, 0x060E1604, 0x5000), (0x06069138, 0x06069148, 0), (0x06069A84, 0x06069A8C, 0))
    FLAGS, MODE = (P1, P2), COLI + 12

    @classmethod
    def setUpClass(cls):
        cls.GAME = bytes(mkfm.Disc(os.environ["FM_CUE"]).file(mkfm.GAME_FILE)[1])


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


@unittest.skipUnless(LIB, "no host cc")
class Apart(apart_cases.Apart, unittest.TestCase):
    APART, LABELS, GAME, SIZE = mkfm.APART, mkfm.APART_LABELS, mkfm.STEPS, 0x1E00
    # From the code, and from fights run on two host SH-2s.
    READS = (0x4, 0xC, 0x14, 0x2E, 0x50, 0x52, 0x70, 0xE0, 0xE4, 0xE8, 0xF8, 0xFC, 0x100, 0x56C, 0x65D, 0x65E, 0x19BC, 0x19C0,
             0x19C4, 0x19C8, 0x19CC, 0x19D0, 0x19D4, 0x19D8, 0x19DC, 0x19E0, 0x19E4, 0x19E8, 0x19EC, 0x19F0, 0x19F4, 0x19F8,
             0x19FC, 0x1A04, 0x1A06, 0x1A08, 0x1A0C, 0x1A0E, 0x1A29)
    WRITES = (0x20, 0x28, 0x65E)                         # 0x060105B2/B4, 0x0600FD70
    LOOK = (0xF8, 0xFC, 0x100, 0x103)
    HEAP, WINDOWS = (0x0606C770, 0x0606E770), 0x4C0


@unittest.skipUnless(LIB, "no host cc")
class Kept(apart_cases.Kept, unittest.TestCase):
    """The start-up (0x06020404) resets the text windows' heap and fills it with zeros."""

    EDITS, HEAP, WINDOWS, HEAP_TOP = EDITS, Apart.HEAP, Apart.WINDOWS, 0x0606C768
    START_UP = {0x0600CC88: "4F22 D008 D108 2102 E000 D108 2102 D405 E500 9605 D006 400B 0009 4F26 000B 0009 2000 0000 0606 C770"
                            "0606 C768 0606 C76C 0600 4084",
                0x06004084: "346C 4609 4610 8FFD 2456 000B 0009"}

    def test_the_windows_part_of_the_heap_is_still_cleared(self):
        self.assertEqual(self.test_the_start_up_leaves_every_edit_as_written().word(self.HEAP[0]), 0)


@unittest.skipUnless(LIB, "no host cc")
@unittest.skipUnless(os.environ.get("FM_CUE"), "needs FM_CUE")
class KeptOnTheDisc(Kept):
    @classmethod
    def setUpClass(cls):
        game = mkfm.Disc(os.environ["FM_CUE"]).file(mkfm.GAME_FILE)[1]
        cls.START_UP = {**Kept.START_UP, mkfm.GAME_BASE: game.hex()}


@unittest.skipUnless(LIB, "no host cc")
class StateCheck(unittest.TestCase):
    """The state check covers both fighters in a fight."""

    def check(self, words):
        c = sh2cpu.Cpu(LIB)
        at, _, new = mkfm.EDITS[-1]
        c.put(at, bytes.fromhex(new))
        for a, v in words.items():
            c.set_word(a, v)
        for i in range(8, 15):
            c.s.r[i] = i
        c.s.r[15], c.s.pr, c.s.pc = STACK, sh2cpu.RETURN, at
        c.run()
        self.assertEqual(tuple(c.s.r[8:16]), tuple(range(8, 15)) + (STACK,))
        return c.s.r[0]

    def test_it_sums_what_the_hook_did_and_in_a_fight_both_fighters(self):
        base = {0x060FFF3C: 0x89ABCDEF, 0x060E1070: 0x1234}
        for mode in (0, 7, 8, 9):
            words = dict(base)
            words[0x060E105C] = mode
            want = 0x89ABCDEF ^ 0x1234 ^ mode << 24
            for p, times in ((P1, 1), (P2, 3)):
                for k, off in enumerate((0xC, 0x14, 0x50)):
                    words[p + off] = 0x01010101 * (3 + k) + times
                    if mode == 8:
                        want += times * words[p + off]
            self.assertEqual(self.check(words), want & 0xFFFFFFFF, mode)

    def test_the_hook_calls_it_there_and_it_reads_past_the_cache(self):
        self.assertIn("#define FIGHT_STATE ((unsigned long (*)(void))0x%08X)" % mkfm.STATE_AT, (HERE / "hook.c").read_text())
        self.assertIn("    unsigned long v = FIGHT_STATE();\n", (HERE / "hook.c").read_text())
        for p in (P1, P2):
            self.assertIn("%08x" % (p + 0x20000000), mkfm.EDITS[-1][2])
        self.assertGreater(mkfm.STATE_AT, mkfm.APART[-1][0] + len(mkfm.APART[-1][2]) // 2)
        self.assertLess(mkfm.STATE_AT + len(mkfm.EDITS[-1][2]) // 2, mkfm.STEPS["copies"][0] + 0x19B0)


class Checks(unittest.TestCase):
    def game(self):
        g = bytearray(0x80000)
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
