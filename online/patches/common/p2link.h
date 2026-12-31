/* p2link.h - a modem that is an adapter on controller port 2: the 16550's registers, answered from a two-wire link.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * The link (p2_bits, p2_visit: the frame, its turn bits, the start pattern, the loop counts) is ported from SATURNET
 * 0.7.1, Copyright (C) 2026 shurBAYO, GPL-3.0-only: its lb.c (visita, octeto, crc) and dd.c (the line bit). The
 * register face (p2_rd, p2_wr) and the dead-link rule are additions of 2026-12-24 for Aether Online; they are under
 * the same licence (LICENSES/SATURNET.txt). A program that includes this file is a combined work under
 * GPL-3.0-only.
 *
 * Wire (SATURNET's): TH = clock, TR = data out, D1 = data in, D0 = acknowledge, port 2 in SH-2 direct mode.
 *   Saturn:  3C ctl n check | max(n, n') bytes | crc16         ctl: 80 turn, 40 last turn received, 01 line up,
 *                                                              04 this program continues a call (never 02: that
 *                                                              one makes the adapter hang up)
 *   adapter: 5A ctl n check | ...                              ctl: 80, 40, 01 carrier, 02 turns just reset
 * Two things are not SATURNET's: the mark 3C (there C3) and the check (p2_chk). By the mark the adapter knows a game patched for SATURNET from
 * this one and answers each with its own check.
 *
 * One program carries both modems. p2_use(force) chooses, once, at the program's start: P2_AUTO knocks on port 2
 * (P2_KNOCKS frames at most; a whole good frame back is the adapter) and otherwise gives the port back to the SMPC
 * (IOSEL and DDR2 as at power-on) and says "the modem"; P2_MODEM and P2_ADAPTER are the menu's choice, passed down
 * later. A knock that fails costs 8 writes 100 empty loops apart, then at most 1500 reads of the port.
 *
 * Registers answered once the adapter is chosen: RBR/THR (0), LSR (5: DR, THRE and TEMT), MSR (6: DCD, with DSR and
 * CTS); IIR reads C1; the others read back what was written. MCR's DTR is not passed on: every frame says "line up"
 * (the lobby's own setting is &D0, and one frame without that bit makes SATURNET's firmware hang up); a call ends by +++
 * and ATH. An LSR read is where the link
 * runs: one visit when a byte waits to go, or when none is held (not straight after a short answer, as in SATURNET's lb.c).
 * P2_DEAD failed visits in a row (in a game: fields): the carrier reads low and bytes to send are dropped, so no caller's wait loop
 * hangs on an unplugged adapter.
 *
 * P2_CD0: the carrier before the first good visit (a hook continues a call: 1). p2_use clears the state itself, so
 * RAM that was never zeroed is no "just started" on the wire; the caller remembers that it has chosen, in memory that
 * is new each time the program is loaded (a hook's .bss may be the last match's).
 * A chunk the adapter may have taken is never added to (it would count a longer repeat as the same chunk and the
 * added bytes would be lost): a THR write waits for its turn to end. Each way: at most 16 bytes per two visits, as
 * the answer to a chunk comes in the next frame's header.
 *
 * P2_FIELD (a game's hook, p2hook.h): nothing is chosen or knocked for here, and no read or write visits. Bytes wait in a
 * ring each way; p2_pump, called once a field, makes the visits. A visit takes a new chunk from the ring only when the
 * last one is confirmed, and the frame that asks for the receipt carries none of it (each byte takes about 0.2 ms from the
 * game). p2_off: what was written has left, then port 2 is the SMPC's again.
 *
 * P2_HOST: a host test supplies the port (p2_host_wr, p2_host_rd) and no interrupt mask.
 */
#ifndef P2LINK_H
#define P2LINK_H

#ifndef P2_FN
#define P2_FN static __attribute__((unused, noinline))
#endif
#ifndef P2_CD0
#define P2_CD0 1
#endif
#ifdef P2_HOST
void p2_host_wr(int reg, unsigned char v);      /* reg: 0 PDR2, 1 DDR2, 2 IOSEL */
unsigned char p2_host_rd(void);                 /* PDR2 */
#define P2_PDR_W(v)   p2_host_wr(0, (unsigned char)(v))
#define P2_PDR_R()    p2_host_rd()
#define P2_DDR_W(v)   p2_host_wr(1, (unsigned char)(v))
#define P2_IOSEL_W(v) p2_host_wr(2, (unsigned char)(v))
#else
#define P2_SMPC       ((volatile signed char *)0x20100071)      /* one address for the three: PDR2 77, DDR2 7B, IOSEL 7D */
#define P2_PDR_W(v)   (P2_SMPC[6] = (signed char)(v))
#define P2_PDR_R()    P2_SMPC[6]
#define P2_DDR_W(v)   (P2_SMPC[10] = (signed char)(v))
#define P2_IOSEL_W(v) (P2_SMPC[12] = (signed char)(v))
#endif
#ifndef P2_POINT
#define P2_POINT() ((void)0)     /* a host test lets an interrupt in here too */
#endif
#ifndef P2_KNOCKS
#define P2_KNOCKS 3                 /* frames tried before "no adapter" */
#endif
enum { P2_CLK = 0x40, P2_DAT = 0x20, P2_ACK = 1, P2_MAX = 16 };
#ifdef P2_FIELD
#define P2_DEAD 400                 /* fields: 6.7 s, a little longer than the helper gives a hook that waits */
#define P2_COUNTS(until) ((until) != LS_P2_PADS)    /* a wait has more visits than V-BLANK-IN's: they do not count */
#elif !defined P2_COUNTS             /* else the program counts fields too, up to a P2_DEAD of its own */
#define P2_DEAD 300
#define P2_COUNTS(until) 1
#endif
enum { P2_MARK = 0x3C };             /* C3 is SATURNET's: it tells the adapter which check the header has */
enum { P2_AUTO, P2_MODEM, P2_ADAPTER };
#ifndef P2_STATE
#define P2_STATE                    /* where P2 lies; p2_begin and p2_use clear it, so nobody has to before */
#endif
#ifdef P2_FIELD
#ifndef P2_RING
#define P2_RING 64                  /* each way: a power of two, 32 to 128 */
#endif
#ifndef P2_CHUNK
#define P2_CHUNK 16                 /* bytes of a frame at most, each way: 16, or 8 where visits have to be short; the adapter is asked for that by ctl 08 */
#endif
#ifdef LS_P2_HANG                   /* a game that hangs up by itself (p2hook.h ls_p2_hang): bit 0 clear does it */
#define P2_LINEUP ((17 - P2_CHUNK) & ~p2_hung)
#else
#define P2_LINEUP (17 - P2_CHUNK)
#endif
#define P2_BURST 18                 /* what a hook writes after one THRE: its longest packet, 12 bytes of pad */
#define P2_USED(h, t) ((unsigned char)((h) - (t)))
#else
#define P2_LINEUP 1
#endif

typedef signed char p2_byte;       /* the SH-2 takes one from memory in one instruction, an unsigned one in two */
static struct {
#ifdef P2_FIELD
    p2_byte rh, rt, th, tt;                 /* the small ones first: the SH-2 reaches 16 bytes from a pointer */
    p2_byte hold;                           /* the wait after each bit */
    p2_byte busy;                           /* the adapter may be in the middle of a frame */
    p2_byte full;                           /* the last frame down held all it may */
    p2_byte sent;                           /* tb's first nout bytes left whole: the next frame brings their receipt and takes the next along */
#else
    unsigned char rx[P2_MAX], rn, rl, out[P2_MAX];
    p2_byte more;                           /* a byte was written since the last look at LSR */
    unsigned char other;                    /* knocks an adapter answered that does not know this header: older firmware */
#endif
    p2_byte nout, tseq, rseq, cd, ready, brief, clk;
    p2_byte seen, lcr, wire;                /* a good visit has run; LCR (DLAB); out[] was offered */
    unsigned char sh[8];                    /* the registers that only read back */
    unsigned short bad;                     /* failed visits in a row */
    unsigned long visits, fails;            /* counted for the rig */
    p2_byte on;                             /* the adapter is the modem */
#ifdef P2_FIELD
    unsigned char rb[P2_RING], tb[P2_RING];
#endif
} P2 P2_STATE;

/* The two waits of a bit, in turns of p2_pause (4 cycles): our data to the clock's edge, and the adapter's answer to our look at
 * its data. In a game (P2_FIELD) they are short from the start, 8 and P2_LEAST. Neither has to
 * wait for the adapter: it reads the clock first and then our data, and its own data has stood for 4 us when it answers (the firmware's
 * apply_modem.py, aw_wire.h AW_WIRE_SETTLE_US). A bad frame brings back what every cable has held, 25 and P2_CALM, the next one 100; within 64 visits it tries the short ones again. */
#ifndef P2_START
#define P2_START 100                /* between the start's falls */
#endif
#ifndef P2_SETUP
#define P2_SETUP 25
#define P2_CALM 40
#define P2_LEAST 10
#endif

#ifdef P2_FIELD
#define P2_DATA (P2.hold < P2_CALM ? 8 : P2_SETUP)
#endif

#ifdef P2_HOST
#ifndef P2_UNMASK
#define p2_mask() 0ul
#define P2_UNMASK(sr) (void)(sr)
#endif
#else
P2_FN unsigned long p2_mask(void)
{
    unsigned long sr;

    __asm__ volatile("stc sr,%0" : "=r"(sr));
    __asm__ volatile("ldc %0,sr" : : "r"(sr | 0xF0) : "memory");
    return sr;
}

#define P2_UNMASK(sr) __asm__ volatile("ldc %0,sr" : : "r"(sr) : "memory")
#endif

P2_FN void p2_pause(int n)
{
    do
        __asm__ volatile("");
    while (--n);
}

P2_FN int p2_crc(int c, int b)
{
    int k;

    c ^= b << 8;
    for (k = 8; k; k--) {
        c <<= 1;
        if (c & 0x10000)
            c ^= 0x11021;
    }
    return c;
}

/* The header's check. Each bit of ctl and n changes two of its bits or more, no two bits the same ones: one or two wrong bits are always seen.
 * (In SATURNET it is ~(ctl^n), which misses the same bit wrong in ctl and check.) AF: then the two are never equal for a ctl that occurs. */
P2_FN unsigned char p2_chk(unsigned char a, unsigned char n)
{
    return (unsigned char)(a ^ (a << 1 | a >> 7) ^ n ^ n << 2 ^ 0xAF);
}

/* A visit is over at picture line UNTIL, whatever the adapter does (p2hook.h): it cuts itself off then. P2_EVER: it may last. */
#define P2_EVER 224
#ifdef LS_P2_LINE
P2_FN int p2_over(int until)
{
    int at = LS_P2_LINE();

    return at >= until && at < P2_EVER;
}
#else
#define p2_over(until) ((void)(until), 0)
#endif

#ifdef P2_FIELD
/* p2_crc's step for one bit, D not 0 or 0: the checksum is made in the waits. Only C's low 16 bits count. */
P2_FN unsigned p2_crc1(unsigned c, int d)
{
    c <<= 1;
    if (!(c & 0x10000) != !d)
        c ^= 0x11021;
    return c;
}
#endif

/* One byte each way, MSB first; -1: the adapter did not follow the clock, or visit ME was cut off. */
#ifdef P2_FIELD
/* The clock is high when a byte begins: after bit B's edge it is B's last bit, and so is the adapter's answer. SUM: the checksums up and
 * down, with this byte. */
P2_FN int p2_bits(int s, unsigned long me, int until, unsigned *sum)
{
    int r = 0, b, data = P2_DATA;

    if (p2_over(until))
        return -1;

    for (b = 8; b; b--) {
        int d = s & 0x80 ? P2_DAT : 0, w = b & 1 ? d : d | P2_CLK, t = 1500;

        s <<= 1;
        if (P2.visits != me)
            return -1;
        P2_PDR_W(w);
        p2_pause(data);
        P2_PDR_W(w ^ P2_CLK);
        sum[0] = p2_crc1(sum[0], d);        /* while the adapter takes the bit: 5 us and more */
        if (b < 8)
            sum[1] = p2_crc1(sum[1], r & 1);        /* the one before */
        while ((P2_PDR_R() ^ b) & P2_ACK)
            if (!--t || (!(t & 31) && p2_over(until)))
                return -1;
        p2_pause(P2.hold);
        r = r << 1 | (P2_PDR_R() >> 1 & 1);
    }
    sum[1] = p2_crc1(sum[1], r & 1);
    return r;
}
#else
P2_FN int p2_bits(int s, unsigned long me, int until)
{
    int r = 0, b;

    if (p2_over(until))
        return -1;

    for (b = 8; b; b--) {
        int d = s & 0x80 ? P2_DAT : 0, t = 1500;

        s <<= 1;
        if (P2.visits != me)
            return -1;
        P2_PDR_W(P2.clk | d);
        p2_pause(P2_SETUP);
        P2.clk ^= P2_CLK;
        P2_PDR_W(P2.clk | d);
        while (((P2_PDR_R() & P2_ACK) != 0) != (P2.clk != 0))
            if (!--t || (!(t & 31) && p2_over(until)))
                return -1;
        p2_pause(100);
        r = r << 1 | (P2_PDR_R() >> 1 & 1);
    }
    return r;
}
#endif

/* One frame each way. 1: a whole good frame. The caller has the interrupts masked, or lets one in that makes a visit of its own
 * (p2hook.h): the visit it cut off then leaves the port alone and has never happened. What it carried goes again: its bytes
 * stay in the ring, and the adapter keeps its own until their receipt. So taking from the ring and putting into it are not cut. */
P2_FN int p2_visit(int until)
{
    unsigned char in[P2_MAX + 6], sal[4];
    int i, r, n = P2.nout, L = P2_MAX, good = 0, ahead = 0;
#ifdef P2_FIELD
    int at, live;                           /* where this frame's bytes are in tb; how many of them the adapter takes, unconfirmed yet */
#endif
#ifdef P2_FIELD
    unsigned sum[2] = { 0xffff, 0xffff }, was[2];
#else
    unsigned cs = 0xffff, ce = 0xffff;
#endif

    unsigned long sr = p2_mask(), me = ++P2.visits;

#ifdef P2_FIELD
    at = P2.tt;
    if (P2.sent)                            /* the next bytes, under the turn after: an adapter without the first knows it and drops them */
        at += n, n = 0, ahead = 0x80;
    if (!n)                                 /* else the same bytes again, no more: the adapter may have them */
        n = P2_USED(P2.th, at);
    if (n > P2_CHUNK)
        n = P2_CHUNK;
    P2_POINT();
    if (!ahead)
        P2.nout = (p2_byte)n;
    live = n;
    P2.busy = 1;
#endif
    sal[0] = P2_MARK;
    sal[1] = (unsigned char)((P2.tseq ^ ahead) | (P2.rseq & 0x80) >> 1 | P2_LINEUP | (P2.ready ? 0 : 4));     /* bit 0 clear would hang up */
    sal[2] = (unsigned char)n;
    sal[3] = p2_chk(sal[1], (unsigned char)n);
#ifndef P2_FIELD
    if (n && P2.ready)
        P2.wire = 1;                        /* from here the adapter may hold it, whatever comes back */
#endif
#ifndef P2_FIELD
    P2.clk = P2_CLK;
#endif
    P2_IOSEL_W(2);
    P2_PDR_W(P2_CLK | P2_DAT);
    P2_DDR_W(P2_CLK | P2_DAT);
    P2_UNMASK(sr);
    for (i = 8; i; i--) {                   /* TR falls four times with TH high: a frame starts */
        if (P2.visits != me)
            return 0;
        P2_PDR_W(P2_CLK | (i & 1) << 5);
        p2_pause(P2_START);
    }
    for (i = 1500; !(P2_PDR_R() & P2_ACK);)
        if (!--i || (!(i & 31) && p2_over(until)))
            goto failed;
    for (i = 0; i < L + 6; i++) {
        int s = 0;

        if (i < n + 4) {
#ifdef P2_FIELD
            s = i < 4 ? sal[i] : P2.tb[(at + i - 4) & (P2_RING - 1)];
#else
            s = i < 4 ? sal[i] : P2.out[i - 4];
            cs = (unsigned)p2_crc((int)cs, s);
#endif
        } else if (i >= L + 4)                  /* its high byte, then its low one */
#ifdef P2_FIELD
            s = (int)(i == L + 4 ? sum[0] >> 8 : sum[0]);
        was[0] = sum[0], was[1] = sum[1];
        r = p2_bits(s, me, until, sum);
        if (i >= n + 4)
            sum[0] = was[0];
#else
            s = (int)(cs >> 8), cs <<= 8;
        r = p2_bits(s, me, until);
#endif
        if (r < 0)
            goto failed;
        in[i] = (unsigned char)r;
        if (i == 3) {
            if (in[0] != 0x5A || p2_chk(in[1], in[2]) != in[3] || in[2] > P2_MAX)
                goto failed;
            L = in[2] > n ? in[2] : n;
#ifdef P2_FIELD
            /* Now, not at the end: the adapter takes this frame's bytes only then, and if the visit is cut off in between, the
             * next header could mean the first bytes and these, or neither. Only the header's own check stands behind
             * it here (p2_chk). */
            P2_POINT();
            (void)p2_mask();
            if (P2.visits == me && P2.ready && P2.nout) {
                P2.sent = 0;
                live = 0;
                if (!((in[1] << 1 ^ P2.tseq) & 0x80)) {
                    P2.tt += P2.nout;
                    P2.tseq ^= 0x80;
                    if (ahead)
                        live = n;
                    P2.nout = (p2_byte)live;
                } else if (!ahead)
                    live = n;
            }
            P2_UNMASK(sr);
#endif
        }
#ifdef P2_FIELD
        if (i >= 4 && i >= in[2] + 4 && i < L + 4)
            sum[1] = was[1];
    }
    if (sum[1] & 0xffff)
#else
        if (i < 4 || i < in[2] + 4 || i >= L + 4)       /* over its own two bytes too: then nothing is left */
            ce = (unsigned)p2_crc((int)ce, r);
    }
    if (ce & 0xffff)
#endif
        goto failed;
    P2_POINT();
    good = 1;
failed:
    (void)p2_mask();
    if (P2.visits != me) {
        P2_UNMASK(sr);
        return 0;
    }
    if (!good)
        goto end;
#ifdef P2_FIELD
    P2.busy = 0;
#endif
    if (!P2.ready) {
        P2.ready = in[1] & 2;
        goto end;
    }
    P2.cd = in[1] & 1;
    P2.seen = 1;
#ifdef P2_FIELD
    P2.sent = live != 0;
    P2.full = LS_P2_FULL && in[2] >= P2_CHUNK;
#else
    if (P2.nout && !((in[1] << 1 ^ P2.tseq) & 0x80)) {
        P2.nout = P2.wire = 0;
        P2.tseq ^= 0x80;
    }
#endif
#ifdef P2_FIELD
    if (in[2] && ((in[1] ^ P2.rseq) & 0x80) && P2_USED(P2.rh, P2.rt) <= P2_RING - P2_MAX) {
        for (i = 0; i < in[2]; i++)
            P2.rb[P2.rh++ & (P2_RING - 1)] = in[4 + i], P2_POINT();
#else
    if (in[2] && ((in[1] ^ P2.rseq) & 0x80) && !P2.rn) {
        for (i = 0; i < in[2]; i++)
            P2.rx[i] = in[4 + i];
        P2.rn = in[2];
        P2.rl = 0;
#endif
        P2.rseq ^= 0x80;
    }
end:
    P2_PDR_W(P2_CLK | P2_DAT);
    if (good) {
        P2.bad = 0;
#ifdef P2_FIELD
        if (!(P2.visits & 63))
            P2.hold = P2_LEAST;             /* one bad frame in 300 is usual on a good cable, and says nothing about it */
#endif
    } else {
        P2.fails++;
#ifndef P2_FIELD
        P2.other += !P2.on && i > 0 && in[0] == 0x5A;       /* only a knock tells: a call has frames cut short too */
#endif
#ifdef P2_FIELD
        if (P2.hold < 100 && !p2_over(until))   /* a visit cut off by the line says nothing about the cable */
            P2.hold = P2.hold < P2_CALM ? P2_CALM : 100;
#endif
        if (P2_COUNTS(until) && P2.bad < P2_DEAD && ++P2.bad == P2_DEAD) {
            P2.cd = 0;
            P2.seen = 1;
            P2.nout = P2.wire = 0;
#ifdef P2_FIELD
            P2.sent = 0;
#endif
        }
    }
    P2_UNMASK(sr);
    return good;
}

/* Port 2 is the SMPC's again (IOSEL and DDR2 as at power-on). */
P2_FN void p2_give(void)
{
    P2_DDR_W(0);
    P2_IOSEL_W(0);
}

#ifndef P2_FIELD
/* The choice (the header). 1: the adapter is the modem. */
P2_FN int p2_use(int force)
{
    unsigned long sr = p2_mask();
    unsigned char *p = (unsigned char *)&P2;
    int n = (int)sizeof P2;

    while (n--)
        *p++ = 0;
    if (force == P2_ADAPTER)
        P2.on = 1;
    else if (force == P2_AUTO)
        for (n = P2_KNOCKS; n && !P2.on; n--)
            P2.on = (p2_byte)p2_visit(P2_EVER);
    if (P2.on || P2.other < P2_KNOCKS)
        P2.other = 0;                       /* every knock, or it was a bad one */
    if (!P2.on && force != P2_MODEM)        /* a modem choice never touched it */
        p2_give();
    P2.fails = P2.bad = 0;
    P2_UNMASK(sr);
    return P2.on;
}

/* A 16550 register read (reg 0-7). */
P2_FN unsigned char p2_rd(int reg)
{
    unsigned long sr = p2_mask();
    unsigned char v, room = 0;

    if (reg == 5) {                         /* LSR */
        if (P2.bad == P2_DEAD)              /* a dead link costs no more visits: p2_use is the way back */
            P2.nout = P2.wire = 0;
        else if (P2.more && !P2.wire && P2.nout < P2_MAX) {      /* a writer that asks before each byte fills the frame */
            P2.more = 0;
            room = 0x20;
        } else if (P2.nout || !P2.rn) {
            if (!P2.nout && P2.brief) {
                P2.brief = 0;
            } else {
                (void)p2_visit(P2_EVER);
                P2.brief = P2.rn && P2.rn < P2_MAX;
            }
        }
        v = (unsigned char)((P2.rn ? 1 : 0) | (P2.nout ? room : 0x60));
    } else if (reg == 0 && !(P2.lcr & 0x80)) {      /* RBR */
        v = 0;
        if (P2.rn) {
            v = P2.rx[P2.rl++];
            P2.rn--;
        }
    } else if (reg == 6) {                  /* MSR */
        while (!P2.seen)                    /* answered on the second good visit at the latest; a link that is dead has been seen too */
            (void)p2_visit(P2_EVER);
        v = (unsigned char)(0x30 | ((P2.seen ? P2.cd : P2_CD0) ? 0x80 : 0));
    } else if (reg == 2) {                  /* IIR: FIFOs on, nothing pending */
        v = 0xC1;
    } else {
        v = P2.sh[reg & 7];
    }
    P2_UNMASK(sr);
    return v;
}

/* A 16550 register write. THR: the byte is queued; a full queue is visited out first (a bounded wait, then dropped). */
P2_FN void p2_wr(int reg, unsigned char v)
{
    unsigned long sr = p2_mask();

    if (reg == 0 && !(P2.lcr & 0x80)) {
        int t = 4 * P2_DEAD;                /* an adapter that answers and never takes the bytes ends the wait too */

        while ((P2.wire || P2.nout == P2_MAX) && P2.bad < P2_DEAD && --t)
            (void)p2_visit(P2_EVER);
        if (!P2.wire && P2.nout < P2_MAX)
            P2.out[P2.nout++] = v, P2.more = 1;
    } else {
        P2.sh[reg & 7] = v;
        if (reg == 3)
            P2.lcr = v;
    }
    P2_UNMASK(sr);
}

/* The program is done with the link: the port is handed back and the adapter keeps its call. */
P2_FN void p2_off(void)
{
    unsigned long sr = p2_mask();

    if (!P2.rn)                             /* what was read is confirmed: the next program does not get it again */
        (void)p2_visit(P2_EVER);
    p2_give();
    P2.on = 0;
    P2_UNMASK(sr);
}
#else
/* P2_FIELD, a game's hook: the visits run once a field at p2_pump's place and nowhere else; the registers are answered
 * from the rings and the last visit. */
#ifndef P2_VISITS
#define P2_VISITS 1                 /* a field: 480 bytes a second each way, each */
#endif

P2_FN void p2_begin(void)
{
    unsigned char *p = (unsigned char *)&P2;
    int n = (int)sizeof P2;

    while (n--)
        *p++ = 0;
    P2.on = 1;
    P2.hold = P2_LEAST;
}

/* The bytes no frame has carried yet; a whole chunk more if the adapter's last one was full: it may hold more. */
P2_FN int p2_left(void)
{
    return P2_USED(P2.th, P2.tt) - (P2.sent ? P2.nout : 0) + (P2.full ? P2_CHUNK : 0);
}

/* Interrupts masked, in V-blank. MORE(): there is time for another visit. One follows at once while bytes are left, three in all.
 * None where the visits are over at line 24: a second one never came to its end there, and the adapter stood in the open frame until
 * the next field. When that had no visit (NiGHTS), the game had the port back and read a pad off it.
 * LS_P2_AFTER: V-BLANK-OUT has been, so none is made once more for it. */
P2_FN void p2_pump(int until)
{
    int n = P2_VISITS, most = LS_P2_UNTIL < 50 ? 1 : 3;

    do {
        if (P2.bad == P2_DEAD)
            break;
        if (!p2_visit(until) && LS_P2_LATE && !LS_P2_AFTER && P2.bad == 1)
            n++;                    /* once more: V-BLANK-OUT may come at this same place in every field */
    } while (--most && ((!LS_P2_AFTER && --n > 0) || (LS_P2_LATE && p2_left())) && P2_MORE() && !p2_over(until));
}

P2_FN unsigned char p2_rd(int reg)
{
    unsigned char v;

    if (reg == 5) {
        if (P2.bad == P2_DEAD)
            P2.tt = P2.th;
        v = (unsigned char)((P2.rh != P2.rt) | (P2_USED(P2.th, P2.tt) > P2_RING - P2_BURST ? 0 :
                                                P2.th != P2.tt ? 0x20 : 0x60));
    } else if (reg == 0) {
        v = P2.rb[P2.rt & (P2_RING - 1)];           /* taken, then its place given up: the visit fills it */
        __asm__ volatile("" : : : "memory");
        if (P2.rh != P2.rt)
            P2.rt++;
    } else
        v = !P2.seen || P2.cd ? 0xB0 : 0x30;        /* MSR: a hook takes over a call that is up */
    return v;
}

/* THR; a full ring drops the byte (its writer waited for THRE, a bounded time). */
P2_FN void p2_wr(unsigned char v)
{
    if (P2_USED(P2.th, P2.tt) < P2_RING) {
        P2.tb[P2.th & (P2_RING - 1)] = v;
        __asm__ volatile("" : : : "memory");         /* in the ring before the visit may take it */
        P2.th++;
    }
}

/* What was written leaves (a chunk takes two visits), and a frame that was cut off is followed by a whole one: the adapter is at
 * rest. Then the port is handed back; the adapter keeps its call. */
P2_FN void p2_off(void)
{
    int n = 2 * (P2_RING / 8) + 3;

    while (n-- && P2.bad < 8 && (P2.busy || P2.th != P2.tt))
        (void)p2_visit(P2_EVER);
    P2.visits++;                    /* a visit this came in on is over */
    p2_give();
    P2.on = 0;
}
#endif

#endif
