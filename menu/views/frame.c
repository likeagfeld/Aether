/* menu/views/frame.c -- one frame of the screen: textures, panels, the order things are drawn in. BSD-3-Clause. */
#include "frame.h"
#include "anim.h"
#include "art.h"
#include "card.h"
#include "details.h"
#include "fade.h"
#include "fatal.h"
#include "frametime.h"
#include "gamedata.h"
#include "interstitial.h"
#include "launchpanel.h"
#include "layout.h"
#include "listrows.h"
#include "loading.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "onabi.h"
#include "online.h"
#include "ovdraw.h"
#include "overlay.h"
#include "popup.h"
#include "safearea.h"
#include "screensaver.h"
#include "sgl.h"
#include "status.h"
#include "style.h"
#include "themes.h"
#include "tree.h"
#include "uifont.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"
#include "viewstate.h"

#define OM_RASTER_BUDGET_US 2500 /* rasterisation time a frame (the first is always allowed) */
#define OM_RASTER_BUDGET_OV_US 1000 /* while the overlay slides, its NBG2 cells come first */
static om_tween s_overlay_slide;
static uint8_t s_draw_full_told;
uint8_t g_redraw_panels;     /* the Safe area changed: NBG2 redraws every panel cell next frame */

uint16_t glide_frames(uint16_t ms) { return om_anim_frames(ms, g_prefs.set.anim, g_scroll_held, g_fps_x100); }

OM_COLD void overlay_slide_in(uint8_t kind)
{
    g_overlay_shown = kind;
    om_tween_to(&s_overlay_slide, 256, glide_frames(150));
}

OM_COLD void overlay_slide_out(uint8_t kind)
{
    g_overlay_shown = kind;
    om_tween_to(&s_overlay_slide, 0, glide_frames(150));
}

/* an absent panel (x1 < x0: om_v2_rect keeps its index) */
static const om_box k_no_box = { 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0 };

void draw_panels(const om_card *c, int ov_on)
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

/* LOADBG.BIN is read after the menu's drawing; a 2 KB step starts only if it ends by this */
#define PRELOAD_END_US   12500

void fade_draw(void *ctx)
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

#define PANEL_QUIET    15u              /* after a press the panel runs at full rate for 15 iterations (the cursor) */

void texture_alloc(om_ut *t, int cap, int h)
{
    int rc = om_ut_alloc(t, cap, h);
    if (rc)
        om_fatal("UI: VDP1 VRAM POOL FULL (uitext)", rc);
}

/* one that is rewritten while it is on screen: double-buffered */
OM_COLD void texture2_alloc(om_ut2 *t, int h)
{
    if (om_ut2_alloc(t, 504, h))
        om_fatal("UI: VDP1 VRAM POOL FULL (uitext)", OM_E_FULL);
}

OM_COLD void icon_alloc(om_ut *t, const om_icon *icon, int w, int h)
{
    texture_alloc(t, w, h);
    om_ut_icon(t, icon);
}

OM_COLD void alloc_textures(void)
{
    om_ut_reset_pool();
    rows_alloc();
    details_alloc();
    footer_alloc();
    om_ovdraw_alloc(texture_alloc);
    om_loading_alloc(texture_alloc);
    om_art_cache_claim();                                          /* the pool's unused top -> cover slot C2 */
    om_ut_budget_us(1 << 30);                                      /* boot: no frame to protect yet */
    om_ovdraw_prewarm();
}

void show_frame(const om_card *c, const om_tree *t)
{
    draw_frame(c, t);
    om_fade_veil(VEIL_MASK, g_veil[0], g_veil[1], g_veil[2]); /* the main loop's frames only: a fade owns its own */
    if (g_panel_preload) {                                         /* after the drawing, as fade_draw */
        if (g_overlay.kind == OM_OV_GAME && g_quiet_frames >= PANEL_QUIET && !om_tween_active(&s_overlay_slide))
            om_loading_preload_tick_vb(g_loop_frc, g_loop_vblank, panel_read_vbl());   /* drops frames */
        else
            om_loading_preload_tick(g_loop_frc, PRELOAD_END_US);
    }
    slSynch();
    om_v1_synched();
    phases_close();
}

/* how far the start-up's fade-in and an overlay's veil (opening 0..256) are */
static void fade_levels(uint32_t opening)
{
    uint16_t wordmark = g_wordmark_in, content = g_content_in;
    uint32_t dim = 256u - opening * (256u - OV_DIM) / 256u;
    om_istl_menu_tick();
    g_wordmark_in = (uint16_t)(om_istl_in(OM_ISTL_WORDMARK) * dim >> 8);
    g_content_in_full = om_istl_in(OM_ISTL_CONTENT);
    g_content_in = (uint16_t)(g_content_in_full * dim >> 8);
    if (opening != g_veil_opening) veil_update(opening);
    if (g_wordmark_in != wordmark) hair_update(g_wordmark_in);
    if (g_content_in != content) bar_update(g_content_in);
}

/* text is rasterised here, by priority within the frame's time budget; the drawing after it rasterises nothing */
static void prepare_texts(const om_card *c, const om_tree *t)
{
    om_ut_budget_us(om_tween_active(&s_overlay_slide) ? OM_RASTER_BUDGET_OV_US : OM_RASTER_BUDGET_US);
    prepare_toast();
    prepare_selected(c, 0);
    if (!g_scroll_held)
        prepare_details(c, t);
    prepare_rows(c, 0);
    prepare_crumb();
    if (g_scroll_held)                                             /* fast scrolling: the rows first, details after */
        prepare_details(c, t);
    prepare_selected(c, 1);                                        /* the marquee texture, during the hold */
    prepare_rows(c, 1);                                            /* prefetch, idle time only */
}

/* what lies over the list: Aether Online, a popup, or the settings, filter or Launch Options overlay */
static void draw_over_list(const om_card *c, int overlay_on, uint16_t opening, int overlay_dx)
{
    uint32_t marquee_fps = g_prefs.set.anim == OM_ANIM_OFF ? 0u : g_fps_x100;
    uint32_t online = om_online_flags();
    if ((online & OM_ON_F_CHIP) && !om_pop_active() && !g_idle.active)
        om_online_draw(&g_style, 256, g_frame, marquee_fps);
    if (online & OM_ON_F_SCREEN)
        om_online_draw(&g_style, 256, g_frame, marquee_fps);
    else if (om_pop_active())
        om_pop_draw(256, g_frame);
    else if (overlay_on)
        om_ovdraw(&g_overlay, g_overlay.kind != OM_OV_NONE ? g_overlay.kind : g_overlay_shown, &g_prefs.set,
                  om_themes_name(g_overlay.theme), genre_name_at(c, g_overlay.genre), &g_panel, overlay_dx,
                  opening, g_frame, g_fps_x100, marquee_on(0) ? 2 : marquee_on(1));
}

/* the way back to a room: the return's picture stays until the link has the room, or has lost the call. 1: this frame is its */
static int still_frame(const om_card *c, const om_tree *t)
{
    if (!om_istl_stands()) return 0;
    if (!(om_online_flags() & OM_ON_F_HOLD)) {                     /* one frame without it: Online's textures take its memory */
        om_istl_still_over();
        om_v1_begin();
        g_frame++;
        return 1;
    }
    fade_levels(0);
    prepare_texts(c, t);                                           /* the list's, for when it is seen */
    om_v1_begin();
    om_istl_still_draw(om_online_badge());
    g_frame++;
    (void)om_ut_take_frame_us();
    return 1;
}

void draw_frame(const om_card *c, const om_tree *t)
{
    time_mark began = time_now();
    int32_t slide = om_tween_value(&s_overlay_slide);              /* 0 closed .. 256 open */
    uint16_t opening = (uint16_t)(slide < 0 ? 0 : slide > 256 ? 256 : slide);
    int overlay_on = g_overlay.kind != OM_OV_NONE || slide > 0;
    int overlay_dx = (int)((256 - slide) * (OM_BX(OVERLAY)->x1 - OM_BX(OVERLAY)->x0 + 12) / 256);
    uint32_t raster_us;
    if (still_frame(c, t)) return;
    if (g_prefs.set.anim == OM_ANIM_OFF)
        overlay_dx = 0;
    cover_new_art();
    om_v1_set_safe(&g_om_safe);                                    /* fade_levels samples too */
    om_v2_set_safe(&g_om_safe);
    fade_levels(opening);
    toast_offer();
    prepare_texts(c, t);
    om_v1_begin();
    draw_footer();                                                 /* first, so never dropped */
    draw_panels(c, overlay_on);
    draw_header();
    draw_crumb();
    icon_colors();
    draw_list();
    draw_details();
    draw_cover(c, 256 - slide, overlay_on, overlay_dx);
    draw_over_list(c, overlay_on, (uint16_t)(slide < 0 ? 0 : slide), overlay_dx);
    om_v1_set_safe(NULL);
    om_v2_set_safe(NULL);
    if (om_v1_dropped() && !s_draw_full_told) {                    /* a full command list is a named error */
        char msg[OM_TOAST_MSG];
        om_msg_rc(msg, sizeof msg, "UI: VDP1 COMMAND LIST FULL", "", OM_E_FULL);
        status_auto(msg);
        s_draw_full_told = 1;
    }
    rows_step();
    cover_step();
    om_tween_step(&s_overlay_slide);
    om_toast_tick(&g_toast);
    g_frame++;
    raster_us = om_ut_take_frame_us();
    g_phase_us[PH_RASTER] += raster_us;
    phase_add_rest(PH_DRAW, began, raster_us);
#ifdef OMSAT_FAKECARD
    frame_cost(us_since(began));
#endif
}
