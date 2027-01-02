class Rooms:
    """The rooms this helper knows, the one its player is in, and what the player does with them: the Saturn's ROOM_DO and
    the page call the same methods, which return (error, arg). Everything else of a room is in one of the parts."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.seating = RoomSeating(self)
        self.who_plays = WhoPlays(self)
        self.host_start = HostStart(self)
        self.start_loading = StartLoading(self)
        self.our_start = OurStart(self)
        self.game_settings = GameSettings(self)
        self.live_ports = LivePorts(self)
        self.messages = RoomMessages(self)
        self.screen = RoomScreen(self)
        self.upkeep = RoomUpkeep(self)
        self.by_id = {}  # type: dict[int, Room]
        self.mine = None                # rid of our room
        self.declined = set()           # rids whose invite we declined (until the host invites again)
        self.note = (0, 0.0)            # (code, until): the last refusal a host sent us
        self.walked_out = None      # the last room our player left
        self.refusal = ""    # why the last E_OLD_HELPER, E_NOT_LINKED, E_NOT_READY or E_TOO_MANY was answered
        self.asked = None  # type: list  # [rid, seat, when, seen in the host's copy]: our seat request
        self.title_of = lambda game: ""

    # -- reading --

    def room(self):
        return self.by_id.get(self.mine) if self.mine is not None else None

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

    def linked(self, hid):
        if hid == self.L.hid:
            return True
        p = self.L.peers.get(hid)
        return p is not None and p.state == "linked" and p.sess is not None and not p.lflags & L_LEFT

    def rooms_client(self, hid):
        if hid == self.L.hid:
            return self.L.rooms_client
        p = self.L.peers.get(hid)
        return p is not None and p.ver >= ROOMS_HELPER_VERSION and bool(p.lflags & L_ROOMS)

    def forget(self, rid):
        """The room is gone from our list: its handle and the start we acted on go with it."""
        self.by_id.pop(rid, None)
        self.screen.handles.pop(rid, None)
        self.our_start.done.pop(rid, None)

    def invited(self, r):
        return not self.L.out_of_lobby() and self.L.hid in r.invites and r.rid not in self.declined and \
            r.rid != self.mine

    def in_room(self, hid):
        return self.room_of(hid) is not None

    def next_host(self, r):
        """Who takes the room if its host leaves: the first member after it in join order that is still linked, one
        whose Saturn is reconnecting only when nobody else is. One passed over HOST_TRIES times is not in the room."""
        linked = [h for h in r.members if h != r.host and self.linked(h) and r.passed.get(h, 0) < HOST_TRIES]
        return next((h for h in linked if not self.reconnecting(h)), linked[0] if linked else None)

    def can_play(self, h):
        """Linked and its Saturn not reconnecting: a start includes it (a reconnecting member keeps its seat)."""
        return self.linked(h) and not self.reconnecting(h)

    def room_of(self, hid):
        return next((r for r in self.by_id.values() if not r.closed and hid in r.members), None)

    # -- the host's side --

    def say(self, r, text, me_too=True):
        """Host: news for everyone in the room (sent with it)."""
        r.news = (r.news[0] % 255 + 1, text[:NEWS_MAX])
        if me_too:
            self.L.news.tell(text)

    def game_news(self, text, short):
        """News from our game: to the whole room when we host it (short, as the wire carries), else to our player."""
        r = self.room()
        if r is not None and r.host == self.L.hid:
            self.say(r, short, me_too=False)
            self.changed(r)
        self.L.news.tell(text, short)

    def needs(self):
        """(text, short) while our player waits alone for others in a room with a game picked, or somebody's disc keeps
        them from a seat; else None."""
        r = self.room()
        if r is None or not r.game or r.playing or r.phase != PH_IDLE or r.count_end or \
                self.L.lists.no_games(self.L.hid):
            return None
        why = self.L.versions.gate(r, self.L.hid)
        if why > 0:
            return self.L.versions.own_line(r, why)
        if r.host == self.L.hid and r.gated:
            return self.L.versions.line(r, r.gated, True)
        if sum(1 for h in self.who_plays.counted(r) if not r.detached(h)) >= MIN_PLAYERS:
            return None
        text = "%s needs %d players" % (r.title, MIN_PLAYERS)
        return text, text if len(text) <= NEWS_MAX else "Needs %d players" % MIN_PLAYERS

    def refresh_flags(self, r):
        r.line = [h for h in r.line if h in r.members and not self.seating.in_game(r, h)]
        for h in r.members:
            f = r.mflags.get(h, 0) & M_DETACHED
            p = self.L.peers.get(h)
            f |= M_HOST if h == r.host else 0
            f |= M_NO_GAME if r.game and not self.who_plays.has_game(h, r.game) and not self.L.lists.due(h) else 0
            f |= M_WANTS if h in r.requests else 0
            f |= M_OLD if not self.rooms_client(h) else 0
            f |= M_LOST if h != self.L.hid and (p is None or p.state != "linked") else 0
            if r.phase in (PH_LOADING, PH_WAITING) and r.start and h in self.start_loading.included(r.start):
                f |= M_LOADED if self.start_loading.ready(h, r.start, r.start_t) and \
                    not self.start_loading.silent(h, r) else M_LOADING
            r.mflags[h] = f
            r.names[h] = self.name_of(h, r)
            r.pads.setdefault(h, 1)

    def reconnecting(self, hid):
        """That member's Saturn dropped its call unexpectedly and its helper holds its seat for it to call back."""
        if hid == self.L.hid:
            return self.L.presence.away_said()
        p = self.L.peers.get(hid)
        return p is not None and p.state == "linked" and bool(p.xflags & X_RECONNECTING)

    def changed(self, r, why=None):
        if why:
            log.info("room %08X: %s", r.rid, why)
        self.L.chores_t = 0.0
        self.refresh_flags(r)
        r.ver += 1
        self.messages.send(r)

    def add(self, r, hid, watch=False):
        if hid not in r.members:
            r.members.append(hid)
        r.names[hid] = self.name_of(hid, r)
        r.mflags[hid] = M_DETACHED if watch else 0
        r.pads[hid] = 1
        if hid in r.invites:
            r.invites.remove(hid)
        self.seating.fill(r)

    def remove(self, r, hid, why, news=None):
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
                self.host_start.cancel(r, "the host left", send=False)
            else:
                r.start["plays"] = [h if h != hid else None for h in r.start["plays"]]
                r.start["watchers"] = [h for h in r.start["watchers"] if h != hid]
                self.our_start.sync(r.start)
        if hid == r.host:
            r.count_end = None          # the host's countdown goes with it: the new host starts again
            if r.members:
                r.host = self.next_host(r) or r.members[0]
                why += "; %s is the host now" % self.name_of(r.host, r)
                self.say(r, news or "%s left - %s is host now" % (gone, self.name_of(r.host, r)), me_too=False)
            else:
                r.closed = True
        else:
            self.say(r, news or "%s left the room" % gone)
        self.seating.fill(r)
        self.changed(r, why)
        if r.closed:
            for _ in range(2):
                self.messages.send(r)
            self.forget(r.rid)

    # -- a member's side --

    # -- every second or so --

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
        self.by_id[rid] = r
        self.mine, self.messages.joining = rid, None
        self.add(r, self.L.hid)
        self.changed(r, "created (%s)" % ("private" if private else "public"))
        return 0, self.screen.handle(rid)

    def join(self, rid, watch=False):
        r = self.by_id.get(rid)
        if r is None or r.closed:
            return E_NO_ROOM, 0
        if self.mine == rid:
            return 0, 0
        if r.private and not self.invited(r):
            return E_PRIVATE, 0
        if r.phase in (PH_LOADING, PH_WAITING):
            return self.host_start.busy(r), 0
        if self.L.versions.host_too_old(r):
            self.L.news.tell(*self.L.versions.own_line(r, G_OLD_HOST))
            return E_DISC, 0
        if self.mine is not None:
            self.leave()
        self.declined.discard(rid)
        log.info("room %08X: asking %s to join", rid, self.name_of(r.host, r))
        self.messages.joining = (rid, self.L.clock() + ROOM_LOST_S)
        self.L.file_ids(r.game, fresh=True)
        return self.messages.ask(r, RQ_JOIN, int(watch)), 0

    def leave(self):
        r = self.room()
        self.messages.joining = None
        if r is None:
            return E_NO_ROOM, 0
        self.our_start.end("we left the room")
        self.mine, self.walked_out = None, r.rid
        self.our_start.mate = None
        if r.host == self.L.hid:
            self.remove(r, self.L.hid, "the host left")
        else:
            self.messages.ask(r, RQ_LEAVE)
            log.info("room %08X: left", r.rid)
        return 0, 0

    def answer(self, rid, yes):
        r = self.by_id.get(rid)
        if r is None:
            return E_NO_ROOM, 0
        if yes:
            return self.join(rid)
        self.declined.add(rid)
        log.info("room %08X: declined %s's invite", rid, self.name_of(r.host, r))
        return self.messages.ask(r, RQ_DECLINE), 0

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
            self.changed(r, "invited %s" % p.label())
        return 0, 0

    def hosted(self):
        r = self.room()
        if r is None:
            return None, E_NO_ROOM
        if r.host != self.L.hid:
            return None, E_NOT_HOST
        return r, 0

    def set_game(self, game, title=None):
        """Host: the room's game, which every member must have, watchers too (else E_NOT_IN_GAME, arg = how many lack
        it)."""
        r, err = self.hosted()
        if err:
            return err, 0
        if r.phase == PH_PLAYING:
            return E_PLAYING, 0
        lack, line, short = self.who_plays.lacking(r, game,
                                                   self.title_of(game) or self.L.view.title_for(game) or "that game")
        if game and lack:
            self.L.news.tell(line, short)
            return E_NOT_IN_GAME, lack
        if game and self.who_plays.too_many(r, game, title or self.title_of(game) or self.L.view.title_for(game) or ""):
            return E_TOO_MANY, 0
        self.L.file_ids(game, fresh=True)
        self.L.versions.forget()
        if r.phase != PH_IDLE or r.count_end is not None:
            self.host_start.cancel(r, "the host picked another game", send=False)
        new = game != r.game
        r.game, r.game_t = game, self.L.clock() if new else r.game_t
        r.title = title if title is not None else (self.title_of(game) or self.L.view.title_for(game) or "")
        self.seating.resize(r, self.seating.room_seats(r))
        moves = self.seating.seat_owners(r)
        if moves:
            self.say(r, ", ".join("%s to P%d" % (self.name_of(h, r), s + 1) for h, s in moves) + ": has the game")
        line = self.game_settings.picked(r) if new else ""
        if line and not moves:
            self.say(r, line)
        self.seating.sit_out(r)
        self.changed(r, "game %08X %s, %d seats" % (game, r.title, len(r.seats)))
        return 0, 0

    def set_ping_limit(self, tens):
        """Host: who is further than that (10 ms) from the host's Saturn takes no seat from now on. The seated stay."""
        r, err = self.hosted()
        if err:
            return err, 0
        if tens * 10 not in PING_LIMITS:
            return E_BAD_BODY, 0
        if r.ping_max != tens * 10:
            r.ping_max = tens * 10
            self.changed(r, "ping limit %s" % (r.ping_max or "off"))
            self.game_settings.chose(r, "ping", r.ping_max)
        return 0, tens

    def set_delay_mode(self, mode):
        """Host: how the lockstep input delay moves (DM_*); the game's lockstep host acts on it, from now on."""
        r, err = self.hosted()
        if err:
            return err, 0
        if not 0 <= mode < len(DELAY_MODES):
            return E_BAD_BODY, 0
        ls = self.L.ls
        if ls is not None and ls.host and ls.sid is not None and ls.edge is None and mode == DM_EDGE:
            # Per player starts with the next game
            ls.host_delay.live = ls.host_delay.live or dict(mode=ls.host_delay.mode(), n=None)
        elif ls is not None and ls.host_delay.live:
            ls.host_delay.live = None              # the room's mode from now on (a method set while playing ends)
        if r.dmode != mode or r.instead is not None:
            r.dmode, r.instead = mode, None
            self.changed(r, "input delay %s" % DELAY_MODES[mode])
            self.game_settings.chose(r, "delay", mode)
        return 0, mode

    def set_private(self, private):
        r, err = self.hosted()
        if err:
            return err, 0
        if r.private != private:
            r.private = private
            self.changed(r, "private" if private else "public")
        return 0, 0

    def seat(self, hid, seat):
        """Host: move anyone (seat None: watch). Anyone else: take an open seat, or watch (detach)."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if hid not in r.members or (seat is not None and seat >= len(r.seats)):
            return E_SEAT, 0
        me = self.L.hid
        live = self.live_ports.now(r) if r.host == me else None
        if live:
            return self.live_ports.move(r, hid, seat, live)
        if r.playing:
            return self.host_start.busy(r), 0
        if r.host == me:
            who = self.who_plays.cannot_sit(r, hid, seat) if seat is not None else None
            if who:
                return self.who_plays.refuse_seat(r, who), 0
            self.seating.move(r, hid, seat)
            r.requests.pop(hid, None)
            self.changed(r, "%s %s" % (self.name_of(hid, r), "to P%d" % (seat + 1) if seat is not None else "watches"))
            return 0, 0
        if hid != me:
            return E_NOT_HOST, 0
        if seat is None:
            return self.messages.ask(r, RQ_DETACH), 0
        if r.seats[seat] and r.seats[seat][0] != me:
            return E_SEAT, 0
        return (self.who_plays.no_seat_for_us(r, seat) or self.messages.ask(r, RQ_TAKE, seat)), 0

    def request(self, seat):
        """Not the host: ask the host for a seat (None: withdraw it)."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return E_NOT_HOST, 0
        if seat is not None and seat >= len(r.seats):
            return E_SEAT, 0
        err = self.who_plays.no_seat_for_us(r, seat) if seat is not None else 0
        if err:
            return err, 0
        self.asked = None if seat is None else [r.rid, seat, self.L.clock(), False]
        return self.messages.ask(r, RQ_REQUEST, SEAT_NONE if seat is None else seat), 0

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
                self.messages.ask(r, RQ_REQUEST, SEAT_NONE)
                self.L.news.tell("No answer from the host for P%d" % (seat + 1))
        elif seen:
            self.asked = None
            self.L.news.tell("The host did not give you P%d" % (seat + 1))
        elif now - t >= REQ_WAIT_S:
            self.asked = None

    def grant(self, hid, yes):
        """Host: give a member the seat it asked for (swapping), or ignore the request."""
        r, err = self.hosted()
        if err:
            return err, 0
        if hid not in r.requests:
            return E_NO_PEER, 0
        live = self.live_ports.now(r)
        if yes and live:
            return self.live_ports.move(r, hid, r.requests[hid], live)
        if yes and r.playing:
            return self.host_start.busy(r), 0
        seat = r.requests.pop(hid)
        if yes:
            who = self.who_plays.cannot_sit(r, hid, seat)
            if who:
                return self.who_plays.refuse_seat(r, who), 0
            self.seating.move(r, hid, seat)
        self.changed(r, "%s P%d for %s" % ("gave" if yes else "ignored", seat + 1, self.name_of(hid, r)))
        return 0, 0

    def kick(self, hid):
        """Host: take a member out of the room (it can join again)."""
        r, err = self.hosted()
        if err:
            return err, 0
        if hid == self.L.hid or hid not in r.members:
            return E_SEAT, 0
        if r.phase == PH_PLAYING:
            return E_PLAYING, 0
        name = self.name_of(hid, r)
        self.remove(r, hid, "the host removed %s" % name, news="%s removed %s from the room" % (
            self.name_of(self.L.hid), name))
        return 0, 0

    def set_ready(self, yes=True):
        """Say we are ready (or not) for the room's next game: every member sees it; Start does not wait for it."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return self.mark_ready(r, self.L.hid, yes), 0
        return self.messages.ask(r, RQ_READY if yes else RQ_UNREADY), 0

    def mark_ready(self, r, hid, yes):
        """Host: hid is ready (or not); refused while a start loads or the game plays."""
        if self.host_start.busy(r):
            return self.host_start.busy(r)
        if yes == (hid in r.ready):
            return 0
        if yes and self.L.versions.lacks(r, hid):
            return self.who_plays.refuse_seat(r, (hid, G_RAM4))
        if yes:
            r.ready.append(hid)
        else:
            r.ready.remove(hid)
        self.changed(r, "%s %s" % (self.name_of(hid, r), "is ready" if yes else "is not ready"))
        return 0

    def wait(self, yes=True):
        """Join (or leave) the room's wait line: the next game's free seats go to it."""
        r = self.room()
        if r is None:
            return E_NO_ROOM, 0
        if r.host == self.L.hid:
            return self.seating.wait(r, self.L.hid, yes), 0
        return self.messages.ask(r, RQ_WAIT if yes else RQ_UNWAIT), 0

    def do(self, op, **kw):
        """The actions by name, for the Saturn and the browser companion."""
        fn = {"create": self.create, "join": self.join, "leave": self.leave, "invite": self.invite,
              "answer": self.answer, "game": self.set_game, "private": self.set_private, "delay": self.set_delay_mode,
              "seat": self.seat,
              "request": self.request, "grant": self.grant, "start": self.host_start.press, "decide": self.host_start.decide,
              "end": self.our_start.end_game, "kick": self.kick, "switch": self.our_start.switch, "wait": self.wait}[op]
        return fn(**kw)

    def leave_all(self, why):
        if self.mine is not None:
            log.info("leaving our room: %s", why)
            self.leave()

    # -- what a player sees --


