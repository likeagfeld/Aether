/* menu/app/onmodem.c -- the call, over saturn-io (onglue.h om_nh_*): the modem found, dialled, hung up. Polled: SGL
 * keeps the interrupt vectors. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "linkspeed.h"
#include "onatsync.h"
#include "ondte.h"
#include "vdp2theme.h"
#include <saturn_io/net.h>
#include <saturn_io/uart.h>

/* saturn-io's own session steps (src/saturn_io_internal.h, vendored): the dial, stepped once a frame */
void saturn_io_session_begin(uint16_t divisor);
saturn_io_at_state_t saturn_io_session_pump(void);

#ifndef TVSTAT                                          /* a host test has its own */
#define TVSTAT  (*(volatile uint16_t *)0x25F80004u)
#endif
#define PAL_BIT 1u
#define SMPC_SR (*(volatile uint8_t *)0x20100061u)
#define SMPC_SF (*(volatile uint8_t *)0x20100063u)

uint8_t g_slowed;
static uint8_t s_open;                                  /* saturn_io_init done */
static uint8_t s_looking;                               /* om_nh_modem waits for port 2 (onport2.c); 2: no NetLink either */
static saturn_io_uart_addr_t s_uart;
static uint8_t s_divisor, s_divisor_from;               /* the UART's, and who said so (linkspeed.h) */

uint8_t om_nh_div(void) { return s_divisor; }
uint16_t modem_bps(void) { return s_open ? (uint16_t)saturn_io_get_stats().baud_rate : 0; }
void modem_forget(void) { s_open = 0; }

static char *put_hex(char *o, uint8_t v)
{
    static const char k_digit[] = "0123456789ABCDEF";
    *o++ = ' ';
    *o++ = k_digit[v >> 4];
    *o++ = k_digit[v & 15u];
    *o = 0;
    return o;
}

static int modem_error(char what, int status)
{   /* the connect screen's "N0 00 40": the step, saturn-io's status, the SMPC's two registers */
    char *o = om_ondraw_why;
    *o++ = what;
    if (status < 0) { *o++ = '-'; status = -status; }
    if (status >= 10) *o++ = (char)('0' + status / 10 % 10);
    *o++ = (char)('0' + status % 10);
    o = put_hex(o, SMPC_SF);
    put_hex(o, SMPC_SR);
    return -1;
}

static void on_frame(const uint8_t *p, uint16_t n, void *user) { (void)p; (void)n; (void)user; }   /* raw I/O only */

static uint32_t modem_clock(void *user)
{   /* ms by the menu's V-blanks; a wait of saturn-io's (ATH0 takes some 3 s) keeps the menu alive with it */
    (void)user;
    tick_quiet();
    return (TVSTAT & PAL_BIT) ? g_frames * 20u : g_frames * 50u / 3u;
}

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
    s_open = 1;
    s_divisor = div;
    return 0;
}

int om_nh_modem(void)
{   /* found where it answers, which needs no SMPC command (main.c powered it) */
    saturn_uart16550_t u = { 0, 0, 1 };
    saturn_io_detect_t d;
    saturn_io_detect_result_t r;
    uint8_t held, up;
    int st;
    if (!s_looking) {
        om_nh_hangup();
        om_ondraw_why[0] = 0;
        s_looking = 1;
    }
    if (!om_p2_step(s_looking == 2)) return OM_NH_WAIT;
    saturn_io_detect_begin(&d, modem_clock(0), 0, 0);
    do r = saturn_io_detect_step(&d, modem_clock(0)); while (r == SATURN_IO_DETECT_PENDING);
    if (r != SATURN_IO_DETECT_PRESENT && s_looking == 1 && om_on_via == OM_VIA_NETLINK) {
        s_looking = 2;
        return OM_NH_WAIT;
    }
    s_looking = 0;
    if (r != SATURN_IO_DETECT_PRESENT) return modem_error('N', 0);
    s_uart = d.addr;
    u.base = s_uart.base;
    u.stride = s_uart.stride;
    held = link_held(&u);
    up = (uint8_t)saturn_uart_dcd(&u);
    s_divisor_from = held ? LINK_LATCH : up ? LINK_CARD : LINK_DEFAULT;
    if (modem_init(held ? held : up ? om_dte_reattach_div(&g_on_ini) : LINK_MODEM) < 0) return modem_error('I', 0);
    if ((st = saturn_io_open_at(&s_uart)) != SATURN_IO_OK) {
        modem_error('O', st);
        om_nh_hangup();
        return -1;
    }
    return saturn_io_modem_dcd() == 1;
}

int om_nh_redivide(uint8_t div)
{   /* the same UART at its known address: no probe */
    if (!s_open) return -1;
    saturn_io_release();
    s_open = 0;
    if (modem_init(div) < 0) return -1;
    return saturn_io_open_at(&s_uart) == SATURN_IO_OK ? 0 : -1;
}

/* --- the dial: AT, ATZ, ATI0 at the speed every modem has (onatsync.h), then AT at this one's own --- */
static om_atsync s_sync;
static uint8_t s_syncing, s_sync_answer;                /* s_sync_answer: OM_ATS_*, since the last step */
static uint8_t s_speed_asked;                           /* the sync at the modem's own speed is under way */
static char s_line[LINK_ATI_MAX + 1u], s_ati_text[LINK_ATI_MAX + 1u];
static uint8_t s_line_len;
static uint32_t s_dial_from;
static uint16_t s_dial_vblanks;                         /* from the first AT to the ATD */

static void modem_line(void)
{   /* s_line is whole: OK or ERROR, by word or number, or ATI0's text */
    if (!strcmp(s_line, "OK") || !strcmp(s_line, "0")) s_sync_answer = OM_ATS_OK;
    else if (!strcmp(s_line, "ERROR") || !strcmp(s_line, "4")) s_sync_answer = OM_ATS_ERROR;
    else if (om_atsync_ati(&s_sync) && !s_ati_text[0]) (void)link_ati_keep(s_ati_text, s_line);
}

static void modem_lines_read(void)
{
    uint8_t b[32];
    int n, i;
    while ((n = saturn_io_read_raw(b, sizeof b)) > 0)
        for (i = 0; i < n; i++) {
            if (b[i] == '\r' || b[i] == '\n') {
                s_line[s_line_len] = 0;
                modem_line();
                s_line_len = 0;
            } else if (s_line_len < sizeof s_line - 1u)
                s_line[s_line_len++] = (char)b[i];
        }
}

static int sync_begin(void)
{
    om_atsync_begin(&s_sync, modem_clock(0));
    s_syncing = 1;
    s_line_len = s_sync_answer = s_speed_asked = 0;
    s_ati_text[0] = 0;
    s_dial_from = om_v2_vblanks();
    return s_divisor != LINK_MODEM ? om_nh_redivide(LINK_MODEM) : 0;
}

static int sync_step(void)
{   /* OM_ATS_* */
    const char *cmd;
    int r;
    modem_lines_read();
    r = om_atsync_step(&s_sync, modem_clock(0), s_sync_answer, &cmd);
    s_sync_answer = OM_ATS_NONE;
    if (cmd) {
        s_line_len = 0;
        saturn_io_write_raw((const uint8_t *)cmd, (int)strlen(cmd));
        saturn_io_write_raw((const uint8_t *)"\r", 1);
    }
    return r;
}

static int own_speed_begin(void)
{   /* 1: the modem's own speed is another, asked for now; 0: it is this one */
    char from;
    uint8_t div;
    g_on_ini.modem = g_on_ui.modem;
    div = om_dte_decide(&g_on_ini, s_ati_text, &from);
    if (g_slowed && div == LINK_28800) { div = LINK_14400; from = LINK_SLOWED; }
    s_divisor_from = (uint8_t)from;
    if (div == s_divisor) return 0;
    if (om_nh_redivide(div) < 0) return -1;
    s_speed_asked = 1;
    om_atsync_begin_at(&s_sync, modem_clock(0));
    return 1;
}

int om_nh_dial_begin(void)
{   /* 0: again next frame, 1: it dials */
    int r, own;
    if (!s_syncing && sync_begin() < 0) return -1;
    r = sync_step();
    if (r == OM_ATS_WAIT) return 0;
    if (!s_speed_asked) {
        if ((own = own_speed_begin()) != 0) return own < 0 ? -1 : 0;
    } else if (r == OM_ATS_LATE) {                      /* no OK at that speed */
        if (om_nh_redivide(LINK_MODEM) < 0) return -1;
        s_divisor_from = LINK_DEFAULT;
    }
    s_dial_vblanks = (uint16_t)(om_v2_vblanks() - s_dial_from);
    s_syncing = 0;
    saturn_io_session_begin(s_divisor);                 /* 0 would be 14400 whatever the UART is at */
    return 1;
}

int om_nh_dial_step(void)
{   /* a whole frame of pumping: the UART's FIFO holds 16 bytes of the modem's result line */
    const saturn_io_at_t *at = saturn_io_get_at();
    uint32_t v = om_v2_vblanks();
    do saturn_io_session_pump(); while (saturn_io_at_busy(at) && om_v2_vblanks() == v);
    if (saturn_io_at_busy(at)) return 0;
    if (at->state != SATURN_IO_AT_ONLINE) return -1;
    return saturn_io_online() == SATURN_IO_OK ? 1 : -1;
}

/* --- after HELLO --- */
void om_nh_silent(void) { g_slowed |= s_divisor == LINK_28800; }

void om_nh_report(uint8_t tries)
{   /* the line's speed for the helper's log; a call dialled here keeps its speed in ONLINE.INI */
    char line[LINK_LINE_MAX];
    int n = link_line(line, s_divisor, (char)s_divisor_from, tries, tries ? 0 : s_dial_vblanks);
    saturn_io_write_raw((const uint8_t *)line, n);
    if (!tries) {
        n = link_ati_line(line, s_ati_text);
        saturn_io_write_raw((const uint8_t *)line, n);
        g_on_ini.ati = om_dte_crc(s_ati_text);
    }
    if (!g_on_ini_ok || g_on_ini.dte == s_divisor) return;
    g_on_ini.dte = s_divisor;
    if (!g_on_ini_tries) g_on_ini_tries = 1;
}

/* --- the end of a call --- */
void om_nh_drop(void)
{
    int k;
    for (k = 0; k < 2 && s_open && saturn_io_modem_dcd() == 1; k++) {
        uint32_t end;
        if (k && om_nh_redivide(link_other(s_divisor)) < 0) return;
        nlc_escape();
        (void)nlc_cmd("ATH0", 0, 0);
        for (end = g_frames + 3u * g_fps; before(end) && saturn_io_modem_dcd() == 1;) { tick_quiet(); nlc_drain(); }
    }
}

int om_nh_handover(void)
{
    int up = s_open && saturn_io_handover() == SATURN_IO_OK;
    if (s_open && !up) saturn_io_release();
    s_open = 0;
    om_p2_give();
    return up;
}

void om_nh_hangup(void)
{   /* by the UART alone (+++, ATH0): the modem stays on */
    s_syncing = s_looking = 0;
    if (s_open) {
        s_open = 0;
        saturn_io_disconnect();
        saturn_io_release();
    }
    om_p2_give();
}
