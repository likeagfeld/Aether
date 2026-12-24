#!/usr/bin/env python3
"""Break sfa_logic.h, hook.c or sfa_igr.h one way at a time and check test_sfa.py's named case or source rule, or
test_sfa_igr.py's case, fails each time.

  /usr/bin/python3 prove_fail.py          (PROVE_ONLY="wire,game" reruns the mutations of those cases)"""

import os
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_sfa as t  # noqa: E402

L = "sfa_logic.h"
# (the case it must fail, file, old text, new text)
MUTATIONS = [
    ("wire", L, "return (type == 0 && size == 2) || (type == 0x10 && size == 5);", "return type == 0 && size == 2;"),
    ("wire", L, "return (type == 0 && size == 2) || (type == 0x10 && size == 5);", "return type == 0 || type == 0x10;"),
    ("wire", L, "v = (sfa_u16)(~(hi << 8 | lo) & 0xFFF8u);", "v = (sfa_u16)~(hi << 8 | lo);"),
    ("wire", L, "v = (sfa_u16)(~(hi << 8 | lo) & 0xFFF8u);", "v = (sfa_u16)((hi << 8 | lo) & 0xFFF8u);"),
    ("wire", L, "v = (sfa_u16)(~(hi << 8 | lo) & 0xFFF8u);", "v = (sfa_u16)(~(lo << 8 | hi) & 0xFFF8u);"),
    ("wire", L, "        v &= (sfa_u16)~0x2000u;\n", ""),
    ("game", L, "    if (b == 0xFFFF || b == 0xFFFE)\n        return 0;\n", ""),
    ("game", L, "if (b == 0xFFFF || b == 0xFFFE)", "if (b == 0xFFFF)"),
    ("game", L, "    if ((b & SFA_ABCS) == SFA_ABCS)\n        b &= (sfa_u16)~SFA_START;\n", ""),
    ("game", L, "if ((b & SFA_ABCS) == SFA_ABCS)", "if (b & SFA_ABCS)"),
    ("game", L, "#define SFA_START 0x0800u", "#define SFA_START 0x0400u"),
    ("game", L, "return (sfa_u16)(b & 0xFFF8u);", "return b;"),
    ("block", L, "    w[1] = prev;\n", ""),
    ("block", L, "w[2] = (sfa_u16)(pad & ~prev);", "w[2] = pad;"),
    ("block", L, "w[3] = (sfa_u16)(prev & ~pad);", "w[3] = (sfa_u16)(pad & ~prev);"),
    ("block", L, "    sfa_u16 prev = w[0];\n\n    w[0] = pad;", "    sfa_u16 prev = w[1];\n\n    w[0] = pad;"),
    ("arm", L, "    b[0] = 0;\n    b[1] = 2;\n    b[2] = (sfa_u8)seat;\n}", "    b[1] = 2;\n    b[2] = (sfa_u8)seat;\n}"),
    ("arm", L, "    b[1] = 2;\n    b[2] = (sfa_u8)seat;\n}", "    b[0] = 0;\n    b[2] = (sfa_u8)seat;\n}"),
    ("arm", L, "    b[2] = (sfa_u8)seat;\n}", "    b[2] = 0;\n}"),
    ("arm", L, "    b[3] = 0;\n", ""),
    ("arm", L, "    w[0] = w[1] = w[2] = w[3] = 0;", "    w[1] = w[2] = w[3] = 0;"),
    ("arm", L, "    w[0] = w[1] = w[2] = w[3] = 0;", "    w[0] = w[2] = w[3] = 0;"),
    ("arm", L, "    w[0] = w[1] = w[2] = w[3] = 0;", "    w[0] = w[1] = 0;"),
    ("seats", L, "n >= 1 && n <= SFA_SEATS", "n >= 1 && n <= 3"),
    ("seats", L, "(d & 0xFF) == SFA_PADW && ", ""),
    ("seats", L, "(d >> 16) == 0x4C53 && ", ""),
    ("check", L, "(steps << 11 | steps >> 21) ^ ", ""),
    ("check", L, " ^ state ^ ", " ^ "),
    ("check", L, " ^ (pads << 7 | pads >> 25)", ""),
]

KEEP = ("        sfa_igr_keep((const volatile unsigned int *)IGR_HOME_RD, (unsigned int *)IGR_COPY);    /* before the game's\n"
        "                                                                                                  first write there */\n")
ZERO_LOW = "        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);\n"
# (Source test method, old text in hook.c, new text)
SOURCE_MUTATIONS = [
    ("test_offline_patches_nothing", "    if (S.seats && patch_game())\n        S.seats = 0;",
     "    if (patch_game())\n        S.seats = 0;"),
    ("test_offline_patches_nothing", "    LS_SAVE->magic = 0;\n", ""),
    ("test_patch_checks_every_word_before_writing", "    if (W(COOK_CALL) != 0xB2D1)\n        return COOK_CALL;\n",
     ""),
    ("test_patch_checks_every_word_before_writing", "    W(COOK_CALL) = 0x0009;\n", ""),
    ("test_step", "        if (L(SCENE) != SCENE_RUN) {", "        if (0) {"),
    ("test_step", "            ((void (*)(void))COOK)();\n", ""),
    ("test_step", "        L(FRAMES) = 0;\n", ""),
    ("test_step", "        W(RNG) = (unsigned short)G.seed;\n", ""),
    ("test_step", "    while (B(CDDA_BUSY))", "    while (0)"),
    ("test_step", "        for (i = 0; i < SFA_SEATS; i++)\n            sfa_idle((sfa_u8 *)(BLOCK + 12 * i), i);",
     "        for (i = 0; i < 1; i++)\n            sfa_idle((sfa_u8 *)(BLOCK + 12 * i), i);"),
    ("test_step", "            sfa_idle((sfa_u8 *)(BLOCK + 12 * i), i);    /* before the first check: not this console's own pads */\n        ls_arm();",
     "            ;\n        ls_arm();"),
    ("test_step", "        sfa_head((sfa_u8 *)b, i);\n", ""),
    ("test_step", "    S.local = local_pad();\n", ""),
    ("test_step", "    S.run++;\n}", "}"),
    ("test_step", "            sfa_idle((sfa_u8 *)(BLOCK + 12 * i), i);    /* before the first check: not this console's own pads */\n        ls_arm();",
     "            ;\n        ls_arm();\n        for (i = 0; i < SFA_SEATS; i++)\n            sfa_idle((sfa_u8 *)(BLOCK + 12 * i), i);"),
    ("test_fresh_save_is_unlocked", "    B(UNLOCK_MODE) = 1;\n", ""),
    ("test_fresh_save_is_unlocked", "B(UNLOCK_CHARS) = B(UNLOCK_CHARS + 1) = B(UNLOCK_CHARS + 2) = 1;",
     "B(UNLOCK_CHARS) = B(UNLOCK_CHARS + 1) = 1;"),
    ("test_addresses", "#define CDDA_BUSY  0x06055E6C", "#define CDDA_BUSY  0x06055E6D"),
    ("test_addresses", "#define RNG        0x0603613C", "#define RNG        0x06036128"),
    ("test_addresses", "#define SCENE_RUN  8", "#define SCENE_RUN  3"),
    ("test_save", "#define LS_SAVE_MAX  0x7D4", "#define LS_SAVE_MAX  0x700"),
    ("test_lsnet_knobs", "#define LS_DROP_RESETS", "#define LS_KEEPALIVE"),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", "#define LS_GUARD_PREP() igr_put()",
     "#define LS_GUARD_PREP() (void)0"),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", KEEP, ""),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", ZERO_LOW + KEEP, KEEP + ZERO_LOW),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", "(const volatile unsigned int *)SLAVE_JOB, IGR_SPINS);",
     "(const volatile unsigned int *)SLAVE_JOB, 0);"),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", "#define IGR_SPINS 0x200000UL", "#define IGR_SPINS 0x20UL"),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", "#define IGR_COPY  0x002FF400", "#define IGR_COPY  0x002FFC00"),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", "#define IGR_HOME_RD (SFA_IGR_STUB | 0x20000000UL)",
     "#define IGR_HOME_RD SFA_IGR_STUB"),
    ("test_addresses", "#define IGR_COPY  0x002FF400", "#define IGR_COPY  0x002FF800"),
    ("test_addresses", "#define SLAVE_JOB 0x2603E2D0", "#define SLAVE_JOB 0x0603E2D0"),
]

# (test_sfa_igr.Igr case, old text in sfa_igr.h, new text)
IGR_MUTATIONS = [
    ("test_a_kept_stub_is_put_back_over_the_games_data", "    for (i = 0; i < SFA_IGR_LONGS; i++)\n        copy[i] = home[i];",
     "    for (i = 1; i < SFA_IGR_LONGS; i++)\n        copy[i] = home[i];"),
    ("test_a_kept_stub_is_put_back_over_the_games_data", "        copy[i] = home[i];", "        copy[i] = home[0];"),
    ("test_a_kept_stub_is_put_back_over_the_games_data", "    for (i = 0; i < SFA_IGR_LONGS; i++)\n        home[i] = copy[i];",
     "    for (i = 0; i + 1 < SFA_IGR_LONGS; i++)\n        home[i] = copy[i];"),
    ("test_a_kept_stub_is_put_back_over_the_games_data", "    for (i = 0; i < SFA_IGR_LONGS; i++)\n        s += copy[i];",
     "    for (i = 0; i + 1 < SFA_IGR_LONGS; i++)\n        s += copy[i];"),
    ("test_a_kept_stub_is_put_back_over_the_games_data", "#define SFA_IGR_SEAL  0xFFFFFFA5u", "#define SFA_IGR_SEAL  0xFFFFFFA4u"),
    ("test_a_damaged_copy_is_never_put_back", "    if (s != SFA_IGR_SEAL)\n        return 0;\n", ""),
    ("test_no_copy_kept_puts_nothing_back", "    if (s != SFA_IGR_SEAL)\n        return 0;\n", ""),
    ("test_the_put_waits_for_the_second_cpus_job", "return sfa_igr_idle(job, spins) && sfa_igr_put(home, copy);",
     "return sfa_igr_put(home, copy);"),
    ("test_the_put_waits_for_the_second_cpus_job", "return sfa_igr_idle(job, spins) && sfa_igr_put(home, copy);",
     "return sfa_igr_put(home, copy) && sfa_igr_idle(job, spins);"),
    ("test_the_put_waits_for_the_second_cpus_job", "    while (SFA_IGR_RD(job))", "    if (SFA_IGR_RD(job))"),
    ("test_a_second_cpu_that_never_ends_puts_nothing_back", "return sfa_igr_idle(job, spins) && sfa_igr_put(home, copy);",
     "return (sfa_igr_idle(job, spins), sfa_igr_put(home, copy));"),
    ("test_a_second_cpu_that_never_ends_puts_nothing_back", "        if (!spins--)\n            return 0;\n",
     "        if (!spins--)\n            return 1;\n"),
    ("test_a_second_cpu_that_never_ends_puts_nothing_back", "        if (!spins--)", "        if (!--spins)"),
    ("test_a_second_cpu_that_never_ends_puts_nothing_back", "        if (!spins--)\n            return 0;\n",
     "        (void)spins;\n"),                                # no end to the wait: the host run times out
]


def source_fails(method, src):
    t.HOOK_SRC = src
    try:
        with open(os.devnull, "w") as null:
            r = unittest.TextTestRunner(stream=null).run(t.Source(method))
        return not r.wasSuccessful()
    finally:
        t.HOOK_SRC = None


def igr_fails(case, igr):
    import test_sfa_igr as ti
    ti.SRC = igr
    try:
        with open(os.devnull, "w") as null:
            r = unittest.TextTestRunner(stream=null).run(unittest.defaultTestLoader.loadTestsFromName(
                "test_sfa_igr.Igr." + case))
        return not r.wasSuccessful()
    finally:
        ti.SRC = None


def main():
    if not shutil.which("cc"):
        raise SystemExit("no host cc")
    if t.logic_failures():
        raise SystemExit("test_sfa's cases fail on the unchanged source")
    src = (HERE / "hook.c").read_text().replace("\r\n", "\n")
    for method in sorted(set(m for m, _, _ in SOURCE_MUTATIONS)):
        if source_fails(method, src):
            raise SystemExit("%s fails on the unchanged hook.c" % method)
    only = os.environ.get("PROVE_ONLY")
    survived, n = [], 0
    for case, f, old, new in MUTATIONS:
        if only and case not in only.split(","):
            continue
        text = (HERE / f).read_text().replace("\r\n", "\n")
        assert text.count(old) == 1, (f, old)
        caught = case in t.logic_failures({f: (old, new)})
        n += 1
        print("%-10s %-66s %s" % (case, (f + ": " + " ".join(old.split()))[:66], "caught" if caught else "SURVIVED"))
        if not caught:
            survived.append((case, old))
    for method, old, new in SOURCE_MUTATIONS:
        if only and method not in only.split(","):
            continue
        assert src.count(old) == 1, old
        caught = source_fails(method, src.replace(old, new))
        n += 1
        print("%-10s %-66s %s" % (method[5:15], ("hook.c: " + " ".join(old.split()))[:66],
                                  "caught" if caught else "SURVIVED"))
        if not caught:
            survived.append((method, old))
    igr = (HERE / "sfa_igr.h").read_text().replace("\r\n", "\n")
    for case in sorted(set(c for c, _, _ in IGR_MUTATIONS)):
        if igr_fails(case, igr):
            raise SystemExit("test_sfa_igr's %s fails on the unchanged sfa_igr.h" % case)
    for case, old, new in IGR_MUTATIONS:
        if only and case not in only.split(","):
            continue
        assert igr.count(old) == 1, old
        caught = igr_fails(case, igr.replace(old, new))
        n += 1
        print("%-10s %-66s %s" % (case[5:15], ("sfa_igr.h: " + " ".join(old.split()))[:66],
                                  "caught" if caught else "SURVIVED"))
        if not caught:
            survived.append((case, old))
    print("%d mutations, %d survived" % (n, len(survived)))
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
