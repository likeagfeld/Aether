/*
 * wc2_input.h -- WarCraft II input devices, pure (docs/wc2/input-devices-design.md, user-approved; hooks in
 * port.c "Input devices"). Compiled for the SH-2 by port.c and natively by host_test/input_test.c. No hardware
 * access, no glue calls; the freestanding rules of glue/DESIGN.md (no '/', '%', variable shifts, signed right
 * shifts, struct copies) and no runtime multiply (D25). Every tuning constant is in wc2_input_tune.h.
 *
 * What it does. Before the game's port parser 0x06048338 runs (from the V-Blank-OUT stub, r4 = 0, and from the
 * per-frame pad routine 0x06048448, r4 = 1), wc2in_rewrite() edits the game's own copy of the SMPC peripheral
 * chunk (0x060FBD58, 32 B, written by the SMPC ISR 0x0604A860) IN PLACE, so every native consumer (cursor
 * acceleration, menus, button events, the A+B+C+Start check, the edge word) sees an ordinary digital pad:
 *   - MERGE: port 1 a digital / type-1 device, port 2 a Saturn mouse (status 0xF1, ID 0xE3): the mouse buttons
 *     are cleared into port-1 b0 (WC2IN_BTN_*; Left+Right together = WC2IN_BTN_CHORD), the movement is returned in dx / dy for the cursor delta
 *     accumulators (0x060D3088 / 0x060D308C), and port 2's status byte becomes 0xF0 (consumed: the second
 *     parse of the same delivery sees no mouse, so a reading counts once; the merged buttons stay in b0).
 *   - 3D: port 1 a 3D Control Pad in analog mode (ID 0x16: b0 b1 AX AY AR AL): rewritten to a digital pad
 *     (ID 0x02) with b0 = its D-pad and buttons AND the stick's directions (dead zone), b1 with R / L from the
 *     triggers; a port-2 mouse is merged first; the old axis bytes are cut off by 0xF0 at the new port-2 offset.
 *   - ALONE: port 1 empty (0xF0) with a mouse in port 2, or a mouse in port 1: a digital pad is synthesized in
 *     port 1 from the mouse buttons (the user approved "a mouse alone counts as a controller").
 *   - NONE: anything else is left byte-identical: a lone pad or 3D pad in digital mode, a multitap on either
 *     port (status 0x16 / 0x04), no device, a pad pulled with nothing else connected (native dialog 28).
 * A rewritten chunk is a fixed point: a second call changes nothing and returns no movement.
 *
 * Static facts (1.BIN at 0x06004000 / 2.BIN at 0x00200000, ORIGINAL images; tests/test_wc2_input.py
 * re-derives each one): the parser is held by exactly two words of 1.BIN, the pools 0x06048334 (sole loader
 * 0x06048324, the V-Blank-OUT stub) and 0x06048524 (sole loader 0x06048454, the per-frame routine), and by no
 * word of 2.BIN. The parser's only pool load of the SMPC buffer is 0x060FBD58 (0x0604833E); the decoder
 * 0x06048040 accepts types 0 and 1 (0x06048072-0x0604807E) and reads only b0 / b1 (raw = b0 << 8 | b1 & 0xF8).
 */
#ifndef WC2_INPUT_H
#define WC2_INPUT_H

#include "xb_types.h"

/* ---- addresses ---- */
#define WC2IN_A_PARSE    0x06048338UL   /* port parser (r4 = 0 VBL-OUT / 1 per frame) */
#define WC2IN_POOL_V     0x06048334UL   /* its pool in the V-Blank-OUT stub 0x06048324 */
#define WC2IN_LD_V       0x06048324UL
#define WC2IN_POOL_F     0x06048524UL   /* its pool in the per-frame pad routine 0x06048448 */
#define WC2IN_LD_F       0x06048454UL
#define WC2IN_A_PERIPH   0x060FBD58UL   /* peripheral chunk = SMPC buffer 0x060FBD38 + 32 (status chunk first) */
#define WC2IN_PERIPH_LEN 32u
#define WC2IN_A_DX       0x060D3088UL   /* cursor delta accumulators (long; consumer reads the low word) */
#define WC2IN_A_DY       0x060D308CUL

/* ---- SMPC control-mode bytes (SMPC_Manual.txt §3.3; SMPCDEF.H) ---- */
#define WC2IN_ST_DIRECT  0xF1u          /* port status: one device connected directly */
#define WC2IN_ST_NONE    0xF0u          /* port status: nothing connected */
#define WC2IN_ID_PAD     0x02u          /* Saturn standard pad (type 0, 2 bytes) */
#define WC2IN_ID_3D      0x16u          /* 3D Control Pad, analog mode (type 1, 6 bytes; kit model) */
#define WC2IN_ID_MOUSE   0xE3u          /* Saturn mouse (Table 3.16) */

/* b0 (1st data, active low: 0 = pressed) */
#define WC2IN_B0_RIGHT   0x80u
#define WC2IN_B0_LEFT    0x40u
#define WC2IN_B0_DOWN    0x20u
#define WC2IN_B0_UP      0x10u
#define WC2IN_B0_START   0x08u
#define WC2IN_B0_A       0x04u
#define WC2IN_B0_C       0x02u
#define WC2IN_B0_B       0x01u
#define WC2IN_COMBO      0x0Fu          /* A+B+C+Start: cooked 0x0F00, the soft-reset combo */
/* b1 (2nd data, active low) */
#define WC2IN_B1_R       0x80u
#define WC2IN_B1_L       0x08u
/* mouse 1st data (Table 3.16; buttons ACTIVE HIGH: 1 = pushed) */
#define WC2IN_M_YO       0x80u
#define WC2IN_M_XO       0x40u
#define WC2IN_M_YS       0x20u
#define WC2IN_M_XS       0x10u
#define WC2IN_M_START    0x08u
#define WC2IN_M_MIDDLE   0x04u
#define WC2IN_M_RIGHT    0x02u
#define WC2IN_M_LEFT     0x01u

#define WC2IN_ENC_MANUAL 0u             /* sign bit + magnitude (SMPC manual) */
#define WC2IN_ENC_TWOS   1u             /* sign bit + low 8 bits of a 9-bit two's complement (kit model) */

#define WC2IN_K_NONE     0u
#define WC2IN_K_MERGE    1u
#define WC2IN_K_3D       2u
#define WC2IN_K_ALONE    3u

#include "wc2_input_tune.h"

static inline s32 wc2in_gain_mag(u32 mag, u32 sign)
{
    mag = ((mag & 0xFFFFUL) << WC2IN_MOUSE_SHL) >> WC2IN_MOUSE_SHR;
    return sign ? -(s32)mag : (s32)mag;
}

/* THE mouse movement decode (one axis): flagged for hardware tuning (wc2_input_tune.h WC2IN_MOUSE_ENC) */
static inline s32 wc2in_axis_enc(u32 enc, u32 sign, u32 over, u32 mag)
{
    mag &= 0xFFu;
    if (over)
        return sign ? -(s32)WC2IN_MOUSE_OVER : (s32)WC2IN_MOUSE_OVER;
    if (enc == WC2IN_ENC_TWOS && sign)
        return (s32)mag - 256;
    return sign ? -(s32)mag : (s32)mag;
}

static inline s32 wc2in_axis(u32 sign, u32 over, u32 mag)
{
    return wc2in_axis_enc(WC2IN_MOUSE_ENC, sign, over, mag);
}

static inline s32 wc2in_gain(s32 d)
{
    u32 sign = d < 0 ? 1u : 0u;
    u32 mag = sign ? (u32)(-d) : (u32)d;
    return wc2in_gain_mag(mag, sign);
}

/* mouse buttons into port-1 b0; the mouse never completes A+B+C+Start (only the pad itself can) */
static inline u32 wc2in_mouse_b0(u32 b0, u32 flags)
{
    u32 m = 0u, out;
    if ((flags & (WC2IN_M_LEFT | WC2IN_M_RIGHT)) == (WC2IN_M_LEFT | WC2IN_M_RIGHT))
        m |= WC2IN_BTN_CHORD;
    else if (flags & WC2IN_M_LEFT)
        m |= WC2IN_BTN_LEFT;
    else if (flags & WC2IN_M_RIGHT)
        m |= WC2IN_BTN_RIGHT;
    if (flags & WC2IN_M_MIDDLE)
        m |= WC2IN_BTN_MIDDLE;
    if (flags & WC2IN_M_START)
        m |= WC2IN_BTN_START;
    out = b0 & ~m & 0xFFu;
    if ((out & WC2IN_COMBO) == 0u && (b0 & WC2IN_COMBO) != 0u)
        out = b0 & 0xFFu;
    return out;
}

/* the mouse buttons in a menu (wc2-kbd2): Right alone is B (back), i.e. read as the Left + Right chord. One
 * wc2in_mouse_b0 call site only (a second one is not inlined at -Os: a call inside the SR.I = 15 window) */
static inline u32 wc2in_menu_flags(u32 flags)
{
    if (WC2IN_MENU_RIGHT_BACK && (flags & (WC2IN_M_LEFT | WC2IN_M_RIGHT)) == WC2IN_M_RIGHT)
        flags |= WC2IN_M_LEFT;
    return flags;
}

/* 3D pad stick -> directions (active low), dead zone around 0x80 */
static inline u32 wc2in_stick_b0(u32 b0, u32 ax, u32 ay)
{
    const u32 hi = 0x80u + WC2IN_STICK_DEAD, lo = 0x80u - WC2IN_STICK_DEAD;
    ax &= 0xFFu;
    ay &= 0xFFu;
    if (ax > hi)
        b0 &= ~WC2IN_B0_RIGHT;
    else if (ax < lo)
        b0 &= ~WC2IN_B0_LEFT;
    if (ay > hi)
        b0 &= ~(WC2IN_STICK_Y_DOWN_HIGH ? WC2IN_B0_DOWN : WC2IN_B0_UP);
    else if (ay < lo)
        b0 &= ~(WC2IN_STICK_Y_DOWN_HIGH ? WC2IN_B0_UP : WC2IN_B0_DOWN);
    return b0 & 0xFFu;
}

/* 3D pad triggers -> R / L (override the report's digital R / L bits) */
static inline u32 wc2in_trig_b1(u32 b1, u32 ar, u32 al)
{
    b1 |= WC2IN_B1_R | WC2IN_B1_L;
    if ((ar & 0xFFu) >= WC2IN_TRIG_ON)
        b1 &= ~WC2IN_B1_R;
    if ((al & 0xFFu) >= WC2IN_TRIG_ON)
        b1 &= ~WC2IN_B1_L;
    return b1 & 0xFFu;
}

/* Rewrite the 32-byte peripheral chunk p in place; *dx / *dy = the mouse movement in game delta units (0 when
 * none). Returns WC2IN_K_*. Reads and writes stay inside p[0..WC2IN_PERIPH_LEN). menu = not the map (wc2-kbd2): the
 * mouse buttons as in a menu (wc2in_menu_flags). */
static inline u32 wc2in_rewrite_ctx(volatile u8 *p, s32 *dx, s32 *dy, u32 menu)
{
    u32 st1 = p[0], id1, kind, o2 = 1u, b0 = 0xFFu, b1 = 0xFFu, fl = 0u, mx = 0u, my = 0u, has_m = 0u;
    *dx = 0;
    *dy = 0;
    if (st1 == WC2IN_ST_NONE) {
        kind = WC2IN_K_ALONE;
    } else if (st1 == WC2IN_ST_DIRECT) {
        id1 = p[1];
        if (id1 == WC2IN_ID_MOUSE) {
            kind = WC2IN_K_ALONE;
            has_m = 1u;
            fl = p[2];
            mx = p[3];
            my = p[4];
        } else if ((id1 >> 4) == 1u && (id1 & 0x0Fu) >= 4u) {
            /* the analog family (type 1) with at least b0 b1 X Y: the 3D pad in analog mode is 0x16 (b0 b1 AX AY AR
             * AL) in the kit model; any other type-1 ID / size is converted the same way, since the real pad's
             * analog report is not measured on hardware (HW3: analog mode dead) */
            kind = WC2IN_K_3D;
            o2 = 2u + (id1 & 0x0Fu);
            b0 = wc2in_stick_b0(p[2], p[4], p[5]);
            b1 = (id1 & 0x0Fu) >= 6u ? wc2in_trig_b1(p[3], p[6], p[7]) : (u32)p[3];
        } else if ((id1 >> 4) <= 1u && (id1 & 0x0Fu) >= 2u) {
            kind = WC2IN_K_MERGE;
            o2 = 2u + (id1 & 0x0Fu);
            b0 = p[2];
            b1 = p[3];
        } else {
            return WC2IN_K_NONE;
        }
    } else {
        return WC2IN_K_NONE;
    }
    if (!has_m && o2 + 4u < WC2IN_PERIPH_LEN && p[o2] == WC2IN_ST_DIRECT && p[o2 + 1u] == WC2IN_ID_MOUSE) {
        has_m = 1u;
        fl = p[o2 + 2u];
        mx = p[o2 + 3u];
        my = p[o2 + 4u];
    }
    if (!has_m && kind != WC2IN_K_3D)
        return WC2IN_K_NONE;
    if (has_m) {
        s32 y;
        b0 = wc2in_mouse_b0(b0, menu ? wc2in_menu_flags(fl) : fl);
        *dx = wc2in_gain(wc2in_axis((fl & WC2IN_M_XS) ? 1u : 0u, (fl & WC2IN_M_XO) ? 1u : 0u, mx));
        y = wc2in_gain(wc2in_axis((fl & WC2IN_M_YS) ? 1u : 0u, (fl & WC2IN_M_YO) ? 1u : 0u, my));
        *dy = WC2IN_MOUSE_Y_UP ? -y : y;
    }
    if (kind == WC2IN_K_MERGE) {
        p[2] = (u8)b0;
        p[o2] = (u8)WC2IN_ST_NONE;
    } else {
        p[0] = (u8)WC2IN_ST_DIRECT;
        p[1] = (u8)WC2IN_ID_PAD;
        p[2] = (u8)b0;
        p[3] = (u8)b1;
        p[4] = (u8)WC2IN_ST_NONE;
    }
    return kind;
}

static inline u32 wc2in_rewrite(volatile u8 *p, s32 *dx, s32 *dy)
{
    return wc2in_rewrite_ctx(p, dx, dy, 0u);
}

/* add a movement to a cursor delta accumulator, saturating at +-WC2IN_ACC_MAX */
static inline s32 wc2in_acc_add(s32 acc, s32 d)
{
    s32 v = acc + d;
    if (v > WC2IN_ACC_MAX)
        v = WC2IN_ACC_MAX;
    if (v < -WC2IN_ACC_MAX)
        v = -WC2IN_ACC_MAX;
    return v;
}

/* the whole step on the game's bytes: rewrite, then add any movement to the accumulators (only when non-zero,
 * so an untouched chunk writes nothing at all). The caller makes it atomic against the SMPC ISR / VBL-OUT.
 * menu (wc2-kbd2): the mouse buttons as in a menu, and NO movement into the cursor: the vertical movement is returned
 * in *mdy instead (wc2_kbd.h wc2kb_fold turns it into D-pad steps); *mdy = 0 otherwise. */
static inline u32 wc2in_apply_ctx(volatile u8 *p, volatile s32 *ax, volatile s32 *ay, u32 menu, s32 *mdy)
{
    s32 dx, dy;
    u32 k = wc2in_rewrite_ctx(p, &dx, &dy, menu);
    *mdy = 0;
    if (menu) {
        *mdy = dy;
        return k;
    }
    if (dx)
        *ax = wc2in_acc_add(*ax, dx);
    if (dy)
        *ay = wc2in_acc_add(*ay, dy);
    return k;
}

static inline u32 wc2in_apply(volatile u8 *p, volatile s32 *ax, volatile s32 *ay)
{
    s32 mdy;
    return wc2in_apply_ctx(p, ax, ay, 0u, &mdy);
}

#endif
