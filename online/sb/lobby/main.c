/* lobby/main.c - AETHER ONLINE, the lobby-only disc: the call to the switchboard helper and the shared
 * online panel, with no game on the disc. A pick is loaded by the helper (MiSTer) or put in by hand. */

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <saturn_io/net.h>

#include "nlc.h"
#include "panel.h"
#include "sbc.h"
#include "sbdte.h"
#include "aether/screen.h"
#include "smpcpad.h"
#include "satcmd.h"
#include "p2bus.h"
#include "satret.h"
#include "verline.h"

#define TITLE   "AETHER ONLINE"           /* not "AETHER": the helper takes that program for Aether's menu */
/* never SB_CAP_LOADS_DISCS: the helper changes the disc for this program */
#define CAPS    (SB_CAPS | PANEL_CAPS | SB_CAP_PINGS)
#define ELL     "\x80"
#define TVSTAT  (*(volatile uint16_t*)0x25F80004u)

#ifndef LOBBY_VERSION
#define LOBBY_VERSION "dev"
#endif

/* ---- the frame clock sbc.c and nlc.c count with ---- */

uint32_t g_frames, g_fps = 60;
static bool g_last_vb;
static bool g_combo;                                  /* A+B+C+Start held: back to the Satiator menu */
#include "pads.h"

/* Also samples the pad (INTBACK at the frame edge, collected later): sbc.c waits on the helper in here, and a
 * press made while it waits must not be lost. */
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
        uint16_t now = pad_collect();
        pad_seen(now);
        if (pad_combo(now, g_frames)) g_combo = true;
    }
}

void tick(void) { tick_quiet(); }

bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }

static void next_frame(void)
{
    uint32_t f = g_frames;
    while (f == g_frames) tick_quiet();
}

/* ---- the call to the helper ---- */

static panel_t P;
/* footer: mkmanifest.py finds the version by this literal; exit_row: offer_satiator() */
static panel_host_t g_host = { .no_games = " None in the online folder", .footer = "v" LOBBY_VERSION, .can_rename = 2,
                               .nice = screen_title };
static bool g_sat_asked;
static bool g_open, g_on;
static dte_t g_dte = { .div = LINK_MODEM, .src = LINK_DEFAULT };
static int g_misses, g_retries;
static uint32_t g_retry_at, g_next_poll, g_loading_until;

static void on_frame(const uint8_t* p, uint16_t len, void* user) { (void)p; (void)len; (void)user; }

static void link_close(void)
{
    if (g_open) saturn_io_release();
    g_open = false;
    p2bus_end();
}

#include "p2dial.h"

/* The library's own waits: the card goes on under them. */
static uint32_t dial_clock(void* u)
{
    static uint32_t fields;
    static bool was;
    (void)u;
    bool vb = (TVSTAT & 0x0008) != 0;
    if (vb && !was) { fields++; screen_vblank(); p2dial_field(); }
    was = vb;
    return p2dial_ms(fields * 1000u / g_fps);
}

static bool link_init(saturn_io_mode_t mode, const char* number, uint8_t div)
{
    saturn_io_config_t cfg = SATURN_IO_DEFAULTS;
    link_close();
    cfg.profile = SATURN_IO_PROFILE_XBAND;
    cfg.on_frame = on_frame;
    cfg.mode = mode;
    cfg.dial_number = number;
    cfg.dial_timeout_secs = 30;
    cfg.advanced.use_irq = false;
    cfg.advanced.fixed_baud_divisor = div;
    if (mode == SATURN_IO_MODE_DIAL) cfg.advanced.clock_ms = dial_clock;
    (void)p2bus_choose();
    while (mode == SATURN_IO_MODE_DIAL ? p2bus_asks() : p2bus_waits()) tick_quiet();    /* a call left up may be the NetLink's */
    if (saturn_io_init(&cfg) != SATURN_IO_OK) return false;
    g_open = true;
    return true;
}

static void hang_up(void)
{
    nlc_escape();
    (void)nlc_cmd("ATH0", 0, 0);
    uint32_t end = g_frames + 3u * g_fps;
    while (before(end) && saturn_io_modem_dcd() == 1) { tick_quiet(); nlc_drain(); }
}

static void show(void) { panel_draw(&P, &screen_ops); }

/* A step's card, drawn now: what follows blocks. */
static void say(const char* step)
{
    panel_busy(&P, step);
    show();
}

/* ---- is there a Satiator: a short knock, for one row; satiator_return() asks at length ---- */

#define KNOCK_FIELDS 30u                  /* E000's EFLS */
#define LEAVE_FIELDS 15u                  /* 9300's MPED */

/* The pads and the frame clock go on in these waits. */
static bool cd_raises(uint16_t bit, uint32_t fields)
{
    for (uint32_t end = g_frames + fields; before(end); tick_quiet())
        if (SATC_HIRQ & bit) return true;
    return false;
}

static bool satiator_here(void)
{
    SATC_HIRQ = (uint16_t)~SATC_EFLS;
    if (satc_cmd(0xE000, 0x0000, 0x00C1, 0x05E7, 0, 0)) return false;
    bool here = cd_raises(SATC_EFLS, KNOCK_FIELDS) && !satc_cmd(0x0100, 0, 0, 0, 0, 0) && (SATC_CR(2) & 0xFF) == 2;
    SATC_HIRQ = (uint16_t)~SATC_MPED;
    /* back to CD mode, also for one that answers after the wait */
    if (!satc_cmd(0x9300, 0x0001, 0, 0, 0, 0) && here) (void)cd_raises(SATC_MPED, LEAVE_FIELDS);
    return here;
}

/* Once, with a page up that has a place for "Back to the Satiator menu": the row appears where a Satiator answers.
 * Never where the helper loads the discs, never over a request, and only while the CD block takes commands. */
static void offer_satiator(void)
{
    if (g_sat_asked || P.dirty || (sbc_helper_caps & SB_CAP_LAUNCH) || !(SATC_HIRQ & SATC_CMOK)) return;
    if (P.screen != PANEL_S_MORE && (P.screen != PANEL_S_LOBBY || P.online)) return;
    g_sat_asked = true;
    if (!satiator_here()) return;
    g_host.exit_row = "Back to the Satiator menu";
    if (P.online) g_next_poll = g_frames;                /* a poll builds More again */
    else panel_set_online(&P, 0, P.status, 0);
}

static void down(const char* why, bool retry)
{
    link_close();
    g_on = false;
    panel_busy(&P, 0);
    panel_set_online(&P, 0, why, 0);
    g_retry_at = retry && g_retries < 3 ? g_frames + (5u << g_retries++) * g_fps : 0;
}

static bool hello(int tries)
{
    char name[13];
    if (!sbc_hello_as(CAPS, tries, 0, TITLE, name)) return false;
    if (!(sbc_helper_caps & SB_CAP_LOBBY)) {
        sbc_bye(0);
        hang_up();
        down("Couldn't join the lobby", false);
        return true;
    }
    g_on = true;
    g_misses = g_retries = 0;
    g_next_poll = g_frames;
    panel_busy(&P, 0);
    panel_set_online(&P, 1, 0, name);
    return true;
}

static int rejoin(void)
{
    if (hello(2)) { if (g_on) dte_report(&g_dte); return 1; }
    return sbc_error == SB_E_CALL_ENDED ? -1 : 0;
}

#ifdef SB_P2LINK
static bool link_open(saturn_io_mode_t mode, const char* number, uint8_t div)
{
    return (link_init(mode, number, div) && saturn_io_open() == SATURN_IO_OK) ||
           (p2dial_late() && link_init(mode, number, div) && saturn_io_open() == SATURN_IO_OK);
}
#else
#define link_open(mode, number, div) (link_init(mode, number, div) && saturn_io_open() == SATURN_IO_OK)
#endif

/* what is there already, a call left up with its speed */
#define held_open() link_open(SATURN_IO_MODE_ANSWER, 0, dte_held(&g_dte))
static bool dial_open(uint8_t div) { return link_open(SATURN_IO_MODE_DIAL, SB_HELPER_CODE, div); }

#ifdef SB_P2LINK
static bool upd_open(void) { return p2bus_choose() && held_open(); }
#include "p2upd.h"
#include "aether/updbox.h"

static unsigned upd_pressed(void)
{
    unsigned in = g_combo ? PANEL_B : 0;        /* A+B+C+Start: back once the call is over with */
    presses_go(0);
    for (; g_presses && g_press[0].go; press_take(0)) in |= panel_button(g_press[0].button);
    return in;
}

/* Is there an update for what we are connected with? Asked before a call, never with one up. */
static void offer_update(void) { upd_box(&screen_ops, upd_pressed); }
#else
#define offer_update() ((void)0)
#endif

/* Re-attaches to a helper call left up (the MiSTer keeps it across a disc change), else dials the helper. */
static void connect(void)
{
    say("Looking for the modem" ELL);
    if (!held_open()) {
        down("No modem found", true);
        return;
    }
    if (saturn_io_modem_dcd() == 1) {
        say("Joining the lobby" ELL);
        if (dte_reattach(&g_dte, rejoin)) return;
        dte_drop(&g_dte, hang_up);
    }
    offer_update();
    say("Calling your DreamPi or PC" ELL);
    if (!dte_dial(&g_dte, dial_open)) {
        down("No modem found", true);
        return;
    }
    p2dial_begin();
    bool up = saturn_io_connect() == SATURN_IO_OK;
#ifdef SB_P2LINK
    if (p2dial_end(up)) {
        connect();
        p2dial_again(false);
        return;
    }
#endif
    if (!up) {
        down("Your DreamPi or PC didn't answer", true);
        return;
    }
    bool on = hello(4);
    if (!on || g_on) dte_dialled(&g_dte, on);
    if (on) return;
    dte_drop(&g_dte, hang_up);
    down("Your DreamPi or PC didn't answer", true);
}

/* To the Satiator menu; returns, on the call again, if it did not load. The card is up before anything that takes time. */
static void leave_disc(void)
{
    say("Back to the Satiator menu...");
    /* the helper ends the call on BYE: the menu's own call finds the line free */
    if (g_on && (sbc_helper_caps & SB_CAP_KEEP_LINE)) sbc_bye(SB_BYE_KEEP);
    else if (g_on) { sbc_bye(0); hang_up(); }
    link_close();
    g_on = false;
    /* A+B+C+Start held through the reset boots the BIOS CD player: wait for its release, at most 8 s. */
    for (uint32_t end = g_frames + 8u * g_fps; before(end) && (g_held & PAD_ABCS) == PAD_ABCS;) next_frame();
    int r = satiator_return();
    if (r == -1) { g_sat_asked = true; g_host.exit_row = 0; }
    g_retries = 0;
    connect();
    pad_forget();
    panel_message(&P, "Online", r == -1 || r == -3 ? "No Satiator answered." : "The Satiator menu did not load.");
}

static void poll(void)
{
    int r = panel_poll(&P);
    g_next_poll = g_frames + g_fps / 2u;
    if (r == 0) {
        if (sbc_error == SB_E_CALL_ENDED || saturn_io_modem_dcd() != 1 || ++g_misses >= 4)
            down("The call to the helper ended", true);
        return;
    }
    g_misses = 0;
    if (r == 2) (void)sbc_unready();        /* a START is for a game's disc, never this one */
}

int main(void)
{
    static char full[SB_VER_FULL], mid[SB_VER_MID];
    g_fps = (TVSTAT & 0x0001) ? 50 : 60;
    sb_version_lines("", LOBBY_VERSION, full, mid);
    screen_version(full, mid);
    screen_live(0);                     /* the card fades and pulses from the frame clock */
    screen_init();
    panel_init(&P, &g_host);
    connect();
    pad_forget();
    for (;;) {
        next_frame();
        int ev = pad_turn(&P);
        if (g_combo) { g_combo = false; ev = PANEL_EV_EXIT; }
        if (ev == PANEL_EV_CALL) { g_retries = 0; connect(); pad_forget(); }
        if (ev == PANEL_EV_EXIT) leave_disc();
        if (ev == PANEL_EV_NAMED && g_on) {
            if (sbc_set_name(panel_name(&P))) panel_set_online(&P, 1, 0, panel_name(&P));
            else panel_message(&P, "Online", "The helper did not take that name.");
        }
        if (ev == PANEL_EV_POLL && g_on) g_next_poll = g_frames;
        if (!g_on && g_retry_at && !before(g_retry_at)) { g_retry_at = 0; connect(); pad_forget(); }
        if (g_on && !before(g_next_poll)) poll();
        if (panel_loading(&P) && !g_loading_until) g_loading_until = g_frames + 20u * g_fps;
        if (!panel_loading(&P)) g_loading_until = 0;
        else if (!before(g_loading_until)) {    /* the helper's load_core resets this console; it did not */
            panel_busy(&P, 0);
            panel_message(&P, "Online", "The disc did not load. Put it in.");
        }
        if (P.dirty) show();
        offer_satiator();
    }
}
