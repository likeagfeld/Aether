"""The tests that the edits of Sega AM2's fighters share (test_mkfm.py, test_mkfv.py, test_mkvf2.py), on the host SH-2
(sh2cpu.py): the game's words as the mk script checks and writes them, the calls out of them answered by the test."""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fightcode  # noqa: E402
import sh2cpu  # noqa: E402

LIB = sh2cpu.library()
GBR, STACK, LIST = 0x060FFC00, 0x060FFB00, 0x060A0000
NEXT_JOB = GBR + 72                                     # where the next job for the slave SH-2 goes (SGL)
RETAIL, OURS = 1, 2
SHARED, OWN = GBR + 828, 0x060022B0                     # slRandom's state, and the slave's (hook.c's G)
RAND_STOCK = "D172 C6CF 031A 0017 D16F 001A 301C C2CF 6109 4029 431A 4100 E100 000B 301E"
REGS = ("pc", "pr", "gbr", "vbr", "mach", "macl", "sr", "t", "q", "m")
SEEDS = (0, 1, 0x7FFF8000, 0x4C53C0DE, 0xFFFFFFFF)


class Code:
    """The game's: EDITS."""

    def cpu(self, side):
        c = sh2cpu.Cpu(LIB)
        for e in self.EDITS:
            c.put(e[0], bytes.fromhex(e[side]))
        c.set_word(NEXT_JOB, LIST)
        c.s.gbr, c.s.r[15] = GBR, STACK
        return c

    def go(self, c, start, end, traps):
        """From start to end, the calls on the way answered by traps: the bytes of jobs left for the slave."""
        c.traps, c.s.pc = {**traps, end: None}, start
        c.run()
        self.assertEqual(c.s.pc, end)
        return c.word(NEXT_JOB) - LIST


class Walls(Code):
    """The game's: P1, P2, COLI (the fighters, the collision task's object); WALLS (the first edited word, the end, player
    1's half, player 2's), WALL_REGS (at the first)."""

    def walls(self, side):
        start, end, half, second = self.WALLS
        c, done = self.cpu(side), []
        for i, v in self.WALL_REGS.items():
            c.s.r[i] = v

        def p1(c):
            self.assertEqual(tuple(c.s.r[12:15]), (self.P1, self.P2, self.COLI))
            done.append("P1")
            c.s.r[7] = c.s.r[8] = 0

        def p2(c):                                      # its first words set the three for P2, then it goes on into P1's
            c.s.r[12:15] = self.P2, self.P1, self.COLI
            done.append("P2")
            c.s.r[7] = c.s.r[8] = 0
        jobs = self.go(c, start, end, {half: p1, second: p2})
        return done, jobs, tuple(c.s.r[12:15]), c.s.r[15]

    def test_the_master_does_both_walls_p1_first(self):
        self.assertEqual(self.walls(OURS), (["P1", "P2"], 0, (self.P1, self.P2, self.COLI), STACK))

    def test_the_retail_code_leaves_p2s_walls_to_the_slave(self):
        self.assertEqual(self.walls(RETAIL), (["P1"], 12, (self.P1, self.P2, self.COLI), STACK))


class Spheres(Code):
    """The game's: SPHERES (the first edited word, the end, player 2's spheres)."""

    def spheres(self, side):
        start, end, second = self.SPHERES
        c, done = self.cpu(side), []
        jobs = self.go(c, start, end, {second: lambda c: done.append((c.s.r[0], c.s.r[1]))})
        return done, jobs, c.s.r[15]

    def test_p2s_hit_spheres_are_done_before_p1s_and_the_test(self):
        """After 0x11 (on, purge) went to the cache's register at 0xFFFFFE90 + 2, as the game's hit test does it."""
        new = next(e[OURS] for e in self.EDITS if e[0] == self.SPHERES[0]).split()
        self.assertEqual((new[3], new[4][0]), ("8012", "B"))               # mov.b r0,@(2,r1), then the call
        self.assertEqual(self.spheres(OURS), ([(0x11, 0xFFFFFE90)], 0, STACK))

    def test_the_retail_code_leaves_p2s_spheres_to_the_slave(self):
        self.assertEqual(self.spheres(RETAIL), ([], 12, STACK))


class OwnRows(Code):
    """The game's: FIRST_ROWS (the row each SH-2 starts the first pass with, as a byte offset), SECOND (where each starts the
    second pass: its row and that row's bit)."""

    def test_each_sh2_reads_the_rows_it_wrote_itself(self):
        def rows(side):
            out = []
            for at in self.SECOND:
                c = self.cpu(side)
                self.go(c, at, at + 4, {})
                self.assertEqual(c.s.r[11], 1 << c.s.r[13] // 4)
                out.append(c.s.r[13])
            return tuple(out)
        self.assertEqual(rows(OURS), self.FIRST_ROWS)
        self.assertEqual(rows(RETAIL), self.FIRST_ROWS[::-1])


class WholeHits(Code):
    """The game's: ROWS (a long per sphere of player 2: its hits by player 1's), RADII, COLUMNS (a long per sphere of player
    1), RESULT, MERGE (from the wait's end to the merge)."""

    def merge(self, side, rows, radii, columns):
        c = self.cpu(side)
        for at, longs in ((self.ROWS, rows), (self.RADII, radii), (self.COLUMNS, columns)):
            for i, v in enumerate(longs):
                c.set_word(at + 4 * i, v)
        c.s.r[8:15] = range(8, 15)
        self.assertEqual(self.go(c, self.MERGE[0], self.MERGE[1], {}), 0)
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


class TwoSh2s(Code):
    """The game's own hit test, both passes, on two SH-2s that share the memory. The game's: EDITS, GAME (its program file),
    BASE; FIRST (from, to: the first pass; then a loop in it that waits for the slave), SECOND_PASS (its function), WAIT (in
    that, the call of its half done), IN_OR (between the read and the write of a hit's column), STATE (spans to set at
    random: below a size, 0 anything, None rows of hits), FLAGS (each fighter's first long), MODE (a byte)."""

    FLAGS = ()

    def fight(self, side, seed, order):
        """order: "in turn"; "late": the slave starts the first pass when the master has done both; "at once": the slave's
        second pass between the master's read and write of its first hit's column. -> the memory both leave."""
        c, rng = self.cpu(side), random.Random(seed)
        game = bytearray(self.GAME)
        if side == OURS:
            for at, _, new in self.EDITS:
                game[at - self.BASE:at - self.BASE + len(bytes.fromhex(new))] = bytes.fromhex(new)
        c.put(self.BASE, game)
        for lo, hi, top in self.STATE:
            for a in range(lo, hi, 4):
                c.set_word(a, rng.randrange(-top, top) & 0xFFFFFFFF if top else rng.getrandbits(32) if top == 0 else
                           rng.getrandbits(22) & rng.getrandbits(22) & rng.getrandbits(22))
        for at in self.RADII:
            for i in range(22):
                c.set_word(at + 4 * i, rng.choice((0, 0x3000, 0x6000, 0x9000)))
        for a in range(self.COLUMNS, self.COLUMNS + 176, 4):
            c.set_word(a, 0)
        for a in self.FLAGS:
            c.set_word(a, rng.choice((0, 8, 8)))
        c.put(self.MODE, bytes([rng.choice((0, 2, 5, 6))]))
        c.set_word(NEXT_JOB - 4, LIST)                  # the slave's place in the list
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
                c.set_word(NEXT_JOB - 4, LIST + 12 * len(jobs))
            switch(mine)

        def master(start, *stops):
            c.s.pc, c.traps = start, {s: None for s in stops}
            c.run()

        c.s.pr = sh2cpu.RETURN
        start, end, *wait = self.FIRST
        master(start, end, *wait)
        if order != "late" or c.s.pc != end:
            slave()
            master(c.s.pc, end)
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


class Random(Code):
    """The game's: SLRANDOM."""

    def draw(self, side, slave, shared, own):
        """slRandom once: what it returns, both states and the registers a caller may count on."""
        c = sh2cpu.Cpu(LIB)
        c.put(self.SLRANDOM, bytes.fromhex(RAND_STOCK))
        c.set_word((self.SLRANDOM + 8 & ~3) + 4 + 4 * 0x6F, 0x3039)
        for e in self.EDITS:
            c.put(e[0], bytes.fromhex(e[side]))
        c.set_word(SHARED, shared)
        c.set_word(OWN, own)
        for i in range(2, 15):
            c.s.r[i] = 0x1000 + i
        c.s.gbr, c.s.r[15], c.s.macl, c.s.pr, c.s.pc = GBR, STACK, 0xCAFE, sh2cpu.RETURN, self.SLRANDOM
        if slave and side == OURS:                      # BCR1 (0xFFFFFFE0) reads 83F0 there; here it reads 0
            c.traps = {fightcode.RAND_AT + 4: None}
            c.run()
            c.traps, c.s.r[0] = {}, 0x83F0
        c.run()
        self.assertEqual(c.s.pc, sh2cpu.RETURN)
        keep = (c.s.r[2],) + tuple(c.s.r[4:16]) + (c.s.macl,)
        return c.s.r[0], c.word(SHARED), c.word(OWN), keep

    def test_the_master_draws_as_the_retail_code_does(self):
        for s in SEEDS:
            self.assertEqual(self.draw(OURS, False, s, 0x55), self.draw(RETAIL, False, s, 0x55))

    def test_the_slave_draws_the_same_numbers_from_its_own_state(self):
        for s in SEEDS:
            number, state, _, keep = self.draw(RETAIL, False, s, 0x55)
            self.assertEqual(self.draw(OURS, True, 0x55, s), (number, 0x55, state, keep))


class Seed:
    """The game's: EDITS; HOOK_C, hook.c's text."""

    def test_the_slaves_state_is_the_sessions_seed_past_the_cache(self):
        """hook_boot sets G.seed on every console from START and the title's init only reads it."""
        self.assertRegex(self.HOOK_C, r"static struct \{\n    unsigned long seed;")
        self.assertEqual(self.HOOK_C.count("G.seed"), 2)
        self.assertIn("        G.seed = MAILBOX[0];\n", self.HOOK_C)
        self.assertIn("        RNG_STATE = G.seed;\n", self.HOOK_C)
        rand = bytes.fromhex(next(e[OURS] for e in self.EDITS if e[0] == fightcode.RAND_AT))
        self.assertEqual(rand[-4:].hex(), "%08x" % (OWN + 0x20000000))


class Checks:
    """The game's: EDITS, BASE."""

    def game(self):
        g = bytearray(0x60000)
        for at, old, _ in self.EDITS:
            old = bytes.fromhex(old)
            g[at - self.BASE:at - self.BASE + len(old)] = old
        return g

    def test_every_edit_is_written_over_its_stock_words(self):
        g = self.game()
        fightcode.edit(g, self.BASE, "GAME", self.EDITS)
        for at, _, new in self.EDITS:
            new = bytes.fromhex(new)
            self.assertEqual(g[at - self.BASE:at - self.BASE + len(new)], new)

    def test_one_wrong_word_anywhere_writes_nothing(self):
        for at, old, _ in self.EDITS:
            for off in (0, len(bytes.fromhex(old)) - 1):
                g = self.game()
                g[at - self.BASE + off] ^= 1
                before = bytes(g)
                with self.assertRaises(SystemExit):
                    fightcode.edit(g, self.BASE, "GAME", self.EDITS)
                self.assertEqual(bytes(g), before)
