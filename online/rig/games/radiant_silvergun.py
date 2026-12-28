"""Radiant Silvergun on the rig."""

from .common import PAD_BITS

GAMES = {
    "rsg": dict(dir="radiant-silvergun", hook_base=0x06002E40, mailbox=0x06002FF8, boot=(), mk="mkrsg.py",
                save=0x002FC000),
}

RSG_GO = 900                    # Radiant Silvergun: by this run after the lockstep starts (GAME.BIN's logos) the title is up
RSG_JOIN = 2900                 # Saturn mode's Stage 3 is playing by this run

RSG_MENU = None               # seat 1's presses by run (--rsg-arcade: ARCADE mode and a coin, L), then RSG_ARC_JOIN
RSG_ARC_MENU = dict([(900, 0x0800), (960, 0x2000), (1000, 0x2000), (1040, 0x0400)] +
                    [(1200 + 30 * k, 0x1000) for k in range(4)] +
                    [(1330, 0x0400), (1400, 0x8000), (1450, 0x0100), (1500, 0x0800), (1650, 0x0800), (1720, 0x0008),
                     (1780, 0x0800), (1830, 0x0400)])
RSG_ARC_JOIN = 3800


def rsg_stage_menu(k):
    """--rsg-stage K: seat 1's presses by run to OPTION+'s Stage Select, RIGHT K times (3, 2, 4, 5, 6), GAME START."""
    m = [(900, 0x0800), (960, 0x2000), (1000, 0x2000), (1040, 0x0400)] + [(1200 + 30 * i, 0x1000) for i in range(5)]
    m += [(1360, 0x0400)] + [(1420 + 40 * i, 0x8000) for i in range(k)]
    t = 1420 + 40 * k
    return dict(m + [(t + 20, 0x0100), (t + 80, 0x0800), (t + 230, 0x0800), (t + 300, 0x0400)])


RSG_MOVIE_NOISE = ((0x00240000, 0x002B0000), (0x0601AE5C, 0x0601AE60))    # the movie decoder's buffers, CD status
RSG_ATTRACT = None             # --rsg-attract: (skip, sync, end) runs, the title idles into the attract movie first


def rsg_bits(run, seat):
    """Radiant Silvergun, every seat by run (2-byte pad): seat 1 takes the title (START) and GAME START (A); seat 2
    joins the stage with START; then both weave and fire A, B and C in turn (each its own weapon). --rsg-attract: the
    title idles into the attract movie, seat 2 skips it with START and, a console, ends its movie at a fixed run
    (LS_PAD_SYNC until the old script resumes, RSG_ATTRACT's end runs later). --rsg-arcade:
    OPTION's GAME CONFIG to ARCADE, a coin and START, seat 2 a coin and START at RSG_ARC_JOIN."""
    if RSG_ATTRACT:
        skip, sync, end = RSG_ATTRACT
        if run < end:
            return 0x0800 if seat and skip <= run < skip + 4 else 0xFFFF if seat and run >= sync else 0
        run -= end - RSG_GO + 100
    if RSG_MENU:
        if run < RSG_ARC_JOIN - 100:
            return next((v for r, v in RSG_MENU.items() if not seat and r <= run < r + 4), 0)
        if seat and run in range(RSG_ARC_JOIN, RSG_ARC_JOIN + 4):
            return 0x0008 if RSG_MENU is RSG_ARC_MENU else 0
        if seat and run in range(RSG_ARC_JOIN + 40, RSG_ARC_JOIN + 44):
            return 0x0800
        run -= RSG_ARC_JOIN - RSG_JOIN
    if run < RSG_JOIN - 100:
        return 0x0800 if not seat and run in range(RSG_GO, RSG_GO + 4) else \
            0x0400 if not seat and run in range(RSG_GO + 150, RSG_GO + 154) else 0
    if seat and run in range(RSG_JOIN, RSG_JOIN + 4):
        return 0x0800
    if run < RSG_JOIN + 60:
        return 0
    d = (0x8000, 0x1000, 0x4000, 0x2000, 0, 0x9000, 0x6000)[((run + 53 * seat) // 40) % 7]
    return d | (0x0400, 0x0100, 0x0200, 0x0400)[((run + 97 * seat) // 300) % 4]


def rsg_local(run):
    v = rsg_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def rsg_bot(frame, seat=1):
    return rsg_bits(frame, seat)


def rsg_lives(h):
    """Both ships' lives held at 2 (a stage's play, not a game over), poked at a held step on every console alike."""
    for a in (0x06076AB6, 0x06076AB7):
        if h.s.peek(a, 1)[0] == 1:
            h.s.poke(a, b"\x02")


# Radiant Silvergun: 0BIOS and everything above it, low RAM, SGL's work. RSG_NOISE is each console's own timing: the
# vblank count and the main loop's copy of it, the play-time stamps (0BIOS 0x0600B402-), the stack, SGL's field work,
# the staged save (its own flag is per seat; dead after BACK_CHK's Read), the BIOS's BUP work (only the host writes),
# GFS's last CD status and position (0x06010014), SGL's SMPC command queue indices (its SMPC interrupt).
RSG_LOGIC = ((0x06003000, 0x06100000), (0x00200000, 0x00300000))
RSG_NOISE = ((0x06003C40, 0x06004000), (0x0601AE18, 0x0601AE1C), (0x0601AE40, 0x0601AE58), (0x0601D560, 0x0601D564), (0x0601D920, 0x0601D9A0), (0x060162F4, 0x06016300), (0x06018410, 0x06018414), (0x06076714, 0x0607693C), (0x0601CDD0, 0x0601CDD4), (0x0601D54C, 0x0601D550), (0x06041988, 0x0604198C),
             (0x06041994, 0x06041998), (0x060FE000, 0x060FFC00), (0x060FFC20, 0x060FFC24), (0x060FFC34, 0x060FFC38), (0x060FFCB0, 0x060FFCD0), (0x060C0000, 0x060FE000),
             (0x002FC000, 0x002FC778), (0x060B9000, 0x060C0000), (0x06042264, 0x0604226C), (0x060FFF90, 0x060FFFA0))

SCRIPTS = {"rsg": (rsg_local, rsg_bot)}
LOGIC = {"rsg": (RSG_LOGIC, RSG_NOISE)}
HELD_FIX = {"rsg": rsg_lives}
