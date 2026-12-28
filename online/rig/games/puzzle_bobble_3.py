"""Puzzle Bobble 3 on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "pb3": dict(dir="puzzle-bobble-3", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkpb3.py", mb=0x06003E00,
                save=0x002FC000),
}

# Puzzle Bobble 3: the main program's bss, low RAM, slRandom. PB3_NOISE: the drive's state, the disc library's work area, the title's "PLAYER n SIDE".
PB3_LOGIC, PB3_NOISE = ((0x060AA768, 0x060FF000), (0x00200000, 0x00300000), (0x060FFF3C, 0x060FFF40)), ((0x060AEFF0, 0x060B1018), (0x060B483E, 0x060B4840))

SCRIPTS = {"pb3": (dec_local, dec_bits)}
LOGIC = {"pb3": (PB3_LOGIC, PB3_NOISE)}
