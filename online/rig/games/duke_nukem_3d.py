"""Duke Nukem 3D on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "duke": dict(dir="duke-nukem-3d", hook_base=0x06002E30, mailbox=0x06003FF8, boot=(), mk="mkduke.py", mb=0x06005800,
                 save=0x002FC000, width=4),
}

DUKE_LOGIC = ((0x0607ECA0, 0x0607ED68), (0x0607FB00, 0x06088D40))
# DUKE_NOISE: the mark of the player shown; bytes 2 and 3 of every object, the picture it was last drawn with.
DUKE_NOISE = ((0x0607ECA0, 0x0607ECA1), (0x0607ED04, 0x0607ED05)) + tuple((0x0607FB00 + 76 * i + 2, 0x0607FB00 + 76 * i + 4) for i in range(449))

SCRIPTS = {"duke": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16)}
LOGIC = {"duke": (DUKE_LOGIC, DUKE_NOISE)}
