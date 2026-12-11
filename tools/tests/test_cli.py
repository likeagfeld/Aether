import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from omsat import artpak, buckets, cardbuild, cli, discsets, makeonline, mkpatches
from omsat.check import check_bytes
from omsat.gamesdb import GameRecord, gamesdb_version, read_gamesdb, write_gamesdb
from omsat.iphdr import make_system_id
from omsat.libidx import read_libidx
from omsat.sourceimage import open_image

FIX = Path(__file__).resolve().parents[2] / "contract" / "fixtures"
TOOLS = Path(__file__).resolve().parents[1]


# ---------------- parity fixtures ----------------

def test_user_disc_sets_fixture():
    for c in json.loads((FIX / "discset_edits.json").read_text(encoding="utf-8"))["cases"]:
        items = [tuple(x) for x in c["items"]]
        edits = discsets.parse_overrides(c["useredit"])
        assert discsets.write_overrides(edits) == c["expect_written"], c["name"]
        got = [[0, False, it[2], it[3]] for it in items]
        for s, r in enumerate(discsets.resolve(items, edits)):
            total = max(d for _, d, _ in r["members"])
            for i, d, a in r["members"]:
                got[i] = [s + 1, a, d if r["user"] else items[i][2], total if r["user"] else items[i][3]]
        assert got == c["expect"], c["name"]


def test_no_user_sets_is_the_detection_rule_byte_for_byte():
    cases = json.loads((FIX / "discsets.json").read_text(encoding="utf-8"))["cases"]
    items = [(c["path"], c["product"], c["disc"], c["total"]) for c in cases]
    flags = discsets.assign(items)
    got = [0] * len(items)
    for s, r in enumerate(discsets.resolve(items, [])):
        for i, _, a in r["members"]:
            got[i] = (s + 1) << 4 | (discsets.FLAG_ALT if a else 0)
    assert got == flags


def test_art_merged_forward_fixture():
    old, new = (FIX / "merge.old.art.pak").read_bytes(), (FIX / "merge.new.art.pak").read_bytes()
    out = artpak.merge_forward(old, new, 20261119)
    assert out == (FIX / "merge.out.art.pak").read_bytes() and check_bytes(out) == []
    ents = {(e["key"], e["disc"]): e for e in artpak.read_artpak(out)}
    assert ents[("GS-9001", 0)]["flags"] & artpak.F_HERO and ents[("GS-9001", 0)]["flags"] & artpak.F_SQUARE
    assert ents[("T-4507G", 1)]["flags"] & artpak.F_JP
    assert ("MK-81009", 0) not in ents
    assert artpak.merge_forward(b"junk", new, 1) == new


def test_buckets_fixture(tmp_path):
    f = json.loads((FIX / "buckets.json").read_text(encoding="utf-8"))
    assert all(buckets.is_retail_code(c) for c in f["retail"])
    assert not any(buckets.is_retail_code(c) for c in f["not_retail"])
    for p, a, want in f["region"]:
        assert buckets.region(p, a) == want, (p, a)
    for n, want in f["clean_name"]:
        assert buckets.clean_name(n) == want
    for k, g in enumerate(f["gather"]):
        root = tmp_path / str(k)
        for d in g["discs"]:
            p = root.joinpath(*d[0].split("/"))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"")
        got = [[i.frm, i.folder, i.name, i.target, i.discs, i.why] for i in buckets.gather(root, [buckets.Disc(*d) for d in g["discs"]])]
        assert got == g["expect"], g["name"]


def test_source_images_fixture(tmp_path):
    for k, c in enumerate(json.loads((FIX / "source_images.json").read_text(encoding="utf-8"))["cases"]):
        d = tmp_path / str(k)
        d.mkdir()
        for n, sz in c["files"].items():
            (d / n).write_bytes(bytes(sz))
        if c["text"] is not None:
            (d / c["open"]).write_bytes(c["text"].encode("latin-1"))
        img = open_image(d / c["open"])
        if c["expect"] is None:
            assert img is None, c["name"]
            continue
        e = c["expect"]
        assert img.kind == e["kind"]
        assert [[t.no, t.mode, t.file.name, t.file_type, t.offset, t.length, t.iso, [list(i) for i in t.indices], t.extra,
                 t.whole_file, t.raw_length] for t in img.tracks] == e["tracks"], c["name"]
        names = makeonline.track_names({"folder": "Game (USA)"}, {"file": "Game (USA) (Track 01).bin"}, img)
        assert {str(k): v for k, v in names.items()} == e["names"]
        assert img.made_cue("Game (USA) (Track 01).bin", names) == e["cue"]


# ---------------- the entry point ----------------

def test_help_lists_every_command():
    r = subprocess.run([sys.executable, "-m", "omsat", "--help"], capture_output=True, text=True, cwd=TOOLS)
    assert r.returncode == 0
    for c in cli.HANDLERS:
        assert f"  {c} " in r.stdout, c
    assert sorted(c for c, _ in cli.COMMANDS) == sorted(cli.HANDLERS)
    r = subprocess.run([sys.executable, "-m", "omsat", "nope"], capture_output=True, text=True, cwd=TOOLS)
    assert r.returncode == 2 and "unknown command" in r.stderr


# ---------------- a card, end to end ----------------

def _iso(p: Path, product: str, device: str, area: str = "U"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(make_system_id(product=product, device=device, area=area, title="T") + b"\0" * 2048)


def _built_card(tmp_path: Path, monkeypatch) -> Path:
    card = tmp_path / "card"
    _iso(card / "Games" / "Daytona USA" / "daytona.iso", "GS-9001", "CD-1/1", "JTUE")
    Image.new("RGB", (80, 80), (0, 0, 255)).save(card / "Games" / "Daytona USA" / "BOX.TGA")
    _iso(card / "Games" / "Tr" / "Disc A.iso", "T-4507G", "CD-1/1", "J")       # a translation: both headers say 1/1
    _iso(card / "Games" / "Tr" / "Disc B.iso", "T-4507G", "CD-1/1", "J")
    _iso(card / "Games" / "Homebrew" / "hb.iso", "", "CD-1/1")
    monkeypatch.setattr(cardbuild, "ensure_font", lambda path, download: (Path("fake.ttf"), "fake"))
    monkeypatch.setattr(cardbuild, "render_jp", lambda text, font: ((16, 16, bytes(range(128))), False))
    (card / "aether").mkdir()
    (card / "aether" / "GAMES.DB").write_bytes((FIX / "tiny.games.db").read_bytes())
    return card


def test_rebuild_keeps_covers_match_overrides_and_disc_sets(tmp_path, monkeypatch):
    card = _built_card(tmp_path, monkeypatch)
    cli.rebuild(card, 20261203, online=False)
    ents = {(e["key"], e["disc"]): e for e in artpak.read_artpak((card / "aether" / "ART.PAK").read_bytes())}
    assert ents[("GS-9001", 0)]["flags"] & artpak.F_HERO                 # from BOX.TGA
    # the BOX.TGA goes; the cover the card already had is kept (Save changes' merge)
    (card / "Games" / "Daytona USA" / "BOX.TGA").unlink()
    # "Match to game..." on the homebrew disc, and a set of the two 1/1 discs, as the Card Manager writes them
    (card / "Games" / "Broken").mkdir()
    (card / "Games" / "Broken" / "broken.iso").write_bytes(b"\0" * 100)       # no readable header: forced all the same
    (card / "aether" / "USEREDIT.INI").write_text("[MATCH]\nGames/Homebrew/hb.iso=T-8113H\nGames/Broken/broken.iso=GS-9001\n",
                                                  encoding="utf-8")
    assert cli.main(["discset", str(card), "link", "Tr", "Games/Tr/Disc B.iso=2", "Games/Tr/Disc A.iso=1", "--no-rebuild"]) == 0
    text = (card / "aether" / "USEREDIT.INI").read_text(encoding="utf-8")
    assert "[MATCH]\nGames/Homebrew/hb.iso=T-8113H\nGames/Broken/broken.iso=GS-9001\n" in text and "Games/Tr/Disc B.iso=2 Tr\n" in text
    rep = cli.rebuild(card, 20261203, online=False)
    assert rep["match_overrides"] == 2 and rep["user_disc_sets"] == 1
    ents = {(e["key"], e["disc"]): e for e in artpak.read_artpak((card / "aether" / "ART.PAK").read_bytes())}
    assert ents[("GS-9001", 0)]["flags"] & artpak.F_HERO
    lib = {e.path: e for e in read_libidx((card / "aether" / "LIBRARY.IDX").read_bytes())[0]}
    assert lib["Games/Homebrew/hb.iso"].key == "T-8113H" and lib["Games/Broken/broken.iso"].key == "GS-9001"
    a, b = lib["Games/Tr/Disc A.iso"], lib["Games/Tr/Disc B.iso"]
    assert (a.sets >> 4, a.disc, a.disc_total) == (1, 1, 2) and (b.sets >> 4, b.disc, b.disc_total) == (1, 2, 2)
    for n in ("LIBRARY.IDX", "GAMES.DB", "ART.PAK"):
        assert check_bytes((card / "aether" / n).read_bytes()) == [], n
    assert not list((card / "aether").glob("*.omsat-new")) and not (card / "aether" / "report.json").exists()
    # split it up again
    assert cli.main(["discset", str(card), "forget", "Tr", "--no-rebuild"]) == 0
    assert cli.main(["discset", str(card), "split", "Games/Tr/Disc A.iso", "--no-rebuild"]) == 0
    text = (card / "aether" / "USEREDIT.INI").read_text(encoding="utf-8")
    assert "[DISCSETS]\nGames/Tr/Disc A.iso=0\n" in text and "Tr\n" not in text.split("[DISCSETS]")[1].replace("Tr/", "")


def test_upgrade_db_rewrites_version_1(tmp_path, monkeypatch):
    from test_gamesdb import _v1
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    recs = [GameRecord("GS-9001", "Daytona USA", year=1995)]
    (card / "aether" / "GAMES.DB").write_bytes(_v1(recs, [], {}, 20261117))
    assert cli.main(["upgrade-db", str(card)]) == 0
    data = (card / "aether" / "GAMES.DB").read_bytes()
    assert gamesdb_version(data) == 2 and data == write_gamesdb(recs, [], {}, 20261117)
    assert cli.main(["upgrade-db", str(card)]) == 0 and (card / "aether" / "GAMES.DB").read_bytes() == data


def test_old_vibemenu_card_is_refused(tmp_path):
    (tmp_path / "vibemenu").mkdir()
    try:
        cli.main(["rebuild", str(tmp_path)])
    except SystemExit as e:
        assert "vibemenu" in str(e)
    else:
        raise AssertionError("not refused")


def test_gather_moves_and_carries_paths(tmp_path, monkeypatch):
    card = tmp_path / "card"
    _iso(card / "!_NETLINK STUFF" / "Duke" / "duke.iso", "MK-81071", "CD-1/1", "U")
    _iso(card / "!_NETLINK STUFF" / "Coup" / "coup.iso", "", "CD-1/1", "U")
    _iso(card / "Games" / "Daytona" / "d.iso", "GS-9001", "CD-1/1", "JTUE")
    (card / "aether").mkdir()
    (card / "aether" / "FAVS.TXT").write_text("!_NETLINK STUFF/Duke/duke.iso\nGames/Daytona/d.iso\n", encoding="utf-8")
    (card / "aether" / "USEREDIT.INI").write_text("[MATCH]\n!_NETLINK STUFF/Coup/coup.iso=GS-9001\n", encoding="utf-8")
    items = buckets.gather(card, buckets.card_discs(card))
    assert sorted((i.frm, i.target) for i in items) == [("!_NETLINK STUFF/Coup", "homebrew"), ("!_NETLINK STUFF/Duke", "usa")]
    moves = [(i.frm, buckets._join(buckets.folder_of(i.target), i.name), i.folder) for i in items]
    p = buckets.plan(card, moves)
    assert p.ok, p.errors
    log = []
    buckets.execute(card, p, log)
    assert (card / "XBAND & NetLink" / "USA" / "Duke" / "duke.iso").is_file()
    assert (card / "Online Homebrew" / "Coup" / "coup.iso").is_file()
    assert (card / "aether" / "FAVS.TXT").read_text(encoding="utf-8") == "XBAND & NetLink/USA/Duke/duke.iso\nGames/Daytona/d.iso\n"
    assert "Online Homebrew/Coup/coup.iso=GS-9001" in (card / "aether" / "USEREDIT.INI").read_text(encoding="utf-8")
    assert (card / "XBAND & NetLink" / "FOLDER.PNG").is_file() and (card / "Online Homebrew" / "FOLDER.PNG").is_file()
    # nothing is ever moved onto a name
    _iso(card / "Elsewhere" / "Duke" / "duke.iso", "MK-81071", "CD-1/1", "U")
    bad = buckets.plan(card, [("Elsewhere/Duke", "XBAND & NetLink/USA/Duke", True)])
    assert not bad.ok and "already exists" in bad.errors[0]


def test_make_online_from_a_merged_image(tmp_path, monkeypatch):
    t1 = (bytes(range(256)) * 40)[:2352 * 4]
    audio = b"\x11" * 2352 * 3
    src = tmp_path / "src"
    src.mkdir()
    (src / "game.bin").write_bytes(t1 + audio)
    (src / "game.cue").write_text('FILE "game.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                                  '  TRACK 02 AUDIO\n    INDEX 00 00:00:04\n    INDEX 01 00:00:05\n', encoding="latin-1")
    target = bytearray(t1)
    target[100:110] = b"AETHERONLN"
    bps = mkpatches.encode(t1, bytes(target))
    h = mkpatches.header(bps)
    games = tmp_path / "games"
    (games / "patches").mkdir(parents=True)
    (games / "patches" / "game.bps").write_bytes(bps)
    lst = {"games": [{"name": "Game", "folder": "Game (USA)", "base": [{"redump": "Game (USA)", "track01": {"size": len(t1)}}],
                      "patches": [{"url": "patches/game.bps", "patch_crc32": "%08X" % h["patch_crc"],
                                   "source": {"crc32": "%08X" % h["source_crc"], "size": len(t1)},
                                   "target": {"crc32": "%08X" % h["target_crc"], "size": len(target)},
                                   "file": "Game (USA) (Track 01).bin"}]}]}
    (games / "list.json").write_text(json.dumps(lst), encoding="utf-8")
    out = tmp_path / "out"
    _iso(src / "other.iso", "MK-1", "CD-1/1")
    assert makeonline.run([str(src)], None, out, games / "list.json", log=lambda *_: None) == 0
    d = out / "Game (USA)"
    assert (d / "Game (USA) (Track 01).bin").read_bytes() == bytes(target)
    assert (d / "Game (USA) (Track 02).bin").read_bytes() == audio
    assert (d / "Game (USA).cue").read_bytes().decode("latin-1") == (
        'FILE "Game (USA) (Track 01).bin" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n'
        'FILE "Game (USA) (Track 02).bin" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:00:01\r\n')
    msgs = []
    assert makeonline.run([str(src / "game.cue")], None, out, games / "list.json", log=msgs.append) == 1
    assert any("already there" in m for m in msgs)
    assert "Game: Game (USA)" in makeonline.listing(games / "list.json")[0]


def test_prepare_installs_the_release_and_keeps_the_cards_edits(tmp_path, monkeypatch):
    from omsat.lnchhdr import make_header
    card = _built_card(tmp_path, monkeypatch)
    (card / "menu.bin").write_bytes(b"official")
    (card / "aether" / "USEREDIT.INI").write_text("[DISCSETS]\nGames/Tr/Disc A.iso=1 Tr\nGames/Tr/Disc B.iso=2 Tr\n", encoding="utf-8")
    (card / "aether" / "FAVS.TXT").write_text("Games/Daytona USA/daytona.iso\n", encoding="utf-8")
    rel = tmp_path / "release"
    rel.mkdir()
    (rel / "autoboot.iso").write_bytes(make_system_id(product="AETHER", title="AETHER") + b"\0" * 2048)
    body = b"\x09\x00" * 64
    (rel / "LAUNCHER.BIN").write_bytes(make_header(body) + body)
    for n in ("VRTILES.BIN", "LOADBG.BIN"):
        (rel / n).write_bytes((FIX.parents[1] / "menu" / "app" / "assets" / n).read_bytes())
    (rel / "GAMES.DB").write_bytes((FIX / "tiny.games.db").read_bytes())
    (rel / "jp_titles.json").write_text(json.dumps({"T-4507G": "グランディア"}), encoding="utf-8")
    assert cli.main(["prepare", str(card), "--release", str(rel)]) == 0
    a = card / "aether"
    assert (card / "autoboot.iso").read_bytes() == (rel / "autoboot.iso").read_bytes()
    assert (card / "menu.bin").read_bytes() == b"official"
    assert (a / "LAUNCHER.BIN").read_bytes() == (rel / "LAUNCHER.BIN").read_bytes()
    for n in ("LIBRARY.IDX", "GAMES.DB", "ART.PAK", "CHEATS.PAK"):
        assert check_bytes((a / n).read_bytes()) == [], n
    assert (a / "FAVS.TXT").read_text(encoding="utf-8") == "Games/Daytona USA/daytona.iso\n"
    assert (a / "ONLINE.IDX").is_file() and not (a / "report.json").exists()
    assert cli.main(["check", str(card)]) == 0
    lib = {e.path: e for e in read_libidx((a / "LIBRARY.IDX").read_bytes())[0]}
    assert lib["Games/Tr/Disc B.iso"].sets >> 4 == 1 and lib["Games/Tr/Disc B.iso"].disc == 2
    # an older menu image is refused before anything is written
    (rel / "autoboot.iso").write_bytes(make_system_id(product="VIBEMENU", title="VIBEMENU") + b"\0" * 2048)
    try:
        cli.main(["prepare", str(card), "--release", str(rel)])
    except SystemExit as e:
        assert "not an Aether menu image" in str(e)
    else:
        raise AssertionError("not refused")


def test_covers_set_export_and_import(tmp_path, monkeypatch):
    card = _built_card(tmp_path, monkeypatch)
    (card / "Games" / "Daytona USA" / "BOX.TGA").unlink()
    cli.rebuild(card, 20261203, online=False)
    img = tmp_path / "cover.png"
    Image.new("RGB", (100, 140), (255, 0, 0)).save(img)
    assert cli.main(["covers", str(card), "set", "Games/Daytona USA/daytona.iso", str(img)]) == 0
    tga = (card / "Games" / "Daytona USA" / "BOX.TGA").read_bytes()
    assert tga[2] == 2 and tga[16] == 32 and tga[17] == 0x28 and len(tga) == 18 + 100 * 140 * 4
    assert tga[18:22] == bytes([0, 0, 255, 255])                            # BGRA
    ents = {(e["key"], e["disc"]): e for e in artpak.read_artpak((card / "aether" / "ART.PAK").read_bytes())}
    assert ents[("GS-9001", 0)]["flags"] & artpak.F_HERO
    # two discs share Games/Tr: no shared BOX.TGA
    assert cli.main(["covers", str(card), "set", "Games/Tr/Disc A.iso", str(img), "--no-rebuild"]) == 1
    assert not (card / "Games" / "Tr" / "BOX.TGA").exists()
    out = tmp_path / "export"
    assert cli.main(["covers", str(card), "export", str(out)]) == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == ["Daytona USA [GS-9001].png"]
    (card / "Games" / "Daytona USA" / "BOX.TGA").unlink()
    assert cli.main(["covers", str(card), "import", str(out), "--no-rebuild"]) == 0
    assert (card / "Games" / "Daytona USA" / "BOX.TGA").is_file()
