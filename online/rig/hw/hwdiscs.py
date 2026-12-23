#!/usr/bin/env python3
"""The session's online discs, made and checked on this PC before a card is asked for. Nothing is fetched or published.

  python3 hwdiscs.py --feed FEED --images DIR [--images DIR ...] --out OUT
                     [--tools TREE] [--only TITLE ...] [--all] [--expect N] [--allow-no-stamp]

FEED is a folder with a game feed in it: games.json and patches/<disc>.bps, as online/aether/ is in the checkout that
built the discs. DIR holds the player's own retail images (Redump .cue with its .bin files, in any folders below it;
only read). OUT is a folder on a fixed disk of this PC, never a card: a removable or network drive, a folder on or
inside a card's folders (or a copy of them), a synced folder, and a folder among the inputs are all refused.

The games: the feed's entries at its newest disc layout (aether_compat equal to the feed's min_card_manager), whether
the feed offers them yet or not; --all takes every entry, --only the named ones (a title as people see it, any case,
with or without " (Aether)"). --expect N fails the run unless exactly N discs are ready.

For each game, in the feed's order:
  1. the image: a .cue whose every track has the size and the md5 the feed lists for the retail disc. None that is
     this game at all: MISSING IMAGE. One that is this game (the retail disc's product code, or the dump's name) but
     not the listed dump: WRONG IMAGE, with the first track that differs.
  2. the disc: the feed's patch (its sha256 the feed's) applied to Track 01 with the project's own BPS reader
     (online/tools/mkaether.py apply, which checks the source, the patch and the result), every other track copied from
     the image, a .cue naming them: the steps and the names of the Card Manager's "Make Aether Online discs"
     (OnlinePatcher.PrepareAsync and WriteDisc): <name>/<name>.cue and "<name> (Track NN).bin", <name> the feed's
     display_name. Made in OUT/.making, never beside the image.
  3. the check, read back from the files: exactly the .cue and the files it names; Track 01's md5 is the feed's
     target.track01_md5; every other track is the retail one; and, for a disc on our own boot files, the disc's own
     reader (online/tools/roomdisc.py check_disc) accepts it, the match id in its game data is the feed's match_id and
     it carries its ids stamp (--allow-no-stamp: a disc built before the stamp passes without one).
     Anything else: BUILD FAILED, and the disc is removed.
A disc already in OUT that still passes step 3 is kept as it is. One that does not is made again, and replaced only
by a disc that has passed, and only when this tool put it there (OUT/.hwdiscs-made.json keeps the names): any other
folder of that name is left alone.

One line a game: READY, MISSING IMAGE, WRONG IMAGE or BUILD FAILED, its title, and why. The last line is
"ALL READY: N of N discs, in OUT" (exit 0) or "NOT READY: ..." (exit 1); "REFUSED: ..." (exit 2) when nothing was tried.

OUT then holds, and the card visit tool copies from it:
  AetherOnlineGames/<name>/...   one folder a ready disc, to go to the card's /AetherOnlineGames/ under the same name
  feed.json                      the feed's games.json, byte for byte (the card's lists are rebuilt against it)
  hwdiscs.json                   the manifest, UTF-8, LF:
    {"format": 1, "card_folder": "AetherOnlineGames", "feed": {"file": "feed.json", "md5": HEX},
     "selected": N, "ready": N,
     "games": [{"title": "<name>", "disc": "<the feed's key>", "id": "<match id, 8 hex>", "version": "v0.N",
                "status": "READY" | "MISSING IMAGE" | "WRONG IMAGE" | "BUILD FAILED",
                "why": "...",                     only when not READY; the keys below only when READY
                "folder": "AetherOnlineGames/<name>",              relative to OUT, '/' separated
                "stamp": true | false | null,     the ids stamp is on the disc; null: an older layout, no id read
                "files": [{"name": "...", "size": N, "md5": HEX}, ...]}]}       the .cue first, then the tracks in order
  A game's files are all the files of its folder: a copy is right when the card's folder holds exactly these names
  with these sizes and md5s. read_manifest(OUT) reads and checks the form; check_manifest(OUT) compares it with OUT.

It never writes a save, never reads a card, and makes a disc only from the retail image. TREE (default: the checkout
FEED is in, else this one) gives the readers: online/tools/mkaether.py, roomdisc.py, mkdisc.py and
tools/omsat/sourceimage.py. This file is Python 3.7+, standard library only; those readers need Python 3.8."""

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import sys
from pathlib import Path

CARD_FOLDER, MANIFEST, FEED_COPY, MAKING = "AetherOnlineGames", "hwdiscs.json", "feed.json", ".making"
MADE = ".hwdiscs-made.json"     # the folder names this tool put in OUT, lower case: the only ones it may replace
READY, MISSING, WRONG, FAILED = "READY", "MISSING IMAGE", "WRONG IMAGE", "BUILD FAILED"
OWN_BOOT = 2                    # aether_compat of a disc on our own boot files (mkaether.py FEED_COMPAT)
CARD_MARKS = (("aether", "GAMES.DB"), ("autoboot.iso",), ("menu.bin",))     # a card's root, or a copy of one
ILLEGAL = ':?*/\\"<>|'
SPARE = 64 << 20                # room asked for beyond the discs themselves


class Problem(Exception):
    pass


# --- the project's own readers ----------------------------------------------------------------------------------------

class Tools:
    """The readers of one checkout, loaded without writing anything into it."""

    def __init__(self, tree):
        self.tree = Path(tree).resolve()
        sys.dont_write_bytecode = True
        for p in (self.tree / "tools", self.tree / "online" / "tools"):
            if str(p) not in sys.path:
                sys.path.insert(0, str(p))
        try:
            import mkaether
            from omsat import sourceimage
        except (ImportError, SyntaxError) as e:         # SyntaxError: the readers need Python 3.8
            raise Problem("%s has no disc tools this Python can load (%s)" % (self.tree, e))
        self.mkaether, self.sourceimage = mkaether, sourceimage
        try:
            import mkdisc
            import roomdisc
            self.mkdisc, self.roomdisc = mkdisc, roomdisc
        except ImportError:
            self.mkdisc = self.roomdisc = None          # an older checkout: it cannot read a disc on our own boot files
        for m in (mkaether, sourceimage, self.roomdisc):
            if m is not None and not inside(Path(m.__file__), self.tree):
                raise Problem("the disc tools of another checkout are already loaded (%s)" % m.__file__)

    def ids(self, track1):
        """(match id as 8 hex, the ids stamp is there) of a disc on our own boot files; Problem when its own reader
        refuses it."""
        if self.roomdisc is None:
            raise Problem("%s cannot read this disc's ids (no roomdisc.py): give --tools the checkout that built the "
                          "discs" % self.tree)
        try:
            track = self.mkdisc.Track(str(track1))
            self.roomdisc.check_disc(track)
            room = self.roomdisc.read_room(track)
            stamp = self.roomdisc.parse_stamp(self.roomdisc.read_stamp(track) or b"")
        except SystemExit as e:
            raise Problem(str(e))
        match_id = struct.unpack_from(">I", room.data, 8)[0]
        if stamp is not None and stamp.match_id != match_id:
            raise Problem("the stamp's match id is %08X, the game data's %08X" % (stamp.match_id, match_id))
        return "%08X" % match_id, stamp is not None


def tools_for(feed):
    """The checkout a feed folder is in (<tree>/online/aether), else this file's own."""
    tree = Path(feed).resolve().parent.parent
    return tree if (tree / "online" / "tools" / "mkaether.py").is_file() else Path(__file__).resolve().parents[3]


# --- small things -----------------------------------------------------------------------------------------------------

def inside(p, d):
    """p is d or below it."""
    p, d = (os.path.normcase(str(Path(x).resolve())) for x in (p, d))
    try:
        return os.path.commonpath([p, d]) == d
    except ValueError:                                  # two drives
        return False


def file_md5(path, offset=0, length=None):
    h = hashlib.md5()
    with open(str(path), "rb") as f:
        f.seek(offset)
        left = os.path.getsize(str(path)) - offset if length is None else length
        while left > 0:
            b = f.read(min(1 << 20, left))
            if not b:
                break
            h.update(b)
            left -= len(b)
    return h.hexdigest()


def card_name(game):
    """The game's folder and file name on a card, as the Card Manager's OnlineNames.For makes it."""
    name = game.get("display_name") or re.sub(r"\b\d+P\b", " ", game["title"], flags=re.I).strip() + " (Aether)"
    name = "".join(" " if c < " " or c in ILLEGAL else c for c in name)
    return re.sub(r"\s+", " ", name).strip().rstrip(". ")


def plain(name):
    return re.sub(r"\s*\(aether\)$", "", name.strip().lower())


def drive_kind(path):
    """"fixed", "removable" or "other" (a network, optical or RAM drive, or one that cannot be told) for a path."""
    path = os.path.abspath(str(path))
    if sys.platform == "win32":
        import ctypes
        kind = ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(path)[0] + "\\")
        return {2: "removable", 3: "fixed"}.get(kind, "other")
    return "removable" if re.match(r"/(media|mnt|Volumes|run/media)(/|$)", path) else "fixed"


def free_bytes(path):
    p = Path(path).resolve()
    while not p.is_dir():
        p = p.parent
    return shutil.disk_usage(str(p)).free


def refusal(out, feed, images, kind=drive_kind):
    """Why OUT may not be written to, or None."""
    out = Path(os.path.abspath(str(out)))
    k = kind(out)
    if k != "fixed":
        return "%s is on a %s drive: the discs are made on a fixed disk of this PC, never on a card" % (
            out, "removable" if k == "removable" else "network, optical or unknown")
    for p in [out] + list(out.parents):
        if any(p.joinpath(*m).is_file() for m in CARD_MARKS):
            return "%s is on or inside a card's folders (%s holds a card, or a copy of one)" % (out, p)
        if p.name.lower().startswith("onedrive"):
            return "%s is in a synced folder" % out
    for d in [feed] + list(images):
        if inside(out, d) or inside(d, out):
            return "%s and %s are inside one another: the inputs are only read" % (out, d)
    if out.exists() and not out.is_dir():
        return "%s is a file" % out
    return None


# --- the feed ---------------------------------------------------------------------------------------------------------

def load_feed(feed):
    """(the feed's bytes, its document) with every entry checked for what this tool reads; Problem otherwise."""
    path = Path(feed) / "games.json"
    try:
        raw = path.read_bytes()
        doc = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as e:
        raise Problem("%s does not read (%s)" % (path, e))
    if not isinstance(doc, dict) or doc.get("format") != 1 or not isinstance(doc.get("games"), list):
        raise Problem("%s is not a format 1 feed" % path)
    names = set()
    for g in doc["games"]:
        try:
            disc, tracks, target = g["disc"], g["source"]["tracks"], g["target"]
            ok = re.match(r"^[A-Z0-9]{2,12}$", disc) and re.match(r"^[0-9A-F]{8}$", g["match_id"]) \
                and target["bps"] == "patches/%s.bps" % disc and re.match(r"^[0-9a-f]{64}$", target["bps_sha256"]) \
                and re.match(r"^[0-9a-f]{32}$", target["track01_md5"]) and tracks and tracks[0]["track"] == 1 \
                and all(re.match(r"^[0-9a-f]{32}$", t["md5"]) and t["size"] > 0 for t in tracks) \
                and isinstance(g["title"], str) and isinstance(g["source"]["release"], str)
        except (KeyError, TypeError, IndexError):
            ok = False
        if not ok:
            raise Problem("%s: an entry does not read (%s)" % (path,
                                                               g.get("disc", "?") if isinstance(g, dict) else "?"))
        if card_name(g).lower() in names:
            raise Problem("%s: two games are called %s" % (path, card_name(g)))
        names.add(card_name(g).lower())
    return raw, doc


def select(doc, only=(), every=False):
    """The entries to make: the feed's newest layout's, every one, or the named ones (Problem for a name it lacks)."""
    games = doc["games"]
    if only:
        out = []
        for q in only:
            hit = [g for g in games if plain(q) in (plain(card_name(g)), plain(g["title"]), g["disc"].lower())]
            if not hit:
                raise Problem("no game on the feed is called %s" % q)
            out += [g for g in hit if g not in out]
        return [g for g in games if g in out]
    need = doc.get("min_card_manager")
    return [g for g in games if every or not isinstance(need, int) or g.get("aether_compat") == need]


# --- the images -------------------------------------------------------------------------------------------------------

class Image:
    def __init__(self, image):
        self.image, self.path, self._md5 = image, Path(image.path), {}

    def product(self):
        try:
            with open(str(self.image.track1.file), "rb") as f:
                f.seek(self.image.track1.offset + 16 + 0x20)
                return f.read(10).decode("ascii", "replace").strip()
        except OSError:
            return ""

    def md5(self, i):
        if i not in self._md5:
            t = self.image.tracks[i]
            self._md5[i] = file_md5(t.file, t.offset, t.length)
        return self._md5[i]


def find_images(dirs, tools):
    """Every .cue below the folders that reads as a disc in raw sectors (hidden folders are passed by)."""
    out = []
    for d in dirs:
        for dp, dns, fns in os.walk(str(d)):
            dns[:] = sorted(n for n in dns if not n.startswith("."))
            for f in sorted(fns):
                if f.lower().endswith(".cue"):
                    img = tools.sourceimage.open_image(Path(dp, f))
                    if img is not None and not img.track1.iso:
                        out.append(Image(img))
    return out


def difference(im, tracks):
    """Why an image is not the retail disc the feed lists (the first track that differs), or None: it is."""
    mine = im.image.tracks
    if len(mine) != len(tracks):
        return "it has %d tracks, the retail disc %d" % (len(mine), len(tracks))
    for t, want in zip(mine, tracks):
        if t.no != want["track"] or t.length != want["size"]:
            return "Track %02d is %d bytes, the retail one %d" % (want["track"], t.length, want["size"])
    for i, want in enumerate(tracks):
        if im.md5(i) != want["md5"]:
            return "Track %02d is not the retail one (md5 %s, not %s)" % (want["track"], im.md5(i), want["md5"])
    return None


def match(game, images):
    """(the image that is the game's retail disc, None), else (None, why the nearest one is not; None: no image)."""
    src, near = game["source"], None
    for im in images:
        # this game's disc: its product code or its dump's name; Track 01's size only for an entry with no code
        same = im.path.stem.lower() == src["release"].lower() or (
            im.product() == src["product"] if src.get("product")
            else im.image.track1.length == src["tracks"][0]["size"])
        if not same:
            continue
        why = difference(im, src["tracks"])
        if why is None:
            return im, None
        near = near or "%s: %s" % (im.path.name, why)
    return None, near


# --- one disc ---------------------------------------------------------------------------------------------------------

def make_disc(tools, game, image, patch, folder, name):
    """The disc in a new folder, as the Card Manager makes it: Track 01 patched, every other track the image's own."""
    target = tools.mkaether.apply(image.read_track1(), patch)
    track1, names = "%s (Track 01).bin" % name, {}
    for t in image.tracks[1:]:
        binary = t.file_type.upper() == "BINARY"
        if not binary and not t.whole_file:
            raise Problem("%s (%s) holds several tracks" % (t.file.name, t.file_type))
        names[t.no] = "%s (Track %02d)%s" % (name, t.no, ".bin" if binary else t.file.suffix)
    os.makedirs(str(folder))
    Path(folder, track1).write_bytes(target)
    for t in image.tracks[1:]:
        with open(str(t.file), "rb") as f, open(str(Path(folder, names[t.no])), "wb") as o:
            f.seek(t.offset)
            left = t.length
            while left > 0:
                b = f.read(min(1 << 20, left))
                if not b:
                    raise Problem("%s is shorter than its cue says" % t.file.name)
                o.write(b)
                left -= len(b)
    Path(folder, name + ".cue").write_bytes(image.made_cue(track1, names).encode("latin-1"))


def verify(game, folder, name, ids, allow_no_stamp=False):
    """(the folder's files for the manifest, the stamp's state), read back from the folder; Problem when the disc is
    not the one the feed lists."""
    folder, tracks = Path(folder), game["source"]["tracks"]
    cue = folder / (name + ".cue")
    if not cue.is_file():
        raise Problem("no %s" % cue.name)
    named = re.findall(r'^\s*FILE\s+"([^"]+)"', cue.read_bytes().decode("latin-1"), re.M | re.I)
    there = sorted(p.name for p in folder.iterdir())
    if sorted(named + [cue.name]) != there:
        odd = sorted(set(there) ^ set(named + [cue.name]))
        raise Problem("the folder is not the .cue and the files it names (%s)" % ", ".join(odd or there))
    if len(named) != len(tracks) or named[0] != "%s (Track 01).bin" % name:
        raise Problem("the .cue names %d files, the disc has %d tracks" % (len(named), len(tracks)))
    files = [{"name": n, "size": (folder / n).stat().st_size, "md5": file_md5(folder / n)} for n in [cue.name] + named]
    if files[1]["md5"] != game["target"]["track01_md5"]:
        raise Problem("Track 01 is not the feed's (md5 %s, not %s)" % (files[1]["md5"], game["target"]["track01_md5"]))
    for f, want in zip(files[2:], tracks[1:]):
        if (f["size"], f["md5"]) != (want["size"], want["md5"]):
            raise Problem("Track %02d is not the retail one (md5 %s, not %s)" % (want["track"], f["md5"], want["md5"]))
    if game.get("aether_compat", 1) < OWN_BOOT:
        return files, None                              # an older layout: its id is not read here
    match_id, stamp = ids(folder / named[0])
    if match_id != game["match_id"]:
        raise Problem("its match id is %s, the feed's %s" % (match_id, game["match_id"]))
    if not stamp and not allow_no_stamp:
        raise Problem("it has no ids stamp")
    return files, bool(stamp)


def one(game, images, feed, out, maker, ids, allow_no_stamp, ours=()):
    """The manifest entry of one game, its disc made, kept or refused. `ours`: the folder names this tool put in OUT;
    only such a folder is ever replaced, and only by a disc that has passed its check."""
    name = card_name(game)
    e = {"title": name, "disc": game["disc"], "id": game["match_id"], "version": game.get("version", "")}
    final, making = out / CARD_FOLDER / name, out / MAKING / name

    def ready(files, stamp):
        e.update(status=READY, folder="%s/%s" % (CARD_FOLDER, name), stamp=stamp, files=files)
        return e

    def no(status, why):
        e.update(status=status, why=why)
        return e
    if final.is_dir():
        try:
            return ready(*verify(game, final, name, ids, allow_no_stamp))
        except (Problem, OSError) as x:
            if name.lower() not in ours:
                return no(FAILED, "a folder of this name is in %s and is not a disc this tool listed (%s): "
                                  "nothing was changed" % (CARD_FOLDER, x))
    im, near = match(game, images)
    if im is None:
        return no(WRONG, near) if near else no(MISSING, "no image of %s was found" % game["source"]["release"])
    try:
        patch = (Path(feed) / game["target"]["bps"]).read_bytes()
    except OSError as x:
        return no(FAILED, "the feed's patch does not read (%s)" % x)
    if hashlib.sha256(patch).hexdigest() != game["target"]["bps_sha256"]:
        return no(FAILED, "the patch's sha256 is not the feed's")
    if making.exists():
        shutil.rmtree(str(making))
    try:
        os.makedirs(str(making.parent), exist_ok=True)
        maker(game, im.image, patch, making, name)
    except (Exception, SystemExit) as x:
        shutil.rmtree(str(making), ignore_errors=True)
        return no(FAILED, "the disc was not made: %s" % x)
    try:
        files, stamp = verify(game, making, name, ids, allow_no_stamp)
    except (Problem, OSError) as x:
        shutil.rmtree(str(making), ignore_errors=True)
        return no(FAILED, "the made disc is not the feed's: %s" % x)
    os.makedirs(str(final.parent), exist_ok=True)
    if final.is_dir():
        shutil.rmtree(str(final))                       # our own earlier disc, which no longer passes: replaced
    os.replace(str(making), str(final))
    return ready(files, stamp)


# --- the manifest -----------------------------------------------------------------------------------------------------

def write_file(path, data):
    tmp = Path(str(path) + ".tmp")
    tmp.write_bytes(data)
    os.replace(str(tmp), str(path))


def read_manifest(out):
    """OUT's manifest; Problem when it is not there or not of the form the docstring gives."""
    path = Path(out) / MANIFEST
    try:
        m = json.loads(path.read_bytes().decode("utf-8"))
        ok = m["format"] == 1 and m["card_folder"] == CARD_FOLDER and isinstance(m["games"], list) \
            and m["ready"] == sum(g["status"] == READY for g in m["games"]) and m["selected"] == len(m["games"]) \
            and set(m["feed"]) == {"file", "md5"}
        for g in m["games"]:
            ok = ok and all(isinstance(g[k], str) for k in ("title", "disc", "id", "version")) \
                and g["status"] in (READY, MISSING, WRONG, FAILED)
            if g["status"] == READY:
                ok = ok and g["folder"] == "%s/%s" % (CARD_FOLDER, g["title"]) and g["stamp"] in (True, False, None) \
                    and len(g["files"]) >= 2 and all(isinstance(f["name"], str) and isinstance(f["size"], int)
                                                     and re.match(r"^[0-9a-f]{32}$", f["md5"]) for f in g["files"])
            else:
                ok = ok and isinstance(g["why"], str) and "files" not in g
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Problem("%s does not read (%s)" % (path, e))
    if not ok:
        raise Problem("%s is not a manifest of this tool" % path)
    return m


def check_manifest(out):
    """What in OUT is not as its manifest says, one line each; empty when a copy of OUT's discs is safe to make."""
    out = Path(out)
    m, bad = read_manifest(out), []
    feed = out / m["feed"]["file"]
    if not feed.is_file() or file_md5(feed) != m["feed"]["md5"]:
        bad.append("%s is not the feed the discs were made from" % m["feed"]["file"])
    listed = set()
    for g in m["games"]:
        if g["status"] != READY:
            continue
        listed.add(g["title"].lower())
        folder = out.joinpath(*g["folder"].split("/"))
        there = {p.name: p for p in folder.iterdir()} if folder.is_dir() else {}
        for f in g["files"]:
            p = there.pop(f["name"], None)
            if p is None:
                bad.append("%s: %s is missing" % (g["title"], f["name"]))
            elif (p.stat().st_size, file_md5(p)) != (f["size"], f["md5"]):
                bad.append("%s: %s is not the listed file" % (g["title"], f["name"]))
        bad += ["%s: %s is not on the list" % (g["title"], n) for n in sorted(there)]
    discs = out / CARD_FOLDER
    for p in sorted(discs.iterdir()) if discs.is_dir() else []:
        if p.name.lower() not in listed:
            bad.append("%s is in %s but not on the list: it is not to be copied" % (p.name, CARD_FOLDER))
    return bad


# --- the run ----------------------------------------------------------------------------------------------------------

def run(feed, images, out, tools=None, maker=None, ids=None, only=(), every=False, expect=None, allow_no_stamp=False,
        say=print, drive_kind=drive_kind, free=free_bytes):
    """Exit code 0 (every chosen disc ready), 1 (not), 2 (refused: nothing was tried)."""
    feed, out, images = Path(feed), Path(os.path.abspath(str(out))), [Path(d) for d in images]

    def refused(why):
        say("REFUSED: %s" % why)
        return 2
    try:
        for d in [feed] + images:
            if not d.is_dir():
                raise Problem("%s is not a folder" % d)
        why = refusal(out, feed, images, drive_kind)
        if why:
            raise Problem(why)
        raw, doc = load_feed(feed)
        games = select(doc, only, every)
        if not games:
            raise Problem("the feed has no game to make")
        tools = tools or Tools(tools_for(feed))
        if ids is None and tools.roomdisc is None and any(g.get("aether_compat", 1) >= OWN_BOOT for g in games):
            raise Problem("%s cannot read these discs' ids (no roomdisc.py): give --tools the checkout that built them"
                          % tools.tree)
        need = sum(t["size"] for g in games for t in g["source"]["tracks"]) + SPARE
        if free(out) < need:
            raise Problem("%s has %d MB free, the discs need %d MB" % (out, free(out) >> 20, need >> 20))
    except Problem as e:
        return refused(str(e))
    maker = maker or (lambda *a: make_disc(tools, *a))
    ids = ids or tools.ids
    os.makedirs(str(out), exist_ok=True)
    try:
        ours = set(json.loads((out / MADE).read_bytes().decode("utf-8")))
    except (OSError, ValueError, TypeError):
        ours = set()
    write_file(out / FEED_COPY, raw)
    found = find_images(images, tools)
    entries = []
    for g in games:
        e = one(g, found, feed, out, maker, ids, allow_no_stamp, ours)
        if e["status"] == READY and e["title"].lower() not in ours:
            ours.add(e["title"].lower())
            write_file(out / MADE, (json.dumps(sorted(ours)) + "\n").encode("utf-8"))
        entries.append(e)
        tail = "%s %s, %d files" % (e["id"], e["version"], len(e["files"])) if e["status"] == READY else e["why"]
        say("%-13s  %s  %s" % (e["status"], e["title"], tail))
    try:
        os.rmdir(str(out / MAKING))
    except OSError:
        pass
    ready = sum(e["status"] == READY for e in entries)
    m = {"format": 1, "card_folder": CARD_FOLDER, "feed": {"file": FEED_COPY, "md5": hashlib.md5(raw).hexdigest()},
         "selected": len(entries), "ready": ready, "games": entries}
    write_file(out / MANIFEST, (json.dumps(m, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    if ready == len(entries) and expect in (None, ready):
        say("ALL READY: %d of %d discs, in %s" % (ready, len(entries), out))
        return 0
    if ready == len(entries):
        say("NOT READY: %d of %d discs ready, but %d were expected" % (ready, len(entries), expect))
        return 1
    counts = ["%d %s" % (n, s.lower()) for s in (MISSING, WRONG, FAILED)
              for n in [sum(e["status"] == s for e in entries)] if n]
    say("NOT READY: %d of %d discs ready; %s" % (ready, len(entries), ", ".join(counts)))
    return 1


def main(argv=None, say=print, tools=None, ids=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--feed", required=True, help="the folder with games.json and patches/")
    ap.add_argument("--images", required=True, action="append", help="a folder with the retail images (repeatable)")
    ap.add_argument("--out", required=True, help="a folder on this PC's fixed disk for the made discs")
    ap.add_argument("--tools", help="the checkout whose disc tools are used (default: the feed's, else this one)")
    ap.add_argument("--only", action="append", default=[], help="a game's title (repeatable)")
    ap.add_argument("--all", action="store_true", help="every entry of the feed, the older layout's too")
    ap.add_argument("--expect", type=int, help="the number of discs that must be ready")
    ap.add_argument("--allow-no-stamp", action="store_true", help="pass a disc that has no ids stamp")
    a = ap.parse_args(argv)
    sys.dont_write_bytecode = True
    try:
        tools = tools or (Tools(a.tools) if a.tools else None)
    except Problem as e:
        say("REFUSED: %s" % e)
        return 2
    return run(a.feed, a.images, a.out, tools=tools, ids=ids, only=a.only, every=a.all, expect=a.expect,
               allow_no_stamp=a.allow_no_stamp, say=say)


if __name__ == "__main__":
    sys.exit(main())
