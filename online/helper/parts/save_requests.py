class SaveRequests:
    """Our Saturn's saves over the call: its own for a game it may host (SAVE_PUT, SAVE_ZPUT), and the shared one of the
    game about to start (SAVE?, SAVE_ZQ)."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.kept = collections.OrderedDict()  # game -> (our Saturn's save for it, its packed form), the newest last

    def put(self, call, seq, body):
        """SAVE_PUT total u16, off u16, piece: our Saturn's save for its disc, in order (total 0: it has none)."""
        if len(body) < 4:
            return self.helper.error(seq, E_BAD_BODY)
        total, off = struct.unpack(">HH", body[:4])
        piece = body[4:]
        if total > SAVE_MAX or off + len(piece) > total:
            return self.helper.error(seq, E_BAD_BODY)
        if off == 0:
            call["save_in"] = bytearray(total)
            if self.links:
                self.links.save_total = total
        buf = call.get("save_in")
        if buf is None or len(buf) != total:
            return self.helper.error(seq, E_BAD_BODY)
        buf[off:off + len(piece)] = piece
        if self.links:
            self.links.save_t = self.links.clock()
        if off + len(piece) == total and self.links:
            self._here("SAVE_PUT", bytes(buf))
        return self.helper.ok(seq)

    def _here(self, how, save, packed=None):
        """Our Saturn's save for its disc is here, whole (b"": it has none)."""
        L = self.links
        L.my_save, L.my_packed, L.my_save_game, L.save_due = save, packed, self.helper.game, False
        self.kept.pop(self.helper.game, None)
        if save:
            self.kept[self.helper.game] = (save, packed)
        while len(self.kept) > SAVES_KEPT:
            self.kept.popitem(last=False)
        log.info("%s: our Saturn's save for %08X: %s%s", how, self.helper.game,
                 "%d bytes" % len(save) if save else "none",
                 ", packed %d" % len(packed) if packed and len(packed) < len(save) else "")

    def have(self, call, seq, body):
        """SAVE_HAVE total u16, crc u32: the save our Saturn has now -> OK arg 1, it is here (total 0: it has none, and
        that is taken); 0: send it."""
        if len(body) < 6 or not self.links:
            return self.helper.error(seq, E_BAD_BODY)
        total, crc = struct.unpack(">HI", body[:6])
        if total > SAVE_MAX:
            return self.helper.error(seq, E_BAD_BODY)
        L = self.links
        L.save_t = L.clock()
        save, packed = self.kept.get(self.helper.game, (b"", None)) if total else (b"", None)
        if total and (len(save) != total or save_crc(save) != crc):
            return encode(T_OK, seq, b"\0\0")
        L.save_total = len(packed or save)
        self._here("SAVE_HAVE", save, packed)
        return encode(T_OK, seq, b"\0\1")

    def put_packed(self, call, seq, body):
        """SAVE_ZPUT total u16, crc u32, packed u16, off u16, piece: our Saturn's save, packed (packed == total: plain),
        in order. The last piece is refused when it does not unpack to that length and CRC."""
        if len(body) < 11 or not self.links:
            return self.helper.error(seq, E_BAD_BODY)
        head, (total, crc, size, off), piece = body[:8], struct.unpack(">HIHH", body[:10]), body[10:]
        if total > SAVE_MAX or not 0 < size <= total or off + len(piece) > size:
            return self.helper.error(seq, E_BAD_BODY)
        L = self.links
        if off == 0:
            call["save_z"] = (head, bytearray())
            L.save_total = size         # what the modem carries: _save_time's wait is for that
        was, buf = call.get("save_z", (None, b""))
        if was != head or off > len(buf):
            return self.helper.error(seq, E_BAD_BODY)
        buf[off:off + len(piece)] = piece
        L.save_t = L.clock()
        if len(buf) == size:
            packed = bytes(buf)
            save = packed if size == total else save_unpack(packed, total)
            if save is None or save_crc(save) != crc:
                log.warning("SAVE_ZPUT: our Saturn's save for %08X did not unpack to what it said: refused",
                            self.helper.game)
                return self.helper.error(seq, E_BAD_BODY)
            self._here("SAVE_ZPUT", save, packed)
        return self.helper.ok(seq)

    def packed_piece(self, call, seq, body):
        """SAVE_ZQ off u16, piece u8 -> SAVE_Z has u8 (SAVE's), total u16, crc u32, packed u16, off u16, up to `piece`
        bytes of the packed save (packed == total: plain; piece 0: only the head)."""
        if len(body) < 3 or not self.links:
            return self.helper.error(seq, E_BAD_BODY)
        off, size = struct.unpack(">HB", body[:3])
        L = self.links
        L.save_t = L.clock()
        ls = L.ls
        live = ls is not None and ls.sid is not None
        if live and not self.offered(call):
            log.info("SAVE_ZQ: refused, the session is not the one our Saturn was offered")
            return self.helper.error(seq, E_BUSY)
        if not live or ls.shared_save.data is None:
            return encode(T_SAVE_Z, seq, bytes(SAVE_Z_HEAD))
        if ls.shared_save.packed is None:    # before our Saturn's GO: no game is on this line, nor starts without it
            ls.shared_save.packed = save_pack(ls.shared_save.data)
        piece = ls.shared_save.packed[off:off + min(size, 126 - SAVE_Z_HEAD)]
        return encode(T_SAVE_Z, seq,
                      struct.pack(">BHIHH", SAVE_OWN if ls.host else 1, len(ls.shared_save.data),
                                  save_crc(ls.shared_save.data),
                                  len(ls.shared_save.packed), off) + piece)

    def offered(self, call):
        """The session is the one whose START this call last had, its save here: its SAVE? and GO go through. False: it
        began again since, or still waits for the host's save."""
        ls = self.links.ls
        return not ls.shared_save.waiting and call.get("ls_offered", ls.sid) == ls.sid

    def piece(self, call, seq, body):
        """SAVE? off u16 [piece u8] -> SAVE has u8 (0: no shared save in this session; SAVE_OWN: it is our Saturn's
        own, the host's, so its game writes it back), total u16, off u16, piece (SAVE_PIECE, or the size asked for up to
        SAVE_PIECE_MAX). E_BUSY, never 0, for a session that is not (yet) the Saturn's to start (offered)."""
        if len(body) < 2:
            return self.helper.error(seq, E_BAD_BODY)
        off = struct.unpack(">H", body[:2])[0]
        size = min(body[2], SAVE_PIECE_MAX) if len(body) >= 3 and body[2] else SAVE_PIECE
        if self.links:
            self.links.save_t = self.links.clock()
        ls = self.links.ls if self.links else None
        live = ls is not None and ls.sid is not None
        if live and not self.offered(call):
            log.info("SAVE?: refused, the session is not the one our Saturn was offered")
            return self.helper.error(seq, E_BUSY)
        blob = ls.shared_save.data if live else None
        if blob is None:
            return encode(T_SAVE, seq, struct.pack(">BHH", 0, 0, 0))
        has = SAVE_OWN if ls.host else 1
        return encode(T_SAVE, seq, struct.pack(">BHH", has, len(blob), off) + blob[off:off + size])


