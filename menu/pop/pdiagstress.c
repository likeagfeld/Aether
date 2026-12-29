/* menu/pop/pdiagstress.c -- the diagnostics' SD stress page, on the H2 test disc only (sbuild.py --sdtest). Runs on
 * request (A, then A again), writes only /aether/SDTEST/ and deletes it afterwards. BSD-3-Clause. */
#ifdef OMSAT_SDTEST
#include "pdiag.h"
#include <string.h>
#include "sgl.h"
#include "audio.h"
#include "om_fmt.h"
#include "sd.h"
#include "satiator.h"
#include "sdwrite.h"
#include "text.h"
#include "uitext.h"
#include "vdp2theme.h"

#define STRESS_DIR "/aether/SDTEST"
#define STRESS_WRITES   500u

uint8_t g_stress_armed;
static struct {
    uint8_t ran;
    uint32_t t2[3][4];               /* per gap condition: done, failed, timed out, V-blanks */
    int x2048, xrep, xren, clean;    /* exact 2048: 0 OK, > 0 the first differing offset + 1, < 0 an rc */
    uint32_t odd[3];                 /* odd-length reads: data errors, round-up pad bytes, guard damage */
    uint32_t max_us, mean_us, frc_ms, wall_ms;
} s_stress;

static void gap_one(void) { om_sd_gap(); }                 /* main.c's: one V-blank by the hook's count */
static void gap_two(void) { om_sd_gap(); om_sd_gap(); }

static char *stress_path(char *b, const char *leaf)
{
    strcpy(b, STRESS_DIR "/");
    return strcat(b, leaf);
}

static void fill(uint8_t *b, uint32_t n, uint32_t seed)
{
    uint32_t i;
    for (i = 0; i < n; i++) b[i] = (uint8_t)(i * 13u + seed * 7u + 1u);
}

typedef struct { uint32_t left, i; } pattern;
static int32_t pattern_src(void *ctx, uint8_t *dst, uint32_t cap)
{   /* the timing file's bytes, generated (no 32 KB buffer) */
    pattern *todo = (pattern *)ctx;
    uint32_t n = todo->left < cap ? todo->left : cap, k;
    for (k = 0; k < n; k++) dst[k] = (uint8_t)(todo->i++ * 13u + 1u);
    todo->left -= n;
    return (int32_t)n;
}

static void cat_number(char *line, const char *label, uint32_t n)
{
    char number[12];
    strcat(line, label);
    strcat(line, om_itoa(number, (int)n));
}

static void draw_writes_line(int gap, int y)
{
    char line[64];                   /* room for every field at 10 digits (61 B) */
    strcpy(line, "T2 GAP");
    line[6] = (char)('0' + gap); line[7] = 0;
    cat_number(line, " ", s_stress.t2[gap][0]);
    cat_number(line, "/500 F", s_stress.t2[gap][1]);
    cat_number(line, " T", s_stress.t2[gap][2]);
    cat_number(line, " VBL ", s_stress.t2[gap][3]);
    om_text_put(0, y, line, 40);
}

static int first_difference(const uint8_t *a, const uint8_t *b, uint32_t n)
{   /* -1 when equal, else the first differing offset */
    uint32_t i;
    for (i = 0; i < n; i++) if (a[i] != b[i]) return (int)i;
    return -1;
}

static const char *const k_leaf[] = { "T3.BIN", "T6.BIN", "TM.BIN", "R.INI", "R.INI.NEW", "R2.BIN" };

static void stress_clean(char *name, char *leaf, uint32_t n)
{   /* the first n of: T2_0..9, the six leaves, then the folder (FatFs refuses a non-empty one); absent is fine */
    uint32_t i;
    int rc;
    for (i = 0; i < n; i++) {
        if (i < 10) { strcpy(leaf, "T2_0.BIN"); leaf[3] = (char)('0' + i); stress_path(name, leaf); }
        else if (i < 16) stress_path(name, k_leaf[i - 10]);
        else strcpy(name, STRESS_DIR);
        rc = s_unlink(om_sd_path(name));
        if (rc < 0 && rc != -FR_NO_FILE && !s_stress.clean) s_stress.clean = om_sd_err(rc);
    }
}

void stress_run(uint8_t *work)
{   /* w: >= 8 KB of the card work area -- scratch2k at 0, data at 2 KB, read-back at 4 KB */
    static const char *const *const leaves = k_leaf;
    static const uint8_t k_len[6] = { 1, 2, 3, 5, 6, 7 };
    static const om_sdw_gap_fn k_gap[3] = { 0, gap_one, gap_two };
    uint8_t *scratch = work, *data = work + 2048, *back = work + 4096;
    char name[40], leaf[12];          /* "T2_0.BIN" + NUL = 9 B */
    uint32_t gap, i, len, from;
    int rc, fd;
    om_sdw_stats stats;
    memset(&s_stress, 0, sizeof s_stress);
    g_stress_armed = 0;
    s_stress.ran = 1;
    om_text_put(0, 5, "RUNNING (MUSIC STOPPING FIRST)", 40);
    for (i = 0; i < 600 && !om_audio_music_faded(); i++) slSynch();   /* the ring starves once sd_quiet closed it */
    s_mkdir(om_sd_path(STRESS_DIR));                                   /* FR_EXIST is fine */
    for (gap = 0; gap < 3; gap++) { /* test 2: 500 x 1,000 B per gap condition */
        from = om_v2_hwstat()->vbl;
        draw_writes_line((int)gap, 7 + (int)gap); /* on entry: a hang in writes 0-8 reads 0/500 */
        for (i = 0; i < STRESS_WRITES; i++) {
            strcpy(leaf, "T2_0.BIN");
            leaf[3] = (char)('0' + i % 10u);
            fill(data, 1000, i + gap * STRESS_WRITES);
            /* no slSynch in this loop: with GAP0 there is no wait between the writes */
            if (k_gap[gap]) k_gap[gap]();
            rc = om_sdw_write_file(stress_path(name, leaf), data, 1000, 1, scratch, k_gap[gap], 0);
            s_stress.t2[gap][rc == 0 ? 0 : rc == OM_SD_TIMEOUT ? 2 : 1]++;
            if (i % 10u == 9u || i + 1 == STRESS_WRITES) {
                s_stress.t2[gap][3] = om_v2_hwstat()->vbl - from;
                draw_writes_line((int)gap, 7 + (int)gap);
            }
        }
    }
    stress_clean(name, leaf, 10);                                         /* test 2's files go before the rest */
    /* test 3: one raw s_write of exactly 2,048 B (not the helper), read back, diffed */
    fill(data, 2048, 0x5A);
    rc = s_open(om_sd_path(stress_path(name, leaves[0])), FA_WRITE | FA_CREATE_ALWAYS);
    if ((fd = rc) >= 0) {
        rc = s_write(fd, data, 2048);
        if (rc == 2048) rc = s_sync(fd);
        s_close(fd);
    }
    rc = rc < 0 ? om_sd_err(rc) : 0;                                  /* a short write shows as a diff below */
    if (!rc && (rc = om_sdw_read_file(name, back, 4096, &len)) == 0)
        rc = len != 2048 ? OM_E_SHORT : first_difference(back, data, 2048) + 1;
    s_stress.x2048 = rc;
    /* the write-then-replace twice (LFN ".INI.NEW" included), then a rename onto an existing name */
    fill(data, 2048, 3);
    rc = om_sdw_replace(stress_path(name, leaves[3]), data, 2048, scratch, gap_one, 0);
    fill(data, 2048, 4);
    if (!rc) rc = om_sdw_replace(name, data, 2048, scratch, gap_one, 0);
    if (!rc && (rc = om_sdw_read_file(name, back, 4096, &len)) == 0)
        rc = len != 2048 || first_difference(back, data, 2048) >= 0 ? OM_E_CRC : 0;
    s_stress.xrep = rc;
    om_sdw_write_file(stress_path(name, leaves[5]), data, 16, 0, scratch, gap_one, 0);
    {
        char other[40];
        rc = s_rename(name, stress_path(other, leaves[3]));               /* expected: refused (-FR_EXIST) */
        s_stress.xren = rc < 0 ? om_sd_err(rc) : 0;
    }
    /* timing: 32 KB through the helper, no gap, each 2 KB chunk bracketed (FRT); the V-blank count over the same run
     * is the bracket's positive control (a chunk longer than one FRC period would read short) */
    {
        pattern pattern_left = { 16u * OM_SDW_CHUNK, 0 };
        memset(&stats, 0, sizeof stats);
        om_sdw_set_timer(om_ut_frc, om_ut_frc_us);
        from = om_v2_hwstat()->vbl;
        om_sdw_write_src(stress_path(name, leaves[2]), pattern_src, &pattern_left, 0, scratch, 0, &stats);
        s_stress.wall_ms = (om_v2_hwstat()->vbl - from) * 16683u / 1000u;
        om_sdw_set_timer(0, 0);
        s_stress.max_us = stats.max_us;
        s_stress.mean_us = stats.chunks ? stats.sum_us / stats.chunks : 0;
        s_stress.frc_ms = stats.sum_us / 1000u;
    }
    /* test 6, last, as an odd-length read could upset the transfer state: odd lengths at offsets 0..3, 16 guard bytes
     * each side. libsatiator moves whole words: up to 3 bytes past the length change (PAD); GUARD counts more */
    stress_clean(name, leaf, 16);                                         /* everything so far, before test 6 */
    fill(data, 64, 6);
    if (om_sdw_write_file(stress_path(name, leaves[1]), data, 64, 1, scratch, gap_one, 0) == 0
        && (fd = s_open(om_sd_path(name), FA_READ | FA_OPEN_EXISTING)) >= 0) {
        for (i = 0; i < 24; i++) {
            uint32_t n = k_len[i % 6], at = i / 6, k, rounded = (n + 3u) & ~3u;
            memset(back, 0xEE, 48);
            if (s_seek(fd, (int)at, C_SEEK_SET) < 0 || s_read(fd, back + 16, (int)n) != (int)n) {
                s_stress.odd[0]++;
                continue;
            }
            for (k = 0; k < 48; k++) {
                if (k >= 16 && k < 16 + n) s_stress.odd[0] += back[k] != data[at + k - 16];
                else if (k >= 16 + n && k < 16 + rounded) s_stress.odd[1] += back[k] != 0xEE;
                else s_stress.odd[2] += back[k] != 0xEE;
            }
        }
        s_close(fd);
    } else
        s_stress.odd[0] = 24;
    stress_clean(name, leaf, 17);
}

void draw_stress_page(void)
{
    char line[64];                   /* the ODD READ line reaches 56 B at 10 digits */
    int c;
    om_text_clear();
    diag_banner(3);
    diag_put(3, "SD STRESS: WRITES /aether/SDTEST/");
    om_text_put(0, 5, !g_stress_armed ? "A: ARM THE TEST" : "A AGAIN TO START (ABOUT 1 MIN)", 40);
    if (!s_stress.ran) return;
    for (c = 0; c < 3; c++) draw_writes_line(c, 7 + c);
    strcpy(line, "EXACT 2048: ");
    if (!s_stress.x2048) strcat(line, "OK");
    else if (s_stress.x2048 > 0) cat_number(line, "DIFF AT ", (uint32_t)(s_stress.x2048 - 1));
    else cat_number(line, "RC -", (uint32_t)-s_stress.x2048);
    om_text_put(0, 11, line, 40);
    strcpy(line, "REPLACE ");
    if (s_stress.xrep) cat_number(line, "RC -", (uint32_t)-s_stress.xrep); else strcat(line, "OK");
    if (s_stress.xren)
        cat_number(line, " RENAME-OVER -", (uint32_t)-s_stress.xren); else strcat(line, " RENAME-OVER 0!");
    om_text_put(0, 12, line, 40);
    strcpy(line, "ODD READ DATA");
    cat_number(line, " ", s_stress.odd[0]);
    cat_number(line, " PAD ", s_stress.odd[1]);
    cat_number(line, " GUARD ", s_stress.odd[2]);
    om_text_put(0, 13, line, 40);
    strcpy(line, "2KB CHUNK US");
    cat_number(line, " MAX ", s_stress.max_us);
    cat_number(line, " MEAN ", s_stress.mean_us);
    om_text_put(0, 14, line, 40);
    strcpy(line, "FRC SUM");
    cat_number(line, " ", s_stress.frc_ms);
    cat_number(line, " MS WALL ", s_stress.wall_ms);
    strcat(line, " MS");
    om_text_put(0, 15, line, 40);
    strcpy(line, "CLEANUP ");
    if (s_stress.clean) cat_number(line, "RC -", (uint32_t)-s_stress.clean); else strcat(line, "OK");
    cat_number(line, " GAP LATE ", om_sd_gap_late);                         /* 0 expected */
    om_text_put(0, 16, line, 40);
}
#endif
