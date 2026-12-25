#!/usr/bin/env python3
"""DecAthlete on the Mac rig: two Beetle consoles, each with its own helper (rig/whactive.py's session, links and line).

  /usr/bin/python3 rig/daroom.py OUT --online DIR [--line 14400,15] [--mode adaptive] [--delay 7] [--events 2]
        [--loss PCT] [--worse BPS,MS] [--leave SEAT[,SEAT]] [--secs 1500]

Seat 1 takes the title, DECATHLON; both take an athlete; then whoever the game's own words say competes runs (A and C)
and jumps or throws (B) now and then, the other's pad rests. It ends once --events events are over; --leave: those seats
then hold A+B+C+START in turn, and each must say HELLO again (its disc's room screen). OUT/report.json as whactive.py's."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sym = HERE.parent / "patches/decathlete/build/hook.sym"
src = (HERE / "whactive.py").read_text().replace("patches/winter-heat/build/hook.sym", "patches/decathlete/build/hook.sym")
ns = {"__name__": "whactive", "__file__": str(HERE / "whactive.py")}
exec(compile(src, str(HERE / "whactive.py"), "exec"), ns)
S = re.search(r"^(\w+) \w _S$", sym.read_text(), re.M).group(1).upper()
MODE, STEP, EVENT, TRY = "0604C9FC", "0604C9FE", "0604C4FE", "0604C500"
TRACK = (0, 4, 5, 9)
ns.update(S_RUN=S, S_STALLS="%08X" % (int(S, 16) + 20), TURN=TRY, CURSOR=EVENT, OPT="06046D14", STATE=MODE, STEP=STEP,
          SCREEN=EVENT, PAD_HIST=0x0604C598)
peek = ns["peek"]


class Player(ns["Player"]):
    def words(self):
        w = peek(self.ctl, EVENT, 4), peek(self.ctl, MODE, 4)
        return None if None in w else (int(w[0][:4], 16), int(w[0][4:], 16), int(w[1][:4], 16), int(w[1][4:], 16))

    def who(self):
        """The seats competing now, by our own game; None outside an event."""
        w = self.words()
        if not w or w[2] != 1 or w[3] != 9:
            return None
        return (0, 1) if w[0] in TRACK else (w[1] >> 1 & 1,)

    def run(self):
        a, rig, n, joined = self.a, self.rig, 0, False
        while self.run_now() < 40:
            time.sleep(0.5)
        while not rig["stop"].is_set():
            w, t = self.words(), self.who()
            if w is None:
                time.sleep(0.3)
                continue
            if t is None:
                if self.seat == 0:
                    if w[2] == 1 and not rig.get("begun") and rig.setdefault("wait", time.monotonic() + 25) > time.monotonic() \
                            and int(peek(self.ctl, "06046ED0", 1) or "80", 16) < 0x80:
                        time.sleep(0.5)     # player 2 has not joined yet
                        continue
                    rig["over"] = max(rig.get("over", 0), w[0] + (rig.get("last") is True) if rig.get("begun") else 0)
                    self.hold("START" if w[2] == 0 else "A", 6)
                    time.sleep(1.2)
                elif w[2] == 1 and not rig.get("begun"):
                    self.hold("A" if joined else "START", 6)
                    joined = not joined
                    time.sleep(1.5)
                else:
                    time.sleep(0.5)
                continue
            rig["begun"], rig["last"] = True, w[0] == 9
            if self.seat in t:
                n += 1
                self.own += 1
                rig["own"] += 1
                self.hold("B" if n % 23 == 0 else "A" if n % 2 else "C", 12 if n % 23 == 0 else 3)
            else:
                time.sleep(0.2)


def events_over(rig, n):
    if rig.get("over", 0) < n:
        return False
    hellos = lambda k: (Path(sys.argv[1]) / ("c%d" % k) / "current/mac/sbhelper.log").read_text(errors="replace").count("HELLO ver")
    ns["shots"](rig, "before")
    for k in LEAVE:
        n, t = hellos(k), time.monotonic()
        ns["say"]("seat %d holds A+B+C+START at run %d" % (k, rig["players"][k - 1].run_now()))
        rig["players"][k - 1].hold("A+B+C+START", 60)
        while hellos(k) == n and time.monotonic() - t < 60:
            time.sleep(0.5)
        ns["say"]("seat %d: %s" % (k, "its room screen again after %.1f s" % (time.monotonic() - t) if hellos(k) > n
                                   else "NOT back in 60 s"))
        time.sleep(4)
        ns["shots"](rig, "after%d" % k)
    return True


ns.update(Player=Player, events_over=events_over)
LEAVE = ()
if "--leave" in sys.argv:
    i = sys.argv.index("--leave")
    LEAVE = tuple(int(x) for x in sys.argv[i + 1].split(","))
    del sys.argv[i:i + 2]
if "--boot" not in sys.argv:
    sys.argv += ["--boot", "Decathlete (Aether)"]
if "--presses" not in sys.argv:
    sys.argv += ["--presses", "1000000"]
sys.exit(ns["main"]())
