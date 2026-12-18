"""Save-folder names (2026-11-27): every product code a save folder can carry, run through the matcher the menu names
folders and games with (match.py, the same spec as menu/src/match.c), against a GAMES.DB. A code that names no game
shows up in Manage Saves as its bare code (or by its first save's name), so a rebuilt GAMES.DB is checked here first.

    python -m omsat.foldercheck GAMES.DB [--codes tools/data/save_folders.json]

Checked: every GAMES.DB key; its forms a disc's IP.BIN carries (an "MK-" product for a numeric Sega of America key,
"MK-ddddd-50" for "MKddddd-50", the 10-character product field a longer key is cut to -- "T-11502H-50" ->
"T-11502H-5" -- where no other key shares the cut); every alias; and the save-folder codes seen on real cards
(tools/data/save_folders.json), less the ones it lists as not named yet. Exits 1 with each code that names no game."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .gamesdb import read_gamesdb
from .match import Matcher

CODES = Path(__file__).resolve().parents[1] / "data" / "save_folders.json"


def split_folder(code: str) -> tuple[str, str]:
    """"MK-81035[UT]" -> ("MK-81035", "UT"), as menu/pop/psave.c om_ps_title reads a folder"""
    m = re.fullmatch(r"([^\[]*)(?:\[([A-Z]*)\])?", code)
    return (m.group(1), m.group(2) or "") if m else (code, "")


class Namer:
    def __init__(self, db: bytes):
        recs, _genres, aliases = read_gamesdb(db)
        self.title = {r.key: r.title_en for r in recs}
        self.aliases = aliases
        self.m = Matcher(self.title.keys(), aliases)

    def name(self, code: str) -> str | None:
        """the title Manage Saves shows for a folder or picker code, None when GAMES.DB names no game"""
        product, area = split_folder(code)
        r = self.m.match(product, area)
        return self.title.get(r.key) if r.key else None


def forms(key: str, keys) -> list[str]:
    """the codes a save folder of key's game can carry besides key itself. The 10-character cut only when no other key
    shares it: "T-13301H-06" and "T-13301H-09" both cut to "T-13301H-0", which names neither (the disc does not say)"""
    out = []
    if re.fullmatch(r"\d{5}", key):
        out.append(f"MK-{key}")
    m = re.fullmatch(r"MK(\d{5})(-\d\d)", key)
    if m:
        out.append(f"MK-{m.group(1)}{m.group(2)}")
    if len(key) > 10 and sum(1 for k in keys if k.startswith(key[:10])) == 1:
        out.append(key[:10])
    return out


def check(db: bytes, codes: dict | None = None) -> list[str]:
    n = Namer(db)
    bad = []
    for key in sorted(n.title):
        for c in [key, *forms(key, n.title)]:
            if not n.name(c):
                bad.append(f"{c} (GAMES.DB key {key})")
    for a, canon in sorted(n.aliases.items()):
        if canon not in n.title or n.name(a) != n.title[canon]:
            bad.append(f"{a} (alias of {canon})")
    if codes:
        known = set(codes.get("unnamed", {}))
        for c in codes["folders"]:
            if c not in known and not n.name(c):
                bad.append(f"{c} (a real save folder)")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("gamesdb", type=Path)
    ap.add_argument("--codes", type=Path, default=CODES)
    a = ap.parse_args(argv)
    codes = json.loads(a.codes.read_text(encoding="utf-8")) if a.codes.is_file() else None
    bad = check(a.gamesdb.read_bytes(), codes)
    for b in bad:
        print(f"names no game: {b}")
    if codes:
        for c, why in sorted(codes.get("unnamed", {}).items()):
            print(f"known, not named yet: {c} ({why})")
    print(f"foldercheck: {len(bad)} codes name no game")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
