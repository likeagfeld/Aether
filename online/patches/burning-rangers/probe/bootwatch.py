"""bootwatch.py CUE LO HI FIELDS OUT: every SH-2 store into [LO, HI) from power on for FIELDS fields (a Beetle core
built with probe/beetle-watch.patch as the kit's core), by PC and PR."""
import sys, os, ctypes, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "bomberman"))
from beetle import Saturn
s = Saturn(sys.argv[1], sys.argv[5] if len(sys.argv) > 5 else "bootwatch-out", pads=2)
c = s.core
c.watch_log.restype = ctypes.c_void_p
c.watch_count.restype = ctypes.c_uint32
lo, hi = int(sys.argv[2], 16), int(sys.argv[3], 16)
c.watch_set(ctypes.c_uint32(lo), ctypes.c_uint32(hi))
hits = collections.Counter(); first = {}
for f in range(int(sys.argv[4])):
    s.run(1)
    n = c.watch_count()
    if n:
        raw = ctypes.string_at(c.watch_log(), n * 28)
        for i in range(n):
            pc, pr, a, v, cpu, sz, fr = struct.unpack_from("<7I", raw, i * 28)
            k = (pc, pr, cpu, v if v == 0 else -1)
            hits[k] += 1
            first.setdefault(k, (f, a))
        c.watch_set(ctypes.c_uint32(lo), ctypes.c_uint32(hi))
for k, n in hits.most_common(15):
    print("pc %08X pr %08X cpu %d %s: %d stores, first field %d at %08X" % (k[0], k[1], k[2], "zero" if k[3] == 0 else "other", n, *first[k]))
