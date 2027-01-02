/* Host build of lsnet.h for test_lsnet.py (-DLS_SEATS, -DLS_PADW). stdin, one command per line:
 *   seats N        START's seed for an N-seat room
 *   rx HEX         those bytes in the FIFO, then one ls_rx() read
 *   ov HEX         those bytes in the FIFO, the next LSR read reporting an overrun (bytes lost after them)
 *   take           every run whose bundle is in is played
 *   v FLAGS        v2 v3 every (0/1 each)
 *   pad HEX        a step: S.local, ls_offer(), and the run is played if its bundle is in
 *   up HEX INFO    ls_send() of that pad and info at the current run
 *   dcd N          the modem's carrier (MSR bit 7) from now on: 1 up (the default), 0 lost
 *   dcdseq BITS HEX the carrier on the next MSR reads, one per character (0 low, 1 up), then dcd's again; HEX
 *                  in the FIFO with the last of them
 *   wait           ls_wait() for the current run's bundle: only with the bundle in or the carrier lost (else it spins)
 *   held N         ls_leave_watch has seen A+B+C+Start N fields in a row
 *   watch N H      ls_leave_watch N times, A+B+C+Start held (1) or not (0)
 *   leave N        (-DLS_PADW=12) LS_LEAVE_OF from now on: 1 our player leaves, 0 not
 *   tx             ls_tx(): the up queue's next FIFO window (-DLS_PADW=12; a pad or slot is HEX of its bytes)
 *   part P HEX     (-DLS_PARTS, -DLS_PARTS_AT: a table with no part 2) ls_part(P) from now on
 *   r2 HEX         (-DLS_READ2) those bytes in the FIFO, then ls_read2(): the second read in a field
 *   busy HEX       (-DLS_READ2) those bytes in the FIFO, then ls_read2() as if it interrupted the main context's ls_rx
 *   read           ls_rx() with nothing new in the FIFO
 *   lsr HEX N [K]  the next N UART reads of LSR give HEX (N 0: every one from now on); with FF, MSR and RBR read FF too;
 *                  K: only from the K-th read after this, then again after one good read, 4 times
 *   arm            ls_arm()
 *   stuck N PC SR PR WORD   N vblanks of ls_stuck() (LS_STUCK), hex values given to each report; prints "V <field>
 *                  <bytes>" for each field that sent some
 *   ask N          (-DLS_MOVIE) ls_ask(N), N the field count; prints "A answer"
 *   view HEX       (-DLS_PLACE -DLS_VIEW) a step's ls_view() with that L and R; prints "L seat"
 *   mark N         prints "M N" (where a field ends, among the bundles)
 *   probe HEX      (-DLS_LAG_PROBE) the hook's watched value from now on
 *   hold N         (-DLS_FREEZE) ls_hold() until its N-th ask; prints "H asks waiting io run rx_next" (waiting: the
 *                  asks ls_waiting() said yes to; io: UART reads and writes meanwhile)
 *   wleave HELD IDLE FROM TO END GAME HEX   (-DLS_WAIT_LEAVE) ls_wait(), the bundle HEX at vblank END: the pads answer HELD (OREGs,
 *                  hex) from vblank FROM to TO, else IDLE; the game's own SMPC command runs until vblank GAME (0: none), and
 *                  GAME < 0: its answer's interrupt is still due. Prints "W left_at asks over cleared"
 * stdout: "B run pads" per bundle consumed, "T bytes" per command that sent, then
 * "E rx_bad resets v2 v3 every seats in_wait after": in_wait the MSR reads ls_waiting() said yes to, after its answer at
 * the end (-1 -1 without -DLS_FREEZE). -DLS_DROP_RESETS builds it as a hook that resets on a lost call. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LS_HOST
static unsigned char fifo[4096];
static int fifo_head, fifo_tail, resets, overrun, dcd = 1;
static char seq[64], later[8192], *seq_at = "";
static unsigned char tx[4096];
static int ntx;

static void hex_in(const char *h);
static int waiting_now(void);
static int in_wait, io;
static int stuck_lsr = -1, stuck_n, stuck_k, stuck_len, stuck_reps;

/* The planted LSR for this read, or -1; a read of another register does not use one up. */
static int planted(int r)
{
    int v = stuck_lsr;

    if (v < 0 || (r != 20 && v != 0xFF))
        return -1;
    if (stuck_k) {
        stuck_k -= r == 20;
        return -1;
    }
    if (r == 20 && stuck_n && !--stuck_n) {
        stuck_n = stuck_len;
        stuck_k = 1;
        if (!stuck_reps--)
            stuck_lsr = -1;
    }
    return v;
}

static unsigned char ls_rd(int r)
{
    int v = planted(r);

    io++;
    if (io > 50000000) {
        printf("HUNG\n");
        exit(3);
    }
    if (v >= 0)
        return (unsigned char)v;
    if (r == 20) {
        r = overrun;
        overrun = 0;
        return 0x60 | (fifo_head != fifo_tail) | (r ? 2 : 0);
    }
    if (r == 24) {
        in_wait += waiting_now();
        if (!*seq_at)
            return dcd ? 0x80 : 0;
        r = *seq_at++ == '1' ? 0x80 : 0;
        if (!*seq_at)
            hex_in(later);
        return (unsigned char)r;
    }
    return fifo_head != fifo_tail ? fifo[fifo_tail++] : 0;
}

#ifndef LS_NO_STUCK
static unsigned char vbyte[64];
static unsigned int nvb, field, sv[4];
static int in_vbl;
static int unmarked;                    /* bytes the main context sent without its mark */
static int sending_now(void);
#endif

static void ls_wr(unsigned char v)
{
    io++;
#ifndef LS_NO_STUCK
    if (in_vbl) {
        vbyte[nvb++ & 63] = v;
        return;
    }
    unmarked += !sending_now();
#endif
    if (ntx == sizeof tx) {             /* a loop without an end: it must not write over the test */
        puts("FAIL: more bytes sent than the test holds");
        exit(3);
    }
    tx[ntx++] = v;
}

static void ls_sysres(void);
#define LS_HOST_WATCH
static int leave;
#ifdef LS_WAIT_LEAVE
#define WL_FIELD 20                 /* the model's passes a field, 3 of them in vblank */
static volatile unsigned char smpc[0x80];
static unsigned char wl_pad[2][32];
static int wl_t, wl_vb, wl_from, wl_to, wl_end, wl_game, wl_asks, wl_over, wl_left;
static unsigned long wl_ist;

/* A pass of time: at a vblank-in the SMPC answers the INTBACK that runs; the last one brings the bundle. */
static void wl_tick(void)
{
    int i;

    if (smpc[0x1E] == 0x10) {           /* a new command */
        wl_asks++;
        wl_over += wl_vb < wl_game || smpc[2] != 0x0A || smpc[4] != 0xF0;
        smpc[0x1E] = 1;
    }
    if (++wl_t % WL_FIELD)
        return;
    wl_vb++;
    if (smpc[0x1E] == 1) {
        smpc[0x1E] = 0;
        for (i = 0; i < 32; i++)
            smpc[0x20 + 2 * i] = wl_pad[!(wl_vb >= wl_from && wl_vb < wl_to)][i];
        smpc[0x62] = 0;
        wl_ist |= 0x80;
    }
    if (wl_game > 0 && wl_vb == wl_game)
        smpc[0x62] = 0;
    if (wl_vb == wl_end)
        hex_in(later);
}

static volatile unsigned char *wl_smpc(void)
{
    if (smpc[0x62] & 1)
        wl_tick();
    return smpc;
}
#define LS_SMPC wl_smpc()
#define LS_VBLANK() (wl_tick(), wl_t % WL_FIELD < 3)
#define LS_IST wl_ist
#endif
#define LS_LEAVE_OF(pad) leave
#ifdef LS_LAG_PROBE
static unsigned long probe_val;
#define LS_PROBE probe_val
#endif

#include "../lsnet.h"

#ifndef LS_NO_STUCK
static int sending_now(void)
{
    return S.sending;
}
#endif

#if LS_PADW != LS_TRANSPORT
static unsigned long ls_hash(void)
{
    return 0x2A;
}
#endif

#ifdef LS_PARTS
static unsigned long parts[4];

#ifdef LS_PARTS_AT
static const unsigned long ls_part_at[3] = { (unsigned long)&parts[1], 0, (unsigned long)&parts[3] };
#else
static unsigned long ls_part(int p)
{
    return parts[p];
}
#endif
#endif

#ifdef LS_FREEZE
static int waiting_now(void)
{
    return ls_waiting();
}

static int hold_left, hold_asks, hold_waiting;

static int hold_done(void)
{
    hold_asks++;
    hold_waiting += ls_waiting();
    return --hold_left <= 0;
}
#else
static int waiting_now(void)
{
    return 0;
}
#endif

static void ls_sysres(void)
{
#ifdef LS_WAIT_LEAVE
    wl_left = wl_vb;
    dcd = 0;                            /* the console is gone: end the wait */
#endif
    resets++;
    S.st = LS_IDLE;
}

static void hex_in(const char *h)
{
    unsigned int b;

    while (sscanf(h, "%2x", &b) == 1) {
        fifo[fifo_head++] = (unsigned char)b;
        h += 2;
    }
}

static void consume(unsigned long to)
{
    int i;

    while (S.run < to && S.run < S.rx_next) {
        printf("B %lu ", S.run);
        for (i = 0; i < S.seats; i++) {
#if LS_PADW == LS_TRANSPORT
            int k;
            for (k = 0; k < LS_PADW; k++)
                printf("%02x", ls_pad_of(i).b[k]);
#else
            printf(LS_PADW == 4 ? "%08x" : LS_PADW == 2 ? "%04x" : "%02x", (unsigned int)ls_pad_of(i));
#endif
        }
        printf("\n");
        S.run++;
    }
}

static void flush_tx(void)
{
    int i;

    if (!ntx)
        return;
    printf("T ");
    for (i = 0; i < ntx; i++)
        printf("%02x", tx[i]);
    printf("\n");
    ntx = 0;
}

#if LS_PADW == LS_TRANSPORT
static ls_pad pad_in(const char *h)
{
    ls_pad p;
    unsigned int b, k;

    memset(&p, 0, sizeof p);
    for (k = 0; k < LS_PADW && sscanf(h + 2 * k, "%2x", &b) == 1; k++)
        p.b[k] = (unsigned char)b;
    return p;
}
#else
#define pad_in(h) ((ls_pad)strtoul((h), NULL, 16))
#endif

int main(void)
{
    char line[8192], arg[8192];
    unsigned int a, b, c;

    S.up_run = ~0UL;
    S.lo = LS_NONE;
    while (fgets(line, sizeof(line), stdin)) {
        if (sscanf(line, "seats %u", &a) == 1) {
            ls_take_seed((unsigned long)LS_MAGIC << 16 | a << 8 | LS_PADW);
        } else if (sscanf(line, "ov %8191s", arg) == 1) {
            hex_in(arg);
            overrun = 1;
        } else if (sscanf(line, "rx %8191s", arg) == 1) {
            hex_in(arg);
            ls_rx();
#ifdef LS_READ2
        } else if (sscanf(line, "r2 %8191s", arg) == 1) {
            hex_in(arg);
            ls_read2();
        } else if (sscanf(line, "busy %8191s", arg) == 1) {
            hex_in(arg);
            LS_RXING = 1;
            ls_read2();
            LS_RXING = 0;
#endif
#ifdef LS_MOVIE
        } else if (sscanf(line, "ask %u", &a) == 1) {
            printf("A %d\n", ls_ask(a));
#endif
        } else if (!strncmp(line, "read", 4)) {
            ls_rx();
#ifdef LS_VIEW
        } else if (sscanf(line, "view %x", &a) == 1) {
            static int shown;

            printf("L %d\n", shown = ls_view(shown, (int)a));
#endif
        } else if (sscanf(line, "mark %u", &a) == 1) {
            printf("M %u\n", a);
        } else if (!strncmp(line, "take", 4)) {
            consume(S.rx_next);
        } else if (sscanf(line, "v %u %u %u", &a, &b, &c) == 3) {
            S.v2 = (unsigned char)a;
            S.v3 = (unsigned char)b;
            S.every = (unsigned char)c;
        } else if (sscanf(line, "pad %8191s", arg) == 1) {
            S.local = pad_in(arg);
            ls_offer();
            consume(S.run + 1);
        } else if (sscanf(line, "up %8191s %x", arg, &b) == 2) {
            ls_send(pad_in(arg), (unsigned char)b);
        } else if (sscanf(line, "dcdseq %63s %8191s", seq, later) == 2) {
            seq_at = seq;
#ifdef LS_PARTS
        } else if (sscanf(line, "part %u %x", &a, &b) == 2) {
            parts[a & 3] = b;
#endif
#ifdef LS_LAG_PROBE
        } else if (sscanf(line, "probe %x", &a) == 1) {
            probe_val = a;
#endif
#if LS_PADW != LS_TRANSPORT
        } else if (sscanf(line, "held %u", &a) == 1) {
            ls_lv = (unsigned char)(LS_LEAVE_NOT + a);
#endif
#if LS_PADW != LS_TRANSPORT
        } else if (sscanf(line, "watch %u %u", &a, &b) == 2) {
            while (a--)
                ls_leave_watch((int)b);
#endif
        } else if (sscanf(line, "leave %u", &a) == 1) {
            leave = (int)a;
#if LS_PADW == LS_TRANSPORT
        } else if (!strncmp(line, "tx", 2)) {
            ls_tx();
#endif
        } else if (sscanf(line, "lsr %x %u", &a, &b) == 2) {
            stuck_lsr = (int)a;
            stuck_n = stuck_len = (int)b;
            stuck_k = stuck_reps = 0;
            if (sscanf(line, "lsr %*x %*u %u", &c) == 1) {
                stuck_k = (int)c;
                stuck_reps = 3;
            }
#ifndef LS_NO_STUCK
        } else if (sscanf(line, "stuck %u %x %x %x %x", &a, &sv[0], &sv[1], &sv[2], &sv[3]) == 5) {
            for (b = 0; b < a; b++, field++) {
                unsigned int *v;
                in_vbl = 1;
                v = ls_stuck();
                in_vbl = 0;
                if (v)
                    memcpy(v, sv, sizeof sv);
                if (nvb) {
                    printf("V %u ", field);
                    for (c = 0; c < nvb; c++)
                        printf("%02x", vbyte[c]);
                    printf("\n");
                    nvb = 0;
                }
            }
        } else if (!strncmp(line, "marked", 6)) {
            printf("V 0 %02x\n", unmarked);
        } else if (sscanf(line, "waited %u", &a) == 1) {
            S.waited = (unsigned char)a;
        } else if (sscanf(line, "sending %u", &a) == 1) {
            S.sending = (unsigned char)a;
#endif
        } else if (!strncmp(line, "arm", 3)) {
            ls_arm();
        } else if (sscanf(line, "dcd %u", &a) == 1) {
            dcd = (int)a;
        } else if (!strncmp(line, "wait", 4)) {
            ls_wait();
#ifdef LS_WAIT_LEAVE
        } else if (!strncmp(line, "wleave ", 7)) {
            char hex[2][65];

            sscanf(line, "wleave %64s %64s %d %d %d %d %8191s", hex[0], hex[1], &wl_from, &wl_to, &wl_end, &wl_game,
                   later);
            for (a = 0; a < 2; a++)
                for (b = 0; b < strlen(hex[a]) / 2; b++) {
                    unsigned int v;

                    sscanf(hex[a] + 2 * b, "%2x", &v);
                    wl_pad[a][b] = (unsigned char)v;
                }
            wl_t = wl_vb = wl_asks = wl_over = wl_left = 0;
            smpc[0x62] = wl_game > 0;
            wl_ist = wl_game < 0 ? 0x80 : 0;
            ls_wait();
            printf("W %d %d %d %d\n", wl_left, wl_asks, wl_over, wl_ist == ~0x80UL);
#endif
#ifdef LS_FREEZE
        } else if (sscanf(line, "hold %u", &a) == 1) {
            hold_left = (int)a;
            hold_asks = hold_waiting = 0;
            b = (unsigned int)io;
            ls_hold(hold_done);
            printf("H %d %d %d %lu %lu\n", hold_asks, hold_waiting, io - (int)b, S.run, S.rx_next);
#endif
        }
        flush_tx();
    }
#ifdef LS_FREEZE
    printf("E %u %d %u %u %u %u %d %d\n", S.aux[LS_RX_BAD], resets, S.v2, S.v3, S.every, S.seats, in_wait, ls_waiting());
#else
    printf("E %u %d %u %u %u %u -1 -1\n", S.aux[LS_RX_BAD], resets, S.v2, S.v3, S.every, S.seats);
#endif
    return 0;
}
