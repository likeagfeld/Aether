/*
 * shim_test.c -- host test of the SH-2 shim glue/ports/warcraft2/wc2_net.c
 * (Task 2 fix round 1, review I-1 / I-2).
 *
 * tests/test_wc2_net.py compiles wc2_net.c natively TWICE, as console W
 * (WAIT, side 0) and console D (DIAL, side 1). Every global the shim defines
 * or uses gets a W_ / D_ prefix through -D renames, and
 * host_test/lockstep_stub.h stands in for glue/lockstep.h. Each console runs
 * in its own thread and reaches the game only through wc2_net_vtable (the
 * eight slots the game calls) and the port entry points.
 *
 * xb_exchange_checked is MODELED here per the contract the glue relies on
 * (glue/lockstep.c header): both consoles' call e returns the pair of
 * packets sent at e - q (master = DIAL), the call blocks until the peer's
 * packet e - q exists, and for e < q it returns prefill copies (modeled as
 * the caller's own packet 0 in both slots, expect_tag = 0xFFFFFFFF). It also
 * applies the core's tag check (FD25) and advances step / live_vbl /
 * service_count by one, as one library tick per call.
 *
 * Task 5b: `exit` installs an observer table (wc2_net.h struct wc2_net_obs)
 * on both consoles that runs the REAL exit protocol of wc2_guard.h through
 * the shim's call sites (out_kind / out_data / on_pair): W requests a quit
 * mid-stream; both must reach DONE on the same returned pair, with no halt
 * and without the shim taking a TX slice while EXIT replaces the stream.
 *
 * Usage: ./s roundtrip | leave_bound | foreign | exit
 * Prints PASS/FAIL lines; exit 1 on any FAIL.
 */
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "wc2_net.h"

#include "lockstep_stub.h"
#include "wc2_guard.h"

/* ---- the two shim instances (renamed at compile time) ---- */
#define DECL(P) \
    extern struct xb_glue P##xb_g; \
    extern const u32 P##wc2_net_vtable[8]; \
    extern struct wc2_net P##wc2_n; \
    void P##wc2_net_begin(void); \
    void P##wc2_net_pump(void); \
    void P##wc2_net_leave(void); \
    void P##wc2_net_enter(void); \
    void P##wc2_net_set_pkt_speed(u32); \
    void P##wc2_net_peer_address(u8 *);     extern const struct wc2_net_obs *P##wc2_net_obs;
DECL(W_)
DECL(D_)

typedef s32  (*fn_init)(void);
typedef s32  (*fn_read)(u8 *);
typedef void (*fn_write)(const u8 *, const u8 *);

struct side {
    struct xb_glue *g;
    const u32 *vt;
    struct wc2_net *n;
    void (*pump)(void);
    void (*leave)(void);
    unsigned fault;          /* wc2_net_fault reason */
    unsigned long fatal;     /* xb_fatal code */
    int dead, done;
    unsigned sent, got, left_step;
    u8 out[400][WC2_NET_MSG_MAX];
    u8 in[400][WC2_NET_MSG_MAX];
};

static struct side S[2];
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cv = PTHREAD_COND_INITIALIZER;

#define NMAX       60000u
#define Q          3u
#define MODEL_CAP  0xCA9u      /* model bound reached: the shim did not stop */
#define PEER_GONE  0x9E0u      /* the peer thread ended while we waited */
static struct xb_pkt PK[2][NMAX];
static unsigned CNT[2];
static int fails;

#define CHECK(name, cond, ...) do { \
    if (cond) printf("PASS %s\n", name); \
    else { printf("FAIL %s: ", name); printf(__VA_ARGS__); printf("\n"); fails++; } \
} while (0)

static void die(int side, unsigned long code, int is_fault)
{
    pthread_mutex_lock(&mu);
    if (is_fault) S[side].fault = (unsigned)code; else S[side].fatal = code;
    S[side].dead = 1;
    pthread_cond_broadcast(&cv);
    pthread_mutex_unlock(&mu);
    pthread_exit(NULL);
}

static void lib_exchange(int side, struct xb_pkt *local)
{
    struct xb_glue *g = S[side].g;
    unsigned e;
    pthread_mutex_lock(&mu);
    e = (unsigned)g->step;
    if (e >= NMAX - 1) {
        pthread_mutex_unlock(&mu);
        die(side, MODEL_CAP, 0);
    }
    PK[side][e] = *local;
    CNT[side] = e + 1;
    pthread_cond_broadcast(&cv);
    if (e >= Q) {
        while (CNT[!side] <= e - Q && !S[!side].dead && !S[!side].done)
            pthread_cond_wait(&cv, &mu);
        if (CNT[!side] <= e - Q) {
            pthread_mutex_unlock(&mu);
            die(side, PEER_GONE, 0);
        }
        g->m = PK[1][e - Q];
        g->s = PK[0][e - Q];
        g->expect_tag = e - Q;
        if (g->m.tag != ((e - Q) & 0xFFFFu) || g->s.tag != ((e - Q) & 0xFFFFu)) {
            pthread_mutex_unlock(&mu);
            die(side, 0xFFFFFD25UL, 0);
        }
    } else {
        g->m = PK[side][0];
        g->s = PK[side][0];
        g->expect_tag = 0xFFFFFFFFUL;
    }
    g->step++;
    g->live_vbl++;
    g->service_count++;
    pthread_mutex_unlock(&mu);
}

static u32 is_barrier_kind(u32 k)
{
    if (k >= 0x60 && k <= 0x6F) return 1;
    return k == 0x42 || k == 0x43 || k == 0x45 || k == 0x48 || k == 0x4F ||
           k == 0x53 || k == 0x4C || k == 0x4D || k == 0x4B || k == 0x41;
}

/* glue + port stubs, one set per console */
#define STUBS(P, SIDE) \
    struct xb_glue P##xb_g; \
    void P##xb_exchange_checked(struct xb_pkt *l) { lib_exchange(SIDE, l); } \
    u32 P##xb_is_barrier_kind(u32 k) { return is_barrier_kind(k); } \
    void P##xb_fatal(u32 c) { die(SIDE, c, 0); } \
    void P##wc2_net_fault(u32 why) { die(SIDE, why, 1); }
STUBS(W_, 0)
STUBS(D_, 1)

/* ---- Task 5b: the exit protocol as an observer (one instance per console) ---- */
static struct wc2g_exit XS[2];
static unsigned xdone[2], xpairs[2], xreq_rd, xdone_rd;
static u32 obs_kind(int side, u32 k) { return wc2g_exit_out_kind(&XS[side], k); }
static u32 obs_data(int side) { return wc2g_exit_out_data(&XS[side]); }
static u32 obs_pair(int side, const struct xb_pkt *m, const struct xb_pkt *sp, u32 ord, u32 step)
{
    u32 r = wc2g_exit_on_pair(&XS[side], m->kind, sp->kind, m->info, sp->info, ord,
                              ((u32)m->pad_a << 16) | m->pad_b, ((u32)sp->pad_a << 16) | sp->pad_b, step);
    if (r == WC2G_XR_STREAM)
        return 0;
    xpairs[side]++;
    if (r == WC2G_XR_DRAIN)
        return 1;
    if (r == WC2G_XR_DONE) {
        if (!xdone[side])
            xdone[side] = (unsigned)step;
        return 1;
    }
    die(side, 0xE0u + r, 0);
    return 1;
}
#define OBS(P, SIDE)     static u32 P##ok(u32 k) { return obs_kind(SIDE, k); }     static u32 P##od(void) { return obs_data(SIDE); }     static u32 P##op(const struct xb_pkt *m, const struct xb_pkt *sp, u32 o, u32 st)     { return obs_pair(SIDE, m, sp, o, st); }     static const struct wc2_net_obs P##obs = { P##ok, P##od, P##op, NULL, NULL, NULL, NULL };
OBS(W_, 0)
OBS(D_, 1)

/* ---- console script ---- */
enum { SC_ROUNDTRIP, SC_LEAVE_BOUND, SC_FOREIGN, SC_EXIT };
static int scenario;
static unsigned nmsg = 150;

static unsigned rs_state[2] = {7, 11};
static unsigned rnd(int side)
{
    rs_state[side] = rs_state[side] * 1103515245u + 12345u;
    return (rs_state[side] >> 8) & 0xFFFFFF;
}

static void *console(void *arg)
{
    int side = (int)(long)arg;
    struct side *c = &S[side];
    fn_init init = (fn_init)c->vt[0];
    fn_read rd = (fn_read)c->vt[5];
    fn_write wr = (fn_write)c->vt[6];
    unsigned frame, i;

    c->g->active = 1;
    c->g->role = (u32)side;
    c->g->bar_ord = 1;
    if (init() != 0) {
        c->fatal = 0x1417;
        c->dead = 1;
        return NULL;
    }
    if (scenario == SC_LEAVE_BOUND && side == 0) {
        c->leave();                      /* the peer never leaves */
        c->left_step = (unsigned)c->g->step;
        pthread_mutex_lock(&mu); c->done = 1; pthread_cond_broadcast(&cv); pthread_mutex_unlock(&mu);
        return NULL;
    }
    for (frame = 1; frame < 40000; frame++) {
        if (scenario == SC_LEAVE_BOUND && side == 1) {
            c->g->vbl++;
            c->pump();
            if (S[0].dead || S[0].done) break;
            continue;
        }
        /* game work: one message per frame while < 26 unconsumed */
        if (c->sent < nmsg && c->sent - S[!side].got < 26u) {
            u8 *m = c->out[c->sent];
            unsigned len = 8 + rnd(side) % 201;
            m[0] = (u8)len; m[1] = (u8)side; m[2] = (u8)c->sent;
            for (i = 3; i < len; i++) {
                unsigned v = rnd(side) % 5;
                m[i] = v == 0 ? 0 : v == 1 ? 8 : (u8)rnd(side);
            }
            wr(m, NULL);
            c->sent++;
        }
        if (scenario == SC_EXIT && side == 0 && frame == 60) {
            xreq_rd = (unsigned)c->n->tx_rd;     /* the quit request, mid-stream */
            wc2g_exit_request(&XS[0], WC2G_X_QUIT);
        }
        if (scenario == SC_EXIT && xdone[side]) {
            if (side == 0)
                xdone_rd = (unsigned)c->n->tx_rd;
            pthread_mutex_lock(&mu); c->done = 1; pthread_cond_broadcast(&cv); pthread_mutex_unlock(&mu);
            return NULL;                     /* the port quits here (xb_quit_to_front) */
        }
        if (scenario == SC_FOREIGN && side == 0 && frame == 20) {
            struct xb_pkt f;             /* an xb_frame-style exchange */
            memset(&f, 0, sizeof f);
            f.tag = (u16)c->g->step;
            f.kind = 0x46;
            f.info = (u8)c->g->bar_ord;
            lib_exchange(side, &f);
        }
        c->g->vbl++;
        while (c->got < 400 && rd(c->in[c->got]))
            c->got++;
        if (c->sent == nmsg && c->got >= nmsg && scenario != SC_EXIT)
            break;
    }
    c->leave();
    c->left_step = (unsigned)c->g->step;
    pthread_mutex_lock(&mu); c->done = 1; pthread_cond_broadcast(&cv); pthread_mutex_unlock(&mu);
    return NULL;
}

static void setup(void)
{
    memset(S, 0, sizeof S);
    memset(CNT, 0, sizeof CNT);
    S[0].g = &W_xb_g; S[0].vt = W_wc2_net_vtable; S[0].n = &W_wc2_n;
    S[0].pump = W_wc2_net_pump; S[0].leave = W_wc2_net_leave;
    S[1].g = &D_xb_g; S[1].vt = D_wc2_net_vtable; S[1].n = &D_wc2_n;
    S[1].pump = D_wc2_net_pump; S[1].leave = D_wc2_net_leave;
}

static void run_threads(void)
{
    pthread_t t[2];
    pthread_create(&t[0], NULL, console, (void *)0L);
    pthread_create(&t[1], NULL, console, (void *)1L);
    pthread_join(t[0], NULL);
    pthread_join(t[1], NULL);
}

static int same(int rx, int tx, char *why)
{
    unsigned i;
    if (S[rx].got != S[tx].sent) {
        sprintf(why, "received %u of %u", S[rx].got, S[tx].sent);
        return 0;
    }
    for (i = 0; i < S[rx].got; i++)
        if (S[rx].in[i][0] != S[tx].out[i][0] || memcmp(S[rx].in[i], S[tx].out[i], S[tx].out[i][0])) {
            sprintf(why, "message %u differs", i);
            return 0;
        }
    return 1;
}

int main(int argc, char **argv)
{
    const char *w = argc > 1 ? argv[1] : "roundtrip";
    char why[96];
    setvbuf(stdout, NULL, _IOLBF, 0);
    setup();
    if (!strcmp(w, "roundtrip")) {
        scenario = SC_ROUNDTRIP;
        run_threads();
        CHECK("shim.no_halt", !S[0].dead && !S[1].dead,
              "W fault %u fatal %lX, D fault %u fatal %lX",
              S[0].fault, S[0].fatal, S[1].fault, S[1].fatal);
        CHECK("shim.dial_to_wait", same(0, 1, why), "%s", why);
        CHECK("shim.wait_to_dial", same(1, 0, why), "%s", why);
        CHECK("shim.left_aligned", S[0].left_step && S[0].left_step == S[1].left_step,
              "left at step %u / %u", S[0].left_step, S[1].left_step);
    } else if (!strcmp(w, "leave_bound")) {
        scenario = SC_LEAVE_BOUND;
        run_threads();
        CHECK("shim.leave_bounded", S[0].fault == WC2_NF_LEAVE,
              "W fault %u fatal %lX (want WC2_NF_LEAVE %u)", S[0].fault, S[0].fatal,
              (unsigned)WC2_NF_LEAVE);
        CHECK("shim.leave_bound_value", S[0].g->live_vbl > 7200 && S[0].g->live_vbl < 7300,
              "halted after %lu live VBLs", (unsigned long)S[0].g->live_vbl);
    } else if (!strcmp(w, "exit")) {
        scenario = SC_EXIT;
        nmsg = 400;
        wc2g_exit_init(&XS[0]);
        wc2g_exit_init(&XS[1]);
        W_wc2_net_obs = &W_obs;
        D_wc2_net_obs = &D_obs;
        run_threads();
        CHECK("shim.exit_no_halt", !S[0].dead && !S[1].dead,
              "W fault %u fatal %lX, D fault %u fatal %lX",
              S[0].fault, S[0].fatal, S[1].fault, S[1].fatal);
        CHECK("shim.exit_same_pair", xdone[0] && xdone[0] == xdone[1],
              "DONE at step %u / %u", xdone[0], xdone[1]);
        CHECK("shim.exit_cause", XS[0].cause_s == WC2G_X_QUIT || XS[0].cause_m == WC2G_X_QUIT,
              "verdict causes m %lu s %lu", (unsigned long)XS[0].cause_m, (unsigned long)XS[0].cause_s);
        CHECK("shim.exit_tx_kept", xdone[0] && xdone_rd == xreq_rd,
              "W took TX slices while sending EXIT: tx_rd %u -> %u", xreq_rd, xdone_rd);
        CHECK("shim.exit_drain_bounded", xpairs[0] <= WC2G_EXIT_DRAIN_MAX + 1u && xpairs[1] <= WC2G_EXIT_DRAIN_MAX + 1u,
              "exit pairs %u / %u", xpairs[0], xpairs[1]);
    } else if (!strcmp(w, "foreign")) {
        scenario = SC_FOREIGN;
        run_threads();
        CHECK("shim.foreign_halts", S[0].fault == WC2_NF_FOREIGN,
              "W fault %u fatal %lX (want WC2_NF_FOREIGN %u)", S[0].fault, S[0].fatal,
              (unsigned)WC2_NF_FOREIGN);
    }
    printf("%s\n", fails ? "RESULT FAIL" : "RESULT PASS");
    return fails ? 1 : 0;
}
