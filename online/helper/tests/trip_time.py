"""The time a console that Aether's menu started reads why it goes home and where to, before its LOAD of the menu."""

import struct

import test_lobby

sb = test_lobby.sb


def over(test, *helpers, secs=6.0):
    """The simulated internet and these helpers go on that long. The first of them."""
    for _ in range(int(secs / 0.25)):
        test.step()
        for h in helpers:
            h.tick()
    return helpers[0]


def went_home(test, l):
    """Whether l's helper (l.h, on l.call) has told its Saturn to load the menu, which it takes."""
    over(test, l.h)
    t, _, body = sb.Decoder().feed(l.h.handle(l.call, sb.T_POLL, 7, b"\0\0"))[0]
    l.h.handle(l.call, sb.T_LOADING, 8, struct.pack(">IB", sb.LOBBY_PICK, 0))
    return t == sb.T_LOAD and body[:5] == struct.pack(">IB", sb.LOBBY_PICK, sb.LOAD_RETURN)
