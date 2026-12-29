/* menu/launcher/lgdraw.c -- text and pictures over the launcher's eye film, on NBG0, see lgfx.h. BSD-3-Clause. */
#include "lgparts.h"
#include "lorbpage.h"
#include "uifont.h"

extern char font8x8_basic[128][8];      /* vdp2txt.c's (public domain) */

#define PIXEL(x, y) VRAM16[(y) * (int)ROW + (x)]
#define COVER16     ((uint16_t *)OM_LG_COVER)
#define RASTER      ((uint8_t *)OM_LG_RAST)

uint16_t om_lg_mix(uint16_t a, uint16_t b, uint32_t t)
{
    uint32_t r = (a & 31u) + ((((b & 31u) - (a & 31u)) * t + 128u) >> 8);
    uint32_t g = ((a >> 5) & 31u) + (((((b >> 5) & 31u) - ((a >> 5) & 31u)) * t + 128u) >> 8);
    uint32_t bl = ((a >> 10) & 31u) + (((((b >> 10) & 31u) - ((a >> 10) & 31u)) * t + 128u) >> 8);
    return (uint16_t)(0x8000u | ((bl & 31u) << 10) | ((g & 31u) << 5) | (r & 31u));
}
/* a raster's 4 bits of ink: fg over bg */
static uint16_t ink(uint16_t bg, uint16_t fg, uint32_t c) { return c == 15u ? fg : om_lg_mix(bg, fg, c * 17u); }

/* --- boxes -------------------------------------------------------------------------------------------------------- */
static int clip(int *x0, int *y0, int *x1, int *y1)
{
    if (*x0 < 0) *x0 = 0;
    if (*y0 < 0) *y0 = 0;
    if (*x1 > W - 1) *x1 = W - 1;
    if (*y1 > H - 1) *y1 = H - 1;
    return *x0 <= *x1 && *y0 <= *y1;
}
void om_lg_fill(int x0, int y0, int x1, int y1, uint16_t c)
{
    int x, y;
    if (!clip(&x0, &y0, &x1, &y1)) return;
    for (y = y0; y <= y1; y++)
        for (x = x0; x <= x1; x++) PIXEL(x, y) = c;
}
void om_lg_clear(int x0, int y0, int x1, int y1) { om_lg_fill(x0, y0, x1, y1, 0); }
void om_lg_hbar(int x0, int y0, int x1, int y1, uint16_t c0, uint16_t c1)
{
    int x, y, n = x1 - x0 > 0 ? x1 - x0 : 1, from = x0;
    if (!clip(&x0, &y0, &x1, &y1)) return;
    for (x = x0; x <= x1; x++) {
        uint16_t c = om_lg_mix(c0, c1, (uint32_t)((x - from) * 256 / n));
        for (y = y0; y <= y1; y++) PIXEL(x, y) = c;
    }
}

/* every 4th pixel each way of the frame now on screen */
uint16_t om_lg_under(int x0, int y0, int x1, int y1)
{
    uint32_t r = 0, g = 0, b = 0, n = 0;
    int x, y;
    if (!g_film.ok || !clip(&x0, &y0, &x1, &y1)) return OM_LG_NIGHT;
    for (y = y0; y <= y1; y += 4)
        for (x = x0; x <= x1; x += 4) {
            uint16_t c = om_lbg_color(&g_film.file, PIX8[y * W + x]);
            r += c & 31u; g += (c >> 5) & 31u; b += (c >> 10) & 31u; n++;
        }
    return (uint16_t)(0x8000u | ((b / n) << 10) | ((g / n) << 5) | (r / n));
}

/* --- text --------------------------------------------------------------------------------------------------------- */
int om_lg_width(int face, const char *str) { return om_uf_width(om_face_get(face), str); }

static uint32_t raster_ink(int stride, int x, int y)
{
    uint8_t b = RASTER[y * (stride >> 1) + (x >> 1)];
    return (x & 1) ? (b & 15u) : (b >> 4);
}

/* a raster of w dots cleared; its stride, 0: no room */
static int raster_begin(int w, int h)
{
    int stride = (w + 1) & ~1;
    if (w <= 0 || stride / 2 * h > (int)OM_LG_RAST_MAX) return 0;
    memset(RASTER, 0, (uint32_t)(stride / 2 * h));
    return stride;
}

/* str in a box of box_w px, scrolled by off, a second copy 24 px behind it; one that fits stays. Its stride */
static int raster_text(const om_face *face, const char *str, int box_w, int32_t off, int fade)
{
    int w = om_uf_width(face, str), h = face->asc + face->desc, stride = raster_begin(box_w, h);
    if (!stride) return 0;
    if (w <= box_w) off = 0;
    else off %= w + 24;
    om_uf_draw(face, str, RASTER, stride, box_w, h, -off, face->asc);
    if (off && w - off < box_w) om_uf_draw(face, str, RASTER, stride, box_w, h, w + 24 - off, face->asc);
    if (!off && w > box_w && fade) om_uf_fade(RASTER, stride, h, box_w - 12, 12);
    return stride;
}

/* solid: the box's empty pixels become transparent in the same pass, so moving text never blinks */
static void draw_raster(int x, int top, int w, int h, int stride, uint16_t fg, uint16_t bg, int solid)
{
    int i, j;
    for (j = 0; j < h; j++) {
        int y = top + j;
        if (y < 0 || y >= H) continue;
        for (i = 0; i < w; i++) {
            uint32_t c = raster_ink(stride, i, j);
            if (x + i < 0 || x + i >= W) continue;
            if (c) PIXEL(x + i, y) = ink(bg, fg, c);
            else if (solid) PIXEL(x + i, y) = 0;
        }
    }
}

int om_lg_text(int f, int x, int base, int maxw, const char *str, uint16_t fg, uint16_t bg, int flags)
{
    const om_face *face = om_face_get(f);
    int w = om_uf_width(face, str), stride;
    if (maxw > 0 && w > maxw) w = maxw;
    if (!(stride = raster_text(face, str, w, 0, flags & OM_LG_FADE))) return 0;
    if (flags & OM_LG_RIGHT) x -= w;
    if (!bg) bg = om_lg_under(x, base - face->asc, x + w - 1, base + face->desc);
    draw_raster(x, base - face->asc, w, face->asc + face->desc, stride, fg, bg, flags & OM_LG_SOLID);
    return w;
}

int om_lg_marquee(int f, int x, int base, int box_w, const char *str, uint16_t fg, uint16_t bg, int32_t off)
{
    const om_face *face = om_face_get(f);
    int stride = raster_text(face, str, box_w, off, 1);
    if (!stride) return 0;
    if (!bg) bg = om_lg_under(x, base - face->asc, x + box_w - 1, base + face->desc);
    draw_raster(x, base - face->asc, box_w, face->asc + face->desc, stride, fg, bg, 1);
    return box_w;
}

void om_lg_bartext(int x0, int y0, int x1, int y1, uint16_t c0, uint16_t c1, uint16_t edge, int f, int tx, int base,
                   int box_w, const char *str, uint16_t fg, int32_t off)
{
    const om_face *face = om_face_get(f);
    int h = face->asc + face->desc, top = base - face->asc, stride = raster_text(face, str, box_w, off, 1), x, y;
    int n = x1 - x0 > 0 ? x1 - x0 : 1;
    for (y = y0; y <= y1; y++) {
        if (y < 0 || y >= H) continue;
        for (x = x0; x <= x1; x++) {
            uint16_t c = x < x0 + 2 ? edge : om_lg_mix(c0, c1, (uint32_t)((x - x0) * 256 / n));
            int i = x - tx, j = y - top;
            if (stride && i >= 0 && i < box_w && j >= 0 && j < h) {
                uint32_t k = raster_ink(stride, i, j);
                if (k) c = ink(c, fg, k);
            }
            if (x >= 0 && x < W) PIXEL(x, y) = c;
        }
    }
}

int om_lg_tracked(int x, int base, const char *str, uint16_t fg)
{
    const om_face *face = om_face_get(OM_LGF_LABEL);
    int w = om_uf_width_tracked(face, str, 13), h = face->asc + face->desc, stride = (w + 1) & ~1;
    if (stride / 2 * h > (int)OM_LG_RAST_MAX) return 0;
    memset(RASTER, 0, (uint32_t)(stride / 2 * h));
    om_uf_draw_tracked(face, str, RASTER, stride, w, h, 0, face->asc, 13);
    draw_raster(x, base - face->asc, w, h, stride, fg, om_lg_under(x, base - face->asc, x + w - 1, base), 0);
    return w;
}

void om_lg_mono(int x, int y, const char *str, uint16_t fg, uint16_t bg)
{
    int i, j;
    for (; *str && x <= W - 8; str++, x += 8)
        for (j = 0; j < 8; j++) {
            uint8_t row = (uint8_t)font8x8_basic[(uint8_t)*str & 0x7Fu][j];
            for (i = 0; i < 8; i++) PIXEL(x + i, y + j) = (row >> i) & 1u ? fg : bg;
        }
}

/* --- pictures ----------------------------------------------------------------------------------------------------- */
static void draw_no_art(int x0, int y0, int w, int h)
{
    uint16_t fill = OM_LG_RGB(0x2A3046);
    om_lg_fill(x0, y0, x0 + w - 1, y0 + h - 1, OM_LG_RGB(0x46506A));
    om_lg_fill(x0 + 1, y0 + 1, x0 + w - 2, y0 + h - 2, fill);
    om_lg_text(OM_LGF_SMALL, x0 + (w - om_lg_width(OM_LGF_SMALL, "NO ART")) / 2, y0 + h / 2 + 4, 0, "NO ART",
               OM_LG_RGB(0xC8C8D2), fill, 0);
}

/* the loading screen's box (layout.h LD_COVER_TALL / LD_COVER_SQ) with a soft shadow and a lit top edge */
void om_lg_cover(int dim, int compact)
{
    int art_w = (int)g_cover_w, art_h = (int)g_cover_h, tall = !art_w || art_h > art_w;
    int x0 = compact ? 200 : 190, y0 = tall ? (compact ? 16 : 22) : (compact ? 40 : 57);
    int w = compact ? 96 : 108, h = tall ? (compact ? 150 : 169) : w, x, y;
    om_lg_fill(x0 + 4, y0 + 5, x0 + w + 3, y0 + h + 4,
               om_lg_mix(om_lg_under(x0 + 4, y0 + 4, x0 + w + 4, y0 + h + 4), 0x8000u, 150));
    if (!art_w) { draw_no_art(x0, y0, w, h); return; }
    for (y = 0; y < h; y++) {
        const uint16_t *row = COVER16 + y * art_h / h * art_w;
        for (x = 0; x < w; x++) {
            uint16_t c = row[x * art_w / w];
            if (!(c & 0x8000u)) c = 0x8000u;
            PIXEL(x0 + x, y0 + y) = dim ? om_lg_mix(c, 0x8421u, 160) : c;
        }
    }
    for (x = 0; x < w; x++) PIXEL(x0 + x, y0) = om_lg_mix(PIXEL(x0 + x, y0), OM_LG_RGB(0x9AA6B8), 90);
}

/* the footer: its 22x15 logo (24 wide; lorbpage.c's BIGLOGO.BIN copy), then the product name */
void om_lg_brand(void)
{
    const uint8_t *logo = om_orbp_footlogo();
    int x, y;
    for (y = 0; logo && y < 15; y++)
        for (x = 0; x < 24; x++) {
            uint16_t c = om_be16(logo + 2u * (uint32_t)(y * 24 + x));
            if (c & 0x8000u) PIXEL(16 + x, 200 + y) = c;
        }
    (void)om_lg_text(OM_LGF_LABEL, 42, 211, 0, "AETHER", om_lg_c.txt, 0, 0);
}
