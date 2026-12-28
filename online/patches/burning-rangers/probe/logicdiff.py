"""logicdiff.py A.bin B.bin: two rig RAM dumps at one run compared over BR_LOGIC less BR_NOISE (the game state the A/B
hashes, rig/games/burning_rangers.py): every differing range left, as ramdiff.py prints it."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "rig"))
from games.burning_rangers import BR_LOGIC, BR_NOISE, br_dyn_noise  # noqa: E402


def guest(raw):
    b = bytearray(raw)
    b[0::2], b[1::2] = raw[1::2], raw[0::2]
    return bytes(b)


def off(a):
    return a - 0x00200000 if a < 0x06000000 else 0x100000 + a - 0x06000000


a, b = guest(open(sys.argv[1], "rb").read()), guest(open(sys.argv[2], "rb").read())
noise = bytearray(len(a))
for n0, n1 in BR_NOISE:
    noise[off(n0):off(n1)] = bytes([1]) * (n1 - n0)
for n0, n1 in br_dyn_noise(lambda x, n: a[off(x):off(x) + n]):   # the moving noise, as the A/B's hash masks it
    noise[off(n0):off(n1)] = bytes([1]) * (n1 - n0)
runs = []
for lo, hi in BR_LOGIC:
    cur = None
    for x in range(lo, hi):
        o = off(x)
        if a[o] != b[o] and not noise[o]:
            if cur and x - cur[1] < 8:
                cur[1] = x
            else:
                cur = [x, x]
                runs.append(cur)
for s, e in runs:
    n = min(16, e - s + 1)
    print("%08X-%08X %6d  A %s  B %s" % (s, e, e - s + 1, a[off(s):off(s) + n].hex(), b[off(s):off(s) + n].hex()))
print("%d ranges, %d bytes outside the noise" % (len(runs), sum(e - s + 1 for s, e in runs)))
