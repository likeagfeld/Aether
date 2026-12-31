class Presence:
    """Our own Saturn as the others see it: here or away, idle, loading a disc, on its way back from a game; and how long
    its place is kept meanwhile."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.online = True              # the player's ONLINE choice
        self.here = False               # it is on the helper call: in the switchboard or a relayed game
        self.ever_here = False
        self.absent_since = links.clock()
        self.last_touch = links.clock()
        self.touch_counts = True        # False for a Saturn that cannot say it was touched (idle never applies)
        self.idle_left = self.gone_left = False
        self.loading = False            # we sent a load_core; the next HELLO ends it
        self.returning = False          # it left its game for the room: held as loading, shown returning
        self.returning_until = None
        self.reconnecting = False       # it went away unexpectedly while in a room (no BYE, LOADING or leave)
        self.said_bye = False           # it said BYE on this call: its going away is deliberate
        self.slow_back = False          # it is in a game (its GO), or on a disc with no menu: a reset there says nothing
        self.hold_said = False

    def set_here(self, present):
        """Our Saturn is (or is no longer) on the helper call and in the switchboard or a relayed game."""
        if present == self.here:
            return
        now = self.L.clock()
        self.here = present
        if present:
            self.ever_here, self.absent_since, self.gone_left = True, None, False
            self.reconnecting = self.said_bye = False
        else:
            self.absent_since, self.hold_said = now, False
            self.reconnecting = not (self.said_bye or self.loading or self.returning)
        self.L.chores_t = 0.0
        log.info("our Saturn is %s", "here" if present else "away")
        self.L.partner.update_ready(quiet=True)
        self.L._info_all()

    def held_away(self):
        """Our Saturn's call dropped unexpectedly, or it left a game, and we are still in its room: held for it to call back."""
        return (self.reconnecting or self.returning) and not self.here and self.L.rooms.mine is not None

    def away_hold_s(self):
        """How long our away Saturn keeps its room, seat and place in the lobby."""
        return LOAD_HOLD_S if self.loading or self.returning or (self.held_away() and self.slow_back) else GONE_LEAVE_S

    def away_said(self):
        """Held away for too long: told to peers, left out of starts and of the host's place."""
        late = RETURN_SAY_S if self.returning else RECONNECT_SAY_S
        return (self.held_away() and self.absent_since is not None and
                self.L.clock() - self.absent_since >= late)

    def set_returning(self, on):
        if on:
            self.returning_until = self.L.clock() + LOAD_HOLD_S
        if on != self.returning:
            self.returning = on
            log.info("our Saturn %s", "left its game for the room: room, seat and lobby held %.0f s" % LOAD_HOLD_S
                     if on else "is back from its game")
            self.L._info_all()

    def touch(self):
        self.last_touch = self.L.clock()
        if self.idle_left:
            self.idle_left = False
            log.info("our Saturn was touched: back to the lobby")

    def set_online(self, on):
        if on == self.online:
            return
        self.online = on
        if on:
            self.idle_left = self.gone_left = False
        log.info("the player went %s", "online" if on else "offline")

    def where(self):
        where = self.L.local["where"]
        if self.L.lobby.on and where == W_SWITCHBOARD and not self.here:
            return W_AWAY
        return where

    def absent_s(self):
        if not self.ever_here:
            return ABSENT_NEVER
        if self.here or self.absent_since is None:
            return 0
        return min(ABSENT_NEVER - 1, int(self.L.clock() - self.absent_since))


