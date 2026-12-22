/*
 * wc2_kbd_tune.h -- every HARDWARE-TUNING value of the WC2 keyboard (wc2_kbd.h). The key numbers, the repeat
 * behaviour and the two-presses-in-one-read behaviour were MEASURED on the emulator (the modem kit's core,
 * mednafen_saturn_libretro.dll, IODevice_Keyboard; build/sim/wc2_kbd/kbd_measure.py run m1, 2026-11-06), not on a real
 * Saturn keyboard: docs/hardware-tests/wc2_rc.md "Keyboard + multitap" asks for the readings that confirm each one.
 * Change a value here only; tests/test_wc2_kbd.py pins the shipped values (tune.constants).
 *
 * Measured on the kit (m1): a make shows in exactly ONE delivery (k3 0x0E), a break in one (0x07), else 0x06 with the
 * last key number still in k4; a held key repeats its make after 24 frames (400 ms) and then every 2 frames (33 ms),
 * with no break in between; two keys pressed in the same frame arrive one per delivery (queued, not dropped).
 */
#ifndef WC2_KBD_TUNE_H
#define WC2_KBD_TUNE_H

/* 0: a repeated make (the key already held) posts no event, so a held letter / speed key acts once per press.
 * 1: every repeat posts the key again (PC typematic). Scrolling never depends on it (it reads the held state). */
#define WC2KB_REPEAT_EVENTS  0u
/* F10 -> a Start press on port 1 held for this many SMPC deliveries (the pause menu, as the pad's Start) */
#define WC2KB_START_PULSE    3u
/* scrolling: one map cell at once, then one every SCROLL_EVERY per-frame pad-routine calls while held */
#define WC2KB_SCROLL_EVERY   4u
/* the tap counts as pulled after this many FRESH peripheral chunks in a row without it (wc2_kbd.h "fresh") */
#define WC2KB_ABSENT_FRESH   2u
/* post a key event only while the game's event queue (16 entries) holds fewer than this many */
#define WC2KB_POST_QMAX      12u
/* a hotkey that finds the selection not yet folded in (sgbStatusChange) is retried on this many later frames */
#define WC2KB_DEFER_MAX      4u

/* ---- key numbers (kit core, US 101-key layout; set-2 style). The arrows also drive the k1 level bits. ---- */
#define WC2KB_KEY_UP       0x89u
#define WC2KB_KEY_DOWN     0x8Au
#define WC2KB_KEY_LEFT     0x86u
#define WC2KB_KEY_RIGHT    0x8Du
#define WC2KB_KEY_KP8      0x75u
#define WC2KB_KEY_KP2      0x72u
#define WC2KB_KEY_KP4      0x6Bu
#define WC2KB_KEY_KP6      0x74u
#define WC2KB_KEY_KP7      0x6Cu
#define WC2KB_KEY_KP9      0x7Du
#define WC2KB_KEY_KP1      0x69u
#define WC2KB_KEY_KP3      0x7Au
#define WC2KB_KEY_KPPLUS   0x79u
#define WC2KB_KEY_KPMINUS  0x7Bu
#define WC2KB_KEY_MINUS    0x4Eu
#define WC2KB_KEY_EQUALS   0x55u
#define WC2KB_KEY_SLASH    0x4Au
#define WC2KB_KEY_ESC      0x76u
#define WC2KB_KEY_F1       0x05u
#define WC2KB_KEY_F2       0x06u
#define WC2KB_KEY_F3       0x04u
#define WC2KB_KEY_F4       0x0Cu
#define WC2KB_KEY_F5       0x03u
#define WC2KB_KEY_F7       0x83u
#define WC2KB_KEY_F8       0x0Au
#define WC2KB_KEY_F9       0x01u
#define WC2KB_KEY_F10      0x09u
#define WC2KB_KEY_F11      0x78u
#define WC2KB_KEY_F12      0x07u
#define WC2KB_KEY_LSHIFT   0x12u
#define WC2KB_KEY_RSHIFT   0x59u
#define WC2KB_KEY_LCTRL    0x14u
#define WC2KB_KEY_RCTRL    0x18u
#define WC2KB_KEY_LALT     0x11u
#define WC2KB_KEY_RALT     0x17u
/* wc2-kbd2: the keys that act as pad buttons (menus, dialogs, the stats screen, and a match with no pad / mouse).
 * Kit core numbers (core-source/input.c ss_keyboard_map), measured on the direct-port runs d1 / d2 (build/sim/wc2_kbd2) */
#define WC2KB_KEY_ENTER    0x5Au
#define WC2KB_KEY_KPENTER  0x19u
#define WC2KB_KEY_SPACE    0x29u
#define WC2KB_KEY_TAB      0x0Du
#define WC2KB_KEY_PGUP     0x8Bu
#define WC2KB_KEY_PGDN     0x8Cu
/* the keyboard as a pad (b0 / b1 bits, active low, wc2_input.h): Enter / keypad Enter / Space = C (confirm), Esc = B
 * (back, not in a match: there Esc is the hotkey Cancel), Tab = A, F10 = Start, Page Up / Page Down = L / R; the
 * arrows are the D-pad (the k1 level bits) */
#define WC2KB_PB_CONFIRM   WC2IN_B0_C
#define WC2KB_PB_BACK      WC2IN_B0_B
#define WC2KB_PB_TAB       WC2IN_B0_A
#define WC2KB_PB_START     WC2IN_B0_START
#define WC2KB_PB1_PGUP     WC2IN_B1_L
#define WC2KB_PB1_PGDN     WC2IN_B1_R
/* the mouse in a menu: vertical motion folded into D-pad Up / Down pulses. One step per MENU_STEP counts (game delta
 * units, wc2_input_tune.h gain), held for MENU_PULSE fresh deliveries, then MENU_GAP released (a separate edge for the
 * menu code), so at most one step per (PULSE + GAP) deliveries; at most one step stays queued after the mouse stops.
 * FLAGGED FOR HARDWARE: the real mouse resolution is not measured (sheet 17d / 18c). */
#define WC2KB_MENU_STEP    24
#define WC2KB_MENU_PULSE   2u
#define WC2KB_MENU_GAP     4u
/* letters a..z (wc2_kbd.h wc2kb_ascii) */
#define WC2KB_LETTERS    { 0x1C, 0x32, 0x21, 0x23, 0x24, 0x2B, 0x34, 0x33, 0x43, 0x3B, 0x42, 0x4B, 0x3A, \
                           0x31, 0x44, 0x4D, 0x15, 0x2D, 0x1B, 0x2C, 0x3C, 0x2A, 0x1D, 0x22, 0x35, 0x1A }

#endif
