/* menu/host-tests/test_igr.c -- the in-game reset stub (menu/launcher/igrstub.c, built with IGR_HOST_TEST against
 * the fake register bank below): it quiesces the CD block and stops the Satiator's emulation as libsatiator would
 * (progress.md "HARDWARE, igr=e round 2"), every wait bounded; then, armed with a body size, it stops the game's DMA,
 * DSP and slave, reads LAUNCHER.BIN's body into LWRAM, leaves the return marker and jumps to the launcher with the BIOS
 * VBR -- no SYSRES, no NEON/NEOFF, no A-bus register. API mode and the load are tried three times; a step that fails
 * every try holds its colour, then the console resets. Also the IP check (igrcheck.c) and the window placement.
 * BSD-3-Clause. */
#include "th.h"
#include "igr.h"

extern uint32_t om_igr_ret[2];                /* igrstub.c (IGR_HOST_TEST): what arming writes into the image */

/* --- fake hardware ------------------------------------------------------------------------------------------ */
#define MAXLOG 1024
#define FILE_MAX 0x6000u
#define PATHA 0x06002D38u                     /* igrstub.c PATH under IGR_HOST_TEST */
static struct {
    int satiator;             /* 0: nothing answers (no CMOK ever) */
    int no_flags;             /* 1: CMOK but never the completion flag */
    int gone_after;           /* periodic NODISC after this many CR1 reads in the wait (-1: never) */
    int sr_pending;           /* SMPC SR bit 5 set (a game INTBACK still has data) */
    uint16_t hirq, cr[4], cr1_resp, cr4_resp, scsp, tvmd;
    int periodic, cr1_reads, resp;
    uint32_t tv_reads;
    uint16_t cmd[MAXLOG][4], hclr[MAXLOG]; int ncmd;
    uint32_t dt[MAXLOG]; int ndt;
    uint8_t smpc_w[MAXLOG][2]; int nsmpc;     /* (register offset, value) */
    uint16_t colors[MAXLOG]; int ncolor;
    int col_cmd[MAXLOG], col_ev[MAXLOG], col_sysres[MAXLOG];   /* commands, event counter, SYSRESes at each paint */
    uint32_t col_tv[MAXLOG];
    uint8_t sf;
    uint32_t tv_at_sysres[16]; int nsysres;
    uint16_t last_hclr, bgon, bktau, bktal;
    int pris_cleared;
    uint32_t slow[256];       /* frames before an op's completion flag (CMOK at once): a busy Satiator */
    uint16_t flag_pending; uint32_t flag_at; uint8_t flag_op;
    /* the card's LAUNCHER.BIN: header + body, the open file's place, what a read left in the buffer */
    uint8_t file[FILE_MAX]; uint32_t file_len, pos, buf_at, buf_len, buf_rd;
    uint8_t open_err, seek_err, read_err_at;  /* FR_* for s_open, s_seek; the read (1-based, per open) that errs, 0 none */
    int err_tries;            /* the opens whose open/seek/read err as above (0: every one) */
    int ver_bad;              /* MPEG version answers of 1 before the Satiator's 2 (-1: always) */
    int nreads, nreads_open, nopen, nver, open_fd, closed;
    uint32_t open_tv[8];
    uint8_t lw[FILE_MAX + 16]; uint32_t lw_hi;   /* LWRAM from 0x00200000, written cache-through; highest byte + 1 */
    uint32_t mark[2]; int nmark;
    uint32_t scu[0x30]; int vdp1_ptmr, nscu;
    int ccr, jumps; uint32_t jvbr, jpc;
    int ev_dma, ev_sshoff, ev_open, ev_lw1, ev_mark, ev_ccr, ev;   /* the order things happened in (event counter) */
} F;

static void reset_fake(int satiator, int gone_after, int sr_pending)
{
    memset(&F, 0, sizeof F);
    F.satiator = satiator; F.gone_after = gone_after; F.sr_pending = sr_pending;
    F.scsp = 0x020F;
    F.hirq = satiator ? 0x0001u : 0;          /* the game left the CD block idle (CMOK set) */
    F.tvmd = 0x0001; F.bgon = 0x001F;
    F.open_fd = 5;
    om_igr_ret[0] = om_igr_ret[1] = 0;
}

/* a LAUNCHER.BIN of body bytes `body` (its header 4 KB of 0xEE), the stub armed for `armed` bytes, area 4 */
static void card_file(uint32_t body, uint32_t armed)
{
    uint32_t i;
    F.file_len = OM_IGR_RET_OFF + body;
    for (i = 0; i < F.file_len && i < FILE_MAX; i++)
        F.file[i] = i < OM_IGR_RET_OFF ? 0xEE : (uint8_t)(i * 7u + (i >> 8));
    om_igr_ret[0] = armed;
    om_igr_ret[1] = 4;
}

#define TV_HALF 40u                           /* TVSTAT reads per half frame: one frame = 80 reads */
#define FRAME (2u * TV_HALF)
static uint16_t tvstat(void)                  /* VBLANK (bit 3) by half frames; HBLANK (bit 2) toggles every read */
{
    F.tv_reads++;
    return (uint16_t)((((F.tv_reads / TV_HALF) & 1u) ? 8u : 0u) | ((F.tv_reads & 1u) ? 4u : 0u));
}

uint32_t igr_t_rd32(uint32_t a)
{
    static const char path[] = "/aether/LAUNCHER.BIN";
    if (a >= PATHA && a < PATHA + 20u && !((a - PATHA) & 3u)) {
        const uint8_t *q = (const uint8_t *)path + (a - PATHA);
        return (uint32_t)q[0] << 24 | (uint32_t)q[1] << 16 | (uint32_t)q[2] << 8 | q[3];
    }
    if (a == 0x25818000u) {                   /* DATATRNS: the next word of what the read left */
        uint32_t v = 0, k;
        if (F.buf_rd >= F.buf_len + 3u) { printf("FAIL DATATRNS read past the buffer\n"); exit(2); }
        for (k = 0; k < 4; k++, F.buf_rd++)
            v = v << 8 | (F.buf_rd < F.buf_len ? F.file[F.buf_at + F.buf_rd] : 0u);
        return v;
    }
    printf("FAIL unexpected rd32 %08x\n", a); exit(2);
}

uint16_t igr_t_rd16(uint32_t a)
{
    switch (a) {
    case 0x25890008u:
        if (F.flag_pending && F.tv_reads >= F.flag_at) {          /* a slow command completes */
            F.hirq |= F.flag_pending;
            F.flag_pending = 0;
        }
        return F.hirq;
    case 0x25890018u:
        if (F.periodic) {
            F.cr1_reads++;
            return (F.gone_after >= 0 && F.cr1_reads > F.gone_after)
                       ? 0x2700u : 0x2101u;                       /* PERI|NODISC : PERI|PAUSE */
        }
        return F.cr1_resp;
    case 0x2589001Cu: return F.cr[1];
    case 0x25890020u: return F.cr[2];
    case 0x25890024u: return F.resp ? F.cr4_resp : F.cr[3];
    case 0x25F80000u: return F.tvmd;
    case 0x25F80004u: return tvstat();
    case 0x25B00400u: return F.scsp;
    }
    printf("FAIL unexpected rd16 %08x\n", a); exit(2);
}

/* get status (90H) answers for the command before it: libsatiator's get_check_stat, CR1 high byte = -rc, CR4 = result */
static void status_for(uint16_t prev, uint16_t prev_c4)
{
    uint8_t op = (uint8_t)(prev >> 8);
    F.resp = 1;
    if (op == 0xAD) {
        F.cr1_resp = 0x0600u;                                   /* emulate("") -> -6 FR_INVALID_NAME */
        F.periodic = 1;                                         /* then the drive reports on its own */
        F.cr1_reads = 0;
    } else if (op == 0xA0) {
        int bad = !F.err_tries || F.nopen < F.err_tries;
        F.nopen++;
        F.nreads_open = 0;
        F.cr1_resp = (uint16_t)((bad ? F.open_err : 0) << 8);
        F.cr4_resp = (uint16_t)F.open_fd;
    } else if (op == 0xA2) {
        F.cr1_resp = (uint16_t)(((!F.err_tries || F.nopen <= F.err_tries) ? F.seek_err : 0) << 8);
        F.pos = prev_c4;
    } else if (op == 0xA3) {
        uint32_t left = F.file_len > F.pos ? F.file_len - F.pos : 0, n = prev_c4 < left ? prev_c4 : left;
        F.nreads++;
        F.nreads_open++;
        if (F.read_err_at && F.nreads_open == F.read_err_at && (!F.err_tries || F.nopen <= F.err_tries)) {
            F.cr1_resp = 0x0100u;                                  /* FR_DISK_ERR */
            return;
        }
        F.buf_at = F.pos; F.buf_len = n; F.buf_rd = 0;
        F.pos += n;
        F.cr4_resp = (uint16_t)n;
    } else if (op == 0xA1) {
        F.closed++;
    }
}

void igr_t_wr16(uint32_t a, uint16_t v)
{
    uint16_t op;
    switch (a) {
    case 0x25890008u: F.hirq &= v; F.last_hclr = v; return;   /* write 0 clears a bit */
    case 0x25890018u: F.cr[0] = v; return;
    case 0x2589001Cu: F.cr[1] = v; return;
    case 0x25890020u: F.cr[2] = v; return;
    case 0x25890024u:
        F.cr[3] = v;
        if (F.ncmd == MAXLOG) { printf("FAIL %d commands: the stub runs away\n", MAXLOG); exit(2); }
        memcpy(F.cmd[F.ncmd], F.cr, sizeof F.cr);
        F.hclr[F.ncmd] = F.last_hclr;
        F.ncmd++;
        F.periodic = 0;
        F.cr1_resp = 0;
        F.cr4_resp = 0;
        F.resp = 0;
        F.flag_pending = 0;                                     /* a new command replaces a slow one */
        if (!F.satiator) return;
        op = (uint16_t)(F.cr[0] >> 8);
        F.hirq |= 0x0001u;                                      /* CMOK */
        if (op == 0x01) {                                       /* MPEG version 2: a Satiator */
            F.cr[2] = (F.ver_bad < 0 || F.nver < F.ver_bad) ? 0x0001u : 0x0002u;
            F.nver++;
        }
        if (op == 0xA0 && !F.ev_open) F.ev_open = ++F.ev;
        if (op == 0xA0 && F.nopen < 8) F.open_tv[F.nopen] = F.tv_reads;
        if (op == 0x90 && F.ncmd >= 2) status_for(F.cmd[F.ncmd - 2][0], F.cmd[F.ncmd - 2][3]);
        if (F.no_flags) return;
        {
            uint16_t fl = 0;
            if (op == 0xE0 || op == 0x75) fl = 0x0200u;         /* EFLS */
            if (op == 0x48) fl = 0x0040u;                       /* ESEL */
            if (op == 0x91 || op == 0x92) fl = 0x0080u | 0x0002u;   /* EHST, DRDY */
            if (op == 0xAC || op == 0xAD || op == 0x93 || (op >= 0xA0 && op <= 0xA3)) fl = 0x0800u;   /* MPED */
            if (fl && F.slow[op]) {
                F.flag_pending = fl; F.flag_op = (uint8_t)op; F.flag_at = F.tv_reads + F.slow[op] * 80u;
            } else {
                F.hirq |= fl;
            }
        }
        return;
    case 0x25F80000u: F.tvmd = v; return;
    case 0x25F80020u: F.bgon = v; return;
    case 0x25F800ECu: case 0x25F800F0u: case 0x25F800F2u: case 0x25F800F4u: case 0x25F800F6u: case 0x25F80110u:
        if (v) { printf("FAIL nonzero write %04x to %08x\n", v, a); exit(2); }
        return;
    case 0x25E7FFFEu:
        if (F.ncolor < MAXLOG) {
            F.col_cmd[F.ncolor] = F.ncmd; F.col_ev[F.ncolor] = ++F.ev; F.col_sysres[F.ncolor] = F.nsysres;
            F.col_tv[F.ncolor] = F.tv_reads;
            F.colors[F.ncolor++] = v;
        }
        return;
    case 0x25B00400u: F.scsp = v; return;
    case 0x25D00004u: F.vdp1_ptmr = v ? -1 : 1; return;
    }
    printf("FAIL unexpected wr16 %08x\n", a); exit(2);
}

void igr_t_wr32(uint32_t a, uint32_t v)
{
    if (a == 0x25F800ACu) { F.bktau = (uint16_t)(v >> 16); F.bktal = (uint16_t)v; return; }
    if (a == 0x25F800F0u || a == 0x25F800F4u) {
        if (v) { printf("FAIL nonzero sprite priority %08x\n", v); exit(2); }
        F.pris_cleared++;
        return;
    }
    if (a == 0x25818000u) { if (F.ndt < MAXLOG) F.dt[F.ndt++] = v; return; }
    if (a >= 0x25FE0000u && a < 0x25FE00B0u && !(a & 3u)) {   /* SCU: DMA enables, DSP control, IMS, IST */
        F.scu[(a - 0x25FE0000u) / 4u] = v | 0x80000000u;         /* bit 31: written */
        F.nscu++;
        if (!F.ev_dma) F.ev_dma = ++F.ev;
        return;
    }
    if (a >= 0x20200000u && a + 4u <= 0x20200000u + sizeof F.lw) {
        uint32_t o = a - 0x20200000u;
        if (!F.ev_lw1) F.ev_lw1 = ++F.ev;
        F.lw[o] = (uint8_t)(v >> 24); F.lw[o + 1] = (uint8_t)(v >> 16); F.lw[o + 2] = (uint8_t)(v >> 8); F.lw[o + 3] = (uint8_t)v;
        if (o + 4u > F.lw_hi) F.lw_hi = o + 4u;
        return;
    }
    if (a == 0x2027F000u || a == 0x2027F004u) {
        F.mark[(a >> 2) & 1u] = v;
        F.nmark++;
        if (!F.ev_mark) F.ev_mark = ++F.ev;
        return;
    }
    printf("FAIL unexpected wr32 %08x (%08x)\n", a, v); exit(2);   /* never the A-bus set register 0x25FE00B0 */
}

uint8_t igr_t_rd8(uint32_t a)
{
    if (a == 0x20100063u) { uint8_t s = F.sf; if (F.sf) F.sf--; return s ? 1 : 0; }  /* busy for a few reads */
    if (a == 0x20100061u) return F.sr_pending ? 0x20u : 0;
    printf("FAIL unexpected rd8 %08x\n", a); exit(2);
}

void igr_t_wr8(uint32_t a, uint8_t v)
{
    if (a == 0xFFFFFE92u) { F.ccr = v; if (!F.ev_ccr) F.ev_ccr = ++F.ev; return; }
    if (a != 0x20100001u && a != 0x2010001Fu && a != 0x20100063u) { printf("FAIL unexpected wr8 %08x\n", a); exit(2); }
    if (a == 0x20100001u && v == 0x40u) F.sr_pending = 0;
    if (a == 0x2010001Fu && v == 0x0Du && F.nsysres < 16) F.tv_at_sysres[F.nsysres++] = F.tv_reads;
    if (a == 0x2010001Fu && v == 0x03u && !F.ev_sshoff) F.ev_sshoff = ++F.ev;
    if (a == 0x2010001Fu && (v == 0x0Au || v == 0x0Bu)) { printf("FAIL NEON/NEOFF %02x issued\n", v); exit(2); }
    if (F.nsmpc < MAXLOG) { F.smpc_w[F.nsmpc][0] = (uint8_t)(a & 0xFF); F.smpc_w[F.nsmpc][1] = v; F.nsmpc++; }
}

void igr_t_jump(uint32_t vbr, uint32_t pc) { F.jumps++; F.jvbr = vbr; F.jpc = pc; }

/* --- checks ------------------------------------------------------------------------------------------------- */
static const uint16_t QUIET[][5] = {      /* CR1..CR4, the HIRQ clear word ~(CMOK | wait) */
    { 0x7500, 0, 0, 0, 0xFDFE },                  /* Abort File, wait EFLS */
    { 0x0600, 0, 0, 0, 0xFFFE },                  /* End Data Transfer */
    { 0x11FF, 0xFFFF, 0x00FF, 0xFFFF, 0xFFFE },   /* Seek FAD 0xFFFFFF: pause */
    { 0x48FC, 0, 0, 0, 0xFFBE },                  /* Reset Selector all, wait ESEL */
};
#define NQUIET 4
static const uint16_t WANT[][5] = {
    { 0xE000, 0x0000, 0x00C1, 0x05E7, 0xFDFE },   /* s_mode(s_api): wait EFLS */
    { 0x0100, 0, 0, 0, 0xFFFE },                  /* is_satiator_present */
    { 0x0400, 0x0001, 0x0000, 0x040F, 0xFFFE },   /* stop the CD "drive" */
    { 0x9100, 0, 0, 0, 0xFF7E },                  /* s_emulate(""): buffer_write, len 0, wait EHST */
    { 0xAD00, 0, 0, 0, 0xF7FE },                  /* c_emulate, wait MPED */
    { 0x9000, 0, 0, 0, 0xFFFE },                  /* get status */
};
#define NWANT ((int)(sizeof WANT / sizeof WANT[0]))
static const uint16_t OPEN[][5] = {
    { 0x9100, 0, 0, 20, 0xFF7E },                 /* buffer_write("/aether/LAUNCHER.BIN") */
    { 0xA000, 0x0001, 0, 20, 0xF7FE },            /* c_open, FA_READ */
    { 0x9000, 0, 0, 0, 0xFFFE },
    { 0xA205, 0, 0, 0x1000, 0xF7FE },             /* c_seek(fd 5, SEEK_SET, 0x1000): past the 4 KB header */
    { 0x9000, 0, 0, 0, 0xFFFE },
};
#define NOPEN 5

static void check_cmds(const uint16_t (*w)[5], int from, int n)
{
    int i, k;
    for (i = 0; i < n && from + i < F.ncmd; i++) {
        for (k = 0; k < 4; k++) CHECK_INT(F.cmd[from + i][k], w[i][k]);
        CHECK_INT(F.hclr[from + i], w[i][4]);
    }
}

static void check_stop(void)
{   /* the quiesce, then the emulation stopped, as before */
    CHECK(F.ncmd >= NQUIET + NWANT);
    check_cmds(QUIET, 0, NQUIET);                 /* the CD block is quiesced before any Satiator command */
    check_cmds(WANT, NQUIET, NWANT);
    CHECK(F.ndt >= 2);
    CHECK_INT(F.dt[0], 0); CHECK_INT(F.dt[1], 0); /* "": two zero words */
}

static void check_screen(void)
{
    CHECK_INT(F.bgon, 0);
    CHECK_INT(F.pris_cleared, 2);                                 /* PRISA-PRISD = 0: no sprites */
    CHECK_INT(F.bktau, 3); CHECK_INT(F.bktal, 0xFFFF);           /* back color at VRAM 0x7FFFE, one color */
    CHECK_INT(F.tvmd & 0x8000u, 0x8000u);
    CHECK_INT(F.tvmd & 0x7FFFu, 0x0001u);
    CHECK(F.ncolor >= 1);
    CHECK_INT(F.colors[0], OM_IGR_STAGE_COLOURS ? OM_IGR_COL_CD : 0);   /* red (B), else black */
    CHECK_INT(F.col_cmd[0], 0);                                   /* before the first CD command */
    CHECK_INT(F.scsp & 0x000Fu, 0);                               /* master volume 0 */
    CHECK_INT(F.scsp & 0xFFF0u, 0x0200u);                         /* the rest of the register kept */
}

/* B (R11 #20 2026-12-12, TEMPORARY): the back screen per stage -- red from screen() (the CD quiesce), light blue just
 * before the first Satiator command (E000), magenta once armed for LAUNCHER.BIN's load (before the DMA stop), white
 * just before the first SYSRES. A step that failed every try holds its own colour HOLD frames first (always, stage
 * colours or not). The values as literals, so a changed igr.h colour fails here. */
enum { P_RETURN, P_NOT_ARMED, P_NO_SATIATOR, P_LOAD_FAIL };
#define C_API  0x03FFu                        /* yellow: Satiator API mode not confirmed */
#define C_OPEN 0x11FFu                        /* orange: LAUNCHER.BIN not opened */
#define C_SEEK 0x7500u                        /* blue: the seek past its header refused */
#define C_READ 0x03E0u                        /* green: a read failed, or the file's size is not the armed one */
#define HOLD 120u
static void check_colours(int path, uint16_t fail)
{
    static const uint16_t seq[4][3] = {
        { 0x001F, 0xFF80, 0x48FC },                         /* red, light blue, magenta */
        { 0x001F, 0xFF80, 0xFFFF },                         /* red, light blue, white */
        { 0x001F, 0xFF80 },
        { 0x001F, 0xFF80, 0x48FC },
    };
    uint16_t want[5];
    int n = path == P_RETURN || path == P_NOT_ARMED ? 3 : path == P_NO_SATIATOR ? 2 : 3, i;
    memcpy(want, seq[path], sizeof seq[path]);
    if (!OM_IGR_STAGE_COLOURS) { want[0] = 0; n = 1; }
    if (fail) want[n++] = fail;
    if (fail && OM_IGR_STAGE_COLOURS) want[n++] = 0xFFFF;
    CHECK_INT(F.ncolor, n);
    for (i = 0; i < n && i < F.ncolor; i++) CHECK_INT(F.colors[i], want[i]);
    if (F.ncolor < n) return;
    for (i = 0; i < n; i++) CHECK_INT(F.col_sysres[i], 0);  /* every paint before the first SYSRES */
    if (fail) {                                             /* held, after the last command, then SYSRES */
        i = OM_IGR_STAGE_COLOURS ? n - 2 : n - 1;
        CHECK_INT(F.col_cmd[i], F.ncmd);
        CHECK(F.nsysres && (F.tv_at_sysres[0] - F.col_tv[i]) / FRAME >= HOLD);
        CHECK(F.nsysres && (F.tv_at_sysres[0] - F.col_tv[i]) / FRAME <= HOLD + 3u);
    }
    if (!OM_IGR_STAGE_COLOURS) return;
    CHECK_INT(F.col_cmd[0], 0);                             /* red: before the quiesce's first command */
    CHECK_INT(F.col_cmd[1], NQUIET);                        /* light blue: after the quiesce, before E000 */
    CHECK_INT(F.cmd[NQUIET][0], 0xE000);
    if (path == P_RETURN || path == P_LOAD_FAIL)            /* magenta: before the DMA stop and the open */
        CHECK(F.col_ev[2] < F.ev_dma && F.ev_dma);
    if (path != P_RETURN) CHECK_INT(F.col_cmd[n - 1], F.ncmd);   /* white: after the last command */
}

/* the fallback: SYSRES only (SF = 1, COMREG = 0DH), retried every frame, each in the window after V-BLANK-IN */
static void check_sysres(int want_break, int after_sshoff)
{
    int i, n = F.nsmpc, base = (want_break ? 1 : 0) + (after_sshoff ? 2 : 0);
    CHECK_INT(F.nsysres, 5);                        /* the fake never resets: the host build stops after five */
    CHECK_INT(n, base + 10);
    if (want_break) { CHECK_INT(F.smpc_w[0][0], 0x01); CHECK_INT(F.smpc_w[0][1], 0x40); }  /* IREG0 = break */
    for (i = base; i + 1 < n; i += 2) {
        CHECK_INT(F.smpc_w[i][0], 0x63); CHECK_INT(F.smpc_w[i][1], 1);          /* SF = 1 */
        CHECK_INT(F.smpc_w[i + 1][0], 0x1F); CHECK_INT(F.smpc_w[i + 1][1], 0x0D); /* COMREG = SYSRES */
    }
    for (i = 0; i < F.nsysres; i++) {
        uint32_t ph = F.tv_at_sysres[i] % FRAME;
        CHECK(ph >= TV_HALF + 11u);          /* inside V-blank, 6 HBLANK edges (2 reads each) past its start */
        if (i) CHECK(F.tv_at_sysres[i] - F.tv_at_sysres[i - 1] >= FRAME / 2u);   /* one per V-blank */
    }
    CHECK_INT(F.jumps, 0);
    CHECK_INT(F.nmark, 0);
}

static uint32_t frames_to_sysres(void) { return F.nsysres ? F.tv_at_sysres[0] / FRAME : 99999u; }

static void put32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v; }

/* 0.2 (large IPs under JHL): om_igr_place stages the hook, the stub and guard images and Kai's block in IP bytes that
 * are zero (the eraser writes zeros back before the BIOS read) or past the IP's end, below the eraser's home; the
 * eraser itself stays, so it must lie past the IP's end or in a tail no AIP long points into. Shapes from the 81 large
 * IPs on G: (see the commit). */
#define HOOKB  0x110u
#define BOTH   (HOOKB + 0x588u + 476u)
#define CHONLY (HOOKB + 476u)
#define IGRONLY (HOOKB + 0x588u)
static void ip_fill(uint8_t *ip, uint32_t size, uint32_t content_end)
{
    uint32_t i;
    memset(ip, 0, 0x8000);
    memcpy(ip, "SEGA SEGASATURN ", 16);
    put32(ip + 0xE0, size);
    for (i = 0x100; i < content_end; i++)
        ip[i] = (uint8_t)(0x11 + (i & 0x3F));              /* never zero, never a 0x06xxxxxx long */
    put32(ip + 0x270, 0x06000284u);
}
static void check_place(uint8_t *ip)
{
    uint32_t b;
    /* a small IP: room past its end, the highest window that ends at the eraser */
    ip_fill(ip, 0x1800, 0x1800);
    CHECK_INT(om_igr_place(ip, BOTH, 0, 0), OM_IGR_ERASE - BOTH);
    /* Mr. Bones (MK-81016) shape: IP size 0x8000, content to 0xE4A, the rest zero padding */
    ip_fill(ip, 0x8000, 0xE4A);
    CHECK_INT(om_igr_place(ip, BOTH, 0, 0), OM_IGR_ERASE - BOTH);
    CHECK_INT(om_igr_ip_check(ip, BOTH), OM_IGR_OK);
    /* ... a long in the AIP pointing into its zero tail: the tail may be the AIP's data, the eraser may not stay there */
    put32(ip + 0xF40, 0x06009000u);
    CHECK_INT(om_igr_place(ip, BOTH, 0, 0), 0);
    CHECK_INT(om_igr_ip_check(ip, BOTH), OM_IGR_E_IPSIZE);
    put32(ip + 0xF40, 0x26009000u);                        /* its cache-through alias too */
    CHECK_INT(om_igr_place(ip, BOTH, 0, 0), 0);
    put32(ip + 0xF40, 0x06003000u);   /* Daytona USA: the AIP's jump to its 1st Read File, far below the eraser: fine */
    CHECK_INT(om_igr_place(ip, BOTH, 0, 0), OM_IGR_ERASE - BOTH);
    put32(ip + 0xF40, OM_IGR_ERASE - OM_IGR_NEAR);                    /* within OM_IGR_NEAR of it: refused */
    CHECK_INT(om_igr_place(ip, BOTH, 0, 0), 0);
    /* Grandia (T-4507G) shape: IP size 0x7F00, dense but for a zero run 0x4DC0..0x7010 (the AIP's own data, which
     * the eraser zeroes again): the highest window inside the run; the eraser past the IP's end */
    ip_fill(ip, 0x7F00, 0x7F00);
    memset(ip + 0x4DC0, 0, 0x7010 - 0x4DC0);
    b = om_igr_place(ip, BOTH, 0, 0);
    CHECK_INT(b, OM_IGR_IP + 0x7010 - BOTH);
    CHECK_INT(om_igr_ip_check(ip, BOTH), OM_IGR_OK);
    /* ... the cheat place inside that window: the window moves below it */
    CHECK(om_igr_place(ip, BOTH, b, b + 4) + BOTH <= b);
    /* Gungriffon (MK-81046) shape: IP size 0x7C00, dense, a 580 B run: Kai's block fits past the end, the stub does not */
    ip_fill(ip, 0x7C00, 0x7C00);
    memset(ip + 0x673C, 0, 580);
    CHECK_INT(om_igr_place(ip, CHONLY, 0, 0), OM_IGR_ERASE - CHONLY);
    CHECK_INT(om_igr_place(ip, IGRONLY, 0, 0), 0);
    CHECK_INT(om_igr_place(ip, BOTH, 0, 0), 0);
    /* the dense 0x8000 sports IPs (World Series Baseball MK-81109): nowhere */
    ip_fill(ip, 0x8000, 0x8000);
    CHECK_INT(om_igr_place(ip, CHONLY, 0, 0), 0);
    CHECK_INT(om_igr_ip_check(ip, CHONLY), OM_IGR_E_IPSIZE);
    /* Rise 2 (T-8114H): IP size field 0 */
    ip_fill(ip, 0, 0xF0A);
    CHECK_INT(om_igr_place(ip, CHONLY, 0, 0), 0);
    /* never below the area code group (ST-040-R4 Table 4.1: AIP from 0xF00 at the latest) */
    ip_fill(ip, 0x7F00, 0x7F00);
    memset(ip + 0xE20, 0, 0x7000);
    memset(ip + 0x7E20, 0x22, 0x80);
    CHECK_INT(om_igr_place(ip, BOTH, 0, 0), OM_IGR_IP + 0x7E20 - BOTH);
    memset(ip + 0x7E20, 0, 0x80);
    memset(ip + 0x1000, 0x22, 0x7F00 - 0x1000);
    CHECK_INT(om_igr_place(ip, 0x100, 0, 0), OM_IGR_IP + OM_IGR_AIP);
    CHECK_INT(om_igr_place(ip, 0x104, 0, 0), 0);
}


/* the return: body read to LWRAM, marker, purge, the BIOS VBR, the launcher's entry; nothing reset */
static void check_return(uint32_t body)
{
    int i, k = NQUIET + NWANT, nr = (int)((body + 2047u) / 2048u);
    uint32_t o;
    check_stop();
    check_cmds(OPEN, k, NOPEN);
    for (i = 0; i < 5; i++) CHECK_INT(F.dt[2 + i], ((const uint32_t[]){ 0x2F616574u, 0x6865722Fu, 0x4C41554Eu,
                                                                          0x43484552u, 0x2E42494Eu })[i]);
    CHECK_INT(F.dt[7], 0); CHECK_INT(F.dt[8], 0);
    k += NOPEN;
    for (i = 0; i < nr; i++, k += 3) {            /* c_read 2 KB, get status, buffer_read of what came */
        uint32_t got = body - 2048u * (uint32_t)i < 2048u ? body - 2048u * (uint32_t)i : 2048u;
        CHECK_INT(F.cmd[k][0], 0xA305); CHECK_INT(F.cmd[k][3], 2048);
        CHECK_INT(F.cmd[k + 1][0], 0x9000);
        CHECK_INT(F.cmd[k + 2][0], 0x9200); CHECK_INT(F.cmd[k + 2][3], got);
    }
    CHECK_INT(F.cmd[k][0], 0xA105);               /* c_close */
    CHECK_INT(F.cmd[k + 1][0], 0x9000);
    CHECK_INT(F.ncmd, k + 2);
    for (o = 0; o < body; o++)                    /* the body, byte for byte, from file offset 0x1000 */
        if (F.lw[o] != F.file[OM_IGR_RET_OFF + o]) { CHECK_INT(o, -1); break; }
    CHECK(F.lw_hi <= ((body + 3u) & ~3u));
    CHECK_INT(F.mark[0], OM_IGR_RET_MAGIC);
    CHECK_INT(F.mark[1], 4);
    CHECK_INT(F.ccr, 0x11);
    CHECK_INT(F.jumps, 1);
    CHECK_INT(F.jvbr, 0x06000000u);
    CHECK_INT(F.jpc, OM_IGR_RET_LOAD);
    CHECK_INT(F.nsysres, 0);
    /* VDP1 drawing, the SCU's three DMA levels and its DSP stopped, every SCU interrupt masked and none pending */
    CHECK_INT(F.vdp1_ptmr, 1);
    CHECK_INT(F.scu[0x10 / 4], 0x80000000u); CHECK_INT(F.scu[0x30 / 4], 0x80000000u);
    CHECK_INT(F.scu[0x50 / 4], 0x80000000u); CHECK_INT(F.scu[0x80 / 4], 0x80000000u);
    CHECK_INT(F.scu[0xA0 / 4], 0x8000BFFFu); CHECK_INT(F.scu[0xA4 / 4], 0x80000000u);
    CHECK_INT(F.nscu, 6);
    /* SSHOFF the only SMPC command (no NEON/NEOFF: the fake fails on them) */
    CHECK_INT(F.nsmpc, 2);
    CHECK_INT(F.smpc_w[0][0], 0x63); CHECK_INT(F.smpc_w[1][0], 0x1F); CHECK_INT(F.smpc_w[1][1], 0x03);
    /* order: the DMA and the slave stopped before the file is opened, the body before the marker, the purge last */
    CHECK(F.ev_dma && F.ev_dma < F.ev_sshoff && F.ev_sshoff < F.ev_open && F.ev_open < F.ev_lw1);
    CHECK(F.ev_lw1 < F.ev_mark && F.ev_mark < F.ev_ccr);
}

static void check_failed_return(void)
{   /* the file part failed: closed if it was opened, nothing marked, SYSRES as before (after the SSHOFF) */
    CHECK_INT(F.nmark, 0);
    CHECK_INT(F.jumps, 0);
    check_sysres(0, 1);
}

static int count_cmd(uint16_t cr1)
{
    int i, k = 0;
    for (i = 0; i < F.ncmd; i++) k += F.cmd[i][0] == cr1;
    return k;
}

/* the return after a retry: the body whole, marked, the launcher entered, nothing reset; each try a settle apart */
#define SETTLE 30u
static void check_retried(uint32_t body, int opens)
{
    uint32_t o;
    int i;
    CHECK_INT(F.nopen, opens);
    for (o = 0; o < body; o++)
        if (F.lw[o] != F.file[OM_IGR_RET_OFF + o]) { CHECK_INT(o, -1); break; }
    CHECK_INT(F.mark[0], OM_IGR_RET_MAGIC);
    CHECK_INT(F.jumps, 1);
    CHECK_INT(F.jpc, OM_IGR_RET_LOAD);
    CHECK_INT(F.nsysres, 0);
    CHECK_INT(count_cmd(0xE000), 1);
    CHECK_INT(F.nsmpc, 2);                          /* one SSHOFF, however many tries */
    for (i = 1; i < opens && i < 8; i++)          /* V-BLANK edges, not whole frames */
        CHECK(F.open_tv[i] - F.open_tv[i - 1] >= (SETTLE - 1u) * FRAME);
    check_colours(P_RETURN, 0);
}

int main(void)
{
    static uint8_t ip[0x8000];

    /* the hardware case, armed: the disc leaves after 5 status reads, a 5,000 B body in three reads */
    reset_fake(1, 5, 0);
    card_file(5000, 5000);
    om_igr_run();
    check_return(5000);
    check_screen();
    check_colours(P_RETURN, 0);
    reset_fake(1, 5, 0);                            /* a body that is not whole longs: the last word's spare bytes */
    card_file(4097, 4097);
    om_igr_run();
    check_return(4097);
    reset_fake(1, 5, 0);                            /* exactly two reads */
    card_file(4096, 4096);
    om_igr_run();
    check_return(4096);

    /* not armed with a body size (a stub image staged by an older path): the reset as before, nothing stopped */
    reset_fake(1, 5, 0);
    om_igr_run();
    check_stop();
    CHECK_INT(F.ncmd, NQUIET + NWANT);
    check_screen();
    CHECK_INT(F.nscu, 0); CHECK_INT(F.vdp1_ptmr, 0);
    check_sysres(0, 0);
    check_colours(P_NOT_ARMED, 0);                  /* nothing to load: no failure colour */
    CHECK(frames_to_sysres() <= 5u);                /* nothing waits to a cap: SYSRES within a few frames */

    /* the card has no LAUNCHER.BIN: s_open answers FR_NO_FILE three times, a settle apart; no close; orange, SYSRES */
    reset_fake(1, 5, 0);
    card_file(5000, 5000);
    F.open_err = 4;
    om_igr_run();
    CHECK_INT(F.ncmd, NQUIET + NWANT + 3 * 3);
    CHECK_INT(F.nopen, 3);
    CHECK_INT(F.closed, 0);
    CHECK(F.open_tv[2] - F.open_tv[1] >= (SETTLE - 1u) * FRAME);
    check_failed_return();
    check_colours(P_LOAD_FAIL, C_OPEN);
    /* ... refused once (2026-12-14/17 hardware: resets after the magenta load stage): the next try loads */
    reset_fake(1, 5, 0);
    card_file(5000, 5000);
    F.open_err = 4; F.err_tries = 1;
    om_igr_run();
    check_retried(5000, 2);
    CHECK_INT(F.closed, 1);
    reset_fake(1, 5, 0);                            /* refused twice: the third and last try loads */
    card_file(5000, 5000);
    F.open_err = 4; F.err_tries = 2;
    om_igr_run();
    check_retried(5000, 3);
    reset_fake(1, 5, 0);                            /* refused three times: no fourth */
    card_file(5000, 5000);
    F.open_err = 4; F.err_tries = 3;
    om_igr_run();
    CHECK_INT(F.nopen, 3);
    check_failed_return();
    check_colours(P_LOAD_FAIL, C_OPEN);

    /* a LAUNCHER.BIN shorter than the one that armed the stub (the card changed): the read comes up short */
    reset_fake(1, 5, 0);
    card_file(3000, 5000);
    om_igr_run();
    CHECK_INT(F.closed, 3);
    check_failed_return();
    check_colours(P_LOAD_FAIL, C_READ);
    /* ... longer: the last read brings more than is left */
    reset_fake(1, 5, 0);
    card_file(6000, 5000);
    om_igr_run();
    CHECK_INT(F.closed, 3);
    CHECK(F.lw_hi <= 4096u);                        /* nothing past the armed size was written */
    check_failed_return();
    check_colours(P_LOAD_FAIL, C_READ);
    /* the seek refused: closed, nothing read */
    reset_fake(1, 5, 0);
    card_file(5000, 5000);
    F.seek_err = 1;
    om_igr_run();
    CHECK_INT(F.nreads, 0);
    CHECK_INT(F.lw_hi, 0);
    CHECK_INT(F.closed, 3);
    check_failed_return();
    check_colours(P_LOAD_FAIL, C_SEEK);
    reset_fake(1, 5, 0);                            /* ... refused once: closed, then the next try loads */
    card_file(5000, 5000);
    F.seek_err = 1; F.err_tries = 1;
    om_igr_run();
    check_retried(5000, 2);
    CHECK_INT(F.closed, 2);
    /* a read error on the second read of every try */
    reset_fake(1, 5, 0);
    card_file(5000, 5000);
    F.read_err_at = 2;
    om_igr_run();
    CHECK_INT(F.closed, 3);
    CHECK_INT(F.nopen, 3);
    check_failed_return();
    check_colours(P_LOAD_FAIL, C_READ);
    reset_fake(1, 5, 0);                            /* ... of the first try only: the body read again, whole */
    card_file(5000, 5000);
    F.read_err_at = 2; F.err_tries = 1;
    om_igr_run();
    check_retried(5000, 2);
    CHECK_INT(F.closed, 2);

    /* Hulk (2026-11-25, intermittent): a busy Satiator -- the stop's MPED after 200 frames, the disc gone 20 frames
     * later. Each Satiator step waits for its own answer; the return only after the disc has gone. */
    reset_fake(1, 20 * 80, 0);
    card_file(5000, 5000);
    F.slow[0xAD] = 200;
    om_igr_run();
    check_return(5000);
    reset_fake(1, 20 * 80, 0);                      /* the same, not armed: SYSRES after the disc has gone */
    F.slow[0xAD] = 200;
    om_igr_run();
    check_stop();
    check_sysres(0, 0);
    CHECK(frames_to_sysres() >= 220u && frames_to_sysres() <= 226u);

    reset_fake(1, -1, 1);                           /* the disc never reports gone; a game INTBACK was pending */
    F.sf = 3;
    om_igr_run();
    check_stop();
    check_screen();
    check_sysres(1, 0);
    CHECK(frames_to_sysres() >= 300u && frames_to_sysres() <= 306u);   /* the disc-gone cap, 5 s, then on */
    reset_fake(1, -1, 1);                           /* ... armed: the INTBACK broken before the SSHOFF, then the return */
    card_file(5000, 5000);
    om_igr_run();
    CHECK_INT(F.smpc_w[0][0], 0x01); CHECK_INT(F.smpc_w[0][1], 0x40);
    CHECK_INT(F.smpc_w[2][0], 0x1F); CHECK_INT(F.smpc_w[2][1], 0x03);
    CHECK_INT(F.jumps, 1);

    reset_fake(1, 5, 0);                            /* CMOK but no completion flags: API mode never confirmed */
    F.no_flags = 1;
    card_file(5000, 5000);
    om_igr_run();
    CHECK_INT(F.ncmd, NQUIET + 1);
    /* quiesce 20 + E000's EFLS 300 + the yellow hold: bounded */
    CHECK(frames_to_sysres() >= 440u && frames_to_sysres() <= 446u);
    check_sysres(0, 0);
    check_colours(P_NO_SATIATOR, C_API);

    reset_fake(1, 5, 0);                            /* the game left a command pending that never completes */
    F.hirq = 0;
    F.no_flags = 1;
    om_igr_run();
    CHECK(frames_to_sysres() <= 460u);
    CHECK_INT(F.nsysres, 5);

    /* 2026-12-14 review: E000 accepted (CMOK) but its EFLS never came was taken for a Satiator; now it is a failure,
     * as libsatiator's s_mode, and nothing is sent to the card */
    reset_fake(1, 5, 0);
    card_file(5000, 5000);
    F.slow[0xE0] = 100000u;
    om_igr_run();
    CHECK_INT(F.ncmd, NQUIET + 1);
    CHECK_INT(F.nopen, 0);
    check_sysres(0, 0);
    check_colours(P_NO_SATIATOR, C_API);

    /* the MPEG version not 2 (s_mode's is_satiator_present): API mode again, up to three tries, as relaunch.c */
    reset_fake(1, 5, 0);
    card_file(5000, 5000);
    F.ver_bad = 2;
    om_igr_run();
    CHECK_INT(count_cmd(0xE000), 3);
    CHECK_INT(count_cmd(0x0100), 3);
    CHECK_INT(count_cmd(0x0400), 1);                /* the drive stopped once, after the version check passed */
    CHECK_INT(F.jumps, 1);
    CHECK_INT(F.nsysres, 0);
    reset_fake(1, 5, 0);                            /* ... never 2: no stop, no emulation command, no open */
    card_file(5000, 5000);
    F.ver_bad = -1;
    om_igr_run();
    CHECK_INT(count_cmd(0xE000), 3);
    CHECK_INT(F.ncmd, NQUIET + 6);
    CHECK_INT(F.nopen, 0);
    check_sysres(0, 0);
    check_colours(P_NO_SATIATOR, C_API);

    reset_fake(0, -1, 0);                           /* no Satiator, no CD answer at all: still SYSRES */
    card_file(5000, 5000);
    om_igr_run();
    CHECK_INT(F.ncmd, NQUIET + 1);
    CHECK_INT(F.cmd[NQUIET][0], 0xE000);
    check_screen();
    check_sysres(0, 0);
    check_colours(P_NO_SATIATOR, C_API);
    CHECK(frames_to_sysres() <= 115u + HOLD + 3u);  /* idle 10 + 4 x 10 + E000 60, the hold */

    /* the BIOS's own SYS_EXECDMP, recorded for a lid exit only when it points into the BIOS ROM */
    CHECK_INT(om_igr_bios_execdmp_of(0x0000186Cu), 0x0000186Cu);   /* BIOS 1.01 */
    CHECK_INT(om_igr_bios_execdmp_of(0x0007FFFEu), 0x0007FFFEu);
    CHECK_INT(om_igr_bios_execdmp_of(0), 0);
    CHECK_INT(om_igr_bios_execdmp_of(0x000003FEu), 0);              /* the vector table */
    CHECK_INT(om_igr_bios_execdmp_of(0x00080000u), 0);
    CHECK_INT(om_igr_bios_execdmp_of(OM_IGR_GUARD), 0);             /* ours, never re-entered */
    CHECK_INT(om_igr_bios_execdmp_of(OM_IGR_STUB), 0);

    /* IP check */
    memset(ip, 0, sizeof ip);
    memcpy(ip, "SEGA SEGASATURN ", 16);
    ip[0xE0] = 0x00; ip[0xE1] = 0x00; ip[0xE2] = 0x10; ip[0xE3] = 0x00;           /* IP size 0x1000 */
    ip[0x270] = 0x06; ip[0x271] = 0x00; ip[0x272] = 0x02; ip[0x273] = 0x84;       /* security code literal */
    CHECK_INT(om_igr_ip_check(ip, 0x400), OM_IGR_OK);
    CHECK_INT(om_igr_ip_check(ip, (OM_IGR_ERASE - OM_IGR_IP - OM_IGR_AIP) + 4), OM_IGR_E_IPSIZE);   /* no room */
    ip[0xE2] = 0x0D; ip[0xE3] = 0x00;                                             /* 0xD00 < 0xD48: stub outside */
    CHECK_INT(om_igr_ip_check(ip, 0x400), OM_IGR_E_IPSIZE);
    ip[0xE2] = 0x77; ip[0xE3] = 0x00;                                             /* 0x7700: ends at the staging */
    CHECK_INT(om_igr_ip_check(ip, 0x400), OM_IGR_OK);
    ip[0xE2] = 0x78;              /* 0.2: 0x7800, 0x8000 with a zero tail (the 25 padded IPs, e.g. Mr. Bones): armed */
    CHECK_INT(om_igr_ip_check(ip, 0x400), OM_IGR_OK);
    ip[0xE2] = 0x80;
    CHECK_INT(om_igr_ip_check(ip, 0x400), OM_IGR_OK);
    /* B4 (Girls in Motion Puzzle Vol. 1, IP size 0x8000): CWX stages the image in LWRAM (stage_bytes 0), so only the
     * stub's bounds apply and the in-game reset is armed */
    CHECK_INT(om_igr_ip_check(ip, 0), OM_IGR_OK);
    ip[0xE2] = 0x80; ip[0xE3] = 0x04;                                             /* past 8000H: never */
    CHECK_INT(om_igr_ip_check(ip, 0), OM_IGR_E_IPSIZE);
    ip[0xE2] = 0x0D; ip[0xE3] = 0x00;
    CHECK_INT(om_igr_ip_check(ip, 0), OM_IGR_E_IPSIZE);
    ip[0xE3] = 0x00;
    ip[0xE2] = 0x10;
    ip[0x273] = 0x88;
    CHECK_INT(om_igr_ip_check(ip, 0x400), OM_IGR_E_SECWORD);
    ip[0x273] = 0x84;
    ip[0] = 'X';
    CHECK_INT(om_igr_ip_check(ip, 0x400), OM_IGR_E_HEADER);
    CHECK_INT(om_igr_ip_check(0, 0x400), OM_IGR_E_HEADER);
    check_place(ip);
    CHECK_STR(om_igr_strerror(OM_IGR_OK), "ON");
    CHECK_STR(om_igr_strerror(OM_IGR_E_SECWORD), "OFF (security code)");
    CHECK_STR(om_igr_strerror(OM_IGR_E_CHEATS), "OFF (cheats on)");
    return th_done("test_igr");
}
