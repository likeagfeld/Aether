"""hwread.py: one row a game start from the two helpers' logs. The fixtures are a real pair of logs of one session on
two Saturns (names and addresses replaced); every failing case is that pair with the one line changed."""
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import hwread as hr     # noqa: E402

SID = "216D4BA7"


def fixture(name):
    with io.open(os.path.join(HERE, "fixtures", name), encoding="utf-8") as f:
        return f.read().splitlines()


class Case(unittest.TestCase):
    def setUp(self):
        self.a, self.b = fixture("a.log"), fixture("b.log")

    def rows(self, a=None, b=None, **kw):
        return hr.pair(hr.Log(self.a if a is None else a, "A"), hr.Log(self.b if b is None else b, "B"), **kw)

    def one(self, a=None, b=None, **kw):
        rows = self.rows(a, b, **kw)
        self.assertEqual(len(rows), 1, rows)
        return rows[0]

    def sub(self, lines, pattern, repl, count=1):
        """The lines with the first `count` matches of pattern replaced; the test fails if there is none."""
        out, done = [], 0
        for line in lines:
            if done < count and re.search(pattern, line):
                line, done = re.sub(pattern, repl, line), done + 1
            out.append(line)
        self.assertEqual(done, count, pattern)
        return out

    def drop(self, lines, pattern):
        out = [x for x in lines if not re.search(pattern, x)]
        self.assertLess(len(out), len(lines), pattern)
        return out


class RealPair(Case):
    def test_the_real_session_is_one_passing_row_with_its_numbers(self):
        r = self.one()
        self.assertEqual((r["verdict"], r["sid"], r["title"], r["host"]), ("PASS", SID, "BURNING RANGERS", "A"))
        self.assertEqual((r["at"], r["seats"]), ("2026-12-22 12:42:57,909", 2))
        self.assertEqual((r["digests_equal"], r["digests_common"], r["digest_to"]), (21, 21, 12599))
        self.assertEqual((r["desyncs"], r["go_backs"], r["rx_errors"]), (0, [0, 0], [0, 0]))
        self.assertEqual((r["launch_s"], r["return_s"], r["runs"]), ([33.0, 35.9], [5.8, 34.5], [12907, 12913]))
        self.assertIn("bundles 0-12599 digest", r["evidence"])
        self.assertIsNone(r["why"])

    def test_start_to_go_is_each_helpers_own_told_to_load_line_to_its_go_line(self):
        r = self.one()
        self.assertEqual(r["start_go_s"], [39.7, 40.3])
        t = hr.text([dict(r, n=1)], ("A", "B"))
        self.assertIn("start to GO s", t.splitlines()[2])
        self.assertIn("39.7/40.3", t)

    def test_the_order_of_the_two_logs_does_not_change_the_verdict(self):
        r = hr.pair(hr.Log(self.b, "B"), hr.Log(self.a, "A"))[0]
        self.assertEqual((r["verdict"], r["host"], r["return_s"]), ("PASS", "A", [34.5, 5.8]))

    def test_the_helpers_own_plain_lines_read_the_same(self):
        def plain(lines):
            return [re.sub(r"^.*?(\d\d:\d\d:\d\d,\d{3}) sbhelper \w+ ", r"\1 ", x) for x in lines]
        self.assertFalse(any("sbhelper" in x for x in plain(self.a)))
        r = self.one(plain(self.a), plain(self.b))
        self.assertEqual((r["verdict"], r["digests_equal"], r["return_s"]), ("PASS", 21, [5.8, 34.5]))


class Fails(Case):
    def test_a_digest_that_differs_fails_with_the_first_bundle_count_that_differs(self):
        b = self.sub(self.b, r"(bundles 0-7199 digest )[0-9a-f]+", r"\g<1>00000000deadbeef")
        r = self.one(b=b)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("the pads differ: bundles 0-7199", r["why"])
        self.assertIn("equal up to bundle 6599", r["why"])
        self.assertEqual(r["digests_equal"], 11)
        self.assertIn("bundles 0-7199 digest 00000000deadbeef", r["evidence"])

    def test_the_hosts_differing_checks_fail_with_the_first_frame(self):
        a = self.sub(self.a, r"(lockstep %s ended .*)desyncs 0" % SID,
                     r"\g<1>desyncs 3 (first at frame 4410: {'run': 4404, 'sums': (1, 2)}); checks first differed: "
                     r"pads -, state 4410 (equal at 4400); hint differed 0 times")
        r = self.one(a=a)
        self.assertEqual((r["verdict"], r["desyncs"], r["first_differed"]), ("FAIL", 3, 4410))
        self.assertIn("3 checks differed, the first at frame 4410 (pads -, state 4410 (equal at 4400))", r["why"])
        self.assertIn("desyncs 3", r["evidence"])

    def test_a_console_that_does_not_come_back_fails(self):
        b = self.sub(self.b, r"keep-line: return: reattached after [\d.]+ s.*$",
                     "keep-line: return: no reattach after 90.0 s: hanging up (last byte from the Saturn 0.4 s after "
                     "the reset)")
        r = self.one(b=b)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("B's Saturn did not come back to the menu", r["why"])
        self.assertIn("no reattach after 90.0 s", r["evidence"])
        self.assertEqual(r["return_s"], [5.8, None])

    def test_a_return_missing_from_the_log_fails_rather_than_passing_on_silence(self):
        r = self.one(a=self.drop(self.drop(self.a, r"keep-line: return: reattached"), r"our Saturn is back from its game"))
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("A's return to the menu is not in the log", r["why"])

    def test_a_helper_with_no_kept_line_shows_its_return_by_its_saturn_being_back(self):
        """The emulator bench's helper: the launcher loads the lobby disc and a new call opens; no keep-line lines."""
        r = self.one(a=self.drop(self.a, r"keep-line"), b=self.drop(self.b, r"keep-line"))
        self.assertEqual((r["verdict"], r["return_s"], r["back_s"]), ("PASS", [None, None], [9.4, 38.1]))

    def test_the_time_from_the_games_end_to_the_saturn_back_at_the_menu_is_given(self):
        self.assertEqual(self.one()["back_s"], [9.4, 38.1])
        self.assertIn("9.4/38.1", hr.text(self.rows(), ("A", "B")))

    def test_a_call_lost_in_the_game_fails_with_its_line(self):
        i = next(n for n, x in enumerate(self.b) if "bundles 0-5999 digest" in x)
        lost = re.sub(r"sbhelper INFO .*$", "sbhelper INFO call 2 closed (carrier lost): aborted 0 bad_crc 0 bad_len 0 escapes 0 frames 9 "
                      "garbage 0", self.b[i])
        r = self.one(b=self.b[:i + 1] + [lost] + self.b[i + 1:])
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("B's call was lost in the game", r["why"])
        self.assertIn("carrier lost", r["evidence"])

    def test_a_saturn_silent_in_the_game_fails_with_the_helpers_line(self):
        i = next(n for n, x in enumerate(self.a) if "bundles 0-5999 digest" in x)
        for tail in ("the game ends for every seat", "we leave the game"):
            gone = re.sub(r"sbhelper INFO .*$", "sbhelper INFO lockstep %s: our Saturn silent 8.0 s at run 6012 (reset?); %s"
                          % (SID, tail), self.a[i])
            r = self.one(a=self.a[:i + 1] + [gone] + self.a[i + 1:])
            self.assertEqual(r["verdict"], "FAIL")
            self.assertIn("A's call was lost in the game", r["why"])
            self.assertIn("silent 8.0 s at run 6012", r["evidence"])

    def test_no_differing_check_count_from_the_host_fails_rather_than_passing_on_silence(self):
        a = self.sub(self.a, r"; desyncs \d+", "; checks 0", count=len([x for x in self.a if "; desyncs " in x]))
        r = self.one(a=a)
        self.assertEqual((r["verdict"], r["desyncs"]), ("FAIL", None))
        self.assertIn("the host's count of differing checks is not in the log", r["why"])
        r = self.one(a=self.sub(self.a, r"we are the host", "host a1a1a1a1"))     # a third helper hosts: never a PASS
        self.assertEqual(r["verdict"], "INPUTS")
        self.assertIn("the host's helper is neither of these two", r["why"])

    def test_a_session_only_one_helper_saw_fails(self):
        b = [x for x in self.b if SID not in x]
        r = self.one(b=b)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("B's helper has no session %s" % SID, r["why"])

    def test_no_go_fails(self):
        r = self.one(b=self.drop(self.b, r"our Saturn said GO"))
        self.assertIn("B's Saturn never said GO", r["why"])

    def test_too_few_runs_fail(self):
        r = self.one(min_runs=20000)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("played only 12907 runs", r["why"])

    def test_a_start_with_no_session_after_it_is_a_row_never_armed(self):
        i = next(n for n, x in enumerate(self.a) if re.search(r"room [0-9A-F]{8}: start ", x))
        m = re.search(r"room ([0-9A-F]{8}): start ([0-9A-F]{8}) (.+?): ", self.a[i])
        tail = self.a[-1]
        again = re.sub(r"sbhelper INFO .*$", "sbhelper INFO room %s: start %s %s: 2 playing, 0 watching" % m.groups(), tail)
        gone = re.sub(r"sbhelper INFO .*$", "sbhelper INFO keep-line: no reattach after 90.0 s: hanging up (last byte from "
                      "the Saturn 2.1 s after LOADING)", tail)
        rows = self.rows(a=self.a + [again, gone])
        self.assertEqual([r["verdict"] for r in rows], ["PASS", "FAIL"])
        self.assertIn("never armed", rows[1]["why"])
        self.assertIn("no reattach after 90.0 s", rows[1]["evidence"])
        self.assertEqual((rows[1]["n"], rows[1]["sid"], rows[1]["title"]), (2, None, "BURNING RANGERS"))


class ManySessions(Case):
    """A real session is some 44 starts in one log: the fixture pair again and again, later, with new session numbers."""

    def later(self, lines, k):
        def hour(m):
            return "%s%02d:" % (m.group(1), int(m.group(2)) + 2 * k)
        out = []
        for x in lines:
            x = re.sub(r"(\d{4}-\d\d-\d\d |Dec 22 )(\d\d):", hour, x)
            out.append(x.replace(SID, "%08X" % (int(SID, 16) + k)))
        return out

    def many(self, n):
        a, b = list(self.a), list(self.b)
        for k in range(1, n):
            a += self.later(self.a, k)
            b += self.later(self.b, k)
        return a, b

    def test_three_starts_of_a_game_are_three_rows_in_order(self):
        rows = self.rows(*self.many(3))
        self.assertEqual([(r["n"], r["verdict"], r["sid"]) for r in rows],
                         [(1, "PASS", SID), (2, "PASS", "216D4BA8"), (3, "PASS", "216D4BA9")])
        self.assertEqual([r["return_s"] for r in rows], [[5.8, 34.5]] * 3)
        self.assertEqual([r["launch_s"] for r in rows], [[33.0, 35.9]] * 3)
        self.assertEqual([r["digests_equal"] for r in rows], [21] * 3)

    def test_a_failure_in_the_second_start_fails_only_its_row(self):
        a, b = self.many(3)
        b = self.sub(b, r"(lockstep 216D4BA8: bundles 0-7199 digest )[0-9a-f]+", r"\g<1>00000000deadbeef")
        self.assertEqual([r["verdict"] for r in self.rows(a, b)], ["PASS", "FAIL", "PASS"])
        a, b = self.many(3)
        i = next(n for n, x in enumerate(b) if "keep-line: return: reattached" in x and " 14:" in x)
        b[i] = re.sub(r"keep-line: return: reattached.*$", "keep-line: return: no reattach after 90.0 s: hanging up", b[i])
        rows = self.rows(a, b)
        self.assertEqual([r["verdict"] for r in rows], ["PASS", "FAIL", "PASS"])
        self.assertEqual([r["return_s"][1] for r in rows], [34.5, None, 34.5])

    def test_a_start_never_armed_between_two_good_ones_is_its_own_row(self):
        a, b = self.many(2)
        i = next(n for n, x in enumerate(a) if "216D4BA8" in x)         # the second start's first line of its session
        j = max(n for n, x in enumerate(a[:i]) if re.search(r"room [0-9A-F]{8}: start [0-9A-F]{8} ", x))
        dead = re.sub(r" 14:", " 13:", a[j])
        gone = re.sub(r"sbhelper INFO .*$", "sbhelper INFO keep-line: no reattach after 90.0 s: hanging up", dead)
        k = next(n for n, x in enumerate(a) if " 14:" in x)
        rows = self.rows(a[:k] + [dead, gone] + a[k:], b)
        self.assertEqual([(r["verdict"], r["sid"]) for r in rows], [("PASS", SID), ("FAIL", None), ("PASS", "216D4BA8")])
        self.assertIn("never armed", rows[1]["why"])


class PerPlayer(Case):
    """A Per player game (the edge model): the helper's lines as a real session of 2026-12-18 wrote them."""

    def line(self, like, text):
        return re.sub(r"sbhelper INFO .*$", "sbhelper INFO " + text, like)

    def edge(self, lines, extra=()):
        i = next(n for n, x in enumerate(lines) if re.search(r"lockstep %s: seat \d of 2" % SID, x))
        say = ["lockstep %s: --sync edge: every helper decides its own seat's pads; no host bundles" % SID]
        after = ["lockstep %s: Per player: seat 1 starts at delay 12 (its last path 176 ms)" % SID,
                 "lockstep %s: Per player: seat 2 starts at delay 11 (its last path 174 ms)" % SID,
                 "lockstep %s: release stalled at frame 11 waiting on seat 2 (BRAVO) for 2.0 s" % SID,
                 "lockstep %s: --sync edge: seat 1's delay 12 -> 20 from frame 172 (its path 3774 ms)" % SID,
                 "lockstep %s: --sync edge: seat 2's delay 11 -> 20 from frame 172 (its path 3807 ms)" % SID,
                 "lockstep %s: --sync edge: seat 1's delay 20 -> 14 from frame 1031 (its path 171 ms)" % SID,
                 "lockstep %s: --sync edge: seat 2's delay 20 -> 13 from frame 1031 (its path 150 ms)" % SID]
        return lines[:i] + [self.line(lines[i], x) for x in say] + [lines[i]] + \
            [self.line(lines[i], x) for x in after + list(extra)] + lines[i + 1:]

    def test_a_per_player_game_is_never_a_pass_on_desyncs_0_it_says_inputs_equal(self):
        r = self.one(self.edge(self.a), self.edge(self.b))
        self.assertEqual((r["mode"], r["verdict"], r["desyncs"]), ("per player", "INPUTS", None))
        self.assertEqual(r["why"], "inputs equal (21 digests, to bundle 12599); game state not compared in a Per player "
                                   "game")
        out = hr.text(self.rows(self.edge(self.a), self.edge(self.b)), ("A", "B"))
        self.assertIn("not compared", out)
        self.assertNotIn("PASS", out.replace("0 PASS", ""))
        self.assertEqual(out.splitlines()[-1], "1 starts: 0 PASS, 1 INPUTS EQUAL (state not compared), 0 FAIL, 0 SHORT")

    def test_a_per_player_game_whose_digests_differ_fails(self):
        b = self.sub(self.edge(self.b), r"(bundles 0-7199 digest )[0-9a-f]+", r"\g<1>00000000deadbeef")
        r = self.one(self.edge(self.a), b)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("the pads differ: bundles 0-7199", r["why"])

    def test_a_per_player_game_with_no_digest_is_short(self):
        r = self.one(self.drop(self.edge(self.a), r"bundles 0-\d+ digest"), self.drop(self.edge(self.b), r"bundles 0-\d+ digest"))
        self.assertEqual(r["verdict"], "SHORT")

    def test_the_settled_delay_of_each_seat_and_the_stalled_releases_are_given(self):
        r = self.one(self.edge(self.a), self.edge(self.b))
        self.assertEqual(r["delay"], "P1 14, P2 13")
        self.assertEqual(r["delay_max"], 20)
        self.assertIn("A: 1 releases stalled", r["warn"])
        self.assertIn("P1 14, P2 13", hr.text([r], ("A", "B")))

    def test_an_adaptive_game_gives_its_last_delay_and_its_mode(self):
        r = self.one()
        self.assertEqual(r["mode"], "host-bundled")
        self.assertEqual(r["delay"], str(hr.Log(self.a, "A").sessions[SID]["stat"]["delay"]))

    def test_per_player_asked_and_the_host_bundled_instead_fails_with_the_helpers_reason(self):
        i = next(n for n, x in enumerate(self.a) if re.search(r"lockstep %s: seat \d of 2" % SID, x))
        off = self.line(self.a[i], "lockstep: room session %s Per player off (empty seat 2): the host bundles" % SID)
        r = self.one(a=self.a[:i] + [off] + self.a[i:])
        self.assertEqual((r["verdict"], r["mode"]), ("FAIL", "host-bundled"))
        self.assertIn("Per player was asked for and the host bundled instead (empty seat 2)", r["why"])
        self.assertIn("Per player off", r["evidence"])

    def test_the_drivers_asked_mode_fails_a_session_that_ran_in_another(self):
        asked = [{"ev": "start", "role": "host", "sid": SID.lower(), "start": 1, "ok": True, "mode": "edge"}]
        r = self.one(driver=asked)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("the plan asked for Per player and the game ran host-bundled", r["why"])
        r = self.one(self.edge(self.a), self.edge(self.b), driver=asked)
        self.assertEqual(r["verdict"], "INPUTS")
        asked[0]["mode"] = "adaptive"
        r = self.one(self.edge(self.a), self.edge(self.b), driver=asked)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("the plan asked for adaptive and the game ran Per player", r["why"])

    def test_the_two_logs_must_agree_on_the_mode(self):
        r = self.one(self.edge(self.a), self.b)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("the two helpers disagree on the mode", r["why"])


class Notes(Case):
    def test_go_backs_and_rx_errors_are_listed_and_do_not_fail(self):
        a = self.sub(self.a, r"(lockstep %s ended .*?)0 go-backs \(0 bundles resent\)(.*?)rx errors 0" % SID,
                     r"\g<1>4 go-backs (9 bundles resent)\g<2>rx errors 2")
        r = self.one(a=a)
        self.assertEqual((r["verdict"], r["go_backs"], r["rx_errors"]), ("PASS", [4, 0], [2, 0]))
        self.assertEqual(r["warn"], ["A: 4 go-backs", "A: 2 rx errors"])

    def test_a_session_too_short_for_a_digest_is_short_not_pass(self):
        r = self.one(self.drop(self.a, r"bundles 0-\d+ digest"), self.drop(self.b, r"bundles 0-\d+ digest"))
        self.assertEqual(r["verdict"], "SHORT")
        self.assertIn("equality was not shown", r["why"])

    def test_digests_only_one_log_has_are_not_counted_as_equal(self):
        r = self.one(b=self.drop(self.b, r"bundles 0-(1[0-9]{4}) digest"))
        self.assertEqual((r["verdict"], r["digests_common"], r["digest_to"]), ("PASS", 16, 9599))

    def test_the_drivers_start_numbers_are_joined_by_session_and_its_verdict_is_not_used(self):
        drv = [{"ev": "start", "role": "host", "sid": SID.lower(), "start": 3, "ok": True, "why": None, "presses": 7},
               {"ev": "start", "role": "guest", "sid": SID.lower(), "start": None, "ok": True}]
        b = self.sub(self.b, r"(bundles 0-7199 digest )[0-9a-f]+", r"\g<1>00000000deadbeef")
        r = self.one(b=b, driver=drv)
        self.assertEqual((r["verdict"], r["driver"]["start"], r["driver"]["ok"]), ("FAIL", 3, True))


class Seen(Case):
    def test_the_users_look_is_a_column_beside_the_logs_and_never_changes_the_logs_verdict(self):
        for answer in ("yes", "no", "not looked"):
            looks = [{"ev": "look", "sid": SID.lower(), "title": "x", "answer": answer}]
            r = self.one(looks=looks)
            self.assertEqual((r["verdict"], r["seen"]), ("PASS", answer))
            row = [x for x in hr.text([r], ("A", "B")).splitlines() if re.match(r"1  \S", x)][0]
            self.assertIn("  %s" % answer, row)
        self.assertIsNone(self.one()["seen"])
        out = hr.text(self.rows(looks=[{"ev": "look", "sid": SID.lower(), "answer": "no"}]), ("A", "B"))
        self.assertIn("in play, as seen on the TVs: 0 yes, 1 no, 0 not looked", out)


class Text(Case):
    def test_the_table_has_one_row_a_start_and_the_evidence_line(self):
        out = hr.text(self.rows(), ("A", "B")).splitlines()
        row = [x for x in out if re.match(r"1  \S", x)]
        self.assertEqual(len(row), 1)
        for part in ("BURNING RANGERS", SID, "PASS", "12907/12913", "21 of 21 equal (to bundle 12599)", "33.0/35.9",
                     "5.8/34.5"):
            self.assertIn(part, row[0])
        self.assertTrue(any("bundles 0-12599 digest" in x for x in out))
        self.assertEqual(out[-1], "1 starts: 1 PASS, 0 INPUTS EQUAL (state not compared), 0 FAIL, 0 SHORT")

    def test_the_command_exits_0_only_when_every_row_passes_and_writes_the_rows(self):
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "b.log")
            with io.open(bad, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(self.sub(self.b, r"(bundles 0-7199 digest )[0-9a-f]+", r"\g<1>00")) + "\n")
            js = os.path.join(d, "rows.json")
            exe = [sys.executable, os.path.join(os.path.dirname(HERE), "hwread.py")]
            good = subprocess.run(exe + [os.path.join(HERE, "fixtures", "a.log"), os.path.join(HERE, "fixtures", "b.log"),
                                         "--names", "A", "B", "--json", js], stdout=subprocess.PIPE)
            self.assertEqual(good.returncode, 0)
            with open(js) as f:
                self.assertEqual(json.load(f)[0]["verdict"], "PASS")
            fail = subprocess.run(exe + [os.path.join(HERE, "fixtures", "a.log"), bad], stdout=subprocess.PIPE)
            self.assertEqual(fail.returncode, 1)
            self.assertIn(b"FAIL", fail.stdout)
            empty = os.path.join(d, "empty.log")
            open(empty, "w").close()
            none = subprocess.run(exe + [os.path.join(HERE, "fixtures", "a.log"), empty], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE)
            self.assertEqual(none.returncode, 2)

    def test_the_fixtures_name_no_player_and_no_address(self):
        for name in ("a.log", "b.log"):
            text = "\n".join(fixture(name))
            self.assertNotRegex(text, r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")
            self.assertEqual(set(re.findall(r"^\w+ +\d+ [\d:]+ (\S+) ", text, re.M)), {"host"})
            self.assertEqual(set(re.findall(r"\b([A-Z0-9_]+)#\d+\(", text)) - {"ALFA", "BRAVO"}, set())


if __name__ == "__main__":
    unittest.main()


class ComparedChecks(PerPlayer):
    """A helper that says which checks it compared: "desyncs 0; checks compared: 2076 runs, seat 1 2076, seat 2 2076"
    or "desyncs unknown; checks compared: none". A row is PASS only when checks were compared and none differed."""

    def said(self, lines, text):
        return [re.sub(r"; desyncs \d+(?=; seats given up)", "; " + text, x) for x in lines]

    GOOD = "desyncs 0; checks compared: 2076 runs, seat 1 2076, seat 2 2076"
    NONE = "desyncs unknown; checks compared: none"

    def test_a_normal_game_with_compared_checks_and_none_differing_passes_and_shows_the_runs(self):
        r = self.one(self.said(self.a, self.GOOD), self.b)
        self.assertEqual((r["verdict"], r["desyncs"], r["compared"]), ("PASS", 0, 2076))
        self.assertIn("0 (2076 of 12913 runs compared)", hr.text([dict(r, n=1)], ("A", "B")))

    def test_a_normal_game_whose_checks_were_not_compared_is_inputs_equal_not_a_pass(self):
        r = self.one(self.said(self.a, self.NONE), self.b)
        self.assertEqual((r["verdict"], r["desyncs"]), ("INPUTS", None))
        self.assertIn("game state not compared (the helper compared no checks)", r["why"])

    def test_a_per_player_game_with_compared_checks_and_none_differing_passes(self):
        r = self.one(self.said(self.edge(self.a), self.GOOD), self.edge(self.b))
        self.assertEqual((r["mode"], r["verdict"], r["desyncs"], r["compared"]), ("per player", "PASS", 0, 2076))

    def test_a_per_player_game_takes_the_count_from_whichever_helper_compared(self):
        b = [re.sub(r"(rx errors \d+)$", r"\1; " + self.GOOD, x) for x in self.edge(self.b)]
        self.assertNotEqual(b, self.edge(self.b))
        r = self.one(self.said(self.edge(self.a), self.NONE), b)
        self.assertEqual((r["verdict"], r["compared"]), ("PASS", 2076))

    def test_a_per_player_game_that_says_unknown_stays_inputs_equal(self):
        r = self.one(self.said(self.edge(self.a), self.NONE), self.edge(self.b))
        self.assertEqual((r["mode"], r["verdict"]), ("per player", "INPUTS"))

    def test_differing_checks_fail_in_either_mode_with_the_new_wording(self):
        bad = ("desyncs 3 (first at frame 4012: {0: 17, 1: 18}); checks first differed: rng at frame 4012; "
               "checks compared: 2076 runs, seat 1 2076, seat 2 2076")
        for lines in (self.said(self.a, bad), self.said(self.edge(self.a), bad)):
            b = self.b if lines[0] == self.a[0] and "edge" not in "".join(lines) else self.edge(self.b)
            r = self.one(lines, b)
            self.assertEqual((r["verdict"], r["desyncs"], r["first_differed"]), ("FAIL", 3, 4012))
            self.assertIn("3 checks differed, the first at frame 4012", r["why"])


class Refused(Case):
    def test_a_per_player_start_refused_for_an_old_helper_is_its_own_row_not_a_failed_start(self):
        like = next(x for x in self.a if "room 6C51539D: start" in x)
        line = re.sub(r"room 6C51539D: start .*$", "room 6C51539D: the start is refused: BRAVO's helper is too old for "
                      "Per player: update it, or pick another delay choice", like).replace("12:42:18", "12:59:18")
        drv = [{"ev": "start", "role": "host", "sid": None, "title": "Virtua Fighter 2 (Per player)", "ok": False,
                "refused": True, "why": "the room did not start: BRAVO's helper is too old for Per player"}]
        rows = self.rows(self.a + [line], self.b, driver=drv)
        self.assertEqual([r["verdict"] for r in rows], ["PASS", "REFUSED"])
        r = rows[1]
        self.assertEqual((r["title"], r["host"]), ("Virtua Fighter 2 (Per player)", "A"))
        self.assertIn("too old for Per player", r["why"])
        out = hr.text(rows, ("A", "B"))
        self.assertIn("1 REFUSED (a helper too old for Per player)", out.splitlines()[-1])
        self.assertIn("1 FAIL".replace("1", "0"), out.splitlines()[-1])


class NewLines(Case):
    def test_a_helper_dropped_while_silent_fails_the_row_and_uncompared_checks_are_noted(self):
        b = self.sub(self.b, r"ended \(the host switches the game\)", "ended (dropped while our helper was silent)")
        like = next(x for x in self.a if "our Saturn said GO" in x)
        note = re.sub(r"lockstep %s: .*$" % SID, "lockstep %s: checks not compared: no checks from BRAVO (seat 2)" % SID,
                      like)
        i = self.a.index(like)
        r = self.one(self.a[:i + 1] + [note] + self.a[i + 1:], b)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("B's helper was dropped while it was silent", r["why"])
        self.assertIn("A: checks not compared: no checks from BRAVO (seat 2)", r["warn"])


class PerPlayerSeatEnd(PerPlayer):
    """A Per player seat's end line has no ", delay N" and says frame 0; it still ends the session."""

    def seat_end(self, lines):
        out = self.sub(lines, r"(ended \(the host switches the game\): frame )\d+, delay \d+;", r"\g<1>0;")
        return out

    def test_a_seats_end_line_without_a_delay_ends_its_session_and_the_call_closed_after_is_not_a_loss(self):
        b = self.seat_end(self.edge(self.b))
        i = next(n for n, x in enumerate(b) if "ended (the host switches the game)" in x)
        closed = self.line(b[i], "call 8 closed (hung up): 15.0 s, frames 6 garbage 54")
        r = self.one(self.edge(self.a), b[:i + 1] + [closed] + b[i + 1:])
        self.assertEqual((r["verdict"], r["runs"][1]), ("INPUTS", 12913), r["why"])

    def test_the_freeze_of_the_console_that_stays_is_printed_for_a_per_player_row(self):
        a = self.edge(self.a, extra=["lockstep %s: release stalled at frame 2649 waiting on seat 2 (BRAVO) for 2.0 s" % SID,
                                     "lockstep %s: --sync edge: seat 2 (BRAVO): its helper silent 3 s; an idle pad from frame "
                                     "2649" % SID])
        r = self.one(a, self.edge(self.b))
        self.assertEqual(r["leave_stall_s"], 3.0)
        t = hr.text([dict(r, n=1)], ("A", "B"))
        self.assertIn("stall at leave s", t.splitlines()[2])
        self.assertIn("the console that stayed stood still about 3 s when seat 2 left", t)

    def test_an_end_line_that_does_not_parse_still_ends_the_session(self):
        b = self.sub(self.b, r"(ended \(the host switches the game\)): .*$", r"\g<1>: something new")
        i = next(n for n, x in enumerate(b) if "ended (the host switches the game)" in x)
        closed = self.line(b[i], "call 8 closed (hung up): 15.0 s, frames 6 garbage 54")
        r = self.one(self.a, b[:i + 1] + [closed] + b[i + 1:])
        self.assertNotIn("lost", r["why"] or "")
        self.assertEqual(r["ended"], "the host switches the game")


class BothModes(ComparedChecks):
    def test_the_table_says_runs_compared_of_runs_played_and_sums_up_each_mode_and_each_game(self):
        r1 = self.one(self.said(self.a, self.GOOD), self.b)
        r2 = self.one(self.said(self.edge(self.a), self.GOOD), self.edge(self.b))
        out = hr.text([dict(r1, n=1), dict(r2, n=2, sid="00000002")], ("A", "B"))
        self.assertIn("0 (2076 of 12913 runs compared)", out)
        lines = out.splitlines()
        adaptive = next(x for x in lines if x.startswith("host-bundled: "))
        self.assertEqual(adaptive, "host-bundled: 1 starts, 1 PASS, 0 INPUTS EQUAL, 0 FAIL, 0 SHORT; differing checks 0; "
                         "checks compared in 1 of 1; start to GO 39.7 to 40.3 s; delay 5; stall at leave -")
        per = next(x for x in lines if x.startswith("per player: "))
        self.assertIn("1 starts, 1 PASS", per)
        self.assertIn("delay P1 14, P2 13", per)
        game = next(x for x in lines if x.startswith("BURNING RANGERS: "))
        self.assertEqual(game, "BURNING RANGERS: per player PASS, 2076 of 12913 compared, GO 40.3 s | "
                         "host-bundled PASS, 2076 of 12913 compared, GO 40.3 s")


class SessionEnd(PerPlayer):
    """What the end of the real session needs: the delay's history per seat, the household path, the silence at a
    start, and rows for games whose host is neither of our two helpers."""

    def with_path(self, lines, path, seat_line=True):
        i = next(n for n, x in enumerate(lines) if re.search(r"lockstep %s: (seat \d of 2|--sync edge: every)" % SID, x))
        link = self.line(lines[i], "household link to BRAVO#1(65e34d24 addr:20012) over %s" % path)
        out = lines[:i] + [link] + lines[i:]
        if seat_line:
            out = [x + "; household link BRAVO %s" % path if re.search(r"lockstep %s: seat \d of 2" % SID, x) else x
                   for x in out]
        return out

    def test_the_delay_of_each_seat_is_told_first_most_last_with_the_frames_from_the_helpers_own_lines(self):
        r = self.one(self.edge(self.a), self.edge(self.b))
        self.assertEqual(r["delay_hist"], {1: [(None, 12), (172, 20), (1031, 14)], 2: [(None, 11), (172, 20), (1031, 13)]})
        t = hr.text([dict(r, n=1)], ("A", "B"))
        self.assertIn("P1 12/20/14, P2 11/20/13 (first/most/last)", t)
        self.assertIn("1 BURNING RANGERS note: delay changes: P1 12 -> 20 at frame 172, 20 -> 14 at frame 1031; "
                      "P2 11 -> 20 at frame 172, 20 -> 13 at frame 1031", t)

    def test_the_household_path_is_a_column_from_the_sessions_own_line_or_the_last_link_line(self):
        r = self.one(self.with_path(self.a, "public"), self.b)
        self.assertEqual(r["path"], "public")
        r = self.one(self.with_path(self.a, "lan", seat_line=False), self.b)
        self.assertEqual(r["path"], "lan")
        self.assertEqual(self.one()["path"], None)
        t = hr.text([dict(r, n=1)], ("A", "B"))
        self.assertIn("path", t.splitlines()[2])

    def test_home_path_rows_and_internet_path_rows_of_a_game_are_summed_side_by_side(self):
        r1 = dict(self.one(self.with_path(self.a, "lan"), self.b), n=1)
        r2 = dict(self.one(self.with_path(self.a, "public"), self.b), n=2, sid="00000002")
        line = next(x for x in hr.text([r1, r2], ("A", "B")).splitlines() if x.startswith("paths, BURNING RANGERS"))
        self.assertEqual(line, "paths, BURNING RANGERS host-bundled: home PASS, GO 40.3 s, delay 5 | internet PASS, GO "
                               "40.3 s, delay 5")

    def test_the_silence_before_the_first_step_is_noted_and_does_not_fail_the_row(self):
        like = next(x for x in self.a if "our Saturn said GO" in x)
        note = self.line(like, "lockstep %s: our Saturn (seat 1) silent 3.0 s; last packet: run 0, a step; bundles to "
                               "it: next 7" % SID)
        i = self.a.index(like)
        r = self.one(self.a[:i + 1] + [note] + self.a[i + 1:], self.b)
        self.assertEqual(r["verdict"], "PASS")
        self.assertIn("A: its Saturn was silent 3.0 s before its first step (run 0)", r["warn"])

    def test_a_game_hosted_by_a_third_helper_gets_a_row_from_our_two_seats_and_is_not_failed_for_the_missing_host(self):
        a = [re.sub(r"seat 1 of 2(.*); we are the host", r"seat 3 of 4\1; host c3c3c3c3", x) for x in self.a]
        a = [re.sub(r"; desyncs \d+; seats given up.*$", "", x) for x in a]
        b = [x.replace("seat 2 of 2", "seat 4 of 4") for x in self.b]
        self.assertNotEqual((a, b), (self.a, self.b))
        r = self.one(a, b)
        self.assertEqual((r["verdict"], r["host"]), ("INPUTS", None), r["why"])
        self.assertIn("the host's helper is neither of these two", r["why"])


class SeatsOfOthers(ComparedChecks):
    def test_what_the_host_compared_per_seat_and_did_not_is_printed_for_every_seat(self):
        said = ("desyncs 0; checks compared: 500 runs, seat 1 500, seat 2 498, seat 3 500; not compared: seat 4 (none "
                "from GUEST4 since run 1996)")
        r = self.one(self.said(self.a, said), self.b)
        self.assertEqual(r["verdict"], "PASS")
        self.assertIn("checks compared: 500 runs, seat 1 500, seat 2 498, seat 3 500; not compared: seat 4 (none from "
                      "GUEST4 since run 1996)", r["warn"])


class DelayFromTheFirstChange(PerPlayer):
    def test_without_a_starts_at_line_the_first_delay_is_the_one_before_the_first_change(self):
        a = [x for x in self.edge(self.a) if "starts at delay" not in x]
        r = self.one(a, self.edge(self.b))
        self.assertEqual(r["delay_hist"][1][:2], [(None, 12), (172, 20)])
