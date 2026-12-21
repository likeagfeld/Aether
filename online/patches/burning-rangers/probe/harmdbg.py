"""harmdbg.py CUE OUT FIELDS: the rig's boot of a HARNESS hook disc (rig/lsharness.Harness, two seats), printing every
300 fields the scene, the hook's S (run, seats, armed), G (bad, unknown, seat) and the loaded overlay's head."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "rig"))
os.environ.setdefault("RIG", os.environ["BR_SCRATCH"].replace("\\", "/") + "/rigwin")
import lsharness as L
h = L.Harness("br", sys.argv[1], sys.argv[2], 6)
G = dict((l.split()[2], int(l.split()[0], 16)) for l in open(os.path.join(HERE, "..", "build-harness", "hook.sym")) if len(l.split()) == 3)["_G"]
for k in range(int(sys.argv[3])):
    btn = ["start"] if k % 120 < 4 else None
    h.field({0: btn} if btn else None)
    if k % 300 == 0:
        st = h.state()
        print(k, "scene %02X" % h.s.peek(0x060FFC00, 1)[0], st, "bad", h.u32(G + 4), "unk", h.u32(G + 8),
              "ovl %08X %08X" % (h.u32(0x06078000), h.u32(0x06078004)), "seeded", h.seeded, "mb", h.s.peek(0x06003FF8, 8).hex(), flush=True)
h.s.shot("end.png")
