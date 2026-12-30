class Rooms:
    """The rooms this helper knows, and the one its player is in. Every action is this helper's player's: the
    Saturn's ROOM_DO and (later) the browser companion call the same methods. Methods return (error, arg)."""

    def __init__(self, links):
        self.L = links
        self.rooms = {}                 # rid -> Room
        self.mine = None                # rid of our room
        self.handles, self.next_handle = {}, 1
        self.done = {}                  # rid -> the start stamp we acted on
        self.declined = set()           # rids whose invite we declined (until the host invites again)
        self.no_games_told = None       # (room, its game, why) when our player was last told why it sits out
        self.note = (0, 0.0)            # (code, until): the last refusal a host sent us
        self.news = (0, "", 0.0, "")    # (seq, text, until, short): what just happened in our room, for our player
        self.gate_told = None           # (room, game, why) our player was last told keeps it from a seat
        self.need = None                # (text, seq): the "needs 2 players" line as it last appeared
        self.refusal = ""               # why the last E_OLD_HELPER, E_NOT_LINKED, E_NOT_READY or E_TOO_MANY was answered
        self.news_held = False          # our Saturn is going back to its menu: news waits for the menu's ROOM?
        self.mate = None                # the other seat of a relay game this room started
        self.cur = None                 # (rid, stamp, game, sid): the start we are in, until it ends here
        self.switching = None           # (rid, game): we host it and every console is leaving its game for this one
        self.next_send = 0.0
        self.asked = None               # [rid, seat, when, seen in the host's copy]: our seat request
        self.joining = None             # (rid, until): the room we asked to join or just joined; no other may take us
        self.req_to = {}                # helper id -> until when its D_ROOM_NO answers a request of ours
        self.kept = (False, 0.0)        # (the state file says we are in a room, when it last said so)
        self.gen = Generations()
        self.on_start = lambda game: None
        self.on_unstart = lambda game: None
        self.title_of = lambda game: ""

    # -- reading --

    def room(self):
        return self.rooms.get(self.mine) if self.mine is not None else None

    def hosting(self):
        r = self.room()
        return r is not None and r.host == self.L.hid

    def name_of(self, hid, r=None):
        if hid == self.L.hid:
            return self.L.local["name"]
        p = self.L.peers.get(hid)
        if p is not None and p.name:
            return self.L.view.shown_name(p)
        return (r.names.get(hid, "") if r else "") or "PLAYER"

    def _linked(self, hid):
        if hid == self.L.hid:
            return True
        p = self.L.peers.get(hid)
        return p is not None and p.state == "linked" and p.sess is not None and not p.lflags & L_LEFT

    def has_game(self, hid, game):
        """That player's Saturn can load game: it is in its list or, with none, the disc it announced."""
        if hid == self.L.hid:
            _, listing, plain = self.L.games_source()
            return any(g == game for g, _ in listing) if not plain else bool(game) and game == self.L.local["game"]
        p = self.L.peers.get(hid)
        if p is None or self._small(hid, game):
            return False
        if ROOM_ID_PAD.get(game) == 4 and not p.xflags & X_PADW4:
            return False                # an older helper cannot play its pads: as if it had not the disc
        return game in self.L.lists.of_peer(p)

    def _small(self, hid, game):
        """That player's helper says it has no memory for game, its room's."""
        p = self.L.peers.get(hid)
        return bool(game) and p is not None and p.small_for == game

    def counted(self, r):
        """The members whose games a pick must be in: everyone known to have any online game, watchers too."""
        return [h for h in r.members if not self.L.lists.no_games(h)]

    def _note_gate(self, r):
        """Host, between games: who may not sit for its disc is said, to our player with what to do about it, and a
        countdown that loses a player stops: the host decides. True when something was said."""
        if r.playing:
            return False
        me, V = self.L.hid, self.L.versions
        gates = {h: why for h, why in ((h, V.gate(r, h)) for h in r.members) if why > 0}
        new = [h for h, why in gates.items() if r.gated.get(h) != why]
        r.gated = gates
        if not new:
            return False
        if me in gates:
            gates = {me: gates[me]}     # nobody can sit: only what keeps the host is said (our own words come from tick)
        else:
            self._tell(*V.line(r, gates, True))
        if me not in gates or me in new:
            self._say(r, V.line(r, gates, False)[1], me_too=False)
        if r.count_end is not None and any(self._in_game_seat(r, h) for h in new):
            r.count_end = None
            log.info("room %08X: the countdown stops: the host decides", r.rid)
        return True

    def _cannot_sit(self, r, hid, seat):
        """Host: (member, why) of whom a move to seat would put in a seat of the game that its disc does not allow."""
        used = self.used(r) if r.game else 0
        there, old = r.seats[seat], r.seat_of(hid)
        for h, to, was in ((hid, seat, old), (there[0] if there else None, old, seat)):
            if h is not None and to is not None and to < used <= (used if was is None else was):
                why = self.L.versions.gate(r, h)
                if why:
                    return h, why
        return None

    def _refuse_seat(self, r, who):
        h, why = who
        V = self.L.versions
        if h == self.L.hid:
            self._tell(*V.own_line(r, why))
        else:
            self._tell(*V.line(r, {h: why}, True))
            self._say(r, V.line(r, {h: why}, False)[1], me_too=False)
        self._changed(r, "no seat for %s: %s" % (self.name_of(h, r), V.line(r, {h: why}, False)[0]))
        return E_DISC

    def _sit_out(self, r):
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
            self._tell(*self._who_lacks(r, others, r.title, r.game))
        out |= gated | {h for h, why in gates.items() if why == G_WAIT and not self._in_game_seat(r, h)}
        out |= {h for h in r.sat_out if h in r.members and self.L.lists.due(h)}      # its card answers now: once it is read
        back, r.sat_out = r.sat_out - out, out
        for h in back & r.benched:
            r.benched.discard(h)
            r.mflags[h] = r.mflags.get(h, 0) & ~M_DETACHED
        return bool(self._seat_owners(r) if moved or back else ()) or bool(moved)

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

    def _who_lacks(self, r, hids, title, game):
        """(why each of hids cannot play game, by name; the same in NEWS_MAX)"""
        by = {}
        for h in hids:
            why = self.L.lists.out_why(h) or (OUT_SMALL if self._small(h, game) else 0)
            by.setdefault(why, []).append(self.name_of(h, r))
        said = [self._no_game(by[why], title) if not why else self._no_game(by[why], title, NO_MEMORY) if why == OUT_SMALL else
                self._out_line(by[why], why) for why in sorted(by)]
        short = "; ".join(s for _, s in said)
        return "; ".join(l for l, _ in said), short if len(short) <= NEWS_MAX else "%d players can't play" % len(hids)

    def _why_me(self):
        """What our own player reads when it is not counted."""
        why = self.L.lists.out_why(self.L.hid)
        return NO_GAMES_HERE if why == OUT_NONE and not self.L.menu_ver else OUT_ME.get(why, "")

    def lacking(self, r, game, title, hids=None):
        """(how many of those who count for a pick, or of hids, cannot load game; the line that names them; it for a
        Saturn)"""
        lack = [h for h in (self.counted(r) if hids is None else hids) if not self.has_game(h, game)]
        sure = [h for h in lack if not self.L.lists.due(h)]
        return (len(lack),) + self._who_lacks(r, sure or lack, title, game)

    def lackers(self, game):
        """The peer idx of each member of our room known to lack game; none for one whose list or card is not read."""
        r = self.room()
        lack = [h for h in self.counted(r) if not self.has_game(h, game) and not self.L.lists.due(h)] if r else []
        return [x for x in map(self._idx, lack) if x is not None][:ROOM_MEMBERS]

    def _start_lacking(self, r, count):
        """lacking() of those a start of the room's game puts on its pads. count: a countdown comes first, whose end
        looks again at a list still on its way."""
        return self.lacking(r, r.game, r.title or "the game",
                            [s[0] for s in r.seats[:self.used(r)] if s and self._can_play(s[0]) and
                             not self.L.lists.no_games(s[0]) and not (count and self.L.lists.due(s[0]))])

    def rooms_client(self, hid):
        if hid == self.L.hid:
            return self.L.rooms_client
        p = self.L.peers.get(hid)
        return p is not None and p.ver >= ROOMS_HELPER_VERSION and bool(p.lflags & L_ROOMS)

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

    def _forget(self, rid):
        """The room is gone from our list: its handle and the start we acted on go with it."""
        self.rooms.pop(rid, None)
        self.handles.pop(rid, None)
        self.done.pop(rid, None)

    def _cap(self, hid, rid):
        """Before rid becomes hid's room here: hid's rooms heard longest ago go, down to ROOMS_PER_HOST with it."""
        keep = (rid, self.mine, self.joining[0] if self.joining else None)
        theirs = sorted((r for r in self.rooms.values() if r.host == hid and r.rid not in keep), key=lambda r: r.heard)
        for r in theirs[:max(0, len(theirs) - (ROOMS_PER_HOST - 1))]:
            self._forget(r.rid)

    def by_handle(self, h):
        return next((rid for rid, x in self.handles.items() if x == h and rid in self.rooms), None)

    def listed(self):
        """Rooms to show: ours first, then the ones that invited us, then by host name."""
        rs = [r for r in self.rooms.values() if not r.closed]
        return sorted(rs, key=lambda r: (r.rid != self.mine, not self.invited(r), self.name_of(r.host, r), r.rid))

    def invited(self, r):
        return not self.L.out_of_lobby() and self.L.hid in r.invites and r.rid not in self.declined and r.rid != self.mine

    def in_room(self, hid):
        return self.room_of(hid) is not None

    def next_host(self, r):
        """Who takes the room if its host leaves: the first member after it in join order that is still linked, one
        whose Saturn is reconnecting only when nobody else is. One passed over HOST_TRIES times is not in the room."""
        linked = [h for h in r.members if h != r.host and self._linked(h) and r.passed.get(h, 0) < HOST_TRIES]
        return next((h for h in linked if not self.reconnecting(h)), linked[0] if linked else None)

    def _can_play(self, h):
        """Linked and its Saturn not reconnecting: a start includes it (a reconnecting member keeps its seat)."""
        return self._linked(h) and not self.reconnecting(h)

    def room_of(self, hid):
        return next((r for r in self.rooms.values() if not r.closed and hid in r.members), None)

    # -- the host's side --

    def _nseats(self, r):
        return ROOM_SEATS_MAX

    def used(self, r):
        return min(len(r.seats), game_seats(r.title, r.game)[0]) if r.game else len(r.seats)

    def game_places(self, r):
        """(the seats r's game uses, how many are taken), or (0, 0): no game, or a game of another host's not known here."""
        if not r.game or (r.host != self.L.hid and not seats_known(r.title, r.game)):
            return 0, 0
        used = self.used(r)
        return used, sum(1 for s in r.seats[:used] if s)

    def _fill(self, r):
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
                owner = not r.game or ((self.has_game(h, r.game) or self.L.lists.due(h)) and
                                       self.L.versions.gate(r, h) == 0)
                r.seats[(plays or out)[0] if owner else (out or plays)[0]] = (h, 0)

    def _seat_owners(self, r):
        """Members with the game who sit out, into the game's seats that are open or held by a member without it,
        when there are enough of those for all of them. Returns the moves as (helper id, seat)."""
        if not r.game:
            return []
        used = self.used(r)
        has = lambda h: self.has_game(h, r.game)
        gate = lambda h: self.L.versions.gate(r, h)
        out = [h for h in r.members if has(h) and not r.detached(h) and (r.seat_of(h) is None or r.seat_of(h) >= used) and
               gate(h) == 0]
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

    def _tell(self, text, short=None):
        """News for our own player: text on the page, short (if given) on the Saturn's room screen."""
        seq = self.news[0] % 255 + 1
        self.news = (seq, text, float("inf") if self.news_held else self.L.clock() + NEWS_S, short or text)
        log.info("news: %s", text)

    def _say(self, r, text, me_too=True):
        """Host: news for everyone in the room (sent with it)."""
        r.news = (r.news[0] % 255 + 1, text[:NEWS_MAX])
        if me_too:
            self._tell(text)

    def game_news(self, text, short):
        """News from our game: to the whole room when we host it (short, as the wire carries), else to our player."""
        r = self.room()
        if r is not None and r.host == self.L.hid:
            self._say(r, short, me_too=False)
            self._changed(r)
        self._tell(text, short)

    def _needs(self):
        """(text, short) while our player waits alone for others in a room with a game picked, or somebody's disc keeps
        them from a seat; else None."""
        r = self.room()
        if r is None or not r.game or r.playing or r.phase != PH_IDLE or r.count_end or self.L.lists.no_games(self.L.hid):
            return None
        why = self.L.versions.gate(r, self.L.hid)
        if why > 0:
            return self.L.versions.own_line(r, why)
        if r.host == self.L.hid and r.gated:
            return self.L.versions.line(r, r.gated, True)
        if sum(1 for h in self.counted(r) if not r.detached(h)) >= MIN_PLAYERS:
            return None
        text = "%s needs %d players" % (r.title, MIN_PLAYERS)
        return text, text if len(text) <= NEWS_MAX else "Needs %d players" % MIN_PLAYERS

    def news_now(self, short=False):
        seq, text, until, brief = self.news
        if seq and self.L.clock() < until:
            return seq, brief if short else text
        need = self._needs()
        if need is None:
            self.need = None
            return 0, ""
        if self.need is None or self.need[0] != need or self.need[1] != seq:
            seq = self.news[0] % 255 + 1        # one sequence per appearance, from the same counter as the news
            self.news, self.need = (seq, "", 0.0, ""), (need, seq)
        return seq, need[1 if short else 0]

    def hold_news(self):
        """Our Saturn goes back to its menu: what just happened waits for the menu's first ROOM?, then NEWS_S more."""
        seq, text, until, brief = self.news
        self.news_held = True
        if seq and self.L.clock() < until:
            self.news = (seq, text, float("inf"), brief)

    def _flags(self, r):
        now = self.L.clock()
        r.line = [h for h in r.line if h in r.members and not self._in_game_seat(r, h)]
        for h in r.members:
            f = r.mflags.get(h, 0) & M_DETACHED
            p = self.L.peers.get(h)
            f |= M_HOST if h == r.host else 0
            f |= M_NO_GAME if r.game and not self.has_game(h, r.game) and not self.L.lists.due(h) else 0
            f |= M_WANTS if h in r.requests else 0
            f |= M_OLD if not self.rooms_client(h) else 0
            f |= M_LOST if h != self.L.hid and (p is None or p.state != "linked") else 0
            if r.phase in (PH_LOADING, PH_WAITING) and r.start and h in self._included(r.start):
                f |= M_LOADED if self._ready(h, r.start, r.start_t) and not self._silent(h, r) else M_LOADING
            r.mflags[h] = f
            r.names[h] = self.name_of(h, r)
            r.pads.setdefault(h, 1)

    @staticmethod
    def _included(st):
        return [h for h in st["plays"] if h] + list(st["watchers"])

    def _ready(self, h, st, since=None):
        """That console is in the start's game's switchboard (or already in the session). since: when the start was."""
        L = self.L
        if h == L.hid:
            if L.ls is not None and L.ls.sid == st["sid"]:
                return True
            return L.presence.here and L.local["where"] == W_SWITCHBOARD and L.local["game"] == st["game"]
        p = L.peers.get(h)
        if p is None or p.state != "linked" or p.sess is None or p.game != st["game"]:
            return False
        # playing counts only when it went in after this start: else it is still in the last game
        return p.where == W_SWITCHBOARD or (p.where == W_PLAYING and None not in (p.play_t, since) and
                                            p.play_t >= since)

    def _still_loading(self, h):
        """That console's helper says it is loading a disc (its Saturn said LOADING and has not said HELLO)."""
        if h == self.L.hid:
            return bool(self.L.presence.loading)
        p = self.L.peers.get(h)
        return p is not None and p.state == "linked" and bool(p.lflags & L_LOADING)

    def _hung_up(self, h):
        """That console cannot be on its way: its helper is not linked, or its Saturn is off the line and loads no disc."""
        if self._still_loading(h):
            return False
        if h == self.L.hid:
            return self.L.presence.where() == W_AWAY
        p = self.L.peers.get(h)
        return p is None or p.state != "linked" or p.where == W_AWAY or self.reconnecting(h)

    def _save_time(self, r, now, silent=()):
        """Host: the question waits for the shared save too, once a start, and the room hears why past START_LOAD_S.
        A room's host that is not the lockstep host is in no session: the size never reaches it."""
        st, L = r.start, self.L
        if st["kind"] != K_LOCKSTEP or st["lshost"] != L.hid or L.local["game"] != st["game"]:
            return
        if L.save_total and not st["save_s"]:
            st["save_s"] = 2 * L.save_total / START_SAVE_BPS
            r.deadline += st["save_s"]
            self._changed(r, "the shared save is %d bytes: the host is asked %.0f s later" % (L.save_total,
                                                                                              st["save_s"]))
        moving = not silent and (L.save_due or (L.ls is not None and L.ls.sid == st["sid"]))   # a disc's line wins
        if st["ask_t"] <= now < r.deadline and moving and not st["save_said"] and not self.news_now()[0]:
            st["save_said"] = True
            self._say(r, "Sending %s's save" % self.name_of(L.hid, r))
            self._changed(r)

    def _silent(self, h, r):
        """On the disc of a listed game, or in the game, and that disc has not said which it is."""
        V, game = self.L.versions, r.start["game"]
        return bool(V.rows(game)) and self._ready(h, r.start, r.start_t) and V.sent(h, game) is None

    def _mute(self, r, now, silent):
        """Host: those of silent it asks about. They have been on the disc PICK_WAIT_S, or the question is due anyway; a
        save's time is not for them."""
        seen = r.start["silent"] = {h: r.start["silent"].get(h, now) for h in silent}
        return [h for h in silent if now >= r.deadline or (now >= r.start["ask_t"] and now - seen[h] >= PICK_WAIT_S)]

    def missing(self, r):
        st = r.start
        return [h for h in self._included(st) if not self._ready(h, st, r.start_t) or
                self._silent(h, r)] if st else []

    def _drop(self, r, hids):
        """Host: they leave the start that is loading; their helpers take their consoles back to the room."""
        st = r.start
        st["plays"] = [h if h not in hids else None for h in st["plays"]]
        st["watchers"] = [h for h in st["watchers"] if h not in hids]
        self._sync_ls(st)
        if self.L.hid in hids:
            self._unstart("our disc is not the others'", back=True)

    def _check_discs(self, r):
        """Host, a listed game's discs loading: what each console's disc sent, against its report and the others'. A
        player's that differs ends the start, a watcher's leaves it. True when either happened."""
        st, V, game = r.start, self.L.versions, r.start["game"]
        if not V.rows(game):
            return False
        first = [r.host, st["lshost"]]
        sent = [(h, V.sent(h, game)) for h in sorted(self._included(st), key=lambda h: h not in first) if
                self._ready(h, st, r.start_t)]
        sent = [(h, pair) for h, pair in sent if pair]
        odd = [h for h, pair in sent if pair != sent[0][1] or V.claims.get(h) not in (None, pair)]
        if not odd:
            return False
        for h, pair in sent:
            if V.claims.get(h) not in (None, pair):
                V.wrong[(h, game)] = V.claims[h]
            V.loaded[(h, game)] = pair
        log.warning("room %08X start %d %08X %s: NOT THE SAME DISC: %s", r.rid, st["stamp"], game, r.title, ", ".join(
            "%s disc %08X build %08X%s" % ((self.name_of(h, r),) + pair + (
                " (reported as disc %08X build %08X)" % V.claims[h] if V.claims.get(h) not in (None, pair) else "",))
            for h, pair in sent))
        ls = self.L.ls
        if set(odd) <= set(st["watchers"]) - {st["lshost"]} or (ls is not None and ls.sid == st["sid"]):
            self._drop(r, odd)
            self._say_gates(r, odd)
        else:
            self._cancel(r, "the discs are not the same", send=False)
            if not self._note_gate(r):
                self._say_gates(r, odd)
        return True

    def _say_gates(self, r, hids):
        """Host: why these are not in the start, to our player and the room."""
        V = self.L.versions
        gates = {h: V.gate(r, h) or G_OTHER for h in hids}
        self._say(r, V.line(r, gates, False)[1], me_too=False)
        self._tell(*V.line(r, gates, True))

    def _drop_silent(self, r, hids):
        gates = {h: G_SILENT for h in hids}
        self._drop(r, hids)
        self._say(r, self.L.versions.line(r, gates, False)[1])

    def _live(self, r):
        """The room's game runs: its lockstep host's Saturn is in the session; a relay game: either seat plays it."""
        st, L = r.start, self.L
        if st is None:
            return False
        if st["kind"] != K_LOCKSTEP:
            for h in [x for x in st["plays"] if x]:
                if h == L.hid:
                    if L.relay.patch is not None and L.relay.patch.active and L.relay.patch.game == st["game"]:
                        return True
                    continue
                p = L.peers.get(h)
                if p is not None and p.state == "linked" and p.where == W_PLAYING and p.game == st["game"]:
                    return True
            return False
        h = st["lshost"]
        if h == L.hid:
            return bool(L.ls is not None and L.ls.sid == st["sid"] and L.ls.active)
        p = L.peers.get(h)
        return p is not None and p.state == "linked" and p.where == W_PLAYING and p.game == st["game"]

    def _set_phase(self, r, phase, why):
        over = r.phase == PH_PLAYING and phase == PH_IDLE
        r.phase, r.playing = phase, phase != PH_IDLE
        if phase == PH_IDLE:
            r.deadline = r.expires = None
        log.info("room %08X: %s", r.rid, why)
        if over and r.line:
            self._rotate(r)
        return True

    def reconnecting(self, hid):
        """That member's Saturn dropped its call unexpectedly and its helper holds its seat for it to call back."""
        if hid == self.L.hid:
            return self.L.presence.away_said()
        p = self.L.peers.get(hid)
        return p is not None and p.state == "linked" and bool(p.xflags & X_RECONNECTING)

    def _say_away(self, r):
        """Host: the room hears who is reconnecting and who is back. True when it was told something."""
        away = {h for h in r.members if self.reconnecting(h)}
        gone = [h for h in r.members if h in away and h not in r.away]
        back = [h for h in r.members if h in r.away and h not in away]
        r.away = away
        if not gone and not back:
            return False
        def line(named):
            parts = []
            for hs, verb in ((back, "back"), (gone, "reconnecting...")):
                names = [self.name_of(h, r) for h in hs]
                if len(names) == 1:
                    parts.append("%s is %s" % (names[0], verb))
                elif names:
                    who = ", ".join(names[:-1]) + " and " + names[-1] if named else "%d players" % len(names)
                    parts.append("%s are %s" % (who, verb))
            return ", ".join(parts)
        text = line(True)               # one news slot: every member that changed this tick is in the one line
        text = text if len(text) <= NEWS_MAX else line(False)
        self._say(r, text, me_too=any(h != self.L.hid for h in gone + back))
        return True

    def _in_game_seat(self, r, h):
        s = r.seat_of(h)
        return s is not None and s < self.used(r)

    def _rotate(self, r):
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
                not r.game or (self.has_game(h, r.game) and self.L.versions.gate(r, h) == 0))), None)
            if h is None:
                break
            if r.seats[i] is None:
                r.line.remove(h)
                self._move(r, h, i)
        self._fill(r)
        log.info("room %08X: next game %s; waiting: %s", r.rid, ", ".join(
            "P%d %s" % (i + 1, self.name_of(s[0], r)) for i, s in enumerate(r.seats[:used]) if s),
            ", ".join(self.name_of(h, r) for h in r.line) or "nobody")

    def _wait(self, r, hid, yes):
        """Host: hid joins (yes) or leaves the wait line; a member in a game seat cannot wait."""
        if yes == (hid in r.line):
            return 0
        if yes:
            if self._in_game_seat(r, hid):
                return E_SEAT
            r.line.append(hid)
        else:
            r.line.remove(hid)
        self._changed(r, "%s %s" % (self.name_of(hid, r), "waits to play" if yes else "stops waiting"))
        return 0

    def _step(self, r, now):
        """Host: the start's phase from where its consoles are. True when it changed."""
        st = r.start
        if r.phase in (PH_LOADING, PH_WAITING):
            if st is None:
                return self._set_phase(r, PH_IDLE, "no start")
            if self._live(r):
                return self._set_phase(r, PH_PLAYING, "playing %s" % r.title)
            if r.expires is not None and now >= r.expires:
                self._say(r, "The start was cancelled: not everyone loaded")
                self._cancel(r, "not everyone loaded in %.0f s" % START_EXPIRE_S, send=False)
                return True
            if self._check_discs(r):
                self._changed(r)
                return False
            missing = self.missing(r)
            asks = r.phase == PH_LOADING and not st.get("go") and r.deadline is not None
            mute = []
            if asks:
                silent = [h for h in missing if self._silent(h, r)]
                self._save_time(r, now, silent)
                mute = self._mute(r, now, silent)
                out = [h for h in mute if h in st["watchers"] and h != st["lshost"]]
                if out:
                    self._drop_silent(r, out)
                    self._changed(r, "watchers whose disc did not say which it is are left out")
                    return False
            if asks and missing and (now >= r.deadline or (now >= st["ask_t"] and (
                    mute or any(map(self._hung_up, missing))))):
                slow = [h for h in missing if self._still_loading(h)]
                if mute:
                    self._say(r, self.L.versions.line(r, {h: G_SILENT for h in mute}, False)[1])
                elif slow:
                    self._say(r, "%s still loading - seat held" % ", ".join(self.name_of(h, r) for h in slow))
                return self._set_phase(r, PH_WAITING, "not loaded after %.0f s: %s; the host decides" % (
                    now - r.start_t, ", ".join(self.name_of(h, r) for h in missing)))
        elif r.phase == PH_PLAYING:
            live = self._live(r) if st and st["kind"] == K_LOCKSTEP else (st is not None and self._still_playing(r))
            if live:
                r.over_since = None
                return False
            if r.over_since is None:
                r.over_since = now
            if now - r.over_since >= ROOM_OVER_S or (st and st["lshost"] == self.L.hid):
                self._set_phase(r, PH_IDLE, "its game is over")
                self._say(r, "The game is over - back to the room")
                if self.cur and self.cur[0] == r.rid:
                    self._unstart("the game is over")
                return True
        return False

    def _cancel(self, r, why, send=True):
        r.phase, r.playing, r.deadline, r.expires = PH_IDLE, False, None, None
        r.count_end = None
        if r.start:
            r.start["go"] = False
        if send:
            self._changed(r, "start cancelled: " + why)
        else:
            log.info("room %08X: start cancelled: %s", r.rid, why)
        if self.cur and self.cur[0] == r.rid:
            self._unstart("the start was cancelled: " + why, back=True)

    def on_session_end(self, sid, why, news=None):
        """Our lockstep session ended: in a room we host, that game is over (or its start is). news: nobody played it
        any more, as the room is told."""
        r = self.room()
        if r is None or r.host != self.L.hid or not r.start or r.start["sid"] != sid:
            return
        if r.phase == PH_PLAYING:
            self._set_phase(r, PH_IDLE, "its game is over (%s)" % why)
            if news:
                self._say(r, news)
            elif not (self.switching and self.switching[0] == r.rid):
                self._say(r, "%s ended the game - back to the room" % self.name_of(self.L.hid), me_too=False)
            self._changed(r)
            if self.cur and self.cur[0] == r.rid:
                self._unstart("the game is over")
        elif r.phase in (PH_LOADING, PH_WAITING):
            if news:
                self._say(r, "The start stopped: nobody to play")
            self._cancel(r, why)

    def _unstart(self, why, back=False):
        """Our part in the room's start ends: no pending START, session, pick or load is left to fire later. back: a console
        already on a listed game's disc returns to the room."""
        cur, self.cur = self.cur, None
        self.L.versions.claim = None
        if not cur:
            return
        rid, stamp, game, sid = cur
        L = self.L
        log.info("room %08X: start %d ends here: %s", rid, stamp, why)
        L.discs.end()
        if L.ls is not None:
            if L.ls.rcfg is not None and L.ls.rcfg["sid"] == sid:
                L.ls.rcfg = None
            if L.ls.sid == sid:
                L.ls.leaving.on_release(why)
        if L.relay.patch is not None and not L.relay.patch.active and L.relay.patch.game == game:
            L.relay.end(why)
        if L.partner.want == game:
            L.partner.want_done_t = max(L.partner.want_t, L.partner.want_done_t)
            L.partner.forget_pick()
            L.partner.update_ready()
            L._info_all()
        self.mate = None
        self.on_unstart(game)
        if back and L.versions.rows(game) and not L.rooms_client:   # a Lite disc's own screen is the room
            L.start_cancelled(game, why)

    def _sync_ls(self, st):
        """The lockstep session a start set up follows the start's changes (a member left, the host said go)."""
        ls = self.L.ls
        if st and ls is not None and ls.rcfg is not None and ls.rcfg["sid"] == st["sid"]:
            ls.rcfg.update(plays=list(st["plays"]), watchers=list(st["watchers"]), go=bool(st.get("go")))

    def _busy(self, r):
        return E_STARTING if r.phase in (PH_LOADING, PH_WAITING) else E_PLAYING if r.phase == PH_PLAYING else 0

    def _still_playing(self, r):
        st = r.start
        for h in [x for x in st["plays"] if x] + st["watchers"]:
            if h == self.L.hid:
                where, game = self.L.local["where"], self.L.local["game"]
                loading = self.L.presence.loading
            else:
                p = self.L.peers.get(h)
                if p is None or p.state != "linked":
                    continue
                where, game, loading = p.where, p.game, bool(p.lflags & L_LOADING)
            # a game disc's switchboard that is the lobby panel is back in the lobby, not in the game
            if where == W_PLAYING or loading or (where == W_SWITCHBOARD and game == st["game"] and
                                                 not self.rooms_client(h)):
                return True
        return False

    def _changed(self, r, why=None):
        if why:
            log.info("room %08X: %s", r.rid, why)
        self.L.chores_t = 0.0
        self._flags(r)
        r.ver += 1
        self._send_room(r)

    def _send_room(self, r, to=None):
        body = room_pack(r, self.L.clock())
        self.L.versions.send(self.L.clock(), to, again=True)    # first: a guest judges the room's game by it
        for p in ([to] if to else self.L.peers.values()):
            if p.state == "linked" and p.sess and p.ver >= ROOMS_HELPER_VERSION:
                self.L._send(D_ROOM, body, p)
        if to is None:
            self.next_send = self.L.clock() + ROOM_S

    def _add(self, r, hid, watch=False):
        if hid not in r.members:
            r.members.append(hid)
        r.names[hid] = self.name_of(hid, r)
        r.mflags[hid] = M_DETACHED if watch else 0
        r.pads[hid] = 1
        if hid in r.invites:
            r.invites.remove(hid)
        self._fill(r)

    def _remove(self, r, hid, why, news=None):
        if hid not in r.members:
            return
        gone = self.name_of(hid, r)
        r.members.remove(hid)
        if hid in r.ready:
            r.ready.remove(hid)
        r.seats = [s if not s or s[0] != hid else None for s in r.seats]
        r.requests.pop(hid, None)
        r.mflags.pop(hid, None)
        if r.start and r.phase in (PH_LOADING, PH_WAITING):
            if hid == r.host:
                self._cancel(r, "the host left", send=False)
            else:
                r.start["plays"] = [h if h != hid else None for h in r.start["plays"]]
                r.start["watchers"] = [h for h in r.start["watchers"] if h != hid]
                self._sync_ls(r.start)
        if hid == r.host:
            r.count_end = None          # the host's countdown goes with it: the new host starts again
            if r.members:
                r.host = self.next_host(r) or r.members[0]
                why += "; %s is the host now" % self.name_of(r.host, r)
                self._say(r, news or "%s left - %s is host now" % (gone, self.name_of(r.host, r)), me_too=False)
            else:
                r.closed = True
        else:
            self._say(r, news or "%s left the room" % gone)
        self._fill(r)
        self._changed(r, why)
        if r.closed:
            for _ in range(2):
                self._send_room(r)
            self._forget(r.rid)

    def _move(self, r, hid, seat):
        """Host: put hid in seat (swapping with whoever is there), or make it watch (seat None)."""
        old = r.seat_of(hid)
        r.benched.discard(hid)
        if seat is None:
            if old is not None:
                r.seats[old] = None
            r.mflags[hid] = r.mflags.get(hid, 0) | M_DETACHED
            self._fill(r)
            return
        there = r.seats[seat]
        r.seats[seat] = (hid, 0)
        r.mflags[hid] = r.mflags.get(hid, 0) & ~M_DETACHED
        if old is not None and old != seat:
            r.seats[old] = there
        elif there and there[0] != hid:
            r.mflags[there[0]] = r.mflags.get(there[0], 0) | M_DETACHED

    def _live_ports(self, r):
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
            ingame = set(self._included(st))
        return st, len(st["plays"]), off, ingame

    def _port_hids(self, r, n, off):
        return [r.seats[p][0] if p < len(r.seats) and r.seats[p] and p not in off else None for p in range(n)]

    def _move_live(self, r, hid, seat, live):
        """Host, while the room's lockstep game plays: the move (or swap, or watch) and the ports it changes, which
        every console's game takes at the same frame."""
        st, n, off, ingame = live
        if seat is not None and seat < n and seat in off:
            return E_PORT_OFF, 0
        saved = (list(r.seats), dict(r.mflags))
        before = self._port_hids(r, n, off)
        self._move(r, hid, seat)
        after = self._port_hids(r, n, off)
        if any(h is not None and h not in ingame and h != before[p] for p, h in enumerate(after)):
            r.seats, r.mflags = saved
            return E_NOT_IN_GAME, 0
        ls = self.L.ls
        if st["lshost"] == self.L.hid and ls is not None and ls.sid == st["sid"] and ls.relay is not None:
            for h in [h for h in after if h is not None and h not in before]:
                why = ls.live_seats.port_wait(h)
                if why:
                    r.seats, r.mflags = saved
                    self.refusal = "%s's game is %s: no port for it now." % (self.name_of(h, r), why)
                    self._say(r, "%s's game is %s" % (self.name_of(h, r), why))
                    self._changed(r)
                    return E_NOT_READY, 0
        r.requests.pop(hid, None)
        moves = []
        for h in set(x for x in before + after if x):
            a, b = (after.index(h) if h in after else None), (before.index(h) if h in before else None)
            if a != b:
                moves.append((n if a is None else a, "%s %s" % (self.name_of(h, r), "out" if a is None else "to P%d" % (a + 1))))
        if moves:
            self._send_ports(st, after)
            self._say(r, "Now: " + ", ".join(t for _, t in sorted(moves)))
        self._changed(r, "live: %s %s" % (self.name_of(hid, r), "to P%d" % (seat + 1) if seat is not None else "watches"))
        return 0, 0

    def _send_ports(self, st, hids):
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

    def _set_seats(self, r, n):
        if n < len(r.seats):
            r.seats = r.seats[:n]
        else:
            r.seats += [None] * (n - len(r.seats))
        self._fill(r)

    def _on_req(self, p, body):
        if len(body) < 6:
            return
        rid, op, a = struct.unpack(">IBB", body[:6])
        r = self.rooms.get(rid)
        if r is None or r.host != self.L.hid or r.closed:
            if op != RQ_LEAVE:
                self._no(p, rid, op, E_NO_ROOM)
            return
        if op == RQ_ASK:
            if self.L.clock() - p.room_told >= LEAVE_AGAIN_S:
                p.room_told = self.L.clock()
                self._send_room(r, to=p)
            return
        if op in (RQ_JOIN, RQ_LEAVE):
            if p.room_ctr is not None and p.room_ctr[0] == rid and p.rx_ctr < p.room_ctr[1]:
                return                  # sent before the join or leave we already took: what its player did last stands
            p.room_ctr = (rid, p.rx_ctr)
        member = p.hid in r.members
        self.L.versions.on_pick(p, body[6:])
        if op == RQ_JOIN:
            if member:
                return
            if r.private and p.hid not in r.invites:
                return self._no(p, rid, op, E_PRIVATE)
            if r.phase in (PH_LOADING, PH_WAITING):
                return self._no(p, rid, op, self._busy(r))
            if len(r.members) >= game_members(r.title, r.game):
                return self._no(p, rid, op, E_FULL)
            invited = p.hid in r.invites
            self.L.versions.forget(p.hid)
            if len(body) == 6 and self.L.versions.rows(r.game):
                self.L.versions.no_answer(r, p.hid)     # an older helper
            # while the game runs: in as a watcher, not into that game; a seat or the line for the next one
            self._add(r, p.hid, watch=bool(a) or r.phase == PH_PLAYING)
            self._say(r, "%s %s" % (self.name_of(p.hid, r), "accepted the invite" if invited else "joined the room"))
            self._changed(r, "%s joined%s" % (p.label(), " (invited)" if invited else ""))
        elif op == RQ_DECLINE:
            if p.hid in r.invites:
                r.invites.remove(p.hid)
                self._tell("%s declined the invite" % self.name_of(p.hid, r))
                self._changed(r, "%s declined the invite" % p.label())
        elif not member:
            if op != RQ_LEAVE:
                self._no(p, rid, op, E_NO_ROOM)
        elif op == RQ_LEAVE:
            self._remove(r, p.hid, "%s left" % p.label())
        elif op in (RQ_WAIT, RQ_UNWAIT):
            err = self._wait(r, p.hid, op == RQ_WAIT)
            if err:
                self._no(p, rid, op, err)
        elif op in (RQ_READY, RQ_UNREADY):
            err = self._mark_ready(r, p.hid, op == RQ_READY)
            if err:
                self._no(p, rid, op, err)
        elif r.playing and op in (RQ_TAKE, RQ_DETACH):
            self._no(p, rid, op, self._busy(r))
        elif op == RQ_TAKE:
            if a >= len(r.seats) or (r.seats[a] and r.seats[a][0] != p.hid):
                return self._no(p, rid, op, E_SEAT)
            who = self._cannot_sit(r, p.hid, a)
            if who:
                return self._no(p, rid, op, self._refuse_seat(r, who))
            self._move(r, p.hid, a)
            r.requests.pop(p.hid, None)
            self._changed(r, "%s took P%d" % (p.label(), a + 1))
        elif op == RQ_DETACH:
            self._move(r, p.hid, None)
            self._changed(r, "%s watches" % p.label())
        elif op == RQ_REQUEST:
            if a == SEAT_NONE:
                r.requests.pop(p.hid, None)
            elif a < len(r.seats):
                r.requests[p.hid] = a
            else:
                return self._no(p, rid, op, E_SEAT)
            self._changed(r, "%s asks for %s" % (p.label(), "P%d" % (a + 1) if a != SEAT_NONE else "nothing"))

    def _no(self, p, rid, op, code):
        for _ in range(2):
            self.L._send(D_ROOM_NO, struct.pack(">IBB", rid, op, code), p)

    # -- a member's side --

    def _req(self, r, op, a=0):
        p = self.L.peers.get(r.host)
        if p is None or not p.sess:
            return E_NO_PEER
        body = struct.pack(">IBB", r.rid, op, a) + self.L.versions.trailer(r.game)
        for _ in range(3):
            self.L._send(D_ROOM_REQ, body, p)
        now = self.L.clock()
        self.req_to = {h: t for h, t in self.req_to.items() if t > now}
        self.req_to[p.hid] = now + ROOM_NOTE_S
        return 0

    def _on_room(self, p, body):
        now = self.L.clock()
        r = room_unpack(body, now)
        if r is None:
            return
        old = self.rooms.get(r.rid)
        me = self.L.hid
        if r.host == p.hid:
            self.L.versions.heard_room(p, r)
        if r.host != p.hid and (old is None or old.host != p.hid):
            return                      # only the host sends its room (or hands it on)
        if old is not None and p.hid != old.host and (r.ver <= old.ver or not self._follows(old, p.hid, now)):
            return
        if old is not None and r.host == old.host and r.ver < old.ver:
            old.heard = now             # an older copy that arrived late (a switch sends several at once)
            return
        if r.host != p.hid and not r.closed and not (r.host in r.members and r.host in old.members and
                                                     self._linked(r.host)):
            return                      # handed on only to a member we could hear it from
        if r.host == me and self.mine != r.rid:
            return
        if me in r.members and self.mine != r.rid and not self._asked_in(r.rid, now):
            self._not_in(r, p, old)
        if self.mine == r.rid and old is not None:
            if r.news[0] != old.news[0] and r.news[1]:
                self._tell(*self._to_us(r))
            elif r.host != old.host and r.host != me:
                self._tell("%s is gone - %s is the host now" % (self.name_of(old.host, old), self.name_of(r.host, r)))
        if r.ended and old is not None and old.ended != r.ended and self.cur and self.cur[:2] == (r.rid, r.ended):
            cur = self.cur          # the room may already carry the next start (a switch): end the one we are in
            self._end_here(dict(sid=cur[3], game=cur[2], kind=0, stamp=cur[1]), "the host ended the game")
        if old is not None and old.host == me and p.hid != me:
            log.info("room %08X: %s holds it now", r.rid, p.label())
        if r.closed:
            self._forget(r.rid)
            if self.mine == r.rid:
                self.mine = None
                self.note = (E_NO_ROOM, now + ROOM_NOTE_S)
                log.info("room %08X closed", r.rid)
            if self.cur and self.cur[0] == r.rid:
                self._unstart("the room closed")
            return
        r.away = {h for h in r.members if self.reconnecting(h)}    # a member made host does not say it again
        if old is not None:
            r.start_t = old.start_t if old.stamp == r.stamp else now
        elif r.start:
            r.start_t = now
        if old is None or old.host != r.host:
            self._cap(r.host, r.rid)
        if me in r.members and (old is None or old.game != r.game):
            self.L.file_ids(r.game, fresh=True)
        self.rooms[r.rid] = r
        if me not in r.invites:
            self.declined.discard(r.rid)
        if me in r.members:
            if self.mine not in (None, r.rid):
                self.leave()
            if self.mine != r.rid:
                log.info("in room %08X (host %s)", r.rid, p.label())
            self.mine = r.rid           # joining stands: ROOMs from before the join may still say we are out
        elif self.mine == r.rid:
            self.mine = None
            log.info("no longer in room %08X", r.rid)
        cur = self.cur
        if cur and cur[0] == r.rid:
            st = r.start
            if self.mine != r.rid or st is None or st["stamp"] != cur[1] or me not in self._included(st):
                self._unstart("no longer in that start", back=self.mine == r.rid)
            elif r.phase == PH_IDLE:
                self._unstart("the game is over" if old is not None and old.phase == PH_PLAYING else
                              "the host cancelled the start", back=True)
            else:
                self._sync_ls(st)
        self._maybe_start(r)

    def _to_us(self, r):
        """The room's news as our player reads it: what it says keeps us from a seat, in our own words."""
        me, why = self.L.local["name"], self.L.versions.gate(r, self.L.hid)
        said = r.news[1].replace(r.names.get(self.L.hid) or me, me, 1)      # its helper may add id bytes to our name
        if why > 0 and said == self.L.versions.line(r, {self.L.hid: why}, False)[1]:
            return self.L.versions.own_line(r, why)
        return r.news[1], None

    def _follows(self, old, hid, now):
        """hid may say it hosts old now: old's host is gone for us too (as tick judges it) and hid is next in line."""
        return not (old.host == self.L.hid or self._host_here(old, now)) and self.next_host(old) == hid

    def _host_here(self, r, now):
        """Another's room still has its host. The room may be lost on its way for ROOM_LOST_S and more while all else
        arrives: our own ends only once its host is silent altogether, or has said since that it holds it no more."""
        p = self.L.peers.get(r.host)
        if p is None or p.state != "linked":
            return False
        return now - r.heard < ROOM_LOST_S or (r.rid == self.mine and r.denied < r.heard and now - p.last_rx < ROOM_LOST_S)

    def _ask_host(self, r, now):
        p = self.L.peers.get(r.host)
        if now - r.heard >= ROOM_ASK_S and now - r.ask_t >= ROOM_S and p is not None and p.sess:
            r.ask_t = now
            self.L._send(D_ROOM_REQ, struct.pack(">IBB", r.rid, RQ_ASK, 0), p)

    def _asked_in(self, rid, now):
        return self.joining is not None and self.joining[0] == rid and now < self.joining[1]

    def _not_in(self, r, p, old):
        """A room that lists us though we never asked: it is kept for the list without us, and its host is told."""
        me = self.L.hid
        r.members = [h for h in r.members if h != me]
        r.seats = [s if not s or s[0] != me else None for s in r.seats]
        r.line = [h for h in r.line if h != me]
        r.ready = [h for h in r.ready if h != me]
        r.requests.pop(me, None)
        for d in (r.names, r.mflags, r.pads):
            d.pop(me, None)
        if r.start:
            r.start["plays"] = [h if h != me else None for h in r.start["plays"]]
            r.start["watchers"] = [h for h in r.start["watchers"] if h != me]
        now = self.L.clock()
        r.told_out = old.told_out if old is not None else None
        if r.host == p.hid and (r.told_out is None or now - r.told_out >= LEAVE_AGAIN_S):
            r.told_out = now            # every ROOM that lists us is answered: a leave has no other acknowledgement
            self.L._send(D_ROOM_REQ, struct.pack(">IBB", r.rid, RQ_LEAVE, 0), p)

    def _on_no(self, p, body):
        if len(body) >= 6 and body[4] == RQ_ASK:
            r = self.rooms.get(struct.unpack(">I", body[:4])[0])
            if r is not None and r.host == p.hid:
                r.denied = self.L.clock()
            return
        if len(body) >= 6 and self.L.clock() < self.req_to.get(p.hid, 0.0):
            rid, op, code = struct.unpack(">IBB", body[:6])
            r = self.rooms.get(rid)
            if op == RQ_JOIN and self.joining and self.joining[0] == rid and r is not None and r.host == p.hid:
                self.joining = None
            self.note = (code, self.L.clock() + ROOM_NOTE_S)
            if code == E_DISC and r is not None and self.L.versions.gate(r, self.L.hid):
                self._tell(*self.L.versions.own_line(r, self.L.versions.gate(r, self.L.hid)))
            log.info("room %08X: %s refused request %d (error %d)", rid, p.label(), op, code)

    def _maybe_start(self, r):
        st = r.start
        if not st or r.phase not in (PH_LOADING, PH_WAITING) or self.done.get(r.rid) == st["stamp"]:
            return
        me = self.L.hid
        if me in self._included(st) and self.L.hid != r.host:
            old = self.L.versions.host_too_old(r)
            if old:
                return self._leave_old_host(r)
            if old is None:
                return                  # nothing loads yet: its next D_ROOM is looked at again
        self.done[r.rid] = st["stamp"]
        if me not in st["plays"] and me not in st["watchers"]:
            self.L.lists.end_wait(me)
            if me in r.members and self._why_me():
                self._tell(self._why_me())
            elif me in r.members and not self.has_game(me, st["game"]):
                self._tell("You don't have %s" % (r.title or "the game"))
            return
        if self.cur:
            self._unstart("a new start")
        self.L.versions.starting(st["game"])
        self.cur = (r.rid, st["stamp"], st["game"], st["sid"])
        L = self.L
        now = L.clock()
        L.partner.want_t = max(L.partner.want_t, L.partner.want_done_t) + 1
        L.partner.want, L.partner.want_until, L.partner.want_launch, L.partner.want_picked = st["game"], now + WANT_S, False, True
        if st["kind"] == K_RELAY:
            self.mate = next((h for h in st["plays"] if h and h != me), None)
        else:
            if L.ls is None:
                L.ls = Lockstep(L)
            L.ls.session_start.configure(dict(st, t=now, dmode=r.dmode))
        seat = st["plays"].index(me) if me in st["plays"] else None
        log.info("room %08X starts %08X %s: %s", r.rid, st["game"], r.title,
                 "P%d of %d" % (seat + 1, len(st["plays"])) if seat is not None else "watching")
        L.discs.begin(r.rid, st["stamp"], st["game"], r.title,
                      [("P%d" % (i + 1), h) for i, h in enumerate(st["plays"]) if h] +
                      [("watching", h) for h in st["watchers"]])
        L.partner.update_ready()
        L._info_all()
        self.on_start(st["game"])

    # -- every second or so --

    def tick(self, now):
        me = self.L.hid
        for r in list(self.rooms.values()):
            if r.host == me:
                for h in [h for h in r.members if h != me]:
                    p = self.L.peers.get(h)
                    if (p is None or p.state == "gone" or p.lflags & L_LEFT or
                            (p.state == "lost" and now - p.since >= ROOM_LOST_S)):
                        self._remove(r, h, "%s %s" % (self.name_of(h, r), "left the lobby" if p and p.lflags & L_LEFT
                                                      else "is gone"))
                if r.rid not in self.rooms:
                    continue
                r.invites = [h for h in r.invites if self._linked(h)]
                if self._note_gate(r) | self._sit_out(r):
                    self._changed(r)
                over = r.count_end is not None and now >= r.count_end
                if over:
                    for h in r.members:
                        self.L.lists.end_wait(h)
                due = [s[0] for s in r.seats[:self.used(r)] if s and self._can_play(s[0]) and self.L.lists.due(s[0])]
                wait = self._unchecked(r)
                if over and (due or wait) and not r.count_late:
                    r.count_late = True
                    line, short = self._who_lacks(r, due, r.title, r.game) if due else self.L.versions.line(r, wait, True)
                    self._say(r, short, me_too=False)
                    self._tell(line, short)
                    self._changed(r)
                if over and not due and not wait:       # a list, or which disc a player has, on its way holds the count
                    err, _ = self._start(r)             # the countdown ended: the load starts now
                    if err:
                        r.count_end = None
                        if err == E_NOBODY:
                            self._say(r, "The start stopped: nobody to play")
                        self._changed(r, "the countdown ended but the start could not (error %d)" % err)
                    if r.rid not in self.rooms:
                        continue
                if self._say_away(r):
                    self._changed(r)
                before = (dict(r.mflags), r.phase)
                self._step(r, now)
                self._flags(r)
                if (dict(r.mflags), r.phase) != before:
                    r.ver += 1
                    self._send_room(r)
                elif now >= self.next_send:
                    self._send_room(r)
                continue
            ls = self.L.ls
            if r.phase in (PH_LOADING, PH_WAITING) and r.start and ls is not None and ls.active and ls.sid == r.start["sid"]:
                r.phase, r.playing = PH_PLAYING, True       # our own game runs, though no room has said so yet
            if (self.cur and self.cur[0] == r.rid and r.phase in (PH_LOADING, PH_WAITING) and r.expires is not None and
                    now >= r.expires + ROOM_LOST_S):
                self._unstart("the start lapsed")
            if self._host_here(r, now):
                if r.rid == self.mine:
                    self._ask_host(r, now)
                continue
            if r.rid != self.mine:
                self._forget(r.rid)
                continue
            r.passed[r.host] = r.passed.get(r.host, 0) + 1
            nxt = self.next_host(r)
            if nxt is None:
                self._forget(r.rid)
                self.mine = None
                if self.cur and self.cur[0] == r.rid:
                    self._unstart("the room's host is gone")
                continue
            old = r.host
            r.heard = now
            r.host = nxt
            self._tell("%s is gone - %s the host now" % (self.name_of(old, r), "you are" if r.host == me else
                                                         self.name_of(r.host, r) + " is"))
            if r.host == me:
                log.info("room %08X: the host %s is gone; we are the host now", r.rid, self.name_of(old, r))
                r.passed = {}
                r.members = [h for h in r.members if h != old]
                r.seats = [s if not s or s[0] != old else None for s in r.seats]
                r.requests.pop(old, None)
                r.count_end = None      # the old host's countdown: the new host starts again
                if r.phase in (PH_LOADING, PH_WAITING):
                    self._cancel(r, "the host is gone", send=False)
                st = r.start if r.phase == PH_PLAYING else None
                if st and st["kind"] != K_LOCKSTEP and old not in st["plays"]:
                    st = None           # a relay game the host only watched runs on between its two seats
                if st:                  # its game ends for everyone
                    r.ended = st["stamp"]
                    self._say(r, "%s is gone - game over, %s hosts" % (self.name_of(old, r), self.name_of(me)),
                              me_too=False)
                    self._set_phase(r, PH_IDLE, "the host is gone: its game is over")
                self._fill(r)
                self._changed(r)
                if st:
                    self._end_here(st, "the room's host is gone")
                    for _ in range(2):
                        self._send_room(r)
        r = self.room()
        self.L.versions.tick(r)
        self.L.versions.send(now)
        self._tell_gate(r)
        r = self.room()
        why = self.L.lists.no_games(me) if r is not None else 0
        none = (r.rid, r.game, why) if why else None
        if none and none != self.no_games_told:
            self._tell(self._why_me())
        self.no_games_told = none
        live = {(r.rid, r.start["stamp"]) for r in self.rooms.values() if r.start and r.phase != PH_IDLE}
        self.L.played = {k for k in self.L.played if k[:2] in live}
        if self.mate and not self.L.partner.want:
            self.mate = None
        if self.asked:
            self._watch_ask(now)
        kept, t = self.kept
        if (self.room() is not None) != kept or (kept and self.L.wall() - t >= ROOM_KEEP_S):
            self.kept = (self.room() is not None, self.L.wall())
            self.L.known.save()

    def _unchecked(self, r):
        """{player in a seat of the game: G_WAIT} whose disc is not known yet; it ends (RoomVersions._late)."""
        return {s[0]: G_WAIT for s in r.seats[:self.used(r)] if s and self._can_play(s[0]) and
                self.L.versions.gate(r, s[0]) == G_WAIT}

    def _tell_gate(self, r):
        """Our player hears what keeps it from a seat; a room whose host's helper checks nobody is left."""
        V = self.L.versions
        if r is None or r.playing:
            return
        if V.host_too_old(r):
            return self._leave_old_host(r)
        why = V.gate(r, self.L.hid)
        key = (r.rid, r.game, why) if why > 0 else None
        if key and key != self.gate_told:
            self._tell(*V.own_line(r, why))
        self.gate_told = key

    def _leave_old_host(self, r):
        line = self.L.versions.own_line(r, G_OLD_HOST)
        self.leave()
        self._tell(*line)

    def restarted(self, was):
        """This helper started while its state file says its player was in a room: the room did not come with it
        (234599a69). They are told on the page, by the room program's news and by the menu's note."""
        if was is None or not 0 <= self.L.wall() - was <= RESTART_SAY_S:
            return
        self.kept = (True, was)         # the next tick writes the file without the room
        self.news_held = True
        self.note = (E_RESTARTED, float("inf"))
        self._tell("This helper restarted, so you are no longer in your room. Join it again from the rooms list.",
                   "Helper restarted: join the room again")

    # -- this helper's player's actions --

    def create(self, private=False):
        if self.L.relay.playing():
            return E_BUSY, 0
        if self.mine is not None:
            self.leave()
        now = self.L.clock()
        rid = struct.unpack(">I", os.urandom(4))[0] | 1
        r = Room(rid, self.L.hid, now)
        r.private = private
        self.rooms[rid] = r
        self.mine, self.joining = rid, None
        self._add(r, self.L.hid)
        self._changed(r, "created (%s)" % ("private" if private else "public"))
        return 0, self.handle(rid)

    def join(self, rid, watch=False):
        r = self.rooms.get(rid)
        if r is None or r.closed:
            return E_NO_ROOM, 0
        if self.mine == rid:
            return 0, 0
        if r.private and not self.invited(r):
            return E_PRIVATE, 0
        if r.phase in (PH_LOADING, PH_WAITING):
            return self._busy(r), 0
        if self.L.versions.host_too_old(r):
            self._tell(*self.L.versions.own_line(r, G_OLD_HOST))
            return E_DISC, 0
        if self.mine is not None:
            self.leave()
        self.declined.discard(rid)
        log.info("room %08X: asking %s to join", rid, self.name_of(r.host, r))
        self.joining = (rid, self.L.clock() + ROOM_LOST_S)
        self.L.file_ids(r.game, fresh=True)
        return self._req(r, RQ_JOIN, int(watch)), 0

    def leave(self):
        r = self.room()
        self.joining = None
        if r is None:
            return E_NO_ROOM, 0
        self._unstart("we left the room")
        self.mine = None
        self.mate = None
        if r.host == self.L.hid:
            self._remove(r, self.L.hid, "the host left")
        else:
            self._req(r, RQ_LEAVE)
            log.info("room %08X: left", r.rid)
        return 0, 0

    def answer(self, rid, yes):
        r = self.rooms.get(rid)
        if r is None:
            return E_NO_ROOM, 0
        if yes:
            return self.join(rid)
        self.declined.add(rid)
        log.info("room %08X: declined %s's invite", rid, self.name_of(r.host, r))
        return self._req(r, RQ_DECLINE), 0

    def invite(self, hid):
        """Invite a player to our room (a private one is made if we are in none). A player whose Saturn shows no
        rooms is asked to play instead (the 1:1 ask): arg 1."""
        p = self.L.peers.get(hid)
        if p is None or p.state != "linked" or p.lflags & L_LEFT:
            return E_NO_PEER, 0
        if not self.rooms_client(hid):
            return self.L.partner.ask(p.idx), 1
        if self.mine is None:
            err, _ = self.create(private=True)
            if err:
                return err, 0
        r = self.room()
        if r.host != self.L.hid:
            return E_NOT_HOST, 0
        if hid in r.members:
            return 0, 0
        if hid not in r.invites:
            if len(r.members) + len(r.invites) >= game_members(r.title, r.game):
                return E_FULL, 0
            r.invites.append(hid)
            self._changed(r, "invited %s" % p.label())
        return 0, 0

    def _host_room(self):
        r = self.room()
        if r is None:
            return None, E_NO_ROOM
        if r.host != self.L.hid:
            return None, E_NOT_HOST
        return r, 0

    def _too_many(self, r, game, title):
        """The host picks game for more people than it takes: told why, and True. Nobody is put out of the room."""
        most = game_members(title, game)
        if len(r.members) <= most:
            return False
        line = "%s rooms hold %d players" % (title, most)
        self.refusal = "%s, and %d are in this room." % (line, len(r.members))
        self._tell(line, line if len(line) <= NEWS_MAX else "That game's rooms hold %d players" % most)
        return True

    def set_game(self, game, title=None):
        """Host: the room's game, which every member must have, watchers too (else E_NOT_IN_GAME, arg = how many lack
        it)."""
        r, err = self._host_room()
        if err:
            return err, 0
        if r.phase == PH_PLAYING:
            return E_PLAYING, 0
        lack, line, short = self.lacking(r, game, self.title_of(game) or self.L.view.title_for(game) or "that game")
        if game and lack:
            self._tell(line, short)
            return E_NOT_IN_GAME, lack
        if game and self._too_many(r, game, title or self.title_of(game) or self.L.view.title_for(game) or ""):
            return E_TOO_MANY, 0
        self.L.file_ids(game, fresh=True)
        self.L.versions.forget()
        if r.phase != PH_IDLE or r.count_end is not None:
            self._cancel(r, "the host picked another game", send=False)
        r.game, r.game_t = game, self.L.clock() if game != r.game else r.game_t
        r.title = title if title is not None else (self.title_of(game) or self.L.view.title_for(game) or "")
        self._set_seats(r, self._nseats(r))
        moves = self._seat_owners(r)
        if moves:
            self._say(r, ", ".join("%s to P%d" % (self.name_of(h, r), s + 1) for h, s in moves) + ": has the game")
        self._sit_out(r)
        self._changed(r, "game %08X %s, %d seats" % (game, r.title, len(r.seats)))
        return 0, 0

    def set_ping_limit(self, tens):
        """Host: who is further than that (10 ms) from the host's Saturn takes no seat from now on. The seated stay."""
        r, err = self._host_room()
        if err:
            return err, 0
        if tens * 10 not in PING_LIMITS:
            return E_BAD_BODY, 0
        if r.ping_max != tens * 10:
            r.ping_max = tens * 10
            self._changed(r, "ping limit %s" % (r.ping_max or "off"))
        return 0, tens

    def set_delay_mode(self, mode):
        """Host: how the lockstep input delay moves (DM_*); the game's lockstep host acts on it, from now on."""
        r, err = self._host_room()
        if err:
            return err, 0
        if not 0 <= mode < len(DELAY_MODES):
            return E_BAD_BODY, 0
        ls = self.L.ls
        if ls is not None and ls.host and ls.sid is not None and ls.edge is None and mode == DM_EDGE:
            ls.host_delay.live = ls.host_delay.live or dict(mode=ls.host_delay.mode(), n=None)    # Per player starts with the next game
        elif ls is not None and ls.host_delay.live:
            ls.host_delay.live = None              # the room's mode from now on (a method set while playing ends)
        if r.dmode != mode:
            r.dmode = mode
            self._changed(r, "input delay %s" % DELAY_MODES[mode])
        return 0, mode

    def set_private(self, private):
        r, err = self._host_room()
        if err:
            return err, 0
        if r.private != private:
            r.private = private
            self._changed(r, "private" if private else "public")
        return 0, 0

    def seat(self, hid, seat):
        """Host: move anyone (seat None: watch). Anyone else: take an open seat, or watch (detach)."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if hid not in r.members or (seat is not None and seat >= len(r.seats)):
            return E_SEAT, 0
        me = self.L.hid
        live = self._live_ports(r) if r.host == me else None
        if live:
            return self._move_live(r, hid, seat, live)
        if r.playing:
            return self._busy(r), 0
        if r.host == me:
            who = self._cannot_sit(r, hid, seat) if seat is not None else None
            if who:
                return self._refuse_seat(r, who), 0
            self._move(r, hid, seat)
            r.requests.pop(hid, None)
            self._changed(r, "%s %s" % (self.name_of(hid, r), "to P%d" % (seat + 1) if seat is not None else "watches"))
            return 0, 0
        if hid != me:
            return E_NOT_HOST, 0
        if seat is None:
            return self._req(r, RQ_DETACH), 0
        if r.seats[seat] and r.seats[seat][0] != me:
            return E_SEAT, 0
        return (self._no_seat_for_us(r, seat) or self._req(r, RQ_TAKE, seat)), 0

    def _no_seat_for_us(self, r, seat):
        """A guest, before it asks: E_DISC, and our player told why, when its disc keeps it from that seat."""
        why = self.L.versions.gate(r, self.L.hid) if r.game and seat < self.used(r) else 0
        if why:
            self._tell(*self.L.versions.own_line(r, why))
        return E_DISC if why else 0

    def request(self, seat):
        """Not the host: ask the host for a seat (None: withdraw it)."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return E_NOT_HOST, 0
        if seat is not None and seat >= len(r.seats):
            return E_SEAT, 0
        err = self._no_seat_for_us(r, seat) if seat is not None else 0
        if err:
            return err, 0
        self.asked = None if seat is None else [r.rid, seat, self.L.clock(), False]
        return self._req(r, RQ_REQUEST, SEAT_NONE if seat is None else seat), 0

    def _watch_ask(self, now):
        """Our seat request: told when the host ignores it, withdrawn when it goes unanswered."""
        rid, seat, t, seen = self.asked
        r = self.room()
        me = self.L.hid
        if r is None or r.rid != rid or r.host == me or r.seat_of(me) == seat:
            self.asked = None
        elif me in r.requests:
            self.asked[3] = True
            if now - t >= REQ_WAIT_S:
                self.asked = None
                self._req(r, RQ_REQUEST, SEAT_NONE)
                self._tell("No answer from the host for P%d" % (seat + 1))
        elif seen:
            self.asked = None
            self._tell("The host did not give you P%d" % (seat + 1))
        elif now - t >= REQ_WAIT_S:
            self.asked = None

    def grant(self, hid, yes):
        """Host: give a member the seat it asked for (swapping), or ignore the request."""
        r, err = self._host_room()
        if err:
            return err, 0
        if hid not in r.requests:
            return E_NO_PEER, 0
        live = self._live_ports(r)
        if yes and live:
            return self._move_live(r, hid, r.requests[hid], live)
        if yes and r.playing:
            return self._busy(r), 0
        seat = r.requests.pop(hid)
        if yes:
            who = self._cannot_sit(r, hid, seat)
            if who:
                return self._refuse_seat(r, who), 0
            self._move(r, hid, seat)
        self._changed(r, "%s P%d for %s" % ("gave" if yes else "ignored", seat + 1, self.name_of(hid, r)))
        return 0, 0

    def start(self):
        """Host: every seated console with the game (and, in a lockstep game, every watcher) loads it and goes in.
        It counts down START_COUNT_S first, whoever hosts (every member's STATE seconds and the page show it; a pings
        client's ROOM the ms left); the load starts when it ends (tick), the host's cancel (DEC_CANCEL) clears it.
        Pressed again: it stands."""
        r, err = self._host_room()
        if err:
            return err, 0
        if r.count_end is not None:
            return 0, r.count_n                         # pressed again: the countdown stands
        return self._start(r, START_COUNT_S > 0)

    def _start(self, r, count=False):
        if not r.game:
            return E_NO_GAME, 0
        if r.phase in (PH_LOADING, PH_WAITING):
            return 0, sum(1 for h in r.start["plays"] if h)     # pressed again: the start already stands
        if r.playing:
            return E_PLAYING, 0
        if self._sit_out(r):
            self._changed(r)
        used, kind, pad, delay = game_seats(r.title, r.game)
        lack, line, short = self._start_lacking(r, count)
        if lack:
            r.count_end = None
            self._say(r, short, me_too=False)
            self._tell(line, short)
            self._changed(r, "start refused: " + line)
            return E_NOT_IN_GAME, lack
        plays = [s[0] if s and self._can_play(s[0]) else None for s in r.seats[:used]]
        while kind == K_LOCKSTEP and len(plays) > 1 and plays[-1] is None:
            plays.pop()                 # the pads past the last seated player are not plugged in
        players = [h for h in plays if h]
        # every other member with the game runs it too (seated past the game's ports or watching), so the host can
        # seat it while it plays
        watchers = [h for h in r.members if kind == K_LOCKSTEP and h not in players and self._can_play(h) and
                    self.has_game(h, r.game) and self.L.versions.gate(r, h) == 0]
        if (kind == K_RELAY and len(players) != 2) or not players or len(set(players) | set(watchers)) < 2:
            return E_NOBODY, 0      # a host alone waits for someone
        me = self.L.hid
        lshost = me if me in players or me in watchers else players[0]
        if kind == K_LOCKSTEP and r.dmode == DM_EDGE:
            old = [h for h in players + watchers if h in self.L.peers and self.L.peers[h].ver < PER_PLAYER_VERSION]
            if old:
                names = [self.name_of(h, r) for h in old]
                self.refusal = "%s DreamPi or PC %s too old for Per player: update %s, or pick another delay choice" % (
                    " and ".join(n + "'s" for n in names), *(("is", "it") if len(old) == 1 else ("are", "them")))
                self._say(r, _old_lines(names[0])[1], me_too=False)
                self._tell(self.refusal, r.news[1])
                self._changed(r, "the start is refused: " + self.refusal)
                return E_OLD_HELPER, 0
            apart = self._apart(players + watchers, lshost)
            if apart:
                line, short, old = self._apart_line(r, apart, lshost)
                self.refusal = "%s: %swait a few seconds, or pick another delay choice" % (
                    line, "update it, " if old else "")
                self._say(r, short, me_too=False)
                self._tell(self.refusal, r.news[1])
                self._changed(r, "the start is refused: " + self.refusal)
                return E_NOT_LINKED, 0
        if count or self._unchecked(r):
            r.count_end, r.count_n, r.count_late = self.L.clock() + START_COUNT_S, len(players), False
            self._say(r, "Starting in %.0f s" % START_COUNT_S)     # a disc that shows no idle seconds reads this
            self._changed(r, "the start counts down %.0f s" % START_COUNT_S)
            return 0, len(players)
        r.count_end = None
        r.stamp += 1
        r.start = dict(stamp=r.stamp, sid=struct.unpack(">I", os.urandom(4))[0] | 1, game=r.game, kind=kind,
                       delay=delay, pad=pad, lshost=lshost,
                       plays=plays, watchers=watchers, go=False, dmode=r.dmode)
        self.L.versions.begin(r.start)
        now = self.L.clock()
        r.start.update(start_watch(now + START_LOAD_S))
        r.phase, r.playing, r.start_t, r.over_since = PH_LOADING, True, now, None
        r.ready = []                    # said for this game: the next one is asked afresh
        r.deadline, r.expires = now + START_LOAD_S, now + START_EXPIRE_S
        left = [h for h in r.members if h not in plays and h not in watchers]
        lack = [h for h in left if not self.has_game(h, r.game)]
        r.gated = {h: why for h, why in ((h, self.L.versions.gate(r, h)) for h in left if h not in lack) if why > 0}
        if lack or r.gated:
            line, short = self._who_lacks(r, lack, r.title or "the game", r.game) if lack else \
                self.L.versions.line(r, r.gated, True)
            self._say(r, short, me_too=False)
            self._tell(line, short)
        self._changed(r, "start %08X %s: %d playing, %d watching%s" % (
            r.game, r.title, len(players), len(watchers),
            "; left out: " + ", ".join(self.name_of(h, r) for h in left) if left else ""))
        self._maybe_start(r)
        return 0, len(players)

    def _apart_line(self, r, apart, host):
        """(for the page, for the Saturn, whose helper is too old to play without that link or None)."""
        names = tuple(self.name_of(h, r) for h in apart)
        old = next((h for h in apart + (host,) if h in self.L.peers and not self.L.peers[h].xflags & X_VIA), None)
        return "%s and %s are not linked to each other" % names + (
            ", and %s's DreamPi or PC is too old for Per player without that" % self.name_of(old, r) if old else ""), \
            "%s and %s not linked" % names, old

    def _apart(self, hids, host):
        """The first two of them whose helpers are not linked to each other and that the lockstep host cannot pass each
        other's pads to (it is one of them, or one of the three is too old), or None."""
        ps = [self.L.peers[h] for h in hids if h in self.L.peers and self.L.peers[h].members is not None]
        via = {p.hid for p in ps if p.xflags & X_VIA} if host not in self.L.peers or \
            self.L.peers[host].xflags & X_VIA else ()
        return next(((a.hid, b.hid) for a, b in itertools.combinations(ps, 2)
                     if b.hid not in a.members and a.hid not in b.members and
                     (host in (a.hid, b.hid) or a.hid not in via or b.hid not in via)), None)

    def decide(self, what):
        """Host, while the start waits for consoles that did not load: start without them, wait, or cancel. Arg: how
        many were missing. Pressed when no start stands: nothing happens."""
        r, err = self._host_room()
        if err:
            return err, 0
        if r.count_end is not None and what == DEC_CANCEL:   # the countdown: it stops, nothing loads
            return self._stop_count(r)
        if r.phase not in (PH_LOADING, PH_WAITING) or not r.start:
            return 0, 0
        missing = self.missing(r)
        names = ", ".join(self.name_of(h, r) for h in missing) or "nobody"
        if what == DEC_GO:
            silent = [h for h in missing if self._silent(h, r)]
            if r.start["lshost"] in silent:
                self._say(r, self.L.versions.line(r, {r.start["lshost"]: G_SILENT}, False)[1])
                self._cancel(r, "the lockstep host's disc did not say which it is")
                return 0, len(missing)
            if silent:
                self._drop_silent(r, silent)
            r.start["go"] = True
            r.phase = PH_LOADING
            self._sync_ls(r.start)
            self._changed(r, "the host starts without %s" % names)
        elif what == DEC_WAIT:
            r.phase, r.deadline = PH_LOADING, self.L.clock() + START_LOAD_S
            r.start["ask_t"] = r.deadline
            self._changed(r, "the host waits %.0f s more for %s" % (START_LOAD_S, names))
        elif what == DEC_CANCEL:
            self._say_cancelled(r)
            self._cancel(r, "the host cancelled it")
        else:
            return E_BAD_BODY, 0
        return 0, len(missing)

    def _end_here(self, st, why):
        """The room's game ends on this console: its lockstep session or relay, and any start still pending."""
        L = self.L
        if st:
            if L.ls is not None and L.ls.sid is not None and L.ls.sid == st["sid"]:
                L.ls.leaving.back_to_room()             # our console is sent back, never left waiting in the game
                L.ls.leaving.on_release(why)
            elif st["kind"] != K_LOCKSTEP and L.relay.patch is not None and L.relay.patch.game == st["game"]:
                L.relay.end(why)
        if self.cur and st and self.cur[1] == st["stamp"]:
            self._unstart(why)

    def _say_cancelled(self, r):
        self._say(r, "%s cancelled the start" % self.name_of(self.L.hid), me_too=False)
        self._tell("Start cancelled")       # else our own "Starting in" stands until NEWS_S

    def _stop_count(self, r):
        r.count_end = None
        self._say_cancelled(r)
        self._changed(r, "the host cancelled the countdown")
        return 0, 0

    def end_game(self):
        """Host: the room's game ends for everyone (a start that is loading, or counting down, is cancelled); they are
        back in the room."""
        r, err = self._host_room()
        if err:
            return err, 0
        self.switching = None
        if r.count_end is not None and r.phase == PH_IDLE:  # an older disc's way to cancel: it has no DECIDE when idle
            return self._stop_count(r)
        name = self.name_of(self.L.hid)
        if r.phase in (PH_LOADING, PH_WAITING):
            self._say_cancelled(r)
            self._cancel(r, "the host cancelled it")
            return 0, 0
        if r.phase != PH_PLAYING:
            return 0, 0
        st = r.start
        r.ended = st["stamp"] if st else 0
        self._say(r, "%s ended the game - back to the room" % name, me_too=False)
        self._set_phase(r, PH_IDLE, "the host ended the game")
        self._changed(r)
        self._end_here(st, "the host ended the game")
        for _ in range(2):
            self._send_room(r)
        return 0, 0

    def switch(self, game=0):
        """Host: every console in the room leaves its game and starts game (0: the room's game again). A lockstep game
        this helper hosts stops every console at one frame first; a relay game ends for everyone first."""
        r, err = self._host_room()
        if err:
            return err, 0
        game = game or r.game
        if not game:
            return E_NO_GAME, 0
        L, st = self.L, r.start
        name = self.name_of(L.hid)
        title = r.title if game == r.game else (self.title_of(game) or L.view.title_for(game))
        lack, line, short = (self._start_lacking(r, START_COUNT_S > 0) if game == r.game else
                             self.lacking(r, game, title or "that game"))
        if lack:
            self._tell(line, short)
            return E_NOT_IN_GAME, lack
        if game != r.game and self._too_many(r, game, title or ""):
            return E_TOO_MANY, 0
        what = "restarts %s" % (title or "the game") if game == r.game else "switches everyone to %s" % (
            title or "%08X" % game)
        if r.phase == PH_PLAYING and st:
            ls = L.ls
            if st["kind"] == K_LOCKSTEP and ls is not None and ls.sid == st["sid"] and ls.host and ls.relay:
                if self.switching and self.switching[0] == r.rid:
                    self.switching = (r.rid, game)
                    ls.leaving.stop_all(game, lambda rid=r.rid: self._switch_go(rid))
                    return 0, 0
                self.switching = (r.rid, game)
                self._say(r, "%s %s" % (name, what), me_too=False)
                self._changed(r, "the host %s" % what)
                ls.leaving.stop_all(game, lambda rid=r.rid: self._switch_go(rid))
                return 0, 0
            self.end_game()
            self._say(r, "%s %s" % (name, what), me_too=False)
        elif r.phase in (PH_LOADING, PH_WAITING):
            self._say(r, "%s %s" % (name, what), me_too=False)
            self._cancel(r, "the host switches the game")
        self.switching = (r.rid, game)
        return self._switch_go(r.rid)

    def _switch_go(self, rid):
        """The switch's start: the room's game, then a start as the host's Start press makes."""
        sw, self.switching = self.switching, None
        r = self.room()
        if not sw or sw[0] != rid or r is None or r.rid != rid or r.host != self.L.hid:
            return E_NO_ROOM, 0
        if r.phase != PH_IDLE:
            self._set_phase(r, PH_IDLE, "the switch's game is over")
        if sw[1] != r.game:
            err, _ = self.set_game(sw[1])
            if err:
                return err, 0
        err, n = self.start()
        if err:
            log.info("room %08X: the switch to %08X did not start (error %d)", rid, sw[1], err)
        return err, n

    def kick(self, hid):
        """Host: take a member out of the room (it can join again)."""
        r, err = self._host_room()
        if err:
            return err, 0
        if hid == self.L.hid or hid not in r.members:
            return E_SEAT, 0
        if r.phase == PH_PLAYING:
            return E_PLAYING, 0
        name = self.name_of(hid, r)
        self._remove(r, hid, "the host removed %s" % name, news="%s removed %s from the room" % (
            self.name_of(self.L.hid), name))
        return 0, 0

    def set_ready(self, yes=True):
        """Say we are ready (or not) for the room's next game: every member sees it; Start does not wait for it."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return self._mark_ready(r, self.L.hid, yes), 0
        return self._req(r, RQ_READY if yes else RQ_UNREADY), 0

    def _mark_ready(self, r, hid, yes):
        """Host: hid is ready (or not); refused while a start loads or the game plays."""
        if self._busy(r):
            return self._busy(r)
        if yes == (hid in r.ready):
            return 0
        if yes:
            r.ready.append(hid)
        else:
            r.ready.remove(hid)
        self._changed(r, "%s %s" % (self.name_of(hid, r), "is ready" if yes else "is not ready"))
        return 0

    def wait(self, yes=True):
        """Join (or leave) the room's wait line: the next game's free seats go to it."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return self._wait(r, self.L.hid, yes), 0
        return self._req(r, RQ_WAIT if yes else RQ_UNWAIT), 0

    def countdown(self):
        """Seconds our room's start has left (to the load while the host's Start counts down, to the host's question
        while loading, to its lapse while the host decides); while it plays without us, until our side of a relay game
        gives up waiting for it; or None."""
        r = self.room()
        pt = self.L.relay.patch
        if r is not None and r.phase == PH_PLAYING and pt is not None and pt.held_since is not None:
            return max(0, int(pt.held_since + HELD_S - self.L.clock() + 0.999))
        if r is not None and r.phase == PH_IDLE and r.count_end is not None:
            return max(0, int(r.count_end - self.L.clock() + 0.999))
        if r is None or r.phase not in (PH_LOADING, PH_WAITING):
            return None
        t = r.deadline if r.phase == PH_LOADING and not (r.start and r.start.get("go")) else r.expires
        return None if t is None else max(0, int(t - self.L.clock() + 0.999))

    def do(self, op, **kw):
        """The actions by name, for the Saturn and the browser companion."""
        fn = {"create": self.create, "join": self.join, "leave": self.leave, "invite": self.invite,
              "answer": self.answer, "game": self.set_game, "private": self.set_private, "delay": self.set_delay_mode,
              "seat": self.seat,
              "request": self.request, "grant": self.grant, "start": self.start, "decide": self.decide,
              "end": self.end_game, "kick": self.kick, "switch": self.switch, "wait": self.wait}[op]
        return fn(**kw)

    def leave_all(self, why):
        if self.mine is not None:
            log.info("leaving our room: %s", why)
            self.leave()

    # -- what a player sees --

    def view(self):
        """The lobby and our room as plain data (the browser companion's JSON)."""
        me = self.L.hid

        def who(h, r=None):
            return {"id": h.hex(), "name": self.name_of(h, r), "me": h == me}
        rooms = []
        for r in self.listed():
            rooms.append({"id": "%08x" % r.rid, "host": who(r.host, r), "game": "%08x" % r.game, "title": r.title,
                          "private": r.private, "playing": r.playing, "seats": len(r.seats), "taken": r.taken(),
                          "members": len(r.members), "mine": r.rid == self.mine, "invited": self.invited(r)})
        out = {"me": who(me), "rooms": rooms, "room": None,
               "players": [who(p.hid) for p in self.L.view.shown() if p.state == "linked" and not self.in_room(p.hid)]}
        r = self.room()
        if r is not None:
            host = r.host == me
            out["room"] = {
                "id": "%08x" % r.rid, "host": who(r.host, r), "i_host": host, "game": "%08x" % r.game,
                "title": r.title, "private": r.private, "playing": r.playing, "delay_mode": DELAY_MODES[r.dmode],
                "seats": [dict(who(s[0], r), seat=i, pad=s[1], flags=r.mflags.get(s[0], 0)) if s else {"seat": i}
                          for i, s in enumerate(r.seats)],
                "watching": [dict(who(h, r), flags=r.mflags.get(h, 0)) for h in r.members if r.seat_of(h) is None],
                "invited": [who(h, r) for h in r.invites],
                "waiting": [who(h, r) for h in r.line],
                "requests": [dict(who(h, r), seat=s) for h, s in r.requests.items()],
                "phase": ("idle", "loading", "waiting", "playing")[r.phase], "secs": self.countdown(),
                "used": game_seats(r.title, r.game)[0] if r.game else ROOM_SEATS_MAX,
                "not_loaded": [who(h, r) for h in (self.missing(r) if r.phase in (PH_LOADING, PH_WAITING) else [])],
                "can": (["game", "private", "delay", "seat", "grant", "invite", "start", "wait", "leave"] if host else
                        ["take", "detach", "request", "wait", "leave"])}
        return out

    def _idx(self, h):
        if h == self.L.hid:
            return 0
        p = self.L.peers.get(h)
        return p.idx if p is not None and p.state != "gone" else None

    def rooms_rows(self):
        me = self.L.hid
        rows = []
        for r in self.listed():
            fl = ((RF_PRIVATE if r.private else 0) | (RF_PLAYING if r.playing else 0) |
                  (RF_MINE if r.rid == self.mine else 0) | (RF_HOST if r.host == me else 0) |
                  (RF_INVITED if self.invited(r) else 0))
            idx = [x for x in (self._idx(h) for h in r.members) if x is not None][:ROOM_MEMBERS]
            host = self._idx(r.host)
            seats, taken = self.game_places(r) if self.L.seats_client else (len(r.seats), r.taken())
            rows.append(struct.pack(">BBIBBBB", self.handle(r.rid), fl, r.game, seats, taken, len(r.members),
                                    0xFF if host is None else host) +
                        bytes([len(idx)]) + bytes(idx) + _pack_str(self.name_of(r.host, r), 12))
        return rows

    def rooms_body(self, start):
        rows = self.rooms_rows()
        out, n = b"", 0
        for row in rows[start:]:
            if 4 + len(out) + len(row) > MAX_LEN - 2:
                break
            out += row
            n += 1
        return bytes([self.gen("rooms", rows), min(len(rows), 255), start, n]) + out

    def room_rows(self):
        r = self.room()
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
            idx = self._idx(h)
            row = [0xFF if idx is None else idx, seat, r.mflags.get(h, 0) if seat != SEAT_INVITED else 0,
                   r.requests.get(h, SEAT_NONE)]
            if self.L.status_client:        # an older reader takes this byte as the name's length
                where = self.L.view.status_of(h)[0]
                row.append((W_PLAYING if where == W_WITH_OTHER else where) | self.L.versions.status_bits(r, h))
            out.append(bytes(row) + _pack_str(self.name_of(h, r), 12))
        return out

    def _seat_shown(self, r, seat):
        """Aether's menu has no seats past the game's (it reads them as P5 of 4): one there reads as watching."""
        return SEAT_NONE if self.L.pings_client and seat is not None and seat >= self.used(r) else seat

    def room_head(self):
        r = self.room()
        if r is None:
            code = self.note[0] if self.L.clock() < self.note[1] else 0
            return struct.pack(">BBIBBBB", 0, 0, 0, 0, SEAT_NONE, 0, code)
        me = self.L.hid
        fl = ((RF_PRIVATE if r.private else 0) | (RF_PLAYING if r.playing else 0) | RF_MINE |
              (RF_HOST if r.host == me else 0))
        seat = self._seat_shown(r, r.seat_of(me))
        host = self._idx(r.host)
        code = self.note[0] if self.L.clock() < self.note[1] else 0
        return struct.pack(">BBIBBBB", self.handle(r.rid), fl, r.game, len(r.seats), SEAT_NONE if seat is None else seat,
                           0xFF if host is None else host, code)

    def room_tail(self):
        """After the rows: the start's phase, the seats the game uses, the news, the next host and the delay mode."""
        r = self.room()
        seq, text = self.news_now(short=True)
        news = bytes([seq]) + _pack_str(text, NEWS_MAX)
        if r is None:
            return bytes([PH_IDLE, 0]) + news + bytes([0xFF, DM_ADAPTIVE])
        nxt = self.next_host(r)
        nxt = self._idx(nxt) if nxt is not None else None
        tail = (bytes([r.phase, self.used(r) if r.game else ROOM_SEATS_MAX]) + news +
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
        pings = [self.L.view.with_conn(0xFFFF if h == self.L.hid else self.L.view.ping_ms(self.L.peers.get(h)), h) for h in held]
        tail += bytes([len(pings)]) + b"".join(struct.pack(">H", v) for v in pings)
        # then who is ready: the member rows' count and a 16-bit mask, row 0 the lowest bit
        mask = sum(1 << i for i, h in enumerate(rows[:16]) if h in r.ready)
        # then ms until the host's Start countdown ends, 0: none runs (u16, big-endian)
        tail += bytes([min(len(rows), 16)]) + struct.pack(">HH", mask, count_ms(r, self.L.clock()))
        return tail + bytes([r.ping_max // 10]) if self.L.links_client else tail       # then the ping limit

    def room_body(self, start):
        """One page of rows; the whole tail on the first page only (later ones end after phase and seats used)."""
        rows = self.room_rows()
        head, tail = self.room_head(), self.room_tail()
        gen = self.gen("room", (head, rows, tail))
        self.news_held = False
        if self.news[2] == float("inf"):
            self.news = self.news[:2] + (self.L.clock() + NEWS_S,) + self.news[3:]
        if self.note[1] == float("inf"):
            self.note = (self.note[0], self.L.clock() + ROOM_NOTE_S)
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
        return self.gen("rooms", self.rooms_rows()), self.gen("room", (self.room_head(), self.room_rows(), self.room_tail()))


