/*
 * desync_test.c -- host checks of wc2_desync.h (Task 7, pure part): the
 * per-turn sync byte (+7) monitor, the game-side gather pre-check, the DETAIL
 * encoding, the corrected state hash, the Saturn header-checksum model, and
 * the glue check-word policy by phase.
 *
 * GAME MODEL (MODELED, not the game). Each console runs the WarCraft II
 * lockstep exactly as the Saturn 1.BIN disassembly shows it (Task 7a static
 * trace, re-derived by tests/test_wc2_desync.py):
 *   turn t:  net_check_sent(2)   0x06044BC8: if outstanding <= 1 arm the
 *                                 valid bit 0x80; send msgNULL until 2 out
 *            gather               consumes seq t of every node; then
 *                                 check_sync_values 0x060457EC (here: the
 *                                 glue pre-check wc2ds_gather_check)
 *            dispatch             gbGameExtraSync = hash (corrected) or 0
 *                                 (stock: 0x06027570 always yields 0); then
 *                                 both players' commands are applied
 *            game_unit_loop       net_rand draws (the Saturn LCG
 *                                 seed*0x015A4E35+1, 0x06044544) and state
 *                                 evolution by XOR with drawn values
 *            frame                each console may send a command (no valid
 *                                 bit: only refills carry one)
 *   stamp (net_send_msg_all 0x060449E0):
 *            +7 = ((seed & 0x7F) ^ (extra & 0x7F)) | syncbit; +3 = seq++
 * Transport (MODELED): every message reaches the peer's monitor in order
 * after 0..L turns; resends of old messages and REQUEST/NOTFOUND (types 2/3,
 * whose +3 is "which seq", not the sender's) are injected.
 *
 * Constants measured from the original image are hard-coded HERE, not taken
 * from the header, so a wrong header constant goes RED.
 *
 * Output: PASS/FAIL <name> lines, STAT lines, RESULT PASS/FAIL.
 * usage: desync_test all
 */
#include <stdio.h>
#include <string.h>
#include "wc2_desync.h"

static int fails;
static unsigned long npass;
#define CHECK(name, cond) do { if (cond) { printf("PASS %s\n", name); npass++; } \
                               else { printf("FAIL %s\n", name); fails++; } } while (0)

/* measured [S7] (tests/test_wc2_desync.py re-derives each from the bytes) */
#define M_LCG_MUL      0x015A4E35UL   /* net_rand 0x06044544 pool 0x06044578 */
#define M_CSUM_SEED    0x0144u        /* 0x06044A4C mov.w pool 0x06044B1C */
#define M_UNIT_STRIDE  0x9Cu          /* debug_fix_seed pool 0x060276A4 */
#define M_VALID        0x80u
#define M_ROLE_DIAL    1u
#define M_ROLE_WAIT    0u
#define M_E_DESYNC     0xD6015725UL   /* proposal: WC2_CODE(0x25) */

/* ------------------------------------------------------------ helpers -- */
static unsigned long long rs = 88172645463325252ULL;
static unsigned rnd(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (unsigned)(rs >> 11); }
static unsigned rndn(unsigned n) { return n ? rnd() % n : 0; }

static u32 m32(u32 x) { return x & 0xFFFFFFFFUL; }
static u32 real_rotl(u32 x, unsigned n) { n &= 31; x = m32(x); return n ? m32((x << n) | (x >> (32 - n))) : x; }

/* ---------------------------------------------------------- game model -- */
#define NU   24u                        /* modelled units (each 0x9C bytes) */
#define NE   256u
#define NS   32u                        /* glStone: 8 x u32 */
#define MAXT 2600u
#define MAXM (MAXT * 3u)

#define NSEL 512u                       /* gSelected[8][16] TUnit pointers (RC U1) */
struct gstate { u8 units[NU * M_UNIT_STRIDE]; u8 enemy[NE]; u8 stone[NS]; u8 lumber[NS]; u8 oil[NS];
                u8 sel[NSEL]; };

struct msgrec { u8 b[16]; u32 len; u32 turn_sent; u32 arrive; };

struct con {
    u32 role;
    u32 seed;                           /* sglGameSeed */
    u32 extra;                          /* gbGameExtraSync */
    u32 outseq, consumed;               /* sgbOutputSeq, next seq to consume (both free-running from s0) */
    u32 syncbit;
    struct gstate st;
    struct msgrec out[MAXM];            /* everything this console wrote */
    u32 nout;
    u32 byseq[MAXT * 3u];               /* index into out[] by free-running seq */
    struct wc2ds ds;
    u32 mon_hit, mon_turn, mon_detail, mon_r;
    u32 gat_hit, gat_turn, gat_kind;
    u32 draws;
};

static struct con A, B;
static int corrected = 1;               /* corrected hash (H-HASH) vs stock 0 */

static u32 rd16(const u8 *p) { return ((u32)p[0] << 8) | p[1]; }
static void wr16(u8 *p, u32 v) { p[0] = (u8)(v >> 8); p[1] = (u8)v; }

static u32 lcg_draw(struct con *c)
{
    c->seed = m32(c->seed * M_LCG_MUL + 1u);
    c->draws++;
    return (c->seed >> 16) & 0x7FFFu;
}

static void unit_live(struct gstate *s, u32 i, int live)
{
    u8 *u = s->units + i * M_UNIT_STRIDE;
    u32 f = rd16(u + 22);
    wr16(u + 22, live ? (f & ~1u) : (f | 1u));
}

static void state_init(struct gstate *s, u32 salt)
{
    u32 i;
    unsigned long long keep = rs;
    rs = 0x1234567ULL + salt;
    for (i = 0; i < sizeof s->units; i++) s->units[i] = (u8)rnd();
    for (i = 0; i < NE; i++) s->enemy[i] = (u8)rnd();
    for (i = 0; i < NS; i++) s->stone[i] = (u8)rnd();
    for (i = 0; i < NS; i++) s->lumber[i] = (u8)rnd();
    for (i = 0; i < NS; i++) s->oil[i] = (u8)rnd();
    for (i = 0; i < NSEL; i++) s->sel[i] = (u8)rnd();
    for (i = 0; i < NU; i++) unit_live(s, i, (i % 5u) != 3u);   /* a few free slots */
    rs = keep;
}

static u32 hash_state(const struct gstate *s)
{
    return wc2ds_state_hash(s->units, NU, s->enemy, s->stone, s->lumber, s->oil, s->sel);
}

/* fields the corrected hash covers: (offset, width) */
static const u32 HF[][2] = { {31,1}, {16,2}, {18,2}, {0,2}, {2,2}, {24,2}, {26,2},
                             {34,1}, {36,1}, {38,1}, {39,1} };
#define NHF (sizeof HF / sizeof HF[0])

static void evolve(struct con *c)
{
    /* game_unit_loop model: 1 + (unit0.hp & 1) draws; each XORs a unit field */
    u32 n = 1u + (rd16(c->st.units + 26) & 1u), k;
    for (k = 0; k < n; k++) {
        u32 r = lcg_draw(c);
        u32 ui = r % NU, f = (r >> 5) % NHF;
        u8 *p = c->st.units + ui * M_UNIT_STRIDE + HF[f][0];
        if (ui == 0 && HF[f][0] == 26)  /* keep unit0.hp bit 0 stable: draw count */
            r &= ~1u;
        if (HF[f][1] == 1) p[0] ^= (u8)(r >> 3); else wr16(p, rd16(p) ^ (r & 0xFFFEu));
    }
}

static void apply_cmd(struct con *c, const u8 *m)
{
    if (m[6] == 0x1F) {                 /* PM_ACTION model: XOR a unit's position */
        u32 ui = m[8] % NU;
        u8 *p = c->st.units + ui * M_UNIT_STRIDE + 16;
        wr16(p, rd16(p) ^ rd16(m + 9));
    }
}

static void stamp_send(struct con *c, u32 type, u32 len, u32 turn, u32 payload)
{
    struct msgrec *r = &c->out[c->nout];
    memset(r, 0, sizeof *r);
    r->b[0] = (u8)len;
    r->b[1] = (u8)c->role;              /* net node = role here */
    r->b[2] = (u8)c->role;
    r->b[3] = (u8)c->outseq;
    r->b[6] = (u8)type;
    r->b[7] = (u8)((((c->seed & 0x7Fu) ^ (c->extra & 0x7Fu))) | c->syncbit);
    c->syncbit = 0;
    if (len > 8) { r->b[8] = (u8)payload; wr16(r->b + 9, payload >> 8); }
    r->len = len;
    r->turn_sent = turn;
    c->byseq[c->outseq] = c->nout;
    c->outseq++;
    c->nout++;
}

/* REQUEST (type 2) / NOTFOUND (type 3): +3 = "which seq", +7 junk */
static void send_internal(struct con *c, u32 type, u32 turn)
{
    struct msgrec *r = &c->out[c->nout++];
    memset(r, 0, sizeof *r);
    r->b[0] = 8; r->b[1] = (u8)c->role; r->b[2] = (u8)(c->role ^ 1u);
    r->b[3] = (u8)rnd(); r->b[6] = (u8)type; r->b[7] = (u8)(rnd() | M_VALID);
    r->len = 8; r->turn_sent = turn;
}

struct scen {
    u32 turns;          /* turns both play */
    u32 extra_b;        /* B (the winner) plays on this many turns alone */
    unsigned dens_a, dens_b;  /* command chance per turn, of 256 */
    u32 lat;            /* max delivery delay, turns */
    u32 flip_turn;      /* 0 = no fault */
    u32 flip_unit, flip_off, flip_bit;  /* B's state, after the unit loop */
    int flip_stone;     /* flip a stone byte instead */
    int rng_skew;       /* B draws this many extra net_rand at flip_turn */
    int resends, internal;
    u32 s0;
    u32 seed0;
};

static void con_init(struct con *c, u32 role, const struct scen *sc)
{
    memset(c, 0, sizeof *c);
    c->role = role;
    c->seed = sc->seed0;
    c->outseq = sc->s0;
    c->consumed = sc->s0;
    state_init(&c->st, 7);
    wc2ds_init(&c->ds, role, sc->seed0 ^ 0xA5A5u);
    wc2ds_begin_match(&c->ds, sc->s0);
}

static void mon_feed(struct con *c, const u8 *m, int local, u32 turn)
{
    u32 r = local ? wc2ds_on_local(&c->ds, m) : wc2ds_on_peer(&c->ds, m);
    if (r != WC2DS_R_OK && !c->mon_hit) {
        c->mon_hit = 1; c->mon_turn = turn; c->mon_r = r;
        c->mon_detail = wc2ds_mm_detail(&c->ds);
    }
}

/* deliver to `to` every message of `from` whose arrival turn <= t */
static void deliver(struct con *from, struct con *to, u32 *cur, u32 t)
{
    while (*cur < from->nout && from->out[*cur].arrive <= t) {
        mon_feed(to, from->out[*cur].b, 0, t);
        (*cur)++;
    }
}

static void post_writes(struct con *c, u32 before, u32 t, const struct scen *sc)
{
    u32 i;
    /* local writes go to the local monitor at send; arrival time for the peer */
    for (i = before; i < c->nout; i++) {
        u32 prev = i ? c->out[i - 1].arrive : 0;
        u32 a = t + rndn(sc->lat + 1u);
        c->out[i].arrive = a < prev ? prev : a;
        mon_feed(c, c->out[i].b, 1, t);
    }
}

/* net_check_sent(2) at the start of packet_process (0x06044BC8) */
static void refill(struct con *c, u32 t, const struct scen *sc)
{
    u32 before = c->nout;
    if (c->outseq - c->consumed <= 1u)
        c->syncbit = M_VALID;
    while (c->outseq - c->consumed < 2u)
        stamp_send(c, 0x01, 8, t, 0);
    post_writes(c, before, t, sc);
}

static void one_turn(struct con *c, struct con *peer, u32 t, const struct scen *sc, unsigned dens, int peer_alive)
{
    u32 before = c->nout;
    /* gather seq (s0 + t) from both */
    {
        u32 s = c->consumed;
        const u8 *lm = c->out[c->byseq[s]].b;
        if (peer_alive) {
            const u8 *pm = peer->out[peer->byseq[s]].b;
            u32 k = wc2ds_gather_check(lm, pm, 2u);
            if (k && !c->gat_hit) { c->gat_hit = 1; c->gat_turn = t; c->gat_kind = k; }
            /* dispatch */
            c->extra = corrected ? wc2ds_fold7(hash_state(&c->st)) : 0u;
            if (c->role == M_ROLE_DIAL) { apply_cmd(c, lm); apply_cmd(c, pm); }
            else { apply_cmd(c, pm); apply_cmd(c, lm); }
        } else {
            c->extra = corrected ? wc2ds_fold7(hash_state(&c->st)) : 0u;
            apply_cmd(c, lm);
        }
        c->consumed++;
    }
    evolve(c);
    if (sc->flip_turn && t == sc->flip_turn && c->role == M_ROLE_WAIT) {
        if (sc->rng_skew) {
            int k;
            for (k = 0; k < sc->rng_skew; k++) lcg_draw(c);
        } else if (sc->flip_stone) {
            c->st.stone[sc->flip_off % NS] ^= (u8)(1u << (sc->flip_bit & 7u));
        } else {
            c->st.units[sc->flip_unit * M_UNIT_STRIDE + sc->flip_off] ^= (u8)(1u << (sc->flip_bit & 7u));
        }
    }
    /* frame: maybe a command; maybe an internal message; maybe a resend */
    if (rndn(256) < dens && c->outseq - c->consumed < 26u)
        stamp_send(c, 0x1F, 16, t, rnd());
    if (sc->internal && rndn(16) == 0)
        send_internal(c, rndn(2) ? 0x02 : 0x03, t);
    if (sc->resends && rndn(12) == 0 && c->outseq > sc->s0 + 4u) {
        u32 back = c->outseq - 1u - rndn(4);
        struct msgrec *o = &c->out[c->byseq[back]], *r = &c->out[c->nout++];
        *r = *o;
        r->b[2] = (u8)c->role;          /* adjust_sender rewrites +2 only */
        r->turn_sent = t;
    }
    post_writes(c, before, t, sc);
}

struct result { u32 a_hit, b_hit, a_turn, b_turn, a_det, b_det, oracle_seq, oracle_turn, gat_a, gat_b,
                cw_post_a, cw_post_b, cw_match_a, cw_match_b, blind; };

static void run(const struct scen *sc, struct result *res)
{
    u32 t, ca = 0, cb = 0, s;
    con_init(&A, M_ROLE_DIAL, sc);
    con_init(&B, M_ROLE_WAIT, sc);
    for (t = 0; t < sc->turns; t++) {
        deliver(&A, &B, &ca, t);
        deliver(&B, &A, &cb, t);
        refill(&A, t, sc);
        refill(&B, t, sc);
        one_turn(&A, &B, t, sc, sc->dens_a, 1);
        one_turn(&B, &A, t, sc, sc->dens_b, 1);
    }
    /* A (the loser) stops: H-END -> POST. B plays on alone, then H-END. */
    wc2ds_end_match(&A.ds);
    for (; t < sc->turns + sc->extra_b; t++) {
        deliver(&A, &B, &ca, t);
        deliver(&B, &A, &cb, t);
        refill(&B, t, sc);
        one_turn(&B, &A, t, sc, sc->dens_b, 0);
    }
    wc2ds_end_match(&B.ds);
    /* wc2_net_leave: both drain; everything arrives */
    deliver(&A, &B, &ca, 0xFFFFFFFFu);
    deliver(&B, &A, &cb, 0xFFFFFFFFu);
    memset(res, 0, sizeof *res);
    res->a_hit = A.mon_hit; res->b_hit = B.mon_hit;
    res->a_turn = A.mon_turn; res->b_turn = B.mon_turn;
    res->a_det = A.mon_detail; res->b_det = B.mon_detail;
    res->gat_a = A.gat_hit ? A.gat_kind : 0; res->gat_b = B.gat_hit ? B.gat_kind : 0;
    res->oracle_seq = 0xFFFFFFFFu;
    for (s = sc->s0; s < A.outseq && s < B.outseq; s++) {
        const u8 *x = A.out[A.byseq[s]].b, *y = B.out[B.byseq[s]].b;
        if ((x[7] & M_VALID) && (y[7] & M_VALID) && x[7] != y[7]) {
            res->oracle_seq = s;
            res->oracle_turn = A.out[A.byseq[s]].turn_sent > B.out[B.byseq[s]].turn_sent ?
                               A.out[A.byseq[s]].turn_sent : B.out[B.byseq[s]].turn_sent;
            break;
        }
    }
    res->cw_post_a = wc2ds_check_word(&A.ds);
    res->cw_post_b = wc2ds_check_word(&B.ds);
    res->blind = A.ds.blind + B.ds.blind;
}

static struct scen base_scen(void)
{
    struct scen s;
    memset(&s, 0, sizeof s);
    s.turns = 600; s.extra_b = 200; s.dens_a = 40; s.dens_b = 70; s.lat = 6;
    s.resends = 1; s.internal = 1; s.seed0 = 0x5EEDu; s.s0 = 0;
    return s;
}

/* -------------------------------------------------------------- checks -- */
static void t_equal_streams(void)
{
    unsigned trial, bad = 0, gat = 0, blind = 0, cmpd = 0;
    for (trial = 0; trial < 400; trial++) {
        struct scen s = base_scen();
        struct result r;
        s.turns = 300 + rndn(1800); s.dens_a = rndn(140); s.dens_b = rndn(140); s.lat = rndn(12);
        s.s0 = rndn(256); s.seed0 = rnd();
        corrected = (int)(trial & 1u);
        run(&s, &r);
        bad += r.a_hit | r.b_hit;
        gat += (r.gat_a != 0) | (r.gat_b != 0);
        blind += r.blind;
        cmpd += A.ds.valid_pairs ? 1u : 0u;
    }
    corrected = 1;
    printf("STAT equal trials=400 false=%u gather_false=%u blind=%u with_pairs=%u\n", bad, gat, blind, cmpd);
    CHECK("mon.no_false_positive", bad == 0);
    CHECK("gather.no_false_positive", gat == 0);
    CHECK("mon.no_blind", blind == 0);
    CHECK("mon.compares", cmpd == 400);
}

static void t_one_bit(void)
{
    unsigned trial, ok = 0, late = 0, maxlat = 0, same_det = 0, gat_ok = 0, n = 2000;
    for (trial = 0; trial < n; trial++) {
        struct scen s = base_scen();
        struct result r;
        u32 lat;
        s.turns = 400; s.dens_a = rndn(64); s.dens_b = rndn(64); s.lat = rndn(10);
        s.s0 = rndn(256); s.seed0 = rnd();
        s.flip_turn = 100 + rndn(100);
        if (rndn(8) == 0) { s.flip_stone = 1; s.flip_off = rndn(NS); }
        else {
            u32 f = rndn(NHF);
            do s.flip_unit = rndn(NU); while ((s.flip_unit % 5u) == 3u || s.flip_unit == 0);
            s.flip_off = HF[f][0] + (HF[f][1] == 2 ? rndn(2) : 0);
        }
        s.flip_bit = rndn(8);
        corrected = 1;
        run(&s, &r);
        lat = r.a_turn > s.flip_turn ? r.a_turn - s.flip_turn : 0;
        /* the monitor's extended seq = WC2DS_EXT_BASE + the free-running seq */
        if (r.a_hit && r.b_hit && r.oracle_seq != 0xFFFFFFFFu &&
            A.ds.mm_ext - WC2DS_EXT_BASE == r.oracle_seq && B.ds.mm_ext - WC2DS_EXT_BASE == r.oracle_seq)
            ok++;
        if (r.a_hit && lat > maxlat) maxlat = lat;
        if (!r.a_hit || lat > WC2DS_N_TURNS) late++;
        if (r.a_hit && r.a_det == r.b_det) same_det++;
        if (r.gat_a == WC2DS_K_GATHER && r.gat_b == WC2DS_K_GATHER) gat_ok++;
    }
    printf("STAT onebit trials=%u caught_at_oracle=%u late_or_missed=%u max_latency_turns=%u same_detail=%u gather=%u\n",
           n, ok, late, maxlat, same_det, gat_ok);
    CHECK("onebit.caught_at_first_valid_pair", ok == n);
    CHECK("onebit.within_n_turns", late == 0);
    CHECK("onebit.gather_also", gat_ok == n);
    CHECK("detail.same_on_both", same_det == n);
}

static void t_native_blind(void)
{
    /* stock game: gbGameExtraSync is 0 every dispatch, so a state bit that
     * does not change the net_rand call count never reaches +7 */
    unsigned trial, hit = 0, n = 300;
    for (trial = 0; trial < n; trial++) {
        struct scen s = base_scen();
        struct result r;
        s.turns = 500; s.flip_turn = 100 + rndn(100);
        do s.flip_unit = rndn(NU); while ((s.flip_unit % 5u) == 3u || s.flip_unit == 0);
        s.flip_off = 31; s.flip_bit = rndn(8);         /* unitType: no RNG effect in the model */
        corrected = 0;
        run(&s, &r);
        hit += r.a_hit | r.b_hit;
    }
    corrected = 1;
    printf("STAT native_blind trials=%u detected=%u\n", n, hit);
    CHECK("native.state_bit_invisible", hit == 0);
}

static void t_rng_skew(void)
{
    /* stock byte = RNG low 7 bits: a call-count difference d is visible iff
     * d mod 128 != 0 (LCG low bits have period 2^k) */
    static const int D[] = { 1, 2, 3, 64, 127, 129, 128, 256 };
    unsigned i, good = 0;
    for (i = 0; i < sizeof D / sizeof D[0]; i++) {
        struct scen s = base_scen();
        struct result r;
        s.turns = 400; s.flip_turn = 150; s.rng_skew = D[i];
        s.flip_unit = 1;
        corrected = 0;
        /* skew: B draws d extra, then both draw in step again: the evolve
         * consumers see different values, so state diverges too; with the
         * stock hash only the seed is visible */
        run(&s, &r);
        if (((D[i] & 127) != 0) == (r.a_hit != 0)) good++;
        printf("STAT rng_skew d=%d detected=%u\n", D[i], (unsigned)r.a_hit);
    }
    corrected = 1;
    CHECK("native.rng_count_mod128", good == sizeof D / sizeof D[0]);
}

static void t_types_and_dups(void)
{
    struct wc2ds d;
    u8 m[16], p[16];
    u32 r1, r2, r3, r4, r5;
    wc2ds_init(&d, M_ROLE_DIAL, 1);
    wc2ds_begin_match(&d, 0);
    memset(m, 0, sizeof m); memset(p, 0, sizeof p);
    m[0] = 8; m[3] = 0; m[6] = 1; m[7] = 0x80 | 0x11;
    p[0] = 8; p[3] = 0; p[6] = 1; p[7] = 0x80 | 0x11;
    r1 = wc2ds_on_local(&d, m);
    r2 = wc2ds_on_peer(&d, p);
    CHECK("pair.equal_ok", r1 == WC2DS_R_OK && r2 == WC2DS_R_OK && d.agreed == 1);
    r3 = wc2ds_on_peer(&d, p);                              /* resend, same byte */
    CHECK("dup.same_ignored", r3 == WC2DS_R_OK && d.dups == 1 && d.agreed == 1);
    p[7] = 0x80 | 0x12;
    r4 = wc2ds_on_peer(&d, p);                              /* resend, changed */
    CHECK("dup.changed_halts", r4 == WC2DS_R_DUP);
    wc2ds_init(&d, M_ROLE_DIAL, 1);
    wc2ds_begin_match(&d, 0);
    m[3] = 0; m[7] = 0x80 | 0x21; wc2ds_on_local(&d, m);
    p[3] = 0; p[6] = 0x02; p[7] = 0x80 | 0x55;              /* REQUEST for seq 0 */
    r5 = wc2ds_on_peer(&d, p);
    p[6] = 0x03; r5 |= wc2ds_on_peer(&d, p);                /* NOTFOUND */
    p[6] = 0x00; r5 |= wc2ds_on_peer(&d, p);                /* INVALID */
    CHECK("type.internal_ignored", r5 == WC2DS_R_OK && d.compared == 0);
    p[6] = 0x01; p[7] = 0x21;                               /* peer command: no valid bit */
    r5 = wc2ds_on_peer(&d, p);
    CHECK("valid.peer_bit_required", r5 == WC2DS_R_OK && d.compared == 1 && d.valid_pairs == 0);
    wc2ds_init(&d, M_ROLE_DIAL, 1);
    wc2ds_begin_match(&d, 0);
    m[7] = 0x21; wc2ds_on_local(&d, m);                     /* local without valid bit */
    p[6] = 0x01; p[7] = 0x80 | 0x22;
    r5 = wc2ds_on_peer(&d, p);
    CHECK("valid.local_bit_required", r5 == WC2DS_R_OK && d.valid_pairs == 0);
    /* phases: SETUP and REMATCH do not compare */
    wc2ds_init(&d, M_ROLE_DIAL, 1);
    m[7] = 0x80; p[7] = 0x81; p[6] = 1;
    r5 = wc2ds_on_local(&d, m) | wc2ds_on_peer(&d, p);
    CHECK("phase.setup_off", r5 == WC2DS_R_OK && d.compared == 0);
    wc2ds_begin_match(&d, 0);
    wc2ds_end_match(&d);
    r5 = wc2ds_on_local(&d, m) | wc2ds_on_peer(&d, p);
    CHECK("phase.post_compares", r5 == WC2DS_R_MISMATCH);
    wc2ds_rematch(&d);
    m[3] = 1; p[3] = 1;
    r5 = wc2ds_on_local(&d, m) | wc2ds_on_peer(&d, p);
    CHECK("phase.rematch_off", r5 == WC2DS_R_OK);
}

static void t_wrap(void)
{
    /* 2000 turns from s0 = 250: the 8-bit seq wraps ~8 times */
    struct scen s = base_scen();
    struct result r;
    s.turns = 2000; s.s0 = 250; s.dens_a = 30; s.dens_b = 30;
    run(&s, &r);
    printf("STAT wrap agreed=%lu compared=%lu\n", (unsigned long)A.ds.agreed, (unsigned long)A.ds.compared);
    CHECK("seq.wraps_clean", !r.a_hit && !r.b_hit && A.ds.agreed > 1500u);
}

static void t_lag(void)
{
    /* lag bound (derived): |local - peer| <= ~30 seqs; the ring must hold it */
    struct scen s = base_scen();
    struct result r;
    s.turns = 800; s.lat = 40; s.dens_a = 0; s.dens_b = 0;
    run(&s, &r);
    printf("STAT lag40 blind=%lu agreed=%lu\n", (unsigned long)r.blind, (unsigned long)A.ds.agreed);
    CHECK("ring.lag40_no_blind", r.blind == 0 && !r.a_hit);
}

static void t_gather(void)
{
    u8 l[8], p[8];
    memset(l, 0, 8); memset(p, 0, 8);
    l[3] = 5; p[3] = 5; l[7] = 0x80 | 3; p[7] = 0x80 | 3;
    CHECK("gather.equal", wc2ds_gather_check(l, p, 2) == 0);
    p[7] = 0x80 | 4;
    CHECK("gather.differ", wc2ds_gather_check(l, p, 2) == WC2DS_K_GATHER);
    CHECK("gather.peer_not_valid_node", wc2ds_gather_check(l, p, 1) == 0);
    p[7] = 4;
    CHECK("gather.peer_bit", wc2ds_gather_check(l, p, 2) == 0);
    p[7] = 0x80 | 4; l[7] = 3;
    CHECK("gather.local_bit", wc2ds_gather_check(l, p, 2) == 0);
    l[7] = 0x80 | 3; p[3] = 6;
    CHECK("gather.seq_differ", wc2ds_gather_check(l, p, 2) == WC2DS_K_GSEQ);
    p[7] = 0x80 | 3;
    CHECK("gather.seq_before_bytes", wc2ds_gather_check(l, p, 2) == WC2DS_K_GSEQ);
}

static void t_detail(void)
{
    u32 a = wc2ds_detail(WC2DS_K_MON, 0x1C3u, 0x91u, 0x95u, M_ROLE_DIAL);
    u32 b = wc2ds_detail(WC2DS_K_MON, 0x1C3u, 0x95u, 0x91u, M_ROLE_WAIT);
    CHECK("detail.layout", a == 0x01C39195UL);
    CHECK("detail.role_ordered", a == b);
    CHECK("detail.code", WC2DS_E_DESYNC == M_E_DESYNC);
    CHECK("detail.kinds_distinct", WC2DS_K_MON == 1 && WC2DS_K_DUP == 2 && WC2DS_K_GATHER == 3 &&
          WC2DS_K_GSEQ == 4 && WC2DS_K_FE_SEND == 5 && WC2DS_K_FE_RECV == 6 && WC2DS_K_SYNC_START == 7);
}

static void t_hash(void)
{
    struct gstate s;
    u32 u, f, bit, h0, i, fog_moved = 0, hb; unsigned miss = 0, tried = 0;
    state_init(&s, 99);
    h0 = wc2ds_fold7(hash_state(&s));
    for (u = 0; u < NU; u++) {
        if ((u % 5u) == 3u) continue;
        for (f = 0; f < NHF; f++)
            for (bit = 0; bit < 8u * HF[f][1]; bit++) {
                u8 *p = s.units + u * M_UNIT_STRIDE + HF[f][0] + (bit >> 3);
                *p ^= (u8)(1u << (bit & 7u));
                if (wc2ds_fold7(hash_state(&s)) == h0) miss++;
                tried++;
                *p ^= (u8)(1u << (bit & 7u));
            }
    }
    for (i = 0; i < NE * 8u; i++) {
        s.enemy[i >> 3] ^= (u8)(1u << (i & 7u));
        if (wc2ds_fold7(hash_state(&s)) == h0) miss++;
        tried++;
        s.enemy[i >> 3] ^= (u8)(1u << (i & 7u));
    }
    for (i = 0; i < NS * 8u; i++) {
        s.stone[i >> 3] ^= (u8)(1u << (i & 7u));
        if (wc2ds_fold7(hash_state(&s)) == h0) miss++;
        tried++;
        s.stone[i >> 3] ^= (u8)(1u << (i & 7u));
    }
    printf("STAT hash single_bit_flips=%u missed=%u\n", tried, miss);
    CHECK("hash.every_single_bit", miss == 0 && tried > 4000u);
    CHECK("hash.fold7_range", wc2ds_fold7(0xFFFFFFFFUL) < 0x80u && wc2ds_fold7(0x80u) != 0u);
    /* excluded (fog/visibility, per-console risk): +32 masked, +33 visMask */
    hb = hash_state(&s);
    for (u = 0; u < NU; u++) {
        s.units[u * M_UNIT_STRIDE + 32] ^= 0x5Au; s.units[u * M_UNIT_STRIDE + 33] ^= 0xA5u;
    }
    fog_moved = hash_state(&s) != hb;
    CHECK("hash.excludes_fog_fields", !fog_moved);
    /* a free unit (flag word +22 bit 0) is skipped like the game skips it */
    hb = hash_state(&s);
    s.units[3 * M_UNIT_STRIDE + 26] ^= 0xFFu;
    CHECK("hash.skips_free_units", hash_state(&s) == hb);
    /* Task 7c: every single-bit change of glLumber / glOil (8 x u32 each) moves the folded hash */
    miss = 0; tried = 0;
    h0 = wc2ds_fold7(hash_state(&s));
    for (i = 0; i < NS * 8u; i++) {
        s.lumber[i >> 3] ^= (u8)(1u << (i & 7u));
        if (wc2ds_fold7(hash_state(&s)) == h0) miss++;
        tried++;
        s.lumber[i >> 3] ^= (u8)(1u << (i & 7u));
        s.oil[i >> 3] ^= (u8)(1u << (i & 7u));
        if (wc2ds_fold7(hash_state(&s)) == h0) miss++;
        tried++;
        s.oil[i >> 3] ^= (u8)(1u << (i & 7u));
    }
    printf("STAT hash lumber_oil_flips=%u missed=%u\n", tried, miss);
    CHECK("hash.covers_lumber_oil", miss == 0 && tried == NS * 16u);
    /* RC U1: every single-bit change of gSelected (512 B) moves the folded hash, so a selection fork
     * halts at once instead of when an order applies to the forked selection */
    miss = 0; tried = 0;
    h0 = wc2ds_fold7(hash_state(&s));
    for (i = 0; i < NSEL * 8u; i++) {
        s.sel[i >> 3] ^= (u8)(1u << (i & 7u));
        if (wc2ds_fold7(hash_state(&s)) == h0) miss++;
        tried++;
        s.sel[i >> 3] ^= (u8)(1u << (i & 7u));
    }
    printf("STAT hash selected_flips=%u missed=%u\n", tried, miss);
    CHECK("hash.covers_selected", miss == 0 && tried == NSEL * 8u);
}

static void t_saturn_model(void)
{
    u32 i, k; unsigned nz = 0, real_nz = 0;
    u8 m[208];
    CHECK("rotl.saturn_returns_minus1", wc2ds_sat_rotl(0x12345678UL, 3) == 0xFFFFFFFFUL &&
          wc2ds_sat_rotl(0x1UL, 1) == 0xFFFFFFFFUL && wc2ds_sat_rotl(0x1UL, 32) == 0xFFFFFFFFUL);
    CHECK("rotl.saturn_zero_shift", wc2ds_sat_rotl(0x12345678UL, 0) == 0x12345678UL);
    for (i = 0; i < 2000; i++) {
        u32 len = 8u + rndn(201), sum = M_CSUM_SEED;
        for (k = 0; k < len; k++) m[k] = (u8)rnd();
        m[0] = (u8)len;
        if (wc2ds_sat_checksum(m) != 0u) nz++;
        m[4] = m[5] = 0;
        for (k = 0; k < len; k++) { sum ^= m[k]; sum = real_rotl(sum, 3); }
        if ((((sum >> 16) ^ sum) & 0xFFFFu) != 0u) real_nz++;
    }
    printf("STAT checksum msgs=2000 saturn_nonzero=%u real_rotl_nonzero=%u\n", nz, real_nz);
    CHECK("csum.saturn_always_zero", nz == 0);
    CHECK("csum.real_rotl_would_not_be", real_nz > 1900u);
}

static void t_check_word(void)
{
    unsigned trial, post_eq = 0, match_eq = 0, rem_eq = 0, edge = 0, sens = 0, setup_eq = 0, bump = 0, n = 300;
    struct wc2ds a, b;
    for (trial = 0; trial < n; trial++) {
        struct scen s = base_scen();
        struct result r;
        s.turns = 200 + rndn(600); s.extra_b = rndn(300); s.lat = rndn(10);
        s.dens_a = rndn(100); s.dens_b = rndn(100); s.s0 = rndn(256); s.seed0 = rnd();
        run(&s, &r);
        /* POST: after the match the two consoles' states and streams differ
         * (B played extra_b more turns alone): the word must not */
        post_eq += r.cw_post_a == r.cw_post_b;
        /* MATCH: after a full leave both hold the same pair set, met in
         * different arrival orders: the in-match word must agree */
        A.ds.phase = WC2DS_PH_MATCH; B.ds.phase = WC2DS_PH_MATCH;
        match_eq += wc2ds_check_word(&A.ds) == wc2ds_check_word(&B.ds);
        sens += wc2ds_check_word(&A.ds) != r.cw_post_a;
        A.ds.phase = WC2DS_PH_POST; B.ds.phase = WC2DS_PH_POST;
        wc2ds_rematch(&A.ds); wc2ds_rematch(&B.ds);
        rem_eq += wc2ds_check_word(&A.ds) == wc2ds_check_word(&B.ds);
        edge += wc2ds_check_word(&A.ds) == r.cw_post_a;      /* POST == REMATCH: no edge */
    }
    /* in-match word follows the game's agreed sync bytes */
    {
        u8 m[8] = { 8, 0, 0, 0, 0, 0, 1, 0x80 | 0x10 };
        u32 w1, w2;
        wc2ds_init(&a, M_ROLE_DIAL, 77); wc2ds_begin_match(&a, 0);
        wc2ds_init(&b, M_ROLE_DIAL, 77); wc2ds_begin_match(&b, 0);
        wc2ds_on_local(&a, m); wc2ds_on_peer(&a, m);
        m[7] = 0x80 | 0x11;
        wc2ds_on_local(&b, m); wc2ds_on_peer(&b, m);
        w1 = wc2ds_check_word(&a); w2 = wc2ds_check_word(&b);
        sens += (w1 != w2) ? 1000u : 0u;
    }
    /* POST must not depend on match state at all: pairs still compared after
     * H-END (in-flight messages of the match) leave the word unchanged */
    {
        u8 m[8] = { 8, 0, 0, 0, 0, 0, 1, 0x80 | 0x10 };
        u32 w_post, k, moved = 0;
        wc2ds_init(&a, M_ROLE_DIAL, 99); wc2ds_begin_match(&a, 0);
        wc2ds_on_local(&a, m); wc2ds_on_peer(&a, m);
        wc2ds_end_match(&a);
        w_post = wc2ds_check_word(&a);
        for (k = 1; k < 40; k++) {
            m[3] = (u8)k; m[7] = (u8)(0x80 | k);
            wc2ds_on_local(&a, m); wc2ds_on_peer(&a, m);
            moved += wc2ds_check_word(&a) != w_post;
        }
        CHECK("cw.post_ignores_ledger", moved == 0 && a.agreed == 40);
    }
    /* Over the in-order the network stream each pair is compared when its later
     * half arrives, so both consoles compare in seq order anyway; the ledger
     * is still summarised order-independently (defence): a permuted feed of
     * the same pair set gives the same MATCH word */
    {
        static const u32 P[12] = { 5, 3, 4, 0, 1, 2, 9, 7, 8, 6, 11, 10 };
        u8 m[8] = { 8, 0, 0, 0, 0, 0, 1, 0 };
        u32 k;
        wc2ds_init(&a, M_ROLE_DIAL, 5); wc2ds_begin_match(&a, 0);
        wc2ds_init(&b, M_ROLE_WAIT, 5); wc2ds_begin_match(&b, 0);
        for (k = 0; k < 12; k++) {
            m[3] = (u8)k; m[7] = (u8)(0x80 | (k * 7u));
            wc2ds_on_local(&a, m); wc2ds_on_peer(&a, m);
        }
        for (k = 0; k < 12; k++) {
            m[3] = (u8)P[k]; m[7] = (u8)(0x80 | (P[k] * 7u));
            wc2ds_on_local(&b, m);
        }
        for (k = 0; k < 12; k++) {
            m[3] = (u8)P[11 - k]; m[7] = (u8)(0x80 | (P[11 - k] * 7u));
            wc2ds_on_peer(&b, m);
        }
        CHECK("cw.permuted_feed", a.agreed == 12 && b.agreed == 12 &&
              wc2ds_check_word(&a) == wc2ds_check_word(&b));
    }
    wc2ds_init(&a, M_ROLE_DIAL, 0x1234); wc2ds_init(&b, M_ROLE_WAIT, 0x1234);
    setup_eq = wc2ds_check_word(&a) == wc2ds_check_word(&b);
    {
        u32 w0 = wc2ds_check_word(&a), s0 = a.session;
        wc2ds_begin_match(&a, 0); wc2ds_end_match(&a);
        bump = a.session == s0 + 1u && wc2ds_check_word(&a) != w0;
    }
    printf("STAT checkword trials=%u post_eq=%u match_eq=%u rematch_eq=%u no_edge=%u sens=%u\n",
           n, post_eq, match_eq, rem_eq, edge, sens);
    CHECK("cw.post_match_independent", post_eq == n);
    CHECK("cw.match_order_independent", match_eq == n);
    CHECK("cw.match_uses_game_state", sens >= 1000u + n);
    CHECK("cw.rematch_equal", rem_eq == n);
    CHECK("cw.no_phase_edge", edge == n);
    CHECK("cw.setup_equal", setup_eq);
    CHECK("cw.session_bump", bump);
}

/* Task 7b: the peer half of the monitor reads whole messages out of the
 * NET_DRIVER's RX ring (wc2_net.h layout: free-running write index, ring
 * index & (size - 1), messages contiguous, byte 0 = bMsgLen), from a cursor.
 * A 64-B ring here so messages wrap. */
#define RW_SIZE 64u
static u8 rw_ring[RW_SIZE];
static u32 rw_wr;

static void rw_put(const u8 *m)
{
    u32 i;
    for (i = 0; i < m[0]; i++)
        rw_ring[(rw_wr + i) & (RW_SIZE - 1u)] = m[i];
    rw_wr += m[0];
}

static void rw_msg(u8 *m, u32 len, u32 seq, u32 sync)
{
    memset(m, 0, 32);
    m[0] = (u8)len; m[3] = (u8)seq; m[6] = 1; m[7] = (u8)sync;
}

static void t_rx_walk(void)
{
    struct wc2ds d;
    u8 m[32];
    u32 cur = 0, r, k, ok = 1, inc_agreed;

    /* 40 messages of 8..20 B through a 64-B ring (wraps ~8 times), fed one
     * pair at a time as the NET_DRIVER would: every one is paired */
    wc2ds_init(&d, M_ROLE_DIAL, 3); wc2ds_begin_match(&d, 0);
    rw_wr = 0; cur = 0;
    for (k = 0; k < 40; k++) {
        rw_msg(m, 8u + (k * 5u) % 13u, k, 0x80 | (k & 0x7F));
        wc2ds_on_local(&d, m);
        rw_put(m);
        r = wc2ds_rx_walk(&d, rw_ring, RW_SIZE - 1u, &cur, rw_wr);
        ok &= r == WC2DS_R_OK && cur == rw_wr;
    }
    inc_agreed = d.agreed;
    CHECK("walk.each_message_once", ok && inc_agreed == 40 && d.dups == 0);

    /* two messages completed before one walk (a late call): both fed */
    wc2ds_init(&d, M_ROLE_DIAL, 3); wc2ds_begin_match(&d, 0);
    rw_wr = 0; cur = 0;
    for (k = 0; k < 2; k++) {
        rw_msg(m, 12, k, 0x80 | 5); wc2ds_on_local(&d, m); rw_put(m);
    }
    r = wc2ds_rx_walk(&d, rw_ring, RW_SIZE - 1u, &cur, rw_wr);
    CHECK("walk.batch", r == WC2DS_R_OK && d.agreed == 2 && cur == rw_wr);

    /* a differing +7 is reported with the cursor past that message */
    rw_msg(m, 8, 2, 0x80 | 6); wc2ds_on_local(&d, m);
    m[7] = 0x80 | 7; rw_put(m);
    r = wc2ds_rx_walk(&d, rw_ring, RW_SIZE - 1u, &cur, rw_wr);
    CHECK("walk.mismatch_reported", r == WC2DS_R_MISMATCH && cur == rw_wr && d.mm_kind == WC2DS_K_MON);

    /* the stream was rebuilt (wc2_net_setup zeroes rx_wr): the cursor restarts */
    wc2ds_init(&d, M_ROLE_DIAL, 3); wc2ds_begin_match(&d, 0);
    cur = 500; rw_wr = 0;
    rw_msg(m, 8, 0, 0x80 | 9); wc2ds_on_local(&d, m); rw_put(m);
    r = wc2ds_rx_walk(&d, rw_ring, RW_SIZE - 1u, &cur, rw_wr);
    CHECK("walk.reset_restarts", r == WC2DS_R_OK && d.agreed == 1 && cur == rw_wr);

    /* nothing new: no feed */
    r = wc2ds_rx_walk(&d, rw_ring, RW_SIZE - 1u, &cur, rw_wr);
    CHECK("walk.idle", r == WC2DS_R_OK && d.agreed == 1 && d.dups == 0);

    /* a corrupt length byte (never written by wc2_net_rx_byte) ends the walk
     * at wr instead of looping */
    rw_ring[rw_wr & (RW_SIZE - 1u)] = 0; rw_wr += 8;
    r = wc2ds_rx_walk(&d, rw_ring, RW_SIZE - 1u, &cur, rw_wr);
    CHECK("walk.bad_len_bounded", r == WC2DS_R_OK && cur == rw_wr);
}

/* Task 7b drain (paired run desync_plant-2, measured: the first detector
 * halted at once; its peer never held the pair and showed a library error).
 * Fix round 1 (task-7b-review.md I-1): the drain waits for the packet that
 * carries the last byte of THIS console's message of the mismatching
 * sequence (TX end index noted at pfnWrite, packet found in a log of
 * (tag, TX read index after slicing)), not for the whole TX backlog: under
 * order traffic the backlog kept the detector busy while its peer, which
 * needed only that one message, had nothing left to exchange with.
 * Peer-has-it rule: my returned own tag >= mark + q (the peer can only have
 * sent what I returned after it had my packet `mark`). Then
 * WC2DS_DRAIN_EXTRA pairs for the peer's own drain; none if the condition
 * already held before any drain exchange. */
static void t_drain(void)
{
    struct wc2ds_drain x;
    struct wc2ds_txlog lg;
    u32 tab[256], own, n, ok, tag, k;
    u8 m[8] = { 8, 0, 0, 0x40, 0, 0, 1, 0x85 };

    /* TX end per sequence (pfnWrite), internal types ignored */
    for (k = 0; k < 256; k++) tab[k] = 0;
    wc2ds_txend_note(tab, m, 500);
    m[6] = 0x02; wc2ds_txend_note(tab, m, 900);             /* REQUEST: +3 = "which seq" */
    CHECK("drain.txend_per_seq", tab[0x40] == 500 && wc2ds_txend_get(tab, 0x40, 4000) == 500);
    CHECK("drain.txend_unknown_is_backlog", wc2ds_txend_get(tab, 0x41, 4000) == 4000);

    /* packet log: the first packet whose post-slice read index reached the end */
    wc2ds_txlog_init(&lg);
    for (k = 0; k < 40; k++)
        wc2ds_txlog_note(&lg, 100 + k, 8 * (k + 1));        /* packet 100+k sliced up to 8(k+1) */
    ok = wc2ds_txlog_tag(&lg, 8 * 30 + 3, &tag) && tag == 130;
    ok &= wc2ds_txlog_tag(&lg, 8 * 40 + 1, &tag) == 0;      /* not sliced yet */
    ok &= wc2ds_txlog_tag(&lg, 8, &tag) && tag == 100 + 40 - WC2DS_TXLOG;  /* older than the log: oldest */
    CHECK("drain.txlog_finds_packet", ok);
    wc2ds_txlog_init(&lg);
    wc2ds_txlog_note(&lg, 0xFFFF, 16); wc2ds_txlog_note(&lg, 0x10000, 24);
    CHECK("drain.txlog_tag_16bit", wc2ds_txlog_tag(&lg, 20, &tag) && tag == 0x0000);

    /* I-1: a large backlog after the mismatching message does not hold the
     * drain: its message is in packet 30, q = 2, so the drain ends EXTRA
     * pairs after own tag 32 came back, whatever the backlog */
    wc2ds_drain_init(&x);
    ok = wc2ds_drain_done(&x, 0, 0, 20, 2) == 0 && !x.marked;   /* message not sliced yet */
    ok &= wc2ds_drain_done(&x, 1, 30, 21, 2) == 0 && x.mark == 30;
    CHECK("drain.waits_until_sliced", ok);
    ok = 1;
    for (own = 22; own < 32; own++)
        ok &= wc2ds_drain_done(&x, 1, 30, own, 2) == 0;
    CHECK("drain.waits_for_mark_plus_q", ok && !x.after);   /* own 30, 31 < mark + q */
    n = 0;
    for (own = 32; own < 80 && !wc2ds_drain_done(&x, 1, 30, own, 2); own++)
        n++;
    CHECK("drain.extra_pairs", n == WC2DS_DRAIN_EXTRA && WC2DS_DRAIN_EXTRA >= 4u);

    /* the condition already holds at entry (own 40 >= mark 30 + q): still
     * WC2DS_DRAIN_EXTRA pairs, which the peer's own drain needs (re-review
     * I-1b: the old "no drain at all" shortcut left it blocked) */
    wc2ds_drain_init(&x);
    n = 0;
    for (own = 40; own < 80 && !wc2ds_drain_done(&x, 1, 30, own, 2); own++)
        n++;
    CHECK("drain.extra_even_when_peer_has_it", n == WC2DS_DRAIN_EXTRA);

    /* the 16-bit packet tag wraps: mark 0xFFFE, q 3 -> own tag 0x0001 */
    wc2ds_drain_init(&x);
    ok = wc2ds_drain_done(&x, 1, 0xFFFEu, 0xFFF0u, 3) == 0;
    for (own = 0xFFF1u; own < 0x10001u; own++)
        ok &= wc2ds_drain_done(&x, 1, 0xFFFEu, own & 0xFFFFu, 3) == 0 && !x.after;
    n = 0;
    for (own = 0x10001u; own < 0x10040u && !wc2ds_drain_done(&x, 1, 0xFFFEu, own & 0xFFFFu, 3); own++)
        n++;
    CHECK("drain.tag_wraps", ok && n == WC2DS_DRAIN_EXTRA);
}

/* Task 7b re-review I-1b: TWO consoles running wc2ds_drain_done against
 * each other (the reviewer's drain2.py model). Lockstep depth q: exchange k
 * hands packet k to the library and returns pair k - q, which needs the
 * peer's packet k - q (zero line latency: optimistic for the peer). A's
 * message of the mismatching sequence ends in its packet markA, B's in
 * markB. Each console detects when the pair carrying the OTHER's last byte
 * returns, then drains (entry call with its returned own tag, then one call
 * per exchange) and halts. A console that needs an exchange the halted peer
 * can no longer serve is blocked: on hardware the library's FFFFFE56. */
static int drain2_both_halt(u32 q, u32 markA, u32 markB)
{
    struct { u32 k, mark, peer_mark; int det, halted; struct wc2ds_drain x; } c[2];
    u32 i, it, k, r, o;

    memset(c, 0, sizeof c);
    c[0].mark = markA; c[0].peer_mark = markB;
    c[1].mark = markB; c[1].peer_mark = markA;
    for (it = 0; it < 100000u; it++) {
        if (c[0].halted && c[1].halted)
            return 1;
        for (i = 0; i < 2u; i++) {
            if (c[i].halted)
                continue;
            o = i ^ 1u;
            k = c[i].k;
            if (k >= q && k - q >= c[o].k) {     /* needs the peer's packet k - q */
                if (c[o].halted)
                    return 0;                    /* blocked against a halted peer */
                continue;
            }
            c[i].k = k + 1u;
            if (k < q)
                continue;                        /* prefill: no pair returned */
            r = k - q;                           /* own tag in the returned pair */
            if (!c[i].det) {
                if (r != c[i].peer_mark)
                    continue;
                c[i].det = 1;
                wc2ds_drain_init(&c[i].x);
            }
            if (wc2ds_drain_done(&c[i].x, k >= c[i].mark, c[i].mark, r, q))
                c[i].halted = 1;
        }
    }
    return 0;
}

static void t_drain2(void)
{
    static const u32 Q[] = { 2, 3, 6 };
    u32 qi, gap, ok = 0, n = 0;
    for (qi = 0; qi < 3u; qi++)
        for (gap = 0; gap <= 3u * Q[qi] + 2u; gap++) {
            ok += drain2_both_halt(Q[qi], 40, 40 + gap);
            ok += drain2_both_halt(Q[qi], 40 + gap, 40);
            n += 2;
        }
    printf("STAT drain2 both_halt=%lu/%lu\n", (unsigned long)ok, (unsigned long)n);
    CHECK("drain.two_console_uneven", ok == n && n == 2u * (9u + 12u + 21u));
}

/* ---- RC I-2 (final-review.md I-2): the end-of-match outcome check at H-END ----
 * Each console sends its own gwGameMode (0x060F682C) in one port barrier; the verdict is computed from the
 * returned pair (DIAL's packet, WAIT's packet), so both consoles decide the same. Legal: one VICTORY (6) and one
 * LOSS (7), or a draw, both LOSS (RC round 2, user decision: a simultaneous elimination is a real outcome,
 * task-rc-review.md I-1). Constants hard-coded here (saturn-map.md: 6 VICTORY, 7 LOSS). */
#define M_OUT_MAGIC 0x4F550000UL
static void t_outcome(void)
{
    u32 a, b, legal = 0, i, j;
    CHECK("outcome.word_layout", wc2ds_outcome_word(6u) == (M_OUT_MAGIC | 6u) &&
          wc2ds_outcome_word(0x12345u) == (M_OUT_MAGIC | 0x2345u));
    a = wc2ds_outcome_detail(wc2ds_outcome_word(6u), wc2ds_outcome_word(7u));
    b = wc2ds_outcome_detail(wc2ds_outcome_word(7u), wc2ds_outcome_word(6u));
    CHECK("outcome.victory_loss_passes", a == 0u && b == 0u);
    CHECK("outcome.double_victory_halts", wc2ds_outcome_detail(wc2ds_outcome_word(6u), wc2ds_outcome_word(6u))
          == 0x08000606UL);
    CHECK("outcome.draw_passes", wc2ds_outcome_detail(wc2ds_outcome_word(7u), wc2ds_outcome_word(7u)) == 0u);
    CHECK("outcome.detail_dial_first", wc2ds_outcome_detail(wc2ds_outcome_word(6u), wc2ds_outcome_word(3u))
          == 0x08000603UL && wc2ds_outcome_detail(wc2ds_outcome_word(3u), wc2ds_outcome_word(6u)) == 0x08000306UL);
    for (i = 0; i < 16u; i++)
        for (j = 0; j < 16u; j++)
            if (!wc2ds_outcome_detail(wc2ds_outcome_word(i), wc2ds_outcome_word(j)))
                legal++;
    CHECK("outcome.only_three_legal", legal == 3u);
    CHECK("outcome.magic_required", wc2ds_outcome_detail(6u, 7u) != 0u && wc2ds_outcome_detail(7u, 6u) != 0u &&
          wc2ds_outcome_detail(M_OUT_MAGIC | 6u, 7u) != 0u);
    CHECK("outcome.kind", WC2DS_K_OUTCOME == 8u && WC2DS_K_OUTCOME_BAR >= 0x60u && WC2DS_K_OUTCOME_BAR <= 0x6Fu);
}

int main(int argc, char **argv)
{
    (void)argc; (void)argv;
    t_detail();
    t_gather();
    t_types_and_dups();
    t_saturn_model();
    t_hash();
    t_wrap();
    t_lag();
    t_equal_streams();
    t_one_bit();
    t_native_blind();
    t_rng_skew();
    t_check_word();
    t_rx_walk();
    t_drain();
    t_drain2();
    t_outcome();
    printf("STAT pass=%lu fail=%d\n", npass, fails);
    printf("RESULT %s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}
