/* menu/views/loading.c -- see loading.h. BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#include "anim.h"
#include "art.h"
#include "audio.h"
#include "fade.h"
#include "layout.h"
#include "ldtext.h"
#include "loadbg.h"
#include "loading.h"
#include "logo.h"
#include "marquee.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "pad.h"
#include "safearea.h"
#include "satiator.h"
#include "sd.h"
#include "text.h"
#include "uiline.h"
#include "vdp2theme.h"

#include "boottime.h"

#ifdef OMSAT_FAKECARD
#include "fakesat.h"                 /* the --pglong-script marker */
#endif
#ifdef OMSAT_FAKECARD                /* integration: only with `fakecard --diag`, like 13d's lines */
#define LOAD_DIAG om_boot_diag()    /* the fake build prints the frame counter and the step events on NBG0 */
#else
#define LOAD_DIAG 0
#endif

#define LOAD_FADE_MASK   (NBG1ON | NBG2ON | SPRON | BACKON)   /* NBG0 is left alone: the fake build's counters stay up */
#define LOAD_FADE_MS     250u
#define READ_PIECE       2048u            /* S_MAXBUF: one s_read */
#define CARD_END_US   9000
#define CARD_END_IDLE_US  12500            /* the preload's end while the loop stands still (a step starts only if it fits) */
#define CARD_STEP_US    3000
#define STEP_WAIT_FRAMES     8u               /* ... for at most 8 frames: then it runs anyway (a missed frame, never a stall) */
#define SCREAM_MAX_VBL  120u             /* V-blanks: the scream wait is bounded whatever the audio side reports */
#define NOTICE_VBL  60u              /* a non-fatal notice (RECENT.TXT) holds the launch for one second, as before */
#define FILM_NOTICE_FRAMES   180u             /* a background notice replaces the cancel hint for three seconds */
#define REFL_ROWS_TALL 69u              /* the reflection: the cover's last 69 rows (tall 128x200; mockup 60 of 174) */
#define REFL_ROWS_SQUARE 55u              /* square 160x160 */
#define REFL_BANDS  4                /* the reflection: 4 strips of 8 rows below the cover (mockup 38 rows, 198-236) */
#define REFL_BAND_H   8
#define REFL_H      (REFL_BANDS * REFL_BAND_H)
#define REFL_TEX OM_LDT_REFL         /* its 8 bpp texture, at most 160 x 32 = 5,120 B (boot-only range, free here) */
#define REFL_CRAM   768u             /* its 3-3-2 palette: CRAM 768-1023 (the boot animation's, free here) */
#define REFL_COLOUR_BANK  0x0300u          /* color bank DC10-8 = 3 -> CRAM 768 + dot */
#define REFL_PRIORITY_REG     0x2000u
#define REFL_PRIORITY   5                /* its priority: above NBG1 (4); equal to NBG2, where sprites win (Table 11.1) */

enum {   /* Z bands (menu/ui/v1.h): bigger is further back */
    Z_LD_REFLCLIP = 200, Z_LD_REFL = 199, Z_LD_COVER = 197, Z_LD_EDGE = 196, Z_LD_NO_ART = 195, Z_LD_DECO = 190,
    Z_LD_TITLE1 = 180, Z_LD_TITLE2 = 178, Z_LD_META1 = 176, Z_LD_META2 = 174, Z_LD_TEXT = 170, Z_LD_PILL = 160, Z_LD_STATUS = 158
};
enum { LOAD_WAIT_FILM, LOAD_BEGIN, LOAD_OPEN, LOAD_READ, LOAD_LOADED, LOAD_SCREAM, LOAD_SCREAMING, LOAD_COMMIT, LOAD_NOTICE, LOAD_DONE,
       LOAD_STOPPED };   /* from LOAD_COMMIT on the launch is committed: no cancel */
static const char *const k_step[3] = { "Reading disc image", "Preparing launcher", "Starting game" };

/* --- preload ----------------------------------------------------------------------------------------------------- */
/* The preload writes sound RAM with 16-bit accesses; a loop entry kept there is brought into the staging
 * buffer by SCU DMA before it is decoded. */
#define STAGE_LEN       16384u
#define TABLES_LEN     (12u * OM_LBG_MAX_H + 24u)   /* 2,712 B: the row table (its write addresses retargeted per
                                                * transfer), the 2-entry staging table */
#define TABLE_ALIGN   4096u
#define MUSIC_FADE_VBL    36u              /* at most 600 ms after the launch for the music's fade */
#define MIN_SHOWN_NTSC 240u
#define MIN_SHOWN_PAL  200u             /* the final fade; the dots pace to it, the scream ends it */

enum { PRELOAD_IDLE, PRELOAD_READING, PRELOAD_DONE, PRELOAD_FAILED };
static struct {
    uint8_t *arena;                  /* all of it: pixels, stage, the tables, then the file's HWRAM part */
    uint8_t *file, *pixels, *stage;
    uint32_t *rows_table, *stage_table;   /* SCU DMA indirect tables: frame rows -> a bitmap; the staging copy */
    uint32_t arena_len, file_len, got, hwram_len;   /* got: read so far; hwram_len: the file's bytes at `file` */
    uint32_t width, height;          /* a frame's */
    uint32_t began_vbl, took_vbl;
    uint8_t *bounce;                 /* 2 KB on the way to sound RAM: never the staging buffer, which playback uses */
    int32_t last_step_us;
    int fd, rc;
    uint32_t file_pos;               /* where fd is (sd.h om_sd_read_seq): the file is read in order, no seek a piece */
    uint8_t phase;                   /* PRELOAD_* */
    uint8_t sound_borrowed;           /* the sound-RAM regions have been borrowed (om_audio_sndram_borrow) */
    uint8_t early;                   /* a panel's read ahead (the HWRAM part only), not yet a launch */
    uint32_t early_bytes;            /* the bytes an adopted early read had brought in by the launch (diagnostics) */
    uint32_t lwram_hash;             /* the LW region's bytes so far, hashed as read (hash_add) */
    uint32_t lwram_lost;             /* times a check found them overwritten (diagnostics) */
    uint32_t copied, copied_hash;    /* 0.2 (loadbg.h om_lbp): LW's bytes copied to OM_LBP_LW so far, hashed as copied */
    uint8_t copy_failed;             /* the copy cannot be made (the music region not borrowed): no descriptor */
} g_preload;

/* the LW region (loadbg.h): OM_LW_LBG, written and checked through the cache-through alias,
 * decoded through the cached one after its lines are purged */
#define FILE_LWRAM      ((uint8_t *)(uintptr_t)OM_CT(OM_LW_LBG))
#define FILE_LWRAM_CACHED       ((const uint8_t *)(uintptr_t)OM_LW_LBG)
#define HASH_START   2166136261u       /* FNV-1a offset basis; the prime is 16777619 */
typedef char lwram_part_fits[(OM_LW_LBG_MAX == OM_LBG_LW_LEN && OM_LW_LBG + OM_LW_LBG_MAX == OM_LW_HANDOFF &&
                          OM_LW_LBG >= OM_LW_STAGE && OM_LW_LBG + OM_LW_LBG_MAX <= OM_LW_STAGE + OM_LW_STAGE_MAX) ? 1 : -1];

static int32_t us_since(uint16_t t0) { return (int32_t)om_ut_frc_us((uint16_t)(om_ut_frc() - t0)); }

static uint16_t us_to_ticks(uint32_t us)
{
    uint32_t per1000 = om_ut_frc_us(1000u), ticks = us * 1000u / (per1000 ? per1000 : 1u);
    return (uint16_t)(ticks > 0xFFFFu ? 0xFFFFu : ticks);
}

static uint32_t hash_add(uint32_t hash, const uint8_t *p, uint32_t n)
{   /* FNV-1a over 32-bit words (p 4-aligned), then the tail's bytes: only the file's last read has a tail */
    const uint32_t *words = (const uint32_t *)(const void *)p;
    uint32_t i;
    for (i = 0; i < n / 4u; i++) hash = (hash ^ words[i]) * 16777619u;
    for (i = n & ~3u; i < n; i++) hash = (hash ^ p[i]) * 16777619u;
    return hash;
}

static uint32_t lwram_read(void)
{   /* bytes of the LW region read so far */
    uint32_t start = g_preload.hwram_len + OM_LBG_LW_V0;
    if (!g_preload.file_len || g_preload.got <= start) return 0;
    return g_preload.got - start > OM_LBG_LW_LEN ? OM_LBG_LW_LEN : g_preload.got - start;
}

static void lwram_rewind(void)
{   /* the LW bytes are gone: the read goes on from LW's start (the file reopens at the next step) */
    g_preload.got = g_preload.hwram_len + OM_LBG_LW_V0;
    g_preload.lwram_hash = HASH_START;
    g_preload.copied = 0;
    g_preload.copied_hash = HASH_START;
    if (g_preload.phase == PRELOAD_DONE) g_preload.phase = PRELOAD_READING;
}

static __attribute__((cold, noinline, optimize("Os"))) void lwram_verify(void)
{
    uint32_t read = lwram_read();
    if (read && hash_add(HASH_START, FILE_LWRAM, read) != g_preload.lwram_hash) {
        lwram_rewind();
        g_preload.lwram_lost++;
    }
}

static void preload_fail(int rc)
{
    if (g_preload.fd >= 0) s_close(g_preload.fd);
    g_preload.fd = -1;
    g_preload.rc = rc;
    g_preload.phase = PRELOAD_FAILED;
}

static int early_read_held(uint8_t *arena, uint32_t cap)
{
    return g_preload.early && (g_preload.phase == PRELOAD_READING || g_preload.phase == PRELOAD_DONE) && g_preload.arena == arena && g_preload.arena_len == cap;
}

void om_loading_preload_begin(uint8_t *arena, uint32_t cap)
{
    if (early_read_held(arena, cap)) {
        lwram_verify();                 /* the LW bytes, unless overwritten since */
        g_preload.early = 0;             /* adopt the panel's read; it goes on from where it stopped */
        g_preload.copied = 0;               /* LW's copy for the launcher (loadbg.h om_lbp) is made during this launch */
        g_preload.copied_hash = HASH_START;
        g_preload.copy_failed = 0;
        g_preload.early_bytes = g_preload.got;
        g_preload.began_vbl = om_v2_vblanks();
        return;
    }
    memset(&g_preload, 0, sizeof g_preload);
    g_preload.arena = arena;
    g_preload.arena_len = cap;
    g_preload.fd = -1;
    g_preload.phase = PRELOAD_READING;
    g_preload.lwram_hash = HASH_START;
    g_preload.copied_hash = HASH_START;
    g_preload.began_vbl = om_v2_vblanks();
}

void om_loading_preload_early(uint8_t *arena, uint32_t cap)
{
    if (early_read_held(arena, cap)) {    /* a paused early read: preload_step reopens the file */
        lwram_verify();
        return;
    }
    om_loading_preload_begin(arena, cap);
    g_preload.early = 1;
}

void om_loading_preload_lw_drop(void)
{   /* the stage is needed again (the selection moved): the LW bytes are given up */
    if (g_preload.early && lwram_read()) lwram_rewind();
}

int om_loading_preload_lw_held(void) { return g_preload.early && (g_preload.phase == PRELOAD_READING || g_preload.phase == PRELOAD_DONE) && lwram_read(); }

void om_loading_preload_pause(void)
{
    if (g_preload.fd >= 0) s_close(g_preload.fd);
    g_preload.fd = -1;
}

void om_loading_preload_drop(void)
{
    om_loading_preload_pause();
    g_preload.phase = PRELOAD_IDLE;
    g_preload.early = 0;
}

uint32_t om_loading_preload_have(void) { return g_preload.got; }

static volatile uint16_t *sound_word(uint32_t v)
{   /* byte v (even) of the sound-RAM part of the file -> its 16-bit word */
    uint32_t offset = om_lbg_sr_off(v);
    return (volatile uint16_t *)(OM_SNDRAM + offset);
}

static void sound_write(uint32_t v, const uint8_t *src, uint32_t n)
{   /* n bytes (v, n even) into sound RAM, 16-bit writes */
    uint32_t k;
    for (k = 0; k < n; k += 2)
        *sound_word(v + k) = (uint16_t)((src[k] << 8) | src[k + 1]);
}

static uint32_t early_read_end(void)
{
    return g_preload.hwram_len + (om_audio_sndram_free_ok() ? OM_LBG_SR2_V0 : 0u);   /* SR1, then LWRAM */
}

static void preload_step(int32_t budget_us, uint16_t t0)
{
    int steps = 0;
    if (g_preload.phase != PRELOAD_READING) return;
    if (g_preload.early && g_preload.file_len && g_preload.got >= early_read_end()) return;   /* the early part is in */
    if (g_preload.fd < 0 && g_preload.file_len) {                          /* a paused read goes on */
        if ((g_preload.fd = om_sd_open(OM_PATH_LOADBG)) < 0) { int rc = g_preload.fd; g_preload.fd = -1; preload_fail(rc); return; }
        g_preload.file_pos = 0;
    } else if (g_preload.fd < 0) {
        static uint32_t head[20];                               /* 80 B, 4-aligned (om_sd_read_at) */
        const uint8_t *header = (const uint8_t *)head;
        uint32_t size, pixels_len;
        int rc;
        if ((rc = om_sd_size(OM_PATH_LOADBG, &size)) < 0) { preload_fail(rc); return; }
        if (size < 592u) { preload_fail(OM_E_SHORT); return; }
        if ((g_preload.fd = om_sd_open(OM_PATH_LOADBG)) < 0) { rc = g_preload.fd; g_preload.fd = -1; preload_fail(rc); return; }
        g_preload.file_pos = 0;
        if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, 0, head, sizeof head)) != 0) { preload_fail(rc); return; }
        g_preload.width = om_be16(header + 64);
        g_preload.height = om_be16(header + 66);
        if (!g_preload.width || !g_preload.height || g_preload.width > OM_LBG_MAX_W || g_preload.height > OM_LBG_MAX_H) { preload_fail(OM_LBG_E_INFO); return; }
        pixels_len = (g_preload.width * g_preload.height + 3u) & ~3u;
        if (pixels_len + STAGE_LEN + 8u + TABLE_ALIGN + TABLES_LEN + 8u >= g_preload.arena_len) { preload_fail(OM_E_RANGE); return; }
        g_preload.pixels = g_preload.arena;
        g_preload.stage = g_preload.arena + pixels_len;
        {
            uintptr_t tables = ((uintptr_t)(g_preload.stage + STAGE_LEN + 8u) + TABLE_ALIGN - 1u) & ~(uintptr_t)(TABLE_ALIGN - 1u);
            g_preload.rows_table = (uint32_t *)tables;
            g_preload.stage_table = g_preload.rows_table + 3u * OM_LBG_MAX_H;
            if (((uintptr_t)g_preload.rows_table & (TABLE_ALIGN - 1u)) || ((uintptr_t)g_preload.stage_table & 31u)) {
                preload_fail(OM_LBG_E_INFO);                           /* never: the asserts of the rule */
                return;
            }
        }
        g_preload.file = (uint8_t *)(g_preload.stage_table + 6);
        g_preload.hwram_len = (g_preload.arena_len - pixels_len - STAGE_LEN - 8u - TABLE_ALIGN - TABLES_LEN - 8u) & ~3u;   /* the file's HWRAM part */
        {
            uint8_t *gap = g_preload.stage + STAGE_LEN + 8u, *tail = g_preload.file + g_preload.hwram_len;
            g_preload.bounce = (uint32_t)((uint8_t *)g_preload.rows_table - gap) >= READ_PIECE ? gap
                         : (uint32_t)(g_preload.arena + g_preload.arena_len - tail) >= READ_PIECE ? tail : 0;
            if (!g_preload.bounce || ((uintptr_t)g_preload.bounce & 3u)) { preload_fail(OM_LBG_E_INFO); return; }   /* never */
        }
        if (size > g_preload.hwram_len && size - g_preload.hwram_len > OM_LBG_SR2_V0 + OM_LBG_SR2_LEN) { preload_fail(OM_E_RANGE); return; }
        g_preload.file_len = size;
    }
    for (;;) {
        uint32_t n = g_preload.file_len - g_preload.got;
        int32_t expect_us = g_preload.got < g_preload.hwram_len ? 2500 : 5000, now = us_since(t0);
        uint16_t step_frc;
        int rc;
        if (g_preload.got >= g_preload.file_len) break;
        if (g_preload.early && g_preload.got >= early_read_end()) break;    /* not the music's region before the launch */
        if (g_preload.last_step_us > expect_us) expect_us = g_preload.last_step_us;
        if (now + expect_us >= budget_us && (steps || (now >= 2000 && now + expect_us >= 15500))) break;
        step_frc = om_ut_frc();
        if (n > READ_PIECE) n = READ_PIECE;
        if (g_preload.got < g_preload.hwram_len) {                               /* straight into the HWRAM part */
            if (n > g_preload.hwram_len - g_preload.got) n = g_preload.hwram_len - g_preload.got;
            if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, g_preload.got, g_preload.file + g_preload.got, n)) != 0) { preload_fail(rc); return; }
        } else if (om_lbg_lw(g_preload.got - g_preload.hwram_len)) {             /* into LWRAM, any time; hashed */
            uint32_t at = g_preload.got - g_preload.hwram_len;
            uint8_t *dest = FILE_LWRAM + (at - OM_LBG_LW_V0);
            if (n > OM_LBG_SR2_V0 - at) n = OM_LBG_SR2_V0 - at;   /* never across the regions */
            om_lw_lbg_seal = 0;                                   /* over POPUP.BIN's place (popup.c) */
            if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, g_preload.got, dest, n)) != 0) { preload_fail(rc); return; }
            g_preload.lwram_hash = hash_add(g_preload.lwram_hash, dest, n);
        } else {                                                  /* via the staging buffer into sound RAM */
            uint32_t at = g_preload.got - g_preload.hwram_len;
            if (!g_preload.sound_borrowed && !om_audio_sndram_free_ok()) {   /* never write sound RAM with the 68000 running */
                if ((rc = om_audio_sndram_borrow()) != 0) { preload_fail(rc); return; }
            }
            if (!g_preload.sound_borrowed && om_lbg_sr_music(at)) {
                                     /* the music region only once the music has faded
                                      * (om_audio_music_faded) or MUSIC_FADE_VBL V-blanks have passed, whichever is first */
                if (!om_audio_music_faded() && om_v2_vblanks() - g_preload.began_vbl < MUSIC_FADE_VBL) return;
                if ((rc = om_audio_sndram_borrow()) != 0) { preload_fail(rc); return; }
                g_preload.sound_borrowed = 1;
            }
            if (n > om_lbg_region_end(at) - at) n = om_lbg_region_end(at) - at;   /* never across the regions */
            if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, g_preload.got, g_preload.bounce, n)) != 0) { preload_fail(rc); return; }
            if (n & 1u) g_preload.bounce[n] = 0;
            sound_write(at, g_preload.bounce, (n + 1u) & ~1u);
        }
        g_preload.got += n;
        g_preload.last_step_us = us_since(step_frc);
        steps++;
    }
    if (g_preload.got == g_preload.file_len) {
        s_close(g_preload.fd);
        g_preload.fd = -1;
        g_preload.phase = PRELOAD_DONE;
        g_preload.took_vbl = om_v2_vblanks() - g_preload.began_vbl;
    }
}

void om_loading_preload_tick(uint16_t t0, int32_t until_us) { preload_step(until_us, t0); }

static __attribute__((noinline, optimize("Os"))) uint32_t lwram_len(void)
{   /* the file's bytes in the LW region */
    uint32_t after_hwram = g_preload.file_len > g_preload.hwram_len ? g_preload.file_len - g_preload.hwram_len : 0u;
    return after_hwram <= OM_LBG_LW_V0 ? 0u : after_hwram - OM_LBG_LW_V0 > OM_LBG_LW_LEN ? OM_LBG_LW_LEN : after_hwram - OM_LBG_LW_V0;
}

static __attribute__((noinline, optimize("Os"))) int copy_piece(void)
{   /* one 2 KB piece of LW to OM_LBP_LW, 16-bit writes; 1 = done with the piece, 0 = cannot now */
    uint32_t len = lwram_len(), piece, k;
    const uint8_t *src;
    volatile uint16_t *d;
    if (g_preload.phase != PRELOAD_DONE || g_preload.copy_failed || g_preload.copied >= len) return 0;
    if (g_preload.file_len - g_preload.hwram_len > OM_LBG_SR2_V0 + OM_LBP_SR2_MAX) {   /* SR2 would reach OM_LBP_LW: never over it */
        g_preload.copy_failed = 1;
        return 0;
    }
    if (!g_preload.sound_borrowed) {                                    /* SR2 never reached: borrow as the preload would */
        if (!om_audio_music_faded() && om_v2_vblanks() - g_preload.began_vbl < MUSIC_FADE_VBL) return 0;
        if (om_audio_sndram_borrow() != 0) { g_preload.copy_failed = 1; return 0; }
        g_preload.sound_borrowed = 1;
    }
    piece = len - g_preload.copied > READ_PIECE ? READ_PIECE : len - g_preload.copied;
    src = FILE_LWRAM + g_preload.copied;
    d = (volatile uint16_t *)(OM_SNDRAM + OM_LBP_LW + g_preload.copied);
    g_preload.copied_hash = hash_add(g_preload.copied_hash, src, piece);
    for (k = 0; k < piece; k += 2u) *d++ = (uint16_t)((src[k] << 8) | (k + 1u < piece ? src[k + 1u] : 0u));
    g_preload.copied += piece;
    return 1;
}

static __attribute__((noinline, optimize("Os"))) void preload_copy_step(int32_t budget_us, uint16_t t0)
{   /* a piece starts only if it ends by budget_us on its measured time (floor 1.5 ms) */
    static int32_t step_us = 1500;
    for (;;) {
        uint16_t piece_frc = om_ut_frc();
        if (us_since(t0) + step_us >= budget_us) return;
        if (!copy_piece()) return;
        step_us = us_since(piece_frc);
        if (step_us < 1500) step_us = 1500;
    }
}

static __attribute__((cold, noinline, optimize("Os"))) void preload_publish(void)
{   /* at the hand-off: the descriptor at OM_LBP_OFF, valid or cleared (never a stale one) */
    static om_lbp desc;
    uint32_t i;
    const uint16_t *words = (const uint16_t *)&desc;
    volatile uint16_t *out = (volatile uint16_t *)(OM_SNDRAM + OM_LBP_OFF);
    memset(&desc, 0, sizeof desc);
    if (g_preload.phase == PRELOAD_DONE && g_preload.file && !((uintptr_t)g_preload.file & 3u) && g_preload.file_len > g_preload.hwram_len &&
        g_preload.file_len - g_preload.hwram_len <= OM_LBG_SR2_V0 + OM_LBP_SR2_MAX) {
        while (copy_piece())                                    /* what the frames left: finish it now (the eye's last */
            ;                                                  /* frame stays up; LAUNCHER.BIN continues it) */
        if (!g_preload.copy_failed && g_preload.copied == lwram_len() && (!lwram_len() || g_preload.copied_hash == g_preload.lwram_hash)) {
            desc.size = g_preload.file_len;
            desc.hw = g_preload.hwram_len;
            desc.file = (uint32_t)(uintptr_t)g_preload.file;
            desc.head_crc = om_crc32(0, g_preload.file, om_lbg_head_bytes(g_preload.file, g_preload.hwram_len));
            om_lbp_seal(&desc);
        }
    }
    if (!g_preload.sound_borrowed && !om_audio_sndram_free_ok()) return;   /* never write sound RAM with the 68000 running */
    for (i = 0; i < sizeof desc / 2u; i++) out[i] = words[i];
}

void om_loading_preload_tick_vb(uint16_t t0, uint32_t vb0, uint32_t nvbl)   /* every static-panel frame: -O2 */
{
    uint32_t end_us = nvbl * 16683u - 700u, spent_us = (uint32_t)us_since(t0);
    uint16_t prev = om_ut_frc();
    while (g_preload.phase == PRELOAD_READING) {
        uint32_t before = g_preload.got, vblanks_us = (om_v2_vblanks() - vb0) * 16683u;
        uint32_t expect_us = (uint32_t)(g_preload.last_step_us > 2500 ? g_preload.last_step_us : 2500);   /* as preload_step's own floor */
        uint16_t now = om_ut_frc();
        spent_us += (uint32_t)om_ut_frc_us((uint16_t)(now - prev));
        prev = now;
        if (spent_us < vblanks_us) spent_us = vblanks_us;
        if (spent_us + expect_us > end_us) break;
        preload_step(15000, om_ut_frc());
        if (g_preload.got == before) break;                        /* paused, failed, or the early part is in */
        om_audio_tick_low();     /* the music's refill between steps, not once a long frame */
        if (om_pad_peek()) break;   /* a press is latched for the next poll; go and handle it */
#ifdef OMSAT_FAKECARD
        {   /* fakecard --pglong-script: an SD stall of 9 V-blanks every 50th step (the music must ride it out) */
            static int16_t slow = -1;
            static uint32_t k;
            if (slow < 0) slow = (int16_t)om_fakesat_has("aether/FAKESCRIPT.PGLONG");
            if (slow && ++k % 50u == 0u) {
                uint32_t v = om_v2_vblanks();
                while (om_v2_vblanks() - v < 9u)
                    ;
            }
        }
#endif
    }
}

/* --- the background ---------------------------------------------------------------------------------------------- */
static struct {
    om_lbg file;
    om_lbg_play play;
    om_lbg_dec decoder;              /* the decode in progress */
    uint8_t opened, started, dead, decoding;
    uint8_t two_bitmaps, shown_bitmap, frame_ready;   /* frame_ready: the other bitmap holds the next frame */
    uint8_t phase;                   /* FILM_* */
    const uint8_t *entry;            /* the next frame's operations */
    uint32_t entry_len, stage_len, stage_got;
    uint32_t vblank, flip_due, flipped_at, dma_vblank;
    uint16_t dma_frc;
    int rc;
    uint32_t frames_shown, loops, frames_held, vblanks_late, decodes_split;
    uint32_t decode_us, stage_us, send_us, decode_us_max, stage_us_max, send_us_max, send_alone_us;
    uint32_t first_flip_vbl;         /* the V-blank of the first animated flip (0: none yet) */
} g_film;
enum { PAPER_LABEL, PAPER_TITLE, PAPER_META, PAPER_STEPS, PAPER_HINT, PAPER_BRAND, PAPER_COUNT };
static uint16_t g_paper[PAPER_COUNT];  /* the average background under each text */

static volatile Uint16 *cram_word(uint32_t n) { return (volatile Uint16 *)(OM_CRAM + 2u * n); }

static uint16_t average_under(int x0, int y0, int x1, int y1)
{   /* the keyframe's mean color inside a screen box (every 4th pixel), as a VDP1 RGB code */
    uint32_t r = 0, g = 0, b = 0, n = 0;
    int x, y, halved = g_film.file.scale == 2u ? 1 : 0;
    for (y = y0; y <= y1; y += 4)
        for (x = x0; x <= x1; x += 4) {
            uint16_t colour = om_lbg_color(&g_film.file, g_preload.pixels[(uint32_t)(y >> halved) * g_film.file.w + (uint32_t)(x >> halved)]);
            r += colour & 31u; g += (colour >> 5) & 31u; b += (colour >> 10) & 31u; n++;
        }
    if (!n) return 0x8000u;
    return (uint16_t)(0x8000u | ((b / n) << 10) | ((g / n) << 5) | (r / n));   /* once, at start: not a hot loop */
}

static void papers_sample(void)
{
    static const uint8_t box[PAPER_COUNT] = { OM_B_LD_LABEL, OM_B_LD_TITLE, OM_B_LD_META1, OM_B_LD_STEPS, OM_B_LD_HINT,
                                    OM_B_LD_BRAND };
    int i;
    for (i = 0; i < PAPER_COUNT; i++) {
        const om_box *under = &om_boxes[box[i]];
        int shown[4];
        om_safe_rect(&g_om_safe, under->x0, under->y0, under->x1, under->y1, shown);   /* where the box is on screen */
        g_paper[i] = g_film.started ? average_under(shown[0], shown[1], shown[2], shown[3]) : om_c555_rgb(0x04081A);
    }
}

/* --- the translucent reflection --------------------------------------------------------------------------- */
static int s_refl_tex_w;                 /* the width the reflection texture was built for (0: none) */

static void reflection_build(int rows, int tall)
{
    uint32_t tex;
    int w, h, is_tall, y, x;
    volatile Uint16 *src;
    volatile Uint16 *dst = (volatile Uint16 *)(OM_CT(OM_VDP1_VRAM) + REFL_TEX);
    s_refl_tex_w = 0;
    if (!om_art_hero(&tex, &w, &h, &is_tall) || is_tall != tall || w > 160)
        return;
    src = (volatile Uint16 *)(OM_CT(OM_VDP1_VRAM) + tex);
    for (y = 0; y < REFL_H; y++) {
        int row = h - 1 - y * rows / REFL_H, keep = 256 - y * 128 / REFL_H;   /* once, while black: not a hot loop */
        for (x = 0; x < w; x += 2) {
            uint8_t px[2];
            int k;
            for (k = 0; k < 2; k++) {
                uint16_t colour = src[row * w + x + k];
                uint32_t r = (colour & 31u) * (uint32_t)keep >> 8, g = (colour >> 5 & 31u) * (uint32_t)keep >> 8,
                         b = (colour >> 10 & 31u) * (uint32_t)keep >> 8;
                uint8_t index = (uint8_t)((r >> 2) << 5 | (g >> 2) << 2 | (b >> 3));
                px[k] = !(colour & 0x8000u) ? 0 : index ? index : 1;               /* 0 = transparent (an empty cover pixel) */
            }
            dst[(y * w + x) >> 1] = (Uint16)(px[0] << 8 | px[1]);   /* 16-bit writes */
        }
    }
    for (x = 1; x < 256; x++) {                                   /* index -> RGB555 (index 1 = also black) */
        uint32_t r = (uint32_t)(x >> 5) * 31u / 7u, g = (uint32_t)(x >> 2 & 7) * 31u / 7u, b = (uint32_t)(x & 3) * 31u / 3u;
        *cram_word(REFL_CRAM + (uint32_t)x) = (Uint16)(x == 1 ? 0 : (b << 10 | g << 5 | r));
    }
    s_refl_tex_w = w;
}

static void reflection_blend(int on)
{
    const om_theme *theme = om_v2_theme();
    uint16_t panels = theme->panel_alpha >= 100 ? 0 : NBG2ON;
    if (on) {
        slPrioritySpr1(REFL_PRIORITY);
        slSpriteCCalcCond(CC_PR_CN);
        slSpriteCCalcNum(REFL_PRIORITY);
        slColRateSpr0(18);                                       /* top : second = 13 : 19 -> 40 % reflection */
        slColRateSpr1(22);                                       /* 9 : 23 -> 28 % */
        slColRateSpr2(26);                                       /* 5 : 27 -> 16 % */
        slColRateSpr3(29);                                       /* 2 : 30 -> 6 % */
        slColorCalcOn((Uint16)(panels | SPRON));
    } else
        slColorCalcOn(panels);
}

static int film_bitmaps_start(void);      /* below: the double-buffered NBG1 (round 3) */

static void film_fail(int rc)
{
    if (!g_film.rc) g_film.rc = rc;
    g_film.dead = 1;
}

static void film_try_start(void)
{
    uint32_t i, y;
    int rc;
    if (g_film.dead || g_preload.phase == PRELOAD_FAILED || !g_preload.file) {
        if (g_preload.phase == PRELOAD_FAILED) film_fail(g_preload.rc);
        return;
    }
    if (!g_film.opened) {
        uint32_t need = om_lbg_head_bytes(g_preload.file, g_preload.got);
        if (!need || g_preload.got < need || g_preload.got < 592u) return;
        if ((rc = om_lbg_open(&g_film.file, g_preload.file, g_preload.got, g_preload.file_len)) != OM_OK) { film_fail(rc); return; }
        if (g_film.file.w != g_preload.width || g_film.file.h != g_preload.height || om_lbg_key_need(&g_film.file) > g_preload.hwram_len) {
            film_fail(OM_LBG_E_INFO);                              /* the keyframe must lie in HWRAM */
            return;
        }
        g_film.opened = 1;
    }
    if (!g_film.started && g_preload.got >= om_lbg_key_need(&g_film.file)) {
        if ((rc = om_lbg_start(&g_film.play, &g_film.file, g_preload.pixels)) != OM_OK) { film_fail(rc); return; }
        for (i = 0; i < 256; i++)
            *cram_word(256u * OM_V2_BMP_PAL + i) = om_lbg_color(&g_film.file, i);
        (void)y;
        if ((rc = film_bitmaps_start()) != OM_OK) { film_fail(rc); return; }   /* the still keyframe in both bitmaps */
        slZoomNbg1(g_film.file.scale == 2u ? toFIXED(0.5) : toFIXED(1.0), g_film.file.scale == 2u ? toFIXED(0.5) : toFIXED(1.0));
        g_film.started = 1;
        papers_sample();
    }
}

static void film_none(void)
{   /* no LOADBG.BIN (yet): a plain dark backdrop, the scrim's color, over the whole 320x224 */
    uint32_t y;
    *cram_word(256u * OM_V2_BMP_PAL) = (Uint16)(om_c555_rgb(0x04081A) & 0x7FFFu);
    for (y = 0; y < 224u; y++) {
        volatile Uint16 *row = (volatile Uint16 *)OM_V2_BMP + y * 256u;
        uint32_t x;
        for (x = 0; x < 160u; x++) row[x] = 0;
    }
    slZoomNbg1(toFIXED(1.0), toFIXED(1.0));
}

#define DECODE_END_US   10500
#define STAGE_END_US 10500            /* a staging DMA is waited for until then, else polled next V-blank */
#define DMA_MAX_VBL      30u              /* V-blanks a DMA may take before it is a failure */
#define SEND_LAST_US 13000            /* a frame DMA starts no later than this into the frame (else next V-blank) */
#define SCU_REG(o)   ((volatile uint32_t *)(0x25FE0000u + (o)))   /* SCU_Manual.txt 3.2 */
#define SCU_D0W      SCU_REG(0x04)
#define SCU_D0AD     SCU_REG(0x0C)
#define SCU_D0EN     SCU_REG(0x10)
#define SCU_D0MD     SCU_REG(0x14)
#define SCU_DSTA     SCU_REG(0x7C)
#define DSTA_LEVEL0      0x00010030u      /* D0BK (16), D0WT (5), D0MV (4): level 0 not stopped */
#define BITMAP_2       0x25E20000u      /* VDP2 VRAM bank A1: the second NBG1 bitmap */
#define CYCLES_A1_BITMAP  0x55EEEEEEu      /* A1 while it holds a bitmap: NBG1 character reads x2, CPU (as B0) */
enum { FILM_STAGE, FILM_STAGE_DMA, FILM_DECODE, FILM_SEND, FILM_SEND_DMA };

static int film_entry_read(void)
{   /* the next loop entry has been read in whole (into HWRAM, or into sound RAM) */
    uint32_t off, len;
    if (g_preload.phase == PRELOAD_DONE) return 1;
    om_lbg_entry_of(&g_film.file, om_lbg_next(&g_film.play, &g_film.file), &off, &len);
    return g_preload.phase == PRELOAD_READING && off + len <= g_preload.got;
}

static int film_busy(void)
{
    if (!g_film.started || g_film.dead || !g_film.two_bitmaps) return 0;
    if (g_film.phase == FILM_STAGE) return !g_film.frame_ready && film_entry_read();
    return g_film.phase == FILM_STAGE_DMA || g_film.phase == FILM_DECODE;
}

static uint32_t bus_address(const void *p) { return (uint32_t)(uintptr_t)p & 0x07FFFFFFu; }   /* SCU addresses: bits 26-0 */
static int dma_busy(void) { return (*SCU_DSTA & DSTA_LEVEL0) != 0u; }

static void dma_start(const uint32_t *table, uint32_t add)
{
    *SCU_D0EN = 0;
    *SCU_D0W = bus_address(table);
    *SCU_D0AD = add;                 /* 0x101: read +4, write +2 (a B-bus destination); 0x102: write +4 (HWRAM) */
    *SCU_D0MD = 0x01000007u;         /* indirect, addresses kept, start factor 111 = the GO bit */
    *SCU_D0EN = 0x101u;              /* enable + GO */
}

static int dma_wait(void)
{   /* a blocking wait (setup and exit only, while the screen is black or fading), at most DMA_MAX_VBL V-blanks */
    uint32_t began = om_v2_vblanks();
    while (dma_busy())
        if (om_v2_vblanks() - began > DMA_MAX_VBL) return OM_LBG_E_DMA;
    return OM_OK;
}

static void bitmap_rows_table(uint32_t second)
{
    uint32_t row, *entry = g_preload.rows_table, base = bus_address((const void *)(uintptr_t)(second ? BITMAP_2 : OM_V2_BMP));
    for (row = 0; row < g_film.file.h; row++, entry += 3) {
        entry[0] = g_film.file.w;
        entry[1] = base + row * 512u;
        entry[2] = bus_address(g_preload.pixels + row * g_film.file.w);
    }
    entry[-1] |= 0x80000000u;            /* the end code: on the last entry's read address */
}

static void bitmap_send(uint32_t second)
{
    bitmap_rows_table(second);
    dma_start(g_preload.rows_table, 0x101u);
}

static void film_flip(uint32_t second)
{
    slBitMapNbg1(COL_TYPE_256, BM_512x256, (void *)(uintptr_t)(second ? BITMAP_2 : OM_V2_BMP));   /* at the next V-blank */
    g_film.shown_bitmap = (uint8_t)second;
}

static int film_bitmaps_start(void)
{   /* the keyframe into both bitmaps (black: blocking, bounded), A1's cycle pattern, B0 on screen */
    int rc;
    slScrCycleSet(OM_V2_CYC_A0, CYCLES_A1_BITMAP, OM_V2_CYC_B0, OM_V2_CYC_B1);
    g_film.two_bitmaps = 1;                   /* from here film_bitmaps_end restores A1, even after a failure below */
    if ((rc = dma_wait()) != OM_OK) return rc;
    {
        uint16_t t = om_ut_frc();
        bitmap_send(0);
        if ((rc = dma_wait()) != OM_OK) return rc;
        g_film.send_alone_us = (uint32_t)us_since(t);
    }
    bitmap_send(1);
    if ((rc = dma_wait()) != OM_OK) return rc;
    film_flip(0);
    return OM_OK;
}

static int film_bitmaps_end(void)
{
    int rc = dma_wait();
    if (g_film.two_bitmaps) {
        film_flip(0);
        slScrCycleSet(OM_V2_CYC_A0, OM_V2_CYC_A1, OM_V2_CYC_B0, OM_V2_CYC_B1);
        g_film.two_bitmaps = 0;
    }
    return rc;
}

static void cache_purge(const uint8_t *p, uint32_t n)
{
    uint32_t line = (uint32_t)(uintptr_t)p & ~15u, end = (uint32_t)(uintptr_t)p + n;
    for (; line < end; line += 16u)
        *(volatile uint32_t *)(uintptr_t)((line & 0x1FFFFFFFu) | 0x40000000u) = 0;
}

static void film_stage_begin(uint16_t t0)
{   /* the next entry: where its ops are in HWRAM, or the staging DMA that brings them from sound RAM */
    uint32_t off, len;
    (void)t0;
    om_lbg_entry_of(&g_film.file, om_lbg_next(&g_film.play, &g_film.file), &off, &len);
    g_film.entry_len = len;
    if (off + len <= g_preload.hwram_len) {
        g_film.entry = g_preload.file + off;
        g_film.phase = FILM_DECODE;
        return;
    }
    if (len > STAGE_LEN) { film_fail(OM_LBG_E_INFO); return; }
    if (off < g_preload.hwram_len) { film_fail(OM_LBG_E_INFO); return; }   /* straddles the boundary: the packer never does that */
    {
        uint32_t from = off - g_preload.hwram_len, first = from & ~3u, last = (from + len + 3u) & ~3u, *table = g_preload.stage_table, pieces = 0, at, end;
        if (om_lbg_lw(from) && from + len <= OM_LBG_SR2_V0) {     /* all in LWRAM: decoded in place (SCU DMA
                                                               * cannot read Work RAM-L, SCU_Manual.txt Figure 2.2) */
            const uint8_t *p = FILE_LWRAM_CACHED + (from - OM_LBG_LW_V0);
            cache_purge(p, len);                              /* written cache-through: no stale line is read */
            g_film.entry = p;
            g_film.phase = FILM_DECODE;
            return;
        }
        if (dma_busy()) return;                              /* retried next V-blank */
        for (at = first; at < last; at = end) {   /* by DMA from sound RAM, piece by region; an LWRAM piece by the CPU */
            end = om_lbg_region_end(at);
            if (end > last) end = last;
            if (om_lbg_lw(at))
                memcpy(g_preload.stage + (at - first), FILE_LWRAM + (at - OM_LBG_LW_V0), end - at);
            else {
                if (pieces == 2u) { film_fail(OM_LBG_E_INFO); return; }   /* never: an entry (<= STAGE_LEN) meets two regions */
                table[0] = end - at;
                table[1] = bus_address(g_preload.stage + (at - first));
                table[2] = (0x05A00000u + om_lbg_sr_off(at)) & 0x07FFFFFFu;
                table += 3;
                pieces++;
            }
        }
        g_film.entry = g_preload.stage + (from - first);
        g_film.stage_len = last - first;
        if (!pieces) { g_film.phase = FILM_DECODE; return; }              /* never: an all-LWRAM entry is decoded in place */
        table[-1] |= 0x80000000u;
        dma_start(g_preload.stage_table, 0x102u);
        g_film.dma_vblank = g_film.vblank;
        g_film.dma_frc = om_ut_frc();
        g_film.phase = FILM_STAGE_DMA;
    }
}

static void film_flip_step(void)
{   /* first in the frame: a finished transfer is ready; at its V-blank the frame is flipped to */
    if (!g_film.started || g_film.dead || !g_film.two_bitmaps) return;
    g_film.vblank++;
    if (g_film.phase == FILM_SEND_DMA && !dma_busy()) {
        g_film.send_us = (uint32_t)us_since(g_film.dma_frc);          /* start to seen-done: an upper bound */
        if (g_film.send_us > g_film.send_us_max) g_film.send_us_max = g_film.send_us;
        g_film.frame_ready = 1;
        g_film.phase = FILM_STAGE;
    }
    if (g_film.frame_ready && g_film.vblank >= g_film.flip_due) {                 /* 4: show the frame transferred last */
        film_flip(g_film.shown_bitmap ^ 1u);
        if (g_film.flip_due && g_film.vblank > g_film.flip_due) g_film.vblanks_late += g_film.vblank - g_film.flip_due;
        g_film.flip_due = g_film.vblank + (g_film.file.fps == 30u ? 2u : 1u);
        g_film.flipped_at = g_film.vblank;
        g_film.frame_ready = 0;
        if (!g_film.frames_shown) g_film.first_flip_vbl = om_v2_vblanks();
        g_film.frames_shown++;
        if (!g_film.play.frame) g_film.loops++;
    }
}

static void film_work(int check, uint16_t t0)
{
    int rc, guard;
    if (!g_film.started || g_film.dead || !g_film.two_bitmaps) return;
    for (guard = 0; guard < 6; guard++) {
        switch (g_film.phase) {
        case FILM_STAGE:
            if (g_film.frame_ready) return;                           /* one frame ahead at most */
            if (!film_entry_read()) { g_film.frames_held++; return; }      /* its bytes are still on the way: the frame stays */
            film_stage_begin(t0);
            if (g_film.dead || g_film.phase == FILM_STAGE) return;
            break;
        case FILM_STAGE_DMA: {
            uint16_t limit = us_to_ticks(STAGE_END_US);            /* a short entry: wait for it in this V-blank */
            while (dma_busy() && (uint16_t)(om_ut_frc() - t0) < limit)
                ;
            if (dma_busy()) {
                if (g_film.vblank - g_film.dma_vblank > DMA_MAX_VBL) { film_fail(OM_LBG_E_DMA); return; }
                return;
            }
            cache_purge(g_preload.stage, g_film.stage_len);
            if (g_film.vblank == g_film.dma_vblank) {
                g_film.stage_us = (uint32_t)us_since(g_film.dma_frc);
                if (g_film.stage_us > g_film.stage_us_max) g_film.stage_us_max = g_film.stage_us;
            }
            g_film.phase = FILM_DECODE;
            break;
        }
        case FILM_DECODE: {
            uint16_t began = om_ut_frc(), limit = us_to_ticks(DECODE_END_US);
            if (!g_film.decoding) {
                if ((rc = om_lbg_dec_begin(&g_film.decoder, &g_film.play, &g_film.file, g_film.entry, g_film.entry_len,
                                           check && om_lbg_next(&g_film.play, &g_film.file) == 0u)) != OM_OK) {
                    film_fail(rc);
                    return;
                }
                g_film.decoding = 1;
                g_film.decode_us = 0;
            }
            rc = 1;
            while (rc == 1 && (uint16_t)(om_ut_frc() - t0) < limit)
                rc = om_lbg_dec_run(&g_film.decoder, &g_film.play, &g_film.file, 32u);
            g_film.decode_us += (uint32_t)us_since(began);
            if (rc < 0) { film_fail(rc); return; }
            if (rc == 1) { g_film.decodes_split++; return; }
            if (g_film.decode_us > g_film.decode_us_max) g_film.decode_us_max = g_film.decode_us;
            g_film.decoding = 0;
            g_film.phase = FILM_SEND;
            break;
        }
        case FILM_SEND:
            if (g_film.vblank <= g_film.flipped_at || dma_busy()) return;   /* the other bitmap is still on screen */
            if (us_since(t0) > SEND_LAST_US) return;          /* not across V-blank-in (SGL's level 2) */
            bitmap_send(g_film.shown_bitmap ^ 1u);
            g_film.dma_vblank = g_film.vblank;
            g_film.dma_frc = om_ut_frc();
            g_film.phase = FILM_SEND_DMA;
            break;
        case FILM_SEND_DMA:                                      /* finished: seen by film_flip_step */
            if (g_film.vblank - g_film.dma_vblank > DMA_MAX_VBL) film_fail(OM_LBG_E_DMA);
            return;
        default:
            return;
        }
    }
}

/* --- the screen --------------------------------------------------------------------------------------------------- */
static om_ut s_label, s_title[2], s_meta[2], s_step_name[3], s_step_active[3], s_hint, s_status, s_wordmark, s_no_art;
/* the slots in the loading range (ldtext.h): all but the wordmark, which the menu's header shows while online */
static om_ut *const k_range_texts[] = { &s_label, &s_title[0], &s_title[1], &s_meta[0], &s_meta[1], &s_step_name[0], &s_step_name[1],
                                &s_step_name[2], &s_step_active[0], &s_step_active[1], &s_step_active[2], &s_hint, &s_status, &s_no_art };

void om_loading_alloc(void (*alloc)(om_ut *t, int cap, int h))
{
    int label_h = om_uf_height(&om_face_label), hero_h = om_uf_height(&om_face_hero), small_h = om_uf_height(&om_face_small), i;
    uint32_t pool = OM_LDT_BASE, end = OM_LDT_END;
    om_ut_pool_swap(&pool, &end);
    alloc(&s_label, 128, label_h);
    for (i = 0; i < 2; i++) {
        alloc(&s_title[i], 504, hero_h);
        alloc(&s_meta[i], 504, small_h);
    }
    for (i = 0; i < 3; i++) {
        alloc(&s_step_name[i], 176, small_h);                      /* plain, and in progress (with U+2026) */
        alloc(&s_step_active[i], 176, small_h);
    }
    alloc(&s_hint, 168, small_h);
    alloc(&s_status, 504, small_h);
    alloc(&s_no_art, 40, small_h);
    om_ut_pool_swap(&pool, &end);
    alloc(&s_wordmark, om_icon_wordmark_s.w, om_icon_wordmark_s.h);   /* the Aether wordmark (uifont.py WORDMARKS) */
    om_ut_icon(&s_wordmark, &om_icon_wordmark_s);
}

om_ut *om_loading_wordmark(void) { return &s_wordmark; }

typedef struct {
    const om_load_game *game;
    const om_launch_bufs *bufs;
    const om_load_env *env;
    om_load_out *out;
    om_launch_ld launcher;              /* LAUNCHER.BIN's read */
    int state;                          /* LOAD_* */
    int done[3], reached[3];            /* the checklist's steps: shown as done (load_pace), and really done */
    int failed_step, title_lines, leaving, marquee, miss_state, prev_state, crc_frame;
    int raster_frame;                   /* this frame rasterises a message: the film's work waits */
    int tool;                           /* a tool's hand-off: no scream, no checklist, no minimum time */
    uint32_t waited;                    /* frames an unchunked step has waited for time (run after STEP_WAIT_FRAMES) */
    uint32_t last_vbl, scream_vbl, notice_vbl, film_notice, marquee_frames;
    uint32_t shown_vbl, min_shown;      /* the V-blank the screen was fully up (0: not yet), and the minimum time */
    uint32_t fade_vbl;                  /* the V-blank the fade-up began (the screen's first visible frame) */
    int32_t work_q12, bar_q12;          /* the bar's target from the work done, and as last set */
    om_tween cover_in, text_in, bar;
    char notice[64];
    uint16_t txt, dim, faint, acc, acc2, err;
} load_screen;

static int baseline_at(int mid, const om_face *f) { return mid + f->mid; }

static void bar_move(load_screen *scr, int32_t q12, int ease)
{
    const om_box *b = OM_BX(LD_BAR);
    int32_t width = (int32_t)(((b->x1 - b->x0) * q12) >> 12);
    if (ease) om_tween_to(&scr->bar, width, om_anim_frames(250, scr->env->anim, 0, scr->env->fps));
    else om_tween_jump(&scr->bar, width);
}

static void work_done(load_screen *scr, int32_t q12)
{
    scr->work_q12 = q12;
}

static uint32_t shown_for(const load_screen *scr) { return scr->shown_vbl ? om_v2_vblanks() - scr->shown_vbl : 0u; }

static uint32_t scream_from(const load_screen *scr)
{
    uint32_t scream = om_audio_scream_len(), from = scr->min_shown > scream ? scr->min_shown - scream : 0u;
    return from > scr->min_shown * 2u / 3u ? from : scr->min_shown * 2u / 3u;
}

static void load_pace(load_screen *scr)
{
    uint32_t shown = shown_for(scr), gate[3];
    int32_t time_q12 = !scr->shown_vbl ? 0 : shown >= scr->min_shown ? OM_Q : (int32_t)((shown << 12) / scr->min_shown), bar_q12;
    int i;
    gate[0] = scr->min_shown / 3u;
    gate[1] = scream_from(scr);
    gate[2] = scr->min_shown;
    for (i = 0; i < 3; i++)
        if (scr->reached[i] && !scr->done[i] && scr->shown_vbl && shown >= gate[i] && (i == 0 || scr->done[i - 1]))
            scr->done[i] = 1;
    bar_q12 = scr->work_q12 < time_q12 ? scr->work_q12 : time_q12;
    if (bar_q12 != scr->bar_q12) {
        bar_move(scr, bar_q12, bar_q12 == scr->work_q12);
        scr->bar_q12 = bar_q12;
    }
}

static void load_fail(load_screen *scr, int step, const char *prefix, int rc)
{
    om_launch_abort(&scr->launcher);
    scr->failed_step = step;
    scr->state = LOAD_STOPPED;
    scr->out->rc = rc;
    om_msg_rc(scr->out->msg, sizeof scr->out->msg, prefix, om_strerror(rc), rc);
    scr->raster_frame = 1;                                       /* the pill's text is rasterized in this frame's drawing */
}

static void load_step(load_screen *scr, uint16_t t0)
{   /* the launch, one state per call, SD work within the frame's time budget */
    int rc;
    if ((scr->state == LOAD_OPEN || scr->state == LOAD_COMMIT) && us_since(t0) >= CARD_END_US - CARD_STEP_US &&
        scr->waited < STEP_WAIT_FRAMES) {
        scr->waited++;                                   /* this frame has no time left for an unchunked step */
        return;
    }
    scr->waited = 0;
    switch (scr->state) {
    case LOAD_WAIT_FILM:                                     /* one SD file at a time: the background first */
        if (g_preload.phase == PRELOAD_READING) return;
        scr->state = LOAD_BEGIN;
        /* fall through */
    case LOAD_BEGIN:
        if ((rc = om_launch_begin(scr->game->path, scr->game->area, scr->game->flags, &scr->game->opts, scr->bufs, &scr->out->li)) < 0) {
            load_fail(scr, 0, "LAUNCH FAILED: DISC IMAGE PATH ", rc);
            return;
        }
        scr->reached[0] = 1;
        work_done(scr, OM_Q / 3);
        scr->state = LOAD_OPEN;
        return;
    case LOAD_OPEN:
        if ((rc = om_launch_open(&scr->launcher, scr->bufs, &scr->out->li)) < 0) {
            load_fail(scr, 1, "LAUNCH FAILED: LAUNCHER.BIN ", rc);
            return;
        }
        scr->state = LOAD_READ;
        /* fall through */
    case LOAD_READ:
        do {
            rc = om_launch_read(&scr->launcher, scr->bufs, &scr->out->li, READ_PIECE);
        } while (rc > 0 && us_since(t0) + 2500 < CARD_END_US);   /* a 2 KB read starts only if it ends in time */
        if (rc < 0) {
            load_fail(scr, 1, "LAUNCH FAILED: LAUNCHER.BIN ", rc);
            return;
        }
        if (scr->launcher.inf.body_size)                         /* the bar follows the bytes read: 1/3 .. 72 % */
            work_done(scr, OM_Q / 3 + (int32_t)((uint32_t)(OM_Q * 39 / 100) * (scr->launcher.done >> 8) /
                                               ((scr->launcher.inf.body_size >> 8) + 1u)));
        if (rc > 0) return;
        scr->state = LOAD_LOADED;
        return;
    case LOAD_LOADED:                                      /* LAUNCHER.BIN in and its CRC passed */
        scr->reached[1] = 1;
        work_done(scr, OM_Q * 72 / 100);
        scr->state = scr->tool ? LOAD_COMMIT : LOAD_SCREAM;      /* a tool: no scream, no minimum time */
        return;
    case LOAD_SCREAM:
        if (!scr->done[1] || shown_for(scr) < scream_from(scr)) return;
        om_audio_event(OM_AEV_SCREAM);
        scr->scream_vbl = om_v2_vblanks();
        work_done(scr, OM_Q);
        scr->state = LOAD_SCREAMING;
        if (LOAD_DIAG) {
            char line[41], n[12];
            strcpy(line, "SCREAM HOOK AT V");
            strcat(line, om_itoa(n, (int)scr->scream_vbl));
            om_text_put(0, 2, line, 40);
        }
        return;
    case LOAD_SCREAMING:
        if (om_audio_scream_remaining() && om_v2_vblanks() - scr->scream_vbl < SCREAM_MAX_VBL) return;
        scr->reached[2] = 1;
        if (!scr->done[2]) return;                         /* pace(): not before the minimum time */
        scr->state = LOAD_COMMIT;
        return;
    case LOAD_COMMIT:
        scr->notice[0] = 0;
        if (scr->env->loaded) scr->env->loaded(scr->env->ctx, scr->notice, sizeof scr->notice);   /* RECENT.TXT */
        scr->state = scr->notice[0] ? LOAD_NOTICE : LOAD_DONE;
        scr->raster_frame = scr->notice[0] != 0;
        scr->notice_vbl = om_v2_vblanks();
        return;
    case LOAD_NOTICE:                                      /* a RECENT.TXT error shows for a second, then the launch */
        if (om_v2_vblanks() - scr->notice_vbl < NOTICE_VBL) return;
        scr->notice[0] = 0;
        scr->state = LOAD_DONE;
        return;
    default:
        return;
    }
}

static void status_pill(int x0, int y0, int x1, int y1, uint16_t col, int z)
{   /* the menu's toast pill: an opaque rounded bar of three quads */
    om_v1_quad(x0 + 2, y0, x1 - 2, y1, col, 0, 0, z);
    om_v1_quad(x0 + 1, y0 + 1, x1 - 1, y1 - 1, col, 0, 0, z);
    om_v1_quad(x0, y0 + 2, x1, y1 - 2, col, 0, 0, z);
}

static void step_dot(int x, int y, uint16_t col)
{   /* a 6 x 6 rounded dot (mockup: rounded_rectangle radius 2) */
    om_v1_quad(x + 1, y, x + 4, y + 5, col, 0, 0, Z_LD_DECO);
    om_v1_quad(x, y + 1, x + 5, y + 4, col, 0, 0, Z_LD_DECO);
}

static void cover_quad(const load_screen *scr, int16_t q[8])
{
    static const int16_t tall[8] = { 190, 26, 298, 22, 298, 200, 190, 196 };
    static const int16_t sq[8] = { 190, 59, 298, 55, 298, 165, 190, 161 };
    static const int8_t extra[8] = { 0, 3, 0, -6, 0, 6, 0, -3 };   /* the tilt still settling at the start */
    const int16_t *corners = scr->game->square ? sq : tall;
    int32_t rest = OM_Q - om_tween_value(&scr->cover_in), dx = (om_anim_dist(OM_LD_SLIDE, scr->env->anim) * rest) >> 12;
    int i;
    for (i = 0; i < 8; i++)
        q[i] = (int16_t)(corners[i] + ((i & 1) ? (extra[i] * rest) >> 12 : dx));
}

static void load_draw_cover(load_screen *scr)
{
    uint32_t tex;
    int w, h, tall, have = scr->game->art && om_art_hero(&tex, &w, &h, &tall), i;
    int16_t q[8], r[8];
    (void)i;
    if (scr->tool && !scr->game->art) return;                   /* a tool with no game (Settings): no cover, no slab */
    cover_quad(scr, q);
    om_v1_clip(0, 0, 319, OM_BX(LD_REFL)->y1, Z_LD_REFLCLIP);
    if (have) {
        if (s_refl_tex_w == w) {
            int band;
            for (band = 0; band < REFL_BANDS; band++) {
                int y0 = band * REFL_BAND_H, y1 = y0 + REFL_BAND_H;
                r[0] = q[6]; r[1] = (int16_t)(q[7] + 1 + y0);          /* A, B: the band's top (texture row 0) */
                r[2] = q[4]; r[3] = (int16_t)(q[5] + 1 + y0);
                r[4] = q[4]; r[5] = (int16_t)(q[5] + y1);              /* C, D: its bottom */
                r[6] = q[6]; r[7] = (int16_t)(q[7] + y1);
                om_v1_distorted_bank(r, REFL_TEX + (uint32_t)(y0 * w), w, REFL_BAND_H,
                                     (uint16_t)(REFL_PRIORITY_REG | ((uint32_t)band << 11) | REFL_COLOUR_BANK), OM_V1_CLIP, Z_LD_REFL);
            }
        }
        om_v1_distorted(q, tex, w, h, 0, 0, 0, Z_LD_COVER);
    } else {                                                         /* NO ART: the menu's placeholder card, tilted */
        uint16_t fill = om_c555_rgb(0x282830), edge = om_c555_rgb(0x78788C);
        int16_t outer[8], inner[8];
        static const int8_t in3[8] = { 3, 3, -3, 3, -3, -3, 3, -3 };
        for (i = 0; i < 8; i++) { outer[i] = (int16_t)(q[i] + in3[i]); inner[i] = (int16_t)(q[i] + in3[i] * 5 / 3); }
        om_v1_poly4(q, fill, 0, 0, Z_LD_COVER);                       /* no reflection: an opaque slab, not a card */
        om_v1_poly4(outer, edge, 0, 0, Z_LD_COVER);
        om_v1_poly4(inner, fill, 0, 0, Z_LD_COVER);
        om_ut_text(&s_no_art, OM_FACE_SMALL, "NO ART", 0);
        om_ut_colors(&s_no_art, om_c555_rgb(0xC8C8D2), fill, 256);
        om_ut_draw_base(&s_no_art, (q[0] + q[2] + 1 - s_no_art.w) / 2, (q[1] + q[7]) / 2 + 4, 0, Z_LD_NO_ART);
    }
    om_v1_line(q[0], q[1], q[2], q[3], om_c555_rgb(0x9AA6B8), 0, Z_LD_EDGE);   /* the top edge's highlight (alpha 90) */
}

static void load_draw_text(load_screen *scr)
{
    const om_box *title = OM_BX(LD_TITLE), *m1 = OM_BX(LD_META1), *m2 = OM_BX(LD_META2);
    uint16_t fade = (uint16_t)om_tween_value(&scr->text_in), paper_label = g_paper[PAPER_LABEL], paper_title = g_paper[PAPER_TITLE], paper_meta = g_paper[PAPER_META],
             paper_steps = g_paper[PAPER_STEPS], paper_hint = g_paper[PAPER_HINT], paper_brand = g_paper[PAPER_BRAND];
    int i, base;
    /* NOW LOADING + the accent underline */
    om_ut_colors(&s_label, scr->acc2, paper_label, 256);
    om_ut_draw_base(&s_label, OM_BX(LD_LABEL)->x0, OM_LD_LABEL_BASE, 0, Z_LD_TEXT);
    om_v1_quad(OM_BX(LD_ULINE)->x0, OM_BX(LD_ULINE)->y0, OM_BX(LD_ULINE)->x1, OM_BX(LD_ULINE)->y1, scr->acc, 0, 0, Z_LD_DECO);
    /* the title (fades in, 200 ms), at most two lines; a line wider than the box marquees */
    for (i = 0; i < scr->title_lines; i++) {
        om_ut *slot = &s_title[i];
        int32_t period = om_marquee_period(slot->full_w, om_box_w(OM_B_LD_TITLE));
        int32_t offset = scr->marquee && period && slot->w == slot->full_w ? om_marquee_off(scr->marquee_frames, slot->full_w, om_box_w(OM_B_LD_TITLE),
                                                                               scr->env->fps) : 0;
        om_ut_colors(slot, scr->txt, paper_title, fade);
        om_ut_draw_box(slot, title->x0, title->x1, OM_LD_TITLE_BASE + i * OM_LD_TITLE_LH, 0, offset, scr->marquee ? period : 0, 0,
                       i ? Z_LD_TITLE2 + 1 : Z_LD_TITLE1 + 1, i ? Z_LD_TITLE2 : Z_LD_TITLE1);
    }
    for (i = 0; i < 2; i++) {
        om_ut *slot = &s_meta[i];
        const om_box *b = i ? m2 : m1;
        int32_t period = om_marquee_period(slot->full_w, om_box_w(OM_B_LD_META1));
        int32_t offset = scr->marquee && period && slot->w == slot->full_w ? om_marquee_off(scr->marquee_frames, slot->full_w, om_box_w(OM_B_LD_META1),
                                                                               scr->env->fps) : 0;
        om_ut_colors(slot, scr->dim, paper_meta, fade);
        om_ut_draw_box(slot, b->x0, b->x1, baseline_at(OM_LD_META_MID + i * OM_LD_META_LH, &om_face_small), 0, offset,
                       scr->marquee ? period : 0, 0, i ? Z_LD_META2 + 1 : Z_LD_META1 + 1, i ? Z_LD_META2 : Z_LD_META1);
    }
    /* the checklist: a dot fills when its step has really completed (a tool's hand-off has none) */
    for (i = 0; i < (scr->tool ? 0 : 3); i++) {
        int mid = OM_LD_STEP_MID + i * OM_LD_STEP_H, active = !scr->done[i] && (i == 0 || scr->done[i - 1]);
        om_ut *name = active && scr->state != LOAD_STOPPED ? &s_step_active[i] : &s_step_name[i];   /* in progress: with U+2026 */
        uint16_t dot = scr->done[i] ? scr->acc : scr->failed_step == i && scr->state == LOAD_STOPPED ? scr->err
                    : active ? om_ui_mix(paper_steps, scr->acc2, 120) : om_ui_mix(paper_steps, scr->acc2, 60);
        step_dot(OM_BX(LD_DOTS)->x0, mid - 3, dot);
        om_ut_colors(name, scr->done[i] ? scr->dim : active ? scr->txt : scr->faint, paper_steps, 256);
        om_ut_draw_base(name, OM_BX(LD_STEPS)->x0, baseline_at(mid, &om_face_small), 0, Z_LD_TEXT);
    }
    {   /* the progress bar: track (white at 40/255 over the background), the eased fill and its knob */
        const om_box *b = OM_BX(LD_BAR);
        int fill_end = b->x0 + (int)om_tween_value(&scr->bar);
        om_v1_quad(b->x0, b->y0 + 1, b->x1, b->y1 - 1, om_ui_mix(paper_steps, 0xFFFF, 40), 0, 0, Z_LD_DECO + 1);
        if (fill_end > b->x0) om_v1_quad(b->x0, b->y0 + 1, fill_end, b->y1 - 1, scr->acc, 0, 0, Z_LD_DECO);
        om_v1_quad(fill_end - 5, b->y0 + 1, fill_end, b->y1 - 1, scr->acc2, 0, 0, Z_LD_DECO - 1);
        om_v1_quad(fill_end - 4, b->y0, fill_end - 1, b->y1, scr->acc2, 0, 0, Z_LD_DECO - 1);
    }
    /* the hint row: a failure (red pill, rc, until a press), a notice, or the cancel hint */
    base = baseline_at(OM_LD_HINT_MID, &om_face_small);
    {
        const om_box *h = OM_BX(LD_STATUS);
        const char *msg = 0;
        char film_msg[64];
        if (scr->state == LOAD_STOPPED)
            msg = scr->out->msg;
        else if (scr->notice[0])
            msg = scr->notice;
        else if (scr->film_notice > 1u && g_film.rc) {                     /* non-fatal: the screen runs on without it */
            om_msg_rc(film_msg, sizeof film_msg, "BACKGROUND: LOADBG.BIN ", om_strerror(g_film.rc), g_film.rc);
            msg = film_msg;
        }
        if (msg && msg[0]) {
            uint16_t pill = scr->state == LOAD_STOPPED ? om_c555_rgb(0x5A1E1E) : om_ui_mix(paper_hint, scr->txt, 30);
            int32_t period, offset;
            om_ut_text(&s_status, OM_FACE_SMALL, msg, -(om_box_w(OM_B_LD_STATUS) - 12));
            period = om_marquee_period(s_status.full_w, om_box_w(OM_B_LD_STATUS) - 12);
            offset = period && s_status.w == s_status.full_w ? om_marquee_off(scr->marquee_frames, s_status.full_w,
                                                                       om_box_w(OM_B_LD_STATUS) - 12, scr->env->fps) : 0;
            status_pill(h->x0, h->y0 + 1, h->x1, h->y1 - 1, pill, Z_LD_PILL);
            om_ut_colors(&s_status, scr->txt, pill, 256);
            om_ut_draw_box(&s_status, h->x0 + 6, h->x1 - 6, base, 0, offset, period, 0, Z_LD_STATUS + 1, Z_LD_STATUS);
        } else {
            om_ut_colors(&s_hint, om_ui_mix(paper_hint, scr->txt, 110), paper_hint, 256);
            om_ut_draw_base(&s_hint, OM_BX(LD_HINT)->x0, base, 0, Z_LD_TEXT);
        }
    }
    /* the footer: the logo and the Aether wordmark (om_icon_wordmark_s: cap rows 1..7, centred on the brand line) */
    om_logo_draw_footer(OM_BX(LD_LOGO)->x0, OM_BX(LD_LOGO)->y0, Z_LD_TEXT);   /* its own 22x15 logo */
    om_ut_colors(&s_wordmark, scr->txt, paper_brand, 256);
    om_ut_draw(&s_wordmark, OM_BX(LD_BRAND)->x0, OM_LD_BRAND_MID - 4, 0, Z_LD_TEXT);
}

static uint32_t s_mark_max[4];            /* fake build: the worst time to the end of upload / decode / cover / text, us */
static void frame_mark(const load_screen *scr, int i, uint16_t t0)
{
    uint32_t us;
    if (!LOAD_DIAG || scr->crc_frame) return;
    us = (uint32_t)us_since(t0);
    if (us > s_mark_max[i]) s_mark_max[i] = us;
}

static void diag_lines(const load_screen *scr)
{
    char line[41], n[12];
    if (!LOAD_DIAG) return;
    strcpy(line, "LD F");
    strcat(line, om_itoa(n, (int)g_film.play.frame));
    strcat(line, " V");
    strcat(line, om_itoa(n, (int)om_v2_vblanks()));
    strcat(line, " M");
    strcat(line, om_itoa(n, (int)scr->out->misses));
    if (scr->out->misses) {
        strcat(line, "@S");
        strcat(line, om_itoa(n, scr->miss_state));
    }
    strcat(line, " L");
    strcat(line, om_itoa(n, (int)g_film.loops));
    strcat(line, " C");
    strcat(line, om_itoa(n, (int)(scr->out->draw_us / 100u)));
    strcat(line, "/");
    strcat(line, om_itoa(n, (int)(scr->out->frame_us / 100u)));
    strcat(line, " S");
    strcat(line, om_itoa(n, scr->state));
    if (g_film.loops && !g_film.rc)                          /* frame 0's CRC-32 checked on the first wrap */
        strcat(line, " CRC OK");
    om_text_put(0, 0, line, 40);
    strcpy(line, "LBG ");
    strcat(line, om_itoa(n, (int)g_preload.got));
    strcat(line, " B");
    strcat(line, om_itoa(n, (int)g_preload.took_vbl));
    strcat(line, " RC");
    strcat(line, om_itoa(n, g_film.rc));
    strcat(line, " H");
    strcat(line, om_itoa(n, (int)g_film.frames_held));
    strcat(line, " K");                                  /* one frame's DMA, timed blocking; worst staging DMA; decode */
    strcat(line, om_itoa(n, (int)(g_film.send_alone_us / 100u)));
    strcat(line, " G");
    strcat(line, om_itoa(n, (int)(g_film.stage_us_max / 100u)));
    strcat(line, " D");
    strcat(line, om_itoa(n, (int)(g_film.decode_us_max / 100u)));
    strcat(line, " S");                                  /* decodes split over V-blanks, V-blanks late */
    strcat(line, om_itoa(n, (int)g_film.decodes_split));
    strcat(line, "/");
    strcat(line, om_itoa(n, (int)g_film.vblanks_late));
    om_text_put(0, 1, line, 40);
    if (scr->state < LOAD_SCREAMING) {                       /* V-blanks since the launch (A): fade-up, up, first flip */
        strcpy(line, "T VIS");
        strcat(line, om_itoa(n, (int)(scr->fade_vbl - g_preload.began_vbl)));
        strcat(line, " UP");
        strcat(line, om_itoa(n, scr->shown_vbl ? (int)(scr->shown_vbl - g_preload.began_vbl) : -1));
        strcat(line, " ANIM");
        strcat(line, om_itoa(n, g_film.first_flip_vbl ? (int)(g_film.first_flip_vbl - g_preload.began_vbl) : -1));
        strcat(line, " F");
        strcat(line, om_itoa(n, (int)g_film.frames_shown));
        strcat(line, " PRE");                            /* KB the panel's early read brought in */
        strcat(line, om_itoa(n, (int)(g_preload.early_bytes / 1024u)));
        strcat(line, " W");                              /* LW bytes found overwritten (rewinds) */
        strcat(line, om_itoa(n, (int)g_preload.lwram_lost));
        om_text_put(0, 2, line, 40);
    }
}

static void load_frame(void *ctx)
{
    load_screen *scr = (load_screen *)ctx;
    uint16_t t0 = om_ut_frc();
    uint32_t vblank = om_v2_vblanks();
    Uint16 pressed, held;
    if (scr->last_vbl && vblank - scr->last_vbl > 1u) {
        if (scr->crc_frame)                                /* the fake build's one-off CRC-32 of the wrap: counted apart */
            scr->out->crc_misses += vblank - scr->last_vbl - 1u;
        else {
            if (!scr->out->misses) scr->miss_state = scr->prev_state;      /* the state the slow frame was in */
            scr->out->misses += vblank - scr->last_vbl - 1u;
        }
    }
    scr->crc_frame = 0;
    scr->prev_state = scr->leaving ? 100 + scr->state : scr->state;
    scr->last_vbl = vblank;
    scr->out->frames++;
    film_try_start();
    if (LOAD_DIAG && g_film.started && !g_film.loops && g_film.phase == FILM_DECODE && om_lbg_next(&g_film.play, &g_film.file) == 0u)
        scr->crc_frame = 1;                                /* this frame checks the wrap's CRC-32 (~10 ms, fake only) */
    film_flip_step();                                      /* first: a finished frame is flipped to at its V-blank */
    frame_mark(scr, 0, t0);
    pressed = om_pad_poll();
    held = om_pad_held();
    if (!scr->leaving) {
        if (scr->state == LOAD_STOPPED) {
            if (pressed || om_pad_soft_reset(held)) {          /* any press, the cancel combination too: the rc stays named */
                scr->out->result = OM_LOAD_FAILED;
                scr->leaving = 1;
            }
        } else if (scr->state < LOAD_COMMIT && om_pad_soft_reset(held)) {   /* A+B+C+Start: cancel, any time before the
                                                                        * fade-out that precedes the hand-off */
            om_launch_abort(&scr->launcher);
            if (g_preload.phase == PRELOAD_READING) preload_fail(OM_E_FIELD);
            scr->out->result = OM_LOAD_CANCEL;
            scr->leaving = 1;
        } else if (scr->state == LOAD_DONE) {
            scr->out->result = OM_LOAD_HANDOFF;
            scr->leaving = 1;
        }
    }
    /* the SD work next, so the launch is never starved by the background: the preload (one file open at a time),
     * then the launch; a step completed now shows from the next frame */
    if (g_preload.phase == PRELOAD_READING)                                /* the loop waits for its bytes: more of the frame for them */
        preload_step(film_busy() ? CARD_END_US : CARD_END_IDLE_US, t0);
    else if (!scr->leaving && scr->state != LOAD_STOPPED && scr->state != LOAD_DONE)
        load_step(scr, t0);
    if (g_preload.phase == PRELOAD_DONE && !scr->leaving) preload_copy_step(CARD_END_US, t0);   /* LW's copy for LAUNCHER.BIN (om_lbp) */
    if (scr->state != LOAD_STOPPED) load_pace(scr);
    frame_mark(scr, 1, t0);
    if (!scr->raster_frame)
        film_work(LOAD_DIAG && g_film.loops == 0u, t0);      /* stage, decode, transfer (fake: the wrap's CRC) */
    scr->raster_frame = 0;
    if (g_film.rc && !scr->film_notice) scr->film_notice = FILM_NOTICE_FRAMES;   /* before or after the loop starts */
    om_tween_step(&scr->cover_in);
    om_tween_step(&scr->text_in);
    om_tween_step(&scr->bar);
    scr->marquee_frames++;
    if (scr->film_notice > 1u) scr->film_notice--;
    {
        uint16_t drawing_from = om_ut_frc();
        om_v1_begin();
        om_v1_set_safe(&g_om_safe);                      /* the loading screen follows the Safe area */
        om_v2_set_safe(&g_om_safe);
        load_draw_cover(scr);
        frame_mark(scr, 2, t0);
        load_draw_text(scr);
        om_v1_set_safe(NULL);
        om_v2_set_safe(NULL);
        frame_mark(scr, 3, t0);
        if ((uint32_t)us_since(drawing_from) > scr->out->draw_us && !scr->crc_frame) scr->out->draw_us = (uint32_t)us_since(drawing_from);
    }
    {
        uint32_t us = (uint32_t)us_since(t0);
        if (us > scr->out->frame_us && !scr->crc_frame) scr->out->frame_us = us;
    }
    diag_lines(scr);
}

void om_loading_run(const om_load_game *game, const om_launch_bufs *bufs, const om_load_env *env, om_load_out *out)
{
    static load_screen scr;
    char line1[160], line2[160];
    int i;
    memset(&scr, 0, sizeof scr);
    memset(out, 0, sizeof *out);
    memset(&g_film, 0, sizeof g_film);
    memset(s_mark_max, 0, sizeof s_mark_max);
    scr.game = game; scr.bufs = bufs; scr.env = env; scr.out = out;
    scr.launcher.fd = -1;
    scr.failed_step = -1;
    scr.state = LOAD_WAIT_FILM;
    scr.tool = game->label != NULL;
    scr.marquee = env->anim != OM_ANIM_OFF;
    scr.txt = env->sty->txt;
    scr.acc = env->sty->acc;
    scr.acc2 = env->sty->acc2;
    scr.err = env->sty->err;
    if (LOAD_DIAG)                                      /* the menu's own diagnostic rows */
        for (i = 24; i < 28; i++) om_text_put(0, i, "", 40);
    for (i = 0; i < (int)(sizeof k_range_texts / sizeof k_range_texts[0]); i++) {   /* the range's other tenants wrote it since */
        k_range_texts[i]->key = 0;
        k_range_texts[i]->lut_ok = 0;
        k_range_texts[i]->blut_ok = 0;
    }
    {
        uint32_t v0 = om_v2_vblanks();
        while (g_preload.phase == PRELOAD_READING && om_v2_vblanks() - v0 < 120u) {
            preload_step(15000, om_ut_frc());
            film_try_start();
            if (g_film.started || g_film.dead) break;
        }
    }
    /* the screen is black (the menu faded out): set it up. NBG2 first: the menu's panels go at once, not 8 cells a
     * frame (om_v2_rects_end's budget would take ~50 frames to clear them) */
    {
        int16_t q[8];
        om_tween_jump(&scr.cover_in, OM_Q);
        cover_quad(&scr, q);
        om_v2_set_safe(&g_om_safe);                      /* the shadow follows the mapped cover */
        om_v2_rects_begin();
        om_v2_rect(1, 1, 0, 0, 0, 0);
        om_v2_rect(1, 1, 0, 0, 0, 0);
        if (scr.tool && !game->art)
            om_v2_rect(1, 1, 0, 0, 0, 0);                /* no cover: no shadow */
        else
            om_v2_rect(q[0] + 4, q[3] + 8, q[2] + 4 > 302 ? 302 : q[2] + 4, q[5] + 6 > 206 ? 206 : q[5] + 6,
                       OM_V2_COL_SHADOW, 1);
        om_v2_rect(1, 1, 0, 0, 0, 0);
        om_v2_rects_end();
        om_v2_rects_flush();
        om_v2_set_safe(NULL);
    }
    film_try_start();
    if (!g_film.started) film_none();
    papers_sample();
    scr.dim = om_ui_mix(g_paper[PAPER_META], scr.txt, 160);             /* mockup (150,165,190) over the scrim */
    scr.faint = om_ui_mix(g_paper[PAPER_STEPS], scr.txt, 110);
    om_ut_budget_us(1 << 30);                            /* black: rasterize everything now */
    om_ut_text_tracked(&s_label, OM_FACE_LABEL, game->label ? game->label : "NOW LOADING", OM_LD_TRACK8);
    scr.title_lines = om_title_wrap(&om_face_hero, game->title, om_box_w(OM_B_LD_TITLE), line1, sizeof line1, line2, sizeof line2);
    om_ut_text(&s_title[0], OM_FACE_HERO, line1, scr.marquee ? -om_box_w(OM_B_LD_TITLE) : om_box_w(OM_B_LD_TITLE));
    om_ut_text(&s_title[1], OM_FACE_HERO, line2, scr.marquee ? -om_box_w(OM_B_LD_TITLE) : om_box_w(OM_B_LD_TITLE));
    om_ut_text(&s_meta[0], OM_FACE_SMALL, game->meta1, scr.marquee ? -om_box_w(OM_B_LD_META1) : om_box_w(OM_B_LD_META1));
    om_ut_text(&s_meta[1], OM_FACE_SMALL, game->meta2, scr.marquee ? -om_box_w(OM_B_LD_META2) : om_box_w(OM_B_LD_META2));
    om_ut_text(&s_hint, OM_FACE_SMALL, "Hold A+B+C+Start to cancel", 0);
    for (i = 0; i < 3; i++) {
        char s[40];
        strcpy(s, k_step[i]);
        om_ut_text(&s_step_name[i], OM_FACE_SMALL, s, 0);
        strcat(s, "\xE2\x80\xA6");                       /* "..." as one glyph: the step in progress */
        om_ut_text(&s_step_active[i], OM_FACE_SMALL, s, 0);
    }
    if (game->art) {                                        /* the translucent reflection, built while black */
        uint32_t tex;
        int w, h, tall;
        if (om_art_hero(&tex, &w, &h, &tall))
            reflection_build(tall ? (int)REFL_ROWS_TALL : (int)REFL_ROWS_SQUARE, tall);
    } else
        s_refl_tex_w = 0;
    reflection_blend(1);
    om_tween_run(&scr.cover_in, 0, OM_Q, om_anim_frames(300, env->anim, 0, env->fps));
    om_tween_run(&scr.text_in, 0, 256, om_anim_frames(200, env->anim, 0, env->fps));
    om_tween_jump(&scr.bar, 0);
    scr.min_shown = env->fps == 5000u ? MIN_SHOWN_PAL : MIN_SHOWN_NTSC;
    work_done(&scr, OM_Q / 20);                           /* a sliver: the screen is up, nothing done yet */
    {
        uint32_t v0 = om_v2_vblanks();
        int k;
        while (g_film.started && !g_film.dead && g_preload.phase == PRELOAD_READING && !film_entry_read() && om_v2_vblanks() - v0 < 60u)
            preload_step(15000, om_ut_frc());
        for (k = 0; k < 8 && g_film.started && !g_film.dead && g_film.phase != FILM_SEND && film_entry_read(); k++)
            film_work(0, om_ut_frc());
        if (g_film.started && !g_film.dead && g_film.phase == FILM_SEND) {
            if (dma_wait() == OM_OK) {
                bitmap_send(g_film.shown_bitmap ^ 1u);
                if (dma_wait() == OM_OK) {
                    g_film.frame_ready = 1;                      /* film_flip_step flips to it at the first frame */
                    g_film.phase = FILM_STAGE;
                } else
                    film_fail(OM_LBG_E_DMA);
            } else
                film_fail(OM_LBG_E_DMA);
        }
    }
    om_v1_begin();
    slSynch();                                           /* the setup ended mid-frame: start the loop on a V-blank */
    scr.fade_vbl = om_v2_vblanks();
    om_fade_in(LOAD_FADE_MASK, LOAD_FADE_MS, env->anim, load_frame, &scr);
    scr.shown_vbl = om_v2_vblanks();                          /* fully faded up: the minimum time starts */
    if (!scr.shown_vbl) scr.shown_vbl = 1;
    while (!scr.leaving) {
        load_frame(&scr);
        slSynch();
    }
    if (out->result != OM_LOAD_HANDOFF)                  /* a hand-off keeps the eye up: LAUNCHER.BIN continues it */
        om_fade_out(LOAD_FADE_MASK, LOAD_FADE_MS, env->anim, load_frame, &scr);
    out->bg_frames = g_film.frames_shown;
    out->bg_wraps = g_film.loops;
    out->bg_held = g_film.frames_held;
    out->bg_rc = g_film.rc;
    out->bg_late = g_film.vblanks_late;
    out->pre_vbl = g_preload.phase == PRELOAD_DONE ? g_preload.took_vbl : 0;
    if (g_preload.phase == PRELOAD_READING) preload_fail(OM_E_FIELD);          /* never leave the file open */
    if (LOAD_DIAG)                                      /* the menu's header shows again: its rows are cleared */
        for (i = 0; i < 3; i++) om_text_put(0, i, "", 40);
    slZoomNbg1(toFIXED(1.0), toFIXED(1.0));              /* the menu's NBG1 is 1:1 */
    reflection_blend(0);                                        /* sprite color calculation off: the menu's VDP2 state */
    if (film_bitmaps_end() != OM_OK && out->result != OM_LOAD_CANCEL) {   /* level 0 still writing: */
        out->result = OM_LOAD_FAILED;                    /* never hand off over it */
        out->rc = OM_LBG_E_DMA;
        om_msg_rc(out->msg, sizeof out->msg, "LAUNCH STOPPED: BACKGROUND ", om_strerror(OM_LBG_E_DMA), OM_LBG_E_DMA);
    }
    if (out->result == OM_LOAD_HANDOFF) preload_publish();   /* the file for LAUNCHER.BIN (loadbg.h om_lbp), or none */
}
