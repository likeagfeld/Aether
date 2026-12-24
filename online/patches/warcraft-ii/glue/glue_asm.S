/*
 * glue_asm.S -- the SH-2 pieces C cannot express: SR/VBR access, the fatal
 * entry (stack switch), the four exception stubs, the vector-mode VBL ISR.
 *
 * SH7604 facts used (SH7604_Hardware.txt, read this session):
 *  - Exception / interrupt entry pushes SR then PC (l.4080-4081,
 *    l.4183-4184), so on handler entry @r15 = PC, @(4,r15) = SR.
 *  - Vector table address = VBR + vector * 4 (Table 4.3, l.3841-3866).
 *  - RTE pops PC then SR from @r15.
 * Symbols carry the toolchain's user label prefix (__USER_LABEL_PREFIX__).
 */
#define XB_CAT2(a, b) a##b
#define XB_CAT(a, b) XB_CAT2(a, b)
#define SYM(x) XB_CAT(__USER_LABEL_PREFIX__, x)

#define HALT_STACK_BYTES 1024   /* XB_HALT_STACK_WORDS * 4 (halter.h) */

        .text
        .align  2

/* u32 xb_get_vbr(void) */
        .global SYM(xb_get_vbr)
SYM(xb_get_vbr):
        stc     vbr, r0
        rts
        nop

/* u32 xb_get_sr(void) */
        .global SYM(xb_get_sr)
SYM(xb_get_sr):
        stc     sr, r0
        rts
        nop

/* void xb_set_sr(u32 sr) */
        .global SYM(xb_set_sr)
SYM(xb_set_sr):
        ldc     r4, sr
        rts
        nop

/* void xb_sr_mask(void): SR.I = 15 */
        .global SYM(xb_sr_mask)
SYM(xb_sr_mask):
        stc     sr, r0
        or      #0xF0, r0
        ldc     r0, sr
        rts
        nop

/* void xb_fatal(u32 code): failure-path halt. PC = our caller (PR). */
        .global SYM(xb_fatal)
SYM(xb_fatal):
        sts     pr, r5                  /* pc   = return address */
        stc     sr, r6                  /* sr   */
        mov     r15, r7                 /* sp   */
        stc     sr, r0
        or      #0xF0, r0
        ldc     r0, sr
        mov.l   .Lf_stack, r15
        mov     #1, r0                  /* kind = XB_PCK_FAILPATH (5th arg) */
        mov.l   r0, @-r15
        mov.l   .Lf_main, r0
        jsr     @r0
        nop
.Lf_spin:
        bra     .Lf_spin
        nop
        .align  2
.Lf_stack:
        .long   SYM(xb_halt_stack) + HALT_STACK_BYTES
.Lf_main:
        .long   SYM(xb_halt_main)

/* void xb_ip_run_on_stack(u32 sp, u32 fn, u32 tries)
 * SYS_Exit IP-check-and-run tail (W16 FUN_00203C96 + FUN_00203E00, measured):
 * switch r15 to sp, call fn(0) while it returns >= 0, at most tries+1 times,
 * then restore r15 and return. r8-r11 are callee-saved (pushed first). */
        .global SYM(xb_ip_run_on_stack)
SYM(xb_ip_run_on_stack):
        mov.l   r8, @-r15
        mov.l   r9, @-r15
        mov.l   r10, @-r15
        mov.l   r11, @-r15
        sts.l   pr, @-r15
        mov     r15, r11                /* old SP */
        mov     r5, r8                  /* fn */
        mov     r6, r9                  /* tries */
        mov     #0, r10                 /* count */
        mov     r4, r15                 /* SP = 0x06002000 (MANSYS 2.1 d) */
.Lip_loop:
        jsr     @r8
        mov     #0, r4
        cmp/pz  r0
        bf      .Lip_done               /* < 0: stop */
        cmp/gt  r9, r10
        bf/s    .Lip_loop
        add     #1, r10
.Lip_done:
        mov     r11, r15
        lds.l   @r15+, pr
        mov.l   @r15+, r11
        mov.l   @r15+, r10
        mov.l   @r15+, r9
        rts
        mov.l   @r15+, r8

/* u32 xb_cd_poll(u32 addr, u32 mask, u32 tries): fixed 5-instruction poll
 * (mov.w / tst / bf / dt / bf) so cdreset.c's wall-time bounds do not depend
 * on the port's -O level. */
        .global SYM(xb_cd_poll)
SYM(xb_cd_poll):
.Lcp_loop:
        mov.w   @r4, r0
        tst     r5, r0
        bf      .Lcp_hit
        dt      r6
        bf      .Lcp_loop
        rts
        mov     #0, r0
.Lcp_hit:
        rts
        mov     #1, r0

/* void xb_cd_delay(u32 n): n iterations of dt / bf (2 instructions). */
        .global SYM(xb_cd_delay)
SYM(xb_cd_delay):
.Lcd_loop:
        dt      r4
        bf      .Lcd_loop
        rts
        nop

/* Exception stubs: vectors 4, 6, 9, 10. r4 = vector number. */
        .global SYM(xb_exc_v4)
SYM(xb_exc_v4):
        bra     .Lexc_common
        mov     #4, r4
        .global SYM(xb_exc_v6)
SYM(xb_exc_v6):
        bra     .Lexc_common
        mov     #6, r4
        .global SYM(xb_exc_v9)
SYM(xb_exc_v9):
        bra     .Lexc_common
        mov     #9, r4
        .global SYM(xb_exc_v10)
SYM(xb_exc_v10):
        bra     .Lexc_common
        mov     #10, r4
.Lexc_common:
        /* Address-error / illegal-instruction entry does not change SR.I
         * (SH7604_Hardware.txt l.3823-3824): mask first. The frame is NOT
         * read here (a wild r15 would fault again); C validates r15. */
        mov     #-16, r0
        extu.b  r0, r0
        ldc     r0, sr
        mov     r15, r5                 /* r15 at entry -> xb_halt_exception */
        sts     pr, r0
        mov.l   .Le_pr, r1
        mov.l   r0, @r1                 /* xb_exc_pr */
        mov.l   .Le_stack, r15          /* faulting SP is untrusted */
        mov.l   .Le_halt, r0
        jsr     @r0                     /* xb_halt_exception(vec, old_sp) */
        nop
.Le_spin:
        bra     .Le_spin
        nop
        .align  2
.Le_pr:
        .long   SYM(xb_exc_pr)
.Le_stack:
        .long   SYM(xb_halt_stack) + HALT_STACK_BYTES
.Le_halt:
        .long   SYM(xb_halt_exception)

/* Stall halt: entered by call (SLOT mode) or by RTE redirect (VECTOR mode). */
        .global SYM(xb_halt_stall)
SYM(xb_halt_stall):
        mov     #-16, r0
        extu.b  r0, r0
        ldc     r0, sr
        mov     r15, r4
        mov.l   .Ls_stack, r15
        mov.l   .Ls_c, r0
        jsr     @r0                     /* xb_halt_stall_c(sp) */
        nop
.Ls_spin:
        bra     .Ls_spin
        nop
        .align  2
.Ls_stack:
        .long   SYM(xb_halt_stack) + HALT_STACK_BYTES
.Ls_c:
        .long   SYM(xb_halt_stall_c)

/*
 * VECTOR-mode V-Blank-IN ISR. Two reserved words above the saved registers
 * become a synthetic [handler][SR] frame so RTE "calls" the chained handler
 * with every register restored and the original [PC][SR] frame intact
 * beneath it, exactly as that handler would have seen it.
 *
 * Stack after the saves (offsets from r15):
 *   0 macl  4 mach  8 pr  12 r7 16 r6 20 r5 24 r4 28 r3 32 r2 36 r1 40 r0
 *  44 slot0 (handler)  48 slot1 (SR)  52 interrupted PC  56 interrupted SR
 */
        .global SYM(xb_vbl_isr)
SYM(xb_vbl_isr):
        add     #-8, r15
        mov.l   r0, @-r15
        mov.l   r1, @-r15
        mov.l   r2, @-r15
        mov.l   r3, @-r15
        mov.l   r4, @-r15
        mov.l   r5, @-r15
        mov.l   r6, @-r15
        mov.l   r7, @-r15
        sts.l   pr, @-r15
        sts.l   mach, @-r15
        sts.l   macl, @-r15
        mov.l   @(52, r15), r4          /* interrupted PC */
        mov.l   .Lv_core, r0
        jsr     @r0                     /* r0 = xb_vbl_core(pc) */
        nop
        lds.l   @r15+, macl
        lds.l   @r15+, mach
        lds.l   @r15+, pr
        mov.l   @r15+, r7
        mov.l   @r15+, r6
        mov.l   @r15+, r5
        mov.l   @r15+, r4
        mov.l   @r15+, r3
        mov.l   @r15+, r2
        /* now: 0 r1  4 r0  8 slot0  12 slot1  16 PC  20 SR */
        tst     r0, r0
        bf      .Lv_redirect
        mov.l   .Lv_orig, r0
        mov.l   @r0, r0
        tst     r0, r0
        bt      .Lv_noorig
        mov.l   r0, @(8, r15)           /* slot0 = chained handler */
        stc     sr, r0
        mov.l   r0, @(12, r15)          /* slot1 = current SR */
        mov.l   @r15+, r1
        mov.l   @r15+, r0
        rte                             /* -> handler, frame [PC][SR] intact */
        nop
.Lv_noorig:
        mov.l   @r15+, r1
        mov.l   @r15+, r0
        add     #8, r15
        rte
        nop
.Lv_redirect:
        mov.l   .Lv_stall, r0
        mov.l   r0, @(16, r15)          /* resume in the halter ... */
        mov     #-16, r0
        extu.b  r0, r0
        mov.l   r0, @(20, r15)          /* ... with SR.I = 15 */
        mov.l   @r15+, r1
        mov.l   @r15+, r0
        add     #8, r15
        rte
        nop
        .align  2
.Lv_core:
        .long   SYM(xb_vbl_core)
.Lv_orig:
        .long   SYM(xb_vbl_orig)
.Lv_stall:
        .long   SYM(xb_halt_stall)
