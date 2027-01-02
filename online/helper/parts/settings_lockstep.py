# lockstep sessions (patches/bomberman): every console is fed the same pads each frame
LS_MAGIC = 0x4C53           # START's seed is LS_MAGIC << 16 | seats << 8 | wire when master is LS_MASTER
LS_MASTER = 2
LS_TRANSPORT = 12           # a transport game's slot (Aether's WarCraft II port): its own protocol bytes, never a pad
LS_WIDTHS = (1, 2, 4, LS_TRANSPORT)    # bytes per pad, which is also the wire version in START's seed; 4: a 3D pad's
                                       # button word, then the stick's X and Y (00 00: no stick, a digital pad)
LS_SEATS_MAX = 12           # two six-player multitaps
LS_DELAY = 4                # input delay in frames (a pad sampled at run n is played at run n + delay)
LS_QUEUE = 8                # bundles the Saturn can hold: never more than LS_QUEUE - 1 sent ahead of its run
LS_QUEUE2 = 32              # a hook whose packets start A6 holds 32 and takes spans (LS_SPAN)
LS_UPSYNC2 = 0xA6
LS_UPSYNC3 = 0xA4           # a hook that took LS_RATE: A6's packet plus LEAD before the check
LS_RATE = 0xA8              # how often the hook sends: A8, frame low byte, runs (1 or LS_UPK), check; older hooks ignore it
LS_RESET = 0xA9             # the hook resets the console (SMPC SYSRES): A9, 52, 53, check; only to a hook whose LEAD has 40
LS_LOCAL = 0xAA             # runs [to - n, to) play that seat's own pad at once: AA, to low byte, n, seat, check
LS_UPLOCAL = 0xA3           # a hook's packet at such a run: A4's, with the pads it played at the two runs before too
LS_PLACE_S = 2.0            # a LOCAL of no runs names the console's seat (0xFF: it watches), again this often
LS_LOCAL_S = 0.4            # a console plays alone no further than this past the last frame the host bundled ...
LS_LOCAL_RUNS = (8, 24)     # ... in runs at the step rate, within these (the hook resends its last 24 runs' pads)
LS_LOCAL_COOL_S = 2.0       # after a waiting player's START ended a stretch, none begins for this long
LS_LOCAL_SETTLE_S = 1.0     # a wait in a stretch or this long after one is the change of console's, not a line's
LS_TURN_HALF = 0x20         # LS_TURN: its game steps every other field now: at most 30 runs/s (else at most 60)
LS_RACE_RUNS = 32           # lsnet.h LS_RACE_RUNS: no console plays alone this long after two or more competed
LS_SAID_OVER = 3            # seconds in a row faster than the hook says: its word is wrong, for the session
LS_TURN_MENU = 0x10         # LS_TURN: a menu any pad moves is up. Ignored: a stretch there loses the other pads' presses
LS_LEAD_RESET = 0x40        # LEAD: the hook takes LS_RESET
LS_LEAD_LEAVE = 0x80        # LEAD: this packet's pad is A+B+C+Start: our player leaves the game (we idle the pad)
LS_LEAVE_HOLD_S = 8.0       # a leave acts on its release, or this long after the press (a console in a wait shows none)
LS_LEAVE_GONE_S = 2.0       # the leave bit seen, then our Saturn silent this long: its hook reset it, and no packet shows
                            # the release (a hook in a wait sends a STALL every 0.5 s)
LS_END_SWITCH = 2           # LS_END reason: the host switches the room's game; every console leaves at the stop frame
LS_STOP_S = 8.0             # the host waits this long for every console to reach the stop frame, then ends anyway
LS_RATE_S = 0.5             # ... sent this often until the hook's LEAD says it took it
LS_RATE_TRIES = 8           # a v2 hook that never answers with A4 may be an older one: then ask only every LS_RATE_SLOW_S
LS_RATE_SLOW_S = 5.0        # (a RATE lost to the FIFO while the game boots would otherwise leave A6 for the session)
LS_LEAD_NONE = 31           # LEAD: fewest bundles the hook held at a step since its last packet (low 5 bits; 31: none)
LS_LEAD_EVERY = 0x20        # LEAD: it sends every run
LS_FAST_RTT = 0.3           # a round trip this short once (a 14400 line, not 2400): room for a packet every run
LS_SLOW_RTT = 0.6           # sending every run, a round trip past this is a line it fills: back to rare for the session
LS_SPAN = 0xA7              # bundles equal to the last one: A7, frame low byte, count, check
LS_PROBE_S = 2.0            # a span of 0 asks the hook for v2 (A6) this often until it does; an older hook ignores it
LS_FIELD_S = 1 / 60.0
LS_BURST = 12               # an A5 hook: bytes earned per packet from the Saturn (one run); its FIFO is read each field
LS_BURST_MAX = 24           # ... packets that arrive together have each let the Saturn read its FIFO
LS_FIFO = 16                # an A6/A4 hook reads its 16-byte FIFO once a field and a 14400 modem hands it 24 bytes a
LS_FIFO_WIN_S = 1.5 / 60    # field: never more than LS_FIFO bytes in any window this long (a field and send jitter)
LS_FIFO_WIN2_S = 1.35 / 60  # ... read at both VBlank edges (LS_CAP_READ2): the longer gap, 0.85 field, and that jitter
LS_LOAD_S = 0.1             # an A4 hook silent its gap (a run, or LS_UPK if rare) and this long after a packet that was
LS_LOAD_FPS = 20.0          # no wait is loading (no FIFO read): no more than LS_FIFO bytes after that packet (#38); the
                            # gap is at the game's measured pace, or this one's before it is measured
LS_LOST_S = 3.0             # a seat's helper silent this long on the session plays on as an idle pad
LS_QUIET_S = 1.5            # our Saturn, whose hook says it is alive every few fields, silent this long: it was reset
LOOP_LATE_S = 0.05          # a turn of the helper's loop this much late in a game is counted for the log (LoopWatch)
LOOP_LATE_LOG_S = 10.0      # ... which says so at most this often
LS_HELD_UP_S = 1.0          # a tick this long after the last: this process was held up (a loaded machine), and no
                            # silence is counted over that time (our Saturn's, the seats' helpers')
LS_QUIET_WAIT_S = 6.0       # ... unless its last packet said it waits for a bundle (it repeats that every ~0.5 s)
LS_SILENT_LOG_S = 3.0       # our Saturn silent this long mid-game: one line says what it last sent and what we sent it
LS_SILENT_EVERY_S = 10.0    # ... then a short line this often until it sends again (a line too)
LS_START_BIT = 0x08         # START in a pad's first byte (1 byte: the game's high byte; 2 bytes: R L D U St A C B)
TITLE_START = ("SATURN BOMBERMAN", "FIGHTERS MEGAMIX", "DIE HARD ARCADE", "DEATH TANK ZWEI",   # title waits for START
               "WINTER HEAT", "RADIANT SILVERGUN",
               "FIGHTING VIPERS", "VIRTUA FIGHTER 2", "STREET FIGHTER ALPHA")
LS_REDUNDANT = 8            # frames repeated in each D_LS_IN / D_LS_BUNDLE (UDP loss)
LS_RESEND_S = 0.05
LS_NAK_S = 0.4              # a bundle sent this long ago and still asked for was lost, not in flight
LS_NAK_RTTS = 2.5           # ... or this many measured round trips, when that is longer (a modem line)
LS_DELAY_MARGIN = 3         # frames a seat asks for past its measured round trip, once its Saturn has waited
LS_MARGIN_S = LS_DELAY_MARGIN / 60.0    # ... as the time the host adds to an ask that came as a time


def ls_margin(fps):
    """LS_DELAY_MARGIN's 50 ms at 60 runs a second, in whole runs at this rate (a 17-run game: 1, not 3 x 59 ms);
    3 while the rate is unknown."""
    if fps <= 0:
        return LS_DELAY_MARGIN
    return int(math.ceil(LS_DELAY_MARGIN * min(fps, 60.0) / 60.0 - 1e-9))


LS_RATE_FPS = (15.0, 60.0)     # a step rate is within these (Burning Rangers' ~17 runs a second counts at 17)
LS_RATE_SNAP = 0.08            # a runs/s this near 60, 30 or 20 is that rate
LS_RATE_NEAR = 0.15            # two seconds this near agree; a rate held moves only to one further off than this


def ls_step_rate(fps):
    """The step rate a measured runs/s stands for: 60, 30 or 20 when near one, else itself within LS_RATE_FPS; 60
    while it is unknown."""
    if fps <= 0:
        return 60.0
    for k in (60.0, 30.0, 20.0):
        if abs(fps - k) <= LS_RATE_SNAP * k:
            return k
    return min(max(fps, LS_RATE_FPS[0]), LS_RATE_FPS[1])


def ls_rate_near(a, b):
    return abs(a - b) <= LS_RATE_NEAR * max(a, b)


def ls_rate_up(fps):
    """The next of 60, 30 and 20 at or above a runs/s: what a second that read faster than the rate held may be."""
    return 60.0 if fps > 30.0 * (1 + LS_RATE_SNAP) else 30.0 if fps > 20.0 * (1 + LS_RATE_SNAP) else 20.0


LS_LOOP_S = 10.0            # the loop samples an ask is a quantile of: the last this long of runs
LS_LOWER_S = 5.0            # every console's LEAD (and stall share) is watched this long before a lowering
LS_FLOOR_S = 30.0           # a console's ask is a floor under any lowering until this long after its wait


def ls_runs(seconds, rate):
    """Runs in this many seconds at this step rate: every adaptive window is a time, never a run count."""
    return max(1, int(round(seconds * rate)))


def ls_hold_runs(secs, rate, rate0, ask, cap):
    """The runs that keep a delay of secs at a new step rate (rate0: the old); onto a faster screen no more than ask."""
    want = int(math.ceil(secs * rate - 1e-9))
    if rate > rate0 and ask is not None:
        want = min(want, ask)
    return min(max(want, LS_DELAY_MIN), max(cap, LS_DELAY_MIN))


LS_RTT_STALE_S = 10.0       # a wait this long after the last: the round trip restarts from the lower of the two
LS_SPIKE_X = 1.5            # a wait's round trip past this many times the line's is a spike ...
LS_SPIKE_S = 1.0            # ... until waits that slow have gone on this long (gaps under it): then the line is slow
LS_LOOP_RUNS = 600          # a seat's loop: its last LS_LOOP_S of bundles' times from its pad in to the bundle back
                            # (the most kept: 60 runs a second) ...
LS_LOOP_Q = 0.95            # ... this share of them, plus its modem's round trip
LS_DELAY_MIN = 2
LS_LOWER_RUNS = 300         # LS_LOWER_S at 60 runs a second (the lab's paint test); a session counts LS_LOWER_S
                            # at its own step rate (ls_runs), as LS_FLOOR_RUNS is LS_FLOOR_S
LS_LOWER_SPARE = 1          # bundles past the one it plays that the fewest-held console keeps after a lowering
LS_LOWER_BACKOFF_S = (10.0, 80.0)  # no lowering this long after one was put back; doubles, and resets once one held
LS_PACE_STALLS = 0.02       # stalled on at most this share of the last LS_LOWER_S of runs: the console sets the pace;
                            # one that stalls more beside it is faster than the session and does not move the delay ...
LS_PACE_LAST = 0.5          # ... unless the host waited on its pad (the last one in) on this share of its stalls or
                            # more: then its stalls are its own line's (a delay under its loop), and it sets the pace too
LS_PACE_LAST_KEEP = 1.0     # one counted faster stays so until the host waits on it on this share of its stalls: at its
                            # floor (its loop) a faster console is late, and last in, on its loop's tail (#34)
LS_FLOOR_RUNS = 1800        # a console's ask (its loop) is a floor under any lowering until this many runs after the
                            # wait it was measured on (an ask is only remeasured on a wait: a slow spell's must lapse)
LS_SLOW_SAMPLES = 3         # round trips in a row past LS_SLOW_RTT before a line counts as slow (one is a host stall)
LS_FAST_SAMPLES = 5         # ... and in a row under LS_FAST_RTT before it counts as fast again
DM_ADAPTIVE, DM_FIXED, DM_BREAKS, DM_EDGE = 0, 1, 2, 3   # the room's input delay mode (the lockstep host acts on it)
DELAY_MODES = ("adaptive", "fixed", "breaks", "edge")
DELAY_WORDS = ("Adaptive", "Fixed", "At breaks", "Per player")     # as the Saturn shows them
LIVE_FIXED_MAX = LS_QUEUE2 - 2   # the page's live fixed N, at most (a v2 hook's queue less 2)
FIX_FRAMES = range(6, 21)    # Fixed at a number the room's host chooses
LS_FIX_MIN_S, LS_FIX_MAX_S = 10.0, 60.0     # fixed: measured at least / at most this long from bundle 0, then frozen
LS_BREAK_RUNS = 60          # breaks: a change waits for this many bundles in a row equal to the last, or a sync point
LS_UPK = 5                  # a v2 hook sends an unchanged pad every LS_UPK runs: the host learns it that much later
LS_START_S = 0.5
LS_KEEP = 256               # bundles kept for go-back and late seats
LS_FAR = LS_KEEP + 64       # a watcher that lacks a bundle this old can never get it: back to the room
LS_BEHIND_S = 2.0           # a console further behind the game than this is given no port: everyone would wait for it
LS_BUNDLE_FPS = 120.0       # the host bundles at most this many frames a second (a game steps at most 60) ...
LS_BUNDLE_BURST = 128       # ... and at most this many at once: under LS_KEEP, or a seat loses frames for good
LS_IN_S = 300.0             # a peer's pads and turns past this many datagrams a second (and at once) are as lost ones
LS_EMPTY_S = 5.0            # every player gone: a watcher may be given a port this long, then the game is over
LS_HANDOVER_S = 30.0        # ... the players still here, but the room's host took every port from them
UDP_READS = 64              # datagrams read before our Saturn, the page and the timers have their turn
LS_REPORT_S = 10.0
LS_CHECKS_KEEP = 64         # checks (run % 4 == 0) a feed holds until they are passed on
EDGE_CHECKS = 1             # D_LS_EDGE's tail: a seat's checks to the host, or the host's word of what it has of them
EDGE_CHECKS_S = 0.1         # ... unacknowledged ones go again this often
EDGE_STALL_S = 2.0          # --sync edge: a release that waits this long says which frame and seats
EDGE_DROP_LOG_S = 10.0      # ... a D_LS_EDGE PerPlayer.on_pads drops: logged at most this often per sender, the rest counted
LS_DIGEST_EVERY = 600       # frames: each helper logs a digest of every bundle so far, to compare across seats
EDGE_Q = 0.995              # --sync edge (#20): the delay is this quantile of a press's whole path (R11, A2)
EDGE_FIELD_S = 1 / 59.825   # ... in the Saturn's measured fields (S0FF11EF: ~1,916 ppm slow of the nominal 59.94 Hz)
EDGE_WINDOW_S = 60.0        # ... over the last this many seconds, re-evaluated this often
EDGE_AHEAD = 60             # ... a change lands this many runs past the run it was decided at (every helper hears it)
EDGE_RATE_STEP = 1.25       # ... a speed this many times another is another screen's; less is a steady one's wobble
EDGE_LEND_REST_S = (30.0, 240.0)    # ... a raise for a fast second that was taken back: no other for this long; twice
                            # as long each time, until the speed does change
EDGE_ODD_S = 0.05           # ... a leg's one sample this far past 1.5 times the next longest is left out of its path
EDGE_CATCH_RUNS = 60        # ... a lowering skips only pads equal to the one before, for at most this many frames
EDGE_EASE = 3               # ... with a stick in the pad: one run played twice, or left out, in this many frames at most
EDGE_LOWER_QUIET = 300      # ... a lowering, one field at a time, only this many runs after the last raise
EDGE_BIN_S = 0.001          # ... the path's legs are summed as histograms this fine
EDGE_SEAT_CAP = 2           # ... no seat's delay more than this over the median seat's (R11 15:32Z)
EDGE_MIN_SAMPLES = 30       # ... a seat's budget is unknown (its delay kept) with fewer modem round trips in the window
EDGE_LOWER_SAMPLES = 200    # ... and asks no lowering with fewer than this (1 / (1 - EDGE_Q): a thinner tail understates)
EDGE_DELAY_MAX = 60         # ... a schedule entry's delay, at most (a session file's cap)
EDGE_DROP = 0xFF            # ... a schedule entry's delay: its seat plays as an idle pad from the entry's frame
EDGE_PORT = 0x80            # ... a schedule entry's seat byte with this bit: its port plays source `delay` from the frame
EDGE_NO_SRC = 0xFF          # ... such an entry's source: the port plays an idle pad
EDGE_NO_BUDGET = 0xFFFF     # ... D_LS_EDGE's budget: not known
EDGE_BODY = 1100            # ... D_LS_EDGE's body, bytes: with its tail (at most 261) it goes unsplit, and fits recvfrom's 2048
EDGE_NEAR = 30              # ... a watcher that lacks this many pads more than every player gets a datagram of its own
EDGE_WATCH_FAR = 1200       # ... and one this many frames behind the game goes back to the room
EDGE_FAR = 600              # ... a pad this many frames past our horizon is not kept (its sender repeats what we lack)
EDGE_SCHED_MAX = 0xFFFF     # ... schedule entries a helper holds: as many as D_LS_EDGE's 16-bit count can name
EDGE_FIRST_S = 0.5          # Per player (edge v2): the first evaluation this soon, then every EDGE_V2_STEP_S
EDGE_V2_STEP_S = 1.0
EDGE_MARGIN_S = EDGE_FIELD_S    # Per player: a seat's budget is its path and this much more
EDGE_START_S = 0.19         # Per player: a seat's path until its line is known (12 runs at 60: a modem's), or its last one's
EDGE_FAST_RUNS = 12         # ... a faster screen shows in this many runs in a row
EDGE_PAUSE_S = 0.25         # ... no run for this long: the next screen may be a faster one
EDGE_PICTURE_S = 0.012      # ... a wait this long costs a picture
EDGE_BACK_WAITS = 3         # ... this many waits in the EDGE_BACK_S after a lowering take it back, for EDGE_BACK_HOLD_S,
EDGE_BACK_S = 20.0          # each time twice as long, at most the second
EDGE_BACK_HOLD_S = (120.0, 960.0)
EDGE_MORE = 4               # ... this many runs over its path at most, each for this long waited in 10 s (3 pictures)
EDGE_MORE_WAITED_S = 0.05
EDGE_MORE_HOLD_S = (60.0, 960.0)    # ... and for this long after the last such wait, as above
EDGE_CUT_S = 0.15           # Per player: a helper that lacks another seat's pads this long gets them from the host
EDGE_VIA_S = (1.0, 8.0, 120.0)      # ... for this long at first, then this long, each time twice as long, at most this
EDGE_VIA_RAISE_S = 60.0     # ... and that seat's delay covers the way round until this long after
EDGE_VIA_PADS = 64          # ... at most this many of a seat's pads at once: past the horizon nobody plays any
EDGE_PATH_KEEP_S = 600.0    # ... a seat's last budget starts its next session (as host) within this long
EDGE_V2 = dict(edge_cap=20, edge_window=20.0, edge_hold=10.0)  # ... ask cap (fields), sample window and lowering hold (s)
LS_STALL, LS_VALID = 0x80, 0x40     # up-packet info bits; aux in the low 6 bits, by run % 4
LS_AUX = ("hash", "stalls", "drops", "rx_bad")
LS_CAP_PARTS = 0x01         # info without LS_VALID (a wait's packets): the hook's check comes in parts (lsnet LS_PARTS)
LS_CAP_READ2 = 0x02         # ... the hook reads its FIFO twice a field (lsnet LS_READ2): its window is LS_FIFO_WIN2_S
LS_PARTS = ("state", "fpf", "fields", "cd")     # ... the check at run r is part (r >> 2) & 3
LS_CAP_PROBE = 0x04         # ... and run % 8 == 6 carries its lag probe's age, not drops (lsnet LS_LAG_PROBE builds)
LS_CAP_TURN = 0x08          # ... and run % 4 == 2 carries a bit per player competing now, run % 8 == 7 the drops
LS_CAP_PLACE = 0x20         # ... and it takes the seat its console plays now (lsnet LS_PLACE): LsFeed.place
LS_CAP_ENDED = 0x10         # ... and at this run its game ended its turn inside a LOCAL: it plays none alone from it
LS_HINTS = ("cd",)          # parts that may differ in a game that has not split: counted apart, never a desync
# a pad no D-pad can press: the console waits at one of its game's sync points (a transport hook sends none)
LS_SYNC = {1: 0xFF, 2: 0xFFFF, 4: 0xFFFFFFFF, LS_TRANSPORT: (1 << 96) - 1}
LS_LEAVE_PAD = {1: 0x0F, 2: 0x0F00, 4: 0x0F000000}  # Start A C B: our player's leave (lsnet LS_LEAVE)
# no console in this seat at the start: no pad
LS_ABSENT = {1: 0xFE, 2: 0xFFFE, 4: 0xFFFFFFFE, LS_TRANSPORT: (1 << 96) - 2}
LS_SESSION_FILE = "sbhelper_session.json"
STATUS_FILE = "sbhelper_status.json"   # idle / in call / in game, for the service's updater
START_LOAD_S = 60.0         # a room's host is asked what to do about the consoles not loaded by then
START_SAVE_BPS = 400.0      # ... and this much later: the shared save's bytes, up and down, a little under a modem's pace
START_EXPIRE_S = 300.0      # a room's start that never reaches play is cancelled
START_COUNT_S = 5.0         # a room's Start counts down this long before the load starts, whoever hosts
LS_PENDING_S = 20.0         # a START our Saturn never took: the session ends (counted from its last save frame, #20)
LS_SAVE_START_S = 150.0     # ... nor GOt to while its save went up and came down: the session ends. VF2's 11,468 bytes
                            # took 24 s up over a 14,400-baud modem (2.1 ms a byte); SAVE_MAX both ways is 52 s, and
                            # with LS_PENDING_S after it 72 s: this is twice that
LS_BOOT_RETRY_S = 30.0      # our Saturn said GO and its game sent no run in this long: load its disc again, once
LS_NO_SHOW_S = 90.0         # host: a seat with no first run whose console showed no life this long plays as an idle pad
LS_HEALTH_S = 2.0
LS_UNKNOWN = 0xFFFF
SAVE_MAX = 36 + 0x3000     # a disc's shared save (SBL BupDir, 36 bytes, then the data); the switchboard's g_save
SAVE_PIECE = 100            # bytes of it per SAVE frame to the Saturn: a disc's sbc_save_get keeps no more (sbc.c)
SAVE_PIECE_MAX = 126 - 5    # ... or what its SAVE? asks for, up to a frame's body (sbframe.h SB_MAX_BODY) less SAVE's head
SAVE_Z_HEAD = 11            # SAVE_Z's body before its piece: has u8, total u16, crc u32, packed u16, off u16
SAVE_COPY_MIN = 4           # the packed form's shortest copy (sb/savepack.h describes it)
SAVE_LOOKS = 8              # earlier places save_pack tries for each copy
SAVES_KEPT = 4              # games whose last save from our Saturn is kept, for its next SAVE_HAVE
LS_SAVE_PIECE = 512         # per D_LS_SAVE datagram
LS_NO_SAVE = 0xFFFF         # LS_START: this host has no shared save for the session

