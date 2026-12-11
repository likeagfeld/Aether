#include <stdint.h>
#include "sathome.h"

#ifdef SATHOME_HOST_TEST
uint16_t sh_rd16(uint32_t a);
void sh_wr16(uint32_t a, uint16_t v);
void sh_wr32(uint32_t a, uint32_t v);
uint8_t sh_rd8(uint32_t a);
void sh_wr8(uint32_t a, uint8_t v);
#define R16(a)      sh_rd16(a)
#define W16(a, v)   sh_wr16((a), (v))
#define W32(a, v)   sh_wr32((a), (v))
#define R8(a)       sh_rd8(a)
#define W8(a, v)    sh_wr8((a), (v))
#else
#define R16(a)      (*(volatile uint16_t *)(a))
#define W16(a, v)   (*(volatile uint16_t *)(a) = (v))
#define W32(a, v)   (*(volatile uint32_t *)(a) = (v))
#define R8(a)       (*(volatile uint8_t *)(a))
#define W8(a, v)    (*(volatile uint8_t *)(a) = (v))
#endif

#define HIRQ        0x25890008u
#define CR1         0x25890018u
#define CR2         0x2589001Cu
#define CR3         0x25890020u
#define CR4         0x25890024u
#define DATATRNS    0x25818000u
#define CMOK        0x0001u
#define DRDY        0x0002u
#define ESEL        0x0040u
#define EHST        0x0080u
#define EFLS        0x0200u
#define MPED        0x0800u
#define TVSTAT      0x25F80004u        /* bit 3 VBLANK, bit 2 HBLANK */
#define SMPC_IREG0  0x20100001u
#define SMPC_COMREG 0x2010001Fu
#define SMPC_SR     0x20100061u
#define SMPC_SF     0x20100063u

#define CAP_QUIET   10u                /* frames: each CD-block quiesce command */
#define CAP_CMOK    60u                /* a Satiator command accepted */
#define CAP_FLAG    300u               /* its completion flag */
#define CAP_GONE    300u               /* the disc gone (igr=e: 3-4 frames on hardware) */
#define POLLS       60000u             /* poll backstop per frame of cap */
#define SMPC_FRAMES 10u
#define SYSRES_LINES 6u                /* HBLANK edges after V-BLANK-IN: past the 300 us the manual asks for */
#define LINE_POLLS  0x100000u
#define SYSRES_TRIES 5u
#define SYSRES_WAIT 60u                /* frames between tries */

static uint32_t s_frames;
static uint16_t s_prev;

static int tick(void)                  /* 1 on a V-BLANK-IN edge; counts it */
{
    uint16_t v = (uint16_t)(R16(TVSTAT) & 8u);
    int e = v && !s_prev;
    s_prev = v;
    s_frames += (uint32_t)e;
    return e;
}

/* kind 0: until HIRQ & mask; kind 1: until the periodic status says OPEN or NODISC */
static int wait_for(int kind, uint16_t mask, uint32_t lim)
{
    uint32_t start = s_frames, n = 0, s;
    for (;;) {
        if (kind == 0) {
            if (R16(HIRQ) & mask) return 0;
        } else if (R16(HIRQ) & CMOK) {
            s = (uint32_t)(R16(CR1) >> 8);       /* PERI (0x20) with OPEN (6) or NODISC (7); REJECT 0xFF is not */
            if ((s & 0x2Eu) == 0x26u && s != 0xFFu) return 0;
        }
        (void)tick();
        if (s_frames - start >= lim || ++n > lim * POLLS) return -1;
    }
}

static int exec(uint16_t c1, uint16_t c2, uint16_t c3, uint16_t c4, uint16_t wait, uint32_t cap)
{
    W16(HIRQ, (uint16_t)~(CMOK | wait));
    W16(CR1, c1);
    W16(CR2, c2);
    W16(CR3, c3);
    W16(CR4, c4);
    if (wait_for(0, CMOK, cap < CAP_CMOK ? cap : CAP_CMOK)) return -1;
    if (wait && wait_for(0, wait, cap)) return -2;
    return 0;
}

/* buffer_write of len 0 or 1 (word), then simplecall(op, 0, 0, len) and get_check_stat: 0 done, else its error */
static int sat(uint16_t op, uint32_t word, uint16_t len)
{
    if (exec(0x9100u, 0, 0, len, EHST, CAP_FLAG) || R16(CR1) || wait_for(0, DRDY, CAP_FLAG)) return -1;
    if (len) W32(DATATRNS, word);
    W32(DATATRNS, 0);
    W32(DATATRNS, 0);
    if (exec((uint16_t)(op << 8), 0, 0, len, MPED, CAP_FLAG) || exec(0x9000u, 0, 0, 0, 0, CAP_FLAG)) return -1;
    return R16(CR1) >> 8;
}

static void smpc_idle(void)
{
    uint32_t start = s_frames, n;
    for (n = 0; (R8(SMPC_SF) & 1u) && s_frames - start < SMPC_FRAMES && n < SMPC_FRAMES * POLLS; n++)
        (void)tick();
}

/* SF clear, a pending INTBACK broken (SR bit 5), then V-BLANK-IN + 6 lines, SF = 1, COMREG = 0DH; again a second
 * later if the console did not reset */
static void sysres(void)
{
    uint32_t t, n, k, start;
    uint16_t last, v;
    for (t = 0; t < SYSRES_TRIES; t++) {
        smpc_idle();
        if (R8(SMPC_SR) & 0x20u) {
            W8(SMPC_IREG0, 0x40u);
            smpc_idle();
        }
        for (n = 0; n < 20u * POLLS && !tick(); n++)
            ;
        last = 0;
        for (n = 0, k = 0; n < LINE_POLLS && k < SYSRES_LINES; n++) {
            v = (uint16_t)(R16(TVSTAT) & 4u);
            if (v && !last) k++;
            last = v;
        }
        W8(SMPC_SF, 1u);
        W8(SMPC_COMREG, 0x0Du);
        for (start = s_frames, n = 0; s_frames - start < SYSRES_WAIT && n < SYSRES_WAIT * POLLS; n++)
            (void)tick();
    }
}

int sat_home(void)
{
#ifndef SATHOME_HOST_TEST
    __asm__ volatile("stc sr,r0\n\tor #0xF0,r0\n\tldc r0,sr" ::: "r0");   /* nothing interrupts from here on */
#endif
    s_frames = 0;
    s_prev = (uint16_t)(R16(TVSTAT) & 8u);
    (void)wait_for(0, CMOK, CAP_QUIET);                                   /* a command left pending */
    (void)exec(0x7500u, 0, 0, 0, EFLS, CAP_QUIET);                        /* Abort File */
    (void)exec(0x0600u, 0, 0, 0, 0, CAP_QUIET);                           /* End Data Transfer */
    (void)exec(0x11FFu, 0xFFFFu, 0x00FFu, 0xFFFFu, 0, CAP_QUIET);         /* pause */
    (void)exec(0x48FCu, 0, 0, 0, ESEL, CAP_QUIET);                        /* Reset Selector, all */
    if (exec(0xE000u, 0x0000u, 0x00C1u, 0x05E7u, EFLS, CAP_FLAG)) {      /* satlaunch.c api(): any failure */
        (void)exec(0x9300u, 0x0001u, 0, 0, MPED, CAP_FLAG);
        return -1;
    }
    if (exec(0x0100u, 0, 0, 0, 0, CAP_FLAG) || (R16(CR3) & 0xFFu) != 2u) {
        (void)exec(0x9300u, 0x0001u, 0, 0, MPED, CAP_FLAG);
        return -2;
    }
    (void)exec(0x0400u, 0x0001u, 0x0000u, 0x040Fu, 0, CAP_FLAG);         /* stop the emulated drive */
    (void)sat(0xADu, 0, 0);                                               /* s_emulate(""): -6 expected */
    (void)wait_for(1, 0, CAP_GONE);
    (void)sat(0xACu, 0x2F000000u, 1);                                     /* s_chdir("/") */
    (void)exec(0x9300u, 0x0001u, 0, 0, MPED, CAP_FLAG);                   /* s_mode(s_cdrom) */
    sysres();
    return -3;
}
