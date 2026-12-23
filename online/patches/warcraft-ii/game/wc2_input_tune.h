/*
 * wc2_input_tune.h -- every HARDWARE-TUNING constant of the WC2 input devices (wc2_input.h). Nothing here is
 * measured on hardware yet: the docs/hardware-tests/wc2_rc.md "Input devices" section asks for the readings
 * that settle each one. Change a value here only; tests/test_wc2_input.py pins the shipped values
 * (tune.constants) so a change is deliberate.
 *
 * Included by wc2_input.h after the bit layout (WC2IN_B0_*) is defined.
 */
#ifndef WC2_INPUT_TUNE_H
#define WC2_INPUT_TUNE_H

/* -- Mouse movement encoding. Shipped: two's complement (the sign bit + the low 8 bits of a 9-bit value), as
 * Sega's own Sega's kit mouse samples decode it (EXAMPLES/PERIPHS/SOURCE/LIB/PPMSPR.C l.230-237 and SPAINT.C
 * l.262-269: `if (xSign) x -= (data ^ 0xff) ...`, a complement; review I1) and as the kit models it
 * (smpc_iodevice.c l.546-570). The SMPC manual's provisional Table 3.16 ("SATURN Mouse (Provisional Name)") calls
 * XD/YD an "absolute value" (sign + magnitude): with that, every slow move left or up would fling the cursor about
 * 255 counts the wrong way. Still to confirm on hardware: if slow left / up moves are wrong there, try
 * WC2IN_ENC_MANUAL. The same samples settle Y: a positive Y is up (WC2IN_MOUSE_Y_UP). */
#define WC2IN_MOUSE_ENC      WC2IN_ENC_TWOS
/* magnitude used when the X/Y Over bit is set (the manual: "255 exceeded") */
#define WC2IN_MOUSE_OVER     255u
/* gain: game delta = (counts << SHL) >> SHR, sign kept. One game delta = 4 cursor units = 1/8 of a map tile
 * (0x06048586: cursor += delta << 2; tile = cursor >> 5, 0x0602BC54). Shifts only (no multiply, D25). */
#define WC2IN_MOUSE_SHL      0u
#define WC2IN_MOUSE_SHR      0u
/* 1: a positive mouse Y means the mouse moved UP (the kit: accum_ydelta -= host dy); the game's Y grows down */
#define WC2IN_MOUSE_Y_UP     1u

/* -- Mouse buttons -> port-1 pad buttons (b0 bits, active low), mirroring the PC game (user decision
 * 2026-11-06). The pad has ONE context button, C (cooked 0x0200): in the pad handler 0x0602BA2C [S, 1.BIN] C with
 * no unit selected starts a drag box (pad_drag_start 0x06040E0C, i.e. click-select / drag-select); with a unit
 * selected and the cursor on ground, an enemy or a neutral target it issues the context order (packet_right_click
 * 0x06024E4C at 0x0602C066: move / attack / harvest); on an OWN unit it re-selects (0x0602C02A) -- the one place
 * it differs from the PC's right-click. B 0x0100 deselects all (0x0602C128), A 0x0400 opens the action menu.
 * So Left = C and Right = C (the same game button: the game decides from what is selected and what is under the
 * cursor), Middle = A, Start = Start, and Left+Right pressed together = B (deselect all; also on the pad's B). */
#define WC2IN_BTN_LEFT       WC2IN_B0_C
#define WC2IN_BTN_RIGHT      WC2IN_B0_C
#define WC2IN_BTN_MIDDLE     WC2IN_B0_A
#define WC2IN_BTN_START      WC2IN_B0_START
#define WC2IN_BTN_CHORD      WC2IN_B0_B      /* Left + Right together (replaces both) */
/* wc2-kbd2: in a menu / dialog / the stats screen (not the map) the RIGHT button alone is B (back / cancel), as
 * Left + Right is; Left stays C (select). 0 = Right is C everywhere (the match mapping). */
#define WC2IN_MENU_RIGHT_BACK 1u

/* -- 3D Control Pad, analog mode (ID 0x16): stick -> the four directions, triggers -> R / L. FLAGGED FOR
 * HARDWARE: centre 0x80, a direction when |axis - 0x80| > DEAD; Y: 1 = a high value is DOWN (the kit model,
 * unverified on hardware); a trigger presses R / L at >= TRIG_ON (the kit's 0x8E, its own comment: "may not be
 * right"). */
#define WC2IN_STICK_DEAD     48u
#define WC2IN_STICK_Y_DOWN_HIGH 1u
#define WC2IN_TRIG_ON        0x8Eu

/* -- cursor delta accumulator bound (longs; the consumer reads the low halfword, exts.w, 0x06048586) */
#define WC2IN_ACC_MAX        0x3FFF

#endif
