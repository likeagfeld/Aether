"""Aether's in-game-reset stub across a session (br_igr.h through host_igr.c): the game's file loader reads every load
through 0x06002000-0x06003FFF and overwrote the stub home 0x06002800-0x06002D47, so the guard's seal check failed and
A+B+C+Start reset the console (the call lost). hook_boot keeps a copy in three parts; ls_sysres puts it back before its
jump to the guard, and only a copy that still sums to the seal."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CC = shutil.which(os.environ.get("CC", "cc"))
SRC = None                          # prove_fail.py: a mutated br_igr.h
SEAL = "ffffffa5"


def run(parts, lines):
    d = Path(tempfile.mkdtemp())
    shutil.copy(HERE / "host_igr.c", d)
    (d / "br_igr.h").write_text(SRC if SRC is not None else (HERE / "br_igr.h").read_text())
    exe = d / "host_igr"
    subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(d / "host_igr.c")],
                   check=True, capture_output=True)
    out = subprocess.run([str(exe)] + [str(p) for p in parts], input="\n".join(lines) + "\n", capture_output=True,
                         text=True, check=True).stdout
    return out.split("\n")[:len(lines)]


@unittest.skipUnless(CC, "no host cc")
class Igr(unittest.TestCase):
    def test_a_kept_stub_is_put_back_over_the_loaders_data(self):
        out = run((100, 128, 110), ["seal", "keep", "load", "home", "put", "home"])
        self.assertEqual(out[3].split()[0], "0")                   # the loader's data: not the stub
        self.assertEqual(out[4], "1")
        self.assertEqual(out[5], "1 " + SEAL)                      # byte for byte, and the guard's sum is the seal

    def test_the_parts_go_back_in_order_whatever_their_sizes(self):
        for parts in ((338, 0, 0), (0, 0, 338), (1, 128, 209), (139, 128, 71)):
            out = run(parts, ["seal", "keep", "load", "put", "home"])
            self.assertEqual(out[3:], ["1", "1 " + SEAL], parts)

    def test_a_damaged_copy_is_never_put_back(self):
        for at in (0, 99, 100, 227, 228, 337):
            out = run((100, 128, 110), ["seal", "keep", "load", "damage %d" % at, "put", "home"])
            self.assertEqual(out[4], "0", at)
            self.assertEqual(out[5].split()[0], "0", at)          # the home is left as the loader left it

    def test_no_copy_kept_puts_nothing_back(self):
        out = run((100, 128, 110), ["load", "put", "home"])
        self.assertEqual(out[1], "0")


if __name__ == "__main__":
    unittest.main()
