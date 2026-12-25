#!/usr/bin/env python3
"""Each hook's own backup RAM code, built (build/hook.elf) and run on the host (hooksave.py): what reaches the console's
own files, as host and as guest.

  /usr/bin/python3 -m unittest -v test_hook_saves      (after the games' build.sh; a game with no build is skipped)

SAVES_ONLY=game[,game] takes those only; HOOK_BUILDS=DIR takes DIR/<game>/hook.elf and hook.sym in place of build/."""

import os
import unittest

import hooksave
import sh2cpu

ONLY = [g for g in os.environ.get("SAVES_ONLY", "").split(",") if g]
BUILDS = os.environ.get("HOOK_BUILDS")
GAMES = [g for g in sorted(hooksave.DISCS) if not ONLY or g in ONLY]
# The games whose shared save outlasts the call.
KEPT = ("blast-chamber", "burning-rangers", "guardian-heroes", "megamix", "radiant-silvergun", "death-tank",
        "winter-heat", "decathlete", "fighting-vipers", "battle-garegga", "dodonpachi", "guardian-force")


def pattern(n, k):
    return bytes((i * k + k) & 0xFF for i in range(n))


def each(games):
    """A test method for each game, so each is reported by name."""
    def wrap(f):
        f.games = [g for g in games if g in GAMES]
        return f
    return wrap


def per_game(cls):
    for name, f in list(vars(cls).items()):
        for g in getattr(f, "games", ()):
            def run(self, f=f, g=g):
                f(self, self.console(g))
            setattr(cls, "%s__%s" % (name, g.replace("-", "_")), run)
        if hasattr(f, "games"):
            delattr(cls, name)
    return cls


@per_game
class HookSaves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = sh2cpu.library()
        if cls.lib is None:
            raise unittest.SkipTest("no host cc")

    def console(self, game):
        build = os.path.join(BUILDS or hooksave.PATCHES, game, "" if BUILDS else "build")
        if not os.path.exists(os.path.join(build, "hook.elf")):
            self.skipTest("no build")
        k = hooksave.Console(self.lib, game, build)
        k.host, k.mine, k.new = (pattern(k.max, n) for n in (7, 3, 5))      # the host's save, this console's, a later one
        if game not in hooksave.PATCHED:
            k.find_seats()
        return k

    def session(self, k, save, own):
        k.stage_directly(save, own) if k.game in hooksave.PATCHED else k.boot(2, save, own)

    @each(hooksave.DISCS)
    def test_a_host_that_may_not_write_plays_with_no_save_and_keeps_its_file(self, k):
        """The switchboard's block for a host whose file it could not read: length 0, own 0 (bupraw_own)."""
        k.files = {k.name: k.mine}
        self.session(k, b"", 0)
        if k.game != "legend-of-oasis":
            self.assertEqual(k.read()[0], 5)
        for data in (k.host, k.new):
            self.assertEqual(k.write(data), 0)
        self.assertEqual((k.writes, k.files), ([], {k.name: k.mine}))

    @each(KEPT)
    def test_a_guest_keeps_its_own_file_when_the_call_drops(self, k):
        k.files = {k.name: k.mine}
        k.boot(2, k.host, 0)
        told = k.read(), k.stat(), k.call(hooksave.SETDATE, hooksave.NAME)
        k.drop()
        k.init()
        after = k.stat(), k.call(hooksave.SETDATE, hooksave.NAME)
        answer = k.write(k.new)
        self.assertEqual((k.files, k.writes), ({k.name: k.mine}, []))      # first: what the player loses
        self.assertEqual((answer, told[0], after), (0, (0, k.host), told[1:]))
        self.assertIn(k.read(), ((0, k.new), (5, bytes(k.max))))    # 5: its data went after the boot's Read

    @each(KEPT)
    def test_the_host_writes_its_own_file_when_the_call_drops(self, k):
        k.files = {k.name: k.host}
        k.boot(2, k.host, 1)
        self.assertEqual(k.read(), (0, k.host))
        k.drop()
        self.assertEqual(k.write(k.new), 0)
        self.assertEqual((k.writes, k.files), ([(0, k.name)], {k.name: k.new}))

    @each(KEPT)
    def test_a_delete_reaches_no_file_of_the_consoles_own(self, k):
        """Guest or host, in the session and after the call: the game then finds no save, and the host's file stays until
        the game writes the next one over it. A file kept can still be deleted later; one deleted is gone."""
        for own, start in ((0, k.mine), (1, k.host)):
            for dropped in (False, True):
                k.files, k.writes = {k.name: start}, []
                k.boot(2, k.host, own)
                k.read()
                if dropped:
                    k.drop()
                    k.init()
                answer = k.delete()
                self.assertEqual((k.files, k.writes), ({k.name: start}, []), (own, dropped))
                self.assertEqual((answer, k.read()[0]), (0, 5), (own, dropped))
                self.assertEqual(k.write(k.new), 0)
                self.assertEqual(k.files, {k.name: k.new if own else start}, (own, dropped))

    @each(KEPT)
    def test_a_cartridge_is_not_there_in_a_session_and_its_file_stays(self, k):
        """This console's cartridge holds a save of its own under the same name: with no session it answers."""
        cart = pattern(k.max, 11)
        k.cart, k.files = {k.name: cart}, {k.name: k.mine}
        k.boot(0)
        self.assertEqual(k.read(dev=1), (0, cart))
        for own in (0, 1):
            k.files, k.writes = {k.name: k.mine}, []
            k.boot(2, k.host, own)
            for dropped in (False, True):
                if dropped:
                    k.drop()
                    k.init()
                answers = k.read(dev=1)[0], k.write(k.new, dev=1), k.delete(dev=1)
                self.assertEqual((k.cart, k.files, k.writes), ({k.name: cart}, {k.name: k.mine}, []), (own, dropped))
                self.assertEqual(answers, (1, 1, 1), (own, dropped))
            self.assertEqual(k.read(), (0, k.host), own)

    @each(KEPT)
    def test_a_host_with_no_save_gets_its_fresh_one_and_every_later_one(self, k):
        """The boot's fresh save, what the game does next with it, a later save, the call lost, one more; a guest's
        console gets none of them."""
        for own in (1, 0):
            k.files, k.writes = {}, []
            k.boot(2, b"", own)
            self.assertEqual(k.read()[0], 5)
            self.assertEqual(k.write(k.host), 0)
            self.assertEqual(k.files, {k.name: k.host} if own else {})
            if k.game in ("radiant-silvergun", "battle-garegga"):   # they keep no copy to read back, and never read one
                self.assertEqual(k.call(hooksave.VERIFY, 0, hooksave.NAME, hooksave.BUF), 0)
            else:
                self.assertEqual(k.read(), (0, k.host))
            for later in (k.new, k.mine):
                self.assertEqual(k.write(later), 0)
                self.assertEqual(k.files, {k.name: later} if own else {}, own)
                k.drop()

    @each(KEPT)
    def test_a_read_of_another_device_or_name_changes_nothing(self, k):
        """Before the game's good Read the save is still there after one; after it the host still writes its file."""
        others = (dict(dev=1), dict(name=b"ANOTHER"), dict(dev=1, name=b"ANOTHER"))
        for other in others:
            k.files, k.writes = {k.name: k.host}, []
            k.boot(2, k.host, 1)
            self.assertNotEqual(k.read(**other)[0], 0, other)
            self.assertEqual(k.read(), (0, k.host), other)
            self.assertNotEqual(k.read(**other)[0], 0, other)
            self.assertEqual(k.write(k.new), 0, other)
            self.assertEqual((k.writes, k.files), ([(0, k.name)], {k.name: k.new}), other)

    @each(("radiant-silvergun", "battle-garegga"))
    def test_with_no_save_nothing_is_written_where_the_game_loads(self, k):
        """The data's home is the game's after the boot: a host that starts with no save has none there."""
        k.boot(2, b"", 1)
        self.assertEqual(k.read()[0], 5)
        k.cpu.put(k.stage, bytes(k.max + 44))
        self.assertEqual(k.write(k.new), 0)
        self.assertEqual((k.files, k.cpu.get(k.stage, k.max + 44)), ({k.name: k.new}, bytes(k.max + 44)))

    @each(KEPT)
    def test_no_read_that_fails_ends_in_a_write_over_the_hosts_file(self, k):
        """What a game does when it cannot read its save: Delete, then Write of its defaults."""
        k.files = {k.name: k.host}
        k.boot(2, k.host, 1)
        k.read()
        k.drop()
        if k.read()[0]:
            k.delete()
            k.write(k.new)
            self.assertEqual((k.writes, k.files), ([], {k.name: k.host}))

    @each(KEPT)
    def test_with_no_session_the_save_is_the_consoles_own(self, k):
        """And nothing of an earlier session is taken for one: a warm reset leaves its block in RAM, where the
        switchboard staged it and at its home."""
        for before in (False, True):
            k.files = {k.name: k.host}
            if before:
                k.boot(2, k.host, 0)
                block = b"SAV1" + len(k.host).to_bytes(2, "big") + b"\0\0" + hooksave.bupdir(k.name, k.max) + k.host
                k.cpu.put(k.stage, block)
                k.cpu.put(k.home, block[:44])
            k.files, k.writes = {k.name: k.mine}, []
            k.boot(0)
            self.assertEqual(k.read(), (0, k.mine), before)
            self.assertEqual(k.call(hooksave.SETDATE, hooksave.NAME), 0x777, before)
            self.assertEqual(k.write(k.new), 0)
            self.assertEqual((k.writes, k.files), ([(0, k.name)], {k.name: k.new}), before)


if __name__ == "__main__":
    unittest.main()
