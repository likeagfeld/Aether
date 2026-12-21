import sys; sys.path.insert(0, '.')
from drv import *
s = Saturn(S + "/br/probe/BRPROBE.cue", S + "/br/run/start", pads=2)
s.load(S + "/br/run/boot2/b2_19.state")
while u32(s, GBR + 0xC) < 220: s.run(1)
print(s.count, state(s)); s.save("m1start.state"); s.shot("m1start.png")
