class SessionStart:
    """How a room's game starts: its host waits for every console on the disc, picks who decides the pads and tells the
    others."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links

    def configure(self, cfg):
        """A room started a lockstep game: game, plays (helper id or None per seat), watchers, lshost, sid, pad,
        delay, t (when it came)."""
        if self.ls.sid is not None:
            self.ls.end("the room started again")
        self.ls.rcfg = cfg
        log.info("lockstep: room session %08X for %08X: %d seats (%d filled), %d watching, host %s", cfg["sid"],
                 cfg["game"], len(cfg["plays"]), sum(1 for h in cfg["plays"] if h), len(cfg["watchers"]),
                 cfg["lshost"].hex()[:8])

    def _includes_us(self):
        r = self.ls.rcfg
        return r is not None and (self.L.hid in r["plays"] or self.L.hid in r["watchers"])

    def offer(self, game):
        """(game, label) for WELCOME when a session for this disc includes us, else None."""
        if self.ls.rcfg:
            if not self._includes_us() or self.ls.rcfg["game"] != game:
                return None
            return game, "%d PLAYERS" % sum(1 for h in self.ls.rcfg["plays"] if h)
        if self.ls.my_seat() is None or self.ls.cfg["game"] != game:
            return None
        return game, "%d PLAYERS" % len(self.ls.cfg["seats"])

    def srcs_tail(self):
        """The LS_START tail after it: the watching consoles' helpers in source order (an edge session's)."""
        w = self.ls.srcs[self.ls.seats:] if self.ls.edge is not None and self.ls.edge.nsrc > self.ls.seats else []
        return bytes([len(w)]) + b"".join(w) if w else b""

    def on_start(self, p, body):
        if len(body) < 11 or not (self.ls.cfg or self.ls.rcfg):
            return
        sid, game, seats, delay, seat = struct.unpack(">IIBBB", body[:11])
        width = body[11] & 0x7F if len(body) > 11 else 1
        edge = len(body) > 11 and bool(body[11] & 0x80)
        srcs, nsrc = (), None
        if self.ls.rcfg:
            c, mine = self.ls.rcfg, self.ls.my_seat()
            # a watcher takes the source the host gave it: the watchers' order may still be settling here
            ok = seat == mine if mine is not None else \
                self.L.hid in c["watchers"] and len(c["plays"]) <= seat < SEAT_NONE
            if (p.hid != c["lshost"] or sid != c["sid"] or not self._includes_us() or seats != len(c["plays"]) or
                width != c["pad"] or not ok):
                if sid != self.ls.sid:
                    log.info("lockstep: START from %s does not match our room's start; ignored", p.label())
                return
            srcs = c["plays"] + list(c["watchers"])
            # the lockstep host's own list of the watching sources, the one every helper judges senders by
            k = body[18] if edge and len(body) > 18 else 0
            if k and len(body) >= 19 + 8 * k:
                srcs = c["plays"] + _hids(body, 19, k)[0]
                if self.L.hid not in srcs or srcs.index(self.L.hid) != seat:
                    return
                nsrc = len(srcs)
        elif p.name.upper() != self.ls.cfg["seats"][0] or seat != self.ls.my_seat() or \
                seats != len(self.ls.cfg["seats"]) or width != self.ls.cfg["pad"]:
            log.info("lockstep: START from %s does not match our session file; ignored", p.label())
            return
        if sid != self.ls.sid:
            if self.L.local["where"] != W_SWITCHBOARD or self.L.local["game"] != game:
                return              # not ready for it: the host repeats it
            if self.ls.sid is not None:
                self.ls.end("a new session", tell=False)
            hs = srcs.index(p.hid) if srcs and p.hid in srcs else 0
            self.ls._begin(sid, game, seats, delay, seat, p.hid, width, srcs or self.ls.cfg["seats"], edge=edge,
                           host_seat=hs, nsrc=nsrc)
            if len(body) >= 18:
                self.ls.shared_save.expect(*struct.unpack(">HI", body[12:18]))
        if self.ls.edge is None:
            self.ls.seat_pads.send()

    def send(self, now):
        """The host: START goes to every seat again until it has answered, and the shared save with it."""
        if now < self.ls.next_start:
            return
        self.ls.next_start = now + LS_START_S
        body = struct.pack(">IIBB", self.ls.sid, self.ls.game, self.ls.seats, self.ls.delay)
        for hid, seat in self.ls.recv.items():
            p = self.L.peers.get(hid)
            if hid not in self.ls.acked and p and p.sess:
                wb = self.ls.width | (0x80 if self.ls.edge is not None else 0)      # 0x80: --sync edge
                tail = self.ls.shared_save.start_tail() + self.srcs_tail()
                self.L._send(D_LS_START, body + bytes([seat, wb]) + tail, p)
                self.ls.shared_save.send(p)

    def try_start(self, now):
        """The room's lockstep host: start once every console it started is in that game's switchboard, or when the
        room's host says to go without the rest (an empty or missing seat plays as an idle pad)."""
        c, L = self.ls.rcfg, self.L
        if self.ls.sid is not None or c["lshost"] != L.hid or now < self.ls.next_start:
            return
        if now - c["t"] >= START_EXPIRE_S + ROOM_LOST_S:
            log.info("lockstep: room session %08X lapsed before it started", c["sid"])
            self.ls.rcfg = None
            return
        if not (L.presence.here and L.local["where"] == W_SWITCHBOARD and L.local["game"] == c["game"]) or L.save_due:
            return
        ready, waiting = {}, []
        srcs = c["plays"] + list(c["watchers"])
        for i, h in enumerate(srcs):
            if h is None or h == L.hid:
                continue
            p = L.peers.get(h)
            if p is not None and p.state == "linked" and p.sess and p.where == W_SWITCHBOARD and p.game == c["game"]:
                ready[h] = i
            else:
                waiting.append(h)
        held = L.versions.held(c["game"], [L.hid] + list(ready))
        if L.hid in held:
            return
        for h in held:
            waiting.append(h)
            del ready[h]
        if waiting and not c.get("go"):
            return
        if waiting:
            log.info("lockstep: room session %08X starts without %s (not on the disc)", c["sid"],
                     ", ".join(L.rooms.name_of(h) for h in waiting))
        r = L.rooms.room()
        fixed = game_fixed_delay(r.title if r is not None and r.game == c["game"] else "", c["game"])
        # Per player, or --sync edge when every console's helper runs it: only when every seat is there (an empty
        # seat never decides a pad); else the host bundles, as ever
        per = c.get("dmode") == DM_EDGE
        plain = [] if per else [L.rooms.name_of(h) for h in ready if not L.peers[h].xflags & X_EDGE]
        edge = (per or L.sync == "edge") and not waiting and all(h is not None for h in c["plays"]) and not plain
        if (per or L.sync == "edge") and not edge:    # say why
            why = []
            if waiting:
                why.append("not on the disc: " + ", ".join(L.rooms.name_of(h) for h in waiting))
            empty = [str(i + 1) for i, h in enumerate(c["plays"]) if h is None]
            if empty:
                why.append("empty seat " + ", ".join(empty))
            if plain:
                why.append("no --sync edge on " + ", ".join(plain))
            log.info("lockstep: room session %08X %s off (%s): the host bundles", c["sid"],
                     "Per player" if per else "--sync edge", "; ".join(why))
        self.ls._begin(c["sid"], c["game"], len(c["plays"]), c["delay"], self.ls.my_src(), L.hid, c["pad"], srcs,
                       edge=edge, host_seat=self.ls.my_src(), nsrc=len(srcs) if edge else None)
        self.ls.recv = ready
        if fixed is not None:
            self.ls.host_delay.game_fixed = fixed
            log.info("lockstep %08X: this game plays at input delay %d from its first frame, whatever the room's "
                     "mode", self.ls.sid, fixed)
        self.ls.per_player.start(c["delay"])
        for i, h in enumerate(srcs):
            if h is None or (h != L.hid and h not in ready):
                self.ls.relay.dead.add(i)
                if i < len(c["plays"]):
                    self.ls.relay.absent.add(i)
        self.ls.bundles.emit()


