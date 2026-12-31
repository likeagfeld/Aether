class Household:
    """The other helpers behind our public address, and "Saturns in this house link over": which new links may be made,
    and by which way first. A link that is up stays."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.choice = "auto"            # HOUSE_MODES
        self.saved_ip = None            # the public IP the state file had: "home" needs it before STUN answers
        # Automatic: hid -> [since, addr, body, tried]: the public address of a helper on our LAN has its turn first;
        # its last HELLO from the home network is held meanwhile; tried: we do say HELLO to that public address
        # (False: not looked at yet, None: there is none to try)
        self.tries = {}
        self.dead = None                # (our public IP, wall time): it did not answer from inside; in the state file
        self.asked_stun = None          # when STUN was asked for a relink: once (no internet, no answer)
        self.forced = False             # --lan-addr was given: Automatic, whatever the choice says

    def choose(self, mode):
        if mode not in list(HOUSE_MODES):
            raise ValueError(mode)
        if mode != self.choice:
            log.info("Saturns in this house link over: %s -> %s", HOUSE_MODES[self.choice], HOUSE_MODES[mode])
            self.choice = mode
            self.L.known.save()

    def mode(self):
        return "auto" if self.forced else self.choice

    def ip(self):
        ext = getattr(self.L, "ext", None)
        return ext[0] if ext else self.saved_ip

    def path_blocked(self, addr):
        """The setting forbids a new link at addr: a LAN address, or (home) our own public one."""
        mode = self.mode()
        return _private(addr[0]) if mode == "internet" else mode == "home" and addr[0] == self.ip()

    def inside(self):
        """Seconds until the public path is tried again after it did not answer from inside this house; 0: now."""
        dead = self.dead
        if dead is None:
            return 0
        ip = self.ip()
        if ip and ip != dead[0]:
            log.info("our public address changed: the public path between Saturns in this house is tried again")
            self.dead = None
            self.L.known.save()
            return 0
        left = dead[1] + HOUSE_RETRY_S - self.L.wall()
        return left if 0 < left <= HOUSE_RETRY_S else 0     # past it, or a clock that went back

    def line(self, p):
        why = p.house_why
        left = 0 if why or self.mode() != "auto" or not _private(p.addr[0]) else self.inside()
        if left:
            why = HOUSE_INSIDE % ("%.0f h" % (left / 3600) if left >= 3600 else "%.0f min" % max(left / 60, 1))
        return "household link to %s over %s%s" % (p.label(), self.path(p), why)

    def first(self, now):
        """Automatic puts the public path first: our public address is known, or STUN was just asked for it (on
        joining the lobby, or for a relink) and has HOUSE_PUBLIC_S to answer. Not while it is on record that this
        public address does not answer from inside."""
        if self.mode() != "auto":
            return False
        if self.inside():
            return False
        ip = self.ip()
        if ip:
            return not _private(ip)
        asked = [t for t in (self.L.lobby.lan_since if self.L.lobby.joined else None, self.asked_stun) if t is not None]
        return bool(self.L.finder.stun_host) and bool(asked) and now - max(asked) < HOUSE_PUBLIC_S

    def early(self, since, now):
        """Not yet the home network's turn: the public address is tried alone for HOUSE_PUBLIC_S."""
        return now - since < HOUSE_PUBLIC_S and self.first(now)

    def hold(self, hid, addr, body, live, now):
        """Automatic: a HELLO from the home network waits while its helper's public address is tried. True: held."""
        port = struct.unpack(">H", body[4:6])[0]
        if not port or not _lan(addr[0]) or not self.first(now):
            return False                # no public port to try (an older helper, or no STUN answer there)
        if self.L.strangers.blocked(addr, now) and not self.L.strangers.known(addr):
            return False                # struck out: ignored below as ever, and no candidate is made for it
        if live is not None and live.addr == addr and live.state == "linked":
            return False                # the link there is, on its own address
        t = self.tries.get(hid)
        if t is None:
            if len(self.tries) >= DH_GLOBAL_MAX:
                return False
            c = next((c for c in self.L.contact.cands if c.lan_target == port), None)
            t = self.tries[hid] = [c.since if c else now, None, None, c is not None]
        if now - t[0] >= HOUSE_PUBLIC_S:
            return False
        t[1], t[2] = addr, body
        return True

    def tick(self, now):
        for hid, t in list(self.tries.items()):
            if t[2] is None:
                if now - t[0] >= HOUSE_PUBLIC_S + CANDIDATE_S:
                    del self.tries[hid]     # the next HELLO from there begins anew
            elif not self.early(t[0], now):
                addr, body, t[1], t[2] = t[1], t[2], None, None
                self.L.contact.on_hello(hid, addr, body, now)    # the public address did not answer: as it always was
            elif t[3] is False and self.ip():
                t[3] = self._reach(hid, t[1], t[2], now) or None      # None: nothing to try there

    def _reach(self, hid, addr, body, now):
        """A LAN announce we hold (or the answer to ours): a lobby candidate at that helper's public address, and
        our own announce now, so that it tries ours. True: the public address is being tried."""
        flags, port, echo = body[1], struct.unpack(">H", body[4:6])[0], body[14:22]
        p = self.L.peers.get(hid)
        if p is not None and p.state == "linked":
            return False
        pub = (self.ip(), port)
        if any(c.addr == pub for c in self.L.contact.cands):
            return True
        if not (flags & HELLO_FIRST and self.L.lobby.lan_ok(addr, flags, echo) and self.L.strangers.lan_cand_ok(addr, now)):
            return False
        self.L.lobby.lan_next = min(self.L.lobby.lan_next, now)
        return self.L.lobby._candidate(pub)

    @staticmethod
    def path(p):
        return "lan" if _private(p.addr[0]) else "public"

    def paths(self):
        return ", ".join("household link %s %s" % (p.name, self.path(p)) for p in self.L.peers.values()
                         if self.is_member(p))

    def is_member(self, p):
        return (p.members is not None and p.ext_ip is not None and self.L.ext is not None and p.ext_ip == self.L.ext[0]
                and p.state == "linked")

    def ok(self):
        """No household member's Saturn left recently, and we are the one that holds the household's entry."""
        hh = [p for p in self.L.peers.values() if self.is_member(p)]
        for p in hh:
            if not p.lflags & L_PRESENT and p.absent < HOUSE_BLOCK_S:
                return False
        holders = [self.L.hid] + [p.hid for p in hh if p.lflags & L_LOBBY and p.lflags & L_PRESENT and
                                not p.lflags & L_FULL]
        return min(holders) == self.L.hid

    def blocked(self):
        return any(self.is_member(p) and not p.lflags & L_PRESENT and p.absent < HOUSE_BLOCK_S
                   for p in self.L.peers.values())


