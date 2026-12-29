/* menu/app/onport2.c -- the WiFi adapter on controller port 2 beside SGL's pad reading (online/sb/p2bus.c is the link). SGL is told by its
 * own calls to leave port 2 out, the adapter is asked, and without an answer SGL has the port again and the NetLink is the modem.
 * No SMPC command of our own: SGL's request is never cancelled or waited for.
 * SPDX-License-Identifier: GPL-3.0-only (it is linked with p2bus.c, which includes p2link.h, ported from SATURNET 0.7.1,
 * Copyright (C) 2026 shurBAYO) */
#include "sgl.h"
#include "onparts.h"
#include "nlpower.h"
#include "vdp2theme.h"
#include "../../online/sb/p2bus.h"
#include "../../online/sb/smpcpad.h"

#ifndef OM_P2_SR                                        /* a host test has its own */
#define OM_P2_SR   (*(volatile uint8_t *)0x20100061u)
#define OM_P2_NL(r) (*(volatile uint8_t *)(0x25895001u + 4u * (r)))
#endif
#define SR_PADS   0x80u                                 /* the pads' answer; without it the status, which SGL asks first */
#define SR_PORT2_OUT 0x8Cu                              /* a pads' answer whose request asked nothing of port 2 */
#define SR_FROM   2u                                    /* looked for from this frame on */
#define LATE_FRAMES 180u                                /* an adapter that answers late is asked for so long */
#define SR_FRAMES 10u                                   /* else the NetLink, as without an adapter */
#define UART_MSR  (0x25895001u + 4u * 6u)               /* p2bus.c answers it for the adapter */
#define PORT_ASKED 0u
#define PORT_OUT   3u

/* saturn-io sends no SMPC command here (main.c powers the NetLink): its SF stays plain memory, as without the hooks */
volatile uint8_t *saturn_smpc_test_sf(void) { static volatile uint8_t sf; return &sf; }

/* p2bus.c's, for programs that read the pads themselves */
bool pad_port2_link, g_pad_busy;
bool smpc_idle(void) { return true; }
uint16_t pad_collect(void) { return 0; }

uint8_t saturn_uart_bus_read(uint32_t addr);

enum { P2_SGLS, P2_LEAVING, P2_OURS };
static uint8_t s_port, s_seen, s_frames;

static int sgl_port2(uint8_t mode) { return slSetPortMode2(mode) == OK && slGetStatus() == OK; }

void om_p2_give(void)
{
    int n;
    if (s_port == P2_SGLS) return;
    p2bus_end();                                        /* the adapter keeps its call */
    for (n = 0; n < 1000 && !sgl_port2(PORT_ASKED); n++) ;
    s_port = P2_SGLS;
}

static int netlink(void)
{   /* 0: none answers; 1: there; 2: with a call left up */
    uint8_t ier = OM_P2_NL(1), iir = OM_P2_NL(2), lcr = OM_P2_NL(3), mcr = OM_P2_NL(4), lsr = OM_P2_NL(5);
    if (!om_nl_answers(lsr, iir, lcr, mcr, ier)) return 0;
    return om_nl_kept_call(lsr, iir, lcr, mcr, ier) && (OM_P2_NL(6) & 0x80u) ? 2 : 1;
}

static int port2_out(void)
{   /* the pads' answer stands only shortly before the next V-blank: this frame waits for it */
    uint32_t v = om_v2_vblanks();
    do {
        uint8_t sr = OM_P2_SR;
        if (sr & SR_PADS) return (sr & SR_PORT2_OUT) == SR_PORT2_OUT;
    } while (om_v2_vblanks() == v);
    return 0;
}

static int use_netlink(uint8_t via)
{
    om_p2_give();
    om_call_goes_over(via);
    return 1;
}

int om_p2_step(int late)
{   /* 0: again next frame; 1: the modem is chosen. Without an adapter the NetLink's registers are not touched here */
    int nl;
    if (s_port == P2_SGLS) {
        if (om_call_via() == OM_VIA_PICKED) return 1;
        s_seen = s_frames = 0;
        if (sgl_port2(PORT_OUT)) s_port = P2_LEAVING;
        return 0;
    }
    if (s_port == P2_LEAVING) {
        if (!s_seen) {
            if (++s_frames < SR_FROM) return 0;
            s_seen = (uint8_t)port2_out();
            if (!s_seen) return s_frames < SR_FRAMES ? 0 : use_netlink(OM_VIA_NETLINK);
            s_frames = 0;
            return 0;                                   /* the knock right after a V-blank */
        }
        if (!p2bus_choose()) {                          /* late: no NetLink either; the adapter may be busy or starting */
            if (p2bus_older()) return use_netlink(OM_VIA_OLD);
            return late && ++s_frames < LATE_FRAMES ? 0 : use_netlink(OM_VIA_NETLINK);
        }
        s_port = P2_OURS;
    }
    if (p2bus_asks()) return 0;
    nl = netlink();
    if (!p2bus_on()) return use_netlink(OM_VIA_NETLINK);
    if (nl == 2 && !(saturn_uart_bus_read(UART_MSR) & 0x80u)) return use_netlink(OM_VIA_HELD);
    om_call_goes_over(nl ? OM_VIA_BOTH : OM_VIA_ADAPTER);
    return 1;
}
