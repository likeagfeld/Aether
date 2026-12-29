/* menu/views/interstitial.c -- see interstitial.h. BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#undef pal                     /* SGL.H's old-texture macro: om_logo_img has a pal field (logoblend.h) */
#include "anim.h"
#include "biglogo.h"
#include "bootanim.h"
#include "boottime.h"
#include "framepace.h"
#include "interstitial.h"
#include "istlgeom.h"
#include "layout.h"
#include "logoblend.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "onboot.h"
#include "pad.h"
#include "text.h"
#include "theme.h"
#include "uifont.h"
#include "uitext.h"
#include "uiview.h"
#include "v1.h"
#include "vdp2theme.h"
#include "vertag.h"
#include "yield.h"
#include "popup.h"

/* VDP1 VRAM, inside the boot-only range. */
#define LOGO_W   OM_ISTL_LOGO_W
#define LOGO_H   OM_ISTL_LOGO_H
#define VRAM_LOGO   OM_VRAM_BOOTANIM                              /* 30,704 B */
#define VRAM_LABEL_LUT  0x31C20u                                      /* label: LUT, then its texture (<= 1,248 B) */
#define VRAM_LABEL_TEX  0x31C40u
#define VRAM_LINE_LUT  0x32120u                                      /* counts: LUT, then its texture (<= 2,240 B) */
#define VRAM_LINE_TEX  0x32140u
#define VRAM_END    0x32A00u
typedef char istl_vram_fits[VRAM_LOGO + LOGO_W * LOGO_H * 2u <= VRAM_LABEL_LUT && VRAM_END <= OM_VRAM_BOOTANIM + 45056u ? 1 : -1];

/* Mockup geometry (boot2menu_mockup_render.py, native coordinates): menu/src/istlgeom.h, all of it inside
 * the 24 px safe area (test_istlgeom), since this screen shows before SETTINGS.INI is read. */
#define PLANET_X OM_ISTL_CX
#define PLANET_Y OM_ISTL_CY
#define ORBIT_RX OM_ISTL_RX
#define ORBIT_RY OM_ISTL_RY
#define LOGO_X0 (PLANET_X - LOGO_W / 2)             /* the logo's resting place, centred on the planet */
#define LOGO_Y0 (PLANET_Y - LOGO_H / 2)
#define LOGO_X1 (LOGO_X0 + LOGO_W - 1)
#define LOGO_Y1 (LOGO_Y0 + LOGO_H - 1)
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

/* V-blank counts (59.94 or 50 Hz alike: these are frames, not ms) */
#define FADE_IN_VBL   15u          /* 250 ms: logo + background up from the animation's black */
#define UI_AFTER_VBL   30u          /* the loading UI appears only if the start-up is still running ~0.5 s in */
#define UI_RAMP_VBL   12u
#define UI_MIN_NO_ANIM  OM_BOOT_UI_QUICK   /* anim=off: once shown, at least 0.4 s before the cut (no flash) */
#define READY_MAX_VBL 240u         /* om_istl_ready's own bound */
#define SLOW_MAX_VBL  600u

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

/* the comet's trail: 22 segments of 2 angle units (1.08 rad, as the mockup's 60 x 0.018), alpha 255 * k^1.8 */
#define TRAIL_SEGMENTS 22
static const uint8_t k_trail[TRAIL_SEGMENTS] = { 255, 235, 215, 196, 178, 160, 144, 128, 113, 99, 86, 73, 62, 51, 41, 32, 25, 18,
                                        12, 7, 3, 1 };
/* (i * 256 + 7) / 15: the 4 bpp coverage ramp (uitext.c) */
static const uint16_t k_ink_ramp[16] = { 0, 17, 34, 51, 68, 85, 102, 119, 137, 154, 171, 188, 205, 222, 239, 256 };
static const uint16_t k_bar_steps[OM_BT_N + 1] = { 0, 683, 1365, 2048, 2731, 3413, 4096 };

typedef struct { uint32_t lut, tex; uint16_t cap, w8, h, w, asc; int ok; } scene_text;
static scene_text s_label = { VRAM_LABEL_LUT, VRAM_LABEL_TEX, 192, 0, 0, 0, 0, 0 }, s_line = { VRAM_LINE_LUT, VRAM_LINE_TEX, 320, 0, 0, 0, 0, 0 };
enum { ISTL_LOADING, ISTL_GLIDE, ISTL_OVER };
static int s_stage = ISTL_OVER;   /* before the menu; the menu's glide and fades; over (or never begun) */
static uint32_t s_begin_vbl, s_last_vbl, s_ui_vbl, s_glide_vbl, s_slow_steps;
static uint16_t s_last_frc;    /* the FRC when the last frame's slSynch returned (the pacer's clock) */
static om_fpace s_pacer;          /* the pacer's estimates (framepace.h) */
static int32_t s_bar_q12;          /* the bar as shown, Q12 */
static int32_t s_bar_target = -1;  /* Aether Online's connect screen: the bar's target, Q12 (-1: the boot steps') */
static uint32_t s_counts_shown[3], s_counts_vbl;   /* the counts as last rasterized (ticking up), and when */
static uint32_t s_counts[3];
static int s_counts_dirty, s_logo_ok, s_bg_dipped;
static uint8_t s_anim;
static uint16_t s_glide_frames, s_wordmark_frames, s_panels_frames, s_content_frames, s_wordmark_from;
static uint16_t s_wordmark_in = 256, s_panels_in = 256, s_content_in = 256;
static int32_t s_glide_q12 = OM_Q;
static Uint16 s_pad_held, s_presses[8];
static uint8_t s_press_out, s_press_in;
/* The theme is not known before SETTINGS.INI. */
static uint32_t s_bg_vbl;
static uint8_t s_bg_wait, s_bar_full;
static void (*s_vblank_fn)(void) = om_v2_vblank;
static void (*s_idle_fn)(void);
#ifdef OMSAT_FAKECARD
#define GT_N 400u
uint32_t om_gt_n;
uint8_t om_gt_ph[GT_N];
uint16_t om_gt_gap[GT_N];
uint16_t om_gt_at[GT_N];       /* us from the last frame's slSynch return to this frame's start */
uint16_t om_gt_cost[GT_N];     /* us of this frame's build, its start to its slSynch call */
uint16_t om_gt_wait[GT_N];     /* us in its slSynch */
static uint8_t s_gt_phase;
void om_istl_gt_phase(int ph) { s_gt_phase = (uint8_t)ph; }
#endif

void om_istl_set_idle(void (*fn)(void)) { s_idle_fn = fn; }

static uint16_t backdrop_at(int x, int y) { return (uint16_t)(om_v2_bg_at(x, y) | 0x8000u); }
static uint16_t mix_code(uint16_t a, uint16_t b, uint32_t t256) { return (uint16_t)(om_c555_mix(a, b, t256) | 0x8000u); }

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

static void poll_presses(void)
{   /* presses (new edges) during the interstitial go to the menu's first frames (om_istl_take_press) */
    Uint16 held = om_pad_held(), pressed = (Uint16)(held & ~s_pad_held);
    s_pad_held = held;
    if (pressed && (uint8_t)(s_press_in - s_press_out) < 8u)
        s_presses[s_press_in++ & 7u] = pressed;
}

static Uint16 s_ok_mask = PER_DGT_TA;
void om_istl_set_ok(Uint16 mask) { s_ok_mask = mask; }

Uint16 om_istl_take_press(Uint16 live)
{
    Uint16 press;
    if (s_stage == ISTL_OVER && s_press_out == s_press_in) return live;
    if (live && (uint8_t)(s_press_in - s_press_out) < 8u)
        s_presses[s_press_in++ & 7u] = live;
    if (s_press_out == s_press_in) return 0;
    press = s_presses[s_press_out & 7u];
    if ((press & s_ok_mask) && s_stage != ISTL_OVER) return 0;
    s_press_out++;
    return press;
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
        om_v1_line(xa, ya, xb, yb, mix_code(backdrop_at(mx, my), colour, tint), 0, front ? Z_ORBIT_FRONT : Z_ORBIT_BACK);
    }
}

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

static uint8_t s_quick;
void om_istl_quick(void) { s_quick = 1; }
static uint32_t ui_min_vbl(void) { return om_boot_min_ui(s_quick, om_tv_is_pal()); }

static uint32_t ui_elapsed_q12(uint32_t now)
{   /* Q12: how far through the loading UI's minimum time we are (0 before it shows) */
    uint32_t elapsed;
    if (!s_ui_vbl) return 0;
    elapsed = now - s_ui_vbl;
    return elapsed >= ui_min_vbl() ? (uint32_t)OM_Q : (elapsed << 12) / ui_min_vbl();
}

static void draw_scene(uint32_t now, uint32_t ui, uint32_t tag_strength, int x0, int y0, int x1, int y1)
{
    const om_theme *theme = om_v2_theme();
    uint16_t accent = (uint16_t)(theme->cursor | 0x8000u), accent2 = (uint16_t)(theme->text_hi | 0x8000u);
    uint16_t text = (uint16_t)(theme->text | 0x8000u), orbit = om_c555_rgb(0x78B4F0), comet = om_c555_rgb(0xAAE1FF);
    uint32_t head = (now - s_begin_vbl) << 2;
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
    if (s_counts[0] != 0xFFFFFFFFu) {   /* the counts tick up to the real totals over the minimum time (ui_elapsed_q12) */
        uint32_t elapsed = ui_elapsed_q12(now), shown[3], k;
        int changed = 0;
        for (k = 0; k < 3; k++) {
            shown[k] = s_counts[k] >= 0x80000u ? s_counts[k] : (s_counts[k] * elapsed) >> 12;   /* 32-bit: no libgcc */
            changed |= shown[k] != s_counts_shown[k];
        }
        if (s_counts_dirty || (changed && (now - s_counts_vbl >= 3u || elapsed == OM_Q))) {   /* 20 rasters a second at most */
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
        int32_t target = s_bar_target >= 0 ? s_bar_target : s_bar_full ? OM_Q : k_bar_steps[om_boot_done_count()];
        int32_t elapsed_q12 = (int32_t)ui_elapsed_q12(now);
        if (target > elapsed_q12) target = elapsed_q12;                           /* never ahead of the minimum time */
        int fill_end;
        uint16_t track = mix_code(backdrop_at(PLANET_X, BAR_Y + 1), 0xFFFF, (40u * ui) >> 8), fill = mix_code(backdrop_at(PLANET_X, BAR_Y + 1), accent, ui);
        s_bar_q12 += (target - s_bar_q12 + 3) >> 2;
        fill_end = BAR_X0 + (int)(((BAR_X1 - BAR_X0) * s_bar_q12) >> 12);
        om_v1_quad(BAR_X0 + 1, BAR_Y, BAR_X1 - 1, BAR_Y + 2, track, 0, 0, Z_SCENE_TEXT);
        om_v1_quad(BAR_X0, BAR_Y + 1, BAR_X1, BAR_Y + 1, track, 0, 0, Z_SCENE_TEXT);
        if (fill_end > BAR_X0 + 1) {
            om_v1_quad(BAR_X0 + 1, BAR_Y, fill_end - 1, BAR_Y + 2, fill, 0, 0, Z_SCENE_TEXT);
            om_v1_quad(BAR_X0, BAR_Y + 1, fill_end, BAR_Y + 1, fill, 0, 0, Z_SCENE_TEXT);
        }
    }
}

static uint32_t ui_alpha(uint32_t now)
{
    uint32_t elapsed;
    if (!s_ui_vbl) return 0;
    elapsed = now - s_ui_vbl;
    return elapsed >= UI_RAMP_VBL ? 256u : elapsed * 21u + 4u;
}

static void picture_offset(int v)
{
    slColOffsetA((Sint16)v, (Sint16)v, (Sint16)v);
}

static void logo_offset(int v)
{
    slColOffsetB((Sint16)v, (Sint16)v, (Sint16)v);
}

static int bg_level(uint32_t now)
{   /* the background's offset A: -255 until its ramp starts, then up over FADE_IN_VBL V-blanks */
    uint32_t elapsed;
    if (!s_bg_vbl) return -255;
    elapsed = now - s_bg_vbl;
    return elapsed >= FADE_IN_VBL ? 0 : -255 + 17 * (int)elapsed;           /* 255 / 15 = 17 */
}

static void bg_fade_begin(uint32_t now)
{
    if (!s_bg_vbl) s_bg_vbl = now ? now : 1u;
}

static void offsets_clear(void)
{   /* every layer back on offset A and no offset (menu/ui/fade.c's fades use A) */
    picture_offset(0);
    logo_offset(0);
    slColOffsetOff(SPRON | NBG0ON | NBG1ON | NBG2ON | BACKON);
    slColOffsetAUse(SPRON | NBG1ON | BACKON);
}

/* One pre-menu frame (one slSynch). Its build time (here to the slSynch call) feeds the pacer's estimate. */
static void scene_frame(void)
{
    uint32_t now = om_v2_vblanks(), elapsed = now - s_begin_vbl;
    uint16_t start_frc = om_ut_frc();
    if (s_stage != ISTL_LOADING) return;
#ifdef OMSAT_FAKECARD
    if (om_gt_n < GT_N) {
        om_gt_ph[om_gt_n] = s_gt_phase;
        om_gt_gap[om_gt_n] = (uint16_t)(now - s_last_vbl);
        om_gt_at[om_gt_n] = (uint16_t)om_ut_frc_us((uint16_t)(start_frc - s_last_frc));
    }
#endif
    poll_presses();
    if (!s_ui_vbl && elapsed >= UI_AFTER_VBL) {
        s_ui_vbl = now;
        om_boot_set_shown();
    }
    if (elapsed >= UI_AFTER_VBL && !s_bg_wait) bg_fade_begin(now);
    logo_offset(elapsed < FADE_IN_VBL ? -255 + 17 * (int)elapsed : 0);            /* the logo: up from black at once */
    if (!s_bg_wait || s_bg_vbl) picture_offset(bg_level(now));
    om_v1_begin();
    draw_scene(now, ui_alpha(now), 256u, LOGO_X0, LOGO_Y0, LOGO_X1, LOGO_Y1);
    elapsed = om_ut_frc_us((uint16_t)(om_ut_frc() - start_frc));
    om_fpace_drawn(&s_pacer, elapsed);
#ifdef OMSAT_FAKECARD
    if (om_gt_n < GT_N) om_gt_cost[om_gt_n] = (uint16_t)elapsed;
    start_frc = om_ut_frc();
#endif
    slSynch();
    s_last_vbl = om_v2_vblanks();
    s_last_frc = om_ut_frc();
#ifdef OMSAT_FAKECARD
    if (om_gt_n < GT_N) om_gt_wait[om_gt_n++] = (uint16_t)om_ut_frc_us((uint16_t)(s_last_frc - start_frc));
#endif
}

static void frame_if_due(void)
{
    uint32_t since = om_ut_frc_us((uint16_t)(om_ut_frc() - s_last_frc));
    if (s_stage == ISTL_LOADING && om_fpace_due(&s_pacer, since, om_v2_vblanks() - s_last_vbl, om_tv_is_pal() ? OM_FPACE_PAL_US : OM_FPACE_NTSC_US))
        scene_frame();
}

void om_istl_status(void) { frame_if_due(); }
void om_istl_frame(void) { scene_frame(); }

static void boot_step_hook(int step, int ended)
{
    if (ended && step == OM_BT_BG) {                           /* the theme's background is in: bring it up */
        s_bg_wait = 0;
        bg_fade_begin(om_v2_vblanks());
    }
    frame_if_due();
#ifdef OMSAT_FAKECARD
    s_gt_phase = (uint8_t)(ended ? 0x10 + step : 1 + step);    /* steps 1..6 while open, 0x10+ after one ends */
#endif
    if (ended && s_slow_steps && step < OM_BT_RASTER) {              /* fake build: hardware-like step times for captures */
        uint32_t until = om_v2_vblanks() + (s_slow_steps < SLOW_MAX_VBL ? s_slow_steps : SLOW_MAX_VBL);
        while ((int32_t)(om_v2_vblanks() - until) < 0 && s_stage == ISTL_LOADING)
            scene_frame();
    }
    /* no boot-timing overlay here; the diagnostics screen (diag.c, page 2) is its one display */
}

void om_istl_slow(uint32_t vblanks) { s_slow_steps = vblanks; }

static uint16_t logo_backdrop(void *ctx, int x, int y)
{
    (void)ctx;
    return om_v2_bg_at(x, y);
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

/* The logo blended with the NBG1 backdrop behind its resting place (menu/src/logoblend.c) into VRAM_LOGO; scratch is
 * handed back zeroed. 0, or the logo's read/open/codec error. */
static int logo_upload(uint8_t *scratch, uint32_t len)
{
    const uint8_t *table;
    uint32_t table_len;
    int rc = om_istl_logo(&table, &table_len);
    if (!rc)                                                   /* 16-bit VDP1 VRAM writes */
        rc = om_biglogo_blend(table, table_len, scratch, len, LOGO_X0, LOGO_Y0, logo_backdrop, 0,
                              (volatile uint16_t *)(OM_CT(OM_VDP1_VRAM) + VRAM_LOGO));
    return rc;
}

int om_istl_begin(uint8_t *scratch, uint32_t len)
{
    int rc;
    s_stage = ISTL_LOADING;
    s_bg_dipped = 0;
    s_ui_vbl = s_bg_vbl = 0;
    s_bg_wait = s_bar_full = 0;
    s_bar_q12 = 0;
    s_counts_shown[0] = s_counts_shown[1] = s_counts_shown[2] = 0xFFFFFFFFu;
    s_counts_vbl = 0;
    s_press_out = s_press_in = 0;
    s_counts_dirty = 0;
    s_counts[0] = s_counts[1] = s_counts[2] = 0xFFFFFFFFu;    /* nothing known yet: no counts line */
    s_pad_held = om_pad_held();                                    /* a held skip button is not a press */
    slIntFunction(s_vblank_fn);                                   /* the V-blank counter, or the chain that calls it */
    rc = logo_upload(scratch, len);                            /* over the built-in gradient (main.c, om_v2_bg_gradient) */
    s_logo_ok = rc == 0;
    text_raster(&s_label, &om_face_label8, "LOADING YOUR LIBRARY", LABEL_SPACING);
    om_vertag_init();                                          /* already done by the boot animation, if it ran */
    picture_offset(-255);
    logo_offset(-255);
    slColOffsetOff(NBG0ON | NBG2ON);
    slColOffsetBUse(SPRON);
    slColOffsetAUse(NBG1ON | BACKON);
    slColOffsetOn(SPRON | NBG1ON | BACKON);
    slScrDisp(NBG0ON | NBG1ON | NBG2ON | NBG3OFF | RBG0OFF);   /* as om_v2_init */
    s_begin_vbl = s_last_vbl = om_v2_vblanks();
    bg_fade_begin(s_begin_vbl);                                               /* the built-in gradient: up with the logo */
    om_boot_begin(boot_step_hook);
    scene_frame();
    return rc;
}

void om_istl_fade_in(void)
{
    uint32_t k;
    for (k = 0; k < FADE_IN_VBL + 4u; k++) {
        if (k >= 2u && om_v2_vblanks() - s_begin_vbl >= FADE_IN_VBL) break;
        scene_frame();
    }
    scene_frame();                                                   /* the last ramp step's offsets, submitted */
    om_yield_fn = om_yield_draw_fn = frame_if_due;                     /* the loads from here to om_istl_ready draw frames */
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

void om_istl_abort(void)
{
    if (om_yield_fn == frame_if_due) om_yield_fn = 0;
    if (om_yield_draw_fn == frame_if_due) om_yield_draw_fn = 0;
    s_stage = ISTL_OVER;
    offsets_clear();
    om_v1_begin();
}

int om_istl_active(void) { return s_stage != ISTL_OVER; }
void om_istl_set_vblank_chain(void (*fn)(void)) { s_vblank_fn = fn ? fn : om_v2_vblank; }
int om_istl_menu_visible(void) { return s_stage == ISTL_OVER || (s_stage == ISTL_GLIDE && s_content_in > 0); }

void om_istl_bg_dip(int changes)
{
    int step;
    if (s_stage != ISTL_LOADING || !changes || !s_bg_vbl) return;
    s_bg_vbl = 0;
    s_bg_wait = 1;
    s_bg_dipped = 1;                                              /* om_istl_rebind re-blends the logo's edges */
    for (step = 1; step <= 8; step++) {                                 /* bounded: 8 frames */
        picture_offset(step == 8 ? -255 : -32 * step);
        scene_frame();
    }
}

void om_istl_rebind(uint8_t *scratch, uint32_t len)
{   /* after show_theme under a dip, the logo's edges are re-blended with the theme's own background */
    if (s_stage != ISTL_LOADING || !s_bg_dipped || !s_logo_ok) return;
    s_bg_dipped = 0;
    s_logo_ok = logo_upload(scratch, len) == 0;
}

void om_istl_ready(uint8_t anim)
{
    uint32_t fps = om_tv_is_pal() ? 5000u : 5994u, limit = om_v2_vblanks() + READY_MAX_VBL + OM_BOOT_UI_NTSC;
    uint32_t hold = anim == OM_ANIM_OFF ? UI_MIN_NO_ANIM : ui_min_vbl();
    if (s_stage != ISTL_LOADING) return;
    s_bg_wait = 0;
    bg_fade_begin(om_v2_vblanks());                                    /* step 3 has ended by now */
    s_bar_full = 1;                                            /* M1: the bar reads full before the glide */
    if (anim != OM_ANIM_OFF && !s_ui_vbl && !s_quick) {       /* final M3 round (user): the loading UI ALWAYS shows, */
        s_ui_vbl = om_v2_vblanks();                           /* even when the library loaded sooner; anim=off keeps */
        om_boot_set_shown();                                   /* the instant cut */
    }
#ifdef OMSAT_FAKECARD
    s_gt_phase = 0x20;                                         /* the ready loop (the art prefetch) */
#endif
    for (;;) {                                                 /* bounded: READY_MAX_VBL + 4 s of V-blanks */
        uint32_t now = om_v2_vblanks();
        if ((now - s_begin_vbl >= FADE_IN_VBL && now - s_bg_vbl >= FADE_IN_VBL && (!s_ui_vbl || (now - s_ui_vbl >= hold &&
             s_bar_q12 >= OM_Q - 16))) || (int32_t)(now - limit) >= 0)
            break;
        if (s_idle_fn) s_idle_fn();                                  /* the art cache's prefetch, bounded per frame */
        scene_frame();
    }
    if (om_yield_fn == frame_if_due) om_yield_fn = 0;                  /* the menu's own loop draws from here */
    if (om_yield_draw_fn == frame_if_due) om_yield_draw_fn = 0;
    offsets_clear();
    s_anim = anim;
    s_glide_frames = om_anim_frames(300, anim, 0, fps);
    s_wordmark_frames = om_anim_frames(150, anim, 0, fps);
    s_panels_frames = om_anim_frames(130, anim, 0, fps);
    s_content_frames = om_anim_frames(180, anim, 0, fps);
    s_wordmark_from = (uint16_t)((s_glide_frames * 251u) >> 8);                /* the wordmark starts at ~98 % of the glide */
    s_wordmark_in = s_panels_in = s_content_in = 0;
    s_glide_q12 = 0;
    s_glide_vbl = 0;
    s_stage = ISTL_GLIDE;
    poll_presses();
    om_pad_prime();                                            /* what is held now was buffered already */
}

static uint16_t ramp_at(uint32_t elapsed, uint32_t start, uint32_t frames)
{
    if (elapsed < start) return 0;
    if (!frames || elapsed - start >= frames) return 256;
    return (uint16_t)(((elapsed - start) << 8) / frames);
}

static void nbg2_ratio(uint16_t strength)
{
    const om_theme *theme = om_v2_theme();
    uint8_t ratio = theme->panel_alpha >= 100 ? 0 : om_cc_ratio(theme->panel_alpha);
    slColRateNbg2((Uint16)(31 - (((31 - ratio) * strength) >> 8)));
    slColorCalcOn(strength >= 256 && theme->panel_alpha >= 100 ? 0 : NBG2ON);   /* as om_v2_apply_colors */
}

void om_istl_menu_tick(void)
{
    uint32_t now = om_v2_vblanks(), elapsed, panels_from, content_from;
    if (s_stage != ISTL_GLIDE) return;
    if (!s_glide_vbl) s_glide_vbl = now ? now : 1u;
    elapsed = now - s_glide_vbl;
    s_glide_q12 = s_glide_frames ? (elapsed >= s_glide_frames ? OM_Q : (int32_t)((elapsed << 12) / s_glide_frames)) : OM_Q;
    s_wordmark_in = ramp_at(elapsed, s_wordmark_from, s_wordmark_frames);
    panels_from = (uint32_t)s_wordmark_from + s_wordmark_frames;
    s_panels_in = ramp_at(elapsed, panels_from, s_panels_frames);
    content_from = panels_from + s_panels_frames;
    s_content_in = ramp_at(elapsed, content_from, s_content_frames);
    nbg2_ratio(s_panels_in);
    if (s_content_in >= 256 && s_glide_q12 >= OM_Q) {
        s_stage = ISTL_OVER;                                           /* over: the theme's ratio and CC are back */
        s_quick = 0;                                           /* the boot's only: om_istl_online_begin's bar is the 4 s one */
    }
}

int om_istl_draw_logo(void)
{
    int32_t eased;
    int x0, y0, x1, y1, header[4];
    uint32_t now, ui;
    if (s_stage != ISTL_GLIDE || s_glide_q12 >= OM_Q) return 0;
    eased = om_ease_out(s_glide_q12);
    /* the glide ends where the menu draws the header logo: its LOGO box through the safe area in force */
    om_safe_rect(&g_om_safe, OM_BX(LOGO)->x0, OM_BX(LOGO)->y0, OM_BX(LOGO)->x1, OM_BX(LOGO)->y1, header);
    x0 = LOGO_X0 + (int)(((header[0] - LOGO_X0) * eased) >> 12);
    y0 = LOGO_Y0 + (int)(((header[1] - LOGO_Y0) * eased) >> 12);
    x1 = LOGO_X1 + (int)(((header[2] - LOGO_X1) * eased) >> 12);
    y1 = LOGO_Y1 + (int)(((header[3] - LOGO_Y1) * eased) >> 12);
    now = om_v2_vblanks();
    ui = ui_alpha(now);                                        /* the loading UI fades out over the glide's first half, */
    ui = eased >= OM_Q / 2 ? 0 : (ui * (uint32_t)(OM_Q / 2 - eased)) >> 11;   /* by its eased position */
    draw_scene(now, ui, eased >= OM_Q / 2 ? 0u : (256u * (uint32_t)(OM_Q / 2 - eased)) >> 11, x0, y0, x1, y1);   /* the tag too */
    return 1;
}

static char s_online_label[24], s_online_line[64];

int om_istl_online_begin(uint8_t *scratch, uint32_t len)
{
    const uint8_t *table;
    uint32_t table_len, now = om_v2_vblanks();
    int rc = 0;
    if (!s_logo_rc && om_istl_logo(&table, &table_len) != 0)                   /* its LWRAM copy is damaged (a launch?): read it again */
        rc = om_disc_load(scratch, "BIGLOGO.BIN", OM_LW_BIGLOGO, OM_LW_BIGLOGO_MAX);
    if (!rc) rc = logo_upload(scratch, len);
    s_logo_ok = rc == 0;
    s_begin_vbl = now;
    s_ui_vbl = now - ui_min_vbl();                                /* the bar follows its target at once */
    s_counts[0] = 0xFFFFFFFFu;                                 /* no counts: the line is the status */
    s_bar_q12 = 0;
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
    draw_scene(om_v2_vblanks(), 256u, 0, LOGO_X0, LOGO_Y0, LOGO_X1, LOGO_Y1);
    s_z_nearer = 0;
    s_bar_target = -1;
}

uint16_t om_istl_in(int part)
{
    if (s_stage == ISTL_OVER) return 256;
    if (s_stage == ISTL_LOADING) return 0;
    return part == OM_ISTL_WORDMARK ? s_wordmark_in : part == OM_ISTL_PANELS ? s_panels_in : s_content_in;
}
