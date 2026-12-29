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

/* --- the texts' slots --- */
#define STEPS 3
static const char *const k_step[STEPS] = { "Reading disc image", "Preparing launcher", "Starting game" };
static om_ut s_label, s_title[2], s_meta[2], s_hint, s_status, s_no_art, s_wordmark;
static om_ut s_step_name[STEPS], s_step_active[STEPS];  /* active: with "..." */

void om_loading_alloc(void (*alloc)(om_ut *t, int cap, int h))
{   /* in the loading range (ldtext.h), all but the wordmark, which the menu's header shows while online */
    int label_h = om_uf_height(&om_face_label), hero_h = om_uf_height(&om_face_hero);
    int small_h = om_uf_height(&om_face_small), i;
    uint32_t pool = OM_LDT_BASE, end = OM_LDT_END;
    om_ut_pool_swap(&pool, &end);
    alloc(&s_label, 128, label_h);
    for (i = 0; i < 2; i++) {
        alloc(&s_title[i], 504, hero_h);
        alloc(&s_meta[i], 504, small_h);
    }
    for (i = 0; i < STEPS; i++) {
        alloc(&s_step_name[i], 176, small_h);
        alloc(&s_step_active[i], 176, small_h);
    }
    alloc(&s_hint, 168, small_h);
    alloc(&s_status, 504, small_h);
    alloc(&s_no_art, 40, small_h);
    om_ut_pool_swap(&pool, &end);
    alloc(&s_wordmark, om_icon_wordmark_s.w, om_icon_wordmark_s.h);
    om_ut_icon(&s_wordmark, &om_icon_wordmark_s);
}

om_ut *om_loading_wordmark(void) { return &s_wordmark; }

void load_texts_lost(void)
{
    static om_ut *const k_slot[] = { &s_label, &s_title[0], &s_title[1], &s_meta[0], &s_meta[1], &s_step_name[0],
                                     &s_step_name[1], &s_step_name[2], &s_step_active[0], &s_step_active[1],
                                     &s_step_active[2], &s_hint, &s_status, &s_no_art };
    uint32_t i;
    for (i = 0; i < sizeof k_slot / sizeof k_slot[0]; i++) {
        k_slot[i]->key = 0;
        k_slot[i]->lut_ok = 0;
        k_slot[i]->blut_ok = 0;
    }
}

/* the background's average colour under each text: what its colour table ramps from */
enum { PAPER_LABEL, PAPER_TITLE, PAPER_META, PAPER_STEPS, PAPER_HINT, PAPER_BRAND, PAPER_COUNT };
static uint16_t s_paper[PAPER_COUNT];

void load_papers(void)
{
    static const uint8_t k_box[PAPER_COUNT] = { OM_B_LD_LABEL, OM_B_LD_TITLE, OM_B_LD_META1, OM_B_LD_STEPS,
                                                OM_B_LD_HINT, OM_B_LD_BRAND };
    int i;
    for (i = 0; i < PAPER_COUNT; i++) {
        const om_box *b = &om_boxes[k_box[i]];
        int shown[4];
        om_safe_rect(&g_om_safe, b->x0, b->y0, b->x1, b->y1, shown);   /* where the box is on screen */
        s_paper[i] = g_film.started ? film_average(shown[0], shown[1], shown[2], shown[3]) : om_c555_rgb(FILM_DARK);
    }
}

static void line_text(const load_screen *scr, om_ut *slot, int face, const char *s, int box)
{   /* whole, for its marquee, or cut to its box */
    om_ut_text(slot, face, s, scr->marquee ? -om_box_w(box) : om_box_w(box));
}

void load_texts(load_screen *scr)
{
    const om_load_game *game = scr->game;
    char line1[160], line2[160];
    int i;
    scr->dim = om_ui_mix(s_paper[PAPER_META], scr->txt, 160);
    scr->faint = om_ui_mix(s_paper[PAPER_STEPS], scr->txt, 110);
    om_ut_budget_us(1 << 30);
    om_ut_text_tracked(&s_label, OM_FACE_LABEL, game->label ? game->label : "NOW LOADING", OM_LD_TRACK8);
    scr->title_lines = om_title_wrap(&om_face_hero, game->title, om_box_w(OM_B_LD_TITLE), line1, sizeof line1,
                                     line2, sizeof line2);
    line_text(scr, &s_title[0], OM_FACE_HERO, line1, OM_B_LD_TITLE);
    line_text(scr, &s_title[1], OM_FACE_HERO, line2, OM_B_LD_TITLE);
    line_text(scr, &s_meta[0], OM_FACE_SMALL, game->meta1, OM_B_LD_META1);
    line_text(scr, &s_meta[1], OM_FACE_SMALL, game->meta2, OM_B_LD_META2);
    om_ut_text(&s_hint, OM_FACE_SMALL, "Hold A+B+C+Start to cancel", 0);
    for (i = 0; i < STEPS; i++) {
        char active[40];
        strcat(strcpy(active, k_step[i]), "\xE2\x80\xA6");
        om_ut_text(&s_step_name[i], OM_FACE_SMALL, k_step[i], 0);
        om_ut_text(&s_step_active[i], OM_FACE_SMALL, active, 0);
    }
}

/* --- the cover's reflection: its last rows upside down in strips of falling strength, blended by VDP2 --- */
#define REFL_ROWS_TALL    69                            /* how many rows, of 200, */
#define REFL_ROWS_SQUARE  55                            /* and of 160 */
#define REFL_BANDS        4
#define REFL_BAND_H       8
#define REFL_H            (REFL_BANDS * REFL_BAND_H)
#define REFL_TEX          OM_LDT_REFL                   /* 8 bpp, at most 160 x 32 (boot-only range, free here) */
#define REFL_CRAM         768u                          /* its 3-3-2 palette (the boot animation's, free here) */
#define REFL_COLOUR_BANK  0x0300u                       /* DC10-8 = 3: CRAM 768 + dot */
#define REFL_PRIORITY_REG 0x2000u
#define REFL_PRIORITY     5                             /* above NBG1; equal to NBG2, where sprites win (Table 11.1) */
static int s_refl_w;                                    /* the width its texture was built for (0: none) */

static uint8_t refl_dot(uint16_t colour, uint32_t keep)
{   /* the 3-3-2 index of a colour at keep/256; 0 is transparent (an empty cover pixel), so black is 1 */
    uint32_t r = (colour & 31u) * keep >> 8, g = (colour >> 5 & 31u) * keep >> 8, b = (colour >> 10 & 31u) * keep >> 8;
    uint8_t index = (uint8_t)((r >> 2) << 5 | (g >> 2) << 2 | (b >> 3));
    return !(colour & 0x8000u) ? 0 : index ? index : 1;
}

static void refl_build(uint32_t tex, int w, int h, int rows)
{
    volatile Uint16 *vram = (volatile Uint16 *)OM_CT(OM_VDP1_VRAM), *src = vram + tex / 2u, *dst = vram + REFL_TEX / 2u;
    int x, y;
    uint32_t i;
    for (y = 0; y < REFL_H; y++) {
        volatile Uint16 *from = src + (h - 1 - y * rows / REFL_H) * w;
        uint32_t keep = 256u - (uint32_t)y * 128u / REFL_H;
        for (x = 0; x < w; x += 2)                      /* 16-bit writes */
            *dst++ = (Uint16)(refl_dot(from[x], keep) << 8 | refl_dot(from[x + 1], keep));
    }
    *cram_word(REFL_CRAM + 1u) = 0;
    for (i = 2; i < 256u; i++) {
        uint32_t r = (i >> 5) * 31u / 7u, g = (i >> 2 & 7u) * 31u / 7u, b = (i & 3u) * 31u / 3u;
        *cram_word(REFL_CRAM + i) = (Uint16)(b << 10 | g << 5 | r);
    }
}

static uint16_t panels_blended(void) { return om_v2_theme()->panel_alpha >= 100 ? 0 : NBG2ON; }

void load_reflection(const om_load_game *game)
{
    uint32_t tex;
    int w, h, tall;
    s_refl_w = 0;
    if (game->art && om_art_hero(&tex, &w, &h, &tall) && w <= 160) {
        refl_build(tex, w, h, tall ? REFL_ROWS_TALL : REFL_ROWS_SQUARE);
        s_refl_w = w;
    }
    slPrioritySpr1(REFL_PRIORITY);
    slSpriteCCalcCond(CC_PR_CN);
    slSpriteCCalcNum(REFL_PRIORITY);
    slColRateSpr0(18);                                  /* 40, 28, 16 and 6 % of the reflection, top to bottom */
    slColRateSpr1(22);
    slColRateSpr2(26);
    slColRateSpr3(29);
    slColorCalcOn((Uint16)(panels_blended() | SPRON));
}

void load_reflection_off(void) { slColorCalcOn(panels_blended()); }

static void draw_reflection(const int16_t cover[8], int w)
{
    int band;
    for (band = 0; band < REFL_BANDS; band++) {
        int y0 = band * REFL_BAND_H, y1 = y0 + REFL_BAND_H;
        uint16_t bank = (uint16_t)(REFL_PRIORITY_REG | ((uint32_t)band << 11) | REFL_COLOUR_BANK);
        const int16_t q[8] = { cover[6], (int16_t)(cover[7] + 1 + y0), cover[4], (int16_t)(cover[5] + 1 + y0),
                               cover[4], (int16_t)(cover[5] + y1), cover[6], (int16_t)(cover[7] + y1) };
        om_v1_distorted_bank(q, REFL_TEX + (uint32_t)(y0 * w), w, REFL_BAND_H, bank, OM_V1_CLIP, Z_LD_REFL);
    }
}

/* --- the cover, tilted --- */
static int no_cover(const load_screen *scr) { return scr->tool && !scr->game->art; }   /* Settings: not even a card */

static void cover_quad(const load_screen *scr, int16_t q[8])
{   /* A, B, C, D as x, y: sliding in from the right, the tilt still settling */
    static const int16_t k_tall[8] = { 190, 26, 298, 22, 298, 200, 190, 196 };
    static const int16_t k_square[8] = { 190, 59, 298, 55, 298, 165, 190, 161 };
    static const int8_t k_tilt[8] = { 0, 3, 0, -6, 0, 6, 0, -3 };
    const int16_t *corner = scr->game->square ? k_square : k_tall;
    int32_t rest = OM_Q - om_tween_value(&scr->cover_in);
    int32_t slide = (om_anim_dist(OM_LD_SLIDE, scr->env->anim) * rest) >> 12;
    int i;
    for (i = 0; i < 8; i++) q[i] = (int16_t)(corner[i] + ((i & 1) ? (k_tilt[i] * rest) >> 12 : slide));
}

void load_shadow(const load_screen *scr)
{   /* all at once: om_v2_rects_end's budget would take ~50 frames to clear the menu's panels */
    int16_t q[8];
    int x1, y1;
    cover_quad(scr, q);
    x1 = q[2] + 4 > 302 ? 302 : q[2] + 4;
    y1 = q[5] + 6 > 206 ? 206 : q[5] + 6;
    om_v2_set_safe(&g_om_safe);
    om_v2_rects_begin();
    om_v2_rect(1, 1, 0, 0, 0, 0);
    om_v2_rect(1, 1, 0, 0, 0, 0);
    if (no_cover(scr)) om_v2_rect(1, 1, 0, 0, 0, 0);
    else om_v2_rect(q[0] + 4, q[3] + 8, x1, y1, OM_V2_COL_SHADOW, 1);
    om_v2_rect(1, 1, 0, 0, 0, 0);
    om_v2_rects_end();
    om_v2_rects_flush();
    om_v2_set_safe(NULL);
}

static void draw_no_art(const int16_t q[8])
{   /* the menu's placeholder card */
    static const int8_t k_inset[8] = { 3, 3, -3, 3, -3, -3, 3, -3 };
    uint16_t fill = om_c555_rgb(0x282830), edge = om_c555_rgb(0x78788C);
    int16_t outer[8], inner[8];
    int i;
    for (i = 0; i < 8; i++) {
        outer[i] = (int16_t)(q[i] + k_inset[i]);
        inner[i] = (int16_t)(q[i] + k_inset[i] * 5 / 3);
    }
    om_v1_poly4(q, fill, 0, 0, Z_LD_COVER);
    om_v1_poly4(outer, edge, 0, 0, Z_LD_COVER);
    om_v1_poly4(inner, fill, 0, 0, Z_LD_COVER);
    om_ut_text(&s_no_art, OM_FACE_SMALL, "NO ART", 0);
    om_ut_colors(&s_no_art, om_c555_rgb(0xC8C8D2), fill, 256);
    om_ut_draw_base(&s_no_art, (q[0] + q[2] + 1 - s_no_art.w) / 2, (q[1] + q[7]) / 2 + 4, 0, Z_LD_NO_ART);
}

void load_draw_cover(load_screen *scr)
{
    uint32_t tex;
    int w, h, tall;
    int16_t q[8];
    if (no_cover(scr)) return;
    cover_quad(scr, q);
    om_v1_clip(0, 0, 319, OM_BX(LD_REFL)->y1, Z_LD_REFLCLIP);
    if (scr->game->art && om_art_hero(&tex, &w, &h, &tall)) {
        if (s_refl_w == w) draw_reflection(q, w);
        om_v1_distorted(q, tex, w, h, 0, 0, 0, Z_LD_COVER);
    } else
        draw_no_art(q);
    om_v1_line(q[0], q[1], q[2], q[3], om_c555_rgb(0x9AA6B8), 0, Z_LD_EDGE);   /* the top edge's highlight */
}

/* --- the texts, the checklist, the bar --- */
static int small_base(int mid) { return mid + om_face_small.mid; }

static void draw_line(const load_screen *scr, const om_ut *slot, int box, int base, int z)
{   /* a line wider than its box scrolls */
    int width = om_box_w(box);
    int32_t period = om_marquee_period(slot->full_w, width), offset = 0;
    if (scr->marquee && period && slot->w == slot->full_w)
        offset = om_marquee_off(scr->marquee_frames, slot->full_w, width, scr->env->fps);
    om_ut_draw_box(slot, om_boxes[box].x0, om_boxes[box].x1, base, 0, offset, scr->marquee ? period : 0, 0, z + 1, z);
}

static void draw_checklist(const load_screen *scr)
{   /* a dot fills when its step has really completed */
    uint16_t paper = s_paper[PAPER_STEPS];
    int i;
    for (i = 0; i < STEPS; i++) {
        int mid = OM_LD_STEP_MID + i * OM_LD_STEP_H, x = OM_BX(LD_DOTS)->x0, y = mid - 3;
        int done = scr->done[i], active = !done && (i == 0 || scr->done[i - 1]), stopped = scr->state == LOAD_STOPPED;
        om_ut *name = active && !stopped ? &s_step_active[i] : &s_step_name[i];
        uint16_t dot = om_ui_mix(paper, scr->acc2, active ? 120 : 60);
        if (done) dot = scr->acc;
        else if (stopped && scr->failed_step == i) dot = scr->err;
        om_v1_quad(x + 1, y, x + 4, y + 5, dot, 0, 0, Z_LD_DECO);
        om_v1_quad(x, y + 1, x + 5, y + 4, dot, 0, 0, Z_LD_DECO);
        om_ut_colors(name, done ? scr->dim : active ? scr->txt : scr->faint, paper, 256);
        om_ut_draw_base(name, OM_BX(LD_STEPS)->x0, small_base(mid), 0, Z_LD_TEXT);
    }
}

static void draw_bar(const load_screen *scr)
{   /* the track, the fill and its knob */
    const om_box *b = OM_BX(LD_BAR);
    int x1 = b->x0 + (int)om_tween_value(&scr->bar);
    om_v1_quad(b->x0, b->y0 + 1, b->x1, b->y1 - 1, om_ui_mix(s_paper[PAPER_STEPS], 0xFFFF, 40), 0, 0, Z_LD_DECO + 1);
    if (x1 > b->x0) om_v1_quad(b->x0, b->y0 + 1, x1, b->y1 - 1, scr->acc, 0, 0, Z_LD_DECO);
    om_v1_quad(x1 - 5, b->y0 + 1, x1, b->y1 - 1, scr->acc2, 0, 0, Z_LD_DECO - 1);
    om_v1_quad(x1 - 4, b->y0, x1 - 1, b->y1, scr->acc2, 0, 0, Z_LD_DECO - 1);
}

static void draw_message(const load_screen *scr, const char *msg, uint16_t fill)
{   /* on a rounded bar, scrolling when it is wider */
    const om_box *b = OM_BX(LD_STATUS);
    int w = om_box_w(OM_B_LD_STATUS) - 12;
    int32_t period, offset = 0;
    om_ut_text(&s_status, OM_FACE_SMALL, msg, -w);
    period = om_marquee_period(s_status.full_w, w);
    if (period && s_status.w == s_status.full_w)
        offset = om_marquee_off(scr->marquee_frames, s_status.full_w, w, scr->env->fps);
    om_v1_quad(b->x0 + 2, b->y0 + 1, b->x1 - 2, b->y1 - 1, fill, 0, 0, Z_LD_PILL);
    om_v1_quad(b->x0 + 1, b->y0 + 2, b->x1 - 1, b->y1 - 2, fill, 0, 0, Z_LD_PILL);
    om_v1_quad(b->x0, b->y0 + 3, b->x1, b->y1 - 3, fill, 0, 0, Z_LD_PILL);
    om_ut_colors(&s_status, scr->txt, fill, 256);
    om_ut_draw_box(&s_status, b->x0 + 6, b->x1 - 6, small_base(OM_LD_HINT_MID), 0, offset, period, 0,
                   Z_LD_STATUS + 1, Z_LD_STATUS);
}

static void draw_bottom_line(const load_screen *scr)
{   /* a failure in red, a notice, or how to cancel */
    uint16_t paper = s_paper[PAPER_HINT], notice = om_ui_mix(paper, scr->txt, 30);
    char film_msg[64];
    if (scr->state == LOAD_STOPPED && scr->out->msg[0])
        draw_message(scr, scr->out->msg, om_c555_rgb(0x5A1E1E));
    else if (scr->state != LOAD_STOPPED && scr->notice[0])
        draw_message(scr, scr->notice, notice);
    else if (scr->state != LOAD_STOPPED && scr->film_notice > 1u && g_film.rc) {   /* the screen runs on without it */
        om_msg_rc(film_msg, sizeof film_msg, "BACKGROUND: LOADBG.BIN ", om_strerror(g_film.rc), g_film.rc);
        draw_message(scr, film_msg, notice);
    } else {
        om_ut_colors(&s_hint, om_ui_mix(paper, scr->txt, 110), paper, 256);
        om_ut_draw_base(&s_hint, OM_BX(LD_HINT)->x0, small_base(OM_LD_HINT_MID), 0, Z_LD_TEXT);
    }
}

void load_draw_text(load_screen *scr)
{
    const om_box *line = OM_BX(LD_ULINE);
    uint16_t fade = (uint16_t)om_tween_value(&scr->text_in);
    int i;
    om_ut_colors(&s_label, scr->acc2, s_paper[PAPER_LABEL], 256);
    om_ut_draw_base(&s_label, OM_BX(LD_LABEL)->x0, OM_LD_LABEL_BASE, 0, Z_LD_TEXT);
    om_v1_quad(line->x0, line->y0, line->x1, line->y1, scr->acc, 0, 0, Z_LD_DECO);
    for (i = 0; i < scr->title_lines; i++) {
        om_ut_colors(&s_title[i], scr->txt, s_paper[PAPER_TITLE], fade);
        draw_line(scr, &s_title[i], OM_B_LD_TITLE, OM_LD_TITLE_BASE + i * OM_LD_TITLE_LH,
                  i ? Z_LD_TITLE2 : Z_LD_TITLE1);
    }
    for (i = 0; i < 2; i++) {
        om_ut_colors(&s_meta[i], scr->dim, s_paper[PAPER_META], fade);
        draw_line(scr, &s_meta[i], i ? OM_B_LD_META2 : OM_B_LD_META1, small_base(OM_LD_META_MID + i * OM_LD_META_LH),
                  i ? Z_LD_META2 : Z_LD_META1);
    }
    if (!scr->tool) draw_checklist(scr);
    draw_bar(scr);
    draw_bottom_line(scr);
    om_logo_draw_footer(OM_BX(LD_LOGO)->x0, OM_BX(LD_LOGO)->y0, Z_LD_TEXT);
    om_ut_colors(&s_wordmark, scr->txt, s_paper[PAPER_BRAND], 256);
    om_ut_draw(&s_wordmark, OM_BX(LD_BRAND)->x0, OM_LD_BRAND_MID - 4, 0, Z_LD_TEXT);
}
