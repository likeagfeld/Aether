/* menu/host-tests/test_onmygames.c -- Aether Online's link: the card's games: ONLINE.IDX read line by line,
 * MY_GAMES, and the helper's list on a menu without a drive. BSD-3-Clause. */
#include "fake_onnet.h"

/* --- /aether/ONLINE.IDX streamed (om_idx_scan, om_idx_at): no cap on its lines, folders or titles ------------- */
static char s_file[16384];
static uint32_t s_fsize, s_read_bytes;
static int s_reads, s_misaligned;
static int f_rd(uint32_t off, void *dst, uint32_t len)
{   /* the Satiator's reads: om_sd_read_seq's 4-aligned buffer, never past the end */
    if ((uintptr_t)dst & 3u) s_misaligned++;
    if (off + len > s_fsize || !len) return -1;
    memcpy(dst, s_file + off, len);
    s_reads++;
    s_read_bytes += len;
    return 0;
}
#define IDX_N 40
static char s_dir[IDX_N][260], s_title[IDX_N][40];
static void idx_file(void)
{   /* 40 discs: folders up to 230 bytes, 32-byte titles, and between them lines that are no disc (no id, no seats, no
     * tab, a line longer than any card path) */
    int i, k;
    char *o = s_file;
    for (i = 0; i < IDX_N; i++) {
        int dl = 10 + (i * 37) % 221;
        strcpy(s_dir[i], "AetherOnlineGames/");
        for (k = (int)strlen(s_dir[i]); k < dl; k++) s_dir[i][k] = (char)('a' + (i + k) % 26);
        s_dir[i][dl] = '/'; s_dir[i][dl + 1] = 0;
        sprintf(s_title[i], "GAME %02d %s", i, i % 3 ? "WITH A LONG TITLE HERE.." : "X");
        if (i % 3) s_title[i][32] = 0;
        o += sprintf(o, "%08X %d 2 %d %s\t%s", 0x10000u + (unsigned)i, i == 7 ? 10 : 2, i == 7 ? 2 : 1, s_dir[i],
                     s_title[i]);
        if (i % 4 == 1) o += sprintf(o, "\tGame %02d shown", i);     /* the display name, a third column */
        if (i % 5 == 1 || i % 5 == 3)                              /* a fourth: the room's loader (an empty display) */
            o += sprintf(o, "%s%s", i % 4 == 1 ? "\t" : "\t\t", i % 5 == 1 ? "CWX" : "JHL");
        if (i % 4 == 2) o += sprintf(o, "\r");                       /* a CR before the newline: not in the title */
        *o++ = '\n';
        if (i == 5) o += sprintf(o, "00000000 2 2 1 AetherOnlineGames/NOID/\tNO ID\n");
        if (i == 9) o += sprintf(o, "0000ABCD 0 2 1 AetherOnlineGames/NOSEATS/\tNO SEATS\n");
        if (i == 11) o += sprintf(o, "0000ABCE 2 2 1 AetherOnlineGames/NOTAB/ NO TAB\n");
        if (i == 20) {                                             /* 600 bytes: skipped whole, the next line read */
            o += sprintf(o, "0000ABCF 2 2 1 ");
            for (k = 0; k < 600; k++) *o++ = 'L';
            o += sprintf(o, "/\tTOO LONG\n");
        }
    }
    s_fsize = (uint32_t)(o - s_file);
}
static int s_seen[IDX_N], s_nseen, s_bad_line;
static int each_line(const om_idx_line *l, void *ctx)
{
    int i = (int)(l->id - 0x10000u);
    (void)ctx;
    char d[24];
    sprintf(d, "Game %02d shown", i);
    if (i < 0 || i >= IDX_N || l->k != s_nseen || strcmp(l->dir, s_dir[i]) || strcmp(l->title, s_title[i])) s_bad_line++;
    else if (strcmp(l->display, i % 4 == 1 ? d : s_title[i])) s_bad_line++;   /* the third column, else the title */
    else if (l->cwx != (i % 5 == 1)) s_bad_line++;                 /* CWX only when it says so */
    else s_seen[i]++;
    if (i == 7 && (l->g.seats != 10 || l->g.min_players != 2 || l->g.per_saturn != 2)) s_bad_line++;
    if (i == 8 && (l->g.seats != 2 || l->g.min_players != 2 || l->g.per_saturn != 1)) s_bad_line++;
    s_nseen++;
    return 0;
}
static int stop_at_3(const om_idx_line *l, void *ctx) { *(uint32_t *)ctx = l->next; return l->k == 3; }

static void idx_stream(void)
{
    int i, bad = 0;
    om_idx_cur c;
    uint32_t id, next = 0;
    idx_file();
    CHECK(s_fsize > 6000u);                                        /* far past the old 319 bytes */
    s_nseen = s_bad_line = 0; memset(s_seen, 0, sizeof s_seen);
    CHECK_INT(om_idx_scan(f_rd, s_fsize, 0, 0, each_line, 0), 0);
    CHECK_INT(s_nseen, IDX_N); CHECK_INT(s_bad_line, 0);          /* every disc, whole; nothing else */
    for (i = 0; i < IDX_N; i++) bad += s_seen[i] != 1;
    CHECK_INT(bad, 0);
    CHECK_INT(s_misaligned, 0);
    CHECK_INT(om_idx_scan(f_rd, s_fsize, 0, 0, stop_at_3, &next), 0);   /* stopped at line 3, then on from there */
    s_nseen = 4; s_bad_line = 0; memset(s_seen, 0, sizeof s_seen);
    CHECK_INT(om_idx_scan(f_rd, s_fsize, next, 4, each_line, 0), 0);
    CHECK_INT(s_nseen, IDX_N); CHECK_INT(s_bad_line, 0); CHECK_INT(s_seen[3], 0); CHECK_INT(s_seen[4], 1);
    CHECK_INT(om_idx_scan(f_rd, s_fsize + 1u, 0, 0, each_line, 0) < 0, 1);   /* a read that fails: an error */
    /* by index, as sbc_my_games asks (the same index again after a full body): once through the file, not once a game */
    om_idx_cur_init(&c, f_rd, s_fsize);
    s_read_bytes = 0; bad = 0;
    for (i = 0; i < IDX_N; i++) {
        const char *t = om_idx_at(&c, i, &id);
        bad += id != 0x10000u + (uint32_t)i || strcmp(t, s_title[i]);
        t = om_idx_at(&c, i, &id);
        bad += id != 0x10000u + (uint32_t)i || strcmp(t, s_title[i]);
    }
    CHECK_INT(bad, 0);
    CHECK(s_read_bytes <= 2u * s_fsize);
    CHECK_INT((int)strlen(om_idx_at(&c, 2, &id)), (int)strlen(s_title[2]));   /* back: from the start again */
    CHECK_INT(id, 0x10002u);
    CHECK_STR(om_idx_at(&c, IDX_N, &id), ""); CHECK_INT(id, 0);   /* past the last */
}

/* MY_GAMES after HELLO: every game the card has (the protocol's count is a byte: 255 at most), its bodies in order */
static om_idx_cur s_mgc;
static const char *mg_at(int i, uint32_t *id) { return om_idx_at(&s_mgc, i, id); }
static void my_games(void)
{
    int i, bad = 0;
    idx_file();
    om_idx_cur_init(&s_mgc, f_rd, s_fsize);
    reset("WARY");
    s_mg_total = s_mg_n = s_mg_bad = 0;
    om_glue_set_my_games(&g, IDX_N, mg_at);
    go_online();
    CHECK_INT(g.stage, OM_GS_ONLINE);
    CHECK_INT(s_mg_total, IDX_N); CHECK_INT(s_mg_n, IDX_N); CHECK_INT(s_mg_bad, 0);
    CHECK_INT(s_cnt[SB_T_MY_GAMES] > 1, 1);
    for (int k = 0; k < 3; k++) {                                  /* a card with no online games: said too, in one */
        reset("ANNA");                                             /* empty list -- not to a MiSTer's helper */
        s_mg_total = -1; s_mg_n = s_mg_bad = 0;
        om_glue_set_my_games(&g, 0, k == 1 ? 0 : mg_at);           /* 1: no list to send at all */
        if (k == 2) s_caps |= SB_CAP_LAUNCH;
        go_online();
        CHECK_INT(s_cnt[SB_T_MY_GAMES], k == 0); CHECK_INT(s_mg_total, k == 0 ? 0 : -1); CHECK_INT(s_mg_n + s_mg_bad, 0);
        CHECK_INT(g.stage, OM_GS_ONLINE);
    }
    for (i = 0; i < IDX_N; i++) bad += s_mg_id[i] != 0x10000u + (uint32_t)i || strncmp(s_mg_title[i], s_title[i], 24);
    CHECK_INT(bad, 0);
    reset("ANNA");                                                 /* a card with games: to a helper with its own folder too */
    s_caps |= SB_CAP_LAUNCH;
    om_glue_set_my_games(&g, IDX_N, mg_at);
    go_online();
    CHECK_INT(s_mg_total, IDX_N); CHECK_INT(s_mg_n, IDX_N); CHECK_INT(s_mg_bad, 0);
    om_glue_set_my_games(&g, 0, 0);
}

/* the card did not answer for its games: said as that, never as an empty list; the real one goes out once it is read */
static int s_mg_stop;                                              /* from this game on, nothing is read */
static const char *mg_stops(int i, uint32_t *id)
{
    if (i < s_mg_stop) return mg_at(i, id);
    *id = 0;
    return "";
}
static void my_games_unread(void)
{
    int k, n;
    idx_file();
    om_idx_cur_init(&s_mgc, f_rd, s_fsize);
    for (k = 0; k < 2; k++) {                                      /* not read at all; read as far as game 20 */
        reset("ANNA");
        s_mg_stop = k ? 20 : 0;
        om_glue_set_my_games(&g, k ? IDX_N : 0, mg_stops);
        if (!k) g.my_games_unread = 1;
        go_online();
        frames(300);
        CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(s_mg_unread, 1); CHECK_INT(s_mg_bad, 0);   /* once */
        CHECK(k ? s_mg_n < 20 && s_mg_total == IDX_N : s_mg_total == -1);   /* never a whole list, nor an empty one */
        g.my_games_unread = 1;                                           /* (as onnet.c's my_at) */
        s_mg_stop = IDX_N;
        n = s_polls;
        om_glue_my_games_read(&g, IDX_N);
        frames(200);
        CHECK_INT(s_mg_n, IDX_N); CHECK_INT(s_mg_total, IDX_N); CHECK_INT(s_mg_unread, 1); CHECK(s_polls > n);
        n = s_cnt[SB_T_MY_GAMES];
        om_glue_my_games_read(&g, IDX_N);                          /* read again later: the helper has it */
        frames(400);
        CHECK_INT(s_cnt[SB_T_MY_GAMES], n);
    }
    reset("ANNA");                                                 /* a helper with its own folder: not told */
    s_caps |= SB_CAP_LAUNCH;
    om_glue_set_my_games(&g, 0, mg_at);
    g.my_games_unread = 1;
    go_online();
    frames(200);
    CHECK_INT(s_cnt[SB_T_MY_GAMES], 0); CHECK_INT(g.my_games_tries, 0);
    reset("ANNA");                                                 /* nor when the list stops part-way */
    s_caps |= SB_CAP_LAUNCH;
    s_mg_stop = 20;
    om_glue_set_my_games(&g, IDX_N, mg_stops);
    go_online();
    frames(200);
    CHECK_INT(s_mg_unread, 0); CHECK(s_mg_n < 20);
    sbc_error = SB_E_PENDING;                                      /* an entry not read is not a page lost */
    s_mg_stop = 0;
    CHECK(!sbc_my_games(1, IDX_N, mg_stops)); CHECK_INT(sbc_error, SB_E_NONE);
    reset("ANNA");                                                 /* never while a POLL is unanswered (it would be */
    om_glue_set_my_games(&g, 0, mg_at);                            /* forgotten), nor on a line that answers none */
    go_online();
    frames(100);
    CHECK_INT(g.due, 0);
    s_silent = 1;
    g.my_games_unread = 1;
    om_glue_my_games_read(&g, IDX_N);
    s_mg_tries = 0;
    for (k = 0; k < 2000 && g.stage == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.stage != OM_GS_ONLINE); CHECK_INT(s_mg_tries, 0);
    /* a redial says it again and asks the card for nothing; the player's own connect asks it again */
    reset("ANNA");
    s_mg_stop = 0;
    om_glue_set_my_games(&g, IDX_N, mg_stops);
    go_online();
    CHECK_INT(s_mg_unread, 1);
    g.my_games_unread = 1;
    s_mg_stop = IDX_N;
    s_silent = 1;
    for (k = 0; k < 2000 && g.stage == OM_GS_ONLINE; k++) frames(1);
    s_silent = 0; frames(600);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK(s_dials > 1); CHECK_INT(s_mg_unread, 2); CHECK_INT(s_mg_n, 0);
    u.act.kind = OM_LA_CONNECT;
    frames(30);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(s_mg_unread, 2); CHECK_INT(s_mg_n, IDX_N);
    om_glue_set_my_games(&g, 0, 0);
}

/* a page of MY_GAMES lost on every try: the whole list again after a POLL's answer, OM_GLUE_LIST_TRIES times in all */
static void my_games_page_lost(void)
{
    int k;
    idx_file();
    om_idx_cur_init(&s_mgc, f_rd, s_fsize);
    for (k = 0; k < 2; k++) {                                      /* the second page; the "not read" */
        reset("ANNA");
        om_glue_set_my_games(&g, k ? 0 : IDX_N, mg_at);
        g.my_games_unread = (uint8_t)k;
        s_mg_lose = 3;                                             /* sbc.c's three tries of one body, */
        s_mg_past = k ? 0 : 1;                                     /* the list's second */
        go_online();
        frames(500);
        CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(s_mg_lose, 0);
        if (k) CHECK_INT(s_mg_unread, 1);
        else { CHECK_INT(s_mg_n, IDX_N); CHECK_INT(s_mg_total, IDX_N); CHECK_INT(s_mg_bad, 0); }
        reset("ANNA");
        om_glue_set_my_games(&g, k ? 0 : IDX_N, mg_at);
        g.my_games_unread = (uint8_t)k;
        s_mg_lose = 1000;
        go_online();
        frames(3000);
        CHECK_INT(g.stage, OM_GS_ONLINE);
        CHECK_INT(1000 - s_mg_lose, 3 * (int)OM_GLUE_LIST_TRIES);  /* then no more */
        CHECK_INT(s_mg_unread, 0); CHECK_INT(s_mg_total, -1);      /* and nothing said that is not so */
    }
    om_glue_set_my_games(&g, 0, 0);
}

/* the helper's games as this console's library and ONLINE.IDX, through the menu's own readers */
static const char *s_hx;
static uint32_t s_hxn;
static int hx_rd(uint32_t off, void *dst, uint32_t len)
{
    CHECK(off + len <= s_hxn);
    memcpy(dst, s_hx + off, len);
    return 0;
}
typedef struct { const om_libidx *l; int n, found; } hx_ctx;
static int hx_one(const om_idx_line *q, void *ctx)
{
    static const uint32_t id[2] = { 0x1CD04323u, 0xFFFFFFFEu };
    static const char *const ti[2] = { "COTTON/BOOMERANG", "ABCDEFGHIJKLMNOPQRSTUVWX" };
    hx_ctx *x = (hx_ctx *)ctx;
    om_lib_entry e;
    uint32_t i;
    CHECK(x->n < 2 && q->id == id[x->n]);
    CHECK_STR(q->display, ti[x->n]);
    for (i = 0; i < x->l->count; i++) {                    /* onnet.c lib_dir */
        om_libidx_entry(x->l, i, &e);
        if (strstr(e.path, q->dir)) { x->found++; CHECK_STR(e.title, q->display); }
    }
    x->n++;
    return 0;
}
static void no_drive_games(void)
{
    static const uint8_t k_alias[33] = "COTTON/BOOMERANGT-9906G";
    om_gamesdb db;
    om_lib_entry e;
    static uint8_t buf[20480] __attribute__((aligned(4)));
    char row[64];
    static om_tree t;
    static om_sortctx s;
    static om_browse b;
    static om_plist none;
    sb_games_t gs;
    om_libidx l;
    hx_ctx x;
    int n, i;
    uint32_t cap;
    memset(&gs, 0, sizeof gs);
    gs.n = 3;
    gs.game[0].id = 0x1CD04323u; gs.game[0].flags = SB_GAME_HERE; strcpy(gs.game[0].title, "COTTON/BOOMERANG");
    gs.game[1].id = 0x11111111u; gs.game[1].flags = SB_GAME_THEIRS; strcpy(gs.game[1].title, "NOT HERE");
    gs.game[2].id = 0xFFFFFFFEu; gs.game[2].flags = SB_GAME_HERE | SB_GAME_PLAYABLE;
    strcpy(gs.game[2].title, "ABCDEFGHIJKLMNOPQRSTUVWX");  /* the longest one */
    memset(&db, 0, sizeof db);
    db.alias = k_alias;
    db.nalias = 1;
    CHECK_INT(n = om_ongames(&gs, &db, buf, sizeof buf, &l, &s_hx, &s_hxn), 2);
    om_libidx_entry(&l, 0, &e);
    CHECK_STR(e.key, "T-9906G");                           /* by the title's first 16 characters */
    om_libidx_entry(&l, 1, &e);
    CHECK_STR(e.key, "");                                  /* a title the database does not know */
    CHECK_INT(om_ongames(&gs, 0, buf, sizeof buf, &l, &s_hx, &s_hxn), 2);
    om_libidx_entry(&l, 0, &e);
    CHECK_STR(e.key, "");
    CHECK_INT(om_ongames(&gs, &db, buf, sizeof buf, &l, &s_hx, &s_hxn), 2);
    memset(&x, 0, sizeof x);
    x.l = &l;
    CHECK_INT(om_idx_scan(hx_rd, s_hxn, 0, 0, hx_one, &x), 0);
    CHECK_INT(x.n, 2); CHECK_INT(x.found, 2);
    CHECK_INT(om_tree_build(&t, &l), OM_OK);
    om_plist_init(&none, OM_FAVS_MAX);
    om_sortctx_build(&s, &l, NULL);
    om_browse_init(&b, &t, &l, &s, NULL, &none, &none);
    b.online = 1;
    om_browse_refresh(&b);
    CHECK_INT(om_browse_games(&b), 2);
    CHECK(om_browse_in_aether(&b, 0) && om_browse_in_aether(&b, 1));
    CHECK_INT(om_browse_open_bucket(&b, OM_BK_AETHER), 1);
    CHECK_INT(b.n, 2);
    for (i = 0; i < 2; i++) {                              /* the rows: the titles, sorted (gamedata.c game_title) */
        uint16_t e = om_browse_selected(&b)->idx;
        snprintf(row, sizeof row, "%.*s", (int)om_sortkey_len(&s, e), s.key[e].title);
        CHECK_STR(row, i ? "COTTON BOOMERANG" : "ABCDEFGHIJKLMNOPQRSTUVWX");
        om_browse_move(&b, 1);
    }
    /* a full list of the longest titles stays inside the size it asks for, and a smaller buffer is refused */
    gs.n = SB_MAX_GAMES;
    for (i = 0; i < SB_MAX_GAMES; i++) { gs.game[i] = gs.game[2]; gs.game[i].id = 0xFFFFFF00u + (uint32_t)i; }
    gs.game[2] = gs.game[0];
    for (cap = 0; cap <= sizeof buf; cap += 4) {
        memset(buf, 0xA5, sizeof buf);
        n = om_ongames(&gs, &db, buf, cap, &l, &s_hx, &s_hxn);
        for (i = (int)cap; i < (int)sizeof buf && buf[i] == 0xA5; i++) ;
        CHECK_INT(i, (int)sizeof buf);
        if (n >= 0) { CHECK_INT(n, SB_MAX_GAMES); CHECK((const uint8_t *)s_hx + s_hxn <= buf + cap); }
    }
    printf("DBG %d games: %u B of 20480\n", SB_MAX_GAMES, (unsigned)((const uint8_t *)s_hx + s_hxn - buf));
    CHECK_INT(n, SB_MAX_GAMES);
}

int main(void)
{
    idx_stream();
    my_games();
    my_games_unread();
    my_games_page_lost();
    no_drive_games();
    return th_done("test_onmygames");
}
