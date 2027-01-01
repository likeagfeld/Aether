/* adapter/main.c - AETHER WIFI ADAPTER TOOL, a disc of its own: the WiFi adapter's version and WiFi, its update, and the way back to
 * BlueRetro. The pad is in port 1, the adapter in port 2. It makes no call and never opens a NetLink modem. */

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <saturn_io/net.h>

#include "nlc.h"
#include "panel.h"
#include "sbdte.h"
#include "aether/screen.h"
#include "smpcpad.h"
#include "p2bus.h"
#include "satret.h"
#include "verline.h"

#define TVSTAT  (*(volatile uint16_t*)0x25F80004u)

uint32_t g_frames, g_fps = 60;
static bool g_last_vb, g_combo;
static uint8_t g_port2;                               /* what the last read of the pads saw in port 2: 0 nothing */
#include "lobby/pads.h"

/* The status byte of port 2's block: how many devices are there. */
static uint8_t port2_seen(void)
{
    int o = 0, n;
#define OREG(i) (*(volatile uint8_t*)SMPC_OREG(i))
    for (n = OREG(o++) & 0x0F; n && o < 31; n--) o += OREG(o) == 0xFF ? 1 : 1 + (OREG(o) & 0x0F);
    return o < 32 ? OREG(o) & 0x0F : 0;
#undef OREG
}

void tick_quiet(void)
{
    bool vb = (TVSTAT & 0x0008) != 0;
    if (vb && !g_last_vb) {
        g_frames++;
        screen_vblank();
        if (!g_pad_busy && !(*(volatile uint8_t*)SMPC_SF & 1)) pad_begin();
    }
    g_last_vb = vb;
    if (g_pad_busy && !(*(volatile uint8_t*)SMPC_SF & 1)) {
        g_port2 = pad_port2_link ? 0 : port2_seen();
        uint16_t now = pad_collect();
        pad_seen(now);
        if (pad_combo(now, g_frames)) g_combo = true;
    }
}

void tick(void) { tick_quiet(); }

bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }

const char panel_keys[1];                             /* screen.c's name keyboard, which this disc never draws */

static bool g_open;

static void on_frame(const uint8_t* p, uint16_t len, void* user) { (void)p; (void)len; (void)user; }

static void link_close(void)
{
    if (g_open) saturn_io_release();
    g_open = false;
    p2bus_end();
}

static bool tool_open(void)
{
    saturn_io_config_t cfg = SATURN_IO_DEFAULTS;
    link_close();
    g_port2 = 0;                                      /* an adapter's lines can look like a pad's until the next read */
    if (!p2bus_choose()) return false;                /* never the modem */
    cfg.profile = SATURN_IO_PROFILE_XBAND;
    cfg.on_frame = on_frame;
    cfg.mode = SATURN_IO_MODE_ANSWER;
    cfg.advanced.use_irq = false;
    cfg.advanced.fixed_baud_divisor = LINK_MODEM;
    while (p2bus_asks()) tick_quiet();
    if (saturn_io_init(&cfg) != SATURN_IO_OK) { p2bus_end(); return false; }
    g_open = true;
    if (saturn_io_open() != SATURN_IO_OK) { link_close(); return false; }
    if (saturn_io_modem_dcd() == 1) {                 /* a call that was left up: the adapter does nothing of this during one */
        nlc_escape();
        (void)nlc_cmd("ATH0", 0, 0);
        for (uint32_t end = g_frames + 3u * g_fps; before(end) && saturn_io_modem_dcd() == 1;) { tick_quiet(); nlc_drain(); }
    }
    return true;
}

static bool tool_other(void) { return g_port2 != 0; }

#include "tool.h"

static void draw(void)
{
    static tool_page_t p, was;
    const panel_draw_t* d = &screen_ops;
    tool_page(&p);
    if (p.text == p.buf) p.text = 0;                  /* two pages are the same page: by what they say, not by where it stands */
    if (!memcmp(&p, &was, sizeof(p))) return;
    was = p;
    d->begin(d->user);
    if (!p.rows) {
        panel_card_t c = { p.busy ? PANEL_CARD_BUSY : PANEL_CARD_MESSAGE, 0, p.text ? p.text : p.buf, 0, p.hint };
        screen_bar(p.bar);
        d->card(d->user, &c);
    } else {
        static panel_row_t rows[TL_LIST];
        memset(rows, 0, sizeof(rows));
        for (int i = 0; i < p.rows; i++) strncpy(rows[i].text, p.row[i], PANEL_ROW_W);
        d->window(d->user, PANEL_WIN_X, PANEL_WIN_Y, PANEL_WIN_W, PANEL_WIN_H);
        d->text(d->user, PANEL_WIN_X + 6, PANEL_WIN_Y + 4, PANEL_CAPTION, p.title);
        for (int i = 0; i < 2; i++) if (p.head[i][0]) d->text(d->user, PANEL_LIST_X, PANEL_LIST_Y + 14 * i, PANEL_INK, p.head[i]);
        d->list(d->user, PANEL_LIST_X, PANEL_LIST_Y + 40, rows, p.rows, p.cur);
        for (int i = 0; i < 2; i++) if (p.note[i][0]) d->text(d->user, PANEL_LIST_X, PANEL_LIST_Y + 82 + 14 * i, PANEL_GREY, p.note[i]);
        d->text(d->user, PANEL_WIN_X + 6, PANEL_WIN_Y + PANEL_WIN_H - 12, PANEL_GREY, p.hint);
    }
    d->end(d->user);
}

static unsigned keys(void)
{
    unsigned k = 0;
    presses_go(0);
    for (; g_presses && g_press[0].go; press_take(0)) {
        uint16_t b = g_press[0].button;
        k |= b == PAD_UP ? TK_UP : b == PAD_DOWN ? TK_DOWN : b == PAD_A || b == PAD_C ? TK_YES : b == PAD_B ? TK_NO : 0;
    }
    return k;
}

static void leave(void)
{
    link_close();
    tool_say("Back to the Satiator menu...");
    draw();
    for (uint32_t end = g_frames + 8u * g_fps; before(end) && (g_held & PAD_ABCS) == PAD_ABCS;) tick_quiet();
    for (uint32_t f = g_frames + 2u; before(f);) tick_quiet();
    int r = satiator_return();
    tool_find();
    tool_say(r == -1 || r == -3 ? "No Satiator answered. Switch the Saturn off to leave." : "The Satiator menu did not load.");
}

int main(void)
{
    static char full[SB_VER_FULL], mid[SB_VER_MID];
    g_fps = (TVSTAT & 0x0001) ? 50 : 60;
    sb_version_lines("", LOBBY_VERSION, full, mid);
    screen_version(full, mid);
    screen_live(0);
    screen_init();
    tool_find();
    for (;;) {
        for (uint32_t f = g_frames; f == g_frames;) tick_quiet();
        bool out = tool_step(keys());
        if (g_combo) { g_combo = false; out |= tool_may_leave(); }
        if (out) { leave(); pad_forget(); }
        draw();
    }
}
