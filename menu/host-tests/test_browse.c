/* menu/host-tests/test_browse.c -- virtual roots over tiny.library.idx + tiny.games.db.
 * Entries: 0 Daytona USA (Racing, JTUE, 1995, folder Racing), 1/2 Grandia d1/d2 (RPG, J, folder RPG),
 * 3 unknown.iso (at the root, no DB match, no region; its LIBRARY.IDX override MY HOMEBREW names no row, 2026-11-27). 2026-11-23 (Satiator Rings' model): a card
 * folder lists its folders first, by name (om_title_cmp: "Racing" < "RPG", not raw bytes), then its files. */
#include "th.h"
#include "browse.h"
#include "onpick.h"
#include "settings.h"
#include "title.h"

static om_tree t;
static om_sortctx s;
static om_browse b;

static void lab(char *out) { om_browse_label(&b, om_browse_selected(&b), out, 40); }

int main(void)
{
    uint32_t nl, ng;
    uint8_t *fl = th_load(FIX("tiny.library.idx"), &nl), *fg = th_load(FIX("tiny.games.db"), &ng);
    om_libidx l;
    om_gamesdb db;
    om_plist favs, recent;
    const om_item *it;
    uint16_t n;
    char buf[64];
    CHECK_INT(om_libidx_open(&l, fl, nl), OM_OK);
    CHECK_INT(om_gamesdb_open(&db, fg, ng), OM_OK);
    CHECK_INT(om_tree_build(&t, &l), OM_OK);
    om_sortctx_build(&s, &l, &db);
    om_plist_init(&favs, OM_FAVS_MAX); om_plist_toggle(&favs, 3); om_plist_toggle(&favs, 0);
    om_plist_init(&recent, OM_RECENT_MAX); om_plist_push_front(&recent, 3); om_plist_push_front(&recent, 1);
    om_browse_init(&b, &t, &l, &s, &db, &favs, &recent);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 8);                               /* 5 virtual roots + Racing (Daytona) + RPG (Grandia) + game 3 */
    CHECK_INT(it[0].kind, OM_IT_VROOT); CHECK_INT(it[4].idx, OM_VR_REGION);
    CHECK_INT(it[5].kind, OM_IT_FOLDER); CHECK_INT(it[5].idx, 1);      /* Racing: "Daytona USA" sorts first */
    CHECK_INT(it[6].kind, OM_IT_FOLDER); CHECK_INT(it[6].idx, 2);      /* RPG: "Grandia" */
    CHECK_INT(it[7].kind, OM_IT_GAME); CHECK_INT(it[7].idx, 3);
    lab(buf); CHECK_STR(buf, "Favorites/");                       /* addendum 7: American spelling */
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/");
    CHECK_INT(om_browse_back(&b), 0);                              /* B at the root does nothing (spec §7.4) */
    CHECK_INT(om_browse_enter(&b), 1);                             /* Favourites: sorted A-Z -> Daytona, unknown.iso */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 2); CHECK_INT(it[0].idx, 0); CHECK_INT(it[1].idx, 3);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/Favorites");
    CHECK_INT(om_browse_enter(&b), 2);                             /* A on a game = launch */
    CHECK_INT(om_browse_back(&b), 1);
    om_browse_move(&b, 1);                                         /* Recently Played: MRU order, not sorted */
    CHECK_INT(om_browse_enter(&b), 1);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 2); CHECK_INT(it[0].idx, 1); CHECK_INT(it[1].idx, 3);
    om_browse_back(&b);
    om_browse_move(&b, 1);                                         /* A-Z: buckets D, G, U (the shown names: */
    om_browse_enter(&b);                                           /* single-game folders Daytona USA, Grandia; the
                                                                    * file unknown.iso, not its override) */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 3); CHECK_INT(it[0].kind, OM_IT_VSUB); CHECK_INT(it[0].idx, 'D'); CHECK_INT(it[2].idx, 'U');
    om_browse_move(&b, 1);
    lab(buf); CHECK_STR(buf, "G/");
    om_browse_enter(&b);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 2); CHECK_INT(it[0].idx, 1); CHECK_INT(it[1].idx, 2);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/A-Z/G");
    {   /* 2026-11-25 (the return from a tool): the place saved as handoff.h's om_retblk saves it, replayed from a
         * fresh browser -- the same path, cursor and game, and B climbs the same way back */
        static om_browse r;
        om_loc path[OM_MAX_DEPTH + 3];
        uint32_t d = b.depth, k;
        om_browse_move(&b, 1);                                     /* Grandia disc 2 */
        for (k = 0; k < d; k++) path[k] = b.stack[k];
        path[d] = b.loc;
        om_browse_init(&r, &t, &l, &s, &db, &favs, &recent);
        CHECK_INT(om_browse_replay(&r, path, d, b.cur, b.top), 1);
        om_browse_path(&r, buf, sizeof buf); CHECK_STR(buf, "/A-Z/G");
        CHECK_INT(r.depth, 2);
        CHECK_INT(om_browse_selected(&r)->kind, OM_IT_GAME);
        CHECK_INT(om_browse_selected(&r)->idx, 2);
        CHECK_INT(om_browse_back(&r), 1); CHECK_INT(r.cur, 1);    /* back on G */
        CHECK_INT(om_browse_back(&r), 1); CHECK_INT(r.cur, 2);    /* back on A-Z */
        CHECK_INT(om_browse_replay(&r, path, d, 9, 0), 0);         /* a cursor past the list: the root, top */
        CHECK_INT(r.depth, 0); CHECK_INT(r.cur, 0);
        path[2].arg = 'Q';                                         /* a bucket that is gone */
        CHECK_INT(om_browse_replay(&r, path, d, 0, 0), 0);
        CHECK_INT(r.depth, 0); CHECK_INT(r.cur, 0);
        path[0].arg = 1;                                           /* not from the card root */
        CHECK_INT(om_browse_replay(&r, path, d, 0, 0), 0);
        CHECK_INT(om_browse_replay(&r, path, OM_MAX_DEPTH + 2, 0, 0), 0);   /* deeper than the stack */
        path[0].arg = 0;
        path[1].kind = 7;                                          /* not a location kind */
        CHECK_INT(om_browse_replay(&r, path, d, 0, 0), 0);
        CHECK_INT(om_browse_replay(&r, path, 0, 6, 0), 1);         /* the root itself, on the RPG folder */
        CHECK_INT(om_browse_selected(&r)->kind, OM_IT_FOLDER); CHECK_INT(om_browse_selected(&r)->idx, 2);
        om_browse_move(&b, -1);
    }
    om_browse_back(&b);
    CHECK_INT(b.cur, 1);                                           /* bucket list remembers G */
    om_browse_back(&b);
    CHECK_INT(b.cur, 2);                                           /* root remembers A-Z */
    om_browse_move(&b, 1);                                         /* Genre: Racing, RPG (name order), Unknown */
    om_browse_enter(&b);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 3);
    lab(buf); CHECK_STR(buf, "Racing/");
    om_browse_move(&b, 2); lab(buf); CHECK_STR(buf, "Unknown/");
    om_browse_enter(&b);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 1); CHECK_INT(it[0].idx, 3);
    om_browse_back(&b); om_browse_back(&b);
    om_browse_move(&b, 1);                                         /* Region: Japan, Asia, N. America, Europe, Unknown */
    om_browse_enter(&b);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 5);
    lab(buf); CHECK_STR(buf, "Japan/");
    om_browse_enter(&b);                                           /* Japan: Daytona (JTUE) + both Grandia discs */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 3);
    om_browse_back(&b); om_browse_back(&b);
    om_browse_set(&b, OM_SORT_AZ, OM_FILTER_ANY, 1u << 2);         /* U only: game 3 has no region: hidden; the
                                                                     * folder rows Racing and RPG are never filtered
                                                                     * (2026-11-23, Satiator Rings' model) */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 7);
    CHECK_INT(b.cur, 4);                                           /* "Region" still selected */
    om_browse_move(&b, -4);
    om_browse_enter(&b);                                           /* Favourites under the U filter: Daytona only */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 1); CHECK_INT(it[0].idx, 0);
    om_browse_back(&b);
    om_browse_set(&b, OM_SORT_AZ, 2, 0);                           /* genre RPG only: A-Z has just G */
    om_browse_move(&b, 2);
    om_browse_enter(&b);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 1); CHECK_INT(it[0].idx, 'G');
    om_browse_back(&b);
    om_browse_set(&b, OM_SORT_AZ, OM_FILTER_ANY, 0);
    om_browse_move(&b, 10);                                        /* to the last item, game 3, then into folder RPG */
    CHECK_INT(b.cur, 7);
    CHECK_INT(OM_ROWS, 8);                                         /* the view shows 8 rows of 14 px */
    CHECK_INT(b.top, 0);                                           /* 8 items fill the 8 rows exactly: no scroll */
    om_browse_page(&b, -1); CHECK_INT(b.cur, 0); CHECK_INT(b.top, 0);
    om_browse_page(&b, 1); CHECK_INT(b.cur, 7); CHECK_INT(b.top, 0);
    om_browse_step(&b, 1, 0); CHECK_INT(b.cur, 7);                 /* a held Down stops at the last item */
    om_browse_step(&b, 1, 1); CHECK_INT(b.cur, 0); CHECK_INT(b.top, 0);   /* a fresh press wraps to the top */
    om_browse_step(&b, -1, 0); CHECK_INT(b.cur, 0);                /* a held Up stops there */
    om_browse_step(&b, -1, 1); CHECK_INT(b.cur, 7);                /* and a fresh one wraps to the bottom */
    om_browse_step(&b, -1, 1); CHECK_INT(b.cur, 6);                /* inside the list: one row, as move */
    om_browse_step(&b, 1, 1); CHECK_INT(b.cur, 7);
    om_browse_move(&b, -1);                                      /* RPG is now one position closer to the end
                                                                     * than Racing (A-Z: Racing/Daytona < RPG/Grandia) */
    lab(buf); CHECK_STR(buf, "RPG/");
    CHECK_INT(om_browse_enter(&b), 1);
    om_browse_path(&b, buf, sizeof buf); CHECK_STR(buf, "/RPG");
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 2); CHECK_INT(it[0].kind, OM_IT_GAME);
    om_plist_toggle(&favs, 3);                                     /* favourites now [0] */
    om_browse_back(&b); om_browse_move(&b, -10); om_browse_enter(&b);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 1);
    om_plist_toggle(&favs, 3);                                     /* added while the list is shown (X in the view) */
    om_browse_refresh(&b);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 2);
    CHECK_INT(om_browse_selected(&b)->idx, 0);                     /* selection stays on the same game */
    om_browse_move(&b, 1);
    CHECK_INT(om_browse_selected(&b)->idx, 3);
    om_plist_toggle(&favs, 3);                                     /* remove the selected game */
    om_browse_refresh(&b);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 1); CHECK_INT(b.cur, 0);                          /* cursor clamped, never past the end */
    free(fl); free(fg);

    {   /* 2026-11-23, Satiator Rings' browse model on the user's card (G:\SATIATOR BACKUP\!_LEISURE SUIT LARRY):
         * LARRY 1 (one .cue, no subfolder) is a single-game folder: an entry of its parent, named and listed as the
         * folder, A acts on its game. LARRY 6 (game.cue + OLD\) opens as a list: OLD (itself a single-game folder,
         * lsl6.cue) first with the folders, then game.cue, named by its exact file name. Built as the scanners lay
         * the card out (contract clarification 7). */
        om_lib_entry entbuf[8], e;
        uint16_t order[8];
        om_lib_folder fold[8];
        char pool[512];
        uint8_t out2[4096];
        uint32_t outlen;
        om_libw w;
        om_tree t2;
        om_libidx l2;
        om_sortctx s2;
        om_browse b2;
        om_plist favs2, recent2;
        const om_item *it2;
        uint16_t n2;
        char buf2[64];
        om_lib_entry e2;

#define MKE(p, f) do { memset(&e, 0, sizeof e); e.path = (p); e.folder = (f); e.disc = e.disc_total = 1; e.title = "";     e.image_type = 1; CHECK_INT(om_libw_entry(&w, &e), OM_OK); } while (0)

        om_libw_init(&w, entbuf, 8, order, fold, 8, pool, sizeof pool);
        CHECK_INT(om_libw_folder(&w, "", 0xFFFF), 0);
        CHECK_INT(om_libw_folder(&w, "!_LEISURE SUIT LARRY", 0), 1);
        CHECK_INT(om_libw_folder(&w, "!_LEISURE SUIT LARRY/LARRY 6", 1), 2);
        CHECK_INT(om_libw_folder(&w, "Zeta", 1), 3);                                    /* an empty folder */
        MKE("!_LEISURE SUIT LARRY/LARRY 1/Leisure Suit Larry 1 Saturn.cue", 1);         /* LARRY 1 */
        MKE("!_LEISURE SUIT LARRY/LARRY 6/OLD/lsl6.cue", 2);                            /* OLD */
        MKE("!_LEISURE SUIT LARRY/LARRY 6/game.cue", 2);
        MKE("!_LEISURE SUIT LARRY/aaa loose.iso", 1);                                   /* a loose file */
#undef MKE
        CHECK_INT(om_libw_finish(&w, 1, 0, 20261123u, out2, sizeof out2, &outlen), OM_OK);
        CHECK_INT(om_libidx_open(&l2, out2, outlen), OM_OK);
        CHECK_INT(om_tree_build(&t2, &l2), OM_OK);
        om_sortctx_build(&s2, &l2, NULL);
        om_plist_init(&favs2, OM_FAVS_MAX);
        om_plist_init(&recent2, OM_RECENT_MAX);
        om_browse_init(&b2, &t2, &l2, &s2, NULL, &favs2, &recent2);
        om_browse_move(&b2, 5); CHECK_INT(om_browse_enter(&b2), 1);    /* into !_LEISURE SUIT LARRY */
        it2 = om_browse_items(&b2, &n2);
        /* folders first, by name (LARRY 1 is a folder entry acting as its game), then the files */
        CHECK_INT(n2, 4);
        CHECK_INT(it2[0].kind, OM_IT_GAME);   om_libidx_entry(&l2, it2[0].idx, &e2);
        CHECK_STR(e2.path, "!_LEISURE SUIT LARRY/LARRY 1/Leisure Suit Larry 1 Saturn.cue");
        om_title(&l2, &e2, NULL, buf2, sizeof buf2); CHECK_STR(buf2, "LARRY 1");
        CHECK_INT(it2[1].kind, OM_IT_FOLDER); CHECK_INT(it2[1].idx, 2);  /* LARRY 6 */
        om_browse_label(&b2, &it2[1], buf2, sizeof buf2); CHECK_STR(buf2, "LARRY 6/");
        CHECK_INT(it2[2].kind, OM_IT_FOLDER); CHECK_INT(it2[2].idx, 3);  /* Zeta */
        CHECK_INT(it2[3].kind, OM_IT_GAME);   om_libidx_entry(&l2, it2[3].idx, &e2);
        om_title(&l2, &e2, NULL, buf2, sizeof buf2); CHECK_STR(buf2, "aaa loose.iso");   /* the exact file name */
        CHECK_INT(om_browse_enter(&b2), 2);                             /* A on LARRY 1: its game (the panel) */
        om_browse_move(&b2, 1); CHECK_INT(om_browse_enter(&b2), 1);     /* LARRY 6: a list */
        it2 = om_browse_items(&b2, &n2);
        CHECK_INT(n2, 2);
        CHECK_INT(it2[0].kind, OM_IT_GAME); om_libidx_entry(&l2, it2[0].idx, &e2);
        om_title(&l2, &e2, NULL, buf2, sizeof buf2); CHECK_STR(buf2, "OLD");             /* a folder entry, first */
        CHECK_INT(it2[1].kind, OM_IT_GAME); om_libidx_entry(&l2, it2[1].idx, &e2);
        om_title(&l2, &e2, NULL, buf2, sizeof buf2); CHECK_STR(buf2, "game.cue");
        CHECK_INT(om_browse_enter(&b2), 2);                             /* OLD acts as its game */
        om_browse_path(&b2, buf2, sizeof buf2); CHECK_STR(buf2, "/!_LEISURE SUIT LARRY/LARRY 6");
        CHECK_INT(om_sort_is_folder(&s2, it2[0].idx), 1); CHECK_INT(om_sort_is_folder(&s2, it2[1].idx), 0);
    }
    {   /* Aether Online (plan Task 4): with b.online the root's first row; A on it says 3; only at the root */
        om_browse_init(&b, &t, &l, &s, &db, &favs, &recent);
        b.online = 1;
        om_browse_refresh(&b);                                         /* keeps Favorites selected */
        CHECK_INT(b.cur, 1);
        om_browse_move(&b, -1);
        it = om_browse_items(&b, &n);
        CHECK_INT(n, 9);
        CHECK_INT(it[0].kind, OM_IT_ONLINE); CHECK_INT(it[1].kind, OM_IT_VROOT); CHECK_INT(it[1].idx, OM_VR_FAVS);
        lab(buf); CHECK_STR(buf, "Aether Online");                     /* a row, no folder glyph */
        CHECK_INT(om_browse_enter(&b), 3);
        CHECK_INT(b.depth, 0);                                         /* nothing entered */
        om_browse_move(&b, 6);                                         /* Racing */
        CHECK_INT(om_browse_enter(&b), 1);
        it = om_browse_items(&b, &n);
        CHECK(n > 0 && it[0].kind != OM_IT_ONLINE);                    /* not inside a folder */
        CHECK_INT(om_browse_back(&b), 1);
        CHECK_INT(b.cur, 6);
        om_browse_set(&b, OM_SORT_MULTI, OM_FILTER_ANY, b.filter_region);
        it = om_browse_items(&b, &n);
        CHECK(n == 0 || it[0].kind != OM_IT_ONLINE);                   /* the Multi-disc list: games only */
    }
    {   /* 2026-12-02 the online buckets: the card root's AetherOnlineGames, "XBAND & NetLink" (Japan, USA inside, ordinary
         * folders) and "Online Homebrew" are not listed at the root (the user's design: the Aether Online row's popup
         * opens them, om_browse_open_bucket); B climbs back to the root. Membership is the PATH: a patched copy keeps
         * the retail product code (11 of 11 retail/patched pairs on the user's card), so the retail copy in Games/
         * stays there and the patched one in the XBAND bucket, neither merged into the other; both are in A-Z. Reveal
         * (New room's picker) and replay (the return from a tool) still reach a game inside a bucket. The first block
         * (no bucket folders: 8 rows) is the card without them. */
        static om_lib_entry entbuf[16], e;
        static uint16_t order[16];
        static om_lib_folder fold[16];
        static char pool[2048];
        static uint8_t out2[8192];
        static om_tree t2;
        static om_libidx l2;
        static om_sortctx s2;
        static om_browse b2, r2;
        static om_plist favs2, recent2;
        uint32_t outlen, k, d;
        om_libw w;
        const om_item *it2;
        uint16_t n2, retail = 0xFFFF, patched = 0xFFFF, aog = 0xFFFF, coup = 0xFFFF;
        char buf2[96];
        om_lib_entry e2;
        om_loc path[OM_MAX_DEPTH + 3];

#define MKE(p, f, k) do { memset(&e, 0, sizeof e); e.path = (p); e.folder = (f); e.disc = e.disc_total = 1; e.title = ""; \
                          strcpy(e.key, (k)); e.image_type = 1; CHECK_INT(om_libw_entry(&w, &e), OM_OK); } while (0)
        om_libw_init(&w, entbuf, 16, order, fold, 16, pool, sizeof pool);
        CHECK_INT(om_libw_folder(&w, "", 0xFFFF), 0);
        CHECK_INT(om_libw_folder(&w, "AAA Games", 0), 1);
        CHECK_INT(om_libw_folder(&w, "AetherOnlineGames", 0), 2);
        CHECK_INT(om_libw_folder(&w, "Games", 0), 3);
        CHECK_INT(om_libw_folder(&w, "Online Homebrew", 0), 4);
        CHECK_INT(om_libw_folder(&w, "XBAND & NetLink", 0), 5);
        CHECK_INT(om_libw_folder(&w, "XBAND & NetLink/Japan", 5), 6);
        CHECK_INT(om_libw_folder(&w, "XBAND & NetLink/USA", 5), 7);
        CHECK_INT(om_libw_folder(&w, "Zebra", 0), 8);
        CHECK_INT(om_libw_folder(&w, "xband & netlink2", 0), 9);                  /* not a bucket: a name, exactly */
        MKE("AAA Games/Daytona USA.cue", 1, "MK-81200");
        MKE("AAA Games/Sega Rally.cue", 1, "MK-81207");
        MKE("AetherOnlineGames/Saturn Bomberman AO/game.cue", 2, "MK-81070");    /* the Aether Online disc */
        MKE("Games/Saturn Bomberman.cue", 3, "MK-81070");                         /* retail */
        MKE("Games/Virtua Fighter.cue", 3, "MK-81005");
        MKE("Online Homebrew/Coup/coup.cue", 4, "");
        MKE("Online Homebrew/Disasteroids/d.cue", 4, "");
        MKE("XBAND & NetLink/USA/Saturn Bomberman XBAND.cue", 7, "MK-81070");      /* patched: the retail key */
        MKE("XBAND & NetLink/USA/Duke Nukem 3D.cue", 7, "T-12520H");
        MKE("XBAND & NetLink/Japan/Keriotosse XBAND.cue", 6, "T-30306G");
        MKE("Zebra/z.cue", 8, "T-99999G");
        MKE("xband & netlink2/x.cue", 9, "T-99998G");
#undef MKE
        CHECK_INT(om_libw_finish(&w, 1, 0, 20261202u, out2, sizeof out2, &outlen), OM_OK);
        CHECK_INT(om_libidx_open(&l2, out2, outlen), OM_OK);
        CHECK_INT(om_tree_build(&t2, &l2), OM_OK);
        om_sortctx_build(&s2, &l2, NULL);
        for (k = 0; k < l2.count; k++) {
            om_libidx_entry(&l2, k, &e2);
            if (!strcmp(e2.path, "Games/Saturn Bomberman.cue")) retail = (uint16_t)k;
            if (!strcmp(e2.path, "XBAND & NetLink/USA/Saturn Bomberman XBAND.cue")) patched = (uint16_t)k;
            if (!strcmp(e2.path, "AetherOnlineGames/Saturn Bomberman AO/game.cue")) aog = (uint16_t)k;
            if (!strcmp(e2.path, "Online Homebrew/Coup/coup.cue")) coup = (uint16_t)k;
        }
        CHECK(retail != 0xFFFF && patched != 0xFFFF && aog != 0xFFFF && coup != 0xFFFF);
        om_libidx_entry(&l2, retail, &e2); CHECK_STR(e2.key, "MK-81070");
        om_libidx_entry(&l2, patched, &e2); CHECK_STR(e2.key, "MK-81070");       /* one key, two buckets */
        om_plist_init(&favs2, OM_FAVS_MAX);
        om_plist_init(&recent2, OM_RECENT_MAX);
        om_browse_init(&b2, &t2, &l2, &s2, NULL, &favs2, &recent2);
        CHECK_INT(b2.bucket[OM_BK_AETHER], 2); CHECK_INT(b2.bucket[OM_BK_XBAND], 5);
        CHECK_INT(b2.bucket[OM_BK_HOMEBREW], 4);
        b2.online = 1;
        om_browse_refresh(&b2);
        it2 = om_browse_items(&b2, &n2);                    /* the root: Online, the virtual roots, the other folders */
        CHECK_INT(n2, 1 + OM_VR_COUNT + 4);
        CHECK_INT(it2[0].kind, OM_IT_ONLINE);
        CHECK_INT(it2[1].kind, OM_IT_VROOT); CHECK_INT(it2[1].idx, OM_VR_FAVS);
        CHECK_INT(it2[6].idx, 1); CHECK_INT(it2[7].idx, 3); CHECK_INT(it2[8].idx, 9); CHECK_INT(it2[9].idx, 8);
        for (k = 1 + OM_VR_COUNT; k < n2; k++) CHECK(it2[k].kind == OM_IT_FOLDER && it2[k].idx != 2 && it2[k].idx != 4 &&
                                                     it2[k].idx != 5);
        om_browse_move(&b2, -20); om_browse_move(&b2, 7);                        /* Games: the retail copy, not patched */
        CHECK_INT(om_browse_selected(&b2)->idx, 3);
        CHECK_INT(om_browse_enter(&b2), 1);
        it2 = om_browse_items(&b2, &n2);
        CHECK_INT(n2, 2);
        CHECK(it2[0].idx == retail || it2[1].idx == retail);
        CHECK(it2[0].idx != patched && it2[1].idx != patched);
        CHECK_INT(om_browse_open_bucket(&b2, OM_BK_XBAND), 1);                   /* from anywhere: the root, then in */
        om_browse_path(&b2, buf2, sizeof buf2); CHECK_STR(buf2, "/XBAND & NetLink");
        CHECK_INT(b2.depth, 1);
        it2 = om_browse_items(&b2, &n2);
        CHECK_INT(n2, 2); CHECK_INT(it2[0].idx, 6); CHECK_INT(it2[1].idx, 7);
        om_browse_move(&b2, 1); CHECK_INT(om_browse_enter(&b2), 1);              /* USA: the patched copy, not retail */
        it2 = om_browse_items(&b2, &n2);
        CHECK_INT(n2, 2);
        CHECK(it2[0].idx == patched || it2[1].idx == patched);
        CHECK(it2[0].idx != retail && it2[1].idx != retail);
        CHECK_INT(om_browse_back(&b2), 1); CHECK_INT(b2.cur, 1);                 /* on USA */
        CHECK_INT(om_browse_back(&b2), 1); CHECK_INT(b2.depth, 0);              /* B: the root, its cursor at the top */
        CHECK_INT(b2.cur, 0);
        CHECK_INT(om_browse_back(&b2), 0);
        CHECK_INT(om_browse_open_bucket(&b2, OM_BK_HOMEBREW), 1);
        om_browse_path(&b2, buf2, sizeof buf2); CHECK_STR(buf2, "/Online Homebrew");
        it2 = om_browse_items(&b2, &n2);
        CHECK_INT(n2, 2); CHECK(it2[0].idx == coup);                             /* single-game folders, by name */
        CHECK_INT(om_browse_open_bucket(&b2, OM_BK_AETHER), 1);
        om_browse_path(&b2, buf2, sizeof buf2); CHECK_STR(buf2, "/AetherOnlineGames");
        CHECK_INT(om_browse_open_bucket(&b2, OM_BK_COUNT), 0);
        CHECK_INT(b2.depth, 0);
        CHECK_INT(om_browse_reveal(&b2, patched), 1);                            /* each copy found in its own folder */
        om_browse_path(&b2, buf2, sizeof buf2); CHECK_STR(buf2, "/XBAND & NetLink/USA");
        CHECK_INT(b2.depth, 2);
        CHECK_INT(om_browse_selected(&b2)->idx, patched);
        for (d = 0; d < b2.depth; d++) path[d] = b2.stack[d];                    /* the return from a tool, there */
        path[d] = b2.loc;
        om_browse_init(&r2, &t2, &l2, &s2, NULL, &favs2, &recent2);
        CHECK_INT(om_browse_replay(&r2, path, b2.depth, b2.cur, b2.top), 1);
        CHECK_INT(om_browse_selected(&r2)->idx, patched);
        om_browse_path(&r2, buf2, sizeof buf2); CHECK_STR(buf2, "/XBAND & NetLink/USA");
        CHECK_INT(om_browse_reveal(&b2, retail), 1);
        om_browse_path(&b2, buf2, sizeof buf2); CHECK_STR(buf2, "/Games");
        CHECK_INT(om_browse_reveal(&b2, aog), 1);                                 /* New room's picker (OM_ON_F_PICK) */
        om_browse_path(&b2, buf2, sizeof buf2); CHECK_STR(buf2, "/AetherOnlineGames");
        CHECK_INT(om_browse_reveal(&b2, coup), 1);
        CHECK_INT(om_browse_games(&b2), 12);                                      /* every disc, the buckets' too */
        for (k = 0; k < l2.count; k++) {                    /* only AetherOnlineGames' discs are room-started */
            om_libidx_entry(&l2, k, &e2);
            CHECK_INT(om_browse_in_aether(&b2, (uint16_t)k), !strncmp(e2.path, "AetherOnlineGames/", 18));
        }
        CHECK_INT(om_browse_in_aether(&b2, aog), 1); CHECK_INT(om_browse_in_aether(&b2, retail), 0);
        CHECK_INT(om_browse_in_aether(&b2, patched), 0); CHECK_INT(om_browse_in_aether(&b2, coup), 0);
        CHECK_INT(om_browse_in_aether(&b2, 0xFFFF), 0);
        om_browse_back(&b2);
        om_browse_move(&b2, -20); om_browse_move(&b2, 1 + OM_VR_AZ);
        CHECK_INT(om_browse_selected(&b2)->kind, OM_IT_VROOT); CHECK_INT(om_browse_selected(&b2)->idx, OM_VR_AZ);
        CHECK_INT(om_browse_enter(&b2), 1);                                        /* A-Z, S: all three Bombermen */
        it2 = om_browse_items(&b2, &n2);
        for (k = 0; k < n2 && it2[k].idx != 'S'; k++) ;
        CHECK(k < n2);
        om_browse_move(&b2, (int)k - (int)b2.cur);
        CHECK_INT(om_browse_enter(&b2), 1);
        it2 = om_browse_items(&b2, &n2);
        {
            int hr = 0, hp = 0, ha = 0;
            for (k = 0; k < n2; k++) { hr += it2[k].idx == retail; hp += it2[k].idx == patched; ha += it2[k].idx == aog; }
            CHECK_INT(hr, 1); CHECK_INT(hp, 1); CHECK_INT(ha, 1);
        }
        om_browse_set(&b2, OM_SORT_MULTI, OM_FILTER_ANY, 0);                     /* the Multi-disc list: no folders */
        CHECK_INT(om_browse_open_bucket(&b2, OM_BK_XBAND), 0);
        om_browse_set(&b2, OM_SORT_AZ, OM_FILTER_ANY, 0);
        b2.bucket[OM_BK_XBAND] = 0;                                              /* a card without the XBAND folder */
        CHECK_INT(om_browse_open_bucket(&b2, OM_BK_XBAND), 0);
        CHECK_INT(b2.depth, 0);
        om_browse_refresh(&b2);
        it2 = om_browse_items(&b2, &n2);
        CHECK_INT(n2, 1 + OM_VR_COUNT + 5);                                      /* it is then an ordinary folder */
        CHECK_INT(it2[1 + OM_VR_COUNT + 2].idx, 5);                              /* A-Z: before xband & netlink2 */
        om_browse_init(&b2, &t, &l, &s, &db, &favs, &recent);                     /* the tiny card has no buckets */
        CHECK_INT(b2.bucket[OM_BK_AETHER], 0); CHECK_INT(b2.bucket[OM_BK_XBAND], 0); CHECK_INT(b2.bucket[OM_BK_HOMEBREW], 0);
        CHECK_INT(om_browse_open_bucket(&b2, OM_BK_HOMEBREW), 0);
        CHECK_INT(om_browse_in_aether(&b2, 0), 0);
    }
    {   /* 2026-12-03 a room's Change game (the user's two-Saturn test), onpick.c's fill in the browser's list:
         * AetherOnlineGames' games, any depth; the room's games everyone has first (room[0], the room's own, on top;
         * the others A-Z), then the rest, which A does not take (4); the cursor on the first row; close_fill the root */
        static om_lib_entry entbuf[8], e;
        static uint16_t order[8];
        static om_lib_folder fold[12];
        static char pool[1024];
        static uint8_t out3[4096];
        static om_tree t3;
        static om_libidx l3;
        static om_sortctx s3;
        static om_browse b3;
        static om_plist favs3, recent3;
        uint16_t room[4], n3, bom = 0xFFFF, day = 0xFFFF, ral = 0xFFFF, win = 0xFFFF, dtk = 0xFFFF, vf = 0xFFFF;
        uint32_t outlen, k;
        om_libw w;
        om_lib_entry e3;
        const om_item *it3;
        char buf3[96];
#define MKE(p, f, k) do { memset(&e, 0, sizeof e); e.path = (p); e.folder = (f); e.disc = e.disc_total = 1; e.title = ""; \
                          strcpy(e.key, (k)); e.image_type = 1; CHECK_INT(om_libw_entry(&w, &e), OM_OK); } while (0)
        om_libw_init(&w, entbuf, 8, order, fold, 12, pool, sizeof pool);
        CHECK_INT(om_libw_folder(&w, "", 0xFFFF), 0);
        CHECK_INT(om_libw_folder(&w, "AetherOnlineGames", 0), 1);
        CHECK_INT(om_libw_folder(&w, "AetherOnlineGames/Bomberman", 1), 2);
        CHECK_INT(om_libw_folder(&w, "AetherOnlineGames/Daytona", 1), 3);
        CHECK_INT(om_libw_folder(&w, "AetherOnlineGames/More", 1), 4);
        CHECK_INT(om_libw_folder(&w, "AetherOnlineGames/More/Death Tank", 4), 5);
        CHECK_INT(om_libw_folder(&w, "AetherOnlineGames/Rally", 1), 6);
        CHECK_INT(om_libw_folder(&w, "AetherOnlineGames/Winter Heat", 1), 7);
        CHECK_INT(om_libw_folder(&w, "Games", 0), 8);
        MKE("AetherOnlineGames/Bomberman/Bomberman.cue", 2, "MK-81070");
        MKE("AetherOnlineGames/Daytona/Daytona.cue", 3, "MK-81200");
        MKE("AetherOnlineGames/More/Death Tank/Death Tank.cue", 5, "T-99997G");
        MKE("AetherOnlineGames/Rally/Rally.cue", 6, "MK-81207");
        MKE("AetherOnlineGames/Winter Heat/Winter Heat.cue", 7, "T-99996G");
        MKE("Games/Virtua Fighter.cue", 8, "MK-81005");
#undef MKE
        CHECK_INT(om_libw_finish(&w, 1, 0, 20261203u, out3, sizeof out3, &outlen), OM_OK);
        CHECK_INT(om_libidx_open(&l3, out3, outlen), OM_OK);
        CHECK_INT(om_tree_build(&t3, &l3), OM_OK);
        om_sortctx_build(&s3, &l3, NULL);
        for (k = 0; k < l3.count; k++) {
            om_libidx_entry(&l3, k, &e3);
            if (strstr(e3.path, "/Bomberman.cue")) bom = (uint16_t)k;
            if (strstr(e3.path, "/Daytona.cue")) day = (uint16_t)k;
            if (strstr(e3.path, "/Rally.cue")) ral = (uint16_t)k;
            if (strstr(e3.path, "/Winter Heat.cue")) win = (uint16_t)k;
            if (strstr(e3.path, "/Death Tank.cue")) dtk = (uint16_t)k;
            if (strstr(e3.path, "/Virtua Fighter.cue")) vf = (uint16_t)k;
        }
        CHECK(bom != 0xFFFF && day != 0xFFFF && ral != 0xFFFF && win != 0xFFFF && dtk != 0xFFFF && vf != 0xFFFF);
        om_plist_init(&favs3, OM_FAVS_MAX);
        om_plist_init(&recent3, OM_RECENT_MAX);
        om_browse_init(&b3, &t3, &l3, &s3, NULL, &favs3, &recent3);
        room[0] = ral; room[1] = dtk; room[2] = bom; room[3] = 0xFFFF;     /* the room plays Rally */
        om_onpick_set(room, 4); CHECK_INT(om_browse_open_fill(&b3, om_onpick_fill), 1);
        it3 = om_browse_items(&b3, &n3);
        CHECK_INT(n3, 5);                                                   /* not Virtua Fighter: not an online disc */
        CHECK_INT(it3[0].idx, ral); CHECK_INT(it3[1].idx, bom); CHECK_INT(it3[2].idx, dtk);   /* everyone has them */
        CHECK_INT(it3[3].idx, day); CHECK_INT(it3[4].idx, win);                               /* the rest */
        for (k = 0; k < n3; k++) { CHECK_INT(it3[k].kind, OM_IT_GAME); CHECK_INT(om_browse_off(&b3, (uint16_t)k), k >= 3); }
        CHECK_INT(b3.cur, 0); CHECK_INT(b3.top, 0);                         /* on the room's own game */
        om_browse_path(&b3, buf3, sizeof buf3); CHECK_STR(buf3, "/AetherOnlineGames");
        CHECK_INT(om_browse_enter(&b3), 2); CHECK_INT(om_onpick_find(om_browse_selected(&b3)->idx), 0);
        om_browse_move(&b3, 1);
        CHECK_INT(om_browse_enter(&b3), 2); CHECK_INT(om_onpick_find(om_browse_selected(&b3)->idx), 2);
        om_browse_move(&b3, 2);                                             /* Daytona: not everyone has it */
        CHECK_INT(om_browse_enter(&b3), 4); CHECK_INT(om_onpick_find(om_browse_selected(&b3)->idx), -1);
        CHECK_INT(b3.loc.kind, OM_LOC_FILL); CHECK_INT(b3.cur, 3);          /* A took nothing: still there */
        om_browse_set(&b3, OM_SORT_MULTI, OM_FILTER_ANY, 0);                 /* Y Sort: the list stays */
        CHECK_INT(b3.loc.kind, OM_LOC_FILL); CHECK_INT(om_browse_selected(&b3)->idx, day);
        om_browse_set(&b3, OM_SORT_AZ, OM_FILTER_ANY, 0);
        CHECK_INT(om_browse_close_fill(&b3), 1);
        CHECK_INT(b3.depth, 0); CHECK_INT(b3.loc.kind, OM_LOC_CARD);
        CHECK_INT(om_browse_off(&b3, 4), 0);
        CHECK_INT(om_browse_close_fill(&b3), 0);
        om_browse_move(&b3, OM_VR_AZ); CHECK_INT(om_browse_enter(&b3), 1);   /* A-Z, D: its second game, then B */
        om_browse_move(&b3, 1); CHECK_INT(om_browse_selected(&b3)->idx, 'D'); CHECK_INT(om_browse_enter(&b3), 1);
        om_browse_move(&b3, 1); CHECK_INT(om_browse_back(&b3), 1);
        room[0] = 0xFFFF; room[1] = ral; room[2] = bom;                      /* the room's own game not everyone's */
        om_onpick_set(room, 3); CHECK_INT(om_browse_open_fill(&b3, om_onpick_fill), 1);
        it3 = om_browse_items(&b3, &n3);
        CHECK_INT(n3, 5); CHECK_INT(b3.cur, 0); CHECK_INT(b3.top, 0);       /* the top, not D's last place */
        CHECK_INT(it3[0].idx, bom); CHECK_INT(it3[1].idx, ral);
        CHECK_INT(it3[2].idx, day); CHECK_INT(it3[3].idx, dtk); CHECK_INT(it3[4].idx, win);
        CHECK_INT(om_browse_off(&b3, 1), 0); CHECK_INT(om_browse_off(&b3, 2), 1);
        CHECK_INT(om_browse_reveal(&b3, ral), 1);                            /* New room's picker unchanged */
        om_browse_path(&b3, buf3, sizeof buf3); CHECK_STR(buf3, "/AetherOnlineGames/Rally");
        CHECK_INT(om_browse_off(&b3, 0), 0); CHECK_INT(om_browse_enter(&b3), 2);
        om_onpick_set(room, 0); CHECK_INT(om_browse_open_fill(&b3, om_onpick_fill), 1);   /* nobody's: all listed, none taken */
        it3 = om_browse_items(&b3, &n3);
        CHECK_INT(n3, 5); CHECK_INT(om_browse_off(&b3, 0), 1); CHECK_INT(om_browse_enter(&b3), 4);
        om_browse_init(&b3, &t, &l, &s, &db, &favs, &recent);                  /* no AetherOnlineGames folder */
        CHECK_INT(om_browse_open_fill(&b3, om_onpick_fill), 0);
        CHECK_INT(b3.loc.kind, OM_LOC_CARD);
    }
    return th_done("test_browse");
}
