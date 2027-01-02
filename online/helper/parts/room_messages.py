class RoomMessages:
    """A room between helpers: its host sends it to everybody (D_ROOM), its members ask the host (D_ROOM_REQ), who may
    refuse (D_ROOM_NO). Whose word counts when a host leaves is decided here."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links
        self.next_send = 0.0
        self.joining = None             # (rid, until): the room we asked to join or just joined; no other may take us
        self.asked_until = {}                # helper id -> until when its D_ROOM_NO answers a request of ours

    def send(self, r, to=None):
        body = room_pack(r, self.L.clock())
        self.L.versions.send(self.L.clock(), to, again=True)    # first: a guest judges the room's game by it
        for p in ([to] if to else self.L.peers.values()):
            if p.state == "linked" and p.sess and p.ver >= ROOMS_HELPER_VERSION:
                self.L._send(D_ROOM, body, p)
        if to is None:
            self.next_send = self.L.clock() + ROOM_S

    def on_request(self, p, body):
        if len(body) < 6:
            return
        rid, op, a = struct.unpack(">IBB", body[:6])
        r = self.rooms.by_id.get(rid)
        if r is None or r.host != self.L.hid or r.closed:
            if op != RQ_LEAVE:
                self._refuse(p, rid, op, E_NO_ROOM)
            return
        if op == RQ_ASK:
            if self.L.clock() - p.room_told >= LEAVE_AGAIN_S:
                p.room_told = self.L.clock()
                self.send(r, to=p)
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
                return self._refuse(p, rid, op, E_PRIVATE)
            if r.phase in (PH_LOADING, PH_WAITING):
                return self._refuse(p, rid, op, self.rooms.host_start.busy(r))
            if len(r.members) >= game_members(r.title, r.game):
                return self._refuse(p, rid, op, E_FULL)
            invited = p.hid in r.invites
            self.L.versions.forget(p.hid)
            if len(body) == 6 and self.L.versions.rows(r.game):
                self.L.versions.no_answer(r, p.hid)     # an older helper
            # while the game runs: in as a watcher, not into that game; a seat or the line for the next one
            self.rooms.add(r, p.hid, watch=bool(a) or r.phase == PH_PLAYING)
            did = "accepted the invite" if invited else "joined the room"
            self.rooms.say(r, "%s %s" % (self.rooms.name_of(p.hid, r), did))
            self.rooms.changed(r, "%s joined%s" % (p.label(), " (invited)" if invited else ""))
        elif op == RQ_DECLINE:
            if p.hid in r.invites:
                r.invites.remove(p.hid)
                self.L.news.tell("%s declined the invite" % self.rooms.name_of(p.hid, r))
                self.rooms.changed(r, "%s declined the invite" % p.label())
        elif not member:
            if op != RQ_LEAVE:
                self._refuse(p, rid, op, E_NO_ROOM)
        elif op == RQ_LEAVE:
            self.rooms.remove(r, p.hid, "%s left" % p.label())
        elif op in (RQ_WAIT, RQ_UNWAIT):
            err = self.rooms.seating.wait(r, p.hid, op == RQ_WAIT)
            if err:
                self._refuse(p, rid, op, err)
        elif op in (RQ_READY, RQ_UNREADY):
            err = self.rooms.mark_ready(r, p.hid, op == RQ_READY)
            if err:
                self._refuse(p, rid, op, err)
        elif op == RQ_CANNOT:
            self.rooms.host_start.cannot_load(r, p.hid, a)
        elif r.playing and op in (RQ_TAKE, RQ_DETACH):
            self._refuse(p, rid, op, self.rooms.host_start.busy(r))
        elif op == RQ_TAKE:
            if a >= len(r.seats) or (r.seats[a] and r.seats[a][0] != p.hid):
                return self._refuse(p, rid, op, E_SEAT)
            who = self.rooms.who_plays.cannot_sit(r, p.hid, a)
            if who:
                return self._refuse(p, rid, op, self.rooms.who_plays.refuse_seat(r, who))
            self.rooms.seating.move(r, p.hid, a)
            r.requests.pop(p.hid, None)
            self.rooms.changed(r, "%s took P%d" % (p.label(), a + 1))
        elif op == RQ_DETACH:
            self.rooms.seating.move(r, p.hid, None)
            self.rooms.changed(r, "%s watches" % p.label())
        elif op == RQ_REQUEST:
            if a == SEAT_NONE:
                r.requests.pop(p.hid, None)
            elif a < len(r.seats):
                r.requests[p.hid] = a
            else:
                return self._refuse(p, rid, op, E_SEAT)
            self.rooms.changed(r, "%s asks for %s" % (p.label(), "P%d" % (a + 1) if a != SEAT_NONE else "nothing"))

    def on_room(self, p, body):
        now = self.L.clock()
        r = room_unpack(body, now)
        if r is None:
            return
        old = self.rooms.by_id.get(r.rid)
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
                                                     self.rooms.linked(r.host)):
            return                      # handed on only to a member we could hear it from
        if r.host == me and self.rooms.mine != r.rid:
            return
        if me in r.members and self.rooms.mine != r.rid and not self._asked_in(r.rid, now):
            self._not_in(r, p, old)
        if self.rooms.mine == r.rid and old is not None:
            if r.news[0] != old.news[0] and r.news[1]:
                self.L.news.tell(*self._to_us(r))
            elif r.host != old.host and r.host != me:
                self.L.news.tell("%s is gone - %s is the host now" % (self.rooms.name_of(old.host, old),
                                                                      self.rooms.name_of(r.host, r)))
        cur = self.rooms.our_start.current
        if r.ended and old is not None and old.ended != r.ended and cur and cur[:2] == (r.rid, r.ended):
            # the room may already carry the next start (a switch): end the one we are in
            self.rooms.our_start.end_here(dict(sid=cur[3], game=cur[2], kind=0, stamp=cur[1]),
                                          "the host ended the game")
        if old is not None and old.host == me and p.hid != me:
            log.info("room %08X: %s holds it now", r.rid, p.label())
        if r.closed:
            self.rooms.forget(r.rid)
            if self.rooms.mine == r.rid:
                self.rooms.mine = None
                self.rooms.note = (E_NO_ROOM, now + ROOM_NOTE_S)
                log.info("room %08X closed", r.rid)
            if self.rooms.our_start.current and self.rooms.our_start.current[0] == r.rid:
                self.rooms.our_start.end("the room closed")
            return
        r.away = {h for h in r.members if self.rooms.reconnecting(h)}    # a member made host does not say it again
        if old is not None:
            r.start_t = old.start_t if old.stamp == r.stamp else now
        elif r.start:
            r.start_t = now
        if old is None or old.host != r.host:
            self._cap(r.host, r.rid)
        if me in r.members and (old is None or old.game != r.game):
            self.L.file_ids(r.game, fresh=True)
        self.rooms.by_id[r.rid] = r
        if me not in r.invites:
            self.rooms.declined.discard(r.rid)
        if me in r.members:
            if self.rooms.mine not in (None, r.rid):
                self.rooms.leave()
            if self.rooms.mine != r.rid:
                log.info("in room %08X (host %s)", r.rid, p.label())
            self.rooms.mine = r.rid           # joining stands: ROOMs from before the join may still say we are out
        elif self.rooms.mine == r.rid:
            self.rooms.mine = None
            log.info("no longer in room %08X", r.rid)
        cur = self.rooms.our_start.current
        if cur and cur[0] == r.rid:
            st = r.start
            if self.rooms.mine != r.rid or st is None or st["stamp"] != cur[1] or \
                    me not in self.rooms.start_loading.included(st):
                self.rooms.our_start.end("no longer in that start", back=self.rooms.mine == r.rid)
            elif r.phase == PH_IDLE:
                self.rooms.our_start.end("the game is over" if old is not None and old.phase == PH_PLAYING else
                                         "the host cancelled the start", back=True)
            else:
                self.rooms.our_start.sync(st)
        self.rooms.our_start.follow(r)

    def on_refusal(self, p, body):
        if len(body) >= 6 and body[4] == RQ_ASK:
            r = self.rooms.by_id.get(struct.unpack(">I", body[:4])[0])
            if r is not None and r.host == p.hid:
                r.denied = self.L.clock()
            return
        if len(body) >= 6 and self.L.clock() < self.asked_until.get(p.hid, 0.0):
            rid, op, code = struct.unpack(">IBB", body[:6])
            r = self.rooms.by_id.get(rid)
            if op == RQ_JOIN and self.joining and self.joining[0] == rid and r is not None and r.host == p.hid:
                self.joining = None
            self.rooms.note = (code, self.L.clock() + ROOM_NOTE_S)
            if code == E_DISC and r is not None and self.L.versions.gate(r, self.L.hid):
                self.L.news.tell(*self.L.versions.own_line(r, self.L.versions.gate(r, self.L.hid)))
            log.info("room %08X: %s refused request %d (error %d)", rid, p.label(), op, code)

    def _refuse(self, p, rid, op, code):
        for _ in range(2):
            self.L._send(D_ROOM_NO, struct.pack(">IBB", rid, op, code), p)

    def ask(self, r, op, a=0):
        p = self.L.peers.get(r.host)
        if p is None or not p.sess:
            return E_NO_PEER
        body = struct.pack(">IBB", r.rid, op, a) + self.L.versions.trailer(r.game)
        for _ in range(3):
            self.L._send(D_ROOM_REQ, body, p)
        now = self.L.clock()
        self.asked_until = {h: t for h, t in self.asked_until.items() if t > now}
        self.asked_until[p.hid] = now + ROOM_NOTE_S
        return 0

    def _to_us(self, r):
        """The room's news as our player reads it: what it says keeps us from a seat, in our own words."""
        me, why = self.L.local["name"], self.L.versions.gate(r, self.L.hid)
        said = r.news[1].replace(r.names.get(self.L.hid) or me, me, 1)      # its helper may add id bytes to our name
        if why > 0 and said == self.L.versions.line(r, {self.L.hid: why}, False)[1]:
            return self.L.versions.own_line(r, why)
        return r.news[1], None

    def _follows(self, old, hid, now):
        """hid may say it hosts old now: old's host is gone for us too (as tick judges it) and hid is next in line."""
        return not (old.host == self.L.hid or self.host_here(old, now)) and self.rooms.next_host(old) == hid

    def host_here(self, r, now):
        """Another's room still has its host. The room may be lost on its way for ROOM_LOST_S and more while all else
        arrives: our own ends only once its host is silent altogether, or has said since that it holds it no more."""
        p = self.L.peers.get(r.host)
        if p is None or p.state != "linked":
            return False
        return now - r.heard < ROOM_LOST_S or (r.rid == self.rooms.mine and r.denied < r.heard and
                                               now - p.last_rx < ROOM_LOST_S)

    def ask_for_room(self, r, now):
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

    def _cap(self, hid, rid):
        """Before rid becomes hid's room here: hid's rooms heard longest ago go, down to ROOMS_PER_HOST with it."""
        keep = (rid, self.rooms.mine, self.joining[0] if self.joining else None)
        theirs = sorted((r for r in self.rooms.by_id.values() if r.host == hid and r.rid not in keep),
                        key=lambda r: r.heard)
        for r in theirs[:max(0, len(theirs) - (ROOMS_PER_HOST - 1))]:
            self.rooms.forget(r.rid)


