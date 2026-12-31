class DiscLaunch:
    """Discs this helper loads itself, on a MiSTer: the game a start or our player picked, the same one again when it
    didn't boot, and Aether's own disc when a game is over."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.lobby = 0                  # the game whose end the pending load_core (the lobby disc's) follows
        self.lobby_loading = False      # that load_core went out: the lobby disc is coming (until its HELLO)
        self.own_back = False           # that load_core's disc is the game's own: no lobby disc here
        self.press_reset = False        # that disc did not load: only its player's Reset brings our Saturn back
        self.at = self.until = None
        self.waited = False

    def new_program(self):
        """HELLO: a disc is there, so none is on its way."""
        self.at, self.lobby, self.lobby_loading = None, 0, False
        self.own_back = self.press_reset = False

    def for_start(self, game, what="partner's pick"):
        """The partner picked game (or our room started it): load it here when we can (a MiSTer with the disc), else
        our player puts it in."""
        L = self.links
        if game == self.helper.game and (L is None or (L.presence.here and L.local["where"] == W_SWITCHBOARD)):
            if self.at is not None and self.lobby:
                self.at, self.lobby = None, 0     # the start is for this disc: no lobby reload
                log.info("%s %08X: this disc; the lobby reload is off", what, game)
            return
        if self.own_back and game == self.helper.game and (self.at is not None or self.lobby_loading):
            log.info("%s %08X: its disc is loading already", what, game)
            if L:
                L.partner.want_launch = True
                L.presence.loading = self.lobby_loading      # else go says so
                L._info_all()
            return
        if self.helper.saturn_caps & CAP_LOADS_DISCS:
            if self.helper.our_games.from_saturn is not None and game not in self.helper.our_games.from_saturn:
                log.info("%s %08X: not in the list our Saturn sent", what, game)
                return
            self.helper.loads.next_load = (game, LOAD_PARTNER)
            log.info("%s %08X: our Saturn is told to load it", what, game)
            return
        g = self.helper.shelf.find(game) if self.helper.our_games.from_saturn is None else None
        if self.load_here(g, game, what):
            self.links.partner.want_launch = True
        elif not (g and self.helper.launcher and self.helper.launcher.available()):
            log.info("%s %08X: %s", what, game, "not in our online folder" if not g else "the player swaps the disc")

    def load_here(self, g, game, what):
        """A MiSTer with game's disc (g, its shelf entry) loads it: load_core shortly. False: it cannot."""
        if not (g and self.helper.launcher and self.helper.launcher.available()):
            return False
        try:
            self.helper.launcher.write_mgl(self.helper.shelf.mgl_path(g["cue"]))
        except OSError as e:
            log.warning("%s %08X: cannot write %s: %s", what, game, self.helper.launcher.mgl, e)
            return False
        self.lobby, self.own_back, self.press_reset = 0, False, False
        self.at = self.helper.clock() + LAUNCH_DELAY_S
        self.until, self.waited = self.at + LAUNCH_WAIT_S, False
        log.info("%s %08X %s: loading %s", what, game, g["title"], self.helper.shelf.mgl_path(g["cue"]))
        return True

    def retry_boot(self, game):
        """Our Saturn's game never ran after GO: load its disc again. Returns how, or None (nothing here can)."""
        if self.load_here(self.helper.shelf.find(game) if self.helper.our_games.from_saturn is None else None, game,
                           "boot retry"):
            return "load_core"
        if self.helper.saturn_caps & CAP_LOADS_DISCS or self.helper.loads.from_menu:
            return "LOAD once its switchboard calls back"
        return None

    def start_ended(self, game):
        """The room's start for game ended before it began here: a load not sent yet stays unsent."""
        if self.at is not None and not self.lobby:
            self.at = None
            log.info("start of %08X ended: its load is cancelled", game)
        if self.helper.loads.next_load and self.helper.loads.next_load[0] == game:
            self.helper.loads.next_load = None
        if self.links:
            self.links.partner.want_launch = False

    def _way_back(self):
        """(cue, what, own) of the disc that takes our Saturn from its game back to the room: the lobby disc, else its
        game's own (its switchboard shows the room), unless our Saturn is in that switchboard already. None: neither."""
        if self.helper.shelf.lobby:
            return self.helper.shelf.lobby, "the lobby disc", False
        if not self.helper.lobby_return or self.helper.lab or self.helper.in_hello or \
                self.helper.our_games.from_saturn is not None or self.helper.loads.from_menu or \
                self.helper.saturn_caps & CAP_LOADS_DISCS or \
                    (self.links and self.links.local["where"] == W_SWITCHBOARD):
            return None
        g = self.helper.shelf.find(self.helper.game)
        if not (g and os.path.isfile(g["cue"])):
            log.info("no lobby disc, and %08X is not in our online folder: its player must press Reset",
                     self.helper.game)
            return None
        return g["cue"], "its own disc (no lobby disc)", True

    def _own_failed(self, why):
        """The game's own disc did not load for the way back to the room."""
        self.own_back, self.lobby, self.press_reset = False, 0, True
        log.warning("back to the room: %s; our player must press Reset", why)
        if self.links:
            self.links.partner.want_launch = False
            self.links.presence.set_returning(False)

    def game_over(self, game, why):
        """The game our Saturn was in ended (its switchboard came back, or the others left): on a MiSTer, load the
        lobby disc, or without one the game's own. Only while this Saturn is on the call in that game, so another core
        or disc is never replaced."""
        if not (self.helper.lobby_return and game and game == self.helper.game and self.helper.launcher and
                self.helper.launcher.available() and (self.helper.in_hello or self.helper.away_since is None)):
            return
        # lab mode hook (helper/lab_mode.py): the lab loads its own discs (SBLINK after a game step)
        if self.helper.lab:
            log.info("game %08X over (%s): lab mode, so no lobby disc", game, why)
            return
        if self.helper.in_hello and self.helper.saturn_caps & CAP_ROOMS:
            log.info("game %08X over (%s): its switchboard is the lobby panel; no reload", game, why)
            return
        way = self._way_back()
        if way is None or way[2] and self.helper.in_end:    # a call that ended may be a player on to another core
            return
        path = self.helper.shelf.mgl_path(way[0])
        try:
            self.helper.launcher.write_mgl(path)
        except OSError as e:
            log.warning("game over: cannot write %s: %s", self.helper.launcher.mgl, e)
            if way[2]:
                self._own_failed("its own disc cannot be loaded")
            return
        self.own_back = way[2]
        self.at = self.helper.clock() + LOBBY_RETURN_S
        self.until, self.waited, self.lobby = self.at + LAUNCH_WAIT_S, False, game
        log.info("game %08X over (%s): back to %s %s in %.0f s", game, why, way[1], path, LOBBY_RETURN_S)

    def leave_to_room(self):
        """Our Saturn leaves its game for the room: a MiSTer loads the lobby disc, or without one the game's own (True);
        else its hook resets the console, and a Satiator's switchboard is then sent back to the menu (HELLO)."""
        self.helper.loads.return_sent = False
        way = self._way_back() if self.helper.our_games.from_saturn is None and self.helper.launcher and \
            self.helper.launcher.available() else None
        if way is None:
            return False
        path = self.helper.shelf.mgl_path(way[0])
        try:
            self.helper.launcher.write_mgl(path)
        except OSError as e:
            log.warning("back to the room: cannot write %s: %s", self.helper.launcher.mgl, e)
            if way[2]:
                self._own_failed("its own disc cannot be loaded")
            return False
        self.own_back = way[2]
        self.at = self.helper.clock() + LAUNCH_DELAY_S
        self.until, self.waited, self.lobby = self.at + LAUNCH_WAIT_S, False, self.helper.game or 1
        log.info("back to the room: loading %s %s", way[1], path)
        return True

    def start_cancelled(self, game, why):
        """A room's start ended before our Saturn's GO (its window, the host, START_EXPIRE_S): a Saturn already on that
        game's disc goes back to the room as after its game (#20), not left in its switchboard: a MiSTer loads the lobby
        disc; a Satiator's switchboard gets LOAD of the menu on its next POLL, or after HELLO when its late GO is
        refused."""
        L = self.links
        if not (game and game == self.helper.game and L.local["where"] == W_SWITCHBOARD):
            return
        if self.leave_to_room():
            L.presence.set_returning(True)
        elif self.helper.saturn_caps & CAP_MENU_RETURN and (self.helper.loads.from_menu
                                                            or self.helper.saturn_caps & CAP_LOADS_DISCS):
            L.presence.set_returning(True)
            self.helper.loads.next_load = (LOBBY_PICK, LOAD_RETURN)
            log.info("start of %08X ended before our Saturn's GO (%s): its switchboard returns to the menu (LOAD)",
                     game, why)
        else:
            log.info("start of %08X ended before our Saturn's GO (%s): nothing here can send it back to the room",
                     game, why)

    def hook_resets(self, game):
        """A switch to game: our Saturn's game hook resets the console, unless this helper loads game itself."""
        return not (self.helper.our_games.from_saturn is None and self.helper.launcher and self.helper.launcher.available() and
                    self.helper.shelf.find(game))

    def manual_step(self):
        """What our player must do by hand for the room's start, or None: a console that cannot load discs."""
        L = self.links
        if not L or not L.partner.want or L.partner.want == self.helper.game and L.local["where"] == W_SWITCHBOARD:
            return None
        if self.helper.launcher and self.helper.launcher.available() and self.helper.our_games.from_saturn is None and \
                self.helper.shelf.find(L.partner.want):
            return None
        r = L.rooms.room()
        title = (r.title if r is not None and r.game == L.partner.want else "") or L.rooms.title_of(L.partner.want) or \
            L.view.title_for(L.partner.want) or "%08X" % L.partner.want
        in_game = L.reset_needed or (L.local["where"] == W_PLAYING and not (L.ls is not None and L.ls.active))
        if L.partner.want == self.helper.game:
            return "Press Reset on your Saturn to restart %s" % title
        if in_game:
            return "Press Reset on your Saturn" + ("" if self.helper.saturn_caps & CAP_LOADS_DISCS else
                                                   ", then put in %s" % title)
        return None if self.helper.saturn_caps & CAP_LOADS_DISCS else "Put in %s" % title

    def go(self, now):
        """Send the pending load_core, or wait while Main restarts (a core loading, MiSTer_cmd without a reader)."""
        why = "a core is still loading" if self.helper.launcher.loading() else None
        if why is None:
            try:
                self.helper.launcher.load()
                log.info("load_core %s sent to %s", self.helper.launcher.mgl, self.helper.launcher.cmd)
                self.at = None
                if self.lobby:
                    self.lobby = 0
                    self.lobby_loading = True
                    self.helper.loads.until, self.helper.loads.secs = now + PICK_S, PICK_S
                    if self.own_back and self.links and self.links.partner.want_launch:    # a start waits for this disc
                        self.links.presence.loading = True
                        self.links._info_all()
                elif self.links:
                    self.links.presence.loading = True
                    self.links._info_all()
                return
            except OSError as e:
                if e.errno != errno.ENXIO:
                    log.warning("cannot load the disc: %s: %s", self.helper.launcher.cmd, e)
                    self.at = None
                    if self.own_back:
                        self._own_failed("its own disc did not load")
                    return
                why = "%s has no reader" % self.helper.launcher.cmd
        if now >= self.until:
            log.warning("cannot load the disc: %s after %.0f s", why, LAUNCH_WAIT_S)
            self.at = None
            if self.own_back:
                self._own_failed("its own disc did not load")
            return
        if not self.waited:
            log.info("load_core waits: %s", why)
            self.waited = True
        self.at = now + LAUNCH_RETRY_S

    def lobby_disc_here(self):
        return bool(self.helper.shelf.lobby and self.helper.launcher and self.helper.launcher.available())

    def back_to_lobby(self, seq):
        if not self.lobby_disc_here():
            return self.helper.error(seq, E_LAUNCH)
        path = self.helper.shelf.mgl_path(self.helper.shelf.lobby)
        try:
            self.helper.launcher.write_mgl(path)
        except OSError as e:
            log.warning("back to the lobby: cannot write %s: %s", self.helper.launcher.mgl, e)
            return self.helper.error(seq, E_LAUNCH)
        self.at = self.helper.clock() + LAUNCH_DELAY_S
        self.until, self.waited, self.lobby = self.at + LAUNCH_WAIT_S, False, self.helper.game or 1
        self.helper.set_pick(0)
        log.info("PICK the lobby: loading %s", path)
        return encode(T_OK, seq, bytes([0, PICK_LOADING]))


