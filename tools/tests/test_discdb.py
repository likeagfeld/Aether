import json
from pathlib import Path

import pytest

from omsat import discdb
from omsat.gamesdb import gamesdb_version, read_gamesdb, write_gamesdb

FIX = Path(__file__).resolve().parents[2] / "contract" / "fixtures" / "tiny.games.db"


def _feed(tmp_path, *games):
    p = tmp_path / "games.json"
    p.write_text(json.dumps({"games": [{"title": t, "source": {"product": c, "region": "J"}} for t, c in games]}))
    return p


def test_a_title_finds_its_entry_and_the_database_stays_the_same(tmp_path):
    data = FIX.read_bytes()
    recs, genres, aliases = read_gamesdb(data)
    out = discdb.for_disc(data, _feed(tmp_path, ("SEGA WORLDWIDE SOCCER 98", recs[0].key), ("NOT KNOWN", "T-99999X")))
    r2, g2, a2 = read_gamesdb(out)
    assert gamesdb_version(out) == 2 and (r2, g2) == (recs, genres)
    assert a2 == {**aliases, "SEGA WORLDWIDE S": recs[0].key}


def test_two_titles_with_the_same_start_are_refused(tmp_path):
    k = read_gamesdb(FIX.read_bytes())[0][0].key
    with pytest.raises(SystemExit):
        discdb.for_disc(FIX.read_bytes(), _feed(tmp_path, ("VIRTUA FIGHTER REMIX", k), ("VIRTUA FIGHTER RX", k)))


def test_a_database_too_large_for_the_menu_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(discdb, "MAX", 2048)
    recs, genres, aliases = read_gamesdb(FIX.read_bytes())
    big = write_gamesdb(recs, genres + ["x" * 3000], aliases, 20260101)
    with pytest.raises(SystemExit):
        discdb.for_disc(big, _feed(tmp_path))
