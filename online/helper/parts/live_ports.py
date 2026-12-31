class LivePorts:
    """A room's seats changed while its game plays: a player gets another's port, every console's game taking it at one
    frame."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    def now(self, r):
        """While the room's lockstep game plays: (its start, the ports it has, the ports with no pad plugged in, the
        members whose consoles run it)."""
        st = r.start
        if r.phase != PH_PLAYING or not st or st["kind"] != K_LOCKSTEP:
            return None
        ls = self.L.ls
        if ls is not None and ls.sid == st["sid"] and ls.relay is not None:
            off = set(ls.relay.absent)
            ingame = {h for i, h in enumerate(ls.srcs) if h and i not in ls.relay.dead}
        else:
            off = {i for i, h in enumerate(st["plays"]) if h is None}
            ingame = set(self.rooms.start_loading.included(st))
        return st, len(st["plays"]), off, ingame

    def _hids(self, r, n, off):
        return [r.seats[p][0] if p < len(r.seats) and r.seats[p] and p not in off else None for p in range(n)]

    def move(self, r, hid, seat, live):
        """Host, while the room's lockstep game plays: the move (or swap, or watch) and the ports it changes, which
        every console's game takes at the same frame."""
        st, n, off, ingame = live
        if seat is not None and seat < n and seat in off:
            return E_PORT_OFF, 0
        saved = (list(r.seats), dict(r.mflags))
        before = self._hids(r, n, off)
        self.rooms.seating.move(r, hid, seat)
        after = self._hids(r, n, off)
        if any(h is not None and h not in ingame and h != before[p] for p, h in enumerate(after)):
            r.seats, r.mflags = saved
            return E_NOT_IN_GAME, 0
        ls = self.L.ls
        if st["lshost"] == self.L.hid and ls is not None and ls.sid == st["sid"] and ls.relay is not None:
            for h in [h for h in after if h is not None and h not in before]:
                why = ls.live_seats.port_wait(h)
                if why:
                    r.seats, r.mflags = saved
                    self.rooms.refusal = "%s's game is %s: no port for it now." % (self.rooms.name_of(h, r), why)
                    self.rooms.say(r, "%s's game is %s" % (self.rooms.name_of(h, r), why))
                    self.rooms.changed(r)
                    return E_NOT_READY, 0
        r.requests.pop(hid, None)
        moves = []
        for h in set(x for x in before + after if x):
            a, b = (after.index(h) if h in after else None), (before.index(h) if h in before else None)
            if a != b:
                moves.append((n if a is None else a,
                              "%s %s" % (self.rooms.name_of(h, r), "out" if a is None else "to P%d" % (a + 1))))
        if moves:
            self._send(st, after)
            self.rooms.say(r, "Now: " + ", ".join(t for _, t in sorted(moves)))
        self.rooms.changed(r,
                           "live: %s %s" % (self.rooms.name_of(hid, r),
                                            "to P%d" % (seat + 1) if seat is not None else "watches"))
        return 0, 0

    def _send(self, st, hids):
        L = self.L
        if st["lshost"] == L.hid:
            if L.ls is not None and L.ls.sid == st["sid"]:
                L.ls.live_seats.seat_ports(hids)
            return
        p = L.peers.get(st["lshost"])
        if p is not None and p.sess:
            body = struct.pack(">IB", st["sid"], len(hids)) + b"".join(h or NO_HID for h in hids)
            for _ in range(3):
                L._send(D_LS_SEAT, body, p)


