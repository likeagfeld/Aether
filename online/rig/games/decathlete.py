"""DecAthlete on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "dec": dict(dir="decathlete", hook_base=0x06003240, mailbox=0x06003FF8, boot=(), mk="mkda.py", mb=0x06003E00,
                save=0x002FC000),
}


def dec_bot(frame, seat=1):
    return dec_bits(frame, seat)


# DecAthlete: the main program's data and bss, the event program and the heap, low RAM, slRandom.
DEC_LOGIC = ((0x0603B9B0, 0x06055754), (0x06056000, 0x060E0000), (0x00200000, 0x00300000), (0x060FFF3C, 0x060FFF40))
DEC_NOISE = ((0x0604741C, 0x06049040), (0x0604F12C, 0x0604F12E), (0x0604FA0C, 0x0604FA0E), (0x0604FA20, 0x0604FA24), (0x0604FFC0, 0x0604FFC1), (0x06050260, 0x06050262), (0x00250000, 0x002EF000), )


def dec_dyn_noise(rd):
    """The heap's bytes nobody owns: its blocks go down from the header at 0x060DFFF0 (+4 the next lower header, +8 the
    size of the block above it, +12 bit 7 in use), and a session clears each as it is given (hook.c alloc_end)."""
    out, h, above = [], 0x060DFFF0, 0
    for _ in range(4096):
        low = int.from_bytes(rd(h + 4, 4), "big")
        size = int.from_bytes(rd(h + 8, 4), "big")
        if not 0x06060000 <= low < h:
            return out + [(0x06060000, h)]
        if not rd(h + 12, 1)[0] & 0x80 or (size, above) == (0x2000, 0x4000):
            out.append((low + 16, h))       # free, or the BIOS's backup RAM work, under its program
        h, above = low, size
    return out


SCRIPTS = {"dec": (dec_local, dec_bot)}
LOGIC = {"dec": (DEC_LOGIC, DEC_NOISE)}
DYN_NOISE = {"dec": dec_dyn_noise}
