"""census.py OUT [CANARY_LO CANARY_HI]: the hook home's runtime ledger (stub-and-memory M2-M8) on a disc with Bo's words
and no hook (DISC, default br/probec/BRPROBE.cue). From power on: the logos, intro movie and title (press Start every
150 fields from field 1800), Mission 1 played with both pads, then each round entered through the game's own round
advance (scene 6 with GBR+0x15 = the round), then the mail, base-ship and staff scenes by their scene index.
Passive: every 30 fields, the 256-byte blocks of 0x060C0000-0x060FFC00 that hold a non-zero byte, with the phase that
first did. Canary (optional): CANARY_LO..CANARY_HI filled at the title with an address pattern, checked at the end of
every phase (the first and last changed address). The stack's lowest non-zero long under 0x06002000 is tracked too."""
import sys, ctypes, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drv import *

OUT = sys.argv[1]
CAN = (int(sys.argv[2], 16), int(sys.argv[3], 16)) if len(sys.argv) > 3 else None
DISC = os.environ.get("DISC", S + "/br/probec/BRPROBE.cue")
s = Saturn(DISC, S + "/br/run/" + OUT, pads=2)
LO, HI = int(os.environ.get("SCAN_LO", "060C0000"), 16), int(os.environ.get("SCAN_HI", "060FFC00"), 16)
first = {}
phase = "boot"
log = []
DIRS = (["up"], ["up", "right"], ["right"], [], ["down"], ["left"], ["up", "left"], ["up"])


def ram():
    return ctypes.string_at(s.ram, 0x200000)


def hi_off(a):
    return 0x100000 + (a - 0x06000000) if a >= 0x06000000 else a - 0x00200000


def scan():
    r = ram()
    for b in range(LO, HI, 256):
        if b not in first and any(r[hi_off(b):hi_off(b) + 256]):
            first[b] = phase


def pat(a):
    return (a * 0x9E3779B1 ^ 0x5AC3) & 0xFFFFFFFF


def lay():
    for a in range(CAN[0], CAN[1], 4):
        s.poke(a, pat(a).to_bytes(4, "big"))


def check():
    r = ram()
    bad = []
    for a in range(CAN[0], CAN[1], 4):
        o = hi_off(a)
        w = bytes([r[o + 1], r[o], r[o + 3], r[o + 2]])
        if int.from_bytes(w, "big") != pat(a):
            bad.append(a)
    return (len(bad), "%08X" % bad[0] if bad else None, "%08X" % bad[-1] if bad else None)


stack_lo = [0x06002000]


def stack():
    r = ram()
    a = 0x06001000
    while a < 0x06002000 and not any(r[hi_off(a):hi_off(a) + 4]):
        a += 4
    stack_lo[0] = min(stack_lo[0], a)


def run(n, padf=None):
    for k in range(n):
        s.run(1, padf(k) if padf else None)
        if s.count % 30 == 0:
            scan()
        if s.count % 300 == 0:
            stack()


def play(k):
    f = s.count
    return {0: list(DIRS[(f // 135) % 8]) + (["a"] if f % 111 < 9 else []) + (["b"] if (f // 33) % 5 == 0 else []),
            1: list(DIRS[(f // 93 + 3) % 8]) + (["a"] if f % 123 < 9 else [])}


def note(tag):
    st = state(s)
    row = dict(phase=phase, tag=tag, field=s.count, **st)
    if CAN and laid[0]:
        row["canary"] = check()
    log.append(row)
    print(json.dumps(row), flush=True)
    s.shot("%s_%s.png" % (phase, tag))


laid = [False]
run(1800)
phase = "title"
while state(s)["scene"] != 7 and s.count < 9000:
    if CAN and not laid[0] and state(s)["scene"] == 4:
        lay()
        laid[0] = True
        note("laid")
    run(4, lambda k: {0: ["start"]})
    run(146)
note("m1start")
phase = "m1"
run(3000, play)
note("end")
ROUNDS = os.environ.get("ROUNDS", "01,02,04,05,06,07,08,09,0A,0B,0C,0D,0F,10,11,12,13")
for rnd in [int(x, 16) for x in ROUNDS.split(",") if x]:
    phase = "r%02X" % rnd
    s.poke(GBR + 0x15, bytes([rnd]))
    s.poke(GBR, bytes([6]))
    run(1500, play)
    note("end")
for sc in [int(x, 16) for x in os.environ.get("SCENES", "0E,16,1C,0F").split(",") if x]:
    phase = "s%02X" % sc
    s.poke(GBR, bytes([sc]))
    run(900, lambda k: {0: ["start"]} if k % 150 < 4 else None)
    note("end")
blocks = {}
for b, ph in sorted(first.items()):
    blocks.setdefault(ph, []).append("%08X" % b)
json.dump(dict(log=log, first=blocks, stack_lo="%08X" % stack_lo[0]), open(s.out / "census.json", "w"), indent=0)
print("stack_lo %08X" % stack_lo[0])
