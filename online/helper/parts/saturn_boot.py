class SaturnBoot:
    """Our own Saturn from the START it is given to its game's first run: its GO, its signs of life, and its disc loaded
    once more when nothing comes."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L
        self.reset()

    def reset(self):
        self.pending = None             # START body for our Saturn's next POLL
        self.start_body = None          # as first made: given again after the boot retry (reattach)
        self.go_t = None
        self.retry = None               # when its disc was loaded again (LS_BOOT_RETRY_S)
        self.alive_t = None             # the session's start, its GO or its reload (bytes from it: feed.last_rx)
        self.reload_sent = False        # a Satiator's switchboard was sent its LOAD (once)

    def go(self, game):
        if not self.pending or game != self.ls.game:
            return False
        self.pending, self.ls.active = None, True
        self.go_t = self.alive_t = self.L.clock()
        self.ls.session_log.mark = (self.go_t, 0, 0, 0)
        L = self.L
        if self.ls.rcfg and L.partner.want == game:
            L.partner.want_done_t = max(L.partner.want_t, L.partner.want_done_t)
            L.partner.forget_pick()    # the room's start is used up
        log.info("lockstep %08X: our Saturn said GO", self.ls.sid)
        self.L.set_local(where=W_PLAYING, partner=self.ls.host_hid if not self.ls.host else self.L.hid)
        return True

    def alive_at(self):
        """When our Saturn last showed life in this session: the session's start, its GO, a reload, any byte from it."""
        return max(self.alive_t, self.ls.feed.last_rx) if self.ls.feed is not None else self.alive_t

    def not_taken(self, now):
        """Why we stop waiting for our Saturn to take the START, or None. After the boot retry it reloads or is reset and
        calls back: the host's no-show rule. Else its save's transfer (#20) isn't counted, within a bound."""
        if not self.pending:
            return None
        since, limit = (max(self.ls.t0, self.L.save_t), LS_PENDING_S) if self.retry is None else \
            (self.retry, LS_NO_SHOW_S)
        if now - since >= limit:
            return "our Saturn did not take the START in %.0f s" % limit
        if self.retry is None and now - self.ls.t0 >= LS_SAVE_START_S:
            return "our Saturn did not take the START in %.0f s of save transfers" % LS_SAVE_START_S
        return None

    def check(self, now):
        """Our Saturn's game has sent no run and our Saturn no byte for LS_BOOT_RETRY_S since its GO: load its disc
        again, once."""
        if not self.ls.active or self.ls.feed.run >= 0 or self.retry is not None or \
                now - self.alive_at() < LS_BOOT_RETRY_S:
            return
        self.retry = now
        how = self.L.retry_boot(self.ls.game)
        if how == "load_core":          # a Satiator's LOAD waits for its call back, which is life when it comes
            self.alive_t = now
        log.info("lockstep %08X: our Saturn's game sent no run and our Saturn nothing in %.0f s; %s", self.ls.sid,
                 LS_BOOT_RETRY_S, "its disc loads again (%s)" % how if how else "nothing here can load its disc again")

    def saturn_spoke(self):
        """A frame from our Saturn on the helper call (its menu or switchboard calling back) is life."""
        if self.ls.sid is not None and self.alive_t is not None:
            self.alive_t = max(self.alive_t, self.L.clock())

    def reattach(self):
        """Our Saturn is back on the call (HELLO, or its call ended) after the boot retry, its game never having run:
        a seat's session waits for it with START again. False otherwise (the caller ends the session as before)."""
        if self.ls.sid is None or self.ls.host or self.retry is None or self.ls.feed.run >= 0 or \
                self.ls.seat_pads.solo or self.ls.leaving.stop is not None:
            return False
        if self.ls.active:
            log.info("lockstep %08X: our Saturn is back before its game ran: START again on its next POLL", self.ls.sid)
        self.pending, self.ls.active, self.ls.t0 = self.start_body, False, self.L.clock()
        return True

    def reloading(self):
        """The game our Saturn must boot again after the boot retry (a LOAD for a Satiator), else 0."""
        return self.ls.game if self.ls.sid is not None and self.retry is not None and self.pending else 0


