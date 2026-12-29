/* menu/app/onmodem.c -- the call, over saturn-io (onglue.h om_nh_*): the modem found, dialled,
    hung up. Polled: SGL keeps the
 * interrupt vectors. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "linkspeed.h"
#include "nlc.h"
#include "onatsync.h"
#include "ondraw.h"
#include "ondte.h"
#include "onglue.h"
#include "vdp2theme.h"
#include <saturn_io/net.h>
#include <saturn_io/uart.h>

uint8_t g_slowed;
static uint8_t s_modem_open;                            /* saturn_io_init done */


/* saturn-io's own session steps (src/saturn_io_internal.h, vendored): the dial, stepped once a frame */
void saturn_io_session_begin(uint16_t divisor);

saturn_io_at_state_t saturn_io_session_pump(void);

/* Go online only finds and opens it, and a hang-up is the UART's (+++, ATH0) with the modem left on. */
#ifndef TVSTAT                                           /* a host test has its own */
#define TVSTAT     (*(volatile uint16_t *)0x25F80004u)
#endif
#define SMPC_SR    (*(volatile uint8_t *)0x20100061u)

#define SMPC_SF    (*(volatile uint8_t *)0x20100063u)

static char *put_hex(char *o, uint8_t v)
{
    static const char k[] = "0123456789ABCDEF";
    *o++ = ' '; *o++ = k[v >> 4]; *o++ = k[v & 15u]; *o = 0;
    return o;
}

static void modem_error(char what, int st, uint32_t v0)
{
    char *o = om_ondraw_why;
    (void)v0;
    *o++ = what;
    if (st < 0) { *o++ = '-'; st = -st; }
    if (st >= 10) *o++ = (char)('0' + st / 10 % 10);
    *o++ = (char)('0' + st % 10);
    o = put_hex(o, SMPC_SF);
    put_hex(o, SMPC_SR);
}

static void on_frame(const uint8_t *p, uint16_t n, void *user) { (void)p; (void)n; (void)user; }   /* raw I/O only */

/* saturn-io's clock (its AT and detect waits: the hang-up's +++ guards and ATH0 take ~3 s): the menu's V-blanks,
 * the music refilled as a request's wait does */
static uint32_t modem_clock(void *user)
{
    (void)user;
    tick_quiet();
    return (TVSTAT & 1u) ? g_frames * 20u : g_frames * 50u / 3u;   /* PAL */
}

static saturn_io_uart_addr_t s_uart;
static uint8_t s_divisor, s_divisor_from;                /* the UART's divisor, who said so (linkspeed.h) */

static int modem_init(uint8_t div)
{
    saturn_io_config_t c = SATURN_IO_DEFAULTS;
    c.dial_number = OM_GLUE_CODE;
    c.profile = SATURN_IO_PROFILE_XBAND;
    c.dial_timeout_secs = OM_GLUE_DIAL_S;
    c.on_frame = on_frame;
    c.advanced.use_irq = false;
    c.advanced.clock_ms = modem_clock;
    c.advanced.fixed_baud_divisor = div;
    if (saturn_io_init(&c) != SATURN_IO_OK) return -1;
    s_modem_open = 1;
    s_divisor = div;
    return 0;
}

int om_nh_modem(void)
{ /* the modem main.c powered: found where it answers (no SMPC), opened; 1: a call is up (DCD), at that call's speed */
    uint32_t v0 = om_v2_vblanks();
    saturn_uart16550_t u = { 0, 0, 1 };
    saturn_io_detect_t d;
    saturn_io_detect_result_t r;
    uint8_t held, up;
    int st;
    om_nh_hangup();
    om_ondraw_why[0] = 0;
    saturn_io_detect_begin(&d, modem_clock(0), 0, 0);
    while ((r = saturn_io_detect_step(&d, modem_clock(0))) == SATURN_IO_DETECT_PENDING)
        ;
    if (r != SATURN_IO_DETECT_PRESENT) { modem_error('N', 0, v0); return -1; }
    s_uart = d.addr;
    u.base = s_uart.base;
    u.stride = s_uart.stride;
    held = link_held(&u);
    up = (uint8_t)saturn_uart_dcd(&u);
    s_divisor_from = held ? LINK_LATCH : up ? LINK_CARD : LINK_DEFAULT;
    if (modem_init(held ? held : up ? om_dte_reattach_div(&g_on_ini) : LINK_MODEM) < 0) { modem_error('I', 0, v0);
                                                                      return -1; }
    if ((st = saturn_io_open_at(&s_uart)) != SATURN_IO_OK) { modem_error('O', st, v0); om_nh_hangup(); return -1; }
    return saturn_io_modem_dcd() == 1;
}

int om_nh_redivide(uint8_t div)
{   /* the same UART: its known window, so no probe and no SMPC command */
    if (!s_modem_open) return -1;
    saturn_io_release();
    s_modem_open = 0;
    if (modem_init(div) < 0) return -1;
    return saturn_io_open_at(&s_uart) == SATURN_IO_OK ? 0 : -1;
}

uint8_t om_nh_div(void) { return s_divisor; }

void om_nh_drop(void)
{
    int k;
    for (k = 0; k < 2 && s_modem_open && saturn_io_modem_dcd() == 1; k++) {
        uint32_t end;
        if (k && om_nh_redivide(link_other(s_divisor)) < 0) return;
        nlc_escape();
        (void)nlc_cmd("ATH0", 0, 0);
        for (end = g_frames + 3u * g_fps; before(end) && saturn_io_modem_dcd() == 1;) { tick_quiet(); nlc_drain(); }
    }
}

static om_atsync s_at_sync;
static uint8_t s_syncing, s_line_len, s_sync_answer, s_speed_asked;
static char s_line[LINK_ATI_MAX + 1u], s_ati_text[LINK_ATI_MAX + 1u];
static uint32_t s_dial_from;
static uint16_t s_dial_vblanks;                      /* V-blanks from the first AT to the ATD */

static void modem_lines_read(void)
{   /* the modem's lines since the last frame: s_sync_answer on OK or ERROR (or "0", "4"); ATI0's text kept */
    uint8_t b[32];
    int n, i;
    while ((n = saturn_io_read_raw(b, sizeof b)) > 0)
        for (i = 0; i < n; i++) {
            if (b[i] != '\r' && b[i] != '\n') { if (s_line_len < sizeof s_line - 1u) s_line[s_line_len++] = (char)b[i];
                                                continue; }
            s_line[s_line_len] = 0;
            if (!strcmp(s_line, "OK") || !strcmp(s_line, "0")) s_sync_answer = OM_ATS_OK;
            else if (!strcmp(s_line, "ERROR") || !strcmp(s_line, "4")) s_sync_answer = OM_ATS_ERROR;
            else if (om_atsync_ati(&s_at_sync) && !s_ati_text[0]) (void)link_ati_keep(s_ati_text, s_line);
            s_line_len = 0;
        }
}

int om_nh_dial_begin(void)
{   /* AT, ATZ, ATI0 (onatsync.h): a NetLink just hung up or powered may not answer yet; then AT at the modem's speed */
    const char *cmd;
    char src;
    uint8_t d;
    int r;
    if (!s_syncing) {
        om_atsync_begin(&s_at_sync, modem_clock(0));
        s_syncing = 1;
        s_line_len = s_sync_answer = s_speed_asked = 0;
        s_ati_text[0] = 0;
        s_dial_from = om_v2_vblanks();
        if (s_divisor != LINK_MODEM && om_nh_redivide(LINK_MODEM) < 0) return -1;
    }
    modem_lines_read();
    r = om_atsync_step(&s_at_sync, modem_clock(0), s_sync_answer, &cmd);
    s_sync_answer = OM_ATS_NONE;
    if (cmd) {
        s_line_len = 0;
        saturn_io_write_raw((const uint8_t *)cmd, (int)strlen(cmd));
        saturn_io_write_raw((const uint8_t *)"\r", 1);
    }
    if (r == OM_ATS_WAIT) return 0;
    if (!s_speed_asked) {
        g_on_ini.modem = g_on_ui.modem;
        d = om_dte_decide(&g_on_ini, s_ati_text, &src);
        if (g_slowed && d == LINK_28800) { d = LINK_14400; src = LINK_SLOWED; }
        s_divisor_from = (uint8_t)src;
        if (d != s_divisor) {
            if (om_nh_redivide(d) < 0) return -1;
            s_speed_asked = 1;
            om_atsync_begin_at(&s_at_sync, modem_clock(0));
            return 0;
        }
    } else if (r == OM_ATS_LATE) {                         /* no OK at that speed */
        if (om_nh_redivide(LINK_MODEM) < 0) return -1;
        s_divisor_from = LINK_DEFAULT;
    }
    s_dial_vblanks = (uint16_t)(om_v2_vblanks() - s_dial_from);
    s_syncing = 0;
    saturn_io_session_begin(s_divisor); /* the init line, then the dial; 0 would be 14400 whatever the UART is at */
    return 1;
}

void om_nh_silent(void) { g_slowed |= s_divisor == LINK_28800; }

void om_nh_report(uint8_t tries)
{
    char t[LINK_LINE_MAX];
    saturn_io_write_raw((const uint8_t *)t, link_line(t, s_divisor, (char)s_divisor_from, tries, tries ? 0
                                                      : s_dial_vblanks));
    if (!tries) {
        saturn_io_write_raw((const uint8_t *)t, link_ati_line(t, s_ati_text));
        g_on_ini.ati = om_dte_crc(s_ati_text);
    }
    if (g_on_ini_ok && g_on_ini.dte != s_divisor) { g_on_ini.dte = s_divisor; if (!g_on_ini_tries) g_on_ini_tries = 1; }
}

int om_nh_dial_step(void)
{   /* a whole frame of pumping: the modem's result line is read as it comes (the UART FIFO is 16 bytes) */
    const saturn_io_at_t *at = saturn_io_get_at();
    uint32_t v = om_v2_vblanks();
    do saturn_io_session_pump(); while (saturn_io_at_busy(at) && om_v2_vblanks() == v);
    if (saturn_io_at_busy(at)) return 0;
    if (at->state != SATURN_IO_AT_ONLINE) return -1;
    return saturn_io_online() == SATURN_IO_OK ? 1 : -1;
}

int om_nh_handover(void)
{   /* polled: no interrupt to take back; IER 0, the library let go, the call left as it is */
    int up = s_modem_open && saturn_io_handover() == SATURN_IO_OK;
    if (s_modem_open && !up) saturn_io_release();
    s_modem_open = 0;
    return up;
}

void om_nh_hangup(void)
{   /* the call hung up (+++, ATH0: the UART only) and the library released; the modem stays on (main.c's) */
    s_syncing = 0;
    if (!s_modem_open) return;
    s_modem_open = 0;
    saturn_io_disconnect();
    saturn_io_release();
}

uint16_t modem_bps(void) { return s_modem_open ? (uint16_t)saturn_io_get_stats().baud_rate : 0; }
void modem_forget(void) { s_modem_open = 0; }
