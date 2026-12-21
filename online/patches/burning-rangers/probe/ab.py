"""ab.py TAG CAMSLOT FRAMES [DUMPFRAMES]: from m1start.state, FRAMES game frames with both pads scripted by the game's
frame counter; CAMSLOT >= 0: the main camera's target slot is written every field. Per frame: 4 KB block hashes of
work RAM (H and L), the field the frame began on; full RAM at DUMPFRAMES."""
import sys, hashlib, ctypes, json; sys.path.insert(0, '.')
from drv import *
DISC, START = os.environ.get("DISC", "probe"), os.environ.get("START", "start/m1start.state")
tag, slot, frames = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
dumps = set(int(x) for x in sys.argv[4].split(',')) if len(sys.argv) > 4 and sys.argv[4] else set()
s = Saturn(S + "/br/" + DISC + "/BRPROBE.cue", S + "/br/run/ab_" + tag, pads=2)
s.load(S + "/br/run/" + START)
DIRS = (["up"], ["up", "right"], ["right"], [], ["down"], ["left"], ["up", "left"], ["up"])
def pads(f):
    p1 = list(DIRS[(f // 45) % 8]) + (["a"] if f % 37 < 3 else []) + (["b"] if (f // 11) % 5 == 0 else [])
    p2 = list(DIRS[(f // 31 + 3) % 8]) + (["a"] if f % 41 < 3 else []) + (["b"] if (f // 13) % 4 == 0 else [])
    return {0: p1, 1: p2}
f0 = u32(s, GBR + 0xC)
hashes, start_field, last, vec = [], [], f0, []
field = 0
while len(hashes) < frames:
    fc = u32(s, GBR + 0xC)
    if slot >= 0:
        cam = u32(s, 0x060FB09C)
        if 0x06000000 <= cam < 0x06100000: s.poke(cam + 3, bytes([slot]))
    s.run(1, pads(fc - f0))
    field += 1
    fc2 = u32(s, GBR + 0xC)
    if fc2 != fc:
        k = len(hashes)
        start_field.append(field)
        raw = ctypes.string_at(s.ram, 0x200000)
        hashes.append([hashlib.md5(raw[i:i + 4096]).hexdigest()[:12] for i in range(0, 0x200000, 4096)])
        if k in dumps: open(s.out / ("ram%05d.bin" % k), "wb").write(raw)
        if k % 300 == 0: s.shot("f%05d.png" % k)
        vec.append([s.peek(0x06023720,4).hex(), s.peek(0x060D88E0,12).hex(), s.peek(0x060D8760,12).hex(), s.peek(0x06027BC6,2).hex(), s.peek(0x06027CEA,2).hex(), s.peek(0x060FFE50,0x30).hex(), s.peek(0x060FFE80,0x30).hex(), s.peek(0x060FFEB0,0x30).hex(), s.peek(GBR+0x5C,8).hex()])
json.dump(dict(vec=vec, start_field=start_field, hashes=hashes, f0=f0, end=state(s)), open(s.out / "ab.json", "w"))
print(tag, 'frames', len(hashes), 'fields', field, state(s))
