/*
 * wc2_desync.h -- WarCraft II desync detection: pure logic (Task 7).
 *
 * Compiled twice from this one source: for the SH-2 by the port's hooks and
 * natively by host_test/desync_test.c (pinned gcc:14). No hardware access,
 * no libc, no halts of its own (the caller halts); freestanding rules of
 * glue/DESIGN.md (no '/', '%', variable shifts, signed right shifts, struct
 * copies, no multiply: these run inside game-called hooks, D25). u32 is
 * 64-bit on the host, so every 32-bit result is masked.
 *
 * Saturn facts below are [S7] = static, Task 7a session, sh2dis over the
 * original 1.BIN (base 0x06004000); tests/test_wc2_desync.py re-derives each
 * address, pool word and sole PC-relative loader from the bytes. PSX names
 * come from docs/wc2/psx-net-spec.md (reference only).
 *
 * WHAT THE GAME REALLY DOES ON SATURN [S7]
 *  - _rotl 0x06045DF0 returns r0 = -1 for any non-zero shift (the rotated
 *    value stays in r1; the PSX source's _rotl has no return on that path).
 *  - Header checksum (+4..+5): every byte does lSum = _rotl(lSum ^ b, 3) =
 *    0xFFFFFFFF, and the fold (lSum >> 16) ^ lSum stores 0x0000. So it is 0
 *    for EVERY message on both consoles (R1.6). validate_msg 0x06044EE4
 *    still rejects a received message whose +4..+5 is not 0, so anything the
 *    glue synthesises must carry 0 there (= wc2ds_sat_checksum). It carries
 *    no information; the glue must not use it as an integrity check.
 *  - debug_fix_seed 0x06027570 (the "per-unit checksum" of findings-06):
 *    every _rotl call resets the accumulator to -1, the glStone loop ends at
 *    -1, swap.w/exts.w/xor gives 0, so gbGameExtraSync 0x060D2C3B is ALWAYS
 *    0. And the call is skipped anyway: dpacket_check_sync 0x060276D4 calls
 *    it only if gbDropOnSyncErr 0x060D2C38 is 0, and the shipped image
 *    initialises that flag to 1 (only the "allowsync" cheat string toggles it,
 *    0x0601115A).
 *  - So the per-turn sync byte +7, stamped by net_send_msg_all 0x060449E0 as
 *    (sglGameSeed.lo & 0x7F) ^ (gbGameExtraSync & 0x7F) | sgbSyncBit, is the
 *    net_rand LCG's low 7 bits (seed * 0x015A4E35 + 1, 0x06044544) plus the
 *    valid bit. The low 7 bits of that LCG have period 128: two consoles
 *    differ iff their net_rand call counts differ by d with d mod 128 != 0.
 *    A state difference that never changes the call count is invisible.
 *  - With gbDropOnSyncErr = 1, a mismatch in check_sync_values 0x060457EC
 *    does NOT start 0xFE: it converts the other node into an abort (drop),
 *    so each console drops the other and both see "Outcome Victory!". The
 *    0xFE / dialog / fatal path (R1.6) is reachable only with the flag at 0.
 *
 * WHAT THIS HEADER GIVES THE PORT
 *  1. A sync-byte monitor fed by the NET_DRIVER (pfnWrite: wc2ds_on_local;
 *     each whole message deframed from the peer: wc2ds_on_peer). It pairs
 *     the two streams by extended sequence number and compares +7 where both
 *     carry the valid bit, before the game's own gather ever reads them.
 *  2. wc2ds_gather_check: the predicate of check_sync_values for the 2-node
 *     session, for a pre-call hook on that function (sees the sequence
 *     mismatch the monitor cannot).
 *  3. DETAIL encoding for the proposed halter code WC2DS_E_DESYNC.
 *  4. A corrected state hash (wc2ds_state_hash + wc2ds_fold7) that a hook
 *     can write into gbGameExtraSync, so +7 carries real game state: any
 *     single-bit difference in a hashed field changes the 7-bit value. It
 *     puts a value into the stamp the stock game never produces, which is
 *     why R2.2 rules it in behind a port flag, WC2DS_HHASH, on by default;
 *     a build with -DWC2DS_HHASH=0 compiles this one path out entirely (the
 *     rest of this header -- the monitor, H-GATHER, the backstops, the
 *     check-word -- is unaffected). Kept on only if Task 9's two-console
 *     runs with different inputs show no halts and stay within the PACE
 *     limit; see the Task 7a report.
 *  5. The check-word policy by phase (xb_port.check_word).
 */
#ifndef WC2_DESYNC_H
#define WC2_DESYNC_H

#include "xb_types.h"

/* ---- Saturn 1.BIN addresses [S7] ---------------------------------- */
#define WC2DS_A_ROTL             0x06045DF0UL  /* _rotl(num, sh): -1 for sh != 0 */
#define WC2DS_A_FIX_SEED         0x06027570UL  /* debug_fix_seed: writes 0 */
#define WC2DS_A_FIX_SEED_POOL    0x06027778UL  /* loader 0x060276E8 (in dpacket_check_sync) */
#define WC2DS_A_CHECK_SYNC       0x060276D4UL  /* dpacket_check_sync */
#define WC2DS_A_CHECK_SYNC_POOL  0x06024270UL  /* loader 0x060241EC (packet_dispatch entry) */
#define WC2DS_A_NETSEND          0x0600795CUL  /* netsend_msg(type) */
#define WC2DS_A_FE_SEND_POOL     0x06027794UL  /* loader 0x0602775A: netsend_msg(0xFE) */
#define WC2DS_A_GOT_SYNC_START   0x06027798UL  /* dpacket_got_sync_start: sgbStartSync = 1 */
#define WC2DS_A_FE_RECV_POOL     0x06024828UL  /* loader 0x060246A8 (dispatcher case 0xFE) */
#define WC2DS_A_DISPATCH_TBL     0x060244A8UL  /* s16 offsets, index type - 1 */
#define WC2DS_A_START_SYNCING    0x06027444UL  /* start_syncing: marker spin, dialog, fatal */
#define WC2DS_A_SYNC_START_POOL  0x06027784UL  /* loader 0x06027704 */
#define WC2DS_A_MODAL_POOL       0x0602754CUL  /* loader 0x060274C2 -> modal_ok_dlg 0x060081F8 */
#define WC2DS_A_FATAL_SYNC_POOL  0x06027568UL  /* loader 0x060274FA -> app_fatal 0x06046124 */
#define WC2DS_A_SYNC_VALUES      0x060457ECUL  /* check_sync_values */
#define WC2DS_A_SYNC_VALUES_POOL 0x06045BDCUL  /* loader 0x06045B88 (get_all_player_msgs) */
#define WC2DS_A_GAME_EXTRA_SYNC  0x060D2C3BUL  /* u8 gbGameExtraSync */
#define WC2DS_A_DROP_ON_SYNC_ERR 0x060D2C38UL  /* u8 gbDropOnSyncErr */
#define WC2DS_IMG_DROP_ON_SYNC_ERR 1u          /* its initial value in the shipped image */
#define WC2DS_A_SYNC_ERR         0x060D2C39UL  /* u8 gbSyncErr */
#define WC2DS_A_START_SYNC       0x060CC600UL  /* u8 sgbStartSync (+1 sgbSyncRequest) */
#define WC2DS_A_GAME_SEED        0x060D8918UL  /* u32 sglGameSeed (stamp reads +3) */
#define WC2DS_A_SYNC_BIT         0x060E59D1UL  /* u8 sgbSyncBit */
#define WC2DS_A_LOCAL_ID         0x060D891CUL  /* u8 sgbLocalID */
#define WC2DS_A_MSG_TBL          0x060E9DD8UL  /* gMsgTbl[8], stride WC2DS_MSG_STRIDE */
#define WC2DS_MSG_STRIDE         0x00D0u
#define WC2DS_A_NET_NODES        0x060D8930UL  /* sgNetNodes[8]: +0 bState (2 = N_VALID) */
#define WC2DS_NODE_STRIDE        0x1A14u
#define WC2DS_NODE_VALID         2u
#define WC2DS_A_UNITS_PTR        0x060EBDF0UL  /* u32 -> unit table */
#define WC2DS_UNIT_STRIDE        0x9Cu
#define WC2DS_UNIT_N             600u
#define WC2DS_A_ENEMY_TBL        0x060D5938UL  /* gEnemyTbl, 256 B */
#define WC2DS_ENEMY_LEN          256u
#define WC2DS_A_STONE            0x060D5644UL  /* glStone[8], u32 */
#define WC2DS_STONE_LEN          32u
#define WC2DS_A_LUMBER           0x060D5604UL  /* glLumber[8], u32 (Task 7c: bldg_add_resources 0x0600AF0C) */
#define WC2DS_A_OIL              0x060D5684UL  /* glOil[8], u32 (same; bldg.c:52-67 order stone, lumber, oil) */
#define WC2DS_RES_LEN            32u
#define WC2DS_A_SELECTED         0x060F60D8UL  /* gSelected[8][16] TUnit * (RC U1: PM_SELECT 0x0602471A, deselect_unit) */
#define WC2DS_SEL_LEN            512u
#define WC2DS_CSUM_SEED          0x0144u       /* APP_SIG + NETWORK_VERSION */
#define WC2DS_LCG_MUL            0x015A4E35UL  /* net_rand */

/* unit fields debug_fix_seed XORs (offsets [S7]) */
#define WC2DS_U_PIX_X    0u     /* u16 */
#define WC2DS_U_PIX_Y    2u     /* u16 */
#define WC2DS_U_MTX_X    16u    /* u16 */
#define WC2DS_U_MTX_Y    18u    /* u16 */
#define WC2DS_U_FLAGS    22u    /* u16, bit 0 = free slot (skipped) */
#define WC2DS_U_AIFLAGS  24u    /* u16 */
#define WC2DS_U_HP       26u    /* u16 */
#define WC2DS_U_TYPE     31u    /* u8 */
#define WC2DS_U_MASKED   32u    /* u8, fog: excluded (WC2DS_HASH_FOG) */
#define WC2DS_U_VISMASK  33u    /* u8, fog: excluded (WC2DS_HASH_FOG) */
#define WC2DS_U_CLASS    34u    /* u8 */
#define WC2DS_U_OWNER    36u    /* u8 */
#define WC2DS_U_CURACT   38u    /* u8 */
#define WC2DS_U_NEXTACT  39u    /* u8 */
/* 0: the two fog / visibility bytes are NOT hashed. Whether the game keeps
 * them identical on both consoles is unverified (they may be computed for
 * the local player only); hashing a per-console field would halt every
 * match. The whole mask map (debug_fix_seed also XORs it) is excluded for
 * the same reason. A paired run with different inputs may re-admit them. */
#define WC2DS_HASH_FOG   0

/* ---- NET_MSG header (spec §3.1; Saturn ring rows match) ------------- */
#define WC2DS_OFF_LEN    0u
#define WC2DS_OFF_FROM   1u
#define WC2DS_OFF_SEQ    3u
#define WC2DS_OFF_CSUM   4u
#define WC2DS_OFF_TYPE   6u
#define WC2DS_OFF_SYNC   7u
#define WC2DS_SYNC_VALID 0x80u
#define WC2DS_T_INVALID  0x00u
#define WC2DS_T_REQUEST  0x02u  /* +3 = the requested seq, not the sender's */
#define WC2DS_T_NOTFOUND 0x03u

/* ---- halter --------------------------------------------------------- */
/* Proposed code: WC2_CODE(0x25) = XB_PORT_CODE(0x5725) -- "FD25-class" for
 * this port (the glue's own FFFFFD25 is the pad-frame check, unused here).
 * DETAIL = kind << 24 | seq8 << 16 | DIAL byte << 8 | WAIT byte. Ordered by
 * role, so a matching pair of photos shows the SAME DETAIL on both. For
 * K_GSEQ the two low bytes are the two sequence numbers and seq8 is 0. */
#define WC2DS_E_DESYNC   0xD6015725UL
#define WC2DS_K_MON        1u   /* monitor: both valid, same seq, +7 differs */
#define WC2DS_K_DUP        2u   /* monitor: a re-received seq changed its +7 */
#define WC2DS_K_GATHER     3u   /* gather pre-check: what check_sync_values flags */
#define WC2DS_K_GSEQ       4u   /* gather pre-check: the two sequences differ */
#define WC2DS_K_FE_SEND    5u   /* the game is about to send 0xFE (need_sync) */
#define WC2DS_K_FE_RECV    6u   /* a 0xFE arrived (the peer's game saw a desync) */
#define WC2DS_K_SYNC_START 7u   /* start_syncing reached by any route */

/* N: with at most 1 command per 4 turns per console and at most 10 turns of
 * line delay, a one-bit difference in a hashed field halts within this many
 * turns (host-test model: first both-valid pair + stamp lag + delay). Not a
 * hardware measurement; a console that sends a command EVERY turn never
 * carries a valid bit, so no bound holds for it. */
#define WC2DS_N_TURNS    64u

#define WC2DS_ROLE_WAIT  0u
#define WC2DS_ROLE_DIAL  1u

/* ---- monitor -------------------------------------------------------- */
/* Ring per stream. Lag bound (derived from the lockstep: a turn needs the
 * peer's message, at most 26 queued commands + 2 refills): |local - peer| is
 * ~30 sequences; 128 leaves a 4x margin. */
#define WC2DS_RING       128u
#define WC2DS_EXT_BASE   0x100u
#define WC2DS_R_OK       0u
#define WC2DS_R_MISMATCH 1u
#define WC2DS_R_DUP      2u

#define WC2DS_PH_SETUP   0u
#define WC2DS_PH_MATCH   1u
#define WC2DS_PH_POST    2u
#define WC2DS_PH_REMATCH 3u

#define WC2DS_CW_SALT    0x57C2D35CUL
#define WC2DS_PAIR_SALT  0x9E3779B9UL

struct wc2ds_slot {
    u32 ext;                /* extended seq held here */
    u8  byte;               /* its +7 */
    u8  used;
    u8  done;               /* compared with the other stream */
    u8  pad;
};

struct wc2ds_side {
    u32 last;               /* highest extended seq seen */
    struct wc2ds_slot s[WC2DS_RING];
};

struct wc2ds {
    u32 role, phase, session, seed;
    struct wc2ds_side loc, peer;
    u32 agreed, agreed_max, agreed_byte, acc;  /* ledger of equal valid pairs */
    u32 compared, valid_pairs, dups, stale, blind, skipped, csum_nz;
    u32 mm_kind, mm_ext, mm_local, mm_peer;    /* first mismatch */
};

#define WC2DS_ROTL1(x) ((((x) << 1) | ((x) >> 31)) & 0xFFFFFFFFUL)
#define WC2DS_ROTL8(x) ((((x) << 8) | ((x) >> 24)) & 0xFFFFFFFFUL)

/* Non-linear (additions carry): a linear xorshift would let the two ledger
 * terms of the MATCH word cancel each other's dependence on the byte. Bob
 * Jenkins' 6-shift integer hash, shifts and adds only (no multiply). */
static inline u32 wc2ds_mix(u32 h)
{
    h &= 0xFFFFFFFFUL;
    h = ((h + 0x7ED55D16UL) + (h << 12)) & 0xFFFFFFFFUL;
    h = (h ^ 0xC761C23CUL) ^ (h >> 19);
    h = ((h + 0x165667B1UL) + (h << 5)) & 0xFFFFFFFFUL;
    h = ((h + 0xD3A2646CUL) ^ (h << 9)) & 0xFFFFFFFFUL;
    h = ((h + 0xFD7046C5UL) + (h << 3)) & 0xFFFFFFFFUL;
    h = (h ^ 0xB55A4F09UL) ^ (h >> 16);
    return h & 0xFFFFFFFFUL;
}

static inline void wc2ds_side_reset(struct wc2ds_side *s, u32 s0)
{
    xb_zero(s, sizeof *s);
    s->last = WC2DS_EXT_BASE + (s0 & 0xFFu) - 1u;
}

static inline void wc2ds_init(struct wc2ds *d, u32 role, u32 seed)
{
    xb_zero(d, sizeof *d);
    d->role = role ? WC2DS_ROLE_DIAL : WC2DS_ROLE_WAIT;
    d->seed = seed & 0xFFFFFFFFUL;
    d->phase = WC2DS_PH_SETUP;
}

/* At the end of the session apply (wc2_session_online), both consoles at the
 * same lockstep point, with the S0 both passed to net_add_player. */
static inline void wc2ds_begin_match(struct wc2ds *d, u32 s0)
{
    wc2ds_side_reset(&d->loc, s0);
    wc2ds_side_reset(&d->peer, s0);
    d->agreed = d->agreed_max = d->agreed_byte = d->acc = 0;
    d->compared = d->valid_pairs = d->dups = d->stale = d->blind = d->skipped = d->csum_nz = 0;
    d->mm_kind = d->mm_ext = d->mm_local = d->mm_peer = 0;
    d->session = (d->session + 1u) & 0xFFFFFFFFUL;
    d->phase = WC2DS_PH_MATCH;
}

/* H-END (netgame_end_game wrap), before wc2_net_leave / xb_long_op_begin.
 * In-flight pairs of the match are still compared. */
static inline void wc2ds_end_match(struct wc2ds *d)
{
    if (d->phase == WC2DS_PH_MATCH)
        d->phase = WC2DS_PH_POST;
}

/* On the REMATCH verdict, until the next wc2ds_begin_match. */
static inline void wc2ds_rematch(struct wc2ds *d)
{
    d->phase = WC2DS_PH_REMATCH;
}

static inline u32 wc2ds_detail(u32 kind, u32 seq8, u32 local, u32 peer, u32 role)
{
    u32 dial = role == WC2DS_ROLE_DIAL ? local : peer;
    u32 wait = role == WC2DS_ROLE_DIAL ? peer : local;
    return ((kind & 0xFFu) << 24) | ((seq8 & 0xFFu) << 16) | ((dial & 0xFFu) << 8) | (wait & 0xFFu);
}

static inline u32 wc2ds_mm_detail(const struct wc2ds *d)
{
    return wc2ds_detail(d->mm_kind, d->mm_ext - WC2DS_EXT_BASE, d->mm_local, d->mm_peer, d->role);
}

/* ---- end-of-match outcome check (RC, final-review.md I-2) ------------- */
/* Turns whose messages carry orders have no valid +7 byte (the 7b blind
 * window), so a desync that starts in constant ordering and lasts to the end
 * of the match could still show VICTORY on both consoles. At H-END, after
 * the stream is left on the same pair and before the results long op, each
 * console sends wc2ds_outcome_word(its gwGameMode 0x060F682C) in one port
 * barrier (kind WC2DS_K_OUTCOME_BAR; check word compared, data not: the two
 * outcomes differ by design), and both decide from the returned pair (DIAL's
 * packet = xb_g.m, WAIT's = xb_g.s). Legal: one VICTORY (6) and one LOSS (7),
 * or a draw, LOSS on both (RC round 2, user decision: victory_multi_player tests
 * its own slot's loss first, so a simultaneous elimination ends 07/07 on both;
 * task-rc-review.md I-1). A double VICTORY and every other pair halts
 * D6015725, DETAIL = 08 00 <DIAL's mode> <WAIT's mode> on both. The other
 * ends never reach the barrier: an exchanged quit (pause menu, tray, reset,
 * A+B+C+Start) ends at wc2_quit inside the stream, and Surrender reaches it
 * as LOSS on the surrendering console and VICTORY (by the drop) on the peer. */
#define WC2DS_K_OUTCOME      8u
#define WC2DS_K_OUTCOME_BAR  0x6Bu         /* port barrier kind (0x60..0x6F; 0x69 align, 0x6A exit in use) */
#define WC2DS_OUT_MAGIC      0x4F550000UL  /* 'OU' in pad_a */
#define WC2DS_MODE_VICTORY   6u
#define WC2DS_MODE_LOSS      7u

static inline u32 wc2ds_outcome_word(u32 mode)
{
    return WC2DS_OUT_MAGIC | (mode & 0xFFFFu);
}

/* 0 = legal (one VICTORY + one LOSS, or LOSS on both); else the D6015725 DETAIL */
static inline u32 wc2ds_outcome_detail(u32 dial_word, u32 wait_word)
{
    u32 v = WC2DS_OUT_MAGIC | WC2DS_MODE_VICTORY, l = WC2DS_OUT_MAGIC | WC2DS_MODE_LOSS;
    if ((dial_word == v && wait_word == l) || (dial_word == l && wait_word == v) ||
        (dial_word == l && wait_word == l))
        return 0;
    return wc2ds_detail(WC2DS_K_OUTCOME, 0u, dial_word, wait_word, WC2DS_ROLE_DIAL);
}

static inline void wc2ds_agree(struct wc2ds *d, u32 e, u32 b)
{
    d->agreed = (d->agreed + 1u) & 0xFFFFFFFFUL;
    if (e >= d->agreed_max) {
        d->agreed_max = e;
        d->agreed_byte = b;
    }
    /* commutative: the two consoles meet the same pairs in different orders */
    d->acc = (d->acc + wc2ds_mix(e ^ ((u32)b << 24) ^ WC2DS_PAIR_SALT)) & 0xFFFFFFFFUL;
}

/* one message of one stream; other = the opposite stream */
static inline u32 wc2ds_feed(struct wc2ds *d, struct wc2ds_side *side, struct wc2ds_side *other_side,
                             const u8 *m, u32 is_local)
{
    struct wc2ds_slot *s, *o;
    struct wc2ds_slot *mine, *other;
    u32 t, seq8, dd, e, b;

    if (d->phase != WC2DS_PH_MATCH && d->phase != WC2DS_PH_POST)
        return WC2DS_R_OK;
    t = m[WC2DS_OFF_TYPE];
    if (t == WC2DS_T_INVALID || t == WC2DS_T_REQUEST || t == WC2DS_T_NOTFOUND) {
        d->skipped++;
        return WC2DS_R_OK;
    }
    if (!is_local && (m[WC2DS_OFF_CSUM] | m[WC2DS_OFF_CSUM + 1u]))
        d->csum_nz++;                   /* the game will drop it (validate_msg) */
    seq8 = m[WC2DS_OFF_SEQ];
    b = m[WC2DS_OFF_SYNC];
    dd = (seq8 - side->last) & 0xFFu;   /* signed 8-bit delta, as the game's */
    e = side->last + dd;
    if (dd & 0x80u)
        e -= 0x100u;
    e &= 0xFFFFFFFFUL;
    s = &side->s[e & (WC2DS_RING - 1u)];
    if (s->used && s->ext == e) {       /* a resend of a seq we already hold */
        d->dups++;
        return s->byte == b ? WC2DS_R_OK : WC2DS_R_DUP;
    }
    if (e + WC2DS_RING <= side->last) { /* older than the ring: cannot pair */
        d->stale++;
        return WC2DS_R_OK;
    }
    s->ext = e;
    s->byte = (u8)b;
    s->used = 1;
    s->done = 0;
    if (e > side->last)
        side->last = e;
    o = &other_side->s[e & (WC2DS_RING - 1u)];
    if (!o->used || o->ext != e) {
        if (other_side->last >= e && other_side->last - e < 0x80000000UL)
            d->blind++;                 /* the counterpart was evicted unseen */
        return WC2DS_R_OK;
    }
    mine = is_local ? s : o;
    other = is_local ? o : s;
    s->done = o->done = 1;
    d->compared++;
    if (!(mine->byte & other->byte & WC2DS_SYNC_VALID))
        return WC2DS_R_OK;
    d->valid_pairs++;
    if (mine->byte != other->byte) {
        if (!d->mm_kind) {
            d->mm_kind = WC2DS_K_MON;
            d->mm_ext = e;
            d->mm_local = mine->byte;
            d->mm_peer = other->byte;
        }
        return WC2DS_R_MISMATCH;
    }
    wc2ds_agree(d, e, b);
    return WC2DS_R_OK;
}

/* pfnWrite: every message the game writes (before it leaves this console). */
static inline u32 wc2ds_on_local(struct wc2ds *d, const u8 *m)
{
    u32 r = wc2ds_feed(d, &d->loc, &d->peer, m, 1u);
    if (r == WC2DS_R_DUP && !d->mm_kind) {
        d->mm_kind = WC2DS_K_DUP; d->mm_ext = d->loc.last; d->mm_local = m[WC2DS_OFF_SYNC]; d->mm_peer = 0;
    }
    return r;
}

/* every whole message deframed from the peer's stream */
static inline u32 wc2ds_on_peer(struct wc2ds *d, const u8 *m)
{
    u32 r = wc2ds_feed(d, &d->peer, &d->loc, m, 0u);
    if (r == WC2DS_R_DUP && !d->mm_kind) {
        d->mm_kind = WC2DS_K_DUP; d->mm_ext = d->peer.last; d->mm_local = 0; d->mm_peer = m[WC2DS_OFF_SYNC];
    }
    return r;
}

/* ---- RX ring walk (Task 7b): the peer half of the monitor -------------- */
/* The NET_DRIVER observer slot on_peer (wc2_net.h) runs after every stream
 * pair wc2_net_pair accepted; the whole peer messages it completed are then in
 * the RX ring (wc2_net.h: free-running write index wr, ring index & mask,
 * messages contiguous, byte 0 = bMsgLen 8..208). Feeds every message from
 * *cur to wr to wc2ds_on_peer, at the deframer, not at pfnRead, so the ledger
 * holds every peer message even after a leave. A rebuilt stream
 * (wc2_net_setup zeroes the write index) is seen as wr - cur beyond the ring
 * and restarts the cursor at 0. At most ring/8 messages per call (bounded
 * even on a corrupt length byte). Returns the first non-OK monitor result
 * (the caller halts with wc2ds_mm_detail), else WC2DS_R_OK. */
static inline u32 wc2ds_rx_walk(struct wc2ds *d, const volatile u8 *ring, u32 mask, u32 *cur, u32 wr)
{
    u8 h[8];
    u32 c = *cur, len, i, r, n = (mask + 1u) >> 3;

    if (((wr - c) & 0xFFFFFFFFUL) > mask + 1u)
        c = 0;
    while (c != wr && n) {
        n--;
        len = ring[c & mask];
        if (len < 8u || len > ((wr - c) & 0xFFFFFFFFUL)) {
            c = wr;                         /* not a message boundary: resync at wr */
            break;
        }
        for (i = 0; i < 8u; i++)
            h[i] = ring[(c + i) & mask];
        c = (c + len) & 0xFFFFFFFFUL;
        r = wc2ds_on_peer(d, h);
        if (r) {
            *cur = c;
            return r;
        }
    }
    *cur = c;
    return WC2DS_R_OK;
}

/* ---- drain before a desync halt (Task 7b, integration-rehearsal F9) ---- */
/* Measured (paired run desync_plant-2): the console that saw a mismatch
 * first halted at once while its peer did not yet hold this console's
 * message of that sequence; the peer was left on a dead link and showed a
 * library error, not D6015725. So the detector keeps the stream going until
 * the peer must hold THIS console's message of the mismatching sequence,
 * then WC2DS_DRAIN_EXTRA pairs for the peer's own drain.
 * Fix round 1 (task-7b-review.md I-1): the mark is the packet that carries
 * the LAST BYTE OF THAT MESSAGE (its TX end index noted at pfnWrite,
 * wc2ds_txend_*; the packet found in a log of (tag, TX read index after the
 * slice), wc2ds_txlog_*), not the end of the whole TX backlog: under order
 * traffic the backlog kept the detector draining past what its peer needed,
 * and the peer then had too few pairs left for its own drain.
 * Rule: this console has returned its own packet mark + q (exchange k hands
 * packet k to the library and returns pair k - q, lockstep.c; once the peer
 * has sent packet mark + q it has completed exchange mark + q - 1 and so
 * returned pair mark - 1: the gate proves that this console's packet `mark`
 * was handed over at least q exchanges ago -- one short of "the peer
 * returned pair mark"; the EXTRA pairs below absorb that), then ALWAYS
 * WC2DS_DRAIN_EXTRA more pairs, even when the rule already held at entry:
 * the peer's own drain needs them (re-review I-1b: an earlier "no drain if
 * it already held" shortcut left the peer blocked -> FFFFFE56 whenever the
 * two consoles' messages of the sequence sat q or more packets apart;
 * host check drain.two_console_uneven). 16-bit tags. */
#define WC2DS_DRAIN_EXTRA 8u
#define WC2DS_TXLOG       16u          /* power of two; > q + EXTRA */

/* TX end index (free-running wc2_net tx_wr after the write) per 8-bit
 * sequence; 0 = unknown. REQUEST / NOTFOUND / INVALID reuse +3 and are not
 * the sender's sequence. */
static inline void wc2ds_txend_note(u32 *tab, const u8 *m, u32 tx_wr)
{
    u32 t = m[WC2DS_OFF_TYPE];
    if (t == WC2DS_T_INVALID || t == WC2DS_T_REQUEST || t == WC2DS_T_NOTFOUND)
        return;
    tab[m[WC2DS_OFF_SEQ]] = tx_wr & 0xFFFFFFFFUL;
}

/* the TX index past the last byte of this console's message seq8; unknown ->
 * tx_wr (everything written so far: the conservative pre-fix mark) */
static inline u32 wc2ds_txend_get(const u32 *tab, u32 seq8, u32 tx_wr)
{
    u32 e = tab[seq8 & 0xFFu];
    return e ? e : tx_wr;
}

struct wc2ds_txlog {
    u32 head, n;
    u32 tag[WC2DS_TXLOG], rd[WC2DS_TXLOG];
};

static inline void wc2ds_txlog_init(struct wc2ds_txlog *L)
{
    L->head = 0;
    L->n = 0;
}

/* after each exchange: the packet just sent (16-bit tag) took the TX stream
 * up to read index rd */
static inline void wc2ds_txlog_note(struct wc2ds_txlog *L, u32 tag, u32 rd)
{
    L->tag[L->head & (WC2DS_TXLOG - 1u)] = tag & 0xFFFFu;
    L->rd[L->head & (WC2DS_TXLOG - 1u)] = rd & 0xFFFFFFFFUL;
    L->head = (L->head + 1u) & 0xFFFFFFFFUL;
    if (L->n < WC2DS_TXLOG)
        L->n++;
}

/* the first logged packet whose slice reached `end` (oldest first; a message
 * older than the log gets the oldest logged tag, a later = conservative
 * mark). 0 = not sliced into any logged packet yet. */
static inline u32 wc2ds_txlog_tag(const struct wc2ds_txlog *L, u32 end, u32 *tag)
{
    u32 i, k, rd, hit = 0;
    for (i = 0; i < L->n; i++) {
        k = (L->head - L->n + i) & (WC2DS_TXLOG - 1u);
        rd = L->rd[k];
        if (((rd - end) & 0xFFFFFFFFUL) < 0x80000000UL) {
            *tag = L->tag[k];
            return 1;
        }
    }
    return hit;
}

struct wc2ds_drain {
    u32 marked, mark, after, calls;
};

static inline void wc2ds_drain_init(struct wc2ds_drain *x)
{
    x->marked = 0;
    x->mark = 0;
    x->after = 0;
    x->calls = 0;
}

/* Called once before the first drain exchange and after each one.
 * sliced/tag: the message's last byte is in sent packet `tag`; own_tag: this
 * console's tag in the last returned pair; q: the library queue depth.
 * Returns 1 = halt now. The caller bounds the whole drain (dead peer). */
static inline u32 wc2ds_drain_done(struct wc2ds_drain *x, u32 sliced, u32 tag, u32 own_tag, u32 q)
{
    u32 d;
    x->calls++;
    if (!x->marked) {
        if (!sliced)
            return 0;
        x->marked = 1;
        x->mark = tag & 0xFFFFu;
    }
    if (!x->after) {
        d = (own_tag - x->mark) & 0xFFFFu;
        if (d >= 0x8000u || d < q)
            return 0;
        x->after = 1;
        return 0;
    }
    if (x->after < WC2DS_DRAIN_EXTRA) {
        x->after++;
        return 0;
    }
    return 1;
}

/* ---- check word ------------------------------------------------------- */
/* Consumed only by glue barriers (rng_guard 0; in-match the glue packet's
 * check field carries stream bytes, wc2_net.h), and a barrier may run only
 * after wc2_net_leave (WC2_NF_FOREIGN otherwise). After a completed leave
 * both consoles hold both complete streams, so the agreed-pair ledger is
 * the same SET on both; it is summarised order-independently.
 *  SETUP / POST / REMATCH: match-independent (seed, session ordinal), and the
 *  same value in all three, so no barrier can sit on a phase edge.
 *  MATCH: also the game's agreed +7 bytes (count, highest seq and its byte,
 *  commutative sum). */
static inline u32 wc2ds_check_word(const struct wc2ds *d)
{
    u32 base = wc2ds_mix(d->seed ^ WC2DS_CW_SALT ^ d->session);
    if (d->phase != WC2DS_PH_MATCH)
        return base;
    return base ^ wc2ds_mix(d->agreed ^ WC2DS_ROTL8(d->agreed_max) ^ (d->agreed_byte << 24)) ^ d->acc;
}

/* ---- gather pre-check (hook on check_sync_values) ---------------------- */
/* The predicate of check_sync_values 0x060457EC for one other node, from
 * gMsgTbl after a complete gather [S7]: node not N_VALID -> ignore; sequence
 * differs -> error; peer without valid bit -> ignore; equal -> ignore; local
 * without valid bit -> ignore; else error. Returns 0 or a WC2DS_K_* kind. */
static inline u32 wc2ds_gather_check(const u8 *l, const u8 *p, u32 peer_state)
{
    if (peer_state != WC2DS_NODE_VALID)
        return 0;
    if (l[WC2DS_OFF_SEQ] != p[WC2DS_OFF_SEQ])
        return WC2DS_K_GSEQ;
    if (!(p[WC2DS_OFF_SYNC] & WC2DS_SYNC_VALID))
        return 0;
    if (!(l[WC2DS_OFF_SYNC] & WC2DS_SYNC_VALID))
        return 0;
    return l[WC2DS_OFF_SYNC] == p[WC2DS_OFF_SYNC] ? 0u : WC2DS_K_GATHER;
}

/* ---- Saturn models (R1.6) ---------------------------------------------- */
/* _rotl 0x06045DF0 as the Saturn binary executes it. */
static inline u32 wc2ds_sat_rotl(u32 x, u32 n)
{
    if (n == 0u)
        return x & 0xFFFFFFFFUL;
    return 0xFFFFFFFFUL;           /* r0 = loop counter, -1 at exit */
}

/* The header checksum as every Saturn site computes it (seed 0x144, rotl 3,
 * fold, low 16 bits): what a glue-synthesised message must carry at +4..+5. */
static inline u32 wc2ds_sat_checksum(const volatile u8 *m)
{
    u32 sum = WC2DS_CSUM_SEED, n = m[WC2DS_OFF_LEN], i;
    for (i = 0; i < n; i++) {
        u32 b = (i == WC2DS_OFF_CSUM || i == WC2DS_OFF_CSUM + 1u) ? 0u : m[i];
        sum = wc2ds_sat_rotl(sum ^ b, 3u);
    }
    return ((sum >> 16) ^ sum) & 0xFFFFu;
}

/* ---- corrected state hash (H-HASH): on by default, R2.2 --------------- */
/* "a port flag that is on by default" (R2.2). A build with -DWC2DS_HHASH=0
 * drops wc2ds_rd16/wc2ds_unit_step/wc2ds_state_hash/wc2ds_fold7 below
 * entirely: the port then leaves gbGameExtraSync at the game's own value
 * (0; debug_fix_seed never runs) and relies on H-GATHER plus the 0xFE /
 * sync-start backstops only. */
#ifndef WC2DS_HHASH
#define WC2DS_HHASH      1
#endif

#if WC2DS_HHASH
static inline u32 wc2ds_rd16(const volatile u8 *p)
{
    return ((u32)p[0] << 8) | p[1];
}

/* Linear: XOR of fields at fixed shifts, one rotation per unit / byte. Any
 * single-bit change of a hashed field flips exactly one bit of the result,
 * and wc2ds_fold7 maps every bit to exactly one of 7 output bits. */
static inline u32 wc2ds_unit_step(u32 h, const volatile u8 *u)
{
    if (wc2ds_rd16(u + WC2DS_U_FLAGS) & 1u)
        return h;
    h = WC2DS_ROTL1(h);
    h ^= (u32)u[WC2DS_U_TYPE] << 24;
    h ^= wc2ds_rd16(u + WC2DS_U_MTX_X);
    h ^= wc2ds_rd16(u + WC2DS_U_MTX_Y) << 16;
    h ^= wc2ds_rd16(u + WC2DS_U_PIX_X) << 8;
    h ^= wc2ds_rd16(u + WC2DS_U_PIX_Y) << 4;
    h ^= wc2ds_rd16(u + WC2DS_U_AIFLAGS) << 12;
    h ^= wc2ds_rd16(u + WC2DS_U_HP) << 2;
    h ^= (u32)u[WC2DS_U_CLASS] << 20;
    h ^= (u32)u[WC2DS_U_OWNER] << 6;
    h ^= (u32)u[WC2DS_U_CURACT] << 10;
    h ^= (u32)u[WC2DS_U_NEXTACT] << 14;
#if WC2DS_HASH_FOG
    h ^= (u32)u[WC2DS_U_MASKED] << 18;
    h ^= (u32)u[WC2DS_U_VISMASK] << 22;
#endif
    return h & 0xFFFFFFFFUL;
}

/* units: n_units records of WC2DS_UNIT_STRIDE; enemy: WC2DS_ENEMY_LEN bytes;
 * stone: WC2DS_STONE_LEN bytes (glStone[8] as stored, big-endian); lumber,
 * oil: WC2DS_RES_LEN bytes each (glLumber[8], glOil[8]; Task 7c, so a fork
 * confined to lumber or oil also moves the hash); sel: WC2DS_SEL_LEN bytes
 * (gSelected[8][16]; RC U1, unit-ui-write-audit.md §3 gate 4: written only by
 * PM_SELECT, the load-time select_init and simulation-side deselects, all on
 * both consoles, so a selection fork halts at once). */
static inline u32 wc2ds_state_hash(const volatile u8 *units, u32 n_units,
                                   const volatile u8 *enemy, const volatile u8 *stone,
                                   const volatile u8 *lumber, const volatile u8 *oil,
                                   const volatile u8 *sel)
{
    u32 h = 0, i, n_left = n_units;
    const volatile u8 *u = units;
    while (n_left) {
        h = wc2ds_unit_step(h, u);
        u += WC2DS_UNIT_STRIDE;
        n_left--;
    }
    for (i = 0; i < WC2DS_ENEMY_LEN; i++)
        h = WC2DS_ROTL1(h) ^ enemy[i];
    for (i = 0; i < WC2DS_STONE_LEN; i++)
        h = WC2DS_ROTL1(h) ^ stone[i];
    for (i = 0; i < WC2DS_RES_LEN; i++)
        h = WC2DS_ROTL1(h) ^ lumber[i];
    for (i = 0; i < WC2DS_RES_LEN; i++)
        h = WC2DS_ROTL1(h) ^ oil[i];
    for (i = 0; i < WC2DS_SEL_LEN; i++)
        h = WC2DS_ROTL1(h) ^ sel[i];
    return h & 0xFFFFFFFFUL;
}

/* 32 -> 7 bits; bit i lands on output bit i mod 7 (chunks of 7). The stock
 * fold (h ^= h >> 16; h ^= h >> 8; byte) then & 0x7F would drop bit 7. */
static inline u32 wc2ds_fold7(u32 h)
{
    h &= 0xFFFFFFFFUL;
    h = h ^ (h >> 7) ^ (h >> 14) ^ (h >> 21) ^ (h >> 28);
    return h & 0x7Fu;
}
#endif /* WC2DS_HHASH */

#endif /* WC2_DESYNC_H */
