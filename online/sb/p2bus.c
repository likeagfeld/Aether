/* p2bus.c - the lobby programs' two modems (make P2LINK=1): saturn-io's A-bus hooks (SATURN_UART_BUS_HOOKS, uart.h).
 * With the NetLink chosen every byte goes to the A-bus as the library would send it. With the adapter on controller
 * port 2 chosen (../patches/common/p2link.h) the UART's window is answered by its link and nothing else answers: the
 * quirk and settle addresses are accepted and dropped. The library, its dial and nlc.c run as they are.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * It includes p2link.h (ported from SATURNET 0.7.1, Copyright (C) 2026 shurBAYO, GPL-3.0-only): a program linked
 * with this file is a combined work under GPL-3.0-only. */

#include <stdint.h>

#include "p2bus.h"

#define P2_CD0 0                    /* a lobby program asks the adapter before it believes a call is up */
#include "../patches/common/p2link.h"

#define P2_UART 0x25895001u         /* the window the library probes first: registers 4 bytes apart */

uint8_t saturn_uart_bus_read(uint32_t addr);
void saturn_uart_bus_write(uint32_t addr, uint8_t val);

uint8_t p2bus_force;
static uint8_t chosen;             /* .bss: crt0.S clears it each time the program is loaded */

/* Before the link is opened, and again each time it is while the adapter is not there (it may still be starting,
   or was unplugged): no SMPC command may be running, as the knock takes port 2 from the SMPC for its length. */
int p2bus_choose(void)
{
    if (!chosen || !P2.on || P2.bad == P2_DEAD)
        (void)p2_use(p2bus_force);
    chosen = 1;
    return P2.on;
}

int p2bus_on(void)
{
    return chosen && P2.on;
}

static int reg_of(uint32_t addr)
{
    uint32_t d = addr - P2_UART;

    return d < 32u && !(d & 3u) ? (int)(d >> 2) : -1;
}

uint8_t saturn_uart_bus_read(uint32_t addr)
{
    int r;

    if (!p2bus_on())
        return *(volatile uint8_t *)addr;
    r = reg_of(addr);
    return r < 0 ? 0xFF : p2_rd(r);
}

void saturn_uart_bus_write(uint32_t addr, uint8_t val)
{
    int r;

    if (!p2bus_on()) {
        *(volatile uint8_t *)addr = val;
        return;
    }
    r = reg_of(addr);
    if (r >= 0)
        p2_wr(r, val);
}

/* The rig and the diagnostics read them: visits, failed visits. */
const unsigned long *p2bus_stats(void)
{
    return &P2.visits;
}
