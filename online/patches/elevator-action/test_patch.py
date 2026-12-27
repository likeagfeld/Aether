#!/usr/bin/env python3
"""mkelev: every place it changes is another one, and a program that is not the one it was written for is refused.
  /usr/bin/python3 -m unittest test_patch"""
import re
import unittest
from pathlib import Path

import mkelev

HERE = Path(__file__).resolve().parent
HOOK = (HERE / "hook.c").read_text()
GUARD = 0x06002800, 0x06002D48          # Aether's return code


class Patch(unittest.TestCase):
    def test_no_place_is_named_twice(self):
        places = [a for a, _, _ in mkelev.LITS] + [a for a, _ in mkelev.SESSION]
        self.assertEqual(len(places), len(set(places)))
        self.assertTrue(all(a % 4 == 0 and mkelev.EXE_BASE <= a < mkelev.EXE_BASE + mkelev.EXE_SIZE for a in places))

    def test_another_program_is_refused(self):
        sym = {n: mkelev.HOOK_BASE for _, _, n in mkelev.LITS}
        for size in (mkelev.EXE_SIZE, mkelev.EXE_SIZE + 4):
            with self.assertRaises(SystemExit):
                mkelev.change(bytearray(size), sym)

    def test_the_builder_checks_every_place_hook_boot_changes(self):
        table = HOOK[HOOK.index("SESSION[] = {"):]
        named = {int(a, 16): what for a, what in re.findall(r"\{ (0x[0-9A-F]{8}), \(unsigned long\)&?([\w.]+) \}", table)}
        ours = {0x0609EAB5: "G.loading", 0x060C98FC: "G.seek", 0x06008CBC: "hook_yield", 0x0609FD14: "G.stereo"}
        self.assertEqual(named, {a: ours[v] for a, v in mkelev.SESSION})

    def test_the_fresh_save_is_open(self):
        for off, old, new in mkelev.UNLOCK:
            self.assertEqual(len(old), len(new))
            self.assertFalse(any(off <= a - mkelev.EXE_BASE < off + len(old) for a, _, _ in mkelev.LITS))

    def test_the_hook_stays_out_of_aethers_return_code(self):
        self.assertGreaterEqual(mkelev.HOOK_BASE, GUARD[1])
        self.assertIn("_bss_max = 0x%08X;" % GUARD[0], (HERE / "hook.ld").read_text())

    def test_a_lost_call_goes_back_to_the_room(self):
        self.assertRegex(HOOK, r"(?m)^#define LS_DROP_RESETS")

    def test_the_saves_names_are_as_long(self):
        self.assertEqual(len(mkelev.SAVE[1]), len(mkelev.SAVE[2]))


if __name__ == "__main__":
    unittest.main()
