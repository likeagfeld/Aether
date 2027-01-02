class SaturnLoads:
    """Discs our Saturn loads itself, from a menu on a Satiator: LOAD tells it to, LOADING says it does; after a game,
    or a RESET in one, it goes back to that menu."""

    def __init__(self, helper):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.next_load = None                 # (game, LOAD_ why): a LOAD answers the next POLL
        self.until = self.secs = None
        self.loaded_t = None            # the pending start (want_t) our Saturn last said LOADING for
        self.from_menu = False          # a Satiator menu (HELLO game 0, caps LOADS_DISCS) launched our Saturn's disc
        self.menu_disc = None           # [game, LOADs left]: the disc that menu launched, while it may go back to it
        self.return_sent = False        # this return to the room's LOAD of LOBBY_PICK was taken (LOADING)

    def new_program(self):
        """HELLO: the disc it was told to load, or was loading, is there or never came."""
        self.next_load = self.until = None

    def body(self):
        """LOAD for a client that mounts images itself, while its pick or the partner's still stands, else None."""
        if not self.next_load:
            return None
        game, why = self.next_load
        if why == LOAD_RETURN:
            return struct.pack(">IB", game, why) + _pack_str("", TITLE_MAX) + _pack_str("", 12)
        L = self.links
        p = L.partner.peer() if L else None
        again = L is not None and L.ls is not None and L.ls.boot.reloading() == game
        if not again and not ((L is not None and L.partner.want == game) if p is not None or why == LOAD_PARTNER else
                              self.helper.pick == game):
            self.next_load = None
            return None
        title = (self.helper.our_games.from_saturn or {}).get(game) or (L.view.title_for(game) if L else "")
        return (struct.pack(">IB", game, why) + _pack_str(title, TITLE_MAX) +
                _pack_str(L.view.shown_name(p) if p is not None else "", 12))

    def room_first(self, call):
        """Whether this POLL gets STATE before the room's LOAD: a menu that has just booted ignores that LOAD until it
        has read its room, which it does after a STATE. Until it loads, as its ROOM? may go unanswered too."""
        if call.get("stated") or self.helper.game or not self.helper.saturn_caps & CAP_ROOMS or \
                not (self.links and self.links.rooms.our_start.current):
            return False
        n = call["room_first"] = call.get("room_first", 0) + 1
        return n % ROOM_FIRST_POLLS == 1

    def on_loading(self, call, seq, body):
        if len(body) < 5:
            return self.helper.error(seq, E_BAD_BODY)
        game, status = struct.unpack(">IB", body[:5])
        if self.next_load and self.next_load[0] == game:
            self.next_load = None
        L = self.links
        self.helper.trip.on_loading(game)
        if game == LOBBY_PICK:
            self.menu_disc, call["was_reset"] = None, False     # sent back once: if it comes back, it stays
            if L:
                self.helper.trip.taken()
                L.news.hold()
            self.return_sent = call["returning"] = True
            log.info("LOADING the menu: our Saturn goes back to the menu that launched its disc (%s)",
                     "it cannot" if status == LD_FAILED else "returning")
            return self.helper.ok(seq)
        if status == LD_FAILED:
            log.info("LOADING %08X: the Saturn cannot load it", game)
            if L and L.partner.want == game:
                L.partner.drop("our Saturn cannot load it")
                L.rooms.our_start.cannot_load()
            if self.helper.pick == game:
                self.helper.set_pick(0)
            return self.helper.ok(seq)
        log.info("LOADING %08X %s", game, (self.helper.our_games.from_saturn or {}).get(game, ""))
        if L and L.partner.want == game:
            self.loaded_t = L.partner.want_t
        call["loading"] = True
        self.helper.launch.at = None
        self.until, self.secs = self.helper.clock() + LOAD_HOLD_S, LOAD_HOLD_S
        if L:
            L.presence.loading = True
            L.partner.want_launch = bool(game) and L.partner.want == game
        if game:
            self.helper.set_pick(game, LOAD_HOLD_S)
        if L:
            L._info_all()
        return self.helper.ok(seq)

    def was_reset(self, caps, same_line):
        """Whether this HELLO is from a disc a Satiator menu launched, RESET since: its way back (CAP_MENU_RETURN) was
        in memory and is gone. A power switch cuts the line, so on another line only a quick redial counts."""
        if self.helper.game and caps & CAP_MENU_RETURN and (self.from_menu or caps & CAP_LOADS_DISCS):
            self.menu_disc = [self.helper.game, RESET_LOADS]
            return False
        away = 0.0 if self.helper.away_since is None else self.helper.clock() - self.helper.away_since
        if not (self.menu_disc and self.menu_disc[0] == self.helper.game and not self.helper.lab and
                (same_line or away <= RESET_REDIAL_S)):
            self.menu_disc = None
        return self.menu_disc is not None

    def reset_back(self, call):
        """A POLL of a disc that was RESET: LOAD of the menu, as after a game, unless a start waits for this disc."""
        pend = self.helper.pending()
        if pend and pend[0] == self.helper.game:
            return
        if not self.menu_disc[1]:
            log.info("RESET: our Saturn does not take the way back to its menu; it stays on its disc's own lobby")
            self.menu_disc = self.next_load = None
            call["was_reset"] = False
            return
        self.menu_disc[1] -= 1
        if self.next_load:
            return
        self.next_load = (LOBBY_PICK, LOAD_RETURN)
        log.info("RESET: our Saturn was RESET on %08X; back to the Satiator menu it came from (LOAD)", self.helper.game)
        if self.links:
            self.links.presence.set_returning(True)
            if self.links.rooms.room() is not None:
                self.links.news.tell("Reset pressed: back to the room")


