#!/usr/bin/env python3
"""hook.c on the host (host_test.c): a movie's lost bundle is asked for, no press is lost while it is, a dead UART; two
consoles through the helper's relay give up and answer the drive's questions at the same step.

  /usr/bin/python3 -m unittest -v test_host          (from patches/bomberman; needs a host cc)
"""

import collections
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "helper"))
import sbhelper as sb  # noqa: E402

A, START = 0x04, 0x08
# hook.c's own includes, in its copy's folder: the shared header with the game's words as host_test.c's variables
LSNET = """#undef RNG
#undef BATTLE_STEP
#undef BATTLE_CLK
#undef STM_STATE
extern unsigned long g_ticks, g_last, g_vbin, g_rng[56], g_lits[8];
extern unsigned short g_logical[12], g_edges, g_clk[2];
extern unsigned char g_tasks[18 * 88], g_stm;
extern unsigned short g_due;
#undef SCROLL_DUE
#undef SCU_IST
#define SCROLL_DUE g_due
#define SCU_IST g_ist
#define RNG g_rng
#define BATTLE_STEP g_clk[0]
#define BATTLE_CLK g_clk[1]
#define STM_STATE g_stm
#include "%s"
"""
SITES = """#undef SBL_GETPER
#undef GAME_STEP
#undef LOGICAL
#undef TICKS
#undef LAST_TICK
#undef TASKS
#undef VBIN
#undef STREAM_BUSY
#undef SLEEP
#undef STM_HANDLE
#undef STM_SERVER
#undef STM_STATUS
#undef STM_FINISH
#undef CD_STATUS
#undef RAM
int g_getper(per_rec **, unsigned char **);
void g_step(void);
int g_busy(void);
void g_sleep(int);
int g_status(unsigned long);
void g_server(unsigned long);
void g_finish(void);
void g_cdstat(unsigned char *);
volatile unsigned int *g_ram(unsigned long);
#define RAM g_ram
#define STM_HANDLE 0
#define STM_SERVER g_server
#define STM_STATUS g_status
#define STM_FINISH g_finish
#define CD_STATUS g_cdstat
#define SBL_GETPER g_getper
#define GAME_STEP g_step
#define LOGICAL g_logical
#define TICKS g_ticks
#define LAST_TICK g_last
#define TASKS g_tasks
#define VBIN g_vbin
#define STREAM_BUSY g_busy
#define SLEEP g_sleep
struct bomb_patch { unsigned long addr, retail, ours; unsigned char width; };
#define BOMB_N(t) (sizeof(t) / sizeof((t)[0]))
static const struct bomb_patch bomb_boot[1], bomb_session[1];
"""
CDBOOT = "int cdb_read(unsigned long, unsigned long, volatile unsigned long *);\n" \
         "unsigned long cdb_crc32(const volatile unsigned char *, unsigned long);\n"
EXE = None


def setUpModule():
    global EXE
    d = tempfile.mkdtemp(prefix="bomb-host-")
    (Path(d) / "hook.c").write_text((HERE / "hook.c").read_text().split("/* ------------------------------------------------------------- boot")[0])
    (Path(d) / "host_test.c").write_text((HERE / "host_test.c").read_text())
    (Path(d) / "lsnet.h").write_text(LSNET % (HERE.parent / "common" / "lsnet.h").as_posix())
    (Path(d) / "bomb_sites.h").write_text(SITES)
    EXE = os.path.join(d, "t")
    subprocess.run([os.environ.get("CC", "cc"), "-O1", "-w", "-Dsection(x)=unused", "-o", EXE, os.path.join(d, "host_test.c")], check=True)


V2 = "down " + (sb.ls_span(0, 0) + sb.ls_rate(0, sb.LS_UPK)).hex()       # a helper of now: unchanged pads skip runs


def bundles(lo, hi):
    """Runs LO to HI - 1 down, every pad 0, by the helper's own packer."""
    return "down " + b"".join(sb.ls_down(r, bytes(2), bytes(2)) for r in range(lo, hi)).hex()


def play(*cmds):
    """[(run after the field, ticks, [(frame, pad, info)], reset)] by field."""
    out = subprocess.run([EXE], input="\n".join(cmds) + "\n", capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout[-300:]
    rows, up = [], sb.LsUpParser()
    for ln in out.stdout.splitlines():
        w = ln.split()
        if w[0] != "F":
            continue
        rows.append((int(w[2]), int(w[3]), [(f, p, i) for f, p, i, _ in up.feed(b"" if w[4] == "-" else bytes.fromhex(w[4]))],
                     len(w) > 5))
    return rows


def scroll(*cmds):
    """(copies made in a picture, copies made in the vblank, the request left) at each "scroll"."""
    out = subprocess.run([EXE], input="\n".join(cmds) + "\n", capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout[-300:]
    return [tuple(int(x) for x in ln.split()[1:]) for ln in out.stdout.splitlines() if ln[0] == "C"]


def sent(rows):
    return [(k, f, p, i) for k, r in enumerate(rows) for f, p, i in r[2]]


class Movie(unittest.TestCase):
    """The movie player runs on its own task: a run whose bundle is late must not wait in it, and must be asked for."""

    def test_a_lost_bundle_is_asked_for_at_once_and_every_half_second_and_no_tick_counts(self):
        rows = play(V2, bundles(0, 3), "movie 1", "f 3", "f 70", bundles(3, 4), "f 1")
        self.assertEqual([r[0] for r in rows], [1, 2, 3] + [3] * 70 + [4])
        self.assertEqual({r[1] for r in rows[3:73]}, {3})
        stalls = [k for k, f, p, i in sent(rows) if i & sb.LS_STALL]
        self.assertEqual(stalls, [3, 33, 63])
        self.assertEqual({f for k, f, p, i in sent(rows) if i & sb.LS_STALL}, {3})

    def test_the_bundle_ends_the_ask_with_one_packet_however_late_the_step(self):
        """A movie's input task steps every other field or later: the fields between are not asks."""
        rows = play(V2, bundles(0, 3), "movie 1", "f 3", "every 8", "f 5", bundles(3, 4), "f 6")
        last = [(k, f, i) for k, f, p, i in sent(rows) if k >= 8 and not i & sb.LS_VALID]
        self.assertEqual(last, [(8, 3, sb.LS_CAP_PARTS)])

    def test_a_press_while_a_run_is_held_goes_up_with_the_next_run(self):
        rows = play(V2, bundles(0, 3), "movie 1", "f 5", "pad %02x" % START, "f 4", "pad 0", "f 4", bundles(3, 6), "f 3")
        pads = {}
        for _, f, p, _ in sent(rows):
            pads.setdefault(f, set()).add(p)
        self.assertEqual((pads[3], pads[4], pads[5]), ({0}, {START}, {0}))     # run 3's went up with its STALL

    def test_a_press_in_the_field_the_hold_starts_in_goes_up_with_its_stall(self):
        rows = play(V2, bundles(0, 3), "movie 1", "f 3", "pad %02x" % START, "f 1")
        self.assertEqual([(f, p) for _, f, p, i in sent(rows) if i & sb.LS_STALL], [(3, START)])

    def test_a_movie_that_ends_while_its_run_is_held_keeps_that_runs_pad(self):
        rows = play(V2, bundles(0, 3), "movie 1", "f 4", "pad %02x" % START, "f 2", "movie 0", bundles(3, 5), "f 2")
        pads = {}
        for _, f, p, _ in sent(rows):
            pads.setdefault(f, set()).add(p)
        self.assertEqual((pads[3], pads[4]), ({0}, {START}))

    def test_nothing_is_asked_while_the_bundles_come(self):
        rows = play(V2, bundles(0, 12), "movie 1", "f 12")
        self.assertEqual([i for _, _, _, i in sent(rows) if not i & sb.LS_VALID], [])
        self.assertEqual(rows[-1][0], 12)


class Play(unittest.TestCase):
    def test_a_press_goes_up_with_its_run_and_ends(self):
        """A button down as a run steps is held into the next one (as before): up again from the run after."""
        rows = play(V2, bundles(0, 8), "f 2", "pad %02x" % A, "f 1", "pad 0", "f 5")
        pads = dict((f, p) for _, f, p, _ in sent(rows) if f > 1)
        self.assertEqual((pads[2], pads.get(3, A), pads[4]), (A, A, 0))

    def test_a_press_in_the_field_the_pad_read_waits_in_goes_up_with_that_run(self):
        rows = play(V2, bundles(0, 2), "f 2", "pad %02x" % A, bundles(2, 3).replace("down", "late"), "f 1", "pad 0", bundles(3, 5), "f 2")
        self.assertEqual({p for _, f, p, _ in sent(rows) if f == 2}, {A})
        self.assertEqual(rows[-1][0], 5)

    def test_a_uart_that_answers_ff_is_a_lost_call_not_a_hang(self):
        for movie in ("movie 0", "movie 1"):
            with self.subTest(movie):
                rows = play(V2, bundles(0, 2), "f 2", movie, "lsr FF", "f 3", "movie 0", "f 1")
                self.assertTrue(rows[-1][3] or any(r[3] for r in rows))


class Scroll(unittest.TestCase):
    """The game's vblank-in copies its scroll to VDP2; in a picture that write moves the ground (NOTES.md)."""

    LATE = bundles(2, 3).replace("down", "late")

    def test_a_wait_into_the_next_picture_copies_no_scroll_there_and_the_next_vblank_does(self):
        self.assertEqual(scroll(V2, bundles(0, 2), "f 2", "past 1", self.LATE, "due 1", "f 1", "scroll"), [(0, 1, 0)])

    def test_the_steps_wait_does_the_same(self):
        got = scroll(V2, bundles(0, 2), "f 2", "past 1", self.LATE, "due 2", "step", "scroll", bundles(3, 4), "f 1", "scroll")
        self.assertEqual(got, [(0, 0, 0), (0, 1, 0)])

    def test_the_bigger_of_the_held_and_a_newer_request_is_copied_once(self):
        """2 also sends characters. Neither the game's newer request nor the held one is lost, and none comes back."""
        for held, asked in ((1, 2), (2, 1), (1, 1), (2, 0)):
            with self.subTest(held=held, asked=asked):
                got = scroll(V2, bundles(0, 2), "f 2", "past 1", self.LATE, "due %d" % held, "step", "due %d" % asked,
                             bundles(3, 6), "f 1", "value", "f 2", "scroll")
                self.assertEqual(got, [(2 if 2 in (held, asked) else 1,), (0, 1, 0)])

    def test_a_wait_that_ends_in_its_own_field_copies_as_ever(self):
        self.assertEqual(scroll(V2, bundles(0, 2), "f 2", self.LATE, "due 1", "f 1", "scroll"), [(0, 1, 0)])

    def test_no_copy_is_made_up(self):
        got = scroll(V2, bundles(0, 2), "f 2", "past 1", self.LATE, "f 1", "scroll", bundles(3, 5), "f 2", "scroll")
        self.assertEqual(got, [(0, 0, 0), (0, 0, 0)])


class Console:
    """One console's hook, a field at a time, and its helper's end of the call."""

    def __init__(self, src, delay):
        self.p = subprocess.Popen([EXE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.src, self.delay, self.run, self.events, self.pads = src, delay, 0, [], {}
        self.feed = sb.LsFeed(src, 2, delay, clock=lambda: 0.0)
        self.say("down " + (sb.ls_span(0, 0) + sb.ls_rate(0, 1)).hex())

    def say(self, *cmds):
        self.p.stdin.write("".join(c + "\n" for c in cmds))

    def field(self, cmds):
        """[(frame, pad)] its helper has from this field."""
        self.say(*cmds, "f 1")
        self.p.stdin.flush()
        while True:
            w = self.p.stdout.readline().split()
            assert w and w[0] != "HUNG", "the console hangs at run %d" % self.run
            if w[0] == "F":
                break
            self.events.append((w[0], *map(int, w[1:])))
        self.run = int(w[2])
        got = self.feed.feed(b"" if w[4] == "-" else bytes.fromhex(w[4]))
        self.pads.update((f - self.delay, p) for f, p in got)
        return got


SYNC = sb.LS_SYNC[1]


def room(runs, script, watch=0, delay=8):
    """Consoles in one session through the helper's own relay (seats 1 and 2, then watchers). script: {run: commands for
    every console, or one list of them per console}, given before that run's field. Returns the consoles."""
    cs = [Console(k, delay) for k in range(2 + watch)]
    relay = sb.LsRelay(2, delay, clock=lambda: 0.0, sources=len(cs))
    relay.consoles, relay.lined_up = set(range(len(cs))), True
    script, sent, prev = collections.defaultdict(list, script), 0, bytes(2)
    try:
        for _ in range(runs):
            for f in relay.emit():
                b = bytes(relay.bundles[f])
                for c in cs:
                    c.say("down " + sb.ls_down(f, prev, b).hex())
                sent, prev = f + 1, b
            for c in cs:
                if c.run < sent:
                    s = script[c.run]
                    for f, pad in c.field(s[c.src] if s and isinstance(s[0], list) else s):
                        relay.put(c.src, f, pad)
    finally:
        for c in cs:
            c.p.stdin.close()
            c.p.stdout.close()
            c.p.wait()
    assert {c.run for c in cs} == {runs}, [c.run for c in cs]
    return cs


class Ask(unittest.TestCase):
    """The game asks its own drive once a step whether a stream or a track is over: every console goes on at one step."""

    def same(self, cs):
        self.assertEqual([c.events for c in cs[1:]], [cs[0].events] * (len(cs) - 1))
        return cs[0].events

    def test_a_much_slower_drive_ends_the_question_at_the_same_step_on_both(self):
        for kind in ("ask 1", "ask 2"):
            with self.subTest(kind):
                cs = room(460, {20: ["busy 1", kind], 60: [["pad 80"], ["pad 40"]], 100: [["busy 0"], []],
                                400: [[], ["busy 0"]]})
                self.assertEqual(self.same(cs), [("A", 401 + 8 + 1)])
                for c, over in zip(cs, (100, 400)):         # its own buttons until its own drive is done, then ready
                    self.assertEqual({c.pads[r] for r in range(62, over + 1)}, {0x80 >> c.src})
                    self.assertEqual({c.pads[r] for r in range(over + 1, 409)}, {SYNC})
                    self.assertEqual({c.pads[r] for r in range(412, 460)}, {0x80 >> c.src})

    def test_a_drive_done_at_the_first_question_does_not_answer_it_alone(self):
        cs = room(200, {80: [["busy 0", "ask 1"], ["busy 1", "ask 1"]], 120: [[], ["busy 0"]]})
        self.assertEqual(self.same(cs), [("A", 130)])

    def test_two_who_ask_in_one_step_get_one_answer_and_the_next_question_is_a_new_one(self):
        cs = room(420, {20: ["busy 1", "ask 3"], 100: [["busy 0"], []], 150: [[], ["busy 0"]], 160: ["busy 1", "ask 3"],
                        200: [["busy 0"], []], 300: [[], ["busy 0"]]})
        self.assertEqual(self.same(cs), [("A", 160), ("A", 310)])

    def test_a_question_given_up_leaves_nothing_to_the_next_streams_wait(self):
        """Both said ready, their pads are still on the way, the players die: the load's stream is waited for."""
        cs = room(420, {20: ["busy 1", "ask 1"], 100: [["busy 0"], []], 150: [[], ["busy 0"]], 153: ["ask 0"],
                        154: ["busy 1", "stream"], 200: [["busy 0"], []], 300: [[], ["busy 0"]]})
        self.assertEqual(self.same(cs), [("L", 310)])

    def test_a_streams_wait_in_the_step_the_question_was_last_put(self):
        """No step between them: the wait itself gives the question up, one console ready and the other not."""
        for at in range(151, 168):
            with self.subTest(at):
                cs = room(420, {20: ["busy 1", "ask 1"], 100: [["busy 0"], []], 150: [[], ["busy 0"]],
                                at: ["ask 0", "busy 1", "stream"], 200: [["busy 0"], []], 300: [[], ["busy 0"]]})
                self.assertEqual([e for e in self.same(cs) if e[0] != "A"], [("L", 310)])

    def test_a_pause_gives_it_up_and_it_is_put_again(self):
        """At every step around the release: the answer counts only if the question is there to take it."""
        for at in range(151, 168):
            with self.subTest(at):
                cs = room(420, {20: ["busy 1", "ask 1"], 100: [["busy 0"], []], 150: [[], ["busy 0"]],
                                at: ["ask 0"], at + 4: ["busy 1", "ask 1"], 200: [["busy 0"], []], 300: [[], ["busy 0"]]})
                self.assertEqual(self.same(cs)[-1], ("A", 310))
                self.assertEqual(len(cs[0].events), 1 + (at >= 160))

    def test_the_buttons_are_back_as_soon_as_it_is_given_up(self):
        cs = room(200, {20: ["busy 1", "ask 1", "pad 08"], 100: [["busy 0"], []], 120: ["ask 0"]})
        self.assertEqual((cs[0].pads[119], cs[0].pads[122], cs[1].pads[119]), (SYNC, 0x08, 0x08))

    def test_a_question_right_after_a_wait_does_not_take_that_waits_pads(self):
        cs = room(420, {20: ["busy 1", "stream"], 100: ["busy 0"], 112: ["busy 1", "ask 1"], 200: [["busy 0"], []],
                        300: [[], ["busy 0"]]})
        self.assertEqual(self.same(cs), [("L", 110), ("A", 310)])

    def test_a_question_put_while_another_task_waits_for_a_stream_waits_too(self):
        cs = room(420, {20: ["busy 1", "ask 1"], 60: ["stream"], 100: [["busy 0"], []], 150: [[], ["busy 0"]]})
        got = self.same(cs)
        self.assertEqual([k for k, _ in got], ["L", "A"])
        self.assertEqual(got[0], ("L", 160))
        self.assertEqual(got[1], ("A", 160 + 64 + 1))

    def test_waits_in_a_row_are_as_quick_as_ever(self):
        cs = room(200, {20: ["busy 1", "stream 3"], 100: ["busy 0"]})
        self.assertEqual(self.same(cs), [("L", 110), ("L", 111), ("L", 112)])

    def test_a_watching_console_is_waited_for(self):
        cs = room(400, {20: ["busy 1", "ask 1"], 100: [["busy 0"], ["busy 0"], []], 300: [[], [], ["busy 0"]]}, watch=1)
        self.assertEqual(self.same(cs), [("A", 310)])

    def events(self, *cmds):
        out = subprocess.run([EXE], input="\n".join(cmds) + "\n", capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stdout[-300:])
        return [(w[0], *map(int, w[1:])) for w in map(str.split, out.stdout.splitlines()) if w[0] in "ALHMZ"]

    def test_a_console_released_early_goes_on_with_the_others_and_is_not_held(self):
        """Bundles that call every seat ready although this console's stream plays on: a stream's wait holds the step
        until it is done, a question answers and lets it play out."""
        start = [V2] + [x for r in range(0, 100, 10) for x in (bundles(r, r + 10), "f 10")][:-1]
        ready = ["f 10", "down " + sb.ls_down(100, bytes(2), bytes([SYNC] * 2)).hex(), "f 1"]
        self.assertEqual(self.events(*start, "busy 1", "ask 1", *ready), [("A", 101)])
        self.assertEqual(self.events(*start, "busy 1", "stream", *ready), [("H", 100), ("L", 101)])

    def test_a_movies_leftovers_are_cleared_once_every_console_is_past_it(self):
        """What the player wrote last included; the random numbers, the menus' state behind the ring and the rest are not."""
        cs = room(200, {20: ["busy 1", "play"], 60: [["busy 0"], []], 100: [[], ["busy 0"]]})
        got = self.same(cs)
        self.assertEqual(got, [("M", 110), ("Z", 0x002F0000, 0x002F3190), ("Z", 0x060C341C, 0x060E8C9C)])
        zero = lambda a: any(lo <= a < hi for _, lo, hi in got[1:])
        self.assertTrue(zero(0x060D5F30) and zero(0x060D7E2F))                  # the object table and what follows it
        for a in (0x060BF4F4, 0x060BF4F4 + 223, 0x060BF690, 0x060EC478, 0x060EC748, 0x002F31A0):
            self.assertFalse(zero(a), hex(a))       # random numbers, the scene's stack, two menus' state, the CD streams'

    def test_with_no_session_a_movies_leftovers_stay(self):
        self.assertEqual(self.events("offline", "play"), [("M", 0)])

    def test_with_no_session_the_answer_is_the_drives(self):
        for kind in ("ask 1", "ask 2"):
            self.assertEqual(self.events("offline", "busy 1", kind, "f 5"), [])
            self.assertEqual(self.events("offline", "busy 0", kind, "f 1"), [("A", 0)])


if __name__ == "__main__":
    unittest.main()
