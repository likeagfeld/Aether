/* menu/host-tests/test_onfulllist.c -- Change game with a full card: 37 games both players have, 37 against 30, more
 * games than the menu keeps, and a list that came in part. The card's own lines, MY_GAMES and GAMES over the real
 * client, the library's list as the menu shows it. BSD-3-Clause. */
#define OM_TEST_CACHE
#include "fake_onnet.h"
#include "ongames.h"
#include "onabi.h"
#include "satiator.h"

#define MOST 120
/* the games of 0.3 BETA 8 */
static const char *const k_title[] = {
    "ASTAL", "BATSUGUN", "BATTLE GAREGGA", "BLAST CHAMBER", "BURNING RANGERS", "CHO ANIKI", "COTTON BOOMERANG",
    "DEATH TANK ZWEI", "DECATHLETE", "DIE HARD ARCADE", "DODONPACHI", "DUKE NUKEM 3D", "ELEVATOR ACTION RETURNS",
    "FIGHTERS MEGAMIX", "FIGHTING VIPERS", "FIRE PRO WRESTLING S", "GUARDIAN FORCE", "GUARDIAN HEROES", "KERIOTOSSE",
    "MANX TT SUPERBIKE", "NIGHTS INTO DREAMS", "RADIANT SILVERGUN", "SALAMANDER DELUXE PACK", "SATURN BOMBERMAN",
    "SEGA RALLY CHAMP. PLUS", "SEXY PARODIUS", "SONIC R", "STREET FIGHTER ALPHA", "STREET RACER EXTRA",
    "SUPER PUZZLE FIGHTER II", "THE LEGEND OF OASIS", "THREE DIRTY DWARVES", "VIRTUA FIGHTER 2", "VIRTUA RACING",
    "VIRTUAL-ON", "WARCRAFT II", "WINTER HEAT" };
#define RELEASE ((int)(sizeof k_title / sizeof k_title[0]))

/* --- the card: its library, its ONLINE.IDX (in memory, as onidx.c reads the one of a console with no card) ------ */
om_card g_card;
volatile s_diag_t s_diag;
uint32_t g_idx_size, g_idx_text_len;
const char *g_idx_text;
om_browse_fill_fn om_online_fill;
uint8_t g_unanswered;
static char s_idx[8192], s_game[MOST][25];
static int s_games;
static uint16_t s_entry[MOST];                                 /* game k's library entry */

static uint32_t id_of(int k) { return 0xC0DE0000u + (uint32_t)k; }
int card_silent(void) { return 0; }
int card_hold(void) { return 0; }
void card_ask_begin(void) { }
int card_ask_end(void) { return 1; }
void idx_close(void) { }
void idx_size_read(void) { g_idx_size = (uint32_t)strlen(s_idx); }
int idx_read(uint32_t off, void *dst, uint32_t len) { memcpy(dst, s_idx + off, len); return 0; }
int idx_scan(idx_each_fn each, void *ctx) { idx_size_read(); return om_idx_scan(idx_read, g_idx_size, 0, 0, each, ctx); }

static const char *path_of(uint16_t e)
{
    static om_lib_entry entry;
    om_libidx_entry(&g_card.lib, e, &entry);
    return entry.path;
}
uint16_t lib_dir(const char *dir)
{
    uint32_t i;
    for (i = 0; i < g_card.lib.count; i++) if (strstr(path_of((uint16_t)i), dir)) return (uint16_t)i;
    return NO_ENTRY;
}
uint32_t disc_id(uint16_t at)                                  /* as onlink.c's: test_hang1.c has the real one */
{
    int k;
    for (k = 0; k < s_games; k++) if (s_entry[k] == at) return id_of(k);
    return 0;
}

static om_browse s_list;
static void card_of(int n)
{   /* n games: the release's, then "ZZ GAME nn" */
    static om_lib_entry ent[MOST], e;
    static uint16_t order[MOST];
    static om_lib_folder fold[MOST + 2];
    static char pool[16384], path[96];
    static uint8_t file[32768];
    static om_tree tree;
    static om_sortctx sort;
    static om_plist none;
    uint32_t len;
    om_libw w;
    int k;
    s_games = n;
    s_idx[0] = 0;
    om_libw_init(&w, ent, MOST, order, fold, MOST + 2, pool, sizeof pool);
    CHECK_INT(om_libw_folder(&w, "", 0xFFFF), 0);
    CHECK_INT(om_libw_folder(&w, "AetherOnlineGames", 0), 1);
    for (k = 0; k < n; k++) {
        if (k < RELEASE) strcpy(s_game[k], k_title[k]);
        else snprintf(s_game[k], sizeof s_game[k], "ZZ GAME %02d", k);
        snprintf(path, sizeof path, "AetherOnlineGames/%s", s_game[k]);
        memset(&e, 0, sizeof e);
        e.folder = (uint16_t)om_libw_folder(&w, path, 1);
        snprintf(path, sizeof path, "AetherOnlineGames/%s/d%02d.cue", s_game[k], k);
        e.path = path; e.title = ""; e.disc = e.disc_total = e.image_type = 1;
        snprintf(e.key, sizeof e.key, "T-%05dG", k);
        CHECK_INT(om_libw_entry(&w, &e), OM_OK);
        len = (uint32_t)strlen(s_idx);
        snprintf(s_idx + len, sizeof s_idx - len, "%08X 2 2 1 %s/d%02d\t%s\n", (unsigned)id_of(k), s_game[k], k, s_game[k]);
    }
    CHECK_INT(om_libw_finish(&w, 1, 0, 20270102u, file, sizeof file, &len), OM_OK);
    CHECK_INT(om_libidx_open(&g_card.lib, file, len), OM_OK);
    for (k = 0; k < n; k++) {
        snprintf(path, sizeof path, "/d%02d.cue", k);
        s_entry[k] = lib_dir(path);
    }
    CHECK_INT(om_tree_build(&tree, &g_card.lib), OM_OK);
    om_sortctx_build(&sort, &g_card.lib, NULL);
    om_plist_init(&none, OM_FAVS_MAX);
    om_browse_init(&s_list, &tree, &g_card.lib, &sort, NULL, &none, &none);
}

void link_pressed(void) { if (u.act.kind != OM_LA_NONE) frames(1); }

/* --- the room: ours, BEN in it ----------------------------------------------------------------------------------- */
static uint8_t s_lacks[MOST];                                  /* BEN has not game k */
static fake_gm s_rows[MOST];

static void rows_made(void)
{   /* sbhelper.py room_rows: ours, those everyone has first */
    int pass, k, n = 0;
    for (pass = 0; pass < 2; pass++)
        for (k = 0; k < s_games; k++) {
            if (s_lacks[k] != pass) continue;
            s_rows[n].id = id_of(k); s_rows[n].fl = pass ? 0x01 : 0x07; s_rows[n++].t = s_game[k];
        }
    s_gm = s_rows; s_gm_n = n; s_gm_flags = s_gm_moves = 0; s_gm_lose = 0;
}

static void change_game_opens(void)
{   /* onlink.c link_tick's order: the card's list at once, the helper asked behind it */
    rows_made();
    reset("WARY");
    games_load();
    g_cache_ok = 0;
    cache_tick();
    go_online();
    CHECK_INT(s_mg_total, s_games); CHECK_INT(s_mg_n, s_games); CHECK_INT(s_mg_bad, 0);   /* MY_GAMES: every one */
    s_two = s_ben = 1; s_in_room = 1; s_room_gen++; s_game_real = 1; s_room_game = 0;
    frames(120);
    CHECK_INT(u.is_host, 1); CHECK_INT(u.room.n, 2);
    u.sc = OM_SC_CHANGE_GAME;
    g_pick_ready = 0;
    pick_list();
    CHECK_INT(g_pick_ready, 1); CHECK_INT(g_pick_checking, 1);
    CHECK_INT(om_browse_open_fill(&s_list, om_online_fill), 1);
}
static void answer_comes(void)
{
    u.act.kind = OM_LA_GAMES;
    frames(1);
    pick_answer();
    CHECK_INT(g_pick_checking, 0);
    om_browse_refresh(&s_list);
}


static int under_heading(int k)
{   /* 1: game k stands under "Not everyone has these", 0: above it; -1: nowhere */
    int i, below = 0;
    for (i = 0; i < s_list.n; i++) {
        if (s_list.view[i].kind == OM_IT_HEAD) below = 1;
        else if (s_list.view[i].idx == s_entry[k]) return below;
    }
    return -1;
}
static void each_in_its_place(const char *what)
{   /* said by title, as the player would see it */
    int k;
    for (k = 0; k < s_games; k++) {
        int is = under_heading(k);
        if (is == s_lacks[k]) { th_pass++; continue; }
        th_fail++;
        printf("FAIL %s: %s (number %d) stands %s\n", what, s_game[k], k + 1,
               is < 0 ? "nowhere" : is ? "under \"Not everyone has these\"" : "with the games everyone has");
    }
}
static int picked_sends(int k)
{   /* A on game k: 1 when ROOM_DO GAME with its id went out */
    int n0 = s_dos;
    s_toast[0] = 0;
    pick_take(s_entry[k]);
    return s_dos == n0 + 1 && s_do[n0][0] == SB_RO_GAME &&
           ((uint32_t)s_do[n0][2] << 24 | (uint32_t)s_do[n0][3] << 16 | (uint32_t)s_do[n0][4] << 8 | s_do[n0][5]) == id_of(k);
}

/* --- the tests ----------------------------------------------------------------------------------------------- */
static void both_have_all(void)
{
    card_of(RELEASE);
    memset(s_lacks, 0, sizeof s_lacks);
    change_game_opens();
    each_in_its_place("37 and 37, before the answer");
    answer_comes();
    each_in_its_place("37 and 37");
    CHECK_INT(s_list.n, RELEASE);                                   /* no heading */
    CHECK(picked_sends(RELEASE - 1));                               /* Winter Heat, the last one */
    CHECK_STR(s_toast, "");
}

static void he_has_30(void)
{
    static const uint8_t k_not[7] = { 1, 12, 22, 25, 29, 33, 36 };   /* the seven that came last, and Winter Heat */
    int i;
    card_of(RELEASE);
    memset(s_lacks, 0, sizeof s_lacks);
    for (i = 0; i < 7; i++) s_lacks[k_not[i]] = 1;
    change_game_opens();
    answer_comes();
    each_in_its_place("37 against 30");
    CHECK_INT(s_list.n, RELEASE + 1);                               /* and the heading */
    CHECK_INT(pick_take(s_entry[36]), OM_ON_F_OK);                  /* Winter Heat, he alone lacks it: the question */
    CHECK_INT(u.dl, OM_DL_REMOVE); CHECK_INT(u.rm_game, id_of(36)); CHECK_STR(u.rm, "BEN");
    om_onui_press(&u, OM_PK_A);
    u.sc = OM_SC_CHANGE_GAME;
    CHECK(picked_sends(35));                                        /* Warcraft II, which both have */
}

static void more_than_fit(void)
{   /* both have 120 */
    int k, below = 0;
    card_of(MOST);
    memset(s_lacks, 0, sizeof s_lacks);
    change_game_opens();
    each_in_its_place("120 and 120, before the answer");
    answer_comes();
    each_in_its_place("120 and 120");
    CHECK(picked_sends(MOST - 1));                                  /* past what is kept: asked for by its own id */
    /* he has the first 10: nothing stands under the heading that he has, and a game not read is asked for */
    for (k = 10; k < MOST; k++) s_lacks[k] = 1;
    change_game_opens();
    answer_comes();
    for (k = 0; k < MOST; k++) {
        CHECK(under_heading(k) >= 0);
        if (k < 10) CHECK_INT(under_heading(k), 0);
        below += under_heading(k);
    }
    CHECK_INT(below, OM_GLUE_GAMES - 10);                           /* (those kept) */
    CHECK_INT(under_heading(MOST - 1), 0);
    s_lack_game = id_of(MOST - 1);
    CHECK(picked_sends(MOST - 1));
    CHECK_STR(u.dl_title, "Not everyone here has the game");        /* the helper says it, not the menu */
    om_onui_press(&u, OM_PK_A);
}

static void came_in_part(void)
{   /* he has all 37 */
    card_of(RELEASE);
    memset(s_lacks, 0, sizeof s_lacks);
    change_game_opens();
    s_gm_lose = 1000;                                               /* no page past the first */
    answer_comes();
    each_in_its_place("a page lost");
    CHECK(picked_sends(36));
    /* his list came between two pages: those of the new order that were passed over are not known */
    change_game_opens();
    s_gm_n = 20; s_gm_moves = 1;
    answer_comes();
    each_in_its_place("the list changed between two pages");
    CHECK(picked_sends(36));
    change_game_opens();
    s_gm_n = 20; s_gm_flags = SB_F_GAMES_BUSY;                      /* the helper still reads its folder */
    answer_comes();
    each_in_its_place("the helper still reads");
    change_game_opens();
    s_gm_n = 0; g.my_games_tries = 1;                               /* our MY_GAMES is still to reach it */
    answer_comes();
    each_in_its_place("our list not there yet");
    change_game_opens();                                            /* the whole list, and ours is not in it: as ever */
    s_gm_n = 36;
    answer_comes();
    CHECK_INT(under_heading(36), 1); CHECK_INT(under_heading(35), 0);
    CHECK_INT(pick_take(s_entry[36]), 0); CHECK_STR(s_toast, "Not available online");
}

int main(void)
{
    both_have_all();
    he_has_30();
    more_than_fit();
    came_in_part();
    return th_done("test_onfulllist");
}
