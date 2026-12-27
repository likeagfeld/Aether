/* Sega Worldwide Soccer 98 (Japan) V1.002: 2 to 4 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x0600E1F4)
#define PADS       ((void (*)(void))0x0600DE48)     /* the kernel: all pads into the game's six-byte records */
#define LOADED     ((long (*)(long))0x0600ED2C)     /* 1 the request's file is in, 0 not yet, -1 no such request */
#define CD_FRAME   ((void (*)(void))0x0600EFDE)     /* the CD server, once a frame */
#define NEXT_FIELD ((void (*)(void))0x0600D8A8)     /* waits for the vblank */
#define RANDOM     ((long (*)(unsigned long))0x0600E6B4)
#define SECOND     ((void (*)(void))0x0604A94A)     /* GM_PRG.PRG: work for the second processor */
#define BUSY       0x26089944                       /* GM_PRG.PRG: 1 while it works */
#define RESET      ((long (*)(void))0x0600DA4C)     /* 1: A+B+C+Start on the first pad */
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define PORTS      0x060116EC           /* the address of the two ports: type, how many pads */
#define RAW        0x06010DCC           /* 30 pads of 8 bytes: kind (0xF0 none), size, buttons ... */
#define PORT2      15                   /* the kernel's number of the second port's first pad */
#define RECORDS    0x0601222E           /* the game's: held, pressed, repeated, for each player */
#define GAME_RAND  0x06012F24
#define NETLIB     0x06002F80           /* the network library's calls */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 4                       /* 1P+2P against 3P+4P */
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2                        /* says LS_CAP_READ2: field reads the FIFO at every vblank (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x26003E00
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06003E00;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

static struct {
    unsigned long seed;
    unsigned short bupcfg[6];
    unsigned char rx, game;             /* rx: the step reads the FIFO itself; game: its pads can be read */
} G;

static unsigned long ls_hash(void)
{
    return ls_fold(L(GAME_RAND) ^ L(RECORDS) << 1 ^ L(RECORDS + 6) << 2 ^ L(RECORDS + 12) << 3 ^ L(RECORDS + 18) << 4);
}

/* This console's first pad -> R L D U St A C B | R X Y Z L 0 0 0, active high; 0 if none. */
static unsigned short own(void)
{
    const volatile unsigned char *p = (const volatile unsigned char *)RAW;
    unsigned short v;

    if ((p[0] & 0xF0) == 0xF0 || p[1] < 2)
        return 0;
    v = (unsigned short)~(p[2] << 8 | p[3]) & 0xFFF8;
    if ((v & 0x3000) == 0x3000)         /* U and D together: never a pad the helper reserves */
        v &= ~0x2000;
    return v;
}

static unsigned long splash_rand;

/* What the kernel's pad code reads in place of its own (mkwws.py). */
unsigned char hook_raw[30 * 8];
unsigned long hook_ports, hook_ready;
static unsigned char ports[4] = {0, 1, 0, 1};       /* the last seat's pad is port 2, all others are on port 1 */

/* In place of the kernel's pads (0x0600DE48), once for every pass of its main loop: a session's step. */
void hook_pads(void)
{
    unsigned char *p;
    unsigned short b;
    int i;

    G.game = 1;
    hook_ports = L(PORTS);
    hook_ready = L(0x06010DC8);
    for (i = 0; i < 30 * 8; i++)
        hook_raw[i] = B(RAW + i);
    if (S.seats) {
        if (!S.armed)
            ls_arm();
        S.local = own();
        *(volatile unsigned char *)&G.rx = 1;
        ls_next();
        *(volatile unsigned char *)&G.rx = 0;
        for (i = 0; i < PLAYERS && S.seats; i++) {
            b = ls_pad_of(i);
            if (b == LS_PAD_ABSENT || b == LS_PAD_SYNC)
                b = 0;
            b = (unsigned short)~(b & 0xFFF8);
            p = &hook_raw[(i == S.seats - 1 ? PORT2 : i) * 8];
            p[0] = 0;
            p[1] = 2;
            p[2] = (unsigned char)(b >> 8);
            p[3] = (unsigned char)b;
        }
        ports[1] = (unsigned char)(S.seats - 1);
        hook_ports = (unsigned long)ports;
        hook_ready = 1;
    }
    PADS();
    if (S.seats) {
        LS_SNAP();
        S.run++;
    }
}

/* Is a file in? A session waits here, whatever the drive takes: the game would go on, and count its steps. */
long hook_loaded(long id)
{
    long r = LOADED(id);

    while (S.seats && !r) {
        CD_FRAME();
        NEXT_FIELD();
        r = LOADED(id);
    }
    return r;
}

/* Below max, for the splashes in the rain (GM_PRG.PRG). Both processors add them to one list, a random number each while
   there is room, so how many they draw is a matter of time: they are for the eye and have their own numbers. */
long hook_splash(unsigned long max)
{
    if (!S.seats)
        return RANDOM(max);
    splash_rand = splash_rand * 0x41C64E6D + 0x3039;
    return (splash_rand >> 16) * max >> 16;
}

/* The match hands its second processor nine jobs once a picture and goes on beside it, or skips that when it is still
   busy, on one console and not on the other. In a session it waits for the end of the last picture's jobs instead. */
void hook_second(void)
{
    while (S.seats && B(BUSY) == 1)
        ;
    SECOND();
}

/* The soft reset: one pad's would take every console to the title. */
long hook_reset(void)
{
    return S.seats ? 0 : RESET();
}

/* The library's call in every vblank (0x06002FDC). The kernel makes it when this byte is 1, in place of "a call is up". */
const unsigned char hook_one = 1;
static long field(void)
{
    ls_leave_watch(G.game && (own() & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
    return 0;
}

/* The save: a session's consoles see an empty built-in backup RAM, whatever each has (patches/common/lssave.h). */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06004600
#define LS_SAVE_MAX  0x0AC0
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"

extern const unsigned long bup_fake[11];
/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument. */
__asm__(".text\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n");

unsigned long hook_bup_tbl;

/* BUP_Init: in a session the game sees the built-in device alone, whatever this console has. */
static void hook_bup_init(long lib, long work, long cfg)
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

static long nothing(void)               /* also "is a call up?": 0, the normal game */
{
    return 0;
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
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        LS_SAVE->magic = LS_SAVE_MAGIC;
        LS_SAVE->len = LS_SAVE->own = 0;
        zero((unsigned long *)0x0601B3FC, (unsigned long *)0x06100000, sp);
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < 0x80; i += 4)       /* the disc's network library is not loaded */
        L(NETLIB + i) = (unsigned long)nothing;
    L(NETLIB + 0x5C) = (unsigned long)field;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003DFC;     /* mkwws.py --plain: the folder our launcher names */
#endif
    GAME_ENTRY();
}
