"""omsat.foldercheck: save-folder codes through the menu's matcher (2026-11-27; Manage Saves names folders with it)."""
import json
from pathlib import Path

import pytest

from omsat.foldercheck import CODES, Namer, check, forms, split_folder
from omsat.gamesdb import GameRecord, write_gamesdb

ROOT = Path(__file__).resolve().parents[2]
FIX = json.loads((ROOT / "contract" / "fixtures" / "folder_names.json").read_text(encoding="utf-8"))
REAL_DB = ROOT / "build" / "db" / "GAMES.DB"      # the builder's output, which package.ps1 releases


def _db(keys, aliases):
    return write_gamesdb([GameRecord(k, t) for k, t in sorted(keys.items())], ["Action"], aliases, 20261127)


def test_the_menus_cases():
    """the same cases test_psave.c checks the C side with (contract/fixtures/folder_names.json)"""
    n = Namer(_db(FIX["keys"], FIX["aliases"]))
    for c in FIX["cases"]:
        assert n.name(c["folder"]) == c["expect"], c["folder"]


def test_split_and_forms():
    assert split_folder("MK-81035[UT]") == ("MK-81035", "UT")
    assert split_folder("T-13301H") == ("T-13301H", "")
    assert forms("81020", ["81020"]) == ["MK-81020"]
    assert forms("MK81020-50", ["MK81020-50"]) == ["MK-81020-50"]
    assert forms("T-11502H-50", ["T-11502H-50"]) == ["T-11502H-5"]
    assert forms("T-13301H-06", ["T-13301H-06", "T-13301H-09"]) == []     # the cut names neither: not checked


def test_a_gap_fails_and_a_known_one_does_not():
    db = _db(FIX["keys"], {**FIX["aliases"], "GS-9999": "NOSUCHKEY"})   # an alias to no record
    bad = check(db, {"folders": ["MK-81020", "XX-12345", "CD0000001"], "unnamed": {"CD0000001": "known"}})
    assert "GS-9999 (alias of NOSUCHKEY)" in bad
    assert "XX-12345 (a real save folder)" in bad
    assert not any(b.startswith(("MK-81020", "CD0000001")) for b in bad)


def test_the_card_codes_fixture():
    codes = json.loads(CODES.read_text(encoding="utf-8"))
    assert len(codes["folders"]) == len(set(codes["folders"])) >= 60
    assert set(codes["unnamed"]) <= set(codes["folders"])
    assert not any(f.startswith("_") for f in codes["folders"])      # _GENERAL, _BACKUP: not games


@pytest.mark.skipif(not REAL_DB.is_file(), reason="no GAMES.DB built here (build/db/GAMES.DB)")
def test_the_built_gamesdb_names_every_code():
    """every key, its disc forms, every alias and every real save folder (less the known unnamed) names a game"""
    assert check(REAL_DB.read_bytes(), json.loads(CODES.read_text(encoding="utf-8"))) == []
