/* menu/views/ovdraw.c -- see ovdraw.h. BSD-3-Clause. */
#include <string.h>
#include "anim.h"
#include "art.h"
#include "cheatpak.h"
#include "layout.h"
#include "marquee.h"
#include "omlayout.h"
#include "ovdraw.h"
#include "pergame.h"
#include "safearea.h"
#include "settings.h"
#include "uiline.h"
#include "v1.h"
#include "vdp2theme.h"
#include "viewstate.h"

/* Every fixed string has its own slot, rasterised once at boot (om_ovdraw_prewarm), so opening a panel
 * rasterises only its values. */
enum { TITLE_SETTINGS, TITLE_FILTER, TITLE_CONTROLS, TITLE_LAUNCH, TITLES };
static const char *const k_title[TITLES] = { "Settings", "Filter", "Controls", "Launch Options" };
static om_ut s_title[TITLES];

/* keyed by the enum, so a row inserted in overlay.h cannot shift the labels below it; SAVES borrows the
 * game panel's label */
static const char *const k_setting_label[OM_OVR_COUNT] = {
    [OM_OVR_THEME] = "Theme", [OM_OVR_CLOCK] = "Clock", [OM_OVR_MUSIC] = "Music", [OM_OVR_SFX] = "Sounds",
    [OM_OVR_ANIM] = "Animations", [OM_OVR_SAFE] = "Overscan", [OM_OVR_LOADER] = "Loader",
    [OM_OVR_IGR] = "In Game Reset", [OM_OVR_RESELECT] = "Start on Last Game",
    [OM_OVR_SAVER] = "Screensaver", [OM_OVR_CONTROLS] = "Controls",
    [OM_OVR_SAVEMGR] = "Manage / Import Saves", [OM_OVR_ABOUT] = "About" };
static om_ut s_setting_label[OM_OVR_COUNT], s_control_label[OM_OVC_COUNT], s_genre_label;

enum { GAME_SAVES, GAME_SLOT, GAME_CHEATS, GAME_PAD, GAME_RESET, GAME_LAUNCH, GAME_SAVEMGR, GAME_DISC, GAME_LABELS };
static const char *const k_game_label[GAME_LABELS] = { "Saves Per Game", "Slot", "Cheats", "Pad", "Reset to defaults",
                                                       "Launch", "Manage saves", "Disc" };
/* each label's slot width (test_ovpages); Launch's holds "Aether Online" too */
static const uint8_t k_game_label_cap[GAME_LABELS] = { 72, 24, 32, 24, 80, 72, 64, 24 };
static om_ut s_game_label[GAME_LABELS], s_game_name;

/* a row's value: by its place on the panel, on the game panel by the row it is. The UI pool is VDP1 VRAM the cover
 * cache's third slot shares, so only the values that need it are wide. */
#define GAME_VALUE_SLOT(row) ((row) - 1)
typedef char game_rows_visible[GAME_VALUE_SLOT(OM_OGR_RESET) < OM_OV_VIS && GAME_VALUE_SLOT(OM_OGR_PAD) == 7 &&
                               GAME_VALUE_SLOT(OM_OGR_LOADER) == 1 ? 1 : -1];
static om_ut s_value[OM_OV_VIS];

#define REGIONS 5                                          /* GAMES.DB region bits 0..4 */
static const char k_region[REGIONS] = { 'J', 'T', 'U', 'E', 'B' };
static om_ut s_region_flag[REGIONS], s_region_name[REGIONS];

static const uint8_t k_hint_cap[4] = { 80, 96, 96, 88 };   /* the hint templates with their widest letter (and 4, 5) */
static om_ut s_hint[4];                                    /* 0, 1: HINTS_*; 2, 3: the Filter's */

static const char *const k_off_on[2] = { "Off", "On" };
#define ARROW "\xE2\x80\xBA"
static uint32_t s_value_frames[OM_OV_VIS], s_value_key[OM_OV_VIS];   /* a value's marquee clock, and whose it is */
static char s_game_name_text[OM_PG_TITLE_MAX + 16];
static int s_game_name_clip;
static uint32_t s_game_name_frames;                        /* the game's name's marquee clock */
static char s_filter_hint[OM_OVHINT_MAX];
static om_style s_style;
static int s_bar_x0;                                       /* this panel's row left edge: OV_BAR's, or OV_GBAR's */

/* where the panel has slid to, and how its texts move */
typedef struct {
    int slide, clip_x0, clip_x1;
    int marquee;                                           /* 0 none, 1 the selected row's, 2 every one */
    uint16_t fade;
    uint32_t fps;
} panel_look;

void om_ovdraw_style(const om_style *s)
{
    int i;
    s_style = *s;
    for (i = 0; i < TITLES; i++) s_title[i].lut_ok = 0;
    s_genre_label.lut_ok = 0;
    for (i = 0; i < OM_OVR_COUNT; i++) s_setting_label[i].lut_ok = 0;
    for (i = 0; i < OM_OVC_COUNT; i++) s_control_label[i].lut_ok = 0;
    for (i = 0; i < OM_OV_VIS; i++) s_value[i].lut_ok = 0;
    for (i = 0; i < GAME_LABELS; i++) s_game_label[i].lut_ok = 0;
    s_game_name.lut_ok = 0;
}

static int setting_label_cap(int row)
{   /* test_ovpages checks them */
    return row == OM_OVR_SAVEMGR ? 104 : row == OM_OVR_RESELECT ? 88 : row == OM_OVR_IGR ? 72 : 56;
}

static int value_cap(int slot)
{
    if (slot == 0 || slot == GAME_VALUE_SLOT(OM_OGR_PAD) || slot == GAME_VALUE_SLOT(OM_OGR_CHEATS) ||
        slot == GAME_VALUE_SLOT(OM_OGR_IGR)) return 256;
    return slot == GAME_VALUE_SLOT(OM_OGR_LOADER) ? 136 : 120;
}

OM_COLD void om_ovdraw_alloc(void (*alloc)(om_ut *t, int cap, int h))
{
    int i, small_h = om_uf_height(&om_face_small);
    for (i = 0; i < TITLES; i++) alloc(&s_title[i], i == TITLE_LAUNCH ? 104 : 56, om_uf_height(&om_face_title));
    for (i = 0; i < OM_OVR_COUNT; i++)
        if (k_setting_label[i]) alloc(&s_setting_label[i], setting_label_cap(i), small_h);
    for (i = 0; i < OM_OVC_COUNT; i++) alloc(&s_control_label[i], 56, small_h);
    for (i = 0; i < OM_OV_VIS; i++) alloc(&s_value[i], value_cap(i), small_h);
    alloc(&s_genre_label, 56, small_h);
    for (i = 0; i < 4; i++) alloc(&s_hint[i], k_hint_cap[i], small_h);
    for (i = 0; i < GAME_LABELS; i++) alloc(&s_game_label[i], k_game_label_cap[i], small_h);
    alloc(&s_game_name, 504, small_h);                     /* whole, for its marquee */
    for (i = 0; i < REGIONS; i++) {
        alloc(&s_region_flag[i], OM_FLAG_TEX_W, OM_FLAG_H);
        alloc(&s_region_name[i], 48, small_h);
    }
}

/* the first two hint slots hold one pair, rasterised only when the pair or the map changes */
enum { HINTS_PANEL = 0, HINTS_CONTROLS = 4, HINTS_BIND = 6 };   /* om_ovhint_text's */
static uint8_t s_hint_pair = 0xFF;
static om_remap s_hint_map;

static void hint_pair_text(uint8_t pair, const om_remap *map)
{
    char text[OM_OVHINT_MAX];
    uint8_t i;
    int rc = 0;
    if (pair == s_hint_pair && !memcmp(map, &s_hint_map, sizeof *map)) return;
    for (i = 0; i < 2; i++) {
        om_ovhint_text(text, (uint8_t)(pair + i), map);
        rc |= om_ut_text(&s_hint[i], OM_FACE_SMALL, text, 0);
    }
    if (rc < 0) return;                                    /* refused by the frame's budget: again next frame */
    s_hint_pair = pair;
    s_hint_map = *map;
}

void om_ovdraw_hints(const om_remap *m)
{
    char text[OM_OVHINT_MAX];
    uint8_t i;
    om_ovhint_text(s_filter_hint, 2, m);
    for (i = 2; i < 4; i++) {
        om_ovhint_text(text, i, m);
        om_ut_text(&s_hint[i], OM_FACE_SMALL, text, 0);
    }
}

OM_COLD void om_ovdraw_prewarm(void)
{
    int i;
    om_remap map;
    for (i = 0; i < TITLES; i++) om_ut_text(&s_title[i], OM_FACE_TITLE, k_title[i], 0);
    for (i = 0; i < OM_OVR_COUNT; i++)
        if (k_setting_label[i]) om_ut_text(&s_setting_label[i], OM_FACE_SMALL, k_setting_label[i], 0);
    for (i = 0; i < OM_OVC_COUNT; i++)
        om_ut_text(&s_control_label[i], OM_FACE_SMALL,
                   i < OM_OVC_RESET ? om_act_label(om_ovc_act((uint16_t)i)) : "Reset all", 0);
    om_ut_text(&s_genre_label, OM_FACE_SMALL, "Genre", 0);
    for (i = 0; i < GAME_LABELS; i++) om_ut_text(&s_game_label[i], OM_FACE_SMALL, k_game_label[i], 0);
    om_remap_default(&map);
    om_ovdraw_hints(&map);
    hint_pair_text(HINTS_PANEL, &map);
    for (i = 0; i < REGIONS; i++) {
        om_ut_text(&s_region_name[i], OM_FACE_SMALL, om_area_name(k_region[i]), 0);
        om_ut_flag(&s_region_flag[i], om_flag_for(k_region[i]));
    }
}

static uint16_t bar_colour_at(int x)
{
    uint32_t w = (uint32_t)(OM_BX(OV_BAR)->x1 - s_bar_x0);
    return om_c555_mix(s_style.ovbar_l, s_style.ovbar_r, (uint32_t)(x - s_bar_x0) * 256u / w);
}

void om_ovdraw_game_title(const char *name, int marquee)
{   /* at open, not per frame */
    int w = om_box_w(OM_B_OV_TITLE) - s_title[TITLE_LAUNCH].w - 6;
    strncpy(s_game_name_text, name, sizeof s_game_name_text - 1);
    s_game_name_clip = marquee ? -w : w;
    om_ut_text(&s_game_name, OM_FACE_SMALL, s_game_name_text, s_game_name_clip);   /* now: a panel's first frames are short of time */
    s_game_name_frames = 0;
}

/* --- a row: the cursor's bar, the label, the value right-aligned --- */
static void draw_cursor_bar(const panel_look *look, int x0, int x1, int y, int h)
{
    om_v1_quad(x0 + look->slide, y, x1 + look->slide, y + h - 1, s_style.ovbar_base, OM_VRAM_GOUR + 8u * OM_G_OVBAR,
               OM_V1_CLIP, Z_OVBAR);
    om_v1_quad(x0 + look->slide, y, x0 + 1 + look->slide, y + h - 1, s_style.acc2, 0, OM_V1_CLIP, Z_OVBAR);
}

static void draw_value(const panel_look *look, int slot, const char *s, int x, int base, int selected, uint16_t ink)
{   /* x: where its room begins */
    om_ut *value = &s_value[slot];
    int x1 = OM_BX(OV_VALUE)->x1, w = x1 + 1 - x, marquee = look->marquee > 1 || (look->marquee && selected);
    om_ut_text(value, OM_FACE_SMALL, s, marquee ? -w : w);
    if (value->key != s_value_key[slot]) {                 /* a new value: its marquee starts over */
        s_value_key[slot] = value->key;
        s_value_frames[slot] = 0;
    }
    om_ut_colors(value, ink, selected ? bar_colour_at(x1 - 20) : s_style.ov_eff, look->fade);
    if (value->w == value->full_w && value->full_w > w) {
        int32_t period = om_marquee_period(value->full_w, w);
        int32_t offset = om_marquee_off(s_value_frames[slot]++, value->full_w, w, look->fps);
        int left = x + look->slide, right = x1 + look->slide, top = base - value->asc;
        om_ut_marquee(value, left, left > look->clip_x0 ? left : look->clip_x0,
                      right < look->clip_x1 ? right : look->clip_x1, top, top + value->h - 1, base, offset, period,
                      Z_OVVAL - 2 * slot);
    } else
        om_ut_draw_base(value, x1 + 1 - value->w + look->slide, base, OM_V1_CLIP, Z_OVTXT);
}

/* place: from the panel's top; dim: in the dim colour even when selected (it still edits) */
static void draw_row(const panel_look *look, int place, int slot, int selected, int dim, om_ut *label,
                     const char *value)
{
    const om_box *bar = OM_BX(OV_BAR);
    int y = bar->y0 + OM_OV_ROW_H * place, base = OM_OV_ROW0_MID + OM_OV_ROW_H * place + om_face_small.mid;
    int x = s_bar_x0 + 4;
    if (selected) draw_cursor_bar(look, s_bar_x0, bar->x1, y, OM_OV_ROW_H);
    om_ut_colors(label, dim ? s_style.dim : selected ? s_style.txt : s_style.row,
                 selected ? bar_colour_at(x) : s_style.ov_eff, look->fade);
    om_ut_draw_base(label, x + look->slide, base, OM_V1_CLIP, Z_OVTXT);
    if (value)
        draw_value(look, slot, value, om_ov_value_x0(x, label->w), base, selected, dim ? s_style.dim : s_style.txt);
}

static void draw_scroll_mark(int top, int rows, int slide)
{   /* 1 px at OV_BAR's right edge, only when the list has more rows than fit */
    const om_box *bar = OM_BX(OV_BAR);
    int height = OM_OV_VIS * OM_OV_ROW_H, y = bar->y0 + height * top / rows, h = height * OM_OV_VIS / rows;
    if (rows > OM_OV_VIS)
        om_v1_quad(bar->x1 + slide, y, bar->x1 + slide, y + h - 1, s_style.dim, 0, OM_V1_CLIP, Z_OVBAR);
}

/* --- the per-game panel (size over speed: a handful of rows, only while it is open) --- */
const char om_ov_igr_note[] = "In-game reset is off while cheats are on";

typedef struct { om_ut *label; const char *value; int dim; char text[56]; } row_view;   /* text: room for a value */

static int write_number(char *o, unsigned v)
{   /* v (0..999) in decimal, NUL-terminated: its length */
    char digits[4];
    int n = 0, i;
    do { digits[n++] = (char)('0' + v % 10u); v /= 10u; } while (v && n < 3);
    for (i = 0; i < n; i++) o[i] = digits[n - 1 - i];
    o[n] = 0;
    return n;
}

static OM_COLD int resolved_on(row_view *row, uint8_t choice, int default_on)
{   /* "Default" shows what it resolves to, dimmed */
    row->dim = choice != OM_PG_ON && choice != OM_PG_OFF;
    return row->dim ? default_on : choice == OM_PG_ON;
}

static OM_COLD void cheats_row(row_view *row, const om_overlay *ov, const om_ovgame *panel)
{   /* A opens the list */
    int on = resolved_on(row, panel->g->cheats, (ov->defs & OM_OVD_CHEATS) != 0);
    row->label = &s_game_label[GAME_CHEATS];
    row->value = row->text;
    if (panel->ch_notice == OM_CPN_NOTSUP) strcpy(row->text, "CHEATS NOT SUPPORTED FOR THIS GAME");
    else if (panel->ch_notice == OM_CPN_NEEDCWX) strcpy(row->text, "Cheats need CWX loader");
    else if (panel->g->cheat_trip) strcpy(row->text, "Stopped last time");
    else if (panel->ch_ok && !panel->ch_n) strcpy(row->text, "None");
    else if (!on || !panel->ch_ok) strcpy(row->text, k_off_on[on]);
    else {                                                 /* "<n> of <m> on" */
        char *end = row->text + write_number(row->text, panel->ch_on);
        strcpy(end, " of ");
        end += 4 + write_number(end + 4, panel->ch_n);
        strcpy(end, " on");
    }
    strcat(row->text, " " ARROW);
    if (panel->ch_notice == OM_CPN_NOTSUP || panel->ch_notice == OM_CPN_NEEDCWX || panel->g->cheat_trip) row->dim = 0;
}

static OM_COLD void reset_row(row_view *row, const om_ovgame *panel)
{
    row->label = &s_setting_label[OM_OVR_IGR];
    row->value = k_off_on[resolved_on(row, panel->g->igr, panel->igr_def != 0)];
    if (panel->ch_notice == OM_CPN_NOIGR) {
        row->value = "Off: JHL not supported";
        row->dim = 0;
    } else if (panel->ch_notice == OM_CPN_IGROFF || panel->ch_notice == OM_CPN_ONE) {
        if (panel->ch_notice == OM_CPN_IGROFF) { row->value = k_off_on[0]; row->dim = 0; }
        strcat(strcat(strcpy(row->text, row->value), OM_SEP_DOT), om_ov_igr_note);
        row->value = row->text;
    }
}

static OM_COLD void game_row(row_view *row, int which, const om_overlay *ov, const om_ovgame *panel)
{
    const om_pergame *game = panel->g;
    row->label = &s_game_label[GAME_RESET];
    row->value = NULL;
    row->dim = 0;
    switch (which) {
    case OM_OGR_LAUNCH:                                    /* A starts the game, or an Aether Online disc goes online */
        row->label = &s_game_label[GAME_LAUNCH];
        om_ut_text(row->label, OM_FACE_SMALL, panel->aonline ? "Aether Online" : "Launch", 0);
        break;
    case OM_OGR_DISC: row->label = &s_game_label[GAME_DISC]; row->value = panel->disc; break;
    case OM_OGR_LOADER: row->label = &s_setting_label[OM_OVR_LOADER]; row->value = panel->loader; break;
    case OM_OGR_SAVES:
        row->label = &s_game_label[GAME_SAVES];
        row->value = k_off_on[resolved_on(row, game->saves, (ov->defs & OM_OVD_SAVES) != 0)];
        break;
    case OM_OGR_SLOT:
        row->label = &s_game_label[GAME_SLOT];
        row->text[0] = (char)('0' + (game->slot <= 9 ? game->slot : 0));
        row->text[1] = 0;
        row->value = game->slot == OM_PG_SLOT_ASK ? "Ask" : row->text;
        break;
    case OM_OGR_SAVEMGR: row->label = &s_game_label[GAME_SAVEMGR]; row->value = ARROW; break;
    case OM_OGR_CHEATS: cheats_row(row, ov, panel); break;
    case OM_OGR_IGR: reset_row(row, panel); break;
    case OM_OGR_PAD:                                       /* never edits */
        row->label = &s_game_label[GAME_PAD];
        row->value = panel->pad_note ? panel->pad_note : "Default";
        break;
    default:                                               /* OM_OGR_RESET: asks twice, in its value's slot */
        if (ov->rcur) {
            char ask[] = "Press A again";
            ask[6] = om_act_letter(OM_ACT_OK);
            row->label = &s_value[GAME_VALUE_SLOT(OM_OGR_RESET)];
            om_ut_text(row->label, OM_FACE_SMALL, ask, 0);
        }
        break;
    }
    if (!game->id[0] && which != OM_OGR_LAUNCH && which != OM_OGR_DISC) row->dim = 1;   /* nothing to remember it by */
}

static OM_COLD void draw_game_cover(int slide)
{   /* the list's cover scaled into the panel, or its NO ART card without the words */
    const om_box *box = OM_BX(OV_COVER);
    int x0 = box->x0 + slide, x1 = box->x1 + slide, w, h, tall;
    uint32_t tex;
    if (!om_art_loading() && om_art_hero(&tex, &w, &h, &tall)) {
        om_v1_scaled(x0, box->y0, x1, tall ? box->y1 : box->y0 + (x1 - x0), tex, w, h, 0, 0, OM_V1_CLIP, Z_OVBAR);
        return;
    }
    om_v1_quad(x0, box->y0, x1, box->y1, om_c555_rgb(0x78788C), 0, OM_V1_CLIP, Z_OVBAR);
    om_v1_quad(x0 + 2, box->y0 + 2, x1 - 2, box->y1 - 2, om_c555_rgb(0x282830), 0, OM_V1_CLIP, Z_OVTXT);
}

static OM_COLD void draw_game_panel(const panel_look *look, const om_overlay *ov, const om_ovgame *panel)
{
    int at, rows = panel->only ? ov->count : om_ogr_rows(ov);
    draw_game_cover(look->slide);
    s_bar_x0 = OM_BX(OV_GBAR)->x0;
    for (at = ov->top; at < ov->top + OM_OV_VIS && at < rows; at++) {
        int which = om_ogr(ov, (uint16_t)at);
        row_view row;
        game_row(&row, which, ov, panel);
        draw_row(look, at - ov->top, which ? GAME_VALUE_SLOT(which) : 0, ov->row == at, row.dim, row.label, row.value);
    }
    draw_scroll_mark(ov->top, rows, look->slide);
}

/* --- Settings, its Controls page, the Filter: they only sequence the rows, so for size --- */
#define FOR_SIZE __attribute__((optimize("Os")))

static FOR_SIZE void draw_controls(const panel_look *look, const om_overlay *o, const om_remap *pad)
{   /* each action's mapped letter, then "Reset all" ("Done" when the map is the default already) */
    om_remap defaults;
    int row;
    om_remap_default(&defaults);
    for (row = o->top; row < o->top + OM_OV_VIS && row < OM_OVC_COUNT; row++) {
        char letter[2] = { 0, 0 };
        const char *value = letter;
        if (row == OM_OVC_RESET) value = memcmp(&defaults, pad, sizeof defaults) ? ARROW : "Done";
        else if (o->bind && o->row == row) value = "Press a button\xE2\x80\xA6";
        else letter[0] = om_btn_letter(pad->btn[om_ovc_act((uint16_t)row)]);
        draw_row(look, row - o->top, row - o->top, o->row == row, 0, &s_control_label[row], value);
    }
    draw_scroll_mark(o->top, OM_OVC_COUNT, look->slide);
}

static FOR_SIZE const char *setting_value(int row, const om_settings *set, const char *theme_name, char text[32])
{
    static const char *const k_anim[3] = { "Full", "Reduced", "Off" };
    switch (row) {
    case OM_OVR_THEME:                                     /* "saturn" -> "Saturn" */
        strncpy(text, theme_name, 31);
        text[31] = 0;
        if (text[0] >= 'a' && text[0] <= 'z') text[0] = (char)(text[0] - 32);
        return text;
    case OM_OVR_CLOCK: return set->clock24 ? "24h" : "12h";
    case OM_OVR_MUSIC:                                     /* the switch and the volume in one row */
        if (!set->music) return "Off";
        strcpy(text, "Vol ");
        write_number(text + 4, set->music_vol >= 1 && set->music_vol <= 10 ? set->music_vol : 10);
        return text;
    case OM_OVR_SFX: return k_off_on[set->sfx != 0];
    case OM_OVR_ANIM: return k_anim[set->anim < 3 ? set->anim : 0];
    case OM_OVR_SAFE: return om_safe_label(set->overscan);
    case OM_OVR_LOADER: return om_loader_label(set->loader);
    case OM_OVR_RESELECT: return set->reselect ? "Select" : "Off";
    case OM_OVR_SAVER:
        if (!set->saver_min) return "Off";
        strcpy(text, "5 min");
        text[0] = om_saver_key(set->saver_min)[0];
        return text;
    case OM_OVR_IGR: return k_off_on[set->igr != 0];
    case OM_OVR_SAVES: return k_off_on[set->saves != 0];
    default: return ARROW;                                 /* opens a page or a popup */
    }
}

static FOR_SIZE void draw_settings(const panel_look *look, const om_overlay *o, const om_settings *set,
                                   const char *theme_name)
{
    char text[32];
    int row;
    for (row = o->top; row < o->top + OM_OV_VIS && row < OM_OVR_COUNT; row++)
        draw_row(look, row - o->top, row - o->top, o->row == row, 0,
                 row == OM_OVR_SAVES ? &s_game_label[GAME_SAVES] : &s_setting_label[row],
                 setting_value(row, set, theme_name, text));
    draw_scroll_mark(o->top, OM_OVR_COUNT, look->slide);
}

static FOR_SIZE void draw_filter(const panel_look *look, const om_overlay *o, uint8_t regions, const char *genre_name)
{   /* the genre, then a row a region: flag and name, dimmed by half when it is filtered out */
    const om_box *bar = OM_BX(OV_BAR), *flag = OM_BX(OV_RFLAG), *name = OM_BX(OV_RNAME);
    int i;
    draw_row(look, 0, 0, o->row == 0, 0, &s_genre_label, o->genre < 0 ? "All" : genre_name);
    for (i = 0; i < REGIONS; i++) {
        int y = OM_OV_RROW0 + OM_OV_RROW_H * i, selected = o->row == 1 && o->rcur == i;
        int shown = !regions || ((regions >> i) & 1);
        uint16_t level = (uint16_t)(shown ? look->fade : look->fade / 2);
        if (selected) draw_cursor_bar(look, bar->x0, bar->x1, y, OM_OV_RROW_H);
        om_ut_flag_colors(&s_region_flag[i], om_flag_for(k_region[i]),
                          selected ? bar_colour_at(flag->x0) : s_style.ov_eff, level);
        om_ut_draw(&s_region_flag[i], flag->x1 + 1 - OM_FLAG_TEX_W + look->slide, y + 3, OM_V1_CLIP, Z_OVTXT);
        om_ut_colors(&s_region_name[i], selected ? s_style.txt : s_style.row,
                     selected ? bar_colour_at(name->x0) : s_style.ov_eff, level);
        om_ut_draw_base(&s_region_name[i], name->x0 + look->slide, y + 7 + om_face_small.mid, OM_V1_CLIP, Z_OVTXT);
    }
}

/* --- the panel --- */
static FOR_SIZE void draw_body(int slide)
{   /* opaque over the dimmed menu, in a 1 px light frame (the cover card's) */
    const om_box *ov = OM_BX(OVERLAY);
    int x0 = ov->x0 + slide, x1 = ov->x1 + slide;
    uint16_t edge = om_ui_mix((uint16_t)(om_v2_bg_at(250, 120) | 0x8000u), 0xFFFF, 60);
    om_v1_quad(x0 + 1, ov->y0 + 1, x1 - 1, ov->y1 - 1, s_style.ov_eff, 0, OM_V1_CLIP, Z_OVFRAME);
    om_v1_quad(x0, ov->y0, x1, ov->y0, edge, 0, OM_V1_CLIP, Z_OVFRAME);
    om_v1_quad(x0, ov->y1, x1, ov->y1, edge, 0, OM_V1_CLIP, Z_OVFRAME);
    om_v1_quad(x0, ov->y0, x0, ov->y1, edge, 0, OM_V1_CLIP, Z_OVFRAME);
    om_v1_quad(x1, ov->y0, x1, ov->y1, edge, 0, OM_V1_CLIP, Z_OVFRAME);
}

static FOR_SIZE void draw_title(const panel_look *look, om_ut *title, int with_game)
{
    const om_box *box = OM_BX(OV_TITLE);
    int base = OM_OV_TITLE_MID + om_face_title.mid, x = box->x0 + title->w + 6, w = box->x1 - x + 1;
    int32_t offset, period;
    om_ut_colors(title, s_style.txt, s_style.ov_eff, look->fade);
    om_ut_draw_base(title, box->x0 + look->slide, base, OM_V1_CLIP, Z_OVTXT);
    if (!with_game) return;
    om_ut_text(&s_game_name, OM_FACE_SMALL, s_game_name_text, s_game_name_clip);
    offset = om_marquee_off(s_game_name_frames++, s_game_name.full_w, w, look->fps);
    period = om_marquee_period(s_game_name.full_w, w);
    om_ut_colors(&s_game_name, s_style.dim, s_style.ov_eff, look->fade);
    om_ut_draw_box(&s_game_name, x + look->slide, box->x1 + look->slide, base, 0, offset, period, OM_V1_CLIP,
                   Z_OVGTITLE, Z_OVGTITLE);
}

static FOR_SIZE void draw_hints(const panel_look *look, om_ut *hint)
{   /* a pair side by side (the second starts with its own separator dot) */
    int base = OM_OV_HINT_MID + om_face_small.mid, x = OM_BX(OV_HINT)->x0 + look->slide;
    om_ut_colors(&hint[0], s_style.dim, s_style.ov_eff, look->fade);
    om_ut_colors(&hint[1], s_style.dim, s_style.ov_eff, look->fade);
    om_ut_draw_base(&hint[0], x, base, OM_V1_CLIP, Z_OVTXT);
    om_ut_draw_base(&hint[1], x + hint[0].w + 4, base, OM_V1_CLIP, Z_OVTXT);
}

FOR_SIZE void om_ovdraw(const om_overlay *o, uint8_t kind, const om_settings *s, const char *theme_name,
                        const char *genre_name, const om_ovgame *panel, int slide, uint16_t fade, uint32_t frame,
                        uint32_t fps, int marquee)
{
    const om_box *ov = OM_BX(OVERLAY);
    panel_look look = { slide, ov->x0 + slide, ov->x1 + slide > 319 ? 319 : ov->x1 + slide, marquee, fade, fps };
    int controls = kind == OM_OV_SETTINGS && o->page == OM_OVP_CONTROLS;
    (void)frame;
    if (look.clip_x0 > 319) return;
    s_bar_x0 = OM_BX(OV_BAR)->x0;
    om_v1_clip(look.clip_x0, ov->y0, look.clip_x1, ov->y1, Z_OVCLIP);
    draw_body(slide);
    draw_title(&look, &s_title[kind == OM_OV_GAME ? TITLE_LAUNCH : kind != OM_OV_SETTINGS ? TITLE_FILTER :
                               controls ? TITLE_CONTROLS : TITLE_SETTINGS], kind == OM_OV_GAME);
    if (kind != OM_OV_GAME && kind != OM_OV_SETTINGS) {
        draw_filter(&look, o, s->filter_region, genre_name);
        om_ut_text(&s_hint[2], OM_FACE_SMALL, s_filter_hint, 0);   /* the list may have borrowed it */
        draw_hints(&look, &s_hint[2]);
        return;
    }
    hint_pair_text(!controls ? HINTS_PANEL : o->bind ? HINTS_BIND : HINTS_CONTROLS, &s->pad);
    if (kind == OM_OV_GAME) {
        if (panel) draw_game_panel(&look, o, panel);
    } else if (controls)
        draw_controls(&look, o, &s->pad);
    else
        draw_settings(&look, o, s, theme_name);
    if (kind != OM_OV_GAME || !panel || !panel->only) draw_hints(&look, &s_hint[0]);
}
