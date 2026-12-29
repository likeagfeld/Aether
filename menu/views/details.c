/* menu/views/details.c -- the header, the breadcrumb, the details card and the cover. BSD-3-Clause. */
#include <string.h>
#include "details.h"
#include "anim.h"
#include "art.h"
#include "browse.h"
#include "card.h"
#include "clock.h"
#include "frame.h"
#include "gamedata.h"
#include "gameid.h"
#include "gamesdb.h"
#include "hdrmark.h"
#include "info.h"
#include "interstitial.h"
#include "layout.h"
#include "libidx.h"
#include "loading.h"
#include "logo.h"
#include "marquee.h"
#include "menuimg.h"
#include "omlayout.h"
#include "online.h"
#include "safearea.h"
#include "slotpick.h"
#include "style.h"
#include "sysid.h"
#include "tree.h"
#include "uifont.h"
#include "uiline.h"
#include "uitext.h"
#include "uiview.h"
#include "v1.h"
#include "vdp2theme.h"
#include "viewstate.h"

static om_ut2 s_crumb_tex, s_title_tex, s_meta_tex;
static om_ut s_wordmark, s_wordmark_online, s_clock_tex, s_count_tex, s_no_art_tex;
static om_tween s_cover_rise;
static uint32_t s_marquee_title, s_marquee_meta, s_marquee_crumb;
static uint32_t s_art_shown = 0xFFFFFFFFu;
static char s_title_shown[160], s_meta_shown[200], s_crumb_shown[200];

void draw_header(void)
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
    int32_t off = per && t->w == t->full_w ? om_marquee_off(*timer, t->full_w, om_box_w(box), g_fps_x100) : 0;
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

void prepare_crumb(void)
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

void draw_crumb(void)
{
    uint16_t bg = (uint16_t)(om_v2_bg_at(60, OM_CRUMB_MID) | 0x8000u);
    if (!g_content_in)
        return;
    om_ut_colors(om_ut2_front(&s_crumb_tex), g_style.dim, bg, g_content_in);
    draw_box_text(&s_crumb_tex, &s_marquee_crumb, OM_B_CRUMB_PATH, baseline(OM_CRUMB_MID, OM_FACE_SMALL), 0,
                  Z_CRUMBCLIP, Z_CRUMB);
    om_ut_colors(&s_count_tex, g_style.faint, (uint16_t)(om_v2_bg_at(160, OM_CRUMB_MID) | 0x8000u), g_content_in);
    om_ut_draw_box(&s_count_tex, OM_BX(CRUMB_COUNT)->x0, OM_BX(CRUMB_COUNT)->x1,
                   baseline(OM_CRUMB_MID, OM_FACE_SMALL), 1, 0, 0, 0, 0, Z_COUNT);
}

static char s_details_title[160], s_details_meta[200];
static int s_title_wraps;
static uint8_t s_meta_is_pad_note;   /* meta is the pad-compat note, in g_style.acc2 (theme text_hi), not g_style.dim */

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

void prepare_details(const om_card *c, const om_tree *t)
{
    static uint32_t key = 1;
    if (key != selection_key()) {
        key = selection_key();
        prepare_details_build(c, t, om_browse_selected(&g_list));
    }
    set_marquee_text(&s_title_tex, &s_marquee_title, s_title_shown, sizeof s_title_shown, OM_FACE_TITLE,
                     s_details_title, OM_B_DET_TITLE, marquee_on(1));
    set_marquee_text(&s_meta_tex, &s_marquee_meta, s_meta_shown, sizeof s_meta_shown,
                     s_title_wraps ? OM_FACE_TITLE : OM_FACE_SMALL, s_details_meta, OM_B_DET_META, marquee_on(1));
}

void draw_details(void)
{
    const om_item *it = om_browse_selected(&g_list);
    uint32_t jtex;
    int jw, jh, wrap = s_title_wraps, have_jp = it && it->kind == OM_IT_GAME && om_art_jp(&jtex, &jw, &jh);
    if (!g_content_in)
        return;
    om_ut_colors(om_ut2_front(&s_title_tex), g_style.txt, g_style.det_eff, g_content_in);
    /* the pad-compat note in the theme's text_hi (g_style.acc2), over wrap/dim */
    om_ut_colors(om_ut2_front(&s_meta_tex), s_meta_is_pad_note ? g_style.acc2 : wrap ? g_style.txt : g_style.dim,
                 g_style.det_eff, g_content_in);
    if (have_jp && g_content_in < 256)
        ;                                                          /* a JP title is a bitmap: shown once faded in */
    else if (have_jp)                                              /* JP titles keep their bitmap */
        om_v1_sprite(OM_BX(DET_TITLE)->x0, OM_BX(DET_TITLE)->y0 - 1, jtex, jw, jh, OM_VRAM_LUT, 0, Z_DTITLE);
    else
        draw_box_text(&s_title_tex, &s_marquee_title, OM_B_DET_TITLE, baseline(OM_DET_TITLE_MID, OM_FACE_TITLE), 0,
                      Z_DTCLIP, Z_DTITLE);
    draw_box_text(&s_meta_tex, &s_marquee_meta, OM_B_DET_META,
                  wrap ? baseline(OM_DET_META_MID, OM_FACE_TITLE) - 1 : baseline(OM_DET_META_MID, OM_FACE_SMALL), 0,
                  Z_DMCLIP, Z_DMETA);
}

int placeholder_square(const om_card *c)
{
    const om_item *it = om_browse_selected(&g_list);
    om_lib_entry e;
    om_game g;
    if (!it || it->kind != OM_IT_GAME)
        return 0;
    return om_primary_area(&e, game_lookup(c, it->idx, &e, &g) ? &g : NULL, om_info_find(it->idx)) == 'J';
}

void cover_box(const om_card *c, const om_box **b, int *tall, int *ph)
{
    uint32_t tex;
    int w, h, t;
    *ph = !om_art_hero(&tex, &w, &h, &t);
    *tall = *ph ? !placeholder_square(c) : t;
    *b = *tall ? OM_BX(COVER_TALL) : OM_BX(COVER_SQ);
}

void draw_cover(const om_card *c, int32_t vis, int ov_on, int ov_dx)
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
        om_ut_draw_base(&s_no_art_tex, (b->x0 + b->x1 + 1 - s_no_art_tex.w) / 2, (b->y0 + b->y1) / 2 + 4 + rise, pm,
                        Z_NOART);
    } else
        om_v1_scaled(b->x0, b->y0 + rise, b->x1, b->y1 + rise, tex, w, h, 0, OM_VRAM_GOUR + 8u * OM_G_COVER, pm,
                     Z_COVER);
    /* a soft shimmer sweeps the slot while art loads */
    if (!ov_on && om_art_loading() && g_prefs.set.anim != OM_ANIM_OFF) {
        int span = b->x1 - b->x0 + 1 + 24, x = b->x0 - 12 + (int)((g_frame * 2u) % (uint32_t)span);
        om_v1_clip(b->x0, b->y0 + rise, b->x1, b->y1 + rise, Z_SHIMCLIP);
        om_v1_quad(x, b->y0 + rise, x + 11, b->y1 + rise, 0xFFFF, 0, OM_V1_CLIP | OM_V1_HALF, Z_SHIMMER);
    }
}

OM_COLD void details_alloc(void)
{
    int small_h = om_uf_height(&om_face_small), title_h = om_uf_height(&om_face_title);
    icon_alloc(&s_wordmark, &om_icon_wordmark, om_icon_wordmark.w, om_icon_wordmark.h);
    icon_alloc(&s_wordmark_online, &om_icon_wordmark_online, om_icon_wordmark_online.w, om_icon_wordmark_online.h);
    texture_alloc(&s_clock_tex, 72, title_h);
    texture2_alloc(&s_crumb_tex, small_h);
    texture2_alloc(&s_title_tex, title_h);
    texture2_alloc(&s_meta_tex, title_h);
    texture_alloc(&s_count_tex, 56, small_h);
    texture_alloc(&s_no_art_tex, 40, small_h);
}

void cover_step(void) { om_tween_step(&s_cover_rise); }

/* new art: it fades up from dark and rises 4 px */
void cover_new_art(void)
{
    if (om_art_serial() == s_art_shown) return;
    s_art_shown = om_art_serial();
    om_tween_run(&s_cover_rise, g_prefs.set.anim == OM_ANIM_OFF ? 256 : 0, 256,
                 om_anim_frames(150, g_prefs.set.anim, 0, g_fps_x100));
}
