/* menu/host-tests/test_psave.c -- the Manage saves popup's model (menu/pop/psave.c) over svmgr.c, fake_bram.c and
 * fake_satiator.c: the tabs and their rows, the Card tab's sets (newest first, the console's set tagged, alternates
 * apart) and a set's saves, the options per device, Delete asking twice and a copy over a same-named save asking
 * again, the operations through svmgr (the add-only card checked on every write: fake_addonly), the refusals as
 * messages, Settings' manager (the folders first, B back to them), and B closing. BSD-3-Clause. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include "th.h"
#include "om_fmt.h"
#include "satiator.h"
#include "bupfile.h"
#include "psave.h"
#include "remap.h"
#include "cases.inc"

extern int fake_addonly, fake_addonly_violations, fake_nopath, fake_bram_cart;
void fake_bram_reset(void);
void fake_bram_put(const char *name, const uint8_t *data, uint32_t size, uint32_t date);
int fake_bram_find(const char *name);

static char root[] = "/tmp/omsat_psave_XXXXXX";
static uint32_t arena32[OM_PGS_ARENA / 4 + 4];
static uint32_t big32[(OM_BUP_HDR + 0x18000u) / 4];
static om_sv_item items[300];
static char fold[64][OM_PGS_DIR];
static om_pgs_env env;
static om_sv v;
static om_ps ps;

#define K_U OM_PS_K_U
#define K_D OM_PS_K_D
#define K_L OM_PS_K_L
#define K_R OM_PS_K_R
#define K_A OM_PS_K_A
#define K_B OM_PS_K_B

/* folders.c's: the letter of the button the user's map gives an action */
static om_remap s_map;
char om_act_letter(uint8_t act) { return om_btn_letter(s_map.btn[act]); }

static void sh(const char *cmd) { if (system(cmd)) printf("note: %s failed\n", cmd); }
static void wipe(void)
{
    char c[700];
    snprintf(c, sizeof c, "rm -rf %s/aether && mkdir -p %s/aether/SAVES", root, root);
    sh(c);
    fake_bram_reset();
    fake_bram_cart = 0;
}
static void put(const char *rel_dir, const char *file, const char *name, uint32_t size, uint32_t date)
{
    char p[700];
    uint8_t h[OM_BUP_HDR], *d = malloc(size);
    om_bup_dir b;
    FILE *f;
    uint32_t i;
    memset(&b, 0, sizeof b);
    strncpy(b.name, name, 11);
    memcpy(b.comment, "TEST", 5);
    b.language = 1;
    b.date = date;
    b.datasize = size;
    om_bup_encode_hdr(&b, h);
    for (i = 0; i < size; i++) d[i] = (uint8_t)(i * 7u + date);
    snprintf(p, sizeof p, "mkdir -p '%s/aether/%s'", root, rel_dir);
    sh(p);
    snprintf(p, sizeof p, "%s/aether/%s/%s", root, rel_dir, file);
    f = fopen(p, "wb");
    fwrite(h, 1, sizeof h, f);
    fwrite(d, 1, size, f);
    fclose(f);
    free(d);
}
static void touch(const char *rel)
{
    char p[700];
    FILE *f;
    snprintf(p, sizeof p, "%s/aether/%s", root, rel);
    if ((f = fopen(p, "wb"))) fclose(f);
}
static int exists(const char *rel)
{
    char p[700];
    struct stat st;
    snprintf(p, sizeof p, "%s/aether/%s", root, rel);
    return stat(p, &st) == 0;
}
static uint8_t data[4096];
static void bram(const char *name, uint32_t size, uint32_t date)
{
    uint32_t i;
    for (i = 0; i < size; i++) data[i] = (uint8_t)(i * 7u + date);
    fake_bram_put(name, data, size, date);
}
static int open_(const char *gid, int global)
{
    int rc = om_sv_open(&v, &env, gid, (uint8_t *)big32, sizeof big32, items, 300, "20261125-101500");
    om_ps_open(&ps, &v, global, fold, 64, 9);
    return rc;
}
static const char *row_name(uint16_t r)
{
    const om_sv_item *it;
    const om_ps_set *st;
    om_ps_row(&ps, r, &it, &st);
    return it ? it->d.name : st ? "<set>" : "";
}
static int row_of(const char *name)
{
    uint16_t r;
    for (r = 0; r < ps.nrow; r++) if (!strcmp(row_name(r), name)) return r;
    return -1;
}
static void go(int r)
{
    while (ps.row != r) om_ps_key(&ps, K_D);
}
static void run_pending(void)
{
    CHECK(om_ps_pending(&ps));
    om_ps_run(&ps);
    CHECK(!om_ps_pending(&ps));
}

#define GID "MK-81045@U"
#define GDIR "SAVES/MK-81045[U]"

static void tabs_and_sets(void)
{
    const om_sv_item *it;
    const om_ps_set *st;
    wipe();
    put(GDIR, "SAVE_A.BUP", "SAVE_A", 100, 5);
    put(GDIR "/G000/G00001", "SAVE_B.BUP", "SAVE_B", 50, 30);
    put(GDIR "/G000/G00001", "SAVE_C.BUP", "SAVE_C", 60, 31);
    touch(GDIR "/G000/G00001/DONE.TXT");
    put(GDIR "/G000/G00001/ALT", "SAVE_B.BUP", "SAVE_B", 70, 2);
    put(GDIR "/03", "SLOT3.BUP", "SLOT3", 30, 90);                 /* the newest set */
    bram("SAVE_B", 50, 30);
    bram("OTHER", 40, 1);
    CHECK_INT(open_(GID, 0), 0);
    CHECK_INT(ps.page, OM_PS_LIST);
    CHECK_INT(ps.tab, OM_SV_CON);
    CHECK_INT(ps.nrow, 1);                                         /* this game's console saves only */
    CHECK_STR(row_name(0), "SAVE_B");
    CHECK_INT(om_ps_key(&ps, K_R), OM_PS_MOVED);                   /* Cartridge: none here */
    CHECK_INT(ps.tab, OM_SV_CART);
    CHECK_INT(ps.nrow, 0);
    CHECK_INT(ps.list_rc, OM_SVR_NODEV);
    CHECK_INT(om_ps_key(&ps, K_R), OM_PS_MOVED);                   /* Card: its sets */
    CHECK_INT(ps.tab, OM_SV_SD);
    CHECK_INT(ps.nrow, 3);                                         /* slot 0, its ALT, slot 3 */
    om_ps_row(&ps, 0, &it, &st);
    CHECK(st && st->set == 1 && st->n == 1 && st->newest == 90);   /* newest first: slot 3 */
    om_ps_row(&ps, 1, &it, &st);
    CHECK(st && st->set == 0 && !st->alt && st->n == 2);
    CHECK(st && !st->loaded);                                      /* no marker: the console holds the general set */
    om_ps_row(&ps, 2, &it, &st);
    CHECK(st && st->alt && st->n == 1);
    CHECK_INT(om_ps_key(&ps, K_L), OM_PS_MOVED);                   /* wraps the other way too */
    CHECK_INT(ps.tab, OM_SV_CART);
    CHECK_INT(om_ps_key(&ps, K_L), OM_PS_MOVED);
    CHECK_INT(om_ps_key(&ps, K_L), OM_PS_MOVED);
    CHECK_INT(ps.tab, OM_SV_SD);
    go(1);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);                      /* open the set */
    CHECK_INT(ps.sdlev, 1);
    CHECK_INT(ps.nrow, 2);
    CHECK(row_of("SAVE_B") >= 0 && row_of("SAVE_C") >= 0);
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_BACK);                    /* back to the sets, on that set */
    CHECK_INT(ps.sdlev, 0);
    CHECK_INT(ps.row, 1);
    /* a fresh press wraps, a held repeat stops */
    go(2);
    CHECK_INT(om_ps_key(&ps, K_D | OM_PS_K_REP), 0);
    CHECK_INT(om_ps_key(&ps, K_D), OM_PS_MOVED);
    CHECK_INT(ps.row, 0);
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_CLOSE);
}

static void options_and_ops(void)
{
    int r;
    wipe();
    put(GDIR, "SAVE_A.BUP", "SAVE_A", 100, 5);
    put(GDIR, "SAVE_B.BUP", "SAVE_B", 200, 6);
    bram("SAVE_A", 100, 5);
    CHECK_INT(open_(GID, 0), 0);
    /* console: Copy to the card, Copy to the cartridge, Back up now, Delete... */
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);
    CHECK_INT(ps.page, OM_PS_ACT);
    CHECK_INT(ps.nact, 4);
    CHECK_STR(om_ps_act_label(&ps, 0), "Copy to the card");
    CHECK_STR(om_ps_act_label(&ps, 1), "Copy to the cartridge");
    CHECK_STR(om_ps_act_label(&ps, 2), "Back up now");
    CHECK_STR(om_ps_act_label(&ps, 3), "Delete\xE2\x80\xA6");
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);                      /* Copy to the card: runs next frame */
    CHECK_INT(om_ps_key(&ps, K_D), 0);                             /* nothing else while it is pending */
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_OK);
    CHECK(exists("SAVES/_MANAGER/00001/SAVE_A.BUP"));
    CHECK_INT(ps.page, OM_PS_LIST);
    /* Back up now: a .BKP generation of the whole console; again: the same, nothing written */
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_D); om_ps_key(&ps, K_D);
    CHECK_INT(ps.acts[ps.act], OM_PSA_BACKUP_ALL);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_STR(ps.msg, "Console memory backed up");
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_D); om_ps_key(&ps, K_D);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_STR(ps.msg, "Already backed up: nothing changed");
    /* Copy to the cartridge with none there: refused, said why */
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_D);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_ERR);
    CHECK_STR(ps.msg, om_sv_why(OM_SVR_NODEV));
    /* Delete asks twice; a move disarms; B disarms first, then goes back */
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_U);                                           /* wraps to Delete... */
    CHECK_INT(ps.acts[ps.act], OM_PSA_DELETE);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);
    CHECK(ps.armed && !om_ps_pending(&ps));
    CHECK_STR(om_ps_act_label(&ps, ps.act), "Press A again to delete");
    om_remap_assign(&s_map, OM_ACT_OK, OM_BTN_C);                 /* the text names the button mapped to Play */
    CHECK_STR(om_ps_act_label(&ps, ps.act), "Press C again to delete");
    {   /* every button, whole: the buffer has no byte to spare */
        uint8_t b;
        char want[32];
        for (b = 0; b < OM_BTN_COUNT; b++) {
            om_remap_assign(&s_map, OM_ACT_OK, b);
            snprintf(want, sizeof want, "Press %c again to delete", om_btn_letter(b));
            CHECK_STR(om_ps_act_label(&ps, ps.act), want);
        }
    }
    om_remap_default(&s_map);
    om_ps_key(&ps, K_U);
    CHECK(!ps.armed);
    om_ps_key(&ps, K_D);
    om_ps_key(&ps, K_A);
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_BACK);
    CHECK(!ps.armed && ps.page == OM_PS_ACT);
    om_ps_key(&ps, K_A);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_OK);
    CHECK_INT(fake_bram_find("SAVE_A"), -1);                       /* gone from the console... */
    CHECK(exists("SAVES/_MANAGER/00002/SAVE_A.BUP"));              /* ...after its copy and a .BKP */
    CHECK_INT(ps.nrow, 0);
    /* the card: SAVE_A into the console (no marker: the general set takes any save) */
    om_ps_key(&ps, K_L);                                           /* Card */
    CHECK_INT(ps.tab, OM_SV_SD);
    om_ps_key(&ps, K_A);                                           /* its one set */
    r = row_of("SAVE_A");
    CHECK(r >= 0);
    go(r);
    om_ps_key(&ps, K_A);
    CHECK_INT(ps.nact, 3);
    CHECK_STR(om_ps_act_label(&ps, 0), "Copy to the console");
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_OK);
    CHECK(fake_bram_find("SAVE_A") >= 0);
    /* again: the console has it -- asks, then replaces (backed up first) */
    go(row_of("SAVE_A"));
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_ASK);
    CHECK(ps.armed && ps.page == OM_PS_ACT);
    CHECK_STR(om_ps_act_label(&ps, ps.act), "A again replaces it");
    CHECK_STR(ps.msg, "The console has it: A again replaces it");
    om_remap_assign(&s_map, OM_ACT_OK, OM_BTN_Z);
    CHECK_STR(om_ps_act_label(&ps, ps.act), "Z again replaces it");
    om_remap_default(&s_map);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_OK);
    CHECK(exists("SAVES/_MANAGER/00003/SAVE_A.BUP"));
    /* delete from the card: a new generation without it; the old file stays */
    go(row_of("SAVE_B"));
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_U);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_OK);
    CHECK(exists(GDIR "/SAVE_B.BUP"));
    CHECK(exists(GDIR "/G000/G00001/DONE.TXT"));
    CHECK(!exists(GDIR "/G000/G00001/SAVE_B.BUP"));
    CHECK_INT(ps.sdlev, 1);                                        /* still in the set */
    CHECK(row_of("SAVE_B") < 0);
    CHECK_INT(fake_addonly_violations, 0);
}

/* #9 review: 12 console saves, the last selected (top 3), deleted: 11 rows, and the 9 shown end at the last one, so
 * the scroll thumb (pdraw.c) stays inside the list box */
static void delete_last(void)
{
    char nm[8];
    int i;
    wipe();
    for (i = 0; i < 12; i++) {                                     /* the game's saves: names its card set holds */
        char f[12];
        nm[0] = 'S'; nm[1] = 'V'; nm[2] = (char)('A' + i); nm[3] = 0;
        memcpy(f, nm, 3); memcpy(f + 3, ".BUP", 5);
        put(GDIR, f, nm, 64, (uint32_t)i + 1u);
        bram(nm, 64, (uint32_t)i + 1u);
    }
    CHECK_INT(open_(GID, 0), 0);
    CHECK_INT(ps.nrow, 12);
    if (ps.nrow != 12) return;
    go(11);
    CHECK_INT(ps.top, 3);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_U);                                           /* wraps to Delete... */
    CHECK_INT(ps.acts[ps.act], OM_PSA_DELETE);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_OK);
    CHECK_INT(ps.nrow, 11); CHECK_INT(ps.row, 10);
    CHECK_INT(ps.top, 2);                                          /* RED before: 3, the thumb into the footer */
}

static void refusals(void)
{
    wipe();
    put(GDIR, "SAVE_A.BUP", "SAVE_A", 100, 5);
    touch("SAVES/JOURNAL.TXT");                                    /* a save swap unfinished: nothing is written */
    CHECK_INT(open_(GID, 0), 0);
    om_ps_key(&ps, K_L);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_ERR);
    CHECK_STR(ps.msg, om_sv_why(OM_SVR_JOURNAL));
    CHECK_INT(fake_bram_find("SAVE_A"), -1);
    /* another game's set in the console: an SD save does not go in */
    wipe();
    put(GDIR, "SAVE_A.BUP", "SAVE_A", 100, 5);
    put("SAVES/T-1234G[J]", "OTH.BUP", "OTH", 10, 1);
    {
        static const char mk[] = "T-1234G@J 0 12345678\n";
        static const char act[] = "T-1234G@J 0 12345678 00000000\n";
        char p[700];
        FILE *f;
        fake_bram_put("VIBEMENU_PG", (const uint8_t *)mk, (uint32_t)strlen(mk), 0);
        snprintf(p, sizeof p, "%s/aether/SAVES/ACTIVE.TXT", root);
        f = fopen(p, "wb"); fputs(act, f); fclose(f);
    }
    CHECK_INT(open_(GID, 0), 0);
    CHECK(v.marker && !v.foreign);
    om_ps_key(&ps, K_L);
    {
        const om_sv_item *it;
        const om_ps_set *st;
        om_ps_row(&ps, 0, &it, &st);
        CHECK(st && !st->loaded);                                  /* the console holds the other game's set */
    }
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.msgk, OM_PSM_ERR);
    CHECK_STR(ps.msg, om_sv_why(OM_SVR_OTHERSET));
    CHECK_INT(fake_bram_find("SAVE_A"), -1);
    /* that game's own folder: its set is tagged loaded */
    CHECK_INT(om_sv_set_folder(&v, "T-1234G[J]"), 0);
    CHECK_INT(om_sv_set_loaded(&v, 0), 1);
    CHECK_INT(om_sv_set_loaded(&v, 5), 0);
    /* Back up now refuses while a save swap is unfinished */
    touch("SAVES/JOURNAL.TXT");
    CHECK_INT(open_(GID, 0), 0);
    CHECK_INT(om_sv_backup_all(&v, NULL, NULL), OM_SVR_JOURNAL);
}

static void global_view(void)
{
    wipe();
    put(GDIR, "SAVE_A.BUP", "SAVE_A", 100, 5);
    put("SAVES/_GENERAL", "GEN.BUP", "GEN", 20, 3);
    put("SAVES/T-1234G[J]", "OTH.BUP", "OTH", 10, 1);
    bram("OTHER", 40, 1);
    CHECK_INT(open_("", 1), 0);
    CHECK_INT(ps.page, OM_PS_GAMES);
    CHECK_INT(ps.nfold, 3);
    CHECK_STR(om_ps_folder(&ps, 0), "_GENERAL");
    CHECK_INT(ps.grow, 0);                                         /* row 0: Import from Rings / Kai */
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);                      /* no import buffers lent: named, stays */
    CHECK_INT(ps.msgk, OM_PSM_ERR);
    CHECK_INT(ps.page, OM_PS_GAMES);
    om_ps_key(&ps, K_U);                                           /* wraps to the last folder */
    CHECK_INT(ps.grow, 3);
    om_ps_key(&ps, K_D);                                           /* and back to the import row */
    CHECK_INT(ps.grow, 0);
    om_ps_key(&ps, K_D);                                           /* _GENERAL */
    om_ps_key(&ps, K_D);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);
    CHECK_INT(ps.page, OM_PS_LIST);
    CHECK_INT(ps.tab, OM_SV_SD);
    CHECK_INT(ps.nrow, 1);
    om_ps_key(&ps, K_A);
    CHECK_INT(ps.nrow, 1);                                         /* that folder's save */
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_BACK);                    /* the sets */
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_BACK);                    /* the game list */
    CHECK_INT(ps.page, OM_PS_GAMES);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_R);                                           /* Console: every save (no game chosen by id) */
    CHECK_INT(ps.tab, OM_SV_CON);
    CHECK_INT(ps.nrow, 1);
    CHECK_STR(row_name(0), "OTHER");
    om_ps_key(&ps, K_B);
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_CLOSE);
}

/* --- the import, in the popup (2026-11-27) --------------------------------------------------------------------- */
#define K_S OM_PS_K_S
static om_ps_iwork iw;
static int s_pumps, s_stop_at;
static int pump(void) { return ++s_pumps == s_stop_at || (s_stop_at && s_pumps > s_stop_at); }
static void put_src(const char *rel_dir, const char *file, const char *name, uint32_t size, uint32_t date)
{   /* a Kai or Rings save, outside /aether */
    char p[700];
    uint8_t h[OM_BUP_HDR], *d = malloc(size);
    om_bup_dir b;
    FILE *f;
    uint32_t i;
    memset(&b, 0, sizeof b);
    strncpy(b.name, name, 11);
    memcpy(b.comment, "SRC", 4);
    b.language = 1;
    b.date = date;
    b.datasize = size;
    om_bup_encode_hdr(&b, h);
    for (i = 0; i < size; i++) d[i] = (uint8_t)(i * 5u + date);
    snprintf(p, sizeof p, "mkdir -p '%s/%s'", root, rel_dir);
    sh(p);
    snprintf(p, sizeof p, "%s/%s/%s", root, rel_dir, file);
    f = fopen(p, "wb");
    fwrite(h, 1, sizeof h, f);
    fwrite(d, 1, size, f);
    fclose(f);
    free(d);
}
static void no_sources(void)
{
    char c[700];
    snprintf(c, sizeof c, "rm -rf %s/SAVES %s/satiator-saves", root, root);
    sh(c);
}
static void lay_sources(void)
{
    no_sources();
    put_src("SAVES/BRAM/T-100[U]", "KAI_A.BUP", "KAI_A", 300, 11);
    put_src("SAVES/BRAM/T-100[U]/02", "KAI_B.BUP", "KAI_B", 200, 12);
    put_src("SAVES/BRAM/T-200", "KAI_C.BUP", "KAI_C", 100, 13);
    put_src("SAVES/LATEST", "GEN_1.BUP", "GEN_1", 90, 14);
    put_src("satiator-saves/T-100", "RING_A.BUP", "RING_A", 120, 15);
    put_src("satiator-saves/[SLOT19]/T-300", "HIGH_1.BUP", "HIGH_1", 80, 16);   /* its only saves: slot 0 */
}
static int imp_row(const char *key)
{
    uint16_t i;
    for (i = 0; i < ps.in; i++) if (!strcmp(iw.rows[i].key, key)) return i + 1;   /* the picker's row */
    return -1;
}
static int has_folder(const char *f)
{
    uint32_t i;
    for (i = 0; i < ps.nfold; i++) if (!strcmp(ps.fold[i], f)) return 1;
    return 0;
}
static int tree_has(const char *what)
{   /* a file or folder name anywhere under /aether */
    char c[800];
    snprintf(c, sizeof c, "find %s/aether -name '%s' | grep -q .", root, what);
    return system(c) == 0;
}
static int open_imp(void)
{
    int rc = open_("", 1);
    om_ps_import_lend(&ps, &iw, pump, 0);
    s_pumps = 0;
    s_stop_at = 0;
    return rc;
}
static void import_page(void)
{
    char t[600];
    FILE *f;
    int r;
    wipe();
    lay_sources();
    put("SAVES/_GENERAL", "OLD.BUP", "OLD", 20, 3);
    CHECK_INT(open_imp(), 0);
    CHECK_INT(ps.nfold, 1);
    /* row 0: the card is read first ("Reading the card" for a frame), then the picker */
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);
    CHECK_INT(ps.page, OM_PS_IMP);
    CHECK_INT(ps.ist, OM_PSI_SCAN);
    CHECK_INT(om_ps_key(&ps, K_A), 0);                             /* nothing while it is pending */
    run_pending();
    CHECK_INT(ps.ist, OM_PSI_PICK);
    CHECK(s_pumps > 0);                                            /* frames while it read */
    CHECK_INT(iw.ip.games_total, 9);                               /* every folder listed once: 9 listings */
    CHECK_INT(iw.ip.games_done, 8);                                /* (the last one's progress, before it) */
    CHECK_INT(ps.in, 4);                                           /* T-100, T-200, _GENERAL, T-300 */
    CHECK_INT(ps.ipicked, 4);
    CHECK_INT(ps.isaves, 6);
    CHECK(imp_row("T-100") > 0 && imp_row("T-300") > 0 && imp_row("_GENERAL") > 0);
    /* B while it reads: back to the folders, nothing read is kept */
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_BACK);
    om_ps_key(&ps, K_A);
    s_pumps = 0;
    s_stop_at = 2;
    run_pending();
    s_stop_at = 0;
    CHECK_INT(ps.page, OM_PS_GAMES);
    CHECK_INT(ps.msgk, OM_PSM_OK);
    CHECK_INT(ps.istop, 1);
    /* the picker's B: back to the folders, nothing written */
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.ist, OM_PSI_PICK);
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_BACK);
    CHECK_INT(ps.page, OM_PS_GAMES);
    CHECK(!exists("SAVES/T-100[U]") && !exists("SAVES/IMPORT.TXT"));
    /* again: T-200 unticked, then Start */
    om_ps_key(&ps, K_A);
    run_pending();
    r = imp_row("T-200");
    while (ps.irow != r) om_ps_key(&ps, K_D);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);
    CHECK_INT(iw.rows[r - 1].on, 0);
    CHECK_INT(ps.ipicked, 3);
    CHECK_INT(ps.isaves, 5);
    CHECK_INT(om_ps_key(&ps, K_S), OM_PS_OK);
    CHECK_INT(ps.ist, OM_PSI_RUN);
    CHECK_INT(om_ps_key(&ps, K_B), 0);                             /* B is the pump's while it runs */
    run_pending();
    CHECK_INT(ps.ist, OM_PSI_DONE);
    CHECK(s_pumps > 0);                                            /* the frames ran while it worked */
    CHECK_INT(iw.ir.rc, 0);
    CHECK_INT(iw.ir.canceled, 0);
    CHECK_INT(iw.ir.kai + iw.ir.rings, 5);
    CHECK_INT(iw.ir.present, 0);
    CHECK_INT(iw.ip.games_total, 3);
    CHECK_INT(iw.ip.games_done, 3);
    CHECK_INT(iw.ip.saves_done, ps.isaves);                        /* the bar ends full */
    CHECK(exists("SAVES/T-100[U]/KAI_A.BUP") && exists("SAVES/T-100[U]/02/KAI_B.BUP"));
    CHECK(exists("SAVES/T-100[U]/RING_A.BUP"));
    CHECK(exists("SAVES/T-300/HIGH_1.BUP"));                       /* the 5cbba66 rule: slot 0 */
    CHECK(exists("SAVES/_GENERAL/GEN_1.BUP") && exists("SAVES/_GENERAL/OLD.BUP"));
    CHECK(!exists("SAVES/T-200"));                                 /* unticked */
    CHECK(!exists("SAVES/IMPORT.SEL"));                            /* the list never goes to the card */
    CHECK(!tree_has("*.IMP"));
    snprintf(t, sizeof t, "%s/aether/SAVES/IMPORT.TXT", root);
    CHECK((f = fopen(t, "rb")) != NULL);
    if (f) {
        size_t n = fread(t, 1, sizeof t - 1, f);
        t[n] = 0;
        fclose(f);
        CHECK_STR(t, "kai=3 rings=2 present=0 skipped=0 conflicts=0 older=0 cart_only=0 alternates=0\n");
    }
    CHECK_INT(ps.nfold, 3);                                        /* read again: the new folders listed */
    CHECK(has_folder("T-100[U]") && has_folder("T-300") && has_folder("_GENERAL"));
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_BACK);                    /* the result, then the folders */
    CHECK_INT(ps.page, OM_PS_GAMES);
    /* the console list still reads (the backup library's buffers were never the import's) */
    while (ps.grow != 1) om_ps_key(&ps, K_D);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_L);
    om_ps_key(&ps, K_L);
    CHECK_INT(ps.tab, OM_SV_CON);
    CHECK_INT(ps.list_rc, 0);
    om_ps_key(&ps, K_B);
    CHECK_INT(ps.page, OM_PS_GAMES);
    /* every game again: only T-200 is new, the rest already there */
    while (ps.grow) om_ps_key(&ps, K_U);
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.ipicked, 4);
    om_ps_key(&ps, K_A);                                           /* row 0: import */
    run_pending();
    CHECK_INT(iw.ir.kai + iw.ir.rings, 1);
    CHECK_INT(iw.ir.present, 5);
    CHECK(exists("SAVES/T-200/KAI_C.BUP"));
    printf("import page: %d pumps\n", s_pumps);
    /* a skipped save is named by its folder and file, never cut mid-name (hardware 2026-11-27) */
    put_src("SAVES/BRAM/_BACKUP", "ASTRA_SS_01.BUP", "ASTRA_SS_01", 40, 17);
    while (ps.page != OM_PS_GAMES) om_ps_key(&ps, K_B);
    while (ps.grow) om_ps_key(&ps, K_U);
    om_ps_key(&ps, K_A);
    run_pending();
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(iw.ir.skipped, 1);
    CHECK_STR(iw.skip,"\xE2\x80\xA6/_BACKUP/ASTRA_SS_01.BUP");
}
static void import_cancel_page(void)
{
    int k, full, bad = 0, stopped = 0;
    char c[800];
    /* a run that is never stopped: how many pumps */
    wipe();
    lay_sources();
    open_imp();
    om_ps_key(&ps, K_A);
    run_pending();
    om_ps_key(&ps, K_S);
    run_pending();
    full = s_pumps;
    CHECK(full > 6);
    snprintf(c, sizeof c, "cd %s/aether && find . -type f | sort > ../want.txt", root);
    sh(c);
    for (k = 1; k <= full; k++) {                                  /* the user's B at each pump */
        wipe();
        lay_sources();
        open_imp();
        om_ps_key(&ps, K_A);
        run_pending();
        s_pumps = 0;
        s_stop_at = k;
        om_ps_key(&ps, K_S);
        run_pending();
        CHECK_INT(ps.ist, OM_PSI_DONE);
        if (iw.ir.rc != 0 && !iw.ir.canceled) bad++;
        if (iw.ir.canceled) {
            stopped++;
            if (exists("SAVES/IMPORT.TXT") || tree_has("*.IMP")) bad++;      /* whole files only */
            if (iw.ir.rc != OM_PGS_E_CANCEL) bad++;
        }
        /* again, never stopped: it ends where a run that was never stopped ends */
        s_pumps = 0;
        s_stop_at = 0;
        om_ps_key(&ps, K_A);
        om_ps_key(&ps, K_A);
        run_pending();
        om_ps_key(&ps, K_S);
        run_pending();
        if (iw.ir.rc != 0) bad++;
        snprintf(c, sizeof c, "cd %s/aether && find . -type f | sort | cmp -s - ../want.txt", root);
        if (system(c)) bad++;
    }
    printf("import cancel (popup): %d pumps, %d stopped, %d bad\n", full, stopped, bad);
    CHECK(stopped > 0);
    CHECK_INT(bad, 0);
}
static void import_refusals(void)
{
    /* nothing to import: no rows, row 0 and Start do nothing, B back */
    wipe();
    no_sources();
    open_imp();
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(ps.in, 0);
    CHECK_INT(ps.msgk, OM_PSM_NONE);
    CHECK_INT(om_ps_key(&ps, K_S), 0);
    CHECK_INT(om_ps_key(&ps, K_A), 0);
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_BACK);
    /* every game unticked: Start says so */
    wipe();
    lay_sources();
    open_imp();
    om_ps_key(&ps, K_A);
    run_pending();
    while (ps.irow < ps.in) { om_ps_key(&ps, K_D); om_ps_key(&ps, K_A); }
    CHECK_INT(ps.ipicked, 0);
    CHECK_INT(om_ps_key(&ps, K_S), OM_PS_OK);
    CHECK_INT(ps.msgk, OM_PSM_ERR);
    CHECK(!om_ps_pending(&ps));
    /* a save swap unfinished: nothing imported */
    wipe();
    lay_sources();
    touch("SAVES/JOURNAL.TXT");
    open_imp();
    om_ps_key(&ps, K_A);
    run_pending();
    CHECK_INT(om_ps_key(&ps, K_S), OM_PS_OK);
    CHECK_INT(ps.msgk, OM_PSM_ERR);
    CHECK_STR(ps.msg, om_sv_why(OM_SVR_JOURNAL));
    CHECK(!om_ps_pending(&ps));
    CHECK(!exists("SAVES/T-100[U]"));
    no_sources();
}

/* 2026-11-27, Format in the popup: an unformatted Console tab says so; A asks, a move disarms, A twice formats it;
 * the tab then lists it empty. A formatted tab never offers it. */
extern int fake_bram_unformat, fake_bram_formats;
static void format_page(void)
{
    wipe();
    fake_bram_unformat = 1;
    open_("", 0);
    CHECK_INT(ps.tab, OM_SV_CON);
    CHECK_INT(ps.nrow, 0);
    CHECK_INT(ps.list_rc, OM_SVR_NODEV);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);                      /* asks */
    CHECK_INT(ps.msgk, OM_PSM_ASK);
    CHECK(!om_ps_pending(&ps));
    CHECK_INT(om_ps_key(&ps, K_B), OM_PS_BACK);                    /* B disarms, the popup stays */
    CHECK_INT(ps.armed, 0);
    om_ps_key(&ps, K_A);
    om_ps_key(&ps, K_R);                                           /* a move disarms */
    om_ps_key(&ps, K_L);
    CHECK_INT(ps.armed, 0);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);                      /* again: formats, a frame later */
    CHECK_INT(fake_bram_formats, 0);
    run_pending();
    CHECK_INT(fake_bram_formats, 1);
    CHECK_INT(ps.msgk, OM_PSM_OK);
    CHECK_INT(ps.list_rc, 0);
    CHECK_INT(ps.nrow, 0);                                         /* empty */
    CHECK_INT(om_ps_key(&ps, K_A), 0);                             /* formatted now: A offers nothing */
    CHECK_INT(om_ps_key(&ps, K_A), 0);
    CHECK(!om_ps_pending(&ps));
    /* a formatted console with saves: A opens the save's options, never Format */
    wipe();
    bram("SAVE_A", 100, 5);
    open_("", 0);
    CHECK_INT(ps.nrow, 1);
    CHECK_INT(om_ps_key(&ps, K_A), OM_PS_OK);
    CHECK_INT(ps.page, OM_PS_ACT);
    CHECK_INT(fake_bram_formats, 0);
}

/* 2026-11-27: the folders named as the game list names games (match.h over GAMES.DB: the MK- prefix, -50, aliases,
 * the area in "[..]"), the user's real codes (contract/fixtures/folder_names.json); one GAMES.DB cannot name reads by
 * its first save, "DEATHTANK (CD0000001)"; one with no save keeps its code; "_GENERAL" is General saves */
static char fname[64][OM_PS_TITLE];
static void folder_names(void)
{
    om_gamesdb db;
    char out[OM_PS_TITLE];
    uint32_t i;
    int k;
    CHECK_INT(om_gamesdb_open(&db, FN_DB, sizeof FN_DB), OM_OK);
    wipe();
    open_("", 1);
    om_ps_names(&ps, &db, fname);
    for (i = 0; i < FN_NCASES; i++) {
        int named = om_ps_title(&ps, FN_CASES[i].folder, out);
        if (FN_CASES[i].expect && strcmp(out, FN_CASES[i].expect)) printf("folder %s: %s\n", FN_CASES[i].folder, out);
        CHECK_INT(named, FN_CASES[i].expect != NULL);
        CHECK_STR(out, FN_CASES[i].expect ? FN_CASES[i].expect : FN_CASES[i].folder);
    }
    /* on the card: the GAMES page's names */
    put("SAVES/MK-81020", "NIGHTS.BUP", "NIGHTS", 30, 1);
    put("SAVES/CD0000001", "_DEATHTANK_.BUP", "_DEATHTANK_", 30, 2);
    put("SAVES/CD0000001/01", "_DEATHTANK_.BUP", "_DEATHTANK_", 30, 2);
    put("SAVES/_GENERAL", "GEN.BUP", "GEN", 20, 3);
    sh("mkdir -p \"$FAKE_SD_ROOT/aether/SAVES/NAUT02R1\"");
    open_("", 1);
    memset(fname, 1, sizeof fname);                                /* the canvas is not zeroed: no stale mark counts */
    om_ps_names(&ps, &db, fname);
    CHECK_INT(ps.nfold, 4);
    for (k = 0; k < (int)ps.nfold; k++)                            /* not read yet: its code */
        if (!strcmp(om_ps_folder(&ps, (uint16_t)k), "CD0000001")) CHECK_STR(om_ps_folder_name(&ps, (uint16_t)k), "CD0000001");
    CHECK_INT(om_ps_idle(&ps), 1);                                 /* one a frame: CD0000001, then NAUT02R1 */
    CHECK_INT(om_ps_idle(&ps), 1);
    CHECK_INT(om_ps_idle(&ps), 0);
    for (k = 0; k < (int)ps.nfold; k++) {
        const char *f = om_ps_folder(&ps, (uint16_t)k), *n = om_ps_folder_name(&ps, (uint16_t)k);
        if (!strcmp(f, "MK-81020")) CHECK_STR(n, "Nights Into Dreams...");
        else if (!strcmp(f, "CD0000001")) CHECK_STR(n, "DEATHTANK (CD0000001)");
        else if (!strcmp(f, "_GENERAL")) CHECK_STR(n, "General saves");
        else CHECK_STR(n, "NAUT02R1");                            /* nothing in it: its code */
    }
    /* no GAMES.DB: codes, and the saves' names */
    om_ps_names(&ps, NULL, fname);
    while (om_ps_idle(&ps)) ;
    for (k = 0; k < (int)ps.nfold; k++)
        if (!strcmp(om_ps_folder(&ps, (uint16_t)k), "MK-81020")) CHECK_STR(om_ps_folder_name(&ps, (uint16_t)k), "NIGHTS (MK-81020)");
}

int main(void)
{
    om_remap_default(&s_map);
    if (!mkdtemp(root)) { printf("FAIL mkdtemp\n"); return 1; }
    setenv("FAKE_SD_ROOT", root, 1);
    om_pgs_arena_split(&env, (uint8_t *)arena32);
    env.rel = 1;
    fake_addonly = 1;
    fake_nopath = 1;
    {
        static uint32_t d[4];
        wipe();
        memcpy(d, "/aether", 8);
        s_chdir((const char *)d);
    }
    tabs_and_sets();
    options_and_ops();
    delete_last();
    refusals();
    global_view();
    import_page();
    import_cancel_page();
    import_refusals();
    format_page();
    folder_names();
    printf("test_psave: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
