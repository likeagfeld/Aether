"""The GAMES.DB on the menu's own disc, for a console with no card: version 2, with an alias for each online game's title
(its first 16 characters) next to the product codes', since the helper names its games by title (menu/app/ongames.c)."""
from __future__ import annotations

import json
from pathlib import Path

from . import aetherfeed, binfmt as bf
from .gamesdb import read_gamesdb, write_gamesdb
from .match import Matcher

MAX = 0x26000   # menu/src/omlayout.h OM_LW_GAMESDB_MAX, read in whole sectors


def for_disc(data: bytes, feed: Path = aetherfeed.LOCAL) -> bytes:
    recs, genres, aliases = read_gamesdb(data)
    m = Matcher([r.key for r in recs], aliases)
    taken = {r.key for r in recs} | set(aliases)
    titles: dict[str, str] = {}
    for g in json.loads(feed.read_text(encoding="utf-8"))["games"]:
        key = m.match(g["source"]["product"], g["source"]["region"]).key
        name = g["title"][:16]
        if key is None:
            print(f"discdb: {g['title']}: {g['source']['product']} is not in the database")
            continue
        if name in taken or name in titles:
            raise SystemExit(f"discdb: {g['title']}: {name!r} already names another entry")
        titles[name] = key
    out = write_gamesdb(recs, genres, {**aliases, **titles}, bf.validate_common(data, bf.MAGIC_GDB, (1, 2)).build_date)
    if (len(out) + 2047) // 2048 * 2048 > MAX:
        raise SystemExit(f"discdb: {len(out)} bytes, the menu has room for {MAX}")
    return out
