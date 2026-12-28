"""Shadows of the Tusk on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "tusk": dict(dir="shadows-of-the-tusk", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mktusk.py", mb=0x06005800,
                 save=0x002FC000),
}

TUSK_LOGIC = ((0x0601C400, 0x0601F000), (0x06070000, 0x060FF000), (0x00200000, 0x00300000))
# TUSK_NOISE: the count of the vblanks, the file library's work area, the drive library's and the backup library's (the
# host alone writes the save), in the menus and in the duel.
TUSK_NOISE = ((0x060C4180, 0x060C4240), (0x060709C4, 0x060709C8), (0x06086E48, 0x06088138), (0x060951A0, 0x060951BC), (0x0609B740, 0x0609D7B8),
              (0x060777F4, 0x060777F8), (0x060929B8, 0x06093CA8), (0x060999B0, 0x060999CC), (0x0609FF50, 0x060A1FC8))

SCRIPTS = {"tusk": (dec_local, dec_bits)}
LOGIC = {"tusk": (TUSK_LOGIC, TUSK_NOISE)}
