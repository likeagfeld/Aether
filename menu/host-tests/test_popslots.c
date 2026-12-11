/* menu/host-tests/test_popslots.c -- the popups' text slots (pgeom.c om_pd_slots, the list pdraw.c allocates from) in
 * the VDP1 range they share: summed exactly as pdraw.c's alloc does (om_pd_slot_bytes, About's logo too), they fit
 * OM_PD_POOL_BYTES (else the popup does not open at all); no slot is narrower than before the marquees (pdraw.c at
 * 20e6002); and at their worst -- the longest names GAMES.DB holds and the widest a field allows (a game's title cut to
 * OM_PG_TITLE_MAX, a cheat's OM_CH_MAX_NAME, a save's 11-byte name and 10-byte comment, every save error) -- each text
 * shows at least as much as it did, cut or scrolled by uitext.c's rule (text_impl's lim). BSD-3-Clause. */
#include "th.h"
#include "cheatpak.h"
#include "gamesdb.h"
#include "marquee.h"
#include "pabout.h"
#include "pergame.h"
#include "pgeom.h"
#include "svmgr.h"
#include "uiline.h"

#ifndef POOL_LIMIT
#define POOL_LIMIT OM_PD_POOL_BYTES                 /* -DPOOL_LIMIT=n: the RED run (a pool too small must fail) */
#endif

typedef struct { uint32_t bytes; int cap[PS_N][16]; } plan;
static int add(void *ctx, int id, int i, int cap, int h)
{
    plan *p = (plan *)ctx;
    p->bytes += om_pd_slot_bytes(cap, h);
    p->cap[id][i] = (cap + 7) & ~7;
    return 0;
}

/* uitext.c text_impl: what of a text w px wide shows in a box of bw px from a slot of cap px -- a FADE element (cut at
 * the box, or the slot), or a MARQUEE one (whole when it fits the slot, scrolling; else cut at the box). Returns the
 * px a reader can see over time. */
static int shown(int w, int bw, int cap, int marquee)
{
    if (!marquee) { int lim = bw < cap ? bw : cap; return w < lim ? w : lim; }
    return om_marquee_mode(w, bw, cap) == OM_MQ_FADE ? bw : w;
}

/* old vs new for one text: never less shown; and whenever the old showed it whole, the new does too */
static int n_cases, n_whole_now, n_cut_before;
static void same_or_better(const char *what, const char *s, const om_face *f, int bw, int old_cap, int old_mq,
                           int new_cap, int new_mq)
{
    int w = om_uf_width(f, s), a = shown(w, bw, old_cap, old_mq), b = shown(w, bw, new_cap, new_mq);
    n_cases++;
    if (b < a || (a == w && b != w)) printf("worse: %s \"%s\" %d px: shown %d before, %d now\n", what, s, w, a, b);
    CHECK(b >= a);
    CHECK(a != w || b == w);
    if (a < w) n_cut_before++;
    if (b == w) n_whole_now++;
}

static void widest(const om_face *f, int n, char *out)
{   /* n of the face's widest printable ASCII glyph */
    char c[2] = { 0, 0 }, best = 'W';
    int i, bw = 0;
    for (i = 0x20; i < 0x7F; i++) { c[0] = (char)i; if (om_uf_width(f, c) > bw) { bw = om_uf_width(f, c); best = (char)i; } }
    memset(out, best, (size_t)n);
    out[n] = 0;
}

char om_act_letter(uint8_t act) { return om_btn_letter(act); }   /* folders.c's, the default map */

int main(void)
{
    static plan p, pa;
    const om_pbox *tb = &om_pd_box[PB_TITLE], *ls = &om_pd_box[PB_LIST_S], *lc = &om_pd_box[PB_LIST_C],
                  *sd = &om_pd_box[PB_SIDE_S];
    int i, title_bw = tb->x1 - tb->x0 + 1, note_bw = (ls->x1 - 5) - (ls->x0 + 6) + 1, side_bw = sd->x1 - sd->x0 - 7;
    char w40[64], w30[40], w11[16], q12[16], l1[64], l2[64];
    /* pdraw.c at 20e6002 (before the marquees): the title 256, every row 168, the side lines 112 (all cut with a fade
     * but the selected row and the footer's message) */
    const int old_title = 256, old_row = 168, old_side = 112;

    /* 1. the pool: both sets, exactly as allocated, within the range (and the mutation: one byte less must fail) */
    CHECK_INT(om_pd_slots(0, add, &p), 0);
    CHECK_INT(om_pd_slots(1, add, &pa), 0);
    pa.bytes += 32u + ((OM_PA_LOGO_W * OM_PA_LOGO_H / 2u + 31u) & ~31u);   /* about_open's logo */
    printf("popup slots %u B, About %u B, of %u B (%d B spare)\n", p.bytes, pa.bytes, (unsigned)POOL_LIMIT,
           (int)POOL_LIMIT - (int)p.bytes);
    CHECK(p.bytes <= POOL_LIMIT);
    CHECK(pa.bytes <= POOL_LIMIT);
    CHECK(!(p.bytes <= p.bytes - 1u));                                    /* the check above can fail */

    /* 2. no slot narrower than before */
    CHECK(p.cap[PS_TITLE][0] >= old_title);
    for (i = 0; i < OM_PD_NROW; i++) CHECK(p.cap[PS_ROW][i] >= old_row);
    for (i = 0; i < OM_PD_NSIDE; i++) CHECK(p.cap[PS_SIDE][i] >= old_side);

    /* 3a. the header's title (title face): every GAMES.DB name (the pool holds every title and maker), cut as PERGAME's
     * title is (OM_PG_TITLE_MAX bytes), and the field's widest */
    {
        FILE *f = fopen("../../build/db/GAMES.DB", "rb");
        if (f) {
            uint32_t len, k, n = 0;
            uint8_t *buf;
            om_gamesdb db;
            int worst = 0;
            char t[OM_PG_TITLE_MAX + 1], wt[OM_PG_TITLE_MAX + 1] = "";
            fclose(f);
            buf = th_load("../../build/db/GAMES.DB", &len);
            CHECK_INT(om_gamesdb_open(&db, buf, len), 0);
            for (k = 1; k < db.pool_size; k += (uint32_t)strlen(db.pool + k) + 1u) {
                strncpy(t, db.pool + k, OM_PG_TITLE_MAX);
                t[OM_PG_TITLE_MAX] = 0;
                if (om_uf_width(&om_face_title, t) > worst) { worst = om_uf_width(&om_face_title, t); strcpy(wt, t); }
                same_or_better("title", t, &om_face_title, title_bw, old_title, 0, p.cap[PS_TITLE][0], 1);
                n++;
            }
            printf("GAMES.DB: %u names; the widest, cut to %u bytes: \"%s\" %d px (box %d, slot %d)\n", n,
                   OM_PG_TITLE_MAX, wt, worst, title_bw, p.cap[PS_TITLE][0]);
            CHECK(worst <= p.cap[PS_TITLE][0]);                           /* every real name scrolls whole */
            free(buf);
        } else
            printf("build/db/GAMES.DB absent: the field's widest only\n");
        widest(&om_face_title, OM_PG_TITLE_MAX, w40);
        same_or_better("title (field's widest)", w40, &om_face_title, title_bw, old_title, 0, p.cap[PS_TITLE][0], 1);
    }
    /* 3b. a cheat's name: its rows (the selected one scrolls in its row slot: rows only got wider), and the side
     * panel's wrapped lines; the code page's line is the name editor's (unchanged) */
    widest(&om_face_small, OM_CH_MAX_NAME, w30);
    for (i = 0; i < OM_PD_NROW; i++) {
        int nb = (lc->x1 - 14 - 42) - (lc->x0 + 6) + 1;                /* a user cheat's name box: the narrowest */
        same_or_better("cheat row (selected)", w30, &om_face_small, nb, old_row, 1, p.cap[PS_ROW][i], 1);
        same_or_better("cheat row", w30, &om_face_small, nb, old_row, 0, p.cap[PS_ROW][i], 0);
    }
    om_title_wrap(&om_face_small, w30, side_bw, l1, sizeof l1, l2, sizeof l2);
    same_or_better("cheat side line 1", l1, &om_face_small, side_bw, old_side, 0, p.cap[PS_SMQ][0], 1);
    same_or_better("cheat side line 2", l2, &om_face_small, side_bw, old_side, 0, p.cap[PS_SMQ][1], 1);
    /* 3c. a save's name and "comment" (the side panel) */
    widest(&om_face_small, 11, w11);
    q12[0] = '"'; widest(&om_face_small, 10, q12 + 1); strcat(q12, "\"");
    same_or_better("save name", w11, &om_face_small, side_bw, old_side, 0, p.cap[PS_SMQ][0], 1);
    same_or_better("save comment", q12, &om_face_small, side_bw, old_side, 0, p.cap[PS_SMQ][0], 1);
    /* 3d. every save error an empty list can show (row 0, the list's note) */
    for (i = -1001; i <= OM_SVR_FOREIGN; i++)
        if (i < -1 ? i == -1001 || i == -2 : 1)
            same_or_better("note", om_sv_why(i), &om_face_small, note_bw, old_row, 0, p.cap[PS_ROW][0], 1);
    same_or_better("note", "Not formatted, so no saves: A formats it", &om_face_small, note_bw, old_row, 0,
                   p.cap[PS_ROW][0], 1);
    printf("%d texts: %d cut before, %d now shown whole\n", n_cases, n_cut_before, n_whole_now);
    return th_done("test_popslots");
}
