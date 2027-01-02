"""Consoles that Aether's menu started, each with its own helper, for the tests of the way back to that menu: they POLL as the
menu and a game's disc do, take every LOAD, and boot."""

import os
import struct

import test_rooms

sb = test_rooms.sb
BM = test_rooms.BM
MENU = test_rooms.HangUp.MENU
DISC = 0x5F | sb.CAP_ROOMS | sb.CAP_MENU_RETURN
BACK = struct.pack(">IB", sb.LOBBY_PICK, sb.LOAD_RETURN)


class Console:
    """One Saturn: on the menu (at 0) or on a game's disc, polling twice a second; a LOAD boots what it names BOOT_S later."""
    BOOT_S = 14.0

    def __init__(self, test, links, menu_caps=MENU, disc_caps=DISC):
        self.t, self.l, self.menu_caps, self.disc_caps = test, links, menu_caps, disc_caps
        path = os.path.join(test.dir, links.name + ".txt")
        with open(path, "w") as f:
            f.write(links.name + "\n")
        self.h = sb.Helper(path, links=links, shelf=sb.GameShelf(folders=[]), clock=test.clock)
        self.boots = None                   # (when, game)
        self.next_poll = 0.0
        self.plays = False                  # it answers START with GO, and is in the game
        self.takes, self.loads = True, []   # False: it reads LOAD and does nothing; every (game, the last lines read) it was told
        self.lacks = ()                     # games on its list whose disc its card cannot load
        self.news = []                      # what its screen has shown, in order
        self.menu_lost = False              # its menu does not load: the same disc calls again
        self.up(0)

    def ask(self, ftype, body=b""):
        return sb.Decoder().feed(self.h.handle(self.call, ftype, 7, body))[0][0::2]

    def up(self, game):
        self.game, self.boots = game, None
        self.call = self.h.new_call()
        title = b"SATURN BOMBERMAN" if game else b"AETHER"
        caps = self.disc_caps if game else self.menu_caps
        t, _ = self.ask(sb.T_HELLO, bytes([5]) + struct.pack(">II", caps, game) + bytes([len(title)]) + title)
        assert t == sb.T_WELCOME, t
        if not game:
            self.h.our_games.from_saturn = {test_rooms.DH: "DIE HARD ARCADE", BM: "SATURN BOMBERMAN"}
        self.h.set_presence(True)

    def off(self):
        self.h.call_ended(self.call)
        self.h.set_presence(False)

    def load(self, game):
        self.loads.append((game, self.news[-2:]))
        if not self.takes:
            return
        if game in self.lacks:
            return self.ask(sb.T_LOADING, struct.pack(">IB", game, sb.LD_FAILED))
        self.ask(sb.T_LOADING, struct.pack(">IB", game, 0))
        self.ask(sb.T_BYE, bytes([sb.BYE_KEEP]))
        self.off()
        to = 0 if game == sb.LOBBY_PICK else game
        self.boots = self.t.clock() + self.BOOT_S, self.game if self.menu_lost and not to else to

    def step(self):
        now = self.t.clock()
        self.h.tick()
        if self.boots:
            if now >= self.boots[0]:
                self.up(self.boots[1])
            return
        if now < self.next_poll:
            return
        self.next_poll = now + 0.5
        t, body = self.ask(sb.T_POLL, b"\0\0")
        if t == sb.T_LOAD:
            self.load(struct.unpack(">I", body[:4])[0])
        elif t == sb.T_START and self.plays:
            self.ask(sb.T_GO, b"\0" + struct.pack(">I", self.game))
            self.next_poll = float("inf")
        elif t == sb.T_STATE:
            self.ask(sb.T_ROOM_Q, b"\0")
            page = self.l.rooms.screen
            runs = page._room_tail()[0] != sb.PH_IDLE or page._room_head()[1] & sb.RF_PLAYING
            said = "" if runs else self.l.news.now(short=True)[1]       # as panel.c's lite_news: a start or a game comes first
            if said and said != (self.news or [""])[-1]:
                self.news.append(said)
        self.last = t


class MenuConsoles(test_rooms.Rooms):
    bm_room = test_rooms.StartFlow.bm_room

    def setUp(self):
        super().setUp()
        self.consoles = []

    def room(self, *names, **k):
        ls = self.bm_room(*names)
        self.consoles = [Console(self, l, **k) for l in ls]
        for l in ls:                            # each menu's list is read anew
            l._info_all()
            for p in l.peers.values():
                p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        return self.consoles

    def step(self, dt=0.25, skip=()):
        super().step(dt, skip)
        for c in self.consoles:
            c.step()

    def started(self, *names, **k):
        """Every console is on the game's disc, its start still loading: none has taken its START."""
        cs = self.room(*names, **k)
        cs[0].l.rooms.host_start.press()
        return cs

    def do(self, c, op, a=0, b=0):
        return c.ask(sb.T_ROOM_DO, struct.pack(">BBI", op, a, b))
