"""R11's feed as Aether's tools read it (omsat.aetherfeed): which games are offered."""
import json

from omsat import aetherfeed


def entry(disc, ready=True, compat=1):
    return {"disc": disc, "title": "T " + disc, "match_id": "00000001", "aether_ready": ready, "aether_compat": compat}


def test_ready_games_at_our_compat_are_offered_and_never_a_relay_disc(tmp_path):
    doc = {"format": 1, "games": [entry("SBWH4"), entry("SBA", ready=False), entry("SBB", compat=2), entry("SBLB"), entry("SBNEW")]}
    methods = {"SBWH4": "lockstep", "SBLB": "relay"}          # SBNEW not in the vendored games.json yet: offered
    assert [g["disc"] for g in aetherfeed.offered(doc, methods)] == ["SBWH4", "SBNEW"]
    p = tmp_path / "games.json"
    p.write_text(json.dumps(doc))
    assert aetherfeed.load(p) == doc
    p.write_text(json.dumps({"format": 2, "games": []}))
    assert aetherfeed.load(p) is None
    assert aetherfeed.load(tmp_path / "missing.json") is None


def test_the_vendored_games_json_names_its_relay_discs():
    m = aetherfeed.methods()
    assert m.get("SBWH4") == "lockstep" and m.get("SBBOMB") == "lockstep" and m.get("SBDHL") == "lockstep"
    assert "relay" in m.values()
