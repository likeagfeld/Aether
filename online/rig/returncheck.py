#!/usr/bin/env python3
"""Does a port leave Aether's in-game-reset stub whole until its player leaves? One console's session in Beetle
(lsharness.py --home --uart: the RELEASE hook, the modem's UART in the core) with the stub's home 0x06002800-0x06002D47
and the guard 0x060003C0-0x060003FF planted at the boot, then A+B+C+Start.

  RIG=<kit> python3 returncheck.py GAME PLAIN.cue OUT --bdir BUILD --runs N [lsharness options]

It passes only when the leave entered the guard, the home summed to the seal there ("STUB") and it stayed whole for the
30 fields after (the real stub runs from the home: a second CPU still writing there would break it under it). A home
the game broke ("SRES": the guard's plain reset, the call lost), a guard never entered (no mark) and a run that never
armed all fail.
PLAIN.cue is a --plain disc with BUILD/hook.bin (the release build). The kit's core needs rig/beetle-uart.patch.
The runs reached are printed with the verdict: a load not reached is not covered.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def judge(d):
    """(passed, one line) of lsharness's summary."""
    h = d.get("home")
    if not h:
        return False, "no home report: the session never armed or the rig failed"
    at = "left at run %s, field %s" % (h.get("left_run"), h.get("left_field"))
    late = sorted(h["writers"], key=lambda w: w.get("last", w["field"]))[-4:]       # the four that wrote last
    who = "; ".join("%(pc)s (PR %(pr)s) %(lo)s-%(hi)s from run %(run)s field %(field)s" % w
                    for w in h["writers"] if w in late)
    if not h.get("planted"):
        return False, "the stub was never planted"
    if h["mark"] is None:
        return False, "%s: the guard was not entered (guard whole: %s)" % (at, h["guard_ok"])
    if h["mark"] != "STUB":
        return False, "%s: the home sums to %s, not FFFFFFA5: plain reset, the call lost. Written by %s" % (at, h["sum"], who)
    if h.get("after_broken") or not h.get("after"):
        return False, "%s: sealed at the guard, then broken in %s of the %s fields after. Written by %s" % (
            at, h.get("after_broken"), h.get("after"), who)
    return True, "%s: sealed, and whole %d fields after%s" % (at, h["after"], "" if h["first_break"] is None else
                                                              " (broken in play by %s, put back at the leave)" % who)


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    args = sys.argv[1:]
    if "--local-abcs-at" not in args:
        n = int(args[args.index("--runs") + 1]) if "--runs" in args else 3000
        args += ["--local-abcs-at", str(n - 60)]
    r = subprocess.run([sys.executable, str(HERE / "lsharness.py")] + args + ["--home", "--uart"],
                       capture_output=True, text=True)
    last = [x for x in r.stdout.splitlines() if x.startswith("{")]
    ok, line = judge(json.loads(last[-1]) if last else {})
    if not last:
        line += "\n" + r.stdout[-1500:] + r.stderr[-1500:]
    print("%s %s: %s" % ("PASS" if ok else "FAIL", args[0], line))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
