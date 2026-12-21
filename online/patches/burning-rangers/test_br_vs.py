"""Burning Rangers' online Versus (br_vs.h) through host_vs.c (the user, 2026-12-16): hits are counted; the first player
to land 3 hits wins; the winner is declared on screen for 3 s on both consoles, then both go to the game's MODE SELECT
(once, at the same step), staying in the session. Both reaching 3 on the same step goes on to the next hit, so there is
always one winner. MODE SELECT's VS MODE row: in MAIL's place when MAIL is closed, else after the last open row."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CC = shutil.which(os.environ.get("CC", "cc"))
PLAYING, SHOWING, MENU, LEFT = "-2", "-1", "2", "3"


def build(rate=20):
    exe = Path(tempfile.mkdtemp()) / "host_vs"
    subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DBR_STEPS_PER_S=%d" % rate, "-I", str(HERE),
                    "-o", str(exe), str(HERE / "host_vs.c")], check=True)
    return exe


def run(exe, lines):
    out = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True).stdout
    return out.split("\n")[:len(lines)]


@unittest.skipUnless(CC, "no host cc")
class Versus(unittest.TestCase):
    def test_a_hit_on_seat_1_counts_for_seat_0_and_the_match_goes_on(self):
        out = run(build(), ["new", "step 0 1", "state"])
        self.assertEqual(out[1:], [PLAYING, "1 0 -1"])

    def test_the_third_hit_wins_and_names_the_winner(self):
        out = run(build(), ["new", "step 1 0", "step 1 0", "step 0 0", "step 1 0", "state"])
        self.assertEqual(out[1:4], [PLAYING, PLAYING, PLAYING])
        self.assertEqual(out[4], SHOWING)                       # the third hit: over, the winner shown
        self.assertEqual(out[5], "0 3 1")                       # seat 1 landed all three

    def test_two_hits_each_is_no_winner(self):
        out = run(build(), ["new", "step 1 1", "step 1 1", "state"])
        self.assertEqual(out[-1], "2 2 -1")

    def test_the_winner_is_shown_for_three_seconds_then_both_go_to_mode_select(self):
        for rate in (20, 30):
            out = run(build(rate), ["new"] + ["step 0 1"] * 3 + ["step 0 0"] * (3 * rate))
            self.assertEqual(out[3], SHOWING, rate)
            self.assertEqual(set(out[4:3 + 3 * rate]), {SHOWING}, rate)   # 3 s of the winner on screen
            self.assertEqual(out[3 + 3 * rate], MENU, rate)

    def test_mode_select_is_asked_for_once(self):
        # the scene change is the game's (a fade, then the load): every later step of the match asks nothing more
        out = run(build(), ["new"] + ["step 0 1"] * 3 + ["step 0 0"] * 60 + ["step 1 0"] * 5 + ["step 0 0"] * 40)
        self.assertEqual(out[63], MENU)
        self.assertEqual(set(out[64:]), {LEFT})
        self.assertEqual(out.count(MENU), 1)

    def test_a_new_match_after_mode_select_plays_again(self):
        out = run(build(), ["new"] + ["step 0 1"] * 3 + ["step 0 0"] * 61 + ["new", "step 1 0", "state"])
        self.assertEqual(out[-2:], [PLAYING, "0 1 -1"])

    def test_vs_mode_takes_mails_row_when_mail_is_closed(self):
        # MODE SELECT's init caps the cursor at 1 (MAIL closed), 2 (MAIL open) or 3 (SUB-GAME open); VS MODE is the
        # row after the last open one, so a closed MAIL is never a row the cursor stops on
        self.assertEqual(run(build(), ["row 1", "row 2", "row 3"]), ["2", "3", "4"])

    def test_no_vs_mode_row_on_a_menu_the_hook_does_not_know(self):
        self.assertEqual(run(build(), ["row 0", "row 4", "row 255"]), ["-1", "-1", "-1"])

    def test_hits_after_the_match_is_won_change_nothing(self):
        out = run(build(), ["new"] + ["step 0 1"] * 3 + ["step 1 0"] * 5 + ["state"])
        self.assertEqual(out[-1], "3 0 0")

    def test_both_reaching_three_on_one_step_goes_to_the_next_hit(self):
        out = run(build(), ["new", "step 1 1", "step 1 1", "step 1 1", "state", "step 0 0", "step 1 0", "state"])
        self.assertEqual(out[3], PLAYING)                       # 3-3 on one step: no winner yet
        self.assertEqual(out[4], "3 3 -1")
        self.assertEqual(out[6], SHOWING)                       # the next hit decides
        self.assertEqual(out[7], "3 4 1")

    def test_a_new_match_starts_from_nothing(self):
        out = run(build(), ["new"] + ["step 0 1"] * 3 + ["new", "state"])
        self.assertEqual(out[-1], "0 0 -1")

    def test_the_arena_camera_stays_inside_the_map_and_above_the_floor(self):
        # the arena: 16 x 12 x 16 cells of 64 units from x 0x1000, y/z 0x7000 down (the cell query 0x0603D43E)
        box = "box %d %d %d 16 12 16"
        out = run(build(), [box % (0x101B0000, 0x700B0000, 0x6EA50000),   # under the floor at the map's edge (ac0)
                            box % (0x12E40000, 0x6F630000, 0x6DBA0000),   # well inside: untouched
                            box % (0x15D50000, 0x6C000000, 0x6B000000),   # past the far x, the top, the far z
                            box % (0x0F000000, 0x6FC00000, 0x70400000)])  # past the near x and z; y at the limit
        self.assertEqual(out[0], "%d %d %d" % (0x10400000, 0x6FC00000, 0x6EA50000))
        self.assertEqual(out[1], "%d %d %d" % (0x12E40000, 0x6F630000, 0x6DBA0000))
        self.assertEqual(out[2], "%d %d %d" % (0x13C00000, 0x6D400000, 0x6C400000))
        self.assertEqual(out[3], "%d %d %d" % (0x10400000, 0x6FC00000, 0x6FC00000))

    def test_the_box_follows_the_maps_own_size(self):
        out = run(build(), ["box %d %d %d 8 4 3" % (0x13000000, 0x6E000000, 0x6E000000)])
        self.assertEqual(out[0], "%d %d %d" % (0x11C00000, 0x6F400000, 0x6F800000))

    def test_a_build_without_the_game_rate_does_not_compile(self):
        exe = Path(tempfile.mkdtemp()) / "x"
        r = subprocess.run([CC, "-std=c99", "-I", str(HERE), "-o", str(exe), str(HERE / "host_vs.c")],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("BR_STEPS_PER_S", r.stderr)


if __name__ == "__main__":
    unittest.main()
