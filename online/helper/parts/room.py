class Room:
    """One room as its host last sent it. seats[i] is (helper id, pad on that console) or None."""

    def __init__(self, rid, host, now):
        self.rid, self.host, self.ver = rid, host, 0
        self.private = self.playing = self.closed = False
        self.game, self.title = 0, ""
        self.game_t = -1e9              # host: when it was picked
        self.dmode = DM_ADAPTIVE
        self.fix = 0                    # Fixed: its frames (FIX_FRAMES), 0: measured
        self.early = {}                 # host: settings chosen while there was no game: the first one picked gets them
        self.instead = None             # host: the delay choice this game could not use (GameSettings)
        self.ping_max = 0               # ms: who is further from the host takes no seat; 0: no limit
        self.seats = [None] * ROOM_SEATS_MAX
        self.members = []               # join order: the first one after the host becomes host when it leaves
        self.names, self.mflags, self.pads = {}, {}, {}
        self.invites = []
        self.requests = {}              # helper id -> the seat it asked the host for
        self.start = None  # type: dict  # the last: stamp, sid, game, kind, delay, pad, lshost, plays, watchers, go
        self.stamp = 0
        self.start_t = None
        self.phase = PH_IDLE
        self.deadline = self.expires = None     # the start: when the host is asked about the missing, when it lapses
        self.over_since = None
        self.heard = now
        self.ask_t = self.denied = -1e9     # our room: when we last asked its host for it, and when it said it holds it no more
        self.host_lost = False
        self.passed = {}                # member -> how often we took it for the host and heard no room from it
        self.told_out = None            # when we last told its host, which lists us, that we are not in it
        self.news = (0, "")             # (seq, text): what the host last told the room happened
        self.ended = 0                  # the start stamp the host ended by hand
        self.line = []                  # the wait line, longest waiting first: the next game's free seats go to it
        self.ready = []                 # members who said Ready for the next game; a start clears it
        self.count_end = None           # the clock time the host's Start countdown ends (None: none runs)
        self.count_n = 0                # the players that countdown's start had (Start pressed again answers it)
        self.count_late = False         # the room was told whose list the ended countdown waits for
        self.sat_out = set()            # host: the members not counted (Links.lists.no_games) or not seated for their disc
        self.benched = set()            # host: of those, the ones that watch only because no seat was left to sit out in
        self.gated = {}                 # host: member -> why its disc keeps it from a seat, as the room was last told
        self.away = set()               # host: the members whose Saturn the room was told is reconnecting

    def seat_of(self, hid):
        return next((i for i, s in enumerate(self.seats) if s and s[0] == hid), None)

    def taken(self):
        return sum(1 for s in self.seats if s)

    def detached(self, hid):
        return bool(self.mflags.get(hid, 0) & M_DETACHED)


def _hids(body, off, n):
    return [bytes(body[off + 8 * i:off + 8 * i + 8]) for i in range(n)], off + 8 * n


def _secs(t, now):
    return 0xFFFF if t is None else max(0, min(0xFFFE, int(round(t - now))))


def count_ms(r, now):
    """ms until the room's Start countdown ends: 0 when none runs, else 1..65535 (1 once it is due)."""
    if r.count_end is None:
        return 0
    return max(1, min(0xFFFF, int(math.ceil((r.count_end - now) * 1000))))


def _suffixed(name, sfx):
    return "%s-%s" % (name[:11 - len(sfx)], sfx)


def room_pack(r, now):
    """The trailer after the start (phase, seconds to the host's question and to the lapse, go, news, the delay mode,
    then the wait line): an older helper stops reading before it."""
    fl = (RF_PRIVATE if r.private else 0) | (RF_PLAYING if r.playing else 0) | (RF_CLOSED if r.closed else 0)
    b = struct.pack(">II", r.rid, r.ver) + r.host + bytes([fl]) + struct.pack(">I", r.game) + _pack_str(r.title, TITLE_MAX)
    b += bytes([len(r.seats)]) + b"".join((s[0] + bytes([s[1]])) if s else NO_HID + b"\0" for s in r.seats)
    b += bytes([len(r.members)]) + b"".join(h + bytes([r.mflags.get(h, 0), r.pads.get(h, 1)]) +
                                             _pack_str(r.names.get(h, ""), 12) for h in r.members)
    b += bytes([len(r.invites)]) + b"".join(r.invites)
    b += bytes([len(r.requests)]) + b"".join(h + bytes([s]) for h, s in r.requests.items())
    st = r.start
    cnt, limits = count_ms(r, now), bytes([r.ping_max // 10, r.fix] if r.fix else [r.ping_max // 10] if r.ping_max else [])
    trailer = bytes([r.phase]) + struct.pack(">HH", _secs(r.deadline, now), _secs(r.expires, now)) + \
        bytes([int(bool(st and st.get("go")))]) + struct.pack(">BI", r.news[0] & 0xFF, r.ended) + \
        _pack_str(r.news[1], NEWS_MAX) + bytes([r.dmode]) + \
        (bytes([len(r.line)]) + b"".join(r.line) if r.line or r.ready or cnt or limits else b"") + \
        (bytes([len(r.ready)]) + b"".join(r.ready) if r.ready or cnt or limits else b"") + \
        (struct.pack(">H", cnt) if cnt or limits else b"") + limits
    if not st:
        return b + struct.pack(">I", 0) + trailer
    plays = [h or NO_HID for h in st["plays"]]
    return b + struct.pack(">IIIBBB", st["stamp"], st["sid"], st["game"], st["kind"], st["delay"], st["pad"]) + \
        st["lshost"] + bytes([len(plays)]) + b"".join(plays) + bytes([len(st["watchers"])]) + b"".join(st["watchers"]) + \
        trailer


def start_watch(ask_t):
    """What the room's host keeps beside a start and never sends (HostStart): it asks from ask_t on."""
    return dict(ask_t=ask_t, save_s=0.0, save_said=False, silent={}, failed=[])


def room_unpack(body, now):
    """A Room from a D_ROOM body, or None if it is cut short."""
    try:
        rid, ver = struct.unpack(">II", body[:8])
        r = Room(rid, bytes(body[8:16]), now)
        r.ver = ver
        fl, r.game = body[16], struct.unpack(">I", body[17:21])[0]
        r.private, r.playing, r.closed = bool(fl & RF_PRIVATE), bool(fl & RF_PLAYING), bool(fl & RF_CLOSED)
        t, off = _lenstr(body, 21, TITLE_MAX)
        if t is None:
            return None
        r.title = _shown(t)
        n, off = body[off], off + 1
        if n > ROOM_SEATS_MAX:
            return None
        r.seats = []
        for _ in range(n):
            h = bytes(body[off:off + 8])
            r.seats.append((h, body[off + 8]) if h != NO_HID else None)
            off += 9
        n, off = body[off], off + 1
        for _ in range(n):
            h = bytes(body[off:off + 8])
            r.members.append(h)
            r.mflags[h], r.pads[h] = body[off + 8], body[off + 9]
            nm, off = _lenstr(body, off + 10, 12)
            if nm is None:
                return None
            r.names[h] = _shown(nm)
        n = body[off]
        r.invites, off = _hids(body, off + 1, n)
        n, off = body[off], off + 1
        for _ in range(n):
            r.requests[bytes(body[off:off + 8])] = body[off + 8]
            off += 9
        if off + 4 > len(body):
            return None
        stamp = struct.unpack(">I", body[off:off + 4])[0]
        r.stamp = stamp
        if stamp:
            _, sid, game, kind, delay, pad = struct.unpack(">IIIBBB", body[off:off + 15])
            lshost = bytes(body[off + 15:off + 23])
            plays, off = _hids(body, off + 24, body[off + 23])
            watchers, off = _hids(body, off + 1, body[off])
            if len(lshost) != 8 or off > len(body) or len(plays) > LS_SEATS_MAX:
                return None
            r.start = dict(stamp=stamp, sid=sid, game=game, kind=kind, delay=delay, pad=pad, lshost=lshost,
                           plays=[h if h != NO_HID else None for h in plays], watchers=watchers, go=False)
        else:
            off += 4
        if off + 6 <= len(body):
            if body[off] > PH_PLAYING:
                return None
            r.phase = body[off]
            dl, ex = struct.unpack(">HH", body[off + 1:off + 5])
            r.deadline, r.expires = (None if dl == 0xFFFF else now + dl), (None if ex == 0xFFFF else now + ex)
            if r.start:                 # the next D_ROOM may make us the host of a start that still loads
                r.start.update(start_watch(now if r.deadline is None else r.deadline), go=bool(body[off + 5] & 1))
            if off + 11 <= len(body):
                seq, r.ended = struct.unpack(">BI", body[off + 6:off + 11])
                t, end = _lenstr(body, off + 11, NEWS_MAX)
                r.news = (seq, _shown(t) if t is not None else "")
                if t is not None and end < len(body) and body[end] < len(DELAY_MODES):
                    r.dmode = body[end]
                if t is not None and end + 1 < len(body):
                    line, off = _hids(body, end + 2, body[end + 1])
                    if off > len(body):
                        return None
                    r.line = line
                    if off < len(body):         # then who is ready; an older helper's body ends before it
                        ready, off = _hids(body, off + 1, body[off])
                        if off > len(body):
                            return None
                        r.ready = ready
                        if off + 2 <= len(body):    # then the Start countdown's ms
                            ms = struct.unpack(">H", body[off:off + 2])[0]
                            r.count_end = now + ms / 1000.0 if ms else None
                            r.ping_max = body[off + 2] * 10 if off + 3 <= len(body) else 0
                            if r.dmode == DM_FIXED and off + 4 <= len(body) and body[off + 3] in FIX_FRAMES:
                                r.fix = body[off + 3]
        else:
            r.phase = PH_PLAYING if r.playing else PH_IDLE
        return r
    except (IndexError, struct.error):
        return None


