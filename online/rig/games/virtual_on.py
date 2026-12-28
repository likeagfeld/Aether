"""Virtual-On on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "von": dict(dir="virtual-on", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkvon.py", mb=0x06003E00,
                save=0x002FC000, late_arm=True),
}

# Virtual-On (the network game): its block, with both robots' records.
VON_LOGIC, VON_NOISE = ((0x0603E000, 0x0603E800),), ()

SCRIPTS = {"von": (dec_local, dec_bits)}
LOGIC = {"von": (VON_LOGIC, VON_NOISE)}
