/* main.c's helper_hello on the host: run.sh cuts it, lite(), no_guard() and own_game() out of main.c into
 * main_hello.inc. After HELLO only a Lite disc sends MY_GAMES, and it is its own one game. */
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

static const char* my_title(void) { return "SATURN BOMBERMAN"; }
static bool hello_here(char name[13]) { hellos++; strcpy(name, "ANNA"); return true; }
static int sat_present(void) { return 0; }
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
    printf("test_main_hello: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
