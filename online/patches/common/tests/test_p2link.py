#!/usr/bin/env python3
"""patches/common/p2link.h (the adapter on controller port 2 as a modem) built for the host and run against a model
of the adapter's side (p2link_host.c); then with a hook's p2hook.h (p2hook_host.c). Each mutation of a header must make
the same run fail.

  python -m unittest -v test_p2link      (from patches/common/tests; needs a host cc: CC, else cc or gcc)"""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CC = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")

# (what is broken, the text, its replacement)
MUTATIONS = (
    ("a chunk on the wire is added to", "        while ((P2.wire || P2.nout == P2_MAX)", "        while ((P2.nout == P2_MAX)"),
    ("the first frame says \"just started\"", "(P2.ready ? 0 : 4));", "(P2.ready ? 0 : 2));"),
    ("a writer that asks before each byte has a visit for each", "P2.out[P2.nout++] = v, P2.more = 1;", "P2.out[P2.nout++] = v;"),
    ("the last bytes wait for more", "            P2.more = 0;\n", ""),
    ("a failed knock leaves port 2 in direct mode", "    P2_IOSEL_W(0);\n}", "}"),
    ("the adapter's CRC is not checked", "    if (ce & 0xffff)\n", "    if (0)\n"),
    ("a dead link keeps its carrier", "            P2.cd = 0;\n            P2.seen = 1;\n", "            P2.seen = 1;\n"),
    ("a dead link is still visited", "        else if (P2.more &&", "        if (P2.more &&"),
    ("a frame without \"line up\"", "(P2.rseq & 0x80) >> 1 | P2_LINEUP | (P2.ready", "(P2.rseq & 0x80) >> 1 | (P2.ready"),
    ("the knock is three falls short", "    for (i = 8; i; i--) {", "    for (i = 2; i; i--) {"),    # the mark's first bit is one more
    ("an older firmware looks like an empty port", "        P2.other += !P2.on && i > 0 && in[0] == 0x5A;       /* only a knock tells: a call has frames cut short too */\n", ""),
    ("one bad knock looks like an older firmware", "    if (P2.on || P2.other < P2_KNOCKS)\n", "    if (0)\n"),
    ("the mark is SATURNET's", "P2_MARK = 0x3C", "P2_MARK = 0xC3"),
    ("the turn is not flipped on an answer", "        P2.nout = P2.wire = 0;\n        P2.tseq ^= 0x80;", "        P2.nout = P2.wire = 0;"),
    ("the room asks for a call three times", "        while (!P2.seen)                    /*", "        for (v = 3; v && !P2.seen; v--)     /*", ("-DCD0=0",)),
    ("a frame cut short is an older firmware", "!P2.on && i > 0 && in[0] == 0x5A", "i > 0 && in[0] == 0x5A"),
)


# p2hook.h and p2link.h's P2_FIELD: (what is broken, the file, the text, its replacement)
HOOK_MUTATIONS = (
    ("late: the header's check is SATURNET's", "p2link.h", "a ^ (a << 1 | a >> 7) ^ n ^ n << 2 ^ 0xAF", "~(a ^ n)"),
    ("late: the header's check misses two wrong bits", "p2link.h", "in[3] || in[2] > P2_MAX)", "in[3] || (in[2] > P2_MAX && (in[2] = P2_MAX, 0)))"),
    ("late: a visit that was cut off counts", "p2link.h", "    if (P2.visits != me) {\n        P2_UNMASK(sr);", "    if (0) {\n        P2_UNMASK(sr);"),
    ("late: a visit that was cut off starts a frame", "p2link.h", "        if (P2.visits != me)\n            return 0;\n", ""),
    ("late: an interrupt between the check and the bytes' way into the ring", "p2link.h", "failed:\n    (void)p2_mask();\n", "failed:\n"),
    ("late: an interrupt while bytes are taken from the ring", "p2link.h", "sr = p2_mask(), me = ++P2.visits;", "sr = 0, me = ++P2.visits;"),
    ("late: the leave does not close the adapter's frame", "p2link.h", "(P2.busy || P2.th", "(P2.th"),
    ("late: a frame given up in every field is not made again", "p2link.h", "            n++;                    /* once", "            (void)0;                    /* once"),
    ("late: no visit after a packet", "p2hook.h", "        return 3;\n", "        return 0;\n"),
    ("late: one visit whatever stands in the ring", "p2hook.h", "        return 3;\n", "        return 1;\n"),
    ("late: a visit for the receipt alone", "p2link.h", " - (P2.sent ? P2.nout : 0)", ""),
    ("late: V-BLANK-IN visits again after a packet's visit", "p2hook.h", "    if (P2H.went && ", "    if (0 && "),
    ("late: ... and leaves out what came too late for one", "p2hook.h", "    if (P2H.went && !p2_left()) {", "    if (P2H.went) {"),
    ("late: ... and leaves out the next field's too", "p2hook.h", "'s too */\n        P2H.went = 0;\n        return;\n", "'s too */\n        return;\n"),
    ("late: any byte begins a packet", "p2hook.h", "        if (v < 0xA3 || v > 0xA6) ", "        if (0) "),
    ("late: a visit where the pads are read", "p2hook.h", " < LS_P2_LAST;", " < 1000;"),
    ("late: the display is off, so there is room at every line", "p2hook.h", " && LS_P2_LINE() >= LS_P2_TOP;", ";"),
    ("late: double density's counter is taken as it is", "p2hook.h", " ? at >> 1 : at;", " ? at : at;"),
    ("late: V-blank begins at line 224 in every picture", "p2hook.h", " + (LS_P2_TVMD & 0x30)", " + 0"),
    ("late: a packet written during V-BLANK-IN's visit adds one to it", "p2hook.h", "    p2_pump(LS_P2_UNTIL);           /* and", "    p2_pump(LS_P2_UNTIL); ls_p2_flush(3); /* and"),
    ("late: a packet of V-BLANK-OUT's handler visits there", "p2hook.h", "if (ls_p2_v[0].came | ls_p2_v[1].came)", "if (ls_p2_v[0].came)"),
    ("late: a packet of V-BLANK-IN's handler visits there", "p2hook.h", "if (ls_p2_v[0].came | ls_p2_v[1].came)", "if (ls_p2_v[1].came)"),
    ("late: the game's routine is never over", "p2hook.h", "    ls_p2_v[0].came = 0;\n", ""),
    ("late: looks of many fields add up to a wait", "p2hook.h", "    ls_p2_v[0].came = 0;\n    P2H.idle = 0;\n", "    ls_p2_v[0].came = 0;\n"),
    ("late: a wait makes no visits of its own", "p2hook.h", "        else if (++P2H.idle >= LS_P2_POLL) {", "        else if (0) {"),
    ("late: a wait visits at every read", "p2hook.h", "        else if (++P2H.idle >= LS_P2_POLL) {", "        else {"),
    ("a game begins with the old waits", "p2link.h", "    P2.on = 1;\n    P2.hold = P2_LEAST;", "    P2.on = 1;\n    P2.hold = P2_CALM;"),
    ("a game: the adapter's checksum is not looked at", "p2link.h", "    if (sum[1] & 0xffff)\n", "    if (0)\n"),
    ("a game: the last bit of a byte is left out of it", "p2link.h", "    sum[1] = p2_crc1(sum[1], r & 1);\n    return r;", "    return r;"),
    ("a game: the empty bytes are in our checksum", "p2link.h", "            sum[0] = was[0];\n", "            sum[0] = sum[0];\n"),
    ("a game: ... and in the adapter's", "p2link.h", "            sum[1] = was[1];\n", "            sum[1] = sum[1];\n"),
    ("the short wait before the clock outlasts a bad frame", "p2link.h", "P2.hold < P2_CALM ? 8 : P2_SETUP", "8"),
    ("a bad frame at the shortest waits does not bring back the old ones", "p2link.h", "P2.hold < P2_CALM ? P2_CALM : 100;", "P2.hold < P2_CALM ? P2.hold : 100;"),
    ("one bad frame slows the whole call", "p2link.h", "        if (!(P2.visits & 63))", "        if (0)"),
    ("the short waits are tried again at once", "p2link.h", "        if (!(P2.visits & 63))", "        if (1)"),
    ("the wait after a bit is not lengthened again", "p2link.h", "        if (P2.hold < 100 && !p2_over(until)) ", "        if (0) "),
    ("the end during a visit leaves the port taken", "p2hook.h", "/* ls_p2_end came in during it */\n        p2_give();\n", "\n        P2.bad = 0;\n"),
    ("late: the receipt's frame takes no new bytes along", "p2link.h", "    if (!ahead)\n        P2.nout", "    if (ahead)\n        n = 0;\n    else\n        P2.nout"),
    ("they go under the turn of the bytes before them", "p2link.h", ", n = 0, ahead = 0x80;", ", n = 0, ahead = 1;"),
    ("late: ... and are gone if those were lost", "p2link.h", "                } else if (!ahead)\n", "                } else\n"),
    ("... and are taken from the ring twice", "p2link.h", "                    P2.nout = (p2_byte)live;\n", "                    P2.nout = 0;\n"),
    ("late: an interrupt while a receipt is acted on", "p2link.h", "            (void)p2_mask();\n            if (P2.visits == me && P2.ready && P2.nout) {\n",
     "            if (P2.visits == me && P2.ready && P2.nout) {\n                P2_POINT();\n"),
    ("late: a visit that was cut off acts on a receipt", "p2link.h", "            if (P2.visits == me && P2.ready && P2.nout) {", "            if (P2.ready && P2.nout) {"),
    ("a visit at a status read in the picture", "p2hook.h", "        ls_p2_v[0].low = 1;\n        ls_p2_vec(1);\n", "        ls_p2_v[0].low = 1;\n        p2_pump(0);\n"),
    ("a hook's own chain is taken for the game's routine", "p2hook.h", "    if (v->chain)\n        *v->chain = cur;\n    else\n", ""),
    ("the end takes the vector from a hook's chain", "p2hook.h", "        if (!v->chain)\n            LS_P2_SLOT_W", "        LS_P2_SLOT_W"),
    ("late: a visit while the game is at work", "p2hook.h", "&& !P2H.wait && ++P2H.none <= LS_P2_NONE)", "&& 0)"),
    ("late: a visit in V-blank for a game that writes its scroll there", "p2hook.h", "    if (LS_P2_AFTER) {\n        P2H.owed = 2;\n        return;\n    }\n", ""),
    ("late: ... after a packet", "p2hook.h", "return !ls_p2_v[0].low && !LS_P2_AFTER;", "return !ls_p2_v[0].low;"),
    ("late: ... behind V-BLANK-OUT each time", "p2hook.h", "    if (P2H.owed != 2)\n        return;\n    P2H.owed = 0;\n", "    P2H.owed = 0;\n"),
    ("late: ... and where the pads are read", "p2hook.h", " || (at >= LS_P2_LAST && at < LS_P2_TOP))", ")"),
    ("late: ... and in the last line before the picture", "p2hook.h", "at >= LS_P2_LAST && at < LS_P2_TOP", "at >= LS_P2_LAST"),
    ("late: ... and none after a V-BLANK-OUT that did not come", "p2hook.h", "    if (LS_P2_AFTER && P2H.owed == 2)\n        P2H.owed = 0;                       /* V-BLANK-OUT did not come */\n", ""),
    ("late: a game that keeps V-BLANK-OUT shut has no visit", "p2hook.h", "        if (LS_P2_AFTER && P2H.owed == 2 && ", "        if (0 && P2H.owed == 2 && "),
    ("late: ... in the game's V-BLANK-OUT routine", "p2hook.h", "P2H.owed == 2 && !(ls_p2_v[0].came | ls_p2_v[1].came)", "P2H.owed == 2"),
    ("late: ... at every status read", "p2hook.h", "            P2H.owed = 0;\n            goto visit;\n", "            goto visit;\n"),
    ("late: ... with the H-BLANK interrupt shut out", "p2hook.h", "                P2_UNMASK(sr);              /* a visit this wait", "                /* a visit this wait"),
    ("late: a visit keeps out what the game let in", "p2hook.h", "(LS_P2_LETS ? (was) & 0xF0 : 0xD0)", "(LS_P2_LETS ? 0xD0 : 0xD0)"),
    ("late: every game's visits let all in", "p2hook.h", "(LS_P2_LETS ? (was) & 0xF0 : 0xD0)", "((was) & 0xF0)"),
    ("late: a load has no visit at all", "p2hook.h", "&& !P2H.wait && ++P2H.none <= LS_P2_NONE)", "&& !P2H.wait)"),
    ("late: a wait has no visit at V-BLANK-IN", "p2hook.h", "&& !P2H.wait && ++P2H.none", "&& ++P2H.none"),
    ("late: a wait never ends", "p2hook.h", "        P2H.wait = P2H.info & 0x80;", "        P2H.wait |= P2H.info & 0x80;"),
    ("late: the packet that ends a wait stays", "p2hook.h", "        v = P2H.wait & ~P2H.info;", "        v = 0;"),
    ("late: a wait's every packet leaves at once", "p2hook.h", "        v = P2H.wait & ~P2H.info;", "        v = P2H.wait;"),
    ("late: another kind of packet ends the wait", "p2hook.h", "    } else\n        v = 0;", "    } else\n        v = P2H.wait;"),
    ("late: the fields without a visit add up", "p2hook.h", "    P2H.none = p2_left() ? LS_P2_NONE : 0;     /* the rest", "    /* the rest"),
    ("late: no turns after a long step", "p2hook.h", "P2H.turns = LS_P2_TURNS;", "P2H.turns = 0;"),
    ("late: the turns begin with a field without a visit", "p2hook.h", "        P2H.last = 0;\n", "        P2H.last = 1;\n"),
    ("late: a visit in turns makes all its exchanges", "p2hook.h", "    if (P2H.turns)\n        (void)p2_visit", "    if (0)\n        (void)p2_visit"),
    ("late: the turns never end", "p2hook.h", "        P2H.turns--;\n", ""),
    ("late: a wait of the hook's waits for its turn", "p2hook.h", "if (!P2H.last && !P2H.wait)", "if (!P2H.last)"),
    ("late: ... with the visits behind V-BLANK-OUT", "p2hook.h", "    P2H.none = p2_left() ? LS_P2_NONE : 0;     /* as", "    /* as"),
    ("late: the idle code's end is outside it", "p2hook.h", "- LS_P2_IDLE >= LS_P2_SPAN &&", "- LS_P2_IDLE > LS_P2_SPAN &&"),
    ("late: a visit lasts as long as the adapter takes", "p2hook.h", "    p2_pump(LS_P2_UNTIL);           /* and", "    p2_pump(0);           /* and"),
    ("late: ... and is made again when it was cut off", "p2link.h", " && P2_MORE() && !p2_over(until));", " && P2_MORE());"),
    ("late: ... while it is waited for", "p2link.h", "if (!--t || (!(t & 31) && p2_over(until)))\n                return -1;\n        p2_pause(P2.hold);", "if (!--t)\n                return -1;\n        p2_pause(P2.hold);"),
    ("late: ... at its first bit", "p2link.h", "if (!--i || (!(i & 31) && p2_over(until)))", "if (!--i)"),
    ("late: ... between two bytes", "p2link.h", "data = P2_DATA;\n\n    if (p2_over(until))\n        return -1;\n", "data = P2_DATA;\n"),
    ("late: a visit that is over is blamed on the cable", "p2link.h", "P2.hold < 100 && !p2_over(until))", "P2.hold < 100)"),
    ("late: ... and never counts as a failed one", "p2link.h", "        if (P2_COUNTS(until) && ", "        if (P2_COUNTS(until) && !p2_over(until) && "),
    ("late: every visit of a wait counts as a field", "p2link.h", "        if (P2_COUNTS(until) && ", "        if ("),
    ("late: a call is lost before the helper gives it up", "p2link.h", "#define P2_DEAD 400", "#define P2_DEAD 300"),
    ("late: more bytes than one frame holds wait a field each", "p2link.h", "((!LS_P2_AFTER && --n > 0) || (LS_P2_LATE && p2_left()))", "--n > 0"),
    ("late: ... also when the adapter's frame was full", "p2link.h", "    P2.full = LS_P2_FULL && in[2] >= P2_CHUNK;\n", ""),
    ("late: ... and where a full frame is all there is", "p2link.h", "LS_P2_FULL && in", "in"),
    ("late: ... without an end", "p2link.h", "? 1 : 3;", "? 1 : 99;"),
    ("late: a full ring's packet waits for V-BLANK-IN", "p2hook.h", "    return p2_left() > P2_CHUNK;", "    return 0;"),
    ("late: a visit while a movie waits for its frame change", "p2hook.h", "    if (film > 1)\n        return;\n", ""),
    ("late: a visit at the pads, after a routine of the game's that lasted into the picture", "p2hook.h",
     "    if (LS_P2_DENSE && LS_P2_LATE && !LS_P2_AFTER && !ls_p2_room())", "    if (0)"),
    ("late: a visit hides the word set for one V-blank", "p2hook.h", "    if (*(volatile unsigned short *)LS_P2_SEEN & LS_P2_SEEN_BITS) {", "    if (0) {"),
    ("late: any bit of that word keeps the visit away", "p2hook.h", "LS_P2_SEEN & LS_P2_SEEN_BITS) {", "LS_P2_SEEN) {"),
    ("late: a packet that should wait does not", "p2hook.h", "if ((!LS_P2_SPAN && !LS_P2_WAITS) || v)", "if (!LS_P2_SPAN || v)"),
    ("late: a packet's exchange keeps V-BLANK-OUT out", "p2hook.h", "    if (LS_P2_CLEAR && !v && ", "    if (0 && !v && "),
    ("late: ... nor early in V-blank", "p2hook.h", " && LS_P2_LINE() >= LS_P2_CLEAR)", ")"),
    ("late: ... nor at the end of a wait", "p2hook.h", "LS_P2_CLEAR && !v && ", "LS_P2_CLEAR && "),
    ("late: a movie is taken for a load", "p2hook.h", "LS_P2_SPAN && !film &&", "LS_P2_SPAN &&"),
    ("late: the adapter is not asked for short frames", "p2link.h", "P2_LINEUP (17 - P2_CHUNK)", "P2_LINEUP 1"),
    ("late: what is left waits for the 4th field", "p2hook.h", "p2_left() ? LS_P2_NONE : 0;     /* the rest", "0;     /* the rest"),
    ("the game's own pad request stays", "p2hook.h", "    *(volatile unsigned long *)LS_P2_ASK = LS_P2_ASK_NEW;\n", ""),
    ("a pad read under way is not waited for", "p2hook.h", "    while (LS_P2_SF() && --n)\n", "    while (0 && LS_P2_SF() && --n)\n"),
    ("late: one frame at the end of a pass that is all the game looks", "p2hook.h", "                if (LS_P2_ENDS)\n", "                if (0)\n"),
    ("late: ... none after one that ends in V-blank", "p2hook.h", "if (LS_P2_ENDS && P2H.owed == 2 && ", "if (0 && P2H.owed == 2 && "),
    ("late: ... with the pads' read not far", "p2hook.h", "(LS_P2_ENDS ? ls_p2_room() : ", "("),
    ("a masked wait makes no visit while a byte waits to be read", "p2hook.h", "    sr = p2_mask();\n    if (!LS_P2_VBLANK()) {\n        ls_p2_v[0].low = 1;",
     "    if (P2.rh != P2.rt)\n        return;\n    sr = p2_mask();\n    if (!LS_P2_VBLANK()) {\n        ls_p2_v[0].low = 1;"),
    ("a masked wait makes no visit", "p2hook.h", "    } else if (!LS_P2_AFTER && ls_p2_v[0].low && (!LS_P2_BRIEF || P2_SHUT(sr))) {", "    } else if (0) {"),
    ("a read that masks for a moment makes the visit", "p2hook.h", "(!LS_P2_BRIEF || P2_SHUT(sr))", "1"),
    ("... and a masked wait none", "p2hook.h", "(!LS_P2_BRIEF || P2_SHUT(sr))", "!LS_P2_BRIEF"),
    ("late: a masked status read visits in V-blank though the visit belongs behind V-BLANK-OUT", "p2hook.h", "    } else if (!LS_P2_AFTER && ls_p2_v[0].low && (", "    } else if (ls_p2_v[0].low && ("),
    ("the interrupt still due visits again", "p2hook.h", "        P2H.owed = 1;\n", ""),
    ("a visit after a routine that lasted into the picture", "p2hook.h", "    if (!LS_P2_LATE && !LS_P2_VBLANK())", "    if (0)"),
    ("late: an interrupt held up into the picture visits", "p2hook.h", "    if (!(came & 8))", "    if (0)"),
    ("the port is not given back", "p2hook.h", "    p2_off();\n", ""),
    ("the port is given back before the last bytes left", "p2link.h", "    int n = 2 * (P2_RING / 8) + 3;\n", "    int n = 0;\n"),
    ("a full receive ring is written over", "p2link.h", " && P2_USED(P2.rh, P2.rt) <= P2_RING - P2_MAX) {", ") {"),
    ("THRE with a full send ring", "p2link.h", "P2_USED(P2.th, P2.tt) > P2_RING - P2_BURST ? 0 :", "0 ? 0 :"),
    ("a chunk on the wire is added to", "p2link.h", "    if (!n)  ", "    if (1)  "),
    ("the hook says \"just started\"", "p2link.h", "(P2.ready ? 0 : 4));", "(P2.ready ? 0 : 2));"),
    ("a dead link keeps its carrier", "p2link.h", "            P2.cd = 0;\n            P2.seen = 1;\n", "            P2.seen = 1;\n"),
    ("the link begins again after its end", "p2hook.h", "        ls_p2_on = LS_P2_OVER;\n        return;\n", "        return;\n"),
    ("a second visit past V-blank", "p2link.h", " && P2_MORE() && !p2_over(until));", " && !p2_over(until));"),
)


def header(name="p2link.h"):
    with open(os.path.join(HERE, "..", name), newline="") as f:
        return f.read()


def run(header_text=None, defines=(), prog="p2link_host", hook_text=None):
    with tempfile.TemporaryDirectory() as tmp:
        os.mkdir(os.path.join(tmp, "tests"))
        with open(os.path.join(tmp, "p2link.h"), "w", newline="") as f:
            f.write(header() if header_text is None else header_text)
        with open(os.path.join(tmp, "p2hook.h"), "w", newline="") as f:
            f.write(header("p2hook.h") if hook_text is None else hook_text)
        for n in (prog + ".c", "p2_adapter_model.h"):
            shutil.copy(os.path.join(HERE, n), os.path.join(tmp, "tests"))
        exe = os.path.join(tmp, prog + ".exe")
        subprocess.run([CC, "-O1", "-Wall", "-Wextra", "-Werror", *defines, "-o", exe, os.path.join(tmp, "tests", prog + ".c")],
                       check=True)
        r = subprocess.run([exe], stdout=subprocess.PIPE, timeout=120)
        return r.returncode, r.stdout.decode()


@unittest.skipUnless(CC, "no host C compiler")
class P2Link(unittest.TestCase):
    def test_the_link_against_the_adapter_model(self):
        for defines in ((), ("-DCD0=0",), ("-DCD0=1",)):       # 0: the room, which asks before it believes in a call
            code, out = run(defines=defines)
            self.assertEqual((code, out.strip().splitlines()[-1]), (0, "ok"), out)

    def test_every_mutation_fails(self):
        base = header()
        for what, a, b, *defines in MUTATIONS:
            with self.subTest(what):
                self.assertEqual(base.count(a), 1, "stale mutation: " + what)
                code, out = run(base.replace(a, b), *defines)
                self.assertNotEqual(code, 0, what + " passed:\n" + out)
                self.assertIn("FAIL", out)

    def test_a_hooks_field_against_the_adapter_model(self):
        for defines in ((), ("-DP2_VISITS=2",), ("-DP2_VISITS=3",), ("-DP2_RING=32",), ("-DLS_P2_LATE=1",), ("-DLS_P2_LATE=1", "-DLS_P2_HANG=1")):
            code, out = run(defines=defines, prog="p2hook_host")
            self.assertEqual((code, out.strip().splitlines()[-1]), (0, "ok"), out)

    def test_every_hook_mutation_fails(self):
        for what, name, a, b in HOOK_MUTATIONS:
            with self.subTest(what):
                base = header(name)
                self.assertEqual(base.count(a), 1, "stale mutation: " + what)
                kw = {"header_text": base.replace(a, b)} if name == "p2link.h" else {"hook_text": base.replace(a, b)}
                code, out = run(defines=("-DLS_P2_LATE=1" if what.startswith("late:") else "-DP2_VISITS=2", "-Wno-unused", "-Wno-type-limits"), prog="p2hook_host", **kw)
                self.assertNotEqual(code, 0, what + " passed:\n" + out)
                # a wrong length writes past the driver's buffer: the program may be killed there, without a word (1: it failed by a check)
                self.assertTrue("FAIL" in out or code != 1, out)


if __name__ == "__main__":
    unittest.main()
