/* menu/ui/vertag.c -- see vertag.h. BSD-3-Clause. */
#include <string.h>
#include "anim.h"
#include "omlayout.h"
#include "safearea.h"
#include "uifont.h"
#include "v1.h"
#include "version.h"
#include "vertag.h"

#define VT_SAFE OM_SAFE_BOOT               /* inside the 24 px safe area at every level (layout.h VERTAG) */
#define VT_LEVEL 102u                      /* about 40 % of the way from the background to white */
#define VT_CAP 96                          /* a line's texture width cap: 96 x 16 4 bpp = 768 B a line */
#define VT_LINE (VT_CAP / 2 * 16)          /* VRAM bytes a line (OM_VRAM_VERTAG_T, then + VT_LINE) */
#define VT_TIGHT 2                         /* the lines 2 px closer: both are capitals (no descender under line 1), so
                                            * the tag clears the loading screen's progress bar (layout.h VERTAG) */
static const uint16_t k_ramp[16] = { 0, 17, 34, 51, 68, 85, 102, 119, 137, 154, 171, 188, 205, 222, 239, 256 };
static const char *const k_line[2] = { OM_VERSION_TAG, OM_VERSION_LINE2 };   /* "FARKUS & RUDGER" over "0.3 BETA N" */
static uint16_t s_w8[2], s_w[2], s_h, s_asc;
static uint8_t s_ok;
static uint16_t s_lut_bg;
static uint32_t s_lut_a = 0xFFFFFFFFu;     /* no LUT sent yet */
typedef char vt_fits[OM_VRAM_VERTAG_T + 2 * VT_LINE <= OM_VRAM_VERTAG_END ? 1 : -1];

void om_vertag_init(void)
{   /* each line rasterised on the stack and sent once, here: nothing draws from 0x35E10.. until the first
     * om_vertag_draw, so no list VDP1 is drawing can read it while it is written */
    const om_face *f = &om_face_label8;
    uint8_t ras[VT_LINE] __attribute__((aligned(4)));
    int ink, h, k;
    if (s_ok) return;
    h = om_uf_height(f);
    if (h > 16) h = 16;
    for (k = 0; k < 2; k++) {
        ink = om_uf_width_tracked(f, k_line[k], 0);
        s_w8[k] = (uint16_t)((ink + 7) & ~7);
        if (s_w8[k] > VT_CAP) s_w8[k] = VT_CAP;
        memset(ras, 0, sizeof ras);
        s_w[k] = (uint16_t)om_uf_draw_tracked(f, k_line[k], ras, s_w8[k], s_w8[k], h, 0, f->asc, 0);
        om_v1_write_bytes(OM_VRAM_VERTAG_T + (uint32_t)k * VT_LINE, ras, (uint32_t)(s_w8[k] / 2 * h));
    }
    s_h = (uint16_t)h;
    s_asc = f->asc;
    s_ok = 1;
}

void om_vertag_draw(uint16_t bg, uint32_t a256, int z)
{
    int i, k, base;
    if (!s_ok || !a256) return;
    if (a256 > 256u) a256 = 256u;
    /* the LUT is sent only when it changes (the backdrop or the fade level moves) */
    if (bg != s_lut_bg || a256 != s_lut_a) {
        uint16_t lut[16];
        lut[0] = 0;
        for (i = 1; i < 16; i++)
            lut[i] = (uint16_t)(om_c555_mix(bg, 0x7FFF, (((k_ramp[i] * VT_LEVEL) >> 8) * a256) >> 8) | 0x8000u);
        om_v1_write(OM_VRAM_VERTAG_L, lut, 16);
        s_lut_bg = bg;
        s_lut_a = a256;
    }
    base = 224 - VT_SAFE - (int)om_face_label8.desc;      /* the second line's descenders stay inside the safe area */
    for (k = 1; k >= 0; k--, base -= (int)s_h - VT_TIGHT) {   /* right-aligned on each line's pen end, line 1 above */
        om_v1_sprite(320 - VT_SAFE - (int)s_w[k], base - (int)s_asc, OM_VRAM_VERTAG_T + (uint32_t)k * VT_LINE,
                     s_w8[k], s_h, OM_VRAM_VERTAG_L, 0, z);
    }
}
