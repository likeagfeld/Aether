class Companion:
    """What the page shows and does: every action is this helper's player's, under the same rules as its Saturn."""

    OPS = ("create", "join", "leave", "answer", "invite", "game", "private", "seat", "request", "grant", "start",
           "decide", "end", "kick", "lt_set", "switch", "restart", "delay", "method", "house")
    HOST_OPS = ("game", "private", "grant", "start", "decide", "end", "kick", "switch", "restart", "delay")
    DECIDE = {"go": DEC_GO, "wait": DEC_WAIT, "cancel": DEC_CANCEL}

    def __init__(self, helper):
        self.H, self.L = helper, helper.links  # type: Helper, Links
        self.cost_s, self.builds = 0.0, 0

    def _title(self, game):
        return (self.L.view.title_for(game) or "%08X" % game) if game else ""

    def _where(self, where, game):
        t = self._title(game)
        if where == W_SWITCHBOARD:
            return "In lobby"
        if where == W_WITH_OTHER:
            return ("Playing " + t).strip()
        if where == W_SWITCHING:
            return ("Picked " + t).strip()
        if where == W_LOADING:
            return ("Loading " + t).strip()
        return WHERE_TEXT.get(where, "Joining")

    def _mine(self):
        L, H = self.L, self.H
        if H.launch.press_reset:
            return "Game over: press Reset"
        if L.presence.returning:
            return "Returning to the room"
        if L.presence.away_said():
            return self._where(*L.view.status_of(L.hid))
        if H.launch.lobby_loading or (H.launch.at is not None and H.launch.lobby):
            return "Loading the lobby"
        if L.presence.loading or H.launch.at is not None:
            return self._where(W_LOADING, L.partner.want or H.pick)
        where = L.presence.where()
        if L.view.lobby_state() == LB_OFFLINE and where != W_PLAYING:
            return "Offline"
        if where == W_PLAYING:
            pt = L.relay.patch
            if not ((L.ls is not None and L.ls.active) or (pt is not None and (pt.active or pt.held_since is not None))):
                return "Game over: press Reset" if not H.launch.lobby_disc_here() else "Game over"
            return ("Playing " + self._title(L.local["game"])).strip()
        if where == W_SWITCHBOARD and L._lflags(False) & L_IDLE:
            return "Idle"
        return self._where(*(L.view.status_of(L.hid) if where == W_AWAY else (where, L.local["game"])))

    def _theirs(self, p):
        w = self.L.view.row_where(p, True, True)
        return self._where(*(self.L.view.status_of(p.hid) if w[0] in (W_AWAY, W_RECONNECTING, W_LOST) else w))

    def _who(self, h, r=None):
        return {"id": h.hex(), "name": self.L.rooms.name_of(h, r), "me": h == self.L.hid}

    def _member(self, r, h):
        R = self.L.rooms
        fl = r.mflags.get(h, 0)
        p = self.L.peers.get(h)
        status = self._mine() if h == self.L.hid else (self._theirs(p) if p else "")
        if r.playing:
            fl &= ~M_OLD                # a game's own switchboard never shows rooms
        live = self.L.rooms.live_ports.now(r)
        seat = r.seat_of(h)
        if live and (seat is None or seat >= live[1] or seat in live[2]) and status.startswith("Playing"):
            status = "Watching " + r.title
        ls = self.L.ls
        c = ls.rcfg if ls is not None and ls.rcfg and ls.rcfg["sid"] == ls.sid else None
        port = ls.port_of(h) if c else None
        if port is not None and ls.seat_gone(port) and not status.startswith("Returning"):
            status = "Left - idle pad"
        if status == "In lobby":       # on the menu, here; or a start's member on its game disc before play
            w, g = self.L.view.status_of(h)
            status = self._where(W_LOADING, g) if w == W_LOADING else "In the room"
        out = dict(self._who(h, r), status=status, tags=[t for bit, t in MEMBER_FLAGS if fl & bit])
        if h == R.next_host(r):
            out["tags"].append("NEXT HOST")
        if h in r.requests:
            out["wants"] = r.requests[h] + 1
        out["watching"] = r.seat_of(h) is None
        line = self.L.versions.member_line(r, h)
        if line:
            out["disc"] = line
        return out

    def _room(self, r):
        R, me = self.L.rooms, self.L.hid
        host = r.host == me
        live = R.live_ports.now(r)
        seats = []
        for i, s in enumerate(r.seats):
            seats.append(dict(self._member(r, s[0]), seat=i + 1) if s else {"seat": i + 1})
            if live:
                seats[-1]["port"] = "now" if i < live[1] and i not in live[2] else "off" if i < live[1] else "out"
        out = {"id": "%08x" % r.rid, "host": self._who(r.host, r), "i_host": host, "game": "%08x" % r.game,
               "title": r.title, "private": r.private, "playing": r.playing, "seats": seats,
               "delay_mode": DELAY_MODES[r.dmode], "delay_fix": r.fix,
               "delay_default": dict(enumerate(DELAY_MODES)).get(R.game_settings.default_mode(r)),
               "watching": [self._member(r, h) for h in r.members if r.seat_of(h) is None],
               "invited": [self._who(h, r) for h in r.invites],
               "requests": [dict(self._who(h, r), seat=s + 1) for h, s in r.requests.items()],
               "my_seat": None if r.seat_of(me) is None else r.seat_of(me) + 1,
               "my_request": r.requests[me] + 1 if me in r.requests else None, "games": [],
               "phase": ("idle", "loading", "waiting", "playing")[r.phase], "secs": R.host_start.countdown(),
               "used": game_seats(r.title, r.game)[0] if r.game else ROOM_SEATS_MAX,
               "not_loaded": [R.name_of(h, r) for h in (R.start_loading.missing(r) if r.phase in (PH_LOADING, PH_WAITING) else [])],
               "live": bool(live and host), "in_game": sorted(h.hex() for h in live[3]) if live else [],
               "can_ask": not host and (r.phase == PH_IDLE or bool(live)),   # a guest asks for a seat mid-game too
               "switching": bool(host and R.our_start.switching and R.our_start.switching[0] == r.rid)}
        if host:
            for g, fl, t in self.H.our_games.room_rows():
                if fl & GAME_HERE:
                    out["games"].append({"id": "%08x" % g, "title": t, "all": bool(fl & GAME_PLAYABLE),
                                         "without": [R.name_of(h, r) for h in R.who_plays.counted(r) if not R.who_plays.has_game(h, g)]})
            out["no_games"] = R.who_plays.why_me() or NO_GAMES_HERE
            out["games"].sort(key=lambda x: (x["title"].encode("ascii", "replace"), x["id"]))     # the panel's order
        return out

    def _health(self):
        L, ls = self.L, self.L.ls
        now = L.clock()
        if ls is not None and ls.sid is not None:
            ports = ls.relay.ports if ls.relay else ls.ports
            names = ["" if s is None or s >= len(ls.srcs) or not ls.srcs[s] else ls._src_name(s) for s in ports]
            names += ["P%d" % (i + 1) for i in range(len(names), ls.seats)]
            f = ls.feed
            delay = ls.session_log.health["delay"] if ls.session_log.health else ls.delay
            out = {"kind": "lockstep", "title": self._title(ls.game), "delay": delay, "seats": ls.seats,
                   "host": L.rooms.name_of(ls.host_hid), "you_host": ls.host, "started": ls.active,
                   "you": {"seat": None if ls.seat is None else ls.seat + 1, "stalls": f.aux["stalls"],
                           "drops": f.aux["drops"], "rx_bad": f.aux["rx_bad"], "runs": f.run + 1},
                   "report": None, "desyncs": ls.relay.desync if ls.relay and ls.relay.checked_n else None,
                   "checks": ls.relay.desync_text(ls._src_name) if ls.relay else None, "sid": "%08x" % ls.sid,
                   "first_differed": dict((p, f) for p, (f, _) in ls.relay.part_first.items()) if ls.relay else None,
                   "method": ls.host_delay.method_view() if ls.host and ls.room else None}
            h = ls.session_log.health
            if h:
                rows = [dict(x, seat=i + 1, name=names[i]) for i, x in enumerate(h["rows"][:len(names)])]
                live = [x for x in rows if not x["gone"] and x["held"]]
                worst = max(live, key=lambda x: x["held"]) if live else None
                out["report"] = {"frame": h["frame"], "fps": None if h["fps"] is None else round(h["fps"], 1),
                                 "rows": [dict(x, late=None if x["late"] is None else round(x["late"])) for x in rows],
                                 "waits_on": worst["name"] if worst else None, "t": round(h["t"], 1)}
            return out, (now - h["t"]) if h else None
        pt = L.relay.patch
        if pt is not None and pt.active:
            p = L.peers.get(pt.hid)
            return ({"kind": "relay", "title": self._title(pt.game), "partner": pt.name, "sent": pt.tx_bytes,
                     "received": pt.rx_bytes, "lost": pt.lost}, (now - p.last_rx) if p else None)
        return None, None

    def state(self):
        """(state, live): live (ages, the page's own cost) changes every call and is left out of the version."""
        t0 = time.perf_counter()
        L, R, me = self.L, self.L.rooms, self.L.hid
        mine = R.room()
        can_invite = mine is None or mine.host == me

        def where(h, status):
            r = R.room_of(h)
            if r is None or status != "In lobby":
                return status
            return "In your room" if r.host == me else "In %s's room" % R.name_of(r.host, r)
        players = [dict(self._who(me), status=where(me, self._mine()), room=mine is not None, invite=False)]
        others = []
        for p in L.view.shown():
            if p.state == "gone":
                continue
            status = self._theirs(p)
            others.append(dict(self._who(p.hid), status=where(p.hid, status), room=R.in_room(p.hid),
                               free=status == "In lobby" and not R.in_room(p.hid),
                               invited=bool(mine and p.hid in mine.invites),
                               invite=can_invite and p.state == "linked" and not (
                                   mine and (p.hid in mine.members or p.hid in mine.invites))))
        players += sorted(others, key=lambda x: not x.pop("free"))     # free players first
        rooms = []
        for r in R.screen.listed():
            if r.rid == R.mine:
                continue
            rooms.append({"id": "%08x" % r.rid, "host": self._who(r.host, r), "title": r.title,
                          "private": r.private, "playing": r.playing, "seats": len(r.seats), "taken": r.taken(),
                          "members": len(r.members), "invited": R.invited(r),
                          "who": [R.name_of(h, r) for h in r.members],
                          "can_join": not r.playing and (not r.private or R.invited(r))})
        health, age = self._health()
        code, until = R.note
        if mine:
            where = ("Your room" if mine.host == me else "%s's room" % R.name_of(mine.host, mine)) + \
                " - " + (mine.title or "no game yet") + " - " + PHASE_TEXT[mine.phase]
        else:
            where = ("Not in the lobby", "Looking for players", "In the lobby", "Left the lobby (idle)", "Offline",
                     "Lobby full", "Left the lobby (Saturn off)")[L.view.lobby_state()]
        prompt = L.ls.title_prompt() if L.ls is not None else None
        if prompt:
            where = prompt
        st = {"me": dict(self._who(me), status=players[0]["status"]), "lobby": L.view.lobby_state(), "players": players,
              "prompt": prompt,
              "mister": bool(self.H.launcher and self.H.launcher.available()),
              "where": where, "news": L.news.now()[1] or None, "out_of_date": [t for _, t, _ in L.view.out_of_date()],
              "rooms": rooms, "room": self._room(mine) if mine else None, "health": health,
              "todo": self.H.launch.manual_step(),
              "linktest": self.H.lt.view(), "house": {"mode": L.household.mode(), "forced": L.household.forced},
              "note": WEB_ERRORS.get(code, "Refused (error %d)." % code)
              if code not in (0, E_RESTARTED) and L.clock() < until else None}
        st.update(L.notes.view())
        self.cost_s += time.perf_counter() - t0
        self.builds += 1
        return st, {"age": None if age is None else round(age, 1),
                    "cost_ms": round(self.cost_s * 1000.0 / self.builds, 2), "builds": self.builds}

    def method(self, req):
        """The room's host, while its helper runs the game's lockstep: Adaptive or Fixed n from the next frame bundled,
        and the room's mode with it (Per player only through "delay", for the next game)."""
        L, R = self.L, self.L.rooms
        r, ls = R.room(), L.ls
        if r is None or r.host != L.hid:
            return 403, {"ok": False, "error": WEB_ERRORS[E_NOT_HOST]}
        mode, n = req.get("mode"), req.get("n")
        try:
            n = None if n is None else int(n)
        except (TypeError, ValueError):
            return 400, {"ok": False, "error": "Bad request."}
        if mode not in ("adaptive", "fixed") or (mode == "fixed") != (n is not None) or \
                (n is not None and not LS_DELAY_MIN <= n <= LIVE_FIXED_MAX):
            return 400, {"ok": False, "error": "Adaptive, or Fixed %d to %d." % (LS_DELAY_MIN, LIVE_FIXED_MAX)}
        if ls is None or not ls.host or ls.sid is None:
            return 409, {"ok": False, "error": "No game of yours is playing: pick the room's input delay instead."}
        m = DELAY_MODES.index(mode)
        err = ls.host_delay.method_refused(m, n)
        if not err:
            R.set_delay_mode(m, n if n in FIX_FRAMES else 0)     # the room shows it; it ends any method set before
            err = ls.host_delay.method(m, n)
        log.info("companion: method %s%s -> %s", mode, "" if n is None else " %d" % n, err or "OK")
        L.presence.touch()
        return (409, {"ok": False, "error": err, "method": ls.host_delay.method_view()}) if err else \
            (200, {"ok": True, "method": ls.host_delay.method_view()})

    def act(self, req):
        """(HTTP status, reply) for one action from the page."""
        L, R, me = self.L, self.L.rooms, self.L.hid
        op = req.get("op") if isinstance(req, dict) else None
        if op == "note":
            return self.L.notes.from_page(req)
        if op not in self.OPS:
            return 400, {"ok": False, "error": "Unknown action."}
        if op == "lt_set":
            return self.H.lt.set_from_page(req)
        if op == "method":
            return self.method(req)
        if op == "house":
            if req.get("value") not in list(HOUSE_MODES):
                return 400, {"ok": False, "error": "Bad request."}
            if L.household.forced:
                return 409, {"ok": False, "error": "This helper was started with --lan-addr, which decides it."}
            L.household.choose(req["value"])
            return 200, {"ok": True}
        try:
            kw = {}
            if op in ("invite", "seat", "grant", "kick"):
                kw["hid"] = bytes.fromhex(req["player"])
                if len(kw["hid"]) != 8:
                    raise ValueError("player")
            if op in ("join", "answer"):
                kw["rid"] = int(req["room"], 16)
            if op in ("seat", "request"):
                s = req.get("seat")
                kw["seat"] = None if s is None else int(s) - 1
                if kw["seat"] is not None and not 0 <= kw["seat"] < ROOM_SEATS_MAX:
                    raise ValueError("seat")
            if op in ("game", "switch"):
                kw["game"] = int(req["game"], 16)
            if op in ("create", "private"):
                kw["private"] = bool(req.get("private"))
            if op == "delay":
                kw["mode"] = DELAY_MODES.index(req["mode"])
            if op in ("grant", "answer"):
                kw["yes"] = bool(req.get("yes"))
            if op == "join":
                kw["watch"] = bool(req.get("watch"))
            if op == "decide":
                kw["what"] = self.DECIDE[req["what"]]
        except (KeyError, ValueError, TypeError, AttributeError):
            return 400, {"ok": False, "error": "Bad request."}
        r = R.room()
        hosting = r is not None and r.host == me
        if not hosting and (op in self.HOST_OPS or (op == "seat" and kw["hid"] != me) or
                            (op == "invite" and r is not None)):
            log.info("companion: %s refused: not the host", op)
            return 403, {"ok": False, "error": WEB_ERRORS[E_NOT_HOST]}
        err, arg = R.do("switch" if op == "restart" else op, **kw)
        L.presence.touch()
        log.info("companion: %s %s -> %s", op, " ".join("%s=%s" % (k, v.hex() if isinstance(v, bytes) else v)
                                                      for k, v in sorted(kw.items())), "error %d" % err if err else "OK")
        if err:
            lacks = err == E_NOT_IN_GAME and op in ("game", "start", "switch", "restart", "invite")   # the news names them
            why = L.news.now()[1] + "." if lacks else \
                R.refusal if err in (E_OLD_HELPER, E_NOT_LINKED, E_NOT_READY, E_TOO_MANY) else WEB_ERRORS.get(err, "Error %d." % err)
            return 403 if err == E_NOT_HOST else 409, {"ok": False, "error": why}
        return 200, {"ok": True, "arg": arg}


