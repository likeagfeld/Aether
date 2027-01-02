class PlayerNews:
    """What our own player is told, on the menu's or the room's screen and on the page: one line at a time, for NEWS_S.
    Any part says it with L.news.tell(text, short); a room's host tells the whole room with rooms.say."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.last = (0, "", 0.0, "")    # (seq, text, until, short)
        self.need = None                # (text, seq): the "needs 2 players" line as it last appeared
        self.held = False               # our Saturn is going back to its menu: news waits for the menu's ROOM?

    def tell(self, text, short=None):
        """News for our own player: text on the page, short (if given) on the Saturn's room screen."""
        seq = self.last[0] % 255 + 1
        self.last = (seq, text, float("inf") if self.held else self.L.clock() + NEWS_S, short or text)
        log.info("news: %s", text)

    def now(self, short=False):
        seq, text, until, brief = self.last
        if seq and self.L.clock() < until:
            return seq, brief if short else text
        need = self.L.rooms.needs()
        if need is None:
            self.need = None
            return 0, ""
        if self.need is None or self.need[0] != need or self.need[1] != seq:
            seq = self.last[0] % 255 + 1        # one sequence per appearance, from the same counter as the news
            self.last, self.need = (seq, "", 0.0, ""), (need, seq)
        return seq, need[1 if short else 0]

    def up(self):
        """The line our player reads now, for back_to; None: none."""
        return self.last[1::2] if self.last[0] and self.L.clock() < self.last[2] else None

    def back_to(self, was):
        """was, which another line took the place of, is read again; None: nothing is."""
        if was:
            self.tell(*was)
        else:
            self.last = (self.last[0], "", 0.0, "")

    def hold(self):
        """Our Saturn goes back to its menu: what just happened waits for the menu's first ROOM?, then NEWS_S more."""
        seq, text, until, brief = self.last
        self.held = True
        if seq and self.L.clock() < until:
            self.last = (seq, text, float("inf"), brief)


