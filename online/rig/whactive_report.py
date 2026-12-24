#!/usr/bin/env python3
"""rig/whactive.py's OUT as tables.

  /usr/bin/python3 rig/whactive_report.py OUT

A press is the frame a console's watch.log first shows a button held after half a second with none (a mash's presses
are not measured); its reaction the first change after it of that
player's pad history in that console's RAM (runs by that console's own run at each; ms by the logs' clock). Presses are
grouped by what the game showed then (one competing, two or more, none), by whether the run was in a stretch the
host's log says that seat played alone, and by the step rate around it (under 15 runs a second: a load, where the game
steps for nobody). Per stretch: how long each console stood still at its start and after its end while another console
moved (the longest step there past the shortest any console took for the same run, so a load both sat through is not
counted), how far behind the skier's console the others played the same run, each console's stalls in it, and the skier's taps outside loads
that got no reaction. Then the pad history's changes by run, compared across the
consoles, and the helpers' digests and desync counts. "?" is unknown, never 0."""

import argparse
import json
import statistics
import sys
from pathlib import Path


def watch(path, seats):
    """run -> first time seen; presses [(time, run, turn, menu)]; per player the history's changes [(time, run,
    value)]; the hook's stall count at each change [(run, count)]."""
    t_run, presses, hist, run, turn, held, stalls = {}, [], [[] for _ in range(seats)], None, None, False, []
    downs = []                          # the run of every press, a mash's too
    p1 = []                             # when seat 1's pad word in SGL's record changed (the hook fills it each step)
    st = scr = None                     # the game's state word (0: the front end) and the screen there
    up_t, flips = 0.0, []               # when the pad was last let go; (run, who competes) at each change
    for line in path.read_text(errors="replace").splitlines():
        w = line.split()
        try:
            t, b = float(w[0]), int(w[2], 16)
        except (IndexError, ValueError):
            continue
        kv = dict(x.split("=", 1) for x in w[3:] if "=" in x)
        if "run" in kv and int(kv["run"], 16) < 1 << 24:
            run = int(kv["run"], 16)
            t_run.setdefault(run, t)
        if "turn" in kv and run is not None:
            flips.append((run, [k for k in range(4) if kv["turn"][2 * k:2 * k + 2] == "01"]))
        turn = kv.get("turn", turn)
        if "stalls" in kv and run is not None:
            stalls.append((run, int(kv["stalls"], 16)))
        for k in range(seats):
            if "h%d" % (k + 1) in kv and run is not None:
                hist[k].append((t, run, kv["h%d" % (k + 1)]))
        st, scr = kv.get("st", st), kv.get("scr", scr)
        if "p1" in kv:
            p1.append(t)
        for k in ("cur", "opt", "scr", "st"):         # a menu's cursor is any pad's: the history holds no direction
            if k in kv and run is not None:
                for h in hist:
                    h.append((t, run, "cur" + k + kv[k]))
        if b and not held and run is not None and turn is not None and t - up_t >= 0.5:    # not a mash's
            presses.append((t, run, [k for k in range(4) if turn[2 * k:2 * k + 2] == "01"],
                            MENUS.get(scr, "front end") if st == "0000" else None))
        if b and not held and run is not None:
            downs.append(run)
        if held and not b:
            up_t = t
        held = bool(b)
    return t_run, presses, hist, stalls, flips, downs, p1


MENUS = {"0012": "main menu", "0014": "option menu"}


def stalled(stalls, x, y):
    """The stalls counted in runs [x, y], or None."""
    v = [n for run, n in stalls if x <= run <= y]
    before = [n for run, n in stalls if run < x]
    return (v[-1] - (before[-1] if before else v[0])) & 0xFFFF if v else 0 if before else None


def rate(t_run, run):
    a, b = t_run.get(run - 10), t_run.get(run + 10)
    return 20 / (b - a) if a is not None and b is not None and b > a else None


def med(v, fmt="%.0f"):
    return "?" if not v else "/".join(fmt % x for x in (statistics.median(v), max(v)))


def gap(cons, i, lo, hi):
    """Console i's longest step in runs [lo, hi) past the shortest any console took for that run or a neighbour (the
    watch can put a load one run off between two consoles), ms, or None."""
    step = lambda c, r: c[0][r + 1] - c[0][r] if r in c[0] and r + 1 in c[0] else None      # noqa: E731
    near = lambda c, r: max(step(c, q) or 0.0 for q in (r - 1, r, r + 1))                   # noqa: E731
    g = [step(cons[i], r) - min(near(c, r) for c in cons) for r in range(lo, hi)
         if all(step(c, r) is not None for c in cons)]
    return max(max(g), 0.0) * 1000 if len(g) > 3 else None


def bucket(fps):
    return "?" if fps is None else "load" if fps < 15 else "30/s" if fps < 45 else "60/s"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    a = ap.parse_args()
    out = Path(a.out)
    rep = json.loads((out / "report.json").read_text())
    n = rep["seats"]
    cons = [watch(sorted((out / ("c%d" % (i + 1))).glob("run-*/mac/watch.log"))[-1], n) for i in range(n)]
    spans = [(int(s) - 1, int(x), int(y), why) for s, x, y, why in rep["c1"]["local"]]
    spans += [(int(s) - 1, int(x), 1 << 30, "the session ended") for s, x in rep["c1"].get("began", [])[len(spans):]]
    print("line %s%s, %s, start delay %d, %d seats, helper %s" % (
        rep["line"], " then %s" % rep["worse"] if rep.get("worse") else "", rep["mode"], rep["delay"], n,
        rep.get("helper") or "this tree's"))
    print("digests %s; desyncs %s; delay changes %s" % (
        " | ".join(str(rep["c%d" % (i + 1)]["digests"][-1:]) for i in range(n)),
        "/".join((rep["c%d" % (i + 1)]["desyncs"] or ["?"])[-1] for i in range(n)),
        [d for d in rep["c1"]["delays"] if "->" in d][-8:]))
    groups = {}
    lost, own = {}, {}                  # per stretch: the skier's unanswered taps; its answered ones' (runs, ms)
    for i, (t_run, presses, hist, *_) in enumerate(cons):
        for t, run, turn, menu in presses:
            r = next(((ht, hr) for ht, hr, _ in hist[i] if ht >= t), None)
            alone = next((k for k, (s, x, y, _) in enumerate(spans) if s == i and x <= run <= y), None)
            fps = rate(t_run, run)
            what = "one competing" if len(turn) == 1 else "two or more" if turn else menu or "none competing"
            if len(turn) == 1 and turn != [i]:
                continue                # a tap outside its own turn: the script makes none; a start test's
            key = (what, "alone" if alone is not None else "as ever", bucket(fps))
            g = groups.setdefault(key, dict(runs=[], ms=[], none=0, seats=set()))
            g["seats"].add(i + 1)
            if r is None or r[0] - t > 1.5:
                g["none"] += 1
                if alone is not None and bucket(fps) != "load":
                    lost[alone] = lost.get(alone, 0) + 1
            else:
                g["runs"].append(r[1] - run)
                g["ms"].append((r[0] - t) * 1000)
                if alone is not None and bucket(fps) != "load":
                    own.setdefault(alone, []).append((r[1] - run, (r[0] - t) * 1000))
    print("\nwhat the game showed | the seat's pad | step rate | seats | presses | runs med/max | ms med/max | no reaction")
    for key in sorted(groups):
        g = groups[key]
        print("%-14s | %-7s | %-5s | %s | %3d | %s | %s | %d" % (
            key + ("".join(map(str, sorted(g["seats"]))), len(g["runs"]) + g["none"], med(g["runs"]), med(g["ms"]),
                   g["none"])))
    print("\nstretch (seat, frames, why it ended) | the skier's taps, unanswered, runs and ms med/max | each console "
          "stood still at its start, "
          "after its end (ms) | others behind the skier (ms med/max) | stalls in it")
    for k, (s, x, y, why) in enumerate(spans):
        taps = sum(1 for t, run, *_ in cons[s][1] if x <= run <= y and bucket(rate(cons[s][0], run)) != "load")
        still = ["c%d %s, %s" % (i + 1, *("?" if v is None else "%.0f" % v for v in (
            gap(cons, i, x - 20, x + 30), gap(cons, i, y - 5, y + 40)))) for i, c in enumerate(cons)]
        behind = ["c%d %s" % (i + 1, med([(c[0][r] - cons[s][0][r]) * 1000 for r in range(x + 30, y - 5)
                                         if r in c[0] and r in cons[s][0]])) for i, c in enumerate(cons) if i != s]
        y = min(y, max(cons[s][0], default=x))
        print("seat %d, %d-%d (%d), %s | %d, %d, %s, %s | %s | %s | %s" % (
            s + 1, x, y, y - x + 1, why, taps, lost.get(k, 0), med([v[0] for v in own.get(k, [])]),
            med([v[1] for v in own.get(k, [])]), "; ".join(still), "; ".join(behind),
            " ".join("c%d %s" % (i + 1, "?" if stalled(c[3], x, y) is None else stalled(c[3], x, y))
                     for i, c in enumerate(cons))))
    for s, x, y, why in spans:           # the skier's own game showed its turn at run F; it played alone from x
        f = [run for run, who in cons[s][4] if who == [s] and run <= x + 5]
        if f:
            print("seat %d's turn showed at its run %d: it played alone from %d, %d runs on" % (s + 1, f[-1], x, x - f[-1]))
    # each turn's first two seconds on the skier's own console: its presses, and the presses its game played (the
    # newest word of its pad history going from no button to one)
    tot = [0, 0]
    for i, c in enumerate(cons):
        for f in [run for k, (run, who) in enumerate(c[4]) if who == [i] and (k == 0 or c[4][k - 1][1] != [i])]:
            fps = rate(c[0], f + 30) or 30.0
            w = int(2 * fps)
            down = [r - f for r in c[5] if f <= r < f + w]
            words = [(r, v[:4]) for _, r, v in c[2][i] if not v.startswith("cur")]
            played = [r - f for (r, v), (_, u) in zip(words[1:], words) if v != "0000" and u == "0000" and
                      f <= r < f + w + 12]
            alone = next((x for s, x, y, _ in spans if s == i and f - 5 <= x <= f + 90), None)
            down = sorted(set(down))    # a load holds the run: its presses are one
            got = []                    # a press it played alone shows within 4 runs, one through the host within 12
            for p in down:
                q = next((q for q in played if p <= q < p + (4 if alone is not None and p >= alone - f else 12)), None)
                if q is not None:
                    got.append(p)
                    played.remove(q)
            tot[0] += len(down)
            tot[1] += len(got)
            print("seat %d's turn showed at run %d: alone from +%s; pressed at +%s; not played: +%s" % (
                i + 1, f, "?" if alone is None else alone - f, down, [p for p in down if p not in got]))
    print("presses in a turn's first 2 s: %d made, %d played" % tuple(tot))
    # a heat of two or more: seat 1's measured presses in its first 3 s (by seat 1's own console)
    c = cons[0]
    for k, (f, who) in enumerate(c[4]):
        if len(who) > 1 and (k == 0 or len(c[4][k - 1][1]) < 2) and f in c[0]:
            end = next((r for r, w in c[4][k + 1:] if len(w) < 2), 1 << 30)
            ms = [(next((pt for pt in c[6] if pt >= t), t + 9) - t) * 1000 for t, run, turn, _ in c[1]
                  if f <= run < end and len(turn) > 1 and bucket(rate(c[0], run)) != "load"][:5]
            print("a heat of %d began at run %d: seat 1's first presses once it stepped, to its pad in the row the "
                  "game reads, ms: %s" % (len(who), f, ", ".join("%.0f" % v for v in ms) or "none"))
    print()
    for k in range(n + 1):              # k == n: the menus' cursors and screen
        seqs = [{(run, v[:6]) if k == n else run: v for _, run, v in c[2][k % n] if v.startswith("cur") == (k == n)}
                for c in cons]
        runs = set(seqs[0])
        for q in seqs[1:]:
            runs &= set(q)
        at = lambda key: key[0] if k == n else key      # noqa: E731
        last = min(max(map(at, q), default=0) for q in seqs)
        # The watch reads once a video frame: a console waiting at its next step shows a change one run sooner than
        # one that steps on in the same frame, and one that steps twice in a frame shows only the second change. So
        # where two consoles' readouts differ, the runs around it are compared as two lists of values: equal once the
        # values one console never showed are left out is the readout's doing; each showing a value the other lacks
        # is more than this readout can decide (the bundles' digests and the check words are what decide sync).
        sub = lambda x, y: all(v in it for it in [iter(y)] for v in x)     # noqa: E731
        skipped = undecided = 0
        raw = [[(run, v) for _, run, v in c[2][k % n] if v.startswith("cur") == (k == n)] for c in cons]
        for j, q in enumerate(seqs[1:], 1):
            odd = sorted(at(key) for key in set(seqs[0]) | set(q) if at(key) <= last and seqs[0].get(key) != q.get(key))
            groups = []
            for r in odd:
                if groups and r - groups[-1][-1] <= 3:
                    groups[-1].append(r)
                else:
                    groups.append([r])
            for g in groups:
                va, vb = ([v for run, v in x if g[0] - 2 <= run <= g[-1] + 2] for x in (raw[0], raw[j]))
                if sub(va, vb) or sub(vb, va):
                    skipped += 1
                else:
                    undecided += 1
        print("%s: %d changes at the same run with the same value on every console; differing spots: %d where one "
              "console's values are the other's with some passed inside a video frame or a run apart, %d this readout "
              "cannot decide" % ("player %d's pad history" % (k + 1) if k < n else "the menus' cursors and screen",
                                 sum(1 for run in runs if all(q[run] == seqs[0][run] for q in seqs)), skipped, undecided))
    for i in range(n):
        print("c%d: %s" % (i + 1, rep["c%d" % (i + 1)]["last_report"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
