class RunPace:
    """The step rate our own console may be at already, before two whole seconds have agreed on it. Pure."""

    def __init__(self):
        self.runs = collections.deque(maxlen=EDGE_FAST_RUNS + 1)
        self.since, self.pause_t = 0, None  # runs since the last pause, and when that ended
        self.seen = 0.0, -1e9               # the faster screen last seen, and until when that holds
        self.wrong = False                  # Adaptive: after the last pause no faster screen came

    def ran(self, now):
        if not self.runs or now - self.runs[-1] > EDGE_PAUSE_S:
            self.runs.clear()
            self.since, self.pause_t = 0, now
        self.runs.append(now)
        self.since += 1

    def paused(self, now):
        return self.since <= EDGE_FAST_RUNS or now - self.runs[-1] > EDGE_PAUSE_S

    def fast(self, now, rate, cap):
        """The runs a second its delay must do for: a screen just come up may be the fastest there is."""
        top = cap or 60.0
        if self.paused(now):
            return max(rate, top)
        fps = EDGE_FAST_RUNS / max(self.runs[-1] - self.runs[0], 1e-3)
        if fps > 1.4 * rate:
            self.seen = min(top, ls_rate_up(fps)), now + 1.0    # held: a speed between two screens goes back and forth
        return max(rate, self.seen[0] if now < self.seen[1] else rate)


class EdgeOwn(RunPace):
    """Per player: what a seat's own helper asks of its delay on top of the host's schedule. It alone decides its pads
    and every other helper plays what it sends, so a raise here counts from its next frame (the last pad again), with no
    word to anyone; the schedule's lands EDGE_AHEAD runs later. Pure."""

    def __init__(self, last=None):
        super().__init__()
        self.last = last                    # its path in its last game (s), or None
        self.waits = collections.deque()    # (when, how long) of the last EDGE_BACK_S
        self.now = self.rate = None         # the delay it last asked with the schedule's, and the runs a second then
        self.up_t = -1e9                    # when it last went up
        self.low_t = None                   # when it last came down
        self.back = None                    # (the delay a lowering was taken back to; until)
        self.back_s, self.more_s = EDGE_BACK_HOLD_S[0], EDGE_MORE_HOLD_S[0]
        self.more, self.more_t = 0, -1e9    # runs over its path, and when that last changed

    def waited(self, now, secs):
        """Our console waited; not for another one's load or after our own."""
        if secs >= EDGE_PAUSE_S or self.pause_t is None or now - self.pause_t < 2.0:
            return
        w = self.waits
        w.append((now, secs))
        while w[0][0] < now - EDGE_BACK_S:
            w.popleft()
        if self.low_t is not None and now - self.low_t < EDGE_BACK_S and \
                sum(t >= self.low_t for t, _ in w) >= EDGE_BACK_WAITS:
            self.back = self.now + 1, now + self.back_s
            self.back_s, self.low_t = min(2 * self.back_s, EDGE_BACK_HOLD_S[1]), None
        elif sum(x for t, x in w if t > max(now - 10.0, self.more_t) and x >= EDGE_PICTURE_S) >= EDGE_MORE_WAITED_S \
                and self.more < EDGE_MORE:
            if now - self.more_t < 2 * self.more_s and self.more_t > 0 and not self.more:
                self.more_s = min(2 * self.more_s, EDGE_MORE_HOLD_S[1])
            self.more, self.more_t = self.more + 1, now

    def filling(self, now):
        """A raise's frames go out at once: they queue for the FIFO, and nobody waits for them yet."""
        return self.since <= EDGE_FAST_RUNS or now - self.up_t < 1.0

    def delay(self, now, path, known, rate, cap, sched):
        """The runs our seat's delay is at least. path: its budget (s, None: unknown); known: from a full window."""
        if self.back is not None and now >= self.back[1]:
            self.back = None
        if self.more and now - max([self.more_t] + [t for t, x in self.waits if x >= EDGE_PICTURE_S]) >= self.more_s:
            self.more, self.more_t = self.more - 1, now
        if not known:
            path = max(path or 0.0, self.last or EDGE_START_S + EDGE_MARGIN_S)
        fast = self.fast(now, rate, cap)
        if self.rate != fast:           # another screen: what was found on the last one, and the waits before we saw it
            self.back = self.low_t = None
            self.more = 0 if now - self.more_t < 2.0 else self.more
            self.waits.clear()
            self.pause_t = now
        d = 0 if path is None else EdgeDelay.fields(path, edge_run_s(fast)) + self.more
        if self.back is not None:
            d = max(d, self.back[0])
        d = min(d, EDGE_V2["edge_cap"])
        was, self.now = self.now, max(d, sched)
        if was is not None and self.now > was:
            self.up_t = now
        if self.rate != fast:
            self.rate = fast        # the delay came down with the runs a second
        elif was is not None and self.now < was:
            self.low_t = now
        return d


class EdgeVia:
    """The lockstep host in Per player: helper p does not get seat s's pads (their link broke), so we pass them on. A
    broken link shows in p's own words: it lacks for EDGE_CUT_S what we hold. The first time may be a second's trouble:
    passed on for EDGE_VIA_S[0]. Then longer each time, tried again only while both name the other as linked, and s's
    delay covers the way through us until EDGE_VIA_RAISE_S after. Pure."""

    def __init__(self):
        self.next_t = 0.0           # the next look
        self.stuck = []
        self.held = {}              # (p, s) -> (the last frame p said it holds of s, since when)
        self.via = {}               # (p, s) -> passed on until
        self.tries = {}             # (p, s) -> [how long the last time, when it ended]
        self.raised = {}            # (p, s) -> s's delay covers the way until
        self.sent = {}              # (p, s) -> (the last frame passed on, when)
        self.far = {}               # helper seat -> EdgeDelay with its round trips to us
        self.out = {}               # helper seat -> (when, its longest way from us then, s)
        self.rate = {}              # helper seat -> the datagrams with passed pads alone it may cause (LS_BUNDLE_FPS)

    def look(self, e, now, linked=lambda p, s: True, takes=lambda p: True):
        """After what the others said: [(p, s)] newly without a link for longer than a moment. self.stuck: those a
        helper that takes no passed-on pads has waited for LS_LOST_S."""
        out, self.stuck = [], []
        self.next_t = now + EDGE_CUT_S / 5
        live = [s for s in range(e.nsrc) if s != e.seat and e.last_delay(s) != EDGE_DROP]
        for k in [k for k in self.via if k[1] not in live]:
            del self.via[k]
        for p in e.words:
            has = e.peer_have[p]
            for s in live:
                if s == p:
                    continue
                k = p, s
                was = self.held.get(k)
                if was is None or was[0] != has[s] or has[s] >= e.have[s]:
                    self.held[k] = has[s], now
                elif now - was[1] >= EDGE_CUT_S and not takes(p):
                    if now - was[1] >= LS_LOST_S:
                        self.stuck.append(k)
                elif now - was[1] >= EDGE_CUT_S and k not in self.via:
                    secs, ended = self.tries.get(k, (0.0, -1e9))
                    first, least, most = EDGE_VIA_S
                    secs = first if now - ended > 10.0 + secs else min(most, max(least, 2 * secs))
                    self.tries[k] = [secs, 1e18]
                    self.via[k] = now + secs
                    if secs > first:
                        if self.raised.get(k, 0.0) <= now:
                            out.append(k)
                        self.raised[k] = 1e18
        e.words.clear()
        for k in [k for k, until in self.via.items() if now >= until and linked(*k)]:
            del self.via[k]
            self.tries[k][1] = now
            self.held[k] = self.held.get(k, (None,))[0], now
            if k in self.raised:
                self.raised[k] = now + EDGE_VIA_RAISE_S
        return out

    def passed(self, e, p, now, alone=False):
        """The entries (seat, first frame, pads) for helper p: what it lacks of the seats it does not hear. alone: they
        would be a datagram of their own, of which it gets LS_BUNDLE_FPS a second at most."""
        out, sent = [], {}
        for k in [k for k in self.via if k[0] == p] if self.via else ():
            s, a = k[1], e.peer_have[p][k[1]] + 1
            upto, t = self.sent.get(k, (-1, -1e9))
            b = min(e.have[s] + 1, a + EDGE_VIA_PADS)
            if a < b and (b - 1 > upto or now - t >= LS_RESEND_S):
                pads = [e.pads[s].get(f) for f in range(a, b)]
                if None not in pads:
                    out.append((s, a, pads))
                    sent[k] = b - 1, now
        if out and alone and not self.rate.setdefault(p, Bucket(LS_BUNDLE_FPS, LS_BUNDLE_BURST, now)).take(now):
            return []
        self.sent.update(sent)
        return out

    def way(self, t, p, rtt):
        self.far.setdefault(p, EdgeDelay()).internet(t, rtt)

    def extra(self, e, s, now):
        """How much longer (s) seat s's pads take to the players they reach through us: from us to the furthest."""
        return max([self._out(p, now) for (p, x), until in self.raised.items()
                    if x == s and now < until and e.last_delay(p) != EDGE_DROP] or [0.0])

    def _out(self, p, now):
        t, x = self.out.get(p, (-1e9, 0.0))
        if now - t >= 1.0 and p in self.far:
            x = max([v / 2 for v, _ in self.far[p]._kept("internet", now)] or [x])
            self.out[p] = now, x
        return x


