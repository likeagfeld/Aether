/*
 * wc2_rematch.h -- WarCraft II: Rematch / Quit after an online match (Task 6), pure.
 *
 * Compiled for the SH-2 by port.c (Task 6b) and natively by
 * host_test/rematch_test.c. No hardware access, no glue calls; freestanding
 * rules of glue/DESIGN.md (no '/', '%', variable shifts, signed right shifts,
 * struct copies) and no multiply, so the game-called hooks that use it need
 * no MACH/MACL save for its sake (D25; they save it anyway, wc2_abi.h).
 *
 * Design (spec D-3; plan Task 6, R1.5; skill D20, D23, D26):
 *  - Each console latches ONE choice (Rematch or Quit; the first press wins)
 *    and sends it in every choice packet of the phase.
 *  - The verdict is a function of the exchanged (DIAL, WAIT) pair sequence
 *    only. XBExchangeGameData returns the same pair at the same index on both
 *    consoles, so both decide on the same exchanged step. The local choice is
 *    never read by the decision: a console sees its own choice only after the
 *    queue delay, exactly when the peer sees it.
 *      any Quit in the pair       -> QUIT  (both consoles quit to the network)
 *      both Rematch in the pair   -> REMATCH (both go back to setup)
 *      WC2RM_TIMEOUT_STEPS pairs counted without either -> QUIT (timeout)
 *  - The timeout counts exchanged choice pairs, never VBLs, frames or local
 *    time. Barrier tails are skipped and not counted (both consoles see the
 *    same tails, so counting them would also be symmetric; not counting them
 *    keeps "30 s" equal to 30 s of choice exchanges).
 *  - Before a rematch the driver's receive side is flushed (wc2_net_flush:
 *    whole messages and any message being assembled) and a purge is armed
 *    that drops msgPLAYER_LEFT (0x10) until the first other message of the
 *    new session arrives. netgame_end_game sends 0x10 at the end of EVERY MP
 *    match (saturn-map §3 [S][M]); the winner's copy reaches a peer that has
 *    already left the game, and a stale one read by the next session's first
 *    gather drives player_abort (psx-net-spec §6.1). The send itself is NOT
 *    suppressed: the loser's 0x10 is what frees its node on the winner
 *    (psx-net-spec §5.2, §6.1).
 *
 * Packets (glue 12-B lockstep packet, lockstep.h):
 *   kind  = WC2RM_K_CHOICE (port range 0x60..0x6F, barrier-class in the core)
 *   info  = xb_g.bar_ord (the ordinal of the barrier that opened the phase)
 *   pad_a = 'R' << 8 | choice, pad_b = 0   (data32 = 0x52cc0000)
 *   check = port check_word()
 * After the verdict, port.c runs a glue barrier of kind WC2RM_K_VERDICT with
 * data32 = wc2rm_verdict_hash() and check32 = wc2rm_verdict_check(),
 * CMP_HASH | CMP_CHECK: a console that decided differently, or on another
 * step, halts FD1A instead of leaving alone.
 *
 * Exchange spacing (D26): one choice exchange per WC2_NET_PUMP_VBLS (2) VBLs,
 * the same spacing as the stream pump and XB_PORT.exchange_rate, so
 * WC2RM_STEPS_PER_SEC = 30 at 60 Hz (design constant, NTSC). The stall
 * watchdog (stall_vbls 900) sees one step every 2 VBLs.
 *
 * Native drawing: the screen is a game dialog (run_dialog 0x00210D68),
 * built by wc2rm_dialog_build() from dialog 21's layout ("End Scenario":
 * title, two buttons, "Z Help"), with glue-owned strings (any string word
 * > WC2RM_STR_ID_MAX is drawn as a pointer) and one status line that the
 * per-frame callback rewrites (the dialog loop redraws every control every
 * iteration: 0x002109EC -> 0x0020DC88). Evidence and the integration note:
 * .superpowers/sdd/2026-10-29-warcraft2-network/task-6a-report.md.
 *
 * Addresses: static, this session (Ghidra WC2Export + byte reads of the
 * original 1.BIN / 2.BIN), re-derived by tests/test_wc2_rematch.py.
 *
 * Task 6b emulator pre-check (docs/wc2/rematch-ui.md), two required fixes
 * carried in here as pure logic over caller-supplied pointers (D24: this
 * header casts no integer constant to a function pointer; the port's own
 * `const volatile` pointer object, same pattern as port.c's wc2_game_*,
 * supplies the one call into game code):
 *  - finding A: WC2RM_A_DLG_LAYOUT / wc2rm_layout_once -- the game's dialog
 *    layout pass must run once over the record, after wc2rm_dialog_build and
 *    before the first run_dialog, or every label hangs off the left edge.
 *  - finding B: WC2RM_A_HIST_IDX / WC2RM_A_HIST_CUR / struct wc2rm_hist --
 *    run_dialog pops its cursor-history on a B/cancel return (0 or 0x16) but
 *    never pushes for this record's ids (>= 0x17), so repeated B presses
 *    walk the index negative and the cursor reads garbage. The pre-open
 *    index and the cursor last seen by the per-frame callback must be
 *    restored after such a return, or Quit starts a Rematch.
 * WC2RM_A_DLG_LAYOUT / WC2RM_A_HIST_IDX / WC2RM_A_HIST_CUR are [M], relayed
 * from rematch-ui.md's emulator session (RAM reads, boot-init trace), NOT
 * independently re-derived by tests/test_wc2_rematch.py's byte scan of the
 * original images -- unlike every address above them in this file.
 */
#ifndef WC2_REMATCH_H
#define WC2_REMATCH_H

#include "xb_types.h"
#include "wc2_net.h"

/* ---- hook sites (all pool words; sole loaders re-derived by the test) ---- */
#define WC2RM_A_VIEW_GAMES_POOL   0x0603A64CUL  /* title_menus MP branch -> do_view_games
                                                   0x060086AC (rts); loader 0x0603A570 */
#define WC2RM_A_END_GAME_POOL     0x06004AECUL  /* main loop -> netgame_end_game 0x06008F80;
                                                   loader 0x06004A62 */
#define WC2RM_A_STATS_POOL        0x06004C84UL  /* main_victory -> stats 0x002052A4;
                                                   loader 0x06004BB0 */
#define WC2RM_A_STATS_FRAME_POOL  0x002056A8UL  /* stats loop per-frame call -> 0x00211590;
                                                   loaders 0x002055F6, 0x00205620 */

/* ---- the game's dialog engine (2.BIN) ---- */
#define WC2RM_A_RUN_DIALOG        0x00210D68UL  /* s32 run_dialog(id, mode, void (*per_frame)(void)) */
#define WC2RM_A_DLG_DIR           0x00216DB8UL  /* u32 records[29], indexed by id */
#define WC2RM_A_DLG_RESULT        0x00216E64UL  /* s32: != 0 ends the dialog loop; returned */
#define WC2RM_DLG_SLOT            7u            /* orphan "Link Play" record (findings-06: 0 refs) */
#define WC2RM_A_DLG_SLOT_WORD     0x00216DD4UL  /* WC2RM_A_DLG_DIR + 4 * WC2RM_DLG_SLOT */
#define WC2RM_STR_ID_MAX          999u          /* draw: word <= 999 is a string id, else a pointer */
#define WC2RM_STR_ZHELP           0x1EEu        /* "Z Help" */
#define WC2RM_ID_DONE             0x2Cu         /* forced exit by the callback (dialog 20 button id) */
#define WC2RM_ID_REMATCH    0x2Du               /* button 1 (dialog 21's first button id) */
#define WC2RM_ID_QUIT             0x2Eu         /* button 2 (dialog 21's second button id) */

#define WC2RM_DLG_CTRL_WORDS      12u           /* one control = 0x30 bytes */
#define WC2RM_DLG_WORDS           72u           /* 5 controls + END */

/* ---- finding A: the game's dialog layout pass (2.BIN) ---- */
#define WC2RM_A_DLG_LAYOUT        0x0020C1ACUL  /* void (*)(u32 *rec, u32 flags); boot init
                                                   0x0020C980 runs this once over every directory
                                                   record (flag *0x002B0710); also called at runtime
                                                   by 0x0020D738. The glue's record is installed
                                                   after boot, so it never receives the pass: the
                                                   port must call WC2RM_A_DLG_LAYOUT(rec, 4) once,
                                                   after wc2rm_dialog_build and before the first
                                                   run_dialog (rematch-ui.md finding A). Idempotence
                                                   is unmeasured -- call it once per build. */

/* ---- finding B: run_dialog's cursor-history (2.BIN, static) ---- */
#define WC2RM_A_HIST_IDX          0x00216E38UL  /* s32: run_dialog's cursor-history index. Its tail
                                                   does `--*WC2RM_A_HIST_IDX` and
                                                   `*WC2RM_A_HIST_CUR = 0x002B76E8[idx]` for a
                                                   result of 0 or 0x16 (B/cancel), on any id; it
                                                   never pushes for an id >= 0x17 (every id this
                                                   record produces), so repeated B presses drive the
                                                   index negative (rematch-ui.md finding B). */
#define WC2RM_A_HIST_CUR          0x00216E48UL  /* u32: cursor last seen by run_dialog's per_frame
                                                   callback; also where the tail above writes the
                                                   (wrong, once the index is negative) popped value */

/* ---- protocol ---- */
#define WC2RM_K_CHOICE      0x66u  /* 0x62-0x65 proposed for Task 4 setup (task-4a report) */
#define WC2RM_K_VERDICT     0x67u
#define WC2RM_PKT_MAGIC     0x52000000UL        /* 'R' in pad_a's high byte */

#define WC2RM_C_NONE        0u
#define WC2RM_C_REMATCH     1u
#define WC2RM_C_QUIT        2u

#define WC2RM_V_PENDING     0u
#define WC2RM_V_REMATCH     1u
#define WC2RM_V_QUIT        2u

#define WC2RM_R_NONE         0u
#define WC2RM_R_BOTH_REMATCH 1u
#define WC2RM_R_QUIT_DIAL    2u
#define WC2RM_R_QUIT_WAIT    3u
#define WC2RM_R_QUIT_BOTH    4u
#define WC2RM_R_TIMEOUT      5u

/* errors: the DETAIL of the proposed port halter code (task-6a report) */
#define WC2RM_E_FLOW        1u    /* pair kinds / ordinals disagree */
#define WC2RM_E_FORMAT      2u    /* a choice packet with bad magic / choice / reserved bits */

#define WC2RM_PC_CHOICE     0u
#define WC2RM_PC_SKIP       1u
#define WC2RM_PC_FLOW       2u

#define WC2RM_ROLE_WAIT     0u    /* as xb_g.role */
#define WC2RM_ROLE_DIAL     1u

#define WC2RM_STEPS_PER_SEC 30u   /* 60 Hz / WC2_NET_PUMP_VBLS 2 (design) */
#define WC2RM_TIMEOUT_STEPS 900u  /* 30 s (design; mockup "Time left") */

/* ---- net message (psx-net-spec §3.1, §2.1) ---- */
#define WC2RM_MSG_TYPE_OFF  6u    /* bMsgType */
#define WC2RM_MSG_PLAYER_LEFT 0x10u

struct wc2rm {
    u32 role;
    u32 local;          /* latched local choice: what this console sends */
    u32 counted;        /* choice pairs counted (the timeout clock) */
    u32 skipped;        /* barrier tails skipped */
    u32 frames;         /* displayed frames: diagnostics only, never decides */
    u32 peer;           /* the other console's choice in the last counted pair */
    u32 verdict, reason, verdict_step;
};

static inline void wc2rm_init(struct wc2rm *st, u32 role)
{
    xb_zero(st, sizeof *st);
    st->role = role ? WC2RM_ROLE_DIAL : WC2RM_ROLE_WAIT;
}

/* A press from the dialog (Rematch / Quit). Returns 1 if it latched. */
static inline u32 wc2rm_on_local(struct wc2rm *st, u32 choice)
{
    if (st->local != WC2RM_C_NONE || st->verdict != WC2RM_V_PENDING)
        return 0;
    if (choice != WC2RM_C_REMATCH && choice != WC2RM_C_QUIT)
        return 0;
    st->local = choice;
    return 1;
}

static inline void wc2rm_on_frame(struct wc2rm *st)
{
    st->frames++;
}

/* Task 6b fix C1 (task-6b-early-review.md): the port's only gate for a
 * choice exchange. Due iff no verdict yet AND `pace` VBLs have passed since
 * the previous one returned. Once both consoles decided (on the same
 * exchanged pair) neither sends another choice packet, whatever its local
 * dialog-loop timing, so both reach the verdict barrier on the same index. */
static inline u32 wc2rm_step_due(const struct wc2rm *st, u32 now_vbl, u32 last_vbl, u32 pace)
{
    if (st->verdict != WC2RM_V_PENDING)
        return 0u;
    return ((now_vbl - last_vbl) & 0xFFFFFFFFUL) >= pace ? 1u : 0u;
}

/* data32 for this console's next choice packet (pad_a << 16 | pad_b) */
static inline u32 wc2rm_out_data(const struct wc2rm *st)
{
    return WC2RM_PKT_MAGIC | (st->local << 16);
}

static inline u32 wc2rm_classify(u32 mk, u32 sk, u32 mi, u32 si, u32 ord, u32 mk_is_barrier)
{
    ord &= 0xFFu;
    if (mk == WC2RM_K_CHOICE && sk == WC2RM_K_CHOICE)
        return (mi == ord && si == ord) ? WC2RM_PC_CHOICE : WC2RM_PC_FLOW;
    if (mk_is_barrier && mk == sk && mi == si && mi == ord)
        return WC2RM_PC_SKIP;
    return WC2RM_PC_FLOW;
}

static inline u32 wc2rm_decode(u32 d, u32 *choice)
{
    u32 c;
    d &= 0xFFFFFFFFUL;
    c = (d >> 16) & 0xFFu;
    if ((d & 0xFF00FFFFUL) != WC2RM_PKT_MAGIC || c > WC2RM_C_QUIT)
        return WC2RM_E_FORMAT;
    *choice = c;
    return 0;
}

/* m = DIAL's choice, s = WAIT's, counted = pairs counted so far (this one
 * included). Returns verdict | reason << 8. Choices beat the timeout. */
static inline u32 wc2rm_decide(u32 m, u32 s, u32 counted)
{
    if (m == WC2RM_C_QUIT && s == WC2RM_C_QUIT)
        return WC2RM_V_QUIT | (WC2RM_R_QUIT_BOTH << 8);
    if (m == WC2RM_C_QUIT)
        return WC2RM_V_QUIT | (WC2RM_R_QUIT_DIAL << 8);
    if (s == WC2RM_C_QUIT)
        return WC2RM_V_QUIT | (WC2RM_R_QUIT_WAIT << 8);
    if (m == WC2RM_C_REMATCH && s == WC2RM_C_REMATCH)
        return WC2RM_V_REMATCH | (WC2RM_R_BOTH_REMATCH << 8);
    if (counted >= WC2RM_TIMEOUT_STEPS)
        return WC2RM_V_QUIT | (WC2RM_R_TIMEOUT << 8);
    return WC2RM_V_PENDING;
}

/* One returned pair (never a prefill copy: the port skips those, as the
 * stream shim does). m_data / s_data = (pad_a << 16 | pad_b) of xb_g.m /
 * xb_g.s. Returns 0 or WC2RM_E_*; the port halts on an error. */
static inline u32 wc2rm_on_pair(struct wc2rm *st, u32 mk, u32 sk, u32 mi, u32 si,
                                u32 ord, u32 mk_is_barrier, u32 m_data, u32 s_data)
{
    u32 c = wc2rm_classify(mk, sk, mi, si, ord, mk_is_barrier), mc = 0, sc = 0, v;

    if (c == WC2RM_PC_FLOW)
        return WC2RM_E_FLOW;
    if (c == WC2RM_PC_SKIP) {
        st->skipped++;
        return 0;
    }
    if (wc2rm_decode(m_data, &mc) || wc2rm_decode(s_data, &sc))
        return WC2RM_E_FORMAT;
    if (st->verdict != WC2RM_V_PENDING)
        return 0;
    st->counted++;
    st->peer = st->role == WC2RM_ROLE_DIAL ? sc : mc;
    v = wc2rm_decide(mc, sc, st->counted);
    if ((v & 0xFFu) != WC2RM_V_PENDING) {
        st->verdict = v & 0xFFu;
        st->reason = (v >> 8) & 0xFFu;
        st->verdict_step = st->counted;
    }
    return 0;
}

/* data32 / check32 of the verdict barrier: equal on both consoles iff they
 * decided the same thing on the same counted step. */
static inline u32 wc2rm_verdict_hash(const struct wc2rm *st)
{
    return 0x524D0000UL | (st->verdict << 8) | st->reason;
}

static inline u32 wc2rm_verdict_check(const struct wc2rm *st)
{
    return st->verdict_step & 0xFFFFFFFFUL;
}

/* ---- display ---- */

/* whole seconds left, rounded up (shows 1 until the last step) */
static inline u32 wc2rm_secs_left(const struct wc2rm *st)
{
    u32 left, secs = 0;

    if (st->counted >= WC2RM_TIMEOUT_STEPS)
        return 0;
    left = WC2RM_TIMEOUT_STEPS - st->counted;
    while (left > WC2RM_STEPS_PER_SEC) {
        left -= WC2RM_STEPS_PER_SEC;
        secs++;
    }
    return secs + 1u;
}

/* "Opponent chose: REMATCH  Time left: 25", fixed width (no stale glyphs
 * when the line is redrawn), NUL-terminated. buf >= WC2RM_STATUS_LEN + 1. */
#define WC2RM_STATUS_LEN 38u

static inline u32 wc2rm_put(u8 *b, u32 at, const char *s)
{
    volatile u8 *o = b;
    while (*s)
        o[at++] = (u8)*s++;
    return at;
}

static inline u32 wc2rm_status_text(const struct wc2rm *st, u8 *buf)
{
    volatile u8 *o = buf;
    u32 at, secs = wc2rm_secs_left(st), tens = 0;

    at = wc2rm_put(buf, 0, "Opponent chose: ");
    if (st->peer == WC2RM_C_REMATCH)
        at = wc2rm_put(buf, at, "REMATCH");
    else if (st->peer == WC2RM_C_QUIT)
        at = wc2rm_put(buf, at, "QUIT   ");
    else
        at = wc2rm_put(buf, at, "-      ");
    at = wc2rm_put(buf, at, "  Time left: ");
    while (secs >= 10u && tens < 9u) {
        secs -= 10u;
        tens++;
    }
    o[at++] = (u8)(tens ? '0' + tens : ' ');
    o[at++] = (u8)('0' + secs);
    o[at] = 0;
    return at;
}

/* ---- receive flush + stale PLAYER_LEFT purge (before a rematch) ---- */
struct wc2rm_purge {
    u32 armed;
    u32 dropped;
};

static inline void wc2rm_purge_init(struct wc2rm_purge *p)
{
    p->armed = 0;
    p->dropped = 0;
}

/* Call on both consoles after the stream leave has completed (both HOLD:
 * every byte the peer sent is in), before the rematch's net_init. */
static inline void wc2rm_rematch_flush(struct wc2_net *n, struct wc2rm_purge *p)
{
    wc2_net_flush(n);
    p->armed = 1;
}

/* pfnRead's message source while a purge may be armed: one whole message or
 * nothing. Drops 0x10 while armed; the first other message disarms. */
static inline u32 wc2rm_read(struct wc2_net *n, struct wc2rm_purge *p, u8 *out)
{
    const volatile u8 *m = out;

    for (;;) {
        if (!wc2_net_read(n, out))
            return 0;
        if (p->armed) {
            if (m[WC2RM_MSG_TYPE_OFF] == WC2RM_MSG_PLAYER_LEFT) {
                p->dropped++;
                continue;
            }
            p->armed = 0;
        }
        return 1;
    }
}

/* The same purge, in place (Task 6b: the observer table's `read` member,
 * which runs in drv_read BEFORE the shim's own wc2_net_read and has no
 * output buffer): while armed, every whole message at the RX head whose
 * type is 0x10 is consumed; the first other message stays at the head for
 * the reader and disarms. An empty ring changes nothing. Returns the
 * messages dropped by this call. Only whole messages are in the ring (the
 * deframer appends a message when its last byte arrives), so the head's
 * length byte and type byte are always valid. */
static inline u32 wc2rm_purge_head(struct wc2_net *n, struct wc2rm_purge *p)
{
    const volatile u8 *rx = n->rx;
    u32 k = 0, len;

    while (p->armed && n->rx_rd != n->rx_wr) {
        if (rx[(n->rx_rd + WC2RM_MSG_TYPE_OFF) & (WC2_NET_RXQ - 1u)] != WC2RM_MSG_PLAYER_LEFT) {
            p->armed = 0u;
            break;
        }
        len = rx[n->rx_rd & (WC2_NET_RXQ - 1u)];
        n->rx_rd += len;
        p->dropped++;
        k++;
    }
    return k;
}

/* ---- the native dialog record ----
 * wc2rm_ctrl takes the CONTROL'S OWN pointer, not rec + a runtime index: the
 * caller (wc2rm_dialog_build, below) computes `rec + N * WC2RM_DLG_CTRL_WORDS`
 * itself with a literal N, so the multiply is between two compile-time
 * integer constants -- an ordinary constant expression the front end folds
 * unconditionally, not a runtime k * 12 an optimizer has to notice and fold
 * via inlining/constant-propagation. (Measured this session: writing the
 * runtime form as rec + k * WC2RM_DLG_CTRL_WORDS, even rewritten with shifts
 * as rec + (k<<3) + (k<<2), still emits a real mul.l under the shipping -Os
 * flags when the call sites don't force k constant -- GCC's -Os size
 * heuristic re-canonicalises the shift/add sum back into one mul.l. Moving
 * the multiply to the call site removes the runtime variable entirely, so
 * there is nothing left for any optimizer to turn into mul/mac.) D25: this
 * header must emit no mul/mac so the game-called hooks that build the
 * record need no MACH/MACL save. */
static inline void wc2rm_ctrl(u32 *c_, u32 flags, u32 row, u32 r0, u32 r1, u32 str, u32 id)
{
    volatile u32 *c = c_;
    u32 i;
    for (i = 0; i < WC2RM_DLG_CTRL_WORDS; i++)
        c[i] = 0;
    c[0] = flags; c[1] = row; c[2] = r0; c[3] = r1; c[4] = str; c[5] = id;
}

/* Dialog 21's layout (2.BIN 0x00216308) with glue strings (each > 999):
 * title row 3; buttons rows 0x0D / 0x11, cells x 4..0x21 (ids kept); a
 * status text on row 0x15 across x 1..0x27 (static text format of 2.BIN
 * 0x00215A98); "Z Help" on row 0x19; END. rec >= WC2RM_DLG_WORDS words. */
static inline void wc2rm_dialog_build(u32 *rec, u32 title, u32 rematch, u32 quit, u32 status)
{
    wc2rm_ctrl(rec + 0u * WC2RM_DLG_CTRL_WORDS, 0x1004u, 0x03u, 0, 0, title, 0);
    wc2rm_ctrl(rec + 1u * WC2RM_DLG_CTRL_WORDS, 0x1003u, 0x0Du, 0x0004000CUL, 0x0021000EUL, rematch, WC2RM_ID_REMATCH);
    wc2rm_ctrl(rec + 2u * WC2RM_DLG_CTRL_WORDS, 0x1003u, 0x11u, 0x00040010UL, 0x00210012UL, quit, WC2RM_ID_QUIT);
    wc2rm_ctrl(rec + 3u * WC2RM_DLG_CTRL_WORDS, 0x1000u, 0x15u, 0x00010000UL, 0x00270000UL, status, 0);
    wc2rm_ctrl(rec + 4u * WC2RM_DLG_CTRL_WORDS, 0x1000u, 0x19u, 0, 0, WC2RM_STR_ZHELP, 0);
    wc2rm_ctrl(rec + 5u * WC2RM_DLG_CTRL_WORDS, 0xFFFFFFFFUL, 0, 0, 0, 0, 0);
}

/* Task 6b fix I1: the prompt shows no "Z Help" (a 2-button prompt needs
 * none, and a Z press was never measured there): control 4 becomes the END
 * marker, so the record is title, 2 buttons, status, END. Call after
 * wc2rm_dialog_build, before the first open (the layout pass). */
static inline void wc2rm_dialog_no_help(u32 *rec)
{
    wc2rm_ctrl(rec + 4u * WC2RM_DLG_CTRL_WORDS, 0xFFFFFFFFUL, 0, 0, 0, 0, 0);
}

/* ---- pointer objects the port supplies over the two addresses above ----
 * (D24: this header never casts an integer constant to a function pointer;
 * the port declares its own `const volatile` object, same pattern as
 * port.c's wc2_game_*, and passes it in). */
typedef void (*wc2rm_dlg_layout_fn)(u32 *rec, u32 flags);
typedef s32 (*wc2rm_run_dialog_fn)(s32 id, s32 mode, void (*per_frame)(void));

/* ---- finding A: run the layout pass exactly once ---- */

/* Call once, after wc2rm_dialog_build and before the first run_dialog.
 * *done is a port-owned flag that must start 0 (zero-initialised with the
 * record); every later call is a no-op. Returns 1 the one time it calls
 * layout, 0 otherwise, so a caller can count the calls (host-testable: the
 * test passes a stub in place of the game routine). */
static inline u32 wc2rm_layout_once(u32 *rec, u32 *done, wc2rm_dlg_layout_fn layout)
{
    if (*done)
        return 0;
    layout(rec, 4u);
    *done = 1u;
    return 1u;
}

/* ---- finding B: restore run_dialog's cursor history across a B/cancel ---- */

#define WC2RM_HIST_CUR_NONE 0xFFFFFFFFUL  /* the per_frame callback never ran this open */

struct wc2rm_hist {
    s32 idx;   /* *WC2RM_A_HIST_IDX captured before this open */
    u32 cur;   /* *WC2RM_A_HIST_CUR as last seen by the callback during this open */
};

/* Call once per open, with the live *WC2RM_A_HIST_IDX, before run_dialog. */
static inline void wc2rm_hist_save(struct wc2rm_hist *h, s32 idx)
{
    h->idx = idx;
    h->cur = WC2RM_HIST_CUR_NONE;
}

/* Call from the per_frame callback, every frame, with the live
 * *WC2RM_A_HIST_CUR (overwrites the previous frame's value: what survives is
 * the last one the callback saw before run_dialog's tail runs). */
static inline void wc2rm_hist_note(struct wc2rm_hist *h, u32 cur)
{
    h->cur = cur;
}

/* Call after run_dialog returns `result`, with the port's live cells.
 * On a B/cancel return (0 or 0x16) the native tail has ALREADY popped
 * *idx_cell and overwritten *cur_cell (rematch-ui.md finding B), so this
 * restores *idx_cell unconditionally (the pop always fires for 0/0x16) and
 * *cur_cell only if the callback actually saw a cursor this open
 * (WC2RM_HIST_CUR_NONE: no per_frame callback ran, e.g. status_mode 3 in
 * the fixture -- nothing correct to write there). Restoring the cursor to
 * the value captured BEFORE the open, instead of the one the callback saw
 * DURING it, is wrong: measured 4 there, left over from before the
 * dialog's setup and not a button. Returns 1 iff it wrote. Every other
 * result (every button id this record produces, >= 0x17): the tail never
 * pushed, so nothing here is touched. */
static inline u32 wc2rm_hist_restore(const struct wc2rm_hist *h, u32 result,
                                      volatile s32 *idx_cell, volatile u32 *cur_cell)
{
    if (result != 0u && result != 0x16u)
        return 0;
    *idx_cell = h->idx;
    if (h->cur != WC2RM_HIST_CUR_NONE)
        *cur_cell = h->cur;
    return 1;
}

/* ---- the per-open driver: both fixes wired into the documented call
 * sequence (rematch-ui.md "Each open") ---- */

struct wc2rm_dlg {
    u32 layout_done;         /* wc2rm_layout_once's flag; zero-init with the record */
    struct wc2rm_hist hist;  /* this open's saved index / callback-seen cursor */
};

static inline void wc2rm_dlg_init(struct wc2rm_dlg *d)
{
    d->layout_done = 0u;
    d->hist.idx = 0;
    d->hist.cur = WC2RM_HIST_CUR_NONE;
}

/* One open: the layout pass (first call only), the WC2RM_A_DLG_SLOT_WORD
 * swap, and the cursor-history save/restore, in the order the port must
 * run them (finding A requires the layout pass before this function's
 * first run_dialog call; finding B requires the save before and the
 * restore after every run_dialog call). slot_cell / idx_cell / cur_cell are
 * the port's volatile pointers over WC2RM_A_DLG_SLOT_WORD /
 * WC2RM_A_HIST_IDX / WC2RM_A_HIST_CUR; run / layout are its pointer objects
 * over WC2RM_A_RUN_DIALOG / WC2RM_A_DLG_LAYOUT. cb is the per_frame
 * callback the port passes to run_dialog; it must call
 * wc2rm_hist_note(&d->hist, *cur_cell) itself, once per callback frame --
 * this function does not run during the dialog loop, only around it. */
static inline s32 wc2rm_dlg_open(struct wc2rm_dlg *d, u32 *rec, u32 mode,
                                  void (*cb)(void), wc2rm_run_dialog_fn run,
                                  wc2rm_dlg_layout_fn layout, volatile u32 *slot_cell,
                                  volatile s32 *idx_cell, volatile u32 *cur_cell)
{
    u32 saved;
    s32 r;

    wc2rm_layout_once(rec, &d->layout_done, layout);
    saved = *slot_cell;
    *slot_cell = (u32)rec;
    wc2rm_hist_save(&d->hist, *idx_cell);
    r = run(7, (s32)mode, cb);
    *slot_cell = saved;
    wc2rm_hist_restore(&d->hist, (u32)r, idx_cell, cur_cell);
    return r;
}

/* run_dialog's return value -> a choice to latch (B / cancel / DONE: none) */
static inline u32 wc2rm_choice_of_result(u32 result)
{
    if (result == WC2RM_ID_REMATCH)
        return WC2RM_C_REMATCH;
    if (result == WC2RM_ID_QUIT)
        return WC2RM_C_QUIT;
    return WC2RM_C_NONE;
}

#endif
