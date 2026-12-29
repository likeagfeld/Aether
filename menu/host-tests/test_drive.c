/* menu/host-tests/test_drive.c -- the start-up's card work through the drive table (app/drive.h): with a Satiator, the
 * same commands and uploads as the direct calls; with none, the menu's lists come up and no command is issued. Over the
 * real satiator.c: the CD block below is this file's reading of the protocol, not the firmware's. BSD-3-Clause. */
#include "th.h"
#include "browse.h"
#include "card.h"
#include "drive.h"
#include "keep.h"
#include "launch.h"
#include "omlayout.h"
#include "libsort.h"
#include "persist.h"
#include "popup.h"
#include "satiator.h"
#include "sd.h"
#include "tree.h"

void sat_test_reset_mode(void);
void om_launch_jump(void) {}

/* ---- the CD block --------------------------------------------------------------------------------------------- */
enum { SATIATOR, CD_DRIVE, SILENT, HALF };        /* HALF: E000 is answered, then nothing */
static int g_kind, g_miss, g_mute_at;             /* the first g_miss E000s find no Satiator; from the g_mute_at'th on, silence */
static int g_e0;
typedef struct { const char *path; uint8_t *data; uint32_t len; } mfile;
static mfile g_files[8];
static int g_nfiles, g_nfd;
static const char *const k_root[] = { "Racing", "RPG", "unknown.iso", "aether" };
static uint32_t g_dir_i = 99;
static struct { const mfile *f; uint32_t pos; } g_fd[4];
static uint16_t g_hirq, g_out, g_true, g_cr[4], g_res[4];
static uint32_t g_dt, g_up_n, g_rd_at, g_ncmd;
static int g_xfer, g_up_pending;                  /* g_xfer: 1 up, 2 down */
static uint8_t g_up[4096], g_rd[4096];

typedef struct { char s[60000]; uint32_t n; } trace;
static trace g_a, g_b, *g_log;
static void note(const char *s)
{
    uint32_t n = (uint32_t)strlen(s);
    if (g_log && g_log->n + n < sizeof g_log->s) { memcpy(g_log->s + g_log->n, s, n + 1); g_log->n += n; }
}

static void up_end(void)
{
    if (g_xfer == 1) {
        if (g_up_pending && g_up_n + 4 <= sizeof g_up) { memcpy(g_up + g_up_n, &g_dt, 4); g_up_n += 4; }
        g_up_pending = 0;
    }
    g_xfer = 0;
}
static void result(int status, uint32_t len)
{
    g_res[0] = (uint16_t)(status << 8); g_res[1] = 0; g_res[2] = (uint16_t)(len >> 16); g_res[3] = (uint16_t)len;
}
static uint32_t entry(const char *name, uint32_t size, int dir)
{
    memset(g_rd, 0, 300);
    memcpy(g_rd, &size, 4);
    g_rd[8] = dir ? AM_DIR : 0;
    strcpy((char *)g_rd + 9, name);
    return 9u + (uint32_t)strlen(name);
}

static void command(void)
{
    uint8_t op = (uint8_t)(g_cr[0] >> 8), fd = (uint8_t)(g_cr[0] & 3);
    uint32_t len = (uint32_t)g_cr[2] << 16 | g_cr[3], i;
    char path[300], line[400];
    const mfile *f = 0;
    up_end();
    g_ncmd++;
    path[0] = 0;
    if (op >= 0xA0 && len < sizeof path && (op == 0xA0 || op == 0xA6 || op >= 0xA7)) { memcpy(path, g_up, len); path[len] = 0; }
    snprintf(line, sizeof line, "%04X %04X %04X %04X %s\n", g_cr[0], g_cr[1], g_cr[2], g_cr[3], path);
    note(line);
    g_cr[0] = 0x00FF;                             /* taken off the register */
    if (op == 0xE0) g_e0++;
    if (g_mute_at && g_e0 >= g_mute_at) return;
    if (g_kind == SILENT || (g_kind == HALF && op != 0xE0)) return;
    if (op == 0xE0) { g_true |= 0x0201; return; }
    if (op == 0x01) { g_cr[2] = g_kind == SATIATOR && g_e0 > g_miss ? 2 : 1; g_true |= 1; return; }
    if (op == 0x04) { g_true |= 1; return; }
    if (g_kind != SATIATOR) return;
    for (i = 0; i < (uint32_t)g_nfiles; i++) if (!strcmp(path, g_files[i].path)) f = &g_files[i];
    switch (op) {
    case 0x90: memcpy(g_cr, g_res, sizeof g_cr); g_true |= 1; return;
    case 0x91: g_xfer = 1; g_up_n = 0; g_cr[0] = 0; g_true |= 0x0083; return;
    case 0x92: g_xfer = 2; g_rd_at = 0; g_cr[0] = 0; g_true |= 0x0083; return;
    case 0x95: strcpy((char *)g_rd, "163 2505030818"); result(0, 14); break;
    case 0xA0:
        if (!f) { result(FR_NO_FILE, 0); break; }
        for (i = 0; i < 3 && g_fd[i].f; i++) ;
        g_fd[i].f = f; g_fd[i].pos = 0; g_nfd++;
        result(0, i);
        break;
    case 0xA1: g_fd[fd].f = 0; g_nfd--; result(0, 0); break;
    case 0xA2: g_fd[fd].pos = len; result(0, len); break;
    case 0xA3:
        i = g_fd[fd].f->len - g_fd[fd].pos;
        if (len > i) len = i;
        memcpy(g_rd, g_fd[fd].f->data + g_fd[fd].pos, len);
        g_fd[fd].pos += len;
        result(0, len);
        break;
    case 0xA6: if (f) result(0, entry(strrchr(path, '/') + 1, f->len, 0)); else result(FR_NO_FILE, 0); break;
    case 0xAA: if (!strcmp(path, "/")) { g_dir_i = 0; result(0, 0); } else result(FR_NO_PATH, 0); break;
    case 0xAB:
        if (g_dir_i >= 4) { result(FR_NO_FILE, 0); break; }
        i = g_dir_i++;
        result(0, entry(k_root[i], 0, i != 2));
        break;
    default: result(0, 0); break;
    }
    g_true |= 0x0801;
}

/* a real command, never a result left in the registers: a status byte of 1 or 4 stands alone */
static int is_cmd(void)
{
    uint8_t op = (uint8_t)(g_cr[0] >> 8);
    return op >= 0x90 || (op == 0x01 && !g_cr[1] && !g_cr[2] && !g_cr[3]) || (op == 0x04 && g_cr[3] == 0x040F);
}
volatile uint16_t *sat_test_hirq(void)
{
    if (g_hirq != g_out) g_true &= g_hirq;        /* a write: 0 bits clear */
    if (is_cmd()) command();
    g_hirq = g_out = g_true;
    return &g_hirq;
}
volatile uint16_t *sat_test_cr(int n) { return &g_cr[n & 3]; }
volatile uint32_t *sat_test_datatrns(void)
{
    if (g_xfer == 1) {
        if (g_up_pending && g_up_n + 4 <= sizeof g_up) { memcpy(g_up + g_up_n, &g_dt, 4); g_up_n += 4; }
        g_up_pending = 1;
    } else if (g_xfer == 2) {
        memcpy(&g_dt, g_rd + g_rd_at, 4);
        g_rd_at += 4;
    }
    return &g_dt;
}

static void power_on(int kind, trace *log)
{
    g_kind = kind;
    g_log = log;
    g_hirq = g_out = g_true = 0;
    memset(g_cr, 0, sizeof g_cr);
    memset(g_fd, 0, sizeof g_fd);
    memset((void *)&s_diag, 0, sizeof s_diag);
    g_miss = g_mute_at = g_e0 = 0;
    g_ncmd = 0; g_nfd = 0; g_xfer = 0; g_up_pending = 0; g_dir_i = 99;
    s_absent = 0;
    om_drive_now = &om_drive_sat;
    sat_test_reset_mode();
}

/* ---- the start-up --------------------------------------------------------------------------------------------- */
static uint8_t gdb[300000], art[140000], lib[220000] __attribute__((aligned(4))), vrt[16384], stage[0x1F000] __attribute__((aligned(4)));
static om_scan_work work;
static om_card c;
static om_tree tree;
static om_persist ps;
static om_sortctx sort;
static om_browse b;
static const om_card_bufs bufs = { gdb, sizeof gdb, art, sizeof art, lib, sizeof lib, &work, vrt, sizeof vrt };
/* the menu's own disc: the small one has neither file */
static const char *g_own[2];                      /* fixtures: GAMES.DB, VRTILES.BIN */
static int g_own_rc, g_own_reads;
int om_disc_read(uint8_t *scratch, const char *name, uint32_t dst, uint32_t max, uint32_t *len)
{
    int v = !strcmp(name, "VRTILES.BIN");
    uint8_t *d;
    CHECK(scratch == (uint8_t *)&work && sizeof work >= 8192);
    CHECK_INT(dst, v ? OM_LW_VRTILES : OM_LW_GAMESDB);
    CHECK_INT(max, v ? OM_LW_VRTILES_MAX : OM_LW_GAMESDB_MAX);
    g_own_reads++;
    if (g_own_rc) return g_own_rc;
    if (!g_own[v]) return OM_POP_E_NONE;
    d = th_load(g_own[v], len);
    memcpy(v ? vrt : gdb, d, *len);
    free(d);
    return 0;
}
/* the save memory, never saved to: test_keep.c */
int om_keep_get(const char *name, void *buf, uint32_t cap, uint32_t *len) { (void)name; (void)buf; (void)cap; *len = 0; return OM_SD_NOFILE; }
int om_keep_put(const char *name, const void *data, uint32_t len) { (void)name; (void)data; (void)len; return -1; }
static const char *g_own_art;
static uint8_t *g_pak;
static uint32_t g_pak_n;
int om_disc_find(uint8_t *scratch, const char *name, uint32_t *lba, uint32_t *size)
{
    CHECK(scratch == (uint8_t *)&work);
    CHECK_STR(name, "ART.PAK");
    if (g_own_rc) return g_own_rc;
    if (!g_own_art) return OM_POP_E_NONE;
    g_pak = th_load(g_own_art, &g_pak_n);
    *lba = 700; *size = g_pak_n;
    return 0;
}
int om_disc_at(uint32_t lba, uint32_t dst, uint32_t n)
{
    CHECK_INT(lba, 700); CHECK_INT(dst, OM_LW_ARTTAB);
    CHECK(n * 2048u <= OM_LW_ARTTAB_MAX);
    memcpy(art, g_pak, n * 2048u < g_pak_n ? n * 2048u : g_pak_n);
    return 0;
}
static void st(void *ctx, const char *line) { (void)ctx; (void)line; }

static void lists(void)                           /* liststart.c load_lists' order */
{
    CHECK_INT(om_tree_build(&tree, &c.lib), OM_OK);
    om_persist_load(&ps, &c.lib, b.scratch, b.tmp, stage, sizeof stage);
    om_sortctx_build(&sort, &c.lib, c.db_rc ? NULL : &c.db);
    om_browse_init(&b, &tree, &c.lib, &sort, c.db_rc ? NULL : &c.db, &ps.favs, &ps.recent);
    b.online = 1;
    om_browse_refresh(&b);
    om_browse_move(&b, -1);
}

static void add(const char *path, const char *fixture)
{
    g_files[g_nfiles].path = path;
    g_files[g_nfiles].data = th_load(fixture, &g_files[g_nfiles].len);
    g_nfiles++;
}

int main(void)
{
    static uint32_t dirbuf[4];
    static uint32_t fw32[9];
    char *fw = (char *)fw32;
    uint32_t n;
    uint16_t rows;
    const om_item *it;
    int via;
    add("/aether/GAMES.DB", FIX("tiny.games.db"));
    add("/aether/ART.PAK", FIX("tiny.art.pak"));
    add("/aether/LIBRARY.IDX", FIX("tiny.library.idx"));
    om_card_return = 1;                           /* no folder check: this card has the root's listing only */

    for (via = 0; via < 2; via++) {               /* main.c's calls: 0 direct, 1 through the table */
        power_on(SATIATOR, via ? &g_b : &g_a);
        CHECK_INT(via ? om_drive_find() : s_mode(s_api), 0);
        CHECK_INT(om_sd_trip_probe(), 0);
        CHECK_INT(via ? om_drive_now->version(fw, 33) : s_get_fw_version(fw, 33), 14);
        CHECK_STR(fw, "163 2505030818");
        CHECK_INT(via ? om_drive_now->games(&c, &bufs, st, NULL) : om_card_load(&c, &bufs, st, NULL), OM_OK);
        CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
        CHECK_INT(c.lib.count, 4);
        CHECK_INT(c.db_rc, OM_OK);
        lists();
        CHECK_INT(g_nfd, 0);
    }
    CHECK_INT(g_own_reads, 0);
    CHECK(om_drive_now == &om_drive_sat);
    CHECK_INT(om_drive_now->can, OM_DRV_READS | OM_DRV_WRITES | OM_DRV_STARTS);
    CHECK(om_drive_now->start == om_launch_jump);
    CHECK(g_ncmd > 30u);
    CHECK_STR(g_a.s, g_b.s);

    /* an ordinary CD drive: found out in two commands, asked twice, none after */
    memset(&c, 0xA5, sizeof c);
    power_on(CD_DRIVE, NULL);
    CHECK_INT(om_drive_find(), OM_DRV_NONE);
    CHECK(om_drive_now == &om_drive_none);
    CHECK_INT(g_ncmd, 4);
    CHECK_INT(om_drive_now->can, OM_DRV_KEEPS);
    CHECK_INT(om_sd_trip_probe(), 0);
    CHECK_INT(om_drive_now->games(&c, &bufs, st, NULL), OM_OK);
    lists();
    CHECK_INT(c.lib.count, 0);
    CHECK_INT(om_discset_games(&c.lib), 0);
    CHECK_INT(c.db_rc, OM_SD_NOFILE);
    CHECK_INT(c.art_rc, OM_SD_NOFILE);
    CHECK_INT(c.vrt_rc, OM_SD_NOFILE);
    CHECK_INT(ps.set_rc, OM_OK);
    {
        om_settings def;
        om_settings_default(&def);
        CHECK(!memcmp(&def, &ps.set, sizeof def));
    }
    CHECK_INT(ps.favs.n + ps.recent.n, 0);
    it = om_browse_items(&b, &rows);
    CHECK(rows >= 1);
    CHECK_INT(it[0].kind, OM_IT_ONLINE);
    CHECK_INT(om_browse_games(&b), 0);
    CHECK_INT(om_browse_selected(&b)->kind, OM_IT_ONLINE);
    CHECK_INT(om_browse_enter(&b), 3);
    CHECK_INT(om_sd_read_all("/aether/ONLINE.INI", stage, 32, &n), OM_SD_NOFILE);
    CHECK(om_sd_replace("/aether/ONLINE.INI", "x", 1) < 0);
    CHECK(s_opendir(om_sd_path("/aether/THEMES")) < 0);
    CHECK(s_stat(NULL, (s_stat_t *)dirbuf, sizeof dirbuf) <= 0);
    /* its full disc: the database and the tiles; a read error or a bad file is named, and the lists still come up */
    g_own[0] = FIX("tiny.games.db");
    g_own[1] = "../app/assets/VRTILES.BIN";
    g_own_art = FIX("tiny.art.pak");
    CHECK_INT(om_drive_now->games(&c, &bufs, st, NULL), OM_OK);
    CHECK_INT(c.db_rc, OM_OK);
    CHECK(c.db.count > 0 && c.db.table >= gdb && c.db.table < gdb + sizeof gdb);
    CHECK_INT(c.vrt_rc, OM_OK);
    CHECK(c.vrt >= vrt && c.vrt_len > 0);
    CHECK_INT(c.art_rc, OM_OK);
    CHECK_INT(c.art.lba, 700);
    CHECK(c.art.count > 0 && c.art.table >= art && c.art.table < art + sizeof art);
    lists();
    CHECK_INT(c.lib.count, 0);
    g_own[0] = g_own[1];
    CHECK_INT(om_drive_now->games(&c, &bufs, st, NULL), OM_OK);
    CHECK_INT(c.db_rc, OM_E_MAGIC);
    lists();
    g_own_rc = -9;
    CHECK_INT(om_drive_now->games(&c, &bufs, st, NULL), OM_OK);
    CHECK_INT(c.db_rc, -9);
    CHECK_INT(c.vrt_rc, -9);
    CHECK_INT(c.art_rc, -9);
    CHECK(!c.vrt);
    lists();
    CHECK_INT(g_own_reads, 8);
    CHECK_INT(g_ncmd, 4);
    CHECK_INT(s_diag.tmo, 0);

    /* a Satiator that does not answer, at once or half way, is still the Satiator; the error's words and code are what
     * its owner has always seen */
    CHECK_STR(om_drive_error(OM_DRV_NONE), "Satiator API mode failed (s_mode)");
    CHECK_INT(SAT_ETIMEDOUT, -20);
    CHECK_STR(om_drive_error(SAT_ETIMEDOUT), "SATIATOR: NO RESPONSE (s_mode)");
    power_on(SILENT, NULL);
    CHECK_INT(om_drive_find(), SAT_ETIMEDOUT);
    CHECK(om_drive_now == &om_drive_sat && !s_absent);
    power_on(HALF, NULL);
    CHECK_INT(om_drive_find(), -1);
    CHECK(om_drive_now == &om_drive_sat && !s_absent);

    /* a Satiator that misses the first question is still found, by a second one that reaches the hardware */
    power_on(SATIATOR, NULL);
    g_miss = 1;
    CHECK_INT(om_drive_find(), 0);
    CHECK_INT(g_e0, 2);
    CHECK(om_drive_now == &om_drive_sat && !s_absent);
    CHECK_INT(s_get_fw_version(fw, 33), 14);
    power_on(SATIATOR, NULL);                     /* misses both: no Satiator */
    g_miss = 2;
    CHECK_INT(om_drive_find(), OM_DRV_NONE);
    CHECK_INT(g_e0, 2);
    CHECK(om_drive_now == &om_drive_none && s_absent);
    power_on(SATIATOR, NULL);                     /* silent at the second: the error screen */
    g_miss = 1; g_mute_at = 2;
    CHECK_INT(om_drive_find(), SAT_ETIMEDOUT);
    CHECK(om_drive_now == &om_drive_sat && !s_absent);
    power_on(SATIATOR, NULL);                     /* found at once: asked once */
    CHECK_INT(om_drive_find(), 0);
    CHECK_INT(g_e0, 1);
    return th_done("test_drive");
}
