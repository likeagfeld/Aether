/* menu/pop/pdraw.c -- see pdraw.h. Drawn every frame the popup is open, in front of the menu (Z below the menu's
 * frontmost band, Z_RC); a text slot re-rasterises only when its string changes (uitext.h). BSD-3-Clause. */
#include <string.h>
#include "anim.h"
#include "art.h"
#include "chkai.h"
#include "marquee.h"
#include "omlayout.h"
#include "pdraw.h"
#include "remap.h"
#include "uifont.h"
#include "uiline.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"
#include "version.h"
#include "chedit.h"

#define BOX(i) (&om_pd_box[i])

/* Z: in front of every band the menu uses (uiview.h: Z_RC 143 is its frontmost) */
enum { Z_POP_CLIP = 141, Z_POP_BODY = 140, Z_POP_HEADER = 139, Z_POP_ORBIT = 138, Z_POP_BAR = 137, Z_POP_ICON = 136,
       Z_POP_TEXT = 135,
       Z_POP_MARQUEE = 128 };

#define N_ROWS   OM_PD_NROW
#define N_SIDE  OM_PD_NSIDE
#define N_FOOT  OM_PD_NFOOT
/* text slots (pgeom.c om_pd_slots: their widths and order) */
static om_ut s_label, s_title, s_meter, s_tab[3], s_row[N_ROWS], s_row_value[N_ROWS], s_side[N_SIDE],
    s_side_wide[OM_PD_NSMQ],
    s_foot[N_FOOT], s_badge[N_FOOT], s_message, s_star, s_up, s_down, s_typed;
/* g_pop_fps: the request's (x100); 0 = Animations Off, no marquee */
static uint32_t s_pool, s_message_key, s_message_clock, g_pop_fps;
static uint32_t s_row_clock; /* the selected row's marquee clock (s_message_clock is the footer message's) */
/* a printed line's marquee: its texture's key and its clock (pop_scroll_text): the header title,
    row 0's note and the import's
 * progress lines (rows 0-2), the side panel's wide lines */
static uint32_t s_scroll[2 + N_ROWS + OM_PD_NSMQ][2];
enum { SCROLL_TITLE, SCROLL_ROW, SCROLL_SIDE = SCROLL_ROW + N_ROWS };
static int16_t s_scrolling_row;                    /* .bss (om_pd_open sets it): the image's .data never changes */
static om_style g_style;
#define N_ABOUT_ROWS  OM_PA_ROWS /* About: a list line's slot is its index mod N_ABOUT_ROWS (one raster a step) */
static om_ut s_by, s_link, s_heading, s_about_row[N_ABOUT_ROWS];
static uint32_t s_logo;                     /* About: the logo's LUT, its texture 32 B on */
#define LOGO_BYTES (OM_PA_LOGO_W * OM_PA_LOGO_H / 2u)
static int about_open(om_pop_state *g);

#define POOL_START OM_VRAM_SAVER
#define POOL_END OM_VRAM_VERTAG_L              /* the saver / boot range ends where the version tag's LUT starts */

static uint32_t s_pool_end;
static void pool_swap(void) { om_ut_pool_swap(&s_pool, &s_pool_end); }

static int slot_make(void *ctx, int which, int i, int cap, int h)
{   /* om_pd_slots' slot -> ours */
    static om_ut *const single[PS_N] = { [PS_LABEL] = &s_label, [PS_TITLE] = &s_title, [PS_METER] = &s_meter,
                                      [PS_MSG] = &s_message, [PS_STAR] = &s_star, [PS_UP] = &s_up, [PS_DN] = &s_down,
                                      [PS_BIG] = &s_typed, [PS_ABY] = &s_by, [PS_ALINK] = &s_link,
                                          [PS_AHEAD] = &s_heading };
    om_ut *made = which == PS_TAB ? &s_tab[i] : which == PS_ROW ? &s_row[i] : which == PS_RVAL ? &s_row_value[i]
        : which == PS_SIDE ? &s_side[i]
             : which == PS_SMQ ? &s_side_wide[i] : which == PS_FOOT ? &s_foot[i] : which == PS_BADGE ? &s_badge[i]
             : which == PS_AROW ? &s_about_row[i] : single[which];
    (void)ctx;
    return om_ut_alloc(made, cap, h);
}

int om_pd_open(om_pop_state *g)
{
    g_style = *g->req.sty;
    s_pool = POOL_START;
    s_scrolling_row = -1;
    g_pop_fps = g->req.fps;
    if (g->kind == OM_POP_ABOUT) return about_open(g);
    s_pool_end = POOL_END;
    pool_swap();
    if (om_pd_slots(0, slot_make, 0)) return pool_swap(), OM_E_FULL;
    pool_swap();
    om_ut_icon(&s_star, &om_icon_star);
    return 0;
}

/* --- small helpers --------------------------------------------------------------------------------------------- */
static uint16_t pop_mix(uint16_t a, uint16_t b, uint32_t t) { return om_ui_mix(a, b, t); }
static uint16_t pop_header_bg(void) { return pop_mix(g_style.ov_eff, g_style.acc, 70); }
static uint16_t pop_bar_bg(void) { return pop_mix(g_style.ov_eff, g_style.acc, 120); }
#define GREEN ((uint16_t)(0x8000u | (6u << 10) | (24u << 5) | 9u))   /* RGB555 (72, 196, 80) */

static void pop_quad(int x0, int y0, int x1, int y1, uint16_t c, int z) { om_v1_quad(x0, y0, x1, y1, c | 0x8000u, 0, 0,
                                                                      z); }

/* rasterise (clipw > 0: cut with a fade at clipw px) and draw with the baseline at base; right: x is the right edge */
static void pop_text(om_ut *slot, int face, const char *s, int clipw, uint16_t fg, uint16_t bg, uint16_t vis, int x,
                 int base, int right)
{
    om_ut_text(slot, face, s, clipw);
    om_ut_colors(slot, fg, bg, vis);
    om_ut_draw_base(slot, right ? x + 1 - slot->w : x, base, 0, Z_POP_TEXT);
}
static void pop_spaced_text(om_ut *slot, const char *s, uint16_t fg, uint16_t bg, uint16_t vis, int x, int base)
{
    om_ut_text_tracked(slot, OM_FACE_SMALL, s, OM_PD_TRACK8);
    om_ut_colors(slot, fg, bg, vis);
    om_ut_draw_base(slot, x, base, 0, Z_POP_TEXT);
}
static int pop_base(int y) { return y + 1 + om_face_small.asc; }   /* a small-face line whose box starts at y */

/* a printed line (not a list row) in slot t, x..x1 with the baseline at base: whole, and a marquee when wider (k: its
 * texture's key and its clock; z its own); with Animations Off, or wider than the slot, cut with a fade at x1 */
static void pop_scroll_text(om_ut *slot, uint32_t scroll[2], int face, const char *s, int x, int x1, int base,
                            uint16_t fg, uint16_t bg,
                    uint16_t vis, int z)
{
    int box_w = x1 - x + 1;
    om_ut_text(slot, face, s, g_pop_fps ? -box_w : box_w);
    om_ut_colors(slot, fg, bg, vis);
    if (slot->w > box_w) {
        if (scroll[0] != slot->key) { scroll[0] = slot->key; scroll[1] = 0; }
        om_ut_marquee(slot, x, x, x1, base - slot->asc, base - slot->asc + slot->h - 1, base,
                      om_marquee_off(scroll[1]++, slot->full_w, box_w, g_pop_fps), om_marquee_period(slot->full_w,
                                                                      box_w), z);
    } else
        om_ut_draw_base(slot, x, base, 0, Z_POP_TEXT);
}


/* --- frame, header, footer ------------------------------------------------------------------------------------- */
static void header_orbit(uint32_t frame, int title_end)
{   /* the Aether orbit, faint and tilted -17 degrees, its comet once round every 4 s; clipped to the header below
     * the meter row and right of the title (clip_x0), so it never crosses text */
    static const int16_t k_cosine[24] = { 1024, 989, 887, 724, 512, 265, 0, -265, -512, -724, -887, -989,
                                     -1024, -989, -887, -724, -512, -265, 0, 265, 512, 724, 887, 989 };
    const om_pbox *band = BOX(PB_HDR);
    int cx = band->x1 - 70, cy = band->y0 + 27, rx = 88, ry = 16, i, px = 0, py = 0;
    uint16_t line_colour = pop_mix(pop_header_bg(), g_style.acc2, 70);
    om_v1_clip(title_end, BOX(PB_METER_T)->y1 + 2, band->x1, band->y1 - 1, Z_POP_CLIP);
    for (i = 0; i <= 24; i++) {
        int k = i % 24, cosine = k_cosine[k], sine = k_cosine[(k + 18) % 24];      /* sin = cos(t - 90) */
        int ex = rx * cosine / 1024, ey = ry * sine / 1024;
        int x = cx + (ex * 979 - ey * (-300)) / 1024, y = cy + (ex * (-300) + ey * 979) / 1024;   /* rotate */
        if (i) om_v1_line(px, py, x, y, line_colour | 0x8000u, OM_V1_CLIP, Z_POP_ORBIT);
        px = x; py = y;
    }
    (void)frame;
    if (g_pop_fps) { /* from the V-blank count, a tenth of a table step each: smooth, and never slowed by held frames */
        uint32_t along = om_v2_vblanks() % 240u, j;
        for (j = 0; j < 3; j++) {
            /* sin = cos(t - 90) */
            uint32_t point = (along / 10u + 24u - j) % 24u, tenths = along % 10u, sin_point = (point + 18u) % 24u;
            int cosine = k_cosine[point] + (k_cosine[(point + 1u) % 24u] - k_cosine[point]) * (int)tenths / 10;
            int sine = k_cosine[sin_point] + (k_cosine[(sin_point + 1u) % 24u] - k_cosine[sin_point]) * (int)tenths / 10;
            int ex = rx * cosine / 1024, ey = ry * sine / 1024;
            int x = cx + (ex * 979 + ey * 300) / 1024, y = cy + (ey * 979 - ex * 300) / 1024;
            uint16_t dot = pop_mix(pop_header_bg(), g_style.txt, j == 0 ? 255u : j == 1 ? 140u : 70u);
            om_v1_quad(x - (j == 0), y - (j == 0), x, y, dot | 0x8000u, 0, OM_V1_CLIP, Z_POP_ORBIT - 1);
        }
    }
}

static void pop_panel_to(int hdr_y1)
{   /* the frame, the body, the header band down to hdr_y1 with its accent line, the footer's rule */
    const om_pbox *panel = BOX(PB_PANEL), *full = BOX(PB_HDR);
    om_pbox band = { full->x0, full->y0, full->x1, (int16_t)hdr_y1 };
    const om_pbox *header = &band;
    uint16_t edge = pop_mix(g_style.ov_eff, g_style.txt, 70);
    pop_quad(panel->x0 + 1, panel->y0 + 1, panel->x1 - 1, panel->y1 - 1, g_style.ov_eff, Z_POP_BODY);
    pop_quad(panel->x0, panel->y0, panel->x1, panel->y0, edge, Z_POP_BODY);
    pop_quad(panel->x0, panel->y1, panel->x1, panel->y1, edge, Z_POP_BODY);
    pop_quad(panel->x0, panel->y0, panel->x0, panel->y1, edge, Z_POP_BODY);
    pop_quad(panel->x1, panel->y0, panel->x1, panel->y1, edge, Z_POP_BODY);
    pop_quad(header->x0, header->y0, header->x1, header->y1, pop_header_bg(), Z_POP_HEADER);
    pop_quad(header->x0, header->y1 + 1, header->x1, header->y1 + 1, pop_mix(g_style.ov_eff, g_style.acc2, 90),
             Z_POP_HEADER);
    pop_quad(BOX(PB_FOOT)->x0, BOX(PB_FOOT)->y0 - 1, BOX(PB_FOOT)->x1, BOX(PB_FOOT)->y0 - 1,
             pop_mix(g_style.ov_eff, g_style.txt, 40), Z_POP_HEADER);
}
static void pop_panel(void) { pop_panel_to(BOX(PB_HDR)->y1); }

static void pop_header(const om_pop_state *g, const char *label, const char *title, const char *meter, uint32_t used,
                   uint32_t total, uint16_t bar_colour, uint16_t vis, uint32_t frame)
{
    const om_pbox *cover = BOX(PB_COVER), *label_box = BOX(PB_LABEL), *title_box = BOX(PB_TITLE),
        *meter_box = BOX(PB_METER_T), *bar_box = BOX(PB_METER_B);
    uint16_t bg = pop_header_bg();
    uint32_t tex;
    int w, h, tall, lx;
    if (g->kind != OM_POP_SAVES_ALL && !om_art_loading() && om_art_hero(&tex, &w, &h, &tall))
        om_v1_scaled(cover->x0, tall ? cover->y0 : cover->y0 + 4, tall ? cover->x0 + 20 : cover->x1, tall ? cover->y1
                     : cover->y0 + 27, tex, w, h,
                     0, 0, 0, Z_POP_ICON);                   /* a tall cover 21x32, square art 24x24 */
    else if (g->kind != OM_POP_SAVES_ALL) {                       /* no cover: the panel's NO ART card, smaller */
        pop_quad(cover->x0, cover->y0, cover->x1, cover->y1, pop_mix(bg, g_style.txt, 60), Z_POP_ICON);
        pop_quad(cover->x0 + 2, cover->y0 + 2, cover->x1 - 2, cover->y1 - 2, pop_mix(bg, 0x8000u, 128), Z_POP_ICON - 1);
    }
    pop_spaced_text(&s_label, label, g_style.acc2, bg, vis, lx = label_box->x0, pop_base(label_box->y0));
    {   /* the game's name: a marquee when wider than its box */
        int title_w = title_box->x1 - title_box->x0 + 1;
        pop_scroll_text(&s_title, s_scroll[SCROLL_TITLE], OM_FACE_TITLE, title ? title : g->req.title[0] ? g->req.title
                        : "Every game",
                title_box->x0, title_box->x1, title_box->y0 + 1 + om_face_title.asc, g_style.txt, bg, vis,
                    Z_POP_MARQUEE - 4);
        header_orbit(frame, title_box->x0 + (s_title.w < title_w ? s_title.w : title_w) + 8);
    }
    if (meter) {
        /* never under the label */
        int x0 = label_box->x0 + s_label.w + 6 > meter_box->x0 ? label_box->x0 + s_label.w + 6 : meter_box->x0;
        pop_text(&s_meter, OM_FACE_SMALL, meter, meter_box->x1 - x0 + 1, g_style.txt, bg, vis, meter_box->x1,
                 pop_base(meter_box->y0), 1);
        if (total) {
            uint32_t fill_w = (uint32_t)(bar_box->x1 - bar_box->x0 + 1) * (used > total ? total : used) / total;
            pop_quad(bar_box->x0, bar_box->y0, bar_box->x1, bar_box->y1, pop_mix(bg, 0x8000u, 110), Z_POP_BAR);
            if (fill_w)
                pop_quad(bar_box->x0, bar_box->y0, bar_box->x0 + (int)fill_w - 1, bar_box->y1, bar_colour,
                         Z_POP_BAR - 1);
        }
    }
    (void)lx;
}


/* OK, Back: key - 1 is its action; X Y Z, Page up/down: key is the action */
typedef char key_is_action[(int)OM_PDK_BACK - 1 == (int)OM_ACT_BACK && (int)OM_PDK_X == (int)OM_ACT_FAV &&
                      (int)OM_PDK_Z == (int)OM_ACT_FILTER && (int)OM_PDK_PGDN == (int)OM_ACT_PGDN ? 1 : -1];
static const om_icon *key_badge(uint8_t hint_key)
{
    return hint_key ? om_act_badge(hint_key <= OM_PDK_BACK ? (uint8_t)(hint_key - 1) : hint_key) : 0;
}

static void pop_footer(int which, uint16_t vis)
{   /* badges and their labels from the left; the last one right-aligned */
    const om_pbox *box = BOX(PB_FOOT);
    int x = box->x0 + 4, i, k = 0, base = box->y0 + 1 + om_face_small.asc, rx;
    uint16_t bg = g_style.ov_eff;
    const om_pd_footer *foot = &om_pd_footers[which];
    int n_left = foot->n;
    for (i = 0; i < n_left + 1 && k < N_FOOT; i++, k++) {
        const om_pd_hint *hint = i < n_left ? &foot->left[i] : &foot->right;
        const om_icon *icon = key_badge(hint->key);
        om_ut *badge_slot = &s_badge[k], *label = &s_foot[k];
        if (hint->label[0]) om_ut_text(label, OM_FACE_SMALL, hint->label, 0);
        if (icon) {
            if (badge_slot->key != (uint32_t)(uintptr_t)icon) { badge_slot->h = icon->h; om_ut_icon(badge_slot, icon);
                                                                badge_slot->key = (uint32_t)(uintptr_t)icon; }
            om_ut_badge_colors(badge_slot, bg, pop_mix(bg, g_style.txt, 210), bg);
        }
        if (i == n_left) {                                            /* the right one */
            rx = box->x1 - 4 - label->w;
            if (icon) rx -= badge_slot->w + 3;
            x = rx;
        }
        if (icon) { om_ut_draw(badge_slot, x, box->y0 + 2, 0, Z_POP_TEXT); x += badge_slot->w + 3; }
        if (!hint->label[0]) continue;
        om_ut_colors(label, g_style.row, bg, vis);
        om_ut_draw_base(label, x, base, 0, Z_POP_TEXT);
        x += label->w + 9;
    }
}

static void pop_message(const char *words, uint16_t colour, uint16_t vis)
{   /* in place of the hints; a marquee when wider than the footer */
    const om_pbox *box = BOX(PB_FOOT);
    int box_w = box->x1 - box->x0 - 7, base = box->y0 + 1 + om_face_small.asc;
    om_ut_text(&s_message, OM_FACE_SMALL, words, g_pop_fps ? -box_w : box_w);
    om_ut_colors(&s_message, colour, g_style.ov_eff, vis);
    if (s_message.key != s_message_key) { s_message_key = s_message.key; s_message_clock = 0; }
    if (s_message.full_w > box_w && s_message.w == s_message.full_w) {
        int32_t period = om_marquee_period(s_message.full_w, box_w), off = om_marquee_off(s_message_clock++,
                                                                      s_message.full_w, box_w, g_pop_fps);
        om_ut_marquee(&s_message, box->x0 + 4, box->x0 + 4, box->x0 + 4 + box_w, box->y0, box->y1, base, off, period,
                      Z_POP_MARQUEE);
    } else
        om_ut_draw_base(&s_message, box->x0 + 4, base, 0, Z_POP_TEXT);
}

/* a list row's bar (the Launch Options panel's: a lit left edge) */
static uint16_t pop_row_bar(int x0, int x1, int y, int sel)
{
    if (!sel) return g_style.ov_eff;
    pop_quad(x0, y, x1, y + OM_PD_ROW_H - 1, pop_bar_bg(), Z_POP_BAR);
    pop_quad(x0, y, x0 + 1, y + OM_PD_ROW_H - 1, g_style.acc2, Z_POP_BAR - 1);
    return pop_bar_bg();
}

/* a row's name: the selected one scrolls when wider than its box, the others fade at its edge */
static void pop_row_name(int i, const char *s, int x, int x1, int base, int sel, uint16_t fg, uint16_t bg, uint16_t vis)
{
    om_ut *slot = &s_row[i];
    int box_w = x1 - x + 1;
    om_ut_text(slot, OM_FACE_SMALL, s, sel && g_pop_fps ? -box_w : box_w);
    om_ut_colors(slot, fg, bg, vis);
    if (sel && slot->full_w > box_w && slot->w == slot->full_w) {
        static uint32_t scrolling_key;
        if (s_scrolling_row != i || scrolling_key != slot->key) { s_scrolling_row = (int16_t)i;
                                                                  scrolling_key = slot->key; s_row_clock = 0; }
        om_ut_marquee(slot, x, x, x1, base - om_face_small.asc, base + om_face_small.desc, base,
                      om_marquee_off(s_row_clock++, slot->full_w, box_w, g_pop_fps), om_marquee_period(slot->full_w,
                                                                      box_w), Z_POP_MARQUEE - 2);
    } else
        om_ut_draw_base(slot, x, base, 0, Z_POP_TEXT);
}

/* an empty list's note in row 0's slot (an error can run long), from 6 px into the list to 4 px before its edge */
static void pop_note(const char *s, const om_pbox *list, uint16_t fg, uint16_t vis)
{
    pop_scroll_text(&s_row[0], s_scroll[SCROLL_ROW], OM_FACE_SMALL, s, list->x0 + 6, list->x1 - 5,
                    pop_base(list->y0 + 1), fg, g_style.ov_eff, vis,
            Z_POP_MARQUEE - 6);
}

/* the side panel's lines, one after another, never past its box */
typedef struct { const om_pbox *b; int y, n; uint16_t vis; } pop_side;
static int s_side_wide_used;                         /* this frame's wide side lines (om_pd_draw zeroes it) */
static int pop_side_line(pop_side *side, const char *s, uint16_t fg, int track)
{
    om_ut *slot;
    int box_w = side->b->x1 - side->b->x0 - 7;
    if (side->n >= N_SIDE || side->y + OM_PD_ROW_H - 1 > side->b->y1) return 0;
    slot = &s_side[side->n++];
    if (track) pop_spaced_text(slot, s, fg, g_style.ov_eff, side->vis, side->b->x0 + 4, pop_base(side->y));
    else if (g_pop_fps && s_side_wide_used < OM_PD_NSMQ && om_uf_width(&om_face_small,
                                                                      s) > box_w) { /* wider than the panel */
        pop_scroll_text(&s_side_wide[s_side_wide_used], s_scroll[SCROLL_SIDE + s_side_wide_used], OM_FACE_SMALL, s,
                        side->b->x0 + 4, side->b->x0 + 3 + box_w, pop_base(side->y),
                fg, g_style.ov_eff, side->vis, Z_POP_MARQUEE - 12 - 2 * s_side_wide_used);
        s_side_wide_used++;
    } else pop_text(slot, OM_FACE_SMALL, s, box_w, fg, g_style.ov_eff, side->vis, side->b->x0 + 4, pop_base(side->y),
                    0);
    side->y += OM_PD_ROW_H;
    return 1;
}
static void pop_side_wrap(pop_side *side, const char *s, uint16_t fg)
{
    char first[64], second[64];
    int n = om_title_wrap(&om_face_small, s, side->b->x1 - side->b->x0 - 7, first, sizeof first, second, sizeof second);
    pop_side_line(side, first, fg, 0);
    if (n > 1) pop_side_line(side, second, fg, 0);
}
static void pop_divider(const om_pbox *side_box)
{
    pop_quad(side_box->x0 - 3, side_box->y0, side_box->x0 - 3, side_box->y1, pop_mix(g_style.ov_eff, g_style.txt, 40),
             Z_POP_BAR);
}

static const char *pop_keys(const char *tpl)
{   /* one at a time: the buffer is shared */
    static char b[64];
    om_pd_keys(b, sizeof b, tpl);
    return b;
}

/* --- Cheats ---------------------------------------------------------------------------------------------------- */
static const char *editor_message(const om_ced *e)
{
    switch (e->msg) {
    case OM_CEM_FULL:     return "No room: turn another cheat off first";
    case OM_CEM_BAD:      return om_chk_why(e->why);
    case OM_CEM_READONLY: return "CHEATS.PAK does not read: fix it on a PC";
    case OM_CEM_KAI:      return "A built-in cheat: its codes are read only";
    case OM_CEM_FILEFULL: return "Full: 128 cheats, 512 codes a game";
    case OM_CEM_ASK:      return pop_keys("Press \3 again to delete");
    case OM_CEM_NAME:     return "Type a name first";
    case OM_CEM_LABEL:    return "A heading, not a cheat";
    case OM_CEM_LAST:     return "A cheat needs one code: delete the cheat";
    case OM_CEM_REQ:      return "Required: on with any other cheat";
    default:              return "";
    }
}

static void code_text(const om_ch_code *c, char out[24])
{
    om_ced one;
    char raw[18];
    memset(&one, 0, sizeof one);
    one.addr = c->addr; one.val = c->value; one.cmd = c->cmd;
    om_ced_code_text(&one, raw);                                    /* "AAAAAAAA:VVVV:TT" */
    memcpy(out, raw, 8); memcpy(out + 8, " : ", 3); memcpy(out + 11, raw + 9, 4); memcpy(out + 15, " : ", 3);
    memcpy(out + 18, raw + 14, 2); out[20] = 0;
}

static void tick_pill(int x, int y, int on)
{   /* a pill: green with the knob right when on */
    uint16_t track = on ? GREEN : pop_mix(g_style.ov_eff, g_style.txt, 70);
    pop_quad(x + 1, y, x + 12, y + 6, track, Z_POP_BAR - 2);
    pop_quad(x, y + 1, x + 13, y + 5, track, Z_POP_BAR - 2);
    if (on) pop_quad(x + 8, y + 1, x + 12, y + 5, g_style.txt, Z_POP_ICON);
    else pop_quad(x + 1, y + 1, x + 5, y + 5, pop_mix(g_style.ov_eff, g_style.txt, 200), Z_POP_ICON);
}

static void pop_scroll_thumb(const om_pbox *list, uint32_t top, uint32_t n, uint32_t rows)
{   /* a list's scroll thumb at its right edge, when it scrolls */
    int height = list->y1 - list->y0 + 1;
    if (n <= rows) return;
    if (top + rows > n) top = n - rows;                         /* never past the list box */
    pop_quad(list->x1 - 1, list->y0 + height * (int)top / (int)n, list->x1,
             list->y0 + height * (int)(top + rows) / (int)n - 1, g_style.dim, Z_POP_BAR);
}

static void cheat_list(om_pop_state *g, uint16_t vis)
{
    const om_ced *editor = &g->pc.ed;
    const om_ch_file *file = editor->f;
    const om_pbox *list = BOX(PB_LIST_C);
    uint32_t top = editor->top, i, vis_rows = OM_PD_CHEAT_ROWS;   /* the model's window (pcheat.c: ed.vpage) */
    if (!file->ncheats)
        pop_note(editor->ro ? "CHEATS.PAK does not read" : pop_keys("No cheats yet: \4 adds one"), list, g_style.dim,
                 vis);
    for (i = top; i < file->ncheats && i < top + vis_rows; i++) {
        const om_ch_cheat *cheat = &file->cheat[i];
        int r = (int)(i - top), y = list->y0 + r * OM_PD_ROW_H, sel = i == editor->row,
            heading = (cheat->flags & OM_CH_HEADER) != 0;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        if (heading) {
            pop_row_name(r, cheat->name, list->x0 + 6, list->x1 - 4, pop_base(y), sel, g_style.acc2, bg, vis);
            continue;
        }
        {   /* the name, and at the right its state: On / Off, a family's "4 on >" (A opens its checklist) */
            char state[24];
            int right = (cheat->flags & OM_CH_USER) ? list->x1 - 14 : list->x1 - 4;
            om_ced_row_state(editor, i, state, sizeof state);
            pop_row_name(r, cheat->name, list->x0 + 6, right - 42, pop_base(y), sel, sel ? g_style.txt : g_style.row,
                         bg, vis);
            pop_text(&s_row_value[r], OM_FACE_SMALL, state, 0, cheat->nvar ? g_style.txt : (cheat->flags & OM_CH_ON)
                     ? GREEN : g_style.dim, bg, vis,
                 right, pop_base(y), 1);
        }
        if (cheat->flags & OM_CH_USER) {
            om_ut_colors(&s_star, g_style.gold, bg, vis);
            om_ut_draw(&s_star, list->x1 - 11, y + (OM_PD_ROW_H - s_star.h) / 2, 0, Z_POP_TEXT);
        }
    }
    pop_scroll_thumb(list, top, file->ncheats, vis_rows);
}

/* a family's checklist: "[x] NAME" and its amount at the right ("x 50", the highlighted "< x 50 >", "-" not ticked) */
static void cheat_choices(om_pop_state *g, uint16_t vis)
{
    const om_ced *editor = &g->pc.ed;
    const om_ch_cheat *cheat = &editor->f->cheat[editor->cheat];
    const om_pbox *list = BOX(PB_LIST_C);
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    char name[OM_CED_ROW], amount[OM_CED_ROW];
    uint32_t i, top = editor->ctop;
    for (i = top; i < cheat->nvar && i < top + OM_PD_CHEAT_ROWS; i++) {
        int r = (int)(i - top), y = list->y0 + r * OM_PD_ROW_H, sel = i == editor->crow;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        om_ced_var_text(editor, i, name, sizeof name, amount, sizeof amount);
        pop_row_name(r, name, list->x0 + 6, list->x1 - 50, pop_base(y), sel, sel ? g_style.txt : g_style.row, bg, vis);
        pop_text(&s_row_value[r], OM_FACE_SMALL, amount, 0, amount[0] == '-' ? g_style.dim : g_style.txt, bg, vis,
                 list->x1 - 4, pop_base(y), 1);
    }
    pop_scroll_thumb(list, top, cheat->nvar, OM_PD_CHEAT_ROWS);
    pop_divider(side.b);
    om_ced_vars_head(editor, name, sizeof name, amount, sizeof amount);
    pop_side_line(&side, "CHOICES", g_style.acc2, 1);
    pop_side_wrap(&side, cheat->name, g_style.txt);
    pop_side_line(&side, name, g_style.dim, 0);
    pop_side_line(&side, amount, g_style.dim, 0);
    if (om_ch_has_amounts(editor->f, editor->cheat))
        pop_side_wrap(&side, "Left/Right: the amount of a ticked one.", g_style.dim);
}

static void cheat_side(om_pop_state *g, uint16_t vis)
{
    const om_ced *editor = &g->pc.ed;
    const om_ch_file *file = editor->f;
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    char line[64], *o;
    uint32_t k;
    pop_divider(side.b);
    if (!file->ncheats || editor->row >= file->ncheats) {
        pop_side_line(&side, "CHEATS", g_style.acc2, 1);
        pop_side_wrap(&side, editor->ro ? "This file does not read: nothing can change."
                      : pop_keys("\4 adds your own cheat."), g_style.dim);
    } else {
        const om_ch_cheat *cheat = &file->cheat[editor->row];
        pop_side_line(&side, "SELECTED", g_style.acc2, 1);
        pop_side_wrap(&side, cheat->name, g_style.txt);
        if (cheat->nvar) {                                  /* version 3: a family -- how many ticked, A opens it */
            o = line;
            om_ced_put_u(&o, om_ch_nticked(file, editor->row));
            strcpy(o, " of ");
            o += 4;
            om_ced_put_u(&o, cheat->nvar);
            om_pd_keys(o, (uint32_t)(line + sizeof line - o), " ticked. \1: the checklist");
            pop_side_wrap(&side, line, g_style.dim);
        }
        if (cheat->flags & OM_CH_HEADER) pop_side_line(&side, "A heading", g_style.dim, 0);
        else {
            o = line;
            strcpy(o, (cheat->flags & OM_CH_USER) ? "Added by you \xC2\xB7 " : "Built in \xC2\xB7 ");
            o += strlen(o);
            om_ced_put_u(&o, cheat->count);
            strcpy(o, cheat->count == 1 ? " code" : " codes");
            pop_side_line(&side, line, g_style.dim, 0);
            for (k = 0; k < cheat->count && k < 3u; k++) {
                char code[24];
                if (side.y + OM_PD_ROW_H - 1 > side.b->y1 - 2 * OM_PD_ROW_H) break;   /* room for the slots line */
                pop_quad(side.b->x0 + 2, side.y, side.b->x1 - 4, side.y + OM_PD_ROW_H - 2,
                         pop_mix(g_style.ov_eff, 0x8000u, 120), Z_POP_BAR);
                code_text(&file->code[cheat->first + k], code);
                if (side.n < N_SIDE) {
                    om_ut *t = &s_side[side.n++];
                    pop_text(t, OM_FACE_SMALL, code, side.b->x1 - side.b->x0 - 10, g_style.txt,
                             pop_mix(g_style.ov_eff, 0x8000u, 120), vis,
                         side.b->x0 + 6, pop_base(side.y), 0);
                }
                side.y += OM_PD_ROW_H;
            }
            if (cheat->count > k) {
                o = line; *o++ = '+'; om_ced_put_u(&o, cheat->count - k); strcpy(o, " more");
                pop_side_line(&side, line, g_style.dim, 0);
            }
            o = line;
            strcpy(o, (cheat->flags & OM_CH_REQ) ? "On with any cheat: uses " : (cheat->flags & OM_CH_ON) ? "On: uses "
                                                                                          : "Turning it on uses ");
            o += strlen(o);
            om_ced_put_u(&o, cheat->count);
            strcpy(o, cheat->count == 1 ? " slot." : " slots.");
            pop_side_wrap(&side, line, g_style.dim);
        }
    }
    if (g->req.cheat_jhl) {                                       /* the last line: why they will not run */
        side.y = side.b->y1 - OM_PD_ROW_H + 1 > side.y ? side.b->y1 - OM_PD_ROW_H + 1 : side.y;
        pop_side_line(&side, "Cheats need CWX loader", g_style.err, 0);
    }
}

static void cheat_codes(om_pop_state *g, uint16_t vis)
{   /* a user cheat's codes, one a row */
    const om_ced *editor = &g->pc.ed;
    const om_ch_cheat *cheat = &editor->f->cheat[editor->cheat];
    const om_pbox *list = BOX(PB_LIST_C);
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    uint32_t i, top = editor->ctop;
    for (i = top; i < cheat->count && i < top + OM_PD_CHEAT_ROWS; i++) {
        int r = (int)(i - top), y = list->y0 + r * OM_PD_ROW_H, sel = i == editor->crow;
        char code[24];
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        code_text(&editor->f->code[cheat->first + i], code);
        pop_row_name(r, code, list->x0 + 8, list->x1 - 4, pop_base(y), sel, sel ? g_style.txt : g_style.row, bg, vis);
    }
    pop_scroll_thumb(list, top, cheat->count, OM_PD_CHEAT_ROWS);
    pop_divider(side.b);
    pop_side_line(&side, "CODES", g_style.acc2, 1);
    pop_side_wrap(&side, cheat->name, g_style.txt);
    pop_side_line(&side, "Address : value : type", g_style.dim, 0);
}

static void cheat_name_page(om_pop_state *g, uint16_t vis)
{   /* the cheat's name on a character wheel: the letter under the cursor lit, the next and previous above and below */
    static const char k_wheel[] = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.!%&'()/:+?";   /* chedit.c's wheel */
    const om_ced *editor = &g->pc.ed;
    const om_pbox *list = BOX(PB_LIST_C);
    char name[OM_CH_MAX_NAME + 2], before[OM_CH_MAX_NAME + 2], one[2] = { 0, 0 };
    int x0 = list->x0 + 10, y = list->y0 + 30, cursor_x, cursor_w, k, n = (int)strlen(editor->name);
    const char *found;
    uint32_t at, wheel_n = sizeof k_wheel - 1u;
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    memcpy(name, editor->name, (size_t)n + 1);
    if (editor->npos >= n) { name[editor->npos] = ' '; name[editor->npos + 1] = 0; }
    for (k = 0; k < editor->npos; k++) before[k] = name[k] == ' ' ? '_' : name[k];
    before[k] = 0;
    cursor_x = x0 + om_uf_width(&om_face_title, before);
    one[0] = name[editor->npos] == ' ' ? 'M' : name[editor->npos];
    cursor_w = om_uf_width(&om_face_title, one);
    pop_quad(cursor_x - 1, y - 2, cursor_x + cursor_w, y + om_uf_height(&om_face_title) - 1, g_style.acc2, Z_POP_BAR);
    pop_text(&s_typed, OM_FACE_TITLE, name, list->x1 - x0, g_style.txt, g_style.ov_eff, vis, x0, y + om_face_title.asc,
             0);
    found = strchr(k_wheel, name[editor->npos]);
    at = found ? (uint32_t)(found - k_wheel) : 0;
    one[0] = k_wheel[(at + 1u) % wheel_n];
    pop_text(&s_up, OM_FACE_SMALL, one[0] == ' ' ? "_" : one, 0, g_style.dim, g_style.ov_eff, vis, cursor_x, y - 4, 0);
    one[0] = k_wheel[(at + wheel_n - 1u) % wheel_n];
    pop_text(&s_down, OM_FACE_SMALL, one[0] == ' ' ? "_" : one, 0, g_style.dim, g_style.ov_eff, vis, cursor_x,
         y + om_uf_height(&om_face_title) + 1 + om_face_small.asc, 0);
    pop_divider(side.b);
    pop_side_line(&side, editor->is_new ? "NEW CHEAT" : "RENAME", g_style.acc2, 1);
    pop_side_wrap(&side, "Up/Down change the letter, Left/Right move.", g_style.dim);
    pop_side_wrap(&side, pop_keys(editor->is_new ? "\1 goes on to its first code." : "\1 keeps the name."),
                  g_style.dim);
}

static void cheat_code_page(om_pop_state *g, uint16_t vis)
{   /* ADDRESS : VALUE : TYPE, the digit being changed lit */
    static const char *const k_type_words[4] = { "00 write once at boot", "01 keep writing 16 bits",
                                                 "03 keep writing 8 bits",
                                       "0D only while this word matches" };
    const om_ced *editor = &g->pc.ed;
    const om_pbox *list = BOX(PB_LIST_C);
    char raw[18], show[24], before[24];
    int cur = editor->field + (editor->field >= 8) + (editor->field >= 12), k, o = 0, x0 = list->x0 + 10,
        y = list->y0 + 26, cursor_x, cursor_w, type;
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    om_ced_code_text(editor, raw);
    for (k = 0; raw[k]; k++) show[o++] = raw[k] == ':' ? ' ' : raw[k];
    show[o] = 0;
    memcpy(before, show, (size_t)cur);
    before[cur] = 0;
    cursor_x = x0 + om_uf_width(&om_face_title, before);
    {
        char one[3] = { show[cur], editor->field >= 12 ? show[cur + 1] : 0, 0 };
        cursor_w = om_uf_width(&om_face_title, one);
    }
    pop_quad(cursor_x - 1, y - 2, cursor_x + cursor_w, y + om_uf_height(&om_face_title) - 1, g_style.acc2, Z_POP_BAR);
    pop_text(&s_typed, OM_FACE_TITLE, show, list->x1 - x0, g_style.txt, g_style.ov_eff, vis, x0, y + om_face_title.asc,
             0);
    pop_text(&s_row[1], OM_FACE_SMALL, "Address  Value  Type", 0, g_style.dim, g_style.ov_eff, vis, x0, y - 6, 0);
    for (type = 0; type < 4; type++)
        if (om_ced_types[type] == editor->cmd)
            pop_text(&s_row[2], OM_FACE_SMALL, k_type_words[type], list->x1 - x0, g_style.acc2, g_style.ov_eff, vis, x0,
                     pop_base(y + 24), 0);
    pop_text(&s_row[3], OM_FACE_SMALL, "Game RAM 06004000-060FFFFF,", list->x1 - x0, g_style.dim, g_style.ov_eff, vis,
             x0,
         pop_base(y + 24 + OM_PD_ROW_H), 0);
    pop_text(&s_row[4], OM_FACE_SMALL, "00200000-002FFFFF; 16-bit codes even.", list->x1 - x0, g_style.dim,
             g_style.ov_eff, vis, x0,
         pop_base(y + 24 + 2 * OM_PD_ROW_H), 0);
    pop_divider(side.b);
    pop_side_line(&side, "CODE FOR", g_style.acc2, 1);
    pop_side_wrap(&side, editor->is_new == 1 ? editor->name : editor->f->cheat[editor->cheat].name, g_style.txt);
    pop_side_wrap(&side, "Left/Right pick a digit, Up/Down change it.", g_style.dim);
    pop_side_wrap(&side, pop_keys("\1 checks it first."), g_style.dim);
}

static void draw_cheats(om_pop_state *g, uint16_t vis, uint32_t frame)
{
    const om_ced *editor = &g->pc.ed;
    char meter[32], *o = meter;
    uint32_t active = om_ced_active(editor);
    om_ced_put_u(&o, om_ced_left(editor));
    strcpy(o, " codes left");
    pop_panel();
    pop_header(g, "CHEATS", 0, meter, active, editor->cap, GREEN, vis, frame);
    switch (editor->page) {
    case OM_CE_CODES: cheat_codes(g, vis); break;
    case OM_CE_NAME:  cheat_name_page(g, vis); break;
    case OM_CE_CODE:  cheat_code_page(g, vis); break;
    case OM_CE_VARS:  cheat_choices(g, vis); break;
    default:          cheat_list(g, vis); cheat_side(g, vis); break;
    }
    if (g->saving) pop_message("Saving CHEATS.PAK - keep the power on", g_style.gold, vis);
    else if (g->msg[0])
        pop_message(g->save_failed ? pop_keys("Not saved \xC2\xB7 \2 again leaves without saving") : g->msg,
                                g->save_failed ? g_style.err : g_style.txt, vis);
    else if (editor->msg != OM_CEM_NONE)
        pop_message(editor_message(editor), editor->msg == OM_CEM_ASK ? g_style.gold : g_style.err, vis);
    else if (editor->page == OM_CE_LIST) pop_footer(editor->dirty ? PF_CHEAT_LIST_SAVE : PF_CHEAT_LIST, vis);
    else if (editor->page == OM_CE_CODES) pop_footer(PF_CHEAT_CODES, vis);
    else if (editor->page == OM_CE_VARS) pop_footer(PF_CHEAT_VARS, vis);
    else pop_footer(editor->page == OM_CE_NAME ? PF_CHEAT_NAME : PF_CHEAT_CODE, vis);
}

/* --- Manage saves ---------------------------------------------------------------------------------------------- */
static void device_tabs(const om_ps *saves, uint16_t vis)
{
    static const char *const k_tab_name[3] = { "Console", "Cartridge", "Card" };
    const om_pbox *box = BOX(PB_TABS);
    int x = box->x0, i;
    for (i = 0; i < 3; i++) {
        om_ut *slot = &s_tab[i];
        int sel = saves->tab == i, w;
        uint16_t bg = sel ? g_style.acc : pop_mix(g_style.ov_eff, g_style.txt, 30);
        om_ut_text(slot, OM_FACE_SMALL, k_tab_name[i], 0);
        w = slot->w + 14;
        pop_quad(x, box->y0, x + w - 1, box->y1, bg, Z_POP_BAR);
        om_ut_colors(slot, sel ? g_style.txt : g_style.row, bg, vis);
        om_ut_draw_base(slot, x + 7, box->y0 + om_face_small.asc, 0, Z_POP_TEXT);
        x += w + 4;
    }
}

static void save_icon(int x, int y, int set, uint16_t bg)
{   /* a small card: a save (filled centre) or a set (an open frame) */
    uint16_t c = pop_mix(bg, g_style.acc2, 200);
    pop_quad(x, y, x + 8, y + 8, c, Z_POP_ICON + 1);
    pop_quad(x + 1, y + 1, x + 7, y + 7, pop_mix(bg, g_style.acc, 160), Z_POP_ICON);
    if (!set) pop_quad(x + 3, y + 3, x + 5, y + 5, g_style.txt, Z_POP_ICON - 1);
    else pop_quad(x + 3, y + 2, x + 4, y + 5, g_style.txt, Z_POP_ICON - 1);
}

static void save_rows(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pbox *list = BOX(PB_LIST_S);
    uint16_t i;
    for (i = 0; i < OM_PD_SAVE_ROWS && saves->top + i < saves->nrow; i++) {
        const om_sv_item *save;
        const om_ps_set *set;
        int y = list->y0 + i * OM_PD_ROW_H, sel = saves->top + i == saves->row && saves->page == OM_PS_LIST;
        int lit = saves->top + i == saves->row;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, lit), fg = lit ? g_style.txt : g_style.row;
        char name[40], value[16];
        om_ps_row(saves, (uint16_t)(saves->top + i), &save, &set);
        if (save) {
            memcpy(name, save->d.name, 11);
            name[11] = 0;
            om_pd_size(save, value);
        } else {
            if (set->alt) strcpy(name, "Kept copies");
            else if (set->n) om_pd_bup_date(set->newest, name);
            else strcpy(name, "Empty set");
            if (set->set && !set->alt) {
                char *o = name + strlen(name);
                strcpy(o, " \xC2\xB7 slot ");
                o += strlen(o);
                *o++ = (char)('0' + g->sv->set[set->set].slot);
                *o = 0;
            }
            if (set->loaded) strcpy(value, "loaded");
            else if (set->alt) strcpy(value, "alt");
            else { char *o = value; om_ced_put_u(&o, set->n); strcpy(o, set->n == 1 ? " save" : " saves"); }
        }
        save_icon(list->x0 + 6, y + 2, set != 0, bg);
        om_ut_text(&s_row_value[i], OM_FACE_SMALL, value, 0);
        om_ut_colors(&s_row_value[i], set && set->loaded ? GREEN : set && set->alt ? g_style.gold : g_style.dim, bg,
                     vis);
        om_ut_draw_base(&s_row_value[i], list->x1 - 4 - s_row_value[i].w, pop_base(y), 0, Z_POP_TEXT);
        pop_row_name(i, name, list->x0 + 19, list->x1 - 8 - s_row_value[i].w, pop_base(y), sel, fg, bg, vis);
    }
    pop_scroll_thumb(list, saves->top, saves->nrow, OM_PD_SAVE_ROWS);
    if (!saves->nrow) {
        const char *why = saves->list_rc ? (om_sv_unformatted(saves->v, saves->tab)
                                            ? pop_keys("Not formatted, so no saves: \1 formats it")
                                         : om_sv_why(saves->list_rc)) : saves->tab == OM_SV_SD && saves->sdlev
                                             ? "This set is empty"
                        : saves->tab == OM_SV_SD ? "No saves on the card for this game" : "No saves here";
        pop_note(why, list, g_style.dim, vis);
    }
}

static void save_side(om_pop_state *g, uint16_t vis)
{
    om_ps *saves = &g->ps;
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    const om_sv_item *save;
    const om_ps_set *set;
    char line[64], date[12], *o;
    pop_divider(side.b);
    if (saves->page == OM_PS_ACT) {
        const om_sv_item *chosen = &saves->sel;
        uint16_t i;
        memcpy(line, chosen->d.name, 11);
        line[11] = 0;
        pop_side_line(&side, line, g_style.acc2, 1);
        o = line;
        if (chosen->d.comment[0]) { *o++ = '"'; memcpy(o, chosen->d.comment, 10); o[10] = 0; o += strlen(o); *o++ = '"';
                                    *o = 0; }
        else *o = 0;
        pop_side_line(&side, line, g_style.dim, 0);
        for (i = 0; i < saves->nact; i++) {
            const om_pbox *box = side.b;
            int sel = i == saves->act, deletes = saves->acts[i] == OM_PSA_DELETE;
            uint16_t bg = sel ? pop_bar_bg() : g_style.ov_eff;
            if (side.n >= N_SIDE || side.y + OM_PD_ROW_H - 1 > box->y1) break;
            if (sel) pop_quad(box->x0 + 1, side.y, box->x1 - 2, side.y + OM_PD_ROW_H - 1, bg, Z_POP_BAR);
            pop_text(&s_side[side.n++], OM_FACE_SMALL, om_ps_act_label(saves, i), box->x1 - box->x0 - 9,
                 deletes ? (saves->armed && sel ? g_style.gold : g_style.err) : g_style.txt, bg, vis, box->x0 + 5,
                     pop_base(side.y), 0);
            side.y += OM_PD_ROW_H;
        }
        if (side.y <= side.b->y1 - 2 * OM_PD_ROW_H + 1) side.y = side.b->y1 - 2 * OM_PD_ROW_H + 1;   /* at the bottom */
        pop_side_wrap(&side, chosen->dev == OM_SV_SD ? "Delete asks twice; the older set keeps a copy."
                                          : "Delete asks twice and backs up first.", g_style.dim);
        return;
    }
    om_ps_row(saves, saves->row, &save, &set);
    if (save) {
        pop_side_line(&side, "DETAILS", g_style.acc2, 1);
        memcpy(line, save->d.name, 11);
        line[11] = 0;
        pop_side_line(&side, line, g_style.txt, 0);
        if (save->d.comment[0]) {
            o = line; *o++ = '"'; memcpy(o, save->d.comment, 10); o[10] = 0; o += strlen(o); *o++ = '"'; *o = 0;
            pop_side_line(&side, line, g_style.dim, 0);
        }
        om_pd_size(save, line);
        pop_side_line(&side, line, g_style.dim, 0);
        if (save->d.date) { om_pd_bup_date(save->d.date, date); strcpy(line, "Saved "); strcat(line, date);
                            pop_side_line(&side, line, g_style.dim, 0); }
        if (save->alt) pop_side_wrap(&side, "A kept copy: another version of a save in this set.", g_style.dim);
        pop_side_wrap(&side, pop_keys("\1 shows what you can do with it."), g_style.dim);
    } else if (set) {
        uint32_t k, n = 0;
        pop_side_line(&side, "THIS SET", g_style.acc2, 1);
        if (set->n) { om_pd_bup_date(set->newest, date); strcpy(line, "Newest "); strcat(line, date);
                      pop_side_line(&side, line, g_style.txt, 0); }
        o = line;
        *o = 0;
        for (k = 0; k < g->sv->n && n < 4u; k++)               /* its saves' names */
            if (g->sv->it[k].set == set->set && g->sv->it[k].alt == set->alt) {
                char name[12];
                memcpy(name, g->sv->it[k].d.name, 11);
                name[11] = 0;
                if (n++) strcat(line, ", ");
                strcat(line, name);
            }
        if (n) pop_side_wrap(&side, line, g_style.dim);
        if (set->loaded) pop_side_wrap(&side, "In the console now: this game's set.", g_style.dim);
        else if (set->alt) pop_side_wrap(&side, "Kept copies: other versions, never loaded.", g_style.dim);
        else if (g->sv->set[set->set].general)
            pop_side_wrap(&side, "Loads for games with no set of their own.", g_style.dim);
        else if (!g->sv->set[set->set].slot)
            pop_side_wrap(&side, "Loads next time you launch with slot 0.", g_style.dim);
        else {
            strcpy(line, "Loads when you launch with slot 0.");
            line[sizeof "Loads when you launch with slot " - 1] = (char)('0' + g->sv->set[set->set].slot);
            pop_side_wrap(&side, line, g_style.dim);
        }
    } else
        pop_side_line(&side, saves->tab == OM_SV_SD ? "THE CARD" : saves->tab == OM_SV_CART ? "CARTRIDGE" : "CONSOLE",
                      g_style.acc2, 1);
}

static void save_folders(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    char line[40], *o;
    uint16_t i;
    for (i = 0; i < OM_PD_SAVE_ROWS && saves->gtop + i <= saves->nfold; i++) {   /* row 0: the import (psave.h) */
        int y = list->y0 + i * OM_PD_ROW_H, sel = saves->gtop + i == saves->grow;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        if (saves->gtop + i == 0) {
            pop_row_name(i, "Import from Rings / Kai...", list->x0 + 19, list->x1 - 6, pop_base(y), sel, sel
                         ? g_style.txt : g_style.row,
                     bg, vis);
            continue;
        }
        save_icon(list->x0 + 6, y + 2, 1, bg);
        pop_row_name(i, om_ps_folder_name(saves, (uint16_t)(saves->gtop + i - 1u)), list->x0 + 19, list->x1 - 6,
                 pop_base(y), sel, sel ? g_style.txt : g_style.row, bg, vis);
    }
    pop_scroll_thumb(list, saves->gtop, saves->nfold + 1u, OM_PD_SAVE_ROWS);
    if (!saves->nfold && saves->gtop + 1u < OM_PD_SAVE_ROWS)
        pop_text(&s_row[1], OM_FACE_SMALL, "No saves on the card yet", list->x1 - list->x0 - 10, g_style.dim,
                 g_style.ov_eff, vis,
             list->x0 + 6, pop_base(list->y0 + OM_PD_ROW_H + 1), 0);
    pop_divider(side.b);
    pop_side_line(&side, "GAMES", g_style.acc2, 1);
    o = line;
    om_ced_put_u(&o, saves->nfold);
    strcpy(o, saves->nfold == 1 ? " folder of saves" : " folders of saves");
    pop_side_line(&side, line, g_style.txt, 0);
    if (!saves->grow) {
        pop_side_wrap(&side, pop_keys("\1 picks Rings and Kai saves to copy into Aether."), g_style.dim);
        return;
    }
    pop_side_line(&side, om_ps_folder(saves, (uint16_t)(saves->grow - 1u)), g_style.dim, 0);
    pop_side_line(&side, pop_keys("\1 opens its saves."), g_style.dim, 0);
    pop_side_wrap(&side, "Console and Cartridge list every save.", g_style.dim);
}

/* --- Manage saves > Import from Rings / Kai --------------------------------------------------------------- */
static void put_a_of_b(char **o, const char *what, uint32_t a, uint32_t b)
{   /* "<what> a of b" */
    strcpy(*o, what);
    *o += strlen(*o);
    om_ced_put_u(o, a);
    strcpy(*o, " of ");
    *o += 4;
    om_ced_put_u(o, b);
    **o = 0;
}
static void progress_bar(int x0, int x1, int y, uint32_t done, uint32_t total)
{   /* a progress bar, 4 px tall: its track, then its fill (32-bit: no libgcc division in the overlay) */
    uint32_t fill_w;
    if (done > total) done = total;
    while (total > 0xFFFFFu) { total >>= 4; done >>= 4; }          /* x 256 px never overflows */
    fill_w = total ? (uint32_t)(x1 - x0 + 1) * done / total : 0;
    pop_quad(x0, y, x1, y + 3, pop_mix(g_style.ov_eff, g_style.txt, 40), Z_POP_BAR);
    if (fill_w) pop_quad(x0, y, x0 + (int)fill_w - 1, y + 3, g_style.acc2, Z_POP_BAR - 1);
}
static void pop_row_value(int i, const char *value, uint16_t fg, uint16_t bg, int x1, int y, uint16_t vis)
{
    om_ut_text(&s_row_value[i], OM_FACE_SMALL, value, 0);
    om_ut_colors(&s_row_value[i], fg, bg, vis);
    om_ut_draw_base(&s_row_value[i], x1 - s_row_value[i].w, pop_base(y), 0, Z_POP_TEXT);
}
static void import_scan(om_pop_state *g, uint16_t vis)
{   /* the card read before the picker (one folder can take seconds on a big card) */
    const om_pgs_prog *progress = &g->ps.iw->ip;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    int x0 = list->x0 + 6, x1 = list->x1 - 6, y = list->y0 + 2;
    char line[48], *o = line;
    put_a_of_b(&o, "Folder ", progress->games_done, progress->games_total);
    pop_row_value(0, progress->game, g_style.dim, g_style.ov_eff, x1, y, vis);
    pop_scroll_text(&s_row[0], s_scroll[SCROLL_ROW], OM_FACE_SMALL, line, x0, x1 - 8 - s_row_value[0].w, pop_base(y),
                    g_style.txt, g_style.ov_eff, vis, Z_POP_MARQUEE - 6);
    progress_bar(x0, x1, y + OM_PD_ROW_H + 1, progress->games_done, progress->games_total);
    pop_divider(side.b);
    pop_side_line(&side, "FROM RINGS / KAI", g_style.acc2, 1);
    pop_side_wrap(&side, "Reading Kai's and Rings' folders. On a big card each can take a few seconds.", g_style.dim);
    pop_side_wrap(&side, pop_keys("\2 stops: nothing is copied."), g_style.dim);
}

static void import_pick(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    char line[64], value[24], *o;
    uint16_t i;
    for (i = 0; i < OM_PD_SAVE_ROWS && saves->itop + i <= saves->in && saves->in; i++) {
        uint16_t row = (uint16_t)(saves->itop + i);
        int y = list->y0 + i * OM_PD_ROW_H, sel = row == saves->irow;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        o = value;
        if (!row) {                                                  /* row 0: the import itself */
            om_ced_put_u(&o, saves->ipicked);
            strcpy(o, saves->ipicked == 1 ? " game" : " games");
            pop_row_value(i, value, g_style.acc2, bg, list->x1 - 4, y, vis);
            pop_row_name(i, "Import the ticked games", list->x0 + 19, list->x1 - 8 - s_row_value[i].w, pop_base(y), sel,
                     sel ? g_style.txt : g_style.acc2, bg, vis);
            continue;
        }
        {
            const om_isc_row *game = &saves->iw->rows[row - 1u];
            tick_pill(list->x0 + 3, y + 4, game->on);
            om_ced_put_u(&o, game->n);
            strcpy(o, game->n == 1 ? " save" : " saves");
            pop_row_value(i, value, g_style.dim, bg, list->x1 - 4, y, vis);
            pop_row_name(i, saves->iw->u.scan.title[row - 1u], list->x0 + 22, list->x1 - 8 - s_row_value[i].w,
                         pop_base(y), sel,
                     sel ? g_style.txt : game->on ? g_style.row : g_style.dim, bg, vis);
        }
    }
    if (saves->in) pop_scroll_thumb(list, saves->itop, saves->in + 1u, OM_PD_SAVE_ROWS);
    if (!saves->in && !om_ps_pending(saves))
        pop_note(saves->msgk == OM_PSM_ERR ? "The card did not answer" : "No Kai or Rings saves on the card", list,
                 g_style.dim,
                  vis);
    pop_divider(side.b);
    pop_side_line(&side, "FROM RINGS / KAI", g_style.acc2, 1);
    if (om_ps_pending(saves)) return;
    o = line;
    put_a_of_b(&o, "", saves->ipicked, saves->in);
    strcpy(o, " games ticked");
    pop_side_line(&side, line, g_style.txt, 0);
    o = line;
    om_ced_put_u(&o, saves->isaves);
    strcpy(o, saves->isaves == 1 ? " save to copy" : " saves to copy");
    pop_side_line(&side, line, g_style.dim, 0);
    pop_side_wrap(&side, "Copies only: their folders stay as they are.", g_style.dim);
    pop_side_wrap(&side, pop_keys("\1 ticks a game. Start imports."), g_style.dim);
}
static void import_run(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pgs_prog *progress = &saves->iw->ip;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    int x0 = list->x0 + 6, x1 = list->x1 - 6, y = list->y0 + 2;
    char line[64], value[24], *o;
    uint32_t saves_done = progress->saves_done > saves->isaves ? saves->isaves : progress->saves_done;
    o = line;
    put_a_of_b(&o, "Game ", progress->games_done < progress->games_total ? progress->games_done + 1u
               : progress->games_done, progress->games_total);
    pop_row_value(0, progress->game, g_style.dim, g_style.ov_eff, x1, y, vis);
    pop_scroll_text(&s_row[0], s_scroll[SCROLL_ROW], OM_FACE_SMALL, line, x0, x1 - 8 - s_row_value[0].w, pop_base(y),
                    g_style.txt, g_style.ov_eff, vis, Z_POP_MARQUEE - 6);
    progress_bar(x0, x1, y + OM_PD_ROW_H + 1, progress->games_done, progress->games_total);
    y += 2 * OM_PD_ROW_H;
    o = line;
    put_a_of_b(&o, "Saves ", saves_done, saves->isaves);
    pop_scroll_text(&s_row[1], s_scroll[SCROLL_ROW + 1], OM_FACE_SMALL, line, x0, x1, pop_base(y), g_style.txt,
                    g_style.ov_eff, vis, Z_POP_MARQUEE - 8);
    progress_bar(x0, x1, y + OM_PD_ROW_H + 1, saves_done, saves->isaves);
    y += 2 * OM_PD_ROW_H;
    o = value;
    om_ced_put_u(&o, progress->file_done / 1024u);
    strcpy(o, " / ");
    o += 3;
    om_ced_put_u(&o, (progress->file_total + 1023u) / 1024u);
    strcpy(o, " KB");
    pop_row_value(2, progress->file_total ? value : "", g_style.dim, g_style.ov_eff, x1, y, vis);
    strcpy(line, "Now ");
    strcat(line, progress->file[0] ? progress->file : "reading the folders");
    pop_scroll_text(&s_row[2], s_scroll[SCROLL_ROW + 2], OM_FACE_SMALL, line, x0, x1 - 8 - s_row_value[2].w,
                    pop_base(y), g_style.row, g_style.ov_eff, vis,
            Z_POP_MARQUEE - 10);
    progress_bar(x0, x1, y + OM_PD_ROW_H + 1, progress->file_done, progress->file_total);
    pop_divider(side.b);
    pop_side_line(&side, "IMPORTING", g_style.acc2, 1);
    pop_side_line(&side, "Copies only.", g_style.txt, 0);
    pop_side_wrap(&side, "Keep the power on until it is done.", g_style.dim);
    pop_side_wrap(&side, pop_keys("\2 stops it after the file it is on: what is copied stays."), g_style.dim);
}
static void import_done(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pgs_imp *result = &saves->iw->ir;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    uint32_t count[OM_PD_IMP_N], i;
    char value[12], *o;
    count[0] = result->kai; count[1] = result->rings; count[2] = result->present; count[3] = result->conflicts;
    count[4] = result->older; count[5] = result->skipped; count[6] = result->cart; count[7] = result->alternates;
    for (i = 0; i < OM_PD_IMP_N && i < OM_PD_SAVE_ROWS; i++) {
        int y = list->y0 + (int)i * OM_PD_ROW_H;
        o = value;
        om_ced_put_u(&o, count[i]);
        *o = 0;
        pop_row_value((int)i, value, count[i] ? g_style.txt : g_style.dim, g_style.ov_eff, list->x1 - 6, y, vis);
        pop_row_name((int)i, om_pd_imp_lab[i], list->x0 + 6, list->x1 - 14 - s_row_value[i].w, pop_base(y), 0, count[i]
                     ? g_style.row : g_style.dim,
                 g_style.ov_eff, vis);
    }
    pop_divider(side.b);
    if (result->canceled) {
        pop_side_line(&side, "IMPORT STOPPED", g_style.gold, 1);
        pop_side_wrap(&side, "What was copied is kept, whole.", g_style.txt);
        pop_side_wrap(&side, "Run it again to finish: nothing is copied twice.", g_style.dim);
    } else if (result->rc) {
        char line[48], *o = line;
        pop_side_line(&side, "IMPORT FAILED", g_style.err, 1);
        strcpy(o, "Card error, rc ");
        o += strlen(o);
        if (result->rc < 0) *o++ = '-';
        om_ced_put_u(&o, (uint32_t)(result->rc < 0 ? -result->rc : result->rc));
        *o = 0;
        pop_side_line(&side, line, g_style.txt, 0);
        pop_side_wrap(&side, "Run it again: nothing is copied twice.", g_style.dim);
    } else {
        pop_side_line(&side, "IMPORT DONE", GREEN, 1);
        pop_side_wrap(&side, "SAVES/IMPORT.TXT has these counts.", g_style.dim);
    }
    if (saves->iw->skip[0]) {                                        /* ".../_BACKUP/" then the file: never clipped */
        const char *skipped = saves->iw->skip, *slash = strrchr(skipped, '/');
        char folder[48];
        pop_side_line(&side, "First skipped:", g_style.dim, 0);
        if (slash) {
            memcpy(folder, skipped, (size_t)(slash + 1 - skipped));
            folder[slash + 1 - skipped] = 0;
            pop_side_line(&side, folder, g_style.dim, 0);
            skipped = slash + 1;
        }
        pop_side_line(&side, skipped, g_style.dim, 0);
    }
}
static void draw_import(om_pop_state *g, uint16_t vis, uint32_t frame)
{
    om_ps *saves = &g->ps;
    char meter[40], *o = meter;
    uint32_t used = 0, total = 0;
    *o = 0;
    if (saves->ist == OM_PSI_RUN || saves->ist == OM_PSI_DONE) {             /* the header's meter: the saves handled */
        used = saves->iw->ip.saves_done;
        total = saves->isaves;
        put_a_of_b(&o, "", used > total ? total : used, total);
        strcpy(o, " saves");
    }
    pop_panel();
    pop_header(g, "IMPORT SAVES", "Rings and Kai saves", meter[0] ? meter : 0, used, total, g_style.acc2, vis, frame);
    if (saves->ist == OM_PSI_RUN) import_run(g, vis);
    else if (saves->ist == OM_PSI_DONE) import_done(g, vis);
    else if (saves->ist == OM_PSI_SCAN) import_scan(g, vis);
    else import_pick(g, vis);
    if (saves->ist == OM_PSI_SCAN) {
        if (saves->istop) pop_message("Stopping...", g_style.gold, vis);
        else pop_footer(PF_IMP_SCAN, vis);
    } else if (saves->ist == OM_PSI_RUN) {
        if (saves->istop) pop_message("Stopping after this file...", g_style.gold, vis);
        else pop_footer(PF_IMP_RUN, vis);
    } else if (saves->msgk != OM_PSM_NONE)
        pop_message(saves->msg, saves->msgk == OM_PSM_ERR ? g_style.err : g_style.txt, vis);
    else pop_footer(saves->ist == OM_PSI_DONE ? PF_IMP_DONE : saves->in ? PF_IMP_PICK : PF_IMP_NONE, vis);
}

static void draw_saves(om_pop_state *g, uint16_t vis, uint32_t frame)
{
    om_ps *saves = &g->ps;
    char meter[40], *o = meter;
    uint32_t used = 0, total = 0;
    if (saves->page == OM_PS_IMP) { draw_import(g, vis, frame); return; }   /* its own panel and meter, no BIOS query */
    *o = 0;
    if (saves->page != OM_PS_GAMES && saves->tab != OM_SV_SD && !saves->list_rc) {
        /* the device's blocks: asked of the BIOS only when the tab, the list or an operation's result changed (a
         * cartridge's BUP_Stat is slow) */
        static uint32_t asked_for, asked_used, asked_total; /* .bss: zeroed at every open */
        uint32_t now = (uint32_t)saves->tab | (uint32_t)saves->nrow << 2 | (uint32_t)saves->msgk << 12 | (uint32_t)(uint8_t)saves->msg[0] << 16
                     | (uint32_t)saves->page << 24 | 1u << 31;
        if (now != asked_for) {
            om_bram_info info;
            uint32_t free_blocks = 0, block_size = 0;
            asked_for = now;
            asked_used = asked_total = 0;
            if (om_bram_use(saves->tab == OM_SV_CART ? 1u : 0u) == 0 && om_bram_info_get(0, &info) == 0 &&
                om_bram_stat(&free_blocks, &block_size) == 0) {
                asked_total = info.totalblock;
                asked_used = asked_total > free_blocks ? asked_total - free_blocks : 0;
            }
        }
        used = asked_used;
        total = asked_total;
        if (total) { om_ced_put_u(&o, used); strcpy(o, " / "); o += 3; om_ced_put_u(&o, total); strcpy(o, " blocks"); }
    } else if (saves->page != OM_PS_GAMES && saves->tab == OM_SV_SD) {
        om_ced_put_u(&o, saves->sdlev ? saves->nrow : saves->nsets);
        strcpy(o, saves->sdlev ? (saves->nrow == 1 ? " save" : " saves") : (saves->nsets == 1 ? " save set"
                                                                      : " save sets"));
    }
    pop_panel();
    pop_header(g, "MANAGE SAVES", 0, meter[0] ? meter : 0, used, total, g_style.acc2, vis, frame);
    if (saves->page == OM_PS_GAMES) {
        save_folders(g, vis);

        if (saves->msgk != OM_PSM_NONE)
            pop_message(saves->msg, saves->msgk == OM_PSM_ERR ? g_style.err : g_style.txt, vis);
        else pop_footer(PF_SAVE_GAMES, vis);
        return;
    }
    device_tabs(saves, vis);
    save_rows(g, vis);
    save_side(g, vis);
    if (om_ps_pending(saves)) pop_message("Working - keep the power on", g_style.gold, vis);
    else if (saves->msgk != OM_PSM_NONE)
        pop_message(saves->msg, saves->msgk == OM_PSM_ERR ? g_style.err : saves->msgk == OM_PSM_ASK ? g_style.gold
                    : g_style.txt, vis);
    else if (saves->page == OM_PS_ACT) pop_footer(PF_SAVE_ACT, vis);
    else {
        int back = (saves->tab == OM_SV_SD && saves->sdlev) || saves->global, shows_sets = saves->tab == OM_SV_SD &&
            !saves->sdlev;
        pop_footer(shows_sets ? (back ? PF_SAVE_SETS_B : PF_SAVE_SETS) : (back ? PF_SAVE_LIST_B : PF_SAVE_LIST), vis);
    }
}

/* --- About ------------------------------------------------------------------------------------------------ */
static int about_text_width(int kind, const char *s, int len)
{   /* pabout.h om_pa_width: a name in the label face (9 px SemiBold), its project line in the small face */
    char name[256];
    if (len > 255) len = 255;
    memcpy(name, s, (size_t)len);
    name[len] = 0;
    return om_uf_width(kind == OM_PA_NAME ? &om_face_label : &om_face_small, name);
}

static int about_open(om_pop_state *g)
{   /* its own slots, the logo (LUT and texture, written once), the credits wrapped to the list */
    int e;
    s_pool_end = POOL_END;
    pool_swap();
    e = om_pd_slots(1, slot_make, 0);
    pool_swap();
    if (e || s_pool + 32u + LOGO_BYTES > POOL_END) return OM_E_FULL;
    s_logo = s_pool;
    s_pool += 32u + ((LOGO_BYTES + 31u) & ~31u);
    om_v1_write(s_logo, om_pa_logo_lut, 16);
    om_v1_write_bytes(s_logo + 32u, om_pa_logo, LOGO_BYTES);
    om_pa_open(&g->pa, OM_PA_LIST_X1 - OM_PA_LIST_X0 + 1, OM_PA_ROWS, about_text_width);
    return 0;
}

static void draw_about(om_pop_state *g, uint16_t vis)
{
    const om_pa *about = &g->pa;
    uint16_t bg = pop_header_bg(), i;
    int x = OM_PA_TEXT_X, w = OM_PA_TEXT_X1 - OM_PA_TEXT_X + 1, list_w = OM_PA_LIST_X1 - OM_PA_LIST_X0 + 1;
    char text[256];
    pop_panel_to(OM_PA_HDR_Y1);
    om_v1_sprite(OM_PA_LOGO_X, OM_PA_LOGO_Y, s_logo + 32u, OM_PA_LOGO_W, OM_PA_LOGO_H, s_logo, 0, Z_POP_ICON);
    pop_spaced_text(&s_label, "ABOUT", g_style.acc2, bg, vis, x, OM_PA_BASE_LABEL);
    pop_text(&s_by, OM_FACE_LABEL, OM_PA_BY, w, g_style.txt, bg, vis, x, OM_PA_BASE_BY, 0);
    pop_text(&s_link, OM_FACE_SMALL, OM_PA_LINK, w, g_style.acc2, bg, vis, x, OM_PA_BASE_LINK, 0);
    /* a link */
    pop_quad(x, OM_PA_BASE_LINK + 2, x + s_link.w - 1, OM_PA_BASE_LINK + 2, pop_mix(bg, g_style.acc2, 150), Z_POP_BAR);
    pop_text(&s_title, OM_FACE_TITLE, OM_VERSION_TAG, w, g_style.txt, bg, vis, x, OM_PA_BASE_VER, 0);
    /* the version: About has no meter */
    pop_text(&s_meter, OM_FACE_SMALL, OM_VERSION_LINE2, w, g_style.row, bg, vis, x, OM_PA_BASE_VER2, 0);
    pop_spaced_text(&s_heading, OM_PA_HEADING, g_style.acc2, g_style.ov_eff, vis, OM_PA_LIST_X0,
                    pop_base(OM_PA_HEAD_Y));
    for (i = 0; i < about->rows && about->top + i < about->n; i++) {
        const om_pa_line *line = &about->line[about->top + i];
        int name = line->kind == OM_PA_NAME;
        memcpy(text, line->s, line->len);
        text[line->len] = 0;
        pop_text(&s_about_row[(about->top + i) % N_ABOUT_ROWS], name ? OM_FACE_LABEL : OM_FACE_SMALL, text, list_w,
                 name ? g_style.txt : g_style.row, g_style.ov_eff,
             vis, OM_PA_LIST_X0, pop_base(OM_PA_LIST_Y0 + i * OM_PA_ROW_H), 0);
    }
    if (about->n > about->rows) {                                         /* the scroll thumb */
        int height = (int)about->rows * OM_PA_ROW_H, thumb_y = OM_PA_LIST_Y0 + height * about->top / about->n,
            thumb_h = height * about->rows / about->n;
        pop_quad(OM_PA_THUMB_X, OM_PA_LIST_Y0, OM_PA_THUMB_X + 1, OM_PA_LIST_Y0 + height - 1,
                 pop_mix(g_style.ov_eff, g_style.txt, 40), Z_POP_BAR);
        pop_quad(OM_PA_THUMB_X, thumb_y, OM_PA_THUMB_X + 1, thumb_y + thumb_h - 1, g_style.dim, Z_POP_BAR - 1);
    }
    pop_footer(PF_ABOUT, vis);
}

/* --- Aether Online (DIAG.BIN: pon.c; ponline.h's layout) --------------------------------------------------- */
/* The Aether Online popup's view (layout: ponline.h). Only its own functions reach DIAG.BIN (--gc-sections) */
int om_pd_online_open(const om_pop_req *req, om_pon *online)
{
    uint32_t t;
    g_style = *req->sty;
    s_pool = POOL_START;
    s_scrolling_row = -1;
    g_pop_fps = req->fps;
    s_pool_end = POOL_END;
    pool_swap();
    if (om_pd_slots_online(slot_make, 0)) return pool_swap(), OM_E_FULL;
    pool_swap();
    s_pool = (s_pool + 31u) & ~31u;
    if (s_pool + OM_PO_NT * OM_PO_ART_BYTES > POOL_END) return OM_E_FULL;
    for (t = 0; t < OM_PO_NT; t++) online->tex[t] = s_pool + t * OM_PO_ART_BYTES;
    s_pool += OM_PO_NT * OM_PO_ART_BYTES;
    online->bg = (uint16_t)(g_style.ov_eff | 0x8000u);
    om_ut_icon(&s_up, &om_icon_wordmark_s);
    om_ut_icon(&s_down, &om_icon_wordmark_online);
    return 0;
}

/* a 0..256 breath over 2 s from the V-blank count (a triangle); 128 with Animations Off */
static uint32_t breath(void)
{
    uint32_t along = om_v2_vblanks() % 120u;
    return g_pop_fps ? (along < 60u ? along : 120u - along) * 256u / 60u : 128u;
}

/* an orbit: an ellipse, tilted -17 degrees as ring()'s or (tilt 0) level, pmod OM_V1_CLIP inside the user clip set
 * before; its comet with Animations, at the same z */
static void orbit(int cx, int cy, int rx, int ry, int tilt, uint16_t line_colour, uint16_t comet, uint16_t bg,
                  uint16_t pmod, int z)
{
    int tilt_cos = tilt ? 979 : 1024, tilt_sin = tilt ? 300 : 0;
    static const int16_t k_cosine[24] = { 1024, 989, 887, 724, 512, 265, 0, -265, -512, -724, -887, -989,
                                     -1024, -989, -887, -724, -512, -265, 0, 265, 512, 724, 887, 989 };
    int i, px = 0, py = 0;
    for (i = 0; i <= 24; i++) {
        int k = i % 24, ex = rx * k_cosine[k] / 1024, ey = ry * k_cosine[(k + 18) % 24] / 1024;
        int x = cx + (ex * tilt_cos + ey * tilt_sin) / 1024, y = cy + (ey * tilt_cos - ex * tilt_sin) / 1024;
        if (i) om_v1_line(px, py, x, y, line_colour | 0x8000u, pmod, z);
        px = x; py = y;
    }
    if (g_pop_fps) { /* the comet: once round every 4 s, a fading tail (ring()'s) */
        uint32_t along = om_v2_vblanks() % 240u, j;
        for (j = 0; j < 3; j++) {
            uint32_t point = (along / 10u + 24u - j) % 24u, tenths = along % 10u, sin_point = (point + 18u) % 24u;
            int cosine = k_cosine[point] + (k_cosine[(point + 1u) % 24u] - k_cosine[point]) * (int)tenths / 10;
            int sine = k_cosine[sin_point] + (k_cosine[(sin_point + 1u) % 24u] - k_cosine[sin_point]) * (int)tenths / 10;
            int ex = rx * cosine / 1024, ey = ry * sine / 1024;
            int x = cx + (ex * tilt_cos + ey * tilt_sin) / 1024, y = cy + (ey * tilt_cos - ex * tilt_sin) / 1024;
            om_v1_quad(x - (j == 0), y - (j == 0), x, y, pop_mix(bg, comet, j == 0 ? 255u : j == 1 ? 140u
                                                                 : 70u) | 0x8000u, 0,
                       pmod, z);
        }
    }
}

static void thin_frame(int x0, int y0, int x1, int y1, uint16_t c, int z)
{
    pop_quad(x0, y0, x1, y0, c, z);
    pop_quad(x0, y1, x1, y1, c, z);
    pop_quad(x0, y0 + 1, x0, y1 - 1, c, z);
    pop_quad(x1, y0 + 1, x1, y1 - 1, c, z);
}

/* centred in x0..x1 when it fits, else from x0 (a marquee when selected, a fade otherwise: pop_scroll_text) */
static void tile_text(om_ut *slot, uint32_t scroll[2], const char *s, int x0, int x1, int base, int sel, uint16_t fg,
                      uint16_t bg,
                      uint16_t vis, int z)
{
    int box_w = x1 - x0 + 1, w = om_uf_width(&om_face_small, s);
    if (w <= box_w) pop_text(slot, OM_FACE_SMALL, s, 0, fg, bg, vis, x0 + (box_w - w) / 2, base, 0);
    else if (sel) pop_scroll_text(slot, scroll, OM_FACE_SMALL, s, x0, x1, base, fg, bg, vis, z);
    else pop_text(slot, OM_FACE_SMALL, s, box_w, fg, bg, vis, x0, base, 0);
}

static void online_header(const om_pon *online, uint16_t vis)
{
    uint16_t bg = pop_header_bg(), on = online->m.online, pill = pop_mix(bg, on ? GREEN : g_style.txt, on ? 70 : 34),
        dot = on ? GREEN : g_style.dim;
    int pw, x1 = OM_PO_PILL_X1, x0, y0 = OM_PO_PILL_Y0, y1 = OM_PO_PILL_Y1;
    om_v1_sprite(OM_PO_LOGO_X, OM_PO_LOGO_Y, OM_VRAM_FOOTLOGO, OM_FOOTLOGO_W, OM_FOOTLOGO_H, 0, 0, Z_POP_ICON);
    om_ut_colors(&s_up, g_style.txt, bg, vis);
    om_ut_colors(&s_down, g_style.acc2, bg, vis);
    om_ut_draw(&s_up, OM_PO_MARK_X, OM_PO_MARK_Y0, 0, Z_POP_TEXT);
    om_ut_draw(&s_down, OM_PO_MARK_X, OM_PO_MARK_Y1, 0, Z_POP_TEXT);
    /* the orbit, right of the lockup, behind the pill */
    om_v1_clip(OM_PO_MARK_X + s_up.w + 10, BOX(PB_HDR)->y0 + 1, BOX(PB_HDR)->x1 - 1, OM_PO_HDR_Y1 - 1, Z_POP_CLIP);
    /* a level ring, behind the pill */
    orbit(214, 29, 96, 10, 0, pop_mix(bg, g_style.acc2, 90), g_style.txt, bg, OM_V1_CLIP, Z_POP_ORBIT);
    /* the pill: "ONLINE" with a green dot, or "OFFLINE" */
    om_ut_text(&s_label, OM_FACE_SMALL, on ? "ONLINE" : "OFFLINE", 0);
    pw = 6 + 5 + 4 + s_label.w + 6;
    x0 = x1 - pw + 1;
    pop_quad(x0 + 1, y0, x1 - 1, y1, pill, Z_POP_BAR);
    pop_quad(x0, y0 + 1, x1, y1 - 1, pill, Z_POP_BAR);
    pop_quad(x0 + 6, (y0 + y1) / 2 - 1, x0 + 10, (y0 + y1) / 2 + 1, dot, Z_POP_ICON);
    pop_quad(x0 + 7, (y0 + y1) / 2 - 2, x0 + 9, (y0 + y1) / 2 + 2, dot, Z_POP_ICON);
    om_ut_colors(&s_label, on ? g_style.txt : g_style.row, pill, vis);
    om_ut_draw_base(&s_label, x0 + 15, (y0 + y1 + 1) / 2 + om_face_small.mid, 0, Z_POP_TEXT);
}

static void connect_button(const om_pon *online, uint16_t vis)
{
    int sel = online->m.sel == 0, y0 = OM_PO_GO_Y0, y1 = OM_PO_GO_Y1, x0 = OM_PO_X0, x1 = OM_PO_X1;
    int orb_x = x0 + 4, orb_y = (y0 + y1 + 1) / 2 - OM_PO_ORB / 2, half = OM_PO_ORB / 2;
    /* a white mark */
    uint16_t bg = sel ? pop_bar_bg() : pop_mix(g_style.ov_eff, g_style.txt, 22), orb_bg = pop_mix(g_style.ov_eff,
                                                                      0x8000u, 120);
    pop_quad(x0, y0, x1, y1, bg, Z_POP_BAR);
    /* z: the fill (Z_POP_BAR), in front of it the frame and the emblem (Z_POP_ICON),
        then the mark and text (Z_POP_TEXT): no two
     * overlapping parts share a z (VDP1 sorts equal ones in no set order) */
    if (sel) {
        thin_frame(x0, y0, x1, y1, pop_mix(bg, g_style.acc2, 150 + breath() * 105u / 256u), Z_POP_ICON);
        pop_quad(x0, y0 + 1, x0 + 1, y1 - 1, g_style.acc2, Z_POP_TEXT);
    } else
        thin_frame(x0, y0, x1, y1, pop_mix(g_style.ov_eff, g_style.txt, 45), Z_POP_ICON);
    /* the emblem: the Aether mark (the loading footer's logo) on a rounded accent tile */
    pop_quad(orb_x + 2, orb_y, orb_x + OM_PO_ORB - 3, orb_y + OM_PO_ORB - 1, orb_bg, Z_POP_ICON);
    pop_quad(orb_x, orb_y + 2, orb_x + OM_PO_ORB - 1, orb_y + OM_PO_ORB - 3, orb_bg, Z_POP_ICON);
    pop_quad(orb_x + 1, orb_y + 1, orb_x + OM_PO_ORB - 2, orb_y + OM_PO_ORB - 2, orb_bg, Z_POP_ICON);
    /* its rim */
    if (sel)
        thin_frame(orb_x, orb_y, orb_x + OM_PO_ORB - 1, orb_y + OM_PO_ORB - 1, pop_mix(orb_bg, g_style.acc2, 110),
                   Z_POP_TEXT);
    om_v1_sprite(orb_x + half - OM_FOOTLOGO_W / 2, orb_y + half - OM_FOOTLOGO_H / 2, OM_VRAM_FOOTLOGO, OM_FOOTLOGO_W,
                 OM_FOOTLOGO_H, 0, 0, Z_POP_TEXT);
    /* its line, and an arrow at the right */
    pop_text(&s_title, OM_FACE_TITLE, om_po_title(&online->m), 0, g_style.txt, bg, vis, OM_PO_GO_TX,
         (y0 + y1 + 1) / 2 + om_face_title.mid, 0);
    {
        int tip_x = x1 - 10, tip_y = (y0 + y1 + 1) / 2;
        uint16_t arrow = (sel ? g_style.acc2 : g_style.dim) | 0x8000u;
        om_v1_line(tip_x - 3, tip_y - 4, tip_x, tip_y, arrow, 0, Z_POP_TEXT);
        om_v1_line(tip_x, tip_y, tip_x - 3, tip_y + 4, arrow, 0, Z_POP_TEXT);
        om_v1_line(tip_x - 4, tip_y - 4, tip_x - 1, tip_y, arrow, 0, Z_POP_TEXT);
        om_v1_line(tip_x - 1, tip_y, tip_x - 4, tip_y + 4, arrow, 0, Z_POP_TEXT);
    }
}

static void folder_tile(const om_pon *online, uint32_t t, uint16_t vis)
{
    int x0 = om_po_tile_x0(t), x1 = x0 + OM_PO_TILE_W - 1, y0 = OM_PO_TILE_Y0, y1 = OM_PO_TILE_Y1;
    int sel = online->m.sel == t + 1u, ready = om_po_ready(&online->m, t);
    int art_x = x0 + (OM_PO_TILE_W - OM_PO_ART) / 2, art_y = y0 + OM_PO_ART_DY;
    uint16_t bg = sel ? pop_bar_bg() : ready ? pop_mix(g_style.ov_eff, g_style.txt, 18) : pop_mix(g_style.ov_eff,
                                                                      0x8000u, 60);
    char count[16];
    pop_quad(x0, y0, x1, y1, bg, Z_POP_BAR);
    if (sel) {
        thin_frame(x0, y0, x1, y1, ready ? pop_mix(bg, g_style.acc2, 150 + breath() * 105u / 256u)
                   : pop_mix(bg, g_style.gold, 150), Z_POP_ICON);
        pop_quad(x0 + 1, y1 - 2, x1 - 1, y1 - 1, ready ? g_style.acc2 : g_style.gold, Z_POP_ICON);   /* the lit edge */
    } else
        thin_frame(x0, y0, x1, y1, pop_mix(g_style.ov_eff, g_style.txt, ready ? 45 : 28), Z_POP_ICON);
    if (online->art[t] != OM_PON_NONE && online->rows[t])          /* the folder's art, as far as it is read */
        om_v1_sprite(art_x, art_y, online->tex[t], OM_PO_ART, online->rows[t], 0, 0, Z_POP_ICON);
    if (online->art[t] == OM_PON_NONE || online->rows[t] < OM_PO_ART) {
        int well_y = online->art[t] == OM_PON_NONE ? art_y : art_y + online->rows[t];
        uint16_t well = pop_mix(bg, 0x8000u, 90);
        /* a soft pulse */
        if (online->art[t] == OM_PON_LOADING) well = pop_mix(well, g_style.txt, 10 + breath() * 24u / 256u);
        pop_quad(art_x, well_y, art_x + OM_PO_ART - 1, art_y + OM_PO_ART - 1, well, Z_POP_ICON);
        if (online->art[t] == OM_PON_NONE) { /* no art: the Aether mark in its orbit (inside the well) */
            orbit(art_x + OM_PO_ART / 2, art_y + OM_PO_ART / 2, 28, 9, 1, pop_mix(well, ready ? g_style.acc2
                                                                      : g_style.dim, 150), g_style.txt, well, 0,
                  Z_POP_TEXT);
            om_v1_sprite(art_x + (OM_PO_ART - OM_FOOTLOGO_W) / 2, art_y + (OM_PO_ART - OM_FOOTLOGO_H) / 2,
                         OM_VRAM_FOOTLOGO,
                         OM_FOOTLOGO_W, OM_FOOTLOGO_H, 0, 0, Z_POP_TEXT - 1);
        }
    }
    tile_text(&s_row[t], s_scroll[SCROLL_ROW + t], om_po_name[t], x0 + 4, x1 - 4, OM_PO_NAME_BASE, sel,
              ready ? (sel ? g_style.txt : g_style.row) : g_style.dim, bg, vis, Z_POP_MARQUEE - 2 * (int)t);
    om_po_count(&online->m, t, count);
    tile_text(&s_row_value[t], s_scroll[SCROLL_SIDE], count, x0 + 4, x1 - 4, OM_PO_COUNT_BASE, 0,
              ready ? (sel ? g_style.acc2 : g_style.dim) : pop_mix(bg, g_style.dim, 170), bg, vis, Z_POP_MARQUEE - 8);
}

void om_pd_online_draw(const om_pon *online, uint16_t vis, uint32_t frame)
{
    const char *note = om_po_note(&online->m);
    uint32_t t;
    int ready = !online->m.sel || om_po_ready(&online->m, online->m.sel - 1u), w;
    (void)frame;
    om_ut_budget_us(6000);
    pop_panel_to(OM_PO_HDR_Y1);
    online_header(online, vis);
    connect_button(online, vis);
    for (t = 0; t < OM_PO_NT; t++) folder_tile(online, t, vis);
    /* the note: what the selection does, or why a dimmed folder cannot open */
    w = om_uf_width(&om_face_small, note);
    pop_scroll_text(&s_message, s_scroll[SCROLL_TITLE], OM_FACE_SMALL, note, w < OM_PO_X1 - OM_PO_X0 + 1
                    ? (OM_PO_X0 + OM_PO_X1 + 1 - w) / 2
            : OM_PO_X0, OM_PO_X1, OM_PO_NOTE_BASE, ready ? g_style.row : g_style.gold, g_style.ov_eff, vis,
                Z_POP_MARQUEE - 10);
    pop_footer(PF_ONLINE, vis);
}

void om_pd_draw(om_pop_state *g, uint16_t vis, uint32_t frame)
{
    om_ut_budget_us(6000);                                        /* the list behind is still: the popup's frame */
    s_side_wide_used = 0;
    if (g->kind == OM_POP_CHEATS) draw_cheats(g, vis, frame);
    else if (g->kind == OM_POP_ABOUT) draw_about(g, vis);
    else draw_saves(g, vis, frame);
}
