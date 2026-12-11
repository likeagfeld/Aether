"""R11's switchboard games manifest against the Aether Online games list.

The Card Manager joins online/games/aether_online_games.json with switchboard's games.json on match id
(manager/.../Online/SwitchboardManifest.cs): seats, min players and players per Saturn come from the manifest (but for
an entry's "keep"), and a manifest disc with no Aether patch is shown as coming soon. The games list pins the manifest
at a switchboard commit ("switchboard"; move it with `mkpatches stamp --switchboard COMMIT`), so the pin moves with the
feed. The app's own pin, PIN (the vendored switchboard's, online/switchboard.json; mirrored by SwitchboardManifest.Commit),
is the fallback; its games.json is the vendored tree's (online/switchboard/games.json), bundled with the Card Manager.

    python -m omsat.sbmanifest check     every Aether entry's match id in the manifest at the list's pin (fetched
                                         when it is not PIN); fields that disagree

check exits 1 when an Aether entry's match id is missing from the manifest (other than Aether's own ports, which
switchboard does not make: OWN_PORTS) or a field disagrees without a "keep". A disc's match id moves when its hook
changes (Saturn Bomberman's moved with switchboard PR #6, in games.json since 7855031): move PIN and rebuild that patch
together.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from . import sbvendor

ROOT = Path(__file__).resolve().parents[2]
GAMES = ROOT / "online" / "games" / "aether_online_games.json"
KEPT = sbvendor.VENDORED / "games.json"
PIN = sbvendor.short()   # SwitchboardManifest.Commit
URL = "https://raw.githubusercontent.com/R11/switchboard/%s/games.json" % PIN


def url_for(commit: str) -> str:
    return "https://raw.githubusercontent.com/R11/switchboard/%s/games.json" % commit


def pin_of(games: dict) -> str:
    """The commit the games list pins the manifest at (the app's own, PIN, when it names none)."""
    return games.get("switchboard") or PIN


SCHEMAS = (1, 2)


class SchemaError(ValueError):
    pass


def taken(manifest: dict) -> dict:
    """The manifest when its schema is one read here, else SchemaError (the Card Manager's Parse gives null)."""
    if not isinstance(manifest, dict) or manifest.get("schema") not in SCHEMAS or isinstance(manifest.get("schema"), bool):
        raise SchemaError("switchboard games.json schema %r: this reads %s" % (
            manifest.get("schema") if isinstance(manifest, dict) else None, " and ".join(map(str, SCHEMAS))))
    return manifest


def front_of(disc: dict, md5: str) -> str | None:
    md5 = (md5 or "").lower()
    if disc.get("track01_md5") and md5 == disc["track01_md5"].lower():
        return "switchboard"
    if disc.get("track01_md5_aether") and md5 == disc["track01_md5_aether"].lower():
        return "aether"
    return None


def manifest_for(games: dict) -> dict:
    """The manifest at the list's pin: the kept copy for PIN, else fetched from switchboard; SchemaError for a schema
    not read here."""
    pin = pin_of(games)
    if pin == PIN:
        return taken(json.loads(KEPT.read_text(encoding="utf-8")))
    with urllib.request.urlopen(url_for(pin), timeout=30) as r:
        return taken(json.loads(r.read()))

OWN_PORTS: dict[str, str] = {}

FIELDS = (("seats", "seats"), ("min_players", "min_players"), ("per_saturn", "players_per_saturn"))


def playable(manifest: dict) -> dict[str, dict]:
    return {d["match_id"].upper(): d for d in manifest.get("discs", []) if d.get("method") in ("lockstep", "relay")}


def check(games: dict, manifest: dict) -> tuple[list[str], list[str]]:
    """(problems, notes): a missing match id or an unkept disagreement is a problem; an own port or a kept field a note."""
    sb = playable(manifest)
    problems, notes = [], []
    for g in games["games"]:
        mid = g["match_id"].upper()
        d = sb.get(mid)
        if d is None:
            if OWN_PORTS.get(mid) == g["title"]:
                notes.append("%s %s: Aether's own port, not in switchboard's manifest" % (mid, g["title"]))
            else:
                problems.append("%s %s: match id not in switchboard's manifest @ %s" % (mid, g["title"], pin_of(games)))
            continue
        for ours, theirs in FIELDS:
            if g[ours] != d[theirs]:
                line = "%s %s: %s %s here, %s in switchboard's manifest (%s)" % (mid, g["title"], ours, g[ours], d[theirs], d["disc"])
                (notes if ours in g.get("keep", []) else problems).append(line + (" - kept" if ours in g.get("keep", []) else ""))
    return problems, notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("check",))
    ap.parse_args(argv)
    games = json.loads(GAMES.read_text(encoding="utf-8"))
    try:
        manifest = manifest_for(games)
    except SchemaError as e:
        print("PROBLEM: %s" % e)
        return 1
    problems, notes = check(games, manifest)
    for n in notes:
        print("note: " + n)
    for p in problems:
        print("PROBLEM: " + p)
    print("%d problem(s) against switchboard @ %s" % (len(problems), pin_of(games)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
