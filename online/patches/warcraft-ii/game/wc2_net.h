/*
 * wc2_net.h -- WarCraft II the network NET_DRIVER: pure logic (Task 2).
 *
 * Compiled twice from this one source: for the SH-2 by wc2_net.c (the
 * vtable shims) and natively by host_test/net_test.c (pinned gcc:14). No
 * hardware access, no libc; freestanding rules of glue/DESIGN.md (no '/',
 * '%', variable shifts or struct copies; byte loops go through volatile
 * pointers so GCC cannot turn them into memcpy/memset calls).
 *
 * Contract served (docs/wc2/psx-net-spec.md §1.1-1.9, read this session):
 * eight slots init, close, flush, get_local_addr, get_broadcast_addr, read,
 * write, query. read never blocks and returns one whole NET_MSG (8..208 B,
 * length = first byte bMsgLen, §3.1); write copies bMsgLen bytes before it
 * returns and never drops (no retransmit below net.c, §1.9 item 5).
 *
 * TRANSPORT RULING (Task 2): game messages travel INSIDE the glue's lockstep
 * packets, as a continuous byte stream cut into fixed 8-byte slices, one
 * slice per XBExchangeGameData call. Each 12-B glue packet (lockstep.h) is
 *   tag   = glue step (checked by xb_exchange_checked, not ours to use)
 *   pad_a, pad_b, check = 8 stream bytes, big-endian, in that order
 *   kind  = WC2_K_NET (data) or WC2_K_HOLD (leaving the stream, no data)
 *   info  = xb_g.bar_ord (so any glue barrier that meets an in-flight slice
 *           classifies it as a benign tail, exactly as it does its own)
 * The stream is the concatenation of whole NET_MSGs; bMsgLen (never 0, valid
 * 8..208 per validate_msg, spec §3.1) delimits them, and 0x00 bytes at a
 * message boundary are padding. No per-slice length is needed, so all 8 free
 * bytes carry payload. The library delivers packets intact and in order or
 * fails with an XBErr (the library manual via glue/lockstep.c header), so the stream
 * needs no CRC of its own; framing errors are still detected and halt.
 *
 * Leaving the stream (before any glue barrier: END/Quit, load barriers,
 * port syncs): exchanges inside the stream are not tied to game frames, so
 * the two consoles reach a barrier after DIFFERENT exchange counts. A
 * console that leaves first drains its TX, then sends WC2_K_HOLD; it exits
 * at the first RETURNED pair in which both packets are HOLD. Both consoles
 * see the same pair at the same index (the library manual), so both exit after the
 * same number of exchanges, and the q packets still in flight are HOLD on
 * both sides -- the glue barrier skips them as tails (session_logic.h
 * xb_barrier_pair, port kinds are barrier-class per lockstep.c).
 *
 * Foreign-exchange guard (review I-2): a glue barrier, port sync or xb_frame
 * that runs while the stream is live would consume stream slices (our kinds
 * are barrier-class, so the core skips them as tails) and lose data
 * silently. The shim records xb_g.step after each of its own exchanges; if
 * the step has moved when it exchanges again, someone else exchanged in
 * between -> WC2_NF_FOREIGN (halts). Obligation for Task 3: every H4
 * (xb_frame / slSynch) and H9 (xb_load_hook) path that can run while the
 * stream is live must be wrapped by wc2_net_leave() / wc2_net_enter(), or
 * not installed at all.
 *
 * Accepted deviation from psx-net-spec §1.4 "no driver function may block"
 * (coordinator, Task 2 review): pfnRead pumps the stream, at most one
 * XBExchangeGameData per WC2_NET_PUMP_VBLS after the previous call returned
 * (wc2_net.c), and that call can wait inside the library for
 * the peer. The wait is bounded by the glue (stall watchdog XB_PORT.stall_vbls
 * in FRAME phase, vblank.c; library resend timeout -> XBErr -> halt,
 * lockstep.c). It is needed because the game's first-turn spin
 * (while (!packet_process())) has no frame hook. A call before the spacing
 * has elapsed returns at once, so exchanges per frame never multiply.
 */
#ifndef WC2_NET_H
#define WC2_NET_H

#include "xb_types.h"

#define WC2_NET_MSG_MIN   8u     /* MSG_HDR_SIZE (spec §3.1) */
#define WC2_NET_MSG_MAX   208u   /* sizeof(NET_MSG) = 0xD0 (spec §3.1) */
#define WC2_NET_ADDR_LEN  16u    /* NET_ADDRESS (spec §1.1) */
#define WC2_NET_SLICE     8u     /* stream bytes per exchange */
#define WC2_NET_TXQ       16384u /* power of two; > 26 x 208 queued + 32 x 208 resends */
#define WC2_NET_RXQ       16384u /* power of two; >= the TX worst case (review m-5) */

/* Packet kinds, in the port-registered range 0x60..0x6F (lockstep.h). */
#define WC2_K_NET   0x60u
#define WC2_K_HOLD  0x61u

/* Query codes (spec §1.2) */
#define WC2_Q_MAX_PLAYERS   0u
#define WC2_Q_CAN_MULTICAST 1u
#define WC2_Q_PACKET_SPEED  2u
#define WC2_Q_AUTOJOIN      3u
#define WC2_Q_AUTOCREATE    4u

/* pfnInit result when the network session is not up (any non-zero is an
 * error, spec §1.5; 999 = errMODEM_ERROR, P/NET/MODEM.C:49). */
#define WC2_NET_ERR_NOLINK  999

/* Roles, as xb_g.role: 1 = DIAL (master, host), 0 = WAIT (answerer). */
#define WC2_ROLE_WAIT 0u
#define WC2_ROLE_DIAL 1u

/* Fault reasons (0 = ok). The shim halts on any of them: never a drop,
 * never a silent misframe. */
#define WC2_NF_BADLEN  1u   /* write: bMsgLen outside 8..208 */
#define WC2_NF_TXFULL  2u   /* write: TX ring cannot hold the message */
#define WC2_NF_RXFULL  3u   /* a received message does not fit the RX ring */
#define WC2_NF_FRAMING 4u   /* boundary byte not 0 / 8..208, or HOLD with data */
#define WC2_NF_GAP     5u   /* stream interrupted in the middle of a message */
#define WC2_NF_LEAVE   6u   /* leave did not complete within its bound */
#define WC2_NF_FLOW    7u   /* returned kinds disagree (shim: XB_E_FLOW_DESYNC) */
#define WC2_NF_FOREIGN 8u   /* a barrier / sync / xb_frame exchanged while the
                               stream was live (review I-2) */

/* Stream states */
#define WC2_NS_OFF     0u   /* not set up */
#define WC2_NS_STREAM  1u
#define WC2_NS_LEAVING 2u
#define WC2_NS_LEFT    3u

/* Returned-pair classes */
#define WC2_PC_STREAM 0u
#define WC2_PC_SKIP   1u
#define WC2_PC_FLOW   2u

struct wc2_net {
    u32 state;
    u32 role;
    u32 holding;            /* LEAVING with TX drained: we now send HOLD */
    u32 pkt_speed;          /* queryPACKET_SPEED answer (gGameInfo index) */
    u32 tx_rd, tx_wr;       /* free-running; index & (TXQ - 1) */
    u32 rx_rd, rx_wr;       /* free-running; index & (RXQ - 1) */
    u32 cur_len, cur_got;   /* deframer: message being assembled */
    u32 cur_drop;           /* flush hit mid-message: drop it when complete */
    u32 last_tag, tag_valid;
    u32 own_step, step_valid; /* xb_g.step after our last exchange (I-2) */
    u32 tx_msgs, rx_msgs, rx_dropped, slices_out, slices_in, data_out;
    u32 tx_peak;            /* largest TX backlog seen, bytes */
    u8  cur[WC2_NET_MSG_MAX];
    u8  tx[WC2_NET_TXQ];
    u8  rx[WC2_NET_RXQ];
};

static inline void wc2_net_setup(struct wc2_net *n, u32 role)
{
    xb_zero(n, sizeof *n);
    n->role = role ? WC2_ROLE_DIAL : WC2_ROLE_WAIT;
    n->state = WC2_NS_STREAM;
}

/* ---- addresses (spec §1.6 SERIAL_get_local_addr, §1.9 items 2-3) ---- */

/* 16 bytes: 'W','C','2','X', then byte 4 = 1 on the answerer (WAIT), as the
 * PSX serial driver sets it; the rest 0. Differs per role and from the
 * broadcast address. */
static inline void wc2_net_addr(u32 role, u8 *out)
{
    volatile u8 *o = out;
    u32 i;
    for (i = 0; i < WC2_NET_ADDR_LEN; i++)
        o[i] = 0;
    o[0] = 'W'; o[1] = 'C'; o[2] = '2'; o[3] = 'X';
    o[4] = (u8)(role == WC2_ROLE_WAIT ? 1u : 0u);
}

static inline void wc2_net_local_addr(const struct wc2_net *n, u8 *out)
{
    wc2_net_addr(n->role, out);
}

/* the other console's local address (for net_add_player of the peer) */
static inline void wc2_net_peer_addr(const struct wc2_net *n, u8 *out)
{
    wc2_net_addr(n->role == WC2_ROLE_DIAL ? WC2_ROLE_WAIT : WC2_ROLE_DIAL, out);
}

static inline void wc2_net_broadcast_addr(u8 *out)
{
    volatile u8 *o = out;
    u32 i;
    for (i = 0; i < WC2_NET_ADDR_LEN; i++)
        o[i] = 0xFF;
}

/* ---- query (spec §1.2, §1.9 item 6) ---- */
static inline s32 wc2_net_query(const struct wc2_net *n, u32 q)
{
    switch (q) {
    case WC2_Q_MAX_PLAYERS:   return 2;
    case WC2_Q_CAN_MULTICAST: return 1;
    case WC2_Q_PACKET_SPEED:  return (s32)n->pkt_speed;
    case WC2_Q_AUTOJOIN:      return n->role == WC2_ROLE_WAIT;
    case WC2_Q_AUTOCREATE:    return n->role == WC2_ROLE_DIAL;
    default:                  return 0;
    }
}

/* ---- write: queue one whole message (never drops) ---- */
static inline u32 wc2_net_write(struct wc2_net *n, const u8 *msg)
{
    const volatile u8 *m = msg;
    u32 len = m[0], i, used;
    if (len < WC2_NET_MSG_MIN || len > WC2_NET_MSG_MAX)
        return WC2_NF_BADLEN;
    used = n->tx_wr - n->tx_rd;
    if (WC2_NET_TXQ - used < len)
        return WC2_NF_TXFULL;
    for (i = 0; i < len; i++)
        n->tx[(n->tx_wr + i) & (WC2_NET_TXQ - 1u)] = m[i];
    n->tx_wr += len;
    n->tx_msgs++;
    if (used + len > n->tx_peak)
        n->tx_peak = used + len;
    return 0;
}

/* ---- read: one whole message or nothing (never blocks) ---- */
static inline u32 wc2_net_read(struct wc2_net *n, u8 *out)
{
    volatile u8 *o = out;
    u32 len, i;
    if (n->rx_rd == n->rx_wr)
        return 0;
    len = n->rx[n->rx_rd & (WC2_NET_RXQ - 1u)];
    for (i = 0; i < len; i++)
        o[i] = n->rx[(n->rx_rd + i) & (WC2_NET_RXQ - 1u)];
    n->rx_rd += len;
    return 1;
}

/* ---- flush: drop received messages; keep the framing ---- */
/* The byte stream is continuous across flushes, so a message being
 * assembled is completed and then discarded rather than abandoned. */
static inline void wc2_net_flush(struct wc2_net *n)
{
    n->rx_rd = n->rx_wr;
    if (n->cur_len)
        n->cur_drop = 1;
}

/* ---- outgoing slice ---- */
static inline u32 wc2_net_out_kind(struct wc2_net *n)
{
    if (n->state == WC2_NS_LEAVING && n->tx_rd == n->tx_wr)
        n->holding = 1;
    return n->holding ? WC2_K_HOLD : WC2_K_NET;
}

/* Fill 8 stream bytes; 0x00 padding once TX is empty (TX only ever holds
 * whole messages, so padding always falls on a boundary). HOLD: all 0. */
static inline u32 wc2_net_slice_out(struct wc2_net *n, u8 *out)
{
    volatile u8 *o = out;
    u32 i, k = 0;
    if (!n->holding)
        while (k < WC2_NET_SLICE && n->tx_rd != n->tx_wr) {
            o[k] = n->tx[n->tx_rd & (WC2_NET_TXQ - 1u)];
            n->tx_rd++;
            k++;
        }
    for (i = k; i < WC2_NET_SLICE; i++)
        o[i] = 0;
    n->slices_out++;
    n->data_out += k;
    return k;
}

/* ---- incoming bytes ---- */
static inline u32 wc2_net_rx_byte(struct wc2_net *n, u32 b)
{
    u32 len, i;
    b &= 0xFFu;
    if (n->cur_len == 0) {
        if (b == 0)
            return 0;                         /* padding between messages */
        if (b < WC2_NET_MSG_MIN || b > WC2_NET_MSG_MAX)
            return WC2_NF_FRAMING;
        n->cur_len = b;
        n->cur_got = 0;
    }
    n->cur[n->cur_got] = (u8)b;
    n->cur_got++;
    if (n->cur_got < n->cur_len)
        return 0;
    len = n->cur_len;
    n->cur_len = 0;
    n->cur_got = 0;
    if (n->cur_drop) {
        n->cur_drop = 0;
        n->rx_dropped++;
        return 0;
    }
    if (WC2_NET_RXQ - (n->rx_wr - n->rx_rd) < len)
        return WC2_NF_RXFULL;
    for (i = 0; i < len; i++)
        n->rx[(n->rx_wr + i) & (WC2_NET_RXQ - 1u)] = n->cur[i];
    n->rx_wr += len;
    n->rx_msgs++;
    return 0;
}

/* ---- returned pair ---- */
/* Both packets ours (NET/HOLD, info = the current barrier ordinal): stream.
 * Both the same glue/port barrier kind with info = ordinal: the tail of the
 * last barrier (same rule as xb_frame), skipped. Anything else: the
 * consoles are not in the same phase -> flow desync. */
static inline u32 wc2_net_classify(u32 mk, u32 sk, u32 mi, u32 si, u32 ord,
                                   u32 mk_is_barrier)
{
    u32 m_ours = (mk == WC2_K_NET || mk == WC2_K_HOLD);
    u32 s_ours = (sk == WC2_K_NET || sk == WC2_K_HOLD);
    ord &= 0xFFu;
    if (m_ours && s_ours)
        return (mi == ord && si == ord) ? WC2_PC_STREAM : WC2_PC_FLOW;
    if (!m_ours && !s_ours && mk_is_barrier && mk == sk && mi == si && mi == ord)
        return WC2_PC_SKIP;
    return WC2_PC_FLOW;
}

/* Process one returned pair (never a prefill pair: the shim skips those).
 * ptag / pkind / pb = the PEER's packet tag, kind and 8 stream bytes. */
static inline u32 wc2_net_pair(struct wc2_net *n, u32 mk, u32 sk, u32 mi, u32 si,
                               u32 ord, u32 mk_is_barrier,
                               u32 ptag, u32 pkind, const u8 *pb)
{
    const volatile u8 *b = pb;
    u32 c = wc2_net_classify(mk, sk, mi, si, ord, mk_is_barrier), i, r;
    if (c == WC2_PC_FLOW)
        return WC2_NF_FLOW;
    if (c == WC2_PC_SKIP) {
        if (n->cur_len)
            return WC2_NF_GAP;
        n->tag_valid = 0;
        return 0;
    }
    ptag &= 0xFFFFu;
    if (n->tag_valid && ((ptag - n->last_tag) & 0xFFFFu) != 1u && n->cur_len)
        return WC2_NF_GAP;
    n->last_tag = ptag;
    n->tag_valid = 1;
    if (pkind == WC2_K_HOLD) {
        for (i = 0; i < WC2_NET_SLICE; i++)
            if (b[i])
                return WC2_NF_FRAMING;
    } else {
        for (i = 0; i < WC2_NET_SLICE; i++) {
            r = wc2_net_rx_byte(n, b[i]);
            if (r)
                return r;
        }
    }
    n->slices_in++;
    if (mk == WC2_K_HOLD && sk == WC2_K_HOLD && n->state == WC2_NS_LEAVING)
        n->state = WC2_NS_LEFT;
    return 0;
}

/* ---- leave / enter ---- */
static inline void wc2_net_leave_begin(struct wc2_net *n)
{
    if (n->state == WC2_NS_STREAM)
        n->state = WC2_NS_LEAVING;
}

/* A match's stream is (re)built from scratch when it is not set up yet (OFF,
 * match 1) or was left at the end of the previous match (LEFT, rematch: Task 4b
 * review I1). Never while STREAM / LEAVING (that would drop live data). */
static inline u32 wc2_net_startable(u32 state)
{
    return state == WC2_NS_OFF || state == WC2_NS_LEFT;
}

/* Re-enter at a point both consoles reach after the same number of
 * exchanges (right after a leave, or after a glue barrier). */
static inline void wc2_net_reenter(struct wc2_net *n)
{
    n->state = WC2_NS_STREAM;
    n->holding = 0;
    n->tag_valid = 0;
}

/* ---- foreign-exchange guard (I-2) ---- */
/* Before our exchange: the glue step must still be the one we left it at. */
static inline u32 wc2_net_guard(const struct wc2_net *n, u32 step)
{
    if (n->step_valid && step != n->own_step)
        return WC2_NF_FOREIGN;
    return 0;
}

/* After our exchange, at begin and at enter: remember the step. */
static inline void wc2_net_mark(struct wc2_net *n, u32 step)
{
    n->own_step = step;
    n->step_valid = 1;
}

static inline u32 wc2_net_tx_backlog(const struct wc2_net *n)
{
    return n->tx_wr - n->tx_rd;
}

/* ---- observer table (Task 5b, integration-rehearsal F3) ----
 * One pointer, installed by the port (port.c), NULL = Task 3 behaviour: every
 * member is optional and the shim calls each one only where named below, so
 * 5b (exit carrier), 6b (purge read) and 7b (desync monitor) fill members in
 * port.c and never edit wc2_net.c again. The shim stays free of any port
 * symbol (tests/test_wc2_net.py ALLOWED_UNDEF). Order inside exchange_one:
 * out_kind -> (out_data) -> exchange -> prefill skip -> on_pair -> wc2_net_pair
 * -> on_peer; drv_read: pump -> read -> wc2_net_read -> after_read;
 * drv_write: wc2_net_write -> on_write. */
struct xb_pkt;
struct wc2_net_obs {
    u32  (*out_kind)(u32 kind);      /* wrap the outgoing kind (5b: EXIT replaces NET/HOLD) */
    u32  (*out_data)(void);          /* data32 (pad_a << 16 | pad_b) of an outgoing kind that
                                        is not NET/HOLD; no stream slice is taken then, so no
                                        TX byte is lost; check = 0 */
    u32  (*on_pair)(const struct xb_pkt *m, const struct xb_pkt *s, u32 ord, u32 step);
                                     /* every returned pair (never a prefill copy), before
                                        wc2_net_pair: 0 = classify it as usual; nonzero = the
                                        observer consumed it (5b: exit verdict / drain) */
    void (*on_peer)(const struct xb_pkt *peer);  /* after each stream pair wc2_net_pair
                                        accepted (7b: desync monitor) */
    void (*read)(void);              /* drv_read, before wc2_net_read (6b: purge) */
    void (*after_read)(s32 r);       /* drv_read, after wc2_net_read (5b: exit poll) */
    void (*on_write)(const u8 *msg); /* drv_write, after wc2_net_write (7b) */
};
extern const struct wc2_net_obs *wc2_net_obs;

#endif
