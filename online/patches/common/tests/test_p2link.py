#!/usr/bin/env python3
"""patches/common/p2link.h (the adapter on controller port 2 as a modem) built for the host and run against a model
of the adapter's side (p2link_host.c). Each mutation of the header must make the same run fail.

  python -m unittest -v test_p2link      (from patches/common/tests; needs a host cc: CC, else cc or gcc)"""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CC = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")

# (what is broken, the text, its replacement)
MUTATIONS = (
    ("a chunk on the wire is added to", "        while ((P2.wire || P2.nout == P2_MAX)", "        while ((P2.nout == P2_MAX)"),
    ("the first frame says \"just started\"", "(P2.ready ? 0 : 4));", "(P2.ready ? 0 : 2));"),
    ("a failed knock leaves port 2 in direct mode", "        P2_IOSEL_W(0);\n", ""),
    ("the adapter's CRC is not checked", "    if ((ce & 0xffff) != (unsigned)(in[L + 4] << 8 | in[L + 5]))\n        goto end;\n", ""),
    ("a dead link keeps its carrier", "            P2.cd = 0;\n            P2.seen = 1;\n", "            P2.seen = 1;\n"),
    ("a dead link is still visited", "        else if (P2.nout || !P2.rn) {", "        if (P2.nout || !P2.rn) {"),
    ("a frame without \"line up\"", "P2.rseq >> 1 | 1 | (P2.ready", "P2.rseq >> 1 | (P2.ready"),
    ("the knock is two falls short", "    for (i = 8; i; i--) {", "    for (i = 4; i; i--) {"),
    ("the turn is not flipped on an answer", "        P2.nout = P2.wire = 0;\n        P2.tseq ^= 0x80;", "        P2.nout = P2.wire = 0;"),
)


def header():
    with open(os.path.join(HERE, "..", "p2link.h"), newline="") as f:
        return f.read()


def run(header_text=None, defines=()):
    with tempfile.TemporaryDirectory() as tmp:
        os.mkdir(os.path.join(tmp, "tests"))
        with open(os.path.join(tmp, "p2link.h"), "w", newline="") as f:
            f.write(header() if header_text is None else header_text)
        shutil.copy(os.path.join(HERE, "p2link_host.c"), os.path.join(tmp, "tests"))
        exe = os.path.join(tmp, "p2link_host.exe")
        subprocess.run([CC, "-O1", "-Wall", "-Wextra", "-Werror", *defines, "-o", exe, os.path.join(tmp, "tests", "p2link_host.c")],
                       check=True)
        r = subprocess.run([exe], stdout=subprocess.PIPE, timeout=120)
        return r.returncode, r.stdout.decode()


@unittest.skipUnless(CC, "no host C compiler")
class P2Link(unittest.TestCase):
    def test_the_link_against_the_adapter_model(self):
        for defines in ((), ("-DCD0=1",)):
            code, out = run(defines=defines)
            self.assertEqual((code, out.strip().splitlines()[-1]), (0, "ok"), out)

    def test_every_mutation_fails(self):
        base = header()
        for what, a, b in MUTATIONS:
            with self.subTest(what):
                self.assertEqual(base.count(a), 1, "stale mutation: " + what)
                code, out = run(base.replace(a, b))
                self.assertNotEqual(code, 0, what + " passed:\n" + out)
                self.assertIn("FAIL", out)


if __name__ == "__main__":
    unittest.main()
