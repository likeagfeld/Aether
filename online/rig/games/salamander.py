"""Salamander Deluxe Pack Plus on the rig."""

from .common import PAD_BITS

GAMES = {
    "sala": dict(dir="salamander", hook_base=0x06004000, mailbox=0x06003FF8, boot=(), mk="mksala.py", mb=0x002FFD00,
                 save=0x002FC000),
}

SALA_MENU = ((700, 0x0800), (1000, 0x0800), (1500, 0x0800), (1800, 0x8000), (1850, 0x0800))


def sala_bits(run, seat=1):
    """Salamander Deluxe Pack Plus, both seats by run (2-byte pad): logo and film skipped, Salamander, 2 PLAYERS; then both play."""
    for r, b in SALA_MENU:
        if seat == 0 and r <= run < r + 5:
            return b
    if run < 1950:
        return 0
    return (0x1000, 0x2000, 0x8000, 0, 0x4000, 0)[(run + 37 * seat) // 40 % 6] | (0x0400 if run % 8 < 4 else 0)


def sala_local(run):
    v = sala_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


# Salamander: the program that runs is the hook's to say (SALA_AT, its G.prog); its variables and low RAM.
SALA_LOGIC, SALA_NOISE = ((0x06080000, 0x060D0000), (0x00200000, 0x002FDC00)), ()
SALA_NOISES = (     # the menu first, it loads a game while it runs; a program by its save's name; its libraries of sound, drive, pads and backup RAM, the vblanks since the last pass,
    # a word that only the vblank-out reads; Salamander 2's background read and second processor
    (0x00203184, ((0x06002000, 0x06100000), (0x002C7AE0, 0x002C8220), (0x002C8698, 0x002C87A4), (0x002CB780, 0x002CB974), (0x002CC120, 0x002CD030), (0x002CD040, 0x002CF040), (0x002CF088, 0x002CF4E4),
                  (0x002195D0, 0x002195D4), (0x00283B5C, 0x00283B60), (0x002CB5D0, 0x002CB5D2))),
    (0x06015444, ((0x060AC608, 0x060AD3B0), (0x060AD3C0, 0x060B14A4), (0x060B1760, 0x060B395C), (0x060C5F84, 0x060C64D4), (0x06080000, 0x06083990), (0x060B5FD0, 0x060B5FD2))),
    (0x060149DC, ((0x060AA4B8, 0x060AB260), (0x060AB270, 0x060AF354), (0x060AF610, 0x060B180C), (0x060C3E34, 0x060C4384), (0x06080000, 0x06082AB4), (0x060B3E80, 0x060B3E82))),
    (0x06007F00, ((0x060AAF7C, 0x060ABD60), (0x060AC248, 0x060AC380), (0x060AC390, 0x060AC584),
                  (0x060AC5A0, 0x060AC6A0), (0x060AC6B0, 0x060B3944), (0x060BAA46, 0x060BAA58), (0x060BA910, 0x060BA912))))


def sala_noise(peek):
    for at, noise in SALA_NOISES:
        if peek(at, 11) == b"SALAMAND_ON":
            return noise + (((0x00200000, 0x00300000), ) if at == 0x06007F00 and any(peek(0x002FFE58, 1)) else ())
    return ((0x00200000, 0x00300000), (0x06000000, 0x06100000))


SCRIPTS = {"sala": (sala_local, sala_bits)}
LOGIC = {"sala": (SALA_LOGIC, SALA_NOISE)}
DYN_NOISE = {"sala": sala_noise}
