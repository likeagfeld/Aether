"""Winter Heat on the rig."""

from .common import PAD_BITS

GAMES = {
    "wh": dict(dir="winter-heat", hook_base=0x06003640, mailbox=0x06003FF8, boot=(), mk="mkwh.py", mb=0x06003E00,
               save=0x002FC000),
}

WH_PERIOD = 2400


def wh_bits(run, seat):
    """Winter Heat, every seat by run (2-byte pad): seat 1 takes the title (START) and 11 EVENT HEAT (A); the others
    join at character select with START; then everyone mashes A (the events' run and push), a few seats at their own
    pace, holds still for 60 runs in every 600 (a start waits for no buttons), and taps B now and then (jump, tuck)."""
    if run < 400:
        if not seat and run in (60, 61, 62, 63, 260, 261, 262, 263):
            return 0x0800 if run < 200 else 0x0400
        if seat and run in range(330 + 8 * seat, 334 + 8 * seat):
            return 0x0800
        return 0
    k = (run + 13 * seat) % 600
    if k < 60:
        return 0
    return (0x0400 if (run // (1 + seat % 2)) % 2 else 0) | (0x0100 if k % 97 < 2 else 0)


def wh_local(run):
    v = wh_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def wh_bot(frame, seat=1):
    return wh_bits(frame, seat)


# Winter Heat: the game's data and bss, the overlay region and the heap above it, low RAM, slRandom. WH_NOISE is each
# console's own timing: the sound channel tables the sequencer fills from the sound CPU's status and its count of
# busy retries, GFS's work area.
WH_LOGIC = ((0x06052000, 0x060C0000), (0x00200000, 0x00300000), (0x060FFF3C, 0x060FFF40))
WH_NOISE = ((0x06062C80, 0x06062CF8), (0x0606BAC8, 0x0606C900))

SCRIPTS = {"wh": (wh_local, wh_bot)}
LOGIC = {"wh": (WH_LOGIC, WH_NOISE)}
