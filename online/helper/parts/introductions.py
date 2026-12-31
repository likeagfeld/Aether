class Introductions:
    """Two of our peers that are not linked yet hear of each other from us, with a token for both; and what we do when a
    peer introduces one to us."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.vouched = []               # those introduced to us: Vouches
        self.sent = {}                  # (hid, hid) -> when we last introduced that pair
        self.seen = {}                  # (hid, hid) -> when we first saw that pair unlinked
        self.lan_tries = {}             # public port -> introductions' LAN rounds sent to it, until one links

    def introduce(self, n):
        """An older helper (no member list) is introduced the version 5 way: to the players we played with."""
        if n.members is not None:
            return
        friends = [q for q in self.L.listed() if q is not n and q.played and q.state == "linked" and q.sess]
        for q in friends[:MAX_PEERS - 1]:
            if not self.pair(n, q):
                continue
            log.info("introduced %s to %s (played with them), and them to it", n.label(), q.label())

    def _addr(self, to, about):
        """Where to reaches about, or None while we cannot say."""
        addr = about.addr
        if _private(addr[0]) and not _private(to.addr[0]):
            if not (self.L.ext and about.ext_port):
                return None
            addr = (self.L.ext[0], about.ext_port)    # a helper on our LAN, as the outside reaches it
        elif about.ext_port and addr[0] == about.ext_ip:
            addr = (addr[0], about.ext_port)        # not the port its router gave its packets to us; its claim: port only
        return addr

    def pair(self, a, b):
        """Introduce a and b to each other; nothing is sent unless both halves can be (half is a 30 s dead end)."""
        if self._addr(a, b) is None or self._addr(b, a) is None:
            return False
        token = os.urandom(TOKEN_LEN)
        self._send(a, b, token)
        self._send(b, a, token)
        return True

    def _send(self, to, about, token):
        addr = self._addr(to, about)
        if addr is None:
            return False
        salt = os.urandom(8)
        pad = _mac(to.sess, b"intro", salt)
        nm = self.L.view.shown_name(about).encode("ascii", "replace")[:12]
        body = (salt + bytes(a ^ b for a, b in zip(token, pad)) + socket.inet_aton(addr[0]) +
                struct.pack(">H", addr[1]) + bytes([len(nm)]) + nm)
        for _ in range(3):
            self.L._send(D_INTRO, body, to)
        self.L.stats["intro_tx"] += 1
        return True

    def on_intro(self, p, body, now):
        if len(body) < 47 or self.L.out_of_lobby():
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
        if not _helper_addr(addr) or addr in (tuple(self.L.ext or ()), self._bound()):
            if self.L.strangers.log_once(("intro to", addr), now, INTRO_LOG_S):
                log.info("introduction from %s to %s:%d ignored: no helper's address", p.label(), addr[0], addr[1])
            return
        if self.L.household.mode() == "internet" and _private(addr[0]):
            if self.L.strangers.log_once(("intro to", addr), now, INTRO_LOG_S):
                log.info("introduction from %s to %s:%d ignored: %s", p.label(), addr[0], addr[1],
                         HOUSE_WHY["internet"])
            return
        owner = next((q for q in self.L.peers.values() if q.addr == addr and q.state == "linked"), None)
        if owner is not None:
            key = ("intro of " + _shown(name), addr)        # two helpers behind one public address on one port
            shown = _shown(name).upper()
            same = owner.name and (shown == owner.name.upper() or shown.startswith(owner.name.upper() + "-"))
            if not same and self.L.strangers.log_once(key, now, INTRO_LOG_S):               # re-sent: once
                log.info("introduction of %s at %s:%d ignored: that address is already %s's (two helpers behind one "
                         "public address on one UDP port? give one its own --udp-port and forward it)",
                         _shown(name), addr[0], addr[1], owner.label())
            return
        if self.L.full():
            log.info("introduction from %s to %s ignored: %d peers already", p.label(), _shown(name), MAX_PEERS)
            return
        p.intros = [t for t in p.intros if now - t < VOUCH_S]
        if len(p.intros) >= INTROS_PER_PEER:
            if self.L.strangers.log_once(("intros from", p.hid), now, INTRO_LOG_S):
                log.info("introductions from %s ignored: %d in %.0f s", p.label(), INTROS_PER_PEER, VOUCH_S)
            return
        p.intros.append(now)
        self.L.stats["intro_rx"] += 1
        self.vouched = [v for v in self.vouched if now < v.until][-(MAX_PEERS - 1):] + [
            Vouch(token, addr, _shown(name), p.hid, now)]
        log.info("%s introduced %s at %s:%d", p.label(), _shown(name), addr[0], addr[1])
        self.L.contact.cands = [c for c in self.L.contact.cands if not (c.lobby and c.addr == addr)]
        if self.L.lobby.phase == "look" and self.L.lobby.look_cand == addr:
            self.L.lobby.look_cand, self.L.lobby.look_next = None, now  # a member after all: the look goes on past it

    def vouch_for(self, hid, head, mac):
        now = self.L.clock()
        for v in self.vouched:
            if now < v.until and v.hid in (None, hid) and self.L.contact._verify(v.token, hid, head, mac):
                return v
        return None

    def _bound(self):
        try:
            return tuple(self.L.udp.getsockname()[:2])
        except OSError:
            return None

    def say_hello(self, now):
        """To each helper introduced to us, until it answers or VOUCH_S are over."""
        for v in list(self.vouched):
            if now >= v.until:
                self.vouched.remove(v)
                log.info("introduction to %s at %s:%d ended: no link in %.0fs", v.name, v.addr[0], v.addr[1], VOUCH_S)
            elif now >= v.next_hello:
                v.next_hello = now + (HELLO_S if v.hid is None else RELINK_FAST_S)      # heard: an answer was lost
                if not self.L.household.path_blocked(v.addr):
                    self.L.contact.hello(v.addr, v.n, key=v.token)
                if v.hid is None and self.L.ext and v.addr[0] == self.L.ext[0] and self.L.household.mode() != "internet":
                    if not self.L.household.early(v.until - VOUCH_S, now):
                        self.vouch_lan(v, now)     # one household: our router may not hairpin

    def vouch_lan(self, v, now):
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
        self.lan_hello(port, v.n, key=v.token)

    def lan_hello(self, target, n, key=None, first=False):
        """HELLO broadcast on our LAN for the helper whose public port is target (its LAN port may differ)."""
        for port in set(self.L.lobby.lan_ports) | set(self.L.broadcast_ports) | {target}:
            self.L.contact.hello((self.L.lobby.lan_addr, port), n, key=key, first=first, target=target)

    def mesh(self, now):
        """Introduce every two of our peers that are not linked to each other, if we are the lowest helper id
        linked to both (so one helper does it). Lists come in INFO; an older helper has none and is left out."""
        ps = [q for q in self.L.peers.values() if q.state == "linked" and q.sess and q.members is not None and
              not q.lflags & (L_FULL | L_LEFT)]
        for i, a in enumerate(ps):
            for b in ps[i + 1:]:
                key = (min(a.hid, b.hid), max(a.hid, b.hid))
                if b.hid in a.members or a.hid in b.members:
                    self.seen.pop(key, None)
                    continue
                if min((a.members & b.members) | {self.L.hid}) != self.L.hid:
                    continue
                if now - self.seen.setdefault(key, now) < MESH_SETTLE_S:
                    continue                # lists lag a second: another introduction may already be landing
                if now - self.sent.get(key, -1e9) < MESH_RETRY_S:
                    continue
                if self.pair(a, b):
                    self.sent[key] = now
                    log.info("introduced %s and %s", a.label(), b.label())
        if len(self.sent) + len(self.seen) > 4 * MAX_PEERS * MAX_PEERS:
            self.sent = {k: t for k, t in self.sent.items() if now - t < MESH_RETRY_S}
            self.seen = {}


