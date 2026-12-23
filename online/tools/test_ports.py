#!/usr/bin/env python3
"""ports.py: the game descriptions agree with every hand-kept list, script and hook on this tree; a copy of the tree with
any one fact changed on either side fails, and says which game and field; bad descriptions are refused.
  /usr/bin/python3 -m unittest -v test_ports"""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FILES = ("online/tools/*.py", "online/tools/*.json", "online/helper/*.py", "online/games.json", "online/aether/games.json",
         "online/patches/relay.json", "online/patches/*/*.*", "online/sb/linktest/labsd.c", "tools/omsat/online_idx.py",
         "manager/VibeMenuCardManager.Core/Card/OnlineIndex.cs", "manager/VibeMenuCardManager.Core/Online/OnlineLite.cs",
         "manager/VibeMenuCardManager.Core/Online/OnlineRetired.cs")
P, FV, RELAY = "online/patches/", "online/patches/fighting-vipers/", "online/patches/relay.json"
KER, BR, GF = P + "keriotosse/", P + "burning-rangers/", P + "guardian-force/"
MKO, MKA, SB = "online/tools/mkonline.py", "online/tools/mkaether.py", "online/helper/sbhelper.py"
CM = "manager/VibeMenuCardManager.Core/"

# (file, text in it, what it becomes, [what the message has to name]): one fact, on one side
DESCRIPTION = [
    (FV + "port.json", '"disc": "SBFV"', '"disc": "SBFVX"', ["SBFV", "SBFVX"]),
    (FV + "port.json", "Fighting Vipers (Aether)", "Fighting Viper (Aether)", ["DISPLAY_NAMES", "SBFV", "display_name"]),
    (FV + "port.json", '"FIGHTING VIPERS"', '"FIGHTING VIPER"', ["SBFV", "title", "ROOM_GAMES"]),
    (FV + "port.json", '"seats": 2', '"seats": 3', ["SBFV", "seats", "fighting-vipers's hook"]),
    (FV + "port.json", '"min_players": 2', '"min_players": 1', ["SBFV", "min_players"]),
    (FV + "port.json", '"players_per_console": 1', '"players_per_console": 2', ["SBFV", "players_per_saturn"]),
    (FV + "port.json", '"pad_bytes": 2', '"pad_bytes": 4', ["SBFV", "pad"]),
    (FV + "port.json", "F9E61558", "F9E61559", ["MATCH_IDS", "ROOM_GAME_IDS", "F9E61559 (SBFV)", "match_id"]),
    (FV + "port.json", "0C542E8C", "0C542E8D", ["RETIRED_IDS", "SBFV v0.9", "OnlineRetired.cs"]),
    (FV + "port.json", '"v0.9"', '"v0.8"', ["RETIRED_IDS", "SBFV v0.8"]),
    (FV + "port.json", "(6S), Redump", "(7S), Redump", ["SBFV source", "source.release", "source.image"]),
    (FV + "port.json", "MK-81041", "MK-81042", ["SBFV source.product"]),
    (FV + "port.json", '"region": "U"', '"region": "J"', ["SBFV source.region"]),
    (FV + "port.json", "34aa336b", "34aa336c", ["SBFV md5", "source.track01_md5", "source.tracks.0.md5"]),
    (FV + "port.json", "0b8afda8", "0b8afda9", ["SBFV source.tracks.1.md5"]),
    (FV + "port.json", "26243616", "26243617", ["SBFV source.tracks.1.size"]),
    (FV + "port.json", '"AAFV.BIN"', '"AAFW.BIN"', ["SBFV: program.file"]),
    (FV + "port.json", '"address": "06004000"', '"address": "06004004"', ["SBFV: program.address", "6004004"]),
    (FV + "port.json", "748be22a", "748be22b", ["SBFV: program.md5"]),
    (FV + "port.json", '"where": "disc"', '"where": "ram"', ["SBFV: program.where"]),
    (KER + "port.json", '"where": "ram"', '"where": "disc"', ["SBKER4: program.where"]),
    (FV + "port.json", "FVIP.BIN", "FVIQ.BIN", ["SBFV: ip.file"]),
    (FV + "port.json", '"E28"', '"E2C"', ["SBFV: ip.jump"]),
    (FV + "port.json", "06002E40", "06002E44", ["SBFV: hook.home", "mkfv.py", "fighting-vipers's hook"]),
    (FV + "port.json", "06003FF8", "06003FF4", ["SBFV: hook.limit"]),
    (KER + "port.json", ', "own_file": true', "", ["SBKER4: hook.own_file"]),
    (FV + "port.json", '"mailbox": "06003FFC"', '"mailbox": "06003FF8"', ["SBFV args.5", "SBFV: mailbox"]),
    (FV + "port.json", "FVIPER_ON", "FVIPER_OF", ["SBFV args.7", "SBFV: save.name"]),
    (FV + "port.json", "002FC000", "002FC004", ["SBFV args.7", "SBFV: save.address"]),
    (FV + "port.json", '"C10"', '"C14"', ["SBFV args.7", "SBFV: save.size"]),
    (FV + "port.json", '"kit_hook": "fv"', '"kit_hook": "fw"', ["SBFV patch.1"]),
    (P + "bomberman/port.json", "/NETLINK/", "/NETLINQ/", ["oldnet EXTRA", "SBBOMB"]),
    (BR + "port.json", '"aether_ready": true,', "", ["AETHER_READY", "SBBR"]),
    (BR + "port.json", ',\n  "lite": true', "", ["AETHER_LITE", "SBBR"]),
    (BR + "port.json", ', "pad_bytes": 2', "", ["ROOM_GAMES", "ROOM_ID_PAD", "(SBBR)"]),
    (KER + "port.json", "2026-12-14", "2026-12-15", ["PLAYED", "SBKER4"]),
    (KER + "port.json", ',\n  "id_only": true', "", ["ROOM_ID_ONLY", "SBKER4"]),
    (FV + "port.json", ',\n  "start_at_title": true', "", ["TITLE_START", "SBFV"]),
    (P + "winter-heat/port.json", '"fixed_delay": 7', '"fixed_delay": 8', ["GAME_FIXED_DELAY", "SBWH4"]),
    (P + "winter-heat/port.json", '"lab_step": 6', '"lab_step": 5', ["lab_matrix GAMES", "SBWH4"]),
    (RELAY, '"dial": "#160#"', '"dial": "#170#"', ["SBVON args.1"]),
    (RELAY, '"wait": "#060#"', '"wait": "#070#"', ["SBVON args.3"]),
    (RELAY, "4C4E4B54", "4C4E4B55", ["LT_MATCH", "SBLINK match_id"]),
    (RELAY, "Switchboard Lobby (Aether)", "Lobby (Aether)", ["SBLOBBY"]),
    (RELAY, "402C9A54", "402C9A55", ["ROOM_GAME_IDS", "SBBATS"]),
]
LISTS = [
    (MKO, '"34aa336b0a11b0b29c54ef4e9573c814"', '"34aa336b0a11b0b29c54ef4e9573c815"', ["mkonline GAMES", "SBFV md5"]),
    (MKO, "FVIPER_ON:002FC000:C10", "FVIPER_ON:002FC000:C20", ["mkonline GAMES", "SBFV args.7"]),
    (MKO, '"SBFV": "F9E61558"', '"SBFV": "F9E61559"', ["mkonline MATCH_IDS", "SBFV"]),
    (MKO, '"SBFV": "FIGHTING VIPERS"', '"SBFV": "FIGHTING VIPER"', ["mkonline TITLES", "SBFV"]),
    (MKO, '"SBFV v0.9": "0C542E8C", ', "", ["mkonline RETIRED_IDS", "SBFV v0.9"]),
    (MKO, 'RETAIL_BOOT = ("bomberman/mkbomb.py",)', "RETAIL_BOOT = ()", ["mkonline RETAIL_BOOT", "bomberman"]),
    (MKO, '("SBLOBBY", "SBLINK")', '("SBLOBBY",)', ["mkonline UTILITY", "SBLINK"]),
    (MKA, '"SBFV": "Fighting Vipers (Aether)"', '"SBFV": "Fighting Viper (Aether)"', ["mkaether DISPLAY_NAMES", "SBFV"]),
    (MKA, '"SBBOMB", "SBDHL", "SBWH4"', '"SBFV", "SBBOMB", "SBDHL", "SBWH4"', ["mkaether AETHER_READY", "SBFV"]),
    (MKA, 'frozenset({"SBBOMB", "SBBLAST", "SBBR"})', 'frozenset({"SBBOMB", "SBBR"})', ["AETHER_LITE", "SBBLAST"]),
    (MKA, '"SBMEGA": "2026-12-12"', '"SBMEGA": "2026-12-13"', ["mkaether PLAYED", "SBMEGA"]),
    ("online/tools/mkmanifest.py", "MIN_PLAYERS = 2", "MIN_PLAYERS = 1", ["mkmanifest", "SBFV min_players"]),
    ("online/tools/oldnet.py", '"SBPUYO": RELAY,', "", ["oldnet EXCEPTIONS", "SBPUYO"]),
    ("online/tools/oldnet.py", '("/0", "/NETLINK/")', '("/0",)', ["oldnet EXTRA", "SBBOMB"]),
    ("online/games.json", "F9E61558", "F9E61559", ["games.json", "SBFV match_id"]),
    ("online/games.json", '"disc_title": "KERIOTOSSE"', '"disc_title": "KERIOTOSSE 4P"', ["games.json", "SBKER4 disc_title"]),
    ("online/aether/games.json", "MK-81041", "MK-81040", ["aether/games.json", "SBFV source.product"]),
    (SB, '("FIGHTING VIPERS", 2,', '("FIGHTING VIPERS", 4,', ["sbhelper ROOM_GAMES", "FIGHTING VIPERS (SBFV) seats"]),
    (SB, 'K_LOCKSTEP, LS_TRANSPORT, 6)', 'K_LOCKSTEP, 2, 6)', ["ROOM_GAMES", "(SBWC2) pad"]),
    (SB, '0xF9E61558: "FIGHTING VIPERS"', '0xF9E61559: "FIGHTING VIPERS"', ["ROOM_GAME_IDS", "F9E61558 (SBFV)"]),
    (SB, "0xFAEFA57E: 4}", "0xFAEFA57E: 2}", ["ROOM_ID_PAD", "FAEFA57E (SBBR)"]),
    (SB, 'ROOM_ID_ONLY = ("DIE HARD ARCADE", ', "ROOM_ID_ONLY = (", ["ROOM_ID_ONLY", "SBDHL"]),
    (SB, '"FIGHTING VIPERS", "VIRTUA FIGHTER 2", "STREET', '"VIRTUA FIGHTER 2", "STREET', ["TITLE_START", "SBFV"]),
    (SB, '{"WINTER HEAT": 7}', '{"WINTER HEAT": 6}', ["GAME_FIXED_DELAY", "SBWH4"]),
    (SB, "LT_MATCH = 0x4C4E4B54", "LT_MATCH = 0x4C4E4B55", ["LT_MATCH", "SBLINK"]),
    ("online/helper/lab_matrix.py", 'GAMES = {6: "SBWH4"', 'GAMES = {6: "SBGH"', ["lab_matrix GAMES", "SBWH4"]),
    ("online/helper/lab_matrix.py", 'RECORDINGS = {6: "SBWH4"', 'RECORDINGS = {6: "SBGH"', ["RECORDINGS", "SBWH4"]),
    ("online/helper/lab_gate.py", '("SBLINK", "SBWH4", "SBBOMB")', '("SBLINK", "SBBOMB")', ["lab_gate", "SBWH4"]),
    ("online/sb/linktest/labsd.c", '{ "SBLINK", "SBWH4", "SBBOMB" }', '{ "SBLINK", "SBWH4" }', ["labsd.c", "SBBOMB"]),
    (CM + "Online/OnlineRetired.cs", '["SBFV"] = [0x0C542E8C]', '["SBFV"] = [0x0C542E8D]', ["OnlineRetired.cs", "SBFV"]),
    (CM + "Online/OnlineLite.cs", 'FallbackDiscs = ["SBBOMB"]', 'FallbackDiscs = ["SBFV"]', ["OnlineLite.cs", "SBFV lite"]),
    (CM + "Card/OnlineIndex.cs", '("DEATH TANK", 7,', '("DEATH TANK", 6,', ["OnlineIndex.cs", "SBTANK", "seats"]),
    ("tools/omsat/online_idx.py", '"DEATH TANK": (7,', '"DEATH TANK": (6,', ["online_idx.py", "SBTANK", "seats"]),
]
SOURCES = [
    (FV + "mkfv.py", 'TITLE = "FIGHTING VIPERS"', 'TITLE = "FIGHTING VIPER"', ["SBFV: title", "mkfv.py"]),
    (FV + "mkfv.py", "748be22a", "748be22b", ["SBFV: program.md5"]),
    (FV + "mkfv.py", 'GAME_MD5 = "', 'MAIN_MD5 = "', ["SBFV: program.md5", "no longer states it"]),
    (FV + "mkfv.py", "IP_JUMP_LIT = 0xE28", "IP_JUMP_LIT = 0xE2C", ["SBFV: ip.jump"]),
    (FV + "mkfv.py", "GAME_BASE = 0x06004000", "GAME_BASE = 0x06004004", ["SBFV: program.address"]),
    (FV + "mkfv.py", "MAILBOX = 0x06003FF8", "MAILBOX = 0x06003FFC", ["SBFV: mailbox"]),
    (FV + "mkfv.py", "0x002FC000, 0xC10 ", "0x002FC000, 0xC20 ", ["SBFV: save.size", "mkfv.py"]),
    (FV + "mkfv.py", 'b"FVIPER_ON", b', 'b"FVIPER_OF", b', ["SBFV: save.name"]),
    (GF + "mkgf.py", "T1_MD5 = \"bcfc", "T1_MD5 = \"bcfd", ["SBGFORCE: retail.tracks[0]"]),
    (GF + "mkgf.py", '"KERNEL.BIN", "8624', '"KERNAL.BIN", "8624', ["SBGFORCE: program.file"]),
    (KER + "mkker4.py", 'HOOK_NAME = "HOOK.BIN"', 'HOOK_NAME = "HOOKS.BIN"', ["SBKER4: hook.own_file"]),
    (FV + "hook.c", "#define PLAYERS 2", "#define PLAYERS 4", ["SBFV: seats", "hook"]),
    (FV + "hook.c", "#define LS_PADW  2", "#define LS_PADW  4", ["SBFV: pad_bytes"]),
    (FV + "hook.c", "(volatile unsigned long *)0x06003FF8", "(volatile unsigned long *)0x06003FF0", ["SBFV: mailbox"]),
    (FV + "hook.c", "(struct ls_save *)0x002FC000", "(struct ls_save *)0x002FD000", ["SBFV: save.address"]),
    (FV + "hook.c", "LS_SAVE_MAX  0xC10", "LS_SAVE_MAX  0xC00", ["SBFV: save.size"]),
    (FV + "hook.ld", ". = 0x06002E40;", ". = 0x06002E80;", ["SBFV: hook.home"]),
    (FV + "hook.ld", "_hook_max = 0x06003FF8", "_hook_max = 0x06003FF0", ["SBFV: hook.limit"]),
    (P + "bomberman/hook.ld", "HOME_END = 0x06006000", "HOME_END = 0x06005000", ["SBBOMB: hook.limit", "SBBOMB: mailbox"]),
    (P + "three-dirty-dwarves/tdd_sites.h", "tdd_boot_sites 0BOOT.DAT", "tdd_boot_sites 1BOOT.DAT", ["SBTDD3: program.where"]),
]
BAD = [
    ('"seats": 2', '"seat": 2', ["fighting-vipers/port.json: seat: unknown field", "port.json: seats: missing"]),
    ('"seats": 2', '"seats": "2"', ["port.json: seats: '2' is not a valid count"]),
    ('"seats": 2', '"seats": 2, "seats": 3', ["port.json: seats is there twice"]),
    ('"pad_bytes": 2', '"pad_bytes": 3', ["port.json: pad_bytes: 3"]),
    ('"FIGHTING VIPERS"', '"FIGHTING VIPERS THE SECOND"', ["port.json: title"]),
    ('"F9E61558"', '"f9e61558"', ["port.json: match_id"]),
    ('"F9E61558"', '"58FBEE40"', ["match id 58FBEE40 is in two places"]),
    ('"region": "U",', "", ["port.json: retail.region: missing"]),
    (', 26243616]', ']', ["port.json: retail.tracks[1]: is not a list of 2"]),
    ('"where": "disc"', '"where": "both"', ["port.json: program.where"]),
    ('"home": "06002E40"', '"home": "0x06002E40"', ["port.json: hook.home"]),
    ('"home": "06002E40"', '"home": "06003FF8"', ["SBFV: hook.limit"]),
    ('"start_at_title": true', '"start_at_title": false', ["port.json: start_at_title"]),
    ('"id": "0C542E8C", ', '"id": "0C542E8C", "why": "", ', ["port.json: retired_ids[0].why: unknown field"]),
    ('"SBFV"', '"SBGH"', ["disc: 'SBGH' is in two descriptions"]),
    ('"kit_hook": "fv",', '"kit_hook": "fv"', ["fighting-vipers/port.json: "]),
]


class Tree(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="ports-"))
        for pattern in FILES:
            found = [f for f in ROOT.glob(pattern) if f.is_file()]
            assert found, pattern
            for f in found:
                to = cls.root / f.relative_to(ROOT)
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(str(f), str(to))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(str(cls.root))

    def ports(self, *args):
        r = subprocess.run([sys.executable, "-B", str(self.root / "online/tools/ports.py")] + list(args),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        return r.returncode, r.stdout

    def changed(self, file, old, new, *args):
        """ports.py's result with old's first place in file changed to new; the file is put back after."""
        f = self.root / file
        was = f.read_bytes()
        self.assertIn(old.encode(), was, "%s: this test's own text is gone" % file)
        try:
            f.write_bytes(was.replace(old.encode(), new.encode(), 1))
            return self.ports(*(args or ("check",)))
        finally:
            f.write_bytes(was)

    def each(self, rows):
        """Every row fails, naming what it should; returns all it printed."""
        said = []
        for file, old, new, names in rows:
            with self.subTest(file=file, old=old, new=new):
                code, out = self.changed(file, old, new)
                self.assertNotIn("Traceback", out)
                self.assertEqual(code, 1, out)
                for n in names:
                    self.assertIn(n, out)
                said += out.splitlines()
        return said


class Agrees(Tree):
    def test_every_description_agrees_with_every_list(self):
        code, out = self.ports("check")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"\n31 games, 0 differences\n$")

    def test_a_description_that_says_something_else_fails(self):
        self.each(DESCRIPTION)

    def test_a_list_that_says_something_else_fails(self):
        failed = {line.split(": ")[0] for line in self.each(LISTS)}
        lists = {re.split("  +", line)[0] for line in self.ports("check")[1].splitlines()[:-2]}
        self.assertEqual(lists - failed, set(), "a list in ports.py with no row in LISTS")

    def test_a_script_or_a_hook_that_says_something_else_fails(self):
        self.each(SOURCES)

    def test_a_game_twice_in_a_list_fails(self):
        row = '("FIGHTING VIPERS", 2, K_LOCKSTEP, 2, 6), '
        code, out = self.changed(SB, row, row + row.replace("2,", "4,", 1))
        self.assertEqual((code, "FIGHTING VIPERS is there twice" in out), (1, True), out)


class Refuses(Tree):
    def test_bad_descriptions(self):
        for old, new, why in BAD:
            with self.subTest(old=old, new=new):
                code, out = self.changed(FV + "port.json", old, new)
                self.assertNotIn("Traceback", out)
                self.assertEqual(code, 1, out)
                for w in why:
                    self.assertIn(w, out)

    def test_a_game_with_no_description(self):
        f = self.root / FV / "port.json"
        was = f.read_bytes()
        f.unlink()
        try:
            code, out = self.ports("check")
        finally:
            f.write_bytes(was)
        self.assertEqual((code, out), (1, "fighting-vipers/port.json: no such file\n"))


class Show(Tree):
    def test_by_code_or_folder(self):
        code, out = self.ports("show", "SBBR")
        self.assertEqual((code, out), self.ports("show", "burning-rangers"))
        self.assertEqual(code, 0)
        self.assertIn('"title": "BURNING RANGERS"', out)
        self.assertIn("sbhelper ROOM_ID_PAD\n  9CD26307 (SBBR) = 4", out)
        self.assertNotIn("SBFV", out)
        self.assertEqual(self.ports("show", "SBNONE")[0], 1)


if __name__ == "__main__":
    unittest.main()
