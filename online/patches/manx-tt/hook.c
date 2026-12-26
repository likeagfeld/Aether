/* Manx TT SuperBike (USA): 2 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06010000)
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define FN(a) ((long (*)())(a))

#define READ_PADS  0x060472BC           /* every step: the ports' records into PADS */
#define VBLANK_OUT 0x06046D70           /* every picture: SMPC's data into the ports' records */
#define PORTS      0x06088AB4           /* .l: its two ports, 8 bytes each: status, pads, .w, .l the pads (8 bytes: id, data, analog) */
#define PADS       0x06089B90           /* 12 of 24 bytes: held, X, Y, R, L */
#define PAD_KIND   0x06080B38           /* 12 .l: 0 a digital pad, 6 a 3D pad, 8FFF none */
#define PAD_COUNT  0x06085E5C           /* .l */
#define PAD_THERE  0x060892D8           /* .l */
#define FIELDS     0x0606FFD8           /* .l: vblanks */
#define PACE       0x0607169E           /* .w: vblanks a step takes at least */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 04 */

#define PLAYERS    2
#define T2 __attribute__((section(".more")))    /* on the disc in the program, copied to 0x06004000 (hook_boot) */
#define LS_SEATS   PLAYERS
#define LS_PADW    4
#define LS_READ2                        /* says LS_CAP_READ2: hook_vblank reads the FIFO at every one (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x2600F000
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x0600F000;
#endif
#define LS_NO_STUCK
#define LS_PLACE
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

#include "pads.h"

static struct {
    unsigned long seed, own, pad[PLAYERS];
    unsigned short bupcfg[6];
    unsigned char rx, seat;             /* rx: the step reads the FIFO itself */
} G;

/* What the game counts time by where it isn't the picture's own business (mkmanx.py): in a session, by steps. */
volatile unsigned long hook_fields;

static unsigned long ls_hash(void)
{
    return 0;
}

/* In place of VBLANK_OUT, in an interrupt: our own pad for the next step. */
void hook_vblank(void)
{
    const unsigned char *p;
    unsigned long own = 0;
    int i, n;

    FN(VBLANK_OUT)();
    if (!S.seats) {
        hook_fields = L(FIELDS);
        return;
    }
    for (i = 0; i < 2 && !own; i++) {
        p = (const unsigned char *)L(L(PORTS) + 8 * i + 4);
        for (n = B(L(PORTS) + 8 * i + 1); n-- && !own; p += 8)
            own = pack(p);
    }
    G.own = own;
    ls_leave_watch((own & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
}

/* In place of READ_PADS, once in every pass of the game's one loop: a session's step. */
void hook_step(void)
{
    unsigned long v;
    int i;

    if (!S.seats) {
        FN(READ_PADS)();
        return;
    }
    if (!S.armed)
        ls_arm();
    *(volatile unsigned char *)&G.rx = 1;
    S.local = G.own;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    if (S.place == 1 || S.place == 2)
        G.seat = S.place - 1;
    for (i = 0; i < 12; i++)
        L(PAD_KIND + 4 * i) = 0x8FFF;
    for (i = 0; i < PLAYERS; i++) {
        v = ls_pad_of(i);
        if (v >= LS_PAD_ABSENT)
            v = 0;
        if ((v & LS_ABCS) == LS_ABCS)   /* the leaving player's A+B+C+Start would reset every console's game */
            v &= ~LS_START;
        G.pad[i] = v;
        L(PAD_KIND + 4 * i) = unpack((volatile unsigned long *)(PADS + 24 * i), v);
    }
    L(PAD_COUNT) = L(PAD_THERE) = PLAYERS;
    hook_fields += W(PACE);
    LS_SNAP();
    S.run++;
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06007000
#define LS_SAVE_MAX  0x1000
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#define LS_SAVE_ATTR T2
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

/* The four ghost riders' files (MANXTT_OG01 to 04) stay out of a session: never there, and written nowhere. */
T2 long hook_bup(long a, long b, long c, long d, long op)
{
    if (!LS_SAVE_ON() || op < LS_B_WRITE || op > LS_B_DIR || B(b + 8) != 'G')
        return ls_bup(a, b, c, d, op);
    return op == LS_B_DIR || op == LS_B_WRITE ? 0 : LS_BUP_NOT_FOUND;
}

extern const unsigned long bup_fake[11];
/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to hook_bup as a fifth argument. */
__asm__(".text\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _hook_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n");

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

extern unsigned long bss_start[], bss_end[], more[], more_end[];
#define MORE_AT ((const unsigned long *)0x06079190)     /* .more as loaded, in the program's debug texts (mkmanx.py) */

/* In place of the IP's end. */
void hook_boot(void)
{
    const unsigned long *from = MORE_AT;
    unsigned long *p;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    for (p = more; p < more_end; )
        *p++ = *from++;
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        LS_SAVE->len = LS_SAVE->own = 0;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        LS_SAVE->magic = LS_SAVE_MAGIC;
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    GAME_ENTRY();
}
