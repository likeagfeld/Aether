"""CMGSCCC's Sega Saturn code pages (cmgsccc.com, now offline; read from archive.org's copies, credited in CREDITS.md):
/archives/sat.php?game=N (the US section) and /archives/sati.php?game=N (the import section), one game a page, each
code with its contributors on the page.

The pages carry a title, no serial, so -- for this source only, the user's ruling (2026-11-28) -- a page maps by title
and region: the US section is region U, the import section region J. A page maps when exactly one GAMES.DB key of that
region has that title (title_en or title_rom, compared without case, punctuation or a leading "The"); a title naming
none, or more than one disc version, is left out and counted. Conversion, validation and the merge are
omsat.archeats' (each page becomes the .cht rows archeats reads).

Fetched politely (one request a second), resume-safe, nothing vendored: `crawl` takes the newest archive.org capture of
every page (the CDX list, build/cdxs.txt) into build/thirdparty/cmgsccc/; `pin` records each capture's URL and SHA-256
in tools/data/cheats/cm_sources.json; `map` writes tools/data/cheats/cm_keymap.json.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "build" / "thirdparty" / "cmgsccc"
SOURCES_PATH = ROOT / "tools" / "data" / "cheats" / "cm_sources.json"
KEYMAP_PATH = ROOT / "tools" / "data" / "cheats" / "cm_keymap.json"
CDX = ("http://web.archive.org/cdx/search/cdx?url=cmgsccc.com/archives/sat*&collapse=urlkey&limit=5000"
       "&fl=timestamp,original,statuscode&filter=statuscode:200")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
_last = [0.0]


def _get(url: str) -> bytes:
    wait = 1.05 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for k in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except OSError:
            if k == 2:
                raise
            time.sleep(5)
        finally:
            _last[0] = time.time()
    return b""


def captures(cdx_text: str) -> dict:
    """(section, game) -> (timestamp, url) of the newest capture"""
    best = {}
    for line in cdx_text.splitlines():
        p = line.split()
        if len(p) < 2:
            continue
        m = re.search(r"/archives/(sati?)\.php\?game=(\d+)$", p[1])
        if m:
            k = (m.group(1), int(m.group(2)))
            if k not in best or p[0] > best[k][0]:
                best[k] = (p[0], p[1])
    return best


def page_name(section: str, game: int) -> str:
    return f"{section}_{game}.html"


def raw_url(ts: str, url: str) -> str:
    return f"http://web.archive.org/web/{ts}id_/{url}"


_TITLE = re.compile(r"<tr><td bgcolor=#000000>([^<]+)</tr>\s*<tr><td><b><u>\.: \[Codes By\]", re.S)
_BY = re.compile(r"\[Codes By\] :\.</u></b><p>(.*?)</p>", re.S)
_ROWG = re.compile(r"<tr><td bgcolor=#000000 colspan=3>(.*?)</tr>|<tr><td>([^<]*)</td><td>(.*?)</td><td[^>]*>(.*?)</tr>",
                   re.S)


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).replace("\xa0", " ").strip()


def parse_page(text: str) -> dict | None:
    """{title, by, rows: [(desc, code)]}, or None for a page with no game"""
    m = _TITLE.search(text)
    if not m:
        return None
    by = _BY.search(text)
    rows, group = [], ""
    for g, num, desc, code in _ROWG.findall(text[m.end():]):
        if g:            # a heading row ("Eka Codes"): it names the cheats under it, unless it is a generic one
            group = re.sub(r"\s*codes?$", "", _txt(g), flags=re.I)
            if re.match(r"(misc|general|other|master|enable)", group, re.I):
                group = ""
            continue
        code = re.sub(r"<a [^>]*>(.*?)</a>", r"\1", code, flags=re.S)
        toks = []
        for t in _txt(code.replace("<br>", " ")).split():   # a choose-a-value code is written "00 ??": one token
            if t == "??" and toks and len(toks[-1]) == 2:
                toks[-1] += t
            else:
                toks.append(t)
        name = _txt(desc)
        if group and group.lower() not in name.lower():
            name = f"{group}: {name}"
        rows.append((name, "+".join(toks)))
    return {"title": _txt(m.group(1)), "by": _txt(by.group(1)) if by else "", "rows": rows}


def to_cht(p: dict) -> str:
    out = [f"cheats = {len(p['rows'])}\n"]
    for i, (n, c) in enumerate(p["rows"]):
        out.append(f'cheat{i}_desc = "{n.replace(chr(34), chr(39))}"\ncheat{i}_code = "{c}"\ncheat{i}_enable = false\n')
    return "\n".join(out)


def crawl(cdx_path: Path) -> dict:
    caps = captures(cdx_path.read_text(encoding="utf-8", errors="replace"))
    CACHE.mkdir(parents=True, exist_ok=True)
    for (sec, g), (ts, url) in sorted(caps.items()):
        p = CACHE / page_name(sec, g)
        if not (p.is_file() and p.stat().st_size):
            p.write_bytes(_get(raw_url(ts, url)))
    return caps


def load_sources() -> dict:
    return json.loads(SOURCES_PATH.read_text(encoding="utf-8"))


def _pages(sources: dict | None = None) -> dict | None:
    src = sources or load_sources()
    out = {}
    for f in src["files"]:
        p = CACHE / f["name"]
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != f["sha256"]:
            return None
        out[f["name"]] = parse_page(p.read_bytes().decode("latin-1"))
    return out


def cached_files(sources: dict | None = None) -> dict[str, str] | None:
    pages = _pages(sources)
    return None if pages is None else {n: to_cht(p) for n, p in pages.items() if p}


def fetch(sources: dict | None = None) -> None:
    for f in (sources or load_sources())["files"]:
        p = CACHE / f["name"]
        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"]:
            continue
        b = _get(f["url"])
        if hashlib.sha256(b).hexdigest() != f["sha256"]:
            raise ValueError(f"{f['name']}: SHA-256 differs from cm_sources.json")
        CACHE.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)


def norm_title(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return re.sub(r"^the ", "", s)


def map_pages(pages: dict, recs) -> dict:
    from .gamesdb import REGION_BITS
    idx: dict[tuple, set] = {}
    for r in recs:
        for t in {r.title_en, r.title_rom}:
            if not t:
                continue
            for reg in ("U", "J"):
                if r.region_flags >> REGION_BITS[reg] & 1:
                    idx.setdefault((norm_title(t), reg), set()).add(r.key)
    out, counts = {}, {"mapped": 0, "no_title": 0, "several": 0, "no_page": 0}
    for n, p in sorted(pages.items()):
        if not p:
            out[n] = {"key": None, "why": "no game on the page"}
            counts["no_page"] += 1
            continue
        reg = "J" if n.startswith("sati_") else "U"
        keys = sorted(idx.get((norm_title(p["title"]), reg), ()))
        row = {"title": p["title"], "region": reg, "by": p["by"]}
        if len(keys) == 1:
            row["key"] = keys[0]
            counts["mapped"] += 1
        else:
            row["key"] = None
            row["why"] = "no GAMES.DB title of that region" if not keys else "several disc versions: " + ", ".join(keys)
            counts["several" if keys else "no_title"] += 1
        out[n] = row
    return {"files": out, "counts": counts}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("crawl", "pin", "fetch", "map"))
    ap.add_argument("--cdx", default=str(ROOT / "build" / "cdxs.txt"))
    ap.add_argument("--gamesdb", default=str(ROOT / "build" / "db" / "GAMES.DB"))
    a = ap.parse_args(argv)
    if a.cmd == "crawl":
        print(f"{len(crawl(Path(a.cdx)))} pages")
    elif a.cmd == "pin":
        caps = captures(Path(a.cdx).read_text(encoding="utf-8", errors="replace"))
        files = []
        for (sec, g), (ts, url) in sorted(caps.items()):
            p = CACHE / page_name(sec, g)
            if p.is_file() and p.stat().st_size:
                files.append({"name": p.name, "url": raw_url(ts, url), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
        SOURCES_PATH.write_text(json.dumps({"source": "CMGSCCC.com Sega Saturn code archive (US: sat.php, import: "
                                            "sati.php), read from archive.org's captures; fetched by omsat.cmcheats, "
                                            "not vendored", "files": files}, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{SOURCES_PATH}: {len(files)} pages")
    elif a.cmd == "fetch":
        fetch()
    else:
        from .gamesdb import read_gamesdb
        recs, _, _ = read_gamesdb(Path(a.gamesdb).read_bytes())
        km = map_pages(_pages(), recs)
        KEYMAP_PATH.write_text(json.dumps(km, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(km["counts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
