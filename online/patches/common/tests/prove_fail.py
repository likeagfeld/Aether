#!/usr/bin/env python3
"""Break patches/common/lsnet.h (lssave.h, bupfake.h) one way at a time and check test_lsnet.py (test_lssave.py,
test_bupfake.py) fails each time (about 20 s)."""

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HEADER = os.path.join(os.path.dirname(HERE), "lsnet.h")
SAVE_HEADER = os.path.join(os.path.dirname(HERE), "lssave.h")
FAKE_HEADER = os.path.join(os.path.dirname(HERE), "bupfake.h")

MUTATIONS = [
    ("no second mask byte past 8 seats", "            if (S.seats > 8) {", "            if (0) {"),
    ("pad bytes low first", "            S.cur[k] = (ls_pad)(b << 8);", "            S.cur[k] = b;"),
    ("mask bits past the room taken", "            st = LS_IDLE;\n            S.aux[LS_RX_BAD]++;\n            goto out;\n        }\n#if LS_SEATS > 8\n        if (st",
     "            ;\n        }\n#if LS_SEATS > 8\n        if (st"),
    ("span one short", "            for (n = S.rx_next; k && n - S.run < LS_QN; k--, n++)",
     "            for (n = S.rx_next, k -= !!k; k && n - S.run < LS_QN; k--, n++)"),
    ("span of 0 not v2", "            if (!k)\n                S.v2 = 1;", "            if (!k)\n                ;"),
    ("rate not v3", "            S.v2 = S.v3 = 1;", "            S.v2 = 1;"),
    ("RESET not taken", "        if (st == LS_RESET1 + 3)\n            ls_sysres();", "        ;"),
    ("RESET's check not checked", "st == LS_RESET1 + 1 ? 0x53 : 0x9E", "st == LS_RESET1 + 1 ? 0x53 : b"),
    ("bad check taken", "\n        if (b != c) {", "\n        if (0) {"),
    ("frame not checked", "        if (st && b == (unsigned char)S.rx_next && S.rx_next - S.run < LS_QN) {",
     "        if (st && S.rx_next - S.run < LS_QN) {"),
    ("no LEAD", "    if (S.v3) {\n        c = ls_out", "    if (0) {\n        c = ls_out"),
    ("unchanged pad never repeated", "S.every || !S.upk || S.local", "S.every || S.local"),
    ("changed pad not sent", "S.local != S.up_pad || S.waited", "S.waited"),
    ("leave never said", "LS_RESETS | (LS_SAY() & LS_LEAVING));\n        S.lo", "LS_RESETS);\n        S.lo"),
    ("one step of all four said as a leave", "LS_RESETS | (LS_SAY() & LS_LEAVING));\n        S.lo", "LS_RESETS | ((pad & LS_LEAVE) == LS_LEAVE ? LS_LEAVING : 0));\n        S.lo"),
    ("all four shown to the game", "        b -= 0x08;", "        ;"),
    ("the sync pad taken for all four", "        && b != 0xFF                                /* LS_PAD_SYNC */\n", ""),
    ("a lost call never resets", "            ls_sysres();\n            S.seats = 0;", "            S.seats = 0;"),
    ("one low read resets", "} else if (++low == 2) {", "} else if (++low) {"),
    ("the low count never cleared", "            low = 0;\n", "            ;\n"),
    ("stuck: reported in a wait", " || LS_WAITED == 2 || *(volatile", " || *(volatile"),
    ("stuck: a report inside a send", " || *(volatile unsigned char *)&S.sending) {", ") {"),
    ("stuck: the sending mark never set", "    LS_SENDING(1);\n", ""),
    ("stuck: the sending mark never cleared", "    LS_SENDING(0);\n", ""),
    ("stuck: reported before a session", "ls_sk.run != S.run || !S.seats || ", "ls_sk.run != S.run || "),
    ("stuck: goes on once the main loop runs", "    if (ls_sk.run != S.run || !S.seats", "    if (!S.seats"),
    ("stuck: 7 before the slow ones", "++ls_sk.n < 6 ?", "++ls_sk.n < 7 ?"),
    ("stuck: 14 s", "ls_sk.due = 900;", "ls_sk.due = 840;"),
    ("stuck: written to a full FIFO", "        if (!(ls_rd(LS_LSR) & 0x20))\n            return 0;\n        if (i < 4)", "        if (i < 4)"),
    ("stuck: the check starts from the last one", "ls_sk.at = ls_sk.sum = ls_sk.k = 0;", "ls_sk.at = ls_sk.k = 0;"),
    ("no modem: a drain with no end", "&& n--)", "&& (n--, 1))"),
    ("no modem: 0xFF taken as an overrun", "    if (s == 0xFF) {", "    if (0) {"),
    ("no modem: never a lost call", "            S.gone++;\n        return 0;", "            ;\n        return 0;"),
    ("no modem: one good read does not clear the count", "    S.gone = 0;\n", ""),
    ("no modem: one read is a lost call", "(S.gone == LS_LSR_GONE)", "(S.gone != 0)"),
    ("no modem: a wait never asks", "        if (LS_GONE() || !(ls_rd", "        if (!(ls_rd"),
    ("no modem: a wait never asks, LS_DROP_RESETS", "        if (!LS_GONE() && (ls_rd(LS_MSR) & 0x80)) {",
     "        if (ls_rd(LS_MSR) & 0x80) {"),
    ("transport: a slot's byte count kept across bundles",
     "        S.k = 0;\n#if LS_PADW == LS_TRANSPORT || LS_PADW == 4\n        S.pb = 0;\n",
     "        S.k = 0;\n#if LS_PADW == 4\n        S.pb = 0;\n"),
    ("4 bytes: the byte count kept across bundles",
     "        S.k = 0;\n#if LS_PADW == LS_TRANSPORT || LS_PADW == 4\n        S.pb = 0;\n",
     "        S.k = 0;\n#if LS_PADW == LS_TRANSPORT\n        S.pb = 0;\n"),
    ("4 bytes: low byte first", "        S.cur[k] = S.pb ? S.cur[k] << 8 | b : b;",
     "        S.cur[k] = S.pb ? S.cur[k] | (ls_pad)b << 8 * S.pb : b;"),
    ("4 bytes: a pad one byte short", "        if (++S.pb == 4) {", "        if (++S.pb == 3) {"),
    ("4 bytes: a byte of the pad not sent up", "ls_out(c, b), (unsigned char)(pad >> 16))", "ls_out(c, b), 0)"),
    ("4 bytes: Start taken from the wrong byte", "(pad >> (8 * LS_PADW - 8));", "(pad >> 8 * (LS_PADW == 2));"),
    ("transport: a slot one byte short", "        if (++S.pb == LS_PADW) {", "        if (++S.pb == LS_PADW - 1) {"),
    ("transport: a hash at run 0", "        info = S.run & 3 ? LS_VALID | (v & 0x3F) : 0;", "        info = LS_VALID | (v & 0x3F);"),
    ("transport: the leave never said", "(LS_LEAVE_OF(pad) ? LS_LEAVING : 0);", "(0 ? LS_LEAVING : 0);"),
    ("transport: 17 bytes in one FIFO window", "    int n = 16;\n\n    if (S.txh == S.txt", "    int n = 17;\n\n    if (S.txh == S.txt"),
    ("transport: a slot's last word not compared", " || a->w[2] != b->w[2]", ""),
    ("movie: no STALL at once", "    if (ls_asked.run != r || now - ls_asked.at >= 30) {", "    if (now - ls_asked.at >= 30) {"),
    ("movie: never asks again", "    if (ls_asked.run != r || now - ls_asked.at >= 30) {", "    if (ls_asked.run != r) {"),
    ("movie: asks every poll", "        ls_asked.at = now;\n", "        ls_asked.at = now - 30;\n"),
    ("movie: no closing packet", "        if (ls_asked.run == r && S.v2)\n", "        if (0)\n"),
    ("movie: a closing packet with no ask", "        if (ls_asked.run == r && S.v2)\n", "        if (S.v2)\n"),
    ("movie: a closing packet for another run's ask", "        if (ls_asked.run == r && S.v2)\n", "        if (ls_asked.run && S.v2)\n"),
    ("movie: a closing packet to a v1 helper", "        if (ls_asked.run == r && S.v2)\n", "        if (ls_asked.run == r)\n"),
    ("parts: the check never in parts", "    return p ? ls_fold(ls_part(p)) : ls_hash();", "    return ls_hash();"),
    ("parts: the part by the wrong runs", "    int p = (int)(S.run >> 2) & 3;", "    int p = (int)S.run & 3;"),
    ("parts: a part not folded", "    return p ? ls_fold(ls_part(p)) : ls_hash();", "    return p ? ls_part(p) : ls_hash();"),
    ("parts: the table one part off", "    unsigned long at = ls_part_at[p - 1];", "    unsigned long at = ls_part_at[p % 3];"),
    ("parts: an empty entry read", "    return at ? *(volatile unsigned long *)at : 0;", "    return *(volatile unsigned long *)(at ? at : ls_part_at[0]);"),
    ("parts: a wait's packets do not say so", "#define LS_CAPS (LS_CAP_PARTS | LS_CAP_R2 | LS_PROBE_CAP | LS_TURN_CAP | LS_END_CAP | LS_PLACE_CAP)\n#ifdef",
     "#define LS_CAPS (LS_CAP_R2 | LS_PROBE_CAP | LS_TURN_CAP | LS_END_CAP | LS_PLACE_CAP)\n#ifdef"),
    ("parts: the wait's end does not say so", "                ls_send(S.up_pad, LS_CAPS);", "                ls_send(S.up_pad, 0);"),
    ("freeze: waiting never said", "#define LS_WAIT_IN() (LS_WAITED = 2)", "#define LS_WAIT_IN() (LS_WAITED = 1)"),
    ("freeze: waiting never ends", "#define LS_WAIT_OUT() (LS_WAITED = 1)", "#define LS_WAIT_OUT() (LS_WAITED = 2)"),
    ("hold: done() never asked", "    while (!done())\n        ;\n", "    (void)done;\n"),
    ("hold: waiting not said", "    LS_WAITED = 2;\n    while (!done())", "    LS_WAITED = 1;\n    while (!done())"),
    ("hold: waiting kept after", "        ;\n    LS_WAITED = 1;\n}", "        ;\n    LS_WAITED = 2;\n}"),
    ("hold: reads the UART", "    while (!done())\n        ;", "    while (!done())\n        ls_rx();"),
    ("hold: plays the run", "        ;\n    LS_WAITED = 1;\n}", "        ;\n    LS_WAITED = 1;\n    S.run++;\n}"),
    ("an overrun's FIFO kept", "        ls_drain();\n        s &= ~1;", "        s &= ~1;"),
    ("the probe never reported after a wait in the pad read", " && !LS_PROBE_SLOT(S.run)", ""),
    ("guard: never taken", "    if (LS_R32(g - (LS_IGR_GUARD - LS_IGR_EXECDMP)) == g) {", "    if (0) {"),
    ("guard: DCHG left set", "        LS_W16(0x25890008, (unsigned short)~0x0020);\n", ""),
    ("guard: jumps before DCHG is cleared", "        LS_W16(0x25890008, (unsigned short)~0x0020);\n        LS_JMP(g);",
     "        LS_JMP(g);\n        LS_W16(0x25890008, (unsigned short)~0x0020);"),
    ("guard: the wrong cell read", "LS_R32(g - (LS_IGR_GUARD - LS_IGR_EXECDMP))", "LS_R32(g)"),
    ("leave: one field", "#define LS_LEAVE_FIELDS 2", "#define LS_LEAVE_FIELDS 1"),
    ("leave: reset before it is said", "LS_LEAVING + LS_LEAVE_SAY + 7)", "LS_LEAVING + 4)"),
    ("leave: said, and still no reset", "#define LS_SAY() (ls_lv |= LS_LEAVE_SAY)", "#define LS_SAY() ls_lv"),
    ("leave: reset on top of saying it", "LS_LEAVING + LS_LEAVE_SAY + 7)", "LS_LEAVING + LS_LEAVE_SAY + 3)"),
    ("leave: the game's own four not shown", "#define LS_LEAVE_OWN ", "#define LS_LEAVE_OWNX "),
    ("leave: a settled leave let go", "(!held && !(ls_lv & LS_LEAVING))", "!held"),
    ("leave: outside a session", "    if (!S.seats || (!held", "    if ((!held"),
    ("leave: a release not counted", "        ls_lv = LS_LEAVE_NOT;", "        ;"),
    ("leave quiet: the fields count at once", "    if (ls_lq < LS_LEAVE_QUIET)\n        ls_lq++;", "    if (0)\n        ls_lq++;"),
    ("leave quiet: the fields never count", "    if (ls_lq < LS_LEAVE_QUIET)\n        ls_lq++;", "    if (1)\n        ls_lq++;"),
    ("leave quiet: one field too few", "    if (ls_lq < LS_LEAVE_QUIET)\n        ls_lq++;", "    if (ls_lq + 1 < LS_LEAVE_QUIET)\n        ls_lq++;"),
    ("leave quiet: a step does not start it again", "    ls_lq = 0;\n    ls_leave_watch(held);", "    ls_leave_watch(held);"),
    ("leave quiet: a step does not count", "    ls_lq = 0;\n    ls_leave_watch(held);", "    ls_lq = 0;"),
    ("leave quiet: a held-off field leaves", "    if (ls_lb)\n        return;\n", ""),
    ("leave quiet: the hold never read", "    if (ls_lb)\n        return;\n", "    if (0)\n        return;\n"),
    ("leave quiet: the hold never set", "#define LS_LEAVE_HOLD(v) (*(volatile unsigned char *)&ls_lb = (v))", "#define LS_LEAVE_HOLD(v) ((void)(v))"),
    ("leave quiet: a field's release not counted", "    else\n        ls_leave_watch(held);\n}", "    else\n        ls_leave_watch(1);\n}"),
    ("stop: no colour", "    LS_W16(0x25E7FFFE, LS_STOP_COLOUR);\n", ""),
    ("stop: sprites left on", "    LS_W32(0x25F800F0, 0);", ""),
    ("guard: LS_NO_GUARD ignored", "#ifndef LS_NO_GUARD\n    if (LS_R32", "#if 1\n    if (LS_R32"),
    ("igr diag: never sent", "#ifdef LS_IGR_DIAG\n    ls_igr_diag();\n#endif\n", ""),
    ("igr diag: the stub one long short", "    for (i = 0; i < 0x152; i++)", "    for (i = 1; i < 0x152; i++)"),
    ("igr diag: the wrong word", "    v[0] = (unsigned int)LS_R32(LS_IGR_EXECDMP);", "    v[0] = (unsigned int)LS_R32(LS_IGR_GUARD);"),
    ("lite: the mark never acted on", "        LS_JSR(g + 8);\n    }\n#endif", "        ;\n    }\n#endif"),
    ("lite: the mark not checked", "    if (LS_R32(g) == LS_LITE_MARK) ", "    if (1) "),
    ("lite: before the guard", "    if (LS_R32(g - (LS_IGR_GUARD - LS_IGR_EXECDMP)) == g) {",
     "    if (LS_R32(g) == LS_LITE_MARK)\n        LS_JSR(g + 8);\n    if (LS_R32(g - (LS_IGR_GUARD - LS_IGR_EXECDMP)) == g) {"),
    ("lite: the mark called, not the stub", "        LS_JSR(g + 8);", "        LS_JSR(g);"),
    ("lite: no colour stop when the reset did not take", "        LS_JSR(g + 8);\n    }\n#endif",
     "        LS_HALT();\n    }\n#endif"),
    ("wait leave: never looked", "        ls_wait_leave();\n", ""),
    ("wait leave: asks at once", "++ls_wl.n < 60)", "++ls_wl.n < 4)"),
    ("wait leave: over a running command", "if (!vb || p[0x62] & 1 || ", "if (!vb || "),
    ("wait leave: every combo of ids", "i = *p < 0x20 && LS_LEAVE_RAW(p[2]", "i = LS_LEAVE_RAW(p[2]"),
    ("wait leave: three buttons do", "LS_LEAVE_RAW(p[2], p[4]);      /* a pad;", "LS_LEAVE_RAW(p[2] & 0x0E, p[4]);      /* a pad;"),
    ("wait leave: a multitap's empty sockets stop it", "p += 2, --i && *p == 0xFF; )", "p += 2, 0; )"),
    ("wait leave: its interrupt left", "        if (!ls_wl.theirs)\n            LS_IST = ~LS_IST_SMPC;", "        ;"),
    ("wait leave: the game's interrupt taken", "if (!ls_wl.theirs)", "if (1)"),
    ("wait leave: the count kept for the next wait", "    ls_wl.n = 0;\n", ""),
]

SAVE_MUTATIONS = [
    ("save: a session's calls passed on", "    if (!LS_SAVE_ON())\n        return ls_save_real", "    if (0)\n        return ls_save_real"),
    ("save: the host never writes back", "        if (LS_SAVE->own)               /* its answer is the host's alone: every console says 0 */\n            ls_save_real(op, a, b, c, d);\n", ""),
    ("save: guests write back too", "        if (LS_SAVE->own)  ", "        if (1)  "),
    ("save: the host's answer passed on", "            ls_save_real(op, a, b, c, d);\n    } else if", "            return ls_save_real(op, a, b, c, d);\n    } else if"),
    ("save: a write past the block kept", "        if (size > LS_SAVE_MAX)\n            return LS_BUP_FULL;\n", ""),
    ("save: this console's date", "        return LS_BE32(LS_SAVE->dir + 24);", "        return LS_SAVE_REAL(op, a, b, c, d);"),
    ("save: another device answered", "    if (a)\n        return LS_BUP_NON;\n", ""),
    ("save: an empty block named", "    if (!LS_SAVE->len)\n        return 0;\n", ""),
    ("save: free space unsigned underflow", "                size = size > 60 ? size - 60 : 0;", "                size -= 60;"),
    ("save: the header block not counted", "            for (n--, size", "            for (size"),
    ("save hold: a leave not held off", "    LS_LEAVE_HOLD(1);\n", ""),
    ("save hold: never let go", "    LS_LEAVE_HOLD(0);\n", ""),
    ("save hold: let go before the call", "    r = LS_SAVE_REAL(op, a, b, c, d);\n    LS_LEAVE_HOLD(0);",
     "    LS_LEAVE_HOLD(0);\n    r = LS_SAVE_REAL(op, a, b, c, d);"),
    ("save hold: the passed-on call outside it", "    if (!LS_SAVE_ON())\n        return ls_save_real(op, a, b, c, d);",
     "    if (!LS_SAVE_ON())\n        return LS_SAVE_REAL(op, a, b, c, d);"),
    ("save hold: the write-back outside it", "            ls_save_real(op, a, b, c, d);\n    } else if",
     "            LS_SAVE_REAL(op, a, b, c, d);\n    } else if"),
    ("save: Dir with no room says found", "        else if (c < 1)\n            return -1;", "        else if (0)\n            return -1;"),
]


FAKE_MUTATIONS = [
    ("bupfake: an entry with another's number", "_bup_e5: bra 1f\\n mov #5,r0", "_bup_e5: bra 1f\\n mov #4,r0"),
    ("bupfake: two entries the same", "_bup_e4,_bup_e5,_bup_e6", "_bup_e4,_bup_e4,_bup_e6"),
    ("bupfake: the last entry's number", "_bup_e10: mov #10,r0", "_bup_e10: mov #0,r0"),
    ("bupfake: Verify not handed on", '#define LS_BUP_8  "_bup_e8"', '#define LS_BUP_8  "_bup_e0"'),
    ("bupfake: the hook's function not called", '2: .long " LS_BUP_TO "', '2: .long _ls_bup" "'),
    ("bupfake: the next function in the table's section", '        ".text\\n");', '        "");'),
]


# test_clock352: lsnet.h's call of LS_LITE_PREP, then each 352 game's own line (game, old, new)
CLOCK_MUTATIONS = [
    ("clock 352: the call dropped", "#ifdef LS_LITE_PREP\n        LS_LITE_PREP();", "#ifdef LS_LITE_PREP\n        ;"),
    ("clock 352: the call on the guard's path too", "#ifdef LS_GUARD_PREP\n        LS_GUARD_PREP();",
     "#ifdef LS_LITE_PREP\n        LS_LITE_PREP();"),
    ("clock 352: the call before the mark is read", "    if (LS_R32(g) == LS_LITE_MARK) {",
     "#ifdef LS_LITE_PREP\n    LS_LITE_PREP();\n#endif\n    if (LS_R32(g) == LS_LITE_MARK) {"),
]
CLOCK_PREP = "#define LS_LITE_PREP() ((void (*)(long))(*(volatile unsigned long *)0x06000320))(0)\n"
CLOCK_GAMES = ("burning-rangers", "warcraft-ii", "winter-heat")
CLOCK_FILES = {"warcraft-ii": "link.c"}         # as test_clock352's FILES
CLOCK_GAME_MUTATIONS = [(g, old, new) for g in CLOCK_GAMES for old, new in (
    (CLOCK_PREP, ""),
    (CLOCK_PREP, CLOCK_PREP.replace("))(0)", "))(1)")),
    (CLOCK_PREP, CLOCK_PREP.replace("0x06000320", "0x06000324")),
    (CLOCK_PREP, CLOCK_PREP.replace("LS_LITE_PREP", "LS_GUARD_PREP") if g != "burning-rangers" else "#define LS_NO_GUARD\n"),
)]


def prove(header, mutations, test, only, survived, games=()):
    src = open(header).read()
    patches = os.path.dirname(os.path.dirname(HERE))
    for name, old, new in [("", "", "")] + list(mutations):
        game = name if name in games else None
        if game:
            name = "clock 352: %s: %s" % (game, " ".join(new.split())[-34:] or "no line")
            src = open(os.path.join(patches, game, CLOCK_FILES.get(game, "hook.c"))).read()
        if name and only and not any(o in name for o in only.split(",")):
            continue
        assert not name or src.count(old) == 1, name
        tmp = tempfile.mkdtemp()
        try:
            shutil.copytree(HERE, os.path.join(tmp, "tests"))
            for h in ("igrdiag.h", "lsnet.h", "lssave.h", "bupfake.h"):
                shutil.copy(os.path.join(os.path.dirname(HERE), h), tmp)
            for g in games:
                os.makedirs(os.path.join(tmp, "p", g))
                shutil.copy(os.path.join(patches, g, CLOCK_FILES.get(g, "hook.c")), os.path.join(tmp, "p", g))
            with open(os.path.join(tmp, "p", game, CLOCK_FILES.get(game, "hook.c")) if game else
                      os.path.join(tmp, os.path.basename(header)), "w") as f:
                f.write(src.replace(old, new) if name else src)
            helper = os.path.join(tmp, "helper")
            os.symlink(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "helper"), helper)
            r = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(tmp, "tests"),
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                               env=dict(os.environ, LSNET_REPO=tmp,
                                        CLOCK352_PATCHES=os.path.join(tmp, "p") if games else patches))
            if not name:                        # tests that fail by themselves would catch every mutation
                if r.returncode:
                    sys.exit("%s fails on the unchanged copy:\n%s" % (test, r.stdout))
                continue
            print("%-36s %s" % (name, "caught" if r.returncode else "SURVIVED"))
            if not r.returncode:
                survived.append(name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def main():
    survived = []
    only = os.environ.get("PROVE_ONLY")          # e.g. PROVE_ONLY="leave,LEAD" to rerun a few
    prove(HEADER, MUTATIONS, "test_lsnet", only, survived)
    prove(SAVE_HEADER, SAVE_MUTATIONS, "test_lssave", only, survived)
    prove(FAKE_HEADER, FAKE_MUTATIONS, "test_bupfake", only, survived)
    prove(HEADER, CLOCK_MUTATIONS + CLOCK_GAME_MUTATIONS, "test_clock352", only, survived, CLOCK_GAMES)
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
