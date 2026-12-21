"""abdiff.py: compare run/ab_A and run/ab_B per game frame: timing (the field each frame began on) and 4 KB blocks."""
import json, sys
A = json.load(open('run/ab_A/ab.json')); B = json.load(open('run/ab_B/ab.json'))
def blk(i): return (0x00200000 + i * 4096) if i < 256 else (0x06000000 + (i - 256) * 4096)
n = min(len(A['hashes']), len(B['hashes']))
tdiff = next((k for k in range(n) if A['start_field'][k] != B['start_field'][k]), None)
print('frames compared', n, '; first timing difference at frame', tdiff,
      '' if tdiff is None else '(A field %d, B field %d)' % (A['start_field'][tdiff], B['start_field'][tdiff]))
first = {}
for k in range(n):
    d = [i for i in range(512) if A['hashes'][k][i] != B['hashes'][k][i]]
    for i in d:
        first.setdefault(i, k)
    if k in (0, 1, 2, 5, 10, 30, 100, 300, 1000, n - 1): print('frame %4d: %3d blocks differ: %s' % (k, len(d), ' '.join('%08X' % blk(i) for i in d[:16])))
print('blocks by first differing frame:')
for i, k in sorted(first.items(), key=lambda x: x[1]): print('  %08X first at frame %d' % (blk(i), k))
