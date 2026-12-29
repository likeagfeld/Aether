/* menu/views/screensaver.c -- when the screensaver starts and stops (its picture: saverview.c). BSD-3-Clause. */
#include "screensaver.h"
#include "card.h"
#include "fade.h"
#include "frame.h"
#include "frametime.h"
#include "idle.h"
#include "safearea.h"
#include "saverview.h"
#include "sgl.h"
#include "tree.h"
#include "v1.h"
#include "vdp2theme.h"
#include "viewstate.h"

om_idle g_idle;
static uint32_t s_saver_frames;       /* saver frames since it started: the logo's own fade-up */

void idle_rearm(void)
{
    om_idle_set(&g_idle, om_idle_vblanks(g_prefs.set.saver_min, g_fps_x100), om_v2_vblanks());
}

OM_COLD void saver_start(const om_card *c, const om_tree *t)
{
    fade_ctx fc;
    om_saver_begin(om_v2_vblanks(), om_safe_margin(g_prefs.set.overscan));
    fc.c = c; fc.t = t; fc.preload = 0; fc.vb_last = 0; fc.misses = 0;
    om_fade_out(MENU_FADE_MASK, MENU_FADE_MS, g_prefs.set.anim, fade_draw, &fc);
    slColOffsetB(-255, -255, -255);
    slColOffsetBUse(SPRON);
    s_saver_frames = 0;
}

void saver_frame(void)
{
    /* 250 ms up from black (FADE_IN, interstitial.c) */
    int v = s_saver_frames >= 15u ? 0 : -255 + 17 * (int)s_saver_frames;
    s_saver_frames++;
    slColOffsetB((Sint16)v, (Sint16)v, (Sint16)v);
    om_v1_begin();
    om_saver_draw();
    slSynch();                                                 /* one per loop iteration */
}

OM_COLD void saver_stop(const om_card *c, const om_tree *t)
{   /* the sprites back on offset A (still -255), then the menu fades in as after a launch */
    fade_ctx fc;
    g_frame += 2;
    slColOffsetB(0, 0, 0);
    slColOffsetAUse(SPRON);
    fc.c = c; fc.t = t; fc.preload = 0; fc.vb_last = 0; fc.misses = 0;
    om_fade_in(MENU_FADE_MASK, MENU_FADE_MS, g_prefs.set.anim, fade_draw, &fc);
    frames_not_counted();
}
