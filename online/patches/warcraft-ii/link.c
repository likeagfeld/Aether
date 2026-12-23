/* link.c - WarCraft II's network calls (glue/net_api.h) over Aether's lockstep wire: each data exchange goes up as one
 * transport slot (LS_TRANSPORT, 12 bytes), numbered and acknowledged by chan.h, carried by lsnet.h. The glue calls
 * these functions directly; xb_get_info's record and the receive counts the glue's masked-load drain reads lie in
 * this file's span at XB_LIB_BASE (wc2.ld). */
#include "net_api.h"

static volatile u8 t_leave;        /* our player leaves: every packet says LEAD LS_LEAVING */

#define LS_SEATS 2
#define LS_PADW  12                 /* LS_TRANSPORT */
#define LS_DROP_RESETS
/* The Lite path's reboot: the game runs at the 352 clock (NOTES.md), so the 320 clock first, as Aether's launcher
   does on its return (menu/launcher/lmain.c: SYS_CHGSYSCK(0); its entry is *0x06000320). */
#define LS_LITE_PREP() ((void (*)(long))(*(volatile unsigned long *)0x06000320))(0)
#define LS_LEAVE_OF(pad) t_leave
#define LS_READ2
#define LS_VBL_NO_MAC               /* test_wc2: nothing here touches MACH/MACL */
#define LS_NO_STUCK                 /* the freeze report: no vblank call yet (common/lsnet.h) */
#include "lsnet.h"
#include "ls_vbl.h"
#include "run.h"

#define REG16(a) (*(volatile u16 *)(a))
#define TVSTAT   0x25F80004UL          /* VDP2: bit 3 VBLANK */

/* The front end leaves the session seed and START's seed in WC2IP.BIN's tail (mkdisc.py --mailbox, boot.c MAILBOX);
 * hook_boot copies them here before 1.BIN runs: link_mailbox[0] the session seed, [1] START's seed. */
volatile u32 link_mailbox[2];
#define MAILBOX      link_mailbox
#define START_SEED   ((u32)LS_MAGIC << 16 | 2u << 8 | LS_TRANSPORT)
#define WC2_PAD      0x060FCFBCUL      /* port 1, active high (Start A C B = 0x0F00), written every field */
#define LIB_Q        8u                /* stats.queue: the pair of exchange k comes back at exchange k + LIB_Q */
#define SEAT_RUNS    8u                /* runs with the other console's slot before its seat is taken as known */
#define SEAT_ALONE   600u              /* runs whose bundles never carry the other console: it is gone */
#define SEAT_FIELDS  (3u * 3600u)      /* fields for the whole seat handshake */
#define GONE_RUNS    30u               /* runs in a row with the other console's slot idle: it left */
#define LEAVE_FIELDS 720u              /* leaving: the helper's RESET within 12 s (LS_STOP_S is 8 s), else SYSRES */

/* results and game types (net_api.h) */
#define LIB_NETWORK_GAME     2
#define LIB_LOCAL_GAME       0
#define LIB_SESSION_CLOSED   (-405)
#define LIB_MISMATCHED_SIZES (-713)

/* The glue reads these 32 bytes in this order: ten u16 counters, then three u32. */
struct lib_stats {
    u16 queue, rtt, size, rewinds, bad, empty, redials, overruns, parity, framing;
    u32 rx_bytes, tx_bytes, packets;
};

/* At lib + 0x200: the library's info record (the glue checks it lies in the library), and at lib + 0x226/0x227 the receive
 * ring indices the glue's masked-load drain watches (here the received byte count, twice: never full). */
struct lib_fixed {
    struct lib_stats stats;
    u8 pad[0x26 - sizeof(struct lib_stats)];
    volatile u8 widx, ridx;
};
_Static_assert(sizeof(struct lib_stats) == 32 && __builtin_offsetof(struct lib_stats, framing) == 18 &&
               __builtin_offsetof(struct lib_stats, rx_bytes) == 20 && __builtin_offsetof(struct lib_stats, packets) == 28,
               "the library's 32-byte info record");
__attribute__((section(".fixed"))) struct lib_fixed lib_fixed;

static struct ch C;
static struct seat Seat;
static u32 t_game, t_init, t_open, t_closed, t_seat, t_peer, t_sseed, t_xchg, t_gone, t_leave_at;
static volatile u32 t_active;      /* in a session */
static volatile u32 t_busy;        /* the main context is inside lsnet: the VBL task leaves the UART alone */
#define BUSY(v) do { __asm__ volatile("" : : : "memory"); t_busy = (v); __asm__ volatile("" : : : "memory"); } while (0)
volatile u32 t_fields;             /* VBL task calls */
static void (*t_errcb)(u32);

#ifdef LS_LEAVE_XYZ
static u32 t_let_go;                /* the last run's field X+Y+Z+Start was not held */
#endif

static void leave_start(void)
{
    if (!t_leave) {
        t_leave = 1;
        t_leave_at = t_fields;
    }
}

/* One run: our slot up, the run's bundle in, the other console's slot to the channel. A+B+C+Start held on our pad,
 * or the other console gone (its slot idle), is a leave: the helper then ends the game and resets the console. */
static void __attribute__((noinline)) run_once(void)
{
    if ((REG16(WC2_PAD) & LS_LEAVE) == LS_LEAVE) {
#ifdef LS_LEAVE_XYZ
        if (t_fields - t_let_go >= LS_LEAVE_FIELDS)
#endif
        leave_start();
    }
#ifdef LS_LEAVE_XYZ
    else
        t_let_go = t_fields;
#endif
    BUSY(1);
    run_begin(&C);
    if (!ls_have())
        ls_wait();
    run_end(&C, &Seat, t_peer);
    BUSY(0);
    t_gone = run_peer_idle(&Seat, t_peer) ? t_gone + 1 : 0;
    if (t_gone >= GONE_RUNS)
        leave_start();
}

/* the library's init call: a network game when the front end left a 2-seat transport START; the seat comes from the bundles. */
static u32 x_init(void)
{
    u32 seed, st, t0;

    if (t_init)
        return t_game;
    t_init = 1;
    t_sseed = MAILBOX[0];
    seed = MAILBOX[1];
    MAILBOX[0] = MAILBOX[1] = 0;                /* a reset must not find it again */
    t_game = LIB_LOCAL_GAME;
    if (seed != START_SEED || !ls_take_seed(seed))
        return t_game;
    ch_init(&C);
    BUSY(1);
    ls_arm();
    BUSY(0);
    t_active = 1;
    t0 = t_fields;
    while ((st = run_seat(&Seat, SEAT_RUNS)) == SEAT_UNKNOWN) {
        if ((!Seat.masks && S.run >= SEAT_ALONE) || t_fields - t0 >= SEAT_FIELDS)
            ls_sysres();                        /* the glue's watchdog is not armed yet: never wait here for good */
        run_once();
    }
    if (st == SEAT_WATCHER) {                   /* this game has no watching console */
        t_active = 0;
        return t_game;
    }
    t_seat = st;
    t_peer = st ^ 1u;
    t_game = LIB_NETWORK_GAME;
    return t_game;
}

static u32 x_master(void)
{
    return t_game == LIB_NETWORK_GAME && t_seat == 0;
}

static u32 x_open(u32 size, u32 rate)
{
    (void)rate;                                 /* the glue paces its own calls */
    if (t_game != LIB_NETWORK_GAME)
        return (u32)LIB_SESSION_CLOSED;
    if (size != CH_W)
        return (u32)LIB_MISMATCHED_SIZES;
    t_open = 1;
    return 0;
}

/* the data exchange call: our packet k goes in, the pair of exchange k - LIB_Q comes back (before that, the pair of
 * exchange 0: the old library primed its queue with each side's first packet). Blocks until the other's packet is here. */
static u32 x_exchange(u32 local, u32 m, u32 s)
{
    u32 k = C.count;

    if (!t_open || t_closed)
        return (u32)LIB_SESSION_CLOSED;
    while (!ch_room(&C))
        run_once();
    ch_put(&C, (const u8 *)local);
    t_xchg++;
    run_once();
    k = k < LIB_Q ? 0 : k - LIB_Q;
    while (!ch_ready(&C, k))
        run_once();
    ch_pair(&C, k, t_seat == 0, (u8 *)m, (u8 *)s);
    return 0;
}

static u32 x_info(void)
{
    struct lib_stats *i = &lib_fixed.stats;

    i->queue = LIB_Q;
    i->rtt = (u16)((C.lat << 1) + 2);
    i->size = CH_W;
    i->rewinds = (u16)C.rewinds;
    i->bad = S.aux[LS_RX_BAD];
    i->empty = S.aux[LS_STALLS];
    i->overruns = (u16)S.ovr;
    i->rx_bytes = S.rxn;
    i->tx_bytes = S.txn;
    i->packets = t_xchg;
    return (u32)i;
}

static u32 x_errcb(u32 cb)
{
    t_errcb = (void (*)(u32))cb;
    return 0;
}

/* The other V-Blank edge, before the game's handler: the field's second read. */
void ls_vbl_core(void)
{
    if (t_active && !t_busy)
        ls_vbl_read2();
}

/* XBVBLTask, every field: the FIFO is read and the up queue drains (the helper's pacing assumes a read a field),
 * unless the main context is inside lsnet. No keepalive: the helper's quiet rules arm only after a hook's first. */
static u32 x_vbl(void)
{
    static u32 vec;

    t_fields++;
    if (t_active && !t_busy) {
        if (!vec)                               /* the glue may call this at either edge: chain the other, once */
            vec = REG16(TVSTAT) & 8 ? LS_VEC_VBLANK_OUT : LS_VEC_VBLANK_IN;
        ls_vbl_chain(vec);
        ls_rx();
        lib_fixed.widx = lib_fixed.ridx = (u8)S.rxn;
    }
    if (t_leave && t_fields - t_leave_at >= LEAVE_FIELDS)
        ls_sysres();
    return 0;
}

static u32 x_close(void)
{
    t_closed = 1;
    return 0;
}

/* After the session close (the glue's exchanged quit, both consoles past its END barrier): LEAD LS_LEAVING on every
 * packet, the held bundles stepped through, until the helper's RESET; the call gone or LEAVE_FIELDS: SYSRES. */
static void __attribute__((noreturn)) leave(void)
{
    u32 t1 = t_fields, spins = 0, again = 1;

    leave_start();
    BUSY(1);
    for (;;) {
        ls_rx();
        (void)run_leave(again);
        again = 0;
        if (!(ls_rd(LS_MSR) & 0x80) || t_fields - t_leave_at >= LEAVE_FIELDS)
            ls_sysres();
        if (t_fields - t1 >= 30u) {             /* say it again every 30 fields until the RESET */
            t1 = t_fields;
            again = 1;
        }
        if (++spins >= 0x40000u) {              /* the VBL task stopped (a masked caller): count polls instead */
            spins = 0;
            t_fields++;
        }
    }
}

/* After the session close: leave(). Otherwise (the glue's halter): DTR off, so the other console's helper ends the game;
 * this one keeps its halter screen for the photo. */
static u32 x_hangup(void)
{
    if (t_closed)
        leave();
    BUSY(1);
    LS_UART[16] = LS_UART[16] & 0xFE;           /* MCR: DTR off */
    LS_QUIRK = 0;
    t_active = 0;
    BUSY(0);
    return 0;
}

/* The glue's calls (net_api.h): results are `short`, sign-extended here as the glue expects. */
volatile u32 xb_lib_depth;
u8 xb_frontend_names[XB_FRONTEND_NAMES_SIZE] __attribute__((aligned(4), section(".data.xb_frontend_names")));

#define CALL(e) ({ u32 r_; xb_lib_depth++; r_ = (e); xb_lib_depth--; r_; })

s32 xb_init_net(void)
{
    return (s32)(CALL(x_init()) & 0xFFu);
}

s32 xb_local_is_master(void)
{
    return CALL(x_master()) != 0;
}

s32 xb_open_session(s32 size, s32 rate)
{
    return (s32)(s16)CALL(x_open((u32)size, (u32)rate));
}

s32 xb_exchange(const void *local, void *out_master, void *out_slave)
{
    return (s32)(s16)CALL(x_exchange((u32)local, (u32)out_master, (u32)out_slave));
}

s32 xb_close_session(void)
{
    return (s32)(s16)CALL(x_close());
}

const struct xb_info *xb_get_info(void)
{
    return (const struct xb_info *)CALL(x_info());
}

void xb_set_error_callback(xb_error_callback cb)
{
    (void)CALL(x_errcb((u32)cb));
}

void xb_vbl_task(void)
{
    (void)CALL(x_vbl());
}

void xb_hangup_modem(void)
{
    (void)CALL(x_hangup());
}

void xb_ready_to_exit(void)
{
    (void)CALL(x_hangup());
}

s32 xb_ptr_in_lib(const void *p, u32 len)
{
    u32 a = (u32)p, lo = (u32)XB_LIB_BASE;

    if (len > XB_LIB_SPAN || a < lo)
        return 0;
    return (a - lo) <= (XB_LIB_SPAN - len);
}
