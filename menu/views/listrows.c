/* menu/views/listrows.c -- the rows of the list, the cursor, the scrolling, the favourite star. BSD-3-Clause. */
#include <string.h>
#include "listrows.h"
#include "anim.h"
#include "audio.h"
#include "browse.h"
#include "card.h"
#include "discset.h"
#include "drive.h"
#include "frame.h"
#include "frametime.h"
#include "gamedata.h"
#include "gamesdb.h"
#include "info.h"
#include "layout.h"
#include "libidx.h"
#include "marquee.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "persist.h"
#include "plist.h"
#include "sd.h"
#include "status.h"
#include "style.h"
#include "tree.h"
#include "uifont.h"
#include "uiline.h"
#include "uitext.h"
#include "uiview.h"
#include "v1.h"
#include "viewstate.h"

#define NSLOT 12                 /* rows top-2 .. top+9: 8 visible, one sliding in at each end, one prefetched */
#define LIST_SLIDE 60            /* px a new list slides in from on folder enter / back */
/* Row slots always hold the plain (item-face, fade-cut) look, keyed by item number mod NSLOT; a slot is
 * rewritten only for an item two or more rows off screen, so VDP1 never reads a row texture while it changes. */
typedef struct { om_ut title, flag; int32_t item; uint8_t has_flag, discs; } row_slot;   /* discs: a set's, else 0 */
static row_slot s_row[NSLOT];
static uint8_t s_selected_discs;               /* as row_slot's */
static om_ut2 s_selected_text;
static int32_t s_selected_item = -1;
static om_ut s_selected_flag;
static om_ut s_icon_folder[2], s_icon_star[2], s_icon_globe[2];   /* plain, on the cursor's bar */
static om_tween s_cursor_y, s_scroll_y, s_list_x, s_list_fade, s_star_pop, s_scrollbar_y;
static uint32_t s_marquee_row;   /* frames since the cursor came to the row */
static int32_t s_star_item = -1;
static uint8_t s_star_add;
static uint16_t s_last_top, s_last_cur;

static uint16_t list_fade(void)
{
    uint16_t f = (uint16_t)om_tween_value(&s_list_fade);
    return f < g_content_in ? f : g_content_in;
}

enum { FEWEST_DISCS = 2, MOST_DISCS = 9 };
static om_ut s_pill_digit[MOST_DISCS - FEWEST_DISCS + 1], s_pill_word;

#define PILL_PAD 3                                        /* discset.h OM_DS_PILL_W's pads */

static om_ut *pill_digit(uint32_t discs)
{
    char dg[2];
    om_ut *d = &s_pill_digit[discs - FEWEST_DISCS];
    dg[0] = (char)('0' + discs); dg[1] = 0;
    (void)om_ut_text(d, OM_FACE_SMALL, dg, 0);
    return d;
}

static int disc_pill_w(uint32_t discs) { return OM_DS_PILL_W(pill_digit(discs)->w, s_pill_word.w); }

/* the box a row's name of name_w px is cut and marqueed in (a set row's pill at its right, discset.h om_ds_name_box);
 * -1: no pill, the whole box */
static OM_COLD int name_box(uint32_t discs, int name_w, int bw)
{
    return discs >= FEWEST_DISCS && discs <= MOST_DISCS ? om_ds_name_box(bw, name_w, disc_pill_w(discs)) : -1;
}

static OM_COLD int row_text_w(uint32_t discs, int bw)
{
    int b = name_box(discs, bw, bw);
    return b < 0 ? bw : b;
}

static OM_COLD void draw_disc_pill(uint32_t discs, int x1, int y, uint16_t fade)
{   /* right-aligned at x1, a 10 px band in the 14 px row */
    uint16_t fill = om_ui_mix(g_style.list_eff, g_style.txt, 56);
    om_ut *d = pill_digit(discs);
    int x0 = x1 - disc_pill_w(discs) + 1, base = y + 7 + om_face_small.mid;
    om_v1_quad(x0, y + 3, x1, y + 10, fill, 0, OM_V1_CLIP, Z_SCROLL);
    om_ut_colors(d, g_style.txt, fill, fade);
    om_ut_colors(&s_pill_word, g_style.txt, fill, fade);
    om_ut_draw_base(d, x0 + PILL_PAD, base, OM_V1_CLIP, Z_ROWS);
    om_ut_draw_base(&s_pill_word, x0 + PILL_PAD + d->w + 3, base, OM_V1_CLIP, Z_ROWS);
}

void rows_invalidate(void)
{
    uint32_t i;
    for (i = 0; i < NSLOT; i++)
        s_row[i].item = -1;
    s_selected_item = -1;
}

OM_COLD void rows_recolour(void)
{
    int i;
    for (i = 0; i < NSLOT; i++) s_row[i].title.lut_ok = s_row[i].flag.lut_ok = 0;
    rows_invalidate();
}

static row_slot *row_slot_of(uint32_t item) { return &s_row[item % NSLOT]; }

static int row_text(const om_card *c, uint32_t i, char *buf, uint32_t cap, int *game)
{
    uint16_t n;
    const om_item *it = &om_browse_items(&g_list, &n)[i];
    *game = it->kind == OM_IT_GAME;
    row_label(c, it, buf, cap);
    return *game ? OM_B_ROW_TITLE : OM_B_ROW_FTITLE;
}

static const om_flag *flag_of(const om_card *c, const om_item *it)
{
    om_lib_entry e;
    om_game g;
    if (it->kind != OM_IT_GAME)
        return 0;
    return om_flag_for(om_primary_area(&e, game_lookup(c, it->idx, &e, &g) ? &g : NULL, om_info_find(it->idx)));
}

static int row_prepare(const om_card *c, uint32_t i, uint16_t fade)
{   /* the plain look of item i in its slot; 0 when the frame's raster budget is spent */
    uint16_t n;
    const om_item *it = &om_browse_items(&g_list, &n)[i];
    row_slot *r = row_slot_of(i);
    char buf[160];
    int game, box = row_text(c, i, buf, sizeof buf, &game);
    const om_flag *fl;
    uint32_t discs = game ? set_disc_count(c, it->idx) : 0;
    if (om_ut_text(&r->title, OM_FACE_ITEM, buf, row_text_w(discs, om_box_w(box))) < 0)
        return 0;
    r->title.lut_ok = 0;
    om_ut_colors(&r->title, it->kind == OM_IT_HEAD ? g_style.acc2 : game ? g_style.row : g_style.txt, g_style.list_eff,
                 fade);
    r->has_flag = 0;
    if ((fl = flag_of(c, it)) != 0) {
        om_ut_flag(&r->flag, fl);
        om_ut_flag_colors(&r->flag, fl, g_style.list_eff, fade);
        r->has_flag = 1;
    }
    r->discs = (uint8_t)discs;
    r->item = (int32_t)i;
    return 1;
}

static uint16_t bar_colour_at(int x)
{
    return om_c555_mix(g_style.bar_l, g_style.bar_r, (uint32_t)(x - OM_BX(BAR)->x0) * 256u / 172u);
}

void prepare_selected(const om_card *c, int full)
{
    char buf[160];
    int game, box;
    if (!om_browse_selected(&g_list))
        return;
    box = row_text(c, g_list.cur, buf, sizeof buf, &game);
    if ((int32_t)g_list.cur != s_selected_item) {
        uint32_t discs = game ? set_disc_count(c, om_browse_selected(&g_list)->idx) : 0;
        if (om_ut2_text(&s_selected_text, OM_FACE_SEL, buf, row_text_w(discs, om_box_w(box))) < 0)
            return;
        s_selected_item = (int32_t)g_list.cur;
        s_selected_discs = (uint8_t)discs;
        {
            uint16_t n;
            const om_flag *fl = flag_of(c, &om_browse_items(&g_list, &n)[g_list.cur]);
            s_selected_flag.key = 0;
            if (fl) {
                om_ut_flag(&s_selected_flag, fl);
                om_ut_flag_colors(&s_selected_flag, fl, bar_colour_at(OM_BX(ROW_FLAG)->x0 + 8), 256);
            }
        }
    } else if (full && !g_scroll_held && marquee_on(1) &&
               om_ut2_front(&s_selected_text)->w < om_ut2_front(&s_selected_text)->full_w)
        om_ut2_text(&s_selected_text, OM_FACE_SEL, buf, -row_text_w(s_selected_discs, om_box_w(box)));
    om_ut_colors(om_ut2_front(&s_selected_text), g_style.txt, bar_colour_at(om_boxes[box].x0), g_content_in);
    if (g_content_in < 256 && s_selected_flag.key) {                             /* the start-up's fade-in */
        uint16_t n;
        const om_flag *fl = flag_of(c, &om_browse_items(&g_list, &n)[g_list.cur]);
        if (fl) om_ut_flag_colors(&s_selected_flag, fl, bar_colour_at(OM_BX(ROW_FLAG)->x0 + 8), g_content_in);
    }
}

void prepare_rows(const om_card *c, int prefetch)
{   /* visible rows top-1..top+8; prefetch (idle budget only): top-2 and top+9 */
    uint16_t n;
    int i, lo = (int)g_list.top - (prefetch ? 2 : 1), hi = (int)g_list.top + (int)OM_ROWS + (prefetch ? 1 : 0);
    uint16_t fade = list_fade();
    (void)om_browse_items(&g_list, &n);
    for (i = lo; i <= hi && om_ut_budget_left() > 0; i++)
        if (i >= 0 && i < n && row_slot_of((uint32_t)i)->item != i)
            row_prepare(c, (uint32_t)i, fade);
}

/* colours: the text whose colours suit what is under the row now, the cursor's bar or the panel (NULL: its own) */
static OM_COLD void draw_title(const om_ut *tt, const om_ut *colours, int game, int usesel, uint32_t discs, int y,
                               int32_t dx, uint16_t fade)
{
    om_ut recoloured;
    const om_box *tb = game ? OM_BX(ROW_TITLE) : OM_BX(ROW_FTITLE);
    int bw = om_box_w(game ? OM_B_ROW_TITLE : OM_B_ROW_FTITLE);
    int base = y + 7 + om_face_get(usesel ? OM_FACE_SEL : OM_FACE_ITEM)->mid;
    int cy0 = y > OM_BX(ROWS)->y0 ? y : OM_BX(ROWS)->y0;
    int cy1 = y + OM_ROW_H - 1 < OM_BX(ROWS)->y1 ? y + OM_ROW_H - 1 : OM_BX(ROWS)->y1;
    int nb = name_box(discs, tt->full_w, bw), pill = nb >= 0;
    if (!pill) nb = bw;
    if (colours && colours != tt) {
        recoloured = om_ut_in_colors_of(tt, colours);
        tt = &recoloured;
    }
    if (usesel && tt->w == tt->full_w && tt->full_w > nb && marquee_on(1)) {
        int32_t per = om_marquee_period(tt->full_w, nb);          /* the selected row marquees in its name's box */
        int32_t off = om_marquee_off(s_marquee_row, tt->full_w, nb, g_fps_x100);
        om_ut_marquee(tt, tb->x0 + dx, tb->x0 + dx, tb->x0 + nb - 1 + dx, cy0, cy1, base, off, per, Z_SEL);
    } else if (usesel)                                             /* never over the star / flag / pill */
        om_ut_marquee(tt, tb->x0 + dx, tb->x0 + dx, tb->x0 + nb - 1 + dx, cy0, cy1, base, 0, 0, Z_SEL);
    else
        om_ut_draw_base(tt, tb->x0 + dx, base, OM_V1_CLIP, Z_ROWS);
    if (pill)
        draw_disc_pill(discs, tb->x1 + dx, y, usesel ? g_content_in : fade);
}

void draw_list(void)
{   /* draws only: everything was rasterised by the prepare pass (show_frame) */
    uint16_t n;
    const om_item *items = om_browse_items(&g_list, &n);
    int32_t dx = om_tween_value(&s_list_x), sc = om_tween_value(&s_scroll_y);
    uint16_t fade = list_fade();
    int y0 = OM_BX(ROWS)->y0, bar_y = om_tween_value(&s_cursor_y), i;
    const om_box *L = OM_BX(LIST);
    if (!g_content_in)
        return;                                                    /* not faded in yet */
    /* the list's clip: the rows' band inside the panel (rows slide under its edges) */
    om_v1_clip(L->x0 + 1, OM_BX(ROWS)->y0, L->x1 - 1, OM_BX(ROWS)->y1, Z_LISTCLIP);
    if (n && om_browse_selected(&g_list)) {                           /* the cursor bar, gliding; 2 px bright edge */
        om_v1_quad(OM_BX(BAR)->x0 + dx, bar_y, OM_BX(BAR)->x1 + dx, bar_y + OM_ROW_H - 1, g_bar_base,
                   OM_VRAM_GOUR + 8u * OM_G_BAR, OM_V1_CLIP, Z_BAR);
        om_v1_quad(OM_BX(BAR)->x0 + dx, bar_y, OM_BX(BAR)->x0 + 1 + dx, bar_y + OM_ROW_H - 1,
                   g_content_in < 256 ? om_ui_mix(g_style.list_eff, g_style.acc2, to255(g_content_in)) : g_style.acc2,
                   0, OM_V1_CLIP, Z_BAR);
    }
    {   /* scrollbar: a 1 px track and a 2 px accent thumb that glides with the list */
        const om_box *sb = OM_BX(SCROLL);
        uint16_t track = om_ui_mix(g_style.list_eff, 0xFFFF, (25u * g_content_in) >> 8);
        uint16_t thumb = om_ui_mix(g_style.list_eff, g_style.acc2, (200u * g_content_in) >> 8);
        om_v1_quad(sb->x1, sb->y0, sb->x1, sb->y1, track, 0, 0, Z_SCROLL);
        if (n > OM_ROWS) {
            uint32_t len = (uint32_t)(sb->y1 - sb->y0 + 1) * OM_ROWS / n;
            int ty = om_tween_value(&s_scrollbar_y);
            if (len < 6) len = 6;
            om_v1_quad(sb->x0, ty, sb->x1, ty + (int)len - 1, thumb, 0, 0, Z_SCROLL);
        }
    }
    if (!n) {
        om_ut_text(&s_row[0].title, OM_FACE_ITEM, "(empty)", 0);   /* rasterised once, kept by its key */
        om_ut_colors(&s_row[0].title, g_style.dim, g_style.list_eff, g_content_in);
        s_row[0].item = -1;
        om_ut_draw_base(&s_row[0].title, OM_BX(ROW_TITLE)->x0, y0 + 7 + om_face_item.mid, 0, Z_ROWS);
        return;
    }
    for (i = (int)g_list.top - 1; i <= (int)g_list.top + (int)OM_ROWS; i++) {
        const om_item *it;
        row_slot *r;
        int y, on_bar, game, usesel;
        if (i < 0 || i >= n)
            continue;
        y = y0 + (i - (int)g_list.top) * OM_ROW_H + sc;
        if (y + OM_ROW_H <= OM_BX(ROWS)->y0 || y > OM_BX(ROWS)->y1)
            continue;
        it = &items[i];
        r = row_slot_of((uint32_t)i);
        on_bar = 2 * (y - bar_y) < OM_ROW_H && 2 * (bar_y - y) < OM_ROW_H;
        game = it->kind == OM_IT_GAME;
        usesel = i == g_list.cur && s_selected_item == i;
        if (r->item != i && !usesel)
            continue;                                              /* not rasterised yet: drawn from the next frame */
        if (r->item == i && (r->title.fade != fade || !r->title.lut_ok)) {   /* a fade or a theme: only the LUTs */
            uint16_t fg = r->title.fg, bg = r->title.bg;
            r->title.lut_ok = 0;
            om_ut_colors(&r->title, fg, bg, fade);
            if (r->has_flag) {
                const om_flag *fl = om_flag_for((char)r->flag.fg);
                if (fl) om_ut_flag_colors(&r->flag, fl, r->flag.bg, fade);
            }
        }
        if (!game) {                                               /* folder icon (the Online row's globe) + name */
            om_ut *ic = it->kind == OM_IT_ONLINE ? &s_icon_globe[on_bar] : &s_icon_folder[on_bar];
            if (it->kind != OM_IT_HEAD) om_ut_draw(ic, OM_BX(ROW_ICON)->x0 + dx, y + 3, OM_V1_CLIP, Z_ROWS);
        } else {
            /* right-aligned, where the letter was */
            if (usesel ? s_selected_flag.key != 0 : (r->item == i && r->has_flag))
                om_ut_draw(usesel ? &s_selected_flag : &r->flag, OM_BX(ROW_FLAG)->x1 + 1 - OM_FLAG_TEX_W + dx, y + 3,
                           OM_V1_CLIP, Z_ROWS);
            if (is_fav(it) || s_star_item == i) {                  /* the favourite star; pops on add, shrinks away */
                int32_t p = s_star_item == i ? om_tween_value(&s_star_pop) : OM_Q;
                int32_t sc256 = 256;
                if (s_star_item == i && om_tween_active(&s_star_pop))
                    sc256 = s_star_add ? (p < OM_Q / 2 ? 256 + (p * 154 >> 12) : 333 - ((p - OM_Q / 2) * 154 >> 12))
                                       : 256 - (p * 256 >> 12);
                else if (s_star_item == i && !s_star_add)
                    sc256 = 0;
                if (sc256 > 0) {
                    int cx = (OM_BX(ROW_STAR)->x0 + OM_BX(ROW_STAR)->x1 + 1) / 2 + dx, cy = y + 7;
                    int hs = (8 * sc256 + 255) / 512;
                    if (sc256 == 256)
                        om_ut_draw(&s_icon_star[on_bar], cx - 4, cy - 4, OM_V1_CLIP, Z_ROWS);
                    else
                        om_ut_draw_scaled(&s_icon_star[on_bar], cx - hs, cy - hs, cx + hs - 1, cy + hs - 1, OM_V1_CLIP,
                                          Z_ROWS);
                }
            }
        }
        draw_title(usesel ? om_ut2_front(&s_selected_text) : &r->title, on_bar ? om_ut2_front(&s_selected_text)
                   : r->item == i ? &r->title : NULL, game, usesel,
                   !game ? 0 : usesel ? s_selected_discs : r->discs, y, dx, fade);
    }
}

OM_COLD void toggle_fav(const om_card *c)
{
    const om_item *it = om_browse_selected(&g_list);
    char msg[OM_TOAST_MSG];
    int r, w;
    if (!it || it->kind != OM_IT_GAME)
        return;
    if ((r = om_plist_toggle(&g_prefs.favs, it->idx)) == OM_E_FULL) {
        om_status_show("Favorites full (256)");                 /* American spelling */
        om_sfx(OM_SFX_ERROR);
        return;
    }
    if (g_prefs.set.anim == OM_ANIM_FULL) { /* the star pops on add, shrinks away on removal */
        s_star_item = g_list.cur;
        s_star_add = (uint8_t)(r != 0);
        om_tween_run(&s_star_pop, 0, OM_Q, om_anim_frames(r ? 200 : 150, OM_ANIM_FULL, 0, g_fps_x100));
    }
    om_sfx(r ? OM_SFX_FAV_ADD : OM_SFX_FAV_REMOVE);
    {
        time_mark pm = time_now();
        sd_quiet();
        w = DRIVE_CAN(OM_DRV_WRITES) ? om_persist_save_list(&g_prefs.favs, &c->lib, OM_PATH_FAVS) : OM_OK;
        phase_add(PH_SAVE, pm);
    }
    if (w != 0) {
        om_msg_rc(msg, sizeof msg, "FAVS.TXT NOT SAVED: ", om_strerror(w), w);
        om_status_show(msg);
    } else
        om_status_show(r ? "Added to favorites" : "Removed from favorites");
    om_browse_refresh(&g_list);
    rows_invalidate();
    g_content_serial++;
}

OM_COLD void rows_alloc(void)
{
    int i, item_h = om_uf_height(&om_face_item), small_h = om_uf_height(&om_face_small);
    for (i = 0; i < NSLOT; i++) {                                  /* plain rows: box width (fade-cut) */
        texture_alloc(&s_row[i].title, 176, item_h);
        texture_alloc(&s_row[i].flag, OM_FLAG_TEX_W, OM_FLAG_H);
        s_row[i].item = -1;
    }
    texture2_alloc(&s_selected_text, item_h);
    texture_alloc(&s_selected_flag, OM_FLAG_TEX_W, OM_FLAG_H);
    texture_alloc(&s_pill_word, 24, small_h);
    om_ut_text(&s_pill_word, OM_FACE_SMALL, "discs", 0);
    for (i = 0; i <= MOST_DISCS - FEWEST_DISCS; i++) texture_alloc(&s_pill_digit[i], 8, small_h);
    for (i = 0; i < 2; i++) {
        icon_alloc(&s_icon_folder[i], &om_icon_folder, 16, 8);
        icon_alloc(&s_icon_star[i], &om_icon_star, 8, 8);
        icon_alloc(&s_icon_globe[i], &om_icon_globe, 16, 8);
    }
}

void icon_colors(void)
{
    uint16_t bsel_icon = om_c555_mix(g_style.bar_l, g_style.bar_r, 10u * 256u / 172u);
    uint16_t bsel_star = om_c555_mix(g_style.bar_l, g_style.bar_r, 143u * 256u / 172u);
    om_ut_colors(&s_icon_folder[0], g_style.folder, g_style.list_eff, g_content_in);
    om_ut_colors(&s_icon_folder[1], g_style.folder, bsel_icon, g_content_in);
    om_ut_colors(&s_icon_globe[0], g_style.folder, g_style.list_eff, g_content_in);
    om_ut_colors(&s_icon_globe[1], g_style.folder, bsel_icon, g_content_in);
    om_ut_colors(&s_icon_star[0], g_style.gold, g_style.list_eff, g_content_in);
    om_ut_colors(&s_icon_star[1], g_style.gold, bsel_star, g_content_in);
}

void follow_cursor(void)
{
    int target = OM_BX(ROWS)->y0 + ((int)g_list.cur - (int)g_list.top) * OM_ROW_H;
    uint16_t n;
    const om_box *sb = OM_BX(SCROLL);
    (void)om_browse_items(&g_list, &n);
    if (g_list.top != s_last_top) {                                   /* rows slide one row height, eased */
        int32_t d = g_list.top > s_last_top ? OM_ROW_H : -OM_ROW_H;
        int32_t from = om_tween_value(&s_scroll_y) + om_anim_dist(d, g_prefs.set.anim);
        if (from > OM_ROW_H) from = OM_ROW_H;                      /* rows top-1..top+8 cover one row of offset */
        if (from < -OM_ROW_H) from = -OM_ROW_H;
        om_tween_run(&s_scroll_y, from, 0, glide_frames(120));
    }
    om_tween_to(&s_cursor_y, target, glide_frames(80));                     /* the cursor glides, 80 ms ease-out */
    if (n > OM_ROWS) {
        int span = sb->y1 - sb->y0 + 1, len = span * OM_ROWS / n;
        if (len < 6) len = 6;
        om_tween_to(&s_scrollbar_y, sb->y0 + (int)((uint32_t)(span - len) * g_list.top / (uint32_t)(n - OM_ROWS)),
                    glide_frames(120));
    }
    if (g_list.cur != s_last_cur || g_list.top != s_last_top)
        s_marquee_row = 0; /* the newly selected row marquees after its hold */
    s_last_top = g_list.top;
    s_last_cur = g_list.cur;
}

OM_COLD void list_changed(int dir)
{   /* folder enter (+1) / back (-1): the new list slides in from the right / left with a fade-in (150 ms) */
    om_tween_run(&s_list_x, om_anim_dist(dir > 0 ? LIST_SLIDE : dir < 0 ? -LIST_SLIDE : 0, g_prefs.set.anim), 0,
                 glide_frames(150));
    om_tween_run(&s_list_fade, g_prefs.set.anim == OM_ANIM_OFF ? 256 : 0, 256, glide_frames(150));
    om_tween_jump(&s_cursor_y, OM_BX(ROWS)->y0 + ((int)g_list.cur - (int)g_list.top) * OM_ROW_H);
    om_tween_jump(&s_scroll_y, 0);
    rows_invalidate();
    s_last_top = g_list.top;
    s_last_cur = g_list.cur;
    s_star_item = -1;
}

void rows_step(void)
{
    om_tween_step(&s_cursor_y);
    om_tween_step(&s_scroll_y);
    om_tween_step(&s_list_x);
    om_tween_step(&s_list_fade);
    om_tween_step(&s_star_pop);
    om_tween_step(&s_scrollbar_y);
    s_marquee_row++;
    if (s_star_item >= 0 && !om_tween_active(&s_star_pop) && s_star_add)
        s_star_item = -1;
}

/* the list where it stands, with no slide or fade */
OM_COLD void list_settle(void)
{
    om_tween_jump(&s_list_x, 0);
    om_tween_jump(&s_list_fade, 256);
}
