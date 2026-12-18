"""GameHacking.org's Sega Saturn codes (https://gamehacking.org/system/sat, credited in CREDITS.md: "GameHacking.org and
its contributors"; each code's hacker is kept in tools/data/cheats/gh_keymap.json). One game page per disc version,
with its Serial (the IP.BIN product) and region, and a libretro .cht export of all its codes.

Fetch politely, resume-safe, nothing vendored: `python -m omsat.ghcheats crawl` walks the Saturn index
(/system/sat/all/<n>), every game page and its libretro export, at most one request a second, caching each response
under build/thirdparty/gamehacking/ (an existing cache file is never fetched again). `pin` records every export's URL
and SHA-256 in tools/data/cheats/gh_sources.json; `map` names each game's GAMES.DB key, strictly: its Serial through
omsat.match as an exact code, an alias, the same code spelt differently, or the 10-character cut of a longer key
(omsat.ercheats' rule), and a Serial that names no one game is listed, never guessed. Conversion, validation and the
merge are omsat.archeats' (AR 1/3/F/B; D conditionals, ? placeholders and malformed lines dropped and counted; every
code through the console editor's om_chk_code_ok rule).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "build" / "thirdparty" / "gamehacking"
SOURCES_PATH = ROOT / "tools" / "data" / "cheats" / "gh_sources.json"
KEYMAP_PATH = ROOT / "tools" / "data" / "cheats" / "gh_keymap.json"
BASE = "https://gamehacking.org"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
SYS_ID = "19"                                               # the export form's sysID for the Saturn
_last = [0.0]


def _get(url: str, data: bytes | None = None) -> bytes:
    wait = 1.05 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Referer": BASE + "/"})
    if data is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    finally:
        _last[0] = time.time()


def cached(name: str, url: str, data: bytes | None = None) -> bytes:
    p = CACHE / name
    if p.is_file() and p.stat().st_size:
        return p.read_bytes()
    b = _get(url, data)
    CACHE.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)
    return b


_ROW = re.compile(r'<th class="active" colspan="8">(.*?)</th>|<td><a href="/game/(\d+)">(.*?)</a></td>\s*'
                  r'<td class="text-center">(.*?)</td>\s*<td[^>]*>.*?</td>\s*<td[^>]*>.*?</td>\s*'
                  r'<td class="text-center">(\d*)</td>', re.S)


def parse_index(text: str) -> list[dict]:
    """[{id, title, version, serial, codes}] of one index page"""
    out, title = [], ""
    for m in _ROW.finditer(text):
        if m.group(1) is not None:
            title = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
            continue
        out.append({"id": m.group(2), "title": title, "version": html.unescape(m.group(3)).strip(),
                    "serial": html.unescape(re.sub(r"<[^>]+>", "", m.group(4))).strip(),
                    "codes": int(m.group(5) or 0)})
    return out


def export_body(game_id: str) -> bytes:
    return urllib.parse.urlencode({"format": "LibRetro", "codID": "", "filename": game_id, "sysID": SYS_ID,
                                   "gamID": game_id, "download": "true"}).encode()


_HACKER = re.compile(r'href="/hackers/([^"]+)"')


def crawl(max_pages: int = 100) -> dict:
    games: dict[str, dict] = {}
    n = 0
    while n < max_pages:
        page = cached(f"sat_all_{n}.html", f"{BASE}/system/sat/all/{n}").decode("utf-8", "replace")
        rows = parse_index(page)
        if not rows or all(r["id"] in games for r in rows):
            break                                       # past the last page the site repeats it
        for r in rows:
            games[r["id"]] = r
        n += 1
    for gid, g in sorted(games.items()):
        if not g["codes"]:
            continue
        pg = cached(f"game_{gid}.html", f"{BASE}/game/{gid}").decode("utf-8", "replace")
        g["hackers"] = sorted(set(html.unescape(urllib.parse.unquote(h)) for h in _HACKER.findall(pg)))
        cached(f"game_{gid}.cht", f"{BASE}/inc/sub.exportCodes.php", export_body(gid))
    (CACHE / "index.json").write_text(json.dumps(games, indent=1, ensure_ascii=False), encoding="utf-8")
    return games


def load_sources() -> dict:
    return json.loads(SOURCES_PATH.read_text(encoding="utf-8"))


def cached_files(sources: dict | None = None) -> dict[str, str] | None:
    """name -> .cht text of every pinned export, or None when the cache lacks one or one is not the pinned bytes"""
    src = sources or load_sources()
    out = {}
    for f in src["files"]:
        p = CACHE / f["name"]
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != f["sha256"]:
            return None
        out[f["name"]] = normalise(p.read_bytes().decode("utf-8", "replace"))
    return out


_CODE = re.compile(r'^(cheat\d+_code\s*=\s*")([^"]*)(")', re.M)


def normalise(text: str) -> str:
    """the export writes a code line's address and value apart ("F6000914 C305+B6002800 0000"): one token stream"""
    return _CODE.sub(lambda m: m.group(1) + "+".join(m.group(2).replace("+", " ").split()) + m.group(3), text)


def fetch(sources: dict | None = None) -> None:
    """the pinned exports, fetched again only when missing; a different file is an error"""
    src = sources or load_sources()
    for f in src["files"]:
        p = CACHE / f["name"]
        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"]:
            continue
        b = _get(f["url"], export_body(f["game"]))
        if hashlib.sha256(b).hexdigest() != f["sha256"]:
            raise ValueError(f"{f['name']}: SHA-256 differs from gh_sources.json")
        CACHE.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)


def serial_of(s: str) -> str:
    """"T-9527G (VS010-J1)" -> "T-9527G"; the first code of a list"""
    return re.split(r"[\s,(/]", s.strip(), 1)[0]


# exports whose serial names another game (review 2026-11-28: each checked against GAMES.DB's title and region): the
# key their title and region name
SERIAL_FIX = {"84104": "T-11507H-50",   # SwagMan (Euro), exported as ShellShock's T-11502H-50
              "84262": "T-1504H",       # Galaxy Fight (USA), as Galactic Attack's T-8116H
              "84267": "T-7025H",       # Grid Runner (USA), as Grand Slam's T-7004H
              "84273": "T-25406H",      # Hexen (USA), as Herc's Adventures' T-23001H
              "84337": "T-15914H",      # Pandemonium! (USA), as P.T.O. II's T-7604H
              "84356": "T-7601H"}       # Romance of the Three Kingdoms IV (USA), as Robo Pit's T-10002H


def title_agrees(a: str, titles) -> bool:
    """the export's title and a GAMES.DB title name one game: one contains the other, or they are mostly alike"""
    import difflib
    from .cmcheats import norm_title
    x = norm_title(a)
    for t in titles:
        y = norm_title(t or "")
        if y and (x in y or y in x or difflib.SequenceMatcher(None, x, y).ratio() >= 0.5):
            return True
    return False


def map_games(games: dict, recs, aliases) -> dict:
    """an export maps by its serial (SERIAL_FIX first), and only when its title agrees with that key's GAMES.DB title:
    a serial naming another game is left out and counted"""
    from .match import Matcher
    keys = [r.key for r in recs]
    titles = {r.key: (r.title_en, r.title_rom) for r in recs}
    m = Matcher(keys, aliases)
    out, counts = {}, {"mapped": 0, "unmapped": 0}
    for gid, g in sorted(games.items()):
        if not g.get("codes"):
            continue
        name = f"game_{gid}.cht"
        serial = serial_of(g["serial"])
        r = m.match(serial, "") if serial else None
        cut = [k for k in keys if len(serial) == 10 and len(k) > 10 and k.startswith(serial)]
        row = {"title": g["title"], "version": g["version"], "serial": g["serial"], "hackers": g.get("hackers", [])}
        if gid in SERIAL_FIX:
            row["key"] = SERIAL_FIX[gid]
            row["fixed"] = "the export's serial is another game's"
        elif r and r.key and r.how in ("exact", "alias", "skeleton"):
            row["key"] = r.key
        elif len(cut) == 1:
            row["key"] = cut[0]
        else:
            row["key"] = None
            row["why"] = "no serial" if not serial else f"serial {serial} names no one GAMES.DB game"
        if row["key"] and not title_agrees(g["title"], titles.get(row["key"], ())):
            row["why"] = f"serial {serial} is {titles[row['key']][0]!r}, not this title"
            row["key"] = None
            counts["title_mismatch"] = counts.get("title_mismatch", 0) + 1
        out[name] = row
        counts["mapped" if row["key"] else "unmapped"] += 1
    return {"files": out, "counts": counts}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("crawl", "pin", "fetch", "map"))
    ap.add_argument("--gamesdb", default=str(ROOT / "build" / "db" / "GAMES.DB"))
    a = ap.parse_args(argv)
    if a.cmd == "crawl":
        g = crawl()
        print(f"{len(g)} game pages, {sum(1 for x in g.values() if x['codes'])} with codes")
    elif a.cmd == "pin":
        games = json.loads((CACHE / "index.json").read_text(encoding="utf-8"))
        files = []
        for gid, g in sorted(games.items()):
            p = CACHE / f"game_{gid}.cht"
            if g["codes"] and p.is_file() and p.stat().st_size:
                files.append({"name": p.name, "game": gid, "url": f"{BASE}/inc/sub.exportCodes.php",
                              "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
        SOURCES_PATH.write_text(json.dumps({"source": "GameHacking.org (https://gamehacking.org/system/sat): Sega Saturn "
                                            "codes by its contributors, each game's libretro .cht export (POST "
                                            "/inc/sub.exportCodes.php, gamID); fetched by omsat.ghcheats, not vendored",
                                            "files": files}, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{SOURCES_PATH}: {len(files)} exports")
    elif a.cmd == "fetch":
        fetch()
    else:
        from .gamesdb import read_gamesdb
        recs, _, aliases = read_gamesdb(Path(a.gamesdb).read_bytes())
        games = json.loads((CACHE / "index.json").read_text(encoding="utf-8"))
        km = map_games(games, recs, aliases)
        KEYMAP_PATH.write_text(json.dumps(km, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(km["counts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
