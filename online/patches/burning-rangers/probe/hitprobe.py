"""hitprobe.py DISC OUT: offline (no session), Mission 1 from power on, P1 holds one direction per try (and jumps
now and then) for 900 fields from the same savestate; reports each try's crystal drops (P1's stats +0x18 falling) and
any game-over scene (0x0B): to find a script where a ranger is hit."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drv import *
s = Saturn(sys.argv[1], S + "/br/run/" + sys.argv[2], pads=2)
s.run(1800)
while state(s)["scene"] != 7 and s.count < 9000:
    s.run(4, {0: ["start"]}); s.run(146)
s.run(600)
s.save("m1.state")
res = []
for d in (["up"], ["down"], ["left"], ["right"], ["up", "left"], ["up", "right"], ["down", "left"], ["down", "right"]):
    s.load(s.out / "m1.state")
    last, drops, over = u16(s, 0x060FFE68), [], None
    for k in range(900):
        s.run(1, {0: d + (["a"] if k % 60 < 4 else []), 1: d})
        c = u16(s, 0x060FFE68)
        if c < last:
            drops.append((k, last, c))
        last = c
        if state(s)["scene"] == 0x0B and over is None:
            over = k
    res.append(dict(dir=d, drops=drops[:5], over=over, p2c=u16(s, 0x060FFE98)))
    print(json.dumps(res[-1]), flush=True)
