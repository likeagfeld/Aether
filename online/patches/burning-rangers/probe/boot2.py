import sys; sys.path.insert(0, '.')
from drv import *
s = Saturn(S + "/br/probe/BRPROBE.cue", S + "/br/run/boot2", pads=2)
s.load(S + "/br/run/boot1/boot1_end.state")
last = None
for i in range(30):
    s.press(0, "start", hold=4, after=146)
    st = state(s)
    print(s.count, st)
    if st['scene'] != last: s.shot("f%05d_s%02X.png" % (s.count, st['scene'])); last = st['scene']
    s.save("b2_%02d.state" % i)
