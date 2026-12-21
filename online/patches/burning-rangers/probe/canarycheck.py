"""canarycheck.py DUMP...: the home ranges' address pattern (a CANARY=1 HARNESS hook lays it in hook_boot, before the
game's first load) in each rig RAM dump: the longs that changed, first and last, per range."""
import sys

RANGES = ((0x060EE900, 0x060F0000), (0x060F8800, 0x060F9000), (0x0029DC20, 0x0029F000), (0x002FF200, 0x00300000))


def g(p):
    r = open(p, "rb").read()
    b = bytearray(r)
    b[0::2], b[1::2] = r[1::2], r[0::2]
    return bytes(b)


def o(a):
    return 0x100000 + a - 0x06000000 if a >= 0x06000000 else a - 0x00200000


for p in sys.argv[1:]:
    d = g(p)
    out = []
    for lo, hi in RANGES:
        bad = [a for a in range(lo, hi, 4) if int.from_bytes(d[o(a):o(a) + 4], "big") != ((a * 0x9E3779B1) ^ 0x5AC3) & 0xFFFFFFFF]
        out.append("%08X: %s" % (lo, "clean" if not bad else "%d changed %08X-%08X" % (len(bad), bad[0], bad[-1])))
    print(p, " | ".join(out))
