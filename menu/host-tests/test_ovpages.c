/* menu/host-tests/test_ovpages.c -- the settings list scrolls (OM_OV_VIS rows), the new rows
 * edit their keys, the Controls page binds a pressed button (swap on conflict, Start or 5 s cancel) and resets, and
 * the fixed buttons always reach "Reset all". Rows after Safe area: Loader and Soft reset come before Last game.
 * BSD-3-Clause. */
#include "th.h"
#include "layout.h"
#include "loader.h"
#include "overlay.h"
#include "remap.h"
#include "safearea.h"
#include "settings.h"

static int press(om_overlay *o, uint16_t k, om_settings *s) { return om_overlay_key(o, k, s); }

int main(void)
{
    om_overlay o;
    om_settings s;
    int i, f;
    om_settings_default(&s);
    /* ovdraw.c's Settings labels are 56 px wide textures; "In Game Reset" has a 72 px slot, "Start on Last Game" 88 px
     * and "Manage / Import Saves" 104 px (both reach past OV_LABEL into the value column: their values are short and
     * right-aligned), the game panel's labels (Manage saves, Reset to defaults) 80 px */
    printf("label widths: Manage / Import Saves %d px (104), Animations %d px (pool 56), Reset to defaults %d px (80)\n",
           om_uf_width(&om_face_small, "Manage / Import Saves"), om_uf_width(&om_face_small, "Animations"),
           om_uf_width(&om_face_small, "Reset to defaults"));
    CHECK(om_uf_width(&om_face_small, "Animations") <= 56);
    CHECK(om_uf_width(&om_face_small, "In Game Reset") <= 72);
    CHECK(om_uf_width(&om_face_small, "Reset to defaults") <= 80);
    CHECK(om_uf_width(&om_face_small, "Manage saves") <= 80);
    CHECK(om_uf_width(&om_face_small, "Screensaver") <= 56);
    CHECK(om_uf_width(&om_face_small, "Start on Last Game") <= 88);
    CHECK(om_uf_width(&om_face_small, "Manage / Import Saves") <= 104);
    {   /* the two wide labels end 8 px or more before their value starts (values are right-aligned at OV_VALUE's
         * right edge; the label starts at OV_LABEL's left) */
        const om_box *lb = OM_BX(OV_LABEL), *vb = OM_BX(OV_VALUE);
        CHECK(lb->x0 + om_uf_width(&om_face_small, "Start on Last Game") + 8 <=
              vb->x1 + 1 - om_uf_width(&om_face_small, "Select"));
        CHECK(lb->x0 + om_uf_width(&om_face_small, "Manage / Import Saves") + 8 <=
              vb->x1 + 1 - om_uf_width(&om_face_small, "\xE2\x80\xBA"));
    }
    CHECK(om_uf_width(&om_face_small, "Overscan") <= 56);
    {   /* ovdraw.c's slot widths (the UI pool shares VDP1 VRAM with the cover cache): the game panel's labels, the
         * titles, and the values that are not marquees (the Loader row's widest, the other rows' fixed values) */
        static const char *const gl[8] = { "Saves Per Game", "Slot", "Cheats", "Pad", "Reset to defaults", "Launch",
                                           "Manage saves", "Disc" };
        static const int glcap[8] = { 72, 24, 32, 24, 80, 72, 64, 24 };
        static const char *const lw[3] = { "Auto (CWX, database: may fail)", "Auto (JHL, database: may fail)",
                                           "Auto (JHL, CWX not available)" };
        for (i = 0; i < 8; i++) CHECK(om_uf_width(&om_face_small, gl[i]) <= glcap[i]);
        CHECK(om_uf_width(&om_face_small, "Aether Online") <= glcap[5]);   /* 2026-12-02: an Aether Online disc's row 0 */
        /* the Disc row's widest value fits OV_VALUE (116 px) */
        CHECK(om_uf_width(&om_face_small, "< Disc 9 of 9 >") <= 116 && om_uf_width(&om_face_small, "< Disc 9 (alt) >") <= 116);
        CHECK(om_uf_width(&om_face_title, "Launch Options") <= 104);
        CHECK(om_uf_width(&om_face_title, "Settings") <= 56 && om_uf_width(&om_face_title, "Controls") <= 56);
        CHECK(om_uf_width(&om_face_title, "Filter") <= 56);
        for (i = 0; i < 3; i++) CHECK(om_uf_width(&om_face_small, lw[i]) <= 136);
        /* 0.2 (user wording, 2026-11-30): the Cheats and In Game Reset rows' JHL notices, whole in their 256 px slots */
        printf("notice widths: %d %d %d %d px (256)\n",
               om_uf_width(&om_face_small, "CHEATS NOT SUPPORTED FOR THIS GAME ›"),
               om_uf_width(&om_face_small, "Cheats need CWX loader ›"),
               om_uf_width(&om_face_small, "Off  ·  In-game reset is off while cheats are on"),
               om_uf_width(&om_face_small, "Default  ·  In-game reset is off while cheats are on"));
        CHECK(om_uf_width(&om_face_small, "CHEATS NOT SUPPORTED FOR THIS GAME ›") <= 256);
        CHECK(om_uf_width(&om_face_small, "Cheats need CWX loader ›") <= 256);
        CHECK(om_uf_width(&om_face_small, "Off  ·  In-game reset is off while cheats are on") <= 256);
        CHECK(om_uf_width(&om_face_small, "Default  ·  In-game reset is off while cheats are on") <= 256);
        /* Gungriffon under JHL (user wording, 2026-11-30): whole in its slot; past its label it marquees (below) */
        printf("JHL no-IGR width: %d px (256)\n", om_uf_width(&om_face_small, "Off: JHL not supported"));
        CHECK(om_uf_width(&om_face_small, "Off: JHL not supported") <= 256);
        CHECK(om_uf_width(&om_face_small, "Press A again") <= 120);
        CHECK(om_uf_width(&om_face_small, "64 of 64 on \xE2\x80\xBA") <= 120);   /* 2026-11-25: the Cheats row's count */
        CHECK(om_uf_width(&om_face_small, "None \xE2\x80\xBA") <= 120);
        CHECK(om_uf_width(&om_face_small, "JHL (CWX not available)") <= 120);
        /* 2026-11-30: the Pad row's slot (VAL_CAP, 256 px) holds each shipped compat note whole (controller_compat.json,
         * at most NOTE_MAX 46 bytes on a card): the texture is cut at its width, the marquee only scrolls what fits */
        CHECK(om_uf_width(&om_face_small, "Use a standard pad: 3D pad drops to CD player") <= 256);
        CHECK(om_uf_width(&om_face_small, "Use a standard pad: 3D pad breaks boot, input") <= 256);
    }
    {   /* hardware video 2026-11-30 (Gungriffon under JHL): "In Game R[Off:] JHL not supported" -- every value a row
         * can show never touches its label. row_d draws a value right-aligned at OV_VALUE.x1 when it fits the row's
         * value box (om_ov_value_x0 .. OV_VALUE.x1), else marquees / fade-cuts it inside that box: either way the
         * drawn text starts OM_OV_VGAP px or more past the label's end, and a marqueed value fits its slot's texture
         * whole (ovdraw.c VAL_CAP: else the marquee scrolls a cut string). Game panel: labels at OV_GBAR.x0 + 4;
         * Settings: OV_BAR.x0 + 4. */
        static const char *const pg3[3] = { "Default", "On", "Off" };
        static const char *const cheats[] = { "CHEATS NOT SUPPORTED FOR THIS GAME \xE2\x80\xBA",
                                              "Cheats need CWX loader \xE2\x80\xBA", "Stopped last time \xE2\x80\xBA",
                                              "None \xE2\x80\xBA", "Off \xE2\x80\xBA", "On \xE2\x80\xBA",
                                              "64 of 64 on \xE2\x80\xBA", "255 of 255 on \xE2\x80\xBA" };
        static const char *const igr[] = { "Default", "On", "Off", "Off: JHL not supported",
                                           "Default  \xC2\xB7  In-game reset is off while cheats are on",
                                           "On  \xC2\xB7  In-game reset is off while cheats are on",
                                           "Off  \xC2\xB7  In-game reset is off while cheats are on" };
        static const char *const pad[] = { "Default", "Use a standard pad: 3D pad drops to CD player",
                                           "Use a standard pad: 3D pad breaks boot, input" };
        static const char *const disc[] = { "< Disc 9 of 9 >", "< Disc 9 (alt) >", "Disc 1/2", "Disc 1/2 alt" };
        static const char *const slot[] = { "Ask", "0", "9" };
        static const char *const arrow[] = { "\xE2\x80\xBA" };
        char lv[18 * 6 * 2 * 3][40];
        const char *loader[18 * 6 * 2 * 3];
        int nl = 0, pg, ld, why, bad, r, k, bad_rows = 0;
        for (pg = OM_LDR_AUTO; pg <= OM_LDR_JHL; pg++)       /* every Loader value om_loader_panel can give */
            for (ld = OM_LDR_CWX; ld <= OM_LDR_JHL; ld++)
                for (why = OM_LWHY_USER; why <= OM_LWHY_SET; why++)
                    for (bad = 0; bad < 2; bad++) {
                        om_loader_choice c;
                        c.loader = (uint8_t)ld; c.why = (uint8_t)why; c.bad = (uint8_t)bad;
                        loader[nl] = om_loader_panel((uint8_t)pg, &c, lv[nl], sizeof lv[nl]);
                        nl++;
                    }
        {
            const struct { const char *label; const char *const *v; int n, cap, settings; } rows[] = {
                { "Disc", disc, 4, 256, 0 },        { "Loader", loader, nl, 136, 0 },
                { "Saves Per Game", pg3, 3, 120, 0 }, { "Slot", slot, 3, 120, 0 },
                { "Manage saves", arrow, 1, 120, 0 }, { "Cheats", cheats, 8, 256, 0 },
                { "In Game Reset", igr, 7, 256, 0 },  { "Pad", pad, 3, 256, 0 },
                /* Settings: short values, always whole */
                { "In Game Reset", pg3 + 1, 2, 0, 1 }, { "Start on Last Game", pg3 + 2, 1, 0, 1 },
                { "Manage / Import Saves", arrow, 1, 0, 1 }, { "Saves Per Game", pg3 + 1, 2, 0, 1 },
            };
            const om_box *vb = OM_BX(OV_VALUE);
            for (r = 0; r < (int)(sizeof rows / sizeof rows[0]); r++) {
                int lx = (rows[r].settings ? OM_BX(OV_BAR)->x0 : OM_BX(OV_GBAR)->x0) + 4;
                int lend = lx + om_uf_width(&om_face_small, rows[r].label);   /* one past the label's last column */
                int x0 = om_ov_value_x0(lx, lend - lx), avail = vb->x1 + 1 - x0;
                for (k = 0; k < rows[r].n; k++) {
                    int fw = om_uf_width(&om_face_small, rows[r].v[k]);
                    int ok = fw <= avail ? lend + OM_OV_VGAP <= vb->x1 + 1 - fw            /* whole, right-aligned */
                                         : !rows[r].settings && x0 >= lend + OM_OV_VGAP && fw <= rows[r].cap;   /* marquee */
                    if (!ok) {
                        printf("OVERLAP %s [%s]: label %d..%d, value %d px in %d..%d\n", rows[r].label, rows[r].v[k],
                               lx, lend - 1, fw, x0, vb->x1);
                        bad_rows++;
                    }
                }
            }
        }
        CHECK_INT(bad_rows, 0);
        CHECK(nl > 0);
    }
    om_overlay_open(&o, OM_OV_SETTINGS, 0, 2, -1, 0);
    CHECK_INT(o.page, OM_OVP_MAIN); CHECK_INT(o.top, 0);
    for (i = 0; i < 5; i++) press(&o, OM_K_DOWN, &s);
    CHECK_INT(o.row, OM_OVR_SAFE); CHECK_INT(o.top, 0);                 /* rows 0..8 fit */
    CHECK_INT(press(&o, OM_K_RIGHT, &s), OM_OV_SAFE);
    CHECK_INT(s.overscan, OM_OVS_LARGE);
    press(&o, OM_K_RIGHT, &s); press(&o, OM_K_RIGHT, &s);
    CHECK_INT(s.overscan, OM_OVS_OFF);                                  /* 8 -> 16 -> 24 -> off */
    CHECK_INT(press(&o, OM_K_LEFT, &s), OM_OV_SAFE);
    CHECK_INT(s.overscan, OM_OVS_MAX);
    press(&o, OM_K_DOWN, &s);                                            /* over Loader */
    press(&o, OM_K_DOWN, &s);                                            /* Soft reset (no Per-game) */
    CHECK_INT(o.row, OM_OVR_IGR);
    press(&o, OM_K_DOWN, &s);                                            /* and Saves */
    CHECK_INT(o.row, OM_OVR_SAVES);
    press(&o, OM_K_DOWN, &s);                                            /* Manage / Import Saves: every game's saves,
                                                                          * the import its popup's first row */
    CHECK_INT(o.row, OM_OVR_SAVEMGR); CHECK_INT(o.top, 1);              /* the window follows */
    CHECK_INT(press(&o, OM_K_LEFT, &s), 0);                              /* Left: nothing */
    CHECK_INT(press(&o, OM_K_RIGHT, &s), OM_OV_SAVEMGR);                 /* only a choice runs it */
    CHECK_INT(press(&o, OM_K_A, &s), OM_OV_SAVEMGR);
    CHECK_INT(o.kind, OM_OV_SETTINGS);
    press(&o, OM_K_DOWN, &s);                                            /* no separate Import row any more */
    CHECK_INT(o.row, OM_OVR_RESELECT);
    CHECK_INT(press(&o, OM_K_A, &s), 0);
    CHECK_INT(s.reselect, 0);                                            /* Last game: a switch */
    press(&o, OM_K_DOWN, &s);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), OM_OV_SAVER);
    CHECK_INT(s.saver_min, 3);                                           /* 1 (the default) -> 3 */
    press(&o, OM_K_RIGHT, &s);
    CHECK_INT(s.saver_min, 5);
    CHECK_INT(press(&o, OM_K_LEFT, &s), OM_OV_SAVER);
    CHECK_INT(s.saver_min, 3);                                           /* and back */
    press(&o, OM_K_RIGHT, &s);
    press(&o, OM_K_DOWN, &s);
    CHECK_INT(o.row, OM_OVR_CONTROLS); CHECK_INT(o.top, OM_OVR_COUNT - OM_OV_VIS - 1);   /* CONTROLS is not last now */
    press(&o, OM_K_DOWN, &s);
    CHECK_INT(o.row, OM_OVR_ABOUT); CHECK_INT(o.top, OM_OVR_COUNT - OM_OV_VIS);          /* the new last row */
    press(&o, OM_K_DOWN | OM_K_REP, &s);
    CHECK_INT(o.row, OM_OVR_ABOUT);                                      /* held: stops at the last row */
    CHECK_INT(press(&o, OM_K_LEFT, &s), 0);                              /* Left: nothing */
    CHECK_INT(press(&o, OM_K_RIGHT, &s), OM_OV_ABOUT);                   /* only a choice opens it */
    CHECK_INT(press(&o, OM_K_A, &s), OM_OV_ABOUT);
    CHECK_INT(o.kind, OM_OV_SETTINGS);                                   /* the caller shows the page, then returns */
    press(&o, OM_K_UP, &s);
    CHECK_INT(o.row, OM_OVR_CONTROLS);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                             /* D-pad right enters the page */
    CHECK_INT(o.page, OM_OVP_CONTROLS); CHECK_INT(o.row, 0); CHECK_INT(o.top, 0);
    /* press-to-bind: Right (or the mapped OK) waits, the next fresh A B C X Y Z L R binds at once */
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                             /* Play: waiting, nothing moved yet */
    CHECK_INT(o.bind, 1); CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_A);
    CHECK_INT(press(&o, OM_K_DOWN, &s), 0);                              /* the D-pad neither binds nor moves */
    CHECK_INT(o.row, 0); CHECK_INT(o.bind, 1);
    CHECK_INT(press(&o, OM_K_B, &s), 0);                                 /* nor does the mapped Back alone */
    CHECK_INT(o.page, OM_OVP_CONTROLS); CHECK_INT(o.bind, 1);
    f = press(&o, OM_K_B | OM_K_BTN(OM_BTN_B), &s);                      /* B binds: Play on B, Back takes A */
    CHECK_INT(f, OM_OV_PAD | OM_OV_MOVED); CHECK_INT(o.moved, OM_ACT_BACK); CHECK_INT(o.bind, 0);
    CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_B); CHECK_INT(s.pad.btn[OM_ACT_BACK], OM_BTN_A);
    CHECK(om_remap_valid(&s.pad)); CHECK_INT(o.page, OM_OVP_CONTROLS);  /* the binding press stayed on the page */
    CHECK_INT(press(&o, OM_K_A, &s), 0);                                 /* the mapped OK waits too */
    CHECK_INT(press(&o, OM_K_BTN(OM_BTN_C), &s), OM_OV_PAD);            /* C: Info swaps silently (no row) */
    CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_C); CHECK_INT(s.pad.btn[OM_ACT_INFO], OM_BTN_B);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);
    CHECK_INT(press(&o, OM_K_BTN(OM_BTN_C), &s), 0);                     /* its own button: nothing moves */
    CHECK_INT(o.bind, 0); CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_C);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                             /* Start cancels: no change, no close */
    CHECK_INT(press(&o, OM_K_START, &s), OM_OV_UNBIND);
    CHECK_INT(o.bind, 0); CHECK_INT(o.kind, OM_OV_SETTINGS); CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_C);
    CHECK_INT(press(&o, OM_K_BTN(OM_BTN_A), &s), 0);                     /* a press after the cancel binds nothing */
    CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_C);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                             /* 5 s with no press cancels */
    CHECK_INT(om_overlay_bind_wait(&o, 150, 300), 0); CHECK_INT(o.bind, 1);
    CHECK_INT(om_overlay_bind_wait(&o, 149, 300), 0); CHECK_INT(o.bind, 1);
    CHECK_INT(om_overlay_bind_wait(&o, 1, 300), OM_OV_UNBIND); CHECK_INT(o.bind, 0);
    CHECK_INT(om_overlay_bind_wait(&o, 400, 300), 0);                    /* not waiting: nothing */
    {   /* the view's half (folders.c settings_key): which press binds, and the wait's vblank clock */
        static const uint16_t mk[OM_BTN_COUNT] = { 0x10, 0x20, 0x40, 0x80, 0x100, 0x200, 0x400, 0x800 };
        uint32_t last = 7777, vb;
        int n;
        CHECK_INT(om_overlay_bind_btn(&o, 0x80 | 0x10, 0, mk), OM_K_BTN(OM_BTN_A));   /* the first, in A..R order */
        CHECK_INT(om_overlay_bind_btn(&o, 0x80, 0x80, mk), 0);                     /* a held repeat never binds */
        CHECK_INT(om_overlay_bind_btn(&o, 0x80 | 0x100, 0x80, mk), OM_K_BTN(OM_BTN_Y));
        CHECK_INT(om_overlay_bind_btn(&o, 0x800, 0, mk), OM_K_BTN(OM_BTN_R));
        CHECK_INT(om_overlay_bind_btn(&o, 0x0F, 0, mk), 0);                         /* Start, D-pad: not mappable */
        o.page = OM_OVP_MAIN;
        CHECK_INT(om_overlay_bind_btn(&o, 0x10, 0, mk), 0);                         /* only on the Controls page */
        o.page = OM_OVP_CONTROLS;
        CHECK_INT(om_overlay_bind_tick(&o, 0, 100, &last, 0), 0);                   /* not waiting: no clock */
        CHECK_INT(last, 7777);
        for (n = 0; n < 2; n++) {                                                   /* NTSC 300 vblanks, PAL 250 */
            int lim = n ? 250 : 300, k;
            CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);
            vb = 0xFFFFFF00u;                                                       /* across the counter's wrap */
            CHECK_INT(om_overlay_bind_tick(&o, 0, vb, &last, n), 0);               /* the wait's first frame */
            CHECK_INT(o.bindt, 0); CHECK_INT(last, vb);
            for (k = 1; k < lim; k++) CHECK_INT(om_overlay_bind_tick(&o, 1, ++vb, &last, n), 0);
            CHECK_INT(o.bind, 1);
            CHECK_INT(om_overlay_bind_tick(&o, 1, ++vb, &last, n), OM_OV_UNBIND);
            CHECK_INT(o.bind, 0);
        }
        CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                                    /* a stale clock is not charged */
        CHECK_INT(om_overlay_bind_tick(&o, 0, last + 5000, &last, 0), 0);
        CHECK_INT(o.bind, 1); CHECK_INT(o.bindt, 0);
        CHECK_INT(press(&o, OM_K_START, &s), OM_OV_UNBIND);
    }
    CHECK_INT(press(&o, OM_K_BTN(OM_BTN_X), &s), 0);
    CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_C);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                             /* a fresh wait counts from zero */
    CHECK_INT(o.bindt, 0);
    {   /* hardware 2026-12-07: a ringing until the button came -- the wait's clock is no change, so no sound a frame */
        om_overlay was = o;
        uint32_t last = 0, vb = 1;
        CHECK_INT(om_overlay_bind_tick(&o, 0, vb, &last, 0), 0);
        CHECK_INT(om_overlay_bind_tick(&o, 1, ++vb, &last, 0), 0);
        CHECK_INT(o.bindt, 1);
        CHECK_INT(om_overlay_changed(&was, &o), 0);
        was = o;
        CHECK_INT(press(&o, OM_K_DOWN, &s), 0);                          /* nothing else moves while it waits */
        CHECK_INT(om_overlay_changed(&was, &o), 0);
        CHECK_INT(press(&o, OM_K_START, &s), OM_OV_UNBIND);
        CHECK(om_overlay_changed(&was, &o));                             /* the wait's end is a change */
        was = o;
        CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);
        CHECK(om_overlay_changed(&was, &o));                             /* and its start: one cue */
    }
    CHECK_INT(press(&o, OM_K_BTN(OM_BTN_A), &s), OM_OV_PAD | OM_OV_MOVED);   /* A: Back moves to C, named */
    CHECK_INT(o.moved, OM_ACT_BACK);
    CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_A); CHECK_INT(s.pad.btn[OM_ACT_BACK], OM_BTN_C);
    press(&o, OM_K_DOWN, &s);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                             /* Back onto B: Info home to C, silently */
    CHECK_INT(press(&o, OM_K_BTN(OM_BTN_B), &s), OM_OV_PAD);
    CHECK_INT(s.pad.btn[OM_ACT_BACK], OM_BTN_B); CHECK_INT(s.pad.btn[OM_ACT_INFO], OM_BTN_C);
    press(&o, OM_K_UP, &s);
    /* 2026-11-23: no Info row (C does nothing on the game list): row 2 is Favorite, the page has 7 actions + Reset */
    CHECK_INT(OM_OVC_COUNT, 8); CHECK_INT(om_ovc_act(1), OM_ACT_BACK); CHECK_INT(om_ovc_act(2), OM_ACT_FAV);
    CHECK_INT(om_ovc_act(6), OM_ACT_PGDN);
    press(&o, OM_K_DOWN, &s); press(&o, OM_K_DOWN, &s);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                             /* Favorite onto Y: Sort takes X */
    CHECK_INT(press(&o, OM_K_BTN(OM_BTN_Y), &s), OM_OV_PAD | OM_OV_MOVED);
    CHECK_INT(o.moved, OM_ACT_SORT);
    CHECK_INT(s.pad.btn[OM_ACT_FAV], OM_BTN_Y); CHECK_INT(s.pad.btn[OM_ACT_SORT], OM_BTN_X);
    CHECK_INT(press(&o, OM_K_A, &s), 0);
    CHECK_INT(press(&o, OM_K_BTN(OM_BTN_X), &s), OM_OV_PAD | OM_OV_MOVED);
    CHECK_INT(s.pad.btn[OM_ACT_FAV], OM_BTN_X); CHECK_INT(s.pad.btn[OM_ACT_SORT], OM_BTN_Y);
    press(&o, OM_K_UP, &s); press(&o, OM_K_UP, &s);
    CHECK_INT(press(&o, OM_K_B, &s) & OM_OV_CLOSED, 0);                  /* Back on the page never closes Settings */
    CHECK_INT(o.page, OM_OVP_MAIN); CHECK_INT(o.row, OM_OVR_CONTROLS);
    press(&o, OM_K_RIGHT, &s);
    CHECK_INT(o.page, OM_OVP_CONTROLS);
    for (i = 0; i < OM_OVC_COUNT + 3; i++) press(&o, OM_K_DOWN | OM_K_REP, &s);
    CHECK_INT(o.row, OM_OVC_RESET); CHECK_INT(o.top, 0);                 /* the whole page fits */
    press(&o, OM_K_DOWN, &s);                                            /* a fresh press wraps the page too */
    CHECK_INT(o.row, 0);
    press(&o, OM_K_UP, &s);
    CHECK_INT(o.row, OM_OVC_RESET);
    CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);                             /* already the defaults: no change */
    CHECK_INT(o.bind, 0);                                                /* and Reset all never waits */
    CHECK_INT(press(&o, OM_K_B, &s), 0);                                 /* Back: to the main page, on Controls */
    CHECK_INT(o.page, OM_OVP_MAIN); CHECK_INT(o.row, OM_OVR_CONTROLS); CHECK_INT(o.kind, OM_OV_SETTINGS);
    press(&o, OM_K_A, &s);                                               /* the mapped OK also enters */
    CHECK_INT(o.page, OM_OVP_CONTROLS);
    f = press(&o, OM_K_START, &s);                                       /* Start closes from any page */
    CHECK_INT(f, OM_OV_CLOSED | OM_OV_CHANGED); CHECK_INT(o.kind, OM_OV_NONE);
    om_overlay_open(&o, OM_OV_SETTINGS, 0, 2, -1, 0);
    CHECK_INT(o.page, OM_OVP_MAIN); CHECK_INT(o.top, 0); CHECK_INT(o.row, 0);   /* open resets the page */
    for (i = 0; i < 20; i++) press(&o, OM_K_UP | OM_K_REP, &s);
    CHECK_INT(o.row, 0); CHECK_INT(o.top, 0);
    {   /* a scrambled map: Reset all is still reachable with Start + D-pad alone (no face button pressed) */
        om_remap_assign(&s.pad, OM_ACT_OK, OM_BTN_Z);
        om_remap_assign(&s.pad, OM_ACT_BACK, OM_BTN_L);
        om_remap_assign(&s.pad, OM_ACT_PGDN, OM_BTN_A);
        press(&o, OM_K_UP, &s);                            /* wraps to the last row (About) */
        CHECK_INT(o.row, OM_OVR_ABOUT);
        press(&o, OM_K_UP, &s);                            /* onto Controls */
        press(&o, OM_K_RIGHT, &s);
        CHECK_INT(o.page, OM_OVP_CONTROLS);
        CHECK_INT(press(&o, OM_K_RIGHT, &s), 0);           /* Right on Play by mistake: Start gets out of the wait */
        CHECK_INT(press(&o, OM_K_START, &s), OM_OV_UNBIND);
        press(&o, OM_K_UP, &s);                            /* wraps to Reset all */
        CHECK_INT(press(&o, OM_K_RIGHT, &s), OM_OV_PAD);
        CHECK_INT(s.pad.btn[OM_ACT_OK], OM_BTN_A); CHECK_INT(s.pad.btn[OM_ACT_BACK], OM_BTN_B);
        CHECK_INT(s.pad.btn[OM_ACT_PGDN], OM_BTN_R);
        CHECK_INT(press(&o, OM_K_START, &s), OM_OV_CLOSED | OM_OV_CHANGED);
    }
    {   /* the overlay hints follow the map: each pair (0+1, 2+3) with every letter fits OV_HINT on one line */
        char h[OM_OVHINT_MAX];
        int w, b1, b2, worst = 0;
        om_remap m;
        om_remap_default(&m);
        om_ovhint_text(h, 0, &m); CHECK_STR(h, "L/R or A: change");
        om_ovhint_text(h, 1, &m); CHECK_STR(h, "\xC2\xB7 B/Start: close, save");
        om_ovhint_text(h, 2, &m); CHECK_STR(h, "L/R move \xC2\xB7 A toggle");
        om_ovhint_text(h, 3, &m); CHECK_STR(h, "\xC2\xB7 Z/B: close, apply");
        om_ovhint_text(h, 4, &m); CHECK_STR(h, "A/\xE2\x80\xBA set");     /* Controls: Back goes back, Start closes */
        om_ovhint_text(h, 5, &m); CHECK_STR(h, "\xC2\xB7 B back \xC2\xB7 ST close");
        om_remap_assign(&m, OM_ACT_OK, OM_BTN_B);
        om_ovhint_text(h, 0, &m); CHECK_STR(h, "L/R or B: change");
        om_ovhint_text(h, 1, &m); CHECK_STR(h, "\xC2\xB7 A/Start: close, save");
        om_ovhint_text(h, 4, &m); CHECK_STR(h, "B/\xE2\x80\xBA set");
        for (i = 0; i < OM_OVHINT_N; i += 2)
            for (b1 = 0; b1 < OM_BTN_COUNT; b1++)
                for (b2 = 0; b2 < OM_BTN_COUNT; b2++) {
                    int w0;
                    om_remap_default(&m);
                    om_remap_assign(&m, OM_ACT_OK, (uint8_t)b1);         /* each pair's OK letter */
                    om_remap_assign(&m, i == 2 ? OM_ACT_FILTER : OM_ACT_BACK, (uint8_t)b2);
                    om_ovhint_text(h, (uint8_t)i, &m);
                    w0 = om_uf_width(&om_face_small, h);
                    CHECK(w0 <= (i == 2 ? 96 : 80));                     /* ovdraw.c's hint slots (Controls: 0, 1) */
                    om_ovhint_text(h, (uint8_t)(i + 1), &m);
                    w = om_uf_width(&om_face_small, h);
                    CHECK(w <= (i == 2 ? 88 : 96));
                    w += w0 + 4;                                         /* drawn 4 px after the first */
                    if (w > worst) worst = w;
                    CHECK(w <= om_box_w(OM_B_OV_HINT));
                }
        CHECK(worst > 0);
    }
    return th_done("test_ovpages");
}
