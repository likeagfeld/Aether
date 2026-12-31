class SessionFile:
    """A test game without a room, from a file (sbhelper_session.json) that names its players: the first one's helper
    starts it once each is on the disc. It can play a recording, record, and hold every console at one frame."""

    def __init__(self, ls, path):
        self.ls, self.L = ls, ls.L  # type: Lockstep, Links
        self.look_at(path)

    def look_at(self, path):
        """The file to read from now on, as if it had never been read."""
        self.path = path
        self.mtime, self.next_check = None, 0.0     # the file as last read, and when to look again

    def reload(self):
        if not self.path:
            return
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            if self.ls.cfg:
                log.info("lockstep: %s is gone; no session", self.path)
            self.ls.cfg, self.mtime = None, None
            return
        if mtime == self.mtime:
            return
        self.mtime = mtime
        try:
            with open(self.path) as f:
                raw = json.load(f)
            seats = [str(s).strip().upper() for s in raw["seats"]]
            cfg = {"game": int(str(raw["game"]), 16), "seats": seats, "delay": int(raw.get("delay", LS_DELAY)),
                   "pad": int(raw.get("pad", 1)), "dmode": DELAY_MODES.index(raw.get("mode", "adaptive")),
                   "record": raw.get("record"), "replay": raw.get("replay"), "hashes": raw.get("hashes"),
                   "seed": int(str(raw["seed"]), 16) if raw.get("seed") is not None else None,
                   "pin": bool(raw.get("pin")),
                   "edge_sched": [(int(f), int(x) - 1, int(d)) for f, x, d in raw.get("edge_sched", ())]}
            if any(not 0 <= x < len(seats) or not LS_DELAY_MIN <= d <= EDGE_DELAY_MAX for _, x, d in cfg["edge_sched"]):
                raise ValueError("edge_sched: [frame, seat 1-%d, delay %d-%d], ..." % (len(seats), LS_DELAY_MIN,
                                                                                       EDGE_DELAY_MAX))
            if not 1 <= len(seats) <= LS_SEATS_MAX or len(set(seats)) != len(seats) or not 1 <= cfg["delay"] <= 60:
                raise ValueError("1-8 distinct seats and a delay of 1-60 frames")
            if cfg["pad"] not in LS_WIDTHS:
                raise ValueError("pad is the bytes per pad: %s" % " or ".join(map(str, LS_WIDTHS)))
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.warning("lockstep: %s: %s", self.path, e)
            self.ls.cfg = None
            return
        self.ls.cfg = cfg
        log.info("lockstep: session file %s: game %08X, seats %s, delay %d, %d-byte pads", self.path, cfg["game"],
                 " ".join(seats), cfg["delay"], cfg["pad"])

    def read_hold(self):
        """A file beside the session file, <session>.hold, holding a frame number: the host bundles nothing from it on
        (a bench freezes every console at one game frame for its screenshots); removing the file goes on."""
        hold = None
        try:
            with open(self.path + ".hold") as f:
                hold = int(f.read().split()[0])
        except (OSError, ValueError, IndexError, TypeError):
            pass
        if self.ls.relay and hold != self.ls.relay.hold and self.ls.leaving.stop is None:
            log.info("lockstep %08X: hold %s (now at frame %d)", self.ls.sid, hold, self.ls.relay.next)
            self.ls.relay.hold = hold
            self.ls.bundles.emit()

    def replay_seed(self, sid):
        """A bench session plays again with the recording's game seed, not one from its own session id: a game that
        seeds its RNG with it (Winter Heat's slRandom) is otherwise another game, whatever the bundles (rehearsal 3).
        The session file's "seed", else its replay file's "# seed"; None: the session's own."""
        if self.ls.rcfg or not self.ls.cfg:
            return None
        seed = self.ls.cfg.get("seed")
        if seed is None and self.ls.cfg.get("replay"):
            try:
                seed = ls_rec_seed(self.ls.cfg["replay"])
            except (OSError, ValueError):
                seed = None
        if seed is not None:
            log.info("lockstep %08X: the game seed is the recording's, %08X", sid, seed)
        return seed

    def open_recordings(self, sid, seats, width):
        """A session file's "replay": every seat's bundles from an lsrec file (notes/design.md, *Recorded inputs*), so
        a match plays again identically; "record": this session's bundles to one (both the host's); "hashes": our
        console's state hashes to a file ("%08X" in a name: the session), on every seat (#20: only the host's was)."""
        try:
            if self.ls.relay is not None and self.ls.cfg.get("replay"):
                n, w, rows = ls_rec_load(self.ls.cfg["replay"])
                if (n, w) != (seats, width):
                    raise ValueError("it has %d seats of %d bytes; the session %d of %d" % (n, w, seats, width))
                self.ls.relay.replay = rows
                log.info("lockstep %08X: every seat replays %s (%d bundles)", sid, self.ls.cfg["replay"], len(rows))
            if self.ls.relay is not None and self.ls.cfg.get("record"):
                path = self.ls.cfg["record"].replace("%08X", "%08X" % sid)
                self.ls.relay.record = LsRecorder(path, seats, width, seed=self.ls.game_seed)
                log.info("lockstep %08X: bundles recorded to %s", sid, path)
            if self.ls.cfg.get("hashes"):
                self.ls.feed.hash_log = open(self.ls.cfg["hashes"].replace("%08X", "%08X" % sid), "w", buffering=1)
        except (OSError, ValueError, IndexError) as e:
            log.warning("lockstep %08X: session file's record / replay: %s", sid, e)

    def try_start(self, now):
        cfg = self.ls.cfg
        if self.ls.sid is not None or not cfg or self.ls.my_seat() != 0 or now < self.ls.next_start:
            return
        L = self.L
        if not (L.presence.here and L.local["where"] == W_SWITCHBOARD and L.local["game"] == cfg["game"]) or L.save_due:
            return
        peers = {}
        plain = []
        for i, name in enumerate(cfg["seats"][1:], 1):
            p = self.peer(name)
            if p is None or p.where != W_SWITCHBOARD or p.game != cfg["game"]:
                return
            peers[i] = p.hid
            if not p.xflags & X_EDGE:
                plain.append(name)
        edge = L.sync == "edge" and not plain
        if L.sync == "edge" and plain:          # say why, once, at the start, as a room start does
            log.info("lockstep: --sync edge off (no --sync edge on %s): the host bundles", ", ".join(plain))
        self.ls._begin(struct.unpack(">I", os.urandom(4))[0] | 1, cfg["game"], len(cfg["seats"]), cfg["delay"], 0,
                       L.hid,
                       cfg["pad"], cfg["seats"], edge=edge)
        self.ls.recv = {h: i for i, h in peers.items()}
        if cfg["pin"]:                  # a bench's delay, never moved (as a room's game with its own)
            self.ls.host_delay.game_fixed = cfg["delay"]
            log.info("lockstep %08X: the session file pins the input delay at %d", self.ls.sid, cfg["delay"])
        self.ls.bundles.emit()

    def peer(self, name):
        for p in self.L.peers.values():
            if p.state == "linked" and p.sess and p.name.upper() == name:
                return p
        return None


