"""Blast Chamber on the rig."""

from .common import PAD_BITS

GAMES = {
    "bc": dict(dir="blast-chamber", hook_base=0x06003480, mailbox=0x06003FF8, boot=("start",), mk="mkbc.py",
               mb=0x06001400, save=0x060FE000, late_save=True),
}

BC_MENU = ((100, 0, 0x0800), (220, 0, 0x0800), (340, 0, 0x0400), (380, 1, 0x0400), (420, 2, 0x0400), (460, 3, 0x0400),
           (540, 0, 0x0800))
BC_GO = 900

BC_AT = {}                      # start: a Start has gone down in a boot movie; title: the first run after that movie


def bc_seen(run, bundle):
    """Each bundle, in order: Blast Chamber's lockstep starts at the first boot movie, a Start there skips to the title,
    and every console leaves the movie at the first bundle with SYNC in every seat."""
    pads = [int.from_bytes(bundle[i:i + 2], "big") for i in range(0, len(bundle), 2)]
    if "title" not in BC_AT:
        if any(p & 0x0800 and p < 0xFFFE for p in pads):
            BC_AT["start"] = run
        elif "start" in BC_AT and all(p == 0xFFFF for p in pads):
            BC_AT["title"] = run + 1


def bc_bits(run, seat):
    """Blast Chamber, every seat by run (2-byte pad): seat 1 skips the boot movies; then, by run from the title, seat 1
    takes the title and the main menu's PLAY, every seat joins the player select, seat 1 starts; from BC_GO each player walks the chamber and
    presses A now and then; every 600 runs all let go for 80 and press A once (the score screens). Never Start in a
    match (a pause)."""
    if "title" not in BC_AT:
        return 0x0800 if not seat and 60 <= run < 64 else 0
    run -= BC_AT["title"]
    if run < BC_GO:
        return next((v for at, who, v in BC_MENU if who == seat and at <= run < at + 4), 0)
    if run % 600 >= 520:                # every seat lets go together now and then: the score screens wait for it
        return 0x0400 if run % 600 in (560, 561, 562) else 0
    d = (0x8000, 0x1000, 0x4000, 0x2000, 0, 0x8000)[((run + 37 * seat) // (18 + 5 * seat)) % 6]
    return d | (0x0400 if (run + 11 * seat) % 60 < 3 else 0)


def bc_local(run):
    v = bc_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def bc_bot(frame, seat=1):
    return bc_bits(frame, seat)


# Blast Chamber: 1STPROG's data and bss and the heap above it, 2NDPROG and low RAM. BC_NOISE is each console's own
# timing (see patches/blast-chamber/NOTES.md, Desync audit).
BC_LOGIC = ((0x06004000, 0x060FF000), (0x00200000, 0x00300000))
BC_NOISE = ((0x0600C5C8, 0x0600C5F0), (0x0600C7DC, 0x0600C9F4), (0x060576A4, 0x060576A8), (0x0605A930, 0x0605A940),
            (0x0606AAB0, 0x0606AAB8), (0x06044590, 0x060445A0), (0x060576B0, 0x060576D0), (0x0605A818, 0x0605A81C),
            (0x0606A79C, 0x0606A7A0), (0x0606A7CC, 0x0606A7D0), (0x0606AECC, 0x0606AFBC), (0x0606B7F4, 0x0606B7FC),
            (0x0021AEA0, 0x0021AEA2), (0x0021DB38, 0x0021DB3C),
            # the movie program's own (its only literals: 0x06034654-0x06035860; the decoder's table 0x06004330), as a
            # boot movie skipped at a different frame of each console's leaves them
            (0x06004330, 0x06004370), (0x06054E9C, 0x06054EA0), (0x0605851C, 0x06058524), (0x0605A1D8, 0x0605A1DC),
            (0x0605B578, 0x0605B5A0), (0x06062D84, 0x06062D8C), (0x06063344, 0x06063348), (0x06064998, 0x0606499C),
            (0x0606A050, 0x0606A054), (0x0606A060, 0x0606A064), (0x0606A70C, 0x0606A710), (0x0606B7CC, 0x0606B7D0))

SCRIPTS = {"bc": (bc_local, bc_bot)}
LOGIC = {"bc": (BC_LOGIC, BC_NOISE)}
