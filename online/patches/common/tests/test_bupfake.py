#!/usr/bin/env python3
"""patches/common/bupfake.h: the table a session's game finds in place of the BIOS's backup RAM library, as the preprocessor
leaves it for each choice a hook has.

  /usr/bin/python3 -m unittest -v test_bupfake      (from patches/common/tests; needs a host cc)"""

import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
OWN = [3, 4, 5, 6, 7, 10]                       # the calls ls_bup answers by their number


@unittest.skipUnless(shutil.which("cc"), "no host cc")
class BupFake(unittest.TestCase):
    def table(self, *defines):
        """(the assembler's text, {entry: the number it passes})"""
        c = subprocess.check_output(["cc", "-E", "-P"] + ["-D" + d for d in defines] +
                                    [os.path.join(HERE, "..", "bupfake.h")], universal_newlines=True)
        asm = "".join(re.findall(r'"((?:\\.|[^"\\])*)"', re.search(r"__asm__\((.*?)\);\s*unsigned long hook_bup_tbl", c, re.S).group(1)))
        asm = asm.replace("\\n", "\n").replace('\\"', '"')
        passes = dict(re.findall(r"^_bup_e(\d+):(?: bra 1f\n)? mov #(\d+),r0$", asm, re.M))
        names = re.search(r"^_bup_fake: \.long (.*)$", asm, re.M).group(1).split(",")
        return asm, [int(passes[n[len("_bup_e"):]]) for n in names]

    def test_each_call_hands_on_its_own_number_and_the_rest_0(self):
        asm, numbers = self.table()
        self.assertEqual(numbers, [i if i in OWN else 0 for i in range(11)])
        self.assertIn("2: .long _ls_bup\n", asm)
        self.assertTrue(asm.startswith('.section .text,"ax"\n'))

    def test_verify_has_its_own_number_when_asked_for(self):
        self.assertEqual(self.table("LS_BUP_VERIFY")[1], [i if i in OWN + [8] else 0 for i in range(11)])

    def test_the_hook_names_the_place_and_the_function(self):
        asm, _ = self.table('LS_BUP_SECTION=".text2"', 'LS_BUP_TO="_hook_bup"')
        self.assertTrue(asm.startswith('.section .text2,"ax"\n'))
        self.assertIn("2: .long _hook_bup\n", asm)
        self.assertTrue(asm.endswith(".text\n"))        # what the compiler puts next


if __name__ == "__main__":
    unittest.main()
