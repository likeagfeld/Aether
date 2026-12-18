/* menu/launcher/igr.c -- arming the in-game reset (M6 Task 20a; see igr.h for the chain, task-20a-report.md for
 * the BIOS evidence). Three pieces:
 *  - om_igr_install/uninstall (launcher, before/after the loadcd_boot loop): the BIOS copy vector 0x06000238;
 *  - om_igr_w (launcher .text, LWRAM): what the BIOS calls through that vector. The BIOS calls it only from
 *    loadcd_boot's last step (the save of 0x060002A0/0x06000380 before the warm re-init: descriptor {8, 0x06000D00,
 *    0x060002A0} then {0x10, 0x06000D20, 0x06000380}, ROM 0x19E8 on v1.00-v1.03), with r7 = the vector itself for
 *    the second call. It keeps r0-r7 and pr, arms once on the first descriptor, then tail-jumps to the BIOS routine;
 *  - the hook (section .igrhook, position-free: 0.2 stages it per boot where om_igr_place finds room, igr.h): its data
 *    long D_CELL is what 0x06002270 points at, so the security code's `mov.l @r2,r2; jsr @r2` lands on the hook. The
 *    hook copies the stub image to OM_IGR_STUB, then the guard image to OM_IGR_GUARD (igrguard.c; the BIOS re-init
 *    that would restore 0x060003C0 has already run), checks the sum of both against the one om_igr_w stored (after
 *    sealing the staged stub, om_igr_seal), sets 0x0600026C = the guard, arms Kai's block (cheats), puts 0x06002270
 *    back, and tail-jumps (jmp, pr untouched) to the eraser (.igrerase, at OM_IGR_ERASE), which zeroes the whole
 *    window -- IP bytes that were zero, or past the IP's end -- and jumps to the BIOS read at *(0x06000284). Writes go
 *    through the cached addresses: the SH-2 cache is write-through and updates hit lines, so no purge is needed.
 * BSD-3-Clause. */
#include <stdint.h>
#include <string.h>
#include "igr.h"
#include "chkai.h"

_Static_assert(OM_CHK_MAX == 400u && OM_CHK_GUARD == 76u, "sbuild.py CHK_MAX / CHK_GUARD and omsat/igrfit.py assume 400 + 76 B");

extern char __igr_lma[], __igr_hook_start[], __igr_hook_end[], __igr_stub_start[], __igr_stub_end[], __igr_stub_lma[];
extern char __igr_guard_start[], __igr_guard_end[], __igr_erase_start[], __igr_erase_end[], __igr_erase_lma[];
extern char om_igr_bios_execdmp[];                 /* igrstub.c: a long in the stub image (VMA in its home) */
extern char om_igr_hook[], __igr_data[];           /* the hook's entry and its data longs (OM_IGR_D_*), linked */
void om_igr_w(void);
#ifdef OM_L1_HARNESS
#include "l1sweep.h"
#endif

/* the hook's data longs, at __igr_data in the staged copy (the asm below reads them through mova) */
enum { D_CELL, D_SUM, D_ON, D_STUB, D_CHK, D_CHKSRC = D_CHK + 7, D_ERASE, D_ELONGS, D_N };

__attribute__((used)) static uint32_t s_orig238;   /* read by om_igr_w (asm) */
static int s_installed, s_armed, s_igr;
static const uint8_t *s_chsrc;
static uint32_t s_chlen, s_chplace, s_chmaster, s_chtrapa, s_chvec, s_base;

#define HOOK_B ((uint32_t)(__igr_hook_end - __igr_hook_start))
#define IMG_B  ((uint32_t)(__igr_stub_end - __igr_stub_start) + (uint32_t)(__igr_guard_end - __igr_guard_start))
static uint32_t stage_bytes(void)
{
    return HOOK_B + (s_igr ? IMG_B : 0u) + (s_chlen ? s_chlen + OM_CHK_GUARD : 0u);
}

/* the window for this boot: the cheat block's place must stay clear of it (the hook copies the block there) */
static uint32_t plan(void)
{
    return om_igr_place((const uint8_t *)OM_IGR_IP, stage_bytes(), s_chlen ? s_chplace : 0u,
                        s_chlen ? s_chplace + s_chlen : 0u);
}

void om_igr_set_cheats(const uint8_t *img, uint32_t len, uint32_t place, uint32_t master, uint16_t trapa, uint8_t vec)
{
    s_chsrc = img;
    s_chlen = img && !(len & 3u) && len <= OM_CHK_MAX ? len : 0u;
    s_chplace = place;
    s_chmaster = master;
    s_chtrapa = trapa;
    s_chvec = vec;
}

void om_igr_w_arm(const uint32_t *d)
{
    uint8_t *base;
    uint32_t *dat, *p;
    uint32_t sum = 0, i, n, off;
    if (s_armed || d[0] != 8u || d[1] != 0x06000D00u || d[2] != 0x060002A0u)
        return;
    s_armed = 1;
    if (om_igr_ip_check((const uint8_t *)OM_IGR_IP, 0) != OM_IGR_OK || plan() != s_base)
        return;                                                    /* the IP the BIOS loaded: re-checked */
    base = (uint8_t *)s_base;
    memcpy(base, __igr_lma, HOOK_B);
    dat = (uint32_t *)(base + (__igr_data - __igr_hook_start));
    memset(dat + D_SUM, 0, (D_N - D_SUM) * 4u);
    off = HOOK_B;
    if (s_igr) {                                                   /* the stub and guard images */
        p = (uint32_t *)(base + off);
        memcpy(p, __igr_stub_lma, IMG_B);                          /* stub and guard: contiguous (launcher.ld) */
        n = (uint32_t)(__igr_stub_end - __igr_stub_start) / 4u;
        /* a lid exit goes to the BIOS's own SYS_EXECDMP (igrstub.c): 0x0600026C as the BIOS set it -- the warm re-init
         * after this restores the same ROM value, and nothing of ours has written it yet in this boot */
        p[(uint32_t)(om_igr_bios_execdmp - __igr_stub_start) / 4u] =
            om_igr_bios_execdmp_of(*(volatile uint32_t *)OM_IGR_EXECDMP);
        (void)om_igr_seal(p, n);                                   /* what SYS_EXECDMP's guard checks (igrguard.c) */
        for (i = 0; i < IMG_B / 4u; i++)                           /* the hook sums stub + guard as it copies them */
            sum += p[i];
        dat[D_SUM] = sum;
        dat[D_ON] = 1;
        dat[D_STUB] = (uint32_t)p;
        off += IMG_B;
    }
#ifdef OM_L1_HARNESS
    om_l1_canary_stage(s_base + stage_bytes());
#endif
    if (s_chlen) {                                                 /* Kai's block, then the cheat guard (chkai.h) */
        const uint32_t *src = (const uint32_t *)s_chsrc;
        uint32_t s = 0, k;
        memcpy(base + off, s_chsrc, s_chlen + OM_CHK_GUARD);
        for (k = 0; k < (s_chlen + OM_CHK_GUARD) / 4u; k++)       /* the staging's sum: block and guard */
            s += src[k];
        dat[D_CHK + 0] = s_chplace;
        dat[D_CHK + 1] = s_chlen;
        dat[D_CHK + 2] = s;
        dat[D_CHK + 3] = s_chmaster;
        dat[D_CHK + 4] = s_chtrapa;
        dat[D_CHK + 5] = 0x06000000u + 4u * s_chvec;               /* the BIOS VBR table, restored by the re-init */
        dat[D_CHK + 6] = OM_CHK_GUARD_HOME;                        /* the trapa's vector: the guard, not the block */
        dat[D_CHKSRC] = (uint32_t)(base + off);
        off += s_chlen + OM_CHK_GUARD;
    }
    dat[D_ERASE] = s_base;                                         /* the eraser zeroes the whole window */
    dat[D_ELONGS] = off / 4u;
    dat[D_CELL] = s_base + (uint32_t)(om_igr_hook - __igr_hook_start);
    memcpy((void *)OM_IGR_ERASE, __igr_erase_lma, (size_t)(__igr_erase_end - __igr_erase_start));
    *(volatile uint32_t *)OM_IGR_SEC_CELL = (uint32_t)&dat[D_CELL];   /* *cell = the hook */
}

int om_igr_install(void) { return om_igr_install_mode(1); }

int om_igr_install_mode(int igr)
{
    int rc;
    s_igr = igr != 0;
    rc = om_igr_ip_check((const uint8_t *)OM_IGR_IP, 0);
    if (rc == OM_IGR_OK && !(s_base = plan()))
        rc = OM_IGR_E_IPSIZE;                                      /* no window for this IP (igr.h) */
    if (rc != OM_IGR_OK)
        return rc;
    s_armed = 0;
    s_orig238 = *(volatile uint32_t *)OM_IGR_COPYVEC;
    *(volatile uint32_t *)OM_IGR_COPYVEC = (uint32_t)om_igr_w;
    s_installed = 1;
    return OM_IGR_OK;
}

void om_igr_uninstall(void)
{
    if (s_installed)
        *(volatile uint32_t *)OM_IGR_COPYVEC = s_orig238;
    s_installed = 0;
    s_chlen = 0;
}

__asm__(
    "    .text\n"
    "    .global _om_igr_w\n"
    "    .align 2\n"
    "_om_igr_w:\n"                     /* r0 = descriptor; keep r0-r7 (r7 = this vector for the 2nd call) */
    "    mov.l   r0,@-r15\n"
    "    mov.l   r1,@-r15\n"
    "    mov.l   r2,@-r15\n"
    "    mov.l   r3,@-r15\n"
    "    mov.l   r4,@-r15\n"
    "    mov.l   r5,@-r15\n"
    "    mov.l   r6,@-r15\n"
    "    mov.l   r7,@-r15\n"
    "    sts.l   pr,@-r15\n"
    "    mov.l   1f,r1\n"
    "    jsr     @r1\n"
    "    mov     r0,r4\n"
    "    lds.l   @r15+,pr\n"
    "    mov.l   @r15+,r7\n"
    "    mov.l   @r15+,r6\n"
    "    mov.l   @r15+,r5\n"
    "    mov.l   @r15+,r4\n"
    "    mov.l   @r15+,r3\n"
    "    mov.l   @r15+,r2\n"
    "    mov.l   @r15+,r1\n"
    "    mov.l   @r15+,r0\n"
    "    mov.l   2f,r1\n"                 /* the BIOS routine clobbers r1 itself (ROM 0x2C0) */
    "    mov.l   @r1,r1\n"
    "    jmp     @r1\n"
    "    nop\n"
    "    .align 2\n"
    "1:  .long   _om_igr_w_arm\n"
    "2:  .long   _s_orig238\n"
    "\n"
    "    .section .igrhook,\"ax\",@progbits\n"
    "    .global _om_igr_hook\n"
    "    .global ___igr_data\n"
    "    .align 2\n"
    "_om_igr_hook:\n"                      /* *(*(0x06002270)): staged anywhere (om_igr_place), so position-free */
    "    mov.l   r5,@-r15\n"                 /* r4-r7 reach the BIOS read as the security code left them (M2) */
    "    mov.l   r6,@-r15\n"
    "    mova    ___igr_data,r0\n"
    "    mov     r0,r3\n"                    /* r3: the data longs (igr.c D_*) to the end */
    "    mov.l   @(8,r3),r0\n"
    "    tst     r0,r0\n"
    "    bt      7f\n"                       /* the in-game reset is off: on to the cheats */
    "    mov.l   @(12,r3),r1\n"              /* the stub image, staged right after this section */
    "    mov.l   11f,r2\n"                   /* OM_IGR_STUB */
    "    mov.l   12f,r6\n"                   /* longs */
    "    mov     #0,r5\n"
    "4:  mov.l   @r1+,r0\n"
    "    add     r0,r5\n"
    "    mov.l   r0,@r2\n"
    "    dt      r6\n"
    "    bf.s    4b\n"
    "    add     #4,r2\n"
    "    mov.l   14f,r2\n"                   /* the guard image, staged right after the stub image (r1) */
    "    mov.l   18f,r6\n"
    "6:  mov.l   @r1+,r0\n"
    "    add     r0,r5\n"
    "    mov.l   r0,@r2\n"
    "    dt      r6\n"
    "    bf.s    6b\n"
    "    add     #4,r2\n"
    "    mov.l   @(4,r3),r0\n"
    "    cmp/eq  r0,r5\n"
    "    bf      7f\n"                       /* staging damaged: leave SYS_EXECDMP to the BIOS CD player */
    "    mov.l   14f,r0\n"
    "    mov.l   15f,r1\n"
    "    mov.l   r0,@r1\n"                   /* *(0x0600026C) = the guard; it enters the stub while intact */
    "7:  mov.l   @(20,r3),r6\n"              /* Kai's cheat block (0.2, Task C): its length (0: none) */
    "    tst     r6,r6\n"
    "    bt      5f\n"
    "    mov.l   @(16,r3),r2\n"              /* its place */
    "    mov.l   @(44,r3),r1\n"              /* the staged block */
    "    shlr2   r6\n"
    "    mov     #0,r5\n"
    "8:  mov.l   @r1+,r0\n"
    "    add     r0,r5\n"
    "    mov.l   r0,@r2\n"
    "    dt      r6\n"
    "    bf.s    8b\n"
    "    add     #4,r2\n"
    "    mov.l   @(40,r3),r2\n"              /* the cheat guard (chkai.h), staged after the block: its home */
    "    mov     #19,r6\n"                   /* OM_CHK_GUARD / 4 */
    "9:  mov.l   @r1+,r0\n"
    "    add     r0,r5\n"
    "    mov.l   r0,@r2\n"
    "    dt      r6\n"
    "    bf.s    9b\n"
    "    add     #4,r2\n"
    "    mov.l   @(24,r3),r0\n"
    "    cmp/eq  r0,r5\n"
    "    bf      5f\n"                       /* staging damaged: no vector, no trapa, the cheats stay inert */
    "    mov.l   @(36,r3),r1\n"              /* the trapa's vector: the guard, which enters the block while intact */
    "    mov.l   @(40,r3),r0\n"
    "    mov.l   r0,@r1\n"
    "    mov.l   @(28,r3),r1\n"              /* the master address */
    "    mov.l   @(32,r3),r0\n"              /* the trapa (C30x) */
    "    mov.w   r0,@r1\n"                   /* written last: block and vector are in place by now */
    "    mov.l   22f,r0\n"
    "    or      r1,r0\n"
    "    mov     #-16,r2\n"
    "    and     r2,r0\n"
    "    mov.l   r0,@r0\n"                   /* its line's associative purge, as cwxtail.c; the block needs none:
                                              * the cache is write-through and updates the lines it hits */
    "5:\n"
#ifdef OM_L1_HARNESS
    /* the L1 sweep's canaries (l1sweep.h): after the re-init, before the 1st read, n spots of 400 B get a pattern */
    "    mov.l   23f,r1\n"
    "    mov.l   @r1+,r6\n"
    "    tst     r6,r6\n"
    "    bt      3f\n"
    "    mov.l   @r1+,r0\n"
    "1:  mov.l   @r1+,r2\n"
    "    mov     #100,r5\n"
    "2:  mov.l   r0,@r2\n"
    "    dt      r5\n"
    "    bf.s    2b\n"
    "    add     #4,r2\n"
    "    dt      r6\n"
    "    bf      1b\n"
    "3:\n"
#endif
    "    mov.l   16f,r1\n"
    "    mov.l   17f,r0\n"
    "    mov.l   r0,@r1\n"                   /* *(0x06002270) = 0x06000284 again */
    "    mov.l   @(48,r3),r1\n"              /* the window, for the eraser */
    "    mov.l   @(52,r3),r2\n"
    "    mov.l   @r15+,r6\n"
    "    mov.l   @r15+,r5\n"
    "    mov.l   10f,r0\n"
    "    jmp     @r0\n"                      /* the eraser (pr untouched): zeroes the window, then the BIOS read */
    "    nop\n"
    "    .align 2\n"
    "10: .long   _om_igr_erase\n"
    "11: .long   ___igr_stub_start\n"
    "12: .long   ___igr_stub_longs\n"
    "14: .long   _om_igr_guard\n"
    "15: .long   0x0600026C\n"
    "16: .long   0x06002270\n"
    "17: .long   0x06000284\n"
    "18: .long   ___igr_guard_longs\n"
    "22: .long   0x40000000\n"
#ifdef OM_L1_HARNESS
    "23: .long   0x06009FC8\n"                /* l1sweep.h OM_L1_CANARY_TAB */
#endif
    "    .align 2\n"
    "___igr_data:\n"                         /* igr.c D_*: cell (= the hook), sum, on, stub image, Kai's step {dst,
                                              * len, sum, master, trapa, vector, guard}, block image, window, longs */
    "    .long   0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0\n"
    "\n"
    "    .section .igrerase,\"ax\",@progbits\n"
    "    .global _om_igr_erase\n"
    "    .align 2\n"
    "_om_igr_erase:\n"                     /* r1 = the window, r2 = its longs (> 0): the IP as the BIOS loaded it */
    "    mov     #0,r0\n"
    "1:  mov.l   r0,@r1\n"
    "    dt      r2\n"
    "    bf.s    1b\n"
    "    add     #4,r1\n"
    "    mov.l   2f,r0\n"
    "    mov.l   @r0,r0\n"
    "    jmp     @r0\n"                      /* the BIOS read; returns to the security code */
    "    nop\n"
    "    .align 2\n"
    "2:  .long   0x06000284\n"
    "    .text\n");
