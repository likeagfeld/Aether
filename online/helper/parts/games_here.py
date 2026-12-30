class GameShelf:
    """The switchboard discs in the `online` folder of each Saturn games location (or the folders given), read in
    the background and kept by match id."""

    def __init__(self, folders=None, roots=None, clock=time.monotonic, depth=4, cache=None):
        self.roots = list(SATURN_ROOTS if roots is None else roots)
        self.folders = list(folders) if folders is not None else None     # None: the online folders found
        self.online_dirs = []
        self.clock, self.depth, self.cache = clock, depth, cache
        self.games = []                 # [{"id", "title", "cue", "mtime"}] in title order
        self.lobby = None               # the lobby disc's cue, if one is in an online folder
        self.gen = 0
        self.busy = False
        self.scanned = None
        self.lock = threading.Lock()
        self._seen = {}                 # cue -> (bin size, bin mtime, read_disc result)
        try:
            with open(cache) as f:      # the last scan's list, served until this scan ends
                self.games = [g for g in json.load(f) if os.path.isfile(g["cue"])]
        except (OSError, TypeError, ValueError, KeyError):
            pass

    def searched(self):
        return self.folders if self.folders is not None else self.online_dirs

    def plain(self):
        """No folder to read: a Saturn whose discs we cannot see (a DreamPi)."""
        return not self.searched()

    def _find_online(self):
        out = []
        for r in self.roots:
            try:
                names = sorted(os.listdir(r))
            except OSError:
                continue
            out += [os.path.join(r, n) for n in names
                    if n.lower() in ONLINE_FOLDERS and os.path.isdir(os.path.join(r, n))]
        return out

    def _cues(self, top):
        base = top.rstrip(os.sep).count(os.sep)
        for d, dirs, files in os.walk(top):
            dirs[:] = sorted(x for x in dirs if not x.startswith("."))
            if d.rstrip(os.sep).count(os.sep) - base >= self.depth:
                dirs[:] = []
            for f in sorted(files):
                if f.lower().endswith(".cue") and not f.startswith("."):
                    yield os.path.join(d, f)

    def scan(self):
        found, seen, lobby, best = {}, {}, None, 0
        if self.folders is None:
            self.online_dirs = self._find_online()
        for top in self.searched():
            for cue in self._cues(top):
                b = _cue_track1(cue)
                try:
                    st = os.stat(b) if b else None
                except OSError:
                    st = None
                if st is None:
                    continue
                key = (st.st_size, st.st_mtime)
                old = self._seen.get(cue)
                got, lob = old[2:] if old and old[:2] == key else (read_disc_ids(cue), None)
                if lob is None:
                    lob = 0 if got else lobby_disc(cue)
                seen[cue] = key + (got, lob)
                if lob > best:
                    lobby, best = cue, lob
                if got and (got[0] not in found or st.st_mtime > found[got[0]]["mtime"]):
                    found[got[0]] = {"id": got[0], "title": got[1].upper()[:TITLE_MAX] or
                                     "GAME %08X" % got[0], "cue": cue, "mtime": st.st_mtime, "disc": list(got[2:])}
        games = sorted(found.values(), key=lambda g: (g["title"], g["id"]))
        with self.lock:
            self._seen = seen
            self.lobby = lobby
            if [(g["id"], g["title"], g["cue"]) for g in games] != [(g["id"], g["title"], g["cue"]) for g in self.games]:
                self.gen = (self.gen + 1) & 0xFF
            self.games = games          # a disc updated in place changes only its ids
            self.scanned = self.clock()
        if self.cache:
            try:
                with open(self.cache + ".tmp", "w") as f:
                    json.dump(games, f)
                os.replace(self.cache + ".tmp", self.cache)
            except OSError as e:
                log.warning("games cache %s: %s", self.cache, e)
        log.info("games: %d switchboard disc%s in %s%s", len(games), "" if len(games) == 1 else "s",
                 ", ".join(self.searched()) or "(no games folder)",
                 "".join("\n  %08X %s: %s" % (g["id"], g["title"], g["cue"]) for g in games) +
                 ("\n  the lobby disc: %s" % lobby if lobby else ""))
        return games

    def scan_async(self):
        if self.folders == []:
            return
        with self.lock:
            if self.busy:
                return
            self.busy = True

        def run():
            try:
                self.scan()
            except Exception:
                log.exception("games scan")
            finally:
                with self.lock:
                    self.busy = False
        threading.Thread(target=run, daemon=True).start()

    def refresh(self):
        if self.folders == []:
            return
        if self.scanned is None or self.clock() - self.scanned > GAMES_RESCAN_S:
            self.scan_async()

    def find(self, game):
        with self.lock:
            return next((g for g in self.games if g["id"] == game), None)

    def disc_now(self, game):
        """(files, whole) of that game's disc file as it is now: read again only when the file changed since the scan.
        (0, 0): it has none; None: no such disc, or it cannot be read."""
        g = self.find(game)
        b = _cue_track1(g["cue"]) if g else None
        try:
            st = os.stat(b) if b else None
        except OSError:
            st = None
        if st is None:
            return None
        key, old = (st.st_size, st.st_mtime), self._seen.get(g["cue"])
        got = old[2] if old and old[:2] == key else read_disc_ids(g["cue"])
        return tuple(got[2:]) if got and got[0] == game else (0, 0)

    def listing(self):
        with self.lock:
            return [(g["id"], g["title"]) for g in self.games]

    def page(self, start, rows=None, gen=None, busy=None):
        """GAMES body: gen, flags, total, start, n, then n x {game u32, flags u8, title len+bytes}. rows: (id, flags,
        title) to page instead of our own list."""
        with self.lock:
            games, busy = list(self.games), self.busy if busy is None else busy
            gen = self.gen if gen is None else gen
        if rows is None:
            rows = [(g["id"], GAME_HERE, g["title"]) for g in games]
        out, n = b"", 0
        for gid, fl, title in rows[start:]:
            row = struct.pack(">IB", gid, fl) + _pack_str(title, TITLE_MAX)
            if 5 + len(out) + len(row) > MAX_LEN - 2:
                break
            out += row
            n += 1
        return bytes([gen & 0xFF, F_GAMES_BUSY if busy else 0, min(len(rows), 255), start, n]) + out

    def mgl_path(self, cue):
        """The cue as an MGL names it: always absolute (a relative one resolves against Main's first Saturn folder)."""
        return os.path.abspath(cue)


def pick_rows(mine, theirs):
    """The pick list for a pair: (id, flags, title), playable first. mine/theirs: {id: title}, or None for a Saturn
    whose discs nobody can see (it may own any of them)."""
    titles = {}
    for side in (theirs or {}), (mine or {}):
        titles.update(side)
    by_title = {}
    for side, d in (("mine", mine or {}), ("theirs", theirs or {})):
        for gid, t in d.items():
            by_title.setdefault((side, t), set()).add(gid)
    rows = []
    for gid, t in titles.items():
        here = mine is None or gid in mine
        there = theirs is None or gid in theirs
        fl = GAME_HERE if mine is not None and gid in mine else 0
        fl |= GAME_THEIRS if theirs is not None and gid in theirs else 0
        if here and there:
            fl |= GAME_PLAYABLE
        elif (not here and by_title.get(("mine", t))) or (not there and by_title.get(("theirs", t))):
            fl |= GAME_OTHER_VERSION
        rows.append((gid, fl, t))
    rows.sort(key=lambda r: (not r[1] & GAME_PLAYABLE, r[2], r[0]))
    return rows


class Launcher:
    """Loads a disc on a MiSTer: an MGL naming the NetLink core and the cue, then load_core on MiSTer_cmd."""

    def __init__(self, cmd=MISTER_CMD, mgl_dir=MGL_DIR, rbf=MISTER_RBF, clock=time.monotonic):
        self.cmd, self.mgl_dir, self.rbf, self.clock = cmd, mgl_dir, rbf, clock
        self.mgl = os.path.join(mgl_dir, MGL_NAME)
        self.sent_ino = self.sent_at = None

    def available(self):
        return bool(self.cmd) and os.path.exists(self.cmd)

    def write_mgl(self, path):
        esc = path.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
        text = ('<mistergamedescription>\n    <rbf>%s</rbf>\n    <file delay="5" type="s" index="0" path="%s"/>\n'
                '</mistergamedescription>\n' % (self.rbf, esc))
        tmp = self.mgl + ".tmp"
        with open(tmp, "wb") as f:           # the file name's own bytes, whatever the locale
            f.write(os.fsencode(text))
        os.replace(tmp, self.mgl)

    def loading(self):
        """From our load_core until Main, restarted for the core, has made a new MiSTer_cmd (a write before is lost)."""
        if self.sent_ino is None:
            return False
        try:
            same = os.stat(self.cmd).st_ino == self.sent_ino
        except OSError:
            same = True
        if same and self.clock() - self.sent_at < LOAD_SETTLE_S:
            return True
        self.sent_ino = None
        return False

    def load(self):
        """Never blocks: a MiSTer_cmd with no reader fails instead (ENXIO)."""
        fd = os.open(self.cmd, os.O_WRONLY | os.O_NONBLOCK | getattr(os, "O_APPEND", 0))
        try:
            ino = os.fstat(fd).st_ino
            os.write(fd, ("load_core %s\n" % self.mgl).encode())
        finally:
            os.close(fd)
        self.sent_ino, self.sent_at = ino, self.clock()


class PlayerFile:
    """The stored name, in the daemon's netlink_player.txt format: the name and a newline."""

    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            with open(self.path) as f:
                name = f.read().strip().upper()
        except (OSError, TypeError):
            return ""
        return name if NAME_RE.fullmatch(name) else ""

    def save(self, name):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            f.write(name + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)


