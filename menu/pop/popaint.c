/* menu/pop/popaint.c -- what every popup is drawn with: its text slots, colours, panel, header, footer, list rows and
 * side panel. A slot re-rasterises only when its string changes (uitext.h). BSD-3-Clause. */
#include "popaint.h"
#include <string.h>
#include "anim.h"
#include "art.h"
#include "chedit.h"
#include "marquee.h"
#include "omlayout.h"
#include "remap.h"
#include "uiline.h"
#include "v1.h"
#include "vdp2theme.h"

pop_slots g_slot;
om_style g_pop_style;
uint32_t g_pop_fps;
uint16_t g_pop_vis;
uint32_t g_scroll[2 + N_ROWS + OM_PD_NSMQ][2];          /* a line's: its texture's key and its clock */
static uint32_t s_message_key, s_message_clock;
static int16_t s_scrolling_row;                         /* set at open: the image's .data never changes */
static uint32_t s_row_clock;
static int s_side_wide_used;                            /* this frame's side lines wider than the panel */

/* --- open --- */
#define POOL_START OM_VRAM_SAVER
#define POOL_END   OM_VRAM_VERTAG_L                     /* the version tag's LUT starts there */
static uint32_t s_pool, s_pool_end;
static void pool_swap(void) { om_ut_pool_swap(&s_pool, &s_pool_end); }

static om_ut *slot_of(int which, int i)
{   /* pgeom.h's PS_* */
    static om_ut *const k_slot[PS_N] = {
        [PS_LABEL] = &g_slot.label, [PS_TITLE] = &g_slot.title, [PS_METER] = &g_slot.meter, [PS_TAB] = g_slot.tab,
        [PS_ROW] = g_slot.row, [PS_RVAL] = g_slot.row_value, [PS_SIDE] = g_slot.side, [PS_SMQ] = g_slot.side_wide,
        [PS_FOOT] = g_slot.foot, [PS_BADGE] = g_slot.badge, [PS_MSG] = &g_slot.message, [PS_STAR] = &g_slot.star,
        [PS_UP] = &g_slot.up, [PS_DN] = &g_slot.down, [PS_BIG] = &g_slot.typed, [PS_ABY] = &g_slot.by,
        [PS_ALINK] = &g_slot.link, [PS_AHEAD] = &g_slot.heading, [PS_AROW] = g_slot.about_row };
    return k_slot[which] + i;
}

static int slot_make(void *ctx, int which, int i, int cap, int h)
{
    (void)ctx;
    return om_ut_alloc(slot_of(which, i), cap, h);
}

int pop_paint_open(const om_pop_req *req, int (*slots)(om_pd_slotfn make, void *ctx))
{
    int full;
    g_pop_style = *req->sty;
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

static uint8_t s_message_due;

void pop_paint_begin(uint16_t vis)
{
    om_ut_budget_us(6000);                              /* the menu behind is still: the frame is the popup's */
    g_pop_vis = vis;
    s_side_wide_used = 0;
    s_message_due = 0;
}

/* --- colours, quads, text --- */
uint16_t pop_mix(uint16_t under, uint16_t over, uint32_t t) { return om_ui_mix(under, over, t); }
uint16_t pop_tint(uint16_t over, uint32_t t) { return om_ui_mix(g_pop_style.ov_eff, over, t); }
uint16_t pop_header_bg(void) { return pop_tint(g_pop_style.acc, 70); }
uint16_t pop_bar_bg(void) { return pop_tint(g_pop_style.acc, 120); }

void pop_quad(int x0, int y0, int x1, int y1, uint16_t colour, int z)
{
    om_v1_quad(x0, y0, x1, y1, colour | 0x8000u, 0, 0, z);
}

static void in_colours(om_ut *slot, uint16_t fg, uint16_t bg, int x, int base)
{
    om_ut_colors(slot, fg, bg, g_pop_vis);
    om_ut_draw_base(slot, x, base, 0, Z_POP_TEXT);
}

void pop_text(om_ut *slot, int face, const char *s, int clip_w, uint16_t fg, uint16_t bg, int x, int base, int right)
{
    om_ut_text(slot, face, s, clip_w);
    in_colours(slot, fg, bg, right ? x + 1 - slot->w : x, base);
}

void pop_spaced_text(om_ut *slot, const char *s, uint16_t fg, uint16_t bg, int x, int base)
{
    om_ut_text_tracked(slot, OM_FACE_SMALL, s, OM_PD_TRACK8);
    in_colours(slot, fg, bg, x, base);
}

static void marquee(const om_ut *slot, const om_pbox *clip, int base, int box_w, uint32_t clock, int z)
{
    om_ut_marquee(slot, clip->x0, clip->x0, clip->x1, clip->y0, clip->y1, base,
                  om_marquee_off(clock, slot->full_w, box_w, g_pop_fps), om_marquee_period(slot->full_w, box_w), z);
}

void pop_scroll_text(om_ut *slot, uint32_t scroll[2], int face, const char *s, int x, int x1, int base, uint16_t fg,
                     uint16_t bg, int z)
{
    int box_w = x1 - x + 1;
    om_ut_text(slot, face, s, g_pop_fps ? -box_w : box_w);
    om_ut_colors(slot, fg, bg, g_pop_vis);
    if (slot->w > box_w) {
        int y = base - slot->asc;
        om_pbox clip = { (int16_t)x, (int16_t)y, (int16_t)x1, (int16_t)(y + slot->h - 1) };
        if (scroll[0] != slot->key) { scroll[0] = slot->key; scroll[1] = 0; }
        marquee(slot, &clip, base, box_w, scroll[1]++, z);
    } else
        om_ut_draw_base(slot, x, base, 0, Z_POP_TEXT);
}

/* --- words --- */
char *pop_cat(char *o, const char *s)
{
    strcpy(o, s);
    return o + strlen(o);
}

char *pop_cat_n(char *o, uint32_t n)
{
    om_ced_put_u(&o, n);
    *o = 0;
    return o;
}

char *pop_cat_count(char *o, uint32_t n, const char *one, const char *many)
{
    return pop_cat(pop_cat_n(o, n), n == 1u ? one : many);
}

char *pop_cat_max(char *o, const char *s, uint32_t max)
{
    while (max-- && *s) *o++ = *s++;
    *o = 0;
    return o;
}

char *pop_cat_quoted(char *o, const char *s, uint32_t max)
{
    return pop_cat(pop_cat_max(pop_cat(o, "\""), s, max), "\"");
}

const char *pop_keys(const char *tpl)
{
    static char s_keys[64];
    om_pd_keys(s_keys, sizeof s_keys, tpl);
    return s_keys;
}

/* --- the Aether orbit --- */
static const int16_t k_cosine[24] = { 1024, 989, 887, 724, 512, 265, 0, -265, -512, -724, -887, -989,
                                      -1024, -989, -887, -724, -512, -265, 0, 265, 512, 724, 887, 989 };

static int cosine_at(uint32_t point, uint32_t tenths)
{   /* between two points of the table */
    int here = k_cosine[point % 24u];
    return here + (k_cosine[(point + 1u) % 24u] - here) * (int)tenths / 10;
}

static void orbit_point(const pop_orbit *orbit, uint32_t point, uint32_t tenths, int *x, int *y)
{
    int tilt_cos = orbit->tilted ? 979 : 1024, tilt_sin = orbit->tilted ? 300 : 0;
    int ex = orbit->rx * cosine_at(point, tenths) / 1024;
    int ey = orbit->ry * cosine_at(point + 18u, tenths) / 1024;                    /* the sine */
    *x = orbit->cx + (ex * tilt_cos + ey * tilt_sin) / 1024;
    *y = orbit->cy + (ey * tilt_cos - ex * tilt_sin) / 1024;
}

void pop_orbit_draw(const pop_orbit *orbit)
{
    static const uint8_t k_tail[3] = { 255, 140, 70 };
    uint32_t i, along;
    int x, y, last_x = 0, last_y = 0;
    for (i = 0; i <= 24u; i++, last_x = x, last_y = y) {
        orbit_point(orbit, i, 0, &x, &y);
        if (i) om_v1_line(last_x, last_y, x, y, orbit->line | 0x8000u, orbit->pmod, orbit->z);
    }
    if (!g_pop_fps) return;
    along = om_v2_vblanks() % 240u;                     /* not the frame count: held frames would slow it */
    for (i = 0; i < 3u; i++) {
        int first = i == 0;
        orbit_point(orbit, along / 10u + 24u - i, along % 10u, &x, &y);
        om_v1_quad(x - first, y - first, x, y, pop_mix(orbit->under, orbit->comet, k_tail[i]) | 0x8000u, 0, orbit->pmod,
                   orbit->comet_z);
    }
}

/* --- the panel, its header and footer --- */
void pop_panel_to(int header_y1)
{
    const om_pbox *panel = BOX(PB_PANEL), *header = BOX(PB_HDR), *foot = BOX(PB_FOOT);
    uint16_t edge = pop_tint(g_pop_style.txt, 70);
    pop_quad(panel->x0 + 1, panel->y0 + 1, panel->x1 - 1, panel->y1 - 1, g_pop_style.ov_eff, Z_POP_BODY);
    pop_quad(panel->x0, panel->y0, panel->x1, panel->y0, edge, Z_POP_BODY);
    pop_quad(panel->x0, panel->y1, panel->x1, panel->y1, edge, Z_POP_BODY);
    pop_quad(panel->x0, panel->y0, panel->x0, panel->y1, edge, Z_POP_BODY);
    pop_quad(panel->x1, panel->y0, panel->x1, panel->y1, edge, Z_POP_BODY);
    pop_quad(header->x0, header->y0, header->x1, header_y1, pop_header_bg(), Z_POP_HEADER);
    pop_quad(header->x0, header_y1 + 1, header->x1, header_y1 + 1, pop_tint(g_pop_style.acc2, 90), Z_POP_HEADER);
    pop_quad(foot->x0, foot->y0 - 1, foot->x1, foot->y0 - 1, pop_tint(g_pop_style.txt, 40), Z_POP_HEADER);
}

void pop_panel(void) { pop_panel_to(BOX(PB_HDR)->y1); }

static void header_cover(uint16_t bg)
{
    const om_pbox *box = BOX(PB_COVER);
    uint32_t tex;
    int w, h, tall;
    if (!om_art_loading() && om_art_hero(&tex, &w, &h, &tall)) {
        if (tall) om_v1_scaled(box->x0, box->y0, box->x0 + 20, box->y1, tex, w, h, 0, 0, 0, Z_POP_ICON);
        else om_v1_scaled(box->x0, box->y0 + 4, box->x1, box->y0 + 27, tex, w, h, 0, 0, 0, Z_POP_ICON);
    } else {
        pop_quad(box->x0, box->y0, box->x1, box->y1, pop_mix(bg, g_pop_style.txt, 60), Z_POP_ICON);
        pop_quad(box->x0 + 2, box->y0 + 2, box->x1 - 2, box->y1 - 2, pop_mix(bg, POP_BLACK, 128), Z_POP_ICON - 1);
    }
}

static void header_orbit(uint16_t bg, int title_end)
{   /* clipped below the meter's row and right of the title: it never crosses text */
    const om_pbox *header = BOX(PB_HDR);
    pop_orbit orbit = { header->x1 - 70, header->y0 + 27, 88, 16, 1, pop_mix(bg, g_pop_style.acc2, 70), g_pop_style.txt, bg,
                        OM_V1_CLIP, Z_POP_ORBIT, Z_POP_ORBIT - 1 };
    om_v1_clip(title_end, BOX(PB_METER_T)->y1 + 2, header->x1, header->y1 - 1, Z_POP_CLIP);
    pop_orbit_draw(&orbit);
}

void pop_header(const om_pop_state *g, const char *label, const char *title)
{
    const om_pbox *label_box = BOX(PB_LABEL), *title_box = BOX(PB_TITLE);
    uint16_t bg = pop_header_bg();
    int title_w = title_box->x1 - title_box->x0 + 1;
    if (g->kind != OM_POP_SAVES_ALL) header_cover(bg);
    pop_spaced_text(&g_slot.label, label, g_pop_style.acc2, bg, label_box->x0, pop_base(label_box->y0));
    if (!title) title = g->req.title[0] ? g->req.title : "Every game";
    pop_scroll_text(&g_slot.title, g_scroll[SCROLL_TITLE], OM_FACE_TITLE, title, title_box->x0, title_box->x1,
                    title_box->y0 + 1 + om_face_title.asc, g_pop_style.txt, bg, Z_POP_MARQUEE - 4);
    header_orbit(bg, title_box->x0 + (g_slot.title.w < title_w ? g_slot.title.w : title_w) + 8);
}

void pop_meter(const char *words, uint32_t used, uint32_t total, uint16_t bar_colour)
{
    const om_pbox *box = BOX(PB_METER_T), *bar = BOX(PB_METER_B);
    uint16_t bg = pop_header_bg();
    int x0 = BOX(PB_LABEL)->x0 + g_slot.label.w + 6;
    uint32_t fill_w;
    if (x0 < box->x0) x0 = box->x0;
    pop_text(&g_slot.meter, OM_FACE_SMALL, words, box->x1 - x0 + 1, g_pop_style.txt, bg, box->x1, pop_base(box->y0), 1);
    if (!total) return;
    fill_w = (uint32_t)(bar->x1 - bar->x0 + 1) * (used > total ? total : used) / total;
    pop_quad(bar->x0, bar->y0, bar->x1, bar->y1, pop_mix(bg, POP_BLACK, 110), Z_POP_BAR);
    if (fill_w) pop_quad(bar->x0, bar->y0, bar->x0 + (int)fill_w - 1, bar->y1, bar_colour, Z_POP_BAR - 1);
}

/* OK, Back: key - 1 is its action; X Y Z, Page up/down: key is the action */
_Static_assert((int)OM_PDK_BACK - 1 == (int)OM_ACT_BACK && (int)OM_PDK_X == (int)OM_ACT_FAV &&
               (int)OM_PDK_Z == (int)OM_ACT_FILTER && (int)OM_PDK_PGDN == (int)OM_ACT_PGDN, "OM_PDK_*, OM_ACT_*");
static const om_icon *key_badge(uint8_t key)
{
    return key ? om_act_badge(key <= OM_PDK_BACK ? (uint8_t)(key - 1) : key) : 0;
}

static int footer_hint(int i, const om_pd_hint *hint, int x, int right)
{   /* its badge and label at x, or ending at right (right > 0); returns the next one's x */
    const om_pbox *box = BOX(PB_FOOT);
    const om_icon *icon = key_badge(hint->key);
    om_ut *badge = &g_slot.badge[i], *label = &g_slot.foot[i];
    uint32_t icon_key = (uint32_t)(uintptr_t)icon;
    if (hint->label[0]) om_ut_text(label, OM_FACE_SMALL, hint->label, 0);
    if (icon) {
        if (badge->key != icon_key) {
            badge->h = icon->h;
            om_ut_icon(badge, icon);
            badge->key = icon_key;
        }
        om_ut_badge_colors(badge, g_pop_style.ov_eff, pop_tint(g_pop_style.txt, 210), g_pop_style.ov_eff);
    }
    if (right) x = right - label->w - (icon ? badge->w + 3 : 0);
    if (icon) { om_ut_draw(badge, x, box->y0 + 2, 0, Z_POP_TEXT); x += badge->w + 3; }
    if (!hint->label[0]) return x;
    in_colours(label, g_pop_style.row, g_pop_style.ov_eff, x, pop_base(box->y0));
    return x + label->w + 9;
}

void pop_footer(int which)
{
    const om_pbox *box = BOX(PB_FOOT);
    const om_pd_footer *foot = &om_pd_footers[which];
    int i, x = box->x0 + 4;
    for (i = 0; i < foot->n && i < N_FOOT; i++) x = footer_hint(i, &foot->left[i], x, 0);
    if (i < N_FOOT) footer_hint(i, &foot->right, 0, box->x1 - 4);
}

int pop_message_due(void) { return s_message_due; }

void pop_message(const char *words, uint16_t colour)
{
    const om_pbox *box = BOX(PB_FOOT);
    om_ut *slot = &g_slot.message;
    int box_w = box->x1 - box->x0 - 7, base = pop_base(box->y0);
    s_message_due = om_ut_text(slot, OM_FACE_SMALL, words, g_pop_fps ? -box_w : box_w) < 0;
    om_ut_colors(slot, colour, g_pop_style.ov_eff, g_pop_vis);
    if (slot->key != s_message_key) { s_message_key = slot->key; s_message_clock = 0; }
    if (slot->full_w > box_w && slot->w == slot->full_w) {
        om_pbox clip = { (int16_t)(box->x0 + 4), box->y0, (int16_t)(box->x0 + 4 + box_w), box->y1 };
        marquee(slot, &clip, base, box_w, s_message_clock++, Z_POP_MARQUEE);
    } else
        om_ut_draw_base(slot, box->x0 + 4, base, 0, Z_POP_TEXT);
}

/* --- a list's rows --- */
pop_row pop_row_bar(const om_pbox *list, int i, int item, int sel)
{
    pop_row row = { item % N_ROWS, list->y0 + i * OM_PD_ROW_H, sel, g_pop_style.ov_eff };
    if (sel) {
        row.bg = pop_bar_bg();
        pop_quad(list->x0, row.y, list->x1, row.y + OM_PD_ROW_H - 1, row.bg, Z_POP_BAR);
        pop_quad(list->x0, row.y, list->x0 + 1, row.y + OM_PD_ROW_H - 1, g_pop_style.acc2, Z_POP_BAR - 1);
    }
    return row;
}

void pop_row_name(const pop_row *row, const char *s, int x, int x1, uint16_t fg)
{   /* the selected row's is a marquee when wider than its box, the others fade at its edge */
    static uint32_t s_scrolling_key;
    om_ut *slot = &g_slot.row[row->slot];
    int box_w = x1 - x + 1, base = pop_base(row->y);
    om_ut_text(slot, OM_FACE_SMALL, s, row->sel && g_pop_fps ? -box_w : box_w);
    om_ut_colors(slot, fg, row->bg, g_pop_vis);
    if (row->sel && slot->full_w > box_w && slot->w == slot->full_w) {
        om_pbox clip = { (int16_t)x, (int16_t)(base - om_face_small.asc), (int16_t)x1,
                         (int16_t)(base + om_face_small.desc) };
        if (s_scrolling_row != row->slot || s_scrolling_key != slot->key) {
            s_scrolling_row = (int16_t)row->slot;
            s_scrolling_key = slot->key;
            s_row_clock = 0;
        }
        marquee(slot, &clip, base, box_w, s_row_clock++, Z_POP_MARQUEE - 2);
    } else
        om_ut_draw_base(slot, x, base, 0, Z_POP_TEXT);
}

void pop_row_value(const pop_row *row, const char *s, int x1, uint16_t fg)
{
    pop_text(&g_slot.row_value[row->slot], OM_FACE_SMALL, s, 0, fg, row->bg, x1, pop_base(row->y), 1);
}

void pop_note(const char *s, const om_pbox *list)
{
    pop_scroll_text(&g_slot.row[0], g_scroll[SCROLL_ROW], OM_FACE_SMALL, s, list->x0 + 6, list->x1 - 5,
                    pop_base(list->y0 + 1), g_pop_style.dim, g_pop_style.ov_eff, Z_POP_MARQUEE - 6);
}

void pop_scroll_thumb(const om_pbox *list, uint32_t top, uint32_t n, uint32_t shown)
{
    int height = list->y1 - list->y0 + 1;
    if (n <= shown) return;
    if (top + shown > n) top = n - shown;
    pop_quad(list->x1 - 1, list->y0 + height * (int)top / (int)n, list->x1,
             list->y0 + height * (int)(top + shown) / (int)n - 1, g_pop_style.dim, Z_POP_BAR);
}

/* --- the side panel --- */
void pop_side_open(pop_side *side, int box)
{
    const om_pbox *at = BOX(box);
    side->box = at;
    side->y = at->y0 + 2;
    side->n = 0;
    pop_quad(at->x0 - 3, at->y0, at->x0 - 3, at->y1, pop_tint(g_pop_style.txt, 40), Z_POP_BAR);
}

int pop_side_fits(const pop_side *side) { return side->n < N_SIDE && side->y + OM_PD_ROW_H - 1 <= side->box->y1; }

void pop_side_title(pop_side *side, const char *s, uint16_t fg)
{
    if (!pop_side_fits(side)) return;
    pop_spaced_text(&g_slot.side[side->n++], s, fg, g_pop_style.ov_eff, side->box->x0 + 4, pop_base(side->y));
    side->y += OM_PD_ROW_H;
}

void pop_side_line(pop_side *side, const char *s, uint16_t fg)
{
    om_ut *slot = &g_slot.side[side->n];
    int x = side->box->x0 + 4, box_w = side->box->x1 - side->box->x0 - 7, base = pop_base(side->y);
    int wide = s_side_wide_used;
    if (!pop_side_fits(side)) return;
    side->n++;
    if (g_pop_fps && wide < OM_PD_NSMQ && om_uf_width(&om_face_small, s) > box_w) {
        pop_scroll_text(&g_slot.side_wide[wide], g_scroll[SCROLL_SIDE + wide], OM_FACE_SMALL, s, x, x + box_w - 1, base,
                        fg, g_pop_style.ov_eff, Z_POP_MARQUEE - 12 - 2 * wide);
        s_side_wide_used++;
    } else
        pop_text(slot, OM_FACE_SMALL, s, box_w, fg, g_pop_style.ov_eff, x, base, 0);
    side->y += OM_PD_ROW_H;
}

void pop_side_wrap(pop_side *side, const char *s, uint16_t fg)
{
    char first[64], second[64];
    int lines = om_title_wrap(&om_face_small, s, side->box->x1 - side->box->x0 - 7, first, sizeof first, second,
                              sizeof second);
    pop_side_line(side, first, fg);
    if (lines > 1) pop_side_line(side, second, fg);
}
