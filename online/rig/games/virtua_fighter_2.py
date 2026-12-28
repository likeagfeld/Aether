"""Virtua Fighter 2 on the rig."""

GAMES = {
    "vf2": dict(dir="virtua-fighter-2", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkvf2.py",
                save=0x002FC000),
}
