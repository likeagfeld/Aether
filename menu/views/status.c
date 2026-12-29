/* menu/views/status.c -- the footer: the status line, its toast, and the button hints. BSD-3-Clause. */
#include <string.h>
#include "status.h"
#include "anim.h"
#include "frame.h"
#include "layout.h"
#include "marquee.h"
#include "msgfmt.h"
#include "remap.h"
#include "rtc.h"
#include "sgl.h"
#include "style.h"
#include "uifont.h"
#include "uiline.h"
#include "uitext.h"
#include "uiview.h"
#include "v1.h"
#include "vdp2theme.h"
#include "viewstate.h"

char g_status[OM_TOAST_MSG];
static char s_status_next[OM_TOAST_MSG];
static om_ut2 s_toast_tex;
static om_ut s_toast_rc_tex, s_toast_star;
static om_ut s_hint_tex[OM_NHINTS], s_hint_badge[OM_NHINTS];
uint32_t g_status_serial;
static uint8_t s_status_auto;   /* the line was not an answer to the player */
static int16_t s_badge_x[OM_NHINTS], s_label_x[OM_NHINTS];
om_toast g_toast;
static uint32_t s_marquee_toast;
static char s_toast_shown[OM_TOAST_MSG];

void om_status_show(const char *msg)
{   /* every post gets a new serial, so the same rc error twice is shown twice */
    strncpy(g_status, msg, sizeof g_status - 1);
    g_status[sizeof g_status - 1] = 0;
    g_status_serial++;
    s_status_auto = 0;
}

/* shown at the next press, after the line that is up now */
void status_queue(const char *msg)
{
    strncpy(s_status_next, msg, sizeof s_status_next - 1);
    s_status_next[sizeof s_status_next - 1] = 0;
}

int status_queued(void) { return s_status_next[0] != 0; }

void status_next(void)
{
    if (!s_status_next[0]) return;
    om_status_show(s_status_next);
    s_status_next[0] = 0;
}

void status_auto(const char *msg)
{
    if (g_status_serial != g_toast.serial && !s_status_auto && om_msg_is_error(g_status))
        return;
    om_status_show(msg);
    s_status_auto = 1;
}

void om_status_soft(const char *msg)
{
    if ((g_status_serial != g_toast.serial || om_msg_is_error(g_status)) && g_status[0]) {
        if (!s_status_next[0]) status_queue(msg);
        return;
    }
    status_auto(msg);
}

enum { TOAST_PAD = 6, TOAST_STAR = 12 };                  /* the pill: 6 px, the star's room, the text, 6 px */
static int toast_inset(int star) { return TOAST_PAD + (star ? TOAST_STAR : 0); }
static int toast_w(int text_w, int star) { return toast_inset(star) + text_w + TOAST_PAD; }

void prepare_toast(void)
{   /* first in the raster order: a status line, and above all an rc, is never starved */
    const om_box *f = OM_BX(FOOTER);
    const char *rc;
    int star, whole;
    if (!g_toast.msg[0] || !om_toast_progress(&g_toast))
        return;
    rc = om_split_rc(g_toast.msg);
    star = !g_toast.sticky;
    whole = toast_w(om_uf_width(&om_face_small, g_toast.msg), star) <= om_box_w(OM_B_TOAST);
    if (whole || !rc) {                                            /* cut at the pill's text width */
        int tw = om_box_w(OM_B_TOAST) - toast_inset(star) - TOAST_PAD;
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
        om_ut2_text(&s_toast_tex, OM_FACE_SMALL, reason, marquee_on(1) ? -rw : rw);   /* one raster, final width */
    }
}

void toast_bar(int x0, int y0, int x1, int y1, uint16_t col, int z)
{   /* an opaque pre-blended rounded bar, 3 quads */
    om_v1_quad(x0 + 2, y0, x1 - 2, y1, col, 0, OM_V1_CLIP, z);
    om_v1_quad(x0 + 1, y0 + 1, x1 - 1, y1 - 1, col, 0, OM_V1_CLIP, z);
    om_v1_quad(x0, y0 + 2, x1, y1 - 2, col, 0, OM_V1_CLIP, z);
}

void toast_offer(void) { om_toast_offer(&g_toast, g_status, g_status_serial, s_status_auto); }

void draw_footer(void)
{
    const om_box *f = OM_BX(FOOTER);
    int32_t p = om_toast_progress(&g_toast);
    int h = f->y1 - f->y0 + 1, dy_h = (int)((p * h) >> 12), dy_t = h - dy_h, i;
    int base = baseline(OM_FOOT_MID, OM_FACE_SMALL);
    uint16_t bg = (uint16_t)(om_v2_bg_at(160, OM_FOOT_MID) | 0x8000u);
    if (!g_content_in)
        return;
    om_v1_clip(f->x0, f->y0, f->x1, f->y1, Z_FOOTCLIP);           /* descenders end inside FOOTER (203-215) */
    if (dy_h < h)
        for (i = 0; i < OM_NHINTS; i++) {
            om_ut_badge_colors(&s_hint_badge[i], bg, om_ui_mix(bg, om_c555_rgb(0xE1E8F5), (235u * g_content_in) >> 8),
                               g_content_in < 256 ? om_ui_mix(bg, om_c555_rgb(0x0C1222), to255(g_content_in))
                                                  : om_c555_rgb(0x0C1222));
            om_ut_draw(&s_hint_badge[i], s_badge_x[i], f->y0 + 1 + dy_h, OM_V1_CLIP, Z_FOOT);
            om_ut_text(&s_hint_tex[i], OM_FACE_SMALL, om_ui_hint_label[i], 0);
            om_ut_colors(&s_hint_tex[i], g_style.dim, bg, g_content_in);
            om_ut_draw_base(&s_hint_tex[i], s_label_x[i], base + dy_h, OM_V1_CLIP, Z_FOOT);
        }
    if (dy_t < h && g_toast.msg[0] && g_content_in_full >= 256) { /* the toast pill slides up over the hints */
        const om_ut *rs = om_ut2_front(&s_toast_tex);
        int star = !g_toast.sticky, tx = f->x0 + toast_inset(star);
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
            int32_t off = per ? om_marquee_off(s_marquee_toast, rs->full_w, px1 - 6 - tx + 1, g_fps_x100) : 0;
            int y = base + dy_t - rs->asc;
            om_ut_marquee(rs, tx, tx, px1 - 6, f->y0 > y ? f->y0 : y, f->y1, base + dy_t, off, per, Z_REASON);
        } else {                                                   /* rc fixed and whole at the right; reason scrolls */
            int x1 = f->x1 - 6 - s_toast_rc_tex.w - 4;
            int32_t per = rs->w == rs->full_w ? om_marquee_period(rs->full_w, x1 - tx + 1) : 0;
            int32_t off = per ? om_marquee_off(s_marquee_toast, rs->full_w, x1 - tx + 1, g_fps_x100) : 0;
            int y = base + dy_t - rs->asc;
            om_ut_marquee(rs, tx, tx, x1, f->y0 > y ? f->y0 : y, f->y1, base + dy_t, off, per, Z_REASON);
            om_ut_colors(&s_toast_rc_tex, g_style.txt, pc, 256);
            om_v1_clip(f->x0, f->y0, f->x1, f->y1, Z_RCCLIP);
            om_ut_draw_base(&s_toast_rc_tex, f->x1 - 6 + 1 - s_toast_rc_tex.w, base + dy_t, OM_V1_CLIP, Z_RC);
        }
        s_marquee_toast++;
    }
}

/* The remappable buttons, in remap.h's OM_BTN_* order (SL_DEF.H:1250-1262). */
const uint16_t k_button_mask[OM_BTN_COUNT] = { PER_DGT_TA, PER_DGT_TB, PER_DGT_TC, PER_DGT_TX, PER_DGT_TY,
                                                   PER_DGT_TZ, PER_DGT_TL, PER_DGT_TR };

const om_icon *om_act_badge(uint8_t act)
{
    static const om_icon *const k[OM_BTN_COUNT] = { &om_icon_badge_a, &om_icon_badge_b, &om_icon_badge_c,
        &om_icon_badge_x, &om_icon_badge_y, &om_icon_badge_z, &om_icon_badge_l, &om_icon_badge_r };
    uint8_t btn = g_prefs.set.pad.btn[act];
    return btn < OM_BTN_COUNT ? k[btn] : &om_icon_badge_a;
}

char om_act_letter(uint8_t act) { return om_btn_letter(g_prefs.set.pad.btn[act]); }

OM_COLD void hint_badges(void)
{
    int i;
    for (i = 0; i < OM_NHINTS; i++)
        om_ut_icon(&s_hint_badge[i], om_ui_hint_act[i] < OM_ACT_COUNT ? om_act_badge(om_ui_hint_act[i])
                                                                      : &om_icon_badge_st);
}

void toast_start(void)
{
    om_toast_init(&g_toast, g_prefs.set.anim, om_anim_frames(150, g_prefs.set.anim, 0, g_fps_x100));
}

void clock_status(void)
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

OM_COLD void footer_alloc(void)
{
    int i, small_h = om_uf_height(&om_face_small);
    icon_alloc(&s_toast_star, &om_icon_star, 8, 8);
    texture2_alloc(&s_toast_tex, small_h);
    texture_alloc(&s_toast_rc_tex, 72, small_h);
    for (i = 0; i < OM_NHINTS; i++) {
        texture_alloc(&s_hint_tex[i], 48, small_h);
        texture_alloc(&s_hint_badge[i], 24, 11);                   /* their icons: hint_badges, before any frame */
    }
    om_ui_hint_layout(s_badge_x, s_label_x);
}
