/* menu/host-tests/test_discpill.c -- 2026-11-29 hardware report (AETHER test card, build 7699725): in Sort > Multi-disc
 * only Policenauts showed its "N discs" pill. The card's root folders, exactly as listed, each a single-game folder with
 * its .cue; disc numbers, totals and sets as the Card Manager's DiscSets gives them from each disc's IP.BIN "CD-n/m"
 * (read from the user's backup card's images: Enemy Zero's "Disc 0" is CD-1/4). Every set row, in the Multi-disc
 * view and the card's root, gets its pill beside its name in the real faces and the real row box, never over it.
 * BSD-3-Clause. */
#include "th.h"
#include "browse.h"
#include "discset.h"
#include "layout.h"
#include "settings.h"
#include "uifont.h"
#include <stddef.h>

static om_lib_entry ent[24];
static uint16_t order[24];
static om_lib_folder fold[2];
static char pool[4096];
static uint8_t buf[16384];
static om_tree t;
static om_sortctx s;
static om_browse b;
static om_libidx l;

static void add(om_libw *w, const char *path, uint8_t disc, uint8_t total, uint16_t set, int alt)
{
    om_lib_entry e;
    memset(&e, 0, sizeof e);
    e.path = path; e.title = ""; e.folder = 0;
    e.disc = disc; e.disc_total = total; e.image_type = 1;
    e.flags = (uint16_t)(set << 4 | (alt ? OM_LIB_ALT : 0));
    CHECK_INT(om_libw_entry(w, &e), OM_OK);
}

static void pill_rows(const char *view, uint32_t want)
{   /* every set row of the list: its name, its disc count, its pill beside it */
    static const struct { const char *name; uint32_t nd; } sets[] = {
        { "Atlantis - The Lost Tales (Europe) (En,De,Es)", 2 }, { "Dungeons & Dragons Collection (Japan)", 2 },
        { "Enemy Zero (USA)", 4 }, { "Panzer Dragoon Saga (USA)", 4 }, { "Policenauts", 3 } };
    uint16_t n, i, opt[OM_DS_OPTS];
    uint32_t k, nd, seen = 0;
    const om_item *it = om_browse_items(&b, &n);
    int bw = om_box_w(OM_B_ROW_TITLE), word = om_uf_width(&om_face_small, "discs");
    for (i = 0; i < n; i++) {
        char name[160], dg[2];
        int f, pill;
        if (it[i].kind != OM_IT_GAME || !om_sort_set_row(&s, it[i].idx)) continue;
        om_sortkey_name(&s, it[i].idx, name, sizeof name);
        for (k = 0; k < 5 && strcmp(name, sets[k].name); k++) ;
        if (k == 5) { printf("%s: unexpected set row \"%s\"\n", view, name); CHECK(0); continue; }
        seen++;
        CHECK_INT(om_discset_opts(&l, it[i].idx, opt, OM_DS_OPTS, &nd) >= 2, 1);
        CHECK_INT(nd, sets[k].nd);
        dg[0] = (char)('0' + nd); dg[1] = 0;
        pill = OM_DS_PILL_W(om_uf_width(&om_face_small, dg), word);
        for (f = 0; f < 2; f++) {                          /* a row, and the selected row (its own face) */
            int w = om_uf_width(f ? &om_face_sel : &om_face_item, name);
            int box = om_ds_name_box(bw, w, pill);
            if (box < 0) printf("%s: \"%s\" (%s %d px) has no \"%u discs\" pill (%d px) in the %d px row\n", view, name,
                                f ? "sel" : "item", w, (unsigned)nd, pill, bw);
            CHECK(box > 0);
            if (box < 0) continue;
            CHECK((w < box ? w : box) + 4 + pill <= bw);  /* the name, whole or cut at its box, clear of the pill */
            CHECK(box >= bw / 2);                          /* most of the row is still the name */
        }
    }
    CHECK_INT(seen, want);
}

int main(void)
{
    om_libw w;
    om_plist favs, recent;
    uint16_t n;
    uint32_t len;

    om_libw_init(&w, ent, 24, order, fold, 2, pool, sizeof pool);
    CHECK_INT(om_libw_folder(&w, "", 0xFFFF), 0);
    add(&w, "Atlantis - The Lost Tales (Europe) (En,De,Es) (Disc 1)/Atlantis - The Lost Tales (Europe) (En,De,Es) (Disc 1).cue", 1, 2, 1, 0);
    add(&w, "Atlantis - The Lost Tales (Europe) (En,De,Es) (Disc 2)/Atlantis - The Lost Tales (Europe) (En,De,Es) (Disc 2).cue", 2, 2, 1, 0);
    add(&w, "Dungeons & Dragons Collection (Japan) (Disc 1) (Tower of Doom)/Dungeons & Dragons Collection (Japan) (Disc 1) (Tower of Doom).cue", 1, 2, 2, 0);
    add(&w, "Dungeons & Dragons Collection (Japan) (Disc 2) (Shadow over Mystara)/Dungeons & Dragons Collection (Japan) (Disc 2) (Shadow over Mystara).cue", 2, 2, 2, 0);
    add(&w, "Dungeons & Dragons Collection - Tower of Doom (v1.0 + Arcade Soundtrack) - T-En/Dungeons & Dragons Collection (Japan) (Disc 1) (Tower of Doom).cue", 1, 2, 0, 0);
    add(&w, "Enemy Zero (USA) (Disc 0)/Enemy Zero (USA) (Disc 0).cue", 1, 4, 3, 0);
    add(&w, "Enemy Zero (USA) (Disc 1)/Enemy Zero (USA) (Disc 1).cue", 2, 4, 3, 0);
    add(&w, "Enemy Zero (USA) (Disc 2)/Enemy Zero (USA) (Disc 2).cue", 3, 4, 3, 0);
    add(&w, "Enemy Zero (USA) (Disc 3)/Enemy Zero (USA) (Disc 3).cue", 4, 4, 3, 0);
    add(&w, "Panzer Dragoon Saga (USA) (Disc 1)/Panzer Dragoon Saga (USA) (Disc 1).cue", 1, 4, 4, 0);
    add(&w, "Panzer Dragoon Saga (USA) (Disc 2)/Panzer Dragoon Saga (USA) (Disc 2).cue", 2, 4, 4, 0);
    add(&w, "Panzer Dragoon Saga (USA) (Disc 3)/Panzer Dragoon Saga (USA) (Disc 3).cue", 3, 4, 4, 0);
    add(&w, "Panzer Dragoon Saga (USA) (Disc 4)/Panzer Dragoon Saga (USA) (Disc 4).cue", 4, 4, 4, 0);
    add(&w, "Policenauts (Disc 1) (English v1.01)/POLICENAUTS_1.cue", 1, 3, 5, 0);
    add(&w, "Policenauts (Disc 1) (English v1.01) (AI Dub by Farkus)/POLICENAUTS_1.cue", 1, 3, 5, 1);
    add(&w, "Policenauts (Disc 2) (English v1.01)/POLICENAUTS_2.cue", 2, 3, 5, 0);
    add(&w, "Policenauts (Disc 3) (English v1.01)/POLICENAUTS_3.cue", 3, 3, 5, 0);
    CHECK_INT(om_libw_finish(&w, 0, 0, 20261129u, buf, sizeof buf, &len), OM_OK);
    CHECK_INT(om_libidx_open(&l, buf, len), OM_OK);
    CHECK_INT(om_tree_build(&t, &l), OM_OK);
    om_sortctx_build(&s, &l, NULL);
    CHECK_INT(om_discset_games(&l), 6);                    /* 5 sets and the T-En folder, its own game */

    om_plist_init(&favs, OM_FAVS_MAX);
    om_plist_init(&recent, OM_RECENT_MAX);
    om_browse_init(&b, &t, &l, &s, NULL, &favs, &recent);
    (void)om_browse_items(&b, &n);
    om_browse_set(&b, OM_SORT_MULTI, OM_FILTER_ANY, 0);    /* Sort > Multi-disc: the five sets */
    CHECK_INT(om_browse_games(&b), 5);
    pill_rows("Multi-disc", 5);
    om_browse_set(&b, OM_SORT_AZ, OM_FILTER_ANY, 0);       /* the card's root: the same five rows */
    pill_rows("root", 5);
    return th_done("test_discpill");
}
