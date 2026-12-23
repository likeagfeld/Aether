/* main.c's helper_hello and helper_boot on the host: run.sh cuts them and what they call of main.c into main_hello.inc.
 * After HELLO only a Lite disc sends MY_GAMES, and it is its own one game. The cards a player sees from the boot to the
 * panel: "Joining the game" for a start this disc was booted for, "Joining the lobby" for a disc started alone. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "bupraw.h"
#include "igrkeep.h"
#include "look.h"
#include "patches/common/igrdiag.h"
#include "sbc.h"

#define BM 0xBEA659FFu
#define IGR_FRONT 1                 /* main.c */

static const struct { uint32_t match_id; } s_p = { BM }, *P = &s_p;
static char     g_me[13], g_save_name[12];
static uint8_t  g_save[BUPRAW_DIR + 4];
static uint32_t g_save_addr;
static uint16_t g_save_max;
static const uint8_t* g_save_def;
static int      g_save_deflen;
static int8_t   g_sat;
static bool     g_helper, g_named;

uint32_t igr_why, sbc_helper_caps;
static int hellos, own, games, checks, fails;

#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static struct { char caption[48]; } PN;
uint32_t sbc_pending_game;
int sbc_error;
static uint32_t welcome;                /* the game WELCOME says is starting */
static uint32_t welcome_caps;           /* and its caps; 0: as they are */
static int  dcd, deaf;                  /* a call is up; HELLOs nobody answers */
static bool g_helper_expected;
static char said[200], done[200];       /* the cards in order; the cards up when the slow steps after WELCOME ran */

static void say(const char* c)
{
    snprintf(PN.caption, sizeof(PN.caption), "%s", c);
    strcat(strcat(said, c), "|");
}
static bool link_open(void) { return true; }
static void link_close(void) {}
static int  saturn_io_modem_dcd(void) { return dcd; }
static void helper_hang_up(void) { dcd = 0; }
void sbc_reattach_marker(void) {}
static bool helper_hello(void);
static bool helper_dial(void);

static const char* my_title(void) { return "SATURN BOMBERMAN"; }
static bool hello_here(char name[13])
{
    hellos++;
    if (deaf && deaf--) return false;
    sbc_pending_game = welcome;
    if (welcome_caps) sbc_helper_caps = welcome_caps;
    strcpy(name, "ANNA");
    return true;
}
static int sat_present(void) { strcpy(done, PN.caption); return 0; }
static int saturn_io_write_raw(const uint8_t* b, int n) { (void)b; return n; }
int igr_diag_keep_line(char* o, uint32_t front) { (void)o; (void)front; return 0; }
int bupraw_find(uint8_t (*rd)(uint32_t), const char* n, uint8_t* o, int m) { (void)rd; (void)n; (void)o; (void)m; return 0; }
int bupraw_share(uint8_t* s, int n, int m, const uint8_t* d, int l) { (void)s; (void)m; (void)d; (void)l; return n; }
uint8_t bupraw_internal(uint32_t i) { (void)i; return 0; }
bool sbc_save_put(const uint8_t* s, int n) { (void)s; (void)n; return true; }
bool sbc_my_game(uint32_t id, const char* title) { own += id == BM && !strcmp(title, my_title()); return true; }

bool sbc_my_games(uint8_t gen, int total, const char* (*game_at)(int i, uint32_t* id))
{
    uint32_t id = 0;
    const char* title = game_at(0, &id);
    games++;
    CHECK(hellos && own == 1, "after HELLO and MY_GAME");
    CHECK(gen && total == 1 && id == BM && !strcmp(title, my_title()), "%d games, %08X '%s'", total, (unsigned)id, title);
    return true;
}

#include "main_hello.inc"

static bool helper_dial(void) { say(words("Calling the helper...", "Calling your DreamPi or PC" ELL)); return helper_hello(); }

#define CALLING "Calling your DreamPi or PC\x80|"
#define GAME    "Joining the game\x80|"
#define LOBBY   "Joining the lobby\x80|"

/* A boot: a call left up or not, a start waiting or not; the cards in order, and the one up while the rest of HELLO runs. */
static void boot(const char* what, int up, uint32_t start, uint32_t caps, int unanswered, const char* want)
{
    const char* last = want + strlen(want) - 1;
    while (last > want && last[-1] != '|') last--;
    igr_why = IGR_WHY_KEPT;
    sbc_helper_caps = 0;                /* not known before WELCOME */
    sbc_pending_game = 0;
    g_named = false;
    g_sat = 0;
    dcd = up;
    welcome = start;
    welcome_caps = caps;
    deaf = unanswered;
    hellos = own = games = 0;
    said[0] = done[0] = '\0';
    strcpy(PN.caption, "Looking for the modem\x80");
    if (!helper_boot()) CHECK(g_helper_expected && !dcd && helper_boot(), "%s: no helper", what);
    CHECK(!strcmp(said, want), "%s: '%s', not '%s'", what, said, want);
    if (caps & SB_CAP_LAUNCH) return;       /* no second HELLO */
    CHECK(strlen(done) && !strncmp(done, last, strlen(done)), "%s: '%s' up after WELCOME, not '%s'", what, done, last);
}

static void hello(const char* what, uint32_t why, uint32_t caps, int want)
{
    igr_why = why;
    sbc_helper_caps = caps;
    hellos = own = games = g_sat = 0;
    CHECK(helper_hello() && g_helper && g_named && !strcmp(g_me, "ANNA"), "%s: HELLO", what);
    CHECK(games == want, "%s: MY_GAMES sent %d times, not %d", what, games, want);
}

int main(void)
{
    hello("a Lite disc", IGR_WHY_NO_GUARD, SB_CAPS | SB_CAP_MENU, 1);
    hello("a disc a menu launched", IGR_WHY_KEPT, SB_CAPS | SB_CAP_MENU, 0);
    hello("a MiSTer helper with its own folder", IGR_WHY_NO_GUARD, SB_CAPS | SB_CAP_MENU | SB_CAP_LAUNCH, 0);
    hello("a helper that takes no list", IGR_WHY_NO_GUARD, SB_CAPS, 0);
    const uint32_t menu = SB_CAPS | SB_CAP_MENU, mister = menu | SB_CAP_LAUNCH;
    boot("a room's start, the call kept", 1, BM, menu, 0, GAME);
    boot("a room's start, the first HELLO lost", 1, BM, menu, 1, GAME);
    boot("a room's start, dialled anew", 0, BM, menu, 0, CALLING GAME);
    boot("a room's start, the call left up is dead", 1, BM, menu, 2, GAME CALLING GAME);
    boot("started alone, a call up", 1, 0, menu, 0, GAME LOBBY);
    boot("started alone, no call up", 0, 0, menu, 0, CALLING);
    boot("another disc's start", 1, 0xFE60B651u, menu, 0, GAME LOBBY);
    boot("a MiSTer helper, started alone, a call up", 1, 0, mister, 0, GAME LOBBY);
    boot("a MiSTer helper, a room's start dialled anew", 0, BM, mister, 0, CALLING);
    said[0] = '\0';                     /* the panel's own call again, not a boot: the look is known */
    dcd = 1;
    CHECK(helper_boot() && !strcmp(said, "Rejoining the helper...|"), "the plain words: '%s'", said);
    boot("started alone", 0, 0, menu, 0, CALLING);
    said[0] = '\0';
    dcd = 1;
    CHECK(helper_boot() && !strcmp(said, LOBBY), "a call again: '%s'", said);
    printf("test_main_hello: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
