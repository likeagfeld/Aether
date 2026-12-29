/* menu/views/folders.c -- the Folders view. BSD-3-Clause. */
#include <string.h>
#include "anim.h"
#include "art.h"
#include "audio.h"
#include "artsched.h"
#include "browse.h"
#include "clock.h"
#include "diag.h"
#include "fade.h"
#include "boottime.h"
#include "interstitial.h"
#include "fatal.h"
#include "folders.h"
#include "onboot.h"
#include "onini.h"
#include "fwcheck.h"
#include "menuimg.h"
#include "idle.h"
#include "saverview.h"
#include "info.h"
#include "drive.h"
#include "keep.h"
#include "launch.h"
#include "layout.h"
#include "logo.h"
#include "libsort.h"
#include "loader.h"
#include "loading.h"
#include "cheats.h"
#include "discset.h"
#include "marquee.h"
#include "msgfmt.h"
#include "omlayout.h"
#include "online.h"
#include "onsess.h"
#include "overlay.h"
#include "ovdraw.h"
#include "pad.h"
#include "padkind.h"
#include "persist.h"
#include "popup.h"
#include "hang.h"
#include "hdrmark.h"
#include "pergame.h"
#include "pgsplan.h"
#include "savegen.h"
#include "impscan.h"
#include "match.h"
#include "rtc.h"
#include "safearea.h"
#include "satiator.h"
#include "satfs.h"
#include "sd.h"
#include "slotpick.h"
#include "text.h"
#include "themes.h"
#include "title.h"
#include "uiline.h"
#include "uitext.h"
#include "uiview.h"
#include "v1.h"
#include "vdp2theme.h"
#ifdef OMSAT_FAKECARD
#include "fakepad.h"
#include "fakesat.h"
#endif

/* code that runs once per event (a launch, a key press, a list load), never per frame,
 * is optimized for size, out of line (folders.c is otherwise -O2) */
#define OM_COLD __attribute__((cold, noinline, optimize("Os")))
#define NSLOT 12                 /* rows top-2 .. top+9: 8 visible, one sliding in at each end, one prefetched */
#define LIST_SLIDE 60            /* px a new list slides in from on folder enter / back */
#define OM_RASTER_BUDGET_US 2500 /* rasterisation time a frame (the first is always allowed) */
#define OM_RASTER_BUDGET_OV_US 1000 /* while the overlay slides, its NBG2 cells come first (N1) */

static char g_status[OM_TOAST_MSG], g_status_next[OM_TOAST_MSG];
/* The body may not reach LOADBG.BIN's LW region, which the loading screen is still playing from while the
 * body is read (a larger LAUNCHER.BIN on the card fails with OM_E_RANGE, launch.c). */
static om_launch_bufs s_launch_bufs = { NULL, (uint8_t *)OM_CT(OM_LAUNCHER_LOAD), OM_LAUNCHER_BODY_CAP,
                               (om_handoff *)OM_CT(OM_LW_HANDOFF) };
typedef char lhdr_fits[OM_LNCH_HDR <= OM_ART_LEND_BYTES ? 1 : -1];
static const om_launch_bufs *launch_bufs(void)
{
    s_launch_bufs.hdr = om_art_lend();
    return &s_launch_bufs;
}
static om_sortctx g_sort;
static om_browse g_list;
static om_persist g_prefs;
static om_overlay g_overlay;
static om_clock g_clock;

/* --- view state ------------------------------------------------------------------------------------------------ */
/* Row slots always hold the plain (item-face, fade-cut) look, keyed by item number mod NSLOT; a slot is
 * rewritten only for an item two or more rows off screen, so VDP1 never reads a row texture while it changes. */
/* discs: how many a set's row stands for */
typedef struct { om_ut title, flag; int32_t item; uint8_t has_flag, discs; } row_slot;
static row_slot g_row[NSLOT];
static uint8_t s_selected_discs;               /* the selected row's pill (row_slot discs) */
static om_ut2 s_selected_text, s_crumb_tex, s_title_tex, s_meta_tex, s_toast_tex;
static int32_t s_selected_item = -1;
static om_ut s_wordmark, s_wordmark_online, s_clock_tex, s_count_tex, s_no_art_tex, s_toast_rc_tex, s_selected_flag, s_toast_star;
/* globe: the Online row */
static om_ut s_hint_tex[OM_NHINTS], s_hint_badge[OM_NHINTS], s_icon_folder[2], s_icon_star[2], s_icon_globe[2];
static uint32_t g_status_serial;
#define DRIVE_CAN(what) ((om_drive_now->can & (what)) != 0)       /* OM_DRV_* */
static uint8_t s_status_auto;
static int16_t s_badge_x[OM_NHINTS], s_label_x[OM_NHINTS];
static om_style g_style;
static om_toast g_toast;
static om_tween s_cursor_y, s_scroll_y, s_list_x, s_list_fade, s_cover_rise, g_overlay_slide, s_star_pop, s_scrollbar_y;
static uint32_t g_fps, g_frame, s_marquee_row, s_marquee_title, s_marquee_meta, s_marquee_crumb, s_marquee_toast;
static uint32_t g_content_serial;                  /* bumped when favourites or the card data under the view change */
/* A missed frame (more than one V-blank between two slSynch returns) is charged to the iteration's
 * costliest phase. */
enum { PH_INPUT, PH_THEME, PH_SAVE, PH_INFO, PH_ART, PH_RASTER, PH_DRAW, PH_COUNT };
static uint32_t g_phase_us[PH_COUNT], s_phase_max[PH_COUNT], s_phase_missed[PH_COUNT];
typedef struct { uint16_t frc; uint32_t vb; } time_mark;
static time_mark time_now(void) { time_mark m; m.frc = om_ut_frc(); m.vb = om_v2_vblanks(); return m; }
static uint32_t us_since(time_mark m)
{   /* FRT us, plus whole FRT wraps until it is at least the V-blanks seen minus one frame */
    uint32_t us = om_ut_frc_us((uint16_t)(om_ut_frc() - m.frc)), wrap = om_ut_frc_us(0xFFFFu) + 1u;
    uint32_t vb = om_v2_vblanks() - m.vb, floor_us = vb > 1u ? (vb - 1u) * 16683u : 0u;
    while (us < floor_us) us += wrap;
    return us;
}
static void phase_add(int ph, time_mark m) { g_phase_us[ph] += us_since(m); }
static uint32_t s_art_shown = 0xFFFFFFFFu, s_frame_us_worst, s_frame_us_shown, s_draw_count_max;
static uint8_t s_draw_full_told;
static int32_t s_star_item = -1;
static uint8_t s_star_add, g_overlay_shown, g_scroll_held;
static uint32_t s_online_was;          /* the last Online press flags (the connect screen opening) */
static uint32_t s_bind_vblank;         /* the vblank Controls' button wait last counted to */
static om_load_game *s_pending_launch;    /* a launch waiting on Online's "Disconnect to play this?" (run_launch) */
static uint8_t g_redraw_panels;     /* the Safe area changed: NBG2 redraws every panel cell next frame */
static uint16_t s_last_top, s_last_cur;
static char s_title_shown[160], s_meta_shown[200], s_crumb_shown[200], s_toast_shown[OM_TOAST_MSG];

void om_folders_status(const char *msg)
{   /* every post gets a new serial, so the same rc error twice is shown twice */
    strncpy(g_status, msg, sizeof g_status - 1);
    g_status[sizeof g_status - 1] = 0;
    g_status_serial++;
    s_status_auto = 0;
}

/* A read-only getter so the diagnostics screen. */
void om_folders_miss_total(uint32_t *total, char *worst_tag, uint32_t *worst_count)
{
    static const char tag[PH_COUNT] = { 'I', 'T', 'S', 'N', 'A', 'R', 'D' };
    uint32_t i, t = 0, w = 0, wi = 0;
    for (i = 0; i < PH_COUNT; i++) {
        t += s_phase_missed[i];
        if (s_phase_missed[i] > w) { w = s_phase_missed[i]; wi = i; }
    }
    *total = t;
    *worst_tag = tag[wi];
    *worst_count = w;
}

static void status_auto(const char *msg)
{
    if (g_status_serial != g_toast.serial && !s_status_auto && om_msg_is_error(g_status))
        return;
    om_folders_status(msg);
    s_status_auto = 1;
}

void om_folders_status_soft(const char *msg)
{
    if ((g_status_serial != g_toast.serial || om_msg_is_error(g_status)) && g_status[0]) {
        if (!g_status_next[0]) {
            strncpy(g_status_next, msg, sizeof g_status_next - 1);
            g_status_next[sizeof g_status_next - 1] = 0;
        }
        return;
    }
    status_auto(msg);
}

static void sd_quiet(void)
{
    om_audio_sd_pause();
    om_art_invalidate();                                   /* also an idle prefetch's file (the cache stays) */
}

/* --- colours ------------------------------------------------------------------------------------------------------ */
uint16_t om_ui_mix(uint16_t a, uint16_t b, uint32_t a255)
{
    return (uint16_t)(om_c555_mix((uint16_t)(a | 0x8000u), (uint16_t)(b | 0x8000u), (a255 * 256u + 127u) / 255u) | 0x8000u);
}

static uint16_t panel_over_backdrop(uint16_t panel, int x, int y)
{   /* a panel pixel as the screen shows it: NBG2 over NBG1 at the theme ratio (D1) */
    return (uint16_t)(om_c555_cc(panel, om_v2_bg_at(x, y), g_style.ratio) | 0x8000u);
}

static void gouraud_across(int slot, uint16_t l, uint16_t r, uint16_t *base)
{   /* a horizontal Gouraud fade l -> r: COLR = the midpoint, the table +-half the difference */
    int ch[3][2], i;
    uint16_t m = 0x8000u, gl, gr;
    for (i = 0; i < 3; i++) {
        int a = (l >> (5 * i)) & 31, b = (r >> (5 * i)) & 31, mid = (a + b + 1) / 2;
        m = (uint16_t)(m | (mid << (5 * i)));
        ch[i][0] = a - mid; ch[i][1] = b - mid;
    }
    gl = om_v1_gour_delta(ch[0][0], ch[1][0], ch[2][0]);
    gr = om_v1_gour_delta(ch[0][1], ch[1][1], ch[2][1]);
    om_v1_gouraud(OM_VRAM_GOUR + 8u * (uint32_t)slot, gl, gr, gr, gl);
    *base = m;
}

static uint16_t g_bar_base, g_hair_base[2];
/* The start-up interstitial's sequenced fade-in (interstitial.h), 0..256, per frame: the wordmark, clock
 * and hairline (g_wordmark_in), then the panels (NBG2's ratio, interstitial.c), then everything else (g_content_in). */
static uint16_t g_wordmark_in = 256, g_content_in = 256;
#define OV_DIM    120
#define OV_VEIL   140
#define VEIL_MASK (NBG1ON | NBG2ON | BACKON)
static uint16_t g_content_in_full = 256;
static int16_t g_veil[3];
/* the panel's opening (0..256) g_veil was made for; style_update forgets it */
static uint16_t g_veil_opening = 0xFFFFu;

static OM_COLD void veil_update(uint32_t op)
{
    uint16_t bg = op ? om_v2_bg_at(160, 112) : 0, g;
    int k;
    for (k = 0; k < 3; k++) g_veil[k] = (int16_t)-(int)((((uint32_t)bg >> (5 * k)) & 31u) * 8u * OV_VEIL * op >> 16);
    k = (g_veil[0] + g_veil[1] + g_veil[2]) / 24;             /* the logo: one grey step (per channel tints it) */
    g = om_v1_gour_delta(k, k, k);
    om_v1_gouraud(OM_VRAM_GOUR + 8u * OM_G_DIM, g, g, g, g);
    g_veil_opening = (uint16_t)op;
}
static uint32_t to255(uint16_t f256) { return (f256 * 255u) >> 8; }
static uint16_t list_fade(void)
{
    uint16_t f = (uint16_t)om_tween_value(&s_list_fade);
    return f < g_content_in ? f : g_content_in;
}

static void hair_update(uint16_t f256)
{
    uint16_t hair[3];
    hair[0] = om_ui_mix(om_v2_bg_at(OM_BX(HAIR)->x0, OM_BX(HAIR)->y0), g_style.acc, (100u * f256) >> 8);
    hair[1] = om_ui_mix(om_v2_bg_at(OM_HAIR_PEAK, OM_BX(HAIR)->y0), g_style.acc, (200u * f256) >> 8);
    hair[2] = (uint16_t)(om_v2_bg_at(OM_BX(HAIR)->x1, OM_BX(HAIR)->y0) | 0x8000u);
    gouraud_across(OM_G_HAIR_L, hair[0], hair[1], &g_hair_base[0]);
    gouraud_across(OM_G_HAIR_R, hair[1], hair[2], &g_hair_base[1]);
}

static void bar_update(uint16_t f256)
{   /* the cursor bar's Gouraud quad toward the list panel; 256 = as style_update set it */
    gouraud_across(OM_G_BAR, (uint16_t)(om_c555_mix(g_style.list_eff, g_style.bar_l, f256) | 0x8000u),
               (uint16_t)(om_c555_mix(g_style.list_eff, g_style.bar_r, f256) | 0x8000u), &g_bar_base);
}

static OM_COLD void style_update(void)
{
    const om_theme *t = om_v2_theme();
    uint16_t panel = (uint16_t)(t->panel | 0x8000u), txt = (uint16_t)(t->text | 0x8000u);
    om_v2_set_safe(&g_om_safe);                                   /* sample the backdrop where it shows */
    g_style.panel = panel;
    g_veil_opening = 0xFFFFu;                                          /* a new backdrop: the veil follows it */
    g_style.ratio = t->panel_alpha >= 100 ? 0 : om_cc_ratio(t->panel_alpha);
    g_style.txt = txt;
    g_style.acc = (uint16_t)(t->cursor | 0x8000u);
    g_style.acc2 = (uint16_t)(t->text_hi | 0x8000u);
    g_style.row = om_ui_mix(txt, panel, 38);                          /* mockup (198,206,222) */
    g_style.dim = om_ui_mix(txt, panel, 97);                          /* mockup (140,152,175) */
    g_style.faint = om_ui_mix(txt, panel, 158);                       /* mockup (85,96,120) */
    g_style.gold = om_c555_rgb(0xFFD65A);                             /* the favourite star (brief) */
    g_style.folder = om_c555_rgb(0xF0BE5A);
    g_style.err = om_c555_rgb(0xFFA08C);
    g_style.list_eff = t->panel_alpha >= 100 ? panel : panel_over_backdrop(panel, 95, 107);
    g_style.det_eff = t->panel_alpha >= 100 ? panel : panel_over_backdrop(panel, 95, 185);
    g_style.ov_eff = t->panel_alpha >= 100 ? panel : panel_over_backdrop(panel, 250, 120);
    g_style.bar_l = om_ui_mix(g_style.list_eff, g_style.acc, 235); /* mockup: 235 * (1 - 0.55 t) over the panel */
    g_style.bar_r = om_ui_mix(g_style.list_eff, g_style.acc, 106);
    g_style.ovbar_l = om_ui_mix(g_style.ov_eff, g_style.acc, 235);
    g_style.ovbar_r = om_ui_mix(g_style.ov_eff, g_style.acc, 106);
    bar_update(g_content_in);
    gouraud_across(OM_G_OVBAR, g_style.ovbar_l, g_style.ovbar_r, &g_style.ovbar_base);
    hair_update(256);
    om_art_jp_lut(g_style.txt, g_style.det_eff);
    om_ovdraw_style(&g_style);
    g_content_serial++;
    {   /* every LUT is rewritten with the new colours on the next draw */
        int i;
        for (i = 0; i < NSLOT; i++) { g_row[i].title.lut_ok = g_row[i].flag.lut_ok = 0; g_row[i].item = -1; }
    s_selected_item = -1;
    }
    om_v2_set_safe(NULL);
}

/* --- data helpers (unchanged behaviour) ------------------------------------------------------------------------- */
static int game_lookup(const om_card *c, uint16_t idx, om_lib_entry *e, om_game *g)
{
    om_libidx_entry(&c->lib, idx, e);
    return !c->db_rc && e->key[0] && om_gamesdb_find(&c->db, e->key, g);
}

static OM_COLD uint32_t set_disc_count(const om_card *c, uint16_t idx)
{
    static const om_libidx *lib;
    static uint32_t fp, n;
    static uint16_t at = 0xFFFF;
    uint16_t opt[1];
    if (!om_sort_set_row(&g_sort, idx)) return 0;
    if (at != idx || lib != &c->lib || fp != c->lib.fingerprint) {
        lib = &c->lib; fp = c->lib.fingerprint; at = idx;
        (void)om_discset_opts(&c->lib, idx, opt, 1, &n);
    }
    return n;
}

/* The name the details card, the panel and the loading screen show (title.h om_title); a set's row: its
 * title, else its list name (libsort.h: its folder's, or its own with "(Disc 1)" cut), never a " (Disc n)" */
static OM_COLD void game_title(const om_card *c, uint16_t idx, const om_lib_entry *e, const om_game *g, char *out,
                               uint32_t cap)
{
    om_lib_entry e1;
    uint32_t n;
    if (!om_sort_set_row(&g_sort, idx)) { om_title(&c->lib, e, g, out, cap); return; }
    if (om_entry_name(&c->lib, e, g, &n) == om_entry_raw(&c->lib, e, &n)) { om_sortkey_name(&g_sort, idx, out, cap); return; }
    e1 = *e;
    e1.disc_total = 1;
    om_title(&c->lib, &e1, g, out, cap);
}

/* the disc a set's row starts by default as the list knows it (no SD read): the one last played (Recently Played),
 * else 1 */
static OM_COLD uint32_t set_last_disc(const om_card *c, uint16_t row)
{
    uint16_t set = om_discset_id(&c->lib, row);
    uint32_t i, d;
    for (i = 0; i < g_prefs.recent.n; i++)
        if (g_prefs.recent.idx[i] < c->lib.count && om_discset_id(&c->lib, g_prefs.recent.idx[i]) == set &&
            (d = c->lib.table[32u * g_prefs.recent.idx[i] + 0x10]) >= 1 && d <= 9)   /* a disc the set lists */
            return d;
    return 1;
}

static om_ut s_pill_digit[3], s_pill_word;
#define PILL_PAD 3                                        /* discset.h OM_DS_PILL_W's pads */
static om_ut *pill_digit(uint32_t discs)
{
    char dg[2];
    om_ut *d = &s_pill_digit[discs % 3u];
    dg[0] = (char)('0' + discs); dg[1] = 0;
    (void)om_ut_text(d, OM_FACE_SMALL, dg, 0);
    return d;
}
static int disc_pill_w(uint32_t discs) { return OM_DS_PILL_W(pill_digit(discs)->w, s_pill_word.w); }
/* the box a row's name of name_w px is cut and marqueed in (a set row's pill at its right, discset.h om_ds_name_box);
 * -1: no pill, the whole box */
static OM_COLD int name_box(uint32_t discs, int name_w, int bw)
{
    return discs >= 2 && discs <= 9 ? om_ds_name_box(bw, name_w, disc_pill_w(discs)) : -1;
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

static uint16_t genre_id(const om_card *c, const char *name)
{
    uint16_t i;
    if (c->db_rc || !name[0])
        return OM_FILTER_ANY;
    for (i = 0; i < g_sort.ngenre; i++) {
        const char *g = om_gamesdb_genre(&c->db, (uint8_t)i);
        if (g && !strcmp(g, name))
            return i;
    }
    return OM_FILTER_ANY;
}

static void rows_invalidate(void)
{
    uint32_t i;
    for (i = 0; i < NSLOT; i++)
        g_row[i].item = -1;
    s_selected_item = -1;
}

static OM_COLD void apply_sort_filter(const om_card *c)
{
    om_browse_set(&g_list, g_prefs.set.sort, genre_id(c, g_prefs.set.filter_genre), g_prefs.set.filter_region);
    rows_invalidate();
}

static uint32_t visible_count(const om_plist *p)
{   /* the count a virtual root opens to, i.e. under the active filter, a set once (browse.c rebuild) */
    return om_browse_plist_n(&g_list, p);
}

static void row_label(const om_card *c, const om_item *it, char *out, uint32_t cap)
{
    (void)c;
    if (it->kind != OM_IT_GAME) {
        om_browse_label(&g_list, it, out, cap);
        return;
    }
    om_sortkey_name(&g_sort, it->idx, out, cap);
}

static int is_fav(const om_item *it) { return it->kind == OM_IT_GAME && om_plist_find(&g_prefs.favs, it->idx) >= 0; }

/* --- layout helpers --------------------------------------------------------------------------------------------- */
static int baseline(int mid, int face) { return mid + om_face_get(face)->mid; }
static int marquee_on(int selected_or_error)
{
    return g_prefs.set.anim == OM_ANIM_FULL || (g_prefs.set.anim == OM_ANIM_REDUCED && selected_or_error);
}
static uint16_t glide_frames(uint16_t ms) { return om_anim_frames(ms, g_prefs.set.anim, g_scroll_held, g_fps); }

/* --- the list ------------------------------------------------------------------------------------------------- */
static row_slot *row_slot_of(uint32_t item) { return &g_row[item % NSLOT]; }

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
    om_ut_colors(&r->title, it->kind == OM_IT_HEAD ? g_style.acc2 : game ? g_style.row : g_style.txt, g_style.list_eff, fade);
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

static uint16_t bar_colour_at(int x) { return om_c555_mix(g_style.bar_l, g_style.bar_r, (uint32_t)(x - OM_BX(BAR)->x0) * 256u / 172u); }

static void prepare_selected(const om_card *c, int full)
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
    } else if (full && !g_scroll_held && marquee_on(1) && om_ut2_front(&s_selected_text)->w < om_ut2_front(&s_selected_text)->full_w)
        om_ut2_text(&s_selected_text, OM_FACE_SEL, buf, -row_text_w(s_selected_discs, om_box_w(box)));
    om_ut_colors(om_ut2_front(&s_selected_text), g_style.txt, bar_colour_at(om_boxes[box].x0), g_content_in);
    if (g_content_in < 256 && s_selected_flag.key) {                             /* the start-up's fade-in */
        uint16_t n;
        const om_flag *fl = flag_of(c, &om_browse_items(&g_list, &n)[g_list.cur]);
        if (fl) om_ut_flag_colors(&s_selected_flag, fl, bar_colour_at(OM_BX(ROW_FLAG)->x0 + 8), g_content_in);
    }
}

static void prepare_rows(const om_card *c, int prefetch)
{   /* visible rows top-1..top+8; prefetch (idle budget only): top-2 and top+9 */
    uint16_t n;
    int i, lo = (int)g_list.top - (prefetch ? 2 : 1), hi = (int)g_list.top + (int)OM_ROWS + (prefetch ? 1 : 0);
    uint16_t fade = list_fade();
    (void)om_browse_items(&g_list, &n);
    for (i = lo; i <= hi && om_ut_budget_left() > 0; i++)
        if (i >= 0 && i < n && row_slot_of((uint32_t)i)->item != i)
            row_prepare(c, (uint32_t)i, fade);
}

static OM_COLD void draw_title(const om_ut *tt, int game, int usesel, uint32_t discs, int y, int32_t dx, uint16_t fade)
{
    const om_box *tb = game ? OM_BX(ROW_TITLE) : OM_BX(ROW_FTITLE);
    int bw = om_box_w(game ? OM_B_ROW_TITLE : OM_B_ROW_FTITLE);
    int base = y + 7 + om_face_get(usesel ? OM_FACE_SEL : OM_FACE_ITEM)->mid;
    int cy0 = y > OM_BX(ROWS)->y0 ? y : OM_BX(ROWS)->y0;
    int cy1 = y + OM_ROW_H - 1 < OM_BX(ROWS)->y1 ? y + OM_ROW_H - 1 : OM_BX(ROWS)->y1;
    int nb = name_box(discs, tt->full_w, bw), toast_bar = nb >= 0;
    if (!toast_bar) nb = bw;
    if (usesel && tt->w == tt->full_w && tt->full_w > nb && marquee_on(1)) {
        int32_t per = om_marquee_period(tt->full_w, nb);          /* the selected row marquees in its name's box */
        int32_t off = om_marquee_off(s_marquee_row, tt->full_w, nb, g_fps);
        om_ut_marquee(tt, tb->x0 + dx, tb->x0 + dx, tb->x0 + nb - 1 + dx, cy0, cy1, base, off, per, Z_SEL);
    } else if (usesel)                                             /* never over the star / flag / pill */
        om_ut_marquee(tt, tb->x0 + dx, tb->x0 + dx, tb->x0 + nb - 1 + dx, cy0, cy1, base, 0, 0, Z_SEL);
    else
        om_ut_draw_base(tt, tb->x0 + dx, base, OM_V1_CLIP, Z_ROWS);
    if (toast_bar)
        draw_disc_pill(discs, tb->x1 + dx, y, usesel ? g_content_in : fade);
}

static void draw_list(void)
{   /* draws only: everything was rasterised by the prepare pass (show_frame) */
    uint16_t n;
    const om_item *items = om_browse_items(&g_list, &n);
    int32_t dx = om_tween_value(&s_list_x), sc = om_tween_value(&s_scroll_y);
    uint16_t fade = list_fade();
    int y0 = OM_BX(ROWS)->y0, i;
    const om_box *L = OM_BX(LIST);
    if (!g_content_in)
        return;                                                    /* not faded in yet */
    /* the list's clip: the rows' band inside the panel (rows slide under its edges) */
    om_v1_clip(L->x0 + 1, OM_BX(ROWS)->y0, L->x1 - 1, OM_BX(ROWS)->y1, Z_LISTCLIP);
    if (n && om_browse_selected(&g_list)) {                           /* the cursor bar, gliding; 2 px bright edge */
        int y = om_tween_value(&s_cursor_y);
        om_v1_quad(OM_BX(BAR)->x0 + dx, y, OM_BX(BAR)->x1 + dx, y + OM_ROW_H - 1, g_bar_base,
                   OM_VRAM_GOUR + 8u * OM_G_BAR, OM_V1_CLIP, Z_BAR);
        om_v1_quad(OM_BX(BAR)->x0 + dx, y, OM_BX(BAR)->x0 + 1 + dx, y + OM_ROW_H - 1,
                   g_content_in < 256 ? om_ui_mix(g_style.list_eff, g_style.acc2, to255(g_content_in)) : g_style.acc2, 0, OM_V1_CLIP, Z_BAR);
    }
    {   /* scrollbar: a 1 px track and a 2 px accent thumb that glides with the list */
        const om_box *sb = OM_BX(SCROLL);
        om_v1_quad(sb->x1, sb->y0, sb->x1, sb->y1, om_ui_mix(g_style.list_eff, 0xFFFF, (25u * g_content_in) >> 8), 0, 0, Z_SCROLL);
        if (n > OM_ROWS) {
            uint32_t len = (uint32_t)(sb->y1 - sb->y0 + 1) * OM_ROWS / n;
            int ty = om_tween_value(&s_scrollbar_y);
            if (len < 6) len = 6;
            om_v1_quad(sb->x0, ty, sb->x1, ty + (int)len - 1, om_ui_mix(g_style.list_eff, g_style.acc2, (200u * g_content_in) >> 8), 0,
                       0, Z_SCROLL);
        }
    }
    if (!n) {
        om_ut_text(&g_row[0].title, OM_FACE_ITEM, "(empty)", 0);   /* N3: rasterised once, kept by its key */
        om_ut_colors(&g_row[0].title, g_style.dim, g_style.list_eff, g_content_in);
        g_row[0].item = -1;
        om_ut_draw_base(&g_row[0].title, OM_BX(ROW_TITLE)->x0, y0 + 7 + om_face_item.mid, 0, Z_ROWS);
        return;
    }
    for (i = (int)g_list.top - 1; i <= (int)g_list.top + (int)OM_ROWS; i++) {
        const om_item *it;
        row_slot *r;
        int y, sel, game, usesel;
        if (i < 0 || i >= n)
            continue;
        y = y0 + (i - (int)g_list.top) * OM_ROW_H + sc;
        if (y + OM_ROW_H <= OM_BX(ROWS)->y0 || y > OM_BX(ROWS)->y1)
            continue;
        it = &items[i];
        r = row_slot_of((uint32_t)i);
        sel = i == g_list.cur;
        game = it->kind == OM_IT_GAME;
        usesel = sel && s_selected_item == i;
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
            om_ut *ic = it->kind == OM_IT_ONLINE ? &s_icon_globe[sel] : &s_icon_folder[sel];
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
                        om_ut_draw(&s_icon_star[sel], cx - 4, cy - 4, OM_V1_CLIP, Z_ROWS);
                    else
                        om_ut_draw_scaled(&s_icon_star[sel], cx - hs, cy - hs, cx + hs - 1, cy + hs - 1, OM_V1_CLIP, Z_ROWS);
                }
            }
        }
        draw_title(usesel ? om_ut2_front(&s_selected_text) : &r->title, game, usesel, game ? (usesel ? s_selected_discs : r->discs) : 0, y,
                   dx, fade);
    }
}

/* --- header, breadcrumb, details, cover, footer ---------------------------------------------------------------- */
static void draw_header(void)
{
    const om_box *b = OM_BX(BRAND), *ck = OM_BX(CLOCK);
    char t[8];
    uint16_t bg = (uint16_t)(om_v2_bg_at(80, OM_HDR_MID) | 0x8000u);
    int glide;
    om_v1_set_safe(NULL);                                          /* the interstitial draws at identity */
    om_v2_set_safe(NULL);
    glide = om_istl_draw_logo();                                   /* the logo glides in from the center */
    om_v1_set_safe(&g_om_safe);
    om_v2_set_safe(&g_om_safe);
    if (glide)
        ;
    else if (g_veil[0] | g_veil[1] | g_veil[2])                    /* dimmed with the backdrop it is blended on */
        om_v1_scaled(OM_BX(LOGO)->x0, OM_BX(LOGO)->y0, OM_BX(LOGO)->x0 + OM_LOGO_W - 1, OM_BX(LOGO)->y0 + OM_LOGO_H - 1,
                     OM_VRAM_LOGO, OM_LOGO_W, OM_LOGO_H, 0, OM_VRAM_GOUR + 8u * OM_G_DIM, 0, OM_Z_HEADER);
    else
        om_logo_draw();
    if (!g_wordmark_in)
        return; /* the wordmark waits until the logo has cleared it */
    om_v1_quad(OM_BX(HAIR)->x0, OM_BX(HAIR)->y0, OM_HAIR_PEAK, OM_BX(HAIR)->y1, g_hair_base[0],
               OM_VRAM_GOUR + 8u * OM_G_HAIR_L, 0, Z_HAIR);
    om_v1_quad(OM_HAIR_PEAK, OM_BX(HAIR)->y0, OM_BX(HAIR)->x1, OM_BX(HAIR)->y1, g_hair_base[1],
               OM_VRAM_GOUR + 8u * OM_G_HAIR_R, 0, Z_HAIR);
    if (om_hdr_online_mark(om_online_flags())) {
        /* an Online screen or dialog (hdrmark.h): "AETHER" over "ONLINE", the loading footer's 7 px caps
         * (om_icon_wordmark_s, om_icon_wordmark_online), caps rows 11-17 and 23-29: centred on the header's line */
        om_ut *top = om_loading_wordmark();
        om_ut_colors(top, g_style.txt, bg, g_wordmark_in);
        om_ut_colors(&s_wordmark_online, g_style.txt, bg, g_wordmark_in);
        om_ut_draw(top, b->x0, OM_HDR_MID - 10, 0, Z_HDR);
        om_ut_draw(&s_wordmark_online, b->x0, OM_HDR_MID + 2, 0, Z_HDR);
    } else {
        om_ut_colors(&s_wordmark, g_style.txt, bg, g_wordmark_in);
        om_ut_draw(&s_wordmark, b->x0, OM_HDR_MID - 6, 0, Z_HDR);
    }
    om_clock_fmt(&g_clock, g_prefs.set.clock24, t);
    om_ut_text(&s_clock_tex, OM_FACE_TITLE, t, 0);
    om_ut_colors(&s_clock_tex, g_style.txt, (uint16_t)(om_v2_bg_at(290, OM_HDR_MID) | 0x8000u), g_wordmark_in);
    om_ut_draw_box(&s_clock_tex, ck->x0, ck->x1, baseline(OM_HDR_MID, OM_FACE_TITLE), 1, 0, 0, 0, 0, Z_HDR);
}

static void set_marquee_text(om_ut2 *t, uint32_t *timer, char *keep, uint32_t keepcap, int face, const char *s, int box,
                             int marquee)
{   /* MARQUEE elements: the whole string (or, past the raster cap, fade-cut at the box); else FADE */
    if (strcmp(keep, s)) {
        strncpy(keep, s, keepcap - 1);
        keep[keepcap - 1] = 0;
        *timer = 0;
    }
    om_ut2_text(t, face, s, marquee ? -om_box_w(box) : om_box_w(box));
}

static void draw_box_text(om_ut2 *d, uint32_t *timer, int box, int base, int right, int zclip, int z)
{
    const om_box *b = &om_boxes[box];
    const om_ut *t = om_ut2_front(d);
    int32_t per = om_marquee_period(t->full_w, om_box_w(box));
    int32_t off = per && t->w == t->full_w ? om_marquee_off(*timer, t->full_w, om_box_w(box), g_fps) : 0;
    om_ut_draw_box(t, b->x0, b->x1, base, right, off, t->w == t->full_w ? per : 0, 0, zclip, z);
    (*timer)++;
}

static uint32_t selection_key(void)
{
    uint16_t n;
    const om_item *it = om_browse_selected(&g_list);
    uint32_t h = 2166136261u, v[9], i;
    (void)om_browse_items(&g_list, &n);
    v[0] = g_list.cur; v[1] = n; v[2] = g_list.depth; v[3] = (uint32_t)g_list.loc.kind << 16 | g_list.loc.arg;
    v[4] = it ? (uint32_t)it->kind << 16 | it->idx : 0xFFFFFFFFu;
    v[5] = it && it->kind == OM_IT_GAME && om_info_find(it->idx) ? 1u : 0u;
    if (it && it->kind == OM_IT_ONLINE)                            /* the Online row's badge changes by itself */
        for (const char *b = om_online_badge(); *b; b++) v[5] = v[5] * 31u + (uint8_t)*b;
    v[6] = g_prefs.set.anim; v[7] = g_content_serial; v[8] = g_list.top;
    for (i = 0; i < 9; i++)
        h = (h ^ v[i]) * 16777619u;
    return h;
}

static char s_crumb_str[200], s_count_str[24];

static void prepare_crumb(void)
{
    static uint32_t key = 1;
    if (key != selection_key()) {
        char p[300];
        uint16_t n, i, games = 0;
        const om_item *it = om_browse_items(&g_list, &n);
        key = selection_key();
        om_browse_path(&g_list, p, sizeof p);
        om_crumb(p, s_crumb_str, sizeof s_crumb_str);
        for (i = 0; i < n; i++)
            if (it[i].kind == OM_IT_GAME) games++;
        if (g_list.loc.kind == OM_LOC_CARD && g_list.loc.arg == 0)       /* the top level counts the whole */
            games = (uint16_t)om_browse_games(&g_list);              /* card's games, as the interstitial does */
        om_count_line(games, n, s_count_str, sizeof s_count_str);
    }
    set_marquee_text(&s_crumb_tex, &s_marquee_crumb, s_crumb_shown, sizeof s_crumb_shown, OM_FACE_SMALL, s_crumb_str,
                     OM_B_CRUMB_PATH, marquee_on(0));
    om_ut_text(&s_count_tex, OM_FACE_SMALL, s_count_str, 0);
}

static void draw_crumb(void)
{
    uint16_t bg = (uint16_t)(om_v2_bg_at(60, OM_CRUMB_MID) | 0x8000u);
    if (!g_content_in)
        return;
    om_ut_colors(om_ut2_front(&s_crumb_tex), g_style.dim, bg, g_content_in);
    draw_box_text(&s_crumb_tex, &s_marquee_crumb, OM_B_CRUMB_PATH, baseline(OM_CRUMB_MID, OM_FACE_SMALL), 0, Z_CRUMBCLIP, Z_CRUMB);
    om_ut_colors(&s_count_tex, g_style.faint, (uint16_t)(om_v2_bg_at(160, OM_CRUMB_MID) | 0x8000u), g_content_in);
    om_ut_draw_box(&s_count_tex, OM_BX(CRUMB_COUNT)->x0, OM_BX(CRUMB_COUNT)->x1, baseline(OM_CRUMB_MID, OM_FACE_SMALL), 1,
                   0, 0, 0, 0, Z_COUNT);
}

static char s_details_title[160], s_details_meta[200];
static int s_title_wraps;
static uint8_t s_meta_is_pad_note;   /* meta is the pad-compat note, in g_style.acc2 (theme text_hi), not g_style.dim */

/* the GAMES.DB compat note for key/area (gamesdb.h om_gdb_compat), the same guard om_loader_db_hint
 * uses. 0 = no compat row for this disc's regions (db not loaded, no key, or none on record). */
static char g_saves_gid[OM_GID_MAX];
static uint8_t g_saves_slot, s_ask_slot;
static OM_COLD void read_saves_held(void)
{
    uint32_t buf[80], len = 0;
    if (om_sdw_read_head(OM_PATH_ACTIVE, (uint8_t *)buf, sizeof buf, &len) != 0 ||   /* 24b fix: line 1 is enough */
        om_active_parse((const char *)buf, len, g_saves_gid, &g_saves_slot) != 0)
        g_saves_gid[0] = 0;
}
static OM_COLD void gid_from_ip(const om_sysid *ip, char gid[OM_GID_MAX]);

static OM_COLD int compat_note(const om_card *c, const char *key, uint8_t area, const char **note, uint8_t *flags)
{
    uint32_t rec;
    om_compat cp;
    if (c->db_rc || !key || !key[0] || !om_gamesdb_rec(&c->db, key, &rec) || !om_gdb_compat(&c->db, rec, area, &cp))
        return 0;
    *note = cp.note;
    if (flags) *flags = cp.flags;
    return 1;
}

static OM_COLD void prepare_details_build(const om_card *c, const om_tree *t, const om_item *it)
{
    char *title = s_details_title, *meta = s_details_meta;
    int wrap = 0;
    const char *note = NULL;
    title[0] = meta[0] = 0;
    if (it && it->kind == OM_IT_GAME) {
        om_lib_entry e;
        om_game g;
        int have = game_lookup(c, it->idx, &e, &g);
        const om_sysid *ip = om_info_find(it->idx);
        uint32_t discs = set_disc_count(c, it->idx), o = 0;
        game_title(c, it->idx, &e, have ? &g : NULL, title, sizeof s_details_title);
        if (discs) { /* a set's row: "Disc n/N · ..." first, n the last played */
            strcpy(meta, "Disc 1/");
            meta[5] = (char)('0' + set_last_disc(c, it->idx));
            meta[7] = (char)('0' + discs);
            strcpy(meta + 8, OM_SEP_DOT);
            o = 8 + sizeof OM_SEP_DOT - 1;
            e.disc_total = 1;                              /* not its disc's own n/m again */
        }
        om_meta_line(&e, have ? &g : NULL, have ? om_gamesdb_genre(&c->db, g.genre) : NULL, ip, meta + o,
                     sizeof s_details_meta - o);
        if (o && !meta[o]) meta[8] = 0;                    /* nothing after it: no separator */
        compat_note(c, e.key, ip ? ip->area_flags : e.area, &note, NULL);
        if (g_saves_gid[0] && ip) {                          /* this game's saves are in the console */
            char gid[OM_GID_MAX], held[32];
            gid_from_ip(ip, gid);
            om_saves_held_line(held, sizeof held, g_saves_slot);
            if (!strcmp(gid, g_saves_gid) && strlen(meta) + sizeof OM_SEP_DOT + strlen(held) < sizeof s_details_meta) {
                if (meta[0]) strcat(meta, OM_SEP_DOT);
                strcat(meta, held);
            }
        }
    } else if (it) {
        uint32_t k;
        om_browse_label(&g_list, it, title, sizeof s_details_title);
        k = (uint32_t)strlen(title);
        if (k && title[k - 1] == '/') title[k - 1] = 0;
        if (it->kind == OM_IT_FOLDER) {
            om_count_line(0, t->count[it->idx], meta, sizeof s_details_meta);
        } else if (it->kind == OM_IT_ONLINE) {
            strncpy(meta, om_online_badge(), sizeof s_details_meta - 1);   /* OFF / ONLINE . n / n INVITE */
        } else if (it->kind == OM_IT_VROOT && (it->idx == OM_VR_FAVS || it->idx == OM_VR_RECENT)) {
            uint32_t vn = visible_count(it->idx == OM_VR_FAVS ? &g_prefs.favs : &g_prefs.recent);
            om_count_line(vn, vn, meta, sizeof s_details_meta);
        }
    }
    if (g_prefs.set.anim == OM_ANIM_OFF && om_uf_width(&om_face_title, title) > om_box_w(OM_B_DET_TITLE)) {
        /* anim=off: no motion, so the details card carries the whole title on two lines (meta hidden) */
        uint32_t k = (uint32_t)strlen(title), cut = 0, j;
        char l1[160];
        for (j = 1; j < k; j++)
            if (title[j] == ' ') {
                memcpy(l1, title, j); l1[j] = 0;
                if (om_uf_width(&om_face_title, l1) <= om_box_w(OM_B_DET_TITLE)) cut = j;
            }
        if (cut) {
            strcpy(meta, title + cut + 1);
            title[cut] = 0;
            wrap = 1;
        }
    }
    if (note && note[0]) {
        strcpy(meta, "PAD: ");
        strcat(meta, note);
        wrap = 0;
    }
    s_meta_is_pad_note = (uint8_t)(note && note[0]);
    s_title_wraps = wrap;
}

static void prepare_details(const om_card *c, const om_tree *t)
{
    static uint32_t key = 1;
    if (key != selection_key()) {
        key = selection_key();
        prepare_details_build(c, t, om_browse_selected(&g_list));
    }
    /* Runs every frame (draw_frame) -- -O2, with the rest of folders.c. */
    set_marquee_text(&s_title_tex, &s_marquee_title, s_title_shown, sizeof s_title_shown, OM_FACE_TITLE, s_details_title, OM_B_DET_TITLE,
                     marquee_on(1));
    set_marquee_text(&s_meta_tex, &s_marquee_meta, s_meta_shown, sizeof s_meta_shown, s_title_wraps ? OM_FACE_TITLE : OM_FACE_SMALL,
                     s_details_meta, OM_B_DET_META, marquee_on(1));
}

static void draw_details(void)
{
    const om_item *it = om_browse_selected(&g_list);
    uint32_t jtex;
    int jw, jh, wrap = s_title_wraps, have_jp = it && it->kind == OM_IT_GAME && om_art_jp(&jtex, &jw, &jh);
    if (!g_content_in)
        return;
    om_ut_colors(om_ut2_front(&s_title_tex), g_style.txt, g_style.det_eff, g_content_in);
    /* the pad-compat note in the theme's text_hi (g_style.acc2), over wrap/dim */
    om_ut_colors(om_ut2_front(&s_meta_tex), s_meta_is_pad_note ? g_style.acc2 : wrap ? g_style.txt : g_style.dim, g_style.det_eff, g_content_in);
    if (have_jp && g_content_in < 256)
        ;                                                          /* a JP title is a bitmap: shown once faded in */
    else if (have_jp)                                              /* JP titles keep their bitmap (brief) */
        om_v1_sprite(OM_BX(DET_TITLE)->x0, OM_BX(DET_TITLE)->y0 - 1, jtex, jw, jh, OM_VRAM_LUT, 0, Z_DTITLE);
    else
        draw_box_text(&s_title_tex, &s_marquee_title, OM_B_DET_TITLE, baseline(OM_DET_TITLE_MID, OM_FACE_TITLE), 0, Z_DTCLIP, Z_DTITLE);
    draw_box_text(&s_meta_tex, &s_marquee_meta, OM_B_DET_META,
                  wrap ? baseline(OM_DET_META_MID, OM_FACE_TITLE) - 1 : baseline(OM_DET_META_MID, OM_FACE_SMALL), 0,
                  Z_DMCLIP, Z_DMETA);
}

static int placeholder_square(const om_card *c)
{
    const om_item *it = om_browse_selected(&g_list);
    om_lib_entry e;
    om_game g;
    if (!it || it->kind != OM_IT_GAME)
        return 0;
    return om_primary_area(&e, game_lookup(c, it->idx, &e, &g) ? &g : NULL, om_info_find(it->idx)) == 'J';
}

static void cover_box(const om_card *c, const om_box **b, int *tall, int *ph)
{
    uint32_t tex;
    int w, h, t;
    *ph = !om_art_hero(&tex, &w, &h, &t);
    *tall = *ph ? !placeholder_square(c) : t;
    *b = *tall ? OM_BX(COVER_TALL) : OM_BX(COVER_SQ);
}

static void draw_cover(const om_card *c, int32_t vis, int ov_on, int ov_dx)
{
    const om_box *b;
    int tall, ph, rise, dark;
    uint32_t tex;
    int w, h, t;
    int32_t in = om_tween_value(&s_cover_rise);
    uint16_t g;
    uint16_t pm = ov_on ? OM_V1_CLIP_OUT : 0;
    if (vis > g_content_in) vis = g_content_in; /* the start-up's fade-in, as the overlay's fade-out */
    if (vis <= 0)
        return;
    if (ov_on) {
        const om_box *o = OM_BX(OVERLAY);
        om_v1_clip(o->x0 + ov_dx, o->y0, o->x1 + ov_dx, o->y1, Z_FRAME);
    }
    cover_box(c, &b, &tall, &ph);
    om_art_hero(&tex, &w, &h, &t);
    if (in > vis) in = vis;
    rise = (int)((256 - om_tween_value(&s_cover_rise)) * om_anim_dist(4, g_prefs.set.anim) / 256);
    dark = (int)(-16 * (256 - in) / 256);                          /* Gouraud floor is -16 of 31 */
    g = om_v1_gour_delta(dark, dark, dark);
    om_v1_gouraud(OM_VRAM_GOUR + 8u * OM_G_COVER, g, g, g, g);
    om_v1_quad(b->x0 - 1, b->y0 - 1 + rise, b->x1 + 1, b->y1 + 1 + rise,
               om_ui_mix((uint16_t)(om_v2_bg_at(250, 120) | 0x8000u), 0xFFFF, 60), OM_VRAM_GOUR + 8u * OM_G_COVER, pm,
               Z_FRAME);
    if (ph) {                                                      /* NO ART: the placeholder card, vector-drawn */
        uint16_t fill = om_c555_rgb(0x282830), edge = om_c555_rgb(0x78788C);
        om_v1_quad(b->x0, b->y0 + rise, b->x1, b->y1 + rise, fill, OM_VRAM_GOUR + 8u * OM_G_COVER, pm, Z_COVER);
        om_v1_quad(b->x0 + 3, b->y0 + 3 + rise, b->x1 - 3, b->y1 - 3 + rise, edge, OM_VRAM_GOUR + 8u * OM_G_COVER, pm,
                   Z_COVER);
        om_v1_quad(b->x0 + 5, b->y0 + 5 + rise, b->x1 - 5, b->y1 - 5 + rise, fill, OM_VRAM_GOUR + 8u * OM_G_COVER, pm,
                   Z_COVER);
        om_ut_text(&s_no_art_tex, OM_FACE_SMALL, "NO ART", 0);
        om_ut_colors(&s_no_art_tex, om_c555_rgb(0xC8C8D2), fill, (uint16_t)in);
        om_ut_draw_base(&s_no_art_tex, (b->x0 + b->x1 + 1 - s_no_art_tex.w) / 2, (b->y0 + b->y1) / 2 + 4 + rise, pm, Z_NOART);
    } else
        om_v1_scaled(b->x0, b->y0 + rise, b->x1, b->y1 + rise, tex, w, h, 0, OM_VRAM_GOUR + 8u * OM_G_COVER, pm, Z_COVER);
    /* a soft shimmer sweeps the slot while art loads */
    if (!ov_on && om_art_loading() && g_prefs.set.anim != OM_ANIM_OFF) {
        int span = b->x1 - b->x0 + 1 + 24, x = b->x0 - 12 + (int)((g_frame * 2u) % (uint32_t)span);
        om_v1_clip(b->x0, b->y0 + rise, b->x1, b->y1 + rise, Z_SHIMCLIP);
        om_v1_quad(x, b->y0 + rise, x + 11, b->y1 + rise, 0xFFFF, 0, OM_V1_CLIP | OM_V1_HALF, Z_SHIMMER);
    }
}

static int toast_w(int text_w, int star) { return text_w + (star ? 22 : 12); }

static void prepare_toast(void)
{   /* first in the raster order: a status line, and above all an rc, is never starved */
    const om_box *f = OM_BX(FOOTER);
    const char *rc;
    int star, whole;
    if (!g_toast.msg[0] || !om_toast_progress(&g_toast))
        return;
    rc = om_split_rc(g_toast.msg);
    star = !g_toast.sticky;
    whole = toast_w(om_uf_width(&om_face_small, g_toast.msg), star) <= om_box_w(OM_B_TOAST);
    if (whole || !rc) {                                            /* N5: cut at the pill's text width */
        int tw = om_box_w(OM_B_TOAST) - (star ? 18 : 6) - 6;
        if (strcmp(s_toast_shown, g_toast.msg)) {
            strncpy(s_toast_shown, g_toast.msg, sizeof s_toast_shown - 1);
            s_toast_shown[sizeof s_toast_shown - 1] = 0;
            s_marquee_toast = 0;
        }
        om_ut2_text(&s_toast_tex, OM_FACE_SMALL, g_toast.msg, marquee_on(g_toast.sticky) ? -tw : tw);
    }
    else {                                                         /* the reason only; the rc is its own sprite */
        char reason[OM_TOAST_MSG];
        uint32_t k = (uint32_t)(rc - g_toast.msg);
        int rw;
        memcpy(reason, g_toast.msg, k);
        reason[k] = 0;
        om_ut_text(&s_toast_rc_tex, OM_FACE_SMALL, rc + 1, 0);
        rw = f->x1 - 6 - s_toast_rc_tex.w - 4 - (f->x0 + 6) + 1;
        if (strcmp(s_toast_shown, reason)) {
            strncpy(s_toast_shown, reason, sizeof s_toast_shown - 1);
            s_toast_shown[sizeof s_toast_shown - 1] = 0;
            s_marquee_toast = 0;
        }
        om_ut2_text(&s_toast_tex, OM_FACE_SMALL, reason, marquee_on(1) ? -rw : rw);   /* M1: one raster, final width */
    }
}

static void toast_bar(int x0, int y0, int x1, int y1, uint16_t col, int z)
{   /* the approved preview's toast pill -- an opaque pre-blended rounded bar (3 quads, D1) */
    om_v1_quad(x0 + 2, y0, x1 - 2, y1, col, 0, OM_V1_CLIP, z);
    om_v1_quad(x0 + 1, y0 + 1, x1 - 1, y1 - 1, col, 0, OM_V1_CLIP, z);
    om_v1_quad(x0, y0 + 2, x1, y1 - 2, col, 0, OM_V1_CLIP, z);
}

static void draw_footer(void)
{
    const om_box *f = OM_BX(FOOTER);
    int32_t p = om_toast_progress(&g_toast);
    int h = f->y1 - f->y0 + 1, dy_h = (int)((p * h) >> 12), dy_t = h - dy_h, i;
    int base = baseline(OM_FOOT_MID, OM_FACE_SMALL);
    uint16_t bg = (uint16_t)(om_v2_bg_at(160, OM_FOOT_MID) | 0x8000u);
    if (!g_content_in)
        return;
    om_v1_clip(f->x0, f->y0, f->x1, f->y1, Z_FOOTCLIP);           /* M3: descenders end inside FOOTER (203-215) */
    if (dy_h < h)
        for (i = 0; i < OM_NHINTS; i++) {
            om_ut_badge_colors(&s_hint_badge[i], bg, om_ui_mix(bg, om_c555_rgb(0xE1E8F5), (235u * g_content_in) >> 8),
                               g_content_in < 256 ? om_ui_mix(bg, om_c555_rgb(0x0C1222), to255(g_content_in)) : om_c555_rgb(0x0C1222));
            om_ut_draw(&s_hint_badge[i], s_badge_x[i], f->y0 + 1 + dy_h, OM_V1_CLIP, Z_FOOT);
            om_ut_text(&s_hint_tex[i], OM_FACE_SMALL, om_ui_hint_label[i], 0);
            om_ut_colors(&s_hint_tex[i], g_style.dim, bg, g_content_in);
            om_ut_draw_base(&s_hint_tex[i], s_label_x[i], base + dy_h, OM_V1_CLIP, Z_FOOT);
        }
    if (dy_t < h && g_toast.msg[0] && g_content_in_full >= 256) { /* the toast pill slides up over the hints */
        const om_ut *rs = om_ut2_front(&s_toast_tex);
        int star = !g_toast.sticky, tx = f->x0 + (star ? 18 : 6);
        uint16_t pc = g_toast.sticky ? om_c555_rgb(0x5A1E1E) : om_c555_rgb(0x1E4A2C);
        int whole = toast_w(om_uf_width(&om_face_small, g_toast.msg), star) <= om_box_w(OM_B_TOAST);
        int px1 = whole ? f->x0 + toast_w(rs->w, star) - 1 : f->x1;
        if (px1 > f->x1) px1 = f->x1;
        toast_bar(f->x0, f->y0 + dy_t, px1, f->y1 + dy_t, pc, Z_FOOT);
        if (star) {
            om_ut_colors(&s_toast_star, g_style.gold, pc, 256);
            om_ut_draw(&s_toast_star, f->x0 + 6, f->y0 + dy_t + 2, OM_V1_CLIP, Z_REASON);
        }
        om_ut_colors((om_ut *)rs, g_style.txt, pc, 256);
        if (whole || !om_split_rc(g_toast.msg)) {                 /* the whole line (it fits, or it has no rc) */
            int32_t per = rs->w == rs->full_w ? om_marquee_period(rs->full_w, px1 - 6 - tx + 1) : 0;
            int32_t off = per ? om_marquee_off(s_marquee_toast, rs->full_w, px1 - 6 - tx + 1, g_fps) : 0;
            int y = base + dy_t - rs->asc;
            om_ut_marquee(rs, tx, tx, px1 - 6, f->y0 > y ? f->y0 : y, f->y1, base + dy_t, off, per, Z_REASON);
        } else {                                                   /* rc fixed and whole at the right; reason scrolls */
            int x1 = f->x1 - 6 - s_toast_rc_tex.w - 4;
            int32_t per = rs->w == rs->full_w ? om_marquee_period(rs->full_w, x1 - tx + 1) : 0;
            int32_t off = per ? om_marquee_off(s_marquee_toast, rs->full_w, x1 - tx + 1, g_fps) : 0;
            int y = base + dy_t - rs->asc;
            om_ut_marquee(rs, tx, tx, x1, f->y0 > y ? f->y0 : y, f->y1, base + dy_t, off, per, Z_REASON);
            om_ut_colors(&s_toast_rc_tex, g_style.txt, pc, 256);
            om_v1_clip(f->x0, f->y0, f->x1, f->y1, Z_RCCLIP);
            om_ut_draw_base(&s_toast_rc_tex, f->x1 - 6 + 1 - s_toast_rc_tex.w, base + dy_t, OM_V1_CLIP, Z_RC);
        }
        s_marquee_toast++;
    }
}

/* --- panels (NBG2) ------------------------------------------------------------------------------------------- */
/* an absent panel (x1 < x0: om_v2_rect keeps its index) */
static const om_box k_no_box = { 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0 };
static void draw_panels(const om_card *c, int ov_on)
{
    const om_box *L = OM_BX(LIST), *D = OM_BX(DETAILS);
    static uint8_t on_body;
    int body = (om_online_flags() & OM_ON_F_BODY) != 0;   /* an Aether Online screen: no panels under its body */
    if (body != on_body) { on_body = (uint8_t)body; g_redraw_panels = 1; }   /* (they showed through it faintly) */
    om_v2_rects_begin();
    if (body) L = D = &k_no_box;
    om_v2_rect(L->x0, L->y0, L->x1, L->y1, OM_V2_COL_PANEL, 0);
    om_v2_rect(D->x0, D->y0, D->x1, D->y1, OM_V2_COL_PANEL, 0);
    /* the cover's soft drop shadow follows its shape; with an overlay open it is empty (the overlay's panel is VDP1,
     * ovdraw.c) */
    if (!ov_on && !body) {
        const om_box *b;
        int tall, ph;
        cover_box(c, &b, &tall, &ph);
        om_v2_rect(b->x0 + OM_SHADOW_DX, b->y0 + OM_SHADOW_DY, b->x1 + OM_SHADOW_DX, b->y1 + OM_SHADOW_DY,
                   OM_V2_COL_SHADOW, 1);
    } else
        om_v2_rect(1, 1, 0, 0, 0, 0);
    om_v2_rects_end();
    if (g_redraw_panels) {             /* a Safe area change moved every panel: all its cells at once (one */
        g_redraw_panels = 0;           /* long frame), not 8 a frame behind the VDP1 picture for about a second */
        om_v2_rects_flush();
    }
}

/* --- actions --------------------------------------------------------------------------------------------------- */
static OM_COLD void toggle_fav(const om_card *c)
{
    const om_item *it = om_browse_selected(&g_list);
    char msg[OM_TOAST_MSG];
    int r, w;
    if (!it || it->kind != OM_IT_GAME)
        return;
    if ((r = om_plist_toggle(&g_prefs.favs, it->idx)) == OM_E_FULL) {
        om_folders_status("Favorites full (256)");                 /* addendum 7: American spelling */
        om_sfx(OM_SFX_ERROR);
        return;
    }
    if (g_prefs.set.anim == OM_ANIM_FULL) { /* the star pops on add, shrinks away on removal */
        s_star_item = g_list.cur;
        s_star_add = (uint8_t)(r != 0);
        om_tween_run(&s_star_pop, 0, OM_Q, om_anim_frames(r ? 200 : 150, OM_ANIM_FULL, 0, g_fps));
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
        om_folders_status(msg);
    } else
        om_folders_status(r ? "Added to favorites" : "Removed from favorites");
    om_browse_refresh(&g_list);
    rows_invalidate();
    g_content_serial++;
}

static void draw_frame(const om_card *c, const om_tree *t);
static void show_theme(uint16_t i);

/* --- the launch: menu fade-out (LOADBG.BIN read meanwhile), the loading screen, and back ------------- */
#define MENU_FADE_MASK   (NBG1ON | NBG2ON | SPRON | BACKON)   /* NBG0 stays: the fake build's diagnostics */
#define MENU_FADE_MS     250u
/* LOADBG.BIN is read after the menu's drawing; a 2 KB step starts only if it ends by this */
#define PRELOAD_END_US   12500
typedef struct { const om_card *c; const om_tree *t; int preload; uint32_t vb_last, misses; } fade_ctx;
static uint16_t s_started_idx;
static uint8_t g_reset_latch;       /* A+B+C+Start canceled a launch: no return to the official menu until released */
static uint8_t g_frames_restart;     /* the launch (loading screen and back) is not a missed menu frame */
#ifdef OMSAT_FAKECARD
static uint8_t g_diag_redraw;     /* the loading screen wrote NBG0 rows 24-27: the tour label is rewritten */
#endif

static void fade_draw(void *ctx)
{
    fade_ctx *f = (fade_ctx *)ctx;
    uint16_t t0 = om_ut_frc();
    uint32_t vb = om_v2_vblanks();
    if (f->vb_last && vb - f->vb_last > 1u)                    /* the fades' missed frames, for the report */
        f->misses += vb - f->vb_last - 1u;
    f->vb_last = vb;
    draw_frame(f->c, f->t);
    if (f->preload)
        om_loading_preload_tick(t0, PRELOAD_END_US);
}

static uint8_t s_returns_online;
static OM_COLD void write_online_return(void);
static OM_COLD void game_started(void *ctx, char *msg, uint32_t cap)
{
    const om_card *c = (const om_card *)ctx;
    int w;
    om_plist_push_front(&g_prefs.recent, s_started_idx); /* the disc started: a set's row reads it (set_last_disc) */
    sd_quiet();                                            /* both are closed by now (FADE_OUT, the launch); cheap */
    if ((w = om_persist_save_list(&g_prefs.recent, &c->lib, OM_PATH_RECENT)) != 0)
        om_msg_rc(msg, cap, "RECENT.TXT: ", om_strerror(w), w);
    om_audio_save_state();                                 /* the music's resume point (MUSICPOS.TXT) */
    if (s_returns_online) write_online_return(); /* past every cancel: the boot after it goes online */
}

static void save_settings(void);

static OM_COLD void gid_from_ip(const om_sysid *ip, char gid[OM_GID_MAX])
{
    uint8_t prod[OM_GID_PRODUCT], areas[10];
    uint32_t n;
    memset(prod, ' ', sizeof prod);
    memset(areas, ' ', sizeof areas);
    n = (uint32_t)strlen(ip->product);
    memcpy(prod, ip->product, n < sizeof prod ? n : sizeof prod);
    n = (uint32_t)strlen(ip->area);
    memcpy(areas, ip->area, n < sizeof areas ? n : sizeof areas);
    if (om_gameid_ini(prod, areas, gid) != 0)
        gid[0] = 0;
}

static OM_COLD const om_sysid *read_game_gid(const om_card *c, const om_lib_entry *e, uint16_t idx, char gid[OM_GID_MAX])
{
    uint16_t at = (uint16_t)om_discset_lead(&c->lib, idx);
    om_lib_entry le;
    const om_sysid *ip;
    gid[0] = 0;
    for (;;) {                                             /* the lead first (another disc of idx's set), then idx */
        const om_lib_entry *x = e;
        if (at != idx) { om_libidx_entry(&c->lib, at, &le); x = &le; }
        ip = om_info_find(at);
        if (!ip && om_info_load(x, at) == 0)
            ip = om_info_find(at);
        if (ip && !gid[0])
            gid_from_ip(ip, gid);
        if (at == idx)
            return ip;
        at = idx;
    }
}

/* Per-game saves are the other-menu choice (off until the player turns them on) when this run was launched from
 * another menu (settings.h om_settings_other; menuimg.h). The start's own read of the image has said which run this
 * is; the card is asked only where nothing was read yet and a launch or a settings screen needs the answer. */
static void settle_saves_mode(int ask)
{
    if (!g_prefs.set.other && om_img_other(om_pop_image_alt(), ask, om_sd_exists)) om_settings_other(&g_prefs.set);
}

static OM_COLD void launch_opts(const om_card *c, uint16_t idx, const om_lib_entry *e, om_load_game *g, int room)
{
    const om_sysid *ip;
    char *ini = (char *)OM_CT(OM_LW_STAGE);
    const char *note = NULL;
    uint8_t per = OM_LDR_AUTO, per_igr = OM_PG_DEFAULT, per_saves = OM_PG_DEFAULT, per_ch = OM_PG_DEFAULT, area,
            cflags = 0;
    uint32_t len = 0;
    om_pergame pg;
    om_loader_choice ch;
    memset(&g->opts, 0, sizeof g->opts);
    s_ask_slot = 0;
    settle_saves_mode(1);
    ip = read_game_gid(c, e, idx, g->opts.gid);
    g->opts.set_lib = &c->lib;                             /* a multi-disc set's discs go with it (launch.c) */
    g->opts.set_idx = idx;
    if (g->opts.gid[0] && om_sdw_read_file(OM_PATH_PERGAME, (uint8_t *)ini, OM_PERGAME_MAX_BYTES + 4u, &len) == 0
        && om_pergame_get(ini, len, g->opts.gid, &pg) == 1) {
        per = pg.loader;                                    /* absent or corrupt file: no per-game choice */
        per_igr = pg.igr;
        per_saves = pg.saves;
        per_ch = pg.cheats;
        s_ask_slot = pg.slot == OM_PG_SLOT_ASK;            /* launch_selected's picker asks */
        g->opts.slot = s_ask_slot ? 0 : pg.slot;
    }
    area = ip ? ip->area_flags : e->area;
    compat_note(c, e->key, area, &note, &cflags);
    /* a save tool (GAMES.DB's OM_CF_SAVETOOL, or its IP product / title, save_tools.json) never gets
     * per-game saves: the launcher gives it the console's own (general) set, and the loading screen says so */
    g->opts.savetool = (uint8_t)((cflags & OM_CF_SAVETOOL) || (ip && om_savetool_ip(ip->product, ip->title)));
    /* the per-game Saves row over the global setting (on from the start); Move or Share is saves_first */
    if (g->opts.gid[0] && om_saves_want(g_prefs.set.saves, per_saves, g->opts.savetool) && !om_card_old_folder)
        g->opts.saves = g_prefs.set.saves_first == OM_SVF_MOVE ? OM_HO_SAVES_MOVE : OM_HO_SAVES_SHARE;
    if (s_ask_slot && g->opts.saves)                       /* the picker starts on the slot the console holds */
        g->opts.slot = om_slot_first(g->opts.gid, g_saves_gid, g_saves_slot);
    else
        s_ask_slot = 0;
    ch = om_loader_pick(per, g_prefs.set.loader, om_loader_set_hint(om_loader_db_hint(&c->db, !c->db_rc, e->key, area),
                                                                 OM_LIB_SET(e->flags) != 0), OM_CWX_AVAILABLE);
    if (room) {                                            /* a room's game: ONLINE.IDX's loader */
        ch.loader = om_online_keep.cwx ? OM_LDR_CWX : OM_LDR_JHL;
        ch.why = OM_LWHY_ROOM;
        ch.bad = 0;
    }
    g->opts.loader = ch.loader;
    /* om_igr_want's inputs, fetched once here (never again at the OM_HO_NO_IGR site below: the caller
     * mirrors this result instead of re-deriving it, so the two cannot drift). s_returns_online, not room: an Aether
     * Online disc started from the library comes back on its call as a room's game does (ONLINE.INI ret=1), so
     * its return stub is sealed whatever In Game Reset says; its loader stays the player's */
    g->opts.igr = (uint8_t)om_launch_igr(s_returns_online, g_prefs.set.igr, per_igr, cflags);
    /* the Cheats row over SETTINGS.INI cheats=; LAUNCHER.BIN reads the game's CHEATS.PAK row (ckey) */
    g->opts.cheats = (uint8_t)om_launch_cheats(s_returns_online, g_prefs.set.cheats, per_ch);
    memcpy(g->opts.ckey, e->key, sizeof g->opts.ckey - 1);
    if (g->meta2[0] && strlen(g->meta2) + sizeof OM_SEP_DOT < sizeof g->meta2)
        strcat(g->meta2, OM_SEP_DOT);
    if (strlen(g->meta2) + strlen(om_loader_why(&ch)) < sizeof g->meta2)
        strcat(g->meta2, om_loader_why(&ch));
    if (g->opts.savetool && strlen(g->meta2) + sizeof OM_SEP_DOT + 34u < sizeof g->meta2) {
        strcat(g->meta2, OM_SEP_DOT);
        strcat(g->meta2, "Save tool: per-game saves paused");
    }
}

/* The art job, the stage's everyday tenant, is not run while it is open (pg_busy); the screensaver's logo
 * decode may still borrow the stage and hands it back zeroed, so the panel re-reads the file when it saves. */
#define PERGAME_IN_OFF   0x0000u
#define PERGAME_OUT_OFF   0x4400u
#define PERGAME_CAP       (OM_PERGAME_MAX_BYTES + 4u)    /* om_sd_read_all wants size + 4 */
_Static_assert(PERGAME_CAP >= OM_CP_STAGE, "the Launch Options cheat count stages one CHEATS.PAK record in PG_CAP");
typedef char pg_stage_fits[(PERGAME_IN_OFF + PERGAME_CAP <= PERGAME_OUT_OFF && PERGAME_OUT_OFF + PERGAME_CAP <= OM_LW_STAGE_MAX) ? 1 : -1];
#define SETTINGS_OUT_OFF  0x1C000u
#define SETTINGS_IN_OFF   0x19000u           /* the file as it is on the card, read again at each save (persist.c) */
typedef char set_out_fits[(PERGAME_OUT_OFF + PERGAME_CAP <= SETTINGS_IN_OFF && SETTINGS_IN_OFF + OM_SETTINGS_IN <= SETTINGS_OUT_OFF &&
                           SETTINGS_OUT_OFF + OM_SETTINGS_MAX <= OM_LW_STAGE_MAX) ? 1 : -1];
/* PERGAME_IN/PERGAME_OUT (panel_save at the panel's close) and launch_opts' PERGAME.INI (+0, PERGAME_CAP) stay below
 * LOADBG.BIN's LW region (OM_LW_LBG), which an adopted read-ahead still holds through the launch */
typedef char pg_below_lbg[(PERGAME_OUT_OFF + PERGAME_CAP <= OM_LW_LBG - OM_LW_STAGE) ? 1 : -1];
#define SETTINGS_OUT  ((char *)OM_CT(OM_LW_STAGE + SETTINGS_OUT_OFF))
#define SETTINGS_IN   ((uint8_t *)OM_CT(OM_LW_STAGE + SETTINGS_IN_OFF))
#define PERGAME_IN   ((char *)OM_CT(OM_LW_STAGE + PERGAME_IN_OFF))
#define PERGAME_OUT   ((char *)OM_CT(OM_LW_STAGE + PERGAME_OUT_OFF))
static om_pergame g_game_opts;                 /* the panel's game, edited in place by om_overlay_key_game */
static char s_opts_gid[OM_GID_MAX];        /* its id (Reset to defaults clears g_game_opts.id) */
static char s_loader_text[40];            /* the Loader row's value */
static om_loader_choice s_auto_loader;      /* what Auto resolves to for it: the launch's own om_loader_pick */
static uint8_t s_auto_loader_known; /* s_auto_loader is known (the panel was opened on the game in the list) */
static char s_opts_db_key[17];               /* the game's GAMES.DB key, its CHEATS.PAK row (the editor's) */
static uint8_t s_cheat_flags;            /* 0.2: its record's OM_CP_G_* (the JHL room: Launch Options' notices) */
static uint8_t g_panel_preload;            /* opened on the selected game: LOADBG.BIN is read meanwhile (loading.h) */
static uint16_t g_loop_frc;              /* this loop iteration's start (om_ut_frc): the panel preload's deadline */
static uint32_t g_loop_vblank;             /* and its V-blank (the static panel's read budget) */
static uint8_t g_quiet_frames;              /* iterations since the last press while the panel is open */
static uint16_t g_panel_idx;               /* the game the panel was opened on (its LW bytes' owner) */
#define PANEL_READ_VBL 6u
#define PANEL_QUIET    15u              /* after a press the panel runs at full rate for 15 iterations (the cursor) */
#ifdef OMSAT_FAKECARD
static uint32_t s_open_music_bytes, s_open_underruns;   /* the music's bytes and underruns at the panel's open */
static uint32_t g_panel_presses;           /* and the presses the open panel was given (none lost) */
static uint32_t panel_read_vbl(void)
{
    static int16_t slow = -1;
    if (slow < 0) slow = (int16_t)om_fakesat_has("aether/FAKESCRIPT.PGLONG");
    return slow ? 8u : PANEL_READ_VBL;
}
#else
#define panel_read_vbl() PANEL_READ_VBL
#endif
#ifdef OMSAT_FAKECARD
static uint8_t s_open_fd_max;              /* the panel's FDMAX, iterations and V-blanks while it was open */
static uint32_t s_open_frame, s_open_vblank;
#endif
static om_ovgame g_panel = { &g_game_opts, s_loader_text, NULL, NULL, 0, 0, 0, 0, 0, 0 };
static uint16_t g_disc_opt[OM_DS_OPTS];
static uint8_t g_disc_opts, s_set_total, s_disc_code;   /* s_disc_code: the shown choice as pergame.h's disc value */
static char s_disc_text[24];
static uint16_t g_picked_disc = 0xFFFFu; /* the panel's Launch: the disc chosen (launch_selected), else the row's */

static OM_COLD uint8_t disc_code(const om_card *c, uint32_t k)
{   /* option k as pergame.h's disc value: disc number << 4 | its place among that number's images */
    uint32_t d = c->lib.table[32u * g_disc_opt[k] + 0x10], j, a = 0;
    for (j = 0; j < k; j++) a += c->lib.table[32u * g_disc_opt[j] + 0x10] == d;
    return (uint8_t)(d << 4 | (a > 15u ? 15u : a));
}

static OM_COLD void panel_disc_text(const om_card *c)
{
    uint8_t v = g_disc_opts ? disc_code(c, g_overlay.dsel) : 0;
    s_disc_code = v;
    g_panel.disc = s_disc_text;
    strcpy(s_disc_text, (v & 15u) ? "< Disc 1 (alt) >" : "< Disc 1 of 9 >");
    s_disc_text[7] = (char)('0' + (v >> 4));
    if (!(v & 15u)) s_disc_text[12] = (char)('0' + s_set_total);
    if (!g_disc_opts) s_disc_text[0] = 0;
}

static int stage_busy(void)
{
    return g_overlay.kind == OM_OV_GAME || om_pop_active();   /* a popup runs over OM_LW_STAGE (popup.h) */
}

static OM_COLD void panel_error(const char *what, int rc)
{
    char msg[OM_TOAST_MSG];
    om_msg_rc(msg, sizeof msg, what, om_strerror(rc), rc);
    om_folders_status(msg);
    om_sfx(OM_SFX_ERROR);
}

static OM_COLD int read_pergame(uint32_t *len)
{
    int rc = om_sdw_read_file(OM_PATH_PERGAME, (uint8_t *)PERGAME_IN, PERGAME_CAP, len);
    if (rc == OM_SD_NOFILE) { *len = 0; return OM_OK; }
    return rc;
}

static OM_COLD void panel_loader_text(void)
{
    if (s_auto_loader_known || g_game_opts.loader != OM_LDR_AUTO)
        om_loader_panel(g_game_opts.loader, &s_auto_loader, s_loader_text, sizeof s_loader_text);
    else
        strcpy(s_loader_text, "Auto");
    /* 0.2: cheats run under JHL too, but a record whose master is in the game's own code needs CWX -- the Cheats row
     * says so while the loader resolves to JHL */
    {
        int jhl = (g_game_opts.loader == OM_LDR_AUTO ? (s_auto_loader_known ? s_auto_loader.loader : OM_LDR_CWX) : g_game_opts.loader)
                  == OM_LDR_JHL;
        int on = (g_game_opts.cheats == OM_PG_ON || (g_game_opts.cheats != OM_PG_OFF && g_prefs.set.cheats))
                 && (!g_panel.ch_ok || g_panel.ch_on);                  /* armed only with a cheat ticked */
        g_panel.ch_notice = (uint8_t)om_cp_notice(s_cheat_flags, jhl, on);
    }
}

/* the panel's In Game Reset switched off because the cheats went on (a key, or the cheat list saved): say so */
static OM_COLD void panel_reset_notice(uint8_t before)
{
    if (before != OM_CPN_IGROFF && g_panel.ch_notice == OM_CPN_IGROFF)
        om_folders_status(om_ov_igr_note);
}

static OM_COLD void overlay_slide_in(uint8_t kind)
{
    g_overlay_shown = kind;
    om_tween_to(&g_overlay_slide, 256, glide_frames(150));
}

static OM_COLD void panel_open(const char *gid, const char *seed_title)
{
    uint32_t len = 0;
    int rc = OM_OK;
    om_art_invalidate();                                   /* its fd closed: the stage is ours (the two-files rule) */
    om_pergame_default(&g_game_opts, gid);
    if (gid[0] && (rc = read_pergame(&len)) == OM_OK && (rc = om_pergame_get(PERGAME_IN, len, gid, &g_game_opts)) > 0)
        rc = OM_OK;
    if (rc < 0) {
        om_pergame_default(&g_game_opts, gid);
        panel_error("PER-GAME: PERGAME.INI READ AS EMPTY ", rc);
    }
    if (!g_game_opts.title[0]) { /* written with the first change (the Card Manager shows it) */
        strncpy(g_game_opts.title, seed_title, OM_PG_TITLE_MAX);
        g_game_opts.title[OM_PG_TITLE_MAX] = 0;
    }
    strcpy(s_opts_gid, gid);
    panel_loader_text();
    om_overlay_open_game(&g_overlay, &g_game_opts);
    overlay_slide_in(OM_OV_GAME);
}

/* At the panel's open, and again after the Cheats popup saved CHEATS.PAK (popup_closed). */
static OM_COLD void panel_cheat_line(void)
{
    uint32_t on = 0, n = 0;
    int rc = s_opts_db_key[0] ? om_cheats_count(s_opts_db_key, (uint8_t *)OM_CT(OM_LW_STAGE + PERGAME_OUT_OFF), PERGAME_CAP, &on, &n)
                         : OM_E_FIELD;
    s_cheat_flags = rc == 1 ? om_cp_rec_flags((const uint8_t *)OM_CT(OM_LW_STAGE + PERGAME_OUT_OFF)) : 0u;
    settle_saves_mode(1);
    g_overlay.defs = (uint8_t)((om_saves_want(g_prefs.set.saves, OM_PG_DEFAULT, 0) ? OM_OVD_SAVES : 0u) |
                          (g_prefs.set.cheats ? OM_OVD_CHEATS : 0u));
    g_panel.ch_ok = (uint8_t)(rc >= 0 || rc == OM_SD_NOFILE);
    g_panel.ch_n = (uint8_t)(rc == 1 ? n : 0u);
    g_panel.ch_on = (uint8_t)(rc == 1 ? on : 0u);
    panel_loader_text();                                  /* the Cheats row's notices follow the record */
}

static OM_COLD void panel_discs(const om_card *c, uint16_t row)
{
    uint32_t discs = 0, k, i, sel = 0;
    uint16_t set = om_discset_id(&c->lib, row);
    g_disc_opts = (uint8_t)om_discset_opts(&c->lib, row, g_disc_opt, OM_DS_OPTS, &discs);
    s_set_total = (uint8_t)discs;
    if (g_disc_opts >= 2 && g_game_opts.disc) {
        for (k = 0; k < g_disc_opts && disc_code(c, k) != g_game_opts.disc; k++) ;
        sel = k < g_disc_opts ? k : 0;
    } else if (g_disc_opts >= 2)
        for (i = 0; i < g_prefs.recent.n; i++)
            if (om_discset_id(&c->lib, g_prefs.recent.idx[i]) == set) {
                for (k = 0; k < g_disc_opts && g_disc_opt[k] != g_prefs.recent.idx[i]; k++) ;
                if (k < g_disc_opts) sel = k;
                break;
            }
    if (g_disc_opts < 2) g_disc_opts = 0;
    om_overlay_game_discs(&g_overlay, &g_game_opts, g_disc_opts, (uint8_t)sel);
    panel_disc_text(c);
}

/* the panel's header after "Launch Options": a set's "N discs · " first (the header is about 100 px: a name after it
 * fades out at the edge, the count never does), then the game's name */
static OM_COLD void panel_header(const char *title, uint32_t discs)
{
    char h[OM_PG_TITLE_MAX + 16];
    h[0] = 0;
    if (discs >= 2) {
        strcpy(h, "N discs" OM_SEP_DOT);
        h[0] = (char)('0' + discs);
    }
    strcat(h, title);
    om_ovdraw_game_title(h, marquee_on(1));
}

/* 0 = not a game. */
static OM_COLD int panel_open_selected(const om_card *c, const om_card_bufs *bufs)
{
    const om_item *it = om_browse_selected(&g_list);
    const om_sysid *ip;
    om_lib_entry e;
    om_game gm;
    char gid[OM_GID_MAX], title[OM_PG_TITLE_MAX + 1];
    int have;
    if (!it || it->kind != OM_IT_GAME)
        return 0;
    om_art_invalidate();   /* an art job's file closed before read_game_gid may open the image (two-files rule) */
    have = game_lookup(c, it->idx, &e, &gm);
    ip = read_game_gid(c, &e, it->idx, gid);
    if (!ip && DRIVE_CAN(OM_DRV_READS)) om_folders_status("DISC HEADER UNREADABLE: LAUNCH ONLY");
    game_title(c, it->idx, &e, have ? &gm : NULL, title, sizeof title);
    s_auto_loader = om_loader_pick(OM_LDR_AUTO, g_prefs.set.loader,
                               om_loader_set_hint(om_loader_db_hint(&c->db, !c->db_rc, e.key,
                                                                    ip ? ip->area_flags : e.area),
                                                  OM_LIB_SET(e.flags) != 0),   /* 0.2: a set with no hint: JHL */
                               OM_CWX_AVAILABLE);
    s_auto_loader_known = 1;
    memcpy(s_opts_db_key, e.key, sizeof s_opts_db_key - 1);
    s_opts_db_key[sizeof s_opts_db_key - 1] = 0;
    s_cheat_flags = 0;                                  /* panel_cheat_line sets it from this game's record */
    g_panel.aonline = (uint8_t)om_browse_room_only(&g_list, it->idx, ip ? ip->product : NULL);
    g_panel.only = !DRIVE_CAN(OM_DRV_STARTS);
    /* the panel's static Pad row, whatever pad is connected -- unknown (NULL) if this key has no compat row */
    {
        const char *note = NULL;
        uint8_t cf = 0;
        compat_note(c, e.key, ip ? ip->area_flags : e.area, &note, &cf);
        g_panel.pad_note = note;
        g_panel.igr_def = (uint8_t)om_igr_want(g_prefs.set.igr, OM_PG_DEFAULT, cf);
    }
    om_sfx(OM_SFX_SELECT);
#ifdef OMSAT_FAKECARD
    if (om_boot_diag()) {   /* the most SD files open at once so far (the two-files rule) */
        char line[41], h[12];
        strcpy(line, "PANEL FDMAX ");
        strcat(line, om_itoa(h, om_fakesat_fd_max()));
        om_text_put(0, 21, line, 40);
        s_open_fd_max = (uint8_t)om_fakesat_fd_max();
        s_open_frame = g_frame;
        s_open_vblank = om_v2_vblanks();
        s_open_music_bytes = om_audio_stream_bytes();
        g_panel_presses = 0;
        s_open_underruns = om_audio_underruns();
    }
#endif
    panel_open(gid, title);
    panel_discs(c, it->idx);
    panel_header(title, s_set_total);
    panel_cheat_line();
    om_loading_preload_early((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
    g_panel_preload = 1;
    g_panel_idx = it->idx;
    return 1;
}

static OM_COLD void panel_save(void)
{
    uint32_t len = 0, n = 0;
    int rc;
    if (!s_opts_gid[0] || !DRIVE_CAN(OM_DRV_WRITES)) return; /* no game id (a Disc row's change): nothing to keep */
    if (g_disc_opts && g_game_opts.id[0]) g_game_opts.disc = s_disc_code;
    sd_quiet();                                            /* the music's and any art job's files closed */
    om_loading_preload_pause();
    if ((rc = read_pergame(&len)) != OM_OK) { panel_error("PER-GAME: NOT SAVED ", rc); return; }
    if (om_pergame_count(PERGAME_IN, len) < 0) {               /* corrupt: kept as PERGAME.BAK, then a clean file */
        if ((rc = om_sd_write_buf(OM_PATH_PERGAME_BAK, PERGAME_IN, len)) != 0) { panel_error("PER-GAME: BACKUP FAILED ", rc); return; }
#ifdef OMSAT_FAKECARD
        if (om_boot_diag()) {   /* the backup's bytes, for a byte-exact check against the seed */
            char line[41], h[12];
            uint32_t crc = om_crc32(0, PERGAME_IN, len), i;
            static const char hexd[] = "0123456789ABCDEF";
            strcpy(line, "BAK LEN ");
            strcat(line, om_itoa(h, (int)len));
            strcat(line, " CRC ");
            for (i = 0; i < 8; i++) h[i] = hexd[(crc >> (28 - 4 * i)) & 15];
            h[8] = 0;
            strcat(line, h);
            om_text_put(0, 20, line, 40);
        }
#endif
        len = 0;
    }
    rc = g_game_opts.id[0] ? om_pergame_put(PERGAME_IN, len, &g_game_opts, PERGAME_OUT, OM_PERGAME_MAX_BYTES, &n)
                    : om_pergame_del(PERGAME_IN, len, s_opts_gid, PERGAME_OUT, OM_PERGAME_MAX_BYTES, &n);
    if (rc != OM_OK) { panel_error("PER-GAME: NOT SAVED ", rc); return; }
    if ((rc = om_sd_replace(OM_PATH_PERGAME, PERGAME_OUT, n)) != 0) { panel_error("PER-GAME: WRITE FAILED ", rc); return; }
    om_folders_status(g_game_opts.id[0] ? "Per-game options saved" : "Options reset to defaults");
#ifdef OMSAT_FAKECARD
    if (om_boot_diag()) {   /* the fake card's file, for a byte-exact check against omsat.pergame */
        char line[41], h[12];
        uint32_t crc = om_crc32(0, PERGAME_OUT, n), i;
        static const char hexd[] = "0123456789ABCDEF";
        strcpy(line, "PG LEN ");
        strcat(line, om_itoa(h, (int)n));
        strcat(line, " CRC ");
        for (i = 0; i < 8; i++) h[i] = hexd[(crc >> (28 - 4 * i)) & 15];
        h[8] = 0;
        strcat(line, h);
        om_text_put(0, 22, line, 40);          /* row 23 is the audio line (audio.c) */
    }
#endif
}

static OM_COLD int panel_after_key(uint8_t kind, int f)
{   /* the game panel's close: its read-ahead paused, its changes saved; returns the flags left */
    if ((f & OM_OV_CLOSED) && kind == OM_OV_GAME) {
#ifdef OMSAT_FAKECARD
        if (om_boot_diag() && g_panel_preload) {   /* the panel's frame rate and read-ahead (KB) */
            char line[41], h[12];
            strcpy(line, "PANEL FDMAX ");
            strcat(line, om_itoa(h, s_open_fd_max));
            strcat(line, " I");
            strcat(line, om_itoa(h, (int)(g_frame - s_open_frame)));
            strcat(line, " V");
            strcat(line, om_itoa(h, (int)(om_v2_vblanks() - s_open_vblank)));
            strcat(line, " K");
            strcat(line, om_itoa(h, (int)(om_loading_preload_have() / 1024u)));
            strcat(line, " P");
            strcat(line, om_itoa(h, (int)g_panel_presses));
            om_text_put(0, 21, line, 40);
            {
                uint32_t vb = om_v2_vblanks() - s_open_vblank, b = om_audio_stream_bytes() - s_open_music_bytes;
                uint32_t r = vb ? b / vb * 60u : 0, u = om_audio_underruns() - s_open_underruns, a5 = om_audio_min_ahead5();
                strcpy(line, "MUSR ");
                strcat(line, om_itoa(h, (int)r));
                strcat(line, " U");
                strcat(line, om_itoa(h, (int)u));
                strcat(line, " A");
                strcat(line, om_itoa(h, (int)a5));
                strcat(line, u ? " FAIL" : vb < 600u ? " SHORT" : r >= 88200u * 95u / 100u && a5 >= 2u ? " PASS"
                       : " FAIL");
                om_text_put(0, 3, line, 40);
            }
        }
#endif
        om_loading_preload_pause();                        /* its file closed; the bytes stay for the launch */
        g_panel_preload = 0;
        if (f & OM_OV_PGSAVE) panel_save();
    }
    return f;
}

static OM_COLD void page_begin(void)
{
    om_text_set_inset(om_safe_margin(g_om_safe.level) / 8);
    om_text_clear();
    om_fade_black(MENU_FADE_MASK);
    om_v1_begin();
    slSynch();
}

static OM_COLD void page_end(void)
{
    om_text_clear();
    om_text_set_inset(0);
    om_fade_clear(MENU_FADE_MASK);                         /* an open panel's veil comes back with the next frame */
}

/* Unlike fwcheck.c's own continuing A, the loading screen that follows reads only the A+B+C+Start combo
 * and ST_FAILED's "any press". */
static OM_COLD int pad_warn(const char *note)
{
    uint32_t n = (uint32_t)strlen(note), cut = 0, j;
    Uint16 p = 0;
    page_begin();
    om_text_put(0, 8, "CONTROLLER WARNING", 34);
    if (n > 34u) {
        for (j = 1; j < n && j < 34u; j++)
            if (note[j] == ' ') cut = j;
        if (!cut) cut = 34;
        om_text_put(0, 10, note, (int)cut);           /* om_text_put itself caps at width: no copy needed */
        om_text_put(0, 11, note + cut + (note[cut] == ' ' ? 1 : 0), 34);
    } else
        om_text_put(0, 10, note, 34);
    om_text_put(0, 13, "A: LAUNCH ANYWAY   B: BACK", 34);
    om_pad_prime();
    for (;;) {
        Uint16 held;
        p = om_pad_poll();
        held = om_pad_held();
        if (om_pad_soft_reset(held)) om_return_official();
        if (p & (PER_DGT_TA | PER_DGT_TB)) break;
        om_audio_tick();                               /* the music's refill: a page is no reason to starve it */
        om_v1_begin();
        slSynch();
    }
    page_end();
    om_pad_prime();
    return (p & PER_DGT_TA) ? 1 : 0;
}

/* Kai's product-only folder is the game's while the region folder is absent (pgsplan.h want_po, the
 * launcher's own rule). */
static OM_COLD int slot_saves(const char *gid, uint8_t slot)
{
    char d[OM_PGS_DIR], p[80], c[80];
    om_gen_scr g;                                          /* savegen.h's listing buffers */
    uint32_t *st = g.st, size, gen;
    int len, n = 0, po = 0;
    if (!om_pgs_product_dir(d, gid)) {
        strcpy(p, "/aether/"); strcat(p, d);
        if (om_sd_size(p, &size) == 0) {
            om_pgs_slot_dir(d, gid, 0);
            strcpy(p, "/aether/"); strcat(p, d);
            po = om_sd_size(p, &size) != 0;
        }
    }
    if (om_pgs_slot_dir_po(d, gid, slot, po)) return -1;
    strcpy(p, "/aether/"); strcat(p, d);
    if (om_gen_cur(p, c, &gen, &g)) return -1;             /* the current set (its newest generation) */
    if ((len = s_opendir(om_sd_path(c))) < 0)
        return len == -FR_NO_PATH || len == -FR_NO_FILE ? 0 : -1;
    while ((len = s_stat(NULL, (s_stat_t *)st, (int)sizeof g.st - 4)) > 0) {
        s_stat_t *e = (s_stat_t *)st;
        const char *nm = e->name;
        if (len > 4 && nm[len - 4] == '.' && (nm[len - 3] | 32) == 'b' && (nm[len - 2] | 32) == 'u' &&
            (nm[len - 1] | 32) == 'p' && !(e->attrib & AM_DIR))
            n++;
    }
    return len == SAT_ETIMEDOUT ? -1 : n;
}

static OM_COLD int slot_pick(const char *gid, uint8_t *slot)
{
    char line[40], sel[16];
    int r = 0, shown = -1;
    page_begin();
    om_text_put(0, 8, "PER-GAME SAVES", 34);
    om_text_put(0, 14, "LEFT/RIGHT: SLOT", 34);
    om_text_put(0, 15, "A: LAUNCH   B: BACK", 34);
    om_pad_prime();
    for (;;) {
        Uint16 p, held;
        uint16_t k = 0;
        if (shown != *slot) {
            shown = *slot;
            strcpy(sel, "SAVE SLOT: < 0 >");
            sel[13] = (char)('0' + *slot);
            om_text_put(0, 10, sel, 34);
            om_slot_line(line, sizeof line, *slot, slot_saves(gid, *slot),
                         !strcmp(gid, g_saves_gid) && g_saves_slot == *slot);
            om_text_put(0, 12, "                                  ", 34);
            om_text_put(0, 12, line, 34);
        }
        p = om_pad_poll();
        held = om_pad_held();
        if (om_pad_soft_reset(held)) om_return_official();
        if (p & PER_DGT_KL) k |= OM_K_LEFT;
        if (p & PER_DGT_KR) k |= OM_K_RIGHT;
        if (p & PER_DGT_TA) k |= OM_K_A;
        if (p & PER_DGT_TB) k |= OM_K_B;
        if (p & PER_DGT_ST) k |= OM_K_START;
        if ((r = om_slot_key(slot, k)) != 0) break;
        om_audio_tick();                               /* the music's refill: a page is no reason to starve it */
        om_v1_begin();
        slSynch();
    }
    page_end();
    om_pad_prime();
    return r == OM_SP_LAUNCH;
}

/* the launcher's screens continue the loading screen's look: the cover on screen now (VDP1 VRAM, intact until its
 * step 5) and the theme's colors */
static OM_COLD void give_launcher_look(om_launch_opts *o, uint16_t row)
{   /* the launcher's screens continue the loading screen's look: the launched game's own cover or none (never the
     * hero's whatever-it-shows: 2026-12-10, a room's game showed the Aether Online tile, R11's LINK TEST Daytona's) */
    uint32_t tex;
    int w, h, tall;
    if (om_art_launch_cover(row, &tex, &w, &h, &tall)) {
        o->art = tex;
        o->art_w = (uint8_t)w;
        o->art_h = (uint8_t)h;
    }
    o->sty[0] = g_style.txt;
    o->sty[1] = g_style.acc2;
    o->sty[2] = g_style.acc;
}

static OM_COLD void run_launch(om_card *c, const om_tree *t, const om_card_bufs *bufs, om_load_game *g);

/* 1: handled (open, or refused with a notice); 0: it did not open (named in a notice). */
static OM_COLD void popup_closed(const om_card_bufs *bufs, int saved);
static void idle_rearm(void);
static void draw_frame(const om_card *c, const om_tree *t);
static const om_card *g_view_card;
static const om_tree *g_view_tree;
static const uint16_t k_button_mask[OM_BTN_COUNT];
static OM_COLD int popup_frame(void)
{
    Uint16 p, held;
    draw_frame(g_view_card, g_view_tree);
    om_fade_veil(VEIL_MASK, g_veil[0], g_veil[1], g_veil[2]);
    slSynch();
    p = om_pad_poll();
    held = om_pad_held();
    return (om_remap_acts(&g_prefs.set.pad, p, k_button_mask) & (1u << OM_ACT_BACK)) != 0 || om_pad_soft_reset(held);
}

static OM_COLD int open_popup(const om_card *c, const om_card_bufs *bufs, int mode)
{
    om_pop_req r;                                          /* copied by the overlay's open */
    char why[OM_TOAST_MSG];
    int rc;
    if (om_card_old_folder && mode != 2 && mode != 5 && mode != 6) { om_folders_status(OM_OLD_FOLDER_MSG); return 1; }
    if (mode == 2 || mode == 3) {
        om_loading_preload_pause();
        g_panel_preload = 0;
        if (g_overlay.dirty) panel_save();
        if (mode == 2 && !s_opts_db_key[0]) return 1;
    } else if (g_overlay.dirty)
        save_settings();
    om_loading_preload_drop();                             /* its HWRAM and LW bytes are the popup's now */
    om_loading_preload_lw_drop();
    memset(&r, 0, sizeof r);
    r.kind = mode == 2 ? OM_POP_CHEATS : mode == 3 ? OM_POP_SAVES : mode == 5 ? OM_POP_ABOUT
           : mode == 6 ? OM_POP_ONLINE : OM_POP_SAVES_ALL;
    r.cheat_jhl = g_panel.ch_notice == OM_CPN_NEEDCWX;        /* 0.2: the record says JHL cannot arm them */
    if (mode == 2 || mode == 3) {
        strncpy(r.gid, s_opts_gid, sizeof r.gid - 1);
        strncpy(r.key, s_opts_db_key, sizeof r.key - 1);
        strncpy(r.title, g_game_opts.title[0] ? g_game_opts.title : s_opts_db_key, sizeof r.title - 1);
    }
    r.sty = &g_style;
    r.db = c->db_rc ? NULL : &c->db;
    r.arena = (uint8_t *)bufs->work;
    r.arena_cap = (uint32_t)sizeof *bufs->work;
    r.tables = om_art_lend();                              /* the art job dropped; finished covers stay on screen */
    r.tables_cap = OM_ART_LEND_BYTES;
    r.fps = g_prefs.set.anim == OM_ANIM_OFF ? 0u : g_fps; /* 0: Animations Off, the popup's text never scrolls */
    r.pump = popup_frame;
    if (mode == 6) {                                       /* the Aether Online popup (pop/ponline.h) */
        uint32_t k;
        r.tree = g_list.tree;
        r.lib = g_list.lib;
        r.art = c->art_rc ? NULL : &c->art;
        for (k = 0; k < 3u && k < OM_BK_COUNT; k++) r.bucket[k] = g_list.bucket[k];
        r.online = (om_online_flags() & OM_ON_F_ON) != 0;
    }
    if ((rc = om_pop_open(&r, (uint8_t *)bufs->work, why, sizeof why)) == 0) return 1;
    popup_closed(bufs, 0);
    {   /* Cheats and Manage saves have no other home (LAUNCHER.BIN refuses OM_HO_CHEATS / OM_HO_SAVEMGR) */
        char msg[OM_TOAST_MSG];
        const char *w = why[0] ? why : "Popup";
        if (mode >= 2 && mode <= 4 && (rc == OM_POP_E_NONE || rc == OM_POP_E_BUILD))
            w = mode == 2 ? "Cheats need POPUP.BIN: copy Aether's files again"
                          : "Manage saves needs POPUP.BIN: copy Aether's files again";
        om_msg_rc(msg, sizeof msg, w, "", rc);              /* an error's toast: red, kept until a key */
        om_folders_status(msg);
    }
    return 0;
}

/* after a popup (or a failed open): the stage and the work area are the panel's again */
static OM_COLD void popup_closed(const om_card_bufs *bufs, int saved)
{
    om_art_invalidate();                                   /* the canvas was lent: the selection's art re-requested */
    if (g_overlay.kind == OM_OV_GAME) {                         /* the panel's read-ahead starts over */
        if (saved) {                                       /* the Cheats row's count, from the file just written */
            uint8_t n0 = g_panel.ch_notice;
            panel_cheat_line();
            panel_reset_notice(n0);
        }
        if (saved && g_game_opts.cheat_trip) { /* 0.2: the cheats saved again: no "Stopped last time" */
            g_game_opts.cheat_trip = 0;
            g_overlay.dirty = 1;                                /* PERGAME.INI written when the panel closes */
        }
        om_loading_preload_early((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
        g_panel_preload = 1;
    }
    idle_rearm();
}

/* a game's loading screen and the hand-off, or back to the menu (a canceled or failed launch) */
static OM_COLD void run_launch(om_card *c, const om_tree *t, const om_card_bufs *bufs, om_load_game *g)
{
    om_load_env env;
    om_load_out out;
    fade_ctx fc;
    int ti;
    char theme_msg[OM_TOAST_MSG];
    om_online_keep.idx = s_started_idx;                     /* a switchboard disc keeps the call (onnet.c link_kind) */
    if (!(om_online_launch(OM_LK_NORMAL) & OM_ON_F_LAUNCH)) {   /* online: "Disconnect to play this?" first (its A */
        s_pending_launch = g; /* hangs up, then resume_pending_launch runs this again); else, */
        return;                                            /* before any SD read: LOADING, the UART quiet */
    }
    /* a per-game panel's early read of LOADBG.BIN (its HWRAM part) is adopted here, not read again */
#ifdef OMSAT_FAKECARD
    {   /* the adoption's cost (lw_verify hashes up to 92 KB of LWRAM), before the fade-out */
        uint32_t v = om_v2_vblanks();
        uint16_t t = om_ut_frc();
        om_loading_preload_begin((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
        if (om_boot_diag()) {
            char line[41], h[12];
            strcpy(line, "ADOPT US");
            strcat(line, om_itoa(h, (int)om_ut_frc_us((uint16_t)(om_ut_frc() - t))));
            strcat(line, " VB");
            strcat(line, om_itoa(h, (int)(om_v2_vblanks() - v)));
            om_text_put(0, 20, line, 40);
        }
    }
#else
    om_loading_preload_begin((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
#endif
    fc.c = c; fc.t = t; fc.preload = 1; fc.vb_last = 0; fc.misses = 0;
    om_fade_out(MENU_FADE_MASK, MENU_FADE_MS, g_prefs.set.anim, fade_draw, &fc);
    env.sty = &g_style;
    env.anim = g_prefs.set.anim;
    env.fps = g_fps;
    env.loaded = game_started;
    env.ctx = c;
    om_loading_run(g, launch_bufs(), &env, &out);
    om_diag_record_load(&out);   /* the diag screen's "last run" page -- out goes out of scope below */
    if (out.result == OM_LOAD_HANDOFF) om_audio_handoff();    /* every slot off, common word restored */
#ifndef OMSAT_FAKECARD
    if (out.result == OM_LOAD_HANDOFF)
        om_drive_now->start();                             /* does not return; the screen is black (faded) */
#else
#endif
    /* back to the menu, still black: its LWRAM data, theme and colors, then it fades up */
    read_saves_held();                                         /* the details card's "Saves in console" */
    om_art_invalidate();
    if (out.li.clobbered)
        om_card_reload_lw(c, bufs);
    om_loading_preload_drop();                             /* the work area: ONLINE.BIN read again if it was open */
    om_online_reload((uint8_t *)bufs->work);
    ti = om_themes_find(g_prefs.set.theme);
    {
        uint32_t ser = g_status_serial;
        show_theme(ti < 0 ? OM_THEME_SATURN : (uint16_t)ti);   /* the NBG1 bitmap and its palette (CRAM 256-511) */
        theme_msg[0] = 0;
        if (g_status_serial != ser) {                      /* a theme / BG.BIN error is kept */
            strncpy(theme_msg, g_status, sizeof theme_msg - 1);
            theme_msg[sizeof theme_msg - 1] = 0;
        }
    }
    rows_invalidate();
    g_content_serial++;
    draw_panels(c, 0); /* the panels back at once, while black (not 8 cells a frame) */
    om_v2_rects_flush();
    {
        if (out.result == OM_LOAD_FAILED) {
            om_folders_status(out.msg);
            om_sfx(OM_SFX_ERROR);
            if (theme_msg[0])
                strcpy(g_status_next, theme_msg);
        } else if (theme_msg[0])
            om_folders_status(theme_msg);
        else if (out.result == OM_LOAD_CANCEL)
            om_folders_status("Launch canceled");
#ifdef OMSAT_FAKECARD                                      /* fake-only wording stays out of --app */
        else                                               /* the fake build stops short of the hand-off */
            om_folders_status("Fake build: would hand off now");
#endif
    }
    om_audio_event(OM_AEV_MUSIC_RESUME);
    g_reset_latch = 1;
#ifdef OMSAT_FAKECARD
    g_diag_redraw = 1;
    if (om_boot_diag()) {   /* only with `fakecard --diag` */
        char line[41], n[12];
        strcpy(line, "LOAD R");
        strcat(line, om_itoa(n, out.result));
        strcat(line, " F");
        strcat(line, om_itoa(n, (int)out.frames));
        strcat(line, " M");
        strcat(line, om_itoa(n, (int)out.misses));
        strcat(line, " BG");
        strcat(line, om_itoa(n, (int)out.bg_frames));
        strcat(line, " L");
        strcat(line, om_itoa(n, (int)out.bg_wraps));
        strcat(line, " RC");
        strcat(line, om_itoa(n, out.rc));
        strcat(line, " FO");
        strcat(line, om_itoa(n, (int)fc.misses));               /* the menu's fade-out (preload) misses */
        strcat(line, " X");
        strcat(line, om_itoa(n, (int)out.crc_misses));          /* the one wrap CRC check (fake only) */
        strcat(line, " LT");
        strcat(line, om_itoa(n, (int)out.bg_late));             /* background V-blanks late */
        strcat(line, " PV");
        strcat(line, om_itoa(n, (int)out.pre_vbl));             /* LOADBG.BIN preload, V-blanks */
        om_text_put(0, 24, line, 40);
    }
#endif
    fc.preload = 0;
    fc.vb_last = 0;
    om_fade_in(MENU_FADE_MASK, MENU_FADE_MS, g_prefs.set.anim, fade_draw, &fc);
    g_frames_restart = 1;
    memset(g_phase_us, 0, sizeof g_phase_us); /* the fades' frame_draw time is not one menu frame's */
}

static uint16_t g_room_row = 0xFFFFu;        /* Aether Online: the room's game (the helper's LOAD), else the row's */
#define OM_ROOM_COVER_TICKS 64u                 /* a room game's cover read at its launch: at most 64 art ticks (one
                                                 * 2 KB read each, ~8 ms on the user's card), then NO ART */
static OM_COLD void open_online(const om_card_bufs *bufs, uint16_t key);

static OM_COLD void list_changed(int dir);
static OM_COLD void launch_selected(om_card *c, const om_tree *t, Uint8 area, const om_card_bufs *bufs)
{
    int room = g_room_row != 0xFFFFu;                       /* the room's game (the helper's LOAD) */
    uint16_t row = room ? g_room_row : om_browse_selected(&g_list)->idx;
    static om_load_game g;
    s_pending_launch = 0;                                         /* g is refilled below: a parked launch's is gone */
    if (om_browse_close_fill(&g_list)) list_changed(0); /* its fill lives in ONLINE.BIN, which a launch overwrites */
    s_returns_online = (uint8_t)(room || om_browse_in_aether(&g_list, row)); /* ONLINE.INI ret=1 at the commit point */
    if (s_returns_online && !room && (g_panel.aonline || !DRIVE_CAN(OM_DRV_STARTS))) {
        g_picked_disc = 0xFFFFu;
        om_online_keep.idx = row;
        open_online(bufs, OM_ON_KEY_HOST);
        return;
    }
    uint16_t idx = g_picked_disc < c->lib.count && om_discset_row(&c->lib, g_picked_disc) == row
                   ? g_picked_disc : row;
    uint32_t discs = set_disc_count(c, row);
    om_lib_entry e, e1;
    om_game gm;
    int have;
    uint8_t rbits;
    g.label = NULL;                                        /* a game: "NOW LOADING" */
    {   /* what the loading screen shows: the details card's data, in the mockup's two meta lines */
        const om_sysid *ip = om_info_find(idx);
        uint32_t tex;
        int w, h, tall;
        have = game_lookup(c, idx, &e, &gm);
        e1 = e;
        e1.disc_total = 1;                                 /* "Disc n of m" is on the second meta line instead */
        game_title(c, row, &e1, have ? &gm : NULL, g.title, sizeof g.title);
        if (discs) e.disc_total = (uint8_t)discs;                /* "Disc n of N": the set's discs, not IP.BIN's m */
        om_load_meta(&e, have ? &gm : NULL, have ? om_gamesdb_genre(&c->db, gm.genre) : NULL, ip, g.meta1,
                     sizeof g.meta1, g.meta2, sizeof g.meta2);
        if (room && !om_art_shows(row))                    /* a room's game: its cover read now if it is not shown (the
                                                            * user's option C; shown or cached: no read) */
            om_art_fetch(c, t, row, OM_ROOM_COVER_TICKS, NULL);   /* back to back: its reads only, no frame waits */
        g.art = om_art_launch_cover(row, &tex, &w, &h, &tall);   /* this game's own cover, else NO ART */
        g.square = g.art ? !tall : placeholder_square(c);
        g.path = e.path;                                   /* in the LIBRARY.IDX pool (HWRAM s_libbuf) */
        g.area = area;
        rbits = ip ? ip->area_flags : e.area;              /* the compat lookup's region bits */
    }
    s_started_idx = idx;
    g_picked_disc = 0xFFFFu;
    g_room_row = 0xFFFFu;
    om_audio_event(OM_AEV_SELECT);
    om_audio_event(OM_AEV_MUSIC_FADE_OUT);                 /* the music fades out here */
    om_art_invalidate(); /* an in-flight art job closes its file: one SD file at a time */
    launch_opts(c, idx, &e, &g, room);                 /* after the art job, which stages in OM_LW_STAGE */
    give_launcher_look(&g.opts, row);
    /* the hand-off flag mirrors launch_opts' own om_igr_want result (g.opts.igr) -- not a second,
     * independently-fed om_igr_want call -- so this and the per-game options byte cannot disagree. */
    g.flags = g.opts.igr ? 0u : OM_HO_NO_IGR;
    if (!room) {
        const char *note = NULL;
        uint8_t flags = 0;
        compat_note(c, e.key, rbits, &note, &flags);
        if (om_pad_conflict(om_pad_kind(om_pad_port1_id(), 0), flags) && !pad_warn(note ? note : "Use a standard pad")) {
            om_audio_event(OM_AEV_MUSIC_RESUME);
            om_folders_status("Launch canceled");          /* the same text the loading screen's own cancel posts */
            return;
        }
    }
    if (s_ask_slot && !room && !slot_pick(g.opts.gid, &g.opts.slot)) {   /* Slot "Ask"; nothing written yet */
        om_audio_event(OM_AEV_MUSIC_RESUME);
        om_folders_status("Launch canceled");
        return;
    }
    run_launch(c, t, bufs, &g);
}

static om_idle g_idle;
static uint32_t s_saver_frames;       /* saver frames since it started: the logo's own fade-up */

static void idle_rearm(void)
{
    om_idle_set(&g_idle, om_idle_vblanks(g_prefs.set.saver_min, g_fps), om_v2_vblanks());
}

static OM_COLD void saver_start(const om_card *c, const om_tree *t)
{
    fade_ctx fc;
    om_saver_begin(om_v2_vblanks(), om_safe_margin(g_prefs.set.overscan));
    fc.c = c; fc.t = t; fc.preload = 0; fc.vb_last = 0; fc.misses = 0;
    om_fade_out(MENU_FADE_MASK, MENU_FADE_MS, g_prefs.set.anim, fade_draw, &fc);
    slColOffsetB(-255, -255, -255);
    slColOffsetBUse(SPRON);
    s_saver_frames = 0;
}

static void saver_frame(void)
{
    /* 250 ms up from black (FADE_IN, interstitial.c) */
    int v = s_saver_frames >= 15u ? 0 : -255 + 17 * (int)s_saver_frames;
    s_saver_frames++;
    slColOffsetB((Sint16)v, (Sint16)v, (Sint16)v);
    om_v1_begin();
    om_saver_draw();
    slSynch();                                                 /* one per loop iteration */
}

static OM_COLD void saver_stop(const om_card *c, const om_tree *t)
{   /* the sprites back on offset A (still -255), then the menu fades in as after a launch */
    fade_ctx fc;
    g_frame += 2;
    slColOffsetB(0, 0, 0);
    slColOffsetAUse(SPRON);
    fc.c = c; fc.t = t; fc.preload = 0; fc.vb_last = 0; fc.misses = 0;
    om_fade_in(MENU_FADE_MASK, MENU_FADE_MS, g_prefs.set.anim, fade_draw, &fc);
    g_frames_restart = 1;                                          /* the saver's frames are not missed menu frames */
    memset(g_phase_us, 0, sizeof g_phase_us);
}

/* The remappable buttons, in remap.h's OM_BTN_* order (SL_DEF.H:1250-1262). */
static const uint16_t k_button_mask[OM_BTN_COUNT] = { PER_DGT_TA, PER_DGT_TB, PER_DGT_TC, PER_DGT_TX, PER_DGT_TY,
                                                   PER_DGT_TZ, PER_DGT_TL, PER_DGT_TR };
#define ACT(a) (1u << (a))

static uint16_t overlay_keys(Uint16 p, uint16_t a)
{   /* a = om_remap_acts(p): OK / Back / Filter come through the map */
    uint16_t k = 0;
    if (p & PER_DGT_KU) k |= OM_K_UP;
    if (p & PER_DGT_KD) k |= OM_K_DOWN;
    if (p & PER_DGT_KL) k |= OM_K_LEFT;
    if (p & PER_DGT_KR) k |= OM_K_RIGHT;
    if (a & ACT(OM_ACT_OK)) k |= OM_K_A;
    if (a & ACT(OM_ACT_BACK)) k |= OM_K_B;
    if (a & ACT(OM_ACT_FILTER)) k |= OM_K_Z;
    if (p & PER_DGT_ST) k |= OM_K_START;
    return k;
}

const om_icon *om_act_badge(uint8_t act)
{
    static const om_icon *const k[OM_BTN_COUNT] = { &om_icon_badge_a, &om_icon_badge_b, &om_icon_badge_c,
        &om_icon_badge_x, &om_icon_badge_y, &om_icon_badge_z, &om_icon_badge_l, &om_icon_badge_r };
    uint8_t btn = g_prefs.set.pad.btn[act];
    return btn < OM_BTN_COUNT ? k[btn] : &om_icon_badge_a;
}

char om_act_letter(uint8_t act) { return om_btn_letter(g_prefs.set.pad.btn[act]); }

static OM_COLD void pad_map_changed(void)
{
    int i;
    for (i = 0; i < OM_NHINTS; i++)
        om_ut_icon(&s_hint_badge[i], om_ui_hint_act[i] < OM_ACT_COUNT ? om_act_badge(om_ui_hint_act[i])
                                                                  : &om_icon_badge_st);
    om_ovdraw_hints(&g_prefs.set.pad);
    om_pad_set_repeat((Uint16)(PER_DGT_KU | PER_DGT_KD | om_remap_mask(&g_prefs.set.pad, OM_ACT_PGUP, k_button_mask) |
                               om_remap_mask(&g_prefs.set.pad, OM_ACT_PGDN, k_button_mask)));
    om_istl_set_ok(om_remap_mask(&g_prefs.set.pad, OM_ACT_OK, k_button_mask));
}

static OM_COLD void save_settings(void)
{
    char msg[OM_TOAST_MSG];
    time_mark pm = time_now();
    int rc;
    if (!DRIVE_CAN(OM_DRV_WRITES | OM_DRV_KEEPS)) return;
    sd_quiet(); /* also frees SETTINGS_IN/SETTINGS_OUT's stage slots (the art job) */
    rc = om_persist_save_settings(&g_prefs, SETTINGS_IN, SETTINGS_OUT);
    if (DRIVE_CAN(OM_DRV_WRITES)) om_audio_save_state();         /* a safe moment for MUSICPOS.TXT too */
    phase_add(PH_SAVE, pm);
    if (rc) {
        const char *m = DRIVE_CAN(OM_DRV_KEEPS) ? om_keep_error(rc) : msg;
        om_msg_rc(msg, sizeof msg, "SETTINGS.INI NOT SAVED: ", om_strerror(rc), rc);
        if (m) om_folders_status(m);
    }
}

static int16_t genre_rank_of(const om_card *c)
{
    uint16_t id = genre_id(c, g_prefs.set.filter_genre);
    return id == OM_FILTER_ANY ? -1 : (int16_t)g_sort.genre_rank[id];
}

static const char *genre_name_at(const om_card *c, int16_t rank)
{
    const char *g = rank < 0 || c->db_rc ? NULL : om_gamesdb_genre(&c->db, g_sort.genre_by_rank[rank]);
    return g ? g : "all";
}

static OM_COLD void show_theme(uint16_t i)
{
    char msg[41];
    int rc;
    time_mark pm = time_now();
    om_art_invalidate();                                     /* themes stage through OM_LW_STAGE */
    rc = om_themes_apply(i, (uint8_t *)OM_CT(OM_LW_STAGE), OM_LW_STAGE_MAX, msg);
    om_art_theme_changed();                                  /* the virtual-folder tiles take the new colors */
    if (rc && !msg[0])                                       /* a failure never blanks the line */
        om_msg_rc(msg, sizeof msg, "THEME: ", om_strerror(rc), rc);
    if (rc || msg[0])
        om_folders_status(msg);
    style_update();
    phase_add(PH_THEME, pm);
}

static void apply_theme(uint16_t i)
{
    show_theme(i);
    om_logo_rebind();                                        /* header logo edges over the new background */
    strncpy(g_prefs.set.theme, om_themes_name(i), sizeof g_prefs.set.theme - 1);
    g_prefs.set.theme[sizeof g_prefs.set.theme - 1] = 0;
}

static void clock_status(void)
{   /* a bad RTC byte is named once per rc change; it clears only while the status line still shows it */
    static char shown[41];
    int rc = om_rtc_rc();
    char msg[41];
    if (rc) {
        om_msg_rc(msg, sizeof msg, "CLOCK: BAD RTC", "", rc);
        if (strcmp(msg, shown)) {
            status_auto(msg);
            strcpy(shown, msg);
        }
    } else if (shown[0]) {
        if (!strcmp(g_status, shown))
            status_auto("");
        shown[0] = 0;
    }
}

static void close_overlay(const om_card *c, int flags, uint8_t kind)
{
    if (kind == OM_OV_FILTER) {
        const char *g = g_overlay.genre < 0 ? "" : genre_name_at(c, g_overlay.genre);
        strncpy(g_prefs.set.filter_genre, g, sizeof g_prefs.set.filter_genre - 1);
        g_prefs.set.filter_genre[sizeof g_prefs.set.filter_genre - 1] = 0;
        apply_sort_filter(c);
        om_folders_status(g_prefs.set.filter_region || g_prefs.set.filter_genre[0] ? "FILTER ON" : "FILTER OFF");
    }
    if (flags & OM_OV_CHANGED)
        save_settings();
}

static OM_COLD void list_init(const om_card *c, const om_tree *t)
{
    om_browse_init(&g_list, t, &c->lib, &g_sort, c->db_rc ? NULL : &c->db, &g_prefs.favs, &g_prefs.recent);
    g_list.online = 1;                                        /* Aether Online: the root's first row, selected */
    om_browse_refresh(&g_list);
    om_browse_move(&g_list, -1);
}

static OM_COLD void load_lists(om_card *c, const om_tree *t)
{
    char msg[OM_TOAST_MSG], num[12];
    int ti;
    const om_gamesdb *db = c->db_rc ? NULL : &c->db;
    /* The sort build moved after the other two (it reads neither) so step 5 is one span. */
    om_boot_step_begin(OM_BT_PERSIST);
    /* OM_LW_STAGE is free here: no art job has started yet. g_list's scratch arrays are only borrowed. */
    om_persist_load(&g_prefs, &c->lib, g_list.scratch, g_list.tmp, (uint8_t *)OM_CT(OM_LW_STAGE), OM_LW_STAGE_MAX);
    om_safe_set(&g_om_safe, g_prefs.set.overscan);                    /* before the logo rebind below */
    read_saves_held();
    om_boot_step_end(OM_BT_PERSIST);
    om_boot_step_begin(OM_BT_BG);
    om_themes_scan();
    ti = om_themes_find(g_prefs.set.theme);
    om_istl_bg_dip(ti >= 0 && (uint16_t)ti != OM_THEME_SATURN);   /* no pop under the interstitial */
    show_theme(ti < 0 ? OM_THEME_SATURN : (uint16_t)ti);
    /* the logos' edges blended with the background now shown (OM_LW_STAGE is free again after show_theme) */
    om_istl_rebind((uint8_t *)OM_CT(OM_LW_STAGE), OM_LW_STAGE_MAX);
    om_logo_rebind();
    om_boot_step_end(OM_BT_BG);
    if (g_prefs.set_rc) {
        om_msg_rc(msg, sizeof msg, DRIVE_CAN(OM_DRV_KEEPS) ? "SAVE MEMORY: SETTINGS NOT READ" : "SETTINGS.INI: ",
                  DRIVE_CAN(OM_DRV_KEEPS) ? "" : om_strerror(g_prefs.set_rc), g_prefs.set_rc);
        om_folders_status(msg);
    } else if (ti < 0) {
        om_msg_rc(msg, sizeof msg, "THEME NOT FOUND: ", g_prefs.set.theme, OM_E_FIELD);
        om_folders_status(msg);
    } else if (g_prefs.set.anim_bad[0]) {                             /* like theme= */
        om_msg_rc(msg, sizeof msg, "ANIMATIONS: UNKNOWN anim=", g_prefs.set.anim_bad, OM_E_FIELD);
        om_folders_status(msg);
    } else if (g_prefs.set.pad_bad) {                                 /* pad_* named a button twice */
        om_folders_status("CONTROLS: BUTTON USED TWICE, DEFAULTS");
    } else if (g_prefs.set.bad_key[0]) {                              /* the first unrecognized new key */
        om_msg_rc(msg, sizeof msg, "SETTINGS: BAD VALUE ", g_prefs.set.bad_key, OM_E_FIELD);
        om_folders_status(msg);
    } else if (g_prefs.favs_rc || g_prefs.recent_rc) {
        int rc = g_prefs.favs_rc ? g_prefs.favs_rc : g_prefs.recent_rc;
        om_msg_rc(msg, sizeof msg, g_prefs.favs_rc ? "FAVS.TXT: " : "RECENT.TXT: ", om_strerror(rc), rc);
        om_folders_status(msg);
    } else if (g_prefs.favs.dropped || g_prefs.recent.dropped) {
        om_itoa(num, g_prefs.favs.dropped + g_prefs.recent.dropped);
        strcpy(msg, "FAVS/RECENT: ");
        strcat(msg, num);
        strcat(msg, " not on card, dropped");
        om_folders_status(msg);
    }
    om_boot_step_begin(OM_BT_SORT);
    om_sortctx_build(&g_sort, &c->lib, db);
    {
        uint32_t i, j, n = 0;
        for (i = 0; i < g_prefs.favs.n; i++) {
            uint16_t e = g_prefs.favs.idx[i];
            if (om_sort_hidden(&g_sort, e)) e = (uint16_t)om_discset_row(&c->lib, e);
            for (j = 0; j < n && g_prefs.favs.idx[j] != e; j++) ;
            if (j == n) g_prefs.favs.idx[n++] = e;
        }
        g_prefs.favs.n = (uint16_t)n;
    }
    list_init(c, t);
    om_boot_step_end(OM_BT_SORT);
}

/* --- slots ----------------------------------------------------------------------------------------------------- */
static void alloc_or_fatal(om_ut *t, int cap, int h)
{
    int rc = om_ut_alloc(t, cap, h);
    if (rc)
        om_fatal("UI: VDP1 VRAM POOL FULL (uitext)", rc);
}

static OM_COLD void alloc_textures(void)
{
    int i, hi = om_uf_height(&om_face_item), hs = om_uf_height(&om_face_small), ht = om_uf_height(&om_face_title);
    om_ut_reset_pool();
    for (i = 0; i < NSLOT; i++) {                                  /* plain rows: box width (fade-cut) */
        alloc_or_fatal(&g_row[i].title, 176, hi);
        alloc_or_fatal(&g_row[i].flag, OM_FLAG_TEX_W, OM_FLAG_H);
        g_row[i].item = -1;
    }
    if (om_ut2_alloc(&s_selected_text, 504, hi))                             /* the selected row, double-buffered */
        om_fatal("UI: VDP1 VRAM POOL FULL (uitext)", OM_E_FULL);
    alloc_or_fatal(&s_selected_flag, OM_FLAG_TEX_W, OM_FLAG_H);
    alloc_or_fatal(&s_toast_star, 8, 8);
    om_ut_icon(&s_toast_star, &om_icon_star);
    alloc_or_fatal(&s_wordmark, om_icon_wordmark.w, om_icon_wordmark.h);
    om_ut_icon(&s_wordmark, &om_icon_wordmark);
    alloc_or_fatal(&s_wordmark_online, om_icon_wordmark_online.w, om_icon_wordmark_online.h);   /* 32 + 256 B */
    om_ut_icon(&s_wordmark_online, &om_icon_wordmark_online);
    alloc_or_fatal(&s_clock_tex, 72, ht);
    if (om_ut2_alloc(&s_crumb_tex, 504, hs) || om_ut2_alloc(&s_title_tex, 504, ht) || om_ut2_alloc(&s_meta_tex, 504, ht) ||
        om_ut2_alloc(&s_toast_tex, 504, hs))                          /* rewritten while on screen */
        om_fatal("UI: VDP1 VRAM POOL FULL (uitext)", OM_E_FULL);
    alloc_or_fatal(&s_count_tex, 56, hs);
    alloc_or_fatal(&s_no_art_tex, 40, hs);
    alloc_or_fatal(&s_toast_rc_tex, 72, hs);
    for (i = 0; i < OM_NHINTS; i++) {
        alloc_or_fatal(&s_hint_tex[i], 48, hs);
        alloc_or_fatal(&s_hint_badge[i], 24, 11);              /* their icons: pad_map_changed, before any frame */
    }
    alloc_or_fatal(&s_pill_word, 24, hs);
    om_ut_text(&s_pill_word, OM_FACE_SMALL, "discs", 0);
    for (i = 0; i < 3; i++) alloc_or_fatal(&s_pill_digit[i], 8, hs);
    for (i = 0; i < 2; i++) {
        alloc_or_fatal(&s_icon_folder[i], 16, 8);
        om_ut_icon(&s_icon_folder[i], &om_icon_folder);
        alloc_or_fatal(&s_icon_star[i], 8, 8);
        om_ut_icon(&s_icon_star[i], &om_icon_star);
        alloc_or_fatal(&s_icon_globe[i], 16, 8);
        om_ut_icon(&s_icon_globe[i], &om_icon_globe);
    }
    om_ovdraw_alloc(alloc_or_fatal);
    om_loading_alloc(alloc_or_fatal);                              /* the loading screen's own slots */
    om_art_cache_claim();                                          /* the pool's unused top -> cover slot C2 */
    om_ut_budget_us(1 << 30);                                      /* boot: no frame to protect yet */
    om_ovdraw_prewarm();
    om_ui_hint_layout(s_badge_x, s_label_x);
}

static void icon_colors(void)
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

/* --- per frame ------------------------------------------------------------------------------------------------- */
static void follow_cursor(void)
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
        om_tween_to(&s_scrollbar_y, sb->y0 + (int)((uint32_t)(span - len) * g_list.top / (uint32_t)(n - OM_ROWS)), glide_frames(120));
    }
    if (g_list.cur != s_last_cur || g_list.top != s_last_top)
        s_marquee_row = 0; /* the newly selected row marquees after its hold */
    s_last_top = g_list.top;
    s_last_cur = g_list.cur;
}

static OM_COLD void list_changed(int dir)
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

static void step_motion(void)
{
    om_tween_step(&s_cursor_y); om_tween_step(&s_scroll_y); om_tween_step(&s_list_x); om_tween_step(&s_list_fade);
    om_tween_step(&s_cover_rise); om_tween_step(&g_overlay_slide); om_tween_step(&s_star_pop); om_tween_step(&s_scrollbar_y);
    om_toast_tick(&g_toast);
    s_marquee_row++;                                                    /* the selected row's marquee clock */
    if (s_star_item >= 0 && !om_tween_active(&s_star_pop) && s_star_add)
        s_star_item = -1;
}

static void show_frame(const om_card *c, const om_tree *t)
{
    draw_frame(c, t);
    om_fade_veil(VEIL_MASK, g_veil[0], g_veil[1], g_veil[2]); /* the main loop's frames only: a fade owns its own */
    if (g_panel_preload) {                                            /* after the drawing, as fade_draw */
        if (g_overlay.kind == OM_OV_GAME && g_quiet_frames >= PANEL_QUIET && !om_tween_active(&g_overlay_slide))
            om_loading_preload_tick_vb(g_loop_frc, g_loop_vblank, panel_read_vbl());   /* drops frames */
        else
            om_loading_preload_tick(g_loop_frc, PRELOAD_END_US);
    }
    slSynch();
    {   /* misses: V-blanks beyond one since the last slSynch return, charged to the costliest phase */
        static uint32_t vb_last;
        uint32_t vb = om_v2_vblanks(), i, worst = 0;
        if (g_frames_restart) { g_frames_restart = 0; vb_last = 0; }
        for (i = 0; i < PH_COUNT; i++) {
            if (g_phase_us[i] > s_phase_max[i]) s_phase_max[i] = g_phase_us[i];
            if (g_phase_us[i] > g_phase_us[worst]) worst = i;
        }
        if (vb_last && vb - vb_last > 1u)
            s_phase_missed[worst] += vb - vb_last - 1u;
        vb_last = vb;
        for (i = 0; i < PH_COUNT; i++) g_phase_us[i] = 0;
    }
}

static void draw_frame(const om_card *c, const om_tree *t)
{
    time_mark pm = time_now();
    int32_t ovp = om_tween_value(&g_overlay_slide);                     /* 0 closed .. 256 open */
    int ov_on = g_overlay.kind != OM_OV_NONE || ovp > 0;
    int ov_dx = (int)((256 - ovp) * (OM_BX(OVERLAY)->x1 - OM_BX(OVERLAY)->x0 + 12) / 256);
    uint32_t mfps = g_prefs.set.anim == OM_ANIM_OFF ? 0u : g_fps;    /* Online's marquees, as om_pop_req.fps */
    if (om_art_serial() != s_art_shown) {                         /* new art: fade up from dark, rise 4 px (150 ms) */
        s_art_shown = om_art_serial();
        om_tween_run(&s_cover_rise, g_prefs.set.anim == OM_ANIM_OFF ? 256 : 0, 256,
                     om_anim_frames(150, g_prefs.set.anim, 0, g_fps));
    }
    uint16_t t0 = om_ut_frc();
    om_v1_set_safe(&g_om_safe);                                    /* hair_update samples too */
    om_v2_set_safe(&g_om_safe);
    {   /* the interstitial's glide and sequenced fade-in (its own V-blank clock) */
        uint16_t w0 = g_wordmark_in, i0 = g_content_in;
        uint32_t op = ovp < 0 ? 0u : ovp > 256 ? 256u : (uint32_t)ovp, dk = 256u - op * (256u - OV_DIM) / 256u;
        om_istl_menu_tick();
        g_wordmark_in = (uint16_t)(om_istl_in(OM_ISTL_WORDMARK) * dk >> 8);
        g_content_in_full = om_istl_in(OM_ISTL_CONTENT);
        g_content_in = (uint16_t)(g_content_in_full * dk >> 8);
        if (op != g_veil_opening) veil_update(op);
        if (g_wordmark_in != w0) hair_update(g_wordmark_in);
        if (g_content_in != i0) bar_update(g_content_in);
    }
    if (g_prefs.set.anim == OM_ANIM_OFF)
        ov_dx = 0;
    om_toast_offer(&g_toast, g_status, g_status_serial, s_status_auto);   /* by serial, every post */
    /* rasterise by priority within the frame's time budget */
    om_ut_budget_us(om_tween_active(&g_overlay_slide) ? OM_RASTER_BUDGET_OV_US : OM_RASTER_BUDGET_US);
    prepare_toast();
    prepare_selected(c, 0);
    if (!g_scroll_held)
        prepare_details(c, t);
    prepare_rows(c, 0);
    prepare_crumb();
    if (g_scroll_held) /* fast scrolling: the rows first, details after */
        prepare_details(c, t);
    prepare_selected(c, 1);                                        /* the marquee texture, during the hold */
    prepare_rows(c, 1);                                            /* prefetch, idle time only */
    om_v1_begin();
    draw_footer();                                                 /* first, so never dropped */
    draw_panels(c, ov_on);
    draw_header();
    draw_crumb();
    icon_colors();
    draw_list();
    draw_details();
    draw_cover(c, 256 - ovp, ov_on, ov_dx);
    if ((om_online_flags() & OM_ON_F_CHIP) && !om_pop_active() && !g_idle.active)
        om_online_draw(&g_style, 256, g_frame, mfps);
    if (om_online_flags() & OM_ON_F_SCREEN)                        /* an Aether Online screen (ONLINE.BIN) */
        om_online_draw(&g_style, 256, g_frame, mfps);
    else if (om_pop_active())
        om_pop_draw(256, g_frame);
    else if (ov_on)
        om_ovdraw(&g_overlay, g_overlay.kind != OM_OV_NONE ? g_overlay.kind : g_overlay_shown, &g_prefs.set,
                  om_themes_name(g_overlay.theme), genre_name_at(c, g_overlay.genre), &g_panel, ov_dx,
                  (uint16_t)(ovp < 0 ? 0 : ovp), g_frame, g_fps, marquee_on(0) ? 2 : marquee_on(1));
    om_v1_set_safe(NULL);
    om_v2_set_safe(NULL);
    if (om_v1_dropped() && !s_draw_full_told) {                          /* M4: a full command list is a named error */
        char msg[OM_TOAST_MSG];
        om_msg_rc(msg, sizeof msg, "UI: VDP1 COMMAND LIST FULL", "", OM_E_FULL);
        status_auto(msg);
        s_draw_full_told = 1;
    }
    if (om_v1_count() > s_draw_count_max) s_draw_count_max = om_v1_count();
    step_motion();
    g_frame++;
    {
        uint32_t all = us_since(pm), ras = om_ut_take_frame_us();
        g_phase_us[PH_RASTER] += ras;
        g_phase_us[PH_DRAW] += all > ras ? all - ras : 0;
    }
    {   /* the frame's CPU cost before slSynch, worst over the last second (fake build diagnostics, report) */
        uint32_t us = om_ut_frc_us((uint16_t)(om_ut_frc() - t0));
        if (us > s_frame_us_worst) s_frame_us_worst = us;
        if (g_frame % 60u == 0) { s_frame_us_shown = s_frame_us_worst; s_frame_us_worst = 0; }
    }
}

#ifdef OMSAT_FAKECARD
#endif


static int8_t g_boot_online = -1;              /* the boot's Online start (onboot.h), read once: -1 not yet */
static char s_boot_ini[OM_INI_MAX];                /* ONLINE.INI as om_folders_boot_back read it */
static uint32_t s_boot_ini_n;
static uint8_t s_boot_ini_have;
OM_COLD int om_folders_boot_back(void)
{
    int clr;
    s_boot_ini_have = !om_sd_read_all("/aether/ONLINE.INI", s_boot_ini, sizeof s_boot_ini, &s_boot_ini_n);
    return om_onboot(s_boot_ini, s_boot_ini_n, s_boot_ini_have, 0, &clr) == OM_OB_BACK;
}
static OM_COLD void boot_online_read(void)
{ /* DEBUG.INI, and ONLINE.INI's ret=1 cleared (PR #14 review: the DEBUG.INI read must add no boot time): read in the loading screen's
     * first idle frame (boot_idle), inside its 4.0 s minimum; a boot already past it reads them after (one stat more
     * than before DEBUG.INI) */
    uint32_t n;
    int clear;
    om_online_keep.debug = (uint8_t)(om_sd_size("/aether/DEBUG.INI", &n) == 0);   /* online at once, debug */
    if (!DRIVE_CAN(OM_DRV_READS)) {             /* its games come from the helper, and a room's game ends in a
                                                            * cold boot here: online, and on our room if there is one */
        g_boot_online = OM_OB_BACK;
        return;
    }
    /* the user's choice */
    g_boot_online = (int8_t)om_onboot(s_boot_ini, s_boot_ini_n, s_boot_ini_have, om_online_keep.debug, &clear);
    if (clear) {
        s_boot_ini[25] = '0';
        om_sd_replace("/aether/ONLINE.INI", s_boot_ini, s_boot_ini_n);
    }
}

static void art_idle(void);
static void boot_idle(void)
{
    if (g_boot_online < 0) boot_online_read();
    else art_idle();
}

static void art_idle(void)
{
    uint16_t n;
    const om_item *it = om_browse_items(&g_list, &n);
    om_art_tick(g_view_card, g_view_tree, om_browse_selected(&g_list));
    om_art_prefetch(g_view_card, g_view_tree, it, n, g_list.cur);
}

static uint8_t g_setup_done;
static int setup_abort(void) { return om_pad_peek() != 0; }
extern uint8_t g_om_trip;                  /* main.c: the in-game reset left a cheat trip's mark (sd.h) */
static OM_COLD void check_setup(om_card *c, const om_card_bufs *bufs)
{
    om_pop_setup_req q;
    char msg[OM_POP_TRIP_MSG];
    int rc;
    sd_quiet();
    om_loading_preload_drop();
    om_art_invalidate();                                   /* the trip's IP read may open an image (two-files rule) */
    msg[0] = msg[OM_POP_TRIP_LINE] = 0;
    q.arena = (uint8_t *)bufs->work; q.arena_cap = (uint32_t)sizeof *bufs->work;
    q.games = om_discset_games(&c->lib); q.loader = g_prefs.set.loader;
    q.trip = g_om_trip; q.trip_msg = msg; q.lib = &c->lib; q.db = c->db_rc ? NULL : &c->db;
    q.recent = g_prefs.recent.n ? g_prefs.recent.idx[0] : 0xFFFFu;   /* 0.2: the last game launched (RECENT.TXT) */
    rc = om_pop_setup(&q, setup_abort);
    g_setup_done = rc != OM_POP_E_ABORT;
    if (g_setup_done) g_om_trip = 0;                       /* handled once (a stopped load tries again) */
    if (msg[0]) om_folders_status(msg);
    if (msg[OM_POP_TRIP_LINE]) strcpy(g_status_next, msg + OM_POP_TRIP_LINE);   /* the reason, next */
    om_art_invalidate();                                   /* the art job re-requests its stage (popup agent) */
}

/* Settings and the Filter. Controls' binding takes this frame's fresh press of a mappable button (never a held
 * repeat), waits 5 s counted in vblanks, and names the action a clash moved */
static OM_COLD int settings_key(uint16_t k, Uint16 p)
{
    uint8_t bind0 = g_overlay.bind;
    int f = om_overlay_key(&g_overlay, (uint16_t)(k | om_overlay_bind_btn(&g_overlay, p, om_pad_repeated(), k_button_mask)),
                           &g_prefs.set);
    if (g_overlay.bind) f |= om_overlay_bind_tick(&g_overlay, bind0, om_v2_vblanks(), &s_bind_vblank, g_fps == 5000u);
    if (f & OM_OV_MOVED) {
        char m[24], *o = m;
        const char *l = om_act_label(g_overlay.moved);
        while (*l) *o++ = *l++;
        strcpy(o, " moved to ?");
        o[10] = om_act_letter(g_overlay.moved);
        om_folders_status(m);
    }
    return f;
}

static void online_sfx(uint32_t f)
{
    if (f & OM_ON_F_BACK) om_sfx(OM_SFX_BACK);
    else if (f & OM_ON_F_OK) om_sfx(OM_SFX_SELECT);
    else if (f & OM_ON_F_MOVE) om_sfx(OM_SFX_SCROLL);
}

/* Online's "Disconnect to play this?" answered (run_launch asked it): A hung up, the launch goes on; B, nothing */
static OM_COLD void resume_pending_launch(om_card *c, const om_tree *t, const om_card_bufs *bufs, uint32_t of)
{
    om_load_game *g = s_pending_launch;
    if (!g || (of & OM_ON_F_SCREEN)) return;
    s_pending_launch = 0;
    if (of & OM_ON_F_ON) om_audio_event(OM_AEV_MUSIC_RESUME);   /* B: still online; the music faded at the launch */
    else { run_launch(c, t, bufs, g); idle_rearm(); }
}

/* A room's game launches (OM_ON_F_GO): ONLINE.INI's ret=1 (byte 25), its other choices kept, so the boot
 * after the game goes online at once and opens on the room (om_folders_run, OM_ON_KEY_BACK). */
static OM_COLD void write_online_return(void)
{
    char t[OM_INI_MAX];
    uint32_t n;
    om_onini i;
    om_onini_defaults(&i);
    if (!om_sd_read_all(OM_INI_PATH, t, sizeof t, &n)) om_onini_parse(&i, t, n);
    i.ret = 1;
    om_sd_replace(OM_INI_PATH, t, om_onini_compose(&i, t));
}

static OM_COLD void open_online(const om_card_bufs *bufs, uint16_t key)
{
    int rc;
    om_art_invalidate();                                   /* no art file open while the disc image is read */
    om_loading_preload_drop();                             /* the work area is the directory's */
    if ((rc = om_online_open((uint8_t *)bufs->work)) != 0) {
        char msg[OM_TOAST_MSG];
        om_msg_rc(msg, sizeof msg, "Aether Online: ", rc == OM_POP_E_NONE ? "no ONLINE.BIN" :
                  rc == OM_POP_E_BUILD ? "ONLINE.BIN is another build's" : "could not start", rc);
        om_folders_status(msg);
        om_sfx(OM_SFX_ERROR);
        return;
    }
    online_sfx(om_online_press(key, 0));
}

void om_folders_run(om_card *c, om_tree *t, Uint8 area, const om_card_bufs *bufs)
{
    uint16_t held_n = 0;
    g_fps = om_tv_is_pal() ? 5000u : 5994u;
    alloc_textures();
    load_lists(c, t);
    {
        char fwmsg[OM_TOAST_MSG];
        om_fw_decide(g_prefs.set.fw_check, fwmsg, sizeof fwmsg);
        if (fwmsg[0]) { if (g_status[0]) strcpy(g_status_next, fwmsg); else om_folders_status(fwmsg); }
        /* launched from another menu (menuimg.h): the saves note, once (img_note=on), and not on the quick return to
         * a room (the call is held: no blocking screen there). Which image this is was found by the start's own read
         * of it (popup.c): no card command here */
        settle_saves_mode(!om_card_return);
        om_img_note_run(&g_prefs.set.img_note, om_card_return, om_pop_image_alt(), om_sd_exists, om_img_note, save_settings);
        if (om_card_old_folder) {                                  /* the Aether rename's banner (satfs.h) */
            if (!g_status[0]) om_folders_status(OM_OLD_FOLDER_MSG);
            else if (!g_status_next[0]) strcpy(g_status_next, OM_OLD_FOLDER_MSG);
        }
    }
    pad_map_changed();                                             /* SETTINGS.INI's button map */
    /* Sounds off honoured by buffered presses */
    om_audio_settings(g_prefs.set.music && DRIVE_CAN(OM_DRV_READS), g_prefs.set.music_vol, g_prefs.set.sfx);
    apply_sort_filter(c);
    if (g_prefs.set.reselect && g_prefs.recent.n)          /* the last-played game, in its folder (before the */
        /* first art read); hidden or gone: the top, no message (M3.5 7) */
        om_browse_reveal(&g_list, g_prefs.recent.idx[0]);
    om_toast_init(&g_toast, g_prefs.set.anim, om_anim_frames(150, g_prefs.set.anim, 0, g_fps));
    om_info_reset();
    om_text_clear();                                               /* NBG0 is left to fatal screens from here */
    list_changed(0);
    om_tween_jump(&s_list_x, 0); om_tween_jump(&s_list_fade, 256);
    OM_EXC_INSTALL();                               /* an exception names itself on screen (hang.h) */
    slIntFunction(OM_HANG_VBL);                     /* om_audio_vblank (om_v2_vblank, the music's fades), then the hang
                                                     * watchdog (hang.h) */
    g_view_card = c;
    g_view_tree = t;
    om_istl_set_idle(boot_idle);                                   /* the Online start's reads, then the art */
    om_istl_ready(g_prefs.set.anim);                                  /* the interstitial hands over */
    om_istl_set_idle(0);
    if (g_boot_online < 0) boot_online_read(); /* no idle frame: the boot was past the minimum */
    if (g_boot_online != OM_OB_NONE)
        open_online(bufs, g_boot_online == OM_OB_BACK ? OM_ON_KEY_BACK : OM_ON_KEY_AUTO);
    om_boot_step_begin(OM_BT_RASTER);                              /* step 6: this loop's first frame, shown */
    om_v2_hwstat_reset(); /* the diag screen's NBG2/VDP1 counters: the menu's */
    om_idle_init(&g_idle, om_idle_vblanks(g_prefs.set.saver_min, g_fps), om_v2_vblanks());
    for (;;) {
        time_mark pm = time_now();
        Uint16 p, held;
        OM_HANG(OM_HT_LOOP);
        g_loop_frc = om_ut_frc();                                   /* the panel preload's deadline */
        g_loop_vblank = om_v2_vblanks();
        p = om_istl_take_press(om_pad_poll());                     /* + boot's presses; no launch unseen */
        held = om_pad_held();
        uint16_t a = om_remap_acts(&g_prefs.set.pad, p, k_button_mask);   /* this frame's mapped actions */
        const om_item *sel;
        if (g_reset_latch && !om_pad_soft_reset(held))
            g_reset_latch = 0;                                        /* released since a canceled launch */
        if (om_pad_soft_reset(held) && !g_reset_latch) {
            om_pop_abort();                                        /* a popup's working folder back to "/" */
            sd_quiet();                                            /* no SD file left open (music, an art job) */
            om_return_official();                                  /* review-final-m3 I1: om_audio_handoff first,
                                                                    * through fatal.h's silence hook (main.c) */
        }
        if ((om_online_flags() & OM_ON_F_ON) && (om_online_tick(g_frame) & OM_ON_F_GO)) {   /* the link's poll, every
                                                                    * frame; the room's game started: launch it */
            g_room_row = om_online_keep.idx;
            launch_selected(c, t, area, bufs);
        }
        if (om_online_keep.relist && !(om_online_flags() & OM_ON_F_PICK) && om_tree_build(t, &c->lib) == OM_OK) {
            om_online_keep.relist = 0;
            om_info_reset();
            om_sortctx_build(&g_sort, &c->lib, c->db_rc ? NULL : &c->db);
            list_init(c, t);
            list_changed(0);
        }
        {   /* a room's game is picked here (OM_ON_F_PICK): ONLINE.BIN's list of them (om_online_fill) */
            static uint8_t pick;
            uint32_t of = om_online_flags();
            if ((of & OM_ON_F_PICK) && !pick && om_browse_open_fill(&g_list, om_online_fill))
                list_changed(1);
            else if ((of & OM_ON_F_RESORT) && pick) { om_browse_refresh(&g_list); rows_invalidate(); g_content_serial++; }
            if (!(of & OM_ON_F_PICK) && pick && om_browse_close_fill(&g_list)) list_changed(-1);
            pick = (of & OM_ON_F_PICK) != 0;
        }
        {
            int ev = om_idle_step(&g_idle, om_v2_vblanks(), p != 0 || held != 0 || om_pop_active() ||
                                  (om_online_flags() & OM_ON_F_SCREEN));   /* no saver over a popup or Online */
            if (ev == OM_IDLE_START) saver_start(c, t);
            if (ev == OM_IDLE_WAKE) { saver_stop(c, t); om_pad_prime(); p = 0; a = 0; }
            if (g_idle.active) {
                om_audio_tick();
                om_rtc_tick(&g_clock);
                saver_frame();
                continue;
            }
        }
        held_n = (held & (PER_DGT_KU | PER_DGT_KD)) ? (uint16_t)(held_n + 1) : 0;
        g_scroll_held = held_n > OM_PAD_REPEAT_DELAY;                     /* a held direction shortens the glides */
        if (p)
            om_toast_input(&g_toast);                              /* an rc error stays until the next action */
        if (p && g_status_next[0]) {                               /* a queued status, after it */
            om_folders_status(g_status_next);
            g_status_next[0] = 0;
        }
        if (p || held) g_quiet_frames = 0;                             /* a press, or a held button */
        else if (g_quiet_frames < 255u) g_quiet_frames++;
        if (g_quiet_frames == 45u && !g_setup_done && g_overlay.kind == OM_OV_NONE && !g_panel_preload &&
            !om_pop_active())
            check_setup(c, bufs);                                    /* /aether/DIAG.TXT, after 0.75 s idle */
#ifdef OMSAT_FAKECARD                                              /* outside the if/else (18b review m3) */
        if (p && g_overlay.kind == OM_OV_GAME) g_panel_presses++;
#endif
        if (om_online_flags() & OM_ON_F_SCREEN) {                  /* an Aether Online screen takes every key */
            uint32_t of = om_online_press((Uint16)(om_remap_relabel(&g_prefs.set.pad, p, k_button_mask) & ~OM_ON_KEY_ROW),
                                          om_pad_repeated());
            online_sfx(of);
            if ((of & OM_ON_F_ISTL) && (!(s_online_was & OM_ON_F_ISTL) || (of & OM_ON_F_OK))) {   /* the connect screen
                                                                   * opens (Go online, Try again): once, not a frame */
                om_art_invalidate(); /* the interstitial's logo, blended again (the work */
                om_loading_preload_drop();                         /* area; BIGLOGO.BIN may be read from the disc) */
                om_istl_online_begin((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
            }
            s_online_was = of;
            if (!(of & OM_ON_F_SCREEN)) {                          /* back to the library */
                om_text_clear();                                   /* NBG0 (the fake build's HUD is redrawn) */
#ifdef OMSAT_FAKECARD
                g_diag_redraw = 1;
#endif
                om_pad_prime();
            }
            resume_pending_launch(c, t, bufs, of);                        /* a launch's question answered */
            if (of & OM_ON_F_CLASSIC) { /* the Lobby's Classic row: the Classic Online folder */
                if (g_list.tree->count[g_list.bucket[OM_BK_CLASSIC]] && om_browse_open_bucket(&g_list, OM_BK_CLASSIC))
                    list_changed(1);                               /* (bucket 0 = none: the root's count is never 0) */
                else om_folders_status("No classic NetLink games on this card");
            }
            pm = time_now();                                         /* a link request blocks by design: not charged */
        } else if (om_pop_active()) {
            Uint16 pk = om_remap_relabel(&g_prefs.set.pad, p, k_button_mask);   /* as Online's */
            uint32_t pf;
            OM_HANG(OM_HT_POPKEY);
            pf = om_pop_key(pk, om_pad_repeated());                /* every frame: it runs an operation a frame late */
            if (pf & OM_POP_SFX_ERR) om_sfx(OM_SFX_ERROR);
            else if (pf & OM_POP_SFX_BACK) om_sfx(OM_SFX_BACK);
            else if (pf & OM_POP_SFX_OK) om_sfx(OM_SFX_SELECT);
            else if (pf & OM_POP_SFX_MOVE) om_sfx(OM_SFX_SCROLL);
            if (pf & OM_POP_CLOSED) {                              /* B: back to the panel or Settings, at once */
                popup_closed(bufs, (pf & OM_POP_SAVED) != 0);
                om_pad_prime();
                if (pf & OM_POP_GO_ONLINE) open_online(bufs, OM_ON_KEY_ROW);   /* Aether Online popup: Connect */
                else if ((pf & OM_POP_GO_FOLDER) && om_browse_open_bucket(&g_list, OM_POP_FOLDER(pf)))
                    list_changed(1);                       /* ... or one of its folders */
            }
            pm = time_now();                                         /* an operation blocks by design: not charged */
        } else if (g_overlay.kind != OM_OV_NONE) {
            uint8_t kind = g_overlay.kind;
            om_overlay ov0 = g_overlay;                                 /* review-sound M5: a sound only for a change */
            om_settings st0 = g_prefs.set;
            om_pergame pg0 = g_game_opts;
            uint16_t k = overlay_keys(p, a);
            uint8_t n0 = g_panel.ch_notice;
            if (p & om_pad_repeated() & (PER_DGT_KU | PER_DGT_KD)) k |= OM_K_REP; /* held: the list stops at its ends */
            int f = kind == OM_OV_GAME ? om_overlay_key_game(&g_overlay, k, &g_game_opts) : settings_key(k, p);
            if (kind == OM_OV_GAME && !(f & OM_OV_CLOSED)) { panel_loader_text(); panel_disc_text(c); panel_reset_notice(n0); }
            if (g_overlay.kind == OM_OV_GAME) /* A arms once released (the opening press never launches) */
                om_overlay_game_held(&g_overlay, overlay_keys(held, om_remap_acts(&g_prefs.set.pad, held, k_button_mask)));
            if (f & OM_OV_CLOSED) f = panel_after_key(kind, f);
            if (f & (OM_OV_SAVEMGR | OM_OV_CHEATS)) {   /* saved, then handed off */
                int mode = (f & OM_OV_CHEATS) ? 2 : kind == OM_OV_GAME ? 3 : 4;
                open_popup(c, bufs, mode);
                f &= ~(OM_OV_SAVEMGR | OM_OV_CHEATS);
            }
            if (f & OM_OV_LAUNCH) {
                om_loading_preload_pause();                        /* its file closed first (the two-files rule),
                                                                     * same as a normal close before panel_save's write */
                g_panel_preload = 0;
                if (g_overlay.dirty) panel_save();
                g_picked_disc = g_disc_opts ? g_disc_opt[g_overlay.dsel] : 0xFFFFu;
                launch_selected(c, t, area, bufs);
                if (g_panel.aonline) {                               /* Aether Online hosts it now: the panel is done */
                    g_overlay.kind = OM_OV_NONE;
                    g_overlay_shown = kind;
                    om_tween_to(&g_overlay_slide, 0, glide_frames(150));
                }
                idle_rearm();                                      /* back from a launch (or a cancel) */
                pm = time_now();                                     /* a launch blocks by design: not charged */
                f &= ~OM_OV_LAUNCH;
            }
            if (f & OM_OV_ABOUT) {                                 /* Settings > About: its popup over Settings */
                open_popup(c, bufs, 5);                               /* B closes it back to Settings */
                f &= ~OM_OV_ABOUT;
            }
            if (f & OM_OV_THEME) apply_theme(g_overlay.theme);
            if (f & OM_OV_SAFE) {                                  /* the whole UI rescales, live */
                om_safe_set(&g_om_safe, g_prefs.set.overscan);
                om_logo_rebind();                                  /* the header logo's edges at its new place */
                style_update();                                    /* the panel colors over their new backdrop */
                g_redraw_panels = 1;
            }
            if (f & OM_OV_ANIM) om_toast_init(&g_toast, g_prefs.set.anim, om_anim_frames(150, g_prefs.set.anim, 0, g_fps));
            if (f & OM_OV_SOUND) om_audio_settings(g_prefs.set.music && DRIVE_CAN(OM_DRV_READS), g_prefs.set.music_vol, g_prefs.set.sfx);
            if (f & OM_OV_PAD) pad_map_changed();                  /* badges and hints, live */
            if (f & OM_OV_SAVER) idle_rearm();                     /* the new timeout, from now */
            if (f & (OM_OV_CLOSED | OM_OV_UNBIND)) om_sfx(OM_SFX_BACK);
            else if ((om_overlay_changed(&ov0, &g_overlay) || memcmp(&st0, &g_prefs.set, sizeof st0) || memcmp(&pg0, &g_game_opts, sizeof pg0)))
                om_sfx((a & ACT(OM_ACT_OK)) ? OM_SFX_SELECT : OM_SFX_SCROLL);
            if (f & OM_OV_CLOSED) {
                g_overlay_shown = kind;
                om_tween_to(&g_overlay_slide, 0, glide_frames(150));
                close_overlay(c, f, kind);
            }
        } else {
            uint32_t cur0 = g_list.cur;
            /* a fresh press wraps */
            if (p & PER_DGT_KU) om_browse_step(&g_list, -1, !(om_pad_repeated() & PER_DGT_KU));
            if (p & PER_DGT_KD) om_browse_step(&g_list, 1, !(om_pad_repeated() & PER_DGT_KD));
            if (a & ACT(OM_ACT_PGUP)) om_browse_page(&g_list, -1);   /* through the map */
            if (a & ACT(OM_ACT_PGDN)) om_browse_page(&g_list, 1);
            if (g_list.cur != cur0) om_sfx(held_n > OM_PAD_REPEAT_DELAY ? OM_SFX_SCROLL_HELD : OM_SFX_SCROLL);
            if ((a & ACT(OM_ACT_BACK)) && (om_online_flags() & OM_ON_F_PICK))   /* the picker: back to the room */
                online_sfx(om_online_press(PER_DGT_TB, 0));
            else if ((a & ACT(OM_ACT_BACK)) && om_browse_back(&g_list)) { list_changed(-1); om_sfx(OM_SFX_BACK); }
            if (a & ACT(OM_ACT_OK)) {
                int r = om_browse_enter(&g_list);
                if (r == 2 && (om_online_flags() & OM_ON_F_PICK)) {   /* the room's game: this one */
                    om_online_keep.idx = om_browse_selected(&g_list)->idx;
                    online_sfx(om_online_press(OM_ON_KEY_PICK, 0));
                } else if (r == 4) {                                   /* Change game: not everyone has it (ONLINE.BIN
                    om_sfx(OM_SFX_ERROR);                              * says who) */
                    om_online_keep.idx = om_browse_selected(&g_list)->idx;
                    om_online_press(OM_ON_KEY_PICK, 0);
                } else if (r == 2) {
                    /* The panel never blocks a launch it has nothing to show for: panel_open_selected
                     * returning 0 (no IP.BIN product number to key PERGAME.INI by) falls straight back to the old direct launch. */
                    if (!panel_open_selected(c, bufs)) {
                        launch_selected(c, t, area, bufs);
                        idle_rearm();                                  /* back from a launch (or a cancel) */
                        pm = time_now();                                 /* a launch blocks by design: not charged */
                    }
                }
                else if (r == 3) {                                     /* the Aether Online row: its popup */
                    if (open_popup(c, bufs, 6)) om_sfx(OM_SFX_SELECT);
                    else open_online(bufs, OM_ON_KEY_ROW);              /* it could not open: connect */
                }
                else if (r) { list_changed(1); om_sfx(OM_SFX_SELECT); }
            }
            if (a & ACT(OM_ACT_FAV)) toggle_fav(c);
            if (a & ACT(OM_ACT_SORT)) {                                 /* spec §7.5: Y = sort (remappable) */
                char msg[OM_TOAST_MSG];
                g_prefs.set.sort = (uint8_t)((g_prefs.set.sort + 1u) % OM_SORT_COUNT);
                om_sfx(OM_SFX_SORT);
                apply_sort_filter(c);
                strcpy(msg, "SORT: ");
                strcat(msg, om_sort_name(g_prefs.set.sort));
                om_folders_status(msg);
                save_settings();
                list_changed(0);
            }
            if (a & ACT(OM_ACT_FILTER)) {                               /* spec §7.5: Z = filter (remappable) */
                om_overlay_open(&g_overlay, OM_OV_FILTER, 0, 0, genre_rank_of(c), g_sort.ngenre);
                om_sfx(OM_SFX_SORT);
                g_overlay_shown = OM_OV_FILTER;
                om_tween_to(&g_overlay_slide, 256, glide_frames(150));
            }
            /* Checked ahead of the plain Start/settings branch below so a fresh Start does not ALSO open
             * Settings the same frame */
            if ((held & (PER_DGT_TL | PER_DGT_TR)) == (PER_DGT_TL | PER_DGT_TR) && (p & PER_DGT_ST)) {
                om_art_invalidate();   /* as before: any art job canceled, its fd closed */
                om_loading_preload_drop();   /* diag borrows the arena a panel's early read is in */
                /* the screen is DIAG.BIN's (menu/pop/pdiag.c): loaded first (its reads refill the music),
                 * into OM_LW_LBG (the art job re-requests its stage after, as check_setup's; the next popup reads POPUP.BIN again) */
                char dwhy[40];
                int drc = om_pop_diag_ready((uint8_t *)bufs->work, dwhy, sizeof dwhy);
                sd_quiet();
                if (!drc) drc = om_pop_diag(area, bufs->work, (uint32_t)sizeof *bufs->work);
                om_art_invalidate();
                if (drc) {             /* no DIAG.BIN, another build's, or unreadable: named, the menu goes on */
                    char msg[OM_TOAST_MSG];
                    om_msg_rc(msg, sizeof msg, "Diagnostics: ", dwhy[0] ? dwhy : "DIAG.BIN changed", drc);
                    om_folders_status(msg);
                }
                om_pad_prime();            /* the dismiss press is not a fresh press next frame (pad.h:9-11) */
                om_text_clear();           /* diag used the whole NBG0 grid; row 27's fake-HUD label is stale */
#ifdef OMSAT_FAKECARD
                g_diag_redraw = 1;          /* same resync the loading screen uses (g_diag_redraw's own comment) */
#endif
                g_frames_restart = 1;          /* diag's own slSynch calls must not be charged as missed frames */
                memset(g_phase_us, 0, sizeof g_phase_us);
                idle_rearm();              /* the time on that screen was not idle time */
            } else if (p & PER_DGT_ST) {                                 /* spec §7.5: Start = settings */
                int ti = om_themes_find(g_prefs.set.theme);
                settle_saves_mode(1);
                om_overlay_open(&g_overlay, OM_OV_SETTINGS, ti < 0 ? 0 : (uint16_t)ti, om_themes_count(), -1, 0);
                om_sfx(OM_SFX_SELECT);
                g_overlay_shown = OM_OV_SETTINGS;
                om_tween_to(&g_overlay_slide, 256, glide_frames(150));
            }
        }
        follow_cursor();
        if (om_rtc_tick(&g_clock))
            clock_status();
        sel = om_browse_selected(&g_list);
        {   /* input = the whole block above minus the theme and save time it contains */
            uint32_t all = us_since(pm), sub = g_phase_us[PH_THEME] + g_phase_us[PH_SAVE];
            g_phase_us[PH_INPUT] += all > sub ? all - sub : 0;
            pm = time_now();
        }
        phase_add(PH_INFO, pm);
        pm = time_now();
        {
            static char last[41];
            if (!stage_busy()) {                                      /* the panel / list own the stage */
                uint16_t pn;
                const om_item *pit = om_browse_items(&g_list, &pn);
                if (!sel || sel->kind != OM_IT_GAME || sel->idx != g_panel_idx)
                    om_loading_preload_lw_drop();   /* off the panel's game: the stage is the art's */
                om_art_tick(c, t, sel);
                if (!om_loading_preload_lw_held())                 /* no prefetch over the LW bytes */
                    om_art_prefetch(c, t, pit, pn, g_list.cur);       /* idle frames only (art.c decides) */
            } else if (!DRIVE_CAN(OM_DRV_READS) && g_overlay.kind == OM_OV_GAME && !om_pop_active())
                om_art_tick(c, t, sel); /* the panel reads no file here: its cover may still come */
            if (om_istl_menu_visible())                            /* the first fade-in starts as */
                /* the list appears; idempotent */
                om_audio_menu_start(g_prefs.set.music, g_prefs.set.music_vol, g_prefs.set.sfx);
            OM_HANG(OM_HT_AUDIO);
            om_audio_tick();                                       /* the music's 2 KB refills */
            if (strcmp(last, om_art_message())) {
                /* an art error clears once art loads again, but only while the status line
                 * still shows that art message -- a FAVS/RECENT/launch message stays as the last event. */
                if (om_art_message()[0])
                    status_auto(om_art_message());
                else if (!strcmp(g_status, last))
                    status_auto("");
                strcpy(last, om_art_message());
            }
        }
        phase_add(PH_ART, pm);
#ifdef OMSAT_FAKECARD
        if (om_boot_diag()) {
            static const char *shown;
            static const char hexd[] = "0123456789ABCDEF";
            char h[30];
            uint32_t L = g_frame, V = om_v2_vblanks(), R = om_ut_worst_us(), i;
            if (g_diag_redraw) {                                    /* the loading screen used rows 25-27 */
                g_diag_redraw = 0;
                shown = 0;
            }
            if (shown != om_fakepad_label()) {
                shown = om_fakepad_label();
                om_text_put(0, 27, shown, 15);
            }
            h[0] = 'L';
            for (i = 0; i < 4; i++) h[1 + i] = hexd[(L >> (12 - 4 * i)) & 15];
            h[5] = ' '; h[6] = 'V';
            for (i = 0; i < 4; i++) h[7 + i] = hexd[(V >> (12 - 4 * i)) & 15];
            h[11] = ' '; h[12] = 'C';
            om_itoa(h + 13, (int)(s_frame_us_shown > 99999u ? 99999u : s_frame_us_shown));
            om_text_put(15, 27, h, 19);
            h[0] = 'R';
            om_itoa(h + 1, (int)(R > 99999u ? 99999u : R));
            om_text_put(34, 27, h, 6);
            {   /* row 26: missed frames per phase; row 25: worst iteration per phase in 0.1 ms */
                static const char tag[PH_COUNT] = { 'I', 'T', 'S', 'N', 'A', 'R', 'D' };
                for (i = 0; i < PH_COUNT; i++) {
                    h[0] = tag[i];
                    om_itoa(h + 1, (int)(s_phase_missed[i] > 999u ? 999u : s_phase_missed[i]));
                    om_text_put((int)(5 * i), 26, h, 5);
                    h[0] = (char)(tag[i] + 32);
                    om_itoa(h + 1, (int)(s_phase_max[i] / 100u > 999u ? 999u : s_phase_max[i] / 100u));
                    om_text_put((int)(5 * i), 25, h, 5);
                }
            }
        }
#endif
        OM_HANG(OM_HT_SYNCH);
        show_frame(c, t);
        om_boot_step_end(OM_BT_RASTER);
    }
}
