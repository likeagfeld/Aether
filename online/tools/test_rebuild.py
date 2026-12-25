"""online/tools/test_rebuild.py -- rebuild.py's parts on made-up discs: the cover and product code check, the match id's
verdict, one disc's failure staying its own, and the table."""
import sys
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mkdisc  # noqa: E402
import rebuild  # noqa: E402
from test_mkdisc_ownboot import Disc  # noqa: E402

IP = (b"SEGA SEGASATURN SEGA ENTERPRISES" + b"MK-81070  V1.000" + b"19970101CD-1/1  " + b"U               ").ljust(256)


class CoverCheck(Disc):
    def discs(self):
        t = self.build("--own-boot")
        t.write_user(0, IP.ljust(2048, b"\0"))
        root = mkdisc.root_of(t)
        ip = mkdisc.find(t, *root, mkdisc.disc_desc(t, root)[0]["ip"])
        t.write_user(ip[2], IP.ljust(2048, b"\0"))
        return t, IP

    def test_a_disc_as_mkdisc_makes_it_passes(self):
        self.assertEqual(rebuild.cover_problems(*self.discs()), [])

    def test_another_product_code_is_found_in_either_ip(self):
        t, ip = self.discs()
        t.write_user(0, ip.replace(b"MK-81070", b"T-99999G").ljust(2048, b"\0"))
        self.assertIn("boot sector", " ".join(rebuild.cover_problems(t, ip)))
        t, ip = self.fresh()
        root = mkdisc.root_of(t)
        at = mkdisc.find(t, *root, mkdisc.disc_desc(t, root)[0]["ip"])[2]
        t.write_user(at, ip.replace(b"U    ", b"J    ").ljust(2048, b"\0"))
        self.assertIn("launched IP", " ".join(rebuild.cover_problems(t, ip)))

    def fresh(self):
        self.build = lambda *a, **k: Disc.build(self, *a, name="again", **k)
        return self.discs()

    def test_a_filled_or_missing_cover_slot_is_found(self):
        t, ip = self.discs()
        cv = mkdisc.find(t, *mkdisc.root_of(t), "COVER.BIN")
        t.write_user(cv[2] + 25, b"\1".ljust(2048, b"\0"))
        self.assertIn("not empty", " ".join(rebuild.cover_problems(t, ip)))
        root = mkdisc.root_of(t)
        t.write_user(root[0], t.user(root[0]).replace(b"COVER.BIN", b"COVER.BIM"))
        self.assertIn("no COVER.BIN", " ".join(rebuild.cover_problems(t, ip)))


class SameHeader(unittest.TestCase):
    RETAIL = b"T-30306G  V1.00319980425CD-1/1  " + b"J".ljust(16)

    def test_a_disc_opened_to_more_areas_is_the_same_game(self):
        """Keriotosse's builder gives a Japanese game all eight area codes."""
        self.assertTrue(rebuild.same_header(self.RETAIL[:32] + b"JTUBKAEL".ljust(16), self.RETAIL))
        self.assertTrue(rebuild.same_header(self.RETAIL, self.RETAIL))

    def test_another_product_number_or_a_lost_area_is_not(self):
        self.assertFalse(rebuild.same_header(b"T-30307G" + self.RETAIL[8:], self.RETAIL))
        self.assertFalse(rebuild.same_header(self.RETAIL[:32] + b"UBKAEL".ljust(16), self.RETAIL))
        self.assertFalse(rebuild.same_header(self.RETAIL[:32] + b" " * 16, self.RETAIL))


class Verdicts(unittest.TestCase):
    def test_the_match_id_says_kept_or_changed_and_why(self):
        self.assertEqual(rebuild.id_verdict("3C247F6C", "3C247F6C", "3C247F6C", {0x3C247F6C}, {}, ""), ("3C247F6C kept", []))
        text, bad = rebuild.id_verdict("3C247F6C", "3C247F6C", "20EB4DDD", {0x3C247F6C, 0x20EB4DDD}, {"X v0.1": "20EB4DDD"},
                                       "Rebuilt.")
        self.assertEqual((text, bad), ("3C247F6C changed from 20EB4DDD: Rebuilt.", []))

    def test_an_id_that_is_not_the_pinned_one_or_not_the_helpers_is_a_problem(self):
        self.assertTrue(rebuild.id_verdict("AAAAAAAA", "3C247F6C", "3C247F6C", {0xAAAAAAAA}, {}, "")[1])
        self.assertTrue(rebuild.id_verdict("3C247F6C", "3C247F6C", "3C247F6C", set(), {}, "")[1])
        self.assertIn("20EB4DDD", rebuild.id_verdict("3C247F6C", "3C247F6C", "20EB4DDD", {0x3C247F6C}, {}, "")[1][0])

    def test_a_games_first_disc_of_our_own_has_no_older_one_to_keep(self):
        args = ("3C247F6C", "3C247F6C", "20EB4DDD", {0x3C247F6C}, {}, "Own networking.")
        self.assertTrue(rebuild.id_verdict(*args)[1])
        self.assertEqual(rebuild.id_verdict(*args, first=True), ("3C247F6C changed from 20EB4DDD: Own networking.", []))

    def test_unittests_summary_is_read(self):
        self.assertEqual(rebuild.unittest_result("...\nRan 12 tests in 3s\n\nOK (skipped=4)\n"), (12, 0, 4))
        self.assertEqual(rebuild.unittest_result("Ran 9 tests in 1s\n\nFAILED (failures=1, errors=2, skipped=3)\n"), (9, 3, 3))
        self.assertIsNone(rebuild.unittest_result("Traceback"))


class PatchTests(unittest.TestCase):
    """patch_tests: a container without the memory for a disc's tests, and tests that never finish."""
    OK = b"Ran 9 tests in 1s\n\nOK (skipped=2)\n"

    def go(self, *answers):
        """(what patch_tests says, the commands it ran); answers: each run's output."""
        ran, left = [], list(answers)

        def run(cmd, **kw):
            ran.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, left.pop(0))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rebuild.subprocess, "run", run):
            got = rebuild.patch_tests(Path(d), "SBWC2", "C:/r/x.cue", Path("C:/d/y.cue"), "img", Path(d, "log"))
        return got, ran

    def test_enough_memory_is_one_run(self):
        got, ran = self.go(self.OK + b"oom_kill 0\n")
        self.assertEqual((got, len(ran), ran[0][0]), ([9, 0, 2, ""], 1, "docker"))

    def test_a_container_out_of_memory_runs_them_again_here(self):
        for first in (b".....Killed\noom_kill 1\n", b"Ran 9 tests in 1s\n\nFAILED (errors=1)\noom_kill 1\n"):
            got, ran = self.go(first, self.OK)
            self.assertEqual((got[:3], len(ran), ran[1][0]), ([9, 0, 2], 2, sys.executable))
            self.assertIn("memory", got[3])

    def test_a_real_failure_is_not_run_again(self):
        got, ran = self.go(b"Ran 9 tests in 1s\n\nFAILED (errors=1)\noom_kill 0\n")
        self.assertEqual((got, len(ran)), ([9, 1, 0, ""], 1))

    def test_tests_that_never_finish_leave_the_disc_built(self):
        got, _ = self.go(b"Segmentation fault\noom_kill 0\n")
        r = {"SBWC2": {"built": True, "md5": "0" * 32, "id": "x", "free": [], "gates": {}, "tests": got}}
        self.assertEqual(rebuild.problems(r), ["WarCraft II: its tests did not finish: Segmentation fault"])
        self.assertIn("**did not finish**", rebuild.table(r))

    def test_a_disc_none_of_whose_tests_could_run_says_so(self):
        r = {"SBWH4": {"built": True, "md5": "0" * 32, "id": "x", "free": [], "gates": {}, "tests": [8, 0, 8, ""]}}
        self.assertEqual(rebuild.problems(r), [])
        self.assertIn("**none of 8 could run here**", rebuild.table(r))


class Run(unittest.TestCase):
    def test_a_windows_script_path_keeps_its_drive(self):
        """Git Bash calls a folder under the temp folder /tmp/..., which docker cannot mount."""
        self.assertEqual(rebuild.bash_path("C:\\Temp\\x y\\build.sh"), "/c/Temp/x y/build.sh")
        self.assertEqual(rebuild.bash_path("/home/x/build.sh"), "/home/x/build.sh")

    def test_one_discs_failure_is_its_own(self):
        def work(d):
            if d == "SBBOMB":
                raise SystemExit("no room\nfor the hook")
            return {"built": True, "md5": "0" * 32}
        got = rebuild.each(["SBBOMB", "SBGH"], work, lambda *_: None)
        self.assertEqual(got["SBBOMB"], {"built": False, "why": "no room / for the hook"})
        self.assertTrue(got["SBGH"]["built"])

    def test_a_source_that_is_not_here_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("no retail image listed", rebuild.source_problem({}, "SBGH"))
            self.assertIn("not found", rebuild.source_problem({"SBGH": str(Path(d, "x.cue"))}, "SBGH"))

    def test_the_table_has_plain_titles_and_every_gate(self):
        r = {"SBGH": {"built": True, "md5": "ab" * 16, "id": "DADF336C kept", "free": [["code", 90, 100], ["bss", 4, 4]],
                      "gates": {"gate 1": [], "gate 3": ["/X changed"]}, "tests": [9, 0, 2, ""]},
             "SBBOMB": {"built": False, "why": "no room"}}
        t = rebuild.table(r)
        self.assertIn("| Guardian Heroes | yes | %s | DADF336C kept | code 10, bss 0 | pass | **FAIL** | - | - | 9 run, 2 skipped |"
                      % ("ab" * 16), t)
        self.assertIn("| Saturn Bomberman | **no**: no room |", t)
        self.assertNotIn("SBGH", t)
        self.assertEqual(rebuild.problems(r), ["Guardian Heroes: gate 3: /X changed", "Saturn Bomberman: not built: no room"])


if __name__ == "__main__":
    unittest.main()
