"""Virtua Racing on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "vrac": dict(dir="virtua-racing", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkvr.py", mb=0x0600F000,
                 save=0x002FC000, width=4),
}

# Virtua Racing: the menus' and records' variables in the low RAM; the players, the cars, the times.
VRAC_LOGIC, VRAC_NOISE = ((0x00200000, 0x002F0000), (0x0602C830, 0x0602D680), (0x0602EE34, 0x0602F0C0), (0x06034390, 0x06038050),
                          (0x0604E420, 0x0604F380), (0x060714E0, 0x06074F90)), (
    (0x002126C0, 0x002146C0), (0x00234000, 0x00238000), (0x00216D68, 0x00216DCC), (0x0604F2E8, 0x0604F2EC), (0x06071B60, 0x06071B64), (0x06071B70, 0x06071CA8), (0x06071CAC, 0x06071CB0), (0x06071CC0, 0x06071E98), (0x06072710, 0x06074C30), (0x06074E98, 0x06074E9A),   # the BIOS's library of saves; the sky; LOADING's letters; the disc's library;
    # the sprites' list, the scene's, the picture chip's registers, being drawn
    (0x06034968, 0x0603496C), (0x06034AB8, 0x06034ABC))     # a mark on each player's own car's model

SCRIPTS = {"vrac": (dec_local, dec_bits)}
LOGIC = {"vrac": (VRAC_LOGIC, VRAC_NOISE)}
