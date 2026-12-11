from __future__ import annotations

import re
from pathlib import Path

from test_no_british_spelling import _source_files, _string_literals

OLD_BRAND = re.compile(r"openmenu\s*satiator|(?<![a-z])openmenu(?![a-z])", re.IGNORECASE)
VIBESAT = re.compile(r"vibesat", re.IGNORECASE)

# Not a user-visible brand string.
NEVER_DRAWN_ALLOW = {"openmenu"}

CREDIT_ALLOW: set[str] = set()


def test_no_old_brand_strings_in_menu_string_literals():
    hits = []
    for path in _source_files():
        for lit in _string_literals(path):
            if lit in NEVER_DRAWN_ALLOW or lit in CREDIT_ALLOW:
                continue
            if OLD_BRAND.search(lit) or VIBESAT.search(lit):
                hits.append((path.relative_to(path.anchor), lit))
    assert hits == [], f"old-brand string(s) found in menu string literal(s): {hits}"


def test_no_vibesat_anywhere_in_the_repo():
    """The brand was renamed twice (OpenMenu Satiator -> VibeSat -> VibeMenu); only VibeMenu ships."""
    import subprocess

    from test_no_british_spelling import ROOT

    self_path = Path(__file__).resolve().relative_to(ROOT).as_posix()   # this file defines the word itself
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode().split("\0")
    hits = []
    for rel in out:
        if not rel or rel == self_path:
            continue
        p = ROOT / rel
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if VIBESAT.search(text):
            hits.append(rel)
    assert hits == [], f"'VibeSat' found in tracked file(s): {hits}"


VIBEMENU = re.compile(r"vibe\s*menu", re.IGNORECASE)
VIBEMENU_ALLOW = {"vibemenu", "VIBEMENU_PG", "VIBEMENU.TXT", "VIBEMENU",
                  "Old /vibemenu folder: saves off. Card Manager > Update card"}


def test_no_vibemenu_in_menu_string_literals():
    hits = []
    for path in _source_files():
        for lit in _string_literals(path):
            if VIBEMENU.search(lit) and lit not in VIBEMENU_ALLOW:
                hits.append((path.relative_to(path.anchor), lit))
    assert hits == [], f"pre-rename name in menu string literal(s): {hits}"
