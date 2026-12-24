"""Each Versus rule broken on purpose must turn test_br_vs red (run where a host cc is)."""
import shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
MUTANTS = [
    ("#define BR_VS_TO_WIN     3", "#define BR_VS_TO_WIN     2"),
    ("#define BR_VS_TO_WIN     3", "#define BR_VS_TO_WIN     4"),
    ("(3 * BR_STEPS_PER_S)", "(2 * BR_STEPS_PER_S)"),
    ("    if (hit1 && m->hits[0] < 0xFFFF)\n        m->hits[0]++;", "    if (hit0 && m->hits[0] < 0xFFFF)\n        m->hits[0]++;"),
    ("m->hits[0] >= BR_VS_TO_WIN && m->hits[0] > m->hits[1]", "m->hits[0] >= BR_VS_TO_WIN"),
    ("        m->winner = 1;", "        m->winner = 0;"),
    ("    if (m->winner >= 0) {", "    if (0) {"),
    ("            return BR_VS_LEFT;", "            return BR_VS_MENU;"),
    ("        if (m->shown >= BR_VS_SHOW_STEPS)\n            return BR_VS_LEFT;\n", ""),
    ("? BR_VS_MENU : BR_VS_SHOWING;", "? BR_VS_LEFT : BR_VS_SHOWING;"),
    ("return cap >= 1 && cap <= 3 ? cap + 1 : -1;", "return cap >= 1 && cap <= 3 ? cap + 2 : -1;"),
    ("return cap >= 1 && cap <= 3 ? cap + 1 : -1;", "return cap >= 2 && cap <= 3 ? cap + 1 : -1;"),
    ("return cap >= 1 && cap <= 3 ? cap + 1 : -1;", "return cap >= 1 && cap <= 4 ? cap + 1 : -1;"),
    ("return cap >= 1 && cap <= 3 ? cap + 1 : -1;", "return cap >= 0 && cap <= 3 ? cap + 1 : -1;"),
    ("    m->hits[0] = m->hits[1] = 0;\n", "    m->hits[1] = 0;\n"),
    ("#define BR_VS_MARGIN BR_VS_CELL", "#define BR_VS_MARGIN 0"),
    ("0x70000000L - BR_VS_MARGIN);\n    p[2]", "0x70000000L);\n    p[2]"),
    ("0x10000000L + ((long)w << 22)", "0x10000000L + ((long)h << 22)"),
    ("0x70000000L - ((long)d << 22)", "0x70000000L - ((long)w << 22)"),
    ("return v < lo ? lo : v > hi ? hi : v;", "return v > hi ? hi : v;"),
    ("return v < lo ? lo : v > hi ? hi : v;", "return v < lo ? lo : v;"),
]
survived = []
for old, new in [("", "")] + MUTANTS:
    d = Path(tempfile.mkdtemp())
    for f in ("host_vs.c", "test_br_vs.py"):
        shutil.copy(HERE / f, d / f)
    src = (HERE / "br_vs.h").read_text()
    assert not old or src.count(old) == 1, old
    (d / "br_vs.h").write_text(src.replace(old, new) if old else src)
    r = subprocess.run([sys.executable, "-m", "unittest", "test_br_vs"], cwd=d, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    if not old:                                 # tests that fail by themselves would catch every mutation
        if r.returncode:
            sys.exit("test_br_vs fails on the unchanged copy:\n" + r.stdout)
    elif r.returncode == 0:
        survived.append(old)
print("%d mutations, %d survived %s" % (len(MUTANTS), len(survived), survived))
sys.exit(1 if survived else 0)
