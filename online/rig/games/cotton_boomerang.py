"""Cotton Boomerang on the rig."""

from .common import PAD_BITS

GAMES = {
    "cb": dict(dir="cotton-boomerang", hook_base=0x0604F750, mailbox=0x06003FF8, boot=(), mk="mkcb.py",
               save=0x002FC000),      # hook_base: appended to A00.BIN
}

CB_GO = 1600


def cb_bits(run, seat):
    """Cotton Boomerang, both seats by run (2-byte pad): seat 1 presses Start at the title and on GAME START and picks
    three characters with A; seat 2 joins in play with Start and picks its three. Then each witch moves its own way and
    holds A (shot) in bursts, now and then B; every 1200 runs each seat presses Start twice (a pause and its end in
    play, a continue or a new pick after a game over). The menu timings are not calibrated."""
    if run < CB_GO:
        if not seat and (run in range(100, 104) or run in range(400, 404) or run in range(500, 504)):
            return 0x0800
        if not seat and (run in range(640, 644) or run in range(700, 704) or run in range(760, 764)):
            return 0x0400
        if seat and run in range(1300, 1304):
            return 0x0800
        if seat and (run in range(1400, 1404) or run in range(1460, 1464) or run in range(1520, 1524)):
            return 0x0400
        if run < 900 or seat:
            return 0
    k = (run + 600 * seat) % 1200
    if k in range(0, 4) or k in range(60, 64):
        return 0x0800
    d = (0x1000, 0x8000, 0, 0x2000, 0x4000, 0)[((run + 97 * seat) // (20 + 7 * seat)) % 6]
    fire = 0x0400 if ((run + 31 * seat) // 90) & 1 else 0
    return d | fire | (0x0100 if (run + 50 * seat) % 500 < 2 else 0)


def cb_local(run):
    v = cb_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def cb_bot(frame, seat=1):
    return cb_bits(frame, seat)


# Cotton Boomerang: A00.BIN's data and bss (the game block 0x0604E770 among them), the overlay and its bss. CB_NOISE is
# each console's own timing: the vblank's late-frame flag, the sound driver's tables, the CD and GFS libraries' state
# and work, the vblank and late-frame counts, the VDP2 scroll parameters the vblank computes when a frame runs late.
CB_LOGIC = ((0x06040000, 0x0604F750), (0x0605A000, 0x060C0000))
CB_NOISE = ((0x06043534, 0x06043536), (0x06044790, 0x06044C00), (0x06046E68, 0x06046EC4), (0x06046EF0, 0x06046EF8),
            (0x06047150, 0x06047170), (0x0604F600, 0x0604F750))

SCRIPTS = {"cb": (cb_local, cb_bot)}
LOGIC = {"cb": (CB_LOGIC, CB_NOISE)}
