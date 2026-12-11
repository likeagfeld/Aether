import json
import re

from omsat import sbmanifest as S


def test_check_wants_every_offered_game_lockstep_in_the_manifest_with_its_seats():
    m = {"schema": 2, "discs": [{"disc": "SBWH4", "match_id": "5AD43FB7", "method": "lockstep", "seats": 4, "min_players": 2, "players_per_saturn": 1},
                                {"disc": "SBLB", "match_id": "EFE3800B", "method": "relay", "seats": 2, "min_players": 2, "players_per_saturn": 1}]}
    ok = {"disc": "SBWH4", "match_id": "5ad43fb7", "seats": 4, "min_players": 2, "players_per_saturn": 1}
    assert S.check([ok], m) == []
    got = S.check([dict(ok, seats=3), {"disc": "SBLB", "match_id": "EFE3800B", "seats": 2, "min_players": 2, "players_per_saturn": 1},
                   {"disc": "SBX", "match_id": "00000001"}], m)
    assert len(got) == 3 and "seats 3" in got[0] and "relay" in got[1] and "not in" in got[2]


def test_the_pin_is_the_card_managers():
    cs = (S.ROOT / "manager" / "VibeMenuCardManager.Core" / "Online" / "SwitchboardManifest.cs").read_text(encoding="utf-8")
    assert re.search(r'Commit = "([0-9a-f]+)"', cs).group(1) == S.PIN


def test_the_kept_copy_is_the_vendored_games_json():
    assert S.KEPT == S.ROOT / "online" / "switchboard" / "games.json"
    assert S.PIN == S.sbvendor.pin()["commit"][:7]


def test_schema_1_and_2_are_read_and_another_is_refused(monkeypatch):
    assert S.taken({"schema": 1, "discs": []}) == {"schema": 1, "discs": []}
    assert S.taken({"schema": 2, "discs": []}) == {"schema": 2, "discs": []}
    for bad in ({"schema": 3, "discs": []}, {"discs": []}, {"schema": "2", "discs": []}, {"schema": True}, []):
        try:
            S.taken(bad)
        except S.SchemaError:
            continue
        raise AssertionError(bad)


def test_front_of_tells_the_two_fronts_and_an_absent_aether_md5_never_matches():
    two = {"track01_md5": "4ba5756164abb5ec76b5134e475f79e9", "track01_md5_aether": "ab42f98501f67351d09cd8b17352f906"}
    assert S.front_of(two, "4ba5756164abb5ec76b5134e475f79e9") == "switchboard"
    assert S.front_of(two, "AB42F98501F67351D09CD8B17352F906") == "aether"
    assert S.front_of(two, "0" * 32) is None
    for unpublished in ({"track01_md5": "4ba5756164abb5ec76b5134e475f79e9", "track01_md5_aether": None},
                        {"track01_md5": "4ba5756164abb5ec76b5134e475f79e9"}):
        assert S.front_of(unpublished, "ab42f98501f67351d09cd8b17352f906") is None
        assert S.front_of(unpublished, None) is None
        assert S.front_of(unpublished, "") is None
