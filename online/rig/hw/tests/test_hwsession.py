"""hwsession.py against fake card folders and fake commands: nothing here touches a card, a DreamPi or the network."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import hwsession as hs


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def md5(data):
    return hashlib.md5(data).hexdigest()


class Case(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="hwsession-")
        self.addCleanup(shutil.rmtree, self.t, True)
        t = self.t
        self.card = os.path.join(t, "card")
        put(os.path.join(self.card, "autoboot.iso"), b"the card's menu")
        put(os.path.join(self.card, "aether", "LAUNCHER.BIN"), b"the card's launcher")
        put(os.path.join(t, "menu", "autoboot.iso"), b"our menu")
        put(os.path.join(t, "menu", "LAUNCHER.BIN"), b"our launcher")
        for n, body, track in (("One (Aether)", b"one", "Track 1"), ("Two (Aether)", b"two", "Track 01")):
            put(os.path.join(t, "discs", n, "%s (%s).bin" % (n, track)), body)
        put(os.path.join(t, "discs.txt"),
            ("%s  One (Aether)\n%s  Two (Aether)\n" % (md5(b"one"), md5(b"two"))).encode())
        games = [{"id": "00000001", "mode": "adaptive"}]
        for n, first in (("a", True), ("b", False)):
            put(os.path.join(t, "plan-%s.json" % n),
                json.dumps({"peer": "X", "first_host": first, "games": games}).encode())
        self.cfg = {"run": os.path.join(t, "run"), "discs": os.path.join(t, "discs"), "expect": 2,
                    "discs_md5": os.path.join(t, "discs.txt"), "menu": os.path.join(t, "menu"), "kit": {},
                    "helper": os.path.join(t, "h.py"), "helper_md5": "0", "stage": os.path.join(t, "stage"),
                    "tables": os.path.join(t, "tables"),
                    "pis": [{"name": "A", "ssh": ["-p", "1", "user@a.test"], "page": "http://a.test:7926",
                             "plan": os.path.join(t, "plan-a.json")},
                            {"name": "B", "ssh": ["-p", "1", "user@b.test"], "page": "http://b.test:7926",
                             "plan": os.path.join(t, "plan-b.json")}]}
        self.said, self.ran, self.answers, self.rc = [], [], [], {}
        self.s = hs.Session(self.cfg, say=self.said.append, ask=lambda q: self.answers.pop(0) if self.answers else "",
                            run=self.fake_run)

    def fake_run(self, words, **kw):
        self.ran.append(list(words))
        key = next((k for k in self.rc if k in " ".join(words)), None)
        return self.rc.get(key, (0, ""))

    def read(self, *rel):
        with open(os.path.join(self.card, *rel), "rb") as f:
            return f.read()

    def text(self):
        return "\n".join(self.said)


class Menu(Case):
    def test_the_cards_own_menu_is_kept_then_ours_goes_on_and_card_out_puts_it_back(self):
        self.assertEqual(self.s.menu_swap(self.card, "main", self.cfg["menu"]), "")
        self.assertEqual((self.read("autoboot.iso"), self.read("aether", "LAUNCHER.BIN")),
                         (b"our menu", b"our launcher"))
        with open(os.path.join(self.cfg["run"], "menu-main", "autoboot.iso"), "rb") as f:
            self.assertEqual(f.read(), b"the card's menu")
        self.assertEqual(self.s.menu_swap(self.card, "main", self.cfg["menu"]), "")      # again: nothing kept twice
        with open(os.path.join(self.cfg["run"], "menu-main", "autoboot.iso"), "rb") as f:
            self.assertEqual(f.read(), b"the card's menu")
        self.assertEqual(self.s.menu_back(self.card, "main"), "")
        self.assertEqual((self.read("autoboot.iso"), self.read("aether", "LAUNCHER.BIN")),
                         (b"the card's menu", b"the card's launcher"))
        self.assertEqual(self.s.menu_back(self.card, "main"), "")                        # nothing left to put back

    def test_a_missing_file_of_ours_or_of_the_card_writes_nothing(self):
        os.remove(os.path.join(self.cfg["menu"], "LAUNCHER.BIN"))
        self.assertIn("nothing was written", self.s.menu_swap(self.card, "main", self.cfg["menu"]))
        put(os.path.join(self.cfg["menu"], "LAUNCHER.BIN"), b"our launcher")
        os.remove(os.path.join(self.card, "aether", "LAUNCHER.BIN"))
        self.assertIn("nothing was written", self.s.menu_swap(self.card, "main", self.cfg["menu"]))
        self.assertEqual(self.read("autoboot.iso"), b"the card's menu")

    def test_a_kept_file_that_changed_is_not_put_on_the_card(self):
        self.s.menu_swap(self.card, "main", self.cfg["menu"])
        put(os.path.join(self.cfg["run"], "menu-main", "autoboot.iso"), b"something else")
        self.assertIn("left as it is", self.s.menu_back(self.card, "main"))
        self.assertEqual(self.read("autoboot.iso"), b"our menu")


class Cards(Case):
    def test_card_in_looks_first_and_writes_nothing_without_a_yes(self):
        self.assertEqual(self.s.card_in(self.card, "main"), 1)
        self.assertEqual([w[2] for w in self.ran], ["look"])
        self.assertEqual(self.read("autoboot.iso"), b"the card's menu")

    def test_card_in_stops_before_the_menu_while_a_kit_folder_is_on_the_card(self):
        os.makedirs(os.path.join(self.card, "aether", "KIT1222"))
        self.answers = ["y"]
        self.assertEqual(self.s.card_in(self.card, "main"), 1)
        self.assertIn("the test kit is not off this card", self.text())
        self.assertEqual(self.read("autoboot.iso"), b"the card's menu")

    def test_card_in_runs_trip1_with_the_discs_then_the_menu_and_card_out_reverses(self):
        self.cfg["kit"] = {"main": "KITDIR"}
        self.answers = ["y"]
        self.assertEqual(self.s.card_in(self.card, "main"), 0)
        trip = self.ran[1]
        self.assertEqual(trip[2:6], ["trip1", self.card, "--card", "main"])
        self.assertIn("--discs", trip)
        self.assertEqual(trip[trip.index("--kit-undo") + 1], "KITDIR")
        self.assertEqual(self.read("autoboot.iso"), b"our menu")
        self.assertEqual(self.s.card_out(self.card, "main"), 0)
        self.assertEqual([w[2] for w in self.ran[-3:]], ["trip2", "undo", "look"])
        self.assertEqual(self.read("autoboot.iso"), b"the card's menu")

    def test_a_trip1_that_is_not_ready_is_said_so(self):
        self.rc["trip1"] = (1, "NOT READY")
        self.answers = ["y"]
        self.assertEqual(self.s.card_in(self.card, "main"), 1)
        self.assertIn("NOT READY", self.said[-1])


class Pis(Case):
    def test_each_login_is_shown_and_not_run_without_a_yes(self):
        self.answers = ["n", ""]
        self.assertEqual(self.s.pi("look"), 1)
        self.assertEqual(self.ran, [])
        self.assertEqual(len([x for x in self.said if "ssh -p 1 user@" in x and "hwswitch.sh look" in x]), 2)

    def test_a_yes_runs_one_login_for_that_dreampi_only(self):
        self.answers = ["y", "n"]
        self.s.pi("off")
        self.assertEqual(len(self.ran), 1)
        self.assertIn("user@a.test", self.ran[0][2])
        self.assertIn("hwswitch.sh off --out", self.ran[0][2])
        self.assertNotIn("even-if-not-idle", self.text())


class Preflight(Case):
    def test_the_discs_are_checked_against_the_table(self):
        self.assertEqual(self.s.discs_bad(), ([], 2))
        put(os.path.join(self.cfg["discs"], "Two (Aether)", "Two (Aether) (Track 01).bin"), b"other")
        self.assertEqual(self.s.discs_bad()[0], ["Two (Aether): Track 01 differs from the table"])
        shutil.rmtree(os.path.join(self.cfg["discs"], "Two (Aether)"))
        self.assertEqual(len(self.s.discs_bad()[0]), 2)

    def test_the_plans_must_agree_and_end_with_turn_taking_on(self):
        self.assertEqual(self.s.plans_bad(), "")
        for n, first in (("a", True), ("b", False)):
            put(os.path.join(self.t, "plan-%s.json" % n), json.dumps({"peer": "X", "first_host": first, "games": [
                {"id": "00000001", "active": "on", "mode": "edge"}, {"id": "00000001", "active": "off", "mode": "edge"},
                {"id": "00000002", "mode": "adaptive"}]}).encode())
        self.assertIn("leaves it off", self.s.plans_bad())
        for n, first in (("a", True), ("b", False)):
            put(os.path.join(self.t, "plan-%s.json" % n), json.dumps({"peer": "X", "first_host": first, "games": [
                {"id": "00000009"}]}).encode())
        self.assertIn("names no delay mode", self.s.plans_bad())


if __name__ == "__main__":
    unittest.main()


class Names(Case):
    def test_the_players_names_come_from_the_look_and_on_is_not_run_without_them(self):
        self.answers = ["y", "y"]
        self.assertEqual(self.s.pi("on"), 1)
        self.assertEqual(self.ran, [])
        self.assertIn("names are not known yet", self.text())
        self.rc["a.test"] = (0, "hwswitch: look\n  player: ALFA ONE\nhwswitch: DreamPi now: idle\n")
        self.rc["b.test"] = (0, "  player: BRAVO\n")
        self.answers = ["y", "y"]
        self.assertEqual(self.s.pi("look"), 0)
        self.answers = ["y", "y"]
        self.ran = []
        self.assertEqual(self.s.pi("on"), 0)
        line = self.ran[0][2]
        self.assertIn("cat > plan.json && sudo bash hwswitch.sh on", line)
        self.assertIn("plan-A.named.json'", line)
        with open(os.path.join(self.cfg["run"], "plan-A.named.json")) as f:
            self.assertEqual(json.load(f)["peer"], "BRAVO")
        with open(os.path.join(self.cfg["run"], "plan-B.named.json")) as f:
            self.assertEqual(json.load(f)["peer"], "ALFA ONE")

    def test_two_helpers_with_the_same_name_do_not_get_a_plan(self):
        self.rc["user@"] = (0, "  player: SAME\n")
        self.answers = ["y", "y", "y", "y"]
        self.s.pi("look")
        self.assertEqual(self.s.pi("on"), 1)


class WholeCard(unittest.TestCase):
    """card-in then card-out with the real card tool on a fake card folder: the card ends byte for byte as it came."""

    def test_after_card_out_the_card_is_as_it_came_with_its_own_discs_lists_and_menu(self):
        import test_hwcard as th
        t = tempfile.mkdtemp(prefix="hwsession-")
        self.addCleanup(shutil.rmtree, t, True)
        card = th.make_card(os.path.join(t, "card"))
        put(os.path.join(card, "aether", "SAVES", "one.bup"), b"a save")
        for n in ("Saturn Bomberman (Aether)", "Guardian Heroes (Aether)"):
            th.disc(os.path.join(t, "discs"), n, "rebuilt")
            put(os.path.join(t, "discs", n, "out.desc"), b"a launch descriptor left in the source")
        put(os.path.join(t, "menu", "autoboot.iso"), b"our menu")
        put(os.path.join(t, "menu", "LAUNCHER.BIN"), b"our launcher")
        step = ("import sys, os; sys.path[:0] = [%r, %r]; import test_hwcard as t, hwcard as h; r = sys.argv[1]; "
                "t.write_idx(r, h.disc_folders(h.Card(r))); os.utime(os.path.join(r, 'aether', 'ONLINE.IDX'), None)"
                % (HERE, os.path.dirname(HERE)))
        cfg = {"run": os.path.join(t, "run"), "discs": os.path.join(t, "discs"), "menu": os.path.join(t, "menu"),
               "kit": {}, "card_args": ["--rehearse-label", "AETHER"],
               "lists_cmd": [sys.executable, "-c", step, "{root}"]}
        said = []
        s = hs.Session(cfg, say=said.append, ask=lambda q: "y")
        before = th.snap(card)
        self.assertEqual(s.card_in(card, "main"), 0, "\n".join(said))
        self.assertIn("READY", said[-1])
        mid = th.snap(card)
        self.assertNotEqual(mid, before)
        self.assertTrue(os.path.isfile(os.path.join(card, "aether", "DEBUG.INI")))
        self.assertFalse(any(k.endswith("out.desc") for k in mid))
        with open(os.path.join(card, "autoboot.iso"), "rb") as f:
            self.assertEqual(f.read(), b"our menu")
        self.assertEqual(s.card_out(card, "main"), 0, "\n".join(said))
        self.assertEqual(th.snap(card), before)
        self.assertIn("as it was before trip 1", said[-1])


class FinalMd5(Case):
    def session(self, final):
        self.cfg["md5_file"] = os.path.join(self.t, "final.json")
        if final is not None:
            put(self.cfg["md5_file"], json.dumps(final).encode())
        return hs.Session(self.cfg, say=self.said.append, ask=lambda q: "", run=self.fake_run)

    def good(self):
        return {"confirmed": True, "helper": "ABC123", "menu": {"autoboot.iso": md5(b"our menu"),
                "LAUNCHER.BIN": md5(b"our launcher")},
                "discs": {"One (Aether)": md5(b"one"), "Two (Aether)": md5(b"two")}}

    def lines(self, s):
        self.said[:] = []
        put(self.cfg["helper"], b"x")
        os.makedirs(self.cfg["stage"], exist_ok=True)
        s.preflight()
        return "\n".join(self.said)

    def test_the_one_file_decides_the_helper_the_menu_and_the_discs(self):
        s = self.session(self.good())
        self.assertEqual(self.cfg["helper_md5"], "abc123")
        t = self.lines(s)
        self.assertIn("READY     the md5 file is filled in and confirmed", t)
        self.assertIn("READY     the menu to test is there", t)
        self.assertIn("READY     2 discs, each Track 01 as in the table", t)
        self.answers = []
        s.pi("dry")
        self.assertIn("--md5 abc123", self.text())

    def test_not_confirmed_a_missing_file_or_another_md5_is_not_ready(self):
        f = self.good()
        f["confirmed"] = False
        self.assertIn("NOT READY the md5 file is filled in and confirmed (confirmed is not true)",
                      self.lines(self.session(f)))
        f = self.good()
        f["menu"]["LAUNCHER.BIN"] = md5(b"an older launcher")
        f["discs"]["Two (Aether)"] = md5(b"an older disc")
        t = self.lines(self.session(f))
        self.assertIn("NOT READY the menu to test is there", t)
        self.assertIn("NOT READY 2 discs, each Track 01 as in the table (Two (Aether): Track 01 differs", t)
        os.remove(self.cfg["md5_file"])
        self.assertIn("the file is missing", self.lines(self.session(None)))

    def test_a_list_step_that_fails_after_writing_is_still_put_back_and_is_run_again_next_time(self):
        import test_hwcard as th
        t = tempfile.mkdtemp(prefix="hwsession-")
        self.addCleanup(shutil.rmtree, t, True)
        card = th.make_card(os.path.join(t, "card"))
        th.disc(os.path.join(t, "discs"), "Saturn Bomberman (Aether)", "rebuilt")
        step = ("import sys, os; open(os.path.join(sys.argv[1], 'aether', 'ONLINE.IDX'), 'w').write('half\\n'); "
                "open(os.path.join(sys.argv[1], 'aether', 'ONLINE.MAN'), 'w').write('new\\n'); sys.exit(1)")
        cfg = {"run": os.path.join(t, "run"), "discs": os.path.join(t, "discs"), "kit": {},
               "card_args": ["--rehearse-label", "AETHER"], "lists_cmd": [sys.executable, "-c", step, "{root}"]}
        said = []
        s = hs.Session(cfg, say=said.append, ask=lambda q: "y")
        before = th.snap(card)
        self.assertEqual(s.card_in(card, "main"), 1)
        self.assertIn("the list step ended with exit 1", said[-1])
        self.assertFalse(s.lists_done("main"))
        self.assertEqual(s.card_in(card, "main"), 1)            # a second try keeps the first try's copies
        self.assertEqual(s.card_out(card, "main"), 0, "\n".join(said))
        self.assertEqual(th.snap(card), before)


class Read(Case):
    def test_read_takes_every_driver_log_in_the_fetched_tar_and_both_journals(self):
        import io
        import tarfile
        for n in ("A", "B"):
            with tarfile.open(os.path.join(self.cfg["run"], "pi-%s-logs.tar" % n), "w") as t:
                for name in ("./helper.journal.txt", "./hwdrive.jsonl", "hwtest-results/hwdrive-run1.jsonl",
                             "hwtest-results/hwdrive-run2-homepath.jsonl", "hwtest-results/other.txt"):
                    info = tarfile.TarInfo(name)
                    info.size = 2
                    t.addfile(info, io.BytesIO(b"x\n"))
        self.assertEqual(self.s.read(), 0)
        words = self.ran[-1]
        drv = words[words.index("--driver") + 1:words.index("--json")]
        self.assertEqual(sorted(os.path.basename(x) for x in drv),
                         sorted(["hwdrive-run1.jsonl", "hwdrive-run2-homepath.jsonl", "hwdrive.jsonl"] * 2))
        self.assertTrue(words[2].endswith(os.path.join("pi-A", "helper.journal.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.cfg["run"], "pi-A", "other.txt")))

    def test_the_off_login_fetches_the_results_folder_too(self):
        self.answers = ["n", "n"]
        self.s.pi("off")
        self.assertIn("-C $HOME/hwtest-out . -C $HOME/aether-sbhelper hwtest-results", self.text())

    def test_the_off_login_can_put_the_normal_helper_on_the_internet_path_after_the_switch_is_off(self):
        self.cfg["netpath_after_off"] = "internet"
        self.answers = ["n", "n"]
        self.s.pi("off")
        line = next(x for x in self.said if "hwswitch.sh off" in x)
        self.assertIn("-cf - hwnetpath.sh | ssh -p 1 user@a.test 'tar -C aether-sbhelper/hwtest -xf - && sudo bash "
                      "aether-sbhelper/hwtest/hwswitch.sh off --out $HOME/hwtest-out >&2 && sudo bash "
                      "aether-sbhelper/hwtest/hwnetpath.sh internet >&2; tar -cf - ", line)
