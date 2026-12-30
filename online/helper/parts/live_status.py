# ---- live status: our own player on the Aether page's "who is playing" board. Optional, and off every play path:
# the loop compares and hands over; one daemon thread names, connects and waits. Nothing in the helper reads an answer
LIVE_STATUS = False         # the one switch. False: no thread, no socket, no import, nothing sent
LIVE_URL = "https://aetheronline.duckdns.org/aether/report"     # the one address
LIVE_LOOK_S = 1.0           # the loop looks for a change this often (one compare per pass in between)
LIVE_MIN_S = 5.0            # reports are at least this far apart, whatever changes
LIVE_KEEP_S = 60.0          # ... and this far apart while nothing does (the page drops a player after 90 s)
LIVE_TIMEOUT_S = 4.0        # the connect, the send and each read
LIVE_STOP_S = 0.5           # a stopping helper waits this much longer for its "gone" to leave
LIVE_UNLISTED = "Unlisted game"     # a game that is not in ROOM_GAMES: neither its title nor its number is sent


def live_report(L):
    """What the page is told of our player, or None outside the lobby: where (lobby, room, playing, watching), the
    lobby name and, in a room, its number, seats, host, private and the game's title from our own table. Nothing
    else: no address, no helper id, no other player, nothing of the modem or line. There is no hiding: a helper that
    reports says its player's name."""
    if not L.lobby.joined:
        return None
    d, name = {"v": 1, "state": "lobby"}, L.local["name"]
    if NAME_RE.fullmatch(name) and name == name.strip():
        d["name"] = name
    r = L.rooms.room()
    if r is not None:
        g = _room_game(r.title, r.game)     # the seats the game plays (the page's "used"); past them is the wait line
        seats = min(max(game_seats(r.title, r.game)[0] if r.game else len(r.seats), 1), 16)
        at = r.seat_of(L.hid)
        d.update(state="room" if r.phase != PH_PLAYING else "playing" if at is not None and at < seats else "watching",
                 room="%08x" % r.rid, seats=seats, taken=sum(1 for x in r.seats[:seats] if x), host=r.host == L.hid,
                 private=bool(r.private))
        if r.game or r.title:
            d["title"] = g[0] if g else LIVE_UNLISTED
    return d


class LiveStatus:
    """One report when our player's state changes, one every LIVE_KEEP_S while it does not, "gone" at the end. The
    loop's side (tick, close) never connects, waits, reads an answer or takes a lock; a report that fails is dropped
    and the next one is the retry."""

    def __init__(self, url=None, clock=time.monotonic):
        self.url, self.clock = url or LIVE_URL, clock
        self.key = os.urandom(16).hex()             # this run's, for the page to tell two reports apart: never saved,
        self.box = collections.deque(maxlen=1)      # not our helper id. The box: the newest report replaces an unsent one
        self.wake = threading.Lock()                # only ever released by the loop and acquired by the thread
        self.wake.acquire()
        self.thread, self.stopping = None, False
        self.sent, self.sent_t, self.look_t = None, float("-inf"), 0.0
        self.ok, self.failing, self.calls = None, False, 0      # ok and calls: written by the thread, read by the loop

    def tick(self, L):
        now = self.clock()
        if now < self.look_t:
            return
        self.look_t = now + LIVE_LOOK_S
        if self.ok is False and not self.failing:   # the two lines a failing page costs the log, said here
            self.failing = True
            log.info("live status: the Aether page did not take our report; nothing is retried, play is not touched")
        elif self.ok and self.failing:
            self.failing = False
            log.info("live status: the Aether page takes our reports again")
        d = live_report(L)
        if now - self.sent_t < LIVE_MIN_S or (d == self.sent and (d is None or now - self.sent_t < LIVE_KEEP_S)):
            return
        self.sent, self.sent_t = d, now
        self._offer(d or {"v": 1, "state": "gone"})

    def warm(self):
        """main, when the helper starts and before it serves anything: the thread, which loads what a report needs
        (the imports, the certificate store). The helper joins the lobby by itself the moment its Saturn is there,
        and a game can begin in that same second, so the first report would be too late for it."""
        if self.thread is None:
            t = threading.Thread(target=self._run, name="live status", daemon=True)
            try:
                t.start()
                self.thread = t                     # only a started one: a stop joins it
            except RuntimeError:                    # no thread to be had: nothing is reported, and it is not asked
                self.thread, self.ok = False, False     # for again (a later start could fall in a game)

    def _offer(self, d):
        self.warm()                                 # (a reporter main did not make)
        if not self.thread:
            return
        self.box.append(dict(d, key=self.key))
        if self.wake.locked():
            self.wake.release()

    def close(self, wait=False):
        """A clean stop: "gone" if the page was told of us. Server.close calls it first (nothing waits), and again
        with wait when all else is closed: at most LIVE_STOP_S for the "gone" to leave."""
        if not self.thread:
            return
        if wait:
            return self.thread.join(LIVE_STOP_S)
        self.stopping = True
        if self.sent is not None:
            self.sent = None
            self._offer({"v": 1, "state": "gone"})
        elif self.wake.locked():
            self.wake.release()

    def _run(self):
        """The thread. Of the helper it reads the box and nothing else; it takes none of the helper's locks and
        writes no log line. One short connection a report (no kept-open socket to look after), certificate checked,
        no redirect followed, and of the answer only the status: 13 bytes."""
        try:                        # once, at the helper's start (warm), and never again:
            import http.client      # the imports and the certificate store are the costly part, and no failed
            import ssl              # report, refusal or new connection repeats them in a game. Here, not at the
            import urllib.parse     # top: a helper that reports nothing loads none of it
            u = urllib.parse.urlsplit(self.url)
            ctx = ssl.create_default_context() if u.scheme == "https" else None
        except Exception:           # no TLS or no certificate store here: every report is dropped
            u = None
        while not (self.stopping and not self.box):
            self.wake.acquire()
            try:
                d = self.box.pop()
            except IndexError:
                continue
            conn = None
            try:
                body = json.dumps(d, separators=(",", ":")).encode("ascii")
                if u.scheme == "https":             # (u None: dropped here)
                    conn = http.client.HTTPSConnection(u.hostname, u.port, timeout=LIVE_TIMEOUT_S, context=ctx)
                else:                               # the tests' loopback listener
                    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=LIVE_TIMEOUT_S)
                conn.request("POST", u.path, body, {"Content-Type": "application/json", "Connection": "close"})
                head = b""
                while len(head) < 13:               # "HTTP/1.1 204 "
                    got = conn.sock.recv(13 - len(head))
                    if not got:
                        break
                    head += got
                self.ok = head[:5] == b"HTTP/" and head[8:] in (b" 204 ", b" 204\r")
            except Exception:                       # no name, no route, refused, a bad certificate, a timeout: dropped
                self.ok = False
            finally:
                if conn is not None:
                    conn.close()
            self.calls += 1


