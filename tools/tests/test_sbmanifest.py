import json
import re

from omsat import sbmanifest as S


def test_every_aether_entry_is_in_the_pinned_manifest_or_an_own_port():
    games = json.loads(S.GAMES.read_text(encoding="utf-8"))
    problems, notes = S.check(games, json.loads(S.KEPT.read_text(encoding="utf-8")))
    assert problems == []
    assert sum("own port" in n for n in notes) == len(S.OWN_PORTS)
    assert any("SATURN BOMBERMAN: per_saturn 2 here, 1" in n and n.endswith("kept") for n in notes)


def test_a_missing_id_or_an_unkept_disagreement_is_flagged():
    manifest = {"discs": [{"disc": "SBX", "match_id": "00000001", "method": "lockstep", "seats": 4, "min_players": 2,
                           "players_per_saturn": 1}]}
    games = {"games": [{"match_id": "00000001", "title": "X", "seats": 2, "min_players": 2, "per_saturn": 1},
                       {"match_id": "00000002", "title": "NEW", "seats": 2, "min_players": 2, "per_saturn": 1}]}
    problems, _ = S.check(games, manifest)
    assert len(problems) == 2
    assert "seats 2 here, 4" in problems[0]
    assert "00000002 NEW: match id not in" in problems[1]


def test_the_lists_pin_is_a_commit_and_the_manifest_follows_it(monkeypatch):
    games = json.loads(S.GAMES.read_text(encoding="utf-8"))
    assert re.match(r"^[0-9a-f]{7,40}$", games["switchboard"])
    assert S.pin_of({"games": []}) == S.PIN
    assert S.manifest_for({"switchboard": S.PIN}) == json.loads(S.KEPT.read_text(encoding="utf-8"))
    asked = []

    class Body:
        def __init__(self, url): asked.append(url)
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"schema":1,"discs":[]}'

    monkeypatch.setattr(S.urllib.request, "urlopen", lambda url, timeout=0: Body(url))
    assert S.manifest_for({"switchboard": "abcdef1"}) == {"schema": 1, "discs": []}
    assert asked == ["https://raw.githubusercontent.com/R11/switchboard/abcdef1/games.json"]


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

    class Body:
        def __init__(self, url): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"schema":3,"discs":[]}'

    monkeypatch.setattr(S.urllib.request, "urlopen", lambda url, timeout=0: Body(url))
    try:
        S.manifest_for({"switchboard": "abcdef1"})
    except S.SchemaError as e:
        assert "schema 3" in str(e)
    else:
        raise AssertionError("schema 3 taken")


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
