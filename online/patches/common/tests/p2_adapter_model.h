/* p2_adapter_model.h - the adapter's side of the link for the host tests of ../p2link.h and ../p2hook.h.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * It (look, bit, prepare, close) follows SATURNET 0.7.1's enlace2.h and modem.h, Copyright (C) 2026 shurBAYO,
 * GPL-3.0-only, as read: the frame opens on the third fall of TR with TH high, a bit is taken on each change of TH,
 * the answer to a chunk goes out in the next frame's header. It is a test's stand-in, not SATURNET's firmware. */
enum { M_MAX = 16 };
static struct {
    int present, open, clk, dat, falls, bits, n, ret, ack;
    unsigned char in, out, up[M_MAX + 6], down[M_MAX + 6], pend[M_MAX];
    int deaf;                                   /* so many whole frames from now are bad to the adapter and good to the Saturn */
    int pendn, seq, seen, fresh, cd;
    unsigned char to[70000], from[70000];       /* to the Saturn (a queue), from it (a record) */
    long tot, toh, fromn;
    long carried;                               /* data bytes the Saturn's good frames held, repeats too */
    long frames, bad, starts, hangups, justs, conts, down0, notc3;
    int release;                                /* SATURNET's lines go back to 1 between frames (5 ms after a close) */
    int skip;                                   /* so many starts from now are not seen */
    int noise, drop;                            /* one answer bit in `noise` is flipped, and one data bit from the Saturn; one frame in `drop` not seen */
    unsigned char ddr, iosel, pdr;
    long writes, reads;
    unsigned rnd;
    int only;                                   /* a firmware that knows only the old frames (0xC3), or only the new (0x3C); 0: both */
    int hurt;                                   /* > 0: these bits of the next header are wrong: a mask over ctl, n, check; to the Saturn, or up */
    unsigned hurt_down, hurt_up;
    int mark;                                   /* these bits of the Saturn's next marks are wrong */
    long newf, oldf;                            /* good frames of each kind */
    int small;                                  /* the Saturn's last good header asked for 8 bytes at most (ctl 08) */
    int ahead;                                  /* 1: new bytes in every frame, before the last ones' receipt (our firmware); 0: a full frame goes twice */
    long gone;                                  /* > 0: after so many bits from now the adapter stands still, its lines as they are */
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

/* A header's check, by the Saturn's mark. */
static unsigned char check_of(int mark, unsigned char a, unsigned char n)
{
    if (mark == 0xC3)
        return (unsigned char)~(a ^ n);
    return (unsigned char)(a ^ (unsigned char)(a << 1 | a >> 7) ^ n ^ n << 2 ^ 0xAF);
}

/* The Saturn's mark has come: the answer's check and CRC are of its kind. */
static void kind(int mark)
{
    unsigned c;

    A.down[3] = check_of(mark, A.down[1], A.down[2]);
    c = crc16(A.down, 4 + A.pendn);
    A.down[M_MAX + 4] = (unsigned char)(c >> 8);
    A.down[M_MAX + 5] = (unsigned char)c;
}

static void prepare(void)
{
    if (!A.pendn && A.toh != A.tot) {
        while (A.pendn < (A.small ? 8 : M_MAX) && A.toh != A.tot)
            A.pend[A.pendn++] = A.to[A.toh++];
        A.seq ^= 0x80;
    }
    A.down[0] = 0x5A;
    A.down[1] = (unsigned char)(A.seq | A.seen >> 1 | (A.fresh ? 2 : 0) | (A.cd ? 1 : 0));
    A.down[2] = (unsigned char)A.pendn;
    memcpy(A.down + 4, A.pend, (size_t)A.pendn);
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

    if (A.deaf && A.deaf--) {
        A.bad++;
        return;
    }
    if (n != L + 6 || k > M_MAX || check_of(A.up[0], A.up[1], (unsigned char)k) != A.up[3] ||
        crc16(A.up, 4 + k) != (unsigned)(A.up[L + 4] << 8 | A.up[L + 5])) {
        A.bad++;
        return;
    }
    A.frames++;
    A.up[0] == 0xC3 ? A.oldf++ : A.newf++;
    A.carried += A.up[2];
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
    if (A.ahead && A.down[2])                   /* no bad frames with it */
        A.pendn = 0;
    if (k && (A.up[1] & 0x80) != A.seen) {
        A.seen ^= 0x80;
        for (i = 0; i < k; i++)
            A.from[A.fromn++] = A.up[4 + i];
    }
}

static void shut(void)
{
    A.open = 0;                     /* SATURNET's lines are let go 5 ms later: here they stay until the next start */
}

static void bit(int c, int d)
{
    if (A.noise && A.n > 3 && !rnd(A.noise))
        d ^= 1;                                 /* the frame is good to the Saturn and not to the adapter */
    A.in = (unsigned char)(A.in << 1 | d);
    A.ret = A.out >> 7;
    if (A.noise && !rnd(A.noise))
        A.ret ^= 1;
    A.out = (unsigned char)(A.out << 1);
    A.ack = c;
    if (++A.bits < 8)
        return;
    A.bits = 0;
    if (!A.n)
        A.in ^= (unsigned char)A.mark;
    if (A.hurt && A.n && A.n < 4)
        A.in ^= (unsigned char)(A.hurt_up >> (24 - 8 * A.n));
    A.up[A.n++] = A.in;
    if (A.n == 1 && ((A.in != 0xC3 && A.in != 0x3C) || (A.only && A.in != A.only))) {
        A.bad++, A.notc3++;
        shut();
        return;
    }
    if (A.n == 4 && (A.up[2] > M_MAX || check_of(A.up[0], A.up[1], A.up[2]) != A.up[3])) {
        A.bad++;
        shut();
        return;
    }
    if (A.n == 1)
        kind(A.in);
    if (A.n == 4)
        A.small = A.up[1] & 8;
    if (A.n >= 4 && A.n == (A.down[2] > A.up[2] ? A.down[2] : A.up[2]) + 6) {
        int n = A.n;

        A.n = 0;
        A.open = 0;                 /* the last bit's lines stay until the next start */
        close_frame(n);
        return;
    }
    A.out = out_at(A.n);
    if (A.hurt && A.n < 4)
        A.out ^= (unsigned char)(A.hurt_down >> (24 - 8 * A.n));
}

static void look(int c, int d)
{
    if (A.gone && A.gone > 1 && c != A.clk && A.open)
        A.gone--;
    if (A.gone == 1)
        return;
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
            if ((A.skip && A.skip--) || (A.drop && !rnd(A.drop))) {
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
#ifdef P2_NEST
    P2_NEST();
#endif
#ifdef P2_CLOCK
    (void)P2_CLOCK(1, reg == 0 && (v >> 6 & 1) != A.clk);
#endif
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
#ifdef P2_CLOCK
    if (P2_CLOCK(0, 0))             /* the acknowledge is still on its way */
        return (unsigned char)((A.pdr & 0x60) | 0x1C | A.ret << 1 | !A.ack);
#endif
    return (unsigned char)((A.pdr & 0x60) | 0x1C | A.ret << 1 | A.ack);
}
