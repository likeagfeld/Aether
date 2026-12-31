class SeatPads:
    """A seat's side of the pads: ours go to the host, its bundles come back; without the host our Saturn plays on
    alone."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.solo = False               # the host is gone: our Saturn is fed its own pad alone
        self.solo_heard = False         # and the host's bundles came after: logged once
        self.host_pnext = None          # the host's next pad frame, when it says (a seat)
        self.inputs = collections.OrderedDict()     # frame -> our pad, until the host's bundles cover it
        self.host_next = 0
        self.late_sent = {}             # a seat: pad frame the host is past -> times its button went up all the same

    def send(self):
        p = self.L.peers.get(self.ls.host_hid)
        if p is None or not p.sess or self.ls.shared_save.waiting:
            return
        done = self.host_next if self.host_pnext is None else self.host_pnext
        # a console that trails another's local stretch has its pad frames passed by: a START in one that never went
        # up in time still goes up (twice: no bundle acknowledges it), for LsRelay.put to keep
        start = 0 if self.ls.width == LS_TRANSPORT else LS_START_BIT << 8 * (self.ls.width - 1)
        sync = LS_SYNC.get(self.ls.width)
        keep = next((fr for fr, pad in itertools.takewhile(lambda x: x[0] < done, self.inputs.items())
                     if pad & start and pad != sync and self.late_sent.get(fr, 0) < 2), done)
        if self.ls.feed.turns:
            keep = min(keep, done - 1)  # a stretch may have passed that one by: is a button in the next one held?
        for fr in list(itertools.takewhile(lambda fr: fr < keep, self.inputs)):
            del self.inputs[fr]
            self.late_sent.pop(fr, None)
        frames = list(itertools.islice(self.inputs.items(), 64))
        for fr, pad in frames:
            if pad & start and pad != sync:
                self.late_sent[fr] = self.late_sent.get(fr, 0) + 1 if fr < done else 2
        first = frames[0][0] if frames else self.host_next
        f = self.ls.feed
        hashes = f.hashes[-4:] if self.ls.edge is None else []     # edge: they go with D_LS_EDGE (state_checks.tail)
        if self.ls.edge is None:
            f.hashes = hashes
        body = struct.pack(">IBIIB", self.ls.sid, self.ls.src, f.have, first,
                           len(frames)) + ls_row([x[1] for x in frames], self.ls.width)
        body += struct.pack(">HHHB", f.aux["stalls"] & 0xFFFF, f.aux["drops"] & 0xFFFF, f.aux["rx_bad"] & 0xFFFF,
                            len(hashes)) + b"".join(struct.pack(">IB", fr, h) for fr, h in hashes)
        lk = f.link()
        # else a stop would take its last word for "never ran"
        ran = self.ls.edge is None or self.ls.leaving.stop is not None
        body += bytes([int(f.v2) | (30 if ran else 26), min(f.trips.need, 255)]) + struct.pack(
            ">BIBIIHH", lk["waits"] & 0xFF, lk["wait_run"], 0xFF if lk["held"] is None else lk["held"], lk["held_from"],
            f.run & 0xFFFFFFFF, min(int((self.L.clock() - self.ls.boot.alive_at()) * 10), 0xFFFE),
            0xFFFF if f.trips.ask is None else min(int(round(f.trips.ask * 1000)), 0xFFFE))
        self.L._send(D_LS_IN, body, p)
        self.ls.next_send = self.L.clock() + LS_RESEND_S

    def on_bundle(self, p, body):
        if self.ls.host or p.hid != self.ls.host_hid or len(body) < 10:
            return
        if self.solo:                   # our Saturn plays its own rows now: a host back must not mix its rows in
            if not self.solo_heard:
                self.solo_heard = True
                log.info("lockstep %08X: the host's bundles came back after we went solo; ignored", self.ls.sid)
            return
        sid, first, n, seats = struct.unpack(">IIBB", body[:10])
        row = seats * self.ls.width
        if sid != self.ls.sid or seats != self.ls.seats or len(body) < 10 + n * row:
            return
        # the trailer is the pad frame after the host's newest bundle; with fewer than 32 rows that is our last row, so
        # each row plays that less the rows after it (a row before a change made within this packet is out by the
        # change: each frame keeps its first copy's, and that is mostly the one sent as it was bundled)
        pnext = struct.unpack(">I", body[10 + n * row:14 + n * row])[0] if len(body) >= 14 + n * row else None
        shift = first + n - pnext if pnext is not None and n < 32 else None
        off = 14 + n * row             # then our lead on each row (an older host: none)
        leads = struct.unpack(">%dH" % n, body[off:off + 2 * n]) if len(body) >= off + 2 * n else (0xFFFF,) * n
        for i in range(n):
            self.ls.feed.add(first + i, body[10 + i * row:10 + (i + 1) * row],
                             None if shift is None else first + i - shift,
                             None if leads[i] == 0xFFFF else leads[i] / 1000.0)
        self.host_next = max(self.host_next, first + n)
        self.ls.session_log.unfed_t = None
        if pnext is not None:
            self.host_pnext = max(self.host_pnext or 0, pnext)
        self.ls.pump()

    def fill_alone(self):
        f = self.ls.feed
        if self.ls.seat is None:
            while f.have <= f.run + self.ls.delay:
                f.add(f.have, bytes(self.ls.seats * self.ls.width))
            return
        while True:
            fr = f.have
            if fr >= self.ls.delay and fr not in self.inputs:
                break
            pads = [0] * self.ls.seats
            pads[self.ls.seat] = self.inputs.get(fr, 0) if fr >= self.ls.delay else 0
            f.add(fr, ls_row(pads, self.ls.width))
            self.inputs.pop(fr, None)

    def go_solo(self, why):
        log.info("lockstep %08X: %s; our Saturn plays on with its own pad alone", self.ls.sid, why)
        self.solo = True
        self.fill_alone()
        self.ls.pump()


