class DiscCheck:
    """A room start's seats' disc ids (D_DISC, our Saturn's HELLO): one line per seat once its ids are known, and a
    WARNING when two seats' game files differ. It only logs; HostStart._check_discs acts on a listed game's."""

    def __init__(self, links):
        self.L = links  # type: Links
        self.cur = None

    def begin(self, rid, stamp, game, title, seats):
        """seats: [(label, helper id)] of everyone the start runs the game on."""
        self.end()
        self.cur = dict(head="room %08X start %d %08X %s" % (rid, stamp, game, title), game=game, seats=seats,
                        t=self.L.clock(), said={}, differ=None)
        self.check()

    def _name(self, hid):
        if hid == self.L.hid:
            return self.L.local["name"] or "us"
        p = self.L.peers.get(hid)
        return p.name if p and p.name else hid.hex()[:8]

    def ids(self, hid, game):
        """((files, whole), how) for a seat on game, ids (0, 0) when its disc has none; None: not heard yet."""
        d = self.L.disc if hid == self.L.hid else getattr(self.L.peers.get(hid), "disc", None)
        if d is None or d[0] != game:
            return None
        _, sat, here = d
        if sat[0]:
            how = "its Saturn's" + ("" if not here[0] else ", the disc file agrees" if here == sat else
                                    "; the disc file here is disc %08X build %08X" % here)
            return sat, how
        if here[0]:
            return here, "the disc file's; its Saturn sent none (an older disc)"
        return (0, 0), "its disc predates disc ids"

    def check(self):
        c = self.cur
        if c is None:
            return
        for label, hid in c["seats"]:
            if hid in c["said"]:
                continue
            got = self.ids(hid, c["game"])
            if got is None:
                continue
            c["said"][hid] = got[0]
            words = self.L.versions.words(c["game"], got[0]) if got[0][0] else ""
            log.info("%s: %s %s: %s (%s)", c["head"], label, self._name(hid),
                     ("disc %08X build %08X" % got[0] + (", " + words if words else "")) if got[0][0] else "disc unknown",
                     got[1])
        known = [(label, hid, c["said"][hid]) for label, hid in c["seats"] if c["said"].get(hid, (0,))[0]]
        files, wholes = {v[0] for _, _, v in known}, {v[1] for _, _, v in known}
        key = (frozenset(files), frozenset(wholes))
        if len(wholes) < 2 or key == c["differ"]:
            return
        c["differ"] = key
        rows = ", ".join("%s %s disc %08X build %08X" % (label, self._name(hid), v[0], v[1]) for label, hid, v in known)
        if len(files) > 1:
            log.warning("%s: DISCS DIFFER: %s: not the same game files (hook, library or IP); %s",
                        c["head"], rows, "they do not play" if self.L.versions.rows(c["game"]) else "play goes on")
        else:
            log.info("%s: same game files, switchboard builds differ (another front or version): %s", c["head"], rows)

    def _unheard(self, why):
        c = self.cur
        for label, hid in c["seats"]:
            if hid not in c["said"]:
                p = self.L.peers.get(hid)
                log.info("%s: %s %s: disc not reported %s (%s)", c["head"], label, self._name(hid), why,
                         "its helper predates disc ids" if hid != self.L.hid and (p is None or p.disc is None) else
                         "its Saturn did not say HELLO from this game")

    def tick(self, now):
        if self.cur is not None and now - self.cur["t"] >= DISC_WAIT_S:
            self._unheard("in %.0f s" % DISC_WAIT_S)
            self.cur = None

    def end(self):
        if self.cur is not None and self.cur["said"]:
            self._unheard("before the start ended")
        self.cur = None


def read_stamp(field):
    """(match id, (files, whole)) of a disc's 64-byte stamp (online/tools/roomdisc.py, parse_stamp), or None: anything
    wrong with it, and no part of it is used."""
    if len(field) != 64 or struct.unpack(">4sHH", field[:8]) != (b"AOID", 1, 60) or \
            struct.unpack(">I", field[60:])[0] != zlib.crc32(field[:60]) & 0xFFFFFFFF:
        return None
    ids = struct.unpack(">4I", field[8:24])
    return (ids[0], (ids[1], ids[2])) if all(ids[:3]) else None


def _old_lines(name):
    return "%s's DreamPi or PC is out of date" % name, "Update %s's DreamPi or PC" % name


class RoomVersions:
    """Which version of the room's game each member would play: the pair of checksums its disc sends, known before the
    disc loads from its menu's report, its own disc's HELLO or the disc file here. Only for games in ROOM_PROGRAMS.
    gate says why a member takes no seat (G_*, the room's ping limit too); line and own_line are its words."""

    allow_unknown = False               # --allow-unknown-disc

    def __init__(self, links):
        self.L = links  # type: Links
        self.reports = {}               # match id -> (PK_ status, pair): what our Saturn's menu last said of its card
        self.waits = {}                 # (room, game, helper id) -> [since when, on its menu since, over]: PK_WAIT's end
        self.claim = None               # our own pick when the room's start began: what the disc must turn out to be
        self.claims = {}                # host: helper id -> each player's then
        self.wrong = {}                 # (helper id, game) -> the pair reported for a disc that then sent another
        self.loaded = {}                # ... -> what a disc sent in a start that failed, for a player who reports nothing
        self.allowed = set()            # (room, game, helper id) let by --allow-unknown-disc, logged since the last start
        self.menu_reports = None        # that menu sends reports; False: it does not; None: not seen yet

    @staticmethod
    def rows(game):
        return ROOM_PROGRAMS.get(game, ())

    def row(self, game, pair):
        return next((x for x in self.rows(game) if x[:2] == pair), None)

    def words(self, game, pair):
        """That disc's version as people read it, or "" for a game not on the list."""
        rows, row = self.rows(game), self.row(game, pair)
        if not rows:
            return ""
        newest = next((x[5] for x in rows if x[3] == "newest"), "?")
        return ("Game %s, lobby %s" % row[4:6] if row else "a version not on the list") + (
            "" if row and row[3] == "newest" else ", newest %s" % newest) + (
            " (retired)" if row and row[3] == "retired" else "")

    def member_line(self, r, hid):
        """For the page: a member's version, and what keeps it from a seat; "" when there is nothing to say."""
        why, pair = self.gate(r, hid), self.pick_of(hid, r.game)[1]
        said = [self.words(r.game, pair)] if pair else []
        if why > 0:
            said.append(self.own_line(r, why)[0] if hid == self.L.hid else self.line(r, {hid: why}, r.host == self.L.hid)[0])
        return ". ".join(x for x in said if x)

    def choice(self, game):
        """The game has more than one room program, so two players' discs may differ."""
        return len({x[2] for x in self.rows(game)}) > 1

    # -- our own console --

    def report(self, body):
        """Our menu's disc report, the DISC_REPORT bytes after a ROOM_DO's first 6."""
        status, game = struct.unpack(">BI", body[:5])
        self.menu_reports = True
        got = read_stamp(body[5:DISC_REPORT]) if status == PK_OK else None
        if status > PK_NO_GAME or (status == PK_OK and (got is None or got[0] != game)):
            status = PK_NO_STAMP
        new = (status, got[1] if status == PK_OK else None)
        if not self.rows(game):
            return
        if self.reports.get(game) != new:
            log.info("our Saturn's card, %08X: %s", game, "disc %08X build %08X" % new[1] if new[1] else
                     {PK_NO_STAMP: "a disc with no valid stamp", PK_NO_CARD: "it did not answer",
                      PK_NO_GAME: "no such disc"}[status])
        self.reports[game] = new
        self.send(self.L.clock())

    def disc_said(self, game, sat):
        """Our Saturn's disc sent its own ids. A disc its player put in or picked in the library is not the one the menu
        last reported."""
        if not self.rows(game) or not sat[0]:
            return
        me, cur, rep = (self.L.hid, game), self.L.rooms.our_start.current, self.reports.get(game)
        if cur and cur[2] == game and self.claim and self.claim[1] and self.claim[1] != sat:
            if self.wrong.get(me) != self.claim[1]:
                log.warning("%08X: our Saturn's disc is disc %08X build %08X, reported as disc %08X build %08X: not seated "
                            "until another is reported", game, *(sat + self.claim[1]))
            self.wrong[me] = self.claim[1]
            self.send(self.L.clock())
        elif not cur and rep and rep[1] != sat and me not in self.wrong:
            del self.reports[game]

    def _on_disc(self, game, on, disc):
        """The pair a console on that game's disc sent, None: not on it, or it sent none."""
        return disc[1] if on == game and disc and disc[0] == game and disc[1][0] else None

    def my_pick(self, game):
        """(PK_ status, pair or None) of the disc our Saturn would play game from."""
        L, rep, wrong = self.L, self.reports.get(game), self.wrong.get((self.L.hid, game))
        if wrong:
            now = rep or (PK_OK, L.file_ids(game))
            if now[0] == PK_OK and now[1] in (wrong, (0, 0), None):
                return PK_BAD, None
            del self.wrong[(L.hid, game)]
        elif self.claim and L.rooms.our_start.current and L.rooms.our_start.current[2] == game:
            return self.claim
        if rep:
            return rep
        sat = self._on_disc(game, L.local["game"] if L.presence.here else 0, L.disc)
        if sat:
            return PK_OK, sat
        here = L.file_ids(game)
        if here:
            return (PK_OK, here) if here[0] else (PK_NO_STAMP, None)
        if L.presence.here and L.local["game"] == game and L.disc and L.disc[0] == game:
            return PK_NO_STAMP, None    # it is on that disc, which sent no ids
        if (L.hid, game) in self.loaded:
            return PK_OK, self.loaded[(L.hid, game)]
        return (PK_CANT if self.menu_reports is False else PK_WAIT), None

    # -- between helpers --

    @staticmethod
    def _pack(game, pick):
        return struct.pack(">IBII", game, pick[0], *(pick[1] or (0, 0)))

    def trailer(self, game):
        """What a D_ROOM_REQ to a room with that game adds after its 6 bytes (an older helper reads those alone)."""
        return self._pack(game, self.my_pick(game)) if self.rows(game) else b""

    def on_pick(self, p, body):
        if len(body) < 13:
            return
        game, status, files, whole = struct.unpack(">IBII", body[:13])
        if not self.rows(game):
            return                      # so a peer can make us hold only as many as the list has
        if status > PK_BAD or (status == PK_OK and not (files and whole)):
            status = PK_NO_STAMP
        p.picks[game] = (status, (files, whole) if status == PK_OK else None)

    def pick_of(self, hid, game):
        if hid == self.L.hid:
            return self.my_pick(game)
        p = self.L.peers.get(hid)
        if p is None:
            return PK_NONE, None
        got = p.picks.get(game, (PK_NONE, None))
        wrong = self.wrong.get((hid, game))
        if wrong and got[0] == PK_OK:
            if got[1] == wrong:
                return PK_BAD, None
            del self.wrong[(hid, game)]
        if got[0] in (PK_CANT, PK_WAIT, PK_NONE):       # an older helper on a Lite disc still sends D_DISC
            sat = self._on_disc(game, p.game, p.disc) or self.loaded.get((hid, game))
            if sat:
                return PK_OK, sat
        return got

    # -- who may sit --

    def _here(self, hid):
        """That player's Saturn is on its menu, which can say what is on its card."""
        L = self.L
        if hid == L.hid:
            return L.presence.here and not L.presence.loading and not L.presence.returning and not L.local["game"]
        p = L.peers.get(hid)
        return p is not None and p.lflags & (L_PRESENT | L_LOADING) == L_PRESENT and not p.game

    def _late(self, r, hid):
        """It has had its time to say which disc it has."""
        now = self.L.clock()
        w = self.waits.setdefault((r.rid, r.game, hid), [now, None, False])
        w[1] = (now if w[1] is None else w[1]) if self._here(hid) else None
        w[2] = w[2] or now - w[0] >= PICK_MAX_S or (w[1] is not None and now - w[1] >= PICK_WAIT_S)
        return w[2]

    def no_answer(self, r, hid):
        """It will not say: its helper asked us for something without it."""
        self.waits[(r.rid, r.game, hid)] = [self.L.clock(), None, True]

    def tick(self, r):
        self.waits = {k: w for k, w in self.waits.items() if r is not None and k[:2] == (r.rid, r.game) and
                      k[2] in r.members}

    def _allow(self, r, hid):
        """--allow-unknown-disc lets a disc nobody knows sit; each use is logged once until the next start."""
        key = (r.rid, r.game, hid)
        if self.allow_unknown and key not in self.allowed:
            self.allowed.add(key)
            log.warning("--allow-unknown-disc: room %08X: %s's disc for %s is not known; let by", r.rid,
                        self.L.rooms.name_of(hid, r), r.title or "%08X" % r.game)
        return self.allow_unknown

    def _own_fault(self, r, hid):
        """Why its own disc keeps hid from a seat, whatever the host's is."""
        status, pair = self.pick_of(hid, r.game)
        if status == PK_OK:
            row = self.row(r.game, pair)
            return G_BEHIND if row and row[3] == "retired" else 0
        why = {PK_BAD: G_BAD, PK_NO_STAMP: G_NO_STAMP, PK_NO_CARD: G_NO_CARD, PK_NO_GAME: G_NO_GAME}.get(status)
        if why == G_BAD:
            return why
        if why == G_NO_CARD and not self.choice(r.game):
            return 0                    # one room program is out: it can only be that one
        if why:
            return 0 if self._allow(r, hid) else why
        if not self.choice(r.game):
            return 0                    # only one room program is out: a menu that cannot say sits as it always did
        if self._allow(r, hid):
            return 0
        if status == PK_CANT:
            return G_CANT
        return G_WAIT if not self._late(r, hid) else G_OLD if status == PK_NONE else G_SILENT

    def lacks(self, r, hid):
        """The room's game needs the 4 MB cartridge and that player's Saturn has not said that it is in."""
        g = _room_game(r.title, r.game) if r.game else None
        if g is None or g[0] not in ROOM_NEEDS:
            return False
        p = self.L if hid == self.L.hid else self.L.peers.get(hid)
        return p is None or not p.ram4

    def gate(self, r, hid):
        """Why hid may not take a seat of the room's game (G_*): 0 when it may; G_WAIT: not known yet."""
        if self.lacks(r, hid):
            return G_RAM4
        if self.too_far(r, hid):
            return G_PING
        if not self.rows(r.game):
            return 0
        why = self._own_fault(r, hid)
        if why or hid == r.host:
            return why
        host = self._own_fault(r, r.host)
        if host:
            return {G_WAIT: G_WAIT, G_OLD: G_OLD_HOST, G_SILENT: G_NO_HOST, G_NO_CARD: G_NO_HOST}.get(host, G_HOST_BEHIND)
        a, b = self.pick_of(hid, r.game)[1], self.pick_of(r.host, r.game)[1]
        if a is None or b is None or a == b:
            return 0
        order = [x[:2] for x in self.rows(r.game)]
        if a not in order or b not in order:
            return G_OTHER
        return G_BEHIND if order.index(a) < order.index(b) else G_HOST_BEHIND

    def too_far(self, r, hid):
        """The way between that player and the host in ms, when it is over the room's limit and the player has no seat in the game yet;
        else 0. Only those two know it: for anyone else, and before it is measured, nobody is too far."""
        seat = r.seat_of(hid)
        if not r.ping_max or hid == r.host or self.L.hid not in (hid, r.host) or \
                (seat is not None and seat < self.L.rooms.seating.used(r)):
            return 0
        ms = self.L.view.ping_ms(self.L.peers.get(r.host if hid == self.L.hid else hid))
        return ms if r.ping_max < ms < 0xFFFF else 0

    def host_too_old(self, r):
        """The room's host has a helper that checks nobody, and there is something to check. None: not known yet (one that
        checks says its pick before each D_ROOM; that packet may be lost, or late)."""
        p = self.L.peers.get(r.host)
        if not self.choice(r.game) or p is None or r.game in p.picks:
            return False
        if self.allow_unknown:
            return not self._allow(r, r.host)
        w = p.unpicked
        if w is None or w[0] != r.game or w[1] < OLD_HOST_ROOMS or self.L.clock() - w[2] < OLD_HOST_S:
            return None
        return True

    def heard_room(self, p, r):
        """A D_ROOM from its host, p."""
        if not self.choice(r.game) or r.game in p.picks:
            p.unpicked = None
        elif p.unpicked is None or p.unpicked[0] != r.game:
            p.unpicked = [r.game, 1, self.L.clock()]
        else:
            p.unpicked[1] += 1

    # -- a start: what the discs themselves send --

    def begin(self, st):
        """Host: a start as it goes out, with what each of its players' discs was reported to be."""
        self.claims = {h: self.pick_of(h, st["game"])[1] for h in StartLoading.included(st)} if self.rows(st["game"]) else {}
        self._new_discs(st["game"])
        self.allowed.clear()

    def _new_discs(self, game):
        for p in self.L.peers.values():
            if self.rows(game) and p.game != game:
                p.disc = None

    def starting(self, game):
        """Our console is in a start of game: until its disc is in, what an earlier one sent does not count."""
        self.claim = self.my_pick(game) if self.rows(game) else None
        self._new_discs(game)
        if self.claim and self.L.local["game"] != game:
            self.L.disc = None
        if not self.L.rooms.hosting():
            self.claims = {}

    def forget(self, hid=None):
        """A new look at that player's disc (None: everyone's): it joined, or a game was picked."""
        self.loaded = {k: v for k, v in self.loaded.items() if hid is not None and k[0] != hid}

    def sent(self, hid, game):
        """The pair that console's disc sent in HELLO, or None."""
        d = self.L.disc if hid == self.L.hid else getattr(self.L.peers.get(hid), "disc", None)
        return d[1] if d and d[0] == game and d[1][0] else None

    def held(self, game, hids):
        """Those of hids, our own console too, whose disc is not known to be ours: play does not start with them."""
        if not self.rows(game):
            return []
        ours = self.sent(self.L.hid, game)
        return [h for h in hids if ours is None or self.sent(h, game) != ours or self.claims.get(h) not in (None, ours)]

    # -- what players read: (the whole line for the page, one that fits the Saturn's news) --

    @staticmethod
    def _fit(*lines):
        return lines[0], next((t for t in lines if len(t) <= NEWS_MAX), lines[-1][:NEWS_MAX])

    def own_line(self, r, why):
        """To our player, about itself."""
        host, t = self.L.rooms.name_of(r.host, r), r.title or "the game"
        if why == G_SILENT:
            why = G_NO_CARD if self.menu_reports else G_CANT
        return self._fit(*{
            G_WAIT: ("Your disc is still being checked",),
            G_BEHIND: ("You need to update " + t, "You need to update the game"),
            G_HOST_BEHIND: ("Waiting for %s to update %s" % (host, t), "Waiting for %s to update it" % host),
            G_OTHER: ("%s has another version of %s" % (host, t), "%s has another version" % host),
            G_BAD: ("Your %s disc has changed: make it again in the Card Manager" % t, "Your disc has changed: make it again"),
            G_NO_CARD: ("Your card did not answer",),
            G_NO_GAME: self.L.rooms.who_plays.our_lack(r),
            G_CANT: ("Update your card in the Card Manager",),
            G_NO_HOST: ("No answer from " + host,),
            G_PING: ("Your ping is %d ms, the limit is %d" % (self.too_far(r, self.L.hid), r.ping_max),),
            G_OLD: _old_lines(self.L.rooms.name_of(self.L.hid, r)),
            G_RAM4: ("You need the 4 MB cartridge",) if self.L.local["game"] else CART_ON_MENU,
            G_OLD_HOST: _old_lines(host)}[G_BEHIND if why == G_NO_STAMP else why])

    def line(self, r, gates, to_host):
        """About these members ({helper id: why}): to the host (what to do about it), or to everyone in the room."""
        t, said, host = r.title or "the game", [], self.L.rooms.name_of(r.host, r)
        who = self.L.rooms.who_plays
        for hid, why in gates.items():
            n = self.L.rooms.name_of(hid, r)
            said.append(self._fit(*{
                G_WAIT: ("Checking %s's disc" % n,),
                G_BEHIND: ("%s needs to update %s" % (n, t), "%s needs to update it" % n),
                G_HOST_BEHIND: ("Update %s to play with %s" % (t, n), "Update yours to play with %s" % n) if to_host else
                               ("%s has a newer version of %s" % (n, t), "%s has a newer version" % n),
                G_OTHER: ("%s has another version of %s" % (n, t), "%s has another version" % n),
                G_BAD: ("%s needs to make %s again" % (n, t), "%s needs to make the disc again" % n),
                G_NO_CARD: ("%s's card did not answer" % n,),
                G_NO_GAME: who.lack_line(r, who.other_disc(hid, r.game, t), [n], t),
                G_CANT: ("%s needs to update the card in the Card Manager" % n, "%s needs to update the card" % n),
                G_SILENT: ("No answer from %s" % n,),
                G_PING: ("%s: %d ms, the limit is %d" % (n, self.too_far(r, hid), r.ping_max),),
                G_RAM4: ("%s needs the 4 MB cartridge" % n,),
                G_NO_HOST: self.own_line(r, G_SILENT) if to_host else ("No answer from " + host,),     # not that member's fault
                G_OLD_HOST: _old_lines(host),
                G_OLD: _old_lines(n)}[G_BEHIND if why == G_NO_STAMP else why]))
        said = list(dict.fromkeys(said))                # what is the host's fault is said once
        return self._fit("; ".join(x for x, _ in said), "; ".join(x for _, x in said), "%d players can't play" % len(gates))

    def status_bits(self, r, hid):
        """W_CANT_START and W_UPDATE for a member's ROOM row."""
        rows = self.rows(r.game)
        if not rows:
            return W_CANT_START if self.lacks(r, hid) else 0
        row = self.row(r.game, self.pick_of(hid, r.game)[1])
        return (W_CANT_START if self.gate(r, hid) > 0 else 0) | (W_UPDATE if row and row[3] != "newest" else 0)

    def send(self, now, to=None, again=False):
        """Our pick for our room's game to every helper that may judge by it; again: whether or not it was just sent."""
        r = self.L.rooms.room()
        if r is None or not self.rows(r.game):
            return
        what = (r.game, self.my_pick(r.game))
        for p in ([to] if to else self.L.peers.values()):
            if p.state == "linked" and p.sess and p.ver >= ROOMS_HELPER_VERSION and (
                    again or p.pick_sent is None or p.pick_sent[0] != what or now - p.pick_sent[1] >= DISC_RESEND_S):
                self.L._send(D_PICK, self._pack(*what), p)
                p.pick_sent = (what, now)


