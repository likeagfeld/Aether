class FirstContact:
    """HELLO: how two helpers prove who they are and agree on a key. First contact (Diffie-Hellman, only to a candidate of
    ours), or proof of a token we hold: a recent peer's or an introduction's."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.dh_x = int.from_bytes(os.urandom(32), "big")
        self.dh_pub = pow(2, self.dh_x, DH_P).to_bytes(DH_LEN, "big")
        self.hs = {}                    # helper id -> Handshake
        self.firsts = {}                # ... -> its last first-contact one, though an introduction's may have replaced it
        self.cands = []                 # addresses we say HELLO to: Candidates
        self.next_idx = 1
        self.started = links.clock()
        self.relink_next = {}           # helper id -> when a recent peer is called again

    def _tokens(self, hid):
        """Tokens a HELLO from hid may prove: a live link's or a recent peer's, and a handshake's in progress."""
        out = []
        p = self.L.peers.get(hid)
        if p is not None and p.state != "gone":
            out.append(p.token)
        elif self.L.known.is_recent(hid):
            out.append(self.L.known.recent[hid]["token"])
        for h in (self.hs.get(hid), self.firsts.get(hid)):
            if h is not None and h.pending() and h.key not in out:
                out.append(h.key)
        return out

    def hello(self, addr, n, echo=NO_NONCE, key=None, first=False, reply=False, target=0, lan=False):
        ext = self.L.ext[1] if self.L.ext else 0
        flags = (HELLO_REPLY if reply else 0) | (HELLO_FIRST if first else 0) | (HELLO_LAN if lan else 0)
        head = struct.pack(">BBHH", self.L.version, flags, target, ext) + n + echo + (self.dh_pub if first else b"")
        mac = _mac(key, b"hello", self.L.hid, head)[:HELLO_MAC] if key else bytes(HELLO_MAC)
        self.L._sendto(DGRAM + bytes([D_HELLO]) + self.L.hid + head + mac, addr)
        self.L.stats["hello_tx"] += 1

    def say_hello(self, now):
        """To each candidate, again every HELLO_S; one that never answers is dropped, and a FIND may end with it."""
        for c in list(self.cands):
            if now >= c.deadline:
                self.cands.remove(c)
                why = HOUSE_WHY[self.L.household.mode()] if c.lan_target or self.L.household.path_blocked(c.addr) else ""
                log.info("candidate %s:%d did not answer HELLO in %.0fs: %s", c.addr[0], c.addr[1], CANDIDATE_S,
                         why or "not a switchboard")
                if c.lobby:
                    if self.L.lobby.look_cand == c.addr:
                        self.L.lobby.look_cand = None   # a dead helper's entry: look again
                    continue
                if self.L.finder.find and not self.cands:
                    f = self.L.finder.find
                    self.L.finder.find = None
                    log.info("FIND ended: nobody answered")
                    self.L.flags = (self.L.flags & ~(F_FINDING | F_RESULTS)) | F_FIND_NONE
                    if f.role != ROLE_DIRECT and self.L.ext:
                        threading.Thread(target=self.L.lobby.deregister, args=(f.room, self.L.ext[0]), daemon=True).start()
                continue
            if now >= c.next_hello:
                c.next_hello = now + HELLO_S
                if not self.L.household.path_blocked(c.addr):
                    self.hello(c.addr, c.n, first=True)
                if c.lan_target and self.L.household.mode() != "internet":
                    if not self.L.household.early(c.since, now):
                        self.L.intros.lan_hello(c.lan_target, c.n, first=True)

    def add_candidate(self, addr, lan_target=0):
        now = self.L.clock()
        for p in self.L.active():
            if p.addr == addr or (p.ext_ip == addr[0] and p.ext_port == addr[1]):    # as Lobby._candidate
                self.resolve(p)
                return
        self.cands.append(Candidate(addr, now, lan_target))

    def resolve(self, p):
        """The current find reached p: new since it started, or a peer we already had."""
        if not self.L.finder.find:
            return
        known = p.gen < self.L.finder.find.gen
        log.info("FIND reached %s%s", p.label(), " (already linked: no new link)" if known else "")
        self.L.finder.find.stop.set()
        self.L.finder.find = None
        self.cands = []
        self.L.flags = (self.L.flags & ~(F_FINDING | F_RESULTS)) | (F_FIND_KNOWN if known else F_FIND_FOUND)

    def first_candidate(self, addr, ext_port):
        lan = ipaddress.ip_address(addr[0]).is_private
        for c in self.cands:
            if c.addr == addr or (lan and c.lan_target and c.lan_target == ext_port):
                return c        # the matchmaker's answer, or that helper on our own LAN (one NAT, no hairpin)
        return None

    def loose_candidate(self, addr, ext_port):
        """A public address whose router rewrote the source port: the one candidate at its IP and claimed port."""
        if _private(addr[0]):
            return None
        hits = [c for c in self.cands if c.addr == (addr[0], ext_port)]
        return hits[0] if len(hits) == 1 else None

    def _pair_key(self, pub, hid):
        shared = pow(pub, self.dh_x, DH_P).to_bytes(DH_LEN, "big")
        return hashlib.sha256(b"sbl2 pair" + shared + min(hid, self.L.hid) + max(hid, self.L.hid)).digest()

    def _verify(self, key, hid, head, mac):
        return key is not None and hmac.compare_digest(_mac(key, b"hello", hid, head)[:HELLO_MAC], mac)

    def _keeps(self, hid, h, now):
        """First contact and an introduction may reach the same two helpers at once. As with two introductions the lower
        helper id keeps the one it heard first and the other follows, so both end on one key. Only for a moment: the
        other's answer may be lost."""
        return self.L.hid < hid and h.pending() and now - h.t < HS_KEEP_S

    def on_hello(self, hid, addr, body, now):
        if len(body) < 22:
            if not self.L.strangers.ignoring(addr, now):
                self.L.strangers.strike(addr, now, "a HELLO too short")
            return
        ver, flags, target, ext_port = struct.unpack(">BBHH", body[:6])
        if target and (self.L.ext is None or target != self.L.ext[1]):
            return                      # a LAN broadcast for another helper
        first, reply = flags & HELLO_FIRST, flags & HELLO_REPLY
        n, echo = body[6:14], body[14:22]
        off = 22 + (DH_LEN if first else 0)
        if len(body) != off + HELLO_MAC or n == NO_NONCE:
            if not self.L.strangers.ignoring(addr, now):
                self.L.strangers.strike(addr, now, "a malformed HELLO", ext_port)
            return
        head, mac = body[:off], body[off:]
        p = self.L.peers.get(hid)
        live = p if p is not None and p.state != "gone" else None
        if self.L.household.path_blocked(addr) and not (live and live.state == "linked" and live.addr == addr):
            if live is None or live.state != "linked":
                self.L.strangers.refuse(HOUSE_WHY[self.L.household.mode()], addr, ext_port)
            return
        if self.L.household.hold(hid, addr, body, live, now):
            return
        h = self.hs.get(hid)
        keys = self._tokens(hid)
        key = next((k for k in keys if self._verify(k, hid, head, mac)), None)
        authed = key is not None
        key = key or (keys[0] if keys else None)
        if not authed and first:
            cand = self.first_candidate(addr, ext_port)
            if live is not None:
                if cand is not None:
                    self.resolve(live)     # the find reached a player already linked: no second link
                return
            if h is not None and h.vouch is not None and self._keeps(hid, h, now):
                return
            loose = None if cand is not None else self.loose_candidate(addr, ext_port)
            cand = cand or loose
            if cand is None and self.L.strangers.ignoring(addr, now):
                return                      # struck out; a find of ours to it still gets through (cand)
            if cand is None and self.L.lobby.lan_ok(addr, flags, echo):
                if not self.L.strangers.lan_cand_ok(addr, now):
                    self.L.stats["lan_capped"] += 1
                    self.L.strangers.refuse("LAN first contacts arriving too fast", addr, ext_port)
                    return
                cand = Candidate(addr, now, lobby=True)
                if echo == self.L.lobby.lan_n:
                    cand.n = self.L.lobby.lan_n         # an answer to our announce: it echoes the announce's nonce
                self.cands.append(cand)
            if cand is None:
                self.L.strangers.refuse("first contact, but not from the player our find is reaching", addr, ext_port)
                return
            pub = int.from_bytes(body[22:22 + DH_LEN], "big")
            if not 1 < pub < DH_P - 1:
                self.L.strangers.refuse("bad first-contact key", addr, ext_port)
                # struck only from a LAN address
                self.L.strangers.strike(addr, now, "a bad first-contact key", ext_port)
                return
            old = self.firsts.get(hid)
            if (h is None or h.pub != pub) and old is not None and old.pub == pub:
                h = self.hs[hid] = old      # the key is there: no second key agreement
                h.t = now
            elif h is None or h.pub != pub:
                if not self.L.strangers.dh_ok(addr, now):
                    self.L.stats["dh_capped"] += 1
                    self.L.strangers.refuse("first contacts arriving too fast", addr, ext_port)
                    return
                h = Handshake(self._pair_key(pub, hid), cand.n, pub=pub, until=now + PENDING_S, t=now)
                self.hs[hid] = self.firsts[hid] = h
                h.lan = cand.addr != addr and loose is None
                if loose is not None:
                    log.info("HELLO from %s:%d answers our find's %s:%d (its router rewrote the port)", addr[0],
                             addr[1], cand.addr[0], cand.addr[1])
            key = h.key
            authed = self._verify(key, hid, head, mac)
            if echo != NO_NONCE and not authed:
                self.L.strangers.refuse("first-contact reply that does not match", addr, ext_port)
                self.L.strangers.strike(addr, now, "a first-contact reply that does not match", ext_port)   # as above
                return
        elif not authed:
            was = h.vouch if h is not None and live is None else None
            met = h is not None and h.pub is not None and live is None      # in a first contact with it
            alone = live is None and was is None and self.L.known.recent_at(hid, addr)     # it may not have our token
            v = self.L.intros.vouch_for(hid, head, mac) if key is None or was is not None or met or alone else None
            if was is not None and v is not None and v.addr != was.addr:
                v = None                    # not another introduction of the same helper
            if v is None:
                if not self.L.strangers.ignoring(addr, now):
                    self.L.strangers.refuse("wrong token for %s" % hid.hex()[:8] if keys else
                                          "no token we issued or were vouched", addr, ext_port)
                    self.L.strangers.strike(addr, now, "a HELLO with the wrong token" if keys else
                                          "a HELLO with no token of ours", ext_port)
                return
            if self.L.clock() < self.L.hung_up.get(hid, 0):
                self.L.strangers.refuse("introduced, but we hung up on it", addr, ext_port)
                return
            if was is not None and self.L.hid < hid:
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
                self.hello(addr, echo, n, key, reply=True)
            if self.L.finder.find and (self.first_candidate(addr, ext_port) or self.loose_candidate(addr, ext_port)):
                self.resolve(live)
            return
        if authed and echo == h.n:
            self._establish(hid, addr, h, n, ext_port, ver, reply, now)
            return
        self.hello(addr, h.n, n, key, first=h.pub is not None)

    def _establish(self, hid, addr, h, theirs, ext_port, ver, reply, now):
        """hid proved the token on a HELLO answering our nonce: a new session (a new link, or a rekey)."""
        mine = h.n
        lo, hi = (mine, theirs) if self.L.hid < hid else (theirs, mine)
        sess = _mac(h.key, b"session", lo, hi)
        t = self.L.household.tries.pop(hid, None)
        why = HOUSE_LATE if t is not None and t[3] and _private(addr[0]) else ""
        if self.L.household.mode() == "auto" and self.L.ext:
            if why:
                # the next links do not wait for it (saved below)
                self.L.household.dead = (self.L.ext[0], self.L.wall())
                log.info("the public address did not answer from inside this house: Saturns here link over the home "
                         "network at once, and it is tried again after %.0f h", HOUSE_RETRY_S / 3600)
            elif addr[0] == self.L.ext[0] and self.L.household.dead:
                self.L.household.dead = None                          # it answers from inside after all
        p = self.L.peers.get(hid)
        moved = p is not None and p.state != "gone" and _private(p.addr[0]) != _private(addr[0])
        if p is not None and p.state != "gone":
            log.info("%s: new session (its helper restarted, or we did)", p.label())
            if p.state == "lost":
                p.state, p.since = "linked", now
                self.L.relay.back(p)
        else:
            if self.L.full():
                log.info("HELLO from %s:%d refused: %d peers already", addr[0], addr[1], MAX_PEERS)
                return
            if p is not None:
                del self.L.peers[hid]
            p = self.L.peers[hid] = Peer(self._new_idx(), hid, addr, now, h.key)
            p.ext_port = ext_port       # Lobby.linked compares it
            r = self.L.known.recent.get(hid)
            if h.pub is not None:
                p.found = p.intro_due = True
                p.gen = self.L.finder.gen if self.L.finder.find else 0
                if r is not None:
                    log.info("first contact again from %s: its old token and played mark are dropped", hid.hex()[:8])
                log.info("linked to %s (helper ver %d%s)", p.label(), ver, ", via LAN broadcast" if h.lan else "")
                self.resolve(p)
                self.L.lobby.linked(p)
            elif h.vouch is not None:
                p.vouched_by, p.name = h.vouch.by, h.vouch.name
                self.L.view.adopt_name(p, h.vouch.name)
                self.L.intros.lan_tries.pop(h.vouch.addr[1], None)
                by = self.L.peers.get(h.vouch.by)
                log.info("introduced link to %s (vouched for by %s)", p.label(), by.label() if by else h.vouch.by.hex())
            else:
                if r is not None:
                    p.name, p.played = r["name"], r["played"]
                self.L.stats["relinks"] += 1
                log.info("relinked to recent peer %s (helper ver %d%s)", p.label(), ver,
                         "; played with before" if p.played else "")
        at = (addr, h.vouch.addr if h.vouch is not None else addr)      # its router may have changed the port
        self.L.intros.vouched = [v for v in self.L.intros.vouched if v.hid != hid and v.addr not in at]
        p.sess, p.sess_nonces, p.ver = sess, (theirs, mine), ver
        p.tx_ctr = p.rx_max = p.rx_mask = p.rx_ctr = 0
        p.room_ctr = None
        p.addr, p.last_rx, p.ext_port, p.house_why = addr, now, ext_port, why
        if moved and self.L.household.is_member(p):
            log.info(self.L.household.line(p))
        self.firsts.pop(hid, None)
        self.hs[hid] = Handshake(h.key)  # a fresh nonce: a replay of this exchange proves nothing
        self.L.known.save_later()
        if not reply:
            self.hello(addr, mine, theirs, h.key, reply=True)
        self.L._info(p)

    def _new_idx(self):
        used = {p.idx for p in self.L.peers.values()}
        while self.next_idx in used or self.next_idx in (0, 0xFF):
            self.next_idx = self.next_idx % 254 + 1
        idx = self.next_idx
        self.next_idx = idx % 254 + 1
        return idx

    def expire(self, now):
        for hs in (self.hs, self.firsts):
            for hid, h in list(hs.items()):
                if h.until is not None and now >= h.until:
                    del hs[hid]

    def relink(self, now):
        """HELLO to recent peers we hold no link to (a restart on either side), as the matchmaker's answer would."""
        if self.L.full():
            return
        held = {p.addr: p for p in self.L.peers.values() if p.state == "linked"}
        taken = set(held) | {(a[0], p.ext_port) for a, p in held.items()}
        for hid, r in list(self.L.known.recent.items()):
            p = self.L.peers.get(hid)
            if (p is not None and p.state == "linked") or not self.L.known.is_recent(hid):
                continue
            addr = p.addr if p is not None else r["addr"]
            real = (addr[0], p.ext_port if p is not None else r.get("ext_port", 0))
            if not real[1] or real == addr or real in taken or _private(addr[0]):
                real = None             # else its forwarded port: its router may have dropped the one it rewrote to
            if addr in held and real is None:
                log.info("recent peer %s forgotten: %s holds its address %s:%d now", hid.hex()[:8],
                         held[addr].label(), addr[0], addr[1])
                self.L.known.forget(hid)
                continue
            if self.L.household.path_blocked(addr):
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
            if (_lan(addr[0]) and self.L.household.mode() == "auto" and self.L.household.ip() is None and
                    self.L.finder.stun_host and self.L.household.asked_stun is None and not self.L.lobby.mm_busy and
                    not self.L.household.inside()):
                self.L.household.asked_stun = now       # Automatic: our public address first, and we do not know it yet
                self.L.lobby.mm_issue("stun")
            if _lan(addr[0]) and self.L.household.first(now):
                # Automatic: a helper last linked on our LAN is called at our public address first, on its
                # forwarded port (an older state file has none: the port it has at home)
                t = self.L.household.tries.setdefault(hid, [now, None, None, False])
                ip, port = self.L.household.ip(), (p.ext_port if p is not None else r.get("ext_port", 0)) or addr[1]
                if ip is not None and (ip, port) not in taken:
                    t[3] = True
                    self.hello((ip, port), h.n, key=h.key)
                if now - t[0] < HOUSE_PUBLIC_S:
                    self.relink_next[hid] = min(self.relink_next[hid], t[0] + HOUSE_PUBLIC_S)
                    continue
            if addr not in held:
                self.hello(addr, h.n, key=h.key)
            if real:
                self.hello(real, h.n, key=h.key)
                if self.L.strangers.log_once(("relink", hid), now, INTRO_LOG_S):
                    log.info("recent peer %s at %s:%d is called at %s:%d too (its forwarded port)",
                             hid.hex()[:8], addr[0], addr[1], real[0], real[1])


