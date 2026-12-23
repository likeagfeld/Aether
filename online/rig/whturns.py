#!/usr/bin/env python3
"""Who competes in Winter Heat and who was let play alone, from a rig/whactive.py session.   whturns.py OUT

Prints each screen (the game's state and step words) with the whose-turn bytes seen there and the frames a console
played alone, then two checks on every console's RAM: a frame alone is in the front end's menus or in the event on
exactly that player's turn, and no run with two or more competing is alone. 0 failures is the result wanted."""

import re
import sys
from pathlib import Path

STEPS = {0: "character select", 1: "character select", 2: "character select", 6: "event card", 7: "how to play",
         8: "how to play", 9: "how to play", 0xA: "EVENT", 0xC: "name entry", 0xE: "results"}


def runs(path):
    """run -> the (state, step, turn bytes) read there (once a video frame), in order."""
    run, now, out = 0, {"st": "0000", "step": "0000", "turn": "00000000"}, {}
    for line in Path(path).read_text(errors="replace").splitlines():
        for k, v in re.findall(r"\b(run|st|step|turn)=([0-9a-f]+)", line):
            if k != "run":
                now[k] = v
            elif int(v, 16) < 1 << 24:      # the hook's bss before it boots is not a run
                run = int(v, 16)
        x = (int(now["st"], 16), int(now["step"], 16), now["turn"])
        if x not in out.setdefault(run, []):
            out[run].append(x)
    return out


def alone_check(seen, owner):
    """(frames alone outside a menu or their player's turn, runs of a heat, those of them alone)."""
    own = lambda s: "".join("01" if k == s - 1 else "00" for k in range(4))                     # noqa: E731
    # the bytes flip inside a run, after its count: a console quick through it shows them at the next run's first read
    bad = [f for f, s in owner.items() if f in seen and not any(
        not st or step == 0xA and turn == own(s) for st, step, turn in seen[f] + seen.get(f + 1, [])[:1])]
    heat = [r for r, v in seen.items() if all(st and step == 0xA and turn.count("01") > 1 for st, step, turn in v)]
    return bad, heat, [r for r in heat if r in owner]


def main():
    out = Path(sys.argv[1])
    log = (out / "c1/current/mac/sbhelper.log").read_text(errors="replace")
    spans = [(int(s), int(a), int(b)) for s, a, b in
             re.findall(r"seat (\d+) \(\w+\) played its own pad for frames (\d+)-(\d+)", log)]
    owner = {f: s for s, a, b in spans for f in range(a, b + 1)}
    fails = 0
    for path in sorted(out.glob("c[1-4]/current/mac/watch.log")):
        seen = runs(path)
        if path.parts[-4] == "c1":
            seg = []
            for r in sorted(seen):
                for st, step, turn in seen[r]:
                    name = "front end" if not st else STEPS.get(step, "step %X" % step)
                    if not seg or seg[-1][:2] != [name, turn]:
                        seg.append([name, turn, r, r, set()])
                    seg[-1][3] = r
                    if r in owner:
                        seg[-1][4].add((owner[r], r))
            for name, turn, a, b, alone in seg:
                print("%6d-%-6d %-16s bytes %s  alone: %s" % (a, b, name, " ".join(re.findall("..", turn)), ", ".join(
                    "seat %d %d frames" % (s, sum(1 for x in alone if x[0] == s)) for s in sorted({x[0] for x in alone}))
                    or "-"))
        bad, heat, both = alone_check(seen, owner)
        fails += len(bad) + len(both)
        print("%s: %d frames alone (%d not sampled), %d outside a menu or its player's turn; %d runs of two or more "
              "competing, %d of them alone %s" % (path.parts[-4], len(owner), sum(f not in seen for f in owner), len(bad),
                                                  len(heat), len(both), sorted(bad + both)[:8] or ""))
    print("grants refused at their first run: %s" % ([(s, a) for s, a, b in spans if b < a] or "none"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
