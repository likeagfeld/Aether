class SharedSave:
    """The save every console of a game starts from: the host's, sent in pieces to the seats before their game
    starts."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.reset()

    def reset(self):
        self.data = None                # the session's shared save (b"": the host has none); None: no shared save
        self.packed = None              # as save_pack makes it, once our Saturn asks for it so
        self.buf = None                 # a seat: the host's save as it arrives
        self.got, self.crc = set(), 0

    @property
    def waiting(self):
        """A seat still receiving the host's save: no START for our Saturn, no D_LS_IN or D_LS_EDGE (the host keeps
        sending)."""
        return self.buf is not None

    def start_tail(self):
        """The LS_START tail: the shared save's length and CRC (LS_NO_SAVE: none)."""
        if self.data is None:
            return struct.pack(">HI", LS_NO_SAVE, 0)
        return struct.pack(">HI", len(self.data), zlib.crc32(self.data) & 0xFFFFFFFF)

    def expect(self, total, crc):
        """A seat: what the host's START says of the save to come."""
        if total == 0:
            self.data = b""
        elif total != LS_NO_SAVE and total <= SAVE_MAX:
            self.buf, self.crc = bytearray(total), crc
        elif total != LS_NO_SAVE:
            self.buf, self.crc = bytearray(), None      # never whole: no START without it
            log.warning("lockstep %08X: the host's save is %d bytes, over %d: our Saturn does not start", self.ls.sid,
                        total, SAVE_MAX)

    def send(self, p):
        for off in range(0, len(self.data or b""), LS_SAVE_PIECE):
            self.L._send(D_LS_SAVE, struct.pack(">IHH", self.ls.sid, len(self.data), off) +
                         self.data[off:off + LS_SAVE_PIECE], p)

    def on_save(self, p, body):
        if self.buf is None or len(body) < 8 or p.hid != self.ls.host_hid:
            return
        sid, total, off = struct.unpack(">IHH", body[:8])
        piece = body[8:]
        if sid != self.ls.sid or total != len(self.buf) or off + len(piece) > total or off in self.got:
            return
        self.buf[off:off + len(piece)] = piece
        self.got.add(off)
        if sum(min(LS_SAVE_PIECE, total - o) for o in self.got) < total:
            return
        if zlib.crc32(bytes(self.buf)) & 0xFFFFFFFF != self.crc:
            log.info("lockstep %08X: the host's save failed its check; asking again", self.ls.sid)
            self.got = set()
            return
        self.data, self.buf = bytes(self.buf), None
        log.info("lockstep %08X: the host's save is here (%d bytes)", self.ls.sid, len(self.data))
        self.ls.seat_pads.send()


