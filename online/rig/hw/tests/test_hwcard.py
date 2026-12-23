"""hwcard.py: the card visit tool, on fake card trees in temp folders. No test touches a drive: the label and the
serial number are given to the tool, and the 'card' is a folder."""
import builtins
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.dont_write_bytecode = True
import hwcard as hc     # noqa: E402

OLD = 1700000000                                    # every file of a fake card is this old
GAMES = ("Saturn Bomberman (Aether)", "Winter Heat (Aether)")
KIT_GAMES = ("Saturn Bomberman (Aether)", "Burning Rangers (Aether)")
SAVES = ("SAVES/BRAM/T-100/GAME_01.BUP", "SAVES/BRAM/_BACKUP/GENERAL_01.BUP", "satiator-saves/[SLOT01]/T-100/A.BUP",
         "satiator-saves-old/T-9/B.BUP", "aether/SAVES/MK-81214[UT]/OWN_0000001.BUP")

# A stand-in for a kit's own tool: the same journal and the same undo steps as the kit tools of the session.
KIT_TOOL = '''
import json, os, shutil
from pathlib import Path
BACK = "KIT1222"
IDS = {"Saturn Bomberman (Aether)": "3C247F6C", "Burning Rangers (Aether)": "FAEFA57E"}
INDEX = ("LIBRARY.IDX", "GAMES.DB", "ART.PAK", "ONLINE.IDX", "ONLINE.MAN", "ONLINE.MD5", "TERMS.TXT")
MODE = "%s"


def undo(root):
    b = root / "aether" / BACK
    if not (b / "JOURNAL.json").is_file():
        raise SystemExit("STOPPED, nothing further done: no kit on this card")
    if MODE == "nothing":
        return
    j = json.loads((b / "JOURNAL.json").read_text())
    for n in j["added"]:
        if MODE != "leaves-discs" and n in IDS and (root / "AetherOnlineGames" / n).is_dir() \\
                and n not in [m for m in j["moved"] if not (b / "old" / m).exists()]:
            shutil.rmtree(root / "AetherOnlineGames" / n)
    for n in j["moved"]:
        if (b / "old" / n).is_dir() and not (root / "AetherOnlineGames" / n).exists():
            os.rename(b / "old" / n, root / "AetherOnlineGames" / n)
    for f in j["index"]:
        if MODE != "leaves-lists":
            shutil.copyfile(b / "index" / f, root / "aether" / f)
    for f in j["absent"]:
        if (root / "aether" / f).exists():
            (root / "aether" / f).unlink()
    shutil.rmtree(b)
'''


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    os.utime(path, (OLD, OLD))


def rd(path):
    with open(path, "rb") as f:
        return f.read()


def disc(top, name, build):
    """A disc folder: a .cue, a data track that differs from build to build, an audio track that does not."""
    put(os.path.join(top, name, name + ".cue"), b'FILE "%s (Track 01).bin" BINARY\n' % name.encode())
    put(os.path.join(top, name, name + " (Track 01).bin"), (build + ":" + name).encode() * 40)
    put(os.path.join(top, name, name + " (Track 02).bin"), b"audio of " + name.encode())


def idx_line(name):
    return "0000ABCD 2 2 1 AetherOnlineGames/%s/\t%s\n" % (name, name.upper())


def write_idx(root, names):
    put(os.path.join(root, "aether", "ONLINE.IDX"), "".join(idx_line(n) for n in sorted(names)).encode())


def make_card(root, debug=None, strays=False, aether=True, rings=False):
    put(os.path.join(root, "autoboot.iso"), b"menu image")
    put(os.path.join(root, "menu.bin"), b"the other menu")
    if rings:
        put(os.path.join(root, "satiator-rings", "options.ini"), b"x=1\n")
    for rel in SAVES:
        if aether or not rel.startswith("aether/"):
            put(os.path.join(root, *rel.split("/")), b"save " + rel.encode())
    if not aether:
        return root
    for n in ("GAMES.DB", "LIBRARY.IDX", "ART.PAK", "TERMS.TXT", "LAUNCHER.BIN", "SETTINGS.INI"):
        put(os.path.join(root, "aether", n), b"published " + n.encode())
    for n in GAMES:
        disc(os.path.join(root, "AetherOnlineGames"), n, "published")
    put(os.path.join(root, "AetherOnlineGames", "FOLDER.PNG"), b"png")
    write_idx(root, GAMES)
    if debug is not None:
        put(os.path.join(root, "aether", "DEBUG.INI"), debug)
    if strays:
        put(os.path.join(root, "aether", "DEBUG.INI.off"), b"")
        put(os.path.join(root, "aether", "SWAPBAK", "autoboot.iso"), b"an old menu")
        put(os.path.join(root, "aether", "LAUNCHER.BIN.bak-20261218"), b"an old launcher")
        put(os.path.join(root, "autoboot.iso.bak-20261218-kit"), b"an older menu")
        put(os.path.join(root, "menu.bin.lab"), b"lab")
        put(os.path.join(root, "autoboot.iso.sbtest-bak-20261210-112413"), b"the oldest menu")
        disc(os.path.join(root, "AetherOnlineGames"), "Winter Heat.bak-20261203", "ancient")
    for folder, dirs, _files in os.walk(root):
        for d in dirs:
            os.utime(os.path.join(folder, d), (OLD, OLD))
    return root


def make_kit(folder, mode="right"):
    """A kit's folder on the PC: its tool, its discs and their md5 manifest."""
    put(os.path.join(folder, "kitcard.py"), (KIT_TOOL % mode).encode())
    man = {}
    for n in KIT_GAMES:
        disc(os.path.join(folder, "card", "AetherOnlineGames"), n, "kit")
        for rel in hc.tree_sizes(os.path.join(folder, "card", "AetherOnlineGames", n)):
            man["AetherOnlineGames/%s/%s" % (n, rel)] = hc.md5_file(
                os.path.join(folder, "card", "AetherOnlineGames", n, rel))
    put(os.path.join(folder, "card", "MANIFEST.json"), json.dumps(man).encode())
    return folder


def install_kit(root, kit, back="KIT1222"):
    """What the kit's install leaves on a card: backups of the lists, same-named discs set aside, its discs, new
    lists."""
    b = os.path.join(root, "aether", back)
    j = {"made": "x", "moved": [], "added": [], "index": [], "absent": []}
    for n in hc.LISTS:
        p = os.path.join(root, "aether", n)
        if os.path.isfile(p):
            put(os.path.join(b, "index", n), rd(p))
            j["index"].append(n)
        else:
            j["absent"].append(n)
    os.makedirs(os.path.join(b, "old"), exist_ok=True)
    for n in KIT_GAMES:
        dst = os.path.join(root, "AetherOnlineGames", n)
        if os.path.isdir(dst):
            os.rename(dst, os.path.join(b, "old", n))
            j["moved"].append(n)
        shutil.copytree(os.path.join(kit, "card", "AetherOnlineGames", n), dst)
        j["added"].append(n)
    for n in ("LIBRARY.IDX", "GAMES.DB", "ART.PAK", "ONLINE.MAN"):
        put(os.path.join(root, "aether", n), b"the kit's " + n.encode())
    write_idx(root, set(GAMES) | set(KIT_GAMES))
    put(os.path.join(b, "JOURNAL.json"), json.dumps(j).encode())


def snap(top, mtimes=False):
    """{path: bytes} of a tree; with mtimes also each file's and folder's time."""
    out = {}
    for folder, dirs, files in os.walk(top):
        for n in files:
            p = os.path.join(folder, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, top)] = (f.read(), os.stat(p).st_mtime_ns if mtimes else 0)
        for n in dirs:
            p = os.path.join(folder, n)
            out[os.path.relpath(p, top) + os.sep] = (b"", os.stat(p).st_mtime_ns if mtimes else 0)
    return out


def saves_of(root):
    out = {}
    for top in ("SAVES", "satiator-saves", "satiator-saves-old", os.path.join("aether", "SAVES")):
        p = os.path.join(root, top)
        out[top] = (os.stat(p).st_mtime_ns, snap(p, mtimes=True))
    return out


class Spy:
    """Records every path opened or listed while it is on."""

    def __init__(self):
        self.seen = []

    def __enter__(self):
        real_open, real_scandir, real_listdir = builtins.open, os.scandir, os.listdir

        def note(path):
            if isinstance(path, (str, os.PathLike)):
                self.seen.append(os.path.abspath(os.fspath(path)))

        def spy_open(path, *a, **k):
            note(path)
            return real_open(path, *a, **k)

        def spy_scandir(path=".", *a, **k):
            note(path)
            return real_scandir(path, *a, **k)

        def spy_listdir(path=".", *a, **k):
            note(path)
            return real_listdir(path, *a, **k)
        self.patches = [mock.patch("builtins.open", spy_open), mock.patch("os.scandir", spy_scandir),
                        mock.patch("os.listdir", spy_listdir)]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()

    def in_saves(self, root):
        tops = [os.path.join(os.path.abspath(root), *t.split("/")).lower()
                for t in ("SAVES", "satiator-saves", "satiator-saves-old", "aether/SAVES")]
        return [p for p in self.seen if any(p.lower() == t or p.lower().startswith(t + os.sep) for t in tops)]


class Case(unittest.TestCase):
    label, which = "AETHER", "main"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hwcard-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root, self.state = os.path.join(self.tmp, "card"), os.path.join(self.tmp, "state")
        self.src, self.kit = os.path.join(self.tmp, "discs"), os.path.join(self.tmp, "kit")
        self.said = []

    def run_tool(self, do, *more, label=None, serial="1234ABCD", which=None):
        self.said = []
        args = [do, self.root] + list(more)
        if do != "look":
            args += ["--card", which or self.which, "--state", self.state]
        return hc.run(args, volume=lambda root: (self.label if label is None else label, serial),
                      say=self.said.append)

    def text(self):
        return "\n".join(self.said)

    def rebuilt(self, names=("Saturn Bomberman (Aether)", "Guardian Heroes (Aether)"), build="rebuilt"):
        shutil.rmtree(self.src, True)
        for n in names:
            disc(self.src, n, build)
        return self.src

    def card_save(self):
        """What the Card Manager's 'Save changes' does to the online list: every disc folder gets its line."""
        p = os.path.join(self.root, "aether", "ONLINE.IDX")
        write_idx(self.root, hc.disc_folders(hc.Card(self.root)))
        os.utime(p, None)                                       # written now, as a real save does

    def read(self, rel):
        with open(os.path.join(self.root, *rel.split("/")), "rb") as f:
            return f.read()

    def has(self, rel):
        return os.path.lexists(os.path.join(self.root, *rel.split("/")))

    def state_data(self, which=None):
        with open(os.path.join(self.state, "hwcard-%s.json" % (which or self.which)), encoding="utf-8") as f:
            return json.load(f)


class Look(Case):
    def test_look_reports_the_card_and_writes_nothing(self):
        make_card(self.root, debug=b"left over\n", strays=True)
        install_kit(self.root, make_kit(self.kit))
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("look"), 0)
        self.assertEqual(snap(self.root, mtimes=True), before)
        self.assertFalse(os.path.exists(self.state))
        t = self.text()
        self.assertIn("label: 'AETHER' (the main card)", t)
        self.assertIn("/aether: there", t)
        self.assertIn("DEBUG.INI: NOT this tool's, 10 B", t)
        self.assertIn("content 'left over\\n'", t)
        self.assertIn("kit folders: /aether/KIT1222", t)
        for stray in ("/aether/DEBUG.INI.off", "/aether/SWAPBAK", "/aether/LAUNCHER.BIN.bak-20261218",
                      "/autoboot.iso.bak-20261218-kit", "/menu.bin.lab", "/AetherOnlineGames/Winter Heat.bak-20261203",
                      "/autoboot.iso.sbtest-bak-20261210-112413"):
            self.assertIn(stray, t)
        self.assertIn("online disc folders: 3", t)
        self.assertIn("  Burning Rangers (Aether)", t)
        self.assertIn("save folders (not opened): /SAVES, /satiator-saves, /satiator-saves-old, /aether/SAVES", t)

    def test_look_names_a_card_without_aether_and_a_card_never_written(self):
        make_card(self.root, aether=False)
        self.assertEqual(self.run_tool("look", label="SAROO"), 0)
        self.assertIn("label: 'SAROO' (never written)", self.text())
        self.assertIn("/aether: MISSING", self.text())
        self.assertEqual(hc.run(["look", self.root], say=self.said.append), 1)      # a folder, and no label given
        self.assertTrue(self.said[-1].startswith("STOPPED: "), self.said[-1])

    def test_look_shows_a_disc_folder_the_list_does_not_name(self):
        make_card(self.root)
        disc(os.path.join(self.root, "AetherOnlineGames"), "Guardian Heroes (Aether)", "x")
        self.run_tool("look")
        self.assertIn("  Guardian Heroes (Aether)   (not in ONLINE.IDX)", self.text())
        self.assertIn("  Winter Heat (Aether)", self.said)


class Refusals(Case):
    def refused(self, why, **kw):
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("trip1", "--discs", self.rebuilt(), **kw), 1)
        self.assertTrue(self.said[-1].startswith("NOT READY: "), self.said[-1])
        self.assertIn(why, self.said[-1])
        self.assertEqual(snap(self.root, mtimes=True), before)
        self.assertFalse(os.path.exists(self.state))

    def test_the_wrong_label_is_refused_before_anything_is_read_or_written(self):
        make_card(self.root)
        self.refused("labelled 'AETHER', this one is 'GAMES'", label="GAMES")
        self.refused("labelled 'AETHER', this one is ''", label="")
        self.refused("labelled 'VIBEMENU', this one is 'AETHER'", which="test")
        self.assertEqual(self.said[0][:9], "NOT READY")         # nothing was reported or done before the refusal

    def test_the_card_never_written_is_refused_whatever_card_is_asked_for(self):
        make_card(self.root)
        for which in ("main", "second", "test"):
            self.refused("labelled SAROO: never written", label="SAROO", which=which)
        self.refused("labelled saroo: never written", label="saroo")

    def test_a_card_without_aether_is_refused(self):
        make_card(self.root, aether=False)
        self.refused("not an Aether card")

    def test_the_unlabelled_card_must_look_like_the_second_consoles(self):
        make_card(self.root)
        self.refused("not the second console's card", label="", which="second")     # no satiator-rings folder
        shutil.rmtree(self.root)
        make_card(self.root, rings=True)
        self.refused("not the second console's card", label="", which="second")     # another menu.bin
        with mock.patch.object(hc, "SECOND_MENU_MD5", hashlib.md5(b"the other menu").hexdigest()[:8]):
            self.assertEqual(self.run_tool("trip1", label="", which="second"), 0)
        self.assertEqual(self.said[-1], "READY")

    def test_the_test_card_is_taken_by_its_label(self):
        make_card(self.root)
        self.assertEqual(self.run_tool("trip1", label="VIBEMENU", which="test"), 0)

    def test_another_cards_state_is_refused(self):
        make_card(self.root)
        self.assertEqual(self.run_tool("trip1"), 0)
        before = snap(self.root, mtimes=True)
        for do in ("trip1", "trip2", "undo"):
            self.assertEqual(self.run_tool(do, serial="99990000"), 1)
            self.assertIn("is for another card", self.said[-1])
        self.assertEqual(snap(self.root, mtimes=True), before)

    def test_trip2_and_undo_without_a_state_do_nothing(self):
        make_card(self.root, debug=b"left over\n")
        before = snap(self.root, mtimes=True)
        for do in ("trip2", "undo"):
            self.assertEqual(self.run_tool(do), 1)
            self.assertIn("NOT DONE: no state for the main card", self.said[-1])
        self.assertEqual(snap(self.root, mtimes=True), before)

    def test_a_pc_drive_and_a_folder_without_a_label_are_refused(self):
        self.assertLessEqual({"C", "Q"}, hc.pc_drives(["Q:\\notes\\state", "relative"], env={"SystemDrive": "C:"}))
        with self.assertRaises(hc.Stop):
            hc.read_volume(os.path.splitdrive(os.path.abspath(__file__))[0] + "\\", None, [__file__])
        with self.assertRaises(hc.Stop):
            hc.read_volume(self.tmp, None, [])
        if sys.platform == "win32":                 # the real reading, on this PC's own drive (never a card here)
            label, serial = hc.win_volume(os.environ.get("SystemDrive", "C:")[:2] + "\\")
            self.assertIsInstance(label, str)
            self.assertRegex(serial, "^[0-9A-F]{8}$")
            with self.assertRaises(hc.Stop):
                hc.win_volume("?:\\")
        with self.assertRaises(hc.Stop):
            hc.read_volume("E:\\", "AETHER", [])
        self.assertEqual(hc.read_volume(self.tmp, "AETHER", []), ("AETHER", "folder"))
        make_card(self.root)
        self.assertEqual(hc.run(["trip1", self.root, "--card", "main", "--state", self.state], say=self.said.append), 1)
        self.assertIn("give --rehearse-label", self.said[-1])
        self.assertEqual(hc.run(["trip1", self.root, "--card", "main", "--state", self.state, "--rehearse-label",
                                 "AETHER"], say=self.said.append), 0)


class DebugIni(Case):
    def test_trip1_on_a_clean_card_writes_debug_ini_and_trip2_takes_it_off(self):
        make_card(self.root)
        before = snap(self.root)
        self.assertEqual(self.run_tool("trip1"), 0)
        self.assertEqual(self.said[-1], "READY")
        self.assertEqual(self.read("aether/DEBUG.INI"), hc.DEBUG_TEXT)
        self.assertEqual(self.state_data()["debug"], {"before": None, "on": True})
        self.assertEqual(self.run_tool("trip2"), 0)
        self.assertEqual(self.said[-1], "DONE")
        self.assertIn("DEBUG.INI: off, verified gone", self.said)
        self.assertEqual(snap(self.root), before)
        self.assertEqual(self.state_data()["debug"], {"before": None, "on": False})

    def test_what_was_on_the_card_is_reported_before_anything_is_written(self):
        make_card(self.root, debug=b"left over\n", strays=True)
        self.assertEqual(self.run_tool("trip1"), 0)
        said = self.said
        found = said.index("found on the card before anything is written:")
        wrote = [i for i, x in enumerate(said) if x.startswith("write /aether/DEBUG.INI")][0]
        seen = [i for i, x in enumerate(said) if x.startswith("DEBUG.INI: NOT this tool's, 10 B")][0]
        left = [i for i, x in enumerate(said) if x.startswith("leftovers") and "/aether/SWAPBAK" in x][0]
        self.assertTrue(found < seen < wrote and found < left < wrote)
        self.assertEqual(self.state_data()["found"]["debug"]["text"], "left over\n")
        self.assertIn("aether/SWAPBAK", self.state_data()["found"]["left"])

    def test_a_debug_ini_from_before_is_kept_in_the_state_and_put_back_by_trip2(self):
        make_card(self.root, debug=b"left over\n", strays=True)
        before = snap(self.root)
        self.assertEqual(self.run_tool("trip1"), 0)
        self.assertEqual(self.read("aether/DEBUG.INI"), hc.DEBUG_TEXT)
        self.assertEqual(bytes.fromhex(self.state_data()["debug"]["before"]), b"left over\n")
        self.assertEqual(self.run_tool("trip2"), 0)
        self.assertEqual(self.read("aether/DEBUG.INI"), b"left over\n")
        self.assertEqual(snap(self.root), before)               # the strays too: nothing of them removed or changed
        self.assertEqual(self.said[-1], "DONE")
        self.assertTrue(any(x.startswith("WARNING: a DEBUG.INI that was on this card BEFORE") for x in self.said))

    def test_an_empty_debug_ini_from_before_comes_back_empty(self):
        make_card(self.root, debug=b"")
        self.assertEqual(self.run_tool("trip1"), 0)
        self.assertEqual(self.state_data()["debug"], {"before": "", "on": True})
        self.assertEqual(self.read("aether/DEBUG.INI"), hc.DEBUG_TEXT)
        self.assertEqual(self.run_tool("trip2"), 0)
        self.assertEqual(self.read("aether/DEBUG.INI"), b"")
        self.assertTrue(any(x.startswith("WARNING: a DEBUG.INI that was on this card BEFORE") for x in self.said))
        self.assertEqual(self.run_tool("trip1"), 0)
        self.assertEqual(self.run_tool("undo"), 0)
        self.assertEqual(self.read("aether/DEBUG.INI"), b"")

    def test_trip1_twice_keeps_the_first_record_of_debug_ini(self):
        make_card(self.root, debug=b"left over\n")
        self.assertEqual(self.run_tool("trip1"), 0)
        first = self.state_data()["debug"]
        self.assertEqual(self.run_tool("trip1"), 0)
        self.assertEqual(self.state_data()["debug"], first)
        self.assertIn("DEBUG.INI: already this tool's", self.said)
        self.assertEqual(self.run_tool("trip2"), 0)
        self.assertEqual(self.run_tool("trip1"), 0)             # and after a trip 2: still the first record
        self.assertEqual(self.state_data()["debug"], first)
        self.assertEqual(self.run_tool("undo"), 0)
        self.assertEqual(self.read("aether/DEBUG.INI"), b"left over\n")

    def test_our_debug_ini_without_its_record_is_not_taken_for_an_old_one(self):
        make_card(self.root)
        self.assertEqual(self.run_tool("trip1"), 0)
        shutil.rmtree(self.state)
        self.assertEqual(self.run_tool("trip1"), 1)
        self.assertIn("this state folder has no record of it", self.said[-1])
        self.assertFalse(os.path.exists(os.path.join(self.state, "hwcard-main.json")))

    def test_a_debug_ini_someone_else_changed_is_left_alone(self):
        make_card(self.root)
        self.assertEqual(self.run_tool("trip1"), 0)
        put(os.path.join(self.root, "aether", "DEBUG.INI"), b"someone else's\n")
        for do in ("trip2", "undo", "trip1"):
            self.assertEqual(self.run_tool(do), 1)
            self.assertIn("left alone", self.said[-1])
            self.assertEqual(self.read("aether/DEBUG.INI"), b"someone else's\n")

    def test_trip2_is_not_done_with_a_kit_folder_on_the_card(self):
        make_card(self.root)
        self.assertEqual(self.run_tool("trip1"), 0)
        install_kit(self.root, make_kit(self.kit))
        self.assertEqual(self.run_tool("trip2"), 1)
        self.assertEqual(self.said[-1], "NOT DONE: a kit folder is on the card: /aether/KIT1222")
        self.assertFalse(self.has("aether/DEBUG.INI"))          # DEBUG.INI is still taken off


class Settings(Case):
    """The menu's own settings file is read at every visit and never written: a change during the session shows."""

    def test_settings_ini_is_recorded_at_trip1_and_trip2_says_unchanged(self):
        make_card(self.root)
        self.assertEqual(self.run_tool("look"), 0)
        self.assertIn("SETTINGS.INI: 22 B, md5 %s" % hashlib.md5(b"published SETTINGS.INI").hexdigest(), self.text())
        self.assertEqual(self.run_tool("trip1"), 0)
        self.assertEqual(self.state_data()["found"]["settings"]["text"], "published SETTINGS.INI")
        self.assertEqual(self.run_tool("trip2"), 0)
        self.assertIn("SETTINGS.INI since trip 1: unchanged", self.said)
        self.assertEqual(self.read("aether/SETTINGS.INI"), b"published SETTINGS.INI")

    def test_a_setting_changed_during_the_session_is_shown_and_left_alone(self):
        make_card(self.root)
        put(os.path.join(self.root, "aether", "SETTINGS.INI"), b"sounds=1\nsaver=1\n")
        self.assertEqual(self.run_tool("trip1"), 0)
        put(os.path.join(self.root, "aether", "SETTINGS.INI"), b"sounds=0\nsaver=1\n")
        self.assertEqual(self.run_tool("trip2"), 0)
        t = self.text()
        self.assertIn("WARNING: SETTINGS.INI CHANGED since trip 1", t)
        self.assertIn("was: sounds=1", t)
        self.assertIn("now: sounds=0", t)
        self.assertNotIn("saver=1", t.split("SETTINGS.INI CHANGED")[1].split("\n")[1])
        self.assertEqual(self.read("aether/SETTINGS.INI"), b"sounds=0\nsaver=1\n")
        self.assertTrue(self.state_data()["trip2"]["settings_changed"])


class Lists(Case):
    def test_trip2_says_which_lists_changed_and_whether_a_save_is_needed(self):
        make_card(self.root)
        self.assertEqual(self.run_tool("trip1"), 0)
        lists = {n: self.read("aether/" + n) for n in ("LIBRARY.IDX", "ONLINE.IDX", "GAMES.DB")}
        self.assertEqual(self.run_tool("trip2"), 0)
        self.assertIn("lists since trip 1: unchanged", self.said)
        self.assertIn("a Card Manager save is not needed: ONLINE.IDX names exactly the disc folders on the card",
                      self.said)
        self.run_tool("trip1")
        put(os.path.join(self.root, "aether", "LIBRARY.IDX"), b"the menu added a game")
        disc(os.path.join(self.root, "AetherOnlineGames"), "Guardian Heroes (Aether)", "x")
        shutil.rmtree(os.path.join(self.root, "AetherOnlineGames", "Winter Heat (Aether)"))
        lists["LIBRARY.IDX"] = b"the menu added a game"
        self.assertEqual(self.run_tool("trip2"), 0)
        self.assertIn("lists since trip 1: changed: LIBRARY.IDX (LIBRARY.IDX is also kept up by the menu itself)",
                      self.said)
        self.assertIn("a Card Manager 'Save changes' IS NEEDED on this card: not in ONLINE.IDX: AetherOnlineGames/"
                      "Guardian Heroes (Aether); in ONLINE.IDX but not on the card: AetherOnlineGames/Winter Heat "
                      "(Aether)", self.said)
        self.assertEqual({n: self.read("aether/" + n) for n in lists}, lists)       # reported, never rewritten
        self.assertEqual(self.state_data()["trip2"]["save_needed"], True)


class Kit(Case):
    def with_kit(self, mode="right", **kw):
        make_card(self.root, **kw)
        self.clean = snap(self.root)
        install_kit(self.root, make_kit(self.kit, mode))

    def nothing_put_on(self):
        self.assertFalse(self.has("aether/DEBUG.INI"))
        self.assertFalse(self.has("AetherOnlineGames/Guardian Heroes (Aether)"))
        self.assertFalse(self.has("aether/HWVISIT"))
        for n in os.listdir(os.path.join(self.root, "AetherOnlineGames")):
            p = os.path.join(self.root, "AetherOnlineGames", n, n + " (Track 01).bin")
            if os.path.isfile(p):
                self.assertNotIn(b"rebuilt", rd(p))

    def test_a_kit_on_the_card_and_no_kit_tool_given_stops_with_nothing_copied(self):
        self.with_kit()
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("trip1", "--discs", self.rebuilt()), 1)
        self.assertIn("NOT READY: the kit /aether/KIT1222 is on the card: give --kit-undo", self.said[-1])
        self.assertEqual(snap(self.root, mtimes=True), before)

    def test_the_kit_comes_off_by_its_own_undo_is_verified_and_only_then_the_discs_go_on(self):
        self.with_kit(strays=True)
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit), 0)
        self.assertEqual(self.said[-1], "READY")
        self.assertIn("kit KIT1222: off, verified (lists equal the kit's backups by md5, its discs gone, the old "
                      "folders back)", self.said)
        after = snap(self.root)
        del after[os.path.join("aether", "DEBUG.INI")]
        self.assertEqual(after, self.clean)                     # the card as it was before the kit, byte for byte
        k = self.state_data()["kits"]["KIT1222"]
        self.assertEqual((k["undone"], k["verified"]), (True, True))
        self.assertEqual(sorted(k["index"]), ["ART.PAK", "GAMES.DB", "LIBRARY.IDX", "ONLINE.IDX", "TERMS.TXT"])

    def test_kit_off_then_discs_on_needs_the_card_managers_save_before_ready(self):
        self.with_kit()
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.rebuilt()), 1)
        self.assertIn("NOT READY: 2 disc(s) this tool put on are not yet in the card's online list (Guardian Heroes "
                      "(Aether), Saturn Bomberman (Aether)): do the session's list step on this card", self.said[-1])
        order = [i for i, x in enumerate(self.said) if x.startswith("kit KIT1222: off, verified")
                 or x.startswith("copy ")]
        self.assertTrue(self.said[order[0]].startswith("kit KIT1222: off"))
        self.assertEqual(len(order), 3)
        self.assertIn(b"rebuilt", self.read("AetherOnlineGames/Saturn Bomberman (Aether)/Saturn Bomberman (Aether) "
                                            "(Track 01).bin"))
        self.assertIn(b"published", self.read("aether/HWVISIT/old/Saturn Bomberman (Aether)/Saturn Bomberman (Aether)"
                                              " (Track 01).bin"))
        self.card_save()
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.src), 0)
        self.assertEqual(self.said[-1], "READY")
        self.assertIn("kit: none on the card", self.said)

    def test_a_kit_whose_undo_leaves_its_folder_stops_with_nothing_copied(self):
        self.with_kit("nothing")
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.rebuilt()), 1)
        self.assertIn("NOT READY: the kit KIT1222 is not verified off: /aether/KIT1222 is still on the card",
                      self.said[-1])
        self.nothing_put_on()
        self.assertEqual(self.state_data()["kits"]["KIT1222"]["verified"], False)

    def test_a_kit_whose_folder_is_gone_but_whose_discs_stayed_stops_with_nothing_copied(self):
        self.with_kit("leaves-discs")
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.rebuilt()), 1)
        self.assertIn("is not verified off", self.said[-1])
        self.assertIn("/AetherOnlineGames/Burning Rangers (Aether) (a kit disc) is still on the card", self.said[-1])
        self.nothing_put_on()

    def test_a_kit_whose_lists_did_not_come_back_stops_with_nothing_copied(self):
        self.with_kit("leaves-lists")
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.rebuilt()), 1)
        self.assertIn("/aether/GAMES.DB is not the copy the kit had set aside", self.said[-1])
        self.nothing_put_on()

    def test_the_copy_itself_refuses_while_a_kit_folder_is_on_the_card(self):
        self.with_kit()
        card, state = hc.Card(self.root, say=self.said.append), hc.State(self.state, "main")
        state.data = {"tool": "hwcard"}
        with self.assertRaises(hc.Stop) as e:
            hc.put_discs(card, state, self.rebuilt(), self.said.append)
        self.assertIn("a kit folder is on the card (KIT1222): no disc is copied", str(e.exception))
        self.nothing_put_on()

    def test_a_restored_folder_that_holds_the_kits_disc_is_not_taken_for_off(self):
        make_card(self.root)
        disc(os.path.join(self.root, "AetherOnlineGames"), "Saturn Bomberman (Aether)", "old")   # as long as "kit"
        install_kit(self.root, make_kit(self.kit))
        tool, man = hc.load_kit_tool(self.kit)
        card = hc.Card(self.root, say=self.said.append)
        snapshot = hc.kit_snapshot(card, tool, man)
        shutil.rmtree(os.path.join(self.root, "aether", "KIT1222", "old", "Saturn Bomberman (Aether)"))
        from pathlib import Path
        tool.undo(Path(self.root))
        disc(os.path.join(self.root, "AetherOnlineGames"), "Saturn Bomberman (Aether)", "kit")
        self.assertIn("/AetherOnlineGames/Saturn Bomberman (Aether) holds the kit's disc",
                      hc.kit_problems(card, snapshot, man))

    def test_a_disc_folder_that_is_not_the_kits_is_not_given_to_the_kits_undo(self):
        self.with_kit()
        put(os.path.join(self.root, "AetherOnlineGames", "Burning Rangers (Aether)", "MINE.TXT"), b"not the kit's")
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit), 1)
        self.assertIn("MINE.TXT is not the kit's file", self.said[-1])
        self.assertEqual(snap(self.root, mtimes=True), before)

    def test_a_kit_disc_that_was_launched_holds_the_launchers_descriptors_and_still_comes_off(self):
        """LAUNCHER.BIN writes out.desc (out1..out9.desc for a lid swap) into a game's folder at every launch."""
        self.with_kit()
        for n in ("out.desc", "out1.desc", "OUT9.DESC"):
            put(os.path.join(self.root, "AetherOnlineGames", "Burning Rangers (Aether)", n), b"a launch descriptor")
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit), 0, self.text())
        self.assertEqual(snap(self.root), dict(self.clean, **{os.path.join("aether", "DEBUG.INI"): (hc.DEBUG_TEXT, 0)}))
        t = self.text()
        for n in ("out.desc", "out1.desc", "OUT9.DESC"):
            self.assertIn("/AetherOnlineGames/Burning Rangers (Aether)/%s: the launcher's own file, not the kit's; it "
                          "goes with the kit's folder" % n, t)

    def test_another_unknown_file_beside_a_launchers_descriptor_still_refuses(self):
        self.with_kit()
        for n in ("out.desc", "out10.desc", "outx.desc"):
            put(os.path.join(self.root, "AetherOnlineGames", "Burning Rangers (Aether)", n), b"x")
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit), 1)
        self.assertIn("out10.desc is not the kit's file", self.said[-1])
        self.assertEqual(snap(self.root, mtimes=True), before)

    def test_a_journal_that_points_out_of_the_kit_is_refused_and_the_saves_stay(self):
        for key, bad in (("moved", "../../SAVES"), ("added", "../aether/SAVES"), ("index", "../SAVES/BRAM"),
                         ("absent", "SETTINGS.INI")):
            shutil.rmtree(self.root, True)
            shutil.rmtree(self.kit, True)
            self.with_kit()
            jp = os.path.join(self.root, "aether", "KIT1222", "JOURNAL.json")
            j = json.loads(rd(jp).decode())
            j[key].append(bad)
            put(jp, json.dumps(j).encode())
            before = snap(self.root, mtimes=True)
            self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit), 1, key)
            self.assertIn("nothing undone", self.said[-1])
            self.assertEqual(snap(self.root, mtimes=True), before)

    def test_a_one_disc_test_build_and_an_unknown_kit_are_named_not_touched(self):
        self.with_kit()
        put(os.path.join(self.root, "aether", "KIT1222V", "JOURNAL.json"), b'{"name": "D"}')
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit), 1)
        self.assertIn("run swap.py undo from its folder first", self.said[-1])
        shutil.rmtree(os.path.join(self.root, "aether", "KIT1222V"))
        os.rename(os.path.join(self.root, "aether", "KIT1222"), os.path.join(self.root, "aether", "KIT1222C"))
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit), 1)
        self.assertIn("the kit /aether/KIT1222C is on the card: give --kit-undo", self.said[-1])
        self.assertEqual(snap(self.root, mtimes=True), before)

    def test_a_folder_that_is_not_a_kits_is_refused_as_kit_tool(self):
        self.with_kit()
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.tmp), 1)
        self.assertIn("is not a kit's folder", self.said[-1])

    @unittest.skipUnless(os.environ.get("HWCARD_KIT_DIR"), "set HWCARD_KIT_DIR to a real kit's folder to run it")
    def test_a_real_kits_own_tool_takes_its_journal_off_a_fake_card(self):
        real = os.environ["HWCARD_KIT_DIR"]
        tool, man = hc.load_kit_tool(real)
        make_card(self.root)
        clean = snap(self.root)
        games = sorted(tool.IDS)[:2]
        fake = os.path.join(self.tmp, "fakekit", "card", "AetherOnlineGames")
        b = os.path.join(self.root, "aether", tool.BACK)
        j = {"made": "x", "moved": [], "added": list(games), "index": [], "absent": []}
        for n in tool.INDEX:
            p = os.path.join(self.root, "aether", n)
            if os.path.isfile(p):
                put(os.path.join(b, "index", n), rd(p))
                j["index"].append(n)
                put(p, b"the kit's " + n.encode())
            else:
                j["absent"].append(n)
                put(p, b"the kit's own")
        os.makedirs(os.path.join(b, "old"))
        fake_man = {}
        for n in games:
            disc(fake, n, "kit")
            shutil.copytree(os.path.join(fake, n), os.path.join(self.root, "AetherOnlineGames", n))
            for rel in hc.tree_sizes(os.path.join(fake, n)):
                fake_man["AetherOnlineGames/%s/%s" % (n, rel)] = hc.md5_file(os.path.join(fake, n, rel))
        put(os.path.join(b, "JOURNAL.json"), json.dumps(j).encode())
        with mock.patch.object(hc, "load_kit_tool", lambda folder: (tool, fake_man)):
            self.assertEqual(self.run_tool("trip1", "--kit-undo", real), 0, self.text())
        after = snap(self.root)
        del after[os.path.join("aether", "DEBUG.INI")]
        self.assertEqual(after, clean)


class Discs(Case):
    def setUp(self):
        Case.setUp(self)
        make_card(self.root, strays=True)
        self.clean = snap(self.root)

    def test_discs_go_on_md5_read_back_a_different_one_is_set_aside_and_recorded(self):
        self.assertEqual(self.run_tool("trip1", "--discs", self.rebuilt()), 1)      # not in the list yet
        d = self.state_data()["discs"]
        self.assertEqual({n: (r["action"], r["done"]) for n, r in d.items()},
                         {"Saturn Bomberman (Aether)": ("replaced", True), "Guardian Heroes (Aether)": ("added", True)})
        for n, rec in d.items():
            self.assertEqual(hc.tree_md5(os.path.join(self.root, "AetherOnlineGames", n)), rec["files"])
            self.assertEqual(hc.tree_md5(os.path.join(self.src, n)), rec["files"])
        self.assertEqual(os.listdir(os.path.join(self.root, "aether", "HWVISIT", "old")), ["Saturn Bomberman (Aether)"])
        self.assertIn("disc Guardian Heroes (Aether): on the card, 3 files, md5 read back", self.said)
        self.card_save()
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 0)
        self.assertEqual(self.said[-1], "READY")

    def test_trip1_twice_does_not_stack_backups_or_copy_again(self):
        self.run_tool("trip1", "--discs", self.rebuilt())
        first, card = self.state_data()["discs"], snap(self.root, mtimes=True)
        self.run_tool("trip1", "--discs", self.src)
        self.assertEqual(self.state_data()["discs"], first)
        self.assertEqual(snap(self.root, mtimes=True), card)
        self.assertIn("disc Saturn Bomberman (Aether): already on the card, the same files", self.said)
        self.assertEqual([x for x in self.said if x.startswith(("copy ", "move "))], [])

    def test_a_newer_source_replaces_this_tools_copy_and_keeps_the_first_backup(self):
        self.run_tool("trip1", "--discs", self.rebuilt())
        self.run_tool("trip1", "--discs", self.rebuilt(build="rebuilt-2"))
        self.assertIn(b"rebuilt-2", self.read("AetherOnlineGames/Saturn Bomberman (Aether)/Saturn Bomberman (Aether) "
                                              "(Track 01).bin"))
        self.assertIn(b"published", self.read("aether/HWVISIT/old/Saturn Bomberman (Aether)/Saturn Bomberman (Aether)"
                                              " (Track 01).bin"))
        self.assertEqual(self.state_data()["discs"]["Saturn Bomberman (Aether)"]["action"], "replaced")
        self.assertEqual(self.run_tool("undo"), 0)
        self.assertEqual(snap(self.root), self.clean)

    def test_a_folder_changed_by_someone_else_is_never_stacked_over_a_backup(self):
        self.run_tool("trip1", "--discs", self.rebuilt())
        put(os.path.join(self.root, "AetherOnlineGames", "Saturn Bomberman (Aether)", "NEW.TXT"), b"someone else's")
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 1)
        self.assertIn("backups are not stacked", self.said[-1])
        self.assertEqual(snap(self.root, mtimes=True), before)
        self.assertEqual(self.run_tool("undo"), 1)
        self.assertIn("is not what this tool copied any more: left alone", self.said[-1])
        self.assertTrue(self.has("AetherOnlineGames/Saturn Bomberman (Aether)/NEW.TXT"))
        self.assertTrue(self.has("aether/HWVISIT/old/Saturn Bomberman (Aether)"))

    def test_a_copy_that_does_not_read_back_is_not_ready_and_can_be_undone(self):
        real = shutil.copytree

        def bad_copy(src, dst, *a, **k):
            real(src, dst, *a, **k)
            if "Guardian" in dst:
                name = [n for n in os.listdir(dst) if "Track 01" in n][0]
                with open(os.path.join(dst, name), "r+b") as f:
                    f.write(b"X")
        with mock.patch("shutil.copytree", bad_copy):
            self.assertEqual(self.run_tool("trip1", "--discs", self.rebuilt()), 1)
        self.assertIn("NOT READY: disc Guardian Heroes (Aether) does not read back", self.said[-1])
        self.assertFalse(self.has("aether/DEBUG.INI"))
        self.assertEqual(self.state_data()["discs"]["Guardian Heroes (Aether)"]["done"], False)
        self.assertEqual(self.run_tool("undo"), 0)
        self.assertEqual(snap(self.root), self.clean)

    def test_a_run_stopped_between_the_record_and_the_move_loses_nothing(self):
        real = hc.Card.rename

        def stop(card, old, new):
            raise hc.Stop("the PC was switched off here")
        with mock.patch.object(hc.Card, "rename", stop):
            self.assertEqual(self.run_tool("trip1", "--discs", self.rebuilt(["Saturn Bomberman (Aether)"])), 1)
        self.assertEqual(snap(self.root), self.clean)
        self.assertEqual(self.state_data()["discs"]["Saturn Bomberman (Aether)"], dict(
            self.state_data()["discs"]["Saturn Bomberman (Aether)"], action="replaced", done=False))
        self.assertEqual(self.run_tool("undo"), 0)                                  # the card's own folder stays
        self.assertEqual(snap(self.root), self.clean)
        self.assertEqual(real, hc.Card.rename)
        with mock.patch.object(hc.Card, "rename", stop):
            self.run_tool("trip1", "--discs", self.src)
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 1)            # the next run moves it, not
        self.assertIn(b"published", self.read("aether/HWVISIT/old/Saturn Bomberman (Aether)/Saturn Bomberman (Aether)"
                                              " (Track 01).bin"))                   # deletes it
        self.assertIn("1 disc(s) this tool put on are not yet in the card's online list (Saturn Bomberman (Aether))",
                      self.said[-1])                # its line is the older disc's: written before this one went on
        self.assertEqual(self.run_tool("trip1", "--discs", self.src, "--lists-saved"), 0)
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 1)
        self.card_save()                            # the same lines, written anew
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 0)
        self.assertEqual(self.run_tool("undo"), 0)
        self.assertEqual(snap(self.root), self.clean)

    def test_a_source_that_is_not_what_its_manifest_names_copies_nothing(self):
        self.rebuilt()
        man = {"AetherOnlineGames/%s/%s" % (n, rel): m for n in os.listdir(self.src)
               for rel, m in hc.tree_md5(os.path.join(self.src, n)).items()}
        put(os.path.join(self.src, "MANIFEST.json"), json.dumps(man).encode())
        self.assertEqual(self.run_tool("trip1", "--discs", self.src, "--dry-run"), 0)
        self.assertNotIn("no MANIFEST.json", self.text())
        put(os.path.join(self.src, "Guardian Heroes (Aether)", "Guardian Heroes (Aether) (Track 02).bin"), b"damaged")
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 1)
        self.assertIn("is not the file its MANIFEST.json names: nothing copied", self.said[-1])
        self.assertEqual(snap(self.root), self.clean)

    def test_a_source_without_discs_with_a_save_or_too_big_for_the_card_is_refused(self):
        os.makedirs(self.src)
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 1)
        self.assertIn("holds no disc folder", self.said[-1])
        self.rebuilt()
        put(os.path.join(self.src, "Guardian Heroes (Aether)", "GAME.BUP"), b"a save")
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 1)
        self.assertIn("holds a save file: refused", self.said[-1])
        self.rebuilt()
        with mock.patch.object(hc.Card, "free", lambda card: 1000):
            self.assertEqual(self.run_tool("trip1", "--discs", self.src), 1)
        self.assertIn("not enough free space", self.said[-1])
        self.assertEqual(snap(self.root), self.clean)

    def test_a_source_laid_out_as_a_card_is_read_from_its_online_folder(self):
        disc(os.path.join(self.src, "AetherOnlineGames"), "Guardian Heroes (Aether)", "rebuilt")
        self.run_tool("trip1", "--discs", self.src)
        self.assertTrue(self.has("AetherOnlineGames/Guardian Heroes (Aether)/Guardian Heroes (Aether).cue"))

    def test_undo_puts_the_card_back_byte_for_byte(self):
        shutil.rmtree(self.root)
        make_card(self.root, debug=b"left over\n", strays=True)
        clean = snap(self.root)
        self.run_tool("trip1", "--discs", self.rebuilt())
        self.assertNotEqual(snap(self.root), clean)
        self.card_save()                            # the list now names a disc that the undo takes off again
        listed = self.read("aether/ONLINE.IDX")
        self.assertEqual(self.run_tool("undo"), 0)
        self.assertEqual(self.said[-1], "DONE")
        self.assertIn("a Card Manager 'Save changes' IS NEEDED on this card: in ONLINE.IDX but not on the card: "
                      "AetherOnlineGames/Guardian Heroes (Aether)", self.said)
        self.assertEqual(self.read("aether/ONLINE.IDX"), listed)                    # said, not rewritten
        write_idx(self.root, GAMES)
        self.assertEqual(snap(self.root), clean)
        self.assertEqual(self.state_data()["discs"], {})
        self.assertEqual(self.run_tool("undo"), 0)              # and again: nothing more to do, nothing harmed
        self.assertEqual(snap(self.root), clean)

    def test_undo_after_trip2_still_takes_the_discs_off(self):
        self.run_tool("trip1", "--discs", self.rebuilt())
        self.assertEqual(self.run_tool("trip2"), 0)
        self.assertTrue(any(x.startswith("still set aside in /aether/HWVISIT/old") for x in self.said))
        self.assertTrue(self.has("AetherOnlineGames/Guardian Heroes (Aether)"))     # trip 2 leaves the discs on
        self.assertEqual(self.run_tool("undo"), 0)
        self.assertEqual(snap(self.root), self.clean)

    def test_a_state_file_that_names_a_path_is_refused(self):
        self.run_tool("trip1", "--discs", self.rebuilt())
        p = os.path.join(self.state, "hwcard-main.json")
        data = json.loads(rd(p).decode())
        data["discs"]["../../SAVES"] = {"action": "added", "done": False, "files": {}}
        put(p, json.dumps(data).encode())
        saves = saves_of(self.root)
        self.assertEqual(self.run_tool("undo"), 1)
        self.assertIn("is not a disc folder's name: nothing removed", self.said[-1])
        self.assertEqual(saves_of(self.root), saves)


class Launched(Case):
    """A disc this tool put on is launched in the session: the launcher leaves its descriptors in the folder."""

    def ready(self):
        make_card(self.root)
        put(os.path.join(self.root, "AetherOnlineGames", "Saturn Bomberman (Aether)", "out.desc"), b"of the old disc")
        self.before = snap(self.root)
        self.assertEqual(self.run_tool("trip1", "--discs", self.rebuilt()), 1)
        self.card_save()
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 0, self.text())
        for n in ("Saturn Bomberman (Aether)", "Guardian Heroes (Aether)"):
            put(os.path.join(self.root, "AetherOnlineGames", n, "out.desc"), b"written at the launch of " + n.encode())
        put(os.path.join(self.root, "AetherOnlineGames", "Guardian Heroes (Aether)", "out2.desc"), b"lid swap")

    def test_card_in_again_after_a_launch_still_sees_its_discs_whole(self):
        self.ready()
        self.assertEqual(self.run_tool("trip1", "--discs", self.src), 0, self.text())
        self.assertIn("disc Guardian Heroes (Aether): already on the card, the same files", self.said)

    def test_undo_takes_a_launched_disc_off_with_its_descriptors_and_the_old_folder_keeps_its_own(self):
        self.ready()
        self.assertEqual(self.run_tool("undo"), 0, self.text())
        t = self.text()
        self.assertIn("/AetherOnlineGames/Guardian Heroes (Aether)/out2.desc: the launcher's own file; it goes with "
                      "this tool's disc", t)
        self.assertFalse(self.has("AetherOnlineGames/Guardian Heroes (Aether)"))
        self.assertEqual(self.read("AetherOnlineGames/Saturn Bomberman (Aether)/out.desc"), b"of the old disc")
        self.card_save()
        self.assertEqual({k: v for k, v in snap(self.root).items() if not k.endswith("ONLINE.IDX")},
                         {k: v for k, v in self.before.items() if not k.endswith("ONLINE.IDX")})

    def test_another_file_added_to_a_disc_of_this_tool_is_still_left_alone(self):
        self.ready()
        put(os.path.join(self.root, "AetherOnlineGames", "Guardian Heroes (Aether)", "MINE.TXT"), b"someone's")
        self.assertEqual(self.run_tool("undo"), 1)
        self.assertIn("is not what this tool copied any more: left alone", self.text())
        self.assertTrue(self.has("AetherOnlineGames/Guardian Heroes (Aether)/MINE.TXT"))


class SourceDescriptors(Case):
    def test_a_launchers_descriptor_left_in_a_source_folder_never_goes_on_a_card(self):
        make_card(self.root)
        src = self.rebuilt()
        for n in os.listdir(src):
            put(os.path.join(src, n, "out.desc"), b"a launch descriptor, not part of the disc")
        self.assertEqual(self.run_tool("trip1", "--discs", src), 1)           # the lists are not written yet
        for n in os.listdir(src):
            self.assertTrue(self.has("AetherOnlineGames/%s/%s.cue" % (n, n)), n)
            self.assertFalse(self.has("AetherOnlineGames/%s/out.desc" % n), n)
        self.assertIn("on the card, 3 files, md5 read back", self.text())
        self.assertEqual(self.run_tool("trip1", "--discs", src), 1)           # again: already there, nothing copied
        self.assertIn("already on the card, the same files", self.text())
        self.assertEqual(self.run_tool("undo"), 0)
        self.assertFalse(self.has("aether/HWVISIT"))


class DryRun(Case):
    def test_a_dry_run_of_every_command_says_what_it_would_do_and_changes_nothing(self):
        make_card(self.root, debug=b"left over\n", strays=True)
        install_kit(self.root, make_kit(self.kit))
        before = snap(self.root, mtimes=True)
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.rebuilt(), "--dry-run"), 0)
        self.assertEqual(self.said[-1], "DRY RUN: nothing was changed")
        for line in ("would: run the kit's own undo for /aether/KIT1222, then verify that it is off",
                     "would: move /AetherOnlineGames/Saturn Bomberman (Aether) to /aether/HWVISIT/old/Saturn Bomberman "
                     "(Aether)",
                     "would: copy Guardian Heroes (Aether) to /AetherOnlineGames/Guardian Heroes (Aether)",
                     "would: write /aether/DEBUG.INI (%d B)" % len(hc.DEBUG_TEXT)):
            self.assertIn(line, self.said)
        self.assertEqual(snap(self.root, mtimes=True), before)
        self.assertFalse(os.path.exists(self.state))
        self.assertEqual(self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.src), 1)   # now for real
        real = snap(self.root, mtimes=True)
        state = rd(os.path.join(self.state, "hwcard-main.json"))
        self.assertEqual(self.run_tool("trip2", "--dry-run"), 0)
        self.assertIn("would: write /aether/DEBUG.INI (10 B)", self.said)
        self.assertEqual(self.run_tool("undo", "--dry-run"), 0)
        self.assertIn("would: remove the folder /AetherOnlineGames/Guardian Heroes (Aether)", self.said)
        self.assertIn("would: move /aether/HWVISIT/old/Saturn Bomberman (Aether) to /AetherOnlineGames/Saturn "
                      "Bomberman (Aether)", self.said)
        self.assertEqual(self.said[-1], "DRY RUN: nothing was changed")
        self.assertEqual(snap(self.root, mtimes=True), real)
        self.assertEqual(rd(os.path.join(self.state, "hwcard-main.json")), state)

    def test_a_dry_run_still_refuses_the_wrong_card(self):
        make_card(self.root)
        self.assertEqual(self.run_tool("trip1", "--dry-run", label="SAROO"), 1)
        self.assertTrue(self.said[-1].startswith("NOT READY"))


class Saves(Case):
    def test_the_guard_refuses_every_way_into_a_save_folder(self):
        make_card(self.root)
        card = hc.Card(self.root, say=self.said.append)
        saves = saves_of(self.root)
        for rel in ("SAVES", "saves/BRAM", "SAVES/BRAM/T-100/GAME_01.BUP", "satiator-saves", "Satiator-Saves-old/T-9",
                    "aether/SAVES", "aether/saves/MK-81214[UT]", "AetherOnlineGames/../SAVES/BRAM",
                    "aether/KIT1222/../SAVES", "aether\\SAVES\\x", "./aether/./SAVES"):
            for act in (card.path, card.read, card.names, card.is_dir, card.exists, card.remove_tree, card.remove_file,
                        card.sizes, card.tree_md5, lambda r: card.write(r, b"x"), lambda r: card.rename(r, "aether/X"),
                        lambda r: card.rename("aether/TERMS.TXT", r), lambda r: card.copy_in(self.tmp, r)):
                with self.assertRaises(hc.Stop, msg=rel):
                    act(rel)
        for rel in ("..", "aether/../..", "C:/x", "aether/../../other"):
            with self.assertRaises(hc.Stop, msg=rel):
                card.path(rel)
        self.assertEqual(saves_of(self.root), saves)
        self.assertEqual(card.path("aether/SAVES.TXT"), os.path.join(self.root, "aether", "SAVES.TXT"))
        self.assertEqual(self.said, [])

    def test_no_command_opens_lists_or_changes_anything_under_a_save_folder(self):
        make_card(self.root, debug=b"left over\n", strays=True)
        install_kit(self.root, make_kit(self.kit))
        saves = saves_of(self.root)
        self.rebuilt()
        with Spy() as spy:
            codes = [self.run_tool("look"),
                     self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.src, "--dry-run"),
                     self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.src),
                     self.run_tool("trip1", "--kit-undo", self.kit, "--discs", self.src),
                     self.run_tool("trip2", "--dry-run"), self.run_tool("trip2"), self.run_tool("look"),
                     self.run_tool("undo", "--dry-run"), self.run_tool("undo")]
        self.assertEqual(codes, [0, 0, 1, 1, 0, 0, 0, 0, 0])
        self.assertGreater(len(spy.seen), 100)                  # the spy did see the tool at work
        self.assertTrue(any(p.endswith("DEBUG.INI") for p in spy.seen))
        self.assertEqual(spy.in_saves(self.root), [])
        self.assertEqual(saves_of(self.root), saves)            # byte for byte, with every file's and folder's time

    def test_the_spy_would_see_a_save_being_read(self):
        make_card(self.root)
        with Spy() as spy:
            os.listdir(os.path.join(self.root, "aether", "SAVES"))
            open(os.path.join(self.root, "SAVES", "BRAM", "T-100", "GAME_01.BUP"), "rb").close()
        self.assertEqual(len(spy.in_saves(self.root)), 2)


class CommandLine(Case):
    def test_the_last_line_and_the_exit_code_go_together(self):
        make_card(self.root)
        self.assertEqual((self.run_tool("trip1"), self.said[-1]), (0, "READY"))
        self.assertEqual((self.run_tool("trip2"), self.said[-1]), (0, "DONE"))
        self.assertEqual((self.run_tool("undo"), self.said[-1]), (0, "DONE"))
        self.assertEqual(self.run_tool("trip1", label="X"), 1)
        self.assertTrue(self.said[-1].startswith("NOT READY: "))
        self.assertEqual(self.run_tool("trip2", label="X"), 1)
        self.assertTrue(self.said[-1].startswith("NOT DONE: "))

    def test_wrong_arguments_exit_2(self):
        make_card(self.root)
        for args in (["trip1", self.root], ["trip2", self.root, "--card", "main"],
                     ["trip2", self.root, "--card", "main", "--state", self.state, "--discs", self.tmp],
                     ["look", self.root, "--discs", self.tmp], ["wipe", self.root]):
            with self.assertRaises(SystemExit) as e, mock.patch("sys.stderr"):
                hc.run(args, volume=lambda r: ("AETHER", "1"))
            self.assertEqual(e.exception.code, 2)

    def test_a_root_that_is_not_there_is_not_ready(self):
        self.assertEqual(self.run_tool("trip1"), 1)
        self.assertIn("is not there", self.said[-1])

    def test_the_state_file_is_plain_json_with_lf_and_a_log(self):
        make_card(self.root)
        self.run_tool("trip1")
        raw = rd(os.path.join(self.state, "hwcard-main.json"))
        self.assertNotIn(b"\r", raw)
        d = json.loads(raw.decode("utf-8"))
        self.assertEqual((d["tool"], d["card"], d["label"], d["serial"]), ("hwcard", "main", "AETHER", "1234ABCD"))
        self.assertTrue(d["trip1"]["ready"])
        self.assertTrue(any("DEBUG.INI: on" in x for x in d["log"]))
        self.assertEqual(os.listdir(self.state), ["hwcard-main.json"])


if __name__ == "__main__":
    unittest.main()
