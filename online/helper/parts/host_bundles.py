class HostBundles:
    """The host's side of the pads: every seat's come in, each frame's bundle goes out to every console."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.due = False                # a packet of this pass may have completed frames (emit_later)
        self.have = {}                  # helper id -> bundles it holds below this frame (host)
        self.runs = {}                  # source -> its Saturn's latest run, from its LS_IN (host)
        self.pace = None                # host: the frames it may bundle now (LS_BUNDLE_FPS)

    def emit_later(self):
        """What this packet completed goes out once all that waited has been read: tick(), later in the pass, or before
        anything that changes what the next frame is."""
        self.ls.relay.complete()
        self.due = True

    def flush(self):
        if self.due:
            self.due = False
            self.emit()
            self.ls.pump()

    def emit(self):
        r = self.ls.relay
        self.ls.feed.use_said = self.L.active_player and self.ls.edge is None
        r.loc_cool_n = int(LS_LOCAL_COOL_S * self.ls.host_delay.step_rate())
        r.loc_want = self.ls.own_turn.want() if self.ls.own_turn.turns else None
        r.loc_w = ls_local_window(self.ls.host_delay.step_rate())
        if r.loc is not None:
            self.ls.loc_void = max(self.ls.loc_void,
                                   r.loc["lim"] + int(LS_LOCAL_SETTLE_S * self.ls.host_delay.step_rate()))
        shift = r.shift
        now = self.L.clock()
        if self.pace is None:
            self.pace = Bucket(LS_BUNDLE_FPS, LS_BUNDLE_BURST, now)
        frames = r.emit(self.pace.fill(now))
        self.pace.left -= len(frames)
        self.ls.own_turn.tell()
        if r.breaks and r.shift != shift:
            log.info("lockstep %08X: input delay %d -> %d frames at frame %d (at a break)", self.ls.sid,
                     r.delay + shift,
                     r.delay + r.shift, r.changed)
        if not frames:
            return
        if self.ls.t_first is None:
            self.ls.t_first = self.L.clock()
        for fr in frames:
            self.ls.feed.add(fr, self.ls.relay.bundles[fr], self.ls.relay.pframes.get(fr),
                             self.ls.relay.lead_of(fr, self.ls.src))
        first = frames[0] - LS_REDUNDANT + 1    # all of this pass's, after what its first alone would repeat
        for hid in self.ls.recv:
            low = max(self.have.get(hid, 0), first)
            for f in range(low, self.ls.relay.next, self._most()) or (self.ls.relay.next,):
                self.send(hid, f)
        self.ls.pump()

    def _most(self):
        """The rows a D_LS_BUNDLE holds: 32, or what fits EDGE_BODY with each one's lead."""
        return min(32, (EDGE_BODY - 14) // (self.ls.relay.seats * self.ls.relay.width + 2))

    def send(self, hid, first):
        """Bundles from first on (as many as _most), or the newest one as a keepalive."""
        p = self.L.peers.get(hid)
        r = self.ls.relay
        src = self.ls.recv.get(hid)
        first = min(max(first, next(iter(r.bundles), 0)), r.next - 1)
        if p is None or not p.sess or first < 0 or src in r.dead:
            return
        end = min(r.next, first + self._most())
        rows = [r.bundles[f] for f in range(first, end)]
        leads = [r.lead_of(f, src) for f in range(first, first + len(rows))]
        # after the rows: the next pad frame, which runs behind the bundles once the host has added delay; then the
        # seat's lead on each row, ms (FFFF: not known). A reader takes the last of fewer than 32 rows for our newest
        pnext = r.pnext if len(rows) == 32 else max(0, r.pnext - (r.next - end))
        self.L._send(D_LS_BUNDLE, struct.pack(">IIBB", self.ls.sid, first, len(rows), r.seats) + b"".join(rows) +
                     struct.pack(">I", pnext) + b"".join(struct.pack(">H", 0xFFFF if x is None else min(
                         int(x * 1000), 0xFFFE)) for x in leads), p)

    def on_pads(self, p, body):
        if not self.ls.host or len(body) < 18:
            return
        sid, seat, have, first, n = struct.unpack(">IBIIB", body[:14])
        if sid != self.ls.sid or self.ls.recv.get(p.hid) != seat:
            return
        self.ls.acked.add(p.hid)
        self.have[p.hid] = max(self.have.get(p.hid, 0), have)
        self.ls.live_seats.in_t[seat] = self.L.clock()
        edge = self.ls.edge is not None    # edge: no relay; a seat's D_LS_IN brings its run (the stop) and its counts
        if not edge:
            # every console's pads come in: a watcher's are played once a port takes it
            self.ls.relay.heard_from(seat)
        w = self.ls.width
        if len(body) < 14 + n * w + 7:
            return
        if not edge:
            self.ls.relay.put_in(seat, first, n, body[14:14 + n * w])
        off = 14 + n * w
        stalls, drops, rx_bad, nh = struct.unpack(">HHHB", body[off:off + 7])
        self.ls.session_log.stats[seat] = {"stalls": stalls, "drops": drops, "rx_bad": rx_bad}
        off += 7
        for i in range(nh):
            if off + 5 > len(body):
                break
            fr, h = struct.unpack(">IB", body[off:off + 5])
            if not edge:
                self.ls.relay.put_hash(seat, fr, h)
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
                if not edge and run != 0xFFFFFFFF and seat in self.ls.relay.dead:
                    # given up on, and back: it would wait for good. Its hook runs
                    self.ls.leaving.send_home(seat, self.L.clock())
            if fl & 8 and off + 18 <= len(body):    # then how long ago its Saturn last showed life, 0.1 s
                quiet = struct.unpack(">H", body[off + 16:off + 18])[0]
                self.ls.relay.seen_alive(seat, self.L.clock() - quiet / 10.0)
            if fl & 16 and off + 20 <= len(body):   # then its ask as a time, ms (FFFF: it has not waited)
                ask = struct.unpack(">H", body[off + 18:off + 20])[0]
                link["ask"] = None if ask == 0xFFFF else ask / 1000.0
            self.ls.host_delay.links_of[seat] = link
        if not edge:
            self.emit_later()


