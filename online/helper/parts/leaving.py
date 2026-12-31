class Leaving:
    """How a lockstep game ends: a player leaves with A+B+C+Start, a seat is lost or never plays, the room stops
    everybody at one frame; and our own Saturn sent back to its room or its next disc."""

    def __init__(self, ls):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.leaver = None              # our Saturn, gone by its own reset as its session ended (leaver_tick)
        self.reset()

    def reset(self):
        self.stop = None                # every console leaves at this frame: dict(frame, game, t, done callback)
        self.left = False               # our player's A+B+C+Start was acted on
        self.end_after = None           # (why, tell): the game ended; we end once our player's A+B+C+Start is up
        self.far_t = {}                 # host: a source out of the game -> when it was last sent back to the room
        self.empty_t = None             # host: since when nobody plays (empty_check)
        self.over_news = None           # and what the room is told if it ends so

    def seat_leaves(self, src, body):
        """Host: a seat's LS_END. With its last words (_last_words) it is dropped at once; else its silence does it."""
        tail, w = body[5:], self.ls.width
        if self.ls.edge is None or body[4:5] != b"\0" or len(tail) < 9 or len(tail) != 9 + tail[8] * w:
            return
        last, first, n = struct.unpack(">iIB", tail[:9])
        x = self.ls.edge.leave(src, last, first,
                               [int.from_bytes(tail[9 + i * w:9 + (i + 1) * w], "big") for i in range(n)])
        if x is not None:
            log.info("lockstep %08X: --sync edge: %s left; an idle pad from frame %d", self.ls.sid,
                     self.ls.per_player.name(src), x)

    def leave_for(self, stop):
        """The session ends for a switch, or back to the room (game LOBBY_PICK): a hook that can reset its console does
        so when this helper does not load the next disc (or the lobby disc) itself (a launcher)."""
        f, now = self.ls.feed, self.L.clock()
        if not (self.ls.active and f is not None):
            return
        if stop["game"] == LOBBY_PICK:
            self.L.presence.set_returning(True)
        if f.leave_gone(now) or stop.get("gone"):
            log.info("lockstep %08X: our Saturn silent %.1f s since its player's leave at run %d: its hook reset it; "
                     "no RESET is sent unless it is heard again", self.ls.sid, now - f.last_rx, f.run)
            self.leaver = dict(feed=f, stop=stop, sid=self.ls.sid, t=now, load=True)
            return
        self._send_away(f, stop, self.ls.sid)

    def watch_far(self, s, now, why):
        """Host: a watcher that cannot keep up with the game (its link works in one direction only, or loses too much)
        is told to go back to the room; again each second it is still heard."""
        if s not in self.ls.relay.dead:
            self.ls.relay.dead.add(s)
            log.info("lockstep %08X: %s %s: it goes back to the room", self.ls.sid, self.ls._src_name(s), why)
            name = self.ls._src_name(s)
            self.L.rooms.game_news("%s stopped watching: its link does not keep up with the game" % name,
                                   "%s stopped watching: bad link" % name)
        self.send_home(s, now)

    def send_home(self, s, now):
        """Host: a console no longer in the game, but still heard, goes back to the room."""
        q = self.ls._peer_of(s)
        if q is not None and q.sess and now - self.far_t.get(s, -1e9) >= 1.0:
            self.far_t[s] = now
            self.L._send(D_LS_END, struct.pack(">IB", self.ls.sid, 0), q)

    def _send_away(self, f, stop, sid, reset=True):
        """leave_for's last step. reset False: only a launcher's load. Returns whether it was done."""
        back = stop["game"] == LOBBY_PICK
        if self.L.leave_to_room() if back else not self.L.hook_reset(stop["game"]):
            log.info("lockstep %08X: our Saturn leaves at run %d (stop frame %s); the launcher loads the %s", sid,
                     f.run, stop["frame"], "disc it goes back with" if back else "next disc")
        elif not reset:
            return False
        elif f.can_reset:
            log.info("lockstep %08X: our Saturn's hook resets the console at run %d (stop frame %s)", sid, f.run,
                     stop["frame"])
            for _ in range(3):
                self.ls.deliver(ls_reset())
        else:
            self.L.reset_needed = True          # nothing here can reset it: its player must
            log.info("lockstep %08X: our Saturn leaves at run %d (stop frame %s); its hook cannot reset it", sid,
                     f.run, stop["frame"])
        return True

    def leaver_in(self, data):
        """Our Saturn's bytes after a session that counted it as gone: its game's packets say it is still there."""
        if self.leaver is not None:
            self.leaver["feed"].feed(data)
            self.leaver_tick(self.L.clock())

    def leaver_may_hold(self):
        """A console counted as gone whose combo may still be held, were it only loading."""
        return self.leaver is not None and self.leaver["feed"].leave_may_hold(self.L.clock())

    def leaver_tick(self, now):
        """A console counted as gone is sent away only once its combo cannot be held any more: a launcher loads its
        disc then; a RESET goes only to one heard again, and still talking."""
        w = self.leaver
        if w is None or self.leaver_may_hold():
            return
        f = w["feed"]
        alive = f.lead_t > w["t"] and now - f.last_rx < LS_LEAVE_GONE_S
        load, w["load"] = w["load"], False
        if (alive or load) and self._send_away(f, w["stop"], w["sid"], reset=alive):
            self.leaver = None

    def back_to_room(self):
        """The game ends with no stop frame: our console goes back to the room when the session ends."""
        if self.ls.sid is not None and self.stop is None:
            self.stop = dict(frame=None, game=LOBBY_PICK, t=self.L.clock(), own=True)

    def on_release(self, why=None, tell=True):
        """Our player's leave, and an end of the game (why), act once A+B+C+Start is up: a console reset with it held
        boots to the BIOS CD player."""
        if why:
            self.end_after = (why, tell)
        f = self.ls.feed
        if f is not None and f.leave_held(self.L.clock()):
            return
        if self.end_after:
            self.ls.end(*self.end_after)
        elif f is not None and f.leaving and not self.left:
            self.our_player_left()

    def our_player_left(self):
        """Our player pressed A+B+C+Start (the hook's LEAD): the host (the room's host whenever it plays) ends the game
        for everyone at one frame, back to the room; anyone else leaves alone and its port plays on as an idle pad."""
        # the host's stop waits for our run: say so
        gone = not self.ls.host and self.ls.feed.leave_gone(self.L.clock())
        if self.left or not self.ls.active or self.stop is not None and not gone:
            return
        self.left = True
        if self.ls.host and self.ls.relay is not None:
            log.info("lockstep %08X: our player, the host, ends the game for everyone", self.ls.sid)
            self.stop_all(LOBBY_PICK, None)
            return
        log.info("lockstep %08X: our player leaves; the others play on with an idle pad in our port", self.ls.sid)
        if self.stop is None:
            self.stop = dict(frame=None, game=LOBBY_PICK, t=self.L.clock(), own=True)
        self.ls.end("our player left the game")

    def stop_all(self, game, done, over=None):
        """Host: bundle nothing past the next frame, so every console stops at the same run; once each has reached it
        (or LS_STOP_S), the session ends for a switch and done() runs. Returns that frame, or None (not the host).
        over: dict(why, news) when the game is over and not switched."""
        if not (self.ls.host and self.ls.relay is not None and self.ls.sid is not None):
            return None
        self.ls.bundles.flush()
        if self.ls.sid is None:            # our Saturn's line was dead: the game is over for every console
            if done:
                done()
            return None
        now = self.L.clock()
        if self.stop is not None:
            self.stop.update(game=game, done=done)
            for k in ("why", "news"):
                self.stop.pop(k, None)
            return self.stop["frame"]
        if self.ls.edge is not None:       # edge: no host bundles; every console stops at the host's horizon
            self.ls.edge.hold(self.ls.edge.horizon)
            frame = self.ls.edge.horizon
        else:
            f = self.ls.relay.loc_close()  # past what a console playing alone may already have played
            self.ls.relay.hold = f if self.ls.relay.hold is None else min(self.ls.relay.hold, f)
            frame = self.ls.relay.hold
        self.stop = dict(frame=frame, game=game, t=now, done=done, sent=0.0, **over or {})
        frame = self.stop["frame"]
        log.info("lockstep %08X: every console stops at frame %d (next game %08X)", self.ls.sid, frame, game)
        self.stop_tick(now)
        return frame

    def stopped(self):
        """Sources in the session that have not reached the stop frame (those never heard from are not waited on)."""
        st, r, e = self.stop, self.ls.relay, self.ls.edge
        heard = {self.ls.recv[h] for h in self.ls.acked if h in self.ls.recv}
        out = []
        for s in range(len(self.ls.srcs)):
            if s in r.dead or (e is not None and e.gone(s)) or (s != self.ls.src and s not in heard) or \
                    (s == self.ls.src and (not self.ls.active or self.ls.feed.leave_gone(self.L.clock()))):
                continue
            run = self.ls.feed.run if s == self.ls.src else self.ls.bundles.runs.get(s, -1)
            if 0 <= run < st["frame"] or (run < 0 and s != self.ls.src and s not in self.ls.bundles.runs):
                out.append(s)
        return out

    def stop_tick(self, now):
        st, e = self.stop, self.ls.edge
        if e is not None:               # who sends no pad any more would keep the others from the stop frame
            for s in e.not_run()[0] + [self.ls.src] * self.ls.feed.leave_gone(now):
                if s < e.nsrc and not e.gone(s) and not e.watching(s):
                    log.info("lockstep %08X: seat %d (%s) sends no more pads: idle to the stop from frame %d",
                             self.ls.sid,
                             s + 1, self.ls._src_name(s), e.drop(s))
        if now - st["sent"] >= LS_START_S:
            st["sent"] = now
            body = struct.pack(">III", self.ls.sid, st["frame"], st["game"])
            for hid in self.ls.recv:
                p = self.L.peers.get(hid)
                if p and p.sess:
                    self.L._send(D_LS_STOP, body, p)
        late = self.stopped()
        if late and now - st["t"] < LS_STOP_S or self.ls.feed is not None and self.ls.feed.leave_held(now):
            return
        if late:
            log.info("lockstep %08X: %s did not reach frame %d in %.0f s; the switch goes on", self.ls.sid,
                     ", ".join(self.ls._src_name(s) for s in late), st["frame"], LS_STOP_S)
        else:
            log.info("lockstep %08X: every console is at frame %d after %.2f s", self.ls.sid, st["frame"],
                     now - st["t"])
        self.ls.end(st.get("why", "the host switches the game"))

    def seat_left(self, src, why, news=("%s left - playing on as an idle pad", "%s left: an idle pad now")):
        """Host: a console left the game; the rest play on with an idle pad in its port, if it plays one."""
        name = self.ls._src_name(src)
        port = self.ls.relay.ports.index(src) if src in self.ls.relay.ports else None
        if port is None:
            log.info("lockstep %08X: %s, watching: %s at frame %d", self.ls.sid, name, why, self.ls.relay.frame_now())
            return
        log.info("lockstep %08X: seat %d (%s): %s at frame %d; %s", self.ls.sid, port + 1, name, why,
                 self.ls.relay.frame_now(), "it plays on as an idle pad" if self.ls._players() else "nobody plays now")
        self.seat_news(name, news)

    def no_show(self, src):
        self.seat_left(src, "no pad for its first run and no sign of its console in %.0f s" % self.ls.relay.no_show,
                       ("%s didn't load - playing on without them", "%s didn't load: playing on"))

    def still_booting(self, before, now):
        for src in sorted(self.ls.relay.spared - before):
            log.info("lockstep %08X: %s has no first run %.0f s in, but its console showed life %.0f s ago: still "
                     "booting, waited for", self.ls.sid, self.ls._src_name(src), now - self.ls.relay.t_start,
                     now - self.ls.relay.alive[src])

    def edge_no_show(self, now):
        """The host in Per player: LsRelay.check_no_show for the consoles whose game has sent no run."""
        e, r = self.ls.edge, self.ls.relay
        gone, seats = e.not_run()
        self.ls.per_player.ran = not gone
        spared = set(r.spared)
        for s in r.check_no_show(self.ls.src, gone, seats):
            e.drop(s)
            self.no_show(s)
        self.still_booting(spared, now)

    def seat_news(self, name, news):
        if self.ls._players():
            self.L.rooms.game_news(news[0] % name, news[1] % name)
            return
        what = news[0].partition(" - ")[0] % name
        self.over_news = what + " - the game is over"
        self.L.rooms.game_news(what + " - nobody is playing", what + ": nobody plays")

    def empty_check(self, now):
        """Host: a game nobody plays any more ends for every console, after the time a watcher has to take a port."""
        r = self.ls.relay
        if self.stop is not None or r.replay is not None or self.ls._players():
            self.empty_t = self.over_news = None
            return
        self.empty_t = now if self.empty_t is None else self.empty_t
        ports = r.ports if self.ls.edge is None else self.ls.edge.ports_at()
        # a port unplugged at the start can be given to nobody
        a_console_waits = any(s is not None for s in ports)
        wait = 0.0 if len(r.absent) >= self.ls.seats else LS_EMPTY_S if a_console_waits else LS_HANDOVER_S
        if now - self.empty_t < wait:
            return
        log.info("lockstep %08X: nobody has played for %.0f s: the game is over for everyone", self.ls.sid,
                 now - self.empty_t)
        news = self.over_news if self.over_news and len(self.over_news) <= NEWS_MAX else \
            "Nobody is playing - the game is over"
        self.stop_all(LOBBY_PICK, None, dict(why="nobody plays any more", news=news))

    def cut_home(self, now, what):
        """A seat or a watcher the host has given up on, while we still hear it: its game is no longer the others'. Our
        Saturn goes back to the room, and its player is told why."""
        log.info("lockstep %08X: %s: our Saturn leaves the game", self.ls.sid, what)
        self.L.news.tell("Your link to the other players broke: you are back in the room",
                           "Your link broke: back in the room")
        self.stop = dict(frame=None, game=LOBBY_PICK, t=now, own=True)
        self.ls.end("the host gave us up")

    def host_quiet_end(self, now):
        f = self.ls.feed
        log.info("lockstep %08X: our Saturn silent %.1f s at run %d (reset?); the game ends for every seat",
                 self.ls.sid, now - f.last_rx, f.run)      # the host's console is gone: the seats go back to the room
        self.stop = dict(frame=None, game=LOBBY_PICK, t=now, done=None, sent=0.0, gone=f.leave_hook)
        self.ls.end("our Saturn went quiet", over=False)   # gone: it pressed A+B+C+Start, so no RESET (leave_for)
        self._quiet_away()

    def seat_quiet_end(self, now):
        f = self.ls.feed
        log.info("lockstep %08X: our Saturn silent %.1f s at run %d (reset?); we leave the game", self.ls.sid,
                 now - f.last_rx, f.run)
        if f.leave_hook:                # it pressed A+B+C+Start: watched as a console that has gone (leave_for)
            self.stop = dict(self.stop or dict(frame=None, game=LOBBY_PICK, t=now, own=True), gone=True)
        self.ls.end("our Saturn went quiet", over=False)
        self._quiet_away()

    def _quiet_away(self):
        self.L.set_local(where=W_AWAY, partner=NO_HID)
        if self.leaver is None:         # a leaver's line: a hang-up resets a waiting hook, so the Server ends it by
            self.L.line.drop("our Saturn was reset: its line is free for its next call")    # itself, its hold over


