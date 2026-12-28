"""Elevator Action Returns on the rig."""

from .common import PAD_BITS

GAMES = {
    "elev": dict(dir="elevator-action", hook_base=0x060F1200, mailbox=0x06003FF8, boot=(), mk="mkelev.py", mb=0x060FFE60,
                 save=0x002FC000, late_arm=True),      # late_arm: the mailbox is the top of the game's stack
}

ELEV_MENU = {0: ((900, 0x0800), (1100, 0x0800), (1460, 0x0400)), 1: ((1300, 0x0800), (1400, 0x8000), (1520, 0x0400))}


def elev_bits(run, seat=1):
    """Elevator Action Returns, both seats by run (2-byte pad): START in the opening, GAME START, player 2 joins, both pick; a
    mission begins at about 2250 (with a drive 300 ms slower, too); then both walk, shoot and jump."""
    for r, b in ELEV_MENU[seat]:
        if r <= run < r + 5:
            return b
    if run < 1700:
        return 0
    k = run + 37 * seat
    return (0x8000, 0x8000, 0x1000, 0x8000, 0x2000, 0x4000)[k // 50 % 6] | (0x0400 if k % 16 < 4 else 0x0100 if k % 90 < 4 else 0)


def elev_local(run):
    v = elev_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


# Elevator Action Returns: the program's variables, the mission's map, low RAM.
ELEV_LOGIC, ELEV_NOISE = ((0x0609FCC0, 0x060F0CD4), (0x060F2000, 0x060FFE58), (0x00200000, 0x00300000)), (
    # the vblank's flags and the brightness by lines; the copies to video memory still to be done; the tasks' stacks, with
    # what interrupts leave on them
    (0x0609FCCC, 0x0609FCD6), (0x060A09E0, 0x060A0C14), (0x060A1168, 0x060A5168),
    # the libraries of drive, backup RAM (its work area too, the host alone writes) and pads; the sound driver
    (0x060C6AC8, 0x060C9A08), (0x060F6000, 0x060F8000), (0x060E9180, 0x060E97F0))


def elev_noise(peek):
    """Elevator Action Returns: where files go, while one is on its way (the hook's G.busy, the same step on every console)."""
    return ((0x00200000, 0x00300000), (0x060F2000, 0x060FFE58)) if any(peek(0x060FFFB8, 1)) else ()


SCRIPTS = {"elev": (elev_local, elev_bits)}
LOGIC = {"elev": (ELEV_LOGIC, ELEV_NOISE)}
DYN_NOISE = {"elev": elev_noise}
