/*
 * wc2_setup.h -- WarCraft II: the online setup handshake (Task 4), pure.
 *
 * Compiled for the SH-2 by port.c (Task 4b) and natively by
 * host_test/setup_test.c. No hardware access, no glue calls; freestanding
 * rules of glue/DESIGN.md (no '/', '%', variable shifts, signed right shifts,
 * struct copies). No multiply either, so a game-called hook may call it
 * without the MACH/MACL save of wc2_abi.h.
 *
 * Design (spec D-2, D-5; plan Task 4, R1.2):
 *  - The DIAL console hosts the Custom Scenario screen: map, resources, units,
 *    terrain, and the game speed it has. Opponents is fixed (1 online player,
 *    gbComputerOpponents = 0). Each console picks only its own race.
 *  - On Start, DIAL's record goes to both consoles (xb_port_sync is DIAL-
 *    authoritative), WAIT's race word comes back through a non-comparing
 *    barrier (xb_g.s on both), both merge to the SAME record, hash it, and
 *    compare both hashes from the (xb_g.m, xb_g.s) pair: same verdict on both.
 *  - The scenario index is always forced; -1 (Start Game's random map, 2.BIN
 *    0x0020A12E -> rand 0x0604C35A -> LCG 0x0604C310) is never allowed.
 *  - gOptions.speed is the host's; PM_SET_SPEED (0x27) is ignored online by
 *    pointing its packet_process switch entry at the common exit.
 * The integration note (hooks, write points, open items) is
 * .superpowers/sdd/2026-10-29-warcraft2-network/task-4a-report.md.
 *
 * Addresses: docs/wc2/saturn-map.md §1/§2.1 ([S]/[M] there), each one
 * re-derived from the original 1.BIN/2.BIN bytes by tests/test_wc2_setup.py
 * (static, Task 4a session).
 */
#ifndef WC2_SETUP_H
#define WC2_SETUP_H

#include "xb_types.h"

/* ---- game variables (saturn-map §1, §2.1) ---- */
#define WC2SU_A_SCEN_SEL    0x00212E1CUL  /* s32 selected scenario; Start Game tests the full
                                             s32 for -1 (2.BIN 0x0020A12A) */
#define WC2SU_A_LFLAGS      0x002B7BD0UL  /* gScenario.lFlags = gScenario 0x002B7BC8 + 8 (u32) */
#define WC2SU_A_COMP_OPP    0x002D007CUL  /* gbComputerOpponents (u8) */
#define WC2SU_A_SPEED       0x002B7888UL  /* gOptions.speed (u32) = idx << 5 */
#define WC2SU_A_SIDETBL     0x060D5734UL  /* gSideTbl[16] (u8): slot 0 DIAL, slot 1 WAIT */
#define WC2SU_A_OWNERS      0x002CD2BCUL  /* scenario list 0x002CD288 + 0x34: owner types[16] */
#define WC2SU_LIST_STRIDE   0x44u         /* of entry i: WC2SU_A_OWNERS + i * 0x44 (port.c) */
#define WC2SU_NSCEN         0x60u         /* list entries (saturn-map §1, [M]) */

/* ---- packet_process switch (1.BIN 0x06024478-0x060244A6): the type byte at
 * msg+6 minus 1 indexes 16-bit offsets added to the table base. ---- */
#define WC2SU_SW_BASE       0x060244A8UL
#define WC2SU_SW_BIAS       1u
#define WC2SU_PM_SET_SPEED  0x27u
#define WC2SU_A_SW_ENTRY    (WC2SU_SW_BASE + 2u * (WC2SU_PM_SET_SPEED - WC2SU_SW_BIAS))  /* 0x060244F4 */
#define WC2SU_SW_ORIG       0x0228u       /* -> 0x060246D0: gOptions.speed = msg[8] << 5 */
#define WC2SU_SW_IGNORE     0x066Eu       /* -> 0x06024B16: the switch's common exit */

/* ---- dialog values (2.BIN 0x0020A214) ---- */
#define WC2SU_LFLAGS_MASK   0x0001F200UL  /* resources 0x3000 | units 0x0200 | terrain 0x1C000 */
#define WC2SU_TERRAIN_MASK  0x0001C000UL
#define WC2SU_RACE_HUMAN    0u
#define WC2SU_RACE_ORC      1u
#define WC2SU_RACE_MAP      2u            /* NEUTRAL: keep the map's side */
#define WC2SU_RACE_UNSET    0xFFu         /* proposal only: WAIT's race not known yet */
#define WC2SU_SPEED_MAX     6u

/* owner types (gOwnerTypeTbl; names from the PSX enum via saturn-map §1,
 * human-capability of 4 unverified) */
#define WC2SU_OWN_EITHER_C  4u            /* C_EITHER_PREFER_COMPUTER */
#define WC2SU_OWN_EITHER_H  5u            /* C_EITHER_PREFER_HUMAN */

#define WC2SU_ROLE_WAIT     0u            /* as xb_g.role */
#define WC2SU_ROLE_DIAL     1u

/* ---- wire record, 12 bytes big-endian (two xb_port_sync chunks) ----
 *  +0 'W'  +1 version  +2 scenario  +3 speed idx  +4..7 lFlags
 *  +8 race slot 0 (DIAL)  +9 race slot 1 (WAIT; UNSET in DIAL's proposal)
 *  +10..11 zero */
#define WC2SU_MAGIC         0x57u
#define WC2SU_VERSION       1u
#define WC2SU_REC_LEN       12u

/* Verdicts; non-zero values are the DETAIL of the port's setup halter code
 * (proposed WC2_CODE(0x13) in the integration note). */
#define WC2SU_OK            0u
#define WC2SU_E_RANDOM      1u   /* scenario < 0: Start would pick a random map */
#define WC2SU_E_SCEN        2u   /* scenario >= WC2SU_NSCEN */
#define WC2SU_E_SPEED       3u   /* speed not idx << 5 with idx 0..6 */
#define WC2SU_E_FLAGS       4u   /* lFlags outside what the dialog can set */
#define WC2SU_E_RACE        5u   /* race not 0/1/2 */
#define WC2SU_E_FORMAT      6u   /* bad magic / version / reserved bytes */
#define WC2SU_E_HASH        7u   /* the two consoles' merged records differ */
#define WC2SU_E_SLOTS       8u   /* map slots 0/1 cannot both hold a human */

/* Write phases (see the integration note for where each applies). */
#define WC2SU_PH_SCREEN     1u   /* Custom Scenario screen, after verify, before Start Game */
#define WC2SU_PH_SIDES      2u   /* gSideTbl: must survive map_load_1 (OPEN, note §3) */
#define WC2SU_NWRITES_MAX   7u

struct wc2su_local {      /* this console's screen globals, read raw by port.c */
    s32 scenario;         /* *(s32 *)WC2SU_A_SCEN_SEL */
    u32 lflags;           /* *(u32 *)WC2SU_A_LFLAGS */
    u32 speed;            /* *(u32 *)WC2SU_A_SPEED (raw, idx << 5) */
    u32 race;             /* gbDesiredRace 0x002CFA78 (u8) */
};

struct wc2su_rec {        /* unpacked record; after merge identical on both */
    u32 scenario;         /* 0..WC2SU_NSCEN-1 */
    u32 speed;            /* index 0..6 */
    u32 lflags;
    u32 race[2];          /* per slot: [0] DIAL, [1] WAIT */
};

struct wc2su_write {
    u32 phase, width, addr, val;   /* width 8/16/32, big-endian store */
};

/* Local game slot: DIAL slot 0, WAIT slot 1 (the same rule as Task 3's
 * wc2_local_slot in wc2_session.h; port.c must keep them equal). */
static inline u32 wc2su_slot(u32 role)
{
    return role == WC2SU_ROLE_DIAL ? 0u : 1u;
}

static inline u32 wc2su_human_ok(u32 owner)
{
    return owner == WC2SU_OWN_EITHER_H || owner == WC2SU_OWN_EITHER_C;
}

/* Gate for the host's Start Game (and for the WAIT console's display):
 * owners = the 16 owner types of the selected list entry. */
static inline u32 wc2su_start_ok(s32 scenario, const u8 *owners)
{
    if (scenario < 0)
        return WC2SU_E_RANDOM;
    if ((u32)scenario >= WC2SU_NSCEN)
        return WC2SU_E_SCEN;
    if (!wc2su_human_ok(owners[0]) || !wc2su_human_ok(owners[1]))
        return WC2SU_E_SLOTS;
    return WC2SU_OK;
}

/* Task 4b review I3 (controller ruling): Start Game with no scenario picked
 * (-1) resolves ON THE HOST to a concrete index before wc2su_start_ok, so the
 * owners check runs on the real entry and the SETUP record / hash carry it.
 * The pick is glue-side, never the game's RNG (the native random branch draws
 * per console): entry (seed mod n) of the n list entries wc2su_start_ok
 * accepts, in list order. owners0 = entry 0's owner types, stride = the
 * entry size. A selected index is returned unchanged; -1 if no entry fits
 * (Start is then refused, as before). */
static inline s32 wc2su_resolve_sel(s32 sel, const u8 *owners0, u32 stride, u32 seed)
{
    u32 i, n = 0, k;
    if (sel >= 0)
        return sel;
    for (i = 0; i < WC2SU_NSCEN; i++)
        if (wc2su_start_ok((s32)i, owners0 + i * stride) == WC2SU_OK)
            n++;
    if (n == 0u)
        return -1;
    k = seed % n;
    for (i = 0; i < WC2SU_NSCEN; i++)
        if (wc2su_start_ok((s32)i, owners0 + i * stride) == WC2SU_OK) {
            if (k == 0u)
                return (s32)i;
            k--;
        }
    return -1;
}

static inline u32 wc2su_check_flags(u32 f)
{
    u32 t = f & WC2SU_TERRAIN_MASK;

    if ((f & ~WC2SU_LFLAGS_MASK) != 0)
        return WC2SU_E_FLAGS;
    if (t != 0 && t != 0x4000UL && t != 0x8000UL && t != 0xC000UL && t != 0x1C000UL)
        return WC2SU_E_FLAGS;
    return WC2SU_OK;
}

static inline void wc2su_pack(const struct wc2su_rec *r, u8 *out)
{
    out[0] = (u8)WC2SU_MAGIC;
    out[1] = (u8)WC2SU_VERSION;
    out[2] = (u8)r->scenario;
    out[3] = (u8)r->speed;
    out[4] = (u8)(r->lflags >> 24);
    out[5] = (u8)(r->lflags >> 16);
    out[6] = (u8)(r->lflags >> 8);
    out[7] = (u8)r->lflags;
    out[8] = (u8)r->race[0];
    out[9] = (u8)r->race[1];
    out[10] = 0;
    out[11] = 0;
}

/* Builds this console's proposal for xb_port_sync. DIAL: validated host
 * choices plus its own race, WAIT race UNSET. WAIT: a fixed placeholder (the
 * sync discards WAIT's bytes; nothing local may leak, D15). */
static inline u32 wc2su_propose(u32 role, const struct wc2su_local *l, u8 *out)
{
    struct wc2su_rec r;

    r.scenario = 0; r.speed = 0; r.lflags = 0;
    r.race[0] = WC2SU_RACE_UNSET; r.race[1] = WC2SU_RACE_UNSET;
    if (role != WC2SU_ROLE_DIAL) {
        wc2su_pack(&r, out);
        return WC2SU_OK;
    }
    if (l->scenario < 0)
        return WC2SU_E_RANDOM;
    if ((u32)l->scenario >= WC2SU_NSCEN)
        return WC2SU_E_SCEN;
    if ((l->speed & 0x1FUL) != 0)
        return WC2SU_E_SPEED;
    if ((l->speed >> 5) > WC2SU_SPEED_MAX)
        return WC2SU_E_SPEED;
    if (wc2su_check_flags(l->lflags) != WC2SU_OK)
        return WC2SU_E_FLAGS;
    if (l->race > WC2SU_RACE_MAP)
        return WC2SU_E_RACE;
    r.scenario = (u32)l->scenario;
    r.speed = l->speed >> 5;
    r.lflags = l->lflags;
    r.race[0] = l->race;
    wc2su_pack(&r, out);
    return WC2SU_OK;
}

/* Parses the adopted (DIAL) record. race[1] may be UNSET here. */
static inline u32 wc2su_unpack(const u8 *in, struct wc2su_rec *r)
{
    if (in[0] != WC2SU_MAGIC || in[1] != WC2SU_VERSION || in[10] != 0 || in[11] != 0)
        return WC2SU_E_FORMAT;
    if (in[2] >= WC2SU_NSCEN)
        return WC2SU_E_SCEN;
    if (in[3] > WC2SU_SPEED_MAX)
        return WC2SU_E_SPEED;
    r->scenario = in[2];
    r->speed = in[3];
    r->lflags = ((u32)in[4] << 24) | ((u32)in[5] << 16) | ((u32)in[6] << 8) | (u32)in[7];
    r->race[0] = in[8];
    r->race[1] = in[9];
    if (wc2su_check_flags(r->lflags) != WC2SU_OK)
        return WC2SU_E_FLAGS;
    if (r->race[0] > WC2SU_RACE_MAP)
        return WC2SU_E_RACE;
    if (r->race[1] > WC2SU_RACE_MAP && r->race[1] != WC2SU_RACE_UNSET)
        return WC2SU_E_RACE;
    return WC2SU_OK;
}

/* The race word a console puts in the race barrier's data32. */
static inline u32 wc2su_race_word(u32 race)
{
    return race & 0xFFFFFFFFUL;
}

/* Host wins: every field from DIAL's record; slot 1's race is the WAIT
 * console's own word (xb_g.s). Field by field (no struct copy). */
static inline u32 wc2su_merge(const struct wc2su_rec *dial, u32 wait_race, struct wc2su_rec *out)
{
    if (wait_race > WC2SU_RACE_MAP || dial->race[0] > WC2SU_RACE_MAP)
        return WC2SU_E_RACE;
    out->scenario = dial->scenario;
    out->speed = dial->speed;
    out->lflags = dial->lflags;
    out->race[0] = dial->race[0];
    out->race[1] = wait_race;
    return WC2SU_OK;
}

static inline u32 wc2su_local_race(u32 role, const struct wc2su_rec *m)
{
    return m->race[wc2su_slot(role)];
}

/* ---- hash: CRC-32 (IEEE, reflected, init/xorout 0xFFFFFFFF), shifts and
 * XOR only. Standard check value: "123456789" -> 0xCBF43926. ---- */
#define WC2SU_CRC_POLY      0xEDB88320UL

static inline u32 wc2su_crc32(const u8 *p, u32 len)
{
    u32 c = 0xFFFFFFFFUL, i, k;

    for (i = 0; i < len; i++) {
        c ^= p[i];
        for (k = 0; k < 8u; k++)
            c = (c >> 1) ^ (WC2SU_CRC_POLY & (0UL - (c & 1UL)));
    }
    return (c ^ 0xFFFFFFFFUL) & 0xFFFFFFFFUL;   /* u32 is 64-bit on the host */
}

static inline u32 wc2su_hash(const struct wc2su_rec *m)
{
    u8 b[WC2SU_REC_LEN];

    wc2su_pack(m, b);
    return wc2su_crc32(b, WC2SU_REC_LEN);
}

/* Symmetric: both consoles call it with (xb_g.m hash, xb_g.s hash). */
static inline u32 wc2su_verify(u32 dial_hash, u32 wait_hash)
{
    return dial_hash == wait_hash ? WC2SU_OK : WC2SU_E_HASH;
}

/* The verdict both consoles act on, from the hash barrier's pair: data32 =
 * hash, check32 = this console's unpack/merge error (xb_g.m DIAL, xb_g.s
 * WAIT). A refusal on EITHER console halts BOTH with the same DETAIL. */
static inline u32 wc2su_verdict(u32 dial_hash, u32 dial_err, u32 wait_hash, u32 wait_err)
{
    if (dial_err != WC2SU_OK)
        return dial_err;
    if (wait_err != WC2SU_OK)
        return wait_err;
    return wc2su_verify(dial_hash, wait_hash);
}

static inline void wc2su_w(struct wc2su_write *w, u32 phase, u32 width, u32 addr, u32 val)
{
    w->phase = phase; w->width = width; w->addr = addr; w->val = val;
}

/* The game-variable writes for a verified merged record: identical on both
 * consoles (nothing per-console). Returns the row count, 0 if refused.
 * gSideTbl is written for both slots even for the map default (2), so a
 * value left from an earlier match can never differ between the consoles.
 * Quit/rematch-to-offline: port.c restores WC2SU_A_SW_ENTRY to WC2SU_SW_ORIG. */
static inline u32 wc2su_writes(const struct wc2su_rec *m, struct wc2su_write *w)
{
    u32 n = 0;

    if (m->scenario >= WC2SU_NSCEN || m->speed > WC2SU_SPEED_MAX ||
        wc2su_check_flags(m->lflags) != WC2SU_OK)
        return 0;
    if (m->race[0] > 2u || m->race[1] > 2u)
        return 0;
    wc2su_w(&w[n++], WC2SU_PH_SCREEN, 32u, WC2SU_A_SCEN_SEL, m->scenario);
    wc2su_w(&w[n++], WC2SU_PH_SCREEN, 32u, WC2SU_A_LFLAGS, m->lflags);
    wc2su_w(&w[n++], WC2SU_PH_SCREEN, 8u, WC2SU_A_COMP_OPP, 0u);
    wc2su_w(&w[n++], WC2SU_PH_SCREEN, 32u, WC2SU_A_SPEED, m->speed << 5);
    wc2su_w(&w[n++], WC2SU_PH_SCREEN, 16u, WC2SU_A_SW_ENTRY, WC2SU_SW_IGNORE);
    wc2su_w(&w[n++], WC2SU_PH_SIDES, 8u, WC2SU_A_SIDETBL + 0u, m->race[0]);
    wc2su_w(&w[n++], WC2SU_PH_SIDES, 8u, WC2SU_A_SIDETBL + 1u, m->race[1]);
    return n;
}

/* ======================================================================
 * Task 4b: the session is open from boot (D18), so the two consoles sit in
 * human-paced menus while the session is live. They keep it live with a
 * LOBBY exchange, and every transition out of the lobby is decided on the
 * RETURNED pair, which both consoles see at the same exchange index
 * (the library manual; glue/barrier.c header). So both leave the lobby after the same
 * number of exchanges and the next barrier starts aligned; the lobby packets
 * still in flight come back as (LOBBY, LOBBY) with info = the current barrier
 * ordinal, which xb_barrier_pair (and wc2_net_classify) skip as tails.
 * ====================================================================== */

/* Port packet kinds (lockstep.h XB_K_PORT_FIRST..LAST). 0x60/0x61 are the
 * NET_DRIVER stream (wc2_net.h), 0x66/0x67 Task 6a's rematch (wc2_rematch.h). */
#define WC2SU_K_SETUP       0x62u   /* xb_port_sync of the 12-B record */
#define WC2SU_K_RACE        0x63u   /* race barrier: data32 = this console's race */
#define WC2SU_K_HASH        0x64u   /* hash barrier: data32 = hash, check32 = local error */
#define WC2SU_K_START       0x65u   /* start barrier: data32 = hash, both compared */
#define WC2SU_K_LOBBY       0x68u   /* lobby keepalive: data32 = WC2SU_LW(state) */

/* Lobby states (low byte of the data word; the high half is a tag so a stray
 * packet of the right kind cannot pass as a lobby word). */
#define WC2SU_LTAG          0x4C420000UL      /* 'LB' */
#define WC2SU_LW(st)        (WC2SU_LTAG | (u32)(st))
#define WC2SU_LS_IDLE       1u   /* in the setup screens (both) */
#define WC2SU_LS_START      2u   /* DIAL only: the host pressed Start Game */
#define WC2SU_LS_LOADING    3u   /* after the start barrier, before the setup hook */
#define WC2SU_LS_ARRIVED    4u   /* at the setup hook (0x06015D38), waiting for the peer */
#define WC2SU_LS_ANY        0u   /* in a want: any state */

/* Classes of one returned lobby pair */
#define WC2SU_LP_CONT       0u   /* lobby, keep going */
#define WC2SU_LP_GO         1u   /* the wanted states are both present: leave the lobby now */
#define WC2SU_LP_TAIL       2u   /* (same barrier kind, same ordinal): tail of the last barrier */
#define WC2SU_LP_FLOW       3u   /* the consoles are not in the same phase: halt */

static inline u32 wc2su_lstate(u32 w)
{
    return (w & 0xFFFF0000UL) == WC2SU_LTAG ? (w & 0xFFu) : 0xFFFFu;
}

/* mk/sk = kinds of the returned DIAL / WAIT packets, mi/si their info bytes,
 * mw/sw their data words; ord = this console's xb_g.bar_ord & 0xFF;
 * want_m / want_s = the DIAL / WAIT state that ends this lobby phase
 * (WC2SU_LS_ANY = any). Same inputs on both consoles -> same answer. */
static inline u32 wc2su_lobby_pair(u32 mk, u32 sk, u32 mi, u32 si, u32 mw, u32 sw,
                                   u32 ord, u32 mk_is_barrier, u32 want_m, u32 want_s)
{
    u32 ms, ss;

    ord &= 0xFFu;
    if (mk == WC2SU_K_LOBBY && sk == WC2SU_K_LOBBY) {
        ms = wc2su_lstate(mw);
        ss = wc2su_lstate(sw);
        if (mi != ord || si != ord || ms > WC2SU_LS_ARRIVED || ss > WC2SU_LS_ARRIVED ||
            ms == 0u || ss == 0u || ss == WC2SU_LS_START)
            return WC2SU_LP_FLOW;           /* WAIT never sends START */
        if ((want_m == WC2SU_LS_ANY || ms == want_m) && (want_s == WC2SU_LS_ANY || ss == want_s))
            return WC2SU_LP_GO;
        return WC2SU_LP_CONT;
    }
    if (mk != WC2SU_K_LOBBY && mk_is_barrier && mk == sk && mi == si && mi == ord)
        return WC2SU_LP_TAIL;
    return WC2SU_LP_FLOW;
}

/* Both-clean exit (the glue's BUG-H rule, session_logic.h, on lobby words).
 * Measured (Task 4b g-final-c, per-frame instrument): right after the SEED
 * barrier DIAL went silent into the title loads while WAIT's library was
 * still recovering bring-up packets lost to RX overruns; WAIT's resends then
 * filled DIAL's library ring and its 16-B FIFO overran once per frame for
 * ~85 frames. So before a console goes silent (after bring-up, after the
 * start barrier) both keep exchanging until both report a clean library for
 * WC2SU_CLEAN_RUN consecutive returned pairs. Bit 8 of a lobby word = the
 * sender saw no library recovery / bad packet / error callback since its
 * previous exchange. Decided on the returned pair: same exit on both. */
#define WC2SU_LCLEAN        0x100u
#define WC2SU_CLEAN_RUN     8u    /* > the measured queue depth (2-3) + 2 */
static inline u32 wc2su_clean_step(u32 *run, u32 mw, u32 sw)
{
    if ((mw & WC2SU_LCLEAN) && (sw & WC2SU_LCLEAN)) {
        if (++*run >= WC2SU_CLEAN_RUN)
            return 1u;
    } else {
        *run = 0;
    }
    return 0u;
}

/* ---- WAIT mirrors the host's Custom Settings live (docs/wc2/setup-ui.md Q2) ----
 * DIAL puts its host-owned lFlags bits (resources 0x3000, units 0x0200,
 * terrain 0x1C000 = WC2SU_LFLAGS_MASK) in the check word of every lobby
 * packet, tagged 'LF'. Lobby pairs are classified on kind, info and data only
 * (wc2su_lobby_pair) and barrier / stream tails never compare it, so the word
 * is free there. WAIT merges those bits into ITS lFlags (never its race) and
 * runs the game's settings readback, which redraws the locked rows. The START
 * handshake still writes DIAL's record on both consoles, so mirroring cannot
 * change the agreed options. */
#define WC2SU_MTAG          0x4C460000UL     /* 'LF' */
static inline u32 wc2su_mirror_word(u32 lflags)
{
    return WC2SU_MTAG | ((lflags & WC2SU_LFLAGS_MASK) >> 9);
}

/* Returns 1 and the new local lFlags if `word` is a host mirror word whose
 * bits differ from the local ones; 0 otherwise (not a mirror word, or no change). */
static inline u32 wc2su_mirror_merge(u32 word, u32 local, u32 *out)
{
    u32 host;
    if ((word & 0xFFFF0000UL) != WC2SU_MTAG)
        return 0u;
    host = (word << 9) & WC2SU_LFLAGS_MASK;
    if (host == (local & WC2SU_LFLAGS_MASK))
        return 0u;
    *out = (local & ~WC2SU_LFLAGS_MASK) | host;
    return 1u;
}

/* "Waiting for host to start..." on WAIT (setup-ui.md Q1): the Z Help text
 * control of each dialog, w1 (col << 16 | row) and w4 (text pointer > 999),
 * measured live records. Restored on quit (resident 2.BIN words). */
#define WC2SU_D4_ZHELP_W1   0x00213BACUL
#define WC2SU_D4_ZHELP_W4   0x00213BB8UL
#define WC2SU_D5_ZHELP_W1   0x0021432CUL
#define WC2SU_D5_ZHELP_W4   0x00214338UL
#define WC2SU_D4_W1_WAIT    0x00050018UL   /* col 5, row 0x18 */
#define WC2SU_D5_W1_WAIT    0x0006001AUL   /* col 6, row 0x1A (col 0x11 blocked at row 0x1A) */
#define WC2SU_D4_W1_ORIG    0x0010001AUL
#define WC2SU_D5_W1_ORIG    0x0010001BUL
#define WC2SU_ZHELP_ORIG    0x1EEu         /* string id "Z Help" */

/* ---- Opponents row hidden online (wc2-setup2) ----
 * "Opponents" on Custom Settings is the COMPUTER-opponent count. Online it
 * never applies: wc2su_writes forces gbComputerOpponents = 0, the session
 * plan writes wSlotUse = 0 (wc2_session.h step 5) and the MP branch seeds
 * computers from wSlotUse (saturn-map.md §1). So both consoles hide the row
 * the game's own way: the native disabled bit on the label/group control
 * (0x0021134C ORs it in; the cursor move 0x0020F690 skips a control holding
 * it), and both texts blank. Record words of the resident 2.BIN, identical
 * on both consoles, no shared state (D28); restored on quit. id 36 stays
 * refused in wc2su_menu_locked as the backstop. */
#define WC2SU_D5_OPP_W0       0x00213FC8UL  /* label/group control "Opponents", w0 */
#define WC2SU_D5_OPP_W4       0x00213FD8UL  /* its w4: string id 0x205 */
#define WC2SU_D5_OPP_HDR_W4   0x00214008UL  /* drop-down header (id 36) w4: 0x1FF "Map Default" */
#define WC2SU_D5_OPP_W0_ORIG  0x00003013UL
#define WC2SU_D5_OPP_W4_ORIG  0x205u
#define WC2SU_D5_OPP_HDR_ORIG 0x1FFu
#define WC2SU_CTL_DISABLED    0x00008000UL
#define WC2SU_PH_UI           4u
#define WC2SU_NOPPUI          3u
/* hide = 1: the hiding words (blank = a glue "" string, address > 999);
 * hide = 0: the original words. Returns WC2SU_NOPPUI. */
static inline u32 wc2su_opp_ui(u32 hide, u32 blank, struct wc2su_write *w)
{
    u32 n = 0;
    wc2su_w(&w[n++], WC2SU_PH_UI, 32u, WC2SU_D5_OPP_W0,
            hide ? (WC2SU_D5_OPP_W0_ORIG | WC2SU_CTL_DISABLED) : WC2SU_D5_OPP_W0_ORIG);
    wc2su_w(&w[n++], WC2SU_PH_UI, 32u, WC2SU_D5_OPP_W4, hide ? blank : WC2SU_D5_OPP_W4_ORIG);
    wc2su_w(&w[n++], WC2SU_PH_UI, 32u, WC2SU_D5_OPP_HDR_W4, hide ? blank : WC2SU_D5_OPP_HDR_ORIG);
    return n;
}

/* ---- WAIT's Select Scenario / Start Game disabled (wc2-setup2 a) ----
 * Refused for WAIT anyway (wc2su_menu_locked); with the native disabled bit
 * WAIT's cursor stays on Custom Settings instead of landing on two buttons
 * that do nothing (measured offline: Down / Up keep the cursor on it).
 * WAIT's own display only; restored on quit with the WAIT banner. */
#define WC2SU_D4_SELECT_W0    0x00213B48UL  /* id 12 */
#define WC2SU_D4_START_W0     0x00213B78UL  /* id 23 */
#define WC2SU_D4_BTN_ORIG     0x00001003UL
static inline u32 wc2su_wait_cs_ui(u32 hide, struct wc2su_write *w)
{
    u32 v = hide ? (WC2SU_D4_BTN_ORIG | WC2SU_CTL_DISABLED) : WC2SU_D4_BTN_ORIG;
    wc2su_w(&w[0], WC2SU_PH_UI, 32u, WC2SU_D4_SELECT_W0, v);
    wc2su_w(&w[1], WC2SU_PH_UI, 32u, WC2SU_D4_START_W0, v);
    return 2u;
}

/* ---- In-match Speed Settings "Game" slider disabled online (wc2-setup2 b) ----
 * Dialog 18's Game slider (w0 0x9, w6 = 4 bytes, w7 -> gOptions.speed,
 * w8..w9 = 0..0xC0) is stored by the dialog engine's slider handler THROUGH
 * w7 (2.BIN 0x0020EC68 / 0x0020EC70) on the console that moves it, while
 * PM_SET_SPEED is ignored online (WC2SU_SW_IGNORE). gOptions.speed indexes
 * the ticks-per-turn table (desync-audit.md: game_loop's turn counter), so a
 * moved slider would give the two consoles different ticks per turn. Same
 * treatment as the Opponents row: native disabled bit + blank texts; restored
 * on quit. The speed stays the setup record's (wc2su_writes). */
#define WC2SU_D18_GAME_W0     0x00215D08UL  /* slider control, w0 */
#define WC2SU_D18_LABEL_W4    0x00215D48UL  /* "Game" text control w4: id 0x259 */
#define WC2SU_D18_MINUS_W4    0x00215D78UL  /* "-" w4: 2.BIN 0x0020BD40 */
#define WC2SU_D18_PLUS_W4     0x00215DA8UL  /* "+" w4: 2.BIN 0x0020BD3C */
#define WC2SU_D18_GAME_W0_ORIG 0x00000009UL
#define WC2SU_D18_LABEL_ORIG  0x259u
#define WC2SU_D18_MINUS_ORIG  0x0020BD40UL
#define WC2SU_D18_PLUS_ORIG   0x0020BD3CUL
#define WC2SU_NSPDUI          4u
static inline u32 wc2su_speed_ui(u32 hide, u32 blank, struct wc2su_write *w)
{
    u32 n = 0;
    wc2su_w(&w[n++], WC2SU_PH_UI, 32u, WC2SU_D18_GAME_W0,
            hide ? (WC2SU_D18_GAME_W0_ORIG | WC2SU_CTL_DISABLED) : WC2SU_D18_GAME_W0_ORIG);
    wc2su_w(&w[n++], WC2SU_PH_UI, 32u, WC2SU_D18_LABEL_W4, hide ? blank : WC2SU_D18_LABEL_ORIG);
    wc2su_w(&w[n++], WC2SU_PH_UI, 32u, WC2SU_D18_MINUS_W4, hide ? blank : WC2SU_D18_MINUS_ORIG);
    wc2su_w(&w[n++], WC2SU_PH_UI, 32u, WC2SU_D18_PLUS_W4, hide ? blank : WC2SU_D18_PLUS_ORIG);
    return n;
}

/* ---- Exchange pacing (D26) at the port's check_word ----
 * The core calls XB_PORT.check_word just before and just after every
 * XBExchangeGameData (rng_guard = 1) and once more before a barrier packet,
 * and increments xb_g.step only after both. So the first call that sees a new
 * step begins a new exchange, and the previous call (the previous exchange's
 * "after") is when that exchange returned. wc2su_pace_until gives the VBL the
 * caller must wait for (now if no wait); wc2su_pace_mark records each call. */
struct wc2su_pace { u32 step, vbl; };
static inline u32 wc2su_pace_until(struct wc2su_pace *p, u32 step, u32 vbl, u32 gap)
{
    u32 until = vbl;
    if (step != p->step) {
        if (vbl - p->vbl < gap)
            until = p->vbl + gap;
        p->step = step;
    }
    return until;
}

static inline void wc2su_pace_mark(struct wc2su_pace *p, u32 vbl)
{
    p->vbl = vbl;
}

/* D13 (desync-audit.md): netgame_setup_players may start the online session
 * only for a fresh custom game -- not an attract demo (which sets gbCustomGame
 * = 1 too, 0x06013882), not a loaded save. demo = gbDemoMode 0x060C9751,
 * custom = gbCustomGame 0x060D57AD, save = r4 of netgame_setup_players. */
#define WC2SU_A_DEMO        0x060C9751UL
#define WC2SU_A_CUSTOM      0x060D57ADUL
static inline u32 wc2su_setup_ok(u32 demo, u32 custom, u32 save)
{
    return demo == 0u && custom == 1u && save == 0u;
}

/* Review HIGH (Task 4a): xb_barrier_ex / xb_port_sync return WITHOUT
 * exchanging when xb_g.active is 0, so a handshake run while the port believes
 * it is online would silently "pass". Every setup barrier, port sync and lobby
 * step is guarded: on an the network network game (XBInitNet said so) the session
 * must be active and not halted, else halt with this DETAIL. */
#define WC2SU_E_INACTIVE    9u   /* a setup exchange ran with xb_g.active = 0 on a network game */
#define WC2SU_E_LOBBY       10u  /* a lobby phase exceeded its bound */
#define WC2SU_E_SIDES       11u  /* the races written before map_load_1 did not survive it */
#define WC2SU_E_SEL         12u  /* the forced scenario index is not 0..NSCEN-1 at Start Game */
static inline u32 wc2su_require_active(u32 network_game, u32 active, u32 halted)
{
    if (!network_game)
        return WC2SU_OK;                    /* local game: the setup never exchanges */
    return (active && !halted) ? WC2SU_OK : WC2SU_E_INACTIVE;
}

/* Writes BEFORE map_load_1 (phase PRE, Task 4b blocker 1, candidate (a) of
 * the Task 4a note): the SIDE chunk handler 0x060212B8 restores the saved
 * gSideTbl entry, in MP, for every slot whose gPlayers bState is 1 (VALID)
 * and whose saved side is not 2 (static, Task 4b session: the loop at
 * 0x06021324-0x0602134C). So gbMultiPlayer, gPlayers[0/1].bState and the
 * races go in before Start Game returns; netgame_init(1) at the setup hook
 * resets gPlayers and the Task 3 plan sets VALID again. Identical on both. */
#define WC2SU_A_MULTI       0x060C87FAUL
#define WC2SU_A_GPLAYERS    0x002B7758UL
#define WC2SU_GPL_STRIDE    0x24u
#define WC2SU_A_SAVESEED    0x002B7BCBUL  /* gScenario.bSaveSeed (+3): libc srand of the music shuffle */
#define WC2SU_PH_PRE        3u
#define WC2SU_NPRE          4u
static inline u32 wc2su_pre_writes(const struct wc2su_rec *m, struct wc2su_write *w)
{
    u32 n = 0;
    if (m->race[0] > 2u || m->race[1] > 2u)
        return 0;
    wc2su_w(&w[n++], WC2SU_PH_PRE, 8u, WC2SU_A_SAVESEED, 0u);
    wc2su_w(&w[n++], WC2SU_PH_PRE, 8u, WC2SU_A_MULTI, 1u);
    wc2su_w(&w[n++], WC2SU_PH_PRE, 8u, WC2SU_A_GPLAYERS, 1u);
    wc2su_w(&w[n++], WC2SU_PH_PRE, 8u, WC2SU_A_GPLAYERS + WC2SU_GPL_STRIDE, 1u);
    return n;
}

/* After map_load_1 (setup hook): every chosen race (not 2) must still be in
 * gSideTbl. Returns WC2SU_OK or WC2SU_E_SIDES. */
static inline u32 wc2su_sides_ok(const struct wc2su_rec *m, u32 side0, u32 side1)
{
    if (m->race[0] != WC2SU_RACE_MAP && side0 != m->race[0])
        return WC2SU_E_SIDES;
    if (m->race[1] != WC2SU_RACE_MAP && side1 != m->race[1])
        return WC2SU_E_SIDES;
    return WC2SU_OK;
}

/* Menu ids (2.BIN, static Task 4b session; the menu runner 0x00210D68 returns
 * *0x00216E64, 0x002112B0). Custom Scenario (menu 4): 11 Custom Settings,
 * 12 Select Scenario, 23 Start Game, 0 leave. Custom Settings (menu 5):
 * 33 race, 34 resources, 35 units, 36 opponents, 37 terrain, 0 leave. */
#define WC2SU_MENU_CS       4u
#define WC2SU_MENU_LIST     6u
#define WC2SU_MENU_DLG      5u
#define WC2SU_ID_SETTINGS   11u
#define WC2SU_ID_SELECT     12u
#define WC2SU_ID_START      23u
#define WC2SU_ID_RACE       33u
#define WC2SU_ID_OPPONENTS  36u
#define WC2SU_ID_TERRAIN    37u
/* The forced exit WAIT writes into *0x00216E64 when DIAL has started: above
 * 22, so the menu runner's back-stack (0x00216E38, ids 1..22) is untouched. */
#define WC2SU_ID_FORCE      0x7Fu

/* Online filter of a menu result. Returns 1 if the caller must re-run the menu
 * (the choice is locked / refused online), 0 to pass it on.
 *  menu 4 (both): 0 (leave to the main menu, never shown online) is refused;
 *         WAIT: Select Scenario and Start Game are the host's (refused).
 *  menu 5: WAIT may change only its race (33); DIAL may not change
 *         Opponents (36: fixed, 1 online player, no computers). */
static inline u32 wc2su_menu_locked(u32 role, u32 menu, u32 id)
{
    if (menu == WC2SU_MENU_CS) {
        if (id == 0u)
            return 1u;
        if (role != WC2SU_ROLE_DIAL && (id == WC2SU_ID_SELECT || id == WC2SU_ID_START))
            return 1u;
        return 0u;
    }
    if (menu == WC2SU_MENU_DLG) {
        if (role != WC2SU_ROLE_DIAL)
            return (id > WC2SU_ID_RACE && id <= WC2SU_ID_TERRAIN) ? 1u : 0u;
        return id == WC2SU_ID_OPPONENTS ? 1u : 0u;
    }
    return 0u;
}

#endif
