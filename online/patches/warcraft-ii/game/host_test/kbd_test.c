/*
 * kbd_test.c -- host checks of wc2_kbd.h (WC2 keyboard + mouse on a port-2 6P multitap), compiled natively over the
 * SAME header the SH-2 build uses. Every CHECK name is listed in tests/test_wc2_kbd.py (the denominator), and every
 * property group has a header mutation there that must turn it RED.
 *
 * Device bytes are the layout MEASURED on the kit core (build/sim/wc2_kbd/m1/FINDINGS.txt), written here from this
 * file's own constants, never from wc2_kbd.h:
 *   F1 02 b0 b1 | 16 | 34 k1 k2 k3 k4 | E3 fl x y | FF FF FF FF
 *   k3: 0x0E make, 0x07 break, 0x06 no event; k4 persists after the event; k1 level bits (active low)
 *   Up 0x10 Down 0x20 Left 0x40 Right 0x80, Esc 0x08 (Start), C 0x02 ...
 * and, for a keyboard plugged DIRECTLY into a port (wc2-kbd2, build/sim/wc2_kbd2 runs d1 / d2 / d3, kit core with
 * both multitap options off):
 *   port 1: F1 34 k1 k2 k3 k4 | <port 2>          port 2: <port 1> | F1 34 k1 k2 k3 k4
 */
#include <stdio.h>
#include <string.h>

/* game-memory reads of the resolver go through this seam: a fake image at FAKE_BASE */
#define FAKE_BASE 0x06100000UL
#define FAKE_SIZE 0x1000u
static unsigned char fake[FAKE_SIZE];
#define WC2KB_MEM8(a) (fake[((unsigned long)(a) - FAKE_BASE) & (FAKE_SIZE - 1u)])

#include "wc2_input.h"
#include "wc2_kbd.h"

static int fails;
static unsigned long npass;
#define CHECK(name, cond) do { if (cond) { printf("PASS %s\n", name); npass++; } \
                               else { printf("FAIL %s\n", name); fails++; } } while (0)

#define GUARD 0x5Au
static u8 buf[WC2IN_PERIPH_LEN + 8];
static wc2kb_t S;

/* measured device constants (kit core, m1) -- independent of wc2_kbd.h */
enum { MK = 0x0E, BK = 0x07, IDLE = 0x06,
       C_UP = 0x89, C_DOWN = 0x8A, C_LEFT = 0x86, C_RIGHT = 0x8D, C_KP8 = 0x75, C_KP2 = 0x72, C_KP4 = 0x6B,
       C_KP6 = 0x74, C_KP7 = 0x6C, C_KP9 = 0x7D, C_KP1 = 0x69, C_KP3 = 0x7A, C_ESC = 0x76, C_F10 = 0x09, C_F1 = 0x05,
       C_F2 = 0x06, C_F3 = 0x04, C_F4 = 0x0C, C_F5 = 0x03, C_F7 = 0x83, C_F8 = 0x0A, C_F9 = 0x01, C_F11 = 0x78,
       C_F12 = 0x07, C_LCTRL = 0x14, C_RCTRL = 0x18, C_LSHIFT = 0x12, C_RSHIFT = 0x59, C_LALT = 0x11, C_RALT = 0x17,
       C_A = 0x1C, C_C = 0x21, C_X = 0x22, C_Q = 0x15, C_R = 0x2D, C_O = 0x44, C_S = 0x1B, C_M = 0x3A, C_T = 0x2C,
       C_H = 0x33, C_Z = 0x1A, C_MINUS = 0x4E, C_EQUALS = 0x55, C_KPPLUS = 0x79, C_KPMINUS = 0x7B, C_SLASH = 0x4A,
       C_1 = 0x16, C_9 = 0x46, C_0 = 0x45, C_ENTER = 0x5A, C_TAB = 0x0D, C_SPACE = 0x29, C_KPENTER = 0x19,
       C_PGUP = 0x8B, C_PGDN = 0x8C, C_B = 0x32 };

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

/* port 1 = digital pad, then a 6P tap at 4 holding a keyboard (slot 1) and a mouse (slot 2), 4 empty */
static unsigned kb1 = 0xFF, kb2 = 0xF8;
static void tap_full(u8 b0, u8 b1, u8 k3, u8 k4, u8 fl, u8 mx, u8 my)
{
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = b0; buf[3] = b1;
    buf[4] = 0x16;
    buf[5] = 0x34; buf[6] = (u8)kb1; buf[7] = (u8)kb2; buf[8] = k3; buf[9] = k4;
    buf[10] = 0xE3; buf[11] = fl; buf[12] = mx; buf[13] = my;
    buf[14] = 0xFF; buf[15] = 0xFF; buf[16] = 0xFF; buf[17] = 0xFF;
}

static u32 cnt = 100;
/* one fresh SMPC delivery of a full tap + the hook's steps, as port.c runs them */
static u32 deliver(u8 k3, u8 k4)
{
    s32 dx, dy;
    u32 t;
    cnt += 2;
    tap_full(0xFF, 0xFF, k3, k4, 0x00, 0, 0);
    t = wc2kb_tap(&S, buf, cnt);
    (void)wc2in_rewrite(buf, &dx, &dy);
    wc2kb_inject(&S, buf);
    (void)dx;
    (void)dy;
    return t;
}

/* port.c's whole per-delivery step (wc2_in_step) on buf: walk, rewrite / merge, menu fold, inject */
static s32 ACCX, ACCY;
static u32 step_all(void)
{
    s32 mdy = 0;
    u32 t = wc2kb_tap(&S, buf, cnt);
    (void)wc2in_apply_ctx(buf, &ACCX, &ACCY, !S.map, &mdy);
    wc2kb_fold(&S, mdy, WC2KB_T_FRESHLY(t));
    wc2kb_inject(&S, buf);
    return t;
}

static void press(u8 code) { (void)deliver(MK, code); }
static void release(u8 code) { (void)deliver(BK, code); }
static void reset(void) { memset(&S, 0, sizeof S); kb1 = 0xFF; kb2 = 0xF8; }

static u32 pop(void)
{
    u32 ev = 0xFFFFFFFFUL;
    if (!wc2kb_pop(&S, &ev))
        return 0xFFFFFFFFUL;
    return ev;
}

static u32 nqueued(void) { return (u32)(u8)(S.wr - S.rd); }

static void t_tap(void)
{
    s32 dx, dy;
    u32 t, k, i;
    u8 snap[WC2IN_PERIPH_LEN];

    /* pad + tap: the tap is found at 4, its mouse rewritten as a direct port-2 mouse, the keyboard decoded */
    reset();
    cnt += 2;
    tap_full(0xFF, 0xFF, MK, C_A, 0x01, 5, 3);
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.layout_pad", t == WC2KB_T_FRESH && buf[4] == 0xF1 && buf[5] == 0xE3 && buf[6] == 0x01 &&
          buf[7] == 5 && buf[8] == 3 && pop() == C_A && guards_ok());
    k = wc2in_rewrite(buf, &dx, &dy);
    CHECK("tap.mouse_merges", k == WC2IN_K_MERGE && (buf[2] & WC2IN_B0_C) == 0 && dx == 5 && dy == -3 &&
          buf[4] == 0xF0);

    /* 3D pad analog in port 1: port 2 at 8 */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x16; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x80; buf[5] = 0x80; buf[6] = 0; buf[7] = 0;
    buf[8] = 0x16; buf[9] = 0x34; buf[10] = 0xFF; buf[11] = 0xF8; buf[12] = MK; buf[13] = C_C;
    buf[14] = 0xE3; buf[15] = 0x02; buf[16] = 0; buf[17] = 0; buf[18] = 0xFF; buf[19] = 0xFF; buf[20] = 0xFF;
    buf[21] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    k = wc2in_rewrite(buf, &dx, &dy);
    CHECK("tap.layout_3d", t == WC2KB_T_FRESH && pop() == C_C && k == WC2IN_K_3D && buf[1] == 0x02 &&
          (buf[2] & WC2IN_B0_C) == 0 && buf[4] == 0xF0 && guards_ok());

    /* port 1 empty: port 2 at 1; mouse in the tap -> ALONE synthesizes a port-1 pad */
    reset();
    blank();
    buf[0] = 0xF0; buf[1] = 0x16; buf[2] = 0x34; buf[3] = 0xFF; buf[4] = 0xF8; buf[5] = IDLE; buf[6] = 0x00;
    buf[7] = 0xE3; buf[8] = 0x01; buf[9] = 0; buf[10] = 0; buf[11] = 0xFF; buf[12] = 0xFF; buf[13] = 0xFF;
    buf[14] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    k = wc2in_rewrite(buf, &dx, &dy);
    CHECK("tap.layout_alone", t == WC2KB_T_FRESH && k == WC2IN_K_ALONE && buf[0] == 0xF1 && buf[1] == 0x02 &&
          (buf[2] & WC2IN_B0_C) == 0 && nqueued() == 0);

    /* keyboard alone with port 1 empty (in a port-2 tap): a digital pad IS synthesized in port 1 (wc2-kbd2: dialog 28
     * only with no device at all) */
    reset();
    blank();
    buf[0] = 0xF0; buf[1] = 0x16; buf[2] = 0x34; buf[3] = 0xFF; buf[4] = 0xF8; buf[5] = IDLE; buf[6] = 0x00;
    buf[7] = 0xFF; buf[8] = 0xFF; buf[9] = 0xFF; buf[10] = 0xFF; buf[11] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    k = wc2in_rewrite(buf, &dx, &dy);
    wc2kb_inject(&S, buf);
    CHECK("tap.kb_alone_pad", t == WC2KB_T_FRESH && k == WC2IN_K_NONE && buf[0] == 0xF1 && buf[1] == 0x02 &&
          buf[2] == 0xFF && buf[3] == 0xFF && buf[4] == 0xF0 && S.kb_where == WC2KB_W_P2TAP);

    /* a 6P multitap in PORT 1 holding a pad then a keyboard (wc2-kbd2: walked like port 2's): the pad becomes a
     * direct port-1 pad, the keyboard is decoded */
    reset();
    blank();
    buf[0] = 0x16; buf[1] = 0x02; buf[2] = 0x7F; buf[3] = 0xFF; buf[4] = 0x34; buf[5] = 0xFF; buf[6] = 0xF8;
    buf[7] = MK; buf[8] = C_A; buf[9] = 0xFF; buf[10] = 0xFF; buf[11] = 0xFF; buf[12] = 0xFF; buf[13] = 0xF0;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.port1_tap_walked", t == WC2KB_T_FRESH && buf[0] == 0xF1 && buf[1] == 0x02 && buf[2] == 0x7F &&
          buf[3] == 0xFF && buf[4] == 0xF0 && pop() == C_A && S.kb_where == WC2KB_W_P1TAP && S.pad && guards_ok());

    /* any other port-1 status (a SEGA tap 0x04, an unknown byte): untouched, no state */
    reset();
    blank();
    buf[0] = 0x04; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16; buf[5] = 0x34;
    memcpy(snap, buf, sizeof snap);
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.port1_other_untouched", t == WC2KB_T_NONE && memcmp(snap, buf, sizeof snap) == 0 && S.taps == 0);

    /* pad + nothing in port 2: byte-identical, no state written */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0xF0;
    memcpy(snap, buf, sizeof snap);
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    /* only the glue's freshness mark (byte 30, beyond every port-1 / port-2 byte the game parses) may change */
    CHECK("tap.no_tap_untouched", t != WC2KB_T_FRESH && memcmp(snap, buf, 30) == 0 && buf[31] == snap[31] &&
          buf[30] == WC2KB_SEEN && nqueued() == 0);

    /* once per delivery: the second parse of the SAME delivery changes nothing and queues nothing */
    reset();
    cnt += 2;
    tap_full(0xFF, 0xFF, MK, C_A, 0, 0, 0);
    (void)wc2kb_tap(&S, buf, cnt);
    (void)wc2in_rewrite(buf, &dx, &dy);
    memcpy(snap, buf, sizeof snap);
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.once", t == WC2KB_T_STALE && memcmp(snap, buf, sizeof snap) == 0 && nqueued() == 1);

    /* review advice 1: the STATUS chunk of the next delivery has landed (counter + 1) but the peripheral chunk is
     * still the consumed one: no release, no state change */
    reset();
    press(C_LSHIFT);
    memcpy(snap, buf, sizeof snap);
    t = wc2kb_tap(&S, buf, cnt + 1);
    CHECK("tap.stale_no_release", t == WC2KB_T_STALE && wc2kb_mods(&S) == 0x02u && S.releases == 0);

    /* kbd2 (paired run): in a match the peripheral chunk is fresh only about every second frame while the status
     * chunk still moves the ISR counter, so the counter alone said "pulled" between two taps and dropped the held
     * Shift / Ctrl. However far the counter runs, STALE chunks never release. */
    reset();
    press(C_LSHIFT);
    for (k = 0; k < 40; k++)
        t = wc2kb_tap(&S, buf, cnt + 2u * k);
    CHECK("tap.absent_needs_fresh", t == WC2KB_T_STALE && wc2kb_mods(&S) == 0x02u && S.releases == 0);

    /* a processed tap chunk is marked, so the further parse calls of the SAME delivery (port 2 now consumed) are
     * stale, never "a fresh chunk without the tap": the held Shift survives any number of them (review M-2) */
    reset();
    press(C_LSHIFT);
    k = (u32)(buf[30] == WC2KB_SEEN);              /* marked by the tap delivery itself (final review m-1) */
    for (i = 0; i < 6; i++)
        t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.marked_after_walk", k && t == WC2KB_T_STALE && wc2kb_mods(&S) == 0x02u && S.releases == 0 &&
          buf[30] == WC2KB_SEEN);

    /* final review m-1: a 3D pad in port 1 (port 2 at 8) and a full tap -- two 3D pads and a digital pad ahead of
     * the keyboard -- put the keyboard's k4 (the key number) ON byte 30, the glue's mark. The mark must be written
     * after the record is read, or the key number reads 0x5A: the real key's make is lost and its break never
     * matches (a stuck key) */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x16; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x80; buf[5] = 0x80; buf[6] = 0; buf[7] = 0;
    buf[8] = 0x16;
    buf[9] = 0x16; buf[10] = 0xFF; buf[11] = 0xFF; buf[12] = 0x80; buf[13] = 0x80; buf[14] = 0; buf[15] = 0;
    buf[16] = 0x16; buf[17] = 0xFF; buf[18] = 0xFF; buf[19] = 0x80; buf[20] = 0x80; buf[21] = 0; buf[22] = 0;
    buf[23] = 0x02; buf[24] = 0xFF; buf[25] = 0xFF;
    buf[26] = 0x34; buf[27] = 0xFF; buf[28] = 0xF8; buf[29] = MK; buf[30] = C_C;
    buf[31] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.kb_spans_mark", t == WC2KB_T_FRESH && pop() == C_C && wc2kb_held(&S, C_C) && !wc2kb_held(&S, 0x5A) &&
          buf[30] == WC2KB_SEEN && buf[8] == 0xF0 && guards_ok());

    /* the same layout with the mouse's y ON byte 30: dy must be the device's, not 0x5A (an upward drift) */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x16; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x80; buf[5] = 0x80; buf[6] = 0; buf[7] = 0;
    buf[8] = 0x16;
    buf[9] = 0x16; buf[10] = 0xFF; buf[11] = 0xFF; buf[12] = 0x80; buf[13] = 0x80; buf[14] = 0; buf[15] = 0;
    buf[16] = 0x16; buf[17] = 0xFF; buf[18] = 0xFF; buf[19] = 0x80; buf[20] = 0x80; buf[21] = 0; buf[22] = 0;
    buf[23] = 0x02; buf[24] = 0xFF; buf[25] = 0xFF;
    buf[26] = 0xFF;
    buf[27] = 0xE3; buf[28] = 0x00; buf[29] = 4; buf[30] = 0x00;
    buf[31] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.mouse_spans_mark", t == WC2KB_T_NOKB && buf[8] == 0xF1 && buf[9] == 0xE3 && buf[10] == 0x00 &&
          buf[11] == 4 && buf[12] == 0x00 && buf[30] == WC2KB_SEEN && nqueued() == 0 && guards_ok());

    /* a bailed tap chunk is marked too: its further parse calls are stale, never "fresh without the tap", so two
     * of them can never release the held Shift */
    reset();
    press(C_LSHIFT);
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16; buf[5] = 0x0F;   /* unknown size */
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    k = (u32)(t == WC2KB_T_BAIL && buf[30] == WC2KB_SEEN);
    for (i = 0; i < 4u; i++)
        t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.bail_marked", k && t == WC2KB_T_STALE && wc2kb_mods(&S) == 0x02u && S.releases == 0);

    /* the tap pulled: WC2KB_ABSENT_FRESH fresh deliveries with no 0x16 -> everything released */
    reset();
    press(C_LSHIFT);
    kb1 = 0xBF;                                   /* Left arrow level bit held */
    press(C_LEFT);
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0xF0;
    t = wc2kb_tap(&S, buf, cnt + 2);
    k = (u32)S.releases;
    blank();                                      /* the next FRESH delivery, still no tap */
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0xF0;
    t = wc2kb_tap(&S, buf, cnt + 4);
    CHECK("tap.absent_release", k == 0 && t == WC2KB_T_ABSENT && wc2kb_mods(&S) == 0 && S.dirs == 0 &&
          S.releases == 1 && S.start_pulse == 0);

    /* empty connectors (0xFF) are skipped: keyboard in slot 4 */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16;
    buf[5] = 0xFF; buf[6] = 0xFF; buf[7] = 0xFF; buf[8] = 0x34; buf[9] = 0xFF; buf[10] = 0xF8; buf[11] = MK;
    buf[12] = C_C; buf[13] = 0xFF; buf[14] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.empty_slots", t == WC2KB_T_FRESH && pop() == C_C && buf[4] == 0xF0);

    /* a pad in slot 1 before the keyboard: walked past by its size */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16;
    buf[5] = 0x02; buf[6] = 0x00; buf[7] = 0x00; buf[8] = 0x34; buf[9] = 0xFF; buf[10] = 0xF8; buf[11] = MK;
    buf[12] = C_A; buf[13] = 0xFF; buf[14] = 0xFF; buf[15] = 0xFF; buf[16] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.walk_sizes", t == WC2KB_T_FRESH && pop() == C_A);

    /* an extension-size / UNKNOWN record: bail, the 0x16 is destroyed, nothing used */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16;
    buf[5] = 0xF3; buf[6] = 0x00; buf[7] = 0x00; buf[8] = 0x00;          /* UNKNOWN, MD-PID 3 */
    buf[9] = 0x34; buf[10] = 0xFF; buf[11] = 0xF8; buf[12] = MK; buf[13] = C_A;
    buf[14] = 0xFF; buf[15] = 0xFF; buf[16] = 0xFF; buf[17] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.bail_unknown", t == WC2KB_T_BAIL && nqueued() == 0 && buf[4] == 0xF0 && S.releases == 0);

    /* records running past the 32-byte chunk: bail, no write past the chunk */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16;
    buf[5] = 0x1E; buf[20] = 0x1E; buf[21] = 0xEE;   /* 15-byte devices: 5+16 = 21, 21+16 = 37 > 32 */
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.bail_overflow", t == WC2KB_T_BAIL && nqueued() == 0 && guards_ok());

    /* tap with only a mouse: the keyboard's held state is released, the mouse is rewritten */
    reset();
    press(C_LCTRL);
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16;
    buf[5] = 0xE3; buf[6] = 0x02; buf[7] = 0; buf[8] = 0; buf[9] = 0xFF; buf[10] = 0xFF; buf[11] = 0xFF;
    buf[12] = 0xFF; buf[13] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    k = (u32)(t == WC2KB_T_NOKB && wc2kb_mods(&S) == 0x04u && buf[4] == 0xF1 && buf[5] == 0xE3 && buf[6] == 0x02);
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16;
    buf[5] = 0xE3; buf[6] = 0x02; buf[7] = 0; buf[8] = 0; buf[9] = 0xFF; buf[10] = 0xFF; buf[11] = 0xFF;
    buf[12] = 0xFF; buf[13] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("tap.mouse_only", k && t == WC2KB_T_ABSENT && wc2kb_mods(&S) == 0 && S.mouse && buf[4] == 0xF1 &&
          buf[5] == 0xE3);

    /* tap with only a keyboard: port 2 becomes 0xF0 (no phantom mouse) */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0x16;
    buf[5] = 0x34; buf[6] = 0xFF; buf[7] = 0xF8; buf[8] = IDLE; buf[9] = 0x00; buf[10] = 0xFF; buf[11] = 0xFF;
    buf[12] = 0xFF; buf[13] = 0xFF; buf[14] = 0xFF;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    k = wc2in_rewrite(buf, &dx, &dy);
    CHECK("tap.kb_only", t == WC2KB_T_FRESH && buf[4] == 0xF0 && k == WC2IN_K_NONE);
}

static void t_kb(void)
{
    u32 i, a, b;

    reset();
    press(C_A);
    CHECK("kb.make_event", pop() == C_A && pop() == 0xFFFFFFFFUL);
    release(C_A);
    CHECK("kb.break_clears", nqueued() == 0 && !wc2kb_held(&S, C_A));
    (void)deliver(IDLE, C_A);                     /* k4 persists without make/break */
    (void)deliver(IDLE, C_A);
    CHECK("kb.no_event_idle", nqueued() == 0);
    press(C_A);
    (void)pop();
    press(C_A);                                   /* typematic repeat: a make while held */
    press(C_A);
    CHECK("kb.repeat_ignored", nqueued() == 0 && wc2kb_held(&S, C_A));
    release(C_A);

    reset();
    press(C_LCTRL);
    press(C_C);
    CHECK("kb.mods_ctrl", pop() == (0x0400u | C_C) && nqueued() == 0);
    release(C_C);
    release(C_LCTRL);
    press(C_RSHIFT);
    press(C_F2);
    a = pop();
    release(C_RSHIFT);
    press(C_LSHIFT);
    press(C_LALT);
    press(C_RCTRL);
    press(C_F3);
    b = pop();
    CHECK("kb.mods_each", a == (0x0100u | C_F2) && b == (0x0E00u | C_F3) && nqueued() == 0);

    reset();
    kb1 = 0xFF & ~0x40u & ~0x10u;                 /* Left + Up held (level bits) */
    (void)deliver(IDLE, 0x00);
    CHECK("kb.dirs_level", S.dirs == (WC2IN_B0_LEFT | WC2IN_B0_UP));
    kb1 = 0xFF & ~0x02u & ~0x04u & ~0x08u;        /* the keyboard's emulated C / Z(A) / Esc(Start) bits */
    (void)deliver(IDLE, 0x00);
    CHECK("kb.dirs_only", S.dirs == 0);

    reset();
    press(C_F10);
    CHECK("kb.f10_pulse", nqueued() == 0 && S.start_pulse != 0);

    reset();
    press(0xC5);
    CHECK("kb.code_bound", nqueued() == 0);

    reset();
    for (i = 0; i < 20; i++) {
        press((u8)(0x20 + i));
        release((u8)(0x20 + i));
    }
    CHECK("kb.ring_full", nqueued() == 16 && S.drops == 4 && pop() == 0x20);

    reset();
    press(C_A);
    press(C_C);
    CHECK("kb.queue_order", pop() == C_A && pop() == C_C);
}

static void t_inj(void)
{
    u32 i, n;
    s32 dx, dy;

    reset();
    S.map = 1;
    press(C_F10);
    n = 0;
    for (i = 0; i < 10; i++) {
        (void)deliver(IDLE, C_F10);
        if ((buf[2] & WC2IN_B0_START) == 0)
            n++;
    }
    CHECK("inj.start_pulse", n == WC2KB_START_PULSE - 1 && (buf[2] & WC2IN_B0_START));

    reset();
    S.map = 1;
    press(C_LALT);
    CHECK("inj.alt_r", (buf[3] & WC2IN_B1_R) == 0 && (buf[3] & WC2IN_B1_L));
    reset();
    S.map = 1;
    press(C_RSHIFT);
    CHECK("inj.shift_l", (buf[3] & WC2IN_B1_L) == 0 && (buf[3] & WC2IN_B1_R));
    press(C_RALT);
    CHECK("inj.both_none", (buf[3] & (WC2IN_B1_L | WC2IN_B1_R)) == (WC2IN_B1_L | WC2IN_B1_R));

    /* the pad holds A+B+C: an injected Start must not complete the soft-reset combo */
    reset();
    S.map = 1;
    press(C_F10);
    cnt += 2;
    tap_full(0xFF & ~(WC2IN_B0_A | WC2IN_B0_B | WC2IN_B0_C), 0xFF, IDLE, C_F10, 0, 0, 0);
    (void)wc2kb_tap(&S, buf, cnt);
    (void)wc2in_rewrite(buf, &dx, &dy);
    wc2kb_inject(&S, buf);
    CHECK("inj.combo_guard", (buf[2] & WC2IN_B0_START) != 0 && (buf[2] & WC2IN_B0_A) == 0);

    /* port 1 empty and the keyboard gone (released): nothing synthesized, nothing injected (dialog 28 native) */
    reset();
    S.map = 1;
    press(C_LALT);
    wc2kb_release(&S);
    S.map = 0;                                    /* a menu step pending: still nothing written without a pad */
    S.mpulse = 2;
    S.mdir = WC2IN_B0_DOWN;
    blank();
    buf[0] = 0xF0; buf[1] = 0xF0;
    wc2kb_inject(&S, buf);
    CHECK("inj.not_pad", buf[0] == 0xF0 && buf[1] == 0xF0 && buf[2] == 0xEE && buf[3] == 0xEE);

    reset();
    S.map = 1;
    press(C_LALT);
    {
        u8 s1[4];
        memcpy(s1, buf, 4);
        wc2kb_inject(&S, buf);
        CHECK("inj.idempotent", memcmp(s1, buf, 4) == 0);
    }

    reset();
    S.map = 1;
    press(C_LSHIFT);
    cnt += 2;
    tap_full(0xFF & ~WC2IN_B0_UP, 0xFF & ~0x40u, IDLE, C_LSHIFT, 0, 0, 0);
    (void)wc2kb_tap(&S, buf, cnt);
    (void)wc2in_rewrite(buf, &dx, &dy);
    wc2kb_inject(&S, buf);
    CHECK("inj.pad_kept", (buf[2] & WC2IN_B0_UP) == 0 && (buf[3] & 0x40u) == 0 && (buf[3] & WC2IN_B1_L) == 0);

    /* the keyboard's emulated pad bits (Z = A, C = C, X = B, Esc = Start, Q/E = R/L) are never merged */
    reset();
    kb1 = 0xFF & ~0x0Fu;
    kb2 = 0x08;
    (void)deliver(IDLE, 0x00);
    CHECK("inj.kb_bits_not_merged", buf[2] == 0xFF && buf[3] == 0xFF);
}

static void t_scroll(void)
{
    s32 dx, dy;
    u32 i, steps;

    reset();
    kb1 = 0xFF & ~0x80u;                          /* Right held */
    (void)deliver(IDLE, C_RIGHT);
    CHECK("scroll.arrows", wc2kb_scroll(&S, &dx, &dy) == 1 && dx == 1 && dy == 0);
    kb1 = 0xFF & ~0x10u & ~0x40u;                 /* Up + Left */
    (void)deliver(IDLE, C_LEFT);
    S.scroll_t = 0;
    CHECK("scroll.diagonal", wc2kb_scroll(&S, &dx, &dy) == 1 && dx == -1 && dy == -1);

    reset();
    {
        static const u8 kp[8] = { C_KP8, C_KP2, C_KP4, C_KP6, C_KP7, C_KP9, C_KP1, C_KP3 };
        static const s8 ex[8] = { 0, 0, -1, 1, -1, 1, -1, 1 }, ey[8] = { -1, 1, 0, 0, -1, -1, 1, 1 };
        int ok = 1;
        for (i = 0; i < 8; i++) {
            reset();
            press(kp[i]);
            if (wc2kb_scroll(&S, &dx, &dy) != 1 || dx != ex[i] || dy != ey[i])
                ok = 0;
        }
        CHECK("scroll.numpad", ok);
    }

    reset();
    press(C_KP6);
    steps = 0;
    for (i = 0; i < 4u * WC2KB_SCROLL_EVERY; i++)
        steps += wc2kb_scroll(&S, &dx, &dy);
    CHECK("scroll.rate", steps == 4);

    reset();
    press(C_KP6);
    release(C_KP6);
    CHECK("scroll.stops", wc2kb_scroll(&S, &dx, &dy) == 0 && dx == 0 && dy == 0);
}

/* ---- wc2-kbd2: every device layout, from the MEASURED direct-port layouts (F1 34 k1 k2 k3 k4) and the m1 tap layout ---- */
static void kbd_rec(u32 at, u8 k3, u8 k4)
{
    buf[at] = 0x34; buf[at + 1u] = (u8)kb1; buf[at + 2u] = (u8)kb2; buf[at + 3u] = k3; buf[at + 4u] = k4;
}

static void t_lay(void)
{
    u32 t;
    u8 snap[WC2IN_PERIPH_LEN];

    /* (a) keyboard directly in PORT 2 (status F1, ID 34), pad in port 1: works as in the tap; port 2 consumed */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0xF1; kbd_rec(5, MK, C_M);
    cnt += 2;
    t = step_all();
    CHECK("lay.p2_direct_kbd", t == WC2KB_T_FRESH && pop() == C_M && S.kbd && S.kb_where == WC2KB_W_P2 && S.pad &&
          !S.mouse && buf[0] == 0xF1 && buf[1] == 0x02 && buf[2] == 0xFF && buf[3] == 0xFF && buf[4] == 0xF0 &&
          guards_ok());

    /* (b) keyboard directly in PORT 1, nothing else: a digital pad is synthesized for the native parser */
    reset();
    blank();
    buf[0] = 0xF1; kbd_rec(1, MK, C_S); buf[6] = 0xF0;
    cnt += 2;
    t = step_all();
    CHECK("lay.p1_direct_kbd_alone", t == WC2KB_T_FRESH && pop() == C_S && S.kb_where == WC2KB_W_P1 && !S.pad &&
          !S.mouse && buf[0] == 0xF1 && buf[1] == 0x02 && buf[2] == 0xFF && buf[3] == 0xFF && buf[4] == 0xF0 &&
          guards_ok());

    /* (b2) the keyboard in a PORT-1 tap, nothing else */
    reset();
    blank();
    buf[0] = 0x16; buf[1] = 0xFF; kbd_rec(2, MK, C_A); buf[7] = 0xFF; buf[8] = 0xFF; buf[9] = 0xFF; buf[10] = 0xFF;
    buf[11] = 0xF0;
    cnt += 2;
    t = step_all();
    CHECK("lay.p1_tap_kbd_alone", t == WC2KB_T_FRESH && pop() == C_A && S.kb_where == WC2KB_W_P1TAP &&
          buf[0] == 0xF1 && buf[1] == 0x02 && buf[2] == 0xFF && buf[4] == 0xF0 && guards_ok());

    /* (c) mouse + keyboard in a port-2 tap, NO pad in port 1: the mouse synthesizes the pad, the keyboard is read */
    reset();
    blank();
    buf[0] = 0xF0; buf[1] = 0x16; kbd_rec(2, MK, C_B); buf[7] = 0xE3; buf[8] = 0x01; buf[9] = 4; buf[10] = 0;
    buf[11] = 0xFF; buf[12] = 0xFF; buf[13] = 0xFF; buf[14] = 0xFF;
    S.map = 1;
    ACCX = 0;
    cnt += 2;
    t = step_all();
    CHECK("lay.p2_tap_kbd_mouse_nopad", t == WC2KB_T_FRESH && pop() == C_B && S.mouse && !S.pad &&
          S.kb_where == WC2KB_W_P2TAP && buf[0] == 0xF1 && buf[1] == 0x02 && (buf[2] & WC2IN_B0_C) == 0 &&
          ACCX == 4 && buf[4] == 0xF0);

    /* keyboard in port 1, mouse in port 2 (direct) */
    reset();
    blank();
    buf[0] = 0xF1; kbd_rec(1, MK, C_H); buf[6] = 0xF1; buf[7] = 0xE3; buf[8] = 0x00; buf[9] = 3; buf[10] = 0;
    S.map = 1;
    ACCX = 0;
    cnt += 2;
    t = step_all();
    CHECK("lay.p1kbd_p2mouse", t == WC2KB_T_FRESH && pop() == C_H && S.mouse && !S.pad && S.kb_where == WC2KB_W_P1 &&
          buf[0] == 0xF1 && buf[1] == 0x02 && ACCX == 3 && buf[4] == 0xF0 && guards_ok());

    /* a pad BEHIND a keyboard in a port-1 tap (natively the first live connector, the keyboard, is decoded and
     * refused: dialog 28): the pad is moved to a direct port-1 pad */
    reset();
    blank();
    buf[0] = 0x16; kbd_rec(1, IDLE, 0); buf[6] = 0x02; buf[7] = 0xDF; buf[8] = 0x7F; buf[9] = 0xFF; buf[10] = 0xFF;
    buf[11] = 0xFF; buf[12] = 0xFF; buf[13] = 0xF0;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("lay.p1tap_pad_behind_kbd", t == WC2KB_T_FRESH && S.pad && buf[0] == 0xF1 && buf[1] == 0x02 &&
          buf[2] == 0xDF && buf[3] == 0x7F && buf[4] == 0xF0);

    /* a 3D pad (analog, 6 bytes) in a port-1 tap behind an empty connector: moved whole, then converted natively */
    reset();
    blank();
    buf[0] = 0x16; buf[1] = 0xFF; buf[2] = 0x16; buf[3] = 0xFF; buf[4] = 0xFF; buf[5] = 0xF0; buf[6] = 0x80;
    buf[7] = 0x00; buf[8] = 0x00; buf[9] = 0xFF; buf[10] = 0xFF; buf[11] = 0xFF; buf[12] = 0xFF; buf[13] = 0xF0;
    cnt += 2;
    t = step_all();
    CHECK("lay.p1tap_3d_moved", t == WC2KB_T_NOKB && buf[0] == 0xF1 && buf[1] == 0x02 &&
          (buf[2] & WC2IN_B0_RIGHT) == 0 && buf[4] == 0xF0);

    /* a pad only in PORT 2 (direct), port 1 empty: it is the controller (dialog 28 only with no device anywhere) */
    reset();
    blank();
    buf[0] = 0xF0; buf[1] = 0xF1; buf[2] = 0x02; buf[3] = 0xBF; buf[4] = 0xFF; buf[5] = 0x00;
    cnt += 2;
    t = step_all();
    CHECK("lay.p2_pad_only", buf[0] == 0xF1 && buf[1] == 0x02 && buf[2] == 0xBF && buf[3] == 0xFF &&
          buf[4] == 0xF0 && S.pad);

    /* a pad in a PORT-2 tap behind a mouse, port 1 empty: pad + mouse merged */
    reset();
    blank();
    buf[0] = 0xF0; buf[1] = 0x16; buf[2] = 0xE3; buf[3] = 0x01; buf[4] = 0; buf[5] = 0; buf[6] = 0x02; buf[7] = 0xEF;
    buf[8] = 0xFF; buf[9] = 0xFF; buf[10] = 0xFF; buf[11] = 0xFF; buf[12] = 0xFF;
    S.map = 1;
    cnt += 2;
    t = step_all();
    CHECK("lay.p2_tap_pad_mouse", buf[0] == 0xF1 && buf[1] == 0x02 && buf[2] == (0xEF & ~WC2IN_B0_C) && S.pad &&
          S.mouse && buf[4] == 0xF0);

    /* a port-1 pad wins over a port-2 pad; the port-2 pad is dropped from the game copy */
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFE; buf[3] = 0xFF; buf[4] = 0xF1; buf[5] = 0x02; buf[6] = 0x7F;
    buf[7] = 0xFF;
    cnt += 2;
    t = step_all();
    CHECK("lay.port1_pad_wins", buf[0] == 0xF1 && buf[2] == 0xFE && buf[4] == 0xF0);

    /* a type-1 record too long to move (> 6 data bytes) from port 2: moved as a digital pad of its b0 b1 */
    reset();
    blank();
    buf[0] = 0xF0; buf[1] = 0xF1; buf[2] = 0x18; buf[3] = 0xFB; buf[4] = 0xFF; buf[5] = 0x80; buf[6] = 0x80;
    buf[7] = 0; buf[8] = 0; buf[9] = 0; buf[10] = 0; buf[11] = 0xF0;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("lay.long_pad_moved", buf[0] == 0xF1 && buf[1] == 0x02 && buf[2] == 0xFB && buf[3] == 0xFF &&
          buf[4] == 0xF0 && guards_ok());

    /* nothing anywhere: untouched but for the freshness mark, no pad synthesized (dialog 28, native) */
    reset();
    blank();
    buf[0] = 0xF0; buf[1] = 0xF0;
    memcpy(snap, buf, sizeof snap);
    cnt += 2;
    t = step_all();
    CHECK("lay.nothing", memcmp(snap, buf, 30) == 0 && buf[31] == snap[31] && !S.pad && !S.mouse && !S.kbd);

    /* the keyboard pulled (port 1 keyboard alone): ABSENT_FRESH fresh empty chunks later, nothing is synthesized */
    reset();
    blank();
    buf[0] = 0xF1; kbd_rec(1, IDLE, 0); buf[6] = 0xF0;
    cnt += 2;
    (void)step_all();
    blank();
    buf[0] = 0xF0; buf[1] = 0xF0;
    cnt += 2;
    t = step_all();
    snap[0] = buf[0];
    blank();
    buf[0] = 0xF0; buf[1] = 0xF0;
    cnt += 2;
    t = step_all();
    CHECK("lay.kbd_pulled_d28", snap[0] == 0xF1 && t == WC2KB_T_ABSENT && buf[0] == 0xF0 && !S.kbd);

    /* a port-1 keyboard (6 B) then a port-2 tap of three 3D pads and a mouse put the mouse x ON byte 30: it is
     * read before the glue marks the chunk */
    reset();
    blank();
    buf[0] = 0xF1; kbd_rec(1, MK, C_C); buf[6] = 0x16;
    buf[7] = 0x16; buf[8] = 0xFF; buf[9] = 0xFF; buf[10] = 0x80; buf[11] = 0x80; buf[12] = 0; buf[13] = 0;
    buf[14] = 0x16; buf[15] = 0xFF; buf[16] = 0xFF; buf[17] = 0x80; buf[18] = 0x80; buf[19] = 0; buf[20] = 0;
    buf[21] = 0x16; buf[22] = 0xFF; buf[23] = 0xFF; buf[24] = 0x80; buf[25] = 0x80; buf[26] = 0; buf[27] = 0;
    buf[28] = 0xE3; buf[29] = 0x00; buf[30] = 7; buf[31] = 0;
    cnt += 2;
    t = wc2kb_tap(&S, buf, cnt);
    CHECK("lay.p1kbd_mouse_spans_mark", t == WC2KB_T_FRESH && pop() == C_C && S.pad && buf[0] == 0xF1 &&
          buf[1] == 0x16 && buf[8] == 0xF1 && buf[9] == 0xE3 && buf[11] == 7 && buf[30] == WC2KB_SEEN && guards_ok());
}

/* ---- wc2-kbd2: the keyboard and the mouse as a pad, by context ---- */
static u8 b0x, b1x;
/* a fresh delivery: keyboard in port 2 direct (pad in port 1) or alone in port 1; event k3/k4 */
static void kd(int pad, u8 k3, u8 k4)
{
    blank();
    if (pad) {
        buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF; buf[4] = 0xF1; kbd_rec(5, k3, k4);
    } else {
        buf[0] = 0xF1; kbd_rec(1, k3, k4); buf[6] = 0xF0;
    }
    cnt += 2;
    (void)step_all();
    b0x = buf[2];
    b1x = buf[3];
}
static void kp(int pad, u8 code) { kd(pad, MK, code); }
static void kr(int pad, u8 code) { kd(pad, BK, code); }
#define PRESSED0(bit) ((b0x & (bit)) == 0)
#define PRESSED1(bit) ((b1x & (bit)) == 0)

static void t_ctx(void)
{
    u32 ok, i;
    static const u8 conf[3] = { C_ENTER, C_KPENTER, C_SPACE };

    /* MENUS (map 0), even with a pad: arrows = D-pad, Enter / keypad Enter / Space = C, Esc = B, Tab = A, F10 = Start,
     * Page Up / Page Down = L / R */
    reset();
    S.map = 0;
    kb1 = 0xFF & ~0x20u;                          /* Down held (level bit) */
    kp(1, C_DOWN);
    ok = PRESSED0(WC2IN_B0_DOWN) && !PRESSED0(WC2IN_B0_UP);
    kb1 = 0xFF;
    kr(1, C_DOWN);
    ok = ok && !PRESSED0(WC2IN_B0_DOWN);
    for (i = 0; i < 3; i++) {
        kp(1, conf[i]);
        ok = ok && PRESSED0(WC2IN_B0_C);
        kr(1, conf[i]);
        ok = ok && !PRESSED0(WC2IN_B0_C);
    }
    kp(1, C_ESC);
    ok = ok && PRESSED0(WC2IN_B0_B);
    kr(1, C_ESC);
    kp(1, C_TAB);
    ok = ok && PRESSED0(WC2IN_B0_A);
    kr(1, C_TAB);
    kp(1, C_PGUP);
    ok = ok && PRESSED1(WC2IN_B1_L) && !PRESSED1(WC2IN_B1_R);
    kr(1, C_PGUP);
    kp(1, C_PGDN);
    ok = ok && PRESSED1(WC2IN_B1_R) && !PRESSED1(WC2IN_B1_L);
    kr(1, C_PGDN);
    kp(1, C_F10);
    ok = ok && PRESSED0(WC2IN_B0_START);
    for (i = 0; i < 6; i++)
        kd(1, IDLE, C_F10);                       /* held: Start stays pressed in a menu (a level, as the pad) */
    ok = ok && PRESSED0(WC2IN_B0_START);
    kr(1, C_F10);
    for (i = 0; i < 4; i++)
        kd(1, IDLE, C_F10);
    ok = ok && !PRESSED0(WC2IN_B0_START) && b0x == 0xFF && b1x == 0xFF;
    CHECK("ctx.menu_keys", ok);

    /* the same in a menu with the keyboard ALONE in port 1 */
    reset();
    kb1 = 0xFF & ~0x10u;
    kp(0, C_UP);
    ok = buf[0] == 0xF1 && buf[1] == 0x02 && PRESSED0(WC2IN_B0_UP);
    kb1 = 0xFF;
    kr(0, C_UP);
    kp(0, C_ENTER);
    ok = ok && PRESSED0(WC2IN_B0_C);
    kr(0, C_ENTER);
    kp(0, C_ESC);
    CHECK("ctx.menu_kbd_alone", ok && PRESSED0(WC2IN_B0_B));

    /* in menus Shift / Alt are not L / R (only in a match) */
    reset();
    kp(1, C_LALT);
    ok = b1x == 0xFF;
    kr(1, C_LALT);
    kp(1, C_LSHIFT);
    CHECK("ctx.menu_no_mods", ok && b1x == 0xFF);

    /* in a MATCH with a pointing device (the pad): today -- arrows, Enter, Esc, Tab, PgUp are not pad bits */
    reset();
    S.map = 1;
    kb1 = 0xFF & ~0x80u;
    kp(1, C_RIGHT);
    ok = b0x == 0xFF;
    kb1 = 0xFF;
    kr(1, C_RIGHT);
    kp(1, C_ENTER);
    kp(1, C_ESC);
    kp(1, C_TAB);
    kp(1, C_PGUP);
    ok = ok && b0x == 0xFF && b1x == 0xFF;
    CHECK("ctx.match_pointer", ok);

    /* in a MATCH with NO pointing device (keyboard alone): arrows = D-pad (the cursor), Enter / Space = C, Tab = A,
     * PgUp / PgDn = L / R; Esc is NOT B (it stays the hotkey Cancel, an event) */
    reset();
    S.map = 1;
    kb1 = 0xFF & ~0x40u;
    kp(0, C_LEFT);
    ok = PRESSED0(WC2IN_B0_LEFT);
    kb1 = 0xFF;
    kr(0, C_LEFT);
    kp(0, C_SPACE);
    ok = ok && PRESSED0(WC2IN_B0_C);
    kr(0, C_SPACE);
    kp(0, C_TAB);
    ok = ok && PRESSED0(WC2IN_B0_A);
    kr(0, C_TAB);
    kp(0, C_PGDN);
    ok = ok && PRESSED1(WC2IN_B1_R);
    kr(0, C_PGDN);
    while (pop() != 0xFFFFFFFFUL)
        ;
    kp(0, C_ESC);
    ok = ok && !PRESSED0(WC2IN_B0_B) && pop() == C_ESC;
    CHECK("ctx.match_nopointer", ok);

    /* ... and Shift + arrows there scroll (no D-pad; Shift is L, the shift-click) */
    reset();
    S.map = 1;
    kp(0, C_LSHIFT);
    kb1 = 0xFF & ~0x80u;
    kp(0, C_RIGHT);
    CHECK("ctx.match_shift_arrows", !PRESSED0(WC2IN_B0_RIGHT) && PRESSED1(WC2IN_B1_L));

    /* the four-button guard over the UNION: Tab (A) + Esc (B) + Enter (C) + F10 (Start) in a menu never completes
     * A+B+C+Start; the pad own combo still passes */
    reset();
    kp(1, C_TAB);
    kp(1, C_ESC);
    kp(1, C_ENTER);
    kp(1, C_F10);
    ok = (b0x & WC2IN_COMBO) != 0;
    reset();
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF & ~WC2IN_COMBO; buf[3] = 0xFF; buf[4] = 0xF0;
    cnt += 2;
    (void)step_all();
    ok = ok && (buf[2] & WC2IN_COMBO) == 0;
    /* mouse Middle (A) + Start, keyboard Esc (B) + Enter (C): keyboard alone in port 1 + mouse in port 2, a menu */
    reset();
    kp(0, C_ESC);
    kp(0, C_ENTER);
    blank();
    buf[0] = 0xF1; kbd_rec(1, IDLE, C_ENTER); buf[6] = 0xF1; buf[7] = 0xE3; buf[8] = 0x0C; buf[9] = 0; buf[10] = 0;
    cnt += 2;
    (void)step_all();
    CHECK("ctx.combo_union", ok && (buf[2] & WC2IN_COMBO) != 0);
}

static void t_scroll2(void)
{
    s32 dx, dy;
    u32 a, b, c, d;

    /* keyboard alone in a match: an arrow is the cursor, not a scroll; Shift + arrow and the keypad scroll */
    reset();
    S.map = 1;
    kb1 = 0xFF & ~0x80u;
    kp(0, C_RIGHT);
    a = wc2kb_scroll(&S, &dx, &dy);
    kp(0, C_LSHIFT);
    S.scroll_t = 0;
    b = wc2kb_scroll(&S, &dx, &dy) == 1 && dx == 1;
    kb1 = 0xFF;
    kr(0, C_RIGHT);
    kr(0, C_LSHIFT);
    kp(0, C_KP2);
    S.scroll_t = 0;
    c = wc2kb_scroll(&S, &dx, &dy) == 1 && dy == 1;
    kr(0, C_KP2);
    /* with a pad: the arrow scrolls (today) */
    reset();
    S.map = 1;
    kb1 = 0xFF & ~0x80u;
    kp(1, C_RIGHT);
    d = wc2kb_scroll(&S, &dx, &dy) == 1 && dx == 1;
    CHECK("scroll.nopointer", a == 0 && b && c && d);
}

static void mdeliver(s32 dy_up, u8 fl)
{
    u32 m = (u32)(dy_up < 0 ? -dy_up : dy_up);
    blank();
    buf[0] = 0xF1; buf[1] = 0x02; buf[2] = 0xFF; buf[3] = 0xFF;
    buf[4] = 0xF1; buf[5] = 0xE3; buf[6] = (u8)(fl | (dy_up < 0 ? 0x20u : 0u)); buf[7] = 0;
    buf[8] = (u8)(dy_up < 0 ? (256u - m) & 0xFFu : m);
    cnt += 2;
    (void)step_all();
    b0x = buf[2];
}

static void t_menu(void)
{
    u32 i, downs, ups, edges, prev, ok;

    /* mouse buttons in a menu: Left = C (select), Right = B (back), both = B; in a match Right stays C */
    reset();
    mdeliver(0, 0x01);
    ok = PRESSED0(WC2IN_B0_C) && !PRESSED0(WC2IN_B0_B);
    mdeliver(0, 0x02);
    ok = ok && PRESSED0(WC2IN_B0_B) && !PRESSED0(WC2IN_B0_C);
    mdeliver(0, 0x03);
    ok = ok && PRESSED0(WC2IN_B0_B) && !PRESSED0(WC2IN_B0_C);
    S.map = 1;
    mdeliver(0, 0x02);
    CHECK("menu.mouse_buttons", ok && PRESSED0(WC2IN_B0_C) && !PRESSED0(WC2IN_B0_B));

    /* vertical motion in a menu: folded into separate Down / Up pulses, no cursor movement */
    reset();
    ACCX = ACCY = 0;
    downs = ups = edges = 0;
    prev = 0;
    for (i = 0; i < 60; i++) {
        mdeliver(-6, 0);                          /* moving DOWN (device +y = up) 6 counts per delivery */
        if (PRESSED0(WC2IN_B0_DOWN) && !prev)
            edges++;
        prev = PRESSED0(WC2IN_B0_DOWN);
        downs += PRESSED0(WC2IN_B0_DOWN);
        ups += PRESSED0(WC2IN_B0_UP);
    }
    /* 360 counts = 15 steps of WC2KB_MENU_STEP 24, but the rate caps it: one step per PULSE + GAP deliveries */
    CHECK("menu.fold_down", ups == 0 && edges >= 5 && edges <= 60u / (WC2KB_MENU_PULSE + WC2KB_MENU_GAP) + 1u &&
          downs >= (edges - 1u) * WC2KB_MENU_PULSE && downs <= edges * WC2KB_MENU_PULSE && ACCY == 0 && ACCX == 0);
    for (i = 0; i < 20; i++)
        mdeliver(0, 0);
    ok = !PRESSED0(WC2IN_B0_DOWN);
    edges = 0;
    prev = 0;
    for (i = 0; i < 30; i++) {
        mdeliver(+8, 0);                          /* UP */
        if (PRESSED0(WC2IN_B0_UP) && !prev)
            edges++;
        prev = PRESSED0(WC2IN_B0_UP);
    }
    CHECK("menu.fold_up", ok && edges >= 2);

    /* slow motion below a step does nothing; a stop leaves no backlog of more than one step */
    reset();
    for (i = 0; i < 30; i++)
        mdeliver(i & 1u ? -1 : 1, 0);
    ok = b0x == 0xFF;
    for (i = 0; i < 3; i++)
        mdeliver(-200, 0);                        /* a big flick */
    edges = 0;
    prev = 0;
    for (i = 0; i < 40; i++) {
        mdeliver(0, 0);
        if (PRESSED0(WC2IN_B0_DOWN) && !prev)
            edges++;
        prev = PRESSED0(WC2IN_B0_DOWN);
    }
    CHECK("menu.fold_bounded", ok && edges <= 2);

    /* in a match the mouse is the cursor as before: deltas accumulate, no pulses */
    reset();
    S.map = 1;
    ACCY = 0;
    for (i = 0; i < 10; i++)
        mdeliver(-6, 0);
    CHECK("menu.match_cursor", ACCY == 60 && b0x == 0xFF);
}

static u32 act(u32 mods, u32 code, u32 *arg)
{
    *arg = 0xDEADu;
    return wc2kb_action((mods << 8) | code, arg);
}

static void t_act(void)
{
    static const u8 fk[7] = { C_F1, C_F5, C_F7, C_F8, C_F9, C_F11, C_F12 };
    static const u8 cl[8] = { C_T, C_H, C_S, C_M, C_O, C_X, C_Q, C_R };
    u32 a, i, j, ok;

    CHECK("act.ctrl_c", act(4, C_C, &a) == WC2KB_A_NATIVE && a == 0x0421u && act(6, C_C, &a) == WC2KB_A_NATIVE &&
          act(8, C_C, &a) == WC2KB_A_NONE);

    ok = act(0, C_MINUS, &a) == WC2KB_A_NATIVE && a == 0x004Au;
    ok = ok && act(0, C_KPMINUS, &a) == WC2KB_A_NATIVE && a == 0x004Au;
    ok = ok && act(0, C_EQUALS, &a) == WC2KB_A_NATIVE && a == 0x004Eu;
    ok = ok && act(2, C_EQUALS, &a) == WC2KB_A_NATIVE && a == 0x004Eu;   /* Shift+'=' = '+' */
    ok = ok && act(0, C_KPPLUS, &a) == WC2KB_A_NATIVE && a == 0x004Eu;
    CHECK("act.speed_remap", ok);
    CHECK("act.slash_swallowed", act(0, C_SLASH, &a) == WC2KB_A_NONE);

    /* coordinator 2026-11-06 / hotkey-resolver-re.md §5.2: every one of these is swallowed, with any modifier */
    ok = 1;
    for (j = 0; j < 16; j++)
        for (i = 0; i < 7; i++)
            if (act(j, fk[i], &a) != WC2KB_A_BLOCK)
                ok = 0;
    for (j = 0; j < 16; j++) {
        if (!(j & 0x0Cu))
            continue;
        for (i = 0; i < 8; i++)
            if (act(j, cl[i], &a) != WC2KB_A_BLOCK)
                ok = 0;
    }
    CHECK("act.swallow_list", ok);

    ok = act(0, C_F2, &a) == WC2KB_A_VIEW_LOAD && a == 0 && act(0, C_F3, &a) == WC2KB_A_VIEW_LOAD && a == 1 &&
         act(0, C_F4, &a) == WC2KB_A_VIEW_LOAD && a == 2 && act(2, C_F2, &a) == WC2KB_A_VIEW_SAVE && a == 0 &&
         act(1, C_F4, &a) == WC2KB_A_VIEW_SAVE && a == 2 && act(0x10 | 0x20, C_F3, &a) == WC2KB_A_VIEW_LOAD &&
         act(4, C_F2, &a) == WC2KB_A_BLOCK && act(8, C_F4, &a) == WC2KB_A_BLOCK && act(6, C_F3, &a) == WC2KB_A_BLOCK;
    CHECK("act.views", ok);
    CHECK("act.esc", act(0, C_ESC, &a) == WC2KB_A_HOTKEY && a == 0x10u && act(2, C_ESC, &a) == WC2KB_A_HOTKEY &&
          act(4, C_ESC, &a) == WC2KB_A_NONE);
    CHECK("act.digits_none", act(4, C_1, &a) == WC2KB_A_NONE && act(0, C_1, &a) == WC2KB_A_NONE &&
          act(0, C_9, &a) == WC2KB_A_NONE && act(4, C_9, &a) == WC2KB_A_NONE && act(0, C_0, &a) == WC2KB_A_NONE);
    ok = act(0, C_A, &a) == WC2KB_A_HOTKEY && a == 'a' && act(0, C_Z, &a) == WC2KB_A_HOTKEY && a == 'z' &&
         act(2, C_M, &a) == WC2KB_A_HOTKEY && a == 'm' && act(0, C_Q, &a) == WC2KB_A_HOTKEY && a == 'q';
    for (i = 0; i < 26; i++)
        if (wc2kb_ascii(((const u8[])WC2KB_LETTERS)[i]) != 'a' + i)
            ok = 0;
    CHECK("act.letters", ok);
    CHECK("act.ctrl_letter_none", act(4, C_A, &a) == WC2KB_A_NONE && act(8, C_A, &a) == WC2KB_A_NONE);
    CHECK("act.unknown_none", act(0, C_ENTER, &a) == WC2KB_A_NONE && act(0, C_TAB, &a) == WC2KB_A_NONE &&
          act(0, C_LCTRL, &a) == WC2KB_A_NONE && act(0, C_F10, &a) == WC2KB_A_NONE &&
          act(0, 0x00, &a) == WC2KB_A_NONE && act(2, 0x00, &a) == WC2KB_A_NONE);
}

/* ---- resolver: a fake string table and a fake card ---- */
#define TBL (FAKE_BASE + 0x100u)
#define BTN (FAKE_BASE + 0x400u)
static void put16(u32 a, u32 v) { WC2KB_MEM8(a) = (u8)(v >> 8); WC2KB_MEM8(a + 1u) = (u8)v; }
static void put32(u32 a, u32 v) { put16(a, v >> 16); put16(a + 2u, v); }
static u32 ncan;
static u32 can_fn(u32 fn, u32 parm) { ncan++; return fn == 0x06033000u + parm; }
/* string w gets hotkey letter hk */
static void str(u32 w, u32 hk)
{
    put16(TBL + (w << 1), 0x80u + w * 4u);
    WC2KB_MEM8(TBL + 0x80u + w * 4u) = (u8)hk;
}
/* record i: hotkey string w, pfCanDisplay fn(parm) visible when vis, action act/aparm */
static void rec(u32 i, u32 w, u32 vis, u32 act_, u32 aparm)
{
    u32 b = BTN + i * 28u;
    put16(b + 0, i);
    put32(b + 4, 0x06033000u + (vis ? 5u : 6u));
    put32(b + 8, act_);
    WC2KB_MEM8(b + 12) = 5;
    WC2KB_MEM8(b + 13) = (u8)aparm;
    put16(b + 14, w);
}

static void t_res(void)
{
    memset(fake, 0, sizeof fake);
    put16(TBL, 20);                                  /* 20 strings */
    str(1, 'm'); str(2, 's'); str(3, 'a'); str(4, 0x10); str(5, 'm'); str(20, 'z');
    str(21, 'q');                                    /* past the count: must never be read */
    rec(0, 1, 1, 0x06023AFCu, 0);                    /* M visible */
    rec(1, 2, 0, 0x060234B0u, 0);                    /* S hidden */
    rec(2, 2, 1, 0x060234B1u, 1);                    /* S visible (alternate) */
    rec(3, 4, 1, 0x06038770u, 1);                    /* Esc */
    rec(4, 5, 1, 0x06099999u, 0);                    /* a second M: never reached */
    rec(5, 21, 1, 0x06011111u, 0);                   /* string 21 > count: skipped */
    rec(6, 0, 1, 0x06011112u, 0);                    /* string 0: skipped */
    rec(7, 3, 1, 0x06022222u, 0);                    /* 'a' -- but past n = 7 */

    CHECK("res.card", wc2kb_card(115, 118, 2) == 115 && wc2kb_card(110, 118, 2) == 118 &&
          wc2kb_card(110, 110, 2) == 2 && wc2kb_card(116, 110, 3) == 116);
    CHECK("res.hk_bounds", wc2kb_hk(TBL, 1) == 'm' && wc2kb_hk(TBL, 20) == 'z' && wc2kb_hk(TBL, 21) == 0 &&
          wc2kb_hk(TBL, 0) == 0 && wc2kb_hk(0, 1) == 0);
    CHECK("res.find_first", wc2kb_find(BTN, 7, TBL, 'm', can_fn) == BTN);
    ncan = 0;
    CHECK("res.find_can", wc2kb_find(BTN, 7, TBL, 's', can_fn) == BTN + 2u * 28u && ncan == 2);
    CHECK("res.find_esc", wc2kb_find(BTN, 7, TBL, 0x10, can_fn) == BTN + 3u * 28u);
    CHECK("res.find_bound", wc2kb_find(BTN, 7, TBL, 'a', can_fn) == 0 && wc2kb_find(BTN, 8, TBL, 'a', can_fn) ==
          BTN + 7u * 28u && wc2kb_find(BTN, 7, TBL, 'z', can_fn) == 0 && wc2kb_find(0, 7, TBL, 'm', can_fn) == 0);
    ncan = 0;
    CHECK("res.letter_before_can", wc2kb_find(BTN, 7, TBL, 'q', can_fn) == 0 && ncan == 0);
}

static void t_const(void)
{
    CHECK("tune.constants", WC2KB_REPEAT_EVENTS == 0 && WC2KB_START_PULSE == 3 && WC2KB_SCROLL_EVERY == 4 &&
          WC2KB_ABSENT_FRESH == 2 && WC2KB_SEEN == 0x5A && WC2KB_POST_QMAX == 12 && WC2KB_DEFER_MAX == 4 && WC2KB_KEY_UP == 0x89 && WC2KB_KEY_LEFT == 0x86 &&
          WC2KB_KEY_KP8 == 0x75 && WC2KB_KEY_F10 == 0x09 && WC2KB_KEY_ESC == 0x76);
    CHECK("tune.pad_keys", WC2KB_KEY_ENTER == 0x5A && WC2KB_KEY_KPENTER == 0x19 && WC2KB_KEY_SPACE == 0x29 &&
          WC2KB_KEY_TAB == 0x0D && WC2KB_KEY_PGUP == 0x8B && WC2KB_KEY_PGDN == 0x8C && WC2KB_MENU_STEP == 24 &&
          WC2KB_MENU_PULSE == 2 && WC2KB_MENU_GAP == 4);
    CHECK("addr.constants", WC2KB_A_CNT == 0x060D3108UL && WC2KB_ID_TAP6 == 0x16u && WC2KB_ID_KBD == 0x34u &&
          WC2KB_MAKE == 0x08u && WC2KB_BREAK == 0x01u && WC2KB_A_GCARDS == 0x060D1428UL &&
          WC2KB_A_STRS == 0x060CE654UL && WC2KB_HK_ESC == 0x10u && WC2KB_A_ACTUNIT == 0x060CE488UL);
}

int main(void)
{
    t_tap();
    t_kb();
    t_inj();
    t_scroll();
    t_lay();
    t_ctx();
    t_scroll2();
    t_menu();
    t_act();
    t_res();
    t_const();
    printf("STAT checks=%lu fails=%d\n", npass + (unsigned long)fails, fails);
    printf("RESULT %s\n", fails ? "FAIL" : "PASS");
    return 0;
}
