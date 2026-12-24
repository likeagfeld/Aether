#!/usr/bin/env python3
"""What a console takes of a session's save: bupraw_session / bupraw_block (cbupraw_main.c) and sbc_save_get
(csbc_main.c) against a helper that sends whatever it likes.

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
NAME, MAX = "GAREGGA_ON", 0x14D0
NONE, FAILED = -1, -2       # sbc.h SB_SAVE_*
STALE = b"SAV1" + struct.pack(">HH", 16, 1)     # cbupraw_main.c's earlier session: a 16-byte save, own


def save(name=b"GAREGGA_ON", data=b"\x5a" * 200, size=None):
    return (name.ljust(12, b"\0") + b"comment".ljust(11, b"\0") + b"\1" + struct.pack(">II", 0x01785B03,
            len(data) if size is None else size) + bytes(4) + data)


class Session(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.tmp, "bupraw")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Werror", "-D_POSIX_C_SOURCE=200809L", "-I", SB, "-o", cls.exe,
                               os.path.join(HERE, "cbupraw_main.c"),
                               os.environ.get("BUPRAW_UNDER_TEST") or os.path.join(SB, "bupraw.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def take(self, blob, got=None, own=0, name=NAME, cap=36 + MAX):
        """(bupraw_session's answer, the block the hook finds) for a save of got bytes (-1: the helper had none)."""
        got = len(blob) if got is None else got
        out = subprocess.run([self.exe, "--session", name, str(cap), str(got), str(own), blob.hex()],
                             stdout=subprocess.PIPE, check=True).stdout.split()
        return int(out[0]), bytes.fromhex(out[1].decode())

    def none(self, own=0):
        return (0, b"SAV1" + struct.pack(">HH", 0, own))

    def test_the_hosts_save_is_staged_whole(self):
        s = save()
        self.assertEqual(self.take(s), (len(s), b"SAV1" + struct.pack(">HH", 200, 0) + s))
        self.assertEqual(self.take(s, own=1), (len(s), b"SAV1" + struct.pack(">HH", 200, 1) + s))
        full = save(data=b"\x33" * MAX)
        self.assertEqual(self.take(full)[0], 36 + MAX)

    def test_no_save_still_arms_the_hook_and_an_earlier_block_is_gone(self):
        """S6: with no block the hook's backup RAM calls are the console's own; an earlier session's stays armed."""
        self.assertEqual(self.take(b"", got=-1), self.none())
        self.assertNotEqual(self.take(b"", got=-1)[1][:8], STALE)
        self.assertEqual(self.take(b"", got=0, own=1), self.none(own=1))      # a host with none still writes its own
        self.assertEqual(self.take(save(data=b""))[1], self.none()[1])        # a BupDir alone: no file

    def test_a_save_of_another_name_is_no_save(self):
        """S5: the retail game's name, a longer one, a shorter one."""
        for name in (b"B_GAREGGA__", b"GAREGGA_ONX", b"GAREGGA_O", b"garegga_on", b""):
            self.assertEqual(self.take(save(name=name)), self.none(), name)
        self.assertEqual(self.take(save(name=b"VFIGHTER_ON"), name="VFIGHTER_ON")[0], 236)      # 11 characters

    def test_a_save_whose_sizes_disagree_is_no_save(self):
        """S5: the BupDir's data size against the bytes that came, and those against the disc's own size."""
        self.assertEqual(self.take(save(size=199)), self.none())
        self.assertEqual(self.take(save(size=201)), self.none())
        self.assertEqual(self.take(save(size=0x10000 + 200)), self.none())
        self.assertEqual(self.take(save(data=b"\x33" * (MAX + 1))), self.none())
        self.assertEqual(self.take(save()[:35]), self.none())
        self.assertEqual(self.take(save(), own=1), (236, b"SAV1" + struct.pack(">HH", 200, 1) + save()))
        self.assertEqual(self.take(save(size=199), own=1), self.none(own=1))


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
        self.assertEqual(self.get(400, lambda off, n: struct.pack(">BHH", 0, 0, 0))[0], NONE)
        self.assertEqual(self.get(299, lambda off, n: struct.pack(">BHH", 1, 300, off) + blob[off:off + n])[0], FAILED)

    def test_only_the_helpers_word_is_no_save(self):
        blob = bytes(range(200))

        def then(second):               # the first piece as it should be, then `second`
            return self.get(400, lambda off, n: struct.pack(">BHH", 2, 200, 0) + blob[:100] if off == 0 else second)
        self.assertEqual(then(struct.pack(">BHH", 0, 0, 0))[:3], (FAILED, 0, 0))     # the session ended meanwhile
        self.assertEqual(then(struct.pack(">BHH", 2, 200, 0) + blob[:100])[0], FAILED)      # another offset
        self.assertEqual(then(struct.pack(">BHH", 2, 200, 100))[0], FAILED)                 # no byte in it
        self.assertEqual(then(b"")[0], FAILED)
        self.assertEqual(self.get(400, lambda off, n: b"\0\0\0")[0], FAILED)                # too short to be the word
        self.assertEqual(self.get(400, lambda off, n: struct.pack(">BHH", 2, 0, 0)), (0, 1, 0, b""))    # an empty one

    def test_a_piece_past_the_total_is_refused_and_nothing_lands_past_the_buffer(self):
        got = self.get(10, lambda off, n: struct.pack(">BHH", 1, 10, off) + b"\x77" * 121)
        self.assertEqual(got[:3], (FAILED, 0, 0))
        blob = b"\x66" * 150

        def last_long(off, n):          # the second piece runs 21 bytes past the 150
            return struct.pack(">BHH", 1, 150, off) + (blob[:100] if off == 0 else b"\x77" * 71)
        self.assertEqual(self.get(150, last_long)[:3], (FAILED, 0, 0))

    def test_a_total_that_changes_between_pieces_is_refused(self):
        def shrink(off, n):
            return struct.pack(">BHH", 1, 200 if off == 0 else 150, off) + b"\x55" * (100 if off == 0 else 50)
        self.assertEqual(self.get(400, shrink)[0], FAILED)

        def grow(off, n):
            return struct.pack(">BHH", 1, 150 if off == 0 else 400, off) + b"\x55" * 100
        self.assertEqual(self.get(400, grow)[0], FAILED)


if __name__ == "__main__":
    unittest.main()
