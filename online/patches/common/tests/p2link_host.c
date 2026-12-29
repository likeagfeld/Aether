/* p2link_host.c - ../p2link.h on the host, against a model of the adapter's side of the link.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * The model: p2_adapter_model.h.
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
#define P2_DEAD 300
static int failed_visit(void);
#define P2_COUNTS(until) failed_visit()
#include "../p2link.h"

#include "p2_adapter_model.h"

static int fails;
static int still;                       /* so many visits fail, then the adapter is back */
static int failed_visit(void)
{
    if (still && !--still)
        A.present = 1;
    return 1;
}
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
    CHECK(A.notc3 == 0 || noise || drop, "%s: %ld frames did not open with the mark", name, A.notc3);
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
    CHECK((long)P2.visits - v0 <= 150, "%ld visits for 1000 bytes written one by one", (long)P2.visits - v0);
    v0 = (long)P2.visits;
    A.fromn = 0;
    CHECK(send_packet(pk, 1), "THRE");
    for (i = 0; i < 3 && !A.fromn; i++)
        (void)p2_rd(5);
    CHECK(A.fromn == 1, "a last byte has not left after three looks");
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
            (void)p2_rd(5), (void)p2_rd(5);     /* the first look after a write makes no visit */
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

/* The program after a game asks for the call just as the adapter stands still: "no carrier" would make it dial, with the call still up. */
static void still_at_the_first_question(void)
{
    int n;

    for (n = 1; n < 280; n += 9) {
        fresh(1, 21);
        A.cd = 1;
        CHECK(p2_use(P2_AUTO) == 1, "not found");
        A.present = 0, still = n;
        CHECK(p2_rd(6) & 0x80, "still for %d visits: the call is taken for over", n);
        CHECK(A.hangups == 0 && A.justs == 0, "hung up");
    }
    fresh(1, 21);
    A.cd = 1;
    (void)p2_use(P2_AUTO);
    A.present = 0, still = 0;
    CHECK(!(p2_rd(6) & 0x80), "gone for good, and it has a carrier");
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
    for (i = 0; i < 3; i++)
        CHECK((p2_rd(5) & 0x61) == 0x60 && A.reads == r0, "a dead link still waits");
}

/* One and two wrong bits in a header, every one of them, each way, in a call with bytes both ways: nobody takes a receipt, a count or a
 * carrier from it. */
static void wrong_bits(void)
{
    int way, i, j, took = 0;

    for (way = 0; way < 2; way++)
        for (i = 0; i < 24; i++)
            for (j = i; j < 24; j++) {
                unsigned m = 1u << i | 1u << j;
                long good;
                int cd, tseq, rseq, nout, rn;

                fresh(1, 3);
                A.cd = 1;
                (void)p2_use(P2_AUTO);
                (void)p2_rd(5), (void)p2_rd(5), (void)p2_rd(5);
                A.to[A.tot++] = 0x42;
                p2_wr(0, 0x24);
                A.hurt = 1, A.hurt_down = way ? 0 : m, A.hurt_up = way ? m : 0;
                good = A.frames, cd = P2.cd, tseq = P2.tseq, rseq = P2.rseq, nout = P2.nout, rn = P2.rn;
                if (way) {
                    (void)p2_visit(P2_EVER);
                    took += A.frames != good;
                } else
                    took += p2_visit(P2_EVER) || P2.cd != cd || P2.tseq != tseq || P2.rseq != rseq || P2.nout != nout || P2.rn != rn;
                A.hurt = 0;
            }
    CHECK(!took, "%d headers with one or two wrong bits were taken", took);
}

/* A firmware that knows only the old frame: no half work, and the program can tell it from an empty port. */
static void an_old_firmware(void)
{
    int i;

    fresh(1, 5);
    A.only = 0xC3;
    CHECK(p2_use(P2_AUTO) == 0 && A.frames == 0, "an adapter with the old frame was chosen");
    CHECK(P2.other, "an adapter with the old frame looks like an empty port");
    CHECK(A.ddr == 0 && A.iosel == 0, "port 2 was not handed back");
    A.only = 0;
    CHECK(p2_use(P2_AUTO) == 1 && !P2.other && A.newf > 0 && A.oldf == 0, "a firmware with both frames");
    fresh(0, 5);
    CHECK(p2_use(P2_AUTO) == 0 && !P2.other, "an empty port looks like an old adapter");
    fresh(1, 5);                                    /* a bad cable now and then is not an old adapter */
    A.hurt = 1, A.hurt_down = 0x010000;
    i = p2_visit(P2_EVER);
    A.hurt = 0;
    CHECK(!i && p2_use(P2_AUTO) == 1 && !P2.other, "one bad header looks like an old adapter");
    fresh(1, 5);                                    /* one that was found, then a frame cut short: the player would look for an update */
    CHECK(p2_use(P2_AUTO) == 1, "not found");
    A.hurt = 1, A.hurt_down = 0x010000;
    i = p2_visit(P2_EVER);
    A.hurt = 0;
    CHECK(!i && !P2.other, "a frame cut short in a call looks like an old adapter");
    fresh(1, 5);
    A.only = 0xC3, A.skip = P2_KNOCKS - 1;
    CHECK(p2_use(P2_AUTO) == 0 && !P2.other, "an old adapter is told from one knock of %d", P2_KNOCKS);
}

/* A frame as a game patched for SATURNET sends it (C3, the old check), without bytes. 1: the answer is a good one of that kind. */
static int an_old_frame(unsigned char ctl)
{
    unsigned char up[6] = { 0xC3, ctl, 0, (unsigned char)~ctl }, down[22];
    unsigned c = crc16(up, 4);
    int i, b, clk = 1, L = 0;

    up[4] = (unsigned char)(c >> 8), up[5] = (unsigned char)c;
    p2_host_wr(2, 2), p2_host_wr(0, 0x60), p2_host_wr(1, 0x60);
    for (i = 8; i; i--)
        p2_host_wr(0, (unsigned char)(0x40 | (i & 1) << 5));
    for (i = 0; i < L + 6; i++) {
        int v = i < 4 ? up[i] : i < L + 4 ? 0 : up[i - L];

        for (b = 7, down[i] = 0; b >= 0; b--) {
            clk ^= 1;
            p2_host_wr(0, (unsigned char)(clk << 6 | (v >> b & 1) << 5));
            down[i] = (unsigned char)(down[i] << 1 | (p2_host_rd() >> 1 & 1));
        }
        if (i == 3) {
            if (down[0] != 0x5A || down[3] != (unsigned char)~(down[1] ^ down[2]) || down[2] > 16)
                return 0;
            L = down[2];
        }
    }
    return crc16(down, 4 + L) == (unsigned)(down[L + 4] << 8 | down[L + 5]);
}

/* The console is reset from one kind of game into the other, and the adapter knows nothing of it; wrong bits in the mark on the way. */
static void one_kind_after_the_other(void)
{
    int k, i, good = 0;

    fresh(1, 21);
    A.cd = 1;
    for (k = 0; k < 40; k++) {
        CHECK(p2_use(P2_AUTO) == 1, "turn %d: a new disc after an old game", k);
        for (i = 0; i < 5; i++)
            (void)p2_rd(5);
        CHECK(P2.bad == 0, "turn %d: the new disc's frames", k);
        for (i = 0; i < 5; i++)
            good += an_old_frame(0x05);
    }
    CHECK(good == 200 && A.oldf == 200 && A.bad == 0, "%d good answers to 200 old frames, %ld bad", good, A.bad);
    for (i = 1; i < 256; i++) {                     /* every other mark but the two is refused, nothing changes */
        long f = A.frames;

        A.mark = i;
        (void)p2_visit(P2_EVER);
        A.mark = 0;
        CHECK(A.frames == f, "mark 3C with %02X wrong was taken", i);
        CHECK(p2_visit(P2_EVER), "the frame after a wrong mark (%02X)", i);
    }
}

int main(void)
{
    wrong_bits();
    an_old_firmware();
    one_kind_after_the_other();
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
    still_at_the_first_question();
    unplugged();
    if (fails)
        return 1;
    printf("ok\n");
    return 0;
}
