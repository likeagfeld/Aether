class RoomSeating:
    """Who sits where in a room we host: the seats its game uses, the wait line, and who moves up when a game is
    over."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    def room_seats(self, r):
        return ROOM_SEATS_MAX

    def used(self, r):
        return min(len(r.seats), game_seats(r.title, r.game)[0]) if r.game else len(r.seats)

    def places(self, r):
        """(the seats r's game uses, how many are taken), or (0, 0): no game, or a game of another host's not known
        here."""
        if not r.game or (r.host != self.L.hid and not seats_known(r.title, r.game)):
            return 0, 0
        used = self.used(r)
        return used, sum(1 for s in r.seats[:used] if s)

    def fill(self, r):
        """Members waiting for a seat (not watching by choice) take the open ones, in join order: a member with the
        game takes one the game uses, one without it a seat past them."""
        used = self.used(r)
        for h in r.members:
            if r.seat_of(h) is None and not r.detached(h):
                free = [i for i, s in enumerate(r.seats) if s is None]
                if not free:
                    return
                plays = [i for i in free if i < used]
                out = [i for i in free if i >= used]
                owner = not r.game or ((self.rooms.who_plays.has_game(h, r.game) or self.L.lists.due(h)) and
                                       self.L.versions.gate(r, h) == 0)
                r.seats[(plays or out)[0] if owner else (out or plays)[0]] = (h, 0)

    def seat_owners(self, r):
        """Members with the game who sit out, into the game's seats that are open or held by a member without it,
        when there are enough of those for all of them. Returns the moves as (helper id, seat)."""
        if not r.game:
            return []
        used = self.used(r)
        has = lambda h: self.rooms.who_plays.has_game(h, r.game)
        gate = lambda h: self.L.versions.gate(r, h)
        out = [h for h in r.members if has(h) and not r.detached(h) and
               (r.seat_of(h) is None or r.seat_of(h) >= used) and gate(h) == 0]
        free = [i for i in range(used) if r.seats[i] is None or not has(r.seats[i][0]) or gate(r.seats[i][0]) > 0]
        if not out or len(out) > len(free):
            return []
        moves = []
        for h, seat in zip(out, free):
            old, there = r.seat_of(h), r.seats[seat]
            r.seats[seat] = (h, 0)
            if old is not None:
                r.seats[old] = there
            elif there:
                spare = next((i for i in range(used, len(r.seats)) if r.seats[i] is None), None)
                if spare is not None:
                    r.seats[spare] = there
                else:
                    r.mflags[there[0]] = r.mflags.get(there[0], 0) | M_DETACHED
            moves.append((h, seat))
        return moves

    def in_game(self, r, h):
        s = r.seat_of(h)
        return s is not None and s < self.used(r)

    def sit_out(self, r):
        """Host, between games: a member who is not counted, or whose disc is not the room's, leaves the seats the game
        uses, and is seated again once it may be. True when anyone moved."""
        if not r.game or r.playing:
            return False
        used, out = self.used(r), {h for h in r.members if self.L.lists.no_games(h)}
        gates = {h: self.L.versions.gate(r, h) for h in r.members if h not in out}
        gated = {h for h, why in gates.items() if why > 0}
        moved = [s[0] for s in r.seats[:used] if s and s[0] in out | gated]
        for h in moved:
            r.seats[r.seat_of(h)] = None
            spare = next((i for i in range(used, len(r.seats)) if r.seats[i] is None), None)
            if spare is None:
                r.mflags[h] = r.mflags.get(h, 0) | M_DETACHED
                if h in gated:
                    r.benched.add(h)
            else:
                r.seats[spare] = (h, 0)
        others = [h for h in moved if h != self.L.hid and h in out]
        if others:
            self.L.news.tell(*self.rooms.who_plays.who_lacks(r, others, r.title, r.game))
        out |= gated | {h for h, why in gates.items() if why == G_WAIT and not self.in_game(r, h)}
        # its card answers now: once it is read
        out |= {h for h in r.sat_out if h in r.members and self.L.lists.due(h)}
        back, r.sat_out = r.sat_out - out, out
        for h in back & r.benched:
            r.benched.discard(h)
            r.mflags[h] = r.mflags.get(h, 0) & ~M_DETACHED
        return bool(self.seat_owners(r) if moved or back else ()) or bool(moved)

    def move(self, r, hid, seat):
        """Host: put hid in seat (swapping with whoever is there), or make it watch (seat None)."""
        old = r.seat_of(hid)
        r.benched.discard(hid)
        if seat is None:
            if old is not None:
                r.seats[old] = None
            r.mflags[hid] = r.mflags.get(hid, 0) | M_DETACHED
            self.fill(r)
            return
        there = r.seats[seat]
        r.seats[seat] = (hid, 0)
        r.mflags[hid] = r.mflags.get(hid, 0) & ~M_DETACHED
        if old is not None and old != seat:
            r.seats[old] = there
        elif there and there[0] != hid:
            r.mflags[there[0]] = r.mflags.get(there[0], 0) | M_DETACHED

    def resize(self, r, n):
        if n < len(r.seats):
            r.seats = r.seats[:n]
        else:
            r.seats += [None] * (n - len(r.seats))
        self.fill(r)

    def rotate(self, r):
        """Host, a game over with someone waiting: its players go to the back of the line in seat order, then
        the game's free seats, lowest first, go to whoever has waited longest (and has the game)."""
        used = self.used(r)
        for i in range(used):
            s = r.seats[i]
            if s:
                r.seats[i] = None
                r.mflags[s[0]] = r.mflags.get(s[0], 0) | M_DETACHED
                if s[0] not in r.line:
                    r.line.append(s[0])
        for i in range(used):
            h = next((h for h in r.line if h in r.members and (
                not r.game or (self.rooms.who_plays.has_game(h, r.game) and self.L.versions.gate(r, h) == 0))), None)
            if h is None:
                break
            if r.seats[i] is None:
                r.line.remove(h)
                self.move(r, h, i)
        self.fill(r)
        log.info("room %08X: next game %s; waiting: %s", r.rid, ", ".join(
            "P%d %s" % (i + 1, self.rooms.name_of(s[0], r)) for i, s in enumerate(r.seats[:used]) if s),
                 ", ".join(self.rooms.name_of(h, r) for h in r.line) or "nobody")

    def wait(self, r, hid, yes):
        """Host: hid joins (yes) or leaves the wait line; a member in a game seat cannot wait."""
        if yes == (hid in r.line):
            return 0
        if yes:
            if self.in_game(r, hid):
                return E_SEAT
            r.line.append(hid)
        else:
            r.line.remove(hid)
        self.rooms.changed(r, "%s %s" % (self.rooms.name_of(hid, r), "waits to play" if yes else "stops waiting"))
        return 0


