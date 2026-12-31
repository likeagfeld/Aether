def pad_body(seq, pad, fields):
    return struct.pack(">BHB", seq & 0xFF, pad & 0xFFFF, max(0, min(255, fields)))


def parse_pad(text):
    """'A+B+C+START' (or a number) -> the pad word; ValueError for an unknown button."""
    text = text.strip().upper()
    if re.fullmatch(r"0X[0-9A-F]{1,4}", text):
        return int(text, 16)
    pad = 0
    for name in re.split(r"[+,]", text):
        if name not in PAD_BITS:
            raise ValueError("unknown button %r (buttons: %s)" % (name, " ".join(PAD_BITS)))
        pad |= PAD_BITS[name]
    return pad


def pad_names(pad):
    return "+".join(n for n, b in PAD_BITS.items() if pad & b) or "none"


def ctl_path(state_file):
    return os.path.join(os.path.dirname(os.path.abspath(state_file)), CTL_SOCK)


class DebugRemote:
    """--debug-remote: `sbhelper.py ctl CMD` on a unix socket beside the state file (mode 0600). Pads go to a program
    whose HELLO said CAP_DEBUG: a T_PAD frame just before the reply to its next request, or an LT_CTRL in the link test
    stream; a load to a menu replaces the STATE answering its next POLL with a LOAD."""

    def __init__(self, server, path):
        self.srv, self.h = server, server.helper  # type: Server, Helper
        self.clock, self.path = server.clock, path
        self.seq = 0
        self.jobs = collections.deque()     # {"kind": "pad"/"load", "sock", "t", ...}, oldest first
        self.ready_t = 0.0                  # the next pad goes no earlier: the last one's hold, then CTL_GAP_S
        self.hello_t, self.hello_caps = None, 0
        self.clients = {}
        self.menu_up = self.lab_loaded = False  # lab: our menu has polled since its HELLO; SBLINK was sent it
        self.lab_loops, self.lab_loop_n, self.lab_looping = 0, 0, False    # --lab-loop: sessions still to run
        self.lab_attach = None                  # lab_mode.attach, for the next session's Lab
        if os.path.exists(path):
            probe = socket.socket(socket.AF_UNIX)
            try:
                probe.connect(path)
                raise OSError(errno.EADDRINUSE, "another helper answers on %s" % path)
            except (ConnectionRefusedError, FileNotFoundError):
                os.unlink(path)
            finally:
                probe.close()
        self.lsock = socket.socket(socket.AF_UNIX)
        self.lsock.bind(path)
        os.chmod(path, 0o600)
        self.lsock.listen(4)
        self.lsock.setblocking(False)
        server.sel.register(self.lsock, selectors.EVENT_READ, ("ctl", None))
        server.saturn.before_reply = self.wrap
        log.info("debug-remote: on; ctl socket %s", path)

    def close(self):
        for job in list(self.jobs):
            self._answer(job["sock"], "error: the helper is stopping")
        self.jobs.clear()
        for sock in list(self.clients):
            self._drop(sock)
        self.srv.sel.unregister(self.lsock)
        self.lsock.close()
        try:
            os.unlink(self.path)
        except OSError:
            pass

    def _drop(self, sock):
        self.clients.pop(sock, None)
        try:
            self.srv.sel.unregister(sock)
        except (KeyError, ValueError):
            pass
        sock.close()

    def _answer(self, sock, text):
        if sock is None:
            return
        try:
            sock.setblocking(True)
            sock.settimeout(1.0)
            sock.sendall((text.rstrip("\n") + "\n").encode())
        except OSError:
            pass
        self._drop(sock)

    def on_event(self, key):
        if key.fileobj is self.lsock:
            try:
                sock, _ = self.lsock.accept()
            except OSError:
                return
            sock.setblocking(False)
            self.clients[sock] = bytearray()
            self.srv.sel.register(sock, selectors.EVENT_READ, ("ctl", sock))
            return
        sock = key.fileobj
        buf = self.clients.get(sock)
        if buf is None:
            return
        try:
            data = sock.recv(1024)
        except OSError:
            data = b""
        if not data or len(buf) + len(data) > CTL_LINE_MAX:
            self._drop(sock)
            return
        buf += data
        if b"\n" not in buf:
            return
        line = bytes(buf).split(b"\n", 1)[0].decode("utf-8", "replace")
        self.srv.sel.unregister(sock)
        del self.clients[sock]
        words = line.split()
        if words and words[0].lower() == "note":
            out = self.note(line.split(None, 1)[1] if len(words) > 1 else "")
        else:
            out = self.command(words, sock)
        if out is not None:
            log.info("ctl %s: %s", line.strip(), out.splitlines()[0])
            self._answer(sock, out)
        else:
            log.info("ctl %s: queued", line.strip())

    # -- commands --

    def _mode(self):
        c = self.srv.saturn.conn
        return c["mode"] if c else None

    def where(self):
        c, h = self.srv.saturn.conn, self.h
        if not c:
            return "no call"
        if c["mode"] in ("relay", "lockstep"):
            return "game %08X %s (%s)" % (h.game, h.title, c["mode"])
        if not c["call"].get("hello"):
            return "call up, no HELLO yet"
        if c["mode"] == "linktest":
            return "disc %08X %s (link test stream)" % (h.game, h.title)
        if c["call"].get("loading"):
            return "loading a disc (LOADING sent)"
        return "menu %s" % h.title if not h.game else "disc %08X %s" % (h.game, h.title)

    def status(self):
        c, h, now = self.srv.saturn.conn, self.h, self.clock()
        caps = h.saturn_caps if c and c["call"].get("hello") else 0
        lines = ["ok status",
                 "call: %s" % ("none" if not c else "%d up, %s mode" % (c["n"], c["mode"])),
                 "where: %s" % self.where(),
                 "last_hello: %s" % ("never" if self.hello_t is None else "%.1f s ago, caps %08X" %
                                     (now - self.hello_t, self.hello_caps)),
                 "remote_pad: %s" % ("yes" if caps & CAP_DEBUG else "no"),
                 "loads_discs: %s" % ("menu" if caps & CAP_LOADS_DISCS else "mister" if self._mister() else "no"),
                 "queued: %d" % len(self.jobs)]
        lines += ["game: %08X %s" % g for g in self.h.our_games.mine()[0]]
        return "\n".join(lines)

    def _lockstep(self):
        return self.h.links.ls if self.h.links is not None else None

    def _mister(self):
        return bool(self.h.launcher and self.h.launcher.available() and self.h.our_games.from_saturn is None)

    def resolve(self, name):
        """(game id, title) for a disc named by id, title or CTL_DISCS name, among the games our Saturn can load."""
        games = self.h.our_games.mine()[0]
        key = re.sub(r"[^0-9A-Z]", "", name.upper())
        want = CTL_DISCS.get(key)
        if want is None and re.fullmatch(r"[0-9A-F]{8}", key):
            want = int(key, 16)
        for gid, title in games:
            if gid == want or (want is None and re.sub(r"[^0-9A-Z]", "", title.upper()) == key):
                return gid, title
        if want is not None:
            return want, ""
        return None, None

    def note(self, text):
        notes = self.h.agent_notes
        if notes is None and self.h.links:
            return "error: agent notes are off: start this helper with --agent-notes (or SBHELPER_AGENT_NOTES=1)"
        if notes is None:
            return "error: this helper has no links: nobody to send a note to"
        ok, what = notes.send(text)
        return ("ok %s (resent until acked)" if ok else "error: %s") % what

    def command(self, words, sock=None):
        """The answer's text, or None: queued, answered when delivered (or not within CTL_WAIT_S)."""
        if not words:
            return "error: no command (status, active on|off, pad BUTTONS [FIELDS], load DISC, menu, note TEXT)"
        cmd, args, mode, h = words[0].lower(), words[1:], self._mode(), self.h
        if cmd == "status":
            return self.status()
        if cmd == "edge":
            ls = self._lockstep()
            if ls is None or ls.edge is None or ls.sid is None:
                return "error: no --sync edge game on this helper"
            return "ok edge %08X\n%s" % (ls.sid, ls.per_player.text(self.clock() if hasattr(self, "clock") else
                                                                time.monotonic()).replace("; ", "\n"))
        if cmd == "active":
            if args not in (["on"], ["off"]) or h.links is None:
                return "error: active on|off, on a helper with links"
            h.links.active_player = args == ["on"]
            return "ok active player %s: for the games this helper hosts, a running one too" % args[0]
        if cmd not in ("pad", "load", "menu"):
            return "error: unknown command %r (status, active on|off, pad BUTTONS [FIELDS], load DISC, menu, note TEXT)" % cmd
        if mode is None:
            return "error: no call: the Saturn is not on this helper's line"
        if mode == "relay" or mode == "lockstep" and cmd == "load":
            return "error: the Saturn is in a game (%s mode): the remote pad reaches switchboard discs only" % mode
        if mode == "lockstep":
            ls = self._lockstep()
            if ls is None:
                return "error: the Saturn is in a game (lockstep mode) with no session"
            if cmd == "menu":
                return ls.remote_pad.hold(PAD_ABCS, PAD_COMBO_FIELDS, "menu: A+B+C+START %d" % PAD_COMBO_FIELDS)
            if not args or len(args) > 2:
                return "error: pad BUTTONS [FIELDS], e.g. pad A, pad START 8, pad A+B+C+START 20"
            try:
                pad = parse_pad(args[0])
                fields = int(args[1]) if len(args) > 1 else PAD_FIELDS
            except ValueError as e:
                return "error: %s" % e
            if not 0 <= fields <= 255:
                return "error: fields is 0-255"
            return ls.remote_pad.hold(pad, fields, "pad %s %d" % (pad_names(pad), fields))
        caps = h.saturn_caps if self.srv.saturn.conn["call"].get("hello") else 0
        job = {"sock": sock, "t": self.clock()}
        if cmd == "pad":
            if not args or len(args) > 2:
                return "error: pad BUTTONS [FIELDS], e.g. pad A, pad START 8, pad A+B+C+START 20"
            try:
                pad = parse_pad(args[0])
                fields = int(args[1]) if len(args) > 1 else PAD_FIELDS
            except ValueError as e:
                return "error: %s" % e
            if not 0 <= fields <= 255:
                return "error: fields is 0-255"
            if not caps & CAP_DEBUG:
                return "error: %s does not take the remote pad (no CAP_DEBUG in its HELLO)" % self.where()
            job.update(kind="pad", pad=pad, fields=fields, what="pad %s %d" % (pad_names(pad), fields))
        elif cmd == "menu":
            if mode == "control" and not h.game and caps & CAP_LOADS_DISCS:
                return "ok already at the menu (%s)" % self.where()
            if caps & CAP_DEBUG:
                job.update(kind="pad", pad=PAD_ABCS, fields=PAD_COMBO_FIELDS, what="menu: A+B+C+START %d" %
                           PAD_COMBO_FIELDS)
            elif mode == "control" and caps & CAP_MENU_RETURN:
                job.update(kind="load", game=LOBBY_PICK, why=LOAD_RETURN, title="", what="menu: LOAD of the menu")
            else:
                return "error: %s takes neither the remote pad nor a LOAD back to its menu" % self.where()
        else:
            if len(args) != 1:
                return "error: load DISC (a title, an 8-digit match id, or SBLINK)"
            if mode != "control" or not self.srv.saturn.conn["call"].get("hello"):
                return "error: %s: load needs the menu on a control call" % self.where()
            game, title = self.resolve(args[0])
            if game is None:
                return "error: no game %r among the %d our Saturn can load" % (args[0], len(h.our_games.mine()[0]))
            if caps & CAP_LOADS_DISCS:
                job.update(kind="load", game=game, why=LOAD_OWN, title=title, what="load %08X %s" % (game, title))
            elif self._mister():
                g = h.shelf.find(game)
                if not (g and h.launch.load_here(g, game, "ctl load")):
                    return "error: cannot load %08X here" % game
                return "ok load %08X %s: load_core in %.0f s" % (game, title, LAUNCH_DELAY_S)
            else:
                return "error: %s does not load discs: send menu first" % self.where()
        self.jobs.append(job)
        self.pump()
        return None

    # -- delivery --

    def _done(self, job, how):
        self.jobs.remove(job)
        if job["kind"] == "pad":
            self.ready_t = self.clock() + job["fields"] / 50.0 + CTL_GAP_S
        text = "ok %s%s, %s %.1f s after the command" % (job["what"], " (seq %d)" % job["seq"] if "seq" in job else "",
                                                         how, self.clock() - job["t"])
        log.info("ctl %s", text[3:])
        self._answer(job["sock"], text)

    def _next_pad(self):
        self.seq = self.seq % 255 + 1
        return self.seq

    def wrap(self, c, ftype, seq, reply):
        """Control mode: the reply to one request, with a queued pad before it or a queued LOAD instead of STATE."""
        if ftype == T_HELLO:
            self.hello_t, self.hello_caps = self.clock(), c["call"].get("caps", 0)
            self.menu_up = self.lab_loaded = False
            return reply
        if ftype == T_POLL and not self.h.game and self.h.saturn_caps & CAP_LOADS_DISCS:
            self.menu_up = True
        if not reply or not self.jobs or ftype == T_BYE:
            return reply
        job = self.jobs[0]
        if job["kind"] == "load":
            if ftype == T_POLL and Decoder().feed(reply)[0][0] == T_STATE:
                body = struct.pack(">IB", job["game"], job["why"]) + _pack_str(job["title"], TITLE_MAX) + \
                    _pack_str("", 12)
                self._done(job, "LOAD sent with the reply to POLL")
                return encode(T_LOAD, seq, body)
            return reply
        if self.h.saturn_caps & CAP_DEBUG and self.clock() >= self.ready_t:
            if "seq" not in job:
                job["seq"] = self._next_pad()
            frame = encode(T_PAD, 0, pad_body(job["seq"], job["pad"], job["fields"]))
            self._done(job, "sent before the reply to %02X" % ftype)
            return frame + reply
        return reply

    def pump(self):
        """The link test stream takes a pad at any time; jobs left too long are answered as failed."""
        now = self.clock()
        while self.jobs and now - self.jobs[0]["t"] >= CTL_WAIT_S:
            job = self.jobs.popleft()
            self._answer(job["sock"], "error: %s not delivered in %.0f s: no request from %s" %
                         (job["what"], CTL_WAIT_S, self.where()))
        if getattr(self.h, "lab", None) is not None:  # lab mode hook (helper/lab_mode.py)
            self._lab(self.h.lab)
        if not self.jobs or self._mode() != "linktest" or now < self.ready_t:
            return
        job = self.jobs[0]
        if job["kind"] == "pad" and self.h.lt.active:
            if "seq" not in job:
                job["seq"] = self._next_pad()
            if self.h.lt._ctl_out(LTC_PAD, pad_body(job["seq"], job["pad"], job["fields"])):
                self._done(job, "sent in the link test stream")
            else:
                self.ready_t = now + CTL_GAP_S      # the stream holds what it is sent (a lab window): look again

    def _lab(self, lab):
        """--lab with --debug-remote: our menu, back online with the session not over and no game step loading its
        own disc (S6/S7's FRONT and GAME), is sent SBLINK; with --lab-loop, a session's END goes back to the menu and
        the next session begins when SBLINK is back."""
        s = lab.session
        mode = self._mode()
        if self.lab_looping:
            if mode != "linktest":
                self.lab_looping = False
                self._next_lab(lab, "when SBLINK is back")
            return
        over = s is not None and (s.ended or s.stopped)
        if over and s.ended and not s.stopped and self.lab_loops and self.lab_attach and mode == "linktest" and \
                not self.jobs:
            caps = self.h.saturn_caps if self.srv.saturn.conn["call"].get("hello") else 0
            if not caps & CAP_DEBUG:
                # no remote pad, so no way back to the menu: the disc takes the next session's IDENT on this call,
                # which drops whatever of the last one's record is still in its RAM
                if hasattr(s, "sd_quiet") and not s.sd_quiet():
                    return
                new = self._next_lab(lab, "now, on this call (SBLINK has no remote pad)")
                body = getattr(lab, "ltgo_body", None)
                if new is not None and body is not None and self.h.lt.active:
                    new.on_lt_go(body)
                return
            self.lab_looping = True
            self.jobs.append(dict(kind="pad", pad=PAD_ABCS, fields=PAD_COMBO_FIELDS, sock=None, t=self.clock(),
                                  what="lab loop: SBLINK back to the menu (A+B+C+START %d)" % PAD_COMBO_FIELDS))
            return
        if over or self.jobs or not self.menu_up or self.lab_loaded or self.h.loads.next_load is not None or \
                getattr(lab.games, "phase", None) in ("front", "game"):
            return
        game, title = self.resolve("SBLINK")
        self.lab_loaded = True
        self.jobs.append(dict(kind="load", game=game, why=LOAD_OWN, title=title, sock=None, t=self.clock(),
                              what="lab: load %08X %s" % (game, title)))

    def _next_lab(self, lab, when):
        """--lab-loop: the next session's Lab on this helper (None: the loop stopped, the disk is too full)."""
        low = lab.low_disk() if hasattr(lab, "low_disk") else None
        if low:
            log.warning("debug-remote lab: --lab-loop stops: %s (%d sessions not run)", low, self.lab_loops)
            self.lab_loops = 0
            return None
        self.lab_loops, self.lab_loop_n = self.lab_loops - 1, self.lab_loop_n + 1
        old = lab.sid
        lab.opts.session, lab.opts.loop = None, self.lab_loop_n
        try:
            lab.log.close()
        except (OSError, AttributeError):
            pass
        new = self.lab_attach(lab.sb, self.h, lab.opts)
        log.info("debug-remote lab: session %s over; loop %d begins %s (%d more after it)",
                 "?" if old is None else "%07X" % old, self.lab_loop_n, when, self.lab_loops)
        return new

    def next_due(self):
        if not self.jobs:
            return None
        now = self.clock()
        due = self.jobs[0]["t"] + CTL_WAIT_S
        if self._mode() == "linktest":
            due = min(due, self.ready_t)
        return max(0.0, due - now)


def ctl_request(path, words, timeout=CTL_WAIT_S + 5):
    """One ctl command to a running helper: (exit code, its answer)."""
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    try:
        s.connect(path)
        s.sendall((" ".join(words) + "\n").encode())
        out = bytearray()
        while True:
            got = s.recv(4096)
            if not got:
                break
            out += got
    except (OSError, socket.timeout) as e:
        return 2, "error: no helper with --debug-remote answers on %s (%s)" % (path, e)
    finally:
        s.close()
    text = out.decode("utf-8", "replace").rstrip("\n")
    return (0 if text.startswith("ok") else 1), text


def ctl_main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(prog="sbhelper.py ctl", description="drive a helper started with --debug-remote: "
                                 "status | pad BUTTONS [FIELDS] | load DISC | menu | note TEXT")
    ap.add_argument("--sock", default=os.environ.get("SBHELPER_CTL"), help="its socket (default: %s beside the state "
                    "file)" % CTL_SOCK)
    ap.add_argument("--player-file", default=os.environ.get("SBHELPER_PLAYER_FILE") or
                    os.path.join(here, "netlink_player.txt"))
    ap.add_argument("--state-file", default=os.environ.get("SBHELPER_STATE_FILE"))
    ap.add_argument("words", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    state = a.state_file or os.path.join(os.path.dirname(os.path.abspath(a.player_file)), "sbhelper_state.json")
    words = [re.sub(r"[\r\n]+", " ", w) for w in a.words]     # one command is one line
    code, text = ctl_request(a.sock or ctl_path(state), words)
    print(text)
    return code


