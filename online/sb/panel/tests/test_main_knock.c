/* p2dial.h in ../../main.c's dial and, with LOBBY, in ../../lobby/main.c's: an adapter that missed the first knocks is asked again while the
 * NetLink dials, and which of the two gets the call. run.sh takes the functions out of the two. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define SB_P2LINK
#define FPS 60u
#define NEVER 99999u
#ifdef LOBBY
#define NAME "test_main_knock, the lobby disc"
#else
#define NAME "test_main_knock"
#endif
static int checks, fails;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

typedef enum { SATURN_IO_OK, SATURN_IO_ERR_TIMEOUT } saturn_io_status_t;
typedef enum { NLC_NONE, NLC_OK } nlc_result_t;
typedef struct { int n; } dte_t;
static dte_t g_dte;
static uint32_t g_frames, g_fps = FPS;
static bool g_helper_expected;
static unsigned beam, fields;            /* the beam; the fields of all the dials */
#define TVSTAT (beam++ & 1 ? 0x0008 : 0)
#define words(a, b) (b)
#define CALLING ""

static unsigned back, carrier;          /* the field of the dial in which the adapter answers again, and the modem's carrier comes */
static unsigned now, knocks, last_knock, dials, boots;
static bool on_adapter, dialling, line_up;
static char sent[64];

static void say(const char* s) { (void)s; }
static void screen_vblank(void) { fields++; now++; }
static int saturn_io_modem_dcd(void) { return !on_adapter && now >= carrier; }
static int p2bus_knock(void)
{
    CHECK(!on_adapter, "a knock with the adapter chosen");
    CHECK(now < carrier, "a knock after the carrier");
    knocks++, last_knock = now;
    return now >= back;
}
static uint8_t p2bus_force;
static int p2bus_on(void) { return on_adapter; }
static int p2bus_choose(void) { return on_adapter = back != NEVER; }
static int saturn_io_write_raw(const uint8_t* b, int n) { strncat(sent, (const char*)b, (size_t)n); dialling = false; return n; }
static nlc_result_t nlc_cmd(const char* c, char* i, int m) { (void)i; (void)m; CHECK(!dialling, "%s while it dials", c); strcat(sent, c); return NLC_OK; }
static void nlc_drain(void) {}
static bool before(uint32_t t) { return (int32_t)(g_frames - t) < 0; }
static void tick_quiet(void) { g_frames++; }
static void link_close(void) { CHECK(!dialling, "let go while it dials"); }
static bool dial_open(uint8_t d) { (void)d; return true; }
#ifndef LOBBY
#define dial_open_late dial_open
#endif
static bool dte_dial(dte_t* d, bool (*open)(uint8_t)) { (void)d; return open(0); }
static void dte_dialled(dte_t* d, bool on) { (void)d; (void)on; }
static void dte_drop(dte_t* d, void (*h)(void)) { (void)d; (void)h; }
#ifdef LOBBY
#define ELL ""
enum { SATURN_IO_MODE_ANSWER };
static bool g_on;
static uint8_t dte_held(dte_t* d) { (void)d; return 0; }
static bool link_open(int m, const char* n, uint8_t d) { (void)m; (void)n; (void)d; boots++; return true; }
static int rejoin(void) { return 0; }
static void offer_update(void) {}
static bool dte_reattach(dte_t* d, int (*r)(void)) { (void)d; (void)r; return false; }
static void hang_up(void) {}
static bool hello(int n) { (void)n; return g_on = true; }
static void down(const char* why, bool retry) { (void)why; (void)retry; g_helper_expected = true; }
#else
static void helper_hang_up(void) {}
static bool helper_hello(void) { return true; }
#endif
static saturn_io_status_t saturn_io_connect(void);

#include "main_knock.inc"

static saturn_io_status_t saturn_io_connect(void)
{
    uint32_t end = dial_clock(0) + 30000u;

    dials++, now = 0;
    dialling = !on_adapter;
    while ((int32_t)(dial_clock(0) - end) < 0)
        if (on_adapter || now >= carrier) { dialling = false; return line_up = true, SATURN_IO_OK; }
    if (now >= 1800) dialling = false;                  /* the modem's own time (S7) */
    return SATURN_IO_ERR_TIMEOUT;
}
#ifdef LOBBY
static bool call(void) { g_on = false; now = 0; connect(); boots--; return g_on; }     /* one look for a call before the first dial */
#else
static bool helper_boot(void) { boots++; return helper_dial(); }
static bool call(void) { return helper_dial(); }
#endif

static bool dial(unsigned adapter, unsigned modem)
{
    back = adapter, carrier = modem;
    now = knocks = last_knock = dials = boots = fields = 0;
    on_adapter = line_up = g_helper_expected = false;
    sent[0] = '\0';
    return call();
}

int main(void)
{
    for (unsigned n = 1; n < 150; n += 7) {
        CHECK(dial(n, 900) && on_adapter && boots == 1 && dials == 2, "back in field %u: %u dials", n, dials);
        CHECK(!strcmp(sent, "\rATH0"), "the modem was told '%s'", sent);
        CHECK(knocks == n || knocks == n + 1, "back in field %u after %u knocks", n, knocks);
    }
    CHECK(dial(NEVER, 900) && !on_adapter && dials == 1 && !sent[0], "no adapter: the NetLink's call");
    CHECK(knocks <= 150 && last_knock <= 150 && fields <= 902, "%u knocks, the last in field %u, the call after %u", knocks, last_knock, fields);
    CHECK(dial(151, 900) && !on_adapter && !sent[0], "an adapter back after 2.5 s took the call");
    CHECK(dial(40, 40) && !on_adapter && !sent[0], "carrier first");
    CHECK(dial(41, 40) && !on_adapter && !sent[0], "back after the carrier");
    CHECK(!dial(NEVER, NEVER) && g_helper_expected && knocks <= 150, "nobody answers");
    CHECK(dial(NEVER, 900) && knocks > 100, "the next call knocks again: %u", knocks);
    printf(NAME ": %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
