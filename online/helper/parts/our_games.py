class OurGames:
    """The games our own Saturn can load: the list its menu sent (MY_GAMES), else what is in this computer's online
    folders; and that list as the menu and the page show it, in a room and with a partner."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.from_saturn = None  # type: dict[int, str]  # from MY_GAMES: used instead of the online folders
        self.part = {}
        self.file_pairs = {}            # match id -> GameShelf.disc_now when that game was last picked
        self.list_key, self.list_gen = None, random.randrange(256)
        self.list_gens = Generations()

    def forget(self):
        """Our Saturn has no list of its own any more: the online folders' again."""
        self.from_saturn, self.part = None, {}

    def new_program(self):
        """HELLO: a page of the list from another call is no part of this one's."""
        self.part = {}

    def mine(self):
        """([(id, title)], plain): the client's MY_GAMES list when it sent one, else the online folders'."""
        if self.links and self.links.card_unread:
            return [], True
        if self.from_saturn is not None:
            return sorted(self.from_saturn.items(), key=lambda kv: (kv[1], kv[0])), False
        return self.helper.shelf.listing(), self.helper.shelf.plain()

    def source(self):
        listing, plain = self.mine()
        key = (self.from_saturn is not None, plain, tuple(listing))
        if key != self.list_key:
            self.list_key, self.list_gen = key, (self.list_gen + 1) & 0xFF
        return self.list_gen, listing, plain

    def file_ids(self, game, fresh=False):
        """The pair of the disc file here that our Saturn would play game from, for a listed game; None: it loads its
        own."""
        if not ROOM_PROGRAMS.get(game) or self.from_saturn is not None or self.helper.saturn_caps & CAP_LOADS_DISCS:
            return None
        if fresh or self.file_pairs.get(game) is None:
            self.file_pairs[game] = self.helper.shelf.disc_now(game)
        return self.file_pairs[game]

    def busy(self):
        return self.from_saturn is None and self.helper.shelf.busy

    def _ours(self):
        """{id: title}: our list; with none, the disc in our Saturn."""
        listing, plain = self.mine()
        return dict(listing) if not plain else {self.helper.game: self.helper.title} if self.helper.game else {}

    def room_rows(self):
        """GAMES rows in our room: every game we or a member list, 01 we have it, 02 another member has it, 04 every
        member has it; ours first, then the rest."""
        R = self.links.rooms
        r = R.room()
        titles = self._ours()
        counted = R.who_plays.counted(r)
        for h in r.members:
            p = self.links.peers.get(h)
            if p is not None and p.games:
                for g, t in p.games.items():
                    titles.setdefault(g, t)
        rows = []
        for g, t in titles.items():
            fl = GAME_HERE if R.who_plays.has_game(self.links.hid, g) else 0
            fl |= GAME_THEIRS if any(h != self.links.hid and R.who_plays.has_game(h, g) for h in r.members) else 0
            fl |= GAME_PLAYABLE if all(R.who_plays.has_game(h, g) for h in counted) else 0
            rows.append((g, fl, t))
        rows.sort(key=lambda x: (not x[1] & GAME_HERE, not x[1] & GAME_PLAYABLE, x[2], x[0]))
        return rows

    def pick_list(self):
        """(rows, gen) for GAMES to a lobby Saturn: in a room, the room's (room_rows); with a partner, the pair's list,
        playable first."""
        if self.links and self.links.rooms.room() is not None:
            rows = self.room_rows()
            return rows, self.list_gens("pick", (0x100, rows))
        p = self.links.partner.peer() if self.links else None
        if p is None:
            rows = [(gid, GAME_HERE | GAME_PLAYABLE, t) for gid, t in self.mine()[0]]
        else:
            rows = pick_rows(self._ours(), self.links.lists.of_peer(p))
        return rows, self.list_gens("pick", (p.idx if p else 0, rows))

    def of_player(self, idx):
        """(rows, gen, busy) for GAMES with a player's number: that player's games, those we have too first."""
        p = self.links._peer_by_idx(idx)
        theirs, busy = self.links.lists.of_card(p) if p else ({}, False)
        rows = [row for row in pick_rows(self._ours(), theirs) if row[1] & GAME_THEIRS]
        return rows, self.list_gens("player", (idx, rows)), busy

    def on_my_games(self, call, seq, body):
        if call.get("was_reset") and len(body) >= 5:    # its one game: the card's list stays for the menu
            return encode(T_OK, seq, bytes([0, min(body[3] + body[4], 255)]))
        if len(body) < 5:
            return self.helper.error(seq, E_BAD_BODY)
        gen, flags, total, start, n = body[:5]
        if flags & (MYG_UNREAD | MYG_CLEAR) and self.links:
            self.links.card_unread = bool(flags & MYG_UNREAD)
        if flags & MYG_UNREAD:
            log.info("MY_GAMES: the Saturn's card did not answer")
            self.forget()
            return self.helper.ok(seq)
        if flags & MYG_CLEAR:
            if self.from_saturn is not None:
                log.info("MY_GAMES: cleared; the online folders' list again")
            self.forget()
            return self.helper.ok(seq)
        off, part = 5, []
        for _ in range(n):
            if off + 5 > len(body):
                return self.helper.error(seq, E_BAD_BODY)
            gid = struct.unpack(">I", body[off:off + 4])[0]
            t, off = _lenstr(body, off + 4, TITLE_MAX)
            if t is None:
                return self.helper.error(seq, E_BAD_BODY)
            part.append((gid, _ascii(t).upper()))
        if start + n > total:
            return self.helper.error(seq, E_BAD_BODY)
        if self.part.get("gen") != gen:
            self.part = {"gen": gen}
        self.part[start] = part
        got = sum(len(v) for k, v in self.part.items() if k != "gen")
        if got >= total:
            self.from_saturn = {g: t for k, v in self.part.items() if k != "gen" for g, t in v if g}
            self.part = {}
            if self.links:
                self.links.card_unread = False
            log.info("MY_GAMES: %d game%s from the Saturn%s", len(self.from_saturn),
                     "" if len(self.from_saturn) == 1 else "s",
                     "".join("\n  %08X %s" % kv for kv in sorted(self.from_saturn.items())))
        return encode(T_OK, seq, bytes([0, min(got, 255)]))


