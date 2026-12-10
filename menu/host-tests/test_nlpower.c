/* menu/host-tests/test_nlpower.c -- the boot's NetLink power-up (menu/app/main.c netlink_on) skipped when the modem's
 * 16550 already answers (menu/src/nlpower.h om_nl_answers: saturn-io's read-only saturn_uart_look signature, PLAUSIBLE
 * only), so a call a game left up survives a boot into the menu; open bus or a foreign answer powers it as before.
 * The register bytes are the 16550's documented reset and line states (LSR THRE|TEMT, IIR "no interrupt", FIFO bits
 * 6-7 when enabled), not readings from a NetLink. BSD-3-Clause. */
#include "th.h"
#include "nlpower.h"

int main(void)
{
    /* lsr, iir, lcr, mcr, ier */
    CHECK_INT(om_nl_answers(0xFF, 0xFF, 0xFF, 0xFF, 0xFF), 0);   /* open bus: nothing powered (NEOFF, NEON) */
    CHECK_INT(om_nl_answers(0xFF, 0x01, 0x03, 0x0B, 0x00), 0);   /* LSR 0xFF alone: open bus too */
    CHECK_INT(om_nl_answers(0x00, 0x00, 0x00, 0x00, 0x00), 0);   /* one value on every register: no UART */
    CHECK_INT(om_nl_answers(0x60, 0x01, 0x00, 0x00, 0x00), 1);   /* a 16550 at reset: powered, left as it is */
    CHECK_INT(om_nl_answers(0x61, 0xC1, 0x03, 0x0B, 0x00), 1);   /* a game's 8N1, FIFOs on, DTR RTS OUT2, a byte in */
    CHECK_INT(om_nl_answers(0x60, 0xC4, 0x03, 0x0B, 0x01), 1);   /* an interrupt pending that IER enabled */
    CHECK_INT(om_nl_answers(0x60, 0x31, 0x03, 0x0B, 0x00), 0);   /* IIR bits 4-5 set: not a 16550 */
    CHECK_INT(om_nl_answers(0x60, 0x01, 0x03, 0xEB, 0x00), 0);   /* MCR bits 5-7 set: not a 16550 */
    CHECK_INT(om_nl_answers(0x40, 0x01, 0x03, 0x0B, 0x00), 0);   /* TEMT without THRE: not a 16550 */
    CHECK_INT(om_nl_answers(0x60, 0xC4, 0x03, 0x0B, 0x00), 0);   /* an interrupt IER never enabled: not a 16550 */
    CHECK_INT(om_nl_answers(0x60, 0xC4, 0x83, 0x0B, 0x00), 1);   /* DLAB set: IER is the divisor, not checked */
    /* om_nl_kept_call: a call a game left up (the boot after a room's game): the 16550 answers with DTR still set, so
     * the menu skips its boot intro; a cold boot's freshly powered 16550 (MCR 0) or open bus plays it */
    CHECK_INT(om_nl_kept_call(0x61, 0xC1, 0x03, 0x0B, 0x00), 1);   /* a game's 8N1, DTR RTS OUT2: a call left up */
    CHECK_INT(om_nl_kept_call(0x60, 0x01, 0x03, 0x01, 0x00), 1);   /* DTR alone */
    CHECK_INT(om_nl_kept_call(0x60, 0x01, 0x00, 0x00, 0x00), 0);   /* a 16550 at reset: cold, the intro plays */
    CHECK_INT(om_nl_kept_call(0x60, 0x01, 0x03, 0x0A, 0x00), 0);   /* RTS OUT2, DTR dropped: no call kept */
    CHECK_INT(om_nl_kept_call(0xFF, 0xFF, 0xFF, 0xFF, 0xFF), 0);   /* open bus: nothing powered */
    CHECK_INT(om_nl_kept_call(0x60, 0x31, 0x03, 0x0B, 0x00), 0);   /* not a 16550, whatever MCR reads */
    return th_done("test_nlpower");
}
