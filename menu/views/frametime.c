/* menu/views/frametime.c -- what each part of a frame costs, and the frames missed for it. BSD-3-Clause. */
#include <string.h>
#include "frametime.h"
#include "boottime.h"
#include "text.h"
#include "uitext.h"
#include "vdp2theme.h"
#include "viewstate.h"
#ifdef OMSAT_FAKECARD
#include "fakepad.h"
#endif

static uint8_t s_frames_restart;
uint32_t g_phase_us[PH_COUNT];   /* this frame's */
static uint32_t s_phase_max[PH_COUNT], s_phase_missed[PH_COUNT];

uint32_t us_since(time_mark m)
{   /* FRT us, plus whole FRT wraps until it is at least the V-blanks seen minus one frame */
    uint32_t us = om_ut_frc_us((uint16_t)(om_ut_frc() - m.frc)), wrap = om_ut_frc_us(0xFFFFu) + 1u;
    uint32_t vb = om_v2_vblanks() - m.vb, floor_us = vb > 1u ? (vb - 1u) * 16683u : 0u;
    while (us < floor_us) us += wrap;
    return us;
}

void phase_add(int ph, time_mark m) { g_phase_us[ph] += us_since(m); }

/* the time since m but for what OTHER phases have in it already */
void phase_add_rest(int ph, time_mark m, uint32_t others)
{
    uint32_t all = us_since(m);
    if (all > others) g_phase_us[ph] += all - others;
}

/* a screen that ran its own frames is over: none of its time counts as the menu's */
void frames_not_counted(void)
{
    s_frames_restart = 1;
    memset(g_phase_us, 0, sizeof g_phase_us);
}

/* after slSynch: V-blanks beyond one since the last call are missed frames, charged to the costliest phase */
void phases_close(void)
{
    static uint32_t vb_last;
    uint32_t vb = om_v2_vblanks(), i, worst = 0;
    if (s_frames_restart) { s_frames_restart = 0; vb_last = 0; }
    for (i = 0; i < PH_COUNT; i++) {
        if (g_phase_us[i] > s_phase_max[i]) s_phase_max[i] = g_phase_us[i];
        if (g_phase_us[i] > g_phase_us[worst]) worst = i;
    }
    if (vb_last && vb - vb_last > 1u)
        s_phase_missed[worst] += vb - vb_last - 1u;
    vb_last = vb;
    memset(g_phase_us, 0, sizeof g_phase_us);
}

#ifdef OMSAT_FAKECARD
/* the drawing's cost, its worst over the last 60 frames */
static uint32_t s_frame_us_worst, s_frame_us_shown;
void frame_cost(uint32_t us)
{
    if (us > s_frame_us_worst) s_frame_us_worst = us;
    if (g_frame % 60u == 0) { s_frame_us_shown = s_frame_us_worst; s_frame_us_worst = 0; }
}

static void diag_number(char tag, uint32_t n, uint32_t max, int x, int y, int w)
{
    char h[13];
    h[0] = tag;
    om_itoa(h + 1, (int)(n > max ? max : n));
    om_text_put(x, y, h, w);
}

/* rows 25-27: the worst time a phase in 0.1 ms, its missed frames; the script's label, frames, V-blanks, costs */
void diag_rows(void)
{
    static const char tag[PH_COUNT] = { 'I', 'T', 'S', 'A', 'R', 'D' }, hexd[] = "0123456789ABCDEF";
    static const char *shown;
    uint32_t vb = om_v2_vblanks(), i;
    char h[12];
    if (!om_boot_diag()) return;
    if (g_diag_redraw) { g_diag_redraw = 0; shown = 0; }
    if (shown != om_fakepad_label()) {
        shown = om_fakepad_label();
        om_text_put(0, 27, shown, 15);
    }
    h[0] = 'L'; h[5] = ' '; h[6] = 'V'; h[11] = 0;
    for (i = 0; i < 4; i++) {
        h[1 + i] = hexd[(g_frame >> (12 - 4 * i)) & 15];
        h[7 + i] = hexd[(vb >> (12 - 4 * i)) & 15];
    }
    om_text_put(15, 27, h, 12);
    diag_number('C', s_frame_us_shown, 99999u, 27, 27, 7);
    diag_number('R', om_ut_worst_us(), 99999u, 34, 27, 6);
    for (i = 0; i < PH_COUNT; i++) {
        diag_number(tag[i], s_phase_missed[i], 999u, (int)(5 * i), 26, 5);
        diag_number((char)(tag[i] + 32), s_phase_max[i] / 100u, 999u, (int)(5 * i), 25, 5);
    }
}
#endif

/* A read-only getter so the diagnostics screen. */
void om_frames_missed(uint32_t *total, char *worst_tag, uint32_t *worst_count)
{
    static const char tag[PH_COUNT] = { 'I', 'T', 'S', 'A', 'R', 'D' };
    uint32_t i, t = 0, w = 0, wi = 0;
    for (i = 0; i < PH_COUNT; i++) {
        t += s_phase_missed[i];
        if (s_phase_missed[i] > w) { w = s_phase_missed[i]; wi = i; }
    }
    *total = t;
    *worst_tag = tag[wi];
    *worst_count = w;
}

#ifdef OMSAT_FAKECARD
uint8_t g_diag_redraw;     /* the loading screen wrote NBG0 rows 24-27: the tour label is rewritten */
#endif
