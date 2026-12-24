/* p2bus.c - the lobby programs' modem as an adapter on controller port 2 (make P2LINK=1): saturn-io's two A-bus hooks
 * (SATURN_UART_BUS_HOOKS, uart.h) answered by ../patches/common/p2link.h, so the library, its dial and nlc.c run as
 * they are. Nothing else on the A-bus answers: the quirk and settle addresses are accepted and dropped.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * It includes p2link.h (ported from SATURNET 0.7.1, Copyright (C) 2026 shurBAYO, GPL-3.0-only): a program linked
 * with this file is a combined work under GPL-3.0-only. */

#include <stdint.h>

#define P2_CD0 0                    /* a lobby program asks the adapter before it believes a call is up */
#include "../patches/common/p2link.h"

#define P2_UART 0x25895001u         /* the window the library probes first: registers 4 bytes apart */

uint8_t saturn_uart_bus_read(uint32_t addr);
void saturn_uart_bus_write(uint32_t addr, uint8_t val);

static int reg_of(uint32_t addr)
{
    uint32_t d = addr - P2_UART;

    return d < 32u && !(d & 3u) ? (int)(d >> 2) : -1;
}

uint8_t saturn_uart_bus_read(uint32_t addr)
{
    int r = reg_of(addr);

    return r < 0 ? 0xFF : p2_rd(r);
}

void saturn_uart_bus_write(uint32_t addr, uint8_t val)
{
    int r = reg_of(addr);

    if (r >= 0)
        p2_wr(r, val);
}

/* The rig reads them (p2bus_stats: visits, failed visits). */
const unsigned long *p2bus_stats(void)
{
    return &P2.visits;
}
