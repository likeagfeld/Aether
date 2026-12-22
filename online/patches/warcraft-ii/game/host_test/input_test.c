/*
 * input_test.c -- host checks of wc2_input.h (WC2 input devices: port-2 mouse, mouse alone, 3D Control Pad
 * analog mode), compiled natively over the SAME header the SH-2 build uses. Every CHECK name is listed in
 * tests/test_wc2_input.py (the denominator), and every property group has a header mutation there that must
 * turn it RED.
 *
 * Buffer layout under test (docs/wc2/input-devices-design.md §1.1, §3.1): the 32-byte peripheral chunk the
 * SMPC ISR copies to 0x060FBD58. Port-1 status, then (if 0xF1) its ID and ID & 0x0F data bytes, then the
 * port-2 status at 2 + size (or at 1 when port 1 reads 0xF0).
 */
#include <stdio.h>
#include <string.h>
#include "wc2_input.h"

static int fails;
static unsigned long npass;
#define CHECK(name, cond) do { if (cond) { printf("PASS %s\n", name); npass++; } \
                               else { printf("FAIL %s\n", name); fails++; } } while (0)

#define GUARD 0x5Au
static u8 buf[WC2IN_PERIPH_LEN + 8];

/* fill the chunk with 0xEE filler (not a status or ID the code accepts) and 8 guard bytes after it */
static void blank(void)
{
    memset(buf, 0xEE, WC2IN_PERIPH_LEN);
    memset(buf + WC2IN_PERIPH_LEN, GUARD, 8);
}

static int guards_ok(void)
{
    unsigned i;
    for (i = 0; i < 8; i++)
        if (buf[WC2IN_PERIPH_LEN + i] != GUARD)
            return 0;
    return 1;
}

/* port 1 = digital pad ID 0x02 b0 b1; returns the port-2 offset */
static unsigned pad(u8 b0, u8 b1)
{
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = b0; buf[3] = b1;
    return 4u;
}

static void mouse_at(unsigned o, u8 flags, u8 x, u8 y)
{
    buf[o] = 0xF1; buf[o + 1] = 0xE3; buf[o + 2] = flags; buf[o + 3] = x; buf[o + 4] = y;
}

/* port 1 = 3D pad analog ID 0x16: b0 b1 AX AY AR AL; returns the port-2 offset */
static unsigned pad3d(u8 b0, u8 b1, u8 ax, u8 ay, u8 ar, u8 al)
{
    buf[0] = 0xF1; buf[1] = 0x16; buf[2] = b0; buf[3] = b1;
    buf[4] = ax; buf[5] = ay; buf[6] = ar; buf[7] = al;
    return 8u;
}

static u32 rw(s32 *dx, s32 *dy)
{
    *dx = 12345; *dy = 12345;               /* must be overwritten on every call */
    return wc2in_rewrite(buf, dx, dy);
}

/* b0 after the native decoder's view: the byte at +2 when port 1 is a direct device */
#define B0 (buf[2])
#define B1 (buf[3])

static void t_decode(void)
{
    CHECK("dec.manual_pos", wc2in_axis_enc(WC2IN_ENC_MANUAL, 0u, 0u, 5u) == 5 &&
          wc2in_axis_enc(WC2IN_ENC_MANUAL, 0u, 0u, 255u) == 255 && wc2in_axis_enc(WC2IN_ENC_MANUAL, 0u, 0u, 0u) == 0);
    CHECK("dec.manual_neg", wc2in_axis_enc(WC2IN_ENC_MANUAL, 1u, 0u, 5u) == -5 &&
          wc2in_axis_enc(WC2IN_ENC_MANUAL, 1u, 0u, 0xFFu) == -255 &&
          wc2in_axis_enc(WC2IN_ENC_MANUAL, 1u, 0u, 0u) == 0);
    CHECK("dec.twos", wc2in_axis_enc(WC2IN_ENC_TWOS, 0u, 0u, 5u) == 5 &&
          wc2in_axis_enc(WC2IN_ENC_TWOS, 1u, 0u, 0xFFu) == -1 &&
          wc2in_axis_enc(WC2IN_ENC_TWOS, 1u, 0u, 0xFBu) == -5 &&
          wc2in_axis_enc(WC2IN_ENC_TWOS, 1u, 0u, 0u) == -256);
    CHECK("dec.overflow", wc2in_axis_enc(WC2IN_ENC_MANUAL, 0u, 1u, 3u) == (s32)WC2IN_MOUSE_OVER &&
          wc2in_axis_enc(WC2IN_ENC_MANUAL, 1u, 1u, 3u) == -(s32)WC2IN_MOUSE_OVER &&
          wc2in_axis_enc(WC2IN_ENC_TWOS, 0u, 1u, 3u) == (s32)WC2IN_MOUSE_OVER &&
          wc2in_axis_enc(WC2IN_ENC_TWOS, 1u, 1u, 3u) == -(s32)WC2IN_MOUSE_OVER);
    /* review I1: Sega's mouse samples (PPMSPR.C l.230-237, SPAINT.C l.262-269) and the kit decode a sign-set
     * axis as a complement: the shipped decode is two's complement */
    CHECK("dec.default_twos", WC2IN_MOUSE_ENC == WC2IN_ENC_TWOS &&
          wc2in_axis(1u, 0u, 0xFFu) == -1 && wc2in_axis(0u, 0u, 7u) == 7);
    CHECK("dec.gain_identity", wc2in_gain(0) == 0 && wc2in_gain(7) == 7 && wc2in_gain(-7) == -7 &&
          wc2in_gain(255) == 255 && wc2in_gain(-255) == -255);
}

static void t_mouse(void)
{
    s32 dx, dy;
    u32 k;
    unsigned o, i;
    /* each mouse button alone, pad idle */
    static const u8 mbtn[4] = {WC2IN_M_LEFT, WC2IN_M_RIGHT, WC2IN_M_MIDDLE, WC2IN_M_START};
    static const u8 want[4] = {WC2IN_BTN_LEFT, WC2IN_BTN_RIGHT, WC2IN_BTN_MIDDLE, WC2IN_BTN_START};
    int ok = 1;
    for (i = 0; i < 4; i++) {
        blank(); o = pad(0xFF, 0xFF); mouse_at(o, mbtn[i], 0, 0);
        k = rw(&dx, &dy);
        if (k != WC2IN_K_MERGE || B0 != (u8)(0xFFu & ~(u32)want[i]) || B1 != 0xFF || buf[1] != 0x02 ||
            dx != 0 || dy != 0)
            ok = 0;
    }
    CHECK("mouse.buttons_each", ok);
    /* PC mapping (user decision 2026-11-06): Left = C (select / drag), Right = C (the context order),
     * Middle = A (action menu), Left+Right together = B (deselect all) */
    CHECK("mouse.map_pc", WC2IN_BTN_LEFT == WC2IN_B0_C && WC2IN_BTN_RIGHT == WC2IN_B0_C &&
          WC2IN_BTN_MIDDLE == WC2IN_B0_A && WC2IN_BTN_START == WC2IN_B0_START && WC2IN_BTN_CHORD == WC2IN_B0_B);
    blank(); o = pad(0xFF, 0xFF); mouse_at(o, WC2IN_M_LEFT | WC2IN_M_RIGHT, 0, 0);
    k = rw(&dx, &dy);
    ok = k == WC2IN_K_MERGE && B0 == (u8)(0xFFu & ~(u32)WC2IN_B0_B);
    blank(); o = pad(0xFF, 0xFF); mouse_at(o, WC2IN_M_LEFT | WC2IN_M_RIGHT | WC2IN_M_MIDDLE, 0, 0);
    (void)rw(&dx, &dy);
    CHECK("mouse.chord_lr_is_b", ok && B0 == (u8)(0xFFu & ~(u32)WC2IN_B0_B & ~(u32)WC2IN_B0_A));

    blank(); o = pad((u8)(0xFFu & ~(u32)WC2IN_B0_UP), 0x7F); mouse_at(o, WC2IN_M_LEFT, 0, 0);
    k = rw(&dx, &dy);
    CHECK("mouse.merge_keeps_pad", k == WC2IN_K_MERGE &&
          B0 == (u8)(0xFFu & ~(u32)WC2IN_B0_UP & ~(u32)WC2IN_BTN_LEFT) && B1 == 0x7F);

    /* the mouse alone must never complete A+B+C+Start (the soft-reset combo 0x0F00, 0x0604846A / 0x0604A9E0) */
    blank(); o = pad(0xFF, 0xFF);
    mouse_at(o, WC2IN_M_LEFT | WC2IN_M_RIGHT | WC2IN_M_MIDDLE | WC2IN_M_START, 0, 0);
    k = rw(&dx, &dy);
    ok = (B0 & 0x0Fu) != 0u;
    /* the pad holds Start + B, the mouse adds C (left) and A (middle): would complete the combo */
    blank(); o = pad((u8)(0xFFu & ~(u32)WC2IN_B0_START & ~(u32)WC2IN_B0_B), 0xFF);
    mouse_at(o, WC2IN_M_LEFT | WC2IN_M_MIDDLE, 0, 0);
    (void)rw(&dx, &dy);
    CHECK("mouse.combo_masked", ok && (B0 & 0x0Fu) != 0u &&
          B0 == (u8)(0xFFu & ~(u32)WC2IN_B0_START & ~(u32)WC2IN_B0_B));
    blank(); o = pad(0xF0, 0xFF); mouse_at(o, 0, 0, 0);
    (void)rw(&dx, &dy);
    ok = B0 == 0xF0;
    /* the pad alone holds A+B+C+Start while the mouse holds Left (C): the pad's own reset must stand -- and the
     * mouse's Left must not be dropped either (the mask exists only for combos the mouse would complete) */
    blank(); o = pad(0xF0, 0xFF); mouse_at(o, WC2IN_M_LEFT, 0, 0);
    (void)rw(&dx, &dy);
    ok = ok && B0 == 0xF0;
    /* the pad holds A+B+Start and the mouse adds Middle (A, already held): no combo is completed by the mouse */
    blank(); o = pad((u8)(0xFFu & ~(u32)WC2IN_B0_A & ~(u32)WC2IN_B0_B & ~(u32)WC2IN_B0_START), 0xFF);
    mouse_at(o, WC2IN_M_MIDDLE, 0, 0);
    (void)rw(&dx, &dy);
    ok = ok && B0 == (u8)(0xFFu & ~(u32)WC2IN_B0_A & ~(u32)WC2IN_B0_B & ~(u32)WC2IN_B0_START);
    /* the pad holds nothing combo-wise, the mouse adds Left: C is merged (the guard must not fire) */
    blank(); o = pad(0xFF, 0xFF); mouse_at(o, WC2IN_M_LEFT, 0, 0);
    (void)rw(&dx, &dy);
    CHECK("mouse.combo_pad_own", ok && B0 == (u8)(0xFFu & ~(u32)WC2IN_B0_C));

    blank(); o = pad(0xFF, 0xFF); mouse_at(o, 0, 10, 4);
    k = rw(&dx, &dy);
    CHECK("mouse.deltas", k == WC2IN_K_MERGE && dx == 10 && dy == (WC2IN_MOUSE_Y_UP ? -4 : 4));
    blank(); o = pad(0xFF, 0xFF); mouse_at(o, WC2IN_M_XS | WC2IN_M_YS, 0xFD, 0xF9);   /* device: x -3, y -7 */
    k = rw(&dx, &dy);
    CHECK("mouse.deltas_neg", k == WC2IN_K_MERGE && dx == -3 && dy == (WC2IN_MOUSE_Y_UP ? 7 : -7));
    blank(); o = pad(0xFF, 0xFF); mouse_at(o, WC2IN_M_XO | WC2IN_M_YO | WC2IN_M_YS, 1, 1);
    (void)rw(&dx, &dy);
    CHECK("mouse.overflow", dx == (s32)WC2IN_MOUSE_OVER &&
          dy == (WC2IN_MOUSE_Y_UP ? (s32)WC2IN_MOUSE_OVER : -(s32)WC2IN_MOUSE_OVER));

    /* review I1: slow moves left / up / left+down exactly as the device sends them (9-bit two's complement, +Y up)
     * must move the cursor a little the same way, never fling it to the edge */
    {
        static const int mv[4][2] = {{-1, 0}, {0, 1}, {-3, 3}, {-2, -5}};      /* device counts (x, +y = up) */
        unsigned n;
        ok = 1;
        for (n = 0; n < 4; n++) {
            int x = mv[n][0], y = mv[n][1];
            u8 fl = (u8)((x < 0 ? WC2IN_M_XS : 0) | (y < 0 ? WC2IN_M_YS : 0));
            blank(); o = pad(0xFF, 0xFF); mouse_at(o, fl, (u8)(x & 0xFF), (u8)(y & 0xFF));
            (void)rw(&dx, &dy);
            if (dx != x || dy != (WC2IN_MOUSE_Y_UP ? -y : y))
                ok = 0;
        }
        CHECK("mouse.device_slow_moves", ok);
    }

    /* consumed once: the parser runs twice per frame on one delivery (0x06048324 VBL-OUT, 0x06048454 per frame) */
    {
        u8 snap[WC2IN_PERIPH_LEN];
        blank(); o = pad(0xFF, 0xFF); mouse_at(o, WC2IN_M_MIDDLE, 9, 9);
        (void)rw(&dx, &dy);
        memcpy(snap, buf, sizeof snap);
        k = rw(&dx, &dy);
        CHECK("mouse.consumed_once", k == WC2IN_K_NONE && dx == 0 && dy == 0 && !memcmp(snap, buf, sizeof snap) &&
              B0 == (u8)(0xFFu & ~(u32)WC2IN_BTN_MIDDLE));
    }

    /* the port-2 offset follows the port-1 ID's size nibble (type 0 / type 1 devices) */
    {
        static const u8 ids[] = {0x02, 0x03, 0x12, 0x13, 0x0F};
        ok = 1;
        for (i = 0; i < sizeof ids; i++) {
            unsigned sz = ids[i] & 0x0Fu;
            blank(); buf[0] = 0xF1; buf[1] = ids[i]; buf[2] = 0xFF; buf[3] = 0xFF;
            mouse_at(2u + sz, 0, 2, 0);
            k = rw(&dx, &dy);
            if (k != WC2IN_K_MERGE || dx != 2 || buf[1] != ids[i])
                ok = 0;
        }
        CHECK("mouse.port2_offset", ok && guards_ok());
    }

    /* unplugged mouse / something else in port 2: byte-identical */
    {
        u8 snap[WC2IN_PERIPH_LEN];
        blank(); o = pad(0xAB, 0xF7); buf[o] = 0xF0;
        memcpy(snap, buf, sizeof snap);
        k = rw(&dx, &dy);
        ok = k == WC2IN_K_NONE && dx == 0 && dy == 0 && !memcmp(snap, buf, sizeof snap);
        blank(); o = pad(0xAB, 0xF7); buf[o] = 0xF1; buf[o + 1] = 0x02; buf[o + 2] = 0x00; buf[o + 3] = 0x00;
        memcpy(snap, buf, sizeof snap);
        k = rw(&dx, &dy);
        CHECK("mouse.unplug_untouched", ok && k == WC2IN_K_NONE && !memcmp(snap, buf, sizeof snap));
    }
}

static void t_alone(void)
{
    s32 dx, dy;
    u32 k;
    u8 snap[WC2IN_PERIPH_LEN];
    /* X / Y chosen 0xF1 / 0xE3: once port 1 is synthesized, the stale bytes at the new port-2 offset 4 would read
     * as a phantom mouse unless they are cut off */
    blank(); buf[0] = 0xF0; mouse_at(1, WC2IN_M_LEFT, 0xF1, 0xE3);
    k = rw(&dx, &dy);
    CHECK("alone.port1_empty", k == WC2IN_K_ALONE && buf[0] == 0xF1 && buf[1] == 0x02 &&
          B0 == (u8)(0xFFu & ~(u32)WC2IN_BTN_LEFT) && B1 == 0xFF && buf[4] == 0xF0 && dx == 0xF1 &&
          dy == (WC2IN_MOUSE_Y_UP ? -0xE3 : 0xE3));
    memcpy(snap, buf, sizeof snap);
    k = rw(&dx, &dy);
    CHECK("alone.idempotent", k == WC2IN_K_NONE && dx == 0 && dy == 0 && !memcmp(snap, buf, sizeof snap));

    blank(); buf[0] = 0xF1; buf[1] = 0xE3; buf[2] = WC2IN_M_RIGHT | WC2IN_M_XS; buf[3] = 0xFC; buf[4] = 0;
    buf[5] = 0xF1; buf[6] = 0x02; buf[7] = 0x00; buf[8] = 0x00;        /* a pad in port 2: never parsed natively */
    k = rw(&dx, &dy);
    CHECK("alone.port1_mouse", k == WC2IN_K_ALONE && buf[0] == 0xF1 && buf[1] == 0x02 &&
          B0 == (u8)(0xFFu & ~(u32)WC2IN_BTN_RIGHT) && B1 == 0xFF && buf[4] == 0xF0 && dx == -4 && dy == 0);

    blank(); buf[0] = 0xF0; buf[1] = 0xF0;
    memcpy(snap, buf, sizeof snap);
    k = rw(&dx, &dy);
    CHECK("alone.both_empty", k == WC2IN_K_NONE && !memcmp(snap, buf, sizeof snap) && dx == 0 && dy == 0);
}

static void t_3d(void)
{
    s32 dx, dy;
    u32 k;
    unsigned v;
    int ok;
    u8 snap[WC2IN_PERIPH_LEN];
    const u32 dirs = WC2IN_B0_RIGHT | WC2IN_B0_LEFT | WC2IN_B0_DOWN | WC2IN_B0_UP;

    /* dead zone: |v - 0x80| <= WC2IN_STICK_DEAD gives no direction, one more gives it */
    ok = 1;
    for (v = 0x80u - WC2IN_STICK_DEAD; v <= 0x80u + WC2IN_STICK_DEAD; v++) {
        blank(); (void)pad3d(0xFF, 0xFF, (u8)v, (u8)v, 0, 0); buf[8] = 0xF0;
        (void)rw(&dx, &dy);
        if ((B0 & dirs) != dirs)
            ok = 0;
    }
    blank(); (void)pad3d(0xFF, 0xFF, (u8)(0x80u + WC2IN_STICK_DEAD + 1u), 0x80, 0, 0); buf[8] = 0xF0;
    (void)rw(&dx, &dy);
    if ((B0 & dirs) != (dirs & ~(u32)WC2IN_B0_RIGHT))
        ok = 0;
    blank(); (void)pad3d(0xFF, 0xFF, 0x80, (u8)(0x80u - WC2IN_STICK_DEAD - 1u), 0, 0); buf[8] = 0xF0;
    (void)rw(&dx, &dy);
    if ((B0 & dirs) != (dirs & ~(u32)WC2IN_B0_UP))
        ok = 0;
    CHECK("stick.dead_zone", ok);

    {
        static const u8 ax[4] = {0xFF, 0x00, 0x80, 0x80}, ay[4] = {0x80, 0x80, 0xFF, 0x00};
        u32 want[4];
        unsigned i;
        want[0] = WC2IN_B0_RIGHT; want[1] = WC2IN_B0_LEFT;
        want[2] = WC2IN_STICK_Y_DOWN_HIGH ? WC2IN_B0_DOWN : WC2IN_B0_UP;
        want[3] = WC2IN_STICK_Y_DOWN_HIGH ? WC2IN_B0_UP : WC2IN_B0_DOWN;
        ok = 1;
        for (i = 0; i < 4; i++) {
            blank(); (void)pad3d(0xFF, 0xFF, ax[i], ay[i], 0, 0); buf[8] = 0xF0;
            k = rw(&dx, &dy);
            if (k != WC2IN_K_3D || (B0 & dirs) != (dirs & ~want[i]) || dx != 0 || dy != 0)
                ok = 0;
        }
        blank(); (void)pad3d(0xFF, 0xFF, 0x00, 0xFF, 0, 0); buf[8] = 0xF0;
        (void)rw(&dx, &dy);
        CHECK("stick.each_dir", ok && (B0 & (WC2IN_B0_LEFT | WC2IN_B0_DOWN | WC2IN_B0_UP | WC2IN_B0_RIGHT)) ==
              (WC2IN_STICK_Y_DOWN_HIGH ? (WC2IN_B0_RIGHT | WC2IN_B0_UP) : (WC2IN_B0_RIGHT | WC2IN_B0_DOWN)));
    }

    /* the D-pad and the buttons of the analog report are kept (stick centred) */
    blank(); (void)pad3d((u8)(0xFFu & ~(u32)WC2IN_B0_UP & ~(u32)WC2IN_B0_C), (u8)(0xFFu & ~0x40u), 0x80, 0x80, 0, 0);
    buf[8] = 0xF0;
    k = rw(&dx, &dy);
    CHECK("dpad.analog_kept", k == WC2IN_K_3D && B0 == (u8)(0xFFu & ~(u32)WC2IN_B0_UP & ~(u32)WC2IN_B0_C) &&
          (B1 & 0x70u) == 0x30u);

    /* triggers -> R / L, overriding the digital R / L bits of the analog report */
    blank(); (void)pad3d(0xFF, 0xFF, 0x80, 0x80, (u8)WC2IN_TRIG_ON, 0); buf[8] = 0xF0;
    (void)rw(&dx, &dy);
    ok = (B1 & WC2IN_B1_R) == 0u && (B1 & WC2IN_B1_L) != 0u;
    blank(); (void)pad3d(0xFF, 0xFF, 0x80, 0x80, 0, 0xFF); buf[8] = 0xF0;
    (void)rw(&dx, &dy);
    ok = ok && (B1 & WC2IN_B1_R) != 0u && (B1 & WC2IN_B1_L) == 0u;
    blank(); (void)pad3d(0xFF, 0x00, 0x80, 0x80, (u8)(WC2IN_TRIG_ON - 1u), (u8)(WC2IN_TRIG_ON - 1u)); buf[8] = 0xF0;
    (void)rw(&dx, &dy);
    CHECK("trig.r_l", ok && (B1 & (WC2IN_B1_R | WC2IN_B1_L)) == (WC2IN_B1_R | WC2IN_B1_L) && (B1 & 0x70u) == 0u);

    /* rewritten to the digital pad the decoder handles on hardware (ID 0x02), port 2 neutral at its new offset */
    blank(); (void)pad3d(0xFF, 0xFF, 0x80, 0x80, 0, 0); buf[8] = 0xF0;
    k = rw(&dx, &dy);
    CHECK("analog.id_rewritten", k == WC2IN_K_3D && buf[0] == 0xF1 && buf[1] == 0x02 && buf[4] == 0xF0 &&
          guards_ok());
    /* idempotent, and the old axis bytes can never read as a phantom port-2 mouse */
    blank(); (void)pad3d(0xFF, 0xFF, 0xF1, 0xE3, 0x10, 0x7F); buf[8] = 0xF0;
    (void)rw(&dx, &dy);
    memcpy(snap, buf, sizeof snap);
    k = rw(&dx, &dy);
    CHECK("analog.idempotent", k == WC2IN_K_NONE && dx == 0 && dy == 0 && !memcmp(snap, buf, sizeof snap));
    /* 3D pad in port 1 and a mouse in port 2 together */
    blank(); (void)pad3d(0xFF, 0xFF, 0xFF, 0x80, 0, 0); mouse_at(8, WC2IN_M_LEFT, 5, 0);
    k = rw(&dx, &dy);
    CHECK("analog.with_mouse", k == WC2IN_K_3D && dx == 5 &&
          B0 == (u8)(0xFFu & ~(u32)WC2IN_B0_RIGHT & ~(u32)WC2IN_BTN_LEFT) && buf[4] == 0xF0);
    /* any type-1 (analog family) report with axes is converted, not only ID 0x16: the real 3D pad's analog ID / size
     * is not measured on hardware (HW3 analog mode was dead), so an ID or length differing from the kit model must
     * still give the D-pad, the stick and the buttons */
    {
        int ok2 = 1;
        /* 0x15 (5 bytes: b0 b1 X Y Z), stick right; port 2 at 2 + 5 = 7 */
        blank(); buf[0] = 0xF1; buf[1] = 0x15; buf[2] = (u8)(0xFFu & ~(u32)WC2IN_B0_C); buf[3] = 0xFF;
        buf[4] = 0xFF; buf[5] = 0x80; buf[6] = 0x80; buf[7] = 0xF0;
        k = rw(&dx, &dy);
        if (k != WC2IN_K_3D || buf[1] != 0x02 || B0 != (u8)(0xFFu & ~(u32)WC2IN_B0_C & ~(u32)WC2IN_B0_RIGHT) ||
            buf[4] != 0xF0)
            ok2 = 0;
        memcpy(snap, buf, sizeof snap);
        if (rw(&dx, &dy) != WC2IN_K_NONE || memcmp(snap, buf, sizeof snap))
            ok2 = 0;
        /* 0x18 (8 bytes), stick up, both triggers, a mouse in port 2 at 2 + 8 = 10 */
        blank(); buf[0] = 0xF1; buf[1] = 0x18; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x80; buf[5] = 0x00;
        buf[6] = 0xFF; buf[7] = 0xFF; buf[8] = 0x80; buf[9] = 0x80; mouse_at(10, 0, 3, 0);
        k = rw(&dx, &dy);
        if (k != WC2IN_K_3D || buf[1] != 0x02 || dx != 3 ||
            (B0 & WC2IN_B0_UP) != 0u || (B1 & (WC2IN_B1_R | WC2IN_B1_L)) != 0u)
            ok2 = 0;
        /* 0x13 (3 bytes: b0 b1 + one axis) is too short for a stick: it stays a native merge-only device */
        blank(); buf[0] = 0xF1; buf[1] = 0x13; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0xFF; buf[5] = 0xF0;
        memcpy(snap, buf, sizeof snap);
        if (rw(&dx, &dy) != WC2IN_K_NONE || memcmp(snap, buf, sizeof snap))
            ok2 = 0;
        /* 4- and 5-byte type-1 reports have no trigger bytes: b1 is the device's own digital R X Y Z L (the Mission
         * Stick 0x15 = b0 b1 X Y Z, SMPCDEF.H l.79), so it is passed through unchanged -- forcing R / L released
         * would break a real device's shoulder buttons. "R / L read as held" is covered only for >= 6 bytes. */
        blank(); buf[0] = 0xF1; buf[1] = 0x14; buf[2] = 0xFF; buf[3] = 0x77; buf[4] = 0x80; buf[5] = 0x80; buf[6] = 0xF0;
        (void)rw(&dx, &dy);
        if (B1 != 0x77)
            ok2 = 0;
        blank(); buf[0] = 0xF1; buf[1] = 0x15; buf[2] = 0xFF; buf[3] = 0x37; buf[4] = 0x80; buf[5] = 0x80; buf[6] = 0x80;
        buf[7] = 0xF0;
        (void)rw(&dx, &dy);
        if (B1 != 0x37)
            ok2 = 0;
        CHECK("analog.any_type1", ok2);
    }
    /* digital mode (ID 0x02) is native: untouched */
    blank(); (void)pad(0xEF, 0xFF); buf[4] = 0xF0;
    memcpy(snap, buf, sizeof snap);
    k = rw(&dx, &dy);
    CHECK("analog.digital_mode_native", k == WC2IN_K_NONE && !memcmp(snap, buf, sizeof snap));
}

static void t_nodev_tap(void)
{
    s32 dx, dy;
    u32 k;
    u8 snap[WC2IN_PERIPH_LEN];
    int ok;
    memset(buf, 0xFF, WC2IN_PERIPH_LEN); memset(buf + WC2IN_PERIPH_LEN, GUARD, 8);
    memcpy(snap, buf, sizeof snap);
    k = rw(&dx, &dy);
    ok = k == WC2IN_K_NONE && dx == 0 && dy == 0 && !memcmp(snap, buf, sizeof snap) && guards_ok();
    /* a port-1 device the decoder rejects (type >= 2, e.g. 0x34; ID 0xFF) with a mouse in port 2: untouched */
    blank(); buf[0] = 0xF1; buf[1] = 0x34; buf[2] = 0xFF; buf[3] = 0xFF; mouse_at(6, WC2IN_M_LEFT, 1, 1);
    memcpy(snap, buf, sizeof snap);
    k = rw(&dx, &dy);
    ok = ok && k == WC2IN_K_NONE && !memcmp(snap, buf, sizeof snap);
    blank(); buf[0] = 0xF1; buf[1] = 0xFF; mouse_at(17, WC2IN_M_LEFT, 1, 1);
    memcpy(snap, buf, sizeof snap);
    k = rw(&dx, &dy);
    CHECK("nodev.ff", ok && k == WC2IN_K_NONE && !memcmp(snap, buf, sizeof snap));

    /* 6P multitap on port 1 (status 0x16), a mouse in sub-port 1 and a pad after it: untouched */
    blank(); buf[0] = 0x16; buf[1] = 0xE3; buf[2] = WC2IN_M_LEFT; buf[3] = 9; buf[4] = 9; buf[5] = 0x02;
    buf[6] = 0xFF; buf[7] = 0xFF; buf[8] = 0xFF; buf[9] = 0xFF; buf[10] = 0xFF; buf[11] = 0xFF;
    memcpy(snap, buf, sizeof snap);
    k = rw(&dx, &dy);
    {
        int ok = k == WC2IN_K_NONE && dx == 0 && dy == 0 && !memcmp(snap, buf, sizeof snap);
        /* SEGA tap (status 0x04) */
        blank(); buf[0] = 0x04; buf[1] = 0xE3; buf[2] = 0; buf[3] = 1; buf[4] = 1;
        memcpy(snap, buf, sizeof snap);
        k = rw(&dx, &dy);
        ok = ok && k == WC2IN_K_NONE && !memcmp(snap, buf, sizeof snap);
        /* 6P multitap whose first bytes happen to read F1 E3 (a would-be port-2 mouse at offset 1): untouched */
        blank(); buf[0] = 0x16; buf[1] = 0xF1; buf[2] = 0xE3; buf[3] = WC2IN_M_LEFT; buf[4] = 4; buf[5] = 4;
        memcpy(snap, buf, sizeof snap);
        k = rw(&dx, &dy);
        ok = ok && k == WC2IN_K_NONE && dx == 0 && !memcmp(snap, buf, sizeof snap);
        /* a pad in port 1 and a multitap in port 2 (a mouse inside it): untouched */
        blank(); (void)pad(0xFF, 0xFF); buf[4] = 0x16; buf[5] = 0xE3; buf[6] = WC2IN_M_LEFT; buf[7] = 3; buf[8] = 3;
        memcpy(snap, buf, sizeof snap);
        k = rw(&dx, &dy);
        CHECK("tap.untouched", ok && k == WC2IN_K_NONE && !memcmp(snap, buf, sizeof snap));
    }
}

static void t_acc(void)
{
    CHECK("acc.add", wc2in_acc_add(10, -3) == 7 && wc2in_acc_add(-10, 4) == -6 && wc2in_acc_add(0, 0) == 0);
    CHECK("acc.saturate", wc2in_acc_add(WC2IN_ACC_MAX - 4, 100) == WC2IN_ACC_MAX &&
          wc2in_acc_add(-WC2IN_ACC_MAX + 4, -100) == -WC2IN_ACC_MAX &&
          wc2in_acc_add(WC2IN_ACC_MAX + 50, 0) == WC2IN_ACC_MAX && WC2IN_ACC_MAX == 0x3FFF);
}

static void t_apply(void)
{
    s32 ax = 100, ay = -100;
    u8 snap[WC2IN_PERIPH_LEN];
    u32 k;
    unsigned o;
    blank(); o = pad(0xFF, 0xFF); mouse_at(o, WC2IN_M_XS, 0xF9, 2);                    /* device: x -7 */
    k = wc2in_apply(buf, &ax, &ay);
    CHECK("apply.adds", k == WC2IN_K_MERGE && ax == 93 && ay == (WC2IN_MOUSE_Y_UP ? -102 : -98) &&
          wc2in_apply(buf, &ax, &ay) == WC2IN_K_NONE && ax == 93);
    blank(); o = pad(0xFF, 0xFF); buf[o] = 0xF0;
    memcpy(snap, buf, sizeof snap);
    ax = 0x7FFF0000L; ay = 5;               /* out-of-range: an untouched chunk must not even rewrite these */
    k = wc2in_apply(buf, &ax, &ay);
    CHECK("apply.untouched_no_write", k == WC2IN_K_NONE && ax == 0x7FFF0000L && ay == 5 &&
          !memcmp(snap, buf, sizeof snap));
}

static void t_const(void)
{
    CHECK("tune.constants", WC2IN_STICK_DEAD == 48u && WC2IN_TRIG_ON == 0x8Eu && WC2IN_MOUSE_SHL == 0u &&
          WC2IN_MOUSE_SHR == 0u && WC2IN_MOUSE_Y_UP == 1u && WC2IN_STICK_Y_DOWN_HIGH == 1u &&
          WC2IN_MOUSE_OVER == 255u);
    CHECK("addr.constants", WC2IN_A_PERIPH == 0x060FBD58UL && WC2IN_PERIPH_LEN == 32u &&
          WC2IN_A_DX == 0x060D3088UL && WC2IN_A_DY == 0x060D308CUL && WC2IN_A_PARSE == 0x06048338UL &&
          WC2IN_POOL_V == 0x06048334UL && WC2IN_POOL_F == 0x06048524UL);
}

int main(int argc, char **argv)
{
    (void)argc; (void)argv;
    t_decode();
    t_mouse();
    t_alone();
    t_3d();
    t_nodev_tap();
    t_acc();
    t_apply();
    t_const();
    printf("STAT checks=%lu fails=%d\n", npass + (unsigned long)fails, fails);
    printf("RESULT %s\n", fails ? "FAIL" : "PASS");
    return 0;
}
