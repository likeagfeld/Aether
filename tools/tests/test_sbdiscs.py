"""omsat.sbdiscs and the mkpatches gate: Aether Online discs are switchboard's own, made by its mkonline.py at the pin,
and a patch is made only from such a disc."""
import hashlib
import json

import pytest

from omsat import mkpatches, sbdiscs


def test_every_aether_game_is_a_switchboard_disc_at_the_pin():
    games = json.loads((sbdiscs.ROOT / "online" / "games" / "aether_online_games.json").read_text(encoding="utf-8"))
    for g in games["games"]:
        e = sbdiscs.entry_by_match(g["match_id"])
        assert e is not None and e["method"] == g["mode"], g["title"]
        assert g["build"]["name"] == "%s at switchboard %s" % (e["disc"], sbdiscs.sbvendor.short()), g["title"]
        assert g["build"]["disc_track01_md5"] == e["track01_md5"], g["title"]


def test_the_list_names_every_disc_and_the_image_it_needs():
    lines = sbdiscs.listing()
    assert any(ln.startswith("SBDHL ") and "FE60B651" in ln and "cf92e7e4283e4b00a74855d5ec98a35f" in ln for ln in lines)
    assert not any(ln.startswith(("SBLOBBY", "SBLINK")) for ln in lines)


def test_mkpatches_takes_only_the_pinned_disc(monkeypatch):
    e = sbdiscs.entry_of("SBDHL")
    monkeypatch.setattr(mkpatches, "read_disc", lambda cue: (int(e["match_id"], 16), e["disc_title"]))
    other = b"not switchboard's Track 01"
    with pytest.raises(mkpatches.PatchError, match="not SBDHL's at switchboard"):
        mkpatches.switchboard_disc("x.cue", other)
    monkeypatch.setattr(mkpatches.hashlib, "md5", lambda b=b"": type("H", (), {"hexdigest": lambda s: e["track01_md5"]})())
    assert mkpatches.switchboard_disc("x.cue", other)["disc"] == "SBDHL"
    monkeypatch.setattr(mkpatches, "read_disc", lambda cue: (0x12345678, "X"))
    with pytest.raises(mkpatches.PatchError, match="not in switchboard's games.json"):
        mkpatches.switchboard_disc("x.cue", other)


def test_mkpatches_takes_a_FRONT_aether_disc_only_by_its_published_md5(monkeypatch):
    e = dict(sbdiscs.entry_of("SBDHL"), track01_md5_aether="ab42f98501f67351d09cd8b17352f906")
    monkeypatch.setattr(sbdiscs, "entry_by_match", lambda mid: e)
    monkeypatch.setattr(mkpatches, "read_disc", lambda cue: (int(e["match_id"], 16), e["disc_title"]))
    md5 = {"v": e["track01_md5_aether"]}
    monkeypatch.setattr(mkpatches.hashlib, "md5", lambda b=b"": type("H", (), {"hexdigest": lambda s: md5["v"]})())
    got = mkpatches.switchboard_disc("x.cue", b"t1")
    assert (got["front"], got["built_md5"]) == ("aether", e["track01_md5_aether"])
    md5["v"] = e["track01_md5"]
    got = mkpatches.switchboard_disc("x.cue", b"t1")
    assert (got["front"], got["built_md5"]) == ("switchboard", e["track01_md5"])
    e["track01_md5_aether"] = None                       # not published: never a pass
    md5["v"] = "ab42f98501f67351d09cd8b17352f906"
    with pytest.raises(mkpatches.PatchError, match="not SBDHL's at switchboard"):
        mkpatches.switchboard_disc("x.cue", b"t1")


def test_the_kit_builds_with_the_pinned_games_jsons_version_and_commit(tmp_path):
    """build.sh's git defaults would read this checkout (the kit's copy is inside it): SBLINK would carry Aether's commit."""
    env = sbdiscs._env(tmp_path, None)
    sb = sbdiscs.manifest()["switchboard"]
    assert (env["LOBBY_VERSION"], env["LT_COMMIT"]) == (sb["version"], sb["commit"]) == ("261204", "9b34645")
