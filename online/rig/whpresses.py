#!/usr/bin/env python3
"""Winter Heat, event by event: do the presses the active player drops or delays do anything in the game?

  whpresses.py RETAIL.cue OUT [--events 11] [--seats 2]

One Beetle console and rig/lsharness.py's helper; no active player is involved: the question is the game's. A first pass
plays 11 EVENT HEAT and writes every seat's pads, each turn's runs, and what is on screen at a turn's runs 0, 5 and 10. A
control plays the same pads again and keeps the game's state (lsharness WH_LOGIC less WH_NOISE and the pad tables) at
points with every pad up for 20 runs: they must repeat. Then the same pads again with, in every event:
  early    the new skier's A and B at its turn's runs 2 to 8
  waiting  every other seat's buttons and directions through the turn (never START, which pauses)
  over     every other seat's A and LEFT held from 8 runs before the turn's end to 6 after
A point that differs from the control's: those presses matter in that event, and the next pass leaves it and the ones
before it out. OUT/presses.json has it all."""

import argparse
import json
import subprocess
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

EVENTS = ("speed skiing", "ski jumping", "downhill", "short track", "skeleton", "slalom", "aerial", "bobsled",
          "speed skating", "snowboard", "cross-country")
MODES = ("early", "waiting", "over")
STATE, STEP, TURN = 0x060601B4, 0x060601B6, 0x060601F9      # rig/whactive.py's words
DELAY = 6
QUIET, SETTLED = 50, 20     # runs a new skier's pad stays up in the first pass; runs of no pad before a state is kept
PADS = ((0x06062D50, 0x06062DA0), (0x0606D4B4, 0x0606D4D4))      # the pads themselves, as the game keeps them
A, B, LEFT = 0x0400, 0x0100, 0x4000
KEYS = (0x0400, 0x0100, 0x0200, 0x8000, 0x4000, 0x2000, 0x1000, 0x0080, 0x0040, 0x0020, 0x0010, 0x0008)
SHOTS = (0, 5, 10)


class Quiet(Exception):
    pass


def turns_of(log, end):
    """[(event from 0, who competes, first run, last run)] from [(run, state, step, who)] changes."""
    out, event, inside = [], -1, False
    for k, (run, st, step, who) in enumerate(log):
        now = bool(st) and step == 0x0A
        event += now and not inside
        inside = now
        last = log[k + 1][0] - 1 if k + 1 < len(log) else end
        if now and who and last - run >= 60:
            out.append((event, tuple(who), run, last))
    return out


def extras(turns, mode, seats, events):
    """({seat: [(first frame, frames, pad)]}, [(point's run, event)]) of a mode in these events."""
    add, points = {}, []
    for event, who, a, b in turns:
        if event not in events or b - a < 200:
            continue
        others = [s for s in range(seats) if s not in who]
        if mode == "early":
            if len(who) != 1:
                continue
            add.setdefault(who[0], []).extend([(a + 2, 3, A), (a + 6, 3, B)])
            points.append((a + 9 + SETTLED, event))
        elif not others:
            continue
        elif mode == "waiting":
            for s in others:
                for k, at in enumerate(range(a + 60 + 3 * s, b - 2 * SETTLED - 4, 8)):
                    add.setdefault(s, []).append((at, 4, KEYS[k % len(KEYS)]))
            points.append((b - SETTLED, event))
        else:
            for s in others:
                add.setdefault(s, []).append((b - 8, 15, A | LEFT))
            points.append((b + 7 + SETTLED, event))
    return add, points


def pad_at(add, seat, frame):
    v = 0
    for first, n, pad in add.get(seat, ()):
        if first <= frame < first + n:
            v |= pad
    return v


class Pass:
    """One console played through once. table: the pads by (seat, frame), or None: made here from what the game shows."""

    def __init__(self, h, seats, table, base):
        self.h, self.seats, self.table, self.base = h, seats, table, base
        self.made, self.log, self.now, self.since = {}, [], (0, 0, ()), 0
        self.add = {}
        h.local = lambda run: self.pad(0, run + DELAY)
        h.bot = lambda frame, seat=1: self.pad(seat, frame)

    def pad(self, seat, frame):
        if self.table is not None:
            return self.table.get((seat, frame), 0) | pad_at(self.add, seat, frame)
        v = self.made[seat, frame] = self.play(seat, frame)
        return v

    def play(self, seat, frame):
        """The first pass: the competitors mash, a new one only after QUIET runs; between turns seat 1 taps A."""
        run, (st, step, who) = frame - DELAY, self.now
        if run < 400:
            return self.base(run, seat)
        if run - self.since < QUIET:
            return 0
        if st and step == 0x0A and who:
            return self.base(run, seat) & ~0x0800 if seat in who else 0
        return A if not seat and run % 40 < 4 else 0

    def look(self):
        p = self.h.s.peek
        st, step = (int.from_bytes(p(a, 2), "big") for a in (STATE, STEP))
        t = p(TURN, 4)
        run = self.h.state()["run"]
        now = (st, step, tuple(k for k in range(4) if t[k] == 1))
        if now != self.now:
            self.now, self.since = now, run
            self.log.append((run,) + now)
        return run

    def until(self, stop, each=lambda run: None):
        """Fields until stop(run)."""
        h, last, still = self.h, None, 0
        while True:
            run = self.look()
            each(run)
            if stop(run):
                return run
            h.field(None)
            still = 0 if run != last else still + 1
            last = run
            if still > 3600:
                raise Quiet("no step for %d fields at run %d" % (still, run))


def states(h, ranges, noise):
    """The game's state at a held step, the noise zeroed: a list of bytes per range."""
    out = []
    for lo, hi in ranges:
        b = bytearray(h.s.peek(lo, hi - lo))
        for nlo, nhi in noise:
            if nlo < hi and nhi > lo:
                b[max(nlo, lo) - lo:min(nhi, hi) - lo] = bytes(min(nhi, hi) - max(nlo, lo))
        out.append(bytes(b))
    return out


def differing(a, b, ranges, most=6):
    """Where two states differ, as spans of addresses."""
    spans, n = [], 0
    for (lo, _), x, y in zip(ranges, a, b):
        if x == y:
            continue
        for k in range(len(x)):
            if x[k] != y[k]:
                n += 1
                if spans and lo + k - spans[-1][1] <= 4:
                    spans[-1][1] = lo + k
                else:
                    spans.append([lo + k, lo + k])
    return n, ["%08X-%08X" % tuple(s) for s in spans[:most]]


def first_pass(p, events, shot):
    """Plays the events; (turns, the log, the shots [(event, who, run into the turn, name, black)])."""
    p.h.hold_at = set()
    left, inside, seen = [0], [False], set()
    shots = []

    def each(run):
        st, step, who = p.now
        now = bool(st) and step == 0x0A
        left[0] += inside[0] and not now
        inside[0] = now
        k = run - p.since
        if now and len(who) == 1 and k in SHOTS and (p.since, k) not in seen and run > 400:
            seen.add((p.since, k))
            name = "turn%06d_%d_plus%02d.png" % (p.since, who[0] + 1, k)
            shots.append((left[0], who[0], k, name, shot(name)))
    end = p.until(lambda run: left[0] >= events and run - p.since > 60, each)
    return turns_of(p.log, end), shots


def replay(h, p, add, points, keep, control=None, ranges=(), noise=()):
    """The table's pads with `add`; the state at each point kept (control None) or compared. Returns (point's run, event,
    bytes that differ, where) of the first difference, or None."""
    p.add = add
    due = dict(points)
    h.held, h.hold_at = {}, set(due)
    h.logic_hash = lambda: states(h, ranges, noise)
    found = []

    def check(run):
        for at in [x for x in h.held if h.held[x] is not None]:
            got, h.held[at] = h.held[at], None
            event = due.get(at)
            if event is None:
                raise Quiet("the hook held run %d, not a point" % at)
            if control is None:
                keep[at] = [zlib.compress(x, 1) for x in got]
            else:
                n, where = differing([zlib.decompress(x) for x in control[at]], got, ranges)
                if n:
                    found.append((at, event, n, where))
    last = max(due, default=0)
    p.until(lambda run: found or run > last + 4, check)
    missed = [x for x in due if x not in h.held and not found]
    if missed:
        raise Quiet("no state was held at runs %s" % missed[:6])
    return found[0] if found else None


def study(make, seats, events, base, shot, ranges, noise, say=print):
    """All the passes. make(): a fresh console, stepped to lockstep's start. The result, as presses.json holds it."""
    h = make()
    p = Pass(h, seats, None, base)
    turns, shots = first_pass(p, events, lambda name: shot(h, name))
    table = p.made
    say("first pass: %d turns in %d events" % (len(turns), events))
    out = dict(seats=seats, events=events, turns=turns, shots=shots, answers={}, control=None)
    all_events = {t[0] for t in turns}
    plans = {m: extras(turns, m, seats, all_events) for m in MODES}
    every = sorted({x for m in MODES for x in plans[m][1]})
    control = {}
    for pass_ in ("kept", "repeats"):
        h = make()
        got = replay(h, Pass(h, seats, table, base), {}, every, control, None if pass_ == "kept" else control, ranges, noise)
        if got:
            out["control"] = "the same pads gave another state at run %d (%s): nothing below can be told" % (got[0], got[3])
            say(out["control"])
            return out
    out["control"] = "%d points repeat" % len(every)
    say("control: " + out["control"])
    for m in MODES:
        rest = set(all_events)
        while True:
            add, points = extras(turns, m, seats, rest)
            if not points:
                break
            h = make()
            got = replay(h, Pass(h, seats, table, base), add, points, None, control, ranges, noise)
            upto = got[1] if got else max(rest) + 1
            for e in sorted({x[1] for x in points}):
                if e < upto:
                    out["answers"]["%s %d" % (m, e)] = ["does nothing", ""]
            if not got:
                break
            out["answers"]["%s %d" % (m, upto)] = ["matters", "run %d: %d bytes, %s" % (got[0], got[2], ", ".join(got[3]))]
            say("%s: matters in %s (run %d, %d bytes)" % (m, name(upto), got[0], got[2]))
            rest = {e for e in rest if e > upto}
    return out


def name(e):
    return EVENTS[e] if e < len(EVENTS) else "event %d" % (e + 1)


def table_text(out):
    """A line an event: each mode's answer, and what its turns' first runs show."""
    what = {"early": "a new skier's early press", "waiting": "a waiting player's buttons in the turn",
            "over": "... held over its end"}
    lines = ["control: %s" % out["control"]]
    for e in range(out["events"]):
        kinds = sorted({len(t[1]) for t in out["turns"] if t[0] == e})
        black = [s[4] for s in out["shots"] if s[0] == e]
        screen = "" if not black else "; screen at its turns' runs 0, 5, 10: %s" % (
            "black" if all(black) else "%d of %d shots not black" % (black.count(False), len(black)))
        got = ["%s %s%s" % (what[m], v[0], " (%s)" % v[1] if v[1] else "") for m in MODES
               for v in [out["answers"].get("%s %d" % (m, e))] if v]
        lines.append("%-14s %s: %s%s" % (name(e), "one at a time" if kinds == [1] else "together" if kinds else "no turn seen",
                                         "; ".join(got) or "nobody waits", screen))
    return lines


def verdict(d):
    """[(status, check, why)] for whsession.py: an answer is a PASS whichever it is; what could not be told, NOT SEEN."""
    f = Path(d) / "presses.json"
    if not f.is_file():
        return [("NOT SEEN", "the presses' answers", "no presses.json")]
    out = json.loads(f.read_text())
    ok = bool(out["control"]) and out["control"].endswith("repeat")
    v = [("PASS" if ok else "NOT SEEN", "the same pads give the same game", str(out["control"]))]
    for e in range(out["events"]):
        solo = any(t[0] == e and len(t[1]) == 1 for t in out["turns"])
        waits = any(t[0] == e and len(t[1]) < out["seats"] for t in out["turns"])
        for m, due in (("early", solo), ("waiting", waits), ("over", waits)):
            a = out["answers"].get("%s %d" % (m, e))
            if a or due:
                v.append(("PASS" if a else "NOT SEEN", "%s: %s" % (name(e), m), " ".join(a).strip() if a else "not told"))
        if not any(t[0] == e for t in out["turns"]):
            v.append(("NOT SEEN", "%s: its turns" % name(e), "none seen"))
    return v


def console(cue, out, seats):
    """The kit's side: lsharness's console, booted to lockstep's start."""
    import lsharness

    def make():
        h = lsharness.Harness("wh", cue, out, DELAY, seats=seats)
        while not h.armed:
            h.field(None)
            if h.fields > 20000:
                raise Quiet("never armed")
        return h

    def shot(h, name):
        from PIL import Image
        with Image.open(str(h.s.shot(name))) as im:
            return max(hi for _, hi in im.convert("RGB").getextrema()) < 16
    ranges, noise = lsharness.LOGIC["wh"]
    return make, shot, ranges, tuple(noise) + PADS, lsharness.wh_bits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue", help="Winter Heat (USA)'s own image")
    ap.add_argument("out")
    ap.add_argument("--events", type=int, default=11)
    ap.add_argument("--seats", type=int, default=2, choices=(2, 3, 4))
    ap.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if not a.inside:                    # the emulator core lives in the kit's own Python
        import lsharness
        from kit import kit
        out.mkdir(parents=True)
        cue = lsharness.plain_disc("wh", str(Path(a.cue).resolve()), str(out / "disc"))
        return subprocess.call([str(kit() / ".venv/bin/python"), str(Path(__file__).resolve()), cue, str(out), "--inside",
                                "--events", str(a.events), "--seats", str(a.seats)])
    make, shot, ranges, noise, base = console(a.cue, str(out), a.seats)
    got = study(make, a.seats, a.events, base, shot, ranges, noise, lambda m: print(m, flush=True))
    (out / "presses.json").write_text(json.dumps(got, indent=1))
    print("\n".join(table_text(got)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
