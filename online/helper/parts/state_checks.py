class StateChecks:
    """Are the consoles in step: each hook's checks of its game's state, sent to the host, which compares them."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.next = {}                  # host: source -> the next check (run / 4) it lacks of it
        self.due = set()                # host: sources whose checks came and are not acknowledged yet
        self.ack = None                 # a seat: the host's word of it (None: it never said one)
        self.sent = (-1, 0.0)           # a seat: the last run whose check went, and when
        self.off = False                # a seat: the host takes none (an older helper)
        self.told = set()               # host: sources said not to be compared

    def own(self):
        """Host: our own console's checks into the compare."""
        if self.ls.relay is None:
            return
        f = self.ls.feed
        self.ls.relay.parts = self.ls.relay.parts or f.parts     # every console runs the host's disc
        for fr, h in f.hashes:
            self.ls.relay.put_hash(self.ls.src, fr, h)
        f.hashes = []

    def tail(self, p, now):
        """D_LS_EDGE's tail for p. A seat's to the host: EDGE_CHECKS, run / 4 of its first check not acknowledged, a
        count, a byte each (FF: its console sent none at that run). The host's: EDGE_CHECKS, the next it lacks of
        p's."""
        if self.ls.host:
            src = self.ls.recv.get(p.hid)
            if src not in self.due:
                return b""
            self.due.discard(src)
            return struct.pack(">BI", EDGE_CHECKS, self.next[src])
        h = self.ls.feed.hashes if self.ls.feed is not None and p.hid == self.ls.host_hid else []
        if not h or h[-1][0] == self.sent[0] and now - self.sent[1] < EDGE_CHECKS_S:
            return b""
        if self.ack is None and len(h) >= LS_CHECKS_KEEP:
            if not self.off:
                self.off = True
                log.info("lockstep %08X: our Saturn's checks are not compared: the host's helper takes none "
                         "(update it)",
                         self.ls.sid)
            return b""
        self.sent = (h[-1][0], now)
        k, vals = h[0][0] >> 2, bytearray()
        for r, v in h:
            i = (r >> 2) - k
            if i >= 255:
                break
            vals.extend(b"\xff" * (i - len(vals)))
            vals.append(v)
        return struct.pack(">BIB", EDGE_CHECKS, k, len(vals)) + vals

    def on_checks(self, p, src, tail):
        if len(tail) < 5 or tail[0] != EDGE_CHECKS:
            return                      # none, or a later helper's
        k = struct.unpack(">I", tail[1:5])[0]
        if not self.ls.host:
            if p.hid == self.ls.host_hid:
                self.ack = k
                self.ls.feed.hashes = [x for x in self.ls.feed.hashes if x[0] >> 2 >= k]
            return
        n = tail[5] if len(tail) > 5 else 0
        if not n or len(tail) < 6 + n:
            return
        r, have, x = self.ls.relay, self.next.get(src, 0), self.ls.edge.dropped_at(src)
        for i in range(max(k, have), k + n):
            # a dropped seat's console may have played pads from its drop frame on that nobody else did
            if tail[6 + i - k] != 0xFF and 4 * i < r.frame_now() + LS_KEEP and (x is None or 4 * i < x):
                r.put_hash(src, 4 * i, tail[6 + i - k])
        self.next[src] = min(max(have, k + n), 0xFFFFFFFF)
        self.due.add(src)

    def watch(self):
        """Host: each console whose checks are not compared, said once (again when it was since)."""
        r = self.ls.relay
        if r is None or not self.ls.active or r.frame_now() < LS_KEEP:
            return
        no = dict((s, w) for s, w in r.unchecked().items() if w)
        for s in sorted(set(no) - self.told):
            log.info("lockstep %08X: checks not compared: %s (%s)", self.ls.sid, no[s] % self.ls._src_name(s),
                     "seat %d" % (s + 1) if s < self.ls.seats else "watching")
        self.told = set(no)


