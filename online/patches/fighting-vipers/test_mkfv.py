#!/usr/bin/env python3
"""hook.c, fvsave.h and mkfv.py against each other and against the disc, on the host.

  /usr/bin/python3 -m unittest -v test_mkfv      (from patches/fighting-vipers; needs a host cc)
  FV_CUE="Fighting Vipers (USA) (6S).cue" /usr/bin/python3 -m unittest -v test_mkfv
FV_CUE adds the disc tests (mkfv.py --plain, and the online-disc layout);
the hook layout tests need ./build.sh. Neither writes to FV_CUE's folder."""

import json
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
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(HERE.parent / "common" / "tests"))
import apart_cases  # noqa: E402
import fightcode_cases as cases  # noqa: E402
import mkfv  # noqa: E402
import mkdisc  # noqa: E402
from mkonline import GAMES, MATCH_IDS  # noqa: E402

CUE = os.environ.get("FV_CUE")
SRC = (HERE / "hook.c").read_text()
SAVE_H = (HERE / "fvsave.h").read_text()


def define(name, src=SRC):
    return int(re.search(r"#define %s\s+\(?(?:\([^)]*\))?\(?(0x[0-9A-Fa-f]+)" % name, src).group(1), 16)


def table(name):
    body = re.search(r"%s\[[A-Z0-9_]*\] = \{(.*?)\};" % name, SRC, re.S).group(1)
    return [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", body)]


def patch_rows():
    body = re.search(r"patch_val\[2\]\[NPATCH\] = \{(.*?)\};", SRC, re.S).group(1)
    return [[int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", row)] for row in re.findall(r"\{([^}]*)\}", body)]


def bra_target(at, word):
    """Where a bra (Axxx) or bt/bf (89xx/8Bxx) at `at` goes."""
    if word >> 12 == 0xA:
        d = word & 0xFFF
        d -= 0x1000 if d & 0x800 else 0
    else:
        d = word & 0xFF
        d -= 0x100 if d & 0x80 else 0
    return at + 4 + 2 * d


def disc_file(track, name, sub=None):
    pvd = track.user(16)
    root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    if sub:
        root = mkdisc.find(track, *root, sub)[2:4]
    return track.extent(*mkdisc.find(track, *root, name)[2:4])


class Tables(unittest.TestCase):
    """hook.c's session patch against mkfv.py's list of stock values (which mkfv.py checks on the disc)."""

    def test_the_session_words_are_mkfvs_with_their_stock_values(self):
        at = table("patch_at")
        session, stock = patch_rows()
        self.assertEqual(list(zip(at, stock)), [tuple(w) for w in mkfv.SESSION_WORDS])
        self.assertEqual(len(session), len(at))

    def test_each_session_branch_goes_where_the_stock_one_did(self):
        session, stock = patch_rows()
        at = table("patch_at")
        title = at.index(0x06029112)
        self.assertEqual(bra_target(at[title], session[title]), bra_target(at[title], stock[title]))
        self.assertEqual(bra_target(0x060228F0, session[at.index(0x060228F0)]), 0x06022970)  # the "no reset" return
        self.assertEqual(session[at.index(0x060228F2)], 0xE000)     # its delay slot: mov #0,r0
        self.assertEqual((session[at.index(0x0603109C)], session[at.index(0x0603109E)]), (0x000B, 0x0009))  # rts; nop

    def test_the_session_literals_are_mkfvs(self):
        lits = dict(mkfv.SESSION_LITS)
        vl, pl = table("vlit"), table("plit")
        self.assertEqual(len(set(vl)), len(vl))
        self.assertEqual(sorted(a for a, v in lits.items() if v == define("VBLANKS")), sorted(vl))
        self.assertEqual(sorted(a for a, v in lits.items() if v == define("SGL_PER_VAR")), sorted(pl))
        self.assertEqual(sorted(a for a, v in lits.items() if v == define("EDSR_VAR")),
                         sorted((define("EDSR_STORE"), define("EDSR_GET"))))
        self.assertEqual(len(lits), len(mkfv.SESSION_LITS))

    def test_stock_words_flags_a_wrong_disc(self):
        game = bytearray(0x00060000)
        sele = bytearray(0x7000)
        for at, v in mkfv.SESSION_WORDS + mkfv.SESSION_LITS:
            blob, base = (sele, mkfv.SELEPROG_BASE) if at < mkfv.GAME_BASE else (game, mkfv.GAME_BASE)
            n = 2 if (at, v) in mkfv.SESSION_WORDS else 4
            blob[at - base:at - base + n] = v.to_bytes(n, "big")
        self.assertEqual(mkfv.stock_words(game, sele), [])
        sele[0x05C79888 - mkfv.SELEPROG_BASE] ^= 1
        game[0x06057C38 - mkfv.GAME_BASE + 1] ^= 1
        self.assertEqual(mkfv.stock_words(game, sele), [0x06057C38, 0x05C79888])


class Save(unittest.TestCase):
    """One name, address and size for the session's save, everywhere it is written down."""

    def test_the_save_is_named_staged_and_sized_alike(self):
        args = GAMES["SBFV"].args
        name, addr, size = args[args.index("--save") + 1].split(":")
        self.assertEqual(name.encode(), mkfv.SAVE_NAME)
        self.assertEqual(re.search(r'#define FV_SAVE_NAME "(\w+)"', SAVE_H).group(1).encode(), mkfv.SAVE_NAME)
        self.assertEqual(int(addr, 16), mkfv.SAVE_STAGE)
        self.assertEqual(int(addr, 16), define("SAVE_STAGE"))
        self.assertEqual(int(size, 16), mkfv.SAVE_MAX)
        self.assertEqual(int(size, 16), define("LS_SAVE_MAX"))
        self.assertEqual(int(args[args.index("--mailbox") + 1], 16), mkfv.MAILBOX + 4)
        self.assertLessEqual(len(mkfv.SAVE_NAME), len(mkfv.RETAIL_SAVE))

    def test_the_stage_and_the_session_copy_sit_where_nothing_else_is(self):
        end = 8 + 36 + mkfv.SAVE_MAX
        self.assertLessEqual(mkfv.SAVE_STAGE + end, 0x00300000)              # low RAM, zeroed after the move
        at = define("LS_SAVE_AT")
        self.assertGreaterEqual(at, 0x0609D7E4)                               # the game's bss ends here
        self.assertLessEqual(at + end, 0x060A4000)                            # its first buffer (the staff roll)

    def test_mkonline_pins_the_match_id(self):
        self.assertEqual(MATCH_IDS["SBFV"], json.loads((REPO / "tools" / "pins_adapter.json").read_text())["SBFV"]["id"])    # the built disc's
        self.assertIsNone(GAMES["SBFV"].ref)
        self.assertTrue(GAMES["SBFV"].retail)


class FvSave(unittest.TestCase):
    """fvsave.h over lssave.h, built for the host and driven call by call."""

    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.tmp, "fvsave")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(HERE), "-o", cls.exe,
                               str(HERE / "fvsave_host.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_(self, *cmds):
        out = subprocess.run([self.exe], input="\n".join(cmds) + "\n", stdout=subprocess.PIPE,
                             universal_newlines=True, timeout=10, check=True).stdout.split("\n")
        return [l for l in out if l]

    def test_a_session_keeps_only_the_online_save(self):
        out = self.run_("session 1", "own 1", "none", "write FVIPER_ON 0102", "write FVIPER_RP1 0a0b0c",
                        "write FVIPER_ONX 01", "read FVIPER_RP1", "dump")
        self.assertEqual([l for l in out if l[0] in "=R"], ["R 4", "= 0", "= 4", "= 4", "= 5"])
        self.assertEqual(out[-1], "S 2 1 FVIPER_ON")

    def test_a_guest_refuses_a_replay_as_the_host_does(self):
        out = self.run_("session 1", "own 0", "none", "write FVIPER_SB2 0a", "dump")
        self.assertEqual(out, ["= 4", "S 0 0 "])

    def test_date_conversion_is_the_consoles_own_in_a_session_too(self):
        self.assertEqual(self.run_("session 1", "none", "getdate"), ["R 9", "= 119"])
        self.assertEqual(self.run_("session 0", "getdate"), ["R 9", "= 119"])

    def test_outside_a_session_every_call_is_the_consoles_own(self):
        out = self.run_("session 0", "write FVIPER_RP1 0a", "read FVIPER_MAST", "stat")
        self.assertEqual(out, ["R 4", "= 119", "R 5", "= 119", "R 3", "= 119"])


EDITS = mkfv.edits({"_G": cases.OWN})


@unittest.skipUnless(cases.LIB, "no host cc")
class Fight(cases.Walls, cases.Spheres, cases.OwnRows, cases.WholeHits, cases.Random, unittest.TestCase):
    EDITS = EDITS
    P1, P2, COLI = 0x060627D4, 0x060646D4, 0x060665D4
    WALLS, WALL_REGS = (0x0602191A, 0x0602192E, 0x0602196A, 0x06021964), {7: P1, 8: P2, 14: COLI}
    SPHERES = (0x06004C26, 0x06004C34, 0x06004B34)
    ROWS, RADII, COLUMNS, RESULT = 0x060E0128, 0x06009328, 0x060E00D0, 0x06067294
    FIRST_ROWS, SECOND, MERGE = (80, 84), (0x0600898C, 0x06008A00), (0x06008908, 0x0600890E)
    SLRANDOM = 0x06057D04

    def p2s_step(self, side):
        """P2's step on the slave, from its wait on the flag 0x060E0017 to its call: the cache's register and value."""
        c = self.cpu(side)
        c.set_word(0x0600C830, 0x260E0017)
        self.go(c, 0x0600C814, 0x0600C81C, {})
        return c.s.r[0], c.s.r[1]

    def test_p2s_step_empties_the_slaves_cache_first(self):
        self.assertEqual(self.p2s_step(cases.OURS), (0x11, 0xFFFFFE90))
        self.assertNotEqual(self.p2s_step(cases.RETAIL), (0x11, 0xFFFFFE90))
        self.assertTrue(next(e[2] for e in EDITS if e[0] == 0x0600C814).endswith("8012"))      # mov.b r0,@(2,r1)


@unittest.skipUnless(cases.LIB, "no host cc")
@unittest.skipUnless(CUE, "needs FV_CUE")
class HitsOfTheDisc(cases.TwoSh2s, unittest.TestCase):
    EDITS, BASE, SEEDS = EDITS, mkfv.GAME_BASE, 150
    ROWS, COLUMNS, RADII, RESULTS = 0x060E0128, 0x060E00D0, (0x060092D0, 0x06009328), (0x06067294, 0x06067298, 0x060672B8)
    FIRST, SECOND_PASS, WAIT, IN_OR = (0x060087D8, cases.sh2cpu.RETURN), 0x060088C8, 0x060088E4, 0x06008B40
    STATE = ((0x060E01D8, 0x060E05F8, 0x5000), (0x060665F4, 0x06066604, 0), (0x060672A4, 0x060672AC, 0))
    FLAGS, MODE = (Fight.P1, Fight.P2), Fight.COLI + 12

    @classmethod
    def setUpClass(cls):
        cls.GAME = disc_file(mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(Path(CUE))[0]), "AAFV.BIN")


@unittest.skipUnless(cases.LIB, "no host cc")
class Apart(apart_cases.Apart, unittest.TestCase):
    APART, LABELS, GAME, SIZE = mkfv.APART, mkfv.APART_LABELS, mkfv.STEPS, 0x1F00
    # From the code, and from fights run on two host SH-2s.
    READS = (0xC, 0x14, 0xDC, 0xE0, 0xE4, 0xF4, 0xF8, 0xFC, 0x56C, 0x1DB4, 0x1DB8, 0x1DBC, 0x1DC0, 0x1DC4, 0x1DC8, 0x1DCC,
             0x1DD0, 0x1DD4, 0x1DD8, 0x1DDC, 0x1DE0, 0x1DE4, 0x1DE6, 0x1DE7, 0x1DE8, 0x1DE9, 0x1DEA, 0x1DEC, 0x1DF0, 0x1DF8,
             0x1DFA, 0x1DFC, 0x1E00, 0x1E02)
    WRITES = (0x20, 0x28)                                # 0x0600F6BA/BC
    LOOK = (0xF4, 0xF8, 0xFC, 0xFF)
    HEAP, WINDOWS = (0x0606A61C, 0x0606C61C), 0xF0


@unittest.skipUnless(cases.LIB, "no host cc")
class Kept(apart_cases.Kept, unittest.TestCase):
    """The start-up resets the text windows' heap (0x0600C260) but writes nothing into it."""

    EDITS, HEAP, WINDOWS, HEAP_TOP = EDITS, Apart.HEAP, Apart.WINDOWS, 0x0606A614
    START_UP = {0x0600C260: "D003 D104 2102 E000 D103 2102 000B 0009 0606 A61C 0606 A614 0606 A618"}


class StateCheck(unittest.TestCase):
    """The state check covers both fighters in a fight."""

    def test_it_takes_both_fighters_in_a_fight_only_and_past_the_cache(self):
        body = SRC.split("static unsigned long ls_hash(void)\n{")[1].split("\n}\n")[0]
        self.assertIn("    if (MODE == FIGHT_MODE)\n        v += FIGHTER(FIGHTER_1) + 3 * FIGHTER(FIGHTER_2);\n", body)
        self.assertEqual([define("FIGHTER_1"), define("FIGHTER_2")], [p + 0x20000000 for p in mkfv.FIGHTERS])


class Checks(cases.Checks, cases.Seed, unittest.TestCase):
    EDITS, BASE, HOOK_C = EDITS, mkfv.GAME_BASE, SRC


@unittest.skipUnless((HERE / "build" / "hook.sym").exists(), "needs ./build.sh")
class LeaveInLoads(unittest.TestCase):
    """A+B+C+Start during a load (no main-loop pass, so no step): the game's own vblank list calls hook_vbl in the
    play-time callback's place, every field, and lsnet's ls_leave_field watches this console's real record once the
    steps have stopped."""

    def body(self, name):
        return SRC.split("void %s(void)\n{" % name)[1].split("\n}\n")[0]

    def test_the_vblank_list_gets_hook_vbl_in_the_play_time_callbacks_place(self):
        self.assertIn((0x06022B90, 0x0603109C, "_hook_vbl"), mkfv.LITS)
        self.assertIn("#define PLAY_TIME  ((void (*)(void))0x0603109C)", SRC)
        self.assertIn((0x0603109C, 0xD10B), mkfv.SESSION_WORDS)     # still rts in a session: hook_vbl calls it

    def test_a_sessions_every_backup_ram_call_goes_through_the_hold(self):
        """The vblank can leave between steps, so never inside a backup RAM write: in a session the game's table is
        always bup_fake (with no shared save too: ls_bup passes each call on through ls_save_real, which holds the
        leave off; patches/common/tests/test_lssave.py LeaveHeldOff)."""
        self.assertIn("    hook_bup_tbl = S.seats || LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;", SRC)
        self.assertEqual(SRC.count("BIOS_BUP_TBL;"), 1)
        self.assertIn('_bup_fake: .long _bup_e1,_bup_e1,_bup_e2,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e8,_bup_e9,'
                      '_bup_e10\\n', SRC)
        self.assertLess(SRC.index('#include "lsnet.h"'), SRC.index('#include "lssave.h"'))

    def test_hook_vbl_watches_the_real_record_in_a_session_and_always_runs_the_play_time(self):
        v = self.body("hook_vbl")
        self.assertIn("    if (S.armed)\n        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n", v)
        self.assertTrue(v.rstrip().endswith("PLAY_TIME();"), v)
        self.assertNotIn("if", v.split("ls_leave_field")[1])       # the play time is not inside the session test
        pad = SRC.split("static unsigned short local_pad(void)\n{")[1].split("\n}\n")[0]
        self.assertIn("*r = SGL_PER;", pad)                         # SGL's own record, never the session's fake one
        self.assertNotIn("FAKE", pad)

    def test_the_step_counts_as_before_and_starts_the_quiet_fields_again(self):
        p = self.body("hook_pad")
        self.assertIn("    ls_leave_step((S.local & LS_LEAVE) == LS_LEAVE);\n    ls_next();", p)
        self.assertEqual(SRC.count("ls_leave_watch("), 0)
        self.assertEqual(SRC.count("ls_leave_step("), 1)
        self.assertEqual(SRC.count("ls_leave_field("), 1)

    def test_the_quiet_fields_are_longer_than_a_slow_frame_and_shorter_than_a_short_press(self):
        q = int(re.search(r"#define LS_LEAVE_QUIET\s+(\d+)", SRC).group(1))
        self.assertLess(SRC.index("#define LS_LEAVE_QUIET"), SRC.index('#include "lsnet.h"'))
        self.assertGreaterEqual(q, 16)          # a step every 13 fields was seen in Virtua Fighter 2 (the same loop)
        self.assertLessEqual(q + 2, 30)         # a half-second press wholly inside a load still has two watched fields

    def test_hook_vbl_touches_no_smpc_or_uart_register(self):
        lst = (HERE / "build" / "hook.lst").read_text().split("<_hook_vbl>:")[1].split("\n\n")[0]
        self.assertNotRegex(lst, r"(?i)\b(20100|25895|25825)[0-9a-f]{3}\b")
        self.assertIn("603109c", lst.lower())


@unittest.skipUnless((HERE / "build" / "hook.sym").exists(), "needs ./build.sh")
class Layout(unittest.TestCase):
    """The release build's regions against what the game and the switchboard use."""

    def setUp(self):
        self.sym = mkfv.symbols(HERE / "build" / "hook.sym")

    def test_a_reset_returns_through_aethers_guard(self):
        """A+B+C+Start's leave (the helper's RESET) takes Aether's quick return, keeping the call, not SYSRES."""
        self.assertNotIn("#define LS_NO_GUARD", SRC)
        lst = (HERE / "build" / "hook.lst").read_text().split("<_ls_sysres>:")[1].split("\n\n")[0]
        self.assertIn("jmp", lst)

    def test_the_hook_sits_in_the_ip_tail_below_the_mailbox(self):
        self.assertEqual(self.sym["_hook_pad"], mkfv.HOOK_BASE)
        self.assertLessEqual(self.sym["_hook_end"], mkfv.MAILBOX)

    def test_bss_clears_the_fake_records_and_aethers_stub(self):
        per, port2 = define("FAKE_PER"), define("PORT2")
        self.assertGreaterEqual(per, 0x06002100)                              # past the IP header GFS reads
        self.assertGreaterEqual(self.sym["_bss_start"], per + port2 + 6)
        self.assertLessEqual(self.sym["_bss_end"], 0x06002800)


@unittest.skipUnless(CUE, "needs FV_CUE")
class Disc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="fv-test-")
        cls.src = mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(Path(CUE))[0])
        cls.game, cls.sele = disc_file(cls.src, "AAFV.BIN"), disc_file(cls.src, "SELEPROG.BIN")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def build(self, *extra):
        out = Path(tempfile.mkdtemp(dir=self.tmp))
        for f in mkdisc.parse_cue(Path(CUE))[1:]:
            (out / f).touch()                   # the audio tracks: mkfv.py links them, these tests never read them
        subprocess.run(["/usr/bin/python3", "-I", str(HERE / "mkfv.py"), CUE, str(out), "--hook",
                        str(HERE / "build" / "hook.bin")] + list(extra), check=True, stdout=subprocess.DEVNULL)
        return mkdisc.Track(out / "SBFV (Track 01).bin")

    def test_the_source_holds_every_stock_value_the_session_restores(self):
        self.assertEqual(mkfv.stock_words(self.game, self.sele), [])
        g = lambda a: int.from_bytes(self.game[a - mkfv.GAME_BASE:a - mkfv.GAME_BASE + 2], "big")  # noqa: E731
        self.assertEqual(bra_target(0x06022938, g(0x06022938)), 0x06022970)  # the check's own "no reset" exit

    def check_game(self, t):
        sym = mkfv.symbols(HERE / "build" / "hook.sym")
        game = disc_file(t, "AAFV.BIN")
        changed = [i for i in range(len(game)) if game[i] != self.game[i]]
        for lit, old, name in mkfv.LITS:
            off = lit - mkfv.GAME_BASE
            self.assertEqual(int.from_bytes(game[off:off + 4], "big"), sym[name], hex(lit))
        name_at = mkfv.SAVE_NAME_AT - mkfv.GAME_BASE
        self.assertEqual(game[name_at:name_at + 12], b"FVIPER_ON\0\0\0")
        allowed = set(range(name_at, name_at + 11))
        for lit, _, _ in mkfv.LITS:
            allowed |= set(range(lit - mkfv.GAME_BASE, lit - mkfv.GAME_BASE + 4))
        for at, _, new in mkfv.edits(sym):
            off, new = at - mkfv.GAME_BASE, bytes.fromhex(new)
            self.assertEqual(game[off:off + len(new)], new, hex(at))
            allowed |= set(range(off, off + len(new)))
        self.assertTrue(set(changed) <= allowed)
        bup = disc_file(t, "BACKUP.BIN")
        stock = disc_file(self.src, "BACKUP.BIN")
        self.assertEqual(bup[0x80:0x82], b"\x87\xff")                         # Mahler, bit 9, Kumachan, B.M.
        self.assertEqual(int.from_bytes(bup[0x48:0x4C], "big"), 200)
        self.assertEqual(int.from_bytes(bup[0xAF0:0xAF2], "big"), 300)
        self.assertEqual(sum(a != b for a, b in zip(bup, stock)), 4)          # 00FF->87FF, 00->C8, 0000->012C
        self.assertEqual(disc_file(t, "SELEPROG.BIN"), self.sele)             # patched in RAM only, in a session

    def test_plain_boots_the_stock_ip_with_the_hook_in_its_tail(self):
        t = self.build("--plain")
        ip = b"".join(t.user(n) for n in range(4))
        self.assertEqual(int.from_bytes(ip[mkfv.IP_JUMP_LIT:mkfv.IP_JUMP_LIT + 4], "big"),
                         mkfv.symbols(HERE / "build" / "hook.sym")["_hook_boot"])
        self.check_game(t)

    def test_the_online_layout_lists_our_boot_files_first_and_the_game_twice(self):
        t = self.build()
        pvd = t.user(16)
        root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
        names = [r[1] for r in mkdisc.records(t, *root) if r[1] not in (".", "..")]
        stock_pvd = self.src.user(16)
        sroot = struct.unpack("<I", stock_pvd[158:162])[0], struct.unpack("<I", stock_pvd[166:170])[0]
        stock = [r[1] for r in mkdisc.records(self.src, *sroot) if r[1] not in (".", "..")]
        self.assertEqual(names, ["0", "FV", "FVIP.BIN", "AETHER", "AETHER.DSC"] + stock)   # our boot chain's tree
        self.assertLessEqual(len(names) + 2, 256)                             # the game's GFS_Init table
        fv = mkdisc.find(t, *root, "FV")
        self.assertEqual([r[1] for r in mkdisc.records(t, fv[2], fv[3]) if r[1] not in (".", "..")], stock)
        self.assertEqual(disc_file(t, "AAFV.BIN", "FV"), disc_file(t, "AAFV.BIN"))
        self.check_game(t)


if __name__ == "__main__":
    unittest.main()
