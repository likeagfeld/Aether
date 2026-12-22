/*
 * lockstep_stub.h -- host stand-in for glue/lockstep.h, force-included
 * (-include) when tests/test_wc2_net.py compiles the SH-2 shim
 * glue/ports/warcraft2/wc2_net.c natively for host_test/shim_test.c.
 *
 * It claims the XB_LOCKSTEP_H guard so the real header (which pulls in
 * net_api.h / port.h and static-asserts a 12-byte packet that an LP64 host
 * cannot have) is skipped. It declares ONLY what wc2_net.c uses, with the
 * real names; tests/test_wc2_net.py checks every field and constant here
 * against glue/lockstep.h (names, and the value of XB_E_FLOW_DESYNC).
 * barrier.h, halter.h and drain_logic.h are the real headers.
 */
#ifndef WC2_LOCKSTEP_STUB_H
#define WC2_LOCKSTEP_STUB_H
#define XB_LOCKSTEP_H 1

#include "xb_types.h"

struct xb_pkt {
    u16 tag;
    u16 pad_a;
    u16 pad_b;
    u8  kind;
    u8  info;
    u32 check;
};

struct xb_glue {
    volatile u32 active;
    volatile u32 halted;
    u32 role;
    volatile u32 vbl;
    volatile u32 service_count;
    volatile u32 live_vbl;
    u32 step;
    u32 bar_ord;
    struct xb_pkt m, s;
    u32 expect_tag;
};

extern struct xb_glue xb_g;

#define XB_E_FLOW_DESYNC    0xFFFFFD1EUL

void xb_exchange_checked(struct xb_pkt *local);
u32  xb_is_barrier_kind(u32 kind);

#endif
