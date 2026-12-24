#!/usr/bin/env python3
"""LikeAGFeld's own host tests of his WarCraft II glue and port (glue/host_test, game/host_test), built with the host
cc and run as he ran them: every one must end in RESULT PASS (drain_test: exit 0). The two-console shim test links
wc2_net.c twice, each copy's globals renamed per console. prove_fail.py breaks the port's logic once per test.

  /usr/bin/python3 -m unittest -v test_glue        (from patches/warcraft-ii; needs a host cc)"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(os.environ.get("WC2_DIR") or Path(__file__).resolve().parent)
CC = ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror"]
# (name, source, extra flags, runs: [argv])
SINGLE = [
    ("desync", "game/host_test/desync_test.c", [], [[]]),
    ("guard", "game/host_test/guard_test.c", [], [["all"]]),
    ("input", "game/host_test/input_test.c", [], [["all"]]),
    ("kbd", "game/host_test/kbd_test.c", [], [[]]),
    ("net", "game/host_test/net_test.c", [], [["unit"], ["stream"]]),
    ("rematch", "game/host_test/rematch_test.c", [], [[]]),
    ("setup", "game/host_test/setup_test.c", [], [[]]),
    ("session", "game/host_test/session_test.c", [], [[]]),
]
SHIM_NAMES = ["wc2_n", "wc2_net_vtable", "wc2_net_begin", "wc2_net_start_match", "wc2_net_pump", "wc2_net_leave",
              "wc2_net_enter", "wc2_net_set_pkt_speed", "wc2_net_peer_address", "xb_g", "xb_exchange_checked",
              "xb_fatal", "xb_is_barrier_kind", "wc2_net_fault", "wc2_q_count", "wc2_xh", "wc2_xvbl", "wc2_net_obs"]
SHIM_RUNS = ["roundtrip", "leave_bound", "foreign", "exit"]
# glue/host_test/pace_test.c (barrier.c against fakes, a SIGALRM V-Blank): LikeAGFeld's builds, (defines, the pace
# the trace must keep). This disc ships -DXB_BARRIER_PACE with XB_PORT.barrier_pace = 2 (flag_pace2).
PACE = {"release": ([], 0), "flag_pace0": (["-DXB_BARRIER_PACE", "-DTEST_PACE=0"], 0),
        "flag_pace2": (["-DXB_BARRIER_PACE", "-DTEST_PACE=2"], 2),
        "flag_pace3": (["-DXB_BARRIER_PACE", "-DTEST_PACE=3"], 3),
        "force2": (["-DXB_BARRIER_PACE", "-DXB_BARRIER_PACE_FORCE=2"], 2)}


def cc(*args):
    r = subprocess.run([shutil.which("cc")] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True)
    if r.returncode:
        raise AssertionError("cc %s:\n%s" % (" ".join(args[-3:]), r.stdout[-3000:]))


def run(exe, *argv):
    r = subprocess.run([exe] + list(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                       timeout=600)
    return r.returncode, r.stdout


def results(out=None):
    """Every test binary's verdict: {name: (exit code, last lines)}; a build failure is the verdict too."""
    out = out or tempfile.mkdtemp(prefix="wc2glue_")
    INC = ["-I" + str(HERE / "game"), "-I" + str(HERE / "glue")]
    got = {}
    for name, src, extra, runs in SINGLE:
        exe = os.path.join(out, name)
        try:
            cc(*CC, *extra, *INC, "-o", exe, str(HERE / src))
        except AssertionError as e:
            got[name] = (-1, str(e))
            continue
        for argv in runs:
            got[" ".join([name] + argv)] = run(exe, *argv)
    try:
        cc("-std=c11", "-O2", "-Wall", "-Wextra", *INC, "-include", str(HERE / "game/host_test/lockstep_stub.h"),
           "-c", str(HERE / "game/wc2_net.c"), "-o", os.path.join(out, "net.o"))
        cc("-std=c11", "-O2", "-Wall", "-Wextra", "-I" + str(HERE / "game/host_test"), *INC, "-o",
           os.path.join(out, "pump"), str(HERE / "game/host_test/pump_test.c"), os.path.join(out, "net.o"))
        got["pump"] = run(os.path.join(out, "pump"))
        for pre in ("W_", "D_"):
            cc(*CC, "-include", str(HERE / "game/host_test/lockstep_stub.h"), *INC,
               *["-D%s=%s%s" % (n, pre, n) for n in SHIM_NAMES], "-c", str(HERE / "game/wc2_net.c"),
               "-o", os.path.join(out, "s_%s.o" % pre))
        cc(*CC, "-I" + str(HERE / "game/host_test"), *INC, "-o", os.path.join(out, "shim"),
           str(HERE / "game/host_test/shim_test.c"), os.path.join(out, "s_W_.o"), os.path.join(out, "s_D_.o"),
           "-lpthread")
        for s in SHIM_RUNS:
            got["shim " + s] = run(os.path.join(out, "shim"), s)
        cc(*CC, "-o", os.path.join(out, "drain"), str(HERE / "glue/host_test/drain_test.c"))
        got["drain"] = run(os.path.join(out, "drain"))
        for name, (defs, pace) in sorted(PACE.items()):
            exe = os.path.join(out, "pace_" + name)
            cc("-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-pointer-to-int-cast", "-Wno-int-to-pointer-cast",
               "-Wno-missing-field-initializers", *defs, "-DEXPECT_PACE=%d" % pace, "-o", exe,
               str(HERE / "glue/host_test/pace_test.c"))
            got["pace " + name] = run(exe, "all")
    except AssertionError as e:
        got["build"] = (-1, str(e))
    return got


def failures(got):
    bad = []
    for name, (rc, text) in got.items():
        lines = text.strip().splitlines()
        ok = rc == 0 and (name == "drain" or (lines and lines[-1].startswith("RESULT PASS")))
        ok = ok and not any(ln.startswith("FAIL") for ln in lines)
        if not ok:
            bad.append((name, rc, "\n".join(lines[-6:])))
    return bad


@unittest.skipUnless(shutil.which("cc"), "no host cc")
class HostTests(unittest.TestCase):
    def test_every_host_test_passes(self):
        got = results()
        self.assertEqual(len(got), 20, sorted(got))
        self.assertEqual(failures(got), [])

    def test_a_failing_run_is_seen(self):
        self.assertEqual([b[0] for b in failures({"x": (0, "PASS a\nRESULT FAIL"), "y": (1, "RESULT PASS"),
                                                   "z": (0, "FAIL b\nRESULT PASS"), "w": (0, "RESULT PASS")})],
                         ["x", "y", "z"])


if __name__ == "__main__":
    unittest.main()
