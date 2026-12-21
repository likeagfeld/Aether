"""homecheck.py BUILD DUMP...: M9 for each rig RAM dump: the hook's home (BUILD/hook.bin's .text2, at 0x060D0000) still holds the
hook's bytes, and the map polygon pool's highest entry (a 0x18-byte entry: a link 0 or into the pool, a low-RAM model
pointer) stays at or below the cap."""
import struct
import sys

HOME, CAP = 0x060D0000, 0x060CFFE8
import os  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import mkbr  # noqa: E402
_sym = mkbr.symbols(os.path.join(sys.argv[1], "hook.sym"))
_bin = open(os.path.join(sys.argv[1], "hook.bin"), "rb").read()
body = _bin[_sym["_text2_lma"] - mkbr.BOOT_BASE:_sym["_text2_lma"] - mkbr.BOOT_BASE + _sym["_text2_end"] - _sym["_text2"]]
low = _bin[_sym["_slow_lma"] - mkbr.BOOT_BASE:_sym["_slow_lma"] - mkbr.BOOT_BASE + _sym["_cold_end"] - _sym["_slow"]]


def g(p):
    r = open(p, "rb").read()
    b = bytearray(r)
    b[0::2], b[1::2] = r[1::2], r[0::2]
    return bytes(b)


def o(a):
    return 0x100000 + a - 0x06000000


for p in sys.argv[2:]:
    d = g(p)
    bad = [i for i in range(len(body)) if d[o(HOME) + i] != body[i]]
    lb = [i for i in range(len(low)) if d[_sym["_slow"] - 0x00200000 + i] != low[i]]   # low RAM: the dump's first MB
    a, last = 0x060CB800, None
    while a < 0x060D3800:
        nxt, mp = struct.unpack(">II", d[o(a):o(a) + 8])
        if (nxt == 0 or 0x060CB800 <= nxt < 0x060D3800) and 0x00200000 <= mp < 0x00300000:
            last = a
        a += 0x18
    print("%s home %s, low RAM %s, pool's last entry %s%s" % (p, "intact" if not bad else "%d bytes changed" % len(bad),
                                                  "intact" if not lb else "%d bytes changed" % len(lb),
                                                  "%08X" % last if last else "none",
                                                  "" if last is None or last <= CAP else " PAST THE CAP"))
