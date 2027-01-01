#!/usr/bin/env python3
"""Burning Rangers tests: br_pad.h on the host (host_pad.c), hook.c's tables and rules, and against the retail disc.
BR_CUE = the vanilla Redump cue (split tracks); without it the disc tests skip. The team rules (br_logic.h) are
test_br_logic.py's.

  BR_CUE="SRC.cue" python -m unittest -v test_br test_br_logic
"""

import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "tools"))
import mkbr  # noqa: E402
from mkdisc import Track, find, parse_cue  # noqa: E402

CUE = os.environ.get("BR_CUE")
CC = shutil.which(os.environ.get("CC", "cc"))
HOOK_SRC = None                     # prove_fail.py: a mutated hook.c
PAD_SRC = None                      # prove_fail.py: a mutated br_pad.h
CLEAN = (0x060D0000, 0x060D3800)    # NOTES.md, Code space: the canary-clean span (the pool now takes its first 1 KB)
POOL_END = 0x060D03E8 + 0x18        # the pool's first area ends: 810 entries (NOTES.md, The pool cap)
POOL_MORE = (0x0029DC20, 0x0029F000)    # its second area: 212 entries (NOTES.md, The pool's second area)


def hook_src():
    return HOOK_SRC if HOOK_SRC is not None else (HERE / "hook.c").read_text().replace("\r\n", "\n")


LD_SRC = None                       # prove_fail.py: a mutated hook.ld
MKONLINE_SRC = None                 # prove_fail.py: a mutated tools/mkonline.py
LSNET_SRC = None                    # prove_fail.py: a mutated common/lsnet.h


def ld_src():
    return LD_SRC if LD_SRC is not None else (HERE / "hook.ld").read_text().replace("\r\n", "\n")


def table(name, src=None):
    """A patch table of hook.c: [(addr, stock, word)], words as written (int or a symbol's text)."""
    src = src or hook_src()
    body = re.search(r"static const patch(?:16|32) %s\[\] = \{(.*?)\n\};" % name, src, re.S).group(1)
    defs = dict(re.findall(r"#define (\w+) +(0x[0-9A-Fa-f]+)", src))
    out = []
    for m in re.finditer(r"\{(0x[0-9A-Fa-f]+), (\w+), ([^}]+)\}", body):
        st = defs.get(m.group(2), m.group(2))
        out.append((int(m.group(1), 16), int(st, 16), m.group(3).strip()))
    return out


# The touch test's hurt sites (Retail.test_every_touch_hurt_site_is_patched finds them in 0.BIN): the gate's
# `mov.l lit,r4` (address, word), its literal 0x060FB064 (sole user) and the hurt's `jsr @r0`.
TOUCH_SITES = (
    (0x0603EAEE, 0xD407, 0x0603EB0C, 0x0603EAFC), (0x0603FF5C, 0xD41E, 0x0603FFD8, 0x0603FF6A),
    (0x06040536, 0xD413, 0x06040584, 0x06040544), (0x060405C4, 0xD41C, 0x06040638, 0x060405D2),
    (0x06040ABA, 0xD409, 0x06040AE0, 0x06040AC8), (0x060414B4, 0xD40C, 0x060414E8, 0x060414C2),
    (0x060423DA, 0xD408, 0x060423FC, 0x060423EC), (0x06042D6E, 0xD42A, 0x06042E18, 0x06042D7C),
    (0x060436AA, 0xD408, 0x060436CC, 0x060436BC), (0x06043898, 0xD40A, 0x060438C4, 0x060438A6),
    (0x06043B5A, 0xD40A, 0x06043B84, 0x06043B68), (0x06043CBC, 0xD417, 0x06043D1C, 0x06043CCA),
    (0x060441CE, 0xD41A, 0x06044238, 0x060441DC), (0x06046DC8, 0xD416, 0x06046E24, 0x06046DD6),
)


def game_file(cue):
    cue = Path(cue)
    t1 = Track(cue.parent / parse_cue(cue)[0])
    pvd = t1.user(16)
    root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    _, _, lba, size, _, _, _ = find(t1, root[0], root[1], mkbr.GAME_FILE)
    return t1.extent(lba, size)


def host_pad(lines, src=None):
    d = Path(tempfile.mkdtemp())
    shutil.copy(HERE / "host_pad.c", d)
    (d / "br_pad.h").write_text(src if src is not None else PAD_SRC if PAD_SRC is not None else
                                (HERE / "br_pad.h").read_text())
    exe = d / "host_pad"
    subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(d / "host_pad.c")],
                   check=True, capture_output=True)
    out = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True, text=True).stdout
    return out.split("\n")[:len(lines)]


BITS = [  # game word bit, wire bit (lsharness PAD_BITS: the Saturn pad, active high)
    (0x0001, 0x1000), (0x0002, 0x2000), (0x0004, 0x4000), (0x0008, 0x8000), (0x0010, 0x0100), (0x0020, 0x0200),
    (0x0040, 0x0400), (0x0080, 0x0800), (0x0100, 0x0010), (0x0200, 0x0020), (0x0400, 0x0040), (0x0800, 0x0080),
    (0x1000, 0x0008)]


@unittest.skipUnless(CC, "no host cc")
class Pad(unittest.TestCase):
    def test_every_button_maps_both_ways(self):
        out = host_pad(["wire %x" % g for g, _ in BITS] + ["game %x" % (w << 16) for _, w in BITS])
        self.assertEqual(out[:13], ["%04x" % w for _, w in BITS])
        self.assertEqual(out[13:], ["%04x" % g for g, _ in BITS])

    def test_sync_absent_and_a_leave_never_reach_the_game_as_buttons(self):
        out = host_pad(["game ffffffff", "game fffffffe", "game 0f000000", "game 0b000000", "game 0f00fcfd"])
        self.assertEqual(out, ["0000", "0000", "0070", "00b0", "0070"])    # A+B+C+Start: no Start (no reset, no pause)

    def test_lr_held_is_hidden_and_teleports_once_on_the_thirtieth_step(self):
        out = host_pad(["step 1 1840"] * 35 + ["step 1 0040", "step 1 1800"])
        self.assertEqual([o.split()[0] for o in out[:35]], ["0040"] * 35)   # L and R never reach the game
        self.assertEqual([o.split()[2] for o in out[:35]], ["0"] * 29 + ["1"] + ["0"] * 5)
        self.assertEqual(out[35], "0040 0000 0")                    # released: the count starts again
        self.assertEqual(out[36], "0000 0000 0")

    def test_a_long_hold_teleports_once_and_a_new_hold_again(self):
        out = host_pad(["step 0 1800"] * 300 + ["step 0 0000"] + ["step 0 1800"] * 30)
        fires = [k for k, o in enumerate(out) if o.endswith(" 1")]
        self.assertEqual(fires, [29, 330])                          # once in 300 steps held; again after a release

    def test_one_of_l_or_r_reaches_the_game(self):
        self.assertEqual(host_pad(["step 0 1000", "step 0 0800"]), ["1000 1000 0", "0800 0800 0"])

    def test_each_seat_has_its_own_edge_and_count(self):
        out = host_pad(["step 0 0040", "step 1 0040", "step 0 0040", "step 1 0000", "step 1 0040"])
        self.assertEqual(out, ["0040 0040 0", "0040 0040 0", "0040 0000 0", "0000 0000 0", "0040 0040 0"])

    def test_a_nonce_is_never_idle_sync_absent_or_a_leave(self):
        vals = [0, 0xFFFF, 0xFFFFFFFF, 0x0F00, 0x0F000F00, 0x12345678, 0x0F00FFFF, 0x10001]
        for o in host_pad(["nonce %x" % v for v in vals]):
            n = int(o, 16)
            self.assertNotIn(n, (0, 0xFFFF, 0xFFFE), o)
            self.assertNotEqual(n & 0x0F00, 0x0F00, o)

    def test_the_probe_finds_the_seat_holding_the_nonce_alone(self):
        out = host_pad(["probe 1234 12340000 0", "probe 1234 0 12340000", "probe 1234 12340000 12340000",
                        "probe 1234 0 0", "probe 1234 1234 0", "probe 1234 12348081 0"])
        self.assertEqual(out, ["0", "1", "-1", "-1", "-1", "-1"])

    def test_a_nonce_goes_up_in_the_button_word_with_no_stick(self):
        out = host_pad(["up 1234 0", "up 0f00 0", "up 0001 fcfd"])
        self.assertEqual(out, ["12340000", "0f000000", "0001fcfd"])

    def test_a_3d_pad_in_analog_mode_sends_its_stick_without_the_low_2_bits(self):
        out = host_pad(["stick 7 80 80", "stick 7 ff 00", "stick 7 03 fe", "stick 7 7f 81", "stick 3 10 f0",
                        "stick 0 80 80", "stick 2 ff ff"])
        self.assertEqual(out, ["8081", "fc01", "00fd", "7c81", "0000", "0000", "0000"])  # Y bit 0: a stick

    def test_each_seat_reads_analog_only_from_a_pad_with_a_stick(self):
        out = host_pad(["axes 00008081", "axes 0040fc01", "axes 008000fd", "axes 00400000", "axes 0f000000",
                        "axes ffffffff", "axes fffffffe", "axes 0000fcfc", "axes 00000001"])
        self.assertEqual(out, ["7 80 80", "7 fc 00", "7 00 fc", "3 80 80", "3 80 80", "3 80 80", "3 80 80",
                               "3 80 80", "7 00 00"])


    def test_the_voice_bits_are_no_button(self):
        out = host_pad(["vbits 0 0", "vbits 0 1", "vbits 1 0", "vbits 3 1", "game 00030000"])
        self.assertEqual(out, ["0000", "0001", "0002", "0003", "0000"])

    def test_the_voice_wait_ends_when_every_seat_ended_this_line(self):
        out = host_pad(["vdone 1 3 3", "vdone 1 3 2", "vdone 1 1 3", "vdone 2 1 1", "vdone 2 3 3", "vdone 1 ff 3",
                        "vdone 1 ff ff", "vdone 0 1 0", "vdone 1 3 1"])
        self.assertEqual(out, ["1", "0", "0", "1", "0", "1", "1", "0", "0"])


    def test_the_position_poll_passes_when_every_seat_passed_this_line(self):
        out = host_pad(["vpos 1 6 6", "vpos 1 6 2", "vpos 1 4 6", "vpos 0 4 5", "vpos 0 4 ff", "vpos 1 ff ff",
                        "vpos 1 7 6"])
        self.assertEqual(out, ["1", "0", "0", "1", "1", "1", "1"])


    def test_either_seats_start_skips_a_movie_and_nothing_else(self):
        out = host_pad(["mword 80 0", "mword 0 80", "mword 70 0", "mword 7f 4f", "mword 1fff 0", "mword 0 0"])
        self.assertEqual(out, ["0080", "0080", "0000", "0000", "0080", "0000"])

    def test_a_movie_is_over_when_every_seat_is_over(self):
        out = host_pad(["mover ffffffff ffffffff", "mover ffffffff fffffffe", "mover ffffffff 0", "mover 0 ffffffff",
                        "mover 08000000 ffffffff", "mover fffffffe fffffffe", "mover ffff0000 ffffffff",
                        "mover fffffffd ffffffff"])
        self.assertEqual(out, ["1", "1", "0", "0", "0", "1", "0", "0"])

    def test_one_pool_from_the_games_two_counts(self):
        out = host_pad(["pool 5 7 5", "pool 5 5 9", "pool 5 0 5", "pool 5 0 8", "pool 5 5 5", "pool 0 3 0", "pool 5 9 0", "pool 3 6 6"])
        self.assertEqual(out, ["7 2 0", "9 0 4", "0 0 0", "3 0 3", "5 0 0", "3 3 0", "4 4 0", "6 3 0"])


    def test_p1_has_landed_once_out_of_the_waits_and_the_drop_in(self):
        out = host_pad(["landed 1d", "landed b", "landed c", "landed d", "landed 0", "landed 1", "landed 2"])
        self.assertEqual(out, ["0", "0", "0", "0", "1", "1", "1"])

class Table(unittest.TestCase):
    def test_hook_carries_bos_words_as_mkbr_does(self):
        n = len(mkbr.COOP) + len(mkbr.SMOOTH) + len(mkbr.NO_TILT) + len(mkbr.NEAR)
        got = [(a, s, int(w, 16)) for a, s, w in table("bo")][:n]
        self.assertEqual(got, list(mkbr.COOP + mkbr.SMOOTH + mkbr.NO_TILT + mkbr.NEAR))

    def test_a_vertex_near_the_camera_is_clamped_not_dropped(self):
        # the two vertex transforms with the 32-bit matrix (the map's cells: master 0x06013C78, the slave's draw jobs
        # 0x06014750): a vertex nearer than the clamp depth takes that depth (stock: invalid, and every face holding it
        # is dropped: the black floor and wall flashes); each model draw gives such a vertex every clip bit (15), so a
        # face of such vertices only is still rejected. The 16-bit-matrix pair (models) stays stock
        w = dict((a, (s, n)) for a, s, n in mkbr.NEAR)
        self.assertEqual(len(w), len(mkbr.NEAR))
        self.assertEqual(len(w), 14)
        self.assertFalse({0x06013C16, 0x060146EE, 0x06014092, 0x060149AE} & set(w))     # the models' pair: stock
        for m32, clr, mac, fog in ((0x06013CBA, 0x06013CE4, 0x0E8F, 0x06013F34), (0x06014790, 0x060147BA, 0x0E8F, 0x0601489C)):
            self.assertEqual(w[m32][0], 0xE520)                          # mov #32,r5 (shll16 below: 32 units) ...
            self.assertEqual(w[m32][1] & 0xFF00, 0x9500)                 # ... -> mov.w @(disp,pc),r5: the clamp depth
            self.assertEqual([w[clr + k][0] for k in (4, 6, 8)], [0x4528, 0x3653, mac])     # shll16, cmp/ge, mac
            self.assertEqual(w[clr + 10][0] & 0xFF00, 0x8B00)            # bf: to the invalid return
            self.assertEqual([w[clr + k][1] for k in (4, 6, 8, 10)], [0x3653, mac, 0x8900, 0x6653])  # z < it: z = it
            self.assertEqual(w[fog], (0xC6C1, 0x9000 | (w[fog][1] & 0xFF)))                    # r0 = a depth >= it ...
            self.assertEqual(w[fog + 4], (0x3103, 0x3013))               # ... and z <= r0: clip code 15

    def test_up_and_down_never_tilt_the_smooth_camera(self):
        # the controller's pitch target (0x06024C4C): Up loads 0xE000, Down 0x2000, else 0; both loads become mov #0
        self.assertEqual(mkbr.NO_TILT, ((0x06024C52, 0x9001, 0xE000), (0x06024C60, 0x9015, 0xE000)))

    def test_entries_unique_aligned_and_changing(self):
        for name in ("bo", "lits", "sess16", "sess32", "touch16"):
            t = table(name)
            addrs = [a for a, _, _ in t]
            self.assertEqual(len(addrs), len(set(addrs)), name)
            for a, stock, new in t:
                self.assertEqual(a % (2 if name.endswith("16") or name == "bo" else 4), 0, hex(a))
                self.assertNotEqual("0x%04X" % stock if isinstance(stock, int) else stock, new, hex(a))

    def test_apply_refuses_a_wrong_stock_word(self):
        with self.assertRaises(SystemExit):
            mkbr.apply(bytes(429216), mkbr.COOP[:1])


class Source(unittest.TestCase):
    """Rules of hook.c that no host test reaches: each names what breaks without it."""

    def src(self):
        return hook_src()

    def test_vblank_steps_neither_rng_nor_field_counts_in_a_session(self):
        s = self.src()
        self.assertRegex(s, r"\{0x0600657C, 0x06024334, \(unsigned long\)hook_vbl(_entry)?\}")
        self.assertNotIn("0x06024334)", re.search(r"\nvoid hook_vbl\(.*?\n\}", s, re.S).group(0))     # the RNG is not called
        self.assertIn("{0x06006558, 0x7001, 0x7000}", s)
        self.assertIn("{0x0600655E, 0x7001, 0x7000}", s)

    def test_play_costs_the_vblank_only_a_count(self):
        # hook_vbl_entry is assembly (host_vbl.c stands in for it): ++vb.quiet, and hook_vbl(r15) only from VB_WAIT on
        entry = re.search(r'_hook_vbl_entry:\\n(.*?)1: \.long _hook_vbl\\n2: \.long _vb\\n"\);', self.src(), re.S).group(1)
        ops = [" ".join(x.split()) for x in re.sub(r'"\s*"', "", entry).split("\\n")]
        self.assertEqual(ops[:11], ["mov.l 2f,r1", "mov.w @r1,r0", "add #1,r0", "mov.w r0,@r1", "extu.w r0,r0",
                                    'mov #" VB_STR(VB_WAIT) ",r1', "cmp/hs r1,r0", "bt 3f", "rts", "nop",
                                    "3: mov.l 1f,r0"])
        self.assertEqual(ops[11:13], ["jmp @r0", "mov r15,r4"])
        self.assertIn("static struct { unsigned short quiet;", self.src())      # the word at vb+0

    def test_a_dead_uart_is_a_lost_call_after_120_reads(self):
        # under half a millisecond of ls_wait; 8 was a 30 us bus glitch (common/tests/test_lsnet.py counts them)
        self.assertRegex(self.src(), r"#define LS_LSR_GONE 120\s")

    def test_the_rigs_build_has_the_releases_pool_cap(self):
        # at the cap the thunk drops the map polygon: the rig may not drop one the release draws. So one cap and one
        # .hbss for every build, and the rig's mailbox in none of the pool's bytes but where the rig looks for it
        s = self.src()
        self.assertEqual(re.findall(r'#define POOL_CAP "(\w+)"', s), ["0x%08X" % (POOL_END - 0x18)])
        self.assertEqual(re.findall(r'#define HBSS_AT "(\w+)"', s), ["0x%08X" % POOL_END])
        self.assertIn('2: .long " POOL_CAP "', s)
        (at,) = re.findall(r"\.mbox (0x\w+) ", ld_src())
        self.assertEqual(int(at, 16), 0x06001400)
        self.assertIn("#define LS_MB     0x26001400 ", s)
        self.assertRegex((HERE / "../../rig/games/burning_rangers.py").read_text(), r'"br": dict\([^#]*mb=0x06001400,')

    def test_the_freeze_report_is_on(self):
        # in every build; the home keeps its 400 B floor with it (Retail.test_the_hook_fits_its_home)
        self.assertNotIn("LS_NO_STUCK", self.src())

    def test_the_rig_counts_the_pools_refusals(self):
        sys.path.insert(0, str(HERE / "../../rig"))
        import lsharness
        self.assertEqual(lsharness.POOL_HOLDS, (POOL_END - 0x060CB800) // 0x18 + (POOL_MORE[1] - POOL_MORE[0]) // 0x18)
        p = {}
        n = lsharness.POOL_HOLDS
        for run, wanted in ((1, 0), (2, n), (3, n + 15), (4, n + 1), (5, 300)):
            lsharness.pool_note(p, run, wanted)
        self.assertEqual(p, {"most": n + 15, "at": 3, "refused": 16, "in": 2, "fields": 4})
        self.assertIn("refused 16 entries in 2 fields", lsharness.pool_line(p))
        self.assertIn("not counted", lsharness.pool_line({}))           # no probe in that hook: never "0 refused"

    def test_each_pad_step_restarts_the_vblank_leaves_count(self):
        # without it hook_vbl reads the SMPC in play, 12 s after the last wait
        self.assertRegex(self.src(), r"CALL\(PARSE\)\(\);\n    vb\.quiet = 0;\n")

    def test_the_code_above_the_pool_cap_is_copied_at_boot(self):
        self.assertIn("    BOOT_COPY(hcode);\n", self.src())
        if not (HERE / "build" / "hook.sym").is_file():
            self.skipTest("needs ./build.sh: where the built hook puts that code is not checked")
        sym = mkbr.symbols(HERE / "build" / "hook.sym")
        self.assertEqual((sym["_hcode"], sym["_hcode_lma"]), (sym["_hbss_end"], sym["_text2_lma"] - sym["_hcode_end"] + sym["_hcode"]))
        self.assertLessEqual(sym["_hcode_end"], mkbr.HOME)

    def test_each_step_moves_the_rng_once_and_the_counts_by_the_frame(self):
        take = re.search(r"static void take\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertEqual(take.count("CALL(0x06024334)();"), 1)
        self.assertIn("G32(0x228) += G8(2) + 1;", take)
        self.assertIn("G32(0x30C) += G8(2) + 1;", take)

    def test_arming_seeds_the_rng_and_zeroes_the_counts(self):
        arm = re.search(r"static void arm\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("RNG_STATE = G.seed;", arm)
        self.assertIn("G32(0x0C) = G32(0x228) = G32(0x30C) = 0;", arm)

    def test_every_generator_and_the_clock_start_alike(self):
        s = self.src()
        arm = re.search(r"static void arm\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("W32(RNG2) = W32(RNG2 + 4) = 0;", arm)
        self.assertIn("RNG3 = G.seed ^ 0x075BCD15;", arm)
        self.assertIn("rtc();", arm)
        parse = re.search(r"long hook_parse\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (S.armed)\n        rtc();", parse)

    def test_loads_never_step(self):
        s = self.src()
        sites = re.search(r"sites_main\[\] = \{(.*?)\};", s, re.S).group(1)
        for load in ("0x0601CBDE", "0x060085D8", "0x060085DE", "0x06008650", "0x06008656"):
            self.assertNotIn(load, sites)
            self.assertIn(load, s)                                  # named as a load's, not counted as unknown

    def test_each_player_reads_its_own_camera(self):
        s = self.src()
        self.assertIn("{0x06029F68, PLAYER, (unsigned long)hook_player_entry}", s)
        self.assertIn("{0x0602AA44, PLAYER, (unsigned long)hook_player_entry}", s)
        pl = re.search(r"void hook_player\(unsigned long obj\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("cam_img[*(volatile unsigned char *)(W32(obj + 4) + 2) & 0x80 ? 1 : 0] + CAM_GBR", pl)
        call = pl.index("cam_call(PLAYER, obj);\n    for")
        self.assertLess(pl.index("= mine[i];"), call)
        self.assertIn("= keep[i];", pl[call:])

    def test_each_camera_follows_its_own_player(self):
        # the dispatcher's target read 0x06023BE8: slot -> table 0x06023CAC -> the cell's object (slot 0: 0x060FB064,
        # slot 4: 0x060FB068); P2's pass swaps those cells (cam_swap), so slot 0 is P2 there and slot 4 would be P1
        # (NOTES.md, seat 1's console draws P1's camera)
        cam = re.search(r"void hook_cam\(unsigned long obj\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("cam_img[s][CAM_TARGET] = G.target ? G.target : 0;", cam)
        self.assertLess(cam.index("cam_img[s][CAM_TARGET]"), cam.index("cam_swap();"))

    def test_the_cameras_are_left_after_both_ran(self):
        cam = re.search(r"void hook_cam\(unsigned long obj\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        loop = cam.index("for (s = 0; s < 2; s++)")
        self.assertGreater(cam.index("cam_leave();"), loop)
        self.assertIn("cam_swap();", cam)

    def test_the_voice_wait_is_the_sessions(self):
        s = self.src()
        self.assertIn("{0x0604BDE8, 0x430B6422, (unsigned long)hook_voice}", s)
        v = re.search(r"long hook_voice\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("done = br_voice_done(G.voice, G.vflag[0], G.vflag[1]);", v)
        st = re.search(r"static void step\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("G.voice++;", st)
        self.assertIn("br_voice_bits(G.voice, !playing)", st)

    def test_the_polygon_pool_is_capped_below_the_home(self):
        s = self.src()
        self.assertIn("{0x06037930, POOL_BUCKETS, (unsigned long)pool_a}", s)
        self.assertIn("{0x06037A9C, POOL_BUCKETS, (unsigned long)pool_b}", s)
        self.assertIn('cmp/hi r12,r9' + chr(92) + 'n  bt 20f', s)        # past the first area: never written there
        self.assertIn('POOL_THUNK("pool_a", "0x0603787C", "0x0603789E");', s)
        self.assertIn('POOL_THUNK("pool_b", "0x060379C2", "0x060379E4");', s)

    def test_a_full_polygon_pool_goes_on_in_its_second_area(self):
        # 825 entries were wanted at one view (NOTES.md): a full first area links on, and only a full second one drops
        s = self.src()
        lo, hi = POOL_MORE
        self.assertEqual((hi - lo) % 0x18, 0)               # the pointer lands on the end, so one compare finds it
        self.assertEqual(re.findall(r'#define POOL_MORE "(\w+)"', s), ["0x%08X" % lo])
        self.assertEqual(re.findall(r'#define POOL_MORE_END "(\w+)"', s), ["0x%08X" % hi])
        t = re.search(r"#define POOL_THUNK(.*?)\nPOOL_THUNK", s, re.S).group(1)
        full, more = t.index("cmp/eq r12,r9" + chr(92) + "n  bt 5f"), t.index("20: mov.l 23f,r9")
        self.assertLess(full, t.index("cmp/hi r12,r9"))     # a full second area is refused before the entry is added
        self.assertLess(t.index("cmp/hi r12,r9"), more)
        self.assertIn('23: .long " POOL_MORE "', t)
        self.assertIn('22: .long " POOL_MORE_END "', t)
        # each console's own picture: the rig's seat comparisons leave both areas out
        sys.path.insert(0, str(HERE / "../../rig"))
        from games import burning_rangers
        for a in ((0x060CB700, 0x060D0000), POOL_MORE):
            self.assertTrue(any(x <= a[0] and a[1] <= y for x, y in burning_rangers.BR_NOISE), "%08X" % a[0])
        self.assertRegex(t, r'20: mov\.l 23f,r9\\n  bra 21b\\n')      # the moved entry is added like any other

    def test_p2_joins_when_p1_has_landed(self):
        s = self.src()
        t = re.search(r"static void team\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (G.walk || STATE(P2_OBJ) == ST_WAIT)\n        join_p2();", t)
        j = re.search(r"join_p2\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (STATE(P2_OBJ) == ST_WAIT && STATE(P1_OBJ) == ST_DROP)", j)
        self.assertIn("drop_in(1);", j)
        self.assertIn("    *(volatile unsigned char *)(W32(me + 4) + 1) = ST_DROP;", s)
        self.assertIn("else if (br_p1_landed(STATE(P1_OBJ)))", j)
        self.assertIn("teleport(1);", j)

    def test_p2_comes_beside_p1_after_the_drop_in(self):
        # Mission 1's intro shuts the entrance door by its own count; P2 stopped in it. The source only: the plays are the proof
        s = self.src()
        j = re.search(r"join_p2\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertRegex(j, r"drop_in\(1\);\n\s+G\.walk = ROUND == 0;")                                # Mission 1 alone
        self.assertRegex(s, r"#define ROUND +G8\(0x14\)")
        self.assertRegex(j, r"teleport\(1\);\n\s+if \(G\.walk && me - 0x06000000 < 0x100000 && to - 0x06000000 < 0x100000\).*\n\s+W32\(me \+ 0x30\) = W32\(to \+ 0x30\) - BESIDE;\n\s+G\.walk = 0;")  # once
        self.assertIn("G.over = G.walk = 0;", s)                        # the scene left before the landing

    def test_a_warp_takes_p2_along_and_moves_both_cameras(self):
        s = self.src()
        self.assertIn("{0x06016846, 0xD214, 0xD014}", s)
        self.assertIn("{0x06016898, 0x060FB064, (unsigned long)warp_a}", s)
        self.assertIn("{0x060168F4, 0xD212, 0xD012}", s)
        self.assertIn("{0x06016940, 0x060FB064, (unsigned long)warp_b}", s)
        w = re.search(r"void warp_after\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("W32(p2 + 0x30 + 4 * i) = W32(p1 + 0x30 + 4 * i);", w)
        self.assertIn("cam_shift(cam_img[0], d1);", w)
        self.assertIn("cam_shift(cam_img[1], d2);", w)

    def test_no_nonce_reaches_the_game_after_the_probe(self):
        s = self.src()
        self.assertIn("G.probe = 0;                        /* found: the nonce stops going up */", s)
        self.assertIn("} else if (G.drain && w[G.seat] == br_up(G.nonce, 0)) {\n        G.drain--;\n        w[0] = w[1] = 0;", s)
        self.assertIn("G.drain = BR_DRAIN_RUNS;", s)
        self.assertIn("|| G.probe || G.drain ? BR_VOICE_ANY", s)

    # ---- analog: a 3D pad's stick (the move 0x0602C07E takes it for a type 7, the D-pad for a 3) ----

    def parse(self):
        return re.search(r"long hook_parse\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)

    def test_the_pads_are_four_bytes(self):
        self.assertIn("#define LS_PADW  4\n", self.src())

    def test_this_consoles_stick_is_read_from_its_own_pad_before_the_sessions_go_in(self):
        p = self.parse()
        self.assertIn("    G.stick = 0;\n", p)
        loop = p[p.index("for (i = 0; i < 6; i++)"):p.index("break;")]
        self.assertIn("G.local = PAD_HELD[i];", loop)
        self.assertIn("G.stick = PAD_TYPE[i] == 7 ? br_stick(7, AX_X[i], AX_Y[i]) : 0;", loop)  # the same connector
        self.assertLess(p.index("CALL(PARSE)();"), p.index("G.stick = PAD_TYPE[i]"))
        self.assertLess(p.index("G.stick = PAD_TYPE[i]"), p.index("feed_tables();"))   # before the run's go in
        s = self.src()
        self.assertIn("#define AX_X       ((volatile unsigned char *)0x060FF052)", s)   # the parser's analog tables
        self.assertIn("#define AX_Y       ((volatile unsigned char *)0x060FF05E)", s)
        self.assertIn("#define AX_R       ((volatile unsigned char *)0x060FF076)", s)
        self.assertIn("#define AX_L       ((volatile unsigned char *)0x060FF082)", s)

    def test_a_call_that_parses_no_pads_keeps_this_consoles_pad(self):
        # the parser returns without parsing pads when SMPC has none (0x060071EA), reads the clock (0x060071FC) or
        # gets part of the data (0x060072AE): the tables then hold the run's pads the hook put there, not this
        # console's (rig anB2: seat 1's Control Pad sent seat 0's stick at 2 of 1,498 runs)
        p = self.parse()
        self.assertIn("    if (S.armed)\n        PAD_TYPE[0] = BR_NO_PARSE;\n    CALL(PARSE)();", p)
        guard = p[p.index("    if (PAD_TYPE[0] != BR_NO_PARSE) {"):]
        self.assertLess(guard.index("G.local = 0;"), guard.index("    }\n    leave_watch"))
        self.assertIn("G.stick = PAD_TYPE[i] == 7", guard[:guard.index("    }\n    leave_watch")])
        self.assertIn("#define BR_NO_PARSE 0xFF", self.src())     # no connector type the parser writes

    def test_the_stick_goes_up_with_the_button_word(self):
        s = self.src()
        self.assertIn("S.local = G.probe ? br_up(G.nonce, 0) : br_up((unsigned short)(br_wire(G.local) | "
                      "br_voice_bits(G.voice, !playing) |", s)
        self.assertIn("(G.passed ? BR_VOICE_POS : 0)), G.stick);", s)
        self.assertIn("S.local = G.probe ? br_up(G.nonce, 0) : br_up(br_wire(G.local), G.stick);", self.movie())

    def test_each_seat_is_analog_from_its_own_bundle_and_a_downed_ranger_is_still(self):
        take = re.search(r"static void take\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("G.ana[s] = (unsigned char)br_axes(G.down[s] ? 0 : w[s], &G.ax[s], &G.ay[s]);", take)
        self.assertLess(take.index("w[0] = w[1] = 0;"), take.index("G.ana[s] ="))    # the probe's runs: digital
        self.assertIn("(unsigned char)(w[s] >> 16 & BR_VOICE_BITS)", take)
        self.assertIn("(unsigned char)(w[s] >> 16 & 6)", take)
        self.assertIn("G.pads.held[i] = G.pads.lr[i] = G.down[i] = G.ana[i] = 0;", self.src())

    def test_the_game_reads_each_seats_type_and_stick_from_the_run(self):
        s = self.src()
        ft = re.search(r"static void feed_tables\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        # the stock pad step after the parse copies PAD_TYPE into each record and, for a 7, the tables' stick
        self.assertIn("PAD_TYPE[i] = i < 2 ? (G.ana[i] ? 7 : 3) : 0;", ft)
        self.assertIn("AX_X[i] = G.ax[i];", ft)
        self.assertIn("AX_Y[i] = G.ay[i];", ft)
        self.assertIn("AX_R[i] = AX_L[i] = 0;", ft)
        # at the step, the pad step's own map (0x06006C2E, after its parse call) puts the tables into P1 and P2's
        # words and records: a 7's type and stick, a 3's type; then each record's stick, centred for a 3
        fd = re.search(r"static void feed\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertLess(fd.index("feed_tables();"), fd.index("pad_map();"))
        self.assertLess(fd.index("pad_map();"), fd.index("W16(REC_P1 + 10) = (unsigned short)(G.ax[0] << 8 | G.ay[0]);"))
        self.assertIn("W16(REC_P2 + 10) = (unsigned short)(G.ax[1] << 8 | G.ay[1]);", fd)
        pm = re.search(r'__asm__\(".text\\n.global _pad_map\\n_pad_map:\\n(.*?)"\);', s, re.S).group(1)
        self.assertIn("sts.l pr,@-r15", pm)        # the map's epilogue pops the PR its pad step pushed
        self.assertIn("jmp @r0", pm)
        self.assertIn(".long 0x06006C2E", pm)

    def test_the_smooth_camera_stays_digital_for_an_analog_pad(self):
        self.assertIn((0x06024BD4, 0x6030, "0xE003"), table("bo"))  # Bo's: P1's record type read as 3 by the camera

    def test_the_game_knows_two_players_in_play(self):
        t = re.search(r"static void team\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("G8(0x18) = 1;", t)
        self.assertIn("p2 = CRYSTALS(STATS_P2V) != G.team.pool ? CRYSTALS(STATS_P2V) : CRYSTALS(STATS_P2);", t)
        self.assertIn("CRYSTALS(STATS_P1) = CRYSTALS(STATS_P2) = CRYSTALS(STATS_P2V) = G.team.pool;", t)

    def test_a_teleport_brings_its_camera(self):
        tp = re.search(r"static void teleport\(int seat\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("cam_img[seat][i] = cam_img[!seat][i];", tp)
        self.assertIn("cam_leave();", tp)

    def test_the_position_poll_is_the_sessions(self):
        s = self.src()
        self.assertIn("{0x0601D63C, VOICE_POS, (unsigned long)hook_voice_pos}", s)
        self.assertIn("return br_voice_pos_done(G.voice, G.vpos[0], G.vpos[1]);", s)
        self.assertIn("(G.passed ? BR_VOICE_POS : 0)", s)

    def test_the_talking_models_clock_is_the_sessions(self):
        s = self.src()
        self.assertIn("{0x06038B94, VOICE_NOW, (unsigned long)hook_voice_now}", s)
        self.assertIn("return (long)G32(0x30C) * 0x170;", s)
        self.assertIn("G32(0x30C) += G8(2) + 1;", s)

    def test_the_stream_cameras_clock_is_the_sessions(self):
        # the stream camera (handler 0x060239B8 -> 0x06023F08: the mission restart's and the results' cuts) walks its
        # cue list by the CD stream's play position (0x0604BEA6: each console's own CD) and its random cuts draw from
        # the game's RNG 0x06023720 (0x060240AA): the consoles split one run apart (rig e0/e1: run 2025 vs 2026). In a
        # session it reads the session's clock, as the talking model does; offline the stock literal (sess32 only).
        s = self.src()
        sess = s[s.index("static const patch32 sess32[] = {"):]
        sess = sess[:sess.index("};")]
        self.assertIn("{0x06023F50, STREAM_NOW, (unsigned long)hook_voice_now}", sess)
        self.assertIn("#define STREAM_NOW 0x0604BEA6", s)
        lits = s[s.index("static const patch32 lits[] = {"):]
        self.assertNotIn("0x06023F50", lits[:lits.index("};")])

    def test_a_hit_with_no_crystals_downs_the_seat_unless_its_partner_is_down(self):
        s = self.src()
        self.assertIn("{0x0602FF4C, SCENE_SET, (unsigned long)hook_death_entry}", s)
        d = re.search(r"void hook_death\(long scene\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("int seat = P1_OBJ == P2_OBJ;", d)
        self.assertIn("G.over = S.armed && scene == SCENE_OVER;" + chr(10) + "        scene_call(scene);", d)
        self.assertIn("scene != SCENE_OVER || br_down_ends(&G.team, G.down[!seat])) {", d)   # pool 0: game over
        self.assertIn("G.down[seat] = 1;", d)

    def test_a_pit_downs_either_seat(self):
        s = self.src()
        for lit in ("0x0601DE80", "0x0603D2AC"):
            self.assertIn("{%s, SCENE_SET, (unsigned long)hook_death_entry}" % lit, s)
        self.assertIn("{0x0601DDF4, PIT_FALL, (unsigned long)hook_fall_entry}", s)
        self.assertIn("{0x060196DC, PIT_BOX, (unsigned long)hook_box_entry}", s)
        pit = re.search(r"static void pit\(unsigned long fn, unsigned long obj\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (!G.down[0])", pit)
        self.assertIn("P1_OBJ = P2_OBJ;", pit)
        self.assertIn("if (!G.down[1]", pit)

    def test_either_seat_rescues_and_the_team_counts_it(self):
        s = self.src()
        self.assertIn("{0x06039274, 0x4F22, 0xD024}", s)
        self.assertIn("{0x06039308, 0x060FB064, (unsigned long)hook_rescue_entry}", s)
        r = re.search(r"void hook_rescue\(unsigned long obj\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("P1_OBJ = P2_OBJ;", r)
        self.assertIn("br_rescue(&G.team, s);", r)
        self.assertIn("if (RESCUED(obj))", r)

    def test_the_team_steps_the_rules_and_shares_the_pool(self):
        t = re.search(r"static void team\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("r = br_step(&G.team, G.down[0], G.down[1]);", t)
        self.assertIn("teleport(s);", t)
        self.assertIn("CRYSTALS(STATS_P1) = CRYSTALS(STATS_P2) = CRYSTALS(STATS_P2V) = G.team.pool;", t)
        self.assertIn("br_collect(&G.team, 1, g1);", t)
        tk = re.search(r"static void take\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("if (G.down[s])", tk)

    def test_objects_run_near_either_players_camera(self):
        s = self.src()
        for lit in ("0x06038A00", "0x060390C0", "0x0603A048", "0x0603B6AC", "0x0603BFDC", "0x0603C064"):
            self.assertIn("{%s, NEAR_A, (unsigned long)near_a}" % lit, s)
        self.assertIn("{0x06039FEC, NEAR_B, (unsigned long)near_b}", s)
        self.assertIn("near_cell[1] = (unsigned long)cam_img[1];", s)
        self.assertIn("add #4,r9", s)
        # ... or near either player (a room camera, mode 3, holds both cameras in P1's room: a survivor near P2 alone)
        self.assertIn("near_cell[2] = P1_OBJ;", s)
        self.assertIn("near_cell[3] = P2_OBJ >= 0x06000000 && P2_OBJ < 0x06100000 ? P2_OBJ : P1_OBJ;", s)
        self.assertIn("add #8,r9", s)
        self.assertIn("add #12,r9", s)

    def test_objects_are_seen_from_either_players_camera(self):
        s = self.src()
        for lit in ("0x06038A44", "0x060390A4", "0x06039128", "0x0603ACBC"):
            self.assertIn("{%s, LOS_CAM, (unsigned long)los_a}" % lit, s)
        self.assertIn("  mov.l 6f,r2" + chr(92) + "n  add #4,r2", s)

    def test_the_area_window_follows_p1s_camera_copy_in_a_session(self):
        s = self.src()
        self.assertIn("{0x06018600, 0x8903C443, (unsigned long)hook_ref}", s)
        self.assertIn("{0x060185F8, 0xD406, 0xD001}", s)
        self.assertIn("bt 3f\\n  mov.l 4f,r4", s)
        self.assertIn("4: .long _near_cell", s)

    def test_a_cell_outside_the_map_is_a_wall(self):
        s = self.src()
        self.assertIn("{0x0603D470, 0xC51B20DE, (unsigned long)cell_q}", s)
        self.assertIn("{0x0603D468, 0xDC18, 0xD001}", s)
        self.assertIn("mov.w @(0x34,gbr),r0\\n  mul.l r0,r12", s)
        self.assertIn("cmp/hs r12,r4\\n  bt 9f", s)
        self.assertIn("9: mov.l 2f,r12\\n  mov #1,r0", s)

    VIEW_WORDS = (("0x06009A00", "0xC561", "0xC5BB"), ("0x06009A36", "0xC560", "0xC5BA"),
                  ("0x06041626", "0xC562", "0xC5E2"), ("0x0604162E", "0xC561", "0xC5BB"),
                  ("0x06041636", "0xC560", "0xC5BA"), ("0x060443E6", "0xC561", "0xC5BB"),
                  ("0x0603F382", "0xC562", "0xC5E2"), ("0x0603F38E", "0xC560", "0xC5BA"),
                  ("0x0603F39A", "0xC561", "0xC5BB"), ("0x0603F40E", "0xC631", "0xC671"),
                  ("0x060376D4", "0xC62C", "0xC6D9"), ("0x060376D8", "0xC62D", "0xC6DA"),
                  ("0x060376DC", "0xC62E", "0xC6DB"))

    def test_the_view_readers_take_this_consoles_camera(self):
        s = self.src()
        for addr, stock, word in self.VIEW_WORDS:
            self.assertIn("{%s, %s, %s}" % (addr, stock, word), s)
        for lit in ("0x0600F7E8", "0x0601039C", "0x06034AAC"):
            self.assertIn("{%s, 0x060FB09C, (unsigned long)&view_ptr}" % lit
                          if lit == "0x0600F7E8" else "{%s, 0x060FB0A0, (unsigned long)&view_ptr}" % lit, s)
        self.assertIn("view_ptr = (unsigned long)cam_img[br_view_seat(G.seat)];", s)

    def test_the_map_is_drawn_for_this_consoles_players_zone(self):
        # the slave's zone lookup 0x060349F0 (the map renderer's, 0x060376CE) reads its player through its sole
        # literal 0x06034A44 (= 0x060FB064, P1's object, also swapped to P2's during P2's camera pass) and draws only
        # that height zone's cells: on seat 1's console P1's zone, on either console P2's when the lookup fell in the
        # swap (black floor and walls). In a session it reads this console's player, set outside the swap.
        s = self.src()
        self.assertIn((0x06034A44, 0x060FB064, "(unsigned long)&zone_obj"), table("sess32"))
        leave = re.search(r"static void cam_leave\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("unsigned long p2 = P2_OBJ;", leave)
        self.assertIn("zone_obj = br_view_seat(G.seat) && p2 >= 0x06000000 && p2 < 0x06100000 && p2 != P1_OBJ ? "
                      "p2 : P1_OBJ;", leave)
        live = re.search(r"static void view_live\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("zone_obj = P1_OBJ;", live)
        cam = re.search(r"void hook_cam\(unsigned long obj\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertLess(cam.rindex("cam_swap();"), cam.index("cam_leave();"))      # set after the swaps are undone

    def test_the_simulation_keeps_the_agreed_camera(self):
        s = self.src()
        self.assertIn("    cam_load(cam_img[0]);                     /* the agreed camera for the simulation */", s)
        self.assertIn("view_matrix(cam_img[br_view_seat(G.seat)]);", s)

    def movie(self):
        return re.search(r"void hook_movie\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)

    def test_a_movie_takes_the_sessions_pads(self):
        s = self.src()
        # the movie's frame 0x06078120 writes r8-r10 and saves none (0x06078156, 0x0607816C, 0x06078174): it is called
        # through cam_call, which keeps them for hook_movie (a direct call lost S and G's registers: a disarm)
        self.assertNotIn("CALL(MOV_FRAME)", self.movie())
        self.assertEqual(self.movie().count("cam_call(MOV_FRAME, 0);"), 2)
        self.assertIn("if (S.armed)\n        feed_tables();", s)
        self.assertIn("{0x06048EB8, 0x06078004, (unsigned long)&movie_vec}", s)     # scene 0x10's frame
        self.assertIn("unsigned long movie_vec = (unsigned long)hook_movie;", s)

    def test_a_movie_runs_at_most_once_a_field_and_never_waits(self):
        m = self.movie()
        self.assertIn("if (G.mfield != G.mrun) {", m)
        at = m.index("if (G.mfield != G.mrun) {")
        run = m[at:m.index("cam_call(MOV_FRAME, 0);", at)]
        self.assertIn("ls_poll();", run)
        self.assertIn("ls_offer();", run)
        self.assertIn("if (ls_ask(G.mfield))", run)
        self.assertNotIn("ls_next", run)
        self.assertNotIn("ls_wait", run)
        parse = re.search(r"long hook_parse\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("G.mfield++;", parse)

    def test_either_seat_skips_a_movie(self):
        t = re.search(r"static void movie_take\(void\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("take();", t)
        self.assertIn("G.held[0] = G.edge[0] = br_movie_word(G.edge[0], G.edge[1]);", t)
        self.assertIn("G.held[1] = G.edge[1] = 0;", t)
        m = self.movie()
        after = m[m.index("cam_call(MOV_FRAME, 0);", m.index("if (G.mfield != G.mrun) {")):]
        self.assertIn("G.held[0] = G.edge[0] = 0;", after)            # one call sees the press, not every spin

    def test_every_console_leaves_a_movie_at_one_run(self):
        s = self.src()
        self.assertIn("#define LS_SENDS_SYNC", s)
        m = self.movie()
        after = m[m.index("cam_call(MOV_FRAME, 0);", m.index("if (G.mfield != G.mrun) {")):]
        self.assertIn("if (G8(0) != SCENE_MOV2)", after)
        self.assertIn("S.local = LS_PAD_SYNC;", after)
        self.assertIn("ls_next();", after)
        self.assertIn("} while (S.seats && !br_movie_over(w0, w1));", after)

    def test_a_movie_counts_its_frames_by_the_run(self):
        s = self.src()
        self.assertIn("{0x0607812A, 0x7001, 0x7000}", s)
        t = re.search(r"static void movie_take\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("G32(0x0C)++;", t)
        m = self.movie()
        self.assertIn("G32(0x0C)++;", m[m.index("S.local = LS_PAD_SYNC;"):])

    def test_p2_opens_doors_and_rides_lifts(self):
        s = self.src()
        self.assertIn("{0x0603B3A0, 0xD413, 0x6493},", s)       # mov r9,r4: the touching player's heading
        self.assertIn("{0x0603B3A2, 0x6442, 0x0009},", s)
        self.assertIn("{0x0603B434, 0x0603C192, (unsigned long)box_either},", s)
        self.assertIn("{0x0603B298, 0x0603A92C, (unsigned long)lift_a},", s)
        at = s.index("_box_either:")
        box = s[at:s.index("1: .long 0x0603C192", at)]
        self.assertEqual(box.count("jsr @r0"), 2)               # P1, then P2 from the same inputs
        self.assertIn("mov.l 3f,r2", box)
        self.assertIn(r"3: .long 0x060FB068", s)
        at = s.index("_lift_a:")
        lift = s[at:s.index("5: .long _warp_after", at)]
        self.assertLess(lift.index("2f,r0"), lift.index("4f,r0"))
        self.assertLess(lift.index("4f,r0"), lift.index("5f,r0"))
        self.assertIn("2: .long _lift_before", lift)              # r4 = the lift: the nearer player rides
        self.assertIn(r"jsr @r0\n  mov r1,r4", lift)
        lb = re.search(r"void lift_before\(unsigned long lift\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (d2 < d1) {", lb)
        self.assertIn("W32(p1 + 0x30 + 4 * i) = W32(p2 + 0x30 + 4 * i);", lb)
        self.assertIn("warp_before();", lb)

    def test_either_player_works_a_switch_and_a_console(self):
        # a shutter's switch (row 3, 0x0603BD80) and its hold (0x0603BB60) box-test P1 alone (0x0603C192 through their
        # sole literals 0x0603BDE0, 0x0603BBE8): box_either tries P2 too, as the doors' second kind does
        s = self.src()
        for lit in ("0x0603BDE0", "0x0603BBE8"):
            self.assertIn("{%s, 0x0603C192, (unsigned long)box_either}," % lit, s)
        # a console (state table 0x0603B1E0 by obj+1): state 1 opens on the touch test (either) and then P1's heading,
        # state and B edge (GBR+0x5E) only: it reads the toucher the touch test leaves in r9 (kept in r12 over the atan2)
        # and its control block's edge (+0x10); states 2, 3 and 10 walk P1 to it and give P1 its control back: in a
        # session the player nearer it when the walk starts (state 2) is walked (P2: cam_swap around the stock state)
        for w in ("{0x0603AD10, 0xD207, 0x6293},", "{0x0603AD12, 0x6222, 0x0009},", "{0x0603AD74, 0xD21F, 0x6293},", "{0x0603AD76, 0x6222, 0x6C93},", "{0x0603ADAC, 0xD411, 0x64C3},",
                  "{0x0603ADAE, 0x6442, 0x0009},"):
            self.assertIn(w, s[s.index("static const patch16 bo[] = {"):s.index("#define NBO")])
        for lit, stock in (("0x0603B1E4", "0x0603AD34"), ("0x0603B1E8", "0x0603AF34"), ("0x0603B1EC", "0x0603B17C"),
                           ("0x0603B208", "0x0603B070")):
            self.assertIn("{%s, %s, (unsigned long)con_entry}," % (lit, stock), s)
        c = re.search(r"void hook_con\(unsigned long obj\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("int two = near_on && p2 >> 20 == 0x060 && p2 != p1, swap, words;", c)
        self.assertIn("con_p2 = two && !G.down[1] && con_dist(obj, p2) < con_dist(obj, p1) ? obj : 0;", c)
        # its B test reads P1's edge GBR+0x5E (a toucher's control-block copy is cleared once its byte +14 is set):
        # P2 in reach plays it with the pad words exchanged
        self.assertIn("words = s == 1 && two && con_dist(obj, p2) < 64 * 64;", c)
        self.assertLess(c.index("con_words();"), c.index("cam_call(con_stock["))
        self.assertNotIn("0x0603ADB8", s)
        self.assertIn("swap = s != 1 && two && con_p2 == obj;", c)
        self.assertLess(c.index("cam_swap();"), c.index("cam_call(con_stock["))
        # both players' "at a console" byte (state 0 sets the toucher's: its B is the console's) clears when nobody
        # touches it and at state 10, or a P2 that touched one never gets its B back
        self.assertIn("if (two && ((s == 1 && *st == 0) || s == 10))", c)
        self.assertIn("*(volatile unsigned char *)(p1 + 14) = *(volatile unsigned char *)(p2 + 14) = 0;", c)
        self.assertIn("1: .long _hook_con", s)

    def test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner(self):
        s = self.src()
        self.assertIn("{0x0602FD94, 0xD407, 0xD007},", s)
        self.assertIn("{0x0602FD96, 0x6442, 0x402B},", s)
        self.assertIn("{0x0602FD98, 0x5E41, 0x0009},", s)
        self.assertIn("{0x0602FDB4, 0x060FB064, (unsigned long)hurt_hook},", s)
        # the Versus arena's hits go through the second hurt 0x0602FFFC (7 literals; vx2: P2's crystals at run 565 and
        # P1's at 829 dropped from 0x0602FF62 with PR 0x0603002A, its head's bsr): counted the same way
        self.assertIn("{0x0602FFFC, 0xD407, 0xD007},", s)
        self.assertIn("{0x0603001C, 0x060FB064, (unsigned long)hurt_hook2},", s)
        self.assertIn('HURT_THUNK("hurt_hook2", "0x06030002");', s)
        h = re.search(r"void vs_hurt\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (c[1] == 0x11 || c[1] == 0x12 || G8(0x49))", h)   # the stock's own early returns
        self.assertIn("G.vs_hit[c[2] & 0x80 ? 1 : 0] = 1;", h)               # the seat bit (0x06029B22)
        v = re.search(r"static void versus\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (G8(0) != SCENE_PLAY || G8(0x1F) != 2 || G8(0x15) != 4) {", v)
        self.assertIn("r = br_vs_step(&G.vs, G.vs_hit[0], G.vs_hit[1]);", v)
        self.assertIn("print_call(VS_COL, VS_ROW, vs_text[br_vs_winner(&G.vs)]);", v)
        # the match's end: both consoles to the game's own MODE SELECT at the step br_vs_step says so (once), in the
        # session: scene 0x12, the return scene of MAIL's EXIT (0x0607927E) and of every MODE SELECT row (0x0604896B),
        # PRGTTL's entry 5 0x06079CD0 (FFC1F = 0, scene 1, the menu's task); A+B+C+Start stays the only leave
        self.assertIn("else if (r == BR_VS_MENU)\n        scene_call(SCENE_MENU);", v)
        self.assertIn("#define SCENE_MENU 0x12", s)
        self.assertNotIn("ls_sysres", v)
        # the cursor the game stored at VS MODE's select (0x0607A14C) stays: a rematch starts on VS MODE
        self.assertNotIn("VS_MENU_CUR", s)
        t = re.search(r"static void take\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertLess(t.index("versus();"), t.index("team();"))
        self.assertIn('HURT_THUNK("hurt_hook", "0x0602FD9A");', s)

    def test_vs_mode_is_the_menus_next_row_in_a_session(self):
        """MODE SELECT (PRGTTL 0x06079F80) has the game's own hidden rows: index 3 SUB-GAME (scene 0x16) and index 4
        VS MODE (scene 0x18, its art at 0x002005D8/0x0021D3F0); its init caps the cursor (1-3) and clears both rows."""
        s = self.src()
        m = re.search(r"static void vs_menu\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("W32(VS_ART_N)", m)
        self.assertIn("W32(VS_ART_H)", m)
        self.assertIn("*(volatile unsigned char *)(VS_SCENES + idx) = 0x18;", m)
        # VS MODE's row from the init's cap (br_vs_row): MAIL's row when MAIL is closed, so the cursor never meets a
        # closed row (one Down is one row); no stepping over a row
        self.assertIn("idx = br_vs_row(*(volatile unsigned char *)d);", m)
        self.assertIn("if (idx < 0 || W32(VS_ART_N)", m)
        self.assertNotIn("vs_skip", s)
        self.assertNotIn("vs_prev", s)
        # the replaced row's cells cleared on both planes (the closed MAIL the title drew), then VS MODE drawn as the
        # task draws a row: the cursor's art on the cursor's row, else the other
        self.assertIn("row_clear(VS_ROWS_N + 16 * idx);", m)
        self.assertLess(m.index("row_clear("), m.index("row_draw("))
        self.assertIn("row_draw((*(volatile unsigned char *)(d + 1) == idx ? VS_ROWS_N : VS_ROWS_H) + 16 * idx);", m)
        rc = re.search(r"static void row_clear\(unsigned long e\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("dst[x] = dst[x + 0x200] = 0;", rc)
        self.assertIn("*(volatile unsigned char *)(d) = (unsigned char)idx;", m)
        self.assertIn("if (*(volatile unsigned char *)(d + 1) > idx)\n        *(volatile unsigned char *)(d + 1) = "
                      "(unsigned char)idx;", m)
        self.assertIn("{0x0607A96A, 0xA001, 0xA00D},", s)        # the arena, not a fresh save's training
        self.assertLess(m.index("row_draw("), m.index("*(volatile unsigned char *)(d) = (unsigned char)idx;"))
        t = re.search(r"static void take\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("vs_menu();", t)

    def test_each_console_follows_its_own_player_in_the_arena(self):
        cam = re.search(r"void hook_cam\(unsigned long obj\)\n\{(.*?)\n\}", self.src(), re.S).group(1)
        self.assertIn("if (G.vs_on)\n            cam_img[s][0] = CAM_FOLLOW;", cam)
        self.assertLess(cam.index("cam_img[s][0] = CAM_FOLLOW;"), cam.index("cam_load(cam_img[s]);"))

    def test_each_arena_camera_stays_inside_the_map(self):
        # the camera handler's mode 0 (table 0x06023B24, read by its two dispatchers 0x06023A7E/0x06023F80) runs the
        # stock play camera, then the box (br_vs.h) in the arena only, before the dispatcher copies the position to
        # the camera block and builds the view matrix (NOTES.md, Versus: the play camera leaves the arena map)
        s = self.src()
        self.assertIn((0x06023B24, 0x06024350, "(unsigned long)cam_box_a"), table("sess32"))
        a = re.search(r'_cam_box_a:\\n"(.*?)\);', s, re.S).group(1)
        self.assertIn("1: .long 0x06024350", a)
        self.assertIn("2: .long _vs_cam_box", a)
        self.assertLess(a.index("mov.l 1f,r0\\n  jsr @r0"), a.index("mov.l 2f,r0\\n  jsr @r0"))
        f = re.search(r"void vs_cam_box\(unsigned long obj\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (!G.vs_on)\n        return;", f)
        self.assertIn("br_vs_box(p, G16(0x32), G16(0x34), G16(0x36));", f)
        self.assertIn("W32(obj + 0x30 + 4 * i) = p[i];", f)

    def test_a_mission_end_keeps_the_hooks_low_ram(self):
        # every mission's end copies 8 KB of 0x06080000 over 0x002FE000-0x002FFFFF (0x0601E41C) until the next load
        # copies it back (0x0601E43C); the hook's session tables and cold code there run in between (rtc each field,
        # the leaves, the save): saved before the game's copy, put back after it, the game's bytes kept in the home
        # meanwhile (NOTES.md, Mission 1's end); always on (offline too), each head stock-checked
        lits = table("lits")
        for e in ((0x0601E41C, 0xD204D305, "0xD004402B"), (0x0601E420, 0xD7056026, "0x00090009"),
                  (0x0601E430, 0x06080000, "(unsigned long)stash_out_a"),
                  (0x0601E43C, 0xD304D205, "0xD004402B"), (0x0601E440, 0xD7056026, "0x00090009"),
                  (0x0601E450, 0x06080000, "(unsigned long)stash_back_a")):
            self.assertIn(e, lits)
        a = re.search(r'__asm__\(".text\\n.global _stash_out_a\\n(.*?)"\);', self.src(), re.S).group(1)
        out, back = a.split("_stash_back_a:")
        back, helpers = back.split("st_keep:\\n")
        mask = r"stc sr,r0\n  or #0xF0,r0\n  ldc r0,sr\n"
        game_out = r"mov.l 3f,r2\n  mov.l 4f,r3\n  mov.w 5f,r7\n  bsr st_copy\n"
        game_back = r"mov.l 4f,r2\n  mov.l 3f,r3\n  mov.w 5f,r7\n  bsr st_copy\n"
        for part in (out, back):
            self.assertIn("stc.l sr,@-r15", part)
            self.assertIn(mask, part)
            self.assertIn("ldc.l @r15+,sr", part)
            self.assertLess(part.index(mask), part.index("bsr st_keep"))
        # out: the hook's bytes -> _stash, the game's copy, then the swap (the hook's back, the game's in _stash)
        self.assertEqual(re.findall(r"bsr (st_\w+)", out), ["st_keep", "st_copy", "st_copy", "st_keep", "st_swap"])
        self.assertLess(out.index(r"bsr st_copy\n  nop\n"), out.index(game_out))
        # back: the swap (the game's back at 0x002FE000), the game's copy back, then the hook's bytes from _stash
        self.assertEqual(re.findall(r"bsr (st_\w+)", back), ["st_keep", "st_swap", "st_copy", "st_keep", "st_copy"])
        self.assertLess(back.index("st_swap"), back.index(game_back))
        self.assertIn(r"mov r3,r2\n  mov.l 1f,r3\n  bsr st_copy", back)
        for lit in (r"5: .word 0x0800", r"1: .long _keep", r"2: .long _stash", r"3: .long 0x06080000",
                    r"4: .long 0x002FE000", r"6: .long _cold_end"):
            self.assertIn(lit, helpers)
        self.assertIn(r"sub r2,r7\n  rts\n  shlr2 r7", helpers)
        self.assertIn(r"mov.l @r2,r0\n  mov.l @r3,r1\n  mov.l r1,@r2\n  mov.l r0,@r3", helpers)
        # hook.ld: the saved span is the whole of low RAM's session part, and _stash is that size in the hole past the
        # game's cartridge save buffer (0x060EE970, 0x740 B), under its render tables at 0x060F0000 (NOTES.md, The hole
        # past the save buffers); the game's own clear of it after hook_boot takes nothing: no init
        ld = ld_src()
        self.assertIn("_slow = .; *(.rodata.touch16) . = ALIGN(4); _keep = .; *(.rodata.sess16)", ld)
        self.assertIn("*(.boot) . = ALIGN(4); *(.rodata.bo) *(.rodata.lits) }", ld)
        self.assertIn(".hole 0x060EF0B0 (NOLOAD) : { _stash = .; . += _cold_end - _keep; _stash_end = .; *(.hole) _hole_end = .; }", ld)
        self.assertIn("ASSERT(_hole_end <= 0x060F0000,", ld)

    def test_p2_has_its_own_area_window(self):
        # the map's objects live while either player's window holds them; the stock P2 pass read P1's reference and
        # last position and never set up its cursors (NOTES.md, P2 alone and the map's objects)
        s = self.src()
        self.assertIn((0x060185F4, 0x06018620, "(unsigned long)win_first"), table("lits"))
        ref = re.search(r"static unsigned long win2_ref\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("return near_on ? near_cell[1] : 0;", ref)
        self.assertIn("return p2;", ref)
        w = re.search(r"void win_p2\(long reset\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("W32(0x060FB0C4) = ref;", w)
        self.assertIn("W32(0x06018658 + 4 * i) = win2_last[i];", w)
        self.assertIn("win_call(0x060184C6,", w)
        self.assertIn("win_call(0x06018664, 0, 0);", w)
        self.assertIn("*(volatile unsigned char *)(0x060FD8FB + 4 * i) = 0xFF;", w)
        self.assertIn("W32(0x060FB0C4) = keep;", w)
        self.assertIn(r".long 0x060FD8FB\n2: .long 0x060FFF74", s)

    def test_p1_starts_on_the_arena_floor(self):
        # retail's round 04 spawn (0x06028060: x, y, z, heading) has P1's y at 0x7000, under the floor (P2 rests near
        # 0x6FE0): P1 never moves and its camera sits under the floor (no floor drawn). Bo's Versus fix: y 0x6F00.
        self.assertIn((0x06028062, 0x7000, "0x6F00"), table("bo"))

    def test_versus_has_no_team_rules_and_no_game_over(self):
        s = self.src()
        t = re.search(r"static void team\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (G.vs_on)", t)
        d = re.search(r"void hook_death\(long scene\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("if (G.vs_on && scene == SCENE_OVER)", d)

    def test_fire_explosions_and_enemies_hurt_the_player_they_touch(self):
        # 14 handlers hurt *0x060FB064 after the touch test 0x060199E8 found either player (GBR+0x18 in a session):
        # P2's touch hurt P1, and P2 took no fire, explosion or enemy hit (rig on6/on7: P1 down 8 times at LIMIT 100 %,
        # P2 never, side by side). Each site's gate reads the toucher (r9) and its hurt runs through hurt_touch.
        s = self.src()
        lits = {a: (st, w) for a, st, w in table("lits")}
        t16 = {a: (st, w) for a, st, w in table("touch16")}
        self.assertEqual(len(t16), 3 * len(TOUCH_SITES))
        for r4, mov, lit, jsr in TOUCH_SITES:
            self.assertEqual(lits.get(lit), (0x060FB064, "(unsigned long)hurt_touch"), hex(lit))
            self.assertEqual(t16.get(r4), (mov, "0x%04X" % (mov & 0xF0FF | 0x0E00)), hex(r4))    # mov.l ...,r14
            self.assertEqual(t16.get(r4 + 2), (0x6442, "0x6493"), hex(r4))                       # mov r9,r4
            self.assertEqual(t16.get(jsr), (0x400B, "0x4E0B"), hex(jsr))                          # jsr @r14
        th = re.search(r'__asm__\("\.section \.text\.hurt_touch,\\"ax\\"\\n\.global _hurt_touch\\n_hurt_touch:\\n"(.*?)\);',
                       s, re.S).group(1)
        self.assertIn(r'"  jsr @r0\n  mov.l r4,@r14\n', th)       # P1's word on the toucher for the stock hurt
        self.assertIn(r'"  rts\n  mov.l r2,@r14\n', th)           # ... and back after it
        self.assertIn(r'.long 0x060FB064', th)
        self.assertIn("apply16(touch16, NTOUCH, 1)", s)
        ld = ld_src()
        self.assertIn("*(.text.team) *(.text.hurt_touch)", ld)
        self.assertIn("_slow = .; *(.rodata.touch16) . = ALIGN(4); _keep = .;", ld)    # read at boot, before _keep

    def test_the_hosts_save_starts_both_consoles(self):
        s = self.src()
        self.assertIn("{0x060616B4, 0x06000354, (unsigned long)&hook_bup_tbl},", s)
        self.assertIn("{0x06061494, 0x06000358, (unsigned long)&hook_bup_init_ptr},", s)
        self.assertIn('#include "lssave.h"', s)
        self.assertIn("#define LS_SAVE_AT   0x060F8800", s)
        self.assertIn("#define LS_SAVE_MAX  0x740", s)
        self.assertNotIn("LS_SAVE_ON() (", s)                   # lssave.h's: to the reset
        boot = s[s.index("void hook_boot(void)"):]
        self.assertLess(boot.index("SAVE_STAGE"), boot.index("BOOT_COPY(cold);"))   # staged before the game's clear
        ini = re.search(r"static void hook_bup_init\(long lib, long work, long cfg\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertLess(ini.index("ls_save_copy((volatile unsigned char *)LS_SAVE_AT"), ini.index("BIOS_BUP_INIT("))
        self.assertIn("hook_bup_tbl = LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;", ini)

    def test_every_scene_leaves_on_abc_start(self):
        s = self.src()
        p = re.search(r"long hook_parse\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("leave_watch((G.local & BR_LEAVE) == BR_LEAVE);", p)
        self.assertIn("void leave_watch(int held)\n{\n    ls_leave_watch(held);\n}", self.src())
        self.assertLess(p.index("    leave_watch("), p.index("if (S.armed)" + chr(10) + "        feed_tables();"))   # in every scene, armed or not
        self.assertNotIn("if (S.armed)" + chr(10) + "        leave_watch", p)
        self.assertIn("{0x06006C5C, PARSE, (unsigned long)hook_parse},", s)       # the pad step's (and the movie's)

    def test_every_game_exit_is_a_leave_in_a_session(self):
        s = self.src()
        for lit in ("0x060045BC", "0x06005E28", "0x06006054", "0x06060A7C", "0x06060B8C"):
            self.assertIn("{%s, 0x0600026C, (unsigned long)&exit_vec}" % lit, s)
        ex = re.search(r"static void hook_exit\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertEqual(ex.strip(), "ls_sysres();")
        self.assertIn("unsigned long exit_vec = (unsigned long)hook_exit;", s)

    def test_a_leave_puts_aethers_stub_back_for_the_guard(self):
        # the game's loader reads through 0x06002000-0x06003FFF from the boot's first load on and overwrote Aether's
        # stub home 0x06002800-0x06002D47 (rig igrA: 0x06065E4C, boot field 842, runs 1-854), so the guard's seal
        # check failed and every leave reset the console (NOTES.md, In-game reset): hook_boot keeps a copy (after
        # the bss is zeroed, before the game), ls_sysres puts it back right before its jump to the guard
        s = self.src()
        self.assertIn("#define LS_GUARD_PREP() igr_put()", s)
        self.assertLess(s.index("#define LS_GUARD_PREP()"), s.index('#include "lsnet.h"'))
        b = re.search(r"void hook_boot\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("br_igr_keep((const volatile unsigned int *)BR_IGR_STUB, igr_parts);", b)
        self.assertLess(b.index("*to++ = 0;"), b.index("br_igr_keep("))
        self.assertLess(b.index("br_igr_keep("), b.index("CALL(GAME_ENTRY)();"))
        p = re.search(r"void igr_put\(void\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("br_igr_put((volatile unsigned int *)BR_IGR_STUB, igr_parts);", p)
        parts = re.search(r"igr_parts\[BR_IGR_PARTS\][^=]*= \{(.*?)\};", s, re.S).group(1)
        self.assertEqual(re.findall(r"\{(igr_\w)\, ", parts), ["igr_t", "igr_m", "igr_h"])
        ls = LSNET_SRC or (HERE.parent / "common" / "lsnet.h").read_text().replace("\r\n", "\n")
        g = ls[ls.index("if (LS_R32(g - (LS_IGR_GUARD - LS_IGR_EXECDMP)) == g) {"):]
        g = g[:g.index("LS_JMP(g);")]
        self.assertIn("#ifdef LS_GUARD_PREP\n        LS_GUARD_PREP();", g)
        ld = ld_src()
        self.assertIn(".igrm 0x060D3600 (NOLOAD) : { *(.igrm) _igrm_end = .; }", ld)
        self.assertIn('ASSERT(_igrm_end <= 0x060D3800, ', ld)
        self.assertIn("*(.text.igr_put) *(.igrp) . = ALIGN(4); *(.igrt)", ld)

    def test_the_lite_path_sets_the_320_clock_first(self):
        s = self.src()
        self.assertIn("#define LS_LITE_PREP() ((void (*)(long))(*(volatile unsigned long *)0x06000320))(0)", s)
        ls = (HERE.parent / "common" / "lsnet.h").read_text()
        lite = ls[ls.index("if (LS_R32(g) == LS_LITE_MARK) {"):]
        self.assertLess(lite.index("LS_LITE_PREP();"), lite.index("LS_JSR(g + 8);"))

    def test_the_frame_waits_tail_runs_before_the_step(self):
        # a step past VBlank-Out before the tail: GBR+0x23 stays set, VBlank-Out never clears VDP1's TVMR.VBE and the
        # next V-blank erases the shown frame buffer (the screen's top goes black)
        s = self.src()
        w = re.search(r"void hook_wait\(unsigned long ret\)\n\{(.*?)\n\}", s, re.S).group(1)
        tail = ('"mov #0,r0\\n  mov.w r0,@(146,gbr)\\n  mov.b @(2,gbr),r0\\n  mov.b r0,@(3,gbr)\\n"\n'
                '                     "  mov #0,r0\\n  mov.b r0,@(35,gbr)\\n  mov.b r0,@(74,gbr)"')
        self.assertIn(tail, w)
        self.assertLess(w.index("while ((signed char)G8(3) >= 0)"), w.index(tail))
        self.assertLess(w.index(tail), w.index("arm();"))
        self.assertLess(w.index(tail), w.index("step();"))
        # ... and a step that waits keeps VBlank-In's field count under its forced flip's 40
        self.assertIn("#define LS_WAIT_SPIN() (G8(0x22) = 0)", s)
        self.assertLess(s.index("#define LS_WAIT_SPIN()"), s.index('#include "lsnet.h"'))
        ls = LSNET_SRC or (HERE.parent / "common" / "lsnet.h").read_text().replace("\r\n", "\n")
        wait = re.search(r"LS_FN void ls_wait\(void\)\n\{(.*?)\n\}", ls, re.S).group(1)
        self.assertIn("for (;;) {\n#ifdef LS_WAIT_SPIN\n        LS_WAIT_SPIN();\n#endif\n", wait)

    def test_the_boot_intro_plays_in_step_from_its_first_frame(self):
        # the session arms at the intro's first frame, not at the title: its runs exist then, so either player's Start
        # skips it on every console and the helper's no-show (90 s) counts to the movie, not past its ~85 s. The logos
        # still go to scene 0x0F; the movie's frame is the hook's from boot (offline it only calls the stock one)
        s = self.src()
        self.assertNotIn("boot16", s)
        self.assertIn((0x06048EB8, 0x06078004), [(a, b) for a, b, _ in table("lits")])
        self.assertNotIn(0x06048EB8, [a for a, _, _ in table("sess32")])
        m = self.movie()
        self.assertTrue(m.lstrip().startswith("unsigned int w0, w1;"))
        head = m[:m.index("if (OVL_MOV")]
        self.assertRegex(head, r"if \(S\.seats && !S\.armed\)[^\n]*\n        arm\(\);\n    if \(!S\.armed\) \{\n"
                               r"        cam_call\(MOV_FRAME, 0\);\n        return;")

    def test_the_seat_probe_runs_in_the_intro(self):
        # armed there, the session's first runs (each console's nonce, no pads) are the movie's
        m = self.movie()
        self.assertNotIn("G.seat < 0", m)
        self.assertIn("S.local = G.probe ? br_up(G.nonce, 0) : br_up(br_wire(G.local), G.stick);", m)

    def test_round_13s_debris_bursts_alike_on_every_console(self):
        # PRG43's debris emitters (0x0607C302, 0x0607C350, 0x0607C3A0) emit r7 + 8 pieces a frame with r7 left over
        # from the previous object's handler (a crystal's draw: each console's own view and draw-job timing): the
        # Missions 1-4 seat pair split at run 8,578 (seat 0 emitted all 34, seat 1 12). In a session each emits its
        # whole script in its first frame on every console (mov #127,r7; the scripts hold 34 and 36 pieces)
        s = self.src()
        for a in ("0x0607C310", "0x0607C35E", "0x0607C3AE"):
            self.assertIn("{%s, 0x7708, 0xE77F}," % a, s)
        w = re.search(r"void hook_wait\(unsigned long ret\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("hold_debris();", w)
        self.assertIn("W32(0x0607C340) == 0x0607C47C", s)

    def test_the_attract_is_held_in_a_session(self):
        s = self.src()
        self.assertIn("{0x06079AB2, 0x8B02, 0xA002}", s)
        w = re.search(r"void hook_wait\(unsigned long ret\)\n\{(.*?)\n\}", s, re.S).group(1)
        self.assertIn("hold_attract();", w)


class Save(unittest.TestCase):
    """The online disc's own save (notes/design.md, Online saves): 0.BIN's one BUP name, the switchboard's --save."""

    def test_the_online_save_has_its_own_name(self):
        self.assertEqual(mkbr.RETAIL_SAVE, b"B_RANGERS__")
        self.assertNotEqual(mkbr.SAVE_NAME, mkbr.RETAIL_SAVE)
        self.assertTrue(0 < len(mkbr.SAVE_NAME) <= len(mkbr.RETAIL_SAVE))
        self.assertEqual(mkbr.SAVE_NAME_AT, 0x060560EC)     # the one name: 4 literals, all in 0.BIN's save routines

    def test_the_switchboard_stages_the_online_save(self):
        mk = MKONLINE_SRC if MKONLINE_SRC is not None else \
            (HERE.parent.parent / "tools" / "mkonline.py").read_text().replace("\r\n", "\n")
        entry = re.search(r'"SBBR": Game\(.*?\n    \S', mk, re.S).group(0)
        save = re.search(r'"--save", "(\w+):([0-9A-F]+):([0-9A-F]+)"', entry)
        self.assertEqual(save.group(1).encode(), mkbr.SAVE_NAME)
        s = hook_src()
        self.assertEqual(int(save.group(2), 16), int(re.search(r"#define SAVE_FROM\s+(0x\w+)", s).group(1), 16))
        self.assertEqual(int(save.group(3), 16), int(re.search(r"#define LS_SAVE_MAX\s+(0x\w+)", s).group(1), 16))


@unittest.skipUnless(CUE, "BR_CUE not set")
class Retail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blob = game_file(CUE)

    def word(self, a, n=2):
        return int.from_bytes(self.blob[a - mkbr.GAME_BASE:a - mkbr.GAME_BASE + n], "big")

    def test_game_file_is_retail(self):
        self.assertEqual(hashlib.md5(self.blob).hexdigest(), mkbr.GAME_MD5)

    def online(self):
        """0.BIN as a hook build has it: retail but for its save name and what an emptied slot holds."""
        o, blob = mkbr.SAVE_NAME_AT - mkbr.GAME_BASE, bytearray(self.blob)
        blob[o:o + len(mkbr.RETAIL_SAVE)] = mkbr.SAVE_NAME.ljust(len(mkbr.RETAIL_SAVE), b"\0")
        for at, stock, new in mkbr.FRESH_SLOT:
            self.assertEqual((blob[at:at + len(stock)], len(new)), (stock, len(stock)))
            blob[at:at + len(new)] = new
        return bytes(blob)

    def test_the_retail_save_name_is_there_once(self):
        o = mkbr.SAVE_NAME_AT - mkbr.GAME_BASE
        self.assertEqual(self.blob[o:o + 12], mkbr.RETAIL_SAVE + b"\0")
        self.assertEqual(self.blob.count(mkbr.RETAIL_SAVE), 1)
        self.assertEqual(self.blob.count(struct.pack(">I", mkbr.SAVE_NAME_AT)), 4)

    def test_a_hook_build_names_only_the_online_save(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([sys.executable, str(HERE / "mkbr.py"), CUE, d, "--plain", "--name", "T"], check=True,
                           stdout=subprocess.DEVNULL)
            got = game_file(Path(d) / "T.cue")[:len(self.blob)]
        self.assertEqual(got.count(mkbr.RETAIL_SAVE), 0)
        o = mkbr.SAVE_NAME_AT - mkbr.GAME_BASE
        self.assertEqual(got[o:o + 12], mkbr.SAVE_NAME.ljust(12, b"\0"))
        self.assertEqual({i for i, b in enumerate(self.online()) if got[i] != b}, set())

    def test_every_stock_word_matches_retail(self):
        bo_new = {a: int(w, 16) for a, _, w in table("bo")}
        for name, n in (("bo", 2), ("sess16", 2), ("lits", 4), ("sess32", 4), ("touch16", 2)):
            for a, stock, _ in table(name):
                want = self.word(a, n) if a not in bo_new or name == "bo" else bo_new[a]   # on top of Bo's word
                self.assertEqual(want, stock, "%s %08X" % (name, a))

    def overlay(self, name):
        cue = Path(CUE)
        t1 = Track(cue.parent / parse_cue(cue)[0])
        pvd = t1.user(16)
        root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
        _, _, lba, size, _, _, _ = find(t1, root[0], root[1], name)
        from prs import prs
        return prs(t1.extent(lba, size))[0]

    def test_the_near_clamp_depths(self):
        """Each transform's clamp depth and its model draw's clip depth: halfwords of 0.BIN that nothing writes, the
        clip depth at least the clamp depth, both small (the divider's quotient focal << 32 / z stays below 2**31)."""
        new = dict((a, n) for a, _, n in mkbr.NEAR)
        patched = {a for name in ("bo", "sess16") for a, _, _ in table(name)} | {
            a + k for name in ("lits", "sess32") for a, _, _ in table(name) for k in (0, 2)}
        def lit(site):
            ea = site + 4 + (new[site] & 0xFF) * 2
            self.assertNotIn(ea, patched, hex(site))
            return self.word(ea)
        for m32, fog in ((0x06013CBA, 0x06013F34), (0x06014790, 0x0601489C)):
            c, f = lit(m32), lit(fog)
            self.assertTrue(0x0400 <= c <= 0x7FF0 and c & 0xF == 0, hex(c))
            self.assertTrue(c <= f <= 0x7FF0, (hex(c), hex(f)))

    def test_every_overlay_stock_word_matches_retail(self):
        """The words a session writes into an overlay each time it loads (MOV.BIN, PRGTTL.BIN at 0x06078000), and
        the entry words that name each overlay."""
        for name, tab, entry in (("MOV.BIN", "mov16", (0x06078008, 0x06078120)),
                                 ("PRGTTL.BIN", "ttl16", (0x06078040, 0x060780FC))):
            ov = self.overlay(name)
            self.assertEqual(struct.unpack(">II", ov[:8]), entry, name)
            for a, stock, _ in table(tab):
                self.assertEqual(int.from_bytes(ov[a - 0x06078000:a - 0x06078000 + 2], "big"), stock, "%s %08X" % (name, a))

    def test_each_step_site_returns_from_the_frame_wait(self):
        sites = re.search(r"sites_main\[\] = \{(.*?)\};", hook_src(), re.S).group(1)
        loads = [0x0601CBDE, 0x060085D8, 0x060085DE, 0x06008650, 0x06008656]
        for r in [int(x, 16) for x in re.findall(r"0x[0-9A-F]{8}", sites)] + loads:
            self.assertEqual(self.word(r - 4), 0x400B, hex(r))      # jsr @r0
            mov = self.word(r - 6)
            self.assertEqual(mov & 0xFF00, 0xD000, hex(r))           # mov.l @(disp,pc),r0
            lit = ((r - 6) & ~3) + 4 + (mov & 0xFF) * 4
            self.assertEqual(self.word(lit, 4), 0x060068A4, hex(r))

    def test_every_frame_wait_call_in_0bin_is_classified(self):
        lits = {mkbr.GAME_BASE + i for i in range(0, len(self.blob) - 3, 4)
                if self.word(mkbr.GAME_BASE + i, 4) == 0x060068A4}
        calls = set()
        for i in range(0, len(self.blob) - 3, 2):
            a = mkbr.GAME_BASE + i
            w = self.word(a)
            if w & 0xFF00 == 0xD000 and ((a & ~3) + 4 + (w & 0xFF) * 4) in lits and self.word(a + 2) == 0x400B:
                calls.add(a + 6)
        s = hook_src()
        named = {int(x, 16) for x in re.findall(r"0x0[0-9A-F]{7}", s)}
        self.assertEqual(len(lits), 7)
        self.assertEqual(len(calls), 9)
        self.assertEqual(calls - named, set())

    def test_the_stream_position_has_one_reader(self):
        """0x0604BEA6 (the CD stream 0x0605BEB0's play position) has one literal in 0.BIN, 0x06023F50, loaded once,
        by the stream camera 0x06023F08 (0x06023F14), whose handler 0x060239B8 is its only caller."""
        at = [mkbr.GAME_BASE + i for i in range(0, len(self.blob) - 3, 4) if self.word(mkbr.GAME_BASE + i, 4) == 0x0604BEA6]
        self.assertEqual(at, [0x06023F50])
        loads = [mkbr.GAME_BASE + i for i in range(0, len(self.blob) - 1, 2)
                 if self.word(mkbr.GAME_BASE + i) & 0xF000 == 0xD000
                 and ((mkbr.GAME_BASE + i) & ~3) + 4 + (self.word(mkbr.GAME_BASE + i) & 0xFF) * 4 == 0x06023F50]
        self.assertEqual(loads, [0x06023F14])
        self.assertEqual(self.word(0x060239BA), 0xB2A5)                   # bsr 0x06023F08

    def test_every_touch_hurt_site_is_patched(self):
        """Every hurt (0x0602FD94, 0x0602FFFC) of *0x060FB064 within 48 bytes after a touch test (0x060199E8) call:
        the 14 of TOUCH_SITES, each literal 0x060FB064 its gate's alone; hurt_touch in the tail (the game's own load)."""
        lit = lambda a: self.word((a & ~3) + 4 + (self.word(a) & 0xFF) * 4, 4)
        found = set()
        for i in range(0, len(self.blob) - 3, 2):
            a = mkbr.GAME_BASE + i
            if self.word(a) != 0x400B or self.word(a - 2) & 0xFF00 != 0xD000 or lit(a - 2) != 0x060199E8:
                continue
            for k in range(a + 4, a + 52, 2):
                if self.word(k) & 0xFF00 == 0xD400 and lit(k) == 0x060FB064 and self.word(k + 2) == 0x6442:
                    for j in range(k + 4, k + 20, 2):
                        if self.word(j) & 0xFF00 == 0xD000 and lit(j) in (0x0602FD94, 0x0602FFFC) and                                 self.word(j + 2) == 0x400B:
                            found.add((k, self.word(k), (k & ~3) + 4 + (self.word(k) & 0xFF) * 4, j + 2))
                            break
                    break
        self.assertEqual(sorted(found), sorted(TOUCH_SITES))
        loads = {}
        for i in range(0, len(self.blob) - 1, 2):
            w = self.word(mkbr.GAME_BASE + i)
            if w & 0xF000 == 0xD000:
                t = ((mkbr.GAME_BASE + i) & ~3) + 4 + (w & 0xFF) * 4
                loads[t] = loads.get(t, 0) + 1
        for _, _, l, _ in TOUCH_SITES:
            self.assertEqual(loads[l], 1, hex(l))
        sym = mkbr.symbols(HERE / "build" / "hook.sym")
        self.assertTrue(sym["_tail"] <= sym["_hurt_touch"] < sym["_tail_end"])
        self.assertTrue(sym["_slow"] <= sym["_touch16"] < sym["_keep"])    # copied at boot, never stashed

    def test_no_pc_relative_load_in_a_delay_slot(self):
        """A PC-relative load in a branch's delay slot read the wrong word on Beetle (the line-of-sight thunk's
        address error): none in the built hook."""
        lines = (HERE / "build" / "hook.lst").read_text().splitlines()
        bad = [a + " / " + b for a, b in zip(lines, lines[1:])
               if re.search(r"	(jmp|jsr|rts|bra|bsr|braf|bsrf|bt/s|bf/s)", a) and re.search(r"	(mov\.[lw]	[0-9a-f]+ <|mova)", b)]
        self.assertEqual(bad, [])

    def test_the_hook_fits_its_home(self):
        sym = mkbr.symbols(HERE / "build" / "hook.sym")
        self.assertEqual(sym["_text2"], mkbr.HOME)
        self.assertGreaterEqual(mkbr.HOME, POOL_END)                # the capped pool never reaches it
        # Aether's stub copy's home part above the pool's cap (.hbss), not in the home's bss
        self.assertIn('unsigned int igr_h[BR_IGR_LONGS - IGR_T - IGR_M] __attribute__((section(".hbss")));', hook_src())
        self.assertEqual(sym["igr_h" if "igr_h" in sym else "_igr_h"], POOL_END)
        self.assertLessEqual(sym["_bss_end"], sym["_bss_max"])
        self.assertLessEqual(sym["_bss_max"] + 0x200, CLEAN[1])          # 512 B of margin to the object pool
        hs = HERE / "build-harness" / "hook.sym"
        if hs.exists():                                                   # the rig's mailbox: HARNESS builds only
            self.assertEqual(mkbr.symbols(hs)["_bss_max"], 0x060D3600)
            self.assertEqual(mkbr.symbols(hs)["_hbss_start"], POOL_END)
        self.assertTrue(sym["_text2"] <= sym["_ls_stuck"] < sym["_text2_end"])      # the freeze report is in it
        # the headroom floor: 768 B in the release build (was 4 KB, then 1 KB for the mission end's _stash, 2,604 B,
        # 2026-12-17; then 408 B of Aether's stub copy, 2026-12-18: NOTES.md, In-game reset); the HARNESS build fits
        # (its bss assert above)
        # 400 B for this release (the user, 2026-12-18: the analog pads; the pool cap and lsnet's queue unchanged)
        self.assertGreaterEqual(sym["_bss_max"] - sym["_bss_end"], 400)
        self.assertLessEqual(sym["_hook_end"], mkbr.MAILBOX)
        # the mission end's _stash: outside the home, as large as low RAM's saved span (_keep to _cold_end)
        self.assertEqual(sym["_keep"] - sym["_slow"], 8 * len(TOUCH_SITES) * 3)    # only touch16 ahead of _keep
        self.assertEqual(sym["_stash"], 0x060EE970 + 0x740)
        self.assertEqual(sym["_stash_end"] - sym["_stash"], sym["_cold_end"] - sym["_keep"])
        self.assertEqual(sym["_cam_img"], sym["_stash_end"])           # the two camera copies: session state, no init either
        self.assertLessEqual(sym["_hole_end"], 0x060F0000)
        for s in ("_stash_out_a", "_stash_back_a"):
            self.assertTrue(sym["_text2"] <= sym[s] < sym["_text2_end"], s)
        for s in ("_bo", "_lits"):            # read at boot only: in BRIP.BIN's tail with hook_boot
            self.assertTrue(sym["_hook_start"] <= sym[s] < sym["_hook_end"], s)
        # the tables and the cold code in low RAM's top 3.5 KB (NOTES.md, The home): never in the movies' buffer
        # 0x00200000-0x002A65FF (measured over the intro movie), which overwrote the cold code at 0x0029DC20
        self.assertEqual((sym["_slow"], sym["_cold"]), (0x002FF200, sym["_slow_end"]))
        self.assertLessEqual(sym["_cold_end"], 0x00300000)
        for lo in (sym["_slow"], sym["_cold"]):
            self.assertGreaterEqual(lo, 0x002A6600)
        self.assertEqual(sym["_body_lma"], sym["_hook_end"])
        # the tail code in place at 0.BIN's end, loaded there by the game's own load (no copy): 0x0606CCA0-0x0606D3FF
        # unchanged after the boot in 33 dumps of 8 runs (title, rounds 00-0C, 0F, 11, the arena, after movies)
        self.assertEqual(sym["_tail_lma"], sym["_body_lma"])            # the body's first bytes: past 0.BIN in its file
        self.assertEqual(sym["_tail"], 0x06004000 + mkbr.GAME_SIZE)      # ... so loaded at 0x0606CCA0
        self.assertLessEqual(sym["_tail_end"], 0x0606D400)

    def test_plain_build_is_retail_plus_the_hook(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([sys.executable, str(HERE / "mkbr.py"), CUE, d, "--plain", "--name", "T"], check=True,
                           stdout=subprocess.DEVNULL)
            got = game_file(Path(d) / "T.cue")
            t1 = Track(Path(d) / "T (Track 01).bin")
            ip = b"".join(t1.user(n) for n in range(4))
        sym = mkbr.symbols(HERE / "build" / "hook.sym")
        body = (HERE / "build" / "hook.bin").read_bytes()[sym["_hook_end"] - mkbr.BOOT_BASE:]
        self.assertEqual(got, self.online() + body)
        self.assertEqual(struct.unpack(">I", ip[mkbr.IP_JSR_LIT:mkbr.IP_JSR_LIT + 4])[0],
                         mkbr.symbols(HERE / "build" / "hook.sym")["_hook_boot"])

    def test_online_build_boots_loader_and_keeps_the_game(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(HERE / "mkbr.py"), CUE, d, "--name", "T"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            t1 = Track(Path(d) / "T (Track 01).bin")
            ip = b"".join(t1.user(n) for n in range(4))
            pvd = t1.user(16)
            root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
            gd = find(t1, *root, mkbr.GAME_DIR)
            self.assertEqual(t1.extent(*find(t1, gd[2], gd[3], mkbr.GAME_FILE)[2:4])[:len(self.blob)], self.online())
            cdda = find(t1, *root, mkbr.CDDA_NAME)
            self.assertEqual(cdda[2], len(t1.data) // 2352 + 150)  # still the CD-DA track's start
            brip = find(t1, *root, mkbr.IP_NAME)
            brip = t1.extent(*brip[2:4])
        for a, stock, word in mkbr.COOP + mkbr.SMOOTH + mkbr.NO_TILT + mkbr.NEAR:   # hook_boot's table, in BRIP.BIN's tail
            self.assertTrue(struct.pack(">IHH", a, stock, word) in brip, hex(a))
        self.assertEqual(struct.unpack(">I", ip[mkbr.IP_FIRST_READ:mkbr.IP_FIRST_READ + 4])[0], mkbr.LOADER_ADDR)
        self.assertEqual(struct.unpack(">I", ip[mkbr.IP_JSR_LIT:mkbr.IP_JSR_LIT + 4])[0], mkbr.LOADER_ADDR)

    def test_probe_build_patches_only_bos_words(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([sys.executable, str(HERE / "mkbr.py"), CUE, d, "--probe", "--smooth"], check=True,
                           stdout=subprocess.DEVNULL)
            got = game_file(Path(d) / "BRPROBE.cue")
        diff = {i & ~1 for i in range(len(self.blob)) if self.blob[i] != got[i]}
        self.assertEqual(diff, {a - mkbr.GAME_BASE for a, _, _ in mkbr.COOP + mkbr.SMOOTH + mkbr.NO_TILT})


if __name__ == "__main__":
    unittest.main()
