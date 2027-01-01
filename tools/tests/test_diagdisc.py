"""omsat.diagdisc: omsat prepare puts the Aether Online Diagnostics Tool on a card as the Card Manager does
(Core/Online/DiagnosticsDisc.cs, DiagnosticsDiscTests): its name, files and rules match."""
from pathlib import Path

from omsat import diagdisc
from test_online_idx import make_disc

NAME = "Aether Online Diagnostics Tool"


def _disc(tmp: Path, title="AETHER ONLINE DIAGNOSTICS TOOL") -> bytes:
    make_disc(tmp / ".d", "SBLINK", diagdisc.MATCH_ID, title)
    b = next((tmp / ".d").glob("*.bin")).read_bytes()
    for p in (tmp / ".d").iterdir():
        p.unlink()
    (tmp / ".d").rmdir()
    return b


def test_not_held_a_card_gets_the_built_disc(tmp_path, monkeypatch):
    monkeypatch.setattr(diagdisc, "BUILT", tmp_path / "SBLINK.bin")
    (tmp_path / "SBLINK.bin").write_bytes(b"x")
    assert diagdisc.built() == b"x"
    card = tmp_path / "card"
    assert diagdisc.ensure(card, diagdisc.built()) == [f"{NAME}: written"]
    assert (card / "AetherOnlineGames" / NAME / f"{NAME} (Track 1).bin").read_bytes() == b"x"


def test_its_name_is_games_jsons():
    assert diagdisc.name() == NAME


def test_a_card_gets_it_a_matching_copy_stays_a_stale_one_is_replaced(tmp_path):
    card = tmp_path / "card"
    b = _disc(tmp_path)
    assert diagdisc.ensure(card, b) == [f"{NAME}: written"]
    d = card / "AetherOnlineGames" / NAME
    assert (d / f"{NAME} (Track 1).bin").read_bytes() == b
    assert (d / f"{NAME}.cue").read_text() == f'FILE "{NAME} (Track 1).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
    assert diagdisc.ensure(card, b) == []
    b2 = _disc(tmp_path, "AETHER DIAGNOSTICS 2")
    assert diagdisc.ensure(card, b2) == [f"{NAME}: written"]
    assert (d / f"{NAME} (Track 1).bin").read_bytes() == b2


def test_an_older_copy_goes_a_game_stays_and_none_built_writes_nothing(tmp_path):
    card = tmp_path / "card"
    online = card / "AetherOnlineGames"
    make_disc(online / "SBLINK", "SBLINK", diagdisc.MATCH_ID, "LINK TEST")
    make_disc(online / "Saturn Bomberman (Aether)", "SBBOMB", 0x20EB4DDD, "SATURN BOMBERMAN")
    assert diagdisc.ensure(card, None) == []
    assert (online / "SBLINK").is_dir()
    steps = diagdisc.ensure(card, _disc(tmp_path))
    assert steps == [f"{NAME}: written", f"SBLINK: removed (the {NAME} replaces it)"]
    assert not (online / "SBLINK").exists() and (online / "Saturn Bomberman (Aether)").is_dir()


def test_the_adapters_tool_is_put_beside_it_and_is_no_online_game(tmp_path):
    from omsat.online_idx import _reader
    card, name = tmp_path / "card", "Aether WiFi Adapter Tool"
    b = bytes(2352 * 40)                    # mkdisc.py without --match: no game's data
    assert diagdisc.ensure_tool(card, None) == [] and not card.exists()
    assert diagdisc.ensure_tool(card, b) == [f"{name}: written"]
    d = card / "AetherOnlineGames" / name
    assert (d / f"{name} (Track 1).bin").read_bytes() == b
    assert diagdisc.ensure_tool(card, b) == []
    assert _reader()(str(d / f"{name}.cue")) is None
