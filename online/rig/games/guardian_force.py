"""Guardian Force on the rig."""

from .common import PAD_BITS

GAMES = {
    "gf": dict(dir="guardian-force", hook_base=0x06003310, mailbox=0x06003FF8, boot=("start",), mk="mkgf.py",
               save=0x002FC000),
}

GF_PERIOD = 1800


def gf_bits(run, seat):
    """Guardian Force, both seats by run (2-byte pad): seat 1 presses Start at the title twice, seat 2 joins with Start
    once the stage runs, and both again every period (a continue or a new game); between, each tank moves its own way,
    fires (A, every other run), turns its turret (B, held a while) and bombs (C) now and then."""
    k = run % GF_PERIOD
    if not seat and (k in range(200, 204) or k in range(400, 404)) or seat and k in range(700, 704):
        return 0x0800
    if k < 600:
        return 0
    d = (0x1000, 0x8000, 0, 0x2000, 0x4000, 0)[((run + 97 * seat) // (20 + 7 * seat)) % 6]
    return d | (0x0400 if (run + seat) & 1 else 0) | (0x0100 if (k + 90 * seat) % 300 < 40 else 0) | \
        (0x0200 if (k + 50 * seat) % 500 < 2 else 0)


def gf_local(run):
    v = gf_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def gf_bot(frame, seat=1):
    return gf_bits(frame, seat)


# Guardian Force: both players and the options in 0.BIN's shared block, the kernel's data and bss (the generator, the
# pads, the frame count), the overlay and its bss. GF_NOISE is each console's own timing: the vblank count, dropped
# frames and the frame-ready flags, the character stream's ring state, the BGM request flags the sound loader clears.
# The heaps (low RAM, 0x060B8000-) are left out until the bench names their writers (the stream's ring is in one).
GF_LOGIC = ((0x06004000, 0x06004300), (0x06044000, 0x06064000), (0x06064000, 0x060B8000))
GF_NOISE = ((0x0604AEA8, 0x0604AEB8), (0x060498E8, 0x060498EC), (0x06058580, 0x060585A8), (0x0604ABB0, 0x0604ABC0))

SCRIPTS = {"gf": (gf_local, gf_bot)}
LOGIC = {"gf": (GF_LOGIC, GF_NOISE)}
