"""Simulated consoles for the hardware-session tools' tests: two (or more) real helpers (sbhelper's Links, Rooms,
Lockstep, Helper and Companion) on the helper tests' simulated internet and clock, each with a Saturn that behaves as
a Satiator console does: it loads the disc a room's start names, says GO, runs the game a run at a time, is reset by
its hook when the helper says so, and comes back to the menu. Python 3.7+."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.normpath(os.path.join(HERE, "..", "..", "..", "helper"))
for p in (HELPER, os.path.join(HELPER, "tests"), os.path.join(HERE, "..")):
    if p not in sys.path:
        sys.path.insert(0, p)

import test_rooms               # noqa: E402
import test_switch              # noqa: E402

sb = test_switch.sb
LEAD = test_switch.LEAD
MENU_TITLE = "AETHER"


class Console:
    """One Saturn behind helper l. load_s: a start's LOADING to its disc's HELLO; back_s: a reset to the menu's HELLO;
    fps: lockstep runs a second. dead: it never comes back after its next reset (a hung console)."""

    def __init__(self, test, l, load_s=3.0, back_s=4.0, fps=20.0):
        self.t, self.l, self.load_s, self.back_s, self.fps = test, l, load_s, back_s, fps
        self.out = bytearray()
        self.log = bytearray()             # everything the helper sent this console in its games
        l.ls = sb.Lockstep(l)
        l.ls.deliver = self._deliver
        l.hook_reset = lambda game: True
        l.leave_to_room = lambda: False
        l.debug_remote = True
        self.state, self.until, self.game, self.run, self.acc = "menu", 0.0, 0, 0, 0.0
        self.pads = []                  # (run, pad word our pad read): what the game's own pad gave, all zero here
        self.dead = self.no_load = False
        self.resets = 0
        self.menu()

    def _deliver(self, data):
        self.out.extend(data)
        self.log.extend(data)
        return True

    def menu(self):
        self.state, self.game = "menu", 0
        self.l.set_local(game=0, title=MENU_TITLE, where=sb.W_SWITCHBOARD)
        self.l.set_present(True)
        if self.l.returning:            # the menu's first POLL on its new call (sbhelper's T_POLL)
            self.l.set_returning(False)

    def step(self, dt):
        l, now = self.l, self.t.clock.t
        if self.state == "menu":
            want = getattr(l, "want", 0)
            if want and not self.no_load:
                self.state, self.until, self.game = "loading", now + self.load_s, want
                l.set_present(False)
        elif self.state == "loading" and now >= self.until:
            l.set_present(True)
            l.set_local(game=self.game, where=sb.W_SWITCHBOARD, title=self.t.titles.get(self.game, "GAME"))
            self.state = "disc"
        elif self.state == "disc":
            if l.ls.pending and l.ls.go(self.game):
                self.state, self.run, self.acc = "game", 0, 0.0
                del self.out[:]
            elif not getattr(l, "want", 0) and l.ls.sid is None and now >= self.until + 30:
                self.menu()             # a start that was cancelled: its switchboard goes back to the menu
        elif self.state == "game":
            if sb.ls_reset() in bytes(self.out):
                del self.out[:]
                self.resets += 1
                self.state, self.until = "reset", now + self.back_s
                l.set_present(False)
                return
            if not l.ls.active:
                return
            self.acc += dt * self.fps
            while self.acc >= 1.0 and l.ls.active:
                self.acc -= 1.0
                l.ls.from_saturn(sb.ls_up(self.run, 0, 0, width=l.ls.width, v2=True, lead=LEAD))
                self.run += 1
        elif self.state == "reset" and now >= self.until and not self.dead:
            self.menu()


class Sim(test_rooms.Rooms):
    """The fixture: self.pair() gives two helpers with consoles; self.spin(secs, tickers) moves time."""
    titles = test_switch.GAMES

    def pair(self, names=("ALFA", "BRAVO"), **kw):
        ls = self.group(*names, games=dict(self.titles))
        self.cons = {l.name: Console(self, l, **kw) for l in ls}
        self.comp = {}
        for l in ls:
            pf = os.path.join(self.dir, l.name + ".txt")
            with open(pf, "w") as f:
                f.write(l.name + "\n")
            h = sb.Helper(pf, links=l, clock=self.clock)
            h.client_games = dict(self.titles)
            self.comp[l.name] = sb.Companion(h)
        self.advance(1.0)
        return ls

    def spin(self, secs, tickers=(), dt=0.25, until=None):
        end = self.clock.t + secs
        while self.clock.t < end:
            self.step(dt)
            for c in self.cons.values():
                c.step(dt)
            for t in tickers:
                t()
            if until is not None and until():
                return True
        return until is None
