class OurStart:
    """Our own console's part in its room's game: it goes in with a start, follows its changes, and comes out at its
    end, by the host's word, or for another game."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.done = {}                  # rid -> the start stamp we acted on
        self.mate = None                # the other seat of a relay game this room started
        self.current = None                 # (rid, stamp, game, sid): the start we are in, until it ends here
        self.switching = None           # (rid, game): we host it and every console is leaving its game for this one
        self.on_start = lambda game: None
        self.on_unstart = lambda game: None

    def follow(self, r):
        st = r.start
        if not st or r.phase not in (PH_LOADING, PH_WAITING) or self.done.get(r.rid) == st["stamp"]:
            return
        me = self.L.hid
        if me in self.rooms.start_loading.included(st) and self.L.hid != r.host:
            old = self.L.versions.host_too_old(r)
            if old:
                return self.rooms.who_plays.leave_old_host(r)
            if old is None:
                return                  # nothing loads yet: its next D_ROOM is looked at again
        self.done[r.rid] = st["stamp"]
        if me in self.rooms.start_loading.included(st) and self.L.versions.lacks(r, me):    # its host does not know the need
            self.L.news.tell(*self.L.versions.own_line(r, G_RAM4))
            self.rooms.messages.ask(r, RQ_CANNOT, st["stamp"] & 0xFF)
            return
        if me not in st["plays"] and me not in st["watchers"]:
            self.L.lists.end_wait(me)
            if me in r.members and self.rooms.who_plays.why_me():
                self.L.news.tell(self.rooms.who_plays.why_me())
            elif me in r.members and not self.rooms.who_plays.has_game(me, st["game"]):
                self.L.news.tell(*self.L.versions._fit(*self.rooms.who_plays.our_lack(r)))
            return
        if self.current:
            self.end("a new start")
        self.L.versions.starting(st["game"])
        self.current = (r.rid, st["stamp"], st["game"], st["sid"])
        L = self.L
        now = L.clock()
        L.partner.want_t = max(L.partner.want_t, L.partner.want_done_t) + 1
        L.partner.want, L.partner.want_until, L.partner.want_launch, L.partner.want_picked = st["game"], now + WANT_S, False, True
        if st["kind"] == K_RELAY:
            self.mate = next((h for h in st["plays"] if h and h != me), None)
        else:
            if L.ls is None:
                L.ls = Lockstep(L)
            L.ls.session_start.configure(dict(st, t=now, dmode=r.dmode, fix=r.fix))
        seat = st["plays"].index(me) if me in st["plays"] else None
        log.info("room %08X starts %08X %s: %s", r.rid, st["game"], r.title,
                 "P%d of %d" % (seat + 1, len(st["plays"])) if seat is not None else "watching")
        L.discs.begin(r.rid, st["stamp"], st["game"], r.title,
                      [("P%d" % (i + 1), h) for i, h in enumerate(st["plays"]) if h] +
                      [("watching", h) for h in st["watchers"]])
        L.partner.update_ready()
        L._info_all()
        self.on_start(st["game"])

    def end(self, why, back=False):
        """Our part in the room's start ends: no pending START, session, pick or load is left to fire later. back: a
        console already on a listed game's disc returns to the room."""
        cur, self.current = self.current, None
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
            L.partner.used_up()
            L.partner.update_ready()
            L._info_all()
        self.mate = None
        self.on_unstart(game)
        if back and (L.has_menu() or L.versions.rows(game) and not L.rooms_client):     # a Lite disc's own screen is the room
            L.start_cancelled(game, why)

    def cannot_load(self):
        """Our Saturn cannot load the start's game: the room's host hears it."""
        r = self.rooms.room()
        if r is None or not self.current or self.current[0] != r.rid:
            return
        stamp = self.current[1] & 0xFF
        if r.host == self.L.hid:
            self.rooms.host_start.cannot_load(r, r.host, stamp)
        else:
            self.rooms.messages.ask(r, RQ_CANNOT, stamp)

    def came_back(self):
        """Our Saturn went to load the start's game and is on Aether's menu again, which asks its player nothing: a start
        of our room ends."""
        r = self.rooms.room()
        if r is not None and r.host == self.L.hid and r.phase in (PH_LOADING, PH_WAITING) and \
                self.current and self.current[:2] == (r.rid, r.start["stamp"]):
            self.rooms.say(r, "%s's disc did not load" % self.rooms.name_of(r.host, r))
            self.rooms.host_start.cancel(r, "our Saturn came back without the game")

    def sync(self, st):
        """The lockstep session a start set up follows the start's changes (a member left, the host said go)."""
        ls = self.L.ls
        if st and ls is not None and ls.rcfg is not None and ls.rcfg["sid"] == st["sid"]:
            ls.rcfg.update(plays=list(st["plays"]), watchers=list(st["watchers"]), go=bool(st.get("go")))

    def end_here(self, st, why):
        """The room's game ends on this console: its lockstep session or relay, and any start still pending."""
        L = self.L
        if st:
            if L.ls is not None and L.ls.sid is not None and L.ls.sid == st["sid"]:
                L.ls.leaving.back_to_room()             # our console is sent back, never left waiting in the game
                L.ls.leaving.on_release(why)
            elif st["kind"] != K_LOCKSTEP and L.relay.patch is not None and L.relay.patch.game == st["game"]:
                L.relay.end(why)
        if self.current and st and self.current[1] == st["stamp"]:
            self.end(why)

    def on_session_end(self, sid, why, news=None):
        """Our lockstep session ended: in a room we host, that game is over (or its start is). news: nobody played it
        any more, as the room is told."""
        r = self.rooms.room()
        if r is None or r.host != self.L.hid or not r.start or r.start["sid"] != sid:
            return
        if r.phase == PH_PLAYING:
            self.rooms.host_start.set_phase(r, PH_IDLE, "its game is over (%s)" % why)
            if news:
                self.rooms.say(r, news)
            elif not (self.switching and self.switching[0] == r.rid):
                self.rooms.say(r, "%s ended the game - back to the room" % self.rooms.name_of(self.L.hid), me_too=False)
            self.rooms.changed(r)
            if self.current and self.current[0] == r.rid:
                self.end("the game is over")
        elif r.phase in (PH_LOADING, PH_WAITING):
            if news:
                self.rooms.say(r, "The start stopped: nobody to play")
            self.rooms.host_start.cancel(r, why)

    def end_game(self):
        """Host: the room's game ends for everyone (a start that is loading, or counting down, is cancelled); they are
        back in the room."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        self.switching = None
        if r.count_end is not None and r.phase == PH_IDLE:  # an older disc's way to cancel: it has no DECIDE when idle
            return self.rooms.host_start.stop_count(r)
        name = self.rooms.name_of(self.L.hid)
        if r.phase in (PH_LOADING, PH_WAITING):
            self.rooms.host_start.say_cancelled(r)
            self.rooms.host_start.cancel(r, "the host cancelled it")
            return 0, 0
        if r.phase != PH_PLAYING:
            return 0, 0
        st = r.start
        r.ended = st["stamp"] if st else 0
        self.rooms.say(r, "%s ended the game - back to the room" % name, me_too=False)
        self.rooms.host_start.set_phase(r, PH_IDLE, "the host ended the game")
        self.rooms.changed(r)
        self.end_here(st, "the host ended the game")
        for _ in range(2):
            self.rooms.messages.send(r)
        return 0, 0

    def switch(self, game=0):
        """Host: every console in the room leaves its game and starts game (0: the room's game again). A lockstep game
        this helper hosts stops every console at one frame first; a relay game ends for everyone first."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        game = game or r.game
        if not game:
            return E_NO_GAME, 0
        L, st = self.L, r.start
        name = self.rooms.name_of(L.hid)
        title = r.title if game == r.game else (self.rooms.title_of(game) or L.view.title_for(game))
        lack, line, short = (self.rooms.who_plays.start_lacking(r, START_COUNT_S > 0) if game == r.game else
                             self.rooms.who_plays.lacking(r, game, title or "that game"))
        if lack:
            self.L.news.tell(line, short)
            return E_NOT_IN_GAME, lack
        if game != r.game and self.rooms.who_plays.too_many(r, game, title or ""):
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
                self.rooms.say(r, "%s %s" % (name, what), me_too=False)
                self.rooms.changed(r, "the host %s" % what)
                ls.leaving.stop_all(game, lambda rid=r.rid: self._switch_go(rid))
                return 0, 0
            self.end_game()
            self.rooms.say(r, "%s %s" % (name, what), me_too=False)
        elif r.phase in (PH_LOADING, PH_WAITING):
            self.rooms.say(r, "%s %s" % (name, what), me_too=False)
            self.rooms.host_start.cancel(r, "the host switches the game")
        self.switching = (r.rid, game)
        return self._switch_go(r.rid)

    def _switch_go(self, rid):
        """The switch's start: the room's game, then a start as the host's Start press makes."""
        sw, self.switching = self.switching, None
        r = self.rooms.room()
        if not sw or sw[0] != rid or r is None or r.rid != rid or r.host != self.L.hid:
            return E_NO_ROOM, 0
        if r.phase != PH_IDLE:
            self.rooms.host_start.set_phase(r, PH_IDLE, "the switch's game is over")
        if sw[1] != r.game:
            err, _ = self.rooms.set_game(sw[1])
            if err:
                return err, 0
        err, n = self.rooms.host_start.press()
        if err:
            log.info("room %08X: the switch to %08X did not start (error %d)", rid, sw[1], err)
        return err, n


