"""R11's game feed: switchboard main's aether/games.json (made by its mkaether.py), the one games list Aether's tools read.

The Card Manager reads the same feed (manager/.../Online/AetherFeed.cs). Format 1:
    {"format": 1, "games": [{disc, title, match_id, seats, min_players, players_per_saturn, aether_ready, aether_compat,
     source {release, tracks [{track, md5, size}]}, target {track01_md5, bps, bps_sha256}, hardware, notes?}]}
A game is offered when aether_ready is true, aether_compat is AETHER_COMPAT, and the vendored switchboard's games.json
does not call its disc a relay disc (Aether's rooms play lockstep; R11's flag decides the rest).

    load(None)   the feed from URL (a short timeout); load(path) a local copy; None when it cannot be had or read
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/R11/switchboard/main/aether/games.json"
BASE = "https://raw.githubusercontent.com/R11/switchboard/main/aether/"
FORMAT = 1
AETHER_COMPAT = 1          # sbhelper.py / aether_service.py AETHER_COMPAT (the Card Manager's AetherFeed.AetherCompat)
VENDORED = Path(__file__).resolve().parents[2] / "online" / "switchboard" / "games.json"


def load(src: str | Path | None = None, timeout: float = 10.0) -> dict | None:
    try:
        if src is None:
            with urllib.request.urlopen(URL, timeout=timeout) as r:
                doc = json.loads(r.read())
        else:
            doc = json.loads(Path(src).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("games"), list):
        return None
    return doc


def methods(path: Path = VENDORED) -> dict[str, str]:
    """disc -> method in the vendored switchboard's games.json (lockstep, relay, none)."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {d["disc"]: d.get("method", "") for d in doc.get("discs", []) if isinstance(d, dict) and "disc" in d}


def offered(doc: dict | None, method_of: dict[str, str] | None = None) -> list[dict]:
    """The games Aether offers: ready, at our compat, never a relay disc."""
    method_of = methods() if method_of is None else method_of
    out = []
    for g in (doc or {}).get("games", []):
        if not isinstance(g, dict) or g.get("aether_ready") is not True or g.get("aether_compat") != AETHER_COMPAT:
            continue
        if method_of.get(g.get("disc"), "lockstep") != "lockstep":
            continue
        out.append(g)
    return out
