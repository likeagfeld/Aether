class PerPlayer:
    """The delay choice Per player: every helper sends its pads to every other, and each player's own path decides the
    delay of their own pad."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L
        self.reset()

    def reset(self):
        self.drops = {}                 # a peer's name -> [when its last drop was logged, drops not logged since]
        self.wait = None                # [the frame release waits at, since when, when last said]
        self.ran = False                # the host: every console's game has sent a run
        self.next_report = 0.0          # the next edge state line
        self.path = None                # our seat's path budget (EdgeDelay)
        self.seats = None               # the host's per-seat delays (EdgeSeats)
        self.far_t = {}                 # host: a source out of the game -> when it was last sent back to the room
        self.own = None                 # Per player: our seat's own word on its delay (EdgeOwn), and when last asked
        self.own_t = 0.0
        self.via = None                 # the host's pads for helpers with no link to each other (EdgeVia)
        self.budget_t = 0.0
        self.own_delay = None           # a seat: its delay as last logged

    def peers(self):
        """Every other player's helper in this session (--sync edge sends each one our decided pads)."""
        hids = []
        if self.ls.host:
            hids = list(self.ls.recv)
        elif self.ls.rcfg:
            hids = [h for h in self.ls.rcfg["plays"] + list(self.ls.rcfg["watchers"]) if h and h != self.L.hid]
        elif self.ls.cfg:
            for i, nm in enumerate(self.ls.cfg["seats"]):
                p = self.ls.session_file.peer(nm) if i != self.ls.src else None
                if p is not None:
                    hids.append(p.hid)
        return [p for p in (self.L.peers.get(h) for h in hids) if p is not None and p.sess]

    def start(self, delay):
        """Per player: each seat starts at its last session's path (EDGE_PATH_KEEP_S), never under the session's."""
        if not self.ls.host or self.ls.edge is None or not self.ls.edge_v2 or self.ls.host_delay.game_fixed is not None:
            return
        now = self.L.clock()
        last = [self.L.edge_paths.get(self.ls.srcs[s]) if s < len(self.ls.srcs) else None for s in range(self.ls.seats)]
        budgets = [b if b is not None and now - t <= EDGE_PATH_KEEP_S else None for t, b in (x or (0, None)
                                                                                             for x in last)]
        for s, w in enumerate(self.seats.capped(budgets, [delay] * self.ls.seats, self._run_s())):
            if w is not None and w > delay and self.ls.edge.start(s, w):
                log.info("lockstep %08X: Per player: seat %d starts at delay %d (its last path %.0f ms)", self.ls.sid,
                         s + 1, w, budgets[s] * 1000)

    def _run_s(self):
        return edge_run_s(self.ls.feed.rate if self.ls.feed is not None else 0.0)

    def _budgets(self):
        e = self.ls.edge
        out = [e.budget if s == e.seat else e.budgets.get(s) for s in range(e.nsrc)]
        if self.via is not None and self.via.raised:
            now = self.L.clock()
            out = [None if b is None else b + self.via.extra(e, s, now) for s, b in enumerate(out)]
        return out

    def linked(self, p, s):
        """Host: whether the helpers of sources p and s name each other as linked, by their last INFO."""
        a, b = self.ls._peer_of(p), self.ls._peer_of(s)
        return a is None or b is None or a.members is None or b.members is None or \
            b.hid in a.members and a.hid in b.members

    def look(self, now):
        """Host: which helpers do not get another seat's pads."""
        def takes(p):
            q = self.ls._peer_of(p)
            return q is None or bool(q.xflags & X_VIA)
        for p, s in self.via.look(self.ls.edge, now, self.linked, takes):
            log.info("lockstep %08X: Per player: %s's pads do not reach %s: we pass them on (%.0f ms more)",
                     self.ls.sid,
                     self.name(s), self.name(p), 1000 * self.via.extra(self.ls.edge, s, now))
        for p, s in self.via.stuck:
            self._no_link(p, s)

    def watch_far(self, s, now, why):
        """Host: a watcher that cannot keep up with the game (its link works in one direction only, or loses too much)
        is told to go back to the room; again each second it is still heard."""
        if s not in self.ls.relay.dead:
            self.ls.relay.dead.add(s)
            log.info("lockstep %08X: %s %s: it goes back to the room", self.ls.sid, self.ls._src_name(s), why)
            name = self.ls._src_name(s)
            self.L.rooms.game_news("%s stopped watching: its link does not keep up with the game" % name,
                                   "%s stopped watching: bad link" % name)
        self.send_home(s, now)

    def send_home(self, s, now):
        """Host: a console no longer in the game, but still heard, goes back to the room."""
        q = self.ls._peer_of(s)
        if q is not None and q.sess and now - self.far_t.get(s, -1e9) >= 1.0:
            self.far_t[s] = now
            self.L._send(D_LS_END, struct.pack(">IB", self.ls.sid, 0), q)

    def _no_link(self, p, s):
        """Host: helper p is too old to take seat s's pads from us, and everyone waits for it. The later seat of the two
        goes back to the room; the others play on with an idle pad there."""
        e, ports = self.ls.edge, self.ls.edge.ports_at()
        if EDGE_DROP in (e.last_delay(p), e.last_delay(s)):     # a watcher waits alone, and the first of two is gone
            return
        out, stay = sorted((p, s), key=lambda x: ports.index(x) if x in ports else len(ports), reverse=True)
        x = e.drop(out)
        self.ls.relay.dead.add(out)
        name, other, old = self.ls._src_name(out), self.ls._src_name(stay), self.ls._src_name(p)
        log.info("lockstep %08X: Per player: no link between %s and %s for %.0f s, and %s takes no pads from us: %s "
                 "goes back to the room, an idle pad from frame %d", self.ls.sid, self.name(out), self.name(stay),
                 LS_LOST_S, self.name(p), name, x)
        short = "%s is out: no link to %s" % (name, other)
        self.L.rooms.game_news("%s is out: no link to %s, and %s's DreamPi or PC is too old to play without one" % (
            name, other, old), short if len(short) <= NEWS_MAX else "%s is an idle pad now" % name)
        q = self.ls._peer_of(out)
        for _ in range(3 if q is not None and q.sess else 0):
            self.L._send(D_LS_END, struct.pack(">IB", self.ls.sid, 0), q)

    def join_delays(self, ports):
        """Host: the delay each watching source in `ports` starts deciding at. Per player: what its own path asks, as a
        seat's (EdgeSeats' cap); its path unknown, or the delay not ours to move: the highest a playing seat has."""
        e = self.ls.edge
        new = [s for s in ports if s is not None and e.watching(s)]
        now = [e.last_delay(s) for s in range(e.nsrc)]
        top = max([d for d in now if d != EDGE_DROP] or [self.ls.delay])
        want = [None] * e.nsrc
        if self.ls.edge_v2 and self.ls.host_delay.game_fixed is None and self.ls.host_delay.mode() == DM_ADAPTIVE:
            want = self.seats.capped(self._budgets(), [top if s in new else d for s, d in enumerate(now)],
                                     self._run_s())
        return {s: top if want[s] is None else want[s] for s in new}

    def measure(self, now):
        """Our seat's legs into its EdgeDelay; the host's per-seat delays every EDGE_WINDOW_S and its drops."""
        e, ed, f = self.ls.edge, self.path, self.ls.feed
        ed.reads = 2 if f.fifo.read2 else 1
        idle = f.loading or (f.step_t is not None and now - f.step_t > 1.0)     # no runs moving: a sample is no path
        run_s = edge_run_s(f.rate)      # Adaptive's step rate: a load's slow second does not move it
        if self.own is not None and self.own.filling(now):
            f.fifo_samples.clear()      # bundles far ahead of their run waited in no one's way
        for q, add in ((f.trips.samples, ed.wait), (f.lead_samples, ed.lead), (f.fifo_samples, ed.fifo)):
            while q:
                x = q.popleft()
                if not idle:
                    add(*x)
        for p in self.peers():
            if p.rtt_samples and not idle and any(e.watching(s) and self._from(p, s) for s in range(e.nsrc)):
                continue                # a watcher waits for our pads alone: its samples are kept until it has a seat
            if p.rtt_samples and any(e.gone(s) and self._from(p, s) for s in range(e.nsrc)):
                p.rtt_samples.clear()   # a dropped seat's helper: nobody waits for our pads there
            at = self.ls.recv.get(p.hid) if self.via is not None and p.rtt_samples else None
            while p.rtt_samples:
                x = p.rtt_samples.popleft()
                if not idle:
                    ed.internet(*x)
                    if at is not None:
                        self.via.way(x[0], at, x[1])
        if now - self.budget_t >= 1.0:
            self.budget_t = now
            thin = self.own is not None and not ed.full    # EdgeOwn has a time for a line not known yet
            have = None if thin else e.delay_at(e.horizon, e.seat)
            e.budget = ed.budget(now, have, run_s) if e.seat < e.nsrc else None
            if self.ls.edge_v2 and e.budget is not None:
                e.budget += EDGE_MARGIN_S       # here alone: the host's schedule and EdgeOwn both go by it
            if self.own is not None and ed.full and e.budget is not None and not idle:
                self.L.edge_own = now, e.budget     # what our next game starts at
        if self.own is not None and now - self.own_t >= 0.05:
            self.floor(now)
        if not self.ls.host:
            return
        if self.ls.host_delay.game_fixed is None and self.ls.host_delay.mode() == DM_ADAPTIVE:
            budgets = self._budgets()
            up = self.ls.host_delay.up_rate(f.rate)
            if self.ls.edge_v2 and e.cap is None and f.fps >= 30:    # a path only while the game runs
                for s, b in enumerate(budgets):
                    if b is not None and s < len(self.ls.srcs) and self.ls.srcs[s]:
                        self.L.edge_paths[self.ls.srcs[s]] = (now, b)
            for s, d in self.seats.evaluate(now, e.own_next, budgets,
                                            [e.last_delay(s) for s in range(e.nsrc)], run_s, idle,
                                            edge_run_s(up) if up > f.rate else None):
                log.info("lockstep %08X: --sync edge: seat %d's delay %d -> %d from frame %d (its path %s, "
                         "%.0f runs/s)%s",
                         self.ls.sid, s + 1, e.last_delay(s), d,
                         e.lower(s, d) if d < e.last_delay(s) else e.schedule(e.horizon, s, d),
                         "unknown" if budgets[s] is None else "%.0f ms" % (budgets[s] * 1000), 1 / run_s,
                         "; " + ed.longest(now) if s == e.seat and ed.longest(now) else "")
        for s in range(e.nsrc):
            heard = e.heard.get(s)
            if s == e.seat or e.gone(s) or e.watching(s) or \
                    now - (e.t0 + LS_NO_SHOW_S if heard is None else heard) < LS_LOST_S:
                continue
            x = e.drop(s)
            name = self.ls._src_name(s)
            log.info("lockstep %08X: --sync edge: seat %d (%s): its helper silent %.0f s; an idle pad from frame %d",
                     self.ls.sid, s + 1, name, LS_LOST_S, x)
            self.ls.leaving.seat_news(name, ("%s left - playing on as an idle pad", "%s left: an idle pad now"))
        if not self.ran:
            self.ls.leaving.edge_no_show(now)

    def floor(self, now):
        """Per player: our seat's delay by its own helper, in play at its next frame (_decide: the next run or
        datagram)."""
        e, f, own = self.ls.edge, self.ls.feed, self.own
        self.own_t = now
        while f.waited:
            own.waited(*f.waited.popleft())
        if e.seat >= e.nsrc or e.own_next <= 0:     # not before its first run: the host sees by its pads that it ran
            return
        sched = e.delay_at(e.decided + 1)
        if sched == EDGE_DROP:
            return
        e.floor = own.delay(now, e.budget, self.path.full, f.rate, f.cap, sched)

    def tick(self, now):
        e = self.ls.edge
        if self.ls.feed is not None and self.path is not None:
            self.measure(now)
        v = self.via
        if v is not None:
            for s in [s for s in e.words if e.too_far(s)]:
                e.words.discard(s)
                self.watch_far(s, now, "is more than %d frames behind the game" % EDGE_WATCH_FAR)
            if e.words and now >= v.next_t:
                self.look(now)
            v = v if v.via else None
        # an older host takes our first D_LS_EDGE as "it has the save" and sends no more
        wait = self.ls.shared_save.waiting
        for s, own in () if wait else e.laggards(now):
            p = self.ls._peer_of(s)
            if p is not None and p.sess:
                self.L._send(D_LS_EDGE, struct.pack(">I", self.ls.sid) + own + self.ls.state_checks.tail(p, now), p)
        body = None if wait else e.send(now)
        if body is not None or v is not None:
            new = e.sent_new
            for p in self.peers():
                at = self.ls.recv.get(p.hid) if v is not None else None
                got = v.passed(e, at, now, body is None) if at in e.peer_have else ()
                if body is None and not got:
                    continue
                own = e.send_via(now, got) if got else body
                data = struct.pack(">I", self.ls.sid) + own + self.ls.state_checks.tail(p, now)
                # new pads that share a datagram share its loss
                for _ in range(2 if body is not None and new > 1 else 1):
                    self.L._send(D_LS_EDGE, data, p)
        out = self.ls.feed.run < 0 and e.gone(e.seat)      # given up on: its game never joins in the middle
        for f, row in e.release():
            if not out:
                self.ls.feed.add(f, ls_row(list(row), self.ls.width), f)
        if self.ls.host:
            self.ls.relay.at = e.next_rel
        if (not self.ls.host or self.own is not None) and e.seat < e.nsrc and self.path is not None:
            d = e.last_delay(e.seat)    # the host knows our path only as a sum: its leg is named here
            d = d if d == EDGE_DROP else max(d, e.floor)
            if d != self.own_delay and d != EDGE_DROP:
                if self.own_delay is not None:
                    log.info("lockstep %08X: our delay (seat %d) %d -> %d; %s", self.ls.sid, e.seat + 1,
                             self.own_delay, d,
                             self.path.longest(now) or "no path measured")
                self.own_delay = d
        if not self.ls.host and e.ports_at() != self.ls.ports:
            self.ls.ports = e.ports_at()
            log.info("lockstep %08X: the host's ports: %s", self.ls.sid,
                     " ".join("-" if s is None else str(s) for s in self.ls.ports))
        self.ls.pump()
        if self.ls.edge is None:           # its send found our Saturn's line dead: the session is over
            return
        self.watch(now)
        if now >= self.next_report:
            self.next_report = now + LS_REPORT_S
            log.info("lockstep %08X: %s", self.ls.sid, self.text(now))

    def name(self, s):
        return "P%d %s" % (s + 1, self.ls._src_name(s)) if s < self.ls.seats else "W%d %s" % (s - self.ls.seats + 1,
                                                                                              self.ls._src_name(s))

    def text(self, now):
        """--sync edge's state line (periodic and `ctl edge`): ours, what we hold of each seat, each peer's."""
        e = self.ls.edge
        held = " ".join("P%d %d" % (s + 1, e.have[s]) for s in range(e.seats))
        peers = []
        for s in sorted(e.peer_have):
            heard = e.heard.get(s)
            peers.append("%s has %s, heard %s, last %s B" % (
                self.name(s), "/".join(str(x) for x in e.peer_have[s]),
                "%.1f s ago" % (now - heard) if heard is not None else "never", e.rx_size.get(s, "-")))
        drops = ", ".join("%s %d" % (n, d[2]) for n, d in sorted(self.drops.items())) or "none"
        return ("edge state: seat %s, decided %d, released to %d, horizon %d%s; held %s; peers: %s; dropped: %s" % (
            e.seat + 1 if e.seat < e.seats else "none (watching)", e.decided, e.next_rel - 1, e.horizon,
            "" if e.cap is None else ", stop frame %d" % e.cap, held, "; ".join(peers) or "none heard", drops))

    def watch(self, now):
        """A release that waits over EDGE_STALL_S: its frame and the seats it lacks (again each LS_REPORT_S)."""
        f, missing = self.ls.edge.waiting()
        w = self.wait
        if w is None or w[0] != f:
            self.wait = [f, now, None]
            return
        if self.ls.edge.cap is not None and f >= self.ls.edge.cap:
            return                      # the stop frame: no frame past it is meant to come
        if now - w[1] >= EDGE_STALL_S and (w[2] is None or now - w[2] >= LS_REPORT_S):
            w[2] = now
            if missing is None:
                who = "the lockstep host's horizon %d" % self.ls.edge.horizon
            else:
                who = ", ".join("seat %d (%s)" % (s + 1, self.ls._src_name(s)) for s in missing) or "nothing"
            log.info("lockstep %08X: release stalled at frame %d waiting on %s for %.1f s", self.ls.sid, f, who,
                     now - w[1])

    def dropped(self, p, body, err):
        """A D_LS_EDGE of our session that edge_unpack refused: logged (rate-limited per sender), never silent."""
        now, name = self.L.clock(), p.name if p is not None else "?"
        d = self.drops.setdefault(name, [None, 0, 0])      # last logged, not logged since, total
        d[2] += 1
        if d[0] is not None and now - d[0] < EDGE_DROP_LOG_S:
            d[1] += 1
            return
        more = " (%d more dropped since)" % d[1] if d[1] else ""
        d[0], d[1] = now, 0
        log.info("lockstep %08X: dropped a D_LS_EDGE from %s: %s %s (%d B, first %s)%s", self.ls.sid, name,
                 type(err).__name__, err, len(body) - 4, body[4:20].hex(), more)

    def _from(self, p, s):
        """Is s the source this session gave linked helper p? p's id is the link's; s is only what its datagram says.
        The sources (srcs, recv) are fixed at START: a live swap moves ports, never a helper's source."""
        if self.ls.host:
            return self.ls.recv.get(p.hid) == s
        mine = [i for i, h in enumerate(self.ls.srcs)
                if i != self.ls.src and (h == p.hid or (isinstance(h, str) and self.ls.session_file.peer(h) is p))]
        if s < self.ls.seats or s == self.ls.edge.host_seat or self.ls.edge.nsrc > self.ls.seats:
            return s in mine
        # a watcher: its place in our list may not be the host's (the list was still settling at START)
        return not any(i < self.ls.seats for i in mine) and \
            (bool(mine) or (self.ls.rcfg is not None and p.hid in self.ls.rcfg["watchers"]))

    def on_pads(self, p, body):
        if self.ls.edge is None or len(body) < 4 or struct.unpack(">I", body[:4])[0] != self.ls.sid:
            return
        if len(body) > 4 and not self._from(p, body[4]):
            self.dropped(p, body, ValueError("its helper is not seat %d's" % (body[4] + 1)))
            return
        if self.ls.host and not self.ls.shared_save.data:
            self.ls.acked.add(p.hid)    # it took our START; with a save only D_LS_IN says so: that waits for the save
        try:
            tail = self.ls.edge.receive(body[4:], self.L.clock())
        except (struct.error, IndexError, ValueError) as err:
            self.dropped(p, body, err)
            return
        # no tick of ours: Lockstep.tick() runs one for all that this pass read
        self.ls.state_checks.on_checks(p, body[4], tail or b"")


