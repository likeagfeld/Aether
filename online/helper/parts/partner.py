class Partner:
    """Asking another player to play: one partner at a time, then either picks a game and both load and start it. Here are
    the ask, the pick (want) and who is ready."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.asked = None               # the helper id our player asked to play, or whose ask it accepted
        self.want, self.want_t, self.want_done_t, self.want_until = 0, 0, 0, None
        self.want_picked = False        # want came from a pick (the partner loads it), not an old Saturn's READY
        self.want_launch = False        # this helper is loading the wanted disc
        self.ready_for = None           # the one peer (helper id) our Saturn chose to start with
        self.epoch = 0
        self.go_sent = None             # (key, nonce, next send) while both sides look ready

    def used_up(self, theirs=0):
        """The pick has done its work: it is forgotten, and no pick up to its time (or the partner's) is taken again."""
        self.want_done_t = max(self.want_t, theirs, self.want_done_t)
        self.forget_pick()

    def forget_pick(self):
        self.want, self.want_until, self.want_launch = 0, None, False

    def forget(self):
        self.asked = None
        self.forget_pick()

    def peer(self):
        """The other seat of the relay game our room is starting, else the peer we asked that asked us back."""
        if self.L.rooms.our_start.mate is not None and self.want:
            p = self.L.peers.get(self.L.rooms.our_start.mate)
            return p if p is not None and p.state == "linked" else None
        p = self.L.peers.get(self.asked) if self.asked else None
        return p if p is not None and p.state == "linked" and p.ask == self.L.hid else None

    def ask(self, idx):
        """Ask p to play, or accept p's ask. 0 or the E_ code."""
        p = self.L._peer_by_idx(idx)
        if p is None or p.state != "linked" or p.lflags & L_LEFT:
            return E_NO_PEER
        if self.L.relay.patch:
            return E_BUSY
        if self.asked != p.hid:
            self._set_asked(p.hid, "asked %s to play" % p.label() if p.ask != self.L.hid else
                          "accepted %s's ask" % p.label())
        p.hide_ask = False
        return 0

    def _set_asked(self, hid, why):
        self.asked = hid
        self.forget_pick()
        if why:
            log.info(why)
        self.update_ready()
        self.L._info_all()

    def decline(self, idx):
        p = self.L._peer_by_idx(idx)
        if p is None:
            return E_NO_PEER
        if p.state == "linked":
            for _ in range(3):
                self.L._send(D_DECLINE, b"", p)
        p.hide_ask = True
        log.info("declined %s's ask", p.label())
        if self.asked == p.hid:
            self._set_asked(None, None)
        return 0

    def on_decline(self, p):
        if self.asked != p.hid:
            return
        p.declined_until = self.L.clock() + DECLINED_S
        self._set_asked(None, "%s declined" % p.label())

    def pick(self, game):
        """Our player picked game to play with the partner: both systems load it, then start it."""
        p = self.peer()
        if p is None:
            return E_NOT_PARTNER
        if self.L.relay.patch:
            return E_BUSY
        self.want_t = max(self.want_t, p.want_t, self.want_done_t) + 1
        self.want, self.want_until, self.want_launch, self.want_picked = game, self.L.clock() + WANT_S, False, True
        log.info("picked %08X to play with %s (pick %d)", game, p.label(), self.want_t)
        self.update_ready()
        self.L._info_all()
        return 0

    def drop(self, why):
        """The pending start ends here (our client cannot load it); the same pick is never adopted again."""
        if not self.want:
            return
        p = self.peer()
        self.want_done_t = max(self.want_t, p.want_t if p else 0, self.want_done_t)
        log.info("pick %08X dropped: %s", self.want, why)
        self.forget_pick()
        self.update_ready()
        self.L._info_all()

    def adopt(self, p):
        if (p is not self.peer() or not p.want or p.want == self.want or p.want_t <= self.want_done_t or
                (p.want_t, p.hid) <= (self.want_t, self.L.hid)):
            return
        self.want, self.want_t, self.want_picked = p.want, p.want_t, True
        self.want_until, self.want_launch = self.L.clock() + WANT_S, False
        log.info("%s picked %08X to play with us", p.label(), p.want)
        self.L.on_want(p.want)

    def _target(self):
        """The peer the latch may start our current game with now, or None."""
        p = self.peer()
        g, L = self.L.local["game"], self.L.local
        if p is None or self.L.relay.patch or not g or L["where"] != W_SWITCHBOARD or \
                (self.L.lobby.on and not self.L.presence.here):
            return None
        if p.members is None:           # an older helper: its READY is for its own game
            return p.hid if p.game == g and self.want in (0, g) else None
        return p.hid if self.want == g else None

    def update_ready(self, quiet=False):
        if self.L.relay.patch:
            return                      # a start is agreed: ready stays as the peer saw it until our GO
        t = self._target()
        if t == self.ready_for:
            return
        self.ready_for = t
        self.epoch += 1
        self.go_sent = None
        if t is not None:
            log.info("ready to start %08X with %s (epoch %d)", self.L.local["game"], self.L.peers[t].label(),
                     self.epoch)
        if not quiet:
            self.L._info_all()
        self.L.relay.try_match()

    def ready(self, idx, game):
        """A Saturn before version 5: ask p and pick our current game in one step. 0, or the E_ code."""
        p = self.L._peer_by_idx(idx)
        if p is None or p.state != "linked":
            return E_NO_PEER
        if game != self.L.local["game"]:
            return E_OTHER_GAME
        if self.L.relay.patch:
            return E_BUSY
        if self.asked != p.hid or self.want != game:
            self.asked = p.hid
            self.want, self.want_until, self.want_launch, self.want_picked = game, None, False, False
            log.info("READY for %s in %08X", p.label(), game)
            self.update_ready()
            self.L._info_all()
        self.L.relay.try_match()
        return 0

    def unready(self):
        if self.L.relay.patch:
            return E_BUSY
        if self.asked is not None:
            log.info("ask cancelled")
        self._set_asked(None, None)
        self.clear_ready("UNREADY")
        return 0

    def clear_ready(self, why, forget=False):
        """A pending start ends (MY_GAME, HELLO, UNREADY, call end); forget: the ask and pick go too (a Saturn
        before version 5, whose READY was for one game)."""
        if self.L.relay.patch and not self.L.relay.patch.active:
            self.L.relay.end(why)
        if forget and (self.asked or self.want):
            log.info("ready cleared (%s)", why)
            self.forget()
        elif self.ready_for is not None:
            log.info("ready cleared (%s)", why)
        self.ready_for = None
        self.go_sent = None
        self.epoch += 1
        self.update_ready(quiet=True)
        self.L._info_all()

    def they_ready(self, p):
        """p chose to start its game with us, or is already in that game with us."""
        if p.state != "linked":
            return False
        return (p.where == W_SWITCHBOARD and self.L.hid in p.ready_for) or \
            (p.where == W_PLAYING and p.partner == self.L.hid)

    def tick(self, now):
        if self.want and self.want_until is not None and now >= self.want_until:
            log.info("pick %08X expired: both systems did not reach it in %.0f s", self.want, WANT_S)
            self.forget_pick()
            self.update_ready()


