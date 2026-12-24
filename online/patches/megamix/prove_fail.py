#!/usr/bin/env python3
"""Break mkfm.py's fight edits one way at a time, in a copy, and check test_mkfm.py fails each time.

  /usr/bin/python3 prove_fail.py"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

MUTATIONS = [   # (name, old, new) in mkfm.py
    ("walls: P2's half left out", "B01E 0009 B019 0009", "B01E 0009 0009 0009"),
    ("walls: P2 before P1", "B01E 0009 B019 0009", "B01B 0009 B01C 0009"),
    ("walls: r12 and r13 left as P2's half has them", "2DCA 2CDA 2DCA 0009 0009", "0009 0009 0009 0009 0009"),
    ("walls: the job posted as on the retail disc", "B01E 0009 B019 0009 2DCA 2CDA 2DCA 0009 0009",
     "C612 E130 D20B 1010 1021 700C C212 B017 0009"),
    ("edit: the stock words not checked", "if len(old) != len(new) or game[at - GAME_BASE:at - GAME_BASE + len(old)] != old:",
     "if len(old) != len(new):"),
]


def main():
    survived = []
    for name, old, new in [("the copy as it is", "", "")] + MUTATIONS:
        tmp = Path(tempfile.mkdtemp(prefix="fm-prove-"))
        try:
            skip = shutil.ignore_patterns("build*", "__pycache__")
            for d in ("tools", "patches/common", "patches/megamix"):
                shutil.copytree(REPO / d, tmp / d, ignore=skip)
            path = tmp / "patches" / "megamix" / "mkfm.py"
            src = path.read_text()
            if old:
                assert src.count(old) == 1, name
                path.write_text(src.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "unittest", "test_mkfm"], cwd=str(path.parent),
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            if not old:                                 # every "caught" below means nothing unless this passes
                if r.returncode or "skipped" in r.stdout:
                    sys.exit(r.stdout + "the copy fails, or skips a test, with no mutation")
                continue
            print("%-56s %s" % (name, "caught" if r.returncode else "SURVIVED"))
            if not r.returncode:
                survived.append(name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
