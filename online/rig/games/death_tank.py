"""Death Tank Zwei on the rig."""

from .common import PAD_BITS

GAMES = {
    "dt": dict(dir="death-tank", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkdt.py", save=0x060FE000,
               late_save=True),
}

DT_PERIOD = 1200


def dt_bits(run, seat):
    """Death Tank, every seat by run (2-byte pad): Start, A (PLAY GAME, join, fire), aim and drive; seats past the first
    fire straight up (their own shells end their round), and every third period self-destruct (hold Start, then A B C:
    they leave the game, which ends it); Start carries through results and the shop. Seat 1 presses left in the join
    screen (fewer rounds, 5 at the least) and aims with it later."""
    k = run % DT_PERIOD
    quit = (run // DT_PERIOD) % 3 == 2
    if k < 3 or k in range(600, 1001, 100) and k % 100 < 3 or (k - 600) % 100 < 3 and 600 <= k <= 1000:
        return 0x0800
    if 60 + 10 * seat <= k < 63 + 10 * seat:
        return 0x0400
    if seat and quit and 500 <= k < 520:
        return 0x0800
    if seat and quit and 520 <= k < 530:
        return 0x0F00
    if seat and 100 <= k < 500:
        return 0x0400 if (k + 7 * seat) % 30 < 2 else 0
    if 100 <= k < 500:
        f = run + 37 * seat
        if not seat and run < DT_PERIOD and k % 20 < 4 and k < 340:
            return 0x4000
        d = (0x1000, 0x2000, 0, 0x8000, 0x4000, 0)[(f // 30) % 6]
        return d | (0x0400 if f % 50 < 2 else 0) | (0x0008 if (f // 70) & 1 else 0x0080)
    return 0


def dt_local(run):
    v = dt_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def dt_bot(frame, seat=1):
    return dt_bits(frame, seat)


# Death Tank: its data and bss and its low RAM heap. DT_NOISE is each console's own timing: the field counters, the
# vblank-in's colour cycle, SBL's PER work and buffers, the RTC, the stack, the slave's smoke bitmap (a copy of VDP2's),
# the VDP1 command list and gouraud table being built (their VRAM pointers, counts and staging).
DT_LOGIC = ((0x0602E000, 0x060E5AC8), (0x00200000, 0x00226000))
DT_NOISE = ((0x0602EDA4, 0x0602EDAC), (0x0602EDB4, 0x0602EDB8), (0x0603C52C, 0x0603C5C0), (0x0603DA0C, 0x0603DBA4),
            (0x0603E300, 0x0603E308), (0x0603E94C, 0x0603E950), (0x0603E970, 0x0603E974), (0x06058000, 0x0605AA30),
            (0x0605AA54, 0x0605AA58), (0x0605AC74, 0x06096C74), (0x06035908, 0x06035918), (0x06036118, 0x06038930))

SCRIPTS = {"dt": (dt_local, dt_bot)}
LOGIC = {"dt": (DT_LOGIC, DT_NOISE)}
