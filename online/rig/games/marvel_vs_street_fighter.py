"""Marvel Super Heroes vs. Street Fighter on the rig, with the 4 MB RAM cartridge."""

GAMES = {
    "mvsf": dict(dir="marvel-vs-street-fighter", hook_base=0x060F9980, mailbox=0x06003FF8, boot=(), mk="mkmvsf.py", mb="_mb_harness",
                 save=0x002FC000, late_arm=True, cart="Extended RAM (4MB)"),
}

# The arcade program's memory, the pads as the menus see them
MVSF_LOGIC = ((0x060F0000, 0x060F8000), (0x0601A3D0, 0x0601A40C))
MVSF_NOISE = ()
LOGIC = {"mvsf": (MVSF_LOGIC, MVSF_NOISE)}
