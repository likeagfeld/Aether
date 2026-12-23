/*
 * rematch_test.c -- host checks of wc2_rematch.h (Task 6, pure part): the
 * Rematch / Quit choice exchange, its verdict, the step-counted timeout, the
 * pre-rematch receive flush with the stale PLAYER_LEFT purge, the status
 * line and the native dialog record.
 *
 * Transport model (MODELED, not the glue): XBExchangeGameData returns, at
 * exchange n, the pair of packets BOTH consoles sent at exchange n - q, and
 * both consoles see the same pair at the same n (the library manual, relayed through
 * glue/lockstep.c and wc2_net.h). For n < q the pair is the tail of the
 * barrier that opened the phase (xb_long_op_end, kind 'M' 0x4D, info = the
 * phase ordinal) on both. m = DIAL's packet, s = WAIT's (xb_g.m / xb_g.s).
 *
 * The two consoles run DIFFERENT numbers of local frames per exchange and
 * press at different local frames: only the exchanged pairs may decide.
 *
 * Constants measured from the original images (2.BIN dialog 21 record
 * 0x00216308, string id 0x1EE "Z Help", result ids 0x2C/0x2D/0x2E) are
 * hard-coded HERE, not taken from the header, so a wrong header constant
 * goes RED. tests/test_wc2_rematch.py re-derives them from the bytes.
 *
 * Output: PASS/FAIL <name> lines, STAT lines, RESULT PASS/FAIL.
 * usage: rematch_test all
 */
#include <stdio.h>
#include <string.h>
#include "wc2_rematch.h"

static int fails;
static unsigned long npass;
#define CHECK(name, cond) do { if (cond) { printf("PASS %s\n", name); npass++; } \
                               else { printf("FAIL %s\n", name); fails++; } } while (0)

/* measured (see header comment); independent of wc2_rematch.h */
#define M_K_LONG_END    0x4Du       /* glue lockstep.h XB_K_LONG_END */
#define M_K_FRAME       0x46u       /* glue lockstep.h XB_K_FRAME (not barrier-class) */
#define M_ID_DONE       0x2Cu       /* dialog 20 "Restart Mission" */
#define M_ID_REMATCH    0x2Du       /* dialog 21 button 1 ("Surrender") */
#define M_ID_QUIT       0x2Eu       /* dialog 21 button 2 ("Quit To Main Menu") */
#define M_STR_ZHELP     0x1EEu
#define M_PLAYER_LEFT   0x10u
#define M_TIMEOUT       900u        /* 30 s at 30 exchanges/s (design) */

static unsigned rng_s = 0x6D2B79F5u;
static unsigned rnd(void)
{
    rng_s ^= rng_s << 13; rng_s ^= rng_s >> 17; rng_s ^= rng_s << 5;
    return rng_s;
}

/* ------------------------------------------------------------ pair model */
#define MAXQ    9
#define MAXX    2000          /* exchanges per run (> timeout + q) */
#define NPRESS  3

struct press { unsigned long frame; unsigned long choice; };

struct console {
    struct wc2rm st;
    unsigned long frames_per_x;     /* local frames between two exchanges */
    unsigned long frame;            /* local frame counter */
    struct press p[NPRESS];
    int np;
    int decided_at;                 /* exchange index of the decision, -1 */
    u32 err;
};

struct pk { u32 kind, info, data; };

struct run {
    struct console c[2];            /* [0] DIAL, [1] WAIT */
    unsigned long q, ord;
    struct pk sent[2][MAXX];
    int nx;
};

static void con_init(struct console *c, u32 role, unsigned long fpx)
{
    memset(c, 0, sizeof *c);
    wc2rm_init(&c->st, role);
    c->frames_per_x = fpx;
    c->decided_at = -1;
}

static void con_press(struct console *c, unsigned long frame, unsigned long choice)
{
    c->p[c->np].frame = frame;
    c->p[c->np].choice = choice;
    c->np++;
}

/* local frames before exchange: presses that fall due are offered */
static void con_frames(struct console *c)
{
    unsigned long k;
    int i;
    for (k = 0; k < c->frames_per_x; k++) {
        for (i = 0; i < c->np; i++)
            if (c->p[i].frame == c->frame)
                wc2rm_on_local(&c->st, c->p[i].choice);
        wc2rm_on_frame(&c->st);
        c->frame++;
    }
}

/* Runs until both decided or MAXX. Both consoles exchange in rendezvous
 * (one XBExchangeGameData each per index), so a console that has decided
 * stops; the other must have decided at the same index. */
static void run_go(struct run *r)
{
    int n, i;
    for (n = 0; n < MAXX; n++) {
        int live = 0;
        for (i = 0; i < 2; i++)
            if (r->c[i].decided_at < 0 && !r->c[i].err)
                live++;
        if (live == 0)
            break;
        for (i = 0; i < 2; i++) {
            struct console *c = &r->c[i];
            if (c->decided_at >= 0 || c->err) {
                r->sent[i][n].kind = 0xEEu;   /* a console that left: never matches */
                r->sent[i][n].info = 0;
                r->sent[i][n].data = 0;
                continue;
            }
            con_frames(c);
            r->sent[i][n].kind = WC2RM_K_CHOICE;
            r->sent[i][n].info = r->ord;
            r->sent[i][n].data = wc2rm_out_data(&c->st);
        }
        for (i = 0; i < 2; i++) {
            struct console *c = &r->c[i];
            u32 mk, sk, mi, si, md, sd;
            if (c->decided_at >= 0 || c->err)
                continue;
            if ((unsigned long)n < r->q) {
                mk = sk = M_K_LONG_END; mi = si = r->ord; md = sd = 0;
            } else {
                mk = r->sent[0][n - r->q].kind; mi = r->sent[0][n - r->q].info;
                md = r->sent[0][n - r->q].data;
                sk = r->sent[1][n - r->q].kind; si = r->sent[1][n - r->q].info;
                sd = r->sent[1][n - r->q].data;
            }
            c->err = wc2rm_on_pair(&c->st, mk, sk, mi, si, r->ord, 1u, md, sd);
            if (!c->err && c->st.verdict != WC2RM_V_PENDING)
                c->decided_at = n;
        }
    }
    r->nx = n;
}

static void run_init(struct run *r, unsigned long q, unsigned long fd, unsigned long fw)
{
    memset(r, 0, sizeof *r);
    r->q = q;
    r->ord = 0x37;
    con_init(&r->c[0], WC2RM_ROLE_DIAL, fd);
    con_init(&r->c[1], WC2RM_ROLE_WAIT, fw);
}

/* Oracle, from the SENT streams only: first counted index where a QUIT is
 * present, or both REMATCH, or the counted total reaches the timeout. */
static void oracle(const struct run *r, u32 *v, u32 *step)
{
    unsigned long n;
    u32 counted = 0;
    for (n = r->q; n < MAXX; n++) {
        u32 a = (r->sent[0][n - r->q].data >> 16) & 0xFFu;
        u32 b = (r->sent[1][n - r->q].data >> 16) & 0xFFu;
        counted++;
        if (a == WC2RM_C_QUIT || b == WC2RM_C_QUIT) { *v = WC2RM_V_QUIT; *step = counted; return; }
        if (a == WC2RM_C_REMATCH && b == WC2RM_C_REMATCH) { *v = WC2RM_V_REMATCH; *step = counted; return; }
        if (counted >= M_TIMEOUT) { *v = WC2RM_V_QUIT; *step = counted; return; }
    }
    *v = 0xFF; *step = 0;
}

static int same_outcome(const struct run *r)
{
    const struct wc2rm *a = &r->c[0].st, *b = &r->c[1].st;
    return !r->c[0].err && !r->c[1].err &&
           a->verdict != WC2RM_V_PENDING &&
           a->verdict == b->verdict && a->reason == b->reason &&
           a->verdict_step == b->verdict_step &&
           r->c[0].decided_at == r->c[1].decided_at &&
           wc2rm_verdict_hash(a) == wc2rm_verdict_hash(b) &&
           wc2rm_verdict_check(a) == wc2rm_verdict_check(b);
}

/* ------------------------------------------------------------- checks */
static void t_scenarios(void)
{
    struct run r;
    u32 v, s;

    /* 1. different local choices at different local times */
    run_init(&r, 4, 1, 3);
    con_press(&r.c[0], 5, WC2RM_C_REMATCH);
    con_press(&r.c[1], 30, WC2RM_C_QUIT);
    run_go(&r);
    oracle(&r, &v, &s);
    CHECK("choice.diff_local", same_outcome(&r) && r.c[0].st.verdict == WC2RM_V_QUIT &&
          r.c[0].st.reason == WC2RM_R_QUIT_WAIT && r.c[0].st.verdict_step == s);
    /* and the mirror: DIAL quits, WAIT wants a rematch */
    run_init(&r, 3, 2, 1);
    con_press(&r.c[0], 40, WC2RM_C_QUIT);
    con_press(&r.c[1], 2, WC2RM_C_REMATCH);
    run_go(&r);
    oracle(&r, &v, &s);
    CHECK("choice.diff_local_mirror", same_outcome(&r) && r.c[1].st.verdict == WC2RM_V_QUIT &&
          r.c[1].st.reason == WC2RM_R_QUIT_DIAL && r.c[1].st.verdict_step == s);

    /* 2. both rematch, at different times: decided at the later arrival */
    run_init(&r, 5, 1, 2);
    con_press(&r.c[0], 7, WC2RM_C_REMATCH);
    con_press(&r.c[1], 100, WC2RM_C_REMATCH);
    run_go(&r);
    oracle(&r, &v, &s);
    CHECK("rematch.both", same_outcome(&r) && r.c[0].st.verdict == WC2RM_V_REMATCH &&
          r.c[0].st.reason == WC2RM_R_BOTH_REMATCH && v == WC2RM_V_REMATCH &&
          r.c[0].st.verdict_step == s);
    /* the later press is WAIT's local frame 100 = its exchange 50; it is
     * counted q exchanges later, counted index = 50 + 1 */
    CHECK("rematch.later_arrival", r.c[0].st.verdict_step == 51u && r.c[0].decided_at == 55);

    /* 3. nobody answers: quit at exactly the timeout, both */
    run_init(&r, 6, 1, 1);
    run_go(&r);
    CHECK("timeout.exact", same_outcome(&r) && r.c[0].st.verdict == WC2RM_V_QUIT &&
          r.c[0].st.reason == WC2RM_R_TIMEOUT && r.c[0].st.verdict_step == M_TIMEOUT &&
          r.c[0].decided_at == (int)(M_TIMEOUT + 6u - 1u));
    /* one answers rematch, the other never does: still the timeout */
    run_init(&r, 2, 1, 1);
    con_press(&r.c[0], 3, WC2RM_C_REMATCH);
    run_go(&r);
    CHECK("timeout.one_answer", same_outcome(&r) && r.c[1].st.verdict == WC2RM_V_QUIT &&
          r.c[1].st.reason == WC2RM_R_TIMEOUT && r.c[1].st.verdict_step == M_TIMEOUT);
    /* a choice landing on the timeout pair itself wins over the timeout */
    run_init(&r, 1, 1, 1);
    con_press(&r.c[1], M_TIMEOUT - 1u, WC2RM_C_REMATCH);
    con_press(&r.c[0], 0, WC2RM_C_REMATCH);
    run_go(&r);
    CHECK("timeout.choice_on_last_step", same_outcome(&r) && r.c[0].st.verdict == WC2RM_V_REMATCH &&
          r.c[0].st.verdict_step == M_TIMEOUT);

    /* 4. sticky: rematch then quit -> rematch stays */
    run_init(&r, 2, 1, 1);
    con_press(&r.c[0], 1, WC2RM_C_REMATCH);
    con_press(&r.c[0], 4, WC2RM_C_QUIT);
    con_press(&r.c[1], 20, WC2RM_C_REMATCH);
    run_go(&r);
    CHECK("sticky.first_wins", same_outcome(&r) && r.c[0].st.verdict == WC2RM_V_REMATCH);

    /* 5. steps, not time: very different local frame rates, same verdict
     * and the same counted step as at equal rates */
    {
        struct run r2;
        run_init(&r, 3, 1, 1);
        run_go(&r);
        run_init(&r2, 3, 1, 7);
        run_go(&r2);
        CHECK("steps.not_frames", same_outcome(&r2) &&
              r2.c[1].st.verdict_step == r.c[1].st.verdict_step &&
              r2.c[1].st.frames != r2.c[0].st.frames &&
              r2.c[1].st.frames > M_TIMEOUT && r2.c[0].decided_at == r.c[0].decided_at);
    }
    {
        struct wc2rm st;
        unsigned long i;
        wc2rm_init(&st, WC2RM_ROLE_DIAL);
        for (i = 0; i < 100000ul; i++)
            wc2rm_on_frame(&st);
        CHECK("steps.frames_never_decide", st.verdict == WC2RM_V_PENDING && st.counted == 0);
    }
}

static void t_random(void)
{
    unsigned long t, ok = 0, bad = 0;
    static struct run r;
    for (t = 0; t < 3000ul; t++) {
        u32 v, s;
        int i, k;
        run_init(&r, 1 + rnd() % 8u, 1 + rnd() % 4u, 1 + rnd() % 4u);
        for (i = 0; i < 2; i++)
            for (k = rnd() % 3u; k > 0; k--)
                con_press(&r.c[i], rnd() % 2400u, 1 + rnd() % 2u);
        run_go(&r);
        oracle(&r, &v, &s);
        if (same_outcome(&r) && r.c[0].st.verdict == v && r.c[0].st.verdict_step == s)
            ok++;
        else
            bad++;
    }
    printf("STAT trials=%lu ok=%lu bad=%lu\n", ok + bad, ok, bad);
    CHECK("lockstep.same_step", bad == 0);
}

static void t_decide(void)
{
    u32 a, b, ok = 1;
    for (a = 0; a < 3u; a++)
        for (b = 0; b < 3u; b++) {
            u32 x = wc2rm_decide(a, b, 1);
            u32 want = (a == WC2RM_C_QUIT || b == WC2RM_C_QUIT) ? WC2RM_V_QUIT
                     : (a == WC2RM_C_REMATCH && b == WC2RM_C_REMATCH) ? WC2RM_V_REMATCH
                     : WC2RM_V_PENDING;
            if ((x & 0xFFu) != want)
                ok = 0;
        }
    CHECK("decide.table", ok);
    CHECK("decide.quit_both_reason", (wc2rm_decide(2, 2, 1) >> 8) == WC2RM_R_QUIT_BOTH);
    CHECK("decide.timeout_at", (wc2rm_decide(0, 1, M_TIMEOUT) & 0xFFu) == WC2RM_V_QUIT &&
          (wc2rm_decide(0, 1, M_TIMEOUT) >> 8) == WC2RM_R_TIMEOUT &&
          (wc2rm_decide(0, 1, M_TIMEOUT - 1u) & 0xFFu) == WC2RM_V_PENDING);
}

static void t_classify(void)
{
    struct wc2rm st;
    u32 ch = WC2RM_K_CHOICE, d_none;

    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    d_none = wc2rm_out_data(&st);
    CHECK("classify.mixed_flow",
          wc2rm_on_pair(&st, ch, M_K_LONG_END, 5, 5, 5, 1, d_none, 0) == WC2RM_E_FLOW &&
          wc2rm_on_pair(&st, M_K_LONG_END, ch, 5, 5, 5, 1, 0, d_none) == WC2RM_E_FLOW);
    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    CHECK("classify.skip_not_counted",
          wc2rm_on_pair(&st, M_K_LONG_END, M_K_LONG_END, 5, 5, 5, 1, 0, 0) == 0 &&
          st.counted == 0 && st.skipped == 1);
    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    CHECK("classify.frame_tail_flow",
          wc2rm_on_pair(&st, M_K_FRAME, M_K_FRAME, 5, 5, 5, 0, 0, 0) == WC2RM_E_FLOW);
    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    CHECK("classify.ord_mismatch",
          wc2rm_on_pair(&st, ch, ch, 4, 5, 5, 1, d_none, d_none) == WC2RM_E_FLOW &&
          wc2rm_on_pair(&st, M_K_LONG_END, M_K_LONG_END, 4, 4, 5, 1, 0, 0) == WC2RM_E_FLOW);
    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    CHECK("classify.choice_counted",
          wc2rm_on_pair(&st, ch, ch, 5, 5, 5, 1, d_none, d_none) == 0 && st.counted == 1);
    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    CHECK("format.bad_magic",
          wc2rm_on_pair(&st, ch, ch, 5, 5, 5, 1, 0x41010000UL, d_none) == WC2RM_E_FORMAT);
    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    CHECK("format.bad_choice",
          wc2rm_on_pair(&st, ch, ch, 5, 5, 5, 1, d_none, 0x52030000UL) == WC2RM_E_FORMAT);
    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    CHECK("format.reserved",
          wc2rm_on_pair(&st, ch, ch, 5, 5, 5, 1, d_none | 0x1UL, d_none) == WC2RM_E_FORMAT);
    /* the packet carries exactly the latched choice */
    wc2rm_init(&st, WC2RM_ROLE_DIAL);
    wc2rm_on_local(&st, WC2RM_C_QUIT);
    CHECK("format.out_data", wc2rm_out_data(&st) == 0x52020000UL && d_none == 0x52000000UL);
}

static void t_sticky_verdict(void)
{
    struct wc2rm st;
    u32 ch = WC2RM_K_CHOICE, r = 0x52010000UL, q = 0x52020000UL;
    wc2rm_init(&st, WC2RM_ROLE_DIAL);
    wc2rm_on_local(&st, WC2RM_C_REMATCH);
    wc2rm_on_pair(&st, ch, ch, 1, 1, 1, 1, r, r);
    wc2rm_on_pair(&st, ch, ch, 1, 1, 1, 1, q, q);
    CHECK("verdict.sticky_after", st.verdict == WC2RM_V_REMATCH && st.verdict_step == 1);
    CHECK("sticky.local_after_verdict", wc2rm_on_local(&st, WC2RM_C_QUIT) == 0 &&
          wc2rm_out_data(&st) == r);
    wc2rm_init(&st, WC2RM_ROLE_DIAL);
    CHECK("local.none_not_latched", wc2rm_on_local(&st, WC2RM_C_NONE) == 0 &&
          wc2rm_on_local(&st, 7) == 0 && st.local == WC2RM_C_NONE &&
          wc2rm_on_local(&st, WC2RM_C_QUIT) == 1 && wc2rm_on_local(&st, WC2RM_C_REMATCH) == 0 &&
          st.local == WC2RM_C_QUIT);
    /* the peer seen on the status line: DIAL's peer is WAIT's packet */
    wc2rm_init(&st, WC2RM_ROLE_DIAL);
    wc2rm_on_pair(&st, ch, ch, 1, 1, 1, 1, 0x52000000UL, r);
    CHECK("peer.dial_sees_wait", st.peer == WC2RM_C_REMATCH);
    wc2rm_init(&st, WC2RM_ROLE_WAIT);
    wc2rm_on_pair(&st, ch, ch, 1, 1, 1, 1, r, 0x52000000UL);
    CHECK("peer.wait_sees_dial", st.peer == WC2RM_C_REMATCH);
}

static void t_hash(void)
{
    struct wc2rm a, b;
    wc2rm_init(&a, 1); wc2rm_init(&b, 1);
    a.verdict = b.verdict = WC2RM_V_REMATCH; a.reason = b.reason = WC2RM_R_BOTH_REMATCH;
    a.verdict_step = 10; b.verdict_step = 11;
    CHECK("hash.step_in_check", wc2rm_verdict_check(&a) != wc2rm_verdict_check(&b));
    b.verdict_step = 10; b.verdict = WC2RM_V_QUIT; b.reason = WC2RM_R_QUIT_DIAL;
    CHECK("hash.verdict_in_hash", wc2rm_verdict_hash(&a) != wc2rm_verdict_hash(&b) &&
          (wc2rm_verdict_hash(&a) >> 16) == 0x524Du);
}

/* ------------------------------------------------------------- purge */
static void feed_msg(struct wc2_net *n, u32 type, u32 seq, u32 len)
{
    u32 i;
    u8 m[16];
    memset(m, 0, sizeof m);
    m[0] = (u8)len; m[1] = 1; m[2] = 1; m[3] = (u8)seq; m[6] = (u8)type; m[7] = 0x5A;
    for (i = 8; i < len; i++)
        m[i] = (u8)(i * 3u);
    for (i = 0; i < len; i++)
        wc2_net_rx_byte(n, m[i]);
}

static void t_purge(void)
{
    static struct wc2_net n;
    struct wc2rm_purge p;
    u8 out[WC2_NET_MSG_MAX];
    u32 i;

    /* a stale PLAYER_LEFT whole in RX, and one half-assembled */
    wc2_net_setup(&n, WC2_ROLE_DIAL);
    feed_msg(&n, M_PLAYER_LEFT, 9, 8);
    feed_msg(&n, 0x1Bu, 10, 12);
    wc2_net_rx_byte(&n, 8); wc2_net_rx_byte(&n, 1); wc2_net_rx_byte(&n, 1);   /* 3 of 8 */
    wc2rm_purge_init(&p);
    wc2rm_rematch_flush(&n, &p);
    CHECK("flush.rx_empty", wc2rm_read(&n, &p, out) == 0);
    /* the rest of the half message: completed and discarded */
    wc2_net_rx_byte(&n, 0x0B); wc2_net_rx_byte(&n, 0); wc2_net_rx_byte(&n, 0);
    wc2_net_rx_byte(&n, M_PLAYER_LEFT); wc2_net_rx_byte(&n, 0);
    CHECK("flush.partial_dropped", wc2rm_read(&n, &p, out) == 0);
    /* a stale PLAYER_LEFT arriving after the flush, while armed: dropped */
    feed_msg(&n, M_PLAYER_LEFT, 11, 8);
    CHECK("purge.after_flush", wc2rm_read(&n, &p, out) == 0 && p.dropped >= 1);
    /* the new session's first message is delivered and disarms */
    feed_msg(&n, 0x00u, 0, 8);
    CHECK("purge.other_delivered", wc2rm_read(&n, &p, out) == 1 && out[6] == 0x00 &&
          out[0] == 8 && p.armed == 0);
    /* a real PLAYER_LEFT later in the new session is delivered */
    feed_msg(&n, M_PLAYER_LEFT, 1, 8);
    CHECK("purge.after_disarm", wc2rm_read(&n, &p, out) == 1 && out[6] == M_PLAYER_LEFT);
    /* type byte is +6, not +7: a msg with 0x10 only at +7 is delivered */
    wc2_net_setup(&n, WC2_ROLE_DIAL);
    wc2rm_purge_init(&p);
    wc2rm_rematch_flush(&n, &p);
    {
        u8 m[8] = { 8, 1, 1, 3, 0, 0, 0x1C, M_PLAYER_LEFT };
        for (i = 0; i < 8; i++)
            wc2_net_rx_byte(&n, m[i]);
    }
    CHECK("purge.type_offset", wc2rm_read(&n, &p, out) == 1 && out[7] == M_PLAYER_LEFT);
    /* several stale 0x10 in a row, then data: all 0x10 dropped */
    wc2_net_setup(&n, WC2_ROLE_WAIT);
    wc2rm_purge_init(&p);
    wc2rm_rematch_flush(&n, &p);
    feed_msg(&n, M_PLAYER_LEFT, 1, 8);
    feed_msg(&n, M_PLAYER_LEFT, 2, 8);
    feed_msg(&n, 0x1Fu, 3, 16);
    CHECK("purge.run_of_stale", wc2rm_read(&n, &p, out) == 1 && out[6] == 0x1F && p.dropped == 2);
    /* not armed: nothing is filtered */
    wc2_net_setup(&n, WC2_ROLE_WAIT);
    wc2rm_purge_init(&p);
    feed_msg(&n, M_PLAYER_LEFT, 1, 8);
    CHECK("purge.unarmed_passes", wc2rm_read(&n, &p, out) == 1 && out[6] == M_PLAYER_LEFT);

    /* Task 6b: the in-place head purge (the observer's `read` member, run
     * before the shim's own wc2_net_read): stale 0x10 heads are consumed in
     * the ring, the first other message is left for the reader and disarms */
    wc2_net_setup(&n, WC2_ROLE_DIAL);
    wc2rm_purge_init(&p);
    wc2rm_rematch_flush(&n, &p);
    CHECK("head.empty_keeps_armed", wc2rm_purge_head(&n, &p) == 0 && p.armed == 1);
    feed_msg(&n, M_PLAYER_LEFT, 4, 8);
    feed_msg(&n, M_PLAYER_LEFT, 5, 12);
    CHECK("head.drops_stale", wc2rm_purge_head(&n, &p) == 2 && p.dropped == 2 && p.armed == 1 &&
          wc2_net_read(&n, out) == 0);
    feed_msg(&n, 0x1Bu, 6, 12);
    feed_msg(&n, M_PLAYER_LEFT, 7, 8);
    CHECK("head.other_kept", wc2rm_purge_head(&n, &p) == 0 && p.armed == 0 &&
          wc2_net_read(&n, out) == 1 && out[6] == 0x1B && out[0] == 12);
    CHECK("head.after_disarm", wc2rm_purge_head(&n, &p) == 0 &&
          wc2_net_read(&n, out) == 1 && out[6] == M_PLAYER_LEFT);
    /* the type byte is +6: 0x10 only at +7 is kept (and disarms) */
    wc2_net_setup(&n, WC2_ROLE_WAIT);
    wc2rm_purge_init(&p);
    wc2rm_rematch_flush(&n, &p);
    {
        u8 m[8] = { 8, 1, 1, 3, 0, 0, 0x1C, M_PLAYER_LEFT };
        for (i = 0; i < 8; i++)
            wc2_net_rx_byte(&n, m[i]);
    }
    CHECK("head.type_offset", wc2rm_purge_head(&n, &p) == 0 && wc2_net_read(&n, out) == 1 &&
          out[7] == M_PLAYER_LEFT);
    /* not armed: nothing is consumed */
    wc2_net_setup(&n, WC2_ROLE_WAIT);
    wc2rm_purge_init(&p);
    feed_msg(&n, M_PLAYER_LEFT, 1, 8);
    CHECK("head.unarmed_passes", wc2rm_purge_head(&n, &p) == 0 && wc2_net_read(&n, out) == 1 &&
          out[6] == M_PLAYER_LEFT);
}

/* ------------------------------------------------------------- display */
static void t_display(void)
{
    struct wc2rm st;
    u8 buf[WC2RM_STATUS_LEN + 1];
    u32 len;

    wc2rm_init(&st, WC2RM_ROLE_DIAL);
    CHECK("secs.full", wc2rm_secs_left(&st) == 30u);
    st.counted = 1;   CHECK("secs.ceil_top", wc2rm_secs_left(&st) == 30u);
    st.counted = 30;  CHECK("secs.boundary", wc2rm_secs_left(&st) == 29u);
    st.counted = 899; CHECK("secs.ceil_last", wc2rm_secs_left(&st) == 1u);
    st.counted = 900; CHECK("secs.zero", wc2rm_secs_left(&st) == 0u);
    st.counted = 5000; CHECK("secs.past", wc2rm_secs_left(&st) == 0u);

    wc2rm_init(&st, WC2RM_ROLE_DIAL);
    memset(buf, 0xAA, sizeof buf);
    len = wc2rm_status_text(&st, buf);
    CHECK("status.waiting", len == WC2RM_STATUS_LEN &&
          strcmp((char *)buf, "Opponent chose: -        Time left: 30") == 0);
    st.peer = WC2RM_C_REMATCH; st.counted = 155;
    wc2rm_status_text(&st, buf);
    CHECK("status.rematch", strcmp((char *)buf, "Opponent chose: REMATCH  Time left: 25") == 0);
    st.peer = WC2RM_C_QUIT; st.counted = 891;
    wc2rm_status_text(&st, buf);
    CHECK("status.quit", strcmp((char *)buf, "Opponent chose: QUIT     Time left:  1") == 0);
    CHECK("status.len38", WC2RM_STATUS_LEN == 38u);
}

/* ------------------------------------------------------------- dialog */
static void t_dialog(void)
{
    u32 rec[WC2RM_DLG_WORDS];
    /* expected: 2.BIN dialog 21 (0x00216308) with the strings replaced,
     * the buttons' result ids kept, and one status text control added
     * (static text format of dialog 17's 0x00215A98 row) */
    static const unsigned long want[WC2RM_DLG_WORDS] = {
        0x00001004, 0x00000003, 0, 0, 0x10000001, 0, 0, 0, 0, 0, 0, 0,
        0x00001003, 0x0000000D, 0x0004000C, 0x0021000E, 0x10000002, M_ID_REMATCH, 0, 0, 0, 0, 0, 0,
        0x00001003, 0x00000011, 0x00040010, 0x00210012, 0x10000003, M_ID_QUIT, 0, 0, 0, 0, 0, 0,
        0x00001000, 0x00000015, 0x00010000, 0x00270000, 0x10000004, 0, 0, 0, 0, 0, 0, 0,
        0x00001000, 0x00000019, 0, 0, M_STR_ZHELP, 0, 0, 0, 0, 0, 0, 0,
        0xFFFFFFFF, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    };
    u32 i, ok = 1;
    memset(rec, 0x5A, sizeof rec);
    wc2rm_dialog_build(rec, 0x10000001UL, 0x10000002UL, 0x10000003UL, 0x10000004UL);
    for (i = 0; i < WC2RM_DLG_WORDS; i++)
        if ((rec[i] & 0xFFFFFFFFUL) != want[i]) {
            printf("dialog word %lu = %08lX want %08lX\n", (unsigned long)i,
                   (unsigned long)(rec[i] & 0xFFFFFFFFUL), want[i]);
            ok = 0;
        }
    CHECK("dialog.words", ok);
    CHECK("dialog.ids", WC2RM_ID_REMATCH == M_ID_REMATCH && WC2RM_ID_QUIT == M_ID_QUIT &&
          WC2RM_ID_DONE == M_ID_DONE);
    CHECK("dialog.result_map", wc2rm_choice_of_result(M_ID_REMATCH) == WC2RM_C_REMATCH &&
          wc2rm_choice_of_result(M_ID_QUIT) == WC2RM_C_QUIT &&
          wc2rm_choice_of_result(M_ID_DONE) == WC2RM_C_NONE &&
          wc2rm_choice_of_result(0) == WC2RM_C_NONE &&
          wc2rm_choice_of_result(0x16) == WC2RM_C_NONE);
    /* a forced exit id the dialog loop treats as "no history push" (>= 0x17,
     * run_dialog 0x00210D68 tail) and that no button of ours returns */
    CHECK("dialog.done_id", M_ID_DONE >= 0x17u && M_ID_DONE != M_ID_REMATCH && M_ID_DONE != M_ID_QUIT);
}

/* ------------------------------------------------- task-6b pre-check --
 * Finding A (the game's dialog layout pass) and finding B (run_dialog's
 * cursor-history, corrupted by repeated B/cancel): docs/wc2/rematch-ui.md.
 * A model of run_dialog's tail, over the SAME wc2rm_dlg_open /
 * wc2rm_hist_* / wc2rm_layout_once the port calls, independent of (and not
 * trusting) wc2_rematch.h for the bug it reproduces: the model pops the
 * history on every 'B' itself, exactly as the native tail does, so a
 * header that fails to restore it shows the native symptom (RED), and one
 * that does shows GREEN. Everything else about run_dialog (menu layout,
 * timing) is out of scope here; rematch_test.c's job is wc2_rematch.h.
 */
#define M_CUR_TITLE    0u   /* not a button: the stray cursor of finding B */
#define M_CUR_REMATCH  1u
#define M_CUR_QUIT     2u

static const char m_script[] = "BBBBBBBBDC";   /* 8 B presses, then Down, C */
static unsigned m_sidx;
static unsigned m_run_calls;
static unsigned long m_layout_calls;
static u32 m_rec1_at_first_run = 0xFFFFFFFFul;  /* rec[1] seen at the very first run_dialog call */
static volatile u32 m_slot;                     /* models WC2RM_A_DLG_SLOT_WORD (swap only; a host
                                                    u32 round-trips a pointer only if the sizes
                                                    match, so the model keeps the record pointer
                                                    itself in m_rec, set by the test directly) */
static u32 *m_rec;
static volatile s32 m_hist_idx;                 /* models WC2RM_A_HIST_IDX */
static volatile u32 m_hist_cur;                 /* models WC2RM_A_HIST_CUR */
static struct wc2rm_dlg m_dlg;

static void m_layout(u32 *rec, u32 flags)
{
    (void)flags;
    m_layout_calls++;
    rec[1] = 4u;    /* the real pass shifts the top row to 4 (finding A) */
}

static void m_cb(void)
{
    wc2rm_hist_note(&m_dlg.hist, m_hist_cur);
}

/* The native tail, modelled: B/cancel pops *m_hist_idx and refills
 * *m_hist_cur from "below the history array" once the index goes negative
 * (measured: index 2, 1, 0, -1 ... -6 over eight B presses, "the popped
 * cursor reads 0" -- M_CUR_TITLE here). Down/C never touch the history
 * (ids >= 0x17: "it never pushes"), only the live cursor. */
static s32 m_run_dialog(s32 id, s32 mode, void (*cb)(void))
{
    (void)id;
    m_run_calls++;
    if (m_run_calls == 1u)
        m_rec1_at_first_run = m_rec[1];
    if (mode == 3)
        m_hist_cur = M_CUR_REMATCH;     /* full setup: default focus (mode 0 keeps it) */
    for (;;) {
        if (cb)
            cb();
        if (m_sidx >= sizeof m_script - 1u)
            return (s32)WC2RM_ID_DONE;  /* script exhausted: not expected in-test */
        switch (m_script[m_sidx++]) {
        case 'B':
            m_hist_idx--;
            m_hist_cur = (m_hist_idx >= 0) ? M_CUR_REMATCH : M_CUR_TITLE;
            return 0;
        case 'D':
            if (m_hist_cur < M_CUR_QUIT)
                m_hist_cur++;
            break;
        default:   /* 'C' */
            return (s32)(m_hist_cur == M_CUR_QUIT ? WC2RM_ID_QUIT : WC2RM_ID_REMATCH);
        }
    }
}

static void m_dlg_state_reset(u32 *rec)
{
    memset(rec, 0, WC2RM_DLG_WORDS * sizeof *rec);
    wc2rm_dialog_build(rec, 0x10000001UL, 0x10000002UL, 0x10000003UL, 0x10000004UL);
    wc2rm_dlg_init(&m_dlg);
    m_rec = rec;
    m_sidx = 0; m_run_calls = 0; m_layout_calls = 0; m_rec1_at_first_run = 0xFFFFFFFFul;
    m_slot = 0; m_hist_idx = 2; m_hist_cur = M_CUR_REMATCH;   /* idx 2: measured, left over */
}

/* "The current code" (rematch-ui.md's fixture, hist_fix = 0, "so s7 stays
 * reproducible"): the layout pass still runs (finding A is independent of
 * finding B), but the open does not save or restore the cursor history. */
static s32 m_open_nofix(u32 *rec, u32 mode)
{
    u32 saved = m_slot;
    s32 r;

    wc2rm_layout_once(rec, &m_dlg.layout_done, m_layout);
    m_slot = (u32)rec;
    r = m_run_dialog(7, (s32)mode, m_cb);
    m_slot = saved;
    return r;
}

static void t_dlg_open(void)
{
    u32 rec[WC2RM_DLG_WORDS];
    s32 r, r0 = 0;
    unsigned i;

    /* RED, unfixed: the measured symptom itself (rematch-ui.md s7), not just
     * "some" wrong id -- 8 B presses then Down, C must give Rematch (0x2D). */
    m_dlg_state_reset(rec);
    for (i = 0; i < 9u; i++)
        r0 = m_open_nofix(rec, i == 0u ? 3u : 0u);

    /* GREEN, fixed: the same script through wc2rm_dlg_open (save + restore). */
    m_dlg_state_reset(rec);
    for (i = 0; i < 9u; i++)
        r = wc2rm_dlg_open(&m_dlg, rec, i == 0u ? 3u : 0u, m_cb, m_run_dialog, m_layout,
                            &m_slot, &m_hist_idx, &m_hist_cur);

    CHECK("hist.b8_down_c_quits", r == (s32)WC2RM_ID_QUIT && r0 == (s32)WC2RM_ID_REMATCH);
    CHECK("hist.idx_restored_each_open", m_hist_idx == 2);
    CHECK("layout.once", m_layout_calls == 1ul);
    CHECK("layout.before_first_open", m_rec1_at_first_run == 4u);
}

/* wc2rm_hist_restore in isolation: the two id ranges run_dialog can return
 * (rematch-ui.md: "For results >= 0x17 ... it never pushes"). */
static void t_hist_restore_guard(void)
{
    struct wc2rm_hist h;
    volatile s32 idx_cell;
    volatile u32 cur_cell;

    h.idx = 2; h.cur = M_CUR_REMATCH;
    idx_cell = -6; cur_cell = M_CUR_TITLE;
    CHECK("hist.restore_on_0x16", wc2rm_hist_restore(&h, 0x16u, &idx_cell, &cur_cell) == 1 &&
          idx_cell == 2 && cur_cell == M_CUR_REMATCH);

    idx_cell = -6; cur_cell = M_CUR_TITLE;
    CHECK("hist.no_restore_on_button", wc2rm_hist_restore(&h, WC2RM_ID_QUIT, &idx_cell, &cur_cell) == 0 &&
          idx_cell == -6 && cur_cell == M_CUR_TITLE);

    /* no callback this open (e.g. status_mode 3, run_dialog passed NULL): idx
     * still restores, the cursor (nothing correct to write) does not */
    h.idx = 2; h.cur = WC2RM_HIST_CUR_NONE;
    idx_cell = -6; cur_cell = M_CUR_TITLE;
    CHECK("hist.idx_restores_without_callback", wc2rm_hist_restore(&h, 0u, &idx_cell, &cur_cell) == 1 &&
          idx_cell == 2 && cur_cell == M_CUR_TITLE);
}

/* ------------------------------------------- Task 6b fix C1 + I1 ------
 * C1 (task-6b-early-review.md): after the verdict, one console's dialog
 * loop could run one more choice step (2+ VBL after its last exchange)
 * while the peer, decided between opens, was already in the verdict
 * barrier: (0x66, 0x67) -> FLOW_DESYNC on both. wc2rm_step_due is the
 * port's ONLY gate for a choice exchange (pace + verdict). */
static void t_step_due(void)
{
    struct wc2rm a, b;
    u32 i, last_a = 100, last_b = 100, sends_a = 0, sends_b = 0;

    wc2rm_init(&a, WC2RM_ROLE_DIAL);
    wc2rm_init(&b, WC2RM_ROLE_WAIT);
    CHECK("c1.pace_before_verdict", wc2rm_step_due(&a, 101, 100, 2) == 0 &&
          wc2rm_step_due(&a, 102, 100, 2) == 1 && wc2rm_step_due(&a, 5, 0xFFFFFFFFUL, 2) == 1);
    /* both latch Rematch; the same exchanged pairs decide on both */
    wc2rm_on_local(&a, WC2RM_C_REMATCH);
    wc2rm_on_local(&b, WC2RM_C_REMATCH);
    for (i = 0; i < 4 && a.verdict == WC2RM_V_PENDING; i++) {
        u32 d = WC2RM_PKT_MAGIC | (WC2RM_C_REMATCH << 16);
        wc2rm_on_pair(&a, WC2RM_K_CHOICE, WC2RM_K_CHOICE, 7, 7, 7, 1, d, d);
        wc2rm_on_pair(&b, WC2RM_K_CHOICE, WC2RM_K_CHOICE, 7, 7, 7, 1, d, d);
    }
    /* A decided inside the callback: run_dialog returns 2 VBL later and the
     * view loop calls the step once more; B decided between opens and
     * calls it 1 VBL later. Neither may send another choice packet. */
    if (wc2rm_step_due(&a, last_a + 2u, last_a, 2))
        sends_a++;
    if (wc2rm_step_due(&b, last_b + 1u, last_b, 2))
        sends_b++;
    CHECK("c1.no_step_after_verdict", a.verdict == WC2RM_V_REMATCH && b.verdict == WC2RM_V_REMATCH &&
          sends_a == 0 && sends_b == 0 && wc2rm_step_due(&a, last_a + 900u, last_a, 2) == 0);
    CHECK("c1.same_count_both", sends_a == sends_b);
}

/* I1: the prompt record without the "Z Help" control (4 controls + END) */
static void t_no_help(void)
{
    u32 rec[WC2RM_DLG_WORDS], i, ok = 1, help = 0;
    memset(rec, 0x5A, sizeof rec);
    wc2rm_dialog_build(rec, 0x10000001UL, 0x10000002UL, 0x10000003UL, 0x10000004UL);
    wc2rm_dialog_no_help(rec);
    for (i = 0; i < 5u; i++)
        if (rec[i * WC2RM_DLG_CTRL_WORDS + 4u] == M_STR_ZHELP)
            help = 1;
    if (rec[4u * WC2RM_DLG_CTRL_WORDS] != 0xFFFFFFFFUL)
        ok = 0;
    for (i = 1; i < WC2RM_DLG_CTRL_WORDS; i++)
        if (rec[4u * WC2RM_DLG_CTRL_WORDS + i] != 0)
            ok = 0;
    if (rec[1u * WC2RM_DLG_CTRL_WORDS + 5u] != M_ID_REMATCH || rec[2u * WC2RM_DLG_CTRL_WORDS + 5u] != M_ID_QUIT ||
        rec[3u * WC2RM_DLG_CTRL_WORDS + 4u] != 0x10000004UL)
        ok = 0;
    CHECK("i1.no_zhelp", !help && ok);
}

int main(int argc, char **argv)
{
    (void)argc; (void)argv;
    t_scenarios();
    t_random();
    t_decide();
    t_classify();
    t_sticky_verdict();
    t_hash();
    t_purge();
    t_display();
    t_dialog();
    t_dlg_open();
    t_hist_restore_guard();
    t_step_due();
    t_no_help();
    printf("STAT checks=%lu fails=%d\n", npass + (unsigned long)fails, fails);
    printf("RESULT %s\n", fails ? "FAIL" : "PASS");
    return 0;
}
