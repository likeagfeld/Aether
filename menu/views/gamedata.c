/* menu/views/gamedata.c -- what is known about a game in the list: its name, discs, ids and notes. BSD-3-Clause. */
#include <string.h>
#include "gamedata.h"
#include "browse.h"
#include "card.h"
#include "discset.h"
#include "gameid.h"
#include "gamesdb.h"
#include "info.h"
#include "libidx.h"
#include "libsort.h"
#include "menuimg.h"
#include "plist.h"
#include "sd.h"
#include "sdwrite.h"
#include "slotpick.h"
#include "sysid.h"
#include "title.h"
#include "tree.h"
#include "viewstate.h"

int game_lookup(const om_card *c, uint16_t idx, om_lib_entry *e, om_game *g)
{
    om_libidx_entry(&c->lib, idx, e);
    return !c->db_rc && e->key[0] && om_gamesdb_find(&c->db, e->key, g);
}

OM_COLD uint32_t set_disc_count(const om_card *c, uint16_t idx)
{
    static const om_libidx *lib;
    static uint32_t fp, n;
    static uint16_t at = 0xFFFF;
    uint16_t opt[1];
    if (!om_sort_set_row(&g_sort, idx)) return 0;
    if (at != idx || lib != &c->lib || fp != c->lib.fingerprint) {
        lib = &c->lib; fp = c->lib.fingerprint; at = idx;
        (void)om_discset_opts(&c->lib, idx, opt, 1, &n);
    }
    return n;
}

/* The name the details card, the panel and the loading screen show (title.h om_title); a set's row: its
 * title, else its list name (libsort.h: its folder's, or its own with "(Disc 1)" cut), never a " (Disc n)" */
OM_COLD void game_title(const om_card *c, uint16_t idx, const om_lib_entry *e, const om_game *g, char *out,
                               uint32_t cap)
{
    om_lib_entry e1;
    uint32_t n;
    if (!om_sort_set_row(&g_sort, idx)) { om_title(&c->lib, e, g, out, cap); return; }
    if (om_entry_name(&c->lib, e, g, &n) == om_entry_raw(&c->lib, e, &n)) {
        om_sortkey_name(&g_sort, idx, out, cap);
        return;
    }
    e1 = *e;
    e1.disc_total = 1;
    om_title(&c->lib, &e1, g, out, cap);
}

/* the disc a set's row starts by default as the list knows it (no SD read): the one last played (Recently Played),
 * else 1 */
OM_COLD uint32_t set_last_disc(const om_card *c, uint16_t row)
{
    uint16_t set = om_discset_id(&c->lib, row);
    uint32_t i, d;
    for (i = 0; i < g_prefs.recent.n; i++)
        if (g_prefs.recent.idx[i] < c->lib.count && om_discset_id(&c->lib, g_prefs.recent.idx[i]) == set &&
            (d = c->lib.table[32u * g_prefs.recent.idx[i] + 0x10]) >= 1 && d <= 9)   /* a disc the set lists */
            return d;
    return 1;
}

uint16_t genre_id(const om_card *c, const char *name)
{
    uint16_t i;
    if (c->db_rc || !name[0])
        return OM_FILTER_ANY;
    for (i = 0; i < g_sort.ngenre; i++) {
        const char *g = om_gamesdb_genre(&c->db, (uint8_t)i);
        if (g && !strcmp(g, name))
            return i;
    }
    return OM_FILTER_ANY;
}

uint32_t visible_count(const om_plist *p)
{   /* the count a virtual root opens to, i.e. under the active filter, a set once (browse.c rebuild) */
    return om_browse_plist_n(&g_list, p);
}

void row_label(const om_card *c, const om_item *it, char *out, uint32_t cap)
{
    (void)c;
    if (it->kind != OM_IT_GAME) {
        om_browse_label(&g_list, it, out, cap);
        return;
    }
    om_sortkey_name(&g_sort, it->idx, out, cap);
}

int is_fav(const om_item *it) { return it->kind == OM_IT_GAME && om_plist_find(&g_prefs.favs, it->idx) >= 0; }

/* the GAMES.DB compat note for key/area (gamesdb.h om_gdb_compat), the same guard om_loader_db_hint
 * uses. 0 = no compat row for this disc's regions (db not loaded, no key, or none on record). */
char g_saves_gid[OM_GID_MAX];
uint8_t g_saves_slot;

OM_COLD void read_saves_held(void)
{
    uint32_t buf[80], len = 0;
    if (om_sdw_read_head(OM_PATH_ACTIVE, (uint8_t *)buf, sizeof buf, &len) != 0 ||   /* line 1 is enough */
        om_active_parse((const char *)buf, len, g_saves_gid, &g_saves_slot) != 0)
        g_saves_gid[0] = 0;
}

OM_COLD int compat_note(const om_card *c, const char *key, uint8_t area, const char **note, uint8_t *flags)
{
    uint32_t rec;
    om_compat cp;
    if (c->db_rc || !key || !key[0] || !om_gamesdb_rec(&c->db, key, &rec) || !om_gdb_compat(&c->db, rec, area, &cp))
        return 0;
    *note = cp.note;
    if (flags) *flags = cp.flags;
    return 1;
}

OM_COLD void gid_from_ip(const om_sysid *ip, char gid[OM_GID_MAX])
{
    uint8_t prod[OM_GID_PRODUCT], areas[10];
    uint32_t n;
    memset(prod, ' ', sizeof prod);
    memset(areas, ' ', sizeof areas);
    n = (uint32_t)strlen(ip->product);
    memcpy(prod, ip->product, n < sizeof prod ? n : sizeof prod);
    n = (uint32_t)strlen(ip->area);
    memcpy(areas, ip->area, n < sizeof areas ? n : sizeof areas);
    if (om_gameid_ini(prod, areas, gid) != 0)
        gid[0] = 0;
}

OM_COLD const om_sysid *read_game_gid(const om_card *c, const om_lib_entry *e, uint16_t idx, char gid[OM_GID_MAX])
{
    uint16_t at = (uint16_t)om_discset_lead(&c->lib, idx);
    om_lib_entry le;
    const om_sysid *ip;
    gid[0] = 0;
    for (;;) {                                             /* the lead first (another disc of idx's set), then idx */
        const om_lib_entry *x = e;
        if (at != idx) { om_libidx_entry(&c->lib, at, &le); x = &le; }
        ip = om_info_find(at);
        if (!ip && om_info_load(x, at) == 0)
            ip = om_info_find(at);
        if (ip && !gid[0])
            gid_from_ip(ip, gid);
        if (at == idx)
            return ip;
        at = idx;
    }
}

int16_t genre_rank_of(const om_card *c)
{
    uint16_t id = genre_id(c, g_prefs.set.filter_genre);
    return id == OM_FILTER_ANY ? -1 : (int16_t)g_sort.genre_rank[id];
}

const char *genre_name_at(const om_card *c, int16_t rank)
{
    const char *g = rank < 0 || c->db_rc ? NULL : om_gamesdb_genre(&c->db, g_sort.genre_by_rank[rank]);
    return g ? g : "all";
}
