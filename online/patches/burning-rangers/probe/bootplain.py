"""bootplain.py DISC OUT: boot a --plain hook disc offline (no session) to Mission 1 as census.py does; print the hook's
state (G.bad, G.unknown), the pad tables with pad 1 holding A, then B, then Start+Right, and play 600 fields."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drv import *
sym = dict((l.split()[2], int(l.split()[0], 16)) for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", os.environ.get("BUILD", "build"), "hook.sym")) if len(l.split()) == 3)
s = Saturn(sys.argv[1], S + "/br/run/" + sys.argv[2], pads=2)
G = sym["_G"]
s.run(1800)
while state(s)["scene"] != 7 and s.count < 9000:
    s.run(4, {0: ["start"]}); s.run(146)
print(s.count, state(s), "bad", u32(s, G + 4), "unknown", u32(s, G + 8), flush=True)
s.shot("m1.png")
for b in (["a"], ["b"], ["start", "right"], ["l", "r"]):
    s.run(8, {0: b})
    print(b, "type", s.peek(0x060FF090, 12).hex(), "held", s.peek(0x060FEF92, 8).hex(), "gbr64", s.peek(GBR + 0x64, 8).hex(), flush=True)
    s.run(8)
s.run(600, {0: ["up"], 1: ["up", "right"]})
print(s.count, state(s), "bad", u32(s, G + 4), "unknown", u32(s, G + 8))
s.shot("after.png")
