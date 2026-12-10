"""ONLINE.IDX titles (omsat.online_idx): the disc's own (payload) title, which the helper matches by (MY_GAMES), else the
games list's name for the disc's match id, else the library's name; then, when it differs, a third column players see:
the list's name without its region. The Card Manager's OnlineIndex.cs writes the same bytes (OnlineIndexTests)."""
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


def make_disc(folder: Path, stem: str, match_id: int, title: str, ip_title: bytes = b""):
    """A switchboard disc as mkdisc.py lays it out (the helper tests' make_disc); ip_title goes in the system IP."""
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
    root = _rec("\0", 18, 2048, True) + _rec("\1", 18, 2048, True) + _rec("XBAND", 19, 2048, True)
    xdir = _rec("\0", 19, 2048, True) + _rec("\1", 18, 2048, True) + _rec("XBAND.BIN;1", 20, len(blob), False)
    sectors = {0: bytes(sysip), 16: bytes(pvd), 18: root, 19: xdir}
    for k in range(0, len(blob), 2048):
        sectors[20 + k // 2048] = blob[k:k + 2048]
    with open(folder / (stem + " (Track 01).bin"), "wb") as f:
        for lba in range(max(sectors) + 2):
            f.write(b"\0" * 16 + sectors.get(lba, b"").ljust(2048, b"\0") + b"\0" * 288)
    (folder / (stem + ".cue")).write_text('FILE "%s (Track 01).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' % stem)


def card_with(tmp_path: Path) -> Path:
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    on = card / "AetherOnlineGames"
    make_disc(on / "Die Hard Arcade 2P (USA)", "DH", 0xAC673CD7, "DIE HARD ARCADE 2P", b"DIE HARD ARCADE")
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


def games_list(tmp_path: Path, names: dict[str, object]) -> Path:
    p = tmp_path / "games.json"
    p.write_text(json.dumps({"version": 1, "games": [{"match_id": m, "title": "T" + m, "name": n} for m, n in names.items()]}))
    return p


def test_the_discs_own_title_then_the_list_name_then_the_library(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"AC673CD7": "Die Hard Arcade", "00000008": "Bare Game"}))
    assert got == ["00000008 2 2 1 AetherOnlineGames/BARE/\tBare Game\n",                     # no title: the list's name
                   "AC673CD7 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\tDie Hard Arcade\n",
                   "00000007 2 2 1 AetherOnlineGames/NOTITLE/\tLibrary Name\n",               # neither: the library
                   "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\n"]             # not Duke Nukem 3D


def test_die_hard_keeps_the_title_the_helper_matches(tmp_path):
    """R11's live test (switchboard issue 8): the list's "Die Hard Arcade" sent as MY_GAMES put Die Hard on the relay
    path; the helper's lockstep entry is keyed "DIE HARD ARCADE 2P", the disc's payload title."""
    card = card_with(tmp_path)
    want = "AC673CD7 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\tDie Hard Arcade\n"
    assert want in online_idx.entries(card, games_list(tmp_path, {"AC673CD7": "Die Hard Arcade"}))
    assert want in online_idx.entries(card)                    # the bundled list's name the same
    assert want.split("\t")[1] == "DIE HARD ARCADE 2P"         # column 2, what MY_GAMES sends


def test_without_a_list_name_the_discs_own_title(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"00000008": "  ", "00000007": 5}))   # blank, not a string
    assert "00000008 2 2 1 AetherOnlineGames/BARE/\t\n" in got
    assert "00000007 2 2 1 AetherOnlineGames/NOTITLE/\tLibrary Name\n" in got
    assert online_idx.entries(card, tmp_path / "missing.json") == online_idx.entries(card, games_list(tmp_path, {}))


def test_a_list_name_is_written_as_printable_ascii(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"00000008": "Death\tTank é\U0001F600"}))
    assert "00000008 2 2 1 AetherOnlineGames/BARE/\tDeath?Tank ???\n" in got    # one '?' a UTF-16 unit, as C#


def test_the_rules_go_by_the_discs_title(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"543DEA01": "Something Else"}))
    assert "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\tSomething Else\n" in got    # DEATH TANK's 7 seats


def test_the_shipped_list_names_its_three_games():
    doc = json.loads(online_idx.GAMES_JSON.read_text(encoding="utf-8"))
    assert {g["match_id"]: g["name"] for g in doc["games"]} == {
        "20EB4DDD": "Saturn Bomberman", "AC673CD7": "Die Hard Arcade", "32EDF8AD": "Winter Heat"}
    assert all(online_idx._ascii(n) == n for n in online_idx._list_names(online_idx.GAMES_JSON).values())
    assert not any(online_idx.withdrawn(g["title"]) for g in doc["games"])


def test_a_withdrawn_port_left_on_a_card_gets_no_line(tmp_path):
    """The four lockstep ports made from XBAND builds are out until re-ported onto retail discs: a card that still has
    their folders (any build's match id) keeps them, and ONLINE.IDX lists the other discs only."""
    card = card_with(tmp_path)
    before = online_idx.entries(card, games_list(tmp_path, {}))
    on = card / "AetherOnlineGames"
    for i, t in enumerate(sorted(online_idx.WITHDRAWN)):
        make_disc(on / ("Old %d" % i), "OLD%d" % i, 0x59224F10 + i, t)
    make_disc(on / "Lower", "LOWER", 0x154E45FB, "keriotosse 4p ")
    make_disc(on / "SBKERIO", "SBKERIO", 0x15899F14, "KERIOTOSSE")          # the 2-console relay disc is not one of them
    got = online_idx.entries(card, games_list(tmp_path, {}))
    assert sorted(got) == sorted(before + ["15899F14 2 2 1 AetherOnlineGames/SBKERIO/\tKERIOTOSSE\n"])
    online_idx.main([str(card)])                                             # writes, and does not fall over
    written = (card / "aether" / "ONLINE.IDX").read_text(encoding="ascii")
    assert "Old " not in written and "Lower" not in written and "SBKERIO" in written
    assert all((on / ("Old %d" % i)).is_dir() for i in range(4))             # the card's folders are left as they are


def test_a_disc_keyed_to_another_game_keeps_its_own_title(tmp_path):
    """R11's card (switchboard issue 8): 543DEA01 showed "Duke Nukem 3D" and ACDC7656 "Sega Rally Championship Plus".
    No off-by-one: the library keys each disc by its system IP, and Death Tank Zwei's is Duke Nukem 3D's (T-6001H), the
    Touge XBAND H11 build's Sega Rally Championship Plus's (GS-9116); a writer that put the library's name first showed
    those. Adjacent library entries, each looked up by its own path, and the payload title first."""
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    on = card / "AetherOnlineGames"
    make_disc(on / "SBTANK", "SBTANK", 0x543DEA01, "DEATH TANK ZWEI", b"DUKE NUKEM 3D")
    make_disc(on / "SBTOUGE", "SBTOUGE", 0xACDC7656, "TOUGE H2H XBAND H11", b"SEGA RALLY CHAMPIONSHIP PLUS")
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
        "ACDC7656 2 2 1 AetherOnlineGames/SBTOUGE/\tTOUGE H2H XBAND H11\n",
        "00000009 2 2 1 AetherOnlineGames/SBZ/\tTouge King The Spirits\n"]


def test_the_display_column_is_the_list_name_without_its_region(tmp_path):
    card = card_with(tmp_path)
    got = online_idx.entries(card, games_list(tmp_path, {"543DEA01": "Death Tank Zwei (Japan)", "00000008": "Bare Game (USA) (Rev 1)",
                                                         "00000007": "Library Name"}))
    assert got == ["00000008 2 2 1 AetherOnlineGames/BARE/\tBare Game (USA) (Rev 1)\tBare Game\n",   # no title: the list's
                   "AC673CD7 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\n",   # not listed: none
                   "00000007 2 2 1 AetherOnlineGames/NOTITLE/\tLibrary Name\n",                   # equals the title: none
                   "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\tDeath Tank Zwei\n"]
    assert [online_idx._display(n) for n in ("Touge King The Spirits (Japan)", "WarCraft II: The Dark Saga", "(USA)",
                                             "A (B) C (USA)")] == ["Touge King The Spirits", "WarCraft II: The Dark Saga",
                                                                   "", "A (B) C"]


def test_a_loader_column_only_for_a_game_that_is_not_jhl(tmp_path, monkeypatch):
    card = card_with(tmp_path)
    games = games_list(tmp_path, {"543DEA01": "Death Tank Zwei (Japan)"})
    before = online_idx.entries(card, games)
    assert not any(ln.count("\t") > 2 for ln in before)            # none listed: every line as it was
    monkeypatch.setattr(online_idx, "LOADERS", {"DEATH TANK": "CWX", "DIE HARD": "JHL"})
    got = online_idx.entries(card, games)
    assert "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\tDeath Tank Zwei\tCWX\n" in got
    assert "AC673CD7 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\n" in got   # JHL: none
    monkeypatch.setattr(online_idx, "LOADERS", {"DIE HARD": "CWX"})
    assert "AC673CD7 2 2 1 AetherOnlineGames/Die Hard Arcade 2P (USA)/\tDIE HARD ARCADE 2P\t\tCWX\n" in \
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
