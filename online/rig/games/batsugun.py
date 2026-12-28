"""Batsugun on the rig."""

from .common import PAD_BITS

GAMES = {
    "bats": dict(dir="batsugun", hook_base=0x06003200, mailbox=0x06003FF8, boot=(), mk="mkbats.py", mb=0x06002800,
                 save=0x002FC000),
}

BATS_MENU = ((700, 0, 0x0800), (780, 1, 0x0800), (840, 0, 0x0800), (900, 1, 0x0800), (960, 0, 0x0400), (1020, 1, 0x0400))


def bats_bits(run, seat=1):
    """Batsugun, both seats by run (2-byte pad): title, GAME START, both players in, A picks; then both fly about and shoot."""
    for r, s, b in BATS_MENU:
        if s == seat and r <= run < r + 5:
            return b
    if run < 1100:
        return 0
    return (0x1000, 0x2000, 0x8000, 0, 0x4000, 0)[(run + 37 * seat) // 40 % 6] | (0x0400 if run % 8 < 4 else 0)


def bats_local(run):
    v = bats_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


# Batsugun: the shell's variables, the recompiled program's 68000 registers and work RAM, the save's picture, low RAM.
BATS_LOGIC, BATS_NOISE = ((0x06020B90, 0x06020E00), (0x0602A088, 0x0602A0A8), (0x060B0000, 0x060C0000), (0x060C6000, 0x060C62D0),
                          (0x00200000, 0x00300000)), (
    # the SCU's interrupt mask: the pad's is open while the hook reads it in a wait; "the picture list is on its way", never read
    (0x06020B9C, 0x06020BA0), (0x06020BA0, 0x06020BA4))

SCRIPTS = {"bats": (bats_local, bats_bits)}
LOGIC = {"bats": (BATS_LOGIC, BATS_NOISE)}
