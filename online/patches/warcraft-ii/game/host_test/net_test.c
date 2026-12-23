/*
 * net_test.c -- host test of glue/ports/warcraft2/wc2_net.h (Task 2).
 * Built and run by tests/test_wc2_net.py in the pinned gcc:14 image:
 *   gcc -std=c11 -O2 -Wall -Wextra -Werror -I<port> -I<glue> net_test.c
 * Mutants are built from a modified copy of wc2_net.h placed first on -I.
 * Prints "PASS <name>" / "FAIL <name>: ..." and "STAT ..." lines; exit 1 on
 * any FAIL.
 *
 * THE CHANNEL IS MODELED, not the real library. What it encodes:
 *  - XBExchangeGameData per the library manual as the glue relies on it
 *    (glue/lockstep.c header): both consoles get the same {master, slave}
 *    pair for call index e, namely the two packets sent at index e - q;
 *    for e < q the library returns prefill copies (modeled as our own packet
 *    0 in both slots; the glue never treats a prefill pair as data).
 *  - A call blocks until the peer's packet e - q has arrived; a blocked
 *    console runs nothing else that VBL (the foreground is inside the call).
 *  - The line below it (sim/UART_MODEL.md): 12-B packet + 2 CRC = 14 B per
 *    exchange, 14,400 bit/s = 24 B/VBL, 16-B RX FIFO drained once per VBL,
 *    so at most ONE packet per VBL per direction can land (two would be 28 B
 *    > 16 B FIFO = overrun). One-way latency LAT VBL plus jitter 0..JIT;
 *    a packet lost to noise or overrun costs a library resend of RESEND VBL
 *    ("a second or so", the library manual XBBadPacket -> 120 ticks, the figure the
 *    glue's xb_ka_limit uses); delivery stays in order.
 * Glue barriers are modeled with the core's own pair rule
 * (glue/session_logic.h xb_barrier_pair), compiled in here unchanged.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "wc2_net.h"
#include "session_logic.h"

static int fails;

#define CHECK(name, cond, ...) do { \
    if (cond) printf("PASS %s\n", name); \
    else { printf("FAIL %s: ", name); printf(__VA_ARGS__); printf("\n"); fails++; } \
} while (0)

/* ------------------------------------------------------------ rng ---- */
static unsigned long rs = 1;
static unsigned rnd(void)
{
    rs = rs * 6364136223846793005UL + 1442695040888963407UL;
    return (unsigned)(rs >> 33);
}

/* ------------------------------------------------------ the model ---- */
#define MAXE      200000
#define MAXMSG    4000
#define RESEND    120
#define OUTSTANDING_MAX 26u    /* MAX_OUTPUT_MSG (spec �3.2) */
#define K_HELLO   0x48u
#define K_END     0x45u
#define DIAL      1
#define WAIT      0

struct mpkt { unsigned tag, kind, info; u8 b[8]; };

enum { PH_HELLO, PH_STREAM, PH_LEAVE, PH_END, PH_DONE, PH_FAIL };

struct msg { unsigned len; u8 d[WC2_NET_MSG_MAX]; };

struct con {
    struct wc2_net n;
    int role, phase, pending;
    unsigned e;                 /* next exchange index */
    unsigned bar_ord;
    unsigned left_at;           /* exchange index at which LEFT was reached */
    unsigned fault, flow;
    unsigned sent, got;         /* messages written / read */
    unsigned vbl_blocked;
    unsigned gvbl;              /* VBLs in which the game ran */
    struct mpkt *pk;            /* sent packets by index */
    long *arr;                  /* arrival time at the peer */
    long *raw;                  /* landing VBL before resends */
    long lat_cur;               /* current one-way latency (random walk) */
    struct msg *out, *in;
};

static struct con C[2];
static unsigned Q = 3, LAT = 3, JIT = 0, LOSS = 0;   /* LOSS per mille */

static int is_barrier_kind(unsigned k)
{
    /* lockstep.c xb_is_barrier_kind: port range, or one of the glue kinds */
    if (k >= 0x60 && k <= 0x6F) return 1;
    return k == 0x42 || k == 0x43 || k == 0x45 || k == 0x48 || k == 0x4F ||
           k == 0x53 || k == 0x4C || k == 0x4D || k == 0x4B || k == 0x41;
}

static void con_init(struct con *c, int role)
{
    memset(c, 0, sizeof *c);
    c->role = role;
    c->pk = calloc(MAXE, sizeof *c->pk);
    c->arr = calloc(MAXE, sizeof *c->arr);
    c->raw = calloc(MAXE, sizeof *c->raw);
    c->out = calloc(MAXMSG, sizeof *c->out);
    c->in = calloc(MAXMSG, sizeof *c->in);
    c->phase = PH_HELLO;
    c->bar_ord = 1;             /* HELLO is barrier ordinal 1 */
}

static void con_free(struct con *c)
{
    free(c->pk); free(c->arr); free(c->raw); free(c->out); free(c->in);
}

static void build(struct con *c, struct mpkt *p)
{
    p->tag = c->e & 0xFFFF;
    p->info = c->bar_ord & 0xFF;
    memset(p->b, 0, 8);
    if (c->phase == PH_HELLO) {
        p->kind = K_HELLO;
    } else if (c->phase == PH_END) {
        p->kind = K_END;
    } else {
        p->kind = wc2_net_out_kind(&c->n);
        wc2_net_slice_out(&c->n, p->b);
    }
}

/* 16-B RX FIFO overruns (review m-6): the receiver drains its FIFO once per
 * VBL (UART_MODEL C7m), so two 14-B packets whose bytes land in the same VBL
 * (28 B > 16 B) overrun it; the later one is lost and costs a library
 * resend. The line itself paces bytes at 24 B/VBL, so two packets can
 * only pile up in the FIFO when the receiver misses a drain -- the measured
 * mechanism of C7m (the Wait console left RBR undrained with the A-bus IRQ
 * masked). FIFOMISS is the per-mille chance that the receiver misses the
 * drain while a packet is waiting, so the next one overruns. Jitter is a
 * slow random walk of the one-way latency inside [LAT, LAT + JIT] (a step
 * of +-1 VBL with probability 1/16 per packet), clamped to line pacing. */
static unsigned long overruns;
static unsigned FIFOMISS = 0;                /* per mille */

static void deliver_time(struct con *c, long t)
{
    long raw, a;
    if (JIT && rnd() % 16 == 0) {
        if (rnd() & 1) { if (c->lat_cur < (long)(LAT + JIT)) c->lat_cur++; }
        else           { if (c->lat_cur > (long)LAT) c->lat_cur--; }
    }
    if (c->lat_cur < (long)LAT)
        c->lat_cur = LAT;
    raw = t + c->lat_cur;
    a = raw;
    if (c->e > 0 && FIFOMISS && rnd() % 1000 < FIFOMISS) {
        overruns++;
        a += RESEND;                         /* 16-B FIFO overrun -> resend */
    }
    if (LOSS && rnd() % 1000 < LOSS)
        a += RESEND;                         /* line noise -> resend */
    if (c->e > 0 && a <= c->arr[c->e - 1])
        a = c->arr[c->e - 1] + 1;           /* in order; <= 1 packet / VBL */
    c->raw[c->e] = raw;
    c->arr[c->e] = a;
}

/* returns 1 when the call completed this VBL */
static int exchange(struct con *c, long t)
{
    struct con *peer = &C[!c->role];
    const struct mpkt *m, *s, *pp;
    unsigned idx, r;
    if (c->e >= MAXE - 1) {                 /* model bound: never index past */
        c->flow = 0xE0F; c->phase = PH_FAIL;
        return 1;
    }
    if (!c->pending) {
        build(c, &c->pk[c->e]);
        deliver_time(c, t);
        c->pending = 1;
    }
    if (c->e >= Q && (peer->e + (peer->pending ? 1 : 0) <= c->e - Q ||
                      peer->arr[c->e - Q] > t)) {
        c->vbl_blocked++;
        return 0;                            /* blocked inside the call */
    }
    c->pending = 0;
    idx = c->e++;
    if (idx < Q) {                           /* prefill */
        if (c->phase == PH_HELLO || c->phase == PH_END) {
            /* the core barrier sees copies of our own packet 0 */
            m = s = &c->pk[0];
            goto barrier;
        }
        return 1;
    }
    m = &C[DIAL].pk[idx - Q];
    s = &C[WAIT].pk[idx - Q];
    if (m->tag != ((idx - Q) & 0xFFFF) || s->tag != ((idx - Q) & 0xFFFF)) {
        c->flow = 0x7A6; c->phase = PH_FAIL;  /* model sanity (FD25 class) */
        return 1;
    }
    if (c->phase == PH_STREAM || c->phase == PH_LEAVE) {
        pp = c->role == DIAL ? s : m;
        r = wc2_net_pair(&c->n, m->kind, s->kind, m->info, s->info, c->bar_ord,
                         (u32)is_barrier_kind(m->kind), pp->tag, pp->kind, pp->b);
        if (r) {
            c->fault = r;
            c->phase = PH_FAIL;
            return 1;
        }
        if (c->phase == PH_LEAVE && c->n.state == WC2_NS_LEFT) {
            c->left_at = c->e;
            c->phase = PH_END;
            c->bar_ord++;                    /* END barrier: next ordinal */
        }
        return 1;
    }
barrier:
    {
        unsigned kind = c->phase == PH_HELLO ? K_HELLO : K_END;
        unsigned b = xb_barrier_pair(m->kind, s->kind, m->info, s->info, kind,
                                     c->bar_ord & 0xFF, (c->bar_ord - 1) & 0xFF,
                                     (u32)is_barrier_kind(m->kind));
        if (b == XB_BP_EXIT) {
            if (c->phase == PH_HELLO) {
                wc2_net_setup(&c->n, (u32)c->role);
                c->phase = PH_STREAM;
            } else {
                c->phase = PH_DONE;
            }
        } else if (b == XB_BP_ORD || b == XB_BP_FLOW || b == XB_BP_FRAME) {
            c->flow = b;
            c->phase = PH_FAIL;
        }
    }
    return 1;
}

/* message content: len, sender, seq, then bytes that include 0x00 / 0x08 /
 * 0xD0 so a framing bug that resynchronises on data shows up */
static void make_msg(struct msg *m, unsigned len, int role, unsigned seq)
{
    unsigned i;
    m->len = len;
    m->d[0] = (u8)len;
    m->d[1] = (u8)role;
    m->d[2] = (u8)(seq >> 8);
    m->d[3] = (u8)seq;
    for (i = 4; i < len; i++) {
        unsigned v = rnd() % 7;
        m->d[i] = v == 0 ? 0x00 : v == 1 ? 0x08 : v == 2 ? 0xD0 : (u8)rnd();
    }
}

struct script {
    unsigned nmsg;              /* messages per console */
    unsigned burst;             /* messages written in one VBL */
    unsigned every;             /* VBLs between bursts */
    unsigned read_every;        /* the game reads every N VBLs */
    unsigned minlen, maxlen;
    unsigned outmax;            /* unconsumed-message limit (0 = 26) */
};

/* Runs both consoles; returns the VBL count. */
static long run(const struct script *sc, long tmax)
{
    long t;
    int i;
    for (t = 0; t < tmax; t++) {
        for (i = 0; i < 2; i++) {
            struct con *c = &C[i];
            if (c->phase == PH_DONE || c->phase == PH_FAIL)
                continue;
            if (c->phase == PH_HELLO || c->phase == PH_END) {
                exchange(c, t);
                continue;
            }
            if (c->phase == PH_STREAM && !c->pending) {
                /* game work for this VBL (only when not blocked in a call) */
                c->gvbl++;
                if ((c->gvbl - 1) % sc->every == 0) {
                    unsigned k;
                    /* WC2 never has more than MAX_OUTPUT_MSG = 26 messages
                     * unconsumed (net_send_msg_all, spec �3.2): consumption
                     * needs the peer's turn, modeled as the peer having
                     * read it */
                    for (k = 0; k < sc->burst && c->sent < sc->nmsg &&
                                c->sent - C[!i].got < (sc->outmax ? sc->outmax : OUTSTANDING_MAX); k++) {
                        struct msg *m = &c->out[c->sent];
                        unsigned span = sc->maxlen - sc->minlen + 1;
                        make_msg(m, sc->minlen + rnd() % span, c->role, c->sent);
                        if (wc2_net_write(&c->n, m->d)) {
                            c->fault = WC2_NF_TXFULL;
                            c->phase = PH_FAIL;
                            break;
                        }
                        c->sent++;
                    }
                }
                if ((c->gvbl - 1) % sc->read_every == 0) {
                    while (c->got < MAXMSG && wc2_net_read(&c->n, c->in[c->got].d)) {
                        c->in[c->got].len = c->in[c->got].d[0];
                        c->got++;
                    }
                }
                /* deterministic game point: all mine written, all of the
                 * peer's read -> leave (reached at different exchange
                 * counts on the two consoles) */
                if (c->sent == sc->nmsg && c->got >= sc->nmsg
                    && c->phase == PH_STREAM) {
                    wc2_net_leave_begin(&c->n);
                    c->phase = PH_LEAVE;
                }
            }
            if (c->phase == PH_STREAM || c->phase == PH_LEAVE)
                exchange(c, t);
        }
        if ((C[0].phase == PH_DONE || C[0].phase == PH_FAIL) &&
            (C[1].phase == PH_DONE || C[1].phase == PH_FAIL))
            break;
    }
    return t;
}

static int same_msgs(const struct con *rx, const struct con *tx, unsigned skip, char *why)
{
    unsigned i;
    if (rx->got + skip != tx->sent) {
        sprintf(why, "received %u (+%u flushed) of %u", rx->got, skip, tx->sent);
        return 0;
    }
    for (i = 0; i < rx->got; i++) {
        const struct msg *a = &rx->in[i], *b = &tx->out[i + skip];
        if (a->len != b->len || memcmp(a->d, b->d, b->len)) {
            sprintf(why, "message %u differs (len %u vs %u)", i, a->len, b->len);
            return 0;
        }
    }
    return 1;
}

static void scenario(const char *name, const struct script *sc, unsigned seed)
{
    char why[160], nm[96];
    long t;
    rs = seed;
    overruns = 0;
    con_init(&C[0], WAIT);
    con_init(&C[1], DIAL);
    t = run(sc, 400000);
    sprintf(nm, "%s.complete", name);
    CHECK(nm, C[0].phase == PH_DONE && C[1].phase == PH_DONE,
          "phases %d/%d fault %u/%u flow %u/%u at t=%ld", C[0].phase, C[1].phase,
          C[0].fault, C[1].fault, C[0].flow, C[1].flow, t);
    sprintf(nm, "%s.dial_to_wait", name);
    CHECK(nm, same_msgs(&C[WAIT], &C[DIAL], 0, why), "%s", why);
    sprintf(nm, "%s.wait_to_dial", name);
    CHECK(nm, same_msgs(&C[DIAL], &C[WAIT], 0, why), "%s", why);
    sprintf(nm, "%s.left_aligned", name);
    CHECK(nm, C[0].left_at && C[0].left_at == C[1].left_at,
          "left at exchange %u / %u", C[0].left_at, C[1].left_at);
    printf("STAT %s vbl=%ld exch=%u/%u blocked=%u/%u txpeak=%u/%u msgs=%u/%u overruns=%lu\n", name, t,
           C[0].e, C[1].e, C[0].vbl_blocked, C[1].vbl_blocked,
           (unsigned)C[0].n.tx_peak, (unsigned)C[1].n.tx_peak, C[0].sent, C[1].sent, overruns);
    con_free(&C[0]); con_free(&C[1]);
}

/* ------------------------------------------------- unit scenarios ---- */

static void t_addr(void)
{
    struct wc2_net a, b;
    u8 la[16], lb[16], pa[16], pb[16], bc[16];
    unsigned i;
    wc2_net_setup(&a, WC2_ROLE_DIAL);
    wc2_net_setup(&b, WC2_ROLE_WAIT);
    wc2_net_local_addr(&a, la);
    wc2_net_local_addr(&b, lb);
    wc2_net_peer_addr(&a, pa);
    wc2_net_peer_addr(&b, pb);
    wc2_net_broadcast_addr(bc);
    CHECK("addr.differs", memcmp(la, lb, 16) != 0, "DIAL and WAIT local addresses equal");
    CHECK("addr.peer_is_other_local", !memcmp(pa, lb, 16) && !memcmp(pb, la, 16),
          "peer address is not the other console's local address");
    CHECK("addr.not_self", memcmp(la, pa, 16) && memcmp(lb, pb, 16),
          "a console's peer address equals its own (net_add_player memcmp, NET.C:422)");
    /* PSX convention (serial.c:76-85): byte 4 = 1 on the answerer */
    CHECK("addr.answer_flag", la[4] == 0 && lb[4] == 1, "byte 4 DIAL %u WAIT %u", la[4], lb[4]);
    CHECK("addr.not_broadcast", memcmp(la, bc, 16) && memcmp(lb, bc, 16), "local == broadcast");
    for (i = 0; i < 16 && bc[i] == 0xFF; i++)
        ;
    CHECK("bcast.all_ff", i == 16, "byte %u = %02X", i, i < 16 ? bc[i] : 0);
}

static void t_query(void)
{
    struct wc2_net a, b;
    wc2_net_setup(&a, WC2_ROLE_DIAL);
    wc2_net_setup(&b, WC2_ROLE_WAIT);
    CHECK("query.q0", wc2_net_query(&a, 0) == 2 && wc2_net_query(&b, 0) == 2,
          "q0 %ld/%ld", (long)wc2_net_query(&a, 0), (long)wc2_net_query(&b, 0));
    CHECK("query.q1", wc2_net_query(&a, 1) == 1 && wc2_net_query(&b, 1) == 1, "q1");
    CHECK("query.q2_default", wc2_net_query(&a, 2) == 0 && wc2_net_query(&b, 2) == 0,
          "q2 default must be PKT_LOCAL_SPEED 0");
    a.pkt_speed = 4;
    CHECK("query.q2_set", wc2_net_query(&a, 2) == 4, "q2 after set");
    CHECK("query.q3_q4_role", wc2_net_query(&a, 3) == 0 && wc2_net_query(&a, 4) == 1 &&
                              wc2_net_query(&b, 3) == 1 && wc2_net_query(&b, 4) == 0,
          "DIAL q3/q4 %ld/%ld WAIT %ld/%ld", (long)wc2_net_query(&a, 3),
          (long)wc2_net_query(&a, 4), (long)wc2_net_query(&b, 3), (long)wc2_net_query(&b, 4));
    CHECK("query.other_zero", wc2_net_query(&a, 5) == 0 && wc2_net_query(&a, 99) == 0, "q5/q99");
}

static void t_limits(void)
{
    struct wc2_net *n = calloc(1, sizeof *n);
    u8 m[WC2_NET_MSG_MAX], o[WC2_NET_MSG_MAX];
    unsigned i, r = 0, k = 0;
    wc2_net_setup(n, WC2_ROLE_DIAL);
    memset(m, 0x5A, sizeof m);
    m[0] = 7;
    CHECK("write.badlen_short", wc2_net_write(n, m) == WC2_NF_BADLEN, "len 7 accepted");
    m[0] = 209;
    CHECK("write.badlen_long", wc2_net_write(n, m) == WC2_NF_BADLEN, "len 209 accepted");
    m[0] = 0;
    CHECK("write.badlen_zero", wc2_net_write(n, m) == WC2_NF_BADLEN, "len 0 accepted");
    /* fill the TX ring: the write that does not fit is refused loudly */
    m[0] = 208;
    for (i = 0; i < 1000 && (r = wc2_net_write(n, m)) == 0; i++)
        k++;
    CHECK("write.full_is_loud", r == WC2_NF_TXFULL && k == WC2_NET_TXQ / 208,
          "r=%u after %u writes", r, k);
    CHECK("write.full_kept_all", wc2_net_tx_backlog(n) == k * 208u,
          "backlog %lu", (unsigned long)wc2_net_tx_backlog(n));
    /* nothing to read: non-blocking 0 */
    CHECK("read.empty", wc2_net_read(n, o) == 0, "read returned data");
    free(n);
}

/* flush mid-message: the partial message is completed and discarded, the
 * next one is intact (framing kept) */
static void t_flush(void)
{
    struct wc2_net *a = calloc(1, sizeof *a), *b = calloc(1, sizeof *b);
    u8 m1[20], m2[12], o[WC2_NET_MSG_MAX], s[8];
    unsigned i, tag = 0, got = 0, r = 0;
    wc2_net_setup(a, WC2_ROLE_DIAL);
    wc2_net_setup(b, WC2_ROLE_WAIT);
    for (i = 0; i < 20; i++) m1[i] = (u8)(i == 0 ? 20 : 0x10 + i);
    for (i = 0; i < 12; i++) m2[i] = (u8)(i == 0 ? 12 : 0x40 + i);
    wc2_net_write(a, m1);
    wc2_net_write(a, m2);
    /* 1 slice (8 of m1's 20 bytes), flush, then the rest */
    wc2_net_out_kind(a); wc2_net_slice_out(a, s);
    r |= wc2_net_pair(b, WC2_K_NET, WC2_K_NET, 0, 0, 0, 1, tag++, WC2_K_NET, s);
    wc2_net_flush(b);
    for (i = 0; i < 4; i++) {
        wc2_net_out_kind(a); wc2_net_slice_out(a, s);
        r |= wc2_net_pair(b, WC2_K_NET, WC2_K_NET, 0, 0, 0, 1, tag++, WC2_K_NET, s);
    }
    while (wc2_net_read(b, o)) {
        got++;
        if (got == 1)
            CHECK("flush.next_intact", o[0] == 12 && !memcmp(o, m2, 12), "got len %u", o[0]);
    }
    CHECK("flush.no_fault", r == 0, "fault %u", r);
    CHECK("flush.one_message", got == 1, "got %u messages", got);
    free(a); free(b);
}

/* pair classes: what the stream accepts, skips and refuses */
static void t_guard(void)
{
    struct wc2_net *n = calloc(1, sizeof *n);
    wc2_net_setup(n, WC2_ROLE_DIAL);
    CHECK("guard.unmarked", wc2_net_guard(n, 5) == 0, "fault before the first mark");
    wc2_net_mark(n, 5);
    CHECK("guard.same_step", wc2_net_guard(n, 5) == 0, "fault on our own step");
    CHECK("guard.foreign", wc2_net_guard(n, 6) == WC2_NF_FOREIGN,
          "an exchange by someone else was not detected");
    free(n);
}

static void t_classify(void)
{
    CHECK("cls.stream", wc2_net_classify(WC2_K_NET, WC2_K_HOLD, 3, 3, 3, 1) == WC2_PC_STREAM, "class");
    CHECK("cls.tail_skip", wc2_net_classify(0x53, 0x53, 3, 3, 3, 1) == WC2_PC_SKIP, "class");
    CHECK("cls.mixed_flow", wc2_net_classify(WC2_K_NET, 0x45, 3, 4, 3, 1) == WC2_PC_FLOW, "class");
    CHECK("cls.frame_flow", wc2_net_classify(0x46, 0x46, 0, 0, 3, 0) == WC2_PC_FLOW, "class");
    CHECK("cls.ord_flow", wc2_net_classify(WC2_K_NET, WC2_K_NET, 2, 2, 3, 1) == WC2_PC_FLOW, "class");
    /* the glue barrier's view of our in-flight HOLD tails after a leave */
    CHECK("cls.hold_tail_is_skipped_by_barrier",
          xb_barrier_pair(WC2_K_HOLD, WC2_K_HOLD, 3, 3, 0x45, 4, 3, 1) == XB_BP_SKIP, "class");
    CHECK("cls.net_tail_is_flow_for_barrier_mixed",
          xb_barrier_pair(WC2_K_NET, 0x45, 3, 4, 0x45, 4, 3, 1) == XB_BP_FLOW, "class");
}

/* ------------------------------------------------- turn-rate model --- */
/* MODELED WC2 lockstep (psx-net-spec §3.3/3.5): each console sends one
 * message per turn (8-B msgNULL, or a 16-B order every `order_every`
 * turns), keeps 2 outstanding (net_check_sent(2)), and may start turn k only
 * when it holds the peer's message k and at least `vpt` VBLs have passed
 * since turn k-1. Prints turns/s at 60 VBL/s. Informational only. */
static void turns(unsigned vpt, unsigned order_every, long tmax)
{
    long t, last[2] = {0, 0};
    unsigned k[2] = {0, 0}, sent[2] = {0, 0}, i, done = 0;
    u8 m[16], o[WC2_NET_MSG_MAX];
    unsigned have[2] = {0, 0};
    con_init(&C[0], WAIT);
    con_init(&C[1], DIAL);
    for (t = 0; t < tmax && !done; t++) {
        for (i = 0; i < 2; i++) {
            struct con *c = &C[i];
            if (c->phase == PH_HELLO) { exchange(c, t); continue; }
            if (c->phase != PH_STREAM) { done = 1; break; }
            if (!c->pending) {
                while (sent[i] < k[i] + 2) {
                    unsigned len = (order_every && sent[i] % order_every == 0) ? 16 : 8;
                    memset(m, 0, sizeof m);
                    m[0] = (u8)len;
                    m[3] = (u8)sent[i];
                    wc2_net_write(&c->n, m);
                    sent[i]++;
                }
                while (wc2_net_read(&c->n, o))
                    have[i]++;
                if (have[i] > k[i] && t - last[i] >= (long)vpt) {
                    k[i]++;
                    last[i] = t;
                }
            }
            exchange(c, t);
        }
    }
    printf("STAT turns vpt=%u order_every=%u q=%u lat=%u jit=%u: %.2f turns/s "
           "(per side %u/%u turns in %ld VBL; ideal %.2f)\n",
           vpt, order_every, Q, LAT, JIT, (k[0] + k[1]) * 30.0 / (double)t,
           k[0], k[1], t, 60.0 / vpt);
    con_free(&C[0]); con_free(&C[1]);
}

int main(int argc, char **argv)
{
    const char *w = argc > 1 ? argv[1] : "all";
    setvbuf(stdout, NULL, _IOLBF, 0);       /* a crashing mutant keeps its lines */
    if (!strcmp(w, "unit") || !strcmp(w, "all")) {
        t_addr();
        t_query();
        t_limits();
        t_flush();
        t_classify();
        t_guard();
    }
    if (!strcmp(w, "stream") || !strcmp(w, "all")) {
        struct script basic = {300, 1, 3, 2, 8, 16, 0};
        struct script sizes = {400, 2, 5, 7, 8, 208, 0};
        /* spec �1.9 worst case in one VBL: 26 queued commands + 32 resend
         * replies from the 32-slot history, all 208 B = 12,064 B */
        struct script burst = {174, 58, 600, 1, 208, 208, 58};
        struct script slowread = {200, 3, 4, 40, 8, 64, 0};
        struct script burst_slow = {174, 58, 600, 40, 208, 208, 58};   /* m-5 */
        Q = 3; LAT = 3; JIT = 0; LOSS = 0; FIFOMISS = 0;
        scenario("clean", &basic, 11);
        scenario("sizes", &sizes, 12);
        scenario("burst", &burst, 13);
        Q = 6; LAT = 5; JIT = 6; LOSS = 30; FIFOMISS = 20;
        scenario("lossy", &sizes, 14);
        scenario("lossy_burst", &burst, 15);
        scenario("slowread", &slowread, 16);
        scenario("burst_slowread", &burst_slow, 18);
        Q = 4; LAT = 4; JIT = 3; LOSS = 0; FIFOMISS = 20;
        scenario("fifo", &sizes, 19);   /* overruns only from the 16-B FIFO */
        Q = 1; LAT = 1; JIT = 0; LOSS = 0; FIFOMISS = 0;
        scenario("q1", &sizes, 17);
    }
    if (!strcmp(w, "turns")) {
        /* RTT 150 ms modeled: 4.5 VBL each way -> LAT 4, JIT 1; q = 9 */
        Q = 9; LAT = 4; JIT = 1; LOSS = 0; FIFOMISS = 0;
        turns(1, 0, 6000);     /* speed 6, pkt index 0: 1 VBL per turn */
        turns(1, 4, 6000);
        turns(12, 0, 6000);    /* speed 6, pkt index 4: 12 VBL per turn */
        turns(12, 1, 6000);
        turns(6, 0, 6000);     /* speed 6, pkt index 2 */
        Q = 2; LAT = 1; JIT = 0; LOSS = 0; FIFOMISS = 0;
        turns(1, 0, 6000);     /* short line, for scale */
    }
    printf("%s\n", fails ? "RESULT FAIL" : "RESULT PASS");
    return fails ? 1 : 0;
}
