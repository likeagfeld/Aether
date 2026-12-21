"""firstdiff.py A.log B.log [DIR_A DIR_B]: two lsharness.py --logic runs compared run by run (its per-run hash of
BR_LOGIC less BR_NOISE and br_dyn_noise): the first run whose hashes differ, how many differ after it, the spans of
differing runs; with the runs' dump folders, logicdiff.py on the first dump at or after it."""
import json
import os
import subprocess
import sys


def load(p):
    for line in open(p, encoding="utf-8", errors="replace"):
        if line.startswith('{"run"'):
            d = json.loads(line)
            return dict(zip(d["logic_at"], d["logic"]))
    sys.exit("%s: no summary line" % p)


a, b = load(sys.argv[1]), load(sys.argv[2])
runs = sorted(set(a) & set(b))
bad = [r for r in runs if a[r] != b[r]]
print("%d runs compared (%d-%d), %d differ" % (len(runs), runs[0], runs[-1], len(bad)))
spans = []
for r in bad:
    if spans and r == spans[-1][1] + 1:
        spans[-1][1] = r
    else:
        spans.append([r, r])
for s, e in spans[:40]:
    print("  runs %d-%d" % (s, e))
if bad and len(sys.argv) > 4:
    dumps = sorted(int(f[3:9]) for f in os.listdir(sys.argv[3]) if f.startswith("ram") and f.endswith(".bin"))
    at = [d for d in dumps if d >= bad[0]]
    if at:
        f = "ram%06d.bin" % at[0]
        print("logicdiff at run %d:" % at[0])
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "logicdiff.py"),
                        os.path.join(sys.argv[3], f), os.path.join(sys.argv[4], f)])
