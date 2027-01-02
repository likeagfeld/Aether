"""The release docs tie out with the build and the feed: README, CREDITS and the release notes against the games
the feed offers, the helper's own seats for them, the version, the images and the names of buttons and settings.

    python -m omsat.tieout [--feed games.json] [--notes release-notes.md] [--final]

Exits 1 and prints every problem. --final also refuses the notes' {{...}} placeholders (the commit, the checksums),
which a draft keeps until the final build.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

from . import aetherfeed

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {"SBBOMB", "SBDHL", "SBWH4", "SBGH", "SBKER4", "SBFPS", "SBWC2", "SBTDD3", "SBRSG", "SBTANK", "SBMEGA",
            "SBBLAST", "SBBR", "SBGAREG", "SBCHO", "SBCOTTON", "SBDDP", "SBFV", "SBGFORCE", "SBOASIS", "SBSFA",
            "SBVF2", "SBDEC", "SBRALJ", "SBVON", "SBASTAL", "SBDUKE", "SBSONR", "SBNIGHT", "SBMANX",
            "SBSTREET", "SBVRACE", "SBPUZZ", "SBPARO", "SBSALA", "SBBATS", "SBELEV"}   # the games 0.3's docs are written for (the user, 2026-12-14; Blast Chamber 2026-12-16; nine more
#                           2026-12-24, nine more 2026-12-26, six more 2027-01-01)
BANNED = ("VibeMenu", "Joe")
CM_LABELS = ("Make Aether Online discs", "Aether Online Lite: make a disc for another drive or burning", "Check for updates in a folder",
             "One .bin file", "Set up Aether Online", "Add games", "Gather from my folders", "View recent log",
             "Update helper", "Send feedback", "Save changes")
MENU_SETTINGS = ("Go online at start",)


def _helper():
    spec = importlib.util.spec_from_file_location("sbhelper_tieout", ROOT / "online" / "helper" / "sbhelper.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HEADER = "| Game | Players | Lite | Played on real Saturns |"
TICK = "✓"


def table(readme: str) -> dict[str, tuple[str, str, str]]:
    """The README's online games table: name (upper case) -> (players, lite, played)."""
    i = readme.find(HEADER)
    if i < 0:
        return {}
    rows = {}
    for line in readme[i:].splitlines()[2:]:
        if not line.startswith("|"):
            break
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) >= 4:
            rows[_name(cells[0])] = (cells[1], cells[2], cells[3])
    return rows


def _name(title: str) -> str:
    """A game's name for matching the README's table to the feed: upper case, no players suffix ("WINTER HEAT 4P" and
    switchboard 022907f's "WINTER HEAT" are one game)."""
    return re.sub(r" \d+P$", "", title.strip().upper())


def players(g: dict) -> str:
    """How the README says a game's players: "2 to 10 (1 on each Saturn)", "2 to 4", "2"."""
    seats, mn, per = g["seats"], g["min_players"], g["players_per_saturn"]
    s = str(seats) if mn == seats else "%d to %d" % (mn, seats)
    return s + (" (%d on each Saturn)" % per if seats > 4 else "")


UNTESTED = "untested"


def played_cell(g: dict) -> str:
    """What the README's "Played on real Saturns" cell reads for an offered game: a tick when the feed has a played
    date, the word "untested" when it has none. Never empty: a game is offered at once and says it is untested."""
    return TICK if g.get("played") else UNTESTED


def check(readme: str, credits: str, notes: str | None, offered: list[dict], game_seats, k_lockstep: int,
          version: str, images: set[str], cm_text: str, menu_text: str, final: bool = False) -> list[str]:
    out = []
    discs = {g["disc"] for g in offered}
    if discs != EXPECTED:
        out.append("the feed offers %s, the docs are written for %s" % (sorted(discs), sorted(EXPECTED)))
    rows = table(readme)
    for g in offered:
        row = rows.pop(_name(g["title"]), None)
        if row is None:
            out.append("README's online games table has no row for %s" % g["title"])
            continue
        if row[0] != players(g):
            out.append("README: %s players %r, the feed says %r" % (g["title"], row[0], players(g)))
        lite = TICK if g.get("lite") is True else ""
        if row[1] != lite:
            out.append("README: %s Lite %r, the feed says %r" % (g["title"], row[1], lite))
        if row[2] != played_cell(g):
            out.append("README: %s played %r, the feed says %r" % (g["title"], row[2], played_cell(g)))
        seats, kind = game_seats(g["title"], int(g.get("match_id") or "0", 16))[:2]   # by id: some are id-only
        if seats != g["seats"] or kind != k_lockstep:
            out.append("%s: the feed's %d seats are not the helper's %d (kind %d)" % (g["title"], g["seats"], seats, kind))
    for extra in rows:
        out.append("README's online games table lists %s, which the feed does not offer" % extra)
    for text, where in ((readme, "README"), (credits, "CREDITS"), (notes or "", "release notes")):
        for b in BANNED:
            if re.search(r"\b%s\b" % b, text):
                out.append("%s names %s" % (where, b))
    for m in re.finditer(r"Aether[- ](\d+\.\d+)", readme + "\n" + (notes or "")):
        if m.group(1) != version:
            out.append("the docs say %s, the build is %s" % (m.group(0), version))
    used = set(re.findall(r"docs/images/([\w.-]+\.(?:webp|gif|png))", readme))
    for f in sorted(used - images):
        out.append("README shows docs/images/%s, which is not there" % f)
    for f in sorted(images - used):
        out.append("docs/images/%s is not shown in the README" % f)
    for label in CM_LABELS:
        if label in readme and label not in cm_text:
            out.append("README names the Card Manager's %r, which the app does not show" % label)
    for label in MENU_SETTINGS:
        if label in readme and label not in menu_text:
            out.append("README names the menu's %r, which the menu does not have" % label)
    if notes is not None:
        for g in offered:
            if g["title"].split(" ")[0].lower() not in notes.lower():
                out.append("the release notes do not name %s" % g["title"])
        if final and "{{" in notes:
            out.append("the release notes still have placeholders: %s" % ", ".join(sorted(set(re.findall(r"\{\{\w+\}\}", notes)))))
    return out


def _text(globs) -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for g in globs for p in sorted(ROOT.glob(g)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--feed", type=Path, default=None, help="a copy of the feed (default: the repository's or the channel's)")
    ap.add_argument("--notes", type=Path, default=None, help="the release notes draft")
    ap.add_argument("--final", action="store_true", help="refuse the notes' placeholders")
    a = ap.parse_args(argv)
    doc = aetherfeed.load(a.feed)
    if doc is None:
        print("PROBLEM: the feed could not be read")
        return 1
    h = _helper()
    version = re.search(r'Version = "([\d.]+)"', (ROOT / "manager/VibeMenuCardManager.Core/About/Credits.cs").read_text(encoding="utf-8")).group(1)
    images = {p.name for p in (ROOT / "docs" / "images").iterdir() if p.is_file()}
    problems = check((ROOT / "README.md").read_text(encoding="utf-8"), (ROOT / "CREDITS.md").read_text(encoding="utf-8"),
                     a.notes.read_text(encoding="utf-8") if a.notes else None, aetherfeed.offered(doc), h.game_seats,
                     h.K_LOCKSTEP, version, images, _text(["manager/VibeMenuCardManager.UI/**/*.cs"]),
                     _text(["menu/src/*.c", "menu/app/*.c", "menu/views/*.c"]), a.final)
    for p in problems:
        print("PROBLEM: " + p)
    print("%d problem(s)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
