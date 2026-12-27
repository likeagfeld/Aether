/* Puzzle Bobble 3 for SegaNet (Japan) V1.005: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06006000)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define SGL_PER    0x06088F24                       /* SGL: the address of its pad table, 30 records of 0x18 bytes */
#define SGL_IDLE   0x060FFFCC                       /* SGL: slSynch's idle callback (gbr+972) */
#define SGL_RAND   0x060FFF3C                       /* SGL: slRandom's state (gbr+0x33C) */
#define NETLIB     0x06002F80                       /* the network library's calls */
#define BLINK      0x060B2520                       /* the fields so far: the game's blinking and small animations */
#define SYNC       0x060FFC12                       /* SGL: fields to a picture (gbr+18) */
#define QUIET      0x060B2500                       /* fields without a button on either pad: the game ends a match at 7200 */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 2
#define PER_N   30
#define PORT2   15                  /* SGL's record of the second port's first pad */

#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2                    /* says LS_CAP_READ2: idle reads the FIFO through each field (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x26003E00
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06003E00;
#endif
#define LS_PLACE                    /* the helper says which seat this console plays: hook_view */
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#ifndef HARNESS
#define LS_IGR_DIAG                 /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

struct per {                        /* SGL PerDigital */
    unsigned char id, ext;
    unsigned short data, push, pull;
    unsigned long pad[4];
};

static struct {
    unsigned long seed, idle, rand;
    unsigned char stepped;
    unsigned short now, held[PLAYERS];
    struct per tab[PER_N];
} G;

static unsigned long ls_hash(void)
{
    return ls_fold(L(SGL_RAND) ^ L(0x060B250C) ^ L(0x060B2510) << 1);
}

/* A pad record SGL keeps (active low) -> R L D U St A C B | R X Y Z L 0 0 0, active high; 0 if none. */
static unsigned short digital(const volatile struct per *p)
{
    unsigned short v;

    if (p->id == 0xFF || (p->id & 0xF0) == 0xE0)
        return 0;
    v = (unsigned short)~p->data & 0xFFF8;
    if ((v & 0x3000) == 0x3000)             /* U and D together: never a pad the helper reserves */
        v &= ~0x2000;
    return v;
}

/* What the game reads in place of SGL's (mkpb3.py): the pad table's address, how many pads each port has. */
unsigned long hook_per;
unsigned char hook_n[2];
unsigned short hook_fields;         /* where the vblank counts in place of BLINK: by the step, it is the same everywhere */
unsigned short hook_view;           /* whose side "YOU ARE PLAYER n SIDE" names: 1 player 1, 0 player 2 */

/* SGL's idle callback: the 16-byte FIFO is read through the frame, not only at the step. */
static void idle(void)
{
    ((void (*)(void))G.idle)();
    ls_rx();
}

static void arm(void)
{
    int i;

    for (i = 0; i < PER_N; i++) {
        G.tab[i].id = i == 0 || i == PORT2 ? 0x02 : 0xFF;
        G.tab[i].data = G.tab[i].push = G.tab[i].pull = 0xFFFF;
    }
    hook_per = (unsigned long)G.tab;
    hook_n[0] = hook_n[1] = 1;
    G.rand = G.seed;
    G.stepped = 0;
    G.idle = L(SGL_IDLE);
    L(SGL_IDLE) = (unsigned long)idle;
    ls_arm();
    S.r2 = 1;
}

/* Every slSynch: the pads of this console alone, and A+B+C+Start. A loading screen comes here as often as its own drive
   needs, so a session's step is not here but in the game's exchange. */
void synch_step(void)
{
    if (!S.seats) {
        if (S.armed) {
            L(SGL_IDLE) = G.idle;
            S.armed = 0;
        }
        W(BLINK) += B(SYNC);
        hook_per = L(SGL_PER);
        hook_n[0] = B(SGL_PER + 6);
        hook_n[1] = B(SGL_PER + 7);
        return;
    }
    if (!S.armed)
        arm();
    if (G.stepped)                          /* slSynch draws a random number: once for a step, however long a load is */
        G.rand = L(SGL_RAND);
    else
        L(SGL_RAND) = G.rand;
    G.stepped = 0;
    G.now = digital((const volatile struct per *)L(SGL_PER));
    ls_leave_watch((G.now & LS_LEAVE) == LS_LEAVE);
}

/* The library's exchange, once a picture: a session's step. Both players' pads, player 1's first: held, pressed and
   released, active low, and no word of an end. */
static long exchange(const void *mine, unsigned short *p1, unsigned short *p2)
{
    unsigned short b, o, *p;
    int i;

    (void)mine;
    W(QUIET) = 0;
    W(BLINK) += B(SYNC);
    G.stepped = 1;
    if (S.place == 1 || S.place == 2)
        hook_view = S.place == 1;
    S.local = G.now;
    if (S.seats)
        ls_next();
    for (i = 0; i < PLAYERS; i++) {
        b = S.seats ? ls_pad_of(i) : 0;
        if (b == LS_PAD_SYNC || b == LS_PAD_ABSENT)
            b = 0;
        b &= 0xFFF8;
        o = G.held[i];
        p = i ? p2 : p1;
        p[0] = (unsigned short)~b;
        p[1] = (unsigned short)~(b & ~o);
        p[2] = (unsigned short)~(o & ~b);
        p[3] = 0;
        G.held[i] = b;
    }
    if (S.seats) {
        LS_SNAP();
        S.run++;
    }
    return 0;
}

/* In place of slSynch's first 10 bytes (mkpb3.py): synch_step, then slSynch's own first instructions. The call
   keeps MACH/MACL, as slSynch does. */
__asm__(
    ".text\n"
    ".global _hook_synch\n"
    "_hook_synch:\n"
    "    sts.l   pr,@-r15\n"
    "    sts.l   mach,@-r15\n"
    "    sts.l   macl,@-r15\n"
    "    mov.l   2f,r1\n"
    "    jsr     @r1\n"
    "    nop\n"
    "    lds.l   @r15+,macl\n"
    "    lds.l   @r15+,mach\n"
    "    mov     #0,r0\n"
    "    mov.b   r0,@(168,gbr)\n"
    "    mov.b   r0,@(166,gbr)\n"
    "    mov.l   3f,r1\n"
    "    jmp     @r1\n"
    "    mov.l   @(72,gbr),r0\n"
    "    .align 2\n"
    "2:  .long   _synch_step\n"
    "3:  .long   0x060895EC\n"
);

static long nothing(void)
{
    return 0;
}

static long linked(void)            /* 2: the game goes to its versus mode for two consoles */
{
    return S.seats ? 2 : 0;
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
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        zero((unsigned long *)0x060AA768, (unsigned long *)0x06100000, sp);
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < 0x80; i += 4)       /* the disc's network library is not loaded: every call of it answers 0, "none" */
        L(NETLIB + i) = (unsigned long)nothing;
    L(NETLIB + 0x24) = (unsigned long)linked;
    L(NETLIB + 0x1C) = (unsigned long)exchange;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003DFC;     /* mkpb3.py --plain: the folder our launcher names */
#endif
    GAME_ENTRY();
}
