/* menu/views/interstitial.c -- see interstitial.h: what shows when, from the boot animation's black to the menu.
 * BSD-3-Clause. */
#include "interstitial.h"
#include "anim.h"
#include "boottime.h"
#include "framepace.h"
#include "istlscene.h"
#include "layout.h"
#include "omlayout.h"
#include "onboot.h"
#include "pad.h"
#include "text.h"
#include "theme.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"
#include "vertag.h"
#include "yield.h"

/* V-blank counts (59.94 or 50 Hz alike: these are frames, not ms) */
#define FADE_IN_VBL   15u          /* 250 ms: logo + background up from the animation's black */

#define UI_AFTER_VBL   30u          /* the loading UI appears only if the start-up is still running ~0.5 s in */
#define UI_RAMP_VBL   12u
#define UI_MIN_NO_ANIM  OM_BOOT_UI_QUICK   /* anim=off: once shown, at least 0.4 s before the cut (no flash) */
#define READY_MAX_VBL 240u         /* om_istl_ready's own bound */
#define SLOW_MAX_VBL  600u

enum { ISTL_LOADING, ISTL_GLIDE, ISTL_OVER };
static int s_stage = ISTL_OVER;   /* before the menu; the menu's glide and fades; over (or never begun) */
static uint32_t s_last_vbl, s_glide_vbl, s_slow_steps;
static uint16_t s_last_frc;    /* the FRC when the last frame's slSynch returned (the pacer's clock) */
static om_fpace s_pacer;          /* the pacer's estimates (framepace.h) */
static int s_logo_ok, s_bg_dipped;
static uint8_t s_anim;
static uint16_t s_glide_frames, s_wordmark_frames, s_panels_frames, s_content_frames, s_wordmark_from;
static uint16_t s_wordmark_in = 256, s_panels_in = 256, s_content_in = 256;
static int32_t s_glide_q12 = OM_Q;
static Uint16 s_pad_held, s_presses[8];
static uint8_t s_press_out, s_press_in;

/* The theme is not known before SETTINGS.INI. */
static uint32_t s_bg_vbl;

static uint8_t s_bg_wait;
static void (*s_vblank_fn)(void) = om_v2_vblank;
static void (*s_idle_fn)(void);

#ifdef OMSAT_FAKECARD
#define GT_N 400u
uint32_t om_gt_n;
uint8_t om_gt_ph[GT_N];
uint16_t om_gt_gap[GT_N];
uint16_t om_gt_at[GT_N];       /* us from the last frame's slSynch return to this frame's start */
uint16_t om_gt_cost[GT_N];     /* us of this frame's build, its start to its slSynch call */
uint16_t om_gt_wait[GT_N];     /* us in its slSynch */
static uint8_t s_gt_phase;
void om_istl_gt_phase(int ph) { s_gt_phase = (uint8_t)ph; }
#endif

void om_istl_set_idle(void (*fn)(void)) { s_idle_fn = fn; }

static void poll_presses(void)
{   /* presses (new edges) during the interstitial go to the menu's first frames (om_istl_take_press) */
    Uint16 held = om_pad_held(), pressed = (Uint16)(held & ~s_pad_held);
    s_pad_held = held;
    if (pressed && (uint8_t)(s_press_in - s_press_out) < 8u)
        s_presses[s_press_in++ & 7u] = pressed;
}

static Uint16 s_ok_mask = PER_DGT_TA;

void om_istl_set_ok(Uint16 mask) { s_ok_mask = mask; }

Uint16 om_istl_take_press(Uint16 live)
{
    Uint16 press;
    if (s_stage == ISTL_OVER && s_press_out == s_press_in) return live;
    if (live && (uint8_t)(s_press_in - s_press_out) < 8u)
        s_presses[s_press_in++ & 7u] = live;
    if (s_press_out == s_press_in) return 0;
    press = s_presses[s_press_out & 7u];
    if ((press & s_ok_mask) && s_stage != ISTL_OVER) return 0;
    s_press_out++;
    return press;
}

static uint32_t ui_alpha(uint32_t now)
{
    uint32_t elapsed;
    if (!g_istl_ui_vbl) return 0;
    elapsed = now - g_istl_ui_vbl;
    return elapsed >= UI_RAMP_VBL ? 256u : elapsed * 21u + 4u;
}

static void picture_offset(int v)
{
    slColOffsetA((Sint16)v, (Sint16)v, (Sint16)v);
}

static void logo_offset(int v)
{
    slColOffsetB((Sint16)v, (Sint16)v, (Sint16)v);
}

static int bg_level(uint32_t now)
{   /* the background's offset A: -255 until its ramp starts, then up over FADE_IN_VBL V-blanks */
    uint32_t elapsed;
    if (!s_bg_vbl) return -255;
    elapsed = now - s_bg_vbl;
    return elapsed >= FADE_IN_VBL ? 0 : -255 + 17 * (int)elapsed;           /* 255 / 15 = 17 */
}

static void bg_fade_begin(uint32_t now)
{
    if (!s_bg_vbl) s_bg_vbl = now ? now : 1u;
}

static void offsets_clear(void)
{   /* every layer back on offset A and no offset (menu/ui/fade.c's fades use A) */
    picture_offset(0);
    logo_offset(0);
    slColOffsetOff(SPRON | NBG0ON | NBG1ON | NBG2ON | BACKON);
    slColOffsetAUse(SPRON | NBG1ON | BACKON);
}

/* One pre-menu frame (one slSynch). Its build time (here to the slSynch call) feeds the pacer's estimate. */
static void scene_frame(void)
{
    uint32_t now = om_v2_vblanks(), elapsed = now - g_istl_begin_vbl;
    uint16_t start_frc = om_ut_frc();
    if (s_stage != ISTL_LOADING) return;
#ifdef OMSAT_FAKECARD
    if (om_gt_n < GT_N) {
        om_gt_ph[om_gt_n] = s_gt_phase;
        om_gt_gap[om_gt_n] = (uint16_t)(now - s_last_vbl);
        om_gt_at[om_gt_n] = (uint16_t)om_ut_frc_us((uint16_t)(start_frc - s_last_frc));
    }
#endif
    poll_presses();
    if (!g_istl_ui_vbl && elapsed >= UI_AFTER_VBL) {
        g_istl_ui_vbl = now;
        om_boot_set_shown();
    }
    if (elapsed >= UI_AFTER_VBL && !s_bg_wait) bg_fade_begin(now);
    logo_offset(elapsed < FADE_IN_VBL ? -255 + 17 * (int)elapsed : 0);            /* the logo: up from black at once */
    if (!s_bg_wait || s_bg_vbl) picture_offset(bg_level(now));
    om_v1_begin();
    istl_draw_scene(now, ui_alpha(now), 256u, LOGO_X0, LOGO_Y0, LOGO_X1, LOGO_Y1);
    elapsed = om_ut_frc_us((uint16_t)(om_ut_frc() - start_frc));
    om_fpace_drawn(&s_pacer, elapsed);
#ifdef OMSAT_FAKECARD
    if (om_gt_n < GT_N) om_gt_cost[om_gt_n] = (uint16_t)elapsed;
    start_frc = om_ut_frc();
#endif
    slSynch();
    s_last_vbl = om_v2_vblanks();
    s_last_frc = om_ut_frc();
#ifdef OMSAT_FAKECARD
    if (om_gt_n < GT_N) om_gt_wait[om_gt_n++] = (uint16_t)om_ut_frc_us((uint16_t)(s_last_frc - start_frc));
#endif
}

static void frame_if_due(void)
{
    uint32_t since = om_ut_frc_us((uint16_t)(om_ut_frc() - s_last_frc));
    if (s_stage == ISTL_LOADING && om_fpace_due(&s_pacer, since, om_v2_vblanks() - s_last_vbl, om_tv_is_pal()
                                                ? OM_FPACE_PAL_US : OM_FPACE_NTSC_US))
        scene_frame();
}

void om_istl_status(void) { frame_if_due(); }

void om_istl_frame(void) { scene_frame(); }

static void boot_step_hook(int step, int ended)
{
    if (ended && step == OM_BT_BG) {                           /* the theme's background is in: bring it up */
        s_bg_wait = 0;
        bg_fade_begin(om_v2_vblanks());
    }
    frame_if_due();
#ifdef OMSAT_FAKECARD
    s_gt_phase = (uint8_t)(ended ? 0x10 + step : 1 + step);    /* steps 1..6 while open, 0x10+ after one ends */
#endif
    if (ended && s_slow_steps && step < OM_BT_RASTER) { /* fake build: hardware-like step times for captures */
        uint32_t until = om_v2_vblanks() + (s_slow_steps < SLOW_MAX_VBL ? s_slow_steps : SLOW_MAX_VBL);
        while ((int32_t)(om_v2_vblanks() - until) < 0 && s_stage == ISTL_LOADING)
            scene_frame();
    }
    /* no boot-timing overlay here; the diagnostics screen (diag.c, page 2) is its one display */
}

void om_istl_slow(uint32_t vblanks) { s_slow_steps = vblanks; }

int om_istl_begin(uint8_t *scratch, uint32_t len)
{
    int rc;
    s_stage = ISTL_LOADING;
    s_bg_dipped = 0;
    s_bg_vbl = 0;
    s_bg_wait = 0;
    s_press_out = s_press_in = 0;
    s_pad_held = om_pad_held();                                    /* a held skip button is not a press */
    slIntFunction(s_vblank_fn);                                   /* the V-blank counter, or the chain that calls it */
    rc = istl_logo_upload(scratch, len); /* over the built-in gradient (main.c, om_v2_bg_gradient) */
    s_logo_ok = rc == 0;
    istl_scene_begin();
    om_vertag_init();                                          /* already done by the boot animation, if it ran */
    picture_offset(-255);
    logo_offset(-255);
    slColOffsetOff(NBG0ON | NBG2ON);
    slColOffsetBUse(SPRON);
    slColOffsetAUse(NBG1ON | BACKON);
    slColOffsetOn(SPRON | NBG1ON | BACKON);
    slScrDisp(NBG0ON | NBG1ON | NBG2ON | NBG3OFF | RBG0OFF);   /* as om_v2_init */
    g_istl_begin_vbl = s_last_vbl = om_v2_vblanks();
    bg_fade_begin(g_istl_begin_vbl); /* the built-in gradient: up with the logo */
    om_boot_begin(boot_step_hook);
    scene_frame();
    return rc;
}

void om_istl_fade_in(void)
{
    uint32_t k;
    for (k = 0; k < FADE_IN_VBL + 4u; k++) {
        if (k >= 2u && om_v2_vblanks() - g_istl_begin_vbl >= FADE_IN_VBL) break;
        scene_frame();
    }
    scene_frame();                                                   /* the last ramp step's offsets, submitted */
    om_yield_fn = om_yield_draw_fn = frame_if_due; /* the loads from here to om_istl_ready draw frames */
}

void om_istl_abort(void)
{
    if (om_yield_fn == frame_if_due) om_yield_fn = 0;
    if (om_yield_draw_fn == frame_if_due) om_yield_draw_fn = 0;
    s_stage = ISTL_OVER;
    offsets_clear();
    om_v1_begin();
}

int om_istl_active(void) { return s_stage != ISTL_OVER; }

void om_istl_set_vblank_chain(void (*fn)(void)) { s_vblank_fn = fn ? fn : om_v2_vblank; }

int om_istl_menu_visible(void) { return s_stage == ISTL_OVER || (s_stage == ISTL_GLIDE && s_content_in > 0); }

void om_istl_bg_dip(int changes)
{
    int step;
    if (s_stage != ISTL_LOADING || !changes || !s_bg_vbl) return;
    s_bg_vbl = 0;
    s_bg_wait = 1;
    s_bg_dipped = 1;                                              /* om_istl_rebind re-blends the logo's edges */
    for (step = 1; step <= 8; step++) {                                 /* bounded: 8 frames */
        picture_offset(step == 8 ? -255 : -32 * step);
        scene_frame();
    }
}

void om_istl_rebind(uint8_t *scratch, uint32_t len)
{   /* after show_theme under a dip, the logo's edges are re-blended with the theme's own background */
    if (s_stage != ISTL_LOADING || !s_bg_dipped || !s_logo_ok) return;
    s_bg_dipped = 0;
    s_logo_ok = istl_logo_upload(scratch, len) == 0;
}

void om_istl_ready(uint8_t anim)
{
    uint32_t fps = om_tv_is_pal() ? 5000u : 5994u, limit = om_v2_vblanks() + READY_MAX_VBL + OM_BOOT_UI_NTSC;
    uint32_t hold = anim == OM_ANIM_OFF ? UI_MIN_NO_ANIM : istl_ui_min_vbl();
    if (s_stage != ISTL_LOADING) return;
    s_bg_wait = 0;
    bg_fade_begin(om_v2_vblanks());                                    /* step 3 has ended by now */
    g_istl_bar_full = 1;                                            /* M1: the bar reads full before the glide */
    /* final M3 round (user): the loading UI ALWAYS shows, */
    if (anim != OM_ANIM_OFF && !g_istl_ui_vbl && !g_istl_quick) {
        g_istl_ui_vbl = om_v2_vblanks(); /* even when the library loaded sooner; anim=off keeps */
        om_boot_set_shown();                                   /* the instant cut */
    }
#ifdef OMSAT_FAKECARD
    s_gt_phase = 0x20;                                         /* the ready loop (the art prefetch) */
#endif
    for (;;) {                                                 /* bounded: READY_MAX_VBL + 4 s of V-blanks */
        uint32_t now = om_v2_vblanks();
        if ((now - g_istl_begin_vbl >= FADE_IN_VBL && now - s_bg_vbl >= FADE_IN_VBL &&
             (!g_istl_ui_vbl || (now - g_istl_ui_vbl >= hold &&
             g_istl_bar_q12 >= OM_Q - 16))) || (int32_t)(now - limit) >= 0)
            break;
        if (s_idle_fn) s_idle_fn();                                  /* the art cache's prefetch, bounded per frame */
        scene_frame();
    }
    if (om_yield_fn == frame_if_due) om_yield_fn = 0;                  /* the menu's own loop draws from here */
    if (om_yield_draw_fn == frame_if_due) om_yield_draw_fn = 0;
    offsets_clear();
    s_anim = anim;
    s_glide_frames = om_anim_frames(300, anim, 0, fps);
    s_wordmark_frames = om_anim_frames(150, anim, 0, fps);
    s_panels_frames = om_anim_frames(130, anim, 0, fps);
    s_content_frames = om_anim_frames(180, anim, 0, fps);
    s_wordmark_from = (uint16_t)((s_glide_frames * 251u) >> 8); /* the wordmark starts at ~98 % of the glide */
    s_wordmark_in = s_panels_in = s_content_in = 0;
    s_glide_q12 = 0;
    s_glide_vbl = 0;
    s_stage = ISTL_GLIDE;
    poll_presses();
    om_pad_prime();                                            /* what is held now was buffered already */
}

static uint16_t ramp_at(uint32_t elapsed, uint32_t start, uint32_t frames)
{
    if (elapsed < start) return 0;
    if (!frames || elapsed - start >= frames) return 256;
    return (uint16_t)(((elapsed - start) << 8) / frames);
}

static void nbg2_ratio(uint16_t strength)
{
    const om_theme *theme = om_v2_theme();
    uint8_t ratio = theme->panel_alpha >= 100 ? 0 : om_cc_ratio(theme->panel_alpha);
    slColRateNbg2((Uint16)(31 - (((31 - ratio) * strength) >> 8)));
    slColorCalcOn(strength >= 256 && theme->panel_alpha >= 100 ? 0 : NBG2ON);   /* as om_v2_apply_colors */
}

void om_istl_menu_tick(void)
{
    uint32_t now = om_v2_vblanks(), elapsed, panels_from, content_from;
    if (s_stage != ISTL_GLIDE) return;
    if (!s_glide_vbl) s_glide_vbl = now ? now : 1u;
    elapsed = now - s_glide_vbl;
    s_glide_q12 = s_glide_frames ? (elapsed >= s_glide_frames ? OM_Q : (int32_t)((elapsed << 12) / s_glide_frames))
        : OM_Q;
    s_wordmark_in = ramp_at(elapsed, s_wordmark_from, s_wordmark_frames);
    panels_from = (uint32_t)s_wordmark_from + s_wordmark_frames;
    s_panels_in = ramp_at(elapsed, panels_from, s_panels_frames);
    content_from = panels_from + s_panels_frames;
    s_content_in = ramp_at(elapsed, content_from, s_content_frames);
    nbg2_ratio(s_panels_in);
    if (s_content_in >= 256 && s_glide_q12 >= OM_Q) {
        s_stage = ISTL_OVER;                                           /* over: the theme's ratio and CC are back */
        g_istl_quick = 0; /* the boot's only: om_istl_online_begin's bar is the 4 s one */
    }
}

int om_istl_draw_logo(void)
{
    int32_t eased;
    int x0, y0, x1, y1, header[4];
    uint32_t now, ui;
    if (s_stage != ISTL_GLIDE || s_glide_q12 >= OM_Q) return 0;
    eased = om_ease_out(s_glide_q12);
    /* the glide ends where the menu draws the header logo: its LOGO box through the safe area in force */
    om_safe_rect(&g_om_safe, OM_BX(LOGO)->x0, OM_BX(LOGO)->y0, OM_BX(LOGO)->x1, OM_BX(LOGO)->y1, header);
    x0 = LOGO_X0 + (int)(((header[0] - LOGO_X0) * eased) >> 12);
    y0 = LOGO_Y0 + (int)(((header[1] - LOGO_Y0) * eased) >> 12);
    x1 = LOGO_X1 + (int)(((header[2] - LOGO_X1) * eased) >> 12);
    y1 = LOGO_Y1 + (int)(((header[3] - LOGO_Y1) * eased) >> 12);
    now = om_v2_vblanks();
    ui = ui_alpha(now); /* the loading UI fades out over the glide's first half, */
    ui = eased >= OM_Q / 2 ? 0 : (ui * (uint32_t)(OM_Q / 2 - eased)) >> 11;   /* by its eased position */
    /* the tag too */
    istl_draw_scene(now, ui, eased >= OM_Q / 2 ? 0u : (256u * (uint32_t)(OM_Q / 2 - eased)) >> 11, x0, y0, x1, y1);
    return 1;
}

uint16_t om_istl_in(int part)
{
    if (s_stage == ISTL_OVER) return 256;
    if (s_stage == ISTL_LOADING) return 0;
    return part == OM_ISTL_WORDMARK ? s_wordmark_in : part == OM_ISTL_PANELS ? s_panels_in : s_content_in;
}
