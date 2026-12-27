/* Shadows of the Tusk (Japan) V1.001: 2 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06006000)
#define PADS_CLEAR ((void (*)(void))0x06006B20)     /* 0.BIN: before every program it loads */
#define PADS_LOAD  ((void (*)(void))0x06006BD4)     /* 0.BIN: the pads, once a picture while a program loads */
#define PADS       ((void (*)(void))0x060212C0)     /* ED.BIN and SL.BIN: the pads, once a picture */
#define LOADED     ((long (*)(void))0x06021A00)     /* ED.BIN and SL.BIN: is the file that was asked for in? */
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define MODE       0x0601C40C           /* 0.BIN: the program to load: 0, 1 the title, 2 the menus, 9-13 a duel ... */
#define SEED       0x060FFF3C           /* SGL's random number: the menus and the duel */
#define PICTURES   0x0603020C           /* ALL.BIN: the vblanks so far; a scrolling picture goes by them */
#define NETLIB     0x06002F80           /* the network library's calls */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 2
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2                        /* says LS_CAP_READ2: field reads the FIFO at every vblank (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x26005800
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06005800;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

static struct {
    unsigned long seed;                 /* SEED after the last step: SGL draws one a picture, also in a load */
    unsigned short bupcfg[6];
    unsigned long smpc;                 /* the menus' or the duel's SGL: its Smpc_Peripheral; 0 in any other program */
    unsigned short mine;                /* this console's own pad, as a program without SGL last read it */
    unsigned char rx;                   /* the step reads the FIFO itself */
    unsigned char fresh;                /* no step of the menus or the duel yet since the last load */
} G;

static unsigned long ls_hash(void)
{
    return ls_fold(G.seed ^ L(MODE) << 24);
}

/* This console's first pad -> R L D U St A C B | R X Y Z L 0 0 0, active high; 0 if none. */
static unsigned short own(void)
{
    const volatile unsigned char *p;
    unsigned short v = G.mine;

    if (G.smpc) {
        p = (const volatile unsigned char *)L(G.smpc);
        v = B(G.smpc + 6) && p[0] != 0xFF ? (unsigned short)~(p[2] << 8 | p[3]) : 0;
    }
    v &= 0xFFF8;
    if ((v & 0x3000) == 0x3000)         /* U and D together: never a pad the helper reserves */
        v &= ~0x2000;
    return v;
}

static void step(void)
{
    if (!S.armed)
        ls_arm();
    S.local = own();
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
}

/* A seat's pad in this step. A+B+C+Start is the leaving player's, and the game's way to the title: it sees no Start. */
static unsigned short pad(int i)
{
    unsigned short b = i < S.seats ? ls_pad_of(i) : 0;

    if (b == LS_PAD_ABSENT || b == LS_PAD_SYNC)
        return 0;
    return (b & 0x0F00) == 0x0F00 ? b & ~0x0800 : b;
}

/* What ED.BIN's and SL.BIN's pad code reads in place of SGL's own (mktusk.py): 16 records of 24 bytes, a port's first. */
unsigned char hook_smpc[16 * 24];
unsigned long hook_table;
unsigned char hook_port1, hook_port2;

/* In place of the pads of the menus and the duel (0x060212C0), once a picture: a session's step. */
static void pads(unsigned long smpc)    /* smpc: SGL's Smpc_Peripheral; how many pads a port has, 6 and 7 bytes on */
{
    unsigned char *q;
    unsigned short b;
    int i;

    G.smpc = smpc;
    hook_table = L(smpc);
    hook_port1 = B(smpc + 6);
    hook_port2 = B(smpc + 7);
    if (S.seats) {
        if (G.fresh)
            L(SEED) = G.seed;
        G.fresh = 0;
        step();
        for (i = 0; i < 16 * 24; i++)
            hook_smpc[i] = 0xFF;
        for (i = 0; i < PLAYERS; i++) {
            q = &hook_smpc[i * 15 * 24];
            b = (unsigned short)~pad(i);
            q[0] = 2;
            q[1] = 2;
            q[2] = (unsigned char)(b >> 8);
            q[3] = (unsigned char)b;
        }
        hook_table = (unsigned long)hook_smpc;
        hook_port1 = hook_port2 = 1;
    }
    PADS();
    if (S.seats) {
        G.seed = L(SEED);
        LS_SNAP();
        S.run++;
    }
}

void hook_pads_ed(void)
{
    pads(0x06062D5C);
}

void hook_pads_sl(void)
{
    pads(0x06069C3C);
}

/* The menus and the duel ask once a picture whether a file has come in, and go on meanwhile: in a session it is in at the
   first question, however long that takes. */
long hook_loaded(void)
{
    long r = LOADED();

    while (S.seats && !r)
        r = LOADED();
    return r;
}

/* The library's call in every vblank (0x06002FDC): the menus' and the duel's vblank code that makes it is in place always
   (mktusk.py), not only with a call up. */
static long field(void)
{
    ls_leave_watch((own() & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
    return 0;
}

/* A program takes as long to load as the drive takes: no steps, and no pads.
   Its loader has no code in the vblank. */
void hook_pads_load(void)
{
    if (S.seats)
        field();
    else
        PADS_LOAD();
}

/* A session starts in the menus, as the game's own network play does, and never goes to the title. */
void hook_mode(void)
{
    PADS_CLEAR();
    G.fresh = 1;
    G.smpc = 0;
    G.mine = 0;
    if (S.seats && L(MODE) < 2)
        L(MODE) = 2;
}

/* The story's scenes, profiles and summonings are programs of their own, with one pad and SBL. What they do in the vblank
   (the pad, a random number, whatever moves) is a table of calls. In a session the step makes them instead, at each of
   their waits for a picture. */
static const struct scenes {
    void (*vblank)(void), (*wait)(unsigned long), (*read)(long, unsigned char *);
    void (*conv)(long, volatile unsigned short *);
} scenes[3] = {
#define F(a) (void *)(a)
    {F(0x060217BC), F(0x06030958), F(0x0602FD18), F(0x060300D0)},       /* ALL.BIN */
    {F(0x06021C00), F(0x0602B50C), F(0x0602A8CC), F(0x0602AC84)},       /* PROFILE.BIN */
    {F(0x06021444), F(0x06028854), F(0x06027C14), F(0x06027FCC)},       /* SYOUKANN.BIN */
};

static const struct scenes *scene(void)
{
    return &scenes[L(MODE) == 3 ? 1 : L(MODE) == 8 ? 2 : 0];
}

void hook_vblank(void)
{
    if (S.seats)
        field();
    else
        scene()->vblank();
}

/* The pad library: what is in each port (out + 24: 0 a pad), then the pads' words. */
void hook_read(long raw, unsigned char *out)
{
    scene()->read(raw, out);
    G.mine = 0;
    if (S.seats)
        out[24] = 0;
}

void hook_conv(long in, volatile unsigned short *out)
{
    scene()->conv(in, out);
    G.mine = *out;
    if (S.seats)
        *out = pad(0);
}

void hook_wait(unsigned long pictures)
{
    const struct scenes *p = scene();

    if (S.seats)
        step();
    p->wait(pictures);
    if (S.seats) {
        if (p == scenes)
            L(PICTURES) = S.run;
        do
            p->vblank();
        while (pictures-- > 1);
        LS_SNAP();
        S.run++;
    }
}

/* The session's save (patches/common/lssave.h), the host's players and decks: the switchboard stages it at SAVE_STAGE,
   hook_boot moves it here. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06004800
#define LS_SAVE_MAX  0x0A20
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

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
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        LS_SAVE->len = LS_SAVE->own = 0;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        LS_SAVE->magic = LS_SAVE_MAGIC;
        zero((unsigned long *)0x06014000, (unsigned long *)0x06100000, sp);
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < 0x80; i += 4)       /* the disc's network library is not loaded */
        L(NETLIB + i) = (unsigned long)nothing;
    L(NETLIB + 0x5C) = (unsigned long)field;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003FF4;     /* mktusk.py --plain: the folder our launcher names */
#endif
    GAME_ENTRY();
}
