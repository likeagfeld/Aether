#!/usr/bin/env python3
"""prove_lists.py: each mutation of the two lists must make lists.sh fail, and so must the one list. PROVE_ONLY: names."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SB = HERE.parent.parent
LISTS, SCREEN = "aether/lists.h", "aether/screen.c"

MUTANTS = [
    ("the same list again", LISTS, "    s_list ^= 1u;\n", ""),
    ("no wait for a frame change", LISTS, "    if (s_new) {\n", "    if (0) {\n"),
    ("a switch taken for one in a V-blank", LISTS, "s_new_vb = VBLANK() != 0;", "s_new_vb = 1;"),
    ("tables shared", LISTS, "(LUT_BASE + s_list * LUT_MAX * 32u)", "LUT_BASE"),
    ("no END", LISTS, "    saturn_vdp1_hw_write_end(V1, s_slot);\n", ""),
    ("shown before it is written", LISTS, "    s_slot = LIST_SLOT(s_list);\n", "    s_slot = LIST_SLOT(s_list);\n    V1[17] = (uint16_t)(s_slot * 4u);\n"),
    ("slot 0 stays closed", LISTS, "        V1[0] = SATURN_VDP1_HW_CMD_SYSCLIP;\n", ""),
    ("the first list runs into the second", LISTS, "#define LIST_SLOTS   1022u", "#define LIST_SLOTS   1400u"),
    ("the light comes with the switch", LISTS, "    if (!s_live) { page_up(); return; }", "    page_up(); return;"),
    ("the light comes a field early", LISTS, "(full && !s_next.full)) s_due = 2;", "(full && !s_next.full)) s_due = 1;"),
    ("a list lit with the card before it", LISTS, "if (!s_due || (full && !s_next.full))", "if (!s_due)"),
    ("lists in a row stay dark", LISTS, "if (!s_due || (full && !s_next.full))", "if (1)"),
    ("the old card in the new one's colours", LISTS, "    if (!s_dot_y && s_next.dot_y)", "    if (s_next.dot_y)"),
    ("the new dots in the old colours", LISTS, "    s_dot_bg = s_next.dot_bg;\n    s_dot_y", "    s_dot_y"),
    ("a card does not come up from black", LISTS, "    else if (s_fade < 256u && s_fade_dir <= 0) s_fade_dir = 1;", ""),
    ("a fade called for too soon is lost", SCREEN, "{ s_next.out = 1; return; }", "return;"),
    ("a list goes on fading out", LISTS, "    if (full || s_fade < 256u) s_next.out = 0;", "    if (!full && s_fade < 256u) s_next.out = 0;"),
    ("the old card's black empties the new page", SCREEN, "        if (s_due) {} ", "        if (0) {} "),
    ("screen_off leaves its own head", SCREEN, "    s_due = 0;\n    head_closed(); ", "    s_due = 0; "),
    ("screen_off leaves the gradient", SCREEN, "*(volatile uint16_t*)(VDP2_VRAM + BACK_TAB + 2u * i) = 0;", "(void)i;"),
    ("the gradient bare until the buffers are empty", SCREEN, "        lights_out();  ", "        if (s_blank > 2u) lights_out();  "),
    ("the 8x8 window through the library", SCREEN, "    list_frame();\n", "    saturn_vdp1_end_frame();\n"),
    ("a glyph in another text's colour", SCREEN, "while (i < s_nlc && s_lc[i].ink != p->color) i++;", "if (s_nlc) i = 0;"),
]


def run(sb, one=False):
    env = dict(os.environ, SB=str(sb), OUT=str(sb / "out"), ONE_LIST="1" if one else "", KEEP="" if one else "1")
    r = subprocess.run(["sh", str(HERE / "lists.sh")], env=env, capture_output=True, text=True, errors="replace")
    said = [x for x in r.stdout.splitlines() if x.startswith("test_lists:") or x.startswith("not as")]
    return r, (said or ["(build failed)"])[-1]


def main():
    only, missed, ran = os.environ.get("PROVE_ONLY"), 0, 0
    with tempfile.TemporaryDirectory() as d:
        sb = Path(d) / "sb"
        shutil.copytree(SB, sb, ignore=shutil.ignore_patterns("build"))
        r, _ = run(sb)
        if r.returncode:
            sys.exit("the unmutated lists fail:\n" + r.stdout + r.stderr)
        todo = MUTANTS + [("the one list", LISTS, "", "")]
        for name, path, old, new in todo:
            if only and not any(o in name for o in only.split(",")):
                continue
            src = (SB / path).read_text()
            if old and src.count(old) != 1:
                sys.exit("mutation '%s': %d matches" % (name, src.count(old)))
            (sb / path).write_text(src.replace(old, new) if old else src)
            r, last = run(sb, one=not old)
            (sb / path).write_text(src)
            caught = r.returncode != 0 and last != "(build failed)"          # one that does not build is no catch
            missed, ran = missed + (not caught), ran + 1
            print("%s  %s  (%s)" % ("caught" if caught else "MISSED", name, last), flush=True)
    print("%d mutations, %d missed" % (ran, missed))
    sys.exit(1 if missed else 0)


if __name__ == "__main__":
    main()
