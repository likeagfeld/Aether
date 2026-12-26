#!/usr/bin/env python3
"""The speed of the line to the modem on a disc (sb/sbdte.c, linkspeed.c, linkheld.c): a call left up is read off the
UART's latch, a dial follows the modem's ATI0.  /usr/bin/python3 -m unittest -v test_dte"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")                                   # the switchboard's code
NETLINK = "SEGA NetLink Adapter MP1.00"


def build(into):
    cc = shutil.which("cc")
    if not cc:
        raise unittest.SkipTest("no host cc")
    exe = os.path.join(into, "cdte")
    subprocess.check_call([cc, "-std=gnu99", "-Wall", "-Werror", "-I", os.path.join(HERE, "stub"), "-I", SB, "-I", REPO,
                           "-o", exe, os.path.join(HERE, "cdte_main.c"),
                           os.environ.get("SBDTE_UNDER_TEST") or os.path.join(SB, "sbdte.c"),
                           os.path.join(SB, "nlc.c"),
                           os.environ.get("LINKSPEED_UNDER_TEST") or os.path.join(REPO, "linkspeed.c"),
                           os.environ.get("LINKHELD_UNDER_TEST") or os.path.join(REPO, "linkheld.c")])
    return exe


class Dte(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = build(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_(self, *args):
        return subprocess.run([self.exe] + [str(a) for a in args], stdout=subprocess.PIPE, check=True, timeout=60
                              ).stdout.decode().splitlines()


class Held(Dte):
    def test_a_call_left_up_is_joined_at_its_latchs_speed(self):
        for div in (4, 8):
            out = self.run_("call", div, div, 1)
            self.assertEqual(out[:2], ["held %d L lcr 03" % div, "marker at %d" % div])
            self.assertRegex(out[2], r"^SBDTE %d L 1 0 [0-9A-F]{2}$" % div)
            self.assertEqual(len(out), 3)                       # nothing written to the UART, no byte read off it

    def test_no_call_is_the_default_and_the_latch_is_left_alone(self):
        self.assertEqual(self.run_("call", 4, 0, 0), ["held 8 D lcr 03"])

    def test_a_latch_that_is_no_speed_of_ours_is_the_default(self):
        out = self.run_("call", 12, 8, 1)                       # the MiSTer core's constant
        self.assertEqual(out[:2], ["held 8 D lcr 03", "marker at 12"])
        self.assertRegex(out[2], "^SBDTE 8 D 1 0 ")
        self.assertEqual(self.run_("call", 1, 0, 0), ["held 8 D lcr 03"])

    def test_unanswered_at_28800_is_tried_once_at_14400(self):
        out = self.run_("call", 4, 8, 1)
        self.assertEqual(out[:4], ["held 4 L lcr 03", "marker at 4", "uart 8", "marker at 8"])
        self.assertRegex(out[4], "^SBDTE 8 L 2 0 ")

    def test_never_tried_faster_than_read_and_hung_up_at_both(self):
        out = self.run_("call", 8, 4, 1)
        self.assertEqual(out, ["held 8 L lcr 03", "marker at 8", "marker at 8", "uart 4", "hung up at 4", "call gone"])

    def test_a_silent_call_is_hung_up_at_its_own_speed_first(self):
        self.assertEqual(self.run_("call", 8, 8, 0),
                         ["held 8 L lcr 03", "marker at 8", "marker at 8", "hung up at 8", "call gone"])
        self.assertEqual(self.run_("call", 4, 4, 0),
                         ["held 4 L lcr 03", "marker at 4", "uart 8", "marker at 8", "uart 4", "hung up at 4", "call gone"])

    def test_no_second_try_once_the_call_ended(self):
        self.assertEqual(self.run_("call", 4, 8, -1)[:3], ["held 4 L lcr 03", "marker at 4", "uart 8"])   # the hang-up's


class Dial(Dte):
    def dial(self, ati, fastest=4, slow=0):
        out = self.run_("dial", ati, fastest, slow)
        at = next(i for i, l in enumerate(out) if l.startswith("dials"))
        return out[:at], out[at][len("dials at "):], out[at + 1:]

    def test_a_sega_netlink_is_dialled_at_28800(self):
        opens, at, rest = self.dial(NETLINK)
        self.assertEqual((opens, at), (["open 8", "open 4"], "4 A, uart 4"))
        self.assertRegex(rest[0], "^SBDTE 4 A 0 [0-9]+ ")
        self.assertRegex(rest[1], "^SBATI %s [0-9A-F]{2}$" % re.escape(NETLINK))

    def test_anything_else_and_no_answer_at_14400(self):
        for ati in ("-", "RC144ACL", "NetLink", NETLINK[:-1] + "1", NETLINK + " EXTRA", "SEGA NetLink"):
            self.assertEqual(self.dial(ati)[:2], (["open 8"], "8 D, uart 8"), ati)
        self.assertEqual(self.dial("NetLink (MiSTer)")[:2], (["open 8"], "8 A, uart 8"))     # its own entry

    def test_a_modem_silent_at_28800_is_put_back(self):
        self.assertEqual(self.dial(NETLINK, fastest=8)[:2], (["open 8", "open 4", "open 8"], "8 D, uart 8"))

    def test_an_unanswered_call_at_28800_makes_the_next_dial_14400(self):
        self.assertEqual(self.dial(NETLINK)[2][-1], "next slow 1")
        self.assertEqual(self.dial("-")[2][-1], "next slow 0")
        self.assertEqual(self.dial(NETLINK, slow=1)[:2], (["open 8"], "8 H, uart 8"))


if __name__ == "__main__":
    unittest.main()
