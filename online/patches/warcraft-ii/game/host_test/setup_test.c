/*
 * setup_test.c -- host checks of wc2_setup.h (Task 4, pure part): the setup
 * handshake record, host-wins merge, per-console race, hash verify, the
 * never -1 scenario rule and the game-variable write table.
 *
 * Transport model (MODELED, not the glue): xb_port_sync is DIAL-authoritative
 * (glue/barrier.c sync_kind: afterwards both consoles hold DIAL's bytes); a
 * non-comparing xb_barrier_ex leaves the pair in xb_g.m (DIAL) / xb_g.s (WAIT)
 * on both consoles (glue/lockstep.c l.282). Both are reproduced here as plain
 * copies. Game memory is MODELED as the cells the table writes, each seeded
 * with this console's own junk (different backup RAM / local defaults, D15).
 *
 * The PM_SET_SPEED dispatch model uses the constants measured from 1.BIN
 * (packet_process switch 0x06024484-0x060244A4: index = type - 1, 16-bit
 * offsets from 0x060244A8; type 0x27 -> 0x060246D0 stores gOptions.speed;
 * offset 0x066E -> 0x06024B16, the common exit). They are hard-coded HERE,
 * not taken from the header, so a wrong header constant goes RED.
 * tests/test_wc2_setup.py re-derives them from the original bytes.
 *
 * Output: PASS/FAIL <name> lines, "REC <hex>" + "HASH <hex>" for a fixed
 * record (the Python side recomputes the CRC with zlib), RESULT PASS/FAIL.
 * usage: setup_test all
 */
#include <stdio.h>
#include <string.h>
#include "wc2_setup.h"
#include "session_logic.h"      /* xb_barrier_pair: the glue's own tail rule */

static int fails;
static unsigned long npass;
#define CHECK(name, cond) do { if (cond) { printf("PASS %s\n", name); npass++; } \
                               else { printf("FAIL %s\n", name); fails++; } } while (0)

/* measured constants (see header comment); independent of wc2_setup.h */
#define M_SW_ENTRY_27   0x060244F4UL
#define M_SW_BASE       0x060244A8UL
#define M_CASE_27       0x060246D0UL
#define M_SW_ORIG_27    0x0228u
#define M_SCEN_SEL      0x00212E1CUL
#define M_LFLAGS        0x002B7BD0UL
#define M_COMP_OPP      0x002D007CUL
#define M_SPEED         0x002B7888UL
#define M_SIDETBL       0x060D5734UL

static unsigned rng_s = 0x2545F491u;
static unsigned rnd(void)
{
    rng_s ^= rng_s << 13; rng_s ^= rng_s >> 17; rng_s ^= rng_s << 5;
    return rng_s;
}

/* ---------------------------------------------------------- memory model */
#define NCELL 7
struct cell { unsigned long addr; unsigned width; unsigned long val; int written; };
struct mem { struct cell c[NCELL]; int unknown_writes; };

static void mem_seed(struct mem *m)
{
    static const unsigned long a[NCELL] = { M_SCEN_SEL, M_LFLAGS, M_COMP_OPP, M_SPEED,
                                            M_SW_ENTRY_27, M_SIDETBL, M_SIDETBL + 1 };
    static const unsigned w[NCELL] = { 32, 32, 8, 32, 16, 8, 8 };
    int i;
    memset(m, 0, sizeof *m);
    for (i = 0; i < NCELL; i++) {
        m->c[i].addr = a[i];
        m->c[i].width = w[i];
        m->c[i].val = rnd() & (w[i] == 32 ? 0xFFFFFFFFUL : w[i] == 16 ? 0xFFFFUL : 0xFFUL);
    }
    /* the game's own table entry is the original until the glue writes it */
    m->c[4].val = M_SW_ORIG_27;
}

static struct cell *mem_cell(struct mem *m, unsigned long addr)
{
    int i;
    for (i = 0; i < NCELL; i++)
        if (m->c[i].addr == addr)
            return &m->c[i];
    return NULL;
}

static void mem_apply(struct mem *m, const struct wc2su_write *w, u32 n)
{
    u32 i;
    for (i = 0; i < n; i++) {
        struct cell *c = mem_cell(m, w[i].addr);
        if (!c || c->width != w[i].width) { m->unknown_writes++; continue; }
        c->val = w[i].val;
        c->written = 1;
    }
}

static int mem_equal(const struct mem *a, const struct mem *b)
{
    int i;
    for (i = 0; i < NCELL; i++)
        if (a->c[i].val != b->c[i].val)
            return 0;
    return 1;
}

static unsigned long mem_get(struct mem *m, unsigned long addr)
{
    struct cell *c = mem_cell(m, addr);
    return c ? c->val : 0xDEADBEEFUL;
}

/* PM_SET_SPEED through the game's dispatch (model, measured constants):
 * the entry at M_SW_ENTRY_27 decides whether type 0x27 reaches the store. */
static unsigned long dispatch_set_speed(struct mem *m, unsigned long cur, unsigned idx)
{
    unsigned long target = M_SW_BASE + mem_get(m, M_SW_ENTRY_27);
    return target == M_CASE_27 ? ((unsigned long)idx << 5) : cur;
}

/* ------------------------------------------------------- console model */
struct local_state {          /* this console's screen globals (junk allowed) */
    s32 scenario; u32 lflags, speed, race;
};

struct console {
    struct wc2su_rec rec;     /* merged */
    u32 err;                  /* first refusal, WC2SU_OK if none */
    u32 hash, verdict, nw;
    struct wc2su_write w[WC2SU_NWRITES_MAX];
    struct mem mem;
};

static void to_local(const struct local_state *s, struct wc2su_local *l)
{
    l->scenario = s->scenario; l->lflags = s->lflags; l->speed = s->speed; l->race = s->race;
}

/* One handshake on both consoles. fault: XOR mask applied to one byte of the
 * record as WAIT adopts it (a modeled transport/memory fault), 0 = none. */
static void handshake(const struct local_state *dial, const struct local_state *wait,
                      struct console *cd, struct console *cw, unsigned fault_byte, unsigned fault_mask)
{
    u8 buf_d[WC2SU_REC_LEN], buf_w[WC2SU_REC_LEN], adopt_w[WC2SU_REC_LEN];
    struct wc2su_local ld, lw;
    struct wc2su_rec rd, rw;
    u32 ed, ew, race_word_d, race_word_w;

    memset(buf_w, 0xA5, sizeof buf_w);
    memset(&rd, 0, sizeof rd);
    memset(&rw, 0, sizeof rw);
    to_local(dial, &ld);
    to_local(wait, &lw);
    cd->err = cw->err = WC2SU_OK;
    ed = wc2su_propose(WC2SU_ROLE_DIAL, &ld, buf_d);
    ew = wc2su_propose(WC2SU_ROLE_WAIT, &lw, buf_w);
    if (ed != WC2SU_OK) { cd->err = cw->err = ed; return; }   /* DIAL refuses Start */
    (void)ew;
    /* xb_port_sync: DIAL authoritative */
    memcpy(adopt_w, buf_d, sizeof adopt_w);
    if (fault_mask)
        adopt_w[fault_byte] ^= (u8)fault_mask;
    cd->err = wc2su_unpack(buf_d, &rd);
    cw->err = wc2su_unpack(adopt_w, &rw);
    /* race barrier: m = DIAL word, s = WAIT word, on both */
    race_word_d = wc2su_race_word(ld.race);
    race_word_w = wc2su_race_word(lw.race);
    (void)race_word_d;
    if (cd->err == WC2SU_OK) cd->err = wc2su_merge(&rd, race_word_w, &cd->rec);
    if (cw->err == WC2SU_OK) cw->err = wc2su_merge(&rw, race_word_w, &cw->rec);
    cd->hash = cd->err == WC2SU_OK ? wc2su_hash(&cd->rec) : 0;
    cw->hash = cw->err == WC2SU_OK ? wc2su_hash(&cw->rec) : 0;
    /* hash barrier: both consoles see m = (DIAL hash, err), s = (WAIT hash, err) */
    cd->verdict = wc2su_verdict(cd->hash, cd->err, cw->hash, cw->err);
    cw->verdict = wc2su_verdict(cd->hash, cd->err, cw->hash, cw->err);
    if (cd->verdict != WC2SU_OK || cw->verdict != WC2SU_OK)
        return;
    cd->nw = wc2su_writes(&cd->rec, cd->w);
    cw->nw = wc2su_writes(&cw->rec, cw->w);
    mem_apply(&cd->mem, cd->w, cd->nw);
    mem_apply(&cw->mem, cw->w, cw->nw);
}

/* valid host choices, as the Custom Settings dialog can produce them
 * (2.BIN 0x0020A214: resources 0/0x1000/0x2000/0x3000, units 0/0x200,
 * terrain 0/0x4000/0x8000/0xC000/0x1C000) */
static void random_host(struct local_state *s)
{
    static const u32 res[4] = { 0, 0x1000, 0x2000, 0x3000 };
    static const u32 ter[5] = { 0, 0x4000, 0x8000, 0xC000, 0x1C000 };
    s->scenario = (s32)(rnd() % 0x60u);
    s->lflags = res[rnd() % 4u] | ((rnd() & 1u) ? 0x200u : 0u) | ter[rnd() % 5u];
    s->speed = (rnd() % 7u) << 5;
    s->race = rnd() % 3u;
}

/* anything at all on the waiting console, except its own race choice */
static void random_wait(struct local_state *s)
{
    s->scenario = (rnd() & 1u) ? -1 : (s32)(rnd() & 0x7FFFFFFFu);
    s->lflags = rnd();
    s->speed = rnd();
    s->race = rnd() % 3u;
}

/* --------------------------------------------------------------- tests */
#define TRIALS 3000

static void test_flow(void)
{
    int t;
    int host_rec = 1, host_mem = 1, race_d = 1, race_w = 1, race_local = 1, race_sides = 1;
    int d15_mem = 1, d15_rec = 1, verify_ok = 1, flow_ok = 1, scen_never_neg = 1;
    int speed_host = 1, speed_pkt = 1, opp = 1, known = 1;

    for (t = 0; t < TRIALS; t++) {
        struct local_state h, w, w2;
        struct console cd, cw, cd2, cw2;
        unsigned i;

        random_host(&h);
        random_wait(&w);
        w2 = w;                                   /* a second waiting console: other junk, same race */
        random_wait(&w2);
        w2.race = w.race;
        memset(&cd, 0, sizeof cd); memset(&cw, 0, sizeof cw);
        memset(&cd2, 0, sizeof cd2); memset(&cw2, 0, sizeof cw2);
        mem_seed(&cd.mem); mem_seed(&cw.mem);
        mem_seed(&cd2.mem); mem_seed(&cw2.mem);
        handshake(&h, &w, &cd, &cw, 0, 0);
        handshake(&h, &w2, &cd2, &cw2, 0, 0);
        if (cd.err || cw.err || cd.verdict || cw.verdict || cd.nw == 0 || cd.nw != cw.nw) {
            flow_ok = 0;
            continue;
        }
        /* host wins: merged record and game memory carry the host's choices */
        if (cd.rec.scenario != (u32)h.scenario || cw.rec.scenario != (u32)h.scenario ||
            cd.rec.lflags != h.lflags || cw.rec.lflags != h.lflags ||
            cd.rec.speed != (h.speed >> 5) || cw.rec.speed != (h.speed >> 5))
            host_rec = 0;
        for (i = 0; i < 2; i++) {
            struct mem *m = i ? &cw.mem : &cd.mem;
            if (mem_get(m, M_SCEN_SEL) != (unsigned long)h.scenario ||
                mem_get(m, M_LFLAGS) != h.lflags)
                host_mem = 0;
            if (mem_get(m, M_SPEED) != h.speed)
                speed_host = 0;
            if (mem_get(m, M_COMP_OPP) != 0)
                opp = 0;
            /* gSideTbl[slot 0] = DIAL's race, [slot 1] = WAIT's race, on both */
            if (mem_get(m, M_SIDETBL) != h.race || mem_get(m, M_SIDETBL + 1) != w.race)
                race_sides = 0;
            /* -1 never reaches the selected-scenario s32 */
            if (mem_get(m, M_SCEN_SEL) >= 0x60UL)
                scen_never_neg = 0;
            /* PM_SET_SPEED from either console is ignored after the writes */
            {
                unsigned idx;
                for (idx = 0; idx <= 6; idx++)
                    if (dispatch_set_speed(m, mem_get(m, M_SPEED), idx) != h.speed)
                        speed_pkt = 0;
            }
            if (m->unknown_writes)
                known = 0;
        }
        /* each console's race is its own */
        if (cd.rec.race[0] != h.race || cw.rec.race[0] != h.race)
            race_d = 0;
        if (cd.rec.race[1] != w.race || cw.rec.race[1] != w.race)
            race_w = 0;
        if (wc2su_local_race(WC2SU_ROLE_DIAL, &cd.rec) != h.race ||
            wc2su_local_race(WC2SU_ROLE_WAIT, &cw.rec) != w.race)
            race_local = 0;
        /* D15: different junk on the two consoles, identical game state */
        if (!mem_equal(&cd.mem, &cw.mem) || !mem_equal(&cd2.mem, &cw2.mem) ||
            !mem_equal(&cd.mem, &cd2.mem))
            d15_mem = 0;
        if (cd.hash != cd2.hash || cw.hash != cw2.hash ||
            memcmp(&cw.rec, &cw2.rec, sizeof cw.rec) != 0)
            d15_rec = 0;
        if (cd.verdict != WC2SU_OK || cw.verdict != WC2SU_OK || cd.hash != cw.hash)
            verify_ok = 0;
    }
    printf("STAT trials=%d\n", TRIALS);
    CHECK("flow.complete", flow_ok);
    CHECK("host_wins.record", host_rec);
    CHECK("host_wins.memory", host_mem);
    CHECK("race.dial_own", race_d);
    CHECK("race.wait_own", race_w);
    CHECK("race.local", race_local);
    CHECK("race.sides_table", race_sides);
    CHECK("d15.memory_equal", d15_mem);
    CHECK("d15.record_equal", d15_rec);
    CHECK("hash.verify_ok", verify_ok);
    CHECK("neg1.never_written", scen_never_neg);
    CHECK("speed.host", speed_host);
    CHECK("speed.pkt_ignored", speed_pkt);
    CHECK("opponents.zero", opp);
    CHECK("writes.known_cells", known);
}

static void test_neg1_and_ranges(void)
{
    struct wc2su_local l;
    u8 b[WC2SU_REC_LEN];
    struct wc2su_rec r;
    static const u8 own_ok[16] = { 5, 5, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3 };
    static const u8 own_45[16] = { 4, 5, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3 };
    static const u8 own_1p[16] = { 5, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3 };
    static const u8 own_0n[16] = { 3, 5, 5, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3 };

    l.scenario = 8; l.lflags = 0; l.speed = 0xC0; l.race = 2;
    CHECK("scen.valid_proposes", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_OK);
    l.scenario = -1;
    CHECK("neg1.propose", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_E_RANDOM);
    l.scenario = -2;
    CHECK("neg1.any_negative", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_E_RANDOM);
    CHECK("neg1.start_ok", wc2su_start_ok(-1, own_ok) == WC2SU_E_RANDOM);
    l.scenario = 0x5F;
    CHECK("scen.last_ok", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_OK);
    l.scenario = 0x60;
    CHECK("scen.past_end", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_E_SCEN);
    CHECK("scen.start_past_end", wc2su_start_ok(0x60, own_ok) == WC2SU_E_SCEN);
    CHECK("scen.start_ok", wc2su_start_ok(8, own_ok) == WC2SU_OK &&
                           wc2su_start_ok(8, own_45) == WC2SU_OK);
    CHECK("scen.slots", wc2su_start_ok(8, own_1p) == WC2SU_E_SLOTS &&
                        wc2su_start_ok(8, own_0n) == WC2SU_E_SLOTS);

    /* Review I3: -1 resolves on the host to an entry wc2su_start_ok accepts */
    {
        static u8 list[WC2SU_NSCEN * WC2SU_LIST_STRIDE];
        u32 i, seed, ok = 1, hit[WC2SU_NSCEN] = { 0 }, nvalid = 0, spread = 0;
        s32 v;
        for (i = 0; i < WC2SU_NSCEN; i++) {          /* every 7th entry 2-human, rest 1p */
            u8 *o = &list[i * WC2SU_LIST_STRIDE];
            o[0] = 5; o[1] = (i % 7u == 3u) ? 5 : 3;
            nvalid += (i % 7u == 3u);
        }
        for (seed = 0; seed < 200; seed++) {
            v = wc2su_resolve_sel(-1, list, WC2SU_LIST_STRIDE, seed);
            if (v < 0 || wc2su_start_ok(v, &list[(u32)v * WC2SU_LIST_STRIDE]) != WC2SU_OK)
                ok = 0;
            else if (!hit[v]++)
                spread++;
            if (v != wc2su_resolve_sel(-1, list, WC2SU_LIST_STRIDE, seed))
                ok = 0;                               /* deterministic */
        }
        CHECK("random.resolved_valid", ok);
        CHECK("random.covers_valid_entries", spread == nvalid);
        CHECK("random.selected_kept", wc2su_resolve_sel(9, list, WC2SU_LIST_STRIDE, 5) == 9);
        /* Task 6b, review N1: port.c resolves from seed + the rematch count, so a
         * rematch with none picked lands on another entry whenever >= 2 fit */
        for (ok = 1, seed = 0; seed < 200; seed++)
            if (wc2su_resolve_sel(-1, list, WC2SU_LIST_STRIDE, seed) ==
                wc2su_resolve_sel(-1, list, WC2SU_LIST_STRIDE, seed + 1u))
                ok = 0;
        CHECK("random.next_seed_differs", ok && nvalid >= 2u);
        for (i = 0; i < WC2SU_NSCEN; i++)
            list[i * WC2SU_LIST_STRIDE + 1] = 3;      /* no 2-human entry */
        CHECK("random.none_fits", wc2su_resolve_sel(-1, list, WC2SU_LIST_STRIDE, 1) == -1);
    }

    /* a wire record that tries to carry -1 (0xFF) is refused on unpack */
    l.scenario = 8;
    wc2su_propose(WC2SU_ROLE_DIAL, &l, b);
    b[2] = 0xFF;
    CHECK("neg1.unpack", wc2su_unpack(b, &r) == WC2SU_E_SCEN);
    b[2] = 0x60;
    CHECK("scen.unpack_past_end", wc2su_unpack(b, &r) == WC2SU_E_SCEN);

    /* speed: idx 0..6, low five bits clear */
    l.speed = 7u << 5;
    CHECK("speed.idx7", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_E_SPEED);
    l.speed = 0xC1;
    CHECK("speed.unaligned", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_E_SPEED);
    l.speed = 0;
    CHECK("speed.idx0", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_OK);
    l.speed = 0xC0;

    /* lFlags: only the dialog's bits, and a terrain value the dialog can set */
    l.lflags = 0x1F200;
    CHECK("flags.all_dialog_bits", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_OK);
    l.lflags = 0x10000;
    CHECK("flags.terrain_value", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_E_FLAGS);
    l.lflags = 0x20000;
    CHECK("flags.foreign_bit", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_E_FLAGS);
    l.lflags = 0;

    /* race: 0 human, 1 orc, 2 map default only */
    l.race = 3;
    CHECK("race.host_invalid", wc2su_propose(WC2SU_ROLE_DIAL, &l, b) == WC2SU_E_RACE);
    l.race = 1;
    wc2su_propose(WC2SU_ROLE_DIAL, &l, b);
    wc2su_unpack(b, &r);
    {
        struct wc2su_rec m;
        CHECK("race.wait_invalid", wc2su_merge(&r, wc2su_race_word(3), &m) == WC2SU_E_RACE);
        CHECK("race.wait_ok", wc2su_merge(&r, wc2su_race_word(0), &m) == WC2SU_OK &&
                              m.race[0] == 1 && m.race[1] == 0);
    }

    /* the waiting console's proposal never fails (its bytes are discarded) */
    l.scenario = -1; l.lflags = 0xFFFFFFFFUL; l.speed = 0xFFFFFFFFUL; l.race = 2;
    CHECK("wait.propose_ok", wc2su_propose(WC2SU_ROLE_WAIT, &l, b) == WC2SU_OK);
}

static void test_format(void)
{
    struct wc2su_local l = { 8, 0x3200, 0x80, 1 };
    u8 b[WC2SU_REC_LEN], c[WC2SU_REC_LEN];
    struct wc2su_rec r, m, r2;
    unsigned i;

    memset(&r, 0, sizeof r); memset(&m, 0, sizeof m); memset(&r2, 0, sizeof r2);
    wc2su_propose(WC2SU_ROLE_DIAL, &l, b);
    memcpy(c, b, sizeof c); c[0] ^= 1;
    CHECK("format.magic", wc2su_unpack(c, &r) == WC2SU_E_FORMAT);
    memcpy(c, b, sizeof c); c[1] ^= 2;
    CHECK("format.version", wc2su_unpack(c, &r) == WC2SU_E_FORMAT);
    memcpy(c, b, sizeof c); c[10] = 1;
    CHECK("format.reserved10", wc2su_unpack(c, &r) == WC2SU_E_FORMAT);
    memcpy(c, b, sizeof c); c[11] = 1;
    CHECK("format.reserved11", wc2su_unpack(c, &r) == WC2SU_E_FORMAT);
    CHECK("format.proposal_ok", wc2su_unpack(b, &r) == WC2SU_OK && r.race[1] == WC2SU_RACE_UNSET);
    wc2su_merge(&r, wc2su_race_word(2), &m);
    wc2su_pack(&m, c);
    CHECK("format.roundtrip", wc2su_unpack(c, &r2) == WC2SU_OK &&
                              memcmp(&r2, &m, sizeof m) == 0);
    /* a merged record with the WAIT race still UNSET is not a valid merge input */
    CHECK("format.unset_not_merged", wc2su_merge(&r, WC2SU_RACE_UNSET, &r2) == WC2SU_E_RACE);
    printf("REC ");
    for (i = 0; i < WC2SU_REC_LEN; i++)
        printf("%02x", c[i]);
    printf("\nHASH %08lx\n", (unsigned long)wc2su_hash(&m));
    CHECK("format.bytes", c[0] == 0x57 && c[1] == WC2SU_VERSION && c[2] == 8 && c[3] == 4 &&
                          c[4] == 0 && c[5] == 0 && c[6] == 0x32 && c[7] == 0 &&
                          c[8] == 1 && c[9] == 2 && c[10] == 0 && c[11] == 0);
}

static void test_hash(void)
{
    static const u8 check[9] = { '1', '2', '3', '4', '5', '6', '7', '8', '9' };
    struct wc2su_local l = { 8, 0x1C000, 0xC0, 0 };
    u8 b[WC2SU_REC_LEN];
    struct wc2su_rec r, m = { 0, 0, 0, { 0, 0 } };   /* GCC 13 -O2: wc2su_merge can return before it fills m */
    u32 h0, bit;
    int every = 1;

    /* standard CRC-32 check value, so the Python gate can mirror it */
    CHECK("hash.crc32_check", wc2su_crc32(check, 9) == 0xCBF43926UL);
    wc2su_propose(WC2SU_ROLE_DIAL, &l, b);
    wc2su_unpack(b, &r);
    wc2su_merge(&r, wc2su_race_word(1), &m);
    wc2su_pack(&m, b);
    h0 = wc2su_crc32(b, WC2SU_REC_LEN);
    CHECK("hash.of_record", wc2su_hash(&m) == h0);
    for (bit = 0; bit < WC2SU_REC_LEN * 8u; bit++) {
        b[bit >> 3] ^= (u8)(1u << (bit & 7u));
        if (wc2su_crc32(b, WC2SU_REC_LEN) == h0)
            every = 0;
        b[bit >> 3] ^= (u8)(1u << (bit & 7u));
    }
    CHECK("hash.every_bit", every);
    /* the verdict is the same on both consoles: it only uses the (m, s) pair */
    CHECK("hash.mismatch_halts", wc2su_verify(h0, h0 ^ 1u) == WC2SU_E_HASH &&
                                 wc2su_verify(h0 ^ 0x80000000UL, h0) == WC2SU_E_HASH &&
                                 wc2su_verify(h0, h0) == WC2SU_OK);

    /* a record that still validates but differs on WAIT (one resource bit,
     * one race bit) is caught by the hash barrier on BOTH consoles */
    {
        struct local_state h = { 8, 0x1000, 0x80, 1 }, w = { -1, 0, 0, 0 };
        struct console cd, cw;
        int ok = 1, ok_err = 1;
        unsigned k;
        static const unsigned fb[3] = { 6, 3, 8 };      /* lflags, speed idx 4->5, DIAL race */
        static const unsigned fm[3] = { 0x10, 0x01, 0x01 };
        static const unsigned eb[3] = { 0, 2, 10 };     /* magic, scenario 8->0xF7, reserved */
        static const unsigned em[3] = { 0x01, 0xFF, 0x01 };
        static const u32 ev[3] = { WC2SU_E_FORMAT, WC2SU_E_SCEN, WC2SU_E_FORMAT };
        for (k = 0; k < 3; k++) {
            memset(&cd, 0, sizeof cd); memset(&cw, 0, sizeof cw);
            mem_seed(&cd.mem); mem_seed(&cw.mem);
            handshake(&h, &w, &cd, &cw, fb[k], fm[k]);
            if (cd.err || cw.err || cd.verdict != WC2SU_E_HASH || cw.verdict != WC2SU_E_HASH ||
                cd.nw || cw.nw)
                ok = 0;
            /* a record WAIT cannot even parse: both consoles get WAIT's DETAIL */
            memset(&cd, 0, sizeof cd); memset(&cw, 0, sizeof cw);
            mem_seed(&cd.mem); mem_seed(&cw.mem);
            handshake(&h, &w, &cd, &cw, eb[k], em[k]);
            if (cd.err != WC2SU_OK || cw.err != ev[k] || cd.verdict != ev[k] ||
                cw.verdict != ev[k] || cd.nw || cw.nw)
                ok_err = 0;
        }
        CHECK("hash.transport_fault_halts_both", ok);
        CHECK("verdict.wait_error_halts_both", ok_err);
    }
}

static void test_writes(void)
{
    struct wc2su_rec m;
    struct wc2su_write w[WC2SU_NWRITES_MAX];
    u32 n, i;
    int scen32 = 0, sides = 0, sides_phase = 1, pkt = 0, phases = 1;

    m.scenario = 0x10; m.speed = 3; m.lflags = 0x3000; m.race[0] = 2; m.race[1] = 2;
    n = wc2su_writes(&m, w);
    for (i = 0; i < n; i++) {
        if (w[i].addr == M_SCEN_SEL && w[i].width == 32 && w[i].val == 0x10)
            scen32 = 1;
        if ((w[i].addr == M_SIDETBL || w[i].addr == M_SIDETBL + 1) && w[i].width == 8 && w[i].val == 2) {
            sides++;
            if (w[i].phase != WC2SU_PH_SIDES)
                sides_phase = 0;
        }
        if (w[i].addr == M_SW_ENTRY_27 && w[i].width == 16 && w[i].val == WC2SU_SW_IGNORE)
            pkt = 1;
        if (w[i].phase != WC2SU_PH_SCREEN && w[i].phase != WC2SU_PH_SIDES)
            phases = 0;
    }
    CHECK("writes.count", n == WC2SU_NWRITES_MAX);
    CHECK("writes.scenario_w32", scen32);
    /* map-default races are written too: a stale gSideTbl must not survive */
    CHECK("writes.sides_always", sides == 2 && sides_phase);
    CHECK("writes.pkt_patch", pkt);
    CHECK("writes.phases", phases);
    CHECK("writes.restore_value", WC2SU_SW_ORIG == M_SW_ORIG_27);
    m.scenario = 0x60;
    CHECK("writes.refuse_bad", wc2su_writes(&m, w) == 0);
    m.scenario = 0x10; m.race[1] = WC2SU_RACE_UNSET;
    CHECK("writes.refuse_unset", wc2su_writes(&m, w) == 0);
}

static void test_slot(void)
{
    CHECK("slot.dial0_wait1", wc2su_slot(WC2SU_ROLE_DIAL) == 0 && wc2su_slot(WC2SU_ROLE_WAIT) == 1);
}

/* ---------------------------------------------- Task 4b: lobby model ---
 * Two consoles, a lockstep library with queue depth q: at call i both get
 * the pair (DIAL's packet i-q, WAIT's packet i-q) (the library manual). Each console
 * decides from the returned pair only, so the test checks the decision
 * index and that the next barrier treats the in-flight lobby packets as
 * tails (glue session_logic.h xb_barrier_pair). */
#define LQ 4u
#define ORD 7u
#define K_BAR 0x62u

static int lobby_go_index(const unsigned *dst, const unsigned *wst, unsigned n, unsigned wm, unsigned ws)
{
    unsigned i;
    for (i = LQ; i < n; i++) {
        unsigned c = wc2su_lobby_pair(WC2SU_K_LOBBY, WC2SU_K_LOBBY, ORD, ORD,
                                      WC2SU_LW(dst[i - LQ]), WC2SU_LW(wst[i - LQ]), ORD, 1u, wm, ws);
        if (c == WC2SU_LP_FLOW)
            return -2;
        if (c == WC2SU_LP_GO)
            return (int)i;
    }
    return -1;
}

static void test_lobby(void)
{
    unsigned d[64], w[64], i, a, ok, okall = 1;
    int g;
    /* DIAL presses Start at call a: GO exactly when its first START returns */
    for (a = 0; a < 20u; a++) {
        for (i = 0; i < 64; i++) { d[i] = i < a ? WC2SU_LS_IDLE : WC2SU_LS_START; w[i] = WC2SU_LS_IDLE; }
        g = lobby_go_index(d, w, 64, WC2SU_LS_START, WC2SU_LS_ANY);
        if (g != (int)(a + LQ)) okall = 0;
    }
    CHECK("lobby.go_index", okall);
    /* the next barrier: the q lobby packets still in flight are tails on both */
    ok = 1;
    for (i = 0; i < LQ; i++)
        if (xb_barrier_pair(WC2SU_K_LOBBY, WC2SU_K_LOBBY, ORD, ORD, K_BAR, ORD + 1u, ORD, 1u) != XB_BP_SKIP)
            ok = 0;
    if (xb_barrier_pair(K_BAR, K_BAR, ORD + 1u, ORD + 1u, K_BAR, ORD + 1u, ORD, 1u) != XB_BP_EXIT)
        ok = 0;
    CHECK("lobby.barrier_after_go", ok);
    /* arrival alignment: each console arrives on its own call; GO once both
     * ARRIVED come back in the same pair, never earlier */
    okall = 1;
    for (a = 0; a < 12u; a++) {
        unsigned b = (a * 7u + 3u) % 13u;
        for (i = 0; i < 64; i++) {
            d[i] = i < a ? WC2SU_LS_LOADING : WC2SU_LS_ARRIVED;
            w[i] = i < b ? WC2SU_LS_LOADING : WC2SU_LS_ARRIVED;
        }
        g = lobby_go_index(d, w, 64, WC2SU_LS_ARRIVED, WC2SU_LS_ARRIVED);
        if (g != (int)((a > b ? a : b) + LQ)) okall = 0;
    }
    CHECK("lobby.arrive_aligned", okall);
    /* the tail of the last barrier (both the same barrier kind, info = ord) */
    CHECK("lobby.tail_rule",
          wc2su_lobby_pair(0x53u, 0x53u, ORD, ORD, 0, 0, ORD, 1u, WC2SU_LS_START, WC2SU_LS_ANY) == WC2SU_LP_TAIL &&
          wc2su_lobby_pair(0x53u, 0x53u, ORD - 1u, ORD - 1u, 0, 0, ORD, 1u, WC2SU_LS_START, WC2SU_LS_ANY) == WC2SU_LP_FLOW &&
          wc2su_lobby_pair(0x53u, 0x53u, ORD, ORD, 0, 0, ORD, 0u, WC2SU_LS_START, WC2SU_LS_ANY) == WC2SU_LP_FLOW);
    /* one console in the lobby, the other already elsewhere: halt */
    CHECK("lobby.mixed_flow",
          wc2su_lobby_pair(WC2SU_K_LOBBY, K_BAR, ORD, ORD, WC2SU_LW(1), 0, ORD, 1u, 2u, 0u) == WC2SU_LP_FLOW &&
          wc2su_lobby_pair(K_BAR, WC2SU_K_LOBBY, ORD, ORD, 0, WC2SU_LW(1), ORD, 1u, 2u, 0u) == WC2SU_LP_FLOW);
    CHECK("lobby.wait_start_flow",
          wc2su_lobby_pair(WC2SU_K_LOBBY, WC2SU_K_LOBBY, ORD, ORD, WC2SU_LW(WC2SU_LS_IDLE),
                           WC2SU_LW(WC2SU_LS_START), ORD, 1u, WC2SU_LS_START, WC2SU_LS_ANY) == WC2SU_LP_FLOW);
    CHECK("lobby.bad_tag_flow",
          wc2su_lobby_pair(WC2SU_K_LOBBY, WC2SU_K_LOBBY, ORD, ORD, 0x12340002UL,
                           WC2SU_LW(WC2SU_LS_IDLE), ORD, 1u, WC2SU_LS_START, WC2SU_LS_ANY) == WC2SU_LP_FLOW &&
          wc2su_lobby_pair(WC2SU_K_LOBBY, WC2SU_K_LOBBY, ORD + 1u, ORD, WC2SU_LW(2),
                           WC2SU_LW(1), ORD, 1u, WC2SU_LS_START, WC2SU_LS_ANY) == WC2SU_LP_FLOW);
}

static void test_clean_exit(void)
{
    u32 run = 0;
    unsigned i, ok = 1, n;
    unsigned c = WC2SU_LW(WC2SU_LS_IDLE) | WC2SU_LCLEAN, d = WC2SU_LW(WC2SU_LS_IDLE);
    /* both clean for WC2SU_CLEAN_RUN consecutive pairs -> exit at exactly that pair */
    for (i = 1; i <= WC2SU_CLEAN_RUN; i++)
        if (wc2su_clean_step(&run, c, c) != (i == WC2SU_CLEAN_RUN)) ok = 0;
    CHECK("clean.exit_after_run", ok);
    /* one side dirty resets the run (a console still recovering never lets the peer go silent) */
    run = 0; ok = 1; n = 0;
    for (i = 0; i < 40u; i++) {
        unsigned m = (i % 5u == 4u) ? d : c;           /* DIAL dirty every 5th pair */
        if (wc2su_clean_step(&run, m, c)) n++;
    }
    CHECK("clean.dirty_resets", n == 0);
    run = 0;
    for (i = 0; i < 20u; i++)
        if (wc2su_clean_step(&run, c, d)) ok = 0;      /* WAIT never clean: never exits */
    CHECK("clean.needs_both", ok);
    /* same decision on both consoles: the inputs are the shared returned pair */
    {
        u32 r1 = 0, r2 = 0;
        unsigned e1 = 0, e2 = 0, k;
        for (k = 0; k < 30u; k++) {
            unsigned m = (k == 3u || k == 9u) ? d : c, w = (k == 12u) ? d : c;
            if (!e1 && wc2su_clean_step(&r1, m, w)) e1 = k + 1;
            if (!e2 && wc2su_clean_step(&r2, m, w)) e2 = k + 1;
        }
        CHECK("clean.same_exit_both", e1 && e1 == e2 && e1 == 13u + WC2SU_CLEAN_RUN);
    }
    /* the clean bit does not disturb the lobby state or tag */
    CHECK("clean.state_intact", wc2su_lstate(c) == WC2SU_LS_IDLE &&
          wc2su_lobby_pair(WC2SU_K_LOBBY, WC2SU_K_LOBBY, ORD, ORD, c, c, ORD, 1u, 0xFFu, 0xFFu) == WC2SU_LP_CONT);
}

/* The core's call pattern around XBExchangeGameData with rng_guard = 1
 * (glue/lockstep.c xb_exchange_checked; barrier.c make_pkt): [make_pkt cw],
 * cw before, the library call (blocks k VBL), cw after, step++. Tight barrier
 * loops call again at once. Every exchange must start >= gap VBL after the
 * previous one RETURNED. */
static void test_pace(void)
{
    struct wc2su_pace p;
    u32 vbl = 1000, step = 7, gap = 2, until, start[300], end[300];
    unsigned i, ok = 1, n = 0, k, waited = 0;
    p.step = step; p.vbl = vbl;
    for (i = 0; i < 300; i++) {
        unsigned calls = (i % 3 == 0) ? 2u : 1u;     /* barrier packets: make_pkt + before */
        for (k = 0; k < calls; k++) {
            until = wc2su_pace_until(&p, step, vbl, gap);
            if (until != vbl) { waited++; vbl = until; }   /* the port spins to `until` */
            wc2su_pace_mark(&p, vbl);
        }
        start[i] = vbl;
        vbl += (i * 5u) % 7u;                        /* the call blocks 0..6 VBL */
        until = wc2su_pace_until(&p, step, vbl, gap); /* cw after: same step */
        if (until != vbl) ok = 0;                    /* never waits after a call */
        wc2su_pace_mark(&p, vbl);
        end[i] = vbl;
        step++;
        n++;
    }
    for (i = 1; i < n; i++)
        if (start[i] - end[i - 1] < gap) ok = 0;
    CHECK("pace.gap_from_return", ok && waited > 0);
    /* nothing waits when the caller is already slow enough */
    p.step = 1; p.vbl = 100;
    CHECK("pace.no_wait_when_spaced", wc2su_pace_until(&p, 2, 103, 2) == 103);
    /* No stacking with the core's barrier_pace (glue/barrier.c: XB_PACE_WAIT
     * before make_pkt, XB_PACE_STAMP after the call returns). Barrier packets:
     * check_word after the call (mark), core stamp, core wait to stamp + 2,
     * then check_word in make_pkt and before the library call (new step).
     * The port must add no wait of its own: total gap 2, never 4. */
    {
        u32 core_stamp, v = 5000, s = 40, total_ok = 1, j;
        p.step = s; p.vbl = v;
        for (j = 0; j < 50; j++) {
            v += j % 4u;                                   /* the call blocks 0..3 VBL */
            if (wc2su_pace_until(&p, s, v, 2) != v) total_ok = 0;   /* cw after */
            wc2su_pace_mark(&p, v);
            core_stamp = v;                                /* XB_PACE_STAMP */
            s++;                                           /* xb_g.step++ */
            v += j % 3u;                                   /* caller work 0..2 VBL */
            while (v - core_stamp < 2u) v++;               /* XB_PACE_WAIT */
            for (k = 0; k < 2u; k++) {                     /* make_pkt + cw before */
                if (wc2su_pace_until(&p, s, v, 2) != v) total_ok = 0;
                wc2su_pace_mark(&p, v);
            }
        }
        CHECK("pace.no_stack_with_core_pace", total_ok);
    }
}

static void test_d13_active(void)
{
    unsigned dm, cu, sv, ok = 1;
    for (dm = 0; dm < 2u; dm++)
        for (cu = 0; cu < 2u; cu++)
            for (sv = 0; sv < 2u; sv++)
                if (wc2su_setup_ok(dm, cu, sv ? 0x00211000u : 0u) != (dm == 0 && cu == 1 && sv == 0))
                    ok = 0;
    CHECK("d13.only_fresh_custom", ok);
    CHECK("d13.demo_refused", !wc2su_setup_ok(1, 1, 0));      /* the attract demo sets custom = 1 */
    CHECK("active.inactive_halts", wc2su_require_active(1, 0, 0) == WC2SU_E_INACTIVE &&
          wc2su_require_active(1, 1, 1) == WC2SU_E_INACTIVE && wc2su_require_active(1, 1, 0) == WC2SU_OK);
    CHECK("active.local_game_ok", wc2su_require_active(0, 0, 0) == WC2SU_OK);
}

static void test_pre_and_sides(void)
{
    struct wc2su_rec m;
    struct wc2su_write w[WC2SU_NPRE];
    unsigned n, i, mp = 0, v0 = 0, v1 = 0, ss = 0, bad = 0;
    m.scenario = 9; m.speed = 6; m.lflags = 0x1000; m.race[0] = 0; m.race[1] = 1;
    n = wc2su_pre_writes(&m, w);
    for (i = 0; i < n; i++) {
        if (w[i].phase != WC2SU_PH_PRE || w[i].width != 8u) bad = 1;
        if (w[i].addr == 0x060C87FAUL && w[i].val == 1u) mp = 1;               /* gbMultiPlayer */
        else if (w[i].addr == 0x002B7758UL && w[i].val == 1u) v0 = 1;          /* gPlayers[0].bState */
        else if (w[i].addr == 0x002B7758UL + 0x24u && w[i].val == 1u) v1 = 1;  /* gPlayers[1].bState */
        else if (w[i].addr == 0x002B7BCBUL && w[i].val == 0u) ss = 1;          /* bSaveSeed */
        else bad = 1;
    }
    CHECK("pre.valid_before_map", n == WC2SU_NPRE && mp && v0 && v1 && !bad);
    CHECK("pre.saveseed", ss);
    m.race[1] = 0xFF;
    CHECK("pre.refuse_bad_race", wc2su_pre_writes(&m, w) == 0);
    m.race[1] = 1;
    CHECK("sides.survived_ok", wc2su_sides_ok(&m, 0, 1) == WC2SU_OK);
    CHECK("sides.detects_overwrite", wc2su_sides_ok(&m, 1, 1) == WC2SU_E_SIDES &&
          wc2su_sides_ok(&m, 0, 0) == WC2SU_E_SIDES);
    m.race[0] = WC2SU_RACE_MAP; m.race[1] = WC2SU_RACE_MAP;
    CHECK("sides.map_default_free", wc2su_sides_ok(&m, 1, 0) == WC2SU_OK);
}

static void test_locks(void)
{
    unsigned id, ok;
    CHECK("lock.no_main_menu", wc2su_menu_locked(WC2SU_ROLE_DIAL, 4, 0) && wc2su_menu_locked(WC2SU_ROLE_WAIT, 4, 0));
    CHECK("lock.wait_no_start_select", wc2su_menu_locked(WC2SU_ROLE_WAIT, 4, 23) &&
          wc2su_menu_locked(WC2SU_ROLE_WAIT, 4, 12) && !wc2su_menu_locked(WC2SU_ROLE_WAIT, 4, 11));
    CHECK("lock.dial_free_cs", !wc2su_menu_locked(WC2SU_ROLE_DIAL, 4, 23) &&
          !wc2su_menu_locked(WC2SU_ROLE_DIAL, 4, 12) && !wc2su_menu_locked(WC2SU_ROLE_DIAL, 4, 11));
    ok = !wc2su_menu_locked(WC2SU_ROLE_WAIT, 5, 33) && !wc2su_menu_locked(WC2SU_ROLE_WAIT, 5, 0);
    for (id = 34; id <= 37; id++)
        ok &= wc2su_menu_locked(WC2SU_ROLE_WAIT, 5, id);
    CHECK("lock.wait_only_race", ok);
    ok = wc2su_menu_locked(WC2SU_ROLE_DIAL, 5, 36);
    for (id = 33; id <= 37; id++)
        if (id != 36) ok &= !wc2su_menu_locked(WC2SU_ROLE_DIAL, 5, id);
    CHECK("lock.dial_opponents", ok);
    CHECK("lock.force_above_stack", WC2SU_ID_FORCE > 22u && WC2SU_ID_FORCE != 23u);
    CHECK("lock.list_free", !wc2su_menu_locked(WC2SU_ROLE_DIAL, 6, 41) && !wc2su_menu_locked(WC2SU_ROLE_DIAL, 6, 0));
}

/* wc2-setup2: the Opponents row of Custom Settings (dialog 5) is hidden and
 * skipped online on BOTH consoles. Measured / static constants, independent
 * of wc2_setup.h: 2.BIN record words (tests/test_wc2_setup.py re-reads them)
 * and the native disabled bit (0x0021134C sets it, 0x0020F690 skips it). */
#define M_OPP_LBL_W0    0x00213FC8UL   /* "Opponents" label/group control, w0 */
#define M_OPP_LBL_W4    0x00213FD8UL   /* its text, string id 0x205 */
#define M_OPP_HDR_W4    0x00214008UL   /* the drop-down header's text, id 0x1FF "Map Default" */
#define M_D5_LO         0x00213C08UL   /* dialog 5 record .. its END */
#define M_D5_HI         0x00214358UL
#define M_DISABLED      0x00008000UL

static void test_opp_ui(void)
{
    struct wc2su_write a[8], r[8], sh[WC2SU_NWRITES_MAX], pre[WC2SU_NPRE];
    struct wc2su_rec m;
    const u32 blank = 0x06123450UL;          /* a glue string (> 999) */
    u32 na, nr, ns, np, i, j, ok;
    unsigned long img[3] = { 0x3013UL, 0x205UL, 0x1FFUL }, cur[3];
    const unsigned long at[3] = { M_OPP_LBL_W0, M_OPP_LBL_W4, M_OPP_HDR_W4 };

    na = wc2su_opp_ui(1u, blank, a);
    nr = wc2su_opp_ui(0u, blank, r);
    CHECK("oppui.count", na == 3u && nr == 3u && WC2SU_NOPPUI == 3u);
    ok = na == 3u;
    for (i = 0; ok && i < na; i++)
        ok = a[i].width == 32u && a[i].phase == WC2SU_PH_UI;
    CHECK("oppui.rows_w32", ok);
    /* apply: label disabled (every native bit kept), both texts blank */
    ok = na == 3u && a[0].addr == M_OPP_LBL_W0 && a[0].val == (0x3013UL | M_DISABLED) &&
         a[1].addr == M_OPP_LBL_W4 && a[1].val == blank &&
         a[2].addr == M_OPP_HDR_W4 && a[2].val == blank;
    CHECK("oppui.apply_disables_and_blanks", ok);
    CHECK("oppui.disabled_is_native_bit", WC2SU_CTL_DISABLED == M_DISABLED &&
          na == 3u && (a[0].val & 0x7AAUL) != 0 && (a[0].val & ~M_DISABLED) == 0x3013UL);
    /* restore: the original 2.BIN words, same cells in the same order */
    ok = nr == 3u;
    for (i = 0; ok && i < nr; i++)
        ok = r[i].addr == at[i] && r[i].val == img[i] && r[i].width == 32u;
    CHECK("oppui.restore_orig", ok);
    /* apply then restore over the record model gives the image back; twice is the same */
    for (i = 0; i < 3; i++) cur[i] = img[i];
    for (j = 0; j < 2; j++) {
        for (i = 0; i < na; i++) { u32 k; for (k = 0; k < 3; k++) if (at[k] == a[i].addr) cur[k] = a[i].val; }
    }
    ok = cur[0] == (0x3013UL | M_DISABLED) && cur[1] == blank && cur[2] == blank;
    for (i = 0; i < nr; i++) { u32 k; for (k = 0; k < 3; k++) if (at[k] == r[i].addr) cur[k] = r[i].val; }
    ok &= cur[0] == img[0] && cur[1] == img[1] && cur[2] == img[2];
    CHECK("oppui.roundtrip", ok);
    /* D28: display words of dialog 5's record only -- never a cell the setup
     * exchange writes (no per-console value reaches shared state) */
    m.scenario = 8; m.speed = 3; m.lflags = 0; m.race[0] = 0; m.race[1] = 1;
    ns = wc2su_writes(&m, sh);
    np = wc2su_pre_writes(&m, pre);
    ok = ns > 0u && np > 0u;
    for (i = 0; i < na; i++) {
        ok &= a[i].addr >= M_D5_LO && a[i].addr < M_D5_HI;
        for (j = 0; j < ns; j++) ok &= sh[j].addr != a[i].addr;
        for (j = 0; j < np; j++) ok &= pre[j].addr != a[i].addr;
        ok &= a[i].addr != M_COMP_OPP;
    }
    CHECK("oppui.record_only", ok);
    /* the exchange still forces no computer opponents (belt and braces) */
    ok = 0;
    for (j = 0; j < ns; j++)
        if (sh[j].addr == M_COMP_OPP && sh[j].width == 8u && sh[j].val == 0u) ok = 1;
    CHECK("oppui.exchange_zero_computers", ok);
}

/* wc2-setup2 (b): the in-match Speed Settings "Game" slider (dialog 18).
 * Static, 2.BIN: slider control 0x00215D08 (w0 0x9, w6 size 4, w7 ->
 * gOptions.speed 0x002B7888, w8..w9 0..0xC0); the dialog engine's slider
 * handlers store the new value through w7 (0x0020EC68 / 0x0020EC70), i.e.
 * on the local console only, while PM_SET_SPEED is ignored online -> the
 * two consoles' ticks per turn would differ. Disabled + its texts blanked. */
#define M_SPD_SLIDER_W0 0x00215D08UL
#define M_SPD_LABEL_W4  0x00215D48UL   /* "Game", id 0x259 */
#define M_SPD_MINUS_W4  0x00215D78UL   /* "-", 0x0020BD40 */
#define M_SPD_PLUS_W4   0x00215DA8UL   /* "+", 0x0020BD3C */
#define M_D18_LO        0x00215C18UL
#define M_D18_HI        0x00215DF8UL

static void test_speed_ui(void)
{
    struct wc2su_write a[8], r[8];
    const u32 blank = 0x06123450UL;
    const unsigned long at[4] = { M_SPD_SLIDER_W0, M_SPD_LABEL_W4, M_SPD_MINUS_W4, M_SPD_PLUS_W4 };
    const unsigned long orig[4] = { 0x9UL, 0x259UL, 0x0020BD40UL, 0x0020BD3CUL };
    u32 na = wc2su_speed_ui(1u, blank, a), nr = wc2su_speed_ui(0u, blank, r), i, ok;

    CHECK("spdui.count", na == 4u && nr == 4u && WC2SU_NSPDUI == 4u);
    ok = na == 4u && a[0].addr == at[0] && a[0].val == (orig[0] | M_DISABLED);
    for (i = 1; ok && i < 4u; i++)
        ok = a[i].addr == at[i] && a[i].val == blank;
    for (i = 0; ok && i < 4u; i++)
        ok = a[i].width == 32u && a[i].phase == WC2SU_PH_UI && a[i].addr >= M_D18_LO && a[i].addr < M_D18_HI;
    CHECK("spdui.apply_disables_and_blanks", ok);
    ok = nr == 4u;
    for (i = 0; ok && i < 4u; i++)
        ok = r[i].addr == at[i] && r[i].val == orig[i] && r[i].width == 32u;
    CHECK("spdui.restore_orig", ok);
    /* never the speed variable itself: the host's speed stays the setup record's */
    ok = 1;
    for (i = 0; i < na; i++) ok &= a[i].addr != M_SPEED && r[i].addr != M_SPEED;
    CHECK("spdui.not_the_speed_cell", ok);
}

/* wc2-setup2 (a): WAIT's Select Scenario / Start Game (dialog 4, refused for
 * WAIT) get the native disabled bit, so its cursor stays on Custom Settings. */
static void test_wait_cs_ui(void)
{
    struct wc2su_write a[4], r[4];
    u32 na = wc2su_wait_cs_ui(1u, a), nr = wc2su_wait_cs_ui(0u, r);
    CHECK("waitcs.apply_disables", na == 2u && a[0].addr == 0x00213B48UL && a[1].addr == 0x00213B78UL &&
          a[0].val == (0x1003UL | M_DISABLED) && a[1].val == (0x1003UL | M_DISABLED) &&
          a[0].width == 32u && a[1].width == 32u);
    CHECK("waitcs.restore_orig", nr == 2u && r[0].addr == 0x00213B48UL && r[1].addr == 0x00213B78UL &&
          r[0].val == 0x1003UL && r[1].val == 0x1003UL);
    /* Custom Settings (0x00213B18) stays live: WAIT picks its race there */
    CHECK("waitcs.settings_live", na == 2u && a[0].addr != 0x00213B18UL && a[1].addr != 0x00213B18UL);
}

int main(int argc, char **argv)
{
    (void)argc; (void)argv;
    test_slot();
    test_flow();
    test_neg1_and_ranges();
    test_format();
    test_hash();
    test_writes();
    test_lobby();
    test_clean_exit();
    test_pace();
    test_d13_active();
    test_pre_and_sides();
    test_locks();
    test_opp_ui();
    test_speed_ui();
    test_wait_cs_ui();
    printf("STAT checks=%lu fails=%d\n", npass + (unsigned long)fails, fails);
    printf("RESULT %s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}
