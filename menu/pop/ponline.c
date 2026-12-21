/* menu/pop/ponline.c -- see ponline.h. BSD-3-Clause. */
#include <string.h>
#include "ponline.h"

const char *const om_po_folder[OM_PO_NT] = { "AetherOnlineGames", "Classic Online", "Online Homebrew" };
const char *const om_po_name[OM_PO_NT] = { "Aether Online Games", "Classic Online", "Online Homebrew" };
static const char *const k_about[OM_PO_NT] = { "Made for Aether Online: start them from a room",
                                               "Classic NetLink discs, Japan and USA",
                                               "NetLink homebrew, ready to play" };

void om_po_open(om_po *p, int online, const uint8_t have[OM_PO_NT], const uint16_t games[OM_PO_NT])
{
    uint32_t t;
    memset(p, 0, sizeof *p);
    p->online = online != 0;
    for (t = 0; t < OM_PO_NT; t++) {
        p->have[t] = have[t] != 0;
        p->games[t] = have[t] ? games[t] : 0;
    }
}

int om_po_ready(const om_po *p, uint32_t t) { return t < OM_PO_NT && p->have[t] && p->games[t]; }

uint32_t om_po_key(om_po *p, uint16_t k)
{
    uint8_t s0 = p->sel;
    if (k & OM_PO_K_B) return OM_PO_CLOSE;
    if (k & OM_PO_K_A) {
        if (!p->sel) return OM_PO_CONNECT | OM_PO_CLOSE;
        return om_po_ready(p, p->sel - 1u) ? OM_PO_OPEN | OM_PO_CLOSE : OM_PO_DENIED;
    }
    if (k & OM_PO_K_D) { if (!p->sel) p->sel = (uint8_t)(1u + p->last); }
    else if (k & OM_PO_K_U) p->sel = 0;
    else if (p->sel && (k & (OM_PO_K_L | OM_PO_K_R))) {     /* the tiles: a fresh press wraps, a held one stops */
        uint32_t t = p->sel - 1u;
        if (k & OM_PO_K_R) t = t + 1u < OM_PO_NT ? t + 1u : (k & OM_PO_K_REP) ? t : 0;
        else t = t ? t - 1u : (k & OM_PO_K_REP) ? 0 : OM_PO_NT - 1u;
        p->sel = (uint8_t)(1u + t);
        p->last = (uint8_t)t;
    }
    return p->sel != s0 ? OM_PO_MOVED : 0;
}

const char *om_po_title(const om_po *p) { return p->online ? "Open Aether Online" : "Connect to Aether Online"; }

const char *om_po_note(const om_po *p)
{
    if (!p->sel) return p->online ? "You are online: back to the Lobby and your rooms"
                                  : "Go online: the Lobby, rooms and invites";
    return om_po_ready(p, p->sel - 1u) ? k_about[p->sel - 1u] : OM_PO_EMPTY_NOTE;
}

void om_po_count(const om_po *p, uint32_t t, char out[16])
{
    uint32_t n = t < OM_PO_NT ? p->games[t] : 0, k = 0;
    char d[6];
    if (!om_po_ready(p, t)) { strcpy(out, "No games yet"); return; }
    do { d[k++] = (char)('0' + n % 10u); n /= 10u; } while (n && k < sizeof d);
    n = 0;
    while (k) out[n++] = d[--k];
    strcpy(out + n, p->games[t] == 1 ? " game" : " games");
}

uint16_t om_po_games(const uint8_t *table, uint32_t n, const uint16_t *parent, uint32_t nfolders, uint16_t folder)
{
    uint32_t i, f, g = 0, hop;
    if (!folder) return 0;
    for (i = 0; i < n; i++) {
        const uint8_t *r = table + 32u * i;
        if (r[0x10] > 1u) continue;
        for (f = (uint32_t)r[0x18] << 8 | r[0x19], hop = 0; f && f < nfolders && hop < nfolders; f = parent[f], hop++)
            if (f == folder) { g++; break; }
    }
    return (uint16_t)(g > 0xFFFFu ? 0xFFFFu : g);
}
