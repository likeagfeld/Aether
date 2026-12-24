/*
 * lockstep.h -- per-frame lockstep exchange, session bring-up and Quit.
 *
 * Packet: 12 bytes per side (R23: payload + 2 CRC bytes must fit the 16-B
 * UART FIFO -- unverified, from the transport notes; the 12-B size is
 * what W16 ships, findings-03 App. D). Big-endian (SH-2 native). The library
 * copies it verbatim into a 16-B queue slot (findings-03 App. D "Size limit").
 *
 *   off size FRAME packet                      BARRIER / HELLO / END packet
 *   +0  u16  tag  = low 16 bits of exchange step (same)
 *   +2  u16  pad_a = port-1 buttons, active-high  hash bits 31..16
 *   +4  u16  pad_b = port-2 buttons, active-high  hash bits 15..0
 *   +6  u8   kind  = XB_K_FRAME                   XB_K_BAR_PRE/POST/HELLO/END
 *   +7  u8   info  = bit0 A present, bit1 B present   barrier ordinal (low 8)
 *   +8  u32  check = port check_word()            (same)
 *
 * Pad words carry whatever the PORT chose (T10.2c): the glue's sampler
 * produces ~data & button_mask from the record the port points it at, so
 * with SGL PerDigital records and button_mask 0xFFF8 they are SGL PER_DGT
 * bits (bit 15 KR .. bit 3 TL, SL_DEF.H l.1250-1258), and with a port's
 * synthetic records they are that game's own pad word (3DD: its 13-bit
 * word, button_mask 0x1FFF). The glue never interprets the bits; only
 * equality between the two consoles' copies matters (both consoles write
 * the same exchanged word into the game). A missing pad sends 0, present=0.
 */
#ifndef XB_LOCKSTEP_H
#define XB_LOCKSTEP_H

#include "xb_types.h"
#include "net_api.h"
#include "port.h"

#define XB_PKT_SIZE 12

struct xb_pkt {
    u16 tag;
    u16 pad_a;
    u16 pad_b;
    u8  kind;
    u8  info;
    u32 check;
};
_Static_assert(sizeof(struct xb_pkt) == XB_PKT_SIZE, "R23: 12-byte lockstep packet");

/* Packet kinds. Everything except XB_K_FRAME is a barrier-class kind: its
 * in-flight tails are skipped by barriers and hold the pads in frames.
 * Glue kinds live in 0x40..0x5F (table xb_bar_kinds in lockstep.c);
 * 0x60..0x6F is the registered range for port-defined kinds (xb_port_sync). */
#define XB_K_FRAME    0x46  /* 'F' */
#define XB_K_BAR_PRE  0x42  /* 'B' load barrier before the load */
#define XB_K_BAR_POST 0x43  /* 'C' load barrier after the load */
#define XB_K_HELLO    0x48  /* 'H' bring-up barrier, hash = build_id */
#define XB_K_END      0x45  /* 'E' Quit barrier */
#define XB_K_OPTS     0x4F  /* 'O' xb_sync_block chunk (DIAL data adopted) */
#define XB_K_SEED     0x53  /* 'S' bring-up check-word barrier after the sync */
#define XB_K_LONG_BEGIN 0x4C /* 'L' xb_long_op_begin barrier, hash = max_vbl */
#define XB_K_LONG_END   0x4D /* 'M' xb_long_op_end barrier, hash = max_vbl */
#define XB_K_CLEAN      0x4B /* 'K' both-clean handshake, pad_a = local clean */
#define XB_K_KEEPALIVE  0x41 /* 'A' xb_keepalive during a long operation */
#define XB_K_PORT_FIRST 0x60
#define XB_K_PORT_LAST  0x6F

#define XB_INFO_A_PRESENT 0x01
#define XB_INFO_B_PRESENT 0x02

/* Glue phases (halter PHASE field). */
#define XB_PH_IDLE      0
#define XB_PH_BOOT      1
#define XB_PH_INIT      2
#define XB_PH_OPEN      3
#define XB_PH_HELLO     4
#define XB_PH_FRAME     5
#define XB_PH_BAR_PRE   6
#define XB_PH_LOAD      7
#define XB_PH_BAR_POST  8
#define XB_PH_QUIT      9
#define XB_PH_LONG_OP   10   /* inside xb_long_op_begin/end (e.g. a video) */
#define XB_PH_HALT      15

/* Glue error codes, sign-extended 32-bit as printed. Values shared with the
 * shipped W16/DH catalogue where the meaning matches (findings-03 App. C). */
#define XB_E_LOAD_DESYNC    0xFFFFFD1AUL /* -742 barrier hash/check mismatch */
#define XB_E_BAR_TIMEOUT    0xFFFFFD1BUL /* -741 barrier did not complete */
#define XB_E_BUILD_MISMATCH 0xFFFFFD1DUL /* -739 HELLO: build ids differ (new) */
#define XB_E_FLOW_DESYNC    0xFFFFFD1EUL /* -738 packet kinds disagree (new) */
#define XB_E_PORT_INVALID   0xFFFFFD1FUL /* -737 XB_PORT field bad: DETAIL = XB_PF_*,
                                            or DETAIL 0x100 = XBGetInfo pointer
                                            outside the library (new) */
#define XB_E_QUEUE_DEPTH    0xFFFFFD20UL /* -736 queue >= XB_RING: echo check
                                            impossible (new) */
#define XB_E_RNG_OUTSIDE    0xFFFFFD22UL /* -734 check word moved during lib call */
#define XB_E_ECHO           0xFFFFFD24UL /* -732 our own packet came back changed */
#define XB_E_FRAME_DESYNC   0xFFFFFD25UL /* -731 tag or check word mismatch */
#define XB_E_GUARD          0xFFFFFD42UL /* -702 canary region changed */
#define XB_E_STALL          0xD6000001UL /* DH code: gameplay stall watchdog */
#define XB_E_STALL_LOAD     0xD6000002UL /* stall while loading / in a barrier */
#define XB_E_RECOVERY       0xD6000003UL /* library recovery did not end in
                                            XB_RECOVERY_LIMIT_VBLS */
#define XB_E_MASKED         0xD6000004UL /* about to block with VBL masked or
                                            servicing off (DETAIL 1/2/3) */
#define XB_E_NO_SERVICE     0xD6000005UL /* XBVBLTask not running: no service
                                            call across many exchanges, or none
                                            at bring-up (DETAIL 1/2) */
#define XB_E_SYNC_ARG       0xD6000006UL /* glue API misuse: sync buffer/kind,
                                            long-op limit, long-op nesting */
#define XB_E_LONG_OP        0xD6000007UL /* long operation exceeded its max_vbl */
#define XB_E_EXIT_RETURNED  0xD6000008UL /* SYS_EXECDMP returned (DETAIL = code) */
#define XB_E_DRAIN_TIMEOUT  0xD600000AUL /* BUG-E: the line did not go quiet before
                                            a masked load (DETAIL 1 no ticks /
                                            2 tick bound) */
#define XB_E_KEEPALIVE      0xD600000BUL /* BUG-H: keepalives stopped during a long
                                            operation (peer gone) */
#define XB_E_OPEN_TIMEOUT   0xD600000CUL /* XBOpenSession kept returning -426 for
                                            XB_OPEN_RETRY_VBLS (2 min): the other
                                            console never opened; DETAIL = calls */
#define XB_E_CD_TIMEOUT     0xD6000009UL /* xb_cd_reset_generic wait timed out
                                            (DETAIL = step | phase) */

/* Port-defined halter codes: ERROR = XB_PORT_CODE(n) = 0xD601nnnn. Ports may
 * also put DETAIL values >= 0x1000 under 0xFFFFFD1F. Every such value used
 * under glue/ports/ must be documented in HALTER_FIELDS.md ("Port-registered
 * codes") or in the port's own ports/<name>/PORT_HALTER.md (gate). */
#define XB_PORT_CODE(n)     (0xD6010000UL | ((u32)(n) & 0xFFFFu))
#define XB_PORT_DETAIL_MIN  0x1000u

/* xb_long_op_begin sanity cap: 54000 VBLs = 15 min at 60 Hz. Not a default
 * limit -- the port passes its own measured bound; the cap only rejects an
 * effectively unbounded value (R27: no unbounded timeout increase). */
#define XB_LONG_OP_CAP_VBLS 54000u

/* BUG-H residual window (bugH-rereview-1 N1, controller ruling): the clean
 * handshake reduces but does not close the stranding window -- a library
 * recovery that starts in a console's last q handshake calls still lets the
 * peer go silent. Hypothesis pending the C-G2 emulator run: that recovery
 * completes once both consoles call the library again. Every silent phase
 * (no library call: masked load, video without keepalive, blocking call)
 * must therefore stay below the library's -426 resend timeout of 1800
 * library ticks (one per XBVBLTask call, lib+0x17BE). Ports must never
 * introduce a silent phase longer than XB_SILENT_MAX_VBLS (about a quarter
 * of 1800; 8 s at 60 Hz) without keepalives; longer operations use
 * xb_long_op_begin + xb_keepalive. Documentation bound, not enforced at run
 * time (a masked phase cannot count VBLs). */
#define XB_SILENT_MAX_VBLS  480u
#define XB_E_EXCEPTION      0xD6000100UL /* | SH7604 vector number (DH code) */

/* DETAIL bits for XB_E_FRAME_DESYNC / XB_E_LOAD_DESYNC */
#define XB_D_TAG_M   0x01
#define XB_D_TAG_S   0x02
#define XB_D_CHECK   0x04
#define XB_D_HASH    0x08
#define XB_D_ORD     0x10

/* the library manual (XBSetErrorCallback, XBConnectionLost): reconnect "may take up
 * to two minutes". 7200 VBLs = 120 s at 60 Hz; the hard bound on suspended
 * watchdog/barrier counting while the library recovers. */
#define XB_RECOVERY_LIMIT_VBLS 7200u
/* Consecutive exchanges with no XBVBLTask call before XB_E_NO_SERVICE. With
 * exchange rate >= 1 tick, a real exchange spans >= 1 VBL (the library manual
 * XBOpenSession inExchangeRate). */
#define XB_SERVICE_STUCK_CALLS 64u

#define XB_HIST 8
#define XB_RING 64   /* > max queue depth (32 slots: findings-03 App. D, 5-bit
                        index); queue >= XB_RING halts with 0xFD20 */

struct xb_hist {
    u16 step, ma, mb, sa, sb, kinds;
    u32 xchk;        /* master.check ^ slave.check */
};

/* All glue state. Shared by foreground and the VBL interrupt (same CPU, so
 * no cache protocol is needed; the SH7604 cache is write-through, per
 * SH7604_Hardware.txt l.6362, so an external RAM reader sees stores). */
struct xb_glue {
    volatile u32 active;      /* network session open */
    volatile u32 service;     /* VBL hook calls XBVBLTask */
    volatile u32 halted;
    volatile u32 recovering;  /* error callback reported err != 0 */
    volatile u32 phase;
    u32 role;                 /* 1 = DIAL (master), 0 = WAIT */
    u32 game_type;            /* XBInitNet result */

    volatile u32 vbl;         /* VBLs seen by the hook */
    volatile u32 service_count;
    volatile u32 stall;
    volatile u32 wd_last_step;
    volatile u32 live_vbl;      /* VBLs not spent in library recovery */
    volatile u32 recover_vbls;  /* VBLs of the current recovery */
    u32 svc_last, svc_stuck;    /* service-alive check */
    u32 long_limit;             /* max_vbl of the current long operation */
    volatile u32 in_vbl_core;   /* inside xb_vbl_core (both modes) */
    volatile u32 in_vbl_chain;  /* SLOT mode: inside the game's VBL chain
                                   called from xb_vbl_hook */
    volatile u32 vbl_nested;    /* VBLs that arrived while already inside */
    u32 drain_timeouts;         /* BUG-E drains that gave up (best effort) */
    u32 ka_seen, ka_limit;      /* BUG-H keepalive liveness in a long op */
    u32 lo_blocking;            /* long op begun with xb_long_op_begin_blocking */
    u32 cd_step;                /* last failing xb_cd_reset_generic step|phase */

    u32 step;                 /* exchanges completed (lockstep step) */
    u32 queue;                /* gameDataQueueSize at last exchange */
    volatile u32 frame_counter; /* H8 deterministic counter (u32, BE; the
                                   u16 low half is at +2) */

    s32 cb_err;               /* last error-callback code */
    u32 cb_count;
    u32 cb_bad;               /* callbacks with a code other than 0 / -602 /
                                 -607 (clean handshake, BUG-H) */
    const struct xb_info *info;

    u32 bar_ord;              /* barriers entered */
    u32 bar_hash;
    u32 bar_kind;
    u32 loads;
    u32 load_arg;

    u16 last_btn[XB_MAX_PLAYERS];
    u8  last_present[XB_MAX_PLAYERS];
    u16 local_a, local_b;

    /* the pair returned by the last exchange */
    struct xb_pkt m, s;
    u32 expect_tag;
    u32 detail;

    struct xb_pkt ring[XB_RING];
    struct xb_hist hist[XB_HIST];
    u32 hist_pos;

    u32 guard_state;          /* 0 unchecked, 1 ok, 2 bad */
    u32 pending_code, pending_pc;  /* set by the watchdog before redirect */
};

extern struct xb_glue xb_g;

/* Hook entry points (the patcher points the game's call sites here). */
u32  xb_fsinit_hook(u32 a0, u32 a1, u32 a2, u32 a3);  /* H3 */
void xb_synch_hook(void);                             /* H4 */
u32  xb_load_hook(u32 a0, u32 a1, u32 a2, u32 a3);    /* H9 (barrier.c) */

void xb_session_start(void);  /* bring-up; called by xb_fsinit_hook */
void xb_frame(void);          /* one lockstep frame */
void xb_quit_to_front(void);  /* Quit: both peers, END barrier, H13 retire,
                                 return to the front end; never returns */
#ifndef XB_NO_DEAD_API   /* 3DD: no caller */
void xb_quit(void);           /* = xb_quit_to_front() */
#endif
void xb_service_start(void);  /* install the VBL hook and start XBVBLTask */
void xb_sys_exit_generic(void) __attribute__((noreturn)); /* = code 0 */
void xb_sys_exit_code(s32 code) __attribute__((noreturn));
u32  xb_in_interrupt(void);   /* 1 inside the glue's VBL hook / chain */
/* glue_asm.S fixed-shape poll loops (cdreset.c): 1 if (*(u16 *)addr & mask)
 * became non-zero within `tries` polls (5 instructions each); delay = n
 * iterations of a 2-instruction loop. tries / n must be non-zero. */
u32  xb_cd_poll(u32 addr, u32 mask, u32 tries);
void xb_cd_delay(u32 n);
/* glue_asm.S: r15 = sp, call fn(0) while it returns >= 0 (at most tries+1
 * times), restore r15 */
void xb_ip_run_on_stack(u32 sp, u32 fn, u32 tries);
void xb_barrier_unmasked(u32 hash, u32 kind); /* barrier honouring
                                                 load_unmask_level */
#ifndef XB_NO_DEAD_API   /* 3DD: no caller */
void xb_report_result(s32 master_score, s32 slave_score);
#endif

/* Exchange one packet and validate the returned pair; used by barrier.c. */
void xb_exchange_checked(struct xb_pkt *local);
u32  xb_port_check(void);     /* 0 = ok, else XB_PF_* of the first bad field */
u32  xb_port_ok(void);
u32  xb_is_barrier_kind(u32 kind);

/* Deterministic block sync: both consoles call it at the same lockstep point
 * with the same len; afterwards buf holds the DIAL console's bytes on both.
 * 8 bytes per exchange (barrier-style, kind 'O'). */
void xb_sync_block(void *buf, u32 len);
/* Same with a port-registered kind in XB_K_PORT_FIRST..XB_K_PORT_LAST. */
void xb_port_sync(u32 kind, void *buf, u32 len);

/* Long non-lockstep operation (a video, a long fade): both consoles must call
 * begin and end at the same lockstep point (each is a barrier comparing
 * max_vbl and the check words). In between no exchange happens and the
 * stall watchdog limit is exactly max_vbl (1..XB_LONG_OP_CAP_VBLS);
 * exceeding it halts with XB_E_LONG_OP. Honours load_unmask_level like
 * xb_load_hook. */
void xb_long_op_begin(u32 max_vbl);   /* bit 31: see _blocking below */
void xb_long_op_end(void);
/* BUG-H: call from foreground loops inside a long operation (e.g. once per
 * video frame). One exchange of a keepalive packet (no frame, no pads, no
 * game-visible effect, through the same unmask window as the load barriers),
 * so the library's resend always has a live peer. Arms a liveness bound:
 * if no exchange completes for xb_ka_limit(RTT) ticks the watchdog halts
 * D600000B even while the library reports recovery. No-op outside a long
 * operation. Never from an interrupt. */
void xb_keepalive(void);
/* A long op wrapping one blocking call with no keepalives: max_vbl applies,
 * recovery pauses the count, xb_keepalive is a no-op. In a keepalive long op,
 * never call xb_keepalive right before a blocking call: the tight keepalive
 * bound would then fire during the blocking call. */
#define XB_LO_BLOCKING 0x80000000UL  /* max_vbl flag; also in the begin hash */
#define xb_long_op_begin_blocking(max_vbl)     xb_long_op_begin((u32)(max_vbl) | XB_LO_BLOCKING)

#endif
