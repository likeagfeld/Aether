"""hwsession.py against fake card folders and fake commands: nothing here touches a card, a DreamPi or the network."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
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
        games = [{"id": "00000001"}]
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
        self.assertEqual(self.ran[-1][2], "trip2")
        self.assertEqual(self.read("autoboot.iso"), b"the card's menu")

    def test_a_trip1_that_is_not_ready_is_said_so(self):
        self.rc["trip1"] = (1, "NOT READY")
        self.answers = ["y"]
        self.assertEqual(self.s.card_in(self.card, "main"), 1)
        self.assertIn("NOT READY", self.said[-1])


class Pis(Case):
    def test_each_login_is_shown_and_not_run_without_a_yes(self):
        self.answers = ["n", ""]
        self.assertEqual(self.s.pi("on"), 1)
        self.assertEqual(self.ran, [])
        self.assertEqual(len([x for x in self.said if "ssh -p 1 user@" in x and "hwswitch.sh on" in x]), 2)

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
                {"id": "00000001", "active": "on"}, {"id": "00000001", "active": "off"}, {"id": "00000002"}]}).encode())
        self.assertIn("leaves it off", self.s.plans_bad())


if __name__ == "__main__":
    unittest.main()
