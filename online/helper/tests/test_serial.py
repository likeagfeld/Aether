#!/usr/bin/env python3
"""Every disc opens the modem's UART at the call's speed (sbdte.h), and the lockstep hooks keep the UART the switchboard
left. /usr/bin/python3 -m unittest -v test_serial"""

import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SB_REPO") or os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")                                   # the switchboard's code
PROGRAMS = ("main.c", "lobby/main.c", "linktest/main.c")
HOOKS = sorted(d for d in os.listdir(os.path.join(REPO, "patches")) if os.path.exists(os.path.join(REPO, "patches", d, "hook.c")))


def read(path):
    with open(os.path.join(REPO if path.startswith("patches/") else SB, path)) as f:
        return f.read()


def configs(src):
    """Each saturn_io config's lines, from SATURN_IO_DEFAULTS to its saturn_io_init."""
    return re.findall(r"saturn_io_config_t cfg = SATURN_IO_DEFAULTS;(.*?)saturn_io_init\(&cfg\)", src, re.S)


class Divisor(unittest.TestCase):
    def test_the_default_is_14400_and_only_a_sega_netlink_is_faster(self):
        with open(os.path.join(REPO, "linkspeed.h")) as f:
            h = f.read()
        val = dict(re.findall(r"^#define (LINK_\w+)\s+(\w+)", h, re.M))
        self.assertEqual((val["LINK_14400"], val["LINK_28800"]), ("8u", "4u"))
        self.assertEqual((val["LINK_MODEM"], val["LINK_MISTER"], val["LINK_EMULATOR"], val["LINK_SEGA_NETLINK"]),
                         ("LINK_14400", "LINK_14400", "LINK_MISTER", "LINK_28800"))

    def test_every_config_takes_the_calls_speed(self):
        want = {"main.c": ["LINK_MODEM", "dte_held(&g_dte)", "div"], "lobby/main.c": ["div"], "linktest/main.c": ["div"]}
        for path in PROGRAMS:
            got = [re.search(r"cfg\.advanced\.fixed_baud_divisor = (.*?);", c).group(1) for c in configs(read(path))]
            self.assertEqual(got, want[path], path)             # main.c: its own call, a call left up, the helper's dial

    def test_every_program_joins_drops_and_reports_the_same_way(self):
        for path in PROGRAMS:
            src = read(path)
            self.assertEqual(len(re.findall(r"dte_held\(&g_dte\)", src)), 1, path)
            for call in ("dte_reattach(&g_dte, rejoin)", "dte_drop(&g_dte, ", "dte_report(&g_dte);"):
                self.assertIn(call, src, path)
            self.assertNotIn("sbc_reattach_marker", src, path)
        for path in PROGRAMS[:2]:
            self.assertRegex(read(path), r"dte_dial\(&g_dte, dial_open(_late)?\)", path)       # dial_open_late: test_dial
            self.assertIn("dte_dialled(&g_dte, on);", read(path), path)

    def test_the_link_tests_own_dial_starts_at_14400(self):
        src = read("linktest/main.c")
        m = re.search(r"k_dte_div\[\] = \{ (\w+), (\d+), (\d+),", src)
        self.assertEqual(m.groups(), ("LINK_MODEM", "4", "3"))            # 28800 and 38400 stay for the lab
        self.assertRegex(src, r'k_dte\[\] = \{ "14400 \(div 8\)", "28800 \(div 4\)", "38400 \(div 3\)"')
        self.assertIn("g_dte = (dte_t){ .div = LINK_MODEM, .src = LINK_DEFAULT };", src)

    def test_no_lockstep_hook_sets_a_divisor(self):
        for path in ["patches/common/lsnet.h"] + ["patches/%s/hook.c" % h for h in HOOKS]:
            src = read(path)
            src = src.replace("LCR, ls_rd(LCR) & 0x7F", "")               # DLAB cleared, the latch not written
            src = re.sub(r"(?m)^#define LCR 12$", "", src)
            self.assertNotRegex(src, r"\bDLL\b|\bDLM\b|LS_LCR|\bLCR\b", path)


if __name__ == "__main__":
    unittest.main()
