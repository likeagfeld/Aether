"""Write /aether/ONLINE.IDX on a card: the Aether Online discs in its AetherOnlineGames/ folder, for the menu's Create a room
list and for the helper's LOAD (menu/app/oncache.c games_load, onlink.c load_check).

Each disc is one switchboard disc (Rudger's) made by mkonline.py, kept in a folder named after its game (for example
AetherOnlineGames/Saturn Bomberman (USA)/Saturn Bomberman (USA).cue); its match id and title are
read from the payload in AETHER/SB.BIN (or the old XBAND/XBAND.BIN) with the helper's own reader (online/helper/sbhelper.py read_disc), so the
ids are the helper's. One line per disc:
    <match id, 8 hex> <seats> <min players> <per Saturn> <folder>\\t<title>[\\t<display name>[\\t<loader>]]\\n
<folder> is the disc's folder as LIBRARY.IDX writes paths (relative to the card root, '/' separated, ending '/').
Seats, minimum and players per Saturn come from the feed (omsat.aetherfeed: each offered game's title its key),
then RULES for the keys it does not have, by title (the longest key the title contains, as the helper's ROOM_GAMES;
the switchboard's games.json); a disc not listed there gets 2 / 2 / 1. A line's title is the disc's own payload title
(read_disc's, games.json's disc_title): the menu sends it to the helper as MY_GAMES and the helper matches by this title
(lockstep or relay); else the feed's retail name for the disc's match id (source.release),
else the library's name for it (_names: LIBRARY.IDX / GAMES.DB). The optional third column is what players see (the
menu's l.display, onidxscan.c om_idx_scan): the games list's name with its region removed ("Die Hard Arcade"), left out
when there is none or it equals the title. The optional fourth is the loader a room launch boots the disc with, by
title as RULES (LOADERS), written only when it is not the default JHL (the third column then empty when it has none). Every disc gets its line, whole: the menu
streams the file (onidx.c), so there is no cap on the discs or on a line's folder and title. A disc whose title is
WITHDRAWN gets none: a card that still has one (user data, never removed) loses its line on the next write.

    python -m omsat.online_idx <card root> [--dry-run] [--feed games.json]   (no --feed: the feed, online/aether's or the channel's; offline,
                                                                             the built-in RULES and the discs' own titles)

/aether/ONLINE.MAN (omsat.onlineman: the same discs' Track 01 md5s, for Rudger's lab mode) is written with it; a refused
manifest is an error here (exit 1), ONLINE.IDX still written.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

from . import onlineman

ROOT = Path(__file__).resolve().parents[2]
OUT_NAME = "ONLINE.IDX"
TERMS_NAME = "TERMS.TXT"
TERMS_SRC = ROOT / "menu" / "src" / "onterms.txt"   # byte for byte (Card Manager OnlineIndex.Terms)
FOLDER = "AetherOnlineGames"   # the card's online discs (any case)

RULES = {
    "WARCRAFT II 2P": (2, 2, 1),
    "GUNGRIFFON II 2P": (2, 2, 1),      # base game's key; the old relay rows are gone)
    "BOMBERMAN": (10, 2, 1),      # Saturn Bomberman: 2-10 players, one a Saturn (the user, 2026-12-11: R11's feed)
    "GUARDIAN HEROES": (6, 2, 1),
    "FIGHTERS MEGAMIX": (2, 2, 1),
    "DIE HARD": (2, 2, 1),
    "DEATH TANK": (7, 2, 1),
    "WINTER HEAT": (4, 2, 1),
    "BLAST CHAMBER": (4, 2, 1),
    "FIRE PRO WRESTLING S": (6, 2, 1),
    "SONIC R": (5, 2, 1),
    "STREET RACER EXTRA": (8, 2, 1),
    "SEGA RALLY CHAMP. PLUS": (4, 2, 1),
    "KERIOTOSSE": (4, 2, 1),
    "THREE DIRTY DWARVES": (3, 2, 1),
    "THREE DIRTY DWARVES 3P": (3, 2, 1),   # the 3-console port, one player each
    "KERIOTOSSE 4P": (4, 2, 1),
}

# A menu before the column reads a written one as part of the display name, so only a game that needs CWX goes
# here.
LOADERS: dict[str, str] = {}

WITHDRAWN = frozenset({"KERIOTOSSE 4P", "GUNGRIFFON II 2P", "WARCRAFT II 2P", "THREE DIRTY DWARVES 3P"})


def withdrawn(title: str) -> bool:
    return title.strip().upper() in WITHDRAWN


def _reader():
    spec = importlib.util.spec_from_file_location("sbhelper", ROOT / "online" / "helper" / "sbhelper.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.read_disc


def _ascii(t: str) -> str:
    """Printable ASCII, anything else '?' a UTF-16 unit (as the Card Manager's C# strings count them)."""
    return "".join(c if " " <= c <= "~" else "?" * (2 if ord(c) > 0xFFFF else 1) for c in t)


def _feed(games: list[dict] | None) -> tuple[dict[int, str], dict[str, tuple[int, int, int]]]:
    """(match id -> the retail name, title key -> seats) of the feed's offered games (Card Manager: OnlineGame.Name and
    OnlineGames.Rules)."""
    names: dict[int, str] = {}
    rules: dict[str, tuple[int, int, int]] = {}
    for g in games or []:
        mid, title = g.get("match_id"), g.get("title")
        rel = (g.get("source") or {}).get("release")
        if isinstance(mid, str) and re.fullmatch(r"[0-9A-Fa-f]{8}", mid) and int(mid, 16) and isinstance(rel, str) and rel.strip():
            names.setdefault(int(mid, 16), _ascii(rel))
        if isinstance(title, str) and title.strip() and all(isinstance(g.get(k), int) for k in ("seats", "min_players", "players_per_saturn")):
            rules.setdefault(title.upper(), (g["seats"], g["min_players"], g["players_per_saturn"]))
    return names, rules


_REGION = re.compile(r"( *\([^()]*\))+ *$")   # trailing "(Japan)", "(USA) (Rev 1)"


def _display(name: str) -> str:
    """A list name without its region: the third column (OnlineIndex.Display the same)."""
    return _REGION.sub("", name).strip(" ")


def _names(card: Path) -> dict[str, str]:
    from .gamesdb import read_gamesdb
    from .libidx import read_libidx
    out: dict[str, str] = {}
    try:
        a = card / "aether"
        recs, _, aliases = read_gamesdb((a / "GAMES.DB").read_bytes())
        ents = read_libidx((a / "LIBRARY.IDX").read_bytes())[0]
    except Exception:       # no built card, or files that do not read: the payload titles
        return out
    by_key: dict[str, str] = {}
    for r in recs:
        by_key.setdefault(r.key, r.title_en)
    for e in ents:
        t = e.title_override or (by_key.get(aliases.get(e.key, e.key), "") if e.key else "")
        t = _ascii(t)
        if t:
            out.setdefault(e.path.lstrip("/").lower(), t)
    return out


def entries(card: Path, feed: list[dict] | None = None) -> list[str]:
    """feed: the feed's offered games (omsat.aetherfeed.offered), or None (RULES and the discs' own titles)."""
    read_disc = _reader()
    names = _names(card)
    listed, mine = _feed(feed)
    rules = {**mine, **{k: v for k, v in RULES.items() if k not in mine}}
    online = next((p for p in card.iterdir() if p.is_dir() and p.name.lower() == FOLDER.lower()), None)
    if online is None:
        return []
    lines = []
    for cue in onlineman.cues(online):        # hidden (".") folders left out
        got = read_disc(str(cue))
        if not got:
            continue
        match_id, title = got
        if withdrawn(title):
            continue
        key = max((k for k in rules if k in title.upper()), key=len, default=None)
        seats, mn, per = rules[key] if key else (2, 2, 1)
        folder = cue.parent.relative_to(card).as_posix() + "/"
        own = title.replace("\ufffd", "?")      # a byte past ASCII: '?' (OnlineIndex.ReadDisc), as ASCII writes
        # the helper matches by this title (MY_GAMES): the payload's first, the list's display name only without one
        shown = own or listed.get(match_id) or names.get(cue.relative_to(card).as_posix().lower(), "")
        shown_as = _display(listed.get(match_id, ""))   # what players see; the column only when it differs
        tail = f"\t{shown_as}" if shown_as and shown_as != shown else ""
        lkey = max((k for k in LOADERS if k in title.upper()), key=len, default=None)
        if lkey and LOADERS[lkey] != "JHL":
            tail = (tail or "\t") + "\t" + LOADERS[lkey]
        lines.append(f"{match_id:08X} {seats} {mn} {per} {folder}\t{shown}{tail}\n")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("card", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--feed", type=Path, default=None, help="a copy of the feed (online/aether/games.json); default: the repository's or the channel's")
    ap.add_argument("--no-feed", action="store_true", help="no feed: the built-in table and the discs' own titles")
    a = ap.parse_args(argv)
    from . import aetherfeed
    doc = None if a.no_feed else aetherfeed.load(a.feed, timeout=3.0)     # a card build never waits long for it
    if doc is None:
        print("note: the feed could not be read: seats from the built-in table, the discs' own titles")
    text = "".join(entries(a.card, aetherfeed.offered(doc) if doc else None))
    sys.stdout.write(text or "(no online discs)\n")
    if not a.dry_run:
        out = a.card / "aether" / OUT_NAME
        out.write_bytes(text.encode("ascii"))
        print(f"wrote {out} ({len(text)} B)")
        terms = a.card / "aether" / TERMS_NAME          # the help terms ONLINE.BIN reads (menu/src/onterms.h)
        terms.write_bytes(TERMS_SRC.read_bytes())
        from . import onlineman, sbmanifest            # the lab's manifest of the same discs (/aether/ONLINE.MAN)
        try:
            man = onlineman.write(a.card, log=lambda s: print("note: " + s), rooms=aetherfeed.rooms(doc))
        except (onlineman.ManifestError, sbmanifest.SchemaError) as e:
            print(f"error: {onlineman.NAME} not written: {e}", file=sys.stderr)
            return 1
        if man is not None and onlineman._read(onlineman.path_of(a.card)) == man:     # else as it was (noted)
            print(f"wrote {onlineman.path_of(a.card)} ({len(man)} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
