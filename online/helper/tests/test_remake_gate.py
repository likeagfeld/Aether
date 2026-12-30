"""The remake onto our own boot chain updates everything already installed by itself (the user, 2026-12-18): only the
patched discs are made again. One test per item of the gate (the order is item 5; item 1's feed half is
test_aether_feed's test_an_older_card_manager_makes_none_of_our_own_boot_chains_discs, its Card Manager half
AetherFeedTests; item 4 is the service's test_an_r11_install_moves_to_the_channel)."""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ONLINE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ONLINE, "helper"))
sys.path.insert(0, os.path.join(ONLINE, "service"))
sys.path.insert(0, os.path.join(ONLINE, "tools"))
sys.path.insert(0, HERE)
import test_games  # noqa: E402
import aether_service as svc  # noqa: E402
import mkonline  # noqa: E402
import test_rooms  # noqa: E402

sb = test_games.sb                  # SBHELPER_UNDER_TEST's (prove_fail) or the tree's

# What every installed menu and switchboard announces (online/sbc.h SB_VERSION, the same since 0.3 beta 5) and what an
# installed service (aether_service.py, which never updates itself) checks a new helper against.
RELEASED_SATURN_VERSION = 5
RELEASED_SERVICE = {"AETHER_SATURN_VERSION": 5, "AETHER_HELPER_MIN": 7, "AETHER_COMPAT": 1}


def helper_bytes():
    with open(test_games.SUT, "rb") as f:
        return f.read()


class InstalledHelpersTakeTheUpdate(unittest.TestCase):
    """Item 3: a service installed before the remake swaps in the remake's helper (it refuses one that raises
    MIN_SATURN_VERSION or LOBBY_SATURN_VERSION past the menus', or changes AETHER_COMPAT)."""

    def test_the_versions_are_not_raised_past_the_released_menus(self):
        self.assertLessEqual(sb.MIN_SATURN_VERSION, RELEASED_SATURN_VERSION)
        self.assertLessEqual(sb.LOBBY_SATURN_VERSION, RELEASED_SATURN_VERSION)
        with open(os.path.join(ONLINE, "sbc.h")) as f:
            self.assertIn("#define SB_VERSION     6", f.read())    # this release's menu (the helper: 5)

    def test_an_installed_service_accepts_this_helper(self):
        for k, v in RELEASED_SERVICE.items():
            self.assertEqual(getattr(svc, k), v, k)        # this service's rule is the installed ones'
        self.assertIsNone(svc.incompatible(helper_bytes()))

    def test_the_check_refuses_a_raised_version(self):      # the test above can fail
        raised = helper_bytes().replace(b"\nLOBBY_SATURN_VERSION = %d" % sb.LOBBY_SATURN_VERSION,
                                        b"\nLOBBY_SATURN_VERSION = %d" % (RELEASED_SATURN_VERSION + 1))
        self.assertIn("LOBBY_SATURN_VERSION", svc.incompatible(raised))


class OldMenusKeepTheirRoomScreen(test_rooms.Rooms):
    """Item 2: a menu that announces today's version (Beta 5/6's) gets today's ROOM page byte for byte: rows of index,
    seat, flags, request and name; the head; the tail. A later field (lobby-status' state byte) goes only to a client
    that announces a newer version."""

    def test_a_released_menu_reads_the_room_page_it_always_did(self):
        a, b = self.group("A", "B")
        a.rooms.create()
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "B joined")
        r = a.rooms.room()
        rows = a.rooms.screen._room_rows()
        self.assertEqual(len(rows), 2)
        for row, (name, seat) in zip(rows, (("A", 0), ("B", 1))):
            self.assertEqual(len(row), 4 + 1 + len(name))
            self.assertEqual(row[1], seat)
            self.assertEqual(row[4:], bytes([len(name)]) + name.encode())
        head = a.rooms.screen._room_head()
        self.assertEqual(len(head), struct.calcsize(">BBIBBBB"))
        self.assertEqual(struct.unpack(">BBIBBBB", head)[3], len(r.seats))
        tail = a.rooms.screen._room_tail()
        news = tail[2:]
        self.assertEqual(len(tail), 2 + 1 + 1 + news[1] + 2)
        body = a.rooms.screen.room_body(0)
        self.assertEqual(body, bytes([body[0]]) + head + bytes([2, 0, 2]) + b"".join(rows) + tail)


class OldDiscsStillMeet(unittest.TestCase):
    """Item 5's first step (helpers before the feed): the remake's helper lists every lockstep disc's id from before as
    well as the new one, so a room of old copies still plays while players remake their discs."""

    def test_old_and_new_ids_are_both_listed(self):
        for d, new in mkonline.MATCH_IDS.items():
            self.assertEqual(sb.ROOM_GAME_IDS[int(new, 16)], mkonline.TITLES[d], d)
            olds = [i for k, i in mkonline.RETIRED_IDS.items() if k.split()[0] == d and "relay" not in k]
            self.assertTrue(olds or d in mkonline.FIRST_IDS, d)
            for o in olds:
                self.assertEqual(sb.ROOM_GAME_IDS[int(o, 16)], mkonline.TITLES[d], d)


if __name__ == "__main__":
    unittest.main()
