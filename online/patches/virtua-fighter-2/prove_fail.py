#!/usr/bin/env python3
"""Break hook.c, vf2save.h and mkvf2.py one way at a time, in a copy, and check test_mkvf2.py fails each time.

  /usr/bin/python3 prove_fail.py      (after ./build.sh; VF2_CUE as for test_mkvf2 add the disc ones)"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
DISC = bool(os.environ.get("VF2_CUE"))

MUTATIONS = [   # (name, file, old, new, needs the disc)
    ("save: any file written in a session", "vf2save.h", "    if (op == LS_B_WRITE && LS_SAVE_ON())",
     "    if (0)", False),
    ("save: GetDate answered from the session", "vf2save.h",
     "    if (op == VF2_B_GETDATE)\n        return LS_SAVE_REAL", "    if (0)\n        return LS_SAVE_REAL", False),
    ("save: another name than mkvf2.py's", "vf2save.h", '"VFIGHTER_ON"', '"VFIGHTER_OM"', False),
    ("save: the data dropped after the boot's first read", "vf2save.h",
     "    if (op == LS_B_READ && r && (unsigned long)c",
     "    if (op == LS_B_READ && !r && (unsigned long)c == VF2_SAVE_BUF)\n        vf2_save_data = 0;\n"
     "    if (op == LS_B_READ && r && (unsigned long)c", False),
    ("save: the host's writes go on after a failed read", "vf2save.h", "        LS_SAVE->own = vf2_own = vf2_new = 0;\n",
     "        ;\n", False),
    ("save: a failed read forgotten at the title", "vf2save.h", "LS_SAVE->own = vf2_own = vf2_new = 0;",
     "LS_SAVE->own = vf2_new = 0;", False),
    ("save: any failed read ends the host's writes", "vf2save.h",
     "    if (op == LS_B_READ && r && (unsigned long)c == VF2_SAVE_BUF)", "    if (op == LS_B_READ && r)", False),
    ("save: the host writes before the title", "vf2save.h", "    LS_SAVE->own = 0;\n    if", "    if", False),
    ("save: the host never writes", "vf2save.h", "    LS_SAVE->own = vf2_own;\n}", "}", False),
    ("save: a boot may write over a staged save's file", "vf2save.h", "    vf2_new = vf2_own && !LS_SAVE->len;",
     "    vf2_new = vf2_own;", False),
    ("save: a guest creates a file", "vf2save.h", "    vf2_new = vf2_own && !LS_SAVE->len;", "    vf2_new = !LS_SAVE->len;",
     False),
    ("save: a host with no save creates none", "vf2save.h", "    vf2_new = vf2_own && !LS_SAVE->len;", "    vf2_new = 0;",
     False),
    ("save: the boot's new file over one that is there", "vf2save.h", "LS_SAVE_REAL(op, a, b, c, 1)",
     "LS_SAVE_REAL(op, a, b, c, d)", False),
    ("save: later writes over a file that was not shared", "vf2save.h",
     "        if (LS_SAVE_REAL(op, a, b, c, 1))       /* 1: never over a file (the host's, not shared) */\n            vf2_own = 0;\n",
     "        LS_SAVE_REAL(op, a, b, c, 1);\n", False),
    ("save: one of another size written back", "vf2save.h", " && (!LS_SAVE->len || LS_SAVE->len == LS_SAVE_MAX)", "",
     False),
    ("save: one too long taken", "vf2save.h", "    if (LS_SAVE->len > LS_SAVE_MAX)\n        LS_SAVE->len = 0;\n", "",
     False),
    ("save: a guest writes its own once the session ends", "vf2save.h",
     "#define LS_SAVE_ON() (LS_SAVE->magic", "#define LS_SAVE_ON() (S.seats && LS_SAVE->magic", False),
    ("save: with no save the date is each console's leftover", "vf2save.h", "            LS_SAVE->dir[i] = 0;", "            ;",
     False),
    ("save: the stage's marker left", "vf2save.h", "    stage->magic = 0;", "", False),
    ("save: a session without a stage check", "vf2save.h", "    if (!session || stage->magic", "    if (stage->magic",
     False),
    ("save: the data not copied out of low RAM", "vf2save.h",
     "    ls_save_copy((volatile unsigned char *)VF2_DATA_AT, stage->data, LS_SAVE->len);\n", "", False),
    ("hook: the title init keeps the data", "hook.c", "        vf2_title();\n", "", False),
    ("save: the title's drop left out", "vf2save.h", "{\n    vf2_save_data = 0;\n    LS_SAVE->own", "{\n    LS_SAVE->own", False),
    ("hook: the second BUP_Init puts the console's own table back", "hook.c",
     "    hook_bup_tbl = S.seats || LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;", "    hook_bup_tbl = BIOS_BUP_TBL;", False),
    ("hook: the table RNG left as the boot drew it", "hook.c", "        TBL_RNG[1] = (unsigned char)(G.seed >> 16);\n",
     "", False),
    ("hook: a vblank literal left out", "hook.c", "0x0603FD20,\n", "\n", False),
    ("hook: the count's low byte missed", "hook.c", "    0x0603DF48,", "    0x0603DF4C,", False),
    ("hook: a pad record literal left out", "hook.c", "0x06038654, ", "", False),
    ("hook: a device count literal left out", "hook.c", "{ 0x0603F7E0, 0x0603F7E4 }", "{ 0x0603F7E0 }", False),
    ("hook: the soft reset's bra one short", "hook.c", "0xA041,", "0xA040,", False),
    ("hook: the title's bra elsewhere", "hook.c", "{ 0xA01B,", "{ 0xA01C,", False),
    ("hook: the title's branch left conditional", "hook.c", "{ 0xA01B,", "{ 0x8B1B,", False),
    ("hook: slSynch's call restored wrong", "hook.c", "0xB06A,", "0xB06B,", False),
    ("hook: the draw's task times left measured", "hook.c", "0x000B, 0xE000 },", "0x000B, 0x000A },", False),
    ("hook: the task times kept from before the session", "hook.c", "            TASKS[i][4] = TASKS[i][5] = 0;\n",
     "            ;\n", False),
    ("hook: no RNG draw a run", "hook.c", "    RNG_NEXT();\n    G.vblanks++;", "    G.vblanks++;", False),
    ("hook: the data put in BUP's work area", "hook.c", "#define VF2_DATA_AT  0x060C8000",
     "#define VF2_DATA_AT  0x060C7000", False),
    ("hook: staged elsewhere", "hook.c", "((volatile struct ls_save *)0x002FC000)",
     "((volatile struct ls_save *)0x002FD000)", False),
    ("random: the slave SH-2 draws from the shared state", "hook.c", '"  bt vf2_rand_slave\\n"', '"  nop\\n"', False),
    ("random: the master SH-2 takes the slave's state", "hook.c", '"  bt vf2_rand_slave\\n"', '"  bf vf2_rand_slave\\n"',
     False),
    ("random: the slave's result stored in the shared state", "hook.c", '"  mov.l r0,@r1\\n"',
     '"  mov.l r0,@(820,gbr)\\n"', False),
    ("random: the slave's state through the cache", "hook.c", '.long _vf2_slave_rng + 0x20000000', '.long _vf2_slave_rng',
     False),
    ("random: the caller's MACL not put back", "hook.c", '"  lds r3,macl\\n"', '"  nop\\n"', False),
    ("random: another multiplier", "hook.c", "vf2_rand_mul: .long 0x41C64E6D", "vf2_rand_mul: .long 0x41C64E6F", False),
    ("random: the rounding bit dropped", "hook.c", '"  addc r1,r0\\n"', '"  nop\\n"', False),
    ("random: not split at a session's boot", "hook.c",
     "        *patch_at[5] = patch_val[0][5];\n        rand_split();\n", "        *patch_at[5] = patch_val[0][5];\n", False),
    ("random: split outside a session too", "hook.c",
     "        *patch_at[5] = patch_val[0][5];\n        rand_split();\n    }\n",
     "        *patch_at[5] = patch_val[0][5];\n    }\n    rand_split();\n", False),
    ("random: put back when the session ends", "hook.c", "    put_rec(0, 0, 0);\n    put_rec(1, 0, 0);\n}",
     "    put_rec(0, 0, 0);\n    put_rec(1, 0, 0);\n    *RAND_JMP = stock ? 0xC6CD : RAND_JMP_WORD;\n}", False),
    ("random: the jmp before its literal", "hook.c",
     "    lit(RAND_LIT, (unsigned long)vf2_rand);\n    *RAND_JMP = RAND_JMP_WORD;\n",
     "    *RAND_JMP = RAND_JMP_WORD;\n    lit(RAND_LIT, (unsigned long)vf2_rand);\n", False),
    ("random: the jmp one instruction late", "hook.c", "((volatile unsigned short *)0x0604D3A2)",
     "((volatile unsigned short *)0x0604D3A4)", False),
    ("random: a jmp through another register", "hook.c", "#define RAND_JMP_WORD 0x412B", "#define RAND_JMP_WORD 0x402B",
     False),
    ("random: the slave's state left as the boot drew it", "hook.c", "        SLAVE_RNG = ~G.seed;\n", "", False),
    ("random: the slave's state reached through the cache in C", "hook.c", "&vf2_slave_rng + 0x20000000))",
     "&vf2_slave_rng))", False),
    ("mkvf2: slRandom's stock word not checked", "mkvf2.py", "BOOT_WORDS = ((0x0604D3A2, 0xC6CD),)",
     "BOOT_WORDS = ()", False),
    ("mkvf2: the multiplier literal not checked", "mkvf2.py", "BOOT_LITS = ((0x0604D560, 0x41C64E6D),)",
     "BOOT_LITS = ()", False),
    ("mkvf2: the stock check checks nothing", "mkvf2.py", "            bad.append(at)", "            pass", False),
    ("mkvf2: the retail save name kept", "mkvf2.py",
     "    onlinesave.rename(game, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)\n", "", True),
    ("mkvf2: the game's files before the library's entries", "mkvf2.py",
     'order = ["0"] + sorted([n for n in raw if n not in stock and n != "0"], key=iso_key) + stock',
     'order = ["0"] + stock + sorted([n for n in raw if n not in stock and n != "0"], key=iso_key)', True),
    ("mkvf2: VF/ one sector long", "mkvf2.py", "        t1.write_user(root_lba + k, fm_dir[k * USER:(k + 1) * USER])",
     "        t1.write_user(root_lba + k, fm_dir[:USER] if k == 0 else bytes(USER))", True),
    ("hits: the first pass called as on the retail disc", "mkvf2.py", '"06026B0C", "%08X" % WAIT_AT', '"06026B0C", "06026B0C"', False),
    ("hits: no wait for the slave", "mkvf2.py", "3200 8BF8", "3200 0009", False),
    ("hits: the slave's place read from the cache", "mkvf2.py", "06026B0C 260FFC44", "06026B0C 060FFC44", False),
    ("hits: the columns not made whole", "mkvf2.py", "D00D 400B 0009", "D00D 0009 D10D", False),
    ("hits: rows left out for a zero in another table", "mkvf2.py", "whole_hits(0x060E00F8, 0x06098278,",
     "whole_hits(0x060E00F8, 0x060E0150,", False),
    ("apart: the second span not copied", "mkvf2.py", "      mov #2,r8\n", "      mov #1,r8\n", False),
    ("apart: a line short", "mkvf2.py", "      mov #18,r6\n", "      mov #17,r6\n", False),
    ("apart: the copies made before the game's own work", "mkvf2.py", "      jsr @r0\n      nop\n      mov #26,r6\n      mov r12,r4",
     "      nop\n      nop\n      mov #26,r6\n      mov r12,r4", False),
    ("apart: player 1 still reads player 2 himself", "mkvf2.py", "      mov.l =0x06068340,r13\n", "      mov.l =0x06068340,r1\n",
     False),
    ("apart: the slave still reads player 1 himself", "mkvf2.py", '(0x06008250, "06062088", "%08X" % OF_1)',
     '(0x06008250, "06062088", "06062088")', False),
    ("apart: player 1's pointer left at player 2", "mkvf2.py", "      mov.l r13,@(r0,r12)\n", "      nop\n", False),
    ("apart: the frame number not counted for player 2", "mkvf2.py", "      add #1,r1\n", "      nop\n", False),
    ("apart: counted though the step will not", "mkvf2.py", "      tst r2,r1\n      bt second\n", "      tst r2,r1\n      nop\n", False),
    ("apart: the pointers left at the copies", "mkvf2.py", "      mov.l r2,@(r0,r1)\n", "      nop\n", False),
    ("apart: no wait for player 2's step", "mkvf2.py", "      bt done\n", "      nop\n", False),
    ("apart: no wait for player 2's set-up", "mkvf2.py", "      bt wait\n", "      nop\n", False),
    ("apart: the set-up said done too soon", "mkvf2.py", "      mov #0,r0\n      mov.l r0,@r1\n      mov.l =0x06007E2C,r0",
     "      mov #1,r0\n      mov.l r0,@r1\n      mov.l =0x06007E2C,r0", False),
    ("replay: player 2 looks at his own copy", "mkvf2.py", "      bt turned\n", "      bf turned\n", False),
    ("replay: the pointer left at the copy", "mkvf2.py", "      rts\n      mov.l r3,@r1\n", "      rts\n      nop\n", False),
    ("replay: the pose turned to the other himself", "mkvf2.py", "      jsr @r0\n      mov.l r2,@r1\n", "      jsr @r0\n      nop\n", False),
    ("replay: player 2's head not kept", "mkvf2.py", "      mov.l =0x0606846C,r2\n", "      mov.l =0x06067D2C,r2\n", False),
    ("replay: a long too few kept", "mkvf2.py", "      bsr some\n      mov #28,r4\n", "      bsr some\n      mov #27,r4\n", False),
    ("check: player 2 left out", "hook.c", " + 3 * FIGHTER(FIGHTER_2)", "", False),
    ("check: in every mode", "hook.c", "    if (MODE == FIGHT_MODE)\n", "", False),
    ("check: the fighters from the master's cache", "hook.c", "#define FIGHTER_1 0x26062088", "#define FIGHTER_1 0x06062088", False),
    ("hits: the edits not written", "mkvf2.py", "    edit(game, GAME_BASE, GAME_FILE, EDITS)\n", "", True),
    ("leave: the first vblank list entry keeps the play-time callback", "mkvf2.py",
     '    (0x0600457C, 0x06037830, "_hook_vbl"),          # the vblank list entries: the play-time callback\n', "", False),
    ("leave: the second vblank list entry keeps it", "mkvf2.py", '    (0x06029C34, 0x06037830, "_hook_vbl"),\n', "", False),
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
    ("leave: the save code before lsnet.h, no hold", "hook.c", '#include "lsnet.h"\n', '#include "vf2save.h"\n#include "lsnet.h"\n', False),
    ("leave: the step does not watch", "hook.c", "    ls_leave_step((S.local & LS_LEAVE) == LS_LEAVE);\n", "", False),
    ("leave: quiet fields past a short press", "hook.c", "#define LS_LEAVE_QUIET 20 ", "#define LS_LEAVE_QUIET 60 ", False),
    ("leave: quiet fields inside a slow frame", "hook.c", "#define LS_LEAVE_QUIET 20 ", "#define LS_LEAVE_QUIET 17 ", False),
    ("leave: local_pad reads the session's record", "hook.c", "    const volatile unsigned char *r = SGL_PER;",
     "    const volatile unsigned char *r = fake_per;", False),
]


def copy_tree(tmp):
    (tmp / "tools").mkdir()
    for f in ("mkonline.py", "mkaether.py", "mkrooms.py", "oldnet.py", "mkdisc.py", "mkdesc.py", "mkcue.py"):
        shutil.copy(REPO / "tools" / f, tmp / "tools" / f)
    loader = Path("sb", "build", "loader.bin")          # the online layout's test needs it (sb/build.sh)
    if (REPO / loader).exists():
        (tmp / loader).parent.mkdir(parents=True)
        shutil.copy(REPO / loader, tmp / loader)
    for d in ("common", "bomberman", "guardian-heroes", "virtua-fighter-2"):
        shutil.copytree(REPO / "patches" / d, tmp / "patches" / d, ignore=shutil.ignore_patterns("__pycache__"))


def main():
    survived = []
    for name, f, old, new, disc in [("the copy as it is", None, "", "", False)] + MUTATIONS:
        if disc and not DISC:
            print("%-56s skipped (needs VF2_CUE)" % name)
            continue
        tmp = Path(tempfile.mkdtemp(prefix="vf2-prove-"))
        try:
            copy_tree(tmp)
            path = tmp / "patches" / "virtua-fighter-2" / (f or "hook.c")
            src = path.read_text()
            if f:
                assert src.count(old) == 1, name
                path.write_text(src.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "unittest", "test_mkvf2"], cwd=str(path.parent),
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            if not f:                                   # every "caught" below means nothing unless this passes
                if r.returncode:
                    print(r.stdout)
                    sys.exit("the copy fails with no mutation")
                continue
            print("%-56s %s" % (name, "caught" if r.returncode else "SURVIVED"))
            if not r.returncode:
                survived.append(name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
