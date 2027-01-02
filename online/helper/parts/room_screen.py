class RoomScreen:
    """The rooms and ours as our player sees them: the pages of ROOMS and ROOM for the Saturn, plain data for the
    page."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.handles, self.next_handle = {}, 1
        self.gen = Generations()

    def handle(self, rid):
        if rid not in self.handles:
            used = set(self.handles.values())
            if len(used) >= 254:
                return 0                # none left: 0 is no room's handle
            while self.next_handle in used or self.next_handle in (0, 0xFF):
                self.next_handle = self.next_handle % 254 + 1
            self.handles[rid] = self.next_handle
            self.next_handle = self.next_handle % 254 + 1
        return self.handles[rid]

    def by_handle(self, h):
        return next((rid for rid, x in self.handles.items() if x == h and rid in self.rooms.by_id), None)

    def listed(self):
        """Rooms to show: ours first, then the ones that invited us, then by host name."""
        rs = [r for r in self.rooms.by_id.values() if not r.closed]
        return sorted(rs,
                      key=lambda r: (r.rid != self.rooms.mine, not self.rooms.invited(r),
                                     self.rooms.name_of(r.host, r), r.rid))

    def view(self):
        """The lobby and our room as plain data (the browser companion's JSON)."""
        me = self.L.hid

        def who(h, r=None):
            return {"id": h.hex(), "name": self.rooms.name_of(h, r), "me": h == me}
        rooms = []
        for r in self.listed():
            rooms.append({"id": "%08x" % r.rid, "host": who(r.host, r), "game": "%08x" % r.game, "title": r.title,
                          "private": r.private, "playing": r.playing, "seats": len(r.seats), "taken": r.taken(),
                          "members": len(r.members), "mine": r.rid == self.rooms.mine, "invited": self.rooms.invited(r)})
        out = {"me": who(me), "rooms": rooms, "room": None,
               "players": [who(p.hid) for p in self.L.view.shown()
                           if p.state == "linked" and not self.rooms.in_room(p.hid)]}
        r = self.rooms.room()
        if r is not None:
            host = r.host == me
            missing = self.rooms.start_loading.missing(r) if r.phase in (PH_LOADING, PH_WAITING) else []
            out["room"] = {
                "id": "%08x" % r.rid, "host": who(r.host, r), "i_host": host, "game": "%08x" % r.game,
                "title": r.title, "private": r.private, "playing": r.playing, "delay_mode": DELAY_MODES[r.dmode], "delay_fix": r.fix,
                "seats": [dict(who(s[0], r), seat=i, pad=s[1], flags=r.mflags.get(s[0], 0)) if s else {"seat": i}
                          for i, s in enumerate(r.seats)],
                "watching": [dict(who(h, r), flags=r.mflags.get(h, 0)) for h in r.members if r.seat_of(h) is None],
                "invited": [who(h, r) for h in r.invites],
                "waiting": [who(h, r) for h in r.line],
                "requests": [dict(who(h, r), seat=s) for h, s in r.requests.items()],
                "phase": ("idle", "loading", "waiting", "playing")[r.phase], "secs": self.rooms.host_start.countdown(),
                "used": game_seats(r.title, r.game)[0] if r.game else ROOM_SEATS_MAX,
                "not_loaded": [who(h, r) for h in missing],
                "can": (["game", "private", "delay", "seat", "grant", "invite", "start", "wait", "leave"] if host else
                        ["take", "detach", "request", "wait", "leave"])}
        return out

    def idx(self, h):
        if h == self.L.hid:
            return 0
        p = self.L.peers.get(h)
        return p.idx if p is not None and p.state != "gone" else None

    def _rooms_rows(self):
        me = self.L.hid
        rows = []
        for r in self.listed():
            fl = ((RF_PRIVATE if r.private else 0) | (RF_PLAYING if r.playing else 0) |
                  (RF_MINE if r.rid == self.rooms.mine else 0) | (RF_HOST if r.host == me else 0) |
                  (RF_INVITED if self.rooms.invited(r) else 0))
            idx = [x for x in (self.idx(h) for h in r.members) if x is not None][:ROOM_MEMBERS]
            host = self.idx(r.host)
            seats, taken = self.rooms.seating.places(r) if self.L.seats_client else (len(r.seats), r.taken())
            rows.append(struct.pack(">BBIBBBB", self.handle(r.rid), fl, r.game, seats, taken, len(r.members),
                                    0xFF if host is None else host) +
                        bytes([len(idx)]) + bytes(idx) + _pack_str(self.rooms.name_of(r.host, r), 12))
        return rows

    def rooms_body(self, start):
        rows = self._rooms_rows()
        out, n = b"", 0
        for row in rows[start:]:
            if 4 + len(out) + len(row) > MAX_LEN - 2:
                break
            out += row
            n += 1
        return bytes([self.gen("rooms", rows), min(len(rows), 255), start, n]) + out

    def _room_rows(self):
        r = self.rooms.room()
        if r is None:
            return []
        rows = []
        for i, s in enumerate(r.seats):
            if s:
                rows.append((s[0], self._seat_shown(r, i)))
        rows += [(h, SEAT_NONE) for h in r.members if r.seat_of(h) is None]
        rows += [(h, SEAT_INVITED) for h in r.invites]
        out = []
        for h, seat in rows:
            idx = self.idx(h)
            row = [0xFF if idx is None else idx, seat, r.mflags.get(h, 0) if seat != SEAT_INVITED else 0,
                   r.requests.get(h, SEAT_NONE)]
            if self.L.status_client:        # an older reader takes this byte as the name's length
                where = self.L.view.status_of(h)[0]
                row.append((W_PLAYING if where == W_WITH_OTHER else where) | self.L.versions.status_bits(r, h))
            out.append(bytes(row) + _pack_str(self.rooms.name_of(h, r), 12))
        return out

    def _seat_shown(self, r, seat):
        """Aether's menu has no seats past the game's (it reads them as P5 of 4): one there reads as watching."""
        return SEAT_NONE if self.L.pings_client and seat is not None and seat >= self.rooms.seating.used(r) else seat

    def _room_head(self):
        r = self.rooms.room()
        if r is None:
            code = self.rooms.note[0] if self.L.clock() < self.rooms.note[1] else 0
            return struct.pack(">BBIBBBB", 0, 0, 0, 0, SEAT_NONE, 0, code)
        me = self.L.hid
        fl = ((RF_PRIVATE if r.private else 0) | (RF_PLAYING if r.playing and not self.L.going_home() else 0) | RF_MINE |
              (RF_HOST if r.host == me else 0))
        seat = self._seat_shown(r, r.seat_of(me))
        host = self.idx(r.host)
        code = self.rooms.note[0] if self.L.clock() < self.rooms.note[1] else 0
        return struct.pack(">BBIBBBB", self.handle(r.rid), fl, r.game, len(r.seats),
                           SEAT_NONE if seat is None else seat,
                           0xFF if host is None else host, code)

    def _room_tail(self):
        """After the rows: the start's phase, the seats the game uses, the news, the next host and the delay mode."""
        r = self.rooms.room()
        seq, text = self.L.news.now(short=True)
        news = bytes([seq]) + _pack_str(text, NEWS_MAX)
        if r is None:
            return bytes([PH_IDLE, 0]) + news + bytes([0xFF, DM_ADAPTIVE])
        nxt = self.rooms.next_host(r)
        nxt = self.idx(nxt) if nxt is not None else None
        tail = (bytes([PH_IDLE if self.L.going_home() else r.phase, self.rooms.seating.used(r) if r.game else ROOM_SEATS_MAX]) + news +
                bytes([0xFF if nxt is None else nxt, r.dmode]))
        if not r.line and not r.ready and not self.L.pings_client:
            return tail
        # then each member row's place in the wait line, 0: not waiting, in the rows' order (an older client stops
        # before it); the invited rows after them carry none, so the first page always has room for a row
        rows = ([s[0] for s in r.seats if s] + [h for h in r.members if r.seat_of(h) is None])[:ROOM_MEMBERS]
        tail += bytes([len(rows)] + [r.line.index(h) + 1 if h in r.line else 0 for h in rows])
        if not self.L.pings_client:
            return tail
        # then, for Aether's menu, each member's ping (ms, 0xFFFF unknown, ours too): at most ROOM_PINGS
        held = rows[:ROOM_PINGS]
        pings = [self.L.view.with_conn(0xFFFF if h == self.L.hid else self.L.view.ping_ms(self.L.peers.get(h)), h)
                 for h in held]
        tail += bytes([len(pings)]) + b"".join(struct.pack(">H", v) for v in pings)
        # then who is ready: the member rows' count and a 16-bit mask, row 0 the lowest bit
        mask = sum(1 << i for i, h in enumerate(rows[:16]) if h in r.ready)
        # then ms until the host's Start countdown ends, 0: none runs (u16, big-endian)
        tail += bytes([min(len(rows), 16)]) + struct.pack(">HH", mask, count_ms(r, self.L.clock()))
        if not self.L.links_client:
            return tail
        # then the ping limit, the game's default delay choice (DM_*, 0xFF: none) and Fixed's frames (0: measured)
        default = self.rooms.game_settings.default_mode(r)
        return tail + bytes([r.ping_max // 10, 0xFF if default is None else default, r.fix])

    def room_body(self, start):
        """One page of rows; the whole tail on the first page only (later ones end after phase and seats used)."""
        rows = self._room_rows()
        head, tail = self._room_head(), self._room_tail()
        gen = self.gen("room", (head, rows, tail))
        self.L.news.held = False
        if self.L.news.last[2] == float("inf"):
            self.L.news.last = self.L.news.last[:2] + (self.L.clock() + NEWS_S,) + self.L.news.last[3:]
        if self.rooms.note[1] == float("inf"):
            self.rooms.note = (self.rooms.note[0], self.L.clock() + ROOM_NOTE_S)
        if start:
            tail = tail[:2]
        room = MAX_LEN - 2 - 1 - len(head) - 3 - len(tail)
        page = []
        for row in rows[start:start + ROOM_PAGE]:
            if len(row) > room and page:
                break
            page.append(row)
            room -= len(row)
        return bytes([gen]) + head + bytes([min(len(rows), 255), start, len(page)]) + b"".join(page) + tail

    def gens(self):
        ours = self._room_head(), self._room_rows(), self._room_tail()
        return self.gen("rooms", self._rooms_rows()), self.gen("room", ours)


