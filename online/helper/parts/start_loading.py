class StartLoading:
    """Where each console of a room's start is: on the disc, still loading it, hung up, or on a disc that doesn't say
    which it is."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    @staticmethod
    def included(st):
        return [h for h in st["plays"] if h] + list(st["watchers"])

    def ready(self, h, st, since=None):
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

    def still_loading(self, h):
        """That console's helper says it is loading a disc (its Saturn said LOADING and has not said HELLO)."""
        if h == self.L.hid:
            return bool(self.L.presence.loading)
        p = self.L.peers.get(h)
        return p is not None and p.state == "linked" and bool(p.lflags & L_LOADING)

    def hung_up(self, h):
        """That console cannot be on its way: its helper is not linked, or its Saturn is off the line and loads no
        disc."""
        if self.still_loading(h):
            return False
        if h == self.L.hid:
            return self.L.presence.where() == W_AWAY
        p = self.L.peers.get(h)
        return p is None or p.state != "linked" or p.where == W_AWAY or self.rooms.reconnecting(h)

    def silent(self, h, r):
        """On the disc of a listed game, or in the game, and that disc has not said which it is."""
        V, game = self.L.versions, r.start["game"]
        return bool(V.rows(game)) and self.ready(h, r.start, r.start_t) and V.sent(h, game) is None

    def missing(self, r):
        st = r.start
        return [h for h in self.included(st) if not self.ready(h, st, r.start_t) or
                self.silent(h, r)] if st else []


