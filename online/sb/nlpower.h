/* online/sb/nlpower.h -- the NetLink's 16550 read before anything is done to it: at the menu's boot (menu/app/main.c) and beside a
 * WiFi adapter (p2bus.c). BSD-3-Clause. */
#ifndef OM_NLPOWER_H
#define OM_NLPOWER_H
#include <stdint.h>

static inline int om_nl_answers(uint8_t lsr, uint8_t iir, uint8_t lcr, uint8_t mcr, uint8_t ier)
{
    if (lsr == 0xFF || (lsr == iir && iir == lcr && lcr == mcr)) return 0;
    if ((iir & 0x30) || (mcr & 0xE0) || ((lsr & 0x40) && !(lsr & 0x20))) return 0;
    return (lcr & 0x80) || (iir & 1) || (ier & 0x0F);
}
/* A call a game left up: the 16550 answers (as above) with DTR (MCR bit 0) still set; a cold boot's reads MCR 0. The
 * menu's boot intro is skipped then (main.c). Read-only */
static inline int om_nl_kept_call(uint8_t lsr, uint8_t iir, uint8_t lcr, uint8_t mcr, uint8_t ier)
{
    return om_nl_answers(lsr, iir, lcr, mcr, ier) && (mcr & 0x01);
}
#endif
