#!/usr/bin/env python3
"""PASS, FAIL or NOT SEEN for each thing a rig/whactive.py session of Winter Heat's active player must show.

  whverdict.py SESSION [--kind turns|skier|waiter] [--game HEX]

turns: ski jumping played through, the turn changing both ways, both pads in the menus first. skier: seat 2 leaves in a turn of its own. waiter: seat
2 leaves in a turn of seat 1's. SESSION holds cN/current/mac/ or cN/ with sbhelper.log and watch.log. Turns are read
from the consoles' RAM (watch.log) and grants from the host's log, so one cannot vouch for the other. A check whose
evidence is missing is NOT SEEN, never PASS. Exit 0: every check passed; 1: one failed; 2: none failed, one not seen;
5: the Mac was too slow (SLOW): the times measured are not the game's, run it again.
census: the turns' checks over every event reached, and a table of each: SGL's fields a frame and the runs a second."""

import argparse
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
import whactive_report as rep  # noqa: E402
import whturns  # noqa: E402

PASS, FAIL, UNSEEN, SLOW = "PASS", "FAIL", "NOT SEEN", "SLOW"
TAP_MS, PAUSE_MS = 100, 400     # Mac rig, line 14400,15: 44-58 ms and 171-208 ms measured; through the host 200+ ms
CARRY_S = 12.0                  # sbhelper.py LS_LEAVE_HOLD_S 8 and the load around it
FPS = 27.0                      # an event is 30 runs/s; under this the bench is slow and the times above are not the game's
TURN_RUNS = 60                  # the bytes show for up to 18 runs of the next event: shorter is no turn
END_WHYS = ("its game ended the turn", "the turn changed")
TIMED = ("pause at a change of skier", "skier's press to action")
KINDS = ("turns", "skier", "waiter", "census")
EVENTS = ("speed skiing", "ski jumping", "downhill", "short track", "skeleton", "slalom", "aerial", "bobsled",
          "speed skating", "snowboard", "cross-country")


def find(out, i, name):
    for p in (out / ("c%d" % i) / "current/mac" / name, out / ("c%d" % i) / name):
        if p.is_file():
            return p
    return None


def stamp(line):
    try:
        return time.mktime(time.strptime(line[:19], "%Y-%m-%d %H:%M:%S")) + int(line[20:23]) / 1000.0
    except ValueError:
        return None


class Clip:
    """A watch.log's lines from t0 to t1 (epoch s, None: open), the words as they stood at t0 put on the first: outside
    its session a console's memory and pads are not the session's."""

    def __init__(self, path, t0, t1):
        was, out = {}, []
        for line in path.read_text(errors="replace").splitlines():
            w = line.split()
            try:
                t = float(w[0])
            except (IndexError, ValueError):
                continue
            if t0 is not None and t < t0:
                was.update(x.split("=", 1) for x in w[3:] if "=" in x)
                continue
            if t1 is not None and t > t1:
                break
            if was:
                was.update(x.split("=", 1) for x in w[3:] if "=" in x)
                line, was = " ".join(w[:3] + ["%s=%s" % kv for kv in sorted(was.items())]), {}
            out.append(line)
        self.text = "\n".join(out)

    def read_text(self, errors=None):
        return self.text


def span(log):
    """When this helper's Saturn was in the session: (GO, its player's leave or the session's end), None: not said."""
    def at(pat):
        m = re.search(r"^.*(?:%s)" % pat, log, re.M)
        return stamp(m.group(0)) if m else None
    ends = [t for t in (at("our player pressed A\\+B\\+C\\+Start"), at("our player leaves;"), at(r"lockstep \w+ ended \("))
            if t is not None]
    return at("our Saturn said GO"), min(ends) if ends else None


def turns_of(seen):
    """[(seat, first run, last run)] of the event's turns of one player, and the runs its event step was left at."""
    turns, left, was = [], [], False
    for r in sorted(seen):
        for st, step, turn in seen[r]:
            now = st and step == 0xA
            if was and not now:
                left.append(r)
            was = now
            who = [k + 1 for k in range(4) if turn[2 * k:2 * k + 2] == "01"] if now else []
            if len(who) != 1:
                continue
            if turns and turns[-1][0] == who[0] and r - turns[-1][2] <= 2:
                turns[-1][2] = r
            else:
                turns.append([who[0], r, r])
    return [tuple(t) for t in turns if t[2] - t[1] >= TURN_RUNS], left


def pads(path, seats=2):
    """(when this console's own button went down in a menu [(t, run)], per seat the same of the pad word its game reads, None: not watched)."""
    own, read, held, run, st = [], [None] * seats, False, None, None
    down = [False] * seats
    for line in path.read_text(errors="replace").splitlines():
        w = line.split()
        try:
            t, b = float(w[0]), int(w[2], 16)
        except (IndexError, ValueError):
            continue
        kv = dict(x.split("=", 1) for x in w[3:] if "=" in x)
        if "run" in kv and int(kv["run"], 16) < 1 << 24:
            run = int(kv["run"], 16)
        st = kv.get("st", st)
        for k in range(seats):
            if "p%d" % (k + 1) in kv and read[k] is None:
                read[k] = []
        if run is None:
            continue
        if b and not held and st == "0000":
            own.append((t, run))
        held = bool(b)
        for k in range(seats):
            if "p%d" % (k + 1) in kv:
                now = int(kv["p%d" % (k + 1)], 16) != 0xFFFF
                if now and not down[k]:
                    read[k].append((t, run))
                down[k] = now
    return own, read


class Session:
    def __init__(self, out):
        self.out = out = Path(out)
        self.logs = [p.read_text(errors="replace") if p else "" for p in (find(out, i, "sbhelper.log") for i in (1, 2))]
        paths = [find(out, i, "watch.log") for i in (1, 2)]
        paths = [p and Clip(p, *span(t)) for p, t in zip(paths, self.logs)]
        self.watch = paths[0]
        self.cons = [rep.watch(p, 2) if p else ({}, [], [[], []], [], [], [], []) for p in paths]
        self.seen = [whturns.runs(p) if p else {} for p in paths]
        host = self.logs[0]
        self.spans = [(int(s), int(a), int(b), why) for s, a, b, why in re.findall(
            r"seat (\d+) \(\w+\) played its own pad for frames (\d+)-(\d+) \(([^)]*)\)", host)]
        self.began = [(int(s), int(a)) for s, a in re.findall(
            r"seat (\d+) \(\w+\) plays its own pad at once from frame (\d+)", host)]
        self.pads = [pads(p) if p else ([], [None, None]) for p in paths]
        self.turns, self.left = turns_of(self.seen[0])
        self.owner = {f: s for s, a, b, _ in self.spans for f in range(a, b + 1)}

    def in_event(self, run):
        """Whether seat 1's game was in an event there; None: not sampled."""
        v = self.seen[0].get(run)
        return None if not v else any(st and step == 0xA for st, step, _ in v)

    def presses(self, want):
        """(ms to the game's pad, unanswered) of the measured presses the seat played alone that want(turn, menu)."""
        ms, none = [], 0
        for i, c in enumerate(self.cons):
            for t, run, turn, menu in c[1]:
                if not want(i, turn, menu) or self.owner.get(run) != i + 1 or rep.bucket(rep.rate(c[0], run)) == "load":
                    continue
                r = next((ht for ht, _, _ in c[2][i] if ht >= t), None)
                if r is None or r - t > 1.5:
                    none += 1
                else:
                    ms.append((r - t) * 1000)
        return ms, none


def limit(name, values, top, unit="ms", least=1, note=""):
    if len(values) < least:
        return UNSEEN, name, "%d measured, %d wanted%s" % (len(values), least, note)
    m, w = statistics.median(values), max(values)
    return PASS if m <= top else FAIL, name, "median %.0f, worst %.0f %s over %d (limit: median %d)%s" % (
        m, w, unit, len(values), top, note)


def verdict(out, kind="turns", game=None):
    s, v = Session(out), []
    add = lambda st, name, why="": v.append((st, name, why))       # noqa: E731
    host, guest = s.logs
    leaves = kind in ("skier", "waiter")

    go = ["our Saturn said GO" in t for t in s.logs]
    add(PASS if all(go) else UNSEEN, "both consoles started", "GO in the log of c1 %s, c2 %s" % tuple(go))
    ids = [set(re.findall(r"session file \S+: game (\w{8})", t)) for t in s.logs]
    if game:
        add(UNSEEN if not all(ids) else PASS if all(i == {game} for i in ids) else FAIL, "the test disc on both",
            "want %s, saw %s" % (game, " / ".join(",".join(sorted(i)) or "none" for i in ids)))
    err = [n + 1 for n, t in enumerate(s.logs) if "Traceback" in t]
    add(UNSEEN if not all(s.logs) else FAIL if err else PASS, "no helper error",
        "a traceback in c%s" % err if err else "no traceback in either log")

    d = re.findall(r"; desyncs (\d+)", host)
    split = re.findall(r"checks first differed: ([^;\n]*)", host)
    parts = [p for p in (split[-1].split(", ") if split else []) if not p.endswith(" -")]
    add(UNSEEN if not d else FAIL if any(int(x) for x in d) or parts else PASS, "no desync",
        "%s in the host's last count%s" % (d[-1] if d else "none", "; first differed: %s" % parts if parts else ""))
    dig = [dict((int(a), h) for a, h in re.findall(r"bundles 0-(\d+) digest (\w+)", t)) for t in s.logs]
    both = sorted(set(dig[0]) & set(dig[1]))
    odd = [f for f in both if dig[0][f] != dig[1][f]]
    last = min((max(c[0]) for c in s.cons if c[0]), default=0)
    st = FAIL if odd else UNSEEN if not both or both[-1] < last - 1300 else PASS
    add(st, "bundle digests equal", "first differ at 0-%d" % odd[0] if odd else "last common 0-%s of about %d runs, %d "
        "compared" % (both[-1] if both else "none", last, len(both)))
    bad = [re.findall(r"(\d+) bad packets.*?rx errors (\d+)", t) for t in s.logs]
    add(UNSEEN if not all(bad) else FAIL if any(int(x) for b in bad for x in b[-1]) else PASS, "no bad packets",
        "bad packets, rx errors: %s" % " | ".join("c%d %s" % (i + 1, "/".join(b[-1]) if b else "?")
                                                  for i, b in enumerate(bad)))

    # the turns the game showed against the stretches the host granted
    gone = re.search(r"^(.*)seat 2 \(\w+\): left \(.*?at frame (\d+); it plays on as an idle pad", host, re.M)
    gone = int(gone.group(2)) if gone else None
    cut = max(s.cons[1][0], default=None) if leaves and gone is not None else None      # where seat 2's console stopped
    lines, miss, judged = [], [], 0
    for seat, a, b in s.turns:
        if leaves and seat == 2 and gone is not None and b >= gone:
            if a >= gone:
                continue                    # its console has left: nobody is there to play it
            b = gone - 1
        judged += 1
        n = sum(1 for f in range(a, b + 1) if s.owner.get(f) == seat)
        mine = [x for x in s.spans if x[0] == seat and x[1] <= b and x[2] >= a]
        why = mine[-1][3] if mine else "still open" if (seat, s.began[-1][1] if s.began else 0) in s.began and \
            s.began and s.began[-1][0] == seat and a - 5 <= s.began[-1][1] <= b else "no grant"
        lines.append("seat %d runs %d-%d: %d of %d alone, %s" % (seat, a, b, n, b - a + 1, why))
        at_end = b >= max(s.seen[0]) - 5 or why == "still open"
        ok = why in END_WHYS or leaves and why in ("its console is gone", "a waiting player's START")
        hit = leaves and cut is not None and a <= cut <= b      # the leave's own START may end this one early
        if not at_end and (n < 0.8 * (b - a + 1) and not hit or not ok):
            miss.append(lines[-1])
    add(UNSEEN if not judged else FAIL if miss else PASS, "every turn granted and closed",
        "; ".join(miss or lines) or "the consoles' RAM shows no turn of one player")
    opened = len(s.began) - len(s.spans)
    add(UNSEEN if not s.began else PASS if opened in (0, 1) else FAIL, "each grant closes",
        "%d opened, %d closed" % (len(s.began), len(s.spans)))
    checks = [whturns.alone_check(x, s.owner) for x in s.seen]
    wrong = sorted({f for b, _, h in checks for f in b + h})
    heats = [len(h) for _, h, _ in checks]
    stepped = any(st and step for x in s.seen for q in x.values() for st, step, _ in q)      # the step word was watched
    add(FAIL if wrong and stepped else UNSEEN if not s.owner or not all(s.seen) or not all(heats) else PASS,
        "no grant outside a turn",
        "%d frames alone, %d wrong %s; %s runs of a heat, none alone" % (len(s.owner), len(wrong), wrong[:6] or "",
                                                                       "/".join(map(str, heats))))
    refused = [(seat, a, b) for seat, a, b, _ in s.spans if b < a]
    inside = [x for x in refused if s.in_event(x[1]) is not False]
    add(UNSEEN if not s.began else FAIL if inside else PASS, "no grant refused in an event",
        "refused: %s" % (", ".join("seat %d %d-%d%s" % (x + (" (event)" if x in inside else " (menu)",))
                                   for x in refused) or "none"))

    ev = [x for x in s.spans if x[2] >= x[1] and any(x[0] == t[0] and x[1] <= t[2] and x[2] >= t[1] for t in s.turns)]
    changes = [(p, q) for p, q in zip(ev, ev[1:]) if p[0] != q[0] and q[1] - p[2] < 300]
    ways = {(p[0], q[0]) for p, q in changes}
    if not leaves:
        add(PASS if {(1, 2), (2, 1)} <= ways else UNSEEN, "the turn changed both ways",
            "seen: %s" % (", ".join("%d to %d" % w for w in sorted(ways)) or "none"))
        done = len(s.turns) >= 4 and any(x > s.turns[3][2] for x in s.left)
        add(PASS if done and [t[0] for t in s.turns[:4]] == [1, 2, 1, 2] else UNSEEN, "ski jumping played through",
            "turns of seats %s; the event left at runs %s" % ([t[0] for t in s.turns], s.left))
    if not leaves:
        pause = [g for g in (rep.gap(s.cons, p[0] - 1, p[2] - 5, p[2] + 40) for p, _ in changes) if g is not None]
        add(*limit("pause at a change of skier", pause, PAUSE_MS, least=max(1, min(2, len(changes)))))
    ms, none = s.presses(lambda i, turn, menu: turn == [i])
    add(*limit("skier's press to action", ms, TAP_MS, least=5, note="; %d with no reaction" % none))
    menu_checks(s, 8 if kind in ("turns", "census") else 0, add)
    fps = [x for x in (rep.rate(s.cons[t[0] - 1][0], r) for t in s.turns for r in range(t[1] + 40, t[2] - 10, 20)) if x]
    fps = statistics.median(fps) if fps else None
    slow = fps is not None and fps < FPS
    add(UNSEEN if fps is None else SLOW if slow else PASS, "the bench kept full speed", "median %s runs/s in turns (30 is "
        "full)%s" % ("?" if fps is None else "%.1f" % fps, ": under %d the times measured are the Mac's, not the game's: "
                     "run again" % FPS if slow else ""))
    if kind == "census":
        got = census(s.watch)
        add(UNSEEN if len(got) < len(EVENTS) or any(None in f for _, _, f, _ in got) else PASS, "every event counted",
            "%d of %d, fields a frame %s" % (len(got), len(EVENTS), sorted({k for _, _, f, _ in got for k in f}, key=str)))
    if leaves:
        leave_checks(s, kind, gone, cut, add)
    if slow:
        v = [(SLOW, name, why) if name in TIMED and st in (PASS, FAIL) or name == "seat 1 carried on" and st == FAIL else
             (st, name, why) for st, name, why in v]
    return v


def menu_checks(s, least, add):
    """The menus: nobody is let play alone there, and the game reads every press of either pad once."""
    menu = {r for r, v in s.seen[0].items() if all(not st for st, _, _ in v)}
    given = [(seat, a) for seat, a in s.began if a in menu]
    add(FAIL if given else PASS if menu else UNSEEN, "no grant in a menu", "%d runs of menus, grants there: %s" % (
        len(menu), given[:6] or "none"))
    pick = min((r for r in s.seen[0] if r not in menu and r > 60), default=None)       # the event's mode was picked
    for seat in (1, 2):
        made = [x for x in s.pads[seat - 1][0] if pick is None or x[1] < pick - 60]
        after = [x[1] for x in s.pads[seat - 1][0] if made and x[1] > made[-1][1]]      # the pick itself: not counted
        word = s.pads[0][1][seat - 1]
        got = [x for x in word or () if made and made[0][1] <= x[1] <= min(after[:1] + [made[-1][1] + 60])]
        name = "seat %d's menu presses each read once" % seat
        if word is None or len(made) < max(least, 1):
            if least or word is not None and made:
                add(UNSEEN, name, "%d made, %d wanted; its pad word %s" % (
                    len(made), least, "not watched" if word is None else "watched"))
            continue
        lag = [(g[0] - m[0]) * 1000 for m, g in zip(made, got)] if len(made) == len(got) else []
        add(PASS if len(made) == len(got) else FAIL, name, "%d made, %d read%s" % (len(made), len(got), (
            "; median %.0f, worst %.0f ms to seat 1's game" % (statistics.median(lag), max(lag))) if lag else ""))


def census(path):
    """[(event, runs, {fields a frame: runs}, runs/s: median, least, most over whole seconds)] by seat 1's console."""
    rows, run, st, step, fpf, was = [], None, "0000", "0000", None, False
    for line in path.read_text(errors="replace").splitlines() if path else ():
        w = line.split()
        kv = dict(x.split("=", 1) for x in w[3:] if "=" in x)
        st, step, fpf = kv.get("st", st), kv.get("step", step), kv.get("fpf", fpf)
        now = st != "0000" and step == "000a"
        if now and not was:
            rows.append([[], {}])
        was = now
        if "run" in kv and int(kv["run"], 16) < 1 << 24:
            run = int(kv["run"], 16)
            if now:
                rows[-1][0].append((float(w[0]), run))
                rows[-1][1][fpf] = rows[-1][1].get(fpf, 0) + 1
    out = []
    for n, (runs, fields) in enumerate(rows):
        fps, t0 = [], runs[0] if runs else None
        for t, k in runs:
            if t - t0[0] >= 1.0:
                fps.append((k - t0[1]) / (t - t0[0]))
                t0 = (t, k)
        if fps:
            out.append((EVENTS[n] if n < len(EVENTS) else "event %d" % (n + 1), (runs[0][1], runs[-1][1]), fields,
                        (statistics.median(fps), min(fps), max(fps))))
    return out


def census_text(out):
    """The census of a session's folder, a line an event."""
    lines = ["%-14s runs %6d-%-6d fields a frame %-28s runs/s median %.1f, least %.1f, most %.1f" % (
        (name,) + runs + (", ".join("%s: %d runs" % (int(k, 16) if k else "?", n) for k, n in sorted(
            fields.items(), key=lambda x: -x[1])),) + fps) for name, runs, fields, fps in census(find(Path(out), 1, "watch.log"))]
    return lines + ["%d of %d events reached" % (len(lines), len(EVENTS))]


def leave_checks(s, kind, gone, cut, add):
    host, guest = s.logs
    said = "our player leaves; the others play on" in guest
    add(PASS if said and gone is not None else UNSEEN, "seat 2 left the game",
        "its helper: %s; the host: %s" % ("said so" if said else "nothing", "at frame %d" % gone if gone is not None else "nothing"))
    who = 2 if kind == "skier" else 1
    if gone is not None:                # it stops up to LS_LEAVE_HOLD_S before the host says so
        cut = gone if cut is None else cut
        turn = next((t for t in s.turns if t[0] == who and t[1] + 5 <= min(cut, gone) and t[2] >= min(cut, gone) - 5), None)
        add(PASS if turn else UNSEEN, "it left in the middle of seat %d's turn" % who,
            "it stopped at run %d; the turn: %s" % (cut, "runs %d-%d" % turn[1:] if turn else "not one of seat %d's" % who))
    else:
        add(UNSEEN, "it left in the middle of seat %d's turn" % who, "no leave")
    runs = s.cons[0][0]
    after = [r for r in runs if gone is not None and r >= gone]
    if gone is None or not runs:
        add(UNSEEN, "seat 1 carried on", "no leave")
        add(UNSEEN, "seat 1's presses still reach its game", "no leave")
        return
    lo, hi = min(cut, gone) - 10, gone + 60
    ts = sorted((r, t) for r, t in runs.items() if lo <= r <= hi)
    still = max((b[1] - a[1] for a, b in zip(ts, ts[1:])), default=None)
    add(UNSEEN if still is None else FAIL if len(after) < 300 or still > CARRY_S else PASS, "seat 1 carried on",
        "stood still %s s (limit %.0f), then %d runs more" % ("?" if still is None else "%.1f" % still, CARRY_S,
                                                              len(after)))
    pads = [r for _, r, w in s.cons[0][2][0] if r > gone + 60 and not w.startswith("cur")]
    downs = [r for r in s.cons[0][5] if r > gone + 60]
    add(UNSEEN if not downs else PASS if pads else FAIL, "seat 1's presses still reach its game",
        "%d presses after it, %d changes of its pad in the game" % (len(downs), len(pads)))


def show(v):
    for st, name, why in v:
        print("%-8s  %-38s %s" % (st, name, why[:600]))
    n = [sum(x[0] == st for x in v) for st in (PASS, FAIL, UNSEEN, SLOW)]
    print("%d PASS, %d FAIL, %d NOT SEEN, %d SLOW%s" % (tuple(n) + (": run again" if n[3] else "",)))
    return 1 if n[1] else 5 if n[3] else 2 if n[2] or not v else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session")
    ap.add_argument("--kind", choices=KINDS, default="turns")
    ap.add_argument("--game", help="the match id both helpers must have started")
    a = ap.parse_args()
    if a.kind == "census":
        print("\n".join(census_text(a.session)))
    return show(verdict(a.session, a.kind, a.game))


if __name__ == "__main__":
    sys.exit(main())
