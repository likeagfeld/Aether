"""ONLINE.MAN (omsat.onlineman): the card's switchboard discs for R11's lab mode, /aether/ONLINE.MAN on an Aether card,
/ONLINE.MAN at the root of a card without /aether. contract/fixtures/online_man.json holds this and the Card Manager's
OnlineManifest.cs (CliParityTests) to the same bytes."""
import base64
import hashlib
import json
import os
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from omsat import onlineman, online_idx
from test_online_idx import make_disc

FIX = Path(__file__).resolve().parents[2] / "contract" / "fixtures" / "online_man.json"
NOW = datetime(2026, 12, 4, 17, 23, 32, tzinfo=timezone.utc)


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def t1(folder: Path, stem: str) -> Path:
    return folder / (stem + " (Track 01).bin")


def aether_card(tmp_path: Path) -> Path:
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    return card


def games(*discs) -> dict:
    return {"schema": 2, "discs": [dict(zip(("disc", "match_id", "track01_md5", "track01_md5_aether"), d)) for d in discs]}


def parsed(card: Path, g: dict, **kw) -> dict:
    return json.loads(onlineman.build(card, NOW, g, aether="0.3-abc1234", commit="6218c4e", **kw))


def test_the_fixture_card_gives_the_same_bytes_as_the_card_manager(tmp_path):
    f = json.loads(FIX.read_text(encoding="utf-8"))
    now = datetime.strptime(f["written"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    for k, c in enumerate(f["cases"]):
        card = tmp_path / str(k)
        for rel, v in c["files"].items():
            p = card.joinpath(*rel.split("/"))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(v["text"].encode("ascii") if "text" in v else zlib.decompress(base64.b64decode(v["zlib_b64"])))
        (card / "aether").mkdir(exist_ok=True)
        if c["expect"] is None:
            with pytest.raises(onlineman.ManifestError):
                onlineman.build(card, now, c["games_json"], commit=f["commit"])
        else:
            assert onlineman.build(card, now, c["games_json"], commit=f["commit"]).decode("ascii") == c["expect"], c["name"]


def test_switchboard_commit_is_the_one_games_json_says_its_discs_were_built_from(tmp_path):
    """lab mode's gate compares it with games.json's "switchboard" "commit", which is the commit before the pin."""
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "Link Test", "SBLINK", 0x4C4E4B54, "LINK TEST")
    g = games(("SBLINK", "4C4E4B54", md5(t1(on / "Link Test", "SBLINK")), None))
    g["switchboard"] = {"version": "261204", "commit": "224742d"}
    assert json.loads(onlineman.build(card, NOW, g, aether="x"))["switchboard_commit"] == "224742d"
    for bad in ({}, {"commit": None}, {"commit": "not hex"}, "224742d"):
        g["switchboard"] = bad
        assert json.loads(onlineman.build(card, NOW, g, aether="x"))["switchboard_commit"] == onlineman.sbvendor.short()


def test_a_disc_both_fronts_make_alike_does_not_vote(tmp_path):
    """SBLINK: games.json gives it the same md5 for both fronts, so it sits on an aether-front card too."""
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "Link Test", "SBLINK", 0x4C4E4B54, "LINK TEST")
    make_disc(on / "Saturn Bomberman", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    link, bomb = md5(t1(on / "Link Test", "SBLINK")), md5(t1(on / "Saturn Bomberman", "SBBOMB"))
    g = games(("SBLINK", "4C4E4B54", link, link), ("SBBOMB", "885D2558", "0" * 32, bomb))
    assert parsed(card, g)["front"] == "aether"
    g = games(("SBLINK", "4C4E4B54", link, link), ("SBBOMB", "885D2558", bomb, "0" * 32))
    assert parsed(card, g)["front"] == "switchboard"
    g = games(("SBLINK", "4C4E4B54", link, link))                    # only discs alike in both: either front
    assert parsed(card, g)["front"] == "switchboard"
    g = games(("SBLINK", "4C4E4B54", "1" * 32, link))                # differing md5s: it votes, as any disc
    assert parsed(card, g)["front"] == "aether"


def test_fields_sorting_and_the_md5_of_the_file_on_the_card(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "Saturn Bomberman", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "Link Test", "SBLINK", 0x4C4E4B54, "LINK TEST")
    make_disc(on / "Guardian Heroes", "GH", 0xE7558C56, "GUARDIAN HEROES")
    g = games(("SBLINK", "4c4e4b54", md5(t1(on / "Link Test", "SBLINK")), None),
              ("SBBOMB", "885D2558", md5(t1(on / "Saturn Bomberman", "SBBOMB")), None),
              ("SBGH", "E7558C56", "f" * 32, None))      # games.json's md5 is not the card's: the card's is written
    m = parsed(card, g)
    assert list(m) == ["format", "front", "aether_build", "switchboard_commit", "games_json_schema", "written", "discs"]
    assert (m["format"], m["front"], m["aether_build"], m["switchboard_commit"], m["games_json_schema"], m["written"]) == \
        (1, "switchboard", "0.3-abc1234", "6218c4e", 2, "2026-12-04T17:23:32Z")
    assert [d["disc"] for d in m["discs"]] == ["SBBOMB", "SBGH", "SBLINK"]
    gh = m["discs"][1]
    assert gh == {"disc": "SBGH", "match_id": "E7558C56", "track01": "/AetherOnlineGames/Guardian Heroes/GH (Track 01).bin",
                  "track01_md5": md5(t1(on / "Guardian Heroes", "GH"))}
    # compact, ASCII, no newline
    raw = onlineman.build(card, NOW, g, aether="x", commit="y")
    assert raw == json.dumps(json.loads(raw), separators=(",", ":")).encode("ascii")
    assert not raw.endswith(b"\n")
    # md5 read at write time: change the file, the manifest follows
    with open(t1(on / "Guardian Heroes", "GH"), "ab") as fh:
        fh.write(b"\0")
    assert parsed(card, g)["discs"][1]["track01_md5"] == md5(t1(on / "Guardian Heroes", "GH"))


def test_the_front_every_known_disc_agrees_on(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "A", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "B", "SBLINK", 0x4C4E4B54, "LINK TEST")
    a, b = md5(t1(on / "A", "SBBOMB")), md5(t1(on / "B", "SBLINK"))
    assert parsed(card, games(("SBBOMB", "885D2558", "0" * 32, a), ("SBLINK", "4C4E4B54", "1" * 32, b)))["front"] == "aether"
    assert parsed(card, games(("SBBOMB", "885D2558", a, None), ("SBLINK", "4C4E4B54", b, None)))["front"] == "switchboard"
    # one unknown Track 01 does not vote
    assert parsed(card, games(("SBBOMB", "885D2558", "0" * 32, None), ("SBLINK", "4C4E4B54", "1" * 32, b)))["front"] == "aether"
    with pytest.raises(onlineman.ManifestError, match="different fronts"):
        parsed(card, games(("SBBOMB", "885D2558", a, None), ("SBLINK", "4C4E4B54", "1" * 32, b)))
    with pytest.raises(onlineman.ManifestError, match="no disc's Track 01"):
        parsed(card, games(("SBBOMB", "885D2558", "0" * 32, None), ("SBLINK", "4C4E4B54", "1" * 32, None)))


def test_a_disc_not_at_the_pin_and_sblobby_are_left_out(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "A", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "Mine", "MINE", 0x12345678, "MY OWN PORT")
    notes = []
    m = json.loads(onlineman.build(card, NOW, games(("SBBOMB", "885D2558", md5(t1(on / "A", "SBBOMB")), None),
                                                     ("SBLOBBY", None, "2" * 32, None)), aether="v", commit="c", log=notes.append))
    assert [d["disc"] for d in m["discs"]] == ["SBBOMB"]
    assert any("12345678" in n for n in notes)


def test_over_4096_bytes_is_refused_and_an_old_file_removed(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    entries = []
    for k in range(30):
        mid = 0x10000000 + k
        name = "A Rather Long Online Game Folder Name %02d" % k
        make_disc(on / name, "D%02d" % k, mid, "GAME %d" % k)
        entries.append(("SBD%02d" % k, "%08X" % mid, md5(t1(on / name, "D%02d" % k)), None))
    out = card / "aether" / "ONLINE.MAN"
    out.write_bytes(b"{}")
    with pytest.raises(onlineman.ManifestError, match="over the 4096"):
        onlineman.write(card, NOW, games(*entries))
    assert not out.exists()
    # under the limit it is written whole
    assert len(onlineman.write(card, NOW, games(*entries[:5]))) <= onlineman.MAX
    assert json.loads(out.read_bytes())["format"] == 1


def test_a_non_ascii_path_is_refused(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "Bomberman é", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    with pytest.raises(onlineman.ManifestError, match="ASCII"):
        parsed(card, games(("SBBOMB", "885D2558", md5(t1(on / "Bomberman é", "SBBOMB")), None)))


def test_the_root_fallback_on_a_card_without_aether(tmp_path):
    card = tmp_path / "sbcard"
    on = card / "online"
    make_disc(on / "SBBOMB", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "SBLINK", "SBLINK", 0x4C4E4B54, "LINK TEST")
    g = games(("SBBOMB", "885D2558", md5(t1(on / "SBBOMB", "SBBOMB")), None), ("SBLINK", "4C4E4B54", md5(t1(on / "SBLINK", "SBLINK")), None))
    assert onlineman.path_of(card) == card / "ONLINE.MAN"
    onlineman.write(card, NOW, g)
    m = json.loads((card / "ONLINE.MAN").read_bytes())
    assert [d["track01"] for d in m["discs"]] == ["/online/SBBOMB/SBBOMB (Track 01).bin", "/online/SBLINK/SBLINK (Track 01).bin"]
    assert not (card / "aether").exists()
    # an Aether card never writes the root one, and reads AetherOnlineGames, not /online
    (card / "aether").mkdir()
    assert onlineman.path_of(card) == card / "aether" / "ONLINE.MAN"
    assert onlineman.write(card, NOW, g) is None and not (card / "aether" / "ONLINE.MAN").exists()


def test_no_discs_removes_the_file(tmp_path):
    card = aether_card(tmp_path)
    (card / "aether" / "ONLINE.MAN").write_bytes(b"{}")
    assert onlineman.write(card, NOW, games()) is None
    assert not (card / "aether" / "ONLINE.MAN").exists()


def test_aether_build_comes_from_the_cards_autoboot_iso(tmp_path):
    iso = tmp_path / "autoboot.iso"
    iso.write_bytes(b"\0junk Aether 0.3 007dafb-dirty 2026-11-30\0")
    assert onlineman.build_of_iso(iso) == "0.3-007dafb"
    iso.write_bytes(b"\0Aether 0.3 dev\0")
    assert onlineman.build_of_iso(iso) == "0.3-dev"
    iso.write_bytes(b"\0nothing\0")
    assert onlineman.build_of_iso(iso) is None
    assert onlineman.aether_build(tmp_path).startswith("0.3-")       # no build string: this checkout's


def test_online_idx_writes_it_with_online_idx(tmp_path):
    """The shipped pin's games.json (schema 1): a disc whose Track 01 is not the pin's is refused, ONLINE.IDX written."""
    card = aether_card(tmp_path)
    make_disc(card / "AetherOnlineGames" / "SBLINK", "SBLINK", 0x4C4E4B54, "LINK TEST")
    assert online_idx.main([str(card)]) == 1
    assert (card / "aether" / "ONLINE.IDX").read_bytes().startswith(b"4C4E4B54 ")
    assert not (card / "aether" / "ONLINE.MAN").exists()


def test_a_full_switchboard_card_and_the_4096_limit(tmp_path, monkeypatch, capsys):
    """Every disc of the pinned games.json with a match id, laid out as switchboard makes them (/online/<DISC>/<DISC>.cue,
    Track 01 "<source cue stem> SWITCHBOARD (Track 01).bin": the DISC for a hooked disc, the image name for a relay
    one): its size is printed, and it fits the limit (it did not with each disc's cue path in it)."""
    pinned = json.loads(onlineman.sbmanifest.KEPT.read_text(encoding="utf-8"))
    card = tmp_path / "full"
    on = card / "online"
    for d in pinned["discs"]:
        if not d.get("match_id"):
            continue
        folder = on / d["disc"]
        make_disc(folder, d["disc"], int(d["match_id"], 16), d["disc"])
        stem = d["source"]["image"].split(",")[0] if d.get("method") == "relay" and d.get("source") else d["disc"]
        name = stem + " SWITCHBOARD (Track 01).bin"
        t1(folder, d["disc"]).rename(folder / name)
        (folder / (d["disc"] + ".cue")).write_bytes(b'FILE "%s" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' % name.encode())
        d["track01_md5"] = md5(folder / name)
    monkeypatch.setattr(onlineman, "MAX", 1 << 20)
    size = len(onlineman.build(card, NOW, pinned))
    with capsys.disabled():
        print("\nfull switchboard card at %s: %d discs, ONLINE.MAN %d bytes (limit 4096)" % (
            onlineman.sbvendor.short(), sum(1 for d in pinned["discs"] if d.get("match_id")), size))
    monkeypatch.setattr(onlineman, "MAX", 4096)
    assert size <= 4096
    assert len(onlineman.build(card, NOW, pinned)) == size


def _fixture_card(f: dict, d: Path) -> Path:
    for rel, v in f["cases"][f["md5_cache"]["case"]]["files"].items():
        p = d.joinpath(*rel.split("/"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(v["text"].encode("ascii") if "text" in v else zlib.decompress(base64.b64decode(v["zlib_b64"])))
    (d / "aether").mkdir(exist_ok=True)
    for rel, ns in f["md5_cache"]["mtime_ns"].items():
        os.utime(d.joinpath(*rel.split("/")), ns=(ns, ns))
    return d


def test_the_md5_cache_fixture_gives_the_same_bytes_and_reads_as_the_card_manager(tmp_path):
    f = json.loads(FIX.read_text(encoding="utf-8"))
    now = datetime.strptime(f["written"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    games_json = f["cases"][f["md5_cache"]["case"]]["games_json"]
    for k, c in enumerate(f["md5_cache"]["cases"]):
        card = _fixture_card(f, tmp_path / str(k))
        cache = onlineman.Md5Cache(None if c["cache_in"] is None else onlineman.Md5Cache.parse(c["cache_in"].encode("ascii")))
        assert onlineman.build(card, now, games_json, commit=f["commit"], cache=cache).decode("ascii") == c["expect"], c["name"]
        assert sorted(cache.reads) == c["reads"], c["name"]
        assert cache.data().decode("ascii") == c["cache_out"], c["name"]


@pytest.fixture
def counted(monkeypatch):
    """Track 01s read whole, and files written, by onlineman.write."""
    reads, writes = [], []
    md5, replace = onlineman._md5, onlineman._replace
    monkeypatch.setattr(onlineman, "_md5", lambda p: (reads.append(Path(p).name), md5(p))[1])
    monkeypatch.setattr(onlineman, "_replace", lambda p, d: (writes.append(Path(p).name), replace(p, d))[1])
    return reads, writes


@pytest.fixture
def two_discs(tmp_path, monkeypatch):
    """An Aether card with two discs, and their games.json, which online-man reads as the pinned one."""
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "A", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "B", "SBLINK", 0x4C4E4B54, "LINK TEST")
    g = games(("SBBOMB", "885D2558", md5(t1(on / "A", "SBBOMB")), None), ("SBLINK", "4C4E4B54", md5(t1(on / "B", "SBLINK")), None))
    kept = tmp_path / "games.json"
    kept.write_text(json.dumps(g), encoding="utf-8")
    monkeypatch.setattr(onlineman.sbmanifest, "KEPT", kept)
    return card, on, g


def test_the_cache_skips_reads_and_nothing_is_written_when_nothing_changed(two_discs, counted):
    reads, writes = counted
    card, on, g = two_discs
    first = onlineman.write(card, NOW, g)
    assert sorted(reads) == ["SBBOMB (Track 01).bin", "SBLINK (Track 01).bin"] and sorted(writes) == ["ONLINE.MAN", "ONLINE.MD5"]
    cache = (card / "aether" / "ONLINE.MD5").read_bytes()
    assert cache.startswith(b"ONLINE.MD5 1\n") and cache.count(b"\n") == 3
    reads.clear(), writes.clear()
    later = datetime(2026, 12, 5, tzinfo=timezone.utc)
    notes = []
    assert onlineman.write(card, later, g, log=notes.append) is not None
    assert reads == [] and writes == []                       # a hit reads nothing; the same discs write nothing
    assert any("not written again" in n for n in notes)
    assert (card / "aether" / "ONLINE.MAN").read_bytes() == first
    # online-man always writes it (a new written time), from the cache
    assert onlineman.main([str(card)]) == 0
    assert reads == [] and writes == ["ONLINE.MAN"]
    assert (card / "aether" / "ONLINE.MAN").read_bytes() != first


def test_a_changed_size_or_mtime_is_read_again(two_discs, counted):
    reads, writes = counted
    card, on, g = two_discs
    onlineman.write(card, NOW, g)
    p = t1(on / "A", "SBBOMB")
    st = p.stat()
    reads.clear(), writes.clear()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))      # same bytes, a new time: read again
    onlineman.write(card, NOW, g)
    assert reads == ["SBBOMB (Track 01).bin"] and writes == ["ONLINE.MD5"]   # the same md5: ONLINE.MAN as it was
    reads.clear(), writes.clear()
    with open(p, "r+b") as fh:                                 # a new size, the old time
        fh.seek(0, 2)
        fh.write(b"\0" * 2352)
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    m = json.loads(onlineman.write(card, NOW, g))
    assert reads == ["SBBOMB (Track 01).bin"] and sorted(writes) == ["ONLINE.MAN", "ONLINE.MD5"]
    assert m["discs"][0]["track01_md5"] == md5(p)


def test_a_removed_disc_drops_out_and_rehash_reads_every_one(two_discs, counted):
    reads, writes = counted
    card, on, g = two_discs
    onlineman.write(card, NOW, g)
    import shutil
    shutil.rmtree(on / "B")
    reads.clear(), writes.clear()
    m = json.loads(onlineman.write(card, NOW, g))
    assert reads == [] and sorted(writes) == ["ONLINE.MAN", "ONLINE.MD5"]
    assert [d["disc"] for d in m["discs"]] == ["SBBOMB"]
    assert b"SBLINK" not in (card / "aether" / "ONLINE.MD5").read_bytes()
    reads.clear(), writes.clear()
    assert onlineman.main([str(card), "--rehash"]) == 0
    assert reads == ["SBBOMB (Track 01).bin"]
    # no discs: both go
    shutil.rmtree(on / "A")
    assert onlineman.write(card, NOW, g) is None
    assert not (card / "aether" / "ONLINE.MAN").exists() and not (card / "aether" / "ONLINE.MD5").exists()


def test_a_refusal_keeps_the_md5s_read(two_discs, counted):
    reads, writes = counted
    card, on, g = two_discs
    bad = games(("SBBOMB", "885D2558", "0" * 32, None), ("SBLINK", "4C4E4B54", "1" * 32, None))
    with pytest.raises(onlineman.ManifestError):
        onlineman.write(card, NOW, bad)
    assert len(reads) == 2 and writes == ["ONLINE.MD5"]
    reads.clear()
    onlineman.write(card, NOW, g)
    assert reads == []


def test_a_cache_that_does_not_parse_counts_as_empty():
    assert onlineman.Md5Cache.parse(b"") == {} and onlineman.Md5Cache.parse(b"\xff\xfe") == {}
    assert onlineman.Md5Cache.parse(b"ONLINE.MD5 1\n" + b"a" * 32 + b" 01 5 /x\n" + b"b" * 32 + b" 1 5 /y\n") == {"/y": (1, 5, "b" * 32)}


# 2026-12-10 (the AETHER card, div-4 set): a writer at another switchboard pin refused the card's unchanged discs ("no
# disc's Track 01 ...") and deleted its ONLINE.MAN, so lab mode's S0 gate stopped with "no card manifest". A refusal now
# keeps an older ONLINE.MAN that still describes the card exactly (every readable switchboard disc on it, by Track 01 path
# and md5, and nothing else); the lab's gate still compares its switchboard_commit and md5s with the lab's own pin.
def two_pins(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "SBWH4P", "SBWH4P", 0x32EDF8AD, "WINTER HEAT 4P")
    make_disc(on / "SBBOMBP", "SBBOMBP", 0x20EB4DDD, "SATURN BOMBERMAN")
    wh, bomb = md5(t1(on / "SBWH4P", "SBWH4P")), md5(t1(on / "SBBOMBP", "SBBOMBP"))
    built_at = games(("SBWH4", "32EDF8AD", wh, "a" * 32), ("SBBOMB", "20EB4DDD", bomb, "b" * 32))
    built_at["switchboard"] = {"version": "261204", "commit": "9b34645"}
    other = games(("SBWH4", "32EDF8AD", "c" * 32, "d" * 32), ("SBBOMB", "20EB4DDD", "e" * 32, "f" * 32))
    other["switchboard"] = {"version": "261204", "commit": "c27068b"}
    return card, on, built_at, other


def test_a_writer_at_another_pin_keeps_a_manifest_that_still_describes_the_card(tmp_path):
    card, on, built_at, other = two_pins(tmp_path)
    out = card / "aether" / "ONLINE.MAN"
    old = onlineman.write(card, NOW, built_at)
    assert out.read_bytes() == old and json.loads(old)["front"] == "switchboard"
    with pytest.raises(onlineman.ManifestError, match="no disc's Track 01"):
        onlineman.write(card, NOW, other)           # the card is unchanged: only the pin differs
    assert out.is_file(), "a refusal at another pin deleted an ONLINE.MAN that still matches every disc on the card"
    assert out.read_bytes() == old


def test_a_refusal_after_a_disc_changed_still_removes_the_stale_manifest(tmp_path):
    """The case the delete exists for (aef4797e: never a manifest of discs no longer there)."""
    card, on, built_at, other = two_pins(tmp_path)
    out = card / "aether" / "ONLINE.MAN"
    onlineman.write(card, NOW, built_at)
    make_disc(on / "SBWH4P", "SBWH4P", 0x32EDF8AD, "WINTER HEAT 4P REBUILT")   # its Track 01 is different now
    with pytest.raises(onlineman.ManifestError):
        onlineman.write(card, NOW, other)
    assert not out.exists()


def test_a_refusal_after_a_disc_was_added_or_removed_still_removes_the_manifest(tmp_path):
    for change in ("added", "removed"):
        card, on, built_at, other = two_pins(tmp_path / change)
        out = card / "aether" / "ONLINE.MAN"
        onlineman.write(card, NOW, built_at)
        if change == "added":
            make_disc(on / "SBLINK", "SBLINK", 0x4C4E4B54, "LINK TEST")      # a disc the old manifest never listed
        else:
            for p in (on / "SBBOMBP").iterdir():
                p.unlink()
        with pytest.raises(onlineman.ManifestError):
            onlineman.write(card, NOW, other)
        assert not out.exists(), change


def test_a_hidden_folders_disc_is_not_in_the_manifest_nor_kept_by_it(tmp_path):
    """The ONLINE.IDX rule (a "."-prefixed folder is hidden) holds for ONLINE.MAN too: its disc is neither listed nor
    counted when a refusal checks whether an older manifest still describes the card."""
    card, on, built_at, other = two_pins(tmp_path)
    make_disc(on / ".SBWH4P.bak-20261203", "SBWH4P", 0x32EDF8AD, "WINTER HEAT 4P OLD")
    out = card / "aether" / "ONLINE.MAN"
    old = onlineman.write(card, NOW, built_at)
    assert sorted(d["track01"].split("/")[2] for d in json.loads(old)["discs"]) == ["SBBOMBP", "SBWH4P"]
    with pytest.raises(onlineman.ManifestError):
        onlineman.write(card, NOW, other)
    assert out.read_bytes() == old                  # the hidden disc does not make the card look changed
