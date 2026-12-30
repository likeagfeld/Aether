/* menu/launcher/lvec.c -- see lvec.h. BSD-3-Clause. */
#include "lseq.h"
#include "lvec.h"
#include "vdp2txt.h"

__asm__(
    "    .section .text.omvec,\"ax\",@progbits\n"
    "    .align 4\n"
    "    .global _om_vec_stubs\n"
    "_om_vec_stubs:\n"
    "    .set omv_n, 0\n"
    "    .rept 128\n"
    "    mov.l   r0,@-r15\n"
    "    mov     #omv_n,r0\n"
    "    bra     _om_vec_common\n"
    "    nop\n"
    "    .set omv_n, omv_n + 1\n"
    "    .endr\n"
    "    .global _om_vec_common\n"
    "_om_vec_common:\n"
    "    mov     r0,r4\n"
    "    mov.l   @(4,r15),r5\n"
    "    mov.l   @(8,r15),r6\n"
    "    mov.l   1f,r0\n"
    "    ldc     r0,sr\n"
    "    mov.l   2f,r15\n"
    "    mov.l   3f,r0\n"
    "    jmp     @r0\n"
    "    nop\n"
    "    .align 2\n"
    "1:  .long   0x000000F0\n"
    "2:  .long   __stack_top\n"
    "3:  .long   _om_exc\n"
    "    .section .rodata.omvec,\"a\",@progbits\n"
    "    .align 4\n"
    "    .global _om_vectab\n"
    "_om_vectab:\n"
    "    .set omv_n, 0\n"
    "    .rept 128\n"
    "    .long   _om_vec_stubs + omv_n * 8\n"
    "    .set omv_n, omv_n + 1\n"
    "    .endr\n"
    "    .text\n");

static uint32_t s_entry_vbr;
static int s_saved;

void om_vec_install(void)
{
    uint32_t v;
    if (!s_saved) {
        __asm__ volatile ("stc vbr,%0" : "=r"(v));
        s_entry_vbr = v;
        s_saved = 1;
    }
    __asm__ volatile ("ldc %0,vbr" : : "r"((uint32_t)om_vectab) : "memory");
}

void om_vec_to_entry(void)
{
    __asm__ volatile ("ldc %0,vbr" : : "r"(s_entry_vbr) : "memory");
}

uint32_t om_vec_entry_vbr(void) { return s_entry_vbr; }

static char *cat(char *d, const char *s)
{
    while (*s) *d++ = *s++;
    *d = 0;
    return d;
}

void om_exc(uint32_t vec, uint32_t pc, uint32_t sr)
{
    static char what[48], detail[48];
    char h[9];
    static om_lerr e;                                   /* its unset fields are 0 */
    char *p;
    om_txt_display(1);
    p = cat(what, "EXC: ");
    p = cat(p, om_exc_name(vec));
    p = cat(p, " PC=");
    om_hex8(h, pc);
    cat(p, h);
    p = cat(detail, "SR=");
    om_hex8(h, sr);
    p = cat(p, h);
    p = cat(p, " VBR0=");
    om_hex8(h, s_entry_vbr);
    cat(p, h);
    e.step = om_lseq_step();
    e.rc = (int)vec;
    e.what = what;
    e.detail = detail;
    om_fail_screen(&e);
}
