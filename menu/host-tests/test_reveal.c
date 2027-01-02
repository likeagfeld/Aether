/* menu/host-tests/test_reveal.c -- start on the last-played game: in the list it was started from, else in its folder.
 * 0 Daytona in Racing (1); 1/2 Grandia d1/d2 in RPG (2), region J only; 3 at the root (8 items there). BSD-3-Clause. */
#include "th.h"
#include "browse.h"
#include "settings.h"

static om_tree t;
static om_sortctx s;
static om_browse b;

static om_libidx l;
static om_plist favs, recent;

/* A on the selected game, and the next start: RECENT.TXT written and read as the menu does; the path then shown */
static const char *start_and_return(const char **file)
{
    static char text[512], path[64];
    static uint16_t order[8], tmp[8];
    uint32_t next = 0, n;
    om_pathidx px;
    om_browse_place(&b, recent.from, sizeof recent.from);
    om_plist_push_front(&recent, om_browse_selected(&b)->idx);
    n = om_plist_emit(&recent, &l, &next, text, sizeof text - 1);
    text[n] = 0;
    om_pathidx_build(&px, &l, order, tmp);
    om_plist_init(&recent, OM_RECENT_MAX);
    CHECK_INT(om_plist_parse(&recent, &px, text, n), OM_OK);
    om_browse_return(&b, recent.from, recent.idx[0]);
    om_browse_path(&b, path, sizeof path);
    if (file) *file = text;
    return path;
}

static void open_list(int vroot, int row)
{   /* from the root: the list, and its row (< 0: the list itself holds the games) */
    while (om_browse_back(&b)) ;
    om_browse_move(&b, -99);
    om_browse_move(&b, vroot);
    CHECK_INT(om_browse_enter(&b), 1);
    om_browse_move(&b, -99);
    if (row < 0) return;
    om_browse_move(&b, row);
    CHECK_INT(om_browse_enter(&b), 1);
}

static void check_selected(int kind, int idx)
{
    const om_item *it = om_browse_selected(&b);
    CHECK(it != NULL);
    CHECK_INT(it->kind, kind); CHECK_INT(it->idx, idx);
}

static void test_return_to_list(void)
{
    const char *file;
    om_browse_set(&b, OM_SORT_AZ, OM_FILTER_ANY, 0);
    om_plist_toggle(&favs, 3); om_plist_toggle(&favs, 0);           /* Favorites: Daytona, unknown.iso */
    open_list(OM_VR_FAVS, -1);
    om_browse_move(&b, 1);
    CHECK_STR(start_and_return(&file), "/Favorites"); check_selected(OM_IT_GAME, 3);
    CHECK_STR(file, "#from /Favorites\nunknown.iso\n");
    CHECK_INT(om_browse_back(&b), 1); check_selected(OM_IT_VROOT, OM_VR_FAVS);
    open_list(OM_VR_FAVS, -1);
    CHECK_STR(start_and_return(NULL), "/Favorites"); check_selected(OM_IT_GAME, 0);
    open_list(OM_VR_RECENT, -1);
    om_browse_move(&b, 1);                                          /* unknown.iso, on top of it afterwards */
    CHECK_STR(start_and_return(NULL), "/Recently Played"); check_selected(OM_IT_GAME, 3); CHECK_INT(b.cur, 0);
    open_list(OM_VR_AZ, 1);
    om_browse_move(&b, 1);
    CHECK_STR(start_and_return(NULL), "/A-Z/G"); check_selected(OM_IT_GAME, 2);
    CHECK_INT(om_browse_back(&b), 1); check_selected(OM_IT_VSUB, 'G');
    CHECK_INT(om_browse_back(&b), 1); check_selected(OM_IT_VROOT, OM_VR_AZ);
    open_list(OM_VR_GENRE, 0);
    CHECK_STR(start_and_return(NULL), "/Genre/Racing"); check_selected(OM_IT_GAME, 0);
    open_list(OM_VR_REGION, 2);
    CHECK_STR(start_and_return(NULL), "/Region/North America"); check_selected(OM_IT_GAME, 0);
    om_browse_reveal(&b, 1);
    CHECK_STR(start_and_return(&file), "/RPG"); check_selected(OM_IT_GAME, 1);
    CHECK(strchr(file, '#') == NULL);                               /* a card folder: the file as it always was */
}

static void test_return_list_gone(void)
{   /* the game's own folder, as without the line */
    char buf[64];
    om_plist_toggle(&favs, 0);
    CHECK_INT(om_browse_return(&b, "/Favorites", 0), 1);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/Racing"); check_selected(OM_IT_GAME, 0);
    CHECK_INT(om_browse_return(&b, "/Genre/Racing Games", 0), 1);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/Racing");
    CHECK_INT(om_browse_return(&b, "/Genre/Rac", 0), 1);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/Racing");
    CHECK_INT(om_browse_return(&b, "nonsense", 0), 1);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/Racing");
    CHECK_INT(om_browse_return(&b, "", 0), 1);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/Racing");
    om_browse_set(&b, OM_SORT_AZ, OM_FILTER_ANY, 1u << 2);          /* the filter hides Grandia everywhere */
    CHECK_INT(om_browse_return(&b, "/A-Z/G", 1), 0);
    CHECK_INT(b.depth, 0);
}

int main(void)
{
    uint32_t nl, ng;
    uint8_t *fl = th_load(FIX("tiny.library.idx"), &nl), *fg = th_load(FIX("tiny.games.db"), &ng);
    om_gamesdb db;
    const om_item *it;
    char buf[64];
    CHECK_INT(om_libidx_open(&l, fl, nl), OM_OK);
    CHECK_INT(om_gamesdb_open(&db, fg, ng), OM_OK);
    CHECK_INT(om_tree_build(&t, &l), OM_OK);
    om_sortctx_build(&s, &l, &db);
    om_plist_init(&favs, OM_FAVS_MAX);
    om_plist_init(&recent, OM_RECENT_MAX);
    om_browse_init(&b, &t, &l, &s, &db, &favs, &recent);
    CHECK_INT(om_browse_reveal(&b, 1), 1);                      /* Grandia disc 1 -> /RPG, on it */
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/RPG");
    it = om_browse_selected(&b); CHECK(it != NULL);
    CHECK_INT(it->kind, OM_IT_GAME); CHECK_INT(it->idx, 1);
    CHECK_INT(om_browse_back(&b), 1);                           /* B: the root, cursor on the RPG folder */
    it = om_browse_selected(&b); CHECK_INT(it->kind, OM_IT_FOLDER); CHECK_INT(it->idx, 2);
    CHECK_INT(om_browse_reveal(&b, 2), 1);                      /* disc 2 of the same game: the same folder */
    it = om_browse_selected(&b); CHECK_INT(it->kind, OM_IT_GAME); CHECK_INT(it->idx, 2);
    CHECK_INT(om_browse_reveal(&b, 0), 1);                      /* Daytona -> /Racing (from inside /RPG: re-rooted) */
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/Racing");
    CHECK_INT(b.depth, 1);
    CHECK_INT(om_browse_reveal(&b, 3), 1);                      /* a game at the root */
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/");
    it = om_browse_selected(&b); CHECK_INT(it->idx, 3); CHECK_INT(b.cur, 7);
    om_browse_set(&b, OM_SORT_AZ, OM_FILTER_ANY, 1u << 2);      /* region U: Grandia (J) is filtered out */
    CHECK_INT(om_browse_reveal(&b, 1), 0);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/");   /* back at the root, no message */
    CHECK_INT(b.depth, 0);
    CHECK_INT(om_browse_reveal(&b, 999), 0);                    /* not in LIBRARY.IDX */
    CHECK_INT(b.depth, 0);
    CHECK_INT(b.cur, 0);                                        /* the top */
    test_return_to_list();
    test_return_list_gone();
    return th_done("test_reveal");
}
