/* Super Puzzle Fighter II Turbo (USA) V1.001: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06010000)
#define PADS       ((long (*)(unsigned long *, unsigned long *))0x060431C4)     /* SBL: the pads' data and the ports, 0 done */

#define VBLANK_OUT ((void (*)(void))0x0601122C)
#define MUSIC      ((long (*)(void))0x0601B3B4)     /* 1: the music from the disc has begun; the vblank reads it */

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define PRIZES     0x06055D38           /* Street Puzzle's: five words, a bit for each of 11 characters, then nine flags */
#define RANDOM     0x0605CE28           /* .w */
#define BLOCKS     0x06060DA4           /* a player's pad, 12 bytes: kind, size, port, -, held, before, pressed, released */
#define DRAWING    0x06060AF8           /* .w: the last picture is still being drawn: this pass does nothing else */
#define FIELDS     0x06060AE8           /* .w: vblanks */
#define TVMD       0x25F80000           /* bit 15: the display is on; off, TVSTAT always says vblank */
#define TVSTAT     0x25F80004           /* bit 3: in the vblank */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 2
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2                        /* says LS_CAP_READ2: hook_vblank reads the FIFO at every vblank (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x26087800
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06087800;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

static struct {
    unsigned char ports[4], pads[PLAYERS][4];   /* what the game's own pad code reads: two plain pads, one a port */
    unsigned short bupcfg[6];
    unsigned short own;                 /* this console's pad */
    unsigned char rx;                   /* the step reads the FIFO itself */
} G;

static unsigned long ls_hash(void)
{
    return ls_fold(W(RANDOM) ^ L(BLOCKS + 4) << 1 ^ L(BLOCKS + 16) << 2);
}

/* This console's first pad -> R L D U St A C B | R X Y Z L 0 0 0, active high; 0 if none. */
static unsigned short own(const unsigned char *p, const unsigned char *ports)
{
    unsigned short v;
    int n = ports[1] + ports[3];        /* a port's kind is F0 with a pad straight in it, too */

    for (; n > 0; n--, p += 4)
        if (p[0] == 0 || (p[0] & 0xF0) == 0x10) {
            v = (unsigned short)~(p[2] << 8 | p[3]) & 0xFFF8;
            if ((v & 0x3000) == 0x3000) /* U and D together: never a pad the helper reserves */
                v &= ~0x2000;
            return v;
        }
    return 0;
}

/* In place of the vblank-out handler. While the step waits for the others, nobody else asks for the pads: we do. */
void hook_vblank(void)
{
    unsigned long data, ports;

    VBLANK_OUT();
    if (!S.seats)
        return;
    if (*(volatile unsigned char *)&G.rx && !PADS(&data, &ports))
        G.own = own((const unsigned char *)data, (const unsigned char *)ports);
    ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
}

/* In place of the main loop's PER_GetPer, once a pass: a session's step. */
long hook_pads(unsigned long *data, unsigned long *ports)
{
    unsigned short b, now;
    long r = PADS(data, ports);
    int i;

    if (!S.seats)
        return r;
    if (S.armed && W(DRAWING))          /* that depends on this console: no step, and the pads stay */
        goto pads;
    if (!S.armed)
        ls_arm();
    if (!r)
        G.own = own((const unsigned char *)*data, (const unsigned char *)*ports);
    S.local = G.own;
    now = W(FIELDS);
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    for (i = 0; i < PLAYERS; i++) {
        b = ls_pad_of(i);
        if (b == LS_PAD_ABSENT || b == LS_PAD_SYNC || (b & LS_LEAVE) == LS_LEAVE)      /* the game's own reset */
            b = 0;
        G.pads[i][0] = 0;
        G.pads[i][1] = 2;
        G.pads[i][2] = (unsigned char)(~b >> 8);
        G.pads[i][3] = (unsigned char)(~b | 7);
    }
    G.ports[1] = G.ports[3] = 1;
    LS_SNAP();
    S.run++;
    if (W(FIELDS) != now) {             /* a late step: a pass that a vblank cuts in two never shows its picture */
        for (now = W(FIELDS); W(FIELDS) == now; )
            ;
        while (W(TVMD) & 0x8000 && W(TVSTAT) & 8)
            ;
    }
pads:
    *data = (unsigned long)G.pads;
    *ports = (unsigned long)G.ports;
    return 0;
}

/* Has the music begun? It comes from this console's own drive, and a scene goes on when it has: a session waits here. The
   game's routine counts how often it is asked and says yes in the end: once a field. */
long hook_music(void)
{
    unsigned short now;
    long r;

    while (!(r = MUSIC()) && S.seats)
        for (now = W(FIELDS); W(FIELDS) == now; )
            ;
    return r;
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06086000
#define LS_SAVE_MAX  0x01E0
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

extern unsigned long bss_start[], bss_end[];

/* In place of the IP's jump to the program. */
void hook_boot(void)
{
    unsigned long *p;
    int i;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    for (i = 0; i < 5; i++)             /* everything won, until a save says otherwise */
        L(PRIZES + 4 * i) = 0x7FF;
    for (i = 0; i < 9; i++)
        B(PRIZES + 20 + i) = 1;
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        for (p = (unsigned long *)0x06080000; p < (unsigned long *)0x06087800; p++)
            *p = 0;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        else
            LS_SAVE->magic = LS_SAVE_MAGIC;
        for (p = (unsigned long *)0x06088000; p < (unsigned long *)0x060FF000; p++)
            *p = 0;
        for (p = (unsigned long *)0x00200000; p < (unsigned long *)0x00300000; p++)
            *p = 0;
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    GAME_ENTRY();
}
