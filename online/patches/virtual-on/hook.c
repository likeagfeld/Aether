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
#define PAD_NOW    0x060361D8       /* the game's pointer to it */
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
#define LS_DROP_RESETS                  /* a lost call goes back to the room: this game's own way on needs a partner */
#define LS_PLACE
#ifndef HARNESS
#define LS_IGR_DIAG                 /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

struct word { long dx, dz; unsigned short pad; };       /* what the game sends and gets: a difference it checks, a pad */

static struct {
    unsigned long seed;
    unsigned char seat, rx, game;       /* whose robot this console shows; the UART is being read; VOX.BIN runs */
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
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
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

/* The first pad's record this field, once the game itself runs: its type at +1, its buttons at +2, active low. */
static unsigned short held(void)
{
    unsigned long p = G.game ? L(PAD_NOW) : 0;

    return p && B(p + 1) == 0x02 ? (unsigned short)~W(p + 2) : 0;
}

/* The library's vblank task (0x06002F5C), every field: the call answers 0 for the pad's place in the game's record. */
static long field(void)
{
    ls_leave_watch((held() & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();                        /* a step is two fields, the FIFO holds 16 bytes: read in each */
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

/* The settings of both players as the game has them with no save, at STATE + 0x281: the kinds of controller (+2, +3),
   ten bytes of buttons each (+4, +14), the robots' colours (+0x20). */
static const unsigned char settings[40] = {
    0x00, 0x01, 0x00, 0x00, 0x04, 0x02, 0x05, 0x06, 0x03, 0x06,
    0x00, 0x01, 0x07, 0x00, 0x04, 0x02, 0x05, 0x06, 0x03, 0x06,
    0x00, 0x01, 0x07, 0x00, 0x03, 0x03, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x46, 0x0B, 0x7E, 0xCC, 0x4C, 0x1C, 0xCF, 0x3D
};

/* In place of the game's trade of settings at its start (0x06012392): the same ones on every console. */
void hook_config(void)
{
    int i;

    G.game = 1;
    L(VIEW) = G.seat;
    for (i = 0; i < 40; i++)
        B(STATE + 0x281 + i) = settings[i];
    for (i = 0; i < 20; i++)
        B(STATE + 0x518 + i) = settings[4 + i];
    for (i = 0; i < 8; i++)
        B(STATE + 0x47C + i) = settings[0x20 + i];
}

/* The game leaves its call (0x06002F78): somebody took NO, so the session is not over but the game starts afresh. */
static void again(void)
{
    if (!S.seats)
        ((void (*)(void))L(0x0600026C))();
    ((void (*)(void))0x06010E00)();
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
    L(NETLIB + 0x5C) = (unsigned long)field;
    L(NETLIB + 0x78) = (unsigned long)again;
    L(NETLIB + 0x40) = (unsigned long)seed;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003DFC;     /* mkvon.py --plain: the folder our launcher names */
#endif
    GAME_ENTRY();
}
