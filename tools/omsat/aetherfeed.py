"""The game feed: online/aether/games.json (made by online/tools/mkaether.py), the one games list Aether's tools read.

The Card Manager reads the same feed (manager/.../Online/AetherFeed.cs). Format 1:
    {"format": 1, "games": [{disc, title, match_id, seats, min_players, players_per_saturn, aether_ready, lite, played?,
     aether_compat, source {release, tracks [{track, md5, size}]}, target {track01_md5, bps, bps_sha256}, hardware, notes?}]}
A game is offered when aether_ready is true, aether_compat is AETHER_COMPAT..FEED_COMPAT (and the feed's min_card_manager is not past it), and the switchboard's games.json (online/games.json)
does not call its disc a relay disc (Aether's rooms play lockstep; the switchboard's flag decides the rest).

Where it is read: in a checkout, the repository's own online/aether/games.json; elsewhere (the release files), the
channel's: online/channel.json on Aether's main names the branch and the feed's path there (the built-in channel,
branch AO, when it cannot be had).

    load(None)   the feed (above; a short timeout); load(path) a local copy; None when it cannot be had or read
"""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = "https://raw.githubusercontent.com/likeagfeld/Aether/"
CHANNEL_URL = RAW + "main/online/channel.json"
DEFAULT_CHANNEL = {"format": 1, "branch": "AO", "feed": "online/aether/games.json", "patches": "online/aether/patches/",
                   "helper": "online/helper/sbhelper.py", "games": "online/games.json"}     # online/channel.json
URL = RAW + DEFAULT_CHANNEL["branch"] + "/" + DEFAULT_CHANNEL["feed"]
BASE = URL.rsplit("/", 1)[0] + "/"
LOCAL = ROOT / "online" / "aether" / "games.json"
FORMAT = 1
AETHER_COMPAT = 1          # sbhelper.py / aether_service.py AETHER_COMPAT (the Card Manager's AetherFeed.AetherCompat)
FEED_COMPAT = 3            # the newest disc layout read (mkaether.py FEED_COMPAT, the Card Manager's AetherFeed.FeedCompat)


def compatible(g: dict) -> bool:
    """An entry's disc layout is one these tools read: 1 (the old boot chain's), 2 (our own) or 3 (with blocks in the game's data)."""
    c = g.get("aether_compat")
    return isinstance(c, int) and AETHER_COMPAT <= c <= FEED_COMPAT
GAMES = ROOT / "online" / "games.json"      # the switchboard's games list

_BRANCH = re.compile(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*")
_PATH = re.compile(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*/?")


def _safe(s, rx) -> bool:
    return isinstance(s, str) and bool(rx.fullmatch(s)) and not any(p in (".", "..") for p in s.split("/"))


def parse_channel(raw: bytes) -> dict | None:
    """The channel when it reads (format 1, every path inside the repository, the patches inside the feed's folder)."""
    try:
        c = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    keys = ("branch", "feed", "patches", "helper", "games")
    if not isinstance(c, dict) or c.get("format") != 1 or isinstance(c.get("format"), bool) or not all(k in c for k in keys):
        return None
    if not _safe(c["branch"], _BRANCH) or not all(_safe(c[k], _PATH) for k in keys[1:]):
        return None
    if not c["patches"].endswith("/") or any(c[k].endswith("/") for k in ("feed", "helper", "games")):
        return None
    if not c["patches"].startswith(c["feed"].rsplit("/", 1)[0] + "/"):
        return None
    return {"format": 1, **{k: c[k] for k in keys}}


def _fetch(url: str, timeout: float) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def channel(timeout: float = 10.0) -> dict:
    """online/channel.json on main, else the built-in channel."""
    try:
        return parse_channel(_fetch(CHANNEL_URL, timeout)) or dict(DEFAULT_CHANNEL)
    except OSError:
        return dict(DEFAULT_CHANNEL)


def in_checkout() -> bool:
    return (ROOT / ".git").exists() and LOCAL.is_file()


def load(src: str | Path | None = None, timeout: float = 10.0) -> dict | None:
    try:
        if src is None and in_checkout():
            doc = json.loads(LOCAL.read_text(encoding="utf-8"))
        elif src is None:
            c = channel(timeout)
            doc = json.loads(_fetch(RAW + c["branch"] + "/" + c["feed"], timeout))
        else:
            doc = json.loads(Path(src).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("games"), list):
        return None
    return doc


def methods(path: Path = GAMES) -> dict[str, str]:
    """disc -> method in the switchboard's games.json (lockstep, relay, none)."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {d["disc"]: d.get("method", "") for d in doc.get("discs", []) if isinstance(d, dict) and "disc" in d}


def offered(doc: dict | None, method_of: dict[str, str] | None = None) -> list[dict]:
    """The games Aether offers: ready, at our compat, never a relay disc."""
    method_of = methods() if method_of is None else method_of
    out = []
    need = (doc or {}).get("min_card_manager", AETHER_COMPAT)
    if not isinstance(need, int) or need > FEED_COMPAT:
        return out                                          # a feed for a newer Card Manager
    for g in (doc or {}).get("games", []):
        if not isinstance(g, dict) or g.get("aether_ready") is not True or not compatible(g):
            continue
        if method_of.get(g.get("disc"), "lockstep") != "lockstep":
            continue
        out.append(g)
    return out


_HEX8, _MD5 = re.compile(r"[0-9A-F]{8}"), re.compile(r"[0-9A-Fa-f]{32}")


def _rows_read(rows) -> bool:
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return False
    for r in rows:
        if not all(isinstance(r.get(k), str) and _HEX8.fullmatch(r[k]) and int(r[k], 16) for k in ("id", "data", "build")):
            return False
        if not isinstance(r.get("game"), str) or not 0 < len(r["game"]) <= 12 or r.get("state") not in ("newest", "fine", "retired"):
            return False
        if "body" in r and not (isinstance(r["body"], str) and _MD5.fullmatch(r["body"])):
            return False
    return [r["state"] for r in rows].count("newest") == 1 and len({(r["data"], r["build"]) for r in rows}) == len(rows)


def rooms(doc: dict | None) -> dict[str, list[dict]]:
    """match id -> its discs' rows ("rooms", written by online/tools/mkrooms.py), for each offered game that has them.
    Rows that do not read count as none (the Card Manager's AetherFeed.ReadRooms)."""
    return {g["match_id"].upper(): g["rooms"] for g in offered(doc) if isinstance(g.get("match_id"), str) and _rows_read(g.get("rooms"))}
