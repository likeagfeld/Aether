"""`python -m omsat.fakecard [--out PATH]`
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from PIL import Image

from . import sound, theme
from .gamesdb import USER_TITLE, GameRecord, region_flags_from, write_gamesdb
from .libidx import Folder, LibEntry, card_fingerprint, read_libidx, write_libidx

MAGIC = b"OMFAKEFS"
ENT = 264
DATE = 20261118
MAX_BLOB = 164 * 1024        # plan D5 (Task 13c round 2: LOADBG.BIN comes from the fake disc, not the blob); Task 14/15:
                             # + the 51,200 B music excerpt (fake build only: --app-fake HWRAM headroom ~166 KB before);
                             # + VRTILES.BIN (13,940 B), the bytes that left the ELF's .rodata: net zero HWRAM
VRTILES = Path(__file__).resolve().parents[2] / "menu" / "app" / "assets" / "VRTILES.BIN"   # M6 C3 (SPEC §5.18)
OUT = Path(__file__).resolve().parents[2] / "build" / "fakecard" / "FAKECARD.BIN"
GENRES = ["Action", "Puzzle", "Racing", "RPG", "Shooter", "Sports"]
ADJ = ["Alpha", "Blue", "Cosmic", "Dark", "Electric", "Final", "Galaxy", "Hyper", "Iron", "Jet"]
NOUN = ["Racer", "Quest", "Blaster", "Puzzle"]
AREAS = ["J", "U", "E", "JTUE", "T", "B", "UE"]
# one long title, so tour step 05 (A-Z, first letter: this game is selected) shows the selected row's marquee
# and the details title's marquee (controller addendum 3) on the fake card.
LONG_TITLES = {20: "Alpha Blaster: The Director's Cut Special Edition"}
FOLDERS = [Folder("", 0xFFFF), Folder("Racing", 0), Folder("RPG", 0), Folder("Shooters", 0), Folder("Shooters/Classic", 3)]


def _games():
    out = []
    for i in range(40):
        title = f"{ADJ[i % 10]} {NOUN[i // 10]}"
        genre = 0xFF if i % 7 == 6 else i % 6
        folder = {2: 1, 3: 2, 4: 4 if i % 8 == 0 else 3}.get(genre, 0)
        slug = title.lower().replace(" ", "_")
        path = f"{slug}.iso" if folder == 0 else f"{FOLDERS[folder].path}/{title}/{slug}.cue"
        title = LONG_TITLES.get(i, title)                     # GAMES.DB title only: the path keeps the short name
        year = 0 if i % 9 == 8 else 1994 + i % 5
        out.append((f"FK-{i + 1:04d}", title, genre, AREAS[i % len(AREAS)], year, folder, path))
    return out


SCROLL_MARKER = "aether/FAKESCRIPT.SCROLL"   # selects the held-scroll pad script (menu/app/fake/fakepad.c)
LOADING_MARKER = "aether/FAKESCRIPT.LOADING"  # selects the launch / cancel pad script (fakepad.c)
SETTINGS_MARKER = "aether/FAKESCRIPT.SETTINGS"  # scrolls to Safe area, cycles overscan and Loader
SDHW_MARKER = "aether/FAKESCRIPT.SDHW"
TILES_MARKER = "aether/FAKESCRIPT.TILES"        # steps through the five virtual root folders' tiles
IDLE_MARKER = "aether/FAKESCRIPT.IDLE"          # the screensaver pad script (leave the pad, then A)
LOADER_MARKER = "aether/FAKESCRIPT.LOADER"      # launch two favorites, "CWX (auto)" then "JHL (database)"
LOADER_JHL_GAME = 5                                # Final Racer, the second favorite by title: hint JHL
GAME_MARKER = "aether/FAKESCRIPT.GAME"          # the per-game panel, its save and Forget
PGCYCLE_MARKER = "aether/FAKESCRIPT.PGCYCLE"
PGLONG_MARKER = "aether/FAKESCRIPT.PGLONG"      # with --pgload-script; first match wins
PGLOAD_MARKER = "aether/FAKESCRIPT.PGLOAD"      # the panel's read-ahead of LOADBG.BIN, then a launch
PADWARN_MARKER = "aether/FAKESCRIPT.PADWARN"
ABOUT_MARKER = "aether/FAKESCRIPT.ABOUT"        # Settings > About: Start, Down x14, A opens the page, B returns
TOOL_MARKER = "aether/FAKESCRIPT.TOOL"          # the panel's Cheats and Manage saves through the loading screen
POPUP_SCRIPTS = {"cheats": "aether/FAKESCRIPT.POPCH", "saves": "aether/FAKESCRIPT.POPSV",
                 "settings": "aether/FAKESCRIPT.POPSET"}


# A row is (keys, frames held, frames to the next row, never 0); the rows repeat for as long as the emulator
# runs, each round starting and ending at the root of the list.
SOAK_MARKER = "aether/FAKESCRIPT.SOAK"
_K = {"R": 1 << 15, "L": 1 << 14, "D": 1 << 13, "U": 1 << 12, "S": 1 << 11, "A": 1 << 10, "C": 1 << 9, "B": 1 << 8,
      "T": 1 << 7, "X": 1 << 6, "Y": 1 << 5, "Z": 1 << 4}   # SGL SL_DEF.H PER_DGT_* (R, L: the pad's; T: the R trigger)
SOAKS = {
    "cheats": [("", 1, 60), ("A", 3, 120), ("A", 3, 60)] + [("D", 3, 15)] * 4 + [("D", 3, 120), ("A", 3, 120)]
              + [("A", 3, 20), ("D", 3, 20)] * 8 + [("U", 3, 20), ("A", 3, 20)] * 2
              + [("D", 60, 80), ("U", 60, 80), ("Y", 3, 40), ("B", 3, 60), ("B", 3, 60), ("B", 3, 60)],
    # Start (Settings); held scrolls, a fresh Up from Theme wraps to About, A, B, single steps, About again; B closes
    "settings": [("", 1, 60), ("S", 3, 60), ("D", 60, 80), ("U", 60, 80), ("U", 3, 20), ("A", 3, 60), ("B", 3, 20)]
                + [("U", 3, 15)] * 2 + [("D", 3, 15)] * 3 + [("U", 3, 15), ("A", 3, 40), ("B", 3, 20), ("D", 3, 15),
                                                             ("B", 3, 60)],
    "import": [("", 1, 60), ("S", 3, 60)] + [("D", 3, 15)] * 9
              + [("A", 3, 120), ("A", 3, 240), ("D", 3, 40), ("A", 3, 40), ("A", 3, 60), ("U", 3, 60),
                 ("S", 3, 6), ("B", 3, 240), ("", 1, 120), ("A", 3, 120), ("A", 3, 180), ("S", 3, 240),
                 ("", 1, 240), ("A", 3, 120), ("B", 3, 120), ("B", 3, 120)],
    "discset": [("", 1, 240)] + [("D", 3, 20)] * 5 + [("", 1, 240), ("A", 3, 240), ("D", 3, 60), ("R", 3, 240),
                                                     ("B", 3, 120)] + [("Y", 3, 30)] * 4
               + [("", 1, 240), ("Y", 3, 120)] + [("U", 3, 20)] * 5 + [("", 1, 120)],
}
SOAKS["online"] = (
    [("", 1, 240), ("A", 3, 240), ("A", 3, 150), ("", 1, 255)]                         # row, Go online?, dialing:
    + [("A", 3, 255), ("", 1, 255), ("", 1, 255)]                                       # no answer; Try again: in
    + [("U", 3, 8)] * 6 + [("R", 3, 8), ("U", 3, 8), ("R", 3, 8)] + [("U", 3, 8)] * 18 + [("R", 3, 8)]
    + [("D", 3, 8)] * 13 + [("", 1, 240), ("A", 3, 120), ("A", 3, 240)]               # the name, Use it?, Yes      
    + [("", 1, 240), ("D", 3, 240), ("A", 3, 240), ("A", 3, 255), ("", 1, 255)]       # Lobby, RUDGER's, Rooms, join
    + [("B", 3, 120), ("L", 3, 30), ("A", 3, 255), ("", 1, 255)]                       # Leave: the Lobby, the invite
    + [("A", 3, 255), ("", 1, 255), ("B", 3, 120), ("L", 3, 30), ("A", 3, 240)]       # his room; Leave
    + [("X", 3, 240), ("D", 3, 60), ("A", 3, 240), ("B", 3, 60), ("B", 3, 120)]       # All players, ORIN's card
    + [("A", 3, 240), ("A", 3, 255), ("", 1, 120), ("B", 3, 240)]                      # Create: the picker, back
    + [("C", 3, 240), ("L", 3, 30), ("A", 3, 240)]                                      # Disconnect
    + [("", 1, 255)] * 40)
SOAKS["onroom"] = (
    [("", 1, 240), ("A", 3, 120), ("A", 3, 120), ("A", 3, 240), ("", 1, 255)]         # row (its popup), Connect, Go
                                                                                        # online? Yes, dialing:
    + [("A", 3, 255), ("", 1, 255), ("", 1, 255)]                                       # no answer; Try again: in
    + [("U", 3, 8)] * 5 + [("R", 3, 8), ("U", 3, 8), ("R", 3, 8)] + [("U", 3, 8)] * 18  # F A R
    + [("R", 3, 8)] + [("U", 3, 8)] * 11 + [("R", 3, 8)] + [("D", 3, 8)] * 17           # K U
    + [("R", 3, 8)] + [("D", 3, 8)] * 19 + [("", 1, 240), ("A", 3, 120), ("A", 3, 240)]  # S, Use FARKUS?, Yes
    + [("", 1, 255), ("D", 3, 255), ("A", 3, 255), ("A", 3, 255), ("", 1, 255)]       # Lobby, RUDGER's, Rooms, join
    + [("D", 3, 60), ("D", 3, 60), ("R", 3, 240)]                                       # to FARKUS's pill
    + [("A", 3, 255), ("A", 3, 255), ("A", 3, 255), ("B", 3, 240)]                     # Watch instead; Join the line?
    + [("T", 3, 255), ("T", 3, 240)]                                                    # the help bubble (R)
    + [("", 1, 255)] * 20)
_LAYOUTS = [("", 1, 240), ("", 1, 240), ("", 1, 240)]   # the lists scroll; held for the captures
_LEAVE = [("B", 3, 60), ("L", 3, 30), ("A", 3, 240)] + [("U", 3, 20)] * 6
SOAKS["rooms"] = (
    SOAKS["onroom"][:SOAKS["onroom"].index(("", 1, 255), 8) + 0]
    + [("", 1, 255), ("D", 3, 60), ("A", 3, 240), ("A", 3, 255)] + [("D", 3, 40)] * 6 + _LAYOUTS
    + _LEAVE + [("", 1, 255), ("", 1, 120), ("B", 3, 60)]
    + [("D", 3, 30)] * 3 + [("A", 3, 240), ("A", 3, 255)] + [("D", 3, 40)] * 3 + _LAYOUTS
    + _LEAVE + [("D", 3, 30)] * 2 + [("A", 3, 240), ("A", 3, 255)] + [("D", 3, 40)] + _LAYOUTS
    + _LEAVE + [("D", 3, 30)] * 4 + [("A", 3, 240), ("B", 3, 120)]
    + [("", 1, 255)] * 4)
ONLINE_GAMES = [   # (key, title, folder under AetherOnlineGames, match id, seats, min, per Saturn, cover in the zip)
    ("MK-81070", "Saturn Bomberman", "Saturn Bomberman", 0xE5C67C32, 10, 2, 2,
     "SEGA SATURN RINGS Cover Project/JAPAN/Saturn Bomberman (Japan).png"),
    ("FK-ON02", "Guardian Heroes", "Guardian Heroes", 0x6A4D1E02, 6, 2, 1,
     "SEGA SATURN RINGS Cover Project/US/Guardian Heroes (USA).jpg"),
]


def _online_cover(member: str, title: str, tall: bool) -> Image.Image:
    import io
    import zipfile
    if COVER_ZIP.is_file():
        with zipfile.ZipFile(COVER_ZIP) as z:
            if member in z.namelist():
                return Image.open(io.BytesIO(z.read(member))).convert("RGB")
    from PIL import ImageDraw
    w, h = (128, 200) if tall else (160, 160)
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):                                       # a gradient, the title across it: a cover stand-in
        d.line([(0, y), (w, y)], fill=(40 + 150 * y // h, 60, 200 - 120 * y // h))
    d.rectangle([3, 3, w - 4, h - 4], outline=(255, 255, 255))
    d.text((8, h // 2 - 6), title, fill=(255, 255, 255))
    return img


def online_files(folder_id: int) -> tuple[list, list, list, dict[str, bytes]]:
    """--soak online's games: (GAMES.DB records, LIBRARY.IDX entries, folders, files) with ONLINE.IDX and ART.PAK"""
    from .artpak import ArtEntry, write_artpak
    folders = [Folder("AetherOnlineGames", 0)] + [Folder(f"AetherOnlineGames/{g[2]}", folder_id) for g in ONLINE_GAMES]
    recs, ents, files, idx, art = [], [], {}, [], []
    for i, (key, title, sub, mid, seats, mn, per, member) in enumerate(ONLINE_GAMES):
        path = f"AetherOnlineGames/{sub}/{sub}.cue"
        recs.append(GameRecord(key, title, maker="OMSAT TEST", genre=0, region_flags=region_flags_from("U"),
                               players=seats, year=1996))
        ents.append(LibEntry(path, key, area_flags=region_flags_from("U"), image_type=1, folder_id=folder_id + 1 + i))
        files[path] = b""
        idx.append(f"{mid:08X} {seats} {mn} {per} AetherOnlineGames/{sub}/\t{title.upper()}\n")
        art.append(ArtEntry(key, 1, None, _online_cover(member, title, i == 1), None, i))
    files["aether/ONLINE.IDX"] = "".join(idx).encode("ascii")
    files["aether/ART.PAK"] = write_artpak(art, DATE)
    return recs, ents, folders, files


# The pad: A on the root's Aether Online row (row 0) opens the popup, B two frames later closes it, again
# every 25 frames -- a capture that shows the popup shows it at most 3 frames after it opened.
SOAKS["ponline"] = [("", 1, 20), ("A", 1, 3), ("B", 1, 2)]
PONLINE_BUCKETS = ("AetherOnlineGames", "Classic Online", "Online Homebrew")


def ponline_files(folder_id: int) -> tuple[list, list, dict[str, bytes]]:
    """--soak ponline's buckets: (LIBRARY.IDX entries, folders, files) with ART.PAK's three FOLDER rows"""
    from .artpak import ArtEntry, folder_art_key, write_artpak
    from .pontiles import ART, NAMES
    folders = [Folder(b, 0) for b in PONLINE_BUCKETS]
    ents, files, art = [], {}, []
    for i, (b, n) in enumerate(zip(PONLINE_BUCKETS, NAMES)):
        path = f"{b}/game{i}.iso"
        ents.append(LibEntry(path, "", area_flags=region_flags_from("U"), image_type=2, folder_id=folder_id + i))
        files[path] = b""
        art.append(ArtEntry(folder_art_key(b), 0, None, Image.open(ART / f"{n}_folder.png").convert("RGB"), None, i))
    files["aether/ART.PAK"] = write_artpak(art, DATE)
    return ents, folders, files


DISCSET_FOLDER = "Panzer Saga"   # --soak discset: "Panzer Saga/Disc 1/panzer1.cue", ".../Disc 2/panzer2.cue", set 1


def soak_script(name: str) -> bytes:
    return b"".join(struct.pack(">HBB", sum(_K[k] for k in keys), hold, step)
                    for keys, hold, step in SOAKS[name]) + bytes(4)   # a row of 0 frames ends them


def popup_files(key: str, cheat_key: str = "", saves: bool = True) -> dict[str, bytes]:
    """Test data only (the card is never installed)."""
    from .bupfile import BupDir, encode
    from .cheatpak import Cheat, Record, write_pak
    on, user = 0x01, 0x02
    rec = Record(master_addr=0x06000914, master_value=0xC305, flags=0x02, location=0x060FF000, cache4=125,
                 cheats=[Cheat("Infinite HP", on | user, [(0x0607A2C0, 0x03E7, 1)]),
                         Cheat("Max Dyne after every battle", user, [(0x0607A2C4, 0x270F, 1), (0x0607A2C6, 0x0000, 1)]),
                         Cheat("Berserk gauge always full", on, [(0x0607B010, 0x00FF, 3)]),
                         Cheat("All items in the inventory", 0, [(0x0607C000, 0x0063, 3)])])
    if cheat_key:                                        # a real record from the bundled CHEATS.PAK (--soak-cheat)
        from .cheatpak import read_pak
        rec = read_pak((Path(__file__).resolve().parents[1] / "data" / "cheats" / "CHEATS.PAK").read_bytes())[cheat_key]
    files = {"aether/CHEATS.PAK": write_pak({key: rec})}
    if not saves:                                        # the cheats soak: CHEATS.PAK alone (the card blob is HWRAM)
        return files

    def save(path: str, name: str, comment: str, size: int, date: int) -> None:
        d = BupDir(name.encode(), comment.encode(), 1, date, size, (size + 63) // 64 + 1)
        files[path] = encode(d, bytes((i * 7 + date) & 0xFF for i in range(size)))
    gdir = "aether/SAVES/MK-81045[U]"
    m = 24210 * 1440                                     # minutes since 1980 (BupDate): late 2046 -- any fixed date
    save(f"{gdir}/PANZER_SYS.BUP", "PANZER_SYS", "SYSTEM", 100, m)
    save(f"{gdir}/G000/G00001/PANZER_01.BUP", "PANZER_01", "DISC1 CAMP", 700, m + 2000)
    save(f"{gdir}/G000/G00001/PANZER_02.BUP", "PANZER_02", "DISC3 TOWN", 700, m + 2100)
    save(f"{gdir}/G000/G00001/PANZER_SYS.BUP", "PANZER_SYS", "SYSTEM", 100, m + 2100)
    files[f"{gdir}/G000/G00001/DONE.TXT"] = b""
    save(f"{gdir}/G000/G00001/ALT/PANZER_01.BUP", "PANZER_01", "RINGS COPY", 700, m + 900)
    save(f"{gdir}/03/PANZER_01.BUP", "PANZER_01", "NEW GAME+", 700, m + 3000)
    save("aether/SAVES/_GENERAL/OPTIONS.BUP", "OPTIONS", "SETTINGS", 64, m)
    save("aether/SAVES/T-1234G[J]/GRANDIA_01.BUP", "GRANDIA_01", "DISC 1", 2000, m + 500)
    return files


LAUNCH_MARKER = "aether/FAKESCRIPT.LAUNCH"
PAD3D_MARKER = "aether/FAKESCRIPT.PAD3D"        # menu/app/fake/fakepad.c om_fakepad_port1_id: port 1 reads 0x16
PADWARN_NOTE = "Use a standard pad: 3D pad drops to CD player"
# the seeded PERGAME.INI (two sections, SPEC §5.14) and game 0's IP stand-in (its game id); the expected
# file after the GAME script is computed from these by omsat.pergame (expected_game_pergame)
PERGAME_SEED = "# seeded by omsat.fakecard\n[T-4507G@J]\ntitle=Seeded Two\nloader=jhl\n[GS-9001@J]\ntitle=Seeded One\n"
GAME0_NAME = "alpha_racer"
GAME0_IP = {"maker": "SEGA TP T-81", "product": "MK-81045", "version": "V1.000", "release_date": "19950101",
            "device": "CD-1/1", "area": "U", "peripherals": "J", "title": "ALPHA RACER"}


def game0_ip(product: str = GAME0_IP["product"]) -> bytes:
    """a 2,048 B sector with game 0's System ID (ST-040-R4 §4.2), so the menu reads a game id from it"""
    from .iphdr import make_system_id
    return make_system_id(**dict(GAME0_IP, product=product)).ljust(2048, b"\0")


def expected_game_pergame() -> str:
    from . import pergame
    g = pergame.Game("MK-81045@U", title=GAME0_NAME, loader="cwx", saves="on")
    return pergame.delete(pergame.put(PERGAME_SEED, g), "MK-81045@U")


# a corrupt seed (an embedded NUL: the menu reads it as empty, backs it up as
# PERGAME.BAK at the first save, then writes a clean file) and an oversize one (16,385 B: never read, saves refused)
PERGAME_CORRUPT = b"# seeded by omsat.fakecard: corrupt\n[T-4507G@J]\ntitle=Seeded Two\nloader=j\0hl\n"


def pergame_oversize() -> bytes:
    head = PERGAME_SEED.encode("ascii")
    body = (b"#" * 99 + b"\n") * ((16385 - len(head)) // 100)
    out = head + body
    return out + b"#" * (16385 - len(out) - 1) + b"\n"


def expected_corrupt_first_save() -> str:
    """the clean file the corrupt-seed run's first save writes: game 0's section alone"""
    from . import pergame
    return pergame.put("", pergame.Game("MK-81045@U", title=GAME0_NAME, loader="cwx", saves="on"))
FW_MARKER = "aether/FAKESCRIPT.FW"              # the firmware string (READFAIL = s_get_fw_version fails)
SLOWBOOT_MARKER = "aether/FAKESCRIPT.SLOWBOOT"  # each start-up step held ~0.7 s (interstitial captures)
# ONE --diag flag for the fake build's diagnostics.
DIAG_MARKERS = {"lines": "aether/FAKESCRIPT.DIAG", "page1": "aether/FAKESCRIPT.DIAG1",
                "page2": "aether/FAKESCRIPT.DIAG2", "dismiss": "aether/FAKESCRIPT.DIAG3",
                "scroll": "aether/FAKESCRIPT.DIAG4", "page3": "aether/FAKESCRIPT.DIAG5",   # page3: M6 C2
                "page4": "aether/FAKESCRIPT.DIAG6"}                                        # page4: M6 Task 21
DIAG_MARKER = DIAG_MARKERS["lines"]
STUB_BODY = 8 * 1024


def launcher_stub() -> bytes:
    """a LAUNCHER.BIN that passes the menu's header and CRC checks so the fake build's launch reaches
    "Starting game...". It is never run: the fake build stops at "would hand off now" (menu/views/launchgame.c)."""
    from .lnchhdr import make_header
    body = b"OMSAT FAKE LAUNCHER STUB - NEVER EXECUTED".ljust(STUB_BODY, b"\0")   # zeros: never run
    return make_header(body) + body


# The TEST theme's 72 KB BG.BIN makes room for the cover: the loading script never visits the themes.
COVER_ZIP = Path(r"W:\SEGA SATURN RINGS Cover Project-20261117T130330Z-1-001.zip")
COVER_MEMBER = "SEGA SATURN RINGS Cover Project/US/Panzer Dragoon Saga (Disc 1) (USA).jpg"
MOCKUP_GAME = ("Panzer Dragoon Saga", "Team Andromeda", 1998, "RPG", "U", 1, 4)   # title maker year genre area disc/4


def _mockup_artpak(key: str) -> bytes | None:
    import io
    import zipfile
    from .artpak import ArtEntry, write_artpak
    if not COVER_ZIP.is_file():
        return None
    with zipfile.ZipFile(COVER_ZIP) as z:
        img = Image.open(io.BytesIO(z.read(COVER_MEMBER))).convert("RGB")
    return write_artpak([ArtEntry(key, 1, None, img, None, 0)], DATE)


def build(panel_alpha: int = 50, scroll: bool = False, stub: bool = False, loading: bool = False,
          music: bool = True, diag: str | None = None, slowboot: bool = False,
          sd_hw: bool = False, settings_script: bool = False, settings_ini: str | None = None,
          tiles: bool = False, vrtiles: bool = True, fw: str | None = None,
          recent: tuple = (7, 3, 20, 1), idle: bool = False, loader_script: bool = False,
          game_script: bool = False, pgload_script: bool = False, pergame_seed: str = "", pglong: bool = False,
          pgcycle: bool = False,
          pad_script: bool = False, pad3d: bool = False, about_script: bool = False,
          launch_script: bool = False, tool_script: bool = False,
          popup_script: str = "", soak: str = "", soak_cheat: str = "") -> dict[str, bytes]:
    if soak == "cheats" and not popup_script:    # the popups' card (game 0's CHEATS.PAK record, its stub)
        popup_script = "cheats"
    if soak == "import" and not popup_script:    # Settings > Manage / Import Saves' card
        popup_script = "settings"
    games = _games()
    if soak == "ponline":                        # room for the three heroes: 21 games (FAVS and RECENT's still there)
        games = games[:21]
    if popup_script:                             # the launch panel's card with its stub (a failed popup hands off)
        tool_script = True
    if tool_script:                              # the launch panel's card, plus the stub so the loading screen ends
        launch_script = stub = True
    if loader_script or pgload_script:           # the --loading card (dressing, stub), its own pad script
        loading = stub = True
    recs = [GameRecord(k, t, maker="OMSAT TEST", genre=g, region_flags=region_flags_from(a), players=1, year=y)
            for k, t, g, a, y, _, _ in games]
    discs = {}
    if loading:
        t, mk, yr, gn, ar, d, dt = MOCKUP_GAME
        recs[0] = GameRecord(games[0][0], t, maker=mk, genre=GENRES.index(gn), region_flags=region_flags_from(ar),
                             players=1, year=yr, disc_count=dt)
        discs[games[0][0]] = (d, dt, ar)
    for i in LONG_TITLES:
        recs[i].user_flags = USER_TITLE          # the list shows it (and its marquee) instead of the folder's name
    if loader_script:                            # OM_LH_JHL (menu/src/gamesdb.h): Loader = Auto says "JHL (database)"
        recs[LOADER_JHL_GAME].loader_hint = 1
    if pad_script:                               # game 0's own compat row (0x01 OM_CF_3DPAD | 0x02
                                                  # OM_CF_STDPAD), the real dataset's note as it actually reads on
                                                  # a card (PADWARN_NOTE)
        recs[0].compat_flags = 0x03
        recs[0].compat_note = PADWARN_NOTE
    if popup_script:                             # game 0 dressed as the popups' mockup game (its cover below)
        t, mk, yr, gn, ar, d, dt = MOCKUP_GAME
        recs[0] = GameRecord(games[0][0], t, maker=mk, genre=GENRES.index(gn), region_flags=region_flags_from(ar),
                             players=1, year=yr)
    ents = sorted((LibEntry(p, k, area_flags=region_flags_from(discs[k][2] if k in discs else a),
                            image_type=2 if p.endswith(".iso") else 1, folder_id=f,
                            disc=discs[k][0] if k in discs else 1, disc_total=discs[k][1] if k in discs else 1)
                   for k, _, _, a, _, f, p in games), key=lambda e: (e.folder_id, e.path.encode()))
    files: dict[str, bytes] = {p: b"" for *_, p in games}
    folders = list(FOLDERS)
    if soak == "discset":                        # a 2-disc set filling its own folder (LIBRARY.IDX flags: set 1)
        folders.append(Folder(DISCSET_FOLDER, 0))
        for d in (1, 2):
            p = f"{DISCSET_FOLDER}/Disc {d}/panzer{d}.cue"
            ents.append(LibEntry(p, "", area_flags=region_flags_from("J"), image_type=1, folder_id=len(folders) - 1,
                                 disc=d, disc_total=2, sets=1 << 4))
            from .iphdr import make_system_id
            files[p] = make_system_id(**dict(GAME0_IP, product="T-9999G", device=f"CD-{d}/2", area="J",
                                             title="PANZER SAGA")).ljust(2048, bytes(1))
        ents.sort(key=lambda e: (e.folder_id, e.path.encode()))
    if soak in ("online", "onroom", "rooms"):    # the Aether Online games, their ONLINE.IDX and covers
        orecs, oents, ofolders, ofiles = online_files(len(folders))
        recs += orecs
        ents = sorted(ents + oents, key=lambda e: (e.folder_id, e.path.encode()))
        folders += ofolders
        files.update(ofiles)
    if soak == "ponline":                        # the online buckets and their FOLDER art
        pents, pfolders, pfiles = ponline_files(len(folders))
        ents = sorted(ents + pents, key=lambda e: (e.folder_id, e.path.encode()))
        folders += pfolders
        files.update(pfiles)
    if game_script or pgload_script or launch_script:   # M6 Task 18 / launch panel: game 0 has a System ID, so it
                                                          # has a game id (the panel bails to a direct launch without
                                                          # one, launchpanel.c panel_open_selected)
        files[games[0][6]] = game0_ip("MK-81307" if pgload_script else GAME0_IP["product"])
    if game_script:
        files["aether/PERGAME.INI"] = {"corrupt": PERGAME_CORRUPT, "oversize": pergame_oversize()}.get(
            pergame_seed, PERGAME_SEED.encode("ascii"))
        files[GAME_MARKER] = b"per-game panel pad script\n"
    if pgload_script:
        files[PGLOAD_MARKER] = b"panel read-ahead, then launch pad script\n"
    if pgcycle:
        files[PGCYCLE_MARKER] = b"200 A/B launch panel open/close cycles pad script\n"
    if pglong:                                   # 15 s slow panel, the music's refill check
        files[PGLONG_MARKER] = b"15 s slow panel, refill check pad script\n"
    if pad_script:
        files[PADWARN_MARKER] = b"pre-launch pad warning pad script\n"
    if pad3d:
        files[PAD3D_MARKER] = b"port 1 reads the 3D Control Pad's analog-mode id (0x16, HWF-77)\n"
    if about_script:
        files[ABOUT_MARKER] = b"settings > about pad script\n"
    if popup_script:
        if not soak:
            files[POPUP_SCRIPTS[popup_script]] = f"{popup_script}: the in-menu popup pad script\n".encode()
        files.update(popup_files(games[0][0], soak_cheat, saves=not soak or soak == "import"))
    if soak:
        files[SOAK_MARKER] = soak_script(soak)
    if soak == "import":                         # a Kai general save and a Rings folder for the picker to list
        from .bupfile import BupDir, encode
        m = 24210 * 1440 + 4000                  # newer than the card's own copies: copied, never a conflict
        files["SAVES/LATEST/OPTIONS.BUP"] = files["aether/SAVES/_GENERAL/OPTIONS.BUP"]           # present
        files["SAVES/LATEST/RACE_01.BUP"] = encode(BupDir(b"RACE_01", b"TIME TRIAL", 1, m, 3000, 49),
                                                   bytes((i * 3 + 1) & 0xFF for i in range(3000)))
        # present too: the fake card keeps 4 written files, so the run copies one (RACE_01) and IMPORT.TXT
        files["satiator-saves/MK-81045/PANZER_01.BUP"] = files["aether/SAVES/MK-81045[U]/G000/G00001/PANZER_01.BUP"]
        files["aether/FAKESCRIPT.IMPSLOW"] = b"the import's sources read at 64 us a byte\n"
    if tool_script:
        if not popup_script:
            files[TOOL_MARKER] = b"launch panel tools pad script (Cheats, Manage saves)\n"
        art = _mockup_artpak(games[0][0])        # game 0's cover, so the eye's page shows one
        if art:
            files["aether/ART.PAK"] = art
    elif launch_script:
        files[LAUNCH_MARKER] = b"launch panel pad script (A opens it, A again starts it)\n"
    roots = sorted({p.split("/")[0] for p in files})
    files["aether/GAMES.DB"] = write_gamesdb(recs, GENRES, {}, DATE)
    files["aether/LIBRARY.IDX"] = write_libidx(ents, folders, card_fingerprint(roots), DATE)
    files["aether/FAVS.TXT"] = "".join(games[i][6] + "\n" for i in (0, 5, 12)).encode()
    files["aether/RECENT.TXT"] = "".join(games[i][6] + "\n" for i in recent).encode()   # --recent
    if vrtiles:                                  # --no-vrtiles = a card without it (the NO ART fallback)
        files["aether/VRTILES.BIN"] = VRTILES.read_bytes()
    files["aether/SETTINGS.INI"] = (settings_ini.rstrip("\n") + "\n").encode() if settings_ini else \
        b"theme=saturn\nclock=24\nreselect=off\n"
    test_bg = Image.new("RGB", (320, 224), (255, 0, 0))
    test_bg.paste((0, 0, 255), (160, 0, 320, 224))                   # left red, right blue: the CC gate's reference
    files["aether/THEMES/TEST/BG.BIN"] = theme.encode_bg(test_bg, DATE)
    if scroll:
        files[SCROLL_MARKER] = b"held-scroll pad script\n"
    if loading:
        if not pgload_script:                    # PGLOAD has its own marker (above)
            files[LOADER_MARKER if loader_script else LOADING_MARKER] = (b"loader pad script\n" if loader_script
                                                                        else b"loading-screen pad script\n")
        art = _mockup_artpak(games[0][0])
        if art:
            files["aether/ART.PAK"] = art
    if stub:
        files["aether/LAUNCHER.BIN"] = launcher_stub()
    if music:                                    # --no-music: every real card today (review-sound I1's precedence check)
        files["aether/MUSIC/BGM.MUS"] = sound.test_music(blocks=2)
    if diag:
        files[DIAG_MARKERS[diag]] = f"fake diagnostics: {diag}\n".encode()
    if slowboot:
        files[SLOWBOOT_MARKER] = b"start-up steps held for captures\n"
    if sd_hw:
        files[SDHW_MARKER] = b"card reads at ~245 KB/s\n"
    if settings_script:
        files[SETTINGS_MARKER] = b"settings scroll/overscan/loader pad script\n"
    if tiles:
        files[TILES_MARKER] = b"virtual root tiles pad script\n"
    if idle:
        files[IDLE_MARKER] = b"screensaver pad script\n"
    if fw is not None:                           # the fake s_get_fw_version's string (fakesat.c)
        files[FW_MARKER] = fw.encode("ascii")
    files["aether/THEMES/TEST/THEME.INI"] = theme.theme_ini("TEST", "OMSAT", text="FFFFFF", text_hi="FFFF00",
                                                              panel="00FF00", cursor="FF00FF",
                                                              panel_alpha=panel_alpha).encode()
    if loading or tool_script:                  # the cover's room in the blob
        del files["aether/THEMES/TEST/BG.BIN"], files["aether/THEMES/TEST/THEME.INI"]
    if soak == "ponline":                        # three heroes' room (153,600 B): no theme, music or VRTILES.BIN
        del files["aether/THEMES/TEST/BG.BIN"], files["aether/THEMES/TEST/THEME.INI"]
        files.pop("aether/MUSIC/BGM.MUS", None)
        files.pop("aether/VRTILES.BIN", None)
    if soak in ("online", "onroom", "rooms"):    # two covers' room in the blob (the online soak visits no theme)
        del files["aether/THEMES/TEST/BG.BIN"], files["aether/THEMES/TEST/THEME.INI"]
        files.pop("aether/MUSIC/BGM.MUS", None)
    return files


def user_card(card_dir: Path, stage_dir: Path) -> dict[str, bytes]:
    from .gamesdb import read_gamesdb
    ents, folders, _ = read_libidx((Path(card_dir) / "LIBRARY.IDX").read_bytes())
    recs, genres, aliases = read_gamesdb((Path(card_dir) / "GAMES.DB").read_bytes())
    keys = {aliases.get(e.key, e.key) for e in ents if e.key}
    files: dict[str, bytes] = {}
    for e in ents:
        base = Path(stage_dir) / e.path
        files[e.path] = base.read_bytes()
        if e.path.lower().endswith(".cue"):                       # the cue's own FILE line names its stand-in bin
            for line in files[e.path].decode("ascii", "replace").splitlines():
                if line.strip().upper().startswith("FILE "):
                    name = line.split('"')[1]
                    files[e.path.rsplit("/", 1)[0] + "/" + name] = (base.parent / name).read_bytes()
    roots = sorted({p.split("/")[0] for p in files} | {"aether"})
    files["aether/LIBRARY.IDX"] = write_libidx(ents, folders, card_fingerprint(roots), DATE)
    files["aether/GAMES.DB"] = write_gamesdb([r for r in recs if r.key in keys], genres,
                                               {a: c for a, c in aliases.items() if c in keys}, DATE)
    files["aether/SETTINGS.INI"] = b"theme=saturn\nclock=24\n"
    files["aether/VRTILES.BIN"] = VRTILES.read_bytes()             # M6 C3
    return files


def pack(files: dict[str, bytes]) -> bytes:
    names = sorted(files)
    table_end = 16 + ENT * len(names)
    table, data = bytearray(), bytearray()
    for n in names:
        raw = n.encode("utf-8")
        if len(raw) > 255:
            raise ValueError(f"path over 255 bytes: {n}")
        table += raw.ljust(256, b"\0") + struct.pack(">II", table_end + len(data), len(files[n]))
        data += files[n] + b"\0" * (-len(files[n]) % 4)
    return MAGIC + struct.pack(">II", len(names), 0) + bytes(table) + bytes(data)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--panel-alpha", type=int, default=50)
    ap.add_argument("--scroll", action="store_true",
                    help="the held-scroll pad script instead of the frozen tour (review-13a I6)")
    ap.add_argument("--loading", action="store_true",
                    help="the launch / cancel pad script (Task 13c) instead of the frozen tour")
    ap.add_argument("--no-music", action="store_true", help="no aether/MUSIC/BGM.MUS (like every real card today)")
    ap.add_argument("--launcher-stub", action="store_true",
                    help="add a LAUNCHER.BIN that passes the CRC, so a launch reaches 'Starting game...' (Task 13c)")
    ap.add_argument("--diag",
                    nargs="?", const="lines", default=None, choices=sorted(DIAG_MARKERS),
                    help="fake diagnostics (Ruling M3-R45, one flag): bare or 'lines' = the developer boot lines and "
                         "tour counters on NBG0; 'page1' / 'page2' / 'dismiss' = the diag-combo pad script that opens "
                         "the hidden diagnostics screen and idles on page 1, on page 2, or back in the game list")
    ap.add_argument("--slowboot", action="store_true",
                    help="hold each start-up step ~0.7 s so the interstitial can be captured (Task 13d)")
    ap.add_argument("--sd-hw", action="store_true",
                    help="every card read at the user's measured SD rate (~245 KB/s, 4 us a byte) instead of instant "
                         "(or the loading script's 1 MB/s): hardware-like loading-screen timing")
    ap.add_argument("--settings-script", action="store_true",
                    help="the Settings pad script (M6 Task 4): scrolls to Safe area, cycles overscan and Loader, "
                         "instead of the frozen tour")
    ap.add_argument("--tiles", action="store_true",
                    help="M6 C3: rest on each of the five virtual root folders in turn (their art tiles), instead of "
                         "the frozen tour")
    ap.add_argument("--idle-script", action="store_true",
                    help="M6 Task 14: the screensaver pad script (no input for ~83 s, then one A that must only wake "
                         "it); give saver=1 with --settings-ini")
    ap.add_argument("--loader-script", action="store_true",
                    help="M6 Task 17: the --loading card with the LAUNCHER.BIN stub; Favorites, launch the third game "
                         "(loading screen: CWX (auto)), then the second, whose GAMES.DB hint is JHL (JHL (database))")
    ap.add_argument("--game-script", action="store_true",
                    help="M6 Task 18: the per-game panel pad script (C on the first favorite, its loader and saves, "
                         "the Per-game list, Forget); a seeded PERGAME.INI; use with --diag lines for the file's CRC")
    ap.add_argument("--pgload-script", action="store_true",
                    help="M6 Task 18: the --loading card; the dressed game's panel open 4 s, then its launch (the "
                         "loading screen's background read ahead); use with --sd-hw --diag lines")
    ap.add_argument("--pgcycle-script", action="store_true",
                    help="the --pgload-script card, then 200 cycles of A (launch panel) and B (close), 1 s apart")
    ap.add_argument("--pglong-script", action="store_true",
                    help="M6 Task 18b fix round: as --pgload-script, but the panel stays 15 s with 8 V-blank "
                         "iterations and SD stalls; its close prints MUSR <B/s> U<underruns> PASS|FAIL")
    ap.add_argument("--pergame-seed", default="", choices=["", "corrupt", "oversize"],
                    help="M6 Task 18 (review I2): with --game-script, a corrupt (embedded NUL) or oversize (16,385 B) "
                         "PERGAME.INI instead of the two-section seed")
    ap.add_argument("--expected-pergame", action="store_true",
                    help="M6 Task 18: print the PERGAME.INI the --game-script run must end with (length, CRC-32) "
                         "and exit")
    ap.add_argument("--recent", default=None,
                    help="M6 Task 13: RECENT.TXT's games by number, most recent first (e.g. 16,7: game 16 is in "
                         "Shooters/Classic); default 7,3,20,1")
    ap.add_argument("--fw", default=None,
                    help="M6 Task 12: the Satiator firmware string the fake build reads (e.g. v158; READFAIL = the "
                         "read fails); default: no marker, a passing v163")
    ap.add_argument("--no-vrtiles", action="store_true",
                    help="M6 C3: no aether/VRTILES.BIN (the virtual root folders show NO ART and a named message)")
    ap.add_argument("--settings-ini", default=None,
                    help="M6 Task 5: the card's SETTINGS.INI text instead of the default (\\n separates lines, "
                         "e.g. \"overscan=24\\ntheme=saturn\"); the frozen tour and the scripts are unchanged")
    ap.add_argument("--user-card", nargs=2, metavar=("CARD_DIR", "STAGE_DIR"),
                    help="a real card's LIBRARY.IDX/GAMES.DB and stand-in images instead of the synthetic games "
                         "(2026-11-20 sort report); the frozen tour, no music")
    ap.add_argument("--pad-script", action="store_true",
                    help="M6 Task 19: game 0 (the first favorite) carries Golden Axe: The Duel's compat flags/note "
                         "(0x03, PADWARN_NOTE); A on Favorites then A again attempts to launch it -- with --pad3d "
                         "the warning should show, without it the launch proceeds straight away")
    ap.add_argument("--pad3d", action="store_true",
                    help="M6 Task 19: port 1 reads the Sega 3D Control Pad's analog-mode id (0x16, HWF-77) instead "
                         "of whatever Mednafen's own SMPC emulation reports; menu/app/fake/fakepad.c om_fakepad_port1_id")
    ap.add_argument("--about-script", action="store_true",
                    help="Settings > About pad script: Start, Down x15 (clamps) to the last row (About), A opens the "
                         "page, B returns to Settings")
    ap.add_argument("--launch-script", action="store_true",
                    help="the launch panel pad script (user decision 2026-11-23): Favorites, A opens the panel on "
                         "Launch (row 0), A again starts it (double-tap); needs an IP.BIN stand-in like --game-script")
    ap.add_argument("--tool-script", action="store_true",
                    help="the launch panel's Cheats and Manage saves rows, each handed off through the loading "
                         "screen (the --launch-script card plus the LAUNCHER.BIN stub)")
    ap.add_argument("--popup-script", default="", choices=["", "cheats", "saves", "settings"],
                    help="the in-menu popups (2026-11-25): Cheats or Manage saves from the launch panel, or Settings > "
                         "Manage saves, over the dimmed list (the --tool-script card plus CHEATS.PAK and card saves)")
    ap.add_argument("--soak", default="", choices=["", *SOAKS],
                    help="a pad soak that never ends (fakepad.c soak_tick): cheats = the Cheats popup (toggle every "
                         "row, scroll, save and close, reopen); settings = Settings held scrolls and About in and out; import = Settings > Manage / Import "
                         "Saves' import picker in and out")
    ap.add_argument("--soak-cheat", default="",
                    help="with --soak cheats: game 0's CHEATS.PAK record is this key's from tools/data/cheats/CHEATS.PAK "
                         "(e.g. MK81200-50, Daytona USA)")
    a = ap.parse_args(argv)
    if a.expected_pergame:
        import zlib
        t = expected_game_pergame().encode("ascii")
        print(f"PG LEN {len(t)} CRC {zlib.crc32(t):08X}")
        print(t.decode("ascii"), end="")
        c = expected_corrupt_first_save().encode("ascii")
        print(f"corrupt seed: BAK {len(PERGAME_CORRUPT)} {zlib.crc32(PERGAME_CORRUPT):08X}; first save PG LEN {len(c)} "
              f"CRC {zlib.crc32(c):08X}")
        o = pergame_oversize()
        print(f"oversize seed: {len(o)} B, CRC {zlib.crc32(o):08X} (never written)")
        return 0
    if a.user_card:
        files = user_card(Path(a.user_card[0]), Path(a.user_card[1]))
    else:
        files = build(a.panel_alpha, a.scroll, a.launcher_stub, a.loading, not a.no_music, a.diag, a.slowboot,
                       a.sd_hw, a.settings_script,
                       a.settings_ini.replace("\\n", "\n") if a.settings_ini is not None else None, a.tiles,
                       not a.no_vrtiles, a.fw,
                       tuple(int(v) for v in a.recent.split(",")) if a.recent else (7, 3, 20, 1),
                       a.idle_script, loader_script=a.loader_script, game_script=a.game_script,
                       pgload_script=a.pgload_script or a.pglong_script or a.pgcycle_script,
                       pgcycle=a.pgcycle_script, pergame_seed=a.pergame_seed,
                       pglong=a.pglong_script,
                       pad_script=a.pad_script, pad3d=a.pad3d, about_script=a.about_script,
                       launch_script=a.launch_script, tool_script=a.tool_script,
                       popup_script=a.popup_script, soak=a.soak, soak_cheat=a.soak_cheat)
    blob = pack(files)
    if len(blob) > MAX_BLOB:
        print(f"FAKECARD {len(blob)} B exceeds MAX_BLOB {MAX_BLOB} B (plan D5)")
        return 1
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_bytes(blob)
    print(f"FAKECARD: {len(blob)} B, {len(files)} files"
          f"{' (held-scroll script)' if a.scroll else ''}{' (loading script)' if a.loading else ''}"
          f"{' (LAUNCHER.BIN stub)' if a.launcher_stub else ''}{f' (diag {a.diag})' if a.diag else ''}"
          f"{' (slow boot)' if a.slowboot else ''}{' (SD at hardware rate)' if a.sd_hw else ''}"
          f"{' (settings script)' if a.settings_script else ''}{' (tiles script)' if a.tiles else ''}"
          f"{' (about script)' if a.about_script else ''}{' (launch script)' if a.launch_script else ''}"
          f"{' (no VRTILES.BIN)' if a.no_vrtiles else ''}{f' (fw {a.fw!r})' if a.fw is not None else ''}"
          f"{' (SETTINGS.INI ' + repr(a.settings_ini) + ')' if a.settings_ini else ''} -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
