class GameSettings:
    """A room's Delay and Ping limit, by its game: what its host last chose there, else the game's default. Kept in the host's
    own state file by the game's title, so a new disc of it finds them."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    @staticmethod
    def _key(r):
        g = _room_game(r.title, r.game)
        return g[0] if g else "%08X" % r.game

    @staticmethod
    def default_mode(r):
        """The game's default delay choice; None: no game, or one without delay choices (a relay game)."""
        g = _room_game(r.title, r.game) if r.game else None
        return ROOM_DEFAULT_DELAY.get(g[0], DM_ADAPTIVE) if g and g[2] == K_LOCKSTEP else None

    def picked(self, r):
        """Host: the room has another game. The line that says what changed with it, or ""."""
        if not r.game:
            return ""
        was, default = (r.dmode, r.ping_max, r.fix), self.default_mode(r)
        early, r.early = r.early, {}
        for what, value in early.items():
            self._keep(r, what, value)
        mine = self.L.known.room_settings.get(self._key(r), {})
        r.instead = None
        r.dmode = mine.get("delay", DM_ADAPTIVE if default is None else default)
        r.ping_max, r.fix = mine.get("ping", 0), mine.get("fix", 0)
        delay = self._words(r) if (r.dmode, r.fix) != was[::2] and default is not None else ""
        ping = "" if r.ping_max == was[1] else "ping limit %d ms" % r.ping_max if r.ping_max else "no ping limit"
        if delay and ping:
            return "%s, %s" % (delay, ping)
        return "%s for this game: %s" % (("Delay", delay) if delay else ("Ping limit", ping[11:] or "off")) if delay or ping else ""

    def set_delay(self, mode, fix):
        """Host: how the lockstep input delay moves (DM_*), Fixed at `fix` frames (0: measured); the game's lockstep host
        acts on it, from now on."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        if not 0 <= mode < len(DELAY_MODES) or fix and (mode != DM_FIXED or fix not in FIX_FRAMES):
            return E_BAD_BODY, 0
        ls = self.L.ls
        if ls is not None and ls.host and ls.sid is not None and ls.edge is None and mode == DM_EDGE:
            # Per player starts with the next game
            ls.host_delay.live = ls.host_delay.live or dict(zip(("mode", "n"), ls.host_delay.chosen()))
        elif ls is not None and ls.host_delay.live:
            ls.host_delay.live = None              # the room's mode from now on (a method set while playing ends)
        if (r.dmode, r.fix) != (mode, fix) or r.instead is not None:
            r.dmode, r.fix, r.instead = mode, fix, None
            self.rooms.changed(r, "input delay %s" % self._words(r))
            self.chose(r, "delay", mode)
            self.chose(r, "fix", fix)
        return 0, mode

    @staticmethod
    def _words(r):
        return DELAY_WORDS[r.dmode] + (" %d" % r.fix if r.fix else "")

    def chose(self, r, what, value):
        """Host: our player chose the room's delay, its frames or the ping limit."""
        if not r.game:
            r.early[what] = value
            return
        self._keep(r, what, value)
        self.L.known.save_later()
        default = self.default_mode(r)
        if what == "delay" and default is not None:
            self.L.news.tell("Default here: " + DELAY_WORDS[default])

    def _keep(self, r, what, value):
        """A choice that is the default is not kept: a default that changes later is then theirs too."""
        kept = self.L.known.room_settings
        mine = kept.setdefault(self._key(r), {})
        mine.pop(what, None)
        if value != (self.default_mode(r) if what == "delay" else 0):
            mine[what] = value
        if not mine:
            del kept[self._key(r)]

    def may_fall_back(self, r):
        """Per player is this game's default, not a choice: where it cannot run, the game runs in Adaptive."""
        return r.dmode == DM_EDGE == self.default_mode(r)

    def fall_back(self, r, why):
        r.instead, r.dmode = r.dmode, DM_ADAPTIVE
        self.rooms.say(r, "This game runs in Adaptive", me_too=False)
        self.L.news.tell("This game runs in Adaptive: " + why, "This game runs in Adaptive")

    def restore(self, r):
        """Host, between games: the delay choice a start could not use is back. True when it was."""
        if r.instead is None or r.phase != PH_IDLE:
            return False
        r.dmode, r.instead = r.instead, None
        return True

    @staticmethod
    def load(saved):
        """What the state file holds, as far as it makes sense: {title: {"delay": DM_*, "fix": frames, "ping": ms}}."""
        out = {}
        for title, v in saved.items() if isinstance(saved, dict) else ():
            v = v if isinstance(v, dict) else {}
            mine = {"delay": DELAY_MODES.index(v["delay"])} if v.get("delay") in DELAY_MODES else {}
            if mine.get("delay") == DM_FIXED and v.get("fix") in FIX_FRAMES:
                mine["fix"] = v["fix"]
            if v.get("ping") in PING_LIMITS[1:]:
                mine["ping"] = v["ping"]
            if mine:
                out[title] = mine
        return out

    @staticmethod
    def saved(settings):
        return {t: dict(v, delay=DELAY_MODES[v["delay"]]) if "delay" in v else v for t, v in settings.items()}
