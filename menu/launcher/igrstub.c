/* menu/launcher/igrstub.c -- the in-game reset stub. BSD-3-Clause. */
#include <stdint.h>
#include "igr.h"

#ifdef IGR_HOST_TEST
uint16_t igr_t_rd16(uint32_t a);
uint32_t igr_t_rd32(uint32_t a);
void igr_t_wr16(uint32_t a, uint16_t v);
void igr_t_wr32(uint32_t a, uint32_t v);
uint8_t igr_t_rd8(uint32_t a);
void igr_t_wr8(uint32_t a, uint8_t v);
void igr_t_jump(uint32_t vbr, uint32_t pc);
#define R16(a)      igr_t_rd16(a)
#define R32(a)      igr_t_rd32(a)
#define W16(a, v)   igr_t_wr16((a), (v))
#define W32(a, v)   igr_t_wr32((a), (v))
#define R8(a)       igr_t_rd8(a)
#define W8(a, v)    igr_t_wr8((a), (v))
#define IGR_TEXT
#define IGR_ONCE
uint32_t om_igr_ret[2];                /* the test's arming */
#define PATH        0x06002D38u        /* where the test's fake memory serves the path */
#else
#define R16(a)      (*(volatile uint16_t *)(a))
#define R32(a)      (*(volatile uint32_t *)(a))
#define W16(a, v)   (*(volatile uint16_t *)(a) = (v))
#define W32(a, v)   (*(volatile uint32_t *)(a) = (v))
#define R8(a)       (*(volatile uint8_t *)(a))
#define W8(a, v)    (*(volatile uint8_t *)(a) = (v))
#define IGR_TEXT    __attribute__((section(".igrstub"), optimize("Os"), noinline))
#define IGR_ONCE    __attribute__((section(".igrstub"), optimize("Os"), always_inline)) inline   /* one caller: inlined */
extern uint32_t om_igr_ret[2];         /* the asm below: body size, area code */
extern char om_igr_path[];
#define PATH        ((uint32_t)om_igr_path)
#endif

#define HIRQ        0x25890008u        /* CD block (satiator.c) */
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
#define TVMD        0x25F80000u        /* VDP2: DISP = bit 15 */
#define TVSTAT      0x25F80004u        /* bit 3 VBLANK (HWF-10), bit 2 HBLANK */
#define BGON        0x25F80020u
#define BKTAU       0x25F800ACu        /* back screen table address, upper (BKCLMD = bit 15: 0 = one color) */
#define CCCTL       0x25F800ECu
#define PRISA       0x25F800F0u        /* sprite priorities PRISA..PRISD: 0 = sprites not shown */
#define CLOFEN      0x25F80110u
#define BKCOLOR     0x25E7FFFEu        /* the last word of VDP2 VRAM: the back screen color */
#define SCSP_MVOL   0x25B00400u        /* SCSP common register: bits 3-0 master volume */
#define VDP1_PTMR   0x25D00004u
#define SCU_D0EN    0x25FE0010u        /* D1EN +0x20, D2EN +0x40 */
#define SCU_PPAF    0x25FE0080u        /* DSP program control: EX (bit 16) = 0 stops it */
#define SCU_IMS     0x25FE00A0u
#define SCU_IST     0x25FE00A4u
#define CCR         0xFFFFFE92u
#define LW_BODY     (0x20000000u | OM_IGR_RET_LOAD)   /* cache-through: the jump follows a purge */
#define LW_MARK     (0x20000000u | OM_IGR_RET_MARK)
#define SMPC_IREG0  0x20100001u        /* HWF-14 */
#define SMPC_COMREG 0x2010001Fu
#define SMPC_SR     0x20100061u
#define SMPC_SF     0x20100063u
#define SMPC_SSHOFF 0x03u
#define SMPC_SYSRES 0x0Du
#ifndef OM_IGR_TEST
#define OM_IGR_TEST 0                  /* the hardware ear tests (sbuild.py --igr-test): 1 spin, 2 SYSRES, 3 NEOFF */
#endif
#if OM_IGR_TEST == 3
#define SMPC_NEOFF  0x0Bu
#endif

#define CAP_IDLE    10u                /* frames: a command the game left pending */
#define CAP_QUIET   10u                /* each CD-block quiesce command */
#define CAP_CMOK    60u                /* a Satiator command accepted */
#define CAP_FLAG    300u               /* its completion flag (EFLS/EHST/DRDY/MPED) */
#define CAP_GONE    300u
#define CAP_SETTLE  30u                /* between LAUNCHER.BIN tries */
#define CAP_HOLD    120u               /* a failed step's colour before SYSRES */
#define TRIES       3u                 /* API mode (relaunch.h OM_RELAUNCH_TRIES), and LAUNCHER.BIN's load */
#define POLLS       60000u             /* poll backstop per frame of cap */
#define POLLS_SHIFT 16                 /* the same, about, as a shift */
#define SMPC_FRAMES 10u
#define SYSRES_LINES 6u                /* >= 6 scan lines (~380 us) after V-BLANK-IN: "300 us after" (HWF-53) */
#define LINE_POLLS  0x100000u          /* backstop only: 6 lines are about 380 us */
#define READ_B      2048u              /* satiator.h S_MAXBUF */
#define OP(x)       ((uint32_t)(int16_t)(x))   /* a command word sign-extended: a 2-byte literal (CR1-CR4 are 16-bit) */
/* TEMPORARY (igr.h OM_IGR_STAGE_COLOURS, R11 #20 2026-12-12): the back screen names the stage; imm8 colours (mov #) */
#if OM_IGR_STAGE_COLOURS
#define STAGE(c)    W16(BKCOLOR, (uint16_t)(c))
#else
#define STAGE(c)    ((void)0)
#endif

/* The stub's state lives at a fixed address in the ST-040 master-stack range (HWF-20), below the stub's own stack
 * (r15 = 0x06002000): the stub must fit the 1,352 B logo area. */
typedef struct { uint32_t fcap; uint16_t prev; } igr_ctx;
#ifdef IGR_HOST_TEST
igr_ctx igr_t_ctx;
#define CTX (&igr_t_ctx)
#else
#define CTX ((igr_ctx *)0x06001000u)
#endif

static IGR_ONCE int tick(void)        /* 1 on a V-BLANK-IN edge since the last call */
{
    igr_ctx *c = CTX;
    uint16_t v = (uint16_t)(R16(TVSTAT) & 8u);
    int e = v && !c->prev;
    c->prev = v;
    return e;
}

/* kind 0: until HIRQ & mask; kind 1: until the CD periodic status says OPEN or NODISC (om_cd_present() == 0).
 * The cap, lim frames, is the step's own (no shared budget). */
static IGR_TEXT int wait_for(int kind, uint32_t mask, uint32_t lim)
{
    uint32_t n = lim << POLLS_SHIFT;
    do {
        if (kind == 0) {
            if (R16(HIRQ) & mask) return 0;
        } else if ((R16(HIRQ) & CMOK) && ((R16(CR1) >> 8) & 0x2Eu) == 0x26u) {
            return 0;                  /* no command pending: CR1 holds the periodic report, PERI with OPEN or NODISC */
        }
        lim -= (uint32_t)tick();
    } while (lim && --n);
    return -1;
}

/* satiator.c exec_cmd: 0, or -1 when CMOK or the wanted flag (CMOK for none) did not come. c34 is CR3:CR4. The flag
 * cap is CTX->fcap: CAP_QUIET while quiescing the CD block, CAP_FLAG for the Satiator commands. */
static IGR_TEXT int exec(uint32_t c1, uint32_t c2, uint32_t c34, uint32_t wait)
{
    uint32_t fcap = CTX->fcap;
    W16(HIRQ, (uint16_t)~(CMOK | wait));
    W16(CR1, (uint16_t)c1);
    W16(CR2, (uint16_t)c2);
    W16(CR3, (uint16_t)(c34 >> 16));
    W16(CR4, (uint16_t)c34);
    if (wait_for(0, CMOK, fcap < CAP_CMOK ? fcap : CAP_CMOK)) return -1;
    return wait_for(0, wait, fcap);
}

/* satiator.c buffer_xfer: op 0x9100 sends len bytes from p (then two zero words), 0x9200 reads len bytes to p */
static IGR_TEXT int xfer(uint32_t op, uint32_t p, uint32_t len)
{
    uint32_t n;
    if (exec(op, 0, len, EHST) || R16(CR1) || wait_for(0, DRDY, CAP_FLAG)) return -1;
    for (n = (len + 3u) >> 2; n; n--, p += 4u) {
        if (op & 0x100u) W32(DATATRNS, R32(p));
        else W32(p, R32(DATATRNS));
    }
    if (op & 0x100u) {
        W32(DATATRNS, 0);              /* "mandatory but mysterious" (satiator.c) */
        W32(DATATRNS, 0);
    }
    return 0;
}

/* satiator.c simplecall + get_check_stat: the status byte (0 = done), or -1; CR2-CR4 hold the result */
static IGR_TEXT int call(uint32_t c1, uint32_t c2, uint32_t c4)
{
    if (exec(c1, c2, c4, MPED) || exec(OP(0x9000u), 0, 0, CMOK)) return -1;
    return R16(CR1) >> 8;
}

static IGR_TEXT void smpc_idle(void)
{
    uint32_t n;
    for (n = 0; (R8(SMPC_SF) & 1u) && n < SMPC_FRAMES * POLLS; n++)
        ;
}

/* Lines are counted on TVSTAT's HBLANK bit (VCNT only moves when the counters latch). */
static IGR_TEXT void smpc(uint8_t cmd)
{
    uint32_t n, k, last, v;
    smpc_idle();
    if (R8(SMPC_SR) & 0x20u) {
        W8(SMPC_IREG0, 0x40u);
        smpc_idle();
    }
    (void)wait_for(0, 0, 1);                        /* the next V-BLANK-IN */
    last = 0;                                       /* then 6 HBLANK-IN edges (11 changes from 0): 6 lines */
    for (n = LINE_POLLS, k = 2u * SYSRES_LINES - 1u; k && --n; last = v)
        if ((v = R16(TVSTAT) & 4u) != last) k--;
    W8(SMPC_SF, 1u);
    W8(SMPC_COMREG, cmd);
    smpc_idle();
}

/* SYSRES, again every frame until the console resets (a busy SMPC must not leave the stub spinning) */
static IGR_ONCE void sysres(void)
{
    STAGE(OM_IGR_COL_SYSRES);
#ifdef IGR_HOST_TEST
    int t;
    for (t = 0; t < 5; t++)
#else
    for (;;)
#endif
        smpc(SMPC_SYSRES);
}

/* Only the back screen, black (red with the stage colours): every NBG/RBG off, sprites at priority 0, no color calculation or offset, display on */
static IGR_ONCE void screen(void)
{
    W32(BKTAU, (BKCOLOR - 0x25E00000u) >> 1);  /* BKTAU:BKTAL as one long: word address 0x3FFFF, BKCLMD 0 */
    W16(BKCOLOR, OM_IGR_STAGE_COLOURS ? OM_IGR_COL_CD : 0);
    W16(BGON, 0);
    W32(PRISA, 0);                     /* PRISA, PRISB */
    W32(PRISA + 4u, 0);                /* PRISC, PRISD */
    W16(CCCTL, 0);
    W16(CLOFEN, 0);
    W16(TVMD, (uint16_t)(R16(TVMD) | 0x8000u));
}

#if !OM_IGR_TEST
/* The return without a reset; else the colour of the step that failed every try (0: not armed). */
static IGR_ONCE uint32_t to_launcher(void)
{
    uint32_t n = om_igr_ret[0], dst, got, fd, col, t = TRIES;
    if (!n)
        return 0;                      /* not armed with a body size */
    STAGE(OM_IGR_COL_LOAD);
    W16(VDP1_PTMR, 0);
    W32(SCU_D0EN, 0);
    W32(SCU_D0EN + 0x20u, 0);
    W32(SCU_D0EN + 0x40u, 0);
    W32(SCU_PPAF, 0);
    W32(SCU_IMS, 0xBFFFu);             /* every SCU source masked, none pending */
    W32(SCU_IST, 0);
    smpc(SMPC_SSHOFF);
    for (;;) {
        n = om_igr_ret[0];
        dst = LW_BODY;
        col = OM_IGR_COL_F_OPEN;
        if (xfer(OP(0x9100u), PATH, OM_IGR_RET_PATH_B) || call(OP(0xA000u), 1u, OM_IGR_RET_PATH_B))   /* s_open */
            goto next;
        fd = R16(CR4) & 0xFFu;
        col = OM_IGR_COL_F_SEEK;
        if (call(OP(0xA200u) | fd, 0, OM_IGR_RET_OFF) == 0) {                       /* s_seek past the header */
            col = OM_IGR_COL_F_READ;
            while (n) {                                                          /* s_read, 2 KB at a time */
                if (call(OP(0xA300u) | fd, 0, READ_B)) break;
                got = R16(CR4);
                if (got - 1u >= n || xfer(OP(0x9200u), dst, got)) break;
                dst += got;
                n -= got;
            }
        }
        (void)call(OP(0xA100u) | fd, 0, 0);                                         /* s_close */
        if (!n)
            break;
next:
        if (!--t)
            return col;
        (void)wait_for(0, 0, CAP_SETTLE);
    }
    n = LW_MARK;
#ifndef IGR_HOST_TEST
    __asm__("" : "+r"(n));             /* one base for both longs: one pool literal (room for the stage colours) */
#endif
    W32(n, OM_IGR_RET_MAGIC);
    W32(n + 4u, om_igr_ret[1]);
#ifdef IGR_HOST_TEST
    W8(CCR, 0x11u);
    igr_t_jump(0x06000000u, OM_IGR_RET_LOAD);
    return 1;
#else
    W8(CCR, 0x11u);                    /* CP | CE: no stale line for the body (HWF-13) */
    __asm__ volatile("ldc %0,vbr\n\tjmp @%1\n\tnop" : : "r"(0x06000000u), "r"(OM_IGR_RET_LOAD) : "memory");
    __builtin_unreachable();
#endif
}
#endif

IGR_TEXT void om_igr_run(void)
{
    igr_ctx *c = CTX;
    uint32_t col = OM_IGR_COL_F_API, t;
    c->fcap = CAP_QUIET;
    c->prev = (uint16_t)(R16(TVSTAT) & 8u);
    W16(SCSP_MVOL, (uint16_t)(R16(SCSP_MVOL) & ~0x000Fu));
    screen();
    (void)wait_for(0, CMOK, CAP_IDLE);                            /* a command the game left pending */
    (void)exec(0x7500u, 0, 0, EFLS);                   /* Abort File */
    (void)exec(0x0600u, 0, 0, CMOK);                     /* End Data Transfer */
    (void)exec(0x11FFu, OP(0xFFFFu), 0x00FFFFFFu, CMOK);     /* Seek to FAD 0xFFFFFF = pause (CDDA) */
    (void)exec(0x48FCu, 0, 0, ESEL);                   /* Reset Selector, all */
    c->fcap = CAP_FLAG;
    STAGE(OM_IGR_COL_SAT);
    for (t = TRIES; t; t--) {                                      /* s_mode(s_api), as relaunch.c */
        if (exec(OP(0xE000u), 0x0000u, 0x00C105E7u, EFLS))
            t = 1;                                                 /* a timeout: no retry */
        else if (exec(0x0100u, 0, 0, CMOK) == 0 && (R16(CR3) & 0xFFu) == 2u)   /* MPEG version 2: a Satiator */
            break;
    }
    if (t) {
        (void)exec(0x0400u, 0x0001u, 0x040Fu, CMOK);
        if (!xfer(OP(0x9100u), 0, 0))
            (void)call(OP(0xAD00u), 0, 0); /* s_emulate("") (-6 expected, igr=e) */
        (void)wait_for(1, 0, CAP_GONE);
#if OM_IGR_TEST
        W16(BKCOLOR, 0x03E0u);         /* green: the steps before the return are done */
#if OM_IGR_TEST == 2
        smpc(SMPC_SYSRES);
#elif OM_IGR_TEST == 3
        smpc(SMPC_NEOFF);
#endif
#ifndef IGR_HOST_TEST
        for (;;)
            ;
#endif
        return;
#else
        col = to_launcher();
#ifdef IGR_HOST_TEST
        if (col == 1)
            return;                    /* the host test's jump; on the Saturn it does not come back */
#endif
#endif
    }
    if (col) {
        W16(BKCOLOR, (uint16_t)col);
        (void)wait_for(0, 0, CAP_HOLD);
    }
    sysres();
}

#ifndef IGR_HOST_TEST
__asm__(
    "    .section .igrstub,\"ax\",@progbits\n"
    "    .global _om_igr_entry\n"
    "    .global _om_igr_bios_execdmp\n"
    "    .global _om_igr_ret\n"
    "    .global _om_igr_path\n"
    "    .align 2\n"
    "_om_igr_entry:\n"
    "    mov.l   4f,r0\n"                    /* the BIOS's SYS_EXECDMP, 0 = none (CWX, or not recorded) */
    "    tst     r0,r0\n"
    "    bt      6f\n"
    "    mov.l   5f,r1\n"
    "    mov.w   @r1,r1\n"                   /* HIRQ */
    "    mov     #32,r2\n"
    "    tst     r2,r1\n"                    /* DCHG? */
    "    bt      6f\n"
    "    jmp     @r0\n"                      /* the lid: the BIOS, as if the reset were not armed */
    "    nop\n"
    "6:  stc     sr,r0\n"
    "    or      #0xF0,r0\n"
    "    ldc     r0,sr\n"
    "    mov.l   1f,r15\n"
    "    mov.l   2f,r0\n"
    "    jmp     @r0\n"                      /* om_igr_run has no rts: it jumps to the launcher or resets */
    "    nop\n"
    "    .align 2\n"
    "1:  .long   0x06002000\n"
    "2:  .long   _om_igr_run\n"
    "5:  .long   0x25890008\n"
    "_om_igr_bios_execdmp:\n"
    "4:  .long   0\n"                        /* om_igr_w_arm writes it in the staged image, before the seal */
    "_om_igr_ret:\n"
    "    .long   0, 0\n"
    "_om_igr_path:\n"
    "    .ascii  \"/aether/LAUNCHER.BIN\"\n"   /* OM_IGR_RET_PATH_B bytes, no NUL: buffer_write sends the length */
    "    .text\n");
#endif
