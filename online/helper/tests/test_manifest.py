#!/usr/bin/env python3
"""games.json against mkonline.py's GAMES and the helper's ROOM_GAMES, and mkmanifest.py on discs.
/usr/bin/python3 -m unittest -v test_manifest   (SB_ONLINE_DISCS=<built AetherOnlineGames folder> also rebuilds the
file; SB_BUILT_DISCS=<online folders, ':'-separated, any subset of the discs>: each disc's embedded match id is
games.json's)"""

import collections
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

import test_games

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))
import mkmanifest  # noqa: E402
import mkonline  # noqa: E402
from mkonline import GAMES, MATCH_IDS  # noqa: E402

sb = test_games.sb
FILE = os.path.join(REPO, "games.json")
MD5 = re.compile(r"^[0-9a-f]{32}$")


def committed():
    with open(FILE, encoding="utf-8") as f:
        return json.load(f)


# the discs with the WiFi adapter's path, in no release yet: the helper knows them before anybody has one
ADAPTER_IDS = {0xD3886429: "BLAST CHAMBER", 0xEF512B0B: "BURNING RANGERS", 0xC3C07C4B: "CHO ANIKI",
               0x1D3B04CE: "COTTON BOOMERANG", 0x1EC6F407: "DEATH TANK ZWEI", 0x72081C65: "DIE HARD ARCADE",
               0xA22C6474: "DODONPACHI", 0x35D0E4A3: "FIGHTERS MEGAMIX", 0xB2F55A26: "FIGHTING VIPERS",
               0x0DD9E9EB: "GUARDIAN FORCE", 0xA154E673: "GUARDIAN HEROES", 0xAA3A761B: "KERIOTOSSE",
               0xA3215DBE: "SATURN BOMBERMAN", 0xF82EA952: "STREET FIGHTER ALPHA", 0xF38A5D3D: "THE LEGEND OF OASIS",
               0x69E5D321: "THREE DIRTY DWARVES", 0xBD880F64: "WARCRAFT II", 0x7D2AEB53: "WINTER HEAT",
               0xD00E85D1: "SEGA RALLY CHAMP. PLUS", 0x14478C47: "FIRE PRO WRESTLING S",
               0xBA602E22: "RADIANT SILVERGUN", 0xC2596FFE: "VIRTUA FIGHTER 2", 0xEFFEF4D1: "ASTAL",
               0x1B967B86: "DAYTONA USA CE", 0x6A53A0C3: "BATSUGUN", 0x14071EF0: "DECATHLETE",
               0x300C1E27: "BATTLE GAREGGA"}


class Schema(unittest.TestCase):
    def test_shape(self):
        m = committed()
        self.assertEqual(sorted(m), ["discs", "schema", "switchboard"])
        self.assertEqual(m["schema"], mkmanifest.SCHEMA)
        self.assertRegex(m["switchboard"]["version"], r"^(\d{6}|dev)$")
        self.assertRegex(m["switchboard"]["commit"], r"^[0-9a-f]{7,40}$")
        keys = ["disc", "match_id", "name", "disc_title", "method", "seats", "min_players", "players_per_saturn",
                "source", "track01_md5"]
        for d in m["discs"]:
            fixed = ["fixed_delay"] if "fixed_delay" in d else []
            self.assertEqual(list(d), keys[:8] + fixed + keys[8:], d["disc"])
            self.assertRegex(d["track01_md5"], MD5)
            self.assertTrue(d["name"])
            if d["method"] == "none":
                continue
            self.assertIn(d["method"], ("lockstep", "relay"))
            self.assertRegex(d["match_id"], r"^[0-9A-F]{8}$")
            self.assertGreaterEqual(d["seats"], d["min_players"])
            self.assertGreaterEqual(d["min_players"], 2)
            self.assertEqual(sorted(d["source"]), ["image", "track01_md5"])
            self.assertRegex(d["source"]["track01_md5"], MD5)
        ids = [d["match_id"] for d in m["discs"] if d["match_id"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_release_game_exactly_once(self):
        got = collections.Counter(d["disc"] for d in committed()["discs"])
        self.assertEqual(got, collections.Counter(mkmanifest.RELEASE + list(mkmanifest.NO_GAME)))

    def test_only_retail_sources(self):
        for n, g in GAMES.items():
            if "classic build" in g.source:
                self.assertFalse(g.retail, n)
        for d in committed()["discs"]:
            if d["disc"] in GAMES:
                self.assertTrue(GAMES[d["disc"]].retail, d["disc"])

    def test_agrees_with_mkonline_and_the_helper(self):
        for d in committed()["discs"]:
            if d["disc"] not in GAMES:
                continue
            g = GAMES[d["disc"]]
            self.assertEqual((d["name"], d["source"]), (mkonline.disc_name(d["disc"]),
                                                        {"image": g.source, "track01_md5": g.md5}))
            game = int(d["match_id"], 16)
            seats, kind = sb.game_seats(d["disc_title"], game)[:2]
            self.assertEqual((d["seats"], d["method"]), (seats, "lockstep" if kind == sb.K_LOCKSTEP else "relay"),
                             d["disc"])
            self.assertEqual(d.get("fixed_delay"), sb.game_fixed_delay(d["disc_title"], game), d["disc"])
            self.assertEqual(d["disc_title"], mkonline.TITLES[d["disc"]], d["disc"])

    def test_mkonline_pins_every_lockstep_disc_to_its_published_id(self):
        ids = {d["disc"]: d["match_id"] for d in committed()["discs"] if d["method"] == "lockstep"}
        ids.update((d, MATCH_IDS[d]) for d in mkonline.UNBUILT)     # pinned before its disc is built
        self.assertEqual(MATCH_IDS, ids)

    def test_the_published_id_is_what_mkonline_builds_and_the_retired_one_keeps_its_wire(self):
        self.assertEqual(mkonline.pinned_id("SBBR"), "12799C81")             # Burning Rangers, the one after v0.6
        for d, i in mkonline.NEXT_IDS.items():                               # the helper plays each as the one before
            if d in MATCH_IDS:                                               # not a game in no release yet
                self.assertEqual(sb.game_seats(mkonline.TITLES[d], int(i, 16)),
                                 sb.game_seats(mkonline.TITLES[d], int(MATCH_IDS[d], 16)), d)
            self.assertEqual(sb.ROOM_GAME_IDS[int(i, 16)], mkonline.TITLES[d], d)
        self.assertEqual(sb.game_seats(mkonline.TITLES["SBBR"], int(MATCH_IDS["SBBR"], 16))[2], 4)
        old = int(mkonline.RETIRED_IDS["SBBR v0.1"], 16)                      # copies made before still play each other
        self.assertEqual(sb.game_seats(mkonline.TITLES["SBBR"], old)[2], 2)
        v03 = int(mkonline.RETIRED_IDS["SBBR v0.3"], 16)                     # the analog disc before: still 4 bytes
        self.assertEqual(sb.game_seats(mkonline.TITLES["SBBR"], v03)[2], 4)
        v04 = int(mkonline.RETIRED_IDS["SBBR v0.4"], 16)                     # ... and v0.4's: 4 bytes too
        self.assertEqual(sb.game_seats(mkonline.TITLES["SBBR"], v04)[2], 4)
        v05 = int(mkonline.RETIRED_IDS["SBBR v0.5"], 16)                     # the old boot chain's last
        self.assertEqual(sb.game_seats(mkonline.TITLES["SBBR"], v05)[2], 4)

    def test_every_disc_made_before_our_boot_chain_still_plays(self):
        """The remake changes every lockstep disc's id: each id it replaced stays listed with its title, so copies made
        before still meet each other (never a new disc), and no new id is an old one."""
        for d, new in MATCH_IDS.items():
            olds = [int(i, 16) for k, i in mkonline.RETIRED_IDS.items() if k.split()[0] == d and "relay" not in k]
            self.assertTrue(olds or d in mkonline.FIRST_IDS, d)
            for o in olds:
                self.assertEqual(sb.ROOM_GAME_IDS[o], mkonline.TITLES[d], d)
            self.assertNotIn(new, mkonline.RETIRED_IDS.values(), d)
        for k, i in mkonline.RETIRED_IDS.items():       # its own networking has no lockstep to seat it in
            self.assertEqual(int(i, 16) in sb.ROOM_GAME_IDS, "relay" not in k, k)

    def test_the_adapter_discs_play_as_the_released_ones(self):
        """The discs with the WiFi adapter's path meet each other over a modem too: seats, kind and pad width as today's."""
        for i, title in ADAPTER_IDS.items():
            same = [g for g, x in sb.ROOM_GAME_IDS.items() if x == title and g not in ADAPTER_IDS]
            self.assertIn(sb.game_seats(title, i), [sb.game_seats(title, g) for g in same], title)
            self.assertEqual(sb.game_seats("ANOTHER TITLE", i), sb.game_seats(title, i), title)
        self.assertEqual(sb.game_seats("BURNING RANGERS", 0xEF512B0B)[2], 4)

    def test_the_helpers_lockstep_ids_are_the_manifests(self):
        ids = {int(d["match_id"], 16): d["disc_title"] for d in committed()["discs"] if d["method"] == "lockstep"}
        pinned = ({int(MATCH_IDS[d], 16) for d in mkonline.UNBUILT} | {int(i, 16) for k, i in mkonline.RETIRED_IDS.items() if "relay" not in k}
                  | {int(i, 16) for i in mkonline.NEXT_IDS.values()} | set(ADAPTER_IDS))
        self.assertEqual(sorted(sb.ROOM_GAME_IDS), sorted(set(ids) | pinned))
        for game, title in ids.items():
            self.assertEqual(sb.ROOM_GAME_IDS[game], title)     # the helper keys the game by the disc's own title


class Generator(unittest.TestCase):
    """mkmanifest.py on discs shaped like the committed ones (no retail image needed)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.m = committed()
        self.version = self.m["switchboard"]["version"]
        for d in self.m["discs"]:
            self.disc(d)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def disc(self, d, version=None, title=None, root=None, fill=b"\x11", match_id=None, name=None):
        name = name or mkonline.disc_name(d["disc"])      # the folder mkonline.py writes
        folder = os.path.join(root or self.dir, name)
        shutil.rmtree(folder, ignore_errors=True)
        if d["match_id"] is None:
            return test_games.make_lobby_disc(folder, name)
        image = b"\0" * 100 + b"\0v" + (version or self.version).encode() + b"\0" + fill * 300
        return test_games.make_disc(folder, name, match_id or int(d["match_id"], 16), title or d["disc_title"],
                                    image=image)

    def test_rebuilds_the_committed_file(self):
        got = mkmanifest.manifest(self.dir, self.m["switchboard"]["commit"])
        for a, b in zip(got["discs"], self.m["discs"]):
            b["track01_md5"] = a["track01_md5"]       # the synthetic discs' bytes are not the release's
        self.assertEqual(mkmanifest.dumps(got), mkmanifest.dumps(self.m))

    def test_a_published_disc_with_no_image_here_keeps_its_listed_entry(self):
        """--keep: a release disc whose retail image is not on this PC (published relay discs) keeps the entry the file
        lists; every disc that is here is read from its disc as always; without --keep a missing disc stops it."""
        gone = [d for d in self.m["discs"] if d["disc"] in ("SBDAY", "SBWC2")]
        for d in gone:
            shutil.rmtree(os.path.join(self.dir, mkonline.disc_name(d["disc"])))
        with self.assertRaises(SystemExit):
            mkmanifest.manifest(self.dir, "abc1234")
        got = mkmanifest.manifest(self.dir, "abc1234", keep=self.m)
        self.assertEqual([d["disc"] for d in got["discs"]], [d["disc"] for d in self.m["discs"]])
        for d in gone:
            self.assertEqual(next(e for e in got["discs"] if e["disc"] == d["disc"]), d)
        wh = next(d for d in self.m["discs"] if d["disc"] == "SBWH4")
        self.disc(wh, match_id=0x7CF192AF)
        self.assertEqual(next(e for e in mkmanifest.manifest(self.dir, "abc1234", keep=self.m)["discs"]
                              if e["disc"] == "SBWH4")["match_id"], "7CF192AF")

    def test_a_disc_with_no_game_that_is_not_here_is_refused_even_with_keep(self):
        """The lobby disc and the Diagnostics Tool come from build.sh, with no retail image to wait for: a cut that
        leaves one out would keep the row of an older build (the 0.3 beta 7 cut did, for both)."""
        for code in mkmanifest.NO_GAME:
            shutil.rmtree(os.path.join(self.dir, mkonline.disc_name(code)))
            with self.assertRaises(SystemExit) as stop:
                mkmanifest.manifest(self.dir, "abc1234", keep=self.m)
            self.assertIn(code, str(stop.exception))
            self.disc(next(d for d in self.m["discs"] if d["disc"] == code))

    def test_one_md5_per_disc(self):
        for d in mkmanifest.manifest(self.dir, "abc1234")["discs"]:
            self.assertEqual([k for k in d if k.startswith("track01_md5")], ["track01_md5"], d["disc"])

    def test_check_tells_this_release_s_discs_from_others(self):
        m = mkmanifest.manifest(self.dir, "abc1234")
        got = dict(mkmanifest.check(self.dir, m))
        self.assertEqual(len(got), len(m["discs"]))
        self.assertTrue(all(got.values()), got)
        wh = next(d for d in self.m["discs"] if d["disc"] == "SBWH4")
        self.disc(wh, fill=b"\x33")
        self.assertFalse(dict(mkmanifest.check(self.dir, m))["SBWH4"])
        self.disc(wh, match_id=int(wh["match_id"], 16) ^ 1)
        self.assertFalse(dict(mkmanifest.check(self.dir, m))["SBWH4"])

    def test_two_builds_refused(self):
        self.disc(self.m["discs"][0], version="991231")
        with self.assertRaises(SystemExit):
            mkmanifest.manifest(self.dir, "abc1234")
        self.assertEqual(mkmanifest.manifest(self.dir, "abc1234", "991231")["switchboard"]["version"], "991231")

    def test_missing_disc_refused(self):
        shutil.rmtree(os.path.join(self.dir, mkonline.disc_name("SBWH4")))
        with self.assertRaises(SystemExit):
            mkmanifest.manifest(self.dir, "abc1234")

    def test_release_discs_are_in_folders_named_for_the_game_and_an_older_codes_folder_still_reads(self):
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(mkonline.disc_name(d["disc"]) for d in self.m["discs"]))
        want = mkmanifest.manifest(self.dir, "abc1234")
        wh = next(d for d in self.m["discs"] if d["disc"] == "SBWH4")
        shutil.rmtree(os.path.join(self.dir, mkonline.disc_name("SBWH4")))
        self.disc(wh, name="SBWH4")
        self.assertEqual(mkmanifest.manifest(self.dir, "abc1234"), want)

    def test_a_disc_mkonline_does_not_make_refused(self):     # the retired classic builds among them
        for disc, gid, title in (("SBLB", 0x299ABC16, "LAST BRONX"), ("SBGG2", 0xEA46156B, "GUNGRIFFON II 2P")):
            self.disc({"disc": disc, "match_id": "%08X" % gid, "disc_title": title})
            with self.assertRaises(SystemExit):
                mkmanifest.read(self.dir, disc)

    def test_title_the_helper_does_not_lockstep_refused(self):
        wh = next(d for d in self.m["discs"] if d["disc"] == "SBWH4")
        self.disc(wh, title="SOME OTHER GAME", match_id=0x12345678)    # the helper's rooms: two relay seats
        with self.assertRaises(SystemExit):
            mkmanifest.manifest(self.dir, "abc1234")


@unittest.skipUnless(os.environ.get("SB_ONLINE_DISCS"), "SB_ONLINE_DISCS: the release's built online folder")
class Release(unittest.TestCase):
    def test_committed_file_is_what_the_discs_give(self):
        m = committed()
        got = mkmanifest.dumps(mkmanifest.manifest(os.environ["SB_ONLINE_DISCS"], m["switchboard"]["commit"]))
        with open(FILE, encoding="utf-8") as f:
            self.assertEqual(got, f.read())


@unittest.skipUnless(os.environ.get("SB_BUILT_DISCS"), "SB_BUILT_DISCS: built online folders (any discs)")
class Built(unittest.TestCase):
    def test_each_built_disc_carries_its_published_match_id(self):
        want = {d["disc"]: d["match_id"] for d in committed()["discs"]}
        seen = 0
        for root in os.environ["SB_BUILT_DISCS"].split(":"):
            for name in sorted(want):
                cue = str(mkonline.disc_cue(root, name))
                if os.path.exists(cue):
                    got = sb.read_disc(cue)
                    self.assertEqual("%08X" % got[0] if got else None, want[name], cue)
                    seen += 1
        self.assertTrue(seen, "no built discs found")


if __name__ == "__main__":
    unittest.main()
