"""The tests of apart.py's routines, for the games that use them (test_mkfm.py, test_mkfv.py), on the host SH-2 (sh2cpu.py)."""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sh2cpu  # noqa: E402

LIB = sh2cpu.library()
STACK = 0x060FFB00


class Apart:
    """The game's: APART (apart()'s edits), LABELS, GAME (its arguments), SIZE (a fighter), READS (the offsets the two steps read of
    the other fighter), HEAP (the text windows': from, to), WINDOWS (bytes of it left to them), WRITES
    (what the steps write into the other fighter, but for his position: his own step overwrites that), LOOK (what the pose reads
    of the other's head)."""

    def fighters(self, seed=1):
        c, rng = sh2cpu.Cpu(LIB), random.Random(seed)
        for at, _, new in self.APART:
            c.put(at, bytes.fromhex(new))
        for p in self.GAME["fighters"]:
            c.put(p, bytes(rng.randrange(256) for _ in range(self.SIZE)))
        c.s.r[12:14] = self.GAME["fighters"]
        c.s.r[15], c.s.pr = STACK, sh2cpu.RETURN
        return c

    def call(self, c, routine, traps):
        c.traps, c.s.pc = traps, routine
        c.run()

    def lead(self, n):
        return int(self.APART[n][2], 16)

    def copied(self, change=lambda c: None):
        c, (p1, p2) = self.fighters(), self.GAME["fighters"]
        change(c)
        seen = []

        def before(c):                                  # the game's own work ahead of the steps: the copies show it
            seen.append((c.s.r[12], c.s.r[13]))
            c.set_word(p2 + 0xC, 0x12345678)
        self.call(c, self.lead(0), {self.GAME["before"]: before})
        self.assertEqual((c.s.pc, seen), (sh2cpu.RETURN, [(p1, p2)]))
        self.assertEqual((c.s.r[12], c.s.r[13], c.s.r[15]), (p1, self.GAME["copies"][1], STACK))
        return c

    def test_the_copies_hold_all_that_a_step_reads_of_the_other(self):
        c, counted = self.copied(), self.GAME["counted"]
        for p, copy in zip(self.GAME["fighters"], self.GAME["copies"]):
            for off in self.READS:
                if not (counted and off & ~3 == counted[0] & ~3):
                    self.assertEqual(c.word(copy + (off & ~3)), c.word(p + (off & ~3)), "%X +%X" % (copy, off))
        self.assertEqual(c.word(self.GAME["copies"][1] + 0xC), 0x12345678)
        self.assertEqual(self.lead(2), self.GAME["copies"][0])                      # the slave's player 1

    def test_the_pointers_lead_to_the_copies_during_the_steps_only(self):
        c, at = self.copied(), self.GAME["pointer"]
        (p1, p2), (of_1, of_2) = self.GAME["fighters"], self.GAME["copies"]
        self.assertEqual((c.word(p1 + at), c.word(p2 + at)), (of_2, of_1))
        self.finish(c)
        self.assertEqual((c.word(p1 + at), c.word(p2 + at)), (p2, p1))

    def test_player_2_sees_player_1s_frame_number_counted_as_his_step_counts_it(self):
        if not self.GAME["counted"]:
            return
        move, frame, flags, bit = self.GAME["counted"]
        (p1, p2), (of_1, of_2) = self.GAME["fighters"], self.GAME["copies"]
        for m, f, more in ((0x29, bit, 1), (0x29, 0xFF ^ bit, 0), (0, bit, 0)):
            def change(c):
                for p in (p1, p2):
                    c.put(p + move, m.to_bytes(2, "big"))
                    c.put(p + frame, b"\0\7")
                    c.put(p + flags, bytes([f]))
            c = self.copied(change)
            got = [int.from_bytes(c.get(p + frame, 2), "big") for p in (of_1, of_2, p1, p2)]
            self.assertEqual(got, [7 + more, 7, 7, 7])

    def finish(self, c, step=lambda c: None):
        """The master's step, the slave's end seen at the third look."""
        done, wait, ran = self.GAME["done"], self.LABELS["wait"], []
        c.put(done, b"\0")
        c.s.pr = sh2cpu.RETURN

        def both(c):
            ran.append((c.s.r[12], c.s.r[13]))
            step(c)
        self.call(c, self.lead(1), {self.GAME["step"]: both, wait: None})
        for _ in range(3):
            self.call(c, wait, {wait + 2: None})
            self.call(c, wait + 2, {wait: None, sh2cpu.RETURN: None})
            self.assertEqual(c.s.pc, wait)
        c.put(done, b"\1")
        self.call(c, wait, {})
        self.assertEqual((c.s.pc, ran, c.s.r[15]),
                         (sh2cpu.RETURN, [(self.GAME["fighters"][0], self.GAME["copies"][1])], STACK))

    def test_what_a_step_wrote_into_the_other_is_carried_over_and_nothing_else(self):
        (p1, p2), (of_1, of_2) = self.GAME["fighters"], self.GAME["copies"]
        for off, size in self.GAME["given"]:
            n = {"b": 1, "l": 4}[size]
            for of, p in ((of_1, p1), (of_2, p2)):
                c = self.copied()

                def step(c):
                    for q in (p1, p2):                  # each step's own writes: they stay
                        c.put(q, b"\5" * 0x80)
                        c.set_word(q + 0x700, 0xABCD)
                    c.put(of + off, b"\x5A\xA5\x5A\xA5"[:n])
                    self.want = c.get(p1, self.SIZE), c.get(p2, self.SIZE)
                self.finish(c, step)
                want = [bytearray(x) for x in self.want]
                want[p == p2][off:off + n] = b"\x5A\xA5\x5A\xA5"[:n]
                for q, other, w in ((p1, p2, want[0]), (p2, p1, want[1])):
                    w[self.GAME["pointer"]:self.GAME["pointer"] + 4] = other.to_bytes(4, "big")
                    self.assertEqual(c.get(q, self.SIZE), bytes(w), "+%X of %X" % (off, p))

    def test_in_a_replay_the_pose_turns_to_the_copy_and_the_pointer_comes_back(self):
        (p1, p2), (of_1, of_2), at = self.GAME["fighters"], self.GAME["copies"], self.GAME["pointer"]
        for p, other, copy in ((p1, p2, of_2), (p2, p1, of_1)):
            c, seen = self.fighters(), []
            c.s.r[12] = c.s.r[14] = p
            c.set_word(p + at, other)
            self.call(c, self.lead(3), {self.GAME["replay"][0]: lambda c: seen.append((c.s.r[14], c.word(p + at)))})
            self.assertEqual((seen, c.word(p + at)), ([(p, copy)], other))
            self.assertEqual((c.s.pc, c.s.r[12], c.s.r[15]), (sh2cpu.RETURN, p, STACK))

    def test_after_a_replays_step_the_copies_hold_what_the_next_pose_reads(self):
        _, after, (lo, hi) = self.GAME["replay"]
        self.assertTrue(set(self.LOOK) <= set(range(lo, hi)))
        for n in range(4, len(self.APART) - 1):
            c, ran = self.fighters(), []
            before = [c.get(of, 0x100) for of in self.GAME["copies"]]
            self.call(c, self.lead(n), {after: lambda c: ran.append(c.get(self.GAME["copies"][0], 0x100) == before[0])})
            self.assertEqual((ran, c.s.pc, c.s.r[15]), ([True], sh2cpu.RETURN, STACK))
            for p, of, b in zip(self.GAME["fighters"], self.GAME["copies"], before):
                self.assertEqual((c.get(of + lo, hi - lo), c.get(of, lo)), (c.get(p + lo, hi - lo), b[:lo]))

    def test_every_write_into_the_other_is_carried_over(self):
        self.assertEqual({off for off, _ in self.GAME["given"]}, set(self.WRITES))

    def test_everything_lies_in_the_heap_and_nothing_twice(self):
        code = len(bytes.fromhex(self.APART[-1][2]))
        used = [(self.APART[-1][0], self.APART[-1][0] + code),
                (self.GAME["was"], self.GAME["was"] + 8 * len(self.GAME["given"]))]
        used += [(of + lo, of + hi) for of in self.GAME["copies"] for lo, hi in self.GAME["spans"]]
        used.sort()
        self.assertGreaterEqual(used[0][0], self.HEAP[0] + self.WINDOWS)
        self.assertLessEqual(used[-1][1], self.HEAP[1])
        for a, b in zip(used, used[1:]):
            self.assertLessEqual(a[1], b[0])


class Kept:
    """The game's: EDITS, START_UP ({address: the game's words} of its reset of the heap, called at the first of them, with all it
    calls), HEAP_TOP (where that keeps the first free address), HEAP, WINDOWS."""

    def test_the_start_up_leaves_every_edit_as_written(self):
        c = sh2cpu.Cpu(LIB)
        for at, words in self.START_UP.items():
            c.put(at, bytes.fromhex(words))
        for at, _, new in self.EDITS:
            c.put(at, bytes.fromhex(new))
        first = min(at for at, _, _ in self.EDITS if at >= self.HEAP[0])
        c.set_word(self.HEAP[0], 0x12345678)
        c.set_word(self.HEAP_TOP, 0)
        c.s.r[15], c.s.pr, c.s.pc = STACK, sh2cpu.RETURN, next(iter(self.START_UP))
        c.run()
        self.assertEqual((c.s.pc, c.word(self.HEAP_TOP)), (sh2cpu.RETURN, self.HEAP[0]))       # it ran
        self.assertGreaterEqual(first, self.HEAP[0] + self.WINDOWS)
        for at, _, new in self.EDITS:
            self.assertEqual(c.get(at, len(bytes.fromhex(new))).hex(), "".join(new.split()).lower(), "%08X" % at)
        return c
