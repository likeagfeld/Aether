class KnownPeers:
    """What the state file keeps across restarts: who we are, the helpers we were linked to lately, and whether we were
    in a room."""

    def __init__(self, links, file):
        self.L = links  # type: Links
        self.file = file
        self.recent = {}                # helper id -> {"addr", "name", "seen" (wall clock), "token", "played"}
        self.was_in_room = None         # when the file last said we were in a room (wall clock)
        self.next_save = links.clock() + SAVE_S
        self.room_settings = {}         # as a host: title -> what our player chose there (GameSettings)
        self.unsaved = False            # the file waits for the end of a game (save_later)

    def load(self):
        try:
            with open(self.file) as f:
                d = json.load(f)
            hid = bytes.fromhex(d["id"])
            if len(hid) != 8:
                raise ValueError("id")
            for k, v in d.get("peers", {}).items():
                token = bytes.fromhex(v.get("token", ""))
                if len(token) != TOKEN_LEN:
                    continue            # a version 3 entry: no token, so it can never link again
                self.recent[bytes.fromhex(k)] = {"addr": (str(v["addr"][0]), int(v["addr"][1])),
                                                 "name": str(v.get("name", "")), "seen": float(v["seen"]),
                                                 "token": token, "played": bool(v.get("played")),
                                                 "ext_port": _port(v.get("ext_port"))}
            log.info("identity %s from %s; %d recent peers", hid.hex(), self.file, len(self.recent))
            if d.get("house") in list(HOUSE_MODES):
                self.L.household.choice, self.L.household.saved_ip = d["house"], d.get("house_ip")
            dead = d.get("house_lan")
            if isinstance(dead, dict) and isinstance(dead.get("ip"), str) and type(dead.get("t")) in (int, float):
                self.L.household.dead = (dead["ip"], float(dead["t"]))
            self.room_settings = GameSettings.load(d.get("room_settings"))
            room = d.get("room")
            if isinstance(room, dict) and isinstance(room.get("t"), (int, float)):
                self.was_in_room = float(room["t"])
            return hid
        except (OSError, TypeError, ValueError, KeyError, IndexError) as e:
            hid = os.urandom(8)
            if self.file:
                log.info("new identity %s (%s: %s)", hid.hex(), self.file, e)
            self.L.hid = hid
            self.save()
            return hid

    def keep_linked(self):
        now = self.L.wall()
        for p in self.L.peers.values() if hasattr(self.L, "peers") else ():
            if p.state == "linked":
                self.recent[p.hid] = {"addr": p.addr, "name": p.name, "seen": now, "token": p.token,
                                      "played": p.played, "ext_port": p.ext_port}
        keep = sorted(self.recent.items(), key=lambda kv: -kv[1]["seen"])[:RECENT_MAX]
        self.recent = dict(keep)

    def save_later(self):
        """save, once the game that runs is over: its fsync would hold the game up. In memory it is kept at once."""
        if self.L.ls and self.L.ls.active:
            self.keep_linked()
            self.unsaved = True
        else:
            self.save()

    def save(self, in_room=None):
        self.keep_linked()
        self.unsaved = False
        if not self.file:
            return
        d = {"id": self.L.hid.hex(), "peers": {k.hex(): {"addr": list(v["addr"]), "name": v["name"], "seen": v["seen"],
                                                       "token": v["token"].hex(), "played": v["played"],
                                                       "ext_port": v.get("ext_port", 0)}
                                             for k, v in self.recent.items()}}
        if in_room is None:
            in_room = getattr(self.L, "rooms", None) is not None and self.L.rooms.room() is not None
        if in_room:
            d["room"] = {"t": self.L.wall()}
        if self.room_settings:
            d["room_settings"] = GameSettings.saved(self.room_settings)
        if self.L.household.choice != "auto":
            d["house"], d["house_ip"] = self.L.household.choice, self.L.household.ip()
        if self.L.household.dead:
            d["house_lan"] = {"ip": self.L.household.dead[0], "t": self.L.household.dead[1]}
        tmp = self.file + ".tmp"
        try:
            with open(tmp, "w") as f:
                f.write(json.dumps(d))          # json.dump's own code leaves a reference cycle a call
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.file)
        except OSError as e:
            log.warning("cannot write %s: %s", self.file, e)

    def is_recent(self, hid):
        r = self.recent.get(hid)
        return r is not None and self.L.wall() - r["seen"] < RECENT_S

    def recent_at(self, hid, addr):
        """addr is where the recent peer hid was last linked (or its forwarded port there)."""
        r = self.recent.get(hid)
        return r is not None and addr[0] == r["addr"][0] and addr[1] in (r["addr"][1], r.get("ext_port"))

    def forget(self, hid):
        self.L.contact.hs.pop(hid, None)
        self.L.contact.firsts.pop(hid, None)
        if self.recent.pop(hid, None) is not None:
            self.save_later()

    def tick(self, now):
        if (self.unsaved or now >= self.next_save) and not (self.L.ls and self.L.ls.active):    # its fsync holds a game up
            self.next_save = now + SAVE_S
            if self.unsaved or any(p.state == "linked" for p in self.L.peers.values()):
                self.save()


