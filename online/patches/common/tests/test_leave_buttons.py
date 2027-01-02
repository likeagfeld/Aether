#!/usr/bin/env python3
"""The buttons that leave, in every hook: its own pad decoder and the expression it gives ls_leave_watch, both taken from
its source, compiled here and fed a controller's bytes as the console reads them."""
import glob
import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PATCHES = os.path.join(HERE, "..", "..")
ABCS, XYZS = 0x0F00, 0x0870             # R L D U St A C B | R X Y Z L, active high
PLAY = ("death-tank", "radiant-silvergun")      # A+B+C+Start is play there: LS_ABCS_PLAY
REC = "static unsigned char rec[80];\n"
PUT = "rec[0] = %s; rec[2] = (unsigned char)(~w >> 8); rec[3] = (unsigned char)~w;"
SGL = PUT % "0x02"

# hook: (its headers, stand-ins for the game's memory, functions taken from hook.c, the pad w put where it reads it)
HOOKS = {
    "astal": (["ast_logic.h"], REC + "static unsigned char info_[4] = {0xF1, 1, 0xF0, 0};\nstatic struct { unsigned short mine; } G;\n"
              "static void PER_GET(const unsigned char **d, const unsigned char **i) { *d = rec; *i = info_; }\n", ["look"],
              "rec[0] = 0; rec[1] = 2; rec[2] = (unsigned char)(~w >> 8); rec[3] = (unsigned char)~w; ls_lq = LS_LEAVE_QUIET;"),
    "batsugun": ([], REC + "static struct { unsigned short own; } G;\n", ["own"], SGL + " G.own = own(rec);"),
    "battle-garegga": (["bgg_logic.h"], REC + "#define P1_OFF 0\n#define SGL_PER 1\n#define L(a) ((a) ? (long)rec : 0)\n",
                       ["local_pad"], SGL + " S.local = local_pad();"),
    "blast-chamber": (["bc_logic.h"], REC + "static unsigned char *recp = rec;\n#define SGL_PER (&recp)\n", ["local_pad"], SGL),
    "bomberman": ([], "typedef struct { unsigned char id, size; unsigned short data; } per_rec;\nstatic per_rec one[1], *rp = one, **r = &rp;\n"
                  "static unsigned char b;\n", [],
                  "one[0].size = 2; one[0].data = (unsigned short)~w; b = (unsigned char)~(one[0].data >> 8);"),
    "burning-rangers": (["br_logic.h", "br_pad.h"], "static struct { unsigned short local; } G;\n", [],
                        "{ unsigned g; for (g = 0; g < 0x2000 && br_wire(g) != (w & 0xFFF8); g++) ; G.local = (unsigned short)g; }"),
    "cho-aniki": (["cho_logic.h"], REC + "#define PORT1 0\n#define MOVIE_HELD 0\n#define B(a) port[a]\n#define W(a) held\n"
                  "static unsigned char port[4]; static unsigned short held;\n", [],
                  "port[1] = 2; port[2] = (unsigned char)(~w >> 8); port[3] = (unsigned char)~w;"),
    "cotton-boomerang": (["cb_logic.h"], "struct cb_per { cb_u8 id, ext; cb_u16 data; };\nstatic struct cb_per tab[30], *tabp = tab;\n"
                         "#define SGL_PER (&tabp)\n", ["local_pad"],
                         "tab[0].id = 2; tab[0].data = (cb_u16)~w; tab[15].id = 0xFF; S.local = local_pad();"),
    "daytona": (["pads.h"], "static struct { struct rec own; unsigned char type; } G;\n", [], "G.type = 2; G.own.held = (unsigned short)w;"),
    "death-tank": ([], REC + "static unsigned char stat_[2] = {0, 1};\nstatic struct { unsigned short vbo_held; } G;\n", ["digital"],
                   PUT % "0" + " G.vbo_held = digital(stat_, rec);"),
    "die-hard": ([], REC + "static unsigned char stat_[2] = {0, 1};\nstatic struct { unsigned short vbo_pad; } G;\n", ["digital"],
                 PUT % "0" + " G.vbo_pad = digital(stat_, rec);"),
    "dodonpachi": (["ddp_logic.h"], "static struct ddp_per tab[30];\n#define SGL_PER tab\n",
                   ["local_pad"], "tab[0].id = 2; tab[0].data = (ddp_u16)~w; tab[15].id = 0xFF; S.local = local_pad();"),
    "duke-nukem-3d": ([], "static unsigned short pad1;\n#define W(a) pad1\n#define B(a) 0\n"
                      "static struct { unsigned char game; } G = {1};\n", ["own"], "pad1 = (unsigned short)~w;"),
    "nights": ([], "static struct { unsigned long own; } G;\n", [], "G.own = w << 16;"),
    "manx-tt": ([], "static unsigned long own;\n", [], "own = w << 16;"),
    "street-racer": ([], "static struct { unsigned short own; } G;\n", [], "G.own = (unsigned short)w;"),
    "virtua-racing": ([], "static struct { unsigned long own; } G;\n", [], "G.own = w << 16;"),
    "puzzle-fighter": ([], "static unsigned char ports_[4] = {0xF0, 1, 0xF0, 0}, rec_[4] = {0, 2};\nstatic struct { unsigned short own; } G;\n", ["own"],
                       "rec_[2] = (unsigned char)(~w >> 8); rec_[3] = (unsigned char)~w; G.own = own(rec_, ports_);"),
    "sexy-parodius": ([], "static unsigned char ports_[4] = {0xF0, 1, 0xF0, 0}, rec_[4] = {0, 2};\nstatic struct { unsigned short own; } G;\n", ["own"],
                       "rec_[2] = (unsigned char)(~w >> 8); rec_[3] = (unsigned char)~w; G.own = own(rec_, ports_);"),
    "salamander": ([], "static unsigned char ports_[4] = {0xF0, 1, 0xF0, 0}, rec_[4] = {0, 2};\nstatic struct { unsigned short own; } G;\n", ["own"],
                       "rec_[2] = (unsigned char)(~w >> 8); rec_[3] = (unsigned char)~w; G.own = own(rec_, ports_);"),
    "elevator-action": ([], "static unsigned char ports_[4] = {0xF0, 1, 0xF0, 0}, rec_[4] = {0, 2};\nstatic struct { unsigned short own; } G;\n", ["own"],
                       "rec_[2] = (unsigned char)(~w >> 8); rec_[3] = (unsigned char)~w; G.own = own(rec_, ports_);"),
    "sonic-r": ([], "static unsigned short v;\n", [], "v = (unsigned short)w & 0xFFF8;"),
    "xmen-vs-street-fighter": ([], "static struct { unsigned short own; } G;\n", [], "G.own = (unsigned short)w & 0xFFF8;"),
    "fighting-vipers": ([], REC + "#define SGL_PER rec\n#define SLOW 0\nstatic struct { int edsr_local; } G;\n", ["local_pad"],
                        SGL + " S.local = local_pad();"),
    "fire-pro-s": (["fps_logic.h"], REC + "static fps_u8 ports[4] = {0, 1, 0, 0};\n", [], SGL + " S.local = fps_local(ports, rec);"),
    "guardian-force": (["gf_logic.h"], "static struct gf_per tab[1];\n"
                       "#define SBL_PER 0\n#define L(a) tab\n#define GF_RECS 1\n", ["local_pad"],
                       "tab[0].id = 2; tab[0].data = (gf_u16)~w; S.local = local_pad();"),
    "guardian-heroes": ([], "static unsigned short v;\n", [], "v = (unsigned short)w & 0xFFF8;"),
    "decathlete": ([], "struct per { unsigned char id, ext; unsigned short data; };\nstatic struct per tab[1];\nstatic unsigned short n;\n",
                   ["digital"], "tab[0].id = 2; tab[0].data = (unsigned short)~w; n = digital(tab);"),
    "keriotosse": (["ker4_logic.h"], "typedef k4_u16 u16; typedef k4_u32 u32;\nstruct ker_perdig { unsigned char id, ext; u16 data; };\n"
                   "static struct ker_perdig tab[1]; static const volatile struct ker_perdig *tabp = tab;\n"
                   "#define KER_SMPC_PP (&tabp)\n#define KER_NREC 1\nstatic u16 v;\n", ["local_pad"],
                   "tab[0].id = 2; tab[0].data = (u16)~w; v = local_pad();"),
    "legend-of-oasis": (["oasis_logic.h"], REC + "static struct { os_u16 now; } G;\n", [], PUT % "0" + " G.now = os_local(rec, 1);"),
    "megamix": ([], REC + "#define SGL_PER rec\n#define SLOW 0\nstatic struct { int edsr_local; } G;\n", ["local_pad"],
                SGL + " S.local = local_pad();"),
    "puyo-puyo-sun": ([], "struct per { unsigned char id, ext; unsigned short data; };\nstatic struct per tab[1];\n"
                      "static struct { unsigned short now; } G;\n", ["digital"],
                      "tab[0].id = 2; tab[0].data = (unsigned short)~w; G.now = digital(tab);"),
    "puzzle-bobble-3": ([], "struct per { unsigned char id, ext; unsigned short data; };\nstatic struct per tab[1];\n"
                        "static struct { unsigned short now; } G;\n", ["digital"],
                        "tab[0].id = 2; tab[0].data = (unsigned short)~w; G.now = digital(tab);"),
    "radiant-silvergun": ([], "struct per { unsigned char id, ext; unsigned short data; };\nstatic struct per tab[1], *tabp = tab;\n"
                          "#define SGL_PER (&tabp)\n", ["digital"], "tab[0].id = 2; tab[0].data = (unsigned short)~w; S.local = digital();"),
    "sega-rally": (["pads.h"], "static struct { struct rec own; } G;\n", [], "G.own.id = 2; G.own.data = (unsigned short)~w;"),
    "street-fighter-alpha": (["sfa_logic.h"], REC + "static unsigned char info_[2] = {0, 1}; static const volatile unsigned char *ep = rec, *ip = info_;\n"
                             "#define PER_DATA (&ep)\n#define PER_INFO (&ip)\n", ["local_pad"],
                             "rec[0] = 0; rec[1] = 2; rec[2] = (unsigned char)(~w >> 8); rec[3] = (unsigned char)~w; S.local = local_pad();"),
    "three-dirty-dwarves": (["tdd_logic.h", "tdd3_logic.h"], "static t3_u16 t_local;\n", [], "t_local = t3_from_wire(w);"),
    "virtua-fighter-2": ([], REC + "#define SGL_PER rec\n", ["local_pad"], SGL + " S.local = local_pad();"),
    "virtua-fighter-remix": ([], "static unsigned long own_;\n#define PAD_OWN 0\n#define L(a) own_\n"
                             "static struct { unsigned char game; } G = {1};\n", ["digital"], "own_ = (unsigned short)~w;"),
    "virtual-on": ([], "static unsigned char rec_[4] = {0, 2}, *now_ = rec_;\n#define PAD_NOW 0\n#define B(a) (rec_[1])\n"
                       "#define W(a) (rec_[2] << 8 | rec_[3])\n#define L(a) 1\nstatic struct { unsigned char game; } G = {1};\n", ["held"],
                   "rec_[2] = (unsigned char)(~w >> 8); rec_[3] = (unsigned char)~w;"),
    "shadows-of-the-tusk": ([], "static unsigned char raw_[8] = {2, 2, 0, 0, 0, 0, 1};\n#define B(a) raw_[(a) - 0x100]\n"
                            "#define L(a) raw_\nstatic struct { unsigned long smpc; unsigned short mine; } G = {0x100, 0};\n",
                            ["own"], "raw_[2] = (unsigned char)(~w >> 8); raw_[3] = (unsigned char)~w;"),
    "warcraft-ii": ([], "static unsigned short pad1;\n#define WC2_PAD 0\n#define REG16(a) pad1\n", [], "pad1 = (unsigned short)w;"),
    "worldwide-soccer-98": ([], "static unsigned char raw_[4] = {0, 2};\n#define RAW raw_\nstatic struct { unsigned char game; } G = {1};\n",
                            ["own"], "raw_[2] = (unsigned char)(~w >> 8); raw_[3] = (unsigned char)~w;"),
    "winter-heat": ([], "struct per { unsigned char id, ext; unsigned short data; };\nstatic struct per tab[1];\nstatic unsigned short n;\n",
                    ["digital"], "tab[0].id = 2; tab[0].data = (unsigned short)~w; n = digital(tab);"),
}


def source(hook):
    with open(os.path.join(PATCHES, hook, "link.c" if hook == "warcraft-ii" else "hook.c"), encoding="utf-8") as f:
        return f.read()


def watched(src):
    """What the hook tests, at each place it does: the argument of ls_leave_watch, _step and _field (or of Burning Rangers'
    own leave_watch round them), Megamix's own count, WarCraft II's own test."""
    out = []
    for m in re.finditer(r"\b(?:ls_leave_(?:watch|step|field)|leave_watch)\((?!int |held\))|\bls_lv = (?=[^;]*\?)|"
                         r"\bif \((?=\(REG16\(WC2_PAD\))", src):
        at = end = m.end()
        if m.group().startswith("ls_lv"):
            end = src.index("?", at) + 1
        else:
            depth = 1
            while depth:
                depth += {"(": 1, ")": -1}.get(src[end], 0)
                end += 1
        out.append(src[at:end - 1])
    return [e for e in out if "*o" not in e]                # Burning Rangers in a wait: the SMPC's bytes, as ls_wait_leave


def function(src, name):
    m = re.search(r"^static [^\n;]*\b%s\([^;{]*\n\{.*?^\}\n" % name, src, re.M | re.S)
    return m.group()


class LeaveButtons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def held(self, hook, pads, flags=()):
        """What each of its watches says of each pad."""
        headers, memory, functions, put = HOOKS[hook]
        src = source(hook)
        tests = watched(src)
        self.assertTrue(tests, hook)
        named = re.search(r"^#define LS_PADW\s+([14])\b", src, re.M)      # else 2, or a hook that tests a 2-byte pad
        width = int(named.group(1)) if named else 2
        c = "\n".join(["#include <stdio.h>", "#include <stdlib.h>", "#define LS_HOST", "#define LS_SEATS 2", "#define LS_PADW %d" % width] +
                      re.findall(r"^#define LS_(?:LEAVE|ABCS|XYZ)\w*\b.*$", src, re.M) +
                      ["static unsigned long ls_hash(void) { return 0; }", "static void ls_sysres(void) {}",
                       "static unsigned char ls_rd(int r) { return (unsigned char)r; }",
                       "static void ls_wr(unsigned char v) { (void)v; }"] +
                      ["#define BR_STEPS_PER_S 30", '#include "lsnet.h"'] + ['#include "%s"' % h for h in headers] + [memory] +
                      [function(src, f) for f in functions] +
                      ["int main(int argc, char **argv) { int at; for (at = 1; at < argc; at++) { unsigned w = (unsigned)strtoul(argv[at], 0, 16);", put,
                       "printf(\"%d\\n\", " + " + ".join("(!!(%s) << %d)" % (e, k) for k, e in enumerate(tests)) + "); } return 0; }"])
        name = os.path.join(self.tmp, hook + "-".join(flags).replace("=", ""))
        with open(name + ".c", "w") as f:
            f.write(c)
        r = subprocess.run([shutil.which("cc"), "-std=gnu99", "-w", "-I", os.path.join(PATCHES, "common"), "-I",
                            os.path.join(PATCHES, hook), "-o", name, name + ".c"] + list(flags),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(r.returncode, 0, hook + ": " + r.stdout[:1500])
        out = [int(x) for x in subprocess.run([name] + ["%X" % p for p in pads], stdout=subprocess.PIPE, check=True,
                                               universal_newlines=True).stdout.split()]
        for x in out:
            self.assertIn(x, (0, (1 << len(tests)) - 1), hook + ": its watches differ")
        return [x & 1 for x in out]

    def test_every_hook_is_here(self):
        self.assertEqual(sorted(HOOKS), sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(PATCHES, "*", "NOTES.md"))))

    def test_death_tanks_step_has_all_four_only_when_one_field_had_them(self):
        """Presses are kept for the next step: A, B, C and Start pressed in turn are no self-destruct."""
        name = os.path.join(self.tmp, "sum")
        with open(name + ".c", "w") as f:
            f.write("""#include <stdio.h>
#include <stdlib.h>
#define LS_ABCS 0x0F00
static struct { unsigned short vbo_pad, vbo_held; } G;
%s
int main(int n, char **a) { int i; for (i = 1; i < n; i++) { G.vbo_held = (unsigned short)strtoul(a[i], 0, 16); keep(); }
    printf("%%x", G.vbo_pad); return 0; }""" % function(source("death-tank"), "keep"))
        subprocess.check_call([shutil.which("cc"), "-w", "-o", name, name + ".c"])
        for fields, step in (("0F00", "f00"), ("8F08 8000", "8f08"), ("0800 0F00 0000", "f00"), ("0F00 0F00", "f00"),
                             ("0800 0400 0200 0100", "100"), ("0700 0800", "800"), ("0800 0700", "700"),
                             ("0700 0800 8000", "8800"), ("0400 0200", "600"), ("0700 0070", "770"), ("0800 0600", "e00")):
            got = subprocess.run([name] + fields.split(), stdout=subprocess.PIPE, universal_newlines=True).stdout
            self.assertEqual(got, step, fields)

    def leaves_on(self, hook, combo, flags=()):
        bits = [1 << b for b in range(16) if combo >> b & 1]
        pads = [combo, combo | 0x8000] + [combo & ~b for b in bits] + [0, 0xFFF8 & ~combo & ~0x3000]
        self.assertEqual(self.held(hook, pads, flags), [1, 1] + [0] * (len(bits) + 2))

    def test_the_leave_buttons_on_the_pad_reach_every_watch_as_held(self):
        for flags, combo in (((), lambda h: ABCS), (("-DLS_LEAVE_SET=0",), lambda h: ABCS),
                             (("-DLS_LEAVE_SET=1",), lambda h: XYZS if h in PLAY else ABCS),
                             (("-DLS_LEAVE_SET=2",), lambda h: XYZS)):
            for hook in sorted(HOOKS):
                with self.subTest(hook=hook, flags=flags):
                    self.leaves_on(hook, combo(hook), flags)

    def test_a_b_c_start_is_play_in_two_games_and_no_build_asks_for_another_setting(self):
        self.assertEqual(tuple(h for h in sorted(HOOKS) if re.search(r"^#define LS_ABCS_PLAY\b", source(h), re.M)), PLAY)
        for h in sorted(HOOKS):
            self.assertNotRegex(source(h), r"#define LS_LEAVE(_FIELDS|_SET)?\s")
            with open(os.path.join(PATCHES, h, "Makefile")) as f:
                self.assertNotRegex(f.read(), r"(?m)^\s*LEAVE\s*[:?]?=")


if __name__ == "__main__":
    unittest.main()
