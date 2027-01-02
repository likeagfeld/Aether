class WhoPlays:
    """Who in a room can play its game, and the words for who can't: the game isn't on their card, their disc is
    another, their helper too small or too old, or too far away. The rule for a disc and a ping (gate), and its words,
    are in RoomVersions."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.gate_told = None           # (room, game, why) our player was last told keeps it from a seat

    def has_game(self, hid, game):
        """That player's Saturn can load game: it is in its list or, with none, the disc it announced."""
        if hid == self.L.hid:
            return bool(game) and game in self._games(hid)
        p = self.L.peers.get(hid)
        if p is None or self._small(hid, game):
            return False
        if ROOM_ID_PAD.get(game) == 4 and not p.xflags & X_PADW4:
            return False                # an older helper cannot play its pads: as if it had not the disc
        return game in self._games(hid)

    def _games(self, hid):
        """{game: title} that player's Saturn can load."""
        if hid == self.L.hid:
            _, listing, plain = self.L.games_source()
            return dict(listing) if not plain else {self.L.local["game"]: self.L.local["title"]}
        p = self.L.peers.get(hid)
        return self.L.lists.of_peer(p) if p is not None else {}

    def other_disc(self, hid, game, title):
        """A key of DISC_NEEDED when that player has the same title under another id, else 0. ROOM_PROGRAMS has each
        game's disc of today; an id this helper does not know may be a newer one."""
        games, title = self._games(hid), ROOM_GAME_IDS.get(game, (title or "").upper())
        same = [g for g, t in games.items() if ROOM_GAME_IDS.get(g, (t or "").upper()) == title]
        if not title or not same or game in games:
            return 0
        listed = any(ROOM_GAME_IDS.get(g) == title for g in ROOM_PROGRAMS)
        old = [g for g in same + [game] if listed and g in ROOM_GAME_IDS and g not in ROOM_PROGRAMS]
        if set(same) <= set(old):
            return OUT_OLDER
        if any(g in ROOM_PROGRAMS for g in same) and (game in old or game in ROOM_PROGRAMS):
            return OUT_ROOMS_OLDER if game in old else 0
        return OUT_OTHER

    def _small(self, hid, game):
        """That player's helper says it has no memory for game, its room's."""
        p = self.L.peers.get(hid)
        return bool(game) and p is not None and p.small_for == game

    def counted(self, r):
        """The members whose games a pick must be in: everyone known to have any online game, watchers too."""
        return [h for h in r.members if not self.L.lists.no_games(h)]

    @staticmethod
    def _no_game(names, title, verbs=("doesn't have", "don't have")):
        """(who does not have title; the same in the NEWS_MAX a Saturn gets: no name cut)"""
        line = "%s %s " % (", ".join(names), verbs[len(names) != 1])
        return line + title, next((t for t in (line + title, line + "it") if len(t) <= NEWS_MAX),
                                  "%d players %s it" % (len(names), verbs[1]))

    @staticmethod
    def _out_line(names, why):
        """(who is not counted and why; the same in NEWS_MAX)"""
        one, s = len(names) == 1, "" if why == OUT_NONE else "'s"
        said = {OUT_NONE: " has no online games" if one else " have no online games",
                OUT_CARD: " SD card isn't answering" if one else " SD cards aren't answering",
                OUT_UNREAD: " games are not read yet"}[why]
        line = ", ".join(n + s for n in names) + said
        return line, line if len(line) <= NEWS_MAX else "%d players%s%s" % (len(names), s[:1], said)

    def lack_line(self, r, why, names, title):
        """(why these players cannot play title; the same in NEWS_MAX). A disc's room screen keeps what follows " needs "
        and shortens the name."""
        if why in DISC_NEEDED:
            names = [self.rooms.name_of(r.host, r)] if why == OUT_ROOMS_OLDER else names
            need = (" needs " if len(names) == 1 else " need ") + DISC_NEEDED[why]
            return ", ".join(names) + need, (names[0] if len(names) == 1 else "%d players" % len(names)) + need
        if why == OUT_SMALL:
            return self._no_game(names, title, NO_MEMORY)
        return self._out_line(names, why) if why else self._no_game(names, title)

    def our_lack(self, r):
        """What our own player reads without the room's disc, as lack_line."""
        t = r.title or "the game"
        why = self.other_disc(self.L.hid, r.game, t)
        if why == OUT_ROOMS_OLDER:
            return self.lack_line(r, why, [], t)
        return ("You need " + DISC_NEEDED[why],) * 2 if why else ("You don't have " + t, "You don't have this game")

    def who_lacks(self, r, hids, title, game):
        """(why each of hids cannot play game, by name; the same in NEWS_MAX)"""
        by = {}
        for h in hids:
            why = self.L.lists.out_why(h) or (OUT_SMALL if self._small(h, game) else self.other_disc(h, game, title))
            by.setdefault(why, []).append(self.rooms.name_of(h, r))
        said = [self.lack_line(r, why, by[why], title) for why in sorted(by)]
        short = "; ".join(s for _, s in said)
        return "; ".join(l for l, _ in said), short if len(short) <= NEWS_MAX else "%d players can't play" % len(hids)

    def why_me(self):
        """What our own player reads when it is not counted."""
        why = self.L.lists.out_why(self.L.hid)
        return NO_GAMES_HERE if why == OUT_NONE and not self.L.menu_ver else OUT_ME.get(why, "")

    def lacking(self, r, game, title, hids=None):
        """(how many of those who count for a pick, or of hids, cannot load game; the line that names them; it for a
        Saturn)"""
        lack = [h for h in (self.counted(r) if hids is None else hids) if not self.has_game(h, game)]
        sure = [h for h in lack if not self.L.lists.due(h)]
        return (len(lack),) + self.who_lacks(r, sure or lack, title, game)

    def lackers(self, game):
        """The peer idx of each member of our room known to lack game; none for one whose list or card is not read."""
        r = self.rooms.room()
        lack = [h for h in self.counted(r) if not self.has_game(h, game) and not self.L.lists.due(h)] if r else []
        return [x for x in map(self.rooms.screen.idx, lack) if x is not None][:ROOM_MEMBERS]

    def start_lacking(self, r, count):
        """lacking() of those a start of the room's game puts on its pads. count: a countdown comes first, whose end
        looks again at a list still on its way."""
        return self.lacking(r, r.game, r.title or "the game",
                            [s[0] for s in r.seats[:self.rooms.seating.used(r)] if s and self.rooms.can_play(s[0]) and
                             not self.L.lists.no_games(s[0]) and not (count and self.L.lists.due(s[0]))])

    def too_many(self, r, game, title):
        """The host picks game for more people than it takes: told why, and True. Nobody is put out of the room."""
        most = game_members(title, game)
        if len(r.members) <= most:
            return False
        line = "%s rooms hold %d players" % (title, most)
        self.rooms.refusal = "%s, and %d are in this room." % (line, len(r.members))
        self.L.news.tell(line, line if len(line) <= NEWS_MAX else "That game's rooms hold %d players" % most)
        return True

    def apart_line(self, r, apart, host):
        """(for the page, for the Saturn, whose helper is too old to play without that link or None)."""
        names = tuple(self.rooms.name_of(h, r) for h in apart)
        old = next((h for h in apart + (host,) if h in self.L.peers and not self.L.peers[h].xflags & X_VIA), None)
        return "%s and %s are not linked to each other" % names + (
            ", and %s's DreamPi or PC is too old for Per player without that" % self.rooms.name_of(old, r)
            if old else ""), \
            "%s and %s not linked" % names, old

    def apart(self, hids, host):
        """The first two of them whose helpers are not linked to each other and that the lockstep host cannot pass each
        other's pads to (it is one of them, or one of the three is too old), or None."""
        ps = [self.L.peers[h] for h in hids if h in self.L.peers and self.L.peers[h].members is not None]
        via = {p.hid for p in ps if p.xflags & X_VIA} if host not in self.L.peers or \
            self.L.peers[host].xflags & X_VIA else ()
        return next(((a.hid, b.hid) for a, b in itertools.combinations(ps, 2)
                     if b.hid not in a.members and a.hid not in b.members and
                     (host in (a.hid, b.hid) or a.hid not in via or b.hid not in via)), None)

    def note_gate(self, r):
        """Host, between games: who may not sit for its disc is said, to our player with what to do about it, and a
        countdown that loses a player stops: the host decides. True when something was said."""
        if r.playing:
            return False
        me, V = self.L.hid, self.L.versions
        gates = {h: why for h, why in ((h, V.gate(r, h)) for h in r.members) if why > 0}
        new = [h for h, why in gates.items() if r.gated.get(h) != why]
        r.gated = gates
        r.ready = [h for h in r.ready if not V.lacks(r, h)]
        if not new:
            return False
        if me in gates:
            gates = {me: gates[me]}    # nobody can sit: only what keeps the host is said (our own words come from tick)
        else:
            self.L.news.tell(*V.line(r, gates, True))
        if me not in gates or me in new:
            self.rooms.say(r, V.line(r, gates, False)[1], me_too=False)
        if r.count_end is not None and any(self.rooms.seating.in_game(r, h) for h in new):
            r.count_end = None
            log.info("room %08X: the countdown stops: the host decides", r.rid)
        return True

    def cannot_sit(self, r, hid, seat):
        """Host: (member, why) of whom a move to seat would put in a seat of the game that its disc does not allow."""
        used = self.rooms.seating.used(r) if r.game else 0
        there, old = r.seats[seat], r.seat_of(hid)
        for h, to, was in ((hid, seat, old), (there[0] if there else None, old, seat)):
            if h is not None and to is not None and to < used <= (used if was is None else was):
                why = self.L.versions.gate(r, h)
                if why:
                    return h, why
        return None

    def refuse_seat(self, r, who):
        h, why = who
        V = self.L.versions
        if h == self.L.hid:
            self.L.news.tell(*V.own_line(r, why))
        else:
            self.L.news.tell(*V.line(r, {h: why}, True))
            self.rooms.say(r, V.line(r, {h: why}, False)[1], me_too=False)
        self.rooms.changed(r, "no seat for %s: %s" % (self.rooms.name_of(h, r), V.line(r, {h: why}, False)[0]))
        return E_DISC

    def no_seat_for_us(self, r, seat):
        """A guest, before it asks: E_DISC, and our player told why, when its disc keeps it from that seat."""
        why = self.L.versions.gate(r, self.L.hid) if r.game and seat < self.rooms.seating.used(r) else 0
        if why:
            self.L.news.tell(*self.L.versions.own_line(r, why))
        return E_DISC if why else 0

    def say_gates(self, r, hids):
        """Host: why these are not in the start, to our player and the room."""
        V = self.L.versions
        gates = {h: V.gate(r, h) or G_OTHER for h in hids}
        self.rooms.say(r, V.line(r, gates, False)[1], me_too=False)
        self.L.news.tell(*V.line(r, gates, True))

    def unchecked(self, r):
        """{player in a seat of the game: G_WAIT} whose disc is not known yet; it ends (RoomVersions._late)."""
        return {s[0]: G_WAIT for s in r.seats[:self.rooms.seating.used(r)] if s and self.rooms.can_play(s[0]) and
                self.L.versions.gate(r, s[0]) == G_WAIT}

    def tell_gate(self, r):
        """Our player hears what keeps it from a seat; a room whose host's helper checks nobody is left."""
        V = self.L.versions
        if r is None or r.playing:
            return
        if V.host_too_old(r):
            return self.leave_old_host(r)
        why = V.gate(r, self.L.hid)
        key = (r.rid, r.game, why) if why > 0 else None
        if key and key != self.gate_told:
            self.L.news.tell(*V.own_line(r, why))
        self.gate_told = key

    def leave_old_host(self, r):
        line = self.L.versions.own_line(r, G_OLD_HOST)
        self.rooms.leave()
        self.L.news.tell(*line)


