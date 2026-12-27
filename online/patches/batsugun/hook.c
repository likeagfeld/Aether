/* Batsugun (Japan) V1.001: 2 players online from the shell's one pad decode (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))

#define GAME_ENTRY 0x06004000
#define GAME_END   0x060AC168                       /* 00BT.BIN's last byte + 1 */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PAD_READ   0x060234C8                       /* both players' record reads and masks (the shell's convention) */
#define PAD_POLL   0x060046C0                       /* SGL's polled read; it does nothing while another call of it runs */
#define SGL_PER    0x06004AE4                       /* SGL's Smpc_Peripheral */
#define VBLANK_OUT 0x06021CD0                       /* the shell's handler */
#define HELD(i)    L(0x06020BE8 + 4 * (i))          /* a player's buttons the shell hides until they are let go */
#define PAUSED_BY  0x06020BCC                       /* .l: 1 or 2 */
#define INT_MASK   0x06020B9C                       /* .l: the shell's handlers write it to the SCU's interrupt mask */
#define SPIN_STORE 0x06021B98                       /* the vblank wait's store of its spin count: mov.l r4,@r3 */
#define SPIN       0x06020BD4
#define WAITS      0x06020BC4                       /* vblank waits so far: +1 per wait, read for blinking */
#define ARC_RAM    0x060B0000                       /* the arcade program's work RAM */
#define ARC_SCENE  0x060B13AE

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define START 0x0080                                /* in the game's layout */

#define SMPC_INT 0x80UL

#define PLAYERS 2
#define LS_SEATS PLAYERS
#define LS_PADW  2
#define LS_READ2                        /* says LS_CAP_READ2: the vblank reads the FIFO too (no ls_read2 call) */
#define LS_EARLY_WAIT                   /* hook_drawn waits before the step */
#define LS_DROP_RESETS                  /* a lost call: back to the room */
#ifdef HARNESS
#define LS_MB     0x26002800            /* rig/lsharness.py's mailbox, in Aether's stub home (no Aether in the rig) */
#define LS_PADLOG
#endif
#define T2 __attribute__((section(".text2")))
#define LS_STUCK_FN T2
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

static struct {
    unsigned long quiet, still;         /* fields since the last step; the step at the last vblank */
    volatile unsigned long fields;
    unsigned short own;                 /* this console's pad */
    unsigned short bupcfg[6];
    volatile unsigned char rx, saving;  /* rx: the step reads the FIFO and the pad itself; saving: in the BIOS's write */
    unsigned char paused;               /* this pad read is the pause loop's */
} G;

/* hook_rec's state, read by symbol from asm: [0] on, [1] the next player; the pads in the game's layout. */
unsigned char hook_rec_flags[2];
unsigned short hook_rec_pad[PLAYERS];
unsigned long hook_isr_orig;

void priv_call(unsigned long fn);
void sgl_call(unsigned long fn);

/* The arcade's work RAM in eight parts by turns, and its scene. */
static unsigned long ls_hash(void)
{
    const volatile unsigned long *p = (const volatile unsigned long *)ARC_RAM + ((S.run >> 2 & 7) << 7);
    unsigned long v = W(ARC_SCENE);
    int i;

    for (i = 0; i < 128; i++)
        v = (v << 1 | v >> 31) + p[i];
    return ls_fold(v);
}

/* SGL's records -> this console's first pad, R L D U St A C B | R X Y Z L 0 0 0, active high; 0 if none. */
static unsigned short own(const unsigned char *p)
{
    unsigned short v;
    int i;

    for (i = 0; i < 30; i++, p += 24)
        if (p[0] == 0x02 || p[0] == 0x16) {
            v = (unsigned short)~(p[2] << 8 | p[3]) & 0xFFF8;
            if ((v & 0x3000) == 0x3000) /* U and D together: never a pad the helper reserves */
                v &= ~0x2000;
            return v;
        }
    return 0;
}

static void look(void)
{
    G.own = own((const unsigned char *)L(SGL_PER));
}

/* From hook_isr, before the game's own vblank-out handler. sp[14], sp[15]: what it interrupted, its pc and sr; sp[2]: its pr. */
void hook_vblank(const unsigned int *sp)
{
    unsigned int *v;

    G.fields++;
    if (!S.seats)
        return;
    if (G.still != S.run) {
        G.still = S.run;
        G.quiet = 0;
    } else {
        G.quiet++;
    }
    if (G.rx || G.quiet > 4) {          /* a wait or a load: nobody else asks for the pads */
        L(INT_MASK) &= ~SMPC_INT;       /* the answer comes by interrupt, after the shell's handler */
        sgl_call(PAD_POLL);
        look();
    } else {
        L(INT_MASK) |= SMPC_INT;
    }
    if (!G.saving)
        ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    if (!S.armed)
        return;
    if (!G.rx)
        ls_rx();
    if (G.quiet > 60 && (v = ls_stuck())) {
        v[0] = sp[14];
        v[1] = sp[15];
        v[2] = sp[2];
        v[3] = W(ARC_SCENE);
    }
}

/* A player's pad as the game sees it, in its layout: U D L R | B C A St | Z Y X R | L from bit 0. A+B+C+Start is ours;
   X+Y+Z+Start is the game's own reset in its place. */
static unsigned short seen(unsigned short b)
{
    if (b >= LS_PAD_ABSENT || (b & LS_LEAVE) == LS_LEAVE)
        return 0;
    if ((b & LS_XYZS) == LS_XYZS)
        return S.armed ? 0x00F0 : 0;    /* before the lockstep it would leave the disc */
    return (b >> 12 & 0x000F) | (b >> 4 & 0x00F0) | (b << 4 & 0x0F00) | (b << 9 & 0x1000);
}

/* Through the asm entry, in place of the pause loop's pad decode. */
void hook_pause(void)
{
    G.paused = 1;
}

/* Only the player who paused can end the pause, and that one may have left: the other's START does it, too. */
static void unpause(unsigned short was)
{
    int by = L(PAUSED_BY) == 2, other = !by;

    if (hook_rec_pad[other] & ~was & START) {
        hook_rec_pad[by] |= START;
        HELD(other) |= START;
    }
}

static void chain(void);

/* Through the asm entry, from the decode's call of 0x060234C8, once per frame of every frame routine. */
void hook_pad(void)
{
    unsigned short was;

    if (!S.seats) {
        priv_call(PAD_READ);
        return;
    }
    chain();
    look();
    if (S.armed) {
        S.local = G.own;
        G.rx = 1;
        ls_next();
        G.rx = 0;
        was = hook_rec_pad[L(PAUSED_BY) != 2];
        hook_rec_pad[0] = seen(ls_pad_of(0));
        hook_rec_pad[1] = seen(ls_pad_of(1));
        if (G.paused)
            unpause(was);
        G.paused = 0;
    } else {
        hook_rec_pad[0] = seen(G.own);
        hook_rec_pad[1] = 0;
    }
    hook_rec_flags[1] = 0;
    hook_rec_flags[0] = 1;
    priv_call(PAD_READ);
    if (S.armed) {
        L(SPIN)++;
        LS_SNAP();
        S.run++;
    }
}

/* Through the asm entry, before the wait for VDP1's end. The picture is shown at the vblank after it and erased from the
   second one on, so a late step is waited for here. */
void hook_drawn(void)
{
    unsigned long now = G.fields;

    if (!S.armed)
        return;
    G.rx = 1;
    while (!ls_have() && G.fields == now)
        ls_rx();
    if (!ls_have()) {
        S.local = G.own;
        ls_wait();
    }
    G.rx = 0;
}

/* Through the asm entry, before the shell enters the arcade program: a session's lockstep starts at the first entry,
   before which each console plays its own logos. */
void hook_arcade(void)
{
    if (S.seats && !S.armed) {
        W(SPIN_STORE) = 0x0009;             /* the step counts it instead */
        L(SPIN) = 0;
        L(WAITS) = 0;
        HELD(0) = HELD(1) = 0;              /* what this console's player held until now */
        hook_rec_pad[0] = 0;
        ls_arm();
    }
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
T2 static long bup_real(long op, long a, long b, long c, long d)
{
    long r;

    G.saving = 1;
    r = ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d);
    G.saving = 0;
    return r;
}
static unsigned long save_at[(44 + 0x2D0) / 4];
#define LS_SAVE_AT   save_at
#define LS_SAVE_MAX  0x02D0
#define LS_SAVE_REAL(op, a, b, c, d) bup_real(op, a, b, c, d)
#define LS_SAVE_ATTR T2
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
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n.text\n");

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
        chain();                            /* the shell has just set its own handlers */
    }
}
const unsigned long hook_bup_init_ptr = (unsigned long)hook_bup_init;

extern unsigned long bss_start[], bss_end[];

T2 static void clear(unsigned long a, unsigned long end, unsigned long sp)
{
    for (; a < end; a += 4)
        if (a + 0x400 < sp || a > sp + 0x100)
            L(a) = 0;
}

/* In place of the IP's jmp to 00BT.BIN. */
T2 void hook_boot(void)
{
    unsigned long sp;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    clear((unsigned long)bss_start, (unsigned long)bss_end, 0);
    if (ls_take_seed(MAILBOX[1])) {
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        else
            LS_SAVE->magic = LS_SAVE_MAGIC;
    }
    MAILBOX[0] = MAILBOX[1] = 0;            /* a warm reset must not find it again */
    clear(GAME_END, 0x06100000, sp);        /* as a cold boot finds it */
    clear(0x00200000, 0x00300000, sp);
    LS_JMP(GAME_ENTRY);
}

/* hook_isr in front of whatever handles the vblank-out now: SGL's while the logos play, then the shell's. */
void hook_isr(void);
static void chain(void)
{
    unsigned long sr = ls_mask_irq(), at;

    __asm__ volatile("stc vbr,%0" : "=r"(at));
    at += 0x41 << 2;
    if (L(at) != (unsigned long)hook_isr) {
        hook_isr_orig = L(at);
        L(at) = (unsigned long)hook_isr;
    }
    ls_unmask_irq(sr);
}

__asm__(".text\n"
        ".align 2\n"
        ".global _hook_isr\n"
        "_hook_isr:\n"
        "  add #-8,r15\n"
        "  mov.l r0,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n"
        "  mov.l r4,@-r15\n  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n"
        "  stc.l gbr,@-r15\n  sts.l pr,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n"
        "  mov.l 1f,r0\n"
        "  jsr @r0\n"
        "  mov r15,r4\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  lds.l @r15+,pr\n  ldc.l @r15+,gbr\n"
        "  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n"
        "  mov.l @r15+,r3\n  mov.l @r15+,r2\n"
        "  mov.l 2f,r0\n"
        "  mov.l @r0,r0\n"
        "  mov.l r0,@(8,r15)\n"
        "  stc sr,r0\n"
        "  mov.l r0,@(12,r15)\n"
        "  mov.l @r15+,r1\n"
        "  mov.l @r15+,r0\n"
        "  rte\n"
        "  nop\n"
        "  .align 2\n"
        "1: .long _hook_vblank\n"
        "2: .long _hook_isr_orig\n"
        /* C-callable, from hook_vblank: the SGL function at r4; hook_isr keeps the gbr */
        ".global _sgl_call\n"
        "_sgl_call:\n"
        "  mov.l 1f,r0\n"
        "  jmp @r4\n"
        "  ldc r0,gbr\n"
        "  .align 2\n"
        "1: .long 0x060FFC00\n");

/* The shell's convention: the caller pushes its pr before jsr, the callee returns with rts; lds.l @r15+,pr. The recompiled
   code keeps its registers across calls (r7 is its 0), so the entries keep r7, mach and macl. */
#define ENTRY(name, fn, then) \
    ".global _" name "\n" \
    "_" name ":\n" \
    "  sts.l pr,@-r15\n  mov.l r7,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n" \
    "  mov.l 1f,r0\n" \
    "  jsr @r0\n" \
    "  nop\n" \
    "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r7\n  lds.l @r15+,pr\n" \
    "  mov.l 2f,r0\n" \
    "  jmp @r0\n" \
    "  nop\n" \
    "  .align 2\n" \
    "1: .long _" fn "\n" \
    "2: .long " then "\n"

__asm__(".text\n"
        ".align 2\n"
        ENTRY("hook_pad_entry", "hook_pad", "_shell_return")
        ENTRY("hook_drawn_entry", "hook_drawn", "0x06021548")
        ENTRY("hook_pause_entry", "hook_pause", "0x0602322C")
        ENTRY("hook_arcade_entry", "hook_arcade", "0x06073820")
        "_shell_return:\n"
        "  rts\n"
        "  lds.l @r15+,pr\n"
        /* C-callable: the shell's function at r4 (it pops the pr pushed here) */
        ".global _priv_call\n"
        "_priv_call:\n"
        "  sts.l pr,@-r15\n"
        "  jsr @r4\n"
        "  nop\n"
        "  rts\n"
        "  nop\n"
        /* in place of 0x0602355C: in a session the pads of hook_rec_pad in turn, player 1 then 2 */
        ".align 2\n"
        ".global _hook_rec\n"
        "_hook_rec:\n"
        "  mov.l 4f,r2\n"
        "  mov.b @r2,r0\n"
        "  tst r0,r0\n"
        "  bt 9f\n"
        "  mov.b @(1,r2),r0\n"
        "  mov r0,r3\n"
        "  add #1,r0\n"
        "  mov.b r0,@(1,r2)\n"
        "  add r3,r3\n"
        "  mov.l 5f,r2\n"
        "  add r3,r2\n"
        "  mov.w @r2,r0\n"
        "  extu.w r0,r0\n"
        "  rts\n"
        "  lds.l @r15+,pr\n"
        "9:\n"
        "  mov.l 6f,r0\n"
        "  jmp @r0\n"
        "  nop\n"
        "  .align 2\n"
        "4: .long _hook_rec_flags\n"
        "5: .long _hook_rec_pad\n"
        "6: .long 0x0602355C\n");
