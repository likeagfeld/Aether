/* p2bus.c - the lobby programs' two modems (make P2LINK=1): saturn-io's A-bus hooks (SATURN_UART_BUS_HOOKS, uart.h).
 * With the NetLink chosen every byte goes to the A-bus as the library would send it. With the adapter on controller
 * port 2 chosen (../patches/common/p2link.h) the UART's window is answered by its link and nothing else answers: the
 * quirk and settle addresses are accepted and dropped. The library, its dial and nlc.c run as they are.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * It includes p2link.h (ported from SATURNET 0.7.1, Copyright (C) 2026 shurBAYO, GPL-3.0-only): a program linked
 * with this file is a combined work under GPL-3.0-only. */

#include <stdint.h>

#include "nlc.h"
#include "nlpower.h"
#include "p2bus.h"
#include "smpcpad.h"

/* A failed visit is over in less than a millisecond and the library asks in a tight loop: 300 of them went by while an adapter
   stood still for 200 ms, and its call was given up. So one counts for a field: the beam is above where it was at the last. */
#define P2_DEAD 400
static int next_field(void)
{
    static uint16_t last;
    uint16_t at;

    (void)*(volatile uint16_t *)0x25F80002u;        /* latches the counters */
    at = *(volatile uint16_t *)0x25F8000Au & 0x1FFu;
    int r = at <= last;
    last = at;
    return r;
}
#define P2_COUNTS(until) next_field()
#define P2_CD0 0                    /* a lobby program asks the adapter before it believes a call is up */
#include "../patches/common/p2link.h"

#define P2_UART 0x25895001u         /* the window the library probes first: registers 4 bytes apart */
#ifndef P2BUS_NL                    /* a host test has its own */
#define P2BUS_NL(r) (*(volatile uint8_t *)(P2_UART + 4u * (r)))
#endif

uint8_t saturn_uart_bus_read(uint32_t addr);
void saturn_uart_bus_write(uint32_t addr, uint8_t val);

uint8_t p2bus_force;
int (*p2bus_need)(void);
static uint8_t chosen, unused, held;     /* .bss: crt0.S clears it each time the program is loaded */

/* Before the link is opened, and again each time it is while the adapter is not there (it may still be starting,
   or was unplugged): no SMPC command may be running, as the knock takes port 2 from the SMPC for its length. A pad
   scan in flight is collected first (its buttons are read again a field later). */
int p2bus_choose(void)
{
    if (!chosen || !P2.on || P2.bad == P2_DEAD) {
        held = 0;
        (void)smpc_idle();
        if (g_pad_busy)
            (void)pad_collect();
        if (p2_use(p2bus_force) && p2bus_need && !p2bus_need()) {
            p2_off();
            p2bus_force = P2_MODEM;     /* not asked again */
            unused = 1;
        }
    }
    chosen = 1;
    pad_port2_link = P2.on;         /* port 2 is not asked: a visit may then run at any time */
    return P2.on;
}

int p2bus_knock(void)
{
    unsigned i;
    int there;

    if (p2bus_force || p2bus_on() || p2bus_older())
        return 0;
    (void)smpc_idle();
    if (g_pad_busy)
        (void)pad_collect();
    for (i = 0; i < sizeof P2; i++)
        ((unsigned char *)&P2)[i] = 0;
    there = p2_visit(P2_EVER);
    p2_give();
    P2.other = 0;                   /* one knock does not tell an older one */
    return there;
}

void p2bus_end(void)
{
    if (!p2bus_on())
        return;
    p2_off();
    pad_port2_link = false;
}

int p2bus_on(void)
{
    return chosen && P2.on;
}

int p2bus_asks(void)
{
    unsigned long sr;

    if (!p2bus_on() || P2.seen)
        return 0;
    sr = p2_mask();
    (void)p2_visit(P2_EVER);
    P2_UNMASK(sr);
    return !P2.seen;
}

int p2bus_netlink(void)
{
    uint8_t ier = P2BUS_NL(1), iir = P2BUS_NL(2), lcr = P2BUS_NL(3), mcr = P2BUS_NL(4), lsr = P2BUS_NL(5);

    if (!om_nl_answers(lsr, iir, lcr, mcr, ier))
        return 0;
    return om_nl_kept_call(lsr, iir, lcr, mcr, ier) && (P2BUS_NL(6) & 0x80u) ? 2 : 1;
}

int p2bus_waits(void)
{
    if (p2bus_asks())
        return 1;
    if (p2bus_on() && !(p2_rd(6) & 0x80u) && p2bus_netlink() == 2) {
        p2bus_end();
        held = 1;
    }
    return 0;
}

int p2bus_held(void)
{
    return held;
}

int p2bus_unused(void)
{
    return unused;
}

int p2bus_older(void)
{
    return chosen && P2.other;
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
