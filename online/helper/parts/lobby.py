class Lobby:
    """The one lobby everybody meets in: look once, then wait in the matchmaker's room so that newcomers find us; never
    while our Saturn is away. One member, the door, keeps the waiting entry."""

    def __init__(self, links, on, mm_sync):
        self.L = links  # type: Links
        self.on = on                    # --lobby
        self.joined = False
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
        self.entry_ip = None
        self.door, self.door_seen = False, {}   # we are our lobby's door; hid -> when it became a door candidate
        self.next_status = self.next_rewait = self.heal_at = None
        self.mm_q = queue.Queue()
        self.mm_busy = 0
        self.mm_plan = []
        self.mm_sync = mm_sync
        self.mm_error = False
        self.mm_thread = None  # type: threading.Thread
        self.mm_issued = -1e9
        self.mm_retry_at = None
        self.stun_next = None
        self.lan_ports = LAN_PORTS
        self.lan_addr = "255.255.255.255"
        self.lan_n, self.lan_since, self.lan_next = NO_NONCE, 0.0, 0.0

    def join(self):
        self.joined, self.heal_at, self.need_heal = True, None, None
        self.merge_at, self.merge_step, self.alone_n = None, 0, 0
        self.lan_n, self.lan_since, self.lan_next = os.urandom(8), self.L.clock(), self.L.clock()
        log.info("joining the lobby in room %s", self.L.room)
        self.start_look("join")
        self.L._info_all()

    def start_look(self, kind, status=True):
        """match until we reach a helper we are not linked to. A waiting entry is read first and not timed out:
        a timeout is per address and would erase a household member's entry, which this look may be meant to find;
        if ours is the oldest, match hands us ourselves and we skip past it."""
        self.phase, self.look_kind, self.look_cand = "look", kind, None
        self.look_tries = self.look_nobody = 0
        self.look_out = self.look_own = False
        self.look_next = self.L.clock()
        if self.entry and status:
            self.mm_plan = ["status"]

    def leave(self, why):
        """Hang up on every lobby link (household links stay: they carry the stock-session guard)."""
        self.joined, self.phase, self.look_cand, self.heal_at = False, None, None, None
        self.merge_at, self.merge_step = None, 0
        self.L.rooms.leave_all(why)
        n = 0
        for p in list(self.L.peers.values()):
            if p.state == "gone" or self.L.household.is_member(p) or \
                    (self.L.relay.patch and self.L.relay.patch.hid == p.hid):
                continue
            self.L._bye(p)
            self.L._peer_ended(p, "we left the lobby")
            del self.L.peers[p.hid]
            self.L.known.forget(p.hid)
            n += 1
        self.L.contact.cands = [c for c in self.L.contact.cands if not c.lobby]
        self.L.intros.vouched = []
        log.info("left the lobby (%s): hung up on %d", why, n)
        self.L._info_all()

    def relook(self, why):
        if not self.joined or self.phase == "look" or self.mm_plan:
            return
        log.info("looking again (%s)", why)
        self.start_look("refresh")

    def lan_ok(self, addr, flags, echo):
        """First contact on our LAN while we are in the lobby: an announce, or the answer to ours."""
        return (self.joined and _private(addr[0]) and not self.L.full() and
                (flags & HELLO_LAN or (echo == self.lan_n and echo != NO_NONCE)))

    def lan_announce(self, now):
        if now < self.lan_next or self.L.household.mode() == "internet":
            return
        if self.L.ext is None and self.L.household.early(self.lan_since, now):
            return                      # Automatic: STUN first, so that the announce names our public port
        fast = now - self.lan_since < LAN_FAST_FOR
        self.lan_next = now + (LAN_FAST_S if fast else LAN_SLOW_S)
        for port in sorted(set(self.lan_ports) | {self.L.port}):
            self.L.contact.hello((self.lan_addr, port), self.lan_n, first=True, lan=True)

    def _door_candidate(self, p, now):
        if p.state != "linked" or not p.sess or p.members is None or now - p.last_rx > DOOR_QUIET_S:
            return False
        if p.lflags & (L_LOBBY | L_PRESENT | L_FULL | L_LEFT) != L_LOBBY | L_PRESENT:
            return False
        return p.ext_ip is None or not any(     # its household's Saturn may be in a stock wait (Household.blocked)
            q is not p and q.ext_ip == p.ext_ip and q.state == "linked" and q.members is not None and
            not q.lflags & L_PRESENT and q.absent < HOUSE_BLOCK_S for q in self.L.peers.values())

    def _update_door(self, now):
        """The lowest helper id among us and the linked lobby members that can wait is the lobby's door: only it
        keeps a matchmaker entry. Every member reads the same INFO flags, so they agree once the mesh settles."""
        seen = {}
        for p in self.L.peers.values():
            if self._door_candidate(p, now):
                seen[p.hid] = self.door_seen.get(p.hid, now)
        self.door_seen = seen
        door = all(h > self.L.hid or now - t < DOOR_SETTLE_S for h, t in seen.items())
        if door != self.door:
            self.door = door
            if self.joined:
                log.info("lobby door: %s", "us" if door else "another member")
            if door and self.joined and not self.entry:
                self.need_heal = HEAL_S     # a lobby that lost its door may have split: look once it waits

    def _want_entry(self):
        return (self.joined and self.phase == "listen" and self.L.presence.here and not self.L.full() and
                self.L.ext is not None and self.L.household.ok() and self.door)

    def mm_issue(self, op):
        now = self.L.clock()
        args = ()
        if op in ("match", "wait"):
            if self.L.ext is None:
                return
            args = (self.L.ext[0], self.L.ext[1])
        elif op in ("status", "timeout"):
            ip = self.entry_ip if op == "timeout" and self.entry_ip else (self.L.ext[0] if self.L.ext else None)
            if ip is None:
                return
            args = (ip,)
        if op == "wait":
            self.entry_ip = self.L.ext[0]
        if op == "status":
            self.next_status = now + POLL_S
        self.mm_issued = now
        self.mm_busy += 1
        self.L.stats["mm"] += 1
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
            r = self._stun_blocking() if op == "stun" else getattr(self.L.finder.service(), op)(self.L.room, *args)
            ok = True
        except Exception as e:
            r, ok = "%s: %s" % (type(e).__name__, e), False
        self.L.finder.post("mm", op, args, ok, r)

    def _stun_blocking(self):
        f = types.SimpleNamespace(stop=threading.Event())
        return self.L.finder.stun(f)

    def on_mm(self, op, args, ok, r):
        now = self.L.clock()
        self.mm_busy -= 1
        if not ok or (op == "stun" and r is None):
            if not self.mm_error:
                log.warning("matchmaker %s room %s failed: %s; trying again in 10 s", op, self.L.room,
                            r if op != "stun" else "no STUN answer")
            self.mm_error, self.mm_retry_at = True, now + 10.0
            self.mm_plan = []
            if op == "wait":
                self.entry, self.entry_lost = True, False       # it may have landed: the next look tells
                self.next_rewait = now
            return
        self.mm_error = False
        if op == "stun":
            if self.L.ext and tuple(r) != tuple(self.L.ext):
                log.info("STUN: mapping moved to %s:%d", r[0], r[1])
                if self.entry:
                    self.mm_plan = ["timeout", "wait"]
            self.L.ext = tuple(r)
            self.stun_next = now + REWAIT_S[0]
            self.L._info_all()
        elif op == "wait":
            self.entry, self.entry_lost = bool(r), False
            log.info("matchmaker wait room %s as %s:%d -> %s", self.L.room, args[0], args[1],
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
            log.info("matchmaker timeout room %s", self.L.room)
        elif op == "status":
            if r:
                log.info("matchmaker status room %s -> matched %s:%d", self.L.room, r[0], r[1])
                if tuple(r) != tuple(self.L.ext or ()):   # our look took our own entry, then the wait failed
                    self._candidate(tuple(r))
            if self.entry_lost:                 # _want_entry says who waits again: not the plan, no timeout
                self.entry = self.entry_lost = False
                self.mm_plan = []
            elif r:
                if "wait" not in self.mm_plan and "timeout" not in self.mm_plan:
                    self.mm_plan.append("wait")     # popped from the queue: back to the end of it at once
        elif op == "match":
            log.info("matchmaker match room %s -> %s", self.L.room, "%s:%d" % tuple(r) if r else "nobody waiting")
            if self.phase != "look":
                return
            if r and self.L.ext and r[0] == self.L.ext[0]:
                self.entry = False          # an address has one entry: this was it, ours or a household member's
            if not r:
                self.look_nobody += 1
                if self.look_kind == "join" and self.look_nobody < 2:
                    self.look_next = now + LOOK_RETRY_S
                else:
                    self._end_look(nobody=True)
                    if self.entry:          # match hands out our own entry too: it is gone, or was just taken
                        self.entry_lost, self.mm_plan = True, ["status"]
            elif self.L.ext and tuple(r) == tuple(self.L.ext):
                self.look_own = True        # our own entry, popped: past it is the next waiter
                self.look_next = now
            elif self._candidate(tuple(r)):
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
                not any(p.state == "linked" for p in self.L.peers.values())):
            self.alone_n += 1
            self.need_heal = ALONE_S
        elif self.look_kind == "heal":
            if self.look_out:                   # it reached another clique: the ladder starts over
                self.merge_step = 0
            if self.merge_step < MERGE_STEPS:   # until that many heals in a row meet only our own clique
                self.merge_at = self.L.clock() + random.uniform(*MERGE_S) * 2 ** self.merge_step
                self.merge_step += 1
        self.phase, self.look_kind, self.look_cand = "listen", None, None

    def _candidate(self, addr):
        """True if addr is new to us and we are now saying HELLO to it."""
        for p in self.L.active():
            if p.addr == addr or (p.ext_ip == addr[0] and p.ext_port == addr[1]):
                return False
        if any(v.addr == addr for v in self.L.intros.vouched):
            return False                # being introduced: a first contact beside it would fight its handshake
        if any(c.addr == addr for c in self.L.contact.cands):
            return True
        lan = addr[1] if self.L.ext and addr[0] == self.L.ext[0] else 0     # same public address: no hairpin assumed
        self.L.contact.cands.append(Candidate(addr, self.L.clock(), lan, lobby=True))
        return True

    def linked(self, p):
        self.alone_n = 0
        self.L.contact.cands = [c for c in self.L.contact.cands if not (
            c.lobby and (c.addr in (p.addr, (p.addr[0], p.ext_port)) or (c.lan_target and c.lan_target == p.ext_port)))]
        if self.phase == "look" and self.look_cand is not None:
            self.look_out = True
            self._end_look()

    def tick(self, now):
        if self.L.ls and self.L.ls.active:
            self.L.presence.last_touch = now           # a lockstep game sends no POLLs: playing it is not being idle
        if not self.on:
            return
        if self.joined:
            why = None
            if not self.L.presence.online:
                why = "the player went offline"
            elif self.L.presence.touch_counts and now - self.L.presence.last_touch >= IDLE_LEAVE_S and self.L.rooms.room() is None:
                # a room member waiting for friends stays: idleness shows, it never drops a seat from a start
                why, self.L.presence.idle_left = "idle for %.0f minutes" % (IDLE_LEAVE_S / 60), True
            elif (not self.L.presence.here and not self.L.relay.playing() and self.L.presence.absent_since is not None and
                  now - self.L.presence.absent_since >= self.L.presence.away_hold_s()):
                why = "our Saturn has been away %.0f minutes" % ((now - self.L.presence.absent_since) // 60)
                self.L.presence.gone_left = True
            elif (not self.L.presence.here and self.L.presence.away_hold_s() > GONE_LEAVE_S and
                  self.L.presence.absent_since is not None and
                  not self.L.presence.hold_said and
                  now - self.L.presence.absent_since >= GONE_LEAVE_S):
                self.L.presence.hold_said = True
                log.info("our Saturn has been away %.0f minutes, %s: its room and seat are held up to %.0f minutes",
                         GONE_LEAVE_S / 60, "reconnecting" if self.L.presence.held_away() else "loading", LOAD_HOLD_S / 60)
            if why:
                self.leave(why)
        elif self.L.presence.online and self.L.presence.here and not self.L.presence.idle_left and not self.L.presence.gone_left:
            self.join()
        if self.joined:
            self.lan_announce(now)
        self._update_door(now)
        if self.mm_busy:
            return
        if self.entry and not (self.joined and self.L.presence.here and not self.L.household.blocked()):
            self.mm_plan = []
            self.mm_issue("timeout")       # never stay waiting while away: a stock wait may follow
            return
        if self.mm_retry_at is not None:
            if now < self.mm_retry_at:
                return
            self.mm_retry_at = None
        if now - self.mm_issued < MM_GAP_S and self.mm_plan != ["timeout"]:  # a taker now is lost
            return
        if self.mm_plan:
            if self.mm_plan[0] != "status" or self.next_status is None or now >= self.next_status:
                self.mm_issue(self.mm_plan.pop(0))
            return
        want = self._want_entry()
        if self.entry and not want and self.phase != "look":
            if not self.L.household.ok():
                self.entry = False      # a household member holds it now; its wait replaced ours
                log.info("the household's lobby entry is held by another helper")
            elif self.door:
                self.mm_issue("timeout")
            else:                       # another member is the door: a pairing made just now still reaches us
                self.mm_plan = ["status", "timeout"]
            return
        if not self.joined:
            return
        if self.L.finder.stun_host and (self.L.ext is None or (self.stun_next is not None and now >= self.stun_next and
                                                    not self.entry)):
            self.mm_issue("stun")
            return
        if self.L.ext is None:
            return
        if self.phase == "look":
            if self.look_cand is not None or now < self.look_next:
                return
            tries = LOOK_TRIES
            if self.look_kind == "heal":        # past every member of our own clique popped first
                tries = min(max(LOOK_TRIES, sum(1 for q in self.L.active() if q.state == "linked") + 1), MAX_PEERS + 1)
            if self.look_tries >= tries or self.L.full():
                self._end_look()
            else:
                self.look_tries += 1
                self.mm_issue("match")
                return
        if want and not self.entry:
            self.mm_issue("wait")
            return
        if not self.entry:
            # not the door: a member that found nobody still heals (match only), as the door would
            if self.door or self.phase != "listen" or not self.L.presence.here or self.L.full():
                return
            if self.need_heal:
                self.need_heal, self.heal_at = None, now + random.uniform(*self.need_heal)
        if self.heal_at is not None and now >= self.heal_at:
            self.heal_at = None
            # after ALONE_S the match goes first: a status waits for its POLL_S step, where such looks meet again
            self.start_look("heal", status=not self.alone_n)
        elif self.merge_at is not None and now >= self.merge_at:
            self.merge_at = None
            self.start_look("heal")
        elif not self.entry:
            return
        elif now >= self.next_rewait:
            if self.L.finder.stun_host:
                self.stun_next = now
            self.start_look("refresh")
        elif now >= self.next_status:
            self.mm_issue("status")

    def deregister(self, room, ip):
        try:
            self.L.finder.service().timeout(room, ip)
            log.info("matchmaker timeout room %s (deregistered)", room)
        except Exception as e:
            log.info("matchmaker timeout room %s failed: %s", room, e)


