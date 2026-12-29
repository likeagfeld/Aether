/* menu/views/loaddraw.c -- the loading screen drawn: the cover and its reflection, the texts, the checklist, the bar.
 * BSD-3-Clause. */
#include "loadscreen.h"
#include <string.h>
#include "sgl.h"
#include "anim.h"
#include "art.h"
#include "layout.h"
#include "ldtext.h"
#include "loadfilm.h"
#include "logo.h"
#include "marquee.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "safearea.h"
#include "uiline.h"
#include "v1.h"
#include "vdp2theme.h"

enum {   /* Z bands (menu/ui/v1.h): bigger is further back */
    Z_LD_REFLCLIP = 200, Z_LD_REFL = 199, Z_LD_COVER = 197, Z_LD_EDGE = 196, Z_LD_NO_ART = 195, Z_LD_DECO = 190,
    Z_LD_TITLE1 = 180, Z_LD_TITLE2 = 178, Z_LD_META1 = 176, Z_LD_META2 = 174, Z_LD_TEXT = 170, Z_LD_PILL = 160,
        Z_LD_STATUS = 158
};

static const char *const k_step[3] = { "Reading disc image", "Preparing launcher", "Starting game" };
static om_ut s_label, s_title[2], s_meta[2], s_step_name[3], s_step_active[3], s_hint, s_status, s_wordmark, s_no_art;

/* the slots in the loading range (ldtext.h): all but the wordmark, which the menu's header shows while online */
static om_ut *const k_range_texts[] = { &s_label, &s_title[0], &s_title[1], &s_meta[0], &s_meta[1], &s_step_name[0],
                                        &s_step_name[1],
                                &s_step_name[2], &s_step_active[0], &s_step_active[1], &s_step_active[2], &s_hint,
                                    &s_status, &s_no_art };

void om_loading_alloc(void (*alloc)(om_ut *t, int cap, int h))
{
    int label_h = om_uf_height(&om_face_label), hero_h = om_uf_height(&om_face_hero),
        small_h = om_uf_height(&om_face_small), i;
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

enum { PAPER_LABEL, PAPER_TITLE, PAPER_META, PAPER_STEPS, PAPER_HINT, PAPER_BRAND, PAPER_COUNT };
static uint16_t s_paper[PAPER_COUNT];                   /* the average background under each text */

void load_papers(void)
{
    static const uint8_t box[PAPER_COUNT] = { OM_B_LD_LABEL, OM_B_LD_TITLE, OM_B_LD_META1, OM_B_LD_STEPS, OM_B_LD_HINT,
                                    OM_B_LD_BRAND };
    int i;
    for (i = 0; i < PAPER_COUNT; i++) {
        const om_box *under = &om_boxes[box[i]];
        int shown[4];
        om_safe_rect(&g_om_safe, under->x0, under->y0, under->x1, under->y1, shown);   /* where the box is on screen */
        s_paper[i] = g_film.started ? film_average(shown[0], shown[1], shown[2], shown[3]) : om_c555_rgb(FILM_DARK);
    }
}
void load_texts_lost(void)
{
    int i;
    /* the range's other tenants wrote it since */
    for (i = 0; i < (int)(sizeof k_range_texts / sizeof k_range_texts[0]); i++) {
        k_range_texts[i]->key = 0;
        k_range_texts[i]->lut_ok = 0;
        k_range_texts[i]->blut_ok = 0;
    }
}

void load_texts(load_screen *scr)
{
    const om_load_game *game = scr->game;
    char line1[160], line2[160];
    int i;
    scr->dim = om_ui_mix(s_paper[PAPER_META], scr->txt, 160);             /* mockup (150,165,190) over the scrim */
    scr->faint = om_ui_mix(s_paper[PAPER_STEPS], scr->txt, 110);
    om_ut_budget_us(1 << 30);                            /* black: rasterize everything now */
    om_ut_text_tracked(&s_label, OM_FACE_LABEL, game->label ? game->label : "NOW LOADING", OM_LD_TRACK8);
    scr->title_lines = om_title_wrap(&om_face_hero, game->title, om_box_w(OM_B_LD_TITLE), line1, sizeof line1, line2,
                                     sizeof line2);
    om_ut_text(&s_title[0], OM_FACE_HERO, line1, scr->marquee ? -om_box_w(OM_B_LD_TITLE) : om_box_w(OM_B_LD_TITLE));
    om_ut_text(&s_title[1], OM_FACE_HERO, line2, scr->marquee ? -om_box_w(OM_B_LD_TITLE) : om_box_w(OM_B_LD_TITLE));
    om_ut_text(&s_meta[0], OM_FACE_SMALL, game->meta1, scr->marquee ? -om_box_w(OM_B_LD_META1)
               : om_box_w(OM_B_LD_META1));
    om_ut_text(&s_meta[1], OM_FACE_SMALL, game->meta2, scr->marquee ? -om_box_w(OM_B_LD_META2)
               : om_box_w(OM_B_LD_META2));
    om_ut_text(&s_hint, OM_FACE_SMALL, "Hold A+B+C+Start to cancel", 0);
    for (i = 0; i < 3; i++) {
        char s[40];
        strcpy(s, k_step[i]);
        om_ut_text(&s_step_name[i], OM_FACE_SMALL, s, 0);
        strcat(s, "\xE2\x80\xA6");                       /* "..." as one glyph: the step in progress */
        om_ut_text(&s_step_active[i], OM_FACE_SMALL, s, 0);
    }
}

#define REFL_ROWS_TALL 69u              /* the reflection: the cover's last 69 rows (tall 128x200; mockup 60 of 174) */
#define REFL_ROWS_SQUARE 55u              /* square 160x160 */
#define REFL_BANDS  4                /* the reflection: 4 strips of 8 rows below the cover (mockup 38 rows, 198-236) */
#define REFL_BAND_H   8
#define REFL_H      (REFL_BANDS * REFL_BAND_H)
#define REFL_TEX OM_LDT_REFL         /* its 8 bpp texture, at most 160 x 32 = 5,120 B (boot-only range, free here) */
#define REFL_CRAM   768u             /* its 3-3-2 palette: CRAM 768-1023 (the boot animation's, free here) */
#define REFL_COLOUR_BANK  0x0300u          /* color bank DC10-8 = 3 -> CRAM 768 + dot */
#define REFL_PRIORITY_REG     0x2000u
#define REFL_PRIORITY   5 /* its priority: above NBG1 (4); equal to NBG2, where sprites win (Table 11.1) */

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
                px[k] = !(colour & 0x8000u) ? 0 : index ? index : 1; /* 0 = transparent (an empty cover pixel) */
            }
            dst[(y * w + x) >> 1] = (Uint16)(px[0] << 8 | px[1]);   /* 16-bit writes */
        }
    }
    for (x = 1; x < 256; x++) {                                   /* index -> RGB555 (index 1 = also black) */
        uint32_t r = (uint32_t)(x >> 5) * 31u / 7u, g = (uint32_t)(x >> 2 & 7) * 31u / 7u,
            b = (uint32_t)(x & 3) * 31u / 3u;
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
void load_reflection(const om_load_game *game)
{
    if (game->art) {                                        /* the translucent reflection, built while black */
        uint32_t tex;
        int w, h, tall;
        if (om_art_hero(&tex, &w, &h, &tall))
            reflection_build(tall ? (int)REFL_ROWS_TALL : (int)REFL_ROWS_SQUARE, tall);
    } else
        s_refl_tex_w = 0;
    reflection_blend(1);
}

void load_reflection_off(void) { reflection_blend(0); }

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
void load_shadow(const load_screen *scr)
{   /* NBG2 first: the menu's panels go at once, not 8 cells a frame (om_v2_rects_end's budget would take ~50 frames) */
    int16_t q[8];
    cover_quad(scr, q);
    om_v2_set_safe(&g_om_safe);                      /* the shadow follows the mapped cover */
    om_v2_rects_begin();
    om_v2_rect(1, 1, 0, 0, 0, 0);
    om_v2_rect(1, 1, 0, 0, 0, 0);
    if (scr->tool && !scr->game->art)
        om_v2_rect(1, 1, 0, 0, 0, 0);                /* no cover: no shadow */
    else
        om_v2_rect(q[0] + 4, q[3] + 8, q[2] + 4 > 302 ? 302 : q[2] + 4, q[5] + 6 > 206 ? 206 : q[5] + 6,
                   OM_V2_COL_SHADOW, 1);
    om_v2_rect(1, 1, 0, 0, 0, 0);
    om_v2_rects_end();
    om_v2_rects_flush();
    om_v2_set_safe(NULL);
}

void load_draw_cover(load_screen *scr)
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
                                     (uint16_t)(REFL_PRIORITY_REG | ((uint32_t)band << 11) | REFL_COLOUR_BANK),
                                         OM_V1_CLIP, Z_LD_REFL);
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

static int baseline_at(int mid, const om_face *f) { return mid + f->mid; }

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

void load_draw_text(load_screen *scr)
{
    const om_box *title = OM_BX(LD_TITLE), *m1 = OM_BX(LD_META1), *m2 = OM_BX(LD_META2);
    uint16_t fade = (uint16_t)om_tween_value(&scr->text_in), paper_label = s_paper[PAPER_LABEL],
        paper_title = s_paper[PAPER_TITLE], paper_meta = s_paper[PAPER_META],
             paper_steps = s_paper[PAPER_STEPS], paper_hint = s_paper[PAPER_HINT], paper_brand = s_paper[PAPER_BRAND];
    int i, base;
    /* NOW LOADING + the accent underline */
    om_ut_colors(&s_label, scr->acc2, paper_label, 256);
    om_ut_draw_base(&s_label, OM_BX(LD_LABEL)->x0, OM_LD_LABEL_BASE, 0, Z_LD_TEXT);
    om_v1_quad(OM_BX(LD_ULINE)->x0, OM_BX(LD_ULINE)->y0, OM_BX(LD_ULINE)->x1, OM_BX(LD_ULINE)->y1, scr->acc, 0, 0,
               Z_LD_DECO);
    /* the title (fades in, 200 ms), at most two lines; a line wider than the box marquees */
    for (i = 0; i < scr->title_lines; i++) {
        om_ut *slot = &s_title[i];
        int32_t period = om_marquee_period(slot->full_w, om_box_w(OM_B_LD_TITLE));
        int32_t offset = scr->marquee && period && slot->w == slot->full_w ? om_marquee_off(scr->marquee_frames,
                                                                      slot->full_w, om_box_w(OM_B_LD_TITLE),
                                                                               scr->env->fps) : 0;
        om_ut_colors(slot, scr->txt, paper_title, fade);
        om_ut_draw_box(slot, title->x0, title->x1, OM_LD_TITLE_BASE + i * OM_LD_TITLE_LH, 0, offset, scr->marquee
                       ? period : 0, 0,
                       i ? Z_LD_TITLE2 + 1 : Z_LD_TITLE1 + 1, i ? Z_LD_TITLE2 : Z_LD_TITLE1);
    }
    for (i = 0; i < 2; i++) {
        om_ut *slot = &s_meta[i];
        const om_box *b = i ? m2 : m1;
        int32_t period = om_marquee_period(slot->full_w, om_box_w(OM_B_LD_META1));
        int32_t offset = scr->marquee && period && slot->w == slot->full_w ? om_marquee_off(scr->marquee_frames,
                                                                      slot->full_w, om_box_w(OM_B_LD_META1),
                                                                               scr->env->fps) : 0;
        om_ut_colors(slot, scr->dim, paper_meta, fade);
        om_ut_draw_box(slot, b->x0, b->x1, baseline_at(OM_LD_META_MID + i * OM_LD_META_LH, &om_face_small), 0, offset,
                       scr->marquee ? period : 0, 0, i ? Z_LD_META2 + 1 : Z_LD_META1 + 1, i ? Z_LD_META2 : Z_LD_META1);
    }
    /* the checklist: a dot fills when its step has really completed (a tool's hand-off has none) */
    for (i = 0; i < (scr->tool ? 0 : 3); i++) {
        int mid = OM_LD_STEP_MID + i * OM_LD_STEP_H, active = !scr->done[i] && (i == 0 || scr->done[i - 1]);
        /* in progress: with U+2026 */
        om_ut *name = active && scr->state != LOAD_STOPPED ? &s_step_active[i] : &s_step_name[i];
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
        else if (scr->film_notice > 1u && g_film.rc) { /* non-fatal: the screen runs on without it */
            om_msg_rc(film_msg, sizeof film_msg, "BACKGROUND: LOADBG.BIN ", om_strerror(g_film.rc), g_film.rc);
            msg = film_msg;
        }
        if (msg && msg[0]) {
            uint16_t pill = scr->state == LOAD_STOPPED ? om_c555_rgb(0x5A1E1E) : om_ui_mix(paper_hint, scr->txt, 30);
            int32_t period, offset;
            om_ut_text(&s_status, OM_FACE_SMALL, msg, -(om_box_w(OM_B_LD_STATUS) - 12));
            period = om_marquee_period(s_status.full_w, om_box_w(OM_B_LD_STATUS) - 12);
            offset = period && s_status.w == s_status.full_w ? om_marquee_off(scr->marquee_frames, s_status.full_w,
                                                                       om_box_w(OM_B_LD_STATUS) - 12, scr->env->fps)
                                                                      : 0;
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
