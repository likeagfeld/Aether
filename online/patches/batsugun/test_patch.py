#!/usr/bin/env python3
"""mkbats: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import re
import unittest
from pathlib import Path

import mkbats

HERE = Path(__file__).resolve().parent
HOOK = (HERE / "hook.c").read_text()
GUARD = 0x06002800, 0x06002D48          # Aether's return code
LIST_AT, LIST_END, VRAM_AT, VRAM_FREE = 0x060BC000, 0x060BFF00, 0x80, 0x4000


class Patch(unittest.TestCase):
    def places(self):
        return [(a, 4) for a, _, _ in mkbats.LITS] + [(a, len(b)) for a, b in mkbats.SESSION] + [
            (mkbats.LIST_COPY[0], 4), (mkbats.SAVE_AT, 12), (mkbats.TEXT2, mkbats.TEXT2_END - mkbats.TEXT2)]

    def test_no_place_is_changed_twice(self):
        end = 0
        for a, n in sorted(self.places()):
            self.assertGreaterEqual(a, end)
            end = a + n
        self.assertLessEqual(end, 0x060AC168)

    def test_another_program_is_refused(self):
        sym = {"_hook_start": mkbats.HOOK_BASE, "_hook_end": mkbats.HOOK_BASE + 4, "_text2": mkbats.TEXT2,
               "_text2_end": mkbats.TEXT2 + 4, "_bss_end": 0x06002200}
        with self.assertRaisesRegex(SystemExit, "not the one"):
            mkbats.change(bytearray(688488), bytes(8), sym)

    def test_the_builder_checks_every_place_the_hook_changes(self):
        named = {int(re.search(r"#define %s\s+0x([0-9A-F]{8})" % n, HOOK)[1], 16) for n in re.findall(r"\bW\((\w+)\) = ", HOOK)}
        self.assertEqual(named, {a for a, _ in mkbats.SESSION})

    def test_the_picture_lists_end_reaches_vdp1(self):
        size = int.from_bytes(mkbats.LIST_COPY[2], "big")
        self.assertGreaterEqual(LIST_AT + size, LIST_END + 32)
        self.assertLessEqual(VRAM_AT + size, VRAM_FREE)

    def test_the_hook_stays_out_of_aethers_return_code(self):
        self.assertGreaterEqual(mkbats.HOOK_BASE, GUARD[1])
        self.assertEqual(mkbats.AETHER_STUB, GUARD[0])
        self.assertIn("_bss_max = 0x06002800;", (HERE / "hook.ld").read_text())

    def test_a_lost_call_goes_back_to_the_room(self):
        self.assertRegex(HOOK, r"(?m)^#define LS_DROP_RESETS")

    def test_the_saves_names_are_as_long(self):
        self.assertEqual(len(mkbats.SAVE[0]), len(mkbats.SAVE[1]))


if __name__ == "__main__":
    unittest.main()
