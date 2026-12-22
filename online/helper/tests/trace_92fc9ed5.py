"""Session 92FC9ED5 (Burning Rangers, two real Saturns, 2026-12-22), the host's log from 15:11:48 on. Its seconds were
not logged: seconds() makes them from these tables, and is a reconstruction."""

T0 = 48                 # s after 15:11
# (s after 15:11, frame, N after) of each logged change; step rates (before, after) if it was a change of rate
CHANGES = ((48.166, 50, 3, 60, 20), (48.722, 56, 5), (111.413, 958, 4), (117.570, 1072, 4, 20, 15.8),
           (120.685, 1122, 4, 15.8, 20), (125.627, 1218, 5), (127.897, 1256, 4, 20, 15.3), (140.429, 1440, 4, 15.3, 20),
           (148.660, 1572, 4, 20, 15.2), (151.715, 1624, 4, 15.2, 20), (165.157, 1883, 3, 20, 15.0), (172.499, 1992, 4),
           (172.713, 1996, 5), (174.481, 2032, 5, 15.0, 20), (186.836, 2228, 4, 20, 15.5), (190.991, 2292, 5, 15.5, 20),
           (201.258, 2444, 4, 20, 15.0), (210.054, 2572, 3), (213.769, 2625, 4), (220.737, 2732, 4, 15.0, 20),
           (233.905, 2961, 3, 20, 15.0), (236.319, 2995, 4), (243.685, 3107, 3), (244.950, 3124, 4))
# (s after 15:11, frame, the host's stalls so far) of its 10 s lines
LINES = ((51, 103, 2), (61, 293, 2), (71, 443, 2), (81, 605, 2), (91, 764, 2), (101, 787, 2), (111, 966, 47),
         (121, 1146, 64), (131, 1309, 65), (141, 1464, 87), (151, 1629, 116), (161, 1828, 116), (171, 1982, 116),
         (181, 2155, 159), (191, 2308, 225), (202, 2455, 288), (212, 2601, 288), (222, 2752, 317), (232, 2931, 373),
         (242, 3083, 373), (252, 3230, 446), (262, 3363, 507), (272, 3492, 584), (282, 3636, 705), (292, 3782, 826))
LOAD = (93, 101)        # the 2 runs/s line: a load, no runs
GAPS, GAP_S = (60, 93), 0.2     # 15 to 16 runs/s, no waits, and a13d7fa82 kept 20: only a gap past 150 ms a second does that
WAIT_S = 0.025          # how long a wait is taken to last (not logged): what delay_trace's Console plays


def conversions():
    """(s after T0, rate before, after) of each logged change of step rate after the first."""
    return [(c[0] - T0, c[3], c[4]) for c in CHANGES[1:] if len(c) > 3]


def seconds():
    """delay_trace rows. Runs/s: the frames between two logged changes (the 10 s lines where there are none), evenly,
    but the last 3 s before a drop read the rate it dropped to with no wait (a13d7fa82 drops only so) and the last 3
    before a rise at least 16.8 with waits. Waits: each 10 s line's stalls, over its other seconds. In GAPS each
    row is a gap and then a second of runs."""
    marks = sorted([(c[0], c[1]) for c in CHANGES if c[0] > 111] +
                   [l[:2] for l in LINES if l[0] < 111 or l[0] > 245] + [(48.722, 56)])
    end = LINES[-1][0]
    pin = {}                            # second -> (runs/s read or None, waits allowed)
    for c in CHANGES[1:]:
        if len(c) > 3:
            for k in range(int(c[0]) - 3, int(c[0])):
                pin[k] = (c[4], False) if c[4] < c[3] else (None, True)
    raw = {}
    for (t0, f0), (t1, f1) in zip(marks, marks[1:]):
        ks = [k for k in range(T0, end) if t0 <= k + 0.5 < t1 and not LOAD[0] <= k < LOAD[1]]
        fixed = {k: pin[k][0] for k in ks if k in pin and pin[k][0]}
        span = t1 - t0 - (LOAD[1] - LOAD[0] if t0 <= LOAD[0] < t1 else 0)
        rest = (f1 - f0 - sum(fixed.values())) / max(span - len(fixed), 1.0)
        for k in ks:
            raw[k] = fixed.get(k, min(max(rest, 13.0), 20.0))
            if k in pin and pin[k][1]:
                raw[k] = max(raw[k], 16.8)
    share = dict.fromkeys(raw, 0.0)
    for (t0, _, s0), (t1, _, s1) in zip(LINES, LINES[1:]):
        ks = [k for k in raw if t0 <= k < t1 and pin.get(k, (0, True))[1]]
        for k in ks:
            share[k] = min((s1 - s0) / sum(raw[j] for j in ks), 1.0)
    rows, gaps = [], int(round((GAPS[1] - GAPS[0]) / (1 + GAP_S)))
    for k in sorted(raw):
        if GAPS[0] <= k < GAPS[1]:
            if k - GAPS[0] < gaps:
                rows.append((min(raw[k] * (1 + GAP_S), 20.0), 0.0, GAP_S))
            continue
        w = share[k] or (0.2 if pin.get(k, (0, False))[1] else 0.0)
        rows.append((min(1.0 / (1.0 / raw[k] - w * WAIT_S), 21.0), w, float(LOAD[1] - LOAD[0]) if k == LOAD[1] else 0.0))
    return rows
