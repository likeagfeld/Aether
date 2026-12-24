"""Each team rule broken on purpose must turn test_br_logic red (run where a host cc is)."""
import shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
MUTANTS = [
    ("BR_PENALTY       10", "BR_PENALTY       9"),
    ("(3 * BR_STEPS_PER_S)", "(3 * BR_STEPS_PER_S - 1)"),
    ("    if (down0 && down1)\n        return BR_OVER;\n", ""),
    ("            t->down_steps[s] = 0;\n            continue;", "            continue;"),
    ("t->pool > BR_PENALTY ? (unsigned short)(t->pool - BR_PENALTY) : 0", "(unsigned short)(t->pool - BR_PENALTY)"),
    ("    t->pool = br_add(t->pool, n);\n", ""),
    ("    t->saved[seat] = br_add(t->saved[seat], 1);\n", ""),
    ("a + n > 0xFFFF ? 0xFFFF : a + n", "a + n"),
    ("    return local_seat;", "    return 0;"),
    ("    return t->pool == 0 || partner_down;", "    return partner_down;"),
    ("    return t->pool == 0 || partner_down;", "    return t->pool == 0;"),
]
survived = []
for old, new in [("", "")] + MUTANTS:
    d = Path(tempfile.mkdtemp())
    for f in ("host_test.c", "test_br_logic.py"):
        shutil.copy(HERE / f, d / f)
    src = (HERE / "br_logic.h").read_text()
    assert not old or src.count(old) == 1, old
    (d / "br_logic.h").write_text(src.replace(old, new) if old else src)
    r = subprocess.run([sys.executable, "-m", "unittest", "test_br_logic"], cwd=d, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    if not old:                                 # tests that fail by themselves would catch every mutation
        if r.returncode:
            sys.exit("test_br_logic fails on the unchanged copy:\n" + r.stdout)
    elif r.returncode == 0:
        survived.append(old)
print("%d mutations, %d survived %s" % (len(MUTANTS), len(survived), survived))
sys.exit(1 if survived else 0)
