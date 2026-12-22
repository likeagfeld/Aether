/* menu/host-tests/test_hang1.c -- 2026-12-22: a card that stopped answering while online. Two things the HANG screen and
 * the lobby then got wrong, over the REAL satiator.c (SAT_HOST_TEST), sd.c and onglue.c's om_idx_scan, and onnet.c's own
 * ONLINE.IDX reader and cache_read (onnet_idx.inc: cut out of onnet.c by the Makefile, as they stand):
 *   (a) Online's game cache was marked read when the card had not answered, so a card that answered again later in
 *       the session left the room covers and the Change game list empty;
 *   (b) the command trace showed no path for an upload that was never answered, so the HANG screen could not name
 *       the stuck file.
 * The Satiator below is a register-level model of the API as satiator.c drives it: this file's reading of the
 * protocol, not the firmware's. BSD-3-Clause. */
#include "th.h"
#include <stdbool.h>
#include "satiator.h"
#include "sd.h"
#include "stall.h"
#include "onglue.h"

/* ---- the model ------------------------------------------------------------------------------------------------ */
#define MAXF 4
typedef struct { const char *path; const uint8_t *data; uint32_t len; } mfile;
static mfile g_files[4];
static int g_nfiles;
static struct { int file; uint32_t pos; } g_fd[MAXF];
static uint16_t g_hirq, g_hirq_out, g_true;      /* the register as handed out, and the model's bits */
static uint16_t g_cr[4];
static uint32_t g_dt;
static uint8_t g_up[512]; static uint32_t g_up_n; static int g_up_pending;    /* the upload buffer */
static uint8_t g_rd[512]; static uint32_t g_rd_at;                           /* the download buffer */
static int g_dir;                                 /* 0 none, 1 write (9100), 2 read (9200) */
static uint16_t g_res[4];
static uint32_t g_ncmd;
static uint32_t g_dead_at;                        /* the command number from which nothing answers */
static int g_no_drdy;                             /* 1: commands answer, an upload's DRDY never comes */
static int g_read_err;                            /* 1: a read is answered with a disk error */
/* the V-blank's watchdog, as test_sattimeout.c runs it: at its HANG (OM_STALL_SHOW) the newest trace row is copied,
 * as the HANG screen would draw it then -- while the wait is still running */
#define VB_POLLS 11905u
static om_stall g_st;
static uint32_t g_polls, g_beat, g_show, g_vb, g_show_vb;
static char g_show_path[8];
static uint16_t g_show_cmd;
static void vbl(void)
{
    int ev = om_stall_step(&g_st, g_beat, s_diag.busy != 0);
    g_vb++;
    if (ev == OM_STALL_SHOW && !g_show++) {
        int i;
        for (i = 0; i < 8; i++) g_show_path[i] = s_cmdlog.path[s_cmdlog.at][i];
        g_show_cmd = s_cmdlog.cmd[s_cmdlog.at];
        g_show_vb = g_vb;
    }
}

static void xfer_end(void)
{
    if (g_dir == 1 && g_up_pending && g_up_n + 4 <= sizeof g_up) { memcpy(g_up + g_up_n, &g_dt, 4); g_up_n += 4; }
    g_up_pending = 0;
    g_dir = 0;
}

static void result(uint8_t status, uint32_t len)
{
    g_res[0] = (uint16_t)(status << 8); g_res[1] = 0; g_res[2] = (uint16_t)(len >> 16); g_res[3] = (uint16_t)len;
}

static int file_of(uint32_t len)
{
    char p[300];
    uint32_t n = len < 299u ? len : 299u;
    int i;
    memcpy(p, g_up, n); p[n] = 0;
    for (i = 0; i < g_nfiles; i++) if (!strcmp(p, g_files[i].path)) return i;
    return -1;
}

static void command(void)
{
    uint16_t c = g_cr[0];
    uint8_t op = (uint8_t)(c >> 8), fd = (uint8_t)c;
    uint32_t len = (uint32_t)g_cr[2] << 16 | g_cr[3];
    int i, k;
    xfer_end();
    g_ncmd++;
    if (g_ncmd >= g_dead_at) { g_cr[0] = 0x00FF; return; }   /* taken off the register, never answered */
    switch (op) {
    case 0x91: g_dir = 1; g_up_n = 0;
        g_true |= 0x0001u | 0x0080u; if (!g_no_drdy) g_true |= 2u; else g_true &= (uint16_t)~2u;
        g_cr[0] = 0; return;
    case 0x92: g_dir = 2; g_rd_at = 0;
        g_true |= 0x0001u | 0x0080u | 2u; g_cr[0] = 0; return;
    case 0x90: memcpy(g_cr, g_res, sizeof g_cr); g_true |= 1u; return;
    case 0xA0:
        result(4, 0);                                         /* FR_NO_FILE */
        if ((i = file_of(len)) >= 0) {
            for (k = 0; k < MAXF - 1 && g_fd[k].file >= 0; k++) ;
            g_fd[k].file = i; g_fd[k].pos = 0; result(0, (uint32_t)k);
        }
        break;
    case 0xA1: g_fd[fd & 3].file = -1; result(0, 0); break;
    case 0xA2: g_fd[fd & 3].pos = len; result(0, len); break;
    case 0xA3: {
        const mfile *f = &g_files[g_fd[fd & 3].file];
        uint32_t pos = g_fd[fd & 3].pos, n = pos < f->len ? f->len - pos : 0;
        if (n > len) n = len;
        if (n > sizeof g_rd) n = sizeof g_rd;
        memset(g_rd, 0, sizeof g_rd); memcpy(g_rd, f->data + pos, n); g_fd[fd & 3].pos = pos + n;
        if (g_read_err) result(1, 0);                         /* FR_DISK_ERR */
        else result(0, n);
        break; }
    case 0xA6:
        result(4, 0);
        if ((i = file_of(len)) >= 0) {
            const char *nm = strrchr(g_files[i].path, '/');
            uint32_t sz = g_files[i].len;
            nm = nm ? nm + 1 : g_files[i].path;
            memset(g_rd, 0, sizeof g_rd); memcpy(g_rd, &sz, 4); strcpy((char *)g_rd + 9, nm);
            result(0, 9u + (uint32_t)strlen(nm));
        }
        break;
    default: result(0, 0); break;
    }
    g_true |= 0x0001u | 0x0800u;                              /* CMOK, MPED */
    g_cr[0] = 0x00FE;                                         /* (not a command; get_status puts the result) */
}

volatile uint16_t *sat_test_hirq(void)
{
    if (!(++g_polls % VB_POLLS)) vbl();
    if (g_hirq != g_hirq_out) g_true &= g_hirq;               /* a write: 0 bits clear */
    if ((g_cr[0] >> 8) >= 0x90u) command();
    g_hirq = g_hirq_out = g_true;
    return &g_hirq;
}
volatile uint16_t *sat_test_cr(int n) { return &g_cr[n & 3]; }
volatile uint32_t *sat_test_datatrns(void)
{
    if (g_dir == 1) {
        if (g_up_pending && g_up_n + 4 <= sizeof g_up) { memcpy(g_up + g_up_n, &g_dt, 4); g_up_n += 4; }
        g_up_pending = 1;
    } else if (g_dir == 2) {
        memcpy(&g_dt, g_rd + (g_rd_at < sizeof g_rd - 4 ? g_rd_at : sizeof g_rd - 4), 4);
        g_rd_at += 4;
    }
    return &g_dt;
}

static void model_reset(void)
{
    int i;
    for (i = 0; i < MAXF; i++) g_fd[i].file = -1;
    g_hirq = g_hirq_out = g_true = 0; memset(g_cr, 0, sizeof g_cr); g_dir = 0; g_ncmd = 0;
    g_dead_at = 0xFFFFFFFFu; g_no_drdy = g_read_err = 0;
    memset((void *)&s_diag, 0, sizeof s_diag); memset((void *)&s_cmdlog, 0, sizeof s_cmdlog);
    memset(&g_st, 0, sizeof g_st); g_polls = g_show = g_vb = g_show_vb = 0; g_show_cmd = 0;
    memset(g_show_path, 0, sizeof g_show_path);
}
static void add_file(const char *path, const uint8_t *d, uint32_t n)
{
    g_files[g_nfiles].path = path; g_files[g_nfiles].data = d; g_files[g_nfiles++].len = n;
}

/* ---- onnet.c's reader and cache_read, as they stand ------------------------------------------------------------ */
static int g_inval;
static void om_art_invalidate(void) { g_inval++; }
static uint16_t lib_dir(const char *dir) { return !strcmp(dir, "NOT ON THE CARD") ? 0xFFFFu : (uint16_t)(dir[0] - 'A'); }
#include "onnet_idx.inc"

static const char k_idx[] =
    "A0070001 2 2 1 Alpha (Aether)\tALPHA\n"
    "A0070002 4 2 1 Bravo (Aether)\tBRAVO\tBravo\n"
    "A0070003 2 2 1 NOT ON THE CARD\tGONE\n"
    "A0070004 10 2 1 Charlie (Aether)\tCHARLIE\tCharlie\tCWX\n";

/* the trace rows that hold a path, and whether each is an upload's (9100) */
static int paths(int *not_upload)
{
    int i, n = 0;
    *not_upload = 0;
    for (i = 0; i < S_CMDLOG_N; i++)
        if (s_cmdlog.path[i][0]) { n++; *not_upload += s_cmdlog.cmd[i] != 0x9100; }
    return n;
}

int main(void)
{
    static uint8_t art[64];
    static uint32_t buf[16];
    int fd, r, k, bad;

    /* (b) the card answers nothing from a path upload on: the HANG comes up in that upload's CMOK wait, 1,200 V-blanks
     * in (CARD BUSY first: stall.h), and its trace row names the file. RED before: "" -- the tail was recorded only
     * after DRDY, which never came */
    g_nfiles = 0; add_file("/aether/ART.PAK", art, sizeof art); add_file("/aether/ONLINE.IDX", (const uint8_t *)k_idx, sizeof k_idx - 1u);
    model_reset();
    g_dead_at = 1;
    r = om_sd_open("/aether/ART.PAK");
    CHECK_INT(r, OM_SD_TIMEOUT); CHECK_INT(s_diag.tmo, 1); CHECK_INT(s_diag.tmo_cmd, 0x9100);
    CHECK_INT(g_show, 1); CHECK_INT(g_show_vb, OM_STALL_BUSY_VB); CHECK_INT(g_show_cmd, 0x9100);
    CHECK_STR(g_show_path, "ART.PAK");                         /* RED: "" */
    CHECK_STR((const char *)s_cmdlog.path[s_cmdlog.at], "ART.PAK");
    /* the same when the command is taken and only its data phase never opens (no DRDY): HANG at 240 V-blanks */
    model_reset();
    g_no_drdy = 1;
    r = om_sd_open("/aether/ART.PAK");
    CHECK_INT(r, OM_SD_TIMEOUT); CHECK_INT(g_show, 1); CHECK_INT(g_show_vb, OM_STALL_VB);
    CHECK_STR(g_show_path, "ART.PAK");                         /* RED: "" */
    /* an answered upload keeps its tail as before; no other row ever holds one, the ring gone round many times */
    model_reset();
    fd = om_sd_open("/aether/ART.PAK");
    CHECK_INT(fd, 0); CHECK_INT(s_cmdlog.cmd[1], 0x9100); CHECK_STR((const char *)s_cmdlog.path[1], "ART.PAK");
    CHECK_INT(paths(&bad), 1); CHECK_INT(bad, 0);
    for (k = 0; k < 40; k++) {
        CHECK_INT(s_read(fd, buf, 16), 16);
        s_seek(fd, 0, C_SEEK_SET);
        if (k % 7 == 3) { s_close(fd); fd = om_sd_open("/aether/ONLINE.IDX"); }
        r = paths(&bad);
        if (bad || r > 1) break;
    }
    CHECK_INT(k, 40); CHECK_INT(bad, 0); CHECK(r <= 1);
    CHECK_INT(s_diag.tmo, 0);
    s_close(fd);

    /* (a) Online's one read of the card's games (cache_read). The card answers: read, the games on the card kept */
    model_reset();
    s_cok = 0;
    cache_read();
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 3); CHECK_INT(s_cid[0], 0xA0070001u); CHECK_INT(s_cid[2], 0xA0070004u);
    CHECK_INT(s_clib[1], 1); CHECK_INT(s_diag.tmo, 0); CHECK_INT(s_cmdlog.open, 0);
    k = (int)g_ncmd;
    /* the card does not answer: not read. RED before: s_cok 1 with no games, so it was never read again */
    model_reset();
    g_dead_at = 1; s_cok = 0;
    cache_read();
    CHECK_INT(s_cok, 0);                                       /* RED: 1 */
    CHECK_INT(s_cn, 0); CHECK_INT(s_diag.tmo, 1);
    /* ... and when it answers again in the same session, the next read has them (onnet.c link_tick asks while
     * !s_cok), at the cost of the first read's commands and no more */
    g_dead_at = 0xFFFFFFFFu; g_ncmd = 0;
    cache_read();
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 3); CHECK_INT((int)g_ncmd, k);
    /* it stops answering part-way (the stat and the open answered): not read either */
    model_reset();
    g_dead_at = 8; s_cok = 0;
    cache_read();
    CHECK_INT(s_cok, 0); CHECK(s_diag.tmo >= 1);
    /* the price, with a card that never answers again: each further read (onnet.c asks on every quiet frame while
     * !s_cok) is one more unanswered stat -- one command, one timeout -- where it used to be one in all */
    model_reset();
    g_dead_at = 1; s_cok = 0;
    cache_read();
    CHECK_INT((int)g_ncmd, 1); CHECK_INT(s_diag.tmo, 1);
    cache_read();
    CHECK_INT(s_cok, 0); CHECK_INT((int)g_ncmd, 2); CHECK_INT(s_diag.tmo, 2);
    /* a read the card answers with an error is an answer: marked read as before (an unreadable file is not read
     * again on every quiet frame; only a card that did not answer is) */
    model_reset();
    g_read_err = 1; s_cok = 0;
    cache_read();
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 0); CHECK_INT(s_diag.tmo, 0);
    /* no ONLINE.IDX on the card is an answer: read, with no games -- never asked again (no stat a frame) */
    g_nfiles = 1;
    model_reset();
    s_cok = 0;
    cache_read();
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 0); CHECK_INT(s_diag.tmo, 0);
    CHECK(g_inval > 0);
    return th_done("test_hang1");
}
