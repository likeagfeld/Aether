#!/usr/bin/env python3
"""Break bc_logic.h or hook.c one way at a time and check test_bc.py's named case or source rule fails each time.

  /usr/bin/python3 prove_fail.py"""

import io
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bc as t  # noqa: E402

L = "bc_logic.h"
# (the case it must fail, file, old text, new text)
MUTATIONS = [
    ("local", L, "if ((r[0] & 0xE0) || !(r[0] & 0x0E))", "if (r[0] != 0x02)"),
    ("local", L, "if ((r[0] & 0xE0) || !(r[0] & 0x0E))", "if (r[0] != 0x02 && r[0] != 0x15)"),
    ("local", L, "if ((r[0] & 0xE0) || !(r[0] & 0x0E))", "if (r[0] == 0xFF)"),
    ("local", L, "if ((r[0] & 0xE0) || !(r[0] & 0x0E))", "if (r[0] & 0xC0)"),
    ("local", L, "if ((r[0] & 0xE0) || !(r[0] & 0x0E))", "if (r[0] & 0xF0)"),
    ("local", L, "if ((r[0] & 0xE0) || !(r[0] & 0x0E))", "if (r[0] & 0xE0)"),
    ("local", L, "!(r[0] & 0x0E)", "!(r[0] & 0x0F)"),
    ("local", L, "!(r[0] & 0x0E)", "!r[0]"),
    ("local", L, "~(r[2] << 8 | r[3]) & 0xFFF8", "~(r[2] << 8 | r[3])"),
    ("local", L, "~(r[2] << 8 | r[3])", "(r[2] << 8 | r[3])"),
    ("local", L, "r[2] << 8 | r[3]", "r[3] << 8 | r[2]"),
    ("game", L, "    if (b == BC_SYNC || b == BC_ABSENT)\n        return 0;\n", ""),
    ("game", L, "if (b == BC_SYNC || b == BC_ABSENT)", "if (b == BC_SYNC)"),
    ("game", L, "return b & 0xFFF8;", "return b;"),
    ("record", L, "if (k < seats && k < BC_TAP)", "if (k < seats)"),
    ("record", L, "if (k < seats && k < BC_TAP)", "if (k <= seats && k < BC_TAP)"),
    ("record", L, "        id = 0x02;\n", "        id = 0x15;\n"),
    ("record", L, "d = (unsigned short)~bc_game(pad);", "d = (unsigned short)~pad;"),
    ("record", L, "    unsigned char id = 0xFF;\n", "    unsigned char id = 0x00;\n"),
    ("record", L, "    r[4] = r[5] = r[6] = r[7] = 0xFF;\n}", "}"),
    ("record", L, "    for (i = 0; i < BC_REC; i++)\n        r[i] = 0;\n", ""),
]

# (Source test method, old text in hook.c, new text)
SOURCE_MUTATIONS = [
    ("test_the_table_is_word_aligned", " __attribute__((aligned(4)))", ""),
    ("test_session_table_literals", "0x060237C0, 0x060328D0,", "0x060237C0,"),
    ("test_session_table_literals", "    per_point((unsigned long)&G.per);\n", ""),
    ("test_a_lost_call_goes_back_to_the_room", "#define LS_DROP_RESETS ", "#define LS_DROP_RESET "),
    ("test_a_lost_call_goes_back_to_the_room", "    ls_next();\n    take();", "    ls_next();\n    if (S.seats)\n        take();"),
    ("test_a_run_is_after_slsynch", "    SYNCH();\n    if (S.armed)\n        step();", "    if (S.armed)\n        step();\n    SYNCH();"),
    ("test_the_clock_moves_by_frames", "    NOW = PREV + fields;", "    NOW = VBLANKS;"),
    ("test_the_clock_moves_by_frames", "limit(3 + PLAY_ADJ);", "limit(3);"),
    ("test_a_dead_uart_is_a_lost_call", "#define LS_LSR_GONE 120 ", "#define LS_LSR_GONE 0 "),
    ("test_the_clock_moves_by_frames", "limit(1 - MENU_ADJ);", "limit(1);"),
    ("test_arm_starts_the_clock_at_zero_and_seeds_rand", "G.clock = NOW = PREV = IDLE_STAMP = 0;", "G.clock = 0;"),
    ("test_arm_starts_the_clock_at_zero_and_seeds_rand", "    *(volatile unsigned long *)(RAND_REENT + 48) = G.seed;\n",
     ""),
    ("test_no_attract_online", "#define IDLE_MAX   0x0700", "#define IDLE_MAX   0x0708"),
    ("test_no_attract_online", "    if (NOW - IDLE_STAMP > IDLE_MAX)", "    if (0)"),
    ("test_a_movie_never_waits", "    if (G.stopped || now == G.field ||", "    if (G.stopped ||"),
    ("test_a_session_arms_before_its_first_movie", "    if (S.seats && !S.armed)\n        arm();\n    G.offered", "    G.offered"),
    ("test_a_session_arms_before_its_first_movie", "        return stock();\n", "        return S.seats ? 0x0800 : stock();\n"),
    ("test_a_skip_is_every_consoles", "        G.stopped |= POLL_A();\n", ""),
    ("test_a_skip_is_every_consoles", "    MOVIE_PADS[0] = G.stopped;\n", "    MOVIE_PADS[0] = 0;\n"),
    ("test_a_movie_asks_for_its_bundle", "    now = VBLANKS;\n    if (G.stopped", "    now = S.run;\n    if (G.stopped"),
    ("test_a_movie_never_waits", " || !ls_ask(now))\n", ")\n"),
    ("test_a_movie_ends_together", "more |= S.q[(S.run - 1) % LS_QN][k] < LS_PAD_ABSENT;", "more |= 0;"),
    ("test_a_movie_ends_together", "        step_with(LS_PAD_SYNC);\n", "        step();\n"),
    ("test_a_movie_ends_together", "#define LS_SENDS_SYNC ", "#define LS_SENDS_NOTHING "),
    ("test_resets_leave_in_a_session", "    if (S.seats)\n        ls_sysres();\n", ""),
    ("test_the_boot_wait_takes_an_analog_pad_in_a_session",
     "    if (S.seats && *(volatile unsigned long *)per_lit[NPER - 1] == SGL_PER)\n        table();\n", ""),
    ("test_the_boot_wait_takes_an_analog_pad_in_a_session", "    if (S.seats && *(volatile unsigned long *)per_lit[NPER - 1] == SGL_PER)\n",
     "    if (*(volatile unsigned long *)per_lit[NPER - 1] == SGL_PER)\n"),
    ("test_the_boot_wait_takes_an_analog_pad_in_a_session", "    if (S.seats && *(volatile unsigned long *)per_lit[NPER - 1] == SGL_PER)\n",
     "    if (S.seats)\n"),
    ("test_the_boot_wait_takes_an_analog_pad_in_a_session", "per_lit[NPER - 1] == SGL_PER)", "per_lit[3] == SGL_PER)"),
    ("test_the_boot_wait_takes_an_analog_pad_in_a_session", "    table();\n    ls_arm();\n", "    ls_arm();\n"),
    ("test_resets_leave_in_a_session", "ls_leave_watch((local_pad() & LS_LEAVE) == LS_LEAVE);",
     "ls_leave_watch(local_pad() == LS_LEAVE);"),
    ("test_boot_moves_save_and_text2_before_zeroing", "    if (!S.seats || LS_SAVE->len > LS_SAVE_MAX)\n        LS_SAVE->magic = 0;\n",
     ""),
]


def main():
    survived = []
    loader = unittest.TestLoader()
    bad = t.logic_failures()                    # tests that fail by themselves would catch every mutation
    if bad:
        sys.exit("test_bc's cases fail on the unchanged source: %s" % sorted(bad.items()))
    out = io.StringIO()
    names = ["test_bc.Source." + n for n in dict.fromkeys(m[0] for m in SOURCE_MUTATIONS)]
    if not unittest.TextTestRunner(stream=out, verbosity=0).run(loader.loadTestsFromNames(names)).wasSuccessful():
        sys.exit("test_bc.Source fails on the unchanged hook.c:\n" + out.getvalue())
    for case, f, old, new in MUTATIONS:
        bad = t.logic_failures({f: (old, new)})
        if case not in bad:
            survived.append((case, old, new))
    base = (HERE / "hook.c").read_text().replace("\r\n", "\n")
    for name, old, new in SOURCE_MUTATIONS:
        assert base.count(old) == 1, (name, old)
        t.HOOK_SRC = base.replace(old, new)
        r = unittest.TextTestRunner(stream=open("/dev/null" if sys.platform != "win32" else "nul", "w"),
                                    verbosity=0).run(loader.loadTestsFromName("test_bc.Source." + name))
        if r.wasSuccessful():
            survived.append((name, old, new))
    t.HOOK_SRC = None
    n = len(MUTATIONS) + len(SOURCE_MUTATIONS)
    print("%d mutations, %d survived" % (n, len(survived)))
    for s in survived:
        print("  survived:", s)
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
