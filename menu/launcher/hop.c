/* menu/launcher/hop.c -- exit B of the launcher error screen. BSD-3-Clause. */
#include <stdint.h>
#include "satiator.h"
#include "vdp2txt.h"

__attribute__((section(".hop"), noinline, noreturn)) void om_hop_to_official(void)
{
    int (**get_mpeg_rom)(uint32_t, uint32_t, uint32_t) = (int (**)(uint32_t, uint32_t, uint32_t))0x06000298;
    volatile uint16_t *back = (volatile uint16_t *)(0x25E00000u + OM_TXT_BACK_OFF);
    uint32_t sr;
    __asm__ volatile ("stc sr,%0" : "=r"(sr));
    sr |= 0xF0;
    __asm__ volatile ("ldc %0,sr" : : "r"(sr));
    if ((*get_mpeg_rom)(2, 2, 0x200000) < 0)
        for (;;) *back = 0x001F;          /* red back screen: a visible failure that runs no overwritten code */
    __asm__ volatile ("mov.l   1f,r1\n\t"            /* CCR, HWF-13 */
                      "mov     #17,r0\n\t"           /* 0x11 = CP | CE */
                      "mov.b   r0,@r1\n\t"
                      "bra     2f\n\t"
                      "nop\n\t"
                      ".align  2\n"
                      "1:  .long   0xFFFFFE92\n"
                      "2:\n" : : : "r0", "r1", "memory");
    ((void (*)(uint32_t))0x200000)(S_BOOT_NO_AUTOLOAD);
    for (;;) *back = 0x7C00;              /* blue: the official menu returned, which it never should */
}
