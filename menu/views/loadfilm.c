/* menu/views/loadfilm.c -- the loading screen's background film: LOADBG.BIN's frames decoded and sent to two NBG1
 * bitmaps in turn, flipped at a V-blank. BSD-3-Clause. */
#include "loadfilm.h"
#include <string.h>
#include "sgl.h"
#include "anim.h"
#include "om_fmt.h"
#include "preload.h"
#include "vdp2theme.h"

/* the frame's times: a decode and a wait for a staging DMA end by then, a frame's DMA starts by then */
#define DECODE_END_US 10500
#define STAGE_END_US  10500
#define SEND_LAST_US  13000
#define DMA_MAX_VBL   30u                               /* V-blanks a DMA may take before it is a failure */

#define BITMAP_2         0x25E20000u                    /* VDP2 VRAM bank A1: the second NBG1 bitmap */
#define CYCLES_A1_BITMAP 0x55EEEEEEu                    /* A1 then: NBG1 character reads x2, CPU (as B0) */
#define BITMAP_ROW       512u

film g_film;

static void film_fail(int rc)
{
    if (!g_film.rc) g_film.rc = rc;
    g_film.dead = 1;
}

/* --- the SCU's DMA level 0 (SCU_Manual.txt 3.2), indirect: a table of length, destination, source --- */
#define SCU_REG(o)  ((volatile uint32_t *)(0x25FE0000u + (o)))
#define SCU_D0W     SCU_REG(0x04)
#define SCU_D0AD    SCU_REG(0x0C)
#define SCU_D0EN    SCU_REG(0x10)
#define SCU_D0MD    SCU_REG(0x14)
#define SCU_DSTA    SCU_REG(0x7C)
#define DSTA_LEVEL0 0x00010030u                         /* D0BK (16), D0WT (5), D0MV (4): level 0 not stopped */
#define TO_B_BUS    0x101u                              /* read +4, write +2 */
#define TO_HWRAM    0x102u                              /* write +4 */
#define TABLE_END   0x80000000u                         /* on the last entry's source */

static uint32_t bus_address(uint32_t a) { return a & 0x07FFFFFFu; }
static uint32_t bus_address_of(const void *p) { return bus_address((uint32_t)(uintptr_t)p); }

static int dma_busy(void) { return (*SCU_DSTA & DSTA_LEVEL0) != 0u; }

static void dma_start(const uint32_t *table, uint32_t add)
{
    *SCU_D0EN = 0;
    *SCU_D0W = bus_address_of(table);
    *SCU_D0AD = add;
    *SCU_D0MD = 0x01000007u;                            /* indirect, addresses kept, start factor 111 = the GO bit */
    *SCU_D0EN = 0x101u;                                 /* enable + GO */
}

static void dma_begun(uint8_t phase)
{
    g_film.dma_vblank = g_film.vblank;
    g_film.dma_frc = om_ut_frc();
    g_film.phase = phase;
}

static int dma_too_long(void) { return g_film.vblank - g_film.dma_vblank > DMA_MAX_VBL; }

static int dma_wait(void)
{   /* only while the screen is black or fading */
    uint32_t began = om_v2_vblanks();
    while (dma_busy())
        if (om_v2_vblanks() - began > DMA_MAX_VBL) return OM_LBG_E_DMA;
    return OM_OK;
}

/* --- the two bitmaps --- */
static void bitmap_send(uint32_t second)
{   /* the decoded pixels, a table entry a row */
    uint32_t row, *entry = g_preload.rows_table, to = bus_address(second ? BITMAP_2 : OM_V2_BMP), w = g_film.file.w;
    for (row = 0; row < g_film.file.h; row++, entry += 3) {
        entry[0] = w;
        entry[1] = to + row * BITMAP_ROW;
        entry[2] = bus_address_of(g_preload.pixels + row * w);
    }
    entry[-1] |= TABLE_END;
    dma_start(g_preload.rows_table, TO_B_BUS);
}

static void bitmap_show(uint32_t second)
{   /* from the next V-blank */
    slBitMapNbg1(COL_TYPE_256, BM_512x256, (void *)(uintptr_t)(second ? BITMAP_2 : OM_V2_BMP));
    g_film.shown_bitmap = (uint8_t)second;
}

static int bitmaps_start(void)
{   /* the first frame into both */
    uint16_t frc;
    int rc;
    slScrCycleSet(OM_V2_CYC_A0, CYCLES_A1_BITMAP, OM_V2_CYC_B0, OM_V2_CYC_B1);
    g_film.two_bitmaps = 1;                             /* film_bitmaps_end restores A1, even after a failure below */
    if ((rc = dma_wait()) != OM_OK) return rc;
    frc = om_ut_frc();
    bitmap_send(0);
    if ((rc = dma_wait()) != OM_OK) return rc;
    g_film.send_alone_us = (uint32_t)frc_us_since(frc);
    bitmap_send(1);
    if ((rc = dma_wait()) != OM_OK) return rc;
    bitmap_show(0);
    return OM_OK;
}

int film_bitmaps_end(void)
{
    int rc = dma_wait();
    if (g_film.two_bitmaps) {
        bitmap_show(0);
        slScrCycleSet(OM_V2_CYC_A0, OM_V2_CYC_A1, OM_V2_CYC_B0, OM_V2_CYC_B1);
        g_film.two_bitmaps = 0;
    }
    return rc;
}

/* --- the start --- */
static int file_opened(void)
{   /* 1 once the head and the index are in and good */
    uint32_t need = om_lbg_head_bytes(g_preload.file, g_preload.got);
    int rc;
    if (g_film.opened) return 1;
    if (!need || g_preload.got < need || g_preload.got < FILE_HEAD_MIN) return 0;
    rc = om_lbg_open(&g_film.file, g_preload.file, g_preload.got, g_preload.file_len);
    if (rc == OM_OK && (g_film.file.w != g_preload.width || g_film.file.h != g_preload.height ||
                        om_lbg_key_need(&g_film.file) > g_preload.hwram_len)) rc = OM_LBG_E_INFO;
    if (rc != OM_OK) { film_fail(rc); return 0; }
    g_film.opened = 1;
    return 1;
}

int film_try_start(void)
{
    FIXED zoom;
    uint32_t i;
    int rc;
    if (g_preload.phase == PRELOAD_FAILED) film_fail(g_preload.rc);
    if (g_film.dead || g_film.started || !g_preload.file) return 0;
    if (!file_opened() || g_preload.got < om_lbg_key_need(&g_film.file)) return 0;
    if ((rc = om_lbg_start(&g_film.play, &g_film.file, g_preload.pixels)) != OM_OK) { film_fail(rc); return 0; }
    for (i = 0; i < 256u; i++) *cram_word(256u * OM_V2_BMP_PAL + i) = om_lbg_color(&g_film.file, i);
    if ((rc = bitmaps_start()) != OM_OK) { film_fail(rc); return 0; }
    zoom = g_film.file.scale == 2u ? toFIXED(0.5) : toFIXED(1.0);
    slZoomNbg1(zoom, zoom);
    g_film.started = 1;
    return 1;
}

void film_none(void)
{
    uint32_t x, y;
    *cram_word(256u * OM_V2_BMP_PAL) = (Uint16)(om_c555_rgb(FILM_DARK) & 0x7FFFu);
    for (y = 0; y < 224u; y++) {
        volatile Uint16 *row = (volatile Uint16 *)OM_V2_BMP + y * (BITMAP_ROW / 2u);
        for (x = 0; x < 160u; x++) row[x] = 0;
    }
    slZoomNbg1(toFIXED(1.0), toFIXED(1.0));
}

uint16_t film_average(int x0, int y0, int x1, int y1)
{   /* every 4th pixel's, as a VDP1 RGB code */
    uint32_t r = 0, g = 0, b = 0, n = 0;
    int x, y, half = g_film.file.scale == 2u ? 1 : 0;
    for (y = y0; y <= y1; y += 4)
        for (x = x0; x <= x1; x += 4) {
            uint8_t dot = g_preload.pixels[(uint32_t)(y >> half) * g_film.file.w + (uint32_t)(x >> half)];
            uint16_t colour = om_lbg_color(&g_film.file, dot);
            r += colour & 31u;
            g += (colour >> 5) & 31u;
            b += (colour >> 10) & 31u;
            n++;
        }
    if (!n) return 0x8000u;
    return (uint16_t)(0x8000u | ((b / n) << 10) | ((g / n) << 5) | (r / n));
}

/* --- a frame's steps --- */
static void cache_purge(const uint8_t *p, uint32_t n)
{
    uint32_t line = (uint32_t)(uintptr_t)p & ~15u, end = (uint32_t)(uintptr_t)p + n;
    for (; line < end; line += 16u) *(volatile uint32_t *)(uintptr_t)((line & 0x1FFFFFFFu) | 0x40000000u) = 0;
}

static void decode_from(const uint8_t *entry)
{
    g_film.entry = entry;
    g_film.phase = FILM_DECODE;
}

static void stage_fill(uint32_t at, uint32_t len)
{   /* an entry kept in sound RAM: by DMA to the stage, a piece a region, its LWRAM piece by the CPU (the SCU cannot
     * read Work RAM-L, SCU_Manual.txt Figure 2.2) */
    uint32_t first = at & ~3u, last = (at + len + 3u) & ~3u, *table = g_preload.stage_table, pieces = 0, end;
    if (dma_busy()) return;                             /* tried again next V-blank */
    g_film.entry = g_preload.stage + (at - first);
    g_film.stage_len = last - first;
    for (at = first; at < last; at = end) {
        uint8_t *to = g_preload.stage + (at - first);
        end = om_lbg_region_end(at);
        if (end > last) end = last;
        if (om_lbg_lw(at)) {
            memcpy(to, FILE_LWRAM + (at - OM_LBG_LW_V0), end - at);
            continue;
        }
        if (pieces == 2u) { film_fail(OM_LBG_E_INFO); return; }   /* never: an entry meets two regions */
        table[0] = end - at;
        table[1] = bus_address_of(to);
        table[2] = bus_address(OM_SNDRAM + om_lbg_sr_off(at));
        table += 3;
        pieces++;
    }
    table[-1] |= TABLE_END;
    dma_start(g_preload.stage_table, TO_HWRAM);
    dma_begun(FILM_STAGE_DMA);
}

static void next_entry(void)
{   /* where the next frame's operations lie: used there in HWRAM and LWRAM, staged from sound RAM */
    uint32_t off, len, at;
    om_lbg_entry_of(&g_film.file, om_lbg_next(&g_film.play, &g_film.file), &off, &len);
    g_film.entry_len = len;
    if (off + len <= g_preload.hwram_len) { decode_from(g_preload.file + off); return; }
    if (len > STAGE_LEN || off < g_preload.hwram_len) { film_fail(OM_LBG_E_INFO); return; }   /* never packed so */
    at = off - g_preload.hwram_len;
    if (om_lbg_lw(at) && at + len <= OM_LBG_SR2_V0) {
        cache_purge(FILE_LWRAM_CACHED + (at - OM_LBG_LW_V0), len);
        decode_from(FILE_LWRAM_CACHED + (at - OM_LBG_LW_V0));
        return;
    }
    stage_fill(at, len);
}

static uint16_t us_to_ticks(uint32_t us)
{
    uint32_t per1000 = om_ut_frc_us(1000u), ticks = us * 1000u / (per1000 ? per1000 : 1u);
    return (uint16_t)(ticks > 0xFFFFu ? 0xFFFFu : ticks);
}

static uint16_t ticks_since(uint16_t t0) { return (uint16_t)(om_ut_frc() - t0); }

static int stage_arrived(uint16_t t0)
{   /* a short entry is waited for in this V-blank */
    uint16_t limit = us_to_ticks(STAGE_END_US);
    while (dma_busy() && ticks_since(t0) < limit)
        ;
    if (dma_busy()) {
        if (dma_too_long()) film_fail(OM_LBG_E_DMA);
        return 0;
    }
    cache_purge(g_preload.stage, g_film.stage_len);
    if (g_film.vblank == g_film.dma_vblank) {
        g_film.stage_us = (uint32_t)frc_us_since(g_film.dma_frc);
        if (g_film.stage_us > g_film.stage_us_max) g_film.stage_us_max = g_film.stage_us;
    }
    g_film.phase = FILM_DECODE;
    return 1;
}

static int decoded(int check, uint16_t t0)
{   /* 1 when the frame is complete; else it goes on next V-blank */
    uint16_t began = om_ut_frc(), limit = us_to_ticks(DECODE_END_US);
    int rc;
    if (!g_film.decoding) {
        check = check && om_lbg_next(&g_film.play, &g_film.file) == 0u;
        rc = om_lbg_dec_begin(&g_film.decoder, &g_film.play, &g_film.file, g_film.entry, g_film.entry_len, check);
        if (rc != OM_OK) { film_fail(rc); return 0; }
        g_film.decoding = 1;
        g_film.decode_us = 0;
    }
    rc = 1;
    while (rc == 1 && ticks_since(t0) < limit) rc = om_lbg_dec_run(&g_film.decoder, &g_film.play, &g_film.file, 32u);
    g_film.decode_us += (uint32_t)frc_us_since(began);
    if (rc < 0) { film_fail(rc); return 0; }
    if (rc == 1) { g_film.decodes_split++; return 0; }
    if (g_film.decode_us > g_film.decode_us_max) g_film.decode_us_max = g_film.decode_us;
    g_film.decoding = 0;
    g_film.phase = FILM_SEND;
    return 1;
}

static int sent(uint16_t t0)
{   /* not to the bitmap still on screen, nor across V-blank-in (SGL uses level 2 there) */
    if (g_film.vblank <= g_film.flipped_at || dma_busy()) return 0;
    if (frc_us_since(t0) > SEND_LAST_US) return 0;
    bitmap_send(g_film.shown_bitmap ^ 1u);
    dma_begun(FILM_SEND_DMA);
    return 1;
}

static int playing(void) { return g_film.started && !g_film.dead && g_film.two_bitmaps; }

int film_entry_read(void)
{
    uint32_t off, len;
    if (g_preload.phase == PRELOAD_DONE) return 1;
    om_lbg_entry_of(&g_film.file, om_lbg_next(&g_film.play, &g_film.file), &off, &len);
    return g_preload.phase == PRELOAD_READING && off + len <= g_preload.got;
}

int film_busy(void)
{
    if (!playing()) return 0;
    if (g_film.phase == FILM_STAGE) return !g_film.frame_ready && film_entry_read();
    return g_film.phase == FILM_STAGE_DMA || g_film.phase == FILM_DECODE;
}

void film_flip_step(void)
{   /* a finished transfer makes a frame ready; at its V-blank it is flipped to */
    if (!playing()) return;
    g_film.vblank++;
    if (g_film.phase == FILM_SEND_DMA && !dma_busy()) {
        g_film.send_us = (uint32_t)frc_us_since(g_film.dma_frc);
        if (g_film.send_us > g_film.send_us_max) g_film.send_us_max = g_film.send_us;
        g_film.frame_ready = 1;
        g_film.phase = FILM_STAGE;
    }
    if (!g_film.frame_ready || g_film.vblank < g_film.flip_due) return;
    bitmap_show(g_film.shown_bitmap ^ 1u);
    if (g_film.flip_due) g_film.vblanks_late += g_film.vblank - g_film.flip_due;
    g_film.flip_due = g_film.vblank + (g_film.file.fps == 30u ? 2u : 1u);
    g_film.flipped_at = g_film.vblank;
    g_film.frame_ready = 0;
    if (!g_film.frames_shown) g_film.first_flip_vbl = om_v2_vblanks();
    g_film.frames_shown++;
    if (!g_film.play.frame) g_film.loops++;
}

void film_work(int check, uint16_t t0)
{   /* on from step to step while the frame has time, one frame ahead at most */
    int more = 1;
    while (more && playing())
        switch (g_film.phase) {
        case FILM_STAGE:
            if (g_film.frame_ready) return;
            if (!film_entry_read()) { g_film.frames_held++; return; }
            next_entry();
            more = g_film.phase != FILM_STAGE;
            break;
        case FILM_STAGE_DMA: more = stage_arrived(t0); break;
        case FILM_DECODE: more = decoded(check, t0); break;
        case FILM_SEND: more = sent(t0); break;
        default:                                        /* FILM_SEND_DMA: film_flip_step sees its end */
            if (dma_too_long()) film_fail(OM_LBG_E_DMA);
            return;
        }
}

void film_first_frame(void)
{   /* bounded: eight frames' worth of time; film_flip_step flips to it at the first frame */
    int k;
    for (k = 0; k < 8 && playing() && g_film.phase != FILM_SEND && film_entry_read(); k++) film_work(0, om_ut_frc());
    if (!playing() || g_film.phase != FILM_SEND) return;
    if (dma_wait() != OM_OK) { film_fail(OM_LBG_E_DMA); return; }
    bitmap_send(g_film.shown_bitmap ^ 1u);
    if (dma_wait() != OM_OK) { film_fail(OM_LBG_E_DMA); return; }
    g_film.frame_ready = 1;
    g_film.phase = FILM_STAGE;
}
