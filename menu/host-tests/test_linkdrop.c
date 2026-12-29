/* menu/host-tests/test_linkdrop.c -- a call left up that nobody answers on is hung up at its own speed (om_nh_drop). onnet.c's functions cut by the Makefile (onnet_drop.inc), over the real net.c, linkheld.c and
 * nlc.c; the modem on the fake A-bus reads and answers only at its speed. BSD-3-Clause. */
#include <stdbool.h>
#include <string.h>
#include "th.h"
#include <saturn_io/net.h>
#include <saturn_io/uart.h>
#include "linkspeed.h"
#include "nlc.h"
#include "onatsync.h"
#include "ondte.h"
#include "onglue.h"

static volatile uint8_t s_sf;
static uint32_t s_smpc;
volatile uint8_t *saturn_smpc_test_sf(void) { s_smpc++; s_sf = 0; return &s_sf; }

uint32_t g_frames, g_fps = 60;
void tick_quiet(void) { g_frames++; }
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
static uint32_t om_v2_vblanks(void) { return g_frames; }
static char om_ondraw_why[16];
static void modem_error(char what, int st, uint32_t v0) { (void)st; (void)v0; om_ondraw_why[0] = what; }
static void on_frame(const uint8_t *p, uint16_t n, void *u) { (void)p; (void)n; (void)u; }
static uint32_t modem_clock(void *u) { (void)u; tick_quiet(); return g_frames * 50u / 3u; }

/* the modem: a call at s_speed; s_fixed: its latch reads back that constant (the MiSTer core) */
static uint8_t s_scr, s_lcr = 3, s_dll, s_dlm, s_fixed, s_speed, s_up, s_cmd;
static char s_line[16], s_rx[16];
static uint32_t s_n, s_garbled, s_rx_at, s_esc_at;
uint8_t saturn_uart_bus_read(uint32_t a)
{
    uint32_t r;
    if (a < 0x25895001u) return 0xFF;
    r = (a - 0x25895001u) / 4u;
    if ((s_lcr & 0x80) && r < 2) return r ? s_dlm : s_fixed ? s_fixed : s_dll;
    if (r == 0) return s_rx[s_rx_at] ? (uint8_t)s_rx[s_rx_at++] : 0;
    return r == 5 ? (uint8_t)(0x60 | (s_rx[s_rx_at] != 0)) : r == 2 ? 0x01 : r == 3 ? s_lcr : r == 6 ? (s_up ? 0x80 : 0)
         : r == 7 ? s_scr : 0x00;
}
void saturn_uart_bus_write(uint32_t a, uint8_t v)
{
    uint32_t r = (a - 0x25895001u) / 4u;
    if (r == 7) s_scr = v;
    if (r == 3) s_lcr = v;
    if (r == 1 && (s_lcr & 0x80)) s_dlm = v;
    if (r) return;
    if (s_lcr & 0x80) { s_dll = v; return; }
    if (s_dll != s_speed) { s_garbled++; return; }
    if (v == '+') { if (++s_n == 3) { s_cmd = 1; s_esc_at = g_frames; s_n = 0; } return; }
    if (v != '\r') { if (s_n < sizeof s_line - 1u) s_line[s_n++] = (char)v; return; }
    s_line[s_n] = 0;
    s_n = 0;
    if (s_cmd && !strcmp(s_line, "ATH0") && g_frames - s_esc_at >= 60u) { s_up = 0; strcpy(s_rx, "\r\nOK\r\n"); s_rx_at = 0; }
}

static om_onini g_on_ini;
static uint8_t s_modem_open, s_syncing;
#include "onnet_drop.inc"
static void link_drop(void) { if (om_nh_modem() == 1) om_nh_drop(); om_nh_hangup(); }

/* the latch as the call left it, the setting read, nothing open */
static void drop(uint8_t speed, uint8_t fixed, uint8_t dte)
{
    uint32_t f0 = g_frames;
    s_speed = s_dll = speed; s_dlm = 0; s_lcr = 3; s_fixed = fixed;
    s_up = 1; s_cmd = 0; s_n = s_garbled = s_rx_at = s_smpc = 0; s_rx[0] = 0;
    om_onini_defaults(&g_on_ini);
    g_on_ini.dte = dte;
    s_modem_open = 0;
    link_drop();
    CHECK_INT(s_up, 0);
    CHECK_INT(s_modem_open, 0);
    CHECK_INT(s_smpc, 0);
    printf("DBG a call at divisor %u hung up in %u frames\n", speed, (unsigned)(g_frames - f0));
}

int main(void)
{
    drop(4, 0, 8); CHECK_INT(s_garbled, 0);                /* the latch knows, whatever dte= says */
    drop(8, 0, 4); CHECK_INT(s_garbled, 0);
    drop(8, 12, 8); CHECK_INT(s_garbled, 0);               /* a latch that says nothing: dte= */
    drop(4, 12, 4); CHECK_INT(s_garbled, 0);
    drop(4, 12, 8); CHECK(s_garbled > 0);                  /* a stale dte=: the other speed is tried too */
    s_up = 0; s_garbled = 0; s_n = 0;                      /* the call ended meanwhile: nothing is sent */
    { uint32_t f0 = g_frames; link_drop(); CHECK(g_frames - f0 < 30u); }
    CHECK_INT(s_garbled, 0); CHECK_INT(s_n, 0); CHECK_INT(s_modem_open, 0);
    return th_done("test_linkdrop");
}
