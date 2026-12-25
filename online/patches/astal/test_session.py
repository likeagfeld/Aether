#!/usr/bin/env python3
"""The rig's build of the hook on the host (ast_sim.py): its patches, then two consoles in one session of the helper's own
relay and feeds, with the game's questions, a movie and a leave. No emulator, no game data.

  HARNESS=1 ./build.sh && /usr/bin/python3 -m unittest -v test_session      (needs a host cc)
  ASTAL_CUE="Astal (USA) (3S).cue" ...                                      (+ the game's own pad read)
  AST_ELF=other/hook.elf ...                                                (prove_fail.py: a mutated build)"""

import os
import random
import re
import struct
import unittest
from pathlib import Path

import ast_sim as A

HERE = Path(__file__).resolve().parent
if os.environ.get("AST_ELF"):
    A.ELF = Path(os.environ["AST_ELF"])
CUE = os.environ.get("ASTAL_CUE")
LIB = A.sh2cpu.library() if A.ELF.exists() else None
SRC = (HERE / "hook.c").read_text()
START = 0x0800


def define(name, base=16):
    if base == 10:
        return int(re.search(r"^#define %s\s+(\d+)" % name, SRC, re.M).group(1))
    return int(re.search(r"^#define %s\s+[^0\n]*(0x[0-9A-F]+)" % name, SRC, re.M).group(1), 16)


def pads(seed, runs=600):
    r = random.Random(seed)
    row = [r.choice((0, 0, 0x8000, 0x4000, 0x0400, 0x0100, 0x9400, 0x0080)) for _ in range(runs)]
    return lambda run: row[min(run, runs - 1)]


@unittest.skipUnless(LIB, "needs a host cc and HARNESS=1 ./build.sh")
class Case(unittest.TestCase):
    def pair(self, p0=None, p1=None):
        cs = [A.Console(LIB, 0, p0), A.Console(LIB, 1, p1)]
        for c in cs:
            c.boot()
        return cs

    def play(self, cs, game, **kw):
        s = A.Session(cs, [game, game], **kw).play()
        self.assertEqual(s.relay.desync, 0)
        return s


class Boot(Case):
    def test_a_session_patches_every_place_and_nothing_else(self):
        c = A.Console(LIB, 0)
        was = c.c.get(A.GAME, 0x45BB0)
        c.boot()
        now, table = c.c.get(A.GAME, 0x45BB0), dict(A.stock_words())
        changed = {A.GAME + (o & ~3) for o in range(len(was)) if was[o] != now[o]}
        extra = {a + k for a in (A.LOAD, A.VOICE, A.PAUSE, A.IDLE) for k in (4, 8)}       # a jump is three longs
        self.assertEqual(changed - extra, set(table) & changed)
        self.assertEqual(set(table) - changed, set())
        s = c.sym
        self.assertEqual((c.u32(define("PAD_LIT")) + define("PAD_BSRF") + 4) & 0xFFFFFFFF, s["_hook_pad"])
        self.assertEqual(c.u32(define("PER_LIT")), s["_hook_per"])
        self.assertEqual(c.u32(A.SCENE_CLEAR), c.u32(A.SCENE_SET))
        for at, name in ((A.LOAD, "_hook_load"), (A.VOICE, "_hook_voice"), (A.PAUSE, "_hook_pause"), (A.IDLE, "_hook_idle"),
                         (define("JOB_POST") + 2, "_hook_job")):
            self.assertEqual(c.c.get(at, 12), struct.pack(">4HI", 0xD001, 0x402B, 9, 9, s[name]), name)
        self.assertEqual(c.c.get(define("JOB_POST"), 2), b"\0\x09")

    def test_with_no_session_the_program_is_stock(self):
        c = A.Console(LIB, 0)
        was = c.c.get(A.GAME, 0x45BB0)
        c.boot(seats=0)
        self.assertEqual(was, c.c.get(A.GAME, 0x45BB0))

    def test_another_program_is_left_alone(self):
        for at, v in A.stock_words():
            c = A.Console(LIB, 0)
            c.c.set_word(at, v ^ 1)
            was = c.c.get(A.GAME, 0x45BB0)
            c.boot()
            self.assertEqual(c.seats, 0, "%08X" % at)
            self.assertEqual(was, c.c.get(A.GAME, 0x45BB0))

    def test_whatever_the_console_did_before_the_game_finds_the_same_ram(self):
        got = []
        for junk in (0x5A, 0xC3):
            c = A.Console(LIB, 0)
            keep = [(a, c.c.get(a, n)) for a, n in ((A.GAME, 0x45BB0), (0x060F5BB0, 0x2450), (0x06003FF8, 8))]
            c.c.put(0x06001800, bytes([junk]) * (0x100000 - 0x1800))
            c.c.put(0x00200000, bytes([junk]) * 0x100000)
            for a, b in keep:
                c.c.put(a, b)
            home = c.sym["_G"], c.c.get(0x06002800, 0x548)
            c.boot()
            hi = bytearray(c.c.get(0x06000000, 0x100000))
            g = hi.find(home[1], 0xF8000)               # the copy of Aether's code is the one thing that differs
            self.assertGreater(g, 0)
            hi[g:g + 0x548] = bytes(0x548)
            got.append((bytes(hi[0x2100:]).hex()[:80], hash(bytes(hi[0x2100:])), c.c.get(0x00200000, 0x100000)))   # above the stack
        self.assertEqual(got[0][2], bytes(0x100000))
        self.assertTrue(got[0] == got[1])


class Steps(Case):
    def test_both_consoles_play_both_pads_at_the_same_run(self):
        p = [pads(1), pads(2)]
        cs = self.pair(*p)

        def game(c):
            for _ in range(400):
                yield from c.step()
                yield
        s = self.play(cs, game, late={1: 3})
        self.assertEqual(cs[0].taken, cs[1].taken)
        self.assertGreater(s.relay.checked_n, 50)
        for run in range(20, 400):
            self.assertEqual(cs[0].taken[run], tuple((0, 2, p[k](run - 6)) for k in (0, 1)), run)

    def test_a_console_with_no_pad_still_has_two_players_in_the_game(self):
        cs = self.pair(pads(3), pads(4))
        cs[1].plugged = 0

        def game(c):
            for _ in range(100):
                yield from c.step()
                yield
        self.play(cs, game)
        self.assertEqual(cs[0].taken, cs[1].taken)
        self.assertEqual({x[1] for x in cs[0].taken.values()}, {(0, 2, 0)})
        self.assertGreater(len({x[0] for x in cs[0].taken.values()}), 3)

    def test_holding_a_b_c_start_goes_back_to_aether_with_its_code_whole(self):
        """The stage programs load over 0x06002800; the guard enters that code only while it sums to its seal."""
        home = [random.Random(5).getrandbits(32) for _ in range(0x151)]
        home.append((0xFFFFFFA5 - sum(home)) & 0xFFFFFFFF)
        home = struct.pack(">%dI" % 0x152, *home)
        for whole in (True, False):
            cs = [A.Console(LIB, 0, lambda run: 0x0F00 if run >= 60 else 0), A.Console(LIB, 1)]
            for c in cs:
                c.c.put(0x06002800, home)
                c.boot()
                c.c.put(0x06002800, b"\xAA" * 0x548)          # a stage's program
            if not whole:
                at = cs[0].c.get(0x060F8000, 0x1000).index(home)
                cs[0].c.put(0x060F8000 + at, b"\0\0\0\1")

            def game(c):
                while c.run_no < 200:
                    yield from c.step()
                    yield
            s = self.play(cs, game)
            self.assertEqual(s.left, {0})
            self.assertEqual(cs[0].c.get(0x06002800, 0x548), home if whole else b"\xAA" * 0x548)
            self.assertLess(cs[0].run_no, 75)
            self.assertEqual(cs[1].run_no, 200)                     # the other plays on
            self.assertTrue(all(x[0][2] & 0x0F00 != 0x0F00 for x in cs[1].taken.values()))


class Vblank(Case):
    """hook_vbl, the game's vblank-out: the leave while no step runs."""

    def console(self, held):
        """held(field): A+B+C+Start at that field, with the guard's address as an exit."""
        c = A.Console(LIB, 0, lambda run: 0x0F00 if held(c.n) else 0)
        c.n, c.asked = 0, 0
        c.boot()
        c.c.put(define("VBL_OUT"), bytes.fromhex("000B0009"))
        return c

    def fields(self, c, n):
        """n fields with no step: the field the console left at, or None."""
        for c.n in range(c.n + 1, c.n + n + 1):
            try:
                for _ in c.call(c.sym["_hook_vbl"]):
                    self.fail("a vblank that waits")
            except A.Left:
                return c.n

    def test_a_leave_in_a_load_needs_no_step(self):
        self.assertIsNone(self.fields(self.console(lambda n: False), 400))
        for press in (define("LS_LEAVE_QUIET", 10) + 5, 60, 200):
            at = self.fields(self.console(lambda n: press <= n), 400)
            self.assertIsNotNone(at, press)
            self.assertLess(at - press, 75, press)                 # 67 with no line to say it on
        self.assertIsNone(self.fields(self.console(lambda n: n == 60), 400))        # one field alone is no hold

    def test_while_steps_run_the_field_asks_nothing(self):
        cs = self.pair()
        for c in cs:
            c.c.put(define("VBL_OUT"), bytes.fromhex("000B0009"))

        def game(c):
            for _ in range(60):
                yield from c.step()
                was = c.asked
                for _ in c.call(c.sym["_hook_vbl"]):
                    pass
                self.assertEqual(c.asked, was)
                yield
        self.play(cs, game)
        self.assertGreater(cs[0].asked, 50)

    def test_with_no_session_the_field_asks_nothing(self):
        c = self.console(lambda n: True)
        c.c.put(c.sym["_S"] + 4, b"\0")
        self.assertIsNone(self.fields(c, 200))
        self.assertEqual(c.asked, 0)


class Check(Case):
    def test_the_check_word_sees_what_can_be_hit_and_not_an_ornament(self):
        for boxes, same in ((1, False), (0, True)):
            cs = self.pair()
            for k, c in enumerate(cs):
                task = define("TASKS")
                c.c.put(task, bytes(0x100))
                c.c.set_word(task + 4, task + 0x80)
                c.c.set_word(task + 0x80 + 36, 0x00A00000 + k)
                for at in (88, 92):
                    c.c.set_word(task + 0x80 + at, boxes)

            def game(c):
                for _ in range(40):
                    yield from c.step()
                    yield
            s = A.Session(cs, [game, game]).play()
            self.assertEqual(s.relay.desync == 0, same)


class Questions(Case):
    """The game asks each pass; when a console's own drive or sound is done differs. Both hear yes at one run, not before
    the later one is done."""

    def ask(self, at, own, yes=1, late=None, before=None, start=20, ready=((0, 0), (0, 60), (60, 0), (25, 90))):
        for r in ready:
            cs = self.pair()

            def game(c):
                n = 0
                c.answers = []
                if before:
                    before(c)
                while True:
                    yield from c.step()
                    yield
                    if c.run_no < start:
                        continue
                    own(c, n >= r[c.seat])
                    n += 1
                    c.answers.append((yield from c.call(at)))
                    if c.answers[-1] == yes:
                        break
                c.opened = c.run_no
                for _ in range(20):
                    yield from c.step()
                    yield
            self.play(cs, game, late=late)
            self.assertEqual(cs[0].opened, cs[1].opened, r)
            self.assertEqual(cs[0].answers, cs[1].answers)
            self.assertGreaterEqual(cs[0].opened, start + max(r), r)
            self.assertLessEqual(cs[0].opened, start + max(r) + 12, r)
            self.assertEqual(set(cs[0].answers[:-1]) - {0}, set())
        return cs

    def test_a_stages_load(self):
        self.ask(A.LOAD, lambda c, done: c.c.set_word(define("LOAD_STATE"), 0x100 if done else 0x101))
        self.ask(A.LOAD, lambda c, done: c.c.set_word(define("LOAD_STATE"), 0x100 if done else 0x104), late={0: 4})

    def test_a_voice(self):
        task = 0x060C7574

        def own(c, done):
            c.c.set_word(define("VOICE"), task)
            c.c.put(task + 17, bytes([4 if done else 3]))
        self.ask(A.VOICE, own)

    def test_no_voice_is_no_question(self):
        cs = self.pair()

        def game(c):
            yield from c.step()
            yield
            c.answer = yield from c.call(A.VOICE)
        self.play(cs, game)
        self.assertEqual([c.answer for c in cs], [2, 2])

    def test_a_stages_end_waits_for_the_scenery_read(self):
        cs = self.ask(A.IDLE, lambda c, done: c.c.set_word(define("DISC_MODE"), 3 if done else 4))
        self.assertEqual([c.ticks for c in cs], [0, 0])

    def test_a_read_begun_meanwhile_is_finished_first(self):
        """It said it stood still; a read began before the answer came round."""
        cs = self.pair()

        def game(c):
            mode = define("DISC_MODE")
            c.tick = lambda: c.c.set_word(mode, 0 if c.ticks >= 3 else 4)
            for n in range(100):
                yield from c.step()
                yield
                c.c.set_word(mode, 4 if c.seat and n >= 3 else 0)
                if (yield from c.call(A.IDLE)):
                    c.mode = c.u32(mode)
                    break
            c.opened = c.run_no
        s = A.Session(cs, [game, game]).play()
        self.assertEqual(cs[0].opened, cs[1].opened)
        self.assertEqual([c.mode for c in cs], [0, 0])
        self.assertEqual([c.ticks for c in cs], [0, 3])
        self.assertFalse(s.relay.desync)

    def test_a_pause_stops_each_music_in_its_own_time(self):
        def own(c, done):
            c.c.set_word(define("MUSIC"), 0x060C7600)
            c.c.set_word(define("RING_PART"), 1 if done and not c.sounds else 2)
        cs = self.ask(A.PAUSE, own)
        self.assertEqual([c.sounds for c in cs], [[0x86], [0x86]])

    def test_a_pause_needs_a_quiet_buffer(self):
        cs = self.pair()

        def game(c):
            c.c.set_word(define("MUSIC"), 0x060C7600)
            c.c.set_word(define("RING_PART"), 1)
            c.c.set_word(define("RING_BUSY"), 1)
            for _ in range(60):
                yield from c.step()
                yield
                self.assertEqual((yield from c.call(A.PAUSE)), 0)
        self.play(cs, game)
        self.assertEqual([c.sounds for c in cs], [[], []])

    def test_with_no_music_and_no_voice_the_pause_is_at_once(self):
        cs = self.pair()

        def game(c):
            yield from c.step()
            yield
            c.answer = yield from c.call(A.PAUSE)
        self.play(cs, game)
        self.assertEqual([c.answer for c in cs], [1, 1])

    def test_the_scenerys_flag_rises_at_one_run(self):
        for ready in ((0, 0), (0, 50), (70, 10)):
            cs = self.pair()

            def game(c):
                flag, mine = A.SCENE_FLAG, c.u32(A.SCENE_CLEAR)
                c.c.set_word(flag, 1)                       # the last stage's
                c.seen = []
                for n in range(140):
                    if n == 10:
                        c.c.set_word(mine, 0)               # a stage starts its scenery
                    if n == 11 + ready[c.seat]:
                        c.c.set_word(mine, 1)               # its first part is in, here
                    yield from c.step()
                    yield
                    c.seen.append(c.u32(flag))
            self.play(cs, game)
            self.assertEqual(cs[0].seen, cs[1].seen)
            up = 10 + cs[0].seen[10:].index(1)
            self.assertEqual(cs[0].seen, [1] * 10 + [0] * (up - 10) + [1] * (140 - up))
            self.assertGreaterEqual(up, 11 + max(ready))
            self.assertLess(up, 11 + max(ready) + 12)

    def test_a_partner_who_leaves_in_a_load_holds_nobody_for_long(self):
        cs = self.pair(None, lambda run: 0x0F00 if run >= 40 else 0)

        def game(c):
            for _ in range(20):
                yield from c.step()
                yield
            c.c.set_word(define("LOAD_STATE"), 0x101 if c.seat else 0x100)
            while not (yield from c.call(A.LOAD)):
                yield from c.step()
                yield
            c.opened = c.run_no
        s = A.Session(cs, [game, game]).play()
        self.assertEqual(s.left, {1})
        self.assertLess(cs[0].opened, 60 + 120 + 20)


class Movies(Case):
    def film(self, lengths, press=(), late=None):
        """Both consoles: 30 passes, a movie of lengths[seat] fields that ends early on a held Start, the pass after it."""
        def mine(seat):
            at = [r for s, r in press if s == seat]
            return lambda run: START if any(r <= run < r + 4 for r in at) else 0
        cs = self.pair(mine(0), mine(1))

        def game(c):
            for _ in range(30):
                yield from c.step()
                yield
            c.fields, c.held, skipped = 0, 0, 0
            while c.fields < lengths[c.seat] and not skipped:
                for _ in c.vblank():
                    c.held += 1
                    yield
                c.fields += 1
                skipped = c.game_pads()[0][2] & START
                yield
            c.c.set_word(define("SKIPPED") & ~3, 0x7777 | (1 if skipped else 0) << 16)
            c.c.put(define("PAD_WORDS"), b"\x08" * 24)
            yield from c.step()
            c.after = c.run_no
            c.result = c.c.get(define("SKIPPED"), 2)
            c.rest = c.c.get(define("PAD_WORDS"), 24)
            for _ in range(20):
                yield
                yield from c.step()
        s = self.play(cs, game, late=late)
        self.assertEqual(cs[0].after, cs[1].after)
        self.assertEqual(cs[0].result, cs[1].result)
        self.assertEqual([c.rest for c in cs], [bytes(24)] * 2)
        after = cs[0].after
        for k in (0, 1):
            for run in range(after - 1, after + 15):
                self.assertEqual(cs[0].taken[run], cs[1].taken[run], run)
        return cs, s

    def test_left_alone_both_leave_at_one_run_and_unskipped(self):
        for lengths in ((200, 200), (200, 330), (330, 200)):
            cs, _ = self.film(lengths)
            self.assertEqual([c.fields for c in cs], list(lengths))
            self.assertEqual(cs[0].result, b"\0\0")

    def test_anyones_start_ends_it_for_both(self):
        for press in ([(0, 80)], [(1, 80)], [(0, 90), (1, 80)], [(0, 60), (1, 160)]):
            cs, _ = self.film((2000, 2000), press, late={1: 2})
            self.assertEqual(cs[0].result, b"\0\1")
            for c in cs:
                self.assertLess(c.fields, 160, press)

    def test_a_start_after_one_movie_is_over_is_the_same_answer_on_both(self):
        cs, _ = self.film((60, 2000), [(1, 150)])
        self.assertEqual([c.result for c in cs], [b"\0\1"] * 2)
        self.assertEqual(cs[0].fields, 60)

    def test_a_call_lost_in_a_movie_gives_each_console_back_to_its_player(self):
        for lost in (True, False):
            cs = self.pair(lambda run: START if cs[0].field > 90 else 0)
            for c in cs:
                for _ in c.vblank():
                    pass
            c = cs[0]
            c.c.put(define("LS_MB") - 0x20000000 + 0x158, bytes([lost]))
            for c.field in range(1, 101):
                for _ in c.vblank():
                    self.fail("the movie waits")
                if c.field == 60:
                    self.assertEqual(c.seats, 0 if lost else 2)
            self.assertEqual(bool(c.game_pads()[0][2] & START), lost)       # its own Start again, with no line

    def test_the_movie_never_waits_for_the_line(self):
        cs, _ = self.film((200, 200), late={0: 9})
        self.assertEqual([c.held for c in cs], [0, 0])


class Second(Case):
    def test_the_fades_step_shows_a_pass_later_and_the_programs_own_word_wins(self):
        c = A.Console(LIB, 0)
        c.boot()
        c.c.put(define("FADE_POST"), bytes.fromhex("000B0009"))
        at, own = define("FADE_AT"), c.u32(define("FADE_AT0"))

        def word(a, v=None):
            if v is not None:
                c.c.put(a, struct.pack(">H", v))
            return struct.unpack(">H", c.c.get(a, 2))[0]

        def fade(program=None):
            """A pass: the program writes its word, or not, and the second CPU steps its own by one."""
            for _ in c.call(c.sym["_hook_fade"]):
                pass
            seen = word(at)
            if program is not None:
                word(at, program)
            word(own, word(own) + 1)
            return seen
        c.c.put(define("FADE_LEN"), bytes.fromhex("0020"))
        c.c.put(define("FADE_HOLD"), b"\1")
        self.assertEqual([fade(), fade(), fade(0x30), fade(), fade(), fade()], [0, 1, 2, 0x30, 0x31, 0x32])
        self.assertEqual((word(c.u32(define("FADE_LEN0"))), c.c.get(c.u32(define("FADE_HOLD0")), 1)), (0x20, b"\1"))
        self.assertEqual((c.u32(define("FADE_LEN1")), c.u32(define("FADE_AT1"))), (c.u32(define("FADE_LEN0")), own))


class Sweep(Case):
    def test_what_the_opening_movie_left_is_gone_and_nothing_else(self):
        for state, gone in ((0x00020002, True), (0x00020001, False), (0x00050002, False)):
            c = A.Console(LIB, 0)
            c.boot()
            c.c.put(0x06002000, b"\x5A" * 0x60000)
            c.c.set_word(define("GAME_STATE"), state)
            for n, _ in enumerate(c.call(c.sym["_hook_pad"])):      # it then waits for its partner
                if n == 60:
                    break
            b = c.c.get(0x06002000, 0x60000)
            self.assertEqual(b[0x200:0x5E000], (b"\0" if gone else b"\x5A") * 0x5DE00)
            self.assertEqual(b[0x5E000:], b"\x5A" * 0x2000)


class Programs(Case):
    """A stage's program, called once a pass; its load lands between two passes."""
    HEAD, TIMER = bytes.fromhex("D301432B0009FFFF0600200C"), bytes.fromhex("61106330611C633C")

    def run_it(self, at, seats=2, loads=(5,)):
        prog = bytearray(0x5B000)
        prog[:12] = self.HEAD
        prog[12:26] = bytes.fromhex("D202612271012212000B00090009")      # calls at 0x060D1000 + 1
        prog[24:28] = struct.pack(">I", 0x060D1000)
        prog[at:at + 8] = self.TIMER
        cs = [A.Console(LIB, k) for k in (0, 1)]
        for c in cs:
            c.boot(seats)
            c.ram = []

        def game(c):
            for n in range(20):
                if n in loads:
                    c.c.put(0x06002000, bytes(prog))
                yield from c.step()
                if n >= loads[0]:
                    yield from c.call(0x06002000)
                    c.ram.append((c.run_no, c.u32(0x060D1000), c.c.get(0x06002000, len(prog))))
                yield
        self.play(cs, game) if seats else [list(game(c)) for c in cs]
        return bytes(prog), cs

    def test_the_birds_search_reads_no_timer(self):
        for at in (0x400, 0x3D674 + 2, 0x43350):
            prog, cs = self.run_it(at)
            want = bytearray(prog)
            want[6:8] = bytes(2)
            want[at:at + 4] = bytes.fromhex("E100E300")
            self.assertEqual(cs[0].ram, cs[1].ram)
            self.assertEqual([r[1] for r in cs[0].ram], list(range(1, 16)))
            for r in cs[0].ram:
                self.assertEqual(r[2], bytes(want))

    def test_every_program_read_in_is_changed_and_each_once(self):
        prog, cs = self.run_it(0x400, loads=(3, 9, 14))
        self.assertEqual(set(r[2][0x400:0x404].hex() for r in cs[0].ram), {"e100e300"})

    def test_offline_a_program_is_stock(self):
        prog, cs = self.run_it(0x400, seats=0)
        self.assertEqual(set(r[2] for r in cs[0].ram), {prog})


@unittest.skipUnless(LIB and CUE, "needs ASTAL_CUE (the retail Redump image) and HARNESS=1 ./build.sh")
class Game(Case):
    def test_every_stage_program_loses_its_timer(self):
        import mkastal
        disc = mkastal.Disc(CUE)
        progs = [bytes(disc.file(r[1])[1]) for r in disc.entries() if re.fullmatch(r"R\d\d\.BIN", r[1])]
        self.assertEqual(len(progs), 25)
        c = A.Console(LIB, 0)
        c.boot()
        for b in progs:
            self.assertEqual((b[:12], b.count(Programs.TIMER)), (Programs.HEAD, 1))
            self.assertLess(0x06002000 + len(b), define("PROGRAM_END"))
            c.c.put(0x06002000, b)
            c.c.set_word(0x06002008, c.sym["_hook_enter"])
            for _ in c.call(0x06002000, end=0x0600200C):
                pass
            want = bytearray(b)
            want[6:8], at = bytes(2), b.index(Programs.TIMER)
            want[at:at + 4] = bytes.fromhex("E100E300")
            self.assertEqual(c.c.get(0x06002000, len(b)), bytes(want))

    def test_the_games_own_pad_read_takes_the_bundle(self):
        """0x060B804C itself, from the main loop's call: held and newly pressed for both players, equal on both consoles."""
        import mkastal
        image = bytes(mkastal.Disc(CUE).file(mkastal.EXE)[1])
        p = [pads(8), pads(9)]
        cs = [A.Console(LIB, k, p[k], image) for k in (0, 1)]
        for c in cs:
            c.boot()
            c.words = {}

        def game(c):
            for _ in range(200):
                run = c.run_no
                yield from c.step()
                c.words[run] = struct.unpack(">12H", c.c.get(define("PAD_WORDS"), 24))
                yield
        self.play(cs, game)
        self.assertEqual(cs[0].words, cs[1].words)
        for run in range(20, 200):
            w, now, was = cs[0].words[run], [q(run - 6) for q in p], [q(run - 7) for q in p]
            self.assertEqual((w[4], w[5]), (now[0], now[0] & ~was[0]))         # 0x060CF58C, 58E: player 1 as pressed
            self.assertEqual((w[10], w[11]), (now[1], now[1] & ~was[1]))       # 0x060CF598, 59A: player 2, the bird's test


if __name__ == "__main__":
    unittest.main()
