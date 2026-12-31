class SaturnCall:
    """The call of our own Saturn, one at a time: a new connection is the same Saturn and replaces the old one. Its bytes go
    where its mode says: to the Helper ("control": the menu's requests), or to the game or test it is in ("relay": a classic
    game, "lockstep", "linktest"). It keeps the call over a disc's loading, holds bytes back for a slow line and hangs up."""

    def __init__(self, helper, host, port, sel, clock):
        self.helper, self.links = helper, helper.links  # type: Helper, Links
        self.line, self.sel, self.clock = helper.line, sel, clock
        self.lsock = socket.socket()
        self.lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.lsock.bind((host, port))
        self.lsock.listen(4)
        self.lsock.setblocking(False)
        self.sel.register(self.lsock, selectors.EVENT_READ)
        self.addr = self.lsock.getsockname()
        self.conn = None  # type: dict
        self.lingering = {}             # socket -> when it closes anyway
        self.ncall = 0
        self.keep_line_bytes = False    # --debug-keep-line-bytes: log our Saturn's bytes during a keep-line wait
        self.before_reply = None        # --debug-remote: the test rig's presses go out with a reply
        self.line.drain = self._drain_saturn
        self.line.deliver = self._to_saturn
        self.line.hangup = self._hangup
        self.line.drop = self._drop_line
        if self.links and self.links.ls:
            self.links.ls.deliver = self._ls_to_saturn
        helper.lt.deliver = self._lt_to_saturn
        helper.lt.close_call = self._lt_close

    # -- for the Server's loop --

    def next_due(self):
        """Seconds until the call needs a look (chores), or None."""
        c, now, due = self.conn, self.clock(), []
        if c and c["hold"] is not None:
            due.append(c["hold_until"] - now)
        if c and c["mode"] == "control" and c["call"].get("loading"):
            due.append(self._keep_line_due(c) if self.line.keep_s else c["last_rx"] + LOADING_DROP_S - now)
        if c and c.get("keep_return") and "keep_t" in c:
            due.append(c["keep_t"] + self.line.keep_s - now)
        if self._after_game(c):
            due.append(self.quiet_from(c) + LS_QUIET_S - now)
        if self.lingering:
            due.append(min(self.lingering.values()) - now)
        due.append(self._relay_due(c))
        due.append(c["kb"].due(now) if self.keep_line_bytes and c and c.get("kb") else None)
        due = [max(0.0, t) for t in due if t is not None]
        return min(due) if due else None

    def in_game(self, sock):
        """sock is our Saturn's, and its bytes are a lockstep game's."""
        return bool(self.conn and sock is self.conn["sock"] and self.conn["mode"] == "lockstep")

    def on_event(self, key):
        """An event of the loop's; whether it was one of our sockets."""
        if key.data and key.data[0] == "linger":
            self._linger_read(key.fileobj)
        elif key.fileobj is self.lsock:
            self._accept()
        elif self.conn and key.fileobj is self.conn["sock"]:
            self._read()
        else:
            return False
        return True

    def present(self):
        c = self.conn
        return bool(c and c["call"].get("hello") and (c["mode"] in ("relay", "lockstep", "linktest") or
                                                      self.clock() - c["last_frame"] < PRESENT_S))

    def chores(self):
        for sock in [k for k, t in self.lingering.items() if self.clock() >= t]:
            self._linger_end(sock)
        c = self.conn
        if self._relay_due(c) is not None:
            self._relay_flush(c)
        c = self.conn
        if c and c["hold"] is not None and self.clock() >= c["hold_until"]:
            self._release(c)
        c = self.conn
        if self.keep_line_bytes and c and c.get("kb") and c["kb"].due(self.clock()) == 0.0:
            c["kb"].flush()
        c = self.conn
        if c and c.get("keep_return") and "keep_t" in c:
            self._keep_return_check(c)
        c = self.conn
        if c and c["mode"] == "control" and c["call"].get("loading") and self.line.keep_s:
            self._keep_line(c)
        elif c and c["mode"] == "control" and c["call"].get("loading") and self.clock() - c["last_rx"] >= LOADING_DROP_S:
            self._close("our Saturn is booting the disc: its line is free for the disc's call")
        c = self.conn
        if self._after_game(c) and self.drop_due(c, self.clock()):
            self._drop_line("our Saturn, still in a game that ended, was reset: its line is free for its next call")

    def close(self):
        self._close("helper stopping")
        for sock in list(self.lingering):
            self._linger_end(sock)
        self.sel.unregister(self.lsock)
        self.lsock.close()

    # -- from our Saturn --

    def _accept(self):
        sock, peer = self.lsock.accept()
        if self.conn:
            self._close("replaced by a new call")
        sock.setblocking(True)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.ncall += 1
        self.line.new_call()
        call, mode, now = self.helper.new_call(), "control", self.clock()
        if self.links and self.links.relay.patch and self.links.relay.patch.active:
            call.update(resumed=True, relay_game=self.links.relay.resume())
            mode = "relay"              # a game's redial; a switchboard's HELLO still re-attaches (held bytes)
        self.conn = {"sock": sock, "dec": Decoder(), "call": call, "n": self.ncall, "mode": mode,
                     "last_rx": now - REATTACH_QUIET_S if mode == "relay" else now, "hold": None,
                     "go": (None, None), "go_until": 0.0, "last_frame": now}
        self.sel.register(sock, selectors.EVENT_READ)
        log.info("call %d open from %s:%d%s", self.ncall, peer[0], peer[1], "; relay mode" if mode == "relay" else "")
        if self.helper.lab:  # lab mode hook (helper/lab_mode.py)
            self.helper.lab.call_accepted()

    def _read(self):
        c = self.conn
        try:
            data = c["sock"].recv(4096)
        except OSError as e:
            self._close(str(e))
            return
        if not data:
            self._close("hung up")
            return
        for line in c.setdefault("igr", IgrDiag()).feed(data):
            log.info("call %d: %s", c["n"], line)
        for line in c.setdefault("dte", DteDiag()).feed(data):
            log.info("call %d: %s", c["n"], line)
            self.line.heard(c["dte"])
        if c["mode"] == "relay":
            self._relay_in(c, data)
        elif c["mode"] == "lockstep":
            self._lockstep_in(c, data)
        elif c["mode"] == "linktest":
            self._linktest_in(c, data)
        else:
            now = self.clock()
            if self.keep_line_bytes and "keep_t" in c:
                self._kb_in(c, data, now)
            if c.get("keep_wait") and not c.get("keep_rx"):
                c["keep_rx"] = True
                log.info("keep-line: bytes from the Saturn again, %.1f s after LOADING (silent %.1f s)",
                         now - c["keep_t"], now - c["last_rx"])
            c["last_rx"] = now
            self._control_in(c, data)
            if self.conn is c and c.get("keep_return") and "keep_t" in c and self.links and self.links.ls:
                self.links.ls.leaving.leaver_in(data)   # no HELLO yet: a console counted as gone may be in its game still

    def _control_in(self, c, data):
        for i in range(len(data)):
            for ftype, seq, body in c["dec"].feed(data[i:i + 1]):
                c["last_frame"] = self.clock()
                reply = self.helper.handle(c["call"], ftype, seq, body)
                if self.before_reply:
                    reply = self.before_reply(c, ftype, seq, reply)
                if self.line.keep_s:
                    self._keep_line_frame(c, ftype)
                if reply and not self._send(c, reply):
                    return
                why = c["call"].pop("close", None)
                if why and c["call"].pop("keep", False) and self.line.keep_s:
                    self._keep_return(c, why)
                    continue
                if why:
                    self._close(why, linger=c["call"].pop("linger", False))
                    return
                if c["call"].pop("go", False):
                    c.update(mode="relay", go=(seq, reply), go_until=self.clock() + GO_RETRY_S, rq=bytearray())
                    log.info("call %d: relay mode", c["n"])
                    self.links.relay.flush_early()
                    if self.conn is c and i + 1 < len(data):
                        self._relay_in(c, data[i + 1:])
                    return
                if c["call"].pop("lt_go", False):
                    c.update(mode="linktest", go=(seq, reply), go_until=self.clock() + GO_RETRY_S, lt_dec=Decoder())
                    log.info("call %d: link test mode", c["n"])
                    if self.conn is c and i + 1 < len(data):
                        self._linktest_in(c, data[i + 1:])
                    return
                if c["call"].pop("ls_go", False):
                    c.update(mode="lockstep", go=(seq, reply), go_until=self.clock() + GO_RETRY_S, ls_dec=Decoder())
                    log.info("call %d: lockstep mode", c["n"])
                    if self.conn is c and i + 1 < len(data):
                        self._lockstep_in(c, data[i + 1:])
                    return

    def _relay_in(self, c, data):
        now = self.clock()
        if now < c["go_until"] and any(t == T_GO and q == c["go"][0] for t, q, _ in Decoder().feed(data)):
            self._send(c, c["go"][1])                   # our GO_ACK was lost; this is not game data
            return
        if c["hold"] is None and now - c["last_rx"] >= REATTACH_QUIET_S:
            c.update(hold=bytearray(), hold_until=now + HOLD_S, hold_dec=Decoder(), quiet=now - c["last_rx"])
        c["last_rx"] = now
        if c["hold"] is None:
            self.links.relay.send(data)
            return
        c["hold"] += data
        if any(t == T_HELLO for t, _, _ in c["hold_dec"].feed(data)):
            held, c["hold"] = bytes(c["hold"]), None
            log.info("call %d: re-attach (HELLO after %.1fs of silence); control mode", c["n"], c["quiet"])
            c.update(mode="control", dec=Decoder())
            self._control_in(c, held)
        elif len(c["hold"]) > HOLD_MAX:
            self._release(c)

    def _release(self, c):
        held, c["hold"] = bytes(c["hold"]), None
        self.links.relay.send(held)

    def _lockstep_in(self, c, data):
        """Game frames for the session; a switchboard's HELLO (reset, disc swap) re-attaches."""
        now = self.clock()
        frames = c["ls_dec"].feed(data)
        if now < c["go_until"] and any(t == T_GO and q == c["go"][0] for t, q, _ in frames):
            self._send(c, c["go"][1])
            return
        c["last_rx"] = now
        if any(t == T_HELLO for t, _, _ in frames):
            log.info("call %d: re-attach (HELLO in the lockstep stream); control mode", c["n"])
            self.links.chores_t = 0.0
            c.update(mode="control", dec=Decoder())
            self._control_in(c, data)
            return
        self.links.ls.from_saturn(data)

    def _linktest_in(self, c, data):
        """The link test disc's packets; its LT_GO again (our GO_ACK was lost) or a switchboard's HELLO."""
        now = self.clock()
        frames = c["lt_dec"].feed(data)
        if now < c["go_until"] and any(t == T_LT_GO and q == c["go"][0] for t, q, _ in frames):
            self._send(c, c["go"][1])
            return
        c["last_rx"] = now
        if any(t == T_HELLO for t, _, _ in frames):
            log.info("call %d: re-attach (HELLO in the link test stream); control mode", c["n"])
            self.helper.lt.end("our Saturn re-attached")
            c.update(mode="control", dec=Decoder())
            self._control_in(c, data)
            return
        self.helper.lt.from_saturn(data)

    def _drain_saturn(self):
        """Read what our Saturn sent that this process has not read yet (it was held up), before calling it quiet."""
        for _ in range(16):
            c = self.conn
            if not c or c["mode"] != "lockstep":
                return
            try:
                ready = select.select([c["sock"]], [], [], 0)[0]
            except (OSError, ValueError):
                return
            if not ready:
                return
            self._read()

    # -- to our Saturn --

    def _send(self, c, data):
        try:
            c["sock"].sendall(data)
            return True
        except OSError as e:
            self._close(str(e))
            return False

    def _to_saturn(self, data):
        c = self.conn
        if not (c and c["mode"] == "relay"):
            return False
        c.setdefault("rq", bytearray()).extend(data)
        return self._relay_flush(c)

    def _relay_flush(self, c):
        """The relay into our Saturn under the lockstep hooks' FIFO rule (LS_FIFO bytes in any LS_FIFO_WIN_S)."""
        q, win, now = c.get("rq"), c.setdefault("rwin", collections.deque()), self.clock()
        while win and win[0][0] <= now - LS_FIFO_WIN_S:
            win.popleft()
        room = LS_FIFO - sum(n for _, n in win)
        if not q or room <= 0:
            return True
        out = bytes(q[:room])
        del q[:room]
        win.append((now, len(out)))
        return self._send(c, out)

    def _relay_due(self, c):
        if not (c and c["mode"] == "relay" and c.get("rq")):
            return None
        win = c.get("rwin")
        return max(0.001, win[0][0] + LS_FIFO_WIN_S - self.clock()) if win else 0.0

    def _ls_to_saturn(self, data):
        c = self.conn
        if c and c["mode"] == "lockstep" and data == ls_reset():
            c["reset_t"] = self.clock()
        if c and "keep_t" in c and c.get("keep_return") and data == ls_reset():     # counted as gone, it was loading
            c["keep_t"] = self.clock()          # it goes back to its menu only now
            return self._send(c, data)
        return bool(c and c["mode"] == "lockstep" and self._send(c, data))

    def _lt_to_saturn(self, data):
        c = self.conn
        return bool(c and c["mode"] == "linktest" and self._send(c, data))

    # -- its end --

    def _close(self, why, linger=False):
        """linger: the Saturn said BYE and hangs up next; its bytes are read and dropped until the far end closes."""
        c, self.conn = self.conn, None
        if c is None:
            return
        sock, dec = c["sock"], c["dec"]
        if "keep_t" in c:
            what = "the return" if c.get("keep_return") else "LOADING"
            last = c["last_rx"] - c["keep_t"]
            n = self._kb_end(c, why) if self.keep_line_bytes else None
            log.info("keep-line: %sthe call ended %.1f s after %s, before a reattach (%s; %s%s)",
                     "return: " if c.get("keep_return") else "", self.clock() - c["keep_t"], what, why,
                     "last byte from the Saturn %.1f s after %s" % (last, what) if last > 0 else
                     "no byte from the Saturn since %s" % what,
                     "" if n is None else "; %d bytes during the wait" % n)
        self.sel.unregister(sock)
        if linger:
            self.sel.register(sock, selectors.EVENT_READ, ("linger",))
            self.lingering[sock] = self.clock() + BYE_LINGER_S
        else:
            sock.close()
        self.helper.call_ended(c["call"])
        if self.helper.lab and not linger:  # lab mode hook (helper/lab_mode.py): the line is down now (L8)
            self.helper.lab.line_down()
        log.info("call %d closed (%s): %s", c["n"], why,
                 " ".join("%s %d" % kv for kv in sorted(dec.stats.items())))

    def _hangup(self):
        if self.conn and self.conn["mode"] == "relay":
            self._close("hung up: the game's partner is gone")

    def _lt_close(self, why, linger=True):
        if self.conn and self.conn["mode"] == "linktest":
            self._close(why, linger=linger)

    def _linger_read(self, sock):
        try:
            data = sock.recv(4096)
        except OSError:
            data = b""
        if not data:
            self._linger_end(sock)

    def _linger_end(self, sock):
        if self.helper.lab:  # lab mode hook (helper/lab_mode.py): after a BYE, the line is down when the far end closes (L8)
            self.helper.lab.line_down()
        self.lingering.pop(sock, None)
        self.sel.unregister(sock)
        sock.close()

    def _after_game(self, c):
        """A lockstep call whose session is over, on a line a reset drops: the game waits on, alive, until reset. Without
        --keep-line that is a hang-up, on which a waiting hook resets its console: not while the combo may be held."""
        if not self.line.keep_s and self.links and self.links.ls and self.links.ls.leaving.leaver_may_hold():
            return False
        return bool(c and c["mode"] == "lockstep" and not (self.links and self.links.ls and self.links.ls.active) and
                    not self.line.survives_reset())

    def _drop_line(self, why):
        """Our Saturn was reset: a modem line (a DreamPi's) is gone with it, so end ours now and the line is free
        for its redial. One that survives a reset is kept. A RESET we just sent holds it until drop_due: step() drops
        it then (the session is over)."""
        c = self.conn
        if not c or self.line.survives_reset():
            return
        if not self.drop_due(c, self.clock()):
            log.info("call %d: the line is dropped once the RESET we sent has had %.1f s", c["n"], LS_QUIET_S)
            return
        if self.line.keep_s:
            self._keep_return(c, why)
            return
        self._close(why)

    @staticmethod
    def quiet_from(c):
        """When our Saturn's silence counts from: its last byte, or a RESET we sent it after that."""
        return max(c["last_rx"], c.get("reset_t", float("-inf")))

    @staticmethod
    def drop_due(c, now):
        """Our Saturn silent LS_QUIET_S, and no RESET sent it within LS_QUIET_S: the DreamPi passes those bytes on
        before it hangs up."""
        return now - SaturnCall.quiet_from(c) >= LS_QUIET_S

    # -- --keep-line: the call stays up while a disc loads, and on the way back to the menu --

    def _keep_line_frame(self, c, ftype):
        now = self.clock()
        if ftype == T_HELLO and "keep_t" in c:
            if self.keep_line_bytes:
                self._kb_end(c, "reattached")
            log.info("keep-line: %sreattached after %.1f s (HELLO)", "return: " if c.get("keep_return") else "",
                     now - c.pop("keep_t"))
            c["call"]["loading"] = False
            for k in ("keep_wait", "keep_rx", "keep_return"):
                c.pop(k, None)
        elif c["call"].get("loading") and "keep_t" not in c:
            c["keep_t"] = now
            log.info("keep-line: LOADING; the call is kept up to %.0f s for the disc to reattach", self.line.keep_s)

    def _keep_line(self, c):
        """--keep-line: a quiet LOADING call stays up until the disc's HELLO, or line.keep_s after LOADING."""
        now = self.clock()
        t = c.setdefault("keep_t", now)
        if not c.get("keep_wait") and now - c["last_rx"] >= LOADING_DROP_S:
            c["keep_wait"] = True
            log.info("keep-line: waiting for reattach (LOADING %.1f s ago; last byte from the Saturn %.1f s after it)",
                     now - t, c["last_rx"] - t)
        if now - t >= self.line.keep_s:
            log.info("keep-line: no reattach after %.1f s: hanging up (last byte from the Saturn %.1f s after LOADING)",
                     now - t, c["last_rx"] - t)
            if self.keep_line_bytes:
                self._kb_end(c, "no reattach")
            del c["keep_t"]
            self._close("keep-line: no reattach")

    def _keep_line_due(self, c):
        now, t = self.clock(), c.get("keep_t", self.clock())
        due = t + self.line.keep_s
        if not c.get("keep_wait"):
            due = min(due, c["last_rx"] + LOADING_DROP_S)
        return max(0.0, due - now)

    def _keep_return(self, c, why):
        """--keep-line: our Saturn goes back to its menu (BYE_KEEP, or a reset): its call ends for the helper as on a
        hang-up, but the line stays up line.keep_s for the menu's HELLO on it."""
        log.info("keep-line: return (%s); the call is kept up to %.0f s for the menu to reattach", why, self.line.keep_s)
        if self.keep_line_bytes and "keep_t" in c:
            self._kb_end(c, "another return")
        self.helper.call_ended(c["call"])
        now = self.clock()
        c.update(call=dict(self.helper.new_call(), kept_line=True), mode="control", dec=Decoder(), hold=None,
                 last_rx=now, keep_t=now, keep_return=True)

    def _keep_return_check(self, c):
        now = self.clock()
        if now - c["keep_t"] >= self.line.keep_s:
            log.info("keep-line: return: no reattach after %.1f s: hanging up (last byte from the Saturn %.1f s after "
                     "the return)", now - c["keep_t"], c["last_rx"] - c["keep_t"])
            if self.keep_line_bytes:
                self._kb_end(c, "no reattach")
            del c["keep_t"]
            self._close("keep-line: no reattach after the return")

    def _kb_in(self, c, data, now):
        if c.get("kb") is None:
            c["kb"] = KeepBytes(c["keep_t"], c.get("keep_return"), now)
        c["kb"].add(data, now)

    def _kb_end(self, c, how):
        """The keep-line wait is over: its summary. Returns the bytes counted."""
        kb = c.pop("kb", None)
        if kb is None:
            log.info("keep-line bytes: %swait over (%s): no bytes from the Saturn",
                     "return: " if c.get("keep_return") else "", how)
            return 0
        kb.end(how)
        return kb.n


