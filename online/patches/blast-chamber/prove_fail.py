#!/usr/bin/env python3
"""Break bc_logic.h or hook.c one way at a time and check test_bc.py's named case or source rule fails each time.

  /usr/bin/python3 prove_fail.py"""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bc as t  # noqa: E402

L = "bc_logic.h"
# (the case it must fail, file, old text, new text)
MUTATIONS = [
    ("local", L, "if (r[0] != 0x02 && r[0] != 0x15)", "if (r[0] != 0x02)"),
    ("local", L, "if (r[0] != 0x02 && r[0] != 0x15)", "if (r[0] == 0xFF)"),
    ("local", L, "~(r[2] << 8 | r[3]) & 0xFFF8", "~(r[2] << 8 | r[3])"),
    ("local", L, "~(r[2] << 8 | r[3])", "(r[2] << 8 | r[3])"),
    ("local", L, "r[2] << 8 | r[3]", "r[3] << 8 | r[2]"),
    ("game", L, "    if (b == BC_SYNC || b == BC_ABSENT)\n        return 0;\n", ""),
    ("game", L, "if (b == BC_SYNC || b == BC_ABSENT)", "if (b == BC_SYNC)"),
    ("game", L, "    b &= 0xFFF8;\n", ""),
    ("game", L, "    if ((b & BC_ABCS) == BC_ABCS)\n        b &= (unsigned short)~BC_START;\n", ""),
    ("game", L, "if ((b & BC_ABCS) == BC_ABCS)", "if (b & BC_ABCS)"),
    ("game", L, "#define BC_START  0x0800", "#define BC_START  0x0400"),
    ("record", L, "if (k >= seats || k >= BC_TAP)", "if (k >= seats)"),
    ("record", L, "if (k >= seats || k >= BC_TAP)", "if (k > seats || k >= BC_TAP)"),
    ("record", L, "    r[0] = 0x02;\n", "    r[0] = 0x15;\n"),
    ("record", L, "d = (unsigned short)~bc_game(pad);", "d = (unsigned short)~pad;"),
    ("record", L, "        r[0] = 0xFF;\n", "        r[0] = 0x00;\n"),
    ("record", L, "    r[4] = r[5] = r[6] = r[7] = 0xFF;\n}", "}"),
    ("record", L, "    for (i = 0; i < BC_REC; i++)\n        r[i] = 0;\n", ""),
]

# (Source test method, old text in hook.c, new text)
SOURCE_MUTATIONS = [
    ("test_the_table_is_word_aligned", " __attribute__((aligned(4)))", ""),
    ("test_session_table_literals", "0x060237C0, 0x060328D0,", "0x060237C0,"),
    ("test_session_table_literals", "    per_point((unsigned long)&G.per);\n", ""),
    ("test_session_table_literals", "    per_point(SGL_PER);\n", ""),
    ("test_a_run_is_after_slsynch", "    SYNCH();\n    if (S.seats && !S.armed)", "    if (S.seats && !S.armed)"),
    ("test_the_clock_moves_by_frames", "    NOW = PREV + fields;", "    NOW = VBLANKS;"),
    ("test_the_clock_moves_by_frames", "limit(3 + PLAY_ADJ);", "limit(3);"),
    ("test_the_clock_moves_by_frames", "limit(1 - MENU_ADJ);", "limit(1);"),
    ("test_arm_starts_the_clock_at_zero_and_seeds_rand", "G.clock = NOW = PREV = IDLE_STAMP = 0;", "G.clock = 0;"),
    ("test_arm_starts_the_clock_at_zero_and_seeds_rand", "    *(volatile unsigned long *)(RAND_REENT + 48) = G.seed;\n",
     ""),
    ("test_no_attract_online", "#define IDLE_MAX   0x0700", "#define IDLE_MAX   0x0708"),
    ("test_no_attract_online", "    if (NOW - IDLE_STAMP > IDLE_MAX)", "    if (0)"),
    ("test_a_movie_never_waits", "    if (G.stopped || now == G.field)", "    if (G.stopped)"),
    ("test_a_movie_never_waits", "    if (!ls_have()) {", "    if (0) {"),
    ("test_a_sessions_boot_movies_are_skipped", "return S.seats ? BC_START : stock();", "return stock();"),
    ("test_a_sessions_boot_movies_are_skipped", "return S.seats ? BC_START : stock();", "return BC_START;"),
    ("test_a_movie_says_it_waits", "            ls_send_up(LS_STALL | LS_CAPS);\n", ""),
    ("test_a_movie_says_it_waits", "            ls_send_up(LS_STALL | LS_CAPS);\n", "            ls_send_up(LS_CAPS);\n"),
    ("test_a_movie_says_it_waits", "        G.asked = 0;\n", ""),
    ("test_a_movie_says_the_wait_ended", "    if (G.asked && S.v2)\n", "    if (S.v2)\n"),
    ("test_a_movie_says_the_wait_ended", "        ls_send(S.up_pad, LS_CAPS);\n", "        ls_send(S.up_pad, 0);\n"),
    ("test_a_movie_ends_together", "more |= ls_pad_of(k) < LS_PAD_ABSENT;", "more |= 0;"),
    ("test_a_movie_ends_together", "        S.local = LS_PAD_SYNC;\n", "        S.local = local_pad();\n"),
    ("test_a_movie_ends_together", "#define LS_SENDS_SYNC ", "#define LS_SENDS_NOTHING "),
    ("test_resets_leave_in_a_session", "    if (S.seats)\n        ls_sysres();\n", ""),
    ("test_resets_leave_in_a_session", "ls_leave_watch((local_pad() & BC_ABCS) == BC_ABCS);",
     "ls_leave_watch(local_pad() == BC_ABCS);"),
    ("test_boot_moves_save_and_text2_before_zeroing", "    if (!S.seats || LS_SAVE->len > LS_SAVE_MAX)\n        LS_SAVE->magic = 0;\n",
     ""),
]


def main():
    survived = []
    for case, f, old, new in MUTATIONS:
        bad = t.logic_failures({f: (old, new)})
        if case not in bad:
            survived.append((case, old, new))
    loader = unittest.TestLoader()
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
