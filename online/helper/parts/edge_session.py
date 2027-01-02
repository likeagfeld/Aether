class EdgeSession:
    """--sync edge's per-helper core (#20 B1 points 2-4), no socket or clock of its own. Each helper decides its own
    seat's pad for frame f from its console's run sample(f) and sends it to every other helper (D_LS_EDGE); a frame is
    released once every seat's pad for it is in and it is under the lockstep host's horizon (its run + EDGE_AHEAD).
    The host alone adds schedule entries (frame, seat, delay): a change lands at or past its horizon; EDGE_DROP plays
    the seat as an idle pad from the frame; a later delay entry for it is its join. A port entry (EDGE_PORT | port,
    source) changes whose pad the port plays from its frame: a seat decides its own pads whatever port plays them.
    Sources seats..nsrc-1 are the watching consoles: dropped from frame 0 until a port takes one."""

    def __init__(self, seat, seats, delay, host=False, host_seat=0, width=1, now=0.0, nsrc=None, stick=False):
        self.seat, self.seats, self.is_host, self.host_seat, self.width = seat, seats, host, host_seat, width
        self.nsrc = min(EDGE_PORT - 1, max(seats, nsrc or 0))   # sources that may decide pads: D_LS_EDGE's `have` count
        self.base = delay
        self.sched = [(0, s, delay) for s in range(seats)]
        self._tl, self._tl_n = None, -1
        self._most = None                           # per seat and entry of _tl: the latest run played before it
        self.pads = [{} for _ in range(self.nsrc)]  # source -> frame -> decided pad
        self.have = [-1] * self.nsrc                # the highest frame held of each source with every one before it
        self.peer_have = {}                         # helper seat -> its have list
        self.peer_nsched = {}                       # helper seat -> schedule entries it holds
        self.heard = {}                             # helper seat -> when its last D_LS_EDGE came
        self.budgets = {}                           # player seat -> its last budget (s)
        self.budget = None                          # ours (s), sent to the host
        self.t0 = now
        self.mine = {}                              # our console's pad per run
        self.own_next = 0                           # the next run our console sends
        self.last_own = 0
        self.last_run = -1                          # the run it was sampled at
        self.floor = 0                              # our seat's delay at least, whatever the schedule says (EdgeOwn)
        self.behind = None                          # the frame a lowering not yet caught up with landed at
        self.stick = stick                          # a pad's lower half is a 3D pad's stick: a change of delay is eased
        self.eased = -EDGE_EASE                     # the last frame that played a run twice or left one out
        self.decided = -1                           # our seat's last decided frame
        self.horizon = EDGE_AHEAD if host else 0
        self.cap = None                             # the lockstep host's stop frame: the horizon goes no further
        self.next_rel = 0
        self.low = 0                                # no pad is held for a frame below this
        self.sent_upto, self.sent_t, self.sent_sched = -1, -1e9, 0
        self.sent_new = 0                           # our pads in the last send that no send before it held
        self.rx_size = {}                           # helper seat -> its last D_LS_EDGE's size (diagnostics)
        self.apart = {}                             # a watcher's helper that lags -> when its own datagram last went
        self.words = set()                          # helper seats heard since the lockstep host last looked (EdgeVia)
        self.cut_t = None                           # since when the host no longer resends entries we lack: it dropped us

    # -- the delay schedule
    def _timeline(self, s):
        """Seat s's [(frame, delay)] in frame order: a drop cuts every entry at or past its frame."""
        if self._tl_n != len(self.sched):
            tl = [[] if s < self.seats else [(0, EDGE_DROP)] for s in range(self.nsrc)]
            pm = [[(0, p)] for p in range(self.seats)]
            for g, x, d in self.sched:
                if x & EDGE_PORT and x & ~EDGE_PORT < self.seats:
                    pm[x & ~EDGE_PORT].append((g, d if d < self.nsrc else None))
                if x >= self.nsrc:
                    continue
                if d == EDGE_DROP:
                    while tl[x] and tl[x][-1][0] >= g:
                        tl[x].pop()
                tl[x].append((g, d))
            self._most = []
            for t in tl:
                most = [-1 << 40] * len(t)
                for i in range(1, len(t)):
                    if t[i - 1][1] != EDGE_DROP:
                        most[i] = max(most[i - 1], t[i][0] - 1 - t[i - 1][1])
                self._most.append(most)
            self._tl, self._pm, self._tl_n = tl, pm, len(self.sched)
        return self._tl[s]

    def ports_at(self, f=None):
        """The source each port plays at frame f (None: an idle pad); f None: by the last entry we hold."""
        self._timeline(0)
        return [[s for g, s in m if f is None or g <= f][-1] for m in self._pm]

    def remap(self, ports, delays=None):
        """The lockstep host: port p plays source ports[p] (None: an idle pad), every changed port from one frame at
        or past its horizon. A watching source that never decided a pad joins at that frame, at delays[source] (else
        the session's). That frame; None when nothing changes or the session is stopping."""
        ports = [s if s is not None and s < self.nsrc else None for s in ports[:self.seats]]
        ports += [None] * (self.seats - len(ports))
        now = self.ports_at()
        if ports == now or self.cap is not None:
            return None
        new = [s for s in ports if s is not None and self.watching(s)]
        frame = max([self.horizon] + [m[-1][0] + 1 for m in self._pm])
        for s in new:
            d = (delays or {}).get(s, self.base)
            self.sched.append((frame, s, min(EDGE_DELAY_MAX, max(LS_DELAY_MIN, d))))
        for p, s in enumerate(ports):
            if s != now[p]:
                self.sched.append((frame, EDGE_PORT | p, EDGE_NO_SRC if s is None else s))
        return frame

    def _at(self, f, s):
        tl = self._timeline(s)
        i = len(tl) - 1
        while i > 0 and tl[i][0] > f:
            i -= 1
        return tl, i

    def delay_at(self, f, s=None):
        """Seat s's delay at frame f (EDGE_DROP: it plays as an idle pad)."""
        tl, i = self._at(f, self.seat if s is None else s)
        return tl[i][1]

    def dropped(self, f, s):
        return self.delay_at(f, s) == EDGE_DROP

    def sample(self, f, s=None):
        """The run whose pad seat s plays at frame f: f - delay, never back within its timeline since its last join (a
        raise repeats the run before it, a lowering skips); None while it is dropped."""
        s = self.seat if s is None else s
        tl, i = self._at(f, s)
        return None if tl[i][1] == EDGE_DROP else max(f - tl[i][1], self._most[s][i])

    def schedule(self, frame, seat, delay):
        """The lockstep host: seat's delay from frame on (moved to its horizon if under it). The frame it lands at."""
        delay = min(EDGE_DELAY_MAX, max(LS_DELAY_MIN, delay))
        frame = max(frame, self.horizon, self._timeline(seat)[-1][0] + 1)
        self.sched.append((frame, seat, delay))
        return frame

    def lower(self, seat, delay):
        """The lockstep host: seat's delay down to this one run at a time, two frames apart, from its horizon on: a
        helper that skips the pads between (version 8 without _catch_up) skips one at a time. The first frame."""
        first = self.schedule(self.horizon, seat, self.last_delay(seat) - 1)
        for i, d in enumerate(range(self.last_delay(seat) - 1, delay - 1, -1)):
            self.schedule(first + 2 * (i + 1), seat, d)
        return first

    def last_delay(self, seat):
        """Seat's delay once every entry we hold has landed."""
        return self._timeline(seat)[-1][1]

    def start(self, seat, delay):
        """The lockstep host, before it decides or sends anything: seat's delay from frame 0. False: too late."""
        if self.decided >= 0 or self.sent_upto >= 0 or self.sent_t > -1e9 or len(self._timeline(seat)) != 1:
            return False
        delay = min(EDGE_DELAY_MAX, max(LS_DELAY_MIN, delay))
        if delay != self.delay_at(0, seat):
            self.sched.append((0, seat, delay))
        return True

    def drop(self, seat):
        """The lockstep host: seat plays as an idle pad from the first frame no helper we hear from holds of it."""
        x = max([self.have[seat]] + [h[seat] for h in self.peer_have.values()]) + 1
        self.sched.append((x, seat, EDGE_DROP))
        self._fill()
        return x

    def last_words(self):
        """Our seat leaves: its last decided frame and its pads from the first one another helper lacks. (last, first,
        pads)"""
        mine = self.pads[self.seat]
        first = min([h[self.seat] for h in self.peer_have.values()] or [-1]) + 1
        first = max(first, self.decided - min(255, EDGE_BODY // self.width) + 1)
        while first <= self.decided and first not in mine:
            first += 1                  # played idle by everyone, or forgotten: everyone has it
        return self.decided, first, [mine.get(f) for f in range(first, self.decided + 1)]

    def leave(self, seat, last, first, pads):
        """The lockstep host: seat's last words. It plays as an idle pad right after its last frame, which no helper can
        hold a pad past. That frame, or None: nothing changed (a watcher, already dropped, or words that do not fit)."""
        if not 0 <= seat < self.nsrc or self.gone(seat) or self.watching(seat):
            return None
        held = max([self.have[seat]] + [h[seat] for h in self.peer_have.values()])
        if not max(held, -1) <= last < self.horizon or first > self.have[seat] + 1 or \
                (first + len(pads) - 1 != last if pads else self.have[seat] != last):
            return None
        for i, p in enumerate(pads):
            self._put(seat, first + i, p)
        self._fill()
        self.sched.append((last + 1, seat, EDGE_DROP))
        self._fill()
        return last + 1

    def join(self, seat, delay, now):
        """The lockstep host: a dropped seat's helper is back (heard now); it decides its pads from our horizon."""
        self.heard[seat] = now
        return self.schedule(self.horizon, seat, delay)

    def watching(self, s):
        """A watching console's source no port has taken yet: its helper is there, it decides no pad."""
        return self.seats <= s < self.nsrc and self._timeline(s) == [(0, EDGE_DROP)]

    def dropped_at(self, s):
        """The frame seat s plays as an idle pad from, or None."""
        return self._timeline(s)[-1][0] if self.gone(s) else None

    def cut_off(self, now):
        """A seat: the host dropped us while we were silent, and has not resent the entries we lack for LS_LOST_S."""
        s, at = self.seat, self.peer_have.get(self.host_seat)
        return self.cut_t is not None and now - self.cut_t >= LS_LOST_S and s < self.nsrc and at[s] >= 0 and \
            not self.watching(s)

    def gone(self, s):
        return s < self.nsrc and self.dropped(max(self.horizon, self.next_rel), s) and not self.watching(s)

    def not_run(self):
        """(the seats no pad of whose console's first run has come yet, all the seats still in): the game waits there."""
        seats = [s for s in range(self.seats) if not self.gone(s)]
        return [s for s in seats if (self.sample(max(self.have[s], 0), s) or 0) < 0], seats

    # -- our console
    def own(self, run, pad):
        self.own_next = max(self.own_next, run + 1)
        if self.is_host:                # whether or not a port plays the host's console
            self.horizon = max(self.horizon, self.own_next + EDGE_AHEAD)
            if self.cap is not None:
                self.horizon = min(self.horizon, self.cap)
            self._fill()
        if self.seat >= self.nsrc:      # a watcher that is no source: its pad is never played
            return
        self.mine[run] = pad
        if len(self.mine) > 4 * EDGE_DELAY_MAX:     # a watching source's: a join samples no run this far back
            for k in [k for k in self.mine if k < run - 2 * EDGE_DELAY_MAX]:
                del self.mine[k]
        self._decide()

    def hold(self, frame):
        """The lockstep host stops every console at frame: no helper releases a frame at or past it."""
        self.cap = frame if self.cap is None else min(self.cap, frame)
        self.horizon = min(self.horizon, self.cap)

    def _decide(self):
        """Our seat's pad for every frame under the horizon whose sample our console has sent."""
        while self.seat < self.nsrc and self.decided + 1 < self.horizon:
            f = self.decided + 1
            r = self.sample(f)
            if r is None:               # dropped: every helper plays it idle
                self.decided, self.last_run = f, -1
                continue
            r = min(r, f - self.floor)  # a run already played: its pad again
            if self.stick and 0 <= self.last_run >= r:
                r = self._hold_back(f)
            if r >= self.own_next:
                break
            r = self._catch_up(f, r)
            if r >= 0:
                self.last_run = r
                self.last_own = self.mine.get(r, self.last_own)     # a run its console skipped: the pad before
                for k in [k for k in self.mine if k < r]:
                    del self.mine[k]
            self._put(self.seat, f, self.last_own if r >= 0 else 0)
            self.decided = f
        self._fill()

    def _hold_back(self, f):
        """After a raise, the run for frame f with a stick: one played twice every EDGE_EASE frames, so it never stands."""
        if f - self.eased < EDGE_EASE:
            return self.last_run + 1
        self.eased = f
        return self.last_run

    def _catch_up(self, f, r):
        """The run our pad for frame f is sampled at, r by the schedule. After a lowering it runs a little behind: only
        a pad equal to the one before is skipped, so no short press is lost. Every other helper plays what we send."""
        q = self.last_run + 1
        if r <= q or self.last_run < 0:
            self.behind = None
            return r
        self.behind = f if self.behind is None else self.behind
        late = f - self.behind >= EDGE_CATCH_RUNS and self.width != LS_TRANSPORT
        if late and not self.stick:
            return r
        pad = self.mine.get(q, self.last_own)
        if self.stick and f - self.eased >= EDGE_EASE and (late or pad >> 16 == self.last_own >> 16):
            self.eased = f              # the same buttons: the stick alone moves two runs on
            return q + 1
        return q + 1 if pad == self.last_own else q     # one a frame: a hold stays a hold

    def _put(self, s, f, pad):
        if self.have[s] < f < max(self.horizon, self.next_rel) + EDGE_FAR:
            self.pads[s].setdefault(f, pad)

    def _fill(self):
        """Advance what we hold of each seat: its pads, and a dropped seat's frames under the horizon."""
        lim = max(self.horizon, self.next_rel)
        for s in range(self.nsrc):
            while True:
                f = self.have[s] + 1
                if f in self.pads[s] or (f < lim and self.dropped(f, s)):
                    self.have[s] = f
                else:
                    break

    def _live(self, now):
        return [s for s in self.peer_have if s != self.seat and not self.gone(s) and
                now - self.heard.get(s, -1e9) < LS_LOST_S]

    def _waits_for_none(self, s):
        """Helper s decides no pad: nobody waits for it, and what it lacks must not hold up those who do."""
        return s >= self.nsrc or self.watching(s)

    def too_far(self, s):
        """A watcher's helper that has not kept up with the game, though it is heard."""
        return s in self.peer_have and self._waits_for_none(s) and \
            self.next_rel - min(self.peer_have[s]) > EDGE_WATCH_FAR

    def _together(self, live):
        """Those one datagram is for: who decides pads, and the watchers that lack little more than they do."""
        if self.seat >= self.nsrc or len(live) < 2:
            return live
        of = [s for s in live if not self._waits_for_none(s)]
        has = [self.peer_have[s][self.seat] for s in of or live]
        low = min(has) if of else max(has)
        sched = min([self.peer_nsched.get(s, 0) for s in of] or [0])
        return [s for s in live if s in of or self.peer_have[s][self.seat] >= low - EDGE_NEAR and
                (not self.is_host or self.peer_nsched.get(s, 0) >= sched - EDGE_NEAR)]

    def laggards(self, now):
        """[(helper seat, body)]: what each watcher that is not in the common datagram lacks, every LS_RESEND_S."""
        out, live = [], self._live(now)
        near = self._together(live)
        for s in live if len(near) < len(live) else ():
            if s not in near and not self.too_far(s) and now - self.apart.get(s, -1e9) >= LS_RESEND_S:
                self.apart[s], new = now, self.sent_new
                out.append((s, edge_pack(self._message([s]), self.width)))
                self.sent_new = new
        return out

    # -- the internet leg
    def send(self, now):
        """D_LS_EDGE's body for every other helper but those laggards() serves, or None: our pads from the lowest frame
        one of them lacks."""
        live = self._together(self._live(now))
        fresh = self.decided > self.sent_upto or len(self.sched) != self.sent_sched
        if not fresh and now - self.sent_t < LS_RESEND_S:
            return None
        m = self._message(live)
        self.sent_upto, self.sent_t, self.sent_sched = self.decided, now, len(self.sched)
        return edge_pack(m, self.width)

    def send_via(self, now, passed):
        """The lockstep host: a body for one helper alone, with the pads of living seats that it does not get itself."""
        return edge_pack(self._message(self._together(self._live(now)), passed), self.width)

    def _message(self, live, passed=()):
        """What goes to them: as much as EDGE_BODY holds, the oldest pads first; the rest once those have come."""
        first = 0
        if live and self.seat < self.nsrc:
            first = min(self.peer_have[s][self.seat] for s in live) + 1
        elif self.seat < self.nsrc:     # nobody heard: from the oldest pad we hold, or none to helpers that wait for none
            gone = [s for s in self.peer_have if self.gone(s)]
            first = self.decided + 1 if gone and all(s in gone or s == self.seat or self.watching(s) for s in self.peer_have) \
                else min(self.pads[self.seat], default=self.decided + 1)
        first = max(0, min(first, self.decided + 1))
        s0 = 0
        if self.is_host:
            s0 = min([self.peer_nsched.get(s, 0) for s in live] or [len(self.sched)])
        sched = self.sched[s0:s0 + 64] if self.is_host else []
        room = EDGE_BODY - 18 - 4 * self.nsrc - 6 * len(sched)
        most = min(255, room // self.width)
        pads, self.sent_new = [], 0
        if self.seat < self.nsrc:       # a watcher sends what it holds, so every seat resends what it lacks
            while first <= self.decided and first not in self.pads[self.seat]:
                first += 1              # our dropped frames: every helper plays them idle
            f = first
            while f <= self.decided and f in self.pads[self.seat] and len(pads) < most:
                pads.append(self.pads[self.seat][f])
                self.sent_new += f > self.sent_upto
                f += 1
        relay = []
        for s in range(self.nsrc):      # a dropped seat's last pads, to whoever lacks them
            if s == self.seat or not self.gone(s):
                continue
            x = self._timeline(s)[-1][0]
            need = [self.peer_have[p][s] for p in live if self.peer_have[p][s] < x - 1]
            if need:
                rf = min(need) + 1
                rp = []
                while rf + len(rp) < x and rf + len(rp) in self.pads[s] and len(rp) < 255:
                    rp.append(self.pads[s][rf + len(rp)])
                if rp:
                    relay.append((s, rf, rp))
        room -= len(pads) * self.width
        fits = []
        for s, rf, rp in (relay + list(passed))[:255]:
            n = min(len(rp), (room - 6) // self.width)
            if n > 0:
                fits.append((s, rf, rp[:n]))
                room -= 6 + n * self.width
        return dict(seat=self.seat, first=first, pads=pads, have=self.have, horizon=self.horizon,
                    budget=None if self.budget is None else self.budget * 1000, nsched=len(self.sched),
                    s0=s0, sched=sched, relay=fits)

    def receive(self, data, now):
        """A D_LS_EDGE of the helper seated at its `seat` byte: PerPlayer.on_pads has checked who sent it. Its tail."""
        m = edge_unpack(data, self.nsrc, self.width)
        s = m["seat"]
        self.heard[s] = now
        self.words.add(s)
        self.rx_size[s] = len(data)
        old = self.peer_have.get(s, [-1] * self.nsrc)
        self.peer_have[s] = [max(a, b) for a, b in zip(old, m["have"])]
        self.peer_nsched[s] = max(self.peer_nsched.get(s, 0), m["nsched"])
        if s < self.nsrc:
            self.budgets[s] = None if m["budget"] is None else m["budget"] / 1000.0
        if s == self.host_seat:
            self.cut_t = None if m["s0"] <= len(self.sched) else now if self.cut_t is None else self.cut_t
        if s == self.host_seat and not self.is_host and m["s0"] <= len(self.sched):
            for i, e in enumerate(m["sched"]):
                if m["s0"] + i >= len(self.sched) and len(self.sched) < EDGE_SCHED_MAX:
                    self.sched.append(tuple(e))
            # the horizon only with every entry the host had: none of them can land under it
            if len(self.sched) >= m["nsched"] and m["horizon"] > self.horizon:
                self.horizon = m["horizon"]
        # after the schedule and horizon; of another seat only a dropped one's pads, under its drop frame, are relayed,
        # and by the lockstep host a living one's
        for i, p in enumerate(m["pads"] if s < self.nsrc and s != self.seat else ()):
            self._put(s, m["first"] + i, p)
        for rs, rf, rp in m["relay"]:
            if rs < self.nsrc and rs != self.seat:
                tl = self._timeline(rs)
                x = max([g for g, d in tl if d == EDGE_DROP] or [0])
                for i, p in enumerate(rp if s == self.host_seat and tl[-1][1] != EDGE_DROP else rp[:max(0, x - rf)]):
                    self._put(rs, rf + i, p)
        self._decide()
        return m.get("tail", b"")

    def waiting(self):
        """(the next frame to release, the seats whose pad for it is not in), or (it, None) at the horizon or stop frame."""
        f = self.next_rel
        lim = self.horizon if self.cap is None else min(self.horizon, self.cap)
        if f >= lim:
            return f, None
        return f, [s for s in range(self.nsrc) if not self.dropped(f, s) and f not in self.pads[s]]

    # -- our Saturn
    def release(self):
        """(frame, bundle) for each frame now complete, in order."""
        out = []
        sync = LS_SYNC[self.width]
        while self.next_rel < self.horizon and (self.cap is None or self.next_rel < self.cap):
            f = self.next_rel
            src = []
            for s in range(self.nsrc):
                if self.dropped(f, s):
                    src.append(None)
                elif f in self.pads[s]:
                    src.append(self.pads[s][f])
                else:
                    break
            if len(src) < self.nsrc:
                break
            ports = self.ports_at(f)
            row = [None if s is None else src[s] for s in ports]
            # a port with no console waits at a sync point with the rest (as LsRelay's dead seats), else it is idle
            idle = sync if any(p == sync for p in row) else 0
            row = [idle if p is None else p for p in row]
            if idle and all(p == sync for p in row) and \
                    any(p not in (None, sync) for s, p in enumerate(src) if s not in ports):
                row[0] = 0              # a console that plays no port is not there yet: the wait goes on (as LsRelay)
            out.append((f, tuple(row)))
            self.next_rel += 1
        # keep what a live peer may still ask for (it says what it holds) and LS_KEEP frames for the rest
        live = [s for s in self._live(self.sent_t) if not self.too_far(s)]
        low = min([self.next_rel] + [min(self.peer_have[p]) + 1 for p in live]) - LS_KEEP
        while self.low < low:
            for p in self.pads:
                p.pop(self.low, None)
            self.low += 1
        return out


