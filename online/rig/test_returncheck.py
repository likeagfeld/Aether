#!/usr/bin/env python3
"""returncheck.py's verdicts, and its failing case in Beetle: Burning Rangers loads over the stub's home (its CD buffer),
so its release hook passes only because LS_GUARD_PREP puts the stub back at the leave; the same hook without it fails.

  python3 -m unittest test_returncheck                                    # the verdicts
  RIG=<kit> RC_BR=PLAIN.cue:BUILD RC_BR_NOPREP=PLAIN.cue:BUILD python3 -m unittest -v test_returncheck

RC_BR_NOPREP: a copy of patches/burning-rangers whose LS_GUARD_PREP() is (void)0, built, and its --plain disc."""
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
                                 first_break=None, broken_fields=0, left_run=151, left_field=1621, writers=[])}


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

    def test_a_guard_never_entered_fails_even_with_the_home_whole(self):
        self.assertFalse(rc.judge(but(mark=None, left_run=None, left_field=None))[0])

    def test_a_stub_never_planted_fails(self):
        self.assertFalse(rc.judge(but(planted=False))[0])

    def test_no_report_fails(self):
        self.assertFalse(rc.judge({})[0])
        self.assertFalse(rc.judge({"run": 5})[0])


class BurningRangers(unittest.TestCase):
    def check(self, var):
        if not os.environ.get(var) or not os.environ.get("RIG"):
            self.skipTest("NOT RUN: set RIG and %s=PLAIN.cue:BUILD" % var)
        cue, bdir = os.environ[var].rsplit(":", 1)
        out = os.path.join(os.environ.get("RC_OUT", "/tmp"), var.lower())
        r = subprocess.run([sys.executable, str(HERE / "returncheck.py"), "br", cue, out, "--bdir", bdir, "--runs", "760"],
                           capture_output=True, text=True)
        print(r.stdout[-600:], file=sys.stderr)
        return r

    def test_the_release_hook_passes(self):
        r = self.check("RC_BR")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("put back at the leave", r.stdout)      # the game did break it: the case is not vacuous

    def test_without_guard_prep_it_fails(self):
        r = self.check("RC_BR_NOPREP")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("plain reset, the call lost", r.stdout)


if __name__ == "__main__":
    unittest.main()
