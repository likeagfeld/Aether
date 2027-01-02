class GameLists:
    """Which games each player's Saturn can load: the lists the helpers send each other, and who has none and why."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.listless = {}              # helper id -> since when its Saturn is on a menu that has sent no game list

    def of_peer(self, p):
        """{game: title} its Saturn can load: its list, a menu's last one while a newer is fetched; with none, the disc
        it announced."""
        if p.members is not None and not p.lflags & L_PLAIN and p.games and (
                p.games_have == p.games_gen or not p.game):
            return p.games
        return {p.game: p.title or self.L.view.title_for(p.game)} if p.game else {}

    def of_card(self, p):
        """(the games a player's card shows: the last list its menu sent, a disc it announced; whether its list may still
        come)"""
        return (self.of_peer(p), self.due(p.hid)) if p.games is None else (p.games, False)

    def none_shared(self, p):
        """We know both lists and no game is in both; another disc of a game counts as that game."""
        _, ours, plain = self.L.games_source()
        if plain or not ours or p.games is None or self._menu_says(p.hid, X_NO_CARD):
            return False
        theirs = list(p.games.items()) + ([(p.game, p.title)] if p.game else [])
        ours, theirs = ({x for g, t in games for x in (g, ROOM_GAME_IDS.get(g, (t or "").upper()))} for games in (ours, theirs))
        return not ours & theirs

    def missing(self, hid):
        """Its Saturn is on a menu and we have no game list from it."""
        if hid == self.L.hid:
            return not self.L.local["game"] and self.L.games_source()[2]
        p = self.L.peers.get(hid)
        return p is not None and not p.game and p.games is None

    def note(self, now):
        here = {p.hid: p.lflags & L_PRESENT for p in self.L.peers.values()}
        here[self.L.hid] = self.L.presence.here
        self.listless = {h: self.listless.get(h, now) for h in here
                         if (here[h] or h in self.listless) and self.missing(h)}

    def menu_flags(self):
        return ((X_SENDS_LIST if self.L.menu_ver >= STATUS_SATURN_VERSION else 0) |
                (X_NO_CARD if self.L.card_unread else 0))

    def _menu_says(self, hid, flag):
        p = self.L.peers.get(hid)
        return bool((self.menu_flags() if hid == self.L.hid else p.xflags if p is not None else 0) & flag)

    def sends_list(self, hid):
        """Its list comes even when it is empty: from a version 6 menu, or its helper's own folder."""
        p = self.L.peers.get(hid)
        return self._menu_says(hid, X_SENDS_LIST) or (p is not None and not p.lflags & L_PLAIN)

    def due(self, hid):
        """Its list may still come: what it lacks is not known."""
        return (self.missing(hid) and not self._menu_says(hid, X_NO_CARD) and
                self.L.clock() - self.listless.get(hid, self.L.clock()) < LIST_WAIT_S)

    def end_wait(self, hid):
        """A start does not wait for hid's list, unless one is sure to come."""
        if self.due(hid) and not self.sends_list(hid):
            self.listless[hid] = self.L.clock() - LIST_WAIT_S

    def no_games(self, hid):
        """Why that player is not counted (OUT_*): no games to load and no disc in; 0 when it is, or its list is due."""
        if self.missing(hid):
            if self._menu_says(hid, X_NO_CARD):
                return OUT_CARD
            return 0 if self.due(hid) else OUT_UNREAD if self.sends_list(hid) else OUT_NONE
        if hid == self.L.hid:
            return 0 if self.L.local["game"] or self.L.games_source()[1] else OUT_NONE
        p = self.L.peers.get(hid)
        return OUT_NONE if p is not None and not p.game and not p.games else 0

    def out_why(self, hid):
        """no_games, or OUT_UNREAD while its list is due."""
        return self.no_games(hid) or (OUT_UNREAD if self.due(hid) else 0)

    def on_question(self, p, body):
        if self.L.clock() - p.games_answered < GAMES_ANSWER_S:
            return
        gen, games, plain = self.L.games_source()
        if plain:
            return                      # no list now: not an empty one
        p.games_answered = self.L.clock()
        for start in range(0, max(1, len(games)), GAMES_ROWS):
            part = games[start:start + GAMES_ROWS]
            rows = b"".join(struct.pack(">I", g) + _pack_str(t, TITLE_MAX) for g, t in part)
            self.L._send(D_GAMES, struct.pack(">BHHB", gen & 0xFF, len(games), start, len(part)) + rows, p)

    def on_games(self, p, body):
        if len(body) < 6:
            return
        gen, total, start, n = struct.unpack(">BHHB", body[:6])
        off, part = 6, []
        for _ in range(n):
            if off + 5 > len(body):
                return
            g = struct.unpack(">I", body[off:off + 4])[0]
            t, off = _lenstr(body, off + 4, TITLE_MAX)
            if t is None:
                return
            part.append((g, _shown(t)))
        if p.games_part.get("gen") != gen:
            p.games_part = {"gen": gen}
        p.games_part[start] = part
        got = sum(len(v) for k, v in p.games_part.items() if k != "gen")
        if got >= total:
            p.games = {g: t for k, v in p.games_part.items() if k != "gen" for g, t in v}
            p.games_have, p.games_part = gen, {}
            log.info("%s: %d game%s in its online folder", p.label(), len(p.games), "" if len(p.games) == 1 else "s")


