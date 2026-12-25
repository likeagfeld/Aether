#!/usr/bin/env python3
"""The hook in Beetle against the helper's own feed and relay (rig/lsharness.py, one process per run).

  HARNESS=1 ./build.sh && GH_CUE="Guardian Heroes (USA).cue" /usr/bin/python3 -m unittest -v test_hook
(about 6 minutes; skipped without GH_CUE or the kit)"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "rig"))
sys.path.insert(0, str(HERE.parent.parent / "tools"))
from kit import kit  # noqa: E402
import lsharness  # noqa: E402
import mkdisc  # noqa: E402

CUE = os.environ.get("GH_CUE")
RUNS = 1500
ROSTER = 0x0601D7D2                 # the save's versus roster, a byte a fighter (1: playable), 57 of them
IMAGE, SIZE = 0x0601D7BC, 0x488     # the game's save image
LOCKED = 30                         # a fighter the tests lock (0) in one save: which save the game read


@unittest.skipUnless(CUE and (kit() / ".venv/bin/python").exists() and (HERE / "build-harness/hook.bin").exists(),
                     "needs GH_CUE, the kit and HARNESS=1 ./build.sh")
class Hook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cue = lsharness.plain_disc("gh", CUE, tempfile.mkdtemp(prefix="gh-plain-"))

    def check(self, st):
        self.assertGreaterEqual(st["run"], RUNS)
        self.assertEqual((st["up_bad"], st["aux"]["rx_bad"], st["naks"]), (0, 0, 0))
        self.assertGreater(st["pads_checked"], RUNS - 10)
        self.assertGreater(st["changed"], 30)
        self.assertEqual(st["pad_bad"], 0, st["first_bad"])     # every run's pad as the helper rebuilt it

    def test_a_fast_line_sends_every_run_and_holds_32(self):
        st = lsharness.run("gh", self.cue, "--runs", RUNS, "--delay", 20)    # a delay past 8 bundles
        self.check(st)
        self.assertTrue(st["v3"] and st["every"])
        self.assertEqual(st["queue"], 32)
        self.assertGreaterEqual(st["packets"], RUNS - 150)  # the movie never waits: before the rate, changes only
        self.assertIsNotNone(st["spare"])                   # LEAD reported
        self.assertLess(st["aux"]["stalls"], 10)

    def test_a_slow_line_sends_rarely_and_loses_no_pad(self):
        st = lsharness.run("gh", self.cue, "--runs", RUNS, "--rare")
        self.check(st)
        self.assertTrue(st["v3"] and not st["every"])
        self.assertLess(st["packets"], RUNS // 2)

    def test_a_wait_ends_with_a_packet_for_its_run(self):
        st = lsharness.run("gh", self.cue, "--runs", RUNS, "--jitter", 0.2, "--window", 2, "--delay", 8)
        self.check(st)
        self.assertGreater(st["aux"]["stalls"], 100)
        self.assertGreaterEqual(st["wait_ends"], st["aux"]["stalls"] * 9 // 10)
        self.assertGreaterEqual(st["waits"], st["aux"]["stalls"] * 9 // 10)


    def test_two_consoles_play_alike_whatever_their_timing(self):
        """Story co-op from the title (lsharness.py gh_bits), one console on time and one with CPU cache emulation off,
        stalled 40% of fields: the game's state (GH_LOGIC) is equal at every run."""
        a = lsharness.run("gh", self.cue, "--runs", 6000, "--scripted", "--logic")
        b = lsharness.run("gh", self.cue, "--runs", 6000, "--scripted", "--logic", "--cache", "data_only",
                          "--jitter", 0.4, "--window", 2, "--seed", 11)
        self.assertGreater(b["aux"]["stalls"], 200)
        self.assertEqual(a["logic_runs"], b["logic_runs"])
        self.assertGreaterEqual(a["logic_runs"], 6000 - 2)
        bad = [r for r, (x, y) in enumerate(zip(a["logic"], b["logic"])) if x != y]
        self.assertEqual(bad, [], "first differing runs %s" % bad[:5])

    def test_an_empty_seat_idles_and_resets_no_one(self):
        """Seat 2's pad is the helper's ABSENT (FFFE) from run 200: the game plays on; it must never reach the soft
        reset through SYS_EXECDMP (--trap: the stub keeps the caller's PR at 0x06002A10)."""
        st = lsharness.run("gh", self.cue, "--runs", 1500, "--abcs-at", 200, "--abcs-pad", "FFFE", "--trap",
                           "--peek", "06002A10:4")
        self.assertEqual(st["peek_06002a10"], "00000000")
        self.assertGreaterEqual(st["run"], 1500)

    def test_a_fresh_online_save_has_every_fighter(self):
        """A console with no GUARDIAN_ON, in a session and offline: the game's fresh save (0x06004B1C, mkgh.py
        FRESH_FILL) has the whole versus roster, where stock it has fighters 2-6."""
        d = tempfile.mkdtemp(prefix="gh-save-")
        Path(d, "bup-before.bin").write_bytes(lsharness.bup_image([]))
        st = lsharness.run("gh", self.cue, "--runs", 300, "--bup", Path(d, "bup-before.bin"),
                           "--peek", "%08X:57" % ROSTER, out=d)
        self.assertEqual(st["peek_%08x" % ROSTER], "01" * 57)
        st = lsharness.run("gh", self.cue, "--offline", 2400, "--bup", Path(d, "bup-before.bin"),
                           "--peek", "%08X:57" % ROSTER, out=tempfile.mkdtemp(prefix="gh-save-"))
        self.assertEqual(st["peek_%08x" % ROSTER], "01" * 57)

    def test_a_fresh_online_save_has_every_stage_ending_and_the_option_tier(self):
        d = tempfile.mkdtemp(prefix="gh-save-")
        Path(d, "bup-before.bin").write_bytes(lsharness.bup_image([]))
        st = lsharness.run("gh", self.cue, "--runs", 300, "--bup", Path(d, "bup-before.bin"),
                           "--peek", "0601D80B:16", "--peek", "0601D81B:7", "--peek", "0601D7CE:1", out=d)
        self.assertEqual((st["peek_0601d80b"], st["peek_0601d81b"], st["peek_0601d7ce"]),
                         ("01" * 16, "01" * 7, "01"))

    def save(self, locked):
        """GUARDIAN_ON as a BupDir and data: the game's own fresh save, LOCKED's roster byte 0 if locked."""
        if not hasattr(Hook, "_fresh"):
            d = tempfile.mkdtemp(prefix="gh-save-")
            Path(d, "bup-before.bin").write_bytes(lsharness.bup_image([]))
            st = lsharness.run("gh", self.cue, "--runs", 300, "--bup", Path(d, "bup-before.bin"),
                               "--peek", "%08X:%d" % (IMAGE, SIZE), out=d)
            Hook._fresh = bytes.fromhex(st["peek_%08x" % IMAGE])
        d = bytearray(Hook._fresh)
        d[ROSTER - IMAGE + LOCKED] = 0 if locked else 1
        return mkdisc.bup_dir("GUARDIAN_ON", "GUR_HER", bytes(d)) + bytes(d)

    def boot(self, host, mine, own):
        out = tempfile.mkdtemp(prefix="gh-save-")
        Path(out, "host.sav").write_bytes(lsharness.sav1(host, own))
        Path(out, "bup-before.bin").write_bytes(lsharness.bup_image([mine]))
        st = lsharness.run("gh", self.cue, "--runs", 300, "--idle", "--save", Path(out, "host.sav"),
                           "--bup", Path(out, "bup-before.bin"), "--peek", "%08X:57" % ROSTER, out=out)
        return st, Path(out, "bup-before.bin").read_bytes(), Path(out, "bup-after.bin").read_bytes()

    def test_every_console_plays_the_hosts_save(self):
        """The host's save (LOCKED locked) is what BUP_CHK.BIN's Read gives the game on the host's console and on a
        guest's, whose own GUARDIAN_ON has every fighter."""
        for own in (True, False):
            st, _, _ = self.boot(self.save(True), self.save(False), own)
            self.assertEqual(st["peek_%08x" % ROSTER][2 * LOCKED:2 * LOCKED + 2], "00", own)

    def test_a_guests_backup_ram_is_never_written(self):
        _, before, after = self.boot(self.save(True), self.save(False), False)
        self.assertEqual(after, before)

    def test_offline_the_disc_reads_its_own_save(self):
        d = tempfile.mkdtemp(prefix="gh-save-")
        Path(d, "bup-before.bin").write_bytes(lsharness.bup_image([self.save(True)]))
        st = lsharness.run("gh", self.cue, "--offline", 2400, "--bup", Path(d, "bup-before.bin"),
                           "--peek", "%08X:57" % ROSTER, out=d)
        self.assertEqual(st["peek_%08x" % ROSTER][2 * LOCKED:2 * LOCKED + 2], "00")


HOOK_SRC = None             # prove_fail.py's changed hook.c

# GFS as 0x06012E02 and 0x06012D70 work: the first unfinished read holds the drive, the others get nothing meanwhile.
READ_MODEL = """
#include <stdio.h>
#include <stdlib.h>
#define T2
#define SIZE 5000
static struct { int armed; } S;
static struct file { int mode, got, lag; } f[2], *owner;
static int lag, looks;
static int NW_FREAD(void *h, int sectors, void *buf, int bytes)
{
    struct file *p = h;
    p->mode = 1;
    p->lag = lag;
    return 0;
}
static int NW_EXEC(void *h)
{
    struct file *p = h;
    if (++looks > 1000) {
        puts("never ends");
        exit(1);
    }
    if (!p->mode || (owner && owner != p))
        return p->mode;
    owner = p;
    if (p->got < SIZE)
        p->got += 2048;
    else if (p->lag-- <= 0)
        p->mode = 0, owner = 0;
    return p->mode;
}
static void NW_STAT(void *h, int *mode, int *got)
{
    *mode = ((struct file *)h)->mode;
    *got = ((struct file *)h)->got;
}
HOOK_NWFREAD
int main(int argc, char **argv)
{
    lag = atoi(argv[1]);
    S.armed = 1;
    hook_nwfread(&f[0], 3, 0, SIZE);
    hook_nwfread(&f[1], 3, 0, SIZE);
    printf("online %d %d ", f[0].mode, f[1].mode);
    S.armed = 0;
    hook_nwfread(&f[0], 3, 0, SIZE);
    printf("offline %d\\n", f[0].mode);
    return 0;
}
"""


class Source(unittest.TestCase):
    def setUp(self):
        self.src = HOOK_SRC or (HERE / "hook.c").read_text().replace("\r\n", "\n")

    def body(self, sig):
        i = self.src.index(sig + "\n{\n")
        return self.src[i:self.src.index("\n}\n", i)]

    def test_a_movie_asks_for_its_bundle(self):
        """A run of the movie: once a vblank-in, only with its bundle in, a missing one asked for (test_lsnet's MovieAsk)
        on a count of its own, which goes on while the run is held. The wait is for the game's frames only."""
        b = self.body("void hook_step(void)")
        self.assertIn("    if (G.movie) {\n        if (!ls_ask(++G.fields))\n            return;\n    } else {\n", b)
        self.assertEqual(self.src.count("G.fields"), 1)
        self.assertIn("#define LS_MOVIE\n", self.src)
        self.assertIn("        next_bundle(0);\n", self.body("int hook_getper(per_rec **r, unsigned char **p)"))

    @unittest.skipUnless(shutil.which("cc"), "needs a host cc")
    def test_a_background_read_returns_with_the_library_done(self):
        """hook_nwfread over a model of GFS: two reads, whose drive reaches the read's end LAG looks after its last byte.
        In a session each returns in mode 0, what the stage's poll 0x060092C2 waits for; offline it only starts."""
        i = self.src.index("T2 int hook_nwfread(")
        fn = self.src[i:self.src.index("\n}\n", i) + 3]
        with tempfile.TemporaryDirectory(prefix="gh-read-") as d:
            Path(d, "t.c").write_text(READ_MODEL.replace("HOOK_NWFREAD", fn))
            subprocess.run(["cc", "-w", "-o", d + "/t", d + "/t.c"], check=True)
            for lag in (0, 1, 7):
                r = subprocess.run([d + "/t", str(lag)], stdout=subprocess.PIPE, text=True)
                self.assertEqual((r.returncode, r.stdout), (0, "online 0 0 offline 1\n"), "lag %d" % lag)

    def test_the_bound_on_a_dead_uart_is_out(self):
        self.assertNotIn("LS_LSR_GONE", self.src)       # no room (NOTES.md)


if __name__ == "__main__":
    unittest.main()
