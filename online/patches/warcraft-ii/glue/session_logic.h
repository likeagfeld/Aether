/*
 * session_logic.h -- pure decision logic for BUG-H (both-clean entry into a
 * silent phase, keepalives during long operations); host-tested in
 * glue/host_test/drain_test.c.
 *
 * Background (W16 control, build/sim/w16_14400 + 3dd_val/val3, BUG-H): at a
 * 14,400 DTE with a 16-B FIFO polled once per VBL, bursts lose bytes on W16
 * too, but W16 never stops exchanging, so the library's resend always has a
 * live peer. A console that goes silent (masked load, video) while the
 * other's library is still recovering a bad packet strands that peer (-426).
 */
#ifndef XB_SESSION_LOGIC_H
#define XB_SESSION_LOGIC_H

#include "xb_types.h"

/* Packet kinds used by the pure logic (static-asserted against lockstep.h). */
#define XB_SL_FRAME     0x46u
#define XB_SL_LONG_END  0x4Du
#define XB_SL_KEEPALIVE 0x41u
#define XB_SL_CLEAN     0x4Bu

/* K: clean pairs required beyond the queue depth (bugH-review item 1). */
#define XB_CLEAN_RUN 2u

/* Error-callback codes that are ordinary waits, not errors: XBNoData (-602)
 * and XBRemoteDataInTransit (-607) ("does not warrant a message", the library manual).
 * The callback is invoked from lib+0xB74 on every status CHANGE, inside API
 * calls only (callers lib+0xCC0, 0x12E6, 0x15A4, 0x1618, 0x16A6, 0x16CA;
 * XBVBLTask's call tree -- LED lib+0x680, pump lib+0x4AC -> 0x8B0 -> 0x65A --
 * never reaches it, so it never fires in VBL context). The status word itself
 * (lib+0x23C) is useless here: XBExchangeGameData's only zero return
 * (lib+0x1618) writes 0 there and the glue halts on any other return
 * (bugH-rereview-1 item 2), so it is 0 after every surviving exchange. */
static inline u32 xb_cb_code_clean(s32 err)
{
    return err == 0 || err == -602 || err == -607;
}

/* Local "clean" for the next packet: during the previous library call no
 * error callback fired (cb_bad: callbacks with a code that is not
 * xb_cb_code_clean, counted by the glue's callback) and XBInfo's
 * errorRecoveries / badPacket counters did not move. */
static inline u32 xb_local_clean(u32 cb, u32 last_cb, u32 recov, u32 last_recov,
                                 u32 bad, u32 last_bad)
{
    return cb == last_cb && recov == last_recov && bad == last_bad;
}

/* Run length: max queue depth + XB_CLEAN_RUN (ruling, item 1). Both consoles
 * derive it from the returned pair (each packet carries its sender's queue
 * depth), so both get the same value. NOTE (bugH-rereview-1 N1): a longer
 * run demands more clean history; it does NOT certify the last q calls. A
 * recovery that starts inside one of a console's final q handshake calls can
 * still let the peer exit and go silent. The handshake reduces the stranding
 * window, it does not close it; correctness relies on every silent phase
 * staying well inside the library's -426 resend timeout (XB_SILENT_MAX_VBLS,
 * lockstep.h). */
static inline u32 xb_clean_target(u32 q_m, u32 q_s)
{
    return (q_m > q_s ? q_m : q_s) + XB_CLEAN_RUN;
}

struct xb_clean { u32 run; };

/* m_ok / s_ok: the returned master / slave packet says "clean". Returns 1
 * when both were clean for XB_CLEAN_RUN consecutive returned pairs. Both
 * consoles see the same pairs, so both decide at the same exchange. */
static inline u32 xb_clean_step(struct xb_clean *c, u32 m_ok, u32 s_ok, u32 k)
{
    if (m_ok && s_ok) {
        if (++c->run >= k)
            return 1;
    } else {
        c->run = 0;
    }
    return 0;
}

/* One returned pair of the clean handshake: pad_a = sender's clean flag,
 * pad_b = sender's queue depth. Decided on the RETURNED pair only (never on
 * the local view), so both consoles exit at the same exchange. */
static inline u32 xb_clean_pair(struct xb_clean *c, u32 mk, u32 m_ok, u32 m_q,
                                u32 sk, u32 s_ok, u32 s_q)
{
    return xb_clean_step(c, mk == XB_SL_CLEAN && m_ok, sk == XB_SL_CLEAN && s_ok,
                         xb_clean_target(m_q, s_q));
}

/* Keepalive liveness bound during a long operation: one library resend takes
 * "a second or so" (the library manual, XBBadPacket) -> 120 ticks, plus the drain-style
 * tail allowance 8 x (RTT + 2). Never above the long operation's own bound
 * (R27: only lowers a timeout). */
static inline u32 xb_ka_limit(u32 rtt)
{
    return 8u * (rtt + 2u) + 120u;
}

static inline u32 xb_longop_limit(u32 ka_seen, u32 ka_limit, u32 long_limit)
{
    return (ka_seen && ka_limit < long_limit) ? ka_limit : long_limit;
}

/* Barrier pair classification (shared by barrier.c and the host model). */
#define XB_BP_EXIT  0u   /* both sent this barrier: done */
#define XB_BP_SKIP  1u   /* tail of the previous barrier, or a keepalive
                            meeting a long-op end barrier */
#define XB_BP_FRAME 2u   /* in-flight gameplay frames */
#define XB_BP_ORD   3u   /* same barrier kind, other ordinal: load desync */
#define XB_BP_FLOW  4u   /* kinds disagree: flow desync */

static inline u32 xb_barrier_pair(u32 mk, u32 sk, u32 mi, u32 si, u32 kind,
                                  u32 ord, u32 prev_ord, u32 mk_is_barrier)
{
    if (mk == kind && sk == kind && mi == ord && si == ord)
        return XB_BP_EXIT;
    if (mk == XB_SL_FRAME && sk == XB_SL_FRAME)
        return XB_BP_FRAME;
    if (kind == XB_SL_LONG_END && (mk == XB_SL_KEEPALIVE || sk == XB_SL_KEEPALIVE))
        return XB_BP_SKIP;               /* only at a long-op end (item 5) */
    if (mk_is_barrier && mk == sk && mi == si && mi == prev_ord)
        return XB_BP_SKIP;
    if (mk == kind && sk == kind)
        return XB_BP_ORD;
    return XB_BP_FLOW;
}

/* While keepalives are flowing in a long operation, library recovery does
 * NOT suspend the watchdog: a dead peer must reach the halter promptly. */
static inline u32 xb_recovery_suspends(u32 recovering, u32 in_long_op, u32 ka_seen)
{
    return recovering && !(in_long_op && ka_seen);
}

/* D3 (3DD val8 emulator, e8-end): the ending quit was entered inside the
 * game's masked load path. The END barrier ran at the port's
 * load_unmask_level, but XBCloseSession / the hangup then ran at SR.I = 15:
 * they wait for the library tick (XBVBLTask, V-Blank-IN = SCU level F), so
 * both consoles hung on a black screen with no watchdog able to fire.
 * The SR.I level the quit's library calls run at: the caller's own level if
 * it is not masked; else the port's load_unmask_level (1..14, the window
 * every masked barrier already uses -- barrier_maybe_unmasked validated it
 * for the END barrier just before); else XB_QL_HALT (D6000004 DETAIL 5). */
#define XB_QL_HALT 0xFFu
static inline u32 xb_quit_level(u32 sr_level, u32 unmask_level)
{
    if (sr_level < 15u)
        return sr_level;
    if (unmask_level >= 1u && unmask_level <= 14u)
        return unmask_level;
    return XB_QL_HALT;
}


/* ---- XBOpenSession retry on -426 (boot gap between the consoles) ----
 * Measured (build/sim/ker_val4/skew/README.md): XBOpenSession returns -426
 * (XBTimeout) 1,920 frames after it starts if the peer has not opened yet,
 * so a boot gap above ~32 s halted both consoles at open. the library manual: "A new
 * session can then be opened with XBOpenSession" / "If a session is
 * currently open, it is first closed ... before the new session is opened".
 * Retry while the result is -426, bounded by XB_OPEN_RETRY_VBLS of the VBL
 * counter (2 min, the HELLO / recovery bound) AND by XB_OPEN_RETRY_CALLS
 * calls (so a stopped VBL counter cannot turn it into a hang). Any other
 * result ends the loop at once (glue/lockstep.c xb_session_start). */
#define XB_SL_TIMEOUT       (-426)
#define XB_OPEN_RETRY_VBLS  7200u
#define XB_OPEN_RETRY_CALLS 16u     /* 7200 / 1920 = 3.75 -> 4-5 calls normally */

/* 1 = call XBOpenSession again: it returned -426 and neither bound is
 * reached (elapsed = VBLs since the first call, tries = calls made). */
static inline u32 xb_open_again(s32 err, u32 elapsed, u32 tries)
{
    return err == XB_SL_TIMEOUT && elapsed < XB_OPEN_RETRY_VBLS && tries < XB_OPEN_RETRY_CALLS;
}

#endif
