class ClassicRelay:
    """A classic NetLink game between two consoles: the match (both sides' GO), then its bytes as they come, and a call
    that drops and comes back."""

    def __init__(self, links):
        self.L = links
        self.patch = None               # Patch, pending or active
        self.done = collections.OrderedDict()   # relay id -> an ended one, whose late bytes are counted

    def _go_body(self, game, mine, theirs, nonce):
        return struct.pack(">IIII", game, mine, theirs, nonce)

    def _send_go(self, p, body, reply=False):
        self.L._send(D_GO, body + bytes([GO_REPLY if reply else 0]), p)
        self.L.stats["go_tx"] += 1

    def try_match(self):
        if self.patch or self.L.partner.ready_for is None or self.L.local["where"] != W_SWITCHBOARD:
            return
        p = self.L.peers.get(self.L.partner.ready_for)
        game = self.L.local["game"]
        if p is None or not self.L.partner.they_ready(p) or p.game != game:
            self.L.partner.go_sent = None
            return
        key = (p.hid, game, self.L.partner.epoch, p.epoch)
        now = self.L.clock()
        if self.L.partner.go_sent is None or self.L.partner.go_sent[0] != key:
            self.L.partner.go_sent = [key, struct.unpack(">I", os.urandom(4))[0] | 1, now]
        if now >= self.L.partner.go_sent[2]:
            self.L.partner.go_sent[2] = now + GO_RESEND_S
            self._send_go(p, self._go_body(game, self.L.partner.epoch, p.epoch, self.L.partner.go_sent[1]))
        g = p.go
        if g and g[0] == game and g[2] == self.L.partner.epoch and g[1] == p.epoch:
            self._commit(p, game, self.L.partner.go_sent[1], g[3])

    def _commit(self, p, game, mine, theirs):
        master = (mine, self.L.hid) > (theirs, p.hid)
        seed = mine if master else theirs
        body = self._go_body(game, self.L.partner.epoch, p.epoch, mine)
        self.patch = Patch(p.hid, p.idx, p.name, game, master, seed, (mine ^ theirs) or 1, body)
        self.patch.theirs = theirs
        self.L.partner.go_sent = None
        self._send_go(p, body)
        log.info("match with %s in %08X: %s, seed %08X, relay %08X; START waits for our Saturn's POLL", p.label(),
                 game, "master" if master else "slave", seed, self.patch.pid)

    def on_go(self, p, body):
        if len(body) < 16:
            return
        g = struct.unpack(">IIII", body[:16])
        pt = self.patch
        if pt and pt.hid == p.hid:
            if g[3] == pt.theirs and not body[16:17] == bytes([GO_REPLY]):
                self._send_go(p, pt.my_go, reply=True)  # it has not seen ours yet; a reply is never answered
            return
        p.go = g
        self.try_match()

    def start_body(self):
        """START for our Saturn's POLL while a match waits for its GO, else None."""
        pt = self.patch
        if not pt or pt.active:
            return None
        nm = pt.name.encode("ascii", "replace")[:12]
        return struct.pack(">BIBI", pt.idx, pt.game, int(pt.master), pt.seed) + nm + bytes(12 - len(nm))

    def go(self, idx, game):
        pt = self.patch
        if not pt or pt.active or pt.idx != idx or pt.game != game or pt.hid not in self.L.peers:
            return False
        pt.active = True
        self.L.partner.ready_for = None
        p = self.L.peers[pt.hid]
        self.L.partner.want_done_t = max(self.L.partner.want_t, p.want_t, self.L.partner.want_done_t)
        self.L.partner.forget_pick()      # the pick is used up
        if pt.peer_joined:
            self.L.mark_played(self.L.peers[pt.hid])
        log.info("relay %08X to %s begins (our Saturn's GO)", pt.pid, self.L.peers[pt.hid].label())
        self.L.set_local(where=W_PLAYING, partner=pt.hid)
        return True

    def flush_early(self):
        pt = self.patch
        if pt and pt.active and pt.early:
            data, pt.early = bytes(pt.early), bytearray()
            if not self.L.line.deliver(data):
                pt.dropped += len(data)

    def send(self, data):
        """Our Saturn's bytes to the patched peer; dropped (and counted) when there is none."""
        pt = self.patch
        p = self.L.peers.get(pt.hid) if pt and pt.active else None
        if p is None or p.state == "gone":
            self.L.stats["relay_dropped"] = self.L.stats.get("relay_dropped", 0) + len(data)
            return
        for i in range(0, len(data), DATA_CHUNK):
            chunk = bytes(data[i:i + DATA_CHUNK])
            pt.hist.appendleft((pt.tx_seq, chunk))
            pt.tx_seq += 1
            pt.tx_bytes += len(chunk)
            body = struct.pack(">I", pt.pid) + b"".join(struct.pack(">IH", q, len(c)) + c for q, c in pt.hist)
            for _ in range(2):
                self.L._send(D_DATA, body, p)
            self.L.stats["data_tx"] += 2

    def on_data(self, p, body):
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
            self.L.stats["ignored"] += 1
            return
        self.L.stats["data_rx"] += 1
        for q, payload in sorted(entries):
            if q < target.rx_next:
                continue
            target.lost += q - target.rx_next
            target.rx_next = q + 1
            if old is not None:
                old.late += len(payload)
                old.last_late = self.L.clock()
            elif pt.active:
                pt.rx_bytes += len(payload)
                if not self.L.line.deliver(payload):
                    pt.dropped += len(payload)
            elif len(pt.early) + len(payload) <= EARLY_MAX:
                pt.rx_bytes += len(payload)
                pt.early += payload
            else:
                pt.dropped += len(payload)

    def end(self, why):
        """Ends the relay (or the pending start); returns its game, or 0."""
        pt, self.patch = self.patch, None
        if pt is None:
            return 0
        p = self.L.peers.get(pt.hid)
        log.info("relay %08X to %s ended (%s): %s", pt.pid, p.label() if p else pt.name, why, pt.summary())
        self.done[pt.pid] = pt
        while len(self.done) > DONE_KEEP:
            self.done.popitem(last=False)
        if pt.active:
            self.L.local["partner"] = NO_HID
            self.L._info_all()
            self.L.on_game_over(pt.game, why)
        return pt.game

    def hold(self, why, tell=True, hang_up=False, lost=False):
        """Our Saturn's call is down mid-game: keep the relay for the game's redial. tell: the peer mirrors it."""
        pt = self.patch
        if not pt or not pt.active or pt.held_since is not None:
            return
        pt.held_since = self.L.clock()
        if tell:
            pt.drops += 1
            pt.lost_drop = lost
            self.send_hangup(pt)
        log.info("relay %08X held (%s): waiting up to %.0fs for the game to call back", pt.pid, why, HELD_S)
        if hang_up:
            self.L.line.hangup()

    def send_hangup(self, pt):
        p = self.L.peers.get(pt.hid)
        if p and p.state != "gone":
            for _ in range(3):
                self.L._send(D_HANGUP, struct.pack(">IHB", pt.pid, pt.drops, int(pt.lost_drop)), p)

    def resume(self):
        """A new local call while the relay is live: the game's redial. Returns the game."""
        pt = self.patch
        if not pt or not pt.active:
            return 0
        p = self.L.peers.get(pt.hid)
        held = " after %.1fs" % (self.L.clock() - pt.held_since) if pt.held_since is not None else ""
        pt.held_since = None
        pt.resumes += 1
        log.info("relay %08X to %s: the game called back%s; relay resumed (call-back %d)", pt.pid,
                 p.label() if p else pt.name, held, pt.resumes)
        return pt.game

    def on_hangup(self, p, body):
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
        self.hold("its call dropped", tell=False, hang_up=True)

    def back(self, p):
        pt = self.patch
        if pt and pt.active and pt.hid == p.hid and pt.drops:
            self.send_hangup(pt)       # it may have missed our call dropping while it was lost

    def end_held(self, why):
        held = self.patch is not None and self.patch.held_since is not None
        self.end(why)
        if held:
            self.L.set_local(where=W_AWAY, partner=NO_HID)

    def playing(self):
        return bool(self.patch and self.patch.active)

    def tick(self, now):
        pt = self.patch
        if pt and pt.held_since is not None and now - pt.held_since > HELD_S:
            self.end_held("the game did not call back")

    def log_late(self, now):
        for pt in self.done.values():
            if pt.late != pt.late_logged and now - pt.last_late > 2.0:
                pt.late_logged = pt.late
                log.info("relay %08X: %d B arrived from the peer after it ended", pt.pid, pt.late)


