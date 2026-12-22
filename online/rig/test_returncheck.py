#!/usr/bin/env python3
"""returncheck.py's verdicts, and its failing cases in Beetle: Burning Rangers loads over the stub's home (its CD buffer)
and Street Fighter Alpha works in it all through play (its second CPU too), so their release hooks pass only because
LS_GUARD_PREP puts the stub back at the leave; the same hooks without it fail.

  python3 -m unittest test_returncheck                                    # the verdicts
  RIG=<kit> RC_BR=PLAIN.cue:BUILD RC_BR_NOPREP=PLAIN.cue:BUILD RC_SFA=PLAIN.cue:BUILD RC_SFA_NOPREP=PLAIN.cue:BUILD \
      python3 -m unittest -v test_returncheck

RC_BR_NOPREP, RC_SFA_NOPREP: a copy of the game's patches/ directory whose LS_GUARD_PREP() is (void)0, built, and its
--plain disc. RC_BOMB=STOCK.cue:build-harness/hook.bin: Saturn Bomberman on its own harness (it has no --plain disc)."""
import copy
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import returncheck as rc  # noqa: E402

WRITER = dict(cpu=0, pc="DA000000", pr="25818000", run=-1, field=900, n=3, lo="06002800", hi="06002D47")
GOOD = {"run": 151, "home": dict(planted=True, mark="STUB", sum="FFFFFFA5", intact=True, guard_ok=True, cell_ok=True,
                                 first_break=None, broken_fields=0, left_run=151, left_field=1621, after=30,
                                 after_broken=0, writers=[])}


def but(**kw):
    d = copy.deepcopy(GOOD)
    d["home"].update(kw)
    return d


class Judge(unittest.TestCase):
    def test_a_sealed_leave_passes(self):
        ok, line = rc.judge(GOOD)
        self.assertTrue(ok, line)

    def test_a_home_put_back_at_the_leave_passes_and_names_the_writer(self):
        ok, line = rc.judge(but(first_break=dict(run=-1, field=900), broken_fields=700, writers=[WRITER]))
        self.assertTrue(ok, line)
        self.assertIn("DA000000", line)

    def test_a_broken_seal_fails_and_names_the_writer(self):
        ok, line = rc.judge(but(mark="SRES", sum="16E124FC", intact=False, first_break=dict(run=-1, field=900),
                                writers=[WRITER]))
        self.assertFalse(ok)
        self.assertIn("16E124FC", line)
        self.assertIn("DA000000", line)

    def test_a_home_broken_again_after_the_guard_fails(self):
        ok, line = rc.judge(but(after_broken=2, first_break=dict(run=-1, field=900), writers=[WRITER]))
        self.assertFalse(ok)
        self.assertIn("2 of the 30 fields after", line)
        self.assertIn("DA000000", line)

    def test_the_writers_named_are_the_four_that_wrote_last(self):
        boot = [dict(WRITER, pc="0000%04X" % k, last=900) for k in range(5)]        # the boot's, before the session
        play = [dict(WRITER, pc="0601%04X" % k, field=2000 + k, last=5000 + k) for k in range(4)]
        ok, line = rc.judge(but(first_break=dict(run=-1, field=900), writers=boot + play))
        self.assertTrue(ok, line)
        for w in play:
            self.assertIn(w["pc"], line)
        for w in boot:
            self.assertNotIn(w["pc"] + " ", line)

    def test_a_run_stopped_at_the_guard_fails(self):
        self.assertFalse(rc.judge(but(after=0))[0])

    def test_a_guard_never_entered_fails_even_with_the_home_whole(self):
        self.assertFalse(rc.judge(but(mark=None, left_run=None, left_field=None))[0])

    def test_a_stub_never_planted_fails(self):
        self.assertFalse(rc.judge(but(planted=False))[0])

    def test_no_report_fails(self):
        self.assertFalse(rc.judge({})[0])
        self.assertFalse(rc.judge({"run": 5})[0])


class InBeetle(unittest.TestCase):
    GAME, RUNS = None, None

    def check(self, var):
        if not os.environ.get(var) or not os.environ.get("RIG"):
            self.skipTest("NOT RUN: set RIG and %s=PLAIN.cue:BUILD" % var)
        cue, bdir = os.environ[var].rsplit(":", 1)
        out = os.path.join(os.environ.get("RC_OUT", "/tmp"), var.lower())
        r = subprocess.run([sys.executable, str(HERE / "returncheck.py"), self.GAME, cue, out, "--bdir", bdir, "--runs",
                            self.RUNS], capture_output=True, text=True)
        print(r.stdout[-600:], file=sys.stderr)
        return r


class BurningRangers(InBeetle):
    GAME, RUNS = "br", "760"

    def test_the_release_hook_passes(self):
        r = self.check("RC_BR")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("put back at the leave", r.stdout)      # the game did break it: the case is not vacuous

    def test_without_guard_prep_it_fails(self):
        r = self.check("RC_BR_NOPREP")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("plain reset, the call lost", r.stdout)


class StreetFighterAlpha(InBeetle):
    """The leave is in a versus match (run 2,400 of the rig's script), the second CPU's unpacker at work."""
    GAME, RUNS = "sfa", "2460"

    def test_the_release_hook_passes(self):
        r = self.check("RC_SFA")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("put back at the leave", r.stdout)
        self.assertIn("06011734", r.stdout)                   # the second CPU's unpacker did write it in play

    def test_without_guard_prep_it_fails(self):
        r = self.check("RC_SFA_NOPREP")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("plain reset, the call lost", r.stdout)


class SaturnBomberman(unittest.TestCase):
    """No --plain disc: patches/bomberman/homecheck.py, on that game's own harness (the stock disc, its HARNESS=1 hook)."""

    def test_the_home_is_whole_at_a_leave_in_a_battle(self):
        if not os.environ.get("RC_BOMB") or not os.environ.get("RIG"):
            self.skipTest("NOT RUN: set RIG and RC_BOMB=STOCK.cue:build-harness/hook.bin")
        cue, hook = os.environ["RC_BOMB"].rsplit(":", 1)
        out = os.path.join(os.environ.get("RC_OUT", "/tmp"), "rc_bomb")
        r = subprocess.run([sys.executable, str(HERE.parent / "patches" / "bomberman" / "homecheck.py"), cue, out,
                            "--hook", hook], capture_output=True, text=True)
        print(r.stdout[-300:], file=sys.stderr)
        self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
        self.assertIn("sealed, and whole 30 fields after", r.stdout)


if __name__ == "__main__":
    unittest.main()
