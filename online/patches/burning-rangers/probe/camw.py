"""camw.py DISC OUT: what the camera handler writes (the two cameras' state, NOTES.md). A HARNESS=1 hook disc booted
offline (no session: hook_cam runs the stock handler once, between CAM_TRACE holds at MB+0x160/0x161) to Mission 1;
then at 12 frames (walking, turning with L and R, Y held) work RAM is dumped at the hold before the handler, again one
field later at the same hold (the control: what interrupts write meanwhile), and at the hold after it. The handler's
writes = after vs before, less the control's. Prints the union by span, with the frames that wrote each."""
import sys, os, json, ctypes
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drv import *

MB = 0x060D3200
s = Saturn(sys.argv[1], S + "/br/run/" + sys.argv[2], pads=2)


def ram():
    r = ctypes.string_at(s.ram, 0x200000)
    b = bytearray(r)
    b[0::2], b[1::2] = r[1::2], r[0::2]
    return bytes(b)                     # low RAM 0x00200000-, then high 0x06000000-, guest byte order


def addr(o):
    return (0x00200000 + o) if o < 0x100000 else (0x06000000 + o - 0x100000)


def hold(n, pads):
    while s.peek(MB + 0x161, 1)[0] != n:
        s.run(1, pads)
        if s.count > 60000:
            raise SystemExit("no hold %d" % n)


s.run(1800)
while state(s)["scene"] != 7 and s.count < 9000:
    s.run(4, {0: ["start"]})
    s.run(146)
s.run(300, {0: ["up"]})
print("mission", s.count, state(s), flush=True)
writes, ctrl_all = {}, set()
plan = [{0: ["up"]}] * 3 + [{0: ["l"]}] * 3 + [{0: ["r", "up"]}] * 3 + [{0: ["y", "up"]}] * 3
for k, pads in enumerate(plan):
    s.run(37, pads)
    s.poke(MB + 0x160, b"\x01")
    hold(1, pads)
    a = ram()
    s.run(1, pads)
    c = ram()
    s.poke(MB + 0x161, b"\x00")
    hold(2, pads)
    b = ram()
    s.poke(MB + 0x160, b"\x00")
    s.poke(MB + 0x161, b"\x00")
    ctrl = {i for i in range(len(a)) if a[i] != c[i]}
    ctrl_all |= ctrl
    for i in range(len(a)):
        if a[i] != b[i] and i not in ctrl:
            writes.setdefault(addr(i), set()).add(k)
spans, cur = [], None
for x in sorted(writes):
    if cur and x <= cur[1] + 4:
        cur[1] = x
        cur[2] |= writes[x]
    else:
        cur = [x, x, set(writes[x])]
        spans.append(cur)
for lo, hi, ks in spans:
    print("%08X-%08X %4d frames %s" % (lo, hi, hi - lo + 1, ",".join(str(k) for k in sorted(ks))))
print("control bytes", len(ctrl_all), "camera", "%08X" % u32(s, 0x060FB09C), "P1", "%08X" % u32(s, 0x060FB064),
      "P2", "%08X" % u32(s, 0x060FB068), "matrix sp", "%08X" % u32(s, GBR + 0x94))
json.dump([["%08X" % lo, "%08X" % hi, sorted(ks)] for lo, hi, ks in spans], open(s.out / "camw.json", "w"))
