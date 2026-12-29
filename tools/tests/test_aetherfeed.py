"""The feed as Aether's tools read it (omsat.aetherfeed): the channel, and which games are offered."""
import json

from omsat import aetherfeed


def entry(disc, ready=True, compat=1):
    return {"disc": disc, "title": "T " + disc, "match_id": "00000001", "aether_ready": ready, "aether_compat": compat}


def test_ready_games_at_our_compat_are_offered_and_never_a_relay_disc(tmp_path):
    doc = {"format": 1, "games": [entry("SBWH4"), entry("SBA", ready=False), entry("SBB", compat=4), entry("SBLB"), entry("SBNEW"),
                                  entry("SBOWN", compat=2), entry("SBNET", compat=3)]}
    methods = {"SBWH4": "lockstep", "SBLB": "relay"}          # SBNEW not in the vendored games.json yet: offered
    # compat 1: the old boot chain's discs, 2: our own, 3: with blocks (the Card Manager's FeedCompat, mkaether's FEED_COMPAT)
    assert [g["disc"] for g in aetherfeed.offered(doc, methods)] == ["SBWH4", "SBNEW", "SBOWN", "SBNET"]
    assert aetherfeed.offered(dict(doc, min_card_manager=aetherfeed.FEED_COMPAT + 1), methods) == []
    p = tmp_path / "games.json"
    p.write_text(json.dumps(doc))
    assert aetherfeed.load(p) == doc
    p.write_text(json.dumps({"format": 2, "games": []}))
    assert aetherfeed.load(p) is None
    assert aetherfeed.load(tmp_path / "missing.json") is None


def test_the_vendored_games_json_names_the_discs_that_are_no_lockstep_game():
    m = aetherfeed.methods()
    assert m.get("SBWH4") == "lockstep" and m.get("SBBOMB") == "lockstep" and m.get("SBDHL") == "lockstep"
    assert m.get("SBLINK") == "none"


ROOT = aetherfeed.ROOT


def test_the_built_in_channel_is_the_repositorys_channel_file():
    assert aetherfeed.DEFAULT_CHANNEL == json.loads((ROOT / "online" / "channel.json").read_text(encoding="utf-8"))
    assert aetherfeed.CHANNEL_URL == "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/channel.json"
    assert aetherfeed.URL == "https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/games.json"
    assert aetherfeed.BASE == "https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/"


def test_a_channel_that_leaves_the_repository_is_refused():
    ok = dict(aetherfeed.DEFAULT_CHANNEL, branch="next-1")
    assert aetherfeed.parse_channel(json.dumps(ok).encode()) == ok
    for bad in (dict(ok, format=2), dict(ok, branch="../main"), dict(ok, branch=""), dict(ok, feed="../x/games.json"),
                dict(ok, feed="/online/aether/games.json"), dict(ok, patches="online/aether/patches"),
                dict(ok, patches="online/elsewhere/"), dict(ok, helper="https://example.com/sbhelper.py"),
                {k: v for k, v in ok.items() if k != "games"}):
        assert aetherfeed.parse_channel(json.dumps(bad).encode()) is None, bad
    assert aetherfeed.parse_channel(b"not json") is None


def test_outside_a_checkout_the_feed_comes_from_the_channels_branch(monkeypatch):
    other = dict(aetherfeed.DEFAULT_CHANNEL, branch="next-1")
    feed = {"format": 1, "games": []}
    asked = []

    def fetch(url, timeout):
        asked.append(url)
        if url == aetherfeed.CHANNEL_URL:
            return json.dumps(other).encode()
        if url == "https://raw.githubusercontent.com/likeagfeld/Aether/next-1/online/aether/games.json":
            return json.dumps(feed).encode()
        raise OSError("404")
    monkeypatch.setattr(aetherfeed, "_fetch", fetch)
    monkeypatch.setattr(aetherfeed, "in_checkout", lambda: False)
    assert aetherfeed.load() == feed and len(asked) == 2
    monkeypatch.setattr(aetherfeed, "_fetch", lambda url, timeout: (_ for _ in ()).throw(OSError("offline")))
    assert aetherfeed.channel() == aetherfeed.DEFAULT_CHANNEL          # no channel: the built-in one (AO)


def test_in_a_checkout_the_feed_is_the_repositorys(monkeypatch):
    monkeypatch.setattr(aetherfeed, "_fetch", lambda url, timeout: (_ for _ in ()).throw(AssertionError("fetched " + url)))
    monkeypatch.setattr(aetherfeed, "in_checkout", lambda: True)
    assert aetherfeed.load() == json.loads((ROOT / "online" / "aether" / "games.json").read_text(encoding="utf-8"))


def test_our_feed_compat_is_mkaethers():
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "online" / "tools" / "mkaether.py").read_text(encoding="utf-8")
    assert int(re.search(r"(?m)^FEED_COMPAT = (\d+)", src).group(1)) == aetherfeed.FEED_COMPAT
