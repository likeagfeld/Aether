/* menu/pop/popaint.c -- what every popup is drawn with: its text slots, colours, panel, header, footer, list rows and
 * side panel. A slot re-rasterises only when its string changes (uitext.h). BSD-3-Clause. */
#include "popaint.h"
#include <string.h>
#include "anim.h"
#include "art.h"
#include "marquee.h"
#include "omlayout.h"
#include "remap.h"
#include "uiline.h"
#include "v1.h"
#include "vdp2theme.h"

pop_slots g_slot;
om_style g_style;
uint32_t g_pop_fps;
uint32_t g_scroll[2 + N_ROWS + OM_PD_NSMQ][2];               /* a line's: its texture's key and its clock */
static uint32_t s_pool, s_pool_end;
static uint32_t s_message_key, s_message_clock, s_row_clock;
static int16_t s_scrolling_row;                         /* set at open: the image's .data never changes */

#define POOL_START OM_VRAM_SAVER
#define POOL_END OM_VRAM_VERTAG_L              /* the saver / boot range ends where the version tag's LUT starts */

static void pool_swap(void) { om_ut_pool_swap(&s_pool, &s_pool_end); }

static int slot_make(void *ctx, int which, int i, int cap, int h)
{   /* om_pd_slots' slot -> ours */
    static om_ut *const single[PS_N] = { [PS_LABEL] = &g_slot.label, [PS_TITLE] = &g_slot.title,
                                         [PS_METER] = &g_slot.meter,
                                      [PS_MSG] = &g_slot.message, [PS_STAR] = &g_slot.star, [PS_UP] = &g_slot.up,
                                          [PS_DN] = &g_slot.down,
                                      [PS_BIG] = &g_slot.typed, [PS_ABY] = &g_slot.by, [PS_ALINK] = &g_slot.link,
                                          [PS_AHEAD] = &g_slot.heading };
    om_ut *made = which == PS_TAB ? &g_slot.tab[i] : which == PS_ROW ? &g_slot.row[i] : which == PS_RVAL
        ? &g_slot.row_value[i]
        : which == PS_SIDE ? &g_slot.side[i]
             : which == PS_SMQ ? &g_slot.side_wide[i] : which == PS_FOOT ? &g_slot.foot[i] : which == PS_BADGE
                 ? &g_slot.badge[i]
             : which == PS_AROW ? &g_slot.about_row[i] : single[which];
    (void)ctx;
    return om_ut_alloc(made, cap, h);
}
int pop_paint_open(const om_pop_req *req, int (*slots)(om_pd_slotfn make, void *ctx))
{
    int full;
    g_style = *req->sty;
    g_pop_fps = req->fps;
    s_scrolling_row = -1;
    s_pool = POOL_START;
    s_pool_end = POOL_END;
    pool_swap();
    full = slots(slot_make, 0);
    pool_swap();
    return full ? OM_E_FULL : 0;
}

uint32_t pop_vram(uint32_t bytes)
{
    uint32_t at = (s_pool + 31u) & ~31u;
    if (at + bytes > POOL_END) return 0;
    s_pool = at + ((bytes + 31u) & ~31u);
    return at;
}


uint16_t pop_mix(uint16_t a, uint16_t b, uint32_t t) { return om_ui_mix(a, b, t); }

uint16_t pop_header_bg(void) { return pop_mix(g_style.ov_eff, g_style.acc, 70); }

uint16_t pop_bar_bg(void) { return pop_mix(g_style.ov_eff, g_style.acc, 120); }

void pop_quad(int x0, int y0, int x1, int y1, uint16_t c, int z) { om_v1_quad(x0, y0, x1, y1, c | 0x8000u, 0, 0,
                                                                      z); }

/* rasterise (clipw > 0: cut with a fade at clipw px) and draw with the baseline at base; right: x is the right edge */
void pop_text(om_ut *slot, int face, const char *s, int clipw, uint16_t fg, uint16_t bg, uint16_t vis, int x,
                 int base, int right)
{
    om_ut_text(slot, face, s, clipw);
    om_ut_colors(slot, fg, bg, vis);
    om_ut_draw_base(slot, right ? x + 1 - slot->w : x, base, 0, Z_POP_TEXT);
}

void pop_spaced_text(om_ut *slot, const char *s, uint16_t fg, uint16_t bg, uint16_t vis, int x, int base)
{
    om_ut_text_tracked(slot, OM_FACE_SMALL, s, OM_PD_TRACK8);
    om_ut_colors(slot, fg, bg, vis);
    om_ut_draw_base(slot, x, base, 0, Z_POP_TEXT);
}

/* a printed line (not a list row) in slot t, x..x1 with the baseline at base: whole, and a marquee when wider (k: its
 * texture's key and its clock; z its own); with Animations Off, or wider than the slot, cut with a fade at x1 */
void pop_scroll_text(om_ut *slot, uint32_t scroll[2], int face, const char *s, int x, int x1, int base,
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
            int sine = k_cosine[sin_point] + (k_cosine[(sin_point + 1u) % 24u] - k_cosine[sin_point])
                                            * (int)tenths / 10;
            int ex = rx * cosine / 1024, ey = ry * sine / 1024;
            int x = cx + (ex * 979 + ey * 300) / 1024, y = cy + (ey * 979 - ex * 300) / 1024;
            uint16_t dot = pop_mix(pop_header_bg(), g_style.txt, j == 0 ? 255u : j == 1 ? 140u : 70u);
            om_v1_quad(x - (j == 0), y - (j == 0), x, y, dot | 0x8000u, 0, OM_V1_CLIP, Z_POP_ORBIT - 1);
        }
    }
}

void pop_panel_to(int hdr_y1)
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

void pop_panel(void) { pop_panel_to(BOX(PB_HDR)->y1); }

void pop_header(const om_pop_state *g, const char *label, const char *title, const char *meter, uint32_t used,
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
    pop_spaced_text(&g_slot.label, label, g_style.acc2, bg, vis, lx = label_box->x0, pop_base(label_box->y0));
    {   /* the game's name: a marquee when wider than its box */
        int title_w = title_box->x1 - title_box->x0 + 1;
        pop_scroll_text(&g_slot.title, g_scroll[SCROLL_TITLE], OM_FACE_TITLE, title ? title : g->req.title[0]
                        ? g->req.title
                        : "Every game",
                title_box->x0, title_box->x1, title_box->y0 + 1 + om_face_title.asc, g_style.txt, bg, vis,
                    Z_POP_MARQUEE - 4);
        header_orbit(frame, title_box->x0 + (g_slot.title.w < title_w ? g_slot.title.w : title_w) + 8);
    }
    if (meter) {
        /* never under the label */
        int x0 = label_box->x0 + g_slot.label.w + 6 > meter_box->x0 ? label_box->x0 + g_slot.label.w + 6
            : meter_box->x0;
        pop_text(&g_slot.meter, OM_FACE_SMALL, meter, meter_box->x1 - x0 + 1, g_style.txt, bg, vis, meter_box->x1,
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

void pop_footer(int which, uint16_t vis)
{   /* badges and their labels from the left; the last one right-aligned */
    const om_pbox *box = BOX(PB_FOOT);
    int x = box->x0 + 4, i, k = 0, base = box->y0 + 1 + om_face_small.asc, rx;
    uint16_t bg = g_style.ov_eff;
    const om_pd_footer *foot = &om_pd_footers[which];
    int n_left = foot->n;
    for (i = 0; i < n_left + 1 && k < N_FOOT; i++, k++) {
        const om_pd_hint *hint = i < n_left ? &foot->left[i] : &foot->right;
        const om_icon *icon = key_badge(hint->key);
        om_ut *badge_slot = &g_slot.badge[k], *label = &g_slot.foot[k];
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

void pop_message(const char *words, uint16_t colour, uint16_t vis)
{   /* in place of the hints; a marquee when wider than the footer */
    const om_pbox *box = BOX(PB_FOOT);
    int box_w = box->x1 - box->x0 - 7, base = box->y0 + 1 + om_face_small.asc;
    om_ut_text(&g_slot.message, OM_FACE_SMALL, words, g_pop_fps ? -box_w : box_w);
    om_ut_colors(&g_slot.message, colour, g_style.ov_eff, vis);
    if (g_slot.message.key != s_message_key) { s_message_key = g_slot.message.key; s_message_clock = 0; }
    if (g_slot.message.full_w > box_w && g_slot.message.w == g_slot.message.full_w) {
        int32_t period = om_marquee_period(g_slot.message.full_w, box_w), off = om_marquee_off(s_message_clock++,
                                                                      g_slot.message.full_w, box_w, g_pop_fps);
        om_ut_marquee(&g_slot.message, box->x0 + 4, box->x0 + 4, box->x0 + 4 + box_w, box->y0, box->y1, base, off,
                      period,
                      Z_POP_MARQUEE);
    } else
        om_ut_draw_base(&g_slot.message, box->x0 + 4, base, 0, Z_POP_TEXT);
}

/* a list row's bar (the Launch Options panel's: a lit left edge) */
uint16_t pop_row_bar(int x0, int x1, int y, int sel)
{
    if (!sel) return g_style.ov_eff;
    pop_quad(x0, y, x1, y + OM_PD_ROW_H - 1, pop_bar_bg(), Z_POP_BAR);
    pop_quad(x0, y, x0 + 1, y + OM_PD_ROW_H - 1, g_style.acc2, Z_POP_BAR - 1);
    return pop_bar_bg();
}

/* a row's name: the selected one scrolls when wider than its box, the others fade at its edge */
void pop_row_name(int i, const char *s, int x, int x1, int base, int sel, uint16_t fg, uint16_t bg, uint16_t vis)
{
    om_ut *slot = &g_slot.row[i];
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

void pop_row_value(int i, const char *value, uint16_t fg, uint16_t bg, int x1, int y, uint16_t vis)
{
    om_ut_text(&g_slot.row_value[i], OM_FACE_SMALL, value, 0);
    om_ut_colors(&g_slot.row_value[i], fg, bg, vis);
    om_ut_draw_base(&g_slot.row_value[i], x1 - g_slot.row_value[i].w, pop_base(y), 0, Z_POP_TEXT);
}

/* an empty list's note in row 0's slot (an error can run long), from 6 px into the list to 4 px before its edge */
void pop_note(const char *s, const om_pbox *list, uint16_t fg, uint16_t vis)
{
    pop_scroll_text(&g_slot.row[0], g_scroll[SCROLL_ROW], OM_FACE_SMALL, s, list->x0 + 6, list->x1 - 5,
                    pop_base(list->y0 + 1), fg, g_style.ov_eff, vis,
            Z_POP_MARQUEE - 6);
}

void pop_scroll_thumb(const om_pbox *list, uint32_t top, uint32_t n, uint32_t rows)
{   /* a list's scroll thumb at its right edge, when it scrolls */
    int height = list->y1 - list->y0 + 1;
    if (n <= rows) return;
    if (top + rows > n) top = n - rows;                         /* never past the list box */
    pop_quad(list->x1 - 1, list->y0 + height * (int)top / (int)n, list->x1,
             list->y0 + height * (int)(top + rows) / (int)n - 1, g_style.dim, Z_POP_BAR);
}

static int s_side_wide_used;                         /* this frame's wide side lines (om_pd_draw zeroes it) */
void pop_side_begin(void) { s_side_wide_used = 0; }


int pop_side_line(pop_side *side, const char *s, uint16_t fg, int track)
{
    om_ut *slot;
    int box_w = side->b->x1 - side->b->x0 - 7;
    if (side->n >= N_SIDE || side->y + OM_PD_ROW_H - 1 > side->b->y1) return 0;
    slot = &g_slot.side[side->n++];
    if (track) pop_spaced_text(slot, s, fg, g_style.ov_eff, side->vis, side->b->x0 + 4, pop_base(side->y));
    else if (g_pop_fps && s_side_wide_used < OM_PD_NSMQ && om_uf_width(&om_face_small,
                                                                      s) > box_w) { /* wider than the panel */
        pop_scroll_text(&g_slot.side_wide[s_side_wide_used], g_scroll[SCROLL_SIDE + s_side_wide_used], OM_FACE_SMALL, s,
                        side->b->x0 + 4, side->b->x0 + 3 + box_w, pop_base(side->y),
                fg, g_style.ov_eff, side->vis, Z_POP_MARQUEE - 12 - 2 * s_side_wide_used);
        s_side_wide_used++;
    } else pop_text(slot, OM_FACE_SMALL, s, box_w, fg, g_style.ov_eff, side->vis, side->b->x0 + 4, pop_base(side->y),
                    0);
    side->y += OM_PD_ROW_H;
    return 1;
}

void pop_side_wrap(pop_side *side, const char *s, uint16_t fg)
{
    char first[64], second[64];
    int n = om_title_wrap(&om_face_small, s, side->b->x1 - side->b->x0 - 7, first, sizeof first, second, sizeof second);
    pop_side_line(side, first, fg, 0);
    if (n > 1) pop_side_line(side, second, fg, 0);
}

void pop_divider(const om_pbox *side_box)
{
    pop_quad(side_box->x0 - 3, side_box->y0, side_box->x0 - 3, side_box->y1, pop_mix(g_style.ov_eff, g_style.txt, 40),
             Z_POP_BAR);
}

const char *pop_keys(const char *tpl)
{   /* one at a time: the buffer is shared */
    static char b[64];
    om_pd_keys(b, sizeof b, tpl);
    return b;
}
