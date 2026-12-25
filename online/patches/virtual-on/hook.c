/* Virtual-On, NetLink Edition (USA) V1.004: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06007600)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define NETLIB     0x06002F00       /* the network library's calls */
#define STATE      0x0603E000       /* the game's block: +0x194 its state, +0x260 its pictures, +0x470 whose view it shows */
#define VIEW       (STATE + 0x470)
#define FRAME      (STATE + 0x260)
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 2
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#ifdef HARNESS
#define LS_MB      0x26003E00
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06003E00;
#endif
#define LS_NO_STUCK
#define LS_PLACE
#ifndef HARNESS
#define LS_IGR_DIAG                 /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

struct word { long dx, dz; unsigned short pad; };       /* what the game sends and gets: a difference it checks, a pad */

static struct {
    unsigned long seed;
    unsigned char seat, rx;
    long dx, dz;
} G;

static unsigned long ls_hash(void)
{
    return ls_fold(L(FRAME) ^ (unsigned long)G.dx ^ (unsigned long)G.dz << 1);
}

/* The library's exchange (0x06002F1C): the step. Both players' pads, player 1's first. */
static long exchange(const struct word *mine, struct word *p1, struct word *p2)
{
    G.dx = mine->dx;
    G.dz = mine->dz;
    p1->dx = p1->dz = p2->dx = p2->dz = 0;      /* the check on the wire is ours */
    p1->pad = p2->pad = 0;
    if (!S.seats)
        return 0;
    if (!S.armed)
        ls_arm();
    S.local = mine->pad & 0xFFF8;
    ls_leave_watch((S.local & LS_LEAVE) == LS_LEAVE);
    ls_next();
    if (!S.seats)
        return 0;
    p1->pad = ls_pad_of(0) == LS_PAD_ABSENT || ls_pad_of(0) == LS_PAD_SYNC ? 0 : ls_pad_of(0);
    p2->pad = ls_pad_of(1) == LS_PAD_ABSENT || ls_pad_of(1) == LS_PAD_SYNC ? 0 : ls_pad_of(1);
    if (S.place == 1 || S.place == 2)
        G.seat = S.place - 1;
    L(VIEW) = G.seat;
    LS_SNAP();
    S.run++;
    return 0;
}

static long nothing(void)
{
    return 0;
}

static long linked(void)            /* 2: the chooser goes on to the network game */
{
    return S.seats ? 2 : 0;
}

static long seed(void)
{
    return (long)(G.seed & 0x7FFFFFFF);
}

/* In place of the game's trade of settings at its start (0x06012392): every console has the same ones, player 1's. */
void hook_config(void)
{
    int i;

    L(VIEW) = G.seat;
    B(STATE + 0x284) = B(STATE + 0x283);                    /* the kind of controller */
    for (i = 0; i < 10; i++)                                /* its buttons */
        B(STATE + 0x28F + i) = B(STATE + 0x518 + i) = B(STATE + 0x522 + i) = B(STATE + 0x285 + i);
    for (i = 0; i < 8; i++)
        B(STATE + 0x47C + i) = B(STATE + 0x2A1 + i);
}

extern unsigned long bss_start[], bss_end[];

static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}

/* In place of the IP's end. */
void hook_boot(void)
{
    unsigned long sp;
    int i;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    zero(bss_start, bss_end, sp);
    W(0x25890008) = (unsigned short)~0x0020;    /* HIRQ: our loader leaves "disc changed" up; the game would exit */
    if (ls_take_seed(MAILBOX[1]))
        G.seed = MAILBOX[0];
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < 0x100; i += 4)
        L(NETLIB + i) = (unsigned long)nothing;
    L(NETLIB + 0x1C) = (unsigned long)exchange;
    L(NETLIB + 0x24) = (unsigned long)linked;
    L(NETLIB + 0x40) = (unsigned long)seed;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003DFC;     /* mkvon.py --plain: the folder our launcher names */
#endif
    GAME_ENTRY();
}
