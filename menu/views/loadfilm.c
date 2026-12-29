/* menu/views/loadfilm.c -- the loading screen's background film: LOADBG.BIN's frames decoded and sent to two NBG1
 * bitmaps in turn, flipped at a V-blank. BSD-3-Clause. */
#include "loadfilm.h"
#include <string.h>
#include "sgl.h"
#include "anim.h"
#include "om_fmt.h"
#include "preload.h"
#include "vdp2theme.h"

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
film g_film;

static uint16_t us_to_ticks(uint32_t us)
{
    uint32_t per1000 = om_ut_frc_us(1000u), ticks = us * 1000u / (per1000 ? per1000 : 1u);
    return (uint16_t)(ticks > 0xFFFFu ? 0xFFFFu : ticks);
}

uint16_t film_average(int x0, int y0, int x1, int y1)
{   /* the keyframe's mean color inside a screen box (every 4th pixel), as a VDP1 RGB code */
    uint32_t r = 0, g = 0, b = 0, n = 0;
    int x, y, halved = g_film.file.scale == 2u ? 1 : 0;
    for (y = y0; y <= y1; y += 4)
        for (x = x0; x <= x1; x += 4) {
            uint16_t colour = om_lbg_color(&g_film.file,
                                           g_preload.pixels[(uint32_t)(y >> halved) * g_film.file.w + (uint32_t)(x >> halved)]);
            r += colour & 31u; g += (colour >> 5) & 31u; b += (colour >> 10) & 31u; n++;
        }
    if (!n) return 0x8000u;
    return (uint16_t)(0x8000u | ((b / n) << 10) | ((g / n) << 5) | (r / n));   /* once, at start: not a hot loop */
}

static void film_fail(int rc)
{
    if (!g_film.rc) g_film.rc = rc;
    g_film.dead = 1;
}

/* SCU addresses: bits 26-0 */
static uint32_t bus_address(const void *p) { return (uint32_t)(uintptr_t)p & 0x07FFFFFFu; }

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
    uint32_t row, *entry = g_preload.rows_table, base = bus_address((const void *)(uintptr_t)(second ? BITMAP_2
                                                                      : OM_V2_BMP));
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
    /* at the next V-blank */
    slBitMapNbg1(COL_TYPE_256, BM_512x256, (void *)(uintptr_t)(second ? BITMAP_2 : OM_V2_BMP));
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
        g_film.send_alone_us = (uint32_t)frc_us_since(t);
    }
    bitmap_send(1);
    if ((rc = dma_wait()) != OM_OK) return rc;
    film_flip(0);
    return OM_OK;
}

int film_bitmaps_end(void)
{
    int rc = dma_wait();
    if (g_film.two_bitmaps) {
        film_flip(0);
        slScrCycleSet(OM_V2_CYC_A0, OM_V2_CYC_A1, OM_V2_CYC_B0, OM_V2_CYC_B1);
        g_film.two_bitmaps = 0;
    }
    return rc;
}

int film_try_start(void)
{
    uint32_t i;
    int rc;
    if (g_film.dead || g_preload.phase == PRELOAD_FAILED || !g_preload.file) {
        if (g_preload.phase == PRELOAD_FAILED) film_fail(g_preload.rc);
        return 0;
    }
    if (!g_film.opened) {
        uint32_t need = om_lbg_head_bytes(g_preload.file, g_preload.got);
        if (!need || g_preload.got < need || g_preload.got < 592u) return 0;
        if ((rc = om_lbg_open(&g_film.file, g_preload.file, g_preload.got,
                              g_preload.file_len)) != OM_OK) { film_fail(rc); return 0; }
        if (g_film.file.w != g_preload.width || g_film.file.h != g_preload.height ||
            om_lbg_key_need(&g_film.file) > g_preload.hwram_len) {
            film_fail(OM_LBG_E_INFO);                              /* the keyframe must lie in HWRAM */
            return 0;
        }
        g_film.opened = 1;
    }
    if (!g_film.started && g_preload.got >= om_lbg_key_need(&g_film.file)) {
        if ((rc = om_lbg_start(&g_film.play, &g_film.file, g_preload.pixels)) != OM_OK) { film_fail(rc); return 0; }
        for (i = 0; i < 256; i++)
            *cram_word(256u * OM_V2_BMP_PAL + i) = om_lbg_color(&g_film.file, i);
        if ((rc = film_bitmaps_start()) != OM_OK) { film_fail(rc); return 0; } /* the still keyframe in both bitmaps */
        slZoomNbg1(g_film.file.scale == 2u ? toFIXED(0.5) : toFIXED(1.0), g_film.file.scale == 2u ? toFIXED(0.5)
                   : toFIXED(1.0));
        g_film.started = 1;
        return 1;
    }
    return 0;
}

void film_none(void)
{   /* no LOADBG.BIN (yet): a plain dark backdrop, the scrim's color, over the whole 320x224 */
    uint32_t y;
    *cram_word(256u * OM_V2_BMP_PAL) = (Uint16)(om_c555_rgb(FILM_DARK) & 0x7FFFu);
    for (y = 0; y < 224u; y++) {
        volatile Uint16 *row = (volatile Uint16 *)OM_V2_BMP + y * 256u;
        uint32_t x;
        for (x = 0; x < 160u; x++) row[x] = 0;
    }
    slZoomNbg1(toFIXED(1.0), toFIXED(1.0));
}

int film_entry_read(void)
{   /* the next loop entry has been read in whole (into HWRAM, or into sound RAM) */
    uint32_t off, len;
    if (g_preload.phase == PRELOAD_DONE) return 1;
    om_lbg_entry_of(&g_film.file, om_lbg_next(&g_film.play, &g_film.file), &off, &len);
    return g_preload.phase == PRELOAD_READING && off + len <= g_preload.got;
}

int film_busy(void)
{
    if (!g_film.started || g_film.dead || !g_film.two_bitmaps) return 0;
    if (g_film.phase == FILM_STAGE) return !g_film.frame_ready && film_entry_read();
    return g_film.phase == FILM_STAGE_DMA || g_film.phase == FILM_DECODE;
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
    /* straddles the boundary: the packer never does that */
    if (off < g_preload.hwram_len) { film_fail(OM_LBG_E_INFO); return; }
    {
        uint32_t from = off - g_preload.hwram_len, first = from & ~3u, last = (from + len + 3u) & ~3u,
            *table = g_preload.stage_table, pieces = 0, at, end;
        if (om_lbg_lw(from) && from + len <= OM_LBG_SR2_V0) {     /* all in LWRAM: decoded in place (SCU DMA
                                                               * cannot read Work RAM-L, SCU_Manual.txt Figure 2.2) */
            const uint8_t *p = FILE_LWRAM_CACHED + (from - OM_LBG_LW_V0);
            cache_purge(p, len);                              /* written cache-through: no stale line is read */
            g_film.entry = p;
            g_film.phase = FILM_DECODE;
            return;
        }
        if (dma_busy()) return;                              /* retried next V-blank */
        for (at = first; at < last; at = end) { /* by DMA from sound RAM, piece by region; an LWRAM piece by the CPU */
            end = om_lbg_region_end(at);
            if (end > last) end = last;
            if (om_lbg_lw(at))
                memcpy(g_preload.stage + (at - first), FILE_LWRAM + (at - OM_LBG_LW_V0), end - at);
            else {
                /* never: an entry (<= STAGE_LEN) meets two regions */
                if (pieces == 2u) { film_fail(OM_LBG_E_INFO); return; }
                table[0] = end - at;
                table[1] = bus_address(g_preload.stage + (at - first));
                table[2] = (0x05A00000u + om_lbg_sr_off(at)) & 0x07FFFFFFu;
                table += 3;
                pieces++;
            }
        }
        g_film.entry = g_preload.stage + (from - first);
        g_film.stage_len = last - first;
        if (!pieces) { g_film.phase = FILM_DECODE; return; } /* never: an all-LWRAM entry is decoded in place */
        table[-1] |= 0x80000000u;
        dma_start(g_preload.stage_table, 0x102u);
        g_film.dma_vblank = g_film.vblank;
        g_film.dma_frc = om_ut_frc();
        g_film.phase = FILM_STAGE_DMA;
    }
}

void film_flip_step(void)
{   /* first in the frame: a finished transfer is ready; at its V-blank the frame is flipped to */
    if (!g_film.started || g_film.dead || !g_film.two_bitmaps) return;
    g_film.vblank++;
    if (g_film.phase == FILM_SEND_DMA && !dma_busy()) {
        g_film.send_us = (uint32_t)frc_us_since(g_film.dma_frc);          /* start to seen-done: an upper bound */
        if (g_film.send_us > g_film.send_us_max) g_film.send_us_max = g_film.send_us;
        g_film.frame_ready = 1;
        g_film.phase = FILM_STAGE;
    }
    if (g_film.frame_ready && g_film.vblank >= g_film.flip_due) { /* 4: show the frame transferred last */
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

void film_work(int check, uint16_t t0)
{
    int rc, guard;
    if (!g_film.started || g_film.dead || !g_film.two_bitmaps) return;
    for (guard = 0; guard < 6; guard++) {
        switch (g_film.phase) {
        case FILM_STAGE:
            if (g_film.frame_ready) return;                           /* one frame ahead at most */
            /* its bytes are still on the way: the frame stays */
            if (!film_entry_read()) { g_film.frames_held++; return; }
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
                g_film.stage_us = (uint32_t)frc_us_since(g_film.dma_frc);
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
            g_film.decode_us += (uint32_t)frc_us_since(began);
            if (rc < 0) { film_fail(rc); return; }
            if (rc == 1) { g_film.decodes_split++; return; }
            if (g_film.decode_us > g_film.decode_us_max) g_film.decode_us_max = g_film.decode_us;
            g_film.decoding = 0;
            g_film.phase = FILM_SEND;
            break;
        }
        case FILM_SEND:
            if (g_film.vblank <= g_film.flipped_at || dma_busy()) return;   /* the other bitmap is still on screen */
            if (frc_us_since(t0) > SEND_LAST_US) return;          /* not across V-blank-in (SGL's level 2) */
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
void film_first_frame(void)
{
    int k;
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
