import sys; sys.path.insert(0, '.')
from drv import *
s = Saturn(S + "/br/probe/BRPROBE.cue", S + "/br/run/boot1", pads=2)
for i in range(12):
    s.run(150)
    print(s.count, state(s)); s.shot("f%05d.png" % s.count)
s.save("boot1_end.state")
