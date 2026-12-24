/*
 * port.c -- WarCraft II: The Dark Saga (USA) the network port (fills glue/port.h).
 *
 * Task 3 of the 1-vs-1 plan (docs/superpowers/plans/2026-10-29-warcraft2-network.md,
 * Revision R1.1/R1.3): the game's OWN network lockstep runs over the network.
 * Task 4b: the session opens at boot (D18) and the host's Custom Scenario
 * choices plus each console's own race go through the setup handshake
 * (wc2_setup.h) before Start Game.
 *
 * Hooks (games/warcraft2.yaml patches; each pool literal's sole loader is
 * re-derived in NOTES.md "Task 3 hooks" / "Task 4b hooks"):
 *  - 1.BIN pool 0x06044770 (net_init case 1) -> wc2_net_vtable (wc2_net.c).
 *  - 1.BIN pool 0x06005050 (main dispatcher mode 8 -> the intro 0x00212014)
 *    -> wc2_intro_hook: span checksum, session bring-up (HELLO, DIAL seed,
 *    SEED). Online the intro (logos, language screen, FMV) is not run: the
 *    dispatcher then sets mode 4 exactly as on its native cheat-skip path.
 *  - 1.BIN pool 0x0603A650 (title_menus, mode 4, not MP -> main menu
 *    0x0020A3A8) -> wc2_title_hook: online, the Custom Scenario screen
 *    0x00209E60(0, 0) directly (the main menu's own id-5 call, 0x0020A528).
 *  - 1.BIN pool 0x0603A600 and 2.BIN pool 0x002110C8 (attract start
 *    0x06013684) -> wc2_attract_hook: online 0 (D13).
 *  - 2.BIN pool 0x00210ED0 (the menu runner's BUP_Stat 0x06049294) ->
 *    wc2_bup_hook: online 0, no format prompt (D1).
 *  - 2.BIN pool 0x0021109C (the menu runner's frame wait 0x06004670) ->
 *    wc2_menu_frame_hook: one lobby exchange per >= 2 VBL in every menu;
 *    WAIT's forced menu exit once DIAL has started.
 *  - 2.BIN pool 0x0020A0EC (Custom Scenario's menu-runner calls, menus 4/6)
 *    -> wc2_cs_menu; 2.BIN pool 0x0020A380 (Custom Settings, menu 5) ->
 *    wc2_dlg_menu: the online locks, DIAL's Start check, the handshake.
 *  - 1.BIN pool 0x06015D38 (new_game -> netgame_setup_players, after
 *    map_load_1) -> wc2_setup_players_hook: D13 predicate, the ARRIVED lobby
 *    alignment, the race check, stream begin, the saturn-map §2.3 end state.
 *  - 1.BIN pool 0x060063CC (meta_game_loop) -> wc2_frame_hook: one stream pump
 *    (at most one exchange per WC2_NET_PUMP_VBLS after the previous returned).
 *  - 1.BIN pools 0x06042080 / 0x0604211C / 0x06042308 (the in-game file read
 *    wrappers' Loading animator 0x0604AC88) -> wc2_load_anim_hook: one stream
 *    or lobby pump per read chunk.
 *
 * Not hooked: no H4 (xb_frame) and no H9 (load barrier); the [REQ] originals
 * halt if anything calls them. While the stream is live no glue barrier runs.
 */
#include "port.h"
#include "uart.h"
#include "vblank.h"
#include "wc2_net.h"
#include "wc2_session.h"
#include "wc2_setup.h"
#include "wc2_abi.h"
#include "wc2_guard.h"
#include "wc2_desync.h"
#include "wc2_rematch.h"
#include "wc2_synctext.h"
#include "wc2_input.h"
#include "wc2_kbd.h"
#include "barrier.h"
#include "drain_logic.h"
#include "session_logic.h"

void wc2_net_start_match(void);
void wc2_net_pump(void);
void wc2_net_leave(void);
void wc2_net_enter(void);
void wc2_net_set_pkt_speed(u32 idx);
void wc2_net_peer_address(u8 *out);
extern struct wc2_net wc2_n;

/* Linker symbols (xbp glue.ld): end of the loaded image. */
extern u8 _xbp_data_end[];        /* ld: __xbp_data_end (C names gain a leading _) */

/* Observable state (peeked by sim/probes/wc2/t3_pair.py via glue_symbols.json). */
struct wc2_state {
    u32 point;          /* halter POINT: last step reached */
    u32 hook_n;         /* netgame_setup_players hook entries */
    u32 frames;         /* frame hook calls */
    u32 span_done;      /* 1 once span_sum is taken */
    u32 span_sum;       /* wc2_span_step over the lib + glue span, first hook */
    u32 span_len;       /* bytes summed */
    u32 seed;           /* DIAL's seed, adopted at bring-up (= check word) */
    u32 speed, pkt, map;
    u32 applied;        /* plan ops executed */
    u32 sr_hook;        /* SR at hook entry */
    u32 vbl_apply;      /* xb_g.vbl when the end state was written */
    u32 step_apply;     /* xb_g.step then */
    u32 vbl_pump1;      /* xb_g.vbl at the first stream exchange from the frame hook */
    u32 netinit_r;      /* netgame_init(1) result */
    u32 pump_last_vbl;  /* xb_g.vbl at the last stream exchange from a hook */
    u32 pump_gap_max;   /* largest VBL gap between two such exchanges */
    u32 pump_load_n;    /* exchanges from the load hook (during map loads) */
    u32 pump_frame_n;   /* exchanges from the frame hook */
    u32 svc_early_vbl;  /* unused since the Task 3 ruling (a): early servicing reverted */
    u32 boot_done;      /* Task 4b: wc2_intro_hook ran the bring-up once */
    u32 match_n;        /* Task 5b: session applies (matches) this session, equal on both */
};
volatile struct wc2_state wc2_s;

#define WC2_POINT(v) (wc2_s.point = (v))

_Static_assert(WC2_A_DEMO_MODE == WC2SU_A_DEMO, "D13 predicate address");
_Static_assert(WC2_A_CUSTOM_GAME == WC2SU_A_CUSTOM, "D13 predicate address");

/* D24 (skill desync-checklist): game routines are called ONLY through these
 * const volatile pointer objects, never through an integer constant cast to a
 * function pointer (that let sh-elf-gcc 13.2 delete the code after the call in
 * Keriotosse ker_val5). The volatile load hides the target from the optimiser.
 * tests/test_port_wc2.py gates the compiled object (each target address is
 * present, each caller still returns after its call). */
typedef s32 (*wc2_fn1)(u32);
typedef u32 (*wc2_fn4)(u32, u32, u32, u32);
typedef void (*wc2_add_fn)(const u8 *, u32, u32);
typedef void (*wc2_srand_fn)(u32, u32);
typedef void (*wc2_fn0)(void);
static wc2_fn0 const volatile wc2_game_entry = (wc2_fn0)WC2_EXE_ENTRY;
static wc2_fn1 const volatile wc2_game_setup_players = (wc2_fn1)WC2_A_SETUP_PLAYERS;
static wc2_fn4 const volatile wc2_game_frame_fn = (wc2_fn4)WC2_A_FRAME_FN;
static wc2_fn4 const volatile wc2_game_load_anim = (wc2_fn4)WC2_A_LOAD_ANIM;
static wc2_fn1 const volatile wc2_game_netgame_init = (wc2_fn1)WC2_A_NETGAME_INIT;
static wc2_add_fn const volatile wc2_game_net_add_player = (wc2_add_fn)WC2_A_NET_ADD_PLAYER;
static wc2_srand_fn const volatile wc2_game_net_srand = (wc2_srand_fn)WC2_A_NET_SRAND;
/* Task 4b game routines (same D24 rule) */
typedef u32 (*wc2_menu_fn)(u32, u32, u32);
typedef void (*wc2_cs_fn)(u32, u32);
static wc2_fn0 const volatile wc2_game_intro = (wc2_fn0)WC2_A_INTRO;
static wc2_fn0 const volatile wc2_game_main_menu = (wc2_fn0)WC2_A_MAIN_MENU;
static wc2_cs_fn const volatile wc2_game_custom = (wc2_cs_fn)WC2_A_CUSTOM;
static wc2_fn4 const volatile wc2_game_attract = (wc2_fn4)WC2_A_ATTRACT;
static wc2_fn4 const volatile wc2_game_bup_stat = (wc2_fn4)WC2_A_BUP_STAT;
static wc2_fn4 const volatile wc2_game_frame_wait = (wc2_fn4)WC2_A_FRAME_WAIT;
static wc2_menu_fn const volatile wc2_game_menu = (wc2_menu_fn)WC2_A_MENU_RUNNER;
static wc2_fn0 const volatile wc2_game_readback = (wc2_fn0)WC2_A_READBACK;
/* Task 5b game routines (same D24 rule). Redirected calls whose arguments are
 * not all traced pass r4-r7 through and return r0 (wc2_fn4). */
typedef u32 (*wc2_fn2)(u32, u32);
static wc2_fn0 const volatile wc2_game_end_game = (wc2_fn0)WC2G_A_END_GAME;
static wc2_fn4 const volatile wc2_game_cd_service = (wc2_fn4)WC2_A_CD_SERVICE;
static wc2_fn4 const volatile wc2_game_stats_frame = (wc2_fn4)WC2_A_STATS_FRAME;
static wc2_fn4 const volatile wc2_game_pkt_init = (wc2_fn4)WC2G_A_PKT_INIT;
static wc2_fn2 const volatile wc2_game_dlg_handler = (wc2_fn2)WC2G_A_DLG_HANDLER;
static wc2_fn4 const volatile wc2_game_activate_dlg = (wc2_fn4)WC2G_A_ACTIVATE_DLG;
static wc2_fn0 const volatile wc2_game_view_rts = (wc2_fn0)WC2_A_VIEW_RTS;
static wc2_fn4 const volatile wc2_game_vbl_wait = (wc2_fn4)WC2_A_VBL_WAIT;
static wc2_fn4 const volatile wc2_game_gfs_exec = (wc2_fn4)WC2_A_GFS_EXEC;
static wc2_fn2 const volatile wc2_game_shar = (wc2_fn2)WC2_A_SHAR;   /* Task 7c */
static wc2_fn2 const volatile wc2_game_shll = (wc2_fn2)WC2_A_SHLL;   /* Task 7c R2 */
typedef u32 (*wc2_fnu1)(u32);
static wc2_fnu1 const volatile wc2_game_dispatch_build = (wc2_fnu1)WC2_A_DISPATCH_BUILD;   /* RC I-1 */
/* SYS_EXECDMP is a pointer to a pointer (**0x0600026C, SEGA_SYS.H l.151) */
static void (*const volatile *const volatile wc2_sys_execdmp)(void) =
    (void (*const volatile *)(void))WC2G_A_SYS_EXECDMP;


static u8 wc2_peer[WC2_NET_ADDR_LEN];
static u8 wc2_dummy_rec[24];      /* per_table: never sampled (no H4 frame) */

/* Stub -> game hand-off (games/warcraft2.yaml program.entry_via). Not a game
 * hook: no game byte is patched. The classic disc's stub jumped here after its
 * copies; this retires the network frontend's UART interrupt exactly as W16's
 * own stub does before its jump (glue/uart.h, measured from the W16 disc),
 * then enters 1.BIN at its IP 1st-read address (Task 1, NOTES.md). */
void wc2_boot(void)
{
    xb_uart_retire_handoff(XB_PORT.uart_vector);
    wc2_game_entry();
    for (;;)
        ;
}

void wc2_net_fault(u32 why)
{
    xb_g.detail = why;
    xb_fatal(WC2_E_NET);
    for (;;)
        ;
}

static void wc2_unhooked_synch(void)
{
    xb_g.detail = 1;
    xb_fatal(WC2_E_UNHOOKED);
}

static u32 wc2_unhooked_load(u32 a0, u32 a1, u32 a2, u32 a3)
{
    (void)a0; (void)a1; (void)a2; (void)a3;
    xb_g.detail = 2;
    xb_fatal(WC2_E_UNHOOKED);
}

/* D23 (skill desync-checklist): before any call that can block on the
 * library's VBL tick (session bring-up barriers, stream exchanges), SR.I must
 * be below 15 -- V-Blank-IN is SCU level F (SCU_Manual Table 2.1, per
 * glue/lockstep.c can_block), so at SR.I = 15 XBVBLTask cannot run. This port
 * has no unmask level (load_unmask_level 0): masked -> halt D6000004 DETAIL 1,
 * never spin. (The core's can_block / vbl_liveness_probe check the same.) */
static void wc2_require_unmasked(void)
{
    if ((xb_get_sr() & 0xF0u) == 0xF0u) {
        xb_g.detail = 1;
        xb_fatal(XB_E_MASKED);
    }
}

static void wc2_setup_fail(u32 detail) __attribute__((noreturn));
static void wc2_setup_fail(u32 detail)
{
    xb_g.detail = detail;
    xb_fatal(WC2_E_SETUP);
}

/* check_word, and the port's pacing point for EVERY library exchange.
 * With XB_PORT.rng_guard = 1 the core calls check_word immediately before and
 * immediately after each XBExchangeGameData (glue/lockstep.c
 * xb_exchange_checked; xb_g.step is incremented only after both), and barrier
 * packets call it once more before (make_pkt). So the first call that sees a
 * new xb_g.step starts a new exchange, and the previous call's VBL is when the
 * previous exchange returned: wait there until WC2_PACE_VBLS (=
 * exchange_rate, D26) have passed. Measured why (NOTES "RX overruns"): the
 * core's bring-up and handshake barrier loops completed up to 2 exchanges in
 * one VBL, two 14-B packets overran the 16-B RX FIFO, and the library's
 * recovery bursts cascaded; a scratch-core experiment pacing every exchange
 * this way measured 0 overruns in the session. Foreground only (every caller
 * is; the interrupt case returns at once), bounded (a dead VBL ends the wait;
 * the core's can_block / no-service checks then halt). Task 7b: returns the desync
 * monitor's check word (wc2_desync.h wc2ds_check_word, task-7a-report.md §4):
 * a zero-state mix before bring-up, a mix of the adopted DIAL seed from then
 * on, plus the agreed +7 ledger in MATCH. It moves only between exchanges
 * (the monitor is fed by drv_write and after a returned pair), never inside
 * a library call (the FD22 guard). */
#define WC2_PACE_VBLS 2u
extern struct wc2ds wc2_ds;          /* Task 7b: the desync monitor (defined in the Task 5b block) */
static void wc2_ds_begin(void);      /* Task 7b block */
static struct wc2su_pace wc2_pace;
u32 wc2_pace_waits;                  /* exchanges the pacing delayed (instrument) */
static u32 wc2_check_word(void)
{
    u32 spin = 0, until;

    if (xb_g.active && !xb_g.halted && !xb_in_interrupt()) {
        until = wc2su_pace_until(&wc2_pace, xb_g.step, xb_g.vbl, WC2_PACE_VBLS);
        if (until != xb_g.vbl)
            wc2_pace_waits++;
        while ((s32)(until - xb_g.vbl) > 0)
            if (++spin > 0x800000UL)
                break;               /* dead VBL: this exchange goes ahead UNPACED
                                        (can_block already ran; the core's no-tick
                                        checks halt next). The pace is a rate
                                        target, not a hard guarantee (review M8). */
        wc2su_pace_mark(&wc2_pace, xb_g.vbl);
    }
    return wc2ds_check_word(&wc2_ds); /* Task 7b; no RNG draw */
}

static u32 be32(const u8 *b)
{
    return ((u32)b[0] << 24) | ((u32)b[1] << 16) | ((u32)b[2] << 8) | b[3];
}

/* After HELLO, before the SEED barrier (lockstep.c xb_session_start), both
 * consoles at the same step: adopt the DIAL console's seed. The seed is
 * DIAL's VBL counter at this point (R1.1.3 "DIAL's value"). Task 4b: the map,
 * resources and speed now come from the setup handshake (wc2_setup.h); only
 * the packet-speed index stays fixed and is carried here. */
static void wc2_bringup_sync(void)
{
    u8 buf[8];
    u32 v = *(volatile u32 *)WC2_A_VBLCNT;

    buf[0] = (u8)(v >> 24); buf[1] = (u8)(v >> 16); buf[2] = (u8)(v >> 8); buf[3] = (u8)v;
    buf[4] = (u8)WC2_FIX_PKT;
    buf[5] = 0; buf[6] = 0; buf[7] = 0;
    xb_sync_block(buf, 8);
    wc2_s.seed = be32(buf);
    wc2_s.pkt = buf[4];
    wc2ds_init(&wc2_ds, xb_g.role, be32(buf));    /* Task 7b: SETUP word = f(adopted seed) */
}

/* Carried obligation (a): checksum the lib + glue span once, at the first
 * call of ANY game hook (in practice the load hook, at boot), before any
 * library call (the library's working data lies inside the summed span). Excluded (written legitimately before
 * this point): the front end header the stub restores at lib.base (0x80 B) and the
 * frontend names it copies into xb_frontend_names. The Python gate recomputes
 * the same sum from the BUILT disc's segments. */
static void wc2_span_once(void)
{
    const volatile u8 *lib = (const volatile u8 *)XB_LIB_BASE;
    const volatile u8 *g = (const volatile u8 *)WC2_GLUE_BASE;
    const volatile u8 *names = (const volatile u8 *)xb_frontend_names;
    const volatile u8 *gend = (const volatile u8 *)_xbp_data_end;
    u32 s = WC2_SPAN_SEED, n;

    if (wc2_s.span_done)
        return;
    n = XB_LIB_SPAN - WC2_XOS_HDR_LEN;
    s = wc2_span_step(s, lib + WC2_XOS_HDR_LEN, n);
    s = wc2_span_step(s, g, (u32)(names - g));
    s = wc2_span_step(s, names + XB_FRONTEND_NAMES_SIZE,
                      (u32)(gend - (names + XB_FRONTEND_NAMES_SIZE)));
    wc2_s.span_len = n + (u32)(gend - g) - XB_FRONTEND_NAMES_SIZE;
    wc2_s.span_sum = s;
    wc2_s.span_done = 1;
}

static void wc2_exec(const struct wc2_op *op)
{
    switch (op->kind) {
    case WC2_OP_W8:
        *(volatile u8 *)op->addr = (u8)op->val;
        break;
    case WC2_OP_W16:
        *(volatile u16 *)op->addr = (u16)op->val;
        break;
    case WC2_OP_W32:
        *(volatile u32 *)op->addr = op->val;
        break;
    case WC2_OP_NETINIT:
        wc2_s.netinit_r = (u32)wc2_game_netgame_init(op->val);
        if (wc2_s.netinit_r != 1u)
            wc2_setup_fail(WC2_SD_NETINIT);
        if (*(volatile u8 *)WC2_A_MULTIPLAYER != 1u)
            wc2_setup_fail(WC2_SD_MP);
        break;
    case WC2_OP_ADD:
        wc2_game_net_add_player(
            op->who == WC2_ADDR_LOCAL ? (const u8 *)WC2_A_LOCAL_ADDR : wc2_peer,
            op->addr, op->val);
        break;
    case WC2_OP_SRAND:
        wc2_game_net_srand(op->val, op->addr);
        break;
    default:
        wc2_setup_fail(WC2_SD_PLAN);
    }
    wc2_s.applied++;
}

/* ===================================================== Task 4b: lobby ==
 * The session is open from boot (wc2_intro_hook), so from there to the setup
 * hook both consoles keep it live with LOBBY exchanges (wc2_setup.h), at most
 * one per WC2_LOBBY_VBLS (= the stream's 2-VBL spacing and exchange_rate,
 * D26), and leave each lobby phase on the same returned pair. */
#define WC2_LOBBY_VBLS 2u
#define WC2_LOB_OFF      0u
#define WC2_LOB_SETUP    1u   /* bring-up done; menus; until DIAL's Start */
#define WC2_LOB_HAND     2u   /* left the lobby, handshake pending/running */
#define WC2_LOB_LOADING  3u   /* start barrier passed, until the setup hook */
#define WC2_LOB_DONE     4u   /* stream live (setup hook passed) */

/* Peeked by sim/probes/wc2/t4_pair.py (first 8 words). */
struct wc2_lobby {
    u32 phase, go, steps, last_vbl;
    u32 gap_max, menu_frames, refused, hs;      /* hs: handshakes completed */
    u32 pump_menu, pump_load, forced, locked;
    u32 hash, races, sel, lflags;
    u32 cleans;                                 /* both-clean exits completed */
    u32 mirrors, mirror_vbl;                    /* WAIT: host settings adopted, last at VBL */
    u32 reenters;                               /* wc2_setup_reenter calls (rematch) */
    u32 resolved;                               /* DIAL: Starts with no scenario resolved (I3) */
    u32 in_dlg;                                 /* WAIT: inside Custom Settings (menu 5) */
};
volatile struct wc2_lobby wc2_lob;
static struct wc2su_rec wc2_m;                  /* the merged, verified record */
static u32 wc2_sw_patched;

static u32 wc2_net_game(void)
{
    return xb_g.game_type == XB_NETWORK_GAME;
}

static u32 wc2_online(void)
{
    return wc2_net_game() && xb_g.active && !xb_g.halted;
}

static void wc2_hs_fail(u32 detail) __attribute__((noreturn));
static void wc2_hs_fail(u32 detail)
{
    xb_g.detail = detail;
    xb_fatal(WC2_E_HANDSHAKE);
}

/* Review HIGH (Task 4a): every setup barrier / port sync / lobby step runs with
 * the session active on a network game, else halt (never a silent no-op). */
static void wc2_assert_active(void)
{
    u32 e = wc2su_require_active(wc2_net_game(), xb_g.active, xb_g.halted);
    if (e)
        wc2_hs_fail(e);
    wc2_require_unmasked();          /* D23 */
}

/* =================================================== Task 5b: never hang ==
 * Pure decisions: wc2_guard.h (host-tested). Here only the binding. */
_Static_assert(WC2_CODE(WC2G_CODE_FATAL) == WC2_E_FATAL, "fatal halter code");
_Static_assert(WC2_CODE(WC2G_CODE_GUARD) == WC2_E_GUARD, "guard halter code");
_Static_assert(WC2G_K_NET == WC2_K_NET && WC2G_K_HOLD == WC2_K_HOLD, "stream kinds");
_Static_assert((WC2G_LOBBY_QUIT & (WC2SU_LCLEAN | 0xFFu)) == 0u, "lobby quit bit is free");
_Static_assert(WC2G_A_END_GAME_POOL == 0x06004AECUL, "H-END pool");
#define WC2_RESULTS_MAX_VBLS 36000u  /* the results long op (H-END -> H-VIEW), 10 min, under
                                        XB_LONG_OP_CAP_VBLS 54000; since RC round 2 the stats
                                        screen moves on by itself 20 s after it opens (H-STATSIN) */

/* Peeked by the paired run (sim/probes/wc2/t9): what each 5b path did. */
struct wc2_g5 {
    u32 fatal_head, fatal_fmt, fatal_pr;         /* H-F: message head (probe[0]), fmt, saved PR */
    u32 to_calls, to_cmd, to_halts;              /* H-T: handler calls, last cmd */
    u32 gate0, gate11, gate17, gate_nz;          /* F8: 0x060F6F1E, +11, +17 at the last call;
                                                    calls that saw any of them non-zero */
    u32 end_n, end_mode, end_reset, end_cause;   /* H-END: entries, gwGameMode, 0x060D3100, class */
    u32 align_n;                                 /* H-A: alignment barriers passed */
    u32 x_req, x_causes, x_verdict, x_done;      /* exit: requests sent, causes, steps */
    u32 lobby_quit;                              /* lobby quit pairs seen (step) */
    u32 ka_n, ka_gap_max, ka_last;               /* post-match keepalives, largest gap */
    u32 ka_fade, ka_stats, ka_load;              /* keepalives per site */
    u32 view_n;                                  /* H-VIEW entries online */
    u32 dlg_n, dlg_quit, dlg_mapped;             /* dialog hook: calls, quits, ret rewritten */
    u32 pause_clears;                            /* activate_dialog: gbPauseGame cleared */
    u32 isr_n;                                   /* EXECDMP shim calls */
    u32 ka_vwait;                                /* keepalives from the Loading-finish VBL wait */
    u32 ka_gfs, ka_gfs_masked;                   /* Task 5c: keepalives inside GFS_Fread; calls seen masked */
    u32 out_dial, out_wait;                      /* RC I-2: the outcome barrier's returned pair (DIAL, WAIT) */
    u32 st_injected, st_t0;                      /* RC r2 (I-4): stats auto-dismiss injections, timer start */
};
volatile struct wc2_g5 wc2_g5;

struct wc2ds wc2_ds;                 /* Task 7b fills the monitor; 5b only moves the
                                        phase to POST before every quit (F1) */
static struct wc2g_exit wc2_x;
static struct wc2g_isr wc2_isr;      /* written ONLY by wc2_execdmp_shim (V-Blank-IN) */
static struct wc2g_freq wc2_freq;    /* written only by the foreground */
static struct wc2g_to wc2_to;
static struct wc2g_align wc2_al;
static u32 wc2_lob_quit;             /* LATCH_QUIT: the next lobby words carry WC2G_LOBBY_QUIT */

/* Every glue quit: phase POST first (F1: the END barrier compares the
 * check word, and 7b's MATCH word only agrees after a completed leave), D23,
 * then both consoles leave together through the END barrier. */
static void wc2_quit(void) __attribute__((noreturn, noinline));
static void wc2_quit(void)
{
    wc2ds_end_match(&wc2_ds);
    wc2_require_unmasked();
    WC2_POINT(0x35);
    xb_quit_to_front();              /* returns only into the front end (SYS_Exit) */
    for (;;)
        ;
}

static u32 wc2_stream_live(void)
{
    return wc2_n.state == WC2_NS_STREAM || wc2_n.state == WC2_NS_LEAVING;
}

static u32 wc2_lobby_live(void)
{
    return wc2_lob.phase == WC2_LOB_SETUP || wc2_lob.phase == WC2_LOB_LOADING;
}

/* The foreground consumer of every exit request (ISR flag, pause quit,
 * in-match reset). Context from the state (F6), BARRIER when the caller is
 * about to leave the stream for a glue barrier (H-A). Foreground only. */
static void wc2_exit_service(u32 in_barrier)
{
    u32 causes, a, ctx;

    if (!(xb_g.game_type == XB_NETWORK_GAME && xb_g.active && !xb_g.halted))
        return;
    ctx = in_barrier ? WC2G_CX_BARRIER : wc2g_exit_ctx(wc2_stream_live(), wc2_lobby_live());
    a = wc2g_exit_poll2(&wc2_isr, &wc2_freq, ctx, xb_g.vbl, &causes);
    if (a == WC2G_XA_SEND) {
        if (wc2_x.phase == WC2G_XP_IDLE)
            wc2_g5.x_req++;
        wc2g_exit_request(&wc2_x, causes);
        wc2_g5.x_causes = wc2_x.causes;
    } else if (a == WC2G_XA_LATCH_QUIT) {
        wc2_lob_quit = 1;
        wc2_g5.x_causes = causes;
    } else if (a == WC2G_XA_OVERDUE) {
        xb_g.detail = WC2G_GD_EXIT_OVERDUE;
        xb_fatal(WC2_E_GUARD);
    }
}

/* ===================================== Task 6b: state (Rematch, sync text) ==
 * Peeked by the paired run (build/sim/wc2_t6b): what the prompt and the
 * rematch did. Written only by the foreground. */
struct wc2_r6 {
    u32 state;                  /* H-VIEW: 0 idle, 1 prompt open, 2 decided */
    u32 view_n, opens, cb_n;    /* online H-VIEW entries, run_dialog opens, callback frames */
    u32 steps, gap_max;         /* choice exchanges, largest VBL gap between two of them */
    u32 local, peer, counted;   /* wc2rm mirror: latched local choice, peer's, pairs counted */
    u32 verdict, reason, verdict_step;
    u32 last_r;                 /* last run_dialog result */
    u32 rematches, quits;       /* REMATCH landings, QUIT verdicts */
    u32 purged;                 /* stale PLAYER_LEFT dropped by the read purge */
    u32 sel_reset;              /* DIAL: glue-resolved selections returned to -1 (review N1) */
    u32 resolved_seen;          /* wc2_lob.resolved at the last landing */
    u32 exit_latch;             /* Quit latched from an exit request (tray, reset) at the prompt */
    u32 st_drawn, st_restore_n; /* sync text: drawn this match, restore calls since */
};
volatile struct wc2_r6 wc2_r6;

#ifndef WC2_NET_PUMP_VBLS
#define WC2_NET_PUMP_VBLS 2u        /* = wc2_net.c's stream pump spacing (same default, same -D) */
#endif
_Static_assert(WC2_NET_PUMP_VBLS == WC2_LOBBY_VBLS && WC2G_KA_VBLS == WC2_NET_PUMP_VBLS,
               "every post-match / prompt / lobby exchange uses the stream's spacing (D26)");
#define WC2_VRAM_BASE      0x25E00000UL  /* VDP2 VRAM = XB_PORT.vram_font (wc2_synctext.h vram_base) */
#define WC2_A_LOADING      0x060D3184UL  /* the Loading flag (u32; vram-ledger.md, synctext-visual-check.md) */
#define WC2_ST_RESTORE_CALLS 300u        /* frame hook calls after the draw that run the (idempotent) restore */

/* The stale PLAYER_LEFT purge (wc2_rematch.h), armed by the REMATCH landing:
 * the observer table's `read` member, before the shim's own wc2_net_read. */
static struct wc2rm_purge wc2_rm_purge;
static void wc2_obs_read(void)
{
    wc2_r6.purged += wc2rm_purge_head(&wc2_n, &wc2_rm_purge);
}

/* ---- the observer table (wc2_net.h): the exchanged exit in the stream ---- */
static u32 wc2_obs_out_kind(u32 kind)
{
    return wc2g_exit_out_kind(&wc2_x, kind);
}

static u32 wc2_obs_out_data(void)
{
    return wc2g_exit_out_data(&wc2_x);
}

static u32 wc2_obs_on_pair(const struct xb_pkt *m, const struct xb_pkt *s, u32 ord, u32 step)
{
    u32 r = wc2g_exit_on_pair(&wc2_x, m->kind, s->kind, m->info, s->info, ord,
                              ((u32)m->pad_a << 16) | m->pad_b, ((u32)s->pad_a << 16) | s->pad_b, step);

    if (r == WC2G_XR_STREAM)
        return 0;
    if (r == WC2G_XR_DRAIN) {
        wc2_g5.x_verdict = wc2_x.verdict_step;
        return 1;
    }
    if (r == WC2G_XR_DONE) {         /* the same pair on both consoles */
        wc2_g5.x_done = wc2_x.done_step;
        wc2_n.state = WC2_NS_LEFT;   /* the stream is over: no slice is pending */
        wc2_quit();
    }
    if (r == WC2G_XR_FORMAT)
        xb_g.detail = WC2G_GD_EXIT_FORMAT;
    else if (r == WC2G_XR_LONG)
        xb_g.detail = WC2G_GD_EXIT_LONG;
    else if (m->kind != WC2G_K_EXIT && s->kind != WC2G_K_EXIT)
        xb_g.detail = WC2G_GD_EXIT_STREAM;
    else
        xb_g.detail = WC2G_GD_EXIT_FLOW;
    xb_fatal(WC2_E_GUARD);
}

static void wc2_obs_after_read(s32 r)
{
    (void)r;
    wc2_exit_service(0);             /* the game's gather: stream context */
}

static void wc2_ds_on_peer(const struct xb_pkt *peer);   /* Task 7b block */
static void wc2_ds_on_write(const u8 *msg);
static const struct wc2_net_obs wc2_obs = {
    .out_kind = wc2_obs_out_kind,
    .out_data = wc2_obs_out_data,
    .on_pair = wc2_obs_on_pair,
    .on_peer = wc2_ds_on_peer,       /* 7b: desync monitor, peer messages */
    .read = wc2_obs_read,            /* 6b: stale PLAYER_LEFT purge */
    .after_read = wc2_obs_after_read,
    .on_write = wc2_ds_on_write,     /* 7b: desync monitor, local messages */
};

/* ---- post-match keepalives (F2): paced at WC2G_KA_VBLS, stamped after ---- */
static u32 wc2_ka_due(void)
{
    if (!wc2g_ka_due(xb_g.active, xb_g.halted, xb_g.phase == XB_PH_LONG_OP, xb_g.vbl, wc2_g5.ka_last))
        return 0;
    wc2_exit_service(0);             /* post-match: DEFER, OVERDUE halts */
    wc2_require_unmasked();          /* D23 */
    return 1;
}

static void wc2_ka_done(void)
{
    u32 gap = xb_g.vbl - wc2_g5.ka_last;
    if (wc2_g5.ka_n && gap > wc2_g5.ka_gap_max)
        wc2_g5.ka_gap_max = gap;
    wc2_g5.ka_last = xb_g.vbl;
    wc2_g5.ka_n++;
}

/* Bit 8 of the next lobby word: the library recorded no recovery, bad
 * packet or error callback since this console's previous exchange (the
 * counters glue/barrier.c clean_handshake reads). */
static u32 wc2_lc_rec, wc2_lc_bad, wc2_lc_cb;
static u32 wc2_lobby_local_clean(void)
{
    const struct xb_info *in = xb_g.info;
    u32 rec, bad, cb = xb_g.cb_bad, c;

    if (!in)
        return 0u;
    rec = in->errorRecoveriesCount;
    bad = in->badPacketCount;
    c = xb_local_clean(cb, wc2_lc_cb, rec, wc2_lc_rec, bad, wc2_lc_bad);
    wc2_lc_rec = rec; wc2_lc_bad = bad; wc2_lc_cb = cb;
    return c ? WC2SU_LCLEAN : 0u;
}

/* One lobby exchange; returns the pair class (GO / CONT / TAIL). */
static u32 wc2_lobby_step(u32 state, u32 want_m, u32 want_s)
{
    struct xb_pkt p;
    u32 w = WC2SU_LW(state), c, gap;

    wc2_assert_active();
    xb_vbl_reinstall();
    if (wc2_lob.last_vbl) {
        gap = xb_g.vbl - wc2_lob.last_vbl;   /* idle time since the last exchange returned */
        if (gap > wc2_lob.gap_max)
            wc2_lob.gap_max = gap;
    }
    w |= wc2_lobby_local_clean();
    if (wc2_lob_quit)
        w |= WC2G_LOBBY_QUIT;            /* Task 5b: an out-of-match exit (tray, reset) */
    p.tag = (u16)xb_g.step;
    p.pad_a = (u16)(w >> 16);
    p.pad_b = (u16)w;
    p.kind = (u8)WC2SU_K_LOBBY;
    p.info = (u8)xb_g.bar_ord;
    /* DIAL: its host-owned Custom Settings bits for WAIT's live mirror (Q2);
     * WAIT: the usual check word */
    p.check = xb_g.role == WC2SU_ROLE_DIAL ? wc2su_mirror_word(*(volatile u32 *)WC2SU_A_LFLAGS)
                                           : wc2_check_word();
    xb_exchange_checked(&p);
    /* stamped AFTER the call (D26, the same rule as wc2_net_pump): the
     * exchange can block in the library; the spacing runs from its return */
    wc2_lob.last_vbl = xb_g.vbl;
    wc2_lob.steps++;
    if (xb_g.expect_tag == 0xFFFFFFFFUL)
        return WC2SU_LP_CONT;            /* prefill copy */
    c = wc2su_lobby_pair(xb_g.m.kind, xb_g.s.kind, xb_g.m.info, xb_g.s.info,
                         ((u32)xb_g.m.pad_a << 16) | xb_g.m.pad_b,
                         ((u32)xb_g.s.pad_a << 16) | xb_g.s.pad_b,
                         xb_g.bar_ord, xb_is_barrier_kind(xb_g.m.kind), want_m, want_s);
    if (c == WC2SU_LP_FLOW)
        xb_fatal(XB_E_FLOW_DESYNC);
    if ((c == WC2SU_LP_CONT || c == WC2SU_LP_GO) &&
        wc2g_lobby_quit(((u32)xb_g.m.pad_a << 16) | xb_g.m.pad_b, ((u32)xb_g.s.pad_a << 16) | xb_g.s.pad_b)) {
        wc2_g5.lobby_quit = xb_g.step;   /* the same returned pair on both consoles */
        wc2_quit();
    }
    return c;
}

/* WAIT only, after a lobby pair: adopt the host's Custom Settings bits from
 * DIAL's packet into this console's lFlags (never its race) and redraw the
 * locked rows through the game's readback, only when they changed
 * (docs/wc2/setup-ui.md Q2, measured offline: globals + readback show on
 * the next frame). Native code, on this console's own CPU, from the menu
 * frame hook or the load hook (foreground). */
static void wc2_wait_mirror(void)
{
    u32 lf;

    if (xb_g.role != WC2SU_ROLE_WAIT || xb_g.expect_tag == 0xFFFFFFFFUL)
        return;
    if (!wc2su_mirror_merge(xb_g.m.check, *(volatile u32 *)WC2SU_A_LFLAGS, &lf))
        return;
    *(volatile u32 *)WC2SU_A_LFLAGS = lf;
    if (wc2_lob.in_dlg)                  /* review M2: redraw only inside dialog 5,
                                            where setup-ui.md measured it; every
                                            open runs the readback anyway */
        wc2_game_readback();
    wc2_lob.mirrors++;
    wc2_lob.mirror_vbl = xb_g.vbl;
}

/* "Waiting for host to start..." on WAIT (setup-ui.md Q1): rewrite the Z Help
 * text control of dialogs 4 and 5 (w1 position, w4 text pointer); the engine
 * redraws text controls from the record every frame. Restored on quit. */
static const char wc2_wait_str4[] = "Waiting for host to start...\n\n           Z Help";
static const char wc2_wait_str5[] = "Waiting for host to start...\n          Z Help";
static u32 wc2_ui_patched;
static void wc2_wait_ui_apply(void)
{
    if (wc2_ui_patched || xb_g.role != WC2SU_ROLE_WAIT)
        return;
    *(volatile u32 *)WC2SU_D4_ZHELP_W1 = WC2SU_D4_W1_WAIT;
    *(volatile u32 *)WC2SU_D4_ZHELP_W4 = (u32)wc2_wait_str4;
    *(volatile u32 *)WC2SU_D5_ZHELP_W1 = WC2SU_D5_W1_WAIT;
    *(volatile u32 *)WC2SU_D5_ZHELP_W4 = (u32)wc2_wait_str5;
    {
        struct wc2su_write w[2];
        u32 i, n = wc2su_wait_cs_ui(1u, w);   /* wc2-setup2: Select Scenario / Start Game */
        for (i = 0; i < n; i++)
            *(volatile u32 *)w[i].addr = w[i].val;
    }
    wc2_ui_patched = 1;
}

static void wc2_wait_ui_restore(void)
{
    if (!wc2_ui_patched)
        return;
    *(volatile u32 *)WC2SU_D4_ZHELP_W1 = WC2SU_D4_W1_ORIG;
    *(volatile u32 *)WC2SU_D4_ZHELP_W4 = WC2SU_ZHELP_ORIG;
    *(volatile u32 *)WC2SU_D5_ZHELP_W1 = WC2SU_D5_W1_ORIG;
    *(volatile u32 *)WC2SU_D5_ZHELP_W4 = WC2SU_ZHELP_ORIG;
    {
        struct wc2su_write w[2];
        u32 i, n = wc2su_wait_cs_ui(0u, w);
        for (i = 0; i < n; i++)
            *(volatile u32 *)w[i].addr = w[i].val;
    }
    wc2_ui_patched = 0;
}

/* wc2-setup2: Custom Settings' Opponents row (computer opponents, never
 * applied online) is hidden and skipped on BOTH consoles (wc2_setup.h
 * wc2su_opp_ui). Record words of the resident 2.BIN; restored on quit. */
static const char wc2_opp_blank[] = "";
static u32 wc2_opp_patched;
static void wc2_opp_store(const struct wc2su_write *w, u32 n)
{
    u32 i;
    for (i = 0; i < n; i++)
        *(volatile u32 *)w[i].addr = w[i].val;   /* all rows are 32-bit */
}

/* Also the in-match Speed Settings "Game" slider (wc2su_speed_ui): it would
 * write gOptions.speed on this console only (a ticks-per-turn desync). */
static void wc2_opp_ui_apply(void)
{
    struct wc2su_write w[WC2SU_NSPDUI];
    if (wc2_opp_patched)
        return;
    wc2_opp_store(w, wc2su_opp_ui(1u, (u32)wc2_opp_blank, w));
    wc2_opp_store(w, wc2su_speed_ui(1u, (u32)wc2_opp_blank, w));
    wc2_opp_patched = 1;
}

static void wc2_opp_ui_restore(void)
{
    struct wc2su_write w[WC2SU_NSPDUI];
    if (!wc2_opp_patched)
        return;
    wc2_opp_store(w, wc2su_opp_ui(0u, (u32)wc2_opp_blank, w));
    wc2_opp_store(w, wc2su_speed_ui(0u, (u32)wc2_opp_blank, w));
    wc2_opp_patched = 0;
}

/* From a hook (menu frame, load chunk): one step if the spacing allows. */
static void wc2_lobby_pump(void)
{
    u32 c;

    if (!wc2_online())
        return;
    if (wc2_lob.phase != WC2_LOB_SETUP && wc2_lob.phase != WC2_LOB_LOADING)
        return;
    wc2_exit_service(0);                 /* Task 5b: lobby = CHOICE context */
    if (wc2_lob.go || xb_g.vbl - wc2_lob.last_vbl < WC2_LOBBY_VBLS)
        return;
    if (wc2_lob.phase == WC2_LOB_SETUP) {
        c = wc2_lobby_step(WC2SU_LS_IDLE, WC2SU_LS_START, WC2SU_LS_ANY);
        if (c == WC2SU_LP_CONT)
            wc2_wait_mirror();
        if (c == WC2SU_LP_GO) {          /* DIAL has started: same pair on both */
            wc2_lob.go = 1;
            wc2_lob.phase = WC2_LOB_HAND;
            WC2_POINT(0x22);
        }
    } else {
        (void)wc2_lobby_step(WC2SU_LS_LOADING, WC2SU_LS_ARRIVED, WC2SU_LS_ARRIVED);
    }
}

/* Foreground loop until the wanted pair; bounded like a glue barrier. */
static void wc2_lobby_until(u32 state, u32 want_m, u32 want_s)
{
    struct xb_notick nt;
    u32 start = xb_g.live_vbl;

    xb_notick_init(&nt, xb_g.service_count);
    for (;;) {
        u32 spin = 0;
        if (xb_g.live_vbl - start > XB_BARRIER_TIMEOUT_VBLS)
            wc2_hs_fail(WC2SU_E_LOBBY);
        /* spacing: wait for the VBL counter (bounded like vbl_liveness_probe:
         * a dead VBL ends here, never a hang). The no-tick bound counts
         * exchange attempts only, as in a glue barrier (measured: counting
         * these spin polls against XB_BARRIER_NOTICK_POLLS = 128 halted
         * DETAIL 10 within one VBL, explore2). */
        while (xb_g.vbl - wc2_lob.last_vbl < WC2_LOBBY_VBLS)
            if (++spin > 0x800000UL)
                wc2_hs_fail(WC2SU_E_LOBBY);
        if (xb_notick_step(&nt, xb_g.service_count, XB_BARRIER_NOTICK_POLLS))
            wc2_hs_fail(WC2SU_E_LOBBY);
        wc2_exit_service(0);
        if (wc2_lobby_step(state, want_m, want_s) == WC2SU_LP_GO)
            return;
    }
}

/* Both-clean exit (wc2_setup.h wc2su_clean_step): keep exchanging, in the
 * given lobby state, until both consoles report a clean library for
 * WC2SU_CLEAN_RUN consecutive returned pairs. Run before a console goes
 * silent: after bring-up (title loads) and after the start barrier. */
static void wc2_lobby_clean(u32 state)
{
    struct xb_notick nt;
    u32 start = xb_g.live_vbl, run = 0, c;

    wc2_lobby_local_clean();             /* reset the deltas at entry */
    xb_notick_init(&nt, xb_g.service_count);
    for (;;) {
        u32 spin = 0;
        if (xb_g.live_vbl - start > XB_BARRIER_TIMEOUT_VBLS)
            wc2_hs_fail(WC2SU_E_LOBBY);
        while (xb_g.vbl - wc2_lob.last_vbl < WC2_LOBBY_VBLS)
            if (++spin > 0x800000UL)
                wc2_hs_fail(WC2SU_E_LOBBY);
        if (xb_notick_step(&nt, xb_g.service_count, XB_BARRIER_NOTICK_POLLS))
            wc2_hs_fail(WC2SU_E_LOBBY);
        wc2_exit_service(0);
        c = wc2_lobby_step(state, 0xFFu, 0xFFu);     /* no state ends it: only the clean run */
        if (c != WC2SU_LP_CONT)
            continue;                    /* tail of the last barrier, or prefill */
        if (wc2su_clean_step(&run, ((u32)xb_g.m.pad_a << 16) | xb_g.m.pad_b,
                             ((u32)xb_g.s.pad_a << 16) | xb_g.s.pad_b)) {
            wc2_lob.cleans++;
            return;
        }
    }
}

static void wc2_store(const struct wc2su_write *w)
{
    if (w->width == 8u)
        *(volatile u8 *)w->addr = (u8)w->val;
    else if (w->width == 16u)
        *(volatile u16 *)w->addr = (u16)w->val;
    else
        *(volatile u32 *)w->addr = w->val;
}

/* The setup handshake (wc2_setup.h, Task 4a sequence), both consoles at the
 * same exchange index (right after the lobby GO pair). */
static void wc2_handshake(void)
{
    u8 buf[WC2SU_REC_LEN];
    struct wc2su_local l;
    struct wc2su_rec rec;
    struct wc2su_write w[WC2SU_NWRITES_MAX + WC2SU_NPRE];
    u32 err, perr, wr, e, h, v, n, i, mh, sh;

    WC2_POINT(0x23);
    rec.scenario = 0; rec.speed = 0; rec.lflags = 0; rec.race[0] = 0; rec.race[1] = 0;
    wc2_lob.phase = WC2_LOB_HAND;
    l.scenario = *(volatile s32 *)WC2SU_A_SCEN_SEL;
    l.lflags = *(volatile u32 *)WC2SU_A_LFLAGS;
    l.speed = *(volatile u32 *)WC2SU_A_SPEED;
    l.race = *(volatile u8 *)WC2_A_DESIRED_RACE;
    perr = wc2su_propose(xb_g.role, &l, buf);
    if (perr)                            /* DIAL's own choices invalid: send the */
        (void)wc2su_propose(WC2SU_ROLE_WAIT, &l, buf);   /* placeholder, halt both below */
    wc2_assert_active();
    xb_port_sync(WC2SU_K_SETUP, buf, WC2SU_REC_LEN);     /* DIAL-authoritative */
    err = perr ? perr : wc2su_unpack(buf, &rec);
    WC2_POINT(0x24);
    wc2_assert_active();
    xb_barrier_ex(WC2SU_K_RACE, wc2su_race_word(l.race), XB_NULL, XB_BF_CMP_CHECK, XB_NULL);
    wr = ((u32)xb_g.s.pad_a << 16) | xb_g.s.pad_b;      /* WAIT's race, on both */
    if (!err)
        err = wc2su_merge(&rec, wr, &wc2_m);
    e = err;
    h = err ? 0u : wc2su_hash(&wc2_m);
    wc2_assert_active();
    xb_barrier_ex(WC2SU_K_HASH, h, &e, 0, XB_NULL);
    mh = ((u32)xb_g.m.pad_a << 16) | xb_g.m.pad_b;
    sh = ((u32)xb_g.s.pad_a << 16) | xb_g.s.pad_b;
    v = wc2su_verdict(mh, xb_g.m.check, sh, xb_g.s.check);
    if (v)
        wc2_hs_fail(v);                  /* same verdict on both consoles */
    WC2_POINT(0x25);
    n = wc2su_writes(&wc2_m, w);
    if (!n)
        wc2_hs_fail(WC2SU_E_FORMAT);
    i = wc2su_pre_writes(&wc2_m, &w[n]);
    if (!i)
        wc2_hs_fail(WC2SU_E_RACE);
    n += i;
    for (i = 0; i < n; i++)
        wc2_store(&w[i]);
    wc2_sw_patched = 1;
    v = *(volatile u32 *)WC2SU_A_SCEN_SEL;           /* forced, never -1 (R1.2) */
    if (v >= WC2SU_NSCEN)
        wc2_hs_fail(WC2SU_E_SEL);
    wc2_lob.hash = h;
    wc2_lob.races = (wc2_m.race[0] << 8) | wc2_m.race[1];
    wc2_lob.sel = v;
    wc2_lob.lflags = wc2_m.lflags;
    wc2_assert_active();
    xb_barrier_ex(WC2SU_K_START, h, XB_NULL, XB_BF_CMP_HASH | XB_BF_CMP_CHECK, XB_NULL);
    wc2_lob.hs++;
    wc2_lob.go = 0;
    wc2_lob.phase = WC2_LOB_LOADING;
    wc2_lobby_clean(WC2SU_LS_LOADING);   /* both clean before leaving the menus */
    WC2_POINT(0x26);
}

/* Quit / return to the network (xb_quit_to_front -> XB_PORT.quit_restore): undo
 * the runtime patch of the PM_SET_SPEED switch entry. */
static void wc2_quit_restore(void)
{
    if (wc2_sw_patched)
        *(volatile u16 *)WC2SU_A_SW_ENTRY = (u16)WC2SU_SW_ORIG;
    wc2_wait_ui_restore();               /* resident 2.BIN dialog words */
    wc2_opp_ui_restore();                /* wc2-setup2: the Opponents row */
}

/* Rematch re-entry (integration-rehearsal F11): bring the lobby back to its
 * SETUP phase for the next Custom Scenario round, with the session still open.
 * Contract: both consoles call it at the SAME exchange index with the stream
 * LEFT (after wc2_net_leave) or never started, from foreground, unmasked; the
 * next setup screen then pumps the lobby and the next Start runs the full
 * handshake again (the setup hook needs the LOADING phase it sets). The
 * caller must NOT call wc2_net_enter() before this (it would make the stream
 * live again: this halts with D6015712 DETAIL 6, and live lobby exchanges
 * would be WC2_NF_FOREIGN). The next match's stream is started fresh by the
 * setup hook (wc2_net_start_match: OFF or LEFT; review I1). */
void wc2_setup_reenter(void)
{
    wc2_assert_active();
    if (wc2_n.state == WC2_NS_STREAM || wc2_n.state == WC2_NS_LEAVING)
        wc2_setup_fail(WC2_SD_PHASE);    /* the stream must be left first */
    wc2_lob.go = 0;
    wc2_lob.phase = WC2_LOB_SETUP;
    wc2_lob.reenters++;
    wc2_lobby_clean(WC2SU_LS_IDLE);      /* both clean before the menus load */
}

static void wc2_session_online(void)
{
    struct wc2_opts o;
    struct wc2_op ops[WC2_PLAN_MAX];
    u32 n, i;

    WC2_POINT(0x10);
    if (wc2_lob.phase != WC2_LOB_LOADING)
        wc2_setup_fail(WC2_SD_PHASE);
    /* both consoles at this hook after the same number of exchanges */
    wc2_lobby_until(WC2SU_LS_ARRIVED, WC2SU_LS_ARRIVED, WC2SU_LS_ARRIVED);
    if (wc2su_sides_ok(&wc2_m, *(volatile u8 *)WC2SU_A_SIDETBL,
                       *(volatile u8 *)(WC2SU_A_SIDETBL + 1u)) != WC2SU_OK)
        wc2_hs_fail(WC2SU_E_SIDES);
    wc2_lob.phase = WC2_LOB_DONE;
    WC2_POINT(0x11);
    wc2_net_start_match();           /* OFF (match 1) or LEFT (rematch): a fresh
                                        stream, live from here; netgame_init's
                                        pfnInit then finds it set up */
    wc2_ds_begin();                  /* Task 7b: monitor on, before the plan's first message */
    wc2_net_peer_address(wc2_peer);  /* role-derived, = the peer's gLocalAddr */
    wc2_net_set_pkt_speed(wc2_s.pkt);
    o.seed = wc2_s.seed;
    o.speed = wc2_m.speed;           /* the merged host speed (Task 4b) */
    o.pkt = wc2_s.pkt;
    o.race[0] = wc2_m.race[0];
    o.race[1] = wc2_m.race[1];
    wc2_s.speed = o.speed;
    wc2_s.map = wc2_m.scenario;
    n = wc2_session_plan(xb_g.role, &o, ops);
    if (n == WC2_PLAN_BAD)
        wc2_setup_fail(WC2_SD_PLAN);
    WC2_POINT(0x12);
    for (i = 0; i < n; i++)
        wc2_exec(&ops[i]);
    wc2_s.vbl_apply = xb_g.vbl;
    wc2_s.step_apply = xb_g.step;
    /* Task 5b, every match (rematch included): the timeout ladder's handler
     * state, the post-load alignment, the match ordinal of its hash */
    wc2g_to_init(&wc2_to);
    wc2g_align_arm(&wc2_al);
    wc2_s.match_n++;
    WC2_POINT(0x13);
}

/* new_game -> netgame_setup_players(pSaveGame), r4 passed through. */
u32 wc2_setup_players_hook(u32 save)
{
    u32 r;
    WC2_MAC_SAVE;
    wc2_s.sr_hook = xb_get_sr();
    wc2_span_once();
    wc2_s.hook_n++;
#ifndef WC2_NO_APPLY
    if (wc2_online()) {
        /* D13: only a fresh custom game may use the session (an attract demo
         * sets gbCustomGame too; a loaded save is local) */
        if (!wc2su_setup_ok(*(volatile u8 *)WC2_A_DEMO_MODE, *(volatile u8 *)WC2_A_CUSTOM_GAME, save))
            wc2_setup_fail(WC2_SD_NOTCUSTOM);
        wc2_session_online();
    }
#endif
    r = (u32)wc2_game_setup_players(save);
    WC2_POINT(0x14);
    WC2_MAC_RESTORE;
    return r;
}

/* ================================================ Task 4b: boot + menus == */

/* Main dispatcher mode 8 (pool 0x06005050): the session opens here, right
 * after boot init (2.BIN loaded) and before any player-paced screen (D18).
 * Online the intro is not run; the dispatcher then sets mode 4, as on its
 * native glCheatBits 0x04000000 skip path (0x06004FF6). The intro's effects
 * that are not replayed (NOTES "Task 4b"): *0x060C9752 = 1 only makes
 * title_menus show the title picture once; *0x00217018 = 60 and the language
 * screen are presentation. Offline the intro runs unchanged. */
void wc2_intro_hook(void)
{
    WC2_MAC_SAVE;
    wc2_span_once();
    if (!wc2_s.boot_done) {
        wc2_s.boot_done = 1;
        WC2_POINT(0x20);
        xb_session_start();          /* HELLO, wc2_bringup_sync, SEED; a local
                                        game returns inactive (offline) */
        wc2_net_obs = &wc2_obs;      /* Task 5b: exit carrier in the stream */
        if (wc2_online()) {
            wc2_lob.phase = WC2_LOB_SETUP;
            wc2_lob.last_vbl = xb_g.vbl;
            WC2_POINT(0x21);
            wc2_lobby_clean(WC2SU_LS_IDLE);  /* both clean before the title loads */
        }
    }
    if (!wc2_net_game())
        wc2_game_intro();
    WC2_MAC_RESTORE;
}

/* title_menus' main-menu call (pool 0x0603A650). Online the main menu is
 * never shown: the Custom Scenario screen runs directly, as the main menu's
 * own id-5 branch calls it (0x0020A528: r4 = r5 = 0); the main menu's entry
 * store *0x00212AC8 = 0 is kept. title_menus loops while gwGameMode is 4. */
void wc2_title_hook(void)
{
    WC2_MAC_SAVE;
    if (wc2_net_game()) {
        wc2_assert_active();
        *(volatile u8 *)WC2_A_MAINMENU_FLAG = 0;
        wc2_game_custom(0, 0);
    } else {
        wc2_game_main_menu();
    }
    WC2_MAC_RESTORE;
}

/* Attract start check (pools 0x0603A600 title_menus, 0x002110C8 menu idle):
 * online never (D13). */
u32 wc2_attract_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r = 0;
    WC2_MAC_SAVE;
    if (!wc2_net_game())
        r = wc2_game_attract(a0, a1, a2, a3);
    WC2_MAC_RESTORE;
    return r;
}

/* The menu runner's one-shot backup-memory check (pool 0x00210ED0 ->
 * BUP_Stat 0x06049294): online 0 = no format prompt on one console (D1);
 * online play never saves (D15). */
u32 wc2_bup_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r = 0;
    WC2_MAC_SAVE;
    if (!wc2_net_game())
        r = wc2_game_bup_stat(a0, a1, a2, a3);
    WC2_MAC_RESTORE;
    return r;
}

/* The menu runner's frame wait (pool 0x0021109C, every menu frame): the
 * original wait, then one lobby step; on WAIT, once DIAL has started, force
 * the menu to return (the loop exits on *0x00216E64 != 0, 0x00210FF4). */
u32 wc2_menu_frame_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r, before;
    WC2_MAC_SAVE;
    r = wc2_game_frame_wait(a0, a1, a2, a3);
    if (wc2_online()) {
        wc2_lob.menu_frames++;
        if (wc2_lob.phase == WC2_LOB_SETUP) {
            before = wc2_lob.steps;
            wc2_lobby_pump();
            wc2_lob.pump_menu += wc2_lob.steps - before;
        }
        if (wc2_lob.go && xb_g.role == WC2SU_ROLE_WAIT) {
            *(volatile u32 *)WC2_A_MENU_SEL = WC2SU_ID_FORCE;
            wc2_lob.forced++;
        }
    }
    WC2_MAC_RESTORE;
    return r;
}

/* DIAL's Start Game: refuse (stay on the screen) unless the selection is a
 * real map with two human-capable slots; then announce START in the lobby,
 * leave it on the same pair as WAIT, and run the handshake. */
static u32 wc2_dial_start(void)
{
    s32 sel = *(volatile s32 *)WC2SU_A_SCEN_SEL;
    const u8 *own = (const u8 *)WC2SU_A_OWNERS;
    u32 e;

    /* Review I3: no scenario picked (-1) -> a concrete index chosen here, on
     * the host, from the session seed (never the game's RNG), written before
     * the check and the proposal so the record and the hash carry it. */
    if (sel < 0) {
        sel = wc2su_resolve_sel(sel, (const u8 *)WC2SU_A_OWNERS, WC2SU_LIST_STRIDE,
                                wc2_s.seed + wc2_lob.reenters);   /* 6b, N1: a new pick per rematch */
        if (sel >= 0) {
            *(volatile s32 *)WC2SU_A_SCEN_SEL = sel;
            wc2_lob.resolved++;
        }
    }
    if (sel >= 0 && (u32)sel < WC2SU_NSCEN)
        own = (const u8 *)(WC2SU_A_OWNERS + (u32)sel * WC2SU_LIST_STRIDE);
    e = wc2su_start_ok(sel, own);
    if (e) {
        wc2_lob.refused++;
        return 0;
    }
    WC2_POINT(0x27);
    wc2_lobby_until(WC2SU_LS_START, WC2SU_LS_START, WC2SU_LS_ANY);
    wc2_lob.phase = WC2_LOB_HAND;
    wc2_handshake();
    return 1;
}

/* Custom Scenario's menu-runner calls (pool 0x0020A0EC: menu 4 at 0x00209EE6,
 * menu 6 at 0x00209F3C). */
u32 wc2_cs_menu(u32 menu, u32 mode, u32 cb)
{
    u32 r;
    WC2_MAC_SAVE;
    if (!wc2_net_game()) {
        r = wc2_game_menu(menu, mode, cb);
        WC2_MAC_RESTORE;
        return r;
    }
    wc2_wait_ui_apply();                 /* WAIT: "Waiting for host to start..." */
    wc2_opp_ui_apply();                  /* both: Opponents row hidden (wc2-setup2) */
    for (;;) {
        wc2_assert_active();
        if (menu == WC2SU_MENU_CS && xb_g.role == WC2SU_ROLE_WAIT && wc2_lob.go) {
            wc2_handshake();
            r = WC2SU_ID_START;
            break;
        }
        r = wc2_game_menu(menu, mode, cb);
        if (menu == WC2SU_MENU_CS && xb_g.role == WC2SU_ROLE_WAIT && wc2_lob.go)
            continue;                    /* forced exit: handshake at the top */
        if (menu == WC2SU_MENU_CS && xb_g.role == WC2SU_ROLE_DIAL && r == WC2SU_ID_START) {
            if (wc2_dial_start())
                break;
            continue;                    /* refused: stay on the screen */
        }
        if (wc2su_menu_locked(xb_g.role, menu, r)) {
            wc2_lob.locked++;
            continue;
        }
        break;
    }
    WC2_MAC_RESTORE;
    return r;
}

/* Custom Settings' menu-runner call (pool 0x0020A380, menu 5). */
u32 wc2_dlg_menu(u32 menu, u32 mode, u32 cb)
{
    u32 r;
    WC2_MAC_SAVE;
    if (!wc2_net_game()) {
        r = wc2_game_menu(menu, mode, cb);
        WC2_MAC_RESTORE;
        return r;
    }
    wc2_opp_ui_apply();                  /* both (normally done by wc2_cs_menu already) */
    for (;;) {
        wc2_assert_active();
        if (xb_g.role == WC2SU_ROLE_WAIT && wc2_lob.go) {
            r = 0;                       /* leave the dialog; Custom Scenario's
                                            next menu call runs the handshake */
            break;
        }
        if (xb_g.role == WC2SU_ROLE_WAIT)
            wc2_game_readback();         /* setup-ui.md Q2: the open may re-init
                                            the drop-downs; show the mirrored host values */
        wc2_lob.in_dlg = 1;
        r = wc2_game_menu(menu, mode, cb);
        wc2_lob.in_dlg = 0;
        if (xb_g.role == WC2SU_ROLE_WAIT && wc2_lob.go)
            continue;
        if (wc2su_menu_locked(xb_g.role, menu, r)) {
            wc2_lob.locked++;
            /* the drop-down already shows the refused choice: map the
             * (unchanged) globals back onto the widgets, as the screen
             * does at its entry (0x00209ED2) */
            wc2_game_readback();
            continue;
        }
        break;
    }
    WC2_MAC_RESTORE;
    return r;
}

/* One stream pump (at most one exchange per WC2_NET_PUMP_VBLS, wc2_net.c) with the gap
 * measurement: the largest VBL distance between two exchanges made from the
 * hooks is the margin against the stall watchdog (stall_vbls 900) and the
 * silent-phase bound (XB_SILENT_MAX_VBLS 480). Returns 1 if it exchanged. */
static u32 wc2_pump_measured(void)
{
    u32 before = xb_g.step, gap;

    xb_vbl_reinstall();              /* chain to whatever V-Blank-IN handler is set */
    wc2_require_unmasked();
    wc2_net_pump();
    if (xb_g.step == before)
        return 0;
    if (wc2_s.pump_last_vbl) {
        gap = xb_g.vbl - wc2_s.pump_last_vbl;
        if (gap > wc2_s.pump_gap_max)
            wc2_s.pump_gap_max = gap;
    }
    wc2_s.pump_last_vbl = xb_g.vbl;
    return 1;
}

/* meta_game_loop's per-iteration call: run it, then pump the stream once. */
/* Review I1 instrument: histogram of VBLs between frame-hook calls (0..6, 7+). */
u32 wc2_fh[8];
static u32 wc2_fh_last;

u32 wc2_frame_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r, t, p;
    WC2_MAC_SAVE;
    wc2_span_once();
    t = xb_g.vbl;
    if (wc2_fh_last) {                       /* review I1 instrument: frame period */
        p = t - wc2_fh_last;
        wc2_fh[p < 7u ? p : 7u]++;
    }
    wc2_fh_last = t;
    r = wc2_game_frame_fn(a0, a1, a2, a3);
    wc2_s.frames++;
    if (wc2_r6.st_drawn && wc2_r6.st_restore_n < WC2_ST_RESTORE_CALLS) {
        wc2st_restore((u8 *)WC2_VRAM_BASE, XB_NULL);    /* Task 6b: the sync text's map row */
        wc2_r6.st_restore_n++;
    }
    if (xb_g.active && !xb_g.halted && wc2_pump_measured()) {
        wc2_s.pump_frame_n++;
        if (!wc2_s.vbl_pump1)
            wc2_s.vbl_pump1 = xb_g.vbl;
    }
    wc2_exit_service(0);             /* Task 5b: tray / reset / pause quit -> EXIT */
    WC2_MAC_RESTORE;
    return r;
}

/* The Loading-screen animator 0x0604AC88 (loading flag 0x060D3184, one VBL
 * wait 0x060046D0, VDP2 cells), called after every chunk by the game's file
 * read wrappers (seek 0x060559B8, read 0x06055D24). new_game's map load runs
 * ~980 frames after netgame_setup_players with no frame hook (measured:
 * RED Start Game -> hook ~400 f, hook -> first tick ~980 f; the 4,096-B
 * diagnostic halted D6000001 at step 29 there): this keeps the stream
 * exchanging during that load. Foreground (it spins on the VBL counter). */
u32 wc2_load_anim_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    wc2_span_once();                 /* obligation (a): the FIRST hook call, before the
                                        library ever runs (its data lies in the span) */
    r = wc2_game_load_anim(a0, a1, a2, a3);
    if (xb_g.service && !xb_g.halted)
        xb_vbl_reinstall();          /* the game may have replaced V-Blank-IN */
    if (xb_g.active && !xb_g.halted && wc2_pump_measured())
        wc2_s.pump_load_n++;
    else if (wc2_lob.phase == WC2_LOB_SETUP || wc2_lob.phase == WC2_LOB_LOADING) {
        u32 before = wc2_lob.steps;      /* Task 4b: boot/menu/map loads before */
        wc2_lobby_pump();                /* the stream: keep the lobby live */
        wc2_lob.pump_load += wc2_lob.steps - before;
        if (wc2_lob.phase == WC2_LOB_LOADING && !wc2_r6.st_drawn && wc2_online() &&
            *(volatile u32 *)WC2_A_LOADING != 0u) {
            wc2st_draw((u8 *)WC2_VRAM_BASE);     /* Task 6b: "Synchronizing with opponent..." */
            wc2_r6.st_drawn = 1;
        }
    } else if (wc2_ka_due()) {           /* Task 5b: loads inside the results long op */
        xb_keepalive();
        wc2_ka_done();
        wc2_g5.ka_load++;
    }
    if (wc2_stream_live())
        wc2_exit_service(0);
    WC2_MAC_RESTORE;
    return r;
}

/* ============================================ Task 5b: the hooks (yaml) ==
 * Each pool word's sole loader(s): games/warcraft2.yaml, re-derived by
 * tests/test_port_wc2.py (EXE_HOOKS / OVL_HOOKS); evidence wc2_guard.h and
 * .superpowers/sdd/2026-10-29-warcraft2-network/task-5a-report.md. */

/* H-F (D17): app_fatal's final display call (pool 0x06046170 -> 0x06004094,
 * loader 0x06046150) -> this thunk. app_fatal has pushed r7,r6,r5,r4,r8,r9,pr
 * and moved r15 no further, so @r15 = its saved PR (= call site + 4) and r9 =
 * fmt. A C function cannot see its caller's r15, hence 4 instructions of asm.
 * Every fatal halts (offline too: the native ending is a silent `bra .`). */
void wc2_fatal_c(const u8 *buf, u32 len, u32 pr, u32 fmt) __attribute__((noreturn));
__asm__(
    "\t.pushsection .text\n"
    "\t.align 2\n"
    "\t.global _wc2_fatal_thunk\n"
    "_wc2_fatal_thunk:\n"
    "\tmov.l\t@r15,r6\n"
    "\tmov.l\t1f,r0\n"
    "\tjmp\t@r0\n"
    "\tmov\tr9,r7\n"
    "\t.align 2\n"
    "1:\t.long\t_wc2_fatal_c\n"
    "\t.popsection\n");

void wc2_fatal_c(const u8 *buf, u32 len, u32 pr, u32 fmt)
{
    (void)len;
    wc2_g5.fatal_head = wc2g_be32(buf);
    wc2_g5.fatal_fmt = fmt;
    wc2_g5.fatal_pr = pr;
    xb_g.detail = wc2g_fatal_site(pr);   /* 1..65, 0xFF = not a known site */
    xb_fatal(WC2_E_FATAL);
}

/* H-X (D20, D23): the V-Blank-IN routine's SYS_EXECDMP (pool 0x0604AA48,
 * loaders 0x0604A9D8 DCHG and 0x0604AA04 A+B+C+Start outside a match) is
 * `jsr **pool`, so the pool points at a glue WORD holding the shim. In the
 * ISR (SR.I 15) or the TGQ player: no session -> native; halter -> ignore;
 * session -> store the cause only (never block). The foreground
 * (wc2_exit_service) carries it. */
static void wc2_execdmp_shim(void)
{
    u32 pr, a;
    WC2_MAC_SAVE;
    pr = (u32)__builtin_return_address(0);
    a = wc2g_isr_action(xb_g.active, xb_g.halted);
    wc2_g5.isr_n++;
    if (a == WC2G_IA_NATIVE)
        (**wc2_sys_execdmp)();
    else if (a == WC2G_IA_FLAG)
        wc2g_isr_note(&wc2_isr, wc2g_isr_cause(pr), xb_g.vbl);
    WC2_MAC_RESTORE;
}
void (*const wc2_execdmp_word)(void) = wc2_execdmp_shim;

/* H-A (task-3 review I4): run_game -> packet_init (pool 0x06006924, loader
 * 0x0600682A), the last call before the priming gather of the first turn.
 * The original installs H-T (pool 0x060241D0) first; then, once per match,
 * both consoles leave the stream (the leave IS the alignment) and pass one
 * glue barrier, so the first turn's ladder starts within one RTT on both. */
u32 wc2_pkt_init_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    r = wc2_game_pkt_init(a0, a1, a2, a3);
    if (wc2g_align_due(&wc2_al, wc2_online(), xb_g.halted, *(volatile u8 *)WC2G_A_DEMO)) {
        wc2_require_unmasked();          /* D23 (SR 0x101 measured here, 5a) */
        WC2_POINT(0x34);
        wc2_exit_service(1);             /* BARRIER: a fresh request waits for the stream */
        wc2_net_leave();
        xb_barrier_ex(WC2G_K_ALIGN, wc2g_align_hash(*(volatile u16 *)WC2_A_MAP_FILE, wc2_s.match_n),
                      XB_NULL, XB_BF_CMP_HASH | XB_BF_CMP_CHECK, XB_NULL);
        wc2_net_enter();
        wc2_g5.align_n++;
        WC2_POINT(0x36);                 /* review I-6: in the match (a later halter must not
                                            read as 'alignment barrier running') */
    }
    WC2_MAC_RESTORE;
    return r;
}

/* H-T (plan R2.1): the in-game timeout handler gTimeoutHdlr (pool 0x060241D0,
 * loader 0x060241C6; native 0x060240F0 = dlg_load -> app_fatal). Called on
 * the 7th expiry of the game's ladder with cmd 0 (INIT), then 1 (UPDATE) per
 * further expiry, 3 (FREE) when the turn completes: halt after INIT + 8
 * UPDATEs (>= 900 VBL of a live link with no turn: the peer's GAME stopped).
 * A halt never returns to get_all_player_msgs, so its drop path (F8: gate
 * 0x060F6F1E -> drop_dead_player 0x06045558) is reached only on WAIT. */
void wc2_timeout_hook(u32 cmd)
{
    u32 r;
    WC2_MAC_SAVE;
    wc2_g5.to_calls++;
    wc2_g5.to_cmd = cmd;
    wc2_g5.gate0 = *(volatile u8 *)WC2G_A_DROP_GATE;          /* 0x060F6F1E (F8) */
    wc2_g5.gate11 = *(volatile u8 *)(WC2G_A_DROP_GATE + 11u);
    wc2_g5.gate17 = *(volatile u8 *)(WC2G_A_DROP_GATE + 17u);
    if (wc2_g5.gate0 || wc2_g5.gate11 || wc2_g5.gate17)
        wc2_g5.gate_nz++;
    r = wc2g_to_on_cmd(&wc2_to, cmd);    /* review I-7: an open drop gate halts too */
    if (wc2g_to_action(r, wc2_g5.gate0, wc2_g5.gate11, wc2_g5.gate17) == WC2G_TA_HALT) {
        xb_g.detail = r == WC2G_TA_HALT ? WC2G_GD_TIMEOUT : WC2G_GD_DROP_GATE;
        xb_fatal(WC2_E_GUARD);
    }
    WC2_MAC_RESTORE;
}

/* H-END (D20 fix row 6, D11, F1): netgame_end_game (pool 0x06004AEC, sole
 * loader 0x06004A62), reached by every exit from a match. Phase POST first.
 * A LOCAL end (in-match A+B+C+Start, or a local quit to the title) on one
 * console never runs the original (its PLAYER_LEFT would make the peer drop
 * this console and win): it is carried as an exchanged quit, and the leave
 * then ends only through the exit protocol's DONE -> wc2_quit (both
 * consoles, same pair). A match end (victory, defeat, Surrender) runs the
 * original (the winner needs the PLAYER_LEFT), leaves the stream (the loser
 * waits for the winner, bounded) and opens the results long operation. */
/* RC I-2 (final-review.md): the end-of-match outcome check (wc2_desync.h wc2ds_outcome_detail, host-tested).
 * Both consoles are past wc2_net_leave on the same pair (the stream is LEFT, so a glue barrier is legal, as at
 * H-A). The barrier compares the check word only; the verdict comes from the returned pair, so both consoles
 * decide the same: one VICTORY + one LOSS passes, and so does a draw (LOSS on both, 07/07, RC round 2);
 * anything else halts D6015725 08 00 DD WW (never a silent double Victory). Masked SR was refused before
 * the leave (D23). */
_Static_assert(WC2DS_K_OUTCOME_BAR >= XB_K_PORT_FIRST && WC2DS_K_OUTCOME_BAR <= XB_K_PORT_LAST &&
               WC2DS_K_OUTCOME_BAR != WC2G_K_ALIGN && WC2DS_K_OUTCOME_BAR != WC2G_K_EXIT &&
               WC2DS_K_OUTCOME_BAR != WC2RM_K_CHOICE && WC2DS_K_OUTCOME_BAR != WC2RM_K_VERDICT,
               "outcome barrier kind");
static void wc2_outcome_check(void)
{
    u32 d;
    WC2_POINT(0x37);
    xb_barrier_ex(WC2DS_K_OUTCOME_BAR, wc2ds_outcome_word(wc2_g5.end_mode), XB_NULL, XB_BF_CMP_CHECK, XB_NULL);
    wc2_g5.out_dial = ((u32)xb_g.m.pad_a << 16) | xb_g.m.pad_b;
    wc2_g5.out_wait = ((u32)xb_g.s.pad_a << 16) | xb_g.s.pad_b;
    d = wc2ds_outcome_detail(wc2_g5.out_dial, wc2_g5.out_wait);
    if (d) {
        xb_g.detail = d;
        xb_fatal(WC2_E_DESYNC);
    }
    WC2_POINT(0x31);
}

/* H-STATSIN (RC round 2, docs/wc2/stats-autodismiss-design.md (c1); pure part wc2_guard.h wc2g_stats_auto):
 * the stats loop's input step 0x06048448 (2.BIN pool 0x00205D18, sole loader 0x00205CDA; after the call the loop
 * reloads r1 from its pool before every use [S]). The native step runs first; online, in the results long op,
 * 20 s after the first stats iteration the dismiss edge (C pressed, raw active-low) is written to the event
 * word and its flag, before the loop reads them (0x00205CEC / 0x00205D28). Nothing is exchanged: the consoles
 * leave the stats at different times as with human presses, and H-VIEW's LONG_END barrier re-aligns them. */
static wc2_fn4 const volatile wc2_game_event_step = (wc2_fn4)WC2G_A_EVENT_STEP;
static struct wc2g_stats wc2_st;
u32 wc2_stats_input_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r, v;
    WC2_MAC_SAVE;
    r = wc2_game_event_step(a0, a1, a2, a3);
    v = wc2g_stats_auto(&wc2_st, wc2_online(), xb_g.phase == XB_PH_LONG_OP, xb_g.vbl);
    if (v) {
        *(volatile u32 *)WC2G_A_EV_WORD = v;
        *(volatile u32 *)WC2G_A_EV_FLAG = 1u;
        wc2_g5.st_injected = wc2_st.injected;
    }
    wc2_g5.st_t0 = wc2_st.t0;
    WC2_MAC_RESTORE;
    return r;
}

void wc2_end_game_hook(void)
{
    u32 xc;
    WC2_MAC_SAVE;
    wc2ds_end_match(&wc2_ds);
    if (!wc2_online() || !wc2_stream_live()) {
        wc2_game_end_game();             /* offline / no session match: native */
        WC2_MAC_RESTORE;
        return;
    }
    WC2_POINT(0x30);
    wc2_g5.end_n++;
    wc2_g5.end_mode = *(volatile u16 *)WC2G_A_GAME_MODE;
    wc2_g5.end_reset = *(volatile u32 *)WC2G_A_RESET_GUARD;     /* 0x060D3100: soft reset */
    wc2_g5.end_cause = wc2g_end_cause(wc2_g5.end_mode, wc2_g5.end_reset);
    xc = wc2g_end_exit_cause(wc2_g5.end_cause);
    wc2_require_unmasked();              /* D23: the leave and the long op block */
    if (xc) {
        wc2g_freq_note(&wc2_freq, xc, xb_g.vbl);
        wc2_exit_service(0);             /* stream live: our packets become EXIT */
        wc2_net_leave();                 /* returns only via DONE -> wc2_quit */
        xb_g.detail = WC2G_GD_EXIT_FLOW;
        xb_fatal(WC2_E_GUARD);
    }
    wc2_game_end_game();                 /* sends PLAYER_LEFT through the stream */
    wc2_exit_service(0);
    wc2_net_leave();                     /* LEFT on the same pair on both (bounded) */
    WC2_POINT(0x31);
    wc2_outcome_check();             /* RC I-2: one VICTORY + one LOSS, or a 07/07 draw, else D6015725 08 */
    wc2g_stats_reset(&wc2_st);       /* RC r2 (I-4): the 20 s stats timer, per match */
    xb_long_op_begin(WC2_RESULTS_MAX_VBLS);
    WC2_POINT(0x32);
    WC2_MAC_RESTORE;
}

/* H-FADEF / H-PICF (F2): the two fade loops of the results (main_victory's,
 * pool 0x06004CA4, loader 0x06004BEC; the victory picture's, 2.BIN pool
 * 0x002117D8, loader 0x002116D4) spin on cd_service 0x060472B8: the real
 * one still runs (it steps the playlist), then a paced keepalive. */
u32 wc2_cd_service_pump(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    r = wc2_game_cd_service(a0, a1, a2, a3);
    if (wc2_ka_due()) {
        xb_keepalive();
        wc2_ka_done();
        wc2_g5.ka_fade++;
    }
    WC2_MAC_RESTORE;
    return r;
}

/* H-LDFIN (review I-8, measured stagger-1): the Loading screen's finish
 * routine (0x0604AF24..0x0604AFDA, after the title's loads) waits on the
 * one-VBL wait 0x060046D0 (pool 0x0604B084, loader 0x0604AF54, called through
 * r9 up to ~150 times; r0-r3 are reloaded after every call) and then fades on
 * cd_service (pool 0x0604B0B0, loader 0x0604AFCC -> wc2_cd_service_pump).
 * With the peer still on the stats screen (keepalives every 2 VBL) this
 * console was silent ~170 VBL there, past xb_ka_limit: the peer halted
 * D600000B. Paced keepalive after the original wait, only in the results long op. */
u32 wc2_vbl_wait_pump(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    r = wc2_game_vbl_wait(a0, a1, a2, a3);
    if (wc2_ka_due()) {
        xb_keepalive();
        wc2_ka_done();
        wc2_g5.ka_vwait++;
    }
    WC2_MAC_RESTORE;
    return r;
}

/* H-GFS (Task 5c; docs/wc2/results-waits-coverage.md sec. 5): GFS_Fread
 * 0x06055D24 waits in 0x06055DC0, which calls the server step 0x0605613C once
 * per pass (pool 0x06055E58, sole loader 0x06055DF4, reloaded every pass; r0
 * is the result, r1-r7 are dead after it, r8-r11/r14 callee-saved). Every
 * file read the game makes goes through it, so a console loading the title
 * after the stats screen stayed silent 22-57 VBL per read while its peer
 * keepalived every 2 VBL; the peer's library entered resend recovery and its
 * keepalive blocked 143 VBL (6b stagger leg; the watchdog halts at 168).
 * Paced keepalive between passes, only in the results long op and never with
 * SR.I = 15 (D23: wc2g_gfs_ka_due; the core's other no-tick conditions halt
 * D6000004 in xb_keepalive, as for every pump); everywhere else a pass-through. */
u32 wc2_gfs_exec_pump(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r, sr;
    WC2_MAC_SAVE;
    r = wc2_game_gfs_exec(a0, a1, a2, a3);
    if (xb_g.active && xb_g.phase == XB_PH_LONG_OP) {
        sr = xb_get_sr();
        if ((sr & 0xF0u) == 0xF0u)
            wc2_g5.ka_gfs_masked++;
        else if (wc2g_gfs_ka_due(xb_g.active, xb_g.halted, 1u, xb_g.vbl, wc2_g5.ka_last, sr) && wc2_ka_due()) {
            if (xb_g.service && !xb_g.halted)
                xb_vbl_reinstall();      /* as the Loading animator: the load may have replaced V-Blank-IN */
            xb_keepalive();
            wc2_ka_done();
            wc2_g5.ka_gfs++;
        }
    }
    WC2_MAC_RESTORE;
    return r;
}

/* H-STATSF (F2/F7): the stats screen's per-frame routine 0x00211590 (2.BIN
 * pool 0x002056A8, two loaders 0x002055F6 / 0x00205620 in one iteration):
 * the picture fade above runs BEFORE the stats screen, so once its first
 * keepalive arms the watchdog's keepalive limit (~232 VBL) a stats screen
 * without one would halt D600000B. Paced (F7: two calls per iteration). */
u32 wc2_stats_frame_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    _Static_assert(WC2G_KA_VBLS == WC2_NET_PUMP_VBLS, "F7: keepalives paced at the pump spacing");
    r = wc2_game_stats_frame(a0, a1, a2, a3);
    if (wc2_ka_due()) {
        xb_keepalive();
        wc2_ka_done();
        wc2_g5.ka_stats++;
    }
    WC2_MAC_RESTORE;
    return r;
}

/* ================================================ Task 6b: Rematch / Quit ==
 * H-VIEW (title_menus' MP branch, pool 0x0603A64C, sole loader 0x0603A570;
 * native 0x060086AC = rts: the black loop after an online match). Both
 * consoles end the results long op (LONG_END barrier: the first one waits
 * for the other, bounded), then show the game's own dialog engine with a
 * glue record (wc2_rematch.h: Play Again? / Rematch / Quit to Lobby and a
 * status line) and exchange choice packets (kind 0x66, one per 2 VBL) until
 * the exchanged pairs decide (spec D-3): any Quit, or 900 pairs (30 s) with
 * no answer from one side, -> both quit to the network; both Rematch -> both back
 * to the Custom Scenario screen with the session open. The verdict is then
 * compared by a glue barrier (kind 0x67), so the two consoles leave on the
 * same step or halt FFFFFD1A. The dialog is re-opened in mode 0 after every
 * return (rematch-ui.md: same VBL, no flicker, cursor kept) inside this hook,
 * so the exchange never depends on title_menus' own call cadence. */
_Static_assert(WC2RM_A_RUN_DIALOG == WC2_A_MENU_RUNNER, "run_dialog is the menu runner (wc2_game_menu)");
_Static_assert(WC2RM_A_DLG_RESULT == WC2_A_MENU_SEL, "the dialog loop's result word");
_Static_assert(WC2RM_A_VIEW_GAMES_POOL == 0x0603A64CUL, "H-VIEW pool");
_Static_assert(WC2_CODE(0x16) == WC2_E_REMATCH, "rematch halter code");
_Static_assert(WC2RM_K_CHOICE >= XB_K_PORT_FIRST && WC2RM_K_VERDICT <= XB_K_PORT_LAST,
               "choice / verdict kinds are port barrier-class kinds");
_Static_assert(WC2RM_ROLE_DIAL == WC2SU_ROLE_DIAL, "xb_g.role convention");

static wc2rm_dlg_layout_fn const volatile wc2_game_dlg_layout = (wc2rm_dlg_layout_fn)WC2RM_A_DLG_LAYOUT;

static const char wc2_rm_title[] = "Play Again?";
static const char wc2_rm_btn_rematch[] = "Rematch";
static const char wc2_rm_btn_quit[] = "Quit to Lobby";
static struct wc2rm wc2_rm;
static struct wc2rm_dlg wc2_rm_dlg;
static u32 wc2_rm_rec[WC2RM_DLG_WORDS];
static u8 wc2_rm_status[WC2RM_STATUS_LEN + 1u];
static u32 wc2_rm_last_vbl;

static void wc2_rm_mirror(void)
{
    wc2_r6.local = wc2_rm.local;
    wc2_r6.peer = wc2_rm.peer;
    wc2_r6.counted = wc2_rm.counted;
    wc2_r6.verdict = wc2_rm.verdict;
    wc2_r6.reason = wc2_rm.reason;
    wc2_r6.verdict_step = wc2_rm.verdict_step;
}

/* An exit request (tray open, reset, a foreground quit) at the prompt is a
 * Quit choice (wc2_guard.h: the CHOICE context latches Quit). */
static void wc2_rm_exit_poll(void)
{
    u32 causes, a = wc2g_exit_poll2(&wc2_isr, &wc2_freq, WC2G_CX_CHOICE, xb_g.vbl, &causes);

    if (a == WC2G_XA_LATCH_QUIT) {
        if (wc2rm_on_local(&wc2_rm, WC2RM_C_QUIT))
            wc2_r6.exit_latch++;
        wc2_g5.x_causes = causes;
    } else if (a == WC2G_XA_OVERDUE) {
        xb_g.detail = WC2G_GD_EXIT_OVERDUE;
        xb_fatal(WC2_E_GUARD);
    }
}

/* One choice exchange if no verdict yet and WC2_NET_PUMP_VBLS have passed
 * since the previous one returned (stamped after the call, D26); then the
 * pair decides. Fix C1 (task-6b-early-review.md): never after the verdict,
 * or one console's extra 0x66 meets the peer's 0x67 barrier (FD1E on both). */
static void wc2_rm_step(void)
{
    struct xb_pkt p;
    u32 d, e, gap;

    if (!wc2rm_step_due(&wc2_rm, xb_g.vbl, wc2_rm_last_vbl, WC2_NET_PUMP_VBLS) || !wc2_online())
        return;
    wc2_require_unmasked();              /* D23: the exchange waits on the VBL tick */
    xb_vbl_reinstall();
    wc2_rm_exit_poll();
    d = wc2rm_out_data(&wc2_rm);
    p.tag = (u16)xb_g.step;
    p.pad_a = (u16)(d >> 16);
    p.pad_b = (u16)d;
    p.kind = (u8)WC2RM_K_CHOICE;
    p.info = (u8)xb_g.bar_ord;
    p.check = wc2_check_word();
    xb_exchange_checked(&p);
    gap = xb_g.vbl - wc2_rm_last_vbl;
    if (wc2_r6.steps && gap > wc2_r6.gap_max)
        wc2_r6.gap_max = gap;
    wc2_rm_last_vbl = xb_g.vbl;
    wc2_r6.steps++;
    if (xb_g.expect_tag == 0xFFFFFFFFUL)
        return;                          /* prefill copy */
    e = wc2rm_on_pair(&wc2_rm, xb_g.m.kind, xb_g.s.kind, xb_g.m.info, xb_g.s.info, xb_g.bar_ord,
                      xb_is_barrier_kind(xb_g.m.kind),
                      ((u32)xb_g.m.pad_a << 16) | xb_g.m.pad_b, ((u32)xb_g.s.pad_a << 16) | xb_g.s.pad_b);
    if (e) {
        xb_g.detail = e;
        xb_fatal(WC2_E_REMATCH);
    }
    wc2_rm_mirror();
}

/* run_dialog's per-frame callback (a game -> glue entry, D25): note the
 * cursor (finding B), exchange, redraw the status line; on a verdict end
 * the dialog loop (result 0x2C). */
static void wc2_rematch_cb(void)
{
    WC2_MAC_SAVE;
    wc2_r6.cb_n++;
    wc2rm_on_frame(&wc2_rm);
    wc2rm_hist_note(&wc2_rm_dlg.hist, *(volatile u32 *)WC2RM_A_HIST_CUR);
    wc2_rm_step();
    (void)wc2rm_status_text(&wc2_rm, wc2_rm_status);
    if (wc2_rm.verdict != WC2RM_V_PENDING)
        *(volatile s32 *)WC2RM_A_DLG_RESULT = (s32)WC2RM_ID_DONE;
    WC2_MAC_RESTORE;
}

void wc2_view_hook(void)
{
    s32 r;
    u32 mode, chk;
    WC2_MAC_SAVE;
    if (!wc2_online() || xb_g.phase != XB_PH_LONG_OP) {
        wc2_game_view_rts();             /* offline (and no results long op): native */
    } else {
        wc2_require_unmasked();              /* D23: the barriers and exchanges below block */
        WC2_POINT(0x40);
        wc2_g5.view_n++;
        wc2_r6.view_n++;
        xb_long_op_end();                    /* both POST; the first console waits for the other */
        WC2_POINT(0x41);
        wc2rm_init(&wc2_rm, xb_g.role);
        wc2rm_dlg_init(&wc2_rm_dlg);
        (void)wc2rm_status_text(&wc2_rm, wc2_rm_status);   /* before the layout pass: it fixes x */
        wc2rm_dialog_build(wc2_rm_rec, (u32)wc2_rm_title, (u32)wc2_rm_btn_rematch, (u32)wc2_rm_btn_quit,
                           (u32)wc2_rm_status);
        wc2rm_dialog_no_help(wc2_rm_rec);    /* fix I1: no "Z Help" on a 2-button prompt */
        wc2_rm_last_vbl = xb_g.vbl;
        wc2_r6.state = 1;
        mode = 3u;                           /* the first open; re-opens keep the cursor (mode 0) */
        while (wc2_rm.verdict == WC2RM_V_PENDING) {
            r = wc2rm_dlg_open(&wc2_rm_dlg, wc2_rm_rec, mode, wc2_rematch_cb,
                               (wc2rm_run_dialog_fn)wc2_game_menu,
                               wc2_game_dlg_layout, (volatile u32 *)WC2RM_A_DLG_SLOT_WORD,
                               (volatile s32 *)WC2RM_A_HIST_IDX, (volatile u32 *)WC2RM_A_HIST_CUR);
            mode = 0u;
            wc2_r6.opens++;
            wc2_r6.last_r = (u32)r;
            (void)wc2rm_on_local(&wc2_rm, wc2rm_choice_of_result((u32)r));
            wc2_rm_step();                   /* between opens too: bounded by the 900-pair timeout */
        }
        wc2_r6.state = 2;
        wc2_rm_mirror();
        WC2_POINT(0x42);
        chk = wc2rm_verdict_check(&wc2_rm);
        xb_barrier_ex(WC2RM_K_VERDICT, wc2rm_verdict_hash(&wc2_rm), &chk, XB_BF_CMP_HASH | XB_BF_CMP_CHECK,
                      XB_NULL);
        if (wc2_rm.verdict == WC2RM_V_QUIT) {
            wc2_r6.quits++;
            wc2_quit();                      /* both, on the same step (END barrier) */
        }
        /* WC2RM_V_REMATCH: both consoles, the same exchange index, stream LEFT */
        WC2_POINT(0x43);
        wc2rm_rematch_flush(&wc2_n, &wc2_rm_purge);
        wc2ds_rematch(&wc2_ds);              /* 7b: the monitor waits for the next begin_match */
        wc2_setup_reenter();                 /* 4b: lobby SETUP (clean handshake); the setup hook
                                                starts the next stream from LEFT (review I1) */
        if (xb_g.role == WC2SU_ROLE_DIAL && wc2_lob.resolved != wc2_r6.resolved_seen) {
            *(volatile s32 *)WC2SU_A_SCEN_SEL = -1;   /* review N1: a glue-resolved pick is not the
                                                         player's; Start with none picks again */
            wc2_r6.sel_reset++;
        }
        wc2_r6.resolved_seen = wc2_lob.resolved;
        /* title_menus re-tests gbMultiPlayer every iteration (0x0603A568): 0 takes the
         * main-menu pool 0x0603A650 -> wc2_title_hook -> Custom Scenario, the match-1
         * path, with gbMultiPlayer 0 until the setup hook's netgame_init(1), as in match 1 */
        *(volatile u8 *)WC2_A_MULTIPLAYER = 0;
        wc2_r6.st_drawn = 0;
        wc2_r6.st_restore_n = 0;
        wc2_r6.rematches++;
        wc2_r6.state = 0;
        WC2_POINT(0x44);
    }
    WC2_MAC_RESTORE;
}

/* The in-game dialog handler slot (pool 0x06015FC8 -> default_dialog_handler
 * 0x0601670C, sole loader 0x06015EE8 in new_game), plan R2.3 / D10 / D15:
 * online, dialog 12 (the Pause Menu) ret 18 Load / 19 Save / 26 Password ->
 * 21 Return, ret 20 End Scenario -> Return + the exchanged quit to the network;
 * dialogs 20/21 (the End Scenario confirm) with ret 0x8002: last_opt 44
 * Restart refused, 46 Quit -> the exchanged quit, 45 Surrender native
 * (wc2g_dialog_ret). The quit is carried by the stream; the game keeps
 * running (and exchanging) until both consoles reach DONE. */
u32 wc2_dialog_hook(u32 id, u32 ret)
{
    u32 r, quit, ret2;
    WC2_MAC_SAVE;
    wc2_g5.dlg_n++;
    /* dialog 12 (Pause Menu) and dialogs 20/21 (End Scenario confirm) online */
    ret2 = wc2g_dialog_ret(wc2_online(), id, ret, *(volatile u32 *)WC2G_A_LAST_OPT, &quit);
    if (ret2 != ret)
        wc2_g5.dlg_mapped++;
    if (quit) {
        wc2_g5.dlg_quit++;
        wc2g_freq_note(&wc2_freq, WC2G_X_QUIT, xb_g.vbl);
    }
    r = wc2_game_dlg_handler(id, ret2);
    WC2_MAC_RESTORE;
    return r;
}

/* activate_dialog 0x00210624's three entry pools (0x06016948 loader
 * 0x0601675C; 2.BIN 0x00210868 loader 0x0021084A; 0x00210E90 loader
 * 0x00210DB2), D10 fix 1: online the original's gbPauseGame store (0x0021075A)
 * is cleared after it returns, so no console pauses its simulation alone. */
u32 wc2_activate_dlg_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    r = wc2_game_activate_dlg(a0, a1, a2, a3);
    if (wc2g_pause_clear(wc2_online()) && *(volatile u8 *)WC2G_A_PAUSE) {
        *(volatile u8 *)WC2G_A_PAUSE = 0;    /* gbPauseGame 0x060FBD2E */
        wc2_g5.pause_clears++;
    }
    WC2_MAC_RESTORE;
    return r;
}

/* H-PAUSE28 (RC round 2, docs/wc2/input-devices-design.md §4.1): with no accepted port-1 device for 9 frames
 * meta_game_loop opens dialog 28 ("Controller Device Disconnected") through the activate_dialog wrapper, whose
 * hook clears gbPauseGame online, and then sets gbPauseGame = 1 DIRECTLY at 0x06006346, in the delay slot of
 * jsr 0x060478BC (pool 0x0600644C, sole loader 0x06006342; r9 = &gbPauseGame [S]), so the console whose pad was
 * pulled stopped simulating alone. Online the pause is cleared after that call too: dialog 28 still shows and
 * the match runs on under it on both consoles. 0x060478BC takes no arguments; after it returns the caller
 * reloads every scratch register it uses [S]. Offline: native. */
static wc2_fn4 const volatile wc2_game_pause28 = (wc2_fn4)WC2_A_PAUSE28_CALL;
u32 wc2_pause28_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    r = wc2_game_pause28(a0, a1, a2, a3);
    if (wc2g_pause_clear(wc2_online()) && *(volatile u8 *)WC2G_A_PAUSE) {
        *(volatile u8 *)WC2G_A_PAUSE = 0;    /* gbPauseGame 0x060FBD2E */
        wc2_g5.pause_clears++;
    }
    WC2_MAC_RESTORE;
    return r;
}

/* ==================================== Input devices (wc2_input.h) ==
 * docs/wc2/input-devices-design.md (user-approved): a Saturn mouse in port 2 used with the port-1 pad, a mouse
 * alone, and the 3D Control Pad in analog mode, auto-detected on every parse with no setting and no packet. The
 * port parser 0x06048338 is held by exactly two words of 1.BIN (none of 2.BIN), each with one loader [S]:
 *   H-IN-V pool 0x06048334 (loader 0x06048324, the V-Blank-OUT pad stub, r4 = 0), called from the VBL-OUT
 *          handler 0x06004490, whose prologue leaves SR alone [S]; the level the BIOS dispatch runs it at is
 *          unverified, so the rewrite is masked here too. Not a no-op: SR.I = 15 also holds off VBL-IN (level F)
 *          and the modem IRQ for the window -- bounded, straight-line, about 150 instructions, no loop (review M3);
 *   H-IN-F pool 0x06048524 (loader 0x06048454, top of the per-frame pad routine 0x06048448, r4 = 1): foreground.
 * One hook, wc2_in_hook, serves both pools. SR.I = 15 brackets exactly the chunk + accumulator read-modify-write (the SMPC ISR rewrites the chunk,
 * the VBL-OUT parse RMWs the accumulators) and SR is restored as it was.
 * Known window (review M1, accepted): SR is restored BEFORE the native parser runs, so in the foreground an SMPC
 * delivery can land between xb_set_sr and the decoder's b0/b1 read (0x06048096-0x060480A2); that one per-frame
 * cook then sees the unmerged pad (a held mouse button reads released for one frame; deltas are not lost: port 2 is
 * still unconsumed and the next call takes them). Not closed: holding the mask across the parse would also cover
 * its step / map-scroll calls (0x0604C040, 0x0601099C/09EC/08A0/0914), an unbounded, unmeasured window under
 * SR.I = 15. Local UI only (D28). Revisit if hardware shows drag boxes ending early.
 * Online, before the native parser, wc2in_apply() rewrites the game's copy of the SMPC peripheral chunk
 * (0x060FBD58) in place and adds the mouse movement to the cursor delta accumulators (0x060D3088 / 0x060D308C).
 * D28: local UI state only -- the chunk, the pad words, the accumulators and the cursor have 0 loaders in the
 * 470-function simulation reach (design §2.2); every device reaches the game as ordinary pad bits, so the
 * consoles still exchange only order packets. D23: no library call, no wait, bounded (one 32-byte chunk).
 * D24: the parser through a const volatile pointer. D25: MAC saved; no mul at -Os (tests/test_port_wc2.py).
 * Offline: the native parser only. */
static wc2_fn1 const volatile wc2_game_pad_parse = (wc2_fn1)WC2IN_A_PARSE;

/* Keyboard + multitap (wc2_kbd.h, port.c "Keyboard + multitap" below): the per-delivery part runs in the same SR.I = 15
 * window -- wc2kb_tap() BEFORE the rewrite (wc2-kbd2: both ports walked, direct or 6P tap; the keyboard decoded, the
 * chunk rewritten in place as "port 1 = the pad or F0, port 2 = the mouse as a direct mouse or F0", which
 * wc2in_apply_ctx() then merges as before), wc2kb_fold() (the mouse in a menu: Up / Down steps), wc2kb_inject() AFTER it
 * (a keyboard alone gets a synthesized pad; the keyboard as pad buttons by context). All straight-line
 * (tests/test_wc2_kbd.py sh2: no call, no control-flow cycle); the window is about twice the wc2-input one (two
 * unrolled six-connector walks, bounded, still no loop). The context: wc2_kb.map, set in the FOREGROUND call before the
 * step (the VBL-OUT call reuses the last frame's value; it cannot read the foreground state consistently). */
wc2kb_t wc2_kb;                      /* global: read by the paired-run harness (glue_symbols.json) */
static void wc2_kbd_frame(void);
static u32 wc2_kbd_in_game(void);

static void wc2_in_step(void)
{
    s32 mdy;
    u32 t = wc2kb_tap(&wc2_kb, (volatile u8 *)WC2IN_A_PERIPH, *(volatile u32 *)WC2KB_A_CNT);
    (void)wc2in_apply_ctx((volatile u8 *)WC2IN_A_PERIPH, (volatile s32 *)WC2IN_A_DX, (volatile s32 *)WC2IN_A_DY,
                          wc2_kb.map ? 0u : 1u, &mdy);
    wc2kb_fold(&wc2_kb, mdy, WC2KB_T_FRESHLY(t));
    wc2kb_inject(&wc2_kb, (volatile u8 *)WC2IN_A_PERIPH);
}

u32 wc2_in_hook(u32 r4)
{
    u32 r, sr;
    WC2_MAC_SAVE;
    if (wc2_online()) {
        if (r4 == 1u)
            wc2_kb.map = (u8)(wc2_kbd_in_game() ? 1u : 0u);   /* foreground: the map owns the screen this frame */
        sr = xb_get_sr();
        xb_sr_mask();
        wc2_in_step();
        xb_set_sr(sr);
    }
    r = (u32)wc2_game_pad_parse(r4);
    if (r4 == 1u && wc2_online())
        wc2_kbd_frame();             /* foreground only: key events and scrolling, never from the VBL-OUT call */
    WC2_MAC_RESTORE;
    return r;
}

/* ==================================== Keyboard + multitap (wc2_kbd.h) ==
 * docs/wc2/keyboard-multitap-design.md (user-approved), docs/wc2/hotkey-resolver-re.md (a1827db / 1a6623a, verified
 * task-hotkey-re-verify.md) and the coordinator's decisions of 2026-11-06. A Saturn keyboard and / or mouse in a 6P tap
 * on PORT 2, with the port-1 pad. Online only (the input hook is native offline).
 *   - Mouse in the tap: exactly the port-2 mouse of the input devices (wc2_in_step).
 *   - Keys: the per-delivery decode queues key-downs (makes only, never repeats); here, in the FOREGROUND per-frame
 *     call, one key per frame is posted to the game's own event queue (poster 0x06041B60, the routine that posts the
 *     pad's events from this same per-frame routine), as EVENT{no = 0 key-down, wParam = WC2KB_EV_MAGIC, lParam byte
 *     0 = the modifiers (the dequeue rewrites nState from its own modifier tracking), nScan}, only while the game owns the map (event-hook slot 0 = wc2_kbd_keydown) and its queue has room. The
 *     native dispatcher hands it to slot 0 = wc2_kbd_keydown: H-KEY, the pool word 0x06016D9C that game_reset_handlers
 *     0x06016CB0 installs (sole loader 0x06016CBA; a pool patch, because game_reset_handlers rewrites slot 0 on every
 *     target_on / placebox_on).
 *   - Scrolling: arrows / numeric keypad held -> cell_set_pos 0x06010A48 (local view; D28 legs in the report).
 * D28: nothing here writes shared state. Orders go out only through the game's own packet senders, reached by the
 * game's own button callbacks (the resolver replicates portrait_lclick's execute loop 0x060323BC-0x0603241A) or
 * native functions (target_off / placebox_off, the native key hook's Ctrl+C / speed). The glue writes gpActionUnit
 * 0x060CE488 and gButtonNum 0x060CE498 (0 loaders in the 470-function simulation reach, this session), the view
 * table 0x060D5A38 (0 in reach) and the pad bytes of the SMPC chunk (0 in reach, input-devices-design §2.2).
 * D23: posting, scrolling and the resolver run in the foreground, outside the SR window, no wait. D24: every game
 * routine through a const volatile pointer. D25: MAC saved in both hooks. */
typedef void (*wc2_fnv1)(u32);
static wc2_fnv1 const volatile wc2_game_key_hook = (wc2_fnv1)WC2KB_A_KEYHOOK;
static wc2_fnv1 const volatile wc2_game_post_event = (wc2_fnv1)WC2KB_A_POST;
static wc2_fn2 const volatile wc2_game_cell_set_pos = (wc2_fn2)WC2KB_A_CELLPOS;
static wc2_fn4 const volatile wc2_game_target_is_on = (wc2_fn4)WC2KB_A_TGT_ON;
static wc2_fn4 const volatile wc2_game_placebox_is_on = (wc2_fn4)WC2KB_A_PBOX_ON;
static wc2_fn0 const volatile wc2_game_cancel_all = (wc2_fn0)WC2KB_A_CANCELALL;
static wc2_fn4 const volatile wc2_game_sound = (wc2_fn4)WC2KB_A_SND;

#define WC2KB_HK_NONE   0u
#define WC2KB_HK_DONE   1u
#define WC2KB_HK_DEFER  2u
#define WC2KB_WHY_STATN 1u
#define WC2KB_WHY_OWNER 2u
#define WC2KB_WHY_CARD  3u
#define WC2KB_WHY_TBL   4u
#define WC2KB_WHY_NOBTN 5u
#define WC2KB_WHY_ACT   6u
#define WC2KB_WHY_MAP   7u
/* 1.BIN code range a button callback must lie in (the 24 pfBtnAction / 65 pfCanDisplay all do, RE §1.1) */
#define WC2KB_CODE_LO   0x06004000UL
#define WC2KB_CODE_HI   0x060C0000UL

struct wc2_kbs {
    u32 posted, dropped, natives, blocked, views_saved, views_loaded, hotkeys, hk_none, deferred, cancels, scrolls;
    u32 last_ev, last_kind, last_arg, last_card, last_btn;
    u16 defer_ev;
    u8 defer_n, defer_pending;
    u32 why;                         /* the resolver's last refusal (WC2KB_WHY_*) */
    u32 nlog, log[16];               /* every key the wrapper handled: key | kind << 12 | result << 16 | why << 20 |
                                        card << 24 (the paired-run harness reads it) */
};
struct wc2_kbs wc2_kbs;              /* global: the harness reads the counters */

u32 wc2_kbd_keydown(u32 ev);

/* the map owns the screen: GAME_RUN, no dialog, not the demo / idle mode (RE §3.2's guards). Checked when a key is
 * POSTED and again when it is DISPATCHED (early review I-1: an event queued ahead of the key can open a dialog) */
static u32 wc2_kbd_map_open(void)
{
    return *(volatile u16 *)WC2KB_A_GAMEMODE == WC2KB_GAME_RUN && !*(volatile u32 *)WC2KB_A_ACTDLG &&
           !*(volatile u8 *)WC2KB_A_IDLE;
}

static u32 wc2_kbd_in_game(void)
{
    return *(volatile u32 *)WC2KB_A_HOOK0 == (u32)wc2_kbd_keydown && wc2_kbd_map_open();
}

static void wc2_kbd_post(u32 ev)
{
    u32 e[4];
    volatile u8 *b = (volatile u8 *)e;
    e[0] = 0u; e[1] = 0u; e[2] = 0u; e[3] = 0u;
    b[2] = (u8)(WC2KB_EV_MAGIC >> 8);       /* no = 0 (key-down); wParam = the glue's mark */
    b[3] = (u8)WC2KB_EV_MAGIC;
    b[8] = (u8)((ev >> 8) & 0x0Fu);          /* lParam byte 0: the modifiers (see below) */
    b[12] = (u8)ev;                          /* nScan */
    b[13] = (u8)((ev >> 8) & 0x0Fu);         /* nState: modifiers only, never lock bits (RE §5.4) */
    wc2_game_post_event((u32)e);
    wc2_kbs.posted++;
}

static void wc2_kbd_frame(void)
{
    u32 ev, arg, k;
    s32 dx, dy;
    if (!wc2_kbd_in_game() || !wc2_kb.kbd) {
        /* keys typed outside the map never fire later; nor do keys queued before the tap / keyboard was pulled
         * (early review M-1: flushed HERE, on the reading side -- never by moving rd inside the masked release,
         * which the VBL-OUT call can interleave with a foreground pop) */
        while (wc2kb_pop(&wc2_kb, &ev))
            wc2_kbs.dropped++;
        wc2_kbs.defer_pending = 0u;
        (void)wc2kb_scroll(&wc2_kb, &dx, &dy);
        return;
    }
    if (wc2kb_scroll(&wc2_kb, &dx, &dy)) {
        (void)wc2_game_cell_set_pos((u32)(*(volatile s16 *)WC2KB_A_CAMX + dx),
                                    (u32)(*(volatile s16 *)WC2KB_A_CAMY + dy));
        wc2_kbs.scrolls++;
    }
    if (*(volatile u8 *)(WC2KB_A_QBASE + WC2KB_Q_COUNT) >= WC2KB_POST_QMAX)
        return;
    if (wc2_kbs.defer_pending) {
        wc2_kbs.defer_pending = 0u;
        wc2_kbd_post(wc2_kbs.defer_ev);
        return;
    }
    while (wc2kb_pop(&wc2_kb, &ev)) {
        k = wc2kb_action(ev, &arg);
        if (k == WC2KB_A_NONE || k == WC2KB_A_BLOCK) {
            if (k == WC2KB_A_BLOCK)
                wc2_kbs.blocked++;
            continue;                        /* never posted: the native target hangs / is a stub / save-load */
        }
        wc2_kbd_post(ev);
        return;
    }
}

/* the two indirect calls into game button callbacks; the host test (kbd_port_test.c) defines them first */
#ifndef WC2KB_CALL_U1
#define WC2KB_CALL_U1(fn, p) ((wc2_fnu1)(fn))(p)
#endif
#ifndef WC2KB_CALL_V1
#define WC2KB_CALL_V1(fn, p) ((wc2_fnv1)(fn))(p)
#endif

static u32 wc2_kbd_can(u32 fn, u32 parm)
{
    if (fn < WC2KB_CODE_LO || fn >= WC2KB_CODE_HI)
        return 0u;
    return WC2KB_CALL_U1(fn, parm);
}

/* The PC status_key_down, replicating the native execute loop (hotkey-resolver-re.md §3.2, every guard) */
static u32 wc2_kbd_hotkey(u32 ascii)
{
    u32 su, card, cb, n, btns, tbl, b, act;
    wc2_kbs.why = 0u;
    if (!wc2_kbd_map_open()) {
        wc2_kbs.why = WC2KB_WHY_MAP;
        return WC2KB_HK_NONE;
    }
    if (*(volatile u8 *)WC2KB_A_STCHANGE)
        return WC2KB_HK_DEFER;               /* the selection is not folded into the status yet: next frame */
    if (!*(volatile u8 *)WC2KB_A_STATN) {
        wc2_kbs.why = WC2KB_WHY_STATN;
        return WC2KB_HK_NONE;
    }
    su = *(volatile u32 *)WC2KB_A_STATUNIT;
    if (!su || *(volatile u8 *)(su + 0x24u) != *(volatile u8 *)WC2KB_A_LOCAL) {
        wc2_kbs.why = WC2KB_WHY_OWNER;
        return WC2KB_HK_NONE;                /* no unit, or not the local player's */
    }
    card = wc2kb_card(*(volatile u8 *)WC2KB_A_SPECIAL, *(volatile u8 *)WC2KB_A_GROUP, *(volatile u8 *)(su + 29u));
    wc2_kbs.last_card = card;
    if (card >= WC2KB_NCARDS) {
        wc2_kbs.why = WC2KB_WHY_CARD;
        return WC2KB_HK_NONE;
    }
    cb = WC2KB_A_GCARDS + (card << 3);
    n = *(volatile u16 *)cb;
    btns = *(volatile u32 *)(cb + 4u);
    tbl = *(volatile u32 *)WC2KB_A_STRS;
    if (!tbl || btns < 0x06000000UL || btns >= 0x06100000UL) {
        wc2_kbs.why = WC2KB_WHY_TBL;
        return WC2KB_HK_NONE;
    }
    b = wc2kb_find(btns, n, tbl, ascii, wc2_kbd_can);
    wc2_kbs.last_btn = b;
    if (!b) {
        wc2_kbs.why = WC2KB_WHY_NOBTN;
        return WC2KB_HK_NONE;
    }
    act = *(volatile u32 *)(b + 8u);
    if (act < WC2KB_CODE_LO || act >= WC2KB_CODE_HI) {
        wc2_kbs.why = WC2KB_WHY_ACT;
        return WC2KB_HK_NONE;
    }
    if (act != WC2KB_A_SETCARD)
        *(volatile u32 *)WC2KB_A_ACTUNIT = 0u;          /* gpActionUnit = NULL unless a card switch */
    WC2KB_CALL_V1(act, *(volatile u8 *)(b + 13u));     /* pfBtnAction(bBtnActionParm) */
    (void)wc2_game_sound(WC2KB_SND_BUTTON, 0u, 1u, 0u);
    *(volatile u32 *)WC2KB_A_BTNNUM = 0u;              /* gButtonNum */
    return WC2KB_HK_DONE;
}

/* H-KEY: event-hook slot 0 (key-down) while the game owns the map. A key the glue did not post (wParam not the mark),
 * or any key offline or in the idle / demo mode, goes to the native hook unchanged. */
u32 wc2_kbd_keydown(u32 ev)
{
    volatile u8 *e = (volatile u8 *)ev;
    u32 key, k, arg, r = 0u, ne[4];
    volatile u8 *nb = (volatile u8 *)ne;
    WC2_MAC_SAVE;
    if (!wc2_online() || e[2] != (u8)(WC2KB_EV_MAGIC >> 8) || e[3] != (u8)WC2KB_EV_MAGIC ||
        *(volatile u8 *)WC2KB_A_IDLE) {
        key = 0u;
        k = WC2KB_A_NONE;
        arg = 0u;
        wc2_game_key_hook(ev);
    } else {
        /* the modifiers come from lParam, NOT nState: the game's GDS dequeue 0x06041C38 (key-down case,
         * 0x06041DC0) runs 0x0020B808, which tracks Shift / Ctrl / Alt in 0x00213330 from the modifier keys' OWN
         * events, then 0x0020B928, which overwrites nState with that byte & 0x0F (0x0020B99C-0x0020B9A6). The glue
         * posts no modifier events, so nState always arrives 0 (paired runs kbd1-kbd3: Shift+F2 as F2, Ctrl+C as
         * 'c'); lParam is copied untouched by the poster and the dequeue */
        key = ((u32)(e[8] & 0x0Fu) << 8) | e[12];
        k = wc2_kbd_map_open() ? wc2kb_action(key, &arg) : WC2KB_A_NONE;   /* I-1: dispatch-time guard */
        arg = k == WC2KB_A_NONE ? 0u : arg;
        wc2_kbs.last_ev = key;
        wc2_kbs.last_kind = k;
        wc2_kbs.last_arg = arg;
    }
    if (k == WC2KB_A_NATIVE) {
        ne[0] = 0u; ne[1] = 0u; ne[2] = 0u; ne[3] = 0u;
        nb[12] = (u8)arg;
        nb[13] = (u8)(arg >> 8);
        wc2_game_key_hook((u32)ne);
        wc2_kbs.natives++;
    } else if (k == WC2KB_A_VIEW_SAVE) {
        *(volatile u16 *)(WC2KB_A_VIEWS + (arg << 2)) = *(volatile u16 *)WC2KB_A_CAMX;
        *(volatile u16 *)(WC2KB_A_VIEWS + (arg << 2) + 2u) = *(volatile u16 *)WC2KB_A_CAMY;
        wc2_kbs.views_saved++;
    } else if (k == WC2KB_A_VIEW_LOAD) {
        (void)wc2_game_cell_set_pos((u32)*(volatile s16 *)(WC2KB_A_VIEWS + (arg << 2)),
                                    (u32)*(volatile s16 *)(WC2KB_A_VIEWS + (arg << 2) + 2u));
        wc2_kbs.views_loaded++;
    } else if (k == WC2KB_A_HOTKEY) {
        r = wc2_kbd_hotkey(arg);
        if (r == WC2KB_HK_DEFER) {
            if (wc2_kbs.defer_n < WC2KB_DEFER_MAX) {
                wc2_kbs.defer_n++;
                wc2_kbs.defer_ev = (u16)key;
                wc2_kbs.defer_pending = 1u;
                wc2_kbs.deferred++;
            } else {
                wc2_kbs.defer_n = 0u;
            }
        } else {
            wc2_kbs.defer_n = 0u;
            if (r == WC2KB_HK_DONE) {
                wc2_kbs.hotkeys++;
            } else if (arg == WC2KB_HK_ESC &&
                       ((wc2_game_target_is_on(0u, 0u, 0u, 0u) & 0xFFu) ||
                        (wc2_game_placebox_is_on(0u, 0u, 0u, 0u) & 0xFFu))) {
                wc2_game_cancel_all();        /* placebox_off(1) / target_off(1): stop_peons, a native packet */
                wc2_kbs.cancels++;
            } else {
                wc2_kbs.hk_none++;
            }
        }
    } else if (k == WC2KB_A_BLOCK) {
        wc2_kbs.blocked++;
    }
    if (key)
        wc2_kbs.log[wc2_kbs.nlog++ & 15u] = (key & 0xFFFu) | (k << 12) | ((r & 0xFu) << 16) |
                                            ((wc2_kbs.why & 0xFu) << 20) | ((wc2_kbs.last_card & 0xFFu) << 24);
    WC2_MAC_RESTORE;
    return 0u;
}

/* ========================================== Task 7b: desync detection ==
 * Pure logic: wc2_desync.h (host-tested, tests/test_wc2_desync.py). Plan
 * R2.2: H-GATHER + H-HASH (WC2DS_HHASH, default 1) + the backstops; the
 * monitor rides the observer table (on_write / on_peer). Each pool word's
 * sole loader: games/warcraft2.yaml, re-derived by tests/test_port_wc2.py
 * (EXE_HOOKS); evidence task-7a-report.md §3. Every halt is D6015725
 * (WC2_E_DESYNC), DETAIL = wc2ds_detail (KKSSDDWW, role-ordered). Offline
 * every hook only calls the original. Foreground; a halt never blocks (D23). */
_Static_assert(WC2_E_DESYNC == WC2DS_E_DESYNC, "desync halter code");
_Static_assert(WC2_E_DESYNC == WC2_CODE(0x25), "desync halter code");
_Static_assert(WC2_S0 == 0u, "begin_match S0 = the plan's net_add_player start sequence");
static wc2_fn4 const volatile wc2_game_check_sync_values = (wc2_fn4)WC2DS_A_SYNC_VALUES;
static wc2_fn4 const volatile wc2_game_dpacket_check_sync = (wc2_fn4)WC2DS_A_CHECK_SYNC;
static wc2_fn4 const volatile wc2_game_netsend_msg = (wc2_fn4)WC2DS_A_NETSEND;
static wc2_fn4 const volatile wc2_game_sync_start_recv = (wc2_fn4)WC2DS_A_GOT_SYNC_START;
static wc2_fn4 const volatile wc2_game_start_syncing = (wc2_fn4)WC2DS_A_START_SYNCING;

/* gMsgTbl / sgNetNodes entries of the two nodes: compile-time bases, so the
 * index is a 4-byte table load, never a runtime multiply by the strides
 * (0xD0, 0x1A14: -Os would emit mul.l, D25 / rehearsal F13). */
static const u32 wc2_ds_msg[2] = { WC2DS_A_MSG_TBL, WC2DS_A_MSG_TBL + WC2DS_MSG_STRIDE };
static const u32 wc2_ds_node[2] = { WC2DS_A_NET_NODES, WC2DS_A_NET_NODES + WC2DS_NODE_STRIDE };
static u32 wc2_ds_rx;                /* RX ring cursor of the peer half of the monitor */
static u32 wc2_ds_txend[256];        /* TX end index of this console's message per 8-bit seq (drain) */
static struct wc2ds_txlog wc2_ds_log; /* (tag, TX read index) of the last WC2DS_TXLOG packets (drain) */

/* wc2_session_online, right after the fresh stream starts and before the
 * plan (netgame_init, net_add_player(S0), net_srand): both consoles at the
 * same lockstep point (the ARRIVED lobby pair), every game message of the
 * match on both sides of the ledger. */
static void wc2_ds_begin(void)
{
    wc2ds_begin_match(&wc2_ds, WC2_S0);
    wc2_ds_rx = wc2_n.rx_wr;         /* the stream was just rebuilt: 0 */
    xb_zero(wc2_ds_txend, sizeof wc2_ds_txend);
    wc2ds_txlog_init(&wc2_ds_log);
}

/* Before every D6015725 halt (wc2_desync.h wc2ds_drain_done; rehearsal F9,
 * measured in desync_plant-2): keep the stream going, paced at WC2_PACE_VBLS
 * (= WC2_NET_PUMP_VBLS) from this function's own last exchange (a nested call
 * from on_peer runs before the outer pump stamps its VBL), until the peer
 * must hold THIS console's message of the mismatching sequence (its last
 * byte's packet + q returned; fix round 1, review I-1: not the whole TX
 * backlog) + WC2DS_DRAIN_EXTRA pairs for the peer's own drain, so the peer
 * holds the same pair and can halt with the same code and DETAIL. Bounded
 * between pumps (WC2_DS_DRAIN_VBLS, a dead-VBL poll count, the stream
 * leaving; one pump can itself wait up to the library's timeout); the halt
 * follows either way. No drain when masked, in an
 * interrupt or with no live stream (D23: never block there). While draining
 * the monitor still feeds but never halts (wc2_ds_draining). */
#define WC2_DS_DRAIN_VBLS 360u
static u32 wc2_ds_draining;
/* instrument, peeked by the paired run: [0] drain pairs exchanged, [1] TX
 * backlog at entry (B), [2] bytes of the needed message not yet sliced at
 * entry, [3] mark tag (0xFFFFFFFF = not sliced at entry), [4] own returned
 * tag at entry, [5] q, [6] seq8, [7] exit: 1 done, 2 bound / dead VBL /
 * stream gone, 3 no drain (masked, interrupt, no stream) */
u32 wc2_ds_dbg[8];

static u32 wc2_ds_sliced(u32 end, u32 *tag)
{
    return wc2ds_txlog_tag(&wc2_ds_log, end, tag);
}

static void wc2_ds_drain(u32 seq8) __attribute__((noinline));
static void wc2_ds_drain(u32 seq8)
{
    struct wc2ds_drain x;
    const struct xb_pkt *own;
    u32 v0 = xb_g.vbl, last = xb_g.vbl, pv = xb_g.vbl, spin = 0, step, end, tag = 0, sl;

    if (wc2_ds_draining)
        return;
    wc2_ds_draining = 1;
    wc2_ds_dbg[7] = 3;
    if (!wc2_online() || !wc2_stream_live() || xb_in_interrupt() || (xb_get_sr() & 0xF0u) == 0xF0u)
        return;
    end = wc2ds_txend_get(wc2_ds_txend, seq8, wc2_n.tx_wr);
    own = xb_g.role ? &xb_g.m : &xb_g.s;
    sl = wc2_ds_sliced(end, &tag);
    wc2_ds_dbg[1] = wc2_net_tx_backlog(&wc2_n);
    wc2_ds_dbg[2] = ((end - wc2_n.tx_rd) & 0x80000000UL) ? 0u : end - wc2_n.tx_rd;
    wc2_ds_dbg[3] = sl ? tag : 0xFFFFFFFFUL;
    wc2_ds_dbg[4] = own->tag;
    wc2_ds_dbg[5] = xb_g.queue;
    wc2_ds_dbg[6] = seq8 & 0xFFu;
    wc2_ds_dbg[7] = 1;
    wc2ds_drain_init(&x);
    if (wc2ds_drain_done(&x, sl, tag, own->tag, xb_g.queue))
        return;                      /* (never at entry: EXTRA pairs always follow) */
    for (;;) {
        if (xb_g.vbl != pv) {
            pv = xb_g.vbl;
            spin = 0;
        }
        if (xb_g.vbl - v0 > WC2_DS_DRAIN_VBLS || ++spin > 0x800000UL || !wc2_stream_live() || xb_g.halted) {
            wc2_ds_dbg[7] = 2;
            return;                  /* bound, dead VBL, stream gone: halt now */
        }
        if (xb_g.vbl - last < WC2_PACE_VBLS)
            continue;
        step = xb_g.step;
        wc2_net_pump();
        if (xb_g.step == step)
            continue;
        last = xb_g.vbl;
        wc2_ds_dbg[0]++;
        own = xb_g.role ? &xb_g.m : &xb_g.s;
        sl = wc2_ds_sliced(end, &tag);
        if (wc2ds_drain_done(&x, sl, tag, own->tag, xb_g.queue))
            return;
    }
}

/* halt with this turn's gathered local / peer messages (kinds 5..7) */
static void wc2_ds_halt(u32 kind) __attribute__((noreturn, noinline));
static void wc2_ds_halt(u32 kind)
{
    u32 lid = *(volatile u8 *)WC2DS_A_LOCAL_ID & 1u;
    const volatile u8 *l = (const volatile u8 *)wc2_ds_msg[lid];
    const volatile u8 *p = (const volatile u8 *)wc2_ds_msg[lid ^ 1u];
    u32 det = wc2ds_detail(kind, l[WC2DS_OFF_SEQ], l[WC2DS_OFF_SYNC], p[WC2DS_OFF_SYNC], xb_g.role);

    wc2_ds_drain(l[WC2DS_OFF_SEQ]);
    xb_g.detail = det;
    xb_fatal(WC2_E_DESYNC);
}

static void wc2_ds_mm_halt(void) __attribute__((noreturn, noinline));
static void wc2_ds_mm_halt(void)
{
    wc2_ds_drain(wc2_ds.mm_ext);       /* low 8 bits = the mismatching sequence */
    xb_g.detail = wc2ds_mm_detail(&wc2_ds);   /* the first mismatch, latched before the drain */
    xb_fatal(WC2_E_DESYNC);
}

/* The monitor (observer table): every message the game writes, then every
 * whole peer message the deframer completed (wc2ds_rx_walk over wc2_n.rx).
 * Runs inside drv_write / exchange_one, whose entries save MACH/MACL (D25). */
static void wc2_ds_on_write(const u8 *msg)
{
    wc2ds_txend_note(wc2_ds_txend, msg, wc2_n.tx_wr);   /* drain mark: where this message ends */
    if (wc2ds_on_local(&wc2_ds, msg) && !wc2_ds_draining)
        wc2_ds_mm_halt();
}

static void wc2_ds_on_peer(const struct xb_pkt *peer)
{
    (void)peer;
    wc2ds_txlog_note(&wc2_ds_log, xb_g.step - 1u, wc2_n.tx_rd);   /* the packet just sent (tag = step - 1) */
    if (wc2ds_rx_walk(&wc2_ds, wc2_n.rx, WC2_NET_RXQ - 1u, &wc2_ds_rx, wc2_n.rx_wr) && !wc2_ds_draining)
        wc2_ds_mm_halt();
}

/* H-GATHER (required): get_all_player_msgs -> check_sync_values (pool
 * 0x06045BDC, loader 0x06045B88). The stock reaction to a mismatch is a
 * silent mutual drop and two "Victory" screens (task-7a-report.md F4): halt
 * first, on what check_sync_values would flag plus a sequence mismatch. */
u32 wc2_gather_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r, lid, k, det;
    const u8 *l, *p;
    WC2_MAC_SAVE;
    if (wc2_online()) {
        lid = *(volatile u8 *)WC2DS_A_LOCAL_ID & 1u;
        l = (const u8 *)wc2_ds_msg[lid];
        p = (const u8 *)wc2_ds_msg[lid ^ 1u];
        k = wc2ds_gather_check(l, p, *(volatile u8 *)wc2_ds_node[lid ^ 1u]);
        if (k) {                     /* never the original: its drop is the silent Victory */
            if (k == WC2DS_K_GSEQ)
                det = wc2ds_detail(k, 0, l[WC2DS_OFF_SEQ], p[WC2DS_OFF_SEQ], xb_g.role);
            else
                det = wc2ds_detail(k, l[WC2DS_OFF_SEQ], l[WC2DS_OFF_SYNC], p[WC2DS_OFF_SYNC], xb_g.role);
            wc2_ds_drain(l[WC2DS_OFF_SEQ]);  /* the peer must hold the pair too (F9) */
            xb_g.detail = det;
            xb_fatal(WC2_E_DESYNC);
        }
    }
    r = wc2_game_check_sync_values(a0, a1, a2, a3);
    WC2_MAC_RESTORE;
    return r;
}

/* H-HASH (R2.2 ruling, flag WC2DS_HHASH default 1): packet_dispatch ->
 * dpacket_check_sync (pool 0x06024270, loader 0x060241EC). The original
 * FIRST, then gbGameExtraSync = the corrected state hash, so the next stamped
 * +7 carries game state (the stock debug_fix_seed always yields 0 and never
 * runs; writing after it keeps the value even if a cheat re-enables it).
 * Online only: offline the stamp stays the game's own. */
u32 wc2_hash_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    r = wc2_game_dpacket_check_sync(a0, a1, a2, a3);
#if WC2DS_HHASH
    if (wc2_online() && *(volatile u32 *)WC2DS_A_UNITS_PTR)
        *(volatile u8 *)WC2DS_A_GAME_EXTRA_SYNC =
            (u8)wc2ds_fold7(wc2ds_state_hash(*(const volatile u8 *const volatile *)WC2DS_A_UNITS_PTR,
                                             WC2DS_UNIT_N, (const volatile u8 *)WC2DS_A_ENEMY_TBL,
                                             (const volatile u8 *)WC2DS_A_STONE,
                                             (const volatile u8 *)WC2DS_A_LUMBER,
                                             (const volatile u8 *)WC2DS_A_OIL, (const volatile u8 *)WC2DS_A_SELECTED));
#endif
    WC2_MAC_RESTORE;
    return r;
}

/* H-TGTMASK (Task 7c, docs/wc2/burnit-desync-rca.md): eval_target 0x060095D0
 * refuses a target when (pTarg->unitMasked >> pUnit->unitOwner) & 1, through
 * the shift helper 0x0604BD90 (pool 0x060096FC, sole loader 0x0600960C).
 * r4 = the target's unitMasked (+32), r5 = the unit's owner; after the call
 * the caller reads r0 (and #1) and its callee-saved r8-r10 only. The game
 * computes unitMasked for the LOCAL player only (unitdraw_calc_masked
 * 0x0603EC08), so online the answer differs per console: return 0 (never
 * masked) on both. Offline: the game's own shift. */
u32 wc2_tgtmask_hook(u32 masked, u32 owner)
{
    u32 r;
    WC2_MAC_SAVE;
    r = wc2_online() ? 0u : wc2_game_shar(masked, owner);
    WC2_MAC_RESTORE;
    return r;
}

/* H-PLACEMASK (Task 7c R2, docs/wc2/local-state-audit.md): mtx_query_place
 * 0x06011F30 computes bBitMask = 1 << gbActivePlayer through the shift-left
 * helper 0x0604BD00 (pool 0x060121A4, sole loader 0x06012092; r4 = 1,
 * r5 = gbActivePlayer) and, for a C_PLAYER owner, ignores the units under a
 * square whose gfpAllMaskMap byte has that bit. On the peon-arrival path
 * (outside packets) gbActivePlayer = gbLocalPlayer and the mask map is
 * per-console, so the placement result forked. Online: 0 (no fog bit;
 * fogged units always block) on both consoles. After the call the caller
 * reads r0 only; r1-r7 are rewritten before use [S]. Offline: the game's
 * own shift. */
u32 wc2_placemask_hook(u32 one, u32 player)
{
    u32 r;
    WC2_MAC_SAVE;
    r = wc2_online() ? 0u : wc2_game_shll(one, player);
    WC2_MAC_RESTORE;
    return r;
}

/* H-BUILD (RC I-1, task-7c-review.md I-1): the auto-build dialog's Hold button (1.BIN 0x0600C150-0x0600C182)
 * writes bldPaused (TUnit +126) through gpStatUnit on the pressing console only, with no packet, and
 * bldg_dispatch_build 0x0600B5F0 skips the bldCurr (+102) step when bldOrder == BUILD_UNIT, bldAutoEnable & 2
 * and bldPaused (reader 0x0600B632), so only that console paused the building and the games forked. Its only
 * progress caller is the unit-action table slot 37 (0x060D2264; table 0x060D21D0, sole reader 0x0603DC8A,
 * r4 = the unit; after the call the caller reads r0 and its callee-saved r9-r11 only [S]); the two pool
 * callers set UF_BUILD_CANCEL first and never reach the reader. Online: bldPaused = 0 before every progress
 * call, so Hold does nothing on either console (+126 has no other simulation reader: 11 `add #126` sites in
 * 1.BIN, 0 in 2.BIN, the rest UI through gpStatUnit or stores [S]). Offline: the game's own call. */
#define WC2_BLD_PAUSED   126u
u32 wc2_build_hook(u32 unit)
{
    u32 r;
    WC2_MAC_SAVE;
    if (wc2_online()) *(volatile u8 *)(unit + WC2_BLD_PAUSED) = 0;
    r = wc2_game_dispatch_build(unit);
    WC2_MAC_RESTORE;
    return r;
}

/* H-DESEL (RC U1, docs/wc2/unit-ui-write-audit.md §3; pure part wc2_guard.h wc2g_ui_desel, host-tested):
 * the pad right-click handler's deselect_unit (pools 0x0602BD1C, 0x0602C008) and deselect_all_units (pool
 * 0x0602C224) calls. Online the native call runs, gSelected comes back unchanged and the new local selection
 * goes out by PM_SELECT, so the shared table changes on both consoles on the same turn; offline the native
 * call only. After each call the handler uses only r8-r14 or its epilogue [S]. D23: upacket_select_units
 * queues through net_send 0x060449E0, the call the game's own select_units makes from this handler. */
_Static_assert(WC2DS_A_SELECTED == WC2G_A_SELECTED && WC2DS_SEL_LEN == 4u * WC2G_SEL_WORDS, "gSelected");
static wc2g_desel_fn const volatile wc2_game_deselect = (wc2g_desel_fn)WC2G_A_DESELECT;
static wc2g_desel_all_fn const volatile wc2_game_deselect_all = (wc2g_desel_all_fn)WC2G_A_DESELECT_ALL;
static wc2g_select_send_fn const volatile wc2_game_select_send = (wc2g_select_send_fn)WC2G_A_SELECT_SEND;
static u32 wc2_sel_save[WC2G_SEL_WORDS];
u32 wc2_desel_n, wc2_desel_sent;     /* instrument: online UI deselects, last count sent */

void wc2_ui_deselect_hook(u32 unit)
{
    u32 list[WC2G_NEW_WORDS], r;
    WC2_MAC_SAVE;
    r = wc2g_ui_desel(wc2_online(), 0u, unit, (volatile u32 *)WC2G_A_SELECTED,
                      (const volatile u32 *)WC2G_A_NEWUNITS, wc2_sel_save, list, wc2_game_deselect,
                      wc2_game_deselect_all, wc2_game_select_send);
    if (r != WC2G_DESEL_NATIVE) {
        wc2_desel_n++;
        wc2_desel_sent = r;
    }
    WC2_MAC_RESTORE;
}

void wc2_ui_deselect_all_hook(void)
{
    u32 list[WC2G_NEW_WORDS], r;
    WC2_MAC_SAVE;
    r = wc2g_ui_desel(wc2_online(), 1u, 0u, (volatile u32 *)WC2G_A_SELECTED,
                      (const volatile u32 *)WC2G_A_NEWUNITS, wc2_sel_save, list, wc2_game_deselect,
                      wc2_game_deselect_all, wc2_game_select_send);
    if (r != WC2G_DESEL_NATIVE) {
        wc2_desel_n++;
        wc2_desel_sent = r;
    }
    WC2_MAC_RESTORE;
}

/* Backstops, reachable only if gbDropOnSyncErr 0x060D2C38 is ever 0 (the
 * "allowsync" cheat string, 0x0601115A): need_sync's netsend_msg(0xFE)
 * (pool 0x06027794, loader 0x0602775A), the dispatcher's 0xFE case ->
 * dpacket_got_sync_start (pool 0x06024828, loader 0x060246A8), and
 * dpacket_check_sync -> start_syncing (pool 0x06027784, loader 0x06027704;
 * its dialog / fatal chain is then unreachable online). */
u32 wc2_fe_send_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    if (wc2_online())
        wc2_ds_halt(WC2DS_K_FE_SEND);
    r = wc2_game_netsend_msg(a0, a1, a2, a3);
    WC2_MAC_RESTORE;
    return r;
}

u32 wc2_fe_recv_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    if (wc2_online())
        wc2_ds_halt(WC2DS_K_FE_RECV);
    r = wc2_game_sync_start_recv(a0, a1, a2, a3);
    WC2_MAC_RESTORE;
    return r;
}

u32 wc2_sync_start_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    if (wc2_online())
        wc2_ds_halt(WC2DS_K_SYNC_START);
    r = wc2_game_start_syncing(a0, a1, a2, a3);
    WC2_MAC_RESTORE;
    return r;
}
/* ====================================================== end of Task 7b == */

const struct xb_player_map wc2_players[] = {
    { XB_DIAL, 1, 0, 0 },          /* Saturn 1 (dialing, host) -> game slot 0 */
    { XB_WAIT, 1, 1, 0 },          /* Saturn 2 (waiting) -> game slot 1 */
};

const struct xb_port XB_PORT = {
    .magic = XB_PORT_MAGIC,
    .title = "WARCRAFT II",
    .build_id = WC2_BUILD_ID,
    .match_id = { '4', '3' },      /* the classic build's; Aether's match id is computed from the disc */
    .exchange_rate = 2,            /* = WC2_NET_PUMP_VBLS (wc2_net.c): the library's rate must match the
                                      real call spacing (review I1; Keriotosse ker_val6) */
    .vbl_mode = XB_VBL_VECTOR,     /* glue owns SCU V-Blank-IN at VBR+0x100 and chains;
                                      installed at session start (intro hook, Task 4b) and
                                      re-checked every frame hook */
    .vbl_slot = XB_NULL,
    .orig_vbl = XB_NULL,
    .orig_fsinit = XB_NULL,
    .orig_synch = wc2_unhooked_synch,  /* [REQ]; no H4: halts D6015711 DETAIL 1 if called */
    .orig_load = wc2_unhooked_load,    /* [REQ]; no H9: halts D6015711 DETAIL 2 if called */
    .load_name_arg = 1,
    .quit_mode = XB_QUIT_HANGUP,
    .uart_vector = XB_W16_UART_VECTOR,
    .per_table_pp = XB_NULL,
    .per_table = wc2_dummy_rec,    /* [REQ]; never sampled: the game's own lockstep
                                      carries input, the glue runs no pad frame */
    .rec_stride = 24,
    .rec_port1 = XB_NO_RECORD,
    .rec_port2 = XB_NO_RECORD,
    .button_mask = 0xFFF8,
    .analog_hi = 0, .analog_lo = 0,
    .pad_ids = { 0x02, 0, 0, 0 },
    .players = wc2_players,
    .n_players = 2,
    .barrier_pace = 2,             /* = exchange_rate: core bring-up / sync / clean barrier exchanges start
                                      2 VBL after the previous returned (docs/wc2/bringup-overrun-rca.md
                                      sec. 5; needs -DXB_BARRIER_PACE in the yaml cflags) */
    .pad_out = XB_NULL,
    .pad_write = XB_NULL,
    .check_word = wc2_check_word,  /* [REQ] Task 7b: wc2ds_check_word (f(adopted DIAL seed) for the SEED
                                      barrier; + the agreed +7 ledger in MATCH; task-7a-report.md §4) */
    .frame_rng_step = XB_NULL,
    .frame_advance = XB_NULL,
    .bringup_sync = wc2_bringup_sync,
    .rng_guard = 1,                /* check_word before/after every exchange: the port's pacing point
                                      (wc2_check_word, D26) and the FD22 guard (the seed never moves) */
    .stall_vbls = XB_DH_STALL_VBLS,
    .scu_mask_shadow = XB_NULL,
    .quit_restore = wc2_quit_restore,  /* Task 4b: restore the 0x27 switch entry */
    .load_unmask_level = 0,
    .sys_exit = XB_NULL,
    .cd_reset = xb_cd_reset_generic,
    .vram_font = 0x25E00000UL,
    .vram_map = 0x25E02000UL,
    .point = &wc2_s.point,
    .probe = { &wc2_g5.fatal_head, (const volatile u32 *)&wc2_ds.mm_ext,
               (const volatile u32 *)&wc2_ds.valid_pairs, (const volatile u32 *)&wc2_ds.blind },
                                   /* [0] Task 5b: the fatal message head (D6015714); [1..3] Task 7b:
                                      first mismatch's extended seq, equal valid pairs, blind pairs */
    .guard = (u8 *)(XB_LIB_BASE - WC2_GUARD_LEN),
    .guard_len = WC2_GUARD_LEN,
    .page_vbls = XB_DH_PAGE_VBLS,
};
