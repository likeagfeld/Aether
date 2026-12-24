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
#include "satfs.h"

/* ---- the model ------------------------------------------------------------------------------------------------ */
#define MAXF 4
typedef struct { const char *path; const uint8_t *data; uint32_t len; } mfile;
static mfile g_files[8];
static int g_nfiles;
static struct { int file; uint32_t pos; } g_fd[MAXF];
static uint16_t g_hirq, g_hirq_out, g_true;      /* the register as handed out, and the model's bits */
static uint16_t g_cr[4];
static uint32_t g_dt;
static uint8_t g_up[512]; static uint32_t g_up_n; static int g_up_pending;    /* the upload buffer */
static uint8_t g_rd[2048]; static uint32_t g_rd_at;                           /* the download buffer */
static int g_dir;                                 /* 0 none, 1 write (9100), 2 read (9200) */
static uint16_t g_res[4];
static uint32_t g_ncmd;
static uint32_t g_dead_at;                        /* the command number from which nothing answers */
static uint32_t g_dead_to = 0xFFFFFFFFu;          /* ... up to this one (not itself): answered again from it */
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
    if (g_ncmd >= g_dead_at && g_ncmd < g_dead_to) { g_cr[0] = 0x00FF; return; }   /* taken off the register, never answered */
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
    g_dead_at = g_dead_to = 0xFFFFFFFFu; g_no_drdy = g_read_err = 0;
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
/* the library's images: ALPHA a cue with split raw tracks (the Card Manager's form), BRAVO and CHARLIE an .iso */
static const char *lib_path(uint16_t e)
{
    static const char *const p[3] = { "ALPHA/Alpha (Aether).cue", "BRAVO/Bravo.iso", "CHARLIE/Charlie.iso" };
    return p[e < 3 ? e : 0];
}
static uint16_t lib_dir(const char *dir) { return !strcmp(dir, "NOT ON THE CARD") ? 0xFFFFu : (uint16_t)(dir[0] - 'A'); }
uint32_t g_frames, g_fps = 60;                 /* onnet.c's frame clock */
static om_glue s_g;                            /* onnet.c's link: the rooms titles() lists */
/* what link_shutdown lets go of beside it */
static struct { uint8_t debug; } om_online_keep;
static uint8_t om_pad_remote, om_art_want_lib, om_art_want_near[2], om_art_hold, om_audio_hold;
static int g_bye, g_hung;
void sbc_bye(uint8_t reason) { (void)reason; g_bye++; }
/* the shared client's call that sends a disc's stamp (online/sbc.c, not linked here): only its address is looked at */
int sbc_room_do_disc(uint8_t op, uint8_t a, uint32_t b, const uint8_t disc[SB_DISC_REPORT])
{
    (void)op; (void)a; (void)b; (void)disc;
    return -1;
}
void om_nh_hangup(void) { g_hung++; }
#include "onnet_idx.inc"

/* n quiet frames online (clock: the frame clock runs). Given up at 12 timeouts: a rule that fails is shown without
 * waiting out thousands of them */
static void ticks(int n, uint32_t clock)
{
    while (n-- > 0 && s_diag.tmo < 12u) { g_frames += clock; cache_tick(); }
}

/* n frames of the lobby as onnet.c runs it: each listed room's title asked for the draw (lobby_of: title_of(, 1)),
 * and on the quiet frame the titles read if one was missing (link_tick) */
static void frames_titles(int n, int rooms)
{
    int i;
    while (n-- > 0 && s_diag.tmo < 12u) {
        g_frames++;
        if (s_rt_miss) titles();
        for (i = 0; i < rooms; i++) (void)title_of(s_g.rooms.room[i].game, 1);
    }
}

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

static void fresh(void)
{
    model_reset();
    memset(&s_g, 0, sizeof s_g);
    s_cok = s_cn = 0; s_iwait = s_inext = 0; s_itries = 0; g_frames = 0;
}
static void card_back(void)
{   /* the card answers again, and has answered another command of the menu's; OM_IDX_GAP_S later */
    g_dead_at = 0xFFFFFFFFu;
    s_close(om_sd_open("/aether/ART.PAK"));
    g_frames += OM_IDX_GAP_S * g_fps;
}
static uint32_t my_id(int i) { uint32_t id; (void)my_at(i, &id); return id; }

/* MY_GAMES' count and list, over a card that does not answer: "not read", never "no games", with no read of its own
 * to find out, and the count right once cache_read has the list */
static void my_games_unread(void)
{
    uint32_t t, c;
    int k, r;
    fresh();
    games_load();
    CHECK_INT(s_g.my_unread, 0); CHECK_INT(s_g.my_n, 4);
    ticks(3, 1);
    CHECK_INT(s_cok, 1); CHECK_INT(s_g.my_due, 0); CHECK_INT(s_g.my_n, 4);   /* read at n_init: nothing to send again */
    for (k = 1; k < 40; k++) {                       /* silent from its k-th command on: the size, */
        fresh();                                               /* the open, a read past the first games, the close */
        g_dead_at = (uint32_t)k;
        games_load();
        if (!s_diag.tmo) break;
        CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_g.my_n, 0);
        if (!idx_silent()) cache_tick();                       /* (only the close unanswered: cache_read's own try) */
        t = s_diag.tmo; c = g_ncmd;
        ticks(100, 1);
        CHECK_INT(s_g.my_due, 0); CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_diag.tmo, t); CHECK_INT(g_ncmd, c);
        card_back();
        ticks(100, 1);
        CHECK_INT(s_g.my_unread, 0); CHECK_INT(s_g.my_due, OM_GLUE_LIST_TRIES); CHECK_INT(s_g.my_n, 4);
        CHECK_INT(s_ngames, 4); CHECK_INT(s_diag.tmo, t);
        CHECK(my_id(0) == 0xA0070001u); CHECK(my_id(3) == 0xA0070004u);
        idx_close();
    }
    CHECK(k > 8 && k < 40);
    fresh();                                                   /* the settings file's read went unanswered before it */
    g_dead_at = 1;
    t = s_diag.tmo;
    CHECK_INT(om_sd_open("/aether/ONLINE.INI"), OM_SD_TIMEOUT);
    idx_asked(t);
    games_load();
    CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_diag.tmo, 1);
    fresh();                                                   /* an unreadable file: not read, and not asked for again */
    g_read_err = 1;
    games_load();
    CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_diag.tmo, 0);
    ticks(3, 1);
    c = g_ncmd;
    ticks(100, 1);
    CHECK_INT(s_g.my_due, 0); CHECK_INT(s_g.my_unread, 1); CHECK_INT(g_ncmd, c);
    fresh();                                                   /* cache_read stopped part-way: nothing to send yet */
    g_dead_at = 1;
    games_load();
    card_back();
    g_dead_at = g_ncmd + 10u; g_dead_to = g_dead_at + 1u;
    cache_read();
    CHECK_INT(s_cok, 0); CHECK_INT(s_g.my_due, 0); CHECK_INT(s_g.my_unread, 1);
    /* the list read but its close unanswered: not read (s_cok), so not sent */
    for (k = 11, r = 0; k < 40 && !r; k++) {
        fresh();
        g_dead_at = 1;
        games_load();
        card_back();
        g_dead_at = g_ncmd + (uint32_t)k; g_dead_to = g_dead_at + 1u;
        cache_read();
        r = s_nread == 4u && !s_cok;
        CHECK_INT(s_g.my_due != 0, s_cok);
    }
    CHECK_INT(r, 1);
    /* read at n_init, silent at a redial: one timeout (and the file's close), then none however many redials follow */
    fresh();
    games_load();
    ticks(3, 1);
    g_dead_at = g_ncmd + 1u;
    CHECK_INT(my_id(0), 0); idx_close();
    CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_cok, 0); CHECK_INT(s_diag.tmo, 1);
    for (k = 0; k < 5; k++) { CHECK_INT(my_id(0), 0); idx_close(); ticks(100, 1); }
    CHECK_INT(s_diag.tmo, 1);
    card_back();
    ticks(100, 1);
    CHECK_INT(s_g.my_unread, 0); CHECK_INT(s_g.my_due, OM_GLUE_LIST_TRIES); CHECK_INT(s_g.my_n, 4);
    fresh();                                                   /* silent since another command: nothing asked at the */
    games_load();                                              /* redial, and still "not read" */
    ticks(3, 1);
    g_dead_at = g_ncmd + 1u;
    t = s_diag.tmo;
    CHECK_INT(om_sd_open("/aether/ART.PAK"), OM_SD_TIMEOUT);
    idx_asked(t);
    c = g_ncmd;
    CHECK_INT(my_id(0), 0);
    CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_cok, 0); CHECK_INT(g_ncmd, c);
    fresh();                                                   /* past the last game: an answered read marks nothing */
    games_load();
    CHECK_INT(my_id(4), 0); idx_close();
    CHECK_INT(s_g.my_unread, 0);
}

/* a game's read answered with an error while MY_GAMES goes out: "not read" is said, so the list goes once it is read */
static void my_games_read_error(void)
{
    uint32_t c;
    int i, k, reads;
    for (k = 0; k < 4; k++) {                                  /* the card fails at each game in turn, once */
        fresh();
        games_load();
        ticks(3, 1);
        for (i = 0; i < k; i++) CHECK(my_id(i) != 0);
        s_mgc.next = 0; s_mgc.k = 0;                           /* (its line may be in the piece read before) */
        g_read_err = 1;
        CHECK_INT(my_id(k), 0); idx_close();
        g_read_err = 0;
        CHECK_INT(s_g.my_unread, 1);
        ticks(1, 1);
        CHECK_INT(s_g.my_unread, 0); CHECK_INT(s_g.my_due, OM_GLUE_LIST_TRIES); CHECK_INT(s_g.my_n, 4);
        CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 3); CHECK_INT(s_diag.tmo, 0);
    }
    fresh();                                                   /* an error every time: one more read, then none */
    games_load();
    ticks(3, 1);
    g_read_err = 1;
    CHECK_INT(my_id(0), 0); idx_close();
    ticks(1, 1);
    c = g_ncmd;
    ticks(1000, g_fps);
    CHECK_INT(g_ncmd, c); CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_g.my_due, 0); CHECK_INT(s_diag.tmo, 0);
    fresh();                                                   /* an error each time it is sent, none when it is read */
    games_load();                                              /* again: that ends too, the games read before kept */
    ticks(3, 1);
    for (k = reads = 0; k < 10; k++) {
        g_read_err = 1;
        CHECK_INT(my_id(0), 0); idx_close();
        g_read_err = 0;
        c = g_ncmd;
        ticks(1000, g_fps);
        reads += g_ncmd != c;
    }
    CHECK_INT(reads, (int)OM_IDX_TRIES - 1); CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 3);
    c = g_ncmd;
    CHECK_INT(change_read(), 1); CHECK_INT(g_ncmd, c);         /* Change game: the list, and no card dialog */
}

/* what the card said about its games stands over a disconnect: there is no new read at the next connect to say it */
static void my_games_disconnect(void)
{
    static const uint8_t st[] = { OM_GS_MODEM, OM_GS_ONLINE };   /* before HELLO; from a call */
    uint32_t t;
    unsigned k;
    for (k = 0; k < sizeof st; k++) {
        fresh();
        g_bye = g_hung = 0;
        g_dead_at = 1;                                         /* silent at power-on */
        games_load();
        t = s_diag.tmo;
        s_g.st = st[k]; s_g.my_due = 1;
        link_shutdown();
        CHECK_INT(g_bye, st[k] == OM_GS_ONLINE); CHECK_INT(g_hung, 1); CHECK_INT(s_g.st, OM_GS_OFF);
        CHECK_INT(s_g.my_unread, 1); CHECK_INT(s_g.my_n, 0); CHECK_INT(s_g.my_due, 0); CHECK(s_g.my_at == my_at);
        card_back();                                           /* the card read later */
        ticks(100, 1);
        CHECK_INT(s_g.my_unread, 0); CHECK_INT(s_g.my_n, 4); CHECK_INT(s_g.my_due, OM_GLUE_LIST_TRIES);
        link_shutdown();
        CHECK_INT(s_g.my_unread, 0); CHECK_INT(s_g.my_n, 4); CHECK_INT(s_diag.tmo, t);
        fresh();                                               /* a list read at power-on stays read */
        games_load();
        ticks(3, 1);
        s_g.st = st[k];
        link_shutdown();
        CHECK_INT(s_g.my_unread, 0); CHECK_INT(s_g.my_n, 4); CHECK(my_id(3) == 0xA0070004u);
        idx_close();
    }
}

/* ---- a disc's stamp for the helper (2026-12-23): onnet.c's disc_stamp over the real satfs.c, sd.c and satiator.c.
 * What one read costs in Satiator commands, and a card that stops answering at each of them: that command is the
 * last one sent, the answer is "the card did not answer", and nothing is asked again until the card has answered
 * something else (idx_rd's rule) */
static const uint8_t k_stamp[64] = {       /* test_onstamp.c's: packed by Python's struct and zlib */
    0x41, 0x4F, 0x49, 0x44, 0x00, 0x01, 0x00, 0x3C, 0xA0, 0x07, 0x00, 0x02, 0x1A, 0x2B, 0x3C, 0x4D,
    0x5E, 0x6F, 0x70, 0x81, 0x0B, 0xAD, 0xF0, 0x0D, 0x84, 0x1A, 0x2D, 0x68, 0x9A, 0xD8, 0x6B, 0xD1,
    0x61, 0x14, 0x47, 0x45, 0x3C, 0x22, 0xC6, 0xFC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x71, 0x49, 0x0C, 0x2C };
static int open_files(void)
{
    int i, n = 0;
    for (i = 0; i < MAXF; i++) n += g_fd[i].file >= 0;
    return n;
}
static void online(void) { fresh(); games_load(); ticks(3, 1); }   /* the games read at call-in (cache_read) */

static void disc_stamps(void)
{
    static const char cue[] = "FILE \"Alpha (Aether) (Track 01).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n"
                              "    INDEX 01 00:00:00\r\n";
    static uint8_t art[64], raw[17 * 2352], iso[17 * 2048], iso2[17 * 2048];
    uint8_t out[64];
    uint32_t c, cmds, k;
    int i, inval;
    for (i = 0; i < 17; i++) { memset(raw + i * 2352 + 1, 0xFF, 10); raw[i * 2352 + 15] = 1; }
    memcpy(raw + 16 * 2352 + 16 + 1024, k_stamp, 64);
    memcpy(iso2 + 16 * 2048 + 1024, k_stamp, 64);                /* (iso: zeros there, a disc made before the stamp) */
    g_nfiles = 0;
    add_file("/aether/ART.PAK", art, sizeof art); add_file("/aether/ONLINE.IDX", (const uint8_t *)k_idx, sizeof k_idx - 1u);
    add_file("/ALPHA/Alpha (Aether).cue", (const uint8_t *)cue, sizeof cue - 1u);
    add_file("/ALPHA/Alpha (Aether) (Track 01).bin", raw, sizeof raw);
    add_file("/BRAVO/Bravo.iso", iso, sizeof iso);
    add_file("/CHARLIE/Charlie.iso", iso2, sizeof iso2);

    online();
    CHECK_INT(s_cok, 1);
    c = g_ncmd; inval = g_inval; memset(out, 0xEE, sizeof out);
    CHECK_INT(disc_stamp(0xA0070001u, 1, out), OM_DS_READ);
    CHECK(!memcmp(out, k_stamp, 64));
    cmds = g_ncmd - c;
    printf("test_hang1: one stamp read of a cue's Track 01 is %u Satiator commands (this file's model of satiator.c)\n", (unsigned)cmds);
    CHECK_INT(cmds, 18);                             /* open 3, read 3, close 2; open 3, seek 2, read 3, close 2 */
    CHECK_INT(open_files(), 0); CHECK_INT(s_diag.tmo, 0);
    CHECK(g_inval > inval);                          /* the cover job's file let go first (two files at most) */
    c = g_ncmd;
    CHECK_INT(disc_stamp(0xA0070002u, 0, out), OM_DS_NOSTAMP);   /* zeros there: no valid stamp (2,048-byte sectors) */
    printf("test_hang1: ... of an .iso with 2,048-byte sectors, %u\n", (unsigned)(g_ncmd - c));
    CHECK_INT(g_ncmd - c, 15);                       /* open 3, seek 2, read 3, seek 2, read 3, close 2 */
    CHECK_INT(disc_stamp(0xA0070004u, 0, out), OM_DS_READ);
    CHECK(!memcmp(out, k_stamp, 64));
    c = g_ncmd;
    CHECK_INT(disc_stamp(0xA0070003u, 1, out), OM_DS_ABSENT);    /* listed, its folder not on the card */
    CHECK_INT(disc_stamp(0xB0000001u, 1, out), OM_DS_ABSENT);    /* not a game of this card's */
    CHECK_INT(g_ncmd, c);                                        /* known without a command */
    fresh();                                                     /* the games not read: "not here" cannot be said */
    c = g_ncmd;
    CHECK_INT(disc_stamp(0xA0070001u, 1, out), OM_DS_SILENT);
    CHECK_INT(disc_stamp(0xB0000001u, 1, out), OM_DS_SILENT);
    CHECK_INT(disc_stamp(0xA0070001u, 0, out), OM_DS_LATER);     /* by itself (back in the room after a game, the
                                                                  * games read on this very frame): not yet, and */
    CHECK_INT(g_ncmd, c);                                        /* nothing said of a card nobody has asked */
    g_dead_at = 1;                                               /* ... unless the card is why they are not read */
    games_load(); ticks(3, 1);
    CHECK_INT(s_cok, 0);
    c = g_ncmd;
    CHECK_INT(disc_stamp(0xA0070001u, 0, out), OM_DS_SILENT);
    CHECK_INT(g_ncmd, c);

    for (k = 1; k <= cmds; k++) {                    /* the card silent from the read's k-th command on */
        uint8_t st;
        online();
        c = g_ncmd; g_dead_at = c + k;
        memset(out, 0xEE, sizeof out);
        st = disc_stamp(0xA0070001u, 1, out);
        CHECK_INT(g_ncmd - c, k);                    /* the unanswered command is the last one sent */
        CHECK_INT(s_diag.tmo, 1);
        if (k < cmds - 1u) CHECK_INT(st, OM_DS_SILENT);          /* (only the last close unanswered: it was read) */
        else CHECK_INT(st, OM_DS_READ);
        c = g_ncmd;
        CHECK_INT(disc_stamp(0xA0070001u, 1, out), OM_DS_SILENT);   /* pressed again, the card still silent: not asked */
        CHECK_INT(disc_stamp(0xA0070001u, 0, out), OM_DS_SILENT);
        CHECK_INT(g_ncmd, c); CHECK_INT(s_diag.tmo, 1);
        g_dead_at = 0xFFFFFFFFu;                     /* it answers again, and has answered the music's read */
        s_close(om_sd_open("/aether/ART.PAK"));
        c = g_ncmd;
        CHECK_INT(disc_stamp(0xA0070001u, 0, out), OM_DS_SILENT);   /* a read nobody pressed for waits longer (idx_hold) */
        CHECK_INT(g_ncmd, c);
        memset(out, 0xEE, sizeof out);
        CHECK_INT(disc_stamp(0xA0070001u, 1, out), OM_DS_READ);     /* the player's press: one fresh try */
        CHECK(!memcmp(out, k_stamp, 64));
        CHECK(g_ncmd - c == cmds || g_ncmd - c == cmds + 2u);    /* (and the close of a file the silence left open) */
        CHECK_INT(open_files(), k == 3u || k == 11u);            /* (an open the card ran and whose result never
                                                                  * came: this model keeps its handle, and no
                                                                  * caller of s_open can know it -- not this read's) */
        CHECK_INT(s_diag.tmo, 1);
        g_frames += OM_IDX_GAP_S * g_fps;
        CHECK_INT(disc_stamp(0xA0070001u, 0, out), OM_DS_READ);     /* and by itself again, the wait over */
    }

    online();                                        /* more discs than the table holds: the file itself says */
    s_cn = OM_GLUE_PICK;
    for (i = 0; i < (int)OM_GLUE_PICK; i++) { s_cid[i] = 0xC0000000u + (uint32_t)i; s_clib[i] = 0; }
    memset(out, 0xEE, sizeof out);
    CHECK_INT(disc_stamp(0xA0070004u, 1, out), OM_DS_READ);
    CHECK(!memcmp(out, k_stamp, 64));
    CHECK_INT(disc_stamp(0xB0000001u, 1, out), OM_DS_ABSENT);
    CHECK_INT(open_files(), 0);
    idx_close();
    link_shutdown();                                 /* the reader is the link's again after a shutdown, and the */
    CHECK(s_g.disc == disc_stamp);                   /* call that sends its stamps is the shared client's own */
    CHECK(s_g.disc_do == sbc_room_do_disc);          /* (RED before: none, so no helper was ever told a disc) */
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
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_read();
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 3); CHECK_INT(s_cid[0], 0xA0070001u); CHECK_INT(s_cid[2], 0xA0070004u);
    CHECK_INT(s_clib[1], 1); CHECK_INT(s_diag.tmo, 0); CHECK_INT(s_cmdlog.open, 0);
    k = (int)g_ncmd;
    /* the card does not answer: not read. RED before: s_cok 1 with no games, so it was never read again */
    model_reset();
    g_dead_at = 1; s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_read();
    CHECK_INT(s_cok, 0);                                       /* RED: 1 */
    CHECK_INT(s_cn, 0); CHECK_INT(s_diag.tmo, 1);
    /* ... and when it answers again in the same session, the next read has them (onnet.c link_tick asks while
     * !s_cok), at the cost of the first read's commands and no more */
    g_dead_at = 0xFFFFFFFFu;
    cache_read();                                              /* (not before it has answered something: below) */
    CHECK_INT(s_cok, 0);
    fd = om_sd_open("/aether/ART.PAK");
    s_close(fd);
    g_ncmd = 0;
    cache_read();
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 3); CHECK_INT((int)g_ncmd, k);
    /* it stops answering part-way (the stat and the open answered): not read either */
    model_reset();
    g_dead_at = 8; s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_read();
    CHECK_INT(s_cok, 0); CHECK(s_diag.tmo >= 1);
    /* A card that never answers again (Rudger, #15 2026-12-22): one timeout in all, as before the list was read
     * again at all. onnet.c asks on every quiet frame online (cache_tick) and for each cover (lib_of): RED before,
     * every one of those was one more unanswered command, each a full timeout (about 28 s on hardware, satiator.h) --
     * the menu frozen again and again */
    model_reset();
    g_dead_at = 1; s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    ticks(100, 0);                    /* 100 quiet frames */
    CHECK_INT(s_cok, 0); CHECK_INT((int)g_ncmd, 1); CHECK_INT(s_diag.tmo, 1);   /* RED: one a frame */
    g_frames += 20u * 60u * g_fps;                             /* 20 minutes on: time alone brings no second try */
    ticks(100, 0);
    CHECK_INT((int)g_ncmd, 1); CHECK_INT(s_diag.tmo, 1);
    g_frames = 0;
    for (k = 0; k < 10; k++) CHECK_INT(lib_of(0xA0070002u, 0), 0xFFFFu);       /* the covers: not known, not asked */
    CHECK_INT((int)g_ncmd, 1); CHECK_INT(s_diag.tmo, 1);       /* RED: one a cover more */
    /* another command of the menu's that it does not answer either changes nothing */
    CHECK_INT(om_sd_open("/aether/ART.PAK"), OM_SD_TIMEOUT);
    CHECK_INT((int)g_ncmd, 2); CHECK_INT(s_diag.tmo, 2);
    ticks(100, 0);
    CHECK_INT(lib_of(0xA0070002u, 0), 0xFFFFu);
    CHECK_INT((int)g_ncmd, 2); CHECK_INT(s_diag.tmo, 2);       /* RED: one a frame more */
    /* the card answers again, and nothing has asked it anything yet: still not read (no command of this path's own) */
    g_dead_at = 0xFFFFFFFFu;
    ticks(100, 0);
    CHECK_INT(s_cok, 0); CHECK_INT((int)g_ncmd, 2);
    /* any other command it answers (the music's refill, a cover, a title): the next quiet frame reads the list, once */
    fd = om_sd_open("/aether/ART.PAK");
    CHECK_INT(fd, 0);
    s_close(fd);
    r = (int)g_ncmd;
    ticks(100, 0);
    CHECK_INT(s_cok, 0); CHECK_INT((int)g_ncmd, r);            /* ... but not within OM_IDX_GAP_S of the failed read */
    g_frames += OM_IDX_GAP_S * g_fps;
    ticks(100, 0);
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 3); CHECK_INT(s_diag.tmo, 2);
    CHECK_INT(lib_of(0xA0070002u, 0), 1);                      /* from the list, no command */
    k = (int)g_ncmd - r;
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_read();
    CHECK_INT((int)g_ncmd, k);                                 /* (one read's commands, no more) */
    /* it stops part-way through the list: the commands it did answer before that do not count as "answers again" */
    model_reset();
    g_dead_at = 8; s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    ticks(100, 0);
    CHECK_INT(s_cok, 0); CHECK_INT((int)g_ncmd, 9); CHECK_INT(s_diag.tmo, 2);   /* the one read: its read and its close
                                                                * unanswered, as on AO. RED: one a frame */
    g_frames += 20u * 60u * g_fps;                             /* the commands it answered before it stopped are no
                                                                * "answers again": no second read, the gap long over */
    ticks(100, 0);
    CHECK_INT((int)g_ncmd, 9); CHECK_INT(s_diag.tmo, 2);
    /* A card that answers reads and stalls on every path upload (the live stall of 2026-12-03, satiator.h): each
     * answered read of the music's would let the list be tried again, and each try is a timeout. So no more than
     * OM_IDX_TRIES reads fail in all. RED before the cap: one timeout a round, 10 */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    fd = om_sd_open("/aether/ART.PAK");
    CHECK_INT(fd, 0);
    g_no_drdy = 1;
    for (r = 0; r < 10; r++) {
        CHECK_INT(s_read(fd, buf, 16), 16);                    /* (the music's refill: answered) */
        s_seek(fd, 0, C_SEEK_SET);
        ticks(100, 1);
        CHECK_INT(lib_of(0xA0070002u, 0), 0xFFFFu);
    }
    CHECK_INT(s_cok, 0);
    CHECK_INT(s_diag.tmo, 1);                                  /* RED: 10 with no cap; 3 with the cap alone, back to
                                                                * back. The tries are also OM_IDX_GAP_S apart, then
                                                                * twice that: the menu is the player's in between */
    for (r = 0; r < 12; r++) {                                 /* the next 6 minutes, 30 s a round */
        static const uint8_t want[12] = { 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2, 3 };   /* at 2 min, then 4 min after that */
        g_frames += 30u * g_fps - 100u;
        CHECK_INT(s_read(fd, buf, 16), 16);
        s_seek(fd, 0, C_SEEK_SET);
        ticks(100, 1);
        CHECK_INT(s_diag.tmo, want[r]);
    }
    for (r = 0; r < 40; r++) {                                 /* 20 minutes more: no fourth */
        g_frames += 30u * g_fps - 100u;
        CHECK_INT(s_read(fd, buf, 16), 16);
        s_seek(fd, 0, C_SEEK_SET);
        ticks(100, 1);
    }
    CHECK_INT(s_cok, 0); CHECK_INT(s_diag.tmo, OM_IDX_TRIES);
    g_no_drdy = 0;                                             /* (and then it works again: given up for this session) */
    CHECK_INT(s_read(fd, buf, 16), 16);
    r = (int)g_ncmd;
    ticks(100, 0);
    CHECK_INT((int)g_ncmd, r); CHECK_INT(lib_of(0xA0070002u, 0), 0xFFFFu); CHECK_INT((int)g_ncmd, r);
    s_close(fd);
    s_itries = 0; s_iwait = 0;
    /* before the list has been read at all (a room's cover asked for first): looked up on the card, as ever */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0; s_cn = 0;
    CHECK_INT(lib_of(0xA0070002u, 0), 1);
    CHECK(g_ncmd > 0);
    /* The room titles (titles(): ONLINE.IDX read again whenever a listed room's game is not among those looked up).
     * The list was read; then the card goes silent and rooms with other games are listed, one after another. RED
     * before: one timeout for each such room, and the titles blanked by the failed read stayed blank when the card
     * answered again (Rudger, #15 2026-12-22: found by reading; AO the same) */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_tick();
    CHECK_INT(s_cok, 1);
    memset(&s_g, 0, sizeof s_g);
    s_g.rooms.n = 1; s_g.rooms.room[0].game = 0xA0070002u;
    titles();
    CHECK_STR(title_of(0xA0070002u, 0), "Bravo"); CHECK_INT(s_diag.tmo, 0);
    r = (int)g_ncmd;
    g_dead_at = g_ncmd + 1u;                                   /* silent from here */
    for (k = 0; k < 5; k++) {                                  /* five more rooms, 100 frames apart */
        s_g.rooms.n = (uint8_t)(k + 2); s_g.rooms.room[k + 1].game = 0xA0070004u + (uint32_t)k;
        frames_titles(100, k + 2);
    }
    CHECK_INT((int)g_ncmd - r, 1); CHECK_INT(s_diag.tmo, 1);   /* RED: 5, 5 */
    CHECK_STR(title_of(0xA0070002u, 0), "");                   /* (the titles are blank meanwhile, as on AO) */
    /* ... and every other read of ONLINE.IDX that Online makes (a LOAD's game, Host online's, a launch's id): not
     * asked either until the card has answered something */
    s_cn = 0; idx_scan(cache_one, 0); idx_scan(cache_one, 0); CHECK_INT(s_cn, 0);
    CHECK_INT((int)g_ncmd - r, 1); CHECK_INT(s_diag.tmo, 1);   /* RED: 2 more */
    g_dead_at = 0xFFFFFFFFu;                                   /* it answers again: a read somebody asked for goes at
                                                                * once (no gap, no cap: those are for the reads nobody
                                                                * asked for) */
    fd = om_sd_open("/aether/ART.PAK");
    CHECK_INT(fd, 0);
    s_close(fd);
    s_cn = 0;
    CHECK_INT(idx_scan(cache_one, 0), 0); CHECK_INT(s_cn, 3);
    frames_titles(3, 2);                                       /* the titles' (nobody asked): OM_IDX_GAP_S later */
    CHECK_STR(title_of(0xA0070004u, 0), "");
    g_frames += OM_IDX_GAP_S * g_fps;
    frames_titles(3, 2);
    CHECK_STR(title_of(0xA0070004u, 0), "Charlie"); CHECK_STR(title_of(0xA0070002u, 0), "Bravo");   /* RED: "", "" */
    CHECK_INT(s_diag.tmo, 1);
    /* one new room's game, its read unanswered, and nothing else changes: its title (and the others') is asked for
     * again once the card answers. RED: "" for good (the unanswered read left every title "looked up") */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_tick();
    memset(&s_g, 0, sizeof s_g);
    s_g.rooms.n = 1; s_g.rooms.room[0].game = 0xA0070002u;
    s_rt_miss = 1; titles();
    g_dead_at = g_ncmd + 1u;
    s_g.rooms.n = 2; s_g.rooms.room[1].game = 0xA0070004u;
    frames_titles(100, 2);
    CHECK_INT(s_diag.tmo, 1); CHECK_STR(title_of(0xA0070004u, 0), "");
    g_dead_at = 0xFFFFFFFFu;
    fd = om_sd_open("/aether/ART.PAK");
    s_close(fd);
    g_frames += OM_IDX_GAP_S * g_fps;
    frames_titles(3, 2);
    CHECK_STR(title_of(0xA0070004u, 0), "Charlie"); CHECK_STR(title_of(0xA0070002u, 0), "Bravo");
    CHECK_INT(s_diag.tmo, 1);
    /* one read of the titles' unanswered, and the card answers the very next command (the file's close): the titles
     * are still asked for again. RED: "" for good (the answered close made the card look fine, the blanks stayed) */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_tick();
    memset(&s_g, 0, sizeof s_g);
    s_g.rooms.n = 1; s_g.rooms.room[0].game = 0xA0070002u;
    s_rt_miss = 1; titles();
    g_dead_at = g_ncmd + 8u; g_dead_to = g_dead_at + 1u;       /* (the 8th: the first read, as in the list's case) */
    s_g.rooms.n = 2; s_g.rooms.room[1].game = 0xA0070004u;
    frames_titles(100, 2);
    CHECK_INT(s_diag.tmo, 1); CHECK_STR(title_of(0xA0070004u, 0), "");
    g_frames += OM_IDX_GAP_S * g_fps;
    frames_titles(3, 2);
    CHECK_STR(title_of(0xA0070004u, 0), "Charlie"); CHECK_STR(title_of(0xA0070002u, 0), "Bravo");
    CHECK_INT(s_diag.tmo, 1);
    /* silent from its k-th command on, wherever that falls (in the size, the open, the first read): noted there, so
     * the next quiet frames ask nothing. RED without the open's note: the size asked once more, 2 */
    for (k = 1; k < 8; k++) {
        model_reset();
        s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
        g_dead_at = (uint32_t)k;
        ticks(100, 1);
        CHECK_INT(s_cok, 0); CHECK_INT((int)g_ncmd, k); CHECK_INT(s_diag.tmo, 1);
    }
    /* the helper's MY_GAMES at each connect (my_at: the size, then a read for each game, up to 255): a card silent
     * by then is one timeout, not one a game. RED: 6 */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    g_dead_at = 1;
    idx_size();
    for (k = 0; k < 6; k++) CHECK(idx_rd(0, buf, 16) < 0);
    idx_close();
    CHECK_INT((int)g_ncmd, 1); CHECK_INT(s_diag.tmo, 1);
    my_games_unread();
    my_games_read_error();
    my_games_disconnect();
    /* the card that answers reads and stalls on paths, after the list was read: the titles' reads are bounded and
     * spread like the list's (3 in all, 2 then 4 minutes apart). RED: one timeout for each new room's game */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_tick();
    memset(&s_g, 0, sizeof s_g);
    s_g.rooms.n = 1; s_g.rooms.room[0].game = 0xA0070002u;
    titles();
    fd = om_sd_open("/aether/ART.PAK");
    g_no_drdy = 1;
    for (r = 0; r < 60 && s_diag.tmo < 12u; r++) {             /* 30 minutes, 30 s a round, a new room's game each */
        CHECK_INT(s_read(fd, buf, 16), 16);
        s_seek(fd, 0, C_SEEK_SET);
        s_g.rooms.n = 2; s_g.rooms.room[1].game = 0xB0000000u + (uint32_t)r;
        frames_titles(100, 2);
        if (r == 0) CHECK_INT(s_diag.tmo, 1);
        if (r == 3) CHECK_INT(s_diag.tmo, 1);
        if (r == 4) CHECK_INT(s_diag.tmo, 2);
        if (r == 11) CHECK_INT(s_diag.tmo, 2);
        g_frames += 30u * g_fps - 100u;
    }
    CHECK_INT(s_diag.tmo, 3);                                  /* RED: 12 and counting */
    g_no_drdy = 0;
    s_close(fd);
    /* --- Reads the player asked for (idx_ask): one try each, whatever the card did before (Rudger, #15 2026-12-23).
     * A hiccup (one command unanswered), then a room's LOAD with nothing else asking the card (the music off, the
     * covers cached): it loads. RED at e1cf25a: refused, "not on this card" */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0; s_once_key = 0;
    g_dead_at = 1; g_dead_to = 2;
    ticks(1, 1);
    CHECK_INT(s_diag.tmo, 1); CHECK_INT(idx_silent(), 1); CHECK_INT(s_itries, 1);
    s_cn = 0;
    idx_scan_once(0xA0070002u, cache_one, 0);
    CHECK_INT(s_cn, 3); CHECK_INT(s_diag.tmo, 1);
    CHECK_INT(s_itries, 0);                                    /* answered: the reads nobody asked for count from 0 */
    /* a dead card: one timeout a press (Host online, a launch's lookup: idx_ask_scan), none of them counted among
     * the three; each starts the silence and the gap for the reads nobody asked for */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0; s_once_key = 0;
    g_dead_at = 1;
    for (k = 1; k <= 5; k++) {
        idx_ask_scan(cache_one, 0);
        CHECK_INT((int)g_ncmd, k); CHECK_INT(s_diag.tmo, k); CHECK_INT(s_itries, 0);
        CHECK_INT(idx_silent(), 1);
        ticks(50, 1);                                          /* quiet frames in between: nothing */
        CHECK_INT((int)g_ncmd, k);
    }
    /* ... Change game (change_read): the same, one a press; no list */
    CHECK_INT(change_read(), 0); CHECK_INT(s_diag.tmo, 6); CHECK_INT(s_itries, 0);
    CHECK_INT(change_read(), 0); CHECK_INT(s_diag.tmo, 7);
    g_dead_at = 0xFFFFFFFFu;                                   /* the card back, nothing else asked: the gap holds the
                                                                * reads nobody asked for, a press does not wait */
    fd = om_sd_open("/aether/ART.PAK");                        /* (and it has answered something: not silent) */
    s_close(fd);
    r = (int)g_ncmd;
    ticks(50, 1);
    CHECK_INT((int)g_ncmd, r); CHECK_INT(s_cok, 0);
    CHECK_INT(change_read(), 1); CHECK_INT(s_cn, 3); CHECK_INT(s_diag.tmo, 7);
    r = (int)g_ncmd;
    CHECK_INT(change_read(), 1); CHECK_INT((int)g_ncmd, r);    /* read: asked no more */
    /* the same LOAD three times (the helper sends it again) costs one timeout; a new start of it later, one more */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0; s_once_key = 0;
    g_dead_at = 1;
    for (k = 0; k < 3; k++) { idx_scan_once(0xA0070002u, cache_one, 0); g_frames += 5u * g_fps; }
    CHECK_INT((int)g_ncmd, 1); CHECK_INT(s_diag.tmo, 1);       /* RED with a try for each: 3 */
    for (k = 0; k < 10; k++) { idx_scan_once(0xA0070002u, cache_one, 0); g_frames += 30u * g_fps; }
    CHECK_INT(s_diag.tmo, 1);                                  /* ... sent for 5 minutes (the helper's START_EXPIRE_S),
                                                                * still the one. RED with 60 s from the first: 5 more */
    idx_scan_once(0xA0070004u, cache_one, 0);                  /* another game's: its own */
    CHECK_INT(s_diag.tmo, 2);
    g_frames += OM_IDX_ONCE_S * g_fps;                         /* none for a minute: the next is a new start */
    idx_scan_once(0xA0070004u, cache_one, 0);
    CHECK_INT(s_diag.tmo, 3); CHECK_INT(s_itries, 0);
    /* given up, and the card still dead: a press gets its one try, unanswered -- and the count stays where it was
     * (only an answered one starts it again) */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = OM_IDX_TRIES; g_frames = 0;
    g_dead_at = 1;
    CHECK_INT(change_read(), 0); CHECK_INT(s_diag.tmo, 1); CHECK_INT(s_itries, OM_IDX_TRIES);
    ticks(50, 1);
    CHECK_INT((int)g_ncmd, 1);
    /* after the three tries nobody asked for (given up): Change game still gets its read, and one answered starts
     * the count again -- the quiet frames' reads come back */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = OM_IDX_TRIES; g_frames = 0;
    ticks(50, 1);
    CHECK_INT((int)g_ncmd, 0); CHECK_INT(s_cok, 0);
    CHECK_INT(change_read(), 1); CHECK_INT(s_itries, 0); CHECK_INT(s_cn, 3);
    s_cok = 0; g_ncmd = 0;
    ticks(1, 1);
    CHECK_INT(s_cok, 1); CHECK((int)g_ncmd > 0);
    /* MY_GAMES (my_at) on a dead card: a connect the player started gets its one try; the three redials the menu
     * then makes by itself cost nothing more. (At e1cf25a: 1 in all too, when the card was not already silent) */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    memset(&s_g, 0, sizeof s_g);
    idx_ask(); games_load(); idx_ask_end();                    /* entering Online (n_init): counted */
    CHECK_INT(s_ngames, 4); CHECK_INT(s_g.my_n, 4);
    g_dead_at = g_ncmd + 1u;
    r = (int)g_ncmd;
    for (k = 0; k < 4; k++) {                                  /* the player's connect, then three redials */
        uint32_t id;
        int i;
        if (!k) my_connect();
        for (i = 0; i < s_ngames; i++) (void)my_at(i, &id);
        idx_close(); s_iplayer = 0;                            /* (link_tick, after the HELLO's step) */
        CHECK_INT((int)g_ncmd - r, 1); CHECK_INT(s_diag.tmo, 1); CHECK_INT(s_itries, 0);
        g_frames += 20u * g_fps;
    }
    {   /* ... and a second connect of the player's: one more, no more */
        uint32_t id;
        int i;
        my_connect();
        for (i = 0; i < s_ngames; i++) (void)my_at(i, &id);
        idx_close(); s_iplayer = 0;
        CHECK_INT((int)g_ncmd - r, 2); CHECK_INT(s_diag.tmo, 2);
    }
    /* entering Online is one ask (n_init: the settings, then the count): the settings' read unanswered, the count
     * asks nothing. RED with an ask of its own for the count: 2 */
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    memset(&s_g, 0, sizeof s_g);
    g_dead_at = 1;
    idx_ask();
    CHECK(om_sd_open("/aether/ONLINE.INI") < 0); idx_asked(0);
    games_load();
    idx_ask_end();
    CHECK_INT((int)g_ncmd, 1); CHECK_INT(s_ngames, 0); CHECK_INT(s_diag.tmo, 1); CHECK_INT(s_itries, 0);
    s_mg_free = 0;
    /* a read the card answers with an error is an answer: marked read as before (an unreadable file is not read
     * again on every quiet frame; only a card that did not answer is) */
    model_reset();
    g_read_err = 1; s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_read();
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 0); CHECK_INT(s_diag.tmo, 0);
    /* no ONLINE.IDX on the card is an answer: read, with no games -- never asked again (no stat a frame) */
    g_nfiles = 1;
    model_reset();
    s_cok = 0; s_iwait = 0; s_itries = 0; g_frames = 0;
    cache_read();
    CHECK_INT(s_cok, 1); CHECK_INT(s_cn, 0); CHECK_INT(s_diag.tmo, 0);
    fresh();
    games_load();                                              /* ... and MY_GAMES' too: an empty list */
    CHECK_INT(s_g.my_unread, 0); CHECK_INT(s_g.my_n, 0); CHECK_INT(s_diag.tmo, 0);
    CHECK(g_inval > 0);
    disc_stamps();
    return th_done("test_hang1");
}
