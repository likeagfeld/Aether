#!/usr/bin/env python3
"""The hook in Beetle (rig/lsharness.py --hold-wait), in a match: a wait that ends past its own picture shows nothing.

  HARNESS=1 ./build.sh && FPS_CUE="...(Japan) (2M).cue" python3 -m unittest -v test_late
(two minutes; skipped without FPS_CUE or the kit)"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "rig"))
import lsharness  # noqa: E402
from kit import kit  # noqa: E402

CUE = os.environ.get("FPS_CUE")
OWN = ((0, 60), (0, 150), (0, 200))                     # (fields, beam line): the wait ends in the picture it began in
LATE = ((0, 230), (0, 511), (1, 40), (1, 140), (1, 200), (2, 40), (5, 100), (5, 511))   # in a vblank or a later picture
FIRST, GAP = 2700, 60                                   # --mash is in its match by run 2700


@unittest.skipUnless(CUE and (HERE / "build-harness" / "hook.bin").exists() and
                     (kit() / ".venv" / "bin" / "python").exists(), "FPS_CUE, a HARNESS=1 build and the kit")
class Late(unittest.TestCase):
    def test_no_field_of_a_wait_differs_from_the_ones_beside_it(self):
        """A second commit of the frame lost every sprite for a field, or drew a black band at the beam's line."""
        cases = OWN + LATE
        disc = lsharness.plain_disc("fps", CUE, tempfile.mkdtemp(prefix="fps-late-"))
        out = lsharness.run("fps", disc, "--mash", "--scripted", "--runs", FIRST + GAP * len(cases) + 40,
                            *[x for i, (n, line) in enumerate(cases)
                              for x in ("--hold-wait", "%d:%d:%d" % (FIRST + GAP * i, n, line))])
        self.assertEqual([tuple(x[1:3]) for x in out["holds"]], list(cases))
        self.assertGreaterEqual(out["aux"]["stalls"], len(cases))      # every hold was a wait
        self.assertEqual([(x[1], x[2], x[5]) for x in out["holds"] if x[5]], [])


if __name__ == "__main__":
    unittest.main()
