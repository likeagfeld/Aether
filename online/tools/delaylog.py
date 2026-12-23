#!/usr/bin/env python3
"""online/tools/delaylog.py -- what a helper's log says about each lockstep session's input delay and link, by stretch
of the session (0-30 s, 30 s-2 min, 2 min-end, counted from our Saturn's GO).

  python delaylog.py [--label NAME] [FILE ...] [--label NAME2 FILE2 ...]     (no FILE or "-": stdin, e.g. journalctl)

Per session and stretch: the mean input delay in ms at the rate PLAYED (the health lines' frames/s; time they do not
cover counts for nothing), the same at the step rate held (from "input delay A -> B" and "R0 runs/s -> R" lines; 60
runs/s until the log says otherwise), the mean delay in runs (all time-weighted), the
number of delay changes, the median round trip and loop the 10 s health lines logged, the Saturn's stalls, bad
packets and the helper's desyncs gained in the stretch. What the log does not say prints "-", never 0. With two or
more labels the rows are grouped by stretch so the settings sit side by side. Python 3.5+, stdlib only."""
import argparse
import datetime
import gzip
import re
import sys

STRETCHES = ((0, 30, "0-30 s"), (30, 120, "30 s-2 min"), (120, None, "2 min-end"))
RATE0 = 60.0
REPORT_S = 10.0     # sbhelper.LS_REPORT_S: the health line's period
_TIME = re.compile(r"(?:(\d{4})-(\d\d)-(\d\d)[ T])?(\d\d):(\d\d):(\d\d)(?:[,.](\d{3}))?")
_SID = re.compile(r"lockstep ([0-9A-Fa-f]{8})(:| ended)")
# sbhelper.py: "lockstep %08X: %s of %d, delay %d, game ..."
_START = re.compile(r"lockstep ([0-9A-Fa-f]{8}): (?:seat \d+|watching) of \d+, delay (\d+),")
# "lockstep %08X: our Saturn said GO"
_GO = re.compile(r"lockstep ([0-9A-Fa-f]{8}): our Saturn said GO")
# "lockstep %08X: [%.0f runs/s -> %.0f: ]input delay %d -> %d frames (at|from) frame %d (...)"
_CHANGE = re.compile(r"lockstep ([0-9A-Fa-f]{8}): (?:(\d+) runs/s -> (\d+): )?input delay (\d+) -> (\d+) frames")
# "lockstep %08X: %.0f frames/s, Saturn link ...; frame %d, delay %d; our Saturn: run ... %d bad packets, round trip
# %s, loop %s, hook ...; its counts: stalls %d, drops %d, rx errors %d; desyncs %d; ..."
_HEALTH = re.compile(r"lockstep ([0-9A-Fa-f]{8}): \d+ frames/s, Saturn link")
_ENDED = re.compile(r"lockstep ([0-9A-Fa-f]{8}) ended \(")
_FPS = re.compile(r"lockstep [0-9A-Fa-f]{8}: (\d+) frames/s")
_DELAY = re.compile(r"; frame -?\d+, delay (\d+)")
_LINK = re.compile(r"(\d+) bad packets, round trip (?:(\d+) ms|unknown), loop (?:(\d+) ms|unknown)")
_STALLS = re.compile(r"its counts: stalls (\d+),")
_DESYNC = re.compile(r"; desyncs (\d+)")


class Session:
    def __init__(self, label, sid):
        self.label, self.sid = label, sid
        self.first = self.last = self.go = self.start_delay = None
        self.ended = False
        self.changes = []       # (t, rate_or_None, delay_after)
        self.first_have = None  # the delay before the first change
        self.rate0 = None
        self.health = []        # (t, delay, rtt, loop)
        self.counts = []        # (t, stalls, bad, desync): cumulative readings, health and ended lines

    def t0(self):
        return self.go if self.go is not None else self.first


def _stamp(line, state):
    """Seconds for the first time of day in the line (the date too if it has one); a time that goes back across
    midnight counts on into the next day. None if the line has no time."""
    m = _TIME.search(line)
    if not m:
        return None
    if m.group(7) is None:      # a journalctl prefix has no ms; the helper's own stamp, further on, does
        for n in _TIME.finditer(line):
            if n.group(7) is not None:
                m = n
                break
    y, mo, d, h, mi, s, ms = m.groups()
    if y:
        day = datetime.date(int(y), int(mo), int(d)).toordinal()
    else:
        day = state.get("day", 1)
    t = day * 86400 + int(h) * 3600 + int(mi) * 60 + int(s) + int(ms or 0) / 1000.0
    if not y and state.get("t") is not None and t < state["t"] - 43200:
        day += 1
        t += 86400
    state["day"], state["t"] = day, t
    return t


def parse(lines, label=""):
    """The lockstep sessions in a log's lines, in order of first appearance."""
    sessions, state = {}, {}
    for line in lines:
        if "lockstep " not in line:
            continue
        m = _SID.search(line)
        t = _stamp(line, state)
        if m is None or t is None:
            continue
        sid = m.group(1).upper()
        s = sessions.get(sid)
        if s is None:
            s = sessions[sid] = Session(label, sid)
            s.first = t
        s.last = t
        m = _START.search(line)
        if m:
            s.start_delay = int(m.group(2))
        if _GO.search(line) and s.go is None:
            s.go = t
        m = _CHANGE.search(line)
        if m:
            _, r0, r1, have, want = m.groups()
            if s.first_have is None:
                s.first_have = int(have)
            if r0 and s.rate0 is None and not any(c[1] for c in s.changes):
                s.rate0 = float(r0)
            s.changes.append((t, float(r1) if r1 else None, int(want)))
        if _ENDED.search(line):
            s.ended = True
        if _HEALTH.search(line) or _ENDED.search(line):
            d, k, st, ds = (_DELAY.search(line), _LINK.search(line), _STALLS.search(line), _DESYNC.search(line))
            if _HEALTH.search(line):
                s.health.append((t, int(d.group(1)) if d else None,
                                 int(k.group(2)) if k and k.group(2) else None,
                                 int(k.group(3)) if k and k.group(3) else None, int(_FPS.search(line).group(1))))
            if k or st or ds:
                s.counts.append((t, int(st.group(1)) if st else None, int(k.group(1)) if k else None,
                                 int(ds.group(1)) if ds else None))
    return list(sessions.values())


def _median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def _delay_at_start(s):
    for v in (s.start_delay, s.first_have):
        if v is not None:
            return v
    for h in s.health:
        if h[1] is not None:
            return h[1]
    return None


def _segments(s, a, b):
    """(lo, hi, delay, held rate) pieces of [a, b) within the session, in order; [] if no delay is known."""
    t0, end = s.t0(), s.last
    a, b = max(a, t0), min(b, end)
    delay, rate = _delay_at_start(s), s.rate0 if s.rate0 is not None else RATE0
    out, t = [], t0
    if delay is None or b <= a:
        return out
    for ct, r, want in s.changes + [(end, None, None)]:
        lo, hi = max(t, a), min(ct, b)
        if hi > lo:
            out.append((lo, hi, delay, rate))
        t = max(t, ct)
        if want is not None:
            delay = want
        if r:
            rate = r
    return out


def _played(s):
    """(lo, hi, runs/s) a health line reports: the 10 s before it (the first line's figure also covers the time before
    it, back to GO); a line that reads 0 reports nothing."""
    out, prev = [], s.t0()
    for h in s.health:
        if h[4] > 0:
            out.append((max(prev, h[0] - REPORT_S) if out else prev, h[0], float(h[4])))
        prev = h[0]
    return out


def delay_means(s, a, b):
    """(ms at the rate played, ms at the step rate held, delay in runs), each time-weighted over [a, b); None for one
    the log does not give. The played rate is the health lines' frames/s, so only the time they cover counts."""
    segs = _segments(s, a, b)
    if not segs:
        return None, None, None
    span = segs[-1][1] - segs[0][0]
    runs = sum((hi - lo) * d for lo, hi, d, _ in segs) / span
    held = sum((hi - lo) * d * 1000.0 / r for lo, hi, d, r in segs) / span
    num = den = 0.0
    for lo, hi, d, _ in segs:
        for plo, phi, fps in _played(s):
            x = min(hi, phi) - max(lo, plo)
            if x > 0:
                num += x * d * 1000.0 / fps
                den += x
    return (num / den if den else None), held, runs


def mean_delay_ms(s, a, b):
    """The delay in ms at the step rate held, time-weighted over [a, b); None if the log gives none."""
    return delay_means(s, a, b)[1]


def _gain(s, col, a, b):
    """What a cumulative counter gained in [a, b): from its last reading before a (zero if the session's start was
    seen), to its last reading inside. None if no reading falls inside, or the start is unknown."""
    rs = [(c[0], c[col]) for c in s.counts if c[col] is not None]
    inside = [r for r in rs if a <= r[0] < b]
    if not inside:
        return None
    before = [r for r in rs if r[0] < a]
    if before:
        base = before[-1][1]
    elif s.start_delay is not None:
        base = 0
    elif len(inside) > 1:
        base = inside[0][1]
    else:
        return None
    return inside[-1][1] - base


def rows(s):
    """One dict a stretch: stretch, delay_ms, changes, rtt, loop, stalls, bad, desync (None for what is not in the
    log)."""
    out = []
    t0 = s.t0()
    for lo, hi, name in STRETCHES:
        a, b = t0 + lo, (t0 + hi if hi is not None else float("inf"))
        h = [x for x in s.health if a <= x[0] < b]
        ch = [c for c in s.changes if a <= c[0] < b]
        d, held, runs = delay_means(s, a, b)
        out.append(dict(stretch=name, delay_ms=d, held_ms=held, runs=runs,
                        changes=len(ch) if held is not None else None,
                        rtt=_median([x[2] for x in h if x[2] is not None]),
                        loop=_median([x[3] for x in h if x[3] is not None]),
                        stalls=_gain(s, 1, a, b), bad=_gain(s, 2, a, b), desync=_gain(s, 3, a, b)))
    return out


def _f(v, fmt="%.0f"):
    return "-" if v is None else fmt % v


COLS = ("stretch", "delay ms", "at held rate", "delay runs", "changes", "rtt ms", "loop ms", "stalls", "bad pkts", "desyncs")


def _cells(r):
    return [r["stretch"], _f(r["delay_ms"]), _f(r["held_ms"]), _f(r["runs"], "%.1f"), _f(r["changes"], "%d"), _f(r["rtt"]), _f(r["loop"]),
            _f(r["stalls"], "%d"), _f(r["bad"], "%d"), _f(r["desync"], "%d")]


def table(sessions):
    """The text: a table a session; two or more labels: one a stretch, the labels' sessions beneath each other."""
    labels = []
    for s in sessions:
        if s.label not in labels:
            labels.append(s.label)
    lines = []

    def block(title, items, head):
        w = [max(len(c), *(len(i[k]) for i in items)) if items else len(c) for k, c in enumerate(head)]
        lines.append(title)
        lines.append("  " + "  ".join(c.ljust(w[k]) for k, c in enumerate(head)))
        for i in items:
            lines.append("  " + "  ".join(i[k].ljust(w[k]) for k in range(len(head))))
        lines.append("")
    if len(labels) < 2:
        for s in sessions:
            title = "session %s%s" % (s.sid, " (%s)" % s.label if s.label else "")
            block(title, [_cells(r) for r in rows(s)], COLS)
    else:
        by = [(s, rows(s)) for s in sessions]
        for k, (_, _, name) in enumerate(STRETCHES):
            items = [[s.label or "-", s.sid] + _cells(rs[k])[1:] for s, rs in by]
            block("stretch %s" % name, items, ("label", "session") + COLS[1:])
    return "\n".join(lines).rstrip("\n") + "\n"


def _open(path):
    if path == "-":
        return sys.stdin
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if path.endswith(".gz") \
        else open(path, encoding="utf-8", errors="replace")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--label", action="append", default=[], metavar="NAME",
                    help="tag the next FILE (and those after it, until the next --label) with NAME")
    ap.add_argument("files", nargs="*", metavar="FILE")
    # --label may stand between files: argparse keeps order only for the option, so walk argv ourselves
    label, plan, rest = "", [], list(argv)
    while rest:
        a = rest.pop(0)
        if a == "--label":
            if not rest:
                ap.error("--label needs a name")
            label = rest.pop(0)
        elif a.startswith("--label="):
            label = a.split("=", 1)[1]
        elif a in ("-h", "--help"):
            ap.print_help()
            return 0
        else:
            plan.append((label, a))
    if not plan:
        plan = [(label, "-")]
    sessions = []
    for lab, path in plan:
        try:
            with _open(path) as f:
                sessions += parse(f, lab)
        except (IOError, OSError) as e:
            sys.stderr.write("delaylog: %s\n" % e)
            return 1
    if not sessions:
        sys.stderr.write("delaylog: no lockstep session in the log\n")
        return 1
    sys.stdout.write(table(sessions))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
