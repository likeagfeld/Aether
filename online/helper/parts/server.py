class LoopWatch:
    """How late the helper's own loop runs in a game: a wait that ends past its timeout (the computer did not run us),
    or a turn's own work that takes long. It only reads the clock; one line per LOOP_LATE_LOG_S, none when clean."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.woke, self.since = clock, None, None
        self.n, self.most = [0, 0], 0.0         # late waits and long turns since the last line; the longest

    def wait(self, select, timeout, sid):
        """select(timeout)'s answer, timed. sid: the game our Saturn plays, or None (nothing is counted)."""
        t = self.clock()
        work = t - self.woke if self.woke is not None else 0.0
        got = select(timeout)
        self.woke = self.clock()
        if sid is not None:
            over = self.woke - t - max(timeout, 0.0) if timeout is not None else 0.0
            for i, x in ((0, over), (1, work)):
                if x > LOOP_LATE_S:
                    self.n[i] += 1
                    self.most = max(self.most, x)
                    self.since = t if self.since is None else self.since
        if self.since is not None and (sid is None or self.woke - self.since >= LOOP_LATE_LOG_S):
            log.info("%sthis helper ran late, %d time(s) in %.0f s, at most %.0f ms (late waits: %d, long turns: %d)",
                     "" if sid is None else "lockstep %08X: " % sid, sum(self.n), max(self.woke - self.since, 1.0),
                     self.most * 1000, self.n[0], self.n[1])
            self.n, self.most, self.since = [0, 0], 0.0, None
        return got


class Server:
    """One local call at a time; a new connection is the same Saturn and replaces the old one."""

    def __init__(self, helper, host, port, clock=None, web=None):
        self.helper = helper
        self.sel = selectors.DefaultSelector()
        self.loop = LoopWatch()
        self.lsock = socket.socket()
        self.lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.lsock.bind((host, port))
        self.lsock.listen(4)
        self.lsock.setblocking(False)
        self.sel.register(self.lsock, selectors.EVENT_READ)
        self.links = helper.links
        if self.links is not None:
            self.links.drain_saturn = self._drain_saturn
        self.clock = clock or (self.links.clock if self.links else time.monotonic)
        if self.links:
            self.sel.register(self.links.udp, selectors.EVENT_READ)
            self.sel.register(self.links.wake_r, selectors.EVENT_READ)
            self.links.deliver = self._to_saturn
            self.links.hangup = self._hangup
            self.links.drop_line = self._drop_line
            if self.links.ls:
                self.links.ls.deliver = self._ls_to_saturn
        helper.lt.deliver = self._lt_to_saturn
        helper.lt.close_call = self._lt_close
        self.addr = self.lsock.getsockname()
        self.conn = None
        self.lingering = {}             # socket -> when it closes anyway
        self.ncall = 0
        self.status_file, self.status = None, None     # STATUS_FILE's path (main), what it says
        self.stopping = False           # stop_soon: serve_forever returns after this step
        self.keep_running = False       # main: a tick that raises is logged, not the end of the process
        self.tick_errors = {}           # part -> (logged again from, failures since the last log)
        self._keep_line_s = 0.0         # --keep-line: after LOADING or a return keep the call this long (0: off)
        self.keep_line_bytes = False    # --debug-keep-line-bytes: log our Saturn's bytes during a keep-line wait
        self.debug = None               # --debug-remote: a DebugRemote
        self.live = None                # main: a LiveStatus when LIVE_STATUS is on and this player is not a rig's
        self.web = None
        if web is not None and self.links:      # (host, port, udp host)
            self.web = Web(Companion(helper), self.sel, web[0], web[1], self.clock, web[2])

    @property
    def keep_line_s(self):
        return self._keep_line_s

    @keep_line_s.setter
    def keep_line_s(self, secs):
        self._keep_line_s = secs
        self.helper.keep_line = bool(secs)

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

    def _accept(self):
        sock, peer = self.lsock.accept()
        if self.conn:
            self._close("replaced by a new call")
        sock.setblocking(True)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.ncall += 1
        if self.links:
            self.links.dte_bps = self.links.line_ms = 0
        call, mode, now = self.helper.new_call(), "control", self.clock()
        if self.links and self.links.patch and self.links.patch.active:
            call.update(resumed=True, relay_game=self.links.resume_patch())
            mode = "relay"              # a game's redial; a switchboard's HELLO still re-attaches (held bytes)
        self.conn = {"sock": sock, "dec": Decoder(), "call": call, "n": self.ncall, "mode": mode,
                     "last_rx": now - REATTACH_QUIET_S if mode == "relay" else now, "hold": None,
                     "go": (None, None), "go_until": 0.0, "last_frame": now}
        self.sel.register(sock, selectors.EVENT_READ)
        log.info("call %d open from %s:%d%s", self.ncall, peer[0], peer[1], "; relay mode" if mode == "relay" else "")
        if self.helper.lab:  # lab mode hook (helper/lab_mode.py)
            self.helper.lab.call_accepted()

    def _hangup(self):
        if self.conn and self.conn["mode"] == "relay":
            self._close("hung up: the game's partner is gone")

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
            log.info("keep-line: LOADING; the call is kept up to %.0f s for the disc to reattach", self.keep_line_s)

    def _keep_line(self, c):
        """--keep-line: a quiet LOADING call stays up until the disc's HELLO, or keep_line_s after LOADING."""
        now = self.clock()
        t = c.setdefault("keep_t", now)
        if not c.get("keep_wait") and now - c["last_rx"] >= LOADING_DROP_S:
            c["keep_wait"] = True
            log.info("keep-line: waiting for reattach (LOADING %.1f s ago; last byte from the Saturn %.1f s after it)",
                     now - t, c["last_rx"] - t)
        if now - t >= self.keep_line_s:
            log.info("keep-line: no reattach after %.1f s: hanging up (last byte from the Saturn %.1f s after LOADING)",
                     now - t, c["last_rx"] - t)
            if self.keep_line_bytes:
                self._kb_end(c, "no reattach")
            del c["keep_t"]
            self._close("keep-line: no reattach")

    def _keep_return(self, c, why):
        """--keep-line: our Saturn goes back to its menu (BYE_KEEP, or a reset): its call ends for the helper as on a
        hang-up, but the line stays up keep_line_s for the menu's HELLO on it."""
        log.info("keep-line: return (%s); the call is kept up to %.0f s for the menu to reattach", why, self.keep_line_s)
        if self.keep_line_bytes and "keep_t" in c:
            self._kb_end(c, "another return")
        self.helper.call_ended(c["call"])
        now = self.clock()
        c.update(call=dict(self.helper.new_call(), kept_line=True), mode="control", dec=Decoder(), hold=None,
                 last_rx=now, keep_t=now, keep_return=True)

    def _keep_return_check(self, c):
        now = self.clock()
        if now - c["keep_t"] >= self.keep_line_s:
            log.info("keep-line: return: no reattach after %.1f s: hanging up (last byte from the Saturn %.1f s after "
                     "the return)", now - c["keep_t"], c["last_rx"] - c["keep_t"])
            if self.keep_line_bytes:
                self._kb_end(c, "no reattach")
            del c["keep_t"]
            self._close("keep-line: no reattach after the return")

    def _kb_in(self, c, data, now):
        """--debug-keep-line-bytes: our Saturn's bytes during a keep-line wait; a line per KEEP_BYTES_WIN_S."""
        kb = c.get("kb")
        if kb is None:
            kb = c["kb"] = dict(t0=c["keep_t"], pre="return: " if c.get("keep_return") else "", n=0, first=now,
                                last=now, tail=b"", a5=False, shown=0, line=None)
        kb["n"] += len(data)
        kb["last"] = now
        if not kb["a5"]:
            kb["a5"] = b"\xA5\xA5" in kb["tail"] + data
            kb["tail"] = data[-1:]
        if kb["line"] and now - kb["line"][0] >= KEEP_BYTES_WIN_S:
            self._kb_flush(kb)
        if kb["line"] is None:
            kb["line"] = [now, 0, bytearray()]
        line = kb["line"]
        line[1] += len(data)
        take = data[:max(0, min(KEEP_BYTES_LINE - len(line[2]), KEEP_BYTES_MAX - kb["shown"]))]
        line[2] += take
        kb["shown"] += len(take)

    @staticmethod
    def _kb_flush(kb):
        line, kb["line"] = kb["line"], None
        if line and line[2]:
            more = line[1] - len(line[2])
            log.info("keep-line bytes: %s+%.2f s: %d bytes: %s%s", kb["pre"], line[0] - kb["t0"], line[1],
                     " ".join("%02X" % b for b in line[2]), " ... (+%d)" % more if more else "")
            if kb["shown"] >= KEEP_BYTES_MAX:
                log.info("keep-line bytes: %s%d bytes shown: the rest of this wait is counted, not shown", kb["pre"],
                         kb["shown"])

    def _kb_end(self, c, how):
        """The keep-line wait is over: its summary. Returns the bytes counted."""
        kb = c.pop("kb", None)
        if kb is None:
            log.info("keep-line bytes: %swait over (%s): no bytes from the Saturn",
                     "return: " if c.get("keep_return") else "", how)
            return 0
        self._kb_flush(kb)
        log.info("keep-line bytes: %swait over (%s): %d bytes, first +%.2f s, last +%.2f s, %s%s", kb["pre"], how,
                 kb["n"], kb["first"] - kb["t0"], kb["last"] - kb["t0"],
                 "an A5 A5 run seen" if kb["a5"] else "no A5 A5 run",
                 "; ... %d more bytes not shown" % (kb["n"] - kb["shown"]) if kb["n"] > kb["shown"] else "")
        return kb["n"]

    def _keep_line_due(self, c):
        now, t = self.clock(), c.get("keep_t", self.clock())
        due = t + self.keep_line_s
        if not c.get("keep_wait"):
            due = min(due, c["last_rx"] + LOADING_DROP_S)
        return max(0.0, due - now)

    def _after_game(self, c):
        """A lockstep call whose session is over, on a line a reset drops: the game waits on, alive, until reset. Without
        --keep-line that is a hang-up, on which a waiting hook resets its console: not while the combo may be held."""
        launcher = self.helper.launcher
        if not self.keep_line_s and self.links and self.links.ls and self.links.ls.leaver_may_hold():
            return False
        return bool(c and c["mode"] == "lockstep" and not (self.links and self.links.ls and self.links.ls.active) and
                    not (launcher and launcher.available()))

    def _drop_line(self, why):
        """Our Saturn was reset: a modem line (a DreamPi's) is gone with it, so end ours now and the line is free
        for its redial. A MiSTer's daemon keeps the call across a reset (the launcher marks one). A RESET we just
        sent holds it until drop_due: step() drops it then (the session is over)."""
        launcher, c = self.helper.launcher, self.conn
        if not c or (launcher and launcher.available()):
            return
        if not self.drop_due(c, self.clock()):
            log.info("call %d: the line is dropped once the RESET we sent has had %.1f s", c["n"], LS_QUIET_S)
            return
        if getattr(self, "keep_line_s", 0):
            self._keep_return(c, why)
            return
        self._close(why)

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

    @staticmethod
    def quiet_from(c):
        """When our Saturn's silence counts from: its last byte, or a RESET we sent it after that."""
        return max(c["last_rx"], c.get("reset_t", float("-inf")))

    @staticmethod
    def drop_due(c, now):
        """Our Saturn silent LS_QUIET_S, and no RESET sent it within LS_QUIET_S: the DreamPi passes those bytes on
        before it hangs up."""
        return now - Server.quiet_from(c) >= LS_QUIET_S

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

    def _lt_close(self, why, linger=True):
        if self.conn and self.conn["mode"] == "linktest":
            self._close(why, linger=linger)

    def _linger_end(self, sock):
        if self.helper.lab:  # lab mode hook (helper/lab_mode.py): after a BYE, the line is down when the far end closes (L8)
            self.helper.lab.line_down()
        self.lingering.pop(sock, None)
        self.sel.unregister(sock)
        sock.close()

    def _linger_read(self, sock):
        try:
            data = sock.recv(4096)
        except OSError:
            data = b""
        if not data:
            self._linger_end(sock)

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
            if self.links:
                self.links.dte_bps = c["dte"].bps
                self.links.modem = c["dte"].modem or self.links.modem
                self.links.line_ms = c["dte"].rtt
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
                self.links.ls.leaver_in(data)   # no HELLO yet: a console counted as gone may be in its game still

    def _control_in(self, c, data):
        for i in range(len(data)):
            for ftype, seq, body in c["dec"].feed(data[i:i + 1]):
                c["last_frame"] = self.clock()
                reply = self.helper.handle(c["call"], ftype, seq, body)
                if self.debug:
                    reply = self.debug.wrap(c, ftype, seq, reply)
                if self.keep_line_s:
                    self._keep_line_frame(c, ftype)
                if reply and not self._send(c, reply):
                    return
                why = c["call"].pop("close", None)
                if why and c["call"].pop("keep", False) and self.keep_line_s:
                    self._keep_return(c, why)
                    continue
                if why:
                    self._close(why, linger=c["call"].pop("linger", False))
                    return
                if c["call"].pop("go", False):
                    c.update(mode="relay", go=(seq, reply), go_until=self.clock() + GO_RETRY_S, rq=bytearray())
                    log.info("call %d: relay mode", c["n"])
                    self.links.flush_early()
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
            self.links.relay_out(data)
            return
        c["hold"] += data
        if any(t == T_HELLO for t, _, _ in c["hold_dec"].feed(data)):
            held, c["hold"] = bytes(c["hold"]), None
            log.info("call %d: re-attach (HELLO after %.1fs of silence); control mode", c["n"], c["quiet"])
            c.update(mode="control", dec=Decoder())
            self._control_in(c, held)
        elif len(c["hold"]) > HOLD_MAX:
            self._release(c)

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

    def _release(self, c):
        held, c["hold"] = bytes(c["hold"]), None
        self.links.relay_out(held)

    def step(self, timeout=None):
        self._write_status(self.conn)       # before a select that may wait long: the first step says idle
        for due in (self.links.next_due() if self.links else None, self.helper.next_due(),
                    self.web.next_due() if self.web else None):
            if due is not None and (timeout is None or due < timeout):
                timeout = due
        c = self.conn
        if c and c["hold"] is not None:
            due = max(0.0, c["hold_until"] - self.clock())
            timeout = due if timeout is None else min(timeout, due)
        if c and c["mode"] == "control" and c["call"].get("loading"):
            due = self._keep_line_due(c) if self.keep_line_s else max(0.0, c["last_rx"] + LOADING_DROP_S - self.clock())
            timeout = due if timeout is None else min(timeout, due)
        if c and c.get("keep_return") and "keep_t" in c:
            due = max(0.0, c["keep_t"] + self.keep_line_s - self.clock())
            timeout = due if timeout is None else min(timeout, due)
        if self._after_game(c):
            due = max(0.0, self.quiet_from(c) + LS_QUIET_S - self.clock())
            timeout = due if timeout is None else min(timeout, due)
        if self.lingering:
            due = max(0.0, min(self.lingering.values()) - self.clock())
            timeout = due if timeout is None else min(timeout, due)
        due = self._relay_due(c)
        if due is not None:
            timeout = due if timeout is None else min(timeout, due)
        due = self.debug.next_due() if self.debug else None
        if due is not None:
            timeout = due if timeout is None else min(timeout, due)
        if self.keep_line_bytes and c and c.get("kb") and c["kb"]["line"]:
            due = max(0.0, c["kb"]["line"][0] + KEEP_BYTES_WIN_S - self.clock())
            timeout = due if timeout is None else min(timeout, due)
        ls = self.links.ls if self.links else None
        for key, mask in self.loop.wait(self.sel.select, timeout, ls.sid if ls is not None and ls.active else None):
            self._tick("handler", self._handle, key, mask)
        self._tick("line upkeep", self._line_chores)
        if self.links:
            self._tick("links tick", self.links.tick)
        self._tick("helper tick", self.helper.tick)
        if self.web:
            self._tick("web tick", self.web.tick)
        if self.live:
            self._tick("live status", self.live.tick, self.links)
        if self.debug:
            self.debug.pump()

    def _handle(self, key, mask):
        if self.links and key.fileobj is not self.links.udp and not (
                self.conn and key.fileobj is self.conn["sock"] and self.conn["mode"] == "lockstep"):
            self.links.chores_t = 0.0       # the page, ctl, a call or our Saturn's menu: answered in this pass
        if key.data and key.data[0] == "linger":
            self._linger_read(key.fileobj)
        elif key.data and key.data[0] == "web":
            self.web.on_event(key, mask)
        elif key.data and key.data[0] == "ctl":
            self.debug.on_event(key)
        elif key.fileobj is self.lsock:
            self._accept()
        elif self.conn and key.fileobj is self.conn["sock"]:
            self._read()
        elif self.links and key.fileobj in (self.links.udp, self.links.wake_r):
            self.links.on_readable(key.fileobj)

    def _line_chores(self):
        for sock in [k for k, t in self.lingering.items() if self.clock() >= t]:
            self._linger_end(sock)
        c = self.conn
        if self._relay_due(c) is not None:
            self._relay_flush(c)
        c = self.conn
        if c and c["hold"] is not None and self.clock() >= c["hold_until"]:
            self._release(c)
        c = self.conn
        if self.keep_line_bytes and c and c.get("kb") and c["kb"]["line"] and \
                self.clock() - c["kb"]["line"][0] >= KEEP_BYTES_WIN_S:
            self._kb_flush(c["kb"])
        c = self.conn
        if c and c.get("keep_return") and "keep_t" in c:
            self._keep_return_check(c)
        c = self.conn
        if c and c["mode"] == "control" and c["call"].get("loading") and self.keep_line_s:
            self._keep_line(c)
        elif c and c["mode"] == "control" and c["call"].get("loading") and self.clock() - c["last_rx"] >= LOADING_DROP_S:
            self._close("our Saturn is booting the disc: its line is free for the disc's call")
        c = self.conn
        if self._after_game(c) and self.drop_due(c, self.clock()):
            self._drop_line("our Saturn, still in a game that ended, was reset: its line is free for its next call")
        c = self.conn
        self.helper.set_presence(bool(c and c["call"].get("hello") and
                                      (c["mode"] in ("relay", "lockstep", "linktest") or
                                       self.clock() - c["last_frame"] < PRESENT_S)))
        self._write_status(c)

    def _tick(self, name, fn, *args):
        """One part's tick or handler. Only the running helper (main sets keep_running) outlives one that raises."""
        try:
            fn(*args)
        except Exception:
            if not self.keep_running:
                raise
            until, more = self.tick_errors.get(name, (0.0, 0))
            if self.clock() < until:
                self.tick_errors[name] = (until, more + 1)
                return
            self.tick_errors[name] = (self.clock() + TICK_ERROR_LOG_S, 0)
            log.exception("the %s failed%s; the helper runs on", name, " (and %d more times)" % more if more else "")

    def _write_status(self, c):
        """STATUS_FILE says idle, in call or in game when that changes: a service that updates the helper restarts it
        only while it says idle."""
        L = self.links
        if (L and ((L.ls and L.ls.sid is not None) or L.patch is not None)) or (
                c and c["mode"] in ("relay", "lockstep")):
            s = "in game"
        else:
            s = "in call" if c or self.lingering else "idle"
        if not self.status_file or s == self.status:
            return
        tmp = self.status_file + ".tmp"
        try:
            with open(tmp, "w") as f:
                json.dump({"state": s, "version": VERSION, "pid": os.getpid(), "t": time.time()}, f)
            os.replace(tmp, self.status_file)
            self.status = s
        except OSError as e:
            log.warning("status file %s: %s", self.status_file, e)

    def serve_forever(self):
        while not self.stopping:
            self.step()
        log.info("SIGTERM: stopping")

    def stop_soon(self, *_):
        """SIGTERM: a flag and a wake-up, not a SystemExit, which Python drops in a weakref callback or a __del__. A step
        blocked in a send would sit through the flag, so main's SIGALRM breaks into one still going STOP_STUCK_S later."""
        self.stopping = True
        try:
            self.links.wake_w.send(b"x")
        except OSError:                 # full: the select has bytes to wake on
            pass
        if hasattr(signal, "setitimer"):
            signal.setitimer(signal.ITIMER_REAL, STOP_STUCK_S, STOP_STUCK_S)

    def close(self):
        self._close("helper stopping")
        if self.live:
            self.live.close()
        if self.debug:
            self.debug.close()
        for sock in list(self.lingering):
            self._linger_end(sock)
        if self.web:
            self.web.close()
        self.sel.unregister(self.lsock)
        self.lsock.close()
        if self.links:
            self.links.shutdown()
            self.links.close()
        if self.live:
            self.live.close(wait=True)


