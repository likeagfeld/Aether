"""patches/common/hookroom.py: the sectors behind HOOK.BIN that a WiFi adapter's file goes into."""
import unittest
from types import SimpleNamespace

import test_disclayout  # patches/common's place, for the next two
import hookroom
from disclayout import USER


class HookRoom(test_disclayout.Case):
    def laid_out(self, adapter):
        d, hook = self.disc(), b"HOOK" * 1000
        d.cut()
        hookroom.leave(SimpleNamespace(adapter=adapter), d, hook)
        d.lay_out(self.blobs, "GAME", "GAMEINF", "GIP.BIN", self.ip, 1, "A GAME", extra=[("HOOK.BIN", hook)])
        return d

    def test_room_behind_the_hook_that_no_record_names(self):
        plain, d = self.laid_out(False), self.laid_out(True)
        self.assertEqual(d.names(), plain.names())
        at = d.record("HOOK.BIN")[2]
        self.assertEqual((at, plain.record("0")[2], d.record("0")[2]), (plain.record("HOOK.BIN")[2], at + 2, at + 4))
        self.assertFalse(any(d.t1.extent(at + 2, 2 * USER)))
        self.assertEqual(d.t1.extent(at, 4000), b"HOOK" * 1000)


if __name__ == "__main__":
    unittest.main()
