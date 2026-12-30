class Lockstep:
    """A test session from a seat list (sbhelper_session.json): the first seat's helper is the host, which starts it
    when every seat is in the switchboard on the game, gathers the pads and sends each frame's bundle to every seat."""

    edge = None                         # --sync edge's EdgeSession (_reset sets it per session)
    probe = None                        # --lag-probe's LagProbe for the session
    ctl = None                          # --debug-remote's held pad (_reset sets it per session)
    emit_due = False                    # a packet of this pass may have completed frames (_emit_later)
    edge_v2 = False                     # a Per player session (_reset sets it per session)
    pace = None

    def __init__(self, links, path=None):
        self.L = links
        self.path = path
        self.cfg, self.mtime, self.next_check = None, None, 0.0
        self.rcfg = None                # a room's start: it replaces the session file while it stands
        self.last_tick = None           # when tick last ran (LS_HELD_UP_S)
        self.deliver = lambda data: False
        self.leaving = Leaving(self)
        self.host_delay = HostDelay(self)
        self.per_player = PerPlayer(self)
        self.own_turn = OwnTurn(self)
        self.state_checks = StateChecks(self)
        self.live_seats = LiveSeats(self)
        self.session_log = SessionLog(self)
        self._reset()
        self.reload()

    def _reset(self):
        for part in (self.leaving, self.host_delay, self.per_player, self.own_turn, self.state_checks, self.live_seats,
                     self.session_log):
            part.reset()
        self.emit_due = False
        self.sid = None
        self.edge = None                # --sync edge: this session's EdgeSession (None: the host bundles, as ever)
        self.host = False
        self.src = None                 # our Saturn's source: its pad goes in whichever port plays it
        self.srcs = []                  # source -> helper id (a room's start) or name (a session file)
        self.ports = []                 # port -> source now, as the host last said (None: an idle pad)
        self.seats = self.delay = 0
        self.width = 1
        self.game = 0
        self.relay = None
        self.feed = None
        self.pending = None             # START body for our Saturn's next POLL
        self.start_body = None          # ... as first made: given again after the boot retry (reattach)
        self.active = False             # our Saturn said GO: its bytes are game frames
        self.go_t = None
        self.boot_retry = None          # when its disc was loaded again (LS_BOOT_RETRY_S)
        self.alive_t = None             # the session's start, its GO or its reload (bytes from it: feed.last_rx)
        self.reload_sent = False        # ... a Satiator's switchboard was sent its LOAD (once)
        self.solo = False               # the host is gone: our Saturn is fed its own pad alone
        self.solo_heard = False         # ... and the host's bundles came after: logged once
        self.host_hid = None
        self.recv = {}                  # helper id -> its seat, or None for a watcher (host)
        self.acked = set()
        self.have = {}                  # helper id -> bundles it holds below this frame (host)
        self.edge_v2 = False            # a Per player session: EDGE_V2 on every helper
        self.t_first = None             # when bundle 0 went out (host)
        self.host_pnext = None          # the host's next pad frame, when it says (a seat)
        self.inputs = collections.OrderedDict()     # frame -> our pad, until the host's bundles cover it
        self.host_next = 0
        self.next_send = self.next_start = 0.0
        self.t0 = 0.0
        self.shared = None              # the session's shared save (b"": the host has none); None: no shared save
        self.packed = None              # ... as save_pack makes it, once our Saturn asks for it so
        self.runs = {}                  # source -> its Saturn's latest run, from its LS_IN (host)
        self.save_buf = None            # a seat: the host's save as it arrives
        self.save_got, self.save_crc = set(), 0
        self.room = False               # a room's start: a console on its disc goes back to the room if it never plays
        self.probe = None
        self.ctl = None                 # --debug-remote: dict(bits, first, last, what, done) ORed into our pad's runs
        self.loc_void = 0               # host: a wait at a run under this one was a stretch's, and asks for nothing
        self.late_sent = {}             # a seat: pad frame the host is past -> times its button went up all the same
        self.pace = None                # host: the frames it may bundle now (LS_BUNDLE_FPS)
        self.in_rate = {}               # helper id -> the datagrams of pads and turns it may send now (LS_IN_S)

    @property
    def save_wait(self):
        """A seat still receiving the host's save: no START for our Saturn, no D_LS_IN or D_LS_EDGE (the host keeps
        sending)."""
        return self.save_buf is not None

    def save_start(self):
        """The LS_START tail: the shared save's length and CRC (LS_NO_SAVE: none)."""
        if self.shared is None:
            return struct.pack(">HI", LS_NO_SAVE, 0)
        return struct.pack(">HI", len(self.shared), zlib.crc32(self.shared) & 0xFFFFFFFF)

    def _start_srcs(self):
        """The LS_START tail after it: the watching consoles' helpers in source order (an edge session's)."""
        w = self.srcs[self.seats:] if self.edge is not None and self.edge.nsrc > self.seats else []
        return bytes([len(w)]) + b"".join(w) if w else b""

    def _send_save(self, p):
        for off in range(0, len(self.shared or b""), LS_SAVE_PIECE):
            self.L._send(D_LS_SAVE, struct.pack(">IHH", self.sid, len(self.shared), off) +
                         self.shared[off:off + LS_SAVE_PIECE], p)

    def _on_save(self, p, body):
        if self.save_buf is None or len(body) < 8 or p.hid != self.host_hid:
            return
        sid, total, off = struct.unpack(">IHH", body[:8])
        piece = body[8:]
        if sid != self.sid or total != len(self.save_buf) or off + len(piece) > total or off in self.save_got:
            return
        self.save_buf[off:off + len(piece)] = piece
        self.save_got.add(off)
        if sum(min(LS_SAVE_PIECE, total - o) for o in self.save_got) < total:
            return
        if zlib.crc32(bytes(self.save_buf)) & 0xFFFFFFFF != self.save_crc:
            log.info("lockstep %08X: the host's save failed its check; asking again", self.sid)
            self.save_got = set()
            return
        self.shared, self.save_buf = bytes(self.save_buf), None
        log.info("lockstep %08X: the host's save is here (%d bytes)", self.sid, len(self.shared))
        self._send_in()

    def reload(self):
        if not self.path:
            return
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            if self.cfg:
                log.info("lockstep: %s is gone; no session", self.path)
            self.cfg, self.mtime = None, None
            return
        if mtime == self.mtime:
            return
        self.mtime = mtime
        try:
            with open(self.path) as f:
                raw = json.load(f)
            seats = [str(s).strip().upper() for s in raw["seats"]]
            cfg = {"game": int(str(raw["game"]), 16), "seats": seats, "delay": int(raw.get("delay", LS_DELAY)),
                   "pad": int(raw.get("pad", 1)), "dmode": DELAY_MODES.index(raw.get("mode", "adaptive")),
                   "record": raw.get("record"), "replay": raw.get("replay"), "hashes": raw.get("hashes"),
                   "seed": int(str(raw["seed"]), 16) if raw.get("seed") is not None else None,
                   "pin": bool(raw.get("pin")),
                   "edge_sched": [(int(f), int(x) - 1, int(d)) for f, x, d in raw.get("edge_sched", ())]}
            if any(not 0 <= x < len(seats) or not LS_DELAY_MIN <= d <= EDGE_DELAY_MAX for _, x, d in cfg["edge_sched"]):
                raise ValueError("edge_sched: [frame, seat 1-%d, delay %d-%d], ..." % (len(seats), LS_DELAY_MIN,
                                                                                    EDGE_DELAY_MAX))
            if not 1 <= len(seats) <= LS_SEATS_MAX or len(set(seats)) != len(seats) or not 1 <= cfg["delay"] <= 60:
                raise ValueError("1-8 distinct seats and a delay of 1-60 frames")
            if cfg["pad"] not in LS_WIDTHS:
                raise ValueError("pad is the bytes per pad: %s" % " or ".join(map(str, LS_WIDTHS)))
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.warning("lockstep: %s: %s", self.path, e)
            self.cfg = None
            return
        self.cfg = cfg
        log.info("lockstep: session file %s: game %08X, seats %s, delay %d, %d-byte pads", self.path, cfg["game"],
                 " ".join(seats), cfg["delay"], cfg["pad"])

    def _read_hold(self):
        """A file beside the session file, <session>.hold, holding a frame number: the host bundles nothing from it on
        (a bench freezes every console at one game frame for its screenshots); removing the file goes on."""
        hold = None
        try:
            with open(self.path + ".hold") as f:
                hold = int(f.read().split()[0])
        except (OSError, ValueError, IndexError, TypeError):
            pass
        if self.relay and hold != self.relay.hold and self.leaving.stop is None:
            log.info("lockstep %08X: hold %s (now at frame %d)", self.sid, hold, self.relay.next)
            self.relay.hold = hold
            self._emit()

    def configure_room(self, cfg):
        """A room started a lockstep game: game, plays (helper id or None per seat), watchers, lshost, sid, pad,
        delay, t (when it came)."""
        if self.sid is not None:
            self.end("the room started again")
        self.rcfg = cfg
        log.info("lockstep: room session %08X for %08X: %d seats (%d filled), %d watching, host %s", cfg["sid"],
                 cfg["game"], len(cfg["plays"]), sum(1 for h in cfg["plays"] if h), len(cfg["watchers"]),
                 cfg["lshost"].hex()[:8])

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

    def _in_room_session(self):
        return self.rcfg is not None and (self.L.hid in self.rcfg["plays"] or self.L.hid in self.rcfg["watchers"])

    def pending_start(self, game):
        """(game, label) for WELCOME when a session for this disc includes us, else None."""
        if self.rcfg:
            if not self._in_room_session() or self.rcfg["game"] != game:
                return None
            return game, "%d PLAYERS" % sum(1 for h in self.rcfg["plays"] if h)
        if self.my_seat() is None or self.cfg["game"] != game:
            return None
        return game, "%d PLAYERS" % len(self.cfg["seats"])

    def _peer(self, name):
        for p in self.L.peers.values():
            if p.state == "linked" and p.sess and p.name.upper() == name:
                return p
        return None

    def _begin(self, sid, game, seats, delay, src, host_hid, width=1, srcs=(), edge=False, host_seat=0, nsrc=None):
        self._reset()
        self.leaving.leaver = None
        self.sid, self.game, self.seats, self.delay, self.src, self.width = sid, game, seats, delay, src, width
        self.srcs, self.ports = list(srcs), list(range(seats))
        self.host = host_hid == self.L.hid
        self.host_hid = host_hid
        self.room = self.rcfg is not None and self.rcfg["sid"] == sid
        if self.host and self.L.my_save is not None and self.L.my_save_game == game:
            self.shared, self.packed = self.L.my_save, self.L.my_packed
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
                                    nsrc=nsrc)
            self.per_player.path = EdgeDelay(width=width, window=v2["edge_window"] if v2 else EDGE_WINDOW_S,
                                        bps=self.L.line.bps)
            if self.edge_v2:
                t, b = getattr(self.L, "edge_own", None) or (-1e9, None)
                self.per_player.own = EdgeOwn(b if now - t <= EDGE_PATH_KEEP_S else None)
            if self.host:
                self.relay.at = 0
                self.per_player.seats = EdgeSeats(self.edge.nsrc, now, v2=v2)
                self.per_player.via = EdgeVia()
                for f, x, d in (self.cfg or {}).get("edge_sched", ()) if not self.rcfg else ():
                    log.info("lockstep %08X: --sync edge: seat %d at delay %d from frame %d (the session file)", sid,
                             x + 1, d, self.edge.schedule(f, x, d))
            log.info("lockstep %08X: --sync edge: every helper decides its own seat's pads; no host bundles", sid)
        self.game_seed = self._replay_seed(sid) or ls_session_seed(sid)
        if not self.rcfg and self.cfg:
            self._bench_inputs(sid, seats, width)
        nm = ("%d PLAYERS" % seats).encode()
        # after the name: the session seed, the same on every seat (a switchboard that predates it ignores it)
        self.pending = struct.pack(">BIBI", 0, game, LS_MASTER, ls_start_seed(seats, width)) + nm + \
            bytes(12 - len(nm)) + struct.pack(">I", self.game_seed)
        self.start_body = self.pending
        self.t0 = self.alive_t = self.L.clock()
        house = self.L.household.paths()
        log.info("lockstep %08X: %s of %d, delay %d, game %08X, %d-byte pads; %s; START waits for our Saturn's "
                 "POLL%s", sid, "seat %d" % (src + 1) if src < seats else "watching", seats, delay, game, width,
                 "we are the host" if self.host else "host %s" % host_hid.hex()[:8], "; " + house if house else "")
        if self.host and (_room_game(self.L.view.title_for(game), game) or (None,))[0] in ROOM_ACTIVE:
            log.info("lockstep %08X: active player %s: %s", sid, "on" if self.L.active_player else "off",
                     "the one player competing plays its own pad at once" if self.L.active_player else
                     "every pad waits for the delay")

    def _replay_seed(self, sid):
        """A bench session plays again with the recording's game seed, not one from its own session id: a game that
        seeds its RNG with it (Winter Heat's slRandom) is otherwise another game, whatever the bundles (rehearsal 3).
        The session file's "seed", else its replay file's "# seed"; None: the session's own."""
        if self.rcfg or not self.cfg:
            return None
        seed = self.cfg.get("seed")
        if seed is None and self.cfg.get("replay"):
            try:
                seed = ls_rec_seed(self.cfg["replay"])
            except (OSError, ValueError):
                seed = None
        if seed is not None:
            log.info("lockstep %08X: the game seed is the recording's, %08X", sid, seed)
        return seed

    def _bench_inputs(self, sid, seats, width):
        """A session file's "replay": every seat's bundles from an lsrec file (notes/design.md, *Recorded inputs*), so
        a match plays again identically; "record": this session's bundles to one (both the host's); "hashes": our
        console's state hashes to a file ("%08X" in a name: the session), on every seat (#20: only the host's was)."""
        try:
            if self.relay is not None and self.cfg.get("replay"):
                n, w, rows = ls_rec_load(self.cfg["replay"])
                if (n, w) != (seats, width):
                    raise ValueError("it has %d seats of %d bytes; the session %d of %d" % (n, w, seats, width))
                self.relay.replay = rows
                log.info("lockstep %08X: every seat replays %s (%d bundles)", sid, self.cfg["replay"], len(rows))
            if self.relay is not None and self.cfg.get("record"):
                path = self.cfg["record"].replace("%08X", "%08X" % sid)
                self.relay.record = LsRecorder(path, seats, width, seed=self.game_seed)
                log.info("lockstep %08X: bundles recorded to %s", sid, path)
            if self.cfg.get("hashes"):
                self.feed.hash_log = open(self.cfg["hashes"].replace("%08X", "%08X" % sid), "w", buffering=1)
        except (OSError, ValueError, IndexError) as e:
            log.warning("lockstep %08X: session file's record / replay: %s", sid, e)

    def go(self, game):
        if not self.pending or game != self.game:
            return False
        self.pending, self.active = None, True
        self.go_t = self.alive_t = self.L.clock()
        self.session_log.mark = (self.go_t, 0, 0, 0)
        L = self.L
        if self.rcfg and L.partner.want == game:
            L.partner.want_done_t = max(L.partner.want_t, L.partner.want_done_t)
            L.partner.forget_pick()    # the room's start is used up
        log.info("lockstep %08X: our Saturn said GO", self.sid)
        self.L.set_local(where=W_PLAYING, partner=self.host_hid if not self.host else self.L.hid)
        return True

    def alive_at(self):
        """When our Saturn last showed life in this session: the session's start, its GO, a reload, any byte from it."""
        return max(self.alive_t, self.feed.last_rx) if self.feed is not None else self.alive_t

    def _boot_check(self, now):
        """Our Saturn's game has sent no run and our Saturn no byte for LS_BOOT_RETRY_S since its GO: load its disc
        again, once."""
        if not self.active or self.feed.run >= 0 or self.boot_retry is not None or \
                now - self.alive_at() < LS_BOOT_RETRY_S:
            return
        self.boot_retry = now
        how = self.L.retry_boot(self.game)
        if how == "load_core":          # a Satiator's LOAD waits for its call back, which is life when it comes
            self.alive_t = now
        log.info("lockstep %08X: our Saturn's game sent no run and our Saturn nothing in %.0f s; %s", self.sid,
                 LS_BOOT_RETRY_S, "its disc loads again (%s)" % how if how else "nothing here can load its disc again")

    def saturn_spoke(self):
        """A frame from our Saturn on the helper call (its menu or switchboard calling back) is life."""
        if self.sid is not None and self.alive_t is not None:
            self.alive_t = max(self.alive_t, self.L.clock())

    def reattach(self):
        """Our Saturn is back on the call (HELLO, or its call ended) after the boot retry, its game never having run:
        a seat's session waits for it with START again. False otherwise (the caller ends the session as before)."""
        if self.sid is None or self.host or self.boot_retry is None or self.feed.run >= 0 or self.solo or \
                self.leaving.stop is not None:
            return False
        if self.active:
            log.info("lockstep %08X: our Saturn is back before its game ran: START again on its next POLL", self.sid)
        self.pending, self.active, self.t0 = self.start_body, False, self.L.clock()
        return True

    def reloading(self):
        """The game our Saturn must boot again after the boot retry (a LOAD for a Satiator), else 0."""
        return self.game if self.sid is not None and self.boot_retry is not None and self.pending else 0

    def end(self, why, tell=True, over=True):
        self._flush()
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
        if self.room and self.pending and not self.active and over:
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
        self.L.rooms.on_session_end(sid, why, stop.get("news") if stop else None)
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
        if self.ctl is not None:
            new = self._ctl_runs(new)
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
            self._emit_later()
            return                      # _flush pumps
        else:
            for frame, pad in new:
                self.inputs[frame] = pad
            if self.solo:
                self._solo()
            elif new:
                self._send_in()
            if not self.solo and (self.own_turn.need is not None or f.turn != self.own_turn.sent or
                                  f.ended != self.own_turn.ended_sent):
                self.own_turn.send_report()
        self.pump()

    def ctl_pad(self, pad, fields, what):
        """--debug-remote in a game: `pad` (smpcpad.h bits) ORed into our Saturn's own pad for its next `fields` runs
        before the pad leaves this helper, so every console plays it; A+B+C+Start is our player's leave, as the hook's
        LEAD bit. The ctl answer."""
        f = self.feed
        if not getattr(self.L, "debug_remote", False):
            return "error: the remote pad in a game needs --debug-remote"
        if f is None or not self.active or self.sid is None or self.leaving.stop is not None or self.leaving.left:
            return "error: no lockstep game running for our Saturn"
        if self.width == LS_TRANSPORT:
            return "error: this game's slot is its own protocol, not a pad"
        if self.seat is None:
            return "error: our Saturn plays no seat (a watcher)"
        bits = pad & 0xFF if self.width == 1 else (pad & 0xFF) << 8 | pad >> 8 & 0xFF     # R L D U St A C B first
        if self.width == 4:
            bits <<= 16                 # the button word, then the stick (none)
        first = f.run + 1
        if fields <= 0:
            self.ctl = None
            return "ok %s: nothing held" % what
        self.ctl = dict(bits=bits, first=first, last=first + fields - 1, what=what, done=[])
        log.info("lockstep %08X: ctl %s: our seat %d's pad ORs %0*X on runs %d-%d", self.sid, what, self.seat + 1,
                 2 * self.width, bits, first, first + fields - 1)
        return "ok %s: our seat %d, runs %d-%d" % (what, self.seat + 1, first, first + fields - 1)

    def _ctl_runs(self, new):
        c, f, now = self.ctl, self.feed, self.L.clock()
        leave = LS_LEAVE_PAD[self.width]
        sync = LS_SYNC[self.width]
        out = []
        for fr, pad in new:
            r = fr - f.delay
            if c["first"] <= r <= c["last"] and pad != sync:
                if c["bits"] & leave == leave:
                    if not f.leaving:
                        f.leaving, f.leave_t = True, now
                        log.info("lockstep: our player pressed A+B+C+Start at run %d: leaving the game (ctl)", r)
                    pad = 0
                else:
                    pad |= c["bits"]
                c["done"].append(r)
            out.append((fr, pad))
        if c["bits"] & leave == leave and f.leaving:
            f.leave_down = f.run < c["last"]
        if f.run >= c["last"]:
            d = c["done"]
            log.info("lockstep %08X: ctl %s: done, on runs %s", self.sid, c["what"],
                     "%d-%d (%d)" % (d[0], d[-1], len(d)) if d else "none")
            self.ctl = None
        return out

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

    def _emit_later(self):
        """What this packet completed goes out once all that waited has been read: tick(), later in the pass, or before
        anything that changes what the next frame is."""
        self.relay.complete()
        self.emit_due = True

    def _flush(self):
        if self.emit_due:
            self.emit_due = False
            self._emit()
            self.pump()

    def _emit(self):
        r = self.relay
        self.feed.use_said = self.L.active_player and self.edge is None
        r.loc_cool_n = int(LS_LOCAL_COOL_S * self.host_delay.step_rate())
        r.loc_want = self.own_turn.want() if self.own_turn.turns else None
        r.loc_w = ls_local_window(self.host_delay.step_rate())
        if r.loc is not None:
            self.loc_void = max(self.loc_void, r.loc["lim"] + int(LS_LOCAL_SETTLE_S * self.host_delay.step_rate()))
        shift = r.shift
        now = self.L.clock()
        if self.pace is None:
            self.pace = Bucket(LS_BUNDLE_FPS, LS_BUNDLE_BURST, now)
        frames = r.emit(self.pace.fill(now))
        self.pace.left -= len(frames)
        self.own_turn.tell()
        if r.breaks and r.shift != shift:
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (at a break)", self.sid, r.delay + shift,
                     r.delay + r.shift, r.changed)
        if not frames:
            return
        if self.t_first is None:
            self.t_first = self.L.clock()
        for fr in frames:
            self.feed.add(fr, self.relay.bundles[fr], self.relay.pframes.get(fr), self.relay.lead_of(fr, self.src))
        first = frames[0] - LS_REDUNDANT + 1    # all of this pass's, after what its first alone would repeat
        for hid in self.recv:
            low = max(self.have.get(hid, 0), first)
            for f in range(low, self.relay.next, self._bundles_most()) or (self.relay.next,):
                self._send_bundles(hid, f)
        self.pump()

    def _bundles_most(self):
        """The rows a D_LS_BUNDLE holds: 32, or what fits EDGE_BODY with each one's lead."""
        return min(32, (EDGE_BODY - 14) // (self.relay.seats * self.relay.width + 2))

    def _send_bundles(self, hid, first):
        """Bundles from first on (as many as _bundles_most), or the newest one as a keepalive."""
        p = self.L.peers.get(hid)
        r = self.relay
        src = self.recv.get(hid)
        first = min(max(first, next(iter(r.bundles), 0)), r.next - 1)
        if p is None or not p.sess or first < 0 or src in r.dead:
            return
        end = min(r.next, first + self._bundles_most())
        rows = [r.bundles[f] for f in range(first, end)]
        leads = [r.lead_of(f, src) for f in range(first, first + len(rows))]
        # after the rows: the next pad frame, which runs behind the bundles once the host has added delay; then the
        # seat's lead on each row, ms (FFFF: not known). A reader takes the last of fewer than 32 rows for our newest
        pnext = r.pnext if len(rows) == 32 else max(0, r.pnext - (r.next - end))
        self.L._send(D_LS_BUNDLE, struct.pack(">IIBB", self.sid, first, len(rows), r.seats) + b"".join(rows) +
                     struct.pack(">I", pnext) + b"".join(struct.pack(">H", 0xFFFF if x is None else min(
                         int(x * 1000), 0xFFFE)) for x in leads), p)

    def _on_in(self, p, body):
        if not self.host or len(body) < 18:
            return
        sid, seat, have, first, n = struct.unpack(">IBIIB", body[:14])
        if sid != self.sid or self.recv.get(p.hid) != seat:
            return
        self.acked.add(p.hid)
        self.have[p.hid] = max(self.have.get(p.hid, 0), have)
        self.live_seats.in_t[seat] = self.L.clock()
        edge = self.edge is not None    # edge: no relay; a seat's D_LS_IN brings its run (the stop) and its counts
        if not edge:
            self.relay.heard_from(seat)     # every console's pads come in: a watcher's are played once a port takes it
        w = self.width
        if len(body) < 14 + n * w + 7:
            return
        if not edge:
            self.relay.put_in(seat, first, n, body[14:14 + n * w])
        off = 14 + n * w
        stalls, drops, rx_bad, nh = struct.unpack(">HHHB", body[off:off + 7])
        self.session_log.stats[seat] = {"stalls": stalls, "drops": drops, "rx_bad": rx_bad}
        off += 7
        for i in range(nh):
            if off + 5 > len(body):
                break
            fr, h = struct.unpack(">IB", body[off:off + 5])
            if not edge:
                self.relay.put_hash(seat, fr, h)
            off += 5
        if off + 2 <= len(body):        # after the hashes: its hook's queue (A6: 32) and the delay it asks for
            fl, need = body[off], body[off + 1]
            link = dict(queue=LS_QUEUE2 if fl & 1 else LS_QUEUE, need=need, waits=None, wait_run=0, held=None,
                        held_from=0)
            if fl & 2 and off + 12 <= len(body):    # then its waits, the last one's run and its hook's LEAD
                waits, wait_run, held, held_from = struct.unpack(">BIBI", body[off + 2:off + 12])
                link.update(waits=waits, wait_run=wait_run, held=None if held == 0xFF else held, held_from=held_from)
            if fl & 4 and off + 16 <= len(body):    # then its Saturn's latest run
                run = struct.unpack(">I", body[off + 12:off + 16])[0]
                self.runs[seat] = -1 if run == 0xFFFFFFFF else run
                if not edge and run != 0xFFFFFFFF and seat in self.relay.dead:
                    # given up on, and back: it would wait for good. Its hook runs
                    self.per_player.send_home(seat, self.L.clock())
            if fl & 8 and off + 18 <= len(body):    # then how long ago its Saturn last showed life, 0.1 s
                quiet = struct.unpack(">H", body[off + 16:off + 18])[0]
                self.relay.seen_alive(seat, self.L.clock() - quiet / 10.0)
            if fl & 16 and off + 20 <= len(body):   # then its ask as a time, ms (FFFF: it has not waited)
                ask = struct.unpack(">H", body[off + 18:off + 20])[0]
                link["ask"] = None if ask == 0xFFFF else ask / 1000.0
            self.host_delay.links_of[seat] = link
        if not edge:
            self._emit_later()

    # -- a seat --

    def _send_in(self):
        p = self.L.peers.get(self.host_hid)
        if p is None or not p.sess or self.save_wait:
            return
        done = self.host_next if self.host_pnext is None else self.host_pnext
        # a console that trails another's local stretch has its pad frames passed by: a START in one that never went
        # up in time still goes up (twice: no bundle acknowledges it), for LsRelay.put to keep
        start = 0 if self.width == LS_TRANSPORT else LS_START_BIT << 8 * (self.width - 1)
        sync = LS_SYNC.get(self.width)
        keep = next((fr for fr, pad in itertools.takewhile(lambda x: x[0] < done, self.inputs.items())
                     if pad & start and pad != sync and self.late_sent.get(fr, 0) < 2), done)
        if self.feed.turns:
            keep = min(keep, done - 1)  # a stretch may have passed that one by: is a button in the next one held?
        for fr in list(itertools.takewhile(lambda fr: fr < keep, self.inputs)):
            del self.inputs[fr]
            self.late_sent.pop(fr, None)
        frames = list(itertools.islice(self.inputs.items(), 64))
        for fr, pad in frames:
            if pad & start and pad != sync:
                self.late_sent[fr] = self.late_sent.get(fr, 0) + 1 if fr < done else 2
        first = frames[0][0] if frames else self.host_next
        f = self.feed
        hashes = f.hashes[-4:] if self.edge is None else []     # edge: they go with D_LS_EDGE (state_checks.tail)
        if self.edge is None:
            f.hashes = hashes
        body = struct.pack(">IBIIB", self.sid, self.src, f.have, first,
                           len(frames)) + ls_row([x[1] for x in frames], self.width)
        body += struct.pack(">HHHB", f.aux["stalls"] & 0xFFFF, f.aux["drops"] & 0xFFFF, f.aux["rx_bad"] & 0xFFFF,
                            len(hashes)) + b"".join(struct.pack(">IB", fr, h) for fr, h in hashes)
        lk = f.link()
        # else a stop would take its last word for "never ran"
        ran = self.edge is None or self.leaving.stop is not None
        body += bytes([int(f.v2) | (30 if ran else 26), min(f.trips.need, 255)]) + struct.pack(
            ">BIBIIHH", lk["waits"] & 0xFF, lk["wait_run"], 0xFF if lk["held"] is None else lk["held"], lk["held_from"],
            f.run & 0xFFFFFFFF, min(int((self.L.clock() - self.alive_at()) * 10), 0xFFFE),
            0xFFFF if f.trips.ask is None else min(int(round(f.trips.ask * 1000)), 0xFFFE))
        self.L._send(D_LS_IN, body, p)
        self.next_send = self.L.clock() + LS_RESEND_S

    def _on_bundle(self, p, body):
        if self.host or p.hid != self.host_hid or len(body) < 10:
            return
        if self.solo:                   # our Saturn plays its own rows now: a host back must not mix its rows in
            if not self.solo_heard:
                self.solo_heard = True
                log.info("lockstep %08X: the host's bundles came back after we went solo; ignored", self.sid)
            return
        sid, first, n, seats = struct.unpack(">IIBB", body[:10])
        row = seats * self.width
        if sid != self.sid or seats != self.seats or len(body) < 10 + n * row:
            return
        # the trailer is the pad frame after the host's newest bundle; with fewer than 32 rows that is our last row, so
        # each row plays that less the rows after it (a row before a change made within this packet is out by the
        # change: each frame keeps its first copy's, and that is mostly the one sent as it was bundled)
        pnext = struct.unpack(">I", body[10 + n * row:14 + n * row])[0] if len(body) >= 14 + n * row else None
        shift = first + n - pnext if pnext is not None and n < 32 else None
        off = 14 + n * row             # then our lead on each row (an older host: none)
        leads = struct.unpack(">%dH" % n, body[off:off + 2 * n]) if len(body) >= off + 2 * n else (0xFFFF,) * n
        for i in range(n):
            self.feed.add(first + i, body[10 + i * row:10 + (i + 1) * row],
                          None if shift is None else first + i - shift,
                          None if leads[i] == 0xFFFF else leads[i] / 1000.0)
        self.host_next = max(self.host_next, first + n)
        self.session_log.unfed_t = None
        if pnext is not None:
            self.host_pnext = max(self.host_pnext or 0, pnext)
        self.pump()

    def _solo(self):
        f = self.feed
        if self.seat is None:
            while f.have <= f.run + self.delay:
                f.add(f.have, bytes(self.seats * self.width))
            return
        while True:
            fr = f.have
            if fr >= self.delay and fr not in self.inputs:
                break
            pads = [0] * self.seats
            pads[self.seat] = self.inputs.get(fr, 0) if fr >= self.delay else 0
            f.add(fr, ls_row(pads, self.width))
            self.inputs.pop(fr, None)

    def _on_start(self, p, body):
        if len(body) < 11 or not (self.cfg or self.rcfg):
            return
        sid, game, seats, delay, seat = struct.unpack(">IIBBB", body[:11])
        width = body[11] & 0x7F if len(body) > 11 else 1
        edge = len(body) > 11 and bool(body[11] & 0x80)
        srcs, nsrc = (), None
        if self.rcfg:
            c, mine = self.rcfg, self.my_seat()
            # a watcher takes the source the host gave it: the watchers' order may still be settling here
            ok = seat == mine if mine is not None else \
                self.L.hid in c["watchers"] and len(c["plays"]) <= seat < SEAT_NONE
            if (p.hid != c["lshost"] or sid != c["sid"] or not self._in_room_session() or seats != len(c["plays"]) or
                    width != c["pad"] or not ok):
                if sid != self.sid:
                    log.info("lockstep: START from %s does not match our room's start; ignored", p.label())
                return
            srcs = c["plays"] + list(c["watchers"])
            # the lockstep host's own list of the watching sources, the one every helper judges senders by
            k = body[18] if edge and len(body) > 18 else 0
            if k and len(body) >= 19 + 8 * k:
                srcs = c["plays"] + _hids(body, 19, k)[0]
                if self.L.hid not in srcs or srcs.index(self.L.hid) != seat:
                    return
                nsrc = len(srcs)
        elif p.name.upper() != self.cfg["seats"][0] or seat != self.my_seat() or seats != len(self.cfg["seats"]) or \
                width != self.cfg["pad"]:
            log.info("lockstep: START from %s does not match our session file; ignored", p.label())
            return
        if sid != self.sid:
            if self.L.local["where"] != W_SWITCHBOARD or self.L.local["game"] != game:
                return              # not ready for it: the host repeats it
            if self.sid is not None:
                self.end("a new session", tell=False)
            hs = srcs.index(p.hid) if srcs and p.hid in srcs else 0
            self._begin(sid, game, seats, delay, seat, p.hid, width, srcs or self.cfg["seats"], edge=edge,
                        host_seat=hs, nsrc=nsrc)
            if len(body) >= 18:
                total, crc = struct.unpack(">HI", body[12:18])
                if total == 0:
                    self.shared = b""
                elif total != LS_NO_SAVE and total <= SAVE_MAX:
                    self.save_buf, self.save_crc = bytearray(total), crc
                elif total != LS_NO_SAVE:
                    self.save_buf, self.save_crc = bytearray(), None    # never whole: no START without it
                    log.warning("lockstep %08X: the host's save is %d bytes, over %d: our Saturn does not start", sid,
                                total, SAVE_MAX)
        if self.edge is None:
            self._send_in()

    def _peer_of(self, s):
        """The helper of source s, or None."""
        h = self.srcs[s] if s < len(self.srcs) else None
        return self._peer(h) if isinstance(h, str) else self.L.peers.get(h)

    def on_datagram(self, dtype, p, body):
        if dtype in (D_LS_IN, D_LS_ACT, D_LS_EDGE) and self.sid is not None:
            now = self.L.clock()
            if not self.in_rate.setdefault(p.hid, Bucket(LS_IN_S, LS_IN_S, now)).take(now):
                return
        if dtype == D_LS_START:
            self._on_start(p, body)
        elif dtype == D_LS_IN:
            self._on_in(p, body)
        elif dtype == D_LS_BUNDLE:
            self._on_bundle(p, body)
        elif dtype == D_LS_HEALTH:
            self.session_log.on_health(p, body)
        elif dtype == D_LS_MAP:
            self.live_seats.on_map(p, body)
        elif dtype == D_LS_SEAT:
            self.live_seats.on_seat(p, body)
        elif dtype == D_LS_SAVE:
            self._on_save(p, body)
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
                self._send_in()
        elif dtype == D_LS_END and len(body) >= 4 and struct.unpack(">I", body[:4])[0] == self.sid:
            if not self.host and p.hid == self.host_hid and len(body) >= 9 and body[4] == LS_END_SWITCH and \
                    self.leaving.stop is None:
                self.leaving.stop = dict(frame=None, game=struct.unpack(">I", body[5:9])[0], t=self.L.clock())
            if self.host:
                src = self.recv.get(p.hid)
                if src is not None and src not in self.relay.dead:
                    self._flush()
                    if self.sid is None:
                        return
                    self.relay.dead.add(src)
                    self.leaving.seat_left(src, "left (%s)" % p.label())
                    self.leaving.seat_leaves(src, body)
                    self._emit()
            elif p.hid == self.host_hid and not self.solo:
                if self.leaving.stop is not None:
                    self.leaving.on_release("the host switches the game", tell=False)
                elif self.rcfg is not None and self.rcfg["sid"] == self.sid:
                    self.leaving.back_to_room()
                    self.leaving.on_release("the host ended the room's game", tell=False)     # back to the room
                else:
                    self._go_solo("the host ended the session")

    # -- live seating: which console's pad each port plays --

    def _go_solo(self, why):
        log.info("lockstep %08X: %s; our Saturn plays on with its own pad alone", self.sid, why)
        self.solo = True
        self._solo()
        self.pump()

    # -- timers --

    def _try_start_room(self, now):
        """The room's lockstep host: start once every console it started is in that game's switchboard, or when the
        room's host says to go without the rest (an empty or missing seat plays as an idle pad)."""
        c, L = self.rcfg, self.L
        if self.sid is not None or c["lshost"] != L.hid or now < self.next_start:
            return
        if now - c["t"] >= START_EXPIRE_S + ROOM_LOST_S:
            log.info("lockstep: room session %08X lapsed before it started", c["sid"])
            self.rcfg = None
            return
        if not (L.presence.here and L.local["where"] == W_SWITCHBOARD and L.local["game"] == c["game"]) or L.save_due:
            return
        ready, waiting = {}, []
        srcs = c["plays"] + list(c["watchers"])
        for i, h in enumerate(srcs):
            if h is None or h == L.hid:
                continue
            p = L.peers.get(h)
            if p is not None and p.state == "linked" and p.sess and p.where == W_SWITCHBOARD and p.game == c["game"]:
                ready[h] = i
            else:
                waiting.append(h)
        held = L.versions.held(c["game"], [L.hid] + list(ready))
        if L.hid in held:
            return
        for h in held:
            waiting.append(h)
            del ready[h]
        if waiting and not c.get("go"):
            return
        if waiting:
            log.info("lockstep: room session %08X starts without %s (not on the disc)", c["sid"],
                     ", ".join(L.rooms.name_of(h) for h in waiting))
        r = L.rooms.room()
        fixed = game_fixed_delay(r.title if r is not None and r.game == c["game"] else "", c["game"])
        # Per player, or --sync edge when every console's helper runs it: only when every seat is there (an empty
        # seat never decides a pad); else the host bundles, as ever
        per = c.get("dmode") == DM_EDGE
        plain = [] if per else [L.rooms.name_of(h) for h in ready if not L.peers[h].xflags & X_EDGE]
        edge = (per or L.sync == "edge") and not waiting and all(h is not None for h in c["plays"]) and not plain
        if (per or L.sync == "edge") and not edge:    # say why
            why = []
            if waiting:
                why.append("not on the disc: " + ", ".join(L.rooms.name_of(h) for h in waiting))
            empty = [str(i + 1) for i, h in enumerate(c["plays"]) if h is None]
            if empty:
                why.append("empty seat " + ", ".join(empty))
            if plain:
                why.append("no --sync edge on " + ", ".join(plain))
            log.info("lockstep: room session %08X %s off (%s): the host bundles", c["sid"],
                     "Per player" if per else "--sync edge", "; ".join(why))
        self._begin(c["sid"], c["game"], len(c["plays"]), c["delay"], self.my_src(), L.hid, c["pad"], srcs,
                    edge=edge, host_seat=self.my_src(), nsrc=len(srcs) if edge else None)
        self.recv = ready
        if fixed is not None:
            self.host_delay.game_fixed = fixed
            log.info("lockstep %08X: this game plays at input delay %d from its first frame, whatever the room's "
                     "mode", self.sid, fixed)
        self.per_player.start(c["delay"])
        for i, h in enumerate(srcs):
            if h is None or (h != L.hid and h not in ready):
                self.relay.dead.add(i)
                if i < len(c["plays"]):
                    self.relay.absent.add(i)
        self._emit()

    def _try_start(self, now):
        if self.rcfg:
            return self._try_start_room(now)
        cfg = self.cfg
        if self.sid is not None or not cfg or self.my_seat() != 0 or now < self.next_start:
            return
        L = self.L
        if not (L.presence.here and L.local["where"] == W_SWITCHBOARD and L.local["game"] == cfg["game"]) or L.save_due:
            return
        peers = {}
        plain = []
        for i, name in enumerate(cfg["seats"][1:], 1):
            p = self._peer(name)
            if p is None or p.where != W_SWITCHBOARD or p.game != cfg["game"]:
                return
            peers[i] = p.hid
            if not p.xflags & X_EDGE:
                plain.append(name)
        edge = L.sync == "edge" and not plain
        if L.sync == "edge" and plain:          # say why, once, at the start, as a room start does
            log.info("lockstep: --sync edge off (no --sync edge on %s): the host bundles", ", ".join(plain))
        self._begin(struct.unpack(">I", os.urandom(4))[0] | 1, cfg["game"], len(cfg["seats"]), cfg["delay"], 0, L.hid,
                    cfg["pad"], cfg["seats"], edge=edge)
        self.recv = {h: i for i, h in peers.items()}
        if cfg["pin"]:                  # a bench's delay, never moved (as a room's game with its own)
            self.host_delay.game_fixed = cfg["delay"]
            log.info("lockstep %08X: the session file pins the input delay at %d", self.sid, cfg["delay"])
        self._emit()

    def tick(self):
        self._flush()
        now = self.L.clock()
        if self.last_tick is not None and now - self.last_tick >= LS_HELD_UP_S and self.sid is not None:
            log.info("lockstep %08X: this helper was held up %.1f s: no silence is counted over it", self.sid,
                     now - self.last_tick)
            if self.feed is not None:
                self.feed.last_rx = max(self.feed.last_rx, now)
            if self.relay is not None:
                self.relay.heard = [max(t, now) for t in self.relay.heard]
        self.last_tick = now
        if now >= self.next_check:
            self.next_check = now + 2.0
            self.reload()
            self._read_hold()
        self._try_start(now)
        self.leaving.leaver_tick(now)
        if self.sid is None:
            return
        # After the boot retry the console reloads or is reset and calls back: wait as long as the host's no-show rule.
        # Its save's transfer over the modem is not counted (#20): the wait is from its last save frame, within a bound.
        since, limit = (max(self.t0, self.L.save_t), LS_PENDING_S) if self.boot_retry is None else \
            (self.boot_retry, LS_NO_SHOW_S)
        if self.pending and now - since >= limit:
            self.end("our Saturn did not take the START in %.0f s" % limit)
            return
        if self.pending and self.boot_retry is None and now - self.t0 >= LS_SAVE_START_S:
            self.end("our Saturn did not take the START in %.0f s of save transfers" % LS_SAVE_START_S)
            return
        self.leaving.on_release()
        if self.sid is None:
            return
        self._boot_check(now)
        if self.host:
            if now >= self.next_start:
                self.next_start = now + LS_START_S
                body = struct.pack(">IIBB", self.sid, self.game, self.seats, self.delay)
                for hid, seat in self.recv.items():
                    p = self.L.peers.get(hid)
                    if hid not in self.acked and p and p.sess:
                        wb = self.width | (0x80 if self.edge is not None else 0)     # 0x80: --sync edge
                        self.L._send(D_LS_START, body + bytes([seat, wb]) + self.save_start() + self._start_srcs(), p)
                        self._send_save(p)
            if self.live_seats.due is not None:
                self.live_seats.asked(self.live_seats.due)
                if self.sid is None:
                    return
            if self.edge is not None:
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
                return
            if now >= self.next_send:
                self.next_send = now + LS_RESEND_S
                for hid in self.recv:
                    self._send_bundles(hid, self.have.get(hid, 0))
                self.own_turn.tell(resend=True)
            for src in self.relay.check_lost(self.src):
                self.leaving.seat_left(src, "its helper silent %.0f s" % LS_LOST_S)
            for hid, src in self.recv.items():
                if src not in self.relay.dead and src not in self.relay.ports and hid in self.have and \
                        self.relay.next - self.have[hid] > LS_FAR:
                    self.per_player.watch_far(src, now, "lacks bundle %d, which is no longer held" % self.have[hid])
            spared = set(self.relay.spared)
            for src in self.relay.check_no_show(self.src):
                self.leaving.no_show(src)
            self.leaving.still_booting(spared, now)
            # in a stretch no console's waits or LEAD measure its line; a change of step rate is still made at once,
            # for the frames after it
            self.host_delay.adapt(rate_only=self.relay.loc is not None)
            self._emit()
            if self.sid is None:
                return
            if now >= self.session_log.next_health:
                self.session_log.send_health(now)
            self.leaving.empty_check(now)
            if self.sid is None:
                return
            if self.leaving.stop is not None:
                self.leaving.stop_tick(now)
                if self.sid is None:
                    return
            if self._saturn_quiet(now):
                self.leaving.host_quiet_end(now)
                return
        else:
            if self.edge is not None:
                self.per_player.tick(now)
                self.session_log.window(now)
                if self._saturn_quiet(now):
                    self.leaving.seat_quiet_end(now)
                    return
                if self.sid is None:    # per_player.tick's send found our Saturn's line dead, or what came ended it
                    return
                if (self.leaving.stop is not None or self.feed.run < 0) and now >= self.next_send:
                    self._send_in()     # our Saturn's run, which the host's stop waits on, or its life before its first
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
                return
            if not self.solo and self._saturn_quiet(now):
                self.leaving.seat_quiet_end(now)
                return
            if not self.solo and now >= self.next_send:
                self._send_in()
                if self.own_turn.need is not None:
                    self.own_turn.send_report()
            host = self.L.peers.get(self.host_hid)
            if self.active and not self.solo and (host is None or host.state != "linked"):
                self._go_solo("the host's helper is lost")
        if self.active and self.feed.v2:
            self.pump()                 # an A6 hook's budget refills by time
        self.session_log.window(now)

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
            self._flush()
        return quiet()

    def next_due(self):
        if self.sid is None:
            return None
        f, e, now = self.feed, self.edge, self.L.clock()
        due = [LS_RESEND_S]
        if self.active and f and f.v2 and f.sent < f.have:
            due.append(f.fifo.wake_in(now))
        again = [e.sent_t + LS_RESEND_S] if e is not None else []
        if not self.solo and (e is None or (not self.host and (self.leaving.stop is not None or f.run < 0))):
            again.append(self.next_send)
        # what is long overdue is not being sent at all (no link, a save still on its way)
        due += [max(0.001, t - now) for t in again if t - now > -LS_RESEND_S]
        return min(due)


# -- rooms: a host, a game picked in the room, and seats; the host's helper holds the room (notes/design.md) --

