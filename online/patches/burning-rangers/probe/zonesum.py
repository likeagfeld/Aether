"""zonesum.py OUT/zone.json (lsharness.py --br-zone): per run in play (scene 7), the map draw's zone (GBR+0x26) against each player's zone from its y
(0x060349F0's rule: layer = (0x7000.0000 - y) >> 22, the first table pair holding it)."""
import json, sys

def s16(v):
    return v - 0x10000 if v & 0x8000 else v

def zone(y, tab):
    if y is None:
        return None
    layer = s16(((0x70000000 - y) & 0xFFFFFFFF) >> 16) >> 6
    t = bytes.fromhex(tab)
    k = 0
    while True:
        lo, hi = (t[2 * k] ^ 0x80) - 0x80, (t[2 * k + 1] ^ 0x80) - 0x80
        if lo < 0 or lo <= layer <= hi:
            return k
        k += 1

z = json.load(open(sys.argv[1]))
byrun = {}
for run, scene, y1, y2, same, gz, tab, *_ in z:
    byrun[run] = (scene, y1, y2, same, gz, tab)           # the run's last field
play = [(r, v) for r, v in sorted(byrun.items()) if v[0] == 7 and v[1] is not None and v[2] is not None and not v[3]]
diff = [(r, v) for r, v in play if zone(v[1], v[5]) != zone(v[2], v[5])]
m1 = sum(1 for r, v in diff if v[4] == zone(v[1], v[5]))
m2 = sum(1 for r, v in diff if v[4] == zone(v[2], v[5]))
eq = [(r, v) for r, v in play if zone(v[1], v[5]) == zone(v[2], v[5])]
bad_eq = sum(1 for r, v in eq if v[4] != zone(v[1], v[5]))
print("play runs (both players):", len(play), "| players in different zones:", len(diff),
      "| drawn = P1's zone:", m1, "| drawn = P2's zone:", m2, "| same-zone runs drawn otherwise:", bad_eq)
if diff:
    spans = []
    for r, v in diff:
        if spans and spans[-1][1] == r - 1:
            spans[-1][1] = r
        else:
            spans.append([r, r])
    print("different-zone spans:", spans[:20])
tabs = sorted(set(v[5] for r, v in play))
print("zone tables seen:", tabs)
