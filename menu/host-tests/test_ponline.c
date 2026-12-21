/* menu/host-tests/test_ponline.c -- the Aether Online popup (menu/pop/ponline.h, user request 2026-12-02): its model
 * (the items in the user's order, Connect the default, missing and empty folders dimmed and refused, already online,
 * the moves), the folders' game counts over a LIBRARY.IDX table and the tree's parents, its layout (every box inside
 * the panel and the body, nothing overlapping, every fixed string fitting where it is drawn, the art a multiple of 8)
 * and its VDP1 share (its slots and the three tiles' art within the popups' range). BSD-3-Clause. */
#include "th.h"
#include "pgeom.h"
#include "ponline.h"

#define K(x) ((uint16_t)(x))
static int ws(const char *s) { return om_uf_width(&om_face_small, s); }

static uint32_t s_bytes;
static int add(void *ctx, int id, int i, int cap, int h)
{
    (void)ctx; (void)id; (void)i;
    s_bytes += om_pd_slot_bytes(cap, h);
    return 0;
}

static void model(void)
{
    static const uint8_t have[3] = { 1, 1, 0 };
    static const uint16_t games[3] = { 12, 0, 7 };
    om_po p;
    char c[16];
    /* the order: the user's (2026-12-02), and the card folders' names exact (OnlineBuckets.cs) */
    CHECK_STR(om_po_name[0], "Aether Online Games");
    CHECK_STR(om_po_name[1], "Classic Online");
    CHECK_STR(om_po_name[2], "Online Homebrew");
    CHECK_STR(om_po_folder[0], "AetherOnlineGames");
    CHECK_STR(om_po_folder[1], "Classic Online");
    CHECK_STR(om_po_folder[2], "Online Homebrew");
    om_po_open(&p, 0, have, games);
    CHECK_INT(p.sel, 0);                                      /* Connect, the default */
    CHECK_STR(om_po_title(&p), "Connect to Aether Online");
    CHECK_STR(om_po_note(&p), "Go online: the Lobby, rooms and invites");
    CHECK(om_po_ready(&p, 0));
    CHECK(!om_po_ready(&p, 1));                               /* empty */
    CHECK(!om_po_ready(&p, 2));                               /* missing: its count is not shown */
    CHECK_INT(p.games[2], 0);
    CHECK(!om_po_ready(&p, 3));
    om_po_count(&p, 0, c);  CHECK_STR(c, "12 games");
    om_po_count(&p, 1, c);  CHECK_STR(c, "No games yet");
    om_po_count(&p, 2, c);  CHECK_STR(c, "No games yet");
    /* A on Connect: connect, and close */
    CHECK_INT(om_po_key(&p, K(OM_PO_K_A)), OM_PO_CONNECT | OM_PO_CLOSE);
    /* B closes, nothing chosen */
    CHECK_INT(om_po_key(&p, K(OM_PO_K_B)), OM_PO_CLOSE);
    /* Left/Right on Connect do nothing; Up stays */
    CHECK_INT(om_po_key(&p, K(OM_PO_K_R)), 0);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_U)), 0);
    CHECK_INT(p.sel, 0);
    /* Down: the first tile (Aether Online Games); A opens it */
    CHECK_INT(om_po_key(&p, K(OM_PO_K_D)), OM_PO_MOVED);
    CHECK_INT(p.sel, 1);
    CHECK_STR(om_po_note(&p), "Made for Aether Online: start them from a room");
    CHECK_INT(om_po_key(&p, K(OM_PO_K_A)), OM_PO_OPEN | OM_PO_CLOSE);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_D)), 0);               /* the tiles are the last row */
    /* Right: the empty one -- dimmed, A refused, the note says why */
    CHECK_INT(om_po_key(&p, K(OM_PO_K_R)), OM_PO_MOVED);
    CHECK_INT(p.sel, 2);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_A)), OM_PO_DENIED);
    CHECK_STR(om_po_note(&p), "No games yet. Add some with the Card Manager");
    /* Right: the missing one, the same; a fresh Right wraps, a held one stops at the end */
    CHECK_INT(om_po_key(&p, K(OM_PO_K_R)), OM_PO_MOVED);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_A)), OM_PO_DENIED);
    CHECK_STR(om_po_note(&p), OM_PO_EMPTY_NOTE);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_R | OM_PO_K_REP)), 0);
    CHECK_INT(p.sel, 3);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_R)), OM_PO_MOVED);
    CHECK_INT(p.sel, 1);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_L | OM_PO_K_REP)), 0);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_L)), OM_PO_MOVED);
    CHECK_INT(p.sel, 3);
    /* Up: Connect; Down returns to the tile last on */
    CHECK_INT(om_po_key(&p, K(OM_PO_K_U)), OM_PO_MOVED);
    CHECK_INT(p.sel, 0);
    CHECK_INT(om_po_key(&p, K(OM_PO_K_D)), OM_PO_MOVED);
    CHECK_INT(p.sel, 3);
    /* B on a tile closes too */
    CHECK_INT(om_po_key(&p, K(OM_PO_K_B)), OM_PO_CLOSE);
    /* already online: the first item opens the Online screens */
    om_po_open(&p, 1, have, games);
    CHECK_INT(p.sel, 0);
    CHECK_STR(om_po_title(&p), "Open Aether Online");
    CHECK_STR(om_po_note(&p), "You are online: back to the Lobby and your rooms");
    CHECK_INT(om_po_key(&p, K(OM_PO_K_A)), OM_PO_CONNECT | OM_PO_CLOSE);
    /* one game */
    {
        static const uint8_t h1[3] = { 1, 1, 1 };
        static const uint16_t g1[3] = { 1, 2, 65535 };
        om_po_open(&p, 0, h1, g1);
        om_po_count(&p, 0, c);  CHECK_STR(c, "1 game");
        om_po_count(&p, 2, c);  CHECK_STR(c, "65535 games");
    }
}

/* LIBRARY.IDX rows: disc at +0x10, the entry's folder (big-endian) at +0x18 */
static void row(uint8_t *t, uint32_t i, uint8_t disc, uint16_t folder)
{
    memset(t + 32u * i, 0, 32);
    t[32u * i + 0x10] = disc;
    t[32u * i + 0x18] = (uint8_t)(folder >> 8);
    t[32u * i + 0x19] = (uint8_t)folder;
}

static void counts(void)
{
    /* folders: 0 root, 1 AetherOnlineGames, 2 Classic Online, 3 its Japan, 4 its USA, 5 Racing, 6 Online Homebrew,
     * 300 a deep one under USA (big-endian folder numbers above 255) */
    static uint16_t parent[301];
    static uint8_t t[32 * 12];
    parent[1] = 0; parent[2] = 0; parent[3] = 2; parent[4] = 2; parent[5] = 0; parent[6] = 0; parent[300] = 4;
    row(t, 0, 0, 1);                                          /* Aether: a single disc */
    row(t, 1, 1, 1);                                          /* Aether: a set's disc 1 ... */
    row(t, 2, 2, 1);                                          /* ... and its disc 2, not counted again */
    row(t, 3, 0, 3);                                          /* Classic Online/Japan */
    row(t, 4, 0, 4);                                          /* Classic Online/USA */
    row(t, 5, 0, 300);                                        /* Classic Online/USA/deep */
    row(t, 6, 0, 2);                                          /* Classic Online's own root */
    row(t, 7, 0, 5);                                          /* Racing: none of them */
    row(t, 8, 0, 0);                                          /* the card root */
    row(t, 9, 0, 999);                                        /* a folder past the tree: ignored */
    CHECK_INT(om_po_games(t, 10, parent, 301, 1), 2);
    CHECK_INT(om_po_games(t, 10, parent, 301, 2), 4);
    CHECK_INT(om_po_games(t, 10, parent, 301, 4), 2);
    CHECK_INT(om_po_games(t, 10, parent, 301, 6), 0);         /* empty */
    CHECK_INT(om_po_games(t, 10, parent, 301, 0), 0);         /* missing (bucket 0) */
    {   /* a parent cycle (a corrupt tree) ends */
        static uint16_t loop[4] = { 0, 2, 1, 0 };
        row(t, 10, 0, 1);
        CHECK_INT(om_po_games(t + 32 * 10, 1, loop, 4, 3), 0);
    }
}

static void layout(void)
{
    const om_pbox *pn = &om_pd_box[PB_PANEL], *hd = &om_pd_box[PB_HDR], *ft = &om_pd_box[PB_FOOT];
    static const char *const notes[] = { "Go online: the Lobby, rooms and invites",
                                         "You are online: back to the Lobby and your rooms",
                                         "Made for Aether Online: start them from a room",
                                         "Classic NetLink discs, Japan and USA", "NetLink homebrew, ready to play",
                                         OM_PO_EMPTY_NOTE };
    int t, i, hs = om_uf_height(&om_face_small), ht = om_uf_height(&om_face_title);
    /* the header: inside PB_HDR, the logo, the mark and the pill apart */
    CHECK(OM_PO_HDR_Y1 > hd->y0 && OM_PO_HDR_Y1 < OM_PO_GO_Y0 - 2);
    CHECK(OM_PO_LOGO_X >= hd->x0 + 4 && OM_PO_LOGO_Y >= hd->y0 + 2 && OM_PO_LOGO_Y + 15 - 1 <= OM_PO_HDR_Y1 - 2);
    CHECK(OM_PO_LOGO_X + 24 + 4 <= OM_PO_MARK_X);                 /* OM_FOOTLOGO_W x OM_FOOTLOGO_H */
    {   /* the logo centred on the lockup's two lines */
        int mid2 = OM_PO_MARK_Y0 + OM_PO_MARK_Y1 + om_icon_wordmark_online.h, lmid2 = 2 * OM_PO_LOGO_Y + 15;
        CHECK(lmid2 - mid2 <= 2 && mid2 - lmid2 <= 2);
    }
    CHECK(OM_PO_MARK_Y0 >= hd->y0 + 2 && OM_PO_MARK_Y1 + om_icon_wordmark_online.h - 1 <= OM_PO_HDR_Y1 - 2);
    CHECK(OM_PO_MARK_Y0 + om_icon_wordmark_s.h <= OM_PO_MARK_Y1);
    {
        int pw = 6 + 5 + 4 + (ws("OFFLINE") > ws("ONLINE") ? ws("OFFLINE") : ws("ONLINE")) + 6;   /* pdraw.c pill */
        int mark_x1 = OM_PO_MARK_X + (om_icon_wordmark_s.w > om_icon_wordmark_online.w ? om_icon_wordmark_s.w
                                                                                       : om_icon_wordmark_online.w);
        CHECK(OM_PO_PILL_X1 - pw + 1 > mark_x1 + 8);
        CHECK(OM_PO_PILL_X1 <= hd->x1 - 4);
        CHECK(OM_PO_PILL_Y1 - OM_PO_PILL_Y0 + 1 >= hs - 2);
        CHECK(ws("OFFLINE") <= 40 && ws("ONLINE") <= 40);     /* the pill's slot */
    }
    /* the body: inside the panel, between the header and the footer's rule */
    CHECK(OM_PO_X0 > pn->x0 + 4 && OM_PO_X1 < pn->x1 - 4);
    CHECK(om_po_tile_x0(OM_PO_NT - 1u) + OM_PO_TILE_W - 1 == OM_PO_X1);     /* the tiles fill the body's width */
    CHECK(OM_PO_GO_Y0 > OM_PO_HDR_Y1 + 2 && OM_PO_GO_Y1 + 4 <= OM_PO_TILE_Y0);
    CHECK(OM_PO_NOTE_BASE + om_face_small.desc <= ft->y0 - 2);              /* above the footer's rule */
    CHECK(OM_PO_NOTE_BASE - om_face_small.asc > OM_PO_TILE_Y1);
    /* the connect item: the emblem and the line in its height, the longest line in its slot and its room */
    CHECK(OM_PO_GO_Y1 - OM_PO_GO_Y0 + 1 >= OM_PO_ORB + 2);
    CHECK(OM_PO_GO_Y1 - OM_PO_GO_Y0 + 1 >= ht + 6);
    CHECK(OM_PO_X0 + 4 + OM_PO_ORB + 4 <= OM_PO_GO_TX);
    CHECK(OM_FOOTLOGO_W <= OM_PO_ORB - 2 && OM_FOOTLOGO_H <= OM_PO_ORB - 2);   /* the mark inside its tile */
    CHECK(om_uf_width(&om_face_title, "Connect to Aether Online") <= 160);
    CHECK(om_uf_width(&om_face_title, "Connect to Aether Online") <= OM_PO_X1 - 20 - OM_PO_GO_TX);   /* the arrow */
    CHECK(om_uf_width(&om_face_title, "Open Aether Online") <= 160);
    /* a tile: its art, its name and its count stacked inside it; the art a multiple of 8 (HWF-06) */
    CHECK(OM_PO_ART % 8 == 0 && OM_PO_ART <= OM_PO_TILE_W - 8);
    CHECK(OM_PO_TILE_Y0 + OM_PO_ART_DY + OM_PO_ART <= OM_PO_NAME_BASE - om_face_small.asc);
    CHECK(OM_PO_NAME_BASE + om_face_small.desc <= OM_PO_COUNT_BASE - om_face_small.asc);
    CHECK(OM_PO_COUNT_BASE + om_face_small.desc <= OM_PO_TILE_Y1 - 1);
    for (t = 0; t < (int)OM_PO_NT; t++) {
        CHECK(ws(om_po_name[t]) <= 96);                       /* its slot: whole, for its marquee */
        if (t + 1 < (int)OM_PO_NT) CHECK(om_po_tile_x0((uint32_t)t) + OM_PO_TILE_W + 4 <= om_po_tile_x0((uint32_t)t + 1));
    }
    CHECK(ws("No games yet") <= 64 && ws("No games yet") <= OM_PO_TILE_W - 8);
    CHECK(ws("65535 games") <= 64 && ws("65535 games") <= OM_PO_TILE_W - 8);
    /* the note line: every note in its slot and on one line of the body */
    for (i = 0; i < (int)(sizeof notes / sizeof notes[0]); i++) {
        if (ws(notes[i]) > OM_PO_X1 - OM_PO_X0 + 1 || ws(notes[i]) > 224) printf("note too wide: %s\n", notes[i]);
        CHECK(ws(notes[i]) <= 224 && ws(notes[i]) <= OM_PO_X1 - OM_PO_X0 + 1);
    }
    CHECK(om_pd_footer_w(&om_pd_footers[PF_ONLINE]) <= ft->x1 - ft->x0 + 1);
    CHECK(ws("Choose") <= 40 && ws("Back") <= 40);
}

static void pool(void)
{
    uint32_t art = 3u * ((OM_PO_ART_BYTES + 31u) & ~31u);   /* RGB555: no LUT */
    s_bytes = 0;
    CHECK_INT(om_pd_slots_online(add, 0), 0);
    printf("Aether Online popup: slots %u B + art %u B of %u B (%d B spare)\n", s_bytes, art, (unsigned)OM_PD_POOL_BYTES,
           (int)OM_PD_POOL_BYTES - (int)(s_bytes + art));
    CHECK(s_bytes + art <= OM_PD_POOL_BYTES);
}

int main(void)
{
    model();
    counts();
    layout();
    pool();
    return th_done("test_ponline");
}
