#!/usr/bin/env python3
"""EXPERIMENT (game-feel audit): rig/whactive.py's OUT as a table, one row per span of the plan.

  /usr/bin/python3 rig/whactive_report.py OUT [--skip 2]

Per span (the frames between two plan entries; --skip presses after each entry are left out): seat 1's presses, R-F in
runs from console 1's probe hook and from console 2's, and from each console's watch.log (emu/dlink.py's RAM peeks: the
run the menu cursor changed at, and the wall-clock ms from the frame run F began to that change); each console's
stalls (the hook's count, read from RAM) and runs/s over the span, and how long after console 1 console 2 began the
same run (median ms over the span's runs). "?" is unknown, never 0.

An --event run has no probe: a press is the frame console 1's watch.log first shows a button held, the reaction the
first change of the game's pad history after it on each console (runs by console 1's run at each; ms by the logs'
clock), kept only while one player competes (the turn bytes) and the 20 runs around it took 0.5-0.8 s (30 runs/s)."""

import argparse
import json
import re
import statistics
import sys
from pathlib import Path


def watch(path):
    """(run -> first time seen, [(time, run) of each cursor change], [(run, stalls) at each stall count change])."""
    t_run, cur, stalls, run = {}, [], [], None
    for line in path.read_text(errors="replace").splitlines():
        w = line.split()
        try:
            t = float(w[0])
        except (IndexError, ValueError):
            continue
        kv = dict(x.split("=", 1) for x in w[3:] if "=" in x)
        if "run" in kv:
            run = int(kv["run"], 16)
            t_run.setdefault(run, t)
        if "cur" in kv and run is not None:
            cur.append((t, run))
        if "stalls" in kv and run is not None:
            stalls.append((run, int(kv["stalls"], 16)))
    return t_run, cur, stalls


def event_rows(out, rep, sess, skip):
    logs = [sorted((out / c).glob("run-*/mac/watch.log"))[-1] for c in ("c1", "c2")]
    rows = []                           # per console: (time, run, buttons, cur changed, turn)
    for lg in logs:
        r, run, turn = [], None, None
        for line in lg.read_text(errors="replace").splitlines():
            w = line.split()
            try:
                t = float(w[0])
            except (IndexError, ValueError):
                continue
            kv = dict(x.split("=", 1) for x in w[3:] if "=" in x)
            if "run" in kv and int(kv["run"], 16) < 1 << 24:
                run = int(kv["run"], 16)
            turn = kv.get("turn", turn)
            r.append((t, run, w[2] != "0" and w[2] != "[]", "cur" in kv, turn, int(kv["stalls"], 16) if "stalls" in kv else None))
        rows.append(r)
    c1, c2 = rows
    t_run = {}
    for t, run, *_ in c1:
        if run is not None:
            t_run.setdefault(run, t)
    t_run2 = {}
    for t, run, *_ in c2:
        if run is not None:
            t_run2.setdefault(run, t)
    presses, held = [], False
    for i, (t, run, b, _, turn, _) in enumerate(c1):
        if b and not held and run is not None and turn is not None and sum(turn[k:k + 2] == "01" for k in range(2, 8, 2)) == 1:
            presses.append((i, t, run))
        held = b
    plan = sorted(sess.get("edge_sched", []))
    edges = sorted(set([0] + [f for f, _, _ in plan])) + [1 << 30]
    delays = {s: sess["delay"] for s in range(1, len(sess["seats"]) + 1)}
    print("EVENT run, line %s, %s, start delay %d; digests %s / %s; desyncs %s; delay changes %s" % (
        rep["line"], "edge" if rep["edge"] else "host bundles, " + rep["mode"] + (" pinned" if sess.get("pin") else ""),
        sess["delay"], rep["c1"]["digests"][-1:], rep["c2"]["digests"][-1:], rep["c1"]["desyncs"][-1:] or "?",
        [d for d in rep["c1"]["delays"] if "->" in d][-6:]))
    print("span frames | seat delays | presses | runs c1 med/max | runs c2 | ms c1 med/max | ms c2 | stalls c1 c2 | "
          "runs/s c1 | c2 behind c1 ms")
    for lo, hi in zip(edges, edges[1:]):
        for f, s, d in plan:
            if f == lo:
                delays[s] = "drop" if d == 255 else d
        ps = [p for p in presses if lo <= p[2] < hi][skip if lo else 0:]
        r1, m1, r2, m2 = [], [], [], []
        for i, t, run in ps:
            if run + 10 not in t_run or run - 10 not in t_run or not 0.5 <= t_run[run + 10] - t_run[run - 10] <= 0.8:
                continue
            a = next(((tt, rr) for tt, rr, _, ch, _, _ in c1[i:i + 80] if ch), None)
            b = next(((tt, rr) for tt, rr, _, ch, _, _ in c2 if ch and tt >= t - 0.05 and tt < t + 1.2), None)
            if a:
                r1.append(a[1] - run)
                m1.append(round((a[0] - t) * 1000))
            if b and b[1] is not None:
                r2.append(b[1] - run)
                m2.append(round((b[0] - t) * 1000))
        if not ps:
            continue
        a0, a1 = ps[0][2], ps[-1][2]
        st = []
        for r in rows:
            v = [n for _, run, _, _, _, n in r if n is not None and run is not None and a0 <= run <= a1]
            st.append(str((v[-1] - v[0]) & 0xFFFF) if v else "0")
        rate = "%.1f" % ((a1 - a0) / (t_run[a1] - t_run[a0])) if a1 > a0 else "?"
        lag = [(t_run2[r] - t_run[r]) * 1000 for r in range(a0, a1) if r in t_run and r in t_run2]
        print(" | ".join(["%d-%d" % (lo, min(hi, a1)), " ".join("P%d %s" % kv for kv in sorted(delays.items())),
                          "%d of %d" % (len(r1), len(ps)), stats(r1), stats(r2), stats(m1), stats(m2), " ".join(st), rate,
                          "%.0f" % statistics.median(lag) if lag else "?"]))
    return 0


def stats(v):
    return "?" if not v else "%s/%s (n %d)" % (("%g" % statistics.median(v)), ("%g" % max(v)), len(v))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--skip", type=int, default=2)
    a = ap.parse_args()
    out = Path(a.out)
    rep = json.loads((out / "report.json").read_text())
    sess = json.loads((out / "session.json").read_text())
    if rep.get("event"):
        return event_rows(out, rep, sess, a.skip)
    plan = sorted(sess.get("edge_sched", []))
    W = [watch(sorted((out / c).glob("run-*/mac/watch.log"))[-1]) for c in ("c1", "c2")]
    P = [{k: (f, re.search(r"R-F (-?\d+)", w)) for k, s, f, w in rep[c]["presses"]} for c in ("c1", "c2")]
    F = sorted((f, k) for k, (f, _) in P[0].items())
    edges = sorted(set([0] + [f for f, _, _ in plan])) + [1 << 30]
    delays = {s: sess["delay"] for s in range(1, len(sess["seats"]) + 1)}
    print("line %s, %s, start delay %d; digests %s / %s; desyncs %s" % (
        rep["line"], "edge" if rep["edge"] else "host bundles, " + rep["mode"] + (" pinned" if sess.get("pin") else ""),
        sess["delay"], rep["c1"]["digests"][-1:], rep["c2"]["digests"][-1:], rep["c1"]["desyncs"][-1:] or "?"))
    print("span frames | seat delays | hook R-F c1 med/max | c2 | watch R-F c1 | c2 | ms c1 med/max | ms c2 | "
          "stalls c1 c2 | runs/s c1 c2 | c2 behind c1 ms")
    for lo, hi in zip(edges, edges[1:]):
        for f, s, d in plan:
            if f == lo:
                delays[s] = "drop" if d == 255 else d
        ks = [(f, k) for f, k in F if lo <= f < hi][a.skip if lo else 0:]
        if not ks:
            continue
        row = ["%d-%d" % (lo, min(hi, F[-1][0])), " ".join("P%d %s" % kv for kv in sorted(delays.items()))]
        for p in P:
            row.append(stats([int(p[k][1].group(1)) for _, k in ks if k in p and p[k][1]]))
        nxt = dict(zip([f for f, _ in F], [f for f, _ in F][1:] + [F[-1][0] + 80]))
        ms = []
        for t_run, cur, _ in W:
            rf, m = [], []
            for f, _ in ks:
                c = [(t, r) for t, r in cur if f < r <= nxt[f]]
                if c and f in t_run:
                    rf.append(c[0][1] - f)
                    m.append(round((c[0][0] - t_run[f]) * 1000))
            row.append(stats(rf))
            ms.append(stats(m))
        row += ms
        r0, r1 = ks[0][0], nxt[ks[-1][0]]
        st, rate = [], []
        for t_run, _, stalls in W:
            inside = [n for r, n in stalls if r0 <= r < r1]
            before = [n for r, n in stalls if r < r0]
            st.append("?" if not stalls and not t_run else str((inside[-1] - (before[-1] if before else 0)) & 0xFFFF
                                                               if inside else 0))
            rate.append("%.1f" % ((r1 - r0) / (t_run[r1] - t_run[r0])) if r0 in t_run and r1 in t_run else "?")
        lag = [(W[1][0][r] - W[0][0][r]) * 1000 for r in range(r0, r1) if r in W[0][0] and r in W[1][0]]
        row += [" ".join(st), " ".join(rate), "%.0f" % statistics.median(lag) if lag else "?"]
        print(" | ".join(row))
    return 0


if __name__ == "__main__":
    sys.exit(main())
