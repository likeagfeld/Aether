"""Astal on the rig."""

from .common import PAD_BITS

GAMES = {
    "ast": dict(dir="astal", hook_base=0x060F5BB0, mailbox=0x06003FF8, boot=(), mk="mkastal.py", mb=0x060FE000,
                late_arm=True),      # hook_base: appended to A0SYS.BIN; late_arm: a stage's program takes the mailbox
}

AST_PLAYS = ("all", "stand", "walk", "bird", "ride", "pause", "over", "idle", "end")
AST = dict(h=None, t0=None, b0=None, still=0, cam=None, play="all", skip=((1, 150), (0, 230)))
AST_IDLES = (300, 1799, 1800, 300, 1801, 300, 60, 2400, 200, 1802, 120, 1800)   # runs the bird's player rests between two
#                                                                     turns: at 1800 the computer has it again


def ast_stage(h):
    """Astal: the main loop is in a stage's program and that is running (its state, sub-state and step)."""
    return [int.from_bytes(h.s.peek(a, 2), "big") for a in (0x060DBB82, 0x060DBB84, 0x060DBBA0, 0x060DBB86)] == [5, 2, 1, 1]


def ast_help(h, stage, life):
    """Equally on both consoles, at a held step: the game's own stage choice (N of 0x060C2830) as the title's menu leaves it,
    and Astal's health full."""
    if stage and h.u32(0x060DBB82) >> 16 == 8:
        for at, v in ((0x060DBCB4, 1), (0x060DBCB8, 1), (0x060DBCBC, stage)):
            h.s.poke(at, v.to_bytes(4, "big"))
    if life and ast_stage(h):
        h.s.poke(0x060DBD38, b"\x03")


AST_RESTS = (100, 179, 180, 181, 182, 300, 60, 200)     # 4-3, where both ride: past 180 player 1's pad steers for player 2's


def ast_bird(t):
    """The second player's turns with the bird: 40 runs of flying and calling, then a rest from AST_IDLES."""
    for rest in (AST_RESTS if AST["play"] == "ride" else AST_IDLES) * 40:
        if t < 40:
            return (0x8000, 0x1000, 0x4000, 0x2000)[t // 10] | (0x0400 if t in (5, 6, 25, 26) else 0)
        t -= 40
        if t < rest:
            return 0
        t -= rest
    return 0


def ast_foes(h):
    """1-1: x, y and function of every task that can be hit and is flagged so (+12 bit 12), but Astal and the bird."""
    own = h.u32(0x06052AA0), h.u32(0x06052AA4)
    out, at = [], h.u32(0x060C74F8)
    for _ in range(255):
        if not 0x060C74F4 < at < 0x060CF4F4:
            break
        if at not in own and h.u32(at + 12) >> 28 & 1 and h.u32(at + 88):
            out.append((h.u32(at + 36) >> 16, h.u32(at + 40) >> 16, h.u32(at)))
        at = h.u32(at + 4)
    return out


def ast_end(h, t):
    """1-1's room with the cage (its camera stands at 0x0A41): Astal goes for the nearest of them, jumps to a high one and hits."""
    a = h.u32(0x06052AA0)
    x, y = h.u32(a + 36) >> 16, h.u32(a + 40) >> 16
    foes = sorted(ast_foes(h), key=lambda f: abs(f[0] - x) + abs(f[1] - y))
    if not foes:
        return 0x8000
    fx, fy = foes[0][:2]
    if abs(fx - x) > 40:
        v = 0x8000 if fx > x else 0x4000
    else:
        v = (0x8000 if fx > x else 0x4000) if t % 24 < 3 else 0
    if fy < y - 40 and t % 60 < 25:
        v |= 0x0200
    return v | (0x0100 if t % 12 < 3 and abs(fx - x) < 90 else 0)


def ast_play(t, b, seat):
    """A stage by its run (t) and the runs with the bird (b, None in 1-1, where he has to free it). 300 runs still, then Astal
    walks right, jumps (C), hits (B) and sends the computer's bird. AST["play"]: "stand", "walk" (nobody takes the bird),
    "all" (seat 2 takes it at 300), "bird" (so too, and Astal only steps to and fro from then on), "ride" (4-3's rests),
    "pause" (START and START again every 400), "end" (1-1 played through, ast_end), "over" (START too where a lost game asks) or "idle" (nobody, ever)."""
    mode = AST["play"]
    if mode == "stand" or t < 300:
        return 0
    if mode == "pause" and t % 400 < 100:           # START, some rest in the pause, START again; then both play on
        return 0x0800 if not seat and (t % 400 < 4 or 60 <= t % 400 < 64) else 0
    if seat:
        return 0 if mode in ("walk", "over") or b is None or b < 300 else ast_bird(b - 300)
    if mode == "bird" and b is not None:
        return (0x8000, 0, 0x4000, 0)[b // 30 % 4]
    k = t % 60
    jump, hit = 0x0200 if k < 20 else 0, 0x0100 if 40 <= k < 44 else 0
    if AST["still"] > 300 and t % 240 < 60:        # the camera waits: enemies on the left, too
        return (0x4000 if t % 240 < 30 else 0) | hit
    if t % 240 >= 210:                              # he stands and sends the bird: X, Y, Z in turn
        return (0x0040, 0x0020, 0x0010)[t // 240 % 3] if t % 240 < 214 else 0
    return 0x8000 | jump | hit


def ast_bits(run, seat):
    """Astal, both seats by run (2-byte pad). The way in follows the game's state, as its loads take their own time: START
    ends the opening movie (AST["skip"]: seat, run), then seat 1 presses it every 90 runs through the title and its menu
    (GAME START); in a stage ast_play. Without a console (AST["h"]) only the presses by run."""
    h = AST["h"]
    if h is None or h.u32(0x060DBB82) >> 16 in (0, 2):
        return 0x0800 if AST["play"] != "idle" and any(s == seat and at <= run < at + 4 for s, at in AST["skip"]) else 0
    if AST["play"] != "idle" and ast_stage(h):
        if AST["t0"] is None:
            AST["t0"] = run
        if AST["b0"] is None and h.u32(0x060DBB8A) != 0x00010001:
            AST["b0"] = run
        if AST["play"] == "end" and h.u32(0x060DBB8A) == 0x00010001 and h.u32(0x060CF5B0) >> 16 == 0x0A41:
            return 0 if seat else ast_end(h, run)
        cam = h.s.peek(0x060CF5B0, 2)
        AST.update(cam=cam, still=AST["still"] + 1 if cam == AST["cam"] else 0)
        return ast_play(run - AST["t0"], None if AST["b0"] is None else run - AST["b0"], seat)
    if AST["play"] == "idle":
        return 0
    return 0x0800 if not seat and run % 90 < 4 and (h.u32(0x060DBB82) >> 16 != 5 or AST["play"] == "over") else 0


def ast_local(run):
    v = ast_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def ast_bot(frame, seat=1):
    return ast_bits(frame, seat)


# Astal: the stage's program, the resident one with its data, low RAM. AST_NOISE is each console's own timing: see its
# NOTES.md, What the comparison leaves out.
AST_LOGIC = ((0x06002000, 0x060F5BB0), (0x00200000, 0x00300000))
AST_NOISE = ((0x0603E950, 0x0603E954), (0x060406BC, 0x060406C0), (0x060CF578, 0x060CF584), (0x060CF5E4, 0x060CF5F8),
             (0x060CFC32, 0x060D0C32), (0x060D26A8, 0x060D28C8), (0x060D2E28, 0x060D2EDC),
             (0x060D7A00, 0x060DBB60), (0x060DBBD4, 0x060DBBD8), (0x060DBC80, 0x060DBC88), (0x060DBD70, 0x060DC6B8),
             (0x060DE9DC, 0x060DFB60), (0x060F29D0, 0x060F2A78), (0x060F45F8, 0x060F52C8), (0x060F59AC, 0x060F5B08), (0x060F5B0C, 0x060F5BB0),
             (0x00240000, 0x002E0000))
AST_TASKS = (0x060B8BE8, 0x060B8EA2, 0x060B2780, 0x060B3390)     # music, voice, scenery: tasks that follow the drive

# A sound's slot, kept to stop it (0x060B97FC): the sound chip's timing. The byte of a task's record, by its function (each
# in the program of one stage, 1-1 1-2 1-3 1-4 2-1 2-3 3-3 4-2 5-3 9-5), and the fixed bytes, by 0x060DBB8A.
AST_SLOTS = {0x06025C78: 23, 0x060287D4: 104, 0x06027C92: 26, 0x06027FF6: 26, 0x0602AB5C: 104, 0x06023890: 15, 0x0601B7F8: 26,
             0x06027042: 104, 0x060284B4: 104, 0x060295B4: 104, 0x06029E96: 104, 0x060200CC: 104, 0x0601F620: 15,
             0x06029930: 104, 0x06026CF8: 15, 0x06026D1A: 104, 0x060281BC: 104, 0x060292F0: 104, 0x06029BF8: 104,
             0x06025572: 104, 0x06026A14: 104, 0x06027B48: 104, 0x06028450: 104, 0x06022914: 110, 0x0602B6BC: 110}
# The start of an ornament's task (0x0602DBD0 in 1-2, in all 25): with a kind it does not know its place comes from a stack
# word nobody set, so from the last interrupt there. It has no box to be hit; only its own picture reads the place.
AST_ORNAMENT = "2fe663432fd66e4373686d432fc67e142fb6ec002fa62f962f864f224f127fe45ad26230"
AST_SLOT_AT = {0x00010004: (0x060557D8, 0x060557D9, 0x060557DA), 0x00020001: (0x06053D5C,), 0x00020002: (0x06052CC8,),
               0x00040003: (0x060544EC,), 0x00090004: (0x0603FB8C, 0x0603FB94)}


def ast_dyn_noise(rd):
    """The records (0x80 bytes) of the tasks that follow this console's own drive, but their links. Where no stage, title,
    story or demo runs (a movie, a load before its question opens): the RAM it goes to and the tasks."""
    out = []
    if rd(0x060DBB82, 4).hex() not in ("00050002", "00070001", "00080001", "00090001"):
        return [(0x06002000, 0x060B0000), (0x00200000, 0x00300000), (0x060C74F4, 0x060CF4F4)]
    out += [(x, x + 1) for x in AST_SLOT_AT.get(int.from_bytes(rd(0x060DBB8A, 4), "big"), ())]
    prog = rd(0x06002000, 0x5C000)      # the program's own count of the bird's time, a debug picture's (NOTES.md)
    k = prog.find(bytes.fromhex("63306220633C622C4318232BD2"))
    if k >= 0:
        lit = (k + 12 & ~3) + 4 + 4 * prog[k + 13]
        at = int.from_bytes(prog[lit:lit + 4], "big")
        out.append((at, at + 4))
    ornament = 0x06002000 + prog.find(bytes.fromhex(AST_ORNAMENT))
    for at in range(0x060C74F4, 0x060CF4F4, 0x80):
        what = int.from_bytes(rd(at, 4), "big")
        if what in AST_TASKS:
            out.append((at + 8, at + 0x80))
        elif not what:                  # an ended task's: cleared that far when the next one gets it (0x060BAFB8)
            out.append((at + 8, at + 0x7D))
        elif what == ornament:
            out.append((at + 36, at + 44))
        elif what in AST_SLOTS:
            out.append((at + AST_SLOTS[what], at + AST_SLOTS[what] + 1))
    return out


SCRIPTS = {"ast": (ast_local, ast_bot)}
LOGIC = {"ast": (AST_LOGIC, AST_NOISE)}
DYN_NOISE = {"ast": ast_dyn_noise}
