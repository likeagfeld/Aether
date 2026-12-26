/* menu/host-tests/test_onmodem.c -- hardware test 1 (2026-12-02, "No modem found" with a NetLink in the slot):
 * saturn-io's modem open on a cold modem, the real net.c over a fake A-bus. After NEON the modem's L39 boots from its
 * EEPROM before its UART answers (~700 ms per the Coup notes, ~2 s per the NetLink notes; R11 marked the 250 ms rule
 * uncalibrated, saturn-libs 8a6c6d9), so a window silent for 1.5 s after power-up must still be found. BSD-3-Clause. */
#include <stdbool.h>
#include <string.h>
#include "th.h"
#include <saturn_io/net.h>
#include <saturn_io/uart.h>
#include "linkspeed.h"

static volatile uint8_t s_sf;
static uint32_t s_smpc;
volatile uint8_t *saturn_smpc_test_sf(void) { s_smpc++; s_sf = 0; return &s_sf; }   /* each SMPC command done at once */

static uint32_t s_ms, s_boot_ms, s_writes, s_thr, s_dtr_low;
static uint8_t s_scr, s_lcr = 3, s_dll, s_dlm, s_msr;
static void on_frame(const uint8_t *p, uint16_t n, void *u) { (void)p; (void)n; (void)u; }
static uint32_t clock_ms(void *u) { (void)u; return s_ms += 5u; }
uint8_t saturn_uart_bus_read(uint32_t a)
{   /* open bus until the L39 has booted, then an idle 16550 */
    uint32_t r;
    if (a < 0x25895001u || s_ms < s_boot_ms) return 0xFF;
    r = (a - 0x25895001u) / 4u;
    if ((s_lcr & 0x80) && r < 2) return r ? s_dlm : s_dll;
    return r == 5 ? 0x60 : r == 2 ? 0x01 : r == 3 ? s_lcr : r == 6 ? s_msr : r == 7 ? s_scr : 0x00;
}
void saturn_uart_bus_write(uint32_t a, uint8_t v)
{
    uint32_t r = (a - 0x25895001u) / 4u;
    s_writes++;
    if (r == 7) s_scr = v;
    if (r == 3) s_lcr = v;
    if (r == 0 && (s_lcr & 0x80)) s_dll = v;
    if (r == 1 && (s_lcr & 0x80)) s_dlm = v;
    if (r == 0 && !(s_lcr & 0x80)) s_thr++;
    if (r == 4 && !(v & 1u)) s_dtr_low++;
}

static saturn_io_status_t open_cold(uint32_t boot_ms)
{
    saturn_io_config_t c = SATURN_IO_DEFAULTS;
    saturn_io_status_t st;
    s_ms = 0; s_boot_ms = boot_ms; s_writes = 0;
    c.on_frame = on_frame;
    c.dial_number = "7926";                   /* onglue.h OM_GLUE_CODE: the helper, room -1 */
    c.profile = SATURN_IO_PROFILE_XBAND;
    c.advanced.use_irq = false;
    c.advanced.clock_ms = clock_ms;
    saturn_io_init(&c);
    st = saturn_io_open();
    saturn_io_release();
    return st;
}

/* onnet.c om_nh_redivide: a call left up, re-opened at another divisor by its known address */
static void redivide(void)
{
    saturn_io_config_t c = SATURN_IO_DEFAULTS;
    saturn_io_uart_addr_t at = { 0x25895001u, 4u };
    s_ms = 0; s_boot_ms = 0;
    c.on_frame = on_frame;
    c.dial_number = "7926";
    c.profile = SATURN_IO_PROFILE_XBAND;
    c.advanced.use_irq = false;
    c.advanced.clock_ms = clock_ms;
    c.advanced.fixed_baud_divisor = 8;
    CHECK_INT(saturn_io_init(&c), SATURN_IO_OK);
    CHECK_INT(saturn_io_open_at(&at), SATURN_IO_OK);
    CHECK_INT(s_dll, 8); CHECK_INT(s_dlm, 0);
    s_smpc = s_thr = s_dtr_low = 0;
    saturn_io_release();
    c.advanced.fixed_baud_divisor = 4;
    CHECK_INT(saturn_io_init(&c), SATURN_IO_OK);
    CHECK_INT(saturn_io_open_at(&at), SATURN_IO_OK);
    CHECK_INT(s_dll, 4); CHECK_INT(s_dlm, 0);
    CHECK_INT(s_smpc, 0); CHECK_INT(s_thr, 0); CHECK_INT(s_dtr_low, 0);   /* no SMPC, nothing sent, DTR held */
    saturn_io_release();
}

/* a call left up: its speed read off the latch with nothing else touched (linkheld.c, the discs' too) */
static void held(void)
{
    saturn_uart16550_t u = { 0x25895001u, 4u, 1 };
    s_ms = 0; s_boot_ms = 0; s_lcr = 3; s_dlm = 0;
    s_dll = 4; s_msr = 0x80;
    CHECK_INT(link_held(&u), 4); CHECK_INT(s_lcr, 3); CHECK_INT(s_dll, 4);
    s_dll = 8; CHECK_INT(link_held(&u), 8);
    s_dll = 12; CHECK_INT(link_held(&u), 0);                /* the MiSTer core's constant */
    s_dll = 4; s_dlm = 1; CHECK_INT(link_held(&u), 0);
    s_dlm = 0; s_msr = 0; CHECK_INT(link_held(&u), 0);      /* no call */
}

int main(void)
{
    held();
    redivide();
    CHECK_INT(open_cold(0), SATURN_IO_OK);                  /* a modem that answers at once */
    CHECK_INT(open_cold(1500), SATURN_IO_OK);               /* the L39 still booting at 250 ms */
    CHECK_INT(open_cold(2500), SATURN_IO_OK);               /* the NetLink notes' ~2 s, with margin */
    CHECK_INT(open_cold(0xFFFFFFFFu), SATURN_IO_ERR_NO_MODEM);   /* no modem: still gives up */
    CHECK_INT(s_writes, 0);                                 /* and writes nothing to an empty slot */
    CHECK_INT(s_ms < 3500u, 1);                             /* within the 3 s detect cap */
    return th_done("test_onmodem");
}
