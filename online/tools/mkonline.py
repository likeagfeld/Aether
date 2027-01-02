#!/usr/bin/env python3
"""Make the switchboard's online discs from your own disc images.

  mkonline.py GAME SOURCE.cue OUTDIR     one game (GAME: SBDHL, SBTANK, SBWH4, SBVON, ... or 'list')
  mkonline.py all SOURCE_DIR OUTDIR      every release disc's image found under SOURCE_DIR

Writes OUTDIR/AetherOnlineGames/<NAME>/<NAME>.cue (the folder a Satiator card and Aether read), NAME the game's plain title plus " (Aether)" (mkaether.py DISPLAY_NAMES; the code for
a disc not in a release), with a new Track 01 beside the untouched audio tracks, every track named <NAME> (Track NN).bin (hard links when
SOURCE and OUTDIR share a drive, else copies; an image with one .bin for every track is first cut into Redump's
one file per track), and out.desc: the Satiator's description of the image, which a disc's
switchboard mounts to start another game (the Satiator menu writes the same bytes when it boots one). Never writes to SOURCE. Runs mkdisc.py and patches/*/mk*.py.
The switchboard and hooks come from bin/ (the PATCH-YOUR-OWN kit) or build/ and patches/*/build/ (a checkout, after
./build.sh and patches/*/build.sh). Nothing else: no library or boot files of anyone else's.
Every lockstep disc boots on our own chain: our loader (sb/build/loader.bin, or bin/'s) as the root file 0, our
launcher, no library, AETHER/SB.BIN and AETHER.DSC (mkdisc.py --own-boot); its patch step lays it out with no library
files; a disc whose retail release ships its own library (Saturn Bomberman) keeps its files untouched and unreferenced
(--keep-retail: nothing loads the library or boots its old launcher). Relay discs keep
the retail disc's own boot files.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import namedtuple
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONLINE = HERE.parent         # Aether's online/: sb/ (the switchboard image), patches/ (the hooks)
sys.path.insert(0, str(HERE))
from mkdesc import desc  # noqa: E402
from mkdisc import cue_sheet, needs_split, split_cue, track01_md5  # noqa: E402
from mkaether import DISPLAY_NAMES  # noqa: E402
KIT = (HERE / "bin").is_dir()
IMAGE = HERE / "bin/switchboard.bin" if KIT else ONLINE / "sb/build/switchboard.bin"
LOADER = str(IMAGE.parent / "loader.bin")
# The images the reference Track 01 md5s below were made with (the 2026-11-27 kit); other builds make other bytes.
REF_IMAGES = {"switchboard": "281cba7c1f5ab89228aaf2fced65f100", "bomb": "7df04cdd0bc5f8e63510aef2838ef355",
              "gh": "cfc08ea06898aefe768557c14c2fc743", "mega": "e229c352f6a772fe32a57b5558a026bb",
              "dh": "d3d8b21d7aa641d64b90078e8ad76867", "dt": "71967d190f63896f6b959cedd83fd760",
              "wh": "b7089262301b761d603a196d66b57f82"}
SB = ["--dial", "#199#", "--wait", "#099#"]


PROBE = False               # --probe: the lag probe hooks (PROBE=1, patches/*/build-probe/), never a release disc
ADAPTER = False             # --adapter: the disc also plays on the WiFi adapter (adapterfile.py); the room program built with P2LINK=1


def boot_args(name):
    """mkdisc.py's boot chain arguments: ours for a lockstep disc; a relay disc keeps its own."""
    if "--mailbox" not in GAMES[name].args:
        return []
    return ["--loader", LOADER, "--own-boot"] + ([] if zero_unread(GAMES[name].patch) else ["--keep-retail"])


def patch_args(name):
    """The patch step's arguments: our loader, then GAMES'."""
    return ["--loader", LOADER] + GAMES[name].patch[2]


def hook(patch, short):
    if PROBE:
        return ONLINE / "patches" / patch / "build-probe" / "hook.bin"
    return HERE / ("bin/hook-%s.bin" % short) if KIT else ONLINE / ("patches/%s/build/hook.bin" % patch)


# name: what a player sees (DISPLAY_NAMES' for a release disc: folders, games.json), source image, its Track 01 md5, patch step or None, mkdisc args,
# Track 01 md5 made with this kit's image, retail: False for a disc not in a release (a new game: its
# match id is in NEXT_IDS only)
Game = namedtuple("Game", "name source md5 patch args ref retail", defaults=(True,))
GAMES = {
    "SBVON": Game(DISPLAY_NAMES["SBVON"], "Virtual-On NetLink Edition (USA), Redump",
                  "66469c33475be07f8d905c79aff49df9", ("virtual-on/mkvon.py", "von", []),
                  SB + ["--mailbox", "06003FFC"], None),
    "SBDAY": Game(DISPLAY_NAMES["SBDAY"], "Daytona USA C.C.E. NetLink Edition (USA), Redump",
                  "7c17cd2cbdfbd5dbe6caff6387cdd73f", ("daytona/mkday.py", "day", []),
                  SB + ["--mailbox", "06003FFC", "--save", "DAYTONA97ON:002FC000:FC4"], None),
    "SBPB3": Game(DISPLAY_NAMES["SBPB3"], "Puzzle Bobble 3 for SegaNet (Japan), GS-7113",
                  "249f9e028652bf784570cfd5ed4f3edb", ("puzzle-bobble-3/mkpb3.py", "pb3", []),
                  SB + ["--mailbox", "06003FFC"], None),
    "SBWWS": Game(DISPLAY_NAMES["SBWWS"], "Sega Worldwide Soccer 98 (Japan), GS-9187",
                  "263d0a334783501de0d6606b1a42658d", ("worldwide-soccer-98/mkwws.py", "wws", []),
                  SB + ["--mailbox", "06003FFC"], None),
    "SBTUSK": Game(DISPLAY_NAMES["SBTUSK"], "Shadows of the Tusk (Japan), T-14319G",
                  "16b7f7e39f8fabbbeadbf714b2d72945", ("shadows-of-the-tusk/mktusk.py", "tusk", []),
                  SB + ["--mailbox", "06003FFC", "--save", "TUSK_ONLINE:002FC000:A20"], None),
    "SBRALJ": Game(DISPLAY_NAMES["SBRALJ"], "Sega Rally Championship Plus, NetLink Edition (USA), Redump",
                   "8d7cce7bb1d6f2744c0ee68593527c86", ("sega-rally/mkra.py", "ral", []),
                   SB + ["--mailbox", "06003FFC", "--save", "RALLYPLS_ON:002FC000:13C0"], None),
    "SBVFR": Game(DISPLAY_NAMES["SBVFR"], "Virtua Fighter Remix for SegaNet (Japan), GS-7103",
                  "2f477a8f8d5b156c14bf2278ffa69370", ("virtua-fighter-remix/mkvfr.py", "vfr", []),
                  SB + ["--mailbox", "06003FFC"], None),
    "SBDEC": Game(DISPLAY_NAMES["SBDEC"], "DecAthlete (USA), Redump",
                  "184a84079bb2fbca2f8486d32c313563", ("decathlete/mkda.py", "dec", []),
                  SB + ["--mailbox", "06003FFC", "--save", "DECATHLT_ON:002FC000:4B8"], None),
    "SBPUYO": Game(DISPLAY_NAMES["SBPUYO"], "Puyo Puyo Sun for SegaNet (Japan), GS-7111",
                  "09074d619ccc5d7a115f7d3d4f1127f4", ("puyo-puyo-sun/mkpuyo.py", "puyo", []),
                  SB + ["--mailbox", "06003FFC"], None),
    "SBBOMB": Game(DISPLAY_NAMES["SBBOMB"], "Saturn Bomberman (USA) (1S), Redump",
                   "b0911243c1b96bdab6ecb5a641e81b4b", ("bomberman/mkbomb.py", "bomb", []),
                   SB + ["--mailbox", "06005FFC", "--save", "BOMBERSO_01:06002EB0:C"], "b8de9ac86991163daf07eea43262c1dd"),
    "SBGH": Game(DISPLAY_NAMES["SBGH"], "Guardian Heroes (USA), Redump",
                 "bfd0671f56d4580627f3a607cf1044a8", ("guardian-heroes/mkgh.py", "gh", []),
                 SB + ["--mailbox", "06003FFC", "--save", "GUARDIAN_ON:002FC000:488"], "1dc88c5ed25b6b072da9f8b9679d532b"),
    "SBMEGA": Game(DISPLAY_NAMES["SBMEGA"], "Fighters Megamix (USA) (RE), Redump",
                   "ce4bfcd83a6efdba045d0ced146b9fa4", ("megamix/mkfm.py", "mega", []),
                   SB + ["--mailbox", "06003FFC", "--save", "FIGHTERS_ON:06003A58:574"],
                   "f9c708683842f5dfb04b9dcd68e8ad26"),
    "SBDHL": Game(DISPLAY_NAMES["SBDHL"], "Die Hard Arcade (USA), retail",
                  "cf92e7e4283e4b00a74855d5ec98a35f", ("die-hard/mkdh.py", "dh", []),
                  SB + ["--mailbox", "06003FFC"], "b59904a89be2a0316114afa704f4ec81"),
    "SBTANK": Game(DISPLAY_NAMES["SBTANK"], "Duke Nukem 3D (USA) (Death Tank Zwei)",
                   "653f4d65c053e2f5b44ab1bd09ceb69a", ("death-tank/mkdt.py", "dt", []),
                   SB + ["--mailbox", "06003FFC", "--save", "DEATHTNK_ON:060FE000:C80"],
                   "c667e8aa83e754a06e874ce24fe14ec5"),
    "SBRSG": Game(DISPLAY_NAMES["SBRSG"], "Radiant Silvergun (Japan), retail",
                  "86a11ab20e5f78ee4244cadda558cc25", ("radiant-silvergun/mkrsg.py", "rsg", []),
                  SB + ["--mailbox", "06002FFC", "--save", "RADIANT_ON:002FC000:74C"], None),
    "SBWH4": Game(DISPLAY_NAMES["SBWH4"], "Winter Heat (USA), retail",
                  "3a10f37b8fec880a0981868242809b28", ("winter-heat/mkwh.py", "wh", []),
                  SB + ["--mailbox", "06003FFC", "--save", "WINTERHT_ON:002FC000:8C8"],
                  "a26a1f757988adc0390744990379535d"),
    "SBKER4": Game(DISPLAY_NAMES["SBKER4"], "Keriotosse! (Japan), Redump",
                   "dbad4a2f0025e096b9b1033c0fe44d8e", ("keriotosse/mkker4.py", "ker4", []),
                   SB + ["--mailbox", "060F3BFC", "--save", "KERIOTOSSO0:06003300:5C"], None),
    "SBGAREG": Game(DISPLAY_NAMES["SBGAREG"], "Battle Garegga (Japan), Redump",
                    "b0c6d96fe425ac8468f9ea0eff44143d", ("battle-garegga/mkbgg.py", "bgg", []),
                    SB + ["--mailbox", "06003FFC", "--save", "GAREGGA_ON:002FC000:14D0"], None),
    "SBGFORCE": Game(DISPLAY_NAMES["SBGFORCE"], "Guardian Force (Japan), Redump",
                     "bcfc800d2697f324f4092d0f3c0b1286", ("guardian-force/mkgf.py", "gf", []),
                     SB + ["--mailbox", "06003FFC", "--save", "GUARDF_ON:002FC000:1D0"], None),
    "SBDDP": Game(DISPLAY_NAMES["SBDDP"], "DoDonPachi (Japan), Redump",
                  "52a1db1f0a2f60b8dc19e96a0ef39203", ("dodonpachi/mkddp.py", "ddp", []),
                  SB + ["--mailbox", "06003FFC", "--save", "DODONPAC_ON:002FC000:1C0"], None),
    "SBFV": Game(DISPLAY_NAMES["SBFV"], "Fighting Vipers (USA) (6S), Redump",
                 "34aa336b0a11b0b29c54ef4e9573c814", ("fighting-vipers/mkfv.py", "fv", []),
                 SB + ["--mailbox", "06003FFC", "--save", "FVIPER_ON:002FC000:C10"], None),
    "SBVF2": Game(DISPLAY_NAMES["SBVF2"], "Virtua Fighter 2 (USA) (RE), Redump",
                  "59931fdb3d121315268ca2a6348ad8d6", ("virtua-fighter-2/mkvf2.py", "vf2", []),
                  SB + ["--mailbox", "06003FFC", "--save", "VFIGHTER_ON:002FC000:2CA8"], None),
    "SBFPS": Game(DISPLAY_NAMES["SBFPS"], "Fire Prowrestling S - 6Men Scramble (Japan) (2M), Redump",
                  "737e83c03bb52f42a2d1e734cda1117b", ("fire-pro-s/mkfps.py", "fps", []),
                  SB + ["--mailbox", "06003FFC"], None),
    "SBTDD3": Game(DISPLAY_NAMES["SBTDD3"], "Three Dirty Dwarves (USA), Redump",
                   "14aad12cee42a5d1119cf3c8560e7d3a", ("three-dirty-dwarves/mk3dd.py", "tdd3", []),
                   SB + ["--mailbox", "060FC0FC", "--save", "3DWARVES_ON:060FC000:10"], None),
    "SBOASIS": Game(DISPLAY_NAMES["SBOASIS"], "Legend of Oasis, The (USA), Redump",
                    "eb0ba70a984d74fceec62f35b26e999d", ("legend-of-oasis/mkoasis.py", "oasis", []),
                    SB + ["--mailbox", "06003FFC", "--save", "OASIS2ONSV0:002FF000:2B8"], None),
    # the game's own two-player co-op (Idaten and Benten); no save
    "SBCHO": Game(DISPLAY_NAMES["SBCHO"], "Chou Aniki - Kyuukyoku... Otoko no Gyakushuu (Japan), Redump",
                  "4cfc765d24e06db5872f599c05d7d7bd", ("cho-aniki/mkcho.py", "cho", []),
                  SB + ["--mailbox", "06003FFC"], None),
    # the game's own two-player co-op (seat 2 joins in play with Start); the hook rides on A00.BIN
    "SBCOTTON": Game(DISPLAY_NAMES["SBCOTTON"], "Magical Night Dreams - Cotton Boomerang (Japan), Redump",
                     "b84b0a35d3e4dec786862cb12e7a36bd", ("cotton-boomerang/mkcb.py", "cb", []),
                     SB + ["--mailbox", "06003FFC", "--save", "COTTONBM_ON:002FC000:658"], None),
    # two-player versus; the hook rides on 1STREAD.PRG and BACKUP.Z carries its save name and unlocks
    "SBSFA": Game(DISPLAY_NAMES["SBSFA"], "Street Fighter Alpha - Warriors' Dreams (USA), Redump",
                  "bdc3ac318f0b249b07399d7a7c4eeea4", ("street-fighter-alpha/mksfa.py", "sfa", []),
                  SB + ["--mailbox", "06003FFC", "--save", "SF_ALPHA_ON:002FC000:7D4"], None),
    # the four-player tap, one player per console; the hook rides in the IP and 1STPROG.BIN's last sector
    "SBBLAST": Game(DISPLAY_NAMES["SBBLAST"], "Blast Chamber (USA), Redump",
                    "7491d990e6160c58d076c9c248aa9214", ("blast-chamber/mkbc.py", "bc", []),
                    SB + ["--mailbox", "06003FFC", "--save", "BLASTCH_ON:060FE000:390"], None),
    # two players, one per console: co-op on Bo Bayles' restored patch, and the game's own two-player Versus; the hook
    # rides past 0.BIN in its file and in BRIP.BIN's tail
    "SBBR": Game(DISPLAY_NAMES["SBBR"], "Burning Rangers (USA), Redump",
                 "5342ca09437538bcbabf224df5a856d4", ("burning-rangers/mkbr.py", "br", []),
                 SB + ["--mailbox", "06003FFC", "--save", "BRANGERS_ON:060FE000:740"], None),
    # two players, one per console: the game's own network mode on LikeAGFeld's glue; the hook is its own file, its
    # sites go in RAM (no retail file written)
    "SBWC2": Game(DISPLAY_NAMES["SBWC2"], "WarCraft II - The Dark Saga (USA), Redump",
                  "634edb3622c00b75f55bbcf8d377420e", ("warcraft-ii/mkwc2.py", "wc2", []),
                  SB + ["--mailbox", "06003FFC"], None),
    # two players, one per console: Astal and the bird; the hook rides behind A0SYS.BIN. No save
    "SBASTAL": Game(DISPLAY_NAMES["SBASTAL"], "Astal (USA), Redump",
                    "b89c9cc616ea75adb44314bdd74e2121", ("astal/mkastal.py", "astal", []),
                    SB + ["--mailbox", "06003FFC"], None),
    "SBDUKE": Game(DISPLAY_NAMES["SBDUKE"], "Duke Nukem 3D (USA), Redump",
                   "653f4d65c053e2f5b44ab1bd09ceb69a", ("duke-nukem-3d/mkduke.py", "duke", []),
                   SB + ["--mailbox", "06003FFC"], None),
    "SBSONR": Game(DISPLAY_NAMES["SBSONR"], "Sonic R (USA, Brazil), Redump",
                   "8874c43a33afb9e6799b531a387c02f2", ("sonic-r/mksonr.py", "sonr", []),
                   SB + ["--mailbox", "06003FFC", "--save", "SONIC_R__ON:002FC000:150"], None),
    "SBNIGHT": Game(DISPLAY_NAMES["SBNIGHT"], "NiGHTS into Dreams (USA) (with 3D Control Pad), Redump",
                    "fed63f3007dfb6c1777a5e52dcb1fc4a", ("nights/mknights.py", "nits", []),
                    SB + ["--mailbox", "06003FFC", "--save", "NIGHTS_ON01:002FC000:740"], None),
    "SBMANX": Game(DISPLAY_NAMES["SBMANX"], "Manx TT SuperBike (USA), Redump",
                   "9cd6757b4d14a8009e7f60cb7b7749ea", ("manx-tt/mkmanx.py", "manx", []),
                   SB + ["--mailbox", "06003FFC", "--save", "MANXTT_ON01:002FC000:1414"], None),
    "SBSTREET": Game(DISPLAY_NAMES["SBSTREET"], "Street Racer Extra (Japan), Redump",
                     "c443dbeb05cee26a07dc177e89ff86ef", ("street-racer/mkstreet.py", "strt", []),
                     SB + ["--mailbox", "06003FFC", "--save", "STREET_R_ON:002FC000:400"], None),
    "SBVRACE": Game(DISPLAY_NAMES["SBVRACE"], "Virtua Racing (USA) (15S), Redump",
                    "3879222252c6cd12c5311ef9e05ec9e3", ("virtua-racing/mkvr.py", "vrac", []),
                    SB + ["--mailbox", "06003FFC", "--save", "VRONLINE_00:002FC000:950"], None),
    "SBPUZZ": Game(DISPLAY_NAMES["SBPUZZ"], "Super Puzzle Fighter II Turbo (USA), Redump",
                   "b1e230ce20706615af0f1edaf2291345", ("puzzle-fighter/mkspf.py", "spf", []),
                   SB + ["--mailbox", "06003FFC", "--save", "PZL_F_ON_01:002FC000:1E0"], None),
    "SBPARO": Game(DISPLAY_NAMES["SBPARO"], "Sexy Parodius (Japan), Redump",
                   "84dca55d9d6d3ce5a0e9855aa2d4fc96", ("sexy-parodius/mksexy.py", "sexy", []),
                   SB + ["--mailbox", "06003FFC", "--save", "SEXYPARO_ON:002FC000:A0"], None),
    "SBSALA": Game(DISPLAY_NAMES["SBSALA"], "Salamander Deluxe Pack Plus (Japan), Redump",
                   "169d675542c5515e1a04241419cf4d73", ("salamander/mksala.py", "sala", []),
                   SB + ["--mailbox", "06003FFC", "--save", "SALAMAND_ON:002FC000:1F4"], None),
    "SBBATS": Game(DISPLAY_NAMES["SBBATS"], "Batsugun (Japan), Redump",
                   "f926cebcc89bc05f85133987c2dde2da", ("batsugun/mkbats.py", "bats", []),
                   SB + ["--mailbox", "06003FFC", "--save", "BATSUGUN_ON:002FC000:2D0"], None),
    "SBELEV": Game(DISPLAY_NAMES["SBELEV"], "Elevator Action^2 - Returns (Japan), Redump",
                   "b3ef66f9cbc8b007560c4a5d11c69aed", ("elevator-action/mkelev.py", "elev", []),
                   SB + ["--mailbox", "06003FFC", "--save", "ELEVATOR_ON:002FC000:FC"], None),
    "SBXVSF": Game(DISPLAY_NAMES["SBXVSF"], "X-Men vs. Street Fighter (Japan) (3M), Redump",
                   "0c9a8b0b0e062943b458c7f2bf381119", ("xmen-vs-street-fighter/mkxvsf.py", "xvsf", []),
                   SB + ["--mailbox", "06003FFC", "--save", "XMEN_VS_ON_:002FC000:3E0"], None, False),
}

# The lockstep discs' published match ids (games.json, sbhelper.py ROOM_GAME_IDS): mkdisc.py's default is a CRC over the
# game's files, hooks included, so a hook rebuild would move the id. Change one only when the lockstep wire changes.
MATCH_IDS = {"SBBOMB": "A3215DBE", "SBGH": "A154E673", "SBMEGA": "35D0E4A3", "SBDHL": "72081C65",
             "SBTANK": "1EC6F407", "SBWH4": "7D2AEB53", "SBKER4": "AA3A761B", "SBWC2": "BD880F64",
             "SBGAREG": "300C1E27", "SBGFORCE": "0DD9E9EB", "SBDDP": "A22C6474", "SBFV": "B2F55A26",
             "SBVF2": "C2596FFE", "SBRSG": "BA602E22", "SBFPS": "14478C47", "SBTDD3": "69E5D321",
             "SBOASIS": "F38A5D3D", "SBCHO": "C3C07C4B", "SBCOTTON": "1D3B04CE", "SBSFA": "F82EA952",
             "SBBLAST": "D3886429", "SBBR": "A20FF819", "SBDEC": "14071EF0",
             "SBRALJ": "D00E85D1", "SBDAY": "9E374B4A", "SBVON": "FA6315FF", "SBPB3": "61B4B7F1",
             "SBVFR": "85EC2AEC", "SBPUYO": "14EC1AFB", "SBWWS": "C3199A15", "SBTUSK": "1FBA7B8E",
             "SBASTAL": "EFFEF4D1", "SBDUKE": "44E8334D", "SBSONR": "5C4D407D",
             "SBNIGHT": "A4A436D2", "SBMANX": "07EB393A", "SBSTREET": "87D0D60E", "SBVRACE": "CCEC903A",
             "SBPUZZ": "3A56EEB9", "SBPARO": "7A155013", "SBSALA": "4DBC011E", "SBBATS": "6A53A0C3", "SBELEV": "5DC721CE"}

# The same games' discs for the NetLink modem only (without --adapter), in the feed until the discs for both modems replaced them: retired,
# still what this kit builds and what pins.json holds. The last six were in no feed.
MODEM_IDS = {"SBBOMB": "36E71D08", "SBGH": "3FCA5FFB", "SBMEGA": "FD74A9D3", "SBDHL": "342BC13B", "SBTANK": "038016A5",
             "SBWH4": "C8377E6E", "SBKER4": "D02A72D3", "SBWC2": "AA8B266E", "SBGAREG": "FB60C5EE", "SBGFORCE": "3B4B7757",
             "SBDDP": "FB760DF2", "SBFV": "56E4E852", "SBVF2": "991AD689", "SBRSG": "300E33BE", "SBFPS": "E80DA35D",
             "SBTDD3": "9E1A2E02", "SBOASIS": "0CF41175", "SBCHO": "495F9E49", "SBCOTTON": "89005BE5", "SBSFA": "B6B75AE1",
             "SBBLAST": "51C94A11", "SBBR": "C0392131", "SBDEC": "057E7EEF", "SBRALJ": "4B57DD4E", "SBVON": "E6B04577",
             "SBASTAL": "E793BA00", "SBDUKE": "AF9B9A41", "SBSONR": "824C4DCA", "SBNIGHT": "F64DBC6E", "SBMANX": "8F7C4442",
             "SBSTREET": "C38E1058", "SBVRACE": "54511DA7", "SBPUZZ": "4E1F8A33", "SBPARO": "75161DBC",
             "SBSALA": "97EB05B8", "SBBATS": "05BBECC6", "SBELEV": "D1FF0866"}

# The title players see on the Saturn and in the helper's lists, which the helper also matches the game on
# (sbhelper.py ROOM_GAMES): the plain retail title, at most 24 characters (TITLE_MAX); mkdisc.py --title.
TITLES = {"SBBR": "BURNING RANGERS", "SBVON": "VIRTUAL-ON", "SBDAY": "DAYTONA USA CE", "SBPB3": "PUZZLE BOBBLE 3",
          "SBWWS": "SEGA WORLDWIDE SOCCER 98", "SBTUSK": "SHADOWS OF THE TUSK", "SBRALJ": "SEGA RALLY CHAMP. PLUS",
          "SBVFR": "VIRTUA FIGHTER REMIX", "SBDEC": "DECATHLETE", "SBPUYO": "PUYO PUYO SUN",
          "SBBOMB": "SATURN BOMBERMAN", "SBGH": "GUARDIAN HEROES", "SBMEGA": "FIGHTERS MEGAMIX",
          "SBDHL": "DIE HARD ARCADE", "SBTANK": "DEATH TANK ZWEI", "SBWH4": "WINTER HEAT", "SBKER4": "KERIOTOSSE",
          "SBWC2": "WARCRAFT II", "SBRSG": "RADIANT SILVERGUN", "SBGAREG": "BATTLE GAREGGA",
          "SBGFORCE": "GUARDIAN FORCE", "SBDDP": "DODONPACHI", "SBFV": "FIGHTING VIPERS", "SBVF2": "VIRTUA FIGHTER 2",
          "SBFPS": "FIRE PRO WRESTLING S", "SBTDD3": "THREE DIRTY DWARVES",
          "SBOASIS": "THE LEGEND OF OASIS", "SBCHO": "CHO ANIKI", "SBCOTTON": "COTTON BOOMERANG",
          "SBSFA": "STREET FIGHTER ALPHA", "SBBLAST": "BLAST CHAMBER", "SBASTAL": "ASTAL",
          "SBDUKE": "DUKE NUKEM 3D", "SBSONR": "SONIC R", "SBNIGHT": "NIGHTS INTO DREAMS", "SBMANX": "MANX TT SUPERBIKE",
          "SBSTREET": "STREET RACER EXTRA", "SBVRACE": "VIRTUA RACING",
          "SBPUZZ": "SUPER PUZZLE FIGHTER II", "SBPARO": "SEXY PARODIUS", "SBSALA": "SALAMANDER DELUXE PACK", "SBBATS": "BATSUGUN",
          "SBELEV": "ELEVATOR ACTION RETURNS", "SBXVSF": "X-MEN VS STREET FIGHTER"}


CARD_DIR = "AetherOnlineGames"     # the card's folder of online discs; satlaunch.c scans it first


def disc_name(disc):
    """The folder and file name a player copies: DISPLAY_NAMES' title for a release disc, else the code."""
    return DISPLAY_NAMES.get(disc, disc)


def disc_dir(online, disc):
    """disc's folder under online: its display name, or its code when only an older build's folder is there."""
    new, old = Path(online) / disc_name(disc), Path(online) / disc
    return old if not new.is_dir() and old.is_dir() else new


def disc_cue(online, disc):
    d = disc_dir(online, disc)
    return d / (d.name + ".cue")


def rename_disc(cue, stem):
    """Renames cue and every file it names to stem.cue and "stem (Track NN).bin", rewriting its FILE lines."""
    cue = Path(cue)
    files = cue_sheet(cue)[1]
    if any(Path(f["name"]).name != f["name"] for f in files):       # the rename below would take the file away from where it lies
        raise SystemExit("%s names a file in another folder" % cue)
    width = 2 if len(files) >= 10 else 1
    names = iter(["%s (Track %0*d).bin" % (stem, width, f["tracks"][0]["no"]) for f in files])
    lines = []
    for line in cue.read_text().splitlines():
        m = re.match(r'(\s*FILE\s+)(?:"[^"]+"|\S+)(.*)$', line)
        lines.append(m.group(1) + '"%s"' % next(names) + m.group(2) if m else line)
    for f, line in zip(files, (x for x in lines if re.match(r"\s*FILE", x))):
        os.rename(str(cue.parent / f["name"]), str(cue.parent / line.split('"')[1]))
    out = cue.with_name(stem + ".cue")
    with open(str(out), "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    if out != cue:
        cue.unlink()
    return out


# Release discs left out of `all`, games.json and the feed until the reason is gone.
UNBUILT = {d: "no image that Redump lists is here yet" for d in ("SBDAY", "SBPB3", "SBVFR", "SBPUYO", "SBWWS", "SBTUSK")}

# Discs whose id in MATCH_IDS is their first with our own networking: no older id to keep.
FIRST_IDS = ("SBPB3", "SBVFR", "SBPUYO", "SBWWS", "SBTUSK")

# Retired ports whose match id the helper still lists (ROOM_GAME_IDS) until its next release. The Card Manager reads them too:
# a disc with one is offered the update. "relay": the disc before our own networking; the helper must not take it for this game.
RETIRED_IDS = {"SBBATS first": "402C9A54", "SBBR v0.1": "F1B4D0BA", "SBBR v0.3": "9CD26307", "SBBOMB v0.16": "20EB4DDD",
               "SBGH v0.11": "E7558C56", "SBMEGA v0.10": "99C1ECA1", "SBDHL v0.11": "FE60B651",
               "SBTANK v0.11": "F3088D4F", "SBWH4 v0.11": "5AD43FB7", "SBKER4 v0.10": "C1D6678E",
               "SBWC2 v0.6": "0B92CDD7", "SBGAREG v0.8": "3E7A892F", "SBGFORCE v0.8": "0630E1E1",
               "SBDDP v0.8": "A278D664", "SBFV v0.9": "0C542E8C", "SBVF2 v0.8": "6D6A0788",
               "SBRSG v0.10": "D9B290D9", "SBFPS v0.8": "427EBFAF", "SBTDD3 v0.8": "9CC23CB8",
               "SBOASIS v0.9": "E4225CD8", "SBCHO v0.7": "11659EE9", "SBCOTTON v0.7": "1CD04323",
               "SBSFA v0.7": "E074E35A", "SBBLAST v0.1": "3444CE4A", "SBBR v0.4": "D3F6BC28", "SBBR v0.5": "91E8401E",
               "SBBR v0.5 own boot": "2269DA27",
               "SBKER4 v0.11": "CBA4B7E8", "SBTDD3 v0.9": "A9F6DEF5",
               "SBBOMB v0.17": "5BF4342C", "SBWC2 v0.7": "8548D934",
               "SBWH4 active player test": "06AAC79E",
               "SBBOMB first test build": "891AC2A5", "SBSFA first test build": "651F877C",
               "SBOASIS first test build": "53E27A7C", "SBFPS first test build": "515AC1B2",
               "SBBLAST first test build": "36C0EFDC",
               "SBRSG first test build": "22AE9B9A",
               "SBBLAST v0.2": "C77094DA", "SBBOMB v0.20": "3C247F6C", "SBBR v0.8": "FAEFA57E",
               "SBCHO v0.8": "B859CF10", "SBCOTTON v0.8": "69DDBB6B", "SBDDP v0.9": "C3526ED5",
               "SBDHL v0.12": "A18DD9A0", "SBFPS v0.9": "80D7C191", "SBFV v0.10": "F9E61558",
               "SBGAREG v0.11": "68829BD4", "SBGFORCE v0.9": "58FBEE40", "SBGH v0.12": "DADF336C",
               "SBKER4 v0.12": "E788512B", "SBMEGA v0.11": "7F0954BB", "SBOASIS v0.10": "6CF78591",
               "SBRSG v0.13": "2F485194", "SBSFA v0.8": "771969F1", "SBTANK v0.12": "0D4305F8",
               "SBTDD3 v0.11": "F90BDF8B", "SBVF2 v0.9": "5ADBBDFC", "SBWC2 v0.10": "09B28CF7",
               "SBWH4 v0.12": "7CF192AF",
               "SBDEC relay": "1A0BE2FF", "SBRALJ relay": "F78CFE65", "SBDAY relay": "3E91E365",
               "SBVON relay": "EFE3800B", "SBPB3 relay": "F32C55BD", "SBVFR relay": "267FF9B3",
               "SBPUYO relay": "871472C4", "SBWWS relay": "A456ABB8", "SBTUSK relay": "708F32FA",
               "SBBOMB v0.21": "3BA70E21", "SBDDP v0.10": "59DAEF15", "SBFV v0.11": "3A4F6FA5",
               "SBGH v0.13": "C3E6AFEA", "SBMEGA v0.12": "39CE2DDA", "SBVF2 v0.10": "D919D43A",
               "SBBR v0.9": "12799C81", "SBDAY v0.9": "116389BA", "SBRALJ v0.9": "F9CEEDE8", "SBTDD3 v0.12": "743F4586",
               "SBRALJ test build": "19DA08F9", "SBWWS test build": "835BB211",
               "SBDEC v0.9": "8008874B", "SBRALJ second test build": "9EE6F8F9", "SBVON test build": "AE90C495",
               "SBASTAL test build": "3B09E3F1", "SBDUKE test build": "3155C7D5", "SBSONR test build": "97D81060",
               "SBNIGHT test build": "1A85B79A", "SBMANX test build": "2396A42F", "SBSTREET test build": "ACC84B4C",
               "SBRALJ for four": "6001E306", "SBBR both modems, test build": "EF512B0B",
               "SBBOMB v0.23": "36E71D08", "SBGH v0.15": "3FCA5FFB", "SBMEGA v0.14": "FD74A9D3",
               "SBDHL v0.14": "342BC13B", "SBTANK v0.14": "038016A5", "SBWH4 v0.14": "C8377E6E",
               "SBKER4 v0.14": "D02A72D3", "SBWC2 v0.12": "AA8B266E", "SBGAREG v0.13": "FB60C5EE",
               "SBGFORCE v0.11": "3B4B7757", "SBDDP v0.12": "FB760DF2", "SBFV v0.13": "56E4E852",
               "SBVF2 v0.12": "991AD689", "SBRSG v0.15": "300E33BE", "SBFPS v0.11": "E80DA35D",
               "SBTDD3 v0.13": "9E1A2E02", "SBOASIS v0.12": "0CF41175", "SBCHO v0.10": "495F9E49",
               "SBCOTTON v0.10": "89005BE5", "SBSFA v0.10": "B6B75AE1", "SBBLAST v0.4": "51C94A11",
               "SBBR v0.10": "C0392131", "SBDEC v0.10": "057E7EEF", "SBRALJ v0.11": "4B57DD4E",
               "SBVON v0.12": "E6B04577", "SBASTAL modem only": "E793BA00", "SBDUKE modem only": "AF9B9A41",
               "SBSONR modem only": "824C4DCA", "SBNIGHT modem only": "F64DBC6E", "SBMANX modem only": "8F7C4442",
               "SBSTREET modem only": "C38E1058", "SBVRACE modem only": "54511DA7", "SBPUZZ modem only": "4E1F8A33",
               "SBPARO modem only": "75161DBC", "SBSALA modem only": "97EB05B8", "SBBATS modem only": "05BBECC6",
               "SBELEV modem only": "D1FF0866"}

# A disc's next wire, pinned before games.json and the feed carry it: mkonline builds the disc with this id. At its
# release (mkmanifest, mkaether) MATCH_IDS takes it and the id it replaces stays listed in the helper as a retired one,
# so copies made before keep playing each other. A CRC over the code, the hook's files and the room program they go with.
NEXT_IDS = {"SBXVSF": "B6ABF2EA", "SBRALJ": "77759515", "SBGAREG": "DF74226B", "SBBR": "F174B014"}

# --adapter: the disc for both modems. In the feed: those that are in MATCH_IDS too.
HOOK_FILES = ("bomberman", "keriotosse", "three-dirty-dwarves", "warcraft-ii")    # their patch step puts HOOK.BIN on the disc
ADAPTER_IDS = {"SBBOMB": "A3215DBE", "SBCOTTON": "1D3B04CE", "SBDDP": "A22C6474", "SBFPS": "14478C47", "SBGAREG": "300C1E27",
               "SBDEC": "14071EF0", "SBFV": "B2F55A26", "SBGFORCE": "0DD9E9EB", "SBRSG": "BA602E22", "SBCHO": "C3C07C4B",
               "SBDHL": "72081C65", "SBMANX": "07EB393A", "SBNIGHT": "A4A436D2", "SBSFA": "F82EA952", "SBSTREET": "87D0D60E",
               "SBVRACE": "CCEC903A", "SBPUZZ": "3A56EEB9", "SBPARO": "7A155013", "SBSALA": "4DBC011E", "SBBATS": "6A53A0C3",
               "SBELEV": "5DC721CE", "SBBLAST": "D3886429", "SBMEGA": "35D0E4A3", "SBRALJ": "D00E85D1", "SBVF2": "C2596FFE",
               "SBVON": "FA6315FF", "SBWH4": "7D2AEB53", "SBTANK": "1EC6F407", "SBDUKE": "44E8334D", "SBASTAL": "EFFEF4D1",
               "SBBR": "A20FF819", "SBGH": "A154E673", "SBKER4": "AA3A761B", "SBOASIS": "F38A5D3D", "SBSONR": "5C4D407D",
               "SBTDD3": "69E5D321", "SBWC2": "BD880F64", "SBDAY": "1B967B86", "SBPUYO": "0921374F", "SBPB3": "9E8F6AD0",
               "SBTUSK": "0D846B42", "SBVFR": "33922FB6", "SBWWS": "2F70EA07", "SBXVSF": "B6ABF2EA"}


def pinned_id(name):
    """The match id mkonline builds a lockstep disc with: its next wire's, else its published one."""
    if ADAPTER:
        return ADAPTER_IDS.get(name)
    return NEXT_IDS.get(name) or MODEM_IDS.get(name) or MATCH_IDS.get(name)


def utility_discs(out):
    """The lobby and link test discs (build.sh's build/SBLOBBY and build/SBLINK, or the kit's bin/) copied into
    out/AetherOnlineGames/ under their display names; returns the codes copied."""
    done = []
    for code in UTILITY:
        src = (HERE / "bin" if KIT else ONLINE / "sb" / "build") / code
        if not (src / (code + ".cue")).is_file():
            continue
        dest = Path(out) / CARD_DIR / disc_name(code)
        if dest.exists():
            raise SystemExit("%s already exists; remove it or pick another OUTDIR" % dest)
        with tempfile.TemporaryDirectory(dir=str(out)) as tmp:
            shutil.copytree(str(src), str(Path(tmp) / "d"))
            rename_disc(Path(tmp) / "d" / (code + ".cue"), dest.name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(Path(tmp) / "d"), str(dest))
        done.append(code)
    return done


UTILITY = ("SBLOBBY", "SBLINK")     # build.sh's discs with no game


RETAIL_BOOT = ("bomberman/mkbomb.py",)     # a retail disc that ships its own library (Hudson's): its files kept, unread


def zero_unread(patch):
    """mkdisc.py --zero-unread for a disc whose patch step lays out the boot slots (every lockstep disc but one whose
    retail release ships its own library and launcher)."""
    return bool(patch) and patch[0] not in RETAIL_BOOT


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def first_file(cue):
    for line in Path(cue).read_text(errors="replace").splitlines():
        s = line.strip()
        if s.upper().startswith("FILE") and '"' in s:
            return Path(cue).parent / s.split('"')[1]
    raise SystemExit("%s: no FILE line" % cue)


def run(script, *args):
    r = subprocess.run([sys.executable, "-I", str(HERE / script)] + [str(a) for a in args],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if r.returncode:
        raise SystemExit("%s failed:\n%s" % (script, r.stdout))
    return r.stdout


def need(path, how):
    if not Path(path).is_file():
        raise SystemExit("missing %s: %s" % (path, how))
    return md5(path)


def known_image(md5):
    """Whether md5 is the Track 01 of a dump players have: vanilla_md5.json's, taken from the Redump list. A copy somebody
    changed (another area, another file) builds just as well, but every player's own image would then be refused."""
    return md5 in json.loads((HERE / "vanilla_md5.json").read_text(encoding="utf-8"))["vanilla"]


def make(name, cue, out, force=False):
    title, want_in, patch, args, want_out = GAMES[name][1:6]
    if not known_image(want_in) and not force:
        raise SystemExit("%s: Track 01 %s is in no list of real dumps (vanilla_md5.json): find the Redump image first" % (name, want_in))
    ref = need(IMAGE, "run ./build.sh") == REF_IMAGES["switchboard"] and not boot_args(name)
    if boot_args(name):
        need(LOADER, "run ./build.sh")
    if patch:
        script, short, _ = patch
        h = hook(script.split("/")[0], short)
        ref &= need(h, "run %spatches/%s/build.sh" % ("PROBE=1 " if PROBE else "", script.split("/")[0])) == \
            REF_IMAGES.get(short)
    got = track01_md5(cue)
    if got != want_in:
        msg = "%s: Track 01 md5 %s, not %s (%s)" % (cue, got, want_in, title)
        if not force:
            raise SystemExit(msg + "; --force to try anyway")
        print("warning: " + msg)
    dest = Path(out) / CARD_DIR / disc_name(name)
    if dest.exists():
        raise SystemExit("%s already exists; remove it or pick another OUTDIR" % dest)
    with tempfile.TemporaryDirectory(dir=str(out)) as tmp:
        src = Path(cue)
        if needs_split(src):        # one .bin for the whole disc: the patch step and mkdisc.py take Redump's layout
            src = split_cue(src, Path(tmp) / "s")
        if patch:
            run(ONLINE / "patches" / script, src, Path(tmp) / "p", "--hook", h, "--name", name, *patch_args(name),
                *(["--adapter"] if ADAPTER and script.split("/")[0] in HOOK_FILES else []))
            src = Path(tmp) / "p" / (name + ".cue")
        pin = ["--game-id", pinned_id(name)] if pinned_id(name) and not PROBE else []
        zero = ["--zero-unread"] if zero_unread(patch) else []     # laid out with library files the retail disc lacks
        title = ["--title", TITLES[name]] if name in TITLES else []
        run("mkdisc.py", src, Path(tmp) / "d", "--image", IMAGE, *args, *pin, *zero, *title, *boot_args(name),
            *(["--adapter", h] if ADAPTER else []))
        rename_disc(next((Path(tmp) / "d").glob("* SWITCHBOARD.cue")), dest.name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(Path(tmp) / "d"), str(dest))
    cue = dest / (dest.name + ".cue")
    (dest / "out.desc").write_bytes(desc(cue))
    got = md5(first_file(cue))
    if boot_args(name):
        ok = "no reference: built with our boot chain"
    elif not ref:
        ok = "no reference: this switchboard or hook is not the 2026-11-27 kit's build"
    elif got == want_out:
        ok = "matches this kit's reference build"
    else:
        ok = "DIFFERS from this kit's reference %s" % want_out
    print("%-8s %s  Track 01 %s (%s)" % (name, dest, got, ok))
    return got == want_out or not ref


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game", help="SBBOMB, SBGH, ..., 'all' or 'list'")
    ap.add_argument("source", nargs="?", help="the game's .cue, or for 'all' a folder searched for .cue files")
    ap.add_argument("outdir", nargs="?")
    ap.add_argument("--force", action="store_true", help="build even if Track 01 is not the tested image")
    ap.add_argument("--probe", action="store_true", help="the lag probe hooks (PROBE=1 patches/*/build.sh): a bench "
                    "disc for sbhelper.py --lag-probe, not for games.json")
    ap.add_argument("--adapter", action="store_true", help="for both modems, the WiFi adapter on controller port 2 and the "
                    "NetLink: the room program built with P2LINK=1, the hook as it is, the link from p2mod/build.sh")
    a = ap.parse_args()
    global PROBE, ADAPTER
    PROBE, ADAPTER = a.probe, a.adapter
    g = a.game.upper()
    if g == "LIST" or not a.source or not a.outdir:
        for n, v in GAMES.items():
            print("%-8s %-50s Track 01 md5 %s%s" % (n, v.source, v.md5, "" if v.retail else "  (not in a release)"))
        return
    Path(a.outdir).mkdir(parents=True, exist_ok=True)
    if g != "ALL":
        if g not in GAMES:
            raise SystemExit("unknown game %s (mkonline.py list)" % a.game)
        sys.exit(0 if make(g, a.source, a.outdir, a.force) else 1)
    by_md5 = {v.md5: n for n, v in GAMES.items() if v.retail}
    found = {}
    for cue in sorted(Path(a.source).rglob("*.cue")):
        try:
            n = by_md5.get(track01_md5(cue))
        except (OSError, SystemExit):
            continue
        if n and n not in found:
            found[n] = cue
    ok = True
    for n in (n for n, v in GAMES.items() if v.retail):
        if n in UNBUILT:
            print("%-8s not built: %s" % (n, UNBUILT[n]))
        elif n in found:
            ok &= make(n, found[n], a.outdir)
        else:
            print("%-8s not found (needs %s)" % (n, GAMES[n].source))
    copied = utility_discs(a.outdir)
    for n in UTILITY:
        print("%-8s %s" % (n, Path(a.outdir) / CARD_DIR / disc_name(n) if n in copied else "not found (run ./build.sh)"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
