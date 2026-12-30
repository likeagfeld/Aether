class Helper:
    """Control-mode answers; one instance outlives every local call."""

    KNOWN = (T_SET_NAME, T_MY_GAME, T_POLL, T_BYE, T_TITLE_Q, T_FIND, T_CANCEL_FIND, T_DROP, T_READY, T_UNREADY, T_GO,
             T_GAMES_Q, T_PICK, T_ASK, T_ANSWER, T_ONLINE, T_MY_GAMES, T_LOADING, T_ROOMS_Q, T_ROOM_Q, T_ROOM_DO,
             T_SAVE_PUT, T_SAVE_Q, T_SAVE_HAVE, T_SAVE_ZPUT, T_SAVE_ZQ, T_LT_GO)

    def __init__(self, player_file, links=None, shelf=None, launcher=None, clock=None, lobby_return=True, lt_log=None):
        self.player = PlayerFile(player_file)
        self.lobby_return = lobby_return
        self.saves = collections.OrderedDict()  # game -> (our Saturn's save for it, its packed form), the newest last
        self.launch_lobby = 0           # the game whose end the pending load_core (the lobby disc's) follows
        self.lobby_loading = False      # that load_core went out: the lobby disc is coming (until its HELLO)
        self.own_back = False           # that load_core's disc is the game's own: no lobby disc here
        self.press_reset = False        # that disc did not load: only its player's Reset brings our Saturn back
        self.in_hello = self.in_end = False     # inside a HELLO, inside the end of a call
        self.links = links
        self.shelf = shelf or GameShelf(folders=[])
        self.launcher = launcher
        self.clock = clock or (links.clock if links else time.monotonic)
        self.game = 0
        self.title = ""
        self.pick = 0
        self.pick_until = None
        self.launch_at = self.launch_until = None
        self.launch_waited = False
        self.saturn_ver = self.saturn_caps = 0
        self.client_games = None        # {id: title} from MY_GAMES: used instead of the online folders
        self.client_part = {}
        self.load = None                # (game, LOAD_ why): a LOAD answers the next POLL
        self.loading_until = self.loading_s = None
        self.loaded_t = None            # the pending start (want_t) our Saturn last said LOADING for
        self.sat_menu = False           # a Satiator menu (HELLO game 0, caps LOADS_DISCS) launched our Saturn's disc
        self.menu_disc = None           # [game, LOADs left]: the disc that menu launched, while it may go back to it
        self.menu_title = ""            # the HELLO title of our Saturn's last program (game 0); a game's HELLO keeps it
        self.return_sent = False        # this return to the room's LOAD of LOBBY_PICK was taken (LOADING)
        self.away_since = self.clock()
        self.file_pairs = {}            # match id -> GameShelf.disc_now when that game was last picked
        self.list_key, self.list_gen = None, random.randrange(256)
        self.list_gens = Generations()
        self.lt = LinkTest(links, self.clock, lt_log)
        self.lab = None  # lab mode hook (helper/lab_mode.py): lab_mode.attach sets it
        self.debug_caps = 0             # --debug-remote: CAP_DEBUG in WELCOME
        self.agent_notes = None         # attach_agent_notes: note.in / note.out beside the state file
        self.line = links.line if links else SaturnLine()
        self.line.survives_reset = lambda: bool(self.launcher and self.launcher.available())    # a MiSTer's daemon keeps it
        if links:
            links.lt = self.lt
            links.on_want = self._partner_pick
            links.rooms.our_start.on_start = lambda game: self._partner_pick(game, "the room's start")
            links.rooms.our_start.on_unstart = self._unstart
            links.rooms.title_of = lambda game: dict(self.mine()[0]).get(game, "")
            links.on_game_over = self._game_over
            links.hook_reset = self._hook_resets
            links.leave_to_room = self._leave_to_room
            links.start_cancelled = self._start_cancelled
            links.retry_boot = self._retry_boot
            links.games_source = self.games_source
            links.file_ids = self.file_ids
            links.set_local(name=self.player.load())

    def attach_agent_notes(self, state_dir):
        if self.links:
            self.agent_notes = self.lt.agent_notes = AgentNotes(self.links, state_dir, lambda: self.lab)
        return self.agent_notes

    def set_presence(self, present):
        if present:
            self.away_since = None
        elif self.away_since is None:
            self.away_since = self.clock()
        if self.links:
            self.links.presence.set_here(present)

    def mine(self):
        """([(id, title)], plain): the client's MY_GAMES list when it sent one, else the online folders'."""
        if self.links and self.links.card_unread:
            return [], True
        if self.client_games is not None:
            return sorted(self.client_games.items(), key=lambda kv: (kv[1], kv[0])), False
        return self.shelf.listing(), self.shelf.plain()

    def games_source(self):
        listing, plain = self.mine()
        key = (self.client_games is not None, plain, tuple(listing))
        if key != self.list_key:
            self.list_key, self.list_gen = key, (self.list_gen + 1) & 0xFF
        return self.list_gen, listing, plain

    def file_ids(self, game, fresh=False):
        """The pair of the disc file here that our Saturn would play game from, for a listed game; None: it loads its own."""
        if not ROOM_PROGRAMS.get(game) or self.client_games is not None or self.saturn_caps & CAP_LOADS_DISCS:
            return None
        if fresh or self.file_pairs.get(game) is None:
            self.file_pairs[game] = self.shelf.disc_now(game)
        return self.file_pairs[game]

    def _games_busy(self):
        return self.client_games is None and self.shelf.busy

    def _partner_pick(self, game, what="partner's pick"):
        """The partner picked game (or our room started it): load it here when we can (a MiSTer with the disc), else
        our player puts it in."""
        L = self.links
        if game == self.game and (L is None or (L.presence.here and L.local["where"] == W_SWITCHBOARD)):
            if self.launch_at is not None and self.launch_lobby:
                self.launch_at, self.launch_lobby = None, 0     # the start is for this disc: no lobby reload
                log.info("%s %08X: this disc; the lobby reload is off", what, game)
            return
        if self.own_back and game == self.game and (self.launch_at is not None or self.lobby_loading):
            log.info("%s %08X: its disc is loading already", what, game)
            if L:
                L.partner.want_launch = True
                L.presence.loading = self.lobby_loading      # else _launch says so
                L._info_all()
            return
        if self.saturn_caps & CAP_LOADS_DISCS:
            if self.client_games is not None and game not in self.client_games:
                log.info("%s %08X: not in the list our Saturn sent", what, game)
                return
            self.load = (game, LOAD_PARTNER)
            log.info("%s %08X: our Saturn is told to load it", what, game)
            return
        g = self.shelf.find(game) if self.client_games is None else None
        if self._load_here(g, game, what):
            self.links.partner.want_launch = True
        elif not (g and self.launcher and self.launcher.available()):
            log.info("%s %08X: %s", what, game, "not in our online folder" if not g else "the player swaps the disc")

    def _load_here(self, g, game, what):
        """A MiSTer with game's disc (g, its shelf entry) loads it: load_core shortly. False: it cannot."""
        if not (g and self.launcher and self.launcher.available()):
            return False
        try:
            self.launcher.write_mgl(self.shelf.mgl_path(g["cue"]))
        except OSError as e:
            log.warning("%s %08X: cannot write %s: %s", what, game, self.launcher.mgl, e)
            return False
        self.launch_lobby, self.own_back, self.press_reset = 0, False, False
        self.launch_at = self.clock() + LAUNCH_DELAY_S
        self.launch_until, self.launch_waited = self.launch_at + LAUNCH_WAIT_S, False
        log.info("%s %08X %s: loading %s", what, game, g["title"], self.shelf.mgl_path(g["cue"]))
        return True

    def _retry_boot(self, game):
        """Our Saturn's game never ran after GO: load its disc again. Returns how, or None (nothing here can)."""
        if self._load_here(self.shelf.find(game) if self.client_games is None else None, game, "boot retry"):
            return "load_core"
        if self.saturn_caps & CAP_LOADS_DISCS or self.sat_menu:
            return "LOAD once its switchboard calls back"
        return None

    def _unstart(self, game):
        """The room's start for game ended before it began here: a load not sent yet stays unsent."""
        if self.launch_at is not None and not self.launch_lobby:
            self.launch_at = None
            log.info("start of %08X ended: its load is cancelled", game)
        if self.load and self.load[0] == game:
            self.load = None
        if self.links:
            self.links.partner.want_launch = False

    def _way_back(self):
        """(cue, what, own) of the disc that takes our Saturn from its game back to the room: the lobby disc, else its
        game's own (its switchboard shows the room), unless our Saturn is in that switchboard already. None: neither."""
        if self.shelf.lobby:
            return self.shelf.lobby, "the lobby disc", False
        if not self.lobby_return or self.lab or self.in_hello or self.client_games is not None or self.sat_menu or \
                self.saturn_caps & CAP_LOADS_DISCS or (self.links and self.links.local["where"] == W_SWITCHBOARD):
            return None
        g = self.shelf.find(self.game)
        if not (g and os.path.isfile(g["cue"])):
            log.info("no lobby disc, and %08X is not in our online folder: its player must press Reset", self.game)
            return None
        return g["cue"], "its own disc (no lobby disc)", True

    def _own_failed(self, why):
        """The game's own disc did not load for the way back to the room."""
        self.own_back, self.launch_lobby, self.press_reset = False, 0, True
        log.warning("back to the room: %s; our player must press Reset", why)
        if self.links:
            self.links.partner.want_launch = False
            self.links.presence.set_returning(False)

    def _game_over(self, game, why):
        """The game our Saturn was in ended (its switchboard came back, or the others left): on a MiSTer, load the
        lobby disc, or without one the game's own. Only while this Saturn is on the call in that game, so another core
        or disc is never replaced."""
        if not (self.lobby_return and game and game == self.game and self.launcher and
                self.launcher.available() and (self.in_hello or self.away_since is None)):
            return
        if self.lab:  # lab mode hook (helper/lab_mode.py): the lab loads its own discs (SBLINK after a game step)
            log.info("game %08X over (%s): lab mode, so no lobby disc", game, why)
            return
        if self.in_hello and self.saturn_caps & CAP_ROOMS:
            log.info("game %08X over (%s): its switchboard is the lobby panel; no reload", game, why)
            return
        way = self._way_back()
        if way is None or way[2] and self.in_end:    # a call that ended may be a player on to another core
            return
        path = self.shelf.mgl_path(way[0])
        try:
            self.launcher.write_mgl(path)
        except OSError as e:
            log.warning("game over: cannot write %s: %s", self.launcher.mgl, e)
            if way[2]:
                self._own_failed("its own disc cannot be loaded")
            return
        self.own_back = way[2]
        self.launch_at = self.clock() + LOBBY_RETURN_S
        self.launch_until, self.launch_waited, self.launch_lobby = self.launch_at + LAUNCH_WAIT_S, False, game
        log.info("game %08X over (%s): back to %s %s in %.0f s", game, why, way[1], path, LOBBY_RETURN_S)

    def _leave_to_room(self):
        """Our Saturn leaves its game for the room: a MiSTer loads the lobby disc, or without one the game's own (True);
        else its hook resets the console, and a Satiator's switchboard is then sent back to the menu (HELLO)."""
        self.return_sent = False
        way = self._way_back() if self.client_games is None and self.launcher and self.launcher.available() else None
        if way is None:
            return False
        path = self.shelf.mgl_path(way[0])
        try:
            self.launcher.write_mgl(path)
        except OSError as e:
            log.warning("back to the room: cannot write %s: %s", self.launcher.mgl, e)
            if way[2]:
                self._own_failed("its own disc cannot be loaded")
            return False
        self.own_back = way[2]
        self.launch_at = self.clock() + LAUNCH_DELAY_S
        self.launch_until, self.launch_waited, self.launch_lobby = self.launch_at + LAUNCH_WAIT_S, False, self.game or 1
        log.info("back to the room: loading %s %s", way[1], path)
        return True

    def _start_cancelled(self, game, why):
        """A room's start ended before our Saturn's GO (its window, the host, START_EXPIRE_S): a Saturn already on that
        game's disc goes back to the room as after its game (#20), not left in its switchboard: a MiSTer loads the lobby
        disc; a Satiator's switchboard gets LOAD of the menu on its next POLL, or after HELLO when its late GO is
        refused."""
        L = self.links
        if not (game and game == self.game and L.local["where"] == W_SWITCHBOARD):
            return
        if self._leave_to_room():
            L.presence.set_returning(True)
        elif self.saturn_caps & CAP_MENU_RETURN and (self.sat_menu or self.saturn_caps & CAP_LOADS_DISCS):
            L.presence.set_returning(True)
            self.load = (LOBBY_PICK, LOAD_RETURN)
            log.info("start of %08X ended before our Saturn's GO (%s): its switchboard returns to the menu (LOAD)",
                     game, why)
        else:
            log.info("start of %08X ended before our Saturn's GO (%s): nothing here can send it back to the room",
                     game, why)

    def _hook_resets(self, game):
        """A switch to game: our Saturn's game hook resets the console, unless this helper loads game itself."""
        return not (self.client_games is None and self.launcher and self.launcher.available() and
                    self.shelf.find(game))

    def manual_step(self):
        """What our player must do by hand for the room's start, or None: a console that cannot load discs."""
        L = self.links
        if not L or not L.partner.want or L.partner.want == self.game and L.local["where"] == W_SWITCHBOARD:
            return None
        if self.launcher and self.launcher.available() and self.client_games is None and self.shelf.find(L.partner.want):
            return None
        r = L.rooms.room()
        title = (r.title if r is not None and r.game == L.partner.want else "") or L.rooms.title_of(L.partner.want) or \
            L.view.title_for(L.partner.want) or "%08X" % L.partner.want
        in_game = L.reset_needed or (L.local["where"] == W_PLAYING and not (L.ls is not None and L.ls.active))
        if L.partner.want == self.game:
            return "Press Reset on your Saturn to restart %s" % title
        if in_game:
            return "Press Reset on your Saturn" + ("" if self.saturn_caps & CAP_LOADS_DISCS else
                                                   ", then put in %s" % title)
        return None if self.saturn_caps & CAP_LOADS_DISCS else "Put in %s" % title

    def room_rows(self):
        """GAMES rows in our room: every game we or a member list, 01 we have it, 02 another member has it, 04 every
        member has it; ours first, then the rest."""
        R = self.links.rooms
        r = R.room()
        listing, plain = self.mine()
        titles = dict(listing) if not plain else {self.game: self.title} if self.game else {}
        counted = R.who_plays.counted(r)
        for h in r.members:
            p = self.links.peers.get(h)
            if p is not None and p.games:
                for g, t in p.games.items():
                    titles.setdefault(g, t)
        rows = []
        for g, t in titles.items():
            fl = GAME_HERE if R.who_plays.has_game(self.links.hid, g) else 0
            fl |= GAME_THEIRS if any(h != self.links.hid and R.who_plays.has_game(h, g) for h in r.members) else 0
            fl |= GAME_PLAYABLE if all(R.who_plays.has_game(h, g) for h in counted) else 0
            rows.append((g, fl, t))
        rows.sort(key=lambda x: (not x[1] & GAME_HERE, not x[1] & GAME_PLAYABLE, x[2], x[0]))
        return rows

    def pick_list(self):
        """(rows, gen) for GAMES to a lobby Saturn: in a room, the room's (room_rows); with a partner, the pair's list,
        playable first."""
        if self.links and self.links.rooms.room() is not None:
            rows = self.room_rows()
            return rows, self.list_gens("pick", (0x100, rows))
        p = self.links.partner.peer() if self.links else None
        listing, plain = self.mine()
        if p is None:
            rows = [(gid, GAME_HERE | GAME_PLAYABLE, t) for gid, t in listing]
        else:
            ours = dict(listing) if not plain else {self.game: self.title} if self.game else {}
            rows = pick_rows(ours, self.links.lists.of_peer(p))
        return rows, self.list_gens("pick", (p.idx if p else 0, rows))

    def _set_pick(self, game, hold=PICK_S):
        self.pick = game
        self.pick_until = self.clock() + hold if game else None
        if self.links:
            self.links.set_local(pick=game)

    def next_due(self):
        due = [t for t in (self.launch_at, self.pick_until, self.loading_until) if t is not None]
        lt = self.lt.next_due()
        if lt is not None:
            due.append(self.clock() + lt)
        lab = self.lab.next_due() if self.lab else None  # lab mode hook (helper/lab_mode.py)
        if lab is not None:
            due.append(self.clock() + lab)
        if self.agent_notes:
            due.append(self.clock() + self.agent_notes.next_due())
        return max(0.0, min(due) - self.clock()) if due else None

    def tick(self):
        now = self.clock()
        self.lt.tick()
        if self.lab:  # lab mode hook (helper/lab_mode.py)
            self.lab.tick()
        if self.agent_notes:
            self.agent_notes.tick()
        if self.launch_at is not None and now >= self.launch_at:
            self._launch(now)
        if self.pick_until is not None and now >= self.pick_until:
            log.info("pick %08X expired: no HELLO from that disc", self.pick)
            self._set_pick(0)
        if self.loading_until is not None and now >= self.loading_until:
            log.info("LOADING lapsed: no HELLO in %.0f s", self.loading_s)
            self.loading_until = None
            if self.lobby_loading and self.own_back:    # its room and seat stay held (returning) for a late one
                self.own_back, self.press_reset = False, True
                log.warning("back to the room: its own disc has not called back; our player must press Reset")
            self.lobby_loading = False
            if self.links:
                self.links.presence.loading = self.links.partner.want_launch = False
                self.links._info_all()

    def _launch(self, now):
        """Send the pending load_core, or wait while Main restarts (a core loading, MiSTer_cmd without a reader)."""
        why = "a core is still loading" if self.launcher.loading() else None
        if why is None:
            try:
                self.launcher.load()
                log.info("load_core %s sent to %s", self.launcher.mgl, self.launcher.cmd)
                self.launch_at = None
                if self.launch_lobby:
                    self.launch_lobby = 0
                    self.lobby_loading = True
                    self.loading_until, self.loading_s = now + PICK_S, PICK_S
                    if self.own_back and self.links and self.links.partner.want_launch:     # a start waits for this disc
                        self.links.presence.loading = True
                        self.links._info_all()
                elif self.links:
                    self.links.presence.loading = True
                    self.links._info_all()
                return
            except OSError as e:
                if e.errno != errno.ENXIO:
                    log.warning("cannot load the disc: %s: %s", self.launcher.cmd, e)
                    self.launch_at = None
                    if self.own_back:
                        self._own_failed("its own disc did not load")
                    return
                why = "%s has no reader" % self.launcher.cmd
        if now >= self.launch_until:
            log.warning("cannot load the disc: %s after %.0f s", why, LAUNCH_WAIT_S)
            self.launch_at = None
            if self.own_back:
                self._own_failed("its own disc did not load")
            return
        if not self.launch_waited:
            log.info("load_core waits: %s", why)
            self.launch_waited = True
        self.launch_at = now + LAUNCH_RETRY_S

    def lobby_disc_here(self):
        return bool(self.shelf.lobby and self.launcher and self.launcher.available())

    def _back_to_lobby(self, seq):
        if not self.lobby_disc_here():
            return self._error(seq, E_LAUNCH)
        path = self.shelf.mgl_path(self.shelf.lobby)
        try:
            self.launcher.write_mgl(path)
        except OSError as e:
            log.warning("back to the lobby: cannot write %s: %s", self.launcher.mgl, e)
            return self._error(seq, E_LAUNCH)
        self.launch_at = self.clock() + LAUNCH_DELAY_S
        self.launch_until, self.launch_waited, self.launch_lobby = self.launch_at + LAUNCH_WAIT_S, False, self.game or 1
        self._set_pick(0)
        log.info("PICK the lobby: loading %s", path)
        return encode(T_OK, seq, bytes([0, PICK_LOADING]))

    def _pick(self, seq, body):
        if len(body) < 4:
            return self._error(seq, E_BAD_BODY)
        game = struct.unpack(">I", body[:4])[0]
        if game == LOBBY_PICK:
            return self._back_to_lobby(seq)
        partner = self.links.partner.peer() if self.links else None
        if partner is not None and self.saturn_ver >= LOBBY_SATURN_VERSION:
            rows, _ = self.pick_list()
            row = next((r for r in rows if r[0] == game), None)
            if row is not None and not row[1] & GAME_PLAYABLE:
                return self._error(seq, E_NOT_PLAYABLE, row[1])
            err = self.links.partner.pick(game)
            if err:
                return self._error(seq, err)
            if game == self.game:
                self._set_pick(0)
                log.info("PICK %08X: this disc; starting it with %s", game, partner.label())
                return encode(T_OK, seq, bytes([0, PICK_THIS_DISC]))
        elif game == self.game:
            self._set_pick(0)
            return self._ok(seq)
        if self.saturn_caps & CAP_LOADS_DISCS:
            self.launch_at, self.launch_lobby = None, 0
            self.load = (game, LOAD_OWN)
            self._set_pick(game)
            log.info("PICK %08X: our Saturn loads it", game)
            return encode(T_OK, seq, bytes([0, PICK_LOAD_IT]))
        g = self.shelf.find(game) if self.client_games is None else None
        launch = bool(g and self.launcher and self.launcher.available())
        if launch:
            path = self.shelf.mgl_path(g["cue"])
            try:
                self.launcher.write_mgl(path)
            except OSError as e:
                log.warning("PICK %08X: cannot write %s: %s", game, self.launcher.mgl, e)
                return self._error(seq, E_LAUNCH)
            self.launch_lobby = 0
            self.launch_at = self.clock() + LAUNCH_DELAY_S
            self.launch_until, self.launch_waited = self.launch_at + LAUNCH_WAIT_S, False
            if self.links and self.links.partner.want == game:
                self.links.partner.want_launch = True
        self._set_pick(game)
        log.info("PICK %08X %s%s", game, g["title"] if g else "(not in the games folder)",
                 "; loading %s" % self.shelf.mgl_path(g["cue"]) if launch else "; the player swaps the disc")
        return encode(T_OK, seq, bytes([0, PICK_LOADING if launch else PICK_PUT_IN]))

    def new_call(self):
        return {"hello": False, "ver": 0, "caps": 0}

    def _pending(self):
        """(game, partner name) of a start the partner and we agreed on, waiting for both discs, or None."""
        L = self.links
        p = L.partner.peer() if L else None
        if L and L.ls and not (p is not None and L.partner.want):
            return L.ls.session_start.offer(self.game)
        return (L.partner.want, p.name) if p is not None and L.partner.want else None

    def call_ended(self, call):
        self.lt.end("local call ended")
        self.in_end = True
        if call.get("hello"):
            self.saturn_caps, self.load = 0, None
        if self.links and self.links.ls and not self.links.ls.boot.reattach() and self.links.ls.active:
            self.links.ls.end("local call ended")
        pt = self.links.relay.patch if self.links else None
        if pt and pt.active and (call.get("hello") or call.get("resumed")):
            self.links.relay.hold("local call ended")
            self.in_end = False
            return
        if self.links and call.get("hello"):
            self.links.relay.end("local call ended")
            self.links.partner.clear_ready("local call ended", forget=call.get("ver", 0) < LOBBY_SATURN_VERSION)
            self.links.set_local(where=W_AWAY, partner=NO_HID)
        self.in_end = False

    def _was_reset(self, caps, same_line):
        """Whether this HELLO is from a disc a Satiator menu launched, RESET since: its way back (CAP_MENU_RETURN) was
        in memory and is gone. A power switch cuts the line, so on another line only a quick redial counts."""
        if self.game and caps & CAP_MENU_RETURN and (self.sat_menu or caps & CAP_LOADS_DISCS):
            self.menu_disc = [self.game, RESET_LOADS]
            return False
        away = 0.0 if self.away_since is None else self.clock() - self.away_since
        if not (self.menu_disc and self.menu_disc[0] == self.game and not self.lab and
                (same_line or away <= RESET_REDIAL_S)):
            self.menu_disc = None
        return self.menu_disc is not None

    def _reset_back(self, call):
        """A POLL of a disc that was RESET: LOAD of the menu, as after a game, unless a start waits for this disc."""
        pend = self._pending()
        if pend and pend[0] == self.game:
            return
        if not self.menu_disc[1]:
            log.info("RESET: our Saturn does not take the way back to its menu; it stays on its disc's own lobby")
            self.menu_disc = self.load = None
            call["was_reset"] = False
            return
        self.menu_disc[1] -= 1
        if self.load:
            return
        self.load = (LOBBY_PICK, LOAD_RETURN)
        log.info("RESET: our Saturn was RESET on %08X; back to the Satiator menu it came from (LOAD)", self.game)
        if self.links:
            self.links.presence.set_returning(True)
            if self.links.rooms.room() is not None:
                self.links.news.tell("Reset pressed: back to the room")

    def _load_body(self):
        """LOAD for a client that mounts images itself, while its pick or the partner's still stands, else None."""
        if not self.load:
            return None
        game, why = self.load
        if why == LOAD_RETURN:
            return struct.pack(">IB", game, why) + _pack_str("", TITLE_MAX) + _pack_str("", 12)
        L = self.links
        p = L.partner.peer() if L else None
        again = L is not None and L.ls is not None and L.ls.boot.reloading() == game
        if not again and not ((L is not None and L.partner.want == game) if p is not None or why == LOAD_PARTNER else
                              self.pick == game):
            self.load = None
            return None
        title = (self.client_games or {}).get(game) or (L.view.title_for(game) if L else "")
        return (struct.pack(">IB", game, why) + _pack_str(title, TITLE_MAX) +
                _pack_str(L.view.shown_name(p) if p is not None else "", 12))

    def _room_first(self, call):
        """Whether this POLL gets STATE before the room's LOAD: a menu that has just booted ignores that LOAD until it
        has read its room, which it does after a STATE. Until it loads, as its ROOM? may go unanswered too."""
        if call.get("stated") or self.game or not self.saturn_caps & CAP_ROOMS or \
                not (self.links and self.links.rooms.our_start.current):
            return False
        n = call["room_first"] = call.get("room_first", 0) + 1
        return n % ROOM_FIRST_POLLS == 1

    def _my_games(self, seq, body):
        if len(body) < 5:
            return self._error(seq, E_BAD_BODY)
        gen, flags, total, start, n = body[:5]
        if flags & (MYG_UNREAD | MYG_CLEAR) and self.links:
            self.links.card_unread = bool(flags & MYG_UNREAD)
        if flags & MYG_UNREAD:
            log.info("MY_GAMES: the Saturn's card did not answer")
            self.client_games, self.client_part = None, {}
            return self._ok(seq)
        if flags & MYG_CLEAR:
            if self.client_games is not None:
                log.info("MY_GAMES: cleared; the online folders' list again")
            self.client_games, self.client_part = None, {}
            return self._ok(seq)
        off, part = 5, []
        for _ in range(n):
            if off + 5 > len(body):
                return self._error(seq, E_BAD_BODY)
            gid = struct.unpack(">I", body[off:off + 4])[0]
            t, off = _lenstr(body, off + 4, TITLE_MAX)
            if t is None:
                return self._error(seq, E_BAD_BODY)
            part.append((gid, _ascii(t).upper()))
        if start + n > total:
            return self._error(seq, E_BAD_BODY)
        if self.client_part.get("gen") != gen:
            self.client_part = {"gen": gen}
        self.client_part[start] = part
        got = sum(len(v) for k, v in self.client_part.items() if k != "gen")
        if got >= total:
            self.client_games = {g: t for k, v in self.client_part.items() if k != "gen" for g, t in v if g}
            self.client_part = {}
            if self.links:
                self.links.card_unread = False
            log.info("MY_GAMES: %d game%s from the Saturn%s", len(self.client_games),
                     "" if len(self.client_games) == 1 else "s",
                     "".join("\n  %08X %s" % kv for kv in sorted(self.client_games.items())))
        return encode(T_OK, seq, bytes([0, min(got, 255)]))

    def _hung_up(self, call, body):
        """A BYE nobody calls back from: the menu's plain one. A disc's, or any without --keep-line, may be on its way
        back to the menu, whose own call then wants the seat."""
        L = self.links
        return (self.line.keep_s and body[:1] != bytes([BYE_KEEP]) and call.get("hello_game") == 0 and
                bool(call["caps"] & CAP_LOADS_DISCS) and
                not (call.get("loading") or call.get("returning") or L.presence.loading or L.presence.returning))

    def _loading(self, call, seq, body):
        if len(body) < 5:
            return self._error(seq, E_BAD_BODY)
        game, status = struct.unpack(">IB", body[:5])
        if self.load and self.load[0] == game:
            self.load = None
        L = self.links
        if game == LOBBY_PICK:
            self.menu_disc, call["was_reset"] = None, False     # sent back once: if it comes back, it stays
            if L:
                L.news.hold()
            self.return_sent = call["returning"] = True
            log.info("LOADING the menu: our Saturn goes back to the menu that launched its disc (%s)",
                     "it cannot" if status == LD_FAILED else "returning")
            return self._ok(seq)
        if status == LD_FAILED:
            log.info("LOADING %08X: the Saturn cannot load it", game)
            if L and L.partner.want == game:
                L.partner.drop("our Saturn cannot load it")
            if self.pick == game:
                self._set_pick(0)
            return self._ok(seq)
        log.info("LOADING %08X %s", game, (self.client_games or {}).get(game, ""))
        if L and L.partner.want == game:
            self.loaded_t = L.partner.want_t
        call["loading"] = True
        self.launch_at = None
        self.loading_until, self.loading_s = self.clock() + LOAD_HOLD_S, LOAD_HOLD_S
        if L:
            L.presence.loading = True
            L.partner.want_launch = bool(game) and L.partner.want == game
        if game:
            self._set_pick(game, LOAD_HOLD_S)
        if L:
            L._info_all()
        return self._ok(seq)

    def _error(self, seq, code, arg=0):
        return encode(T_ERROR, seq, bytes([code, arg]))

    def _ok(self, seq):
        return encode(T_OK, seq, b"\x00\x00")

    def _set_game(self, body, off):
        if len(body) < off + 4:
            return False
        game = struct.unpack(">I", body[off:off + 4])[0]
        title, end = _lenstr(body, off + 4, TITLE_MAX)
        if title is None:
            return False
        self.game, self.title = game, _ascii(title)
        if self.links:
            self.links.set_local(game=self.game, title=self.title)
        return True

    def _hello_disc(self, body):
        """Our Saturn's disc ids (HELLO after the title; a disc before them sends none) and its file's here, given to
        the links for DiscCheck. Returns HELLO's log text."""
        _, end = _lenstr(body, 9, TITLE_MAX)
        sat = struct.unpack(">II", body[end:end + 8]) if end + 8 <= len(body) else (0, 0)
        g = self.shelf.find(self.game) if self.game else None
        here = tuple((g.get("disc") if g else None) or (0, 0))
        if self.game and self.links:
            self.links.set_disc(self.game, sat, here)
        if sat[0] and here[0] and sat != here:
            log.info("our Saturn's disc %08X build %08X is not the disc file's here (%08X %08X, %s)", sat[0], sat[1],
                     here[0], here[1], g["cue"])
        return "; disc %08X build %08X" % sat if sat[0] else ""

    def _save_put(self, call, seq, body):
        """SAVE_PUT total u16, off u16, piece: our Saturn's save for its disc, in order (total 0: it has none)."""
        if len(body) < 4:
            return self._error(seq, E_BAD_BODY)
        total, off = struct.unpack(">HH", body[:4])
        piece = body[4:]
        if total > SAVE_MAX or off + len(piece) > total:
            return self._error(seq, E_BAD_BODY)
        if off == 0:
            call["save_in"] = bytearray(total)
            if self.links:
                self.links.save_total = total
        buf = call.get("save_in")
        if buf is None or len(buf) != total:
            return self._error(seq, E_BAD_BODY)
        buf[off:off + len(piece)] = piece
        if self.links:
            self.links.save_t = self.links.clock()
        if off + len(piece) == total and self.links:
            self._save_here("SAVE_PUT", bytes(buf))
        return self._ok(seq)

    def _save_here(self, how, save, packed=None):
        """Our Saturn's save for its disc is here, whole (b"": it has none)."""
        L = self.links
        L.my_save, L.my_packed, L.my_save_game, L.save_due = save, packed, self.game, False
        self.saves.pop(self.game, None)
        if save:
            self.saves[self.game] = (save, packed)
        while len(self.saves) > SAVES_KEPT:
            self.saves.popitem(last=False)
        log.info("%s: our Saturn's save for %08X: %s%s", how, self.game, "%d bytes" % len(save) if save else "none",
                 ", packed %d" % len(packed) if packed and len(packed) < len(save) else "")

    def _save_have(self, seq, body):
        """SAVE_HAVE total u16, crc u32: the save our Saturn has now -> OK arg 1, it is here (total 0: it has none, and
        that is taken); 0: send it."""
        if len(body) < 6 or not self.links:
            return self._error(seq, E_BAD_BODY)
        total, crc = struct.unpack(">HI", body[:6])
        if total > SAVE_MAX:
            return self._error(seq, E_BAD_BODY)
        L = self.links
        L.save_t = L.clock()
        save, packed = self.saves.get(self.game, (b"", None)) if total else (b"", None)
        if total and (len(save) != total or save_crc(save) != crc):
            return encode(T_OK, seq, b"\0\0")
        L.save_total = len(packed or save)
        self._save_here("SAVE_HAVE", save, packed)
        return encode(T_OK, seq, b"\0\1")

    def _save_zput(self, call, seq, body):
        """SAVE_ZPUT total u16, crc u32, packed u16, off u16, piece: our Saturn's save, packed (packed == total: plain),
        in order. The last piece is refused when it does not unpack to that length and CRC."""
        if len(body) < 11 or not self.links:
            return self._error(seq, E_BAD_BODY)
        head, (total, crc, size, off), piece = body[:8], struct.unpack(">HIHH", body[:10]), body[10:]
        if total > SAVE_MAX or not 0 < size <= total or off + len(piece) > size:
            return self._error(seq, E_BAD_BODY)
        L = self.links
        if off == 0:
            call["save_z"] = (head, bytearray())
            L.save_total = size         # what the modem carries: _save_time's wait is for that
        was, buf = call.get("save_z", (None, b""))
        if was != head or off > len(buf):
            return self._error(seq, E_BAD_BODY)
        buf[off:off + len(piece)] = piece
        L.save_t = L.clock()
        if len(buf) == size:
            packed = bytes(buf)
            save = packed if size == total else save_unpack(packed, total)
            if save is None or save_crc(save) != crc:
                log.warning("SAVE_ZPUT: our Saturn's save for %08X did not unpack to what it said: refused", self.game)
                return self._error(seq, E_BAD_BODY)
            self._save_here("SAVE_ZPUT", save, packed)
        return self._ok(seq)

    def _save_zq(self, call, seq, body):
        """SAVE_ZQ off u16, piece u8 -> SAVE_Z has u8 (SAVE's), total u16, crc u32, packed u16, off u16, up to `piece`
        bytes of the packed save (packed == total: plain; piece 0: only the head)."""
        if len(body) < 3 or not self.links:
            return self._error(seq, E_BAD_BODY)
        off, size = struct.unpack(">HB", body[:3])
        L = self.links
        L.save_t = L.clock()
        ls = L.ls
        live = ls is not None and ls.sid is not None
        if live and not self._ls_offered(call):
            log.info("SAVE_ZQ: refused, the session is not the one our Saturn was offered")
            return self._error(seq, E_BUSY)
        if not live or ls.shared_save.data is None:
            return encode(T_SAVE_Z, seq, bytes(SAVE_Z_HEAD))
        if ls.shared_save.packed is None:           # before our Saturn's GO: no game is on this line, nor starts without it
            ls.shared_save.packed = save_pack(ls.shared_save.data)
        piece = ls.shared_save.packed[off:off + min(size, 126 - SAVE_Z_HEAD)]
        return encode(T_SAVE_Z, seq, struct.pack(">BHIHH", SAVE_OWN if ls.host else 1, len(ls.shared_save.data), save_crc(ls.shared_save.data),
                                                 len(ls.shared_save.packed), off) + piece)

    def _ls_offered(self, call):
        """The session is the one whose START this call last had, its save here: its SAVE? and GO go through. False: it
        began again since, or still waits for the host's save."""
        ls = self.links.ls
        return not ls.shared_save.waiting and call.get("ls_offered", ls.sid) == ls.sid

    def _save_q(self, call, seq, body):
        """SAVE? off u16 [piece u8] -> SAVE has u8 (0: no shared save in this session; SAVE_OWN: it is our Saturn's
        own, the host's, so its game writes it back), total u16, off u16, piece (SAVE_PIECE, or the size asked for up to
        SAVE_PIECE_MAX). E_BUSY, never 0, for a session that is not (yet) the Saturn's to start (_ls_offered)."""
        if len(body) < 2:
            return self._error(seq, E_BAD_BODY)
        off = struct.unpack(">H", body[:2])[0]
        size = min(body[2], SAVE_PIECE_MAX) if len(body) >= 3 and body[2] else SAVE_PIECE
        if self.links:
            self.links.save_t = self.links.clock()
        ls = self.links.ls if self.links else None
        live = ls is not None and ls.sid is not None
        if live and not self._ls_offered(call):
            log.info("SAVE?: refused, the session is not the one our Saturn was offered")
            return self._error(seq, E_BUSY)
        blob = ls.shared_save.data if live else None
        if blob is None:
            return encode(T_SAVE, seq, struct.pack(">BHH", 0, 0, 0))
        has = SAVE_OWN if ls.host else 1
        return encode(T_SAVE, seq, struct.pack(">BHH", has, len(blob), off) + blob[off:off + size])

    def handle(self, call, ftype, seq, body):
        """Reply bytes for one request, or None."""
        if self.links and self.links.ls:
            self.links.ls.boot.saturn_spoke()
        if ftype == T_HELLO:
            if len(body) < 5:
                return self._error(seq, E_BAD_BODY)
            ver, caps = body[0], struct.unpack(">I", body[1:5])[0]
            if ver < MIN_SATURN_VERSION:
                log.info("HELLO from version %d refused (helper needs %d)", ver, MIN_SATURN_VERSION)
                return self._error(seq, E_VERSION, VERSION)
            prev = call.get("hello_game") if call["hello"] else None
            if not self._set_game(body, 5):
                return self._error(seq, E_BAD_BODY)
            early = self._hello_disc(body) if ROOM_PROGRAMS.get(self.game) else None    # known before INFO says it is here
            # the disc's second HELLO only adds CAP_LOADS_DISCS (a Satiator found); any other repeat is a reset
            again = prev == self.game and not call["caps"] & CAP_LOADS_DISCS and caps == call["caps"] | CAP_LOADS_DISCS
            same_line = call["hello"] or call.get("kept_line", False)
            call.update(hello=True, ver=ver, caps=caps, hello_game=self.game, stated=False, room_first=0)
            self.saturn_ver, self.saturn_caps = ver, caps
            if not self.game:
                self.sat_menu = bool(caps & CAP_LOADS_DISCS)
                self.menu_title = self.title    # a menu or a switchboard disc: the page's theme may follow it
            call["was_reset"] = self._was_reset(caps, same_line)
            if self.client_games is not None and not caps & CAP_LOADS_DISCS and self.game and \
                    self.game not in self.client_games:
                log.info("the Saturn's game list dropped: %08X %r is not in it", self.game, self.title)
                self.client_games, self.client_part = None, {}
            if self.links:
                self.links.rooms_client = bool(caps & CAP_ROOMS)
                self.links.pings_client = bool(caps & CAP_PINGS) or self.title == AETHER_TITLE
                self.links.roster_client = bool(caps & CAP_ROSTER) and ver >= LOBBY_SATURN_VERSION
                self.links.presence.slow_back = bool(self.game) and not caps & (CAP_MENU_RETURN | CAP_LOADS_DISCS)
                self.links.seats_client = bool(caps & CAP_ROOM_SEATS)
                self.links.links_client = bool(caps & CAP_LINKS)
                self.links.status_client = ver >= STATUS_SATURN_VERSION
                self.links.menu_ver = ver if caps & CAP_LOADS_DISCS and not self.game else 0
                self.links.card_unread = self.links.card_unread and self.links.menu_ver >= STATUS_SATURN_VERSION
            self.client_part = {}       # a page from another call is no part of this one's list
            was = call.pop("relay_game", 0)
            name = self.player.load()
            returning = self.launch_lobby if self.launch_at is not None else 0
            self.launch_at = self.load = self.loading_until = None
            self.launch_lobby, self.in_hello, self.lobby_loading = 0, True, False
            self.own_back = self.press_reset = False
            self._set_pick(0)
            self.shelf.refresh()
            if self.links:
                L = self.links
                # a Saturn nobody sits at (CAP_UNATTENDED: a test card driven remotely) is never idle; not CAP_DEBUG,
                # which every switchboard disc sends (sbc.h SB_CAPS)
                L.presence.touch_counts = ver >= LOBBY_SATURN_VERSION and not caps & CAP_UNATTENDED
                L.presence.touch()
                L.presence.loading = L.partner.want_launch = L.reset_needed = False
                if not again:
                    L.relay.end("re-attach")
                    if L.ls and not L.ls.boot.reattach() and L.ls.active:
                        L.ls.end("our Saturn re-attached")
                    L.partner.clear_ready("HELLO", forget=ver < LOBBY_SATURN_VERSION)
                L.my_save, L.my_packed, L.save_total, L.save_due = None, None, 0, bool(caps & CAP_SAVE)
                L.set_local(name=name, where=W_SWITCHBOARD, partner=NO_HID)
                L.presence.set_here(True)
            if returning and not self.launch_lobby:
                self._game_over(returning, "its switchboard came back")
            self.in_hello = False
            L = self.links
            if caps & CAP_LOADS_DISCS and L and L.partner.want and L.partner.want != self.game and (L.rooms.our_start.current or L.partner.peer()):
                if self.loaded_t == L.partner.want_t:
                    log.info("pending start %08X: our Saturn said LOADING and came back on %08X; not loaded again",
                             L.partner.want, self.game)
                else:
                    self.load = (L.partner.want, LOAD_PARTNER)
                    log.info("pending start %08X: our Saturn loads it (LOAD on its next POLL)", L.partner.want)
            reboot = L.ls.boot.reloading() if L and L.ls else 0
            if caps & CAP_LOADS_DISCS and reboot and reboot != self.game and not L.ls.boot.reload_sent:
                self.load, L.ls.boot.reload_sent = (reboot, LOAD_PARTNER), True
                log.info("boot retry %08X: our Saturn loads it again (LOAD on its next POLL)", reboot)
            if L and L.presence.returning and self.game and caps & CAP_MENU_RETURN and not self.return_sent and \
                    (self.sat_menu or caps & CAP_LOADS_DISCS):
                self.load = (LOBBY_PICK, LOAD_RETURN)
                log.info("back to the room: our Saturn's switchboard returns to the Satiator menu (LOAD)")
            if self.lab:  # lab mode hook (helper/lab_mode.py): a game step answers the front with T_LOAD (lab_game.py)
                self.lab.on_hello(caps, self.game)
            disc = self._hello_disc(body) if early is None else early
            log.info("HELLO ver %d caps %08X game %08X %r; name %r%s%s", ver, caps, self.game, self.title, name,
                     "; back from %08X" % was if was else "", disc)
            nb = name.encode("ascii")
            caps_out = CAPS if self.links else CAPS & ~(CAP_PEERS | CAP_PLAY)
            if ver < STATUS_SATURN_VERSION:
                caps_out &= ~(CAP_ROOM_STATUS | CAP_DISC_REPORT)
            if self.links and self.links.seats_client:
                caps_out |= CAP_ROOM_SEATS
            caps_out |= caps & (CAP_SAVE_PACKED | CAP_LINKS) if self.links else 0
            if self.launcher and self.launcher.available():
                caps_out |= CAP_LAUNCH
            if self.lobby_disc_here():
                caps_out |= CAP_LOBBY_DISC
            if self.lab:  # lab mode hook (helper/lab_mode.py)
                caps_out |= self.lab.caps()
            caps_out |= self.debug_caps
            if self.line.keep_s:
                caps_out |= CAP_KEEP_LINE
            body_out = bytes([VERSION]) + struct.pack(">I", caps_out) + bytes([len(nb)]) + nb + struct.pack(">I", was)
            pend = self._pending()
            if ver >= LOBBY_SATURN_VERSION and pend:
                body_out += struct.pack(">I", pend[0]) + _pack_str(pend[1], 12)
                log.info("pending start: %08X with %s", pend[0], pend[1])
            return encode(T_WELCOME, seq, body_out)
        if ftype not in self.KNOWN:
            log.debug("type %02X ignored", ftype)
            return None
        if not call["hello"]:
            return self._error(seq, E_NEED_HELLO)
        if self.links and (ftype != T_POLL or call["ver"] < LOBBY_SATURN_VERSION or (len(body) >= 2 and body[1] & 1)) and \
                not (ftype == T_ROOM_DO and body[:1] == bytes([RO_DISC])):      # sent by the menu, not its player
            self.links.presence.touch()
        if ftype == T_SAVE_PUT:
            return self._save_put(call, seq, body)
        if ftype == T_SAVE_Q:
            return self._save_q(call, seq, body)
        if ftype == T_SAVE_HAVE:
            return self._save_have(seq, body)
        if ftype == T_SAVE_ZPUT:
            return self._save_zput(call, seq, body)
        if ftype == T_SAVE_ZQ:
            return self._save_zq(call, seq, body)
        if ftype == T_SET_NAME:
            raw, _ = _lenstr(body, 0, 12)
            name = _ascii(raw).strip() if raw is not None else ""
            if not NAME_RE.fullmatch(name):
                log.info("SET_NAME %r refused", raw)
                return self._error(seq, E_BAD_NAME)
            try:
                self.player.save(name)
            except OSError as e:
                log.warning("SET_NAME %r: cannot write %s (%s)", name, self.player.path, e)
                return self._error(seq, E_STORE)
            log.info("SET_NAME %r stored in %s", name, self.player.path)
            if self.links:
                self.links.set_local(name=name)
            return self._ok(seq)
        if ftype == T_MY_GAME:
            same = len(body) >= 4 and struct.unpack(">I", body[:4])[0] == self.game
            if self.links and not same:     # the switchboard repeats HELLO's game: a start agreed since then stands
                self.links.partner.clear_ready("MY_GAME")
            if not self._set_game(body, 0):
                return self._error(seq, E_BAD_BODY)
            if self.pick == self.game:
                self._set_pick(0)
            log.info("MY_GAME %08X %r", self.game, self.title)
            if self.lab:    # lab mode hook: a game step's session file is published now (lab_game.py)
                self.lab.on_my_game(self.game)
            return self._ok(seq)
        if ftype == T_POLL:
            if call.get("was_reset"):
                self._reset_back(call)
            if self.links and self.links.presence.returning and not call.get("returning") and \
                    not (self.load and self.load[0] == LOBBY_PICK):
                self.links.presence.set_returning(False)
            start = self.links.relay.start_body() if self.links else None
            ls = self.links.ls if self.links else None
            if ls and ls.boot.pending and not ls.shared_save.waiting and ls.game == self.game:
                start = ls.boot.pending
                call["ls_offered"] = ls.sid
            if start:
                return encode(T_START, seq, start)
            load = self._load_body()
            if load and not self._room_first(call):
                return encode(T_LOAD, seq, load)
            call["stated"] = not load       # it reads its room now; no more STATEs once a LOAD stands
            busy = F_GAMES_BUSY if self._games_busy() else 0
            if not self.links:
                return encode(T_STATE, seq, bytes([busy, 0]))
            gen = self.pick_list()[1] if call["ver"] >= LOBBY_SATURN_VERSION else 0
            return encode(T_STATE, seq, self.links.view.state_body(call["ver"] >= PICK_SATURN_VERSION, busy, call["ver"],
                                                              body[0] if body else 0, gen,
                                                              body[2] if len(body) >= 3 else None))
        if ftype == T_TITLE_Q:
            if len(body) < 4:
                return self._error(seq, E_BAD_BODY)
            game = struct.unpack(">I", body[:4])[0]
            title = self.links.view.title_for(game) if self.links else (self.title if game == self.game else "")
            return encode(T_TITLE, seq, body[:4] + _pack_str(title, TITLE_MAX))
        if ftype == T_BYE:
            log.info("BYE reason %d", body[0] if body else 0)
            self.menu_disc, call["was_reset"] = None, False
            if self.links:
                self.links.presence.said_bye = True
                if self._hung_up(call, body):
                    self.links.rooms.leave_all("our player hung up")
            call["close"] = "BYE: the Saturn hangs up"
            call["linger"] = True
            call["keep"] = body[:1] == bytes([BYE_KEEP])
            return self._ok(seq)
        if ftype == T_GAMES_Q:
            busy = self._games_busy()
            if call["ver"] >= LOBBY_SATURN_VERSION and self.links:
                rows, gen = self.pick_list()
                return encode(T_GAMES, seq, self.shelf.page(body[0] if body else 0, rows, gen, busy))
            if self.client_games is not None:
                rows = [(gid, GAME_HERE, t) for gid, t in self.mine()[0]]
                return encode(T_GAMES, seq, self.shelf.page(body[0] if body else 0, rows, self.games_source()[0], busy))
            return encode(T_GAMES, seq, self.shelf.page(body[0] if body else 0))
        if ftype == T_PICK:
            return self._pick(seq, body)
        if ftype == T_MY_GAMES:
            if call.get("was_reset") and len(body) >= 5:    # its one game: the card's list stays for the menu
                return encode(T_OK, seq, bytes([0, min(body[3] + body[4], 255)]))
            return self._my_games(seq, body)
        if ftype == T_LOADING:
            return self._loading(call, seq, body)
        if ftype == T_LT_GO:
            self.lt.begin(body)
            call["lt_go"] = True
            return encode(T_GO_ACK, seq)
        if not self.links:
            return self._error(seq, E_NO_LINKS)
        if ftype in (T_ROOMS_Q, T_ROOM_Q, T_ROOM_DO):
            if not self.links.rooms_client:
                self.links.rooms_client = True      # a program that reads rooms shows them (an invite reaches it)
                self.links._info_all()
            if ftype == T_ROOMS_Q:
                return encode(T_ROOMS, seq, self.links.rooms.screen.rooms_body(body[0] if body else 0))
            if ftype == T_ROOM_Q:
                return encode(T_ROOM, seq, self.links.rooms.screen.room_body(body[0] if body else 0))
            last = call.get("room_do")
            if last and last[:2] == (seq, body):
                return last[2]          # a resend (our answer was lost): CREATE or INVITE must not run twice
            reply = self._room_do(seq, body)
            call["room_do"] = (seq, body, reply)
            return reply
        if ftype == T_ONLINE:
            self.links.presence.set_online(bool(body[0]) if body else True)
            return self._ok(seq)
        if ftype in (T_ASK, T_ANSWER):
            if not body or (ftype == T_ANSWER and len(body) < 2):
                return self._error(seq, E_BAD_BODY)
            if ftype == T_ASK or body[1]:
                err = self.links.partner.ask(body[0])
            else:
                err = self.links.partner.decline(body[0])
            return self._error(seq, err) if err else self._ok(seq)
        if ftype == T_FIND:
            return self._find(seq, body)
        if ftype == T_CANCEL_FIND:
            self.links.finder.cancel()
            return self._ok(seq)
        if ftype == T_UNREADY:
            err = self.links.partner.unready()
            return self._error(seq, err) if err else self._ok(seq)
        if ftype in (T_READY, T_GO):
            if len(body) < 5:
                return self._error(seq, E_BAD_BODY)
            idx, game = body[0], struct.unpack(">I", body[1:5])[0]
            if ftype == T_READY:
                err = self.links.partner.ready(idx, game)
                return self._error(seq, err) if err else self._ok(seq)
            if self.links.ls and self.links.ls.boot.pending:
                if not self._ls_offered(call) or not self.links.ls.boot.go(game):
                    return self._error(seq, E_NO_MATCH)
                call["ls_go"] = self.links.presence.slow_back = True
                return encode(T_GO_ACK, seq)
            if not self.links.relay.go(idx, game):
                log.info("GO %d %08X refused: no such start pending", idx, game)
                return self._error(seq, E_NO_MATCH)
            call["go"] = True
            call["relay_game"] = game
            self.links.presence.slow_back = True
            return encode(T_GO_ACK, seq)
        if not body:
            return self._error(seq, E_BAD_BODY)
        return self._ok(seq) if self.links.drop(body[0]) else self._error(seq, E_NO_PEER)

    def _room_do(self, seq, body):
        """ROOM_DO: op u8, a u8, b u32 -> OK arg, or ERROR. a: a peer idx (0: us), a seat (FF: none) or a room."""
        if len(body) < 6:
            return self._error(seq, E_BAD_BODY)
        op, a, b = body[0], body[1], struct.unpack(">I", body[2:6])[0]
        R, L = self.links.rooms, self.links
        if op in DISC_REPORT_OPS:
            if len(body) >= 6 + DISC_REPORT:
                L.versions.report(body[6:])
            elif op == RO_DISC:
                return self._error(seq, E_BAD_BODY)
            elif not self.game and (b or op not in (RO_ANSWER, RO_SWITCH)):     # not a declined invite, nor a restart
                L.versions.menu_reports = False

        def hid_of(idx):
            if idx == 0:
                return L.hid
            p = L._peer_by_idx(idx)
            return p.hid if p is not None else None
        seat, more = None if a == SEAT_NONE else a, b""
        if op == RO_CREATE:
            err, arg = R.create(private=bool(a))
        elif op == RO_JOIN:
            rid = R.screen.by_handle(a)
            err, arg = R.join(rid, watch=bool(b)) if rid is not None else (E_NO_ROOM, 0)
        elif op == RO_LEAVE:
            err, arg = R.leave()
        elif op == RO_INVITE:
            h = hid_of(a)
            err, arg = R.invite(h) if h else (E_NO_PEER, 0)
        elif op == RO_ANSWER:
            rid = R.screen.by_handle(a)
            err, arg = R.answer(rid, bool(b)) if rid is not None else (E_NO_ROOM, 0)
        elif op == RO_GAME:
            err, arg = R.set_game(b)
            if err == E_NOT_IN_GAME and L.seats_client:
                lack = R.who_plays.lackers(b)
                more = bytes([len(lack)] + lack)
        elif op == RO_PRIVATE:
            err, arg = R.set_private(bool(a))
        elif op == RO_SEAT:
            h = hid_of(b & 0xFF)
            err, arg = R.seat(h, seat) if h else (E_NO_PEER, 0)
        elif op == RO_REQUEST:
            err, arg = R.request(seat)
        elif op == RO_GRANT:
            h = hid_of(a)
            err, arg = R.grant(h, bool(b)) if h else (E_NO_PEER, 0)
        elif op == RO_START:
            err, arg = R.start.press()
        elif op == RO_DECIDE:
            err, arg = R.start.decide(a)
        elif op == RO_END:
            err, arg = R.our_start.end_game()
        elif op == RO_KICK:
            h = hid_of(a)
            err, arg = R.kick(h) if h else (E_NO_PEER, 0)
        elif op == RO_SWITCH:
            err, arg = R.our_start.switch(b)
        elif op == RO_DELAY:
            err, arg = R.set_delay_mode(a)
        elif op == RO_PINGS:
            err, arg = R.set_ping_limit(a)
        elif op in (RO_WAIT, RO_UNWAIT):
            err, arg = R.wait(op == RO_WAIT)
        elif op in (RO_READY, RO_UNREADY):
            err, arg = R.set_ready(op == RO_READY)
        elif op == RO_DISC:
            err, arg = 0, 0
        else:
            return self._error(seq, E_BAD_BODY)
        log.info("ROOM_DO %d %d %08X -> %s", op, a, b, "error %d" % err if err else "OK %d" % arg)
        return encode(T_ERROR, seq, bytes([err, 0]) + more) if err else encode(T_OK, seq, bytes([0, min(arg, 255)]))

    def _find(self, seq, body):
        if len(body) < 3 or body[2] > ROLE_DIRECT:
            return self._error(seq, E_BAD_BODY)
        room = body[:2]
        if room != b"\x00\x00" and not all(0x30 <= b <= 0x39 for b in room):
            return self._error(seq, E_BAD_BODY)
        role, addr = body[2], None
        if role == ROLE_DIRECT:
            raw, _ = _lenstr(body, 3, 32)
            addr = parse_address(_ascii(raw)) if raw is not None else None
            if addr is None:
                return self._error(seq, E_BAD_BODY)
        if not self.links.finder.start(room.decode() if room != b"\x00\x00" else None, role, addr):
            return self._error(seq, E_FULL, MAX_PEERS)
        return self._ok(seq)


# -- the browser companion: a page on the home network for this helper's player (notes/design.md, "Companion") --

