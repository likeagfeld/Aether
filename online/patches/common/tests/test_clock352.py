#!/usr/bin/env python3
"""The 352 dot clock at a Lite leave. A game that runs at the 352 clock leaves through lsnet's ls_sysres; Aether's
launcher sets the 320 clock itself on its return (menu/launcher/lmain.c ret_clock), the Lite mark's stub
(sb/igrkeep.c) does not: it sends SMPC SYSRES at once. So each such hook defines LS_LITE_PREP as the BIOS's
SYS_CHGSYSCK(0) (its entry is *0x06000320), which ls_sysres runs before the stub and on no other path.

  python3 -m unittest test_clock352        (CLOCK352_PATCHES: another patches folder, for prove_fail.py)"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PATCHES = os.environ.get("CLOCK352_PATCHES") or os.path.dirname(os.path.dirname(HERE))
GAMES = ("burning-rangers", "warcraft-ii", "winter-heat")       # each one's NOTES.md has the clock's measurement
PREP = "#define LS_LITE_PREP() ((void (*)(long))(*(volatile unsigned long *)0x06000320))(0)"
SLOT = "(*(volatile unsigned long *)0x06000320)"
FILES = {"warcraft-ii": "link.c"}       # the file with a game's lsnet settings, where it is not hook.c


def src(game):
    with open(os.path.join(PATCHES, game, FILES.get(game, "hook.c"))) as f:
        return f.read()


class Clock352(unittest.TestCase):
    def test_each_352_game_sets_the_320_clock_before_the_lite_reboot(self):
        for g in GAMES:
            s = src(g)
            self.assertEqual(len(re.findall(r"^#define LS_LITE_PREP\b", s, re.M)), 1, g)
            self.assertIn(PREP + "\n", s, g)
            self.assertLess(s.index(PREP), s.index('#include "lsnet.h"'), g)
            self.assertNotIn("#define LS_NO_GUARD", s, g)

    @unittest.skipUnless(shutil.which("cc"), "no host cc")
    def test_the_call_comes_before_the_stub_and_on_the_lite_path_only(self):
        """sysres_host.c built with each game's own LS_LITE_PREP line, the BIOS slot a host function."""
        tmp = tempfile.mkdtemp()
        try:
            for g in GAMES:
                line = [l for l in src(g).split("\n") if l.startswith("#define LS_LITE_PREP")]
                self.assertEqual(len(line), 1, g)
                self.assertIn(SLOT, line[0], g)
                with open(os.path.join(tmp, "prep.h"), "w") as f:
                    f.write("#include <stdio.h>\nstatic void chgsysck(long m) { printf(\"chgsysck %ld\\n\", m); }\n" +
                            line[0].replace(SLOT, "chgsysck") + "\n")
                exe = os.path.join(tmp, "sysres")
                subprocess.check_call([shutil.which("cc"), "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-o", exe,
                                       "-include", os.path.join(tmp, "prep.h"), os.path.join(HERE, "sysres_host.c")])

                def lines(word, home):
                    return subprocess.run([exe, "%08x" % word, home], stdout=subprocess.PIPE, universal_newlines=True,
                                          check=True, timeout=10).stdout.strip().split("\n")
                lite = lines(0, "lite")
                self.assertEqual(lite[:5], ["mask", "r32 0600026c", "r32 060003c0", "chgsysck 0", "jsr 060003c8"], g)
                self.assertEqual(lite.count("chgsysck 0"), 1, g)
                for word, home in ((0x060003C0, "sealed"), (0x060003C0, "broken"), (0x060003C0, "lite"), (0, "sealed"),
                                   (0, "lite-bad")):
                    self.assertFalse([l for l in lines(word, home) if l.startswith("chgsysck")], (g, word, home))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
