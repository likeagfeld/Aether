/* Virtua Fighter Remix for SegaNet (Japan) V1.000: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06006800)
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define PAD_OWN    0x0604B9E0           /* the vblank's: the first port's buttons, then the second's; ~0: no pad */
#define PAD_NOW    0x0604B9C8           /* what the game plays with: player 1's now, before (+8), player 2's (+12, +20) */
#define STATE      0x060A0E80
#define COUNT      0x060A0E98
#define FIGHTERS   0x060A0E58           /* the addresses of both fighters' records */
#define NETLIB     0x06002F80           /* the network library's calls */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 2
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

/* The clock, the game's state and the first 128 bytes of both fighters' records. */
static unsigned long ls_hash(void)
{
    unsigned long h = L(PAD_NOW) ^ L(PAD_NOW + 12) << 1 ^ L(COUNT) << 2 ^ L(STATE) << 3, p;
    int i, j;

    for (i = 0; i < 2; i++) {
        p = L(FIGHTERS + 4 * i);
        if (p >> 20 == 0x060 && !(p & 3))
            for (j = 0; j < 128; j += 4)
                h = (h << 1 | h >> 31) ^ L(p + j);
    }
    return ls_fold(h);
}

/* A pad as the vblank keeps it (active low) -> R L D U St A C B | R X Y Z L 0 0 0, active high; 0 if none. */
static unsigned short digital(unsigned long raw)
{
    unsigned short v = (unsigned short)~raw & 0xFFF8;

    if ((v & 0x3000) == 0x3000)         /* U and D together: never a pad the helper reserves */
        v &= ~0x2000;
    return v;
}

/* In place of the game's exchange over the call (06010CA0), once for every pass of the main loop: a session's step.
   Without a session, both ports of this console. */
void hook_step(void)
{
    unsigned long now[2];
    unsigned short b;
    int i;

    G.game = 1;
    L(PAD_NOW + 8) = L(PAD_NOW);
    L(PAD_NOW + 20) = L(PAD_NOW + 12);
    now[0] = L(PAD_OWN);
    now[1] = L(PAD_OWN + 4);
    if (S.seats) {
        if (!S.armed)
            ls_arm();
        S.local = digital(now[0]);
        *(volatile unsigned char *)&G.rx = 1;
        ls_next();
        *(volatile unsigned char *)&G.rx = 0;
        for (i = 0; i < PLAYERS && S.seats; i++) {
            b = ls_pad_of(i);
            now[i] = b == LS_PAD_ABSENT || b == LS_PAD_SYNC ? 0xFFFF : (unsigned short)~(b & 0xFFF8);
        }
    }
    L(PAD_NOW) = now[0];
    L(PAD_NOW + 12) = now[1];
    if (S.seats) {
        LS_SNAP();
        S.run++;
    }
}

/* The library's call in every vblank (0x06002FDC). */
static long field(void)
{
    ls_leave_watch(G.game && (digital(L(PAD_OWN)) & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
    return 0;
}

/* The save: a session's consoles see an empty built-in backup RAM, whatever each has (patches/common/lssave.h). */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06004800
#define LS_SAVE_MAX  0x1800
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

static long nothing(void)
{
    return 0;
}

static long alone(void)                 /* 1: no call, and none expected (0 leaves the game, 2 is a call) */
{
    return 1;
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
        zero((unsigned long *)0x06086748, (unsigned long *)0x06100000, sp);
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < 0x80; i += 4)       /* the disc's network library is not loaded */
        L(NETLIB + i) = (unsigned long)nothing;
    L(NETLIB + 0x24) = (unsigned long)alone;
    L(NETLIB + 0x5C) = (unsigned long)field;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003DFC;     /* mkvfr.py --plain: the folder our launcher names */
#endif
    GAME_ENTRY();
}
