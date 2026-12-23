"""The leave while no pad step runs (hook.c hook_vbl) through host_vbl.c: when it asks the SMPC for the pads, when it
never does, and what it takes for A+B+C+Start."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CC = shutil.which(os.environ.get("CC", "cc"))
HOOK_SRC = None                      # prove_fail.py: a mutated hook.c
COMBO = "F1 02 F0 FF"               # port 1, a control pad: Start, A, C and B (bits 3-0) down, 0 is pressed


@unittest.skipUnless(CC, "no host cc")
class Vbl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        src = HOOK_SRC or (HERE / "hook.c").read_text()
        body = re.search(r"#define VB_WAIT .*?\nvoid hook_vbl\(.*?\n\}\n", src, re.S).group(0)
        (cls.tmp / "vbl.inc").write_text(re.sub(r" __attribute__\(\(section\([^)]*\)\)\)", "", body).replace(
            "hook_vbl(void)", "hook_vbl(int unused)"))
        net = (HERE.parent / "common" / "lsnet.h").read_text()
        (cls.tmp / "leave.inc").write_text("\n".join(
            re.search(r"^#%s.*?^#endif\n(?=\n|#if LS_PADW)" % at, net, re.M | re.S).group(0)
            for at in ("if LS_LEAVE_SET == 2", "ifdef LS_LEAVE_XYZ  +/")))
        cls.exe = cls.tmp / "host_vbl"
        subprocess.run([CC, "-std=gnu99", "-w", "-I", str(cls.tmp), "-o", str(cls.exe), str(HERE / "host_vbl.c")],
                       check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_(self, *lines):
        """[what each field did]"""
        out = subprocess.run([str(self.exe)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
        return [x.strip() for x in out.stdout.split("\n")[:-1]]

    def first(self, fields):
        return next((i + 1 for i, x in enumerate(fields) if x), None)

    def test_a_hung_main_loop_asks_after_12_s_and_a_wait_after_1_s(self):
        self.assertEqual(self.first(self.run_("oreg " + COMBO, "f 900")), 720)
        self.assertEqual(self.first(self.run_("oreg " + COMBO, "set waited 2", "f 900")), 60)
        self.assertEqual(self.first(self.run_("oreg " + COMBO, "set waited 1", "f 900")), 720)

    def test_a_pad_step_starts_the_count_again(self):
        self.assertEqual(self.first(self.run_("oreg " + COMBO, "f 700", "parse", "f 719")), None)

    def test_the_combo_is_seen_once_an_answer_and_every_4th_field(self):
        out = self.run_("oreg " + COMBO, "set waited 2", "f 80")
        self.assertEqual([i + 1 for i, x in enumerate(out) if "ask" in x], list(range(60, 81, 4)))
        self.assertEqual([i + 1 for i, x in enumerate(out) if "held 1" in x], list(range(61, 81, 4)))
        self.assertFalse([x for x in out if "ignored" in x or "held 0" in x])

    def held(self, regs):
        out = self.run_("oreg " + regs, "set waited 2", "f 80")
        return {x.split("held ")[1][0] for x in out if "held" in x}

    def test_only_all_four_buttons_on_a_pad_are_the_leave(self):
        self.assertEqual(self.held(COMBO), {"1"})
        self.assertEqual(self.held("F1 16 F0 FF 80 80 00 00"), {"1"})   # a 3D pad in analog mode
        for up in range(1, 16):                     # any of the four not held: never the leave
            self.assertEqual(self.held("F1 02 %02X FF" % (0xF0 | up)), {"0"}, up)

    def test_no_pad_or_another_device_is_never_the_leave(self):
        self.assertEqual(self.held("F0 F0"), {"0"})                     # nothing on either port
        self.assertEqual(self.held("F1 23 00 00 00"), {"0"})            # a mouse
        self.assertEqual(self.held("FF FF FF FF"), {"0"})
        self.assertEqual(self.held("C0 19 90 12"), {"0"})               # the clock's answer, 1990

    def test_a_multitaps_first_pad_is_read_and_its_empty_sockets_skipped(self):
        self.assertEqual(self.held("16 " + COMBO[3:]), {"1"})
        self.assertEqual(self.held("16 FF FF " + COMBO[3:]), {"1"})
        self.assertEqual(self.held("16 FF FF FF FF FF FF"), {"0"})

    def test_a_running_command_or_a_clock_read_is_left_alone(self):
        self.assertEqual(self.first(self.run_("oreg " + COMBO, "set waited 2", "set sf 1", "f 900")), None)
        for c in ("clock0", "clock1"):
            self.assertEqual(self.first(self.run_("oreg " + COMBO, "set waited 2", "set %s 1" % c, "f 900")), None, c)

    def test_more_data_waiting_is_dropped_before_the_next_ask(self):
        self.assertIn("break 40", self.run_("set waited 2", "set sr 20", "f 60")[-1])
        self.assertNotIn("break", self.run_("set waited 2", "f 60")[-1])


if __name__ == "__main__":
    unittest.main()
