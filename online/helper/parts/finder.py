class Finder:
    """Reaching another player's helper when our Saturn asks for it (FIND), and the threads that ask the matchmaker and
    the STUN server: blocking calls live there, never in the loop; they answer through events."""

    def __init__(self, links, matchmaker, stun):
        self.L = links  # type: Links
        self.find = None  # type: Find  # while one runs
        self.gen = 0                    # counts them
        self.events = queue.Queue()     # what the threads say
        self.stun_wait = {}             # request id -> (where its answer goes, the event that wakes its thread)
        self.matchmaker = matchmaker    # an object, or a callable returning one (lazy import)
        self.stun_host = stun

    def start(self, room, role, addr=None):
        """False when every peer slot is taken."""
        self.cancel(quiet=True)
        if self.L.full():
            log.info("FIND refused: %d peers already", MAX_PEERS)
            return False
        room = room or self.L.room
        if self.L.lobby.on and role != ROLE_DIRECT:
            self.L.lobby.relook("FIND from the Saturn")
            return True
        self.L.flags = (self.L.flags & ~F_RESULTS) | F_FINDING
        self.gen += 1
        self.find = Find(room, role, self.gen)
        if role == ROLE_DIRECT:
            log.info("FIND direct %s:%d", addr[0], addr[1])
            self.L.contact.add_candidate(addr)
            return True
        log.info("FIND room %s role %s", room, ("wait", "join", "auto")[role])
        f = self.find
        f.thread = threading.Thread(target=self._run, args=(f,), daemon=True)
        f.thread.start()
        return True

    def cancel(self, quiet=False):
        if self.find:
            self.find.stop.set()
            log.info("FIND cancelled%s", " (a new one replaces it)" if quiet else "")
        self.find = None
        self.L.contact.cands = []
        self.L.flags &= ~F_FINDING

    def post(self, *ev):
        self.events.put(ev)
        try:
            self.L.wake_w.send(b"x")
        except OSError:
            pass

    def service(self):
        if callable(self.matchmaker) and not hasattr(self.matchmaker, "match"):
            self.matchmaker = self.matchmaker()
        return self.matchmaker

    def stun(self, f):
        try:
            host = socket.gethostbyname(self.stun_host[0])
        except OSError as e:
            log.warning("STUN %s: %s", self.stun_host[0], e)
            return None
        for _ in range(3):
            holder, ev = {}, threading.Event()
            self.post("stun", (host, self.stun_host[1]), holder, ev)
            if ev.wait(1.5) and holder.get("addr"):
                return holder["addr"]
            if f.stop.is_set():
                return None
        log.warning("STUN %s:%d: no answer", host, self.stun_host[1])
        return None

    def _run(self, f):
        result, registered, ext, mm = F_FIND_NONE, False, None, None
        try:
            mm = self.service()
            ext = self.stun(f)
            if not ext:
                result = F_FIND_ERROR
                return
            log.info("STUN: link port %d is %s:%d outside", self.L.port, ext[0], ext[1])
            self.post("ext", ext)
            deadline = time.monotonic() + FIND_S
            mode = "wait" if f.role == ROLE_WAIT else "join"
            last_stun = time.monotonic()
            until = deadline
            while not f.stop.is_set() and time.monotonic() < deadline:
                if mode == "join":
                    opp = mm.match(f.room, ext[0], ext[1])
                    log.info("matchmaker match room %s -> %s", f.room, "%s:%d" % opp if opp else "nobody waiting")
                    if opp:
                        self.post("candidate", f, opp, ext)
                        result = None
                        return
                    if f.role == ROLE_JOIN:
                        return
                    mode = "wait"
                    until = min(deadline, time.monotonic() + random.uniform(10, 20))
                    continue
                if not registered:
                    registered = mm.wait(f.room, ext[0], ext[1])
                    log.info("matchmaker wait room %s as %s:%d -> %s", f.room, ext[0], ext[1],
                             "registered" if registered else "failed")
                    if not registered:
                        f.stop.wait(1.0)
                        continue
                opp = mm.status(f.room, ext[0])
                if opp:
                    registered = False
                    log.info("matchmaker status room %s -> matched %s:%d", f.room, opp[0], opp[1])
                    self.post("candidate", f, opp, ext)
                    result = None
                    return
                if time.monotonic() - last_stun > STUN_S:
                    last_stun = time.monotonic()
                    now_ext = self.stun(f)
                    if now_ext and now_ext != ext:
                        log.info("STUN: mapping moved to %s:%d; registering again", now_ext[0], now_ext[1])
                        mm.timeout(f.room, ext[0])
                        registered, ext = False, now_ext
                        self.post("ext", ext)
                if f.role == ROLE_AUTO and time.monotonic() > until:
                    mm.timeout(f.room, ext[0])
                    log.info("matchmaker timeout room %s (trying a match again)", f.room)
                    registered, mode = False, "join"
                    continue
                f.stop.wait(1.0)
        except Exception as e:
            log.warning("FIND failed: %s: %s", type(e).__name__, e)
            result = F_FIND_ERROR
        finally:
            if registered and mm is not None and ext:
                try:
                    mm.status(f.room, ext[0])     # consume a match the peer's HELLO beat us to
                    mm.timeout(f.room, ext[0])
                    log.info("matchmaker timeout room %s (deregistered)", f.room)
                except Exception as e:
                    log.info("matchmaker timeout room %s failed: %s", f.room, e)
            if result is not None:
                self.post("find_end", f, result)

    def take_events(self):
        try:
            while self.L.wake_r.recv(256):
                pass
        except OSError:
            pass
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                return
            kind = ev[0]
            if kind == "stun":
                _, addr, holder, done = ev
                txid = os.urandom(12)
                self.stun_wait[txid] = (holder, done)
                try:
                    self.L.udp.sendto(stun_request(txid), addr)
                except OSError as e:
                    log.debug("STUN send: %s", e)
            elif kind == "ext":
                self.L.ext = ev[1]
            elif kind == "candidate":
                _, f, opp, ext = ev
                if f is not self.find:
                    continue
                lan = opp[1] if opp[0] == ext[0] else 0     # same public address: no hairpin assumed
                self.L.contact.add_candidate(tuple(opp), lan)
            elif kind == "mm":
                self.L.lobby.on_mm(*ev[1:])
            elif kind == "find_end":
                _, f, result = ev
                if f is self.find:
                    self.find = None
                    self.L.contact.cands = []
                    self.L.flags = (self.L.flags & ~(F_FINDING | F_RESULTS)) | result
                    log.info("FIND ended: %s", "error" if result == F_FIND_ERROR else "nobody found")


