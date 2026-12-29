/* menu/app/oncache.c -- the card's online games by id: read once online, then the covers, Change game's list,
    MY_GAMES and
 * a disc's stamp are made from it. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "art.h"
#include "onabi.h"
#include "ongames.h"
#include "satfs.h"
#include "satiator.h"
#include "sbc.h"

uint32_t g_cache_id[OM_GLUE_PICK];
uint16_t g_cache_lib[OM_GLUE_PICK];
uint8_t g_cache_n, g_cache_ok;
uint8_t g_games_read;
uint8_t g_n_my_games;
om_idx_cur g_my_games;
uint8_t g_my_games_asked;


static int count_one(const om_idx_line *l, void *ctx)
{
    (void)l; (void)ctx;
    if (g_n_my_games < 255u) g_n_my_games++;
    return 0;
}

const char *my_game_at(int i, uint32_t *id)
{
    const char *title;
    if (!i) {
        /* (link_tick ends it: the list is read over the HELLO's step) */
        if (g_my_games_asked) { g_my_games_asked = 0; card_ask_begin(); }
        idx_size_read();
        om_idx_cur_init(&g_my_games, idx_read, g_idx_size);
    }
    title = om_idx_at(&g_my_games, i, id);
    if (!*id && i < g_n_my_games) {                            /* "not read" goes out: cache_read reads them again, */
        g_on_link.my_unread = 1;                                 /* after a read error OM_IDX_TRIES - 1 times at most */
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
    if (idx_scan(count_one, 0) < 0 || silent || s_diag.tmo != t) { g_n_my_games = 0; g_on_link.my_unread = 1; }
    om_idx_cur_init(&g_my_games, idx_read, g_idx_size);
    om_glue_set_my_games(&g_on_link, g_n_my_games, my_game_at);
}

/* a connect the player started: MY_GAMES' read gets its one try. The redials the menu makes by itself (onglue.c
 * lost) do not: on a dead card that would go round -- connect, a timeout, the call lost, redial */
void my_connect(void) { g_my_games_asked = 1; }

static int cache_one(const om_idx_line *l, void *ctx)
{
    uint16_t e;
    (void)ctx;
    if (g_games_read < 255u) g_games_read++;
    if (g_cache_n < OM_GLUE_PICK && (e = lib_dir(l->dir)) != 0xFFFFu) { g_cache_id[g_cache_n] = l->id;
                                                                      g_cache_lib[g_cache_n++] = e; }
    return 0;
}

void cache_read(void)
{
    uint32_t t = s_diag.tmo;                               /* satiator.h: the card's unanswered commands so far */
    int r;
    if (card_silent()) return;                              /* (asking nothing is not an answer) */
    g_cache_n = g_games_read = 0;
    r = idx_scan(cache_one, 0);
    g_cache_ok = s_diag.tmo == t; /* read only once the card answered all of it (no file is
                                                            * an answer); else read again as card_hold allows */
    if (g_cache_ok && !r && g_on_link.my_unread) om_glue_my_games_read(&g_on_link, g_n_my_games = g_games_read);
}

/* a quiet frame online */
void cache_tick(void)
{
    if (!g_cache_ok && !card_hold()) cache_read();
}

uint16_t lib_cached(uint32_t id)
{
    uint8_t k;
    for (k = 0; id && k < g_cache_n; k++)
        if (g_cache_id[k] == id) return g_cache_lib[k];
    return 0xFFFFu;
}

/* no drive of our own: the library is what the helper can load here. Asked until it has read its folder */
static uint8_t s_helper_games_ok;

static uint32_t s_helper_games_at;

void helper_games(void)
{
    sb_games_t gs;
    int n;
    if (s_helper_games_ok || (int32_t)(g_frames - s_helper_games_at) < 0) return;
    s_helper_games_at = g_frames + 2u * g_fps;
    if (!sbc_games(&gs) || (gs.flags & SB_F_GAMES_BUSY)) return;
    if ((n = om_ongames(&gs, g_card.db_rc ? 0 : &g_card.db, g_bufs.lib, g_bufs.lib_cap, &g_card.lib, &g_idx_text,
                        &g_idx_text_len)) <= 0) return;
    s_helper_games_ok = 1;
    g_n_my_games = (uint8_t)n;
    g_cache_ok = 0;
    g_n_titles = 0;                                             /* the titles and covers looked up before it: again */
    g_cover_id = 0;
    om_online_keep.relist = 1;
}

static uint32_t s_find_id;                      /* a game's id -> its library entry (lib_of) */
static uint16_t s_find_lib;

static int find_one(const om_idx_line *l, void *ctx)
{
    (void)ctx;
    if (l->id != s_find_id) return 0;
    s_find_lib = lib_dir(l->dir);
    return s_find_lib != 0xFFFFu;               /* another disc of that game may be on the card */
}

uint16_t lib_of(uint32_t id, void *ctx)
{
    (void)ctx;
    if (g_cache_ok || card_hold()) return lib_cached(id);
    s_find_id = id;
    s_find_lib = 0xFFFFu;
    idx_scan(find_one, 0);
    return s_find_lib;
}

/* A game's disc for the helper (onglue.h om_glue_disc_fn): its library entry, then the stamp from its image. A
 * press's read waits as card_silent says, any other as card_hold; unanswered commands are counted with the others */
uint8_t disc_stamp(uint32_t id, int asked, uint8_t *stamp)
{
    uint32_t t = s_diag.tmo;
    uint16_t e;
    int rc;
    if (asked ? card_silent() : card_hold()) return OM_DS_SILENT;
    if (!g_cache_ok) return asked ? OM_DS_SILENT : OM_DS_LATER;  /* games not read: never "not on this card" */
    if ((e = lib_cached(id)) == 0xFFFFu && g_cache_n >= OM_GLUE_PICK) { /* more discs than the table holds */
        s_find_id = id;
        s_find_lib = 0xFFFFu;
        idx_scan(find_one, 0);
        if (s_diag.tmo != t) return OM_DS_SILENT;
        e = s_find_lib;
    }
    if (e == 0xFFFFu) return OM_DS_ABSENT;
    idx_close();
    om_art_invalidate();                                   /* ART.PAK closed first (idx_read) */
    rc = om_satfs_stamp(lib_path(e), stamp);
    card_asked(t);
    return om_stamp_status(rc, stamp);
}
