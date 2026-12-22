"""online/tools/test_launcher_vblank.py -- our launcher (sb/launcher.c) points VBlank-IN at its vblank_in, in LWRAM, for
the security code's logo and never takes it back. What takes it back is the game IP's own security code: after its logo
wait (IP+0x21A: until the counter at 0x06002D80 is 0) it calls SYS_SETSINT(0x40, 0) (IP+0x22E..0x23A), the BIOS default,
before its last jump. Measured on the two-console emulator rig (Saturn Bomberman, 2026-12-21): the BIOS's VBlank-IN
cell 0x06000A00 reads 0x060022E4 (the security code's step), then 0x00200004 (vblank_in) through the logo and the
launcher's read, then 0x0600083C (the BIOS default) with the CPU already past the security code, then the game's own
0x060073F8. Rudger's finding 6 (a game that loads over 0x00200000 and enables interrupts first) cannot happen while every
game IP we launch carries that call; this test holds every built disc's IP to it, the one its
description names (AETHER_SOURCES: the retail images,
json {disc: cue}; AETHER_GATE=1 fails without them) and holds the launcher to the counter and step it relies on."""
import json
import os
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONLINE = HERE.parent
sys.path.insert(0, str(HERE))
import mkdisc  # noqa: E402
import oldbytes  # noqa: E402
import oldnet  # noqa: E402

# the security code (IP+0x100..) as every retail disc carries it: the logo wait, then SYS_SETSINT(0x40, 0)
WAIT = bytes.fromhex("d013" "6002" "2008" "8bf9")          # 0x0600221A: mov.l @(0x06002D80),r0; mov.l @r0,r0; tst; bf
CLEAR = bytes.fromhex("d212" "6222" "e500" "e440" "420b")  # 0x0600222E: mov.l @(SETSINT),r2; mov.l @r2,r2; r5 0; r4 0x40; jsr
SETSINT_LIT = 0x278                                       # IP+0x278: 0x06000300 (SYS_SETSINT's cell)


def clears_vblank_in(ip):
    """True when this IP's security code waits for its logo and then sets VBlank-IN back to the BIOS's default."""
    return (len(ip) >= 0x27C and ip[0x21A:0x222] == WAIT and ip[0x22E:0x238] == CLEAR and
            struct.unpack_from(">I", ip, SETSINT_LIT)[0] == 0x06000300 and
            struct.unpack_from(">I", ip, 0x268)[0] == 0x06002D80)


class Launcher(unittest.TestCase):
    def test_the_launcher_steps_the_security_codes_logo_and_counter(self):
        src = (ONLINE / "sb" / "launcher.c").read_text()
        self.assertIn("SYS_SETSINT(0x40, vblank_in)", src)
        self.assertRegex(src, r"SEC_STEP\s+\(\(void \(\*\)\(void\)\)0x060022E4u\)")
        self.assertRegex(src, r"SEC_COUNT\s+\(\*\(volatile int32_t \*\)0x06002D80u\)")

    def test_an_ip_that_keeps_the_handler_is_caught(self):
        ip = bytearray(0x400)
        ip[0x21A:0x222], ip[0x22E:0x238] = WAIT, CLEAR
        struct.pack_into(">I", ip, SETSINT_LIT, 0x06000300)
        struct.pack_into(">I", ip, 0x268, 0x06002D80)
        self.assertTrue(clears_vblank_in(bytes(ip)))
        for at in (0x230, 0x234, 0x21C):
            bad = bytearray(ip)
            bad[at] ^= 0x01
            self.assertFalse(clears_vblank_in(bytes(bad)), hex(at))


class EveryDisc(unittest.TestCase):
    def test_every_built_discs_named_ip_takes_vblank_in_back_after_its_logo(self):
        """The IP our launcher runs is the one the built disc's description names (BRIP.BIN), not the boot sectors."""
        if not os.environ.get("AETHER_SOURCES"):
            if os.environ.get("AETHER_GATE"):
                self.fail("AETHER_GATE: AETHER_SOURCES (the retail images) is needed")
            self.skipTest("AETHER_SOURCES: the retail images")
        sources = json.loads(Path(os.environ["AETHER_SOURCES"]).read_text())
        done, bad = [], []
        for g in json.loads((ONLINE / "aether" / "games.json").read_text())["games"]:
            if g["disc"] not in sources:
                continue
            cue = Path(sources[g["disc"]])
            with tempfile.TemporaryDirectory() as d:
                out = Path(d, "t1.bin")
                out.write_bytes(oldbytes.bps_apply((cue.parent / mkdisc.parse_cue(cue)[0]).read_bytes(),
                                                   (ONLINE / "aether" / g["target"]["bps"]).read_bytes()))
                ok = clears_vblank_in(oldnet.named_ip(mkdisc.Track(out)))
            (done if ok else bad).append(g["disc"])
        print("named IPs checked: %d (%s)" % (len(done), " ".join(done)))
        self.assertEqual(bad, [])
        self.assertGreater(len(done), 20)


if __name__ == "__main__":
    unittest.main()
