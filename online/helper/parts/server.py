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
    """The helper's one loop: waits for the call of our Saturn, the other helpers, the page and the test rig, and gives
    each its turn."""

    def __init__(self, helper: Helper, host, port, clock=None, web=None):
        self.helper, self.links = helper, helper.links
        self.clock = clock or (self.links.clock if self.links else time.monotonic)
        self.sel = selectors.DefaultSelector()
        self.loop = LoopWatch()
        self.saturn = SaturnCall(helper, host, port, self.sel, self.clock)
        if self.links:
            self.sel.register(self.links.udp, selectors.EVENT_READ)
            self.sel.register(self.links.wake_r, selectors.EVENT_READ)
        self.status_file, self.status = None, None     # STATUS_FILE's path (main), what it says
        self.stopping = False           # stop_soon: serve_forever returns after this step
        self.keep_running = False       # main: a tick that raises is logged, not the end of the process
        self.tick_errors = {}           # part -> (logged again from, failures since the last log)
        self.debug: DebugRemote = None               # --debug-remote: a DebugRemote
        self.live: LiveStatus = None                # main: a LiveStatus when LIVE_STATUS is on and this player is not a rig's
        self.web: Web = None
        if web is not None and self.links:      # (host, port, udp host)
            self.web = Web(Companion(helper), self.sel, web[0], web[1], self.clock, web[2])

    def step(self, timeout=None):
        self._write_status()            # before a select that may wait long: the first step says idle
        for due in (self.links.next_due() if self.links else None, self.helper.next_due(),
                    self.web.next_due() if self.web else None, self.saturn.next_due(),
                    self.debug.next_due() if self.debug else None):
            if due is not None and (timeout is None or due < timeout):
                timeout = due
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
        sock = key.fileobj
        if self.links and sock is not self.links.udp and not self.saturn.in_game(sock):
            self.links.chores_t = 0.0       # the page, ctl, a call or our Saturn's menu: answered in this pass
        if key.data and key.data[0] == "web":
            self.web.on_event(key, mask)
        elif key.data and key.data[0] == "ctl":
            self.debug.on_event(key)
        elif not self.saturn.on_event(key) and self.links and sock in (self.links.udp, self.links.wake_r):
            self.links.on_readable(sock)

    def _line_chores(self):
        self.saturn.chores()
        self.helper.set_presence(self.saturn.present())
        self._write_status()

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

    def _write_status(self):
        """STATUS_FILE says idle, in call or in game when that changes: a service that updates the helper restarts it
        only while it says idle."""
        L, c = self.links, self.saturn.conn
        if (L and ((L.ls and L.ls.sid is not None) or L.relay.patch is not None)) or (
                c and c["mode"] in ("relay", "lockstep")):
            s = "in game"
        else:
            s = "in call" if c or self.saturn.lingering else "idle"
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
        self.saturn.close()
        if self.live:
            self.live.close()
        if self.debug:
            self.debug.close()
        if self.web:
            self.web.close()
        if self.links:
            self.links.shutdown()
            self.links.close()
        if self.live:
            self.live.close(wait=True)


