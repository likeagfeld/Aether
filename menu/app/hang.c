/* menu/app/hang.c -- see hang.h. BSD-3-Clause. */
#include "sgl.h"
#include "satiator.h"
#include "audio.h"
#include "hang.h"
#include "stall.h"
#include "text.h"
#include "pad.h"
#ifdef OM_HANG_ON

volatile uint32_t om_hang_beat;
volatile uint8_t om_hang_tag;
volatile uint8_t om_hang_clr;     /* the hook cleared a shown stall: om_hang_reclear writes it again */
static om_stall s_st;

void om_hang_check(const uint32_t *sp);
__asm__(
    "    .section .text.om_hang_vbl,\"ax\",@progbits\n"
    "    .align 2\n"
    "    .global _om_hang_vbl\n"
    "_om_hang_vbl:\n"
    "    mov.l   1f,r0\n"
    "    jmp     @r0\n"
    "    mov     r15,r4\n"
    "    .align 2\n"
    "1:  .long   _om_hang_check\n"
    "    .text\n");

/* one NBG0 row: label and n hex words (n 0: a blank row) -- cold */
static __attribute__((cold, noinline, optimize("Os"))) void row(int y, const char *label, const uint32_t *v, int n)
{
    char l[41];
    om_stall_hex(l, n ? label : "", v, n);
    om_text_put(0, y, l, 40);
}

uint32_t om_exc[4];                  /* an exception: vector, PC, SR, PR (the stubs below write it) */

static void trace(int on);
/* NBG0 row 2: the stall (sp: the hook's stack, see above), or blank (sp 0); row 3 an exception's registers */
static __attribute__((cold, noinline, optimize("Os"))) void show(const uint32_t *sp)
{
    uint32_t v[4];
    if (sp) { v[0] = sp[24]; v[1] = sp[14]; v[2] = (uint32_t)(sp + 26); v[3] = om_hang_tag; }
    row(2, "HANG", v, sp ? 4 : 0);                              /* PC, PR, SP, the phase */
    if (om_exc[0]) row(3, "EXC", om_exc, 4);
    om_hang_clr = !sp;
}

/* With the watchdog's show, and while L + Z are held (om_hang_check), so a screen that is only stuck (a
 * launch that never starts) shows them too */
static __attribute__((cold, noinline, optimize("Os"))) void trace(int on)
{
    uint32_t v[4];
    char lab[12];
    int i;
    v[0] = s_diag.tmo; v[1] = (uint32_t)s_diag.max_cmd << 16 | s_diag.tmo_cmd; v[2] = s_diag.max_polls; v[3] = s_diag.ok;
    row(4, "SAT", v, on ? 4 : 0);
    for (i = 0; i < S_CMDLOG_N; i++) {
        unsigned at = (s_cmdlog.at + 1u + (unsigned)i) & (S_CMDLOG_N - 1u);
        int k;
        for (k = 0; k < 7 && s_cmdlog.path[at][k]; k++) lab[k] = s_cmdlog.path[at][k];
        lab[k] = 0;
        v[0] = s_cmdlog.cmd[at];
        row(5 + i, k ? lab : "-", v, on);               /* "INE.IDX 00009100" */
    }
    v[0] = s_cmdlog.open; v[1] = s_cmdlog.open_max;
    row(5 + S_CMDLOG_N, "FILES", v, on ? 2 : 0);          /* open now, at most */
}

__attribute__((cold, noinline, optimize("Os"))) void om_hang_reclear(void)
{
    om_hang_clr = 0;
    row(2, "", 0, 0);
}

/* Row 2 says so while it waits (stall.h's hint), and is blanked when it answers -- the clear written again
 * from the main loop, as the HANG's (om_hang_clr) */
static __attribute__((cold, noinline, optimize("Os"))) void busy_row(int on)
{
    if (on) om_text_put(0, 2, "CARD BUSY", 40);
    else { row(2, "", 0, 0); om_hang_clr = 1; }
}

__attribute__((optimize("Os"))) void om_hang_check(const uint32_t *sp)
{
    static om_stall_view s_view;
    uint16_t pad = 0xFFFFu;
    int ev;
    om_audio_vblank();
#ifndef OMSAT_FAKECARD                                          /* (the fake build's pad is a script: none here) */
    pad = om_pad_held();
#endif
    ev = om_stall_step(&s_st, om_hang_beat, s_diag.busy != 0);
    if (ev == OM_STALL_HINT || ev == OM_STALL_UNHINT) busy_row(ev == OM_STALL_HINT);
    else if (ev != OM_STALL_NONE) show(ev == OM_STALL_SHOW ? sp : 0);
    if (om_stall_view_step(&s_view, ev, pad, PER_DGT_TL | PER_DGT_TZ)) trace(s_view.on);   /* SAT row and trace */
}

__asm__(
    "    .section .text.om_exc_stubs,\"ax\",@progbits\n"
    "    .align 2\n"
    "_om_exc4:  mov.l r0,@-r15\n    bra _om_exc_common\n    mov #4,r0\n"
    "_om_exc6:  mov.l r0,@-r15\n    bra _om_exc_common\n    mov #6,r0\n"
    "_om_exc9:  mov.l r0,@-r15\n    bra _om_exc_common\n    mov #9,r0\n"
    "_om_exc10: mov.l r0,@-r15\n    bra _om_exc_common\n    mov #10,r0\n"
    "_om_exc_common:\n"
    "    mov.l   1f,r1\n"
    "    mov.l   r0,@r1\n"
    "    mov.l   @(4,r15),r0\n"
    "    mov.l   r0,@(4,r1)\n"
    "    mov.l   @(8,r15),r0\n"
    "    mov.l   r0,@(8,r1)\n"
    "    sts     pr,r0\n"
    "    mov.l   r0,@(12,r1)\n"
    "    mov     r15,r0\n"
    "    add     #12,r0\n"
    "    mov.l   r0,@(16,r1)\n"
    "2:  bra     2b\n"
    "    nop\n"
    "    .align 2\n"
    "1:  .long   _om_exc\n"
    "    .section .data.om_exc_tab,\"aw\",@progbits\n"
    "    .align 2\n"
    "    .global _om_exc_tab\n"
    "_om_exc_tab: .long _om_exc4, _om_exc6, _om_exc9, _om_exc10\n"
    "    .text\n");
extern uint32_t om_exc_tab[4];
static const uint8_t k_vec[4] = { 4, 6, 9, 10 };

/* the four vectors and om_exc_tab trade places: once installs ours (om_exc_tab then holds the BIOS's), twice undoes */
__attribute__((cold, optimize("Os"))) void om_exc_swap(void)
{
    uint32_t *t, i, x;
    __asm__ volatile ("stc vbr,%0" : "=r"(t));
    for (i = 0; i < 4u; i++) { x = t[k_vec[i]]; t[k_vec[i]] = om_exc_tab[i]; om_exc_tab[i] = x; }
}
#endif
