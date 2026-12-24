"""python -m unittest discover -s .github/skips: the skip guard's own tests (the online job runs them)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import guard            # noqa: E402

SUITE = '''
import unittest
class Whole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise unittest.SkipTest("no old helper here")
    def test_a(self): pass
    def test_b(self): pass
class Some(unittest.TestCase):
    def test_runs(self): pass
    def test_skips(self): self.skipTest("needs an\\n image")
    def test_sub(self):
        with self.subTest(n=1): self.skipTest("inside")
    @unittest.skip("by decorator")
    def test_marked(self): pass
'''
TRX = '''<?xml version="1.0"?><TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010"><Results>
<UnitTestResult testName="N.A(x: 1)" outcome="NotExecuted"><Output><ErrorInfo><Message>needs Windows</Message></ErrorInfo></Output></UnitTestResult>
<UnitTestResult testName="N.B" outcome="Passed"/></Results></TestRun>'''
JUNIT = '''<testsuites><testsuite><testcase classname="tests.test_x" name="test_a[1]"><skipped type="pytest.skip" message="not built">x</skipped></testcase>
<testcase classname="tests.test_x" name="test_b"/></testsuite></testsuites>'''


class Guard(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.found = guard.FOUND
        guard.FOUND = os.path.join(self.d, "found.tsv")
        self.addCleanup(setattr, guard, "FOUND", self.found)

    def put(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def test_a_class_skip_is_one_record_per_test(self):
        self.put("test_s.py", SUITE)
        env = dict(os.environ, SKIPS_LABEL="lab", SKIPS_FOUND=guard.FOUND, PYTHONDONTWRITEBYTECODE="1")
        p = subprocess.run([sys.executable, os.path.join(HERE, "unittest_skips.py"), "-v"], cwd=self.d, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(p.returncode, 0, p.stdout.decode())
        self.assertEqual(guard.read_tsv(guard.FOUND), {
            "lab:test_s.Some.test_marked": "by decorator", "lab:test_s.Some.test_skips": "needs an image",
            "lab:test_s.Some.test_sub": "inside", "lab:test_s.Whole.test_a": "no old helper here",
            "lab:test_s.Whole.test_b": "no old helper here"})

    def test_names_of_a_class_skip(self):
        import unittest_skips as u
        loaded = ["m.Whole.test_a", "m.Whole.test_b", "m.Some.test_x"]
        got = u.skipped_names(loaded, [("setUpClass (m.Whole)", "r1"), ("m.Some.test_x", "r2"), ("m.Some.test_x", "r2")])
        self.assertEqual(got, {"m.Whole.test_a": "r1", "m.Whole.test_b": "r1", "m.Some.test_x": "r2"})
        self.assertEqual(list(u.skipped_names([], [("setUpModule (gone)", "r")])), ["gone.* (setUpModule, no test counted)"])

    def test_junit_and_trx_and_text(self):
        self.assertEqual(guard.from_junit(self.put("j.xml", JUNIT)), [("tests.test_x::test_a[1]", "not built")])
        self.put("a.trx", TRX)
        self.assertEqual(guard.from_trx(self.d), [("N.A(x: 1)", "needs Windows")])
        self.assertEqual(guard.from_text("run.sh", self.put("o.txt", "ok\nSKIPPED: draw.sh, no libs\n")),
                         [("run.sh:SKIPPED: draw.sh, no libs", "")])
        with self.assertRaises(SystemExit):
            guard.from_trx(os.path.join(self.d, "none"))

    def test_compare(self):
        pin = {"a": "r", "b": "r", "c": "r"}
        self.assertEqual(guard.compare(pin, dict(pin)), ([], [], []))
        self.assertEqual(guard.compare(pin, {"a": "r", "b": "other", "d": "r"}), (["d"], ["b"], ["c"]))

    def check(self, pin, found):
        with open(os.path.join(HERE, "selftest.txt"), "w", encoding="utf-8") as f:
            f.write("# a comment\n" + "".join("%s\t%s\n" % kv for kv in pin))
        self.addCleanup(os.remove, os.path.join(HERE, "selftest.txt"))
        guard.record(found)
        out = os.path.join(self.d, "sum.md")
        old = os.environ.get("GITHUB_STEP_SUMMARY")
        os.environ["GITHUB_STEP_SUMMARY"] = out
        try:
            rc = guard.check("selftest")
        finally:
            if old is None:
                del os.environ["GITHUB_STEP_SUMMARY"]
            else:
                os.environ["GITHUB_STEP_SUMMARY"] = old
        with open(out, encoding="utf-8") as f:
            return rc, f.read()

    def test_check_passes_on_the_pinned_set_and_names_them(self):
        rc, text = self.check([("m.t1", "needs a game image"), ("m.t2", "needs a game image")],
                              [("m.t1", "needs a  game\nimage"), ("m.t2", "needs a game image")])
        self.assertEqual(rc, 0)
        self.assertIn("Skipped tests, selftest: 2 (pinned: 2) as pinned", text)
        self.assertIn("| 2 | needs a game image |", text)
        self.assertIn("- `m.t1`", text)

    def test_check_fails_on_a_new_skip(self):
        rc, text = self.check([("m.t1", "r")], [("m.t1", "r"), ("m.t9", "no old helper here")])
        self.assertEqual(rc, 1)
        self.assertIn("NEW, not in the pin: 1", text)
        self.assertIn("- `m.t9`: no old helper here", text)

    def test_check_fails_on_another_reason_and_on_a_pinned_test_that_runs(self):
        rc, text = self.check([("m.t1", "r"), ("m.t2", "r")], [("m.t1", "import failed")])
        self.assertEqual(rc, 1)
        self.assertIn("- `m.t1`: import failed (pinned: r)", text)
        self.assertIn("no longer skipped: take the line out: 1", text)

    def test_check_fails_when_nothing_was_recorded(self):
        rc, _ = self.check([("m.t1", "r")], [])
        self.assertEqual(rc, 1)

    def test_the_checkouts_own_folder_is_not_part_of_a_reason(self):
        self.assertEqual(guard.clean("font missing at %s" % os.path.join(guard.ROOT, "build", "x")),
                         "font missing at ." + os.sep + os.path.join("build", "x"))


if __name__ == "__main__":
    unittest.main()
