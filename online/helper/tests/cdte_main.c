/* cdte_main.c - sbdte.c, linkspeed.c, linkheld.c and nlc.c over a fake 16550 and modem. One scenario a run:
 * cdte call LATCH LINE ANSWERS   a call up at LINE's divisor (0: none), the latch reading LATCH; hello() is answered at
 *                                the call's divisor when ANSWERS. LATCH 12: a latch that ignores writes (the MiSTer's).
 * cdte dial ATI MAX SLOW         a dial; the modem answers AT at divisors of MAX and slower; its ATI0 text ("-": none)
 * Prints what happened, one event a line. */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <saturn_io/net.h>
#include <saturn_io/uart.h>
#include "nlc.h"
#include "sbc.h"
#include "sbdte.h"

uint32_t g_frames, g_fps = 60;
int sbc_error;
static uint8_t s_lcr = 0x03, s_dll, s_dlm, s_line, s_max;
static bool s_fixed, s_answers, s_plus;
static const char *s_ati = "";
static char s_rx[256], s_cmd[64];
static int s_rn, s_rp, s_cn;
static const saturn_uart16550_t s_u = { 0x25895001u, 4u, 1 };

void tick_quiet(void) { g_frames++; }
void tick(void) { g_frames++; }
bool before(uint32_t t) { return (int32_t)(g_frames - t) < 0; }

uint8_t saturn_uart_reg_read(const saturn_uart16550_t *u, int r)
{
    (void)u;
    if (r == SATURN_UART_LCR) return s_lcr;
    if (r == SATURN_UART_MSR) return s_line ? SATURN_UART_MSR_DCD : 0;
    if (s_lcr & 0x80) return r == SATURN_UART_DLL ? s_dll : r == SATURN_UART_DLM ? s_dlm : 0;
    if (r == SATURN_UART_RBR) puts("a byte was read");
    return 0;
}
void saturn_uart_reg_write(const saturn_uart16550_t *u, int r, uint8_t v)
{
    (void)u;
    if (r == SATURN_UART_LCR) { s_lcr = v; return; }
    if (!(s_lcr & 0x80)) { printf("reg %d written\n", r); return; }
    if (s_fixed) return;
    if (r == SATURN_UART_DLL) { s_dll = v; printf("uart %u\n", v); }
    if (r == SATURN_UART_DLM) s_dlm = v;
}
void saturn_io_detect_begin(saturn_io_detect_t *d, uint32_t at, const saturn_io_uart_addr_t *x, int n)
{ (void)at; (void)x; (void)n; memset(d, 0, sizeof *d); }
saturn_io_detect_result_t saturn_io_detect_step(saturn_io_detect_t *d, uint32_t now)
{ (void)now; d->addr.base = s_u.base; d->addr.stride = s_u.stride; return SATURN_IO_DETECT_PRESENT; }
const struct saturn_uart16550 *saturn_io_get_uart(void) { return &s_u; }
int saturn_io_modem_dcd(void) { return s_line != 0; }
int saturn_io_read_raw(uint8_t *b, int max)
{
    int n = 0;
    while (n < max && s_rp < s_rn) b[n++] = (uint8_t)s_rx[s_rp++];
    return n;
}
static void answer(const char *t) { s_rn = snprintf(s_rx, sizeof s_rx, "%s", t); s_rp = 0; }
static void command(void)
{
    s_cmd[s_cn] = 0;
    s_cn = 0;
    if (s_line) {
        if (!s_plus) return;
        if (!strcmp(s_cmd, "ATH0")) { printf("hung up at %u\n", s_dll); s_line = 0; }
        answer("\r\nOK\r\n");
        return;
    }
    if (s_dll < s_max) return;
    if (strcmp(s_cmd, "ATI0")) answer("\r\nOK\r\n");
    else if (*s_ati != '-') { char t[128]; snprintf(t, sizeof t, "ATI0\r\r\n%s\r\n\r\nOK\r\n", s_ati); answer(t); }
}
int saturn_io_write_raw(const uint8_t *b, int n)
{
    if (n > 5 && !memcmp(b, "SB", 2)) { printf("%.*s\n", n - 2, (const char *)b); return n; }
    if (s_line && s_dll != s_line && !s_fixed) return n;
    if (n == 3 && !memcmp(b, "+++", 3)) { s_plus = true; return n; }
    for (int i = 0; i < n; i++) {
        if (b[i] == '\r') command();
        else if (s_cn < 63) s_cmd[s_cn++] = (char)b[i];
    }
    return n;
}
void sbc_reattach_marker(void) { printf("marker at %u\n", s_dll); }

static int hello(void)
{
    if (s_answers && (s_fixed || s_dll == s_line)) return 1;
    return sbc_error == SB_E_CALL_ENDED ? -1 : 0;
}
static void hang_up(void) { nlc_escape(); (void)nlc_cmd("ATH0", 0, 0); }
static bool open_at(uint8_t div) { printf("open %u\n", div); s_dll = div; s_dlm = 0; return true; }

int main(int argc, char **argv)
{
    dte_t d;
    memset(&d, 0, sizeof d);
    if (argc < 5) return 2;
    if (!strcmp(argv[1], "call")) {
        s_dll = (uint8_t)atoi(argv[2]); s_line = (uint8_t)atoi(argv[3]); s_answers = atoi(argv[4]) == 1;
        if (atoi(argv[4]) < 0) sbc_error = SB_E_CALL_ENDED;
        s_fixed = s_dll == 12;
        uint8_t held = dte_held(&d);
        printf("held %u %c lcr %02X\n", held, d.src, s_lcr);
        if (!s_line) return 0;
        if (!s_fixed) s_dll = held;                      /* saturn_io_open */
        if (dte_reattach(&d, hello)) { dte_report(&d); return 0; }
        dte_drop(&d, hang_up);
        printf("call %s\n", s_line ? "still up" : "gone");
        return 0;
    }
    s_ati = argv[2]; s_max = (uint8_t)atoi(argv[3]); d.slow = (uint8_t)atoi(argv[4]);
    if (!dte_dial(&d, open_at)) return 1;
    printf("dials at %u %c, uart %u\n", d.div, d.src, s_dll);
    dte_dialled(&d, true);
    dte_dialled(&d, false);
    printf("next slow %u\n", d.slow);
    return 0;
}
