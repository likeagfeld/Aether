/* ../../main.c's and, with LOBBY, ../../lobby/main.c's wait for an adapter's first word on its call: the screen's
 * clock goes on meanwhile, and nothing is asked of the link before. run.sh takes the functions out of the two. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define SB_P2LINK
#define SB_HELPER_CODE "0"
#ifdef LOBBY
#define NAME "test_main_answer, the lobby disc"
#else
#define NAME "test_main_answer"
#endif
static int checks, fails;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

typedef enum { SATURN_IO_OK, SATURN_IO_ERR_TIMEOUT } saturn_io_status_t;
typedef struct {
    int profile, mode, dial_timeout_secs;
    void (*on_frame)(void);
    const char* dial_number;
    struct { bool use_irq; int fixed_baud_divisor; uint32_t (*clock_ms)(void*); } advanced;
} saturn_io_config_t;
#define SATURN_IO_DEFAULTS { 0 }
typedef enum { SATURN_IO_MODE_ANSWER, SATURN_IO_MODE_DIAL } saturn_io_mode_t;
static int g_dte;
static uint32_t g_frames, g_fps = 60;
static bool g_open;

static bool adapter, on, modem;         /* one is there; it is chosen; a NetLink is there */
static unsigned silent, asked, pictures;        /* the fields for which it says nothing */
static unsigned late;                   /* the field from which it answers a knock */
static uint8_t p2bus_force;

static void on_frame(void) {}
static uint32_t dial_clock(void* u) { (void)u; return 0; }
static void tick_quiet(void) { g_frames++; pictures++; }
static int dte_held(int* d) { return *d; }
static bool before(uint32_t t) { return (int32_t)(g_frames - t) < 0; }
static void wait_frames(uint32_t n) { while (n--) tick_quiet(); }
static int p2bus_on(void) { return on; }
static int p2bus_choose(void) { return on = adapter && pictures >= late; }
static int p2bus_knock(void) { return 0; }
static int p2bus_asks(void) { if (!on || asked >= silent) return 0; asked++; return asked < silent; }
#define p2bus_waits p2bus_asks           /* whose call it is: test_p2bus.c */
static int saturn_io_modem_dcd(void) { return 0; }
static void saturn_io_write_raw(const uint8_t* b, int n) { (void)b; (void)n; }
enum { NLC_OK };
static int nlc_cmd(const char* c, char* i, int m) { (void)c; (void)i; (void)m; return NLC_OK; }
static void nlc_drain(void) {}
static void link_close(void);
static saturn_io_status_t link_touched(void)
{
    CHECK(!on || asked >= silent, "the link is read %u fields before the adapter's word: the picture stands still", silent - asked);
    return on || modem ? SATURN_IO_OK : SATURN_IO_ERR_TIMEOUT;
}
static saturn_io_status_t saturn_io_init(const saturn_io_config_t* c) { (void)c; return SATURN_IO_OK; }
static saturn_io_status_t saturn_io_open(void) { return link_touched(); }
static void saturn_io_release(void) {}

#include "main_answer.inc"
#ifndef LOBBY
#define dial_open dial_open_late
static bool answer(void) { return link_open_late(); }
#else
static bool answer(void) { return link_open(SATURN_IO_MODE_ANSWER, 0, 0); }
#endif
static void link_close(void) { g_open = false; on = false; }

static void start(bool there, unsigned fields) { adapter = there; silent = fields; asked = pictures = late = 0; on = g_open = modem = false; }

int main(void)
{
    static const unsigned n[] = { 0, 1, 2, 30, 400 };
    (void)g_dte;
    for (unsigned i = 0; i < sizeof n / sizeof *n; i++) {
        start(true, n[i]);
        CHECK(answer() && pictures + 1 >= n[i], "silent for %u fields, %u pictures", n[i], pictures);
        start(true, n[i]);
        CHECK(dial_open(0) && pictures + 1 >= n[i], "a dial, silent for %u fields, %u pictures", n[i], pictures);
    }
    for (unsigned n1 = 0; n1 < 4; n1++) {       /* it stands still just as it is chosen: at the first look, or as the dial is begun */
        static const unsigned at[] = { 1, 20, 170, 200 };
        start(true, 0), late = at[n1];
        CHECK(answer() == (at[n1] < 180) && pictures <= 181, "back in field %u, %u pictures", at[n1], pictures);
        start(true, 0), late = at[n1];
        CHECK(dial_open(0) == (at[n1] < 180) && pictures <= 181, "a dial, back in field %u, %u pictures", at[n1], pictures);
    }
    start(false, 0), modem = true;
    CHECK(answer() && !pictures, "a NetLink waits %u fields", pictures);
    start(false, 0), modem = true;
    CHECK(dial_open(0) && !pictures, "a NetLink's dial waits %u fields", pictures);
    printf(NAME ": %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
