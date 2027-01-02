class MenuTrip:
    """Our Saturn is on a game's disc that Aether's menu started, and its start, or its room, is over: its player reads why and
    where it goes, then it is told to load the menu. Once: a menu that does not load leaves it on the disc."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.say_t = self.load_t = None     # when the line is said, and when the LOAD goes out after it
        self.out = False                    # it goes because it is in no room any more
        self.told = None                    # when the LOAD went out, until our Saturn took it
        self.before = None                  # the news our line took the place of: it waits for the menu
        self.failed = False                 # the menu did not load from this disc
        self.loaded_for = 0                 # the game a room's start had our Saturn load, until it is there
        self.reason = None                  # ... and the news as that start ended meanwhile
        self.room = None                    # the room we were in at the last look
        self.missed_t = None                # since when the room plays without us

    def can(self):
        h, L = self.helper, self.links
        return bool(L and h.game and not h.lab and not self.failed and L.presence.here and not L.presence.said_bye and
                    L.local["where"] == W_SWITCHBOARD and h.saturn_caps & CAP_MENU_RETURN and
                    (h.loads.from_menu or h.saturn_caps & CAP_LOADS_DISCS))

    def begin(self, reason="", out=False):
        """reason: why, when nobody has said it yet. False: there is no menu to go to, or it is on its way already."""
        if not self.can() or self._going():
            return False
        L, now = self.links, self.helper.clock()
        if reason:
            L.news.tell(reason)
        self.out = out
        self.say_t = now if out and not reason else now + HOME_WHY_S
        log.info("%08X: its start or room is over; our Saturn goes back to the menu that started it", self.helper.game)
        return True

    def on_way(self):
        """The disc is to show our lines: it shows no news while its room starts or plays."""
        return self.say_t is not None or self.load_t is not None or self.told is not None

    def _going(self):
        return self.on_way() or \
            self.links.presence.returning or self.helper.loads.next_load == (LOBBY_PICK, LOAD_RETURN)

    def stop(self):
        self.say_t = self.load_t = self.told = None

    def _stays(self):
        """Why it stays on this disc after all, or None."""
        L, game = self.links, self.helper.game
        cur = L.rooms.our_start.current
        if not self.can():
            return "it is not there any more"
        if cur and cur[2] == game or L.partner.want == game:
            return "a start for this disc"
        if L.ls is not None and L.ls.sid is not None or L.relay.patch is not None:
            return "its game"
        return "it is in a room again" if self.out and L.rooms.mine is not None else None

    def _waits(self, now):
        """A start for this disc may come at once: its countdown runs; or the answer of a room it asked to join."""
        r, ask = self.links.rooms.room(), self.links.rooms.messages.joining
        return r is None and ask is not None and now < ask[1] or \
            r is not None and r.game == self.helper.game and r.count_end is not None and now < r.count_end + HOME_WHY_S

    def tick(self, now):
        if not self.links:
            return
        self._look(now)
        if self.told is not None and now >= self.told + HOME_TAKE_S:
            self.helper.loads.next_load = None
            self._did_not("our Saturn did not take the LOAD of its menu")
        if self.say_t is None and self.load_t is None:
            return
        why = self._stays()
        if why:
            log.info("our Saturn stays on %08X: %s", self.helper.game, why)
            self.stop()
        elif self._waits(now):
            self.say_t, self.load_t = max(now, self.say_t or 0.0), None
        elif self.say_t is not None and now >= self.say_t:
            up = self.links.news.up()
            self.before = self.before if up and up[0] == HOME_LINE else up
            self.links.news.tell(HOME_LINE)
            self.say_t, self.load_t = None, now + HOME_SAY_S
        elif self.load_t is not None and now >= self.load_t:
            self.load_t, self.told = None, now
            self.helper.loads.return_sent = False
            self.helper.loads.next_load = (LOBBY_PICK, LOAD_RETURN)
            self.links.presence.set_returning(True)

    def _look(self, now):
        """Whether we are out of our room, or it plays without us."""
        L, R = self.links, self.links.rooms
        was, self.room = self.room, R.mine
        if was is not None and R.mine is None:
            self.begin("" if R.walked_out == was else "You are out of the room" if was in R.by_id else "The room has closed",
                       out=True)
        cur, r = R.our_start.current, R.room()
        missed = cur and r is not None and cur[0] == r.rid and cur[2] == self.helper.game and r.phase == PH_PLAYING and \
            r.start and r.start["kind"] == K_LOCKSTEP and (L.ls is None or L.ls.sid is None) and self.can()
        self.missed_t = (self.missed_t or now) if missed else None
        if missed and now - self.missed_t >= HOME_MISSED_S:
            R.our_start.end("it runs without our Saturn")
            self.begin("The game began without you")

    def taken(self):
        """LOADING: it goes. The menu shows the news from before our line."""
        if self.told is None:
            return
        self.told = None
        self.links.news.back_to(self.before)
        self.before = None

    def on_loading(self, game):
        cur = self.links.rooms.our_start.current if self.links else None
        self.loaded_for, self.reason = game if cur and cur[2] == game else 0, None

    def start_ended(self, game):
        if self.loaded_for == game:
            self.reason = self.links.news.up()

    def on_hello(self, came_back):
        """came_back: it had gone to load its menu."""
        game, loaded_for, self.loaded_for = self.helper.game, self.loaded_for, 0
        if not game:
            self.failed = False
            return self.stop()
        if came_back and not self.failed:
            self._did_not("the menu did not load")
        elif loaded_for == game and not self._stays():
            self.links.news.tell(*self.reason or ("The start was cancelled",))
            self.begin()

    def _did_not(self, why):
        log.info("%s: it stays on %08X", why, self.helper.game)
        self.stop()
        self.failed = True
        self.links.presence.set_returning(False)
        self.links.news.tell("The menu didn't load")

    def next_due(self):
        return [t for t in (self.say_t, self.load_t, self.told and self.told + HOME_TAKE_S) if t is not None]
