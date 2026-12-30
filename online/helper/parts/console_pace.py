class RoundTrips:
    """What our Saturn's waits for bundles say about its line, whatever kind that is: the round trip, whether it has room
    for a packet every run, and the input delay it asks for. All of it measured in the game, nothing known beforehand."""

    def __init__(self):
        self.rtt = None                 # smoothed: a bundle sent to the end of our Saturn's wait for it
        self.t = 0.0                    # when the last wait was measured
        self.spike = None               # (first, last) wait of the current spell of spike round trips
        self.loops = collections.deque(maxlen=LS_LOOP_RUNS)   # each bundle: our pad in to it back, less our lead
        self.loop = None                # at the last wait: LS_LOOP_Q of those plus the round trip
        self.samples = collections.deque(maxlen=256)    # (when, s) each wait's round trip, for --sync edge
        self.need = 0                   # frames of input delay its loop asks for (0: it has not waited)
        self.ask = None                 # the last wait's ask as a time (s): the host counts it in runs at its rate
        self.waits = 0                  # waits measured: the host takes `need` afresh when this changes
        self.wait_run = 0               # the run of the last one
        self.fast = False               # its round trip was short once: every run from then on, unless ...
        self.slow_line = False          # ... sending every run filled its line: rare until it is fast again
        self.slow_n = self.fast_n = 0   # round trips in a row past LS_SLOW_RTT / under LS_FAST_RTT

    def want_every(self):
        return self.fast and not self.slow_line

    def nak_after(self):
        """How long a bundle asked for may be in flight before it is taken as lost."""
        return max(LS_NAK_S, LS_NAK_RTTS * self.rtt) if self.rtt else LS_NAK_S

    def wait(self, run, x, now, fps, rate, every, rare):
        """A wait on `run` ended, x s after its bundle was sent. every, rare: its hook sends every run, or (A6 on) every
        LS_UPK. The ask is the loop the input delay must cover: our pad in to the bundle that plays it back from the
        host (less our lead on the last pad in there), LS_LOOP_Q of the last LS_LOOP_S of bundles', plus the round trip."""
        self.samples.append((now, x))
        self._smooth(x, now)
        self.t = now
        self.fast = self.fast or self.rtt <= LS_FAST_RTT
        if self.loops:
            # every bundle's time back, not this wait's: a wait happens only on a bundle later than the delay
            # covers, so a loop timed on waits alone is the delay or more and the ask would climb to the cap
            q = sorted(list(self.loops)[-ls_runs(LS_LOOP_S, rate):])
            self.loop = q[min(len(q) - 1, int(LS_LOOP_Q * len(q)))] + self.rtt
        # a rare hook's pad reaches us up to LS_UPK - 1 runs after its run: the loop misses that much
        ask = max(self.loop or 0.0, self.rtt)
        self.need = int(math.ceil(ask * max(fps, 1.0))) + ls_margin(fps) + (LS_UPK - 1) * rare
        # no rate yet: the count above is all it asks (a first wait spans the start)
        # (the first seconds' runs/s has the wait in it, and a hook about to send every run is late once)
        late = (LS_UPK - 1) * (rare and not self.want_every())
        self.ask = ask + late / max(fps, LS_RATE_FPS[0]) if fps > 0 else None
        self.waits += 1
        self.wait_run = run
        self._line_filled(x, every)

    def _smooth(self, x, now):
        # a spike (a few hundred ms) is not the line: its waits come one after another, and once the delay covers
        # the line they are its only waits, so smoothed in (or quantiled: they are most of the samples) they take
        # the round trip, the ask and the floor under any lowering to the spike for good (#34). Its waits still
        # count (they put a lowering back); only waits that slow for LS_SPIKE_S move the round trip
        spike = False
        if self.rtt is not None and x > LS_SPIKE_X * self.rtt:
            first = now if self.spike is None or now - self.spike[1] > LS_SPIKE_S else self.spike[0]
            self.spike, spike = (first, now), now - first < LS_SPIKE_S
        else:
            self.spike = None
        if spike:
            pass
        elif self.rtt is not None and now - self.t >= LS_RTT_STALE_S:
            self.rtt = 0.8 * min(self.rtt, x) + 0.2 * x     # from a slower spell long gone, or this wait is the
        else:                                               # odd one
            self.rtt = x if self.rtt is None else 0.8 * self.rtt + 0.2 * x

    def _line_filled(self, x, every):
        self.slow_n = self.slow_n + 1 if x > LS_SLOW_RTT else 0
        self.fast_n = self.fast_n + 1 if x <= LS_FAST_RTT else 0
        if every and not self.slow_line and self.slow_n >= LS_SLOW_SAMPLES:
            self.slow_line = True
            log.info("lockstep: round trip %.0f ms sending every run (%d in a row): back to every %d runs",
                     self.rtt * 1000, self.slow_n, LS_UPK)
        elif self.slow_line and self.fast_n >= LS_FAST_SAMPLES:
            self.slow_line = False
            log.info("lockstep: round trip %.0f ms, %d in a row under %.0f ms: every run again", self.rtt * 1000,
                     self.fast_n, LS_FAST_RTT * 1000)


class SendRoom:
    """How many bytes our Saturn can take now without losing one: its hook reads a 16-byte FIFO once or twice a field (A6,
    A4), or (A5, `v2` False) its packets earn them."""

    def __init__(self, seats, width):
        # every packet must earn room for the largest bundle, or a bundle where every pad changed is never sent
        self.burst = max(LS_BURST, 4 + (seats > 8) + seats * width)
        self.burst_max = max(LS_BURST_MAX, self.burst)
        self.credit = 0
        self.win = collections.deque()  # (time, bytes) sent to an A6/A4 hook within the last LS_FIFO_WIN_S
        self.win_bytes = 0
        self.read2 = False              # its hook reads its FIFO twice a field (LS_CAP_READ2): LS_FIFO_WIN2_S
        self.since_step = 0             # bytes sent it since its last packet for a current run (a FIFO read)

    def earn(self):
        self.credit = min(self.credit + self.burst, self.burst_max)

    def forget(self, now):
        """What it has read by now is room again."""
        while self.win and self.win[0][0] <= now - self.win_s():
            self.win_bytes -= self.win.popleft()[1]

    def left(self, v2, loading):
        """loading: it reads nothing, so no more than its FIFO after its last packet."""
        if not v2:
            return self.credit
        if loading:
            return min(LS_FIFO - self.win_bytes, LS_FIFO - self.since_step)
        return LS_FIFO - self.win_bytes

    def spend(self, v2, now, n):
        if v2:
            self.win.append((now, n))
            self.win_bytes += n
            self.since_step += n
        else:
            self.credit -= n

    def wake_in(self, now):
        """Seconds until the FIFO window has room again (A6, A4 with bundles waiting)."""
        return max(0.001, self.win[0][0] + self.win_s() - now) if self.win else LS_FIELD_S

    def win_s(self):
        """No more than LS_FIFO bytes in any window this long: LS_FIFO_WIN2_S for a hook that reads twice a field."""
        return LS_FIFO_WIN2_S if self.read2 else LS_FIFO_WIN_S


class HeldBundles:
    """How many bundles our Saturn's hook had in hand at its steps, as its packets say (LEAD): what the delay is more than
    the line needs."""

    def __init__(self):
        self.held = collections.deque()     # (run, fewest bundles its hook held at a step up to that run)
        self.least = collections.deque()    # ... those with none as low after them: a window's fewest is its first
        self.since = None               # the first run LEAD covers

    def add(self, run, n, rate):
        """Its hook held n bundles at a step up to this run."""
        if self.since is None:
            self.since = run
        lo = run - ls_runs(LS_LOWER_S, rate)
        while self.least and self.least[-1][1] >= n:
            self.least.pop()
        for d in (self.held, self.least):
            d.append((run, n))
            while d and d[0][0] < lo:
                d.popleft()

    def spare(self, rate):
        """(fewest bundles its hook held at a step, the first run that covers) over the last LS_LOWER_S of runs, or
        None before it has that many."""
        win = ls_runs(LS_LOWER_S, rate)
        if not self.held or self.held[-1][0] - self.since < win:
            return None
        lo = self.held[-1][0] - win         # the window at the rate now: it may be shorter than at the last trim
        return next(h for r, h in self.least if r >= lo), max(self.since, lo)


