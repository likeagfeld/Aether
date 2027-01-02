class RoomRequests:
    """What our Saturn asks of the rooms (ROOM_DO) and of the old two-player search (FIND)."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links

    def _shows_rooms(self):
        if not self.links.rooms_client:
            self.links.rooms_client = True      # a program that reads rooms shows them (an invite reaches it)
            self.links._info_all()

    def rooms(self, call, seq, body):
        self._shows_rooms()
        return encode(T_ROOMS, seq, self.links.rooms.screen.rooms_body(body[0] if body else 0))

    def room(self, call, seq, body):
        self._shows_rooms()
        return encode(T_ROOM, seq, self.links.rooms.screen.room_body(body[0] if body else 0))

    def do_once(self, call, seq, body):
        """A resend (our answer was lost) gets the same answer again: CREATE or INVITE must not run twice."""
        self._shows_rooms()
        last = call.get("room_do")
        if last and last[:2] == (seq, body):
            return last[2]
        reply = self._do(seq, body)
        call["room_do"] = (seq, body, reply)
        return reply

    def _do(self, seq, body):
        """ROOM_DO: op u8, a u8, b u32 -> OK arg, or ERROR. a: a peer idx (0: us), a seat (FF: none) or a room."""
        if len(body) < 6:
            return self.helper.error(seq, E_BAD_BODY)
        op, a, b = body[0], body[1], struct.unpack(">I", body[2:6])[0]
        R, L = self.links.rooms, self.links
        if op in DISC_REPORT_OPS:
            if len(body) >= 6 + DISC_REPORT:
                L.versions.report(body[6:])
            elif op == RO_DISC:
                return self.helper.error(seq, E_BAD_BODY)
            # not a declined invite, nor a restart
            elif not self.helper.game and (b or op not in (RO_ANSWER, RO_SWITCH)):
                L.versions.menu_reports = False

        def hid_of(idx):
            if idx == 0:
                return L.hid
            p = L._peer_by_idx(idx)
            return p.hid if p is not None else None
        seat, more = None if a == SEAT_NONE else a, b""
        if op == RO_CREATE:
            err, arg = R.create(private=bool(a))
        elif op == RO_JOIN:
            rid = R.screen.by_handle(a)
            err, arg = R.join(rid, watch=bool(b)) if rid is not None else (E_NO_ROOM, 0)
        elif op == RO_LEAVE:
            err, arg = R.leave()
        elif op == RO_INVITE:
            h = hid_of(a)
            err, arg = R.invite(h) if h else (E_NO_PEER, 0)
        elif op == RO_ANSWER:
            rid = R.screen.by_handle(a)
            err, arg = R.answer(rid, bool(b)) if rid is not None else (E_NO_ROOM, 0)
        elif op == RO_GAME:
            err, arg = R.set_game(b)
            if err == E_NOT_IN_GAME and L.seats_client:
                lack = R.who_plays.lackers(b)
                more = bytes([len(lack)] + lack)
        elif op == RO_PRIVATE:
            err, arg = R.set_private(bool(a))
        elif op == RO_SEAT:
            h = hid_of(b & 0xFF)
            err, arg = R.seat(h, seat) if h else (E_NO_PEER, 0)
        elif op == RO_REQUEST:
            err, arg = R.request(seat)
        elif op == RO_GRANT:
            h = hid_of(a)
            err, arg = R.grant(h, bool(b)) if h else (E_NO_PEER, 0)
        elif op == RO_START:
            err, arg = R.host_start.press()
        elif op == RO_DECIDE:
            err, arg = R.host_start.decide(a)
        elif op == RO_END:
            err, arg = R.our_start.end_game()
        elif op == RO_KICK:
            h = hid_of(a)
            err, arg = R.kick(h) if h else (E_NO_PEER, 0)
        elif op == RO_SWITCH:
            err, arg = R.our_start.switch(b)
        elif op == RO_DELAY:
            err, arg = R.set_delay_mode(a, b)
        elif op == RO_PINGS:
            err, arg = R.set_ping_limit(a)
        elif op in (RO_WAIT, RO_UNWAIT):
            err, arg = R.wait(op == RO_WAIT)
        elif op in (RO_READY, RO_UNREADY):
            err, arg = R.set_ready(op == RO_READY)
        elif op == RO_DISC:
            err, arg = 0, 0
        else:
            return self.helper.error(seq, E_BAD_BODY)
        log.info("ROOM_DO %d %d %08X -> %s", op, a, b, "error %d" % err if err else "OK %d" % arg)
        return encode(T_ERROR, seq, bytes([err, 0]) + more) if err else encode(T_OK, seq, bytes([0, min(arg, 255)]))

    def find(self, call, seq, body):
        if len(body) < 3 or body[2] > ROLE_DIRECT:
            return self.helper.error(seq, E_BAD_BODY)
        room = body[:2]
        if room != b"\x00\x00" and not all(0x30 <= b <= 0x39 for b in room):
            return self.helper.error(seq, E_BAD_BODY)
        role, addr = body[2], None
        if role == ROLE_DIRECT:
            raw, _ = _lenstr(body, 3, 32)
            addr = parse_address(_ascii(raw)) if raw is not None else None
            if addr is None:
                return self.helper.error(seq, E_BAD_BODY)
        if not self.links.finder.start(room.decode() if room != b"\x00\x00" else None, role, addr):
            return self.helper.error(seq, E_FULL, MAX_PEERS)
        return self.helper.ok(seq)


