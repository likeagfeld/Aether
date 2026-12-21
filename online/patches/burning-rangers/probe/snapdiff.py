"""snapdiff.py A.snap B.snap [FROM]: two rig runs' per-run 4 KB block hashes of work RAM (lsharness --snap), compared
run by run: for every block that ever differs, the first run it differs at and how many runs it differs in; then the
runs where a block outside the named noise first differs. Blocks: 0-255 low RAM 0x00200000-, 256-511 high 0x06000000-."""
import sys

REC = 4 + 512 * 4


def read(p):
    out = {}
    b = open(p, "rb").read()
    for k in range(0, len(b) - REC + 1, REC):
        run = int.from_bytes(b[k:k + 4], "big")
        out[run] = b[k + 4:k + REC]
    return out


def addr(blk):
    return (0x00200000 + blk * 0x1000) if blk < 256 else (0x06000000 + (blk - 256) * 0x1000)


a, b = read(sys.argv[1]), read(sys.argv[2])
lo = int(sys.argv[3]) if len(sys.argv) > 3 else 0
runs = sorted(r for r in set(a) & set(b) if r >= lo)
first, count = {}, {}
for r in runs:
    for k in range(512):
        if a[r][4 * k:4 * k + 4] != b[r][4 * k:4 * k + 4]:
            first.setdefault(k, r)
            count[k] = count.get(k, 0) + 1
print("runs compared %d (%d-%d)" % (len(runs), runs[0] if runs else -1, runs[-1] if runs else -1))
for k in sorted(first, key=lambda k: (first[k], k)):
    print("  %08X first run %6d, %5d of %d runs" % (addr(k), first[k], count[k], len(runs)))
