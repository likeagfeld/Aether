#!/usr/bin/env python3
"""A Saturn on its way back from a game that is off the line RETURN_SAY_S (switched off, or its calls fail): starts go on
without it, its room and seat are held LOAD_HOLD_S as before.
/usr/bin/python3 -m unittest -v test_late_return"""

import unittest

import test_rooms

sb = test_rooms.sb


class LateReturn(test_rooms.Rooms):
    room3 = test_rooms.Grace.room3
    off, on = staticmethod(test_rooms.Grace.off), staticmethod(test_rooms.Grace.on)

    def left_its_game(self, l):
        l.presence.set_returning(True)
        self.off(l)

    def test_80_s_after_the_game_a_start_still_counts_it_in(self):
        a, b, c = self.room3()
        self.left_its_game(b)
        self.advance(80.0)
        self.assertEqual(self.row(a, "B")[0][0], sb.W_RETURNING)
        self.assertNotIn("reconnecting", a.news.now()[1])
        self.assertEqual(a.rooms.host_start.press(), (0, 3))
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, b.hid, c.hid])

    def test_95_s_after_it_a_start_leaves_it_out_and_the_room_is_told(self):
        a, b, c = self.room3()
        self.left_its_game(b)
        self.advance(sb.RETURN_SAY_S + 2)
        self.assertEqual((a.news.now()[1], c.news.now()[1]), ("B is reconnecting...", "B is reconnecting..."))
        self.advance(3.0)
        self.assertEqual(self.row(a, "B")[0][0], sb.W_OFFLINE)
        self.assertEqual(a.rooms.host_start.press(), (0, 2))
        r = a.rooms.room()
        self.assertEqual((r.start["plays"], r.start["watchers"]), ([a.hid, None, c.hid], []))
        self.assertNotIn(b.hid, a.rooms.start_loading.missing(r))
        self.assertEqual(self.seats(a)[:3], ["A", "B", "C"])

    def test_back_after_150_s_it_has_its_seat_and_is_in_the_next_start(self):
        a, b, c = self.room3()
        self.left_its_game(b)
        self.advance(150.0)
        self.on(b)
        b.presence.set_returning(False)
        self.advance(1.0)
        self.assertEqual((a.news.now()[1], c.news.now()[1]), ("B is back", "B is back"))
        self.assertEqual((b.rooms.mine, self.seats(a)[:3]), (a.rooms.mine, ["A", "B", "C"]))
        self.assertEqual(a.rooms.host_start.press(), (0, 3))
        self.assertEqual(a.rooms.room().start["plays"], [a.hid, b.hid, c.hid])

    def test_never_back_its_seat_goes_after_240_s_and_not_before(self):
        a, b, c = self.room3()
        self.left_its_game(b)
        self.advance(sb.LOAD_HOLD_S - 5)
        self.assertIn(b.hid, a.rooms.room().members)
        self.advance(10.0)
        self.assertNotIn(b.hid, a.rooms.room().members)


if __name__ == "__main__":
    unittest.main()
