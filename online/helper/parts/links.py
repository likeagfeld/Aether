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
        self.strangers = Strangers(self)
        self.household = Household(self)
        self.lists = GameLists(self)
        self.view = PlayerView(self)
        self.partner = Partner(self)
        self.relay = ClassicRelay(self)
        self.finder = Finder(self, matchmaker, stun)
        self.contact = FirstContact(self)
        self.intros = Introductions(self)
        self.lobby = Lobby(self, lobby, mm_sync)
        self.hid = self._load_state()
        self.dgram_error_log = 0.0      # when the next datagram error may be logged with its traceback
        self.room = room
        self.broadcast_ports = broadcast_ports
        self.peers = {}
        self.local = {"name": "", "game": 0, "title": "", "where": W_AWAY, "partner": NO_HID, "pick": 0}
        self.line = SaturnLine()        # to our own Saturn
        self.next_save = clock() + SAVE_S
        self.unsaved = False            # the state file waits for the end of a game (_save_later)
        self.started = clock()
        self.relink_next = {}
        self.info_seq = 0
        self.flags = 0
        self.ext = None
        self.wake_r, self.wake_w = socket.socketpair()
        self.wake_r.setblocking(False)
        self.wake_w.setblocking(False)
        self.notes = Notes(self)
        self.stats = dict(tx=0, rx=0, info_tx=0, info_rx=0, hello_tx=0, bye_tx=0, ignored=0, go_tx=0, data_tx=0,
                          data_rx=0, relinks=0, refused=0, bad_tag=0, replayed=0, intro_tx=0, intro_rx=0, mm=0,
                          struck=0, blocked=0, dh_capped=0, lan_capped=0, dgram_errors=0)
        # the lobby
        self.online = True              # the player's ONLINE choice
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
        self.edge_paths = {}            # Per player, as lockstep host: a seat's helper -> (when, its last budget)
        self.sync = "host"              # --sync: "edge" starts a lockstep session edge-decided when every helper can
        self.returning_until = None
        self.reconnecting = False       # our Saturn went away unexpectedly while in a room (no BYE, LOADING or leave)
        self.saturn_bye = False         # our Saturn said BYE on this call: its going away is deliberate
        self.slow_back = False          # it is in a game (its GO), or on a disc with no menu: a reset there says nothing
        self.hold_said = False
        self.chores_t = 0.0             # in a game: when the lobby and rooms are looked over next (0: in this pass)
        self.hung_up = {}               # hid -> until when we refuse it (INFO lists it so nobody introduces it)
        # asking to play, and the pending start
        self.partner.want, self.partner.want_t, self.partner.want_done_t, self.partner.want_until = 0, 0, 0, None
        self.on_want = lambda game: None    # the partner picked a game: the Helper loads it if it can
        self.on_game_over = lambda game, why: None      # a game our Saturn was playing ended
        self.hook_reset = lambda game: False            # a switch to game: our Saturn's hook resets it (no launcher)
        self.leave_to_room = lambda: False              # our Saturn leaves its game: True when we load a disc for it
        self.retry_boot = lambda game: None             # our Saturn's game never ran: how its disc loads again, or None
        self.reset_needed = False                       # a switch left our Saturn in the old game: its player resets
        self.played = set()             # (room, start stamp, hid): that member played in that start
        self.games_source = lambda: (0, [], True)   # (gen, [(id, title)], plain)
        self.ls = None                  # Lockstep, when a session file is given (or a room starts one)
        self.lag_probe = None           # --lag-probe's scenario (LagProbe.parse), for every session
        self.lt = None                  # the Helper's LinkTest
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
                self.household.choice, self.household.saved_ip = d["house"], d.get("house_ip")
            dead = d.get("house_lan")
            if isinstance(dead, dict) and isinstance(dead.get("ip"), str) and type(dead.get("t")) in (int, float):
                self.household.dead = (dead["ip"], float(dead["t"]))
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
        if self.household.choice != "auto":
            d["house"], d["house_ip"] = self.household.choice, self.household.ip()
        if self.household.dead:
            d["house_lan"] = {"ip": self.household.dead[0], "t": self.household.dead[1]}
        tmp = self.state_file + ".tmp"
        try:
            with open(tmp, "w") as f:
                f.write(json.dumps(d))          # json.dump's own code leaves a reference cycle a call
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.state_file)
        except OSError as e:
            log.warning("cannot write %s: %s", self.state_file, e)

    def _is_recent(self, hid):
        r = self.recent.get(hid)
        return r is not None and self.wall() - r["seen"] < RECENT_S

    def _recent_at(self, hid, addr):
        """addr is where the recent peer hid was last linked (or its forwarded port there)."""
        r = self.recent.get(hid)
        return r is not None and addr[0] == r["addr"][0] and addr[1] in (r["addr"][1], r.get("ext_port"))

    def _forget_recent(self, hid):
        self.contact.hs.pop(hid, None)
        self.contact.firsts.pop(hid, None)
        if self.recent.pop(hid, None) is not None:
            self._save_later()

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

    def _info(self, p):
        self.info_seq += 1
        L = self.local
        if p.ver >= LOBBY_HELPER_VERSION:
            ready = [self.partner.ready_for] if self.partner.ready_for else []
        else:
            ready = [self.partner.asked] if self.partner.asked else []  # an older helper reads it as READY in its game
        body = (struct.pack(">IBII", self.info_seq, self._where_out(), L["game"], self.partner.epoch) +
                _pack_str(L["name"], 12) + _pack_str(L["title"], TITLE_MAX) + bytes([len(ready)]) + b"".join(ready) +
                L["partner"] + struct.pack(">I", L["pick"]))
        gen, _, plain = self.games_source()
        now = self.clock()
        members = [q.hid for q in self.peers.values() if q.state == "linked" and q.sess][:MAX_PEERS]
        members += [h for h, t in self.hung_up.items() if now < t and h not in members][:MAX_PEERS]
        ext = socket.inet_aton(self.ext[0]) if self.ext else bytes(4)
        body += (bytes([self._lflags(plain)]) + struct.pack(">H", self._absent_out()) + ext +
                 (self.partner.asked or NO_HID) +
                 struct.pack(">IIB", self.partner.want, self.partner.want_t if self.partner.want_picked else 0,
                             gen & 0xFF) +
                 bytes([len(members)]) + b"".join(members))
        # then our stamp, the echo of its last one and how long we held it (ms): its round trip to us. An
        # older helper stops reading at the members.
        hold = min(0xFFFF, int((now - p.echo_at) * 1000)) if p.echo else 0
        xf = (X_RETURNING if self.returning else 0) | (X_RECONNECTING if self.away_said() else 0) | \
            (X_EDGE if self.sync == "edge" else 0) | self.xcaps | self.lists.menu_flags()
        body += struct.pack(">IIH", self._ms(now), p.echo, hold) + bytes([xf])
        body += struct.pack(">H", self.ext[1] if self.ext else 0)     # HELLO's may predate our STUN answer
        body += bytes([self.conn_of(self.hid), min(255, -(-self.line.ms // 4))])      # and its line, in 4 ms, up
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

    def _where_out(self):
        where = self.local["where"]
        if self.lobby.on and where == W_SWITCHBOARD and not self.present:
            return W_AWAY
        return where

    def _lflags(self, plain):
        now = self.clock()
        f = (L_LOBBY if self.lobby.joined else 0) | (L_PRESENT if self.present else 0)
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
        self.partner.update_ready(quiet=True)
        self._info_all()
        self.relay.try_match()

    # -- the Saturn's requests --

    def active(self):
        return [p for p in self.peers.values() if p.state != "gone"]

    def listed(self):
        return sorted(self.peers.values(), key=lambda p: p.idx)

    def out_of_lobby(self):
        return self.lobby.on and not self.lobby.joined

    def conn_of(self, hid):
        """How that player's Saturn is connected: CONN_*, with CONN_FAST."""
        if hid != self.hid:
            p = self.peers.get(hid)
            return p.conn if p is not None else CONN_UNKNOWN
        return self.line.kind

    def _note_play(self, hid, where):
        r = self.rooms.room_of(hid) if where == W_PLAYING else None
        if r is not None and r.start:
            self.played.add((r.rid, r.start["stamp"], hid))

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

    def shutdown(self):
        if self.finder.find:
            self.finder.find.stop.set()
        self.relay.end("helper stopping")
        in_room = self.rooms.room() is not None
        self.rooms.leave_all("helper stopping")
        self._save_state(in_room)       # the next start tells its player the room did not come with it
        for p in self.peers.values():
            if p.state != "gone":
                self._bye(p, BYE_STOPPING)
        if self.lobby.entry and self.lobby.entry_ip:
            t = threading.Thread(target=self.lobby.deregister, args=(self.room, self.lobby.entry_ip), daemon=True)
            t.start()
            t.join(3.0)
            self.lobby.entry = False
        self.lobby.mm_q.put((None, ()))
        log.info("links closed: %s", " ".join("%s %d" % kv for kv in sorted(self.stats.items())))

    # -- the loop side --

    def on_readable(self, sock):
        if sock is self.wake_r:
            self.chores_t = 0.0
            self.finder.take_events()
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
                    self.strangers.strike(addr, now, "a datagram that raised")

    def _datagram(self, data, addr):
        now = self.clock()
        if data[4:5] not in LS_STREAM:
            self.chores_t = 0.0
        if data[:4] != DGRAM:
            got = stun_parse(data)
            if got and got[0] in self.finder.stun_wait:
                holder, done = self.finder.stun_wait.pop(got[0])
                holder["addr"] = got[1]
                done.set()
            else:
                self.stats["ignored"] += 1
            return
        if len(data) < 13:
            if not self.strangers.ignoring(addr, now):
                self.stats["ignored"] += 1
                self.strangers.strike(addr, now, "a datagram too short")
            return
        dtype, hid = data[4], bytes(data[5:13])
        if hid == self.hid:
            return
        if dtype == D_HELLO:
            self.contact.on_hello(hid, addr, bytes(data[13:]), now)
            return
        p = self.peers.get(hid)
        if p is None or p.state == "gone" or p.sess is None or len(data) < 17 + TAG_LEN:
            self.stats["ignored"] += 1
            return
        if not hmac.compare_digest(_mac(p.sess, data[:-TAG_LEN])[:TAG_LEN], data[-TAG_LEN:]):
            if not self.strangers.ignoring(addr, now):
                self.stats["bad_tag"] += 1
                self.strangers.strike(addr, now, "a datagram whose tag does not match")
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
            self.relay.back(p)
        if dtype == D_INFO:
            self._on_info(p, body)
        elif dtype == D_GO:
            self.relay.on_go(p, body)
        elif dtype == D_DATA:
            self.relay.on_data(p, body)
        elif dtype == D_HANGUP:
            self.relay.on_hangup(p, body)
        elif dtype == D_INTRO:
            self.intros.on_intro(p, body, now)
        elif dtype == D_DECLINE:
            self.partner.on_decline(p)
        elif dtype == D_GAMES_Q:
            self.lists.on_question(p, body)
        elif dtype == D_GAMES:
            self.lists.on_games(p, body)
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
            self.intros.introduce(p)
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

    def mark_played(self, p):
        if not p.played:
            p.played = True
            log.info("played with %s: it may now be introduced to newcomers", p.label())
            self._save_later()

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
            house = self.household.is_member(p)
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
            if not house and self.household.is_member(p):
                log.info(self.household.line(p))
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
        pt = self.relay.patch
        if pt and pt.hid == p.hid:
            if where == W_PLAYING and partner == self.hid:
                pt.peer_joined = True
                if pt.active:
                    self.mark_played(p)
            elif pt.peer_joined and pt.held_since is not None:
                self.relay.end_held("it left the game")
            elif pt.peer_joined and pt.active and not pt.peer_left:
                pt.peer_left = True
                self.on_game_over(pt.game, "%s left the game" % p.label())
        if pt and not pt.active and pt.hid == p.hid and not self.partner.they_ready(p):
            self.relay.end("it is no longer ready")
        self.partner.adopt(p)
        if (p.members is not None and not p.lflags & L_PLAIN and p.games_have != p.games_gen and
                self.clock() - p.games_asked > GAMES_ASK_S):
            p.games_asked = self.clock()
            self._send(D_GAMES_Q, bytes([p.games_gen & 0xFF]), p)
        if p.lflags & L_PLAIN:
            p.games, p.games_have = None, p.games_gen
        self.partner.update_ready()
        self.relay.try_match()

    def _peer_by_idx(self, idx):
        for p in self.peers.values():
            if p.idx == idx and p.state != "gone":
                return p
        return None

    def _peer_ended(self, p, why):
        if self.relay.patch and self.relay.patch.hid == p.hid:
            self.relay.end(why)
        if self.partner.asked == p.hid:
            self.partner.forget()
        if self.partner.ready_for == p.hid:
            self.partner.clear_ready(why)

    def tick(self):
        now = self.clock()
        try:
            self._lobby(now)
        finally:                        # a fault in the lobby does not stop a game: its frames go out here
            if self.ls:
                self.ls.tick()
        for pt in self.relay.done.values():
            if pt.late != pt.late_logged and now - pt.last_late > 2.0:
                pt.late_logged = pt.late
                log.info("relay %08X: %d B arrived from the peer after it ended", pt.pid, pt.late)
        if (self.unsaved or now >= self.next_save) and not (self.ls and self.ls.active):    # its fsync would hold up a game
            self.next_save = now + SAVE_S
            if self.unsaved or any(p.state == "linked" for p in self.peers.values()):
                self._save_state()

    def _lobby(self, now):
        self.discs.tick(now)
        self.household.tick(now)
        for c in list(self.contact.cands):
            if now >= c.deadline:
                self.contact.cands.remove(c)
                why = HOUSE_WHY[self.household.mode()] if c.lan_target or self.household.path_blocked(c.addr) else ""
                log.info("candidate %s:%d did not answer HELLO in %.0fs: %s", c.addr[0], c.addr[1], CANDIDATE_S,
                         why or "not a switchboard")
                if c.lobby:
                    if self.lobby.look_cand == c.addr:
                        self.lobby.look_cand = None   # a dead helper's entry: look again
                    continue
                if self.finder.find and not self.contact.cands:
                    f = self.finder.find
                    self.finder.find = None
                    log.info("FIND ended: nobody answered")
                    self.flags = (self.flags & ~(F_FINDING | F_RESULTS)) | F_FIND_NONE
                    if f.role != ROLE_DIRECT and self.ext:
                        threading.Thread(target=self.lobby.deregister, args=(f.room, self.ext[0]), daemon=True).start()
                continue
            if now >= c.next_hello:
                c.next_hello = now + HELLO_S
                if not self.household.path_blocked(c.addr):
                    self.contact.hello(c.addr, c.n, first=True)
                if c.lan_target and self.household.mode() != "internet":
                    if not self.household.early(c.since, now):
                        self.intros.lan_hello(c.lan_target, c.n, first=True)
        for v in list(self.intros.vouched):
            if now >= v.until:
                self.intros.vouched.remove(v)
                log.info("introduction to %s at %s:%d ended: no link in %.0fs", v.name, v.addr[0], v.addr[1], VOUCH_S)
            elif now >= v.next_hello:
                v.next_hello = now + (HELLO_S if v.hid is None else RELINK_FAST_S)      # heard: an answer was lost
                if not self.household.path_blocked(v.addr):
                    self.contact.hello(v.addr, v.n, key=v.token)
                if v.hid is None and self.ext and v.addr[0] == self.ext[0] and self.household.mode() != "internet":
                    if not self.household.early(v.until - VOUCH_S, now):
                        self.intros.vouch_lan(v, now)     # one household: our router may not hairpin
        for hs in (self.contact.hs, self.contact.firsts):
            for hid, h in list(hs.items()):
                if h.until is not None and now >= h.until:
                    del hs[hid]
        if self.strangers.lines[2]:
            self.strangers.window(now)   # the refused-HELLO lines not logged, once their window ends
        for p in list(self.peers.values()):
            if p.state == "linked" and now - p.last_rx > LOSS_S:
                p.state, p.since, self.chores_t = "lost", now, 0.0
                log.info("lost %s: silent for %.1fs", p.label(), now - p.last_rx)
                self._save_later()
                if self.relay.patch and self.relay.patch.active and self.relay.patch.hid == p.hid:
                    self.relay.hold("peer lost", hang_up=True, lost=True)
                    if self.partner.ready_for == p.hid:
                        self.partner.clear_ready("peer lost")
                else:
                    self._peer_ended(p, "peer lost")
            elif p.state == "lost" and now - p.since > LOST_KEEP_S:
                if self.relay.patch and self.relay.patch.hid == p.hid:
                    self.relay.end_held("peer forgotten")
                del self.peers[p.hid]
                log.info("forgot %s", p.label())
                continue
            elif p.state == "gone" and now - p.since > GONE_KEEP_S:
                del self.peers[p.hid]
                continue
            if p.state != "gone" and now >= p.next_info:
                if p.state == "linked" and not p.rx_max and p.sess_nonces:      # our last HELLO may be lost: again
                    self.contact.hello(p.addr, p.sess_nonces[1], p.sess_nonces[0], p.token, reply=True)
                self._info(p)
        pt = self.relay.patch
        if pt and pt.held_since is not None and now - pt.held_since > HELD_S:
            self.relay.end_held("the game did not call back")
        if self.partner.want and self.partner.want_until is not None and now >= self.partner.want_until:
            log.info("pick %08X expired: both systems did not reach it in %.0f s", self.partner.want, WANT_S)
            self.partner.forget_pick()
            self.partner.update_ready()
        if self.returning and now >= self.returning_until:
            self.set_returning(False)
        if now >= self.chores_t or not self._game_runs():
            self.chores_t = now + CHORES_S
            self._chores(now)
        self.relay.try_match()

    def _game_runs(self):
        """Our Saturn is in a lockstep game that nobody is starting or stopping."""
        ls, r = self.ls, self.rooms.room()
        return ls is not None and ls.sid is not None and ls.active and ls.stop is None and \
            (r is None or r.phase == PH_PLAYING)

    def _chores(self, now):
        """What looks only at the clock and at lists. In a running game it waits CHORES_S, so whatever else it must
        answer at once sets chores_t to 0."""
        self._relink(now)
        self.lobby.tick(now)
        self.intros.mesh(now)
        self.lists.note(now)
        self.rooms.tick(now)
        self.view.warn_out_of_date()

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
            if self.household.path_blocked(addr):
                continue
            if now < self.relink_next.get(hid, 0):
                continue
            fast = now - self.started < RELINK_FAST_FOR or (p is not None and now - p.since < RELINK_FAST_FOR)
            self.relink_next[hid] = now + (RELINK_FAST_S if fast else RELINK_SLOW_S)
            h = self.contact.hs.get(hid)
            if h is not None and h.vouch is not None:
                continue                    # an introduction's exchange with it is under way
            if h is None or h.key != r["token"]:
                h = self.contact.hs[hid] = Handshake(r["token"])
            if (_lan(addr[0]) and self.household.mode() == "auto" and self.household.ip() is None and
                    self.finder.stun_host and self.household.asked_stun is None and not self.lobby.mm_busy and
                    not self.household.inside()):
                self.household.asked_stun = now       # Automatic: our public address first, and we do not know it yet
                self.lobby.mm_issue("stun")
            if _lan(addr[0]) and self.household.first(now):
                # Automatic: a helper last linked on our LAN is called at our public address first, on its
                # forwarded port (an older state file has none: the port it has at home)
                t = self.household.tries.setdefault(hid, [now, None, None, False])
                ip, port = self.household.ip(), (p.ext_port if p is not None else r.get("ext_port", 0)) or addr[1]
                if ip is not None and (ip, port) not in taken:
                    t[3] = True
                    self.contact.hello((ip, port), h.n, key=h.key)
                if now - t[0] < HOUSE_PUBLIC_S:
                    self.relink_next[hid] = min(self.relink_next[hid], t[0] + HOUSE_PUBLIC_S)
                    continue
            if addr not in held:
                self.contact.hello(addr, h.n, key=h.key)
            if real:
                self.contact.hello(real, h.n, key=h.key)
                if self.strangers.log_once(("relink", hid), now, INTRO_LOG_S):
                    log.info("recent peer %s at %s:%d is called at %s:%d too (its forwarded port)",
                             hid.hex()[:8], addr[0], addr[1], real[0], real[1])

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
        self.partner.update_ready(quiet=True)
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

    def next_due(self):
        now = self.clock()
        due = [p.next_info for p in self.peers.values() if p.state != "gone"]
        due += [c.next_hello for c in self.contact.cands] + [c.deadline for c in self.contact.cands]
        due += [v.next_hello for v in self.intros.vouched] + [v.until for v in self.intros.vouched]
        if self.peers or self.recent or self.lobby.on:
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

