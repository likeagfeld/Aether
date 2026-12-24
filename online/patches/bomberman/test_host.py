#!/usr/bin/env python3
"""hook.c on the host (host_test.c): a movie's lost bundle is asked for, no press is lost while it is, a dead UART.

  /usr/bin/python3 -m unittest -v test_host          (from patches/bomberman; needs a host cc)
"""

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
int g_getper(per_rec **, unsigned char **);
void g_step(void);
int g_busy(void);
void g_sleep(int);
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
    subprocess.run([os.environ.get("CC", "cc"), "-O1", "-w", "-o", EXE, os.path.join(d, "host_test.c")], check=True)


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
        if w[0] == "C":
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


if __name__ == "__main__":
    unittest.main()
