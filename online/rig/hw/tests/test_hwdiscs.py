"""hwdiscs.py: the session's discs prepared on the PC, on a small made-up feed and made-up images."""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
import hwdiscs    # noqa: E402

try:
    TOOLS = hwdiscs.Tools(HERE.parents[3])      # this checkout's own BPS and image readers
except hwdiscs.Problem:
    TOOLS = None                                # they need Python 3.8
SECTOR = 2352
ID_AT = 400                                     # where these made-up discs keep their id, for the stand-in reader


def md5(b):
    return hashlib.md5(b).hexdigest()


def track1(product, seed):
    """A made-up data track: 6 sectors, the product code where a Saturn disc's header has it."""
    b = bytearray((seed * 7 + i * 13) & 0xFF for i in range(6 * SECTOR))
    b[16:32] = b"SEGA SEGASATURN "
    b[48:58] = product.encode("ascii").ljust(10)
    return bytes(b)


def patched(source, match_id):
    b = bytearray(source)
    b[ID_AT:ID_AT + 8] = match_id.encode("ascii")
    b[3000:3040] = bytes(range(40))
    return bytes(b)


def read_ids(path):
    """The stand-in for the disc's own id reader: (match id, a stamp is there)."""
    with open(str(path), "rb") as f:
        f.seek(ID_AT)
        return f.read(8).decode("ascii", "replace"), True


class World:
    """A feed folder, an images folder and an output folder under one made-up root."""
    GAMES = (("TESTA", "Alpha Game", "Alpha Game (USA)", "T-0001H", "0A0A0A0A", 2),
             ("TESTB", "Beta Game", "Beta Game (Japan)", "T-0002G", "0B0B0B0B", 2),
             ("TESTC", "Gamma Game", "Gamma Game (USA)", "T-0003H", "0C0C0C0C", 1))

    def __init__(self, root):
        self.root = Path(root)
        self.feed, self.images, self.out = self.root / "feed", self.root / "images", self.root / "pc" / "out"
        (self.feed / "patches").mkdir(parents=True)
        self.images.mkdir()
        self.out.parent.mkdir()
        self.said, self.made, self.targets, games = [], [], {}, []
        for n, (disc, title, release, product, match_id, compat) in enumerate(self.GAMES):
            src, audio = track1(product, n), bytes((n + i) & 0xFF for i in range(2 * SECTOR))
            self.targets[disc] = patched(src, match_id)
            patch = TOOLS.mkaether.encode(src, self.targets[disc])
            (self.feed / "patches" / (disc + ".bps")).write_bytes(patch)
            self.image(release, src, audio)
            games.append({"disc": disc, "title": title.upper(), "display_name": title + " (Aether)",
                          "match_id": match_id,
                          "seats": 2, "min_players": 2, "players_per_saturn": 1, "aether_ready": n == 0,
                          "aether_compat": compat,
                          "source": {"release": release, "product": product, "region": "U",
                                     "tracks": [{"track": 1, "md5": md5(src), "size": len(src)},
                                                {"track": 2, "md5": md5(audio), "size": len(audio)}]},
                          "target": {"track01_md5": md5(self.targets[disc]), "bps": "patches/%s.bps" % disc,
                                     "bps_sha256": hashlib.sha256(patch).hexdigest()},
                          "hardware": "untested", "version": "v0.%d" % (n + 2), "changes": "Rebuilt."})
        self.doc = {"format": 1, "min_card_manager": 2, "games": games}
        self.write_feed()

    def write_feed(self):
        (self.feed / "games.json").write_text(json.dumps(self.doc, indent=1), encoding="utf-8", newline="\n")

    def image(self, release, src, audio, merged=False):
        d = self.images / release
        d.mkdir(exist_ok=True)
        if merged:
            (d / (release + ".bin")).write_bytes(src + audio)
            cue = 'FILE "%s.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' % release
            cue += "  TRACK 02 AUDIO\n    INDEX 01 00:00:06\n"
        else:
            (d / (release + " (Track 01).bin")).write_bytes(src)
            (d / (release + " (Track 02).bin")).write_bytes(audio)
            cue = 'FILE "%s (Track 01).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' % release
            cue += 'FILE "%s (Track 02).bin" BINARY\n  TRACK 02 AUDIO\n' % release
            cue += "    INDEX 00 00:00:00\n    INDEX 01 00:00:01\n"
        (d / (release + ".cue")).write_text(cue, encoding="latin-1", newline="\n")

    def maker(self, game, image, patch, folder, name):
        """The real maker, counted."""
        self.made.append(name)
        hwdiscs.make_disc(TOOLS, game, image, patch, folder, name)

    def run(self, **kw):
        kw.setdefault("maker", self.maker)
        kw.setdefault("ids", read_ids)
        kw.setdefault("drive_kind", lambda p: "fixed")
        self.said = []
        return hwdiscs.run(self.feed, [self.images], self.out, tools=TOOLS, say=self.said.append, **kw)

    def line(self, title):
        return [s for s in self.said if title in s][0]

    def disc(self, title):
        return self.out / "AetherOnlineGames" / (title + " (Aether)")


def snapshot(root, skip):
    """Every file under root but skip's: its size, time and md5."""
    o = {}
    for dp, dns, fns in os.walk(str(root)):
        dns[:] = [d for d in dns if Path(dp, d) != skip]
        o[dp] = None
        for f in fns:
            p = Path(dp, f)
            o[str(p)] = (p.stat().st_size, p.stat().st_mtime_ns, md5(p.read_bytes()))
    return o


@unittest.skipIf(TOOLS is None, "the checkout's disc readers need Python 3.8")
class Discs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hwdiscs")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = World(self.tmp)

    def test_every_rebuilt_game_is_made_named_as_the_card_manager_names_it_and_said_ready(self):
        w = self.w
        self.assertEqual(w.run(), 0)
        self.assertEqual(w.made, ["Alpha Game (Aether)", "Beta Game (Aether)"])     # Gamma is the older layout
        self.assertTrue(w.line("Alpha Game").startswith("READY "))
        self.assertTrue(w.line("Beta Game").startswith("READY "))       # though the feed does not offer it yet
        self.assertEqual(w.said[-1], "ALL READY: 2 of 2 discs, in %s" % w.out)
        d = w.disc("Alpha Game")
        self.assertEqual(sorted(p.name for p in d.iterdir()),
                         ["Alpha Game (Aether) (Track 01).bin", "Alpha Game (Aether) (Track 02).bin",
                          "Alpha Game (Aether).cue"])
        self.assertEqual((d / "Alpha Game (Aether) (Track 01).bin").read_bytes(), w.targets["TESTA"])
        self.assertEqual((d / "Alpha Game (Aether).cue").read_bytes(),
                         b'FILE "Alpha Game (Aether) (Track 01).bin" BINARY\r\n  TRACK 01 MODE1/2352\r\n'
                         b'    INDEX 01 00:00:00\r\n'
                         b'FILE "Alpha Game (Aether) (Track 02).bin" BINARY\r\n  TRACK 02 AUDIO\r\n'
                         b'    INDEX 00 00:00:00\r\n'
                         b'    INDEX 01 00:00:01\r\n')
        self.assertFalse((w.out / ".making").exists())

    def test_no_line_names_a_game_by_its_code(self):
        self.w.run(every=True)
        self.assertFalse([s for s in self.w.said if "TEST" in s], self.w.said)

    def test_a_game_with_no_image_is_missing_and_the_others_are_still_made(self):
        w = self.w
        shutil.rmtree(str(w.images / "Beta Game (Japan)"))
        self.assertEqual(w.run(), 1)
        self.assertTrue(w.line("Beta Game").startswith("MISSING IMAGE "))
        self.assertTrue(w.line("Alpha Game").startswith("READY "))
        self.assertEqual(w.said[-1], "NOT READY: 1 of 2 discs ready; 1 missing image")
        self.assertFalse(w.disc("Beta Game").exists())
        m = hwdiscs.read_manifest(w.out)
        self.assertEqual([(g["title"], g["status"]) for g in m["games"]],
                         [("Alpha Game (Aether)", "READY"), ("Beta Game (Aether)", "MISSING IMAGE")])
        self.assertNotIn("files", m["games"][1])

    def test_an_image_that_is_not_the_retail_one_is_wrong_and_nothing_is_made_from_it(self):
        w = self.w
        for name in ("Beta Game (Japan) (Track 01).bin", "Beta Game (Japan) (Track 02).bin"):
            p = w.images / "Beta Game (Japan)" / name
            good = p.read_bytes()
            p.write_bytes(good[:900] + bytes([good[900] ^ 1]) + good[901:])        # the same size, one bit off
            self.assertEqual(w.run(), 1, name)
            self.assertTrue(w.line("Beta Game").startswith("WRONG IMAGE "), w.said)
            self.assertIn("Track %s" % name[-7:-5], w.line("Beta Game"))
            self.assertNotIn("Beta Game (Aether)", w.made)
            self.assertFalse(w.disc("Beta Game").exists())
            p.write_bytes(good)
        self.assertEqual(w.said[-1], "NOT READY: 1 of 2 discs ready; 1 wrong image")

    def test_another_track_count_or_size_is_wrong_too(self):
        w = self.w
        p = w.images / "Beta Game (Japan)" / "Beta Game (Japan) (Track 02).bin"
        p.write_bytes(p.read_bytes() + bytes(SECTOR))
        self.assertEqual(w.run(), 1)
        self.assertTrue(w.line("Beta Game").startswith("WRONG IMAGE "))

    def test_a_maker_that_fails_is_a_failed_build_with_its_reason_and_leaves_nothing(self):
        w = self.w

        def maker(game, image, patch, folder, name):
            if game["disc"] == "TESTB":
                os.makedirs(str(folder))
                Path(folder, "half.bin").write_bytes(b"x")
                raise OSError("the disk is full")
            hwdiscs.make_disc(TOOLS, game, image, patch, folder, name)
        self.assertEqual(w.run(maker=maker), 1)
        self.assertTrue(w.line("Beta Game").startswith("BUILD FAILED "))
        self.assertIn("the disk is full", w.line("Beta Game"))
        self.assertEqual(w.said[-1], "NOT READY: 1 of 2 discs ready; 1 build failed")
        self.assertFalse(w.disc("Beta Game").exists())
        self.assertFalse((w.out / ".making").exists())

    def test_a_made_disc_whose_track_01_is_not_the_feeds_is_refused(self):
        w = self.w

        def maker(game, image, patch, folder, name):
            hwdiscs.make_disc(TOOLS, game, image, patch, folder, name)
            if game["disc"] == "TESTB":
                p = Path(folder, name + " (Track 01).bin")
                b = p.read_bytes()
                p.write_bytes(b[:5000] + bytes([b[5000] ^ 0x80]) + b[5001:])
        self.assertEqual(w.run(maker=maker), 1)
        self.assertTrue(w.line("Beta Game").startswith("BUILD FAILED "))
        self.assertIn("Track 01", w.line("Beta Game"))
        self.assertFalse(w.disc("Beta Game").exists())
        self.assertEqual(hwdiscs.read_manifest(w.out)["ready"], 1)

    def test_a_made_disc_with_another_id_or_another_audio_track_or_a_stray_file_is_refused(self):
        w = self.w
        self.assertEqual(w.run(ids=lambda p: ("0D0D0D0D", True)), 1)
        self.assertIn("0D0D0D0D", w.line("Beta Game"))
        self.assertEqual(w.said[-1], "NOT READY: 0 of 2 discs ready; 2 build failed")

        def audio(game, image, patch, folder, name):
            hwdiscs.make_disc(TOOLS, game, image, patch, folder, name)
            Path(folder, name + " (Track 02).bin").write_bytes(bytes(2 * SECTOR))

        def stray(game, image, patch, folder, name):
            hwdiscs.make_disc(TOOLS, game, image, patch, folder, name)
            Path(folder, "BOX.TGA").write_bytes(b"art")
        for maker, word in ((audio, "Track 02"), (stray, "BOX.TGA")):
            self.assertEqual(w.run(maker=maker), 1)
            self.assertTrue(w.line("Alpha Game").startswith("BUILD FAILED "), w.said)
            self.assertIn(word, w.line("Alpha Game"))

    def test_a_disc_without_its_stamp_is_refused_unless_that_is_allowed(self):
        w = self.w
        self.assertEqual(w.run(ids=lambda p: (read_ids(p)[0], False)), 1)
        self.assertIn("stamp", w.line("Alpha Game"))
        self.assertEqual(w.run(ids=lambda p: (read_ids(p)[0], False), allow_no_stamp=True), 0)
        self.assertEqual([g["stamp"] for g in hwdiscs.read_manifest(w.out)["games"]], [False, False])

    def test_an_id_reader_that_refuses_the_disc_fails_the_build(self):
        def ids(p):
            raise hwdiscs.Problem("the ids in sector 16 are not this disc's")
        self.assertEqual(self.w.run(ids=ids), 1)
        self.assertIn("sector 16", self.w.line("Alpha Game"))

    def test_a_patch_that_is_not_the_feeds_is_never_applied(self):
        w = self.w
        p = w.feed / "patches" / "TESTB.bps"
        p.write_bytes(p.read_bytes() + b"\0")
        self.assertEqual(w.run(), 1)
        self.assertTrue(w.line("Beta Game").startswith("BUILD FAILED "))
        self.assertIn("sha256", w.line("Beta Game"))
        self.assertNotIn("Beta Game (Aether)", w.made)

    def test_the_manifest_round_trips_and_names_every_file_with_its_md5(self):
        w = self.w
        self.assertEqual(w.run(), 0)
        m = hwdiscs.read_manifest(w.out)
        self.assertEqual(json.loads(json.dumps(m)), m)
        self.assertEqual(json.loads((w.out / "hwdiscs.json").read_text(encoding="utf-8")), m)
        self.assertNotIn(b"\r", (w.out / "hwdiscs.json").read_bytes())
        self.assertEqual((m["format"], m["card_folder"], m["selected"], m["ready"]), (1, "AetherOnlineGames", 2, 2))
        g = m["games"][0]
        self.assertEqual((g["title"], g["id"], g["version"], g["status"], g["folder"], g["stamp"]),
                         ("Alpha Game (Aether)", "0A0A0A0A", "v0.2", "READY", "AetherOnlineGames/Alpha Game (Aether)",
                          True))
        self.assertEqual([f["name"] for f in g["files"]],
                         ["Alpha Game (Aether).cue", "Alpha Game (Aether) (Track 01).bin",
                          "Alpha Game (Aether) (Track 02).bin"])
        for f in g["files"]:
            b = (w.out / g["folder"] / f["name"]).read_bytes()
            self.assertEqual((f["size"], f["md5"]), (len(b), md5(b)))
        self.assertEqual(g["files"][1]["md5"], w.doc["games"][0]["target"]["track01_md5"])
        self.assertEqual(m["feed"], {"file": "feed.json", "md5": md5((w.feed / "games.json").read_bytes())})
        self.assertEqual((w.out / "feed.json").read_bytes(), (w.feed / "games.json").read_bytes())
        self.assertEqual(hwdiscs.check_manifest(w.out), [])
        self.assertNotIn(str(w.root), json.dumps(m))                # no path of this PC in it

    def test_check_manifest_sees_a_changed_a_missing_and_an_extra_file(self):
        w = self.w
        w.run()
        d = w.disc("Alpha Game")
        t2 = d / "Alpha Game (Aether) (Track 02).bin"
        good = t2.read_bytes()
        t2.write_bytes(good[:-1] + b"\x55")
        self.assertEqual(len(hwdiscs.check_manifest(w.out)), 1)
        t2.unlink()
        self.assertIn("Track 02", hwdiscs.check_manifest(w.out)[0])
        t2.write_bytes(good)
        (d / "note.txt").write_text("x")
        self.assertIn("note.txt", hwdiscs.check_manifest(w.out)[0])

    def test_a_manifest_that_does_not_read_is_an_error_not_an_empty_list(self):
        w = self.w
        w.run()
        (w.out / "hwdiscs.json").write_text('{"format": 2}')
        with self.assertRaises(hwdiscs.Problem):
            hwdiscs.read_manifest(w.out)

    def test_nothing_is_written_outside_the_output_folder(self):
        w = self.w
        w.image("Beta Game (Japan)", b"\0" * (6 * SECTOR), b"\0" * (2 * SECTOR))    # a wrong image, failed builds too
        before = snapshot(w.root, w.out)
        cwd = set(os.listdir("."))
        self.assertEqual(w.run(ids=lambda p: ("0D0D0D0D", True)), 1)
        self.assertEqual(w.run(every=True), 1)
        self.assertEqual(snapshot(w.root, w.out), before)
        self.assertEqual(set(os.listdir(".")), cwd)
        self.assertEqual(sorted(p.name for p in w.out.parent.iterdir()), ["out"])

    def test_an_output_folder_on_a_removable_drive_is_refused_before_anything_is_made(self):
        w = self.w
        for kind in ("removable", "other"):
            self.assertEqual(w.run(drive_kind=lambda p: kind), 2)
            self.assertTrue(w.said[-1].startswith("REFUSED: "), w.said)
            self.assertFalse(w.out.exists())
            self.assertEqual(w.made, [])

    def test_an_output_folder_on_or_inside_a_cards_folders_is_refused(self):
        w = self.w
        for mark in ("aether/GAMES.DB", "autoboot.iso", "menu.bin"):
            card = w.root / "pc"
            (card / mark).parent.mkdir(parents=True, exist_ok=True)
            (card / mark).write_bytes(b"x")
            self.assertEqual(w.run(), 2, mark)
            self.assertIn("card", w.said[-1])
            self.assertFalse(w.out.exists())
            (card / mark).unlink()
        self.assertEqual(w.run(), 0)

    def test_an_output_folder_among_the_inputs_or_around_them_is_refused(self):
        w = self.w
        for out in (w.images / "out", w.feed, w.feed / "patches" / "o", w.root, w.images):
            w.out = out
            self.assertEqual(w.run(), 2, out)
            self.assertTrue(w.said[-1].startswith("REFUSED: "))
        self.assertEqual(w.made, [])

    def test_a_synced_folder_is_refused(self):
        self.w.out = self.w.root / "OneDrive - Home" / "out"
        self.assertEqual(self.w.run(), 2)

    def test_too_little_room_is_refused(self):
        self.assertEqual(self.w.run(free=lambda p: 1000), 2)
        self.assertIn("free", self.w.said[-1])
        self.assertEqual(self.w.made, [])

    def test_the_rebuilt_layout_is_the_default_and_all_only_and_expect_choose(self):
        w = self.w
        self.assertEqual(w.run(every=True), 0)
        self.assertEqual(w.said[-1], "ALL READY: 3 of 3 discs, in %s" % w.out)
        g = hwdiscs.read_manifest(w.out)["games"][2]
        self.assertEqual((g["title"], g["stamp"]), ("Gamma Game (Aether)", None))     # the older layout: no id read
        self.assertEqual(w.run(only=["beta game"]), 0)
        self.assertEqual(w.said[-1], "ALL READY: 1 of 1 discs, in %s" % w.out)
        self.assertEqual(w.run(only=["Beta Game (Aether)", "ALPHA GAME"]), 0)
        self.assertEqual(w.run(only=["Delta"]), 2)
        self.assertIn("Delta", w.said[-1])
        self.assertEqual(w.run(expect=22), 1)
        self.assertEqual(w.said[-1], "NOT READY: 2 of 2 discs ready, but 22 were expected")
        self.assertEqual(w.run(expect=2), 0)

    def test_a_second_run_keeps_the_discs_that_still_verify_and_makes_a_damaged_one_again(self):
        w = self.w
        self.assertEqual(w.run(), 0)
        w.made = []
        self.assertEqual(w.run(), 0)
        self.assertEqual(w.made, [])
        t1 = w.disc("Beta Game") / "Beta Game (Aether) (Track 01).bin"
        t1.write_bytes(t1.read_bytes()[:-1] + b"\x99")
        self.assertEqual(w.run(), 0)
        self.assertEqual(w.made, ["Beta Game (Aether)"])
        self.assertEqual(t1.read_bytes(), w.targets["TESTB"])

    def test_a_disc_that_no_longer_passes_stays_until_a_new_one_has_passed(self):
        w = self.w
        self.assertEqual(w.run(ids=lambda p: (read_ids(p)[0], False), allow_no_stamp=True), 0)
        before = snapshot(w.out / "AetherOnlineGames", None)
        self.assertEqual(w.run(ids=lambda p: (read_ids(p)[0], False)), 1)          # stricter now, no better disc
        self.assertEqual(snapshot(w.out / "AetherOnlineGames", None), before)
        t1 = w.disc("Beta Game") / "Beta Game (Aether) (Track 01).bin"
        t1.write_bytes(b"damaged")
        shutil.rmtree(str(w.images / "Beta Game (Japan)"))
        self.assertEqual(w.run(), 1)
        self.assertTrue(w.line("Beta Game").startswith("MISSING IMAGE "))
        self.assertEqual(t1.read_bytes(), b"damaged")
        self.assertIn("Beta Game (Aether)", " ".join(hwdiscs.check_manifest(w.out)))

    def test_a_folder_this_tool_did_not_list_is_never_replaced(self):
        w = self.w
        d = w.disc("Beta Game")
        d.mkdir(parents=True)
        (d / "mine.bin").write_bytes(b"someone's")
        self.assertEqual(w.run(), 1)
        self.assertTrue(w.line("Beta Game").startswith("BUILD FAILED "))
        self.assertIn("nothing was changed", w.line("Beta Game"))
        self.assertEqual([p.name for p in d.iterdir()], ["mine.bin"])
        self.assertNotIn("Beta Game (Aether)", w.made)

    def test_a_run_for_some_games_leaves_the_other_discs_out_of_the_manifest_only(self):
        w = self.w
        w.run()
        w.run(only=["Alpha Game"])
        self.assertEqual([g["title"] for g in hwdiscs.read_manifest(w.out)["games"]], ["Alpha Game (Aether)"])
        self.assertTrue(w.disc("Beta Game").is_dir())
        self.assertIn("Beta Game (Aether)", " ".join(hwdiscs.check_manifest(w.out)))     # the visit tool is told

    def test_a_merged_image_is_cut_into_the_same_disc(self):
        w = self.w
        shutil.rmtree(str(w.images / "Alpha Game (USA)"))
        src = track1("T-0001H", 0)
        w.image("Alpha Game (USA)", src, bytes(i & 0xFF for i in range(2 * SECTOR)), merged=True)
        self.assertEqual(w.run(), 0, w.said)
        d = w.disc("Alpha Game")
        self.assertEqual(md5((d / "Alpha Game (Aether) (Track 02).bin").read_bytes()),
                         w.doc["games"][0]["source"]["tracks"][1]["md5"])

    def test_a_feed_that_does_not_read_or_names_a_patch_elsewhere_is_refused(self):
        w = self.w
        w.doc["games"][0]["target"]["bps"] = "../TESTA.bps"
        w.write_feed()
        self.assertEqual(w.run(), 2)
        (w.feed / "games.json").write_text("{", encoding="utf-8")
        self.assertEqual(w.run(), 2)
        self.assertTrue(w.said[-1].startswith("REFUSED: "))

    def test_two_games_with_one_name_are_refused(self):
        w = self.w
        w.doc["games"][1]["display_name"] = "Alpha Game (Aether)"
        w.write_feed()
        self.assertEqual(w.run(), 2)

    def test_the_name_is_the_card_managers(self):
        self.assertEqual(hwdiscs.card_name({"display_name": "Who? Me: 1/2 (Aether)", "title": "X"}),
                         "Who Me 1 2 (Aether)")
        self.assertEqual(hwdiscs.card_name({"title": "KERIOTOSSE 4P"}), "KERIOTOSSE (Aether)")

    def test_the_command_line(self):
        w = self.w
        said = []
        code = hwdiscs.main(["--feed", str(w.feed), "--images", str(w.images), "--out", str(w.out), "--only",
                             "Alpha Game", "--allow-no-stamp"], say=said.append, tools=TOOLS,
                            ids=lambda p: (read_ids(p)[0], False))
        self.assertEqual(code, 0, said)
        self.assertEqual(said[-1], "ALL READY: 1 of 1 discs, in %s" % w.out)

    def test_the_files_keep_the_repository_rules(self):
        banned = ["x" + "band", "cata" + "pult", r"\bd" + r"ts\b", r"\bh" + r"2h\b", "192" + r"\.168",
                  r"[A-Z]:\\" + "Users"]
        for p in (HERE / "test_hwdiscs.py", HERE.parent / "hwdiscs.py"):
            data = p.read_bytes()
            self.assertNotIn(b"\r", data, p)
            for n, line in enumerate(data.decode("utf-8").split("\n"), 1):
                self.assertLessEqual(len(line), 120, "%s:%d" % (p.name, n))
                for word in banned:
                    self.assertIsNone(re.search(word, line, re.I), "%s:%d" % (p.name, n))


if __name__ == "__main__":
    unittest.main()
