import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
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
    return {"schema": 2, "discs": [dict(zip(("disc", "match_id", "track01_md5"), d)) for d in discs]}


def doc(raw: bytes) -> dict:
    """The header with "discs" the list of records."""
    head, recs = onlineman.parse(raw)
    return dict(head, discs=recs)


def parsed(card: Path, g: dict, **kw) -> dict:
    return doc(onlineman.build(card, NOW, g, aether="0.3-abc1234", commit="6218c4e", **kw))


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
    g = games(("SBLINK", "4C4E4B54", md5(t1(on / "Link Test", "SBLINK"))))
    g["switchboard"] = {"version": "261204", "commit": "224742d"}
    assert doc(onlineman.build(card, NOW, g, aether="x"))["switchboard_commit"] == "224742d"
    for bad in ({}, {"commit": None}, {"commit": "not hex"}, "224742d"):
        g["switchboard"] = bad
        assert doc(onlineman.build(card, NOW, g, aether="x"))["switchboard_commit"] == onlineman.sbmanifest.BUILT


def test_fields_sorting_and_the_md5_of_the_file_on_the_card(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "Saturn Bomberman", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "Link Test", "SBLINK", 0x4C4E4B54, "LINK TEST")
    make_disc(on / "Guardian Heroes", "GH", 0xE7558C56, "GUARDIAN HEROES")
    g = games(("SBLINK", "4c4e4b54", md5(t1(on / "Link Test", "SBLINK"))),
              ("SBBOMB", "885D2558", md5(t1(on / "Saturn Bomberman", "SBBOMB"))),
              ("SBGH", "E7558C56", "f" * 32))      # games.json's md5 is not the card's: the card's is written
    raw = onlineman.build(card, NOW, g, aether="0.3-abc1234", commit="6218c4e")
    head = json.loads(raw[:onlineman.HEAD])
    assert list(head) == ["format", "aether_build", "switchboard_commit", "games_json_schema", "written", "discs"]
    assert tuple(head.values()) == (2, "0.3-abc1234", "6218c4e", 2, "2026-12-04T17:23:32Z", 3)
    m = doc(raw)
    assert [d["disc"] for d in m["discs"]] == ["SBBOMB", "SBGH", "SBLINK"]
    gh = m["discs"][1]
    assert gh == {"disc": "SBGH", "match_id": "E7558C56", "track01": "/AetherOnlineGames/Guardian Heroes/GH (Track 01).bin",
                  "track01_md5": md5(t1(on / "Guardian Heroes", "GH"))}
    # fixed blocks: the header, then a record per disc, each compact JSON padded with spaces to its "\n"
    assert len(raw) == onlineman.HEAD + 3 * onlineman.REC == 256 + 3 * 384
    blocks = [raw[:256]] + [raw[256 + i * 384:256 + (i + 1) * 384] for i in range(3)]
    for b in blocks:
        t = b[:-1].rstrip(b" ")
        assert b.endswith(b"\n") and b.count(b"\n") == 1 and t == json.dumps(json.loads(t), separators=(",", ":")).encode("ascii")
    assert json.loads(blocks[2]) == gh
    # md5 read at write time: change the file, the manifest follows
    with open(t1(on / "Guardian Heroes", "GH"), "ab") as fh:
        fh.write(b"\0")
    assert parsed(card, g)["discs"][1]["track01_md5"] == md5(t1(on / "Guardian Heroes", "GH"))


def test_a_disc_off_the_pin_goes_in_and_none_at_the_pin_is_refused(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "A", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "B", "SBLINK", 0x4C4E4B54, "LINK TEST")
    a, b = md5(t1(on / "A", "SBBOMB")), md5(t1(on / "B", "SBLINK"))
    m = parsed(card, games(("SBBOMB", "885D2558", "0" * 32), ("SBLINK", "4C4E4B54", b)))
    assert [(d["disc"], d["track01_md5"]) for d in m["discs"]] == [("SBBOMB", a), ("SBLINK", b)]
    with pytest.raises(onlineman.ManifestError, match="no disc's Track 01"):
        parsed(card, games(("SBBOMB", "885D2558", "0" * 32), ("SBLINK", "4C4E4B54", "1" * 32)))


def test_a_disc_not_at_the_pin_and_sblobby_are_left_out(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "A", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "Mine", "MINE", 0x12345678, "MY OWN PORT")
    notes = []
    m = doc(onlineman.build(card, NOW, games(("SBBOMB", "885D2558", md5(t1(on / "A", "SBBOMB"))),
                                                     ("SBLOBBY", None, "2" * 32)), aether="v", commit="c", log=notes.append))
    assert [d["disc"] for d in m["discs"]] == ["SBBOMB"]
    assert any("12345678" in n for n in notes)


def card_of(tmp_path: Path, n: int, name: str = "A Rather Long Online Game Folder Name %03d") -> tuple[Path, dict]:
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    entries = []
    for k in range(n):
        mid = 0x10000000 + k
        make_disc(on / (name % k), "D%03d" % k, mid, "GAME %d" % k)
        entries.append(("SBD%03d" % k, "%08X" % mid, md5(t1(on / (name % k), "D%03d" % k))))
    return card, games(*entries)


def read_like_a_saturn(path: Path) -> list[dict]:
    """A reader with one fixed buffer of a block: the header, then each record by its offset."""
    buf = bytearray(max(onlineman.HEAD, onlineman.REC))
    with open(path, "rb") as f:
        assert f.readinto(memoryview(buf)[:onlineman.HEAD]) == onlineman.HEAD
        n = json.loads(bytes(buf[:onlineman.HEAD]))["discs"]
        out = []
        for i in range(n):
            f.seek(onlineman.HEAD + i * onlineman.REC)
            assert f.readinto(memoryview(buf)[:onlineman.REC]) == onlineman.REC
            out.append(json.loads(bytes(buf[:onlineman.REC])))
        assert f.read(1) == b""
    return out


@pytest.mark.parametrize("n", [25, 30, 200])
def test_any_number_of_discs_is_written_and_read_a_record_at_a_time(tmp_path, n):
    """25 discs made 4.8 KB of format 1, over the 4,096 the disc read: refused, and the card had no ONLINE.MAN."""
    card, g = card_of(tmp_path, n)
    out = card / "aether" / "ONLINE.MAN"
    data = onlineman.write(card, NOW, g)
    assert out.read_bytes() == data and len(data) == onlineman.HEAD + n * onlineman.REC
    recs = read_like_a_saturn(out)
    assert [r["disc"] for r in recs] == ["SBD%03d" % k for k in range(n)]
    assert recs == doc(data)["discs"]
    assert all(r["track01_md5"] == d["track01_md5"] for r, d in zip(recs, g["discs"]))


def test_a_record_too_long_for_its_block_is_refused_and_an_old_file_removed(tmp_path):
    card, g = card_of(tmp_path, 1)
    out = card / "aether" / "ONLINE.MAN"
    out.write_bytes(b"{}")
    g["discs"][0]["disc"] = "SB" + "X" * 300
    with pytest.raises(onlineman.ManifestError, match="block holds"):
        onlineman.write(card, NOW, g)
    assert not out.exists()
    g["discs"][0]["disc"] = "SB" + "X" * 150
    assert len(onlineman.write(card, NOW, g)) == onlineman.HEAD + onlineman.REC


def test_parse_takes_only_whole_format_2_blocks(tmp_path):
    card, g = card_of(tmp_path, 2)
    data = onlineman.build(card, NOW, g, aether="x", commit="y")
    assert len(onlineman.parse(data)[1]) == 2
    for bad in (None, b"", b"{}", data[:-1], data + b" ", data[:onlineman.HEAD] + data[onlineman.HEAD + onlineman.REC:],
                data.replace(b'"format":2', b'"format":1'), data[:-1] + b" "):
        assert onlineman.parse(bad) is None


def test_a_non_ascii_path_is_refused(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "Bomberman é", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    with pytest.raises(onlineman.ManifestError, match="ASCII"):
        parsed(card, games(("SBBOMB", "885D2558", md5(t1(on / "Bomberman é", "SBBOMB")))))


def test_the_root_fallback_on_a_card_without_aether(tmp_path):
    card = tmp_path / "sbcard"
    on = card / "AetherOnlineGames"
    make_disc(on / "SBBOMB", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "SBLINK", "SBLINK", 0x4C4E4B54, "LINK TEST")
    g = games(("SBBOMB", "885D2558", md5(t1(on / "SBBOMB", "SBBOMB"))), ("SBLINK", "4C4E4B54", md5(t1(on / "SBLINK", "SBLINK"))))
    assert onlineman.path_of(card) == card / "ONLINE.MAN"
    onlineman.write(card, NOW, g)
    m = doc((card / "ONLINE.MAN").read_bytes())
    assert [d["track01"] for d in m["discs"]] == ["/AetherOnlineGames/SBBOMB/SBBOMB (Track 01).bin",
                                                  "/AetherOnlineGames/SBLINK/SBLINK (Track 01).bin"]
    assert not (card / "aether").exists()
    (card / "aether").mkdir()
    assert onlineman.path_of(card) == card / "aether" / "ONLINE.MAN"


def test_the_old_online_folder_is_not_read(tmp_path):
    card = aether_card(tmp_path)
    make_disc(card / "online" / "SBBOMB", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    g = games(("SBBOMB", "885D2558", md5(t1(card / "online" / "SBBOMB", "SBBOMB"))))
    assert onlineman.write(card, NOW, g) is None
    shutil.rmtree(card / "aether")
    assert onlineman.write(card, NOW, g) is None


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


def test_aether_build_carries_a_beta_number(tmp_path):
    iso = tmp_path / "autoboot.iso"
    iso.write_bytes(b"\0junk Aether 0.3 007dafb beta1\0")
    assert onlineman.build_of_iso(iso) == "0.3-beta1-007dafb"
    iso.write_bytes(b"\0Aether 0.3 007dafb-dirty 2026-11-30 beta12\0")
    assert onlineman.build_of_iso(iso) == "0.3-beta12-007dafb"
    iso.write_bytes(b"\0Aether 0.3 dev beta2\0")
    assert onlineman.build_of_iso(iso) == "0.3-beta2-dev"


def test_online_idx_writes_it_with_online_idx(tmp_path):
    """The shipped pin's games.json (schema 1): a disc whose Track 01 is not the pin's is refused, ONLINE.IDX written."""
    card = aether_card(tmp_path)
    make_disc(card / "AetherOnlineGames" / "SBLINK", "SBLINK", 0x4C4E4B54, "LINK TEST")
    assert online_idx.main([str(card)]) == 1
    assert (card / "aether" / "ONLINE.IDX").read_bytes().startswith(b"4C4E4B54 ")
    assert not (card / "aether" / "ONLINE.MAN").exists()


def test_a_full_switchboard_card(tmp_path, capsys):
    pinned = json.loads(onlineman.sbmanifest.KEPT.read_text(encoding="utf-8"))
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    n = 0
    for d in pinned["discs"]:
        if not d.get("match_id"):
            continue
        folder = on / d["name"]
        make_disc(folder, d["disc"], int(d["match_id"], 16), d["disc"])
        name = d["name"] + " (Track 01).bin"
        t1(folder, d["disc"]).rename(folder / name)
        (folder / (d["disc"] + ".cue")).write_bytes(b'FILE "%s" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' % name.encode())
        d["track01_md5"] = md5(folder / name)
        n += 1
    data = onlineman.write(card, NOW, pinned)
    with capsys.disabled():
        print("\nfull switchboard card at %s: %d discs, ONLINE.MAN %d bytes" % (onlineman.sbmanifest.BUILT, n, len(data)))
    assert n >= 25 and len(data) == onlineman.HEAD + n * onlineman.REC
    assert len(read_like_a_saturn(card / "aether" / "ONLINE.MAN")) == n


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
    g = games(("SBBOMB", "885D2558", md5(t1(on / "A", "SBBOMB"))), ("SBLINK", "4C4E4B54", md5(t1(on / "B", "SBLINK"))))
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
    m = doc(onlineman.write(card, NOW, g))
    assert reads == ["SBBOMB (Track 01).bin"] and sorted(writes) == ["ONLINE.MAN", "ONLINE.MD5"]
    assert m["discs"][0]["track01_md5"] == md5(p)


def test_a_removed_disc_drops_out_and_rehash_reads_every_one(two_discs, counted):
    reads, writes = counted
    card, on, g = two_discs
    onlineman.write(card, NOW, g)
    import shutil
    shutil.rmtree(on / "B")
    reads.clear(), writes.clear()
    m = doc(onlineman.write(card, NOW, g))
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
    bad = games(("SBBOMB", "885D2558", "0" * 32), ("SBLINK", "4C4E4B54", "1" * 32))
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
    built_at = games(("SBWH4", "32EDF8AD", wh), ("SBBOMB", "20EB4DDD", bomb))
    built_at["switchboard"] = {"version": "261204", "commit": "9b34645"}
    other = games(("SBWH4", "32EDF8AD", "c" * 32), ("SBBOMB", "20EB4DDD", "e" * 32))
    other["switchboard"] = {"version": "261204", "commit": "c27068b"}
    return card, on, built_at, other


def test_a_writer_at_another_pin_keeps_a_manifest_that_still_describes_the_card(tmp_path):
    card, on, built_at, other = two_pins(tmp_path)
    out = card / "aether" / "ONLINE.MAN"
    old = onlineman.write(card, NOW, built_at)
    assert out.read_bytes() == old
    with pytest.raises(onlineman.ManifestError, match="no disc's Track 01"):
        onlineman.write(card, NOW, other)           # the card is unchanged: only the pin differs
    assert out.is_file(), "a refusal at another pin deleted an ONLINE.MAN that still matches every disc on the card"
    assert out.read_bytes() == old


def test_a_list_that_knows_no_disc_on_the_card_keeps_a_manifest_that_still_describes_it(tmp_path):
    """A rebuild's match ids are new: a writer whose games list knows none of the card's discs builds nothing, and
    it must not remove an ONLINE.MAN that says exactly what is on the card (2026-12-23: Save changes did)."""
    card, on, built_at, other = two_pins(tmp_path)
    out = card / "aether" / "ONLINE.MAN"
    old = onlineman.write(card, NOW, built_at)
    assert onlineman.write(card, NOW, games(("SBDH", "A18DD9A0", "d" * 32))) is None     # knows neither disc
    assert out.is_file(), "a writer that knows none of the discs deleted an ONLINE.MAN that still matches every one"
    assert out.read_bytes() == old
    make_disc(on / "SBWH4P", "SBWH4P", 0x32EDF8AD, "WINTER HEAT 4P REBUILT")   # a disc changed: it no longer describes the card
    assert onlineman.write(card, NOW, games(("SBDH", "A18DD9A0", "d" * 32))) is None
    assert not out.exists()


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
    assert sorted(d["track01"].split("/")[2] for d in doc(old)["discs"]) == ["SBBOMBP", "SBWH4P"]
    with pytest.raises(onlineman.ManifestError):
        onlineman.write(card, NOW, other)
    assert out.read_bytes() == old                  # the hidden disc does not make the card look changed


# Which disc is at the pin once a room program can be changed in place: OnlineManifest.cs's rule (OnlineManifestPinTests),
# on the same made-up discs: A, B = A after a room update, N = A without a stamp.
@pytest.fixture(scope="module")
def room_discs(tmp_path_factory):
    out = tmp_path_factory.mktemp("rooms") / "discs"
    root = FIX.parents[2]
    r = subprocess.run([sys.executable, "-I", str(root / "manager/VibeMenuCardManager.Tests/Online/roomdisc_vectors.py"),
                        str(root / "online/tools"), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out, json.loads((out / "info.json").read_text())


@pytest.fixture
def made(room_discs, tmp_path, monkeypatch):
    out, info = room_discs

    class Made:
        mid = info["A"]["stamp"][16:24].upper()

        def track(self, name):
            return out / name / info[name]["track"]

        def card(self, name):
            card = tmp_path / ("card" + name)
            (card / "aether").mkdir(parents=True)
            shutil.copytree(out / name, card / "AetherOnlineGames" / "Made")
            return card

        def row(self, name, state, **kw):
            s = info[name]["stamp"].upper()
            r = {"id": s[40:48], "game": "v0.1", "data": s[24:32], "build": s[32:40], "body": info[name]["body_md5"], "state": state}
            return {k: v for k, v in dict(r, **kw).items() if v is not None}

        def rooms(self, *rows):
            return {self.mid: list(rows)}

        def games(self, name="A"):
            return games(("SBMADE", self.mid, md5(self.track(name))))

        def at_pin(self, card, rooms, g=None):
            try:
                onlineman.build(card, NOW, g or self.games(), aether="x", rooms=rooms)
                return True
            except onlineman.ManifestError as e:
                assert "no disc's Track 01" in str(e)
                return False
    return Made()


def test_a_disc_updated_in_place_is_at_the_pin_by_its_body_its_data_and_its_room_program(made):
    a, b = made.row("A", "fine"), made.row("B", "newest")
    card = made.card("B")
    assert not made.at_pin(card, None)
    assert not made.at_pin(card, made.rooms(made.row("A", "fine", body=None), made.row("B", "newest", body=None)))
    assert made.at_pin(card, made.rooms(a, b))
    raw = onlineman.build(card, NOW, made.games(), aether="x", rooms=made.rooms(a, b))
    assert doc(raw)["discs"][0]["track01_md5"] == md5(made.track("B"))      # the file's own md5
    for wrong in ({"id": "11111111"}, {"body": "5" * 32}, {"data": "12345678"}):
        assert not made.at_pin(card, made.rooms(a, made.row("B", "newest", **wrong))), wrong


def test_a_disc_whose_room_program_is_retired_or_not_listed_is_not_at_the_pin_whatever_its_track_md5(made):
    card = made.card("A")                                                   # its Track 01 is the one games.json lists
    assert made.at_pin(card, None)
    assert made.at_pin(card, made.rooms(made.row("A", "fine"), made.row("B", "newest")))
    assert not made.at_pin(card, made.rooms(made.row("A", "retired"), made.row("B", "newest")))
    assert not made.at_pin(card, made.rooms(made.row("B", "newest")))


def test_the_body_is_computed_and_a_disc_without_a_stamp_goes_by_its_track_md5(made):
    rooms = made.rooms(made.row("A", "fine"), made.row("B", "newest"))
    card = made.card("B")
    t = card / "AetherOnlineGames" / "Made" / made.track("B").name
    raw = bytearray(t.read_bytes())
    raw[30 * 2352 + 16 + 100] ^= 1                                          # another file's byte; the stamp still names the listed body
    t.write_bytes(raw)
    assert not made.at_pin(card, rooms)
    n = made.card("N")
    assert not made.at_pin(n, rooms)
    assert made.at_pin(n, rooms, made.games("N"))


def feed_of(tmp_path, made, *rows, **kw):
    p = tmp_path / "feed.json"
    p.write_text(json.dumps({"format": 1, "games": [dict({"disc": "SBMADE", "match_id": made.mid, "aether_ready": True,
                                                            "aether_compat": 2, "rooms": list(rows)}, **kw)]}))
    return str(p)


def test_online_man_and_online_idx_take_the_rows_from_the_feed(made, tmp_path, monkeypatch):
    kept = tmp_path / "games.json"
    kept.write_text(json.dumps(made.games()), encoding="utf-8")
    monkeypatch.setattr(onlineman.sbmanifest, "KEPT", kept)
    card = made.card("B")
    man = card / "aether" / "ONLINE.MAN"
    good = feed_of(tmp_path, made, made.row("A", "fine"), made.row("B", "newest"))
    assert onlineman.main([str(card), "--dry-run", "--feed", good]) == 0 and not man.exists()
    assert onlineman.main([str(card), "--feed", good]) == 0 and md5(made.track("B")).encode() in man.read_bytes()
    man.unlink()
    assert online_idx.main([str(card), "--feed", good]) == 0 and man.exists()
    man.unlink()
    assert onlineman.main([str(card), "--feed", feed_of(tmp_path, made, made.row("A", "newest"))]) == 1 and not man.exists()


def test_rows_that_do_not_read_are_no_rows(made, tmp_path):
    from omsat import aetherfeed
    a, b = made.row("A", "fine"), made.row("B", "newest")
    get = lambda *rows, **kw: aetherfeed.rooms(aetherfeed.load(feed_of(tmp_path, made, *rows, **kw)))
    assert get(a, b) == {made.mid: [a, b]}
    for bad in ((), (a,), (b, b), (made.row("A", "newest"), b), (made.row("A", "old"), b), (a, dict(b, body="5")),
                (a, dict(b, id="xyz")), (a, dict(b, data=None))):
        assert get(*bad) == {}, bad
    assert get(a, b, aether_ready=False) == {}                              # a game that is not offered
    assert aetherfeed.rooms(None) == {}
