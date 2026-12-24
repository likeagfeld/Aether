/*
 * drain_logic.h -- pure decision logic of the BUG-E drain and of the glue's
 * "no tick" foreground watchdogs, kept free of hardware access so it can be
 * compiled and tested on the host (glue/host_test/drain_test.c).
 *
 * Ticks = XBVBLTask calls (xb_g.service_count). A "poll" is one iteration of
 * the caller's loop. Both watchdogs count polls only while ticks do NOT
 * advance and reset on every tick (bugE-review items 6/7), so a bound in
 * polls means "no tick for N polls" -- never "N polls in total".
 */
#ifndef XB_DRAIN_LOGIC_H
#define XB_DRAIN_LOGIC_H

#include "xb_types.h"

/* ---- no-tick watchdog ---------------------------------------------- */
struct xb_notick { u32 last; u32 polls; };

static inline void xb_notick_init(struct xb_notick *w, u32 ticks)
{
    w->last = ticks;
    w->polls = 0;
}

/* 1 = no tick for max_polls consecutive polls */
static inline u32 xb_notick_step(struct xb_notick *w, u32 ticks, u32 max_polls)
{
    if (ticks != w->last) {
        w->last = ticks;
        w->polls = 0;
        return 0;
    }
    return ++w->polls >= max_polls;
}

/* ---- drain ----------------------------------------------------------- */
/* Quiet period: no byte for RTT + 2 ticks (BUG-E fix 1). */
static inline u32 xb_drain_quiet(u32 rtt)
{
    return rtt + 2u;
}

/* Give-up budget (BUG-G F1): the tail we wait for is `queue` packets that
 * arrive within a few round trips; a line still busy after 8 x (RTT + 2)
 * ticks means the peer is in library recovery, resending -- and its resend
 * requests are answered only by our next library call, so stop draining
 * (best effort) instead of waiting 7200 ticks. */
static inline u32 xb_drain_budget(u32 rtt)
{
    return 8u * (xb_drain_quiet(rtt));
}
#define XB_DR_CONTINUE 0
#define XB_DR_QUIET    1   /* no byte for `quiet` ticks: in-flight tail absorbed */
#define XB_DR_BUDGET   2   /* tick budget spent while ticks flowed: give up the
                              drain (best effort) and let the load proceed;
                              the post-load barrier + library resend recover */
#define XB_DR_NOTICK   3   /* no tick for max_polls polls: VBL not serviced */

struct xb_drain_st {
    u32 idx;               /* last seen rx ring write index */
    u32 mark;              /* tick of the last arrival */
    u32 start;             /* tick when the drain began */
    struct xb_notick nt;
};

static inline void xb_drain_init(struct xb_drain_st *s, u32 widx, u32 ticks)
{
    s->idx = widx;
    s->mark = ticks;
    s->start = ticks;
    xb_notick_init(&s->nt, ticks);
}

/* widx / ridx: the library's rx ring write / read index (8-bit ring). A full
 * ring (write + 1 == read) freezes the write index without the line being
 * quiet, so it never counts as quiet. */
static inline u32 xb_drain_step(struct xb_drain_st *s, u32 widx, u32 ridx,
                                u32 ticks, u32 quiet, u32 budget, u32 max_polls)
{
    u32 full = ((widx + 1u) & 0xFFu) == (ridx & 0xFFu);
    if (xb_notick_step(&s->nt, ticks, max_polls))
        return XB_DR_NOTICK;
    if (widx != s->idx || full) {
        s->idx = widx;
        s->mark = ticks;
    } else if (ticks - s->mark >= quiet) {
        return XB_DR_QUIET;
    }
    if (ticks - s->start >= budget)
        return XB_DR_BUDGET;
    return XB_DR_CONTINUE;
}

#endif
