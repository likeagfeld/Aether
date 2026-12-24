"""Aether's in-game-reset stub across a session (sfa_igr.h through host_igr.c): the game's buffer from 0x06002000 takes
the stub home 0x06002800-0x06002D47 (the BIOS's backup library at the boot, every file load, the second CPU's unpacker
all through play), so the guard's seal check failed and A+B+C+Start reset the console (the call lost). hook_boot keeps a
copy; ls_sysres waits for the second CPU's job to end, then puts the copy back before its jump to the guard,
and only a copy that still sums to the seal.

  /usr/bin/python3 -m unittest -v test_sfa_igr          (needs a host cc)"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CC = shutil.which(os.environ.get("CC", "cc"))
SRC = None                          # prove_fail.py: a mutated sfa_igr.h
SEAL = "ffffffa5"


def run(lines):
    d = Path(tempfile.mkdtemp())
    try:
        shutil.copy(HERE / "host_igr.c", d)
        (d / "sfa_igr.h").write_text(SRC if SRC is not None else (HERE / "sfa_igr.h").read_text())
        exe = d / "host_igr"
        subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(d / "host_igr.c")],
                       check=True, capture_output=True)
        out = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True,
                             text=True, check=True, timeout=10).stdout          # a wait with no end: a failure
        return out.split("\n")[:len(lines)]
    finally:
        shutil.rmtree(str(d), ignore_errors=True)


@unittest.skipUnless(CC, "no host cc")
class Igr(unittest.TestCase):
    def test_a_kept_stub_is_put_back_over_the_games_data(self):
        out = run(["seal", "keep", "load", "home", "leave 1000", "home"])
        self.assertEqual(out[3].split()[0], "0")                   # the game's data: not the stub
        self.assertEqual(out[4], "1 1")                            # an idle second CPU: one read of its job word
        self.assertEqual(out[5], "1 " + SEAL)                      # byte for byte, and the guard's sum is the seal

    def test_a_damaged_copy_is_never_put_back(self):
        for at in (0, 1, 170, 337):
            out = run(["seal", "keep", "load", "damage %d" % at, "leave 1000", "home"])
            self.assertEqual(out[4].split()[0], "0", at)
            self.assertEqual(out[5].split()[0], "0", at)          # the home is left as the game left it

    def test_no_copy_kept_puts_nothing_back(self):
        out = run(["load", "leave 1000", "home"])
        self.assertEqual(out[1].split()[0], "0")
        self.assertEqual(out[2].split()[0], "0")

    def test_the_put_waits_for_the_second_cpus_job(self):
        """Its unpacker writes over the home until its job is over: a put before that would be written over again."""
        for busy in (1, 7, 999):
            out = run(["seal", "keep", "load", "busy %d" % busy, "leave 1000", "home"])
            self.assertEqual(out[4], "1 %d" % (busy + 1), busy)
            self.assertEqual(out[5], "1 " + SEAL, busy)

    def test_a_second_cpu_that_never_ends_puts_nothing_back(self):
        out = run(["seal", "keep", "load", "busy -1", "leave 1000", "home"])
        self.assertEqual(out[4], "0 1001")                         # the spins, then no put: the guard resets
        self.assertEqual(out[5].split()[0], "0")
        out = run(["seal", "keep", "load", "busy 1001", "leave 1000", "home"])
        self.assertEqual(out[4], "0 1001")                         # one read too late


if __name__ == "__main__":
    unittest.main()
