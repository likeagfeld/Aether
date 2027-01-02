class HostDelay:
    """The input delay of a lockstep game, as its host sets it: Adaptive, Fixed, At breaks, or a game's own. What the
    consoles ask for, how long they wait, and when it may come down."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.host_pace = None           # Adaptive's host: how fast our own console runs right now (RunPace)
        self.lent = None                # and (the faster rate it lends the delay for, each console's waits then)
        self.links_of = {}              # source -> its hook's queue, its ask, waits, LEAD (host; LsFeed.link)
        self.asked = {}                 # source -> its waits count when its ask was last taken (host)
        self.lowered = None             # (frame, frames) of the last lowering not yet put back (host)
        self.lower_after, self.backoff = 0.0, LS_LOWER_BACKOFF_S[0]
        self.stall_hist = {}            # source -> deque of (frame, its hook's stalls) over the last window (host)
        self.paced = None               # the sources the last lowering judged by (host; logged when it changes)
        self.need_hist = {}             # source -> deque of (frame, its ask) over the last window (host)
        self.delay_time = None          # (step rate, the delay in runs at it, the time it stands for) (host)
        self.trial = 0.0                # until then a raise or a new step rate's delay is on trial (host)
        self.last_hist = {}             # source -> deque of (frame, frames its pad was the last in) (host)
        self.dmode = DM_ADAPTIVE        # the delay mode acted on (host)
        self.fixed = None               # fixed: the delay it froze at (host)
        self.game_fixed = None          # the game's own delay, which no mode moves (host; ROOM_FIXED_DELAY)
        self.live = None                # host: the method set while playing, dict(mode, n) (method())
        self.switches = []              # each one: dict(t, frame, mode, n, delay, when)
        self.game_capped = False        # checked against every played console's hook queue

    def mode(self):
        return self.chosen()[0]

    def chosen(self):
        """(the input delay mode now, Fixed's frames or 0): the room's, else the start's or the session file's. Per player
        is Adaptive here: its own seats follow that, and a game the host bundles plays it."""
        if self.live:
            return self.live["mode"], self.live["n"]
        if self.ls.rcfg:
            r = self.L.rooms.room()
            if r is not None and r.start and r.start["sid"] == self.ls.rcfg["sid"]:
                m, n = r.dmode, r.fix
            else:
                m, n = self.ls.rcfg.get("dmode", DM_ADAPTIVE), self.ls.rcfg.get("fix", 0)
        else:
            m, n = self.ls.cfg.get("dmode", DM_ADAPTIVE) if self.ls.cfg else DM_ADAPTIVE, 0
        return DM_ADAPTIVE if m == DM_EDGE else m, n

    def _stalls_of(self, s):
        """Its hook's stall count (16-bit, as reported), or None: ours from the feed, a seat's from its last D_LS_IN."""
        if s == self.ls.src and self.ls.feed is not None:
            return self.ls.feed.aux["stalls"]
        st = self.ls.session_log.stats.get(s)
        return None if st is None else st["stalls"]

    def _stall_share(self, s, frame, win=None):
        """Share of the last LS_LOWER_S of frames (win) on which this console's hook stalled, or None (not yet
        known)."""
        return self._share(self.stall_hist, s, frame, self._stalls_of(s), win)

    def _last_share(self, s, frame, win=None):
        """Share of the last LS_LOWER_S of frames the host waited on this console's pad (the last one in), or None."""
        last = self.ls.relay.last
        return self._share(self.last_hist, s, frame, last[s] if s < len(last) else None, win)

    def _share(self, hist, s, frame, n, win=None):
        """Share of the last LS_LOWER_S of frames (win) a count (16-bit) rose on, from its history in hist, or None."""
        if n is None:
            return None
        h = hist.setdefault(s, collections.deque())
        win = win or ls_runs(LS_LOWER_S, self.step_rate())
        if not h or h[-1][0] != frame:
            h.append((frame, n))
        while len(h) > 1 and h[1][0] <= frame - win:
            h.popleft()
        f0, n0 = h[0]
        if frame - f0 < win * 0.9:
            return None
        return ((n - n0) & 0xFFFF) / float(frame - f0)

    def step_rate(self):
        """Host: the game's step rate, as our own Saturn's feed measures it (60 while it has none)."""
        return getattr(self.ls.feed, "rate", 60.0)

    def up_rate(self, rate):
        """Host: the step rate, or the faster one the last second alone reads as (a raise does not wait for a
        second)."""
        fps = getattr(self.ls.feed, "fps", 0.0)
        up = max(rate, ls_rate_up(fps)) if fps > rate * (1 + LS_RATE_SNAP) else rate
        # the seconds before the hook's word were a faster screen's
        return min(up, getattr(self.ls.feed, "cap", None) or up)

    def _need(self, link, margin=True, rate=None):
        """A console's ask in runs at the host's step rate (or `rate`), with the margin or bare (a link with no time:
        its own count, in runs at its own rate)."""
        if link.get("ask") is None:
            return link["need"] - (0 if margin else ls_margin(self.ls.feed.fps if self.ls.feed is not None else 0.0))
        return int(math.ceil((link["ask"] + LS_MARGIN_S * margin) * (rate or self.step_rate()) - 1e-9))

    def _hold_time(self, cap, consoles, links):
        """Host: the delay is held as a time. When the step rate changes (a 60/s menu to a 30/s event) it becomes that
        time in runs at the new rate, at one frame on every console; the asks and LEAD move the time between. Onto a
        faster screen it is no more than the consoles' asks there (a raise before the rate was seen counted slow
        runs)."""
        r = self.ls.relay
        rate, have = self.step_rate(), r.delay_now()
        rate0, runs0, secs = self.delay_time or (rate, have, have / rate)
        if self.lent and rate == rate0:
            return                      # the runs lent are no part of the time held
        if have != runs0 and not self.lent:
            secs = have / rate0
        if rate != rate0:
            ask = max(self._need(links[s]) for s in consoles) if all(links[s].get("ask") is not None
                                                                     for s in consoles) else None
            want = ls_hold_runs(secs, rate, rate0, ask, cap)
            if self.lent:
                want, self.lent = max(want, have) if rate >= self.lent[0] else want, None
                self.host_pace.wrong = False
            log.info("lockstep %08X: %.0f runs/s -> %.0f: input delay %d -> %d frames at frame %d (%.0f ms)",
                     self.ls.sid,
                     rate0, rate, have, want, r.next, want * 1000.0 / rate)
            if want != have:
                r.add_delay(want - have)
                if want < have:
                    r.changed = r.next
            self.need_hist.clear()
            self.lowered = None
            self.trial = self.L.clock() + LS_LOWER_S
            if self.fixed is not None:
                self.fixed = want
            if want != int(math.ceil(secs * rate - 1e-9)):
                secs = want / rate
            have = want
        self.delay_time = (rate, have, secs)

    def _lend(self, now, cap, consoles, links):
        """Host: a faster screen may be up (RunPace): the delay is what its time will be there before the rate has
        followed, two seconds on; back if it does not follow. In the bundles, as every change."""
        r = self.ls.relay
        rate, held, secs = self.delay_time
        fast, have = self.host_pace.fast(now, rate, self.ls.feed.cap), r.delay_now()
        known = all(links[s].get("ask") is not None for s in consoles)
        if not self.lent and self.host_pace.wrong and self.host_pace.paused(now):
            return                      # its loads bring no faster screen: only runs that are faster count
        if fast > rate and not self.lent and not r.lower:
            want = ls_hold_runs(secs, fast, rate, max(self._need(links[s], True, fast) for s in consoles) if known
                                else None, cap)
            if want > have:
                self.lent, self.lowered = (fast, {s: links[s]["waits"] for s in consoles}), None
                r.add_delay(want - have)
                log.info("lockstep %08X: maybe %.0f runs/s, not %.0f: input delay %d -> %d frames at frame %d",
                         self.ls.sid,
                         fast, rate, have, want, r.next)
        elif fast <= rate and self.lent:
            want = held                 # a console that waited meanwhile gets its ask, counted at this rate
            if known and any(links[s]["waits"] != self.lent[1].get(s) for s in consoles):
                want = max(held, min(cap, max(self._need(links[s]) for s in consoles)))
            self.lent, r.changed, self.host_pace.wrong = None, r.next, True
            r.add_delay(min(want, have) - have)
            log.info("lockstep %08X: still %.0f runs/s: input delay %d -> %d frames from frame %d", self.ls.sid, rate,
                     have,
                     min(want, have), r.next)

    def adapt(self, rate_only=False):
        """Host: the input delay every console needs. Raised to the largest new ask (a console waited: its round trip
        in frames and a margin), within what every console's hook holds; put back after a lowering that a console
        then waited on; lowered when every console's hook held more bundles than it needed for LS_LOWER_S of runs.
        Every change is made in the bundles, so every console makes it at the same frame."""
        r = self.ls.relay
        if r.replay is not None:
            return                      # the recording carries the delay it played with
        if self.game_fixed is not None:
            return self._hold_game_delay()
        now = self.L.clock()
        mode, n = self.chosen()
        if mode != self.dmode:
            log.info("lockstep %08X: input delay mode %s -> %s at frame %d", self.ls.sid, DELAY_MODES[self.dmode],
                     DELAY_MODES[mode], r.next)
            self.dmode, self.lent = mode, None
            if mode != DM_FIXED:
                self.fixed = None
        r.breaks = LS_BREAK_RUNS if mode == DM_BREAKS else 0
        if mode == DM_FIXED and n:
            self.delay_time = self.fixed = None     # the frames the host chose, at any step rate
            return self._hold_chosen(n)
        if mode == DM_FIXED and self.fixed is None and self.ls.t_first is not None and \
                now - self.ls.t_first >= LS_FIX_MAX_S and not rate_only:
            self._fix(now)
        consoles, links = self.console_links()
        if consoles is None:
            return
        cap = min(links[s]["queue"] for s in consoles) - 2
        self._hold_time(cap, consoles, links)
        if rate_only:
            return
        if self.fixed is not None:
            for s in consoles:
                self.asked[s] = links[s]["waits"]   # a wait while frozen asks for nothing, now or later
            return
        if mode == DM_ADAPTIVE and self.host_pace is not None:
            self._lend(now, cap, consoles, links)
        for s in consoles:
            if links[s]["waits"] is not None and links[s]["wait_run"] < self.ls.loc_void:
                self.asked[s] = links[s]["waits"]
        fresh = [s for s in consoles if links[s]["waits"] is None or links[s]["waits"] != self.asked.get(s)]
        for s in fresh:
            self.asked[s] = links[s]["waits"]
        have = r.delay_now()
        # a console faster than the session (stalls past LS_PACE_STALLS beside one that stalls no more than that, which
        # sets the pace) does not move the delay; when no console is that steady (the line is late for all), every
        # one counts. A faster console's stalls are its clock's and its pads come in early; when the host waits on a
        # console's pad (the last one in) on LS_PACE_LAST of the runs it stalls on or more, its stalls are its own
        # line's (a delay under its loop), whatever their share, and its waits, ask and LEAD must move the delay (#20:
        # a 106 ms line stalled past 2% at 7 frames, was counted faster, and the delay stayed at its ask less the
        # margin). Its own stalls are the measure: a fixed share of runs would sit between LS_PACE_STALLS and a line
        # that stalls, and is last in, on 3% of them (#34). One counted faster stays so up to LS_PACE_LAST_KEEP of its
        # stalls, so its loop's tail does not flip it to setting the pace (+ the margin) and back
        rate = self.step_rate()
        lower_runs = ls_runs(LS_LOWER_S, rate)
        share = {s: self._stall_share(s, r.next, lower_runs) for s in consoles}
        last = {s: self._last_share(s, r.next, lower_runs) for s in consoles}
        pace = [s for s in consoles if share[s] is not None and share[s] <= LS_PACE_STALLS]
        was = [s for s in consoles if self.paced is not None and s not in self.paced]
        fast = [s for s in consoles if pace and share[s] is not None and share[s] > LS_PACE_STALLS and
                (last[s] is None or last[s] < (LS_PACE_LAST_KEEP if s in was else LS_PACE_LAST) * share[s])]
        judged = [s for s in consoles if s not in fast]
        if judged != self.paced:
            self.paced = judged
            if fast and pace:
                log.info("lockstep %08X: the pace is set by %s; %s stalled on %s of the last %d runs (faster than the "
                         "session): its waits and LEAD do not move the delay", self.ls.sid,
                         ", ".join(self.ls._src_name(s) for s in pace), ", ".join(self.ls._src_name(s) for s in fast),
                         ", ".join("%.0f%%" % (100 * share[s]) for s in fast), lower_runs)
        # a faster console's waits are mostly the rate's; its round trip still delays its pads, so it asks for that
        # without the margin (its need less LS_DELAY_MARGIN). Every console's whole ask (its loop's LS_LOOP_Q x
        # frames/s + the margin) is its floor, a faster one's too (it may only be ahead of one that lost time): LEAD's
        # fewest held over a quiet window never takes the delay below the loop the console measured, until LS_FLOOR_S
        # after the wait that measured it (a slow spell's ask lapses, and LEAD brings the delay down)
        quick = [s for s in fresh if s not in judged]
        fresh = [s for s in fresh if s in judged]
        floor_runs = ls_runs(LS_FLOOR_S, rate)
        for s in consoles:              # each console's highest ask over the last window: the floor does not
            h = self.need_hist.setdefault(s, collections.deque())     # follow a round trip that wobbles by one
            if links[s]["need"] and r.next - links[s]["wait_run"] < floor_runs and \
                    links[s]["wait_run"] >= self.ls.loc_void:
                a = self._need(links[s], True, rate)
                while h and h[-1][1] <= a:      # only what may still be the highest once this one goes
                    h.pop()
                h.append((r.next, a))
            while h and h[0][0] < r.next - lower_runs:
                h.popleft()
        floor = max([LS_DELAY_MIN] + [self.need_hist[s][0][1] for s in consoles if self.need_hist[s]])
        # a wait that spans a load asks for nothing (LsFeed._waited); no session-rate gate here, it would block a
        # needed raise
        asking = fresh
        # a wait in a second that read faster than the rate held: a faster screen has likely begun, and waits for no
        # second second
        want = 0
        if asking or quick:
            up = self.up_rate(rate)
            want = min(max([self._need(links[s], True, up) for s in asking] +
                           [self._need(links[s], False, up) for s in quick]), cap)
        asks = lambda: ", ".join("%s %d" % (self.ls._src_name(s), self._need(links[s])) for s in consoles)
        if self.lowered and r.next - self.lowered[0] >= lower_runs and not any(
                links[s]["waits"] is not None and links[s]["wait_run"] >= self.lowered[0] for s in fresh):
            self.lowered = None         # a whole window with no wait after it: the lowering held (a later wait asks
            self.backoff = LS_LOWER_BACKOFF_S[0]    # for its own need, not this lowering back)
        if self.lowered and any(links[s]["waits"] is not None and links[s]["wait_run"] >= self.lowered[0]
                                for s in fresh):
            want = max(want, min(have + self.lowered[1], cap))
            self.lower_after, self.backoff = now + self.backoff, min(self.backoff * 2, LS_LOWER_BACKOFF_S[1])
            self.lowered = None
        # a line that loses frames waits past its round trip and margin: a console that waits on its own line (its pad
        # was the last in) while the delay is on trial gets a margin more
        if want <= have and now < self.trial and not r.repeat and any(
                links[s].get("ask") is not None and links[s]["wait_run"] >= r.changed and
                not r.lead_of(links[s]["wait_run"], s) for s in fresh):
            want = min(have + ls_margin(rate), cap)
        if want > have:
            self.trial = now + LS_LOWER_S
            r.add_delay(want - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (asks: %s)", self.ls.sid, have, want,
                     r.next,
                     asks())
            return
        if r.repeat or r.lower or now < self.lower_after or self.lent:
            return
        held = [links[s]["held"] for s in judged]
        if any(h is None for h in held) or any(links[s]["held_from"] < r.changed + LS_QUEUE2 for s in judged):
            return
        k = min(min(held) - 1 - LS_LOWER_SPARE, have - floor)
        if k <= 0 and mode == DM_FIXED and now - self.ls.t_first >= LS_FIX_MIN_S:
            self._fix(now)              # a whole window since the last change left nothing to take
        elif k > 0:
            if self.lowered:            # the last lowering was never put back
                self.backoff = LS_LOWER_BACKOFF_S[0]
            r.add_delay(-k)
            self.lowered = (r.next, k)
            r.changed = r.next
            log.info("lockstep %08X: input delay %d -> %d frames from frame %d (fewest bundles held over %d runs: %s)",
                     self.ls.sid, have, have - k, r.next, lower_runs,
                     ", ".join("%s %s" % (self.ls._src_name(s), links[s]["held"]) for s in judged))

    def _hold_chosen(self, n):
        """Host: Fixed at the frames its player chose: the delay goes to it at the next frame bundled (within the hooks' queue)."""
        r = self.ls.relay
        consoles, links = self.console_links()
        if consoles is not None:
            n = min(n, min(links[s]["queue"] for s in consoles) - 2)
        have = r.delay_now()
        if have != n:
            r.add_delay(n - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (fixed %d, chosen)",
                     self.ls.sid,
                     have, n, r.next, n)

    def method_refused(self, mode, n=None):
        """Why method() would refuse, or None."""
        if not self.ls.host or self.ls.sid is None or self.ls.relay is None:
            return "Not the lockstep host of a game."
        if self.ls.edge is not None:
            return "Per player decides on every helper from the game's start: pick another method for the next game."
        if self.game_fixed is not None:
            return "This game keeps its own delay."
        if mode not in (DM_ADAPTIVE, DM_FIXED) or (mode == DM_FIXED) != (n is not None):
            return "Adaptive, or Fixed with a delay."
        return None

    def method(self, mode, n=None):
        """Host, while a host-bundled game plays: Adaptive or Fixed n from the next frame bundled (every console changes
        at the same frame, through the bundles). None, or why not."""
        err = self.method_refused(mode, n)
        if err:
            return err
        self.live = dict(mode=mode, n=n)
        self.fixed = None
        r = self.ls.relay
        sw = dict(t=round(self.L.clock() - (self.ls.t_first or self.ls.t0), 2), frame=r.next, mode=DELAY_MODES[mode],
                  n=n,
                  delay=r.delay_now(), when=time.strftime("%Y-%m-%d %H:%M:%S"))
        self.switches.append(sw)
        log.info("lockstep %08X: method %s%s from frame %d (%.2f s in, delay %d, at %s)", self.ls.sid,
                 DELAY_MODES[mode],
                 "" if n is None else " %d" % n, r.next, sw["t"], sw["delay"], sw["when"])
        return None

    def method_view(self):
        """Host: the method in play, each seat's delay and the switches, for the page."""
        e = self.ls.edge
        seats = [EDGE_DROP if s is None else e.delay_at(e.horizon, s) for s in e.ports_at()] if e is not None else \
            [self.ls.relay.delay_now()] * self.ls.seats if self.ls.relay is not None else []
        return dict(mode="edge" if e is not None else DELAY_MODES[self.mode()], n=self.chosen()[1] or self.fixed,
                    game_fixed=self.game_fixed, switches=self.switches[-10:],
                    seat_delays=[None if d == EDGE_DROP else d for d in seats])

    def console_links(self):
        """(consoles a port plays, source -> its link), or (None, links) while one of them has not reported."""
        r, f = self.ls.relay, self.ls.feed
        links = dict(self.links_of)
        if f and self.ls.src is not None:
            links[self.ls.src] = f.link()
        # only consoles a port plays: a watcher never delays or affects the players (its asks, waits, LEAD and hook
        # queue move nothing; if it cannot keep up it waits on its own)
        played = set(r._played())
        consoles = [s for s in r.consoles if isinstance(s, int) and s not in r.dead and s in played]
        if not consoles or any(s not in links for s in consoles):
            return None, links
        return consoles, links

    def _hold_game_delay(self):
        """Host: the game's own delay from frame 0, whatever the room's mode. Only a hook queue too short for it lowers
        it, once: when every played console says its queue, or LS_FIX_MIN_S in (an A5 hook never says)."""
        r = self.ls.relay
        consoles, links = self.console_links()
        if not self.game_capped and consoles is not None and (
                all(links[s]["queue"] >= LS_QUEUE2 for s in consoles) or
                self.ls.t_first is not None and self.L.clock() - self.ls.t_first >= LS_FIX_MIN_S):
            self.game_capped = True
            cap = min(links[s]["queue"] for s in consoles) - 2
            if self.game_fixed > cap:
                log.warning("lockstep %08X: the game's input delay %d is past what a hook's queue holds (%s): "
                            "%d from frame %d", self.ls.sid, self.game_fixed, ", ".join(
                                "%s %d" % (self.ls._src_name(s), links[s]["queue"]) for s in consoles), cap, r.next)
                self.game_fixed = cap
        have = r.delay_now()
        if have != self.game_fixed:
            r.add_delay(self.game_fixed - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (the game's own)", self.ls.sid, have,
                     self.game_fixed, r.next)

    def _fix(self, now):
        self.fixed = self.ls.relay.delay_now()
        log.info("lockstep %08X: input delay fixed at %d frames from frame %d (measured %.1f s)", self.ls.sid,
                 self.fixed,
                 self.ls.relay.next, now - self.ls.t_first)


