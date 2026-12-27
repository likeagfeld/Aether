"""Saturn_NetLink's worker_probe.py (PROBE_SRC, default beside the kit KIT_RIG: ../scripts/link-probe/) with no
cartridge: the cart slot holds the NetLink modem. Adds the one line Saturn_NetLink's copy lacks; refuses to run if the
line it follows has moved."""
import os
import sys
from pathlib import Path

SRC = Path(os.environ.get("PROBE_SRC") or
           Path(os.environ["KIT_RIG"]).parent / "scripts" / "link-probe" / "worker_probe.py")
ANCHOR = "   if b'jit' in v[i].key:opts[v[i].key]=b'disabled'\n"
CART = "   if v[i].key==b'beetle_saturn_cart':opts[v[i].key]=b'None'\n"

code = SRC.read_text()
if CART not in code:
    if code.count(ANCHOR) != 1:
        sys.exit("beetle_probe: %s changed; cannot add the no-cart option safely" % SRC)
    code = code.replace(ANCHOR, ANCHOR + CART)
space = {"__name__": "__main__", "__file__": str(SRC)}
# SB_SOUND=1: the console's sound, 16-bit stereo at 44100 a second, goes to sound.pcm beside the disc list
BATCH = "def batch(p,n):return n\n"
if os.environ.get("SB_SOUND"):
    if code.count(BATCH) != 1:
        sys.exit("beetle_probe: %s changed; cannot record the sound" % SRC)
    code = code.replace(BATCH, "def batch(p,n):\n PCM.write(C.string_at(p,4*n));return n\n")
    space["PCM"] = open(Path(sys.argv[1]).resolve().parent / "sound.pcm", "wb", 0)
sys.argv[0] = str(SRC)
exec(compile(code, str(SRC), "exec"), space)
