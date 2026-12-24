/* p2link.h - a modem that is an adapter on controller port 2: the 16550's registers, answered from a two-wire link.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * The link (p2_bits, p2_visit: the frame, its turn bits, the start pattern, the loop counts) is ported from SATURNET
 * 0.7.1, Copyright (C) 2026 shurBAYO, GPL-3.0-only: its lb.c (visita, octeto, crc) and dd.c (the line bit). The
 * register face (p2_rd, p2_wr) and the dead-link rule are additions of 2026-12-24 for Aether Online; they are under
 * the same licence (its text: p2link.LICENSE). A program that includes this file is a combined work under
 * GPL-3.0-only.
 *
 * Wire (his): TH = clock, TR = data out, D1 = data in, D0 = acknowledge, port 2 in SH-2 direct mode.
 *   Saturn:  C3 ctl n ~(ctl^n) | max(n, n') bytes | crc16      ctl: 80 turn, 40 last turn received, 01 line up,
 *                                                              04 this program continues a call (never 02: that
 *                                                              one makes the adapter hang up)
 *   adapter: 5A ctl n ~(ctl^n) | ...                           ctl: 80, 40, 01 carrier, 02 turns just reset
 * Registers answered: RBR/THR (0), LSR (5: DR, THRE and TEMT), MSR (6: DCD, with DSR and CTS), MCR (4: DTR, written);
 * IIR reads C1; the others read back what was written. An LSR read is where the link runs: one visit when a byte
 * waits to go, or when none is held (not straight after a short answer, as his lb.c). P2_DEAD failed visits in a row:
 * the carrier reads low and bytes to send are dropped, so no caller's wait loop hangs on an unplugged adapter.
 *
 * P2_CD0: the carrier before the first good visit (a hook continues a call: 1). The state clears itself at the first
 * register access (its mark is not there yet), so RAM that was never zeroed is no "just started" on the wire.
 * A chunk the adapter may have taken is never added to (it would count a longer repeat as the same chunk and the
 * added bytes would be lost): a THR write waits for its turn to end. Each way: at most 16 bytes per two visits, as
 * the answer to a chunk comes in the next frame's header.
 */
#ifndef P2LINK_H
#define P2LINK_H

#ifndef P2_FN
#define P2_FN static __attribute__((unused, noinline))
#endif
#ifndef P2_CD0
#define P2_CD0 1
#endif
#define P2_PDR   (*(volatile unsigned char *)0x20100077)
#define P2_DDR   (*(volatile unsigned char *)0x2010007B)
#define P2_IOSEL (*(volatile unsigned char *)0x2010007D)
enum { P2_CLK = 0x40, P2_DAT = 0x20, P2_ACK = 1, P2_MAX = 16, P2_DEAD = 300 };

static struct {
    unsigned char rx[P2_MAX], out[P2_MAX];
    unsigned char nout, rn, rl, tseq, rseq, cd, ready, brief, clk;
    unsigned char seen, nodtr, lcr, wire;   /* a good visit has run; MCR's DTR low; LCR (DLAB); out[] was offered */
    unsigned char sh[8];                    /* the registers that only read back */
    unsigned short bad;                     /* failed visits in a row */
    unsigned long visits, fails;            /* counted for the rig */
    unsigned long mark;                     /* P2_MARK once cleared */
} P2;
#define P2_MARK 0x50324C4BUL

P2_FN void p2_start(void)
{
    unsigned char *p = (unsigned char *)&P2;
    int n = (int)sizeof P2;

    while (n--)
        *p++ = 0;
    P2.mark = P2_MARK;
}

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

/* One byte each way, MSB first; -1: the adapter did not follow the clock. */
P2_FN int p2_bits(int s)
{
    int r = 0, b;

    for (b = 8; b; b--) {
        int d = s & 0x80 ? P2_DAT : 0, t = 1500;

        s <<= 1;
        P2_PDR = (unsigned char)(P2.clk | d);
        p2_pause(25);
        P2.clk ^= P2_CLK;
        P2_PDR = (unsigned char)(P2.clk | d);
        while (((P2_PDR & P2_ACK) != 0) != (P2.clk != 0))
            if (!--t)
                return -1;
        p2_pause(100);
        r = r << 1 | (P2_PDR >> 1 & 1);
    }
    return r;
}

/* One frame each way. Interrupts are masked by the caller. 1: a whole good frame. */
P2_FN int p2_visit(void)
{
    unsigned char in[P2_MAX + 6], sal[P2_MAX + 6];
    int i, r, n = P2.nout, L = P2_MAX, good = 0;
    unsigned cs = 0xffff, ce = 0xffff;

    P2.visits++;
    sal[0] = 0xC3;
    sal[1] = (unsigned char)(P2.tseq | P2.rseq >> 1 | (P2.nodtr ? 0 : 1) | (P2.ready ? 0 : 4));
    sal[2] = (unsigned char)n;
    sal[3] = (unsigned char)~(sal[1] ^ n);
    for (i = 0; i < P2_MAX; i++)
        sal[4 + i] = i < n ? P2.out[i] : 0;
    if (n && P2.ready)
        P2.wire = 1;                        /* from here the adapter may hold it, whatever comes back */
    P2.clk = P2_CLK;
    P2_IOSEL = 2;
    P2_PDR = P2_CLK | P2_DAT;
    P2_DDR = P2_CLK | P2_DAT;
    for (i = 8; i; i--) {                   /* TR falls four times with TH high: a frame starts */
        P2_PDR = (unsigned char)(P2_CLK | (i & 1) << 5);
        p2_pause(100);
    }
    for (i = 1500; !(P2_PDR & P2_ACK);)
        if (!--i)
            goto end;
    for (i = 0; i < L + 6; i++) {
        int s = i == L + 4 ? (int)(cs >> 8) : i == L + 5 ? (int)cs : sal[i];

        if (i < n + 4)
            cs = (unsigned)p2_crc((int)cs, sal[i]);
        r = p2_bits(s & 255);
        if (r < 0)
            goto end;
        in[i] = (unsigned char)r;
        if (i == 3) {
            if (in[0] != 0x5A || (unsigned char)~(in[1] ^ in[2]) != in[3] || in[2] > P2_MAX)
                goto end;
            L = in[2] > n ? in[2] : n;
        }
        if (i < 4 || i < in[2] + 4)
            ce = (unsigned)p2_crc((int)ce, r);
    }
    if ((ce & 0xffff) != (unsigned)(in[L + 4] << 8 | in[L + 5]))
        goto end;
    good = 1;
    if (!P2.ready) {
        P2.ready = in[1] & 2;
        goto end;
    }
    P2.cd = in[1] & 1;
    P2.seen = 1;
    if (n && (in[1] << 1 & 0x80) == P2.tseq) {
        P2.nout = P2.wire = 0;
        P2.tseq ^= 0x80;
    }
    if (in[2] && (in[1] & 0x80) != P2.rseq && !P2.rn) {
        for (i = 0; i < in[2]; i++)
            P2.rx[i] = in[4 + i];
        P2.rn = in[2];
        P2.rl = 0;
        P2.rseq ^= 0x80;
    }
end:
    P2_PDR = P2_CLK | P2_DAT;
    if (good) {
        P2.bad = 0;
    } else {
        P2.fails++;
        if (P2.bad < P2_DEAD && ++P2.bad == P2_DEAD) {
            P2.cd = 0;
            P2.seen = 1;
            P2.nout = P2.wire = 0;
        }
    }
    return good;
}

P2_FN unsigned long p2_mask(void)
{
    unsigned long sr;

    __asm__ volatile("stc sr,%0" : "=r"(sr));
    __asm__ volatile("ldc %0,sr" : : "r"(sr | 0xF0) : "memory");
    return sr;
}

#define P2_UNMASK(sr) __asm__ volatile("ldc %0,sr" : : "r"(sr) : "memory")

/* A 16550 register read (reg 0-7). */
P2_FN unsigned char p2_rd(int reg)
{
    unsigned long sr = p2_mask();
    unsigned char v;

    if (P2.mark != P2_MARK)
        p2_start();
    if (reg == 5) {                         /* LSR */
        if (P2.bad == P2_DEAD)
            P2.nout = P2.wire = 0;
        if (P2.nout || !P2.rn) {
            if (!P2.nout && P2.brief) {
                P2.brief = 0;
            } else {
                (void)p2_visit();
                P2.brief = P2.rn && P2.rn < P2_MAX;
            }
        }
        v = (unsigned char)((P2.rn ? 1 : 0) | (P2.nout ? 0 : 0x60));
    } else if (reg == 0 && !(P2.lcr & 0x80)) {      /* RBR */
        v = 0;
        if (P2.rn) {
            v = P2.rx[P2.rl++];
            P2.rn--;
        }
    } else if (reg == 6) {                  /* MSR */
        for (v = 3; v && !P2.seen; v--)     /* the continue is answered on the second visit at the latest */
            (void)p2_visit();
        v =(unsigned char)(0x30 | ((P2.seen ? P2.cd : P2_CD0) ? 0x80 : 0));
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

    if (P2.mark != P2_MARK)
        p2_start();
    if (reg == 0 && !(P2.lcr & 0x80)) {
        int t = 4 * P2_DEAD;                /* an adapter that answers and never takes the bytes ends the wait too */

        while ((P2.wire || P2.nout == P2_MAX) && P2.bad < P2_DEAD && --t)
            (void)p2_visit();
        if (!P2.wire && P2.nout < P2_MAX)
            P2.out[P2.nout++] = v;
    } else {
        P2.sh[reg & 7] = v;
        if (reg == 3)
            P2.lcr = v;
        else if (reg == 4)
            P2.nodtr = !(v & 1);
    }
    P2_UNMASK(sr);
}

#endif
