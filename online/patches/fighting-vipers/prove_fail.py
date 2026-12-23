#!/usr/bin/env python3
"""Break hook.c, fvsave.h and mkfv.py one way at a time, in a copy, and check test_mkfv.py fails each time.

  /usr/bin/python3 prove_fail.py      (after ./build.sh; FV_CUE as for test_mkfv add the disc ones)"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
DISC = bool(os.environ.get("FV_CUE"))

MUTATIONS = [   # (name, file, old, new, needs the disc)
    ("save: any file written in a session", "fvsave.h", "    if (op == LS_B_WRITE && LS_SAVE_ON())",
     "    if (0)", False),
    ("save: the name compared one byte short", "fvsave.h", "i < (int)sizeof(want); i++",
     "i < (int)sizeof(want) - 1; i++", False),
    ("save: GetDate answered from the session", "fvsave.h", "    if (op == FV_B_GETDATE)\n        return LS_SAVE_REAL",
     "    if (0)\n        return LS_SAVE_REAL", False),
    ("save: another name than mkfv.py's", "fvsave.h", '"FVIPER_ON"', '"FVIPER_OM"', False),
    ("hook: a vblank literal left out", "hook.c", "0x06042A58,\n", "\n", False),
    ("hook: a pad record literal left out", "hook.c", "0x06042EF4, ", "", False),
    ("hook: the soft reset's bra one short", "hook.c", "0xA03E,", "0xA03D,", False),
    ("hook: the title's bra elsewhere", "hook.c", "{ 0xA017,", "{ 0xA018,", False),
    ("hook: slSynch's call restored wrong", "hook.c", "0xB064,", "0xB062,", False),
    ("hook: the session copy over the staff roll", "hook.c", "#define LS_SAVE_AT   0x0609E000",
     "#define LS_SAVE_AT   0x060A3800", False),
    ("hook: staged elsewhere", "hook.c", "((struct ls_save *)0x002FC000)", "((struct ls_save *)0x002FD000)", False),
    ("leave: the vblank list keeps the play-time callback", "mkfv.py",
     '    (0x06022B90, 0x0603109C, "_hook_vbl"),          # the boot\'s vblank list entry: the play-time callback\n', "", False),
    ("leave: hook_vbl watches outside a session", "hook.c", "    if (S.armed)\n        ls_leave_field(", "    ls_leave_field(", False),
    ("leave: hook_vbl reads the step's pad", "hook.c", "ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);",
     "ls_leave_field((S.local & LS_LEAVE) == LS_LEAVE);", False),
    ("leave: the play time dropped", "hook.c", "        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n    PLAY_TIME();",
     "        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);", False),
    ("leave: the play time only in a session", "hook.c", "    if (S.armed)\n        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n    PLAY_TIME();",
     "    if (S.armed) {\n        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n    PLAY_TIME(); }", False),
    ("leave: the step does not start the quiet fields", "hook.c", "    ls_leave_step((S.local & LS_LEAVE) == LS_LEAVE);",
     "    ls_leave_watch((S.local & LS_LEAVE) == LS_LEAVE);", False),
    ("leave: with no shared save the BIOS's table, outside the hold", "hook.c",
     "    hook_bup_tbl = S.seats || LS_SAVE_ON() ?", "    hook_bup_tbl = LS_SAVE_ON() ?", False),
    ("save: past the session's end the BIOS's own table", "hook.c",
     "    hook_bup_tbl = S.seats || LS_SAVE_ON() ?", "    hook_bup_tbl = S.seats ?", False),
    ("leave: the save code before lsnet.h, no hold", "hook.c", '#include "lsnet.h"\n', '#include "lssave.h"\n#include "lsnet.h"\n', False),
    ("leave: the step does not watch", "hook.c", "    ls_leave_step((S.local & LS_LEAVE) == LS_LEAVE);\n", "", False),
    ("leave: quiet fields past a short press", "hook.c", "#define LS_LEAVE_QUIET 20 ", "#define LS_LEAVE_QUIET 60 ", False),
    ("leave: quiet fields inside a slow frame", "hook.c", "#define LS_LEAVE_QUIET 20 ", "#define LS_LEAVE_QUIET 4 ", False),
    ("leave: local_pad reads the session's record", "hook.c", "const volatile unsigned char *r = SGL_PER;", "const volatile unsigned char *r = (void *)FAKE_PER;", False),
    ("mkfv: the stock check checks nothing", "mkfv.py", "            bad.append(at)", "            pass", False),
    ("mkfv: B.M. left locked", "mkfv.py", 'bytes.fromhex("87FF")', 'bytes.fromhex("07FF")', True),
    ("mkfv: the 300 count left out", "mkfv.py", '(0xAF0, bytes(2), (300).to_bytes(2, "big"))',
     '(0xAF0, bytes(2), bytes(2))', True),
    ("mkfv: the retail save name kept", "mkfv.py",
     "    onlinesave.rename(game, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)\n", "", True),
    ("mkfv: the game's files before the library's entries", "mkfv.py",
     '["0"] + ours + stock', '["0"] + stock + ours', True),
    ("mkfv: FV/ one sector long", "../common/disclayout.py", "        self.root = root\n",
     "        self.root = root\n        write_at(t1, stock_lba + 1, bytes(stock_size - USER))\n", True),
    ("random: the slave SH-2 draws from the shared state", "hook.c", '"  bt fv_rand_slave\\n"', '"  nop\\n"', False),
    ("random: the master SH-2 takes the slave's state", "hook.c", '"  bt fv_rand_slave\\n"', '"  bf fv_rand_slave\\n"',
     False),
    ("random: the slave's result stored in the shared state", "hook.c", '"  mov.l r0,@r1\\n"',
     '"  mov.l r0,@(828,gbr)\\n"', False),
    ("random: the slave's state through the cache", "hook.c", '.long _fv_slave_rng + 0x20000000', '.long _fv_slave_rng',
     False),
    ("random: the caller's MACL not put back", "hook.c", '"  lds r3,macl\\n"', '"  nop\\n"', False),
    ("random: another multiplier", "hook.c", "fv_rand_mul: .long 0x41C64E6D", "fv_rand_mul: .long 0x41C64E6F", False),
    ("random: the rounding bit dropped", "hook.c", '"  addc r1,r0\\n"', '"  nop\\n"', False),
    ("random: not split at a session's boot", "hook.c",
     "        *patch_at[5] = patch_val[0][5];\n        rand_split();\n", "        *patch_at[5] = patch_val[0][5];\n", False),
    ("random: split outside a session too", "hook.c",
     "        *patch_at[5] = patch_val[0][5];\n        rand_split();\n    }\n",
     "        *patch_at[5] = patch_val[0][5];\n    }\n    rand_split();\n", False),
    ("random: put back when the session ends", "hook.c", "    put_rec(0, 0, 0);\n    put_rec(1, 0, 0);\n}",
     "    put_rec(0, 0, 0);\n    put_rec(1, 0, 0);\n    *RAND_JMP = stock ? 0xC6CF : RAND_JMP_WORD;\n}", False),
    ("random: the jmp before its literal", "hook.c",
     "    lit(RAND_LIT, (unsigned long)fv_rand);\n    *RAND_JMP = RAND_JMP_WORD;\n",
     "    *RAND_JMP = RAND_JMP_WORD;\n    lit(RAND_LIT, (unsigned long)fv_rand);\n", False),
    ("random: the jmp one instruction late", "hook.c", "((volatile unsigned short *)0x06057D06)",
     "((volatile unsigned short *)0x06057D08)", False),
    ("random: a jmp through another register", "hook.c", "#define RAND_JMP_WORD 0x412B", "#define RAND_JMP_WORD 0x402B",
     False),
    ("random: the slave's state left as the boot drew it", "hook.c", "        SLAVE_RNG = ~G.seed;\n", "", False),
    ("random: the slave's state reached through the cache in C", "hook.c", "&fv_slave_rng + 0x20000000))",
     "&fv_slave_rng))", False),
    ("mkfv: slRandom's stock word not checked", "mkfv.py", "BOOT_WORDS = ((0x06057D06, 0xC6CF),)",
     "BOOT_WORDS = ()", False),
    ("mkfv: the multiplier literal not checked", "mkfv.py", "BOOT_LITS = ((0x06057ED0, 0x41C64E6D),)",
     "BOOT_LITS = ()", False),
]


def copy_tree(tmp):
    (tmp / "tools").mkdir()
    for f in ("mkonline.py", "mkaether.py", "oldnet.py", "mkdisc.py", "mkdesc.py", "mkcue.py"):
        shutil.copy(REPO / "tools" / f, tmp / "tools" / f)
    for d in ("common", "bomberman", "guardian-heroes", "fighting-vipers"):
        shutil.copytree(REPO / "patches" / d, tmp / "patches" / d, ignore=shutil.ignore_patterns("__pycache__"))


def main():
    survived = []
    for name, f, old, new, disc in [("the copy as it is", None, "", "", False)] + MUTATIONS:
        if disc and not DISC:
            print("%-48s skipped (needs FV_CUE)" % name)
            continue
        tmp = Path(tempfile.mkdtemp(prefix="fv-prove-"))
        try:
            copy_tree(tmp)
            path = tmp / "patches" / "fighting-vipers" / (f or "hook.c")
            src = path.read_text()
            if f:
                assert src.count(old) == 1, name
                path.write_text(src.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "unittest", "test_mkfv"], cwd=str(tmp / "patches" / "fighting-vipers"),
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            if not f:                                   # every "caught" below means nothing unless this passes
                if r.returncode:
                    print(r.stdout)
                    sys.exit("the copy fails with no mutation")
                continue
            print("%-48s %s" % (name, "caught" if r.returncode else "SURVIVED"))
            if not r.returncode:
                survived.append(name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
