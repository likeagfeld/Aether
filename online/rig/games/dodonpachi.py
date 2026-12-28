"""DoDonPachi on the rig."""

from .common import PAD_BITS

GAMES = {
    "ddp": dict(dir="dodonpachi", hook_base=0x06003300, mailbox=0x06003FF8, boot=("start",), mk="mkddp.py",
                save=0x002FC000),
}

DDP_PERIOD = 1500


def ddp_bits(run, seat):
    """DoDonPachi, both seats by run (2-byte pad): seat 1 presses Start at the title twice and A through the selects,
    seat 2 joins with Start and A, both again every period (a continue or a new game); between, each ship moves its own
    way, holds A (the laser) in bursts, taps C (shot) and now and then B (bomb). The menu timings are not calibrated."""
    k = run % DDP_PERIOD
    if not seat and (k in range(200, 204) or k in range(400, 404)) or seat and k in range(450, 454):
        return 0x0800
    if not seat and (k in range(500, 504) or k in range(560, 564)) or seat and k in range(520, 524):
        return 0x0400
    if k < 600:
        return 0
    d = (0x1000, 0x8000, 0, 0x2000, 0x4000, 0)[((run + 97 * seat) // (20 + 7 * seat)) % 6]
    fire = 0x0400 if ((run + 31 * seat) // 90) & 1 else (0x0200 if (run + seat) & 1 else 0)
    return d | fire | (0x0100 if (k + 50 * seat) % 400 < 2 else 0)


def ddp_local(run):
    v = ddp_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def ddp_bot(frame, seat=1):
    return ddp_bits(frame, seat)


# DoDonPachi: 01AAAAAA.BIN's game variables in its data (0x06015000-0x06019000) and its bss. DDP_NOISE is each
# console's own timing: GFS's work area (GFS_Init's r5 at 0x0601F5F6, 24 files).
DDP_LOGIC = ((0x06015000, 0x06019000), (0x060AAC10, 0x060C3D8C))
DDP_NOISE = ((0x060B9670, 0x060BB000),)

SCRIPTS = {"ddp": (ddp_local, ddp_bot)}
LOGIC = {"ddp": (DDP_LOGIC, DDP_NOISE)}
