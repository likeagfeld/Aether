/* menu/launcher/igrguard.c -- SYS_EXECDMP's guard. BSD-3-Clause. */
#include <stdint.h>
#include "igr.h"

#ifdef IGR_HOST_TEST
uint32_t igr_g_rd32(uint32_t a);
void igr_g_wr8(uint32_t a, uint8_t v);
void igr_g_enter(void);

void om_igr_guard(void)
{
    uint32_t a, s = 0;
    for (a = OM_IGR_STUB; a < OM_IGR_STUB_END; a += 4u)
        s += igr_g_rd32(a);
    if (s == OM_IGR_SEAL) {
        igr_g_enter();
        return;
    }
    for (;;) {
        igr_g_wr8(0x20100063u, 1u);            /* SMPC SF */
        igr_g_wr8(0x2010001Fu, 0x0Du);         /* SMPC COMREG = SYSRES */
    }
}
#else
__asm__(
    "    .section .igrguard,\"ax\",@progbits\n"
    "    .global _om_igr_guard\n"
    "    .align 2\n"
    "_om_igr_guard:\n"
    "    mov.l   3f,r1\n"                    /* the stub home */
    "    mov.w   4f,r3\n"                    /* its longs */
    "    mov     #0,r0\n"
    "1:  mov.l   @r1+,r2\n"
    "    dt      r3\n"
    "    bf.s    1b\n"
    "    add     r2,r0\n"
    "    cmp/eq  #-91,r0\n"                  /* == OM_IGR_SEAL */
    "    bf.s    5f\n"
    "    mov.l   3f,r1\n"
    "    jmp     @r1\n"                      /* intact: the stub */
    "5:  stc     sr,r0\n"                    /* damaged: mask every interrupt level */
    "    or      #0xF0,r0\n"
    "    ldc     r0,sr\n"
    "    mov.l   6f,r1\n"                    /* SMPC SF */
    "    mov     r1,r2\n"
    "    add     #-68,r2\n"                  /* SMPC COMREG */
    "    mov     #1,r3\n"
    "    mov     #13,r4\n"                   /* SYSRES */
    "7:  mov     #16,r0\n"
    "    shll16  r0\n"
    "8:  dt      r0\n"
    "    bf      8b\n"
    "    mov.b   r3,@r1\n"                   /* SF = 1 */
    "    bra     7b\n"
    "    mov.b   r4,@r2\n"                   /* COMREG = 0DH */
    "4:  .word   0x0152\n"
    "    .align 2\n"
    "3:  .long   0x06002800\n"
    "6:  .long   0x20100063\n"
    "    .text\n");
#endif
