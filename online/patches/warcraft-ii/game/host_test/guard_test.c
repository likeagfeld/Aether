/*
 * guard_test.c -- host checks of wc2_guard.h (Task 5, pure part): "never hang".
 *
 *  1. fatal   every app_fatal call site maps to its own DETAIL (site index),
 *             exactly from the saved PR; anything else is UNKNOWN.
 *  2. timeout the game's net-timeout ladder (MODELED from the 1.BIN
 *             disassembly of get_all_player_msgs 0x060459F8 /
 *             timeout_keep_polling 0x0604567C / clock 0x06045E28) against the
 *             glue's policy: the glue halts first, never the native drop,
 *             never app_fatal, and never sooner than the dead-link watchdog.
 *  3. isr     the V-Blank-IN EXECDMP shim: native offline, flag-only online.
 *  4. exit    the exchanged exit protocol over a MODELED q-deep pair queue:
 *             both consoles decide on the same pair, and the in-flight tails
 *             pass the glue's real barrier rule (glue/session_logic.h
 *             xb_barrier_pair) at the END barrier that follows.
 *  5. align   the post-load alignment point: the first turn starts aligned
 *             for any map-load gap up to 60 s; one-shot; re-armed per match.
 *
 * Every measured constant (call-site table, PRs, ladder rules, kinds) is
 * hard-coded HERE, independent of wc2_guard.h, so a wrong header constant
 * goes RED. tests/test_wc2_guard.py re-derives them from the original bytes.
 *
 * Output: PASS/FAIL <name> lines, STAT lines, RESULT PASS/FAIL.
 * usage: guard_test all
 */
#include <stdio.h>
#include <string.h>
#include "wc2_guard.h"
#include "session_logic.h"

static int fails;
static unsigned long npass;
#define CHECK(name, cond) do { if (cond) { printf("PASS %s\n", name); npass++; } \
                               else { printf("FAIL %s\n", name); fails++; } } while (0)

static unsigned rng_s = 0x2545F491u;
static unsigned rnd(void)
{
    rng_s ^= rng_s << 13; rng_s ^= rng_s >> 17; rng_s ^= rng_s << 5;
    return rng_s;
}

/* ------------------------------------------------ measured (static) --- */
/* Every `jsr @Rn` whose Rn holds app_fatal 0x06046124 in 1.BIN / 2.BIN,
 * ascending (64 found within 12 instructions of their pool load, plus the
 * register-held `jsr @r10` at 0x0020B718). */
static const unsigned long M_SITES[65] = {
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
#define M_SITE_DLG_LOAD     62u   /* 0x060440E6 "dlg_load needs rewriting" */
#define M_SITE_LOAD_CUSTOM  21u   /* 0x060049AC "Called load_custom_file ..." */
#define M_PR_DCHG    0x0604A9E0UL  /* return of jsr @r1 at 0x0604A9DC (HIRQ DCHG) */
#define M_PR_RESET   0x0604AA0CUL  /* return of jsr @r1 at 0x0604AA08 (A+B+C+Start) */
#define M_K_NET      0x60u         /* wc2_net.h WC2_K_NET */
#define M_K_HOLD     0x61u         /* wc2_net.h WC2_K_HOLD */
#define M_K_END      0x45u         /* glue lockstep.h XB_K_END */
#define M_RUNG_INC_MAX 5u          /* keep_polling: gbTimeouts++ while <= 5 (cmp/hi #5) */
#define M_CMD_INIT   0u            /* sgbTimeoutCmd: 0 on the first handler call */
#define M_CMD_UPDATE 1u            /* set to 1 after it */
#define M_CMD_FREE   3u            /* hdlr(3) when the gather completes */
#define M_NATIVE_T   100u          /* net_init: glTimeoutTime = 100 (mov #100 at 0x06044630) */
#define M_STALL_VBLS 900u          /* glue XB_DH_STALL_VBLS: the dead-link watchdog */

static unsigned long clock_cs(unsigned long vbl) { return vbl * 100u / 60u; }   /* 0x06045E28 */

/* ------------------------------------------------------------- 1 fatal */
static void t_fatal(void)
{
    unsigned i, ok = 1, unk = 1, sorted = 1;

    for (i = 0; i < 65; i++) {
        if (wc2g_fatal_site(M_SITES[i] + 4u) != i + 1u)
            ok = 0;
        if (wc2g_fatal_site(M_SITES[i]) != WC2G_FATAL_UNKNOWN ||
            wc2g_fatal_site(M_SITES[i] + 2u) != WC2G_FATAL_UNKNOWN ||
            wc2g_fatal_site(M_SITES[i] + 6u) != WC2G_FATAL_UNKNOWN)
            unk = 0;
        if (i && wc2g_fatal_calls[i] <= wc2g_fatal_calls[i - 1])
            sorted = 0;
    }
    CHECK("fatal.count", WC2G_FATAL_N == 65u);
    CHECK("fatal.site_each", ok);
    CHECK("fatal.not_call_pc", unk);
    CHECK("fatal.sorted", sorted);
    CHECK("fatal.unknown", wc2g_fatal_site(0) == WC2G_FATAL_UNKNOWN &&
          wc2g_fatal_site(0x06046158UL) == WC2G_FATAL_UNKNOWN &&
          wc2g_fatal_site(0xFFFFFFFFUL) == WC2G_FATAL_UNKNOWN);
    CHECK("fatal.unknown_not_index", WC2G_FATAL_UNKNOWN > 65u && WC2G_FATAL_UNKNOWN < 0x1000u);
    CHECK("fatal.dlg_load", wc2g_fatal_site(0x060440E6UL + 4u) == M_SITE_DLG_LOAD &&
          WC2G_SITE_DLG_LOAD == M_SITE_DLG_LOAD);
    CHECK("fatal.load_custom", wc2g_fatal_site(0x060049ACUL + 4u) == M_SITE_LOAD_CUSTOM);
    CHECK("fatal.r10_site", wc2g_fatal_site(0x0020B718UL + 4u) == 7u);
    {
        const u8 m[] = "dlg_load needs rewriting";
        CHECK("fatal.head", wc2g_be32(m) == 0x646C675FUL);
    }
}

/* ----------------------------------------------------------- 2 timeout */
#define R_RUN    0
#define R_DONE   1   /* the turn completed */
#define R_GUARD  2   /* the glue halted (port halter code) */
#define R_DROP   3   /* the native drop ran (NULL handler): survivor Victory */
#define R_FATAL  4   /* the native in-game handler: dlg_load -> app_fatal */

struct game {
    unsigned long t_cs, start;
    unsigned timeouts, cmd;
    unsigned mode;            /* 0 native handler, 1 NULL, 2 glue R1.4 watch + NULL, 3 glue handler */
    struct wc2g_to to;
    unsigned long frees;
};

static void turn_start(struct game *g, unsigned long now)
{   /* 0x06045BEC via net_get_msg_all when gbGetMsgState != 0 */
    g->timeouts = 0;
    g->cmd = 0;
    g->start = clock_cs(now);
}

/* One get_all_player_msgs iteration at VBL `now`. got = the peer's turn
 * message is in. The read (pfnRead -> drv_read, where the R1.4 watch runs)
 * happens before the expiry check. */
static int gather_iter(struct game *g, unsigned long now, int got)
{
    if (g->mode == 2 && wc2g_r14_rung_check(g->timeouts))
        return R_GUARD;
    if (got) {
        if (g->cmd && g->mode == 3) {
            if (wc2g_to_on_cmd(&g->to, M_CMD_FREE) == WC2G_TA_HALT)
                return R_GUARD;
            g->frees++;
        }
        g->cmd = 0;
        return R_DONE;
    }
    if (clock_cs(now) - g->start <= g->t_cs)
        return R_RUN;
    g->start = clock_cs(now);
    if (g->timeouts <= M_RUNG_INC_MAX) {
        g->timeouts++;
        return R_RUN;
    }
    if (g->mode == 0)
        return R_FATAL;
    if (g->mode == 1 || g->mode == 2)
        return R_DROP;
    if (wc2g_to_on_cmd(&g->to, g->cmd) == WC2G_TA_HALT)
        return R_GUARD;
    if (g->cmd == M_CMD_INIT)
        g->cmd = M_CMD_UPDATE;
    return R_RUN;
}

static void game_init(struct game *g, unsigned mode, unsigned long t_cs)
{
    memset(g, 0, sizeof *g);
    g->mode = mode;
    g->t_cs = t_cs;
    wc2g_to_init(&g->to);
}

/* The peer's game is silent while the link is alive (exchanges complete).
 * Returns the outcome; *at = VBLs from the turn start. */
static int silent(unsigned mode, unsigned long t_cs, unsigned long *at)
{
    struct game g;
    unsigned long now = 1000, t0 = 1000;
    int r;
    game_init(&g, mode, t_cs);
    turn_start(&g, now);
    for (;;) {
        now++;
        r = gather_iter(&g, now, 0);
        if (r != R_RUN || now - t0 > 200000u)
            break;
    }
    *at = now - t0;
    return r;
}

/* Peer messages arrive with the given gaps (VBL) between turns; returns the
 * first non-DONE outcome or R_DONE if every turn completed. */
static int jitter(unsigned mode, unsigned long t_cs, const unsigned long *gaps, unsigned n,
                  unsigned long block_at, unsigned long block_len, struct game *out)
{
    struct game g;
    unsigned long now = 5000, due;
    unsigned k;
    int r;
    game_init(&g, mode, t_cs);
    for (k = 0; k < n; k++) {
        turn_start(&g, now);
        due = now + gaps[k];
        for (;;) {
            now++;
            if (k == 0 && block_at && now == block_at)
                now += block_len;        /* the foreground blocked inside one exchange */
            r = gather_iter(&g, now, now >= due);
            if (r == R_DONE)
                break;
            if (r != R_RUN) {
                if (out) *out = g;
                return r;
            }
        }
    }
    if (out) *out = g;
    return R_DONE;
}

static void t_timeout(void)
{
    unsigned long at_fatal, at_drop, at_r14, at_hdl, at_r14_native;
    int r_fatal, r_drop, r_r14, r_hdl, r_r14n;
    unsigned long gaps[8] = { 30, 600, 12, 600, 2, 600, 600, 40 };
    struct game g;

    /* reference: the native ladder at T = 100 (measured 430 +- 20 frames, saturn-map §4) */
    r_fatal = silent(0, M_NATIVE_T, &at_fatal);
    r_drop = silent(1, M_NATIVE_T, &at_drop);
    printf("STAT native_fatal_at=%lu native_drop_at=%lu\n", at_fatal, at_drop);
    CHECK("model.native_fatal_430", r_fatal == R_FATAL && at_fatal >= 410 && at_fatal <= 450);
    CHECK("model.native_drop_430", r_drop == R_DROP && at_drop >= 410 && at_drop <= 450);

    /* R1.4: NULL handler + override time + the drv_read rung watch */
    r_r14 = silent(2, WC2G_R14_TIME_CS, &at_r14);
    r_r14n = silent(2, M_NATIVE_T, &at_r14_native);
    printf("STAT r14_guard_at=%lu (T=%u) r14_guard_at_native_T=%lu\n", at_r14,
           (unsigned)WC2G_R14_TIME_CS, at_r14_native);
    CHECK("to.r14_guard_first", r_r14 == R_GUARD);
    CHECK("to.r14_not_before_watchdog", at_r14 >= M_STALL_VBLS);
    CHECK("to.r14_needs_override", r_r14n == R_GUARD && at_r14_native < M_STALL_VBLS &&
          WC2G_A_TIMEOUT_OVR == 0x060C87F4UL && WC2G_R14_TIME_CS > 127u);

    /* glue handler at pool 0x060241D0 */
    r_hdl = silent(3, WC2G_HDL_TIME_CS, &at_hdl);
    printf("STAT hdl_guard_at=%lu (T=%u)\n", at_hdl, (unsigned)WC2G_HDL_TIME_CS);
    CHECK("to.hdl_guard_first", r_hdl == R_GUARD);
    CHECK("to.hdl_not_before_watchdog", at_hdl >= M_STALL_VBLS);
    CHECK("to.hdl_native_time", WC2G_HDL_TIME_CS == M_NATIVE_T);

    /* a link that recovers: one 60 s blocked exchange costs ONE rung */
    {
        unsigned long one[1] = { 3650 };   /* the message lands 40 VBL after the block ends */
        CHECK("to.block_one_rung_r14", jitter(2, WC2G_R14_TIME_CS, one, 1, 5010, 3600, &g) == R_DONE &&
              g.timeouts == 1);
        CHECK("to.block_one_rung_hdl", jitter(3, WC2G_HDL_TIME_CS, one, 1, 5010, 3600, &g) == R_DONE &&
              g.timeouts == 1);
    }
    /* jitter: 10 s silences between turns never halt */
    CHECK("to.jitter_r14", jitter(2, WC2G_R14_TIME_CS, gaps, 8, 0, 0, XB_NULL) == R_DONE);
    CHECK("to.jitter_hdl", jitter(3, WC2G_HDL_TIME_CS, gaps, 8, 0, 0, XB_NULL) == R_DONE);
    /* handler mode: a turn that completes after INIT frees the handler, so the
     * next silence again gets its full bound */
    {
        unsigned long two[2] = { 700, 860 };
        int r = jitter(3, WC2G_HDL_TIME_CS, two, 2, 0, 0, &g);
        CHECK("to.free_resets", r == R_DONE && g.frees == 2 && g.to.active == 0 && g.to.frees == 2);
    }
    /* the handler state machine itself */
    {
        struct wc2g_to t;
        unsigned k, a = WC2G_TA_WAIT;
        wc2g_to_init(&t);
        CHECK("to.cmd_init_waits", wc2g_to_on_cmd(&t, M_CMD_INIT) == WC2G_TA_WAIT && t.active);
        for (k = 1; k < WC2G_HDL_UPDATES; k++)
            a |= wc2g_to_on_cmd(&t, M_CMD_UPDATE);
        CHECK("to.cmd_updates_wait", a == WC2G_TA_WAIT);
        CHECK("to.cmd_last_update_halts", wc2g_to_on_cmd(&t, M_CMD_UPDATE) == WC2G_TA_HALT);
        wc2g_to_init(&t);
        CHECK("to.cmd_unknown_halts", wc2g_to_on_cmd(&t, 2u) == WC2G_TA_HALT &&
              wc2g_to_on_cmd(&t, 7u) == WC2G_TA_HALT);
        wc2g_to_init(&t);
        CHECK("to.update_without_init_halts", wc2g_to_on_cmd(&t, M_CMD_UPDATE) == WC2G_TA_HALT);
        wc2g_to_init(&t);
        CHECK("to.update_after_free_halts", wc2g_to_on_cmd(&t, M_CMD_INIT) == WC2G_TA_WAIT &&
              wc2g_to_on_cmd(&t, M_CMD_FREE) == WC2G_TA_WAIT &&
              wc2g_to_on_cmd(&t, M_CMD_UPDATE) == WC2G_TA_HALT);
    }
    CHECK("to.r14_watch_rung", wc2g_r14_rung_check(WC2G_R14_HALT_RUNG) &&
          !wc2g_r14_rung_check(WC2G_R14_HALT_RUNG - 1u) && WC2G_R14_HALT_RUNG <= M_RUNG_INC_MAX + 1u);
    /* name kept from the R1.4 era; R2.1 made WC2G_TO_HANDLER the default,
     * so this now asserts HANDLER, not R14, is the default (see the
     * review's "fix round notes" in task-5a7a-review.md). */
    CHECK("to.mode_default_r14", WC2G_TO_MODE == WC2G_TO_HANDLER);
}

/* --------------------------------------------------------------- 3 isr */
static void t_isr(void)
{
    struct wc2g_isr f;

    CHECK("isr.offline_native", wc2g_isr_action(0, 0) == WC2G_IA_NATIVE);
    CHECK("isr.online_flag", wc2g_isr_action(1, 0) == WC2G_IA_FLAG);
    CHECK("isr.halted_ignore", wc2g_isr_action(1, 1) == WC2G_IA_IGNORE &&
          wc2g_isr_action(0, 1) == WC2G_IA_IGNORE);
    CHECK("isr.cause_pr", wc2g_isr_cause(M_PR_DCHG) == WC2G_X_TRAY &&
          wc2g_isr_cause(M_PR_RESET) == WC2G_X_RESET &&
          wc2g_isr_cause(0x0604BAD8UL) == WC2G_X_OTHER && wc2g_isr_cause(0) == WC2G_X_OTHER);
    wc2g_isr_init(&f);
    CHECK("isr.none", wc2g_isr_causes(&f) == 0);
    wc2g_isr_note(&f, WC2G_X_TRAY, 100);
    wc2g_isr_note(&f, WC2G_X_TRAY, 200);
    wc2g_isr_note(&f, WC2G_X_RESET, 300);
    CHECK("isr.causes", wc2g_isr_causes(&f) == (WC2G_X_TRAY | WC2G_X_RESET));
    CHECK("isr.first_at_kept", f.at == 100);
    CHECK("isr.count", f.n == 3);
    /* poll: what the foreground does with a pending request, per context */
    CHECK("poll.contexts", wc2g_exit_poll(&f, WC2G_CX_STREAM, 100) == WC2G_XA_SEND &&
          wc2g_exit_poll(&f, WC2G_CX_CHOICE, 100) == WC2G_XA_LATCH_QUIT &&
          wc2g_exit_poll(&f, WC2G_CX_BARRIER, 100) == WC2G_XA_DEFER &&
          wc2g_exit_poll(&f, WC2G_CX_NONE, 100) == WC2G_XA_DEFER);
    CHECK("poll.overdue", wc2g_exit_poll(&f, WC2G_CX_BARRIER, 100 + WC2G_EXIT_CARRY_VBLS) == WC2G_XA_DEFER &&
          wc2g_exit_poll(&f, WC2G_CX_BARRIER, 101 + WC2G_EXIT_CARRY_VBLS) == WC2G_XA_OVERDUE &&
          wc2g_exit_poll(&f, WC2G_CX_STREAM, 101 + WC2G_EXIT_CARRY_VBLS) == WC2G_XA_OVERDUE);
    CHECK("poll.wrap", wc2g_exit_poll(&f, WC2G_CX_BARRIER, 50) == WC2G_XA_OVERDUE);  /* now < at: u32 wrap */
    CHECK("poll.carry_bound", WC2G_EXIT_CARRY_VBLS == 7200u);
    wc2g_isr_init(&f);
    CHECK("poll.no_request", wc2g_exit_poll(&f, WC2G_CX_STREAM, 99999) == WC2G_XA_NONE);
}

/* -------------------------------------------------------------- 4 exit */
#define XQ_MAX  33
#define XN      400

struct xpkt { unsigned kind, info; unsigned long data; };

struct xcon {
    struct wc2g_exit x;
    unsigned long req_at;     /* exchange index at which the ISR request lands (0 = never) */
    int done_n, verdict_n, flow;
    unsigned long verdict_step, done_step;
    unsigned stream_pairs, drain_n;
};

static unsigned xkind(struct xcon *c, unsigned long n, unsigned *kind, unsigned long *data)
{
    if (c->req_at && n >= c->req_at && c->x.phase == WC2G_XP_IDLE)
        wc2g_exit_request(&c->x, WC2G_X_TRAY);
    *kind = wc2g_exit_out_kind(&c->x, M_K_NET);
    *data = (*kind == WC2G_K_EXIT) ? wc2g_exit_out_data(&c->x) : 0x01020304UL;
    return *kind;
}

/* One run: q-deep queue, ordinal ord. Returns 1 if both consoles quit on the
 * same pair, the drain was bounded, and the END barrier after it completes
 * on both with every tail SKIPped by xb_barrier_pair. */
static int x_run(unsigned q, unsigned long ra, unsigned long rb, unsigned ord, int *why)
{
    static struct xpkt sent[2][XN + 2 * XQ_MAX + 8];
    struct xcon c[2];
    unsigned long n;
    int k, ended[2] = { 0, 0 }, end_n[2] = { -1, -1 }, dn;

    memset(c, 0, sizeof c);
    wc2g_exit_init(&c[0].x);
    wc2g_exit_init(&c[1].x);
    c[0].req_at = ra;
    c[1].req_at = rb;
    *why = 0;
    for (n = 0; n < XN + 2 * XQ_MAX; n++) {
        for (k = 0; k < 2; k++) {
            unsigned kind; unsigned long data;
            if (c[k].done_n >= 0 && c[k].x.phase == WC2G_XP_DONE) {
                sent[k][n].kind = M_K_END;          /* xb_quit_to_front: END barrier, ord + 1 */
                sent[k][n].info = (ord + 1u) & 0xFFu;
                sent[k][n].data = 0;
            } else {
                xkind(&c[k], n, &kind, &data);
                sent[k][n].kind = kind;
                sent[k][n].info = ord;
                sent[k][n].data = data;
            }
        }
        if (n < q)
            continue;                                /* prefill copies: skipped by the shim */
        {
            const struct xpkt *pm = &sent[0][n - q], *ps = &sent[1][n - q];
            for (k = 0; k < 2; k++) {
                u32 r;
                if (ended[k])
                    continue;
                if (c[k].x.phase == WC2G_XP_DONE) {
                    r = xb_barrier_pair(pm->kind, ps->kind, pm->info, ps->info, M_K_END,
                                        (ord + 1u) & 0xFFu, ord, 1u);
                    if (r == XB_BP_EXIT) { ended[k] = 1; end_n[k] = (int)n; }
                    else if (r != XB_BP_SKIP) { *why = 10 + (int)r; return 0; }
                    continue;
                }
                r = wc2g_exit_on_pair(&c[k].x, pm->kind, ps->kind, pm->info, ps->info, ord,
                                      pm->data, ps->data, (u32)(n - q));
                if (r == WC2G_XR_STREAM) {
                    c[k].stream_pairs++;
                    if (c[k].x.phase == WC2G_XP_DRAIN) { *why = 3; return 0; }
                } else if (r == WC2G_XR_DRAIN) {
                    c[k].drain_n++;
                } else if (r == WC2G_XR_DONE) {
                    c[k].done_n = (int)n;
                    c[k].verdict_step = c[k].x.verdict_step;
                    c[k].done_step = c[k].x.done_step;
                } else {
                    *why = 20 + (int)r;
                    return 0;
                }
            }
        }
        if (ended[0] && ended[1])
            break;
    }
    if (!ended[0] || !ended[1]) { *why = 4; return 0; }
    if (c[0].done_n != c[1].done_n || end_n[0] != end_n[1]) { *why = 5; return 0; }
    if (c[0].verdict_step != c[1].verdict_step || c[0].done_step != c[1].done_step) { *why = 6; return 0; }
    dn = c[0].done_n;
    (void)dn;
    return 1;
}

static void t_exit(void)
{
    unsigned long ok = 0, bad = 0, i;
    int why = 0, firstwhy = 0;
    unsigned q;

    for (i = 0; i < 3000; i++) {
        unsigned long ra, rb;
        q = 1u + (rnd() % 32u);
        ra = 40u + rnd() % 200u;
        switch (rnd() % 4u) {
        case 0: rb = 0; break;                      /* only DIAL */
        case 1: rb = ra; ra = 0; break;             /* only WAIT */
        case 2: rb = ra; break;                     /* both, same exchange */
        default: rb = ra + 1u + rnd() % 40u;        /* both, B later */
        }
        if (x_run(q, ra, rb, 7u, &why)) ok++;
        else { if (!bad) firstwhy = why; bad++; }
    }
    printf("STAT exit_trials=%lu ok=%lu bad=%lu why=%d\n", ok + bad, ok, bad, firstwhy);
    CHECK("exit.same_pair_both", bad == 0);
    CHECK("exit.q32", x_run(32, 50, 0, 3, &why) && x_run(32, 0, 90, 200, &why));
    CHECK("exit.drain_bound", WC2G_EXIT_DRAIN_MAX >= 33u && WC2G_EXIT_DRAIN_MAX <= 64u);

    /* unit rules */
    {
        struct wc2g_exit x;
        unsigned long d;
        wc2g_exit_init(&x);
        CHECK("exit.idle_stream_kind", wc2g_exit_out_kind(&x, M_K_NET) == M_K_NET &&
              wc2g_exit_out_kind(&x, M_K_HOLD) == M_K_HOLD);
        CHECK("exit.idle_stream_pass", wc2g_exit_on_pair(&x, M_K_NET, M_K_HOLD, 4, 4, 4, 0, 0, 1) == WC2G_XR_STREAM);
        wc2g_exit_request(&x, WC2G_X_RESET);
        d = wc2g_exit_out_data(&x);
        CHECK("exit.out_data", d == (0x58000000UL | ((unsigned long)WC2G_X_RESET << 16)));
        CHECK("exit.sending_kind", wc2g_exit_out_kind(&x, M_K_NET) == WC2G_K_EXIT &&
              wc2g_exit_out_kind(&x, M_K_HOLD) == WC2G_K_EXIT);
        CHECK("exit.kind_free", WC2G_K_EXIT >= 0x69u && WC2G_K_EXIT <= 0x6Fu && WC2G_K_ALIGN >= 0x69u &&
              WC2G_K_ALIGN <= 0x6Fu && WC2G_K_EXIT != WC2G_K_ALIGN);
        /* foreign kind with an exit packet: flow desync */
        CHECK("exit.foreign_flow", wc2g_exit_on_pair(&x, WC2G_K_EXIT, M_K_END, 4, 4, 4, d, 0, 2) == WC2G_XR_FLOW);
        wc2g_exit_init(&x);
        CHECK("exit.ord_mismatch", wc2g_exit_on_pair(&x, WC2G_K_EXIT, M_K_NET, 5, 4, 4, d, 0, 2) == WC2G_XR_FLOW &&
              wc2g_exit_on_pair(&x, M_K_NET, WC2G_K_EXIT, 4, 3, 4, 0, d, 2) == WC2G_XR_FLOW);
        wc2g_exit_init(&x);
        CHECK("exit.bad_magic", wc2g_exit_on_pair(&x, WC2G_K_EXIT, M_K_NET, 4, 4, 4, 0x59010000UL, 0, 2) ==
              WC2G_XR_FORMAT);
        wc2g_exit_init(&x);
        CHECK("exit.verdict", wc2g_exit_on_pair(&x, M_K_NET, WC2G_K_EXIT, 4, 4, 4, 0, d, 9) == WC2G_XR_DRAIN &&
              x.phase == WC2G_XP_DRAIN && x.verdict_step == 9 && x.cause_s == WC2G_X_RESET &&
              wc2g_exit_out_kind(&x, M_K_NET) == WC2G_K_EXIT);
        CHECK("exit.stream_after_verdict_flow",
              wc2g_exit_on_pair(&x, M_K_NET, M_K_NET, 4, 4, 4, 0, 0, 10) == WC2G_XR_FLOW);
        wc2g_exit_init(&x);
        CHECK("exit.both_same_pair_done", wc2g_exit_on_pair(&x, WC2G_K_EXIT, WC2G_K_EXIT, 4, 4, 4, d, d, 12) ==
              WC2G_XR_DONE && x.verdict_step == 12 && x.done_step == 12);
        {
            unsigned k, long_seen = 0xFFFFu;
            wc2g_exit_init(&x);
            for (k = 0; k < WC2G_EXIT_DRAIN_MAX + 2u; k++)
                if (wc2g_exit_on_pair(&x, WC2G_K_EXIT, M_K_NET, 4, 4, 4, d, 0, k) == WC2G_XR_LONG &&
                    long_seen == 0xFFFFu)
                    long_seen = k;
            CHECK("exit.drain_long", long_seen == WC2G_EXIT_DRAIN_MAX);
        }
        wc2g_exit_init(&x);
        wc2g_exit_request(&x, WC2G_X_TRAY);
        wc2g_exit_request(&x, WC2G_X_RESET);
        CHECK("exit.request_once", x.causes == WC2G_X_TRAY);
    }
}

/* ------------------------------------------------------------- 5 align */
/* Two consoles leave the setup hook within a few VBL of each other (Task 3:
 * the session is exchanged there), then each loads the map for L_i VBL and
 * reaches packet_init. With the alignment barrier both leave it at the same
 * exchange (max arrival + RTT); without it each starts its first gather at
 * its own arrival. The first turn's wait on each console is then run through
 * the game ladder with the policy in force (R1.4 watch, T = WC2G_R14_TIME_CS):
 * any outcome other than DONE is a first-turn failure. */
#define RTT_VBLS 12u

struct acon { struct wc2g_align a; unsigned long arrive, gather; };

static int first_turn(unsigned long wait)
{
    unsigned long g1[1];
    g1[0] = wait + 1u;
    return jitter(2, WC2G_R14_TIME_CS, g1, 1, 0, 0, XB_NULL);
}

static int match(struct acon *c, unsigned long l0, unsigned long l1, unsigned long *w)
{
    unsigned long t = 2000, rel;
    int k, b[2];
    for (k = 0; k < 2; k++)
        wc2g_align_arm(&c[k].a);                          /* setup hook (session apply) */
    c[0].arrive = t + l0;
    c[1].arrive = t + 3u + l1;
    for (k = 0; k < 2; k++)
        b[k] = (int)wc2g_align_due(&c[k].a, 1, 0, 0);     /* packet_init hook */
    rel = (c[0].arrive > c[1].arrive ? c[0].arrive : c[1].arrive) + RTT_VBLS;
    for (k = 0; k < 2; k++)
        c[k].gather = b[k] ? rel : c[k].arrive;
    /* each console's first message reaches the peer one RTT after its gather starts */
    w[0] = (c[1].gather + RTT_VBLS > c[0].gather) ? c[1].gather + RTT_VBLS - c[0].gather : 0;
    w[1] = (c[0].gather + RTT_VBLS > c[1].gather) ? c[0].gather + RTT_VBLS - c[1].gather : 0;
    return first_turn(w[0]) == R_DONE && first_turn(w[1]) == R_DONE;
}

static void t_align(void)
{
    struct acon c[2];
    unsigned long w[2], gap, worst = 0;
    int all = 1, r;

    memset(c, 0, sizeof c);
    wc2g_align_init(&c[0].a);
    wc2g_align_init(&c[1].a);
    for (gap = 0; gap <= 3600u; gap += 60u) {             /* 0..60 s, either console slower */
        if (!match(c, 980u, 980u + gap, w)) all = 0;
        if (w[0] > worst) worst = w[0];
        if (!match(c, 980u + gap, 980u, w)) all = 0;
        if (w[1] > worst) worst = w[1];
    }
    printf("STAT align_worst_first_wait=%lu\n", worst);
    CHECK("align.gap_60s_first_turn", all);
    /* three matches in a row with a 30 s slower load (beyond what the R1.4
     * policy alone survives): the rematch's setup hook must re-arm */
    r = match(c, 980u, 2780u, w) && match(c, 2780u, 980u, w) && match(c, 980u, 2780u, w);
    CHECK("align.rematch", r);
    {
        struct wc2g_align a;
        wc2g_align_init(&a);
        CHECK("align.unarmed_inert", wc2g_align_due(&a, 1, 0, 0) == 0);
        wc2g_align_arm(&a);
        CHECK("align.one_shot", wc2g_align_due(&a, 1, 0, 0) == 1 && wc2g_align_due(&a, 1, 0, 0) == 0);
        wc2g_align_arm(&a);
        CHECK("align.offline_inert", wc2g_align_due(&a, 0, 0, 0) == 0 && a.armed == 0);
        wc2g_align_arm(&a);
        CHECK("align.halted_inert", wc2g_align_due(&a, 1, 1, 0) == 0 && a.armed == 0);
        wc2g_align_arm(&a);
        CHECK("align.demo_inert", wc2g_align_due(&a, 1, 0, 1) == 0 && a.armed == 0);
        CHECK("align.runs", a.runs == 1);
    }
    CHECK("align.hash", wc2g_align_hash(0x59Fu, 1) != wc2g_align_hash(0x5A0u, 1) &&
          wc2g_align_hash(0x59Fu, 1) != wc2g_align_hash(0x59Fu, 2) &&
          wc2g_align_hash(0x59Fu, 1) == wc2g_align_hash(0x59Fu, 1) &&
          (wc2g_align_hash(0, 0) >> 24) == 0x41u);
    /* reference (MODELED): the same gap with no barrier fails the first turn */
    {
        unsigned long wait = 600u + RTT_VBLS;     /* 10 s slower peer, no alignment */
        CHECK("model.unaligned_10s_fails_native", silent(1, M_NATIVE_T, &wait) == R_DROP && wait < 600u);
    }
}

/* ------------------------------------------------------ 6 Task 5b wiring */
static void t_5b(void)
{
    struct wc2g_isr f;
    struct wc2g_freq q;
    struct wc2g_exit x;
    u32 c = 0, quit = 9, d = 0, k, ok;

    /* foreground requests: the pause-menu quit / in-match reset, same carrier rules */
    wc2g_isr_init(&f);
    wc2g_freq_init(&q);
    CHECK("poll.freq_none", wc2g_exit_poll2(&f, &q, WC2G_CX_STREAM, 10, &c) == WC2G_XA_NONE && c == 0);
    wc2g_freq_note(&q, WC2G_X_QUIT, 1000);
    wc2g_freq_note(&q, WC2G_X_RESET, 1500);
    CHECK("poll.freq_first_at", q.at == 1000 && q.causes == (WC2G_X_QUIT | WC2G_X_RESET));
    CHECK("poll.freq_send", wc2g_exit_poll2(&f, &q, WC2G_CX_STREAM, 1001, &c) == WC2G_XA_SEND &&
          c == (WC2G_X_QUIT | WC2G_X_RESET) &&
          wc2g_exit_poll2(&f, &q, WC2G_CX_CHOICE, 1001, &c) == WC2G_XA_LATCH_QUIT &&
          wc2g_exit_poll2(&f, &q, WC2G_CX_NONE, 1001, &c) == WC2G_XA_DEFER);
    CHECK("poll.freq_overdue", wc2g_exit_poll2(&f, &q, WC2G_CX_NONE, 1000 + WC2G_EXIT_CARRY_VBLS, &c) ==
          WC2G_XA_DEFER &&
          wc2g_exit_poll2(&f, &q, WC2G_CX_NONE, 1001 + WC2G_EXIT_CARRY_VBLS, &c) == WC2G_XA_OVERDUE);
    /* a fresh ISR request never masks an overdue foreground one (and the reverse) */
    wc2g_isr_note(&f, WC2G_X_TRAY, 8000 + WC2G_EXIT_CARRY_VBLS);
    CHECK("poll.both_overdue_wins",
          wc2g_exit_poll2(&f, &q, WC2G_CX_STREAM, 8001 + WC2G_EXIT_CARRY_VBLS, &c) == WC2G_XA_OVERDUE &&
          c == (WC2G_X_QUIT | WC2G_X_RESET | WC2G_X_TRAY));
    wc2g_freq_init(&q);
    CHECK("poll.isr_only_send", wc2g_exit_poll2(&f, &q, WC2G_CX_STREAM, 8001 + WC2G_EXIT_CARRY_VBLS, &c) ==
          WC2G_XA_SEND && c == WC2G_X_TRAY);

    /* F6: the context comes from the state, not from the hook */
    CHECK("ctx.stream", wc2g_exit_ctx(1, 0) == WC2G_CX_STREAM && wc2g_exit_ctx(1, 1) == WC2G_CX_STREAM);
    CHECK("ctx.lobby", wc2g_exit_ctx(0, 1) == WC2G_CX_CHOICE);
    CHECK("ctx.none", wc2g_exit_ctx(0, 0) == WC2G_CX_NONE);

    /* the lobby carrier bit: either side, outside the state byte and LCLEAN */
    CHECK("lobby.quit_either", wc2g_lobby_quit(0x4C420001UL | WC2G_LOBBY_QUIT, 0x4C420001UL) &&
          wc2g_lobby_quit(0x4C420001UL, 0x4C420101UL | WC2G_LOBBY_QUIT) &&
          !wc2g_lobby_quit(0x4C420101UL, 0x4C420104UL));
    CHECK("lobby.quit_bit_free", (WC2G_LOBBY_QUIT & 0x1FFu) == 0 && (WC2G_LOBBY_QUIT & 0xFFFF0000UL) == 0 &&
          (WC2G_LOBBY_QUIT & (WC2G_LOBBY_QUIT - 1u)) == 0);

    /* the pause menu online: Return or Quit to Lobby only (R2.3) */
    ok = 1;
    for (k = 0; k < 0x9000u; k++) {
        if (wc2g_dialog_ret(0, 12, k, 46, &quit) != k || quit)
            ok = 0;
        if (wc2g_dialog_ret(0, 20, k, 44, &quit) != k || quit)
            ok = 0;
    }
    CHECK("dlg.offline_unchanged", ok);
    CHECK("dlg.blocked_to_return",
          wc2g_dialog_ret(1, 12, 18, 0, &quit) == 21 && !quit &&
          wc2g_dialog_ret(1, 12, 19, 0, &quit) == 21 && !quit &&
          wc2g_dialog_ret(1, 12, 26, 0, &quit) == 21 && !quit);
    CHECK("dlg.end_quits", wc2g_dialog_ret(1, 12, 20, 0, &quit) == 21 && quit == 1);
    CHECK("dlg.other_pass", wc2g_dialog_ret(1, 12, 3, 0, &quit) == 3 && !quit &&
          wc2g_dialog_ret(1, 12, 21, 0, &quit) == 21 && !quit &&
          wc2g_dialog_ret(1, 12, 0, 0, &quit) == 0 && !quit &&
          wc2g_dialog_ret(1, 13, 18, 0, &quit) == 18 && !quit);
    CHECK("dlg.confirm_restart_refused", wc2g_dialog_ret(1, 20, 0x8002u, 44, &quit) == 0x8001u && !quit &&
          wc2g_dialog_ret(1, 21, 0x8002u, 44, &quit) == 0x8001u && !quit);
    CHECK("dlg.confirm_quit", wc2g_dialog_ret(1, 20, 0x8002u, 46, &quit) == 0x8001u && quit == 1 &&
          wc2g_dialog_ret(1, 21, 0x8002u, 46, &quit) == 0x8001u && quit == 1);
    CHECK("dlg.confirm_surrender_native", wc2g_dialog_ret(1, 20, 0x8002u, 45, &quit) == 0x8002u && !quit);
    CHECK("dlg.confirm_other_pass", wc2g_dialog_ret(1, 20, 44, 0, &quit) == 44 && !quit &&
          wc2g_dialog_ret(1, 20, 0x8001u, 46, &quit) == 0x8001u && !quit);

    /* the pause lock */
    CHECK("pause.online_clear", wc2g_pause_clear(1) == 1);
    CHECK("pause.offline_keep", wc2g_pause_clear(0) == 0);

    /* D20: the end cause at netgame_end_game */
    CHECK("end.match", wc2g_end_cause(6, 0) == WC2G_EC_MATCH && wc2g_end_cause(7, 1) == WC2G_EC_MATCH &&
          wc2g_end_cause(3, 0) == WC2G_EC_MATCH && wc2g_end_cause(0x10004UL, 0) == WC2G_EC_QUIT);
    CHECK("end.reset", wc2g_end_cause(4, 1) == WC2G_EC_RESET);
    CHECK("end.quit", wc2g_end_cause(4, 0) == WC2G_EC_QUIT);
    CHECK("end.exit_cause", wc2g_end_exit_cause(WC2G_EC_RESET) == WC2G_X_RESET &&
          wc2g_end_exit_cause(WC2G_EC_QUIT) == WC2G_X_QUIT && wc2g_end_exit_cause(WC2G_EC_MATCH) == 0);

    /* the pause quit is carried by the exit protocol unchanged */
    wc2g_exit_init(&x);
    wc2g_exit_request(&x, WC2G_X_QUIT);
    d = wc2g_exit_out_data(&x);
    {
        u32 cs = 0;
        CHECK("exit.quit_cause_carried", wc2g_exit_decode(d, &cs) == 0 && cs == WC2G_X_QUIT &&
              wc2g_exit_on_pair(&x, WC2G_K_EXIT, WC2G_K_EXIT, 4, 4, 4, d, d, 3) == WC2G_XR_DONE &&
              x.cause_m == WC2G_X_QUIT);
    }

    /* post-match keepalive pacing */
    CHECK("ka.due_paced", !wc2g_ka_due(1, 0, 1, 101, 100) && wc2g_ka_due(1, 0, 1, 102, 100));
    CHECK("ka.not_long_op", !wc2g_ka_due(1, 0, 0, 500, 100) && !wc2g_ka_due(0, 0, 1, 500, 100));
    CHECK("ka.halted", !wc2g_ka_due(1, 1, 1, 500, 100));
    CHECK("ka.wrap", wc2g_ka_due(1, 0, 1, 1, 0xFFFFFFFFUL) && !wc2g_ka_due(1, 0, 1, 0, 0xFFFFFFFFUL));
    CHECK("ka.gfs_masked_passes", !wc2g_gfs_ka_due(1, 0, 1, 500, 100, 0xF0u) &&
          !wc2g_gfs_ka_due(1, 0, 1, 500, 100, 0x1F1u));
    CHECK("ka.gfs_due", wc2g_gfs_ka_due(1, 0, 1, 500, 100, 0x100u) && wc2g_gfs_ka_due(1, 0, 1, 500, 100, 0xE1u) &&
          !wc2g_gfs_ka_due(1, 0, 0, 500, 100, 0x100u) && !wc2g_gfs_ka_due(0, 0, 1, 500, 100, 0u) &&
          !wc2g_gfs_ka_due(1, 0, 1, 101, 100, 0u));

    /* F8 / review I-7: a WAIT return reaches 0x060456FA; byte != 0 and (+11 or +17 != 0) runs
     * drop_dead_player (a one-sided Victory). The handler must halt instead whenever that walk would run. */
    {
        unsigned b0, b11, b17, all = 1;
        for (b0 = 0; b0 < 3; b0++)
            for (b11 = 0; b11 < 3; b11++)
                for (b17 = 0; b17 < 3; b17++)
                    if (wc2g_drop_gate_open(b0, b11, b17) != (b0 && (b11 || b17)))
                        all = 0;
        CHECK("f8.gate_rule", all && wc2g_drop_gate_open(0x80, 0, 0x80) && !wc2g_drop_gate_open(0x100, 1, 1));
        CHECK("f8.halts_open", wc2g_to_action(WC2G_TA_WAIT, 1, 1, 0) == WC2G_TA_HALT &&
              wc2g_to_action(WC2G_TA_WAIT, 1, 0, 1) == WC2G_TA_HALT);
        CHECK("f8.wait_closed", wc2g_to_action(WC2G_TA_WAIT, 0, 1, 1) == WC2G_TA_WAIT &&
              wc2g_to_action(WC2G_TA_WAIT, 1, 0, 0) == WC2G_TA_WAIT &&
              wc2g_to_action(WC2G_TA_HALT, 0, 0, 0) == WC2G_TA_HALT);
        CHECK("f8.detail", WC2G_GD_DROP_GATE == 7u && WC2G_GD_DROP_GATE != WC2G_GD_TIMEOUT);
    }
}

/* ---- 6. RC U1 (docs/wc2/unit-ui-write-audit.md §3): the pad right-click handler's deselects ----
 * Stubbed game: gSelected[8][16] (row 0 = this console's player, row 1 = the peer), gpNewUnits[16]; the
 * native deselect_unit NULLs the unit in EVERY row and in gpNewUnits (0x0602DF6A-0x0602DF9A, 0x0602DFC0..);
 * deselect_all_units deselects every unit of the local row (0x0602E02C: select_get_first / next). */
static u32 ds_sel[128], ds_nu[16], ds_save[128], ds_list[16], ds_sent[16];
static u32 ds_n_desel, ds_n_all, ds_n_send, ds_sent_n, ds_last_unit;
static void ds_desel(u32 unit)
{
    u32 i;
    ds_n_desel++;
    ds_last_unit = unit;
    for (i = 0; i < 128u; i++) if (ds_sel[i] == unit) ds_sel[i] = 0;
    for (i = 0; i < 16u; i++) if (ds_nu[i] == unit) ds_nu[i] = 0;
}
static void ds_desel_all(void)
{
    u32 i, u;
    ds_n_all++;
    for (i = 0; i < 16u; i++) {
        u = ds_sel[i];
        if (u) {
            ds_desel(u);
            ds_n_desel--;                 /* count only the outer call */
        }
    }
}
static void ds_send(u32 n, const u32 *list)
{
    u32 i;
    ds_n_send++;
    ds_sent_n = n;
    for (i = 0; i < n && i < 16u; i++) ds_sent[i] = list[i];
}
static void ds_reset(void)
{
    u32 i;
    for (i = 0; i < 128u; i++) ds_sel[i] = 0;
    for (i = 0; i < 16u; i++) { ds_nu[i] = 0; ds_sent[i] = 0; ds_list[i] = 0; }
    ds_n_desel = ds_n_all = ds_n_send = ds_sent_n = ds_last_unit = 0;
}
#define F_UNIT 0x060B1A00u                /* the peer's footman F (a TUnit pointer) */
#define A_UNIT 0x060B1100u
#define B_UNIT 0x060B119Cu
#define C_UNIT 0x060B1238u

static void t_desel(void)
{
    u32 before[128], r, i, same;
    /* U1 case (a): F in the peer's row 1 (a PM_SELECT on both) and in this console's row 0 + gpNewUnits */
    ds_reset();
    ds_sel[16] = F_UNIT; ds_sel[0] = F_UNIT; ds_nu[0] = F_UNIT;
    r = wc2g_ui_desel(0u, 0u, F_UNIT, ds_sel, ds_nu, ds_save, ds_list, ds_desel, ds_desel_all, ds_send);
    CHECK("desel.offline_native", r == WC2G_DESEL_NATIVE && ds_n_desel == 1u && ds_last_unit == F_UNIT &&
          ds_n_send == 0u && ds_sel[16] == 0u && ds_nu[0] == 0u);
    ds_reset();
    ds_sel[0] = A_UNIT; ds_nu[0] = A_UNIT;
    r = wc2g_ui_desel(0u, 1u, 0u, ds_sel, ds_nu, ds_save, ds_list, ds_desel, ds_desel_all, ds_send);
    CHECK("desel.offline_all_native", r == WC2G_DESEL_NATIVE && ds_n_all == 1u && ds_n_send == 0u &&
          ds_sel[0] == 0u);
    ds_reset();
    for (i = 0; i < 128u; i++) ds_sel[i] = (i % 3u) ? 0u : 0x060B0F80u + 0x9Cu * (i % 7u);
    ds_sel[16] = F_UNIT; ds_sel[0] = F_UNIT; ds_nu[0] = F_UNIT;
    for (i = 0; i < 128u; i++) before[i] = ds_sel[i];
    r = wc2g_ui_desel(1u, 0u, F_UNIT, ds_sel, ds_nu, ds_save, ds_list, ds_desel, ds_desel_all, ds_send);
    for (same = 1, i = 0; i < 128u; i++) if (ds_sel[i] != before[i]) same = 0;
    CHECK("desel.online_table_restored", same);
    CHECK("desel.peer_row_kept", ds_sel[16] == F_UNIT);
    CHECK("desel.online_native_ran", ds_n_desel == 1u && ds_last_unit == F_UNIT && ds_nu[0] == 0u);
    CHECK("desel.online_sends_once", ds_n_send == 1u && r == ds_sent_n);
    CHECK("desel.send_after_native", ds_sent_n == 0u);
    /* compaction: the new local selection with holes, the deselected unit gone, order kept */
    ds_reset();
    ds_nu[1] = A_UNIT; ds_nu[3] = F_UNIT; ds_nu[6] = B_UNIT; ds_nu[15] = C_UNIT;
    ds_sel[0] = A_UNIT; ds_sel[1] = F_UNIT; ds_sel[2] = B_UNIT; ds_sel[3] = C_UNIT;
    r = wc2g_ui_desel(1u, 0u, F_UNIT, ds_sel, ds_nu, ds_save, ds_list, ds_desel, ds_desel_all, ds_send);
    CHECK("desel.compact", r == 3u && ds_sent_n == 3u && ds_sent[0] == A_UNIT && ds_sent[1] == B_UNIT &&
          ds_sent[2] == C_UNIT && ds_sel[1] == F_UNIT);
    /* deselect-all: every local unit gone from gpNewUnits, PM_SELECT with a count of 0, table unchanged */
    ds_reset();
    ds_sel[0] = A_UNIT; ds_sel[1] = B_UNIT; ds_sel[17] = A_UNIT; ds_nu[0] = A_UNIT; ds_nu[1] = B_UNIT;
    r = wc2g_ui_desel(1u, 1u, 0u, ds_sel, ds_nu, ds_save, ds_list, ds_desel, ds_desel_all, ds_send);
    CHECK("desel.all_sends_zero", r == 0u && ds_n_all == 1u && ds_n_send == 1u && ds_sent_n == 0u &&
          ds_sel[0] == A_UNIT && ds_sel[1] == B_UNIT && ds_sel[17] == A_UNIT);
    CHECK("desel.words", WC2G_SEL_WORDS == 128u && WC2G_NEW_WORDS == 16u);
}

/* ---- 7. RC round 2 (docs/wc2/stats-autodismiss-design.md (c1), final-review I-4): stats auto-dismiss ----
 * The stats loop 0x002052A4 reads the RAW SMPC pad word 0x060F4BE8 (active-low: 0 = pressed; byte0 = R L D U
 * St A C B; parser 0x060480A2-0x060480AA stores (b0 << 8) | (b1 & 0xF8), and the inverted active-high copy goes
 * to 0x060FCFBC) and leaves on an edge whose bit 0x0200 (C) is CLEAR (0x00205DBC: tst; bf.s skip). Constants
 * hard-coded here. */
#define M_IDLE   0xFFF8u
#define M_C      0x0200u
#define M_LEFT   0x4000u
#define M_RIGHT  0x8000u
static void t_stats(void)
{
    struct wc2g_stats s;
    u32 v, a, b, k, early = 0, alt = 1, prev = 0, ok = 1;
    wc2g_stats_reset(&s);
    CHECK("stats.offline_never", wc2g_stats_auto(&s, 0u, 1u, 100u) == 0u &&
          wc2g_stats_auto(&s, 0u, 1u, 100u + 5000u) == 0u && s.injected == 0u);
    wc2g_stats_reset(&s);
    CHECK("stats.not_long_op_never", wc2g_stats_auto(&s, 1u, 0u, 100u) == 0u &&
          wc2g_stats_auto(&s, 1u, 0u, 100u + 5000u) == 0u && s.injected == 0u);
    wc2g_stats_reset(&s);
    (void)wc2g_stats_auto(&s, 1u, 1u, 1000u);            /* the first stats iteration arms the 20 s timer */
    for (k = 1; k < 1200u; k += 2)
        if (wc2g_stats_auto(&s, 1u, 1u, 1000u + k)) early++;
    CHECK("stats.not_before_20s", early == 0u && s.injected == 0u);
    a = wc2g_stats_auto(&s, 1u, 1u, 1000u + 1200u);
    b = wc2g_stats_auto(&s, 1u, 1u, 1000u + 1202u);
    CHECK("stats.at_20s", a != 0u && s.injected == 2u);
    /* the injected word: C pressed (bit clear), Left / Right released (bits set) -- the native exit edge */
    CHECK("stats.c_pressed", !(a & M_C) && !(b & M_C));
    CHECK("stats.left_right_released", (a & M_LEFT) && (a & M_RIGHT) && (b & M_LEFT) && (b & M_RIGHT));
    CHECK("stats.not_idle", a != M_IDLE && b != M_IDLE);
    for (k = 0; k < 8u; k++) {                           /* consecutive injections differ: an edge every time */
        v = wc2g_stats_auto(&s, 1u, 1u, 3000u + k);
        if (k && v == prev) alt = 0;
        if (v != WC2G_EV_DISMISS && v != WC2G_EV_DISMISS2) ok = 0;
        prev = v;
    }
    CHECK("stats.alternates", alt && ok && WC2G_EV_DISMISS != WC2G_EV_DISMISS2);
    wc2g_stats_reset(&s);
    (void)wc2g_stats_auto(&s, 1u, 1u, 0xFFFFFF00u);       /* armed just before the VBL counter wraps */
    CHECK("stats.vbl_wrap", wc2g_stats_auto(&s, 1u, 1u, 0xFFFFFF00u + 1199u) == 0u &&
          wc2g_stats_auto(&s, 1u, 1u, 0xFFFFFF00u + 1200u) != 0u);
    wc2g_stats_reset(&s);
    CHECK("stats.reset_rearms", s.armed == 0u && s.injected == 0u && wc2g_stats_auto(&s, 1u, 1u, 50u) == 0u &&
          s.armed == 1u);
    CHECK("stats.constants", WC2G_STATS_AUTO_VBLS == 1200u && WC2G_A_EV_WORD == 0x060F4BE8UL &&
          WC2G_A_EV_FLAG == 0x060D30F8UL && WC2G_A_EVENT_STEP == 0x06048448UL);
}

int main(int argc, char **argv)
{
    (void)argc; (void)argv;
    t_fatal();
    t_timeout();
    t_isr();
    t_exit();
    t_align();
    t_5b();
    t_desel();
    t_stats();
    printf("STAT checks=%lu fails=%d\n", npass + (unsigned long)fails, fails);
    printf("RESULT %s\n", fails ? "FAIL" : "PASS");
    return 0;
}
