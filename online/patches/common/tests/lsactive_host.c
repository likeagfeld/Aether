/* Host build of lsnet.h with LS_ACTIVE as one console of a session (helper/tests/test_active.py), 4 seats, 2-byte pads.
 * stdin, one command per line; every command ends with a "." line:
 *   seats N        START's seed for an N-seat room; lockstep armed
 *   rx HEX         those bytes in the FIFO, then one ls_rx() read (the idle callback's)
 *   step PAD TURN  one input step: ls_leave_watch once (its vblank), S.local, LS_TURN, ls_next(), the run played
 * In a step's wait with the FIFO empty it prints "W run" and reads one line: "rx HEX", "tick" (30 ms of waiting went
 * by: a vblank, the wait's repeats), or "dcd" (the carrier is lost).
 * stdout: "T bytes" for what it sent, "B run pads" for a run played, "D" when the call dropped. Each run's check is a
 * hash of every row played before it, so consoles that played different rows say so to the helper. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LS_HOST
#define LS_SEATS 4
#define LS_PADW 2
#ifndef NO_ACTIVE                   /* the same console with a hook that has no active player */
#define LS_ACTIVE
#endif
#define LS_NO_STUCK
#define LS_HOST_WATCH
static unsigned char fifo[8192], tx[4096];
static int fifo_head, fifo_tail, ntx, dcd = 1;
static unsigned long turn_val, rows_hash = 1;
static int held;

static unsigned char ls_rd(int r)
{
    if (r == 20)
        return 0x60 | (fifo_head != fifo_tail);
    if (r == 24)
        return dcd ? 0x80 : 0;
    return fifo_head != fifo_tail ? fifo[fifo_tail++] : 0;
}

static void ls_wr(unsigned char v)
{
    tx[ntx++] = v;
}

static void ls_sysres(void);
static void spin(unsigned short *spins);
#define LS_TURN turn_val
#define LS_WAIT_SPIN() spin(&spins)

#ifndef LSNET_H
#define LSNET_H "../lsnet.h"
#endif
#include LSNET_H

static unsigned long ls_hash(void)
{
    return ls_fold(rows_hash);
}

static void ls_sysres(void)
{
    S.st = LS_IDLE;
}

static void hex_in(const char *h)
{
    unsigned int b;

    if (fifo_head == fifo_tail)
        fifo_head = fifo_tail = 0;
    while (sscanf(h, "%2x", &b) == 1) {
        fifo[fifo_head++] = (unsigned char)b;
        h += 2;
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

static void spin(unsigned short *spins)
{
    char line[8192], arg[8192];

    if (fifo_head != fifo_tail)
        return;
    flush_tx();
    printf("W %lu\n", S.run);
    fflush(stdout);
    if (!fgets(line, sizeof(line), stdin))
        exit(0);
    if (sscanf(line, "rx %8191s", arg) == 1)
        hex_in(arg);
    else if (!strncmp(line, "tick", 4)) {
        *spins = 0x1FFF;
        ls_leave_watch(held);
    } else if (!strncmp(line, "dcd", 3))
        dcd = 0;
}

int main(void)
{
    char line[8192], arg[8192];
    unsigned int a, b;
    int i;

    while (fgets(line, sizeof(line), stdin)) {
        if (sscanf(line, "seats %u", &a) == 1) {
            ls_take_seed((unsigned long)LS_MAGIC << 16 | a << 8 | LS_PADW);
            ls_arm();
#ifdef LS_ACTIVE
            S.lrace = 0UL - LS_RACE_RUNS;   /* the tests play alone from run 1: a console's first 32 runs never are */
#endif
        } else if (sscanf(line, "rx %8191s", arg) == 1) {
            hex_in(arg);
            ls_rx();
        } else if (sscanf(line, "step %x %x", &a, &b) == 2) {
            held = (a & LS_LEAVE) == LS_LEAVE;
            ls_leave_watch(held);
            S.local = (ls_pad)a;
            turn_val = b;
            ls_next();
            flush_tx();
            if (!S.seats) {
                printf("D\n");
            } else {
                printf("B %lu ", S.run);
                for (i = 0; i < S.seats; i++) {
                    printf("%04x", (unsigned int)ls_pad_of(i));
                    rows_hash = rows_hash * 31 + ls_pad_of(i) + 1;
                }
                printf("\n");
                S.run++;
            }
        }
        flush_tx();
        printf(".\n");
        fflush(stdout);
    }
    return 0;
}
