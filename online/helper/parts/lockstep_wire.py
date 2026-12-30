def ls_chk(data):
    c = 0x5A
    for b in data:
        c = (((c << 1) | (c >> 7)) & 0xFF) ^ b
    return c


def ls_up(run, pad, info=0, width=1, v2=False, lead=None):
    """The Saturn's packet for one run of the game's input step: its pad as sampled then (high byte first). v2 (A6): the
    hook sends a run only when its pad changed or every few runs; a run it skipped had the pad of the run before.
    lead (A4, a hook that took LS_RATE): LEAD, the byte before the check."""
    body = bytes([run & 0xFF]) + (pad & ((1 << 8 * width) - 1)).to_bytes(width, "big") + bytes([info & 0xFF])
    if lead is not None:
        body += bytes([lead & 0xFF])
    sync = LS_UPSYNC3 if lead is not None else LS_UPSYNC2 if v2 else SYNC
    return bytes([sync]) + body + bytes([ls_chk(body)])


def ls_rate(frame, runs):
    """The hook sends a run every `runs` runs (1, or LS_UPK) and its packets start A4 from then on."""
    body = bytes([frame & 0xFF, runs])
    return bytes([LS_RATE]) + body + bytes([ls_chk(body)])


def ls_reset():
    """The hook resets its console (a v3 hook whose LEAD has LS_LEAD_RESET)."""
    body = b"RS"
    return bytes([LS_RESET]) + body + bytes([ls_chk(body)])


def ls_pad_reset(pkt):
    """A packet ending in A9 gets a 00 after it: a hook that skips the packet takes the A9 as RESET's first byte and
    the byte after it as RESET's second, so the next packet's sync would be lost (every go-back from there, too)."""
    return pkt + b"\x00" if pkt[-1] == LS_RESET else pkt


def ls_local(to, n, seat):
    """Runs [to - n, to) are the hook's to play from its own pad in row place `seat`, every other pad idle."""
    body = bytes([to & 0xFF, min(n, 255), seat])
    return bytes([LS_LOCAL]) + body + bytes([ls_chk(body)])


def ls_local_window(rate):
    """LS_LOCAL_S in runs at a step rate."""
    return min(max(int(math.ceil(LS_LOCAL_S * rate)), LS_LOCAL_RUNS[0]), LS_LOCAL_RUNS[1])


def ls_up_local(run, pads, info=0, lead=LS_LEAD_NONE, width=2):
    """A hook's packet at a run it played alone: the pad it played then and at the two runs before."""
    body = bytes([run & 0xFF]) + ls_row(pads, width) + bytes([info & 0xFF, lead & 0xFF])
    return bytes([LS_UPLOCAL]) + body + bytes([ls_chk(body)])


class LsUp(tuple):
    """An up packet (run low byte, pad, info, LEAD or None); hist: the pads of the two runs before (A3), or None."""
    hist = None


def ls_span(frame, n):
    """n bundles from frame on, each the same as the one before it (a v2 hook)."""
    body = bytes([frame & 0xFF, n])
    return bytes([LS_SPAN]) + body + bytes([ls_chk(body)])


def ls_down(frame, prev, cur, width=1):
    """A bundle as the hook takes it: frame low byte, a mask of the seats whose pad changed (seats 1-8, then 9-12
    in a second byte when there are more than 8), then those pads. prev and cur are rows: width bytes per seat."""
    mask, pads, seats = 0, bytearray(), len(cur) // width
    for i in range(seats):
        a, b = prev[i * width:(i + 1) * width], cur[i * width:(i + 1) * width]
        if a != b:
            mask |= 1 << i
            pads += b
    body = bytes([frame & 0xFF, mask & 0xFF] + ([mask >> 8] if seats > 8 else [])) + bytes(pads)
    return bytes([SYNC]) + body + bytes([ls_chk(body)])


def ls_pad(b, width=1):
    """A pad the game takes as a pad. One byte (Saturn Bomberman): all four directions at once is its mark for no
    pad, except LS_SYNC itself; nobody sends LS_ABSENT. Two bytes (Guardian Heroes) and a transport slot: as sent."""
    if width >= 2:
        return b & ((1 << 8 * width) - 1)
    return b & 0x3F if b & 0xF0 == 0xF0 and b != LS_SYNC[1] else b & 0xFF


def ls_row(pads, width):
    return b"".join(p.to_bytes(width, "big") for p in pads)


def ls_start_seed(seats, width=1):
    return LS_MAGIC << 16 | seats << 8 | width


def ls_session_seed(sid):
    """The game's RNG seed for a session: every seat derives the same one from the session id."""
    return zlib.crc32(struct.pack(">I", sid)) or 1


class LsRecorder:
    """The bundles a host sends, as an lsrec file (notes/design.md, *Recorded inputs*): "lsrec 1 seats S width W", then
    "# seed XXXXXXXX" (the session seed the game played with, when known), "FRAME HEX" whenever the bundle differs from
    the one before (it holds until the next line), and "end N"."""

    def __init__(self, path, seats, width, seed=None):
        self.f = open(path, "w")
        self.f.write("lsrec 1 seats %d width %d\n" % (seats, width))
        if seed is not None:
            self.f.write("# seed %08X\n" % seed)
        self.prev, self.n = None, 0

    def add(self, frame, row):
        if frame != self.n:
            return
        self.n += 1
        if row != self.prev or not self.n % LS_DIGEST_EVERY:      # a checkpoint line: a file cut short ends there
            self.f.write("%d %s\n" % (frame, row.hex()))
            self.prev = row
        if not self.n % LS_DIGEST_EVERY:
            self.f.flush()

    def close(self):
        if self.f.closed:
            return
        self.f.write("end %d\n" % self.n)
        self.f.close()


def ls_rec_seed(path):
    """The session seed an lsrec file was played with ("# seed XXXXXXXX" among its first lines), or None (an older
    file: its seed was ls_session_seed of the recording's session id, which its name may give)."""
    with open(path) as f:
        for _ in range(8):
            w = f.readline().split()
            if len(w) == 3 and w[:2] == ["#", "seed"]:
                return int(w[2], 16)
    return None


def ls_rec_load(path):
    """(seats, width, [bundle per frame]) of an lsrec file; one with no end line holds the frames to its last line."""
    with open(path) as f:
        head = f.readline().split()
        if head[:2] != ["lsrec", "1"] or head[2] != "seats" or head[4] != "width":
            raise ValueError("%s: not an lsrec 1 file" % path)
        seats, width = int(head[3]), int(head[5])
        rows, row = [], None
        for line in f:
            w = line.split()
            if not w or w[0].startswith("#"):
                continue
            if w[0] == "end":
                rows += [row] * (int(w[1]) - len(rows))
                break
            frame, b = int(w[0]), bytes.fromhex(w[1])
            if len(b) != seats * width or frame < len(rows) or row is None and frame:
                raise ValueError("%s: bad line %r" % (path, line.strip()))
            rows += [row] * (frame - len(rows))
            rows.append(b)
            row = b
    return seats, width, rows


class LsUpParser:
    """Up packets from the Saturn's byte stream, LsUp (run low byte, pad, info, LEAD or None); resyncs on the next sync
    after a bad one (v2: an A6, A4 or A3 seen)."""

    def __init__(self, width=1):
        self.width = width
        self.buf = bytearray()
        self.bad = 0
        self.v2 = False

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            i = next((k for k, b in enumerate(self.buf) if b in (SYNC, LS_UPSYNC2, LS_UPSYNC3, LS_UPLOCAL)), -1)
            if i < 0:
                self.buf.clear()
                return out
            del self.buf[:i]
            v3, w = self.buf[0] in (LS_UPSYNC3, LS_UPLOCAL), self.width
            pads = 3 if self.buf[0] == LS_UPLOCAL else 1
            n = 4 + pads * w + v3
            if len(self.buf) < n:
                return out
            if ls_chk(self.buf[1:n - 1]) == self.buf[n - 1]:
                self.v2 = self.v2 or self.buf[0] != SYNC
                k = n - 2 - v3
                up = LsUp((self.buf[1], int.from_bytes(self.buf[2:2 + w], "big"), self.buf[k],
                           self.buf[n - 2] if v3 else None))
                if pads == 3:
                    up.hist = tuple(int.from_bytes(self.buf[2 + i * w:2 + (i + 1) * w], "big") for i in (1, 2))
                out.append(up)
                del self.buf[:n]
            else:
                self.bad += 1
                del self.buf[:1]


class LsDownParser:
    """The hook's receiver, byte for byte (patches/bomberman/hook.c): bundles in order, deltas on the last one."""

    def __init__(self, seats, width=1):
        self.seats, self.width = seats, width
        self.next = 0
        self.last = bytes(seats * width)
        self.st, self.need, self.body = 0, 0, bytearray()
        self.bad = 0
        self.v2 = False                 # a span of 0 came: the helper takes A6
        self.rate = None                # the runs of the last LS_RATE (a v3 hook then sends A4)
        self.is_rate = False
        self.masks = 2 if seats > 8 else 1
        self.resets = 0
        self.locals = []                # (to low byte, n, seat) of each LS_LOCAL taken (an LS_ACTIVE hook)

    def feed(self, data):
        out = []
        for b in data:
            if self.st in (0, 1, 6):
                if self.st and b == self.next & 0xFF:
                    self.body, self.st = bytearray([b]), 2 if self.st == 1 else 7
                else:
                    self.st = 1 if b == SYNC else 6 if b in (LS_SPAN, LS_RATE) else 9 if b == LS_RESET else \
                        13 if b == LS_LOCAL else 0
                    self.is_rate = b == LS_RATE
                    self.body = bytearray()
            elif self.st >= 13:
                if self.st < 16:
                    self.body.append(b)
                    self.st += 1
                else:
                    self.st = 0
                    if ls_chk(self.body) == b:
                        self.locals.append(tuple(self.body))
                    else:
                        self.bad += 1
            elif self.st >= 9:              # the hooks take the byte after any A9 as RESET's 52, sync or not
                self.st = self.st + 1 if b == (0x52, 0x53, 0x9E)[self.st - 9] else 0
                if self.st == 12:
                    self.resets += 1
                    self.st = 0
            elif self.st == 7:
                self.body.append(b)
                self.st = 8
            elif self.st == 8:
                self.st = 0
                if ls_chk(self.body) != b:
                    self.bad += 1
                    continue
                if self.is_rate:
                    self.v2, self.rate = True, self.body[1]
                    continue
                self.v2 = self.v2 or not self.body[1]
                for _ in range(self.body[1]):
                    out.append((self.next, self.last))
                    self.next += 1
            elif self.st in (2, 5):
                lo = self.st == 2
                if b >> (min(self.seats, 8) if lo else self.seats - 8):
                    self.bad += 1
                    self.st = 0
                    continue
                self.body.append(b)
                if lo and self.masks == 2:
                    self.st = 5
                    continue
                mask = int.from_bytes(self.body[1:1 + self.masks], "little")
                self.need, self.st = bin(mask).count("1") * self.width, 3 if mask else 4
            elif self.st == 3:
                self.body.append(b)
                self.need -= 1
                if not self.need:
                    self.st = 4
            else:
                self.st = 0
                if ls_chk(self.body) != b:
                    self.bad += 1
                    continue
                cur, k, w = bytearray(self.last), 1 + self.masks, self.width
                mask = int.from_bytes(self.body[1:1 + self.masks], "little")
                for i in range(self.seats):
                    if mask >> i & 1:
                        cur[i * w:(i + 1) * w] = self.body[k:k + w]
                        k += w
                self.last = bytes(cur)
                out.append((self.next, self.last))
                self.next += 1
        return out


