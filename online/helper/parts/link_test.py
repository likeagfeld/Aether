# ---- the link test (linktest/, notes/design.md "Link test") ----

LT_UP, LT_ECHO, LT_PEER, LT_CTRL = 0xB1, 0xB2, 0xB3, 0xB4
LT_MIN = {LT_UP: 6, LT_ECHO: 6, LT_PEER: 8, LT_CTRL: 4}
LT_MAX = 1024               # bytes in one packet: the Saturn's receive buffer (linktest/lt.h LT_MAX)
LTC_CFG, LTC_REPORT, LTC_INFO, LTC_BYE, LTC_SWEEP = 0x01, 0x02, 0x03, 0x04, 0x05
LTC_PEERS, LTC_HREPORT, LTC_SET = 0x10, 0x11, 0x12
LTD_DATA, LTD_REFLECT, LTD_REPORT = 1, 2, 3
LTD_SATURN, LTD_WANT_REFLECT = 0x01, 0x02
LTP_IN, LTP_SATURN, LTP_REFLECTS, LTP_LOST = 0x01, 0x02, 0x04, 0x08     # PEERS row flags
LT_REPORT_S = 4.0
LT_PEERS_MIN_S = 1.0
LT_PEERS_S = 15.0
LT_FRESH_S = 15.0           # a peer's offsets, or its packets, older than this are unknown
LT_SAMPLES = 64
LT_SAMPLE_S = 10.0          # round trips older than this are left out: a setting's numbers are its own
LT_MATCH = 0x4C4E4B54       # the link test disc's match id (linktest/mkdisc.py)
LT_LOG = "sbhelper_linktest.csv"
LT_LOG_MAX = 8 << 20
LT_UNKNOWN = 0xFFFF
LT_RATES = ("every frame", "every 2nd frame", "every 4th frame", "every 8th frame", "bursts of 8 every 30")
LT_DIRS = ("up", "down", "both")
LT_DELAYS = (0, 2, 4, 8, 16, 30)
LT_EC = ("\\N3 (default)", "\\N0 off", "\\N2 required")
LT_COMP = ("unchanged", "%C0 off")
LT_MOD = ("unchanged", "+MS=V22B", "+MS=V32", "+MS=V32B", "+MS=V34")
LT_REP = ("W2 (default)", "\\V1")
LT_ACTIONS = {"redial": 1, "sweep": 2, "stop_sweep": 3, "redial_defaults": 1}
LT_WIN_S = 1.5              # traffic to the Saturn the line may hold unacknowledged, in seconds of its CONNECT rate
LT_WIN_MIN = 512
LT_WIN_PKTS = 64            # a DreamPi's netlink.py hangs if its 128-chunk queue is full when a call ends
LT_ACK_S = 1.0              # no ack this long: count the line as draining at its CONNECT rate
LT_VERDICT = ("ok", "round trip", "loss", "queue full", "no echo")
LT_CSV = ("utc", "src", "connect", "size", "rate", "dir", "mode", "players", "rtt_n", "rtt_min", "rtt_med", "rtt_p90",
          "rtt_unit", "up_Bps", "down_Bps", "up_pps", "down_pps", "bad", "gaps", "resends", "overruns", "framing",
          "cts_low", "skipped", "steps_per_s", "stall_fields", "svc_gap_max_us", "draw_us_per_s", "ctl_up_Bps",
          "ctl_down_Bps", "peers")


def lt_pack(sync, head, total):
    """One link test packet of `total` bytes (at least its header): sync, length (a 0 then 2 bytes past 255), head,
    pad, check. The pad avoids the bytes control framing stuffs."""
    total = max(total, len(head) + 3)
    if total > 255:
        total = max(total, len(head) + 5)
    lenb = bytes([0, total >> 8, total & 0xFF]) if total > 255 else bytes([total])
    npad = total - 2 - len(lenb) - len(head)
    body = lenb + head + bytes(0x30 + ((i + head[0]) & 0x3F) for i in range(npad))
    return bytes([sync]) + body + bytes([ls_chk(body)])


class LtParser:
    """Link test packets out of a byte stream: (sync, head after the length, total length). Bytes before a sync
    byte (an A5 control frame) are skipped; a bad check drops one byte and hunts again. mins: each sync's shortest
    packet (lab mode adds B5-B7: helper/labwire.py LAB_MIN)."""

    def __init__(self, mins=None):
        self.mins = mins or LT_MIN
        self.buf = bytearray()
        self.bad = self.junk = 0

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            i = next((k for k, b in enumerate(self.buf) if b in self.mins), -1)
            if i < 0:
                self.junk += len(self.buf)
                self.buf.clear()
                return out
            if i:
                self.junk += i
                del self.buf[:i]
            if len(self.buf) < 2:
                return out
            n, hl = self.buf[1], 2
            if n == 0:
                if len(self.buf) < 4:
                    return out
                n, hl = self.buf[2] << 8 | self.buf[3], 4
                ok = 255 < n <= LT_MAX
            else:
                ok = n >= self.mins[self.buf[0]]
            if not ok:
                self.bad += 1
                del self.buf[:1]
                continue
            if len(self.buf) < n:
                return out
            pkt = bytes(self.buf[:n])
            if ls_chk(pkt[1:-1]) != pkt[-1]:
                self.bad += 1
                del self.buf[:1]
                continue
            del self.buf[:n]
            out.append((pkt[0], pkt[hl:-1], n))


def lt_stats(samples):
    """(n, min, median, 90th percentile) of the samples; None for each when there are none."""
    s = sorted(samples)
    if not s:
        return 0, None, None, None
    return len(s), s[0], s[len(s) // 2], s[min(len(s) - 1, (len(s) * 9) // 10)]


def _u16(v):
    return LT_UNKNOWN if v is None else max(0, min(0xFFFE, int(round(v))))


def _opt(v):
    return None if v == LT_UNKNOWN else v


class LinkTest:
    """The link test disc's stream on the local call: echo its packets, pass them to the peers it picked (whose
    helpers deliver them to their own Saturn, or bounce them back), and log both sides' numbers."""

    def __init__(self, links=None, clock=time.monotonic, log_path=None):
        self.L = links  # type: Links
        self.clock = clock
        self.log_path = log_path
        self.deliver = None             # bytes to our Saturn, while the call is in link test mode
        self.close_call = None
        self.active = False
        self.seen = False               # a link test has run since the helper started (the page keeps its numbers)
        self.lab = None                 # lab mode hook (helper/lab_mode.py): None unless --lab
        self.agent_notes = None
        self._reset()

    def _reset(self):
        now = self.clock()
        self.cfg = dict(run=0, size=16, rate=0, dir=2, mode=0, ec=0, comp=0, mod=0, rep=0, peers=[])  # type: dict
        self.parser = LtParser()
        self.connect = self.dial = ""
        self.sat_ver = 0
        self.since = self.win_t = now
        self.ended = None
        self.win = collections.Counter()
        self.tot = collections.Counter()
        self.last_seq = None
        self.echo_t = {}
        self.hrtt = collections.deque(maxlen=LT_SAMPLES)
        self.fps, self.fps_mark, self.fps_first = None, None, None
        self.sat, self.sat_t = None, None
        self.helper_view = None
        self.offs = {}                  # peer hid -> (median, minimum, t): its Saturn's offsets of ours
        self.from_peer = {}             # peer hid -> (kind, t): 1 its Saturn's packets came, 2 its helper reflected ours
        self.first_off = {}             # peer idx -> (t, kind, minimum offset): the drift's start, on our clock
        self.reflected = 0
        self.line_Bps = DTE_BPS / 10.0
        self.tx_total = self.acked = 0
        self.ack_t = self.decay_t = now
        self.unacked = collections.deque()      # tx_total after each packet not yet known delivered
        self.echo_mark = {}
        self.next_report = now + LT_REPORT_S
        self.peers_sig, self.peers_at = None, 0.0
        self.peers_wake = 0.0           # an unchanged list's next check by time (events are checked as they come)
        self.sweep = []

    # -- the call --

    def begin(self, body):
        """LT_GO: ver u8, CONNECT string len+bytes, dial settings len+bytes."""
        self._reset()
        self.active = self.seen = True
        self.sat_ver = body[0] if body else 0
        raw, off = _lenstr(body, 1, 80)
        self.connect = _ascii(raw) if raw is not None else ""
        raw, _ = _lenstr(body, off, 80) if raw is not None else (None, 0)
        self.dial = _ascii(raw) if raw is not None else ""
        m = re.search(r"\d{3,6}", self.connect)
        if m:
            self.line_Bps = min(int(m.group()), self.L.line.bps if self.L else DTE_BPS) / 10.0
        log.info("link test: begins (disc version %d); CONNECT %r; dial %r", self.sat_ver, self.connect or "unknown",
                 self.dial or "unknown")
        if self.lab:  # lab mode hook (helper/lab_mode.py)
            self.parser = self.lab.new_parser()
            self.lab.on_lt_go(body)
        self._csv(dict(src="begin", connect=self.connect, peers=self.dial))

    def end(self, why):
        if not self.active:
            return
        self.active = False
        if self.lab:  # lab mode hook (helper/lab_mode.py)
            self.lab.call_closed(why)
        self.ended = self.clock()
        log.info("link test: ends (%s) after %.0f s; %s", why, self.clock() - self.since,
                 " ".join("%s %d" % kv for kv in sorted(self.tot.items())))

    def _in_flight(self, now):
        """(bytes, packets) sent to the Saturn and not yet known delivered: its acks, else time at the CONNECT rate."""
        start = max(self.ack_t + LT_ACK_S, self.decay_t)
        if now > start:
            self.acked = min(self.tx_total, self.acked + int(self.line_Bps * (now - start)))
            self.decay_t = now
        while self.unacked and self.unacked[0] <= self.acked:
            self.unacked.popleft()
        return self.tx_total - self.acked, len(self.unacked)

    def _acked(self, mark, now):
        if mark is not None:
            self.acked = max(self.acked, mark)
            self.ack_t = now

    def _to_saturn(self, pkt, ctl=False):
        """Control always goes; data only while the line holds less than its window, so neither a page's command nor
        a DreamPi's call end waits behind a backlog. False: not sent."""
        if not (self.active and self.deliver):
            return False
        if self.lab and self.lab.holding():  # lab mode hook (helper/lab_mode.py): an SD or raw window holds every byte
            self.win["held"] += 1
            return False
        if not ctl:
            nb, npk = self._in_flight(self.clock())
            if nb + len(pkt) > max(LT_WIN_MIN, LT_WIN_S * self.line_Bps) or npk >= LT_WIN_PKTS:
                self.win["dropped"] += 1
                self.tot["dropped"] += 1
                return False
        if not self.deliver(pkt):
            return False
        self.tx_total += len(pkt)
        self.unacked.append(self.tx_total)
        self.win["tx"] += len(pkt)
        if ctl:
            self.win["ctl_tx"] += len(pkt)
        return True

    def _ctl_out(self, typ, body):
        return self._to_saturn(lt_pack(LT_CTRL, bytes([typ]) + body, 0), True)

    def from_saturn(self, data):
        now = self.clock()
        self.win["rx"] += len(data)
        if self.lab and self.lab.raw_in(data):  # lab mode hook (helper/lab_mode.py): a raw window's bytes
            return
        for sync, head, total in self.parser.feed(data):
            if self.lab and self.lab.on_packet(sync, head, total):  # lab mode hook (helper/lab_mode.py)
                continue
            if sync == LT_UP and len(head) >= 3:
                self._up(head, total, now)
            elif sync == LT_CTRL and head:
                self.win["ctl_rx"] += total
                self._ctrl(head[0], head[1:], now)
            else:
                self.tot["odd"] += 1
        self.tot["bad"] = self.parser.bad

    def _up(self, head, total, now):
        seq, t = head[0], head[1] << 8 | head[2]
        self.win["up_pkts"] += 1
        if self.last_seq is not None:
            d = (seq - self.last_seq) & 0xFF
            if d == 0 or d >= 128:
                self.tot["dups"] += 1
            else:
                self.tot["gaps"] += d - 1
                self.last_seq = seq
        else:
            self.last_seq = seq
        if len(head) >= 5:
            ack = head[3] << 8 | head[4]
            ts = self.echo_t.pop(ack >> 4, None) if ack & 0xF != 0xF else None
            if ack & 0xF != 0xF:
                self._acked(self.echo_mark.pop(ack >> 4, None), now)
            if ts is not None:
                r = now - ts - (ack & 0xF) / (self.fps or 60.0)
                if -0.05 <= r < 60.0:
                    self.hrtt.append((now, max(0.0, r)))
        size = self.cfg["size"] if self.cfg["dir"] in (1, 2) else 0
        if self._to_saturn(lt_pack(LT_ECHO, bytes(head[:3]), size)):
            self.echo_t[t & 0xFFF] = now
            self.echo_mark[t & 0xFFF] = self.tx_total
            self.win["echoes"] += 1
        if self.L:
            body = bytes([LTD_DATA, LTD_SATURN | LTD_WANT_REFLECT, seq]) + struct.pack(">HH", t, total)
            for idx in self.cfg["peers"]:
                p = self.L._peer_by_idx(idx)
                if p is not None and p.state == "linked":
                    self.L._send(D_LT, body, p)

    def _ctrl(self, typ, body, now):
        if typ in (LTC_CFG, ) and len(body) >= 11:
            self._take_cfg(body, "Saturn")
        elif typ == LTC_REPORT:
            self._report(body, now)
        elif typ == LTC_INFO:
            raw, off = _lenstr(body, 1, 80)
            if raw is not None:
                self.connect = _ascii(raw)
                raw, _ = _lenstr(body, off, 80)
                self.dial = _ascii(raw) if raw is not None else self.dial
            log.info("link test: CONNECT %r; dial %r", self.connect, self.dial)
        elif typ == LTC_SWEEP and len(body) >= 17:
            ph, size, pl, med, p90, up, down, gaps, skip, verdict = struct.unpack(">BHBHHHHHHB", body[:17])
            row = dict(phase="size" if ph == 1 else "players", size=size, players=pl, rtt_med=_opt(med),
                       rtt_p90=_opt(p90), up_Bps=up, down_Bps=down, gaps=gaps, skipped=skip,
                       verdict=LT_VERDICT[verdict] if verdict < len(LT_VERDICT) else str(verdict))
            self.sweep.append(row)
            log.info("link test sweep: %s step size %d B, %d players: round trip median %s p90 %s fields, up %d down "
                     "%d B/s, %d lost, %d not sent: %s", row["phase"], size, pl, row["rtt_med"], row["rtt_p90"], up,
                     down, gaps, skip, row["verdict"])
            self._csv(dict(src="sweep", size=size, players=pl, rtt_med=row["rtt_med"], rtt_p90=row["rtt_p90"],
                           rtt_unit="fields", up_Bps=up, down_Bps=down, gaps=gaps, skipped=skip,
                           peers="verdict " + row["verdict"], rate=row["phase"]))
        elif typ == LTC_BYE:
            log.info("link test: the Saturn leaves (BYE %d)", body[0] if body else 0)
            if self.close_call:
                self.close_call("link test BYE: the Saturn hangs up")

    def _take_cfg(self, body, who):
        run, size, rate, d, mode, ec, comp, mod, rep, n = struct.unpack(">BHBBBBBBBB", body[:11])
        peers = list(body[11:11 + n])
        cfg = dict(run=run, size=size, rate=rate, dir=d, mode=mode, ec=ec, comp=comp, mod=mod, rep=rep, peers=peers)
        if cfg != self.cfg:
            if {k: v for k, v in cfg.items() if k != "run"} != {k: v for k, v in self.cfg.items() if k != "run"}:
                self.hrtt.clear()
            self.cfg = cfg
            log.info("link test: %s set %s", who, self.cfg_text())
            self._csv(dict(src="cfg", peers=self.cfg_text()))

    def cfg_text(self):
        c = self.cfg
        mode = "free" if not c["mode"] else "lockstep window %d" % LT_DELAYS[min(c["mode"], len(LT_DELAYS)) - 1]
        return "%s, %d B, %s, %s, %s, players %s" % (
            "running" if c["run"] else "stopped", c["size"], LT_RATES[c["rate"]] if c["rate"] < len(LT_RATES) else "?",
            LT_DIRS[c["dir"]] if c["dir"] < len(LT_DIRS) else "?", mode,
            ",".join(self._name(i) for i in c["peers"]) or "none")

    def _name(self, idx):
        p = self.L._peer_by_idx(idx) if self.L else None
        return p.name if p is not None and p.name else "#%d" % idx

    def _report(self, b, now):
        if len(b) < 48:
            return
        v = struct.unpack(">IB" + "H" * 21, b[:47])
        frames, fps = v[0], v[1]
        (rn, rmin, rmed, rp90, up, down, upp, dnp, bad, gaps, res, oe, fe, cts, skip, steps, stall, gapus, drawus,
         cup, cdn) = v[2:]
        if self.fps_mark is not None and now > self.fps_mark[0] + 1.0:
            df = (frames - self.fps_mark[1]) & 0xFFFFFFFF
            self.fps = df / (now - self.fps_mark[0])
        self.fps_mark = (now, frames)
        if self.fps_first is None:
            self.fps_first = (now, frames)
        n = b[47]
        rows, off, out = [], 48, []
        for _ in range(n):
            if off + 7 > len(b):
                break
            idx, kind, med, mn, gp = struct.unpack(">BBHHB", b[off:off + 7])
            off += 7
            row = dict(idx=idx, kind=kind, off_med=_opt(med), off_min=_opt(mn), gaps=gp, drift=None)
            first = self.first_off.get(idx)
            if row["off_min"] is None or not kind:
                self.first_off.pop(idx, None)
            elif first is None or first[1] != kind:
                self.first_off[idx] = (now, kind, row["off_min"])
            elif now - first[0] >= 20.0:
                d = ((row["off_min"] - first[2] + 0x8000) & 0xFFFF) - 0x8000
                row["drift"] = round(d * 60.0 / (now - first[0]), 1)
            rows.append(row)
        self.sat = dict(frames=frames, fps=fps, rtt_n=rn, rtt_min=_opt(rmin), rtt_med=_opt(rmed), rtt_p90=_opt(rp90),
                        up_Bps=up, down_Bps=down, up_pps=upp, down_pps=dnp, bad=bad, gaps=gaps, resends=res,
                        overruns=oe, framing=fe, cts_low=_opt(cts), skipped=skip,
                        steps_per_s=None if steps == LT_UNKNOWN else steps / 10.0, stall_fields=stall,
                        svc_gap_max_us=_opt(gapus), draw_us_per_s=_opt(drawus), ctl_up_Bps=cup, ctl_down_Bps=cdn,
                        peers=rows)
        self.sat_t = now
        if self.L:
            for r in rows:
                p = self.L._peer_by_idx(r["idx"])
                r["name"] = p.name if p is not None else "#%d" % r["idx"]
                if p is not None and r["off_med"] is not None:
                    out.append(p.hid + struct.pack(">HH", r["off_med"], _u16(r["off_min"])))
            body = bytes([LTD_REPORT, len(out)]) + b"".join(out)
            for r in rows:
                p = self.L._peer_by_idx(r["idx"])
                if p is not None and p.state == "linked":
                    self.L._send(D_LT, body, p)
        ms = 1000.0 / (fps or 60)
        log.info("link test, Saturn's numbers: round trip %s fields (min/med/p90, n %d; %s ms median), up %d B/s %d/s, "
                 "down %d B/s %d/s, bad %d, lost %d, resent %d, overruns %d, framing %d, CTS low %s, not sent %d, "
                 "steps %s/s, stalled %d fields, UART gap max %s us, drawing %s us/s, control %d/%d B/s; peers %s",
                 "/".join("-" if x is None else str(x) for x in (self.sat["rtt_min"], self.sat["rtt_med"],
                                                                  self.sat["rtt_p90"])), rn,
                 "-" if self.sat["rtt_med"] is None else "%.0f" % (self.sat["rtt_med"] * ms), up, upp, down, dnp, bad,
                 gaps, res, oe, fe, "unknown" if cts == LT_UNKNOWN else cts, skip,
                 "-" if steps == LT_UNKNOWN else "%.1f" % (steps / 10.0), stall,
                 "unknown" if gapus == LT_UNKNOWN else gapus, "unknown" if drawus == LT_UNKNOWN else drawus, cup, cdn,
                 self._peer_text(rows) or "none")
        row = dict(src="saturn", rtt_unit="fields", peers=self._peer_text(rows))
        row.update({k: self.sat[k] for k in LT_CSV if k in self.sat and k != "peers"})
        self._csv(row)

    def _peer_text(self, rows):
        out = []
        for r in rows:
            mine = self.offs.get(self._hid(r["idx"]))
            rtt = self.peer_rtt(r, mine)
            out.append("%s:%s med %s min %s rtt %s drift %s lost %d" % (
                r.get("name") or "#%d" % r["idx"], ("-", "saturn", "echo")[min(r["kind"], 2)], r["off_med"],
                r["off_min"], "-" if rtt is None else rtt, "-" if r.get("drift") is None else r["drift"], r["gaps"]))
        return "; ".join(out)

    def _hid(self, idx):
        p = self.L._peer_by_idx(idx) if self.L else None
        return p.hid if p is not None else None

    def peer_rtt(self, row, theirs):
        """Saturn-to-Saturn round trip in fields: a reflected peer's offset is the round trip itself; two Saturns'
        offsets of each other add up to it (their clocks cancel). None when unknown."""
        if row["off_med"] is None:
            return None
        if row["kind"] == 2:
            return row["off_med"]
        if row["kind"] == 1 and theirs and self.clock() - theirs[2] < LT_FRESH_S:
            return ((row["off_med"] + theirs[0] + 0x8000) & 0xFFFF) - 0x8000
        return None

    # -- the peers --

    def on_datagram(self, p, body):
        if not body:
            return
        now = self.clock()
        kind = body[0]
        if kind >= 0x10:  # lab mode hook (helper/lab_mode.py): lab helpers' datagrams (an older helper ignores them)
            if self.agent_notes and self.agent_notes.on_datagram(p, body):
                return
            if agent_note_msg(body) is not None:    # no --agent-notes: dropped, and never the lab's
                return
            if self.lab:
                self.lab.on_datagram(p, body)
            return
        if kind == LTD_DATA and len(body) >= 7:
            fl, seq = body[1], body[2]
            t, n = struct.unpack(">HH", body[3:7])
            if self.active and p.idx in self.cfg["peers"]:
                self.from_peer[p.hid] = (1, now)
                self._to_saturn(lt_pack(LT_PEER, bytes([p.idx, seq, t >> 8, t & 0xFF, 0]), max(8, min(n, LT_MAX))))
                self.win["peer_pkts"] += 1
            elif fl & LTD_WANT_REFLECT:
                self.L._send(D_LT, bytes([LTD_REFLECT, seq]) + struct.pack(">HH", t, n), p)
                self.reflected += 1
        elif kind == LTD_REFLECT and len(body) >= 6:
            seq = body[1]
            t, n = struct.unpack(">HH", body[2:6])
            if self.active and p.idx in self.cfg["peers"]:
                self.from_peer[p.hid] = (2, now)
                self._to_saturn(lt_pack(LT_PEER, bytes([p.idx, seq, t >> 8, t & 0xFF, 1]), max(8, min(n, LT_MAX))))
                self.win["peer_pkts"] += 1
        elif kind == LTD_REPORT and len(body) >= 2:
            for k in range(body[1]):
                row = body[2 + 12 * k:14 + 12 * k]
                if len(row) == 12 and self.L and row[:8] == self.L.hid:
                    med, mn = struct.unpack(">HH", row[8:])
                    self.offs[p.hid] = (med, _opt(mn), now)

    def _linked(self):
        return sorted((p for p in self.L.peers.values() if p.state != "gone"), key=lambda p: p.idx) if self.L else []

    def _peers_body(self):
        rows = []
        now = self.clock()
        for p in self._linked():
            fl = (LTP_IN if p.idx in self.cfg["peers"] else 0) | (LTP_LOST if p.state != "linked" else 0)
            got = self.from_peer.get(p.hid)
            if got and now - got[1] < LT_FRESH_S:
                fl |= LTP_SATURN if got[0] == 1 else LTP_REFLECTS
            nb = (p.name or "?").encode("ascii", "replace")[:12]
            rows.append(bytes([p.idx, fl, len(nb)]) + nb)
            if len(rows) == MAX_PEERS:
                break
        return bytes([len(rows)]) + b"".join(rows)

    # -- every few seconds --

    def next_due(self):
        if not self.active:
            return None
        return max(0.0, min(self.next_report, max(self.peers_at + LT_PEERS_MIN_S, self.peers_wake)) - self.clock())

    def tick(self):
        if not self.active:
            return
        now = self.clock()
        if now >= self.peers_at + LT_PEERS_MIN_S:
            body = self._peers_body()
            if body != self.peers_sig or now >= self.peers_at + LT_PEERS_S:
                self.peers_sig, self.peers_at, self.peers_wake = body, now, 0.0
                self._ctl_out(LTC_PEERS, body)
            else:
                # Unchanged: every step still looks (a peer's packet or state change goes out on the step that brought
                # it), but nothing wakes select for it until the resend or a peer's packets going stale.
                stale = [t + LT_FRESH_S for _, t in self.from_peer.values() if now - t < LT_FRESH_S]
                self.peers_wake = min([self.peers_at + LT_PEERS_S] + stale)
        if now < self.next_report:
            return
        self.next_report = now + LT_REPORT_S
        dt = max(1e-3, now - self.win_t)
        w, self.win, self.win_t = self.win, collections.Counter(), now
        n, mn, med, p90 = lt_stats([r for t, r in self.hrtt if now - t < LT_SAMPLE_S])
        ms = (lambda x: None if x is None else x * 1000.0)
        rows = []
        for idx in self.cfg["peers"]:
            p = self.L._peer_by_idx(idx) if self.L else None
            o = self.offs.get(p.hid) if p is not None else None
            if o and now - o[2] < LT_FRESH_S:
                rows.append(bytes([idx]) + struct.pack(">HH", o[0], _u16(o[1])))
        self.helper_view = dict(up_Bps=w["rx"] / dt, down_Bps=w["tx"] / dt, up_pps=w["up_pkts"] / dt,
                                echoes_per_s=w["echoes"] / dt, peer_pkts_per_s=w["peer_pkts"] / dt,
                                ctl_up_Bps=w["ctl_rx"] / dt, ctl_down_Bps=w["ctl_tx"] / dt, bad=self.tot["bad"],
                                gaps=self.tot["gaps"], resends=self.tot["dups"], dropped_per_s=w["dropped"] / dt,
                                dropped=self.tot["dropped"], rtt_n=n, rtt_min=ms(mn),
                                rtt_med=ms(med), rtt_p90=ms(p90), reflected=self.reflected,
                                saturn_fps=None if self.fps is None else round(self.fps, 3),
                                saturn_fps_run=self._fps_run(now))
        h = self.helper_view
        self._ctl_out(LTC_HREPORT, struct.pack(">HHHHHHHHH", _u16(h["up_Bps"]), _u16(h["down_Bps"]), _u16(h["bad"]),
                                               _u16(h["gaps"]), _u16(h["resends"]), n, _u16(h["rtt_min"]),
                                               _u16(h["rtt_med"]), _u16(h["rtt_p90"])) +
                      bytes([len(rows)]) + b"".join(rows))
        log.info("link test, helper's numbers: round trip %s ms (min/med/p90, n %d: echo sent -> the Saturn's next "
                 "packet, less the fields it held it), from the Saturn %.0f B/s %.1f/s, to it %.0f B/s (%.1f echoes/s, "
                 "%.1f peer packets/s), control %.0f/%.0f B/s, bad %d, lost %d, resent %d, reflected for peers %d, "
                 "not sent (line full) %.1f/s, Saturn fields/s %s",
                 "/".join("-" if x is None else "%.0f" % x for x in (h["rtt_min"], h["rtt_med"], h["rtt_p90"])), n,
                 h["up_Bps"], h["up_pps"], h["down_Bps"], h["echoes_per_s"], h["peer_pkts_per_s"], h["ctl_up_Bps"],
                 h["ctl_down_Bps"], h["bad"], h["gaps"], h["resends"], self.reflected, h["dropped_per_s"],
                 "unknown" if self.fps is None else "%.3f" % self.fps)
        self._csv(dict(src="helper", connect=self.connect, rtt_n=n, rtt_min=h["rtt_min"], rtt_med=h["rtt_med"],
                       rtt_p90=h["rtt_p90"], rtt_unit="ms", up_Bps=h["up_Bps"], down_Bps=h["down_Bps"],
                       up_pps=h["up_pps"], down_pps=h["echoes_per_s"] + h["peer_pkts_per_s"], bad=h["bad"],
                       gaps=h["gaps"], resends=h["resends"], ctl_up_Bps=h["ctl_up_Bps"],
                       ctl_down_Bps=h["ctl_down_Bps"], peers="reflected %d" % self.reflected))

    def _fps_run(self, now):
        """The Saturn's video fields per second of our clock since its first REPORT (the drift's referent)."""
        if self.fps_first is None or self.fps_mark is None or self.fps_mark[0] - self.fps_first[0] < 10.0:
            return None
        return round(((self.fps_mark[1] - self.fps_first[1]) & 0xFFFFFFFF) / (self.fps_mark[0] - self.fps_first[0]), 3)

    # -- the log file and the page --

    def _csv(self, row):
        if not self.log_path:
            return
        c = self.cfg
        base = dict(utc=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".%03dZ" % (int(time.time() * 1000) % 1000),
                    size=c["size"], rate=LT_RATES[c["rate"]] if c["rate"] < len(LT_RATES) else c["rate"],
                    dir=LT_DIRS[c["dir"]] if c["dir"] < len(LT_DIRS) else c["dir"],
                    mode="free" if not c["mode"] else "lockstep %d" % LT_DELAYS[min(c["mode"], len(LT_DELAYS)) - 1],
                    players=len(c["peers"]))
        base.update({k: v for k, v in row.items() if v is not None})
        try:
            if os.path.exists(self.log_path) and os.path.getsize(self.log_path) > LT_LOG_MAX:
                os.replace(self.log_path, self.log_path + ".1")
            new = not os.path.exists(self.log_path)
            with open(self.log_path, "a") as f:
                if new:
                    f.write(",".join(LT_CSV) + "\n")
                f.write(",".join(self._cell(base.get(k, "")) for k in LT_CSV) + "\n")
        except OSError as e:
            log.warning("link test log %s: %s", self.log_path, e)
            self.log_path = None

    @staticmethod
    def _cell(v):
        if isinstance(v, float):
            v = "%.1f" % v
        v = str(v)
        return '"%s"' % v.replace('"', "'") if any(ch in v for ch in ',"\n') else v

    def view(self):
        """The page's link test section, or None before any has run."""
        if not self.seen:
            return None
        now = self.clock()
        c = self.cfg
        players = []
        for p in self._linked():
            got = self.from_peer.get(p.hid)
            kind = got[0] if got and now - got[1] < LT_FRESH_S else 0
            players.append(dict(id=p.hid.hex(), name=p.name or "?", idx=p.idx, linked=p.state == "linked",
                                selected=p.idx in c["peers"], kind=("", "Saturn", "helper echo")[kind]))
        sat = dict(self.sat) if self.sat else None
        if sat:
            sat["peers"] = [dict(r, rtt=self.peer_rtt(r, self.offs.get(self._hid(r["idx"])))) for r in sat["peers"]]
            sat["age"] = round(now - self.sat_t, 1)
            sat["ms_per_field"] = round(1000.0 / (sat["fps"] or 60), 2)
        return {"active": self.active, "seconds": round((self.ended or now) - self.since), "connect": self.connect or None,
                "dial": self.dial or None, "cfg": dict(c, rate_text=LT_RATES[c["rate"]] if c["rate"] < len(LT_RATES)
                                                     else "?", text=self.cfg_text()),
                "options": {"sizes": [6, 8, 16, 32, 64, 128, 256, 512, 1024], "rates": list(LT_RATES),
                            "dirs": list(LT_DIRS), "modes": ["free"] + ["lockstep %d" % d for d in LT_DELAYS],
                            "ec": list(LT_EC), "comp": list(LT_COMP), "mod": list(LT_MOD), "rep": list(LT_REP)},
                "players": players, "saturn": sat, "helper": self.helper_view, "sweep": self.sweep[-40:],
                "log": self.log_path}

    def set_from_page(self, req):
        """(HTTP status, reply): knobs from the page, sent to the Saturn as SET; it applies them and its CFG follows."""
        if not self.active:
            return 409, {"ok": False, "error": "No link test is running on your Saturn."}
        c = dict(self.cfg)
        try:
            for k, top in (("run", 1), ("rate", len(LT_RATES) - 1), ("dir", 2), ("mode", len(LT_DELAYS)),
                           ("ec", len(LT_EC) - 1), ("comp", len(LT_COMP) - 1), ("mod", len(LT_MOD) - 1),
                           ("rep", len(LT_REP) - 1)):
                if k in req:
                    v = int(req[k])
                    if not 0 <= v <= top:
                        raise ValueError(k)
                    c[k] = v
            if "size" in req:
                c["size"] = int(req["size"])
                if not 6 <= c["size"] <= LT_MAX:
                    raise ValueError("size")
            if "toggle" in req:
                hid = bytes.fromhex(req["toggle"])
                p = self.L.peers.get(hid) if self.L else None
                if p is None:
                    raise ValueError("player")
                c["peers"] = [i for i in c["peers"] if i != p.idx] if p.idx in c["peers"] else c["peers"] + [p.idx]
            action = LT_ACTIONS.get(req.get("action"), 0) if req.get("action") else 0
            if req.get("action") and not action:
                raise ValueError("action")
            if req.get("action") == "redial_defaults":
                c.update(ec=0, comp=0, mod=0, rep=0)
        except (KeyError, ValueError, TypeError):
            return 400, {"ok": False, "error": "Bad request."}
        body = bytes([action]) + struct.pack(">BHBBBBBBBB", c["run"], c["size"], c["rate"], c["dir"], c["mode"],
                                             c["ec"], c["comp"], c["mod"], c["rep"], len(c["peers"])) + \
            bytes(c["peers"][:MAX_PEERS])
        if not self._ctl_out(LTC_SET, body):
            return 409, {"ok": False, "error": "The Saturn's call is not taking it."}
        self.cfg = c                    # the Saturn's CFG confirms it a round trip later; the next action builds on this
        log.info("link test: the page asks %s%s", json.dumps({k: v for k, v in req.items() if k != "op"}),
                 " (applied by the Saturn; its CFG follows)")
        return 200, {"ok": True}


