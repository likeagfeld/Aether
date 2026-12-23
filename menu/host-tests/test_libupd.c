/* menu/host-tests/test_libupd.c -- a stale LIBRARY.IDX brought up to date by the console (libupd.h; user report
 * 2026-12-02: a card changed since the Card Manager last indexed it was rescanned at every start-up, as the menu never
 * wrote the index). The REAL om_card_load (card.c, libupd.c, libfix.c, satfs.c, sd.c, sdwrite.c) over fake_satiator.c,
 * on contract/fixtures/scan_tree.json written out as a card, then games added and removed (gen_libupd.py's variants).
 * Gates: the updated LIBRARY.IDX is byte for byte the card builders' index of the changed card (tools/omsat scan +
 * disc sets + the user's titles by path; the Card Manager's ports are pinned to the same goldens), build date 0; only
 * the new root names are listed and read; the next start-up reads it with no scan; a power cut at any write step
 * leaves a whole index (old or new) and the next start-up finishes the job; DiscSets.Assign matches discsets.json;
 * the time of a 1-game add on an 842-game card. BSD-3-Clause. */
#include <dirent.h>
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "card.h"
#include "libfix.h"
#include "libidx.h"
#include "libupd.h"
#include "om_fmt.h"
#include "browse.h"
#include "satiator.h"
#include "sd.h"
#include "sdwrite.h"

typedef struct { const char *path; const char *const *dirs, *const *files; } lu_dir;
typedef struct { const char *path, *product, *area, *device, *title, *cues; } lu_sys;
#include "libupd_cases.inc"

extern uint64_t fake_us;
extern int om_lu_fail_load;
extern uint32_t (*om_lu_now)(void);
extern uint32_t om_lu_deadline;
static uint32_t clock_frames(void) { return 1000u; }
static uint32_t s_ticks, s_late_at;         /* a clock that is late from its s_late_at-th reading on */
static uint32_t clock_ticks(void) { return ++s_ticks >= s_late_at ? 1000u : 0u; }
/* a late start-up that finds nothing changed, as measured before the 8 moved (78895100): GAMES.DB, ART.PAK, LIBRARY.IDX
 * and LIBCHK.BIN read and written; one write */
#define LATE_OPENS  5
#define LATE_WRITES 1
#define LATE_STATS  5
extern int fake_c_stat, fake_paths, fake_c_opendir, fake_c_write, fake_c_open, fake_c_rename, fake_c_unlink, fake_mut_n, fake_mut_cut;
void fake_reboot(void);
/* lib: the console's size (main.c OM_LIBBUF), not a rounder one: the large cases have the room the Saturn has */
static uint8_t gdb[300000], art[140000], lib[208u * 1024u] __attribute__((aligned(4))), vrt[16384];
static om_scan_work work;
static char root[] = "/tmp/omsat_libupd_XXXXXX";
static om_card c;
static uint64_t s_t[8];
static const char *s_step[8];
static int s_nst;

static void st(void *ctx, const char *line)
{
    (void)ctx;
    if (s_nst < 8) { s_t[s_nst] = fake_us; s_step[s_nst++] = line; }
}

static void put(const char *rel, const void *data, uint32_t n)
{
    char p[700];
    FILE *f;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    f = fopen(p, "wb");
    if (n) fwrite(data, 1, n, f);
    fclose(f);
}

static uint8_t *get(const char *rel, uint32_t *n)
{
    char p[700];
    FILE *f;
    uint8_t *b;
    long k;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    if (!(f = fopen(p, "rb"))) { *n = 0; return NULL; }
    fseek(f, 0, SEEK_END); k = ftell(f); fseek(f, 0, SEEK_SET);
    b = malloc((size_t)k + 1);
    *n = (uint32_t)fread(b, 1, (size_t)k, f);
    fclose(f);
    return b;
}

static void rm(const char *rel)
{
    char p[700];
    snprintf(p, sizeof p, "%s/%s", root, rel);
    remove(p);
}

static void rmtree(const char *abs)
{
    DIR *d = opendir(abs);
    struct dirent *e;
    char p[1200];
    struct stat sb;
    if (!d) { remove(abs); return; }
    while ((e = readdir(d)) != NULL) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        snprintf(p, sizeof p, "%s/%s", abs, e->d_name);
        if (!stat(p, &sb) && S_ISDIR(sb.st_mode)) rmtree(p); else remove(p);
    }
    closedir(d);
    rmdir(abs);
}

static void field(uint8_t *b, int off, int n, const char *s)
{
    size_t k = strlen(s);
    memcpy(b + off, s, k < (size_t)n ? k : (size_t)n);
}

static void sysid_file(const char *rel, const lu_sys *s)
{   /* omsat.iphdr.make_system_id's bytes (test_scan.c f_sysid) */
    uint8_t b[2048];
    memset(b, ' ', 0xD0); memset(b + 0xD0, 0, sizeof b - 0xD0);
    field(b, 0, 16, "SEGA SEGASATURN ");
    field(b, 0x20, 10, s->product); field(b, 0x38, 8, s->device);
    field(b, 0x40, 10, s->area); field(b, 0x60, 112, s->title);
    put(rel, b, sizeof b);
}

/* the card (everything but /aether) replaced by a variant: folders, files, IP.BIN headers, cue sheets (a cue's first
 * FILE carries the cue's System ID; a cue the fixture gives no FILE names reads it from "<name>.bin", not an image) */
static void card(const lu_dir *dirs, const lu_sys *sys)
{
    DIR *d = opendir(root);
    struct dirent *e;
    char p[1200], rel[600];
    uint32_t i, k;
    while ((e = readdir(d)) != NULL)
        if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..") && strcmp(e->d_name, "aether")) {
            snprintf(p, sizeof p, "%s/%s", root, e->d_name);
            rmtree(p);
        }
    closedir(d);
    for (i = 0; dirs[i].path; i++) {
        if (dirs[i].path[0]) { snprintf(p, sizeof p, "%s/%s", root, dirs[i].path); mkdir(p, 0755); }
        for (k = 0; dirs[i].files[k]; k++) {
            snprintf(rel, sizeof rel, "%s%s%s", dirs[i].path, dirs[i].path[0] ? "/" : "", dirs[i].files[k]);
            put(rel, "x", 1);
        }
    }
    for (i = 0; sys[i].path; i++) {
        const char *path = sys[i].path;
        size_t n = strlen(path);
        if (n > 4 && !strcmp(path + n - 4, ".cue")) {
            char text[800] = "", track[600], names[400], *t;
            const char *sl = strrchr(path, '/');
            size_t dl = sl ? (size_t)(sl - path) + 1 : 0;
            if (sys[i].cues) {
                strcpy(names, sys[i].cues);
                for (t = strtok(names, "|"); t; t = strtok(NULL, "|")) {
                    strcat(text, "FILE \""); strcat(text, t); strcat(text, "\" BINARY\r\n");
                }
                strcpy(names, sys[i].cues);
                if ((t = strchr(names, '|'))) *t = 0;
                snprintf(track, sizeof track, "%.*s%s", (int)dl, path, names);
            } else {
                snprintf(track, sizeof track, "%.*s.bin", (int)(n - 4), path);
                strcat(text, "FILE \""); strcat(text, track + dl); strcat(text, "\" BINARY\r\n");
            }
            strcat(text, "  TRACK 01 MODE1/2048\r\n");
            put(path, text, (uint32_t)strlen(text));
            sysid_file(track, &sys[i]);
        } else
            sysid_file(path, &sys[i]);
    }
}

static int boot(const om_card_bufs *b);
/* the index's online bucket rows (om_bk_name at the root) and their direct subfolders: listed at every start-up, before
 * the round robin */
static int is_bucket_row(uint32_t i)
{
    const char *p = c.lib.pool + om_be32(c.lib.fold + 8 * i);
    int k;
    for (k = 0; k < OM_BK_COUNT; k++) {
        size_t n = strlen(om_bk_name(k));
        if (!strncmp(p, om_bk_name(k), n) && (!p[n] || (p[n] == '/' && !strchr(p + n + 1, '/')))) return 1;
    }
    return 0;
}
static uint32_t bucket_rows(void)
{
    uint32_t i, n = 0;
    for (i = 1; i < c.lib.nfolders; i++) n += (uint32_t)is_bucket_row(i);
    return n;
}
static int boot(const om_card_bufs *b)
{
    s_nst = 0;
    return om_card_load(&c, b, st, NULL);
}

static int same_file(const char *rel, const uint8_t *want, uint32_t n)
{
    uint32_t k;
    uint8_t *f = get(rel, &k);
    int ok = f && k == n && !memcmp(f, want, n);
    if (f && !ok) {
        uint32_t i;
        for (i = 0; i < k && i < n && f[i] == want[i]; i++) ;
        printf("test_libupd: %s differs: %u B vs %u B, first at %u\n", rel, (unsigned)k, (unsigned)n, (unsigned)i);
    }
    free(f);
    return ok;
}

static int same_file_quiet(const char *rel, const uint8_t *want, uint32_t n)
{
    uint32_t k;
    uint8_t *f = get(rel, &k);
    int ok = f && k == n && !memcmp(f, want, n);
    free(f);
    return ok;
}

static const char *title_of(const char *path)
{
    uint32_t i;
    om_lib_entry e;
    for (i = 0; i < c.lib.count; i++) {
        om_libidx_entry(&c.lib, i, &e);
        if (!strcmp(e.path, path)) return e.title;
    }
    return NULL;
}

static void assign_gate(void)
{
    static om_ds_item it[DS_N];
    static uint16_t fl[DS_N];
    static uint8_t scr[200000];
    uint32_t i, bad = 0;
    for (i = 0; i < DS_N; i++) {
        it[i].path = DS[i].path; it[i].product = DS[i].product;
        it[i].disc = (uint8_t)DS[i].disc; it[i].total = (uint8_t)DS[i].total;
    }
    CHECK_INT(om_ds_assign(it, DS_N, fl, scr, sizeof scr), OM_OK);
    for (i = 0; i < DS_N; i++)
        if ((fl[i] >> 4) != DS[i].set || !!(fl[i] & 4) != (int)DS[i].alt) {
            if (bad++ < 5) printf("test_libupd: discsets case %u (%s): %u/%u vs %u/%u\n", (unsigned)i, DS[i].path,
                                   (unsigned)(fl[i] >> 4), (unsigned)!!(fl[i] & 4), DS[i].set, DS[i].alt);
        }
    CHECK_INT(bad, 0);
    printf("test_libupd: DiscSets.Assign: %u of %u images as discsets.json\n", (unsigned)(DS_N - bad), (unsigned)DS_N);
}

/* the stale case: the Card Manager's index of BASE on the card, then the card changed to v */
static const lu_dir *s_bdirs = BASE_DIRS;              /* the card before the change, its Card Manager index, its */
static const lu_sys *s_bsys = BASE_SYS;                /* USEREDIT.INI ("": none) */
static const uint8_t *s_bcm = BASE_CM;
static uint32_t s_bcmn = sizeof BASE_CM;
static const char *s_ue = "";

static void stale_case(const om_card_bufs *b, const char *name, const lu_dir *dirs, const lu_sys *sys,
                       const uint8_t *want, uint32_t wn, int want_lists, uint32_t want_scanned)
{
    int op0, w0, s0;
    card(s_bdirs, s_bsys);
    if (s_ue[0]) put("aether/USEREDIT.INI", s_ue, (uint32_t)strlen(s_ue)); else rm("aether/USEREDIT.INI");
    put("aether/LIBRARY.IDX", s_bcm, s_bcmn);
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    card(dirs, sys);
    op0 = fake_c_opendir;
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK_INT(om_lu_last.incremental, 1);
    CHECK_INT(om_lu_last.wrote, 1);
    CHECK_INT(fake_c_opendir - op0, want_lists + (int)om_lu_last.checked);   /* the root (fingerprint), each kept
                * folder row once (games added inside), then the new folders only (a row twice: the scan looks, then lists) */
    CHECK_INT(om_lu_last.scanned, want_scanned);
    CHECK(same_file("aether/LIBRARY.IDX", want, wn));       /* the card builders' index of the changed card */
    CHECK(c.lib.count * 32 + 64 <= wn && !memcmp(c.lib.table, want + 64, 32 * c.lib.count));
    printf("test_libupd: %s: +%u names, -%u images, %u kept, %u scanned, %u kept read again, %d folder listings, "
           "%u B written\n", name, (unsigned)om_lu_last.added, (unsigned)om_lu_last.removed, (unsigned)om_lu_last.kept,
           (unsigned)om_lu_last.scanned, (unsigned)om_lu_last.reread, fake_c_opendir - op0, (unsigned)om_lu_last.len);
    op0 = fake_c_opendir; w0 = fake_c_write; s0 = fake_c_open;   /* the next start-up: no scan, nothing written */
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK_INT(fake_c_opendir - op0, 1 + (int)om_lu_last.checked);   /* the root, then each folder row listed once */
    CHECK_INT(om_lu_last.checked, c.lib.nfolders - 1);
    CHECK_INT(fake_c_write - w0, 0);
    CHECK_INT(fake_c_open - s0, 3);                         /* GAMES.DB, ART.PAK, LIBRARY.IDX: no IP.BIN, no cue read */
}

static void sweep(const om_card_bufs *b)
{   /* the power cut at every mutating step of the update's save */
    int k, steps = 0;
    for (k = 1; k < 400; k++) {
        int done, rc;
        uint32_t n;
        uint8_t *f, *g;
        om_libidx li;
        card(ADD_DIRS, ADD_SYS);
        rm("aether/LIBRARY.IDX.NEW");
        fake_reboot();
        put("aether/LIBRARY.IDX", BASE_CM, sizeof BASE_CM);
        fake_mut_n = 0;
        fake_mut_cut = k;
        (void)boot(b);
        done = fake_mut_n < k;
        fake_mut_cut = -1;
        fake_reboot();
        /* a whole index on the card: LIBRARY.IDX (old or new), or only LIBRARY.IDX.NEW, complete */
        f = get("aether/LIBRARY.IDX", &n);
        if (f) CHECK((n == sizeof BASE_CM && !memcmp(f, BASE_CM, n)) || (n == sizeof ADD_CM && !memcmp(f, ADD_CM, n)));
        else {
            g = get("aether/LIBRARY.IDX.NEW", &n);
            CHECK(g && om_libidx_open(&li, g, n) == OM_OK && n == sizeof ADD_CM && !memcmp(g, ADD_CM, n));
            free(g);
        }
        free(f);
        rc = boot(b);                                         /* the next start-up: ends with the new index */
        CHECK_INT(rc, OM_OK);
        CHECK(title_of("Racing/Sega Rally/rally.iso") && !strcmp(title_of("Racing/Sega Rally/rally.iso"), "My Rally"));
        CHECK(same_file("aether/LIBRARY.IDX", ADD_CM, sizeof ADD_CM));
        CHECK_INT(boot(b), OM_OK);
        CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
        steps++;
        if (done) break;
    }
    printf("test_libupd: power cut at each of %d mutating steps of the save: a whole index every time\n", steps - 1);
    CHECK(steps >= 5);                                       /* open .NEW, its write, unlink, rename: a cut at each */
}

#define BIGN 700u
#define BIGC 142u
static void big_card(const om_card_bufs *b)
{   /* 842 games: 700 root folders of one image, a "Collection" of 142; the index the update keeps, then one added */
    static om_lib_entry ent[BIGN + BIGC + 1];
    static uint16_t ord[BIGN + BIGC + 1];
    static om_lib_folder fold[2];
    static char pool[120000], paths[BIGN + BIGC][40];
    static const char *names[BIGN + 4];
    static uint16_t scratch[BIGN + 4];
    static uint8_t idx[200000];
    lu_sys s = { "", "T-0000X", "U", "CD-1/1", "BIG", NULL };
    char p[700];
    om_libw w;
    uint32_t i, n, len;
    uint64_t t0;
    int op0, w0, gaps;
    {   /* nothing but the big card's names at the root */
        DIR *d = opendir(root);
        struct dirent *e;
        while ((e = readdir(d)) != NULL)
            if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..") && strcmp(e->d_name, "aether")) {
                snprintf(p, sizeof p, "%s/%s", root, e->d_name);
                rmtree(p);
            }
        closedir(d);
    }
    om_libw_init(&w, ent, BIGN + BIGC + 1, ord, fold, 2, pool, sizeof pool);
    om_libw_folder(&w, "", 0xFFFF);
    om_libw_folder(&w, "Collection", 0);
    snprintf(p, sizeof p, "%s/Collection", root); mkdir(p, 0755);
    for (i = 0; i < BIGN + BIGC; i++) {
        om_lib_entry e;
        memset(&e, 0, sizeof e);
        if (i < BIGN) {
            snprintf(p, sizeof p, "%s/Game %04u", root, (unsigned)i); mkdir(p, 0755);
            snprintf(paths[i], sizeof paths[i], "Game %04u/game.iso", (unsigned)i);
            names[i] = paths[i];
        } else
            snprintf(paths[i], sizeof paths[i], "Collection/c%03u.iso", (unsigned)(i - BIGN));
        sysid_file(paths[i], &s);
        e.path = paths[i]; e.title = ""; e.disc = e.disc_total = 1; e.area = om_area_flags("U"); e.image_type = 2;
        e.folder = (uint16_t)(i < BIGN ? 0 : 1);
        om_libw_entry(&w, &e);
    }
    {
        static char tops[BIGN + 1][16];
        for (i = 0; i < BIGN; i++) { snprintf(tops[i], sizeof tops[i], "Game %04u", (unsigned)i); names[i] = tops[i]; }
        names[BIGN] = "Collection";
        n = BIGN + 1;
    }
    CHECK_INT(om_libw_finish(&w, 1, om_fingerprint(names, n, scratch), 0, idx, sizeof idx, &len), OM_OK);
    put("aether/LIBRARY.IDX", idx, len);
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK_INT(c.lib.count, BIGN + BIGC);
    /* one game added */
    snprintf(p, sizeof p, "%s/Game %04u", root, BIGN); mkdir(p, 0755);
    snprintf(p, sizeof p, "Game %04u/game.iso", BIGN);
    sysid_file(p, &s);
    op0 = fake_c_opendir; w0 = fake_c_write; t0 = fake_us; gaps = 0;
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK_INT(c.lib.count, BIGN + BIGC + 1);
    CHECK_INT(om_lu_last.scanned, 1);
    CHECK_INT(om_lu_last.added, 1);
    CHECK_INT(fake_c_opendir - op0, 3);                       /* the root, the Collection row, the new folder */
    {
        uint32_t k;
        uint64_t at = t0;
        printf("test_libupd: 1 game added to an 842-game card (%u B index), model clock (a read 296 KB/s, a command "
               "1 ms):\n", (unsigned)om_lu_last.len);
        for (k = 0; k < (uint32_t)s_nst; k++) {
            printf("    %8.1f ms  %s\n", (double)(s_t[k] - at) / 1000.0, k ? s_step[k - 1] : "(start)");
            at = s_t[k];
        }
        printf("    %8.1f ms  %s\n", (double)(fake_us - at) / 1000.0, s_nst ? s_step[s_nst - 1] : "");
        gaps = (fake_c_write - w0) - 1;
        printf("    total %.1f ms model, + %d V-blank gaps between the save's 2 KB writes (sdwrite.h; <= %.0f ms on NTSC)\n",
               (double)(fake_us - t0) / 1000.0, gaps, gaps * 16.683);
    }
    op0 = fake_c_opendir;
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK_INT(fake_c_opendir - op0, 2);                       /* the root, the Collection row */
    /* a game added inside the Collection folder (no root name changes): found by the row's listing, indexed */
    snprintf(p, sizeof p, "Collection/c%03u.iso", (unsigned)BIGC);
    sysid_file(p, &s);
    op0 = fake_c_opendir; w0 = fake_c_write; t0 = fake_us;
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK_INT(c.lib.count, BIGN + BIGC + 2);
    CHECK_INT(om_lu_last.changed, 1);
    printf("test_libupd: 1 game added inside a folder of that card: %.1f ms model, %d folder listings, %u images read\n",
           (double)(fake_us - t0) / 1000.0, fake_c_opendir - op0, (unsigned)om_lu_last.scanned);
    op0 = fake_c_opendir; t0 = fake_us;
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    {
        uint64_t with = fake_us - t0, without;
        om_lu_fail_load = OM_E_CRC;                            /* the same start-up with no folder rows checked */
        t0 = fake_us;
        CHECK_INT(boot(b), OM_OK);
        without = fake_us - t0;
        om_lu_fail_load = 0;
        printf("test_libupd: a start-up with no change on it: card load %.1f ms model, %.1f ms without the check; the "
               "check: the LIBCHK.BIN look and 1 folder row of %u entries, %.1f ms\n", (double)with / 1000.0,
               (double)without / 1000.0, BIGC + 1, (double)(with - without) / 1000.0);
        (void)op0;
    }
}

static void empty_card(void)
{
    static const lu_dir none[] = { { NULL, NULL, NULL } };
    static const lu_sys no[] = { { NULL, NULL, NULL, NULL, NULL, NULL } };
    card(none, no);
    rm("aether/LIBRARY.IDX"); rm("aether/LIBCHK.BIN"); rm("aether/USEREDIT.INI");
}

static void game(const char *rel, const char *product, const char *device)
{   /* the image rel, its folders made */
    char p[1200];
    char *q;
    lu_sys s = { "", NULL, "U", NULL, "GAME", NULL };
    s.product = product; s.device = device;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    for (q = p + strlen(root) + 1; (q = strchr(q, '/')) != NULL; *q++ = '/') { *q = 0; mkdir(p, 0755); }
    sysid_file(rel, &s);
}

/* 2026-12-22: discs sorted into a folder a letter in a bucket: a late start-up lists the bucket and 8 of them, no more;
 * the round robin still reaches every one, and a start-up in time lists every row */
static void letters(const om_card_bufs *b)
{
    char p[100];
    int i, boots, worst = 0;
    empty_card();
    for (i = 0; i < 52; i++) {
        snprintf(p, sizeof p, "Classic Online/%c/Game %d/game.iso", 'A' + i / 2, i);
        game(p, "T-0000X", "CD-1/1");
    }
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib.nfolders, 1 + 1 + 26);
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(om_lu_last.checked, 27);                        /* in time: every row */
    om_lu_now = clock_frames;
    om_lu_deadline = 0;
    CHECK_INT(boot(b), OM_OK);
    printf("test_libupd: 26 letter folders in a bucket: a late start-up lists %u rows\n", (unsigned)om_lu_last.checked);
    CHECK_INT(om_lu_last.checked, 1 + 8 + 1);                 /* the bucket, 8 of its folders, one of the round robin */
    /* the 8 are not the same 8 each time: they go on from where the last late start-up stopped (LIBCHK.BIN's second
     * word), so a game put in any letter's folder, the last one too, is found within 4 late start-ups (26 / 8, rounded
     * up), each of at most the same 10 listings (before: always A to H, and Z waited for the round robin: 18 more) */
    for (i = 25; i >= 0; i--) {
        snprintf(p, sizeof p, "Classic Online/%c/New/game.iso", 'A' + i);
        game(p, "T-0000X", "CD-1/1");
        for (boots = 1; boots <= 4; boots++) {
            CHECK_INT(boot(b), OM_OK);
            CHECK(om_lu_last.checked <= 1 + 8 + 1);
            if (title_of(p)) break;
        }
        if (boots > worst) worst = boots;
        if (boots > 4) printf("test_libupd: the new game in %c is not found in 4 late start-ups\n", 'A' + i);
        CHECK(boots <= 4);
        for (; boots <= 27 && !title_of(p); boots++) CHECK_INT(boot(b), OM_OK);   /* (found, for the next letter) */
    }
    printf("test_libupd: a game added in each letter's folder in turn: found within %d late start-ups\n", worst);
    {   /* a late start-up that finds nothing changed: the listings, and LIBCHK.BIN written once (8 B: the round
         * robin's row and the 8's), as it was before the 8 moved (4 B); nothing else opened, nothing renamed */
        int l0 = fake_c_opendir, r0 = fake_c_open, w0 = fake_c_write, t0 = fake_c_stat, n0 = fake_c_rename, u0 = fake_c_unlink;
        uint32_t n;
        uint8_t *f;
        CHECK_INT(boot(b), OM_OK);
        printf("test_libupd: a late start-up, nothing changed: %d folder listings, %d files opened, %d writes, %d stats, "
               "%d renames, %d unlinks\n", fake_c_opendir - l0, fake_c_open - r0, fake_c_write - w0, fake_c_stat - t0,
               fake_c_rename - n0, fake_c_unlink - u0);
        CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
        CHECK_INT(om_lu_last.wrote, 0);
        CHECK_INT(fake_c_opendir - l0, 1 + 10);               /* the root, then the 10 rows */
        CHECK_INT(fake_c_open - r0, LATE_OPENS);
        CHECK_INT(fake_c_write - w0, LATE_WRITES);
        CHECK_INT(fake_c_stat - t0, LATE_STATS);
        CHECK_INT(fake_c_rename - n0, 0);
        CHECK_INT(fake_c_unlink - u0, 0);
        f = get("aether/LIBCHK.BIN", &n);
        CHECK(f && n == 8);
        free(f);
    }
    /* the clock passes the deadline in the middle: the folders listed in time, then 8 more, and the next start-up goes
     * on after them */
    {
        uint32_t cur[2] = { 0, 0 }, n, first;
        uint8_t *f;
        put("aether/LIBCHK.BIN", cur, 8);
        s_ticks = 0; s_late_at = 6;                           /* the 6th look at the clock is late: A to E in time */
        om_lu_now = clock_ticks;
        om_lu_deadline = 500;
        CHECK_INT(boot(b), OM_OK);
        CHECK_INT(om_lu_last.checked, 1 + 5 + 8 + 1);         /* the bucket, A to E, F to M, one of the round robin */
        f = get("aether/LIBCHK.BIN", &n);
        CHECK(f && n == 8);
        memcpy(cur, f, 8);
        free(f);
        first = 1 + cur[1] % (c.lib.nfolders - 1);
        CHECK_STR(c.lib.pool + om_be32(c.lib.fold + 8 * first), "Classic Online/N");   /* the next 8 begin at N */
        om_lu_now = clock_frames;
        om_lu_deadline = 0;
    }
    /* in time every row is listed whatever the place kept, and the index is the same bytes: games added in three
     * letters' folders with the 8's place in the middle, and with no LIBCHK.BIN */
    {
        uint32_t cur[2] = { 0, 14 }, wn, k;
        uint8_t *before;
        static const char *const add[] = { "Classic Online/B/In time/game.iso", "Classic Online/Q/In time/game.iso",
                                           "Classic Online/Y/In time/game.iso" };
        om_lu_now = NULL;
        for (k = 0; k < 3; k++) game(add[k], "T-0000X", "CD-1/1");
        rm("aether/LIBCHK.BIN");
        before = get("aether/LIBRARY.IDX", &wn);
        CHECK_INT(boot(b), OM_OK);
        CHECK_INT(om_lu_last.checked, 27);
        CHECK_INT(om_lu_last.changed, 3);
        CHECK_INT(om_lu_last.wrote, 1);
        {
            uint32_t gn;
            uint8_t *got = get("aether/LIBRARY.IDX", &gn);
            put("aether/LIBRARY.IDX", before, wn);              /* the same change again, the place kept at 14 */
            put("aether/LIBCHK.BIN", cur, 8);
            CHECK_INT(boot(b), OM_OK);
            CHECK_INT(om_lu_last.checked, 27);
            CHECK_INT(om_lu_last.changed, 3);
            CHECK(same_file("aether/LIBRARY.IDX", got, gn));
            CHECK(same_file("aether/LIBCHK.BIN", (const uint8_t *)cur, 8));   /* in time: not written */
            free(got);
        }
        free(before);
    }
    om_lu_now = NULL;
    rm("aether/LIBCHK.BIN");
}

/* 2026-12-22: USEREDIT.INI is on the card and does not read at an update (games added, the index kept): the user's sets
 * are not known, so the new list is shown and LIBRARY.IDX is left as it is (saved, it would have the new games with no
 * sets and keys of the user's, and the next start-up would take that index as right); the start-up that reads it saves */
static void update_no_useredit(const om_card_bufs *b)
{
    char p[700];
    snprintf(p, sizeof p, "%s/aether/USEREDIT.INI", root);
    card(U1_DIRS, U1_SYS);
    put("aether/USEREDIT.INI", U1_UE, (uint32_t)strlen(U1_UE));
    put("aether/LIBRARY.IDX", U1_CM, sizeof U1_CM);
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    card(U2_DIRS, U2_SYS);
    rm("aether/USEREDIT.INI");
    mkdir(p, 0755);                                           /* a folder of that name: there, and no file to read */
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(om_lu_last.fallback, 0);                        /* the update, not a whole scan */
    CHECK_INT(om_lu_last.scanned, 2);                         /* the new games are in the list shown */
    CHECK_INT(om_lu_last.wrote, 0);
    CHECK(same_file("aether/LIBRARY.IDX", U1_CM, sizeof U1_CM));
    rmdir(p);
    put("aether/USEREDIT.INI", U1_UE, (uint32_t)strlen(U1_UE));
    CHECK_INT(boot(b), OM_OK);                                /* it reads again: the index with the user's sets, saved */
    CHECK_INT(om_lu_last.wrote, 1);
    CHECK(same_file("aether/LIBRARY.IDX", U2_CM, sizeof U2_CM));
    rm("aether/USEREDIT.INI");
    printf("test_libupd: an update with USEREDIT.INI unreadable: shown, not saved; saved once it reads\n");
}

static const char *s_extra;                 /* one more titled game for set_titles, as a card builder could list it */
static void set_titles(const char *const *path, const char *const *title, uint32_t n, uint32_t cap)
{   /* the index on the card, with these titles (the Card Manager's) */
    static om_lib_entry ent[2048];
    static uint16_t ord[2048];
    static om_lib_folder fold[1024];
    static char pool[300000];
    static uint8_t idx[300000];
    om_libw w;
    uint32_t i, k, len;
    CHECK(c.lib.fingerprint == c.card_fp);
    om_libw_init(&w, ent, 2048, ord, fold, 1024, pool, sizeof pool);
    for (i = 0; i < c.lib.nfolders; i++) { om_lib_folder f; om_libidx_folder(&c.lib, i, &f); om_libw_folder(&w, f.path, f.parent); }
    for (i = 0; i < c.lib.count; i++) {
        om_lib_entry e;
        om_libidx_entry(&c.lib, i, &e);
        for (k = 0; k < n; k++) if (!strcmp(e.path, path[k])) { e.title = title[k]; e.flags |= OM_LIB_TITLE; }
        CHECK_INT(om_libw_entry(&w, &e), OM_OK);
    }
    if (s_extra) {
        om_lib_entry e;
        memset(&e, 0, sizeof e);
        e.path = s_extra; e.title = "My Deep One"; e.flags = OM_LIB_TITLE; e.image_type = 2; e.disc = e.disc_total = 1;
        CHECK_INT(om_libw_entry(&w, &e), OM_OK);
    }
    CHECK_INT(om_libw_finish(&w, 1, c.card_fp, 0, idx, cap, &len), OM_OK);
    put("aether/LIBRARY.IDX", idx, len);
}

static void many(const char *dir, const char *tag, int n)
{   /* n games of one folder each in dir, with long names */
    char p[200];
    int i;
    for (i = 0; i < n; i++) {
        snprintf(p, sizeof p, "%s%s%s %03d a rather long game name/%s %03d a rather long game name.iso", dir, *dir ? "/" : "",
                 tag, i, tag, i);
        game(p, "T-0000X", "CD-1/1");
    }
}

static int s_lists, s_reads, s_stats;
static void start(const om_card_bufs *b, const char *what, int k)
{   /* one start-up and what it costs */
    int l0 = fake_c_opendir, r0 = fake_c_open, t0 = fake_c_stat;
    uint64_t u0 = fake_us;
    CHECK_INT(boot(b), OM_OK);
    s_lists = fake_c_opendir - l0; s_reads = fake_c_open - r0; s_stats = fake_c_stat - t0;
    printf("test_libupd: %s, start-up %d: %d folder listings, %d files opened, %d stats, %.1f s model, source %d, saved %d, "
           "%u games\n", what, k, s_lists, s_reads, s_stats, (double)(fake_us - u0) / 1e6, c.lib_source, om_lu_last.wrote,
           (unsigned)c.lib.count);
}
static void quick(const om_card_bufs *b, const char *what, int k)
{   /* a start-up with nothing left to do */
    start(b, what, k);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK_INT(s_lists, 1 + (int)om_lu_last.checked);
    CHECK_INT(s_reads, 3);                                    /* GAMES.DB, ART.PAK, LIBRARY.IDX */
    CHECK_INT(om_lu_last.wrote, 0);
}

static void rmdir_rel(const char *rel) { char p[700]; snprintf(p, sizeof p, "%s/%s", root, rel); rmtree(p); }

static const char *const T_PATH[] = { "Keep/Alpha.iso", "Duo (Disc 1)/d.iso" }, *const T_TITLE[] = { "My Alpha", "Duo Remix" };
static uint16_t flags_of(const char *path)
{
    uint32_t i;
    om_lib_entry e;
    for (i = 0; i < c.lib.count; i++) { om_libidx_entry(&c.lib, i, &e); if (!strcmp(e.path, path)) return e.flags; }
    return 0;
}

static void whole_base(const om_card_bufs *b)
{   /* titles, IP.BIN's disc set, the user's own set; then 480 games gone and 480 others copied on by hand */
    static const char ue[] = "[DISCSETS]\nKeep/Alpha.iso=1 Pair\nKeep/Beta.iso=2 Pair\n";
    empty_card();
    game("Keep/Alpha.iso", "T-0001X", "CD-1/1");
    game("Keep/Beta.iso", "T-0002X", "CD-1/1");
    game("Duo (Disc 1)/d.iso", "T-0003X", "CD-1/2");
    game("Duo (Disc 2)/d.iso", "T-0003X", "CD-2/2");
    many("Was", "Old", 480);
    put("aether/USEREDIT.INI", ue, sizeof ue - 1);
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib.count, 484);
    set_titles(T_PATH, T_TITLE, 2, 300000);
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK_STR(title_of(T_PATH[0]), T_TITLE[0]);
    rmdir_rel("Was");
    many("All", "New", 480);
}

/* 2026-12-22: the update cannot take in the change (FALLBACK) and the whole card is scanned: saved too, with every title
 * and disc set, so the next start-up is quick (before: "user data" in the old index kept it from being saved, and every
 * start-up scanned it all again; any card with a two-disc game has some) */
static void whole_scan(const om_card_bufs *b)
{
    om_card_bufs small = *b;
    uint8_t *want, *favs;
    uint32_t wn, fn;
    char sum[3][41];
    static const char fav[] = "Keep/Alpha.iso\n";
    small.lib_cap = 90000;                                    /* no room for the old index and the new games' together */
    put("aether/FAVS.TXT", fav, sizeof fav - 1);
    whole_base(b);
    start(b, "480 games replaced, room enough", 1);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK_INT(om_lu_last.fallback, 0);
    want = get("aether/LIBRARY.IDX", &wn);
    whole_base(b);
    start(&small, "480 games replaced, whole scan", 1);
    CHECK_INT(om_lu_last.fallback, 1);
    CHECK_INT(om_lu_last.wrote, 1);
    CHECK_INT(c.lib.count, 484);
    CHECK_STR(title_of(T_PATH[0]), T_TITLE[0]);
    CHECK_STR(title_of(T_PATH[1]), T_TITLE[1]);
    CHECK(flags_of("Keep/Alpha.iso") >> 4 && flags_of("Keep/Alpha.iso") >> 4 == flags_of("Keep/Beta.iso") >> 4);
    CHECK(flags_of("Duo (Disc 1)/d.iso") >> 4 && flags_of("Duo (Disc 1)/d.iso") >> 4 == flags_of("Duo (Disc 2)/d.iso") >> 4);
    CHECK(same_file("aether/LIBRARY.IDX", want, wn));         /* byte for byte the update's */
    quick(&small, "480 games replaced, whole scan", 2);
    CHECK_STR(title_of(T_PATH[0]), T_TITLE[0]);
    favs = get("aether/FAVS.TXT", &fn);
    CHECK(favs && fn == sizeof fav - 1 && !memcmp(favs, fav, fn));
    free(favs);

    /* a game the old index knows does not read this time: its set would be lost, so nothing is saved and it is said */
    whole_base(b);
    favs = get("aether/LIBRARY.IDX", &fn);
    put("Duo (Disc 2)/d.iso", "x", 1);
    start(&small, "whole scan, a game that does not read", 1);
    CHECK_INT(om_lu_last.wrote, 0);
    CHECK(same_file("aether/LIBRARY.IDX", favs, fn));         /* the titles are still on the card */
    CHECK_STR(title_of(T_PATH[0]), T_TITLE[0]);               /* and shown */
    om_card_summary(&c, sum);
    CHECK_STR(sum[2], "NOT SAVED, UNREAD: Duo (Disc 2)/d.iso");   /* the game to look at, by name */
    game("Duo (Disc 2)/d.iso", "T-0003X", "CD-2/2");
    start(&small, "whole scan, the game reads again", 2);
    CHECK_INT(om_lu_last.wrote, 1);
    CHECK(same_file("aether/LIBRARY.IDX", want, wn));
    free(favs);

    /* USEREDIT.INI does not read: the user's sets are not known, nothing saved */
    whole_base(b);
    favs = get("aether/LIBRARY.IDX", &fn);
    rm("aether/USEREDIT.INI");
    { char p[700]; snprintf(p, sizeof p, "%s/aether/USEREDIT.INI", root); mkdir(p, 0755); }
    start(&small, "whole scan, USEREDIT.INI does not read", 1);
    CHECK_INT(om_lu_last.wrote, 0);
    CHECK(same_file("aether/LIBRARY.IDX", favs, fn));
    om_card_summary(&c, sum);
    CHECK_STR(sum[2], "NOT SAVED, UNREAD: aether/USEREDIT.INI");
    {   /* the line is 40 columns: a longer path shows its end (the image's name); a folder that did not list has no
         * name kept, so the line is the general one */
        om_card u;
        memset(&u, 0, sizeof u);
        u.lib_source = OM_LIB_SCAN_UNREAD;
        u.unread = "Classic Online/USA/Daytona USA CCE (USA)/Daytona USA CCE (USA).cue";
        om_card_summary(&u, sum);
        CHECK_STR(sum[2], "NOT SAVED, UNREAD: ..a USA CCE (USA).cue");
        CHECK_INT((int)strlen(sum[2]), 40);
        u.unread = "A Folder Name/gam.iso";                   /* 21 characters: whole */
        om_card_summary(&u, sum);
        CHECK_STR(sum[2], "NOT SAVED, UNREAD: A Folder Name/gam.iso");
        u.unread = NULL;
        om_card_summary(&u, sum);
        CHECK_STR(sum[2], "SCAN NOT SAVED: SOME FILES DID NOT READ");
    }
    free(favs);
    { char p[700]; snprintf(p, sizeof p, "%s/aether/USEREDIT.INI", root); rmdir(p); }

    /* a titled game in a folder too deep for the scan: it would be lost, nothing saved */
    whole_base(b);
    game("Deep/2/3/4/5/6/7/8/9/a.iso", "T-0000X", "CD-1/1");
    game("Deep/2/3/4/5/6/7/8/9/b.iso", "T-0000X", "CD-1/1");
    s_extra = "Deep/2/3/4/5/6/7/8/9/a.iso";
    set_titles(T_PATH, T_TITLE, 2, 300000);
    s_extra = NULL;
    favs = get("aether/LIBRARY.IDX", &fn);
    start(&small, "whole scan, a titled game too deep for it", 1);
    CHECK_INT(om_lu_last.fallback, 1);
    CHECK(c.scan.skipped_folders == 1);
    CHECK_INT(om_lu_last.wrote, 0);
    CHECK(same_file("aether/LIBRARY.IDX", favs, fn));
    om_card_summary(&c, sum);
    CHECK_STR(sum[2], "SCAN NOT SAVED: SAVE THIS CARD ON THE PC");
    free(favs);
    /* the same folder with no title in it: nothing to lose, saved */
    whole_base(b);
    game("Deep/2/3/4/5/6/7/8/9/a.iso", "T-0000X", "CD-1/1");
    game("Deep/2/3/4/5/6/7/8/9/b.iso", "T-0000X", "CD-1/1");
    start(&small, "whole scan, a folder too deep for it", 1);
    CHECK_INT(om_lu_last.fallback, 1);
    CHECK_INT(om_lu_last.wrote, 1);
    quick(&small, "whole scan, a folder too deep for it", 2);

    /* more titles than the room for them: nothing saved, the player told what to do */
    {
        static char tp[480][90], tt[480][160];
        static const char *pp[480], *pt[480];
        om_card_bufs mid = *b;
        int i;
        whole_base(b);
        rmdir_rel("All");
        many("Was", "Old", 480);
        CHECK_INT(boot(b), OM_OK);
        for (i = 0; i < 480; i++) {
            snprintf(tp[i], sizeof tp[i], "Was/Old %03d a rather long game name/Old %03d a rather long game name.iso", i, i);
            memset(tt[i], 'T', 150); tt[i][150] = 0;
            pp[i] = tp[i]; pt[i] = tt[i];
        }
        set_titles(pp, pt, 480, 300000);
        favs = get("aether/LIBRARY.IDX", &fn);
        mid.lib_cap = fn + 1000;
        many("All", "New", 480);
        start(&mid, "whole scan, 72,000 B of titles", 1);
        CHECK_INT(om_lu_last.fallback, 1);
        CHECK_INT(om_lu_last.wrote, 0);
        CHECK(same_file("aether/LIBRARY.IDX", favs, fn));
        om_card_summary(&c, sum);
        CHECK_STR(sum[2], "SCAN NOT SAVED: SAVE THIS CARD ON THE PC");
        free(favs);
    }
    rm("aether/FAVS.TXT");
    rm("aether/USEREDIT.INI");
    free(want);
}

static void root700(const om_card_bufs *b)
{   /* a root of 700 names: more than a scan's listing holds (512), so such a card can only be updated */
    static const char *const tp[] = { "Game 0001/g.iso" }, *const tt[] = { "My First" };
    char p[60];
    int i;
    empty_card();
    for (i = 0; i < 700; i++) {
        if (i == 480) CHECK_INT(boot(b), OM_OK);
        snprintf(p, sizeof p, "Game %04d/g.iso", i);
        game(p, "T-0000X", "CD-1/1");
    }
    game("Imports/a.iso", "T-0000X", "CD-1/1");
    game("Imports/b.iso", "T-0000X", "CD-1/1");
    CHECK_INT(boot(b), OM_OK);
    CHECK_INT(c.lib.count, 702);
    set_titles(tp, tt, 1, 300000);
    quick(b, "a card of 700 root folders", 0);
}

/* 2026-12-22: many games copied on by hand at once, on a card whose root a whole scan cannot hold: taken in, saved, and the
 * next start-up quick (before: "stale", the new games not shown, the same work again at every start-up) */
static void many_added(const om_card_bufs *b)
{
    root700(b);
    many("", "Added", 600);                                   /* in the root: more new names than one listing holds */
    start(b, "600 folders added to a root of 700", 1);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK_INT(om_lu_last.wrote, 1);
    CHECK_INT(om_lu_last.scanned, 600);
    CHECK_INT(c.lib.count, 1302);
    CHECK_STR(title_of("Game 0001/g.iso"), "My First");
    quick(b, "600 folders added to a root of 700", 2);
    CHECK_STR(title_of("Game 0001/g.iso"), "My First");

    root700(b);
    many("Shelf", "Added", 480);                              /* in one new folder: a large index of its own */
    start(b, "a new folder of 480 games", 1);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK_INT(c.lib.count, 1182);
    CHECK_STR(title_of("Game 0001/g.iso"), "My First");
    quick(b, "a new folder of 480 games", 2);

    root700(b);
    many("Imports", "Added", 470);                            /* in a folder the index has: no root name changes */
    start(b, "470 games added in a folder", 1);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK_INT(c.lib.count, 1172);
    CHECK_STR(title_of("Game 0001/g.iso"), "My First");
    quick(b, "470 games added in a folder", 2);
}

int main(void)
{
    om_card_bufs b = { gdb, sizeof gdb, art, sizeof art, lib, sizeof lib, &work, vrt, sizeof vrt };
    uint32_t n;
    uint8_t *f;
    char sum[3][41];
    int op0;
    assign_gate();
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    {
        char p[700];
        snprintf(p, sizeof p, "%s/aether", root); mkdir(p, 0755);
    }
    f = th_load(FIX("tiny.games.db"), &n); put("aether/GAMES.DB", f, n); free(f);
    f = th_load(FIX("tiny.art.pak"), &n); put("aether/ART.PAK", f, n); free(f);

    /* games added (a 2-disc set, a game folder, a loose root image), removed (a folder, a loose image), both */
    stale_case(&b, "added", ADD_DIRS, ADD_SYS, ADD_CM, sizeof ADD_CM, 4, 4);
    CHECK_STR(title_of("Racing/Sega Rally/rally.iso"), "My Rally");     /* a kept game's rename, untouched */
    CHECK_STR(title_of("RPG/Grandia/disc2.cue"), "Grandia Remix");
    stale_case(&b, "removed", REM_DIRS, REM_SYS, REM_CM, sizeof REM_CM, 1, 0);
    stale_case(&b, "both", BOTH_DIRS, BOTH_SYS, BOTH_CM, sizeof BOTH_CM, 4, 4);
    /* disc sets (DiscSets.Resolve, the Card Manager's rule): a new disc joins its game's other disc, already on the
     * card -- the kept images of that disc count are read again, so the set is formed as the Card Manager forms it */
    s_bdirs = J1_DIRS; s_bsys = J1_SYS; s_bcm = J1_CM; s_bcmn = sizeof J1_CM;
    stale_case(&b, "a disc joins its game", J2_DIRS, J2_SYS, J2_CM, sizeof J2_CM, 2, 1);
    {
        uint32_t i, sets = 0;
        om_lib_entry e;
        for (i = 0; i < c.lib.count; i++) {
            om_libidx_entry(&c.lib, i, &e);
            if (strstr(e.path, "Lunar (Disc")) { CHECK((e.flags >> 4) != 0); sets |= e.flags >> 4; }
        }
        CHECK(sets != 0);
    }
    /* the user's own sets and keys (USEREDIT.INI [DISCSETS], [MATCH]): a pair of single discs, a disc split off, a set
     * of one (none), a hand-picked key for a new game; the kept user-set images read again for their own disc numbers */
    s_bdirs = U1_DIRS; s_bsys = U1_SYS; s_bcm = U1_CM; s_bcmn = sizeof U1_CM; s_ue = U1_UE;
    stale_case(&b, "user sets", U2_DIRS, U2_SYS, U2_CM, sizeof U2_CM, 3, 2);
    /* no index: the whole card scanned, the user's sets and keys applied: the Card Manager's index (no titles) */
    put("aether/USEREDIT.INI", U2_UE, (uint32_t)strlen(U2_UE));
    rm("aether/LIBRARY.IDX");
    CHECK_INT(boot(&b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_SCAN_MISSING);
    CHECK(same_file("aether/LIBRARY.IDX", U2_SCAN, sizeof U2_SCAN));
    card(J2_DIRS, J2_SYS);
    rm("aether/USEREDIT.INI");
    rm("aether/LIBRARY.IDX");
    CHECK_INT(boot(&b), OM_OK);
    CHECK(same_file("aether/LIBRARY.IDX", J2_SCAN, sizeof J2_SCAN));
    s_bdirs = BASE_DIRS; s_bsys = BASE_SYS; s_bcm = BASE_CM; s_bcmn = sizeof BASE_CM; s_ue = "";
    rm("aether/USEREDIT.INI");

    /* 2026-12-03: games added and removed INSIDE folders the index lists (no root name changes, so the fingerprint
     * stays): each folder row is listed at start-up; the changed ones (a nested online bucket, Homebrew, Racing) are
     * scanned again, the index made as the Card Manager makes it, renames inside them kept */
    card(N1_DIRS, N1_SYS);
    put("aether/LIBRARY.IDX", N1_CM, sizeof N1_CM);
    CHECK_INT(boot(&b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK_INT(om_lu_last.changed, 0);
    card(N2_DIRS, N2_SYS);
    op0 = fake_c_opendir;
    CHECK_INT(boot(&b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK_INT(om_lu_last.changed, 3);                         /* Classic Online/USA, Homebrew, Racing */
    CHECK(same_file("aether/LIBRARY.IDX", N2_CM, sizeof N2_CM));
    CHECK_STR(title_of("Classic Online/USA/Duke Nukem 3D/duke.iso"), "Duke Classic");   /* renamed, its folder rescanned */
    CHECK_STR(title_of("Homebrew/a.iso"), "Alpha");
    CHECK_STR(title_of("RPG/Grandia/disc1.cue"), "Grandia Remix");                     /* an unchanged folder's */
    CHECK(title_of("Racing/Sega Rally/rally.iso") == NULL);                            /* removed */
    CHECK(title_of("Classic Online/USA/Daytona CCE/d.iso") != NULL && title_of("Homebrew/c.iso") != NULL);
    printf("test_libupd: inside folders: %u rows listed, %u changed, %u images scanned again, %d folder listings\n",
           (unsigned)om_lu_last.checked, (unsigned)om_lu_last.changed, (unsigned)om_lu_last.scanned,
           fake_c_opendir - op0);
    {
        int w1 = fake_c_write, o1 = fake_c_open;
        CHECK_INT(boot(&b), OM_OK);                           /* the next start-up: listed, the same, nothing written */
        CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
        CHECK_INT(om_lu_last.changed, 0);
        CHECK_INT(fake_c_write - w1, 0);
        CHECK_INT(fake_c_open - o1, 3);                       /* GAMES.DB, ART.PAK, LIBRARY.IDX: no IP.BIN read */
    }
    /* LIBUPD.BIN not loaded on an index that fits the card: the index as it is, no "stale" line */
    om_lu_fail_load = OM_E_CRC;
    CHECK_INT(boot(&b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK(same_file("aether/LIBRARY.IDX", N2_CM, sizeof N2_CM));
    om_card_summary(&c, sum);
    CHECK(strstr(sum[2], "LIBRARY.IDX: ") == sum[2]);
    om_lu_fail_load = 0;
    /* the clock: past the deadline, one row a start-up, the next one's place kept in LIBCHK.BIN; every row is listed in
     * turn, so all three changes are found within as many start-ups as the card has rows */
    {
        int boots = 0, rows;
        put("aether/LIBRARY.IDX", N1_CM, sizeof N1_CM);
        rm("aether/LIBCHK.BIN");
        om_lu_now = clock_frames;
        om_lu_deadline = 0;
        CHECK_INT(boot(&b), OM_OK);
        rows = (int)c.lib.nfolders - 1;
        for (boots = 1; boots < 3 * rows; boots++) {
            CHECK_INT(om_lu_last.checked, 1 + bucket_rows());     /* the buckets and their subfolders, then one row */
            CHECK_INT(om_lu_last.cut, 1);
            if (same_file_quiet("aether/LIBRARY.IDX", N2_CM, sizeof N2_CM)) break;
            CHECK_INT(boot(&b), OM_OK);
        }
        CHECK(same_file("aether/LIBRARY.IDX", N2_CM, sizeof N2_CM));
        CHECK(boots <= rows + 3);
        {
            uint32_t n;
            uint8_t *f = get("aether/LIBCHK.BIN", &n);
            CHECK(f && n == 8);                               /* the round robin's next row, the buckets' subfolders' */
            free(f);
        }
        printf("test_libupd: one row a start-up (the clock past the deadline): the 3 changes indexed after %d start-ups "
               "(%d rows)\n", boots, rows);
        om_lu_now = NULL;
        rm("aether/LIBCHK.BIN");
    }
    /* 2026-12-10 (the AETHER card): a disc added to /AetherOnlineGames (SBLINK) waited for the round robin to reach
     * that row: past the deadline, one row a start-up, ~32 start-ups on the user's 37 rows, and Aether Online could not
     * load it meanwhile ("the Saturn cannot load it"). The online buckets' rows are listed at every start-up, first, the
     * deadline or not; the round robin goes on as before (its cursor moves one row) */
    {
        uint32_t i, fb = 0, cur[2] = { 0, 0 }, n, nx;
        uint8_t *f;
        card(O1_DIRS, O1_SYS);
        put("aether/LIBRARY.IDX", O1_CM, sizeof O1_CM);
        rm("aether/LIBCHK.BIN");
        CHECK_INT(boot(&b), OM_OK);
        CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
        for (i = 1; i < c.lib.nfolders; i++)
            if (!strcmp(c.lib.pool + om_be32(c.lib.fold + 8 * i), "AetherOnlineGames")) fb = i;
        CHECK(fb != 0);
        card(O2_DIRS, O2_SYS);                                /* SBLINK added to the bucket */
        cur[0] = fb;                                          /* the round robin's next row: the one after the bucket */
        put("aether/LIBCHK.BIN", cur, 4);
        om_lu_now = clock_frames;
        om_lu_deadline = 0;
        CHECK_INT(boot(&b), OM_OK);                           /* a late start-up */
        CHECK(same_file("aether/LIBRARY.IDX", O2_CM, sizeof O2_CM));   /* RED before: one round-robin row only */
        CHECK_INT(bucket_rows(), 4);                          /* AetherOnlineGames, Classic Online, its Japan and USA */
        CHECK_INT(om_lu_last.checked, 4 + 1);                 /* the buckets, then one row of the round robin */
        nx = 0;                                               /* the round robin skips the buckets it checked first */
        while (is_bucket_row(1 + (fb + nx) % (c.lib.nfolders - 1))) nx++;
        f = get("aether/LIBCHK.BIN", &n);
        CHECK(f && n == 8 && f[0] == (uint8_t)((fb + nx + 1) % (c.lib.nfolders - 1)));   /* the cursor moved one row */
        free(f);
        om_lu_now = NULL;
        rm("aether/LIBCHK.BIN");
    }
    /* 2026-12-18: a disc added by hand to a subfolder of a bucket (Classic Online/USA) is found by a late start-up too, not
     * when the round robin reaches that row */
    {
        uint32_t i, fu = 0, cur[2] = { 0, 0 };
        uint64_t t0;
        card(O1_DIRS, O1_SYS);
        put("aether/LIBRARY.IDX", O1_CM, sizeof O1_CM);
        rm("aether/LIBCHK.BIN");
        CHECK_INT(boot(&b), OM_OK);
        for (i = 1; i < c.lib.nfolders; i++)
            if (!strcmp(c.lib.pool + om_be32(c.lib.fold + 8 * i), "Classic Online/USA")) fu = i;
        CHECK(fu != 0);
        om_lu_now = clock_frames;
        om_lu_deadline = 0;
        cur[0] = fu;                                          /* the round robin has just passed it */
        put("aether/LIBCHK.BIN", cur, 4);
        t0 = fake_us;
        CHECK_INT(boot(&b), OM_OK);                           /* a late start-up with no change: what it costs */
        printf("test_libupd: a late start-up, no change: %u rows listed (%u of them buckets and their subfolders), card load "
               "%.1f ms model\n", (unsigned)om_lu_last.checked, (unsigned)bucket_rows(), (double)(fake_us - t0) / 1000.0);
        card(O3_DIRS, O3_SYS);
        put("aether/LIBCHK.BIN", cur, 4);
        CHECK_INT(boot(&b), OM_OK);
        CHECK(same_file("aether/LIBRARY.IDX", O3_CM, sizeof O3_CM));
        om_lu_now = NULL;
        t0 = fake_us;
        CHECK_INT(boot(&b), OM_OK);                           /* in time: every row listed once, as before */
        CHECK_INT(om_lu_last.checked, c.lib.nfolders - 1);
        printf("test_libupd: a start-up in time, no change: %u rows listed, card load %.1f ms model\n",
               (unsigned)om_lu_last.checked, (double)(fake_us - t0) / 1000.0);
        rm("aether/LIBCHK.BIN");
    }
    /* the update's status line */
    card(BASE_DIRS, BASE_SYS);
    put("aether/LIBRARY.IDX", BASE_CM, sizeof BASE_CM);
    card(ADD_DIRS, ADD_SYS);
    CHECK_INT(boot(&b), OM_OK);
    om_card_summary(&c, sum);
    CHECK_STR(sum[2], "INDEX UPDATED: 13 games, 15 folders");

    /* no index at all: the whole card scanned, the card builders' index written (no titles: none to keep) */
    rm("aether/LIBRARY.IDX");
    CHECK_INT(boot(&b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_SCAN_MISSING);
    CHECK(same_file("aether/LIBRARY.IDX", ADD_SCAN, sizeof ADD_SCAN));
    op0 = fake_c_opendir;
    CHECK_INT(boot(&b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK_INT(fake_c_opendir - op0, 1 + (int)om_lu_last.checked);

    /* no GAMES.DB this start-up: the list is shown, never saved (keys would be lost) */
    card(BASE_DIRS, BASE_SYS);
    put("aether/LIBRARY.IDX", BASE_CM, sizeof BASE_CM);
    card(ADD_DIRS, ADD_SYS);
    f = get("aether/GAMES.DB", &n);
    put("aether/GAMES.DB", "OMSATGDBgarbage", 15);
    CHECK_INT(boot(&b), OM_OK);
    CHECK(c.db_rc != OM_OK);
    CHECK_INT(om_lu_last.wrote, 0);
    CHECK(same_file("aether/LIBRARY.IDX", BASE_CM, sizeof BASE_CM));
    put("aether/GAMES.DB", f, n); free(f);

    /* LIBUPD.BIN cannot be loaded (missing, another build's, a read error): the stale index lists the card as it is,
     * no scan, nothing written, named in the status line; the next start-up that can load it updates the index */
    card(BASE_DIRS, BASE_SYS);
    put("aether/LIBRARY.IDX", BASE_CM, sizeof BASE_CM);
    card(ADD_DIRS, ADD_SYS);
    om_lu_fail_load = OM_E_CRC;
    op0 = fake_c_opendir;
    CHECK_INT(boot(&b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_IDX_KEPT);
    CHECK_INT(c.lib.count, 9);
    CHECK_INT(fake_c_opendir - op0, 1);
    CHECK_STR(title_of("Racing/Sega Rally/rally.iso"), "My Rally");
    CHECK(same_file("aether/LIBRARY.IDX", BASE_CM, sizeof BASE_CM));
    om_card_summary(&c, sum);
    CHECK_STR(sum[2], "STALE LIBRARY.IDX, UPDATE FAILED rc -6");
    rm("aether/LIBRARY.IDX");                                 /* no index at all and no LIBUPD.BIN: nothing to list */
    CHECK_INT(boot(&b), OM_E_CRC);
    put("aether/LIBRARY.IDX", BASE_CM, sizeof BASE_CM);
    om_lu_fail_load = 0;
    CHECK_INT(boot(&b), OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_UPDATED);
    CHECK(same_file("aether/LIBRARY.IDX", ADD_CM, sizeof ADD_CM));

    sweep(&b);
    big_card(&b);
    letters(&b);
    update_no_useredit(&b);
    whole_scan(&b);
    many_added(&b);
    return th_done("test_libupd");
}
