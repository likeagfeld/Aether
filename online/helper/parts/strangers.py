class Strangers:
    """Addresses we hold no link to: what is refused, what is logged of it, and whose packets are ignored for a while (too
    many bad ones, too many first contacts)."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.refused = {}               # (why, IP) -> held until (log_once), least recently logged first
        self.lines = [0.0, 0, 0]        # this window's end, refused-HELLO lines in it, and those not logged
        self.strikes = {}               # IP -> [strikes, first strike, ignored until]
        self.dh_starts = collections.deque()    # (when, IP): first-contact key agreements in DH_WINDOW_S
        self.lan_starts = collections.deque()   # (when, IP): LAN-lobby candidates made in LAN_CAND_WINDOW_S

    def refuse(self, why, addr, ext_port=None):
        self.L.stats["refused"] += 1
        now = self.L.clock()
        key = (why, addr[0])
        if now <= self.refused.get(key, -1e9):
            return                      # this reason from this IP was logged in the last REFUSED_LOG_S
        w = self.window(now)
        if w[1] >= REFUSED_LINES_MAX:
            w[2] += 1
            return
        w[1] += 1
        self.log_once(key, now, REFUSED_LOG_S)
        if ext_port is None:
            log.info("HELLO from %s:%d ignored: %s", addr[0], addr[1], why)
            return
        pend = ", ".join("%s:%d" % c.addr for c in self.L.contact.cands[:4]) + (
            " and %d more" % (len(self.L.contact.cands) - 4) if len(self.L.contact.cands) > 4 else "")
        log.info("HELLO from %s:%d ignored: %s (it claims port %d; pending: %s)", addr[0], addr[1], why, ext_port,
                 pend or "none")

    def window(self, now):
        """[ends, lines, not logged] for refused-HELLO lines this REFUSED_LOG_S; a new window logs the last count."""
        w = self.lines
        if now >= w[0]:
            if w[2]:
                log.info("%d more refused HELLOs not logged (at most %d lines per %.0f s)", w[2], REFUSED_LINES_MAX,
                         REFUSED_LOG_S)
            w[0], w[1], w[2] = now + REFUSED_LOG_S, 0, 0
        return w

    def log_once(self, key, now, hold):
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

    def known(self, addr):
        """An address we hold a link to, recently held one, or are reaching (a find, an introduction): never struck."""
        return (any(p.addr == addr and p.state != "gone" for p in self.L.peers.values()) or
                any(c.addr == addr for c in self.L.contact.cands) or any(v.addr == addr for v in self.L.intros.vouched) or
                any(r.get("addr") == addr for r in self.L.known.recent.values()))

    def blocked(self, addr, now):
        e = self.strikes.get(addr[0])
        return e is not None and now < e[2]

    def ignoring(self, addr, now):
        """True (and counted) when addr's IP struck out and addr is not one we know (its IP stays blocked)."""
        if not self.strikes or not self.blocked(addr, now) or self.known(addr):
            return False
        self.L.stats["blocked"] += 1
        return True

    def strike(self, addr, now, why, ext_port=None):
        if self.known(addr) or (ext_port and self.L.contact.loose_candidate(addr, ext_port)):
            return
        ip = addr[0]
        e = self.strikes.get(ip)
        if e is None or (now - e[1] > STRIKE_WINDOW_S and now >= e[2]):
            if e is None and len(self.strikes) >= STRIKE_ADDRS_MAX:
                self._trim(now)
            self.strikes.pop(ip, None)
            e = self.strikes[ip] = [0, now, 0.0]
        e[0] += 1
        self.L.stats["struck"] += 1
        if e[0] >= STRIKES_MAX and now >= e[2]:
            e[0], e[1], e[2] = 0, now, now + STRIKE_BLOCK_S
            log.info("%s ignored for %.0f s: %d bad packets (last from port %d: %s)", ip, STRIKE_BLOCK_S,
                     STRIKES_MAX, addr[1], why)

    def _trim(self, now):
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

    def dh_ok(self, addr, now):
        """Room for one more first-contact key agreement from addr's IP (DH_IP_MAX each, DH_GLOBAL_MAX in all)."""
        return self._rate_ok(self.dh_starts, addr[0], now, DH_WINDOW_S, DH_IP_MAX, DH_GLOBAL_MAX)

    def lan_cand_ok(self, addr, now):
        """Room for one more LAN-lobby candidate from addr's IP (LAN_CAND_IP_MAX each, LAN_CAND_MAX in all)."""
        return self._rate_ok(self.lan_starts, addr[0], now, LAN_CAND_WINDOW_S, LAN_CAND_IP_MAX, LAN_CAND_MAX)


