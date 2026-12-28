"""Street Racer Extra on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "strt": dict(dir="street-racer", hook_base=0x0603FD18, mailbox=0x06003FF8, boot=(), mk="mkstreet.py", mb=0x06002800,
                 save=0x002FC000),
}

# Street Racer Extra: all of the program's variables, less the CD and pad libraries' and what drawing a console's own view leaves
# behind: scratch, matrices, the list of what is seen, the cars that are heard, the cameras, the objects' and cars' places on the screen.
STRT_LOGIC, STRT_NOISE = ((0x060C5700, 0x060F5DA0),), tuple((x, x + n) for x, n in (
    (0x060C5758, 4), (0x060C5784, 0x12), (0x060DB058, 0x10), (0x060C58E8, 0x20), (0x060C61C0, 0x10), (0x060C75E4, 0x10), (0x060C7B14, 0xE50),
    (0x060C8970, 0x14), (0x060C8994, 0x18), (0x060C89C4, 4), (0x060C8CCC, 0x5C), (0x060DB270, 0x10), (0x060CE050, 4), (0x060D2E78, 0x18), (0x060D2F94, 4),
    (0x060D2FCC, 4), (0x060D47F0, 4), (0x060D4AE4, 0x180), (0x060D4C64, 0x80), (0x060D4EF0, 0x90), (0x060D4FE8, 0x800), (0x060D64A8, 8),
    (0x060D650C, 0xC), (0x060F1958, 2), (0x060DB2A8, 2), (0x060DA7E4, 4), (0x060DA80C, 4), (0x060EBD8C, 0x178), (0x060F1824, 0x90), (0x060F1908, 2), (0x060F1950, 2), (0x060F17E4, 4),
    (0x060F198C, 0x3200), (0x060F4C00, 4), (0x060F52E4, 0x14C), (0x060C631C, 0x20), (0x060C65F0, 0x920))) + tuple(
    (0x060EC650 + 32 * i + 8, 0x060EC650 + 32 * i + 0x14) for i in range(651)) + tuple(
    (0x060D5800 + 0x18C * i + x, 0x060D5800 + 0x18C * i + x + n) for i in range(8) for x, n in (
        (8, 8), (0x7E, 0x30), (0xF4, 4), (0x124, 0x48)))

SCRIPTS = {"strt": (dec_local, dec_bits)}
LOGIC = {"strt": (STRT_LOGIC, STRT_NOISE)}
