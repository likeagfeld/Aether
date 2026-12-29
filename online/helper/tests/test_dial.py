#!/usr/bin/env python3
"""Every dial of the helper resets the modem first, as the link test's redial did: nlc.c's AT until OK then ATZ, and each
7926 dial opening the modem, resetting it, then dialling. /usr/bin/python3 -m unittest -v test_dial"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")                                   # the switchboard's code

# (file, function): every place that dials SB_HELPER_CODE itself, and those that dial through sbdte.c's dte_dial
DIALS = (("linktest/main.c", "dial"),)
DTE_DIALS = (("main.c", "helper_dial"), ("lobby/main.c", "connect"))
OPENS = {"main.c": ("dial_open",), "lobby/main.c": ("dial_open", "link_open")}      # what opens the line for dte_dial


def read(path):
    with open(os.path.join(SB, path)) as f:
        return f.read()


def body(path, name):
    src = read(path)
    m = re.search(r"^(?:static )?(?:COLD )?\w+ %s\([^\n]*?\)(?:\n\{\n(?P<b>.*?)^\}| (?P<one>\{ [^\n]* \}))\n" % name, src, re.M | re.S)
    if not m:
        raise AssertionError("%s: no function %s" % (path, name))
    return m["b"] or m["one"]


def opener(path, b):
    """What dte_dial is handed in b: dial_open, or a name for it that asks a late WiFi adapter and opens again (P2LINK)."""
    name = re.search(r"dte_dial\(&g_dte, (\w+)\)", b)[1]
    if name != "dial_open":
        if not re.fullmatch(r"\{ return dial_open\(div\) \|\| \(p2dial_late\(\) && dial_open\(div\)\); \}", body(path, name)):
            raise AssertionError("%s: %s is more than dial_open" % (path, name))
        if not re.search(r"^#else\n#define %s dial_open\n#endif$" % name, read(path), re.M):
            raise AssertionError("%s: %s is not dial_open without P2LINK" % (path, name))
    return name


class Sequence(unittest.TestCase):
    def test_each_helper_dial_opens_resets_then_dials(self):
        for path, name in DIALS:
            b = body(path, name)
            self.assertIn("SB_HELPER_CODE", b, "%s %s" % (path, name))
            at = [b.find(s) for s in ("saturn_io_open()", "nlc_modem_reset(", "saturn_io_connect()")]
            self.assertTrue(-1 < at[0] < at[1] < at[2], "%s %s: open %d, reset %d, connect %d" % (path, name, *at))
        for path, name in DTE_DIALS:        # dial_open opens the helper's line, dte_dial then resets the modem
            b, o = body(path, name), "".join(body(path, n) for n in OPENS[path])
            self.assertTrue("SB_HELPER_CODE" in o and "saturn_io_open()" in o, path)
            self.assertTrue(-1 < b.find("dte_dial(&g_dte, %s)" % opener(path, b)) < b.rfind("saturn_io_connect()"), path)
        b = body("sbdte.c", "dte_dial")
        self.assertTrue(-1 < b.find("open(") < b.find("nlc_modem_reset("), "dte_dial")

    def test_no_other_dial_of_the_helper(self):
        """A new 7926 dial must be added to DIALS (and so reset the modem)."""
        for path in ("main.c", "lobby/main.c", "linktest/main.c"):
            src = read(path)
            funcs = re.findall(r"^static (?:COLD )?\w+ (\w+)\(void\)\n\{\n(.*?)^\}\n", src, re.M | re.S)
            dialing = sorted(n for n, b in funcs if "saturn_io_connect()" in b and "SB_HELPER_CODE" in b)
            self.assertEqual(dialing, sorted(n for p, n in DIALS if p == path), path)
            self.assertEqual([n for n, b in funcs if "dte_dial(" in b], [n for p, n in DTE_DIALS if p == path], path)


class CReset(unittest.TestCase):
    """nlc_modem_reset on the host against a scripted modem."""

    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "cnlc")
        nlc = os.environ.get("NLC_UNDER_TEST") or os.path.join(SB, "nlc.c")     # prove_fail.py
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Werror", "-I", os.path.join(HERE, "stub"), "-I", SB,
                               "-o", cls.exe, os.path.join(HERE, "cnlc_main.c"), nlc])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_mode(self, mode):
        return subprocess.run([self.exe, "reset", mode], stdout=subprocess.PIPE, check=True).stdout.decode().split("\n")

    def test_at_then_atz(self):
        self.assertEqual(self.run_mode("ok")[:3], ["AT", "ATZ", "atz 1 at_ok 1 s 0"])

    def test_an_echoing_modem_still_answers_ok(self):
        self.assertEqual(self.run_mode("echo")[:3], ["AT", "ATZ", "atz 1 at_ok 1 s 0"])

    def test_at_is_sent_again_until_ok(self):
        """A NetLink just after a hang-up can miss an AT: the reset waits for its OK, not for one reply window."""
        self.assertEqual(self.run_mode("late-at")[:5], ["AT", "AT", "AT", "ATZ", "atz 1 at_ok 1 s 5"])

    def test_atz_goes_out_when_at_is_never_answered(self):
        """Bounded: a modem that never answers AT still gets ATZ and the dial, about 12 s later."""
        out = self.run_mode("silent-at")
        n = out.index("ATZ")
        self.assertEqual(out[:n], ["AT"] * n)
        self.assertEqual(n, 5)
        self.assertEqual(out[n + 1], "atz 1 at_ok 0 s 12")

    def text(self, mode, cmd, cap):
        return subprocess.run([self.exe, "text", mode, cmd, str(cap)], stdout=subprocess.PIPE,
                              check=True).stdout.decode().split("\n")

    def test_the_whole_response_is_kept_for_lab_mode(self):
        """nlc_cmd_text (a DIAL step's L7): every line the modem sent, *NL lines too; info as nlc_cmd gives it."""
        out = self.text("stats", "AT&V1", 256)
        self.assertEqual(out[0], "AT&V1")
        self.assertEqual(out[1], "1 info 14400 LAPM")
        self.assertEqual(out[2:6], ["TX 1234 RX 5678", "*NL1: 14400 LAPM", "RETRAINS 2", "OK"])

    def test_the_kept_text_is_cut_to_its_buffer(self):
        out = self.text("stats", "AT&V1", 12)
        self.assertEqual(out[1:3], ["1 info 14400 LAPM", "TX 1234 RX"])


if __name__ == "__main__":
    unittest.main()
