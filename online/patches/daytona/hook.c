/* Daytona USA C.C.E., NetLink Edition (USA) V1.000: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)
#define GAME_ENTRY ((void (*)(void))0x06006100)
#define READ_PADS  ((void (*)(void))0x060072F4)             /* the vblank-out's: every pad into PADS, with its edges */
#define EDGES      ((void (*)(struct rec *, long, long))0x06007542)    /* a record's edges, its repeat counts, its rate */
#define NEXT_SCENE ((void (*)(long))0x0601A20A)             /* by how the last program ended */
#define NET_TASK   ((void (*)(void))0x0601A55C)             /* the main loop's word with the disc's network library */

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define PADS       0x060081BC       /* two records of 12 bytes (pads.h) */
#define PAD_TYPE   0x06014170       /* a byte each */
#define PAD_REP    0x060142B8       /* 13 repeat counts each */
#define PAD_RATE   0x060142D2
#define LINK_PADS  0x06014440       /* the cable race's records: 20 bytes each, type at +12, a status word at +16 */
#define LINK       0x060143B0       /* +0 this console's place on the cable from 1, 0 no cable */
#define FRAME      0x06012F30
#define SCENE      0x0601AABC       /* which program runs: 4 the race, 3 the menus, 6 a two player race's result */
#define RACE       4
#define RACE_STEP  0x0605496D       /* in the race program: 0 begins, 2 loads the race */
#define MORE_CARS  0x002FC08A       /* .b, in the save too: 1 to 3 once won, or by the game's button codes */
#define MODE       0x002FC233       /* 0 arcade, 2 split screen, 3 two consoles on a cable, 4 over a library */
#define SPLIT      2
#define CABLE      3
#define VIEW       0x002FC21C       /* whose car the cable race shows */
#define NETLIB     0x06002F00       /* the network library's calls: a table of pointers to pointers */
#define CARS       0x06052290       /* the two players' cars, */
#define CAR        0x1D8            /* 472 bytes each */
#define CAR_TYPE   0x060540FE       /* 6 bytes a player: the pad type its car was set up for as the race loaded */
#define CAR_PEDALS ((void (*)(long))0x06034DD8)             /* the race program's: a car's axes and buttons, by +0x16A */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 04 */

#define PLAYERS 2
#define T2 __attribute__((section(".text2")))       /* put before the main program on the disc (mkday.py) */

#define LS_SEATS   PLAYERS
#define LS_PADW    4
#ifdef HARNESS
#define LS_MB      0x26003E00
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06003E00;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#define LS_PLACE
/* The Lite path's reboot: the game runs at the 352 clock, so the 320 clock first, as Aether's launcher does. */
#define LS_LITE_PREP() ((void (*)(long))(*(volatile unsigned long *)0x06000320))(0)
#ifndef HARNESS
#define LS_IGR_DIAG                 /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"
#include "pads.h"

static struct {
    unsigned long seed;
    struct rec own;
    unsigned char type, seat;           /* our pad's type; whose car this console shows: its own, a watcher's the last */
    unsigned char rx, linked;           /* the main program reads the UART; a race runs as the cable's */
    unsigned short bupcfg[6];           /* this console's backup devices, in a session */
    unsigned long keep[14];
} G;

static unsigned long ls_hash(void)
{
    unsigned long v = L(FRAME) ^ L(PADS) ^ L(PADS + 12);
    int i;

    if (W(SCENE) == RACE && G.linked)
        for (i = 0; i < 0x80; i += 4)
            if (i != 0x30)              /* its last byte is marked now and then for the car shown */
                v = (v << 1 | v >> 31) + (L(CARS + i) ^ L(CARS + CAR + i) << 1);
    return ls_fold(v);
}

static void copy(unsigned long *d, const unsigned long *s, int n)
{
    while (n--)
        *d++ = *s++;
}

/* In place of the vblank-out's pad read: in a session our own pad is only kept, for the step to send. */
void hook_pads(void)
{
    if (!S.seats) {
        READ_PADS();
        return;
    }
    copy(G.keep, (unsigned long *)PADS, 6);
    G.keep[6] = L(PAD_TYPE);
    copy(G.keep + 7, (unsigned long *)PAD_REP, 7);
    READ_PADS();
    copy((unsigned long *)&G.own, (unsigned long *)PADS, 3);
    G.type = B(PAD_TYPE);
    copy((unsigned long *)PADS, G.keep, 6);
    L(PAD_TYPE) = G.keep[6];
    copy((unsigned long *)PAD_REP, G.keep + 7, 7);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();                        /* a step can be three fields, the FIFO holds 16 bytes: read in each */
    ls_leave_watch((pack(&G.own, G.type) & LS_LEAVE) == LS_LEAVE);
}

/* The normal two player race becomes the one for two consoles on a cable, each with its own car on the whole screen,
   from the step that loads it until the race program is left (hook_scene). The cable's own exchange never runs. */
static void link_race(void)
{
    if (W(SCENE) == RACE && B(MODE) == SPLIT && B(RACE_STEP) == 2)
        G.linked = 1;
    if (G.linked) {
        B(MODE) = CABLE;
        B(LINK) = G.seat + 1;
        B(VIEW) = G.seat;
    }
}

/* In place of the main loop's call that picks and starts the next program (0x0601A20A): it reads the mode as it starts. The car
   screen has eight cars and as many more as MORE_CARS says: always the super car and both horses. */
T2 void hook_scene(long how)
{
    if (G.linked) {
        G.linked = 0;
        B(MODE) = SPLIT;
        B(LINK) = 0;
    }
    B(MORE_CARS) = 3;
    NEXT_SCENE(how);
}

/* A seat's new player may hold another kind of pad than its car was set up for: set it up as the game did. */
T2 static void new_pad(int i, unsigned type)
{
    long car = CARS + CAR * i;

    if (!G.linked || B(RACE_STEP) != 4 || B(CAR_TYPE + 6 * i) == type)
        return;
    B(CAR_TYPE + 6 * i) = (unsigned char)type;
    W(car + 0x16A) = type == T_PAD ? 0 : type == T_WHEEL ? 1 : 2;
    CAR_PEDALS(car);
}

/* The step: once a pass of the main loop, before the program that runs, in place of its call for the network library. */
void hook_step(void)
{
    struct rec *p;
    int i;

    if (!S.seats) {
        NET_TASK();
        return;
    }
    if (!S.armed)
        ls_arm();
    S.local = pack(&G.own, G.type);
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    if (!S.seats)
        return;
    for (i = 0; i < PLAYERS; i++) {
        p = (struct rec *)(PADS + 12 * i);
        B(PAD_TYPE + i) = (unsigned char)unpack(p, ls_pad_of(i));
        EDGES(p, PAD_REP + 13 * i, B(PAD_RATE + i));
        copy((unsigned long *)(LINK_PADS + 20 * i), (unsigned long *)p, 3);
        B(LINK_PADS + 20 * i + 12) = B(PAD_TYPE + i);
        L(LINK_PADS + 20 * i + 16) = 0;
        new_pad(i, B(PAD_TYPE + i));
    }
    if (S.place == 1 || S.place == 2)
        G.seat = S.place - 1;
    link_race();
    LS_SNAP();
    S.run++;
}

/* The session's save (patches/common/lssave.h): the switchboard stages the host's at SAVE_STAGE, hook_boot moves it here,
   and the game's BUP calls reach ls_bup through bup_fake. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06004800
#define LS_SAVE_MAX  0xFC4
#define LS_SAVE_ATTR T2
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

extern const unsigned long bup_fake[11];
/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument. */
__asm__(".section .text2,\"ax\"\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n"
        ".text\n");

unsigned long hook_bup_tbl;

/* BUP_Init: in a session the game sees the built-in device alone, whatever this console has. */
T2 static void hook_bup_init(long lib, long work, long cfg)
{
    int i;

    BIOS_BUP_INIT(lib, work, LS_SAVE_ON() ? (long)G.bupcfg : cfg);
    hook_bup_tbl = BIOS_BUP_TBL;
    if (LS_SAVE_ON()) {
        hook_bup_tbl = (unsigned long)bup_fake;
        for (i = 0; i < 6; i++)
            ((volatile unsigned short *)cfg)[i] = i < 2;
    }
}
const unsigned long hook_bup_init_ptr = (unsigned long)hook_bup_init;

T2 static long nothing(void)
{
    return 0;
}

extern unsigned long bss_start[], bss_end[];

T2 static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}

/* In place of the IP's jump to the main program. */
T2 void hook_boot(void)
{
    unsigned long sp;
    int i;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    zero(bss_start, bss_end, sp);
    W(0x25890008) = (unsigned short)~0x0020;    /* HIRQ: our loader leaves "disc changed" up; the game would exit */
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        G.type = T_PAD;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        zero((unsigned long *)0x0601AABC, (unsigned long *)0x06100000, sp);
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < 0x80; i += 4)       /* the disc's network library is not loaded: every call of it answers 0, "none" */
        L(NETLIB + i) = (unsigned long)nothing;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003DFC;     /* mkday.py --plain: DAYTONA/, which our launcher names */
#endif
    GAME_ENTRY();
}
