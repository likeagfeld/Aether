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

#define SCRATCH(work) (work)                            /* sdwrite.h's, 2 KB */
#define DATA(work)    ((work) + 2048)
#define BACK(work)    ((work) + 4096)                   /* what was written, read back: 4 KB */
#define PATH_CAP 40u

enum { WRITES_DONE, WRITES_FAILED, WRITES_TIMED_OUT, WRITES_VBLANKS, WRITES_N };
uint8_t g_stress_armed;
static struct {
    uint8_t ran;
    uint32_t writes[3][WRITES_N];                       /* for a gap of 0, 1 and 2 V-blanks */
    int exact;                                          /* 0, > 0 the first differing offset + 1, < 0 an rc */
    int replace_rc, rename_over_rc, clean_rc;
    uint32_t odd_wrong, odd_pad, odd_guard;             /* bytes: wrong, past the length, past the last word */
    uint32_t max_us, mean_us, frc_ms, wall_ms;
} s_stress;

static void gap_one(void) { om_sd_gap(); }
static void gap_two(void) { om_sd_gap(); om_sd_gap(); }

/* --- its files --- */
enum { FILE_WRITES = 0, FILE_EXACT = 10, FILE_ODD, FILE_TIMED, FILE_REPLACED, FILE_REPLACED_NEW,
       FILE_RENAMED, FILE_FOLDER, FILE_COUNT };

static const char *stress_path(char path[PATH_CAP], uint32_t file)
{
    static const char *const k_name[] = { "T3.BIN", "T6.BIN", "TM.BIN", "R.INI", "R.INI.NEW", "R2.BIN" };
    strcpy(path, STRESS_DIR);
    if (file == FILE_FOLDER) return path;
    strcat(path, "/");
    if (file >= FILE_EXACT) return strcat(path, k_name[file - FILE_EXACT]);
    strcat(path, "T2_0.BIN");
    path[sizeof STRESS_DIR + 3] = (char)('0' + file);
    return path;
}

static void stress_clean(uint32_t n)
{   /* the first n: an absent one is fine, and the folder goes last (FatFs refuses a non-empty one) */
    char path[PATH_CAP];
    uint32_t file;
    int rc;
    for (file = 0; file < n; file++) {
        rc = s_unlink(om_sd_path(stress_path(path, file)));
        if (rc < 0 && rc != -FR_NO_FILE && !s_stress.clean_rc) s_stress.clean_rc = om_sd_err(rc);
    }
}

static void fill(uint8_t *b, uint32_t n, uint32_t seed)
{
    uint32_t i;
    for (i = 0; i < n; i++) b[i] = (uint8_t)(i * 13u + seed * 7u + 1u);
}

static int first_difference(const uint8_t *a, const uint8_t *b, uint32_t n)
{   /* -1: equal */
    uint32_t i;
    for (i = 0; i < n; i++) if (a[i] != b[i]) return (int)i;
    return -1;
}

/* --- the tests --- */
static void draw_writes_line(int gap)
{
    const uint32_t *writes = s_stress.writes[gap];
    char line[64] = "";
    diag_add(line, "T2 GAP", gap);
    diag_add(line, " ", (int)writes[WRITES_DONE]);
    diag_add(line, "/500 F", (int)writes[WRITES_FAILED]);
    diag_add(line, " T", (int)writes[WRITES_TIMED_OUT]);
    diag_add(line, " VBL ", (int)writes[WRITES_VBLANKS]);
    om_text_put(0, 7 + gap, line, 40);
}

static void test_writes(uint8_t *work, int gap)
{   /* 1,000 bytes a write. No slSynch: with no gap there is no wait between them */
    static const om_sdw_gap_fn k_gap[3] = { 0, gap_one, gap_two };
    uint32_t *writes = s_stress.writes[gap], from = om_v2_hwstat()->vbl, i;
    char path[PATH_CAP];
    draw_writes_line(gap);
    for (i = 0; i < STRESS_WRITES; i++) {
        int rc;
        fill(DATA(work), 1000, i + (uint32_t)gap * STRESS_WRITES);
        if (k_gap[gap]) k_gap[gap]();
        rc = om_sdw_write_file(stress_path(path, FILE_WRITES + i % 10u), DATA(work), 1000, 1, SCRATCH(work),
                               k_gap[gap], 0);
        writes[rc == 0 ? WRITES_DONE : rc == OM_SD_TIMEOUT ? WRITES_TIMED_OUT : WRITES_FAILED]++;
        if (i % 10u == 9u) {
            writes[WRITES_VBLANKS] = om_v2_hwstat()->vbl - from;
            draw_writes_line(gap);
        }
    }
}

static void test_exact(uint8_t *work)
{   /* one raw s_write of 2,048 bytes; a short write shows as a difference */
    char path[PATH_CAP];
    uint32_t len;
    int rc, fd;
    fill(DATA(work), 2048, 0x5A);
    rc = fd = s_open(om_sd_path(stress_path(path, FILE_EXACT)), FA_WRITE | FA_CREATE_ALWAYS);
    if (fd >= 0) {
        rc = s_write(fd, DATA(work), 2048);
        if (rc == 2048) rc = s_sync(fd);
        s_close(fd);
    }
    rc = rc < 0 ? om_sd_err(rc) : 0;
    if (!rc && (rc = om_sdw_read_file(path, BACK(work), 4096, &len)) == 0)
        rc = len != 2048 ? OM_E_SHORT : first_difference(BACK(work), DATA(work), 2048) + 1;
    s_stress.exact = rc;
}

static void test_replace(uint8_t *work)
{   /* twice, then a rename onto the name that is there, which is to be refused */
    char path[PATH_CAP], other[PATH_CAP];
    uint32_t len;
    int rc;
    fill(DATA(work), 2048, 3);
    rc = om_sdw_replace(stress_path(path, FILE_REPLACED), DATA(work), 2048, SCRATCH(work), gap_one, 0);
    fill(DATA(work), 2048, 4);
    if (!rc) rc = om_sdw_replace(path, DATA(work), 2048, SCRATCH(work), gap_one, 0);
    if (!rc && (rc = om_sdw_read_file(path, BACK(work), 4096, &len)) == 0)
        rc = len != 2048 || first_difference(BACK(work), DATA(work), 2048) >= 0 ? OM_E_CRC : 0;
    s_stress.replace_rc = rc;
    om_sdw_write_file(stress_path(path, FILE_RENAMED), DATA(work), 16, 0, SCRATCH(work), gap_one, 0);
    rc = s_rename(path, stress_path(other, FILE_REPLACED));
    s_stress.rename_over_rc = rc < 0 ? om_sd_err(rc) : 0;
}

typedef struct { uint32_t left, i; } pattern;
static int32_t pattern_src(void *ctx, uint8_t *dst, uint32_t cap)
{   /* the timed file's bytes, made as they are written */
    pattern *todo = (pattern *)ctx;
    uint32_t n = todo->left < cap ? todo->left : cap, i;
    for (i = 0; i < n; i++) dst[i] = (uint8_t)(todo->i++ * 13u + 1u);
    todo->left -= n;
    return (int32_t)n;
}

static void test_speed(uint8_t *work)
{   /* a chunk longer than one FRC period would read short: the V-blanks over the same run tell */
    pattern todo = { 16u * OM_SDW_CHUNK, 0 };
    char path[PATH_CAP];
    om_sdw_stats stats;
    uint32_t from;
    memset(&stats, 0, sizeof stats);
    om_sdw_set_timer(om_ut_frc, om_ut_frc_us);
    from = om_v2_hwstat()->vbl;
    om_sdw_write_src(stress_path(path, FILE_TIMED), pattern_src, &todo, 0, SCRATCH(work), 0, &stats);
    s_stress.wall_ms = (om_v2_hwstat()->vbl - from) * 16683u / 1000u;
    om_sdw_set_timer(0, 0);
    s_stress.max_us = stats.max_us;
    s_stress.mean_us = stats.chunks ? stats.sum_us / stats.chunks : 0;
    s_stress.frc_ms = stats.sum_us / 1000u;
}

static void odd_read(int fd, const uint8_t *data, uint8_t *back, uint32_t at, uint32_t n)
{   /* 16 guard bytes on each side; libsatiator moves whole words */
    uint32_t rounded = (n + 3u) & ~3u, i;
    memset(back, 0xEE, 48);
    if (s_seek(fd, (int)at, C_SEEK_SET) < 0 || s_read(fd, back + 16, (int)n) != (int)n) {
        s_stress.odd_wrong++;
        return;
    }
    for (i = 0; i < 48; i++) {
        if (i >= 16 && i < 16 + n) s_stress.odd_wrong += back[i] != data[at + i - 16];
        else if (i >= 16 + n && i < 16 + rounded) s_stress.odd_pad += back[i] != 0xEE;
        else s_stress.odd_guard += back[i] != 0xEE;
    }
}

static void test_odd_reads(uint8_t *work)
{   /* the last: an odd length could upset the transfer's state */
    static const uint8_t k_len[6] = { 1, 2, 3, 5, 6, 7 };
    char path[PATH_CAP];
    uint32_t i;
    int fd;
    fill(DATA(work), 64, 6);
    if (om_sdw_write_file(stress_path(path, FILE_ODD), DATA(work), 64, 1, SCRATCH(work), gap_one, 0) != 0
        || (fd = s_open(om_sd_path(path), FA_READ | FA_OPEN_EXISTING)) < 0) {
        s_stress.odd_wrong = 24;
        return;
    }
    for (i = 0; i < 24; i++) odd_read(fd, DATA(work), BACK(work), i / 6, k_len[i % 6]);
    s_close(fd);
}

void stress_run(uint8_t *work)
{
    char path[PATH_CAP];
    int i;
    memset(&s_stress, 0, sizeof s_stress);
    g_stress_armed = 0;
    s_stress.ran = 1;
    om_text_put(0, 5, "RUNNING (MUSIC STOPPING FIRST)", 40);
    for (i = 0; i < 600 && !om_audio_music_faded(); i++) slSynch();   /* the ring starves once sd_quiet closed it */
    s_mkdir(om_sd_path(stress_path(path, FILE_FOLDER)));
    for (i = 0; i < 3; i++) test_writes(work, i);
    stress_clean(FILE_EXACT);
    test_exact(work);
    test_replace(work);
    test_speed(work);
    stress_clean(FILE_FOLDER);
    test_odd_reads(work);
    stress_clean(FILE_COUNT);
}

/* --- the page --- */
static void add_rc(char *line, const char *label, int rc)
{   /* an error's number without its sign */
    if (rc) diag_add(line, label, -rc);
    else strcat(line, "OK");
}

static void draw_results(void)
{
    char line[64] = "EXACT 2048: ";
    if (s_stress.exact > 0) diag_add(line, "DIFF AT ", s_stress.exact - 1);
    else add_rc(line, "RC -", s_stress.exact);
    om_text_put(0, 11, line, 40);
    strcpy(line, "REPLACE ");
    add_rc(line, "RC -", s_stress.replace_rc);
    if (s_stress.rename_over_rc) diag_add(line, " RENAME-OVER -", -s_stress.rename_over_rc);
    else strcat(line, " RENAME-OVER 0!");
    om_text_put(0, 12, line, 40);
    strcpy(line, "ODD READ DATA");
    diag_add(line, " ", (int)s_stress.odd_wrong);
    diag_add(line, " PAD ", (int)s_stress.odd_pad);
    diag_add(line, " GUARD ", (int)s_stress.odd_guard);
    om_text_put(0, 13, line, 40);
    strcpy(line, "2KB CHUNK US");
    diag_add(line, " MAX ", (int)s_stress.max_us);
    diag_add(line, " MEAN ", (int)s_stress.mean_us);
    om_text_put(0, 14, line, 40);
    strcpy(line, "FRC SUM");
    diag_add(line, " ", (int)s_stress.frc_ms);
    diag_add(line, " MS WALL ", (int)s_stress.wall_ms);
    strcat(line, " MS");
    om_text_put(0, 15, line, 40);
    strcpy(line, "CLEANUP ");
    add_rc(line, "RC -", s_stress.clean_rc);
    diag_add(line, " GAP LATE ", (int)om_sd_gap_late);  /* 0 expected */
    om_text_put(0, 16, line, 40);
}

void draw_stress_page(void)
{
    int gap;
    om_text_clear();
    diag_banner(3);
    diag_put(3, "SD STRESS: WRITES /aether/SDTEST/");
    om_text_put(0, 5, !g_stress_armed ? "A: ARM THE TEST" : "A AGAIN TO START (ABOUT 1 MIN)", 40);
    if (!s_stress.ran) return;
    for (gap = 0; gap < 3; gap++) draw_writes_line(gap);
    draw_results();
}
#endif
