class SaturnHello:
    """HELLO: a program on our Saturn calls, a menu, a room program or a game's disc. What it can do is noted, what
    stood for the one before it ends, and WELCOME says what this helper can do."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links

    def answer(self, call, seq, body):
        if len(body) < 5:
            return self.helper.error(seq, E_BAD_BODY)
        ver, caps = body[0], struct.unpack(">I", body[1:5])[0]
        if ver < MIN_SATURN_VERSION:
            log.info("HELLO from version %d refused (helper needs %d)", ver, MIN_SATURN_VERSION)
            return self.helper.error(seq, E_VERSION, VERSION)
        prev = call.get("hello_game") if call["hello"] else None
        if not self.helper.set_game(body, 5):
            return self.helper.error(seq, E_BAD_BODY)
        # known before INFO says it is here
        early = self._disc(body) if ROOM_PROGRAMS.get(self.helper.game) else None
        # the disc's second HELLO only adds CAP_LOADS_DISCS (a Satiator found); any other repeat is a reset
        again = prev == self.helper.game and not call["caps"] & CAP_LOADS_DISCS and \
            caps == call["caps"] | CAP_LOADS_DISCS
        same_line = call["hello"] or call.get("kept_line", False)
        call.update(hello=True, ver=ver, caps=caps, hello_game=self.helper.game, stated=False, room_first=0)
        self.helper.saturn_ver, self.helper.saturn_caps = ver, caps
        if not self.helper.game:
            self.helper.loads.from_menu = bool(caps & CAP_LOADS_DISCS)
            self.helper.menu_title = self.helper.title    # a menu or a switchboard disc: the page's theme may follow it
        call["was_reset"] = self.helper.loads.was_reset(caps, same_line)
        if self.helper.our_games.from_saturn is not None and not caps & CAP_LOADS_DISCS and self.helper.game and \
                self.helper.game not in self.helper.our_games.from_saturn:
            log.info("the Saturn's game list dropped: %08X %r is not in it", self.helper.game, self.helper.title)
            self.helper.our_games.forget()
        if self.links:
            self._tell_links(ver, caps)
        was = call.pop("relay_game", 0)
        name = self.helper.player.load()
        came_back = self.helper.loads.return_sent and bool(self.links) and self.links.presence.returning
        returning = self.helper.launch.lobby if self.helper.launch.at is not None else 0
        self._start_afresh()
        if self.links:
            self._links_afresh(name, ver, caps, again)
        if returning and not self.helper.launch.lobby:
            self.helper.launch.game_over(returning, "its switchboard came back")
        self.helper.in_hello = False
        self._what_it_loads(caps)
        if self.links:
            self.helper.trip.on_hello(came_back)
        # lab mode hook (helper/lab_mode.py): a game step answers the front with T_LOAD (lab_game.py)
        if self.helper.lab:
            self.helper.lab.on_hello(caps, self.helper.game)
        disc = self._disc(body) if early is None else early
        log.info("HELLO ver %d caps %08X game %08X %r; name %r%s%s", ver, caps, self.helper.game, self.helper.title,
                 name, "; back from %08X" % was if was else "", disc)
        return self._welcome(seq, name, ver, caps, was)

    def _tell_links(self, ver, caps):
        """What this program shows of the others."""
        self.links.rooms_client = bool(caps & CAP_ROOMS)
        self.links.ram4 = bool(caps & CAP_RAM4)
        self.links.pings_client = bool(caps & CAP_PINGS) or self.helper.title == AETHER_TITLE
        self.links.roster_client = bool(caps & CAP_ROSTER) and ver >= LOBBY_SATURN_VERSION
        self.links.presence.slow_back = bool(self.helper.game) and not caps & (CAP_MENU_RETURN | CAP_LOADS_DISCS)
        self.links.seats_client = bool(caps & CAP_ROOM_SEATS)
        self.links.links_client = bool(caps & CAP_LINKS)
        self.links.status_client = ver >= STATUS_SATURN_VERSION
        self.links.menu_ver = ver if caps & CAP_LOADS_DISCS and not self.helper.game else 0
        self.links.card_unread = self.links.card_unread and self.links.menu_ver >= STATUS_SATURN_VERSION

    def _start_afresh(self):
        for part in (self.helper.our_games, self.helper.launch, self.helper.loads):
            part.new_program()
        self.helper.in_hello = True
        self.helper.set_pick(0)
        self.helper.shelf.refresh()

    def _links_afresh(self, name, ver, caps, again):
        """again: the same disc once more, only saying that it found a Satiator."""
        L = self.links
        # a Saturn nobody sits at (CAP_UNATTENDED: a test card driven remotely) is never idle; not CAP_DEBUG,
        # which every switchboard disc sends (sbc.h SB_CAPS)
        L.presence.touch_counts = ver >= LOBBY_SATURN_VERSION and not caps & CAP_UNATTENDED
        L.presence.touch()
        L.presence.loading = L.partner.want_launch = L.reset_needed = False
        if not again:
            L.relay.end("re-attach")
            if L.ls and not L.ls.boot.reattach() and L.ls.active:
                L.ls.end("our Saturn re-attached")
            L.partner.clear_ready("HELLO", forget=ver < LOBBY_SATURN_VERSION)
        L.my_save, L.my_packed, L.save_total, L.save_due = None, None, 0, bool(caps & CAP_SAVE)
        L.set_local(name=name, where=W_SWITCHBOARD, partner=NO_HID)
        L.presence.set_here(True)

    def _what_it_loads(self, caps):
        """A Saturn with a Satiator: what LOAD tells it on its next POLL, a start it is late for or the way to its
        menu."""
        L = self.links
        if caps & CAP_LOADS_DISCS and L and L.partner.want and L.partner.want != self.helper.game and \
                (L.rooms.our_start.current or L.partner.peer()):
            if self.helper.loads.loaded_t == L.partner.want_t:
                log.info("pending start %08X: our Saturn said LOADING and came back on %08X; not loaded again",
                         L.partner.want, self.helper.game)
                if not self.helper.game and not (L.ls and L.ls.boot.reloading()):
                    L.rooms.our_start.came_back()
            else:
                self.helper.loads.next_load = (L.partner.want, LOAD_PARTNER)
                log.info("pending start %08X: our Saturn loads it (LOAD on its next POLL)", L.partner.want)
        reboot = L.ls.boot.reloading() if L and L.ls else 0
        if caps & CAP_LOADS_DISCS and reboot and reboot != self.helper.game and not L.ls.boot.reload_sent:
            self.helper.loads.next_load, L.ls.boot.reload_sent = (reboot, LOAD_PARTNER), True
            log.info("boot retry %08X: our Saturn loads it again (LOAD on its next POLL)", reboot)
        if L and L.presence.returning and self.helper.game and caps & CAP_MENU_RETURN and \
                not self.helper.loads.return_sent and (self.helper.loads.from_menu or caps & CAP_LOADS_DISCS):
            self.helper.loads.next_load = (LOBBY_PICK, LOAD_RETURN)
            log.info("back to the room: our Saturn's switchboard returns to the Satiator menu (LOAD)")

    def _welcome(self, seq, name, ver, caps, was):
        caps_out = CAPS if self.links else CAPS & ~(CAP_PEERS | CAP_PLAY)
        if ver < STATUS_SATURN_VERSION:
            caps_out &= ~(CAP_ROOM_STATUS | CAP_DISC_REPORT | CAP_PLAYER_GAMES)
        if self.links and self.links.seats_client:
            caps_out |= CAP_ROOM_SEATS
        caps_out |= caps & (CAP_SAVE_PACKED | CAP_LINKS) if self.links else 0
        if self.helper.launcher and self.helper.launcher.available():
            caps_out |= CAP_LAUNCH
        if self.helper.launch.lobby_disc_here():
            caps_out |= CAP_LOBBY_DISC
        if self.helper.lab:  # lab mode hook (helper/lab_mode.py)
            caps_out |= self.helper.lab.caps()
        caps_out |= self.helper.debug_caps
        if self.helper.line.keep_s:
            caps_out |= CAP_KEEP_LINE
        nb = name.encode("ascii")
        body_out = bytes([VERSION]) + struct.pack(">I", caps_out) + bytes([len(nb)]) + nb + struct.pack(">I", was)
        pend = self.helper.pending()
        if ver >= LOBBY_SATURN_VERSION and pend:
            body_out += struct.pack(">I", pend[0]) + _pack_str(pend[1], 12)
            log.info("pending start: %08X with %s", pend[0], pend[1])
        return encode(T_WELCOME, seq, body_out)

    def _disc(self, body):
        """Our Saturn's disc ids (HELLO after the title; a disc before them sends none) and its file's here, given to
        the links for DiscCheck. Returns HELLO's log text."""
        _, end = _lenstr(body, 9, TITLE_MAX)
        sat = struct.unpack(">II", body[end:end + 8]) if end + 8 <= len(body) else (0, 0)
        g = self.helper.shelf.find(self.helper.game) if self.helper.game else None
        here = tuple((g.get("disc") if g else None) or (0, 0))
        if self.helper.game and self.links:
            self.links.set_disc(self.helper.game, sat, here)
        if sat[0] and here[0] and sat != here:
            log.info("our Saturn's disc %08X build %08X is not the disc file's here (%08X %08X, %s)", sat[0], sat[1],
                     here[0], here[1], g["cue"])
        return "; disc %08X build %08X" % sat if sat[0] else ""


