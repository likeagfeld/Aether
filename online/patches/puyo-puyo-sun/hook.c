/* Puyo Puyo Sun for SegaNet (Japan) V1.005: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06006000)      /* P3XB/0, which loads the game */
#define SYNCH      ((void (*)(void))0x060289F2)      /* the game's slSynch */
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define SGL_PER    0x06020AF4                       /* SGL: the address of its pad table, 30 records of 0x18 bytes */
#define SGL_IDLE   0x060FFFCC                       /* SGL: slSynch's idle callback (gbr+972) */
#define SGL_RAND   0x060FFF3C                       /* SGL: slRandom's state (gbr+0x33C) */
#define GAME_RAND  0x060B0ED0                       /* the game's own random numbers */
#define PADS       0x060B0DD0                       /* the game's: player 1's held, pressed; player 2's 42 bytes on */
#define NETLIB     0x06002F80                       /* the network library's calls */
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
    unsigned short now, held[PLAYERS], bupcfg[6];
    struct per tab[PER_N];
} G;

static unsigned long ls_hash(void)
{
    return ls_fold(L(SGL_RAND) ^ L(GAME_RAND) << 1 ^ L(PADS) << 2 ^ L(PADS + 44) << 3);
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

/* What the game reads in place of the address of SGL's pad table (mkpuyo.py). */
unsigned long hook_per;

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
    G.rand = G.seed;
    G.stepped = 0;
    ls_arm();
    S.r2 = 1;
}

/* Every slSynch, in a load and out of it: A+B+C+Start of this console, the line, the random numbers. */
void synch_step(void)
{
    if (!S.seats) {
        if (S.armed && L(SGL_IDLE) == (unsigned long)idle)
            L(SGL_IDLE) = G.idle;
        S.armed = 0;
        hook_per = L(SGL_PER);
        return;
    }
    if (!S.armed)
        arm();
    if (L(SGL_IDLE) != (unsigned long)idle) {       /* the game sets SGL up again for every mode */
        G.idle = L(SGL_IDLE);
        L(SGL_IDLE) = (unsigned long)idle;
    }
    if (G.stepped)                          /* slSynch draws a random number: once for a step, however long a load is */
        G.rand = L(SGL_RAND);
    else
        L(SGL_RAND) = G.rand;
    G.stepped = 0;
    G.now = digital((const volatile struct per *)L(SGL_PER));
    ls_leave_watch((G.now & LS_LEAVE) == LS_LEAVE);
}

/* The slSynch of the game's frame (06044538), just before it reads the pads: a session's step. */
void hook_frame(void)
{
    unsigned short b, o;
    struct per *p;
    int i;

    SYNCH();
    if (!S.seats)
        return;
    G.stepped = 1;
    S.local = G.now;
    ls_next();
    for (i = 0; i < PLAYERS; i++) {
        p = &G.tab[i ? PORT2 : 0];
        b = S.seats ? ls_pad_of(i) : 0;
        if (b == LS_PAD_SYNC || b == LS_PAD_ABSENT)
            b = 0;
        b &= 0xFFF8;
        o = G.held[i];
        p->data = (unsigned short)~b;
        p->push = (unsigned short)~(b & ~o);
        p->pull = (unsigned short)~(o & ~b);
        G.held[i] = b;
    }
    if (S.seats) {
        LS_SNAP();
        S.run++;
    }
}

/* The game's frame while its loader waits for this console's drive: the screen goes on, the game does not. */
long hook_load(long arg)
{
    if (!S.seats)
        return ((long (*)(long))0x06044538)(arg);
    SYNCH();
    return 0;
}

/* The game's films, played by the clock and each console's drive: none in a session. */
void hook_film(long n)
{
    if (!S.seats)
        ((void (*)(long))0x06040260)(n);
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
    "3:  .long   0x060289FC\n"
);

/* The mode menu's script makes the pictures of entries 2 and 3 alone (mkpuyo.py gives it back entries 0 and 1): in place
   of the third picture's, two more objects (07 02), then on to that one (03). */
const unsigned long hook_menu[] = {
    0x07020000, 0x0606991C, 0x07020000, 0x06069998, 0x03000000, 0x060699AC
};

/* The save: a session's consoles see an empty built-in backup RAM, whatever each has (patches/common/lssave.h). */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06004800
#define LS_SAVE_MAX  0x1700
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
        zero((unsigned long *)0x06015DB8, (unsigned long *)0x06100000, sp);
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < 0x80; i += 4)       /* the disc's network library is not loaded: every call of it answers 0 */
        L(NETLIB + i) = (unsigned long)nothing;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003DFC;     /* mkpuyo.py --plain: the folder our launcher names */
#endif
    GAME_ENTRY();
}
