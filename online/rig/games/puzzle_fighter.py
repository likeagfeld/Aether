"""Super Puzzle Fighter II Turbo on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "spf": dict(dir="puzzle-fighter", hook_base=0x0607E460, mailbox=0x06003FF8, boot=(), mk="mkspf.py", mb=0x06087800,
                save=0x002FC000),
}

# Puzzle Fighter: the program's variables, its tasks' memory, low RAM.
SPF_LOGIC, SPF_NOISE = ((0x06053C00, 0x0607E454), (0x0600B800, 0x0600C000), (0x00200000, 0x00300000)), (
    # the vblank's counts and flags; the music from the disc, the libraries of drive, sound and pads
    (0x06060AE8, 0x06060B00), (0x06060BA0, 0x06060BB0), (0x0605CDA0, 0x0605CDF8), (0x0607A000, 0x0607E454),
    (0x0605D138, 0x0605D13C), (0x0605D3E4, 0x0605D3E8))        # a player's +1FC: 0x060380DC stores locals it never set; nobody reads it

SCRIPTS = {"spf": (dec_local, dec_bits)}
LOGIC = {"spf": (SPF_LOGIC, SPF_NOISE)}
