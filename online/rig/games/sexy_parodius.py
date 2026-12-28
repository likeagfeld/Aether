"""Sexy Parodius on the rig."""

from .common import PAD_BITS

GAMES = {
    "sexy": dict(dir="sexy-parodius", hook_base=0x060CE000, mailbox=0x06003FF8, boot=(), mk="mksexy.py", mb=0x060CD800,
                 save=0x002FC000),
}

SEXY_MENU = {0: ((700, 0x0800), (780, 0x2000), (840, 0x0800), (960, 0x8000), (1300, 0x0800), (1500, 0x8000), (1560, 0x0800)), 1: ()}


def sexy_bits(run, seat=1):
    """Sexy Parodius, both seats by run (2-byte pad): OPTION, a life more for player 1, out, 2 PLAYERS; then A picks and shoots."""
    for r, b in SEXY_MENU[seat]:
        if r <= run < r + 5:
            return b
    if run < 1700:
        return 0
    if run < 2600:
        return 0x0400 if (run + 20 * seat) % 80 < 5 else 0
    return (0x1000, 0x2000, 0x8000, 0, 0x4000, 0)[(run + 37 * seat) // 40 % 6] | (0x0400 if run % 24 < 16 else 0)


def sexy_local(run):
    v = sexy_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


# Sexy Parodius: the program's variables, low RAM; 0x060D0000-0x060EFFFF holds the music on its way from the disc.
SEXY_LOGIC, SEXY_NOISE = ((0x060A8480, 0x060CD200), (0x060F0000, 0x060F8000), (0x060FC000, 0x060FC100), (0x00200000, 0x00300000)), (
    # the libraries of sound, drive, pads and backup RAM: nothing else in the program names these
    (0x060A8A8C, 0x060A9704), (0x060A973C, 0x060A984C), (0x060A9880, 0x060A9A74), (0x060A9A90, 0x060ABA90),
    (0x060AC3F0, 0x060AD5A0), (0x060AD5B0, 0x060B11A4), (0x060CCBD4, 0x060CD128),
    # the background read's server; the second processor's jobs and its busy word, which only waits read
    (0x060A872C, 0x060A8734), (0x060B6460, 0x060B6462), (0x060B6464, 0x060B646C), (0x060B12C8, 0x060B12CA),
    (0x060B11EE, 0x060B11F0), (0x060B6360, 0x060B6460))


def sexy_noise(peek):
    """Sexy Parodius: where files go and are unpacked to, while one is on its way (the hook's GATE, the same step on every console)."""
    return ((0x00200000, 0x00300000), (0x060F0000, 0x060F8000)) if any(peek(0x060B6462, 2)) else ()


SCRIPTS = {"sexy": (sexy_local, sexy_bits)}
LOGIC = {"sexy": (SEXY_LOGIC, SEXY_NOISE)}
DYN_NOISE = {"sexy": sexy_noise}
