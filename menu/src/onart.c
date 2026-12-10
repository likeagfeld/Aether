/* menu/src/onart.c -- see onart.h. BSD-3-Clause. */
#include "onart.h"

void om_onart_init(om_onart *a) { a->nrow = a->n = 0; }

static int find(const uint32_t *id, uint8_t n, uint32_t v)
{
    int k;
    for (k = 0; k < n; k++)
        if (id[k] == v) return k;
    return -1;
}

void om_onart_rows(om_onart *a, const uint32_t *ids, uint8_t n)
{   /* the games no row lists any more are dropped; a known game keeps its entry */
    uint32_t id[OM_ONART_N];
    uint16_t lib[OM_ONART_N];
    uint8_t i, m = 0;
    int k;
    if (n > OM_ONART_N) n = OM_ONART_N;
    for (i = 0; i < n; i++) {
        a->row[i] = ids[i];
        if (!ids[i] || find(id, m, ids[i]) >= 0) continue;
        k = find(a->id, a->n, ids[i]);
        id[m] = ids[i];
        lib[m++] = k >= 0 ? a->lib[k] : (uint16_t)OM_ONART_UNK;
    }
    a->nrow = n;
    for (i = 0; i < m; i++) { a->id[i] = id[i]; a->lib[i] = lib[i]; }
    a->n = m;
}

int om_onart_step(om_onart *a, uint16_t (*resolve)(uint32_t id, void *ctx), void *ctx)
{
    uint8_t k;
    uint16_t e;
    for (k = 0; k < a->n; k++)
        if (a->lib[k] == OM_ONART_UNK) {
            e = resolve(a->id[k], ctx);
            a->lib[k] = (uint16_t)(e >= OM_ONART_UNK ? 0u : e + 1u);
            return 1;
        }
    return 0;
}

uint16_t om_onart_row(const om_onart *a, int r)
{
    int k;
    if (r < 0 || r >= a->nrow || (k = find(a->id, a->n, a->row[r])) < 0 || a->lib[k] == OM_ONART_UNK) return 0;
    return a->lib[k];
}

void om_onart_pick(const om_onart *a, int r, uint16_t *want, uint16_t near[2])
{
    uint16_t e = om_onart_row(a, r);
    int in = r >= -1 && r < a->nrow;
    *want = e ? e : (uint16_t)OM_ONART_NOART;
    near[0] = in ? om_onart_row(a, r - 1) : 0u;
    near[1] = in ? om_onart_row(a, r + 1) : 0u;
}

void om_onart_cover(const om_onart *a, const om_onui *u, uint16_t room, uint16_t *want, uint16_t near[2])
{
    uint16_t e = 0xFFFFu;
    near[0] = near[1] = 0;
    if (u->dl != OM_DL_NONE && u->dl != OM_DL_HELP && u->dl != OM_DL_COUNT) e = 0xFFFFu;   /* a dialog alone on the
                                                       * body; the start's countdown sits over the room and leads into the
                                                       * launch: the room's cover stays (2026-12-10) */
    else if (u->sc == OM_SC_LOBBY) { om_onart_pick(a, (int)u->sel - 1, want, near); return; }
    else e = u->sc == OM_SC_ROOM ? room : 0xFFFFu;
    *want = (uint16_t)(e == 0xFFFFu ? 0u : e + 1u);
}
