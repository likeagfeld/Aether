#!/usr/bin/env python3
"""sh2asm.py: encodings from the SH-2 programming manual, the pool, and what it must refuse.

  /usr/bin/python3 -m unittest -v test_sh2asm"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sh2asm import assemble  # noqa: E402


class Words(unittest.TestCase):
    def test_each_instruction_it_knows(self):
        for line, word in (
                ("mov #-128,r2", "E280"), ("mov r12,r4", "64C3"), ("add #16,r5", "7510"), ("add r7,r4", "347C"),
                ("mov.l @r7,r1", "6172"), ("mov.b @r1,r0", "6010"), ("mov.l r0,@r5", "2502"), ("mov.l @r4+,r3", "6346"),
                ("mov.l r8,@-r15", "2F86"), ("mov.l r3,@(12,r5)", "1533"), ("mov.l @(4,r5),r9", "5951"),
                ("mov.w @(r0,r7),r1", "017D"), ("mov.w r1,@(r0,r7)", "0715"), ("mov.l r13,@(r0,r12)", "0CD6"),
                ("mov.b r0,@(2,r1)", "8012"), ("mov.w @(4,r1),r0", "8512"), ("mov.l @(72,gbr),r0", "C612"),
                ("mov.l r0,@(72,gbr)", "C212"), ("tst r2,r1", "2128"), ("tst #128,r0", "C880"), ("cmp/eq r0,r2", "3200"), ("cmp/ge r0,r1", "3103"),
                ("extu.b r2,r2", "622C"), ("exts.w r2,r2", "622F"), ("dt r6", "4610"), ("shll2 r0", "4008"),
                ("jsr @r0", "400B"), ("jmp @r1", "412B"), ("sts.l pr,@-r15", "4F22"), ("lds.l @r15+,pr", "4F26"),
                ("rts", "000B"), ("nop", "0009")):
            self.assertEqual(assemble(0x06004000, line)[0].hex().upper(), word, line)

    def test_branches_and_the_pool(self):
        code, at = assemble(0x06004002, """
            start: bra end          ; over the pool
                   nop
                   .pool
            loop:  mov.l =0x12345678,r1
                   mov.l =end,r2
                   mov.l =0x12345678,r3
                   bf loop
            end:   bt/s start
                   nop""")
        self.assertEqual(at, {"start": 0x06004002, "loop": 0x06004006, "end": 0x0600400E})
        self.assertEqual(code.hex().upper(), "A004" "0009" "D103" "D203" "D302" "8BFB" "8DF8" "0009" "0009" "12345678" "0600400E"
                         .replace(" ", ""))

    def test_it_refuses_what_does_not_fit(self):
        for line in ("mov #200,r0", "mov.l @(64,r1),r2", "mov.l @(2,r1),r2", "mov.b @(1,r2),r3", "add r1,r16", "tst #1,r1", "bt far\n" + "nop\n" * 200
                     + "far: nop", "frob r1"):
            with self.assertRaises((ValueError, KeyError), msg=line):
                assemble(0x06004000, line)


if __name__ == "__main__":
    unittest.main()
