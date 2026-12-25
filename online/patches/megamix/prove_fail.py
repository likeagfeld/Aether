#!/usr/bin/env python3
"""Break mkfm.py's fight edits, common/fightcode.py and common/apart.py one way at a time, in a copy, and check that
test_mkfm.py fails each time.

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
    ("hits: the master reads the slave's rows", '"DB0D ED50"', '"DB0D ED54"'),
    ("hits: the slave reads the master's rows", '"DB0F ED54"', '"DB0F ED50"'),
    ("hits: the master's rows by the wrong bit", '"00200000", "00100000"', '"00200000", "00200000"'),
    ("hits: the slave's rows by the wrong bit", '"00100000", "00200000"', '"00100000", "00100000"'),
    ("hits: the columns not made whole", "D00E 400B 0009", "D00E 0009 D10E"),
    ("apart: a span left out", "(0x560, 0x570), ", ""),
    ("apart: the own copies of the other left out", ", (0x19B0, 0x1A30)", ""),
    ("apart: the slave still reads player 1 himself", "0x0600D248, 0x0600D27C,", "0x0600D248, 0x0600D248,"),
    ("apart: a write of the damage lost", ', (0x65E, "b"))', ")"),
    ("apart: two copies in one place", "0x0606CC30, 0x0606CD40", "0x0606CC30, 0x0606CD30"),
    ("apart: the copies made before the game's own work", r'mov.l =0x%08X,r0\n  jsr @r0\n  nop\n" % before',
     r'mov.l =0x%08X,r0\n  nop\n  nop\n" % before', "common/apart.py"),
    ("apart: a line too few", "((hi - lo) // LINE)", "((hi - lo) // LINE - 1)", "common/apart.py"),
    ("apart: player 1's pointer left at player 2", "  mov.l r13,@(r0,r12)\n", "  nop\n", "common/apart.py"),
    ("apart: the frame number not counted", "  add #1,r1\n", "  nop\n", "common/apart.py"),
    ("apart: counted though the step will not", "  tst #%d,r0\n  bt kept\n", "  tst #%d,r0\n  nop\n", "common/apart.py"),
    ("apart: no wait for the other step", "  bt wait\n", "  nop\n", "common/apart.py"),
    ("apart: the pointers left at the copies", "  mov.l r2,@(r0,r1)\n", "  nop\n", "common/apart.py"),
    ("apart: nothing carried over", "cmp/eq r1,r2", "cmp/eq r1,r1", "common/apart.py"),
    ("apart: the last value carried over instead", r"mov.l @(%d,r5),r2\n", r"mov.l @(%d,r5),r1\n", "common/apart.py"),
    ("apart: player 1's writes given to himself", "* len(given), fighters[i])", "* len(given), fighters[1 - i])", "common/apart.py"),
    ("kept: the start-up clears the routines, as on the discs that hung", '"2000", "04C0"', '"2000", "2000"'),
    ("replay: player 2 looks at his own copy", "  bt turned\n", "  bf turned\n", "common/apart.py"),
    ("replay: the pointer left at the copy", "  mov.l r3,@r1\n", "  nop\n", "common/apart.py"),
    ("replay: the pose turned to the other himself", "  mov.l r2,@r1\n", "  nop\n", "common/apart.py"),
    ("replay: player 1 kept twice", "fighters[i] + lo, copies[i] + lo", "fighters[0] + lo, copies[i] + lo", "common/apart.py"),
    ("replay: too little kept", "(0xF0, 0x110)))", "(0xF0, 0x100)))"),
    ("check: player 2 left out", "      bra fighter\n", "      bra out\n"),
    ("check: in every mode", "      bf out\n", "      nop\n"),
    ("check: past no cache", "=0x260654D8,r1", "=0x060654D8,r1"),
    ("random: slRandom left alone", " + own_random(0x0605B6F8, 0x0605B8C4, sym[\"_G\"])", ""),
    ("random: another state than the seed", "sym[\"_G\"]", "sym[\"_G\"] + 4"),
] + [("hits: " + name, old, new, "common/fightcode.py") for name, old, new in (
    ("the last row left out", "E716 E601", "E715 E601"),
    ("a sphere with no radius counted", "2008 890A", "2008 0009"),
    ("every hit in the first row's bit", "8FEE 4600", "8FEE 0009"),
    ("a column over the others' hits", "6032 206B 2302", "6032 6063 2302"),
)] + [("random: " + name, old, new, "common/fightcode.py") for name, old, new in (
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
            r = subprocess.run([sys.executable, "-m", "unittest", "-v", "test_mkfm"], cwd=str(tmp / "patches" / "megamix"),
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            if not old:                                 # every "caught" below means nothing unless this passes
                if r.returncode or "no host cc" in r.stdout:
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
