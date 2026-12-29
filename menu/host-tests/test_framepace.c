/* menu/host-tests/test_framepace.c -- the loading screen's orbiting light must move every V-blank (user, 2026-12-02:
 * "the orbiting-logo animations must be smooth and never stutter"), and the start-up must not get slower for it.
 * The REAL om_card_load (card.c, satfs.c, sd.c) and the rest of the start-up (test_bootgaps.c's run2: the folder tree,
 * SETTINGS/FAVS/RECENT, the sort contexts, the first list) run over a fake card on fake_satiator.c's virtual clock (a
 * read at 296 KB/s, any other command 1 ms: a model; the CPU work costs nothing on it). Every chance to draw (om_yield,
 * main.c's step lines and scan progress) asks a pacer whether to draw; a frame costs its build (COST_US) and then waits
 * in slSynch for the next V-blank (ST-238-R1 slSynch). Measured per policy -- the old rule (interstitial.c until
 * 2026-12-02: draw once 9 ms have passed or a V-blank was missed) and framepace.h's -- the frame-gap histogram (V-blanks
 * held, i.e. with no new frame) and the start-up's total time on the model clock. Two cards: an indexed one (as
 * test_bootgaps: 703 root names, 842 games) and one with no LIBRARY.IDX, scanned (the boot scan).
 * Gate: with framepace.h at most 1 % of frames late (held V-blanks; the pacer predicts the next stretch from the
 * longest so far in the frame, so a longer one can still make a frame late) and fewer than before, and the total time no
 * longer than before. The old rule holds over 1 % of frames that the work could have avoided (one whose preceding frame
 * had no stretch longer than a frame minus the build): RED, the gate can fire. Limits: a model clock, not hardware (on
 * the card a path command walks the ~700-name root, 50-180 ms, and is one stretch nothing here can split); the build cost is Mednafen's (2026-12-02,
 * fake build, --sd-hw card: median 3.6 ms before the orbit/comet rewrite, 2.3 ms after). BSD-3-Clause. */
#include <sys/stat.h>
#include "th.h"
#include "browse.h"
#include "card.h"
#include "framepace.h"
#include "libidx.h"
#include "libsort.h"
#include "persist.h"
#include "plist.h"
#include "satfs.h"
#include "sd.h"
#include "sdwrite.h"
#include "tree.h"
#include "yield.h"

#define NROOT  703u
#define NGAMES 842u
#define NFOLD  63u
#define NSCAN  240u          /* the scanned card's game folders (each a .cue and its .bin) */
#define PERIOD OM_FPACE_NTSC_US
#define COST_BEFORE 3600u    /* the frame build, Mednafen median (fake build, 2026-12-02): before */
#define COST_AFTER  2300u    /* ... and after the orbit/comet rewrite (median 2.27 ms) */

extern uint64_t fake_us;
static uint8_t gdb[300000], art[140000], lib[220000], vrt[16384];
static om_scan_work work;
static om_lib_entry ent[NGAMES];
static uint16_t order[NGAMES];
static om_lib_folder fold[NFOLD + 1];
static char pool[200000], paths[NGAMES][80], fnames[NFOLD + 1][24], root_idx[] = "/tmp/omsat_fpace_XXXXXX",
            root_scan[] = "/tmp/omsat_fpscan_XXXXXX";
static uint8_t idx[200000];
static uint8_t stage[0x1F000] __attribute__((aligned(4)));

/* --- the model: a V-blank every PERIOD us from s_t0; a frame is its build, then slSynch to the next V-blank ------- */
enum { OLD, NEW };
typedef struct {
    uint32_t frames, held, avoidable, hist[8];
    uint64_t total;
} stats;
static int s_pol;
static uint32_t s_cost;
static uint64_t s_t0, s_ret, s_prev, s_long;
static om_fpace s_fp;
static stats *s_st;
static uint32_t s_prog_vb;

static uint64_t vb(uint64_t t) { return (t - s_t0) / PERIOD; }

static void draw(void)
{
    uint64_t call = fake_us + s_cost, held = vb(call) - vb(s_ret);
    s_st->frames++;
    s_st->hist[held < 7 ? held : 7]++;
    s_st->held += (uint32_t)held;
    if (held && s_long + s_cost + OM_FPACE_MARGIN_US < PERIOD)   /* no stretch that could not fit: avoidable */
        s_st->avoidable += (uint32_t)held;
    if (s_pol == NEW) om_fpace_drawn(&s_fp, s_cost);
    fake_us = s_t0 + (vb(call) + 1) * PERIOD;                     /* slSynch returns at the next V-blank */
    s_ret = s_prev = fake_us;
    s_long = 0;
}

static void chance(void)
{
    uint64_t since = fake_us - s_ret, late = vb(fake_us) - vb(s_ret);
    int due;
    if (fake_us - s_prev > s_long) s_long = fake_us - s_prev;
    s_prev = fake_us;
    if (s_pol == OLD)
        due = late || since >= 9000u;
    else
        due = om_fpace_due(&s_fp, (uint32_t)(since < 0xFFFFFFFFu ? since : 0xFFFFFFFFu), (uint32_t)late, PERIOD);
    if (due) draw();
}
static void yield(void) { chance(); }
static void st(void *ctx, const char *line) { (void)ctx; (void)line; chance(); }
static void prog(void *ctx, uint32_t dirs, uint32_t images)
{   /* main.c scan_progress: a chance every 4th V-blank at most */
    (void)ctx; (void)dirs; (void)images;
    if (vb(fake_us) - s_prog_vb < 4u) return;
    s_prog_vb = (uint32_t)vb(fake_us);
    chance();
}

static void put(const char *root, const char *rel, const void *d, uint32_t n)
{
    char p[512];
    FILE *f;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    f = fopen(p, "wb");
    if (n) fwrite(d, 1, n, f);
    fclose(f);
}

/* the start-up after om_card_load (test_bootgaps.c run2: main.c's and liststart.c's order) */
typedef struct {
    om_tree tree;
    om_persist ps;
    om_sortctx sort;
    om_browse b;
    uint32_t act[80];
} boot2;
static boot2 r2;

static void boot(const char *root, int pol, uint32_t cost, int scan, int lhook, stats *out)
{
    om_card c;
    om_card_bufs b = { gdb, sizeof gdb, art, sizeof art, lib, sizeof lib, &work, vrt, sizeof vrt };
    uint32_t len = 0;
    char p[600];
    memset(out, 0, sizeof *out);
    if (scan) {                                                   /* every boot scans: no index, no last scan's */
        snprintf(p, sizeof p, "%s/aether/LIBRARY.IDX", root); remove(p);
        snprintf(p, sizeof p, "%s/aether/LIBSCAN.IDX", root); remove(p);
    }
    setenv("FAKE_SD_ROOT", root, 1);
    s_pol = pol;
    s_cost = cost;
    s_st = out;
    memset(&s_fp, 0, sizeof s_fp);
    s_t0 = s_ret = s_prev = fake_us;
    s_long = 0;
    s_prog_vb = 0;
    om_yield_fn = yield;
    om_yield_draw_fn = lhook ? yield : 0;                         /* interstitial.c sets it from the fade-in (after) */
    om_satfs_set_progress(prog);
    CHECK_INT(om_card_load(&c, &b, st, NULL), OM_OK);
    CHECK_INT(c.lib_source, scan ? OM_LIB_SCAN_MISSING : OM_LIB_FROM_IDX);
    CHECK(c.lib.count >= (scan ? NSCAN : NGAMES));
    memset(&r2, 0, sizeof r2);
    CHECK_INT(om_tree_build(&r2.tree, &c.lib), OM_OK);
    chance();
    om_persist_load(&r2.ps, &c.lib, r2.b.scratch, r2.b.tmp, stage, sizeof stage);
    (void)om_sdw_read_head(OM_PATH_ACTIVE, (uint8_t *)r2.act, sizeof r2.act, &len);
    chance();
    om_sortctx_build(&r2.sort, &c.lib, NULL);
    om_browse_init(&r2.b, &r2.tree, &c.lib, &r2.sort, NULL, &r2.ps.favs, &r2.ps.recent);
    om_browse_set(&r2.b, OM_SORT_AZ, OM_FILTER_ANY, 0);
    draw();                                                       /* the hand-over's frame */
    om_yield_fn = om_yield_draw_fn = 0;
    om_satfs_set_progress(NULL);
    out->total = fake_us - s_t0;
}

static void report(const char *card, const char *pol, uint32_t cost, const stats *s)
{
    printf("test_framepace: %s, %s rule, build %u us: %u frames, %u V-blanks held (%u avoidable), total %.1f ms; "
           "held per frame {0:%u 1:%u 2:%u 3:%u 4+:%u}\n", card, pol, (unsigned)cost, (unsigned)s->frames,
           (unsigned)s->held, (unsigned)s->avoidable, (double)s->total / 1000.0, (unsigned)s->hist[0],
           (unsigned)s->hist[1], (unsigned)s->hist[2], (unsigned)s->hist[3],
           (unsigned)(s->hist[4] + s->hist[5] + s->hist[6] + s->hist[7]));
}

static void make_idx_card(const char *root)
{
    static uint8_t junk[168014];
    om_libw w;
    uint32_t i, fp, ilen = 0, nfav = 0;
    char p[600], favs[2048];
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(p, sizeof p, "%s/aether", root); mkdir(p, 0755);
    for (i = 0; i < NROOT; i++) {
        snprintf(p, sizeof p, "%s/Synthetic Game Title %04u (USA) [!]", root, (unsigned)i);
        mkdir(p, 0755);
    }
    memset(junk, 0x5A, sizeof junk);
    put(root, "aether/GAMES.DB", junk, sizeof junk);
    om_put32(junk + 0x10, 64u); om_put32(junk + 0x14, 571u * 48u);
    put(root, "aether/ART.PAK", junk, 64u + 571u * 48u);
    CHECK_INT(om_satfs_root_fp(&work, &fp), OM_OK);
    om_libw_init(&w, ent, NGAMES, order, fold, NFOLD + 1, pool, sizeof pool);
    CHECK_INT(om_libw_folder(&w, "", 0xFFFF), 0);
    for (i = 1; i <= NFOLD; i++) {
        snprintf(fnames[i], sizeof fnames[i], "Folder %02u", (unsigned)i);
        CHECK_INT(om_libw_folder(&w, fnames[i], 0), (int)i);
    }
    favs[0] = 0;
    for (i = 0; i < NGAMES; i++) {
        om_lib_entry e;
        memset(&e, 0, sizeof e);
        snprintf(paths[i], sizeof paths[i], "Synthetic Game Title %04u (USA) [!]/Synthetic Game Title %04u.cue",
                 (unsigned)(i % NROOT), (unsigned)i);
        e.path = paths[i]; e.title = ""; e.image_type = 1; e.disc = e.disc_total = 1;
        e.folder = (uint16_t)(i % 4 ? 0 : 1 + (i / 4) % NFOLD);
        CHECK_INT(om_libw_entry(&w, &e), OM_OK);
        if (i % 97 == 5 && nfav < 8) { strcat(favs, paths[i]); strcat(favs, "\n"); nfav++; }
    }
    CHECK_INT(om_libw_finish(&w, 1, fp, 0, idx, sizeof idx, &ilen), OM_OK);
    put(root, "aether/LIBRARY.IDX", idx, ilen);
    put(root, "aether/SETTINGS.INI", "theme=saturn\nclock=24\n", 22);
    put(root, "aether/FAVS.TXT", favs, (uint32_t)strlen(favs));
    put(root, "aether/RECENT.TXT", favs, (uint32_t)strlen(favs));
}

static void make_scan_card(const char *root)
{   /* NSCAN game folders at the root, each a .cue naming its .bin, the .bin's first sector a System ID */
    static uint8_t junk[168014];
    uint8_t b[2048];
    char p[600], rel[300], cue[300];
    uint32_t i;
    snprintf(p, sizeof p, "%s/aether", root); mkdir(p, 0755);
    memset(junk, 0x5A, sizeof junk);
    put(root, "aether/GAMES.DB", junk, sizeof junk);
    put(root, "aether/SETTINGS.INI", "theme=saturn\nclock=24\n", 22);
    for (i = 0; i < NSCAN; i++) {
        snprintf(p, sizeof p, "%s/Scanned Game %04u (USA)", root, (unsigned)i);
        mkdir(p, 0755);
        snprintf(cue, sizeof cue, "FILE \"Scanned Game %04u.bin\" BINARY\r\n  TRACK 01 MODE1/2048\r\n", (unsigned)i);
        snprintf(rel, sizeof rel, "Scanned Game %04u (USA)/Scanned Game %04u.cue", (unsigned)i, (unsigned)i);
        put(root, rel, cue, (uint32_t)strlen(cue));
        memset(b, ' ', 0xD0); memset(b + 0xD0, 0, sizeof b - 0xD0);
        memcpy(b, "SEGA SEGASATURN ", 16);
        snprintf((char *)b + 0x20, 11, "T-%05uG", (unsigned)i);
        b[0x20 + strlen((char *)b + 0x20)] = ' ';
        memcpy(b + 0x38, "V1.000  ", 8);
        memcpy(b + 0x40, "U         ", 10);
        memcpy(b + 0x60, "SCANNED GAME", 12);
        snprintf(rel, sizeof rel, "Scanned Game %04u (USA)/Scanned Game %04u.bin", (unsigned)i, (unsigned)i);
        put(root, rel, b, sizeof b);
    }
}

/* before: the old rule and the old scene's build (Mednafen median 3.6 ms); after: framepace.h and the rewritten scene's
 * build (COST_AFTER, Mednafen median). The same-cost runs are printed for the record, not gated. */
static void gate(const char *card, const char *root, int scan)
{
    stats b, a, x;
    boot(root, OLD, COST_BEFORE, scan, 0, &b);
    boot(root, NEW, COST_AFTER, scan, 1, &a);
    boot(root, OLD, COST_AFTER, scan, 1, &x);
    report(card, "before: old 9 ms", COST_BEFORE, &b);
    report(card, "after: framepace", COST_AFTER, &a);
    report(card, "(old 9 ms, new build)", COST_AFTER, &x);
    CHECK(b.avoidable * 100u > b.frames);                           /* RED: the old rule holds over 1 % it need not */
    CHECK(a.held * 100u <= a.frames);                               /* at most 1 % of frames late (a heuristic: a */
    CHECK(a.held < b.held);                                         /* stretch longer than any yet this frame) */
    CHECK(a.total <= b.total);                                      /* the start-up is not slower */
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);                            /* lines out before any crash */
    CHECK(mkdtemp(root_idx) != NULL);
    CHECK(mkdtemp(root_scan) != NULL);
    make_idx_card(root_idx);
    make_scan_card(root_scan);
    printf("test_framepace: symptom: the orbiting light on the loading screen moves in double steps (every other "
           "V-blank held) while the library loads\n");
    gate("indexed card (703 root names, 842 games)", root_idx, 0);
    gate("scanned card (240 game folders, no LIBRARY.IDX)", root_scan, 1);
    return th_done("test_framepace");
}
