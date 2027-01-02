class HostStart:
    """The start of a room's game, by its host: who plays, the countdown, everybody's disc loading, the question when
    one doesn't, the game running and its end."""

    def __init__(self, rooms):
        self.rooms, self.L = rooms, rooms.L  # type: Rooms, Links

    def press(self):
        """Host: every seated console with the game (and, in a lockstep game, every watcher) loads it and goes in.
        It counts down START_COUNT_S first, whoever hosts (every member's STATE seconds and the page show it; a pings
        client's ROOM the ms left); the load starts when it ends (tick), the host's cancel (DEC_CANCEL) clears it.
        Pressed again: it stands."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        if r.count_end is not None:
            return 0, r.count_n                         # pressed again: the countdown stands
        return self.begin(r, START_COUNT_S > 0)

    def begin(self, r, count=False):
        if not r.game:
            return E_NO_GAME, 0
        if r.phase in (PH_LOADING, PH_WAITING):
            return self._pressed_again(r)
        if r.playing:
            return E_PLAYING, 0
        if self.rooms.seating.sit_out(r):
            self.rooms.changed(r)
        used, kind, pad, delay = game_seats(r.title, r.game)
        lack, line, short = self.rooms.who_plays.start_lacking(r, count)
        if lack:
            r.count_end = None
            self.rooms.say(r, short, me_too=False)
            self.L.news.tell(line, short)
            self.rooms.changed(r, "start refused: " + line)
            return E_NOT_IN_GAME, lack
        plays = [s[0] if s and self.rooms.can_play(s[0]) else None for s in r.seats[:used]]
        while kind == K_LOCKSTEP and len(plays) > 1 and plays[-1] is None:
            plays.pop()                 # the pads past the last seated player are not plugged in
        players = [h for h in plays if h]
        # every other member with the game runs it too (seated past the game's ports or watching), so the host can
        # seat it while it plays
        watchers = [h for h in r.members if kind == K_LOCKSTEP and h not in players and self.rooms.can_play(h) and
                    self.rooms.who_plays.has_game(h, r.game) and self.L.versions.gate(r, h) == 0]
        if (kind == K_RELAY and len(players) != 2) or not players or len(set(players) | set(watchers)) < 2:
            return E_NOBODY, 0      # a host alone waits for someone
        me = self.L.hid
        lshost = me if me in players or me in watchers else players[0]
        why = ""                        # why Per player, the game's default, cannot run
        if kind == K_LOCKSTEP and r.dmode == DM_EDGE:
            old = [h for h in players + watchers if h in self.L.peers and self.L.peers[h].ver < PER_PLAYER_VERSION]
            apart = None if old else self.rooms.who_plays.apart(players + watchers, lshost)
            if self.rooms.game_settings.may_fall_back(r):
                why = "%s needs an update" % self.rooms.name_of(old[0], r) if old else \
                    self.rooms.who_plays.apart_line(r, apart, lshost)[0] if apart else ""
                old = apart = None
            if old:
                names = [self.rooms.name_of(h, r) for h in old]
                self.rooms.refusal = "%s DreamPi or PC %s too old for Per player: update %s, or pick another delay " \
                                     "choice" % (
                    " and ".join(n + "'s" for n in names), *(("is", "it") if len(old) == 1 else ("are", "them")))
                self.rooms.say(r, _old_lines(names[0])[1], me_too=False)
                self.L.news.tell(self.rooms.refusal, r.news[1])
                self.rooms.changed(r, "the start is refused: " + self.rooms.refusal)
                return E_OLD_HELPER, 0
            if apart:
                line, short, old = self.rooms.who_plays.apart_line(r, apart, lshost)
                self.rooms.refusal = "%s: %swait a few seconds, or pick another delay choice" % (
                    line, "update it, " if old else "")
                self.rooms.say(r, short, me_too=False)
                self.L.news.tell(self.rooms.refusal, r.news[1])
                self.rooms.changed(r, "the start is refused: " + self.rooms.refusal)
                return E_NOT_LINKED, 0
        if count or self.rooms.who_plays.unchecked(r):
            r.count_end, r.count_n, r.count_late = self.L.clock() + START_COUNT_S, len(players), False
            self.rooms.say(r, "Starting in %.0f s" % START_COUNT_S)     # a disc that shows no idle seconds reads this
            self.rooms.changed(r, "the start counts down %.0f s" % START_COUNT_S)
            return 0, len(players)
        r.count_end = None
        if why:
            self.rooms.game_settings.fall_back(r, why)
        r.stamp += 1
        r.start = dict(stamp=r.stamp, sid=struct.unpack(">I", os.urandom(4))[0] | 1, game=r.game, kind=kind,
                       delay=delay, pad=pad, lshost=lshost,
                       plays=plays, watchers=watchers, go=False, dmode=r.dmode)
        self.L.versions.begin(r.start)
        now = self.L.clock()
        r.start.update(start_watch(now + START_LOAD_S))
        r.phase, r.playing, r.start_t, r.over_since = PH_LOADING, True, now, None
        r.ready = []                    # said for this game: the next one is asked afresh
        r.deadline, r.expires = now + START_LOAD_S, now + START_EXPIRE_S
        left = [h for h in r.members if h not in plays and h not in watchers]
        lack = [h for h in left if not self.rooms.who_plays.has_game(h, r.game)]
        r.gated = {h: why for h, why in ((h, self.L.versions.gate(r, h)) for h in left if h not in lack) if why > 0}
        if lack or r.gated:
            line, short = self.rooms.who_plays.who_lacks(r, lack, r.title or "the game", r.game) if lack else \
                self.L.versions.line(r, r.gated, True)
            self.rooms.say(r, short, me_too=False)
            self.L.news.tell(line, short)
        self.rooms.changed(r, "start %08X %s: %d playing, %d watching%s" % (
            r.game, r.title, len(players), len(watchers),
            "; left out: " + ", ".join(self.rooms.name_of(h, r) for h in left) if left else ""))
        self.rooms.our_start.follow(r)
        return 0, len(players)

    def _pressed_again(self, r):
        """Start while a start stands. Its game's disc asks the host about who is missing; Aether's menu has only Start."""
        n, missing = sum(1 for h in r.start["plays"] if h), self.rooms.start_loading.missing(r)
        if r.phase == PH_WAITING and self.L.local["title"] == AETHER_TITLE:
            if self.L.hid in missing:
                self.cancel(r, "the host starts again")
                return self.press()
            self.decide(DEC_GO)
        elif missing:
            line = "Waiting for %s to load" % ", ".join(self.rooms.name_of(h, r) for h in missing)
            self.L.news.tell(line, line if len(line) <= NEWS_MAX else "Waiting for %d players to load" % len(missing))
        return 0, n

    def host_left(self, r):
        """The countdown is over and our Saturn has said goodbye: nobody would answer for this start."""
        saturn = self.L.presence
        if not saturn.said_bye or saturn.here or saturn.returning:
            return False
        r.count_end = None
        self.rooms.say(r, "The start stopped: %s is away" % self.rooms.name_of(self.L.hid, r))
        self.rooms.changed(r, "the countdown ended: our Saturn has hung up")
        return True

    def decide(self, what):
        """Host, while the start waits for consoles that did not load: start without them, wait, or cancel. Arg: how
        many were missing. Pressed when no start stands: nothing happens."""
        r, err = self.rooms.hosted()
        if err:
            return err, 0
        if r.count_end is not None and what == DEC_CANCEL:   # the countdown: it stops, nothing loads
            return self.stop_count(r)
        if r.phase not in (PH_LOADING, PH_WAITING) or not r.start:
            return 0, 0
        missing = self.rooms.start_loading.missing(r)
        names = ", ".join(self.rooms.name_of(h, r) for h in missing) or "nobody"
        if what == DEC_GO:
            silent = [h for h in missing if self.rooms.start_loading.silent(h, r)]
            if r.start["lshost"] in silent:
                self.rooms.say(r, self.L.versions.line(r, {r.start["lshost"]: G_SILENT}, False)[1])
                self.cancel(r, "the lockstep host's disc did not say which it is")
                return 0, len(missing)
            if silent:
                self._drop_silent(r, silent)
            r.start["go"] = True
            r.phase = PH_LOADING
            self.rooms.our_start.sync(r.start)
            self.rooms.changed(r, "the host starts without %s" % names)
        elif what == DEC_WAIT:
            r.phase, r.deadline = PH_LOADING, self.L.clock() + START_LOAD_S
            r.start["ask_t"] = r.deadline
            self.rooms.changed(r, "the host waits %.0f s more for %s" % (START_LOAD_S, names))
        elif what == DEC_CANCEL:
            self.say_cancelled(r)
            self.cancel(r, "the host cancelled it")
        else:
            return E_BAD_BODY, 0
        return 0, len(missing)

    def cannot_load(self, r, hid, stamp):
        """Host: that console says it cannot load the start's game. Nobody left to play with: the start is over, else the
        host is asked now."""
        st = r.start
        if r.phase not in (PH_LOADING, PH_WAITING) or not st or st.get("go") or st["stamp"] & 0xFF != stamp or \
                hid in st["failed"] or hid not in self.rooms.start_loading.included(st):
            return
        st["failed"].append(hid)
        name = self.rooms.name_of(hid, r)
        line = "%s can't load %s" % (name, r.title or "the game")
        short = line if len(line) <= NEWS_DISC else "%s can't load the game" % name
        self.rooms.say(r, short, me_too=False)
        self.L.news.tell(line, short)
        left = [h for h in self.rooms.start_loading.included(st) if h not in st["failed"]]
        if st["kind"] != K_LOCKSTEP or len(left) < 2 or st["lshost"] not in left or not set(left) & set(st["plays"]):
            self.cancel(r, line)
        else:
            self.set_phase(r, PH_WAITING, line + "; the host decides")
            self.rooms.changed(r)

    def say_cancelled(self, r):
        self.rooms.say(r, "%s cancelled the start" % self.rooms.name_of(self.L.hid), me_too=False)
        self.L.news.tell("Start cancelled")       # else our own "Starting in" stands until NEWS_S

    def stop_count(self, r):
        r.count_end = None
        self.say_cancelled(r)
        self.rooms.changed(r, "the host cancelled the countdown")
        return 0, 0

    def countdown(self):
        """Seconds our room's start has left (to the load while the host's Start counts down, to the host's question
        while loading, to its lapse while the host decides); while it plays without us, until our side of a relay game
        gives up waiting for it; or None."""
        r = self.rooms.room()
        pt = self.L.relay.patch
        if r is not None and r.phase == PH_PLAYING and pt is not None and pt.held_since is not None:
            return max(0, int(pt.held_since + HELD_S - self.L.clock() + 0.999))
        if r is not None and r.phase == PH_IDLE and r.count_end is not None:
            return max(0, int(r.count_end - self.L.clock() + 0.999))
        if r is None or r.phase not in (PH_LOADING, PH_WAITING):
            return None
        t = r.deadline if r.phase == PH_LOADING and not (r.start and r.start.get("go")) else r.expires
        return None if t is None else max(0, int(t - self.L.clock() + 0.999))

    def step(self, r, now):
        """Host: the start's phase from where its consoles are. True when it changed."""
        st = r.start
        if r.phase in (PH_LOADING, PH_WAITING):
            if st is None:
                return self.set_phase(r, PH_IDLE, "no start")
            if self._runs(r):
                return self.set_phase(r, PH_PLAYING, "playing %s" % r.title)
            if r.expires is not None and now >= r.expires:
                self.rooms.say(r, "The start was cancelled: not everyone loaded")
                self.cancel(r, "not everyone loaded in %.0f s" % START_EXPIRE_S, send=False)
                return True
            if self._check_discs(r):
                self.rooms.changed(r)
                return False
            missing = self.rooms.start_loading.missing(r)
            asks = r.phase == PH_LOADING and not st.get("go") and r.deadline is not None
            mute = []
            if asks:
                silent = [h for h in missing if self.rooms.start_loading.silent(h, r)]
                self._save_time(r, now, silent)
                mute = self._mute(r, now, silent)
                out = [h for h in mute if h in st["watchers"] and h != st["lshost"]]
                if out:
                    self._drop_silent(r, out)
                    self.rooms.changed(r, "watchers whose disc did not say which it is are left out")
                    return False
            if asks and missing and (now >= r.deadline or (now >= st["ask_t"] and (
                    mute or any(map(self.rooms.start_loading.hung_up, missing))))):
                slow = [h for h in missing if self.rooms.start_loading.still_loading(h)]
                if mute:
                    self.rooms.say(r, self.L.versions.line(r, {h: G_SILENT for h in mute}, False)[1])
                elif slow:
                    self.rooms.say(r,
                                   "%s still loading - seat held" % ", ".join(self.rooms.name_of(h, r) for h in slow))
                return self.set_phase(r, PH_WAITING, "not loaded after %.0f s: %s; the host decides" % (
                    now - r.start_t, ", ".join(self.rooms.name_of(h, r) for h in missing)))
        elif r.phase == PH_PLAYING:
            live = self._runs(r) if st and st["kind"] == K_LOCKSTEP else (st is not None and self._still_playing(r))
            if live:
                r.over_since = None
                return False
            if r.over_since is None:
                r.over_since = now
            if now - r.over_since >= ROOM_OVER_S or (st and st["lshost"] == self.L.hid):
                self.set_phase(r, PH_IDLE, "its game is over")
                self.rooms.say(r, "The game is over - back to the room")
                if self.rooms.our_start.current and self.rooms.our_start.current[0] == r.rid:
                    self.rooms.our_start.end("the game is over")
                return True
        return False

    def set_phase(self, r, phase, why):
        over = r.phase == PH_PLAYING and phase == PH_IDLE
        r.phase, r.playing = phase, phase != PH_IDLE
        if phase == PH_IDLE:
            r.deadline = r.expires = None
        log.info("room %08X: %s", r.rid, why)
        if over and r.line:
            self.rooms.seating.rotate(r)
        return True

    def cancel(self, r, why, send=True):
        r.phase, r.playing, r.deadline, r.expires = PH_IDLE, False, None, None
        r.count_end = None
        if r.start:
            r.start["go"] = False
        if send:
            self.rooms.changed(r, "start cancelled: " + why)
        else:
            log.info("room %08X: start cancelled: %s", r.rid, why)
        if self.rooms.our_start.current and self.rooms.our_start.current[0] == r.rid:
            self.rooms.our_start.end("the start was cancelled: " + why, back=True)

    def _check_discs(self, r):
        """Host, a listed game's discs loading: what each console's disc sent, against its report and the others'. A
        player's that differs ends the start, a watcher's leaves it. True when either happened."""
        st, V, game = r.start, self.L.versions, r.start["game"]
        if not V.rows(game):
            return False
        first = [r.host, st["lshost"]]
        started = sorted(self.rooms.start_loading.included(st), key=lambda h: h not in first)
        sent = [(h, V.sent(h, game)) for h in started if self.rooms.start_loading.ready(h, st, r.start_t)]
        sent = [(h, pair) for h, pair in sent if pair]
        odd = [h for h, pair in sent if pair != sent[0][1] or V.claims.get(h) not in (None, pair)]
        if not odd:
            return False
        for h, pair in sent:
            if V.claims.get(h) not in (None, pair):
                V.wrong[(h, game)] = V.claims[h]
            V.loaded[(h, game)] = pair
        log.warning("room %08X start %d %08X %s: NOT THE SAME DISC: %s", r.rid, st["stamp"], game, r.title, ", ".join(
            "%s disc %08X build %08X%s" % ((self.rooms.name_of(h, r),) + pair + (
                " (reported as disc %08X build %08X)" % V.claims[h] if V.claims.get(h) not in (None, pair) else "",))
            for h, pair in sent))
        ls = self.L.ls
        if set(odd) <= set(st["watchers"]) - {st["lshost"]} or (ls is not None and ls.sid == st["sid"]):
            self._drop(r, odd)
            self.rooms.who_plays.say_gates(r, odd)
        else:
            self.cancel(r, "the discs are not the same", send=False)
            if not self.rooms.who_plays.note_gate(r):
                self.rooms.who_plays.say_gates(r, odd)
        return True

    def _save_time(self, r, now, silent=()):
        """Host: the question waits for the shared save too, once a start, and the room hears why past START_LOAD_S.
        A room's host that is not the lockstep host is in no session: the size never reaches it."""
        st, L = r.start, self.L
        if st["kind"] != K_LOCKSTEP or st["lshost"] != L.hid or L.local["game"] != st["game"]:
            return
        if L.save_total and not st["save_s"]:
            st["save_s"] = 2 * L.save_total / START_SAVE_BPS
            r.deadline += st["save_s"]
            self.rooms.changed(r, "the shared save is %d bytes: the host is asked %.0f s later" % (
                L.save_total, st["save_s"]))
        moving = not silent and (L.save_due or (L.ls is not None and L.ls.sid == st["sid"]))   # a disc's line wins
        if st["ask_t"] <= now < r.deadline and moving and not st["save_said"] and not self.L.news.now()[0]:
            st["save_said"] = True
            self.rooms.say(r, "Sending %s's save" % self.rooms.name_of(L.hid, r))
            self.rooms.changed(r)

    def _mute(self, r, now, silent):
        """Host: those of silent it asks about. They have been on the disc PICK_WAIT_S, or the question is due anyway; a
        save's time is not for them."""
        seen = r.start["silent"] = {h: r.start["silent"].get(h, now) for h in silent}
        return [h for h in silent if now >= r.deadline or (now >= r.start["ask_t"] and now - seen[h] >= PICK_WAIT_S)]

    def _drop(self, r, hids):
        """Host: they leave the start that is loading; their helpers take their consoles back to the room."""
        st = r.start
        st["plays"] = [h if h not in hids else None for h in st["plays"]]
        st["watchers"] = [h for h in st["watchers"] if h not in hids]
        self.rooms.our_start.sync(st)
        if self.L.hid in hids:
            self.rooms.our_start.end("our disc is not the others'", back=True)

    def _drop_silent(self, r, hids):
        gates = {h: G_SILENT for h in hids}
        self._drop(r, hids)
        self.rooms.say(r, self.L.versions.line(r, gates, False)[1])

    def _runs(self, r):
        """The room's game runs: its lockstep host's Saturn is in the session; a relay game: either seat plays it."""
        st, L = r.start, self.L
        if st is None:
            return False
        if st["kind"] != K_LOCKSTEP:
            for h in [x for x in st["plays"] if x]:
                if h == L.hid:
                    if L.relay.patch is not None and L.relay.patch.active and L.relay.patch.game == st["game"]:
                        return True
                    continue
                p = L.peers.get(h)
                if p is not None and p.state == "linked" and p.where == W_PLAYING and p.game == st["game"]:
                    return True
            return False
        h = st["lshost"]
        if h == L.hid:
            return bool(L.ls is not None and L.ls.sid == st["sid"] and L.ls.active)
        p = L.peers.get(h)
        return p is not None and p.state == "linked" and p.where == W_PLAYING and p.game == st["game"]

    def _still_playing(self, r):
        st = r.start
        for h in [x for x in st["plays"] if x] + st["watchers"]:
            if h == self.L.hid:
                where, game = self.L.local["where"], self.L.local["game"]
                loading = self.L.presence.loading
            else:
                p = self.L.peers.get(h)
                if p is None or p.state != "linked":
                    continue
                where, game, loading = p.where, p.game, bool(p.lflags & L_LOADING)
            # a game disc's switchboard that is the lobby panel is back in the lobby, not in the game
            if where == W_PLAYING or loading or (where == W_SWITCHBOARD and game == st["game"] and
                                                 not self.rooms.rooms_client(h)):
                return True
        return False

    def busy(self, r):
        return E_STARTING if r.phase in (PH_LOADING, PH_WAITING) else E_PLAYING if r.phase == PH_PLAYING else 0


