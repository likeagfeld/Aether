"""Error correction and compression read from the modem's text (lab_ec), the plan rows that ask for it, and the
damaged-packet counts in the LINE row."""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import test_e2e  # noqa: E402

sb = test_e2e.sb
import labwire as lw  # noqa: E402

lw.sb = sb
import lab_ec  # noqa: E402
import lab_matrix  # noqa: E402
import lab_stamps  # noqa: E402
import lab_summary  # noqa: E402

SES = 0x0123ABC


def answered(*lines):
    return [dict(ev="answer", t=1.0), dict(ev="answered", connect=True, t=2.0, lines=list(lines))]


def stats(*lines):
    return [dict(ev="stats", cmd="AT#UD", result="OK", lines=list(lines))]


class Read(unittest.TestCase):
    def kind(self, wrapper, saturn=None):
        r = lab_ec.read(wrapper, saturn)
        return r["ec"], r["ec_from"]

    def test_er_line_names_the_protocol(self):
        for text, want in (("+ER: LAPM", "lapm"), ("+ER: V42", "lapm"), ("+ER: MNP", "mnp"), ("+ER: NONE", "none"),
                           ("+ER: 0", "none")):
            self.assertEqual(self.kind(answered(text, "CONNECT 14400")), (want, "er"), text)

    def test_er_with_only_a_number_above_zero_is_on_but_unnamed(self):
        r = lab_ec.read(answered("+ER: 1", "CONNECT 14400"), None)
        self.assertEqual((r["ec"], r["ec_on"], r["ec_from"]), ("unknown", True, "er"))

    def test_connect_suffixes(self):
        for tail, want in (("/LAPM", "lapm"), ("/V42", "lapm"), ("/V.42", "lapm"), ("/REL-LAPM", "lapm"),
                           ("/MNP", "mnp"), ("/MNP4", "mnp"), ("/NONE", "none"), ("/V42/V42BIS", "lapm")):
            self.assertEqual(self.kind(answered("CONNECT 14400" + tail)), (want, "connect"), tail)

    def test_rel_or_arq_alone_is_on_and_unnamed(self):
        for tail in ("/REL", "/ARQ"):
            r = lab_ec.read(answered("CONNECT 14400" + tail), None)
            self.assertEqual((r["ec"], r["ec_on"]), ("unknown", True), tail)

    def test_the_ud_dump(self):
        for text, want in (("Protocol: LAPM", "lapm"), ("Error Control = MNP", "mnp"), ("Protocol : NONE", "none")):
            self.assertEqual(self.kind(answered("CONNECT 14400") + stats("Rx Rate: 14400", text)), (want, "ud"), text)

    def test_the_saturns_connect_text_counts_last(self):
        self.assertEqual(self.kind(answered("CONNECT 14400"), "CONNECT 14400/LAPM"), ("lapm", "saturn_connect"))
        self.assertEqual(self.kind(answered("+ER: NONE", "CONNECT 14400"), "CONNECT 14400/LAPM"), ("none", "er"))

    def test_no_text_is_unknown_never_none(self):
        for wrapper, saturn in ((answered("CONNECT 14400"), "CONNECT 14400"), ([], None), ([], ""),
                                (answered("+MCR: V32B", "CONNECT 14400") + stats("Rx Rate: 14400"), None)):
            r = lab_ec.read(wrapper, saturn)
            self.assertEqual((r["ec"], r["ec_on"], r["ec_from"], r["comp"]), ("unknown", None, None, "unknown"))

    def test_a_modem_that_answers_error_to_the_reporting_command_still_reads_the_connect(self):
        wrap = [dict(ev="answer_at", cmd="AT+ER=1", result="ERROR", lines=[]),
                dict(ev="answer_at", cmd="AT+DR=1", result="ERROR", lines=[]),
                dict(ev="answer_at", cmd="AT\\V1", result="OK", lines=[])] + answered("CONNECT 14400/LAPM")
        r = lab_ec.read(wrap, None)
        self.assertEqual(r["ec"], "lapm")
        self.assertEqual(r["report"], {"AT+ER=1": "ERROR", "AT+DR=1": "ERROR", "AT\\V1": "OK"})
        r = lab_ec.read([dict(ev="answer_at", cmd="AT+ER=1", result="ERROR", lines=[])] + answered("CONNECT 14400"),
                        None)
        self.assertEqual((r["ec"], r["report"]), ("unknown", {"AT+ER=1": "ERROR"}))

    def test_compression(self):
        for lines, want in ((["+DR: V42B", "CONNECT 14400"], "v42bis"), (["+DR: MNP5", "CONNECT 14400"], "mnp5"),
                            (["CONNECT 14400/LAPM/V42BIS"], "v42bis"), (["+DR: NONE", "CONNECT 14400"], "none"),
                            (["CONNECT 14400/LAPM"], "unknown")):
            self.assertEqual(lab_ec.read(answered(*lines), None)["comp"], want, lines)

    def test_a_real_connect_line_is_read_by_its_fields(self):
        """A DreamPi's modem (2026-12-22) ends its CONNECT in the line rate; the Saturn's is the fourth."""
        for line, ec, on, comp in (("CONNECT 57600/V32B/LAPM/V42B/14400", "lapm", True, "v42bis"),
                                   ("CONNECT 57600/V32B/LAPM/NONE/14400", "lapm", True, "none"),
                                   ("CONNECT 57600/V32B/NONE/14400", "none", False, "none"),
                                   ("CONNECT 14400/V32/LAPM/NONE/14400", "lapm", True, "none"),
                                   ("CONNECT 57600/V32B/LAPM/14400", "lapm", True, "unknown"),
                                   ("CONNECT 57600/V34/MNP4/MNP5/14400", "mnp", True, "mnp5"),
                                   ("CONNECT 57600/V32B/NONE/NONE/14400", "none", False, "none"),
                                   ("CONNECT 57600/V32B/14400", "unknown", None, "unknown")):
            for r in (lab_ec.read(answered(line), None), lab_ec.read([], line)):
                self.assertEqual((r["ec"], r["ec_on"], r["comp"]), (ec, on, comp), line)
            self.assertEqual((lab_ec.ec_kind(line), lab_ec.comp_kind(line) or "unknown"), ((ec, on), comp), line)

    def test_no_error_correction_means_no_compression(self):
        r = lab_ec.read(answered("+ER: NONE", "CONNECT 14400"), None)
        self.assertEqual((r["ec"], r["comp"]), ("none", "none"))
        r = lab_ec.read(answered("+ER: NONE", "+DR: V42B", "CONNECT 14400"), None)
        self.assertEqual(r["comp"], "v42bis")                       # what the modem did say is never overruled

    def test_the_mismatch_flag(self):
        self.assertTrue(lab_ec.mismatch(lab_ec.asked(["AT\\N0"]), True))
        self.assertTrue(lab_ec.mismatch(lab_ec.asked(["AT\\N1"]), True))
        self.assertTrue(lab_ec.mismatch(lab_ec.asked(["AT\\N4"]), False))
        self.assertFalse(lab_ec.mismatch(lab_ec.asked(["AT\\N0"]), False))
        self.assertIsNone(lab_ec.mismatch(lab_ec.asked(["AT\\N0"]), None))       # the call said nothing
        self.assertIsNone(lab_ec.mismatch(lab_ec.asked(["AT+MS=V32B"]), True))   # the row asked nothing
        self.assertIsNone(lab_ec.mismatch(lab_ec.asked(["AT\\N3"]), False))      # auto asks nothing
        self.assertTrue(lab_ec.mismatch(lab_ec.asked([], ec_knob=1), True))      # the Saturn's own ec knob


def dial_run(setup, meta, cmds, wrapper, connect, ec=0):
    step = types.SimpleNamespace(probe=lw.P_DIAL, name=setup, meta=dict(meta, setup=setup))
    return types.SimpleNamespace(step=step, result=dict(connect=connect), helper=dict(wrapper=wrapper),
                                 params=dict(cmds=cmds, ec=ec))


class Summary(unittest.TestCase):
    def rows(self, *runs):
        return lab_summary.connect_rows(types.SimpleNamespace(session=types.SimpleNamespace(history=list(runs))))

    def test_a_connect_row_carries_the_reading_beside_trained(self):
        wrap = answered("+MCR: V32B", "+ER: LAPM", "+DR: V42B", "CONNECT 14400/LAPM")
        row = self.rows(dial_run("a", dict(answer_at=["AT\\N0"]), [(1, "AT\\V1")], wrap, "CONNECT 14400"))[0]
        self.assertEqual((row["trained"], row["ec"], row["ec_on"], row["ec_from"], row["comp"]),
                         ("V32B", "lapm", True, "er", "v42bis"))
        self.assertEqual(row["ec_raw"]["er"], "+ER: LAPM")
        self.assertEqual((row["ec_asked"], row["ec_mismatch"]), (False, True))      # asked \N0, got LAPM

    def test_an_extended_connect_still_gives_the_rate_and_the_direct_check(self):
        for c, rate, ok in (("CONNECT 14400/LAPM/V42BIS", 14400, True), ("CONNECT 9600/REL", 9600, False)):
            row = self.rows(dial_run("a", dict(direct=14400), [], answered(c), c))[0]
            self.assertEqual((row["rate"], row["direct_matched"]), (rate, ok))

    def test_a_row_with_no_text_says_unknown_and_no_mismatch(self):
        row = self.rows(dial_run("a", dict(answer_at=["AT\\N0"]), [], answered("CONNECT 14400"), "CONNECT 14400"))[0]
        self.assertEqual((row["ec"], row["ec_on"], row["ec_mismatch"], row["ec_raw"]), ("unknown", None, None, {}))

    def test_a_row_that_asked_for_nothing_has_no_mismatch(self):
        row = self.rows(dial_run("a", dict(answer_at=[]), [], answered("CONNECT 14400/LAPM"), "CONNECT 14400"))[0]
        self.assertEqual((row["ec"], row["ec_asked"], row["ec_mismatch"]), ("lapm", None, None))


class Plans(unittest.TestCase):
    def test_every_row_of_both_plans_asks_the_answering_modem_and_the_saturn(self):
        for name in ("xband", "netlink"):
            steps = lab_matrix.plan(None, name, SES)
            dials = [s for s in steps[2:] if s.probe == lw.P_DIAL]
            self.assertTrue(dials)
            for d in dials:
                a = d.meta["answer_at"]
                self.assertEqual(a[:4], ["AT+MR=2", "AT+ER=1", "AT+DR=1", "AT\\V1"], d.name)
                self.assertEqual(len(a), len(set(a)), d.name)
                self.assertNotIn("AT\\V1", [c for _, c in d.params["cmds"]], d.name)     # never the Saturn's modem
                self.assertLessEqual(len(d.params["cmds"]), 16)
                self.assertFalse(any(lw.dial_refused(c) for _, c in d.params["cmds"]))
            direct = next(d for d in dials if d.meta["knob"] == "direct")
            self.assertEqual([c for f, c in direct.params["cmds"] if f == 1], ["AT\\N1"])
            self.assertEqual(direct.meta["answer_at"][-1], "AT\\N1")


class Damage(unittest.TestCase):
    def test_the_line_row_carries_both_sides_counts(self):
        res = dict(lost=3, resent=1, not_sent=0, up_packets=100, up_bytes=0, down_bytes=0, rtt256=dict(median=256))
        run = types.SimpleNamespace(
            step=types.SimpleNamespace(probe=lw.P_LINE, name="L"), outcome="ok", result=res,
            whole=dict(common=dict(start=(0, 0), end=(600, 0), bad=4, overruns=1, framing=2)),
            helper=dict(line=dict(bad_in=5, gaps=2)))
        row = lab_summary.line_rows(types.SimpleNamespace(session=types.SimpleNamespace(history=[run])))[0]
        self.assertEqual((row["lost"], row["resent"], row["sat_bad"], row["sat_uart_overruns"],
                          row["sat_uart_framing"], row["helper_bad"], row["helper_gaps"]), (3, 1, 4, 1, 2, 5, 2))

    def test_the_helper_counts_the_failed_checks_of_its_own_stream_for_the_step(self):
        parser = types.SimpleNamespace(bad=7)
        lab = types.SimpleNamespace(lt=types.SimpleNamespace(parser=parser), line_rtt_s=None)
        st = lab_stamps.Stamps(lab)
        run = types.SimpleNamespace(seq=1, params={}, helper={}, result={})
        st.prepare(run, None)
        parser.bad = 12
        st.on_result(run, None)
        self.assertEqual(run.helper["line"]["bad_in"], 5)
        st.prepare(run, None)
        lab.lt.parser = types.SimpleNamespace(bad=0)        # the parser was replaced mid-step: unknown, not negative
        st.on_result(run, None)
        self.assertIsNone(run.helper["line"]["bad_in"])


if __name__ == "__main__":
    unittest.main()
