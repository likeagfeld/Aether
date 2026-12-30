class Links:
    """Peer links on one UDP socket; driven by the Server's loop (tick + on_readable)."""

    silence_log = True                  # --silence-log: a Saturn silent mid-game is logged (Lockstep._silence_watch)
    active_player = True                # --active-player: this helper's as the lockstep host (Lockstep._local_want)
    debug_remote = False                # --debug-remote: ctl may hold our Saturn's pad in a lockstep game

    def __init__(self, port=DEFAULT_UDP_PORT, host="0.0.0.0", room=DEFAULT_ROOM, matchmaker=None,
                 stun=DEFAULT_STUN, clock=time.monotonic, broadcast_ports=(DEFAULT_UDP_PORT,), state_file=None,
                 wall=time.time, lobby=False, udp=None, mm_sync=False):
        self.clock = clock
        self.wall = wall
        if udp is None:
            udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            udp.bind((host, port))
            udp.setblocking(False)
        self.udp = udp
        self.port = self.udp.getsockname()[1]
        self.state_file = state_file
        self.recent = {}                # helper id -> {"addr", "name", "seen" (wall clock), "token", "played"}
        self.was_in_room = None         # when the state file last said we were in a room (wall clock)
        self.house = "auto"             # HOUSE_MODES: "Saturns in this house link over"
        self.house_ip = None            # the public IP the state file had: "home" needs it before STUN answers
        # Automatic: hid -> [since, addr, body, tried]: the public address of a helper on our LAN has its turn first;
        # its last HELLO from the home network is held meanwhile; tried: we do say HELLO to that public address
        # (False: not looked at yet, None: there is none to try)
        self.house_try = {}
        self.house_dead = None          # (our public IP, wall time): it did not answer from inside; in the state file
        self.house_stun = None          # when STUN was asked for a relink: once (no internet, no answer)
        self.house_forced = False       # --lan-addr was given: Automatic, whatever house says
        self.hid = self._load_state()
        self.dh_x = int.from_bytes(os.urandom(32), "big")
        self.dh_pub = pow(2, self.dh_x, DH_P).to_bytes(DH_LEN, "big")
        self.hs = {}                    # helper id -> Handshake
        self.firsts = {}                # ... -> its last first-contact one, though an introduction's may have replaced it
        self.vouched = []
        self.refused = {}               # (why, IP) -> held until (_log_once), least recently logged first
        self.refused_lines = [0.0, 0, 0]    # this window's end, refused-HELLO lines in it, and those not logged
        self.strikes = {}               # IP -> [strikes, first strike, ignored until]: addresses with no link
        self.dh_starts = collections.deque()    # (when, IP): first-contact key agreements in DH_WINDOW_S
        self.lan_starts = collections.deque()   # (when, IP): LAN-lobby candidates made in LAN_CAND_WINDOW_S
        self.dgram_error_log = 0.0      # when the next datagram error may be logged with its traceback
        self.room = room
        self.matchmaker = matchmaker        # an object, or a callable returning one (lazy import)
        self.stun_host = stun
        self.broadcast_ports = broadcast_ports
        self.peers = {}
        self.cands = []
        self.next_idx = 1
        self.local = {"name": "", "game": 0, "title": "", "where": W_AWAY, "partner": NO_HID, "pick": 0}
        self.ready_for = None           # the one peer (helper id) our Saturn chose to start with
        self.epoch = 0
        self.go_sent = None             # (key, nonce, next send) while both sides look ready
        self.patch = None               # Patch, pending or active
        self.done = collections.OrderedDict()
        self.deliver = lambda data: False
        self.hangup = lambda: None      # drop our Saturn's call: its game sees carrier loss and redials
        self.next_save = clock() + SAVE_S
        self.unsaved = False            # the state file waits for the end of a game (_save_later)
        self.started = clock()
        self.relink_next = {}
        self.info_seq = 0
        self.flags = 0
        self.find = None
        self.gen = 0
        self.ext = None
        self.events = queue.Queue()
        self.wake_r, self.wake_w = socket.socketpair()
        self.wake_r.setblocking(False)
        self.wake_w.setblocking(False)
        self.stun_wait = {}
        self.notes = Notes(self)
        self.stats = dict(tx=0, rx=0, info_tx=0, info_rx=0, hello_tx=0, bye_tx=0, ignored=0, go_tx=0, data_tx=0,
                          data_rx=0, relinks=0, refused=0, bad_tag=0, replayed=0, intro_tx=0, intro_rx=0, mm=0,
                          struck=0, blocked=0, dh_capped=0, lan_capped=0, dgram_errors=0)
        # the lobby
        self.lobby_on = lobby
        self.online = True              # the player's ONLINE choice
        self.in_lobby = False
        self.present = False            # our Saturn is on the helper call: in the switchboard or a relayed game
        self.ever_present = False
        self.absent_since = clock()
        self.last_touch = clock()
        self.touch_counts = True        # False for a Saturn that cannot say it was touched (idle never applies)
        self.idle_left = self.gone_left = False
        self.loading = False            # we sent a load_core; the next HELLO ends it
        self.returning = False          # our Saturn left its game for the room: held as loading, shown returning
        self.xcaps = X_PADW4 | X_VIA    # INFO's capability bits we always announce
        self.version = VERSION          # the helper version our HELLO announces
        self.old_told = set()           # the helpers out_of_date() has named to our player
        self.edge_paths = {}            # Per player, as lockstep host: a seat's helper -> (when, its last budget)
        self.sync = "host"              # --sync: "edge" starts a lockstep session edge-decided when every helper can
        self.returning_until = None
        self.reconnecting = False       # our Saturn went away unexpectedly while in a room (no BYE, LOADING or leave)
        self.saturn_bye = False         # our Saturn said BYE on this call: its going away is deliberate
        self.slow_back = False          # it is in a game (its GO), or on a disc with no menu: a reset there says nothing
        self.hold_said = False
        self.phase = None               # "look" or "listen" while in the lobby
        self.look_kind = None           # "join", "heal" (once, if the join look found nobody) or "refresh"
        self.look_tries = self.look_nobody = 0
        self.look_next = 0.0
        self.look_cand = None
        self.need_heal = None           # the HEAL_S or ALONE_S a look waits for once our wait is in
        self.merge_at, self.merge_step, self.look_out = None, 0, False   # the heal ladder (MERGE_S)
        self.alone_n, self.look_own = 0, False      # looks made again after ALONE_S; this look took our own entry
        self.entry = False              # we believe the matchmaker holds a waiting entry for us
        self.entry_lost = False         # a look found nobody, not even it: the next status says who took it
        self.door, self.door_seen = False, {}   # we are our lobby's door; hid -> when it became a door candidate
        self.next_status = self.next_rewait = self.heal_at = None
        self.mm_q = queue.Queue()
        self.mm_busy = 0
        self.mm_plan = []
        self.mm_sync = mm_sync
        self.mm_error = False
        self.mm_last = 0.0
        self.mm_thread = None
        self.mm_issued = -1e9
        self.mm_retry_at = None
        self.entry_ip = None
        self.stun_next = None
        self.intro_sent = {}            # (hid, hid) -> when we last introduced that pair
        self.lan_ports = LAN_PORTS
        self.lan_addr = "255.255.255.255"
        self.lan_n, self.lan_since, self.lan_next = NO_NONCE, 0.0, 0.0
        self.suffixes = {}              # hid -> the id bytes (hex) shown after its name, kept for the session
        self.chores_t = 0.0             # in a game: when the lobby and rooms are looked over next (0: in this pass)
        self.lan_tries = {}             # public port -> introductions' LAN rounds sent to it, until one links
        self.intro_seen = {}            # (hid, hid) -> when we first saw that pair unlinked
        self.hung_up = {}               # hid -> until when we refuse it (INFO lists it so nobody introduces it)
        # asking to play, and the pending start
        self.ask = None
        self.want, self.want_t, self.want_done_t, self.want_until = 0, 0, 0, None
        self.want_pick = False          # want came from a pick (the partner loads it), not an old Saturn's READY
        self.want_launch = False        # this helper is loading the wanted disc
        self.on_want = lambda game: None    # the partner picked a game: the Helper loads it if it can
        self.on_game_over = lambda game, why: None      # a game our Saturn was playing ended
        self.hook_reset = lambda game: False            # a switch to game: our Saturn's hook resets it (no launcher)
        self.leave_to_room = lambda: False              # our Saturn leaves its game: True when we load a disc for it
        self.retry_boot = lambda game: None             # our Saturn's game never ran: how its disc loads again, or None
        self.reset_needed = False                       # a switch left our Saturn in the old game: its player resets
        self.played = set()             # (room, start stamp, hid): that member played in that start
        self.listless = {}              # helper id -> since when its Saturn is on a menu that has sent no game list
        self.drop_line = lambda why: None               # end the local call (the Server's)
        self.drain_saturn = lambda: None                # read what our Saturn sent that is still unread (the Server's)
        self.games_source = lambda: (0, [], True)   # (gen, [(id, title)], plain)
        self.ls = None                  # Lockstep, when a session file is given (or a room starts one)
        self.lag_probe = None           # --lag-probe's scenario (LagProbe.parse), for every session
        self.lt = None                  # the Helper's LinkTest
        self.conn_set = CONN_UNKNOWN    # --connection: this helper's own word on its Saturn's link
        self.line_ms = 0                # our Saturn's own line there and back, as it said on this call (0: it did not)
        self.modem = ""                 # our Saturn's modem's ATI0 text, as last said
        self.dte_bps = 0                # our Saturn's serial line, as it said on this call (0: it did not)
        self.my_save = None             # our Saturn's save for its disc (b"": it has none), from SAVE_PUT
        self.my_packed = None           # ... as save_pack makes it, when our Saturn sent it so
        self.my_save_game = 0
        self.save_due = False           # our Saturn said it sends one (HELLO cap) and has not yet
        self.save_total = 0             # its size, from the first SAVE_PUT on (0: none, or not known yet)
        self.save_t = 0.0               # when our Saturn's last save frame (SAVE_PUT, SAVE?) came: a START waits from it
        self.start_cancelled = lambda game, why: None   # a room's start ended before our Saturn's GO
        self.rooms_client = False       # our Saturn's program shows rooms
        self.menu_ver = 0               # the version of the menu our Saturn is on (it loads discs itself), else 0
        self.card_unread = False        # that menu says its card did not answer
        self.pings_client = False       # our Saturn says CAP_PINGS (or is Aether's menu): STATE / ROOM carry pings
        self.roster_client = False      # our Saturn says CAP_ROSTER: STATE's roster gen, pings in PING_STEPS
        self.seats_client = False       # our Saturn says CAP_ROOM_SEATS
        self.links_client = False       # ... CAP_LINKS
        self.status_client = False      # our Saturn is STATUS_SATURN_VERSION: ROOM rows' status byte, the new lobby codes
        self.roster_gens = Generations()
        self.rooms = Rooms(self)
        self.rooms.restarted(self.was_in_room)
        self.disc = None                # (game, (files, whole) our Saturn sent, (files, whole) of its file here)
        self.discs = DiscCheck(self)
        self.file_ids = lambda game, fresh=False: None  # the pair of the disc file this helper would load (the Helper's)
        self.versions = RoomVersions(self)

    # -- identity and recent peers, kept across restarts --

    def _load_state(self):
        try:
            with open(self.state_file) as f:
                d = json.load(f)
            hid = bytes.fromhex(d["id"])
            if len(hid) != 8:
                raise ValueError("id")
            for k, v in d.get("peers", {}).items():
                token = bytes.fromhex(v.get("token", ""))
                if len(token) != TOKEN_LEN:
                    continue            # a version 3 entry: no token, so it can never link again
                self.recent[bytes.fromhex(k)] = {"addr": (str(v["addr"][0]), int(v["addr"][1])),
                                                 "name": str(v.get("name", "")), "seen": float(v["seen"]),
                                                 "token": token, "played": bool(v.get("played")),
                                                 "ext_port": _port(v.get("ext_port"))}
            log.info("identity %s from %s; %d recent peers", hid.hex(), self.state_file, len(self.recent))
            if d.get("house") in list(HOUSE_MODES):
                self.house, self.house_ip = d["house"], d.get("house_ip")
            dead = d.get("house_lan")
            if isinstance(dead, dict) and isinstance(dead.get("ip"), str) and type(dead.get("t")) in (int, float):
                self.house_dead = (dead["ip"], float(dead["t"]))
            room = d.get("room")
            if isinstance(room, dict) and isinstance(room.get("t"), (int, float)):
                self.was_in_room = float(room["t"])
            return hid
        except (OSError, TypeError, ValueError, KeyError, IndexError) as e:
            hid = os.urandom(8)
            if self.state_file:
                log.info("new identity %s (%s: %s)", hid.hex(), self.state_file, e)
            self.hid = hid
            self._save_state()
            return hid

    def _keep_linked(self):
        now = self.wall()
        for p in self.peers.values() if hasattr(self, "peers") else ():
            if p.state == "linked":
                self.recent[p.hid] = {"addr": p.addr, "name": p.name, "seen": now, "token": p.token,
                                      "played": p.played, "ext_port": p.ext_port}
        keep = sorted(self.recent.items(), key=lambda kv: -kv[1]["seen"])[:RECENT_MAX]
        self.recent = dict(keep)

    def _save_later(self):
        """_save_state, once the game that runs is over: its fsync would hold the game up. In memory it is kept at once."""
        if self.ls and self.ls.active:
            self._keep_linked()
            self.unsaved = True
        else:
            self._save_state()

    def _save_state(self, in_room=None):
        self._keep_linked()
        self.unsaved = False
        if not self.state_file:
            return
        d = {"id": self.hid.hex(), "peers": {k.hex(): {"addr": list(v["addr"]), "name": v["name"], "seen": v["seen"],
                                                       "token": v["token"].hex(), "played": v["played"],
                                                       "ext_port": v.get("ext_port", 0)}
                                             for k, v in self.recent.items()}}
        if in_room is None:
            in_room = getattr(self, "rooms", None) is not None and self.rooms.room() is not None
        if in_room:
            d["room"] = {"t": self.wall()}
        if self.house != "auto":
            d["house"], d["house_ip"] = self.house, self._house_ip()
        if self.house_dead:
            d["house_lan"] = {"ip": self.house_dead[0], "t": self.house_dead[1]}
        tmp = self.state_file + ".tmp"
        try:
            with open(tmp, "w") as f:
                f.write(json.dumps(d))          # json.dump's own code leaves a reference cycle a call
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.state_file)
        except OSError as e:
            log.warning("cannot write %s: %s", self.state_file, e)

    # -- "Saturns in this house link over": which new links may be made; one that is up stays --

    def set_house(self, mode):
        if mode not in list(HOUSE_MODES):
            raise ValueError(mode)
        if mode != self.house:
            log.info("Saturns in this house link over: %s -> %s", HOUSE_MODES[self.house], HOUSE_MODES[mode])
            self.house = mode
            self._save_state()

    def house_mode(self):
        return "auto" if self.house_forced else self.house

    def _house_ip(self):
        ext = getattr(self, "ext", None)
        return ext[0] if ext else self.house_ip

    def _path_blocked(self, addr):
        """The setting forbids a new link at addr: a LAN address, or (home) our own public one."""
        mode = self.house_mode()
        return _private(addr[0]) if mode == "internet" else mode == "home" and addr[0] == self._house_ip()

    def _house_inside(self):
        """Seconds until the public path is tried again after it did not answer from inside this house; 0: now."""
        dead = self.house_dead
        if dead is None:
            return 0
        ip = self._house_ip()
        if ip and ip != dead[0]:
            log.info("our public address changed: the public path between Saturns in this house is tried again")
            self.house_dead = None
            self._save_state()
            return 0
        left = dead[1] + HOUSE_RETRY_S - self.wall()
        return left if 0 < left <= HOUSE_RETRY_S else 0     # past it, or a clock that went back

    def _house_line(self, p):
        why = p.house_why
        left = 0 if why or self.house_mode() != "auto" or not _private(p.addr[0]) else self._house_inside()
        if left:
            why = HOUSE_INSIDE % ("%.0f h" % (left / 3600) if left >= 3600 else "%.0f min" % max(left / 60, 1))
        return "household link to %s over %s%s" % (p.label(), self.house_path(p), why)

    def _house_first(self, now):
        """Automatic puts the public path first: our public address is known, or STUN was just asked for it (on
        joining the lobby, or for a relink) and has HOUSE_PUBLIC_S to answer. Not while it is on record that this
        public address does not answer from inside."""
        if self.house_mode() != "auto":
            return False
        if self._house_inside():
            return False
        ip = self._house_ip()
        if ip:
            return not _private(ip)
        asked = [t for t in (self.lan_since if self.in_lobby else None, self.house_stun) if t is not None]
        return bool(self.stun_host) and bool(asked) and now - max(asked) < HOUSE_PUBLIC_S

    def _house_early(self, since, now):
        """Not yet the home network's turn: the public address is tried alone for HOUSE_PUBLIC_S."""
        return now - since < HOUSE_PUBLIC_S and self._house_first(now)

    def _house_hold(self, hid, addr, body, live, now):
        """Automatic: a HELLO from the home network waits while its helper's public address is tried. True: held."""
        port = struct.unpack(">H", body[4:6])[0]
        if not port or not _lan(addr[0]) or not self._house_first(now):
            return False                # no public port to try (an older helper, or no STUN answer there)
        if self._blocked(addr, now) and not self._known(addr):
            return False                # struck out: ignored below as ever, and no candidate is made for it
        if live is not None and live.addr == addr and live.state == "linked":
            return False                # the link there is, on its own address
        t = self.house_try.get(hid)
        if t is None:
            if len(self.house_try) >= DH_GLOBAL_MAX:
                return False
            c = next((c for c in self.cands if c.lan_target == port), None)
            t = self.house_try[hid] = [c.since if c else now, None, None, c is not None]
        if now - t[0] >= HOUSE_PUBLIC_S:
            return False
        t[1], t[2] = addr, body
        return True

    def _house_tick(self, now):
        for hid, t in list(self.house_try.items()):
            if t[2] is None:
                if now - t[0] >= HOUSE_PUBLIC_S + CANDIDATE_S:
                    del self.house_try[hid]     # the next HELLO from there begins anew
            elif not self._house_early(t[0], now):
                addr, body, t[1], t[2] = t[1], t[2], None, None
                self._on_hello(hid, addr, body, now)    # the public address did not answer: as it always was
            elif t[3] is False and self._house_ip():
                t[3] = self._house_reach(hid, t[1], t[2], now) or None      # None: nothing to try there

    def _house_reach(self, hid, addr, body, now):
        """A LAN announce we hold (or the answer to ours): a lobby candidate at that helper's public address, and
        our own announce now, so that it tries ours. True: the public address is being tried."""
        flags, port, echo = body[1], struct.unpack(">H", body[4:6])[0], body[14:22]
        p = self.peers.get(hid)
        if p is not None and p.state == "linked":
            return False
        pub = (self._house_ip(), port)
        if any(c.addr == pub for c in self.cands):
            return True
        if not (flags & HELLO_FIRST and self._lan_ok(addr, flags, echo) and self._lan_cand_ok(addr, now)):
            return False
        self.lan_next = min(self.lan_next, now)
        return self._lobby_cand(pub)

    def _is_recent(self, hid):
        r = self.recent.get(hid)
        return r is not None and self.wall() - r["seen"] < RECENT_S

    def _recent_at(self, hid, addr):
        """addr is where the recent peer hid was last linked (or its forwarded port there)."""
        r = self.recent.get(hid)
        return r is not None and addr[0] == r["addr"][0] and addr[1] in (r["addr"][1], r.get("ext_port"))

    def _forget_recent(self, hid):
        self.hs.pop(hid, None)
        self.firsts.pop(hid, None)
        if self.recent.pop(hid, None) is not None:
            self._save_later()

    def _tokens(self, hid):
        """Tokens a HELLO from hid may prove: a live link's or a recent peer's, and a handshake's in progress."""
        out = []
        p = self.peers.get(hid)
        if p is not None and p.state != "gone":
            out.append(p.token)
        elif self._is_recent(hid):
            out.append(self.recent[hid]["token"])
        for h in (self.hs.get(hid), self.firsts.get(hid)):
            if h is not None and h.pending() and h.key not in out:
                out.append(h.key)
        return out

    def _refuse(self, why, addr, ext_port=None):
        self.stats["refused"] += 1
        now = self.clock()
        key = (why, addr[0])
        if now <= self.refused.get(key, -1e9):
            return                      # this reason from this IP was logged in the last REFUSED_LOG_S
        w = self._refused_window(now)
        if w[1] >= REFUSED_LINES_MAX:
            w[2] += 1
            return
        w[1] += 1
        self._log_once(key, now, REFUSED_LOG_S)
        if ext_port is None:
            log.info("HELLO from %s:%d ignored: %s", addr[0], addr[1], why)
            return
        pend = ", ".join("%s:%d" % c.addr for c in self.cands[:4]) + (
            " and %d more" % (len(self.cands) - 4) if len(self.cands) > 4 else "")
        log.info("HELLO from %s:%d ignored: %s (it claims port %d; pending: %s)", addr[0], addr[1], why, ext_port,
                 pend or "none")

    def _refused_window(self, now):
        """[ends, lines, not logged] for refused-HELLO lines this REFUSED_LOG_S; a new window logs the last count."""
        w = self.refused_lines
        if now >= w[0]:
            if w[2]:
                log.info("%d more refused HELLOs not logged (at most %d lines per %.0f s)", w[2], REFUSED_LINES_MAX,
                         REFUSED_LOG_S)
            w[0], w[1], w[2] = now + REFUSED_LOG_S, 0, 0
        return w

    def _log_once(self, key, now, hold):
        """True when key's log line may be written now, and then it is held for hold s (self.refused)."""
        t = self.refused
        if now <= t.get(key, -1e9):
            return False
        if key not in t and len(t) >= REFUSED_LOG_MAX:
            for k in [k for k, until in t.items() if now > until]:
                del t[k]
            if len(t) > REFUSED_LOG_MAX - REFUSED_LOG_MAX // 4:     # a quarter free, so a flood scans this rarely
                for k in list(itertools.islice(t, len(t) - (REFUSED_LOG_MAX - REFUSED_LOG_MAX // 4))):
                    del t[k]
        t.pop(key, None)
        t[key] = now + hold
        return True

    # -- sending --

    def _sendto(self, data, addr):
        try:
            self.udp.sendto(data, addr)
            self.stats["tx"] += 1
        except OSError as e:
            log.debug("send to %s:%d: %s", addr[0], addr[1], e)

    def _send(self, dtype, body, p):
        """An authenticated datagram on p's link: counter, body, tag."""
        if p.sess is None:
            return
        p.tx_ctr += 1
        data = DGRAM + bytes([dtype]) + self.hid + struct.pack(">I", p.tx_ctr) + body
        self._sendto(data + _mac(p.sess, data)[:TAG_LEN], p.addr)

    def _hello(self, addr, n, echo=NO_NONCE, key=None, first=False, reply=False, target=0, lan=False):
        ext = self.ext[1] if self.ext else 0
        flags = (HELLO_REPLY if reply else 0) | (HELLO_FIRST if first else 0) | (HELLO_LAN if lan else 0)
        head = struct.pack(">BBHH", self.version, flags, target, ext) + n + echo + (self.dh_pub if first else b"")
        mac = _mac(key, b"hello", self.hid, head)[:HELLO_MAC] if key else bytes(HELLO_MAC)
        self._sendto(DGRAM + bytes([D_HELLO]) + self.hid + head + mac, addr)
        self.stats["hello_tx"] += 1

    def _info(self, p):
        self.info_seq += 1
        L = self.local
        if p.ver >= LOBBY_HELPER_VERSION:
            ready = [self.ready_for] if self.ready_for else []
        else:
            ready = [self.ask] if self.ask else []      # an older helper reads it as READY in its game
        body = (struct.pack(">IBII", self.info_seq, self._where_out(), L["game"], self.epoch) +
                _pack_str(L["name"], 12) + _pack_str(L["title"], TITLE_MAX) + bytes([len(ready)]) + b"".join(ready) +
                L["partner"] + struct.pack(">I", L["pick"]))
        gen, _, plain = self.games_source()
        now = self.clock()
        members = [q.hid for q in self.peers.values() if q.state == "linked" and q.sess][:MAX_PEERS]
        members += [h for h, t in self.hung_up.items() if now < t and h not in members][:MAX_PEERS]
        ext = socket.inet_aton(self.ext[0]) if self.ext else bytes(4)
        body += (bytes([self._lflags(plain)]) + struct.pack(">H", self._absent_out()) + ext + (self.ask or NO_HID) +
                 struct.pack(">IIB", self.want, self.want_t if self.want_pick else 0, gen & 0xFF) +
                 bytes([len(members)]) + b"".join(members))
        # then our stamp, the echo of its last one and how long we held it (ms): its round trip to us. An
        # older helper stops reading at the members.
        hold = min(0xFFFF, int((now - p.echo_at) * 1000)) if p.echo else 0
        xf = (X_RETURNING if self.returning else 0) | (X_RECONNECTING if self.away_said() else 0) | \
            (X_EDGE if self.sync == "edge" else 0) | self.xcaps | self._menu_flags()
        body += struct.pack(">IIH", self._ms(now), p.echo, hold) + bytes([xf])
        body += struct.pack(">H", self.ext[1] if self.ext else 0)     # HELLO's may predate our STUN answer
        body += bytes([self.conn_of(self.hid), min(255, -(-self.line_ms // 4))])      # and its line, in 4 ms, up
        self._send(D_INFO, body, p)
        self.stats["info_tx"] += 1
        p.next_info = self.clock() + INFO_S
        if self.disc and (p.disc_sent is None or p.disc_sent[0] != self.disc or now - p.disc_sent[1] >= DISC_RESEND_S):
            self._send_disc(p, now)

    def _send_disc(self, p, now):
        g, sat, f = self.disc
        self._send(D_DISC, struct.pack(">IIIII", g, sat[0], sat[1], f[0], f[1]), p)
        p.disc_sent = (self.disc, now)

    def set_disc(self, game, sat, here):
        """Our Saturn said HELLO from game: sat, the (files, whole) ids it sent, here, those of the disc file on this
        host (0: unknown)."""
        d = (game, tuple(sat), tuple(here))
        self.versions.disc_said(game, d[1])
        if d == self.disc:
            return
        self.disc = d
        now = self.clock()
        for p in self.peers.values():
            if p.state == "linked" and p.sess:
                self._send_disc(p, now)
        self.discs.check()

    def _on_disc(self, p, body):
        if len(body) < 20:
            return
        g, s0, s1, f0, f1 = struct.unpack(">IIIII", body[:20])
        d = (g, (s0, s1), (f0, f1))
        if d != p.disc:
            p.disc = d
            self.discs.check()

    @staticmethod
    def _ms(now):
        return (int(now * 1000) & 0xFFFFFFFF) or 1

    def ping_ms(self, p):
        """The whole way from our Saturn to a linked peer's and back in ms: our line, the helpers' way, its line. 0xFFFF
        while any of them is not known, so never too small a number."""
        if p is None or p.state != "linked" or p.rtt is None or not self.line_ms or not p.line_ms:
            return 0xFFFF
        return min(0xFFFE, self.line_ms + int(round(p.rtt * 1000)) + p.line_ms)

    def with_conn(self, ms, hid):
        """A ping as our Saturn reads it: with CAP_LINKS how that player is connected in the top four bits, ms below."""
        return (self.conn_of(hid) & 15) << 12 | min(ms, 0xFFE if ms < 0xFFFF else 0xFFF) if self.links_client else ms

    def ping_stepped(self, p):
        """ping_ms as the top of its PING_STEPS step, which moves only once ping_ms leaves it by PING_HOLD."""
        ms = self.ping_ms(p)
        if ms == 0xFFFF:
            p.ping_step = None
            return ms
        i = p.ping_step
        if i is None or not ping_in_step(ms, i):
            i = p.ping_step = next(k for k, top in enumerate(PING_STEPS) if ms <= top)
        return PING_STEPS[i]

    def _where_out(self):
        where = self.local["where"]
        if self.lobby_on and where == W_SWITCHBOARD and not self.present:
            return W_AWAY
        return where

    def _lflags(self, plain):
        now = self.clock()
        f = (L_LOBBY if self.in_lobby else 0) | (L_PRESENT if self.present else 0)
        f |= L_LOADING if self.loading or self.returning else 0
        f |= L_PLAIN if plain else 0
        f |= L_FULL if self.full() else 0
        f |= L_ROOMS if self.rooms_client else 0
        f |= L_LEFT if self.out_of_lobby() else 0
        if self.present and self.touch_counts and now - self.last_touch >= IDLE_S:
            f |= L_IDLE
        return f

    def _absent_out(self):
        if not self.ever_present:
            return ABSENT_NEVER
        if self.present or self.absent_since is None:
            return 0
        return min(ABSENT_NEVER - 1, int(self.clock() - self.absent_since))

    def _bye(self, p, reason=BYE_HANGUP):
        for _ in range(3):
            self._send(D_BYE, bytes([reason]), p)
        self.stats["bye_tx"] += 3

    def _info_all(self):
        for p in self.peers.values():
            if p.state in ("linked", "lost"):
                self._info(p)

    def set_local(self, **kw):
        changed = {k: v for k, v in kw.items() if self.local.get(k) != v}
        if not changed:
            return
        self.local.update(changed)
        self.chores_t = 0.0
        self._note_play(self.hid, self.local["where"])
        self._update_ready(quiet=True)
        self._info_all()
        self._try_match()

    # -- the Saturn's requests --

    def active(self):
        return [p for p in self.peers.values() if p.state != "gone"]

    def listed(self):
        return sorted(self.peers.values(), key=lambda p: p.idx)

    def shown_name(self, p):
        """p's name, with its helper id's first bytes once ours or another player's is the same (then all session)."""
        sfx = self.suffixes.get(p.hid)
        u = p.name.upper()
        if sfx is None and u and (u == self.local["name"].upper() or
                                  any(q is not p and q.state != "gone" and q.name.upper() == u
                                      for q in self.peers.values())):
            sfx = self.suffixes[p.hid] = self._suffix(p)
        return _suffixed(p.name, sfx) if sfx and p.name else p.name

    def _suffix(self, p):
        """As few id bytes as keep p's shown name apart from every other name shown, or due to be."""
        taken = {self.local["name"].upper()}
        for q in self.peers.values():
            if q is not p:
                taken.add(q.name.upper())
                q_sfx = self.suffixes.get(q.hid) or ("%02X" % q.hid[0] if q.name.upper() == p.name.upper() else None)
                if q_sfx:
                    taken.add(_suffixed(q.name, q_sfx).upper())
        for n in range(1, 4):
            if _suffixed(p.name, p.hid[:n].hex().upper()).upper() not in taken:
                break
        return p.hid[:n].hex().upper()

    def adopt_name(self, p, shown):
        """The name an introducer showed for p: take its suffix as ours."""
        base, _, sfx = shown.rpartition("-")
        name = base if p.name in ("", shown) else p.name
        if (p.hid not in self.suffixes and base and 2 <= len(sfx) <= 6 and len(sfx) % 2 == 0 and
                sfx == p.hid[:len(sfx) // 2].hex().upper() and _suffixed(name, sfx) == shown):
            self.suffixes[p.hid], p.name = sfx, name

    def out_of_date(self):
        """[(helper, line for our player, the same in NEWS_MAX)]: each shown player whose helper
        announces an older version than ours, and ours when a newer one is there. It is only said: nothing is refused or played differently."""
        ps = [p for p in self.shown() if p.state == "linked" and p.name]
        out = [(p.hid,) + RoomVersions._fit(*_old_lines(self.shown_name(p))) for p in ps if p.ver < self.version]
        if any(p.ver > self.version for p in ps):
            out.append((self.hid,) + ("Your DreamPi or PC is out of date",) * 2)
        return out

    def _warn_out_of_date(self):
        for h, text, short in self.out_of_date():
            if h not in self.old_told:
                self.old_told.add(h)
                log.warning("%s (ours is version %d)", text, self.version)
                self.rooms._tell(text, short)

    def shown(self):
        """The peers a player sees: not one that left the lobby and kept only the household link."""
        return [p for p in self.listed() if not p.lflags & L_LEFT]

    def out_of_lobby(self):
        return self.lobby_on and not self.in_lobby

    def _row_where(self, p, switching, lobby):
        where = {"lost": W_LOST, "gone": W_GONE}.get(p.state, p.where)
        game = p.game
        if where == W_PLAYING and p.partner != self.hid:
            where = W_WITH_OTHER
        if lobby and p.state == "linked" and p.xflags & X_RETURNING:
            return W_RETURNING, 0
        if lobby and p.state == "linked" and p.xflags & X_RECONNECTING and where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_RECONNECTING, 0
        if lobby and p.state == "linked" and p.lflags & L_LOADING and where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_LOADING, p.pick or p.want or game
        if switching and p.pick and where in (W_CONNECTING, W_SWITCHBOARD, W_AWAY):
            return W_SWITCHING, p.pick
        if lobby and where == W_SWITCHBOARD and p.lflags & L_IDLE:
            return W_IDLE, game
        return where, game

    def state_body(self, switching=False, flags=0, ver=0, start=0, games_gen=0, held=None):
        """STATE; switching: the Saturn knows W_SWITCHING. A lobby Saturn (ver 5) gets one page from start, flag
        bytes for asking, and a trailer. A roster client's held: the roster gen its POLL says it holds."""
        lobby = ver >= LOBBY_SATURN_VERSION
        roster = lobby and self.roster_client
        everyone = self.shown()
        partner = self.partner_peer()
        now = self.clock()
        if roster:
            rows = [self._state_row(p, switching, lobby, partner, now, ver) for p in everyone]
            pings = [self.with_conn(self.ping_stepped(p), p.hid) for p in everyone] if self.pings_client else []
            gen = self.roster_gens("roster", (tuple(rows), tuple(pings)))
            if start == 0 and held == gen:
                start = len(everyone)        # no rows: the client's stand
            shown = everyone[start:start + STATE_PAGE]
            rows = b"".join(rows[start:start + STATE_PAGE])
        else:
            shown = everyone[start:start + STATE_PAGE] if lobby else everyone[:OLD_STATE_ROWS]
            rows = b"".join(self._state_row(p, switching, lobby, partner, now, ver) for p in shown)
        fl = self.flags | flags | (F_FINDING if self.phase == "look" else 0)
        if self.lobby_on and self.mm_error:
            fl |= F_FIND_ERROR
        body = bytes([fl, len(shown)]) + rows
        if lobby:
            body += bytes([min(len(everyone), 255), 0 if roster and not shown else start, self.lobby_state(),
                           partner.idx if partner else 0])
            body += struct.pack(">IBB", self.want, int(self.want_launch), games_gen & 0xFF)
            body += bytes(self.rooms.gens())    # rooms gen, our room's gen (a client re-reads ROOMS?/ROOM?)
            secs = self.rooms.countdown()
            body += bytes([0xFF if secs is None else min(secs, 0xFE)])
        if roster:
            # then the roster gen, and with pings a u16 for each row (no count): five rows fill the 126 bytes
            return body + bytes([gen]) + b"".join(struct.pack(">H", v) for v in pings[start:start + len(shown)])
        if lobby and self.pings_client:
            # then this page's rows' pings (ms, 0xFFFF unknown): five fill the 126-byte body exactly
            body += bytes([len(shown)]) + b"".join(struct.pack(">H", self.with_conn(self.ping_ms(p), p.hid)) for p in shown)
        return body

    def peer_games(self, p):
        """{game: title} its Saturn can load: its list, a menu's last one while a newer is fetched; with none, the disc
        it announced."""
        if p.members is not None and not p.lflags & L_PLAIN and p.games and (
                p.games_have == p.games_gen or not p.game):
            return p.games
        return {p.game: p.title or self.title_for(p.game)} if p.game else {}

    def _no_list(self, hid):
        """Its Saturn is on a menu and we have no game list from it."""
        if hid == self.hid:
            return not self.local["game"] and self.games_source()[2]
        p = self.peers.get(hid)
        return p is not None and not p.game and p.games is None

    def _note_lists(self, now):
        here = {p.hid: p.lflags & L_PRESENT for p in self.peers.values()}
        here[self.hid] = self.present
        self.listless = {h: self.listless.get(h, now) for h in here
                         if (here[h] or h in self.listless) and self._no_list(h)}

    def conn_of(self, hid):
        """How that player's Saturn is connected: CONN_*, with CONN_FAST. Ours: --connection, else what its modem said."""
        if hid != self.hid:
            p = self.peers.get(hid)
            return p.conn if p is not None else CONN_UNKNOWN
        kind = self.conn_set
        if not kind and self.modem:
            kind = (CONN_MODEM if self.modem != MISTER_MODEM else
                    CONN_MISTER if os.path.isdir(MISTER_CARD) else CONN_EMULATOR)
        return kind | (CONN_FAST if kind == CONN_MODEM and self.dte_bps == 28800 else 0)

    def _menu_flags(self):
        return (X_SENDS_LIST if self.menu_ver >= STATUS_SATURN_VERSION else 0) | (X_NO_CARD if self.card_unread else 0)

    def _menu_says(self, hid, flag):
        p = self.peers.get(hid)
        return bool((self._menu_flags() if hid == self.hid else p.xflags if p is not None else 0) & flag)

    def sends_list(self, hid):
        """Its list comes even when it is empty: from a version 6 menu, or its helper's own folder."""
        p = self.peers.get(hid)
        return self._menu_says(hid, X_SENDS_LIST) or (p is not None and not p.lflags & L_PLAIN)

    def list_due(self, hid):
        """Its list may still come: what it lacks is not known."""
        return (self._no_list(hid) and not self._menu_says(hid, X_NO_CARD) and
                self.clock() - self.listless.get(hid, self.clock()) < LIST_WAIT_S)

    def end_wait(self, hid):
        """A start does not wait for hid's list, unless one is sure to come."""
        if self.list_due(hid) and not self.sends_list(hid):
            self.listless[hid] = self.clock() - LIST_WAIT_S

    def no_games(self, hid):
        """Why that player is not counted (OUT_*): no games to load and no disc in; 0 when it is, or its list is due."""
        if self._no_list(hid):
            if self._menu_says(hid, X_NO_CARD):
                return OUT_CARD
            return 0 if self.list_due(hid) else OUT_UNREAD if self.sends_list(hid) else OUT_NONE
        if hid == self.hid:
            return 0 if self.local["game"] or self.games_source()[1] else OUT_NONE
        p = self.peers.get(hid)
        return OUT_NONE if p is not None and not p.game and not p.games else 0

    def out_why(self, hid):
        """no_games, or OUT_UNREAD while its list is due."""
        return self.no_games(hid) or (OUT_UNREAD if self.list_due(hid) else 0)

    def _note_play(self, hid, where):
        r = self.rooms.room_of(hid) if where == W_PLAYING else None
        if r is not None and r.start:
            self.played.add((r.rid, r.start["stamp"], hid))

    def status_of(self, hid, switching=True):
        """(where, game) shown for that player: lobby, room (game: the room's handle), loading, playing, returning,
        reconnecting or offline. A start's members read loading until their game says so, or the others play without
        them."""
        if hid == self.hid:
            if self.returning:
                return W_RETURNING, 0
            where, game = self._where_out(), self.local["game"]
            if self.loading:
                return W_LOADING, self.want or game
            away = self._absent_out()
        else:
            p = self.peers.get(hid)
            if p is None:
                return W_OFFLINE, 0
            where, game = self._row_where(p, switching, True)
            away = p.absent
        if where in (W_AWAY, W_RECONNECTING):
            return (W_RECONNECTING if away < AWAY_GRACE_S else W_OFFLINE), 0
        if where == W_LOST:
            return W_OFFLINE, 0
        if where not in (W_CONNECTING, W_SWITCHBOARD, W_IDLE):
            return where, game
        r = self.rooms.room_of(hid)
        if r is None:
            return where, game
        if r.start and r.phase != PH_IDLE and hid in self.rooms._included(r.start) and \
                (r.phase != PH_PLAYING or game == r.start["game"]) and \
                (r.rid, r.start["stamp"], hid) not in self.played:      # one that left the game is back in the room
            return W_LOADING, r.game
        return W_IN_ROOM, self.rooms.handle(r.rid)      # the room's ROOMS handle: the Saturn names its host

    def _state_row(self, p, switching, lobby, partner, now, ver=0):
        if lobby and ver >= STATUS_SATURN_VERSION:
            where, game = self.status_of(p.hid, switching)
        else:           # an older menu reads 12 and 13 as the lobby and 11 not at all
            where, game = self._row_where(p, switching, lobby)
            where = W_RETURNING if where == W_RECONNECTING else where
        if lobby:
            mine = ((R_ASKED if self.ask == p.hid else 0) | (R_PARTNER if partner is p else 0) |
                    (R_READY if self.ready_for == p.hid else 0))
            theirs = ((R_THEY_ASKED if p.ask == self.hid and not p.hide_ask else 0) |
                      (R_DECLINED if now < p.declined_until else 0) | (R_THEY_READY if self._they_ready(p) else 0))
        else:
            mine = int(self.ready_for == p.hid or self.ask == p.hid)
            theirs = int(self._they_ready(p) or (p.state == "linked" and p.ask == self.hid))
        nm = self.shown_name(p).encode("ascii", "replace")[:12]
        return struct.pack(">BBIBB", p.idx, where, game, mine, theirs) + nm + bytes(12 - len(nm))

    def lobby_state(self):
        if not self.lobby_on:
            return LB_OFF
        if not self.online:
            return LB_OFFLINE
        if self.idle_left:
            return LB_IDLE_LEFT
        if self.gone_left:
            return LB_GONE_LEFT
        if not self.in_lobby:
            return LB_OFF
        if self.full():
            return LB_FULL
        return LB_LOOKING if self.phase == "look" else LB_IN

    def title_for(self, game):
        if game == self.local["game"]:
            return self.local["title"]
        for p in self.peers.values():
            if p.game == game and p.title:
                return p.title
            if p.games and game in p.games:
                return p.games[game]
        return ""

    def drop(self, idx):
        hit = [p for p in self.peers.values() if idx == 0xFF or p.idx == idx]
        for p in hit:
            if p.state != "gone":
                self._bye(p)
            self._peer_ended(p, "we hung up")
            del self.peers[p.hid]
            self._forget_recent(p.hid)
            self.hung_up[p.hid] = self.clock() + RECENT_S
            log.info("hung up on %s", p.label())
        return bool(hit)

    def full(self):
        return len(self.active()) >= MAX_PEERS

    # -- asking to play (design 5): one partner at a time; then either picks a game and both start it --

    def partner_peer(self):
        """The other seat of the relay game our room is starting, else the peer we asked that asked us back."""
        if self.rooms.mate is not None and self.want:
            p = self.peers.get(self.rooms.mate)
            return p if p is not None and p.state == "linked" else None
        p = self.peers.get(self.ask) if self.ask else None
        return p if p is not None and p.state == "linked" and p.ask == self.hid else None

    def ask_peer(self, idx):
        """Ask p to play, or accept p's ask. 0 or the E_ code."""
        p = self._peer_by_idx(idx)
        if p is None or p.state != "linked" or p.lflags & L_LEFT:
            return E_NO_PEER
        if self.patch:
            return E_BUSY
        if self.ask != p.hid:
            self._set_ask(p.hid, "asked %s to play" % p.label() if p.ask != self.hid else
                          "accepted %s's ask" % p.label())
        p.hide_ask = False
        return 0

    def _set_ask(self, hid, why):
        self.ask = hid
        self.want, self.want_until, self.want_launch = 0, None, False
        if why:
            log.info(why)
        self._update_ready()
        self._info_all()

    def decline(self, idx):
        p = self._peer_by_idx(idx)
        if p is None:
            return E_NO_PEER
        if p.state == "linked":
            for _ in range(3):
                self._send(D_DECLINE, b"", p)
        p.hide_ask = True
        log.info("declined %s's ask", p.label())
        if self.ask == p.hid:
            self._set_ask(None, None)
        return 0

    def _on_decline(self, p):
        if self.ask != p.hid:
            return
        p.declined_until = self.clock() + DECLINED_S
        self._set_ask(None, "%s declined" % p.label())

    def pick_want(self, game):
        """Our player picked game to play with the partner: both systems load it, then start it."""
        p = self.partner_peer()
        if p is None:
            return E_NOT_PARTNER
        if self.patch:
            return E_BUSY
        self.want_t = max(self.want_t, p.want_t, self.want_done_t) + 1
        self.want, self.want_until, self.want_launch, self.want_pick = game, self.clock() + WANT_S, False, True
        log.info("picked %08X to play with %s (pick %d)", game, p.label(), self.want_t)
        self._update_ready()
        self._info_all()
        return 0

    def drop_want(self, why):
        """The pending start ends here (our client cannot load it); the same pick is never adopted again."""
        if not self.want:
            return
        p = self.partner_peer()
        self.want_done_t = max(self.want_t, p.want_t if p else 0, self.want_done_t)
        log.info("pick %08X dropped: %s", self.want, why)
        self.want, self.want_until, self.want_launch = 0, None, False
        self._update_ready()
        self._info_all()

    def _adopt_want(self, p):
        if (p is not self.partner_peer() or not p.want or p.want == self.want or p.want_t <= self.want_done_t or
                (p.want_t, p.hid) <= (self.want_t, self.hid)):
            return
        self.want, self.want_t, self.want_pick = p.want, p.want_t, True
        self.want_until, self.want_launch = self.clock() + WANT_S, False
        log.info("%s picked %08X to play with us", p.label(), p.want)
        self.on_want(p.want)

    def _ready_target(self):
        """The peer the latch may start our current game with now, or None."""
        p = self.partner_peer()
        g, L = self.local["game"], self.local
        if p is None or self.patch or not g or L["where"] != W_SWITCHBOARD or (self.lobby_on and not self.present):
            return None
        if p.members is None:           # an older helper: its READY is for its own game
            return p.hid if p.game == g and self.want in (0, g) else None
        return p.hid if self.want == g else None

    def _update_ready(self, quiet=False):
        if self.patch:
            return                      # a start is agreed: ready stays as the peer saw it until our GO
        t = self._ready_target()
        if t == self.ready_for:
            return
        self.ready_for = t
        self.epoch += 1
        self.go_sent = None
        if t is not None:
            log.info("ready to start %08X with %s (epoch %d)", self.local["game"], self.peers[t].label(), self.epoch)
        if not quiet:
            self._info_all()
        self._try_match()

    def start_find(self, room, role, addr=None):
        """False when every peer slot is taken."""
        self.cancel_find(quiet=True)
        if self.full():
            log.info("FIND refused: %d peers already", MAX_PEERS)
            return False
        room = room or self.room
        if self.lobby_on and role != ROLE_DIRECT:
            self.relook("FIND from the Saturn")
            return True
        self.flags = (self.flags & ~F_RESULTS) | F_FINDING
        self.gen += 1
        self.find = Find(room, role, self.gen)
        if role == ROLE_DIRECT:
            log.info("FIND direct %s:%d", addr[0], addr[1])
            self._add_candidate(addr)
            return True
        log.info("FIND room %s role %s", room, ("wait", "join", "auto")[role])
        f = self.find
        f.thread = threading.Thread(target=self._find_run, args=(f,), daemon=True)
        f.thread.start()
        return True

    def cancel_find(self, quiet=False):
        if self.find:
            self.find.stop.set()
            log.info("FIND cancelled%s", " (a new one replaces it)" if quiet else "")
        self.find = None
        self.cands = []
        self.flags &= ~F_FINDING

    def shutdown(self):
        if self.find:
            self.find.stop.set()
        self.end_patch("helper stopping")
        in_room = self.rooms.room() is not None
        self.rooms.leave_all("helper stopping")
        self._save_state(in_room)       # the next start tells its player the room did not come with it
        for p in self.peers.values():
            if p.state != "gone":
                self._bye(p, BYE_STOPPING)
        if self.entry and self.entry_ip:
            t = threading.Thread(target=self._deregister, args=(self.room, self.entry_ip), daemon=True)
            t.start()
            t.join(3.0)
            self.entry = False
        self.mm_q.put((None, ()))
        log.info("links closed: %s", " ".join("%s %d" % kv for kv in sorted(self.stats.items())))

    # -- the find worker (blocking HTTP lives here, never in the loop) --

    def _post(self, *ev):
        self.events.put(ev)
        try:
            self.wake_w.send(b"x")
        except OSError:
            pass

    def _mm(self):
        if callable(self.matchmaker) and not hasattr(self.matchmaker, "match"):
            self.matchmaker = self.matchmaker()
        return self.matchmaker

    def _stun(self, f):
        try:
            host = socket.gethostbyname(self.stun_host[0])
        except OSError as e:
            log.warning("STUN %s: %s", self.stun_host[0], e)
            return None
        for _ in range(3):
            holder, ev = {}, threading.Event()
            self._post("stun", (host, self.stun_host[1]), holder, ev)
            if ev.wait(1.5) and holder.get("addr"):
                return holder["addr"]
            if f.stop.is_set():
                return None
        log.warning("STUN %s:%d: no answer", host, self.stun_host[1])
        return None

    def _find_run(self, f):
        result, registered, ext, mm = F_FIND_NONE, False, None, None
        try:
            mm = self._mm()
            ext = self._stun(f)
            if not ext:
                result = F_FIND_ERROR
                return
            log.info("STUN: link port %d is %s:%d outside", self.port, ext[0], ext[1])
            self._post("ext", ext)
            deadline = time.monotonic() + FIND_S
            mode = "wait" if f.role == ROLE_WAIT else "join"
            last_stun = time.monotonic()
            until = deadline
            while not f.stop.is_set() and time.monotonic() < deadline:
                if mode == "join":
                    opp = mm.match(f.room, ext[0], ext[1])
                    log.info("matchmaker match room %s -> %s", f.room, "%s:%d" % opp if opp else "nobody waiting")
                    if opp:
                        self._post("candidate", f, opp, ext)
                        result = None
                        return
                    if f.role == ROLE_JOIN:
                        return
                    mode = "wait"
                    until = min(deadline, time.monotonic() + random.uniform(10, 20))
                    continue
                if not registered:
                    registered = mm.wait(f.room, ext[0], ext[1])
                    log.info("matchmaker wait room %s as %s:%d -> %s", f.room, ext[0], ext[1],
                             "registered" if registered else "failed")
                    if not registered:
                        f.stop.wait(1.0)
                        continue
                opp = mm.status(f.room, ext[0])
                if opp:
                    registered = False
                    log.info("matchmaker status room %s -> matched %s:%d", f.room, opp[0], opp[1])
                    self._post("candidate", f, opp, ext)
                    result = None
                    return
                if time.monotonic() - last_stun > STUN_S:
                    last_stun = time.monotonic()
                    now_ext = self._stun(f)
                    if now_ext and now_ext != ext:
                        log.info("STUN: mapping moved to %s:%d; registering again", now_ext[0], now_ext[1])
                        mm.timeout(f.room, ext[0])
                        registered, ext = False, now_ext
                        self._post("ext", ext)
                if f.role == ROLE_AUTO and time.monotonic() > until:
                    mm.timeout(f.room, ext[0])
                    log.info("matchmaker timeout room %s (trying a match again)", f.room)
                    registered, mode = False, "join"
                    continue
                f.stop.wait(1.0)
        except Exception as e:
            log.warning("FIND failed: %s: %s", type(e).__name__, e)
            result = F_FIND_ERROR
        finally:
            if registered and mm is not None and ext:
                try:
                    mm.status(f.room, ext[0])     # consume a match the peer's HELLO beat us to
                    mm.timeout(f.room, ext[0])
                    log.info("matchmaker timeout room %s (deregistered)", f.room)
                except Exception as e:
                    log.info("matchmaker timeout room %s failed: %s", f.room, e)
            if result is not None:
                self._post("find_end", f, result)

    # -- the loop side --

    def _add_candidate(self, addr, lan_target=0):
        now = self.clock()
        for p in self.active():
            if p.addr == addr or (p.ext_ip == addr[0] and p.ext_port == addr[1]):    # as _lobby_cand
                self._resolve(p)
                return
        self.cands.append(Candidate(addr, now, lan_target))

    def _resolve(self, p):
        """The current find reached p: new since it started, or a peer we already had."""
        if not self.find:
            return
        known = p.gen < self.find.gen
        log.info("FIND reached %s%s", p.label(), " (already linked: no new link)" if known else "")
        self.find.stop.set()
        self.find = None
        self.cands = []
        self.flags = (self.flags & ~(F_FINDING | F_RESULTS)) | (F_FIND_KNOWN if known else F_FIND_FOUND)

    def _events(self):
        try:
            while self.wake_r.recv(256):
                pass
        except OSError:
            pass
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                return
            kind = ev[0]
            if kind == "stun":
                _, addr, holder, done = ev
                txid = os.urandom(12)
                self.stun_wait[txid] = (holder, done)
                try:
                    self.udp.sendto(stun_request(txid), addr)
                except OSError as e:
                    log.debug("STUN send: %s", e)
            elif kind == "ext":
                self.ext = ev[1]
            elif kind == "candidate":
                _, f, opp, ext = ev
                if f is not self.find:
                    continue
                lan = opp[1] if opp[0] == ext[0] else 0     # same public address: no hairpin assumed
                self._add_candidate(tuple(opp), lan)
            elif kind == "mm":
                self._on_mm(*ev[1:])
            elif kind == "find_end":
                _, f, result = ev
                if f is self.find:
                    self.find = None
                    self.cands = []
                    self.flags = (self.flags & ~(F_FINDING | F_RESULTS)) | result
                    log.info("FIND ended: %s", "error" if result == F_FIND_ERROR else "nobody found")

    def on_readable(self, sock):
        if sock is self.wake_r:
            self.chores_t = 0.0
            self._events()
            return
        addr = None
        for _ in range(UDP_READS):
            try:
                data, addr = self.udp.recvfrom(2048)
                self._datagram(data, addr)
            except (BlockingIOError, InterruptedError):
                return
            except OSError as e:
                log.debug("recv: %s", e)
                return
            except Exception:                   # one datagram's bug must not stop the helper
                self.stats["dgram_errors"] += 1
                now = self.clock()
                if now >= self.dgram_error_log:     # the log is on our disk: a traceback now and then
                    self.dgram_error_log = now + DGRAM_ERROR_LOG_S
                    log.exception("datagram from %s ignored after an error (%d so far)", addr,
                                  self.stats["dgram_errors"])
                if addr is not None:
                    self._strike(addr, now, "a datagram that raised")

    def _datagram(self, data, addr):
        now = self.clock()
        if data[4:5] not in LS_STREAM:
            self.chores_t = 0.0
        if data[:4] != DGRAM:
            got = stun_parse(data)
            if got and got[0] in self.stun_wait:
                holder, done = self.stun_wait.pop(got[0])
                holder["addr"] = got[1]
                done.set()
            else:
                self.stats["ignored"] += 1
            return
        if len(data) < 13:
            if not self._ignoring(addr, now):
                self.stats["ignored"] += 1
                self._strike(addr, now, "a datagram too short")
            return
        dtype, hid = data[4], bytes(data[5:13])
        if hid == self.hid:
            return
        if dtype == D_HELLO:
            self._on_hello(hid, addr, bytes(data[13:]), now)
            return
        p = self.peers.get(hid)
        if p is None or p.state == "gone" or p.sess is None or len(data) < 17 + TAG_LEN:
            self.stats["ignored"] += 1
            return
        if not hmac.compare_digest(_mac(p.sess, data[:-TAG_LEN])[:TAG_LEN], data[-TAG_LEN:]):
            if not self._ignoring(addr, now):
                self.stats["bad_tag"] += 1
                self._strike(addr, now, "a datagram whose tag does not match")
            return
        p.rx_ctr = struct.unpack(">I", data[13:17])[0]
        if not self._fresh(p, p.rx_ctr):
            self.stats["replayed"] += 1
            return
        body = bytes(data[17:-TAG_LEN])
        self.stats["rx"] += 1
        p.last_rx = now
        if p.addr != addr:
            log.info("%s moved to %s:%d", p.label(), addr[0], addr[1])
            p.addr = addr
        if p.state == "lost" and dtype != D_BYE:
            log.info("%s is back after %.1fs", p.label(), now - p.since)
            self.chores_t = 0.0
            p.state, p.since = "linked", now
            self._back(p)
        if dtype == D_INFO:
            self._on_info(p, body)
        elif dtype == D_GO:
            self._on_go(p, body)
        elif dtype == D_DATA:
            self._on_data(p, body)
        elif dtype == D_HANGUP:
            self._on_hangup(p, body)
        elif dtype == D_INTRO:
            self._on_intro(p, body, now)
        elif dtype == D_DECLINE:
            self._on_decline(p)
        elif dtype == D_GAMES_Q:
            self._on_games_q(p, body)
        elif dtype == D_GAMES:
            self._on_games(p, body)
        elif (D_LS_START <= dtype <= D_LS_END or
              dtype in (D_LS_HEALTH, D_LS_MAP, D_LS_SEAT, D_LS_SAVE, D_LS_STOP, D_LS_EDGE, D_LS_LOCAL,
                        D_LS_ACT)) and self.ls:
            self.ls.on_datagram(dtype, p, body)
        elif dtype == D_LT and self.lt:
            self.lt.on_datagram(p, body)
        elif dtype == D_ROOM:
            self.rooms._on_room(p, body)
        elif dtype == D_ROOM_REQ:
            self.rooms._on_req(p, body)
        elif dtype == D_ROOM_NO:
            self.rooms._on_no(p, body)
        elif dtype == D_NOTE:
            self.notes.on_datagram(p, body)
        elif dtype == D_DISC:
            self._on_disc(p, body)
        elif dtype == D_PICK:
            self.versions.on_pick(p, body)
        if p.intro_due and dtype == D_INFO:
            p.intro_due = False         # its first INFO: it holds the session too, and we know its name
            self._introduce(p)
        elif dtype == D_BYE:
            if body[:1] == bytes([BYE_STOPPING]):
                if p.state == "linked":
                    p.state, p.since = "lost", now
                    p.last_rx = now - LOSS_S
                    log.info("%s: its helper is stopping (BYE); kept to relink", p.label())
                    self._peer_ended(p, "its helper stopped")
                return
            p.state, p.since = "gone", now
            log.info("%s hung up (BYE)", p.label())
            self._peer_ended(p, "it hung up")
            self._forget_recent(p.hid)

    @staticmethod
    def _fresh(p, ctr):
        """False for a counter this session has already seen (a replay) or one too old to tell."""
        if ctr > p.rx_max:
            shift = ctr - p.rx_max
            p.rx_mask = ((p.rx_mask << shift) | 1) & ((1 << REPLAY_WINDOW) - 1) if shift < REPLAY_WINDOW else 1
            p.rx_max = ctr
            return True
        d = p.rx_max - ctr
        if d >= REPLAY_WINDOW or (p.rx_mask >> d) & 1:
            return False
        p.rx_mask |= 1 << d
        return True

    # -- strikes and the first-contact cap: packets from addresses with no link only --

    def _known(self, addr):
        """An address we hold a link to, recently held one, or are reaching (a find, an introduction): never struck."""
        return (any(p.addr == addr and p.state != "gone" for p in self.peers.values()) or
                any(c.addr == addr for c in self.cands) or any(v.addr == addr for v in self.vouched) or
                any(r.get("addr") == addr for r in self.recent.values()))

    def _blocked(self, addr, now):
        e = self.strikes.get(addr[0])
        return e is not None and now < e[2]

    def _ignoring(self, addr, now):
        """True (and counted) when addr's IP struck out and addr is not one we know (its IP stays blocked)."""
        if not self.strikes or not self._blocked(addr, now) or self._known(addr):
            return False
        self.stats["blocked"] += 1
        return True

    def _strike(self, addr, now, why, ext_port=None):
        if self._known(addr) or (ext_port and self._loose_candidate(addr, ext_port)):
            return
        ip = addr[0]
        e = self.strikes.get(ip)
        if e is None or (now - e[1] > STRIKE_WINDOW_S and now >= e[2]):
            if e is None and len(self.strikes) >= STRIKE_ADDRS_MAX:
                self._trim_strikes(now)
            self.strikes.pop(ip, None)
            e = self.strikes[ip] = [0, now, 0.0]
        e[0] += 1
        self.stats["struck"] += 1
        if e[0] >= STRIKES_MAX and now >= e[2]:
            e[0], e[1], e[2] = 0, now, now + STRIKE_BLOCK_S
            log.info("%s ignored for %.0f s: %d bad packets (last from port %d: %s)", ip, STRIKE_BLOCK_S,
                     STRIKES_MAX, addr[1], why)

    def _trim_strikes(self, now):
        """The strike table full: one pass down to three quarters (a flood of new IPs scans it once per quarter),
        dropping the expired first, then the oldest, and blocked IPs only when nothing else is left."""
        old, live, blocked = [], [], []
        for ip, x in self.strikes.items():
            (blocked if now < x[2] else old if now - x[1] > STRIKE_WINDOW_S else live).append(ip)
        for ip in itertools.islice(itertools.chain(old, live, blocked),
                                   len(self.strikes) - (STRIKE_ADDRS_MAX - STRIKE_ADDRS_MAX // 4)):
            del self.strikes[ip]

    @staticmethod
    def _rate_ok(q, key, now, window, per_key, total):
        """Room in q (a deque of (when, key)) for one more from key in window: per_key each, total in all."""
        while q and now - q[0][0] >= window:
            q.popleft()
        if len(q) >= total or sum(1 for _, k in q if k == key) >= per_key:
            return False
        q.append((now, key))
        return True

    def _dh_ok(self, addr, now):
        """Room for one more first-contact key agreement from addr's IP (DH_IP_MAX each, DH_GLOBAL_MAX in all)."""
        return self._rate_ok(self.dh_starts, addr[0], now, DH_WINDOW_S, DH_IP_MAX, DH_GLOBAL_MAX)

    def _lan_cand_ok(self, addr, now):
        """Room for one more LAN-lobby candidate from addr's IP (LAN_CAND_IP_MAX each, LAN_CAND_MAX in all)."""
        return self._rate_ok(self.lan_starts, addr[0], now, LAN_CAND_WINDOW_S, LAN_CAND_IP_MAX, LAN_CAND_MAX)

    # -- HELLO: first contact (Diffie-Hellman, only to our find's candidate) or proof of a token we hold --

    def _first_candidate(self, addr, ext_port):
        lan = ipaddress.ip_address(addr[0]).is_private
        for c in self.cands:
            if c.addr == addr or (lan and c.lan_target and c.lan_target == ext_port):
                return c        # the matchmaker's answer, or that helper on our own LAN (one NAT, no hairpin)
        return None

    def _loose_candidate(self, addr, ext_port):
        """A public address whose router rewrote the source port: the one candidate at its IP and claimed port."""
        if _private(addr[0]):
            return None
        hits = [c for c in self.cands if c.addr == (addr[0], ext_port)]
        return hits[0] if len(hits) == 1 else None

    def _pair_key(self, pub, hid):
        shared = pow(pub, self.dh_x, DH_P).to_bytes(DH_LEN, "big")
        return hashlib.sha256(b"sbl2 pair" + shared + min(hid, self.hid) + max(hid, self.hid)).digest()

    def _verify_hello(self, key, hid, head, mac):
        return key is not None and hmac.compare_digest(_mac(key, b"hello", hid, head)[:HELLO_MAC], mac)

    def _vouch_for(self, hid, head, mac):
        now = self.clock()
        for v in self.vouched:
            if now < v.until and v.hid in (None, hid) and self._verify_hello(v.token, hid, head, mac):
                return v
        return None

    def _keeps(self, hid, h, now):
        """First contact and an introduction may reach the same two helpers at once. As with two introductions the lower
        helper id keeps the one it heard first and the other follows, so both end on one key. Only for a moment: the
        other's answer may be lost."""
        return self.hid < hid and h.pending() and now - h.t < HS_KEEP_S

    def _on_hello(self, hid, addr, body, now):
        if len(body) < 22:
            if not self._ignoring(addr, now):
                self._strike(addr, now, "a HELLO too short")
            return
        ver, flags, target, ext_port = struct.unpack(">BBHH", body[:6])
        if target and (self.ext is None or target != self.ext[1]):
            return                      # a LAN broadcast for another helper
        first, reply = flags & HELLO_FIRST, flags & HELLO_REPLY
        n, echo = body[6:14], body[14:22]
        off = 22 + (DH_LEN if first else 0)
        if len(body) != off + HELLO_MAC or n == NO_NONCE:
            if not self._ignoring(addr, now):
                self._strike(addr, now, "a malformed HELLO", ext_port)
            return
        head, mac = body[:off], body[off:]
        p = self.peers.get(hid)
        live = p if p is not None and p.state != "gone" else None
        if self._path_blocked(addr) and not (live and live.state == "linked" and live.addr == addr):
            if live is None or live.state != "linked":
                self._refuse(HOUSE_WHY[self.house_mode()], addr, ext_port)
            return
        if self._house_hold(hid, addr, body, live, now):
            return
        h = self.hs.get(hid)
        keys = self._tokens(hid)
        key = next((k for k in keys if self._verify_hello(k, hid, head, mac)), None)
        authed = key is not None
        key = key or (keys[0] if keys else None)
        if not authed and first:
            cand = self._first_candidate(addr, ext_port)
            if live is not None:
                if cand is not None:
                    self._resolve(live)     # the find reached a player already linked: no second link
                return
            if h is not None and h.vouch is not None and self._keeps(hid, h, now):
                return
            loose = None if cand is not None else self._loose_candidate(addr, ext_port)
            cand = cand or loose
            if cand is None and self._ignoring(addr, now):
                return                      # struck out; a find of ours to it still gets through (cand)
            if cand is None and self._lan_ok(addr, flags, echo):
                if not self._lan_cand_ok(addr, now):
                    self.stats["lan_capped"] += 1
                    self._refuse("LAN first contacts arriving too fast", addr, ext_port)
                    return
                cand = Candidate(addr, now, lobby=True)
                if echo == self.lan_n:
                    cand.n = self.lan_n         # an answer to our announce: it echoes the announce's nonce
                self.cands.append(cand)
            if cand is None:
                self._refuse("first contact, but not from the player our find is reaching", addr, ext_port)
                return
            pub = int.from_bytes(body[22:22 + DH_LEN], "big")
            if not 1 < pub < DH_P - 1:
                self._refuse("bad first-contact key", addr, ext_port)
                self._strike(addr, now, "a bad first-contact key", ext_port)     # struck only from a LAN address
                return
            old = self.firsts.get(hid)
            if (h is None or h.pub != pub) and old is not None and old.pub == pub:
                h = self.hs[hid] = old      # the key is there: no second key agreement
                h.t = now
            elif h is None or h.pub != pub:
                if not self._dh_ok(addr, now):
                    self.stats["dh_capped"] += 1
                    self._refuse("first contacts arriving too fast", addr, ext_port)
                    return
                h = Handshake(self._pair_key(pub, hid), cand.n, pub=pub, until=now + PENDING_S, t=now)
                self.hs[hid] = self.firsts[hid] = h
                h.lan = cand.addr != addr and loose is None
                if loose is not None:
                    log.info("HELLO from %s:%d answers our find's %s:%d (its router rewrote the port)", addr[0],
                             addr[1], cand.addr[0], cand.addr[1])
            key = h.key
            authed = self._verify_hello(key, hid, head, mac)
            if echo != NO_NONCE and not authed:
                self._refuse("first-contact reply that does not match", addr, ext_port)
                self._strike(addr, now, "a first-contact reply that does not match", ext_port)   # as above
                return
        elif not authed:
            was = h.vouch if h is not None and live is None else None
            met = h is not None and h.pub is not None and live is None      # in a first contact with it
            alone = live is None and was is None and self._recent_at(hid, addr)     # it may not have our token
            v = self._vouch_for(hid, head, mac) if key is None or was is not None or met or alone else None
            if was is not None and v is not None and v.addr != was.addr:
                v = None                    # not another introduction of the same helper
            if v is None:
                if not self._ignoring(addr, now):
                    self._refuse("wrong token for %s" % hid.hex()[:8] if keys else "no token we issued or were vouched",
                                 addr, ext_port)
                    self._strike(addr, now, "a HELLO with the wrong token" if keys else "a HELLO with no token of ours",
                                 ext_port)
                return
            if self.clock() < self.hung_up.get(hid, 0):
                self._refuse("introduced, but we hung up on it", addr, ext_port)
                return
            if was is not None and self.hid < hid:
                return      # introduced twice: the lower helper id keeps the first token it hears, the other follows it
            if met and self._keeps(hid, h, now):
                return
            if v.hid is None:
                v.hid, v.next_hello = hid, now + RELINK_FAST_S
            authed, key = True, v.token
            if h is None or h.key != key:
                h = self.hs[hid] = Handshake(key, v.n, vouch=v, until=v.until, t=now)
        if h is None or h.key != key:
            old = self.firsts.get(hid)
            h = self.hs[hid] = old if old is not None and old.key == key else Handshake(key)
        if live is not None and authed and live.sess_nonces == (n, echo):
            if not reply:               # its copy of our session's HELLO went missing
                self._hello(addr, echo, n, key, reply=True)
            if self.find and (self._first_candidate(addr, ext_port) or self._loose_candidate(addr, ext_port)):
                self._resolve(live)
            return
        if authed and echo == h.n:
            self._establish(hid, addr, h, n, ext_port, ver, reply, now)
            return
        self._hello(addr, h.n, n, key, first=h.pub is not None)

    def _establish(self, hid, addr, h, theirs, ext_port, ver, reply, now):
        """hid proved the token on a HELLO answering our nonce: a new session (a new link, or a rekey)."""
        mine = h.n
        lo, hi = (mine, theirs) if self.hid < hid else (theirs, mine)
        sess = _mac(h.key, b"session", lo, hi)
        t = self.house_try.pop(hid, None)
        why = HOUSE_LATE if t is not None and t[3] and _private(addr[0]) else ""
        if self.house_mode() == "auto" and self.ext:
            if why:
                self.house_dead = (self.ext[0], self.wall())    # the next links do not wait for it (saved below)
                log.info("the public address did not answer from inside this house: Saturns here link over the home "
                         "network at once, and it is tried again after %.0f h", HOUSE_RETRY_S / 3600)
            elif addr[0] == self.ext[0] and self.house_dead:
                self.house_dead = None                          # it answers from inside after all
        p = self.peers.get(hid)
        moved = p is not None and p.state != "gone" and _private(p.addr[0]) != _private(addr[0])
        if p is not None and p.state != "gone":
            log.info("%s: new session (its helper restarted, or we did)", p.label())
            if p.state == "lost":
                p.state, p.since = "linked", now
                self._back(p)
        else:
            if self.full():
                log.info("HELLO from %s:%d refused: %d peers already", addr[0], addr[1], MAX_PEERS)
                return
            if p is not None:
                del self.peers[hid]
            p = self.peers[hid] = Peer(self._new_idx(), hid, addr, now, h.key)
            p.ext_port = ext_port       # _lobby_linked compares it
            r = self.recent.get(hid)
            if h.pub is not None:
                p.found = p.intro_due = True
                p.gen = self.gen if self.find else 0
                if r is not None:
                    log.info("first contact again from %s: its old token and played mark are dropped", hid.hex()[:8])
                log.info("linked to %s (helper ver %d%s)", p.label(), ver, ", via LAN broadcast" if h.lan else "")
                self._resolve(p)
                self._lobby_linked(p)
            elif h.vouch is not None:
                p.vouched_by, p.name = h.vouch.by, h.vouch.name
                self.adopt_name(p, h.vouch.name)
                self.lan_tries.pop(h.vouch.addr[1], None)
                by = self.peers.get(h.vouch.by)
                log.info("introduced link to %s (vouched for by %s)", p.label(), by.label() if by else h.vouch.by.hex())
            else:
                if r is not None:
                    p.name, p.played = r["name"], r["played"]
                self.stats["relinks"] += 1
                log.info("relinked to recent peer %s (helper ver %d%s)", p.label(), ver,
                         "; played with before" if p.played else "")
        at = (addr, h.vouch.addr if h.vouch is not None else addr)      # its router may have changed the port
        self.vouched = [v for v in self.vouched if v.hid != hid and v.addr not in at]
        p.sess, p.sess_nonces, p.ver = sess, (theirs, mine), ver
        p.tx_ctr = p.rx_max = p.rx_mask = p.rx_ctr = 0
        p.room_ctr = None
        p.addr, p.last_rx, p.ext_port, p.house_why = addr, now, ext_port, why
        if moved and self._household_peer(p):
            log.info(self._house_line(p))
        self.firsts.pop(hid, None)
        self.hs[hid] = Handshake(h.key)  # a fresh nonce: a replay of this exchange proves nothing
        self._save_later()
        if not reply:
            self._hello(addr, mine, theirs, h.key, reply=True)
        self._info(p)

    # -- introductions (design 3): only players we have played with, only to a newcomer our find reached --

    def mark_played(self, p):
        if not p.played:
            p.played = True
            log.info("played with %s: it may now be introduced to newcomers", p.label())
            self._save_later()

    def _introduce(self, n):
        """An older helper (no member list) is introduced the version 5 way: to the players we played with."""
        if n.members is not None:
            return
        friends = [q for q in self.listed() if q is not n and q.played and q.state == "linked" and q.sess]
        for q in friends[:MAX_PEERS - 1]:
            if not self._intro_pair(n, q):
                continue
            log.info("introduced %s to %s (played with them), and them to it", n.label(), q.label())

    def _intro_addr(self, to, about):
        """Where to reaches about, or None while we cannot say."""
        addr = about.addr
        if _private(addr[0]) and not _private(to.addr[0]):
            if not (self.ext and about.ext_port):
                return None
            addr = (self.ext[0], about.ext_port)    # a helper on our LAN, as the outside reaches it
        elif about.ext_port and addr[0] == about.ext_ip:
            addr = (addr[0], about.ext_port)        # not the port its router gave its packets to us; its claim: port only
        return addr

    def _intro_pair(self, a, b):
        """Introduce a and b to each other; nothing is sent unless both halves can be (half is a 30 s dead end)."""
        if self._intro_addr(a, b) is None or self._intro_addr(b, a) is None:
            return False
        token = os.urandom(TOKEN_LEN)
        self._send_intro(a, b, token)
        self._send_intro(b, a, token)
        return True

    def _send_intro(self, to, about, token):
        addr = self._intro_addr(to, about)
        if addr is None:
            return False
        salt = os.urandom(8)
        pad = _mac(to.sess, b"intro", salt)
        nm = self.shown_name(about).encode("ascii", "replace")[:12]
        body = (salt + bytes(a ^ b for a, b in zip(token, pad)) + socket.inet_aton(addr[0]) +
                struct.pack(">H", addr[1]) + bytes([len(nm)]) + nm)
        for _ in range(3):
            self._send(D_INTRO, body, to)
        self.stats["intro_tx"] += 1
        return True

    def _on_intro(self, p, body, now):
        if len(body) < 47 or self.out_of_lobby():
            return
        if not (p.members is not None or p.played or (p.found and now - p.since < INTRO_WINDOW_S)):
            log.info("introduction from %s ignored: not a player we have played with", p.label())
            return
        pad = _mac(p.sess, b"intro", body[:8])
        token = bytes(a ^ b for a, b in zip(body[8:40], pad))
        addr = (socket.inet_ntoa(body[40:44]), struct.unpack(">H", body[44:46])[0])
        name, _ = _lenstr(body, 46, 12)
        if name is None or any(v.token == token for v in self.vouched):
            return
        if not _helper_addr(addr) or addr in (tuple(self.ext or ()), self._bound()):
            if self._log_once(("intro to", addr), now, INTRO_LOG_S):
                log.info("introduction from %s to %s:%d ignored: no helper's address", p.label(), addr[0], addr[1])
            return
        if self.house_mode() == "internet" and _private(addr[0]):
            if self._log_once(("intro to", addr), now, INTRO_LOG_S):
                log.info("introduction from %s to %s:%d ignored: %s", p.label(), addr[0], addr[1],
                         HOUSE_WHY["internet"])
            return
        owner = next((q for q in self.peers.values() if q.addr == addr and q.state == "linked"), None)
        if owner is not None:
            key = ("intro of " + _shown(name), addr)        # two helpers behind one public address on one port
            shown = _shown(name).upper()
            same = owner.name and (shown == owner.name.upper() or shown.startswith(owner.name.upper() + "-"))
            if not same and self._log_once(key, now, INTRO_LOG_S):               # re-sent: once
                log.info("introduction of %s at %s:%d ignored: that address is already %s's (two helpers behind one "
                         "public address on one UDP port? give one its own --udp-port and forward it)",
                         _shown(name), addr[0], addr[1], owner.label())
            return
        if self.full():
            log.info("introduction from %s to %s ignored: %d peers already", p.label(), _shown(name), MAX_PEERS)
            return
        p.intros = [t for t in p.intros if now - t < VOUCH_S]
        if len(p.intros) >= INTROS_PER_PEER:
            if self._log_once(("intros from", p.hid), now, INTRO_LOG_S):
                log.info("introductions from %s ignored: %d in %.0f s", p.label(), INTROS_PER_PEER, VOUCH_S)
            return
        p.intros.append(now)
        self.stats["intro_rx"] += 1
        self.vouched = [v for v in self.vouched if now < v.until][-(MAX_PEERS - 1):] + [
            Vouch(token, addr, _shown(name), p.hid, now)]
        log.info("%s introduced %s at %s:%d", p.label(), _shown(name), addr[0], addr[1])
        self.cands = [c for c in self.cands if not (c.lobby and c.addr == addr)]
        if self.phase == "look" and self.look_cand == addr:
            self.look_cand, self.look_next = None, now      # a member after all: the look goes on past it

    def _bound(self):
        try:
            return tuple(self.udp.getsockname()[:2])
        except OSError:
            return None

    def _new_idx(self):
        used = {p.idx for p in self.peers.values()}
        while self.next_idx in used or self.next_idx in (0, 0xFF):
            self.next_idx = self.next_idx % 254 + 1
        idx = self.next_idx
        self.next_idx = idx % 254 + 1
        return idx

    def _on_info(self, p, body):
        if len(body) < 13:
            return
        _seq, where, game, epoch = struct.unpack(">IBII", body[:13])
        name, off = _lenstr(body, 13, 12)
        title, off = _lenstr(body, off, TITLE_MAX)
        if name is None or title is None:
            return
        n = body[off] if off < len(body) else 0
        if off + 1 + 8 * n > len(body):
            return
        ready = {bytes(body[off + 1 + 8 * i:off + 9 + 8 * i]) for i in range(n)}
        off += 1 + 8 * n
        partner = bytes(body[off:off + 8]) if off + 8 <= len(body) else NO_HID
        pick = struct.unpack(">I", body[off + 8:off + 12])[0] if off + 12 <= len(body) else 0
        off += 12
        if off + 25 <= len(body):
            lflags, absent = body[off], struct.unpack(">H", body[off + 1:off + 3])[0]
            ext_ip = socket.inet_ntoa(body[off + 3:off + 7])
            ask = bytes(body[off + 7:off + 15])
            want, want_t, ggen = struct.unpack(">IIB", body[off + 15:off + 24])
            m = body[off + 24]
            if off + 25 + 8 * m > len(body):
                return
            house = self._household_peer(p)
            p.members = {bytes(body[off + 25 + 8 * i:off + 33 + 8 * i]) for i in range(m)}
            at = off + 25 + 8 * m
            if at + 10 <= len(body):    # its stamp, our echoed one and its hold: a round trip
                now = self.clock()
                theirs, echo, hold = struct.unpack(">IIH", body[at:at + 10])
                p.echo, p.echo_at = theirs, now
                x = (self._ms(now) - echo - hold) & 0xFFFFFFFF
                if echo and x < 60000:
                    p.rtt = x / 1000.0 if p.rtt is None else 0.8 * p.rtt + 0.2 * x / 1000.0
                    p.rtt_samples.append((now, x / 1000.0))
            p.xflags = body[at + 10] if at + 11 <= len(body) else 0
            ext_port = struct.unpack(">H", body[at + 11:at + 13])[0] if at + 13 <= len(body) else 0
            p.ext_port = ext_port or p.ext_port
            p.conn = body[at + 13] if at + 14 <= len(body) else 0
            p.line_ms = body[at + 14] * 4 if at + 15 <= len(body) else 0
            p.lflags, p.absent = lflags, absent
            p.ext_ip = ext_ip if ext_ip != "0.0.0.0" else None
            if p.ext_ip != p.addr[0] and _global(p.addr[0]):
                p.ext_ip = None         # only a claim: from outside it is the address we see, or nobody's
            if not house and self._household_peer(p):
                log.info(self._house_line(p))
            p.ask = ask if ask != NO_HID else None
            p.want, p.want_t, p.games_gen = want, want_t, ggen
        else:                           # an older helper: its ready_for is its READY in its own game
            p.members, p.lflags, p.absent, p.ext_ip, p.xflags, p.conn, p.line_ms = None, 0, ABSENT_NEVER, None, 0, 0, 0
            p.ask = self.hid if self.hid in ready else (next(iter(ready)) if ready else None)
            p.want = game if self.hid in ready else 0
        r = self.rooms.room_of(p.hid) if p.xflags & X_NO_MEMORY else None
        # one that comes this soon after a pick may still speak of the game before
        p.small_for = r.game if r is not None and self.clock() - r.game_t >= INFO_S else 0
        if p.ask != self.hid:
            p.hide_ask = False
        self.stats["info_rx"] += 1
        name, title = _shown(name), _shown(title)
        they = self.hid in ready
        if (name, where, game, title, partner, they, pick) != (p.name, p.where, p.game, p.title, p.partner,
                                                               self.hid in p.ready_for, p.pick):
            what = {W_CONNECTING: "connecting", W_SWITCHBOARD: "in the switchboard" if game else "in a menu",
                    W_AWAY: "away",
                    W_PLAYING: "playing with us" if partner == self.hid else "playing with someone else"}
            log.info("%s: %s %s %08X %r%s%s", p.label(), name, what.get(where, where), game, title,
                     "; picked %08X" % pick if pick else "", "; ready to start with us" if they else "")
        if where == W_PLAYING and p.where == W_SWITCHBOARD and game == p.game:
            p.play_t = self.clock()
        p.name, p.where, p.game, p.title, p.pick = name, where, game, title, pick
        self._note_play(p.hid, where)
        p.ready_for, p.epoch, p.partner = ready, epoch, partner
        pt = self.patch
        if pt and pt.hid == p.hid:
            if where == W_PLAYING and partner == self.hid:
                pt.peer_joined = True
                if pt.active:
                    self.mark_played(p)
            elif pt.peer_joined and pt.held_since is not None:
                self._end_held("it left the game")
            elif pt.peer_joined and pt.active and not pt.peer_left:
                pt.peer_left = True
                self.on_game_over(pt.game, "%s left the game" % p.label())
        if pt and not pt.active and pt.hid == p.hid and not self._they_ready(p):
            self.end_patch("it is no longer ready")
        self._adopt_want(p)
        if (p.members is not None and not p.lflags & L_PLAIN and p.games_have != p.games_gen and
                self.clock() - p.games_asked > GAMES_ASK_S):
            p.games_asked = self.clock()
            self._send(D_GAMES_Q, bytes([p.games_gen & 0xFF]), p)
        if p.lflags & L_PLAIN:
            p.games, p.games_have = None, p.games_gen
        self._update_ready()
        self._try_match()

    # -- game lists between peers: the online folder's, asked for when INFO shows a new one --

    def _on_games_q(self, p, body):
        if self.clock() - p.games_answered < GAMES_ANSWER_S:
            return
        gen, games, plain = self.games_source()
        if plain:
            return                      # no list now: not an empty one
        p.games_answered = self.clock()
        for start in range(0, max(1, len(games)), GAMES_ROWS):
            part = games[start:start + GAMES_ROWS]
            rows = b"".join(struct.pack(">I", g) + _pack_str(t, TITLE_MAX) for g, t in part)
            self._send(D_GAMES, struct.pack(">BHHB", gen & 0xFF, len(games), start, len(part)) + rows, p)

    def _on_games(self, p, body):
        if len(body) < 6:
            return
        gen, total, start, n = struct.unpack(">BHHB", body[:6])
        off, part = 6, []
        for _ in range(n):
            if off + 5 > len(body):
                return
            g = struct.unpack(">I", body[off:off + 4])[0]
            t, off = _lenstr(body, off + 4, TITLE_MAX)
            if t is None:
                return
            part.append((g, _shown(t)))
        if p.games_part.get("gen") != gen:
            p.games_part = {"gen": gen}
        p.games_part[start] = part
        got = sum(len(v) for k, v in p.games_part.items() if k != "gen")
        if got >= total:
            p.games = {g: t for k, v in p.games_part.items() if k != "gen" for g, t in v}
            p.games_have, p.games_part = gen, {}
            log.info("%s: %d game%s in its online folder", p.label(), len(p.games), "" if len(p.games) == 1 else "s")

    # -- ready, the match latch (design 4, decision 4) and the relay --

    def _peer_by_idx(self, idx):
        for p in self.peers.values():
            if p.idx == idx and p.state != "gone":
                return p
        return None

    def ready(self, idx, game):
        """A Saturn before version 5: ask p and pick our current game in one step. 0, or the E_ code."""
        p = self._peer_by_idx(idx)
        if p is None or p.state != "linked":
            return E_NO_PEER
        if game != self.local["game"]:
            return E_OTHER_GAME
        if self.patch:
            return E_BUSY
        if self.ask != p.hid or self.want != game:
            self.ask = p.hid
            self.want, self.want_until, self.want_launch, self.want_pick = game, None, False, False
            log.info("READY for %s in %08X", p.label(), game)
            self._update_ready()
            self._info_all()
        self._try_match()
        return 0

    def unready(self):
        if self.patch:
            return E_BUSY
        if self.ask is not None:
            log.info("ask cancelled")
        self._set_ask(None, None)
        self.clear_ready("UNREADY")
        return 0

    def clear_ready(self, why, forget=False):
        """A pending start ends (MY_GAME, HELLO, UNREADY, call end); forget: the ask and pick go too (a Saturn
        before version 5, whose READY was for one game)."""
        if self.patch and not self.patch.active:
            self.end_patch(why)
        if forget and (self.ask or self.want):
            log.info("ready cleared (%s)", why)
            self.ask, self.want, self.want_until, self.want_launch = None, 0, None, False
        elif self.ready_for is not None:
            log.info("ready cleared (%s)", why)
        self.ready_for = None
        self.go_sent = None
        self.epoch += 1
        self._update_ready(quiet=True)
        self._info_all()

    def _they_ready(self, p):
        """p chose to start its game with us, or is already in that game with us."""
        if p.state != "linked":
            return False
        return (p.where == W_SWITCHBOARD and self.hid in p.ready_for) or (p.where == W_PLAYING and p.partner == self.hid)

    def _go_body(self, game, mine, theirs, nonce):
        return struct.pack(">IIII", game, mine, theirs, nonce)

    def _send_go(self, p, body, reply=False):
        self._send(D_GO, body + bytes([GO_REPLY if reply else 0]), p)
        self.stats["go_tx"] += 1

    def _try_match(self):
        if self.patch or self.ready_for is None or self.local["where"] != W_SWITCHBOARD:
            return
        p = self.peers.get(self.ready_for)
        game = self.local["game"]
        if p is None or not self._they_ready(p) or p.game != game:
            self.go_sent = None
            return
        key = (p.hid, game, self.epoch, p.epoch)
        now = self.clock()
        if self.go_sent is None or self.go_sent[0] != key:
            self.go_sent = [key, struct.unpack(">I", os.urandom(4))[0] | 1, now]
        if now >= self.go_sent[2]:
            self.go_sent[2] = now + GO_RESEND_S
            self._send_go(p, self._go_body(game, self.epoch, p.epoch, self.go_sent[1]))
        g = p.go
        if g and g[0] == game and g[2] == self.epoch and g[1] == p.epoch:
            self._commit(p, game, self.go_sent[1], g[3])

    def _commit(self, p, game, mine, theirs):
        master = (mine, self.hid) > (theirs, p.hid)
        seed = mine if master else theirs
        body = self._go_body(game, self.epoch, p.epoch, mine)
        self.patch = Patch(p.hid, p.idx, p.name, game, master, seed, (mine ^ theirs) or 1, body)
        self.patch.theirs = theirs
        self.go_sent = None
        self._send_go(p, body)
        log.info("match with %s in %08X: %s, seed %08X, relay %08X; START waits for our Saturn's POLL", p.label(),
                 game, "master" if master else "slave", seed, self.patch.pid)

    def _on_go(self, p, body):
        if len(body) < 16:
            return
        g = struct.unpack(">IIII", body[:16])
        pt = self.patch
        if pt and pt.hid == p.hid:
            if g[3] == pt.theirs and not body[16:17] == bytes([GO_REPLY]):
                self._send_go(p, pt.my_go, reply=True)  # it has not seen ours yet; a reply is never answered
            return
        p.go = g
        self._try_match()

    def start_body(self):
        """START for our Saturn's POLL while a match waits for its GO, else None."""
        pt = self.patch
        if not pt or pt.active:
            return None
        nm = pt.name.encode("ascii", "replace")[:12]
        return struct.pack(">BIBI", pt.idx, pt.game, int(pt.master), pt.seed) + nm + bytes(12 - len(nm))

    def go(self, idx, game):
        pt = self.patch
        if not pt or pt.active or pt.idx != idx or pt.game != game or pt.hid not in self.peers:
            return False
        pt.active = True
        self.ready_for = None
        p = self.peers[pt.hid]
        self.want_done_t = max(self.want_t, p.want_t, self.want_done_t)
        self.want, self.want_until, self.want_launch = 0, None, False      # the pick is used up
        if pt.peer_joined:
            self.mark_played(self.peers[pt.hid])
        log.info("relay %08X to %s begins (our Saturn's GO)", pt.pid, self.peers[pt.hid].label())
        self.set_local(where=W_PLAYING, partner=pt.hid)
        return True

    def flush_early(self):
        pt = self.patch
        if pt and pt.active and pt.early:
            data, pt.early = bytes(pt.early), bytearray()
            if not self.deliver(data):
                pt.dropped += len(data)

    def relay_out(self, data):
        """Our Saturn's bytes to the patched peer; dropped (and counted) when there is none."""
        pt = self.patch
        p = self.peers.get(pt.hid) if pt and pt.active else None
        if p is None or p.state == "gone":
            self.stats["relay_dropped"] = self.stats.get("relay_dropped", 0) + len(data)
            return
        for i in range(0, len(data), DATA_CHUNK):
            chunk = bytes(data[i:i + DATA_CHUNK])
            pt.hist.appendleft((pt.tx_seq, chunk))
            pt.tx_seq += 1
            pt.tx_bytes += len(chunk)
            body = struct.pack(">I", pt.pid) + b"".join(struct.pack(">IH", q, len(c)) + c for q, c in pt.hist)
            for _ in range(2):
                self._send(D_DATA, body, p)
            self.stats["data_tx"] += 2

    def _on_data(self, p, body):
        if len(body) < 4:
            return
        pid = struct.unpack(">I", body[:4])[0]
        entries, off = [], 4
        while off + 6 <= len(body):
            q, n = struct.unpack(">IH", body[off:off + 6])
            if off + 6 + n > len(body):
                break
            entries.append((q, bytes(body[off + 6:off + 6 + n])))
            off += 6 + n
        pt = self.patch if self.patch and self.patch.pid == pid and self.patch.hid == p.hid else None
        old = self.done.get(pid) if pt is None else None
        if old is not None and old.hid != p.hid:
            old = None
        target = pt or old
        if target is None:
            self.stats["ignored"] += 1
            return
        self.stats["data_rx"] += 1
        for q, payload in sorted(entries):
            if q < target.rx_next:
                continue
            target.lost += q - target.rx_next
            target.rx_next = q + 1
            if old is not None:
                old.late += len(payload)
                old.last_late = self.clock()
            elif pt.active:
                pt.rx_bytes += len(payload)
                if not self.deliver(payload):
                    pt.dropped += len(payload)
            elif len(pt.early) + len(payload) <= EARLY_MAX:
                pt.rx_bytes += len(payload)
                pt.early += payload
            else:
                pt.dropped += len(payload)

    def end_patch(self, why):
        """Ends the relay (or the pending start); returns its game, or 0."""
        pt, self.patch = self.patch, None
        if pt is None:
            return 0
        p = self.peers.get(pt.hid)
        log.info("relay %08X to %s ended (%s): %s", pt.pid, p.label() if p else pt.name, why, pt.summary())
        self.done[pt.pid] = pt
        while len(self.done) > DONE_KEEP:
            self.done.popitem(last=False)
        if pt.active:
            self.local["partner"] = NO_HID
            self._info_all()
            self.on_game_over(pt.game, why)
        return pt.game

    def hold_patch(self, why, tell=True, hang_up=False, lost=False):
        """Our Saturn's call is down mid-game: keep the relay for the game's redial. tell: the peer mirrors it."""
        pt = self.patch
        if not pt or not pt.active or pt.held_since is not None:
            return
        pt.held_since = self.clock()
        if tell:
            pt.drops += 1
            pt.lost_drop = lost
            self._send_hangup(pt)
        log.info("relay %08X held (%s): waiting up to %.0fs for the game to call back", pt.pid, why, HELD_S)
        if hang_up:
            self.hangup()

    def _send_hangup(self, pt):
        p = self.peers.get(pt.hid)
        if p and p.state != "gone":
            for _ in range(3):
                self._send(D_HANGUP, struct.pack(">IHB", pt.pid, pt.drops, int(pt.lost_drop)), p)

    def resume_patch(self):
        """A new local call while the relay is live: the game's redial. Returns the game."""
        pt = self.patch
        if not pt or not pt.active:
            return 0
        p = self.peers.get(pt.hid)
        held = " after %.1fs" % (self.clock() - pt.held_since) if pt.held_since is not None else ""
        pt.held_since = None
        pt.resumes += 1
        log.info("relay %08X to %s: the game called back%s; relay resumed (call-back %d)", pt.pid,
                 p.label() if p else pt.name, held, pt.resumes)
        return pt.game

    def _on_hangup(self, p, body):
        if len(body) < 7:
            return
        pid, n, lost = struct.unpack(">IHB", body[:7])
        pt = self.patch
        if not pt or not pt.active or pt.pid != pid or pt.hid != p.hid or n <= pt.peer_drops:
            return
        pt.peer_drops = n
        if lost and pt.lost_drop:
            pt.lost_drop = False
            log.info("relay %08X: %s dropped its call for the same silence; ours is already down", pid, p.label())
            return
        log.info("relay %08X: %s's call dropped (%d); dropping ours so both games redial", pid, p.label(), n)
        self.hold_patch("its call dropped", tell=False, hang_up=True)

    def _back(self, p):
        pt = self.patch
        if pt and pt.active and pt.hid == p.hid and pt.drops:
            self._send_hangup(pt)       # it may have missed our call dropping while it was lost

    def _end_held(self, why):
        held = self.patch is not None and self.patch.held_since is not None
        self.end_patch(why)
        if held:
            self.set_local(where=W_AWAY, partner=NO_HID)

    def _peer_ended(self, p, why):
        if self.patch and self.patch.hid == p.hid:
            self.end_patch(why)
        if self.ask == p.hid:
            self.ask, self.want, self.want_until, self.want_launch = None, 0, None, False
        if self.ready_for == p.hid:
            self.clear_ready(why)

    def tick(self):
        now = self.clock()
        try:
            self._lobby(now)
        finally:                        # a fault in the lobby does not stop a game: its frames go out here
            if self.ls:
                self.ls.tick()
        for pt in self.done.values():
            if pt.late != pt.late_logged and now - pt.last_late > 2.0:
                pt.late_logged = pt.late
                log.info("relay %08X: %d B arrived from the peer after it ended", pt.pid, pt.late)
        if (self.unsaved or now >= self.next_save) and not (self.ls and self.ls.active):    # its fsync would hold up a game
            self.next_save = now + SAVE_S
            if self.unsaved or any(p.state == "linked" for p in self.peers.values()):
                self._save_state()

    def _lobby(self, now):
        self.discs.tick(now)
        self._house_tick(now)
        for c in list(self.cands):
            if now >= c.deadline:
                self.cands.remove(c)
                why = HOUSE_WHY[self.house_mode()] if c.lan_target or self._path_blocked(c.addr) else ""
                log.info("candidate %s:%d did not answer HELLO in %.0fs: %s", c.addr[0], c.addr[1], CANDIDATE_S,
                         why or "not a switchboard")
                if c.lobby:
                    if self.look_cand == c.addr:
                        self.look_cand = None   # a dead helper's entry: look again
                    continue
                if self.find and not self.cands:
                    f = self.find
                    self.find = None
                    log.info("FIND ended: nobody answered")
                    self.flags = (self.flags & ~(F_FINDING | F_RESULTS)) | F_FIND_NONE
                    if f.role != ROLE_DIRECT and self.ext:
                        threading.Thread(target=self._deregister, args=(f.room, self.ext[0]), daemon=True).start()
                continue
            if now >= c.next_hello:
                c.next_hello = now + HELLO_S
                if not self._path_blocked(c.addr):
                    self._hello(c.addr, c.n, first=True)
                if c.lan_target and self.house_mode() != "internet":
                    if not self._house_early(c.since, now):
                        self._lan_hello(c.lan_target, c.n, first=True)
        for v in list(self.vouched):
            if now >= v.until:
                self.vouched.remove(v)
                log.info("introduction to %s at %s:%d ended: no link in %.0fs", v.name, v.addr[0], v.addr[1], VOUCH_S)
            elif now >= v.next_hello:
                v.next_hello = now + (HELLO_S if v.hid is None else RELINK_FAST_S)      # heard: an answer was lost
                if not self._path_blocked(v.addr):
                    self._hello(v.addr, v.n, key=v.token)
                if v.hid is None and self.ext and v.addr[0] == self.ext[0] and self.house_mode() != "internet":
                    if not self._house_early(v.until - VOUCH_S, now):
                        self._vouch_lan(v, now)     # one household: our router may not hairpin
        for hs in (self.hs, self.firsts):
            for hid, h in list(hs.items()):
                if h.until is not None and now >= h.until:
                    del hs[hid]
        if self.refused_lines[2]:
            self._refused_window(now)   # the refused-HELLO lines not logged, once their window ends
        for p in list(self.peers.values()):
            if p.state == "linked" and now - p.last_rx > LOSS_S:
                p.state, p.since, self.chores_t = "lost", now, 0.0
                log.info("lost %s: silent for %.1fs", p.label(), now - p.last_rx)
                self._save_later()
                if self.patch and self.patch.active and self.patch.hid == p.hid:
                    self.hold_patch("peer lost", hang_up=True, lost=True)
                    if self.ready_for == p.hid:
                        self.clear_ready("peer lost")
                else:
                    self._peer_ended(p, "peer lost")
            elif p.state == "lost" and now - p.since > LOST_KEEP_S:
                if self.patch and self.patch.hid == p.hid:
                    self._end_held("peer forgotten")
                del self.peers[p.hid]
                log.info("forgot %s", p.label())
                continue
            elif p.state == "gone" and now - p.since > GONE_KEEP_S:
                del self.peers[p.hid]
                continue
            if p.state != "gone" and now >= p.next_info:
                if p.state == "linked" and not p.rx_max and p.sess_nonces:      # our last HELLO may be lost: again
                    self._hello(p.addr, p.sess_nonces[1], p.sess_nonces[0], p.token, reply=True)
                self._info(p)
        pt = self.patch
        if pt and pt.held_since is not None and now - pt.held_since > HELD_S:
            self._end_held("the game did not call back")
        if self.want and self.want_until is not None and now >= self.want_until:
            log.info("pick %08X expired: both systems did not reach it in %.0f s", self.want, WANT_S)
            self.want, self.want_until, self.want_launch = 0, None, False
            self._update_ready()
        if self.returning and now >= self.returning_until:
            self.set_returning(False)
        if now >= self.chores_t or not self._game_runs():
            self.chores_t = now + CHORES_S
            self._chores(now)
        self._try_match()

    def _game_runs(self):
        """Our Saturn is in a lockstep game that nobody is starting or stopping."""
        ls, r = self.ls, self.rooms.room()
        return ls is not None and ls.sid is not None and ls.active and ls.stop is None and \
            (r is None or r.phase == PH_PLAYING)

    def _chores(self, now):
        """What looks only at the clock and at lists. In a running game it waits CHORES_S, so whatever else it must
        answer at once sets chores_t to 0."""
        self._relink(now)
        self._lobby_tick(now)
        self._mesh(now)
        self._note_lists(now)
        self.rooms.tick(now)
        self._warn_out_of_date()

    def _vouch_lan(self, v, now):
        if now < v.lan_next or v.lan_rounds >= LAN_HELLO_ROUNDS:
            return
        port = v.addr[1]
        if self.lan_tries.get(port, 0) >= LAN_HELLO_MAX:
            return
        busy = [w for w in self.vouched if w is not v and w.hid is None and w.lan_rounds and now < w.lan_next]
        if not v.lan_rounds and len(busy) >= LAN_HELLO_TARGETS:
            return
        v.lan_next, v.lan_rounds = now + LAN_HELLO_S, v.lan_rounds + 1
        if len(self.lan_tries) >= 4 * MAX_PEERS and port not in self.lan_tries:
            self.lan_tries.clear()
        self.lan_tries[port] = self.lan_tries.get(port, 0) + 1
        self._lan_hello(port, v.n, key=v.token)

    def _lan_hello(self, target, n, key=None, first=False):
        """HELLO broadcast on our LAN for the helper whose public port is target (its LAN port may differ)."""
        for port in set(self.lan_ports) | set(self.broadcast_ports) | {target}:
            self._hello((self.lan_addr, port), n, key=key, first=first, target=target)

    def _relink(self, now):
        """HELLO to recent peers we hold no link to (a restart on either side), as the matchmaker's answer would."""
        if self.full():
            return
        held = {p.addr: p for p in self.peers.values() if p.state == "linked"}
        taken = set(held) | {(a[0], p.ext_port) for a, p in held.items()}
        for hid, r in list(self.recent.items()):
            p = self.peers.get(hid)
            if (p is not None and p.state == "linked") or not self._is_recent(hid):
                continue
            addr = p.addr if p is not None else r["addr"]
            real = (addr[0], p.ext_port if p is not None else r.get("ext_port", 0))
            if not real[1] or real == addr or real in taken or _private(addr[0]):
                real = None             # else its forwarded port: its router may have dropped the one it rewrote to
            if addr in held and real is None:
                log.info("recent peer %s forgotten: %s holds its address %s:%d now", hid.hex()[:8],
                         held[addr].label(), addr[0], addr[1])
                self._forget_recent(hid)
                continue
            if self._path_blocked(addr):
                continue
            if now < self.relink_next.get(hid, 0):
                continue
            fast = now - self.started < RELINK_FAST_FOR or (p is not None and now - p.since < RELINK_FAST_FOR)
            self.relink_next[hid] = now + (RELINK_FAST_S if fast else RELINK_SLOW_S)
            h = self.hs.get(hid)
            if h is not None and h.vouch is not None:
                continue                    # an introduction's exchange with it is under way
            if h is None or h.key != r["token"]:
                h = self.hs[hid] = Handshake(r["token"])
            if (_lan(addr[0]) and self.house_mode() == "auto" and self._house_ip() is None and self.stun_host and
                    self.house_stun is None and not self.mm_busy and not self._house_inside()):
                self.house_stun = now       # Automatic: our public address first, and we do not know it yet
                self._mm_issue("stun")
            if _lan(addr[0]) and self._house_first(now):
                # Automatic: a helper last linked on our LAN is called at our public address first, on its
                # forwarded port (an older state file has none: the port it has at home)
                t = self.house_try.setdefault(hid, [now, None, None, False])
                ip, port = self._house_ip(), (p.ext_port if p is not None else r.get("ext_port", 0)) or addr[1]
                if ip is not None and (ip, port) not in taken:
                    t[3] = True
                    self._hello((ip, port), h.n, key=h.key)
                if now - t[0] < HOUSE_PUBLIC_S:
                    self.relink_next[hid] = min(self.relink_next[hid], t[0] + HOUSE_PUBLIC_S)
                    continue
            if addr not in held:
                self._hello(addr, h.n, key=h.key)
            if real:
                self._hello(real, h.n, key=h.key)
                if self._log_once(("relink", hid), now, INTRO_LOG_S):
                    log.info("recent peer %s at %s:%d is called at %s:%d too (its forwarded port)",
                             hid.hex()[:8], addr[0], addr[1], real[0], real[1])

    def _deregister(self, room, ip):
        try:
            self._mm().timeout(room, ip)
            log.info("matchmaker timeout room %s (deregistered)", room)
        except Exception as e:
            log.info("matchmaker timeout room %s failed: %s", room, e)

    # -- the lobby (design 3): look once, then wait in the room so newcomers find us; never while away --

    def set_present(self, present):
        """Our Saturn is (or is no longer) on the helper call and in the switchboard or a relayed game."""
        if present == self.present:
            return
        now = self.clock()
        self.present = present
        if present:
            self.ever_present, self.absent_since, self.gone_left = True, None, False
            self.reconnecting = self.saturn_bye = False
        else:
            self.absent_since, self.hold_said = now, False
            self.reconnecting = not (self.saturn_bye or self.loading or self.returning)
        self.chores_t = 0.0
        log.info("our Saturn is %s", "here" if present else "away")
        self._update_ready(quiet=True)
        self._info_all()

    def held_away(self):
        """Our Saturn's call dropped unexpectedly and we are still in its room: held for it to call back."""
        return self.reconnecting and not self.present and self.rooms.mine is not None

    def away_hold_s(self):
        """How long our away Saturn keeps its room, seat and place in the lobby."""
        return LOAD_HOLD_S if self.loading or self.returning or (self.held_away() and self.slow_back) else GONE_LEAVE_S

    def away_said(self):
        """Held away and silent past RECONNECT_SAY_S: told to peers, left out of starts and of the host's place."""
        return (self.held_away() and self.absent_since is not None and
                self.clock() - self.absent_since >= RECONNECT_SAY_S)

    def set_returning(self, on):
        if on:
            self.returning_until = self.clock() + LOAD_HOLD_S
        if on != self.returning:
            self.returning = on
            log.info("our Saturn %s", "left its game for the room: room, seat and lobby held %.0f s" % LOAD_HOLD_S
                     if on else "is back from its game")
            self._info_all()

    def touch(self):
        self.last_touch = self.clock()
        if self.idle_left:
            self.idle_left = False
            log.info("our Saturn was touched: back to the lobby")

    def set_online(self, on):
        if on == self.online:
            return
        self.online = on
        if on:
            self.idle_left = self.gone_left = False
        log.info("the player went %s", "online" if on else "offline")

    def _playing(self):
        return bool(self.patch and self.patch.active)

    def join_lobby(self):
        self.in_lobby, self.heal_at, self.need_heal = True, None, None
        self.merge_at, self.merge_step, self.alone_n = None, 0, 0
        self.lan_n, self.lan_since, self.lan_next = os.urandom(8), self.clock(), self.clock()
        log.info("joining the lobby in room %s", self.room)
        self._start_look("join")
        self._info_all()

    def _start_look(self, kind, status=True):
        """match until we reach a helper we are not linked to. A waiting entry is read first and not timed out:
        a timeout is per address and would erase a household member's entry, which this look may be meant to find;
        if ours is the oldest, match hands us ourselves and we skip past it."""
        self.phase, self.look_kind, self.look_cand = "look", kind, None
        self.look_tries = self.look_nobody = 0
        self.look_out = self.look_own = False
        self.look_next = self.clock()
        if self.entry and status:
            self.mm_plan = ["status"]

    def leave_lobby(self, why):
        """Hang up on every lobby link (household links stay: they carry the stock-session guard)."""
        self.in_lobby, self.phase, self.look_cand, self.heal_at = False, None, None, None
        self.merge_at, self.merge_step = None, 0
        self.rooms.leave_all(why)
        n = 0
        for p in list(self.peers.values()):
            if p.state == "gone" or self._household_peer(p) or (self.patch and self.patch.hid == p.hid):
                continue
            self._bye(p)
            self._peer_ended(p, "we left the lobby")
            del self.peers[p.hid]
            self._forget_recent(p.hid)
            n += 1
        self.cands = [c for c in self.cands if not c.lobby]
        self.vouched = []
        log.info("left the lobby (%s): hung up on %d", why, n)
        self._info_all()

    def relook(self, why):
        if not self.in_lobby or self.phase == "look" or self.mm_plan:
            return
        log.info("looking again (%s)", why)
        self._start_look("refresh")

    def _lan_ok(self, addr, flags, echo):
        """First contact on our LAN while we are in the lobby: an announce, or the answer to ours."""
        return (self.in_lobby and _private(addr[0]) and not self.full() and
                (flags & HELLO_LAN or (echo == self.lan_n and echo != NO_NONCE)))

    def _lan_announce(self, now):
        if now < self.lan_next or self.house_mode() == "internet":
            return
        if self.ext is None and self._house_early(self.lan_since, now):
            return                      # Automatic: STUN first, so that the announce names our public port
        fast = now - self.lan_since < LAN_FAST_FOR
        self.lan_next = now + (LAN_FAST_S if fast else LAN_SLOW_S)
        for port in sorted(set(self.lan_ports) | {self.port}):
            self._hello((self.lan_addr, port), self.lan_n, first=True, lan=True)

    @staticmethod
    def house_path(p):
        return "lan" if _private(p.addr[0]) else "public"

    def house_paths(self):
        return ", ".join("household link %s %s" % (p.name, self.house_path(p)) for p in self.peers.values()
                         if self._household_peer(p))

    def _household_peer(self, p):
        return (p.members is not None and p.ext_ip is not None and self.ext is not None and p.ext_ip == self.ext[0]
                and p.state == "linked")

    def _house_ok(self):
        """No household member's Saturn left recently, and we are the one that holds the household's entry."""
        hh = [p for p in self.peers.values() if self._household_peer(p)]
        for p in hh:
            if not p.lflags & L_PRESENT and p.absent < HOUSE_BLOCK_S:
                return False
        holders = [self.hid] + [p.hid for p in hh if p.lflags & L_LOBBY and p.lflags & L_PRESENT and
                                not p.lflags & L_FULL]
        return min(holders) == self.hid

    def _house_blocked(self):
        return any(self._household_peer(p) and not p.lflags & L_PRESENT and p.absent < HOUSE_BLOCK_S
                   for p in self.peers.values())

    def _door_candidate(self, p, now):
        if p.state != "linked" or not p.sess or p.members is None or now - p.last_rx > DOOR_QUIET_S:
            return False
        if p.lflags & (L_LOBBY | L_PRESENT | L_FULL | L_LEFT) != L_LOBBY | L_PRESENT:
            return False
        return p.ext_ip is None or not any(     # its household's Saturn may be in a stock wait (_house_blocked)
            q is not p and q.ext_ip == p.ext_ip and q.state == "linked" and q.members is not None and
            not q.lflags & L_PRESENT and q.absent < HOUSE_BLOCK_S for q in self.peers.values())

    def _update_door(self, now):
        """The lowest helper id among us and the linked lobby members that can wait is the lobby's door: only it
        keeps a matchmaker entry. Every member reads the same INFO flags, so they agree once the mesh settles."""
        seen = {}
        for p in self.peers.values():
            if self._door_candidate(p, now):
                seen[p.hid] = self.door_seen.get(p.hid, now)
        self.door_seen = seen
        door = all(h > self.hid or now - t < DOOR_SETTLE_S for h, t in seen.items())
        if door != self.door:
            self.door = door
            if self.in_lobby:
                log.info("lobby door: %s", "us" if door else "another member")
            if door and self.in_lobby and not self.entry:
                self.need_heal = HEAL_S     # a lobby that lost its door may have split: look once it waits

    def _want_entry(self):
        return (self.in_lobby and self.phase == "listen" and self.present and not self.full() and
                self.ext is not None and self._house_ok() and self.door)

    def _mm_issue(self, op):
        now = self.clock()
        args = ()
        if op in ("match", "wait"):
            if self.ext is None:
                return
            args = (self.ext[0], self.ext[1])
        elif op in ("status", "timeout"):
            ip = self.entry_ip if op == "timeout" and self.entry_ip else (self.ext[0] if self.ext else None)
            if ip is None:
                return
            args = (ip,)
        if op == "wait":
            self.entry_ip = self.ext[0]
        if op == "status":
            self.next_status = now + POLL_S
        self.mm_issued = now
        self.mm_busy += 1
        self.stats["mm"] += 1
        if self.mm_sync:
            self._mm_run(op, args)
            return
        if self.mm_thread is None:
            self.mm_thread = threading.Thread(target=self._mm_worker, daemon=True)
            self.mm_thread.start()
        self.mm_q.put((op, args))

    def _mm_worker(self):
        while True:
            op, args = self.mm_q.get()
            if op is None:
                return
            self._mm_run(op, args)

    def _mm_run(self, op, args):
        try:
            r = self._stun_blocking() if op == "stun" else getattr(self._mm(), op)(self.room, *args)
            ok = True
        except Exception as e:
            r, ok = "%s: %s" % (type(e).__name__, e), False
        self._post("mm", op, args, ok, r)

    def _stun_blocking(self):
        f = types.SimpleNamespace(stop=threading.Event())
        return self._stun(f)

    def _on_mm(self, op, args, ok, r):
        now = self.clock()
        self.mm_busy -= 1
        if not ok or (op == "stun" and r is None):
            if not self.mm_error:
                log.warning("matchmaker %s room %s failed: %s; trying again in 10 s", op, self.room,
                            r if op != "stun" else "no STUN answer")
            self.mm_error, self.mm_retry_at = True, now + 10.0
            self.mm_plan = []
            if op == "wait":
                self.entry, self.entry_lost = True, False       # it may have landed: the next look tells
                self.next_rewait = now
            return
        self.mm_error = False
        if op == "stun":
            if self.ext and tuple(r) != tuple(self.ext):
                log.info("STUN: mapping moved to %s:%d", r[0], r[1])
                if self.entry:
                    self.mm_plan = ["timeout", "wait"]
            self.ext = tuple(r)
            self.stun_next = now + REWAIT_S[0]
            self._info_all()
        elif op == "wait":
            self.entry, self.entry_lost = bool(r), False
            log.info("matchmaker wait room %s as %s:%d -> %s", self.room, args[0], args[1],
                     "waiting" if r else "refused")
            if r:
                self.next_status = now + POLL_S
                self.next_rewait = now + random.uniform(*REWAIT_S)
                if self.need_heal:
                    self.need_heal, self.heal_at = None, now + random.uniform(*self.need_heal)
            else:
                self.mm_retry_at = now + 10.0       # netlink.py says "refused" when it cannot connect
        elif op == "timeout":
            self.entry = self.entry_lost = False
            log.info("matchmaker timeout room %s", self.room)
        elif op == "status":
            if r:
                log.info("matchmaker status room %s -> matched %s:%d", self.room, r[0], r[1])
                if tuple(r) != tuple(self.ext or ()):   # our look took our own entry, then the wait failed
                    self._lobby_cand(tuple(r))
            if self.entry_lost:                 # _want_entry says who waits again: not the plan, no timeout
                self.entry = self.entry_lost = False
                self.mm_plan = []
            elif r:
                if "wait" not in self.mm_plan and "timeout" not in self.mm_plan:
                    self.mm_plan.append("wait")     # popped from the queue: back to the end of it at once
        elif op == "match":
            log.info("matchmaker match room %s -> %s", self.room, "%s:%d" % tuple(r) if r else "nobody waiting")
            if self.phase != "look":
                return
            if r and self.ext and r[0] == self.ext[0]:
                self.entry = False          # an address has one entry: this was it, ours or a household member's
            if not r:
                self.look_nobody += 1
                if self.look_kind == "join" and self.look_nobody < 2:
                    self.look_next = now + LOOK_RETRY_S
                else:
                    self._end_look(nobody=True)
                    if self.entry:          # match hands out our own entry too: it is gone, or was just taken
                        self.entry_lost, self.mm_plan = True, ["status"]
            elif self.ext and tuple(r) == tuple(self.ext):
                self.look_own = True        # our own entry, popped: past it is the next waiter
                self.look_next = now
            elif self._lobby_cand(tuple(r)):
                self.look_cand = tuple(r)
            elif self.look_kind == "join":
                self._end_look()            # a helper we already have: we are in its lobby
            else:
                self.look_next = now        # a member we already have, popped: try the next one

    def _end_look(self, nobody=False):
        if self.phase != "look":
            return
        self.need_heal = HEAL_S if nobody and self.look_kind == "join" else None
        if (nobody and self.look_kind == "heal" and self.look_own and self.alone_n < ALONE_TRIES and
                not any(p.state == "linked" for p in self.peers.values())):
            self.alone_n += 1
            self.need_heal = ALONE_S
        elif self.look_kind == "heal":
            if self.look_out:                   # it reached another clique: the ladder starts over
                self.merge_step = 0
            if self.merge_step < MERGE_STEPS:   # until that many heals in a row meet only our own clique
                self.merge_at = self.clock() + random.uniform(*MERGE_S) * 2 ** self.merge_step
                self.merge_step += 1
        self.phase, self.look_kind, self.look_cand = "listen", None, None

    def _lobby_cand(self, addr):
        """True if addr is new to us and we are now saying HELLO to it."""
        for p in self.active():
            if p.addr == addr or (p.ext_ip == addr[0] and p.ext_port == addr[1]):
                return False
        if any(v.addr == addr for v in self.vouched):
            return False                # being introduced: a first contact beside it would fight its handshake
        if any(c.addr == addr for c in self.cands):
            return True
        lan = addr[1] if self.ext and addr[0] == self.ext[0] else 0     # same public address: no hairpin assumed
        self.cands.append(Candidate(addr, self.clock(), lan, lobby=True))
        return True

    def _lobby_linked(self, p):
        self.alone_n = 0
        self.cands = [c for c in self.cands if not (c.lobby and (c.addr in (p.addr, (p.addr[0], p.ext_port)) or (
            c.lan_target and c.lan_target == p.ext_port)))]
        if self.phase == "look" and self.look_cand is not None:
            self.look_out = True
            self._end_look()

    def _lobby_tick(self, now):
        if self.ls and self.ls.active:
            self.last_touch = now           # a lockstep game sends no POLLs: playing it is not being idle
        if not self.lobby_on:
            return
        if self.in_lobby:
            why = None
            if not self.online:
                why = "the player went offline"
            elif self.touch_counts and now - self.last_touch >= IDLE_LEAVE_S and self.rooms.room() is None:
                # a room member waiting for friends stays: idleness shows, it never drops a seat from a start
                why, self.idle_left = "idle for %.0f minutes" % (IDLE_LEAVE_S / 60), True
            elif (not self.present and not self._playing() and self.absent_since is not None and
                  now - self.absent_since >= self.away_hold_s()):
                why, self.gone_left = "our Saturn has been away %.0f minutes" % ((now - self.absent_since) // 60), True
            elif (not self.present and self.away_hold_s() > GONE_LEAVE_S and
                  self.absent_since is not None and
                  not self.hold_said and
                  now - self.absent_since >= GONE_LEAVE_S):
                self.hold_said = True
                log.info("our Saturn has been away %.0f minutes, %s: its room and seat are held up to %.0f minutes",
                         GONE_LEAVE_S / 60, "reconnecting" if self.held_away() else "loading", LOAD_HOLD_S / 60)
            if why:
                self.leave_lobby(why)
        elif self.online and self.present and not self.idle_left and not self.gone_left:
            self.join_lobby()
        if self.in_lobby:
            self._lan_announce(now)
        self._update_door(now)
        if self.mm_busy:
            return
        if self.entry and not (self.in_lobby and self.present and not self._house_blocked()):
            self.mm_plan = []
            self._mm_issue("timeout")       # never stay waiting while away: a stock wait may follow
            return
        if self.mm_retry_at is not None:
            if now < self.mm_retry_at:
                return
            self.mm_retry_at = None
        if now - self.mm_issued < MM_GAP_S and self.mm_plan != ["timeout"]:  # a taker now is lost
            return
        if self.mm_plan:
            if self.mm_plan[0] != "status" or self.next_status is None or now >= self.next_status:
                self._mm_issue(self.mm_plan.pop(0))
            return
        want = self._want_entry()
        if self.entry and not want and self.phase != "look":
            if not self._house_ok():
                self.entry = False      # a household member holds it now; its wait replaced ours
                log.info("the household's lobby entry is held by another helper")
            elif self.door:
                self._mm_issue("timeout")
            else:                       # another member is the door: a pairing made just now still reaches us
                self.mm_plan = ["status", "timeout"]
            return
        if not self.in_lobby:
            return
        if self.stun_host and (self.ext is None or (self.stun_next is not None and now >= self.stun_next and
                                                    not self.entry)):
            self._mm_issue("stun")
            return
        if self.ext is None:
            return
        if self.phase == "look":
            if self.look_cand is not None or now < self.look_next:
                return
            tries = LOOK_TRIES
            if self.look_kind == "heal":        # past every member of our own clique popped first
                tries = min(max(LOOK_TRIES, sum(1 for q in self.active() if q.state == "linked") + 1), MAX_PEERS + 1)
            if self.look_tries >= tries or self.full():
                self._end_look()
            else:
                self.look_tries += 1
                self._mm_issue("match")
                return
        if want and not self.entry:
            self._mm_issue("wait")
            return
        if not self.entry:
            # not the door: a member that found nobody still heals (match only), as the door would
            if self.door or self.phase != "listen" or not self.present or self.full():
                return
            if self.need_heal:
                self.need_heal, self.heal_at = None, now + random.uniform(*self.need_heal)
        if self.heal_at is not None and now >= self.heal_at:
            self.heal_at = None
            # after ALONE_S the match goes first: a status waits for its POLL_S step, where such looks meet again
            self._start_look("heal", status=not self.alone_n)
        elif self.merge_at is not None and now >= self.merge_at:
            self.merge_at = None
            self._start_look("heal")
        elif not self.entry:
            return
        elif now >= self.next_rewait:
            if self.stun_host:
                self.stun_next = now
            self._start_look("refresh")
        elif now >= self.next_status:
            self._mm_issue("status")

    def _mesh(self, now):
        """Introduce every two of our peers that are not linked to each other, if we are the lowest helper id
        linked to both (so one helper does it). Lists come in INFO; an older helper has none and is left out."""
        ps = [q for q in self.peers.values() if q.state == "linked" and q.sess and q.members is not None and
              not q.lflags & (L_FULL | L_LEFT)]
        for i, a in enumerate(ps):
            for b in ps[i + 1:]:
                key = (min(a.hid, b.hid), max(a.hid, b.hid))
                if b.hid in a.members or a.hid in b.members:
                    self.intro_seen.pop(key, None)
                    continue
                if min((a.members & b.members) | {self.hid}) != self.hid:
                    continue
                if now - self.intro_seen.setdefault(key, now) < MESH_SETTLE_S:
                    continue                # lists lag a second: another introduction may already be landing
                if now - self.intro_sent.get(key, -1e9) < MESH_RETRY_S:
                    continue
                if self._intro_pair(a, b):
                    self.intro_sent[key] = now
                    log.info("introduced %s and %s", a.label(), b.label())
        if len(self.intro_sent) + len(self.intro_seen) > 4 * MAX_PEERS * MAX_PEERS:
            self.intro_sent = {k: t for k, t in self.intro_sent.items() if now - t < MESH_RETRY_S}
            self.intro_seen = {}

    def next_due(self):
        now = self.clock()
        due = [p.next_info for p in self.peers.values() if p.state != "gone"]
        due += [c.next_hello for c in self.cands] + [c.deadline for c in self.cands]
        due += [v.next_hello for v in self.vouched] + [v.until for v in self.vouched]
        if self.peers or self.recent or self.lobby_on:
            due.append(now + 0.25)
        if self.ls and self.ls.next_due() is not None:
            due.append(now + self.ls.next_due())
            if self._game_runs():
                due.append(self.chores_t)
        return max(0.0, min(due) - now) if due else None

    def close(self):
        self.udp.close()
        self.wake_r.close()
        self.wake_w.close()


# -- lockstep: the Saturn's byte stream, the host's relay, a seat's feed, and the session between helpers --

