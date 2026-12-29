/* menu/views/istlscene.c -- the start-up's scene: the logo as a planet, the comet around it, the loading line and bar.
 * Aether Online's connect screen shows it again. BSD-3-Clause. */
#include "istlscene.h"
#include <string.h>
#include "sgl.h"
#undef pal                     /* SGL.H's old-texture macro: om_logo_img has a pal field (logoblend.h) */
#include "anim.h"
#include "biglogo.h"
#include "boottime.h"
#include "interstitial.h"
#include "layout.h"
#include "logoblend.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "onboot.h"
#include "popup.h"
#include "text.h"
#include "theme.h"
#include "uifont.h"
#include "uitext.h"
#include "uiview.h"
#include "v1.h"
#include "vdp2theme.h"
#include "vertag.h"

/* VDP1 VRAM, inside the boot-only range. */
#define LOGO_W   OM_ISTL_LOGO_W

#define LOGO_H   OM_ISTL_LOGO_H
#define VRAM_LOGO   OM_VRAM_BOOTANIM                              /* 30,704 B */
#define VRAM_LABEL_LUT  0x31C20u                                      /* label: LUT, then its texture (<= 1,248 B) */
#define VRAM_LABEL_TEX  0x31C40u
#define VRAM_LINE_LUT  0x32120u                                      /* counts: LUT, then its texture (<= 2,240 B) */
#define VRAM_LINE_TEX  0x32140u
#define VRAM_END    0x32A00u

typedef char istl_vram_fits[VRAM_LOGO + LOGO_W * LOGO_H * 2u <= VRAM_LABEL_LUT && VRAM_END <= OM_VRAM_BOOTANIM + 45056u
                            ? 1 : -1];

/* Mockup geometry (boot2menu_mockup_render.py, native coordinates): menu/src/istlgeom.h, all of it inside
 * the 24 px safe area (test_istlgeom), since this screen shows before SETTINGS.INI is read. */
#define PLANET_X OM_ISTL_CX

#define PLANET_Y OM_ISTL_CY
#define ORBIT_RX OM_ISTL_RX
#define ORBIT_RY OM_ISTL_RY
#define LABEL_MID OM_ISTL_LAB_MID
#define LINE_MID OM_ISTL_CNT_MID
#define BAR_X0 OM_ISTL_BAR_X0
#define BAR_X1 OM_ISTL_BAR_X1
#define BAR_Y OM_ISTL_BAR_Y
#define LABEL_SPACING OM_ISTL_LAB_TRACK8

static int s_z_nearer;

#define Z_ORBIT_BACK (214 - s_z_nearer)
#define Z_COMET_BACK (212 - s_z_nearer)
#define Z_BIG_LOGO  (208 - s_z_nearer)
#define Z_ORBIT_FRONT (204 - s_z_nearer)
#define Z_COMET_FRONT (202 - s_z_nearer)
#define Z_SCENE_TEXT (200 - s_z_nearer)
uint32_t g_istl_begin_vbl, g_istl_ui_vbl;
int32_t g_istl_bar_q12;
uint8_t g_istl_bar_full, g_istl_quick;
static int s_logo_ok;

static int32_t s_bar_target = -1;  /* Aether Online's connect screen: the bar's target, Q12 (-1: the boot steps') */
static uint32_t s_counts_shown[3], s_counts_vbl;   /* the counts as last rasterized (ticking up), and when */
static uint32_t s_counts[3];
static int s_counts_dirty;
typedef struct { uint32_t lut, tex; uint16_t cap, w8, h, w, asc; int ok; } scene_text;
static scene_text s_label = { VRAM_LABEL_LUT, VRAM_LABEL_TEX, 192, 0, 0, 0, 0, 0 }, s_line = { VRAM_LINE_LUT,
                                                                      VRAM_LINE_TEX, 320, 0, 0, 0, 0, 0 };

/* sin in Q14 over a quarter wave (65 entries); angles are 0..255 per turn */
static const int16_t k_quarter_sine[65] = {
    0, 402, 804, 1205, 1606, 2006, 2404, 2801, 3196, 3590, 3981, 4370, 4756, 5139, 5520, 5897, 6270, 6639, 7005, 7366,
    7723, 8076, 8423, 8765, 9102, 9434, 9760, 10080, 10394, 10702, 11003, 11297, 11585, 11866, 12140, 12406, 12665,
    12916, 13160, 13395, 13623, 13842, 14053, 14256, 14449, 14635, 14811, 14978, 15137, 15286, 15426, 15557, 15679,
    15791, 15893, 15986, 16069, 16143, 16207, 16261, 16305, 16340, 16364, 16379, 16384 };

static int32_t __attribute__((noinline)) sine(uint32_t angle)   /* one copy (HWRAM budget) */
{
    angle &= 255u;
    if (angle < 64u) return k_quarter_sine[angle];
    if (angle < 128u) return k_quarter_sine[128u - angle];
    if (angle < 192u) return -k_quarter_sine[angle - 128u];
    return -k_quarter_sine[256u - angle];
}

static void orbit_point(uint32_t angle, int *x, int *y)
{   /* the orbit's point at angle a, tilted -17 degrees (istlgeom.h): two sines, once */
    int ex = (int)((ORBIT_RX * sine(angle + 64u)) >> 14), ey = (int)((ORBIT_RY * sine(angle)) >> 14);
    *x = PLANET_X + OM_ISTL_TX(ex, ey);
    *y = PLANET_Y + OM_ISTL_TY(ex, ey);
}

static int in_front(uint32_t angle) { return sine(angle) >= 0; }               /* the half in front of the planet */

static int behind_planet(int x, int y)
{   /* a far-half point the planet's circle would cover (the line-art logo is open in the middle) */
    int dx = x - PLANET_X, dy = y - PLANET_Y;
    return dx * dx + dy * dy < OM_ISTL_DISC_R * OM_ISTL_DISC_R;
}

static uint16_t backdrop_at(int x, int y) { return (uint16_t)(om_v2_bg_at(x, y) | 0x8000u); }

static uint16_t mix_code(uint16_t a, uint16_t b, uint32_t t256) { return (uint16_t)(om_c555_mix(a, b, t256) | 0x8000u);
                                                                  }

static void draw_orbit(uint32_t strength, uint16_t colour)
{
    uint32_t angle, tint = (46u * strength) >> 8;
    int xa, ya, xb, yb;
    if (!strength) return;
    orbit_point(0, &xa, &ya);
    for (angle = 0; angle < 256u; angle += 8u, xa = xb, ya = yb) {
        int front = in_front(angle + 4u), mx, my;
        orbit_point(angle + 8u, &xb, &yb);
        mx = (xa + xb) >> 1;
        my = (ya + yb) >> 1;
        if (!front && behind_planet(mx, my)) continue;
        om_v1_line(xa, ya, xb, yb, mix_code(backdrop_at(mx, my), colour, tint), 0, front ? Z_ORBIT_FRONT
                   : Z_ORBIT_BACK);
    }
}

/* the comet's trail: 22 segments of 2 angle units (1.08 rad, as the mockup's 60 x 0.018), alpha 255 * k^1.8 */
#define TRAIL_SEGMENTS 22

static const uint8_t k_trail[TRAIL_SEGMENTS] = { 255, 235, 215, 196, 178, 160, 144, 128, 113, 99, 86, 73, 62, 51, 41,
                                                 32, 25, 18,
                                        12, 7, 3, 1 };

static void draw_comet(uint32_t head, uint32_t strength, uint16_t colour)
{
    int i, xa, ya, xb, yb, x, y, front;
    if (!strength) return;
    orbit_point(head - 2u * TRAIL_SEGMENTS, &xb, &yb);
    for (i = TRAIL_SEGMENTS - 1; i >= 0; i--, xb = xa, yb = ya) {
        uint32_t angle = head - 2u * (uint32_t)i;
        int z;
        uint16_t shade;
        orbit_point(angle, &xa, &ya);
        front = in_front(angle - 1u);
        if (!front && behind_planet((xa + xb) >> 1, (ya + yb) >> 1)) continue;
        z = front ? Z_COMET_FRONT : Z_COMET_BACK;
        shade = mix_code(backdrop_at(xa, ya), colour, (k_trail[i] * strength) >> 8);
        om_v1_line(xa, ya, xb, yb, shade, 0, z);
        if (i < 8) om_v1_line(xa, ya + 1, xb, yb + 1, shade, 0, z);
    }
    x = xb;                                                    /* the head's point */
    y = yb;
    front = in_front(head);
    if (front || !behind_planet(x, y)) {
        int z = front ? Z_COMET_FRONT : Z_COMET_BACK;
        om_v1_quad(x - 2, y - 1, x + 2, y + 2, mix_code(backdrop_at(x, y), colour, (230u * strength) >> 8), 0, 0, z);
        om_v1_quad(x - 1, y, x + 1, y + 1, mix_code(backdrop_at(x, y), 0xFFFF, (220u * strength) >> 8), 0, 0, z);
    }
}

/* (i * 256 + 7) / 15: the 4 bpp coverage ramp (uitext.c) */
static const uint16_t k_ink_ramp[16] = { 0, 17, 34, 51, 68, 85, 102, 119, 137, 154, 171, 188, 205, 222, 239, 256 };

static void text_raster(scene_text *text, const om_face *face, const char *s, int spacing)
{
    uint8_t rows_px[640] __attribute__((aligned(4)));              /* on the stack (HWRAM budget): 4+ rows a band */
    int ink_w = om_uf_width_tracked(face, s, spacing), h = om_uf_height(face), w8 = (ink_w + 7) & ~7, y0, rows;
    if (w8 > text->cap) w8 = text->cap;
    rows = (int)(sizeof rows_px / (uint32_t)(w8 / 2));
    for (y0 = 0; y0 < h; y0 += rows) {
        int band = h - y0 < rows ? h - y0 : rows;
        memset(rows_px, 0, (uint32_t)(w8 / 2 * band));
        text->w = (uint16_t)om_uf_draw_tracked(face, s, rows_px, w8, w8, band, 0, face->asc - y0, spacing);
        om_v1_write_bytes(text->tex + (uint32_t)(w8 / 2 * y0), rows_px, (uint32_t)(w8 / 2 * band));
    }
    text->w8 = (uint16_t)w8;
    text->h = (uint16_t)h;
    text->asc = face->asc;
    text->ok = 1;
}

static void text_draw(const scene_text *text, const om_face *face, int mid, uint16_t ink, uint32_t strength)
{   /* centered on CX from its pen width; the LUT ramps from the background under it to fg, scaled by a256 */
    uint16_t lut[16], paper;
    int x = PLANET_X - (text->w >> 1), base = mid + face->mid, i;
    if (!text->ok || !strength) return;
    paper = backdrop_at(PLANET_X, mid);
    lut[0] = 0;
    for (i = 1; i < 16; i++)
        lut[i] = mix_code(paper, ink, (k_ink_ramp[i] * strength) >> 8);
    om_v1_write(text->lut, lut, 16);
    om_v1_sprite(x, base - text->asc, text->tex, text->w8, text->h, text->lut, 0, Z_SCENE_TEXT);
}


void om_istl_quick(void) { g_istl_quick = 1; }

uint32_t istl_ui_min_vbl(void) { return om_boot_min_ui(g_istl_quick, om_tv_is_pal()); }

static uint32_t ui_elapsed_q12(uint32_t now)
{   /* Q12: how far through the loading UI's minimum time we are (0 before it shows) */
    uint32_t elapsed;
    if (!g_istl_ui_vbl) return 0;
    elapsed = now - g_istl_ui_vbl;
    return elapsed >= istl_ui_min_vbl() ? (uint32_t)OM_Q : (elapsed << 12) / istl_ui_min_vbl();
}

static const uint16_t k_bar_steps[OM_BT_N + 1] = { 0, 683, 1365, 2048, 2731, 3413, 4096 };

void istl_draw_scene(uint32_t now, uint32_t ui, uint32_t tag_strength, int x0, int y0, int x1, int y1)
{
    const om_theme *theme = om_v2_theme();
    uint16_t accent = (uint16_t)(theme->cursor | 0x8000u), accent2 = (uint16_t)(theme->text_hi | 0x8000u);
    uint16_t text = (uint16_t)(theme->text | 0x8000u), orbit = om_c555_rgb(0x78B4F0), comet = om_c555_rgb(0xAAE1FF);
    uint32_t head = (now - g_istl_begin_vbl) << 2;
    if (s_logo_ok) {
        if (x1 - x0 + 1 == LOGO_W && y1 - y0 + 1 == LOGO_H)
            om_v1_sprite(x0, y0, VRAM_LOGO, LOGO_W, LOGO_H, 0, 0, Z_BIG_LOGO);
        else
            om_v1_scaled(x0, y0, x1, y1, VRAM_LOGO, LOGO_W, LOGO_H, 0, 0, 0, Z_BIG_LOGO);
    }
    /* the backdrop under the tag: the same point as before the box grew for a beta's number (x 233) */
    om_vertag_draw(backdrop_at(OM_BX(VERTAG)->x1 - 62, OM_BX(VERTAG)->y0 + 6), tag_strength, Z_SCENE_TEXT);
    if (!ui) return;
    draw_orbit(ui, orbit);
    draw_comet(head, ui, comet);
    text_draw(&s_label, &om_face_label8, LABEL_MID, accent2, ui);
    if (s_counts[0] != 0xFFFFFFFFu) { /* the counts tick up to the real totals over the minimum time (ui_elapsed_q12) */
        uint32_t elapsed = ui_elapsed_q12(now), shown[3], k;
        int changed = 0;
        for (k = 0; k < 3; k++) {
            shown[k] = s_counts[k] >= 0x80000u ? s_counts[k] : (s_counts[k] * elapsed) >> 12;   /* 32-bit: no libgcc */
            changed |= shown[k] != s_counts_shown[k];
        }
        /* 20 rasters a second at most */
        if (s_counts_dirty || (changed && (now - s_counts_vbl >= 3u || elapsed == OM_Q))) {
            char line[64], n[12];
            strcpy(line, om_itoa(n, (int)shown[0]));
            strcat(line, " games  \xC2\xB7  ");
            strcat(line, om_itoa(n, (int)shown[1]));
            strcat(line, " folders  \xC2\xB7  ");
            strcat(line, om_itoa(n, (int)shown[2]));
            strcat(line, " covers");
            text_raster(&s_line, &om_face_small, line, 0);
            for (k = 0; k < 3; k++) s_counts_shown[k] = shown[k];
            s_counts_vbl = now;
            s_counts_dirty = 0;
        }
    }
    text_draw(&s_line, &om_face_small, LINE_MID, mix_code(backdrop_at(PLANET_X, LINE_MID), text, 158u), ui);
    {   /* the bar: a ~15 % white track and the accent fill, 3 px with the corners cut (mockup radius 1) */
        int32_t target = s_bar_target >= 0 ? s_bar_target : g_istl_bar_full ? OM_Q : k_bar_steps[om_boot_done_count()];
        int32_t elapsed_q12 = (int32_t)ui_elapsed_q12(now);
        if (target > elapsed_q12) target = elapsed_q12;                           /* never ahead of the minimum time */
        int fill_end;
        uint16_t track = mix_code(backdrop_at(PLANET_X, BAR_Y + 1), 0xFFFF, (40u * ui) >> 8),
            fill = mix_code(backdrop_at(PLANET_X, BAR_Y + 1), accent, ui);
        g_istl_bar_q12 += (target - g_istl_bar_q12 + 3) >> 2;
        fill_end = BAR_X0 + (int)(((BAR_X1 - BAR_X0) * g_istl_bar_q12) >> 12);
        om_v1_quad(BAR_X0 + 1, BAR_Y, BAR_X1 - 1, BAR_Y + 2, track, 0, 0, Z_SCENE_TEXT);
        om_v1_quad(BAR_X0, BAR_Y + 1, BAR_X1, BAR_Y + 1, track, 0, 0, Z_SCENE_TEXT);
        if (fill_end > BAR_X0 + 1) {
            om_v1_quad(BAR_X0 + 1, BAR_Y, fill_end - 1, BAR_Y + 2, fill, 0, 0, Z_SCENE_TEXT);
            om_v1_quad(BAR_X0, BAR_Y + 1, fill_end, BAR_Y + 1, fill, 0, 0, Z_SCENE_TEXT);
        }
    }
}

void om_istl_counts(uint32_t games, uint32_t folders, uint32_t covers)
{
    if (s_counts[0] == games && s_counts[1] == folders && s_counts[2] == covers)
        return;                                                /* re-rasterized only on a change */
    s_counts[0] = games;
    s_counts[1] = folders;
    s_counts[2] = covers;
    s_counts_dirty = 1;
}

/* BIGLOGO.BIN in LWRAM (main.c reads it from the menu disc before API mode); until M6 the same table was
 * HWRAM .rodata (sbuild embed_blob om_biglogo). */
static const uint8_t *s_logo_file;

static uint32_t s_logo_len;
static int s_logo_rc = OM_E_SHORT;

void om_istl_set_logo(const uint8_t *file, uint32_t len, int read_rc)
{
    s_logo_file = read_rc ? NULL : file;
    s_logo_len = read_rc ? 0 : len;
    s_logo_rc = read_rc;
}

int om_istl_logo(const uint8_t **table, uint32_t *table_len)
{
    return s_logo_rc ? s_logo_rc : om_biglogo_open(s_logo_file, s_logo_len, table, table_len);
}

static uint16_t logo_backdrop(void *ctx, int x, int y)
{
    (void)ctx;
    return om_v2_bg_at(x, y);
}

/* The logo blended with the NBG1 backdrop behind its resting place (menu/src/logoblend.c) into VRAM_LOGO; scratch is
 * handed back zeroed. 0, or the logo's read/open/codec error. */
int istl_logo_upload(uint8_t *scratch, uint32_t len)
{
    const uint8_t *table;
    uint32_t table_len;
    int rc = om_istl_logo(&table, &table_len);
    if (!rc)                                                   /* 16-bit VDP1 VRAM writes */
        rc = om_biglogo_blend(table, table_len, scratch, len, LOGO_X0, LOGO_Y0, logo_backdrop, 0,
                              (volatile uint16_t *)(OM_CT(OM_VDP1_VRAM) + VRAM_LOGO));
    s_logo_ok = rc == 0;
    return rc;
}
void istl_scene_begin(void)
{
    g_istl_ui_vbl = 0;
    g_istl_bar_full = 0;
    g_istl_bar_q12 = 0;
    s_counts_shown[0] = s_counts_shown[1] = s_counts_shown[2] = 0xFFFFFFFFu;
    s_counts_vbl = 0;
    s_counts_dirty = 0;
    s_counts[0] = s_counts[1] = s_counts[2] = 0xFFFFFFFFu;    /* nothing known yet: no counts line */
    text_raster(&s_label, &om_face_label8, "LOADING YOUR LIBRARY", LABEL_SPACING);
}

static char s_online_label[24], s_online_line[64];

int om_istl_online_begin(uint8_t *scratch, uint32_t len)
{
    const uint8_t *table;
    uint32_t table_len, now = om_v2_vblanks();
    int rc = 0;
    if (!s_logo_rc && om_istl_logo(&table, &table_len) != 0) /* its LWRAM copy is damaged (a launch?): read it again */
        rc = om_disc_load(scratch, "BIGLOGO.BIN", OM_LW_BIGLOGO, OM_LW_BIGLOGO_MAX);
    if (!rc) rc = istl_logo_upload(scratch, len);
    else s_logo_ok = 0;
    g_istl_begin_vbl = now;
    g_istl_ui_vbl = now - istl_ui_min_vbl();                                /* the bar follows its target at once */
    s_counts[0] = 0xFFFFFFFFu;                                 /* no counts: the line is the status */
    g_istl_bar_q12 = 0;
    s_online_label[0] = s_online_line[0] = 0;
    s_label.ok = s_line.ok = 0;
    return rc;
}

void om_istl_online_draw(const char *label, const char *line, uint32_t q12)
{
    if (strcmp(label, s_online_label)) {
        strncpy(s_online_label, label, sizeof s_online_label - 1);
        text_raster(&s_label, &om_face_label8, s_online_label, LABEL_SPACING);
    }
    if (strcmp(line, s_online_line)) {
        strncpy(s_online_line, line, sizeof s_online_line - 1);
        text_raster(&s_line, &om_face_small, s_online_line, 0);
    }
    s_bar_target = (int32_t)q12;
    s_z_nearer = 74;
    istl_draw_scene(om_v2_vblanks(), 256u, 0, LOGO_X0, LOGO_Y0, LOGO_X1, LOGO_Y1);
    s_z_nearer = 0;
    s_bar_target = -1;
}
