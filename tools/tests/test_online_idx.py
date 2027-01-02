import json
import struct
from pathlib import Path

from omsat import online_idx
from omsat.gamesdb import GameRecord, write_gamesdb
from omsat.libidx import Folder, LibEntry, write_libidx

PAYLOAD_FMT = ">4sIIHBB32s24s24s96s12sIII"      # mkdisc.py's


def _rec(name, lba, size, is_dir):
    n = name.encode()
    r = bytearray(33 + len(n) + (len(n) + 1) % 2)
    r[0] = len(r)
    r[2:6], r[6:10] = struct.pack("<I", lba), struct.pack(">I", lba)
    r[10:14], r[14:18] = struct.pack("<I", size), struct.pack(">I", size)
    r[25] = 2 if is_dir else 0
    r[32] = len(n)
    r[33:33 + len(n)] = n
    return bytes(r)


def make_disc(folder: Path, stem: str, match_id: int, title: str, ip_title: bytes = b"", image=("XBAND", "XBAND.BIN")):
    """A switchboard disc as mkdisc.py lays it out (the helper tests' make_disc); ip_title goes in the system IP; image:
    the switchboard image's folder and file."""
    folder.mkdir(parents=True, exist_ok=True)
    pad4 = lambda b: b + b"\0" * (-len(b) % 4)
    lib, ip, fld = b"L" * 1001, b"I" * 0x200, b"F" * 77
    blob = pad4(b"\x00" * 100 + b"FDP2" + b"\x11" * 300)
    blob += struct.pack(PAYLOAD_FMT, b"FDP2", 0x10004, match_id, 7, 0, 0, title.encode()[:31], b"#121#", b"#021#", b"",
                        b"SATURN-IO", len(lib), len(ip), len(fld))
    blob += pad4(lib) + pad4(ip) + pad4(fld)
    sysip = bytearray(2048)
    sysip[0:16], sysip[0x60:0x60 + len(ip_title)] = b"SEGA SEGASATURN ", ip_title
    pvd = bytearray(2048)
    pvd[0], pvd[1:6], pvd[6] = 1, b"CD001", 1
    pvd[156:156 + 34] = _rec("\0", 18, 2048, True)
    root = _rec("\0", 18, 2048, True) + _rec("\1", 18, 2048, True) + _rec(image[0], 19, 2048, True)
    xdir = _rec("\0", 19, 2048, True) + _rec("\1", 18, 2048, True) + _rec(image[1] + ";1", 20, len(blob), False)
    sectors = {0: bytes(sysip), 16: bytes(pvd), 18: root, 19: xdir}
    for k in range(0, len(blob), 2048):
        sectors[20 + k // 2048] = blob[k:k + 2048]
    with open(folder / (stem + " (Track 01).bin"), "wb") as f:
        for lba in range(max(sectors) + 2):
            f.write(b"\0" + b"\xff" * 10 + b"\0" * 4 + b"\1" + sectors.get(lba, b"").ljust(2048, b"\0") + b"\0" * 288)
    (folder / (stem + ".cue")).write_text('FILE "%s (Track 01).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' % stem)


def card_with(tmp_path: Path) -> Path:
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    on = card / "AetherOnlineGames"
    make_disc(on / "Die Hard Arcade 2P (USA)", "DH", 0xFE60B651, "DIE HARD ARCADE 2P", b"DIE HARD ARCADE")
    make_disc(on / "SBTANK", "SBTANK", 0x543DEA01, "DEATH TANK ZWEI", b"DUKE NUKEM 3D")
    make_disc(on / "NOTITLE", "NOTITLE", 0x7, "")
    make_disc(on / "BARE", "BARE", 0x8, "")
    # the library: every disc keyed to a base game, Death Tank's to Duke Nukem 3D (its disc), one with no title at all
    (card / "aether" / "GAMES.DB").write_bytes(write_gamesdb(
        [GameRecord("MK-81057", "Die Hard Arcade (library)"), GameRecord("T-6001H", "Duke Nukem 3D"),
         GameRecord("T-9999", "Library Name")], [], {}, 20261203))
    (card / "aether" / "LIBRARY.IDX").write_bytes(write_libidx(
        [LibEntry("AetherOnlineGames/Die Hard Arcade 2P (USA)/DH.cue", "MK-81057"),
         LibEntry("AetherOnlineGames/SBTANK/SBTANK.cue", "T-6001H"),
         LibEntry("AetherOnlineGames/NOTITLE/NOTITLE.cue", "T-9999")], [Folder("AetherOnlineGames", 0)], 1, 20261203))
    return card


def games_list(tmp_path: Path, names: dict[str, object]) -> list[dict]:
    """The feed's offered games (omsat.aetherfeed.offered) naming these match ids' retail releases (no seats)."""
    return [{"match_id": m, "title": "T" + m, "source": {"release": n}} for m, n in names.items()]


def test_the_discs_own_title_then_the_list_name_then_the_library(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"FE60B651": "Die Hard Arcade", "00000008": "Bare Game"}))
    assert got == ["00000008 2 2 1 AetherOnlineGames/BARE/\tBare Game\n",                     # no title: the list's name
                   "FE60B651 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\tDie Hard Arcade\n",
                   "00000007 2 2 1 AetherOnlineGames/NOTITLE/\tLibrary Name\n",               # neither: the library
                   "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\n"]             # not Duke Nukem 3D


def test_die_hard_keeps_the_title_the_helper_matches(tmp_path):
    card = card_with(tmp_path)
    want = "FE60B651 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\tDie Hard Arcade\n"
    assert want in online_idx.entries(card, games_list(tmp_path, {"FE60B651": "Die Hard Arcade"}))
    assert want.rsplit("\t", 1)[0] + "\n" in online_idx.entries(card)   # no feed: no display column
    assert want.split("\t")[1] == "DIE HARD ARCADE 2P"         # column 2, what MY_GAMES sends


def test_without_a_list_name_the_discs_own_title(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"00000008": "  ", "00000007": 5}))   # blank, not a string
    assert "00000008 2 2 1 AetherOnlineGames/BARE/\t\n" in got
    assert "00000007 2 2 1 AetherOnlineGames/NOTITLE/\tLibrary Name\n" in got
    assert online_idx.entries(card, None) == online_idx.entries(card, games_list(tmp_path, {}))


def test_a_list_name_is_written_as_printable_ascii(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"00000008": "Death\tTank é\U0001F600"}))
    assert "00000008 2 2 1 AetherOnlineGames/BARE/\tDeath?Tank ???\n" in got    # one '?' a UTF-16 unit, as C#


def test_the_rules_go_by_the_discs_title(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"543DEA01": "Something Else"}))
    assert "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\tSomething Else\n" in got    # DEATH TANK's 7 seats


def test_the_feeds_seats_come_first_and_bomberman_is_one_a_saturn(tmp_path):
    """The feed's games give their seats (each title its key, over RULES); with no feed, RULES: Saturn Bomberman 2-10,
    one a Saturn (the user, 2026-12-11, as R11's feed says). The Card Manager's OnlineIndex the same."""
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    make_disc(card / "AetherOnlineGames" / "SBBOMB", "SBBOMB", 0x20EB4DDD, "SATURN BOMBERMAN")
    assert online_idx.entries(card) == ["20EB4DDD 10 2 1 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n"]
    feed = [{"match_id": "20EB4DDD", "title": "SATURN BOMBERMAN", "seats": 8, "min_players": 2, "players_per_saturn": 1,
             "source": {"release": "Saturn Bomberman (USA) (1S)"}}]
    assert online_idx.entries(card, feed) == ["20EB4DDD 8 2 1 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\tSaturn Bomberman\n"]


def test_with_no_feed_every_offered_game_keeps_its_seats(tmp_path):
    """The built-in table against the feed in the tree: a game missing from it would get two seats."""
    feed = json.loads((online_idx.ROOT / "online" / "aether" / "games.json").read_text(encoding="utf-8"))["games"]
    ready = [g for g in feed if g.get("aether_ready")]
    assert len(ready) > 10
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    for i, g in enumerate(ready):
        make_disc(card / "AetherOnlineGames" / ("G%02d" % i), "G%02d" % i, 0x100 + i, g["title"])
    want = ["%08X %d %d %d" % (0x100 + i, g["seats"], g["min_players"], g["players_per_saturn"]) for i, g in enumerate(ready)]
    assert [" ".join(line.split(" ")[:4]) for line in online_idx.entries(card)] == want


def test_a_withdrawn_port_left_on_a_card_gets_no_line(tmp_path):
    card = card_with(tmp_path)
    before = online_idx.entries(card, games_list(tmp_path, {}))
    on = card / "AetherOnlineGames"
    for i, t in enumerate(sorted(online_idx.WITHDRAWN)):
        make_disc(on / ("Old %d" % i), "OLD%d" % i, 0x59224F10 + i, t)
    make_disc(on / "Lower", "LOWER", 0x154E45FB, "keriotosse 4p ")
    make_disc(on / "SBKERIO", "SBKERIO", 0x15899F14, "KERIOTOSSE")          # not one of them
    got = online_idx.entries(card, games_list(tmp_path, {}))
    assert sorted(got) == sorted(before + ["15899F14 4 2 1 AetherOnlineGames/SBKERIO/\tKERIOTOSSE\n"])
    online_idx.main([str(card), "--no-feed"])                                # writes, and does not fall over
    written = (card / "aether" / "ONLINE.IDX").read_text(encoding="ascii")
    assert "Old " not in written and "Lower" not in written and "SBKERIO" in written
    assert all((on / ("Old %d" % i)).is_dir() for i in range(4))             # the card's folders are left as they are


def test_a_disc_keyed_to_another_game_keeps_its_own_title(tmp_path):
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    on = card / "AetherOnlineGames"
    make_disc(on / "SBTANK", "SBTANK", 0x543DEA01, "DEATH TANK ZWEI", b"DUKE NUKEM 3D")
    make_disc(on / "SBTOUGE", "SBTOUGE", 0xACDC7656, "TOUGE KING H11", b"SEGA RALLY CHAMPIONSHIP PLUS")
    make_disc(on / "SBZ", "SBZ", 0x9, "")
    (card / "aether" / "GAMES.DB").write_bytes(write_gamesdb(
        [GameRecord("GS-9116", "Sega Rally Championship Plus"), GameRecord("T-6001H", "Duke Nukem 3D"),
         GameRecord("T-14401G", "Touge King The Spirits")], [], {}, 20261203))
    (card / "aether" / "LIBRARY.IDX").write_bytes(write_libidx(
        [LibEntry("AetherOnlineGames/SBTANK/SBTANK.cue", "T-6001H"),
         LibEntry("AetherOnlineGames/SBTOUGE/SBTOUGE.cue", "GS-9116"),
         LibEntry("AetherOnlineGames/SBZ/SBZ.cue", "T-14401G")], [Folder("AetherOnlineGames", 0)], 1, 20261203))
    assert online_idx._names(card) == {"aetheronlinegames/sbtank/sbtank.cue": "Duke Nukem 3D",
                                       "aetheronlinegames/sbtouge/sbtouge.cue": "Sega Rally Championship Plus",
                                       "aetheronlinegames/sbz/sbz.cue": "Touge King The Spirits"}   # each its own entry's
    assert online_idx.entries(card, games_list(tmp_path, {})) == [
        "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\n",
        "ACDC7656 2 2 1 AetherOnlineGames/SBTOUGE/\tTOUGE KING H11\n",
        "00000009 2 2 1 AetherOnlineGames/SBZ/\tTouge King The Spirits\n"]


def test_the_display_column_is_the_list_name_without_its_region(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"543DEA01": "Death Tank Zwei (Japan)", "00000008": "Bare Game (USA) (Rev 1)",
                                                         "00000007": "Library Name"}))
    assert got == ["00000008 2 2 1 AetherOnlineGames/BARE/\tBare Game (USA) (Rev 1)\tBare Game\n",   # no title: the list's
                   "FE60B651 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\n",   # not listed: none
                   "00000007 2 2 1 AetherOnlineGames/NOTITLE/\tLibrary Name\n",                   # equals the title: none
                   "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\tDeath Tank Zwei\n"]
    assert [online_idx._display(n) for n in ("Touge King The Spirits (Japan)", "WarCraft II: The Dark Saga", "(USA)",
                                             "A (B) C (USA)")] == ["Touge King The Spirits", "WarCraft II: The Dark Saga",
                                                                   "", "A (B) C"]


def test_no_two_offered_games_show_the_same_name():
    feed = json.loads((online_idx.ROOT / "online" / "aether" / "games.json").read_text(encoding="utf-8"))["games"]
    shown = [online_idx._display(g["source"]["release"]).upper() for g in feed]
    assert sorted(shown) == sorted(set(shown))


def test_a_loader_column_only_for_a_game_that_is_not_jhl(tmp_path, monkeypatch):
    card = card_with(tmp_path)
    games = games_list(tmp_path, {"543DEA01": "Death Tank Zwei (Japan)"})
    before = online_idx.entries(card, games)
    assert not any(ln.count("\t") > 2 for ln in before)            # none listed: every line as it was
    monkeypatch.setattr(online_idx, "LOADERS", {"DEATH TANK": "CWX", "DIE HARD": "JHL"})
    got = online_idx.entries(card, games)
    assert "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\tDeath Tank Zwei\tCWX\n" in got
    assert "FE60B651 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\n" in got   # JHL: none
    monkeypatch.setattr(online_idx, "LOADERS", {"DIE HARD": "CWX"})
    assert "FE60B651 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\t\tCWX\n" in \
        online_idx.entries(card, games)                            # no display name: its column empty


def test_a_hidden_folder_is_not_listed(tmp_path):
    """2026-12-10 (the AETHER card): five backup folders ("/AetherOnlineGames/.Saturn Bomberman (USA).bak-20261203"
    and others, left by card swaps) were listed in ONLINE.IDX with their old match ids. A folder whose name starts
    with "." is hidden: neither it nor anything below it is listed."""
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    on = card / "AetherOnlineGames"
    make_disc(on / "SBBOMB", "SBBOMB", 0x20EB4DDD, "SATURN BOMBERMAN")
    make_disc(on / ".Saturn Bomberman (USA).bak-20261203", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "Sub" / ".old" / "Deeper", "SBWH4", 0x32EDF8AD, "WINTER HEAT 4P")
    lines = online_idx.entries(card)
    assert [l.split(" ", 1)[0] for l in lines] == ["20EB4DDD"], lines


def test_a_disc_with_our_image_names_is_listed_and_one_with_the_old_names_still_is(tmp_path):
    from omsat import buckets
    on = tmp_path / "card" / "AetherOnlineGames"
    make_disc(on / "NEW", "NEW", 0x21, "NEW NAMES", image=("AETHER", "SB.BIN"))
    make_disc(on / "OLD", "OLD", 0x22, "OLD NAMES")
    make_disc(on / "ELSE", "ELSE", 0x23, "ELSEWHERE", image=("XBAND", "SB.BIN"))
    (tmp_path / "card" / "aether").mkdir()
    got = online_idx.entries(tmp_path / "card")
    assert [g.split("\t")[1].strip() for g in got] == ["NEW NAMES", "OLD NAMES"]
    assert [buckets.detect(on / d / (d + ".cue")) for d in ("NEW", "OLD", "ELSE")] == \
        [buckets.AETHER_ONLINE, buckets.AETHER_ONLINE, buckets.NONE]
