#!/usr/bin/env python3
"""The modem test's plans (lab_modem.py: --lab-plan serial and comp): run against the fake link test disc, and the
void, table and choice rules on made-up rows. python3 -m unittest -v test_lab_modem"""

import glob
import importlib.util
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
if os.environ.get("LAB_PY_UNDER_TEST"):     # prove_fail.py: a broken copy of one of the lab's modules
    path = os.environ["LAB_PY_UNDER_TEST"]
    spec = importlib.util.spec_from_file_location(os.path.basename(path)[:-3], path)
    sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sys.modules[spec.name])
import test_lab_mode as tl  # noqa: E402

import lab_modem as mt  # noqa: E402
import lab_mode  # noqa: E402
import labwire as lw  # noqa: E402

LAPM = b"CONNECT 14400/V32/LAPM/%s/14400"


def modem(refuse=(), silent=(), times=99, comp=b"V42BIS", tail=True, comp_answer=b"ok", rep_ok=True):
    """on_dial for the fake disc: what the call of each DIAL is. refuse: divisors whose dial falls back; silent: those
    the disc ends up at 14400 with and no fallback flag; times: how many DIALs of them; log: every DIAL's params."""
    log, left = [], [times]

    def on_dial(p):
        log.append(p)
        ok = rep_ok or not p["rep"]
        bad = (p["div"] in refuse or p["div"] in silent or not ok) and left[0] > 0
        left[0] -= bad
        off = p["comp"] and not bad
        text = b"\\N3 Z ok" + (b" %C0 " + comp_answer if off else b"") + (b" \\V1 ok" if p["rep"] and not bad else b"")
        said = b"CONNECT 14400"
        if tail and p["rep"] and not bad:
            said = LAPM % (b"NONE" if off and comp_answer == b"ok" else comp)
        return dict(connect=said, dial_text=text, dial_fallback=bool(bad and p["div"] not in silent),
                    dial_div=(p["div"], 8 if bad else p["div"], 0 if p["div"] == 8 else 1))
    on_dial.log = log
    return on_dial


class Plan(tl.LabCase):
    def go(self, plan, on_dial, cfg=None, secs=900, **kw):
        c = dict(on_dial=on_dial)
        c.update(cfg or {})
        b = self.bench(plan=plan, scale=0.03, cfg=tl.disc_cfg(**c), keep=os.path.join(self.tmp, "keep"), **kw)
        self.assertTrue(self.run_until(tl.ended(b), secs), b.outcomes())
        return b

    def test_serial_dials_each_speed_with_and_without_compression_then_in_reverse(self):
        d = modem()
        b = self.go("serial", d)
        self.assertEqual([x for x in b.outcomes() if x[2] != "done"], [])
        self.assertEqual([(p["div"], p["comp"]) for p in d.log],
                         [(8, 0), (4, 0), (8, 1), (4, 1), (4, 1), (8, 1), (4, 0), (8, 0)])
        self.assertTrue(all(p["ec"] == 0 and p["mod"] == 0 and p["rep"] == 1 for p in d.log))
        rs = mt.rows(b.lab)
        self.assertTrue(all(r["counted"] and r["got"] == r["asked"] and r["ec"] == "lapm" for r in rs), rs)
        self.assertEqual([r["comp"] for r in rs], ["v42bis"] * 2 + ["none"] * 4 + ["v42bis"] * 2)
        self.assertEqual((rs[0]["dial"], rs[2]["dial"]), ("\\N3 Z ok \\V1 ok", "\\N3 Z ok %C0 ok \\V1 ok"))
        self.assertTrue(all(r["median"] and r["p90"] and r["p99"] and r["longest"] for r in rs))
        self.assertFalse(os.path.exists(b.ctl))                 # nothing for an answering side to do
        self.assertEqual([e for e in b.events() if e.get("ev") == "service"], [])

    def test_comp_stays_at_14400_and_alternates(self):
        d = modem()
        b = self.go("comp", d)
        self.assertEqual([(p["div"], p["comp"]) for p in d.log], [(8, 0), (8, 1), (8, 0), (8, 1), (8, 0)])
        self.assertTrue(all(r["counted"] for r in mt.rows(b.lab)))

    def test_every_command_is_a_question(self):
        for which in mt.ROWS:
            for st in mt.steps(which, 60):
                for flag, text in st.params.get("cmds", []):
                    self.assertEqual(flag, 2)
                    self.assertFalse(lw.dial_refused(text), text)

    def test_another_speed_is_one_row(self):
        with mock.patch.dict(mt.ROWS, {"serial": mt.ROWS["serial"] + ((2, 1),)}):
            d = modem()
            b = self.go("serial", d)
            self.assertEqual(d.log[-1]["div"], 2)
            self.assertEqual((mt.rows(b.lab)[-1]["setting"], mt.rows(b.lab)[-1]["got"]), ("57600+%C0", 57600))

    def test_a_row_that_fell_back_is_dialled_once_more(self):
        d = modem(refuse=(4,), times=1)
        b = self.go("serial", d)
        self.assertEqual([(p["div"], p["comp"]) for p in d.log][:4], [(8, 0), (4, 0), (4, 0), (8, 1)])
        rs = mt.rows(b.lab)
        self.assertEqual([r["dials"] for r in rs], [1, 2, 1, 1, 1, 1, 1, 1])
        self.assertTrue(all(r["counted"] for r in rs))

    def test_a_row_that_falls_back_twice_is_void_and_the_run_goes_on(self):
        d = modem(refuse=(4,))
        b = self.go("serial", d)
        rs = mt.rows(b.lab)
        self.assertEqual([r["dials"] for r in rs], [1, 2, 1, 2, 2, 1, 2, 1])       # never a third, nor at the end
        self.assertEqual([r["counted"] for r in rs], [True, False, True, False, False, True, False, True])
        self.assertEqual(rs[1]["why"], "fell back (default dial)")
        self.assertIsNone(rs[1]["median"])                      # no LINE ran on the call that is not the row's

    def test_a_call_at_another_speed_than_asked_is_void(self):
        rs = mt.rows(self.go("serial", modem(silent=(4,))).lab)
        self.assertEqual((rs[1]["dials"], rs[1]["counted"], rs[1]["asked"], rs[1]["got"]), (2, False, 28800, 14400))
        self.assertEqual(rs[1]["why"], "serial speed 14400, not 28800")

    def test_a_modem_that_cannot_connect_with_the_report_is_dialled_without_it(self):
        d = modem(rep_ok=False)
        b = self.go("comp", d)
        self.assertEqual([p["rep"] for p in d.log][:4], [1, 0, 1, 0])
        rs = mt.rows(b.lab)
        self.assertTrue(all(r["counted"] and r["comp"] == r["ec"] == "unknown" for r in rs), rs)

    def test_a_second_dial_still_asks_once_a_report_has_worked(self):
        d = modem(refuse=(4,), times=1)
        self.go("serial", d)
        self.assertEqual([p["rep"] for p in d.log], [1] * 9)

    def test_a_connect_line_that_says_nothing_is_unknown_and_the_row_counts(self):
        b = self.go("comp", modem(tail=False))
        rs = mt.rows(b.lab)
        self.assertTrue(all((r["ec"], r["comp"], r["counted"]) == ("unknown", "unknown", True) for r in rs))
        text = "\n".join(mt.table(b.lab))
        self.assertIn("unknown", text)
        self.assertNotIn("none ", text)

    def test_any_card_runs_it_with_nothing_set(self):
        self.assertNotIn("SBHELPER_LAB_ANY_CARD", os.environ)
        for cfg in (dict(commit="1111111"), dict(manifest=None), dict(satiator=False)):
            b = self.go("comp", modem(), cfg=cfg)
            self.assertIsNone(b.lab.stopped)
            self.assertTrue(all(r["counted"] for r in mt.rows(b.lab)))

    def test_no_other_helper_has_a_part_in_it(self):
        two = [mock.Mock(state="linked", hid=bytes([k] * 8)) for k in (1, 2)]
        for plan, solo in (("comp", True), ("latency", False)):
            lab = self.bench(plan=plan).lab
            for n in (1, 2):
                with mock.patch.object(lab.helper, "links", mock.Mock(peers=dict(enumerate(two[:n])))):
                    self.assertEqual(lab.peer() is None, solo or n == 2, (plan, n))
                    self.assertEqual(lab.peer_problem() is None, solo or n == 1, (plan, n))
            lab.on_datagram(two[0], b"\x10{\"op\": \"stop\", \"why\": \"x\"}")
            self.assertEqual(lab.stopped is None, solo)

    def test_the_table_is_on_the_screen_in_the_log_and_in_a_file(self):
        with self.assertLogs("sbhelper", "INFO") as got:
            b = self.go("serial", modem())
        end = next(st for st in b.disc.steps.values() if st["probe"] == lw.P_END)
        lines = end["params"]["lines"]
        self.assertEqual(lines, mt.screen(b.lab))
        self.assertTrue(lines[0].startswith("MODEM TEST SERIAL: DONE"))
        self.assertTrue(any(x.startswith("CHOICE") for x in lines))
        path = glob.glob(os.path.join(self.tmp, "keep", "S*", mt.FILE))
        self.assertEqual(len(path), 1)
        with open(path[0]) as f:
            text = f.read()
        self.assertEqual(text, "\n".join(mt.table(b.lab)) + "\n")
        logged = [x for x in got.output if "modem test: " in x]
        for x in text.splitlines():
            self.assertTrue(any(y.endswith("modem test: " + x) for y in logged), x)
        self.assertEqual(sum("modem test: row " in x for x in logged), 9)       # eight rows as they end, and the head

    def test_a_session_that_stops_early_leaves_what_it_has(self):
        b = self.bench(plan="comp", scale=0.03, cfg=tl.disc_cfg(on_dial=modem()), keep=os.path.join(self.tmp, "keep"))
        self.assertTrue(self.run_until(lambda: b.lab.session and len(b.lab.session.history) >= 5, 300))
        b.lab._stop("the helper was stopped")
        with open(glob.glob(os.path.join(self.tmp, "keep", "S*", mt.FILE))[0]) as f:
            text = f.read()
        self.assertIn("stopped: the helper was stopped", text)
        self.assertIn("VOID: not run", text)

    def test_a_small_disk_is_enough(self):
        for plan, ok in (("serial", True), ("latency", False)):
            opts = lab_mode.Options(plan=plan, dir="/x", disk_free=lambda p: 200 << 20)
            self.assertEqual(lab_mode.low_disk(opts) is None, ok, plan)


def row(k, ask, med=100.0, p99=130.0, lost=0, bad=0, counted=True, ec="lapm", comp=None):
    return dict(row=k, ask=ask, setting=mt.name(*ask), asked=mt.bps(ask[0]), got=mt.bps(ask[0]), dials=1,
                fallback=False, connect="CONNECT", ec=ec, comp=comp or ("none" if ask[1] else "v42bis"), dial="",
                median=med, p90=med + 5, p99=p99, longest=p99 + 50, lost=lost, bad=bad, counted=counted, why=None if counted else "x")


def serial(**by):
    """Eight rows in the plan's order; by: a..d for 14400, 28800, 14400+%C0, 28800+%C0, each a dict or two of them."""
    asks = {"a": (8, 0), "b": (4, 0), "c": (8, 1), "d": (4, 1)}
    got = []
    for k, x in enumerate("abcddcba", 1):
        v = by.get(x, {})
        got.append(row(k, asks[x], **(v if isinstance(v, dict) else v[k > 4])))
    return got


class Choice(unittest.TestCase):
    def choice(self, **by):
        c = mt.choose(serial(**by))
        return c["choice"], c["why"]

    def test_the_lowest_median_wins(self):
        got = self.choice(a=dict(med=130), b=dict(med=115), c=dict(med=122), d=dict(med=105))
        self.assertEqual(got, ("28800+%C0", "25 and 25 ms less"))

    def test_more_loss_more_bad_or_a_longer_99_is_out_first(self):
        for worse in (dict(lost=1), dict(bad=1), dict(p99=146.1)):
            got = self.choice(a=dict(med=130), b=dict(med=115), c=dict(med=122), d=dict(med=105, **worse))
            self.assertEqual(got[0], "28800", worse)
        c = mt.choose(serial(a=dict(med=130), d=dict(med=105, lost=1, p99=150.0)))
        self.assertEqual(c["settings"][3]["out"], "more lost and a longer 99%")

    def test_a_99_within_a_frame_is_noise(self):
        """Its mean over both rows: 16 ms over the reference's stays in, more is out."""
        by = dict(a=dict(med=130, p99=130), b=dict(med=130), c=dict(med=130))
        self.assertEqual(self.choice(d=[dict(med=105, p99=140), dict(med=105, p99=152)], **by)[0], "28800+%C0")
        self.assertEqual(self.choice(d=[dict(med=105, p99=140), dict(med=105, p99=152.4)], **by)[0], "14400")

    def test_loss_in_one_run_counts(self):
        self.assertEqual(self.choice(a=dict(med=130), b=dict(med=130), c=dict(med=130),
                                     d=[dict(med=100), dict(med=100, lost=1)])[0], "14400")

    def test_within_4_ms_the_slower_serial_speed(self):
        by = dict(a=dict(med=130), b=dict(med=125))
        self.assertEqual(self.choice(c=dict(med=114), d=dict(med=110), **by)[0], "14400+%C0")
        self.assertEqual(self.choice(c=dict(med=114.1), d=dict(med=110), **by)[0], "28800+%C0")

    def test_worth_having_is_5_ms_in_both_rows(self):
        by = dict(a=dict(med=130), b=dict(med=130), c=dict(med=130))
        self.assertEqual(self.choice(d=[dict(med=125), dict(med=118)], **by), ("28800+%C0", "5 and 12 ms less"))
        got = self.choice(d=[dict(med=126), dict(med=118)], **by)
        self.assertEqual(got, ("14400", "not clear: 28800+%C0 is 4 and 12 ms less, wanted 5 in both rows"))

    def test_one_counted_row_is_not_enough(self):
        got = self.choice(a=dict(med=130), b=dict(med=130), c=dict(med=130), d=[dict(med=100), dict(counted=False)])
        self.assertEqual(got[0], "14400")
        self.assertIn("not clear", got[1])

    def test_under_3_ms_is_dropped(self):
        got = self.choice(a=dict(med=130), b=dict(med=130), c=dict(med=127.5), d=dict(med=131))
        self.assertEqual(got[0], "14400")
        self.assertIn("drop it", got[1])

    def test_the_reference_is_the_mean_of_its_rows(self):
        c = mt.choose(serial(a=[dict(med=126), dict(med=134)], d=dict(med=120)))
        self.assertEqual(c["settings"][3]["gains"], [10.0, 10.0])

    def test_no_reference_row_is_no_choice(self):
        got = self.choice(a=dict(counted=False))
        self.assertIsNone(got[0])

    def test_a_modem_that_says_nothing_leaves_the_choice_unconfirmed(self):
        got = self.choice(a=dict(med=130), b=dict(med=130), c=dict(med=130), d=dict(med=100, comp="unknown"))
        self.assertEqual(got[0], "28800+%C0")
        self.assertIn("unconfirmed", got[1])


class Void(unittest.TestCase):
    """What the modem says against what the row asked, on a call that was measured."""

    class Run:
        def __init__(self, outcome="done", why="", result=None, text=""):
            self.outcome, self.why, self.result, self.helper = outcome, why, result or {}, dict(dial_text=text)

    def why(self, ask, ec, comp, text=""):
        dial = self.Run(result=dict(div=ask[0], fallback=False), text=text)
        return mt._void(ask, dial, self.Run(), dict(ec=ec, comp=comp))

    def test_no_error_correction_does_not_count(self):
        self.assertEqual(self.why((8, 0), "none", "none"), "error correction: the modem says none")

    def test_compression_still_on_does_not_count(self):
        self.assertIn("still on", self.why((8, 1), "lapm", "v42bis"))
        self.assertIsNone(self.why((8, 1), "lapm", "none"))
        self.assertIsNone(self.why((8, 0), "lapm", "none"))         # a modem with none to begin with

    def test_a_refused_command_does_not_count(self):
        self.assertIn("did not take %C0", self.why((8, 1), "unknown", "unknown", "\\N3 Z ok %C0 ERROR \\V1 ok"))
        self.assertIsNone(self.why((8, 1), "unknown", "unknown", "\\N3 Z ok %C0 ok \\V1 ok"))
        self.assertIsNone(self.why((8, 0), "unknown", "unknown", ""))


class Screen(unittest.TestCase):
    def test_the_longest_table_fits_the_saturns_screen(self):
        rs = serial(a=dict(med=1130, p99=4000, lost=99, bad=99), b=dict(counted=False), d=dict(med=1000, p99=3999))
        lab = type("Lab", (), dict(opts=type("O", (), dict(plan="serial")), session=None, sid=1, stopped=None))
        with mock.patch.object(mt, "rows", lambda lab: rs):
            lines = mt.screen(lab)
        self.assertLessEqual(len(lines), 20)
        self.assertLessEqual(max(map(len, lines)), 38)
        self.assertTrue(any(x.startswith("CHOICE") for x in lines))


if __name__ == "__main__":
    unittest.main()
