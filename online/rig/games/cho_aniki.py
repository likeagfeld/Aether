"""Cho Aniki on the rig."""

GAMES = {
    "cho": dict(dir="cho-aniki", hook_base=0x06003200, mailbox=0x06003FF8, boot=(), mk="mkcho.py"),
}

# Cho Aniki: 0KRNL.BIN with its data and bss, the stage data and stacks above it, all of low RAM. CHO_NOISE is each
# console's own timing (two dumps compared every 60-100 runs, one CD 150 ms slower: patches/cho-aniki/NOTES.md): the
# screen fade the vblank steps each field; and the CD, stream, movie and sound libraries' state, tables and work.
CHO_LOGIC = ((0x06010000, 0x06100000), (0x00200000, 0x00300000))
CHO_NOISE = ((0x060139E4, 0x060139EC), (0x060620A4, 0x060620C4), (0x060622BC, 0x06062300), (0x06068DD0, 0x06069FF0),
             (0x060832A0, 0x06083400), (0x06083AE8, 0x06083C00), (0x060849A8, 0x06084B54), (0x060FC000, 0x060FE200))


def cho_dyn_noise(rd):
    """Outside a stage (mode 9, sub-mode 0x13) also the movie's stream and frame buffers, which hold each console's own
    CD timing in a movie and until a stage loads over them; in a stage they are compared."""
    if rd(0x060557A4, 4) == b"\x00\x09\x00\x13":
        return []
    return [(0x06090000, 0x060B5800), (0x060B9000, 0x060FC000)]


LOGIC = {"cho": (CHO_LOGIC, CHO_NOISE)}
DYN_NOISE = {"cho": cho_dyn_noise}
