/*
 * lockstep.c -- session bring-up (H3), per-frame lockstep exchange (H4/H5/
 * H7/H8 write-in) and Quit, against the documented the network API only.
 *
 * API contract used (the library manual Chapter 2/3, read this session):
 *  - XBInitNet once; XBNetworkGame (2) means a modem game.
 *  - XBOpenSession(size, rate); both sides must agree (else -712/-713).
 *  - XBExchangeGameData(local, outMaster, outSlave): both consoles receive
 *    the same delayed {master, slave} pair; "Never use game data passed into
 *    XBExchangeGameData. Wait for it to be returned". Not from interrupts.
 *  - The same number of packets must be sent by each side per session.
 *  - Prefill: right after open the library queues copies of the first local
 *    packet. Tag rule (W16, findings-03 App. C FD25): once step >= queue the
 *    returned tag must equal (step - queue) & 0xFFFF.
 *
 * Binding rules: R27 (no reseeding, no extra RNG draws, no fabricated ready
 * flags, no timeout increases, no sleeps, no removed checks); R29 (no lib
 * internals; exchange only in foreground; no wait-for-tick).
 */
#include "lockstep.h"
#include "vblank.h"
#include "barrier.h"
#include "halter.h"
#include "uart.h"

struct xb_glue xb_g;

#define P (&XB_PORT)

static u32 digit(char c)
{
    return c >= '0' && c <= '9';
}

static u32 rec_ok(u32 r)
{
    return r == XB_NO_RECORD || (r != 0 && r <= 0x40);
}

/* Every [REQ] member of struct xb_port (port.h) is checked here, in member
 * order; the first bad one is returned as its XB_PF_* number. */
u32 xb_port_check(void)
{
    u32 i;
    if (P->magic != XB_PORT_MAGIC)                       return XB_PF_MAGIC;
    if (P->title == XB_NULL)                             return XB_PF_TITLE;
    if (P->build_id == 0)                                return XB_PF_BUILD_ID;
    if (!digit(P->match_id[0]) || !digit(P->match_id[1])) return XB_PF_MATCH_ID;
    if (P->exchange_rate == 0)                           return XB_PF_RATE;
    if (P->vbl_mode != XB_VBL_SLOT && P->vbl_mode != XB_VBL_VECTOR)
                                                         return XB_PF_VBL_MODE;
    if (P->vbl_mode == XB_VBL_SLOT && P->vbl_slot == XB_NULL) return XB_PF_VBL_SLOT;
    if (P->vbl_mode == XB_VBL_SLOT && P->orig_vbl == XB_NULL) return XB_PF_ORIG_VBL;
    if (P->orig_synch == XB_NULL)                        return XB_PF_ORIG_SYNCH;
    if (P->orig_load == XB_NULL)                         return XB_PF_ORIG_LOAD;
    if (P->load_name_arg < 1 || P->load_name_arg > 4)    return XB_PF_LOAD_ARG;
    if (P->quit_mode != XB_QUIT_HANGUP && P->quit_mode != XB_QUIT_READY)
                                                         return XB_PF_QUIT_MODE;
    if (P->uart_vector < 0x40 || P->uart_vector > 0x5F)  return XB_PF_UART_VECTOR;
    if (P->per_table_pp == XB_NULL && P->per_table == XB_NULL) return XB_PF_PER_TABLE;
    if (P->rec_stride == 0)                              return XB_PF_REC_STRIDE;
    if (P->rec_stride < 10)                              return XB_PF_REC_STRIDE_MIN;
    if (!rec_ok(P->rec_port1))                           return XB_PF_REC_PORT1;
    if (!rec_ok(P->rec_port2))                           return XB_PF_REC_PORT2;
    if (P->rec_port1 == P->rec_port2 && P->rec_port1 != XB_NO_RECORD)
                                                         return XB_PF_REC_SAME;
    if (P->button_mask == 0)                             return XB_PF_BUTTON_MASK;
    if ((P->analog_hi == 0) != (P->analog_lo == 0) ||
        (P->analog_hi != 0 && P->analog_hi <= P->analog_lo)) return XB_PF_ANALOG;
    if (P->pad_ids[0] == 0)                              return XB_PF_PAD_IDS;
    if (P->players == XB_NULL)                           return XB_PF_PLAYERS;
    if (P->n_players == 0 || P->n_players > XB_MAX_PLAYERS) return XB_PF_N_PLAYERS;
    for (i = 0; i < P->n_players; i++) {
        const struct xb_player_map *pm = &P->players[i];
        if ((pm->console != XB_DIAL && pm->console != XB_WAIT) ||
            (pm->port != 1 && pm->port != 2) || pm->player >= XB_MAX_PLAYERS)
            return XB_PF_PLAYER_ENTRY;
    }
    if (P->check_word == XB_NULL)                        return XB_PF_CHECK_WORD;
    if (P->stall_vbls == 0)                              return XB_PF_STALL_VBLS;
    if (P->vram_font < 0x25E00000UL || P->vram_font >= 0x25E80000UL ||
        (P->vram_font & 0x1F))                           return XB_PF_VRAM_FONT;
    if (P->vram_map < 0x25E00000UL || P->vram_map >= 0x25E80000UL ||
        (P->vram_map & 0x1FFF))                          return XB_PF_VRAM_MAP;
    if (P->page_vbls == 0)                               return XB_PF_PAGE_VBLS;
    if (P->guard != XB_NULL && P->guard_len == 0)        return XB_PF_GUARD;
    if (P->load_unmask_level > 14)                       return XB_PF_UNMASK_LEVEL;
    /* BUG-E: a window level of 14 lets a latched V-Blank-OUT (SCU level 14)
     * starve V-Blank-IN (measured in emulation; 3DD at 14 froze, at 1 ran,
     * check E-1). Allowed only if the port's BIOS SCU-mask copy shows
     * V-Blank-OUT masked (SEGA_INT.H INT_MSK_VBLK_OUT = bit 1); no copy =
     * assume unmasked. */
    if (P->load_unmask_level >= 14 &&
        (P->scu_mask_shadow == XB_NULL || !(*P->scu_mask_shadow & 0x2u)))
                                                         return XB_PF_UNMASK_LEVEL;
    return 0;
}

u32 xb_port_ok(void)
{
    return xb_port_check() == 0;
}

/* ------------------------------------------------------------ pads ---- */

#define PER_DGT_KR 0x8000
#define PER_DGT_KL 0x4000
#define PER_DGT_KD 0x2000
#define PER_DGT_KU 0x1000
#define PER_ID_STNPAD 0x02   /* SL_DEF.H l.1232 */

static const u8 *xb_record(u32 rec)
{
    const u8 *base;
    if (rec == XB_NO_RECORD || rec == 0)
        return XB_NULL;
    base = (const u8 *)(P->per_table_pp ? *P->per_table_pp : P->per_table);
    if (base == XB_NULL)
        return XB_NULL;
    return base + (u32)P->rec_stride * (rec - 1);
}

static u32 id_accepted(u32 id)
{
    u32 i;
    for (i = 0; i < XB_MAX_PAD_IDS && P->pad_ids[i]; i++)
        if (P->pad_ids[i] == id)
            return 1;
    return 0;
}

/* Returns active-high buttons; *present = 0 for no / unsupported device. */
static u32 xb_sample(u32 rec, u32 *present)
{
    const u8 *r = xb_record(rec);
    u32 id, b;
    *present = 0;
    if (r == XB_NULL)
        return 0;
    id = r[0];
    if (!id_accepted(id))
        return 0;                     /* incl. 0xFF PER_ID_NotConnect */
    b = (u32)(~(((u32)r[2] << 8) | r[3]) & P->button_mask) & 0xFFFFu;
    if (P->analog_hi && id != PER_ID_STNPAD) {
        u32 x = r[8], y = r[9];       /* PerAnalog x/y, SL_DEF.H l.1420-1421 */
        if (x > P->analog_hi) b |= PER_DGT_KR;
        if (x < P->analog_lo) b |= PER_DGT_KL;
        if (y > P->analog_hi) b |= PER_DGT_KD;
        if (y < P->analog_lo) b |= PER_DGT_KU;
    }
    *present = 1;
    return b;
}

/* ------------------------------------------------------- packet utils -- */

static void pkt_copy(struct xb_pkt *d, const struct xb_pkt *s)
{
    /* explicit member copy: a struct assignment may become a libgcc
     * __movmem call on SH */
    d->tag = s->tag; d->pad_a = s->pad_a; d->pad_b = s->pad_b;
    d->kind = s->kind; d->info = s->info; d->check = s->check;
}

static u32 pkt_equal(const struct xb_pkt *a, const struct xb_pkt *b)
{
    return a->tag == b->tag && a->pad_a == b->pad_a && a->pad_b == b->pad_b &&
           a->kind == b->kind && a->info == b->info && a->check == b->check;
}

static void hist_add(void)
{
    struct xb_hist *h = &xb_g.hist[xb_g.hist_pos & (XB_HIST - 1)];
    h->step = (u16)xb_g.step;
    h->ma = xb_g.m.pad_a; h->mb = xb_g.m.pad_b;
    h->sa = xb_g.s.pad_a; h->sb = xb_g.s.pad_b;
    h->kinds = (u16)(((u32)xb_g.m.kind << 8) | xb_g.s.kind);
    h->xchk = xb_g.m.check ^ xb_g.s.check;
    xb_g.hist_pos++;
}

static void guard_init(void)
{
    u32 i, v = 91;
    if (P->guard == XB_NULL)
        return;
    for (i = 0; i < P->guard_len; i++, v += 37)
        P->guard[i] = (u8)v;
    xb_g.guard_state = 1;
}

static void guard_check(void)
{
    u32 i, v = 91;
    if (P->guard == XB_NULL)
        return;
    for (i = 0; i < P->guard_len; i++, v += 37)
        if (P->guard[i] != (u8)v) {
            xb_g.guard_state = 2;
            xb_fatal(XB_E_GUARD);
        }
}

/* ------------------------------------------------------- the exchange -- */

/* Refuse to call a library routine that can block on its VBL-driven tick
 * when that tick cannot advance (review item 1). XBExchangeGameData can
 * block internally on the tick (driver-routines.md sec. 4, measured there);
 * the tick is advanced only by XBVBLTask; V-Blank-IN is SCU level F
 * (SCU_Manual Table 2.1, SEGA_INT.H), so SR.I = 15 blocks it. */
static void can_block(void)
{
    if (xb_in_interrupt()) {             /* R29: no exchange in an ISR */
        xb_g.detail = 4;
        xb_fatal(XB_E_MASKED);
    }
    if ((xb_get_sr() & 0xF0u) == 0xF0u) {
        xb_g.detail = 1;
        xb_fatal(XB_E_MASKED);
    }
    if (!xb_g.service) {
        xb_g.detail = 2;
        xb_fatal(XB_E_MASKED);
    }
    if (P->scu_mask_shadow && (*P->scu_mask_shadow & 1u)) {  /* VBLK-IN bit */
        xb_g.detail = 3;
        xb_fatal(XB_E_MASKED);
    }
    if (xb_g.service_count == xb_g.svc_last) {
        if (++xb_g.svc_stuck > XB_SERVICE_STUCK_CALLS) {
            xb_g.detail = 1;
            xb_fatal(XB_E_NO_SERVICE);
        }
    } else {
        xb_g.svc_last = xb_g.service_count;
        xb_g.svc_stuck = 0;
    }
}

void xb_exchange_checked(struct xb_pkt *local)
{
    const struct xb_info *info;
    u32 before = 0, q, mine_ok;
    s32 err;

    can_block();
    pkt_copy(&xb_g.ring[xb_g.step & (XB_RING - 1)], local);
    if (P->rng_guard)
        before = P->check_word();

    err = xb_exchange(local, &xb_g.m, &xb_g.s);
    if (err != XB_NO_ERR)
        xb_fatal((u32)err);           /* includes XBSessionClosed: one side
                                         closed; a re-open would change the
                                         packet count, so it is terminal */
    xb_g.recovering = 0;
    xb_g.recover_vbls = 0;
    if (P->rng_guard && P->check_word() != before)
        xb_fatal(XB_E_RNG_OUTSIDE);

    /* BUG-A: XBGetInfo copies the live queue/RTT/packet-size bytes (lib+0x248,
     * +0x243, +0x244) into its static XBInfo when CALLED (WH lib 0x00200BB4,
     * measured); the struct is a snapshot. Refresh it after every exchange. */
    info = xb_get_info();
    if (!xb_ptr_in_lib(info, sizeof(struct xb_info))) {
        xb_g.detail = 0x100;
        xb_fatal(XB_E_PORT_INVALID);
    }
    xb_g.info = info;
    q = info->gameDataQueueSize;
    xb_g.queue = q;
    xb_g.detail = 0;
    if (xb_g.step >= q) {
        u32 want = (xb_g.step - q) & 0xFFFFu;
        xb_g.expect_tag = want;
        if (xb_g.m.tag != want) xb_g.detail |= XB_D_TAG_M;
        if (xb_g.s.tag != want) xb_g.detail |= XB_D_TAG_S;
        if (xb_g.detail)
            xb_fatal(XB_E_FRAME_DESYNC);
        if (q >= XB_RING)             /* R27: never skip the echo check */
            xb_fatal(XB_E_QUEUE_DEPTH);
        mine_ok = pkt_equal(xb_g.role ? &xb_g.m : &xb_g.s,
                            &xb_g.ring[(xb_g.step - q) & (XB_RING - 1)]);
        if (!mine_ok)
            xb_fatal(XB_E_ECHO);
    } else {
        xb_g.expect_tag = 0xFFFFFFFFUL;   /* prefill: not checked */
    }
    hist_add();
    xb_g.step++;
    guard_check();
}

/* --------------------------------------------------------- write-in ---- */

static void write_player(u32 player, u32 buttons, u32 present)
{
    if (player >= XB_MAX_PLAYERS)
        return;
    xb_g.last_btn[player] = (u16)buttons;
    xb_g.last_present[player] = (u8)present;
    if (P->pad_out)
        P->pad_out[player] = (u16)(present ? buttons : 0);
    if (P->pad_write)
        P->pad_write(player, present ? buttons : 0, present);
}

static void write_in_pair(void)
{
    u32 i;
    for (i = 0; i < P->n_players; i++) {
        const struct xb_player_map *pm = &P->players[i];
        const struct xb_pkt *src = (pm->console == XB_DIAL) ? &xb_g.m : &xb_g.s;
        u32 b, pres;
        if (pm->port == 2) {
            b = src->pad_b; pres = (src->info & XB_INFO_B_PRESENT) != 0;
        } else {
            b = src->pad_a; pres = (src->info & XB_INFO_A_PRESENT) != 0;
        }
        write_player(pm->player, pres ? b : 0, pres);
    }
}

static void hold_last(void)
{
    u32 i;
    for (i = 0; i < P->n_players; i++) {
        u32 pl = P->players[i].player;
        if (pl < XB_MAX_PLAYERS)
            write_player(pl, xb_g.last_btn[pl], xb_g.last_present[pl]);
    }
}

/* Table lookup, not a chain of compares: GCC turns the compare chain into a
 * variable-count shift bit-test, which on SH-2 is a libgcc call
 * (__lshrsi3_r0, measured with sh2eb-elf-gcc 13.2.0 -O2). Index = kind -
 * 0x40; tests/test_glue_lib.py checks it lists exactly the XB_K_* barrier
 * kinds. */
static const u8 xb_bar_kinds[32] = {
    [XB_K_BAR_PRE - 0x40] = 1,
    [XB_K_BAR_POST - 0x40] = 1,
    [XB_K_END - 0x40] = 1,
    [XB_K_HELLO - 0x40] = 1,
    [XB_K_OPTS - 0x40] = 1,
    [XB_K_SEED - 0x40] = 1,
    [XB_K_LONG_BEGIN - 0x40] = 1,
    [XB_K_LONG_END - 0x40] = 1,
    [XB_K_CLEAN - 0x40] = 1,
    [XB_K_KEEPALIVE - 0x40] = 1,
};

#include "session_logic.h"
_Static_assert(XB_SL_FRAME == XB_K_FRAME && XB_SL_LONG_END == XB_K_LONG_END &&
               XB_SL_KEEPALIVE == XB_K_KEEPALIVE && XB_SL_CLEAN == XB_K_CLEAN,
               "session_logic.h kinds");

u32 xb_is_barrier_kind(u32 k)
{
    if (k >= XB_K_PORT_FIRST && k <= XB_K_PORT_LAST)
        return 1;                       /* registered port kinds */
    return (k & 0xE0u) == 0x40u && xb_bar_kinds[k & 0x1Fu];
}

/* ------------------------------------------------------------- frame --- */

void xb_frame(void)
{
    struct xb_pkt pkt;
    u32 pa, pb, a, b;

    if (!xb_g.active || xb_g.halted)
        return;
    if (xb_g.phase == XB_PH_LONG_OP) {   /* no lockstep frames inside a long op */
        xb_g.detail = 0x10C;
        xb_fatal(XB_E_SYNC_ARG);
    }
    xb_g.phase = XB_PH_FRAME;

    if (P->frame_rng_step)          /* the draw H5 moved out of slSynch */
        P->frame_rng_step();

    a = xb_sample(P->rec_port1, &pa);
    b = xb_sample(P->rec_port2, &pb);
    xb_g.local_a = (u16)a;
    xb_g.local_b = (u16)b;

    pkt.tag = (u16)xb_g.step;
    pkt.pad_a = (u16)a;
    pkt.pad_b = (u16)b;
    pkt.kind = XB_K_FRAME;
    pkt.info = (u8)((pa ? XB_INFO_A_PRESENT : 0) | (pb ? XB_INFO_B_PRESENT : 0));
    pkt.check = P->check_word();

    xb_exchange_checked(&pkt);

    if (xb_g.m.kind == XB_K_FRAME && xb_g.s.kind == XB_K_FRAME) {
        if (xb_g.expect_tag != 0xFFFFFFFFUL && xb_g.m.check != xb_g.s.check) {
            xb_g.detail |= XB_D_CHECK;
            xb_fatal(XB_E_FRAME_DESYNC);
        }
        write_in_pair();
    } else if (xb_is_barrier_kind(xb_g.m.kind) && xb_g.m.kind == xb_g.s.kind &&
               xb_g.m.info == xb_g.s.info &&
               xb_g.m.info == (u8)xb_g.bar_ord) {
        /* tail of the last barrier, identical on both consoles: hold the
         * last exchanged pads (deterministic, no fabricated input) */
        hold_last();
    } else {
        xb_fatal(XB_E_FLOW_DESYNC);
    }

    xb_g.frame_counter += P->frame_advance ? P->frame_advance() : 1;
}

/* ---------------------------------------------------------- bring-up --- */

static void xb_error_cb(u32 raw)
{
    s32 err = (s32)(s16)raw;     /* sign-extend here: whether the SHC-built
                                    library extends the short is unverified */
    /* runs inside the library call (foreground). Record only: no VRAM
     * writes while the exchange runs (review rule). */
    xb_g.cb_err = err;
    xb_g.cb_count++;
    xb_g.cb_bad += !xb_cb_code_clean(err);  /* BUG-H handshake: real errors */
    xb_g.recovering = (err != XB_NO_ERR && err != XB_REMOTE_DATA_IN_TRANSIT);
    if (!xb_g.recovering)
        xb_g.recover_vbls = 0;
}

/* Bounded liveness probe: returns at the first XBVBLTask call counted by
 * the hook (normally < 1/60 s); halts D6000004 if interrupts are masked and
 * D6000005 DETAIL 2 if no VBL is serviced within the spin bound. It does not
 * wait for time to pass once the hook is alive (not a timing sleep, R27).
 * Called only after XBInitNet reported a network game (review round 2):
 * a SLOT port whose slot is not live yet must not halt local play. */
static void vbl_liveness_probe(void)
{
    u32 n, seen;
    if ((xb_get_sr() & 0xF0u) == 0xF0u) {
        xb_g.detail = 1;
        xb_fatal(XB_E_MASKED);
    }
    seen = xb_g.service_count;
    for (n = 0; n < 0x800000UL && xb_g.service_count == seen; n++)
        ;
    if (xb_g.service_count == seen) {
        xb_g.detail = 2;
        xb_fatal(XB_E_NO_SERVICE);
    }
    xb_g.svc_last = xb_g.service_count;
}

void xb_session_start(void)
{
    s32 err;
    u32 bad;
#ifdef XB_OPEN_RETRY
    u32 tries, t0;
#endif

    if (xb_g.active || xb_g.halted)
        return;
    bad = xb_port_check();
    if (bad) {                   /* loud: a mis-built port names its field */
        xb_g.detail = bad;
        xb_fatal(XB_E_PORT_INVALID);
    }
    xb_zero(xb_g.last_btn, sizeof xb_g.last_btn);
    xb_zero(xb_g.last_present, sizeof xb_g.last_present);
    xb_g.phase = XB_PH_INIT;
    /* NETGAME.C l.890-897 turns VBL servicing on before XBInitNet. */
    xb_service_start();
    xb_g.game_type = (u32)xb_init_net();
    if (xb_g.game_type != XB_NETWORK_GAME) {
        xb_g.service = 0;        /* local game: no further library calls and
                                    no liveness probe -- local/offline play is
                                    never halted by the VBL checks */
        xb_g.phase = XB_PH_IDLE;
        return;
    }
    /* Network game only, and before the first call that can block
     * (XBOpenSession): the VBL hook must be running. */
    vbl_liveness_probe();
    xb_g.role = (u32)xb_local_is_master();
    xb_g.info = xb_get_info();
    if (!xb_ptr_in_lib(xb_g.info, sizeof(struct xb_info)))
        xb_g.info = XB_NULL;     /* halter prints dashes; tag check needs q */
    xb_set_error_callback(xb_error_cb);
    xb_halter_install();         /* exception vectors, after the role is known */
    guard_init();

    xb_g.phase = XB_PH_OPEN;
    if ((xb_get_sr() & 0xF0u) == 0xF0u) {
        xb_g.detail = 1;
        xb_fatal(XB_E_MASKED);
    }
#ifdef XB_OPEN_RETRY
    /* boot gap: retry on -426 for up to 2 min (session_logic.h). Opt-in per
     * port (D27): yaml glue.cflags -DXB_OPEN_RETRY or glue.defines
     * XB_OPEN_RETRY. Both ship images have it: 3DD val10 (defines) and
     * Keriotosse ker_val6 (cflags). */
    t0 = xb_g.vbl;
    tries = 0;
    do {
        err = xb_open_session(XB_PKT_SIZE, P->exchange_rate);
        tries++;
    } while (xb_open_again(err, xb_g.vbl - t0, tries));
    if (err == XB_TIMEOUT) {
        xb_g.detail = tries;
        err = (s32)XB_E_OPEN_TIMEOUT;
    }
#else
    err = xb_open_session(XB_PKT_SIZE, P->exchange_rate);
#endif
    if (err != XB_NO_ERR)
        xb_fatal((u32)err);
    if (xb_g.info == XB_NULL) {
        xb_g.detail = 0x100;
        xb_fatal(XB_E_PORT_INVALID);
    }

    xb_g.active = 1;
    xb_g.phase = XB_PH_HELLO;
    /* 1. same build on both consoles (check words may still differ) */
    xb_barrier_ex(XB_K_HELLO, P->build_id, XB_NULL, XB_BF_CMP_HASH, XB_NULL);
    /* 2. the port adopts the DIAL console's options / seed (xb_sync_block) */
    if (P->bringup_sync)
        P->bringup_sync();
    /* 3. after the sync the check words must agree: a mismatch now is a real
     *    fault, not an unsynchronised option */
    xb_barrier_ex(XB_K_SEED, P->build_id, XB_NULL,
                  XB_BF_CMP_HASH | XB_BF_CMP_CHECK, XB_NULL);
    xb_g.phase = XB_PH_FRAME;
}

/* Start library servicing: install the VBL hook (per vbl_mode) and let it
 * call XBVBLTask. Ordering per the library manual "Step-Wise Procedure" step 1 (VBL on
 * and XBVBLTask running) before step 2 XBInitNet, as NETGAME.C l.890-897
 * does; the library manual gives no upper bound on how early. NETGAME.C l.168 notes
 * "we should call XBDebugInit before calling XBVBLTask!" -- the glue does not
 * call XBDebugInit (the front end-launched it returns 0; DH/LB stubs repoint it), so
 * servicing before XBInitNet without XBDebugInit is unverified. Idempotent.
 * A local game stops servicing again in xb_session_start. */
void xb_service_start(void)
{
    xb_vbl_install();
    xb_g.service = 1;
}

u32 xb_fsinit_hook(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    if (P->orig_fsinit == XB_NULL) {     /* [OPT] field, required on this path */
        xb_g.detail = XB_PF_ORIG_FSINIT;
        xb_fatal(XB_E_PORT_INVALID);
    }
    r = P->orig_fsinit(a0, a1, a2, a3);
    xb_session_start();
    return r;
}

void xb_synch_hook(void)
{
    if (P->orig_synch)
        P->orig_synch();
    xb_frame();
}

/* -------------------------------------------------------------- Quit --- */

#ifndef XB_NO_DEAD_API   /* no port calls it; 3DD drops it from region A */
void xb_report_result(s32 master_score, s32 slave_score)
{
    struct xb_game_results r;
    if (!xb_g.active)
        return;
    r.masterScore = master_score;
    r.slaveScore = slave_score;
    xb_zero(r.userData, sizeof r.userData);
    xb_network_game_over(&r);
}
#endif

/* Generic SYS_Exit(code) (T10.2c item 6, fix round 1). Re-implements SBL's
 * SYS_Exit as the W16 module at LWRAM 0x00203B00 does it (measured this
 * session: build/ghidra/out/rt/rt_00203B00.txt, rt_00203B52.txt,
 * rt_00203B78.txt, rt_00203B80.txt, rt_00203C96.txt and the literal pools
 * 0x00203BDC-0x00203BFC / 0x00203CD8-0x00203CFC of WH_lwram_image.bin):
 *   1. SR.I = 15 and SYS_SETSCUIM(0xBFFF) through *0x06000340 (MANSYS.TXT
 *      sec. 2.1 comment a; SEGA_SYS.H l.136-137).
 *   2. Function code (MANSYS.TXT sec. 2.1 table, l.1141-1159): <0 infinite
 *      loop (here: halter D6000008 DETAIL = code instead of a silent hang);
 *      1 -> Multiplayer; 2 -> IP check and run; 0 / other -> IP check and run
 *      only "during Demo-Demo use", i.e. when GFS_DDS_ID() == GFS_DDS_EXEC:
 *      byte *0x06000CCC == 1 (SGL302 SEGA_GFS.H l.51-56), else Multiplayer.
 *   3. IP check and run (W16 FUN_00203B52):
 *      a. SYS_CHGSYSCK(0) through *0x06000320: 26 MHz, stops the slave
 *         (MANSYS.TXT sec. 2.1 comment b; SEGA_SYS.H l.143-144).
 *      b. CD-block soft reset (comment c): W16 uses the game's linked CDC
 *         library -> port hook cd_reset(); no hook or failure -> step 4.
 *      c. call BIOS vector *0x0600029C with 0; non-zero -> step 4. (Not in
 *         SEGA_SYS.H: identity unverified, measured use only.)
 *      d. SP = 0x06002000 (comment d), then call BIOS vector *0x06000288(0)
 *         while it returns >= 0, at most 0x00E4E1C0 + 1 times (W16 bound);
 *         restore SP. On success the BIOS starts the IP and never returns
 *         (identity of *0x06000288 unverified, measured use only).
 *   4. SYS_EXECDMP through *0x0600026C: "Launches CD Multiplayer ... Does
 *      not return" (MANSYS.TXT SYS_EXECDMP; SEGA_SYS.H l.81, l.151-152). It
 *      lands in the BIOS CD player, NOT the front end (Keriotosse NOTES.md
 *      l.215 records the same). If it returns: halter D6000008.
 * That step 3 lands in the disc's the front end when the front end launched the game is
 * UNVERIFIED until emulated or burned (it requires the front end to have set the
 * Demo-Demo byte). Lives in .text, never in the halter section: the IP run
 * rewrites low HWRAM including the IP area. */
#define XB_BIOS_SETSCUIM 0x06000340UL
#define XB_BIOS_CHGSYSCK 0x06000320UL
#define XB_BIOS_EXECDMP  0x0600026CUL
#define XB_BIOS_V29C     0x0600029CUL
#define XB_BIOS_IPRUN    0x06000288UL
#define XB_GFS_DDS_ADDR  0x06000CCCUL   /* SEGA_GFS.H GFS_DDS_ADDR */
#define XB_GFS_DDS_EXEC  0x01           /* SEGA_GFS.H GFS_DDS_EXEC */
#define XB_IPRUN_TRIES   0x00E4E1C0UL   /* W16 literal 0x00203CF4 */

typedef s32 (*xb_bios_fn1)(s32);

static void ip_check_and_run(void)
{
    (*(void (**)(u32))XB_BIOS_CHGSYSCK)(0);
    if (P->cd_reset == XB_NULL || P->cd_reset() != 0)
        return;
    if ((*(xb_bios_fn1 *)XB_BIOS_V29C)(0) != 0)
        return;
    xb_ip_run_on_stack(0x06002000UL, *(u32 *)XB_BIOS_IPRUN, XB_IPRUN_TRIES);
}

void xb_sys_exit_code(s32 code)
{
    xb_sr_mask();
    (*(void (**)(u32))XB_BIOS_SETSCUIM)(0xBFFFu);
    if (code < 0) {
        xb_g.detail = (u32)code;
        xb_fatal(XB_E_EXIT_RETURNED);
    }
    if (code == 2 ||
        (code != 1 && XB_REG8(XB_GFS_DDS_ADDR) == XB_GFS_DDS_EXEC))
        ip_check_and_run();
    (*(void (**)(void))XB_BIOS_EXECDMP)();
    /* DETAIL = CD reset step | phase (bits 23..16) | exit code (15..0), so a
     * failed cd_reset survives into the D6000008 screen */
    xb_g.detail = ((xb_g.cd_step & 0xFFu) << 16) | ((u32)code & 0xFFFFu);
    xb_fatal(XB_E_EXIT_RETURNED);
}

void xb_sys_exit_generic(void)
{
    xb_sys_exit_code(0);
}

/* Quit / return to the network (item 6). Both consoles must call it at the same
 * lockstep point: the END barrier makes them leave together (or halts FD1B /
 * FD1E). Then the session is closed (the library manual), H13 ownership is retired
 * (uart.c, W16-measured), the port restores its own hooks, and the console
 * returns to the front end through SYS_Exit(0). The port must provide:
 * quit_mode, quit_restore (undo its runtime patches), and either sys_exit or
 * cd_reset (or neither, if its game never sets 0x06000CCC). */
void xb_quit_to_front(void)
{
    if (xb_in_interrupt()) {             /* never from interrupt context */
        xb_g.detail = 4;
        xb_fatal(XB_E_MASKED);
    }
    if (xb_g.active) {
        u32 sr, lvl;
        xb_g.phase = XB_PH_QUIT;
        xb_barrier_unmasked(0x454E4400UL, XB_K_END);  /* 'END' (W16's tag) */
        /* D3: close / hangup wait for the library tick, like a barrier:
         * never run them masked (session_logic.h xb_quit_level) */
        sr = xb_get_sr();
        lvl = xb_quit_level((sr >> 4) & 15u, P->load_unmask_level);
        if (lvl == XB_QL_HALT) {           /* the END barrier's exchanges just
                                              passed can_block's SCU check */
            xb_g.detail = 5;
            xb_fatal(XB_E_MASKED);
        }
        xb_set_sr((sr & ~0xF0UL) | (lvl << 4));   /* xb_sr_mask() below re-masks */
        (void)xb_close_session();             /* the library manual: errors after a
                                                 complete game may be ignored */
        if (P->quit_mode == XB_QUIT_HANGUP)
            xb_hangup_modem();                /* W16 measured order */
        else
            xb_ready_to_exit();               /* the library manual order */
    }
    xb_sr_mask();
    xb_g.service = 0;
    xb_g.active = 0;
    xb_uart_retire_quit();                    /* H13 at Quit */
    if (P->quit_restore)
        P->quit_restore();
    if (P->sys_exit)
        P->sys_exit();
    xb_sys_exit_generic();
}

#ifndef XB_NO_DEAD_API   /* no port calls it; 3DD drops it from region A */
void xb_quit(void)
{
    xb_quit_to_front();
}
#endif
