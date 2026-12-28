"""Pads by their names, and presses that fit any game."""


def dec_bits(run, seat):
    """DecAthlete, both seats by run (2-byte pad): START, then A (rig scripts pass their own with --script)."""
    k = run % 240
    if k in range(20 + 60 * seat, 24 + 60 * seat):
        return 0x0800 if run % 480 < 240 else 0x0400
    return 0


def dec_local(run):
    v = dec_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def mash_bits(run, seat=1):
    """--mash, any game: Start twice (menus; a pause and its end in play) and A twice every 400 runs, seat 2 40 runs
    after seat 1; between them a direction and a button in turn. It reaches what mashing reaches: see the shots."""
    k = (run - 40 * seat) % 400
    if run >= 100 and (k < 4 or 60 <= k < 64):
        return 0x0800
    if k < 160:
        return 0x0400 if k in range(100, 104) or k in range(130, 134) else 0
    d = (0x8000, 0x8000, 0x2000, 0x4000, 0x1000, 0)[((run + 97 * seat) // (24 + 5 * seat)) % 6]
    return d | ((0x0400, 0x0100, 0x0200, 0)[((run + 31 * seat) // 9) % 4] if run % 9 < 4 else 0)


def mash_local(run):
    v = mash_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


PAD_BITS = {"right": 0x8000, "left": 0x4000, "down": 0x2000, "up": 0x1000, "start": 0x0800, "a": 0x0400,
            "c": 0x0200, "b": 0x0100, "r": 0x0080, "x": 0x0040, "y": 0x0020, "z": 0x0010, "l": 0x0008}


def dh_pad(buttons):
    """Beetle button names as a 2-byte pad (R L D U St A C B | R X Y Z L 0 0 0)."""
    v = 0
    for b in buttons:
        v |= PAD_BITS[b]
    return v


DIRS = ("right", "right", None, "left", "down", None, None, "up")
