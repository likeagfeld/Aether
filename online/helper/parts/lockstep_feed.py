class LsFeed:
    """Our Saturn's side of a session: its up packets in, the bundles out at its own pace."""

    def __init__(self, seat, seats, delay, clock=time.monotonic, width=1):
        self.seat, self.seats, self.delay, self.clock, self.width = seat, seats, delay, clock, width
        self.parser = LsUpParser(width)
        # every packet must earn room for the largest bundle, or a bundle where every pad changed is never sent
        self.burst = max(LS_BURST, 4 + (seats > 8) + seats * width)
        self.burst_max = max(LS_BURST_MAX, self.burst)
        self.tail = b""                # the rest of a packet the FIFO window cut (A6, A4): sent before anything else
        self.cut = (0, 0)               # ... the bundles in it
        self.win = collections.deque()  # (time, bytes) sent to an A6/A4 hook within the last LS_FIFO_WIN_S
        self.win_bytes = 0
        self.stalled = False            # its last packet said it waits for a bundle
        self.step_t = None              # when its last packet for a current run came (a step or a wait: a FIFO read)
        self.since_step = 0             # ... and the bytes sent it since
        self.loading = False            # it went quiet past a run's gap after that packet (LS_LOAD_S)
        self.run = -1                   # the latest run of the game's input step we have its pad for
        self.pad = 0
        self.bundles, self.low = {}, 0  # low: no bundle under this frame is held
        self.have = 0                   # bundles held for every frame below this
        self.sent = 0                   # the next bundle to send the Saturn
        self.credit = 0
        self.sent_at = {}
        self.pframe = {}                # bundle frame -> the pad frame it plays, as the host said (the delay moves)
        self.lead = {}                  # bundle frame -> how long our pad for it waited at the host for the last one
        self.pad_t = {}                 # pad frame -> when our Saturn's pad for it reached us
        self.lead_sum = self.lead_n = self.unsent = 0    # bundles already sent past each run when it began
        self.up_bytes = self.down_bytes = self.packets = self.naks = self.gaps = self.resent = 0
        self.aux_raw = {}
        self.aux = dict((k, 0) for k in LS_AUX[1:])
        self.hashes = []                # (frame, hash) not yet passed on
        self.parts = False              # its hook's checks come in parts (LS_CAP_PARTS in a wait's packet)
        self.read2 = False              # its hook reads its FIFO twice a field (LS_CAP_READ2): LS_FIFO_WIN2_S
        self.probe = False              # its hook is a lag probe build (LS_CAP_PROBE)
        self.probe_runs = collections.deque(maxlen=64)  # the runs its watched value changed at, not yet taken
        self.probe_last = None
        self.digest = hashlib.sha1()
        self.digests = []               # (frames, hex) at each LS_DIGEST_EVERY
        self.hash_log = None            # a bench's file: "run hash" for each state hash our console sent
        self.stuck = StuckReport()
        self.last_rx = clock()
        self.down_rx = 0                # bytes sent it when its last bytes came (a silence's "sent it since")
        self.keepalive = False          # its hook sends an old run when it has sent nothing for a few fields
        self.max_quiet = 0.0            # the longest silence from our Saturn since its first keepalive
        self.p1_start = None            # the first frame P1's pad holds START
        self.v2, self.queue, self.queue_v2 = False, LS_QUEUE, LS_QUEUE2
        self.probe_t = None
        self.waiting = None             # the run our Saturn said it waits for
        self.wait_t = 0.0               # ... since
        self.waited = collections.deque(maxlen=64)  # (when, s) each of its waits that ended, for Per player
        self.waited_long = [0, 0.0]     # those that may cost a picture (EDGE_PICTURE_S): how many, s in all
        self.rtt = None                 # smoothed: a bundle sent to the end of our Saturn's wait for it (the modem)
        self.rtt_t = 0.0                # when the last wait was measured
        self.spike = None               # (first, last) wait of the current spell of spike round trips
        self.loops = collections.deque(maxlen=LS_LOOP_RUNS)   # each bundle: our pad in to it back, less our lead
        self.loop = None                # at the last wait: LS_LOOP_Q of those plus the modem's round trip
        self.rtt_samples = collections.deque(maxlen=256)    # (when, s) each wait's round trip, for --sync edge
        self.lead_f = -1                # the newest bundle a LEAD sample was taken on
        self.lead_samples = collections.deque(maxlen=256)   # (when, s) each step's LEAD bound on it (A4), for edge
        self.fifo_samples = collections.deque(maxlen=256)   # (when, s) a bundle's wait for the FIFO window, for edge
        self.ready_t = {}               # frame -> when it could go (inside the queue, not loading): its FIFO wait
        self.resent_fr = set()          # frames sent again by a go-back: their sent_at is the later copy's
        self.gap_t = None               # the first packet after a silence: bundles sent before it may have sat out
        self.need = 0                   # frames of input delay its loop asks for (0: it has not waited)
        self.waits = 0                  # waits measured: the host takes `need` afresh when this changes
        self.wait_run = 0               # the run of the last one
        self.v3 = False                 # its hook took a LS_RATE: its packets carry LEAD
        self.every = False              # its hook says it sends every run
        self.can_reset = False          # its hook takes LS_RESET
        self.leaving = False            # its player pressed A+B+C+Start: its pad is idle from that run on
        self.leave_t = None             # when it was pressed
        self.leave_down = False         # LEAD's leave bit in its latest packet for a current run
        self.leave_hook = False         # LEAD said it, not ctl: this hook resets its console itself (ls_leave_watch)
        self.leave_back = False         # it was silent LS_LEAVE_GONE_S after that, and its next packet is not in yet
        self.leave_again = False        # ... and that packet came: the hold counted again from it, once a leave
        self.lead_t = None              # when its last packet with a LEAD came
        self.fast = False               # its round trip was short once: every run from then on, unless ...
        self.slow_line = False          # ... sending every run filled its line: rare until it is fast again
        self.slow_n = self.fast_n = 0   # round trips in a row past LS_SLOW_RTT / under LS_FAST_RTT
        self.load_end = 0.0             # ... and when its first packet after one came
        self.load_t = None              # when our Saturn last showed it was loading: a go-back or an old-run keepalive
        self.rate_t, self.rate_tries = None, 0
        self.held = collections.deque()     # (run, fewest bundles its hook held at a step up to that run)
        self.least = collections.deque()    # ... those with none as low after them: a window's fewest is its first
        self.held_from = None           # the first run LEAD covers
        self.fps_mark = (clock(), 0)
        self.fps = 0.0
        self.measured = 60.0            # the game's step rate (ls_step_rate of fps, once two seconds agree)
        self.rate_seen, self.rate_slow = None, False    # the last second's; a wait or a pause in this one
        self.said = None                # the most its game can step at now, as its hook says with LS_TURN
        self.use_said = False           # ... which the host's feed counts by while the active player is on
        self.over = 0                   # seconds in a row that read faster than its word (LS_SAID_OVER: wrong, for good)
        self.rated = False              # two seconds have agreed: the rate held is measured, not the 60 it begins at
        self.run_t = None               # when its last new run came
        self.ask = None                 # the last wait's ask as a time (s): the host counts it in runs at its rate
        self.nak_bad = 0                # its rx error count at the last go-back
        self.turns = False              # its hook says who competes (LS_CAP_TURN)
        self.turn = None                # (run, a bit per player competing then), its latest
        self.ended = None               # the run its game last ended its own turn at, inside a LOCAL
        self.exact = collections.OrderedDict()  # run -> the pad its hook played there, if it played the run alone
        self.maybe = None               # (run, pad) of its newest run: its pad there, not yet known to be played
        self.hook_left = False          # its hook's LEAD has said its player leaves: its own pad is idle to it since
        self.loc = None                 # (row place, first run, limit): the runs it may play alone, as the host says
        self.loc_sent, self.loc_t = None, 0.0   # the limit it was last sent, and when
        self.places = False             # its hook takes the seat its console plays (LS_CAP_PLACE)
        self.place = seat if seat < seats else None     # that seat (None: it watches), kept by the session
        self.left = 0                   # a bit per seat whose player left: a watcher's L and R pass them (lsnet LS_VIEW)
        self.place_sent, self.place_t = None, 0.0

    @property
    def rate(self):
        """The step rate: as measured, and no more than the hook says (a game may run under its nominal rate). Its word
        waits for a measured rate or an ask: before either the delay is a count of runs, no time to convert."""
        return min(self.measured, self.cap or 60.0) if self.rated or self.ask is not None else self.measured

    @property
    def cap(self):
        """The most the hook says its game can step at, or None: not said, switched off, or proved wrong."""
        return self.said if self.use_said and self.over < LS_SAID_OVER else None

    @rate.setter
    def rate(self, v):
        self.measured = v

    def _unwrap(self, fr8):
        base = self.run + 1
        r = (base & ~0xFF) | fr8
        if r < base - 128:
            r += 256
        elif r > base + 127:
            r -= 256
        return r

    def feed(self, data):
        """[(frame, pad)]: the pads this data made known, each for the frame it is played in."""
        self.up_bytes += len(data)
        now = self.clock()
        if not self.parser.buf and self.stuck.take(data):
            return []                   # a freeze report: not a sign of life (the silence log's timer runs on)
        if self.keepalive:
            self.max_quiet = max(self.max_quiet, now - self.last_rx)
        self.leave_back = self.leave_back or self.leave_gone(now)
        self.last_rx, self.down_rx = now, self.down_bytes
        out = []
        for up in self.parser.feed(data):
            fr8, pad, info, lead = up
            self.packets += 1
            self.stalled = bool(info & LS_STALL)
            if info & LS_CAP_TURN and not info & LS_VALID:
                self.turns = True
            if info & LS_CAP_PLACE and not info & LS_VALID:
                self.places = True
            if info & LS_CAP_PARTS and not info & LS_VALID:
                self.parts = True
            if info & LS_CAP_READ2 and not info & LS_VALID and not self.read2:
                self.read2 = True
                log.info("lockstep: our Saturn's hook reads its FIFO twice a field: the window is %.1f ms",
                         self.win_s() * 1000)
            if info & LS_CAP_PROBE and not info & LS_VALID:
                self.probe = True
            if self.parser.v2 and not self.v2:
                self.v2, self.queue = True, self.queue_v2
            if not self.v2:
                self.credit = min(self.credit + self.burst, self.burst_max)
            r = fr8 if self.run < 0 else self._unwrap(fr8)
            if info & LS_CAP_ENDED and not info & LS_VALID and up.hist is None and self.loc is not None and \
                    r >= self.loc[1]:
                self.ended = r
                if self.maybe is not None and self.maybe[0] >= r:
                    self.maybe = None
            if up.hist is not None:
                # a run it played alone, or its last runs again from a wait: bundles up to r are no use to it
                for k, x in enumerate((pad,) + up.hist):
                    if self.loc is not None and r - k >= self.loc[1]:
                        self.exact.setdefault(r - k, x)
                self.sent = max(self.sent, r + 1)
                if r < self.run:
                    continue
            if r > self.run >= 0 and not info & LS_STALL:
                gap = now - self.step_t if self.step_t is not None else 0.0
                # before its first LEAD too: a load there made a bundle sent before it a round trip of 2.5 s
                k = LS_UPK if self.v2 and not self.every else 1
                if gap > (2.0 * k / max(self.fps, LS_LOAD_FPS) if self.fps else k / 60.0 + LS_LOAD_S):
                    self.gap_t = now
                if self.v3 and lead is not None:
                    self._lead_sample(r, lead, now)
            if r >= self.run:
                if self.loading:
                    self.load_end = now
                self.step_t, self.since_step, self.loading = now, 0, False
            if lead is not None:
                self._lead(max(r, self.run), lead, now, r >= self.run)
            # a run's first packet may be the run its game ends the turn at, said only by the wait after it: its pad
            # counts as played once the console is past the run, or says its wait there is over
            if self.maybe is not None and (r > self.maybe[0] or r == self.maybe[0] and up.hist is None and
                                           not info & (LS_VALID | LS_STALL | LS_CAP_ENDED)):
                self.exact.setdefault(*self.maybe)
                self.maybe = None
            if r > self.run:
                self.maybe = (r, 0 if self.hook_left else pad)
            while len(self.exact) > LS_KEEP:
                self.exact.popitem(last=False)
            if self.leaving:
                pad = 0
            if r < self.run:
                self.keepalive = True
                self.load_t = now               # an old run: the hook keeps the line alive through a load
            self.rate_slow = self.rate_slow or bool(info & LS_STALL)
            if info & LS_STALL and r >= self.run and self.waiting is None:
                self.waiting, self.wait_t = r, now
            if r <= self.run:
                if r == self.run and info & LS_VALID and self.probe and r % 8 == 6:
                    self._probe_age(r, info & 0x3F)     # a probe hook's step after a wait in its pad read
                if r == self.waiting and not info & LS_STALL:     # an A6 hook says its wait ended
                    self._waited(now)
                # a modem line holds bundles longer than LS_NAK_S: go back on a lost one, not a late one
                if (info & LS_STALL and r == self.run and self.sent > r and
                        (now - self.sent_at.get(r, 0.0) >= self.nak_after() or self.aux["rx_bad"] > self.nak_bad)):
                    self.naks += 1
                    self.resent += self.sent - r
                    self.sent = r
                    self.load_t = now           # a go-back: the bundles in flight measure nothing
                    self.nak_bad = self.aux["rx_bad"]
                continue
            if self.waiting is not None and r > self.waiting:
                self._waited(now)
            if self.run >= 0 and r > self.run + 1:
                self.gaps += r - self.run - 1
                out += [(q + self.delay, self.pad) for q in range(self.run + 1, r)]
                for q in range(self.run + 1, r):
                    self._pad_in(q + self.delay, now)
            self.run, self.pad = r, pad
            self.rate_slow = self.rate_slow or (self.run_t is not None and
                                                now - self.run_t > 1.0 / LS_LOAD_FPS + LS_LOAD_S)
            self.run_t = now
            if now - self.fps_mark[0] >= 1.0:
                self.fps = (r - self.fps_mark[1]) / (now - self.fps_mark[0])
                self.fps_mark = (now, r)
                self._rate_in()
            out.append((r + self.delay, pad))
            self._pad_in(r + self.delay, now)
            self.lead_sum += max(0, self.sent - r)
            self.lead_n += 1
            self.unsent += self.sent <= r
            if info & LS_VALID:
                kind, v = r % 4, info & 0x3F
                if kind == 0:
                    self.hashes.append((r, v))
                    del self.hashes[:-LS_CHECKS_KEEP]
                    if self.hash_log:
                        self.hash_log.write("%d %02x\n" % (r, v))
                elif self.probe and r % 8 == 6:
                    self._probe_age(r, v)
                elif self.turns and kind == 2:
                    self.turn = (r, v)
                    self.said = 30.0 if v & LS_TURN_HALF else 60.0
                else:
                    k = LS_AUX[2 if self.turns and r % 8 == 7 else kind]
                    if k in self.aux_raw:
                        self.aux[k] += (v - self.aux_raw[k]) & 0x3F
                    self.aux_raw[k] = v
        return out

    def _rate_in(self):
        """A second's runs/s is in. The step rate follows it once two seconds in a row agree, and never down on a
        second our Saturn waited or paused in (a wait and a load read slow)."""
        if self.over < LS_SAID_OVER:
            self.over = self.over + 1 if self.said and self.fps > self.said * (1 + LS_RATE_SNAP) else 0
        c = ls_step_rate(self.fps)
        if self.rate_slow and c > self.measured:
            c = ls_rate_up(self.fps)        # a faster second that held a wait read low: the next of 60, 30, 20 up
        ok, self.rate_slow = c > self.measured or not self.rate_slow, False
        seen = self.rate_seen
        # two seconds agree when near each other, or when both read faster than the rate held (the first of a faster
        # screen's seconds is part the slower one's)
        agree = seen is not None and (ls_rate_near(c, seen) or
                                      min(c, seen) > self.measured and not ls_rate_near(seen, self.measured))
        self.rated = self.rated or bool(ok and agree)
        if ok and agree and not ls_rate_near(c, self.measured):
            self.measured = c
        self.rate_seen = c if ok else None

    def _lead_sample(self, r, lead, now):
        """A4: the hook held bundle r + lo - 1 at run r's step and sent this packet right after, so its arrival less
        that bundle's send bounds the modem round trip from above (lo: LEAD, the fewest held since its last packet)."""
        lo = lead & LS_LEAD_NONE
        f = r + lo - 1
        sent = self.sent_at.get(f)
        if not 1 <= lo < LS_LEAD_NONE or sent is None or self.loading or f in self.resent_fr or \
                (self.load_t is not None and sent <= self.load_t) or (self.gap_t is not None and sent <= self.gap_t):
            return
        if f <= self.lead_f:            # no newer bundle came: that one only grew older in the hook's queue
            return
        self.lead_f = f
        if now > sent:
            self.lead_samples.append((now, now - sent))

    def _probe_age(self, r, v):
        """v: runs since the probe's value changed, at run r (63: too old to place)."""
        if v < 63 and r - v != self.probe_last:
            self.probe_last = r - v
            self.probe_runs.append(r - v)

    def _pad_in(self, pf, now):
        self.pad_t.setdefault(pf, now)
        self.pad_t.pop(pf - LS_KEEP, None)

    def add(self, frame, row, pframe=None, lead=None):
        """Bundle `frame`, which plays pad frame `pframe`; our pad for it waited `lead` s at the host for the last one
        in (None: not known; its first copy says)."""
        if self.have <= frame < self.have + LS_KEEP:    # a frame past this comes again: the host re-sends from `have`
            self.bundles[frame] = bytes(row)
            self.low = min(self.low, frame)     # our Saturn's run may be past what is still to come
            if self.sent <= frame < self.run + self.queue and self.run >= 0 and not self.loading:
                self.ready_t.setdefault(frame, self.clock())
            if pframe is not None and lead is not None and frame not in self.pframe:
                self.pframe[frame], self.lead[frame] = pframe, lead
                pad = self.pad_t.pop(pframe, None)      # once: a raise's repeats play a pad already back
                if pad is not None and (self.load_t is None or pad > self.load_t):
                    self.loops.append(max(0.0, self.clock() - pad - lead))
        while self.have in self.bundles:
            b = self.bundles[self.have]
            if self.p1_start is None and self.have >= self.delay and b and self.width != LS_TRANSPORT and \
                    int.from_bytes(b[:self.width], "big") not in (LS_SYNC[self.width], LS_ABSENT[self.width]) and \
                    b[0] & LS_START_BIT:
                self.p1_start = self.have
            self.digest.update(b)
            self.have += 1
            if self.have % LS_DIGEST_EVERY == 0:
                self.digests.append((self.have, self.digest.hexdigest()[:16]))
        while self.low < self.sent - LS_KEEP:
            if self.bundles.pop(self.low, None) is not None:
                self.ready_t.pop(self.low, None)
                self.pframe.pop(self.low, None)
                self.lead.pop(self.low, None)
            self.low += 1

    def _lead(self, run, lead, now, current):
        if not self.v3:
            log.info("lockstep: our Saturn's hook takes LS_RATE (A4)")
        self.v3, self.every = True, bool(lead & LS_LEAD_EVERY)
        self.can_reset = bool(lead & LS_LEAD_RESET)
        self.hook_left = self.hook_left or bool(lead & LS_LEAD_LEAVE)
        if lead & LS_LEAD_LEAVE and not self.leaving:
            self.leaving, self.leave_t = True, now
            log.info("lockstep: our player pressed A+B+C+Start at run %d: leaving the game", run)
        if current:                     # a keepalive's old run carries pad 0, not a release
            self.leave_down = bool(lead & LS_LEAD_LEAVE)
        self.leave_hook = self.leave_hook or bool(lead & LS_LEAD_LEAVE)
        self.lead_t = now
        if self.leave_back:             # counted as gone, but it was in a load: its hold counts again from here,
            self.leave_back = False     # once (a wait heard only every LS_LEAVE_GONE_S would never end it)
            if not self.leave_again:
                self.leave_again, self.leave_t = True, now
        if lead & LS_LEAD_NONE == LS_LEAD_NONE:
            return
        self._hold(run, lead & LS_LEAD_NONE)

    def _hold(self, run, n):
        """Its hook held n bundles at a step up to this run."""
        if self.held_from is None:
            self.held_from = run
        lo = run - ls_runs(LS_LOWER_S, self.rate)
        while self.least and self.least[-1][1] >= n:
            self.least.pop()
        for d in (self.held, self.least):
            d.append((run, n))
            while d and d[0][0] < lo:
                d.popleft()

    def local(self, seat, x, lim):
        """The host's word: our Saturn may play runs [x, lim) from its own pad, in row place `seat` (lim <= x: none)."""
        if lim <= x:
            self.loc = None
            return
        if self.loc is None or self.loc[1] != x:
            self.loc_sent = None
            for run in [run for run in self.exact if run < x]:
                del self.exact[run]
        elif lim < self.loc[2]:
            return
        self.loc = (seat, x, lim)

    def leave_held(self, now):
        """Its player still holds A+B+C+Start, at most LS_LEAVE_HOLD_S from the press; not once it has gone."""
        return self.leave_may_hold(now) and not self.leave_gone(now)

    def leave_may_hold(self, now):
        """As leave_held, for a console that has gone too: no packet showed the release."""
        return self.leave_down and self.leave_t is not None and now - self.leave_t < LS_LEAVE_HOLD_S

    def leave_gone(self, now):
        """Its hook said A+B+C+Start, then nothing for LS_LEAVE_GONE_S: it reset its console. Not a transport game's
        (WarCraft II), which says it leaves and stays, silent through a load, until our RESET."""
        return self.leave_hook and self.width != LS_TRANSPORT and now - self.last_rx >= LS_LEAVE_GONE_S

    def spare(self):
        """(fewest bundles its hook held at a step, the first run that covers) over the last LS_LOWER_S of runs, or
        None before it has that many."""
        win = ls_runs(LS_LOWER_S, self.rate)
        if not self.held or self.held[-1][0] - self.held_from < win:
            return None
        lo = self.held[-1][0] - win         # the window at the rate now: it may be shorter than at the last trim
        return next(h for r, h in self.least if r >= lo), max(self.held_from, lo)

    def link(self):
        """What the host adapts the delay to: its hook's queue, its ask, waits measured and the last one's run, and
        LEAD (fewest bundles held over the last LS_LOWER_S of runs, and the first run that covers; held None: unknown)."""
        sp = self.spare()
        return dict(queue=self.queue, need=self.need, ask=self.ask, waits=self.waits, wait_run=self.wait_run,
                    held=None if sp is None else min(sp[0], 254), held_from=0 if sp is None else sp[1])

    def hook_text(self):
        if not self.v2:
            return "A5"
        if not self.v3:
            return "A6 (queue %d)" % self.queue
        h = sorted(x for _, x in self.held)
        return "A4 (queue %d, %s%s, bundles held over the last %d runs: fewest %s, median %s, most %s)" % (
            self.queue, "every run" if self.every else "every %d runs" % LS_UPK,
            ", checks in parts" if self.parts else "", ls_runs(LS_LOWER_S, self.rate),
            *(("-",) * 3 if not h else (h[0], h[len(h) // 2], h[-1])))

    def want_every(self):
        return self.fast and not self.slow_line

    def _waited(self, now):
        """Our Saturn's wait for a bundle ended (an A5 hook says so only with its next run, so the game's own time is in
        it): the modem's round trip, from when we sent the bundle, which paces the line. The ask is the loop the input
        delay must cover: our pad in to the bundle that plays it back from the host (less our lead on the last pad in
        there), LS_LOOP_Q of the last LS_LOOP_S of bundles' (`add`), plus that round trip. A wait that spans a load
        measures nothing, and a pad in before a load is no loop."""
        sent = self.sent_at.get(self.waiting)
        if self.loc is not None and self.loc[1] <= self.waiting < self.loc[2]:
            self.waiting = None         # a run it may play alone: the limit's packet may have ended the wait, no bundle
            return
        if sent is not None and self.load_t is not None and sent <= self.load_t:
            log.info("lockstep: a wait on run %d spans a load (%.0f ms): not a round trip", self.waiting,
                     (now - sent) * 1000)
            self.waiting = None
            return
        self.waited.append((now, now - self.wait_t))
        if now - self.wait_t >= EDGE_PICTURE_S:     # a stall alone says little: most are over within the same picture
            self.waited_long[0] += 1
            self.waited_long[1] += now - self.wait_t
        if self.waiting in self.sent_at:
            x = now - self.sent_at[self.waiting]
            self.rtt_samples.append((now, x))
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
            elif self.rtt is not None and now - self.rtt_t >= LS_RTT_STALE_S:
                self.rtt = 0.8 * min(self.rtt, x) + 0.2 * x     # from a slower spell long gone, or this wait is the
            else:                                               # odd one
                self.rtt = x if self.rtt is None else 0.8 * self.rtt + 0.2 * x
            self.rtt_t = now
            self.fast = self.fast or self.rtt <= LS_FAST_RTT
            if self.loops:
                # every bundle's time back, not this wait's: a wait happens only on a bundle later than the delay
                # covers, so a loop timed on waits alone is the delay or more and the ask would climb to the cap
                q = sorted(list(self.loops)[-ls_runs(LS_LOOP_S, self.rate):])
                self.loop = q[min(len(q) - 1, int(LS_LOOP_Q * len(q)))] + self.rtt
            rare = self.v2 and not self.every
            # a rare hook's pad reaches us up to LS_UPK - 1 runs after its run: the loop misses that much
            ask = max(self.loop or 0.0, self.rtt)
            self.need = int(math.ceil(ask * max(self.fps, 1.0))) + ls_margin(self.fps) + (LS_UPK - 1) * rare
            # no rate yet: the count above is all it asks (a first wait spans the start)
            # (the first seconds' runs/s has the wait in it, and a hook about to send every run is late once)
            late = (LS_UPK - 1) * (rare and not self.want_every())
            self.ask = ask + late / max(self.fps, LS_RATE_FPS[0]) if self.fps > 0 else None
            self.waits += 1
            self.wait_run = self.waiting
            self.slow_n = self.slow_n + 1 if x > LS_SLOW_RTT else 0
            self.fast_n = self.fast_n + 1 if x <= LS_FAST_RTT else 0
            if self.every and not self.slow_line and self.slow_n >= LS_SLOW_SAMPLES:
                self.slow_line = True
                log.info("lockstep: round trip %.0f ms sending every run (%d in a row): back to every %d runs",
                         self.rtt * 1000, self.slow_n, LS_UPK)
            elif self.slow_line and self.fast_n >= LS_FAST_SAMPLES:
                self.slow_line = False
                log.info("lockstep: round trip %.0f ms, %d in a row under %.0f ms: every run again", self.rtt * 1000,
                         self.fast_n, LS_FAST_RTT * 1000)
        self.waiting = None

    def nak_after(self):
        return max(LS_NAK_S, LS_NAK_RTTS * self.rtt) if self.rtt else LS_NAK_S

    def room(self, now):
        """Bytes the Saturn can take now: an A5 hook's credit, or what the FIFO window has left (A6, A4), and while it
        loads no more than its FIFO after its last packet."""
        if not self.v2:
            return self.credit
        while self.win and self.win[0][0] <= now - self.win_s():
            self.win_bytes -= self.win.popleft()[1]
        if self.v3 and not self.loading and not self.stalled and self.step_t is not None and \
                now - self.step_t >= (1 if self.every else LS_UPK) / max(self.fps, LS_LOAD_FPS) + LS_LOAD_S:
            self.loading = True                     # from its last packet on: a wait that spans it is no round trip
            self.load_t = max(self.load_t or 0.0, self.step_t)
        if self.loading:
            return min(LS_FIFO - self.win_bytes, LS_FIFO - self.since_step)
        return LS_FIFO - self.win_bytes

    def _spend(self, now, n):
        if self.v2:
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

    def out(self):
        """Bytes for the Saturn now: never more than its queue - 1 past its run, within a budget earned per packet it
        sent (A5) or the FIFO window (A6, which sends rarely and takes a span for bundles that repeat the last one)."""
        data = b""
        idle = bytes(self.seats * self.width)
        now = self.clock()
        # a transport game's seat never gets its own slot back (its hook keeps its own): a 2-seat bundle is one FIFO window
        own = self.seat * self.width if self.width == LS_TRANSPORT and self.seat < self.seats else None
        row = (lambda b: b[:own] + idle[:self.width] + b[own + self.width:]) if own is not None else (lambda b: b)
        if self.run < 0:
            return data
        if self.tail:
            n = max(0, min(len(self.tail), self.room(now)))
            data, self.tail = self.tail[:n], self.tail[n:]
            self._spend(now, n)
            if self.tail:
                self.down_bytes += n
                return data
            if now - self.sent_at.get(self.cut[0], now) > LS_LOAD_S:    # a load kept it: it is on its way only now
                for fr in range(*self.cut):
                    self.sent_at[fr] = now
        if not self.v2 and (self.probe_t is None or now - self.probe_t >= LS_PROBE_S):
            self.probe_t = now
            data += ls_pad_reset(ls_span(self.sent, 0))
        want = self.want_every()
        every = LS_RATE_S if self.v3 or self.rate_tries < LS_RATE_TRIES else LS_RATE_SLOW_S
        if self.v2 and (self.v3 and self.every != want or not self.v3) and \
                (self.rate_t is None or now - self.rate_t >= every) and self.room(now) >= 5:
            self.rate_t = now
            self.rate_tries += not self.v3
            pkt = ls_pad_reset(ls_rate(self.sent, 1 if want else LS_UPK))
            self._spend(now, len(pkt))
            data += pkt
        # a limit its run is past is never sent: the hook takes `to` as the frame nearest its run with that low byte
        if self.loc is not None and self.v2 and self.loc[2] > self.run and self.room(now) >= 6 and \
                (self.loc[2] != self.loc_sent or now - self.loc_t >= 2 * LS_RESEND_S):
            seat, x, lim = self.loc
            pkt = ls_pad_reset(ls_local(lim, lim - x, seat))
            self._spend(now, len(pkt))
            data += pkt
            self.loc_sent, self.loc_t = lim, now
        if self.places and self.v2 and self.room(now) >= 6 and \
                ((self.place, self.left) != self.place_sent or now - self.place_t >= LS_PLACE_S):
            pkt = ls_pad_reset(ls_local(self.left, 0, 0xFF if self.place is None else self.place))
            self._spend(now, len(pkt))
            data += pkt
            self.place_sent, self.place_t = (self.place, self.left), now
        end = self.run + self.queue          # first frame past the window
        while self.sent < self.have and self.sent < end:
            prev = row(self.bundles.get(self.sent - 1, idle)) if self.sent else idle
            n = 1
            if self.v2 and row(self.bundles[self.sent]) == prev:
                # sent before, each goes alone: a hook takes no packet that begins before the bundle it needs, and it may
                # have moved on since it asked
                while (self.sent not in self.sent_at and n < 255 and self.sent + n < min(self.have, end) and
                       row(self.bundles[self.sent + n]) == prev):
                    n += 1
                pkt = ls_span(self.sent, n)
            else:
                pkt = ls_down(self.sent, prev, row(self.bundles[self.sent]), self.width)
            pkt = ls_pad_reset(pkt)
            room = self.room(now)
            # a packet is cut at the window, its rest first in the next, so the window stays full (#38); a transport
            # game's bundle, one window by design, is cut only if it is larger
            if len(pkt) > room and not (self.v2 and room > 0 and (len(pkt) > LS_FIFO or self.width != LS_TRANSPORT)):
                break
            if len(pkt) > room:
                pkt, self.tail, self.cut = pkt[:room], pkt[room:], (self.sent, self.sent + n)
            data += pkt
            self._spend(now, len(pkt))
            for fr in range(self.sent, self.sent + n):
                if fr in self.sent_at:
                    self.resent_fr.add(fr)
                ready = self.ready_t.pop(fr, None)
                if ready is not None and fr not in self.resent_fr and not self.loading and \
                        (self.load_t is None or ready > max(self.load_t, self.load_end)):
                    self.fifo_samples.append((now, now - ready))
                self.sent_at[fr] = now
                self.sent_at.pop(fr - self.queue, None)
                self.resent_fr.discard(fr - self.queue)
            self.sent += n
            if self.tail:
                break
        self.down_bytes += len(data)
        return data


