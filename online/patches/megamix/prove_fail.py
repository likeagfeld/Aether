#!/usr/bin/env python3
"""Break mkfm.py's fight edits and common/fightcode.py one way at a time, in a copy, and check test_mkfm.py fails each time.

  /usr/bin/python3 prove_fail.py"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

MUTATIONS = [   # (name, old, new) in mkfm.py, or in the file named after them
    ("walls: P2's half left out", "B01E 0009 B019 0009", "B01E 0009 0009 0009"),
    ("walls: P2 before P1", "B01E 0009 B019 0009", "B01B 0009 B01C 0009"),
    ("walls: r12 and r13 left as P2's half has them", "2DCA 2CDA 2DCA 0009 0009", "0009 0009 0009 0009 0009"),
    ("walls: the job posted as on the retail disc", "B01E 0009 B019 0009 2DCA 2CDA 2DCA 0009 0009",
     "C612 E130 D20B 1010 1021 700C C212 B017 0009"),
    ("spheres: P2's left out", "BE7B 0009", "0009 0009"),
    ("spheres: P1's function for P2", "BE7B 0009", "BE7D 0009"),
    ("spheres: from the master's old cache", "E1A4 4108 E011 8012", "0009 0009 0009 0009"),
    ("spheres: the cache switched off", "E1A4 4108 E011 8012", "E1A4 4108 E010 8012"),
    ("spheres: the job posted as on the retail disc", "E1A4 4108 E011 8012 BE7B 0009 0009",
     "C612 E130 D24E 1010 1021 700C C212"),
    ("random: slRandom left alone", " + own_random(0x0605B6F8, 0x0605B8C4, sym[\"_G\"])", ""),
    ("random: another state than the seed", "sym[\"_G\"]", "sym[\"_G\"] + 4"),
] + [("random: " + name, old, new, "common/fightcode.py") for name, old, new in (
    ("slRandom as on the retail disc", '"C6CF", "412B"', '"C6CF", "C6CF"'),
    ("the slave takes the shared state", "4000 8907 D10C", "4000 0009 D10C"),
    ("the master takes the slave's", "4000 8907 D10C", "4000 8B07 D10C"),
    ("the slave's number stored as the master's", "D106 2102", "D106 C2CF"),
    ("the caller's MACL lost", "4029 431A 4100", "4029 0009 4100"),
    ("another multiplier", "0009 41C6 4E6D 0000 3039", "0009 41C6 4E6F 0000 3039"),
    ("the state through the cache", "(state + 0x20000000)", "state"),
)] + [
    ("edit: the stock words not checked", " or blob[off:off + len(old)] != old:", ":", "common/fightcode.py"),
    ("edit: written while checking", "(name, base + off))\n",
     "(name, base + off))\n        blob[off:off + len(new)] = new\n", "common/fightcode.py"),
]


def main():
    survived = []
    for name, old, new, *where in [("the copy as it is", "", "")] + MUTATIONS:
        tmp = Path(tempfile.mkdtemp(prefix="fm-prove-"))
        try:
            skip = shutil.ignore_patterns("build*", "__pycache__")
            for d in ("tools", "patches/common", "patches/megamix"):
                shutil.copytree(REPO / d, tmp / d, ignore=skip)
            path = tmp / "patches" / (where or ["megamix/mkfm.py"])[0]
            src = path.read_text()
            if old:
                assert src.count(old) == 1, name
                path.write_text(src.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "unittest", "test_mkfm"], cwd=str(tmp / "patches" / "megamix"),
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
