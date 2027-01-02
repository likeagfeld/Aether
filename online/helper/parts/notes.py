# ---- notes: a line of text from a player's page to its room, or to the lobby (notes/design.md, Notes) ----

NOTE_MAX = 80
NOTE_KEEP = 20
NOTE_BURST, NOTE_RATE = 5, 1.0      # per sender: a burst of 5, then one a second; the rest are dropped and counted
NOTE_COPIES = 2                     # each note goes twice (the link does not resend); the receiver drops the copy
NOTE_SEEN = 64


def note_text(s):
    return "".join(c if " " <= c <= "~" else "?" for c in s).strip()


class Notes:
    def __init__(self, links):
        self.L = links  # type: Links
        self.seq = struct.unpack(">I", os.urandom(4))[0]    # a restarted helper's notes are not taken for copies
        self.ring = collections.deque(maxlen=NOTE_KEEP)
        self.n = 0
        self.buckets = {}               # helper id -> (tokens, when)
        self.seen = {}                  # helper id -> its last NOTE_SEEN sequence numbers
        self.dropped = self.copies = 0

    def _allow(self, hid, now):
        tokens, t = self.buckets.get(hid, (NOTE_BURST, now))
        tokens = min(NOTE_BURST, tokens + (now - t) * NOTE_RATE)
        ok = tokens >= 1
        self.buckets[hid] = (tokens - 1 if ok else tokens, now)
        return ok

    def _room_of(self, hid, room):
        """The rid of the room a note belongs to: its sender's room for a room note, else None (the lobby)."""
        if not room:
            return None
        for r in self.L.rooms.by_id.values():
            if hid in r.members:
                return r.rid
        return -1

    def _keep(self, hid, text, room):
        self.n += 1
        self.ring.append({"n": self.n, "t": int(self.L.wall()), "id": hid.hex(), "from": self.L.rooms.name_of(hid),
                          "me": hid == self.L.hid, "room": room, "rid": self._room_of(hid, room), "text": text})

    def recipients(self):
        """(peers, room): our room's other members when we are in one, else every linked peer the lobby shows."""
        L, R = self.L, self.L.rooms
        r = R.room()
        if r is not None:
            return [L.peers[h] for h in r.members if h != L.hid and h in L.peers and R.linked(h)], True
        return [p for p in L.view.shown() if p.state == "linked" and p.sess is not None], False

    def from_page(self, req):
        text = req.get("text")
        if not isinstance(text, str) or not note_text(text):
            return 400, {"ok": False, "error": "Write a note first."}
        text = note_text(text)
        if len(text) > NOTE_MAX:
            return 400, {"ok": False, "error": "A note is at most %d characters." % NOTE_MAX}
        L = self.L
        L.presence.touch()
        to, room = self.recipients()
        if not to:
            return 409, {"ok": False, "error": "Nobody to send it to."}
        if not self._allow(L.hid, L.clock()):
            return 409, {"ok": False, "error": "Too many notes: wait a second."}
        self.seq = (self.seq + 1) & 0xFFFFFFFF
        body = struct.pack(">IB", self.seq, 1 if room else 0) + _pack_str(text, NOTE_MAX)
        for _ in range(NOTE_COPIES):
            for p in to:
                L._send(D_NOTE, body, p)
        self._keep(L.hid, text, room)
        log.info("note to %s: %s", ", ".join(p.name or p.label() for p in to), text)
        return 200, {"ok": True, "arg": len(to)}

    def on_datagram(self, p, body):
        if len(body) < 6:
            return
        seq, scope = struct.unpack(">IB", body[:5])
        raw, _ = _lenstr(body, 5, NOTE_MAX)
        if raw is None:
            return
        seen = self.seen.setdefault(p.hid, collections.deque(maxlen=NOTE_SEEN))
        if seq in seen:
            self.copies += 1
            return
        seen.append(seq)
        if not self._allow(p.hid, self.L.clock()):
            self.dropped += 1
            log.debug("note from %s dropped: too many", p.label())
            return
        text = note_text(_ascii(raw))
        if text:
            self._keep(p.hid, text, bool(scope & 1))
            log.info("note from %s: %s", self.L.rooms.name_of(p.hid), text)

    def view(self):
        """Only the notes of our own room, or the lobby's when we are in none."""
        mine = self.L.rooms.mine if self.L.rooms.room() is not None else None
        return {"notes": [n for n in self.ring if n["rid"] == mine], "notes_dropped": self.dropped}


LTD_LAB_SYNC = 0x10         # lab_mode.py's JSON kind of D_LT; a helper without --lab ignores D_LT kinds >= 0x10
AGENT_NOTE_MAX = 1024       # bytes of UTF-8
AGENT_NOTE_RESEND_S, AGENT_NOTE_TRIES = 1.0, 10
AGENT_NOTE_WATCH_S = 1.0
AGENT_NOTE_SEEN = 256
AGENT_NOTE_BURST, AGENT_NOTE_RATE = 20, 2.0     # per sender; a note over it is not acked, so it comes again
AGENT_NOTE_IN, AGENT_NOTE_OUT = "note.in", "note.out"
AGENT_NOTE_IN_MAX = 1 << 20     # bytes of note.in; a note past it starts a new file, the full one kept as note.in.1


def agent_note_text(s):
    """s with control characters as spaces, or None: empty, not text, or over AGENT_NOTE_MAX bytes."""
    if not isinstance(s, str):
        return None
    s = "".join(" " if unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") else c for c in s).strip()
    return s if s and len(s.encode("utf-8")) <= AGENT_NOTE_MAX else None


def agent_note_msg(body):
    """The {"op": "note"} or {"op": "note_ack"} in a D_LT body of kind LTD_LAB_SYNC, else None."""
    if body[:1] != bytes([LTD_LAB_SYNC]) or b'"note' not in body:
        return None
    try:
        m = json.loads(body[1:].decode("utf-8"))
    except ValueError:
        return None
    return m if isinstance(m, dict) and m.get("op") in ("note", "note_ack") else None


class AgentNotes:
    """Text between the agents driving two helpers (--agent-notes; off otherwise): `ctl note TEXT` or a line appended
    to note.out goes to the lab peer (else every linked peer) as an LTD_LAB_SYNC {"op": "note"}, resent until acked;
    one received is appended to note.in as "time, the sender's helper id, the name it gave, text" and acked."""

    def __init__(self, links, state_dir, lab=lambda: None):
        self.L = links  # type: Links
        self.lab, self.clock = lab, links.clock
        self.in_path = os.path.join(state_dir, AGENT_NOTE_IN)
        self.out_path = os.path.join(state_dir, AGENT_NOTE_OUT)
        self.id = struct.unpack(">I", os.urandom(4))[0]     # a restarted helper's ids are not taken for copies
        self.pending = collections.OrderedDict()            # id -> {"m", "to": {hid: tries}, "t": next send}
        self.seen, self.buckets = {}, {}
        self.watch_t = self.clock()
        try:
            st = os.stat(self.out_path)
            self.out_pos, self.out_ino = st.st_size, st.st_ino     # what was there before we started is not sent
        except OSError:
            self.out_pos, self.out_ino = 0, None
        self.out_tail = b""

    def recipients(self):
        lab = self.lab()
        p = lab.peer() if lab is not None else None
        if p is not None:
            return [p]
        return [p for p in self.L.peers.values() if p.state == "linked" and p.sess is not None]

    def me(self):
        lab = self.lab()
        name = self.L.local.get("name") or self.L.hid.hex()[:8]
        return name + ("/" + lab.label if lab is not None and getattr(lab, "label", None) else "")

    def send(self, text):
        """(True, what was sent) or (False, why not); it goes out from tick()."""
        t = agent_note_text(text)
        if t is None:
            return False, "a note is 1-%d bytes of UTF-8 text" % AGENT_NOTE_MAX
        to = self.recipients()
        if not to:
            return False, "no linked helper to send it to"
        self.id = (self.id + 1) & 0xFFFFFFFF
        m = {"op": "note", "id": self.id, "from": self.me(), "text": t}
        self.pending[self.id] = {"m": m, "to": dict((p.hid, 0) for p in to), "t": self.clock()}
        names = ", ".join(p.name or p.label() for p in to)
        log.info("note %d to %s: %s", self.id, names, t)
        return True, "note %d to %s" % (self.id, names)

    def _send(self, p, m):
        self.L._send(D_LT, bytes([LTD_LAB_SYNC]) + json.dumps(m, ensure_ascii=False).encode("utf-8"), p)

    def tick(self):
        now = self.clock()
        if now >= self.watch_t + AGENT_NOTE_WATCH_S:
            self.watch_t = now
            self._watch()
        for nid, n in list(self.pending.items()):
            if now < n["t"]:
                continue
            n["t"] = now + AGENT_NOTE_RESEND_S
            for hid, tries in list(n["to"].items()):
                p = self.L.peers.get(hid)
                if tries >= AGENT_NOTE_TRIES:
                    log.warning("note %d: no ack from %s after %d tries", nid, p.label() if p else hid.hex(), tries)
                    del n["to"][hid]
                    continue
                n["to"][hid] = tries + 1
                if p is not None and p.state == "linked":
                    self._send(p, n["m"])
            if not n["to"]:
                del self.pending[nid]

    def next_due(self):
        due = [self.watch_t + AGENT_NOTE_WATCH_S] + [n["t"] for n in self.pending.values()]
        return max(0.0, min(due) - self.clock())

    def _watch(self):
        try:
            st = os.stat(self.out_path)
        except OSError:
            self.out_pos, self.out_ino, self.out_tail = 0, None, b""
            return
        if st.st_ino != self.out_ino or st.st_size < self.out_pos:     # a new or truncated file: from its start
            self.out_pos, self.out_ino, self.out_tail = 0, st.st_ino, b""
        if st.st_size == self.out_pos:
            return
        try:
            with open(self.out_path, "rb") as f:
                f.seek(self.out_pos)
                data = f.read(64 * AGENT_NOTE_MAX)
        except OSError as e:
            log.warning("note.out: %s", e)
            return
        self.out_pos += len(data)
        lines = (self.out_tail + data).split(b"\n")
        self.out_tail = lines.pop()[:4 * AGENT_NOTE_MAX]
        for raw in lines:
            text = raw.decode("utf-8", "replace")
            if text.strip():
                ok, what = self.send(text)
                if not ok:
                    log.warning("note.out: %s: %r not sent", what, text[:80])

    def _allow(self, hid, now):
        tokens, t = self.buckets.get(hid, (AGENT_NOTE_BURST, now))
        tokens = min(AGENT_NOTE_BURST, tokens + (now - t) * AGENT_NOTE_RATE)
        ok = tokens >= 1
        self.buckets[hid] = (tokens - 1 if ok else tokens, now)
        return ok

    def on_datagram(self, p, body):
        """True if body was a note or its ack (LinkTest's D_LT kinds >= 0x10, before the lab's)."""
        m = agent_note_msg(body)
        if m is None:
            return False
        nid = m.get("id")
        if not isinstance(nid, int) or isinstance(nid, bool):
            return True
        if m["op"] == "note_ack":
            n = self.pending.get(nid)
            if n is not None and n["to"].pop(p.hid, None) is not None:
                log.info("note %d acked by %s", nid, p.name or p.label())
                if not n["to"]:
                    del self.pending[nid]
            return True
        text = agent_note_text(m.get("text"))
        if text is None:
            return True
        seen = self.seen.setdefault(p.hid, collections.deque(maxlen=AGENT_NOTE_SEEN))
        if nid not in seen:
            if not self._allow(p.hid, self.clock()):
                return True
            frm = re.sub(r"\s+", "_", agent_note_text(m.get("from")) or "") or p.name or p.hid.hex()[:8]
            # p.hid is the link's (every datagram is MAC'd under its session); frm is only what the note says
            line = "%s %s %s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.L.wall())), p.hid.hex(),
                                      frm, text)
            try:
                if os.path.exists(self.in_path) and \
                        os.path.getsize(self.in_path) + len(line.encode("utf-8")) > AGENT_NOTE_IN_MAX:
                    os.replace(self.in_path, self.in_path + ".1")
                with open(self.in_path, "a", encoding="utf-8") as f:
                    f.write(line)
            except OSError as e:
                log.warning("note from %s not kept: %s", frm, e)
                return True             # not acked: it comes again
            seen.append(nid)
            log.info("note from %s: %s", frm, text)
        self._send(p, {"op": "note_ack", "id": nid})
        return True


