#!/usr/bin/env python3
"""What a console takes of a session's save: sbc_save_get (csbc_main.c) against a helper that sends whatever it
likes.

  /usr/bin/python3 -m unittest -v test_save_trust      (from helper/tests; needs a host cc)"""

import os
import select
import shutil
import struct
import subprocess
import tempfile
import unittest

import test_lobby

HERE = os.path.dirname(os.path.abspath(__file__))
SB = test_lobby.SB
sb = test_lobby.sb

class Pieces(unittest.TestCase):
    """sbc_save_get against SAVE frames of our own making."""

    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.bin = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.bin, "csbc")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Werror", "-D_POSIX_C_SOURCE=200809L",
                               "-I", os.path.join(HERE, "stub"), "-I", SB, "-o", cls.exe,
                               os.path.join(HERE, "csbc_main.c"),
                               os.environ.get("SBC_UNDER_TEST") or os.path.join(SB, "sbc.c"),
                               os.path.join(SB, "sbframe.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.bin)

    def get(self, cap, answer):
        """saveget CAP, each SAVE? (off, piece size) answered by answer(off, size) -> SAVE's body."""
        to_c, c_in = os.pipe()
        c_out, from_c = os.pipe()
        p = subprocess.Popen([self.exe, str(to_c), str(from_c)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             pass_fds=(to_c, from_c))
        os.close(to_c)
        os.close(from_c)
        dec = sb.Decoder()
        try:
            p.stdin.write(("saveget %d\n" % cap).encode())
            p.stdin.flush()
            while True:
                ready = select.select([p.stdout.fileno(), c_out], [], [], 10)[0]
                self.assertTrue(ready, "no answer")
                if c_out in ready:
                    for t, seq, body in dec.feed(os.read(c_out, 4096)):
                        self.assertEqual(t, sb.T_SAVE_Q)
                        os.write(c_in, sb.encode(sb.T_SAVE, seq, answer(struct.unpack(">H", body[:2])[0], body[2])))
                else:
                    out = p.stdout.readline().decode().split()
                    return int(out[0]), int(out[1]), int(out[2]), bytes.fromhex(out[3]) if len(out) > 3 else b""
        finally:
            p.stdin.close()
            p.wait()
            p.stdout.close()
            os.close(c_in)
            os.close(c_out)

    def test_a_save_comes_whole_in_pieces(self):
        blob = bytes((i * 5 + 1) & 0xFF for i in range(300))
        for has in (1, sb.SAVE_OWN):
            got = self.get(400, lambda off, n: struct.pack(">BHH", has, 300, off) + blob[off:off + n])
            self.assertEqual(got, (300, int(has == sb.SAVE_OWN), 0, blob))
        self.assertEqual(self.get(400, lambda off, n: struct.pack(">BHH", 0, 0, 0))[0], -1)
        self.assertEqual(self.get(299, lambda off, n: struct.pack(">BHH", 1, 300, off) + blob[off:off + n])[0], -1)

    def test_a_piece_past_the_total_is_refused_and_nothing_lands_past_the_buffer(self):
        got = self.get(10, lambda off, n: struct.pack(">BHH", 1, 10, off) + b"\x77" * 121)
        self.assertEqual(got[:3], (-1, 0, 0))
        blob = b"\x66" * 150

        def last_long(off, n):          # the second piece runs 21 bytes past the 150
            return struct.pack(">BHH", 1, 150, off) + (blob[:100] if off == 0 else b"\x77" * 71)
        self.assertEqual(self.get(150, last_long)[:3], (-1, 0, 0))

    def test_a_total_that_changes_between_pieces_is_refused(self):
        def shrink(off, n):
            return struct.pack(">BHH", 1, 200 if off == 0 else 150, off) + b"\x55" * (100 if off == 0 else 50)
        self.assertEqual(self.get(400, shrink)[0], -1)

        def grow(off, n):
            return struct.pack(">BHH", 1, 150 if off == 0 else 400, off) + b"\x55" * 100
        self.assertEqual(self.get(400, grow)[0], -1)


if __name__ == "__main__":
    unittest.main()
