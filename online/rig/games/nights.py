"""NiGHTS into Dreams on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "nits": dict(dir="nights", hook_base=0x06071580, mailbox=0x06003FF8, boot=(), mk="mknights.py", mb=0x06002800,
                 save=0x002FC000, width=4),
}

# NiGHTS: the objects and their lists, both players' records, the pads, times, scores, random numbers.
NITS_LOGIC, NITS_NOISE = ((0x060D0000, 0x060D9000), (0x060FFFA0, 0x060FFFE8), (0x060F3064, 0x060F3100), (0x06021A3C, 0x06021C60),
                          (0x060FFC0C, 0x060FFC1C), (0x060FFC3C, 0x060FFC40), (0x060FFC46, 0x060FFC48), (0x060FFC4C, 0x060FFC5C),
                          (0x060FFE20, 0x060FFED8), (0x060FFEF0, 0x060FFEF4)), tuple(
    (0x060D002E + 0x60 * i, 0x060D002F + 0x60 * i) for i in range(384)) + (     # a sprite off the picture's edge flips that bit when drawn
    (0x060D07F0, 0x060D0840), (0x060FFC3E, 0x060FFC3F)) + tuple(        # the arena's floor; a list is ready for the picture
    (0x060D004C + 0x60 * i, 0x060D0050 + 0x60 * i) for i in range(384))     # Twin Seeds: some keep what a register held (0x060C06C2)

SCRIPTS = {"nits": (dec_local, dec_bits)}
LOGIC = {"nits": (NITS_LOGIC, NITS_NOISE)}
