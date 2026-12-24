/*
 * wc2_kbd.h -- WarCraft II: a Saturn keyboard and / or mouse, in ANY port or 6P multitap position, with or without the
 * pad (docs/wc2/keyboard-multitap-design.md, user-approved; wc2-kbd2 per the user's 2026-11-06 feedback: the keyboard
 * directly in port 2, the keyboard alone in port 1, keyboard and / or mouse with no pad). Pure: compiled for the SH-2
 * by port.c (hooks in port.c "Keyboard + multitap") and natively by host_test/kbd_test.c. Freestanding rules of
 * glue/DESIGN.md (no '/', '%', variable shifts, signed right shifts, struct copies), no multiply (D25). Every
 * hardware-tuning value is in wc2_kbd_tune.h. Include wc2_input.h first.
 *
 * Per SMPC delivery (port.c wc2_in_step, under SR.I = 15, so STRAIGHT-LINE: no loop, no call):
 *   wc2kb_tap()    before wc2in_apply_ctx(): on a FRESH delivery (the glue marks byte 30, OREG30, of every chunk it
 *                  processes, WC2KB_SEEN; the ISR rewrites it with every peripheral chunk; not the ISR counter: in a
 *                  match the peripheral chunk is fresh only about every second frame while the status chunk still
 *                  moves the counter, paired run kbd2) walk port 1 and port 2 -- each direct (F1), a 6P tap (16) or
 *                  empty (F0), every connector unrolled -- keep the first keyboard (34), mouse (E3) and pad (type 0 / 1),
 *                  decode the keyboard, and rewrite the chunk IN PLACE as "port 1 = the pad or F0, port 2 = the mouse
 *                  as a direct mouse or F0", which the native parser and wc2in_rewrite (the wc2-input branch,
 *                  unchanged) already handle. WC2KB_ABSENT_FRESH fresh chunks without a keyboard release everything.
 *   wc2kb_fold()   the mouse in a menu: vertical movement -> D-pad Up / Down pulses (rate-bounded).
 *   wc2kb_inject() after them, idempotent: a keyboard with no pad / mouse gets a synthesized digital port-1 pad (dialog
 *                  28 shows only with no device at all); then the keyboard as pad buttons by context (map = a match,
 *                  set per frame by port.c): in a match with a pad / mouse, as before -- Alt = R (usel_select_units'
 *                  group recall, 0x06040834), Shift = L (drag-end's shift-click, 0x06040B20), F10 = a Start pulse
 *                  (b0 0x08: the pause menu); in a match with neither, also arrows = D-pad (the cursor), Enter / Space
 *                  = C, Tab = A, PgUp / PgDn = L / R; anywhere else (menus, dialogs, stats, setup, Rematch / Quit), with
 *                  or without a pad, arrows = D-pad, Enter / Space = C, Esc = B, Tab = A, F10 = Start, PgUp / PgDn =
 *                  L / R. The keyboard's own pad-emulation bits (Z/C/X/Esc/Q/A/S/D/E) are NEVER merged; only its k1
 *                  direction level bits are read. The four-button guard holds over the union of injected bits.
 * Foreground (port.c, the per-frame call r4 = 1, after SR is restored): wc2kb_pop() -> a key-down EVENT posted to the
 * game's own queue; wc2kb_scroll() -> cell_set_pos. In the key-down wrapper: wc2kb_action() maps a key to what the
 * glue does with it; wc2kb_card() / wc2kb_hk() / wc2kb_find() are the pure part of the hotkey resolver.
 *
 * Event word: (modifiers << 8) | key number, modifiers per gds.h l.256-263 (RShift 0x01, LShift 0x02, Ctrl 0x04,
 * Alt 0x08), the encoding the game's key hook 0x060161C8 reads (nState << 8 | nScan, 0x060161CA-0x060161D8).
 */
#ifndef WC2_KBD_H
#define WC2_KBD_H

#include "xb_types.h"
#include "wc2_kbd_tune.h"

/* ---- addresses (tests/test_wc2_kbd.py static gate) ---- */
#define WC2KB_A_CNT      0x060D3108UL   /* SMPC ISR chunk counter (+1 per 32-byte chunk) */
#define WC2KB_A_HOOK0    0x060FC3B8UL   /* event-hook table, slot 0 = key-down */
#define WC2KB_A_KEYHOOK  0x060161C8UL   /* game_key_down_hook (native) */
#define WC2KB_POOL_KEY   0x06016D9CUL   /* its sole pool word (loader 0x06016CBA, the handler reset 0x06016CB0) */
#define WC2KB_LD_KEY     0x06016CBAUL
#define WC2KB_A_POST     0x06041B60UL   /* event poster (EVENT *): 16-entry queue */
#define WC2KB_A_QBASE    0x060F6C38UL   /* queue control block; count byte at +0x2DA */
#define WC2KB_Q_COUNT    0x02DAu
#define WC2KB_A_IDLE     0x060C9751UL   /* idle / attract flag: the native hook only wakes when set */
#define WC2KB_A_CELLPOS  0x06010A48UL   /* cell_set_pos(x, y): clamps, stores the camera words */
#define WC2KB_A_CAMX     0x060D57AEUL   /* gwScrollMtxX (s16, cells) */
#define WC2KB_A_CAMY     0x060D57B0UL
#define WC2KB_A_VIEWS    0x060D5A38UL   /* the native F2-F4 view table: 3 x {x, y} s16 */
#define WC2KB_A_TGT_ON   0x0603870CUL   /* target_is_on() */
#define WC2KB_A_PBOX_ON  0x0602AC94UL   /* placebox_is_on() */
#define WC2KB_A_CANCELALL 0x06016E14UL   /* placebox_off(1) / target_off(1) (sends stop_peons) / handler reset */
#define WC2KB_A_LOCAL    0x060D57A8UL   /* gbLocalPlayer (u8) */
#define WC2KB_EV_MAGIC   0x4B42u        /* EVENT.wParam of a glue-posted key */

/* ---- SMPC bytes (SMPC_Manual.txt Table 3.21 / Fig. 3.19 / Table 3.20; layout measured on the kit, m1) ---- */
#define WC2KB_ID_TAP6    0x16u          /* port status of a SATURN 6P multitap */
#define WC2KB_ID_KBD     0x34u          /* SATURN keyboard: type 3, 4 data bytes */
#define WC2KB_ID_MOUSE   0xE3u
#define WC2KB_ID_EMPTY   0xFFu          /* empty connector */
#define WC2KB_MAKE       0x08u          /* k3 bit 3 */
#define WC2KB_BREAK      0x01u          /* k3 bit 0 */
#define WC2KB_DIRS       0xF0u          /* k1 bits 7..4 = Right Left Down Up (active low), the pad's b0 layout */
#define WC2KB_CODE_MAX   0xA0u          /* key numbers kept in the bitmap */
#define WC2KB_SEEN_AT    30u            /* the glue's mark on a chunk it has processed */
#define WC2KB_SEEN       0x5Au

#define WC2KB_T_NONE     0u             /* port 1 not a layout the glue handles (a SEGA tap, unknown): untouched */
#define WC2KB_T_FRESH    1u             /* a fresh delivery was processed, with a keyboard */
#define WC2KB_T_STALE    2u             /* not fresh: already processed (a second parse of the same delivery) */
#define WC2KB_T_ABSENT   3u             /* fresh, the keyboard is gone: everything released */
#define WC2KB_T_BAIL     4u             /* a record that cannot be walked safely: nothing used this delivery */
#define WC2KB_T_NOKB     5u             /* fresh, processed, no keyboard (not yet long enough to call it pulled) */
#define WC2KB_T_FRESHLY(t) ((t) == WC2KB_T_FRESH || (t) == WC2KB_T_ABSENT || (t) == WC2KB_T_BAIL || (t) == WC2KB_T_NOKB)

/* where the keyboard was found (wc2kb_t.kb_where) */
#define WC2KB_W_P1       1u             /* directly in port 1 */
#define WC2KB_W_P1TAP    2u             /* in a 6P tap on port 1 */
#define WC2KB_W_P2       3u             /* directly in port 2 */
#define WC2KB_W_P2TAP    4u             /* in a 6P tap on port 2 */

/* modifier state bits (gds.h KBD_STAT_*) */
#define WC2KB_M_RSHIFT   0x01u
#define WC2KB_M_LSHIFT   0x02u
#define WC2KB_M_SHIFT    0x03u
#define WC2KB_M_CTRL     0x04u
#define WC2KB_M_ALT      0x08u

typedef struct {
    u32 last_cnt;                     /* ISR chunk counter of the last fresh tap (diagnostic only) */
    union { u8 b[20]; u32 w[5]; } held;   /* make/break bitmap of key numbers 0x00..0x9F */
    u8 dirs;                          /* k1 level directions, ACTIVE HIGH, in the pad's b0 bit positions */
    u8 start_pulse;                   /* deliveries left with Start injected (F10) */
    u8 wr, rd;                        /* ring indices, free-running u8 (single producer, single consumer) */
    u8 scroll_t;                      /* frames to the next scroll step */
    u8 kbd;                           /* 1: a keyboard was in the last fresh tap */
    u8 absent_n;                      /* fresh chunks in a row without the tap */
    u16 ring[16];
    u32 taps, events, drops, releases, bails;
    /* wc2-kbd2 (appended: the paired-run harness reads the fields above at fixed offsets) */
    u8 map;                           /* set per frame by port.c: 1 = the map owns the screen (a match), 0 = a menu */
    u8 pad;                           /* a pad (type 0 / 1) was in the last fresh delivery, in any port / tap */
    u8 mouse;                         /* a mouse was in the last fresh delivery */
    u8 kb_where;                      /* WC2KB_W_* of the keyboard */
    u8 mpulse, mgap, mdir, spare;     /* the menu mouse fold: deliveries pressed / released, the direction bit */
    s32 macc;                         /* its accumulated vertical movement */
    u32 msteps;                       /* menu steps made (diagnostic) */
} wc2kb_t;

/* the per-delivery helpers run under SR.I = 15: always inlined, so the masked window stays call-free */
#define WC2KB_AI static inline __attribute__((always_inline))

static const u8 wc2kb_bit[8] = { 0x01u, 0x02u, 0x04u, 0x08u, 0x10u, 0x20u, 0x40u, 0x80u };

WC2KB_AI u32 wc2kb_held(const wc2kb_t *s, u32 code)
{
    return code < WC2KB_CODE_MAX && (s->held.b[code >> 3] & wc2kb_bit[code & 7u]) != 0u;
}

WC2KB_AI u32 wc2kb_mods(const wc2kb_t *s)
{
    u32 m = 0u;
    if (wc2kb_held(s, WC2KB_KEY_RSHIFT))
        m |= WC2KB_M_RSHIFT;
    if (wc2kb_held(s, WC2KB_KEY_LSHIFT))
        m |= WC2KB_M_LSHIFT;
    if (wc2kb_held(s, WC2KB_KEY_LCTRL) || wc2kb_held(s, WC2KB_KEY_RCTRL))
        m |= WC2KB_M_CTRL;
    if (wc2kb_held(s, WC2KB_KEY_LALT) || wc2kb_held(s, WC2KB_KEY_RALT))
        m |= WC2KB_M_ALT;
    return m;
}

/* key classes: a table, never a compare chain (GCC turns a chain into a variable-count shift bit-test, a libgcc
 * call on SH-2: glue/DESIGN.md "Freestanding rules") */
#define WC2KB_C_NONE   0x00u
#define WC2KB_C_MOD    0x01u          /* Shift / Ctrl / Alt: state only, never an event */
#define WC2KB_C_BLOCK  0x02u          /* swallowed with any modifier */
#define WC2KB_C_DOWN   0x03u          /* speed down (native 0x4A) */
#define WC2KB_C_UP     0x04u          /* speed up (native 0x4E) */
#define WC2KB_C_VIEW0  0x05u          /* F2 / F3 / F4 = 0x05 / 0x06 / 0x07 */
#define WC2KB_C_CTRLB  0x80u          /* flag: swallowed when Ctrl or Alt is held */
static const u8 wc2kb_kcls[WC2KB_CODE_MAX] = {
    [WC2KB_KEY_LSHIFT] = WC2KB_C_MOD,
    [WC2KB_KEY_RSHIFT] = WC2KB_C_MOD,
    [WC2KB_KEY_LCTRL] = WC2KB_C_MOD,
    [WC2KB_KEY_RCTRL] = WC2KB_C_MOD,
    [WC2KB_KEY_LALT] = WC2KB_C_MOD,
    [WC2KB_KEY_RALT] = WC2KB_C_MOD,
    /* hang in 0x06040F94 -> app_fatal: F7 F8 F9 (hotkey-resolver-re.md §5.2) */
    [WC2KB_KEY_F7] = WC2KB_C_BLOCK,
    [WC2KB_KEY_F8] = WC2KB_C_BLOCK,
    [WC2KB_KEY_F9] = WC2KB_C_BLOCK,
    /* native stubs: F1 F5 */
    [WC2KB_KEY_F1] = WC2KB_C_BLOCK,
    [WC2KB_KEY_F5] = WC2KB_C_BLOCK,
    /* real local save / load: F11 F12 */
    [WC2KB_KEY_F11] = WC2KB_C_BLOCK,
    [WC2KB_KEY_F12] = WC2KB_C_BLOCK,
    [WC2KB_KEY_MINUS] = WC2KB_C_DOWN,
    [WC2KB_KEY_KPMINUS] = WC2KB_C_DOWN,
    [WC2KB_KEY_EQUALS] = WC2KB_C_UP,
    [WC2KB_KEY_KPPLUS] = WC2KB_C_UP,
    [WC2KB_KEY_F2] = WC2KB_C_VIEW0,
    [WC2KB_KEY_F3] = WC2KB_C_VIEW0 + 1u,
    [WC2KB_KEY_F4] = WC2KB_C_VIEW0 + 2u,
    /* Ctrl/Alt + T H S M hang (app_fatal); Ctrl/Alt + O X Q R are stubs (Alt folds into Ctrl natively) */
    [0x2C] = WC2KB_C_CTRLB,    /* T */
    [0x33] = WC2KB_C_CTRLB,    /* H */
    [0x1B] = WC2KB_C_CTRLB,    /* S */
    [0x3A] = WC2KB_C_CTRLB,    /* M */
    [0x44] = WC2KB_C_CTRLB,    /* O */
    [0x22] = WC2KB_C_CTRLB,    /* X */
    [0x15] = WC2KB_C_CTRLB,    /* Q */
    [0x2D] = WC2KB_C_CTRLB,    /* R */
};

WC2KB_AI u32 wc2kb_is_mod(u32 c)
{
    return c < WC2KB_CODE_MAX && wc2kb_kcls[c] == WC2KB_C_MOD;
}

/* release every held key: no loop (it runs under SR.I = 15) */
WC2KB_AI void wc2kb_release(wc2kb_t *s)
{
    s->held.w[0] = 0u;
    s->held.w[1] = 0u;
    s->held.w[2] = 0u;
    s->held.w[3] = 0u;
    s->held.w[4] = 0u;
    s->dirs = 0u;
    s->start_pulse = 0u;
    s->kbd = 0u;
}

WC2KB_AI void wc2kb_push(wc2kb_t *s, u32 ev)
{
    if ((u8)(s->wr - s->rd) >= 16u) {
        s->drops++;
        return;
    }
    s->ring[s->wr & 15u] = (u16)ev;
    s->wr = (u8)(s->wr + 1u);
    s->events++;
}

static inline u32 wc2kb_pop(wc2kb_t *s, u32 *ev)
{
    if (s->rd == s->wr)
        return 0u;
    *ev = s->ring[s->rd & 15u];
    /* compiler barrier (final review m-3): the slot is read before rd frees it to the SR.I = 15 producer, rd is
     * stored every pop and wr is re-read every pop (no load / store moved across) */
    __asm__ __volatile__("" ::: "memory");
    s->rd = (u8)(s->rd + 1u);
    return 1u;
}

/* one keyboard record (k1 k2 k3 k4, already copied out of the chunk) */
WC2KB_AI void wc2kb_key(wc2kb_t *s, u32 k1, u32 k3, u32 code)
{
    u32 i, bit, was;
    s->dirs = (u8)(~k1 & WC2KB_DIRS);
    if (!(k3 & (WC2KB_MAKE | WC2KB_BREAK)) || code >= WC2KB_CODE_MAX)
        return;
    i = code >> 3;
    bit = wc2kb_bit[code & 7u];
    was = s->held.b[i] & bit;
    if (k3 & WC2KB_MAKE) {
        s->held.b[i] = (u8)(s->held.b[i] | bit);
        if (code == WC2KB_KEY_F10) {
            if (!was)
                s->start_pulse = (u8)WC2KB_START_PULSE;
        } else if (!wc2kb_is_mod(code) && (!was || WC2KB_REPEAT_EVENTS)) {
            wc2kb_push(s, (wc2kb_mods(s) << 8) | code);
        }
    }
    if (k3 & WC2KB_BREAK)
        s->held.b[i] = (u8)(s->held.b[i] & ~bit);
}

/* one record of a port walk (unrolled: no loop under the mask). left = records still to read on this port (1 for a
 * direct device, 6 for a 6P tap); w = WC2KB_W_* of this port. The first keyboard, the first mouse and the first pad
 * (type 0 / 1, >= 2 data bytes: a pad, a 3D pad, an analog stick) are kept, port 1 before port 2. */
#define WC2KB_WALK1                                                                     \
    if (ok && left && k < WC2IN_PERIPH_LEN) {                                           \
        u32 id_ = p[k], n_ = id_ & 0x0Fu;                                              \
        left--;                                                                         \
        if (id_ == WC2KB_ID_EMPTY) {                                                    \
            k += 1u;                                                                    \
        } else if (n_ == 0x0Fu || (id_ >> 4) == 0x0Fu || k + 1u + n_ > WC2IN_PERIPH_LEN) { \
            ok = 0u;                                                                    \
        } else {                                                                        \
            if (id_ == WC2KB_ID_KBD && !kb) {                                           \
                kb = k + 1u;                                                            \
                kw = w;                                                                 \
            } else if (id_ == WC2KB_ID_MOUSE && !ms) {                                  \
                ms = k + 1u;                                                            \
            } else if ((id_ >> 4) <= 1u && n_ >= 2u && !pd) {                           \
                pd = k;                                                                 \
            }                                                                           \
            k += 1u + n_;                                                               \
        }                                                                               \
    }
#define WC2KB_WALK6 WC2KB_WALK1 WC2KB_WALK1 WC2KB_WALK1 WC2KB_WALK1 WC2KB_WALK1 WC2KB_WALK1

/* Before wc2in_apply_ctx(). cnt = the ISR chunk counter 0x060D3108 (diagnostic). Reads and writes stay inside
 * p[0..32). On a FRESH chunk: walk port 1 then port 2 (each direct, a 6P tap or empty), keep the first keyboard,
 * mouse and pad, and rewrite the chunk IN PLACE to the one layout the native parser and wc2in_rewrite know:
 *   port 1 = the pad (left where it is when it is a direct port-1 pad, else moved there; a record of more than 6 data
 *            bytes is moved as a digital pad of its b0 b1), or 0xF0;
 *   port 2 = the mouse as a direct mouse (F1 E3 fl x y), or 0xF0.
 * The keyboard is decoded; a keyboard and no pad / mouse gets its pad from wc2kb_inject. */
WC2KB_AI u32 wc2kb_tap(wc2kb_t *s, volatile u8 *p, u32 cnt)
{
    u32 st = p[0], k = 1u, left, w, ok = 1u, kb = 0u, kw = 0u, ms = 0u, pd = 0u, o2 = 0u;
    u32 k1, k3, k4, fl, mx, my, pid, pn, d0, d1, d2, d3, d4, d5, o;
    if (st == WC2IN_ST_NONE) {
        left = 0u;
        w = 0u;
    } else if (st == WC2IN_ST_DIRECT) {
        left = 1u;
        w = WC2KB_W_P1;
    } else if (st == WC2KB_ID_TAP6) {
        left = 6u;
        w = WC2KB_W_P1TAP;
    } else {
        return WC2KB_T_NONE;                       /* a SEGA tap, an unknown status: native */
    }
    if (p[WC2KB_SEEN_AT] == WC2KB_SEEN)
        return WC2KB_T_STALE;                      /* already processed: a second parse of the same delivery */
    WC2KB_WALK6
    left = 0u;
    if (ok && k < WC2IN_PERIPH_LEN) {
        o2 = k;
        st = p[k];
        k++;
        if (st == WC2IN_ST_DIRECT) {
            left = 1u;
            w = WC2KB_W_P2;
        } else if (st == WC2KB_ID_TAP6) {
            left = 6u;
            w = WC2KB_W_P2TAP;
        }
    }
    WC2KB_WALK6
    s->last_cnt = cnt;
    if (!ok) {
        s->bails++;
        if (o2)
            p[o2] = (u8)WC2IN_ST_NONE;
        p[WC2KB_SEEN_AT] = (u8)WC2KB_SEEN;     /* the bail read nothing past the walk */
        return WC2KB_T_BAIL;
    }
    k1 = kb ? p[kb] : 0xFFu;
    k3 = kb ? p[kb + 2u] : 0u;
    k4 = kb ? p[kb + 3u] : 0u;
    fl = ms ? p[ms] : 0u;
    mx = ms ? p[ms + 1u] : 0u;
    my = ms ? p[ms + 2u] : 0u;
    pid = pd ? p[pd] : 0u;
    pn = pid & 0x0Fu;
    d0 = pd ? p[pd + 1u] : 0xFFu;
    d1 = pd ? p[pd + 2u] : 0xFFu;
    d2 = pn >= 3u ? p[pd + 3u] : 0u;
    d3 = pn >= 4u ? p[pd + 4u] : 0u;
    d4 = pn >= 5u ? p[pd + 5u] : 0u;
    d5 = pn >= 6u ? p[pd + 6u] : 0u;
    /* marked AFTER every read of the chunk: a full tap behind a 3D pad (or a port-1 keyboard) puts a record byte on
     * byte 30 (final review m-1; the walk, early review M-2) */
    p[WC2KB_SEEN_AT] = (u8)WC2KB_SEEN;
    if (pd == 1u && p[0] == WC2IN_ST_DIRECT) {
        o = 2u + pn;                               /* a direct port-1 pad: untouched */
    } else if (pd) {
        if (pn > 6u) {
            pid = WC2IN_ID_PAD;
            pn = 2u;
        }
        p[0] = (u8)WC2IN_ST_DIRECT;
        p[1] = (u8)pid;
        p[2] = (u8)d0;
        p[3] = (u8)d1;
        if (pn >= 3u)
            p[4] = (u8)d2;
        if (pn >= 4u)
            p[5] = (u8)d3;
        if (pn >= 5u)
            p[6] = (u8)d4;
        if (pn >= 6u)
            p[7] = (u8)d5;
        o = 2u + pn;
    } else {
        p[0] = (u8)WC2IN_ST_NONE;
        o = 1u;
    }
    if (ms && o + 4u < WC2IN_PERIPH_LEN) {
        p[o] = (u8)WC2IN_ST_DIRECT;
        p[o + 1u] = (u8)WC2IN_ID_MOUSE;
        p[o + 2u] = (u8)fl;
        p[o + 3u] = (u8)mx;
        p[o + 4u] = (u8)my;
    } else if (o < WC2IN_PERIPH_LEN) {
        p[o] = (u8)WC2IN_ST_NONE;
    }
    s->pad = (u8)(pd ? 1u : 0u);
    s->mouse = (u8)(ms ? 1u : 0u);
    if (s->start_pulse)
        s->start_pulse = (u8)(s->start_pulse - 1u);
    if (kb) {
        s->taps++;
        s->absent_n = 0u;
        s->kbd = 1u;
        s->kb_where = (u8)kw;
        wc2kb_key(s, k1, k3, k4);
        return WC2KB_T_FRESH;
    }
    if (s->absent_n < WC2KB_ABSENT_FRESH)
        s->absent_n = (u8)(s->absent_n + 1u);
    if (s->absent_n < WC2KB_ABSENT_FRESH)
        return WC2KB_T_NOKB;
    if (s->kbd || s->dirs || s->start_pulse ||
        (s->held.w[0] | s->held.w[1] | s->held.w[2] | s->held.w[3] | s->held.w[4]) != 0u)
        s->releases++;                              /* one release per pull */
    wc2kb_release(s);
    return WC2KB_T_ABSENT;
}

/* Between wc2in_apply_ctx() and wc2kb_inject(): the mouse in a menu. dy = its vertical movement this call (game delta
 * units, + = down; only a FRESH delivery carries one), folded into D-pad Up / Down steps of WC2KB_MENU_STEP, each held
 * for WC2KB_MENU_PULSE fresh deliveries and then released for WC2KB_MENU_GAP (rate-bounded; at most one step queued).
 * In a match: cleared (the mouse is the cursor there). */
WC2KB_AI void wc2kb_fold(wc2kb_t *s, s32 dy, u32 fresh)
{
    s32 a;
    if (s->map) {
        s->macc = 0;
        s->mpulse = 0u;
        s->mgap = 0u;
        return;
    }
    if (!fresh)
        return;
    a = s->macc + dy;
    if (a > WC2KB_MENU_STEP)
        a = WC2KB_MENU_STEP;
    if (a < -WC2KB_MENU_STEP)
        a = -WC2KB_MENU_STEP;
    if (s->mpulse) {
        s->mpulse = (u8)(s->mpulse - 1u);
        if (!s->mpulse)
            s->mgap = (u8)WC2KB_MENU_GAP;
    } else if (s->mgap) {
        s->mgap = (u8)(s->mgap - 1u);
    }
    if (!s->mpulse && !s->mgap && (a >= WC2KB_MENU_STEP || a <= -WC2KB_MENU_STEP)) {
        s->mdir = (u8)(a > 0 ? WC2IN_B0_DOWN : WC2IN_B0_UP);
        s->mpulse = (u8)WC2KB_MENU_PULSE;
        a = a > 0 ? a - WC2KB_MENU_STEP : a + WC2KB_MENU_STEP;
        s->msteps++;
    }
    s->macc = a;
}

/* After the fold: the keyboard as the port-1 pad. Idempotent. Never completes A+B+C+Start unless the pad did.
 *   no pad / mouse but a keyboard: a digital pad is synthesized (no dialog 28; it shows only with no device at all);
 *   a match with a pad or a mouse (map = 1): as before -- Alt = R, Shift = L, F10 = a Start pulse;
 *   a match with neither: also the arrows (not with Shift: then they scroll) = the D-pad (the cursor), Enter / keypad
 *     Enter / Space = C, Tab = A, Page Up / Down = L / R; Esc stays the hotkey Cancel (an event);
 *   anything else (a menu, a dialog, the stats screen; map = 0), with or without a pad: the arrows = the D-pad,
 *     Enter / Space = C, Esc = B, Tab = A, F10 = Start (held), Page Up / Down = L / R; the menu mouse steps. */
WC2KB_AI void wc2kb_inject(const wc2kb_t *s, volatile u8 *p)
{
    u32 m, b0, b1, o0, d;
    if (p[0] == WC2IN_ST_NONE && s->kbd) {
        p[0] = (u8)WC2IN_ST_DIRECT;
        p[1] = (u8)WC2IN_ID_PAD;
        p[2] = 0xFFu;
        p[3] = 0xFFu;
        p[4] = (u8)WC2IN_ST_NONE;
    }
    if (p[0] != WC2IN_ST_DIRECT || (p[1] >> 4) > 1u || (p[1] & 0x0Fu) < 2u)
        return;
    m = wc2kb_mods(s);
    b0 = o0 = p[2];
    b1 = p[3];
    if (s->start_pulse)
        b0 &= ~WC2IN_B0_START;
    if (s->kbd && (!s->map || !(s->pad | s->mouse))) {
        d = s->dirs;
        if (s->map && (m & WC2KB_M_SHIFT))
            d = 0u;
        b0 &= ~d;
        if (wc2kb_held(s, WC2KB_KEY_ENTER) || wc2kb_held(s, WC2KB_KEY_KPENTER) || wc2kb_held(s, WC2KB_KEY_SPACE))
            b0 &= ~WC2KB_PB_CONFIRM;
        if (wc2kb_held(s, WC2KB_KEY_TAB))
            b0 &= ~WC2KB_PB_TAB;
        if (wc2kb_held(s, WC2KB_KEY_PGUP))
            b1 &= ~WC2KB_PB1_PGUP;
        if (wc2kb_held(s, WC2KB_KEY_PGDN))
            b1 &= ~WC2KB_PB1_PGDN;
        if (!s->map && wc2kb_held(s, WC2KB_KEY_ESC))
            b0 &= ~WC2KB_PB_BACK;
        if (!s->map && wc2kb_held(s, WC2KB_KEY_F10))
            b0 &= ~WC2KB_PB_START;
    }
    if (!s->map && s->mpulse)
        b0 &= ~(u32)s->mdir;
    if ((b0 & WC2IN_COMBO) == 0u && (o0 & WC2IN_COMBO) != 0u)
        b0 = o0;
    if (s->map && (m & WC2KB_M_ALT) && !(m & WC2KB_M_SHIFT))
        b1 &= ~WC2IN_B1_R;
    if (s->map && (m & WC2KB_M_SHIFT) && !(m & WC2KB_M_ALT))
        b1 &= ~WC2IN_B1_L;
    if (b0 != o0)
        p[2] = (u8)b0;
    if (b1 != p[3])
        p[3] = (u8)b1;
}

/* Scrolling (foreground, per-frame call): 1 = take one step of (dx, dy) cells now. The numeric keypad (held bitmap)
 * always; the arrows (k1 level bits) when a pad or a mouse is the cursor, or with Shift (wc2-kbd2: with the keyboard
 * alone the arrows are the cursor). */
static inline u32 wc2kb_scroll(wc2kb_t *s, s32 *dx, s32 *dy)
{
    s32 x = 0, y = 0;
    u32 a = (s->pad | s->mouse) || (wc2kb_mods(s) & WC2KB_M_SHIFT) ? s->dirs : 0u;
    if ((a & WC2IN_B0_RIGHT) || wc2kb_held(s, WC2KB_KEY_KP6) || wc2kb_held(s, WC2KB_KEY_KP9) ||
        wc2kb_held(s, WC2KB_KEY_KP3))
        x += 1;
    if ((a & WC2IN_B0_LEFT) || wc2kb_held(s, WC2KB_KEY_KP4) || wc2kb_held(s, WC2KB_KEY_KP7) ||
        wc2kb_held(s, WC2KB_KEY_KP1))
        x -= 1;
    if ((a & WC2IN_B0_DOWN) || wc2kb_held(s, WC2KB_KEY_KP2) || wc2kb_held(s, WC2KB_KEY_KP1) ||
        wc2kb_held(s, WC2KB_KEY_KP3))
        y += 1;
    if ((a & WC2IN_B0_UP) || wc2kb_held(s, WC2KB_KEY_KP8) || wc2kb_held(s, WC2KB_KEY_KP7) ||
        wc2kb_held(s, WC2KB_KEY_KP9))
        y -= 1;
    *dx = x;
    *dy = y;
    if (!x && !y) {
        s->scroll_t = 0u;
        return 0u;
    }
    if (s->scroll_t) {
        s->scroll_t = (u8)(s->scroll_t - 1u);
        return 0u;
    }
    s->scroll_t = (u8)(WC2KB_SCROLL_EVERY - 1u);
    return 1u;
}

/* ---- what the key-down wrapper does with a key (docs/wc2/hotkey-resolver-re.md §5, coordinator 2026-11-06) ---- */
#define WC2KB_A_NONE        0u   /* swallowed: no meaning on WC2 */
#define WC2KB_A_NATIVE      1u   /* call the native hook with arg = its own (nState << 8 | nScan) code */
#define WC2KB_A_BLOCK       2u   /* swallowed: the native target hangs (app_fatal), is a stub, or is save / load */
#define WC2KB_A_VIEW_SAVE   3u   /* arg = 0..2 */
#define WC2KB_A_VIEW_LOAD   4u
#define WC2KB_A_HOTKEY      5u   /* arg = 'a'..'z' or WC2KB_HK_ESC: the status-panel resolver */

#define WC2KB_HK_ESC        0x10u   /* the hotkey byte of the Cancel ("\016") buttons */

static const u8 wc2kb_letters[26] = WC2KB_LETTERS;

/* the hotkey byte of a key number: 'a'..'z', 0x10 for Esc, 0 for anything else */
static inline u32 wc2kb_ascii(u32 c)
{
    u32 i;
    if (c == WC2KB_KEY_ESC)
        return WC2KB_HK_ESC;
    for (i = 0; i < 26u; i++)
        if (c == wc2kb_letters[i])
            return 'a' + i;
    return 0u;
}

static inline u32 wc2kb_action(u32 ev, u32 *arg)
{
    u32 c = ev & 0xFFu, m = (ev >> 8) & 0x0Fu, ctrl = m & (WC2KB_M_CTRL | WC2KB_M_ALT), k, a;
    *arg = 0u;
    if (c == 0u || c >= WC2KB_CODE_MAX)
        return WC2KB_A_NONE;                       /* scan 0 = EQUALS natively: a speed-up packet (RE §5.4) */
    k = wc2kb_kcls[c];
    if (k == WC2KB_C_BLOCK || (ctrl && (k & WC2KB_C_CTRLB)))
        return WC2KB_A_BLOCK;
    /* Ctrl+C: centre on the selection (native 0x060176C0 -> cell_set_pos, local view) */
    if ((m & WC2KB_M_CTRL) && c == 0x21u) {
        *arg = 0x0421u;
        return WC2KB_A_NATIVE;
    }
    /* speed: '-' / keypad '-' down, '=' ('+') / keypad '+' up (the native hook has '-' as UP: fixed here). It
     * sends 0x27, which the port ignores online (wc2_setup.h): a no-op online, by the coordinator's decision. */
    if (k == WC2KB_C_DOWN) {
        *arg = 0x004Au;
        return WC2KB_A_NATIVE;
    }
    if (k == WC2KB_C_UP) {
        *arg = 0x004Eu;
        return WC2KB_A_NATIVE;
    }
    /* F2-F4: glue-only views (the native range test misses F3 / F4, RE §5.3) */
    if (k >= WC2KB_C_VIEW0 && k <= WC2KB_C_VIEW0 + 2u) {
        if (ctrl)
            return WC2KB_A_BLOCK;            /* Ctrl/Alt + F2.. recall native slots (verifier note 6): swallowed */
        *arg = k - WC2KB_C_VIEW0;
        return (m & WC2KB_M_SHIFT) ? WC2KB_A_VIEW_SAVE : WC2KB_A_VIEW_LOAD;
    }
    /* letters and Esc: the resolver, only with no Ctrl / Alt (PC status_key_down) */
    a = wc2kb_ascii(c);
    if (a && !ctrl) {
        *arg = a;
        return WC2KB_A_HOTKEY;
    }
    return WC2KB_A_NONE;
}

/* ---- the resolver's pure part (hotkey-resolver-re.md §1.2, §2.1, §3.2). Game memory through WC2KB_MEM8 (the host
 * test maps it onto a fake image). ---- */
#ifndef WC2KB_MEM8
#define WC2KB_MEM8(a) (*(volatile const u8 *)(a))
#endif
#define WC2KB_A_GCARDS   0x060D1428UL   /* gCards: TCard[120] {u16 count, u16 pad, TButton *pBtns} */
#define WC2KB_NCARDS     120u
#define WC2KB_BTN_SIZE   28u
#define WC2KB_A_STRS     0x060CE654UL   /* sgpStatStrs: -> {u16 count, u16 offs[count]} ... */
#define WC2KB_CARD_BLANK 110u
#define WC2KB_A_SPECIAL  0x060D8578UL   /* sgbSpecialCard */
#define WC2KB_A_GROUP    0x060D8577UL   /* sgbGroupCard */
#define WC2KB_A_STCHANGE 0x060D8574UL   /* sgbStatusChange */
#define WC2KB_A_STATUNIT 0x060FBB10UL   /* gpStatUnit */
#define WC2KB_A_STATN    0x060FCE86UL   /* gbStatUnits */
#define WC2KB_A_GAMEMODE 0x060F682CUL   /* gwGameMode (u16), 3 = GAME_RUN */
#define WC2KB_GAME_RUN   3u
#define WC2KB_A_ACTDLG   0x00216E40UL   /* active_dialog */
#define WC2KB_A_ACTUNIT  0x060CE488UL   /* gpActionUnit */
#define WC2KB_A_BTNNUM   0x060CE498UL   /* gButtonNum */
#define WC2KB_A_SETCARD  0x06030AF8UL   /* status_set_card */
#define WC2KB_A_SND      0x0601800CUL   /* gamesnd_play(38 SND_BUTTON, 0, 1, 0) */
#define WC2KB_SND_BUTTON 38u

static inline u32 wc2kb_u16(u32 a)
{
    return ((u32)WC2KB_MEM8(a) << 8) | WC2KB_MEM8(a + 1u);
}

static inline u32 wc2kb_u32(u32 a)
{
    return (wc2kb_u16(a) << 16) | wc2kb_u16(a + 2u);
}

/* status_update's card (0x06032170-0x060321B2): special, else group, else the unit's own */
static inline u32 wc2kb_card(u32 special, u32 group, u32 unitcard)
{
    if (special != WC2KB_CARD_BLANK)
        return special;
    if (group != WC2KB_CARD_BLANK)
        return group;
    return unitcard;
}

/* the hotkey byte of status string w (1-based), bounds-checked (str_get_string app_fatals past the count) */
static inline u32 wc2kb_hk(u32 tbl, u32 w)
{
    if (!tbl || !w || w > wc2kb_u16(tbl))
        return 0u;
    return WC2KB_MEM8(tbl + wc2kb_u16(tbl + (w << 1)));
}

/* the first of the n records at btns whose hotkey is `ascii` and whose pfCanDisplay(bCanDisplayParm) is true; returns
 * the record's address, 0 for none. can(fn, parm) calls the predicate (only for a record whose letter matches). */
typedef u32 (*wc2kb_can_fn)(u32 fn, u32 parm);
static inline u32 wc2kb_find(u32 btns, u32 n, u32 tbl, u32 ascii, wc2kb_can_fn can)
{
    u32 i, b = btns;
    if (!btns || !ascii)
        return 0u;
    for (i = 0; i < n && i < 64u; i++, b += WC2KB_BTN_SIZE) {
        if (wc2kb_hk(tbl, wc2kb_u16(b + 14u)) != ascii)
            continue;
        if (!can(wc2kb_u32(b + 4u), WC2KB_MEM8(b + 12u)))
            continue;
        return b;
    }
    return 0u;
}

#endif
