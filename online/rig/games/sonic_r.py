"""Sonic R on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "sonr": dict(dir="sonic-r", hook_base=0x06003480, mailbox=0x06003FF8, boot=(), mk="mksonr.py", mb=0x06002800,
                 save=0x002FC000),
    "sonr5": dict(dir="sonic-r", hook_base=0x06003480, mailbox=0x06003FF8, boot=(), mk="mksonr.py", mb=0x06002800,
                  save=0x002FC000),
}

SONR_LOGIC = ((0x0600B100, 0x0600BDB0), (0x0600C908, 0x0600C98C), (0x0600D040, 0x0600D200), (0x060389E0, 0x0603C040),
              (0x0603C250, 0x0603C8A0))       # without what the picture leaves behind: each console's is of its own view
SONR_NOISE = ((0x0600BD2C, 0x0600BD30), (0x0600BDA8, 0x0600BDAC), (0x0603BDE0, 0x0603BFD4), (0x060389FB, 0x060389FC), (0x0600C92C, 0x0600C930), (0x0600C950, 0x0600C958), (0x0603C418, 0x0603C420)) + tuple(
    (0x0600B3D8 + a + 0x1D0 * i, 0x0600B3D8 + b + 0x1D0 * i) for i in range(5) for a, b in ((0x3C, 0x40), (0xDC, 0xE0), (0xE8, 0xEA)))
# the pad library's counter; how long GO stays on the screen; the sounds, as loud as they are near; a runner's place on the screen, its shown count, and that it is in the picture
# the Grand Prix of people ("sonr5"): each console has a camera of its own, and with it who is heard and seen
SONR5_NOISE = SONR_NOISE + ((0x0600B188, 0x0600B19C), (0x0603C258, 0x0603C25C), (0x0603C268, 0x0603C26C), (0x0600BD9C, 0x0600BDA0), (0x0600C95C, 0x0600C9AC), (0x0603B39C, 0x0603B3B0), (0x0603BDDC, 0x0603C044)) + tuple((0x0600B4BE + 0x1D0 * i, 0x0600B4C2 + 0x1D0 * i) for i in range(5))

SCRIPTS = {"sonr": (dec_local, dec_bits)}
LOGIC = {
    "sonr": (SONR_LOGIC, SONR_NOISE),
    "sonr5": (SONR_LOGIC, SONR5_NOISE),
}
