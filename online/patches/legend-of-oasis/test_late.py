#!/usr/bin/env python3
"""The hook in Beetle (rig/lsharness.py --hold-wait), in play: a wait that ends in a picture shows no fault.

  HARNESS=1 ./build.sh && OASIS_CUE="Legend of Oasis, The (USA).cue" python3 -m unittest -v test_late
(skipped without OASIS_CUE or the kit)"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "rig"))
import lsharness  # noqa: E402
from kit import kit  # noqa: E402

try:
    from PIL import Image, ImageChops
except ImportError:
    Image = None

CUE = os.environ.get("OASIS_CUE")
OWN = (0, 235)                                          # (fields, beam line): the wait ends in its own vblank
# At the 2nd, 14th, 15th and 18th VDP1 is still drawing: a frame committed then garbled a figure (510 to 1,250 pixels)
LATE = ((0, 40), (0, 7), (0, 140), (0, 200), (0, 511), (0, 3), (1, 13), (1, 40), (2, 100), (0, 9), (0, 1), (0, 19), (0, 5),
        (1, 10), (0, 15), (0, 230), (0, 6), (0, 11))
FIRST, GAP = 2950, 12                                   # --mash is in the elder's house then, out of the status menu


def pictures(disc, cases):
    """Per case, the picture of each field from its wait's first one on."""
    out = tempfile.mkdtemp(prefix="oasis-late-")
    o = lsharness.run("oasis", disc, "--mash", "--scripted", "--runs", FIRST + GAP * len(cases) + 30,
                      *[x for i, (n, line) in enumerate(cases)
                        for x in ("--hold-wait", "%d:%d:%d" % (FIRST + GAP * i, n, line))], out=out)
    assert [tuple(x[1:3]) for x in o["holds"]] == list(cases) and o["aux"]["stalls"] >= len(cases), o["holds"]
    return [[Image.open(f).convert("RGB") for f in sorted(Path(out).glob("hold%05d-*.png" % x[0]))] for x in o["holds"]]


def unlike(a, b):
    """Pixels that differ."""
    return a.width * a.height - ImageChops.difference(a, b).convert("L").histogram()[0]


@unittest.skipUnless(CUE and Image and (HERE / "build-harness" / "hook.bin").exists() and
                     (kit() / ".venv" / "bin" / "python").exists(), "OASIS_CUE, PIL, a HARNESS=1 build and the kit")
class Late(unittest.TestCase):
    def test_a_late_wait_shows_no_picture_that_a_harmless_one_does_not(self):
        """The same game twice. The old hook's late commit moved the room down by the beam's line and, while VDP1 drew,
        garbled a figure; 100 pixels allow a lamp's flicker (22)."""
        disc = lsharness.plain_disc("oasis", CUE, tempfile.mkdtemp(prefix="oasis-late-"))
        bad = []
        for case, late, ref in zip(LATE, pictures(disc, LATE), pictures(disc, (OWN,) * len(LATE))):
            worst = max(min(unlike(x, y) for y in ref) for x in late[:case[0] + 4])
            if worst > 100:
                bad.append((case, worst))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
