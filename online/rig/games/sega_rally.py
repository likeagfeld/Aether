"""Sega Rally Championship Plus on the rig."""

from .common import dec_bits, dec_local

GAMES = {        # width 4: the button word, then a 3D pad's wheel and pedals
    "ral": dict(dir="sega-rally", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkra.py", mb=0x06003E00,
                save=0x002FC000, width=4),
    "ral3": dict(dir="sega-rally", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkra.py", mb=0x06003E00,
                 save=0x002FC000, width=4),
    "ral4": dict(dir="sega-rally", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkra.py", mb=0x06003E00,
                 save=0x002FC000, width=4),
}

# Sega Rally: both cars, and the computer's (from +0x194 on what is drawn from the own view).
RAL_LOGIC = ((0x060AA990, 0x060AA9B8), (0x060B0000, 0x060B0C00)) + tuple(
    (c, c + 0x194) for c in range(0x060B0C00, 0x060B2400, 0x400))
RAL_NOISE = tuple((c + lo, c + hi) for c in (0x060B0000, 0x060B0600) for lo, hi in (     # drawn from the own view
    (0xAC, 0xB0), (0xC6, 0xC8), (0xCE, 0xCF), (0xF2, 0xF4), (0x3C0, 0x3E4), (0x57C, 0x5C8),
    (0x130, 0x160)))    # a matrix: the goal's camera (0x06015150) leaves its own there, a step (0x0600D42C) starts it anew


# Three or four cars (twocon.py ral3 --seats 3, ral4 --seats 4): from 0x060B0C00 on. The gap is the one on the own screen.
def ral_more(n):
    cars = [0x060B0000 + 0x600 * i for i in range(n)]
    computers = tuple((c, c + 0x194) for c in range(0x060B1200, 0x060B2600, 0x400)) if n == 3 else ()
    return ((0x060AA990, 0x060AA9B8), (cars[0], cars[-1] + 0x600)) + computers, tuple(
        (c + lo - 0x060B0000, c + hi - 0x060B0000) for c in cars for lo, hi in RAL_NOISE[:len(RAL_NOISE) // 2]) + tuple(
        (c + lo, c + hi) for c in cars for lo, hi in ((0x500, 0x504), (0x528, 0x530), (0x564, 0x568)))


SCRIPTS = {
    "ral": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16),
    "ral3": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16),
    "ral4": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16),
}
LOGIC = {
    "ral": (RAL_LOGIC, RAL_NOISE),
    "ral3": ral_more(3),
    "ral4": ral_more(4),
}
