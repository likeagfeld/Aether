#!/usr/bin/env python3
"""Does Saturn Bomberman leave Aether's in-game-reset stub whole until its player leaves? rig/returncheck.py's check on
this game's own harness (harness.py: the stock disc, the HARNESS=1 hook put in RAM once 0KRNL.BIN is in), since no
--plain disc of it exists: the stub's home and the guard are planted when the hook is armed, the default program plays
to a battle, then seat 1 holds A+B+C+Start.

  RIG=<kit> python3 homecheck.py STOCK.cue OUT [--hook build-harness/hook.bin] [--battle N]

--battle N: fields of battle before the leave (600). The verdict is rig/returncheck.py's: the guard entered, the home
summing to the seal there and whole for the 30 fields after.
Not covered: the release hook's UART (the harness hook has a RAM mailbox) and everything before 0KRNL.BIN loads: the
release disc's boot files and the switchboard, which puts the stub back before the game starts (sb/igrkeep.c); the stock
disc's own boot writes the whole home twice before that (the BIOS, then 0x002847D0).
"""

import argparse
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "rig"))
import harness as H  # noqa: E402
import lsharness as L  # noqa: E402
import returncheck as rc  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue")
    ap.add_argument("out")
    ap.add_argument("--hook")
    ap.add_argument("--battle", type=int, default=600)
    a = ap.parse_args()
    h = H.Harness(a.cue, a.out, 10, 4, (), a.hook)
    home = L.Home(h)
    plain = h.field

    def field(pads=None):
        plain(pads)
        home.tick()
    h.field = field
    while not h.armed:
        h.field()
    h.s.poke(0x06002800, L.IGR_HOME)
    h.s.poke(0x060003C0, L.IGR_CHECK)
    h.s.poke(0x0600026C, struct.pack(">I", 0x060003C0))
    home.plant()
    print("stub planted at field %d" % h.fields, flush=True)
    for w in (H.PROG[:H.PROG.index("s:battle ")] + "s:battle m:play w:%d s:leave" % a.battle).split():
        k, _, v = w.partition(":")
        if k == "p":
            h.press(*v.split("+"))
        elif k == "w":
            h.wait(int(v))
        elif k == "skip":
            while not h.s.peek(h.G + 12, 1)[0]:
                h.field()
            while h.s.peek(h.G + 12, 1)[0]:
                h.press("start")
            while h.s.peek(h.G, 1)[0]:
                h.field()
        elif k == "s":
            print("shot", h.s.shot(v + ".png"), json.dumps(h.state()), flush=True)
        elif k == "m":
            mode, _, seat = v.partition("@")
            for i in ([int(seat) - 1] if seat else range(1, 10)):
                h.modes[i] = mode
    t = h.fields
    while not home.left and h.fields - t < 1200:
        h.field({0: ["start", "a", "b", "c"]} if h.fields - t < 300 else None)
    if home.left:
        for _ in range(L.HOME_AFTER):       # the guard spins; nothing is sent
            h.s.run(1)
            h.fields += 1
            home.tick()
    d = dict(run=h.state()["run"], home=home.report())
    print(json.dumps(d), flush=True)
    ok, line = rc.judge(d)
    print("%s bomb: %s" % ("PASS" if ok else "FAIL", line))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
