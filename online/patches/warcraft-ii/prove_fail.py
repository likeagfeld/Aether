#!/usr/bin/env python3
"""Break run.h or chan.h one way at a time and check test_wc2.py's cases fail each time (a few minutes); the wire
itself is patches/common/tests/prove_fail.py's. Then break mkwc2.py, boot.c, sites.h, mkonline.py's SBWC2 entry and the
names rule, each checked by a test_wc2 class on a copy of the repository files it reads (WC2_CUE: the Redump cue, for
the retail-word checks), and LikeAGFeld's glue and port, each caught by test_glue.py's host tests.

  /usr/bin/python3 prove_fail.py"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_wc2 as t  # noqa: E402

# (file, old text, new text)
MUTATIONS = (
    ("chan.h", "    if (d == 0) {", "    if (d < 0x80u) {"),                          # takes one ahead
    ("chan.h", "        c->nak = 1;", "        c->nak = 0;"),                             # never asks again
    ("chan.h", "    if ((s[5] & CH_NAK) && c->acked < c->next_tx", "    if (0 && c->acked < c->next_tx"),
    ("chan.h", "    if (c->acked < c->next_tx && run - c->tx_run[c->acked & (CH_TX - 1)] > (c->lat << 1) + CH_SLACK &&",
     "    if (0 && run - c->tx_run[c->acked & (CH_TX - 1)] > (c->lat << 1) + CH_SLACK &&"),
    ("chan.h", "        c->acked += d;", "        c->acked += 0;"),
    ("chan.h", "    ch_copy(m, master ? own : peer, CH_W);", "    ch_copy(m, master ? peer : own, CH_W);"),
    ("chan.h", "        p[0] = (ch_u8)(c->exp >> 8);", "        p[0] = 0;"),
    ("chan.h", "    if (!ch_kind_ok(k) && k != CH_HELLO)", "    if (0)"),
    ("chan.h", "        out[0] = (ch_u8)run;", "        out[0] = 0;"),
    ("chan.h", "    out[11] = (ch_u8)c->exp;\n}", "    out[11] = 0;\n}"),
    ("chan.h", "        out[i] = p[i + 1];              /* pad_a, pad_b */", "        out[i] = p[i];"),
    ("run.h", "    return st->seen == 1 ? 1 : 0;", "    return st->seen == 1 ? 0 : 1;"),              # seats swapped
    ("run.h", "    if (st->seen == 3)\n        return SEAT_WATCHER;", "    if (0)\n        return SEAT_WATCHER;"),
    ("run.h", "    ch_slot(c, S.run, S.local.b);", "    ch_slot(c, S.run + 1, S.local.b);"),
    ("run.h", "    while (ls_have()) {", "    while (0) {"),                       # the stop frame waited for
    ("run.h", "    if (stepped || again)\n        ls_send(S.up_pad, 0);",
     "    if (stepped)\n        ls_send(S.up_pad, 0);"),
    ("run.h", "    ch_peer(c, S.run, row[peer].b);", "    ch_peer(c, S.run, row[peer ^ 1].b);"),
    ("run.h", "    return st->masks && !S.q[(S.run - 1) % LS_QN][peer].b[5];", "    return 0;"),
    ("run.h", "    return st->masks && !S.q[(S.run - 1) % LS_QN][peer].b[5];",
     "    return !S.q[(S.run - 1) % LS_QN][peer].b[1];"),
)

# (test_wc2 class, file from the repository root, old text, new text)
W = "patches/warcraft-ii/"
SOURCE_MUTATIONS = (
    ("Retail", W + "mkwc2.py", '    put32(k, IP_JUMP_LIT, sym["_hook_boot"])\n', ""),
    ("Retail", "patches/common/disclayout.py", "    put32(s, IP_FIRST_READ, LOADER_ADDR)\n", ""),
    ("Retail", "patches/common/disclayout.py", "LOADER_ADDR = 0x00280000", "LOADER_ADDR = 0x00280004"),
    ("Retail", W + "mkwc2.py", "    if md5 != RETAIL_MD5:\n", "    if 0:\n"),
    ("Retail", W + "mkwc2.py", "<= MAILBOX - 4 or", "<= MAILBOX + 4 or"),
    ("Retail", W + "mkwc2.py", 'sym["_XB_LIB_BASE"] != HOOK_BASE + 0x100', 'sym["_XB_LIB_BASE"] < 0'),
    ("Retail", W + "mkwc2.py", "    if lits != [IP_JUMP_LIT] or any(k[IP_JUMP_LIT + 4:]):", "    if 0:"),
    ("Boot", W + "boot.c", "    if (BIN2_LEFT > BIN2_CAP)\n        BIN2_LEFT = BIN2_CAP;\n", ""),
    ("Boot", W + "boot.c", "#define BIN2_CAP      0xD0000UL", "#define BIN2_CAP      0xD8000UL"),
    ("Boot", W + "boot.c", "    link_mailbox[1] = seed;\n", ""),
    ("Boot", W + "boot.c", "        if (*(volatile u32 *)t[i].addr != t[i].orig)\n            return 0;\n", ""),
    ("Boot", W + "boot.c", "    if (!wc2_apply(wc2_sites_2bin, WC2_NSITES(wc2_sites_2bin)))\n        EXECDMP_VEC();\n", ""),
    ("Boot", W + "boot.c", "#define LWRAM_HI      0x00300000UL", "#define LWRAM_HI      0x06100000UL"),
    ("Sites", W + "sites.h", "    TS(0x0604B298, 0x06041EA0, wc2_bin2_close),", ""),
    ("Sites", W + "sites.h", "TS(0x06023A40, 0x060D57A8, 0x060EAD05)", "TS(0x06023A40, 0x060D57A8, 0x060D57A9)"),
    ("Sites", W + "sites.h", "/* @table wc2_sites_2bin 2.BIN 0x00200000 */", "/* @table wc2_sites_2bin 2.BIN 0x06004000 */"),
    ("Online", "tools/mkonline.py", '("warcraft-ii/mkwc2.py", "wc2", [])', '("warcraft-ii/mkwc2.py", "wc2", ["--rc2"])'),
    ("Online", "tools/mkonline.py", '"wc2", []),\n                  SB + ["--mailbox", "06003FFC"]',
     '"wc2", []),\n                  SB + ["--mailbox", "002E5DBC"]'),
    ("Names", W + "glue/halter.c", '"NETWORK GLUE"', '"' + "XB" + 'AND GLUE"'),     # the old name, in two parts here
)
# (file under patches/warcraft-ii, old text, new text): LikeAGFeld's own mutations of his port, one per host test
GLUE_MUTATIONS = (
    ("game/wc2_setup.h", "    out->race[1] = wait_race;", "    out->race[1] = dial->race[0];"),
    ("game/wc2_rematch.h", "    v = wc2rm_decide(mc, sc, st->counted);", "    v = wc2rm_decide(st->local, sc, st->counted);"),
    ("game/wc2_desync.h", "    if (mine->byte != other->byte) {", "    if (0) {"),
    ("game/wc2_guard.h", "            return i + 1u;", "            return i;"),
    ("game/wc2_input.h", "        return (s32)mag - 256;", "        return (s32)mag - 255;"),
    ("game/wc2_kbd.h", "            k += 1u + n_;", "            k += 5u;"),
    ("game/wc2_net.c", "    peer = xb_g.role ? &xb_g.s : &xb_g.m;", "    peer = xb_g.role ? &xb_g.m : &xb_g.s;"),
    ("glue/barrier.c", "while (xb_g.vbl - xb_pace_last < pace)", "while (xb_g.vbl - xb_pace_last + 1u < pace)"),
    ("glue/barrier.c", "#define XB_PACE_STAMP() (xb_pace_last = xb_g.vbl)", "#define XB_PACE_STAMP() ((void)0)"),
)
REPO_FILES = ("tools/mkdisc.py", "tools/mkcue.py", "tools/mkdesc.py", "tools/mkonline.py", "tools/mkaether.py",
              "tools/mkrooms.py", "tools/oldnet.py", "helper/sbhelper.py", "patches/common", "patches/guardian-heroes/mkgh.py",
              "patches/bomberman/mkbomb.py", "sb/launch.c",
              "patches/warcraft-ii")


def class_passes(cls, f=None, old=None, new=None):
    """test_wc2.<cls> passes on a copy of the repository files it reads (f with the one change)."""
    tmp = Path(tempfile.mkdtemp(prefix="wc2-src-"))
    try:
        repo = tmp / "repo"
        for q in REPO_FILES:
            src, dst = t.REPO / q, repo / q
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(str(src), str(dst), ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy(str(src), str(dst))
        if f:
            text = (repo / f).read_text()
            assert text.count(old) == 1, (f, old)
            with open(str(repo / f), "w", newline="\n") as fh:
                fh.write(text.replace(old, new))
        env = dict(os.environ, WC2_REPO=str(repo))
        env.pop("WC2_DISC", None)
        r = subprocess.run([sys.executable, "-m", "unittest", "test_wc2." + cls], cwd=str(repo / "patches" / HERE.name),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        if r.returncode and not f:                      # the unchanged copy: say why, the caller stops on it
            print(r.stdout.decode("utf-8", "replace"))
        return r.returncode == 0
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)


def source_mutations():
    """[survivors] of SOURCE_MUTATIONS (each class must pass on the unchanged copy first)."""
    survived = []
    for cls in sorted({m[0] for m in SOURCE_MUTATIONS}):
        if not class_passes(cls):
            raise SystemExit("test_wc2.%s fails on the unchanged copy" % cls)
    for cls, f, old, new in SOURCE_MUTATIONS:
        caught = not class_passes(cls, f, old, new)
        print("%-60s %s" % ((cls + " " + f.split("/")[-1] + ": " + " ".join(old.split()))[:60],
                            "caught" if caught else "SURVIVED"), flush=True)
        if not caught:
            survived.append(old)
    return survived


def glue_mutations():
    """[survivors] of GLUE_MUTATIONS: test_glue.py's host tests on a copy of patches/warcraft-ii with the one change."""
    import test_glue
    survived = []
    if test_glue.failures(test_glue.results()):
        raise SystemExit("test_glue fails on the unchanged source")
    for f, old, new in GLUE_MUTATIONS:
        tmp = Path(tempfile.mkdtemp(prefix="wc2-glue-"))
        try:
            d = tmp / "w"
            shutil.copytree(str(HERE), str(d), ignore=shutil.ignore_patterns("build", "__pycache__"))
            text = (d / f).read_text()
            assert text.count(old) == 1, (f, old)
            with open(str(d / f), "w", newline="\n") as fh:
                fh.write(text.replace(old, new))
            test_glue.HERE = d
            bad = test_glue.failures(test_glue.results(str(tmp)))
        finally:
            test_glue.HERE = HERE
            shutil.rmtree(str(tmp), ignore_errors=True)
        print("%-60s %s" % ((f + ": " + " ".join(old.split()))[:60],
                            "caught by " + ",".join(b[0] for b in bad) if bad else "SURVIVED"), flush=True)
        if not bad:
            survived.append(old)
    return survived


def main():
    if not shutil.which("cc"):
        raise SystemExit("no host cc")
    H = t.Host()
    try:
        if t.run_cases(H):
            raise SystemExit("test_wc2's cases fail on the unchanged source")
    finally:
        H.close()
    survived = source_mutations() + glue_mutations()
    for m in MUTATIONS:
        H = t.Host(m)
        try:
            failed = t.run_cases(H, first=True)
        finally:
            H.close()
        print("%-60s %s" % ((m[0] + ": " + " ".join(m[1].split()))[:60],
                            "caught by " + ",".join(f[0] for f in failed) if failed else "SURVIVED"), flush=True)
        if not failed:
            survived.append(m[1])
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
