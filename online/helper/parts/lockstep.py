class Lockstep:
    """A test session from a seat list (sbhelper_session.json): the first seat's helper is the host, which starts it
    when every seat is in the switchboard on the game, gathers the pads and sends each frame's bundle to every seat."""

    edge = None                         # --sync edge's EdgeSession (_reset sets it per session)
    probe = None                        # --lag-probe's LagProbe for the session
    ctl = None                          # --debug-remote's held pad (_reset sets it per session)
    emit_due = False                    # a packet of this pass may have completed frames (_emit_later)
    live = None                         # the method set while playing (_reset clears it per session)
    trial = 0.0                         # (_reset sets it per session)
    edge_v2 = False                     # a Per player session (_reset sets it per session)
    turns = None                        # who competes, per console (_reset sets it per session)
    loc_told = loc_need = turn_sent = ended_sent = pace = None
    loc_seen = 0

    def __init__(self, links, path=None):
        self.L = links
        self.path = path
        self.cfg, self.mtime, self.next_check = None, None, 0.0
        self.rcfg = None                # a room's start: it replaces the session file while it stands
        self.last_tick = None           # when tick last ran (LS_HELD_UP_S)
        self.deliver = lambda data: False
        self.leaver = None              # our Saturn, gone by its own reset as its session ended (_leaver_tick)
        self._reset()
        self.reload()

    def _reset(self):
        self.emit_due = False
        self.sid = None
        self.edge = None                # --sync edge: this session's EdgeSession (None: the host bundles, as ever)
        self.edge_drops = {}            # ... a peer's name -> [when its last drop was logged, drops not logged since]
        self.edge_wait = None           # ... [the frame release waits at, since when, when last said]
        self.edge_ran = False           # ... the host: every console's game has sent a run
        self.next_edge_report = 0.0     # ... the next edge state line
        self.edge_delay = None          # ... our seat's path budget (EdgeDelay)
        self.edge_seats = None          # ... the host's per-seat delays (EdgeSeats)
        self.far_t = {}                 # host: a source out of the game -> when it was last sent back to the room
        self.in_t = {}                  # host: source -> when its last D_LS_IN came
        self.seat_due = None            # host: the helpers the room's host wants on the ports, one not ready yet
        self.edge_own = None            # ... Per player: our seat's own word on its delay (EdgeOwn), and when last asked
        self.edge_own_t = 0.0
        self.host_pace = None           # Adaptive's host: how fast our own console runs right now (RunPace)
        self.lent = None                # ... and (the faster rate it lends the delay for, each console's waits then)
        self.edge_via = None            # ... the host's pads for helpers with no link to each other (EdgeVia)
        self.edge_budget_t = 0.0
        self.own_delay = None           # ... a seat: its delay as last logged
        self.check_next = {}            # ... host: source -> the next check (run / 4) it lacks of it
        self.check_due = set()          # ... host: sources whose checks came and are not acknowledged yet
        self.check_ack = None           # ... a seat: the host's word of it (None: it never said one)
        self.check_sent = (-1, 0.0)     # ... a seat: the last run whose check went, and when
        self.check_off = False          # ... a seat: the host takes none (an older helper)
        self.check_told = set()         # host: sources said not to be compared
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
        self.stats = {}                 # seat -> its Saturn's counters (host)
        self.links_of = {}              # source -> its hook's queue, its ask, waits, LEAD (host; LsFeed.link)
        self.asked = {}                 # source -> its waits count when its ask was last taken (host)
        self.lowered = None             # (frame, frames) of the last lowering not yet put back (host)
        self.lower_after, self.backoff = 0.0, LS_LOWER_BACKOFF_S[0]
        self.stall_hist = {}            # source -> deque of (frame, its hook's stalls) over the last window (host)
        self.paced = None               # the sources the last lowering judged by (host; logged when it changes)
        self.need_hist = {}             # source -> deque of (frame, its ask) over the last window (host)
        self.delay_time = None          # (step rate, the delay in runs at it, the time it stands for) (host)
        self.trial = 0.0                # until then a raise or a new step rate's delay is on trial (host)
        self.last_hist = {}             # source -> deque of (frame, frames its pad was the last in) (host)
        self.dmode = DM_ADAPTIVE        # the delay mode acted on (host)
        self.fixed = None               # fixed: the delay it froze at (host)
        self.game_fixed = None          # the game's own delay, which no mode moves (host; ROOM_FIXED_DELAY)
        self.live = None                # host: the method set while playing, dict(mode, n) (method())
        self.switches = []              # ... each one: dict(t, frame, mode, n, delay, when)
        self.edge_v2 = False            # a Per player session: EDGE_V2 on every helper
        self.game_capped = False        # ... checked against every played console's hook queue
        self.t_first = None             # when bundle 0 went out (host)
        self.host_pnext = None          # the host's next pad frame, when it says (a seat)
        self.inputs = collections.OrderedDict()     # frame -> our pad, until the host's bundles cover it
        self.host_next = 0
        self.next_send = self.next_start = self.next_report = 0.0
        self.t0 = 0.0
        self.mark = None
        self.health = None              # the host's last report: dict(t, frame, fps, rows)
        self.unfed_t = None             # a seat: the host's first report since its last bundles
        self.next_health, self.health_mark = 0.0, None
        self.shared = None              # the session's shared save (b"": the host has none); None: no shared save
        self.packed = None              # ... as save_pack makes it, once our Saturn asks for it so
        self.stop = None                # every console leaves at this frame: dict(frame, game, t, done callback)
        self.left = False               # our player's A+B+C+Start was acted on
        self.end_after = None           # (why, tell): the game ended; we end once our player's A+B+C+Start is up
        self.runs = {}                  # source -> its Saturn's latest run, from its LS_IN (host)
        self.save_buf = None            # a seat: the host's save as it arrives
        self.save_got, self.save_crc = set(), 0
        self.room = False               # a room's start: a console on its disc goes back to the room if it never plays
        self.probe = None
        self.ctl = None                 # --debug-remote: dict(bits, first, last, what, done) ORed into our pad's runs
        self.turns = {}                 # host: source -> (run, a bit per player competing then), its hook's latest
        self.raced = -LS_RACE_RUNS      # host: the last run two or more may have competed at, by the reports
        self.loc_told = None            # host: (source, port, x, lim) of the local stretch its console was last told
        self.loc_void = 0               # host: a wait at a run under this one was a stretch's, and asks for nothing
        self.late_sent = {}             # a seat: pad frame the host is past -> times its button went up all the same
        self.ended_sent = None          # a seat: our feed's `ended` as the host was last told
        self.loc_need = None            # a seat in a stretch: the first run whose pad the host still lacks
        self.pace = None                # host: the frames it may bundle now (LS_BUNDLE_FPS)
        self.in_rate = {}               # helper id -> the datagrams of pads and turns it may send now (LS_IN_S)
        self.empty_t = None             # host: since when nobody plays (_empty_check)
        self.over_news = None           # ... and what the room is told if it ends so
        self.loc_seen = 0               # ... the newest D_LS_LOCAL taken (the host's next frame: it only grows)
        self.turn_sent = None           # a seat: the turn report last sent the host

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
        if self.relay and hold != self.relay.hold and self.stop is None:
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

    def delay_mode(self):
        """The input delay mode now: the room's (its host may change it while the game runs), else the start's or the
        session file's. Per player is Adaptive here: edge's own seats follow it, a host-bundled game plays it."""
        if self.live:
            return self.live["mode"]
        if self.rcfg:
            r = self.L.rooms.room()
            if r is not None and r.start and r.start["sid"] == self.rcfg["sid"]:
                m = r.dmode
            else:
                m = self.rcfg.get("dmode", DM_ADAPTIVE)
        else:
            m = self.cfg.get("dmode", DM_ADAPTIVE) if self.cfg else DM_ADAPTIVE
        return DM_ADAPTIVE if m == DM_EDGE else m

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
        self.leaver = None
        self.silent = None              # our Saturn's silence being logged: [since, bytes sent it then, next line]
        self.stuck = None               # its last freeze report: (when, run)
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
        self.host_pace = RunPace() if self.host and not edge else None
        if edge:
            now = self.L.clock()
            self.edge_v2 = self.room and self.rcfg.get("dmode") == DM_EDGE
            v2 = EDGE_V2 if self.edge_v2 else None
            self.edge = EdgeSession(src, seats, delay, host=self.host, host_seat=host_seat, width=width, now=now,
                                    nsrc=nsrc)
            self.edge_delay = EdgeDelay(width=width, window=v2["edge_window"] if v2 else EDGE_WINDOW_S,
                                        bps=self.L.line.bps)
            if self.edge_v2:
                t, b = getattr(self.L, "edge_own", None) or (-1e9, None)
                self.edge_own = EdgeOwn(b if now - t <= EDGE_PATH_KEEP_S else None)
            if self.host:
                self.relay.at = 0
                self.edge_seats = EdgeSeats(self.edge.nsrc, now, v2=v2)
                self.edge_via = EdgeVia()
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
        self.mark = (self.go_t, 0, 0, 0)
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
                self.stop is not None:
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
        sid, stop = self.sid, self.stop
        log.info("lockstep %08X ended (%s): %s", self.sid, why, self.summary())
        if self.probe and self.feed and self.feed.probe and not self.probe.reported:
            log.info("lag probe summary %s", json.dumps(self.probe.summary(self.seat), sort_keys=True))
        if self.relay and self.relay.record:
            self.relay.record.close()
        if self.feed and self.feed.keepalive:
            log.info("lockstep %08X: our Saturn's longest silence %.2f s", self.sid, self.feed.max_quiet)
        if self.room and self.pending and not self.active and over:
            self.L.start_cancelled(self.game, why)      # never GO: no game to leave, its switchboard is told
        elif stop is not None:
            self._leave_for(stop)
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
        """A leaving seat's tail to its LS_END, or b"": its last frame, then the pads some helper lacks (first, count)."""
        e = self.edge
        if e is None or self.host or e.seat >= e.nsrc or e.watching(e.seat) or e.gone(e.seat):
            return b""
        last, first, pads = e.last_words()
        return b"" if None in pads else struct.pack(">iIB", last, first, len(pads)) + _edge_pads(pads, self.width)

    def _seat_leaves(self, src, body):
        """Host: a seat's LS_END. With its last words (_last_words) it is dropped at once; else its silence does it."""
        tail, w = body[5:], self.width
        if self.edge is None or body[4:5] != b"\0" or len(tail) < 9 or len(tail) != 9 + tail[8] * w:
            return
        last, first, n = struct.unpack(">iIB", tail[:9])
        x = self.edge.leave(src, last, first, [int.from_bytes(tail[9 + i * w:9 + (i + 1) * w], "big") for i in range(n)])
        if x is not None:
            log.info("lockstep %08X: --sync edge: %s left; an idle pad from frame %d", self.sid, self._edge_name(src), x)

    def _leave_for(self, stop):
        """The session ends for a switch, or back to the room (game LOBBY_PICK): a hook that can reset its console does
        so when this helper does not load the next disc (or the lobby disc) itself (a launcher)."""
        f, now = self.feed, self.L.clock()
        if not (self.active and f is not None):
            return
        if stop["game"] == LOBBY_PICK:
            self.L.presence.set_returning(True)
        if f.leave_gone(now) or stop.get("gone"):
            log.info("lockstep %08X: our Saturn silent %.1f s since its player's leave at run %d: its hook reset it; no "
                     "RESET is sent unless it is heard again", self.sid, now - f.last_rx, f.run)
            self.leaver = dict(feed=f, stop=stop, sid=self.sid, t=now, load=True)
            return
        self._send_away(f, stop, self.sid)

    def _send_away(self, f, stop, sid, reset=True):
        """_leave_for's last step. reset False: only a launcher's load. Returns whether it was done."""
        back = stop["game"] == LOBBY_PICK
        if self.L.leave_to_room() if back else not self.L.hook_reset(stop["game"]):
            log.info("lockstep %08X: our Saturn leaves at run %d (stop frame %s); the launcher loads the %s", sid,
                     f.run, stop["frame"], "disc it goes back with" if back else "next disc")
        elif not reset:
            return False
        elif f.can_reset:
            log.info("lockstep %08X: our Saturn's hook resets the console at run %d (stop frame %s)", sid, f.run,
                     stop["frame"])
            for _ in range(3):
                self.deliver(ls_reset())
        else:
            self.L.reset_needed = True          # nothing here can reset it: its player must
            log.info("lockstep %08X: our Saturn leaves at run %d (stop frame %s); its hook cannot reset it", sid,
                     f.run, stop["frame"])
        return True

    def leaver_in(self, data):
        """Our Saturn's bytes after a session that counted it as gone: its game's packets say it is still there."""
        if self.leaver is not None:
            self.leaver["feed"].feed(data)
            self._leaver_tick(self.L.clock())

    def leaver_may_hold(self):
        """A console counted as gone whose combo may still be held, were it only loading."""
        return self.leaver is not None and self.leaver["feed"].leave_may_hold(self.L.clock())

    def _leaver_tick(self, now):
        """A console counted as gone is sent away only once its combo cannot be held any more: a launcher loads its
        disc then; a RESET goes only to one heard again, and still talking."""
        w = self.leaver
        if w is None or self.leaver_may_hold():
            return
        f = w["feed"]
        alive = f.lead_t > w["t"] and now - f.last_rx < LS_LEAVE_GONE_S
        load, w["load"] = w["load"], False
        if (alive or load) and self._send_away(f, w["stop"], w["sid"], reset=alive):
            self.leaver = None

    def back_to_room(self):
        """The game ends with no stop frame: our console goes back to the room when the session ends."""
        if self.sid is not None and self.stop is None:
            self.stop = dict(frame=None, game=LOBBY_PICK, t=self.L.clock(), own=True)

    def on_release(self, why=None, tell=True):
        """Our player's leave, and an end of the game (why), act once A+B+C+Start is up: a console reset with it held
        boots to the BIOS CD player."""
        if why:
            self.end_after = (why, tell)
        f = self.feed
        if f is not None and f.leave_held(self.L.clock()):
            return
        if self.end_after:
            self.end(*self.end_after)
        elif f is not None and f.leaving and not self.left:
            self.our_player_left()

    def our_player_left(self):
        """Our player pressed A+B+C+Start (the hook's LEAD): the host (the room's host whenever it plays) ends the game
        for everyone at one frame, back to the room; anyone else leaves alone and its port plays on as an idle pad."""
        gone = not self.host and self.feed.leave_gone(self.L.clock())   # the host's stop waits for our run: say so
        if self.left or not self.active or self.stop is not None and not gone:
            return
        self.left = True
        if self.host and self.relay is not None:
            log.info("lockstep %08X: our player, the host, ends the game for everyone", self.sid)
            self.stop_all(LOBBY_PICK, None)
            return
        log.info("lockstep %08X: our player leaves; the others play on with an idle pad in our port", self.sid)
        if self.stop is None:
            self.stop = dict(frame=None, game=LOBBY_PICK, t=self.L.clock(), own=True)
        self.end("our player left the game")

    def stop_all(self, game, done, over=None):
        """Host: bundle nothing past the next frame, so every console stops at the same run; once each has reached it
        (or LS_STOP_S), the session ends for a switch and done() runs. Returns that frame, or None (not the host).
        over: dict(why, news) when the game is over and not switched."""
        if not (self.host and self.relay is not None and self.sid is not None):
            return None
        self._flush()
        if self.sid is None:            # our Saturn's line was dead: the game is over for every console
            if done:
                done()
            return None
        now = self.L.clock()
        if self.stop is not None:
            self.stop.update(game=game, done=done)
            for k in ("why", "news"):
                self.stop.pop(k, None)
            return self.stop["frame"]
        if self.edge is not None:       # edge: no host bundles; every console stops at the host's horizon
            self.edge.hold(self.edge.horizon)
            frame = self.edge.horizon
        else:
            f = self.relay.loc_close()  # past what a console playing alone may already have played
            self.relay.hold = f if self.relay.hold is None else min(self.relay.hold, f)
            frame = self.relay.hold
        self.stop = dict(frame=frame, game=game, t=now, done=done, sent=0.0, **over or {})
        frame = self.stop["frame"]
        log.info("lockstep %08X: every console stops at frame %d (next game %08X)", self.sid, frame, game)
        self._stop_tick(now)
        return frame

    def _stopped(self):
        """Sources in the session that have not reached the stop frame (those never heard from are not waited on)."""
        st, r, e = self.stop, self.relay, self.edge
        heard = {self.recv[h] for h in self.acked if h in self.recv}
        out = []
        for s in range(len(self.srcs)):
            if s in r.dead or (e is not None and e.gone(s)) or (s != self.src and s not in heard) or \
                    (s == self.src and (not self.active or self.feed.leave_gone(self.L.clock()))):
                continue
            run = self.feed.run if s == self.src else self.runs.get(s, -1)
            if 0 <= run < st["frame"] or (run < 0 and s != self.src and s not in self.runs):
                out.append(s)
        return out

    def _stop_tick(self, now):
        st, e = self.stop, self.edge
        if e is not None:               # who sends no pad any more would keep the others from the stop frame
            for s in e.not_run()[0] + [self.src] * self.feed.leave_gone(now):
                if s < e.nsrc and not e.gone(s) and not e.watching(s):
                    log.info("lockstep %08X: seat %d (%s) sends no more pads: idle to the stop from frame %d", self.sid,
                             s + 1, self._src_name(s), e.drop(s))
        if now - st["sent"] >= LS_START_S:
            st["sent"] = now
            body = struct.pack(">III", self.sid, st["frame"], st["game"])
            for hid in self.recv:
                p = self.L.peers.get(hid)
                if p and p.sess:
                    self.L._send(D_LS_STOP, body, p)
        late = self._stopped()
        if late and now - st["t"] < LS_STOP_S or self.feed is not None and self.feed.leave_held(now):
            return
        if late:
            log.info("lockstep %08X: %s did not reach frame %d in %.0f s; the switch goes on", self.sid,
                     ", ".join(self._src_name(s) for s in late), st["frame"], LS_STOP_S)
        else:
            log.info("lockstep %08X: every console is at frame %d after %.2f s", self.sid, st["frame"], now - st["t"])
        self.end(st.get("why", "the host switches the game"))

    def _p1_name(self):
        ports = self.relay.ports if self.relay else self.ports
        s = ports[0] if ports else None
        return self._src_name(s) if s is not None and s < len(self.srcs) and self.srcs[s] else ""

    def title_prompt(self):
        """What our player waits for at a game's title, or None: P1's START (TITLE_START games, before P1 pressed it)."""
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

    def seat_left(self, src, why, news=("%s left - playing on as an idle pad", "%s left: an idle pad now")):
        """Host: a console left the game; the rest play on with an idle pad in its port, if it plays one."""
        name = self._src_name(src)
        port = self.relay.ports.index(src) if src in self.relay.ports else None
        if port is None:
            log.info("lockstep %08X: %s, watching: %s at frame %d", self.sid, name, why, self.relay.frame_now())
            return
        log.info("lockstep %08X: seat %d (%s): %s at frame %d; %s", self.sid, port + 1, name, why,
                 self.relay.frame_now(), "it plays on as an idle pad" if self._players() else "nobody plays now")
        self._seat_news(name, news)

    def _no_show(self, src):
        self.seat_left(src, "no pad for its first run and no sign of its console in %.0f s" % self.relay.no_show,
                       ("%s didn't load - playing on without them", "%s didn't load: playing on"))

    def _still_booting(self, before, now):
        for src in sorted(self.relay.spared - before):
            log.info("lockstep %08X: %s has no first run %.0f s in, but its console showed life %.0f s ago: still "
                     "booting, waited for", self.sid, self._src_name(src), now - self.relay.t_start,
                     now - self.relay.alive[src])

    def _edge_no_show(self, now):
        """The host in Per player: LsRelay.check_no_show for the consoles whose game has sent no run."""
        e, r = self.edge, self.relay
        gone, seats = e.not_run()
        self.edge_ran = not gone
        spared = set(r.spared)
        for s in r.check_no_show(self.src, gone, seats):
            e.drop(s)
            self._no_show(s)
        self._still_booting(spared, now)

    def _seat_news(self, name, news):
        if self._players():
            self.L.rooms.game_news(news[0] % name, news[1] % name)
            return
        what = news[0].partition(" - ")[0] % name
        self.over_news = what + " - the game is over"
        self.L.rooms.game_news(what + " - nobody is playing", what + ": nobody plays")

    def _players(self):
        """Host: the sources whose pads a port plays now, still in the game."""
        r, e = self.relay, self.edge
        return r._played() if e is None else [s for s in e.ports_at() if s is not None and s not in r.dead and
                                              not e.gone(s)]

    def _empty_check(self, now):
        """Host: a game nobody plays any more ends for every console, after the time a watcher has to take a port."""
        r = self.relay
        if self.stop is not None or r.replay is not None or self._players():
            self.empty_t = self.over_news = None
            return
        self.empty_t = now if self.empty_t is None else self.empty_t
        ports = r.ports if self.edge is None else self.edge.ports_at()
        # a port unplugged at the start can be given to nobody
        wait = 0.0 if len(r.absent) >= self.seats else LS_EMPTY_S if any(s is not None for s in ports) else LS_HANDOVER_S
        if now - self.empty_t < wait:
            return
        log.info("lockstep %08X: nobody has played for %.0f s: the game is over for everyone", self.sid,
                 now - self.empty_t)
        news = self.over_news if self.over_news and len(self.over_news) <= NEWS_MAX else \
            "Nobody is playing - the game is over"
        self.stop_all(LOBBY_PICK, None, dict(why="nobody plays any more", news=news))

    def seat_gone(self, seat):
        """Whether a seat of our session has been given up on (it plays as an idle pad): the host's own count, else its
        last report."""
        r = self.relay
        if r is None:
            rows = self.health["rows"] if self.health else []
            return seat < len(rows) and rows[seat]["gone"]
        s = r.ports[seat] if seat < len(r.ports) else None
        return s is not None and s in r.dead and seat not in r.absent

    def summary(self):
        f = self.feed
        e = self.edge
        s = "frame %d" % (e.next_rel if e is not None else self.relay.next if self.relay else self.host_next)
        if e is not None:               # Per player: our own seat's delay, as every helper's line says it
            d = e.last_delay(e.seat) if e.seat < e.nsrc else EDGE_DROP
            d = d if d == EDGE_DROP else max(d, e.floor)
            s += ", watching" if d == EDGE_DROP else ", delay %d" % d
        elif self.relay:
            s += ", delay %d" % (self.delay + self.relay.shift)
        elif self.health:
            s += ", delay %d" % self.health["delay"]
        if f:
            s += "; our Saturn: run %d, %d packets, %d B up, %d B down, lead %.1f, %d runs began before their " \
                 "bundle was sent, %d go-backs (%d bundles resent), %d runs filled, %d bad packets, round trip %s, loop %s, hook %s; its " \
                 "counts: stalls %d, drops %d, rx errors %d, waits of 12 ms or more %d (%.2f s)" % (
                     f.run, f.packets, f.up_bytes, f.down_bytes, f.lead_sum / max(1, f.lead_n), f.unsent, f.naks,
                     f.resent, f.gaps, f.parser.bad, "%.0f ms" % (f.trips.rtt * 1000) if f.trips.rtt else "unknown",
                     "%.0f ms" % (f.trips.loop * 1000) if f.trips.loop else "unknown", f.hook_text(), f.aux["stalls"], f.aux["drops"], f.aux["rx_bad"],
                     *f.waited_long)
        if self.relay:
            r = self.relay
            s += "; %s; seats given up %s; late pads %d; last pad in by seat %s; seats %s" % (
                r.desync_text(self._src_name), sorted(x + 1 for x in r.dead) or "none", r.late, "/".join(map(str, r.last)),
                " ".join("%s:%s" % (k + 1 if isinstance(k, int) else k, "/".join(str(v.get(x, "-")) for x in LS_AUX[1:]))
                         for k, v in sorted(self.stats.items(), key=lambda kv: str(kv[0]))))
        if self.probe and f and f.probe:
            s += "; " + self.probe.text(self.seat)
        return s

    # -- our Saturn --

    def from_saturn(self, data):
        f = self.feed
        if not f:
            self.leaver_in(data)
            return
        new = f.feed(data)
        self._stuck_said(f)
        if self.ctl is not None:
            new = self._ctl_runs(new)
        if self.probe:
            new = self._probe(new)
        self.stats[self.src] = dict(f.aux)
        self.on_release()
        if self.feed is None:
            return
        if self.edge is not None:
            if new and self.edge_own is not None:
                for _ in new:
                    self.edge_own.ran(self.L.clock())
                self._edge_floor(self.L.clock())
            for frame, pad in new:
                self.edge.own(frame - self.delay, pad)
            self._own_checks()
            return                      # tick(), later in this pass of the main loop, sends, releases and pumps
        elif self.host:
            for frame, pad in new:
                self.host_pace.ran(self.L.clock())
                self.relay.put(self.src, frame, pad)
            if f.turn is not None:
                self.turns[self.src] = f.turn
            self._local_own()
            self._own_checks()
            self._emit_later()
            return                      # _flush pumps
        else:
            for frame, pad in new:
                self.inputs[frame] = pad
            if self.solo:
                self._solo()
            elif new:
                self._send_in()
            if not self.solo and (self.loc_need is not None or f.turn != self.turn_sent or
                                  f.ended != self.ended_sent):
                self._send_act()
        self.pump()

    def _own_checks(self):
        """Host: our own console's checks into the compare."""
        if self.relay is None:
            return
        f = self.feed
        self.relay.parts = self.relay.parts or f.parts     # every console runs the host's disc
        for fr, h in f.hashes:
            self.relay.put_hash(self.src, fr, h)
        f.hashes = []

    def ctl_pad(self, pad, fields, what):
        """--debug-remote in a game: `pad` (smpcpad.h bits) ORed into our Saturn's own pad for its next `fields` runs
        before the pad leaves this helper, so every console plays it; A+B+C+Start is our player's leave, as the hook's
        LEAD bit. The ctl answer."""
        f = self.feed
        if not getattr(self.L, "debug_remote", False):
            return "error: the remote pad in a game needs --debug-remote"
        if f is None or not self.active or self.sid is None or self.stop is not None or self.left:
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

    def _local_want(self):
        """Host: (source, port) of the one player the consoles' games say competes now, in a ROOM_ACTIVE game, or None.
        The report at the latest run counts: a console playing alone is ahead of the rest."""
        r = self.relay
        if not self.L.active_player or not self.turns or self.stop is not None or (_room_game(self.L.view.title_for(self.game), self.game) or
                                                       (None,))[0] not in ROOM_ACTIVE:
            return None
        trun, mask = max(self.turns.values())
        mask &= ~LS_TURN_HALF
        racing = mask & (LS_TURN_MENU - 1)
        if racing & (racing - 1):
            # two or more compete: their pads are played as ever, and the hook plays none alone for LS_RACE_RUNS after
            # (the next report is up to 3 runs on)
            self.raced = max(self.raced, trun + 3)
            r.loc_from = max(r.loc_from, self.raced + LS_RACE_RUNS)
            return None
        port = mask.bit_length() - 1
        if port < 0 or mask != racing or port >= r.seats:
            return None
        s = r.ports[port]
        # a console whose own game has ended its turn since that report plays nothing alone on the report's word
        return (s, port) if s is not None and s in self.turns and r.loc_ended.get(s, -1) < trun else None

    def _local_own(self):
        """Host, our own console in a stretch: the pads it played alone go to the relay."""
        l, f = self.relay.loc, self.feed
        if l is not None and l["src"] == self.src:
            run = self.relay.next
            while run in f.exact:
                self.relay.lput(self.src, run, f.exact[run])
                run += 1
            if f.ended is not None:
                self.relay.lend(self.src, f.ended)

    def _local_tell(self, resend=False):
        """Host: the stretch's console learns how far it may play (ours at once, a seat's by D_LS_LOCAL), and the
        one before it that it has none."""
        r = self.relay
        for what, src, port, x, frame, why in r.loc_events:
            if what == "begin":
                log.info("lockstep %08X: seat %d (%s) plays its own pad at once from frame %d: the one player "
                         "competing", self.sid, port + 1, self._src_name(src), x)
            else:
                log.info("lockstep %08X: seat %d (%s) played its own pad for frames %d-%d (%s)", self.sid, port + 1,
                         self._src_name(src), x, frame - 1, why or "the turn changed")
                self.stall_hist.clear()     # the others trailed it: their stalls there are no measure of their lines
                self.last_hist.clear()
        r.loc_events = []
        l = r.loc
        now = (l["src"], l["port"], l["x"], l["lim"]) if l is not None else None
        if now == self.loc_told and not resend:
            return
        old, self.loc_told = self.loc_told, now
        for st in (old, now) if old is not None and (now is None or old[0] != now[0]) else (now,):
            if st is None:
                continue
            src, port, x, lim = st if st is now else (st[0], 0, 0, 0)
            if src == self.src:
                if self.feed is not None:
                    self.feed.local(port, x, lim)
                    self._local_own()
                continue
            p = next((self.L.peers.get(h) for h, seat in self.recv.items() if seat == src), None)
            if p is not None and p.sess:
                self.L._send(D_LS_LOCAL, struct.pack(">IBBIII", self.sid, src, port, x, lim, r.next), p)

    def _on_local(self, p, body):
        """A seat: the host says which runs our Saturn plays alone, and from which run it lacks the pads."""
        if self.host or p.hid != self.host_hid or len(body) < 18 or self.feed is None:
            return
        sid, src, port, x, lim, need = struct.unpack(">IBBIII", body[:18])
        if sid != self.sid or src != self.src or need < self.loc_seen:
            return
        self.loc_seen = need
        self.feed.local(port, x, lim)
        self.loc_need = need if lim > x else None
        if self.loc_need is not None:
            self._send_act()
        self.pump()

    def _send_act(self):
        """A seat: who our game says competes and, in a stretch, the pads our Saturn played from the run the host lacks."""
        p, f = self.L.peers.get(self.host_hid), self.feed
        if p is None or not p.sess or f is None or self.save_wait:
            return
        pads, run = [], self.loc_need
        while run is not None and run in f.exact and len(pads) < 64:
            pads.append(f.exact[run])
            run += 1
        self.turn_sent, self.ended_sent = f.turn, f.ended
        t = f.turn or (0xFFFFFFFF, 0)
        self.L._send(D_LS_ACT, struct.pack(">IBIBIBI", self.sid, self.src, t[0], t[1], self.loc_need or 0, len(pads),
                                           0xFFFFFFFF if f.ended is None else f.ended) + ls_row(pads, self.width), p)

    def _on_act(self, p, body):
        if not self.host or len(body) < 19 or self.relay is None:
            return
        sid, src, trun, mask, first, n, ended = struct.unpack(">IBIBIBI", body[:19])
        if sid != self.sid or self.recv.get(p.hid) != src or len(body) < 19 + n * self.width:
            return
        if trun != 0xFFFFFFFF and trun >= self.turns.get(src, (-1, 0))[0]:
            self.turns[src] = (trun, mask)
        w = self.width
        for i in range(n):
            self.relay.lput(src, first + i, int.from_bytes(body[19 + i * w:19 + (i + 1) * w], "big"))
        if ended != 0xFFFFFFFF:
            self.relay.lend(src, ended)
        l = self.relay.loc
        if n and (l is None or l["src"] != src) and p.sess:   # it missed the word that its stretch is over
            self.L._send(D_LS_LOCAL, struct.pack(">IBBIII", self.sid, src, 0, 0, 0, self.relay.next), p)
        if self.edge is None:
            self._emit_later()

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
        r.loc_cool_n = int(LS_LOCAL_COOL_S * self._step_rate())
        r.loc_want = self._local_want() if self.turns else None
        r.loc_w = ls_local_window(self._step_rate())
        if r.loc is not None:
            self.loc_void = max(self.loc_void, r.loc["lim"] + int(LS_LOCAL_SETTLE_S * self._step_rate()))
        shift = r.shift
        now = self.L.clock()
        if self.pace is None:
            self.pace = Bucket(LS_BUNDLE_FPS, LS_BUNDLE_BURST, now)
        frames = r.emit(self.pace.fill(now))
        self.pace.left -= len(frames)
        self._local_tell()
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
            for f in range(max(self.have.get(hid, 0), first), self.relay.next, self._bundles_most()) or (self.relay.next,):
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
        self.in_t[seat] = self.L.clock()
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
        self.stats[seat] = {"stalls": stalls, "drops": drops, "rx_bad": rx_bad}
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
                    self._send_home(seat, self.L.clock())   # given up on, and back: it would wait for good. Its hook runs
            if fl & 8 and off + 18 <= len(body):    # then how long ago its Saturn last showed life, 0.1 s
                quiet = struct.unpack(">H", body[off + 16:off + 18])[0]
                self.relay.seen_alive(seat, self.L.clock() - quiet / 10.0)
            if fl & 16 and off + 20 <= len(body):   # then its ask as a time, ms (FFFF: it has not waited)
                ask = struct.unpack(">H", body[off + 18:off + 20])[0]
                link["ask"] = None if ask == 0xFFFF else ask / 1000.0
            self.links_of[seat] = link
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
        hashes = f.hashes[-4:] if self.edge is None else []     # edge: they go with D_LS_EDGE (_checks_tail)
        if self.edge is None:
            f.hashes = hashes
        body = struct.pack(">IBIIB", self.sid, self.src, f.have, first,
                           len(frames)) + ls_row([x[1] for x in frames], self.width)
        body += struct.pack(">HHHB", f.aux["stalls"] & 0xFFFF, f.aux["drops"] & 0xFFFF, f.aux["rx_bad"] & 0xFFFF,
                            len(hashes)) + b"".join(struct.pack(">IB", fr, h) for fr, h in hashes)
        lk = f.link()
        ran = self.edge is None or self.stop is not None    # else a stop would take its last word for "never ran"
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
            self.feed.add(first + i, body[10 + i * row:10 + (i + 1) * row], None if shift is None else first + i - shift,
                          None if leads[i] == 0xFFFF else leads[i] / 1000.0)
        self.host_next = max(self.host_next, first + n)
        self.unfed_t = None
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
            ok = seat == mine if mine is not None else self.L.hid in c["watchers"] and len(c["plays"]) <= seat < SEAT_NONE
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

    def _edge_peers(self):
        """Every other player's helper in this session (--sync edge sends each one our decided pads)."""
        hids = []
        if self.host:
            hids = list(self.recv)
        elif self.rcfg:
            hids = [h for h in self.rcfg["plays"] + list(self.rcfg["watchers"]) if h and h != self.L.hid]
        elif self.cfg:
            for i, nm in enumerate(self.cfg["seats"]):
                p = self._peer(nm) if i != self.src else None
                if p is not None:
                    hids.append(p.hid)
        return [p for p in (self.L.peers.get(h) for h in hids) if p is not None and p.sess]

    def _edge_start(self, delay):
        """Per player: each seat starts at its last session's path (EDGE_PATH_KEEP_S), never under the session's."""
        if not self.host or self.edge is None or not self.edge_v2 or self.game_fixed is not None:
            return
        now = self.L.clock()
        last = [self.L.edge_paths.get(self.srcs[s]) if s < len(self.srcs) else None for s in range(self.seats)]
        budgets = [b if b is not None and now - t <= EDGE_PATH_KEEP_S else None for t, b in (x or (0, None)
                                                                                                for x in last)]
        for s, w in enumerate(self.edge_seats.capped(budgets, [delay] * self.seats, self._run_s())):
            if w is not None and w > delay and self.edge.start(s, w):
                log.info("lockstep %08X: Per player: seat %d starts at delay %d (its last path %.0f ms)", self.sid,
                         s + 1, w, budgets[s] * 1000)

    def _run_s(self):
        return edge_run_s(self.feed.rate if self.feed is not None else 0.0)

    def _edge_budgets(self):
        e = self.edge
        out = [e.budget if s == e.seat else e.budgets.get(s) for s in range(e.nsrc)]
        if self.edge_via is not None and self.edge_via.raised:
            now = self.L.clock()
            out = [None if b is None else b + self.edge_via.extra(e, s, now) for s, b in enumerate(out)]
        return out

    def _peer_of(self, s):
        """The helper of source s, or None."""
        h = self.srcs[s] if s < len(self.srcs) else None
        return self._peer(h) if isinstance(h, str) else self.L.peers.get(h)

    def _edge_linked(self, p, s):
        """Host: whether the helpers of sources p and s name each other as linked, by their last INFO."""
        a, b = self._peer_of(p), self._peer_of(s)
        return a is None or b is None or a.members is None or b.members is None or \
            b.hid in a.members and a.hid in b.members

    def _edge_look(self, now):
        """Host: which helpers do not get another seat's pads."""
        def takes(p):
            q = self._peer_of(p)
            return q is None or bool(q.xflags & X_VIA)
        for p, s in self.edge_via.look(self.edge, now, self._edge_linked, takes):
            log.info("lockstep %08X: Per player: %s's pads do not reach %s: we pass them on (%.0f ms more)", self.sid,
                     self._edge_name(s), self._edge_name(p), 1000 * self.edge_via.extra(self.edge, s, now))
        for p, s in self.edge_via.stuck:
            self._edge_no_link(p, s)

    def _watch_far(self, s, now, why):
        """Host: a watcher that cannot keep up with the game (its link works in one direction only, or loses too much)
        is told to go back to the room; again each second it is still heard."""
        if s not in self.relay.dead:
            self.relay.dead.add(s)
            log.info("lockstep %08X: %s %s: it goes back to the room", self.sid, self._src_name(s), why)
            name = self._src_name(s)
            self.L.rooms.game_news("%s stopped watching: its link does not keep up with the game" % name,
                                   "%s stopped watching: bad link" % name)
        self._send_home(s, now)

    def _send_home(self, s, now):
        """Host: a console no longer in the game, but still heard, goes back to the room."""
        q = self._peer_of(s)
        if q is not None and q.sess and now - self.far_t.get(s, -1e9) >= 1.0:
            self.far_t[s] = now
            self.L._send(D_LS_END, struct.pack(">IB", self.sid, 0), q)

    def _edge_no_link(self, p, s):
        """Host: helper p is too old to take seat s's pads from us, and everyone waits for it. The later seat of the two
        goes back to the room; the others play on with an idle pad there."""
        e, ports = self.edge, self.edge.ports_at()
        if EDGE_DROP in (e.last_delay(p), e.last_delay(s)):     # a watcher waits alone, and the first of two is gone
            return
        out, stay = sorted((p, s), key=lambda x: ports.index(x) if x in ports else len(ports), reverse=True)
        x = e.drop(out)
        self.relay.dead.add(out)
        name, other, old = self._src_name(out), self._src_name(stay), self._src_name(p)
        log.info("lockstep %08X: Per player: no link between %s and %s for %.0f s, and %s takes no pads from us: %s goes "
                 "back to the room, an idle pad from frame %d", self.sid, self._edge_name(out), self._edge_name(stay),
                 LS_LOST_S, self._edge_name(p), name, x)
        short = "%s is out: no link to %s" % (name, other)
        self.L.rooms.game_news("%s is out: no link to %s, and %s's DreamPi or PC is too old to play without one" % (
            name, other, old), short if len(short) <= NEWS_MAX else "%s is an idle pad now" % name)
        q = self._peer_of(out)
        for _ in range(3 if q is not None and q.sess else 0):
            self.L._send(D_LS_END, struct.pack(">IB", self.sid, 0), q)

    def _edge_join_delays(self, ports):
        """Host: the delay each watching source in `ports` starts deciding at. Per player: what its own path asks, as a
        seat's (EdgeSeats' cap); its path unknown, or the delay not ours to move: the highest a playing seat has."""
        e = self.edge
        new = [s for s in ports if s is not None and e.watching(s)]
        now = [e.last_delay(s) for s in range(e.nsrc)]
        top = max([d for d in now if d != EDGE_DROP] or [self.delay])
        want = [None] * e.nsrc
        if self.edge_v2 and self.game_fixed is None and self.delay_mode() == DM_ADAPTIVE:
            want = self.edge_seats.capped(self._edge_budgets(), [top if s in new else d for s, d in enumerate(now)],
                                             self._run_s())
        return {s: top if want[s] is None else want[s] for s in new}

    def _edge_measure(self, now):
        """Our seat's legs into its EdgeDelay; the host's per-seat delays every EDGE_WINDOW_S and its drops."""
        e, ed, f = self.edge, self.edge_delay, self.feed
        ed.reads = 2 if f.fifo.read2 else 1
        idle = f.loading or (f.step_t is not None and now - f.step_t > 1.0)     # no runs moving: a sample is no path
        run_s = edge_run_s(f.rate)      # Adaptive's step rate: a load's slow second does not move it
        if self.edge_own is not None and self.edge_own.filling(now):
            f.fifo_samples.clear()      # bundles far ahead of their run waited in no one's way
        for q, add in ((f.trips.samples, ed.wait), (f.lead_samples, ed.lead), (f.fifo_samples, ed.fifo)):
            while q:
                x = q.popleft()
                if not idle:
                    add(*x)
        for p in self._edge_peers():
            if p.rtt_samples and not idle and any(e.watching(s) and self._edge_from(p, s) for s in range(e.nsrc)):
                continue                # a watcher waits for our pads alone: its samples are kept until it has a seat
            if p.rtt_samples and any(e.gone(s) and self._edge_from(p, s) for s in range(e.nsrc)):
                p.rtt_samples.clear()   # a dropped seat's helper: nobody waits for our pads there
            at = self.recv.get(p.hid) if self.edge_via is not None and p.rtt_samples else None
            while p.rtt_samples:
                x = p.rtt_samples.popleft()
                if not idle:
                    ed.internet(*x)
                    if at is not None:
                        self.edge_via.way(x[0], at, x[1])
        if now - self.edge_budget_t >= 1.0:
            self.edge_budget_t = now
            thin = self.edge_own is not None and not ed.full    # EdgeOwn has a time for a line not known yet
            e.budget = ed.budget(now, None if thin else e.delay_at(e.horizon, e.seat), run_s) if e.seat < e.nsrc else None
            if self.edge_v2 and e.budget is not None:
                e.budget += EDGE_MARGIN_S       # here alone: the host's schedule and EdgeOwn both go by it
            if self.edge_own is not None and ed.full and e.budget is not None and not idle:
                self.L.edge_own = now, e.budget     # what our next game starts at
        if self.edge_own is not None and now - self.edge_own_t >= 0.05:
            self._edge_floor(now)
        if not self.host:
            return
        if self.game_fixed is None and self.delay_mode() == DM_ADAPTIVE:
            budgets = self._edge_budgets()
            up = self._up_rate(f.rate)
            if self.edge_v2 and e.cap is None and f.fps >= 30:    # a path only while the game runs
                for s, b in enumerate(budgets):
                    if b is not None and s < len(self.srcs) and self.srcs[s]:
                        self.L.edge_paths[self.srcs[s]] = (now, b)
            for s, d in self.edge_seats.evaluate(now, e.own_next, budgets,
                                                 [e.last_delay(s) for s in range(e.nsrc)], run_s, idle,
                                                 edge_run_s(up) if up > f.rate else None):
                log.info("lockstep %08X: --sync edge: seat %d's delay %d -> %d from frame %d (its path %s, %.0f runs/s)%s",
                         self.sid, s + 1, e.last_delay(s), d,
                         e.lower(s, d) if d < e.last_delay(s) else e.schedule(e.horizon, s, d),
                         "unknown" if budgets[s] is None else "%.0f ms" % (budgets[s] * 1000), 1 / run_s,
                         "; " + ed.longest(now) if s == e.seat and ed.longest(now) else "")
        for s in range(e.nsrc):
            heard = e.heard.get(s)
            if s == e.seat or e.gone(s) or e.watching(s) or \
                    now - (e.t0 + LS_NO_SHOW_S if heard is None else heard) < LS_LOST_S:
                continue
            x = e.drop(s)
            name = self._src_name(s)
            log.info("lockstep %08X: --sync edge: seat %d (%s): its helper silent %.0f s; an idle pad from frame %d",
                     self.sid, s + 1, name, LS_LOST_S, x)
            self._seat_news(name, ("%s left - playing on as an idle pad", "%s left: an idle pad now"))
        if not self.edge_ran:
            self._edge_no_show(now)

    def _edge_floor(self, now):
        """Per player: our seat's delay by its own helper, in play at its next frame (_decide: the next run or datagram)."""
        e, f, own = self.edge, self.feed, self.edge_own
        self.edge_own_t = now
        while f.waited:
            own.waited(*f.waited.popleft())
        if e.seat >= e.nsrc or e.own_next <= 0:     # not before its first run: the host sees by its pads that it ran
            return
        sched = e.delay_at(e.decided + 1)
        if sched == EDGE_DROP:
            return
        e.floor = own.delay(now, e.budget, self.edge_delay.full, f.rate, f.cap, sched)

    def _edge_tick(self, now):
        e = self.edge
        if self.feed is not None and self.edge_delay is not None:
            self._edge_measure(now)
        v = self.edge_via
        if v is not None:
            for s in [s for s in e.words if e.too_far(s)]:
                e.words.discard(s)
                self._watch_far(s, now, "is more than %d frames behind the game" % EDGE_WATCH_FAR)
            if e.words and now >= v.next_t:
                self._edge_look(now)
            v = v if v.via else None
        wait = self.save_wait           # an older host takes our first D_LS_EDGE as "it has the save" and sends no more
        for s, own in () if wait else e.laggards(now):
            p = self._peer_of(s)
            if p is not None and p.sess:
                self.L._send(D_LS_EDGE, struct.pack(">I", self.sid) + own + self._checks_tail(p, now), p)
        body = None if wait else e.send(now)
        if body is not None or v is not None:
            new = e.sent_new
            for p in self._edge_peers():
                at = self.recv.get(p.hid) if v is not None else None
                got = v.passed(e, at, now, body is None) if at in e.peer_have else ()
                if body is None and not got:
                    continue
                own = e.send_via(now, got) if got else body
                data = struct.pack(">I", self.sid) + own + self._checks_tail(p, now)
                for _ in range(2 if body is not None and new > 1 else 1):   # new pads that share a datagram share its loss
                    self.L._send(D_LS_EDGE, data, p)
        out = self.feed.run < 0 and e.gone(e.seat)      # given up on: its game never joins in the middle
        for f, row in e.release():
            if not out:
                self.feed.add(f, ls_row(list(row), self.width), f)
        if self.host:
            self.relay.at = e.next_rel
        if (not self.host or self.edge_own is not None) and e.seat < e.nsrc and self.edge_delay is not None:
            d = e.last_delay(e.seat)    # the host knows our path only as a sum: its leg is named here
            d = d if d == EDGE_DROP else max(d, e.floor)
            if d != self.own_delay and d != EDGE_DROP:
                if self.own_delay is not None:
                    log.info("lockstep %08X: our delay (seat %d) %d -> %d; %s", self.sid, e.seat + 1, self.own_delay, d,
                             self.edge_delay.longest(now) or "no path measured")
                self.own_delay = d
        if not self.host and e.ports_at() != self.ports:
            self.ports = e.ports_at()
            log.info("lockstep %08X: the host's ports: %s", self.sid,
                     " ".join("-" if s is None else str(s) for s in self.ports))
        self.pump()
        if self.edge is None:           # its send found our Saturn's line dead: the session is over
            return
        self._edge_watch(now)
        if now >= self.next_edge_report:
            self.next_edge_report = now + LS_REPORT_S
            log.info("lockstep %08X: %s", self.sid, self.edge_text(now))

    def _checks_tail(self, p, now):
        """D_LS_EDGE's tail for p. A seat's to the host: EDGE_CHECKS, run / 4 of its first check not acknowledged, a
        count, a byte each (FF: its console sent none at that run). The host's: EDGE_CHECKS, the next it lacks of p's."""
        if self.host:
            src = self.recv.get(p.hid)
            if src not in self.check_due:
                return b""
            self.check_due.discard(src)
            return struct.pack(">BI", EDGE_CHECKS, self.check_next[src])
        h = self.feed.hashes if self.feed is not None and p.hid == self.host_hid else []
        if not h or h[-1][0] == self.check_sent[0] and now - self.check_sent[1] < EDGE_CHECKS_S:
            return b""
        if self.check_ack is None and len(h) >= LS_CHECKS_KEEP:
            if not self.check_off:
                self.check_off = True
                log.info("lockstep %08X: our Saturn's checks are not compared: the host's helper takes none (update it)",
                         self.sid)
            return b""
        self.check_sent = (h[-1][0], now)
        k, vals = h[0][0] >> 2, bytearray()
        for r, v in h:
            i = (r >> 2) - k
            if i >= 255:
                break
            vals.extend(b"\xff" * (i - len(vals)))
            vals.append(v)
        return struct.pack(">BIB", EDGE_CHECKS, k, len(vals)) + vals

    def _on_checks(self, p, src, tail):
        if len(tail) < 5 or tail[0] != EDGE_CHECKS:
            return                      # none, or a later helper's
        k = struct.unpack(">I", tail[1:5])[0]
        if not self.host:
            if p.hid == self.host_hid:
                self.check_ack = k
                self.feed.hashes = [x for x in self.feed.hashes if x[0] >> 2 >= k]
            return
        n = tail[5] if len(tail) > 5 else 0
        if not n or len(tail) < 6 + n:
            return
        r, have, x = self.relay, self.check_next.get(src, 0), self.edge.dropped_at(src)
        for i in range(max(k, have), k + n):
            # a dropped seat's console may have played pads from its drop frame on that nobody else did
            if tail[6 + i - k] != 0xFF and 4 * i < r.frame_now() + LS_KEEP and (x is None or 4 * i < x):
                r.put_hash(src, 4 * i, tail[6 + i - k])
        self.check_next[src] = min(max(have, k + n), 0xFFFFFFFF)
        self.check_due.add(src)

    def _checks_watch(self):
        """Host: each console whose checks are not compared, said once (again when it was since)."""
        r = self.relay
        if r is None or not self.active or r.frame_now() < LS_KEEP:
            return
        no = dict((s, w) for s, w in r.unchecked().items() if w)
        for s in sorted(set(no) - self.check_told):
            log.info("lockstep %08X: checks not compared: %s (%s)", self.sid, no[s] % self._src_name(s),
                     "seat %d" % (s + 1) if s < self.seats else "watching")
        self.check_told = set(no)

    def _edge_name(self, s):
        return "P%d %s" % (s + 1, self._src_name(s)) if s < self.seats else "W%d %s" % (s - self.seats + 1,
                                                                                        self._src_name(s))

    def edge_text(self, now):
        """--sync edge's state line (periodic and `ctl edge`): ours, what we hold of each seat, each peer's."""
        e = self.edge
        held = " ".join("P%d %d" % (s + 1, e.have[s]) for s in range(e.seats))
        peers = []
        for s in sorted(e.peer_have):
            heard = e.heard.get(s)
            peers.append("%s has %s, heard %s, last %s B" % (
                self._edge_name(s), "/".join(str(x) for x in e.peer_have[s]),
                "%.1f s ago" % (now - heard) if heard is not None else "never", e.rx_size.get(s, "-")))
        drops = ", ".join("%s %d" % (n, d[2]) for n, d in sorted(self.edge_drops.items())) or "none"
        return ("edge state: seat %s, decided %d, released to %d, horizon %d%s; held %s; peers: %s; dropped: %s" % (
            e.seat + 1 if e.seat < e.seats else "none (watching)", e.decided, e.next_rel - 1, e.horizon,
            "" if e.cap is None else ", stop frame %d" % e.cap, held, "; ".join(peers) or "none heard", drops))

    def _edge_watch(self, now):
        """A release that waits over EDGE_STALL_S: its frame and the seats it lacks (again each LS_REPORT_S)."""
        f, missing = self.edge.waiting()
        w = self.edge_wait
        if w is None or w[0] != f:
            self.edge_wait = [f, now, None]
            return
        if self.edge.cap is not None and f >= self.edge.cap:
            return                      # the stop frame: no frame past it is meant to come
        if now - w[1] >= EDGE_STALL_S and (w[2] is None or now - w[2] >= LS_REPORT_S):
            w[2] = now
            if missing is None:
                who = "the lockstep host's horizon %d" % self.edge.horizon
            else:
                who = ", ".join("seat %d (%s)" % (s + 1, self._src_name(s)) for s in missing) or "nothing"
            log.info("lockstep %08X: release stalled at frame %d waiting on %s for %.1f s", self.sid, f, who, now - w[1])

    def _edge_dropped(self, p, body, err):
        """A D_LS_EDGE of our session that edge_unpack refused: logged (rate-limited per sender), never silent."""
        now, name = self.L.clock(), p.name if p is not None else "?"
        d = self.edge_drops.setdefault(name, [None, 0, 0])      # last logged, not logged since, total
        d[2] += 1
        if d[0] is not None and now - d[0] < EDGE_DROP_LOG_S:
            d[1] += 1
            return
        more = " (%d more dropped since)" % d[1] if d[1] else ""
        d[0], d[1] = now, 0
        log.info("lockstep %08X: dropped a D_LS_EDGE from %s: %s %s (%d B, first %s)%s", self.sid, name,
                 type(err).__name__, err, len(body) - 4, body[4:20].hex(), more)

    def _edge_from(self, p, s):
        """Is s the source this session gave linked helper p? p's id is the link's; s is only what its datagram says.
        The sources (srcs, recv) are fixed at START: a live swap moves ports, never a helper's source."""
        if self.host:
            return self.recv.get(p.hid) == s
        mine = [i for i, h in enumerate(self.srcs)
                if i != self.src and (h == p.hid or (isinstance(h, str) and self._peer(h) is p))]
        if s < self.seats or s == self.edge.host_seat or self.edge.nsrc > self.seats:
            return s in mine
        # a watcher: its place in our list may not be the host's (the list was still settling at START)
        return not any(i < self.seats for i in mine) and \
            (bool(mine) or (self.rcfg is not None and p.hid in self.rcfg["watchers"]))

    def _on_edge(self, p, body):
        if self.edge is None or len(body) < 4 or struct.unpack(">I", body[:4])[0] != self.sid:
            return
        if len(body) > 4 and not self._edge_from(p, body[4]):
            self._edge_dropped(p, body, ValueError("its helper is not seat %d's" % (body[4] + 1)))
            return
        if self.host and not self.shared:
            self.acked.add(p.hid)       # it took our START; with a save only D_LS_IN says so: that waits for the save
        try:
            tail = self.edge.receive(body[4:], self.L.clock())
        except (struct.error, IndexError, ValueError) as err:
            self._edge_dropped(p, body, err)
            return
        self._on_checks(p, body[4], tail or b"")    # no _edge_tick: tick() runs one for all that this pass read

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
            self._on_health(p, body)
        elif dtype == D_LS_MAP:
            self._on_map(p, body)
        elif dtype == D_LS_SEAT:
            self._on_seat(p, body)
        elif dtype == D_LS_SAVE:
            self._on_save(p, body)
        elif dtype == D_LS_EDGE:
            self._on_edge(p, body)
        elif dtype == D_LS_LOCAL:
            self._on_local(p, body)
        elif dtype == D_LS_ACT:
            self._on_act(p, body)
        elif dtype == D_LS_STOP and len(body) >= 12 and not self.host and p.hid == self.host_hid:
            sid, frame, game = struct.unpack(">III", body[:12])
            if sid == self.sid and self.stop is None:
                self.stop = dict(frame=frame, game=game, t=self.L.clock())
                if self.edge is not None:   # no frame at or past it is released here either
                    self.edge.hold(frame)
                log.info("lockstep %08X: the host stops every console at frame %d (next game %08X); our Saturn is at "
                         "run %d", sid, frame, game, self.feed.run if self.feed else -1)
                self._send_in()
        elif dtype == D_LS_END and len(body) >= 4 and struct.unpack(">I", body[:4])[0] == self.sid:
            if not self.host and p.hid == self.host_hid and len(body) >= 9 and body[4] == LS_END_SWITCH and \
                    self.stop is None:
                self.stop = dict(frame=None, game=struct.unpack(">I", body[5:9])[0], t=self.L.clock())
            if self.host:
                src = self.recv.get(p.hid)
                if src is not None and src not in self.relay.dead:
                    self._flush()
                    if self.sid is None:
                        return
                    self.relay.dead.add(src)
                    self.seat_left(src, "left (%s)" % p.label())
                    self._seat_leaves(src, body)
                    self._emit()
            elif p.hid == self.host_hid and not self.solo:
                if self.stop is not None:
                    self.on_release("the host switches the game", tell=False)
                elif self.rcfg is not None and self.rcfg["sid"] == self.sid:
                    self.back_to_room()
                    self.on_release("the host ended the room's game", tell=False)     # back to the room
                else:
                    self._go_solo("the host ended the session")

    def _stalls_of(self, s):
        """Its hook's stall count (16-bit, as reported), or None: ours from the feed, a seat's from its last D_LS_IN."""
        if s == self.src and self.feed is not None:
            return self.feed.aux["stalls"]
        st = self.stats.get(s)
        return None if st is None else st["stalls"]

    def _stall_share(self, s, frame, win=None):
        """Share of the last LS_LOWER_S of frames (win) on which this console's hook stalled, or None (not yet known)."""
        return self._share(self.stall_hist, s, frame, self._stalls_of(s), win)

    def _last_share(self, s, frame, win=None):
        """Share of the last LS_LOWER_S of frames the host waited on this console's pad (the last one in), or None."""
        last = self.relay.last
        return self._share(self.last_hist, s, frame, last[s] if s < len(last) else None, win)

    def _share(self, hist, s, frame, n, win=None):
        """Share of the last LS_LOWER_S of frames (win) a count (16-bit) rose on, from its history in hist, or None."""
        if n is None:
            return None
        h = hist.setdefault(s, collections.deque())
        win = win or ls_runs(LS_LOWER_S, self._step_rate())
        if not h or h[-1][0] != frame:
            h.append((frame, n))
        while len(h) > 1 and h[1][0] <= frame - win:
            h.popleft()
        f0, n0 = h[0]
        if frame - f0 < win * 0.9:
            return None
        return ((n - n0) & 0xFFFF) / float(frame - f0)

    def _step_rate(self):
        """Host: the game's step rate, as our own Saturn's feed measures it (60 while it has none)."""
        return getattr(self.feed, "rate", 60.0)

    def _up_rate(self, rate):
        """Host: the step rate, or the faster one the last second alone reads as (a raise does not wait for a second)."""
        fps = getattr(self.feed, "fps", 0.0)
        up = max(rate, ls_rate_up(fps)) if fps > rate * (1 + LS_RATE_SNAP) else rate
        return min(up, getattr(self.feed, "cap", None) or up)   # the seconds before the hook's word were a faster screen's

    def _need(self, link, margin=True, rate=None):
        """A console's ask in runs at the host's step rate (or `rate`), with the margin or bare (a link with no time:
        its own count, in runs at its own rate)."""
        if link.get("ask") is None:
            return link["need"] - (0 if margin else ls_margin(self.feed.fps if self.feed is not None else 0.0))
        return int(math.ceil((link["ask"] + LS_MARGIN_S * margin) * (rate or self._step_rate()) - 1e-9))

    def _hold_time(self, cap, consoles, links):
        """Host: the delay is held as a time. When the step rate changes (a 60/s menu to a 30/s event) it becomes that
        time in runs at the new rate, at one frame on every console; the asks and LEAD move the time between. Onto a
        faster screen it is no more than the consoles' asks there (a raise before the rate was seen counted slow runs)."""
        r = self.relay
        rate, have = self._step_rate(), r.delay_now()
        rate0, runs0, secs = getattr(self, "delay_time", None) or (rate, have, have / rate)
        lent = getattr(self, "lent", None)      # lab_seats' HostModel has none
        if lent and rate == rate0:
            return                      # the runs lent are no part of the time held
        if have != runs0 and not lent:
            secs = have / rate0
        if rate != rate0:
            ask = max(self._need(links[s]) for s in consoles) if all(links[s].get("ask") is not None
                                                                     for s in consoles) else None
            want = ls_hold_runs(secs, rate, rate0, ask, cap)
            if lent:
                want, self.lent = max(want, have) if rate >= lent[0] else want, None
                self.host_pace.wrong = False
            log.info("lockstep %08X: %.0f runs/s -> %.0f: input delay %d -> %d frames at frame %d (%.0f ms)", self.sid,
                     rate0, rate, have, want, r.next, want * 1000.0 / rate)
            if want != have:
                r.add_delay(want - have)
                if want < have:
                    r.changed = r.next
            self.need_hist.clear()
            self.lowered = None
            self.trial = self.L.clock() + LS_LOWER_S
            if self.fixed is not None:
                self.fixed = want
            if want != int(math.ceil(secs * rate - 1e-9)):
                secs = want / rate
            have = want
        self.delay_time = (rate, have, secs)

    def _lend(self, now, cap, consoles, links):
        """Host: a faster screen may be up (RunPace): the delay is what its time will be there before the rate has
        followed, two seconds on; back if it does not follow. In the bundles, as every change."""
        r = self.relay
        rate, held, secs = self.delay_time
        fast, have = self.host_pace.fast(now, rate, self.feed.cap), r.delay_now()
        known = all(links[s].get("ask") is not None for s in consoles)
        if not self.lent and self.host_pace.wrong and self.host_pace.paused(now):
            return                      # its loads bring no faster screen: only runs that are faster count
        if fast > rate and not self.lent and not r.lower:
            want = ls_hold_runs(secs, fast, rate, max(self._need(links[s], True, fast) for s in consoles) if known
                                else None, cap)
            if want > have:
                self.lent, self.lowered = (fast, {s: links[s]["waits"] for s in consoles}), None
                r.add_delay(want - have)
                log.info("lockstep %08X: maybe %.0f runs/s, not %.0f: input delay %d -> %d frames at frame %d", self.sid,
                         fast, rate, have, want, r.next)
        elif fast <= rate and self.lent:
            want = held                 # a console that waited meanwhile gets its ask, counted at this rate
            if known and any(links[s]["waits"] != self.lent[1].get(s) for s in consoles):
                want = max(held, min(cap, max(self._need(links[s]) for s in consoles)))
            self.lent, r.changed, self.host_pace.wrong = None, r.next, True
            r.add_delay(min(want, have) - have)
            log.info("lockstep %08X: still %.0f runs/s: input delay %d -> %d frames from frame %d", self.sid, rate, have,
                     min(want, have), r.next)

    def _adapt_delay(self, rate_only=False):
        """Host: the input delay every console needs. Raised to the largest new ask (a console waited: its round trip
        in frames and a margin), within what every console's hook holds; put back after a lowering that a console
        then waited on; lowered when every console's hook held more bundles than it needed for LS_LOWER_S of runs.
        Every change is made in the bundles, so every console makes it at the same frame."""
        r = self.relay
        if r.replay is not None:
            return                      # the recording carries the delay it played with
        if self.game_fixed is not None:
            return self._hold_game_delay()
        now = self.L.clock()
        mode = self.delay_mode()
        if mode != self.dmode:
            log.info("lockstep %08X: input delay mode %s -> %s at frame %d", self.sid, DELAY_MODES[self.dmode],
                     DELAY_MODES[mode], r.next)
            self.dmode, self.lent = mode, None
            if mode != DM_FIXED:
                self.fixed = None
        r.breaks = LS_BREAK_RUNS if mode == DM_BREAKS else 0
        live = getattr(self, "live", None)      # lab_seats' HostModel runs this on its own state
        if live and mode == DM_FIXED and live.get("n") is not None:
            self.delay_time = None      # the frames the host typed, at any step rate
            return self._hold_live(live["n"])
        if mode == DM_FIXED and self.fixed is None and self.t_first is not None and \
                now - self.t_first >= LS_FIX_MAX_S and not rate_only:
            self._fix(now)
        consoles, links = self._console_links()
        if consoles is None:
            return
        cap = min(links[s]["queue"] for s in consoles) - 2
        self._hold_time(cap, consoles, links)
        if rate_only:
            return
        if self.fixed is not None:
            for s in consoles:
                self.asked[s] = links[s]["waits"]   # a wait while frozen asks for nothing, now or later
            return
        if mode == DM_ADAPTIVE and getattr(self, "host_pace", None) is not None:
            self._lend(now, cap, consoles, links)
        void = getattr(self, "loc_void", 0)     # lab_seats' HostModel has no stretches
        for s in consoles:
            if links[s]["waits"] is not None and links[s]["wait_run"] < void:
                self.asked[s] = links[s]["waits"]
        fresh = [s for s in consoles if links[s]["waits"] is None or links[s]["waits"] != self.asked.get(s)]
        for s in fresh:
            self.asked[s] = links[s]["waits"]
        have = r.delay_now()
        # a console faster than the session (stalls past LS_PACE_STALLS beside one that stalls no more than that, which
        # sets the pace) does not move the delay; when no console is that steady (the line is late for all), every
        # one counts. A faster console's stalls are its clock's and its pads come in early; when the host waits on a
        # console's pad (the last one in) on LS_PACE_LAST of the runs it stalls on or more, its stalls are its own
        # line's (a delay under its loop), whatever their share, and its waits, ask and LEAD must move the delay (#20:
        # a 106 ms line stalled past 2% at 7 frames, was counted faster, and the delay stayed at its ask less the
        # margin). Its own stalls are the measure: a fixed share of runs would sit between LS_PACE_STALLS and a line
        # that stalls, and is last in, on 3% of them (#34). One counted faster stays so up to LS_PACE_LAST_KEEP of its
        # stalls, so its loop's tail does not flip it to setting the pace (+ the margin) and back
        rate = self._step_rate()
        lower_runs = ls_runs(LS_LOWER_S, rate)
        share = {s: self._stall_share(s, r.next, lower_runs) for s in consoles}
        last = {s: self._last_share(s, r.next, lower_runs) for s in consoles}
        pace = [s for s in consoles if share[s] is not None and share[s] <= LS_PACE_STALLS]
        was = [s for s in consoles if self.paced is not None and s not in self.paced]
        fast = [s for s in consoles if pace and share[s] is not None and share[s] > LS_PACE_STALLS and
                (last[s] is None or last[s] < (LS_PACE_LAST_KEEP if s in was else LS_PACE_LAST) * share[s])]
        judged = [s for s in consoles if s not in fast]
        if judged != self.paced:
            self.paced = judged
            if fast and pace:
                log.info("lockstep %08X: the pace is set by %s; %s stalled on %s of the last %d runs (faster than the "
                         "session): its waits and LEAD do not move the delay", self.sid,
                         ", ".join(self._src_name(s) for s in pace), ", ".join(self._src_name(s) for s in fast),
                         ", ".join("%.0f%%" % (100 * share[s]) for s in fast), lower_runs)
        # a faster console's waits are mostly the rate's; its round trip still delays its pads, so it asks for that
        # without the margin (its need less LS_DELAY_MARGIN). Every console's whole ask (its loop's LS_LOOP_Q x
        # frames/s + the margin) is its floor, a faster one's too (it may only be ahead of one that lost time): LEAD's
        # fewest held over a quiet window never takes the delay below the loop the console measured, until LS_FLOOR_S
        # after the wait that measured it (a slow spell's ask lapses, and LEAD brings the delay down)
        quick = [s for s in fresh if s not in judged]
        fresh = [s for s in fresh if s in judged]
        floor_runs = ls_runs(LS_FLOOR_S, rate)
        for s in consoles:              # each console's highest ask over the last window: the floor does not
            h = self.need_hist.setdefault(s, collections.deque())     # follow a round trip that wobbles by one
            if links[s]["need"] and r.next - links[s]["wait_run"] < floor_runs and \
                    links[s]["wait_run"] >= void:
                a = self._need(links[s], True, rate)
                while h and h[-1][1] <= a:      # only what may still be the highest once this one goes
                    h.pop()
                h.append((r.next, a))
            while h and h[0][0] < r.next - lower_runs:
                h.popleft()
        floor = max([LS_DELAY_MIN] + [self.need_hist[s][0][1] for s in consoles if self.need_hist[s]])
        # a wait that spans a load asks for nothing (LsFeed._waited); no session-rate gate here, it would block a
        # needed raise
        asking = fresh
        # a wait in a second that read faster than the rate held: a faster screen has likely begun, and waits for no
        # second second
        want = 0
        if asking or quick:
            up = self._up_rate(rate)
            want = min(max([self._need(links[s], True, up) for s in asking] + [self._need(links[s], False, up) for s in quick]),
                       cap)
        asks = lambda: ", ".join("%s %d" % (self._src_name(s), self._need(links[s])) for s in consoles)
        if self.lowered and r.next - self.lowered[0] >= lower_runs and not any(
                links[s]["waits"] is not None and links[s]["wait_run"] >= self.lowered[0] for s in fresh):
            self.lowered = None         # a whole window with no wait after it: the lowering held (a later wait asks
            self.backoff = LS_LOWER_BACKOFF_S[0]    # for its own need, not this lowering back)
        if self.lowered and any(links[s]["waits"] is not None and links[s]["wait_run"] >= self.lowered[0]
                                for s in fresh):
            want = max(want, min(have + self.lowered[1], cap))
            self.lower_after, self.backoff = now + self.backoff, min(self.backoff * 2, LS_LOWER_BACKOFF_S[1])
            self.lowered = None
        # a line that loses frames waits past its round trip and margin: a console that waits on its own line (its pad
        # was the last in) while the delay is on trial gets a margin more
        if want <= have and now < self.trial and any(
                links[s].get("ask") is not None and links[s]["wait_run"] >= r.changed and
                not r.lead_of(links[s]["wait_run"], s) for s in fresh):
            want = min(have + ls_margin(rate), cap)
        if want > have:
            self.trial = now + LS_LOWER_S
            r.add_delay(want - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (asks: %s)", self.sid, have, want, r.next,
                     asks())
            return
        if r.repeat or r.lower or now < self.lower_after or getattr(self, "lent", None):
            return
        held = [links[s]["held"] for s in judged]
        if any(h is None for h in held) or any(links[s]["held_from"] < r.changed + LS_QUEUE2 for s in judged):
            return
        k = min(min(held) - 1 - LS_LOWER_SPARE, have - floor)
        if k <= 0 and mode == DM_FIXED and now - self.t_first >= LS_FIX_MIN_S:
            self._fix(now)              # a whole window since the last change left nothing to take
        elif k > 0:
            if self.lowered:            # the last lowering was never put back
                self.backoff = LS_LOWER_BACKOFF_S[0]
            r.add_delay(-k)
            self.lowered = (r.next, k)
            r.changed = r.next
            log.info("lockstep %08X: input delay %d -> %d frames from frame %d (fewest bundles held over %d runs: %s)",
                     self.sid, have, have - k, r.next, lower_runs,
                     ", ".join("%s %s" % (self._src_name(s), links[s]["held"]) for s in judged))

    def _hold_live(self, n):
        """Host: fixed N set while playing: the delay goes to it at the next frame bundled (within the hooks' queue)."""
        r = self.relay
        consoles, links = self._console_links()
        if consoles is not None:
            n = min(n, min(links[s]["queue"] for s in consoles) - 2)
        have = r.delay_now()
        if have != n:
            r.add_delay(n - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (fixed %d, set while playing)", self.sid,
                     have, n, r.next, n)

    def method_refused(self, mode, n=None):
        """Why method() would refuse, or None."""
        if not self.host or self.sid is None or self.relay is None:
            return "Not the lockstep host of a game."
        if self.edge is not None:
            return "Per player decides on every helper from the game's start: pick another method for the next game."
        if self.game_fixed is not None:
            return "This game keeps its own delay."
        if mode not in (DM_ADAPTIVE, DM_FIXED) or (mode == DM_FIXED) != (n is not None):
            return "Adaptive, or Fixed with a delay."
        return None

    def method(self, mode, n=None):
        """Host, while a host-bundled game plays: Adaptive or Fixed n from the next frame bundled (every console changes
        at the same frame, through the bundles). None, or why not."""
        err = self.method_refused(mode, n)
        if err:
            return err
        self.live = dict(mode=mode, n=n)
        self.fixed = None
        r = self.relay
        sw = dict(t=round(self.L.clock() - (self.t_first or self.t0), 2), frame=r.next, mode=DELAY_MODES[mode], n=n,
                  delay=r.delay_now(), when=time.strftime("%Y-%m-%d %H:%M:%S"))
        self.switches.append(sw)
        log.info("lockstep %08X: method %s%s from frame %d (%.2f s in, delay %d, at %s)", self.sid, DELAY_MODES[mode],
                 "" if n is None else " %d" % n, r.next, sw["t"], sw["delay"], sw["when"])
        return None

    def method_view(self):
        """Host: the method in play, each seat's delay and the switches, for the page."""
        e = self.edge
        seats = [EDGE_DROP if s is None else e.delay_at(e.horizon, s) for s in e.ports_at()] if e is not None else \
            [self.relay.delay_now()] * self.seats if self.relay is not None else []
        lv = self.live or {}
        return dict(mode="edge" if e is not None else DELAY_MODES[self.delay_mode()], n=lv.get("n", self.fixed),
                    game_fixed=self.game_fixed, switches=self.switches[-10:],
                    seat_delays=[None if d == EDGE_DROP else d for d in seats])

    def _console_links(self):
        """(consoles a port plays, source -> its link), or (None, links) while one of them has not reported."""
        r, f = self.relay, self.feed
        links = dict(self.links_of)
        if f and self.src is not None:
            links[self.src] = f.link()
        # only consoles a port plays: a watcher never delays or affects the players (its asks, waits, LEAD and hook
        # queue move nothing; if it cannot keep up it waits on its own)
        played = set(r._played())
        consoles = [s for s in r.consoles if isinstance(s, int) and s not in r.dead and s in played]
        if not consoles or any(s not in links for s in consoles):
            return None, links
        return consoles, links

    def _hold_game_delay(self):
        """Host: the game's own delay from frame 0, whatever the room's mode. Only a hook queue too short for it lowers
        it, once: when every played console says its queue, or LS_FIX_MIN_S in (an A5 hook never says)."""
        r = self.relay
        consoles, links = self._console_links()
        if not self.game_capped and consoles is not None and (
                all(links[s]["queue"] >= LS_QUEUE2 for s in consoles) or
                self.t_first is not None and self.L.clock() - self.t_first >= LS_FIX_MIN_S):
            self.game_capped = True
            cap = min(links[s]["queue"] for s in consoles) - 2
            if self.game_fixed > cap:
                log.warning("lockstep %08X: the game's input delay %d is past what a hook's queue holds (%s): "
                            "%d from frame %d", self.sid, self.game_fixed, ", ".join(
                                "%s %d" % (self._src_name(s), links[s]["queue"]) for s in consoles), cap, r.next)
                self.game_fixed = cap
        have = r.delay_now()
        if have != self.game_fixed:
            r.add_delay(self.game_fixed - have)
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (the game's own)", self.sid, have,
                     self.game_fixed, r.next)

    def _fix(self, now):
        self.fixed = self.relay.delay_now()
        log.info("lockstep %08X: input delay fixed at %d frames from frame %d (measured %.1f s)", self.sid, self.fixed,
                 self.relay.next, now - self.t_first)

    def _report_health(self, now):
        """Host: each seat's lateness and holds over the last window, and its Saturn's own counts, to every seat."""
        r = self.relay
        self.next_health = now + LS_HEALTH_S
        t0, f0 = self.health_mark or (self.t0, 0)
        fps = (r.next - f0) / max(now - t0, 1e-6)
        self.health_mark = (now, r.next)
        rows = []
        for s, (late, held) in enumerate(r.window()):
            st = self.stats.get(r.ports[s])
            rows.append(dict(late=late, held=held, gone=self.seat_gone(s),
                             stalls=st["stalls"] if st else None, drops=st["drops"] if st else None,
                             rx_bad=st["rx_bad"] if st else None))
        delay = r.delay + r.shift      # in play now: a change waiting for a break is not yet
        self.health = dict(t=now, frame=r.next, fps=fps, rows=rows, delay=delay)
        u = lambda v: LS_UNKNOWN if v is None else min(int(round(v)), LS_UNKNOWN - 1)
        body = struct.pack(">IIHBB", self.sid, r.next, u(fps * 10), min(delay, 255), len(rows)) + b"".join(
            struct.pack(">HHHHHB", u(x["late"]), u(x["held"]), u(x["stalls"]), u(x["drops"]), u(x["rx_bad"]),
                        int(x["gone"])) for x in rows)
        for hid in self.recv:
            p = self.L.peers.get(hid)
            if p and p.sess:
                self.L._send(D_LS_HEALTH, body, p)
        self._send_map()

    def _on_health(self, p, body):
        if self.host or p.hid != self.host_hid or len(body) < 12:
            return
        sid, frame, fps10, delay, n = struct.unpack(">IIHBB", body[:12])
        if sid != self.sid or len(body) < 12 + 11 * n:
            return
        k = lambda v: None if v == LS_UNKNOWN else v
        rows = []
        for i in range(n):
            late, held, stalls, drops, rx_bad, fl = struct.unpack(">HHHHHB", body[12 + 11 * i:23 + 11 * i])
            rows.append(dict(late=k(late), held=k(held), gone=bool(fl & 1), stalls=k(stalls), drops=k(drops),
                             rx_bad=k(rx_bad)))
        now = self.L.clock()
        self.health = dict(t=now, frame=frame, fps=None if fps10 == LS_UNKNOWN else fps10 / 10.0, rows=rows, delay=delay)
        # every console in the game gets bundles 20 times a second: reports without them come to one that was given up on
        self.unfed_t = now if self.unfed_t is None else self.unfed_t
        if frame and self.active and not self.solo and self.stop is None and self.feed.run >= 0 and \
                now - self.unfed_t >= LS_LOST_S:
            self._cut_home(now, "the host reports frame %d and sends us no bundles" % frame)

    # -- live seating: which console's pad each port plays --

    def port_wait(self, hid):
        """Host: why this helper's console can be given no port now (every console would stand still until it is there):
        "still starting" or "too far behind", or None."""
        r = self.relay
        s = self.srcs.index(hid) if hid is not None and hid in self.srcs else None
        if s is None or s in r.ports or s in r.dead:
            return None
        if s == self.src:
            run = self.feed.run
        elif self.edge is None:
            run = self.runs.get(s, -1)
        elif self.check_next.get(s):
            run = 4 * self.check_next[s] - 4        # Per player: a run comes only with its checks,
        elif self.L.clock() - self.in_t.get(s, 1e18) >= 1.0:
            return None                             # or its helper stops saying that it has none yet
        else:
            run = -1
        if run < 0:
            return "still starting"
        return "too far behind" if r.frame_now() - run > LS_BEHIND_S * self._step_rate() else None

    def seat_ports(self, hids):
        """Host: the ports play these helpers' pads from the next frame bundled (None, or a helper not in the session:
        an idle pad; a port unplugged at the start stays so). Returns that frame, or None when nothing changes."""
        r = self.relay
        if r is None:
            return None
        if self.edge is not None and self.edge.cap is not None:
            log.info("lockstep %08X: Per player: the ports stay as they are (the game is stopping)", self.sid)
            return None
        self._flush()
        if self.sid is None:
            return None
        f = r.remap([self.srcs.index(h) if h is not None and h in self.srcs else None for h in hids])
        if f is None:
            return None
        if self.edge is not None:       # edge: the schedule carries the ports, and names the frame every console takes
            delays = self._edge_join_delays(r.ports)
            f = self.edge.remap(r.ports, delays)
            if f is None:
                return None
            r.map_from = f
            for s, d in sorted(delays.items()):
                log.info("lockstep %08X: Per player: %s, watching until now, decides its pads from frame %d at delay "
                         "%d", self.sid, self._src_name(s), f, d)
        log.info("lockstep %08X: ports from frame %d: %s", self.sid, f, ", ".join(
            "P%d %s" % (p + 1, "-" if s is None else self._src_name(s)) for p, s in enumerate(r.ports) if p not in r.absent))
        if self.edge is not None:
            self._edge_tick(self.L.clock())
            return f
        for _ in range(3):
            self._send_map()
        self._emit()
        return f

    def _send_map(self):
        r = self.relay
        body = struct.pack(">IIB", self.sid, r.map_from, r.seats) + bytes(0xFF if s is None else s for s in r.ports)
        for hid in self.recv:
            p = self.L.peers.get(hid)
            if p and p.sess:
                self.L._send(D_LS_MAP, body, p)

    def _on_map(self, p, body):
        if self.host or p.hid != self.host_hid or len(body) < 9 or self.edge is not None:
            return
        sid, frame, n = struct.unpack(">IIB", body[:9])
        if sid != self.sid or n != self.seats or len(body) < 9 + n:
            return
        ports = [None if s == 0xFF else s for s in body[9:9 + n]]
        if ports != self.ports:
            log.info("lockstep %08X: the host's ports from frame %d: %s", self.sid, frame,
                     " ".join("-" if s is None else str(s) for s in ports))
            self.ports = ports

    def _on_seat(self, p, body):
        """The room's host (not in the game, or not its lockstep host) asks us to seat these helpers."""
        if not self.host or len(body) < 5:
            return
        sid, n = struct.unpack(">IB", body[:5])
        r = self.L.rooms.room()
        if sid != self.sid or len(body) < 5 + 8 * n or r is None or r.host != p.hid or not r.start or \
                r.start["sid"] != sid:
            return
        hids, _ = _hids(body, 5, n)
        self._seat_asked([None if h == NO_HID else h for h in hids])

    def _seat_asked(self, hids):
        """Host: the ports the room's host asked for, once each console it seats is ready (its own page shows the seats
        already)."""
        wait = [(h, why) for h, why in ((h, self.port_wait(h)) for h in hids) if why]
        if not wait:
            self.seat_due = None
            self.seat_ports(hids)
        elif self.seat_due != hids:
            self.seat_due = hids
            log.info("lockstep %08X: the ports wait: %s", self.sid, ", ".join(
                "%s is %s" % (self._src_name(self.srcs.index(h)), why) for h, why in wait))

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
            self.game_fixed = fixed
            log.info("lockstep %08X: this game plays at input delay %d from its first frame, whatever the room's "
                     "mode", self.sid, fixed)
        self._edge_start(c["delay"])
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
            self.game_fixed = cfg["delay"]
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
        self._leaver_tick(now)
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
        self.on_release()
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
            if self.seat_due is not None:
                self._seat_asked(self.seat_due)
                if self.sid is None:
                    return
            if self.edge is not None:
                self._edge_tick(now)
                if self.sid is None:
                    return
                self._window_report(now)
                self._empty_check(now)
                if self.sid is None:
                    return
                if self.stop is not None:
                    self._stop_tick(now)
                    if self.sid is None:
                        return
                if self._saturn_quiet(now):
                    self._host_quiet_end(now)
                return
            if now >= self.next_send:
                self.next_send = now + LS_RESEND_S
                for hid in self.recv:
                    self._send_bundles(hid, self.have.get(hid, 0))
                self._local_tell(resend=True)
            for src in self.relay.check_lost(self.src):
                self.seat_left(src, "its helper silent %.0f s" % LS_LOST_S)
            for hid, src in self.recv.items():
                if src not in self.relay.dead and src not in self.relay.ports and hid in self.have and \
                        self.relay.next - self.have[hid] > LS_FAR:
                    self._watch_far(src, now, "lacks bundle %d, which is no longer held" % self.have[hid])
            spared = set(self.relay.spared)
            for src in self.relay.check_no_show(self.src):
                self._no_show(src)
            self._still_booting(spared, now)
            # in a stretch no console's waits or LEAD measure its line; a change of step rate is still made at once,
            # for the frames after it
            self._adapt_delay(rate_only=self.relay.loc is not None)
            self._emit()
            if self.sid is None:
                return
            if now >= self.next_health:
                self._report_health(now)
            self._empty_check(now)
            if self.sid is None:
                return
            if self.stop is not None:
                self._stop_tick(now)
                if self.sid is None:
                    return
            if self._saturn_quiet(now):
                self._host_quiet_end(now)
                return
        else:
            if self.edge is not None:
                self._edge_tick(now)
                self._window_report(now)
                if self._saturn_quiet(now):
                    self._seat_quiet_end(now)
                    return
                if self.sid is None:        # _edge_tick's send found our Saturn's line dead, or what was just read ended it
                    return
                if (self.stop is not None or self.feed.run < 0) and now >= self.next_send:
                    self._send_in()     # our Saturn's run, which the host's stop waits on, or its life before its first
                host = self.L.peers.get(self.host_hid)
                if self.active and (host is None or host.state != "linked"):
                    # edge has no solo play: our console leaves for the room (its hook resets it), never left waiting
                    log.info("lockstep %08X: the host's helper is lost; our Saturn leaves the game", self.sid)
                    self.stop = dict(frame=None, game=LOBBY_PICK, t=now, own=True)
                    self.end("the host's helper is lost")
                elif self.active and self.stop is None and self.feed.run >= 0 and self.edge.gone(self.edge.seat):
                    self._cut_home(now, "the host dropped us from frame %d on, and our Saturn has frames up to %d" % (
                        self.edge.dropped_at(self.edge.seat), self.edge.next_rel - 1))
                elif self.active and self.edge.cut_off(now):
                    self._cut_home(now, "we were silent too long and the others play on without us")
                return
            if not self.solo and self._saturn_quiet(now):
                self._seat_quiet_end(now)
                return
            if not self.solo and now >= self.next_send:
                self._send_in()
                if self.loc_need is not None:
                    self._send_act()
            host = self.L.peers.get(self.host_hid)
            if self.active and not self.solo and (host is None or host.state != "linked"):
                self._go_solo("the host's helper is lost")
        if self.active and self.feed.v2:
            self.pump()                 # an A6 hook's budget refills by time
        self._window_report(now)

    def _cut_home(self, now, what):
        """A seat or a watcher the host has given up on, while we still hear it: its game is no longer the others'. Our
        Saturn goes back to the room, and its player is told why."""
        log.info("lockstep %08X: %s: our Saturn leaves the game", self.sid, what)
        self.L.rooms._tell("Your link to the other players broke: you are back in the room", "Your link broke: back in the room")
        self.stop = dict(frame=None, game=LOBBY_PICK, t=now, own=True)
        self.end("the host gave us up")

    def _window_report(self, now):
        """Every LS_REPORT_S: frames/s, the Saturn link's bytes and the summary (its stalls), host and seats, edge or
        not (edge's frame: our console's run, its relay is not fed)."""
        if self.active and now >= self.next_report:
            self.next_report = now + LS_REPORT_S
            self._checks_watch()
            f, (t, up, down, fr) = self.feed, self.mark
            frame = f.run if self.edge is not None else self.relay.next if self.relay else self.host_next
            dt = max(now - t, 1e-6)
            log.info("lockstep %08X: %.0f frames/s, Saturn link %.0f B/s up %.0f B/s down; %s", self.sid,
                     (frame - fr) / dt, (f.up_bytes - up) / dt, (f.down_bytes - down) / dt, self.summary())
            self.mark = (now, f.up_bytes, f.down_bytes, frame)

    def _host_quiet_end(self, now):
        f = self.feed
        log.info("lockstep %08X: our Saturn silent %.1f s at run %d (reset?); the game ends for every seat",
                 self.sid, now - f.last_rx, f.run)      # the host's console is gone: the seats go back to the room
        self.stop = dict(frame=None, game=LOBBY_PICK, t=now, done=None, sent=0.0, gone=f.leave_hook)
        self.end("our Saturn went quiet", over=False)   # gone: it pressed A+B+C+Start, so no RESET (_leave_for)
        self._quiet_away()

    def _seat_quiet_end(self, now):
        f = self.feed
        log.info("lockstep %08X: our Saturn silent %.1f s at run %d (reset?); we leave the game", self.sid,
                 now - f.last_rx, f.run)
        if f.leave_hook:                # it pressed A+B+C+Start: watched as a console that has gone (_leave_for)
            self.stop = dict(self.stop or dict(frame=None, game=LOBBY_PICK, t=now, own=True), gone=True)
        self.end("our Saturn went quiet", over=False)
        self._quiet_away()

    def _quiet_away(self):
        self.L.set_local(where=W_AWAY, partner=NO_HID)
        if self.leaver is None:         # a leaver's line: a hang-up resets a waiting hook, so the Server ends it by
            self.L.line.drop("our Saturn was reset: its line is free for its next call")    # itself, its hold over

    def _seat_no(self):
        s = self.seat
        return s + 1 if s is not None else "-"

    def _stuck_said(self, f):
        """Our Saturn's freeze reports, logged; the silence log says that one came."""
        for run, pc, sr, pr, word in f.stuck.seen:
            self.stuck = (self.L.clock(), run)
            log.info("lockstep %08X: our Saturn (seat %s) reports its main loop stuck: run %d, PC %08X, SR %08X, "
                     "PR %08X, word %08X", self.sid, self._seat_no(), run, pc, sr, pr, word)
        f.stuck.seen = []

    def _stuck_text(self, now):
        t = getattr(self, "stuck", None)
        if t is None or getattr(self, "silent", None) is None or t[0] < self.silent[0]:
            return "no freeze report"
        return "a freeze report for run %d %.0f s ago" % (t[1], now - t[0])

    def _silence_watch(self, now):
        """Our Saturn silent mid-game (it played a run): one line at LS_SILENT_LOG_S with what it last sent (a step, or
        a wait's STALL and the run it waits for: a hook in a wait sends one every ~0.5 s), the bundles we sent it since
        (still going out: the line down is alive), the line's errors and the other seats; a short line every
        LS_SILENT_EVERY_S; and a line when it sends again. A hang, a wait and a lost line read apart there.
        It only logs: nobody is given up on here. Off with --silence-log off."""
        f = self.feed
        if not self.L.silence_log or not self.active or f is None or f.run < 0:
            return
        quiet = now - f.last_rx
        if getattr(self, "silent", None) is not None and quiet < LS_SILENT_LOG_S:
            log.info("lockstep %08X: our Saturn (seat %s) is back after %.1f s silent: run %d, %s", self.sid,
                     self._seat_no(), now - self.silent[0] - quiet, f.run, self._last_packet())
            self.silent = None
            return
        if quiet < LS_SILENT_LOG_S:
            return
        if getattr(self, "silent", None) is None:
            self.silent = [f.last_rx, f.down_bytes, now + LS_SILENT_EVERY_S]
            sent = max(f.sent_at.values()) if f.sent_at else None
            log.info("lockstep %08X: our Saturn (seat %s) silent %.1f s; last packet: run %d, %s; bundles to it: next %d, "
                     "the last sent %s; %d B sent it since its last packet; %d bad packets, %d naks, its rx errors %d, "
                     "keepalive %s; %s", self.sid, self._seat_no(), quiet, f.run, self._last_packet(), f.sent,
                     "%.1f s ago" % (now - sent) if sent is not None else "never", f.down_bytes - f.down_rx,
                     f.parser.bad, f.naks, f.aux["rx_bad"],
                     "yes" if f.keepalive else "no", self._others_text(now))
        elif now >= self.silent[2]:
            self.silent[2] = now + LS_SILENT_EVERY_S
            log.info("lockstep %08X: our Saturn (seat %s) still silent %.0f s at run %d; last packet: %s; %s; %d B "
                     "sent it since", self.sid, self._seat_no(), quiet, f.run, self._last_packet(),
                     self._stuck_text(now), f.down_bytes - self.silent[1])

    def _last_packet(self):
        f = self.feed
        return "a wait's STALL for run %d" % f.waiting if f.stalled and f.waiting is not None else "a step"

    def _others_text(self, now):
        r = self.relay
        if r is not None and isinstance(r.heard, list):
            return "the other seats: " + (", ".join(
                "%s heard %.1f s ago, console %.1f s ago%s" % (self._src_name(s), now - r.heard[s], now - r.alive[s],
                                                              " (given up)" if s in r.dead else "")
                for s in range(r.nsrc) if s != self.src) or "none")
        host = self.L.peers.get(self.host_hid)
        return "the host's helper %s, its frame %d" % (host.state if host else "gone", self.host_next)

    def _saturn_quiet(self, now):
        """Our Saturn (its hook keeps alive) silent LS_QUIET_S, or LS_QUIET_WAIT_S while it waits for a bundle; what came
        while this process was held up is read first, since it is no silence."""
        f = self.feed
        try:
            self._silence_watch(now)
        except Exception as e:          # a log line never costs anybody the game
            self.L.silence_log = False
            log.warning("lockstep %08X: the silence log failed and is off until the helper restarts: %r", self.sid, e)
        quiet = lambda: self.active and f.keepalive and now - f.last_rx >= (LS_QUIET_WAIT_S if f.stalled else LS_QUIET_S)
        if quiet():
            self.L.line.drain()
            if self.edge is not None and not quiet():
                self._edge_tick(self.L.clock())     # tick()'s own is behind us: what was just read must not wait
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
        if not self.solo and (e is None or (not self.host and (self.stop is not None or f.run < 0))):
            again.append(self.next_send)
        # what is long overdue is not being sent at all (no link, a save still on its way)
        due += [max(0.001, t - now) for t in again if t - now > -LS_RESEND_S]
        return min(due)


# -- rooms: a host, a game picked in the room, and seats; the host's helper holds the room (notes/design.md) --

