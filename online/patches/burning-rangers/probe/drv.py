import os, sys, struct, json
"""The camera probe's Beetle driver (gate 1). BR_SCRATCH: the folder holding br/probe/BRPROBE.cue (mkbr.py --plain),
br/run/ and the Windows kit rigwin/ (core-source, local/bios)."""
S = os.environ["BR_SCRATCH"].replace("\\", "/")
os.environ.setdefault("RIG", S + "/rigwin")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "bomberman"))
from beetle import Saturn
GBR = 0x060FFC00
def u8(s, a): return s.peek(a, 1)[0]
def u16(s, a): return int.from_bytes(s.peek(a, 2), "big")
def u32(s, a): return int.from_bytes(s.peek(a, 4), "big")
def state(s):
    return dict(scene=u8(s, GBR), round=u8(s, GBR + 0x14), nround=u8(s, GBR + 0x15), players=u8(s, GBR + 0x1F),
                dbg=u16(s, GBR + 0x30), fc=u32(s, GBR + 0xC), cd=u8(s, GBR + 3) , fld=u32(s, GBR + 0x228))
