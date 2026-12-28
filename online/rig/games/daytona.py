"""Daytona USA C.C.E. on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "day": dict(dir="daytona", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkday.py", mb=0x06003E00,
                save=0x002FC000, width=4),
}

# Daytona USA: both cars' state, but for the marks at +0x30 (a horse's hoofbeats near our camera) and +0x33, and each car's place
# at +0x1CA: a console counts the computer's cars before its own car alone, and sets the other player's one before or behind.
DAY_LOGIC, DAY_NOISE = ((0x060081BC, 0x060081D4), (0x06052290, 0x06052640)), tuple(
    (0x06052290 + 0x1D8 * i + a, 0x06052291 + 0x1D8 * i + a) for i in (0, 1) for a in (0x30, 0x33, 0x1CA))

SCRIPTS = {"day": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16)}
LOGIC = {"day": (DAY_LOGIC, DAY_NOISE)}
