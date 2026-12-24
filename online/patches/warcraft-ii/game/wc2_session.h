/*
 * wc2_session.h -- WarCraft II: the session end-state plan (Task 3), pure.
 *
 * Compiled for the SH-2 by port.c (which executes the plan) and natively by
 * host_test/session_test.c (which checks it on a memory model). No hardware
 * access; freestanding rules of glue/DESIGN.md (no '/', '%', variable shifts,
 * struct copies).
 *
 * What it encodes: docs/wc2/saturn-map.md §2.3 (row A, adapted to the hook
 * point R1.1.4 = the netgame_setup_players pool literal 0x06015D38, i.e.
 * AFTER map_load_1), on top of the psx-net-spec §2.5 checklist. Order:
 *   1. netgame_init(1) 0x0600893C        (provider 1 = wc2_net_vtable through
 *      pool 0x06044770): gbMultiPlayer = (q0 = 2) > 1, gPlayers reset with
 *      bNetNode = i, gbLocalPlayer = 8, seed 0, bPktSpeedNdx = 0 [S]
 *   2. gPlayers[0].bState = gPlayers[1].bState = 1 (NPS_VALID) 0x002B7758,
 *      stride 0x24 -- no VALID entry = instant Defeat (saturn-map §2.2) [M]
 *   3. net_add_player(addr(slot 0), 0, S0), net_add_player(addr(slot 1), 1,
 *      S0) 0x060448B8 -- same order and same S0 = 0 on both consoles; slot 0
 *      is the DIAL console's address, slot 1 the WAIT console's (spec §2.5
 *      row 4: the node whose address equals gLocalAddr becomes local)
 *   4. gbLocalPlayer 0x060D57A8 = local slot (DIAL 0, WAIT 1); gbHumanPlayers
 *      0x060D57AA = 2
 *   5. gScenario.wSlotUse 0x002B7BCC = 0 (no computers)
 *   6. gOptions.speed 0x002B7888 = speed << 5 (equal on both, spec row 14)
 *   7. net_srand(seed, WC2_SRAND_ID) 0x06044520 with the DIAL console's seed
 *      (after netgame_init, which zeroes it)
 *   8. bPktSpeedNdx 0x060F60C1 = pkt (after netgame_init, which writes 0 at
 *      0x0600899C) -- R1.3: row 4 = 12 game loops per net turn at speed 6
 *   (Task 4b, review M1) gOwnerTypeTbl[0] = gOwnerTypeTbl[1] = 5
 *   (C_EITHER_PREFER_HUMAN) 0x060D5744, written identically on both consoles
 *   after netgame_init; setup_network_new then makes both VALID slots C_PLAYER
 * Races (Task 4b blocker 2): 0 Human, 1 Orc or 2 map default per slot are
 * accepted. They are NOT written here: gSideTbl must be written before
 * map_load_1 (saturn-map §2.3), which the setup handshake does (wc2_setup.h
 * wc2su_writes / wc2su_pre_writes); port.c checks after map_load_1 that they
 * survived (wc2su_sides_ok). The speed is the merged host speed.
 *
 * Also here: the span checksum of carried obligation (a) (Task 1 review I2),
 * so the Python gate can mirror it exactly.
 */
#ifndef WC2_SESSION_H
#define WC2_SESSION_H

#include "xb_types.h"

/* Saturn addresses (docs/wc2/saturn-map.md §2.1, [S]/[M] there) */
#define WC2_A_NETGAME_INIT   0x0600893CUL
#define WC2_A_NET_ADD_PLAYER 0x060448B8UL
#define WC2_A_NET_SRAND      0x06044520UL
#define WC2_A_GPLAYERS       0x002B7758UL
#define WC2_GPLAYER_STRIDE   0x24u
#define WC2_A_LOCAL_PLAYER   0x060D57A8UL
#define WC2_A_HUMAN_PLAYERS  0x060D57AAUL
#define WC2_A_MULTIPLAYER    0x060C87FAUL
#define WC2_A_SLOTUSE        0x002B7BCCUL   /* gScenario 0x002B7BC8 + 4, u16 */
#define WC2_A_SPEED          0x002B7888UL   /* gOptions.speed, u32 = idx << 5 */
#define WC2_A_PKT_SPEED      0x060F60C1UL   /* gGameInfo.bPktSpeedNdx, u8 */
#define WC2_A_LOCAL_ADDR     0x060F6730UL   /* gLocalAddr (filled by pfnGetLocalAddr) */
#define WC2_A_OWNERTYPE      0x060D5744UL   /* gOwnerTypeTbl[16] (u8) */
#define WC2_OWN_EITHER_H     5u             /* C_EITHER_PREFER_HUMAN (saturn-map §1) */

#define WC2_NET_PROVIDER     1u    /* net_init case 1 -> pool 0x06044770 */
#define WC2_SRAND_ID         4u    /* rand-position counter id (PSX chatroom()
                                      uses 0x04 for the start seed) */
#define WC2_S0               0u    /* start sequence, both nodes, both consoles */
#define WC2_RACE_MAP         2u    /* NEUTRAL: keep the map's side */

/* Task 3 fixed setup (temporary; Task 4 replaces it with the setup screen) */
#define WC2_FIX_MAP          8u    /* battle_1 "One on One - Even Armies", owners 05 05 */
#define WC2_FIX_SPEED        6u    /* gOptions.speed index; measured default 0xC0 */
#define WC2_FIX_PKT          4u    /* sbPktTicks row 4: 12 loops/turn at speed 6 */

#define WC2_OP_W8      1u
#define WC2_OP_W16     2u
#define WC2_OP_W32     3u
#define WC2_OP_NETINIT 4u   /* netgame_init(val) */
#define WC2_OP_ADD     5u   /* net_add_player(addr of console `who`, slot = addr, seq = val) */
#define WC2_OP_SRAND   6u   /* net_srand(val, addr) */

#define WC2_ADDR_LOCAL 0u   /* ADD: gLocalAddr */
#define WC2_ADDR_PEER  1u   /* ADD: the driver's peer address */

struct wc2_op {
    u32 kind;
    u32 addr;      /* W*: address; ADD: slot; SRAND: id */
    u32 val;       /* W*: value; ADD: start sequence; SRAND: seed; NETINIT: provider */
    u32 who;       /* ADD: WC2_ADDR_LOCAL / WC2_ADDR_PEER */
};

struct wc2_opts {
    u32 seed;      /* the DIAL console's value, adopted at bring-up */
    u32 speed;     /* 0..6 */
    u32 pkt;       /* 0..15 */
    u32 race[2];   /* per slot: 0 Human, 1 Orc, 2 map default (validated only) */
};

#define WC2_PLAN_MAX 16u
#define WC2_PLAN_BAD 0u     /* refused (bad role / option): nothing to apply */

/* Local game slot: the DIAL console hosts slot 0, the WAIT console slot 1
 * (role as xb_g.role: 1 DIAL, 0 WAIT). */
static inline u32 wc2_local_slot(u32 role)
{
    return role ? 0u : 1u;
}

static inline void wc2_op_set(struct wc2_op *o, u32 kind, u32 addr, u32 val, u32 who)
{
    o->kind = kind; o->addr = addr; o->val = val; o->who = who;
}

/* Fills ops[0..n) in execution order; returns n, or WC2_PLAN_BAD. */
static inline u32 wc2_session_plan(u32 role, const struct wc2_opts *o, struct wc2_op *ops)
{
    u32 n = 0, local, s;

    if (role > 1u || o->speed > 6u || o->pkt > 15u ||
        o->race[0] > WC2_RACE_MAP || o->race[1] > WC2_RACE_MAP)
        return WC2_PLAN_BAD;
    local = wc2_local_slot(role);
    wc2_op_set(&ops[n++], WC2_OP_NETINIT, 0, WC2_NET_PROVIDER, 0);
    for (s = 0; s < 2u; s++)
        wc2_op_set(&ops[n++], WC2_OP_W8, WC2_A_GPLAYERS + WC2_GPLAYER_STRIDE * s, 1u, 0);
    for (s = 0; s < 2u; s++)
        wc2_op_set(&ops[n++], WC2_OP_W8, WC2_A_OWNERTYPE + s, WC2_OWN_EITHER_H, 0);
    for (s = 0; s < 2u; s++)
        wc2_op_set(&ops[n++], WC2_OP_ADD, s, WC2_S0,
                   s == local ? WC2_ADDR_LOCAL : WC2_ADDR_PEER);
    wc2_op_set(&ops[n++], WC2_OP_W8, WC2_A_LOCAL_PLAYER, local, 0);
    wc2_op_set(&ops[n++], WC2_OP_W8, WC2_A_HUMAN_PLAYERS, 2u, 0);
    wc2_op_set(&ops[n++], WC2_OP_W16, WC2_A_SLOTUSE, 0u, 0);
    wc2_op_set(&ops[n++], WC2_OP_W32, WC2_A_SPEED, o->speed << 5, 0);
    wc2_op_set(&ops[n++], WC2_OP_SRAND, WC2_SRAND_ID, o->seed, 0);
    wc2_op_set(&ops[n++], WC2_OP_W8, WC2_A_PKT_SPEED, o->pkt, 0);
    return n;
}

/* ---- span checksum (Task 1 review I2, carried into Task 3) ----
 * FNV-1a 32-bit (s = (s ^ byte) * 16777619, offset basis 0x811C9DC5) over
 * each range in order. A rotate-xor sum was rejected: its rotation has period
 * 32, so equal bytes 64 B apart cancel (measured: the 768-B test input summed
 * to the seed). sim/probes/wc2/session_gate.py mirrors it (span_sum). The
 * multiply uses MACL; every glue entry the game calls saves MACH/MACL
 * (wc2_abi.h). */
#define WC2_SPAN_SEED 0x811C9DC5UL
#define WC2_SPAN_PRIME 16777619UL

static inline u32 wc2_span_step(u32 s, const volatile u8 *p, u32 len)
{
    u32 i;
    for (i = 0; i < len; i++)
        s = ((s ^ p[i]) * WC2_SPAN_PRIME) & 0xFFFFFFFFUL;   /* u32 is 64-bit on host */
    return s;
}

#endif
