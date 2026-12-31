class SessionLog:
    """What a lockstep game says of itself: the log's 10 s line, the host's health report to the seats, a console that
    is silent or stuck."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.stats = {}                 # seat -> its Saturn's counters (host)
        self.next_report = 0.0
        self.mark = None
        self.health = None              # the host's last report: dict(t, frame, fps, rows)
        self.unfed_t = None             # a seat: the host's first report since its last bundles
        self.silent = None              # our Saturn's silence being logged: [since, bytes sent it then, next line]
        self.stuck = None               # its last freeze report: (when, run)
        self.next_health, self.health_mark = 0.0, None

    def summary(self):
        f = self.ls.feed
        e = self.ls.edge
        s = "frame %d" % (e.next_rel if e is not None else self.ls.relay.next
                          if self.ls.relay else self.ls.seat_pads.host_next)
        if e is not None:               # Per player: our own seat's delay, as every helper's line says it
            d = e.last_delay(e.seat) if e.seat < e.nsrc else EDGE_DROP
            d = d if d == EDGE_DROP else max(d, e.floor)
            s += ", watching" if d == EDGE_DROP else ", delay %d" % d
        elif self.ls.relay:
            s += ", delay %d" % (self.ls.delay + self.ls.relay.shift)
        elif self.health:
            s += ", delay %d" % self.health["delay"]
        if f:
            s += "; our Saturn: run %d, %d packets, %d B up, %d B down, lead %.1f, %d runs began before their " \
                 "bundle was sent, %d go-backs (%d bundles resent), %d runs filled, %d bad packets, round trip %s, " \
                 "loop %s, hook %s; its counts: stalls %d, drops %d, rx errors %d, waits of 12 ms or more %d (%.2f s)" % (
                     f.run, f.packets, f.up_bytes, f.down_bytes, f.lead_sum / max(1, f.lead_n), f.unsent, f.naks,
                     f.resent, f.gaps, f.parser.bad, "%.0f ms" % (f.trips.rtt * 1000) if f.trips.rtt else "unknown",
                     "%.0f ms" % (f.trips.loop * 1000) if f.trips.loop else "unknown", f.hook_text(),
                     f.aux["stalls"], f.aux["drops"], f.aux["rx_bad"], *f.waited_long)
        if self.ls.relay:
            r = self.ls.relay
            s += "; %s; seats given up %s; late pads %d; last pad in by seat %s; seats %s" % (
                r.desync_text(self.ls._src_name), sorted(x + 1 for x in r.dead) or "none", r.late,
                "/".join(map(str, r.last)),
                " ".join("%s:%s" % (k + 1 if isinstance(k, int) else k,
                                    "/".join(str(v.get(x, "-")) for x in LS_AUX[1:]))
                         for k, v in sorted(self.stats.items(), key=lambda kv: str(kv[0]))))
        if self.ls.probe and f and f.probe:
            s += "; " + self.ls.probe.text(self.ls.seat)
        return s

    def send_health(self, now):
        """Host: each seat's lateness and holds over the last window, and its Saturn's own counts, to every seat."""
        r = self.ls.relay
        self.next_health = now + LS_HEALTH_S
        t0, f0 = self.health_mark or (self.ls.t0, 0)
        fps = (r.next - f0) / max(now - t0, 1e-6)
        self.health_mark = (now, r.next)
        rows = []
        for s, (late, held) in enumerate(r.window()):
            st = self.stats.get(r.ports[s])
            rows.append(dict(late=late, held=held, gone=self.ls.seat_gone(s),
                             stalls=st["stalls"] if st else None, drops=st["drops"] if st else None,
                             rx_bad=st["rx_bad"] if st else None))
        delay = r.delay + r.shift      # in play now: a change waiting for a break is not yet
        self.health = dict(t=now, frame=r.next, fps=fps, rows=rows, delay=delay)
        u = lambda v: LS_UNKNOWN if v is None else min(int(round(v)), LS_UNKNOWN - 1)
        body = struct.pack(">IIHBB", self.ls.sid, r.next, u(fps * 10), min(delay, 255), len(rows)) + b"".join(
            struct.pack(">HHHHHB", u(x["late"]), u(x["held"]), u(x["stalls"]), u(x["drops"]), u(x["rx_bad"]),
                        int(x["gone"])) for x in rows)
        for hid in self.ls.recv:
            p = self.L.peers.get(hid)
            if p and p.sess:
                self.L._send(D_LS_HEALTH, body, p)
        self.ls.live_seats.send_map()

    def on_health(self, p, body):
        if self.ls.host or p.hid != self.ls.host_hid or len(body) < 12:
            return
        sid, frame, fps10, delay, n = struct.unpack(">IIHBB", body[:12])
        if sid != self.ls.sid or len(body) < 12 + 11 * n:
            return
        k = lambda v: None if v == LS_UNKNOWN else v
        rows = []
        for i in range(n):
            late, held, stalls, drops, rx_bad, fl = struct.unpack(">HHHHHB", body[12 + 11 * i:23 + 11 * i])
            rows.append(dict(late=k(late), held=k(held), gone=bool(fl & 1), stalls=k(stalls), drops=k(drops),
                             rx_bad=k(rx_bad)))
        now = self.L.clock()
        self.health = dict(t=now, frame=frame, fps=None if fps10 == LS_UNKNOWN else fps10 / 10.0, rows=rows,
                           delay=delay)
    # every console in the game gets bundles 20 times a second: reports without them come to one that was given up on
        self.unfed_t = now if self.unfed_t is None else self.unfed_t
        if frame and self.ls.active and not self.ls.seat_pads.solo and self.ls.leaving.stop is None and \
                self.ls.feed.run >= 0 and now - self.unfed_t >= LS_LOST_S:
            self.ls.leaving.cut_home(now, "the host reports frame %d and sends us no bundles" % frame)

    def window(self, now):
        """Every LS_REPORT_S: frames/s, the Saturn link's bytes and the summary (its stalls), host and seats, edge or
        not (edge's frame: our console's run, its relay is not fed)."""
        if self.ls.active and now >= self.next_report:
            self.next_report = now + LS_REPORT_S
            self.ls.state_checks.watch()
            f, (t, up, down, fr) = self.ls.feed, self.mark
            frame = f.run if self.ls.edge is not None else self.ls.relay.next if self.ls.relay else self.ls.seat_pads.host_next
            dt = max(now - t, 1e-6)
            log.info("lockstep %08X: %.0f frames/s, Saturn link %.0f B/s up %.0f B/s down; %s", self.ls.sid,
                     (frame - fr) / dt, (f.up_bytes - up) / dt, (f.down_bytes - down) / dt, self.summary())
            self.mark = (now, f.up_bytes, f.down_bytes, frame)

    def silence_watch(self, now):
        """Our Saturn silent mid-game (it played a run): one line at LS_SILENT_LOG_S with what it last sent (a step, or
        a wait's STALL and the run it waits for: a hook in a wait sends one every ~0.5 s), the bundles we sent it since
        (still going out: the line down is alive), the line's errors and the other seats; a short line every
        LS_SILENT_EVERY_S; and a line when it sends again. A hang, a wait and a lost line read apart there.
        It only logs: nobody is given up on here. Off with --silence-log off."""
        f = self.ls.feed
        if not self.L.silence_log or not self.ls.active or f is None or f.run < 0:
            return
        quiet = now - f.last_rx
        if self.silent is not None and quiet < LS_SILENT_LOG_S:
            log.info("lockstep %08X: our Saturn (seat %s) is back after %.1f s silent: run %d, %s", self.ls.sid,
                     self.ls._seat_no(), now - self.silent[0] - quiet, f.run, self._last_packet())
            self.silent = None
            return
        if quiet < LS_SILENT_LOG_S:
            return
        if self.silent is None:
            self.silent = [f.last_rx, f.down_bytes, now + LS_SILENT_EVERY_S]
            sent = max(f.sent_at.values()) if f.sent_at else None
            log.info("lockstep %08X: our Saturn (seat %s) silent %.1f s; last packet: run %d, %s; bundles to it: "
                     "next %d, the last sent %s; %d B sent it since its last packet; %d bad packets, %d naks, "
                     "its rx errors %d, keepalive %s; %s", self.ls.sid, self.ls._seat_no(), quiet, f.run, self._last_packet(), f.sent,
                     "%.1f s ago" % (now - sent) if sent is not None else "never", f.down_bytes - f.down_rx,
                     f.parser.bad, f.naks, f.aux["rx_bad"],
                     "yes" if f.keepalive else "no", self._others_text(now))
        elif now >= self.silent[2]:
            self.silent[2] = now + LS_SILENT_EVERY_S
            log.info("lockstep %08X: our Saturn (seat %s) still silent %.0f s at run %d; last packet: %s; %s; %d B "
                     "sent it since", self.ls.sid, self.ls._seat_no(), quiet, f.run, self._last_packet(),
                     self._stuck_text(now), f.down_bytes - self.silent[1])

    def _last_packet(self):
        f = self.ls.feed
        return "a wait's STALL for run %d" % f.waiting if f.stalled and f.waiting is not None else "a step"

    def _others_text(self, now):
        r = self.ls.relay
        if r is not None and isinstance(r.heard, list):
            return "the other seats: " + (", ".join(
                "%s heard %.1f s ago, console %.1f s ago%s" % (self.ls._src_name(s), now - r.heard[s], now - r.alive[s],
                                                               " (given up)" if s in r.dead else "")
                for s in range(r.nsrc) if s != self.ls.src) or "none")
        host = self.L.peers.get(self.ls.host_hid)
        return "the host's helper %s, its frame %d" % (host.state if host else "gone", self.ls.seat_pads.host_next)

    def stuck_said(self, f):
        """Our Saturn's freeze reports, logged; the silence log says that one came."""
        for run, pc, sr, pr, word in f.stuck.seen:
            self.stuck = (self.L.clock(), run)
            log.info("lockstep %08X: our Saturn (seat %s) reports its main loop stuck: run %d, PC %08X, SR %08X, "
                     "PR %08X, word %08X", self.ls.sid, self.ls._seat_no(), run, pc, sr, pr, word)
        f.stuck.seen = []

    def _stuck_text(self, now):
        t = self.stuck
        if t is None or self.silent is None or t[0] < self.silent[0]:
            return "no freeze report"
        return "a freeze report for run %d %.0f s ago" % (t[1], now - t[0])


