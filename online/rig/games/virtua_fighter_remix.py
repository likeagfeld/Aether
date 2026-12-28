"""Virtua Fighter Remix on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "vfr": dict(dir="virtua-fighter-remix", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkvfr.py", mb=0x06003E00,
                save=0x002FC000),
}

# Virtua Fighter Remix: the main program's data and bss, low RAM. VFR_NOISE: the vblank's own counts and jobs, the picture buffer in turn, the drive's state, the disc library's work area, its load buffer, the date a save would get.
VFR_LOGIC, VFR_NOISE = ((0x0604B000, 0x06050000), (0x06064000, 0x06074000), (0x06086748, 0x060FF000), (0x00200000, 0x00300000)), \
    ((0x0604C0B8, 0x0604C0BC), (0x0604C180, 0x0604C184), (0x0604C238, 0x0604C23C), (0x0604C268, 0x0604C270), (0x0606442C, 0x06064430), (0x06065BDC, 0x06065BE4), (0x060714F8, 0x060727E8), \
     (0x0029A000, 0x002FD000), (0x002FF6F8, 0x002FF704), (0x06073680, 0x060736A0), (0x06073798, 0x060737AC))

SCRIPTS = {"vfr": (dec_local, dec_bits)}
LOGIC = {"vfr": (VFR_LOGIC, VFR_NOISE)}
