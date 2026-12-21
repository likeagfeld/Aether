import sys
def load(p):
    r = open(p, 'rb').read(); b = bytearray(len(r)); b[0::2], b[1::2] = r[1::2], r[0::2]; return bytes(b)
def addr(i): return (0x00200000 + i) if i < 0x100000 else (0x06000000 + i - 0x100000)
def ranges(a, b):
    out = []; cur = None
    for i in range(len(a)):
        if a[i] != b[i]:
            if cur and i - cur[1] <= 4: cur[1] = i
            else:
                cur = [i, i]; out.append(cur)
    return out
k = int(sys.argv[1]); ta = sys.argv[2] if len(sys.argv) > 2 else 'A1'; tb = sys.argv[3] if len(sys.argv) > 3 else 'B1'
a = load('run/ab_%s/ram%05d.bin' % (ta, k)); b = load('run/ab_%s/ram%05d.bin' % (tb, k))
rs = ranges(a, b)
print('frame', k, ta, 'vs', tb, ':', sum(r[1]-r[0]+1 for r in rs), 'bytes in', len(rs), 'ranges')
for lo, hi in rs[:int(sys.argv[4]) if len(sys.argv) > 4 else 80]:
    print('  %08X-%08X  A %s  B %s' % (addr(lo), addr(hi), a[lo:min(hi+1, lo+12)].hex(), b[lo:min(hi+1, lo+12)].hex()))
