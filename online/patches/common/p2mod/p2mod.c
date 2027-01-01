/* p2mod.c - the WiFi adapter on controller port 2 as a game's modem: a module of its own, beside a hook that is the NetLink's.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * It includes ../p2hook.h and ../p2link.h (ported from SATURNET 0.7.1, Copyright (C) 2026 shurBAYO, GPL-3.0-only).
 *
 * The room program loads it only when its own call is the adapter's (the adapter block, tools/adapterfile.py), to RAM the game leaves
 * alone, and puts jumps here over the first 12 bytes of the hook's ls_rd, ls_wr and ls_sysres. Nothing else of the hook
 * changes, so every address in the game's own files stays right and a console on the NetLink runs the hook as it is.
 *
 * Each jump has pushed r0. The hook was compiled knowing which registers its own ls_rd and ls_wr change, so the entries keep
 * every one of them but the result, T included. MACH and MACL are not saved: the module has no instruction that writes them (build.sh).
 *  - the first access begins the link; after the end nothing does.
 *  - a status read that finds the call lost ends it at once: port 2 and the V-BLANK-IN vector are the game's again.
 *  - ls_sysres (the leave): what was sent leaves, the end, then the hook's own ls_sysres with its first bytes put back. */
#define LS_FN static __attribute__((unused))
#define LS_P2_LATE 1
#define LS_P2_POLL 100
/* What a game needs otherwise than ../p2hook.h has it comes from build.sh: LS_P2_PADW, IDLE, SPAN, WAITS, SEEN, UNTIL, CHANGE, P2_CHUNK (tools/adapterfile.py GAMES). */
#ifdef LS_P2_CHANGE                 /* the game's two words that are not 0 while it waits for a frame change */
#define LS_P2_FILM (*p2m_par.movie ? 1 + ((((volatile unsigned long *)LS_P2_CHANGE)[0] | ((volatile unsigned long *)LS_P2_CHANGE)[1]) != 0) : 0)
#endif

/* The hook's places, filled in by tools/adapterfile.py. */
extern volatile struct {
    unsigned long *sysres;          /* where the hook's ls_sysres is */
    unsigned long was[3];           /* its first bytes */
    volatile unsigned char *movie;  /* not 0 while the game's movie player runs; 0 without LS_P2_CHANGE */
} p2m_par;
#define P2_STATE __attribute__((section(".state")))
#include "../p2hook.h"
__typeof__(p2m_par) p2m_par __attribute__((section(".data"))) = { 0, { 0, 0, 0 }, 0 };

enum { LSR = 20, MSR = 24 };        /* the hook's register numbers are byte offsets */

void __attribute__((used)) p2m_rd_c(int r, unsigned long *to)
{
    unsigned char v = r == LSR ? 0x60 : 0;      /* over: nothing comes, what is sent is gone, no carrier */

    if (ls_p2_on == LS_P2_NEW)
        ls_p2_begin();
    if (ls_p2_on == LS_P2_UP) {
        if (r == LSR)
            ls_p2_look();
        v = p2_rd(r >> 2);
        if (r == MSR && !(v & 0x80)) {
            ls_p2_end();
            v = 0;
        }
    }
    *to = v;
}

void __attribute__((used)) p2m_wr_c(unsigned char v)
{
    if (ls_p2_on == LS_P2_NEW)
        ls_p2_begin();
    if (ls_p2_on == LS_P2_UP) {
        p2_wr(v);
        ls_p2_flush(ls_p2_whole(v));
    }
}

#ifdef LS_P2_STEP
/* A full exchange, 16 bytes each way, is 35 lines (emulated). The 9 lines in reserve, a quarter, are assumed: how much slower an adapter can be is
 * not measured. So the last one begins before line 180 and is over by V-BLANK-IN, line 224. */
#define LS_P2_STEP_LAST 180
/* In place of the hook's loop in the game's frame wait: 060FFC03 counts down at V-BLANK-OUT, and below 0 the wait is over. In the step's first
 * picture (2) the pads are read, and the wait goes on after it: no exchange there. In the last one (0) it is over before V-BLANK-IN:
 * the game's routine there asks for the pads and takes the port's IOSEL for it. */
void __attribute__((used)) p2m_wait(void)
{
    int c;

    while ((c = *(volatile signed char *)0x060FFC03) >= 0)
        if (c < 2 && ls_p2_on == LS_P2_UP && P2H.due && (c || LS_P2_LINE() < LS_P2_STEP_LAST)) {
            P2H.went = (p2_byte)p2_visit(P2_EVER);     /* due stays so long: no visit of V-BLANK-IN's cuts it off */
            P2H.due = 0;
        }
}
#endif

void __attribute__((used, noreturn)) p2m_sysres_c(void)
{
    unsigned long *at = p2m_par.sysres;
    int i;

    (void)p2_mask();
    ls_p2_end();
    for (i = 0; i < 3; i++)
        at[i] = p2m_par.was[i];     /* through the cache: the CPU that runs it next */
    ((void (*)(void))at)();
    for (;;)
        ;
}

#ifdef LS_P2_HANG
void __attribute__((used)) p2m_hang_c(void)
{
    ls_p2_hang();
}
#endif

#ifdef LS_P2_ZERO
/* In place of common/zero.h's zero(), for a hook that clears the memory the module lies in: all but the module's own range. */
void __attribute__((used)) p2m_zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if (((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100) && (unsigned long)p - LS_P2_ZERO >= LS_P2_ZERO_N)
            *p = 0;
}
#endif

/* The caller keeps every register but the r0 of a read: r5 is where it lies. T is kept too. */
__asm__(".text\n  .align 2\n"
#ifdef LS_P2_DIRECT
        /* p2m_rd and p2m_wr are entered by the jump that adapterfile.py puts into the hook, which has laid r0 on the stack. For a hook that calls
         * them itself. The branches go to local labels: --relax puts one to a global symbol wrong. */
        ".global _p2m_rd0\n_p2m_rd0:\n  bra 4f\n  mov.l r0,@-r15\n"
        ".global _p2m_wr0\n_p2m_wr0:\n  bra 5f\n  mov.l r0,@-r15\n"
#endif
        ".global _p2m_rd\n_p2m_rd:\n4:\n"
        "  mov.l r1,@-r15\n  mov.l 1f,r1\n  bra 3f\n  mov.l r2,@-r15\n"
        ".global _p2m_wr\n_p2m_wr:\n5:\n"
        "  mov.l r1,@-r15\n  mov.l 2f,r1\n  mov.l r2,@-r15\n"
        "3:\n  movt r2\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n"
        "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n  sts.l pr,@-r15\n"
        "  mov r15,r5\n  jsr @r1\n  add #36,r5\n"
        "  lds.l @r15+,pr\n  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n"
        "  mov.l @r15+,r4\n  mov.l @r15+,r3\n  mov.l @r15+,r2\n  shlr r2\n  mov.l @r15+,r2\n  mov.l @r15+,r1\n"
        "  rts\n  mov.l @r15+,r0\n"
        "  .align 2\n1: .long _p2m_rd_c\n2: .long _p2m_wr_c\n"
#ifdef LS_P2_HANG                   /* the caller keeps every register */
        ".global _p2m_hang\n_p2m_hang:\n"
        "  mov.l r0,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n"
        "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n  sts.l pr,@-r15\n"
        "  mov.l 1f,r1\n  jsr @r1\n  nop\n"
        "  lds.l @r15+,pr\n  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n"
        "  mov.l @r15+,r3\n  mov.l @r15+,r2\n  mov.l @r15+,r1\n  rts\n  mov.l @r15+,r0\n"
        "  .align 2\n1: .long _p2m_hang_c\n"
#endif
        ".global _p2m_sysres\n_p2m_sysres:\n"
        "  mov.l 1f,r0\n  jmp @r0\n  add #4,r15\n"
        "  .align 2\n1: .long _p2m_sysres_c\n");
