/* Which of the two gets the room program's look for a call left up, and with LOBBY the lobby disc's: ../../main.c's and ../../lobby/main.c's
 * functions (run.sh takes them out) over the real ../../p2bus.c, an adapter's model and a 16550's registers. The adapter first, then
 * the NetLink; but a call the NetLink holds while the adapter has none is carried on. SPDX-License-Identifier: GPL-3.0-only */
#define _GNU_SOURCE
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>

#define SB_P2LINK
#define SB_HELPER_CODE "0"
#define P2_HOST
static uint8_t nl[8];                   /* the 16550's registers, as last set; 0xFF: none there */
static unsigned nl_reads;
static uint8_t nl_reg(unsigned r);
#define P2BUS_NL(r) nl_reg(r)
#include P2BUS_SRC
#include "../../../patches/common/tests/p2_adapter_model.h"

static int checks, fails;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d: %s: ", __FILE__, __LINE__, row); printf(__VA_ARGS__); printf("\n"); } } while (0)
static const char* row;

static uint8_t nl_reg(unsigned r)
{
    CHECK(r > 0 && r < 7, "register %u read: a byte of the call is gone with RBR", r);
    nl_reads++;
    return nl[r];
}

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
static bool g_open;
uint32_t g_frames, g_fps = 60;
bool pad_port2_link, g_pad_busy;
bool smpc_idle(void) { return true; }
uint16_t pad_collect(void) { return 0; }

static unsigned pictures, late;         /* the field from which the adapter is there */
static bool there, modem;
static void on_frame(void) {}
static uint32_t dial_clock(void* u) { (void)u; return 0; }
void tick_quiet(void) { g_frames++; pictures++; A.present = there && pictures >= late; }
static int dte_held(int* d) { return *d; }
bool before(uint32_t t) { return (int32_t)(g_frames - t) < 0; }
static int up(void) { return p2bus_on() ? p2_rd(6) >> 7 : nl[6] != 0xFF && nl[6] >> 7; }
static int saturn_io_modem_dcd(void) { return up(); }
static void saturn_io_write_raw(const uint8_t* b, int n) { (void)b; (void)n; }
nlc_result_t nlc_cmd(const char* c, char* i, int m) { (void)c; (void)i; (void)m; return NLC_OK; }
void nlc_drain(void) {}
static void link_close(void);
static saturn_io_status_t saturn_io_init(const saturn_io_config_t* c) { (void)c; return SATURN_IO_OK; }
static saturn_io_status_t saturn_io_open(void) { return p2bus_on() || modem ? SATURN_IO_OK : SATURN_IO_ERR_TIMEOUT; }
static void saturn_io_release(void) {}

#include "main_answer.inc"
static void link_close(void) { g_open = false; p2bus_end(); }
#ifndef LOBBY
#define NAME "test_p2bus"
static bool seek(void) { return link_open_late(); }
static bool dial(void) { return dial_open_late(0); }
#else
#define NAME "test_p2bus, the lobby disc"
static bool seek(void) { return link_open(SATURN_IO_MODE_ANSWER, 0, 0); }
static bool dial(void) { return dial_open(0); }
#endif

enum { NONE, FREE, CALL, OVER };        /* OVER: a NetLink with its line down, DTR as the call left it */
static void plug(int adapter, unsigned from, int m)
{
    static const uint8_t with[] = { 0xA5, 0, 0xC1, 3, 9, 0x60, 0xB0, 0 }, without[] = { 0xA5, 0, 0xC1, 3, 8, 0x60, 0x30, 0 };
    link_close();
    memset(&A, 0, sizeof A);
    memset(&P2, 0, sizeof P2);
    A.clk = A.dat = A.ret = A.ack = 1, A.seq = A.seen = 0x80, A.rnd = 1;
    chosen = unused = 0, p2bus_force = 0;           /* the program is loaded anew */
    there = adapter != NONE, late = from, A.present = there && !from, A.cd = adapter == CALL;
    modem = m != NONE;
    if (modem) memcpy(nl, m == CALL ? with : without, sizeof nl);
    else memset(nl, 0xFF, sizeof nl);
    if (m == OVER) nl[4] = 9;
    pictures = nl_reads = 0;
}

int main(void)
{
    enum { NO, AD, NL };
    static const struct { const char* name; int a; unsigned from; int m, got, call; unsigned most; } t[] = {
        { "the call on the adapter, no modem",               CALL, 0,   NONE, AD, 1, 1 },
        { "the call on the adapter, a modem without one",    CALL, 0,   FREE, AD, 1, 1 },
        { "the call on the modem, no adapter",               NONE, 0,   CALL, NL, 1, 0 },
        { "the call on the modem, an adapter without one",   FREE, 0,   CALL, NL, 1, 1 },
        { "both say they have one",                          CALL, 0,   CALL, AD, 1, 1 },
        { "no call, both there",                             FREE, 0,   FREE, AD, 0, 1 },
        { "no call, the adapter alone",                      FREE, 0,   NONE, AD, 0, 1 },
        { "no call, the modem alone",                        NONE, 0,   FREE, NL, 0, 0 },
        { "the modem's call is over",                        FREE, 0,   OVER, AD, 0, 1 },
        { "nothing there",                                   NONE, 0,   NONE, NO, 0, 181 },
        { "a late adapter with the call, no modem",          CALL, 100, NONE, AD, 1, 101 },
        { "a late adapter with the call, a modem without",   CALL, 100, FREE, NL, 0, 0 },
        { "a late adapter without, the call on the modem",   FREE, 100, CALL, NL, 1, 0 },
        { "a late adapter with a call, and one on the modem", CALL, 100, CALL, NL, 1, 0 },
    };
    void* v = mmap((void*)0x25F80000, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);  /* VDP2's counters */
    row = "";
    if (v == MAP_FAILED) { printf(NAME ": 1 checks, 1 failed: no page at VDP2's\n"); return 1; }
    for (unsigned i = 0; i < sizeof t / sizeof *t; i++) {
        row = t[i].name;
        plug(t[i].a, t[i].from, t[i].m);
        bool got = seek();
        CHECK(got == (t[i].got != NO) && p2bus_on() == (t[i].got == AD), "%s", !got ? "no link" : p2bus_on() ? "the adapter" : "the modem");
        CHECK(!got || up() == t[i].call, "its call: %d", up());
        CHECK(pictures <= t[i].most, "%u pictures of waiting", pictures);
        CHECK(pad_port2_link == (p2bus_on() != 0) && (p2bus_on() || !(A.iosel | A.ddr)), "port 2 is not the one's who has it");
        CHECK(!A.hangups && A.cd == (t[i].a == CALL) && !A.fromn, "the adapter's call: %d, %ld hang-ups, %ld bytes", A.cd, A.hangups, A.fromn);
        CHECK(!modem || nl[0] == 0xA5, "a byte to the modem");
        if (t[i].a == CALL && t[i].got == NL) {     /* it is not lost: the next look finds it, the modem's being over */
            nl[4] = 8, nl[6] = 0x30, A.present = 1, late = 0;
            link_close();
            CHECK(seek() && p2bus_on() && up(), "the adapter's call is not found again");
        }
    }
    row = "a dial is the adapter's";                 /* no call is up by then; one the modem still says it has is no reason to dial on it */
    plug(FREE, 0, CALL);
    CHECK(dial() && p2bus_on(), "the modem");
    row = "no adapter: no look at the modem's registers";
    plug(NONE, 0, CALL);
    (void)seek();
    CHECK(!nl_reads, "%u reads", nl_reads);
    printf(NAME ": %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
