/*
 * pump_test.c -- host test of wc2_net.c's pump spacing (D26; the 1-VBL gap
 * root cause in .superpowers/sdd/2026-10-29-warcraft2-network/vbl1-gaps.md).
 *
 * wc2_net.c is compiled natively with host_test/lockstep_stub.h force-included
 * (as tests/test_wc2_net.py does for shim_test.c) and linked with the stubs
 * below. xb_exchange_checked is MODELED as a call that BLOCKS inside the
 * library for `block` VBLs (xb_g.vbl advances while it runs) and returns a
 * prefill pair (expect_tag = 0xFFFFFFFF, so no stream data is processed).
 *
 * Rule checked: every pump exchange starts at least WC2_NET_PUMP_VBLS VBLs
 * after the previous exchange RETURNED. Stamping wc2_last_vbl before the call
 * (the defect) lets a caller through 1 VBL after a long exchange.
 * Output: PASS/FAIL lines, RESULT PASS/FAIL. tests/test_port_wc2.py runs it.
 */
#include <stdio.h>
#include <stdlib.h>
#include "wc2_net.h"
#include "lockstep_stub.h"

struct xb_glue xb_g;
extern struct wc2_net wc2_n;
void wc2_net_begin(void);
void wc2_net_pump(void);
void wc2_net_leave(void);
void wc2_net_start_match(void);
extern const u32 wc2_net_vtable[8];

static unsigned calls, block, fails, mirror;
static u32 start_vbl[64], end_vbl[64];

void xb_exchange_checked(struct xb_pkt *local)
{
    (void)local;
    if (calls < 64) start_vbl[calls] = xb_g.vbl;
    xb_g.vbl += block;                   /* the call waits inside the library */
    xb_g.live_vbl += block;
    xb_g.service_count += block;
    xb_g.step++;
    xb_g.expect_tag = 0xFFFFFFFFUL;      /* prefill: nothing to unpack */
    if (mirror) {                        /* both consoles sent the same packet
                                            (an idle stream / both HOLD) */
        xb_g.m = *local;
        xb_g.s = *local;
        xb_g.expect_tag = local->tag;
    }
    if (calls < 64) end_vbl[calls] = xb_g.vbl;
    calls++;
}

u32 xb_is_barrier_kind(u32 k) { return k >= 0x40u && k < 0x70u && k != 0x46u; }
void xb_fatal(u32 c) { printf("FAIL fatal %08lx\n", (unsigned long)c); printf("RESULT FAIL\n"); exit(1); }
void wc2_net_fault(u32 why) { printf("FAIL fault %lu\n", (unsigned long)why); printf("RESULT FAIL\n"); exit(1); }

#define CHECK(name, cond) do { if (cond) printf("PASS %s\n", name); \
                               else { printf("FAIL %s\n", name); fails++; } } while (0)

int main(void)
{
    unsigned i, ok, before;

    xb_g.active = 1; xb_g.halted = 0; xb_g.role = 1;
    xb_g.vbl = 100;
    wc2_net_begin();

    /* a long exchange: 6 VBL inside the library */
    block = 6;
    xb_g.vbl = 102;
    wc2_net_pump();
    CHECK("pump.first_exchange", calls == 1 && end_vbl[0] == 108);
    /* 1 VBL after it returned: must wait */
    xb_g.vbl = 109;
    before = calls;
    wc2_net_pump();
    CHECK("pump.spacing_after_return", calls == before);
    xb_g.vbl = 110;
    wc2_net_pump();
    CHECK("pump.exchanges_at_spacing", calls == before + 1);
    /* never twice without the spacing, whatever the call pattern (frame hook,
     * load hook and drv_read's spin all call the same pump) */
    block = 0;
    for (i = 0; i < 200; i++) {
        if (i % 3 == 0)
            block = (i * 7) % 5;         /* exchanges of 0..4 VBL */
        wc2_net_pump();
        wc2_net_pump();                  /* a second caller in the same VBL */
        xb_g.vbl++;
    }
    ok = 1;
    for (i = 1; i < calls && i < 64; i++)
        if (start_vbl[i] - end_vbl[i - 1] < 2u)      /* = WC2_NET_PUMP_VBLS (tied by test_n1) */
            ok = 0;
    CHECK("pump.every_gap_from_return", ok && calls > 20);
    /* Rematch (Task 4b review I1): match 1 -> wc2_net_leave (LEFT) ->
     * wc2_setup_reenter (stream not live) -> the next setup hook starts the
     * stream again (wc2_net_start_match) -> match 2 exchanges. */
    {
        unsigned c0, outs;
        mirror = 1; block = 0;
        xb_g.vbl += 10;
        wc2_net_pump();                              /* match 1 still streaming */
        CHECK("rematch.match1_stream", wc2_n.state == WC2_NS_STREAM);
        wc2_net_leave();
        CHECK("rematch.match1_left", wc2_n.state == WC2_NS_LEFT);
        xb_g.vbl += 10;
        c0 = calls;
        wc2_net_pump();                              /* menus: no stream exchange */
        CHECK("rematch.no_stream_while_left", calls == c0);
        wc2_net_start_match();                       /* match 2's setup hook */
        CHECK("rematch.match2_stream_started", wc2_n.state == WC2_NS_STREAM);
        c0 = calls;
        for (i = 0; i < 10; i++) { xb_g.vbl += 2; wc2_net_pump(); }
        CHECK("rematch.match2_stream_runs", calls == c0 + 10 && wc2_n.state == WC2_NS_STREAM);
        outs = wc2_n.slices_out;
        wc2_net_start_match();                       /* live: never restarted */
        CHECK("rematch.no_restart_while_live",
              wc2_n.state == WC2_NS_STREAM && wc2_n.slices_out == outs && outs > 0);
        /* pfnInit (drv_init) takes the same path after a leave */
        wc2_net_leave();
        ((s32 (*)(void))wc2_net_vtable[0])();
        CHECK("rematch.pfninit_from_left", wc2_n.state == WC2_NS_STREAM);
        mirror = 0;
    }
    printf("STAT calls=%u\n", calls);
    printf("RESULT %s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}
