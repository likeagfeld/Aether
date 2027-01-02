class RoomUpkeep:
    """What rooms need every pass: a hosted room's start goes on and lost members leave it, a guest notices that the
    host is gone and who takes over, and the state file knows whether we are in one."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.no_games_told = None       # (room, its game, why) when our player was last told why it sits out
        self.in_file = (False, 0.0)     # (the state file says we are in a room, when it last said so)

    def tick(self, now):
        for r in list(self.rooms.by_id.values()):
            if r.host == self.L.hid:
                self._host_turn(r, now)
            else:
                self._guest_turn(r, now)
        r = self.rooms.room()
        self.L.versions.tick(r)
        self.L.versions.send(now)
        self.rooms.who_plays.tell_gate(r)
        r = self.rooms.room()
        why = self.L.lists.no_games(self.L.hid) if r is not None else 0
        none = (r.rid, r.game, why) if why else None
        if none and none != self.no_games_told:
            self.L.news.tell(self.rooms.who_plays.why_me())
        self.no_games_told = none
        live = {(r.rid, r.start["stamp"]) for r in self.rooms.by_id.values() if r.start and r.phase != PH_IDLE}
        self.L.played = {k for k in self.L.played if k[:2] in live}
        if self.rooms.our_start.mate and not self.L.partner.want:
            self.rooms.our_start.mate = None
        if self.rooms.asked:
            self.rooms._watch_ask(now)
        kept, t = self.in_file
        if (self.rooms.room() is not None) != kept or (kept and self.L.wall() - t >= ROOM_KEEP_S):
            self.in_file = (self.rooms.room() is not None, self.L.wall())
            self.L.known.save()

    def _host_turn(self, r, now):
        """A room we host: who left, the countdown's end, the start's next step, and the room sent to everybody."""
        for h in [h for h in r.members if h != self.L.hid]:
            p = self.L.peers.get(h)
            if (p is None or p.state == "gone" or p.lflags & L_LEFT or
                    (p.state == "lost" and now - p.since >= ROOM_LOST_S)):
                why = "left the lobby" if p and p.lflags & L_LEFT else "is gone"
                self.rooms.remove(r, h, "%s %s" % (self.rooms.name_of(h, r), why))
        if r.rid not in self.rooms.by_id:
            return
        r.invites = [h for h in r.invites if self.rooms.linked(h)]
        if self.rooms.who_plays.note_gate(r) | self.rooms.seating.sit_out(r) | self.rooms.game_settings.restore(r):
            self.rooms.changed(r)
        over = r.count_end is not None and now >= r.count_end and not self.rooms.host_start.host_left(r)
        if over:
            for h in r.members:
                self.L.lists.end_wait(h)
        due = [s[0] for s in r.seats[:self.rooms.seating.used(r)]
               if s and self.rooms.can_play(s[0]) and self.L.lists.due(s[0])]
        wait = self.rooms.who_plays.unchecked(r)
        if over and (due or wait) and not r.count_late:
            r.count_late = True
            line, short = self.rooms.who_plays.who_lacks(r, due, r.title, r.game) \
                if due else self.L.versions.line(r, wait, True)
            self.rooms.say(r, short, me_too=False)
            self.L.news.tell(line, short)
            self.rooms.changed(r)
        if over and not due and not wait:       # a list, or which disc a player has, on its way holds the count
            err, _ = self.rooms.host_start.begin(r)  # the countdown ended: the load starts now
            if err:
                r.count_end = None
                if err == E_NOBODY:
                    self.rooms.say(r, "The start stopped: nobody to play")
                self.rooms.changed(r, "the countdown ended but the start could not (error %d)" % err)
            if r.rid not in self.rooms.by_id:
                return
        if self._say_away(r):
            self.rooms.changed(r)
        before = (dict(r.mflags), r.phase)
        self.rooms.host_start.step(r, now)
        self.rooms.refresh_flags(r)
        if (dict(r.mflags), r.phase) != before:
            r.ver += 1
            self.rooms.messages.send(r)
        elif now >= self.rooms.messages.next_send:
            self.rooms.messages.send(r)

    def _guest_turn(self, r, now):
        """Somebody else's room: it goes when its host is gone, but ours goes on with its next host."""
        ls = self.L.ls
        loading = r.phase in (PH_LOADING, PH_WAITING)
        if loading and r.start and ls is not None and ls.active and ls.sid == r.start["sid"]:
            r.phase, r.playing = PH_PLAYING, True       # our own game runs, though no room has said so yet
        cur = self.rooms.our_start.current
        if cur and cur[0] == r.rid and r.phase in (PH_LOADING, PH_WAITING) and r.expires is not None and \
                now >= r.expires + ROOM_LOST_S:
            self.rooms.our_start.end("the start lapsed", back=True)
        if self.rooms.messages.host_here(r, now):
            if r.rid == self.rooms.mine:
                self.rooms.messages.ask_for_room(r, now)
            return
        if r.rid != self.rooms.mine:
            self.rooms.forget(r.rid)
            return
        r.passed[r.host] = r.passed.get(r.host, 0) + 1
        nxt = self.rooms.next_host(r)
        if nxt is None:
            self.rooms.forget(r.rid)
            self.rooms.mine = None
            if self.rooms.our_start.current and self.rooms.our_start.current[0] == r.rid:
                self.rooms.our_start.end("the room's host is gone")
            return
        self._next_host_takes(r, nxt, now)

    def _next_host_takes(self, r, nxt, now):
        old = r.host
        r.heard = now
        r.host = nxt
        self.L.news.tell("%s is gone - %s the host now" % (self.rooms.name_of(old, r),
                                                           "you are" if r.host == self.L.hid else
                                                           self.rooms.name_of(r.host, r) + " is"))
        if r.host == self.L.hid:
            self._take_over(r, old)

    def _take_over(self, r, old):
        """We are the room's host now, old is gone: its start is cancelled, and its game ends if old was in it."""
        log.info("room %08X: the host %s is gone; we are the host now", r.rid, self.rooms.name_of(old, r))
        r.passed = {}
        r.members = [h for h in r.members if h != old]
        r.seats = [s if not s or s[0] != old else None for s in r.seats]
        r.requests.pop(old, None)
        r.count_end = None      # the old host's countdown: the new host starts again
        if r.phase in (PH_LOADING, PH_WAITING):
            self.rooms.host_start.cancel(r, "the host is gone", send=False)
        st = r.start if r.phase == PH_PLAYING else None
        if st and st["kind"] != K_LOCKSTEP and old not in st["plays"]:
            st = None           # a relay game the host only watched runs on between its two seats
        if st:                  # its game ends for everyone
            r.ended = st["stamp"]
            self.rooms.say(r, "%s is gone - game over, %s hosts" % (
                self.rooms.name_of(old, r), self.rooms.name_of(self.L.hid)), me_too=False)
            self.rooms.host_start.set_phase(r, PH_IDLE, "the host is gone: its game is over")
        self.rooms.seating.fill(r)
        self.rooms.changed(r)
        if st:
            self.rooms.our_start.end_here(st, "the room's host is gone")
            for _ in range(2):
                self.rooms.messages.send(r)

    def _say_away(self, r):
        """Host: the room hears who is reconnecting and who is back. True when it was told something."""
        away = {h for h in r.members if self.rooms.reconnecting(h)}
        gone = [h for h in r.members if h in away and h not in r.away]
        back = [h for h in r.members if h in r.away and h not in away]
        r.away = away
        if not gone and not back:
            return False
        def line(named):
            parts = []
            for hs, verb in ((back, "back"), (gone, "reconnecting...")):
                names = [self.rooms.name_of(h, r) for h in hs]
                if len(names) == 1:
                    parts.append("%s is %s" % (names[0], verb))
                elif names:
                    who = ", ".join(names[:-1]) + " and " + names[-1] if named else "%d players" % len(names)
                    parts.append("%s are %s" % (who, verb))
            return ", ".join(parts)
        text = line(True)               # one news slot: every member that changed this tick is in the one line
        text = text if len(text) <= NEWS_MAX else line(False)
        self.rooms.say(r, text, me_too=any(h != self.L.hid for h in gone + back))
        return True

    def restarted(self, was):
        """This helper started while its state file says its player was in a room: the room did not come with it
        (234599a69). They are told on the page, by the room program's news and by the menu's note."""
        if was is None or not 0 <= self.L.wall() - was <= RESTART_SAY_S:
            return
        self.in_file = (True, was)      # the next tick writes the file without the room
        self.L.news.held = True
        self.rooms.note = (E_RESTARTED, float("inf"))
        self.L.news.tell("This helper restarted, so you are no longer in your room. Join it again from the rooms list.",
                         "Helper restarted: join the room again")


