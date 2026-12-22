/*
 * drain_test.c -- host test of glue/drain_logic.h (bugE-review items 5-7).
 * Built and run by tests/test_glue_lib.py in the pinned gcc:14 image.
 * Prints "PASS <name>" / "FAIL <name> ..." per scenario; exit 1 on any FAIL.
 */
#include <stdio.h>
#include "../drain_logic.h"
#include "../halter_logic.h"
#include "../session_logic.h"

static int fails;

#define CHECK(name, cond, ...) do { \
    if (cond) printf("PASS %s\n", name); \
    else { printf("FAIL %s: ", name); printf(__VA_ARGS__); printf("\n"); fails++; } \
} while (0)

/* Run a drain: one tick every `polls_per_tick` polls (0 = ticks stopped),
 * arrivals on the given ticks, ring read index fixed. Returns the result and
 * the tick / poll at which it ended. */
static u32 run_drain(u32 polls_per_tick, const u32 *arrive, u32 n_arrive,
                     u32 quiet, u32 budget, u32 max_polls, u32 ring_full,
                     u32 *end_tick, unsigned long *end_poll)
{
    struct xb_drain_st s;
    u32 ticks = 1000, widx = 10, ridx = ring_full ? 11 : 200, r, a = 0;
    unsigned long p;
    xb_drain_init(&s, widx, ticks);
    for (p = 1; p < 100000000UL; p++) {
        if (polls_per_tick && p % polls_per_tick == 0) {
            ticks++;
            while (a < n_arrive && arrive[a] <= ticks - 1000) {
                if (!ring_full)
                    widx = (widx + 1) & 0xFF;
                a++;
            }
        }
        r = xb_drain_step(&s, widx, ridx, ticks, quiet, budget, max_polls);
        if (r != XB_DR_CONTINUE) {
            *end_tick = ticks - 1000;
            *end_poll = p;
            return r;
        }
    }
    return 99;
}


/* ---- two-console model (bugH-rereview-1 item 4) ----------------------
 * Wall-clock model of both consoles running the clean handshake on a
 * lockstep channel. Console i's call k sends pk[i][k] and returns the pair
 * (pk[0][k - q_i], pk[1][k - q_i]) (k < q_i: the barrier's tail, not a clean
 * packet). The call completes only once the peer's packet k - q_i has
 * ARRIVED: per-direction latency, and a lost packet arrives only after a
 * resend; the loss is reported to both libraries (error callback) when the
 * packet should have arrived. Each console has its own queue depth,
 * latency, loss, external recovery interval and (N1) blocking call, so the
 * two consoles see different timing; the decision is xb_clean_pair() on the
 * returned pair, as in barrier.c. */
#define MK 600
#define M_RESEND 60
#define M_NONE 0xFFFFu
struct mpk { u32 kind, clean, q; long sent, arrive; };
struct mcon {
    u32 q, lat, lose_at;      /* queue depth, ticks to the peer, lost packet */
    long ers, ere;            /* external recovery: callbacks in [ers, ere) */
    u32 block_at, block_len;  /* N1: blocked inside the library at call k */
};
struct mres { long exit_j[2], exit_t[2], block_end[2]; };
static struct mpk pk[2][MK];

static void m_run(const struct mcon *cfg, struct mres *r)
{
    static const struct mpk tail = { 0x42u, 0, 0, 0, 0 };
    struct xb_clean c[2];
    u32 k[2] = { 0, 0 }, cb[2] = { 0, 0 }, last_cb[2] = { 0, 0 }, done[2] = { 0, 0 };
    long sent_k[2] = { -1, -1 }, t;
    u32 i;
    c[0].run = c[1].run = 0;
    for (i = 0; i < 2; i++) {
        r->exit_j[i] = -1; r->exit_t[i] = -1; r->block_end[i] = -1;
    }
    for (t = 0; t < 4000 && !(done[0] && done[1]); t++) {
        for (i = 0; i < 2; i++) {            /* loss reported to both libraries */
            u32 l = cfg[i].lose_at;
            if (l != M_NONE && sent_k[i] >= (long)l && t == pk[i][l].sent + (long)cfg[i].lat) {
                cb[0]++;
                cb[1]++;
            }
        }
        for (i = 0; i < 2; i++) {
            const struct mpk *pm, *ps;
            u32 p = i ^ 1u;
            long j;
            if (done[i] || k[i] >= MK - 1)
                continue;
            if (cfg[i].block_len && k[i] == cfg[i].block_at && r->block_end[i] < 0) {
                r->block_end[i] = t + (long)cfg[i].block_len;   /* recovery inside the call */
                cb[i]++;
            }
            if (r->block_end[i] >= 0 && t < r->block_end[i])
                continue;
            if (sent_k[i] != (long)k[i]) {       /* send packet k: flag as barrier.c */
                struct mpk *o = &pk[i][k[i]];
                if (t >= cfg[i].ers && t < cfg[i].ere)
                    cb[i]++;
                o->kind = XB_SL_CLEAN;
                o->clean = xb_local_clean(cb[i], last_cb[i], 0, 0, 0, 0);
                o->q = cfg[i].q;
                o->sent = t;
                o->arrive = t + (long)cfg[i].lat + (k[i] == cfg[i].lose_at ? M_RESEND : 0);
                last_cb[i] = cb[i];
                sent_k[i] = (long)k[i];
            }
            j = (long)k[i] - (long)cfg[i].q;
            if (j < 0) {
                pm = ps = &tail;
            } else {
                if (sent_k[p] < j || pk[p][j].arrive > t)
                    continue;                    /* call still waiting */
                pm = &pk[0][j]; ps = &pk[1][j];
            }
            if (xb_clean_pair(&c[i], pm->kind, pm->clean, pm->q, ps->kind, ps->clean, ps->q)) {
                done[i] = 1;
                r->exit_j[i] = j;
                r->exit_t[i] = t;
            }
            k[i]++;
        }
    }
}

/* Spec: the first pair index ending a run of max(q) + K pairs in which both
 * packets are clean (computed from the packets, independently of
 * xb_clean_step). */
static long m_expected_exit(const struct mcon *cfg, long last)
{
    u32 tgt = (cfg[0].q > cfg[1].q ? cfg[0].q : cfg[1].q) + XB_CLEAN_RUN, run = 0;
    long x;
    for (x = 0; x <= last; x++) {
        run = (pk[0][x].clean && pk[1][x].clean) ? run + 1 : 0;
        if (run >= tgt)
            return x;
    }
    return -1;
}

static long m_last_dirty(u32 i, long upto)
{
    long x, d = -1;
    for (x = 0; x <= upto; x++)
        if (!pk[i][x].clean)
            d = x;
    return d;
}

/* Barrier at a long-op end with asymmetric keepalives: master sends `ka_m`
 * keepalives then the end barrier, slave `ka_s`. */
static u32 m_end_barrier(u32 q, u32 ka_m, u32 ka_s, u32 *flow)
{
    u32 k;
    *flow = 0;
    for (k = 0; k < 400; k++) {
        u32 j = k >= q ? k - q : 0;
        u32 mk = j < ka_m ? XB_SL_KEEPALIVE : XB_SL_LONG_END;
        u32 sk = j < ka_s ? XB_SL_KEEPALIVE : XB_SL_LONG_END;
        u32 r = xb_barrier_pair(mk, sk, 7, 7, XB_SL_LONG_END, 7, 6, 1);
        if (r == XB_BP_EXIT)
            return k;
        if (r == XB_BP_FLOW || r == XB_BP_ORD) {
            *flow = 1;
            return k;
        }
    }
    return 0xFFFF;
}

static void model_tests(void)
{
    /* a: master q3, 2 ticks to the slave, its packet 9 lost, own recovery
     *    at ticks 2..11; slave q4, 5 ticks to the master, recovery 6..19.
     * b: master q4, 6 ticks, recovery 10..17; slave q2, 1 tick, its packet
     *    4 lost, recovery 1..6. */
    static const struct mcon sc[2][2] = {
        { { 3, 2, 9, 2, 12, 0, 0 }, { 4, 5, M_NONE, 6, 20, 0, 0 } },
        { { 4, 6, M_NONE, 10, 18, 0, 0 }, { 2, 1, 4, 1, 7, 0, 0 } },
    };
    struct mres r;
    struct mcon nb[2];
    u32 s, flow, e;
    for (s = 0; s < 2; s++) {
        long ex, dm, ds;
        const char *n_same = s ? "model_same_exit_b" : "model_same_exit_a";
        const char *n_spec = s ? "model_exit_is_first_full_run_b" : "model_exit_is_first_full_run_a";
        const char *n_rec = s ? "model_no_exit_while_recovering_b" : "model_no_exit_while_recovering_a";
        const char *n_asym = s ? "model_inputs_differ_b" : "model_inputs_differ_a";
        m_run(sc[s], &r);
        CHECK(n_same, r.exit_j[0] >= 0 && r.exit_j[0] == r.exit_j[1],
              "exit_j m=%ld s=%ld", r.exit_j[0], r.exit_j[1]);
        ex = m_expected_exit(sc[s], r.exit_j[0] > r.exit_j[1] ? r.exit_j[0] : r.exit_j[1]);
        CHECK(n_spec, ex >= 0 && r.exit_j[0] == ex && r.exit_j[1] == ex,
              "exit_j m=%ld s=%ld spec=%ld", r.exit_j[0], r.exit_j[1], ex);
        dm = m_last_dirty(0, r.exit_j[0] < 0 ? 0 : r.exit_j[0]);
        ds = m_last_dirty(1, r.exit_j[1] < 0 ? 0 : r.exit_j[1]);
        CHECK(n_rec, dm >= 0 && ds >= 0 && r.exit_j[0] > dm && r.exit_j[1] > ds,
              "exit m=%ld s=%ld last dirty m=%ld s=%ld", r.exit_j[0], r.exit_j[1], dm, ds);
        CHECK(n_asym, r.exit_t[0] != r.exit_t[1], "exit ticks m=%ld s=%ld", r.exit_t[0], r.exit_t[1]);
        printf("INFO model %c: exit pair %ld, ticks m=%ld s=%ld, last dirty m=%ld s=%ld\n",
               'a' + (int)s, r.exit_j[0], r.exit_t[0], r.exit_t[1], dm, ds);
    }
    /* N1 (documented residual, controller ruling): the slave's library
     * blocks in a recovery inside its LAST handshake call; the master still
     * exits (it holds every packet it needs) and goes silent while the
     * slave is recovering. Same exit exchange, but not a closed window. */
    m_run(sc[0], &r);
    nb[0] = sc[0][0];
    nb[1] = sc[0][1];
    nb[1].block_at = (u32)(r.exit_j[1] + (long)nb[1].q);
    nb[1].block_len = 200;
    m_run(nb, &r);
    CHECK("model_residual_window_n1_documented",
          r.exit_j[0] >= 0 && r.exit_j[0] == r.exit_j[1] && r.exit_t[0] < r.block_end[1],
          "exit_j m=%ld s=%ld master exit t=%ld slave block end=%ld",
          r.exit_j[0], r.exit_j[1], r.exit_t[0], r.block_end[1]);
    printf("INFO model n1: exit pair %ld, master exit t=%ld, slave blocked until %ld\n",
           r.exit_j[0], r.exit_t[0], r.block_end[1]);
    /* keepalive asymmetry: master 10, slave 7 keepalives */
    for (s = 3; s <= 4; s++) {
        e = m_end_barrier(s, 10, 7, &flow);
        CHECK(s == 3 ? "model_keepalive_asym_q3" : "model_keepalive_asym_q4",
              !flow && e == 10 + s, "exit=%lu flow=%lu", (unsigned long)e, (unsigned long)flow);
    }
    /* keepalive skip only at a long-op end: at a load barrier it is a desync */
    CHECK("model_keepalive_not_skipped_elsewhere",
          xb_barrier_pair(XB_SL_KEEPALIVE, 0x42, 7, 7, 0x42, 7, 6, 1) == XB_BP_FLOW, "%s", "FLOW expected");
}

/* XBOpenSession retry model: the fake library returns -426 after advancing
 * the VBL counter by `per_call` until call `arrive` (0 = never), then `final`. */
static u32 fo_vbl, fo_calls, fo_arrive, fo_per;
static s32 fo_final, fo_first_err;
static s32 fake_open(void)
{
    fo_calls++;
    fo_vbl += fo_per;
    if (fo_calls > 1000u)             /* a retry loop without a call cap would hang here */
        return 0;
    if (fo_first_err)
        return fo_first_err;
    if (fo_arrive && fo_calls >= fo_arrive)
        return fo_final;
    return -426;
}
/* the same loop as glue/lockstep.c xb_session_start (test_open_retry_wiring) */
static s32 run_open(u32 arrive, u32 per, s32 first_err, u32 *tries)
{
    u32 t0;
    s32 err;
    fo_vbl = 1000; fo_calls = 0; fo_arrive = arrive; fo_per = per; fo_final = 0; fo_first_err = first_err;
    t0 = fo_vbl;
    *tries = 0;
    do {
        err = fake_open();
        (*tries)++;
    } while (xb_open_again(err, fo_vbl - t0, *tries));
    return err;
}

int main(void)
{
    static const u32 tail[] = { 1, 2, 3, 4, 5, 6, 7, 8 };
    static u32 busy[8000];
    u32 i, r, t;
    unsigned long p;
    struct xb_notick w;

    /* 1. quiet: last arrival at tick 8, quiet 12 -> QUIET at tick 20 */
    r = run_drain(50, tail, 8, 12, 7200, 1000, 0, &t, &p);
    CHECK("quiet_after_tail", r == XB_DR_QUIET && t == 20, "r=%lu t=%lu", (unsigned long)r, (unsigned long)t);

    /* 1b. POST-load drain (3DD r8) on an already quiet line: costs exactly
     *     the quiet period, then QUIET */
    r = run_drain(50, tail, 0, 12, 7200, 1000, 0, &t, &p);
    CHECK("post_drain_quiet_line", r == XB_DR_QUIET && t == 12, "r=%lu t=%lu", (unsigned long)r, (unsigned long)t);

    /* 2. item 5: bytes every tick for longer than the budget while ticks
     *    flow -> BUDGET (proceed), never NOTICK */
    for (i = 0; i < 8000; i++)
        busy[i] = i + 1;
    r = run_drain(50, busy, 8000, 12, 7200, 1000, 0, &t, &p);
    CHECK("busy_line_proceeds", r == XB_DR_BUDGET && t == 7200, "r=%lu t=%lu", (unsigned long)r, (unsigned long)t);

    /* 3. item 6: ticks every 900 polls, total polls far above max 1000 ->
     *    must not report NOTICK (counter resets on every tick) */
    r = run_drain(900, tail, 8, 12, 7200, 1000, 0, &t, &p);
    CHECK("slow_ticks_no_false_halt", r == XB_DR_QUIET && p > 1000, "r=%lu p=%lu", (unsigned long)r, p);

    /* 4. ticks stopped -> NOTICK after exactly max_polls polls */
    r = run_drain(0, tail, 0, 12, 7200, 1000, 0, &t, &p);
    CHECK("no_ticks_halts", r == XB_DR_NOTICK && p == 1000, "r=%lu p=%lu", (unsigned long)r, p);

    /* 5. full ring freezes the write index: never QUIET -> BUDGET */
    r = run_drain(50, tail, 8, 12, 7200, 1000, 1, &t, &p);
    CHECK("full_ring_not_quiet", r == XB_DR_BUDGET, "r=%lu t=%lu", (unsigned long)r, (unsigned long)t);

    /* 6. item 7: barrier watchdog -- 64 exchange calls per tick for 100000
     *    calls never trips a 128-poll bound; no ticks trips it at 128 */
    xb_notick_init(&w, 0);
    r = 0;
    for (p = 1, t = 0; p <= 100000 && !r; p++) {
        if (p % 64 == 0)
            t++;
        r = xb_notick_step(&w, t, 128);
    }
    CHECK("barrier_64_per_tick_ok", r == 0, "tripped at %lu", p);
    xb_notick_init(&w, 0);
    for (p = 1, r = 0; p <= 1000 && !r; p++)
        r = xb_notick_step(&w, 0, 128);
    CHECK("barrier_no_tick_trips", r == 1 && p - 1 == 128, "r=%lu p=%lu", (unsigned long)r, p - 1);

    /* 7. BUG-G F1: the drain budget is the tail bound 8 x (RTT + 2) ticks,
     *    not 7200: a busy line (peer in recovery, resending) exits there */
    r = run_drain(50, busy, 8000, xb_drain_quiet(10), xb_drain_budget(10), 1000, 0, &t, &p);
    CHECK("busy_line_exits_at_tail_bound", r == XB_DR_BUDGET && t == 96 && xb_drain_budget(10) == 96,
          "r=%lu t=%lu budget=%lu", (unsigned long)r, (unsigned long)t, (unsigned long)xb_drain_budget(10));
    /* 8. quiet line unchanged under the new budget */
    r = run_drain(50, tail, 8, xb_drain_quiet(10), xb_drain_budget(10), 1000, 0, &t, &p);
    CHECK("quiet_line_unchanged", r == XB_DR_QUIET && t == 20, "r=%lu t=%lu", (unsigned long)r, (unsigned long)t);

    /* 9. bugG-review item 1: hangup guard decision */
    {
        const u32 net = 2, exc = 0xD6000109UL, stall = 0xD6000001UL;
        CHECK("hu_exception_aligned_sp", xb_hangup_decision(net, 1, 0, exc, 0) == XB_HU_EXC, "%s", "got wrong code");
        CHECK("hu_exception_unaligned_sp", xb_hangup_decision(net, 1, 0, 0xD6000104UL, 0) == XB_HU_EXC, "%s", "got wrong code");
        CHECK("hu_second_fault", xb_hangup_decision(net, 1, 0, stall, 0xD600010AUL) == XB_HU_EXC, "%s", "got wrong code");
        CHECK("hu_inside_lib", xb_hangup_decision(net, 1, 2, stall, 0) == XB_HU_INLIB, "%s", "got wrong code");
        CHECK("hu_no_session", xb_hangup_decision(0, 1, 0, stall, 0) == XB_HU_NOSESS, "%s", "got wrong code");
        CHECK("hu_no_info", xb_hangup_decision(net, 0, 0, stall, 0) == XB_HU_NOSESS, "%s", "got wrong code");
        CHECK("hu_normal_sends", xb_hangup_decision(net, 1, 0, 0xFFFFFE56UL, 0) == XB_HU_SENT, "%s", "got wrong code");
    }

    /* 9b. D3: the quit's close/hangup never run masked */
    CHECK("quit_unmasked_caller_kept", xb_quit_level(0, 1) == 0 && xb_quit_level(0, 0) == 0 &&
          xb_quit_level(14, 0) == 14, "%s", "unmasked caller level changed");
    CHECK("quit_masked_uses_unmask_level", xb_quit_level(15, 1) == 1 && xb_quit_level(15, 14) == 14,
          "%s", "masked caller not lowered to load_unmask_level");
    CHECK("quit_masked_no_level_halts", xb_quit_level(15, 0) == XB_QL_HALT &&
          xb_quit_level(15, 15) == XB_QL_HALT, "%s", "masked quit would run masked");

    /* 10. BUG-H both-clean entry and keepalive liveness */
    {
        struct xb_clean c;
        u32 k, got = 0, at = 0;
        static const u8 m_ok[] = { 1, 1, 0, 1, 1 }, s_ok[] = { 1, 0, 1, 1, 1 };
        c.run = 0;
        for (k = 0; k < 5 && !got; k++)
            if (xb_clean_step(&c, m_ok[k], s_ok[k], XB_CLEAN_RUN)) { got = 1; at = k; }
        CHECK("clean_needs_consecutive_pairs", got && at == 4, "got=%lu at=%lu", (unsigned long)got, (unsigned long)at);
        CHECK("clean_local_dirty_on_new_badpkt", !xb_local_clean(7, 7, 3, 3, 5, 4), "%s", "dirty expected");
        CHECK("clean_local_dirty_on_error_callback", !xb_local_clean(8, 7, 3, 3, 4, 4), "%s", "dirty expected");
        CHECK("clean_local_ok", xb_local_clean(7, 7, 3, 3, 4, 4), "%s", "clean expected");
        CHECK("ka_limit_rtt4", xb_ka_limit(4) == 168, "%lu", (unsigned long)xb_ka_limit(4));
        CHECK("longop_limit_uses_keepalive", xb_longop_limit(1, 168, 25000) == 168, "%s", "ka bound expected");
        CHECK("longop_limit_without_keepalive", xb_longop_limit(0, 168, 25000) == 25000, "%s", "long bound expected");
        CHECK("longop_never_raises", xb_longop_limit(1, 168, 100) == 100, "%s", "R27");
        CHECK("recovery_not_suspending_with_ka", !xb_recovery_suspends(1, 1, 1), "%s", "must not suspend");
        CHECK("recovery_suspends_otherwise", xb_recovery_suspends(1, 0, 0), "%s", "must suspend");
    }

    /* 10b. boot gap: XBOpenSession retried on -426, bounded */
    {
        u32 t;
        s32 e;
        e = run_open(1, 30, 0, &t);
        CHECK("open_first_call_ok", e == 0 && t == 1, "e=%ld t=%lu", (long)e, (unsigned long)t);
        e = run_open(3, 1920, 0, &t);   /* peer opens 2 windows (~64 s) later */
        CHECK("open_retry_until_peer", e == 0 && t == 3, "e=%ld t=%lu", (long)e, (unsigned long)t);
        e = run_open(0, 1920, 0, &t);   /* peer never arrives: give up after 2 min */
        CHECK("open_peer_never_gives_up", e == -426 && t == 4 && fo_vbl - 1000 >= XB_OPEN_RETRY_VBLS,
              "e=%ld t=%lu vbl=%lu", (long)e, (unsigned long)t, (unsigned long)(fo_vbl - 1000));
        e = run_open(0, 0, 0, &t);      /* VBL counter frozen: bounded by calls, no hang */
        CHECK("open_no_hang_without_vbl", e == -426 && t == XB_OPEN_RETRY_CALLS,
              "e=%ld t=%lu", (long)e, (unsigned long)t);
        e = run_open(0, 1920, -601, &t); /* any other error: no retry */
        CHECK("open_other_error_not_retried", e == -601 && t == 1, "e=%ld t=%lu", (long)e, (unsigned long)t);
        e = run_open(4, 1920, 0, &t);   /* arrives in the 4th window (just inside 2 min) */
        CHECK("open_retry_last_window", e == 0 && t == 4, "e=%ld t=%lu", (long)e, (unsigned long)t);
    }

    /* 11. bugH-rereview-1 item 4: two-console wall-clock model */
    model_tests();

    return fails ? 1 : 0;
}
