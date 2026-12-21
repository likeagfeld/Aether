"""Burning Rangers' team rules (br_logic.h) through host_test.c, built at two game rates: a seat that goes down comes
back at its partner after 3 s for 10 crystals, never below 0; a down the pool cannot pay (0 crystals) and both down
at once are game over; one team pool and rescue
count, with each seat's part kept for the results (the user, 2026-12-16)."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CC = shutil.which(os.environ.get("CC", "cc"))


def build(rate):
    exe = Path(tempfile.mkdtemp()) / "host_test"
    subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DBR_STEPS_PER_S=%d" % rate, "-I", str(HERE),
                    "-o", str(exe), str(HERE / "host_test.c")], check=True)
    return exe


def run(exe, lines):
    out = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True).stdout
    return out.split("\n")[:len(lines)]


@unittest.skipUnless(CC, "no host cc")
class Team(unittest.TestCase):
    def test_a_downed_seat_respawns_after_three_seconds_for_ten_crystals(self):
        for rate in (20, 30, 60):
            exe = build(rate)
            n = 3 * rate
            out = run(exe, ["new 50"] + ["step 0 1"] * n + ["state"])
            self.assertEqual(out[1:n], ["0"] * (n - 1), rate)          # waits: no respawn before 3 s
            self.assertEqual(out[n], "2", rate)                         # seat 1 respawns on the 3 s step
            self.assertEqual(out[n + 1].split()[0], "40", rate)         # the penalty, once

    def test_the_penalty_never_takes_the_pool_below_zero(self):
        exe = build(30)
        out = run(exe, ["new 4"] + ["step 1 0"] * 90 + ["state"])
        self.assertEqual(out[90], "1")
        self.assertEqual(out[-1].split()[0], "0")

    def test_getting_up_before_the_timer_resets_it(self):
        exe = build(30)
        out = run(exe, ["new 50"] + ["step 1 0"] * 60 + ["step 0 0"] + ["step 1 0"] * 89 + ["state"])
        self.assertEqual(set(out[1:-1]), {"0"})                         # 60 + 89 down steps, never 90 in a row
        self.assertEqual(out[-1].split()[0], "50")

    def test_both_down_at_once_is_game_over_and_not_a_respawn(self):
        exe = build(30)
        out = run(exe, ["new 50"] + ["step 1 0"] * 10 + ["step 1 1", "state"])
        self.assertEqual(out[11], "-1")
        self.assertEqual(out[12].split()[0], "50")                      # no penalty on game over

    def test_both_down_on_the_first_step_is_game_over(self):
        exe = build(30)
        self.assertEqual(run(exe, ["new 50", "step 1 1"])[1], "-1")

    def test_a_seat_down_with_no_crystals_to_pay_ends_the_run(self):
        # the user, 2026-12-18: a down the pool cannot pay (0 crystals) is the game's own game over, as a hit with no
        # crystals is offline; with crystals it waits for the respawn; a partner already down ends it whatever the pool
        exe = build(30)
        out = run(exe, ["new 0", "down 0", "new 1", "down 0", "new 50", "down 0", "down 1", "new 0", "down 1"])
        self.assertEqual(out, ["ok", "1", "ok", "0", "ok", "0", "1", "ok", "1"])

    def test_one_pool_and_rescue_count_with_each_seats_part(self):
        exe = build(30)
        out = run(exe, ["new 0", "collect 0 7", "collect 1 5", "rescue 1", "rescue 1", "rescue 0", "state"])
        self.assertEqual(out[-1], "12 3 7 5 1 2")

    def test_the_pool_and_counts_saturate_instead_of_wrapping(self):
        exe = build(30)
        out = run(exe, ["new 65530", "collect 0 100", "state"])
        self.assertEqual(out[-1].split()[:3], ["65535", "0", "100"])

    def test_each_console_views_its_own_seat(self):
        exe = build(30)
        self.assertEqual(run(exe, ["view 0", "view 1"]), ["0", "1"])

    def test_a_build_without_the_game_rate_does_not_compile(self):
        exe = Path(tempfile.mkdtemp()) / "x"
        r = subprocess.run([CC, "-std=c99", "-I", str(HERE), "-o", str(exe), str(HERE / "host_test.c")],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("BR_STEPS_PER_S", r.stderr)


if __name__ == "__main__":
    unittest.main()
