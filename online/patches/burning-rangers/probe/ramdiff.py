"""ramdiff.py A.bin B.bin [LO HI]: two rig RAM dumps (lsharness --dump-at: low RAM then high, Beetle's byte-swapped
pairs) compared: each run of differing bytes (merged across gaps under 8 bytes) as guest addresses, with both sides'
first 16 bytes, inside LO-HI (hex, default all)."""
import sys


def guest(raw):
    b = bytearray(raw)
    b[0::2], b[1::2] = raw[1::2], raw[0::2]
    return bytes(b)


def addr(o):
    return (0x00200000 + o) if o < 0x100000 else (0x06000000 + o - 0x100000)


a, b = guest(open(sys.argv[1], "rb").read()), guest(open(sys.argv[2], "rb").read())
lo, hi = (int(sys.argv[3], 16), int(sys.argv[4], 16)) if len(sys.argv) > 4 else (0, 0xFFFFFFFF)
runs, cur = [], None
for o in range(len(a)):
    if a[o] != b[o] and lo <= addr(o) < hi:
        if cur and o - cur[1] < 8:
            cur[1] = o
        else:
            cur = [o, o]
            runs.append(cur)
for s, e in runs:
    n = min(16, e - s + 1)
    print("%08X-%08X %6d  A %s  B %s" % (addr(s), addr(e), e - s + 1, a[s:s + n].hex(), b[s:s + n].hex()))
print("%d ranges, %d bytes" % (len(runs), sum(e - s + 1 for s, e in runs)))
