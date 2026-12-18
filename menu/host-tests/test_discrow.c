/* menu/host-tests/test_discrow.c -- 2026-11-27, one row a multi-disc game (src/discset.h, libsort.h set, browse.c):
 * the set's row and its hidden discs in every list, its name (its own folder's, or its lead's with "(Disc 1)" cut), the
 * games count, Favorites / Recently Played naming another disc, the Disc row's choices and the hand-off's cur. */
#include "th.h"
#include "browse.h"
#include "discset.h"
#include "settings.h"
#include <stddef.h>

static om_lib_entry ent[16];
static uint16_t order[16];
static om_lib_folder fold[4];
static char pool[2048];
static uint8_t buf[8192];
static om_tree t;
static om_sortctx s;
static om_browse b;

static void add(om_libw *w, const char *path, uint16_t folder, uint8_t disc, uint16_t set, int alt)
{
    om_lib_entry e;
    memset(&e, 0, sizeof e);
    e.path = path; e.title = ""; e.folder = folder;
    e.disc = disc; e.disc_total = disc ? 2 : 1; e.image_type = 1;
    e.flags = (uint16_t)(set << 4 | (alt ? OM_LIB_ALT : 0));
    CHECK_INT(om_libw_entry(w, &e), OM_OK);
}

static const char *name(uint16_t e)
{
    static char n[64];
    om_sortkey_name(&s, e, n, sizeof n);
    return n;
}

static int has(uint16_t idx)
{
    uint16_t n, i;
    const om_item *it = om_browse_items(&b, &n);
    for (i = 0; i < n; i++)
        if (it[i].kind == OM_IT_GAME && it[i].idx == idx) return 1;
    return 0;
}

int main(void)
{
    om_libw w;
    om_libidx l;
    om_plist favs, recent;
    const om_item *it;
    uint16_t n, opt[OM_DS_OPTS];
    uint32_t len, nd;
    om_handoff h;
    om_launch_opts o;

    CHECK_INT(om_discset_cut("Grandia (Disc 1).cue", 20), 7);
    CHECK_INT(om_discset_cut("Grandia (Japan) (Disc 2) (Rev A)", 32), 15);
    CHECK_INT(om_discset_cut("X - CD1.cue", 11), 1);
    CHECK_INT(om_discset_cut("PHANTASM_2.cue", 14), 14);       /* discsets.py's "_<n>." form: not cut */
    CHECK_INT(om_discset_cut("D (Disc II)", 11), 1);
    CHECK_INT(om_discset_cut("Discworld.cue", 13), 13);          /* "Disc" inside a word: no token */
    CHECK_INT(om_discset_cut("ABCD1.cue", 9), 9);
    CHECK_INT(om_discset_cut("Disc 1", 6), 6);                    /* nothing would be left */

    om_libw_init(&w, ent, 16, order, fold, 4, pool, sizeof pool);
    CHECK_INT(om_libw_folder(&w, "", 0xFFFF), 0);
    CHECK_INT(om_libw_folder(&w, "Panzer", 0), 1);               /* the Card Manager's organize: one folder a set */
    CHECK_INT(om_libw_folder(&w, "Mixed", 0), 2);
    add(&w, "Panzer/Disc 1/a.cue", 1, 1, 1, 0);                  /* 0: set 1's row */
    add(&w, "Panzer/Disc 2/b.cue", 1, 2, 1, 0);                  /* 1 */
    add(&w, "Panzer/Disc 1 (patched)/a.cue", 1, 1, 1, 1);        /* 2: disc 1's alternate */
    add(&w, "Mixed/Grandia (Disc 1).cue", 2, 1, 2, 0);           /* 3: set 2's row, in a folder with other games */
    add(&w, "Mixed/Grandia (Disc 2).cue", 2, 2, 2, 0);           /* 4 */
    add(&w, "Mixed/Other.iso", 2, 0, 0, 0);                      /* 5 */
    add(&w, "Lone.iso", 0, 0, 0, 0);                             /* 6 */
    add(&w, "Mixed/Half (Disc 2).cue", 2, 2, 3, 0);              /* 7: a set of one disc number: no set */
    CHECK_INT(om_libw_finish(&w, 0, 0, 20261127u, buf, sizeof buf, &len), OM_OK);
    CHECK_INT(om_libidx_open(&l, buf, len), OM_OK);
    CHECK_INT(om_tree_build(&t, &l), OM_OK);
    om_sortctx_build(&s, &l, NULL);

    /* the marks, the rows, the names */
    CHECK_INT(om_sort_set(&s, 0), OM_DS_FOLD); CHECK_INT(om_sort_set(&s, 1), OM_DS_HIDE);
    CHECK_INT(om_sort_set(&s, 2), OM_DS_HIDE); CHECK_INT(om_sort_set(&s, 3), OM_DS_ROW);
    CHECK_INT(om_sort_set(&s, 4), OM_DS_HIDE);
    CHECK_INT(om_sort_set(&s, 5), 0); CHECK_INT(om_sort_set(&s, 6), 0); CHECK_INT(om_sort_set(&s, 7), 0);
    CHECK_STR(name(0), "Panzer");                                /* its own folder's name */
    CHECK_STR(name(3), "Grandia");                               /* its lead's, "(Disc 1).cue" cut */
    CHECK_STR(name(7), "Half (Disc 2).cue");                     /* no set: the exact file name */
    CHECK_INT(om_discset_row(&l, 1), 0); CHECK_INT(om_discset_row(&l, 2), 0); CHECK_INT(om_discset_row(&l, 4), 3);
    CHECK_INT(om_discset_row(&l, 7), 7); CHECK_INT(om_discset_row(&l, 6), 6);
    CHECK_INT(om_discset_games(&l), 5);                          /* Panzer, Grandia, Other, Lone, Half */

    /* the Disc row: each number's primary, then its others; the set's disc count */
    CHECK_INT(om_discset_opts(&l, 0, opt, OM_DS_OPTS, &nd), 3); CHECK_INT(nd, 2);
    CHECK_INT(opt[0], 0); CHECK_INT(opt[1], 2); CHECK_INT(opt[2], 1);
    CHECK_INT(om_discset_opts(&l, 4, opt, OM_DS_OPTS, &nd), 2); CHECK_INT(nd, 2);
    CHECK_INT(opt[0], 3); CHECK_INT(opt[1], 4);
    CHECK_INT(om_discset_opts(&l, 7, opt, OM_DS_OPTS, &nd), 0); CHECK_INT(nd, 0);
    CHECK_INT(om_discset_opts(&l, 6, opt, OM_DS_OPTS, &nd), 0);

    /* the hand-off: every disc, cur the one chosen (the alternate takes disc 1's place) */
    memset(&o, 0, sizeof o);
    o.loader = OM_LDR_JHL;
    CHECK_INT(om_handoff_fill2(&h, "/Panzer/Disc 1 (patched)", "a.cue", 1, 0, &o), OM_OK);
    CHECK_INT(om_discset_fill(&h, &l, 2), 2);
    CHECK_INT(h.cur, 1); CHECK_STR(h.dir, "/Panzer"); CHECK_STR(h.image, "Disc 1 (patched)/a.cue");
    CHECK_STR(h.discs, "Disc 1 (patched)/a.cue"); CHECK_STR(h.discs + strlen(h.discs) + 1, "Disc 2/b.cue");
    CHECK_INT(om_handoff_fill2(&h, "/Panzer/Disc 2", "b.cue", 1, 0, &o), OM_OK);
    CHECK_INT(om_discset_fill(&h, &l, 1), 2);
    CHECK_INT(h.cur, 2); CHECK_STR(h.image, "Disc 2/b.cue"); CHECK_STR(h.discs, "Disc 1/a.cue");

    /* the lists: Favorites and Recently Played name other discs */
    om_plist_init(&favs, OM_FAVS_MAX); om_plist_toggle(&favs, 1); om_plist_toggle(&favs, 4); om_plist_toggle(&favs, 0);
    om_plist_init(&recent, OM_RECENT_MAX); om_plist_push_front(&recent, 2); om_plist_push_front(&recent, 4);
    om_browse_init(&b, &t, &l, &s, NULL, &favs, &recent);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 8);                                             /* 5 roots, Mixed/, Panzer (its folder's place), Lone */
    CHECK_INT(it[5].kind, OM_IT_FOLDER); CHECK_INT(it[5].idx, 2);
    CHECK_INT(it[6].kind, OM_IT_GAME); CHECK_INT(it[6].idx, 0);
    CHECK_INT(it[7].kind, OM_IT_GAME); CHECK_INT(it[7].idx, 6);
    CHECK_INT(om_browse_games(&b), 5);
    om_browse_move(&b, 5); CHECK_INT(om_browse_enter(&b), 1);    /* Mixed: Grandia once, by A-Z */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 3); CHECK_INT(it[0].idx, 3); CHECK_INT(it[1].idx, 7); CHECK_INT(it[2].idx, 5);
    om_browse_back(&b);
    CHECK_INT(om_browse_plist_n(&b, &favs), 2);
    CHECK_INT(om_browse_plist_n(&b, &recent), 2);
    b.cur = 0; CHECK_INT(om_browse_enter(&b), 1);                /* Favorites: Grandia, Panzer (A-Z), once each */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 2); CHECK_INT(it[0].idx, 3); CHECK_INT(it[1].idx, 0);
    om_browse_back(&b);
    b.cur = 1; CHECK_INT(om_browse_enter(&b), 1);                /* Recently Played: MRU, as the rows */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 2); CHECK_INT(it[0].idx, 3); CHECK_INT(it[1].idx, 0);
    om_browse_back(&b);
    b.cur = 2; CHECK_INT(om_browse_enter(&b), 1);                /* A-Z: G, H, L, O, P -- no second G or P */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 5);
    b.cur = 0; CHECK_INT(om_browse_enter(&b), 1);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 1); CHECK_INT(it[0].idx, 3);
    /* the cursor on another disc of a set (the start on the last game, a tool's return): its set's row */
    CHECK_INT(om_browse_reveal(&b, 1), 1);
    CHECK_INT(b.depth, 0); CHECK_INT(om_browse_selected(&b)->idx, 0);
    CHECK_INT(om_browse_reveal(&b, 4), 1);
    CHECK_INT(b.depth, 1); CHECK_INT(om_browse_selected(&b)->idx, 3);
    /* Sort > Multi-disc: the sets' rows alone, A-Z, one flat list at the root */
    om_browse_set(&b, OM_SORT_MULTI, OM_FILTER_ANY, 0);
    CHECK_INT(b.depth, 0);
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 2); CHECK_INT(it[0].idx, 3); CHECK_INT(it[1].idx, 0);   /* Grandia, Panzer */
    CHECK_INT(has(6), 0); CHECK_INT(has(7), 0);                /* no single-disc game */
    CHECK_INT(om_browse_games(&b), 2);
    {
        char p[32];
        om_browse_path(&b, p, sizeof p); CHECK_STR(p, "/Multi-disc");
    }
    CHECK_INT(om_browse_enter(&b), 2);                         /* A: the game */
    CHECK_INT(om_browse_back(&b), 0);                          /* nothing above it */
    CHECK_INT(om_browse_reveal(&b, 1), 1); CHECK_INT(b.depth, 0); CHECK_INT(om_browse_selected(&b)->idx, 0);
    CHECK_INT(om_browse_reveal(&b, 6), 0);                     /* a single-disc game: not in it */
    om_browse_set(&b, OM_SORT_AZ, OM_FILTER_ANY, 0);           /* out again: the card's root */
    it = om_browse_items(&b, &n);
    CHECK_INT(n, 8);
    return th_done("test_discrow");
}
