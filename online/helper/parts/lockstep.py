class Lockstep:
    """A game that all consoles play in step, frame for frame: one helper is its host, gathers every seat's pads and
    sends each frame's to all (or, Per player, every helper sends its own to every other). A room starts it, or a test's
    session file. This class holds the session itself and gives each part its turn (tick)."""

    def __init__(self, links, path=None):
        self.L = links  # type: Links
        self.cfg = None  # type: dict  # a session file's, as SessionFile read it
        self.rcfg = None  # type: dict  # a room's start: it replaces the session file while it stands
        self.last_tick = None           # when tick last ran (LS_HELD_UP_S)
        self.deliver = lambda data: False
        self.leaving = Leaving(self)
        self.host_delay = HostDelay(self)
        self.per_player = PerPlayer(self)
        self.own_turn = OwnTurn(self)
        self.state_checks = StateChecks(self)
        self.live_seats = LiveSeats(self)
        self.session_log = SessionLog(self)
        self.shared_save = SharedSave(self)
        self.session_file = SessionFile(self, path)
        self.session_start = SessionStart(self)
        self.boot = SaturnBoot(self)
        self.remote_pad = RemotePad(self)
        self.bundles = HostBundles(self)
        self.seat_pads = SeatPads(self)
        self.per_session = (self.shared_save, self.boot, self.remote_pad, self.bundles, self.seat_pads, self.leaving,
                            self.host_delay, self.per_player, self.own_turn, self.state_checks, self.live_seats,
                            self.session_log)
        self._reset()
        self.session_file.reload()

    def _reset(self):
        for part in self.per_session:
            part.reset()
        self.sid = None
        self.edge = None  # type: EdgeSession  # --sync edge: this session's (None: the host bundles, as ever)
        self.host = False
        self.src = None                 # our Saturn's source: its pad goes in whichever port plays it
        self.srcs = []                  # source -> helper id (a room's start) or name (a session file)
        self.ports = []                 # port -> source now, as the host last said (None: an idle pad)
        self.seats = self.delay = 0
        self.width = 1
        self.game = 0
        self.relay = None  # type: LsRelay  # the host's
        self.feed = None  # type: LsFeed
        self.active = False             # our Saturn said GO: its bytes are game frames
        self.host_hid = None
        self.recv = {}                  # helper id -> its seat, or None for a watcher (host)
        self.acked = set()
        self.edge_v2 = False            # a Per player session: EDGE_V2 on every helper
        self.t_first = None             # when bundle 0 went out (host)
        self.next_send = self.next_start = 0.0
        self.t0 = 0.0
        self.room = False               # a room's start: a console on its disc goes back to the room if it never plays
        self.probe = None               # --lag-probe's LagProbe for the session
        self.loc_void = 0               # host: a wait at a run under this one was a stretch's, and asks for nothing
        self.in_rate = {}               # helper id -> the datagrams of pads and turns it may send now (LS_IN_S)

    def my_seat(self):
        if self.rcfg:
            return self.rcfg["plays"].index(self.L.hid) if self.L.hid in self.rcfg["plays"] else None
        name = self.L.local["name"].upper()
        return self.cfg["seats"].index(name) if self.cfg and name in self.cfg["seats"] else None

    def my_src(self):
        if self.rcfg:
            srcs = self.rcfg["plays"] + list(self.rcfg["watchers"])
            return srcs.index(self.L.hid) if self.L.hid in srcs else None
        return self.my_seat()

    @property
    def seat(self):
        """Our Saturn's port now, or None while it plays none."""
        ports = self.relay.ports if self.relay else self.ports
        return ports.index(self.src) if self.src is not None and self.src in ports else None

    def port_of(self, hid):
        ports = self.relay.ports if self.relay else self.ports
        s = self.srcs.index(hid) if hid is not None and hid in self.srcs else None
        return ports.index(s) if s is not None and s in ports else None

    def _src_name(self, s):
        h = self.srcs[s] if s is not None and s < len(self.srcs) else None
        if isinstance(h, bytes):
            return self.L.rooms.name_of(h)
        return h or ("P%d" % (s + 1) if s is not None and s < self.seats else "a watcher")

    def _begin(self, sid, game, seats, delay, src, host_hid, width=1, srcs=(), edge=False, host_seat=0, nsrc=None):
        self._reset()
        self.leaving.leaver = None
        self.sid, self.game, self.seats, self.delay, self.src, self.width = sid, game, seats, delay, src, width
        self.srcs, self.ports = list(srcs), list(range(seats))
        self.host = host_hid == self.L.hid
        self.host_hid = host_hid
        self.room = self.rcfg is not None and self.rcfg["sid"] == sid
        if self.host and self.L.my_save is not None and self.L.my_save_game == game:
            self.shared_save.data, self.shared_save.packed = self.L.my_save, self.L.my_packed
        self.feed = LsFeed(src, seats, delay, self.L.clock, width)
        self.feed.use_said = self.host and self.L.active_player and not edge
        if self.L.lag_probe:
            self.probe = LagProbe(self.L.lag_probe, width)
        self.relay = LsRelay(seats, delay, self.L.clock, width, len(self.srcs)) if self.host else None
        self.host_delay.host_pace = RunPace() if self.host and not edge else None
        if edge:
            now = self.L.clock()
            self.edge_v2 = self.room and self.rcfg.get("dmode") == DM_EDGE
            v2 = EDGE_V2 if self.edge_v2 else None
            self.edge = EdgeSession(src, seats, delay, host=self.host, host_seat=host_seat, width=width, now=now,
                                    nsrc=nsrc, stick=game_stick(game))
            self.per_player.path_delay = EdgeDelay(width=width, window=v2["edge_window"] if v2 else EDGE_WINDOW_S,
                                             bps=self.L.line.bps)
            if self.edge_v2:
                t, b = getattr(self.L, "edge_own", None) or (-1e9, None)
                self.per_player.own = EdgeOwn(b if now - t <= EDGE_PATH_KEEP_S else None)
            if self.host:
                self.relay.at = 0
                self.per_player.seat_delays = EdgeSeats(self.edge.nsrc, now, v2=v2)
                self.per_player.via = EdgeVia()
                for f, x, d in (self.cfg or {}).get("edge_sched", ()) if not self.rcfg else ():
                    log.info("lockstep %08X: --sync edge: seat %d at delay %d from frame %d (the session file)", sid,
                             x + 1, d, self.edge.schedule(f, x, d))
            log.info("lockstep %08X: --sync edge: every helper decides its own seat's pads; no host bundles", sid)
        self.game_seed = self.session_file.replay_seed(sid) or ls_session_seed(sid)
        if not self.rcfg and self.cfg:
            self.session_file.open_recordings(sid, seats, width)
        nm = ("%d PLAYERS" % seats).encode()
        # after the name: the session seed, the same on every seat (a switchboard that predates it ignores it)
        self.boot.pending = struct.pack(">BIBI", 0, game, LS_MASTER, ls_start_seed(seats, width)) + nm + \
            bytes(12 - len(nm)) + struct.pack(">I", self.game_seed)
        self.boot.start_body = self.boot.pending
        self.t0 = self.boot.alive_t = self.L.clock()
        house = self.L.household.paths()
        log.info("lockstep %08X: %s of %d, delay %d, game %08X, %d-byte pads; %s; START waits for our Saturn's "
                 "POLL%s", sid, "seat %d" % (src + 1) if src < seats else "watching", seats, delay, game, width,
                 "we are the host" if self.host else "host %s" % host_hid.hex()[:8], "; " + house if house else "")
        if self.host and (_room_game(self.L.view.title_for(game), game) or (None,))[0] in ROOM_ACTIVE:
            log.info("lockstep %08X: active player %s: %s", sid, "on" if self.L.active_player else "off",
                     "the one player competing plays its own pad at once" if self.L.active_player else
                     "every pad waits for the delay")

    def end(self, why, tell=True, over=True):
        self.bundles.flush()
        if self.sid is None:            # over already, or by a send of those that found the line dead
            return
        sid, stop = self.sid, self.leaving.stop
        log.info("lockstep %08X ended (%s): %s", self.sid, why, self.session_log.summary())
        if self.probe and self.feed and self.feed.probe and not self.probe.reported:
            log.info("lag probe summary %s", json.dumps(self.probe.summary(self.seat), sort_keys=True))
        if self.relay and self.relay.record:
            self.relay.record.close()
        if self.feed and self.feed.keepalive:
            log.info("lockstep %08X: our Saturn's longest silence %.2f s", self.sid, self.feed.max_quiet)
        if self.room and self.boot.pending and not self.active and over:
            self.L.start_cancelled(self.game, why)      # never GO: no game to leave, its switchboard is told
        elif stop is not None:
            self.leaving.leave_for(stop)
        elif self.active and over:
            self.L.on_game_over(self.game, why)
        if self.rcfg and self.rcfg["sid"] == self.sid:
            self.rcfg = None
        if tell:
            body = struct.pack(">IB", self.sid, 0) if stop is None or stop.get("own") else \
                struct.pack(">IBI", self.sid, LS_END_SWITCH, stop["game"])
            if len(body) == 5:
                body += self._last_words()
            for hid in ([self.host_hid] if not self.host else list(self.recv)):
                p = self.L.peers.get(hid)
                if p and p.sess:
                    for _ in range(3):
                        self.L._send(D_LS_END, body, p)
        self._reset()
        self.L.rooms.our_start.on_session_end(sid, why, stop.get("news") if stop else None)
        if stop is not None and stop.get("done"):       # what waited for the stop, however the game ended
            stop["done"]()

    def _last_words(self):
        """A leaving seat's tail to its LS_END, or b"": its last frame, then the pads some helper lacks (first,
        count)."""
        e = self.edge
        if e is None or self.host or e.seat >= e.nsrc or e.watching(e.seat) or e.gone(e.seat):
            return b""
        last, first, pads = e.last_words()
        return b"" if None in pads else struct.pack(">iIB", last, first, len(pads)) + _edge_pads(pads, self.width)

    def _p1_name(self):
        ports = self.relay.ports if self.relay else self.ports
        s = ports[0] if ports else None
        return self._src_name(s) if s is not None and s < len(self.srcs) and self.srcs[s] else ""

    def title_prompt(self):
        """What our player waits for at a game's title, or None: P1's START (TITLE_START games, before P1 pressed
        it)."""
        f = self.feed
        if self.sid is None or not self.active or f is None or f.p1_start is not None:
            return None
        title = (self.L.view.title_for(self.game) or "").upper()
        if not any(k in title for k in TITLE_START):
            return None
        name = self._p1_name()
        if not name:
            return None
        if self.seat == 0:
            return "Press START on your Saturn to begin"
        return "Waiting for %s to press START" % name

    def _players(self):
        """Host: the sources whose pads a port plays now, still in the game."""
        r, e = self.relay, self.edge
        return r._played() if e is None else [s for s in e.ports_at() if s is not None and s not in r.dead and
                                              not e.gone(s)]

    def seat_gone(self, seat):
        """Whether a seat of our session has been given up on (it plays as an idle pad): the host's own count, else its
        last report."""
        r = self.relay
        if r is None:
            rows = self.session_log.health["rows"] if self.session_log.health else []
            return seat < len(rows) and rows[seat]["gone"]
        s = r.ports[seat] if seat < len(r.ports) else None
        return s is not None and s in r.dead and seat not in r.absent

    # -- our Saturn --

    def from_saturn(self, data):
        f = self.feed
        if not f:
            self.leaving.leaver_in(data)
            return
        new = f.feed(data)
        self.session_log.stuck_said(f)
        if self.remote_pad.held is not None:
            new = self.remote_pad.add_to(new)
        if self.probe:
            new = self._probe(new)
        self.session_log.stats[self.src] = dict(f.aux)
        self.leaving.on_release()
        if self.feed is None:
            return
        if self.edge is not None:
            if new and self.per_player.own is not None:
                for _ in new:
                    self.per_player.own.ran(self.L.clock())
                self.per_player.floor(self.L.clock())
            for frame, pad in new:
                self.edge.own(frame - self.delay, pad)
            self.state_checks.own()
            return                      # tick(), later in this pass of the main loop, sends, releases and pumps
        elif self.host:
            for frame, pad in new:
                self.host_delay.host_pace.ran(self.L.clock())
                self.relay.put(self.src, frame, pad)
            if f.turn is not None:
                self.own_turn.turns[self.src] = f.turn
            self.own_turn.own()
            self.state_checks.own()
            self.bundles.emit_later()
            return                      # bundles.flush pumps
        else:
            for frame, pad in new:
                self.seat_pads.inputs[frame] = pad
            if self.seat_pads.solo:
                self.seat_pads.fill_alone()
            elif new:
                self.seat_pads.send()
            if not self.seat_pads.solo and (self.own_turn.need is not None or f.turn != self.own_turn.sent or
                                            f.ended != self.own_turn.ended_sent):
                self.own_turn.send_report()
        self.pump()

    def _probe(self, new):
        """--lag-probe: the scenario's presses for our seat go in our pads (pad frame = run + delay), as if our Saturn
        had read them; our console's reactions are taken, and the summary logged once the scenario is done."""
        f, p, seat = self.feed, self.probe, self.seat
        sync = LS_SYNC[self.width]
        if seat is not None:
            new = [(fr, pad if pad == sync else pad | p.bits(fr - f.delay, seat)) for fr, pad in new]
        if not f.probe and f.run >= p.presses[0][0] and not p.reported:
            p.reported = True
            log.info("lag probe: our Saturn's hook sends no probe (not a PROBE=1 build): reactions unknown")
        if f.probe and p.update(f, seat, self.L.clock()) and not p.reported:
            p.reported = True
            log.info("%s", p.text(seat))
            log.info("lag probe summary %s", json.dumps(p.summary(seat), sort_keys=True))
        return new

    def pump(self):
        f = self.feed
        if not f:
            return
        for frames, hexd in f.digests:
            log.info("lockstep %08X: bundles 0-%d digest %s", self.sid, frames - 1, hexd)
        f.digests = []
        if self.active:
            f.place = self.seat         # a live swap moves the ports
            f.left = sum(1 << i for i in range(min(self.seats, 8)) if self.seat_gone(i))
            data = f.out()
            if data:
                self.deliver(data)

    # -- host --

    # -- a seat --

    def _peer_of(self, s):
        """The helper of source s, or None."""
        h = self.srcs[s] if s < len(self.srcs) else None
        return self.session_file.peer(h) if isinstance(h, str) else self.L.peers.get(h)

    def on_datagram(self, dtype, p, body):
        if dtype in (D_LS_IN, D_LS_ACT, D_LS_EDGE) and self.sid is not None:
            now = self.L.clock()
            if not self.in_rate.setdefault(p.hid, Bucket(LS_IN_S, LS_IN_S, now)).take(now):
                return
        if dtype == D_LS_START:
            self.session_start.on_start(p, body)
        elif dtype == D_LS_IN:
            self.bundles.on_pads(p, body)
        elif dtype == D_LS_BUNDLE:
            self.seat_pads.on_bundle(p, body)
        elif dtype == D_LS_HEALTH:
            self.session_log.on_health(p, body)
        elif dtype == D_LS_MAP:
            self.live_seats.on_map(p, body)
        elif dtype == D_LS_SEAT:
            self.live_seats.on_seat(p, body)
        elif dtype == D_LS_SAVE:
            self.shared_save.on_save(p, body)
        elif dtype == D_LS_EDGE:
            self.per_player.on_pads(p, body)
        elif dtype == D_LS_LOCAL:
            self.own_turn.on_local(p, body)
        elif dtype == D_LS_ACT:
            self.own_turn.on_report(p, body)
        elif dtype == D_LS_STOP and len(body) >= 12 and not self.host and p.hid == self.host_hid:
            sid, frame, game = struct.unpack(">III", body[:12])
            if sid == self.sid and self.leaving.stop is None:
                self.leaving.stop = dict(frame=frame, game=game, t=self.L.clock())
                if self.edge is not None:   # no frame at or past it is released here either
                    self.edge.hold(frame)
                log.info("lockstep %08X: the host stops every console at frame %d (next game %08X); our Saturn is at "
                         "run %d", sid, frame, game, self.feed.run if self.feed else -1)
                self.seat_pads.send()
        elif dtype == D_LS_END and len(body) >= 4 and struct.unpack(">I", body[:4])[0] == self.sid:
            if not self.host and p.hid == self.host_hid and len(body) >= 9 and body[4] == LS_END_SWITCH and \
                    self.leaving.stop is None:
                self.leaving.stop = dict(frame=None, game=struct.unpack(">I", body[5:9])[0], t=self.L.clock())
            if self.host:
                src = self.recv.get(p.hid)
                if src is not None and src not in self.relay.dead:
                    self.bundles.flush()
                    if self.sid is None:
                        return
                    self.relay.dead.add(src)
                    self.leaving.seat_left(src, "left (%s)" % p.label())
                    self.leaving.seat_leaves(src, body)
                    self.bundles.emit()
            elif p.hid == self.host_hid and not self.seat_pads.solo:
                if self.leaving.stop is not None:
                    self.leaving.on_release("the host switches the game", tell=False)
                elif self.rcfg is not None and self.rcfg["sid"] == self.sid:
                    self.leaving.back_to_room()
                    self.leaving.on_release("the host ended the room's game", tell=False)     # back to the room
                else:
                    self.seat_pads.go_solo("the host ended the session")

    # -- timers --

    def tick(self):
        self.bundles.flush()
        now = self.L.clock()
        if self.last_tick is not None and now - self.last_tick >= LS_HELD_UP_S and self.sid is not None:
            log.info("lockstep %08X: this helper was held up %.1f s: no silence is counted over it", self.sid,
                     now - self.last_tick)
            if self.feed is not None:
                self.feed.last_rx = max(self.feed.last_rx, now)
            if self.relay is not None:
                self.relay.heard = [max(t, now) for t in self.relay.heard]
        self.last_tick = now
        if now >= self.session_file.next_check:
            self.session_file.next_check = now + 2.0
            self.session_file.reload()
            self.session_file.read_hold()
        (self.session_start if self.rcfg else self.session_file).try_start(now)
        self.leaving.leaver_tick(now)
        if self.sid is None:
            return
        late = self.boot.not_taken(now)
        if late:
            self.end(late)
            return
        self.leaving.on_release()
        if self.sid is None:
            return
        self.boot.check(now)
        if self.host:
            self.session_start.send(now)
            if self.live_seats.due is not None:
                self.live_seats.asked(self.live_seats.due)
                if self.sid is None:
                    return
        if self.edge is not None:
            return self._per_player_host_turn(now) if self.host else self._per_player_seat_turn(now)
        if self._host_turn(now) if self.host else self._seat_turn(now):
            if self.active and self.feed.v2:
                self.pump()             # an A6 hook's budget refills by time
            self.session_log.window(now)

    def _per_player_host_turn(self, now):
        self.per_player.tick(now)
        if self.sid is None:
            return
        self.session_log.window(now)
        self.leaving.empty_check(now)
        if self.sid is None:
            return
        if self.leaving.stop is not None:
            self.leaving.stop_tick(now)
            if self.sid is None:
                return
        if self._saturn_quiet(now):
            self.leaving.host_quiet_end(now)

    def _per_player_seat_turn(self, now):
        self.per_player.tick(now)
        self.session_log.window(now)
        if self._saturn_quiet(now):
            self.leaving.seat_quiet_end(now)
            return
        if self.sid is None:    # per_player.tick's send found our Saturn's line dead, or what came ended it
            return
        if (self.leaving.stop is not None or self.feed.run < 0) and now >= self.next_send:
            # our Saturn's run, which the host's stop waits on, or its life before its first
            self.seat_pads.send()
        host = self.L.peers.get(self.host_hid)
        if self.active and (host is None or host.state != "linked"):
            # edge has no solo play: our console leaves for the room (its hook resets it), never left waiting
            log.info("lockstep %08X: the host's helper is lost; our Saturn leaves the game", self.sid)
            self.leaving.stop = dict(frame=None, game=LOBBY_PICK, t=now, own=True)
            self.end("the host's helper is lost")
        elif self.active and self.leaving.stop is None and self.feed.run >= 0 and \
                self.edge.gone(self.edge.seat):
            self.leaving.cut_home(now, "the host dropped us from frame %d on, and our Saturn has frames up to "
                                  "%d" % (self.edge.dropped_at(self.edge.seat), self.edge.next_rel - 1))
        elif self.active and self.edge.cut_off(now):
            self.leaving.cut_home(now, "we were silent too long and the others play on without us")

    def _host_turn(self, now):
        """The host's part of tick; False: the game is over."""
        if now >= self.next_send:
            self.next_send = now + LS_RESEND_S
            for hid in self.recv:
                self.bundles.send(hid, self.bundles.have.get(hid, 0))
            self.own_turn.tell(resend=True)
        for src in self.relay.check_lost(self.src):
            self.leaving.seat_left(src, "its helper silent %.0f s" % LS_LOST_S)
        for hid, src in self.recv.items():
            if src not in self.relay.dead and src not in self.relay.ports and hid in self.bundles.have and \
                    self.relay.next - self.bundles.have[hid] > LS_FAR:
                self.leaving.watch_far(src, now,
                                          "lacks bundle %d, which is no longer held" % self.bundles.have[hid])
        spared = set(self.relay.spared)
        for src in self.relay.check_no_show(self.src):
            self.leaving.no_show(src)
        self.leaving.still_booting(spared, now)
        # in a stretch no console's waits or LEAD measure its line; a change of step rate is still made at once,
        # for the frames after it
        self.host_delay.adapt(rate_only=self.relay.loc is not None)
        self.bundles.emit()
        if self.sid is None:
            return False
        if now >= self.session_log.next_health:
            self.session_log.send_health(now)
        self.leaving.empty_check(now)
        if self.sid is None:
            return False
        if self.leaving.stop is not None:
            self.leaving.stop_tick(now)
            if self.sid is None:
                return False
        if self._saturn_quiet(now):
            self.leaving.host_quiet_end(now)
            return False
        return True

    def _seat_turn(self, now):
        """A seat's part of tick; False: the game is over."""
        if not self.seat_pads.solo and self._saturn_quiet(now):
            self.leaving.seat_quiet_end(now)
            return False
        if not self.seat_pads.solo and now >= self.next_send:
            self.seat_pads.send()
            if self.own_turn.need is not None:
                self.own_turn.send_report()
        host = self.L.peers.get(self.host_hid)
        if self.active and not self.seat_pads.solo and (host is None or host.state != "linked"):
            self.seat_pads.go_solo("the host's helper is lost")
        return True

    def _seat_no(self):
        s = self.seat
        return s + 1 if s is not None else "-"

    def _saturn_quiet(self, now):
        """Our Saturn (its hook keeps alive) silent LS_QUIET_S, or LS_QUIET_WAIT_S while it waits for a bundle; what
        came while this process was held up is read first, since it is no silence."""
        f = self.feed
        try:
            self.session_log.silence_watch(now)
        except Exception as e:          # a log line never costs anybody the game
            self.L.silence_log = False
            log.warning("lockstep %08X: the silence log failed and is off until the helper restarts: %r", self.sid, e)
        quiet = lambda: self.active and f.keepalive and \
            now - f.last_rx >= (LS_QUIET_WAIT_S if f.stalled else LS_QUIET_S)
        if quiet():
            self.L.line.drain()
            if self.edge is not None and not quiet():
                self.per_player.tick(self.L.clock())     # tick()'s own is behind us: what was just read must not wait
            self.bundles.flush()
        return quiet()

    def next_due(self):
        if self.sid is None:
            return None
        f, e, now = self.feed, self.edge, self.L.clock()
        due = [LS_RESEND_S]
        if self.active and f and f.v2 and f.sent < f.have:
            due.append(f.fifo.wake_in(now))
        again = [e.sent_t + LS_RESEND_S] if e is not None else []
        if not self.seat_pads.solo and (e is None or (not self.host and (self.leaving.stop is not None or f.run < 0))):
            again.append(self.next_send)
        # what is long overdue is not being sent at all (no link, a save still on its way)
        due += [max(0.001, t - now) for t in again if t - now > -LS_RESEND_S]
        return min(due)


# -- rooms: a host, a game picked in the room, and seats; the host's helper holds the room (notes/design.md) --

