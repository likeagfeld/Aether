/* menu/pop/ptrip.c -- DIAG.BIN's part of the cheat trip marker (0.2; popabi.h om_pop_setup_req, the menu's sd.h,
 * igrstub.c), run first in the console setup run. BSD-3-Clause. */
#include <string.h>
#include "popabi.h"
#include "pergame.h"
#include "sd.h"             /* OM_TRIP_*, OM_PATH_PERGAME */
#include "sdwrite.h"
#include "om_fmt.h"
#include "discset.h"
#include "info.h"
#include "title.h"
#include "satiator.h"

void om_ptrip(const om_pop_setup_req *q);
void om_ptrip_apply(const om_pop_setup_req *q, const char *gid, const char *title);

/* 0.2, the cheat trip (sd.h, igrstub.c). The marker first, made when absent (a card the installer has not updated):
 * without it a trip's in-game reset has no folder to leave the Satiator in. Then, after a trip: the notice, and
 * cheat_trip=1 in the game's PERGAME.INI section (Launch Options' "Stopped last time"); an unreadable or corrupt file
 * gets the notice only (the panel's own save backs a corrupt one up). Uses the arena's first 33 KB. */
#define PG_NEW_AT (OM_PERGAME_MAX_BYTES + 4u)
static const char k_mark[] = "Aether: the in-game reset leaves the Satiator in this folder when cheats stopped.\r\n";

/* one status line when it fits, else the name's line and the reason's (popabi.h OM_POP_TRIP_LINE) */
static void trip_text(char *m, const char *title)
{
    static const char a[] = "Cheats stopped in ", b[] = ": the game used their memory.";
    uint32_t n = (uint32_t)strlen(title);
    if (!title[0]) { strcpy(m, "Cheats stopped last game: the game used their memory."); return; }
    if (n > OM_POP_TRIP_LINE - sizeof a) n = OM_POP_TRIP_LINE - sizeof a;
    strcpy(m, a);
    memcpy(m + sizeof a - 1, title, n);
    m[sizeof a - 1 + n] = 0;
    if (sizeof a - 1 + n + sizeof b <= OM_POP_TRIP_LINE) strcat(m, b);
    else strcpy(m + OM_POP_TRIP_LINE, "The game used their memory.");
}

/* the marker, then (after a trip) the notice and the PERGAME.INI key for gid ("" = not known), named title */
void om_ptrip_apply(const om_pop_setup_req *q, const char *gid, const char *title)
{
    char *old = (char *)q->arena, *out = (char *)q->arena + PG_NEW_AT;
    uint32_t len = 0, n = 0;
    om_pergame g;
    int rc;
    if (((uintptr_t)old & 3u) || q->arena_cap < 2u * PG_NEW_AT) return;
    if (om_sd_size(OM_PATH_TRIP, &n) != 0) {
        s_mkdir(om_sd_path(OM_TRIP_DIR));               /* an existing folder is fine (FR_EXIST) */
        (void)om_sd_replace(OM_PATH_TRIP, k_mark, sizeof k_mark - 1);
    }
    if (!q->trip) return;
    trip_text(q->trip_msg, gid[0] ? title : "");
    if (!gid[0]) return;
    rc = om_sdw_read_file(OM_PATH_PERGAME, (uint8_t *)old, OM_PERGAME_MAX_BYTES + 4u, &len);
    if (rc == OM_SDW_NOFILE) len = 0;
    else if (rc != 0) return;
    if (om_pergame_get(old, len, gid, &g) < 0) return;
    if (!g.title[0]) {                                   /* a new section is named, as the panel's first save does */
        strncpy(g.title, title, OM_PG_TITLE_MAX);
        g.title[OM_PG_TITLE_MAX] = 0;
    }
    g.cheat_trip = 1;
    if (om_pergame_put(old, len, &g, out, OM_PERGAME_MAX_BYTES, &n) == OM_OK)
        (void)om_sd_replace(OM_PATH_PERGAME, out, n);
}

/* the game the trip was in: its set's lead disc's IP (one game id a set, as the menu's Launch Options take it) and its
 * shown name; no entry or no readable IP: the generic notice */
void om_ptrip(const om_pop_setup_req *q)
{
    char gid[OM_GID_MAX], title[OM_PG_TITLE_MAX + 1];
    gid[0] = title[0] = 0;
    if (q->trip && q->lib && q->recent < q->lib->count) {
        uint16_t at = (uint16_t)om_discset_lead(q->lib, q->recent);
        const om_sysid *ip;
        om_lib_entry e;
        om_game gm;
        om_libidx_entry(q->lib, at, &e);
        if (!(ip = om_info_find(at)) && om_info_load(&e, at) == 0) ip = om_info_find(at);
        if (ip) {
            uint8_t prod[OM_GID_PRODUCT], areas[10];
            uint32_t n;
            memset(prod, ' ', sizeof prod);
            memset(areas, ' ', sizeof areas);
            n = (uint32_t)strlen(ip->product);
            memcpy(prod, ip->product, n < sizeof prod ? n : sizeof prod);
            n = (uint32_t)strlen(ip->area);
            memcpy(areas, ip->area, n < sizeof areas ? n : sizeof areas);
            if (om_gameid_ini(prod, areas, gid) != 0) gid[0] = 0;
        }
        om_title(q->lib, &e, q->db && e.key[0] && om_gamesdb_find(q->db, e.key, &gm) ? &gm : NULL, title, sizeof title);
    }
    om_ptrip_apply(q, gid, title);
}
