#!/usr/bin/env python3
"""Every disc opens the NetLink's UART at one divisor, sbc.h's SB_UART_DIVISOR (8: 14400), and the lockstep hooks keep
the UART the switchboard left. /usr/bin/python3 -m unittest -v test_serial"""

import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")                                   # the switchboard's code
PROGRAMS = ("main.c", "lobby/main.c", "linktest/main.c")
HOOKS = ("winter-heat", "bomberman", "die-hard", "guardian-heroes", "megamix", "death-tank", "fighting-vipers")


def read(path):
    with open(os.path.join(REPO if path.startswith("patches/") else SB, path)) as f:
        return f.read()


def configs(src):
    """Each saturn_io config's lines, from SATURN_IO_DEFAULTS to its saturn_io_init."""
    return re.findall(r"saturn_io_config_t cfg = SATURN_IO_DEFAULTS;(.*?)saturn_io_init\(&cfg\)", src, re.S)


class Divisor(unittest.TestCase):
    def test_the_shared_divisor_is_14400(self):
        m = re.search(r"^#define SB_UART_DIVISOR (\d+)\b", read("sbc.h"), re.M)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), 8)

    def test_every_config_pins_the_shared_divisor(self):
        n = 0
        for path in PROGRAMS:
            src = read(path)
            for cfg in configs(src):
                n += 1
                plain = re.sub(r"#ifdef LT_FAST_DTE.*?#else", "", cfg, flags=re.S)
                if path == "linktest/main.c":   # a lab DIAL may pick its divisor; every other dial is the shared one
                    self.assertIn("cfg.advanced.fixed_baud_divisor = s_div;", plain, path)
                    self.assertIn("static uint8_t s_div = SB_UART_DIVISOR;", src)
                else:
                    self.assertIn("cfg.advanced.fixed_baud_divisor = SB_UART_DIVISOR;", plain, path)
        self.assertEqual(n, 5)          # main.c's own call, link open, helper dial; the lobby's; the link test's

    def test_the_link_tests_serial_row_starts_at_the_shared_divisor(self):
        src = read("linktest/main.c")
        m = re.search(r"k_dte_div\[\] = \{ (\w+), (\d+), (\d+),", src)
        self.assertEqual(m.groups(), ("SB_UART_DIVISOR", "4", "3"))       # 28800 and 38400 stay for the lab
        self.assertRegex(src, r'k_dte\[\] = \{ "14400 \(div 8\)", "28800 \(div 4\)", "38400 \(div 3\)"')

    def test_a_room_program_for_a_modem_test_is_asked_for(self):
        """sb/Makefile ROOMS: none by default, and main.o alone is compiled again, so its three calls (one name, above)
        dial and re-attach at one divisor and the default program is what it was."""
        mk = read("Makefile")
        self.assertRegex(mk, r"(?m)^ROOMS \?=$")
        self.assertEqual(re.findall(r"^(\S+): .*\n(?:\t.*\n)*?\t.*-DSB_UART_DIVISOR=", mk, re.M), ["$(BUILDDIR)/room-%.o"])
        self.assertEqual(mk.count("-DSB_DIAL_COMP_OFF"), 1)
        self.assertRegex(read("sbc.h"), r"#ifndef SB_UART_DIVISOR.*\n#define SB_UART_DIVISOR 8\n#endif")
        for path in ("sbc.c", "nlc.c", "satret.c", "satlaunch.c"):      # shared with it: none may depend on the divisor
            self.assertNotIn("SB_UART_DIVISOR", read(path), path)

    def test_a_room_programs_comp_off_goes_between_the_reset_and_the_dial(self):
        src = read("main.c")
        dial = src[src.index("static bool helper_dial(void)"):]
        at = [dial.index(s) for s in ("nlc_modem_reset(0);", "#ifdef SB_DIAL_COMP_OFF", 'nlc_cmd("AT%C0", 0, 0);',
                                      "#endif", "saturn_io_connect()")]
        self.assertEqual(at, sorted(at))
        self.assertEqual(src.count("%C0"), 1)

    def test_no_lockstep_hook_sets_a_divisor(self):
        for path in ["patches/common/lsnet.h"] + ["patches/%s/hook.c" % h for h in HOOKS]:
            src = read(path)
            self.assertNotRegex(src, r"DLAB|\bDLL\b|\bDLM\b|LS_LCR|\bLCR\b", path)


if __name__ == "__main__":
    unittest.main()
