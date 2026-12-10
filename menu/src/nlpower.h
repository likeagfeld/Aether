/* menu/src/nlpower.h -- the boot's NetLink power-up (menu/app/main.c netlink_on): 1 when the modem's 16550 already
 * answers, read-only, so the menu leaves it powered as it is (a call a game left up survives the boot) instead of NEOFF
 * then NEON. The rule is saturn-io's saturn_uart_look (menu/lib/saturn-io/include/saturn_io/uart.h), PLAUSIBLE only:
 * open bus (LSR 0xFF) or one value on every register is no UART; reserved IIR bits 4-5 and MCR bits 5-7 read 0; TEMT
 * implies THRE; IIR bit 0 is set when IER enables nothing (IER read only while DLAB is clear). No RBR or MSR read (a
 * live call loses no byte and no delta) and no write. Host-tested: menu/host-tests/test_nlpower.c. BSD-3-Clause. */
#ifndef OM_NLPOWER_H
#define OM_NLPOWER_H
#include <stdint.h>

static inline int om_nl_answers(uint8_t lsr, uint8_t iir, uint8_t lcr, uint8_t mcr, uint8_t ier)
{
    if (lsr == 0xFF || (lsr == iir && iir == lcr && lcr == mcr)) return 0;
    if ((iir & 0x30) || (mcr & 0xE0) || ((lsr & 0x40) && !(lsr & 0x20))) return 0;
    return (lcr & 0x80) || (iir & 1) || (ier & 0x0F);
}
/* A call a game left up (the boot after a room's game, 2026-12-10: the return is too slow): the 16550 answers (as
 * above) with DTR (MCR bit 0) still set. A cold boot's freshly powered 16550 reads MCR 0 and open bus is no UART: the
 * menu's boot intro plays then, and is skipped on a kept call (main.c). Read-only, as om_nl_answers. */
static inline int om_nl_kept_call(uint8_t lsr, uint8_t iir, uint8_t lcr, uint8_t mcr, uint8_t ier)
{
    return om_nl_answers(lsr, iir, lcr, mcr, ier) && (mcr & 0x01);
}
#endif
