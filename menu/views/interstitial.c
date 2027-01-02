/* menu/views/interstitial.c -- see interstitial.h: what shows when, from the boot animation's black to the menu.
 * BSD-3-Clause. */
#include "interstitial.h"
#include "anim.h"
#include "backhold.h"
#include "boottime.h"
#include "framepace.h"
#include "istlscene.h"
#include "layout.h"
#include "onboot.h"
#include "pad.h"
#include "text.h"
#include "theme.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"
#include "vertag.h"
#include "yield.h"

/* in V-blanks (59.94 or 50 Hz alike) */
#define FADE_IN_VBL    15u                              /* logo and background up from the animation's black: 250 ms */
#define UI_AFTER_VBL   30u                              /* the loading UI shows only if the start-up takes ~0.5 s */
#define UI_RAMP_VBL    12u
#define UI_MIN_NO_ANIM OM_BOOT_UI_QUICK                 /* anim=off: once shown, 0.4 s before the cut (no flash) */
#define READY_MAX_VBL  240u
#define SLOW_MAX_VBL   600u

enum { ISTL_LOADING, ISTL_STILL, ISTL_GLIDE, ISTL_OVER };   /* STILL, GLIDE: in the menu's first frames; OVER: or never begun */
static int s_stage = ISTL_OVER;
static uint32_t s_last_vbl;                             /* when the last frame's slSynch returned, */
static uint16_t s_last_frc;                             /* and the FRC then (the pacer's clock) */
static om_fpace s_pacer;
static uint32_t s_slow_steps;
static uint32_t s_bg_vbl;                               /* the background's fade began (0: it is dark) */
static uint8_t s_bg_wait, s_bg_dipped;                  /* dark until the theme's own is in; it was: the logo's edges */
static void (*s_vblank_fn)(void) = om_v2_vblank;
static void (*s_idle_fn)(void);

/* the glide: the logo to the header, then the menu's parts one after another (OM_ISTL_WORDMARK ...) */
static uint32_t s_glide_vbl, s_glide_frames;
static int32_t s_glide_q12 = OM_Q;
static struct { uint32_t from, frames; uint16_t in; } s_part[3] = { { 0, 0, 256 }, { 0, 0, 256 }, { 0, 0, 256 } };

/* the boot-gap trace, a line a frame (om_gt_*: the fake build's captures read it) */
#ifdef OMSAT_FAKECARD
#define GT_N 400u
uint32_t om_gt_n;
uint8_t om_gt_ph[GT_N];
uint16_t om_gt_gap[GT_N];
uint16_t om_gt_at[GT_N];                                /* us from the last slSynch's return to this frame's start */
uint16_t om_gt_cost[GT_N];                              /* us of its build */
uint16_t om_gt_wait[GT_N];                              /* us in its slSynch */
static uint8_t s_gt_phase;
void om_istl_gt_phase(int ph) { s_gt_phase = (uint8_t)ph; }

static void trace_start(uint32_t now, uint16_t frc)
{
    if (om_gt_n >= GT_N) return;
    om_gt_ph[om_gt_n] = s_gt_phase;
    om_gt_gap[om_gt_n] = (uint16_t)(now - s_last_vbl);
    om_gt_at[om_gt_n] = (uint16_t)om_ut_frc_us((uint16_t)(frc - s_last_frc));
}

static void trace_end(uint32_t build_us, uint16_t built_frc)
{
    if (om_gt_n >= GT_N) return;
    om_gt_cost[om_gt_n] = (uint16_t)build_us;
    om_gt_wait[om_gt_n++] = (uint16_t)om_ut_frc_us((uint16_t)(s_last_frc - built_frc));
}
#else
#define om_istl_gt_phase(ph)
#define trace_start(now, frc)
#define trace_end(build_us, built_frc) ((void)(built_frc))
#endif

void om_istl_set_idle(void (*fn)(void)) { s_idle_fn = fn; }

/* presses (new edges) before the menu runs are kept for its first frames */
static Uint16 s_pad_held, s_presses[8], s_ok_mask = PER_DGT_TA;
static uint8_t s_press_out, s_press_in;

static void press_keep(Uint16 press)
{
    if (press && (uint8_t)(s_press_in - s_press_out) < 8u) s_presses[s_press_in++ & 7u] = press;
}

static void poll_presses(void)
{
    Uint16 held = om_pad_held(), pressed = (Uint16)(held & ~s_pad_held);
    s_pad_held = held;
    press_keep(pressed);
}

void om_istl_set_ok(Uint16 mask) { s_ok_mask = mask; }

Uint16 om_istl_take_press(Uint16 live)
{
    Uint16 press;
    if (s_stage == ISTL_OVER && s_press_out == s_press_in) return live;
    press_keep(live);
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
    return g_istl_still || elapsed >= UI_RAMP_VBL ? 256u : elapsed * 21u + 4u;
}

static void picture_offset(int v)
{   /* offset A: the background */
    slColOffsetA((Sint16)v, (Sint16)v, (Sint16)v);
}

static void logo_offset(int v)
{   /* offset B: the sprites */
    slColOffsetB((Sint16)v, (Sint16)v, (Sint16)v);
}

static int fade_level(uint32_t elapsed)
{   /* a colour offset: black, up over FADE_IN_VBL */
    return elapsed < FADE_IN_VBL ? -255 + 17 * (int)elapsed : 0;   /* 255 / 15 = 17 */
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

/* --- the way back from a game --- */
#define STILL_LONG_VBL 300u                             /* after 5 s its line says what takes so long */
static const char *s_still_line;
static uint8_t s_still_room;

void om_istl_still(const char *line, int to_room)
{
    g_istl_still = s_still_line = line;
    s_still_room = (uint8_t)(to_room != 0);
}

int om_istl_stands(void) { return s_stage == ISTL_STILL; }

void om_istl_still_draw(const char *wait)
{
    g_istl_still = wait && *wait ? wait : s_still_line;
    istl_draw_scene(om_v2_vblanks(), 256u, 0, LOGO_X0, LOGO_Y0, LOGO_X1, LOGO_Y1);
}

static void still_begin(void)
{   /* the launcher's picture makes way for the same one, drawn by the menu */
    uint32_t now = om_v2_vblanks();
    om_back_release();
    om_v2_init();
    picture_offset(0);
    logo_offset(0);
    g_istl_begin_vbl = s_bg_vbl = now - FADE_IN_VBL;
    g_istl_ui_vbl = now;
    om_boot_set_shown();
}

static void scene_frame(void)
{   /* one pre-menu frame (one slSynch); its build time feeds the pacer's estimate */
    uint32_t now = om_v2_vblanks(), elapsed = now - g_istl_begin_vbl, build_us;
    uint16_t frc = om_ut_frc();
    if (s_stage != ISTL_LOADING) return;
    trace_start(now, frc);
    poll_presses();
    if (elapsed >= UI_AFTER_VBL) {
        if (!g_istl_ui_vbl) {
            g_istl_ui_vbl = now;
            om_boot_set_shown();
        }
        if (!s_bg_wait) bg_fade_begin(now);
    }
    if (g_istl_still && now - g_istl_ui_vbl > STILL_LONG_VBL) g_istl_still = "Still loading your library\xE2\x80\xA6";
    logo_offset(fade_level(elapsed));
    if (s_bg_vbl) picture_offset(fade_level(now - s_bg_vbl));
    else if (!s_bg_wait) picture_offset(-255);
    om_v1_begin();
    istl_draw_scene(now, ui_alpha(now), 256u, LOGO_X0, LOGO_Y0, LOGO_X1, LOGO_Y1);
    build_us = om_ut_frc_us((uint16_t)(om_ut_frc() - frc));
    om_fpace_drawn(&s_pacer, build_us);
    frc = om_ut_frc();
    slSynch();
    s_last_vbl = om_v2_vblanks();
    s_last_frc = om_ut_frc();
    trace_end(build_us, frc);
}

static void frame_if_due(void)
{
    uint32_t since = om_ut_frc_us((uint16_t)(om_ut_frc() - s_last_frc));
    uint32_t period = om_tv_is_pal() ? OM_FPACE_PAL_US : OM_FPACE_NTSC_US;
    if (s_stage == ISTL_LOADING && om_fpace_due(&s_pacer, since, om_v2_vblanks() - s_last_vbl, period))
        scene_frame();
}

static void yields_off(void)
{
    if (om_yield_fn == frame_if_due) om_yield_fn = 0;
    if (om_yield_draw_fn == frame_if_due) om_yield_draw_fn = 0;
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
    om_istl_gt_phase(ended ? 0x10 + step : 1 + step);
    if (ended && s_slow_steps && step < OM_BT_RASTER) {        /* fake build: a card's step times for captures */
        uint32_t until = om_v2_vblanks() + (s_slow_steps < SLOW_MAX_VBL ? s_slow_steps : SLOW_MAX_VBL);
        while ((int32_t)(om_v2_vblanks() - until) < 0 && s_stage == ISTL_LOADING)
            scene_frame();
    }
}

void om_istl_slow(uint32_t vblanks) { s_slow_steps = vblanks; }

int om_istl_begin(uint8_t *scratch, uint32_t len)
{
    int rc;
    s_stage = ISTL_LOADING;
    s_bg_dipped = s_bg_wait = 0;
    s_bg_vbl = 0;
    s_press_out = s_press_in = 0;
    s_pad_held = om_pad_held();                         /* a held skip button is not a press */
    slIntFunction(s_vblank_fn);
    rc = istl_logo_upload(scratch, len);                /* over the built-in gradient (main.c, om_v2_bg_gradient) */
    istl_scene_begin();
    om_vertag_init();                                   /* already done by the boot animation, if it ran */
    picture_offset(-255);
    logo_offset(-255);
    slColOffsetOff(NBG0ON | NBG2ON);
    slColOffsetBUse(SPRON);
    slColOffsetAUse(NBG1ON | BACKON);
    slColOffsetOn(SPRON | NBG1ON | BACKON);
    slScrDisp(NBG0ON | NBG1ON | NBG2ON | NBG3OFF | RBG0OFF);   /* as om_v2_init */
    g_istl_begin_vbl = s_last_vbl = om_v2_vblanks();
    if (g_istl_still) still_begin();
    else bg_fade_begin(g_istl_begin_vbl);               /* the built-in gradient: up with the logo */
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
    scene_frame();                                      /* the last ramp step's offsets, submitted */
    om_yield_fn = om_yield_draw_fn = frame_if_due;      /* the loads from here to om_istl_ready draw frames */
}

void om_istl_abort(void)
{
    yields_off();
    s_stage = ISTL_OVER;
    offsets_clear();
    om_v1_begin();
}

int om_istl_active(void) { return s_stage != ISTL_OVER; }

void om_istl_set_vblank_chain(void (*fn)(void)) { s_vblank_fn = fn ? fn : om_v2_vblank; }

int om_istl_menu_visible(void)
{
    return s_stage == ISTL_OVER || (s_stage == ISTL_GLIDE && s_part[OM_ISTL_CONTENT].in > 0);
}

void om_istl_bg_dip(int changes)
{
    int step;
    if (s_stage != ISTL_LOADING || !changes || !s_bg_vbl) return;
    s_bg_vbl = 0;
    s_bg_wait = 1;
    s_bg_dipped = 1;
    for (step = 1; step <= 8; step++) {
        picture_offset(step == 8 ? -255 : -32 * step);
        scene_frame();
    }
}

void om_istl_rebind(uint8_t *scratch, uint32_t len)
{   /* after show_theme under a dip, the logo's edges are re-blended with the theme's own background */
    if (s_stage != ISTL_LOADING || !s_bg_dipped || !g_istl_logo_ok) return;
    s_bg_dipped = 0;
    istl_logo_upload(scratch, len);
}

static int loading_done(uint32_t now, uint32_t hold)
{   /* all faded in, and the loading UI, if it shows, up for hold V-blanks with its bar full */
    if (now - g_istl_begin_vbl < FADE_IN_VBL || now - s_bg_vbl < FADE_IN_VBL) return 0;
    return !g_istl_ui_vbl || (now - g_istl_ui_vbl >= hold && g_istl_bar_q12 >= OM_Q - 16);
}

static void part_after(int part, uint32_t from, uint32_t frames)
{
    s_part[part].from = from;
    s_part[part].frames = frames;
    s_part[part].in = 0;
}

static void glide_begin(uint8_t anim)
{
    uint32_t fps = om_tv_is_pal() ? 5000u : 5994u, wordmark = om_anim_frames(150, anim, 0, fps);
    uint32_t panels = om_anim_frames(130, anim, 0, fps), from;
    s_glide_frames = om_anim_frames(300, anim, 0, fps);
    from = (s_glide_frames * 251u) >> 8;                /* the wordmark starts at ~98 % of the glide */
    part_after(OM_ISTL_WORDMARK, from, wordmark);
    part_after(OM_ISTL_PANELS, from + wordmark, panels);
    part_after(OM_ISTL_CONTENT, from + wordmark + panels, om_anim_frames(180, anim, 0, fps));
    s_glide_q12 = 0;
    s_glide_vbl = 0;
    s_stage = ISTL_GLIDE;
}

void om_istl_ready(uint8_t anim)
{
    uint32_t limit = om_v2_vblanks() + READY_MAX_VBL + OM_BOOT_UI_NTSC;
    uint32_t hold = anim == OM_ANIM_OFF ? UI_MIN_NO_ANIM : istl_ui_min_vbl();
    if (s_stage != ISTL_LOADING) return;
    s_bg_wait = 0;
    bg_fade_begin(om_v2_vblanks());
    g_istl_bar_full = 1;
    if (anim != OM_ANIM_OFF && !g_istl_ui_vbl && !g_istl_quick) {   /* shown even when the library loaded sooner; */
        g_istl_ui_vbl = om_v2_vblanks();                            /* anim=off keeps the instant cut */
        om_boot_set_shown();
    }
    om_istl_gt_phase(0x20);
    for (;;) {
        uint32_t now = om_v2_vblanks();
        if (loading_done(now, hold) || (int32_t)(now - limit) >= 0) break;
        if (s_idle_fn) s_idle_fn();
        scene_frame();
    }
    yields_off();                                       /* the menu's own loop draws from here */
    offsets_clear();
    if (g_istl_still && s_still_room) s_stage = ISTL_STILL;
    else glide_begin(anim);
    poll_presses();
    om_pad_prime();                                     /* what is held now was kept already */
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

void om_istl_still_over(void)
{
    if (s_stage != ISTL_STILL) return;
    s_stage = ISTL_OVER;
    nbg2_ratio(256);
    g_istl_quick = 0;
    g_istl_still = 0;
}

void om_istl_menu_tick(void)
{
    uint32_t now = om_v2_vblanks(), elapsed;
    int i;
    if (s_stage != ISTL_GLIDE) return;
    if (!s_glide_vbl) s_glide_vbl = now ? now : 1u;
    elapsed = now - s_glide_vbl;
    s_glide_q12 = elapsed < s_glide_frames ? (int32_t)((elapsed << 12) / s_glide_frames) : OM_Q;
    for (i = 0; i < 3; i++) s_part[i].in = ramp_at(elapsed, s_part[i].from, s_part[i].frames);
    nbg2_ratio(s_part[OM_ISTL_PANELS].in);
    if (s_part[OM_ISTL_CONTENT].in >= 256 && s_glide_q12 >= OM_Q) {
        s_stage = ISTL_OVER;                            /* the theme's ratio and colour calculation are back */
        g_istl_quick = 0;                               /* the boot's only: the connect screen's bar is the 4 s one */
        g_istl_still = 0;
    }
}

static int glide_to(int from, int to, int32_t q12) { return from + (int)(((to - from) * q12) >> 12); }

int om_istl_draw_logo(void)
{   /* to where the menu draws the header logo: its LOGO box through the safe area in force. The loading UI and the
     * version tag fade out over the glide's first half, by its eased position */
    const om_box *box = OM_BX(LOGO);
    uint32_t now = om_v2_vblanks(), left;
    int32_t eased;
    int to[4];
    if (s_stage != ISTL_GLIDE || s_glide_q12 >= OM_Q) return 0;
    eased = om_ease_out(s_glide_q12);
    om_safe_rect(&g_om_safe, box->x0, box->y0, box->x1, box->y1, to);
    left = eased >= OM_Q / 2 ? 0u : (uint32_t)(OM_Q / 2 - eased);
    istl_draw_scene(now, (ui_alpha(now) * left) >> 11, (256u * left) >> 11,
                    glide_to(LOGO_X0, to[0], eased), glide_to(LOGO_Y0, to[1], eased),
                    glide_to(LOGO_X1, to[2], eased), glide_to(LOGO_Y1, to[3], eased));
    return 1;
}

uint16_t om_istl_in(int part)
{
    return s_stage == ISTL_OVER ? 256 : s_stage != ISTL_GLIDE ? 0 : s_part[part].in;
}
