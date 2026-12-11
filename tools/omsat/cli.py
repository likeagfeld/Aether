"""Aether from the command line: every card action the Card Manager has, for scripts and for people who would rather
type. `python -m omsat --help` lists the commands; `python -m omsat <command> --help` explains one.

The card commands work on a card folder (a mounted SD card, or a copy of one) and write only what the Card Manager
would: /autoboot.iso and /aether/ for prepare/update; /aether/{LIBRARY.IDX,GAMES.DB,ART.PAK,ONLINE.IDX,ONLINE.MAN,ONLINE.MD5,TERMS.TXT} for
rebuild; the game folders only for gather --apply, make-online and covers import. They ask no questions.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

RELEASE_REQUIRED = ("autoboot.iso", "LAUNCHER.BIN", "VRTILES.BIN", "GAMES.DB", "jp_titles.json")   # CardPipeline.ReleaseRequired

COMMANDS = [
    ("prepare", "make a card an Aether card, or update one: build its game list and covers, then install the release"),
    ("update", "the same as prepare (Aether and its data brought up to the release, the card's own edits kept)"),
    ("rebuild", "after adding, moving or removing games: LIBRARY.IDX, GAMES.DB, ART.PAK and ONLINE.IDX again"),
    ("upgrade-db", "rewrite an old card's /aether/GAMES.DB (format version 1) as version 2, which the menu reads"),
    ("discset", "list, link or split multi-disc sets (USEREDIT.INI [DISCSETS]), then rebuild"),
    ("gather", "move online discs into their buckets (Aether Online, XBAND & NetLink, Online Homebrew)"),
    ("make-online", "make Aether Online discs from your own disc images (the games list's patches)"),
    ("online-discs", "build switchboard's kit at Aether's pin and make its online discs with its own mkonline.py"),
    ("online-idx", "write /aether/ONLINE.IDX from the card's AetherOnlineGames folder"),
    ("online-man", "write the card's ONLINE.MAN (its switchboard discs' Track 01 md5s, for switchboard's lab mode)"),
    ("covers", "export the card's covers to PNG files, import a folder of covers, or set one game's cover"),
    ("check", "validate Aether's card files (ART.PAK, GAMES.DB, LIBRARY.IDX, CHEATS.PAK, PERGAME.INI ...)"),
    ("cardbuild", "the card build on its own: LIBRARY.IDX, GAMES.DB, ART.PAK and CHEATS.PAK into a folder"),
    ("install", "the install on its own: autoboot.iso, LAUNCHER.BIN and a data folder onto a card, transactionally"),
]


def _card(p: str) -> Path:
    c = Path(p + ("/" if p.endswith(":") else ""))
    if not c.is_dir():
        raise SystemExit(f"{p}: not a folder")
    return c


def _aether(card: Path) -> Path:
    if (card / "vibemenu").is_dir() and not (card / "aether").is_dir():
        raise SystemExit(f"{card} still has the /vibemenu folder from before the Aether rename: open it once in the "
                         "Aether Card Manager (Prepare SD Card), which moves it to /aether with a backup")
    return card / "aether"


def _replace(path: Path, data: bytes) -> None:
    """Write-then-replace, so a pulled card never holds half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".omsat-new")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _online(card: Path, quiet: bool = False) -> None:
    from . import online_idx
    if quiet:
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            online_idx.main([str(card)])
    else:
        online_idx.main([str(card)])


def _summary(rep: dict) -> str:
    s = rep["scan"]
    cov = rep.get("covers", {})
    return (f"{s['denominator']}: {s['matched']} matched, {s['unmatched']} unmatched; {rep['art_entries']} art entries"
            f"{'; covers ' + json.dumps(cov) if cov else ''}; {rep.get('user_disc_sets', 0)} disc set(s) of yours, "
            f"{rep.get('match_overrides', 0)} match override(s)")


# ---------------- prepare / update ----------------

def cmd_prepare(argv) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat prepare", description=(
        "Build the card's game list, GAMES.DB and covers, then install the release's menu and files (the Card Manager's "
        "Prepare SD Card / Update card). The card's USEREDIT.INI edits, disc sets, favourites, settings, saves and "
        "cheat choices are kept; covers the card already has are kept for any game this build finds none for."))
    ap.add_argument("card")
    ap.add_argument("--release", required=True, help="the release folder (autoboot.iso, LAUNCHER.BIN, GAMES.DB ...)")
    ap.add_argument("--covers-zip", help="the Rings Cover Project zip, for covers")
    ap.add_argument("--art-cache", help="look covers up online (retrohead, libretro-thumbnails), cached here")
    ap.add_argument("--no-download", action="store_true", help="with --art-cache: use only what the cache has")
    ap.add_argument("--font", help="a Noto Sans JP .otf for the Japanese titles")
    ap.add_argument("--date", type=int, default=int(time.strftime("%Y%m%d")))
    a = ap.parse_args(argv)
    card, rel = _card(a.card), Path(a.release)
    _aether(card)
    missing = [f for f in RELEASE_REQUIRED if not (rel / f).is_file()]
    if missing:
        raise SystemExit(f"the release folder {rel} is missing: {', '.join(missing)}")
    from .cardscan import FsSource
    sid = FsSource(rel).sysid("autoboot.iso")
    if sid is None or not sid.title.startswith("AETHER"):
        raise SystemExit(f"{rel / 'autoboot.iso'} is not an Aether menu image; nothing was written")
    from . import cardbuild, dbextra
    from .artsrc import RemoteArt
    from .install import install
    jp = json.loads((rel / "jp_titles.json").read_text(encoding="utf-8"))
    remote = RemoteArt(Path(a.art_cache), download=not a.no_download) if a.art_cache else None
    with tempfile.TemporaryDirectory(prefix="omsat-prepare-") as stage:
        rep = cardbuild.build(card, (rel / "GAMES.DB").read_bytes(), jp, a.covers_zip, a.font, not a.no_download,
                              Path(stage), a.date, remote=remote, compat=True, cheats=False,
                              dat_text=cardbuild._dat_text(str(dbextra.DEFAULT_DAT), not a.no_download and remote is not None),
                              keep_art=True)
        print(_summary(rep))
        if rep["check_errors"]:
            raise SystemExit(f"the built files failed their checks, nothing was installed: {rep['check_errors']}")
        for f in ("manifest.csv", "report.json"):
            (Path(stage) / f).unlink(missing_ok=True)
        opt = lambda f: (rel / f) if (rel / f).is_file() else None
        themes = {d.name: d for d in sorted((rel / "THEMES").iterdir()) if (d / "THEME.INI").is_file()} if (rel / "THEMES").is_dir() else {}
        cheats = opt("CHEATS.PAK") or cardbuild.kaicheatsmod.PAK_PATH
        try:
            inst = install(card, rel / "autoboot.iso", rel / "LAUNCHER.BIN", Path(stage), loadbg=opt("LOADBG.BIN"),
                           music=opt("BGM.MUS"), themes=themes, vrtiles=rel / "VRTILES.BIN", cheats=cheats)
        except OSError as e:
            raise SystemExit(f"install failed: {e}")
    for w in inst.get("warnings", []):
        print(f"warning: {w}", file=sys.stderr)
    for b in inst.get("backups", []):
        print(f"backed up: {b}")
    print(f"installed: {', '.join(inst.get('copied', []))}")
    _online(card)
    return 0


# ---------------- rebuild ----------------

def rebuild(card: Path, date: int, covers_zip=None, jp_titles=None, font=None, art_cache=None, download=False,
            gamesdb: Path | None = None, online: bool = True) -> dict:
    from . import cardbuild
    from .artsrc import RemoteArt
    aether = _aether(card)
    src = Path(gamesdb) if gamesdb else aether / "GAMES.DB"
    if not src.is_file():
        raise SystemExit(f"{src} is not there: prepare the card first (python -m omsat prepare)")
    jp = json.loads(Path(jp_titles).read_text(encoding="utf-8")) if jp_titles else {}
    remote = RemoteArt(Path(art_cache), download=download) if art_cache else None
    with tempfile.TemporaryDirectory(prefix="omsat-rebuild-") as stage:
        rep = cardbuild.build(card, src.read_bytes(), jp, covers_zip, font, download, Path(stage), date, remote=remote,
                              compat=False, cheats=False, keep_art=True)
        if rep["check_errors"]:
            raise SystemExit(f"the built files failed their checks, nothing was written: {rep['check_errors']}")
        for f in ("GAMES.DB", "LIBRARY.IDX", "ART.PAK"):
            _replace(aether / f, (Path(stage) / f).read_bytes())
    if online:
        _online(card, quiet=True)
    return rep


def cmd_rebuild(argv) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat rebuild", description=(
        "After you add, move, rename or remove games on the card: rebuild /aether's LIBRARY.IDX, GAMES.DB and ART.PAK "
        "from the card as it stands (the Card Manager's Save changes), and ONLINE.IDX. Covers come from each game's "
        "BOX.TGA, the card's previous ART.PAK, and --covers-zip / --art-cache when given."))
    ap.add_argument("card")
    ap.add_argument("--covers-zip")
    ap.add_argument("--art-cache")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--jp-titles", help="jp_titles.json (a release's), for new games' Japanese titles")
    ap.add_argument("--font")
    ap.add_argument("--gamesdb", help="start from this GAMES.DB instead of the card's own (e.g. a newer release's)")
    ap.add_argument("--date", type=int, default=int(time.strftime("%Y%m%d")))
    a = ap.parse_args(argv)
    card = _card(a.card)
    rep = rebuild(card, a.date, a.covers_zip, a.jp_titles, a.font, a.art_cache, not a.no_download, a.gamesdb)
    print(_summary(rep))
    print(f"wrote {card / 'aether'}: LIBRARY.IDX, GAMES.DB, ART.PAK, ONLINE.IDX")
    return 0


# ---------------- upgrade-db ----------------

def cmd_upgrade_db(argv) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat upgrade-db", description=(
        "Rewrite /aether/GAMES.DB in format version 2 when it is version 1 (an older card's; the menu refuses it). The "
        "records, genres, aliases and build date are kept. A version-2 file is left as it is."))
    ap.add_argument("card", help="the card folder, or a GAMES.DB file")
    a = ap.parse_args(argv)
    from .check import check_bytes
    from .gamesdb import gamesdb_version, to_v2
    p = Path(a.card)
    path = p if p.is_file() else _aether(_card(a.card)) / "GAMES.DB"
    data = path.read_bytes()
    v = gamesdb_version(data)
    if v == 2:
        print(f"{path}: already format version 2")
        return 0
    new = to_v2(data)
    errs = check_bytes(new)
    if errs:
        raise SystemExit(f"{path}: the version-2 file fails its checks, nothing was written: {errs}")
    _replace(path, new)
    print(f"{path}: format version {v} -> 2 ({len(data):,} -> {len(new):,} B)")
    return 0


# ---------------- discset ----------------

def cmd_discset(argv) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat discset", description=(
        "Multi-disc sets, which the menu swaps by opening and closing the lid. Aether finds most sets from the discs' "
        "headers; here you can link discs the headers do not tag, pick which copy of a disc launches, or split a set "
        "up. Your sets are kept in /aether/USEREDIT.INI's [DISCSETS] section, as the Card Manager's disc-set editor "
        "keeps them, and the card is rebuilt after each change (--no-rebuild to skip)."))
    ap.add_argument("card")
    sub = ap.add_subparsers(dest="op", required=True)
    sub.add_parser("list", help="every set on the card: detected, and yours")
    lk = sub.add_parser("link", help="make a set: NAME then each disc as PATH=N (PATH=Na for an alternate copy)")
    lk.add_argument("name")
    lk.add_argument("discs", nargs="+", metavar="PATH=N")
    sp = sub.add_parser("split", help="keep these images out of every set, whatever their headers say")
    sp.add_argument("paths", nargs="+")
    fg = sub.add_parser("forget", help="drop your lines for these images (or a set NAME): detection decides again")
    fg.add_argument("paths", nargs="+")
    for x in (lk, sp, fg):
        x.add_argument("--no-rebuild", action="store_true", help="leave the rebuild for later")
    a = ap.parse_args(argv)
    from . import discsets
    from .cardscan import FsSource, scan
    card = _card(a.card)
    ue = _aether(card) / "USEREDIT.INI"
    text = ue.read_text(encoding="utf-8", errors="replace") if ue.is_file() else ""
    sets = discsets.parse_overrides(text)
    res = scan(FsSource(card), [], {}, 0)
    paths = {e.path for e in res.entries}
    if a.op == "list":
        items = [(e.path, res.products.get(e.path, ""), e.disc, e.disc_total) for e in res.entries]
        for n, r in enumerate(discsets.resolve(items, sets), 1):
            print(f"set {n} ({'yours' if r['user'] else 'detected'}):")
            for i, d, alt in sorted(r["members"], key=lambda m: (m[1], m[2])):
                print(f"  disc {d}{' (alternate)' if alt else ''}: {items[i][0]}")
        for s in sets:
            if s["split"]:
                print("in no set: " + ", ".join(p for p, _, _ in s["members"]))
        return 0

    def drop(ps):
        for s in sets:
            s["members"] = [m for m in s["members"] if m[0] not in ps]

    if a.op == "link":
        members = []
        for spec in a.discs:
            pth, sep, num = spec.rpartition("=")
            alt = num.endswith("a")
            if not sep or not num.rstrip("a").isdigit() or not 1 <= int(num.rstrip("a")) <= 9:
                raise SystemExit(f"{spec}: give PATH=N (N 1-9, Na for an alternate)")
            if pth not in paths:
                raise SystemExit(f"{pth}: not a game image on the card (paths are as the card scan sees them, '/' separated)")
            members.append((pth, int(num.rstrip("a")), alt))
        if len({d for _, d, _ in members}) < 2:
            raise SystemExit("a set needs at least two disc numbers")
        name = discsets.clean_name(a.name)
        drop({m[0] for m in members})
        sets[:] = [s for s in sets if s["split"] or s["name"].upper() != name.upper()]
        sets.append({"name": name, "split": False, "members": members})
    elif a.op == "split":
        for pth in a.paths:
            if pth not in paths:
                raise SystemExit(f"{pth}: not a game image on the card")
        drop(set(a.paths))
        split = next((s for s in sets if s["split"]), None)
        if split is None:
            sets.append(split := {"name": "", "split": True, "members": []})
        split["members"] += [(p, 0, False) for p in a.paths]
    else:
        names = {p.upper() for p in a.paths}
        sets[:] = [s for s in sets if s["split"] or s["name"].upper() not in names]
        drop(set(a.paths))
    sets[:] = [s for s in sets if s["members"]]
    _replace(ue, discsets.replace_section(text, discsets.write_overrides(sets)).encode("utf-8"))
    print(f"wrote {ue}")
    if not getattr(a, "no_rebuild", False):
        rep = rebuild(card, int(time.strftime("%Y%m%d")))
        print(_summary(rep))
    return 0


# ---------------- gather ----------------

def cmd_gather(argv) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat gather", description=(
        "Find the card's online discs that are not in their bucket (an Aether Online disc outside AetherOnlineGames, an "
        "XBAND or NetLink disc outside XBAND & NetLink, your own \"!_NET...\" folders) and show where each would go. "
        "--apply moves them (folders renamed, never copied; nothing moved onto an existing name), carries your "
        "favourites, recents and edits along, adds the bucket's folder art, and rebuilds the card."))
    ap.add_argument("card")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--leave", action="append", default=[], metavar="PATH", help="leave this one where it is")
    a = ap.parse_args(argv)
    from . import buckets
    card = _card(a.card)
    _aether(card)
    items = [i for i in buckets.gather(card, buckets.card_discs(card)) if i.frm not in a.leave]
    if not items:
        print("Nothing to gather: every online disc is in its bucket already.")
        return 0
    moves = []
    for i in items:
        where = buckets.folder_of(i.target)
        print(f"{'leave' if where is None else 'move '} {i.frm}{'/' if i.folder else ''} -> "
              f"{'(stays: ' + i.why + ')' if where is None else buckets._join(where, i.name)}  [{i.why}]")
        if where is not None:
            moves.append((i.frm, buckets._join(where, i.name), i.folder))
    if not a.apply:
        print(f"{len(moves)} move(s); run again with --apply to make them")
        return 0
    p = buckets.plan(card, moves)
    if not p.ok:
        raise SystemExit("nothing was moved: " + "; ".join(p.errors))
    log: list[str] = []
    buckets.execute(card, p, log)
    print("\n".join(log))
    rep = rebuild(card, int(time.strftime("%Y%m%d")))
    print(_summary(rep))
    return 0


# ---------------- make-online ----------------

def cmd_make_online(argv) -> int:
    from . import makeonline
    ap = argparse.ArgumentParser(prog="python -m omsat make-online", description=makeonline.__doc__.split("\n\n")[0])
    ap.add_argument("images", nargs="*", help="your disc images (.cue, .ccd, .iso) or folders to search")
    dst = ap.add_mutually_exclusive_group()
    dst.add_argument("--card", help="write each disc to CARD/AetherOnlineGames/ and refresh ONLINE.IDX")
    dst.add_argument("--out", help="write each disc's folder here instead")
    ap.add_argument("--list", action="store_true", help="the games and the retail disc each is made from")
    ap.add_argument("--games", type=Path, default=makeonline.GAMES, help="the Aether Online games list")
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(makeonline.listing(a.games)))
        return 0
    if not a.images or not (a.card or a.out):
        ap.error("give your images and --card CARD or --out DIR")
    if a.card:
        _aether(_card(a.card))
    return makeonline.run(a.images, Path(a.card) if a.card else None, Path(a.out) if a.out else None, a.games)


# ---------------- covers ----------------

def _tga(img) -> bytes:
    """BOX.TGA as the Card Manager writes it (TgaEncoder): type 2, 32 bpp BGRA, top-left origin."""
    img = img.convert("RGBA")
    w, h = img.size
    head = bytearray(18)
    head[2], head[12:14], head[14:16], head[16], head[17] = 2, w.to_bytes(2, "little"), h.to_bytes(2, "little"), 32, 0x28
    r, g, b, al = img.split()
    from PIL import Image
    return bytes(head) + Image.merge("RGBA", (b, g, r, al)).tobytes()


def _safe(s: str) -> str:
    o = "".join(c for c in s if c >= " " and c not in '<>:"/\\|?*').strip().rstrip(".")
    return "cover" if not o else o[:120]


def _games(card: Path):
    """(LIBRARY.IDX entries, GAMES.DB records by key, user titles by key) of a built card."""
    from .gamesdb import read_gamesdb
    from .libidx import read_libidx
    from . import useredit
    a = _aether(card)
    lib = read_libidx((a / "LIBRARY.IDX").read_bytes())
    entries = lib[0] if isinstance(lib, tuple) else lib.entries
    recs = {r.key: r for r in read_gamesdb((a / "GAMES.DB").read_bytes())[0]} if (a / "GAMES.DB").is_file() else {}
    ue = a / "USEREDIT.INI"
    titles = {k: v["title"] for k, v in useredit.parse(ue.read_text(encoding="utf-8", errors="replace")).items()
              if v.get("title")} if ue.is_file() else {}
    return entries, recs, titles


def _own_folder(card: Path, path: str) -> bool:
    from . import buckets
    d = path.rsplit("/", 1)[0] if "/" in path else ""
    if not d:
        return False
    h = card.joinpath(*d.split("/"))
    if any(x.is_dir() for x in h.iterdir()):
        return False
    imgs = [x.name for x in h.iterdir() if x.suffix.lower() in (".cue", ".iso")]
    named = set()
    for c in imgs:
        if c.lower().endswith(".cue"):
            named |= {f.upper() for f in buckets.FsSource(card).cue_files(f"{d}/{c}") if f.upper() != c.upper()}
    return len([n for n in imgs if n.upper() not in named]) == 1


def cmd_covers(argv) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat covers", description=(
        "Covers on the card. A game's cover is the BOX.TGA in its own folder (as Satiator Rings keeps it), packed into "
        "ART.PAK by the card build. export writes each game's cover as PNG (\"<name> [<code>].png\"); import matches a "
        "folder of images to the games by a [<code>] in the name, or the name equal to the product code, the file name or "
        "the folder name, and writes their BOX.TGA; set gives one game its cover. import and set rebuild the card."))
    ap.add_argument("card")
    sub = ap.add_subparsers(dest="op", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("out")
    im = sub.add_parser("import")
    im.add_argument("folder")
    st = sub.add_parser("set")
    st.add_argument("game", help="the game's image path on the card, as `discset list` shows it")
    st.add_argument("image")
    for x in (im, st):
        x.add_argument("--no-rebuild", action="store_true", help="leave the rebuild for later")
    a = ap.parse_args(argv)
    from PIL import Image
    from . import artpak
    card = _card(a.card)
    entries, recs, titles = _games(card)
    if a.op == "export":
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        art = (card / "aether" / "ART.PAK").read_bytes() if (card / "aether" / "ART.PAK").is_file() else None
        by = {(e["key"], e["disc"]): e for e in artpak.read_artpak(art)} if art else {}
        n = none = 0
        for e in entries:
            img = None
            d = e.path.rsplit("/", 1)[0] if "/" in e.path else ""
            box = card.joinpath(*d.split("/"), "BOX.TGA") if d else card / "BOX.TGA"
            if e.has_box and box.is_file():
                try:
                    img = Image.open(box).convert("RGBA")
                except OSError:
                    img = None
            if img is None and art and e.key:
                ent = by.get((e.key, e.disc)) or by.get((e.key, 0))
                if ent and ent["flags"] & artpak.F_HERO:
                    raw = artpak.get_blob(art, ent, "hero")
                    w, h = ent["hero_w"], ent["hero_h"]
                    px = []
                    for i in range(w * h):
                        v = int.from_bytes(raw[2 * i:2 * i + 2], "big")
                        px.append(((v & 31) << 3, ((v >> 5) & 31) << 3, ((v >> 10) & 31) << 3, 255 if v & 0x8000 else 0))
                    img = Image.new("RGBA", (w, h))
                    img.putdata(px)
            if img is None:
                none += 1
                continue
            title = titles.get(e.key) or (recs[e.key].title_en if e.key in recs else "") or Path(e.path).stem
            stem = _safe(title + (f" [{e.key}]" if e.key else ""))
            p, k = out / f"{stem}.png", 2
            while p.exists():
                p, k = out / f"{stem} ({k}).png", k + 1
            img.save(p)
            n += 1
        print(f"{n} cover(s) written to {out}; {none} game(s) have none")
        return 0
    writes: list[tuple[str, Path]] = []
    if a.op == "set":
        if a.game not in {e.path for e in entries}:
            raise SystemExit(f"{a.game}: not a game on the card (rebuild first if you just added it)")
        writes.append((a.game, Path(a.image)))
    else:
        def norm(s):
            return " ".join(s.upper().replace("_", " ").split())
        files = [f for f in sorted(Path(a.folder).iterdir()) if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".gif", ".webp")]
        for f in files:
            import re
            tag = re.search(r"\[([A-Za-z0-9_.\- ]{1,16})\]", f.stem)
            want = norm(tag.group(1) if tag else f.stem)
            hits = [e for e in entries if want in {norm(e.key), norm(Path(e.path).stem),
                                                    norm(e.path.rsplit("/", 2)[-2] if e.path.count("/") else "")} - {""}]
            if not hits:
                print(f"no game for {f.name}")
            for e in hits:
                writes.append((e.path, f))
    done = 0
    for path, img in writes:
        if not _own_folder(card, path):
            print(f"{path} shares its folder with other games: give it a folder of its own for a cover")
            continue
        d = path.rsplit("/", 1)[0]
        _replace(card.joinpath(*d.split("/"), "BOX.TGA"), _tga(Image.open(img)))
        print(f"BOX.TGA: {d}/ <- {img.name}")
        done += 1
    if done and not getattr(a, "no_rebuild", False):
        print(_summary(rebuild(card, int(time.strftime("%Y%m%d")))))
    return 0 if done or a.op == "import" else 1


# ---------------- check ----------------

CARD_FILES = ("GAMES.DB", "LIBRARY.IDX", "ART.PAK", "CHEATS.PAK", "VRTILES.BIN", "LOADBG.BIN", "PERGAME.INI")


def cmd_check(argv) -> int:
    """omsat.check, where a card folder (or its aether folder) stands for every Aether file in it."""
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: python -m omsat check CARD | FILE ...")
        print("  validate Aether's files (a card folder: every one in /aether)")
        return 0
    files = []
    for x in argv:
        p = Path(x + ("/" if x.endswith(":") else ""))
        if p.is_dir():
            d = p / "aether" if (p / "aether").is_dir() else p
            found = [str(d / n) for n in CARD_FILES if (d / n).is_file()]
            if not found:
                print(f"FAIL {p}: no Aether files (prepare the card first)")
                return 1
            files += found
        else:
            files.append(x)
    from . import check
    return check.main(files)


# ---------------- the rest: the modules' own CLIs ----------------

def _passthrough(mod: str):
    def run(argv) -> int:
        import importlib
        return importlib.import_module(f"omsat.{mod}").main(argv)
    return run


HANDLERS = {
    "prepare": cmd_prepare, "update": cmd_prepare, "rebuild": cmd_rebuild, "upgrade-db": cmd_upgrade_db,
    "discset": cmd_discset, "gather": cmd_gather, "make-online": cmd_make_online, "covers": cmd_covers,
    "online-idx": _passthrough("online_idx"), "online-man": _passthrough("onlineman"), "check": lambda argv: cmd_check(argv), "cardbuild": _passthrough("cardbuild"),
    "install": _passthrough("install"), "online-discs": _passthrough("sbdiscs"),
}


def usage() -> str:
    w = max(len(c) for c, _ in COMMANDS)
    lines = ["Aether command line (tools/omsat). usage: python -m omsat <command> [options]", ""]
    lines += [f"  {c:<{w}}  {h}" for c, h in COMMANDS]
    lines += ["", "python -m omsat <command> --help explains one. Card paths are folders: E:\\ or /media/you/SATIATOR."]
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(usage())
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd not in HANDLERS:
        print(f"unknown command {cmd!r}\n\n{usage()}", file=sys.stderr)
        return 2
    return HANDLERS[cmd](rest) or 0
