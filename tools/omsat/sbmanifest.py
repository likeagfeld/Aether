"""The switchboard's games manifest (online/games.json) and the game feed against it.

The Card Manager joins the feed's games with switchboard's games.json on match id (manager/.../Online/
SwitchboardManifest.cs): seats, min players and players per Saturn come from the manifest, and a manifest disc with no
Aether patch is shown as coming soon. BUILT is the switchboard commit games.json says its discs were built from (its
"switchboard" "commit"; the Card Manager's SwitchboardManifest.BuiltFrom).

    python -m omsat.sbmanifest check [--feed games.json]   every game the feed offers is a lockstep disc of the
                                                           games.json with the same match id and seats

check exits 1 on any disagreement (the feed and games.json out of step).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEPT = ROOT / "online" / "games.json"


def built_from(manifest: dict) -> str | None:
    """The commit games.json says its discs were built from (its own commit is the one after: it cannot name itself)."""
    sb = manifest.get("switchboard") if isinstance(manifest, dict) else None
    c = sb.get("commit") if isinstance(sb, dict) else None
    return c if isinstance(c, str) and re.fullmatch(r"[0-9a-f]{7,40}", c) else None


BUILT = built_from(json.loads(KEPT.read_text(encoding="utf-8")))   # SwitchboardManifest.Embedded.BuiltFrom


SCHEMAS = (1, 2)


class SchemaError(ValueError):
    pass


def taken(manifest: dict) -> dict:
    """The manifest when its schema is one read here, else SchemaError (the Card Manager's Parse gives null)."""
    if not isinstance(manifest, dict) or manifest.get("schema") not in SCHEMAS or isinstance(manifest.get("schema"), bool):
        raise SchemaError("switchboard games.json schema %r: this reads %s" % (
            manifest.get("schema") if isinstance(manifest, dict) else None, " and ".join(map(str, SCHEMAS))))
    return manifest


def at_pin(disc: dict, md5: str | None) -> bool:
    """md5 is the Track 01 games.json lists for the disc (one build of every disc)."""
    return bool(md5) and bool(disc.get("track01_md5")) and md5.lower() == disc["track01_md5"].lower()


FIELDS = (("seats", "seats"), ("min_players", "min_players"), ("players_per_saturn", "players_per_saturn"))


def check(offered: list[dict], manifest: dict) -> list[str]:
    """Problems: a game the feed offers that the manifest lacks (by match id), that is not lockstep there, or whose seats
    differ."""
    by_id = {d["match_id"].upper(): d for d in manifest.get("discs", []) if isinstance(d.get("match_id"), str)}
    problems = []
    for g in offered:
        mid = str(g.get("match_id", "")).upper()
        d = by_id.get(mid)
        if d is None:
            problems.append("%s %s: match id not in switchboard's games.json (built at %s)" % (mid, g.get("disc"), BUILT))
            continue
        if d.get("method") != "lockstep":
            problems.append("%s %s: a %s disc in switchboard's games.json" % (mid, g.get("disc"), d.get("method")))
        for ours, theirs in FIELDS:
            if g.get(ours) != d.get(theirs):
                problems.append("%s %s: %s %s in the feed, %s in switchboard's games.json" % (mid, g.get("disc"), ours, g.get(ours), d.get(theirs)))
    return problems


def main(argv=None) -> int:
    from . import aetherfeed
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("check",))
    ap.add_argument("--feed", type=Path, default=None, help="a copy of the feed (default: the repository's or the channel's)")
    a = ap.parse_args(argv)
    doc = aetherfeed.load(a.feed)
    if doc is None:
        print("PROBLEM: the feed could not be read")
        return 1
    try:
        manifest = taken(json.loads(KEPT.read_text(encoding="utf-8")))
    except SchemaError as e:
        print("PROBLEM: %s" % e)
        return 1
    offered = [g for g in doc["games"] if g.get("aether_ready") is True and aetherfeed.compatible(g)]
    problems = check(offered, manifest)
    for p in problems:
        print("PROBLEM: " + p)
    print("%d problem(s): %d offered game(s) against switchboard's games.json (built at %s)" % (len(problems), len(offered), BUILT))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
