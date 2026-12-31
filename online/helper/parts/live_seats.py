class LiveSeats:
    """Which console's pad each port plays, changed while the game runs: the host decides, every helper follows at one
    frame."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.in_t = {}                  # host: source -> when its last D_LS_IN came
        self.due = None                 # host: the helpers the room's host wants on the ports, one not ready yet

    def port_wait(self, hid):
        """Host: why this helper's console can be given no port now (every console would stand still until it is there):
        "still starting" or "too far behind", or None."""
        r = self.ls.relay
        s = self.ls.srcs.index(hid) if hid is not None and hid in self.ls.srcs else None
        if s is None or s in r.ports or s in r.dead:
            return None
        if s == self.ls.src:
            run = self.ls.feed.run
        elif self.ls.edge is None:
            run = self.ls.bundles.runs.get(s, -1)
        elif self.ls.state_checks.next.get(s):
            run = 4 * self.ls.state_checks.next[s] - 4        # Per player: a run comes only with its checks,
        elif self.L.clock() - self.in_t.get(s, 1e18) >= 1.0:
            return None                             # or its helper stops saying that it has none yet
        else:
            run = -1
        if run < 0:
            return "still starting"
        return "too far behind" if r.frame_now() - run > LS_BEHIND_S * self.ls.host_delay.step_rate() else None

    def seat_ports(self, hids):
        """Host: the ports play these helpers' pads from the next frame bundled (None, or a helper not in the session:
        an idle pad; a port unplugged at the start stays so). Returns that frame, or None when nothing changes."""
        r = self.ls.relay
        if r is None:
            return None
        if self.ls.edge is not None and self.ls.edge.cap is not None:
            log.info("lockstep %08X: Per player: the ports stay as they are (the game is stopping)", self.ls.sid)
            return None
        self.ls.bundles.flush()
        if self.ls.sid is None:
            return None
        f = r.remap([self.ls.srcs.index(h) if h is not None and h in self.ls.srcs else None for h in hids])
        if f is None:
            return None
        if self.ls.edge is not None:    # edge: the schedule carries the ports, and names the frame every console takes
            delays = self.ls.per_player.join_delays(r.ports)
            f = self.ls.edge.remap(r.ports, delays)
            if f is None:
                return None
            r.map_from = f
            for s, d in sorted(delays.items()):
                log.info("lockstep %08X: Per player: %s, watching until now, decides its pads from frame %d at delay "
                         "%d", self.ls.sid, self.ls._src_name(s), f, d)
        log.info("lockstep %08X: ports from frame %d: %s", self.ls.sid, f, ", ".join(
            "P%d %s" % (p + 1, "-" if s is None else self.ls._src_name(s))
            for p, s in enumerate(r.ports) if p not in r.absent))
        if self.ls.edge is not None:
            self.ls.per_player.tick(self.L.clock())
            return f
        for _ in range(3):
            self.send_map()
        self.ls.bundles.emit()
        return f

    def send_map(self):
        r = self.ls.relay
        body = struct.pack(">IIB", self.ls.sid, r.map_from, r.seats) + bytes(0xFF if s is None else s for s in r.ports)
        for hid in self.ls.recv:
            p = self.L.peers.get(hid)
            if p and p.sess:
                self.L._send(D_LS_MAP, body, p)

    def on_map(self, p, body):
        if self.ls.host or p.hid != self.ls.host_hid or len(body) < 9 or self.ls.edge is not None:
            return
        sid, frame, n = struct.unpack(">IIB", body[:9])
        if sid != self.ls.sid or n != self.ls.seats or len(body) < 9 + n:
            return
        ports = [None if s == 0xFF else s for s in body[9:9 + n]]
        if ports != self.ls.ports:
            log.info("lockstep %08X: the host's ports from frame %d: %s", self.ls.sid, frame,
                     " ".join("-" if s is None else str(s) for s in ports))
            self.ls.ports = ports

    def on_seat(self, p, body):
        """The room's host (not in the game, or not its lockstep host) asks us to seat these helpers."""
        if not self.ls.host or len(body) < 5:
            return
        sid, n = struct.unpack(">IB", body[:5])
        r = self.L.rooms.room()
        if sid != self.ls.sid or len(body) < 5 + 8 * n or r is None or r.host != p.hid or not r.start or \
                r.start["sid"] != sid:
            return
        hids, _ = _hids(body, 5, n)
        self.asked([None if h == NO_HID else h for h in hids])

    def asked(self, hids):
        """Host: the ports the room's host asked for, once each console it seats is ready (its own page shows the seats
        already)."""
        wait = [(h, why) for h, why in ((h, self.port_wait(h)) for h in hids) if why]
        if not wait:
            self.due = None
            self.seat_ports(hids)
        elif self.due != hids:
            self.due = hids
            log.info("lockstep %08X: the ports wait: %s", self.ls.sid, ", ".join(
                "%s is %s" % (self.ls._src_name(self.ls.srcs.index(h)), why) for h, why in wait))


