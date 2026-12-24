/*
 * wc2_guard.h -- WarCraft II: "never hang" (Task 5), pure.
 *
 * Compiled for the SH-2 by port.c and natively by host_test/guard_test.c. No
 * hardware access, no glue calls. Freestanding rules of glue/DESIGN.md (no
 * '/', '%', variable shifts, signed right shifts, struct copies) and no
 * runtime multiply: the policy macros that multiply are compile-time
 * constants only, so the game-called hooks that use this need no MACH/MACL
 * save on its account (D25; they save it anyway, wc2_abi.h). u32 is
 * `unsigned long` (xb_types.h): 64 bits on an LP64 host, so every wrapping
 * difference is masked to 32 bits.
 *
 * Four parts. The evidence, the hook list and the integration note for the
 * port.c owner are in .superpowers/sdd/2026-10-29-warcraft2-network/task-5a-report.md.
 * Static facts are from 1.BIN (base 0x06004000) / 2.BIN (base 0x00200000)
 * this session; tests/test_wc2_guard.py re-derives them from the bytes.
 *
 * 1. FATAL (skill D17). app_fatal 0x06046124 has 65 call sites (every one a
 *    `jsr @Rn`), 0 direct branches, and the only self-branch spin of either
 *    image is its tail 0x06046158 `bra .`. The single redirect point is pool
 *    0x06046170 (its final display call 0x06004094, sole loader 0x06046150).
 *    At the redirected call, app_fatal has pushed r7,r6,r5,r4,r8,r9,pr, so
 *    @r15 = its saved PR = call site + 4. DETAIL = wc2g_fatal_site(PR): the
 *    1-based index of the site in wc2g_fatal_calls (ascending), or
 *    WC2G_FATAL_UNKNOWN. (The fmt pointer, in r9, is NOT a unique key: 9
 *    sites share "Invalid var size in dialog item", 2 share the data-file
 *    message, site 5 passes a stack buffer.)
 *
 * 2. TIMEOUT (plan Task 5, R2.1 -- replaces R1.4). The game's ladder (get_all_player_msgs
 *    0x060459F8, timeout_keep_polling 0x0604567C): an expiry is
 *    clock() - sglStartTime > glTimeoutTime (cs; clock() 0x06045E28 =
 *    VBL * 100 / 60); each expiry restarts sglStartTime, so ONE long blocked
 *    call costs ONE rung; expiries 1..6 count gbTimeouts 0x060F7785 up; the
 *    7th calls gTimeoutHdlr(sgbTimeoutCmd) -- cmd 0 (INIT) then 1 (UPDATE)
 *    on every later expiry, 3 (FREE) when the turn completes -- or, if the
 *    handler is NULL, the native drop (survivor "Outcome: Victory!"). The
 *    in-game handler 0x060240F0 (pool 0x060241D0 in packet_init) is the
 *    dlg_load -> app_fatal path. The timer restarts at each turn's gather
 *    (0x06045BEC). On a DEAD link the foreground is blocked inside
 *    XBExchangeGameData and the ladder cannot advance (the glue stall
 *    watchdog, 900 VBL, or the library's recovery bound halts instead), so
 *    the ladder is reached ONLY when exchanges complete but the peer's GAME
 *    sends no turn. No glue bound covered that case; this one does, in the
 *    game's own rung units, so its order against the native drop is
 *    structural, not a timing race:
 *      WC2G_TO_R14     (opt-in: #define WC2G_TO_MODE WC2G_TO_R14 before
 *                      including this header; the superseded R1.4 ruling):
 *                      pool 0x060241D0 = 0; the override word 0x060C87F4
 *                      (netgame_init: if != 0, glTimeoutTime = it, after
 *                      net_init's 100) = WC2G_R14_TIME_CS before
 *                      netgame_init(1); after every pfnRead the port calls
 *                      wc2g_r14_rung_check(gbTimeouts) and halts at rung
 *                      WC2G_R14_HALT_RUNG, one rung before the drop. The
 *                      game reads before it checks the expiry, so the watch
 *                      always sees rung 6 before rung 7 exists.
 *      WC2G_TO_HANDLER (default, the R2.1 ruling): pool 0x060241D0 -> the
 *                      glue's handler, which waits on INIT and halts after
 *                      WC2G_HDL_UPDATES further expiries (wc2g_to_on_cmd).
 *                      A non-NULL handler replaces the native drop entirely,
 *                      so a dropped opponent shows the error screen instead
 *                      of a one-sided "Victory!".
 *    Both halt no sooner than the dead-link watchdog (>= 900 VBL of silence)
 *    and never reach app_fatal or a one-sided Victory.
 *
 * 3. EXIT (D20, D23). The V-Blank-IN routine 0x0604A9C4 (SCU vector 0x40,
 *    level F per SCU_Manual Table 2.1, so SR.I = 15 per SH7604_Hardware
 *    l.5045) calls SYS_EXECDMP `**0x0600026C` through pool 0x0604AA48 from
 *    two loaders: 0x0604A9D8 on CD HIRQ DCHG (tray open, disc change) and
 *    0x0604AA04 on A+B+C+Start (pad 0x060FCFBC & 0x0F00) outside a match or
 *    in a demo. The pool word is a pointer to a pointer: the glue supplies a
 *    word holding &shim. The shim (wc2g_isr_action): no session -> the native
 *    EXECDMP (offline behaviour unchanged); halter shown -> ignore; session
 *    live -> wc2g_isr_note (stores only, single writer, never blocks). A
 *    foreground hook later reads the request (wc2g_exit_poll) and carries it
 *    on an EXCHANGED step so both consoles quit together:
 *      stream live    -> this console's packets become WC2G_K_EXIT
 *                        (wc2g_exit_out_kind) instead of stream slices;
 *                        every returned pair goes through wc2g_exit_on_pair
 *                        before wc2_net_pair. The first pair holding an EXIT
 *                        is the verdict (same pair on both consoles); both
 *                        then send EXIT until the first (EXIT, EXIT) pair =
 *                        DONE (same pair on both), so every packet still in
 *                        flight is (EXIT, EXIT) with info = the ordinal and
 *                        xb_quit_to_front's END barrier skips them as tails.
 *      choice screen  -> latch Quit in that protocol (rematch / setup).
 *      barrier / none -> defer; WC2G_EXIT_CARRY_VBLS after the request with
 *                        no carrier the port halts (never waits forever).
 *
 * 4. ALIGN (task-3 review I4). The map load after the setup hook (~980
 *    frames, per console) ends in run_game 0x06006694 at the call of
 *    packet_init 0x060241C4 through pool 0x06006924 (sole loader 0x0600682A),
 *    immediately before the priming gather loop 0x06006834 (the first turn).
 *    The port wraps that call: original, then, once per match
 *    (wc2g_align_due), wc2_net_leave() + a glue barrier of kind WC2G_K_ALIGN
 *    with data wc2g_align_hash() + wc2_net_enter(). The leave IS the
 *    alignment (LEFT only once both consoles send HOLD); its bound is the
 *    glue barrier bound (7200 live VBL -> D6015710 DETAIL 6), the barrier's
 *    the same (FFFFFD1B), so it halts, never hangs. The first turn's ladder
 *    then starts within one RTT on both consoles.
 */
#ifndef WC2_GUARD_H
#define WC2_GUARD_H

#include "xb_types.h"

/* ---- hook sites (pool words; sole loaders re-derived by the test) ---- */
#define WC2G_A_APP_FATAL        0x06046124UL  /* app_fatal(fmt, ...) */
#define WC2G_A_FATAL_POOL       0x06046170UL  /* -> 0x06004094 (display); loader 0x06046150 */
#define WC2G_A_FATAL_DISPLAY    0x06004094UL  /* (buf, len): trapa #0x8C write, returns */
#define WC2G_A_FATAL_SPIN       0x06046158UL  /* bra . */
#define WC2G_A_FATAL_MSG        0x00217080UL  /* formatted message buffer (r4 at the call) */
#define WC2G_A_EXECDMP_POOL     0x0604AA48UL  /* -> 0x0600026C; loaders 0x0604A9D8, 0x0604AA04 */
#define WC2G_A_SYS_EXECDMP      0x0600026CUL  /* SYS_EXECDMP = **0x0600026C (SEGA_SYS.H l.151) */
#define WC2G_A_VBLIN_ROUTINE    0x0604A9C4UL  /* V-Blank-IN body's exit checks */
#define WC2G_A_PKT_INIT_POOL    0x06006924UL  /* run_game -> packet_init; loader 0x0600682A */
#define WC2G_A_PKT_INIT         0x060241C4UL
#define WC2G_A_TIMEOUT_HDLR_POOL 0x060241D0UL /* packet_init -> gTimeoutHdlr; loader 0x060241C6 */
#define WC2G_A_TIMEOUT_HDLR     0x060240F0UL  /* native in-game handler (dlg_load -> fatal) */
#define WC2G_A_TIMEOUT_OVR      0x060C87F4UL  /* u32 override; sole reader netgame_init 0x0600898A */
#define WC2G_A_TIMEOUT_TIME     0x060FF34CUL  /* glTimeoutTime (cs); net_init writes 100 */
#define WC2G_A_TIMEOUTS         0x060F7785UL  /* gbTimeouts (u8) */
#define WC2G_A_INGAME           0x00216E6CUL  /* u32 in-match flag (run_game writes 1) */
#define WC2G_A_DEMO             0x060C9751UL  /* gbDemoMode (u8) */

/* Proposed port halter codes (task-5a report; the owner registers them in
 * PORT_HALTER.md and spells them in port.h): WC2_CODE(WC2G_CODE_FATAL) with
 * DETAIL = site index, WC2_CODE(WC2G_CODE_GUARD) with DETAIL = WC2G_GD_*. */
#define WC2G_CODE_FATAL         0x14u
#define WC2G_CODE_GUARD         0x15u
#define WC2G_GD_TIMEOUT         1u   /* the peer's game sent no turn (R1.4 watch or handler) */
#define WC2G_GD_EXIT_FLOW       2u   /* an exit pair with a foreign kind / ordinal */
#define WC2G_GD_EXIT_FORMAT     3u   /* an exit packet with bad magic / causes */
#define WC2G_GD_EXIT_LONG       4u   /* the exit drain exceeded WC2G_EXIT_DRAIN_MAX pairs */
#define WC2G_GD_EXIT_OVERDUE    5u   /* a tray/reset request found no carrier in time */
#define WC2G_GD_EXIT_STREAM     6u   /* a stream pair after the exit verdict */

/* ================================================================ FATAL */
#define WC2G_FATAL_N        65u
#define WC2G_FATAL_UNKNOWN  0xFFu       /* PR not a site return: not a site index */
#define WC2G_SITE_DLG_LOAD  62u         /* 0x060440E6 "dlg_load needs rewriting" (Task 5 RED path) */

/* The `jsr @Rn` PC of every app_fatal call, ascending (2.BIN, then 1.BIN). */
static const u32 wc2g_fatal_calls[WC2G_FATAL_N] = {
    0x002005FAUL, 0x00200752UL, 0x00201434UL, 0x002014CEUL, 0x002020ACUL,
    0x0020B670UL, 0x0020B718UL, 0x0020D96CUL, 0x0020E5E8UL, 0x0020E638UL,
    0x0020E6C8UL, 0x0020E738UL, 0x0020E9ECUL, 0x0020ECA0UL, 0x0020EFACUL,
    0x0020F064UL, 0x0020F0ACUL, 0x002103E0UL, 0x002113E0UL, 0x00211490UL,
    0x060049ACUL, 0x06008C58UL, 0x0600AEFAUL, 0x0600B752UL, 0x0600E94EUL,
    0x0601072AUL, 0x06012B46UL, 0x06014AEEUL, 0x06015BC2UL, 0x06015CACUL,
    0x0601660CUL, 0x06017F8EUL, 0x06017FE6UL, 0x0601AE00UL, 0x06023DF0UL,
    0x0602491EUL, 0x06027282UL, 0x060274FEUL, 0x06029422UL, 0x0602C52CUL,
    0x0602C554UL, 0x0602C6CAUL, 0x0602C706UL, 0x0602C7E6UL, 0x0602C822UL,
    0x0602D7D6UL, 0x06039FDEUL, 0x06041FE8UL, 0x0604233AUL, 0x060423C0UL,
    0x06042468UL, 0x060425A2UL, 0x060428A2UL, 0x06042B68UL, 0x06043082UL,
    0x060430E0UL, 0x06043202UL, 0x06043C74UL, 0x06043D3EUL, 0x06043D6EUL,
    0x06043EC0UL, 0x060440E6UL, 0x06044452UL, 0x060445E4UL, 0x060446BCUL,
};

/* pr = app_fatal's saved PR (@r15 at the redirected display call). */
static inline u32 wc2g_fatal_site(u32 pr)
{
    u32 call = (pr - 4u) & 0xFFFFFFFFUL, i;
    for (i = 0; i < WC2G_FATAL_N; i++)
        if (wc2g_fatal_calls[i] == call)
            return i + 1u;
    return WC2G_FATAL_UNKNOWN;
}

/* First 4 bytes of the formatted message, big-endian (a probe word). */
static inline u32 wc2g_be32(const u8 *b)
{
    const volatile u8 *p = b;
    return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3];
}

/* ============================================================== TIMEOUT */
#define WC2G_TO_R14         0u
#define WC2G_TO_HANDLER     1u
#ifndef WC2G_TO_MODE
#define WC2G_TO_MODE        WC2G_TO_HANDLER
#endif

#define WC2G_LADDER_RUNGS   7u      /* expiries 1..6 count, the 7th = handler or drop */
#define WC2G_TO_CMD_INIT    0u
#define WC2G_TO_CMD_UPDATE  1u
#define WC2G_TO_CMD_FREE    3u
#define WC2G_GUARD_MIN_VBLS 900u    /* = XB_DH_STALL_VBLS: never halt sooner than the
                                       dead-link watchdog */
/* one rung lasts more than T cs = more than T * 3 / 5 VBL (clock = VBL * 100 / 60) */
#define WC2G_RUNG_MIN_VBLS(t_cs)   (((t_cs) * 3u) / 5u)

/* R1.4 */
#define WC2G_R14_TIME_CS    250u    /* > 127: needs the u32 override word, not net_init's imm8 */
#define WC2G_R14_HALT_RUNG  6u      /* gbTimeouts == 6: the next expiry would drop */
#define WC2G_R14_HALT_MIN_VBLS  (WC2G_R14_HALT_RUNG * WC2G_RUNG_MIN_VBLS(WC2G_R14_TIME_CS))
#define WC2G_R14_DROP_MIN_VBLS  (WC2G_LADDER_RUNGS * WC2G_RUNG_MIN_VBLS(WC2G_R14_TIME_CS))

/* 1 = halt now. Call after every pfnRead (the gather's only glue entry). */
static inline u32 wc2g_r14_rung_check(u32 timeouts)
{
    return (timeouts & 0xFFu) >= WC2G_R14_HALT_RUNG;
}

/* HANDLER */
#define WC2G_HDL_TIME_CS    100u    /* the native value: no override needed */
#define WC2G_HDL_UPDATES    8u      /* INIT (7th expiry) + 8 UPDATEs = 15 expiries */
#define WC2G_HDL_HALT_MIN_VBLS  ((WC2G_LADDER_RUNGS + WC2G_HDL_UPDATES) * \
                                 WC2G_RUNG_MIN_VBLS(WC2G_HDL_TIME_CS))

#define WC2G_TA_WAIT        0u      /* return to the game: it keeps waiting */
#define WC2G_TA_HALT        1u      /* halt WC2_CODE(WC2G_CODE_GUARD) DETAIL WC2G_GD_TIMEOUT */

struct wc2g_to {
    u32 active;                     /* INIT seen, not yet FREEd */
    u32 updates;
    u32 inits, frees;               /* diagnostics */
};

static inline void wc2g_to_init(struct wc2g_to *t)
{
    xb_zero(t, sizeof *t);
}

/* The game's gTimeoutHdlr(cmd). Any command outside the traced protocol halts. */
static inline u32 wc2g_to_on_cmd(struct wc2g_to *t, u32 cmd)
{
    cmd &= 0xFFu;
    if (cmd == WC2G_TO_CMD_INIT) {
        t->active = 1;
        t->updates = 0;
        t->inits++;
        return WC2G_TA_WAIT;
    }
    if (cmd == WC2G_TO_CMD_UPDATE) {
        if (!t->active)
            return WC2G_TA_HALT;
        t->updates++;
        return t->updates >= WC2G_HDL_UPDATES ? WC2G_TA_HALT : WC2G_TA_WAIT;
    }
    if (cmd == WC2G_TO_CMD_FREE) {
        t->active = 0;
        t->frees++;
        return WC2G_TA_WAIT;
    }
    return WC2G_TA_HALT;
}

/* ================================================================= EXIT */
#define WC2G_K_ALIGN        0x69u   /* port kinds in use: 0x60/0x61 stream (wc2_net.h),
                                       0x62-0x65 + 0x68 lobby (wc2_setup.h),
                                       0x66/0x67 rematch (wc2_rematch.h) */
#define WC2G_K_EXIT         0x6Au
#define WC2G_K_NET          0x60u   /* = wc2_net.h WC2_K_NET */
#define WC2G_K_HOLD         0x61u   /* = wc2_net.h WC2_K_HOLD */
#define WC2G_PKT_MAGIC      0x58000000UL  /* 'X' in pad_a's high byte */

#define WC2G_X_TRAY         1u      /* HIRQ DCHG: tray opened / disc changed */
#define WC2G_X_RESET        2u      /* A+B+C+Start (outside a match / in a demo) */
#define WC2G_X_OTHER        4u      /* any other caller of the EXECDMP word */
#define WC2G_X_QUIT         8u      /* Task 5b: a player's quit in a match (pause menu
                                       End Scenario online, R2.3) -- a foreground request */
#define WC2G_X_ALL          15u
#define WC2G_PR_DCHG        0x0604A9E0UL  /* PR after jsr @r1 at 0x0604A9DC */
#define WC2G_PR_RESET       0x0604AA0CUL  /* PR after jsr @r1 at 0x0604AA08 */

#define WC2G_IA_NATIVE      0u      /* no session: call SYS_EXECDMP (native behaviour) */
#define WC2G_IA_FLAG        1u      /* session live: wc2g_isr_note, return */
#define WC2G_IA_IGNORE      2u      /* the halter owns the screen: keep it for the photo */

static inline u32 wc2g_isr_action(u32 active, u32 halted)
{
    if (halted)
        return WC2G_IA_IGNORE;
    return active ? WC2G_IA_FLAG : WC2G_IA_NATIVE;
}

/* the shim's return address (__builtin_return_address(0)) -> cause */
static inline u32 wc2g_isr_cause(u32 pr)
{
    pr &= 0xFFFFFFFFUL;
    if (pr == WC2G_PR_DCHG)
        return WC2G_X_TRAY;
    if (pr == WC2G_PR_RESET)
        return WC2G_X_RESET;
    return WC2G_X_OTHER;
}

/* Written ONLY by the shim (interrupt or the TGQ foreground caller), read by
 * the foreground: plain word stores, no read-modify-write of a shared word. */
struct wc2g_isr {
    volatile u32 tray, reset, other;
    volatile u32 at;                /* xb_g.vbl at the first request */
    volatile u32 n;                 /* shim calls that stored */
};

static inline void wc2g_isr_init(struct wc2g_isr *f)
{
    f->tray = 0; f->reset = 0; f->other = 0; f->at = 0; f->n = 0;
}

static inline void wc2g_isr_note(struct wc2g_isr *f, u32 cause, u32 vbl)
{
    if (!f->tray && !f->reset && !f->other)
        f->at = vbl & 0xFFFFFFFFUL;
    if (cause == WC2G_X_TRAY)
        f->tray = 1;
    else if (cause == WC2G_X_RESET)
        f->reset = 1;
    else
        f->other = 1;
    f->n = f->n + 1u;
}

static inline u32 wc2g_isr_causes(const struct wc2g_isr *f)
{
    return (f->tray ? WC2G_X_TRAY : 0u) | (f->reset ? WC2G_X_RESET : 0u) |
           (f->other ? WC2G_X_OTHER : 0u);
}

/* foreground contexts */
#define WC2G_CX_NONE        0u      /* a hook with no exchange of its own */
#define WC2G_CX_STREAM      1u      /* the game stream is live (frame / load / read pump) */
#define WC2G_CX_CHOICE      2u      /* rematch or setup choice screen */
#define WC2G_CX_BARRIER     3u      /* inside a glue barrier / leave */

#define WC2G_XA_NONE        0u
#define WC2G_XA_SEND        1u      /* wc2g_exit_request: packets become EXIT */
#define WC2G_XA_LATCH_QUIT  2u      /* latch Quit in the choice protocol */
#define WC2G_XA_DEFER       3u
#define WC2G_XA_OVERDUE     4u      /* halt WC2G_GD_EXIT_OVERDUE */

#define WC2G_EXIT_CARRY_VBLS 7200u  /* = XB_BARRIER_TIMEOUT_VBLS: any deferring context ends
                                       within it, or itself halts */

/* causes / at = one request source (the ISR flag, or the foreground's own) */
static inline u32 wc2g_exit_action(u32 causes, u32 at, u32 ctx, u32 now_vbl)
{
    if (!causes)
        return WC2G_XA_NONE;
    if (((now_vbl - at) & 0xFFFFFFFFUL) > WC2G_EXIT_CARRY_VBLS)
        return WC2G_XA_OVERDUE;
    if (ctx == WC2G_CX_STREAM)
        return WC2G_XA_SEND;
    if (ctx == WC2G_CX_CHOICE)
        return WC2G_XA_LATCH_QUIT;
    return WC2G_XA_DEFER;
}

static inline u32 wc2g_exit_poll(const struct wc2g_isr *f, u32 ctx, u32 now_vbl)
{
    return wc2g_exit_action(wc2g_isr_causes(f), f->at, ctx, now_vbl);
}

/* Task 5b: requests raised by the FOREGROUND (the pause menu's End Scenario,
 * the in-match A+B+C+Start seen at H-END). Its own struct, so the ISR flag
 * keeps a single writer. */
struct wc2g_freq {
    u32 causes;
    u32 at;                         /* xb_g.vbl at the first request */
};

static inline void wc2g_freq_init(struct wc2g_freq *q)
{
    q->causes = 0;
    q->at = 0;
}

static inline void wc2g_freq_note(struct wc2g_freq *q, u32 cause, u32 vbl)
{
    if (!q->causes)
        q->at = vbl & 0xFFFFFFFFUL;
    q->causes |= cause & WC2G_X_ALL;
}

/* Both sources: an overdue one wins (halt), else the context's action.
 * *causes = the union, for wc2g_exit_request / the lobby quit bit. */
static inline u32 wc2g_exit_poll2(const struct wc2g_isr *f, const struct wc2g_freq *q,
                                  u32 ctx, u32 now_vbl, u32 *causes)
{
    u32 a = wc2g_exit_poll(f, ctx, now_vbl);
    u32 b = wc2g_exit_action(q->causes, q->at, ctx, now_vbl);
    *causes = wc2g_isr_causes(f) | q->causes;
    if (a == WC2G_XA_OVERDUE || b == WC2G_XA_OVERDUE)
        return WC2G_XA_OVERDUE;
    return a != WC2G_XA_NONE ? a : b;
}

/* Task 5b, F6 (integration-rehearsal.md): the context comes from the STATE
 * (is the game stream live? is the lobby live?), never from which hook asks:
 * the frame / load hooks also run after the stream has LEFT (post-match),
 * where an EXIT packet is never carried. */
static inline u32 wc2g_exit_ctx(u32 stream_live, u32 lobby_live)
{
    if (stream_live)
        return WC2G_CX_STREAM;
    if (lobby_live)
        return WC2G_CX_CHOICE;
    return WC2G_CX_NONE;
}

/* The lobby carrier (CHOICE context in the setup screens and the map-load
 * lobby, wc2_setup.h): bit 9 of a lobby data word. wc2su_lstate reads the
 * low byte and WC2SU_LCLEAN is bit 8, so the bit changes no lobby class.
 * Decided on the RETURNED pair: either word carries it -> both consoles quit
 * on the same pair, and the lobby packets still in flight are barrier-class
 * tails that xb_quit_to_front's END barrier skips. */
#define WC2G_LOBBY_QUIT     0x200u
static inline u32 wc2g_lobby_quit(u32 mw, u32 sw)
{
    return ((mw | sw) & WC2G_LOBBY_QUIT) != 0u;
}

/* ---- the exchanged exit (stream context) ---- */
#define WC2G_XP_IDLE        0u
#define WC2G_XP_SENDING     1u      /* we requested: our packets are EXIT */
#define WC2G_XP_DRAIN       2u      /* verdict seen: EXIT until (EXIT, EXIT) */
#define WC2G_XP_DONE        3u      /* both consoles quit now (xb_quit_to_front) */

#define WC2G_XR_STREAM      0u      /* not an exit pair: wc2_net_pair as usual */
#define WC2G_XR_DRAIN       1u      /* consumed: keep exchanging */
#define WC2G_XR_DONE        2u
#define WC2G_XR_FLOW        3u
#define WC2G_XR_FORMAT      4u
#define WC2G_XR_LONG        5u
/* Mixed pairs after the verdict = the other console's packets already in
 * flight when the verdict pair returned: q + 1 at queue depth q (q <= 32,
 * 5-bit queue index, findings-03 App. D). */
#define WC2G_EXIT_DRAIN_MAX 64u

struct wc2g_exit {
    u32 phase;
    u32 causes;                     /* ours (sent) */
    u32 cause_m, cause_s;           /* from the verdict pair (DIAL / WAIT) */
    u32 verdict_step, done_step;    /* exchange index of the verdict / DONE pair */
    u32 drain_pairs;
};

static inline void wc2g_exit_init(struct wc2g_exit *x)
{
    xb_zero(x, sizeof *x);
}

static inline void wc2g_exit_request(struct wc2g_exit *x, u32 causes)
{
    if (x->phase != WC2G_XP_IDLE)
        return;
    x->causes = causes & WC2G_X_ALL;
    x->phase = WC2G_XP_SENDING;
}

static inline u32 wc2g_exit_out_kind(const struct wc2g_exit *x, u32 stream_kind)
{
    return x->phase >= WC2G_XP_SENDING ? WC2G_K_EXIT : stream_kind;
}

/* data32 (pad_a << 16 | pad_b) of an EXIT packet; info = the ordinal, check = 0 */
static inline u32 wc2g_exit_out_data(const struct wc2g_exit *x)
{
    return WC2G_PKT_MAGIC | (x->causes << 16);
}

static inline u32 wc2g_exit_decode(u32 d, u32 *causes)
{
    d &= 0xFFFFFFFFUL;
    if ((d & 0xFF00FFFFUL) != WC2G_PKT_MAGIC || ((d >> 16) & 0xFFu) > WC2G_X_ALL)
        return 1;
    *causes = (d >> 16) & 0xFFu;
    return 0;
}

/* One returned pair (never a prefill copy). m = DIAL's packet, s = WAIT's,
 * identical on both consoles at the same exchange `step`. */
static inline u32 wc2g_exit_on_pair(struct wc2g_exit *x, u32 mk, u32 sk, u32 mi, u32 si,
                                    u32 ord, u32 m_data, u32 s_data, u32 step)
{
    u32 mx = (mk == WC2G_K_EXIT), sx = (sk == WC2G_K_EXIT);
    u32 ms = (mk == WC2G_K_NET || mk == WC2G_K_HOLD), ss = (sk == WC2G_K_NET || sk == WC2G_K_HOLD);
    u32 cm = 0, cs = 0;

    if (!mx && !sx)
        return x->phase >= WC2G_XP_DRAIN ? WC2G_XR_FLOW : WC2G_XR_STREAM;
    if (!(mx || ms) || !(sx || ss))
        return WC2G_XR_FLOW;
    ord &= 0xFFu;
    if ((mi & 0xFFu) != ord || (si & 0xFFu) != ord)
        return WC2G_XR_FLOW;
    if ((mx && wc2g_exit_decode(m_data, &cm)) || (sx && wc2g_exit_decode(s_data, &cs)))
        return WC2G_XR_FORMAT;
    if (x->phase == WC2G_XP_DONE)
        return WC2G_XR_DONE;
    if (x->phase != WC2G_XP_DRAIN) {
        x->phase = WC2G_XP_DRAIN;
        x->verdict_step = step & 0xFFFFFFFFUL;
        x->cause_m = cm;
        x->cause_s = cs;
    }
    if (mx && sx) {
        x->phase = WC2G_XP_DONE;
        x->done_step = step & 0xFFFFFFFFUL;
        return WC2G_XR_DONE;
    }
    x->drain_pairs++;
    return x->drain_pairs > WC2G_EXIT_DRAIN_MAX ? WC2G_XR_LONG : WC2G_XR_DRAIN;
}

/* ================================================================ ALIGN */
struct wc2g_align {
    u32 armed;
    u32 runs;
};

static inline void wc2g_align_init(struct wc2g_align *a)
{
    a->armed = 0;
    a->runs = 0;
}

/* At every session apply (the setup hook of each match, rematch included). */
static inline void wc2g_align_arm(struct wc2g_align *a)
{
    a->armed = 1;
}

/* At the packet_init hook: 1 exactly once per armed match, online only. */
static inline u32 wc2g_align_due(struct wc2g_align *a, u32 active, u32 halted, u32 demo)
{
    if (!a->armed)
        return 0;
    a->armed = 0;
    if (!active || halted || demo)
        return 0;
    a->runs++;
    return 1;
}

/* data32 of the WC2G_K_ALIGN barrier (CMP_HASH | CMP_CHECK): 'A', match
 * ordinal, map file number (gwMapHdrFileNo 0x060D5480). */
static inline u32 wc2g_align_hash(u32 map, u32 match)
{
    return 0x41000000UL | ((match & 0xFFu) << 16) | (map & 0xFFFFu);
}

/* =============================================================== DIALOG */
/* Task 5b, plan R2.3 / audit D10, D15, D20: online the in-game Pause Menu
 * (dialog 12) leads only back to the game or out to the network on BOTH consoles.
 * Static, 1.BIN [S] (task-5 report §2): new_game stores
 * default_dialog_handler 0x0601670C into the handler slot 0x00216E80 from
 * pool 0x06015FC8 (sole loader 0x06015EE8); the handler is (id r4, ret r5).
 * Dialog 12 dispatches on ret through the table at 0x060167D4: 3 Options
 * (activate 16), 18 Load (activate 14), 19 Save (activate 13), 20 End
 * Scenario (activate gbCustomGame ? 20 : 21), 21 Return (r10 = 1: close,
 * 0x06016BE0), 26 Password (cheat string, gwGameMode 5, packet 0x24).
 * Dialogs 20 and 21 (table entries 8, 9 -> 0x060168D0): a ret of 44..46
 * (Restart / Surrender / Quit) stores last_opt 0x060D75D0 and opens a
 * confirm alert; the alert returns 0x8000 | button: 0x8002 acts on last_opt
 * (44: gbCustomGame = 0 + mode 5; 45: do_loss_dlg 0x00204190; 46: mode 4),
 * any other 0x8000 | x only closes the alert (0x060168D8-0x060168E6). */
#define WC2G_A_DLG_POOL         0x06015FC8UL  /* -> 0x0601670C; loader 0x06015EE8 */
#define WC2G_A_DLG_HANDLER      0x0601670CUL  /* default_dialog_handler(id, ret) */
#define WC2G_A_LAST_OPT         0x060D75D0UL
#define WC2G_DLG_OPTIONS        12u
#define WC2G_DLG_END_CUSTOM     20u
#define WC2G_DLG_END_CAMPAIGN   21u
#define WC2G_RET_LOAD           18u
#define WC2G_RET_SAVE           19u
#define WC2G_RET_END            20u
#define WC2G_RET_RETURN         21u
#define WC2G_RET_PASSWORD       26u
#define WC2G_ALERT_YES          0x8002u
#define WC2G_ALERT_CLOSE        0x8001u   /* any 0x8000 | x != 0x8002: close only */
#define WC2G_OPT_RESTART        44u
#define WC2G_OPT_SURRENDER      45u       /* stays native: mode 7 -> netgame_end_game */
#define WC2G_OPT_QUIT           46u

/* The ret to hand the native handler; *quit = 1: request the exchanged quit
 * (WC2G_X_QUIT). Offline: unchanged. */
static inline u32 wc2g_dialog_ret(u32 online, u32 id, u32 ret, u32 last_opt, u32 *quit)
{
    *quit = 0;
    if (!online)
        return ret;
    if (id == WC2G_DLG_OPTIONS) {
        if (ret == WC2G_RET_LOAD || ret == WC2G_RET_SAVE || ret == WC2G_RET_PASSWORD)
            return WC2G_RET_RETURN;
        if (ret == WC2G_RET_END) {
            *quit = 1;
            return WC2G_RET_RETURN;
        }
        return ret;
    }
    if ((id == WC2G_DLG_END_CUSTOM || id == WC2G_DLG_END_CAMPAIGN) && ret == WC2G_ALERT_YES) {
        if (last_opt == WC2G_OPT_RESTART)
            return WC2G_ALERT_CLOSE;
        if (last_opt == WC2G_OPT_QUIT) {
            *quit = 1;
            return WC2G_ALERT_CLOSE;
        }
    }
    return ret;
}

/* The pause lock (D10 fix 1). activate_dialog 0x00210624 stores
 * gbPauseGame 0x060FBD2E = 1 at 0x0021075A whenever the in-game flag
 * 0x00216E6C is set, with no gbMultiPlayer test, and game_unit_loop returns
 * early while it is set: online, the console that opens any in-game dialog
 * would stop its simulation while the peer keeps simulating the same turns.
 * Its three entry pools (each with one loader) are wrapped; online the
 * wrapper clears the byte after the original call. */
#define WC2G_A_ACTIVATE_DLG     0x00210624UL
#define WC2G_A_ACT_POOL_DLG     0x06016948UL  /* loader 0x0601675C (default_dialog_handler) */
#define WC2G_A_ACT_POOL_WRAP    0x00210868UL  /* loader 0x0021084A (wrapper 0x00210848, 12 callers) */
#define WC2G_A_ACT_POOL_MENU    0x00210E90UL  /* loader 0x00210DB2 (menu runner 0x00210D68) */
#define WC2G_A_PAUSE            0x060FBD2EUL  /* gbPauseGame (u8) */
static inline u32 wc2g_pause_clear(u32 online)
{
    return online != 0u;
}

/* ============================================================ END CAUSE */
/* Task 5b, audit D20 fix row 6 (intro-skip-readers.md §1): netgame_end_game
 * 0x06008F80 (pool 0x06004AEC, sole loader 0x06004A62, the last call of the
 * GAME_NEW case after run_game returns) is reached by every exit from a
 * match. Classify the cause there, before the original runs:
 *   gwGameMode 0x060F682C != 4         -> the match ended (victory, defeat,
 *                                         Surrender): both consoles get here
 *   == 4 and the reset guard 0x060D3100 -> the in-match A+B+C+Start detector
 *                                         0x06048448 (mode 4 + guard = 1) on
 *                                         THIS console only
 *   == 4, guard 0                       -> a local quit to the title (the
 *                                         native End Scenario Quit, refused
 *                                         online by wc2g_dialog_ret; kept
 *                                         as a backstop) */
#define WC2G_A_END_GAME_POOL    0x06004AECUL  /* = WC2RM_A_END_GAME_POOL */
#define WC2G_A_END_GAME         0x06008F80UL
#define WC2G_A_GAME_MODE        0x060F682CUL  /* gwGameMode (u16) */
#define WC2G_A_RESET_GUARD      0x060D3100UL  /* u32 */
#define WC2G_MODE_TITLE         4u
#define WC2G_EC_MATCH           0u
#define WC2G_EC_RESET           1u
#define WC2G_EC_QUIT            2u
static inline u32 wc2g_end_cause(u32 mode, u32 reset_guard)
{
    if ((mode & 0xFFFFu) != WC2G_MODE_TITLE)
        return WC2G_EC_MATCH;
    return reset_guard ? WC2G_EC_RESET : WC2G_EC_QUIT;
}

/* the exit cause a local end carries (0 = none: the normal match end) */
static inline u32 wc2g_end_exit_cause(u32 ec)
{
    if (ec == WC2G_EC_RESET)
        return WC2G_X_RESET;
    if (ec == WC2G_EC_QUIT)
        return WC2G_X_QUIT;
    return 0u;
}

/* ========================================================== POST-MATCH */
/* Task 5b (integration-rehearsal F2): after the match the glue is in a long
 * operation (xb_long_op_begin at H-END); once the first keepalive has run
 * the watchdog limit drops to xb_ka_limit(rtt) = 8 (rtt + 2) + 120 VBL
 * (glue/session_logic.h), so every post-match loop that can run long pumps a
 * keepalive, paced like the stream (one per WC2G_KA_VBLS after the previous
 * returned: D26, an exchange per VBL overran the 16-B FIFO in Task 3). */
#define WC2G_KA_VBLS            2u
static inline u32 wc2g_ka_due(u32 active, u32 halted, u32 in_long_op, u32 now_vbl, u32 last_vbl)
{
    return active && !halted && in_long_op && ((now_vbl - last_vbl) & 0xFFFFFFFFUL) >= WC2G_KA_VBLS;
}

/* Task 5c (D23): the keepalive inside GFS_Fread's wait loop 0x06055DC0 (pool
 * 0x06055E58 -> the server step 0x0605613C). That loop runs with SR.I = 0
 * (measured: 723/723 samples, five 6b runs; no ldc/stc sr in 0x06055DC0..
 * 0x06055E52), but the reads under it mask (SR 0x1F0 measured inside 0x060552xx):
 * a call that arrives with SR.I = 15 passes through (no keepalive). The core's
 * other no-tick conditions (ISR context, !xb_g.service) still halt D6000004 in
 * xb_keepalive -> can_block, as for every other pump. The port also tests SR
 * before this helper to count the masked call; the helper's own SR clause is
 * defence in depth (host-tested, ka.gfs_masked_passes). */
static inline u32 wc2g_gfs_ka_due(u32 active, u32 halted, u32 in_long_op, u32 now_vbl, u32 last_vbl, u32 sr)
{
    return (sr & 0xF0u) != 0xF0u &&
           wc2g_ka_due(active, halted, in_long_op, now_vbl, last_vbl);
}

/* F8 (task5b-inputs.md): in handler mode the 7th-expiry branch of
 * get_all_player_msgs calls the glue handler, which halts (noreturn) on
 * WC2G_TA_HALT; only a WAIT return falls through to 0x060456FA, where the
 * gate byte 0x060F6F1E (and +11 / +17) decides whether drop_dead_player
 * 0x06045558 runs for every N_VALID node with no message. The port peeks
 * the three bytes on every handler call (a diagnostic, read by the paired
 * run), so a non-zero gate is measured, not assumed. */
#define WC2G_A_DROP_GATE        0x060F6F1EUL
#define WC2G_A_DROP_DEAD        0x06045558UL
#define WC2G_GD_DROP_GATE       7u   /* review I-7: the native drop walk would run next */

/* Review I-7 (fix round 1): the walk at 0x060456FA runs when the gate byte is
 * non-zero and (+11 or +17) is non-zero (1.BIN 0x060456FA-0x06045716, re-read
 * by tests/test_wc2_guard.py). Its writers are computed and unenumerated, so
 * instead of assuming the gate stays 0 the handler checks it on EVERY call:
 * a WAIT that would fall into the walk becomes a halt (DETAIL 7), never a
 * dropped peer and a one-sided Victory. */
static inline u32 wc2g_drop_gate_open(u32 b0, u32 b11, u32 b17)
{
    return (b0 & 0xFFu) && ((b11 & 0xFFu) || (b17 & 0xFFu));
}

/* r = wc2g_to_on_cmd's answer; b0/b11/b17 = the gate bytes now */
static inline u32 wc2g_to_action(u32 r, u32 b0, u32 b11, u32 b17)
{
    if (r == WC2G_TA_WAIT && wc2g_drop_gate_open(b0, b11, b17))
        return WC2G_TA_HALT;
    return r;
}

/* ========================================================= UI DESELECT */
/* RC U1 (docs/wc2/unit-ui-write-audit.md §3) [S]: the pad right-click handler 0x0602BA2C calls
 * deselect_unit 0x0602DF60 (pools 0x0602BD1C, loaders 0x0602BCCE / 0x0602BCEE; 0x0602C008, loader
 * 0x0602BF56) and deselect_all_units 0x0602E02C (pool 0x0602C224, loader 0x0602C128) directly.
 * deselect_unit NULLs the unit in gSelected[8][16] 0x060F60D8 for EVERY player (0x0602DF6A-0x0602DF9A),
 * then clears its SF_SELECTED bit and the local gpNewUnits 0x060FBB18 entry, with no packet; the packet
 * process applies every order but build to gSelected[sender], so a later order forks. Online: the native
 * call still runs (every local UI effect), the shared table is put back as it was, and the new local
 * selection (gpNewUnits, compacted) goes out by PM_SELECT through upacket_select_units 0x06024BC8 (the
 * path the game's own select_units / status_deselect_unit use), so gSelected changes on both consoles on
 * the same turn. Offline: the native call only. Returns the count sent, WC2G_DESEL_NATIVE offline. */
#define WC2G_A_SELECTED         0x060F60D8UL  /* gSelected[8][16] TUnit *, 512 B */
#define WC2G_SEL_WORDS          128u
#define WC2G_A_NEWUNITS         0x060FBB18UL  /* gpNewUnits[16], this console's selection */
#define WC2G_NEW_WORDS          16u
#define WC2G_A_DESELECT         0x0602DF60UL  /* deselect_unit(pUnit) */
#define WC2G_A_DESELECT_ALL     0x0602E02CUL  /* deselect_all_units() */
#define WC2G_A_SELECT_SEND      0x06024BC8UL  /* upacket_select_units(n, ppUnits): PM_SELECT (0x1B) */
#define WC2G_DESEL_NATIVE       0xFFFFFFFFUL
typedef void (*wc2g_desel_fn)(u32 unit);
typedef void (*wc2g_desel_all_fn)(void);
typedef void (*wc2g_select_send_fn)(u32 n, const u32 *units);

static inline u32 wc2g_ui_desel(u32 online, u32 all, u32 unit, volatile u32 *sel, const volatile u32 *nu,
                                u32 *save, u32 *list, wc2g_desel_fn desel, wc2g_desel_all_fn desel_all,
                                wc2g_select_send_fn send)
{
    u32 i, n = 0;

    if (!online) {
        if (all)
            desel_all();
        else
            desel(unit);
        return WC2G_DESEL_NATIVE;
    }
    for (i = 0; i < WC2G_SEL_WORDS; i++)
        save[i] = sel[i];
    if (all)
        desel_all();
    else
        desel(unit);
    for (i = 0; i < WC2G_SEL_WORDS; i++)
        sel[i] = save[i];
    for (i = 0; i < WC2G_NEW_WORDS; i++)
        if (nu[i])
            list[n++] = nu[i];
    send(n, list);
    return n;
}

/* ===================================================== STATS AUTO-DISMISS */
/* RC round 2 (docs/wc2/stats-autodismiss-design.md (c1), final-review.md I-4) [S]: the stats screen 0x002052A4
 * loops until its page (stack sp+92) is 0xFF, set only by a pad-event edge; there is no native timeout, so an
 * absent player left both consoles on error screens (FFFFFD1B / D6000007). Each iteration calls the input step
 * 0x06048448 through pool 0x00205D18 (sole loader 0x00205CDA), then reads the event flag 0x060D30F8 and, if set,
 * the event word 0x060F4BE8 (0x00205CEC-0x00205D2C), and acts on an edge (word != the previous one).
 * The event word is the RAW SMPC pad word, ACTIVE-LOW (0 = pressed): the parser 0x06048338 / 0x06048040 stores
 * (byte0 << 8) | (byte1 & 0xF8) there (0x060480A2-0x060480AA) and the inverted active-high copy at 0x060FCFBC.
 * byte0 = Right Left Down Up Start A C B, so the loop's arms are Left 0x4000 -> page 0, Right 0x8000 -> page 2,
 * C 0x0200 -> page 0xFF (exit), each taken when its bit is CLEAR (0x00205D4E, 0x00205D64, 0x00205DBC).
 * (The design doc's 0x0200 / 0x8200 values read the word as active-high: they would press every button but C.)
 * Online, from the first stats iteration of a match, after WC2G_STATS_AUTO_VBLS (20 s) every iteration's word
 * is "C pressed, all else released", alternating with a second such value (L shoulder 0x0008 also pressed) so
 * each injection is an edge whatever the previous word was. The V-Blank-OUT ISR (SYS_SETSINT(0x41, 0x0604AA94)
 * -> 0x06004490 -> 0x06048324 -> 0x06048338) also writes both words every frame; one landing between the
 * wrapper and the read costs one iteration, the next iteration injects again. Returns the word, 0 = none. */
#define WC2G_A_EVENT_STEP       0x06048448UL  /* the stats loop's input step (pool 0x00205D18) */
#define WC2G_A_EV_WORD          0x060F4BE8UL  /* raw active-low pad event word */
#define WC2G_A_EV_FLAG          0x060D30F8UL  /* event present */
#define WC2G_STATS_AUTO_VBLS    1200u         /* 20 s at 60 Hz (xb_g.vbl) */
#define WC2G_EV_DISMISS         0xFDF8u       /* idle 0xFFF8 with C (0x0200) pressed */
#define WC2G_EV_DISMISS2        0xFDF0u       /* + L shoulder (0x0008): not read by the stats loop */
struct wc2g_stats {
    u32 armed, t0, n, injected;
};

static inline void wc2g_stats_reset(struct wc2g_stats *s)
{
    s->armed = 0;
    s->t0 = 0;
    s->n = 0;
    s->injected = 0;
}

static inline u32 wc2g_stats_auto(struct wc2g_stats *s, u32 online, u32 in_long_op, u32 now)
{
    if (!online || !in_long_op)
        return 0;
    if (!s->armed) {
        s->armed = 1;
        s->t0 = now;
        return 0;
    }
    if (((now - s->t0) & 0xFFFFFFFFUL) < WC2G_STATS_AUTO_VBLS)
        return 0;
    s->injected++;
    return (s->n++ & 1u) ? WC2G_EV_DISMISS2 : WC2G_EV_DISMISS;
}

#endif
