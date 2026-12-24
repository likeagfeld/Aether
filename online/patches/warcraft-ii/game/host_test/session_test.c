/*
 * session_test.c -- host checks of wc2_session.h (Task 3): the end-state plan
 * for both consoles, run on a memory model of the game's globals, and the span
 * checksum (mirrored by sim/probes/wc2/session_gate.py span_sum).
 *
 * Model (MODELED, not the game): netgame_init(1) does what saturn-map §2.3
 * row A says it does (gbMultiPlayer = 1, gPlayers bState = 0, gbLocalPlayer = 8,
 * bPktSpeedNdx = 0, seed 0); net_add_player(addr, slot, seq) records the node;
 * net_srand(v, id) sets the seed. Everything else is a plain byte store.
 *
 * Output: PASS/FAIL <name> lines, plus "SPAN <hex>" for the fixed span input.
 * usage: session_test all
 */
#include <stdio.h>
#include <string.h>
#include "wc2_net.h"
#include "wc2_session.h"

static int fails;
#define CHECK(name, cond) do { if (cond) printf("PASS %s\n", name); \
                               else { printf("FAIL %s\n", name); fails++; } } while (0)

struct model {
    unsigned char mp, lp, hum, pkt, bstate[2], node_addr[2][16], node_set[2], owner[2];
    unsigned seq[2], seed, speed, slotuse, netinit_n, order_ok;
    int idx_netinit, idx_pkt, idx_srand, idx_add[2];
};

static void run(unsigned role, const struct wc2_opts *o, struct model *m, struct wc2_op *ops, unsigned *np)
{
    unsigned n = wc2_session_plan(role, o, ops), i;
    unsigned char local[16], peer[16];
    memset(m, 0, sizeof *m);
    m->idx_netinit = m->idx_pkt = m->idx_srand = m->idx_add[0] = m->idx_add[1] = -1;
    m->pkt = 0xEE; m->seed = 0xDEAD; m->mp = 0;
    *np = n;
    if (n == WC2_PLAN_BAD)
        return;
    wc2_net_addr(role, local);
    wc2_net_addr(role ? 0u : 1u, peer);
    for (i = 0; i < n; i++) {
        const struct wc2_op *p = &ops[i];
        switch (p->kind) {
        case WC2_OP_NETINIT:
            m->netinit_n++; m->idx_netinit = (int)i;
            if (p->val == WC2_NET_PROVIDER) m->mp = 1;
            m->bstate[0] = m->bstate[1] = 0; m->lp = 8; m->pkt = 0; m->seed = 0;
            break;
        case WC2_OP_W8:
            if (p->addr == WC2_A_GPLAYERS) m->bstate[0] = (unsigned char)p->val;
            else if (p->addr == WC2_A_GPLAYERS + WC2_GPLAYER_STRIDE) m->bstate[1] = (unsigned char)p->val;
            else if (p->addr == WC2_A_LOCAL_PLAYER) m->lp = (unsigned char)p->val;
            else if (p->addr == WC2_A_OWNERTYPE || p->addr == WC2_A_OWNERTYPE + 1)
                m->owner[p->addr - WC2_A_OWNERTYPE] = (unsigned char)p->val;
            else if (p->addr == WC2_A_HUMAN_PLAYERS) m->hum = (unsigned char)p->val;
            else if (p->addr == WC2_A_PKT_SPEED) { m->pkt = (unsigned char)p->val; m->idx_pkt = (int)i; }
            break;
        case WC2_OP_W16:
            if (p->addr == WC2_A_SLOTUSE) m->slotuse = p->val + 1;   /* +1: written */
            break;
        case WC2_OP_W32:
            if (p->addr == WC2_A_SPEED) m->speed = p->val + 1;
            break;
        case WC2_OP_ADD:
            if (p->addr < 2) {
                memcpy(m->node_addr[p->addr], p->who == WC2_ADDR_LOCAL ? local : peer, 16);
                m->node_set[p->addr]++; m->seq[p->addr] = p->val; m->idx_add[p->addr] = (int)i;
            }
            break;
        case WC2_OP_SRAND:
            m->seed = p->val; m->idx_srand = (int)i;
            break;
        }
    }
}

int main(int argc, char **argv)
{
    struct wc2_opts o = { 0x1234ABCDu, WC2_FIX_SPEED, WC2_FIX_PKT, { WC2_RACE_MAP, WC2_RACE_MAP } };
    struct wc2_op od[WC2_PLAN_MAX], ow[WC2_PLAN_MAX];
    struct model d, w;
    unsigned nd, nw, i;
    unsigned char a_dial[16];
    (void)argc; (void)argv;

    run(WC2_ROLE_DIAL, &o, &d, od, &nd);
    run(WC2_ROLE_WAIT, &o, &w, ow, &nw);
    wc2_net_addr(WC2_ROLE_DIAL, a_dial);

    CHECK("plan.ok_both", nd != WC2_PLAN_BAD && nw != WC2_PLAN_BAD && nd <= WC2_PLAN_MAX && nw == nd);
    CHECK("plan.netinit_first", nd && od[0].kind == WC2_OP_NETINIT && od[0].val == WC2_NET_PROVIDER &&
          ow[0].kind == WC2_OP_NETINIT && d.netinit_n == 1 && w.netinit_n == 1);
    CHECK("plan.pkt_after_netinit", d.idx_pkt > d.idx_netinit && w.idx_pkt > w.idx_netinit &&
          d.pkt == WC2_FIX_PKT && w.pkt == WC2_FIX_PKT);
    CHECK("plan.srand_after_netinit", d.idx_srand > d.idx_netinit && w.idx_srand > w.idx_netinit);
    CHECK("plan.seed_same", d.seed == o.seed && w.seed == o.seed);
    CHECK("plan.mp", d.mp == 1 && w.mp == 1);
    CHECK("plan.valid_both_slots", d.bstate[0] == 1 && d.bstate[1] == 1 && w.bstate[0] == 1 && w.bstate[1] == 1);
    CHECK("plan.add_both_once", d.node_set[0] == 1 && d.node_set[1] == 1 && w.node_set[0] == 1 && w.node_set[1] == 1);
    CHECK("plan.add_same_order_same_s0", d.idx_add[0] < d.idx_add[1] && w.idx_add[0] < w.idx_add[1] &&
          d.idx_add[0] == w.idx_add[0] && d.seq[0] == w.seq[0] && d.seq[1] == w.seq[1] &&
          d.seq[0] == d.seq[1] && d.seq[0] == WC2_S0);
    CHECK("plan.slot_addr_consistent", !memcmp(d.node_addr[0], w.node_addr[0], 16) &&
          !memcmp(d.node_addr[1], w.node_addr[1], 16) && memcmp(d.node_addr[0], d.node_addr[1], 16) &&
          !memcmp(d.node_addr[0], a_dial, 16));
    CHECK("plan.local_slot", d.lp == 0 && w.lp == 1);
    CHECK("plan.humans_slotuse_speed", d.hum == 2 && w.hum == 2 && d.slotuse == 1 && w.slotuse == 1 &&
          d.speed == (WC2_FIX_SPEED << 5) + 1 && w.speed == d.speed);
    /* identical end state except the local slot */
    d.lp = w.lp = 0; d.idx_netinit = w.idx_netinit;
    {
        int same = d.mp == w.mp && d.hum == w.hum && d.pkt == w.pkt && d.seed == w.seed &&
                   d.speed == w.speed && d.slotuse == w.slotuse &&
                   !memcmp(d.bstate, w.bstate, 2) && !memcmp(d.node_addr, w.node_addr, 32) &&
                   d.seq[0] == w.seq[0] && d.seq[1] == w.seq[1];
        int ops_same = 1;
        for (i = 0; i < nd && i < nw; i++)
            if (od[i].kind != ow[i].kind || od[i].addr != ow[i].addr ||
                (od[i].val != ow[i].val && od[i].addr != WC2_A_LOCAL_PLAYER) ||
                (od[i].kind == WC2_OP_ADD && od[i].who == ow[i].who))
                ops_same = 0;
        CHECK("plan.end_state_equal", same && ops_same);
    }
    {
        struct wc2_opts b = o; struct wc2_op t[WC2_PLAN_MAX];
        int ok = 1;
        b.race[1] = 3; ok &= wc2_session_plan(1, &b, t) == WC2_PLAN_BAD;
        b = o; b.race[0] = 0xFF; ok &= wc2_session_plan(0, &b, t) == WC2_PLAN_BAD;
        b = o; b.speed = 7; ok &= wc2_session_plan(1, &b, t) == WC2_PLAN_BAD;
        b = o; b.pkt = 16; ok &= wc2_session_plan(0, &b, t) == WC2_PLAN_BAD;
        ok &= wc2_session_plan(2, &o, t) == WC2_PLAN_BAD;
        CHECK("plan.refuses", ok);
    }
    /* Task 4b blocker 2: chosen races are accepted (0 Human, 1 Orc, 2 map), the
     * plan is the same for every race pair, and races are not written here */
    {
        unsigned r0, r1, ok = 1, n0 = 0;
        for (r0 = 0; r0 < 3u; r0++)
            for (r1 = 0; r1 < 3u; r1++) {
                struct wc2_opts b = o; struct wc2_op t[WC2_PLAN_MAX]; unsigned n, k;
                b.race[0] = r0; b.race[1] = r1;
                n = wc2_session_plan(r0 & 1u, &b, t);
                if (n == WC2_PLAN_BAD) ok = 0;
                if (!n0) n0 = n; else if (n != n0) ok = 0;
                for (k = 0; k < n; k++)
                    if ((t[k].kind == WC2_OP_W8 || t[k].kind == WC2_OP_W16 || t[k].kind == WC2_OP_W32) &&
                        t[k].addr >= 0x060D5734UL && t[k].addr < 0x060D5744UL) ok = 0;   /* gSideTbl */
            }
        CHECK("plan.races_accepted", ok);
    }
    CHECK("plan.owner_types", d.owner[0] == WC2_OWN_EITHER_H && d.owner[1] == WC2_OWN_EITHER_H &&
          w.owner[0] == WC2_OWN_EITHER_H && w.owner[1] == WC2_OWN_EITHER_H);
    {
        struct wc2_opts b = o; struct wc2_op t[WC2_PLAN_MAX]; struct model m; unsigned n;
        b.speed = 3;
        run(WC2_ROLE_WAIT, &b, &m, t, &n);
        CHECK("plan.speed_from_opts", n != WC2_PLAN_BAD && m.speed == (3u << 5) + 1);
    }
    {
        unsigned char buf[768];
        for (i = 0; i < sizeof buf; i++) buf[i] = (unsigned char)i;
        unsigned s = wc2_span_step(WC2_SPAN_SEED, buf, 300);
        s = wc2_span_step(s, buf + 300, sizeof buf - 300);
        printf("SPAN %08X\n", s);
        CHECK("span.split_equal", s == wc2_span_step(WC2_SPAN_SEED, buf, sizeof buf));
        CHECK("span.order_matters", s != wc2_span_step(wc2_span_step(WC2_SPAN_SEED, buf + 300, 468), buf, 300));
    }
    printf("RESULT %s %d\n", fails ? "FAIL" : "PASS", fails);
    return 0;
}
