"""Battle Garegga on the rig."""

from .common import PAD_BITS

GAMES = {
    "bgg": dict(dir="battle-garegga", hook_base=0x06003200, mailbox=0x06003FF8, boot=("start",), mk="mkbgg.py",
                save=0x002FC000),      # hook_base: the image; the body runs from 0x002FE000
}

BGG_PERIOD = 1800


def bgg_bits(run, seat):
    """Battle Garegga, both seats by run (2-byte pad): seat 1 Start at the title, Start on GAME START, A on a plane;
    seat 2 joins with Start and picks with A; both again every period (a continue or a new game); between, each ship
    moves its own way, fires (A, every other run) and bombs (B) now and then."""
    k = run % BGG_PERIOD
    if not seat and (k in range(200, 204) or k in range(400, 404)) or seat and k in range(650, 654):
        return 0x0800
    if not seat and k in range(600, 604) or seat and k in range(800, 804):
        return 0x0400
    if k < 900:
        return 0
    d = (0x1000, 0x8000, 0, 0x2000, 0x4000, 0)[((run + 97 * seat) // (20 + 7 * seat)) % 6]
    return d | (0x0400 if (run + seat) & 1 else 0) | (0x0100 if (k + 50 * seat) % 400 < 2 else 0)


def bgg_local(run):
    v = bgg_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def bgg_bot(frame, seat=1):
    return bgg_bits(frame, seat)


# Battle Garegga: the 68000 register file and arcade work RAM, the shell's variables (the random pool among them) and
# the save image. BGG_NOISE is each console's own timing: the SCU mask copy and DMA-end flags, the vblank wait's armed
# flag and spin count, GFS's work area, the CD-DA step's countdowns and the VDP1 mode copies.
BGG_LOGIC = ((0x060A7FE0, 0x060C0000), (0x0601A840, 0x0601AF10), (0x060C6000, 0x060C74D0))
BGG_NOISE = ((0x0601A844, 0x0601A850), (0x0601A878, 0x0601A87C), (0x0601A884, 0x0601A888), (0x060AF000, 0x060AF900),
             (0x0601A9D4, 0x0601A9F0))

SCRIPTS = {"bgg": (bgg_local, bgg_bot)}
LOGIC = {"bgg": (BGG_LOGIC, BGG_NOISE)}
