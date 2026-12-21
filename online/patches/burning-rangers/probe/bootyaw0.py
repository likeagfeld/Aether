import sys; sys.path.insert(0, '.')
from drv import *
s = Saturn(S + "/br/probe_yaw0/BRPROBE.cue", S + "/br/run/start_yaw0", pads=2)
s.run(1800)                                  # boot1: 12 x 150 fields, no input
for i in range(20):                          # boot2: Start for 4 fields then 146, to b2_19
    s.press(0, "start", hold=4, after=146)
print('after boot', s.count, state(s), 'turn word', s.peek(0x0602A396, 2).hex())
while u32(s, GBR + 0xC) < 220 or u8(s, GBR) != 7: s.run(1)
print(s.count, state(s)); s.save("m1start.state"); s.shot("m1start.png")
