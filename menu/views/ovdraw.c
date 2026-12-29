/* menu/views/ovdraw.c -- see ovdraw.h. BSD-3-Clause. */
#include <string.h>
#include "anim.h"
#include "art.h"
#include "cheatpak.h"
#include "layout.h"
#include "marquee.h"
#include "omlayout.h"
#include "ovdraw.h"
#include "safearea.h"
#include "settings.h"
#include "uiline.h"
#include "v1.h"
#include "vdp2theme.h"

/* Every fixed string has its own slot, rasterised once at boot (om_ovdraw_prewarm), so opening a panel
 * rasterises only its values. */
static om_ut s_title[4], s_setting_label[OM_OVR_COUNT], s_control_label[OM_OVC_COUNT], s_genre_label, s_value[OM_OV_VIS], s_hint[4],
    s_region_flag[5], s_region_name[5], s_game_label[8], s_game_name;   /* GAME_LABELS */
static const char *const k_title[4] = { "Settings", "Filter", "Controls", "Launch Options" };
/* keyed by the enum, so a row inserted in overlay.h cannot shift the labels below it; SAVES borrows the
 * game panel's labels */
static const char *const k_setting_label[OM_OVR_COUNT] = {
    [OM_OVR_THEME] = "Theme", [OM_OVR_CLOCK] = "Clock", [OM_OVR_MUSIC] = "Music", [OM_OVR_SFX] = "Sounds",
    [OM_OVR_ANIM] = "Animations", [OM_OVR_SAFE] = "Overscan", [OM_OVR_LOADER] = "Loader",
    [OM_OVR_IGR] = "In Game Reset", [OM_OVR_RESELECT] = "Start on Last Game",
    [OM_OVR_SAVER] = "Screensaver", [OM_OVR_CONTROLS] = "Controls",
    [OM_OVR_SAVEMGR] = "Manage / Import Saves", [OM_OVR_ABOUT] = "About" };
enum { GAME_SAVES, GAME_SLOT, GAME_CHEATS, GAME_PAD, GAME_RESET, GAME_LAUNCH, GAME_SAVEMGR, GAME_DISC, GAME_LABELS };
typedef char game_labels_fit[sizeof s_game_label / sizeof s_game_label[0] == GAME_LABELS ? 1 : -1];
static const char *const k_game_label[GAME_LABELS] = { "Saves Per Game", "Slot", "Cheats", "Pad", "Reset to defaults", "Launch",
                                            "Manage saves", "Disc" };
static const uint8_t k_game_label_cap[GAME_LABELS] = { 72, 24, 32, 24, 80, 72, 64, 24 };   /* each label's slot width (test_ovpages);
                                                                          * Launch's holds "Aether Online" too */
/* The UI pool is VDP1 VRAM the cover cache's third slot shares. */
#define VALUE_CAP(i) ((i) == 0 || (i) == GAME_VALUE_SLOT(OM_OGR_PAD) || (i) == GAME_VALUE_SLOT(OM_OGR_CHEATS) || (i) == GAME_VALUE_SLOT(OM_OGR_IGR) \
                    ? 256 : (i) == GAME_VALUE_SLOT(OM_OGR_LOADER) ? 136 : 120)
static const uint8_t k_hint_cap[4] = { 80, 96, 96, 88 };   /* the hint templates with their widest letter (and 4, 5) */
#define GAME_VALUE_SLOT(r) ((r) - 1)
typedef char game_rows_visible[GAME_VALUE_SLOT(OM_OGR_RESET) < OM_OV_VIS && GAME_VALUE_SLOT(OM_OGR_PAD) == 7 && GAME_VALUE_SLOT(OM_OGR_LOADER) == 1 ? 1 : -1];
static const char *const k_default_on_off[3] = { "Default", "On", "Off" };                  /* OM_PG_DEFAULT, ON, OFF */
#define ARROW "\xE2\x80\xBA"
static uint32_t s_value_frames[OM_OV_VIS], s_game_name_frames;                   /* s_game_name_frames: the game's name's marquee clock */
static char s_filter_hint[OM_OVHINT_MAX];
static uint32_t s_value_key[OM_OV_VIS];                         /* the value texture's key its marquee clock started on */
static om_style s_style;
static uint16_t s_bar_base;
static int s_bar_x0;                                          /* this panel's row left edge: OV_BAR's, or OV_GBAR's */

void om_ovdraw_style(const om_style *s)
{
    int i;
    s_style = *s;
    s_bar_base = s->ovbar_base;                            /* Gouraud table OM_G_OVBAR, written by the view */
    for (i = 0; i < 4; i++) s_title[i].lut_ok = 0;
    s_genre_label.lut_ok = 0;
    for (i = 0; i < OM_OVR_COUNT; i++) s_setting_label[i].lut_ok = 0;
    for (i = 0; i < OM_OVC_COUNT; i++) s_control_label[i].lut_ok = 0;
    for (i = 0; i < OM_OV_VIS; i++) s_value[i].lut_ok = 0;
    for (i = 0; i < GAME_LABELS; i++) s_game_label[i].lut_ok = 0;
    s_game_name.lut_ok = 0;
}

__attribute__((cold, noinline, optimize("Os"))) void om_ovdraw_alloc(void (*alloc)(om_ut *t, int cap, int h))
{
    int i, small_h = om_uf_height(&om_face_small);
    for (i = 0; i < 4; i++) alloc(&s_title[i], i == 3 ? 104 : 56, om_uf_height(&om_face_title));   /* 98, 53 px */
    for (i = 0; i < OM_OVR_COUNT; i++)                              /* rows in the 9 px small face */
        if (k_setting_label[i])   /* the widths test_ovpages checks: 102 px, 86 px, 65 px, the rest <= 56 px */
            alloc(&s_setting_label[i], i == OM_OVR_SAVEMGR ? 104 : i == OM_OVR_RESELECT ? 88 : i == OM_OVR_IGR ? 72 : 56, small_h);
    for (i = 0; i < OM_OVC_COUNT; i++) alloc(&s_control_label[i], 56, small_h);
    for (i = 0; i < OM_OV_VIS; i++) alloc(&s_value[i], VALUE_CAP(i), small_h);
    alloc(&s_genre_label, 56, small_h);
    for (i = 0; i < 4; i++) alloc(&s_hint[i], k_hint_cap[i], small_h);
    for (i = 0; i < GAME_LABELS; i++) alloc(&s_game_label[i], k_game_label_cap[i], small_h);
    alloc(&s_game_name, 504, small_h);                                      /* whole, for its marquee */
    for (i = 0; i < 5; i++) {
        alloc(&s_region_flag[i], OM_FLAG_TEX_W, OM_FLAG_H);
        alloc(&s_region_name[i], 48, small_h);
    }
}

/* slots 0 and 1 hold one pair (Settings', Controls' or its wait's), rasterised only when the pair or the map changes */
static uint8_t s_hint_pair = 0xFF;
static om_remap s_hint_map;
static void hint_pair_text(uint8_t pair, const om_remap *m)
{
    char h[OM_OVHINT_MAX];
    uint8_t i;
    int rc = 0;
    if (pair == s_hint_pair && !memcmp(m, &s_hint_map, sizeof *m)) return;
    for (i = 0; i < 2; i++) {
        om_ovhint_text(h, (uint8_t)(pair + i), m);
        rc |= om_ut_text(&s_hint[i], OM_FACE_SMALL, h, 0);
    }
    if (rc < 0) return;                                    /* refused by the frame's budget: again next frame */
    s_hint_pair = pair;
    s_hint_map = *m;
}

__attribute__((cold, noinline, optimize("Os"))) void om_ovdraw_prewarm(void)
{
    static const char letters[5] = { 'J', 'T', 'U', 'E', 'B' };
    int i;
    om_remap map;
    for (i = 0; i < 4; i++) om_ut_text(&s_title[i], OM_FACE_TITLE, k_title[i], 0);
    for (i = 0; i < OM_OVR_COUNT; i++) if (k_setting_label[i]) om_ut_text(&s_setting_label[i], OM_FACE_SMALL, k_setting_label[i], 0);
    for (i = 0; i < OM_OVC_COUNT; i++)
        om_ut_text(&s_control_label[i], OM_FACE_SMALL, i < OM_OVC_RESET ? om_act_label(om_ovc_act((uint16_t)i)) : "Reset all", 0);
    om_ut_text(&s_genre_label, OM_FACE_SMALL, "Genre", 0);
    for (i = 0; i < GAME_LABELS; i++) om_ut_text(&s_game_label[i], OM_FACE_SMALL, k_game_label[i], 0);
    om_remap_default(&map);
    om_ovdraw_hints(&map);
    hint_pair_text(0, &map);
    for (i = 0; i < 5; i++) {
        om_ut_text(&s_region_name[i], OM_FACE_SMALL, om_area_name(letters[i]), 0);
        om_ut_flag(&s_region_flag[i], om_flag_for(letters[i]));
    }
}

void om_ovdraw_hints(const om_remap *m)
{
    char h[OM_OVHINT_MAX];
    uint8_t i;
    om_ovhint_text(s_filter_hint, 2, m);
    for (i = 2; i < 4; i++) {
        om_ovhint_text(h, i, m);
        om_ut_text(&s_hint[i], OM_FACE_SMALL, h, 0);
    }
}

static uint16_t bar_colour_at(int x)
{
    const om_box *b = OM_BX(OV_BAR);
    return om_c555_mix(s_style.ovbar_l, s_style.ovbar_r, (uint32_t)(x - s_bar_x0) * 256u / (uint32_t)(b->x1 - s_bar_x0));
}

void om_ovdraw_game_title(const char *name, int marquee)
{   /* at open, not per frame: the game's name after "Launch Options" (a marquee when wider than its room) */
    int w = om_box_w(OM_B_OV_TITLE) - s_title[3].w - 6;
    om_ut_text(&s_game_name, OM_FACE_SMALL, name, marquee ? -w : w);
    s_game_name_frames = 0;
}

/* dim: drawn in the dim colour even when selected (a game with no id: only Launch applies); it still edits */
static void draw_row_dim(int place, int slot, int selected, om_ut *label, const char *value, int slide, uint16_t fade, uint32_t fps, int marquee,
                  int clipx0, int clipx1, int dim)
{   /* v: the visible position (its y); i: the value's slot */
    const om_box *bar = OM_BX(OV_BAR), *box = OM_BX(OV_VALUE);
    int y = bar->y0 + OM_OV_ROW_H * place, base = OM_OV_ROW0_MID + OM_OV_ROW_H * place + om_face_small.mid, label_x = s_bar_x0 + 4, value_x, value_w;
    if (selected) {
        om_v1_quad(s_bar_x0 + slide, y, bar->x1 + slide, y + OM_OV_ROW_H - 1, s_bar_base, OM_VRAM_GOUR + 8u * OM_G_OVBAR,
                   OM_V1_CLIP, Z_OVBAR);
        om_v1_quad(s_bar_x0 + slide, y, s_bar_x0 + 1 + slide, y + OM_OV_ROW_H - 1, s_style.acc2, 0, OM_V1_CLIP, Z_OVBAR);
    }
    om_ut_colors(label, dim ? s_style.dim : selected ? s_style.txt : s_style.row, selected ? bar_colour_at(label_x) : s_style.ov_eff, fade);
    om_ut_draw_base(label, label_x + slide, base, OM_V1_CLIP, Z_OVTXT);
    if (!value)
        return;
    /* the value's box: OV_VALUE, from OM_OV_VGAP px past a label that reaches into it (layout.h om_ov_value_x0) */
    value_x = om_ov_value_x0(label_x, label->w);
    value_w = box->x1 + 1 - value_x;
    marquee = marquee > 1 || (marquee && selected);             /* Reduced: only the selected row's value scrolls */
    om_ut_text(&s_value[slot], OM_FACE_SMALL, value, marquee ? -value_w : value_w);
    if (s_value[slot].key != s_value_key[slot]) {                     /* a new value: its marquee starts over */
        s_value_key[slot] = s_value[slot].key;
        s_value_frames[slot] = 0;
    }
    om_ut_colors(&s_value[slot], dim ? s_style.dim : s_style.txt, selected ? bar_colour_at(box->x1 - 20) : s_style.ov_eff, fade);
    if (s_value[slot].w == s_value[slot].full_w && s_value[slot].full_w > value_w) {
        int32_t period = om_marquee_period(s_value[slot].full_w, value_w);
        int32_t offset = om_marquee_off(s_value_frames[slot]++, s_value[slot].full_w, value_w, fps);
        int x0 = value_x + slide > clipx0 ? value_x + slide : clipx0, x1 = box->x1 + slide < clipx1 ? box->x1 + slide : clipx1;
        int top = base - s_value[slot].asc;
        om_ut_marquee(&s_value[slot], value_x + slide, x0, x1, top, top + s_value[slot].h - 1, base, offset, period, Z_OVVAL - 2 * slot);
    } else
        om_ut_draw_base(&s_value[slot], box->x1 + 1 - s_value[slot].w + slide, base, OM_V1_CLIP, Z_OVTXT);
}

static void draw_row(int row, int selected, om_ut *label, const char *value, int slide, uint16_t fade, uint32_t fps, int marquee,
                int clipx0, int clipx1)
{
    draw_row_dim(row, row, selected, label, value, slide, fade, fps, marquee, clipx0, clipx1, 0);
}

static void draw_scroll_mark(int top, int rows, int slide)
{   /* the scroll thumb: 1 px at OV_BAR's right edge, only when the list has more rows than fit */
    const om_box *bar = OM_BX(OV_BAR);
    int height = OM_OV_VIS * OM_OV_ROW_H, mark_y = bar->y0 + height * top / rows, mark_h = height * OM_OV_VIS / rows;
    if (rows > OM_OV_VIS)
        om_v1_quad(bar->x1 + slide, mark_y, bar->x1 + slide, mark_y + mark_h - 1, s_style.dim, 0, OM_V1_CLIP, Z_OVBAR);
}

/* drawn only while the game panel is open; cold (size over speed, a handful of rows) */
const char om_ov_igr_note[] = "In-game reset is off while cheats are on";

static int write_number(char *o, unsigned v)
{   /* v (0..999) in decimal, NUL-terminated: its length */
    char digits[4];
    int n = 0, i;
    do { digits[n++] = (char)('0' + v % 10u); v /= 10u; } while (v && n < 3);
    for (i = 0; i < n; i++) o[i] = digits[n - 1 - i];
    o[n] = 0;
    return n;
}

static __attribute__((cold, noinline, optimize("Os"))) void draw_game_panel(const om_overlay *ov, const om_ovgame *panel, int slide, uint16_t fade,
                                                      uint32_t fps, int marquee, int clip_x0, int clip_x1)
{
    /* the per-game panel: the game's cover at the left, its rows beside it. Manage saves and Cheats end in an arrow
     * (A opens them); Reset to defaults asks twice: armed, its row reads "Press A again". */
    const om_pergame *game = panel->g;
    const om_box *cover = OM_BX(OV_COVER);
    char slot[2], cheats[24], reset[56];
    uint32_t tex;
    int row, at, w, h, tall, rows = panel->only ? ov->count : om_ogr_rows(ov);
    if (!om_art_loading() && om_art_hero(&tex, &w, &h, &tall))     /* the list's cover, scaled into the panel */
        om_v1_scaled(cover->x0 + slide, cover->y0, cover->x1 + slide, tall ? cover->y1 : cover->y0 + (cover->x1 - cover->x0), tex, w, h, 0, 0,
                     OM_V1_CLIP, Z_OVBAR);
    else {                                                         /* no art: the list's NO ART card, without text */
        om_v1_quad(cover->x0 + slide, cover->y0, cover->x1 + slide, cover->y1, om_c555_rgb(0x78788C), 0, OM_V1_CLIP, Z_OVBAR);
        om_v1_quad(cover->x0 + 2 + slide, cover->y0 + 2, cover->x1 - 2 + slide, cover->y1 - 2, om_c555_rgb(0x282830), 0, OM_V1_CLIP,
                   Z_OVTXT);                                       /* in front of the edge: no equal-Z order */
    }
    s_bar_x0 = OM_BX(OV_GBAR)->x0;
    for (at = ov->top; at < ov->top + OM_OV_VIS && at < rows; at++) {
        om_ut *label = &s_game_label[GAME_RESET];
        const char *value = NULL;
        int dim = 0, place = at - ov->top;
        row = om_ogr(ov, (uint16_t)at);
        switch (row) {
        case OM_OGR_LAUNCH: label = &s_game_label[GAME_LAUNCH];             /* row 0: A starts the game, or (an Aether */
                            om_ut_text(label, OM_FACE_SMALL, panel->aonline ? "Aether Online" : "Launch", 0);   /* Online */
                            break;                                  /* disc) goes online: re-rastered on a change */
        case OM_OGR_DISC:   label = &s_game_label[GAME_DISC]; value = panel->disc; break;   /* "Disc 1/2", "Disc 1/2 alt" */
        case OM_OGR_LOADER: label = &s_setting_label[OM_OVR_LOADER]; value = panel->loader; break;
        case OM_OGR_SAVES:  label = &s_game_label[GAME_SAVES];
                            dim = game->saves != OM_PG_ON && game->saves != OM_PG_OFF;
                            value = k_default_on_off[dim ? ((ov->defs & OM_OVD_SAVES) ? OM_PG_ON : OM_PG_OFF) : game->saves]; break;
        case OM_OGR_SLOT:   label = &s_game_label[GAME_SLOT];
                            if (game->slot == OM_PG_SLOT_ASK) value = "Ask";
                            else { slot[0] = (char)('0' + (game->slot <= 9 ? game->slot : 0)); slot[1] = 0; value = slot; }
                            break;
        case OM_OGR_SAVEMGR: label = &s_game_label[GAME_SAVEMGR]; value = ARROW; break;
        case OM_OGR_CHEATS: label = &s_game_label[GAME_CHEATS];             /* A opens the list (LAUNCHER.BIN) */
                            dim = game->cheats != OM_PG_ON && game->cheats != OM_PG_OFF;
                            if (panel->ch_notice == OM_CPN_NOTSUP) {
                                value = "CHEATS NOT SUPPORTED FOR THIS GAME " ARROW;
                                dim = 0;
                                break;
                            }
                            if (panel->ch_notice == OM_CPN_NEEDCWX) {
                                value = "Cheats need CWX loader " ARROW;
                                dim = 0;
                                break;
                            }
                            if (game->cheat_trip) { strcpy(cheats, "Stopped last time"); dim = 0; }   /* 0.2 */
                            else if (panel->ch_ok && !panel->ch_n) strcpy(cheats, "None");
                            else if (!(dim ? (ov->defs & OM_OVD_CHEATS) != 0 : game->cheats == OM_PG_ON)) strcpy(cheats, "Off");
                            else if (!panel->ch_ok) strcpy(cheats, "On");
                            else {                                  /* "<n> of <m> on" */
                                char *end = cheats;
                                end += write_number(end, panel->ch_on);
                                strcpy(end, " of ");
                                end += write_number(end + 4, panel->ch_n) + 4;
                                strcpy(end, " on");
                            }
                            strcat(cheats, " " ARROW);
                            value = cheats;
                            break;
        /* "Default" shows what it resolves to, dimmed */
        case OM_OGR_IGR:    label = &s_setting_label[OM_OVR_IGR];
                            dim = game->igr != OM_PG_ON && game->igr != OM_PG_OFF;
                            value = k_default_on_off[dim ? (panel->igr_def ? OM_PG_ON : OM_PG_OFF) : game->igr];
                            if (panel->ch_notice == OM_CPN_NOIGR) {
                                value = "Off: JHL not supported";
                                dim = 0;
                            } else if (panel->ch_notice == OM_CPN_IGROFF || panel->ch_notice == OM_CPN_ONE) {
                                if (panel->ch_notice == OM_CPN_IGROFF) { value = k_default_on_off[OM_PG_OFF]; dim = 0; }
                                strcpy(reset, value);
                                strcat(reset, OM_SEP_DOT);
                                strcat(reset, om_ov_igr_note);
                                value = reset;
                            }
                            break;
        /* static (never edits); a real value so a long note gets the value marquee */
        case OM_OGR_PAD:    label = &s_game_label[GAME_PAD]; value = panel->pad_note ? panel->pad_note : k_default_on_off[0]; break;
        default:                                               /* OM_OGR_RESET */
                            if (ov->rcur) {                     /* the row's value slot holds the question */
                                label = &s_value[GAME_VALUE_SLOT(OM_OGR_RESET)];
                                char ask[] = "Press A again";
                                ask[6] = om_act_letter(OM_ACT_OK);
                                om_ut_text(label, OM_FACE_SMALL, ask, 0);
                            }
                            break;
        }
        if (!game->id[0] && row != OM_OGR_LAUNCH && row != OM_OGR_DISC) dim = 1;   /* no game id: Launch (and Disc) */
        draw_row_dim(place, row ? GAME_VALUE_SLOT(row) : 0, ov->row == at, label, value, slide, fade, fps, marquee, clip_x0, clip_x1, dim);
    }
    draw_scroll_mark(ov->top, rows, slide);
}

/* Os like draw_game_panel: per frame only while a panel is open, and it only sequences the rows (draw_row_dim, the per-row work,
 * stays -O2) */
__attribute__((optimize("Os")))
void om_ovdraw(const om_overlay *o, uint8_t kind, const om_settings *set, const char *theme_name, const char *genre_name,
               const om_ovgame *panel, int slide, uint16_t fade, uint32_t frame, uint32_t fps, int marquee)
{
    const om_box *ov = OM_BX(OVERLAY), *hint_box = OM_BX(OV_HINT);
    int clip_x0 = ov->x0 + slide, clip_x1 = ov->x1 + slide > 319 ? 319 : ov->x1 + slide, i, title_base = OM_OV_TITLE_MID + om_face_title.mid;
    uint16_t frame_col = om_ui_mix((uint16_t)(om_v2_bg_at(250, 120) | 0x8000u), 0xFFFF, 60);
    om_ut *hint, *hint2;
    (void)frame;
    if (clip_x0 > 319)
        return;
    s_bar_x0 = OM_BX(OV_BAR)->x0;
    om_v1_clip(clip_x0, ov->y0, clip_x1, ov->y1, Z_OVCLIP);
    /* the panel: an opaque body over the dimmed menu, in a 1 px light frame (the cover card's) */
    om_v1_quad(ov->x0 + 1 + slide, ov->y0 + 1, ov->x1 - 1 + slide, ov->y1 - 1, s_style.ov_eff, 0, OM_V1_CLIP, Z_OVFRAME);
    om_v1_quad(ov->x0 + slide, ov->y0, ov->x1 + slide, ov->y0, frame_col, 0, OM_V1_CLIP, Z_OVFRAME);
    om_v1_quad(ov->x0 + slide, ov->y1, ov->x1 + slide, ov->y1, frame_col, 0, OM_V1_CLIP, Z_OVFRAME);
    om_v1_quad(ov->x0 + slide, ov->y0, ov->x0 + slide, ov->y1, frame_col, 0, OM_V1_CLIP, Z_OVFRAME);
    om_v1_quad(ov->x1 + slide, ov->y0, ov->x1 + slide, ov->y1, frame_col, 0, OM_V1_CLIP, Z_OVFRAME);
    {
        om_ut *title = &s_title[kind == OM_OV_GAME ? 3 : kind != OM_OV_SETTINGS ? 1 : o->page == OM_OVP_CONTROLS ? 2 : 0];
        om_ut_colors(title, s_style.txt, s_style.ov_eff, fade);
        om_ut_draw_base(title, OM_BX(OV_TITLE)->x0 + slide, title_base, OM_V1_CLIP, Z_OVTXT);
        if (kind == OM_OV_GAME) {                                  /* the game's name, dimmed, after the title */
            int name_x = OM_BX(OV_TITLE)->x0 + title->w + 6 + slide, name_x1 = OM_BX(OV_TITLE)->x1 + slide, name_w = name_x1 - name_x + 1;
            om_ut_colors(&s_game_name, s_style.dim, s_style.ov_eff, fade);
            om_ut_draw_box(&s_game_name, name_x, name_x1, title_base, 0, om_marquee_off(s_game_name_frames++, s_game_name.full_w, name_w, fps),
                           om_marquee_period(s_game_name.full_w, name_w), OM_V1_CLIP, Z_OVGTITLE, Z_OVGTITLE);
        }
    }
    hint = &s_hint[0];
    hint2 = &s_hint[1];
    if (kind != OM_OV_FILTER)                                      /* the Controls page borrows slots 0 and 1 */
        hint_pair_text(kind == OM_OV_SETTINGS && o->page == OM_OVP_CONTROLS ? (o->bind ? 6 : 4) : 0, &set->pad);
    if (kind == OM_OV_GAME) {
        if (panel) draw_game_panel(o, panel, slide, fade, fps, marquee, clip_x0, clip_x1);   /* frame.c always passes the data */
    } else if (kind == OM_OV_SETTINGS && o->page == OM_OVP_CONTROLS) {
        /* the Controls page -- each action's mapped letter, then "Reset all" ("Done" when the map is the
         * default already). Same scrolling window and thumb as the main page. */
        om_remap defaults;
        int row, is_default;
        om_remap_default(&defaults);
        is_default = !memcmp(&defaults, &set->pad, sizeof defaults);
        for (row = o->top; row < o->top + OM_OV_VIS && row < OM_OVC_COUNT; row++) {
            char letter[2];
            const char *v = letter;
            letter[0] = om_btn_letter(row < OM_OVC_RESET ? set->pad.btn[om_ovc_act((uint16_t)row)] : 0);
            letter[1] = 0;
            if (row == OM_OVC_RESET) v = is_default ? "Done" : ARROW;
            else if (o->bind && o->row == row) v = "Press a button\xE2\x80\xA6";
            draw_row(row - o->top, o->row == row, &s_control_label[row], v, slide, fade, fps, marquee, clip_x0, clip_x1);
        }
        draw_scroll_mark(o->top, OM_OVC_COUNT, slide);
    } else if (kind == OM_OV_SETTINGS) {
        /* the approved wording and capitalisation (the motion preview) */
        static const char *const k_anim[3] = { "Full", "Reduced", "Off" };
        char theme[32], music[8] = "Vol ", saver[8] = "5 min";
        uint32_t k;
        uint8_t v = set->music_vol >= 1 && set->music_vol <= 10 ? set->music_vol : 10;
        int row;
        for (k = 0; theme_name[k] && k + 1 < sizeof theme; k++) theme[k] = theme_name[k];
        theme[k] = 0;
        if (theme[0] >= 'a' && theme[0] <= 'z') theme[0] = (char)(theme[0] - 32);   /* "saturn" -> "Saturn" */
        if (v == 10) { music[4] = '1'; music[5] = '0'; music[6] = 0; } else { music[4] = (char)('0' + v); music[5] = 0; }
        /* a scrolling list: only the rows o->top..o->top+OM_OV_VIS-1 are drawn, at visible position ridx - o->top */
        for (row = o->top; row < o->top + OM_OV_VIS && row < OM_OVR_COUNT; row++) {
            const char *value;
            om_ut *label = &s_setting_label[row];
            switch (row) {
            case OM_OVR_THEME: value = theme; break;
            case OM_OVR_CLOCK: value = set->clock24 ? "24h" : "12h"; break;
            case OM_OVR_MUSIC: value = set->music ? music : "Off"; break;         /* switch + volume, one row */
            case OM_OVR_SFX:   value = set->sfx ? "On" : "Off"; break;
            case OM_OVR_ANIM:  value = k_anim[set->anim < 3 ? set->anim : 0]; break;
            case OM_OVR_SAFE:  value = om_safe_label(set->overscan); break;
            case OM_OVR_LOADER: value = om_loader_label(set->loader); break;
            case OM_OVR_RESELECT: value = set->reselect ? "Select" : "Off"; break;   /* "Start on Last Game" */
            case OM_OVR_SAVER:  if (!set->saver_min) value = "Off";
                                else { saver[0] = om_saver_key(set->saver_min)[0]; value = saver; }
                                break;
            case OM_OVR_IGR:    value = set->igr ? "On" : "Off"; break;
            case OM_OVR_SAVES:  value = set->saves ? "On" : "Off"; label = &s_game_label[GAME_SAVES]; break;
            case OM_OVR_SAVEMGR: value = ARROW; break;            /* its own, wider label (not the panel's) */
            default:            value = ARROW; break;              /* Controls, About: open a page */
            }
            draw_row(row - o->top, o->row == row, label, value, slide, fade, fps, marquee, clip_x0, clip_x1);
        }
        draw_scroll_mark(o->top, OM_OVR_COUNT, slide);
    } else {
        static const char letters[5] = { 'J', 'T', 'U', 'E', 'B' };     /* GAMES.DB region bits 0..4 */
        const om_box *bar = OM_BX(OV_BAR), *flag_box = OM_BX(OV_RFLAG), *name_box = OM_BX(OV_RNAME);
        draw_row(0, o->row == 0, &s_genre_label, o->genre < 0 ? "All" : genre_name, slide, fade, fps, marquee, clip_x0, clip_x1);
        for (i = 0; i < 5; i++) {                                  /* flag + name; an off region is dimmed 50 % */
            const om_flag *flag = om_flag_for(letters[i]);
            int y = OM_OV_RROW0 + OM_OV_RROW_H * i, selected = o->row == 1 && o->rcur == i;
            int shown = !set->filter_region || ((set->filter_region >> i) & 1);
            uint16_t level = (uint16_t)(shown ? fade : fade / 2), paper;
            if (selected) {
                om_v1_quad(bar->x0 + slide, y, bar->x1 + slide, y + OM_OV_RROW_H - 1, s_bar_base,
                           OM_VRAM_GOUR + 8u * OM_G_OVBAR, OM_V1_CLIP, Z_OVBAR);
                om_v1_quad(bar->x0 + slide, y, bar->x0 + 1 + slide, y + OM_OV_RROW_H - 1, s_style.acc2, 0, OM_V1_CLIP, Z_OVBAR);
            }
            paper = selected ? bar_colour_at(flag_box->x0) : s_style.ov_eff;
            om_ut_flag_colors(&s_region_flag[i], flag, paper, level);
            om_ut_draw(&s_region_flag[i], flag_box->x1 + 1 - OM_FLAG_TEX_W + slide, y + 3, OM_V1_CLIP, Z_OVTXT);
            om_ut_colors(&s_region_name[i], selected ? s_style.txt : s_style.row, selected ? bar_colour_at(name_box->x0) : s_style.ov_eff, level);
            om_ut_draw_base(&s_region_name[i], name_box->x0 + slide, y + 7 + om_face_small.mid, OM_V1_CLIP, Z_OVTXT);
        }
        om_ut_text(&s_hint[2], OM_FACE_SMALL, s_filter_hint, 0);   /* the list may have borrowed it */
        hint = &s_hint[2];
        hint2 = &s_hint[3];
    }
    if (kind != OM_OV_GAME || !panel || !panel->only) {   /* one hint line: the pair side by side (the second starts with its own separator dot) */
        int base = OM_OV_HINT_MID + om_face_small.mid;
        om_ut_colors(hint, s_style.dim, s_style.ov_eff, fade);
        om_ut_colors(hint2, s_style.dim, s_style.ov_eff, fade);
        om_ut_draw_base(hint, hint_box->x0 + slide, base, OM_V1_CLIP, Z_OVTXT);
        om_ut_draw_base(hint2, hint_box->x0 + hint->w + 4 + slide, base, OM_V1_CLIP, Z_OVTXT);
    }
}
