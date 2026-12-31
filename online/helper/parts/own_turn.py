class OwnTurn:
    """The one player whose game says that only they compete plays their own pad at once (ROOM_ACTIVE games: Winter
    Heat, Decathlete); the others see it as it arrives."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.turns = {}                 # host: source -> (run, a bit per player competing then), its hook's latest
        self.raced = -LS_RACE_RUNS      # host: the last run two or more may have competed at, by the reports
        self.told = None                # host: (source, port, x, lim) of the local stretch its console was last told
        self.ended_sent = None          # a seat: our feed's `ended` as the host was last told
        self.need = None                # a seat in a stretch: the first run whose pad the host still lacks
        self.seen = 0                   # the newest D_LS_LOCAL taken (the host's next frame: it only grows)
        self.sent = None                # a seat: the turn report last sent the host

    def want(self):
        """Host: (source, port) of the one player the consoles' games say competes now, in a ROOM_ACTIVE game, or None.
        The report at the latest run counts: a console playing alone is ahead of the rest."""
        r = self.ls.relay
        if not self.L.active_player or not self.turns or self.ls.leaving.stop is not None or \
                (_room_game(self.L.view.title_for(self.ls.game), self.ls.game) or (None,))[0] not in ROOM_ACTIVE:
            return None
        trun, mask = max(self.turns.values())
        mask &= ~LS_TURN_HALF
        racing = mask & (LS_TURN_MENU - 1)
        if racing & (racing - 1):
            # two or more compete: their pads are played as ever, and the hook plays none alone for LS_RACE_RUNS after
            # (the next report is up to 3 runs on)
            self.raced = max(self.raced, trun + 3)
            r.loc_from = max(r.loc_from, self.raced + LS_RACE_RUNS)
            return None
        port = mask.bit_length() - 1
        if port < 0 or mask != racing or port >= r.seats:
            return None
        s = r.ports[port]
        # a console whose own game has ended its turn since that report plays nothing alone on the report's word
        return (s, port) if s is not None and s in self.turns and r.loc_ended.get(s, -1) < trun else None

    def own(self):
        """Host, our own console in a stretch: the pads it played alone go to the relay."""
        l, f = self.ls.relay.loc, self.ls.feed
        if l is not None and l["src"] == self.ls.src:
            run = self.ls.relay.next
            while run in f.exact:
                self.ls.relay.lput(self.ls.src, run, f.exact[run])
                run += 1
            if f.ended is not None:
                self.ls.relay.lend(self.ls.src, f.ended)

    def tell(self, resend=False):
        """Host: the stretch's console learns how far it may play (ours at once, a seat's by D_LS_LOCAL), and the
        one before it that it has none."""
        r = self.ls.relay
        for what, src, port, x, frame, why in r.loc_events:
            if what == "begin":
                log.info("lockstep %08X: seat %d (%s) plays its own pad at once from frame %d: the one player "
                         "competing", self.ls.sid, port + 1, self.ls._src_name(src), x)
            else:
                log.info("lockstep %08X: seat %d (%s) played its own pad for frames %d-%d (%s)", self.ls.sid, port + 1,
                         self.ls._src_name(src), x, frame - 1, why or "the turn changed")
                # the others trailed it: their stalls there are no measure of their lines
                self.ls.host_delay.stall_hist.clear()
                self.ls.host_delay.last_hist.clear()
        r.loc_events = []
        l = r.loc
        now = (l["src"], l["port"], l["x"], l["lim"]) if l is not None else None
        if now == self.told and not resend:
            return
        old, self.told = self.told, now
        for st in (old, now) if old is not None and (now is None or old[0] != now[0]) else (now,):
            if st is None:
                continue
            src, port, x, lim = st if st is now else (st[0], 0, 0, 0)
            if src == self.ls.src:
                if self.ls.feed is not None:
                    self.ls.feed.local(port, x, lim)
                    self.own()
                continue
            p = next((self.L.peers.get(h) for h, seat in self.ls.recv.items() if seat == src), None)
            if p is not None and p.sess:
                self.L._send(D_LS_LOCAL, struct.pack(">IBBIII", self.ls.sid, src, port, x, lim, r.next), p)

    def on_local(self, p, body):
        """A seat: the host says which runs our Saturn plays alone, and from which run it lacks the pads."""
        if self.ls.host or p.hid != self.ls.host_hid or len(body) < 18 or self.ls.feed is None:
            return
        sid, src, port, x, lim, need = struct.unpack(">IBBIII", body[:18])
        if sid != self.ls.sid or src != self.ls.src or need < self.seen:
            return
        self.seen = need
        self.ls.feed.local(port, x, lim)
        self.need = need if lim > x else None
        if self.need is not None:
            self.send_report()
        self.ls.pump()

    def send_report(self):
        """A seat: who our game says competes and, in a stretch, the pads our Saturn played from the run the host
        lacks."""
        p, f = self.L.peers.get(self.ls.host_hid), self.ls.feed
        if p is None or not p.sess or f is None or self.ls.shared_save.waiting:
            return
        pads, run = [], self.need
        while run is not None and run in f.exact and len(pads) < 64:
            pads.append(f.exact[run])
            run += 1
        self.sent, self.ended_sent = f.turn, f.ended
        t = f.turn or (0xFFFFFFFF, 0)
        self.L._send(D_LS_ACT, struct.pack(">IBIBIBI", self.ls.sid, self.ls.src, t[0], t[1], self.need or 0, len(pads),
                                           0xFFFFFFFF if f.ended is None else f.ended) + ls_row(pads, self.ls.width), p)

    def on_report(self, p, body):
        if not self.ls.host or len(body) < 19 or self.ls.relay is None:
            return
        sid, src, trun, mask, first, n, ended = struct.unpack(">IBIBIBI", body[:19])
        if sid != self.ls.sid or self.ls.recv.get(p.hid) != src or len(body) < 19 + n * self.ls.width:
            return
        if trun != 0xFFFFFFFF and trun >= self.turns.get(src, (-1, 0))[0]:
            self.turns[src] = (trun, mask)
        w = self.ls.width
        for i in range(n):
            self.ls.relay.lput(src, first + i, int.from_bytes(body[19 + i * w:19 + (i + 1) * w], "big"))
        if ended != 0xFFFFFFFF:
            self.ls.relay.lend(src, ended)
        l = self.ls.relay.loc
        if n and (l is None or l["src"] != src) and p.sess:   # it missed the word that its stretch is over
            self.L._send(D_LS_LOCAL, struct.pack(">IBBIII", self.ls.sid, src, 0, 0, 0, self.ls.relay.next), p)
        if self.ls.edge is None:
            self.ls.bundles.emit_later()


