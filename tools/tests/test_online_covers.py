"""Every Aether Online game shows its real cover (coverpack.list_names)."""
import io
import json
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from omsat.artsrc import RemoteArt
from omsat.coverpack import GAMES_JSON, CoverFinder, CoverZip, list_names
from omsat.gamesdb import GameRecord, read_gamesdb

ROOT = Path(__file__).resolve().parents[2]
GAMESDB = ROOT / "build" / "db" / "GAMES.DB"
COVERS_ZIP = ROOT.parent / "SEGA SATURN RINGS Cover Project-20261117T130330Z-1-001.zip"
ART_CACHE = ROOT / "build" / "coverpack" / "cache"


def _png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 10, 10)).save(b, "PNG")
    return b.getvalue()


def test_a_list_games_redump_name_finds_its_cover_without_a_dat(tmp_path):
    z = tmp_path / "covers.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("Covers/JAPAN/Gungriffon II (Japan).png", _png())
    recs = [GameRecord("T-4510G", "Gungriffon II", region_flags=1),
            GameRecord("T-4511G", "Gungriffon II (Taisen Cable Doukonban)", region_flags=1)]
    games = tmp_path / "games.json"
    games.write_text(json.dumps({"version": 1, "games": [
        {"match_id": "C8B76425", "title": "GUNGRIFFON II 2P", "base": [{"product": "T-4511G", "region": "J",
                                                                        "redump": "Gungriffon II (Japan)"}]}]}))
    assert list_names(recs, {}, games) == {"T-4511G": ["Gungriffon II (Japan)"]}
    with CoverZip(z) as cz:
        assert CoverFinder(recs, {}, cz, None, None, games_json=None).zip_member(recs[1]) is None     # the old miss
        assert CoverFinder(recs, {}, cz, None, None, games_json=games).zip_member(recs[1]) == "Covers/JAPAN/Gungriffon II (Japan).png"


def test_a_list_that_does_not_read_gives_no_names(tmp_path):
    (tmp_path / "bad.json").write_text("{")
    recs = [GameRecord("T-4511G", "X", region_flags=1)]
    assert list_names(recs, {}, tmp_path / "bad.json") == {}
    assert list_names(recs, {}, tmp_path / "missing.json") == {}
    assert list_names(recs, {}, None) == {}


@pytest.mark.skipif(not (GAMESDB.is_file() and COVERS_ZIP.is_file() and ART_CACHE.is_dir()),
                    reason="needs build/db/GAMES.DB, the Rings cover zip and the cover cache (local only)")
def test_every_games_list_entry_resolves_to_a_real_cover_offline():
    """cardbuild's chain offline with no DAT: the cover zip by name, then the cached retrohead / libretro covers."""
    recs, _, aliases = read_gamesdb(GAMESDB.read_bytes())
    by_key = {r.key: r for r in recs}
    names = list_names(recs, aliases)
    remote = RemoteArt(ART_CACHE, download=False)
    finder = CoverFinder(recs, aliases, CoverZip(COVERS_ZIP), remote, None)     # no DAT: the offline source tree
    doc = json.loads(GAMES_JSON.read_text(encoding="utf-8"))
    missing = []
    for g in doc["games"]:
        b = g["base"][0]
        key = next((k for k, ns in names.items() if b["redump"] in ns), None)
        assert key, f"{g['title']}: base {b['product']} has no GAMES.DB key"
        r = by_key[key]
        hit = finder.zip_member(r) or remote.retrohead(key)[0] or finder.libretro(r)[0]
        if not hit:
            missing.append(f"{g['title']} ({key})")
    assert not missing, f"no real cover offline: {missing}"
