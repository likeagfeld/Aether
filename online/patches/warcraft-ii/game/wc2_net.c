/*
 * wc2_net.c -- WarCraft II the network NET_DRIVER: SH-2 vtable shims (Task 2).
 *
 * All decisions live in wc2_net.h (host-tested by host_test/net_test.c).
 * This file only binds them to the glue: one XBExchangeGameData per call of
 * exchange_one(), through the core's xb_exchange_checked (tag + echo checks,
 * XBErr halts, blocking guard), never a library internal (R29).
 *
 * Produces wc2_net_vtable[8] (psx-net-spec §1.1 slot order) for Task 3 to
 * install through the provider-1 pool literal 0x06044770 (plan R1.1). Linked
 * since Task 3 (games/warcraft2.yaml glue.sources); port.c does the wiring.
 *
 * Port obligations (Task 3+, port.c):
 *  - define void wc2_net_fault(u32 why): halt with a port code registered in
 *    PORT_HALTER.md, DETAIL = why (WC2_NF_*). Left undefined here on purpose,
 *    so the code and its documentation live with the port owner.
 *  - call wc2_net_begin() once the session is active (after the HELLO/SEED
 *    barriers), before the game's net_init.
 *  - call wc2_net_pump() once per displayed frame from foreground (the
 *    driver's read also pumps; every pump exchanges at most once per
 *    WC2_NET_PUMP_VBLS VBLs after the previous exchange returned, so the
 *    game's own first-turn spin keeps the stream moving).
 *  - call wc2_net_leave() on both consoles before ANY glue barrier or port
 *    sync (END/Quit, load barriers, xb_port_sync), and wc2_net_enter() at the
 *    aligned point after it. Never run xb_frame while the stream is active;
 *    an exchange by anyone else while the stream is live halts
 *    WC2_NF_FOREIGN at our next exchange (wc2_net.h "Foreign-exchange guard").
 *
 * pfnRead may wait inside one library exchange (accepted, bounded deviation
 * from psx-net-spec �1.4; see wc2_net.h).
 *
 * Calling convention (review I-4): the game is SHC-built and SHC treats
 * MACH/MACL as callee-saved (SHCCOMP.PDF �2 Table 2-5, relayed from the
 * Task 2 review); GCC's default SH ABI treats them as call-clobbered, and
 * the attribute renesas does NOT save them around calls into ordinary GCC
 * functions (measured this session: a renesas function calling an extern
 * emitted no MAC save). So every entry the game calls through the vtable
 * saves MACH/MACL itself on entry and restores them on exit (WC2_MAC_SAVE /
 * WC2_MAC_RESTORE), which covers every callee, including port code such as
 * check_word reached through xb_exchange_checked. Native host builds compile
 * the macros to nothing.
 */
#include "wc2_net.h"
#include "lockstep.h"
#include "barrier.h"
#include "halter.h"
#include "drain_logic.h"
#include "wc2_abi.h"            /* WC2_MAC_SAVE / WC2_MAC_RESTORE (I-4) */

void wc2_net_fault(u32 why) __attribute__((noreturn));   /* port.c (see above) */


struct wc2_net wc2_n;
static u32 wc2_last_vbl;
const struct wc2_net_obs *wc2_net_obs;   /* NULL = Task 3 behaviour (wc2_net.h) */

static void wc2_check(u32 r)
{
    if (r == WC2_NF_FLOW)
        xb_fatal(XB_E_FLOW_DESYNC);   /* glue meaning: packet kinds disagree */
    if (r)
        wc2_net_fault(r);
}

static u32 be32(const u8 *b)
{
    return ((u32)b[0] << 24) | ((u32)b[1] << 16) | ((u32)b[2] << 8) | b[3];
}

static void put32(u8 *b, u32 v)
{
    b[0] = (u8)(v >> 24); b[1] = (u8)(v >> 16); b[2] = (u8)(v >> 8); b[3] = (u8)v;
}

/* One exchange: our next slice out, the peer's slice in. */
/* Task 3 fix round 1 (review I1, Phase 1 instrument): histogram of VBLs spent
 * inside each XBExchangeGameData call (0..6, 7+) and their sum. Read by the
 * paired-run driver; no behaviour change. */
u32 wc2_xh[8];
u32 wc2_xvbl;

static void exchange_one(void)
{
    u32 t0;
    struct xb_pkt p;
    const struct xb_pkt *peer;
    u8 b[WC2_NET_SLICE], pb[WC2_NET_SLICE];
    u32 kind;

    wc2_check(wc2_net_guard(&wc2_n, xb_g.step));   /* I-2: nobody else exchanged */
    kind = wc2_net_out_kind(&wc2_n);
    if (wc2_net_obs && wc2_net_obs->out_kind)
        kind = wc2_net_obs->out_kind(kind);
    p.tag = (u16)xb_g.step;
    if (kind == WC2_K_NET || kind == WC2_K_HOLD) {
        wc2_net_slice_out(&wc2_n, b);
        p.pad_a = (u16)(((u32)b[0] << 8) | b[1]);
        p.pad_b = (u16)(((u32)b[2] << 8) | b[3]);
        p.check = be32(&b[4]);
    } else {                          /* an observer's kind (EXIT): no slice taken */
        u32 d = wc2_net_obs->out_data ? wc2_net_obs->out_data() : 0u;
        p.pad_a = (u16)(d >> 16);
        p.pad_b = (u16)d;
        p.check = 0;
    }
    p.kind = (u8)kind;
    p.info = (u8)xb_g.bar_ord;
    t0 = xb_g.vbl;
    xb_exchange_checked(&p);
    t0 = xb_g.vbl - t0;                         /* VBLs spent inside the library call */
    wc2_xh[t0 < 7u ? t0 : 7u]++;
    wc2_xvbl += t0;
    wc2_net_mark(&wc2_n, xb_g.step);
    if (xb_g.expect_tag == 0xFFFFFFFFUL)
        return;                       /* prefill copies: packet 0 comes back
                                         again at step q (lockstep.c) */
    if (wc2_net_obs && wc2_net_obs->on_pair &&
        wc2_net_obs->on_pair(&xb_g.m, &xb_g.s, xb_g.bar_ord, xb_g.step))
        return;                       /* consumed by the observer (exit protocol) */
    peer = xb_g.role ? &xb_g.s : &xb_g.m;
    pb[0] = (u8)(peer->pad_a >> 8); pb[1] = (u8)peer->pad_a;
    pb[2] = (u8)(peer->pad_b >> 8); pb[3] = (u8)peer->pad_b;
    put32(&pb[4], peer->check);
    wc2_check(wc2_net_pair(&wc2_n, xb_g.m.kind, xb_g.s.kind, xb_g.m.info,
                           xb_g.s.info, xb_g.bar_ord, xb_is_barrier_kind(xb_g.m.kind),
                           peer->tag, peer->kind, pb));
    if (wc2_net_obs && wc2_net_obs->on_peer)
        wc2_net_obs->on_peer(peer);
}

static u32 stream_live(void)
{
    return xb_g.active && !xb_g.halted &&
           (wc2_n.state == WC2_NS_STREAM || wc2_n.state == WC2_NS_LEAVING);
}

void wc2_net_begin(void)
{
    wc2_net_setup(&wc2_n, xb_g.role);
    wc2_net_mark(&wc2_n, xb_g.step);
    wc2_last_vbl = xb_g.vbl;
}

/* Never a wait: a call before the spacing has elapsed returns at once.
 * Task 3 fix round 1 (review I1): at most one exchange per WC2_NET_PUMP_VBLS
 * VBLs (measured from the end of the previous exchange), with
 * XB_PORT.exchange_rate equal to it. Measured (t3d-game): at one
 * 14-B packet per VBL, two packets can land inside one receive interval of
 * the 16-B FIFO that XBVBLTask drains once per VBL (the line carries up to
 * 24 B per frame at 14,400 bit/s) -> overrun -> bad packet -> a library link
 * re-sync ('a'..'f') about once per net turn, ~23 VBL inside one
 * XBExchangeGameData call -> the game ran at ~1/3 of native pace. */
#ifndef WC2_NET_PUMP_VBLS
#define WC2_NET_PUMP_VBLS 2u
#endif

void wc2_net_pump(void)
{
    if (!stream_live() || xb_g.vbl - wc2_last_vbl < WC2_NET_PUMP_VBLS)
        return;
    exchange_one();
    /* stamped AFTER the call (D26; .superpowers/.../vbl1-gaps.md): the
     * exchange can block inside the library for several VBL, and the spacing
     * the library needs is from the END of one call to the start of the next.
     * Stamped before, a caller (frame hook, load hook, drv_read's spin) got
     * through 1 VBL after a long exchange returned (measured ~7% of DIAL's
     * in-game gaps). */
    wc2_last_vbl = xb_g.vbl;
}

/* Bounded like a glue barrier (barrier.c): no tick for
 * XB_BARRIER_NOTICK_POLLS calls, or XB_BARRIER_TIMEOUT_VBLS live VBLs. */
void wc2_net_leave(void)
{
    struct xb_notick nt;
    u32 start = xb_g.live_vbl;

    if (!stream_live())
        return;
    wc2_net_leave_begin(&wc2_n);
    xb_notick_init(&nt, xb_g.service_count);
    while (wc2_n.state != WC2_NS_LEFT) {
        if (xb_notick_step(&nt, xb_g.service_count, XB_BARRIER_NOTICK_POLLS) ||
            xb_g.live_vbl - start > XB_BARRIER_TIMEOUT_VBLS)
            wc2_check(WC2_NF_LEAVE);
        exchange_one();
    }
}

/* Start the stream for a new match: a fresh wc2_net_setup when OFF (match 1)
 * or LEFT (rematch, after wc2_net_leave and wc2_setup_reenter); a no-op while
 * the stream is live. Called by the port's setup hook and by pfnInit. */
void wc2_net_start_match(void)
{
    if (wc2_net_startable(wc2_n.state))
        wc2_net_begin();
}

void wc2_net_enter(void)
{
    if (wc2_n.state != WC2_NS_OFF) {
        wc2_net_reenter(&wc2_n);
        wc2_net_mark(&wc2_n, xb_g.step);
    }
}

void wc2_net_set_pkt_speed(u32 idx)
{
    wc2_n.pkt_speed = idx;
}

void wc2_net_peer_address(u8 *out)
{
    wc2_net_peer_addr(&wc2_n, out);
}

/* ------------------------------------------------ the 8 driver slots -- */
/* Every slot: MACH/MACL saved on entry, restored before return (I-4). */

static s32 drv_init(void)
{
    s32 r = 0;
    WC2_MAC_SAVE;
    if (!xb_g.active || xb_g.halted)
        r = WC2_NET_ERR_NOLINK;
    else
        wc2_net_start_match();
    WC2_MAC_RESTORE;
    return r;
}

static void drv_close(void)
{
    WC2_MAC_SAVE;
    WC2_MAC_RESTORE;
}

static void drv_flush(void)
{
    WC2_MAC_SAVE;
    wc2_net_flush(&wc2_n);
    WC2_MAC_RESTORE;
}

static void drv_local_addr(u8 *out)
{
    WC2_MAC_SAVE;
    wc2_net_local_addr(&wc2_n, out);
    WC2_MAC_RESTORE;
}

static void drv_broadcast_addr(u8 *out)
{
    WC2_MAC_SAVE;
    wc2_net_broadcast_addr(out);
    WC2_MAC_RESTORE;
}

static s32 drv_read(u8 *out)
{
    s32 r;
    WC2_MAC_SAVE;
    wc2_net_pump();
    if (wc2_net_obs && wc2_net_obs->read)
        wc2_net_obs->read();
    r = (s32)wc2_net_read(&wc2_n, out);
    if (wc2_net_obs && wc2_net_obs->after_read)
        wc2_net_obs->after_read(r);
    WC2_MAC_RESTORE;
    return r;
}

static void drv_write(const u8 *msg, const u8 *dest)
{
    WC2_MAC_SAVE;
    (void)dest;                       /* two nodes: dest ignored (spec �1.9) */
    wc2_check(wc2_net_write(&wc2_n, msg));
    if (wc2_net_obs && wc2_net_obs->on_write)
        wc2_net_obs->on_write(msg);
    WC2_MAC_RESTORE;
}

/* Task 3 (review m-8): calls per query code, peeked by the paired run, so
 * "only q0 is asked on the design-B path" is a measured count with its
 * denominator (codes >= 7 share the last cell). */
u32 wc2_q_count[8];

static s32 drv_query(s32 q)
{
    s32 r;
    WC2_MAC_SAVE;
    wc2_q_count[((u32)q < 7u) ? (u32)q : 7u]++;
    r = wc2_net_query(&wc2_n, (u32)q);
    WC2_MAC_RESTORE;
    return r;
}

const u32 wc2_net_vtable[8] = {
    (u32)drv_init,            /* 0 pfnInit */
    (u32)drv_close,           /* 1 pfnClose */
    (u32)drv_flush,           /* 2 pfnFlush */
    (u32)drv_local_addr,      /* 3 pfnGetLocalAddr */
    (u32)drv_broadcast_addr,  /* 4 pfnGetBroadcastAddr */
    (u32)drv_read,            /* 5 pfnRead */
    (u32)drv_write,           /* 6 pfnWrite */
    (u32)drv_query,           /* 7 pfnQuery */
};
