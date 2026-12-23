#!/usr/bin/env python3
"""launch.c's session record (the 0x80 bytes a relay disc's library reads at 0x06002F00), built on the host and checked
against the field table written out here.  /usr/bin/python3 -m unittest -v test_launch"""

import os
import shutil
import struct
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
LAUNCH = os.environ.get("LAUNCH_UNDER_TEST") or os.path.join(REPO, "sb", "launch.c")
LIB, REDIAL, INIT = 0x06002F00, 0x002E2F80, 0x002E2E00


def expected(seed, game, master, keep, local, remote, dial):
    rec = bytearray(0x80)
    rec[0:8] = struct.pack(">II", seed, game)
    rec[0x1C:0x20] = struct.pack(">I", REDIAL if dial else 0)
    rec[0x20:0x28] = struct.pack(">II", LIB + 0x30, LIB + 0x31 + len(local))
    rec[0x28:0x2C] = bytes((2, master, 0 if keep else 1, 4))
    rec[0x2C:0x30] = struct.pack(">I", INIT)
    if 0x31 + len(local) + len(remote) + 1 <= 0x80:
        rec[0x30:0x30 + len(local)] = local.encode()
        rec[0x31 + len(local):0x31 + len(local) + len(remote)] = remote.encode()
    return bytes(rec)


class Record(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "claunch")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-DLAUNCH_HOST", "-I",
                               os.path.join(REPO, "sb"), "-o", cls.exe, os.path.join(HERE, "claunch_main.c"), LAUNCH])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rec(self, *a):
        args = ["%08x" % a[0], "%08x" % a[1], str(int(a[2])), str(int(a[3])), a[4], a[5], a[6] or "-"]
        return bytes.fromhex(subprocess.run([self.exe] + args, stdout=subprocess.PIPE, universal_newlines=True,
                                            check=True).stdout.strip())

    def test_every_field(self):
        for case in ((0x1234ABCD, 0x00475201, 1, 0, "SATURN-IO", "PEER", "ATDT7926"),
                     (0xFFFFFFFF, 0x00010004, 0, 1, "A", "BBBBBBBBBBBB", None),
                     (1, 2, 1, 1, "X" * 40, "Y" * 40, "D")):
            self.assertEqual(self.rec(*case), expected(*case), case)


if __name__ == "__main__":
    unittest.main()
