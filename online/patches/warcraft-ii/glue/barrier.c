/*
 * barrier.c -- exchange barriers (HELLO / load PRE+POST / END) and the H9
 * load wrapper. See barrier.h for provenance.
 *
 * Determinism argument (DESIGN.md "Barrier"): both consoles enter a barrier
 * at the same lockstep step, and every exit decision is made only from the
 * returned {master, slave} pair, which the library manual guarantees is identical on
 * both consoles at the same call index. So both consoles leave after the
 * same number of exchanges (the library manual: "The same number of game data packets
 * must be sent ... by each side each session"). In-flight gameplay packets
 * returned while waiting are validated and discarded on both consoles.
 */
#include "barrier.h"
#include "lockstep.h"
#include "vblank.h"
#include "halter.h"
#include "drain_logic.h"
#include "session_logic.h"

#define P (&XB_PORT)

static u32 ram_ptr(u32 a)
{
    a &= 0xDFFFFFFFUL;                         /* fold the cache-through alias */
    return (a >= 0x00200000UL && a < 0x00300000UL) ||   /* LWRAM 1 MB */
           (a >= 0x06000000UL && a < 0x06100000UL);     /* HWRAM 1 MB */
}

u32 xb_name_hash(const char *name)
{
    u32 h = 0, i;
    if (!ram_ptr((u32)name))
        return (u32)name;
    for (i = 0; i < 32 && name[i]; i++)
        h = h * 33u + (u8)name[i];
    return h;
}

static void make_pkt(struct xb_pkt *p, u32 data32, u32 kind, const u32 *check32)
{
    p->tag = (u16)xb_g.step;
    p->pad_a = (u16)(data32 >> 16);
    p->pad_b = (u16)data32;
    p->kind = (u8)kind;
    p->info = (u8)xb_g.bar_ord;
    p->check = check32 ? *check32 : P->check_word();
}

/* Bring-up pace gate (docs/wc2/bringup-overrun-rca.md sec. 2/5): the barrier
 * and clean-handshake loops call the library as soon as the previous call
 * returns; with packets queued in the library that is 2+ 14-B packets per
 * VBL against ~24 B per frame on the line and a 16-B RX FIFO that the
 * library pump drains once per VBL (WC2 bring-up overrun). With the port's
 * barrier_pace = n, an exchange starts only n VBLs (xb_g.vbl) or more after
 * the previous barrier / clean exchange RETURNED (stamped after the call,
 * never at its start). The wait keeps the loops' bounds: polls without a
 * tick (own bound: a 2-VBL wait spans far more polls than the loop's 128,
 * with the caller's DETAIL) and the loop's live-VBL timeout. Keepalives are not
 * paced (they run inside masked long ops, D23). Compiled only with
 * -DXB_BARRIER_PACE: without it this file is byte-for-byte the unpaced
 * glue. XB_BARRIER_PACE_FORCE=n overrides the port field (verification
 * builds only, for a port.c that does not set it; a ship yaml under games/
 * that sets it fails tests/test_glue_barrier_pace.py).
 * A barrier that cannot tick (ISR, SR.I = 15, service off, SCU VBLK-IN
 * masked: lockstep.c can_block's conditions) skips the wait, so can_block
 * halts D6000004 with its own DETAIL at once instead of spinning (D23).
 * Dead VBL with the pace on: the loop's 128-call no-tick bound cannot fire
 * first, so the halt is pace_wait's: FD1B with the caller's DETAIL (2 / 3)
 * after XB_PACE_POLLS polls without a tick, i.e. a long freeze first (the
 * drain's bound; review b01896b F6 estimates ~20-30 s, untimed). */
#if defined(XB_BARRIER_PACE_FORCE) && !defined(XB_BARRIER_PACE)
#error "XB_BARRIER_PACE_FORCE needs -DXB_BARRIER_PACE"
#endif
#ifdef XB_BARRIER_PACE
#ifdef XB_BARRIER_PACE_FORCE
#define XB_PACE_VBLS ((u32)(XB_BARRIER_PACE_FORCE))
#else
#define XB_PACE_VBLS ((u32)P->barrier_pace)
#endif
#define XB_PACE_POLLS 0x04000000UL      /* spin polls WITHOUT a tick (as drain) */
static u32 xb_pace_last;                /* xb_g.vbl when the last paced call returned */

/* At most pace VBLs while ticks flow, so the caller's own live-VBL timeout
 * still bounds the loop (checked on its next pass); a dead VBL halts here
 * with the caller's no-tick DETAIL instead of spinning. */
static void pace_wait(u32 detail)
{
    struct xb_notick nt;
    u32 pace = XB_PACE_VBLS;
    if (xb_in_interrupt() || (xb_get_sr() & 0xF0u) == 0xF0u || !xb_g.service ||
        (P->scu_mask_shadow && (*P->scu_mask_shadow & 1u)))
        return;                         /* no tick possible: can_block halts */
    xb_notick_init(&nt, xb_g.service_count);
    while (xb_g.vbl - xb_pace_last < pace) {
        if (xb_notick_step(&nt, xb_g.service_count, XB_PACE_POLLS)) {
            xb_g.detail = detail;
            xb_fatal(XB_E_BAR_TIMEOUT);
        }
    }
}
#define XB_PACE_WAIT(detail) pace_wait(detail)
#define XB_PACE_STAMP() (xb_pace_last = xb_g.vbl)
#else
#define XB_PACE_WAIT(detail) ((void)0)
#define XB_PACE_STAMP() ((void)0)
#endif

void xb_barrier_ex(u32 kind, u32 data32, const u32 *check32, u32 flags,
                   struct xb_pkt *adopt)
{
    struct xb_pkt pkt;
    u32 prev_ord, ord, start, mk, sk, r;
    struct xb_notick nt;

    if (!xb_g.active || xb_g.halted)
        return;
    prev_ord = xb_g.bar_ord & 0xFFu;
    xb_g.bar_ord++;
    ord = xb_g.bar_ord & 0xFFu;
    xb_g.bar_hash = data32;
    xb_g.bar_kind = kind;
    if (kind == XB_K_BAR_PRE)  xb_g.phase = XB_PH_BAR_PRE;
    if (kind == XB_K_BAR_POST) xb_g.phase = XB_PH_BAR_POST;
    start = xb_g.live_vbl;
    xb_notick_init(&nt, xb_g.service_count);

    for (;;) {
        /* foreground bound (BUG-E fix 3, review item 7): no tick across
         * XB_BARRIER_NOTICK_POLLS exchange calls; resets on every tick */
        if (xb_notick_step(&nt, xb_g.service_count, XB_BARRIER_NOTICK_POLLS)) {
            xb_g.detail = 2;
            xb_fatal(XB_E_BAR_TIMEOUT);
        }
        XB_PACE_WAIT(2);
        make_pkt(&pkt, data32, kind, check32);
        xb_exchange_checked(&pkt);
        XB_PACE_STAMP();
        mk = xb_g.m.kind;
        sk = xb_g.s.kind;
        r = xb_barrier_pair(mk, sk, xb_g.m.info, xb_g.s.info, kind, ord, prev_ord,
                            xb_is_barrier_kind(mk));
        if (r == XB_BP_EXIT) {
            if ((flags & XB_BF_CMP_HASH) &&
                (xb_g.m.pad_a != xb_g.s.pad_a || xb_g.m.pad_b != xb_g.s.pad_b)) {
                xb_g.detail |= XB_D_HASH;
                xb_fatal(kind == XB_K_HELLO ? XB_E_BUILD_MISMATCH
                                            : XB_E_LOAD_DESYNC);
            }
            if ((flags & XB_BF_CMP_CHECK) && xb_g.m.check != xb_g.s.check) {
                xb_g.detail |= XB_D_CHECK;
                xb_fatal(XB_E_LOAD_DESYNC);
            }
            if (adopt) {
                adopt->tag = xb_g.m.tag; adopt->pad_a = xb_g.m.pad_a;
                adopt->pad_b = xb_g.m.pad_b; adopt->kind = xb_g.m.kind;
                adopt->info = xb_g.m.info; adopt->check = xb_g.m.check;
            }
            return;                                  /* both arrived */
        }
        if (r == XB_BP_FRAME) {
            /* in-flight gameplay frames: same validation as xb_frame, pads
             * discarded identically on both consoles */
            if (xb_g.expect_tag != 0xFFFFFFFFUL && xb_g.m.check != xb_g.s.check) {
                xb_g.detail |= XB_D_CHECK;
                xb_fatal(XB_E_FRAME_DESYNC);
            }
        } else if (r == XB_BP_ORD) {
            xb_g.detail |= XB_D_ORD;                 /* same barrier, other ordinal */
            xb_fatal(XB_E_LOAD_DESYNC);
        } else if (r == XB_BP_FLOW) {
            xb_fatal(XB_E_FLOW_DESYNC);              /* kinds disagree */
        }
        if (xb_g.live_vbl - start > XB_BARRIER_TIMEOUT_VBLS)
            xb_fatal(XB_E_BAR_TIMEOUT);
    }
}

#ifndef XB_NO_DEAD_API   /* no port calls it; 3DD drops it from region A */
void xb_barrier(u32 hash, u32 kind)
{
    xb_barrier_ex(kind, hash, XB_NULL, XB_BF_CMP_HASH | XB_BF_CMP_CHECK, XB_NULL);
}
#endif

#define XB_OPT_DRAIN     1u
#define XB_OPT_CLEAN     2u
#define XB_OPT_KEEPALIVE 4u
static void barrier_maybe_unmasked_ex(u32 kind, u32 hash, const u32 *check32,
                                      u32 flags, struct xb_pkt *adopt, u32 opts);

static void sync_kind(u32 kind, void *buf, u32 len)
{
    u8 *b = (u8 *)buf;
    struct xb_pkt got;
    u32 off, d, c, i, n;

    if (!xb_g.active || xb_g.halted)
        return;
    if (b == XB_NULL && len)            /* len 0: no chunk, no handshake */
        xb_fatal(XB_E_SYNC_ARG);
    for (off = 0; off < len; off += 8) {
        n = len - off;
        if (n > 8)
            n = 8;
        d = 0; c = 0;
        for (i = 0; i < 4; i++)
            d = (d << 8) | (i < n ? b[off + i] : 0);
        for (i = 4; i < 8; i++)
            c = (c << 8) | (i < n ? b[off + i] : 0);
        /* DIAL authoritative; BUG-H: after the last chunk, both clean
         * before the next silent phase (same unmask window) */
        barrier_maybe_unmasked_ex(kind, d, &c, 0, &got,
                                  len - off <= 8 ? XB_OPT_CLEAN : 0);
        d = ((u32)got.pad_a << 16) | got.pad_b;
        c = got.check;
        for (i = 0; i < n; i++) {
            u32 v = (i < 4) ? (d >> 24) : (c >> 24);
            b[off + i] = (u8)v;
            if (i < 4) d <<= 8; else c <<= 8;
        }
    }
}

void xb_sync_block(void *buf, u32 len)
{
    sync_kind(XB_K_OPTS, buf, len);
}

void xb_port_sync(u32 kind, void *buf, u32 len)
{
    if (kind < XB_K_PORT_FIRST || kind > XB_K_PORT_LAST)
        xb_fatal(XB_E_SYNC_ARG);
    sync_kind(kind, buf, len);
}

static u32 pick_arg(u32 i, u32 a0, u32 a1, u32 a2, u32 a3)
{
    switch (i) {                       /* load_name_arg is 1-based */
    case 1: return a0;
    case 2: return a1;
    case 3: return a2;
    default: return a3;
    }
}

/* Barrier that tolerates a masked caller (T10.2c, port option
 * load_unmask_level). If the caller runs with SR.I = 15 -- 3DD enters its
 * loads masked (T10.3, measured statically) -- the barrier's exchanges could
 * never see XBVBLTask (can_block would halt D6000004). With the option set,
 * SR.I is lowered to load_unmask_level for the barrier only; the timeout is
 * the barrier's own (XB_BARRIER_TIMEOUT_VBLS, live VBLs) and SR is restored
 * to the exact saved value (all bits, including T/S/Q/M) afterwards.
 * HAZARD (every level, 14 included): the window admits the game's own
 * V-Blank-IN chain (its VBL work runs mid-load), SH-2 on-chip sources at IPR
 * priority 15 (e.g. the master FRT input capture MANSYS.TXT tells apps to
 * set to IPRB 0FH) and any SCU source a game raised with SYS_CHGUIPR. The
 * port must show these harmless at that point.
 * Interrupt context: SR.I = 15 is also what the CPU sets when it accepts a
 * level-15 interrupt (SH7604_Hardware.txt l.3821-3822: "the interrupt
 * priority level is written to the SR's interrupt mask bits"). A barrier
 * from inside the glue's VBL hook or the game chain it calls must never
 * lower SR and wait for ticks there (R29): it halts D6000004 DETAIL 4
 * instead. Code running in some other game ISR is not detectable by the
 * glue; the port's hook placement must exclude it. */
/* BUG-E fix 1: drain the line before a masked load.
 * After a barrier both consoles stop calling the library, and XBVBLTask
 * transmits nothing (lib+0x1CB4 -> LED lib+0x680 + rx pump lib+0x4AC, which
 * only receives; measured, task-10.2 report BUG-E). The peer's last `queue`
 * packets (12 B + 2 B CRC each) are still on the line; a load that then runs
 * with SR.I = 15 stops the pump and a 16-B UART FIFO loses the rest (BUG-E:
 * 6 x 14 - 16 = 68 B, the measured overrun). So, still inside the unmask
 * window and with XBVBLTask servicing, wait until no byte has entered the
 * library's rx ring for roundTripLatency + 2 ticks (RTT from a fresh
 * XBGetInfo; ticks = XBVBLTask calls). Arrival is seen as a change of the
 * ring's write index, byte lib+0x226 (the pump stores it at lib+0x4AC ..
 * 0x570: lib+0x120 + 0x106; measured from the WH lib, which equals the disc
 * the library relocated -- a library data offset, not an API: unverified for any
 * other library build). It gives up (best effort, no halt) after
 * xb_drain_budget(RTT) = 8 x (RTT + 2) ticks of continuous arrivals (BUG-G
 * F1), and halts only via a FOREGROUND poll counter counting polls without a
 * tick (XB_DRAIN_POLLS), so a dead VBL still ends in the halter, D600000A
 * DETAIL 1.
 * Latch caveat (DESIGN.md): if the window's SR level lets a lower SCU source
 * latch and starve V-Blank-IN (BUG-E emulator observation, hardware
 * unverified), ticks stop and this ends in D600000A DETAIL 1 instead of a
 * silent black screen; fix 2 is on hold for E-1. */
#define XB_LIB_RX_WIDX 0x226u           /* rx ring write index (measured) */
#define XB_LIB_RX_RIDX 0x227u           /* rx ring read index (pump stops at
                                           write + 1 == read; measured) */
#define XB_DRAIN_POLLS 0x04000000UL     /* polls WITHOUT a tick (review item 6) */

/* Best effort (review item 5): the drain halts only when ticks stop
 * (D600000A DETAIL 1). If bytes keep arriving for the whole budget of
 * 8 x (RTT + 2) ticks while ticks flow (e.g. the peer is still in a library
 * resend, which E-1 showed recovers), it counts xb_g.drain_timeouts and lets
 * the load proceed. That our next library call then answers the peer's
 * resends is a hypothesis pending the C-G2 emulator run. */
static void drain_rx(void)
{
    const struct xb_info *info = xb_get_info();
    struct xb_drain_st st;
    u32 quiet, r;

    if (!xb_ptr_in_lib(info, sizeof *info)) {
        xb_g.detail = 0x100;
        xb_fatal(XB_E_PORT_INVALID);
    }
    xb_g.info = info;
    quiet = xb_drain_quiet(info->roundTripLatency);
    xb_drain_init(&st, XB_REG8((u32)XB_LIB_BASE + XB_LIB_RX_WIDX), xb_g.service_count);
    for (;;) {
        r = xb_drain_step(&st, XB_REG8((u32)XB_LIB_BASE + XB_LIB_RX_WIDX),
                          XB_REG8((u32)XB_LIB_BASE + XB_LIB_RX_RIDX),
                          xb_g.service_count, quiet,
                          xb_drain_budget(info->roundTripLatency), XB_DRAIN_POLLS);
        if (r == XB_DR_QUIET)
            return;              /* no byte for RTT + 2 ticks: the tail is in */
        if (r == XB_DR_BUDGET) {
            xb_g.drain_timeouts++;
            return;              /* best effort: proceed to the masked load */
        }
        if (r == XB_DR_NOTICK) {
            xb_g.detail = 1;     /* no ticks: VBL not serviced */
            xb_fatal(XB_E_DRAIN_TIMEOUT);
        }
    }
}

/* BUG-H both-clean handshake: after a barrier, keep exchanging until both
 * consoles report a clean library (not recovering, no new recovery / bad
 * packet since the previous exchange) for XB_CLEAN_RUN consecutive returned
 * pairs; only then may a console go silent (masked load, video, quit) or
 * resume lockstep. The exit is decided on the returned pair, so both consoles
 * leave at the same exchange. Bounded like a barrier: no-tick polls (FD1B
 * DETAIL 3) and the live-tick timeout (FD1B DETAIL 3). */
static void exchange_no_frame(struct xb_pkt *pkt)
{
    xb_exchange_checked(pkt);
    if (xb_g.m.kind == XB_K_FRAME || xb_g.s.kind == XB_K_FRAME)
        xb_fatal(XB_E_FLOW_DESYNC);       /* a gameplay frame here = desync */
}

static void clean_handshake(void)
{
    struct xb_pkt pkt;
    struct xb_clean cl;
    struct xb_notick nt;
    const struct xb_info *in = xb_g.info;
    u32 last_rec, last_bad, last_cb, rec, bad, cb, start = xb_g.live_vbl;

    if (!xb_g.active || xb_g.halted)    /* active => info valid (xb_service_start) */
        return;
    last_rec = in->errorRecoveriesCount;
    last_bad = in->badPacketCount;
    last_cb = xb_g.cb_bad;
    cl.run = 0;
    xb_notick_init(&nt, xb_g.service_count);
    for (;;) {
        if (xb_notick_step(&nt, xb_g.service_count, XB_BARRIER_NOTICK_POLLS) ||
            xb_g.live_vbl - start > XB_BARRIER_TIMEOUT_VBLS) {
            xb_g.detail = 3;
            xb_fatal(XB_E_BAR_TIMEOUT);
        }
        XB_PACE_WAIT(3);                /* before sampling: packet is fresh */
        in = xb_g.info;
        cb = xb_g.cb_bad;               /* error callbacks (rereview item 2) */
        rec = in->errorRecoveriesCount;
        bad = in->badPacketCount;
        /* pad_a = clean flag, pad_b = our queue depth (target, item 1; < 64K) */
        make_pkt(&pkt, (xb_local_clean(cb, last_cb, rec, last_rec, bad, last_bad) << 16) |
                       xb_g.queue, XB_K_CLEAN, XB_NULL);
        last_rec = rec;
        last_bad = bad;
        last_cb = cb;
        exchange_no_frame(&pkt);
        XB_PACE_STAMP();
        /* decided on the RETURNED pair (never the local view) */
        if (xb_clean_pair(&cl, xb_g.m.kind, xb_g.m.pad_a, xb_g.m.pad_b,
                          xb_g.s.kind, xb_g.s.pad_a, xb_g.s.pad_b))
            return;
    }
}

/* One keepalive exchange (BUG-H); the returned pair is "don't care" except
 * a gameplay frame, which would be a flow desync. */
static void keepalive_exchange(void)
{
    struct xb_pkt pkt;
    make_pkt(&pkt, 0, XB_K_KEEPALIVE, XB_NULL);
    exchange_no_frame(&pkt);
}

static void barrier_maybe_unmasked_ex(u32 kind, u32 hash, const u32 *check32,
                                      u32 flags, struct xb_pkt *adopt, u32 opts)
{
    u32 drain = opts & XB_OPT_DRAIN;
    u32 saved = xb_get_sr();
    if (xb_in_interrupt()) {
        xb_g.detail = 4;
        xb_fatal(XB_E_MASKED);
    }
    if ((saved & 0xF0u) == 0xF0u && P->load_unmask_level >= 14 &&
        (P->scu_mask_shadow == XB_NULL || !(*P->scu_mask_shadow & 0x2u))) {
        xb_g.detail = XB_PF_UNMASK_LEVEL; /* level rule re-checked per window */
        xb_fatal(XB_E_PORT_INVALID);
    }
    if ((saved & 0xF0u) == 0xF0u && P->load_unmask_level != 0 &&
        P->load_unmask_level <= 14)
        xb_set_sr((saved & ~0xF0UL) | ((u32)P->load_unmask_level << 4));
    if (opts & XB_OPT_KEEPALIVE)
        keepalive_exchange();
    else if (kind)
        xb_barrier_ex(kind, hash, check32, flags, adopt);
    if (opts & XB_OPT_CLEAN)
        clean_handshake();              /* BUG-H: both clean before silence */
    if (drain && (saved & 0xF0u) == 0xF0u && P->load_unmask_level != 0)
        drain_rx();                     /* the caller's load runs masked */
    xb_set_sr(saved);
}

static void barrier_maybe_unmasked(u32 hash, u32 kind)
{
    barrier_maybe_unmasked_ex(kind, hash, XB_NULL,
                              XB_BF_CMP_HASH | XB_BF_CMP_CHECK, XB_NULL, XB_OPT_CLEAN);
}

static void barrier_maybe_unmasked_drain(u32 hash, u32 kind)
{
    barrier_maybe_unmasked_ex(kind, hash, XB_NULL,
                              XB_BF_CMP_HASH | XB_BF_CMP_CHECK, XB_NULL,
                              XB_OPT_DRAIN | XB_OPT_CLEAN);
}

void xb_barrier_unmasked(u32 hash, u32 kind)
{
    barrier_maybe_unmasked(hash, kind);
}

u32 xb_load_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 name, hash, r;

    if (!xb_g.active || xb_g.halted)
        return P->orig_load(a0, a1, a2, a3);

    if (xb_g.phase == XB_PH_LONG_OP) {   /* a load inside a long op: report
                                            it here, not at long_op_end */
        xb_g.detail = 0x10D;
        xb_fatal(XB_E_SYNC_ARG);
    }
    name = pick_arg(P->load_name_arg, a0, a1, a2, a3);
    hash = xb_name_hash((const char *)name);
    xb_g.loads++;
    xb_g.load_arg = name;

    barrier_maybe_unmasked_drain(hash, XB_K_BAR_PRE);   /* BUG-E fix 1 */
    xb_g.phase = XB_PH_LOAD;
    r = P->orig_load(a0, a1, a2, a3);
    xb_vbl_reinstall();                 /* W16 re-hooks after every load */
    barrier_maybe_unmasked_drain(hash, XB_K_BAR_POST);  /* 3DD r8: masked tail after the load */
    xb_g.phase = XB_PH_FRAME;
    return r;
}

void xb_long_op_begin(u32 arg)
{
    u32 max_vbl = arg & ~XB_LO_BLOCKING; /* xb_long_op_begin_blocking flag */
    if (!xb_g.active || xb_g.halted)
        return;
    if (max_vbl == 0 || max_vbl > XB_LONG_OP_CAP_VBLS || xb_g.phase == XB_PH_LONG_OP) {
        xb_g.detail = arg;
        xb_fatal(XB_E_SYNC_ARG);
    }
    xb_g.phase = XB_PH_BAR_PRE;         /* barrier timeout, not stall_vbls */
    barrier_maybe_unmasked(arg, XB_K_LONG_BEGIN);   /* both agree on bound + kind */
    xb_g.ka_seen = 0;
    xb_g.lo_blocking = arg >> 31;       /* 1 = blocking: no keepalives */
    xb_g.long_limit = max_vbl;
    xb_g.stall = 0;
    xb_g.phase = XB_PH_LONG_OP;
}

void xb_long_op_end(void)
{
    u32 max_vbl = xb_g.long_limit;
    if (!xb_g.active || xb_g.halted)
        return;
    if (xb_g.phase != XB_PH_LONG_OP) {
        xb_g.detail = 0;
        xb_fatal(XB_E_SYNC_ARG);
    }
    xb_g.phase = XB_PH_BAR_POST;        /* barrier timeout rules apply */
    xb_g.ka_seen = 0;                   /* lo_blocking: reset by the next begin */
    barrier_maybe_unmasked(max_vbl, XB_K_LONG_END);
    xb_g.long_limit = 0;
    xb_g.phase = XB_PH_FRAME;
}

void xb_keepalive(void)
{
    if (!xb_g.active || xb_g.halted || xb_g.phase != XB_PH_LONG_OP || xb_g.lo_blocking)
        return;
    barrier_maybe_unmasked_ex(0, 0, XB_NULL, 0, XB_NULL, XB_OPT_KEEPALIVE);
    xb_g.ka_limit = xb_ka_limit(xb_g.info->roundTripLatency);  /* active => info */
    xb_g.ka_seen = 1;
}
