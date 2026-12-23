"""hwlook.py: the PC's "look at both TVs now" prompt, on scripted page states. It only reads; it never acts."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hwlook   # noqa: E402

GAMES = [{"id": "AAAA0001", "title": "Saturn Bomberman", "table": "bm"},
         {"id": "AAAA0002", "title": "Guardian Heroes"}]
PLAY = {"bm": 400}


def state(sid=None, runs=0, game="aaaa0001", host=True):
    if sid is None:
        return {"health": None, "room": {"game": game}}
    return {"health": {"kind": "lockstep", "sid": sid, "started": True, "you_host": host, "you": {"runs": runs}},
            "room": {"game": game}}


class Box:
    def __init__(self, keys=()):
        self.t, self.states, self.said, self.beeps, self.recs, self.keys = 0.0, [], [], 0, [], list(keys)

    def looker(self, **kw):
        return hwlook.Looker(lambda: self.next(), GAMES, PLAY, self.recs.append, say=self.said.append,
                             beep=self.beep, key=self.key, clock=lambda: self.t, **kw)

    def next(self):
        s = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        if isinstance(s, Exception):
            raise s
        return s

    def beep(self):
        self.beeps += 1

    def key(self):
        return self.keys.pop(0) if self.keys and self.keys[0][0] <= self.t else None

    def run(self, lk, secs, dt=1.0):
        for _ in range(int(secs / dt)):
            got = self.key()
            lk.tick(got[1] if got else None)
            self.t += dt


class Look(unittest.TestCase):
    def test_the_prompt_comes_once_when_the_runs_pass_play_from_with_the_title_and_a_sound(self):
        b = Box()
        b.states = [state(), state("0a0b0c0d", 100), state("0a0b0c0d", 399), state("0a0b0c0d", 460),
                    state("0a0b0c0d", 900)]
        lk = b.looker(settle_runs=30, answer_s=25)
        b.run(lk, 3)
        self.assertEqual((b.said, b.beeps), ([], 0))            # not before play_from + the settle runs
        b.run(lk, 3)
        self.assertEqual(b.beeps, 1)
        self.assertEqual(b.said, ["Saturn Bomberman: look at both TVs now: is a match or stage running? y/n"])
        b.run(lk, 10)
        self.assertEqual(b.beeps, 1)

    def test_y_and_n_are_taken_as_one_key_and_written_with_the_session(self):
        for key, answer in (("y", "yes"), ("N", "no")):
            b = Box(keys=[(4.0, key)])
            b.states = [state("0a0b0c0d", 500)]
            lk = b.looker(settle_runs=30, answer_s=25)
            b.run(lk, 8)
            self.assertEqual([(r["sid"], r["title"], r["answer"]) for r in b.recs],
                             [("0a0b0c0d", "Saturn Bomberman", answer)])
            self.assertIn("Saturn Bomberman: %s" % answer, b.said[-1])

    def test_no_answer_in_time_is_not_looked_and_nothing_waits_for_it(self):
        b = Box()
        b.states = [state("0a0b0c0d", 500)]
        lk = b.looker(settle_runs=30, answer_s=25)
        b.run(lk, 24)
        self.assertEqual(b.recs, [])
        b.run(lk, 3)
        self.assertEqual([r["answer"] for r in b.recs], ["not looked"])
        b.keys = [(b.t, "y")]
        b.run(lk, 3)                                            # a late key does not change it
        self.assertEqual([r["answer"] for r in b.recs], ["not looked"])

    def test_a_game_that_ends_before_an_answer_is_not_looked_at_once(self):
        b = Box()
        b.states = [state("0a0b0c0d", 500), state("0a0b0c0d", 520), state()]
        lk = b.looker(settle_runs=30, answer_s=25)
        b.run(lk, 5)
        self.assertEqual([r["answer"] for r in b.recs], ["not looked"])
        self.assertIn("ended before an answer", b.recs[0]["note"])

    def test_a_game_without_a_table_and_a_guests_page_ask_nothing(self):
        b = Box()
        b.states = [state("0a0b0c0d", 5000, game="aaaa0002")]
        b.run(b.looker(), 5)
        b2 = Box()
        b2.states = [state("0a0b0c0d", 5000, host=False)]
        b2.run(b2.looker(), 5)
        self.assertEqual((b.said, b.recs, b2.said, b2.recs), ([], [], [], []))

    def test_each_session_is_asked_about_once_and_the_next_one_again(self):
        b = Box(keys=[(1.0, "y"), (6.0, "n")])
        b.states = [state("0a0b0c0d", 500)] * 3 + [state()] + [state("11112222", 500)] * 6
        lk = b.looker(settle_runs=30, answer_s=25)
        b.run(lk, 12)
        self.assertEqual([(r["sid"], r["answer"]) for r in b.recs], [("0a0b0c0d", "yes"), ("11112222", "no")])
        self.assertEqual(b.beeps, 2)

    def test_a_page_that_does_not_answer_is_waited_out_and_never_stops_the_prompt(self):
        b = Box(keys=[(6.0, "y")])
        b.states = [OSError("down"), OSError("down"), ValueError("bad"), state("0a0b0c0d", 500)]
        lk = b.looker(settle_runs=30, answer_s=25)
        b.run(lk, 9)
        self.assertEqual([r["answer"] for r in b.recs], ["yes"])

    def test_the_looker_has_no_way_to_act_on_a_helper(self):
        src = open(hwlook.__file__, encoding="utf-8").read()
        for word in ("/api/do", "X-Switchboard", "method=\"POST\"", "ctl"):
            self.assertNotIn(word, src.split('"""', 2)[2], word)

    def test_the_order_of_a_plan_puts_the_games_with_looks_together(self):
        games = [{"id": "1", "title": "a"}, {"id": "2", "title": "b", "table": "x"}, {"id": "3", "title": "c"},
                 {"id": "4", "title": "d", "table": "y"}, {"id": "5", "title": "gate", "stop_on_fail": True}]
        self.assertEqual([g["title"] for g in hwlook.looks_first(games)], ["gate", "b", "d", "a", "c"])


if __name__ == "__main__":
    unittest.main()


class LaunchLook(unittest.TestCase):
    """A game with no table yet gets, when asked for, a look at whether the disc's own screen is up on both TVs."""

    def test_off_by_default_a_game_without_a_table_gets_no_prompt(self):
        b = Box()
        b.states = [state("0a0b0c0d", 5000, game="aaaa0002")]
        b.run(b.looker(), 5)
        self.assertEqual(b.said, [])

    def test_with_launch_runs_it_asks_about_the_games_own_screen_and_never_calls_it_play(self):
        b = Box(keys=[(4, "y")])
        b.states = [state("0a0b0c0d", 100, game="aaaa0002"), state("0a0b0c0d", 700, game="aaaa0002")]
        b.run(b.looker(launch_runs=600), 8)
        self.assertEqual(b.said[0], "Guardian Heroes: look at both TVs now: is the game's own screen (logo, title, "
                         "demo or menu) on both? y/n")
        self.assertEqual(b.beeps, 1)
        self.assertEqual(b.recs[0]["answer"], "launch seen")
        b = Box(keys=[(4, "n")])
        b.states = [state("0a0b0c0d", 700, game="aaaa0002")]
        b.run(b.looker(launch_runs=600), 8)
        self.assertEqual(b.recs[0]["answer"], "launch NOT seen")

    def test_a_game_with_a_table_keeps_its_play_question(self):
        b = Box()
        b.states = [state("0a0b0c0d", 700)]
        b.run(b.looker(launch_runs=600), 3)
        self.assertIn("is a match or stage running", b.said[0])

    def test_the_launch_look_comes_once_a_game_however_often_it_starts(self):
        b = Box()
        b.states = [state("0a0b0c0d", 700, game="aaaa0002")]
        lk = b.looker(launch_runs=600, answer_s=3)
        b.run(lk, 6)
        b.states = [state("0a0b0c0e", 700, game="aaaa0002")]
        b.run(lk, 6)
        self.assertEqual(b.beeps, 1)


class Alerts(unittest.TestCase):
    """The look window also shouts when a game stands still, and when the host waits alone in its room."""

    def test_a_game_whose_run_number_stands_still_is_said_once_with_a_sound(self):
        b = Box()
        b.states = [state("0a0b0c0d", 7, game="aaaa0002")]
        lk = b.looker()
        b.run(lk, 25)
        self.assertEqual(b.said, [])
        b.run(lk, 40)
        self.assertEqual(b.said, ["Guardian Heroes STANDS STILL at run 7 for 30 s: look at both TVs (a pad, a disc or a "
                                  "console may need you)"])
        self.assertEqual(b.beeps, 1)
        self.assertEqual(b.recs[0]["ev"], "alert")

    def test_a_game_that_moves_is_not_called_still(self):
        b = Box()
        b.states = [state("0a0b0c0d", 100 + 60 * k, game="aaaa0002") for k in range(80)]
        b.run(b.looker(), 70)
        self.assertEqual(b.said, [])

    def test_a_host_alone_in_its_room_for_a_minute_is_said(self):
        b = Box()
        alone = {"health": None, "room": {"game": "aaaa0002", "i_host": True, "seats": [
            {"name": "ALFA", "status": "In the room", "seat": 1}, {"seat": 2}, {"seat": 3}]}}
        b.states = [alone]
        lk = b.looker()
        b.run(lk, 50)
        self.assertEqual(b.said, [])
        b.run(lk, 30)
        self.assertEqual(b.said, ["ALFA waits ALONE in its room for 60 s: is the other Saturn at its menu and online?"])
        b.run(lk, 100)
        self.assertEqual(len(b.said), 1)

    def test_a_room_short_of_the_members_a_start_needs_is_said_with_who_is_there(self):
        b = Box()
        b.states = [{"health": None, "room": {"game": "aaaa0002", "i_host": True, "seats": [
            {"name": "ALFA", "status": "In the room", "seat": 1}, {"name": "BRAVO", "status": "In the room", "seat": 2},
            {"seat": 3}]}}]
        lk = hwlook.Looker(lambda: b.next(), GAMES + [{"id": "AAAA0003", "members": 4}], PLAY, b.recs.append,
                           say=b.said.append, beep=b.beep, key=b.key, clock=lambda: b.t)
        b.run(lk, 70)
        self.assertEqual(b.said, ["2 of 4 members are in ALFA's room (ALFA, BRAVO): the others must join before the "
                                  "start"])
