"""Burning Rangers on the rig."""

import re

from .common import PAD_BITS

GAMES = {
    # mb: the BIOS's work area (hook.ld .mbox); late_arm: the game's CD buffer takes the START mailbox before it arms
    "br": dict(dir="burning-rangers", hook_base=0x06003800, mailbox=0x06003FF8, boot=("start",), mk="mkbr.py",
               mb=0x06001400, late_arm=True, save=0x060FE000, late_save=True, width=4),
}


def br_bot_past(now, due, own):
    """The bot's voice bit (its line ended / passed the point) at run NOW: from DUE on, unless this console's own came
    later (or has not come yet): then from the next multiple of BR_VOICE_Q after the console's own run."""
    if own is not None and own < due:
        return now >= due
    if own is None:                 # the console's own still runs: never ahead of it
        return False
    return now >= (own // BR_VOICE_Q + 1) * BR_VOICE_Q


BR_MENU = 510                   # Burning Rangers: by this run seat 1's Starts have taken the title, NEW GAME and the
BR_PROBE = 32                   # mission's start; the first runs carry each console's seat probe (hook.c G.nonce)
BR_VOICE_RUNS = 200             # the bot ends each voice line this many runs after the console started it
BR_VOICE_Q = 64                 # ... or, when the console's own line ends (or passes its point) later than that, at the
                                # next multiple of this after the console's own (a partner never ahead of either console of
                                # a seat pair: each pair run's console ends a long line at its own CD's run, 4488 vs 4490)
                                # still a model: two consoles' own ends that straddle a multiple split the pair by Q runs
BR_TELEPORT = ()                # --br-teleport SEAT,RUN[;SEAT,RUN...]: that seat holds L+R for 40 runs from RUN
BR_START = ()                   # --br-start SEAT,RUN[;SEAT,RUN...]: that seat presses Start (2 runs) at RUN (a movie skip)
BR_PRESS = ()                   # --br-press SEAT,RUN,HEX[;...]: that seat's wire pad HEX for 2 runs at RUN
BR_ANALOG = ()                  # --br-analog SEAT[,SEAT]: that seat plays a 3D pad in analog mode (this console's: Beetle's)
BR_STICK = 16384                # the stick's push for a D-pad step (libretro)
BR_STICK_BYTE = {0: 0x80, BR_STICK: 0xBF, -BR_STICK: 0x40}     # ... as Beetle's 3D pad gives it to the parser (measured)
BR_QUIET = ()                   # --br-quiet LO:HI[,...]: both seats press nothing in those runs (but --br-press/-start)
BR_MOVIE_END = ()               # --br-movie-end RUN[,RUN...]: the bot's movie (each in turn) is over from RUN (it sends SYNC from there until this
                                # console has left its movie): the same partner in the A and C runs of an A/B


def br_script(run, seat):
    """Burning Rangers, both seats by run from the title (lockstep starts there), as (buttons, D-pad) in the wire's
    button word: seat 1 presses Start every 50 runs until BR_MENU (the title, the menus, NEW GAME, the mission's start;
    no Start after it: a pause); then each ranger walks its own way, jumps (A) and fires (B) now and then. Never L or R
    (the camera turns, the teleport) except --br-teleport's hold."""
    if any(seat == ts and tr <= run < tr + 40 for ts, tr in BR_TELEPORT):
        return 0x0088, 0
    if any(seat == ts and tr <= run < tr + 2 for ts, tr in BR_START):
        return 0x0800, 0
    for ps, pr, pv in BR_PRESS:
        if seat == ps and pr <= run < pr + 2:
            return pv & 0x0FFF, pv & 0xF000
    if any(lo <= run < hi for lo, hi in BR_QUIET):
        return 0, 0
    if run < BR_MENU:
        return (0x0800 if not seat and run % 50 < 2 and run >= 20 else 0), 0
    d = (0x1000, 0x9000, 0x8000, 0, 0x2000, 0x4000, 0x5000, 0x1000)[((run + 37 * seat) // (45 + 14 * seat)) % 8]
    return (0x0400 if (run + 11 * seat) % 37 < 3 else 0) | (0x0100 if ((run + 5 * seat) // 11) % 5 == 0 else 0), d


def br_bits(run, seat):
    """A seat's button word by run (br_script): an --br-analog seat walks with its stick (br_dir_stick), not its D-pad."""
    b, d = br_script(run, seat)
    return b if seat in BR_ANALOG else b | d


def br_dir_stick(d):
    """The 3D pad's stick (libretro x, y) for the D-pad bits d: right/down +BR_STICK, left/up -BR_STICK."""
    return ((BR_STICK if d & 0x8000 else -BR_STICK if d & 0x4000 else 0),
            (BR_STICK if d & 0x2000 else -BR_STICK if d & 0x1000 else 0))


def br_stick(run, seat):
    """A seat's stick on the wire by run (hook.c br_stick of the parser's bytes): an --br-analog seat's from its
    script's D-pad (centred when it walks nowhere), 0 for a digital seat."""
    if seat not in BR_ANALOG:
        return 0
    x, y = (BR_STICK_BYTE[v] for v in br_dir_stick(br_script(run, seat)[1]))
    return (x & 0xFC) << 8 | (y & 0xFC) | 1


def br_wide(run, seat):
    """A seat's 4-byte pad by run: the button word, then the stick."""
    return br_bits(run, seat) << 16 | br_stick(run, seat)


def br_local(run):
    v = br_bits(run, BR_SEAT)
    return [n for n, b in PAD_BITS.items() if v & b]


def br_bot(frame, seat=1):
    return br_wide(frame, seat)


BR_SEAT = 0                     # --as-seat: the seat this console plays (the bot takes the other)
BR_TRACE = None                 # --br-trace LO:HI: print the bundles of those frames
# Burning Rangers: 0.BIN, its data and the work RAM above it (not the hook's home), low RAM. BR_NOISE: see its NOTES.md.
BR_LOGIC = ((0x06004000, 0x060D0000), (0x060D3800, 0x06100000), (0x00200000, 0x00300000))
BR_NOISE = (   # its NOTES.md, Desync audit: each range's writer and why no step reads it
    (0x06000000, 0x06002000),   # BIOS work and the stack
    (0x06008D6C, 0x06009200),   # the matrix stack: the view matrix the local camera leaves (hook_cam)
    (0x06013B80, 0x06014C00),   # the drawing's matrix copies and the drawing code that patches its own instructions
                                # for the view (0x06013C78, 0x06014946: literals 0x06013FC0, 0x06014920, 0x06014A34)
    (0x06032E54, 0x06032E60),   # the camera's map cell (0x06037690 from GBR+0xB0-0xB8): which map blocks are drawn
    (0x06009CA0, 0x06009EA0),   # the lit vertices' shades (0x06009F5C from GBR+0x94's view matrix, 0x06009FCC; literals
                                # 0x0600A004 (the writer's two loads) and 0x06033D20/0x060346F4/0x060347FC, the model
                                # draws' reads; the next literal 0x06009EA0): seat pair y0/y1, runs 3000-4000
    (0x060F8F70, 0x060F9000),   # the hook's own variables past the session's save (hook.ld .savetail): this console's
                                # view pointers view_ptr and zone_obj, and the hook's scratch (cam_regs, near_cell)
    (0x00249C86, 0x00249C87),   # node 0x060DB420's (handler 0x06039F98) shading table, freed and no longer pointed
    (0x00249CA1, 0x00249CA2),   # at (br_dyn_noise misses it), rewritten from each console's view by its owner's draw
    (0x0024BA86, 0x0024BA87),   # only: table 0x00249BD4 at the mission's first load, 0x0024B9D4 after the game over's
    (0x0024BAA1, 0x0024BAA2),   # reload (NOTES.md, Mission 1's end: seat pair m1c/m1d; y0/y1 runs 1520-3500)
    (0x06009A80, 0x06009B80),   # the projection's scratch (to 0x06009B7F: write watch w13c, PC 0x06009F14): 0x060099C4 (the camera's angles) and the vertex transforms
                                # 0x06009EA0/0x06009F5C (GBR+0x94's matrix) write it, the model draws read it
                                # (0x060314F8, 0x06033C94, 0x060346F8, 0x0603477C)
    (0x0600F17C, 0x0600F57C),   # the sound slots (0x200 words, cleared by 0x0600F57C): 0x0600F6CE's volume is the
                                # distance to the local camera (0x0600F782); none of its 98 calls reads the result
    (0x06033C14, 0x06033C40),   # the model draw's scratch: 0x06033C20 = the drawn object's +0x40 (0x060341E0),
                                # read by 0x060336B8/0x0603440C; 0x06033C14/34/3C by 0x06033660/0x060337A4/0x06033954
    (0x0603491C, 0x06034950),   # the map draw's view matrix (0x060348CC copies 12 longs from GBR+0x94's matrix; read
                                # by 0x06037690 only) and the bucket walk's scratch (0x060349xx: the map's drawing)
    (0x06035000, 0x06036100),   # the drawing's shade table
    (0x06036100, 0x0603634C),   # the rest of the map's cell grid 0x0603574C (0x40 bytes a row): 0x06037690 clears and
                                # fills it each frame from the local camera; read by 0x060349F0 and 0x06035644 (whose
                                # one call, in the drawing's 0x06014CC6, takes only its T flag)
    (0x0605B000, 0x0605BD30),   # the CD and stream library's work and sector buffer (not the clock's copy at
    (0x0605BD40, 0x0605F000),   # 0x0605BD30: the hook makes it the session's)
    (0x0606A000, 0x0606C200),   # the sound driver's state
    (0x060AA000, 0x060AC000),   # the drawing's double-buffered lists (0x06011E14: literals 0x06011EA4-0x06012230)
    (0x060A5000, 0x060AA000),   # gouraud/colour tables, as below
    (0x060B0000, 0x060C7000),   # gouraud/colour tables (RGB555 words, bit 15 set) written through computed pointers:
                                # differ with timing, never with the seat (writer not identified: NOTES.md)
    (0x060F8510, 0x060F8520),   # the checkpoint record's camera part (0x060232C8 from *0x060FB09C; restored only into
                                # the camera object, 0x060233E0, where each camera keeps its own motion)
    (0x060C7000, 0x060C9000),   # the drawing's command lists 0x060C7000/0x060C8000 (0x06011E14, 0x0601207C)
    (0x060CB700, 0x060D0000),   # the map's polygon pool (0x06037690, rebuilt each frame from the local camera; read
                                # only by the bucket walks to VDP1, 0x06034A3C, 0x06035184), capped by the hook
    (0x0029DC20, 0x0029F000),   # ... and where the hook lets a full pool go on (hook.c POOL_MORE)
    (0x060E2000, 0x060F3000),   # VBlank-In's and the drawing's buffers
    (0x060F8000, 0x060F8010),
    (0x060F9000, 0x060FA000),
    (0x060FE8C0, 0x060FE900),   # a stack's top (the drawing's return addresses and saved registers at a held run;
                                # lowest byte used 0x060FE8F8 over 75 dumps; no literal into 0x060FE000-0x060FE8FF)
    (0x060FE900, 0x060FEF00),   # the sound commands (positions from the local camera) and their queue
    (0x060FEFC2, 0x060FEFE6),   # the parser's raw pad words (this console's pads; the session's go to 0x060FEF92)
    (0x060FEF62, 0x060FEF7A),   # ... and its other tables of this console's pads (a 3D pad's: the inverted word, the
    (0x060FF06A, 0x060FF076),   # stick's third byte, each port's type): written by the parser 0x060071CC and the pad
    (0x060FF08E, 0x060FF090),   # init 0x06006F94 only, read by the parser only (0 literals in the 15 overlays)
    (0x060FFC03, 0x060FFC04),   # the frame countdown (each console's pacing)
    (0x060FFC22, 0x060FFC24),   # VBlank-Out's field byte
    (0x060FFC26, 0x060FFC27),   # the map draw's zone index (the slave's 0x060349F0 from P1's position, PC 0x06034A60):
    (0x06034C93, 0x06034C95),   # and its zone pair (PC 0x06034A58/5C); on a slowed console the slave's first draw after a
                                # load can run before the round's set-up (A/B runs 1573, 3468); 0 loads of GBR+0x26 over
                                # runs 1560-3479 (read watch tbA/tbB; its one static reader 0x060250C8 never ran)
    (0x06026514, 0x0602651C),   # the results camera's stream clock (camera mode 0x06023F08: 0x0604BEA6's CD stream position,
                                # each console's own) and its last value; read only by 0x06023F10 and the camera's cue walk
                                # 0x06024028 (the camera object and statics): read watch tcA/tcB/tcC, runs 2360-2439
    (0x060FFC2E, 0x060FFC30),   # the camera's (hook_cam keeps it per seat)
    (0x060FFC41, 0x060FFC42),   # VBlank's "drawing handed to VDP1" flag (set 0x0600667C, cleared 0x06006BBE; read only
                                # in the interrupt handlers, 0x06006638 and 0x06006AD0)
    (0x060FFC44, 0x060FFC47),   # the sound queue's indices
    (0x060FFC6C, 0x060FFC70),   # the slave's four draw-job flags (GBR+0x6C-0x6F): a model draw (0x0601241A, 0x06013E66)
                                # posts a job (0x06006F30: 0xFF) or draws itself when all four are busy; the slave's loop
                                # (0x06006E38) draws it and clears the flag when it gets to it. Read watch pr0/pr1 (runs
                                # 3600-4799): loaded only there; A/B run 3683 one flag 0xFF vs 0, equal the next run
    (0x060FFD74, 0x060FFD78),   # the hook's view copies of this console's camera (VIEW_C0, VIEW_C4, VIEW_B0: read
    (0x060FFDC4, 0x060FFDC8),   # only by the view readers patched to them, hook.c sess16)
    (0x060FFF64, 0x060FFF70),
    (0x060FFC54, 0x060FFC58),
    (0x060FFC72, 0x060FFC84),   # the drawing's buffer pointers
    (0x060FFC84, 0x060FFC88),   # the drawing's counters (GBR+0x84/0x86: 0x0601327E, 0x060136B0, 0x060138A2, 0x06014CC6)
    (0x060FFC93, 0x060FFC94),
    (0x060FFD50, 0x060FFD58),   # the sky's scroll (GBR+0x150/0x154: written by the camera-following object 0x060102F0)
    (0x060FFEEC, 0x060FFEF8),   # the drawing's state (GBR+0x2EC-0x2F7: 0x060136B0, 0x060138A2, 0x06014CC6)
    (0x060FFCB0, 0x060FFCBE),   # the camera block (this console's camera)
    (0x060FFCC0, 0x060FFCD8),
    (0x060FFECC, 0x060FFED0),   # the view-dependent accumulator
    (0x060FFF28, 0x060FFF30),   # the drawing's list pointers (GBR+0x328-0x32F: VBlank-Out, 0x06011E14-0x06012600)
    (0x060AD000, 0x060AD800),   # the BIOS BUP library's work (BUP_Init's, 3 literals; the next user 0x060AD800): the
                                # host's own write-back of the session's save runs there, read by the BIOS's BUP only
    (0x060F8806, 0x060F8808),   # the session's save's "own" (lssave.h): the host's 1, read only by ls_bup's write-back
)


def br_dyn_noise(rd):
    """Burning Rangers' noise that moves (rd(addr, n) -> bytes): the camera object (its +0x00-0x4F, hook_cam's per-seat
    copy), the sky (0x060102F0: its +0x18-0x3B follow the camera object, +0x18 its angle), the camera's statics."""
    out = []
    for node in range(0x060D3800, 0x060E7300, 0x10):
        hd = int.from_bytes(rd(node + 12, 4), "big")
        if hd == 0x060102F0:
            out.append((node + 0x10 + 0x18, node + 0x10 + 0x3C))
        elif hd == 0xFFFFFFFF and all(0x060D3800 <= v < 0x060E7300 or 0x060FFF00 <= v < 0x06100000
                                      for v in (int.from_bytes(rd(node + k, 4), "big") for k in (0, 4))):
            out.append((node + 0x10 + 0x18, node + 0x10 + 0x3C))    # ... and a freed node's stale copy of it until a
            # new owner's init (the sky freed at a round change: chain pair d5a/d5b run 8483, node 0x060D8D20, rewritten
            # by the next owner at 8484)
    cam = int.from_bytes(rd(0x060FB09C, 4), "big")
    if 0x06000000 <= cam < 0x06100000:
        out.append((cam, cam + 0x50))
    for lo, n in ((0x0602370C, 0x14), (0x060237AC, 0x0C), (0x060237B8, 0x10), (0x06023CC8, 0x18), (0x060245B8, 0x14),
                  (0x06026420, 0x14), (0x060264D8, 0x10), (0x060FB0C8, 0x18)):   # hook.c cam_spans
        out.append((lo, lo + n))
    # The models' shading tables in low RAM: each drawn object's at its +0x40 (body; node+0x50: 0x060341E0 makes it
    # the low-RAM allocator 0x00200004 for the draw), rewritten whole at each draw from the view's lighting
    # (0x06034696/0x060346C8/0x06034804, the projection's 0x06009AA0) and read only by that draw; so is the allocator's
    # free space above its top (a destroyed object's stale table: a new owner's draw rewrites it before reading it).
    # Measured with the write watch (probe/beetle-watch.patch): every store into 0x0024CE44-0x0024F944 over round 01.
    tabs = set()
    for node in range(0x060D3800, 0x060E7300, 0x10):
        nx, pv, hd = (int.from_bytes(rd(node + k, 4), "big") for k in (0, 4, 12))
        linked = all(0x060D3800 <= v < 0x060E7300 or 0x060FFF00 <= v < 0x06100000 for v in (nx, pv))  # a node (its
        live = linked and 0x06004000 <= hd < 0x060A0000     # links: nodes or the list heads 0x060FFFxx), not other data
        # whose +12 reads -1 on one console only (p13c/d run 4096: 0x060E42A0, view data, gave B a table A lacked)
        if live or (linked and hd == 0xFFFFFFFF):   # ... or a freed node's (handler -1) stale table, read by no one until a
            t = int.from_bytes(rd(node + 0x50, 4), "big")   # new owner's draw rewrites it (Mission 1, run m1c 1050)
            if 0x00240000 <= t < 0x00300000:
                tabs.add(t)
    top = int.from_bytes(rd(0x00200004, 4), "big")
    tabs = sorted(tabs)
    for i, t in enumerate(tabs):
        out.append((t, min(t + 0x800, tabs[i + 1] if i + 1 < len(tabs) else t + 0x800)))
    if 0x00240000 <= top < 0x00300000:
        out.append((top, min(top + 0x2000, 0x00300000)))
    # The opening movie's leftovers (MOV.BIN at 0x06078000: its Cinepak frames 0x80RRGGBB from 0x060819C8-0x06081C94,
    # PR 0x06080CA8, its decoder state 0x060810E4/0x06080040, its stream sectors by SH-2 DMA) from each console's own boot
    # (before arming: a slowed console decodes fewer frames); untouched while the title program PRGTTL is resident until
    # the first round load: 0 loads from them over runs 1-853 and 2700-3465 (read watch tpA/tpB).
    if rd(0x06078000, 8) == bytes.fromhex("06078040060780fc"):
        # An intro skipped in a session leaves each console at its own place in the stream: its sectors (OP.CAK's) in low RAM
        # and its last frames.
        out += [(0x00200000, 0x002A6600), (0x0608228E, 0x06082E60), (0x06084000, 0x060A5000), (0x060AC000, 0x060AD000),
                (0x060AD800, 0x060B0000), (0x060C9000, 0x060C9024)]
        # ... and the movie task's wait count (its node +0x10, handler 0x060782C0, PC 0x060782D4, counted by each console's
        # own timing), left in its node after the movie until the title frees it (0x0600E95C): 0 loads after the movie
        # (read watch td2A/td2B, runs 2728-2765)
        for node in range(0x060D3800, 0x060E7300, 0x10):
            if int.from_bytes(rd(node + 12, 4), "big") == 0x060782C0:
                out.append((node + 0x10, node + 0x12))
    if rd(0x06078000, 8) == bytes.fromhex("060780044f22d045"):   # the staff credits' PRGSTF after the ending movie:
        out.append((0x06082290, 0x06082E60))    # MOV's decoder state as the ending movie left it on each console (its
        # 0x06082290 read only by MOV itself, PC 0x06080024: 0 loads of 0x06082290-0x06082E5F over the credits, runs
        # 13600-27658 of chain pair c6a/c6b, the first at 27659 in the next opening movie)
    # Mission 3's star field (PRG31, handler 0x0607AFA4): its +0x30/+0x34 are rewritten every frame from the sky's
    # scroll (GBR+0x150/0x154, this console's camera) and read only by its draw 0x0601327E (write watch w13b); a freed
    # star's node (handler -1, its +0x2C still the star's sprite list 0x0604ECD2) keeps them until a new owner's init.
    star = rd(0x0607AFB6, 4) == bytes.fromhex("c654581f")
    for node in range(0x060D3800, 0x060E7300, 0x10):
        hd = int.from_bytes(rd(node + 12, 4), "big")
        linked = all(0x060D3800 <= v < 0x060E7300 or 0x060FFF00 <= v < 0x06100000
                     for v in (int.from_bytes(rd(node + k, 4), "big") for k in (0, 4)))
        if linked and ((star and hd == 0x0607AFA4) or (hd == 0xFFFFFFFF and rd(node + 0x2C + 0x10, 4) == bytes.fromhex("0604ecd2"))):
            out.append((node + 0x10 + 0x30, node + 0x10 + 0x38))
    return out


BR_ROUNDS = {}                  # --br-rounds RUN:ROUND,...: Burning Rangers' round advance taken at those runs (in play)

BR_POKES = {}                   # --br-poke RUN:ADDR:HEX,...: bytes written at that held run (crystal counts)
BR_HURT = {}                    # --br-hurt RUN:SEAT,...: the hook's test hit (HARNESS: MB+0x170 = seat + 1)


def br_addr(h, a):
    """A poke address: HEX, P1/P2 (that player's object), or [EXPR] (the long at EXPR), each with an optional +OFF or
    -OFF (hex): [060FB094]-4 is the boss object's handler slot, [[060FB094]]+2 a byte of its first pointer's block."""
    a = a.replace("P1", "[060FB064]").replace("P2", "[060FB068]")
    m = re.fullmatch(r"(.*?)([+-][0-9A-Fa-f]+)?", a)
    base, off = m.group(1), int(m.group(2), 16) if m.group(2) else 0
    if base.startswith("[") and base.endswith("]"):
        return int.from_bytes(h.s.peek(br_addr(h, base[1:-1]), 4), "big") + off
    return int(base, 16) + off


def br_rounds(h):
    """At a held step, the same run on every console: in play (scene 7), the game's own round advance to that round;
    the test pokes and hits."""
    r = h.state()["run"]
    for a, v in BR_POKES.get(r, ()):
        h.s.poke(br_addr(h, a), v)
    if r in BR_HURT:
        h.s.poke(h.mb + 0x170, bytes([BR_HURT[r] + 1]))
    if r in BR_ROUNDS and h.s.peek(0x060FFC00, 1)[0] == 7:
        h.s.poke(0x060FFC15, bytes([BR_ROUNDS[r]]))
        h.s.poke(0x060FFC00, b"")


SCRIPTS = {"br": (br_local, br_bot)}
LOGIC = {"br": (BR_LOGIC, BR_NOISE)}
DYN_NOISE = {"br": br_dyn_noise}
HELD_FIX = {"br": br_rounds}
