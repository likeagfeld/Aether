/* p2link_host.c - ../p2link.h on the host, against a model of the adapter's side of the link.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * The model (look, bit, prepare, close) follows SATURNET 0.7.1's enlace2.h and modem.h, Copyright (C) 2026 shurBAYO,
 * GPL-3.0-only, as read: the frame opens on the third fall of TR with TH high, a bit is taken on each change of TH,
 * the answer to a chunk goes out in the next frame's header. It is a test's stand-in, not his firmware.
 *
 *   cc -O1 -Wall -Wextra -o p2link_host p2link_host.c && ./p2link_host     (test_p2link.py does both)
 * Prints one "name value" line per measurement and "ok" last; any failed check prints "FAIL ..." and exits 1. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define P2_HOST
#ifdef CD0
#define P2_CD0 CD0
#endif
#include "../p2link.h"

enum { M_MAX = 16 };
static struct {
    int present, open, clk, dat, falls, bits, n, ret, ack;
    unsigned char in, out, up[M_MAX + 6], down[M_MAX + 6], pend[M_MAX];
    int pendn, seq, seen, fresh, cd;
    unsigned char to[70000], from[70000];       /* to the Saturn (a queue), from it (a record) */
    long tot, toh, fromn;
    long frames, bad, starts, hangups, justs, conts, down0, notc3;
    int release;                                /* his lines go back to 1 between frames (5 ms after a close) */
    int noise, drop;                            /* one answer bit in `noise` is flipped; one frame in `drop` not seen */
    unsigned char ddr, iosel, pdr;
    long writes, reads;
    unsigned rnd;
} A;

static int rnd(int n)
{
    A.rnd = A.rnd * 1103515245u + 12345u;
    return (int)((A.rnd >> 8) % (unsigned)n);
}

static unsigned crc16(const unsigned char *p, int n)
{
    unsigned c = 0xFFFF;
    int k;

    while (n--) {
        c ^= (unsigned)*p++ << 8;
        for (k = 0; k < 8; k++)
            c = c & 0x8000 ? (c << 1 ^ 0x1021) & 0xFFFF : c << 1 & 0xFFFF;
    }
    return c;
}

static void prepare(void)
{
    unsigned c;

    if (!A.pendn && A.toh != A.tot) {
        while (A.pendn < M_MAX && A.toh != A.tot)
            A.pend[A.pendn++] = A.to[A.toh++];
        A.seq ^= 0x80;
    }
    A.down[0] = 0x5A;
    A.down[1] = (unsigned char)(A.seq | A.seen >> 1 | (A.fresh ? 2 : 0) | (A.cd ? 1 : 0));
    A.down[2] = (unsigned char)A.pendn;
    A.down[3] = (unsigned char)~(A.down[1] ^ A.down[2]);
    memcpy(A.down + 4, A.pend, (size_t)A.pendn);
    c = crc16(A.down, 4 + A.pendn);
    A.down[M_MAX + 4] = (unsigned char)(c >> 8);
    A.down[M_MAX + 5] = (unsigned char)c;
}

static unsigned char out_at(int i)
{
    int L = A.down[2] > A.up[2] ? A.down[2] : A.up[2];

    if (i < 4)
        return A.down[i];
    if (i < 4 + L)
        return i - 4 < A.down[2] ? A.down[i] : 0;
    return i < L + 6 ? A.down[M_MAX + i - L] : 0;
}

static void close_frame(int n)
{
    int k = A.up[2], L = A.down[2] > k ? A.down[2] : k, i;

    if (n != L + 6 || k > M_MAX || (unsigned char)~(A.up[1] ^ k) != A.up[3] ||
        crc16(A.up, 4 + k) != (unsigned)(A.up[L + 4] << 8 | A.up[L + 5])) {
        A.bad++;
        return;
    }
    A.frames++;
    if (!(A.up[1] & 1))
        A.down0++;
    if (A.up[1] & 2) {
        A.justs++;
        A.pendn = 0, A.seq = 0, A.seen = 0x80, A.fresh = 1;
        if (A.cd)
            A.hangups++;
        A.cd = 0;
        return;
    }
    if (A.up[1] & 4) {
        A.conts++;
        A.seq = A.pendn ? 0x80 : 0;
        A.seen = 0x80, A.fresh = 1;
        return;
    }
    A.fresh = 0;
    if (!(A.up[1] & 1) && A.cd) {
        A.cd = 0;
        A.hangups++;
    }
    if (A.pendn && ((A.up[1] << 1) & 0x80) == A.seq)
        A.pendn = 0;
    if (k && (A.up[1] & 0x80) != A.seen) {
        A.seen ^= 0x80;
        for (i = 0; i < k; i++)
            A.from[A.fromn++] = A.up[4 + i];
    }
}

static void shut(void)
{
    A.open = 0;                     /* his lines are let go 5 ms later: here they stay until the next start */
}

static void bit(int c, int d)
{
    A.in = (unsigned char)(A.in << 1 | d);
    A.ret = A.out >> 7;
    if (A.noise && !rnd(A.noise))
        A.ret ^= 1;
    A.out = (unsigned char)(A.out << 1);
    A.ack = c;
    if (++A.bits < 8)
        return;
    A.bits = 0;
    A.up[A.n++] = A.in;
    if (A.n == 1 && A.in != 0xC3) {
        A.bad++, A.notc3++;
        shut();
        return;
    }
    if (A.n == 4 && (A.up[2] > M_MAX || (unsigned char)~(A.up[1] ^ A.up[2]) != A.up[3])) {
        A.bad++;
        shut();
        return;
    }
    if (A.n >= 4 && A.n == (A.down[2] > A.up[2] ? A.down[2] : A.up[2]) + 6) {
        int n = A.n;

        A.n = 0;
        A.open = 0;                 /* the last bit's lines stay until the next start */
        close_frame(n);
        return;
    }
    A.out = out_at(A.n);
}

static void look(int c, int d)
{
    if (!A.open && A.release)
        A.ret = A.ack = 1;
    if (c != A.clk) {
        A.clk = c, A.dat = d, A.falls = 0;
        if (A.open)
            bit(c, d);
        return;
    }
    if (d != A.dat) {
        A.dat = d;
        if (!d && c && ++A.falls == 3) {
            A.starts++;
            if (A.drop && !rnd(A.drop)) {
                A.ret = A.ack = 1;
                A.open = 0;
                return;
            }
            prepare();
            A.n = A.bits = 0;
            A.out = A.down[0];
            A.ret = A.ack = 1;
            A.open = 1;
        }
    }
}

void p2_host_wr(int reg, unsigned char v)
{
    A.writes++;
    if (reg == 1)
        A.ddr = v;
    else if (reg == 2)
        A.iosel = v;
    else {
        A.pdr = v;
        if (A.present && A.ddr == 0x60 && (A.iosel & 2))
            look(v >> 6 & 1, v >> 5 & 1);
    }
}

unsigned char p2_host_rd(void)
{
    A.reads++;
    if (!A.present)                 /* nothing, or a pad with no button held: every input line reads high */
        return (unsigned char)((A.pdr & A.ddr) | (0x7F & ~A.ddr));
    return (unsigned char)((A.pdr & 0x60) | 0x1C | A.ret << 1 | A.ack);
}

static int fails;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL %s:%d: ", __func__, __LINE__); printf(__VA_ARGS__); printf("\n"); \
                                         fails++; } } while (0)

static void fresh(int present, unsigned seed)
{
    memset(&A, 0, sizeof A);
    A.present = present, A.clk = A.dat = A.ret = A.ack = 1, A.seq = A.seen = 0x80, A.rnd = seed;
    memset(&P2, 0xA7, sizeof P2);               /* RAM nobody cleared */
}

/* A caller as lsnet.h's: wait for THRE (bounded), then write a packet's bytes with no read between. */
static int send_packet(const unsigned char *p, int n)
{
    int t;

    for (t = 20000; t && !(p2_rd(5) & 0x20); t--)
        ;
    if (!t)
        return 0;
    while (n--)
        p2_wr(0, *p++);
    return 1;
}

static void no_adapter(void)
{
    long w, r;

    fresh(0, 1);
    CHECK(p2_use(P2_AUTO) == 0, "chose the adapter with nothing on the port");
    CHECK(A.ddr == 0 && A.iosel == 0, "the port is not the SMPC's again: DDR2 %02X IOSEL %02X", A.ddr, A.iosel);
    CHECK(!P2.on && !P2.nout && !P2.rn, "state");
    w = A.writes, r = A.reads;
    printf("knock_fail_port_writes %ld\nknock_fail_port_reads %ld\n", w, r);
    CHECK(r <= P2_KNOCKS * (1500L + 8) && w <= P2_KNOCKS * 16L + 2, "a failed choice is not bounded: %ld, %ld", w, r);
    fresh(0, 1);
    CHECK(p2_use(P2_MODEM) == 0 && A.writes == 0 && A.reads == 0, "a modem choice touched the port");
    fresh(0, 1);
    CHECK(p2_use(P2_ADAPTER) == 1 && A.writes == 0, "a forced adapter knocked");
}

static void both_ways(int noise, int drop, int release, const char *name)
{
    static unsigned char tx[40000], got[40000];
    long sent = 0, gotn = 0, i, visits0, guard;
    int n = 20000;

    fresh(1, 7);
    A.cd = 1;
    for (i = 0; i < n; i++)
        tx[i] = (unsigned char)rnd(256), A.to[A.tot++] = (unsigned char)(tx[i] ^ 0x55);
    CHECK(p2_use(P2_AUTO) == 1, "%s: the adapter was not chosen", name);
    A.noise = noise, A.drop = drop, A.release = release;
    visits0 = (long)P2.visits;
    for (guard = 0; (sent < n || gotn < n || A.fromn < n) && guard < 200000; guard++) {
        unsigned char s = p2_rd(5);

        if (s & 1)
            got[gotn++] = p2_rd(0);
        else if (sent < n && (s & 0x20)) {
            int k = 1 + rnd(12);

            if (k > n - sent)
                k = (int)(n - sent);
            CHECK(send_packet(tx + sent, k), "%s: THRE never came", name);
            sent += k;
        }
    }
    CHECK(gotn == n && A.fromn == n, "%s: %ld of %d received, %ld of %d arrived", name, gotn, n, A.fromn, n);
    for (i = 0; i < n && i < gotn && got[i] == (tx[i] ^ 0x55); i++)
        ;
    CHECK(i == n, "%s: byte %ld to the Saturn differs", name, i);
    CHECK(!memcmp(A.from, tx, (size_t)n), "%s: the bytes from the Saturn differ", name);
    CHECK(A.justs == 0, "%s: %ld frames said \"just started\"", name, A.justs);
    CHECK(A.down0 == 0, "%s: %ld good frames without \"line up\"", name, A.down0);
    CHECK(A.notc3 == 0 || noise || drop, "%s: %ld frames did not open with C3", name, A.notc3);
    CHECK(A.starts == (long)P2.visits, "%s: %ld starts seen for %ld visits", name, A.starts, (long)P2.visits);
    CHECK(A.hangups == 0, "%s: the adapter was told to hang up", name);
    CHECK(p2_rd(6) & 0x80, "%s: no carrier", name);
    printf("%s_visits_for_%d_bytes_each_way %ld\n%s_failed_visits %ld\n", name, n, (long)P2.visits - visits0, name,
           (long)P2.fails);
}

/* What one direction alone carries per visit. */
static void rates(void)
{
    long v0, i, n = 16000, got = 0, guard;
    static unsigned char pk[16];

    fresh(1, 3);
    A.cd = 1;
    (void)p2_use(P2_AUTO);
    for (i = 0; i < n; i++)
        A.to[A.tot++] = (unsigned char)i;
    v0 = (long)P2.visits;
    for (guard = 0; got < n && guard < 1000000; guard++)
        if (p2_rd(5) & 1)
            (void)p2_rd(0), got++;
    printf("down_only_visits_per_16_bytes_x100 %ld\n", ((long)P2.visits - v0) * 1600 / n);
    v0 = (long)P2.visits;
    for (i = 0; i < n; i += 16)
        CHECK(send_packet(pk, 16), "THRE");
    while (A.fromn < n && guard++ < 2000000)
        (void)p2_rd(5);
    printf("up_only_16_byte_packets_visits_per_16_bytes_x100 %ld\n", ((long)P2.visits - v0) * 1600 / n);
    v0 = (long)P2.visits;
    A.fromn = 0;
    for (i = 0; i < 1000; i++)
        CHECK(send_packet(pk, 1), "THRE");  /* the library's way: a wait for THRE before every byte */
    while (A.fromn < 1000 && guard++ < 3000000)
        (void)p2_rd(5);
    printf("up_only_byte_by_byte_visits_per_byte_x100 %ld\n", ((long)P2.visits - v0) * 100 / 1000);
}

/* A write with no THRE (a wait that ran out): the chunk on the wire is not added to. */
static void no_loss_without_thre(void)
{
    int i;

    fresh(1, 5);
    A.cd = 1;
    (void)p2_use(P2_AUTO);
    for (i = 0; i < 200; i++) {
        p2_wr(0, (unsigned char)i);
        if (i % 3 == 0)
            (void)p2_rd(5);
    }
    for (i = 0; i < 2000 && A.fromn < 200; i++)
        (void)p2_rd(5);
    CHECK(A.fromn == 200, "%ld of 200 arrived", A.fromn);
    for (i = 0; i < 200 && A.from[i] == (unsigned char)i; i++)
        ;
    CHECK(i == 200, "byte %d differs", i);
}

static void carrier_and_dtr(void)
{
    fresh(1, 9);
    (void)p2_use(P2_AUTO);
    CHECK(!(p2_rd(6) & 0x80), "carrier with no call");
    A.cd = 1;
    (void)p2_rd(5), (void)p2_rd(5);
    CHECK(p2_rd(6) & 0x80, "no carrier with a call");
    p2_wr(4, 0x0B);
    (void)p2_rd(5), (void)p2_rd(5);
    CHECK(A.hangups == 0, "DTR high hung up");
    p2_wr(4, 0x00);                 /* &D0: DTR is not the hang-up; a frame without "line up" would be one */
    (void)p2_rd(5), (void)p2_rd(5), (void)p2_rd(5);
    CHECK(A.hangups == 0 && (p2_rd(6) & 0x80) && A.down0 == 0, "DTR low: %ld hang-ups, %ld frames without bit 0",
          A.hangups, A.down0);
    /* the library's detection: a scratch register, IIR, and no reserved bits */
    p2_wr(7, 0xA5);
    CHECK(p2_rd(7) == 0xA5 && p2_rd(2) == 0xC1 && (p2_rd(5) & 0x9F) == 0, "the detection's reads");
}

/* A hook takes over a call: the first frames say "continue", the call stays, a chunk in flight is not lost twice. */
static void takeover(void)
{
    int i;

    fresh(1, 11);
    A.cd = 1;
    (void)p2_use(P2_AUTO);
    for (i = 0; i < 40; i++)
        (void)p2_rd(5);
    CHECK(A.conts >= 1 && A.conts <= 2 && A.justs == 0 && A.hangups == 0, "continue frames %ld", A.conts);
    memset(&P2, 0x5C, sizeof P2);               /* the next program of the disc, its RAM as it finds it */
    A.to[A.tot++] = 0x11;
    (void)p2_use(P2_AUTO);
    for (i = 0; i < 40 && !(p2_rd(5) & 1); i++)
        ;
    CHECK(p2_rd(0) == 0x11 && A.hangups == 0 && A.justs == 0 && (p2_rd(6) & 0x80), "the call across programs");
#ifdef CD0
    fresh(1, 11);
    A.cd = 1;
    CHECK(p2_use(P2_ADAPTER) == 1, "forced");
    CHECK(p2_rd(6) & 0x80, "a hook's first carrier read");
#endif
}

static void unplugged(void)
{
    long i, r0;

    fresh(1, 13);
    A.cd = 1;
    (void)p2_use(P2_AUTO);
    (void)p2_rd(5), (void)p2_rd(5), (void)p2_rd(5);
    CHECK(p2_rd(6) & 0x80, "carrier");
    A.present = 0;
    r0 = A.reads;
    for (i = 0; i < 5000 && (p2_rd(6) & 0x80); i++)
        (void)p2_rd(5), p2_wr(0, 1);
    CHECK(!(p2_rd(6) & 0x80), "an unplugged adapter keeps its carrier");
    printf("unplugged_polls_until_carrier_low %ld\nunplugged_port_reads_until_then %ld\n", i, A.reads - r0);
    r0 = A.reads;
    for (i = 0; i < 1000; i++)
        p2_wr(0, 1);
    CHECK((p2_rd(5) & 0x61) == 0x60 && A.reads == r0, "a dead link still waits");
}

int main(void)
{
    printf("state_bytes %d\n", (int)sizeof P2);
    no_adapter();
    both_ways(0, 0, 0, "clean");
    both_ways(0, 0, 1, "released");
    both_ways(400, 0, 1, "noisy");
    both_ways(0, 9, 0, "dropping");
    rates();
    no_loss_without_thre();
    carrier_and_dtr();
    takeover();
    unplugged();
    if (fails)
        return 1;
    printf("ok\n");
    return 0;
}
