/* lobby/main.c's way onto the helper's call (run.sh cuts its functions into connect.inc) on a scripted modem, helper and
 * Satiator: the steps in order, and when the Satiator is asked. */

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "panel.h"
#include "sbc.h"

typedef enum { SATURN_IO_MODE_ANSWER, SATURN_IO_MODE_DIAL } saturn_io_mode_t;
enum { SATURN_IO_OK = 0 };

static struct { bool modem, call_up, answers, reattaches, satiator; uint32_t caps; } k;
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
static bool link_init(saturn_io_mode_t m, const char* n) { (void)n; if (m == SATURN_IO_MODE_DIAL) k.call_up = false; g_open = true; return true; }
static void link_close(void) { g_open = false; k.call_up = false; }
static int saturn_io_open(void) { return k.modem ? SATURN_IO_OK : 1; }
static int saturn_io_modem_dcd(void) { return k.call_up; }
static int saturn_io_connect(void) { say_log("dial"); k.call_up = k.answers; return k.answers ? SATURN_IO_OK : 1; }
static int nlc_modem_reset(int n) { return n; }
static void hang_up(void) { k.call_up = false; }
static int satc_api(void) { say_log(k.call_up ? "KNOCK ON A CALL" : "knock"); return k.satiator; }
static void satc_cd_mode(void) { say_log("cd"); }
void sbc_reattach_marker(void) {}
void sbc_bye(uint8_t r) { (void)r; }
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
void panel_set_online(panel_t* p, int on, const char* why, const char* me) { (void)me; p->online = on; p->status = why; }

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
    k.call_up = k.reattaches = k.satiator = false;
    k.caps = SB_CAPS | SB_CAP_LOBBY;
}

#define LOOK "Looking for the modem\x80;"
#define CALL "Calling your DreamPi or PC\x80;"

int main(void)
{
    const char* name = "no Satiator";
    boot();
    connect();
    CHECK(!strcmp(g_log, LOOK "knock;" CALL "dial;hello;"), "'%s'", g_log);
    CHECK(g_on && !g_host.exit_row, "online, no row back");
    CHECK(!strcmp(g_title_said, "AETHER ONLINE"), "title '%s'", g_title_said);
    CHECK((g_caps_said & SB_CAP_PINGS) && (g_caps_said & SB_CAP_ROOMS) && !(g_caps_said & SB_CAP_LOADS_DISCS), "caps %X", (unsigned)g_caps_said);
    down("The call to the helper ended", true);
    g_log[0] = '\0';
    connect();
    CHECK(!strstr(g_log, "knock"), "asked once: '%s'", g_log);

    name = "a Satiator";
    boot();
    k.satiator = true;
    connect();
    CHECK(!strcmp(g_log, LOOK "knock;cd;" CALL "dial;hello;") && g_host.exit_row, "'%s'", g_log);

    name = "a call left up";
    boot();
    k.call_up = k.reattaches = k.satiator = true;
    connect();
    CHECK(!strcmp(g_log, LOOK "Joining the lobby\x80;hello;") && g_on, "'%s'", g_log);
    CHECK(!g_host.exit_row, "not asked during it");
    down("The call to the helper ended", true);
    CHECK(strstr(g_log, "knock;cd;") && g_host.exit_row, "asked once it ended: '%s'", g_log);
    CHECK(!strstr(g_log, "KNOCK"), "never on a call");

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
        CHECK(g_retry_at == (i < 3 ? (uint32_t)(5 << i) * 60u : 0u), "retry %d at %u", i, (unsigned)g_retry_at);
    }

    name = "a helper with no lobby";
    boot();
    k.caps = SB_CAPS & ~SB_CAP_LOBBY;
    connect();
    CHECK(!g_on && !g_retry_at && !strcmp(P.status, "Couldn't join the lobby"), "'%s'", P.status);

    printf("test_connect: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
