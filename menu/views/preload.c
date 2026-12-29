/* menu/views/preload.c -- LOADBG.BIN, the loading screen's film, read ahead a piece at a time: first into the arena in
 * HWRAM, then into sound RAM, LWRAM and the music's sound RAM (loadbg.h). BSD-3-Clause. */
#include "preload.h"
#include <string.h>
#include "audio.h"
#include "loadbg.h"
#include "loading.h"
#include "om_fmt.h"
#include "pad.h"
#include "satiator.h"
#include "sd.h"
#include "vdp2theme.h"
#ifdef OMSAT_FAKECARD
#include "fakesat.h"                 /* the --pglong-script marker */
#endif

#define TABLES_LEN     (12u * OM_LBG_MAX_H + 24u)   /* 2,712 B: the row table (its write addresses retargeted per
                                                * transfer), the 2-entry staging table */

#define TABLE_ALIGN   4096u
#define MUSIC_FADE_VBL    36u              /* at most 600 ms after the launch for the music's fade */
#define HASH_START   2166136261u       /* FNV-1a offset basis; the prime is 16777619 */

typedef char lwram_part_fits[(OM_LW_LBG_MAX == OM_LBG_LW_LEN && OM_LW_LBG + OM_LW_LBG_MAX == OM_LW_HANDOFF &&
                          OM_LW_LBG >= OM_LW_STAGE && OM_LW_LBG + OM_LW_LBG_MAX <= OM_LW_STAGE + OM_LW_STAGE_MAX) ? 1
                              : -1];
preload g_preload;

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

void preload_fail(int rc)
{
    if (g_preload.fd >= 0) s_close(g_preload.fd);
    g_preload.fd = -1;
    g_preload.rc = rc;
    g_preload.phase = PRELOAD_FAILED;
}

static int early_read_held(uint8_t *arena, uint32_t cap)
{
    return g_preload.early && (g_preload.phase == PRELOAD_READING || g_preload.phase == PRELOAD_DONE) &&
        g_preload.arena == arena && g_preload.arena_len == cap;
}

void om_loading_preload_begin(uint8_t *arena, uint32_t cap)
{
    if (early_read_held(arena, cap)) {
        lwram_verify();                 /* the LW bytes, unless overwritten since */
        g_preload.early = 0;             /* adopt the panel's read; it goes on from where it stopped */
        g_preload.copied = 0; /* LW's copy for the launcher (loadbg.h om_lbp) is made during this launch */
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

int om_loading_preload_lw_held(void) { return g_preload.early && (g_preload.phase == PRELOAD_READING ||
                                                                  g_preload.phase == PRELOAD_DONE) && lwram_read(); }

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

void preload_step(int32_t budget_us, uint16_t t0)
{
    int steps = 0;
    if (g_preload.phase != PRELOAD_READING) return;
    if (g_preload.early && g_preload.file_len && g_preload.got >= early_read_end()) return;   /* the early part is in */
    if (g_preload.fd < 0 && g_preload.file_len) {                          /* a paused read goes on */
        if ((g_preload.fd = om_sd_open(OM_PATH_LOADBG)) < 0) { int rc = g_preload.fd; g_preload.fd = -1;
                                                               preload_fail(rc); return; }
        g_preload.file_pos = 0;
    } else if (g_preload.fd < 0) {
        static uint32_t head[20];                               /* 80 B, 4-aligned (om_sd_read_at) */
        const uint8_t *header = (const uint8_t *)head;
        uint32_t size, pixels_len;
        int rc;
        if ((rc = om_sd_size(OM_PATH_LOADBG, &size)) < 0) { preload_fail(rc); return; }
        if (size < 592u) { preload_fail(OM_E_SHORT); return; }
        if ((g_preload.fd = om_sd_open(OM_PATH_LOADBG)) < 0) { rc = g_preload.fd; g_preload.fd = -1; preload_fail(rc);
                                                               return; }
        g_preload.file_pos = 0;
        if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, 0, head, sizeof head)) != 0) { preload_fail(rc);
                                                                      return; }
        g_preload.width = om_be16(header + 64);
        g_preload.height = om_be16(header + 66);
        if (!g_preload.width || !g_preload.height || g_preload.width > OM_LBG_MAX_W ||
            g_preload.height > OM_LBG_MAX_H) { preload_fail(OM_LBG_E_INFO); return; }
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
        /* the file's HWRAM part */
        g_preload.hwram_len = (g_preload.arena_len - pixels_len - STAGE_LEN - 8u - TABLE_ALIGN - TABLES_LEN - 8u) & ~3u;
        {
            uint8_t *gap = g_preload.stage + STAGE_LEN + 8u, *tail = g_preload.file + g_preload.hwram_len;
            g_preload.bounce = (uint32_t)((uint8_t *)g_preload.rows_table - gap) >= READ_PIECE ? gap
                         : (uint32_t)(g_preload.arena + g_preload.arena_len - tail) >= READ_PIECE ? tail : 0;
            /* never */
            if (!g_preload.bounce || ((uintptr_t)g_preload.bounce & 3u)) { preload_fail(OM_LBG_E_INFO); return; }
        }
        if (size > g_preload.hwram_len &&
            size - g_preload.hwram_len > OM_LBG_SR2_V0 + OM_LBG_SR2_LEN) { preload_fail(OM_E_RANGE); return; }
        g_preload.file_len = size;
    }
    for (;;) {
        uint32_t n = g_preload.file_len - g_preload.got;
        int32_t expect_us = g_preload.got < g_preload.hwram_len ? 2500 : 5000, now = frc_us_since(t0);
        uint16_t step_frc;
        int rc;
        if (g_preload.got >= g_preload.file_len) break;
        if (g_preload.early && g_preload.got >= early_read_end()) break; /* not the music's region before the launch */
        if (g_preload.last_step_us > expect_us) expect_us = g_preload.last_step_us;
        if (now + expect_us >= budget_us && (steps || (now >= 2000 && now + expect_us >= 15500))) break;
        step_frc = om_ut_frc();
        if (n > READ_PIECE) n = READ_PIECE;
        if (g_preload.got < g_preload.hwram_len) {                               /* straight into the HWRAM part */
            if (n > g_preload.hwram_len - g_preload.got) n = g_preload.hwram_len - g_preload.got;
            if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, g_preload.got, g_preload.file + g_preload.got,
                                     n)) != 0) { preload_fail(rc); return; }
        } else if (om_lbg_lw(g_preload.got - g_preload.hwram_len)) {             /* into LWRAM, any time; hashed */
            uint32_t at = g_preload.got - g_preload.hwram_len;
            uint8_t *dest = FILE_LWRAM + (at - OM_LBG_LW_V0);
            if (n > OM_LBG_SR2_V0 - at) n = OM_LBG_SR2_V0 - at;   /* never across the regions */
            om_lw_lbg_seal = 0;                                   /* over POPUP.BIN's place (popup.c) */
            if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, g_preload.got, dest,
                                     n)) != 0) { preload_fail(rc); return; }
            g_preload.lwram_hash = hash_add(g_preload.lwram_hash, dest, n);
        } else {                                                  /* via the staging buffer into sound RAM */
            uint32_t at = g_preload.got - g_preload.hwram_len;
            /* never write sound RAM with the 68000 running */
            if (!g_preload.sound_borrowed && !om_audio_sndram_free_ok()) {
                if ((rc = om_audio_sndram_borrow()) != 0) { preload_fail(rc); return; }
            }
            if (!g_preload.sound_borrowed && om_lbg_sr_music(at)) {
                                     /* the music region only once the music has faded
                                      * (om_audio_music_faded) or MUSIC_FADE_VBL V-blanks have passed,
                                          whichever is first */
                if (!om_audio_music_faded() && om_v2_vblanks() - g_preload.began_vbl < MUSIC_FADE_VBL) return;
                if ((rc = om_audio_sndram_borrow()) != 0) { preload_fail(rc); return; }
                g_preload.sound_borrowed = 1;
            }
            if (n > om_lbg_region_end(at) - at) n = om_lbg_region_end(at) - at;   /* never across the regions */
            if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, g_preload.got, g_preload.bounce,
                                     n)) != 0) { preload_fail(rc); return; }
            if (n & 1u) g_preload.bounce[n] = 0;
            sound_write(at, g_preload.bounce, (n + 1u) & ~1u);
        }
        g_preload.got += n;
        g_preload.last_step_us = frc_us_since(step_frc);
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

void om_loading_preload_tick_vb(uint16_t t0, uint32_t vb0, uint32_t nvbl)   /* every static-panel frame: -O2 */
{
    uint32_t end_us = nvbl * 16683u - 700u, spent_us = (uint32_t)frc_us_since(t0);
    uint16_t prev = om_ut_frc();
    while (g_preload.phase == PRELOAD_READING) {
        uint32_t before = g_preload.got, vblanks_us = (om_v2_vblanks() - vb0) * 16683u;
        /* as preload_step's own floor */
        uint32_t expect_us = (uint32_t)(g_preload.last_step_us > 2500 ? g_preload.last_step_us : 2500);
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

static __attribute__((noinline, optimize("Os"))) uint32_t lwram_len(void)
{   /* the file's bytes in the LW region */
    uint32_t after_hwram = g_preload.file_len > g_preload.hwram_len ? g_preload.file_len - g_preload.hwram_len : 0u;
    return after_hwram <= OM_LBG_LW_V0 ? 0u : after_hwram - OM_LBG_LW_V0 > OM_LBG_LW_LEN ? OM_LBG_LW_LEN
        : after_hwram - OM_LBG_LW_V0;
}

static __attribute__((noinline, optimize("Os"))) int copy_piece(void)
{   /* one 2 KB piece of LW to OM_LBP_LW, 16-bit writes; 1 = done with the piece, 0 = cannot now */
    uint32_t len = lwram_len(), piece, k;
    const uint8_t *src;
    volatile uint16_t *d;
    if (g_preload.phase != PRELOAD_DONE || g_preload.copy_failed || g_preload.copied >= len) return 0;
    /* SR2 would reach OM_LBP_LW: never over it */
    if (g_preload.file_len - g_preload.hwram_len > OM_LBG_SR2_V0 + OM_LBP_SR2_MAX) {
        g_preload.copy_failed = 1;
        return 0;
    }
    if (!g_preload.sound_borrowed) { /* SR2 never reached: borrow as the preload would */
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

__attribute__((noinline, optimize("Os"))) void preload_copy_step(int32_t budget_us, uint16_t t0)
{   /* a piece starts only if it ends by budget_us on its measured time (floor 1.5 ms) */
    static int32_t step_us = 1500;
    for (;;) {
        uint16_t piece_frc = om_ut_frc();
        if (frc_us_since(t0) + step_us >= budget_us) return;
        if (!copy_piece()) return;
        step_us = frc_us_since(piece_frc);
        if (step_us < 1500) step_us = 1500;
    }
}

__attribute__((cold, noinline, optimize("Os"))) void preload_publish(void)
{   /* at the hand-off: the descriptor at OM_LBP_OFF, valid or cleared (never a stale one) */
    static om_lbp desc;
    uint32_t i;
    const uint16_t *words = (const uint16_t *)&desc;
    volatile uint16_t *out = (volatile uint16_t *)(OM_SNDRAM + OM_LBP_OFF);
    memset(&desc, 0, sizeof desc);
    if (g_preload.phase == PRELOAD_DONE && g_preload.file && !((uintptr_t)g_preload.file & 3u) &&
        g_preload.file_len > g_preload.hwram_len &&
        g_preload.file_len - g_preload.hwram_len <= OM_LBG_SR2_V0 + OM_LBP_SR2_MAX) {
        while (copy_piece()) /* what the frames left: finish it now (the eye's last */
            ;                                                  /* frame stays up; LAUNCHER.BIN continues it) */
        if (!g_preload.copy_failed && g_preload.copied == lwram_len() &&
            (!lwram_len() || g_preload.copied_hash == g_preload.lwram_hash)) {
            desc.size = g_preload.file_len;
            desc.hw = g_preload.hwram_len;
            desc.file = (uint32_t)(uintptr_t)g_preload.file;
            desc.head_crc = om_crc32(0, g_preload.file, om_lbg_head_bytes(g_preload.file, g_preload.hwram_len));
            om_lbp_seal(&desc);
        }
    }
    /* never write sound RAM with the 68000 running */
    if (!g_preload.sound_borrowed && !om_audio_sndram_free_ok()) return;
    for (i = 0; i < sizeof desc / 2u; i++) out[i] = words[i];
}
