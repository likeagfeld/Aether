/* lobby/main.c's way onto the helper's call (run.sh cuts its functions into connect.inc) on a scripted modem, helper and
 * Satiator: the steps in order, and when and how long the Satiator is asked. */

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "panel.h"
#include "sbc.h"

typedef enum { SATURN_IO_MODE_ANSWER, SATURN_IO_MODE_DIAL } saturn_io_mode_t;
enum { SATURN_IO_OK = 0 };

/* efls, mped: the fields until the CD block raises them (0: never); type: what 0100 says in CR3's low byte */
static struct { bool modem, call_up, answers, reattaches; uint32_t caps, efls, mped; uint16_t type; } k;
static uint16_t g_hirq, g_cr2;
static uint32_t g_efls_at, g_mped_at;
#define SATC_HIRQ g_hirq
#define SATC_CR(n) g_cr2
#define SATC_CMOK 0x0001
#define SATC_EFLS 0x0200
#define SATC_MPED 0x0800
static char g_log[512];
static uint32_t g_caps_said;
static const char* g_title_said;
static panel_t P;
static panel_host_t g_host;
static bool g_sat_asked, g_open, g_on;
static int g_misses, g_retries;
static uint32_t g_retry_at, g_next_poll, g_frames, g_fps = 60;
uint32_t sbc_helper_caps;
int sbc_error;

static void say_log(const char* s) { strcat(g_log, s); strcat(g_log, ";"); }
static void say(const char* s) { say_log(s); }
static void offer_update(void) { say_log("offer"); }     /* ../../p2upd.h: before a dial, never with a call up */
static bool link_init(saturn_io_mode_t m, const char* n, uint8_t div) { (void)n; (void)div; if (m == SATURN_IO_MODE_DIAL) k.call_up = false; g_open = true; return true; }
static void link_close(void) { g_open = false; k.call_up = false; }
static int saturn_io_open(void) { return k.modem ? SATURN_IO_OK : 1; }
static int saturn_io_modem_dcd(void) { return k.call_up; }
static int saturn_io_connect(void) { say_log("dial"); k.call_up = k.answers; return k.answers ? SATURN_IO_OK : 1; }
static void hang_up(void) { say_log("hang up"); k.call_up = false; }
static bool before(uint32_t t) { return (int32_t)(g_frames - t) < 0; }
static void tick_quiet(void)
{
    g_frames++;
    if (g_efls_at && !before(g_efls_at)) { g_hirq |= SATC_EFLS; g_efls_at = 0; }
    if (g_mped_at && !before(g_mped_at)) { g_hirq |= SATC_MPED; g_mped_at = 0; }
}
static int satc_cmd(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t wait, uint32_t spins)
{
    char t[24];
    (void)b; (void)c; (void)d; (void)spins;
    snprintf(t, sizeof(t), wait ? "%04X WAITS" : "%04X", a);
    say_log(t);
    if (a == 0xE000) g_efls_at = k.efls ? g_frames + k.efls : 0;
    if (a == 0x0100) g_cr2 = k.type;
    if (a == 0x9300) g_mped_at = k.mped ? g_frames + k.mped : 0;
    return 0;
}
#define MODEM_DCD() k.call_up
#include "fake_dte.h"
void sbc_bye(uint8_t r) { say_log(r == SB_BYE_KEEP ? "bye, keep the line" : "bye"); }
bool sbc_hello_as(uint32_t caps, int tries, uint32_t game, const char* title, char name[13])
{
    (void)tries; (void)game;
    say_log("hello");
    g_caps_said = caps;
    g_title_said = title;
    strcpy(name, "MIKA");
    if (!k.reattaches && !strstr(g_log, "dial")) { sbc_error = SB_E_NO_ANSWER; return false; }
    sbc_helper_caps = k.caps;
    return true;
}
void panel_busy(panel_t* p, const char* c) { (void)p; (void)c; }
void panel_set_online(panel_t* p, int on, const char* why, const char* me) { (void)me; p->online = on; p->status = why; p->dirty = 1; }

/* the pads: A+B+C+Start let go at g_let_go; the Satiator's answer */
#include "smpcpad.h"
static uint16_t g_held;
static uint32_t g_let_go;
static void next_frame(void) { tick_quiet(); if (!before(g_let_go)) g_held = 0; }
static int g_sat_said;
static void pad_forget(void) {}
static int satiator_return(void) { say_log(g_held ? "reset, still held" : "reset"); return g_sat_said; }
void panel_message(panel_t* p, const char* title, const char* msg) { (void)p; (void)title; say_log(msg); }

#include "connect.inc"

static int checks, fails;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL %s: ", name); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void boot(void)
{
    memset(&P, 0, sizeof(P));
    g_log[0] = '\0';
    g_host.exit_row = 0;
    g_sat_asked = g_on = false;
    g_retries = 0;
    sbc_helper_caps = 0;
    k.modem = k.answers = true;
    k.call_up = k.reattaches = false;
    k.efls = k.mped = 0;
    k.type = 0;
    g_hirq = SATC_CMOK;
    P.screen = PANEL_S_LOBBY;
    k.caps = SB_CAPS | SB_CAP_LOBBY;
}

/* the main loop's call with this page up; the fields it took */
static unsigned g_took;
static unsigned knock(int screen, int dirty)
{
    uint32_t t = g_frames;
    g_log[0] = '\0';
    P.screen = screen;
    P.dirty = dirty;
    offer_satiator();
    return g_took = (unsigned)(g_frames - t);
}

#define LOOK "Looking for the modem\x80;"
#define CALL "offer;Calling your DreamPi or PC\x80;"

int main(void)
{
    const char* name = "the first dial";
    boot();
    connect();
    CHECK(!strcmp(g_log, LOOK CALL "dial;hello;"), "nothing but the call: '%s'", g_log);
    CHECK(g_on && !g_host.exit_row, "online, no row back yet");
    CHECK(dte_reports == 1, "the line's speed said once: %d", dte_reports);
    CHECK(!strcmp(g_title_said, "AETHER ONLINE"), "title '%s'", g_title_said);
    CHECK((g_caps_said & SB_CAP_PINGS) && (g_caps_said & SB_CAP_ROOMS) && !(g_caps_said & SB_CAP_LOADS_DISCS), "caps %X", (unsigned)g_caps_said);
    CHECK(g_caps_said & 0x800000u, "the rooms' own seats asked for: caps %X", (unsigned)g_caps_said);
    CHECK(!knock(0, 0) && !strcmp(g_log, ""), "the lobby has no such row: '%s'", g_log);
    CHECK(!knock(PANEL_S_MORE, 1) && !strcmp(g_log, "") && !g_sat_asked, "the page is drawn first");

    name = "More, no Satiator, no answer";
    CHECK(knock(PANEL_S_MORE, 0) == 30 && !strcmp(g_log, "E000;9300;") && !g_host.exit_row, "%u fields, '%s'", g_took, g_log);
    CHECK(!knock(PANEL_S_MORE, 0) && !strcmp(g_log, ""), "asked once: '%s'", g_log);

    name = "More, a drive that is no Satiator";
    boot();
    connect();
    k.efls = 3;
    CHECK(knock(PANEL_S_MORE, 0) == 3 && !strcmp(g_log, "E000;0100;9300;") && !g_host.exit_row, "%u fields, '%s'", g_took, g_log);

    name = "More, a Satiator";
    boot();
    connect();
    k.efls = k.mped = 2;
    k.type = 2;
    g_next_poll = 0xFFFF;
    CHECK(knock(PANEL_S_MORE, 0) == 4 && !strcmp(g_log, "E000;0100;9300;") && g_host.exit_row, "%u fields, '%s'", g_took, g_log);
    CHECK(g_next_poll == g_frames, "More is built again at once");

    name = "a Satiator that never says it is back in CD mode";
    boot();
    connect();
    k.efls = 29;
    k.type = 2;
    CHECK(knock(PANEL_S_MORE, 0) == 44 && g_host.exit_row, "%u fields: under a second", g_took);

    name = "a slow Satiator";
    boot();
    connect();
    k.efls = 40;
    k.type = 2;
    CHECK(knock(PANEL_S_MORE, 0) == 30 && !strcmp(g_log, "E000;9300;") && !g_host.exit_row, "only the row is lost: '%s'", g_log);

    name = "a helper that loads the discs";
    boot();
    k.caps |= SB_CAP_LAUNCH;
    connect();
    CHECK(!knock(PANEL_S_MORE, 0) && !strcmp(g_log, "") && !g_sat_asked, "never asked: '%s'", g_log);

    name = "a CD block that takes no command";
    boot();
    connect();
    g_hirq = 0;
    CHECK(!knock(PANEL_S_MORE, 0) && !strcmp(g_log, "") && !g_sat_asked, "left alone: '%s'", g_log);

    name = "no call";
    boot();
    k.answers = false;
    k.efls = k.mped = 2;
    k.type = 2;
    connect();
    CHECK(!strstr(g_log, "E000"), "not before the page: '%s'", g_log);
    CHECK(knock(PANEL_S_LOBBY, 0) == 4 && g_host.exit_row && P.dirty, "the row appears on the page: '%s'", g_log);

    name = "a call left up";
    boot();
    k.call_up = k.reattaches = true;
    connect();
    CHECK(!strcmp(g_log, LOOK "Joining the lobby\x80;hello;") && g_on, "'%s'", g_log);

    name = "no modem";
    boot();
    k.modem = false;
    connect();
    CHECK(!strcmp(P.status, "No modem found") && g_retry_at, "'%s'", P.status);

    name = "three retries";
    boot();
    k.answers = false;
    for (int i = 0; i < 4; i++) {
        connect();
        CHECK(!strcmp(P.status, "Your DreamPi or PC didn't answer"), "'%s'", P.status);
        CHECK(g_retry_at == (i < 3 ? g_frames + (uint32_t)(5 << i) * 60u : 0u), "retry %d at %u", i, (unsigned)g_retry_at);
    }

    name = "a helper with no lobby";
    boot();
    k.caps = SB_CAPS & ~SB_CAP_LOBBY;
    connect();
    CHECK(!g_on && !g_retry_at && !strcmp(P.status, "Couldn't join the lobby"), "'%s'", P.status);

    name = "A+B+C+Start in the lobby";
    boot();
    connect();
    g_log[0] = '\0';
    g_held = PAD_ABCS;
    g_let_go = g_frames + 50;
    g_sat_said = -1;
    g_host.exit_row = "Back to the Satiator menu";
    leave_disc();
    CHECK(!strcmp(g_log, "Back to the Satiator menu...;bye;hang up;reset;" LOOK CALL "dial;hello;No Satiator answered.;"),
          "the card first, then the call's end: '%s'", g_log);
    CHECK(g_on && g_sat_asked && !g_host.exit_row, "on the call again, and the row gone");

    name = "A+B+C+Start, a helper that keeps the line";
    boot();
    k.caps |= SB_CAP_KEEP_LINE;
    connect();
    g_log[0] = '\0';
    g_sat_said = -5;
    leave_disc();
    CHECK(!strncmp(g_log, "Back to the Satiator menu...;bye, keep the line;reset;", 54), "'%s'", g_log);
    CHECK(strstr(g_log, "The Satiator menu did not load.;") != 0, "'%s'", g_log);

    name = "Back to the Satiator menu, no call";
    boot();
    k.answers = false;
    connect();
    g_log[0] = '\0';
    g_sat_said = -1;
    leave_disc();
    CHECK(!strncmp(g_log, "Back to the Satiator menu...;reset;", 35), "'%s'", g_log);

    printf("test_connect: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
