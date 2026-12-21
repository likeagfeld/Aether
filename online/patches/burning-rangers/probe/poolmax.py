"""poolmax.py OUT: the map renderer's polygon pool's real maximum, per round. The renderer (0x06037690) adds at most
one 0x18-byte entry per map cell in its window (0x06034A64: the camera's cell plus the offsets of the table 0x06034B7C,
by yaw octant and pitch, clamped to the map's dims GBR+0x32/0x34/0x36), for cells whose word & 0x3FF (or byte, when
*0x060CA028) is non-zero. Each round is entered through the game's own round advance (census.py's way) and its map read
from RAM; the bound is the most non-empty cells any window holds, over every camera cell and every table entry (no
frustum, the pitch's shift of the y range taken as +-4 cells both ways at once: an upper bound). Prints per round: dims, non-empty cells, the bound, the pool's end at that bound."""
import sys, os, json, struct, ctypes
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drv import *

s = Saturn(os.environ.get("DISC", S + "/br/probec/BRPROBE.cue"), S + "/br/run/" + sys.argv[1], pads=2)
TABLE = []
code = open(S + "/br/files/0.BIN", "rb").read()
for o in range(8):
    for sub in (0, 8, 16):
        a = 0x06034B7C + o * 32 + sub - 0x06004000
        TABLE.append([int.from_bytes(code[a + i:a + i + 1], "big", signed=True) for i in range(6)])


def ram():
    r = ctypes.string_at(s.ram, 0x200000)
    b = bytearray(r)
    b[0::2], b[1::2] = r[1::2], r[0::2]
    return bytes(b)


def rd(d, a, n):
    o = 0x100000 + a - 0x06000000 if a >= 0x06000000 else a - 0x00200000
    return d[o:o + n]


def bound(d):
    nx, ny, nz = (struct.unpack(">h", rd(d, 0x060FFC32 + 2 * i, 2))[0] for i in range(3))
    sy, sz, base = struct.unpack(">III", rd(d, 0x060CA01C, 12))
    byte = rd(d, 0x060CA028, 1)[0] != 0
    occ = {}
    if byte:
        b0 = struct.unpack(">I", rd(d, 0x060CA024, 4))[0]
        bb = struct.unpack(">I", rd(d, 0x060CA010, 4))[0]
    for y in range(ny):
        for z in range(nz):
            for x in range(nx):
                a = base + y * sy + z * sz + x * 2
                if byte:
                    v = rd(d, ((a - b0) >> 1) + bb, 1)[0]
                else:
                    v = struct.unpack(">H", rd(d, a, 2))[0] & 0x3FF
                if v:
                    occ[(x, y, z)] = 1
    P = [[[0] * (nz + 1) for _ in range(ny + 1)] for _ in range(nx + 1)]     # 3D prefix sums of the occupancy
    for x in range(nx):
        for y in range(ny):
            for z in range(nz):
                P[x + 1][y + 1][z + 1] = (occ.get((x, y, z), 0) + P[x][y + 1][z + 1] + P[x + 1][y][z + 1] +
                                          P[x + 1][y + 1][z] - P[x][y][z + 1] - P[x][y + 1][z] - P[x + 1][y][z] +
                                          P[x][y][z])

    def box(x0, x1, y0, y1, z0, z1):
        x1, y1, z1 = x1 + 1, y1 + 1, z1 + 1
        return (P[x1][y1][z1] - P[x0][y1][z1] - P[x1][y0][z1] - P[x1][y1][z0] + P[x0][y0][z1] + P[x0][y1][z0] +
                P[x1][y0][z0] - P[x0][y0][z0])
    best = 0
    for t in TABLE:
        for cx in range(-17, nx + 17):
            for cy in range(-17, ny + 17):
                for cz in range(-17, nz + 17):
                    x0, x1 = max(cx + t[0], 0), min(cx + t[3], nx - 1)
                    y0, y1 = max(cy + t[1] - 4, 0), min(cy + t[4] + 4, ny - 1)   # the pitch shift r7: +-4 at most
                    z0, z1 = max(cz + t[2], 0), min(cz + t[5], nz - 1)
                    if x0 > x1 or y0 > y1 or z0 > z1:
                        continue
                    best = max(best, box(x0, x1, y0, y1, z0, z1))
    return dict(dims=[nx, ny, nz], byte=byte, cells=len(occ), bound=best, end="%08X" % (0x060CB800 + best * 0x18))


s.run(1800)
while state(s)["scene"] != 7 and s.count < 9000:
    s.run(4, {0: ["start"]}); s.run(146)
s.run(300)
out = {"00": bound(ram())}
print("00", json.dumps(out["00"]), flush=True)
for rnd in [0x01, 0x02, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0F, 0x10, 0x11, 0x12, 0x13]:
    s.poke(GBR + 0x15, bytes([rnd]))
    s.poke(GBR, bytes([6]))
    s.run(900)
    st = state(s)
    r = bound(ram())
    r["round_read"] = st["round"]
    r["scene"] = st["scene"]
    out["%02X" % rnd] = r
    print("%02X" % rnd, json.dumps(r), flush=True)
json.dump(out, open(s.out / "poolmax.json", "w"), indent=1)
