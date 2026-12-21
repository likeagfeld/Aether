"""updown.py DISC OUT: the digital pad's up/down with Bo's smooth camera (its known side effect). Boot to Mission 1 as
census.py does, stand still 60 fields, then hold Up 90 fields, nothing 60, Down 90: every 10 fields the camera's pitch
and yaw (GBR+0xC0, +0xC2) and P1's position, as a JSON list."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drv import *
s = Saturn(sys.argv[1], S + "/br/run/" + sys.argv[2], pads=2)
s.run(1800)
while state(s)["scene"] != 7 and s.count < 9000:
    s.run(4, {0: ["start"]}); s.run(146)
s.run(int(os.environ.get("SETTLE", "1200")))
out = []
for name, pads, n in (("still", None, 60), ("up", {0: ["up"]}, 90), ("still2", None, 60), ("down", {0: ["down"]}, 90)):
    for k in range(0, n, 10):
        s.run(10, pads)
        p1 = u32(s, 0x060FB064)
        out.append([name, u16(s, GBR + 0xC0), u16(s, GBR + 0xC2), s.peek(p1 + 0x30, 12).hex() if p1 else ""])
    s.shot("%s.png" % name)
print(json.dumps(out))
