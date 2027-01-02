class PlayerView:
    """The players as our Saturn's menu and the page show them: names, where they are, pings, and STATE's rows."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.suffixes = {}              # hid -> the id bytes (hex) shown after its name, kept for the session
        self.old_told = set()           # the helpers out_of_date() has named to our player
        self.roster_gens = Generations()

    def ping_ms(self, p):
        """The whole way from our Saturn to a linked peer's and back in ms: our line, the helpers' way, its line. 0xFFFF
        while any of them is not known, so never too small a number."""
        if p is None or p.state != "linked" or p.rtt is None or not self.L.line.ms or not p.line_ms:
            return 0xFFFF
        return min(0xFFFE, self.L.line.ms + int(round(p.rtt * 1000)) + p.line_ms)

    def with_conn(self, ms, hid):
        """A ping as our Saturn reads it: with CAP_LINKS how that player is connected in the top four bits, ms below."""
        if not self.L.links_client:
            return ms
        return (self.L.conn_of(hid) & 15) << 12 | min(ms, 0xFFE if ms < 0xFFFF else 0xFFF)

    def ping_stepped(self, p):
        """ping_ms as the top of its PING_STEPS step, which moves only once ping_ms leaves it by PING_HOLD."""
        ms = self.ping_ms(p)
        if ms == 0xFFFF:
            p.ping_step = None
            return ms
        i = p.ping_step
        if i is None or not ping_in_step(ms, i):
            i = p.ping_step = next(k for k, top in enumerate(PING_STEPS) if ms <= top)
        return PING_STEPS[i]

    def shown_name(self, p):
        """p's name, with its helper id's first bytes once ours or another player's is the same (then all session)."""
        sfx = self.suffixes.get(p.hid)
        u = p.name.upper()
        if sfx is None and u and (u == self.L.local["name"].upper() or
                                  any(q is not p and q.state != "gone" and q.name.upper() == u
                                      for q in self.L.peers.values())):
            sfx = self.suffixes[p.hid] = self._suffix(p)
        return _suffixed(p.name, sfx) if sfx and p.name else p.name

    def _suffix(self, p):
        """As few id bytes as keep p's shown name apart from every other name shown, or due to be."""
        taken = {self.L.local["name"].upper()}
        for q in self.L.peers.values():
            if q is not p:
                taken.add(q.name.upper())
                q_sfx = self.suffixes.get(q.hid) or ("%02X" % q.hid[0] if q.name.upper() == p.name.upper() else None)
                if q_sfx:
                    taken.add(_suffixed(q.name, q_sfx).upper())
        for n in range(1, 4):
            if _suffixed(p.name, p.hid[:n].hex().upper()).upper() not in taken:
                break
        return p.hid[:n].hex().upper()

    def adopt_name(self, p, shown):
        """The name an introducer showed for p: take its suffix as ours."""
        base, _, sfx = shown.rpartition("-")
        name = base if p.name in ("", shown) else p.name
        if (p.hid not in self.suffixes and base and 2 <= len(sfx) <= 6 and len(sfx) % 2 == 0 and
                sfx == p.hid[:len(sfx) // 2].hex().upper() and _suffixed(name, sfx) == shown):
            self.suffixes[p.hid], p.name = sfx, name

    def out_of_date(self):
        """[(helper, line for our player, the same in NEWS_MAX)]: each shown player whose helper announces an older version
        than ours, and ours when a newer one is there. It is only said: nothing is refused or played differently."""
        ps = [p for p in self.shown() if p.state == "linked" and p.name]
        out = [(p.hid,) + RoomVersions._fit(*_old_lines(self.shown_name(p))) for p in ps if p.ver < self.L.version]
        if any(p.ver > self.L.version for p in ps):
            out.append((self.L.hid,) + ("Your DreamPi or PC is out of date",) * 2)
        return out

    def warn_out_of_date(self):
        for h, text, short in self.out_of_date():
            if h not in self.old_told:
                self.old_told.add(h)
                log.warning("%s (ours is version %d)", text, self.L.version)
                self.L.news.tell(text, short)

    def shown(self):
        """The peers a player sees: not one that left the lobby and kept only the household link."""
        return [p for p in self.L.listed() if not p.lflags & L_LEFT]

    def row_where(self, p, switching, lobby):
        where = {"lost": W_LOST, "gone": W_GONE}.get(p.state, p.where)
        game = p.game
        if where == W_PLAYING and p.partner != self.L.hid:
            where = W_WITH_OTHER
        if lobby and p.state == "linked" and p.xflags & X_RETURNING:
            return (W_RECONNECTING if p.xflags & X_RECONNECTING else W_RETURNING), 0
        if lobby and p.state == "linked" and p.xflags & X_RECONNECTING and \
                where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_RECONNECTING, 0
        if lobby and p.state == "linked" and p.lflags & L_LOADING and where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_LOADING, p.pick or p.want or game
        if switching and p.pick and where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_SWITCHING, p.pick
        if lobby and where == W_SWITCHBOARD and p.lflags & L_IDLE:
            return W_IDLE, game
        return where, game

    def state_body(self, switching=False, flags=0, ver=0, start=0, games_gen=0, held=None):
        """STATE; switching: the Saturn knows W_SWITCHING. A lobby Saturn (ver 5) gets one page from start, flag
        bytes for asking, and a trailer. A roster client's held: the roster gen its POLL says it holds."""
        lobby = ver >= LOBBY_SATURN_VERSION
        roster = lobby and self.L.roster_client
        everyone = self.shown()
        partner = self.L.partner.peer()
        now = self.L.clock()
        if roster:
            rows = [self._state_row(p, switching, lobby, partner, now, ver) for p in everyone]
            pings = [self.with_conn(self.ping_stepped(p), p.hid) for p in everyone] if self.L.pings_client else []
            gen = self.roster_gens("roster", (tuple(rows), tuple(pings)))
            if start == 0 and held == gen:
                start = len(everyone)        # no rows: the client's stand
            shown = everyone[start:start + STATE_PAGE]
            rows = b"".join(rows[start:start + STATE_PAGE])
        else:
            shown = everyone[start:start + STATE_PAGE] if lobby else everyone[:OLD_STATE_ROWS]
            rows = b"".join(self._state_row(p, switching, lobby, partner, now, ver) for p in shown)
        fl = self.L.flags | flags | (F_FINDING if self.L.lobby.phase == "look" else 0)
        if self.L.lobby.on and self.L.lobby.mm_error:
            fl |= F_FIND_ERROR
        body = bytes([fl, len(shown)]) + rows
        if lobby:
            body += bytes([min(len(everyone), 255), 0 if roster and not shown else start, self.lobby_state(),
                           partner.idx if partner else 0])
            body += struct.pack(">IBB", self.L.partner.want, int(self.L.partner.want_launch), games_gen & 0xFF)
            body += bytes(self.L.rooms.screen.gens())    # rooms gen, our room's gen (a client re-reads ROOMS?/ROOM?)
            secs = self.L.rooms.host_start.countdown()
            body += bytes([0xFF if secs is None else min(secs, 0xFE)])
        if roster:
            # then the roster gen, and with pings a u16 for each row (no count): five rows fill the 126 bytes
            return body + bytes([gen]) + b"".join(struct.pack(">H", v) for v in pings[start:start + len(shown)])
        if lobby and self.L.pings_client:
            # then this page's rows' pings (ms, 0xFFFF unknown): five fill the 126-byte body exactly
            body += bytes([len(shown)]) + b"".join(
                struct.pack(">H", self.with_conn(self.ping_ms(p), p.hid)) for p in shown)
        return body

    def status_of(self, hid, switching=True):
        """(where, game) shown for that player: lobby, room (game: the room's handle), loading, playing, returning,
        reconnecting or offline. A start's members read loading until their game says so, or the others play without
        them."""
        if hid == self.L.hid:
            if self.L.presence.returning:
                return W_RETURNING, 0
            where, game = self.L.presence.where(), self.L.local["game"]
            if self.L.presence.loading:
                return W_LOADING, self.L.partner.want or game
            away = self.L.presence.absent_s()
        else:
            p = self.L.peers.get(hid)
            if p is None:
                return W_OFFLINE, 0
            where, game = self.row_where(p, switching, True)
            away = p.absent
        if where in (W_AWAY, W_RECONNECTING):
            return (W_RECONNECTING if away < AWAY_GRACE_S else W_OFFLINE), 0
        if where == W_LOST:
            return W_OFFLINE, 0
        if where not in (W_CONNECTING, W_SWITCHBOARD, W_IDLE):
            return where, game
        r = self.L.rooms.room_of(hid)
        if r is None:
            return where, game
        if r.start and r.phase != PH_IDLE and hid in self.L.rooms.start_loading.included(r.start) and \
                (r.phase != PH_PLAYING or game == r.start["game"]) and \
                (r.rid, r.start["stamp"], hid) not in self.L.played:      # one that left the game is back in the room
            return W_LOADING, r.game
        return W_IN_ROOM, self.L.rooms.screen.handle(r.rid)      # the room's ROOMS handle: the Saturn names its host

    def _state_row(self, p, switching, lobby, partner, now, ver=0):
        if lobby and ver >= STATUS_SATURN_VERSION:
            where, game = self.status_of(p.hid, switching)
        else:           # an older menu reads 12 and 13 as the lobby and 11 not at all
            where, game = self.row_where(p, switching, lobby)
            where = W_RETURNING if where == W_RECONNECTING else where
        if lobby:
            mine = ((R_ASKED if self.L.partner.asked == p.hid else 0) | (R_PARTNER if partner is p else 0) |
                    (R_READY if self.L.partner.ready_for == p.hid else 0))
            theirs = ((R_THEY_ASKED if p.ask == self.L.hid and not p.hide_ask else 0) |
                      (R_DECLINED if now < p.declined_until else 0) | (R_THEY_READY if self.L.partner.they_ready(p) else 0) |
                      (R_NONE_SHARED if self.L.lists.none_shared(p) else 0))
        else:
            mine = int(self.L.partner.ready_for == p.hid or self.L.partner.asked == p.hid)
            theirs = int(self.L.partner.they_ready(p) or (p.state == "linked" and p.ask == self.L.hid))
        nm = self.shown_name(p).encode("ascii", "replace")[:12]
        return struct.pack(">BBIBB", p.idx, where, game, mine, theirs) + nm + bytes(12 - len(nm))

    def lobby_state(self):
        if not self.L.lobby.on:
            return LB_OFF
        if not self.L.presence.online:
            return LB_OFFLINE
        if self.L.presence.idle_left:
            return LB_IDLE_LEFT
        if self.L.presence.gone_left:
            return LB_GONE_LEFT
        if not self.L.lobby.joined:
            return LB_OFF
        if self.L.full():
            return LB_FULL
        return LB_LOOKING if self.L.lobby.phase == "look" else LB_IN

    def title_for(self, game):
        if game == self.L.local["game"]:
            return self.L.local["title"]
        for p in self.L.peers.values():
            if p.game == game and p.title:
                return p.title
            if p.games and game in p.games:
                return p.games[game]
        return ""


