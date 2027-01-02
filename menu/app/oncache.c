/* menu/app/oncache.c -- the card's online games by id, read once online: the covers, Change game's list, MY_GAMES and
 * a disc's stamp are made from it. BSD-3-Clause. */
#include "onparts.h"
#include "art.h"
#include "onabi.h"
#include "ongames.h"
#include "satfs.h"
#include "satiator.h"

/* --- the cache --- */
uint32_t g_cache_id[OM_GLUE_GAMES];
uint16_t g_cache_lib[OM_GLUE_GAMES];
uint8_t g_cache_has[OM_GLUE_GAMES];
uint8_t g_cache_n, g_cache_ok;
uint8_t g_games_read;

static int cache_one(const om_idx_line *l, void *ctx)
{
    uint16_t entry;
    (void)ctx;
    if (g_games_read < 255u) g_games_read++;
    if (g_cache_n >= OM_GLUE_GAMES || (entry = lib_dir(l->dir)) == NO_ENTRY) return 0;
    g_cache_id[g_cache_n] = l->id;
    g_cache_has[g_cache_n] = OM_HAS_UNREAD;
    g_cache_lib[g_cache_n++] = entry;
    return 0;
}

void cache_read(void)
{   /* good once the card answered all of it: no file is an answer, asking nothing is not */
    uint32_t t = s_diag.tmo;
    int r;
    if (card_silent()) return;
    g_cache_n = g_games_read = 0;
    r = idx_scan(cache_one, 0);
    g_cache_ok = s_diag.tmo == t;
    if (g_cache_ok && !r && g_on_link.my_games_unread) om_glue_my_games_read(&g_on_link, g_n_my_games = g_games_read);
}

void cache_tick(void)
{
    if (!g_cache_ok && !card_hold()) cache_read();
}

uint16_t lib_cached(uint32_t id)
{
    uint8_t k;
    for (k = 0; id && k < g_cache_n; k++)
        if (g_cache_id[k] == id) return g_cache_lib[k];
    return NO_ENTRY;
}

/* --- one game's entry --- */
typedef struct { uint32_t id; uint16_t entry; } wanted;

static int find_one(const om_idx_line *l, void *ctx)
{   /* goes on past a disc that is not in the library: another of that game may be */
    wanted *want = (wanted *)ctx;
    if (l->id != want->id) return 0;
    want->entry = lib_dir(l->dir);
    return want->entry != NO_ENTRY;
}

static uint16_t lib_find(uint32_t id)
{
    wanted want = { id, NO_ENTRY };
    idx_scan(find_one, &want);
    return want.entry;
}

uint16_t lib_of(uint32_t id, void *ctx)
{
    (void)ctx;
    if (g_cache_ok || card_hold()) return lib_cached(id);
    return lib_find(id);
}

uint8_t disc_stamp(uint32_t id, int asked, uint8_t *stamp)
{
    uint32_t t = s_diag.tmo;
    uint16_t entry;
    int rc;
    if (asked ? card_silent() : card_hold()) return OM_DS_SILENT;
    if (!g_cache_ok) return asked ? OM_DS_SILENT : OM_DS_LATER;    /* not read yet: never "not on this card" */
    entry = lib_cached(id);
    if (entry == NO_ENTRY && g_cache_n >= OM_GLUE_GAMES) {         /* more discs than the cache holds */
        entry = lib_find(id);
        if (s_diag.tmo != t) return OM_DS_SILENT;
    }
    if (entry == NO_ENTRY) return OM_DS_ABSENT;
    idx_close();
    om_art_invalidate();
    rc = om_satfs_stamp(lib_path(entry), stamp);
    card_asked(t);
    return om_stamp_status(rc, stamp);
}

/* --- MY_GAMES: the card's games told to the helper --- */
uint8_t g_n_my_games;
om_idx_cur g_my_games;
uint8_t g_my_games_asked;

static int count_one(const om_idx_line *l, void *ctx)
{
    (void)l;
    (void)ctx;
    if (g_n_my_games < 255u) g_n_my_games++;
    return 0;
}

const char *my_game_at(int i, uint32_t *id)
{
    const char *title;
    if (!i) {
        if (g_my_games_asked) { g_my_games_asked = 0; card_ask_begin(); }   /* link_tick ends it, after HELLO's step */
        idx_size_read();
        om_idx_cur_init(&g_my_games, idx_read, g_idx_size);
    }
    title = om_idx_at(&g_my_games, i, id);
    if (!*id && i < g_n_my_games) {                     /* "not read" goes out, and cache_read reads them again, */
        g_on_link.my_games_unread = 1;                        /* after a read error OM_IDX_TRIES - 1 times at most */
        if (card_silent()) g_cache_ok = 0;
        else if (g_unanswered < OM_IDX_TRIES - 1u) { g_unanswered++; g_cache_ok = 0; }
    }
    return title;
}

void games_load(void)
{   /* no file is an answer (no games); a command the card did not answer, or a part read, is not */
    uint32_t t = s_diag.tmo;
    int silent = card_silent();
    g_n_my_games = 0;
    if (idx_scan(count_one, 0) < 0 || silent || s_diag.tmo != t) { g_n_my_games = 0; g_on_link.my_games_unread = 1; }
    om_idx_cur_init(&g_my_games, idx_read, g_idx_size);
    om_glue_set_my_games(&g_on_link, g_n_my_games, my_game_at);
}

static void helper_row(const sb_game_t *row, void *ctx)
{
    sb_games_t *games = (sb_games_t *)ctx;
    if (games->n < SB_MAX_GAMES) games->game[games->n++] = *row;
}

void helper_games(void)
{   /* asked until it has read its folder */
    static uint8_t s_done;
    static uint32_t s_again_at;
    uint32_t cap = g_bufs.lib_cap - sizeof(sb_games_t);
    sb_games_t *games = (sb_games_t *)(void *)(g_bufs.lib + cap);  /* its end is free: no card, so no LIBRARY.IDX in it */
    int n;
    if (s_done || (int32_t)(g_frames - s_again_at) < 0) return;
    s_again_at = g_frames + 2u * g_fps;
    games->n = 0;
    if (!sbc_games(&games->flags, helper_row, games) || (games->flags & SB_F_GAMES_BUSY)) return;
    n = om_ongames(games, g_card.db_rc ? 0 : &g_card.db, g_bufs.lib, cap, &g_card.lib, &g_idx_text, &g_idx_text_len);
    if (n <= 0) return;
    s_done = 1;
    g_n_my_games = (uint8_t)n;
    g_cache_ok = 0;                                     /* what was looked up before it: again */
    g_n_titles = 0;
    g_cover_id = 0;
    om_online_keep.relist = 1;
}
