"""Sega Worldwide Soccer 98 on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "wws": dict(dir="worldwide-soccer-98", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkwws.py", mb=0x06003E00,
                save=0x002FC000),
}

# Worldwide Soccer 98: the kernel's data, the overlays' memory, low RAM. WWS_NOISE, all the kernel's: the pad library
# and the raw pads, the DMA and drive libraries, the count of the wait for the vblank, the file tables and the drive's loader.
WWS_LOGIC = ((0x06010AF0, 0x0601B3FC), (0x06020000, 0x060FF000), (0x00200000, 0x00300000))
WWS_NOISE = ((0x06010C14, 0x06010CB0), (0x06010D34, 0x06010D74), (0x06010DC8, 0x06010EBC), (0x060116EC, 0x060116F0),
             (0x06012F54, 0x06012F58), (0x06012F60, 0x06018EC8))

SCRIPTS = {"wws": (dec_local, dec_bits)}
LOGIC = {"wws": (WWS_LOGIC, WWS_NOISE)}
