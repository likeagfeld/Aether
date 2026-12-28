"""Guardian Heroes on the rig."""

from .common import PAD_BITS

GAMES = {
    "gh": dict(dir="guardian-heroes", hook_base=0x06003320, mailbox=0x06003FF8, boot=("a", "start"), save=0x002FC000),
}

GH_MOVIE = 400                  # the intro movie's runs: seat 2 skips it at run 100; at this run both end it (SYNC)


def gh_bits(run, seat):
    """Guardian Heroes, every seat by run from the intro movie (rig/gh6.py's story timings after it): seat 2 skips the
    movie (START), seat 1 takes the title (START) and STORY MODE (A), seat 2 joins at player select (START, right, A),
    seat 1 picks (A); C through the dialogue, then both walk and attack."""
    if run <= GH_MOVIE:
        return 0xFFFF if run == GH_MOVIE else 0x0800 if seat and 100 <= run < 104 else 0
    run -= GH_MOVIE + 1
    hit = lambda at: at <= run < at + 4      # noqa: E731
    if not seat:
        if hit(180):
            return 0x0800
        if hit(330) or hit(1070):
            return 0x0400
    elif hit(930):
        return 0x0800
    elif hit(990):
        return 0x8000
    elif hit(1030):
        return 0x0400
    if run < 2270:
        return 0
    if run < 3770:
        return 0x0200 if run % 30 < 2 else 0
    d = (0x8000, 0x2000, 0x8000, 0x1000, 0x4000)[(run // 40 + seat) % 5]
    return d | ((0x0400, 0x0100, 0x0200)[(run // 60) % 3] if run % 20 < 3 else 0)


def gh_local(run):
    v = gh_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b and v != 0xFFFF]


def gh_bot(frame, seat=1):
    return gh_bits(frame, seat)


# Guardian Heroes: NOTES.md's replay values: the RNG state, the step count and the globals, low RAM.
GH_LOGIC = ((0x0601D6A0, 0x0601D6A4), (0x0601D6B8, 0x0601DFC0), (0x00200000, 0x00300000))
SCRIPTED_ONLY = {"gh": (gh_local, gh_bot)}
LOGIC = {"gh": (GH_LOGIC, ())}
