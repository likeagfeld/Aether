class Helper:
    """Answers our Saturn's requests on the helper call, one at a time (handle); one instance outlives every call. What
    its own games, discs, saves and room requests need is in the parts."""

    def __init__(self, player_file, links=None, shelf=None, launcher=None, clock=None, lobby_return=True, lt_log=None):
        self.player = PlayerFile(player_file)
        self.lobby_return = lobby_return
        self.in_hello = self.in_end = False     # inside a HELLO, inside the end of a call
        self.links = links  # type: Links
        self.shelf = shelf or GameShelf(folders=[])
        self.launcher = launcher
        self.clock = clock or (links.clock if links else time.monotonic)
        self.our_games = OurGames(self)
        self.launch = DiscLaunch(self)
        self.loads = SaturnLoads(self)
        self.trip = MenuTrip(self)
        self.saves = SaveRequests(self)
        self.room_requests = RoomRequests(self)
        self.hello = SaturnHello(self)
        self.answers, self.asks_others = self._answers()
        self.game = 0
        self.title = ""
        self.pick = 0
        self.pick_until = None
        self.saturn_ver = self.saturn_caps = 0
        self.menu_title = ""            # the HELLO title of our Saturn's last program (game 0); a game's HELLO keeps it
        self.away_since = self.clock()
        self.lt = LinkTest(links, self.clock, lt_log)
        self.lab = None                 # lab mode hook (helper/lab_mode.py): lab_mode.attach sets it
        self.debug_caps = 0             # --debug-remote: CAP_DEBUG in WELCOME
        self.agent_notes = None         # attach_agent_notes: note.in / note.out beside the state file
        self.line = links.line if links else SaturnLine()
        # a MiSTer's daemon keeps it
        self.line.survives_reset = lambda: bool(self.launcher and self.launcher.available())
        if links:
            links.lt = self.lt
            links.on_want = self.launch.for_start
            links.rooms.our_start.on_start = lambda game: self.launch.for_start(game, "the room's start")
            links.rooms.our_start.on_unstart = self.launch.start_ended
            links.rooms.title_of = lambda game: dict(self.our_games.mine()[0]).get(game, "")
            links.on_game_over = self.launch.game_over
            links.hook_reset = self.launch.hook_resets
            links.leave_to_room = self.launch.leave_to_room
            links.start_cancelled = self.launch.start_cancelled
            links.has_menu, links.going_home = self.trip.can, self.trip.on_way
            links.retry_boot = self.launch.retry_boot
            links.games_source = self.our_games.source
            links.file_ids = self.our_games.file_ids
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

    def set_pick(self, game, hold=PICK_S):
        self.pick = game
        self.pick_until = self.clock() + hold if game else None
        if self.links:
            self.links.set_local(pick=game)

    def next_due(self):
        due = [t for t in (self.launch.at, self.pick_until, self.loads.until) if t is not None] + self.trip.next_due()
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
        self.trip.tick(now)
        if self.lab:  # lab mode hook (helper/lab_mode.py)
            self.lab.tick()
        if self.agent_notes:
            self.agent_notes.tick()
        if self.launch.at is not None and now >= self.launch.at:
            self.launch.go(now)
        if self.pick_until is not None and now >= self.pick_until:
            log.info("pick %08X expired: no HELLO from that disc", self.pick)
            self.set_pick(0)
        if self.loads.until is not None and now >= self.loads.until:
            log.info("LOADING lapsed: no HELLO in %.0f s", self.loads.secs)
            self.loads.until = None
            # its room and seat stay held (returning) for a late one
            if self.launch.lobby_loading and self.launch.own_back:
                self.launch.own_back, self.launch.press_reset = False, True
                log.warning("back to the room: its own disc has not called back; our player must press Reset")
            self.launch.lobby_loading = False
            if self.links:
                self.links.presence.loading = self.links.partner.want_launch = False
                self.links._info_all()

    def _pick(self, call, seq, body):
        if len(body) < 4:
            return self.error(seq, E_BAD_BODY)
        game = struct.unpack(">I", body[:4])[0]
        if game == LOBBY_PICK:
            return self.launch.back_to_lobby(seq)
        partner = self.links.partner.peer() if self.links else None
        if partner is not None and self.saturn_ver >= LOBBY_SATURN_VERSION:
            rows, _ = self.our_games.pick_list()
            row = next((r for r in rows if r[0] == game), None)
            if row is not None and not row[1] & GAME_PLAYABLE:
                return self.error(seq, E_NOT_PLAYABLE, row[1])
            err = self.links.partner.pick(game)
            if err:
                return self.error(seq, err)
            if game == self.game:
                self.set_pick(0)
                log.info("PICK %08X: this disc; starting it with %s", game, partner.label())
                return encode(T_OK, seq, bytes([0, PICK_THIS_DISC]))
        elif game == self.game:
            self.set_pick(0)
            return self.ok(seq)
        if self.saturn_caps & CAP_LOADS_DISCS:
            self.launch.at, self.launch.lobby = None, 0
            self.loads.next_load = (game, LOAD_OWN)
            self.set_pick(game)
            log.info("PICK %08X: our Saturn loads it", game)
            return encode(T_OK, seq, bytes([0, PICK_LOAD_IT]))
        g = self.shelf.find(game) if self.our_games.from_saturn is None else None
        launch = bool(g and self.launcher and self.launcher.available())
        if launch:
            path = self.shelf.mgl_path(g["cue"])
            try:
                self.launcher.write_mgl(path)
            except OSError as e:
                log.warning("PICK %08X: cannot write %s: %s", game, self.launcher.mgl, e)
                return self.error(seq, E_LAUNCH)
            self.launch.lobby = 0
            self.launch.at = self.clock() + LAUNCH_DELAY_S
            self.launch.until, self.launch.waited = self.launch.at + LAUNCH_WAIT_S, False
            if self.links and self.links.partner.want == game:
                self.links.partner.want_launch = True
        self.set_pick(game)
        log.info("PICK %08X %s%s", game, g["title"] if g else "(not in the games folder)",
                 "; loading %s" % self.shelf.mgl_path(g["cue"]) if launch else "; the player swaps the disc")
        return encode(T_OK, seq, bytes([0, PICK_LOADING if launch else PICK_PUT_IN]))

    def new_call(self):
        return {"hello": False, "ver": 0, "caps": 0}

    def pending(self):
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
            self.saturn_caps, self.loads.next_load = 0, None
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

    def _hung_up(self, call, body):
        """A BYE nobody calls back from: the menu's plain one. A disc's, or any without --keep-line, may be on its way
        back to the menu, whose own call then wants the seat."""
        L = self.links
        return (self.line.keep_s and body[:1] != bytes([BYE_KEEP]) and call.get("hello_game") == 0 and
                bool(call["caps"] & CAP_LOADS_DISCS) and
                not (call.get("loading") or call.get("returning") or L.presence.loading or L.presence.returning))

    def error(self, seq, code, arg=0):
        return encode(T_ERROR, seq, bytes([code, arg]))

    def ok(self, seq):
        return encode(T_OK, seq, b"\x00\x00")

    def set_game(self, body, off):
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

    def _answers(self):
        """What answers each request, as (call, seq, body) -> reply bytes; and those that need the other helpers."""
        return {
            T_HELLO: self.hello.answer, T_SET_NAME: self._set_name, T_MY_GAME: self._my_game, T_POLL: self._poll,
            T_TITLE_Q: self._title, T_BYE: self._bye, T_GAMES_Q: self._games, T_PICK: self._pick,
            T_MY_GAMES: self.our_games.on_my_games, T_LOADING: self.loads.on_loading, T_LT_GO: self._link_test,
            T_SAVE_PUT: self.saves.put, T_SAVE_Q: self.saves.piece, T_SAVE_HAVE: self.saves.have,
            T_SAVE_ZPUT: self.saves.put_packed, T_SAVE_ZQ: self.saves.packed_piece,
        }, {
            T_ROOMS_Q: self.room_requests.rooms, T_ROOM_Q: self.room_requests.room,
            T_ROOM_DO: self.room_requests.do_once, T_FIND: self.room_requests.find, T_CANCEL_FIND: self._cancel_find,
            T_ONLINE: self._online, T_ASK: self._ask, T_ANSWER: self._answer, T_READY: self._ready,
            T_UNREADY: self._unready, T_GO: self._go, T_DROP: self._drop,
        }

    def handle(self, call, ftype, seq, body):
        """Reply bytes for one request, or None."""
        if self.links and self.links.ls:
            self.links.ls.boot.saturn_spoke()
        if ftype == T_HELLO:
            return self.answers[ftype](call, seq, body)
        if ftype not in self.answers and ftype not in self.asks_others:
            log.debug("type %02X ignored", ftype)
            return None
        if not call["hello"]:
            return self.error(seq, E_NEED_HELLO)
        alone = ftype == T_POLL and call["ver"] >= LOBBY_SATURN_VERSION and not (len(body) >= 2 and body[1] & 1)
        by_menu = ftype == T_ROOM_DO and body[:1] == bytes([RO_DISC])
        if self.links and not alone and not by_menu:        # its player did something
            self.links.presence.touch()
        if ftype in self.answers:
            return self.answers[ftype](call, seq, body)
        if not self.links:
            return self.error(seq, E_NO_LINKS)
        return self.asks_others[ftype](call, seq, body)

    def _set_name(self, call, seq, body):
        raw, _ = _lenstr(body, 0, 12)
        name = _ascii(raw).strip() if raw is not None else ""
        if not NAME_RE.fullmatch(name):
            log.info("SET_NAME %r refused", raw)
            return self.error(seq, E_BAD_NAME)
        try:
            self.player.save(name)
        except OSError as e:
            log.warning("SET_NAME %r: cannot write %s (%s)", name, self.player.path, e)
            return self.error(seq, E_STORE)
        log.info("SET_NAME %r stored in %s", name, self.player.path)
        if self.links:
            self.links.set_local(name=name)
        return self.ok(seq)

    def _my_game(self, call, seq, body):
        same = len(body) >= 4 and struct.unpack(">I", body[:4])[0] == self.game
        if self.links and not same:     # the switchboard repeats HELLO's game: a start agreed since then stands
            self.links.partner.clear_ready("MY_GAME")
        if not self.set_game(body, 0):
            return self.error(seq, E_BAD_BODY)
        if self.pick == self.game:
            self.set_pick(0)
        log.info("MY_GAME %08X %r", self.game, self.title)
        if self.lab:    # lab mode hook: a game step's session file is published now (lab_game.py)
            self.lab.on_my_game(self.game)
        return self.ok(seq)

    def _poll(self, call, seq, body):
        """What our Saturn has to do next (START, LOAD), else what is new (STATE)."""
        if call.get("was_reset"):
            self.loads.reset_back(call)
        if self.links and self.links.presence.returning and not call.get("returning") and \
                not (self.loads.next_load and self.loads.next_load[0] == LOBBY_PICK):
            self.links.presence.set_returning(False)
        start = self.links.relay.start_body() if self.links else None
        ls = self.links.ls if self.links else None
        if ls and ls.boot.pending and not ls.shared_save.waiting and ls.game == self.game:
            start = ls.boot.pending
            call["ls_offered"] = ls.sid
        if start:
            return encode(T_START, seq, start)
        load = self.loads.body()
        if load and not self.loads.room_first(call):
            return encode(T_LOAD, seq, load)
        call["stated"] = not load       # it reads its room now; no more STATEs once a LOAD stands
        busy = F_GAMES_BUSY if self.our_games.busy() else 0
        if not self.links:
            return encode(T_STATE, seq, bytes([busy, 0]))
        gen = self.our_games.pick_list()[1] if call["ver"] >= LOBBY_SATURN_VERSION else 0
        return encode(T_STATE, seq,
                      self.links.view.state_body(call["ver"] >= PICK_SATURN_VERSION, busy, call["ver"],
                                                 body[0] if body else 0, gen,
                                                 body[2] if len(body) >= 3 else None))

    def _title(self, call, seq, body):
        if len(body) < 4:
            return self.error(seq, E_BAD_BODY)
        game = struct.unpack(">I", body[:4])[0]
        title = self.links.view.title_for(game) if self.links else (self.title if game == self.game else "")
        return encode(T_TITLE, seq, body[:4] + _pack_str(title, TITLE_MAX))

    def _bye(self, call, seq, body):
        log.info("BYE reason %d", body[0] if body else 0)
        self.loads.menu_disc, call["was_reset"] = None, False
        if self.links:
            self.links.presence.said_bye = True
            if self._hung_up(call, body):
                self.links.rooms.leave_all("our player hung up")
        call["close"] = "BYE: the Saturn hangs up"
        call["linger"] = True
        call["keep"] = body[:1] == bytes([BYE_KEEP])
        return self.ok(seq)

    def _games(self, call, seq, body):
        busy = self.our_games.busy()
        if call["ver"] >= LOBBY_SATURN_VERSION and self.links:
            if len(body) > 1 and body[1]:
                rows, gen, busy = self.our_games.of_player(body[1])
            else:
                rows, gen = self.our_games.pick_list()
            return encode(T_GAMES, seq, self.shelf.page(body[0] if body else 0, rows, gen, busy))
        if self.our_games.from_saturn is not None:
            rows = [(gid, GAME_HERE, t) for gid, t in self.our_games.mine()[0]]
            return encode(T_GAMES, seq,
                          self.shelf.page(body[0] if body else 0, rows, self.our_games.source()[0], busy))
        return encode(T_GAMES, seq, self.shelf.page(body[0] if body else 0))

    def _link_test(self, call, seq, body):
        self.lt.begin(body)
        call["lt_go"] = True
        return encode(T_GO_ACK, seq)

    def _done(self, seq, err):
        return self.error(seq, err) if err else self.ok(seq)

    def _online(self, call, seq, body):
        self.links.presence.set_online(bool(body[0]) if body else True)
        return self.ok(seq)

    def _ask(self, call, seq, body):
        return self._done(seq, self.links.partner.ask(body[0]) if body else E_BAD_BODY)

    def _answer(self, call, seq, body):
        if len(body) < 2:
            return self.error(seq, E_BAD_BODY)
        return self._done(seq, self.links.partner.ask(body[0]) if body[1] else self.links.partner.decline(body[0]))

    def _cancel_find(self, call, seq, body):
        self.links.finder.cancel()
        return self.ok(seq)

    def _ready(self, call, seq, body):
        if len(body) < 5:
            return self.error(seq, E_BAD_BODY)
        return self._done(seq, self.links.partner.ready(body[0], struct.unpack(">I", body[1:5])[0]))

    def _unready(self, call, seq, body):
        return self._done(seq, self.links.partner.unready())

    def _go(self, call, seq, body):
        """Our Saturn starts the game it was given the START of."""
        if len(body) < 5:
            return self.error(seq, E_BAD_BODY)
        idx, game = body[0], struct.unpack(">I", body[1:5])[0]
        if self.links.ls and self.links.ls.boot.pending:
            if not self.saves.offered(call) or not self.links.ls.boot.go(game):
                return self.error(seq, E_NO_MATCH)
            call["ls_go"] = self.links.presence.slow_back = True
            return encode(T_GO_ACK, seq)
        if not self.links.relay.go(idx, game):
            log.info("GO %d %08X refused: no such start pending", idx, game)
            return self.error(seq, E_NO_MATCH)
        call["go"] = True
        call["relay_game"] = game
        self.links.presence.slow_back = True
        return encode(T_GO_ACK, seq)

    def _drop(self, call, seq, body):
        if not body:
            return self.error(seq, E_BAD_BODY)
        return self.ok(seq) if self.links.drop(body[0]) else self.error(seq, E_NO_PEER)


# -- the browser companion: a page on the home network for this helper's player (notes/design.md, "Companion") --

