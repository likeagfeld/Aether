#!/usr/bin/env python3
"""A+B+C+Start back to the Satiator menu on every disc: pad_combo (smpcpad.c) on the host, and each disc's pad read
feeding it.  /usr/bin/python3 -m unittest -v test_combo"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")                                   # the switchboard's code
A, B, C, START, UP = 4, 1, 2, 8, 16
ABCS = A | B | C | START


class Combo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "ccombo")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Werror", "-D_POSIX_C_SOURCE=200809L", "-DSB_P2LINK", "-Wno-int-to-pointer-cast",
                               "-I", os.path.join(HERE, "stub"), "-I", SB, "-o", cls.exe,
                               "-include", os.path.join(HERE, "stub", "host_smpc.h"),
                               "-DREG8(a)=host_smpc[(a) - 0x20100000u]",
                               os.path.join(HERE, "ccombo_main.c"), os.path.join(SB, "smpcpad.c"),
                               os.path.join(SB, "sbc.c"), os.path.join(SB, "sbframe.c")])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def fires(self, reads):
        out = subprocess.run([self.exe], input="".join("%d %x\n" % r for r in reads).encode(),
                             stdout=subprocess.PIPE, check=True).stdout.decode()
        return [int(x) for x in out.split()]

    def collect(self, lines):
        """Lines for ccombo ("r F HELD FIELDS": a PAD, "p F HELD"): ({frame: pad_collect()}, [combo fires])."""
        out = subprocess.run([self.exe], input="".join(l + "\n" for l in lines).encode(), stdout=subprocess.PIPE,
                             check=True).stdout.decode().splitlines()
        held = {int(l.split()[1]): int(l.split()[2], 16) for l in out if l.startswith("h ")}
        return held, [int(l) for l in out if not l.startswith("h ")]

    def test_pad_collect_reads_the_hardware_pad(self):
        held, _ = self.collect(["p 1 %x" % (A | UP), "p 2 0"])
        self.assertEqual(held, {1: A | UP, 2: 0})

    def test_the_remote_pad_is_ored_in_for_its_fields(self):
        held, _ = self.collect(["r 100 %x 6" % A] + ["p %d %x" % (f, UP if f == 102 else 0) for f in range(100, 108)])
        self.assertEqual(held, {100: A, 101: A, 102: A | UP, 103: A, 104: A, 105: A, 106: 0, 107: 0})

    def test_fields_0_releases_the_remote_pad(self):
        held, _ = self.collect(["r 10 %x 50" % START, "p 11 0", "r 12 %x 0" % START, "p 13 0"])
        self.assertEqual(held, {11: START, 13: 0})

    def test_the_combo_fires_from_the_remote_pad(self):
        held, fires = self.collect(["r 200 %x 20" % ABCS] + ["p %d 0" % f for f in range(200, 240)])
        self.assertEqual(fires, [208])
        self.assertEqual(held[219], ABCS)
        self.assertEqual(held[220], 0)

    def test_held_a_few_frames_fires_once(self):
        self.assertEqual(self.fires([(f, ABCS) for f in range(100, 160)]), [108])

    def test_passing_through_does_not_fire(self):
        reads = [(f, ABCS if f % 10 < 5 else A | B) for f in range(100, 200)]
        self.assertEqual(self.fires(reads), [])

    def test_other_buttons_held_too(self):
        self.assertEqual(self.fires([(f, ABCS | UP) for f in range(0, 20)]), [8])

    def test_released_and_held_again_fires_again(self):
        reads = [(f, ABCS) for f in range(0, 12)] + [(12, 0)] + [(f, ABCS) for f in range(13, 30)]
        self.assertEqual(self.fires(reads), [8, 21])

    def test_one_read_short_of_the_hold(self):
        self.assertEqual(self.fires([(f, ABCS) for f in range(0, 8)] + [(8, A)]), [])


class Port2(unittest.TestCase):
    """Port 2 may hold the WiFi adapter in place of a pad. To the SMPC the adapter has no ID of its own: at rest all
    its lines are high (an empty port, F0H); read inside one of its frames it can show a digital pad's ID with
    buttons that nobody holds (PORT2-POLLING.md section 3). So a program whose link is the adapter says so
    (pad_port2_link) and port 2 is then neither asked for nor read."""
    C_, Y, Z, DOWN = 2, 0x2000, 0x1000, 32
    PHANTOM = B | C_ | UP | DOWN | Y | Z        # what the adapter's two moving lines can spell (R and L stay high)

    def q(self, lines):
        out = subprocess.run([Combo.exe], input="".join(l + "\n" for l in lines).encode(), stdout=subprocess.PIPE,
                             check=True).stdout.decode().splitlines()
        return [tuple(int(x, 16) for x in l.split()[2:]) for l in out if l.startswith("h ")]

    @classmethod
    def setUpClass(cls):
        Combo.setUpClass()

    @classmethod
    def tearDownClass(cls):
        Combo.tearDownClass()

    def test_the_adapter_inside_a_frame_is_not_a_pad_when_the_link_has_port_2(self):
        self.assertEqual(self.q(["q 1 %x a %x 1" % (A, self.PHANTOM)]), [(A, 0xC8)])

    def test_the_adapter_at_rest_is_an_empty_port(self):
        self.assertEqual(self.q(["q 1 %x n 0 0" % A, "q 2 %x n 0 1" % A]), [(A, 0x08), (A, 0xC8)])

    def test_a_pad_on_port_2_is_read_without_the_link(self):
        self.assertEqual(self.q(["q 1 %x p %x 0" % (A, START | UP)]), [(A | START | UP, 0x08)])

    def test_nothing_on_port_2(self):
        self.assertEqual(self.q(["q 1 %x n 0 0" % (A | UP)]), [(A | UP, 0x08)])

    def test_a_multitap_on_port_2_is_as_before(self):
        # as before this change: a multitap's pads are not read (pad_collect takes directly connected pads only)
        self.assertEqual(self.q(["q 1 %x m %x 0" % (A, START)]), [(A, 0x08)])

    def test_the_link_given_back_reads_port_2_again(self):
        self.assertEqual(self.q(["q 1 0 p %x 1" % START, "q 2 0 p %x 0" % START]), [(0, 0xC8), (START, 0x08)])

    def test_an_older_answers_bytes_are_not_read_as_port_2(self):
        # 0-byte mode leaves port 2's block out: what lies behind port 1's is an older answer (here a pad, all held)
        self.assertEqual(self.q(["q 1 %x n 0 1" % UP]), [(UP, 0xC8)])

    def test_the_answer_is_read_as_it_was_asked(self):
        # the link given back, or taken, between the request and its answer: the answer still has the asked layout
        self.assertEqual(self.q(["q 1 %x n 0 2" % UP]), [(UP, 0xC8)])
        self.assertEqual(self.q(["q 1 %x p %x 3" % (UP, START)]), [(UP | START, 0x08)])

    def test_without_the_link_set_the_adapter_inside_a_frame_would_be_read(self):
        # the control: this is what the flag is for (and why the link sets it before its first frame)
        self.assertEqual(self.q(["q 1 %x a %x 0" % (A, self.PHANTOM)]), [(A | self.PHANTOM, 0x08)])


class Wired(unittest.TestCase):
    """Each disc's pad read feeds pad_combo, and what it sets leads to the Satiator menu."""

    def src(self, path):
        with open(os.path.join(SB, path)) as f:
            return f.read()

    def test_each_disc_feeds_its_reads(self):
        for path, flag in (("main.c", "g_pad_combo"), ("lobby/main.c", "g_combo"), ("linktest/main.c", "g_combo")):
            self.assertRegex(self.src(path), r"if \(pad_combo\(now, g_frames\)\) %s = true;" % flag, path)

    def test_each_disc_says_it_takes_the_remote_pad(self):
        self.assertRegex(self.src("sbc.h"), r"#define SB_CAPS +\(.*\| SB_CAP_DEBUG\)")
        self.assertRegex(self.src("main.c"), r"sb_hello_caps\(", "main.c")
        self.assertIn("SB_CAPS |", self.src("look.h"))
        for path in ("lobby/main.c", "linktest/main.c"):
            self.assertRegex(self.src(path), r"SB_CAPS \|", path)
        self.assertIn("else if (h[0] == LTC_PAD) sbc_pad_in(h + 1, hl - 1);", self.src("linktest/main.c"))

    def test_each_disc_waits_for_the_release_before_the_reset(self):
        for path in ("main.c", "lobby/main.c", "linktest/main.c"):
            s = self.src(path)
            calls = list(re.finditer(r"= satiator_return\(\);", s))
            self.assertTrue(calls, path)
            for m in calls:
                self.assertIn("PAD_ABCS) == PAD_ABCS", s[max(0, m.start() - 300):m.start()], path)


if __name__ == "__main__":
    unittest.main()
