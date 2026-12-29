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
#include "viewstate.h"
#ifdef OMSAT_FAKECARD
#include "fakesat.h"                 /* the --pglong-script marker */
#endif

#define TABLES_LEN     (12u * OM_LBG_MAX_H + 24u)       /* a frame's rows, and the two pieces of a staging copy */
#define TABLE_ALIGN    4096u
#define GUARD          8u                               /* free bytes behind the stage and the tables */
#define MUSIC_FADE_VBL 36u                              /* the music's fade is waited for at most 600 ms */
#define HASH_START     2166136261u                      /* FNV-1a's offset basis */
#define FOR_SIZE       __attribute__((noinline, optimize("Os")))
typedef char lwram_part_fits[(OM_LW_LBG_MAX == OM_LBG_LW_LEN && OM_LW_LBG + OM_LW_LBG_MAX == OM_LW_HANDOFF &&
                              OM_LW_LBG >= OM_LW_STAGE &&
                              OM_LW_LBG + OM_LW_LBG_MAX <= OM_LW_STAGE + OM_LW_STAGE_MAX) ? 1 : -1];

preload g_preload;

void preload_fail(int rc)
{
    if (g_preload.fd >= 0) s_close(g_preload.fd);
    g_preload.fd = -1;
    g_preload.rc = rc;
    g_preload.phase = PRELOAD_FAILED;
}

/* --- the LWRAM part: other files use that memory between a panel's read and the launch, so it is hashed --- */
static uint32_t hash_add(uint32_t hash, const uint8_t *p, uint32_t n)
{   /* FNV-1a over 32-bit words (p 4-aligned), then the tail's bytes: only the file's last read has a tail */
    const uint32_t *words = (const uint32_t *)(const void *)p;
    uint32_t i;
    for (i = 0; i < n / 4u; i++) hash = (hash ^ words[i]) * 16777619u;
    for (i = n & ~3u; i < n; i++) hash = (hash ^ p[i]) * 16777619u;
    return hash;
}

static uint32_t lwram_read(void)
{   /* its bytes so far */
    uint32_t start = g_preload.hwram_len + OM_LBG_LW_V0;
    if (!g_preload.file_len || g_preload.got <= start) return 0;
    return g_preload.got - start > OM_LBG_LW_LEN ? OM_LBG_LW_LEN : g_preload.got - start;
}

static void lwram_rewind(void)
{   /* they are gone: the read goes on from their start (the file reopens at the next step) */
    g_preload.got = g_preload.hwram_len + OM_LBG_LW_V0;
    g_preload.lwram_hash = HASH_START;
    g_preload.copied = 0;
    g_preload.copied_hash = HASH_START;
    if (g_preload.phase == PRELOAD_DONE) g_preload.phase = PRELOAD_READING;
}

static OM_COLD void lwram_verify(void)
{
    uint32_t len = lwram_read();
    if (len && hash_add(HASH_START, FILE_LWRAM, len) != g_preload.lwram_hash) {
        lwram_rewind();
        g_preload.lwram_lost++;
    }
}

/* --- beginning, pausing, giving up --- */
static int early_held(void)
{
    return g_preload.early && (g_preload.phase == PRELOAD_READING || g_preload.phase == PRELOAD_DONE);
}

static int early_held_in(const uint8_t *arena, uint32_t cap)
{
    return early_held() && g_preload.arena == arena && g_preload.arena_len == cap;
}

void om_loading_preload_begin(uint8_t *arena, uint32_t cap)
{
    if (early_held_in(arena, cap)) {                    /* the panel's read goes on */
        lwram_verify();
        g_preload.early = 0;
        g_preload.copied = 0;                           /* the copy for the launcher is made during this launch */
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
    if (early_held_in(arena, cap)) {                    /* paused: preload_step reopens it */
        lwram_verify();
        return;
    }
    om_loading_preload_begin(arena, cap);
    g_preload.early = 1;
}

void om_loading_preload_lw_drop(void)
{   /* the stage is needed again (the selection moved) */
    if (g_preload.early && lwram_read()) lwram_rewind();
}

int om_loading_preload_lw_held(void) { return early_held() && lwram_read(); }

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

/* --- the read --- */
static uint32_t early_end(void)
{   /* a panel's read stops before the music's sound RAM, and at the HWRAM part's end if the free part is not ours */
    return g_preload.hwram_len + (om_audio_sndram_free_ok() ? OM_LBG_SR2_V0 : 0u);
}

static int file_open(void)
{
    int fd = om_sd_open(OM_PATH_LOADBG);
    if (fd < 0) return fd;
    g_preload.fd = fd;
    g_preload.file_pos = 0;
    return OM_OK;
}

static int arena_lay_out(uint32_t file_len)
{   /* the frame's pixels, the stage, the tables on TABLE_ALIGN, then as much of the file as fits */
    uint32_t pixels_len = (g_preload.width * g_preload.height + 3u) & ~3u;
    uint32_t taken = pixels_len + STAGE_LEN + GUARD + TABLE_ALIGN + TABLES_LEN + GUARD;
    uint8_t *gap, *tail;
    uintptr_t tables;
    if (taken >= g_preload.arena_len) return OM_E_RANGE;
    g_preload.pixels = g_preload.arena;
    g_preload.stage = g_preload.arena + pixels_len;
    gap = g_preload.stage + STAGE_LEN + GUARD;
    tables = ((uintptr_t)gap + TABLE_ALIGN - 1u) & ~(uintptr_t)(TABLE_ALIGN - 1u);
    g_preload.rows_table = (uint32_t *)tables;
    g_preload.stage_table = g_preload.rows_table + 3u * OM_LBG_MAX_H;
    if ((uintptr_t)g_preload.stage_table & 31u) return OM_LBG_E_INFO;   /* never: the SCU's rule */
    g_preload.file = (uint8_t *)(g_preload.stage_table + 6);
    g_preload.hwram_len = (g_preload.arena_len - taken) & ~3u;
    tail = g_preload.file + g_preload.hwram_len;        /* the bounce buffer: before the tables or behind the file */
    g_preload.bounce = (uint32_t)((uint8_t *)tables - gap) >= READ_PIECE ? gap
                     : (uint32_t)(g_preload.arena + g_preload.arena_len - tail) >= READ_PIECE ? tail : 0;
    if (!g_preload.bounce || ((uintptr_t)g_preload.bounce & 3u)) return OM_LBG_E_INFO;   /* never */
    if (file_len > g_preload.hwram_len && file_len - g_preload.hwram_len > OM_LBG_SR2_V0 + OM_LBG_SR2_LEN)
        return OM_E_RANGE;
    g_preload.file_len = file_len;
    return OM_OK;
}

static int file_begin(void)
{   /* the first step: the frame's size out of the header, and the arena divided for it */
    static uint32_t head[20];                           /* 4-aligned (om_sd_read_at) */
    uint32_t len;
    int rc = om_sd_size(OM_PATH_LOADBG, &len);
    if (rc < 0) return rc;
    if (len < FILE_HEAD_MIN) return OM_E_SHORT;
    if ((rc = file_open()) != OM_OK) return rc;
    if ((rc = om_sd_read_seq(g_preload.fd, &g_preload.file_pos, 0, head, sizeof head)) != 0) return rc;
    g_preload.width = om_be16((const uint8_t *)head + 64);
    g_preload.height = om_be16((const uint8_t *)head + 66);
    if (!g_preload.width || !g_preload.height || g_preload.width > OM_LBG_MAX_W || g_preload.height > OM_LBG_MAX_H)
        return OM_LBG_E_INFO;
    return arena_lay_out(len);
}

static int read_into(void *dest, uint32_t n)
{
    return om_sd_read_seq(g_preload.fd, &g_preload.file_pos, g_preload.got, dest, n);
}

static int piece_to_lwram(uint32_t at, uint32_t n)
{   /* any time; hashed */
    uint8_t *dest = FILE_LWRAM + (at - OM_LBG_LW_V0);
    int rc;
    om_lw_lbg_seal = 0;                                 /* over POPUP.BIN's place (popup.c) */
    if ((rc = read_into(dest, n)) != 0) return rc;
    g_preload.lwram_hash = hash_add(g_preload.lwram_hash, dest, n);
    return OM_OK;
}

static int music_still_fading(void)
{
    return !om_audio_music_faded() && om_v2_vblanks() - g_preload.began_vbl < MUSIC_FADE_VBL;
}

#define PIECE_LATER 1
static int piece_to_sound_ram(uint32_t at, uint32_t n)
{   /* by the bounce buffer, in 16-bit writes, never with the 68000 running; the music's part only once it is silent */
    volatile uint16_t *out = (volatile uint16_t *)(OM_SNDRAM + om_lbg_sr_off(at));
    uint32_t i;
    int rc;
    if (!g_preload.sound_borrowed && !om_audio_sndram_free_ok() && (rc = om_audio_sndram_borrow()) != 0) return rc;
    if (!g_preload.sound_borrowed && om_lbg_sr_music(at)) {
        if (music_still_fading()) return PIECE_LATER;
        if ((rc = om_audio_sndram_borrow()) != 0) return rc;
        g_preload.sound_borrowed = 1;
    }
    if ((rc = read_into(g_preload.bounce, n)) != 0) return rc;
    if (n & 1u) g_preload.bounce[n] = 0;
    for (i = 0; i < n; i += 2u) *out++ = (uint16_t)(g_preload.bounce[i] << 8 | g_preload.bounce[i + 1u]);
    return OM_OK;
}

static int read_piece(void)
{   /* the next READ_PIECE of the file, never across two of its places */
    uint32_t n = g_preload.file_len - g_preload.got, at = g_preload.got - g_preload.hwram_len, room;
    int rc, in_hwram = g_preload.got < g_preload.hwram_len;
    room = in_hwram ? g_preload.hwram_len - g_preload.got : om_lbg_region_end(at) - at;
    if (n > READ_PIECE) n = READ_PIECE;
    if (n > room) n = room;
    if (in_hwram) rc = read_into(g_preload.file + g_preload.got, n);
    else rc = om_lbg_lw(at) ? piece_to_lwram(at, n) : piece_to_sound_ram(at, n);
    if (rc == OM_OK) g_preload.got += n;
    return rc;
}

static int piece_fits(int32_t budget_us, uint16_t t0, int pieces)
{   /* by the last one's time; the first of a frame may run over the budget, but not over the frame's end */
    int32_t expect_us = g_preload.got < g_preload.hwram_len ? 2500 : 5000, now = frc_us_since(t0);
    if (g_preload.last_step_us > expect_us) expect_us = g_preload.last_step_us;
    return now + expect_us < budget_us || (!pieces && (now < 2000 || now + expect_us < 15500));
}

void preload_step(int32_t budget_us, uint16_t t0)
{
    int pieces, rc = OM_OK;
    if (g_preload.phase != PRELOAD_READING) return;
    if (g_preload.early && g_preload.file_len && g_preload.got >= early_end()) return;
    if (g_preload.fd < 0) rc = g_preload.file_len ? file_open() : file_begin();   /* a paused read goes on */
    if (rc != OM_OK) { preload_fail(rc); return; }
    for (pieces = 0; g_preload.got < g_preload.file_len; pieces++) {
        uint16_t frc;
        if (g_preload.early && g_preload.got >= early_end()) break;
        if (!piece_fits(budget_us, t0, pieces)) break;
        frc = om_ut_frc();
        rc = read_piece();
        if (rc == PIECE_LATER) return;
        if (rc != OM_OK) { preload_fail(rc); return; }
        g_preload.last_step_us = frc_us_since(frc);
    }
    if (g_preload.got == g_preload.file_len) {
        s_close(g_preload.fd);
        g_preload.fd = -1;
        g_preload.phase = PRELOAD_DONE;
        g_preload.took_vbl = om_v2_vblanks() - g_preload.began_vbl;
    }
}

void om_loading_preload_tick(uint16_t t0, int32_t until_us) { preload_step(until_us, t0); }

#ifdef OMSAT_FAKECARD
static void stall_for_test(void)
{   /* fakecard --pglong-script: an SD stall of 9 V-blanks every 50th step (the music must ride it out) */
    static int16_t slow = -1;
    static uint32_t k;
    uint32_t v = om_v2_vblanks();
    if (slow < 0) slow = (int16_t)om_fakesat_has("aether/FAKESCRIPT.PGLONG");
    if (!slow || ++k % 50u != 0u) return;
    while (om_v2_vblanks() - v < 9u)
        ;
}
#else
#define stall_for_test()
#endif

void om_loading_preload_tick_vb(uint16_t t0, uint32_t vb0, uint32_t nvbl)   /* every static-panel frame: -O2 */
{
    uint32_t end_us = nvbl * 16683u - 700u, spent_us = (uint32_t)frc_us_since(t0);
    uint16_t prev = om_ut_frc();
    while (g_preload.phase == PRELOAD_READING) {
        uint32_t before = g_preload.got, vblanks_us = (om_v2_vblanks() - vb0) * 16683u;
        uint32_t expect_us = (uint32_t)(g_preload.last_step_us > 2500 ? g_preload.last_step_us : 2500);
        uint16_t now = om_ut_frc();
        spent_us += (uint32_t)om_ut_frc_us((uint16_t)(now - prev));
        prev = now;
        if (spent_us < vblanks_us) spent_us = vblanks_us;
        if (spent_us + expect_us > end_us) break;
        preload_step(15000, om_ut_frc());
        if (g_preload.got == before) break;             /* paused, failed, or the early part is in */
        om_audio_tick_low();                            /* the music's refill between steps, not once a long frame */
        if (om_pad_peek()) break;                       /* a press is latched for the next poll; go and handle it */
        stall_for_test();
    }
}

/* --- the LWRAM part's copy in sound RAM: LAUNCHER.BIN goes on playing the film from there (loadbg.h om_lbp) --- */
static FOR_SIZE uint32_t lwram_len(void)
{   /* the file's bytes in it */
    uint32_t past_hwram = g_preload.file_len > g_preload.hwram_len ? g_preload.file_len - g_preload.hwram_len : 0u;
    if (past_hwram <= OM_LBG_LW_V0) return 0;
    return past_hwram - OM_LBG_LW_V0 > OM_LBG_LW_LEN ? OM_LBG_LW_LEN : past_hwram - OM_LBG_LW_V0;
}

static FOR_SIZE int copy_piece(void)
{   /* 1: one more READ_PIECE is copied; 0: none left, or none now */
    uint32_t len = lwram_len(), n, i;
    const uint8_t *src = FILE_LWRAM + g_preload.copied;
    volatile uint16_t *out = (volatile uint16_t *)(OM_SNDRAM + OM_LBP_LW + g_preload.copied);
    if (g_preload.phase != PRELOAD_DONE || g_preload.copy_failed || g_preload.copied >= len) return 0;
    if (g_preload.file_len - g_preload.hwram_len > OM_LBG_SR2_V0 + OM_LBP_SR2_MAX) {   /* the file reaches into it */
        g_preload.copy_failed = 1;
        return 0;
    }
    if (!g_preload.sound_borrowed) {                    /* the read never came to the music's part */
        if (music_still_fading()) return 0;
        if (om_audio_sndram_borrow() != 0) { g_preload.copy_failed = 1; return 0; }
        g_preload.sound_borrowed = 1;
    }
    n = len - g_preload.copied > READ_PIECE ? READ_PIECE : len - g_preload.copied;
    g_preload.copied_hash = hash_add(g_preload.copied_hash, src, n);
    for (i = 0; i < n; i += 2u) *out++ = (uint16_t)(src[i] << 8 | (i + 1u < n ? src[i + 1u] : 0u));
    g_preload.copied += n;
    return 1;
}

FOR_SIZE void preload_copy_step(int32_t budget_us, uint16_t t0)
{   /* a piece starts only if it ends by budget_us on its measured time (floor 1.5 ms) */
    static int32_t step_us = 1500;
    for (;;) {
        uint16_t frc = om_ut_frc();
        if (frc_us_since(t0) + step_us >= budget_us) return;
        if (!copy_piece()) return;
        step_us = frc_us_since(frc);
        if (step_us < 1500) step_us = 1500;
    }
}

static OM_COLD void desc_fill(om_lbp *desc)
{   /* left cleared when the launcher cannot use what we have */
    if (g_preload.phase != PRELOAD_DONE || !g_preload.file || ((uintptr_t)g_preload.file & 3u)) return;
    if (g_preload.file_len <= g_preload.hwram_len ||
        g_preload.file_len - g_preload.hwram_len > OM_LBG_SR2_V0 + OM_LBP_SR2_MAX) return;
    while (copy_piece())                                /* what the frames left */
        ;
    if (g_preload.copy_failed || g_preload.copied != lwram_len()) return;
    if (lwram_len() && g_preload.copied_hash != g_preload.lwram_hash) return;
    desc->size = g_preload.file_len;
    desc->hw = g_preload.hwram_len;
    desc->file = (uint32_t)(uintptr_t)g_preload.file;
    desc->head_crc = om_crc32(0, g_preload.file, om_lbg_head_bytes(g_preload.file, g_preload.hwram_len));
    om_lbp_seal(desc);
}

OM_COLD void preload_publish(void)
{   /* the descriptor at OM_LBP_OFF, valid or cleared (never a stale one) */
    static om_lbp desc;
    const uint16_t *words = (const uint16_t *)&desc;
    volatile uint16_t *out = (volatile uint16_t *)(OM_SNDRAM + OM_LBP_OFF);
    uint32_t i;
    memset(&desc, 0, sizeof desc);
    desc_fill(&desc);
    if (!g_preload.sound_borrowed && !om_audio_sndram_free_ok()) return;   /* never with the 68000 running */
    for (i = 0; i < sizeof desc / 2u; i++) out[i] = words[i];
}
