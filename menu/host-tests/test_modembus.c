/* menu/host-tests/test_modembus.c -- every access to the NetLink's registers, from the first look for it to the hang-up, in its order: a
 * sum over a whole session through the real onmodem.c, net.c, linkheld.c and nlc.c. A change there that is not meant for the NetLink
 * leaves the sums as they are. BSD-3-Clause. */
#include <stdbool.h>
#include <string.h>
#include "th.h"
#include <saturn_io/net.h>
#include <saturn_io/uart.h>
#include "linkspeed.h"
#include "nlc.h"
#include "onatsync.h"
#include "ondte.h"
#include "onparts.h"

/* the sums of the menu before it knew another modem */
#define GOLD_DIAL 0x3DA5CCC4u, 498u, 788u
#define GOLD_KEPT 0xBFF59615u, 84u, 182u

static volatile uint8_t s_sf;
static uint32_t s_smpc;
volatile uint8_t *saturn_smpc_test_sf(void) { s_smpc++; s_sf = 0; return &s_sf; }

uint32_t g_frames, g_fps = 60;
static uint32_t s_asked;
void tick_quiet(void) { g_frames++; }
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
uint32_t om_v2_vblanks(void) { if (++s_asked % 64u == 0) g_frames++; return g_frames; }
char om_ondraw_why[40];
int om_p2_step(int late) { (void)late; return 1; }                      /* no adapter (test_onport2.c) */
void om_p2_give(void) {}
om_onini g_on_ini;
om_onui g_on_ui;
uint8_t g_on_ini_ok, g_on_ini_tries;

/* the modem: commands answered at once, a call after ATDT, data dropped */
static uint8_t s_scr, s_lcr, s_dll, s_dlm, s_mcr, s_up, s_cmd;
static char s_line[96], s_rx[96], s_dialled[96];
static uint32_t s_n, s_rx_at, s_plus, s_sum, s_reads, s_writes;
static void note(uint32_t kind, uint32_t a, uint8_t v)
{
    uint32_t w[3], i;
    w[0] = kind; w[1] = a; w[2] = v;
    for (i = 0; i < 3; i++) s_sum = (s_sum ^ w[i]) * 16777619u;
}
static void say(const char *t) { strcpy(s_rx, t); s_rx_at = 0; }
static uint8_t reg(uint32_t a)
{
    uint32_t r;
    if (a < 0x25895001u) return 0xFF;
    r = (a - 0x25895001u) / 4u;
    if ((s_lcr & 0x80) && r < 2) return r ? s_dlm : s_dll;
    if (r == 0) return s_rx[s_rx_at] ? (uint8_t)s_rx[s_rx_at++] : 0;
    return r == 5 ? (uint8_t)(0x60 | (s_rx[s_rx_at] != 0)) : r == 2 ? 0xC1 : r == 3 ? s_lcr : r == 4 ? s_mcr
         : r == 6 ? (s_up ? 0xB0 : 0x30) : r == 7 ? s_scr : 0x00;
}
uint8_t saturn_uart_bus_read(uint32_t a)
{
    uint8_t v = reg(a);
    s_reads++;
    note(1, a, v);
    return v;
}
void saturn_uart_bus_write(uint32_t a, uint8_t v)
{
    uint32_t r = (a - 0x25895001u) / 4u;
    s_writes++;
    note(2, a, v);
    if (a < 0x25895001u) return;
    if (r == 7) s_scr = v;
    if (r == 4) s_mcr = v;
    if (r == 3) s_lcr = v;
    if (r == 1 && (s_lcr & 0x80)) s_dlm = v;
    if (r) return;
    if (s_lcr & 0x80) { s_dll = v; return; }
    if (s_up && !s_cmd) { s_plus = v == '+' ? s_plus + 1u : 0; if (s_plus == 3) { s_cmd = 1; s_n = 0; } return; }
    if (v != '\r') { if (s_n < sizeof s_line - 1u) s_line[s_n++] = (char)v; return; }
    s_line[s_n] = 0;
    s_n = 0;
    if (strstr(s_line, "DT")) { strcpy(s_dialled, s_line); s_up = 1; s_cmd = 0; say("\r\nCONNECT 28800\r\n"); }
    else if (!strcmp(s_line, "ATI0")) say("\r\n28800\r\n\r\nOK\r\n");
    else { if (strstr(s_line, "H0") || strstr(s_line, "h0")) s_up = 0; say("\r\nOK\r\n"); }
}

static void power(uint8_t up)
{
    s_scr = s_dll = s_dlm = 0; s_lcr = 3; s_mcr = up ? 9 : 0; s_up = up; s_cmd = !up; s_dll = LINK_28800;
    s_n = s_rx_at = s_plus = s_reads = s_writes = s_smpc = s_asked = g_frames = 0;
    s_rx[0] = s_dialled[0] = 0;
    s_sum = 2166136261u;
    modem_forget();
    om_onini_defaults(&g_on_ini);
    memset(&g_on_ui, 0, sizeof g_on_ui);
}
static void is(const char *what, uint32_t sum, uint32_t reads, uint32_t writes)
{
    printf("DBG %s: sum %08X, %u reads, %u writes\n", what, s_sum, s_reads, s_writes);
    CHECK_INT(s_sum, sum); CHECK_INT(s_reads, reads); CHECK_INT(s_writes, writes); CHECK_INT(s_smpc, 0);
}
static void talk(void)
{
    uint8_t b[8];
    om_nh_report(0);
    CHECK_INT(saturn_io_write_raw((const uint8_t *)"\x05hello", 6), 6);
    say("answer");
    CHECK_INT(saturn_io_read_raw(b, sizeof b), 6);
}

int main(void)
{
    int r, n;
    power(0);                                               /* dialled, spoken over, hung up */
    CHECK_INT(om_nh_modem(), 0);
    for (n = 0; n < 2000 && (r = om_nh_dial_begin()) == 0; n++) g_frames++;
    CHECK_INT(r, 1);
    for (n = 0; n < 2000 && (r = om_nh_dial_step()) == 0; n++) ;
    CHECK_INT(r, 1);
    CHECK(strstr(s_dialled, "DT7926") != 0);
    talk();
    CHECK_INT(om_nh_redivide(LINK_14400), 0);
    om_nh_drop();
    CHECK_INT(s_up, 0);
    om_nh_hangup();
    is("a call dialled and hung up", GOLD_DIAL);
    power(1);                                               /* a call a game left up, handed over to the next */
    CHECK_INT(om_nh_modem(), 1);
    talk();
    (void)om_nh_handover();
    CHECK_INT(s_up, 1);
    is("a call kept and handed over", GOLD_KEPT);
    return th_done("test_modembus");
}
