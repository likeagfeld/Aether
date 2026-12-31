EDGE_RUN_FPS_MIN = 10.0     # a stall-dipped rate must not blow up a path's count in runs


def edge_run_s(fps):
    """A run's length (s) for turning a path into runs: the measured rate (floored at EDGE_RUN_FPS_MIN, never above a
    field's), a field's while the rate is unknown."""
    if not fps or fps <= 0:
        return EDGE_FIELD_S
    return 1.0 / min(max(fps, EDGE_RUN_FPS_MIN), 1.0 / EDGE_FIELD_S)


class EdgeDelay:
    """--sync edge's path budget for one seat (#20 B1 point 1; aether-sim edge_model path_budget). The EDGE_Q quantile
    of the seat's whole path over the last EDGE_WINDOW_S: up packet + line round trip + half the helper-to-helper
    round trip + FIFO wait + the read's phase, the legs summed as histograms (the tail of the sum, not the sum of the
    tails). Pure: no clock or socket of its own."""

    def __init__(self, reads=1, width=1, q=EDGE_Q, field_s=EDGE_FIELD_S, window=EDGE_WINDOW_S, bps=DTE_BPS):
        self.reads, self.q, self.field_s, self.window = reads, q, field_s, window
        self.up_s = {1: 6, 4: 9}.get(width, 7) * 10.0 / bps     # an A4 packet on our own Saturn's serial line (8N1)
        self.legs = {"wait": collections.deque(), "lead": collections.deque(), "internet": collections.deque(),
                     "fifo": collections.deque()}
        self.bins = {leg: collections.deque() for leg in self.legs}     # each sample's histogram bin, in step with legs
        self.floor, self.full = None, False     # a thin window asks no less than this (s); True: a full window's budget

    def _add(self, leg, t, x):
        d, bins = self.legs[leg], self.bins[leg]
        d.append((t, x))
        bins.append(int(round(x * (0.5 if leg == "internet" else 1.0) / EDGE_BIN_S)))
        while d and d[0][0] < t - 2 * self.window:
            d.popleft()
            bins.popleft()

    def wait(self, t, rtt):
        self._add("wait", t, rtt)

    def lead(self, t, rtt):
        """A step's LEAD bound on the line's round trip: the read's phase is already in it."""
        self._add("lead", t, rtt)

    def internet(self, t, rtt):
        self._add("internet", t, rtt)

    def fifo(self, t, wait):
        self._add("fifo", t, wait)

    def _kept(self, leg, now):
        """[(sample, its bin)] of the leg's window, without the one that is left out of the path."""
        t0 = now - self.window
        got = [(x, k) for (t, x), k in zip(self.legs[leg], self.bins[leg]) if t0 <= t <= now]
        if len(got) > 2:
            xs = [x for x, _ in got]
            top = max(xs)
            i = xs.index(top)
            second = max(xs[:i] + xs[i + 1:])
            if top > 1.5 * second + EDGE_ODD_S:     # one far above all the rest is an accident, two are the line
                del got[i]
        return got

    def _hist(self, leg, now):
        """{bin: its share} of the leg's samples in the window."""
        bins = [k for _, k in self._kept(leg, now)]
        n = float(len(bins))
        return {k: v / n for k, v in collections.Counter(bins).items()} if n else {0: 1.0}

    @staticmethod
    def _conv(a, b):
        out = collections.defaultdict(float)
        for i, p in a.items():
            for j, r in b.items():
                out[i + j] += p * r
        return out

    def count(self, now, leg):
        t0 = now - self.window
        return sum(1 for t, _ in self.legs[leg] if t0 <= t <= now)

    def budget(self, now, delay=None, run_s=None):
        """This seat's path budget (s) over [now - EDGE_WINDOW_S, now]; None (unknown) with fewer than
        EDGE_MIN_SAMPLES round trips of the line in it. With fewer than EDGE_LOWER_SAMPLES it asks no less than the last full
        window did; before one, than it ever asked, from delay (the seat's at first) at run_s on."""
        nw, nl = self.count(now, "wait"), self.count(now, "lead")
        if nw + nl < EDGE_MIN_SAMPLES:
            return None
        n = max(1, int(round(self.field_s / self.reads / EDGE_BIN_S)))
        waits = self._hist("wait", now) if nw else {}
        leads = self._hist("lead", now) if nl else {}
        first = min(itertools.chain(waits, leads))
        line = [0.0] * (max([k + n for k in waits] + [k + 1 for k in leads]) - first)
        for k, p in waits.items():              # a wait's round trip, then the read's phase: even over n bins
            p *= nw / float(nw + nl) / n
            for i in range(k - first, k - first + n):
                line[i] += p
        for k, p in leads.items():
            line[k - first] += p * nl / (nw + nl)
        b = self._quantile(line, first, self._conv(self._hist("internet", now), self._hist("fifo", now)))
        if nw + nl >= EDGE_LOWER_SAMPLES:
            self.floor, self.full = b, True
        elif delay is not None and delay != EDGE_DROP:
            # a time, never the delay's runs at the speed of the moment: a load's slow second made 12 runs 389 ms
            if self.floor is None:
                self.floor = (delay - 0.5) * (run_s or self.field_s) - EDGE_BIN_S
            b = max(b, self.floor)
            if not self.full:
                self.floor = b
        return b

    LEGS = {"wait": "a wait's modem round trip", "lead": "modem round trip", "internet": "helper to helper",
            "fifo": "FIFO wait"}

    def longest(self, now):
        """The path's longest leg for the log: its EDGE_Q quantile in the window, and how many of its samples reach
        that, without the odd one _kept leaves out; "" with none."""
        best = None
        for leg in self.legs:
            x = sorted(v * (0.5 if leg == "internet" else 1.0) for v, _ in self._kept(leg, now))
            if x:
                q = x[max(0, int(math.ceil(self.q * len(x))) - 1)]
                if best is None or q > best[0]:
                    best = q, leg, sum(1 for v in x if v >= q), len(x)
        return "" if best is None else "longest leg: %s %.0f ms (%d of %d samples)" % (
            self.LEGS[best[1]], best[0] * 1000, best[2], best[3])

    def _quantile(self, line, first, rest):
        """The q quantile (s) of the line's leg (its shares by bin, from bin `first` on) plus the rest's ({bin: share}),
        by bisection: the sum's own histogram, the most of the work, is never built."""
        under = list(itertools.accumulate(line))
        rest, top = list(rest.items()), len(line) - 1
        lo, hi = min(rest)[0], top + max(rest)[0]
        while lo < hi:
            mid = (lo + hi) // 2
            if sum([p * under[min(mid - k, top)] for k, p in rest if k <= mid]) >= self.q - 1e-12:
                hi = mid
            else:
                lo = mid + 1
        return (first + lo) * EDGE_BIN_S + self.up_s

    @staticmethod
    def fields(budget, field_s=EDGE_FIELD_S):
        """The delay a budget asks for: the path plus half a field, in whole fields (LS_DELAY_MIN to EDGE_DELAY_MAX)."""
        return min(EDGE_DELAY_MAX, max(LS_DELAY_MIN, int(math.ceil((budget + 0.5 * field_s) / field_s - 1e-9))))

    @staticmethod
    def next_delay(d, want, run, last_raise):
        if want > d:
            return want
        if want < d and run - last_raise >= EDGE_LOWER_QUIET:
            return d - 1
        return d


class EdgeSeats:
    """The lockstep host's per-seat delays under --sync edge (R11 13:32Z, 15:32Z): every EDGE_WINDOW_S each seat's
    delay goes to what its own budget asks, capped at the median seat's ask + EDGE_SEAT_CAP; a raise at once, a lowering
    one field at a time and only EDGE_LOWER_QUIET runs after that seat's last raise. Pure."""

    def __init__(self, seats, now=0.0, cap=EDGE_SEAT_CAP, field_s=EDGE_FIELD_S, v2=None):
        self.cap, self.field_s, self.v2 = cap, field_s, v2      # v2: Per player's EDGE_V2, else None
        self.next_t = now + (EDGE_FIRST_S if v2 else EDGE_WINDOW_S)
        self.last_raise = [-EDGE_LOWER_QUIET] * seats
        self.below = [None] * seats         # v2: since when each seat's ask has sat 2 or more under its delay
        self.rate = self.last_rate = None   # v2: the step rate of the last conversion, and of the last evaluation
        self.top_s = None                   # ... and a run's length at the fastest one since that conversion
        self.held = [None] * seats  # type: list  # v2: each seat's (delay, the time it stands for)
        self.lent = {}                      # v2: seat -> its delay before a raise for one faster second
        self.lend_t, self.lend_rest = 0.0, EDGE_LEND_REST_S[0]      # ... no such raise before this; the next rest

    def capped(self, budgets, delays, run_s=None):
        """v2: each seat's ask (None: unknown or not playing), at most edge_cap. Its own path's alone: a seat held under
        what its path needs makes every console wait for its pads."""
        return [None if b is None or delays[s] in (None, EDGE_DROP) else
                min(EdgeDelay.fields(b, run_s or self.field_s), self.v2["edge_cap"]) for s, b in enumerate(budgets)]

    def _convert(self, budgets, delays, run_s):
        """v2: [(seat, new delay)] when the step rate changed by EDGE_RATE_STEP: each seat's delay stays the time it was.
        For less, its path is counted at the fastest rate since."""
        rate = 60.0 if run_s <= self.field_s else 1.0 / run_s       # nominal: 12 runs at 60 are 6 at 30
        was, before, self.last_rate = self.rate or rate, self.last_rate or rate, rate
        for s, d in enumerate(delays):
            if d in (None, EDGE_DROP):
                self.held[s] = None
            elif self.held[s] is None or self.held[s][0] != d:
                self.held[s] = d, d / before
        if max(rate, was) < EDGE_RATE_STEP * min(rate, was):
            self.rate, self.top_s = was, min(self.top_s or run_s, run_s)
            return []
        out, self.rate, self.top_s, self.lend_rest = [], rate, run_s, EDGE_LEND_REST_S[0]
        for s, ask in enumerate(self.capped(budgets, delays, run_s)):
            if self.held[s] is None:
                continue
            d, secs = self.held[s]
            if ask is None and rate > was:      # a start delay counted at a load's slow second is no path (6 at 20: 18)
                self.held[s] = d, d / rate
                continue
            to = ls_hold_runs(secs, rate, was, ask, self.v2["edge_cap"])
            self.held[s] = to, secs if to == int(math.ceil(secs * rate - 1e-9)) else to / rate
            self.below[s] = None
            if to != d:
                out.append((s, to))
        return out

    def _v2_next(self, now, s, d, w):
        """Raise at once; lower one field once the ask has sat 2 or more under for edge_hold s."""
        if w > d:
            self.below[s] = None
            return w
        if w > d - 2:
            self.below[s] = None
            return d
        if self.below[s] is None:
            self.below[s] = now
            return d
        if now - self.below[s] >= self.v2["edge_hold"]:
            self.below[s] = now
            return d - 1
        return d

    def _lend(self, now, budgets, delays, run_s, up_s):
        """v2: [(seat, new delay)] for a second that read faster than the step rate (up_s: a run's length there, else
        None): raised at once, and put back at the first second that did not, had the rate not followed."""
        if not self.lent and (not up_s or now < self.lend_t):
            return []
        out, rest = [], self.lend_rest
        for s, w in enumerate(self.capped(budgets, delays, up_s or run_s)):
            d = delays[s]
            if w is not None and up_s and w > d:
                self.lent.setdefault(s, d)
                out.append((s, w))
            elif not up_s and s in self.lent:
                was, self.below[s] = self.lent.pop(s), None
                if d not in (None, EDGE_DROP) and d != max(was, w or 0):
                    self.lend_t, self.lend_rest = now + rest, min(2 * rest, EDGE_LEND_REST_S[1])
                    out.append((s, max(was, w or 0)))
        return out

    def evaluate(self, now, run, budgets, delays, run_s=None, loading=False, up_s=None):
        """[(seat, new delay)] once every EDGE_WINDOW_S (v2: EDGE_V2_STEP_S). budgets: each seat's (s; None unknown:
        kept), delays: each seat's now (None or EDGE_DROP: not a playing seat). up_s: a run's length at a faster rate
        that only the last second read (v2; raises only)."""
        if self.v2:
            out = self._convert(budgets, delays, run_s or self.field_s)
            if out or loading:
                return out
            if up_s and self.top_s < EDGE_RATE_STEP * up_s:
                up_s = None                     # no faster screen than it has run at already
            out = self._lend(now, budgets, delays, run_s or self.field_s, up_s)
            if out:
                return out
        if now < self.next_t:
            return []
        if self.v2:
            self.next_t = now + EDGE_V2_STEP_S
            out = []
            for s, w in enumerate(self.capped(budgets, delays, self.top_s)):   # so a wobbling speed moves nothing
                to = d = delays[s]
                if w is not None and s not in self.lent:
                    to = self._v2_next(now, s, d, w)
                if to != d:
                    out.append((s, to))
            return out
        self.next_t = now + EDGE_WINDOW_S
        want = [None if b is None else EdgeDelay.fields(b, self.field_s) for b in budgets]
        known = sorted(w for s, w in enumerate(want) if w is not None and delays[s] not in (None, EDGE_DROP))
        if not known:
            return []
        top = known[len(known) // 2] + self.cap
        out = []
        for s, w in enumerate(want):
            if w is None or delays[s] in (None, EDGE_DROP):
                continue
            to = EdgeDelay.next_delay(delays[s], min(w, top), run, self.last_raise[s])
            if to > delays[s]:
                self.last_raise[s] = run
            if to != delays[s]:
                out.append((s, to))
        return out


def _edge_pads(pads, width):
    return b"".join((p & ((1 << 8 * width) - 1)).to_bytes(width, "big") for p in pads)


def edge_pack(m, width):
    """D_LS_EDGE's body (#20 B1 point 2): the sender's seat, its decided pads from frame `first`, what it holds of every
    seat (-1 none), the lockstep host's horizon, the sender's path budget (ms), its schedule count and entries
    (frame, seat, delay) from index `s0`, and relayed pads of dropped seats (seat, first, pads)."""
    pads = m["pads"][:255]
    out = struct.pack(">BIB", m["seat"], m["first"], len(pads)) + _edge_pads(pads, width)
    out += b"".join(struct.pack(">i", h) for h in m["have"])
    b = m["budget"]
    out += struct.pack(">IHHHB", m["horizon"], EDGE_NO_BUDGET if b is None else min(EDGE_NO_BUDGET - 1, int(b)),
                       m["nsched"], m["s0"], len(m["sched"]))
    out += b"".join(struct.pack(">IBB", f, s, d) for f, s, d in m["sched"])
    out += struct.pack(">B", len(m["relay"]))
    for s, first, rp in m["relay"]:
        out += struct.pack(">BIB", s, first, len(rp)) + _edge_pads(rp, width)
    return out


def edge_unpack(data, seats, width):
    def pads_at(o, n):
        return [int.from_bytes(data[o + i * width:o + (i + 1) * width], "big") for i in range(n)]
    seat, first, n = struct.unpack_from(">BIB", data, 0)
    o = 6
    pads = pads_at(o, n)
    o += n * width
    have = list(struct.unpack_from(">%di" % seats, data, o))
    o += 4 * seats
    horizon, budget, nsched, s0, k = struct.unpack_from(">IHHHB", data, o)
    o += 11
    sched = [tuple(struct.unpack_from(">IBB", data, o + 6 * i)) for i in range(k)]
    o += 6 * k
    relay, r = [], data[o]
    o += 1
    for _ in range(r):
        s, rf, rn = struct.unpack_from(">BIB", data, o)
        relay.append((s, rf, pads_at(o + 6, rn)))
        o += 6 + rn * width
    if o > len(data):
        raise ValueError("D_LS_EDGE: short")
    m = dict(seat=seat, first=first, pads=pads, have=have, horizon=horizon,
             budget=None if budget == EDGE_NO_BUDGET else budget, nsched=nsched, s0=s0, sched=sched, relay=relay)
    if o < len(data):
        m["tail"] = data[o:]            # EDGE_CHECKS (a helper before it reads no further than here)
    return m


