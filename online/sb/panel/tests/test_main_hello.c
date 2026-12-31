/* main.c's helper_hello and helper_boot on the host: run.sh cuts them and what they call of main.c into main_hello.inc.
 * After HELLO only a Lite disc sends MY_GAMES, and it is its own one game. The cards a player sees from the boot to the
 * panel: "Calling your DreamPi or PC" until WELCOME, then "Joining the game" for a start of this disc, else "the lobby". */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "bupraw.h"
#include "igrkeep.h"
#include "look.h"
#include "p2file.h"
#include "panel/panel.h"
#include "saves.h"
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
static bool     g_helper, g_named;

uint32_t igr_why, sbc_helper_caps;
static int hellos, own, games, checks, fails;

#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static panel_t PN;
uint32_t sbc_pending_game;
int sbc_error;
static uint32_t welcome;                /* the game WELCOME says is starting */
static uint32_t welcome_caps;           /* and its caps; 0: as they are */
static int  dcd, deaf;                  /* a call is up; HELLOs nobody answers */
static bool g_helper_expected;
static char said[200], done[200];       /* the cards in order; the cards up when the slow steps after WELCOME ran */

void panel_busy(panel_t* p, const char* c)
{
    snprintf(p->caption, sizeof(p->caption), "%s", c);
    p->screen = PANEL_S_BUSY;
    p->dirty = 1;
}
static void pn_show(void)               /* every card drawn, the same one again too */
{
    PN.dirty = 0;
    strcat(strcat(said, PN.caption), "|");
}
static bool g_open, no_uart;            /* no_uart: the library finds no modem at all */
static bool link_open_late(void) { return g_open = !no_uart; }
static void link_close(void) { g_open = false; }
static const char* g_why, * g_note;
static int  file_how;                   /* what the disc has for an adapter */
int p2file_how(void) { return file_how; }
static int  unused, answers, ats, dials; /* an adapter the disc has no file for; a modem that answers AT; ATs; dials */
static int  p2bus_unused(void) { return unused == 1; }
static int  p2bus_older(void) { return unused == 2; }   /* its firmware is older */
static int  nlc_modem_reset(bool* ok) { CHECK(!dcd, "AT into a call"); ats++; *ok = answers; return 0; }
static int  saturn_io_modem_dcd(void) { return dcd; }
static void helper_hang_up(void) { dcd = 0; }
#define MODEM_DCD() dcd
#include "fake_dte.h"
static bool helper_hello(void);
static bool helper_dial(void);
static int offers;
static void offer_update(void) { CHECK(!dcd && g_open, "an offer in a call, or with the link let go"); offers++; }

static int  g_pad_rule, pad_reads, pad_lines;
static bool g_pad_tick;
static uint16_t pad_read(void) { pad_reads++; return 0; }
static void pad_line(void) { CHECK(pad_reads == pad_lines + 1 || !g_pad_rule || g_pad_tick, "looked at before it was read"); pad_lines++; }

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
static int saturn_io_write_raw(const uint8_t* b, int n) { (void)b; return n; }
int igr_diag_keep_line(char* o, uint32_t front) { (void)o; (void)front; return 0; }
int bupraw_find(uint8_t (*rd)(uint32_t), const char* n, uint8_t* o, int m) { (void)rd; (void)n; (void)o; (void)m; return 0; }
int bupraw_share(uint8_t* s, int n, int m, const uint8_t* d, int l) { (void)s; (void)m; (void)d; (void)l; return n; }
uint8_t bupraw_internal(uint32_t i) { (void)i; return 0; }
bool saves_send(const uint8_t* s, int n) { (void)s; (void)n; return true; }
bool sbc_my_game(uint32_t id, const char* title) { strcpy(done, PN.caption); own += id == BM && !strcmp(title, my_title()); return true; }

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

static bool helper_dial(void) { dials++; say(words("Calling the helper...", "Calling your DreamPi or PC" ELL)); return helper_hello(); }

#define CALL    "Calling your DreamPi or PC\x80|"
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
    dcd = up;
    welcome = start;
    welcome_caps = caps;
    deaf = unanswered;
    hellos = own = games = dte_reports = 0;
    said[0] = done[0] = '\0';
    strcpy(PN.caption, "Looking for the modem\x80");
    PN.screen = PANEL_S_BUSY;
    PN.dirty = 0;
    if (!helper_boot()) CHECK(g_helper_expected && !dcd && helper_boot(), "%s: no helper", what);
    CHECK(dte_reports == (up && unanswered < 2), "%s: %d reports of the line", what, dte_reports);     /* a dial's is dte_dialled's */
    CHECK(!strcmp(said, want), "%s: '%s', not '%s'", what, said, want);
    CHECK(!no_guard() && hellos == unanswered + 1, "%s: a guarded disc, %d HELLOs", what, hellos);
    CHECK(strlen(done) && !strncmp(done, last, strlen(done)), "%s: '%s' up after WELCOME, not '%s'", what, done, last);
}

static void hello(const char* what, uint32_t why, uint32_t caps, int want)
{
    igr_why = why;
    sbc_helper_caps = caps;
    hellos = own = games = 0;
    CHECK(helper_hello() && g_helper && g_named && !strcmp(g_me, "ANNA"), "%s: HELLO", what);
    CHECK(hellos == 1, "%s: %d HELLOs", what, hellos);
    CHECK(games == want, "%s: MY_GAMES sent %d times, not %d", what, games, want);
}

/* A console with an adapter that this (older) disc has no file for, or one with older firmware: a NetLink beside it is used as ever, without one
 * the player reads at once what to do and nothing is dialled. */
static void older_disc(void)
{
    static const struct { const char* what; int unused, uart, answers, up, deaf, on, ats, dials; } t[] = {
        { "no adapter",                    0, 1, 0, 0, 0, 1, 0, 1 },
        { "the adapter alone",             1, 0, 0, 0, 0, 0, 0, 0 },
        { "a NetLink that does not answer", 1, 1, 0, 0, 0, 0, 1, 0 },
        { "... and says it has a carrier", 1, 1, 0, 1, 2, 0, 1, 0 },
        { "a NetLink too",                 1, 1, 1, 0, 0, 1, 1, 1 },
        { "a NetLink with its call up",    1, 1, 1, 1, 0, 1, 0, 0 },
    };
    for (unsigned k = 0; k < 3 * sizeof(t) / sizeof(t[0]); k++) {      /* the disc is the older one; the adapter is; the disc is damaged */
        unsigned i = k / 3;
        bool older = k % 3 == 1, damaged = k % 3 == 2;
        g_why = "none";
        g_note = 0;
        file_how = damaged ? P2FILE_BAD : P2FILE_NONE;
        g_helper_expected = false;
        unused = t[i].unused << older, no_uart = !t[i].uart, answers = t[i].answers, dcd = t[i].up, deaf = t[i].deaf;
        ats = dials = offers = 0;
        said[0] = '\0';
        bool on = helper_boot();
        CHECK(on == t[i].on && ats == t[i].ats && dials == t[i].dials, "%s: online %d, %d ATs, %d dials", t[i].what, on, ats, dials);
        CHECK(offers == dials, "%s: %d offers", t[i].what, offers);
        CHECK(!strcmp(g_why, on ? "none" : older ? "Update your WiFi adapter" : damaged ? "Damaged disc: make it again" : "Update your disc for the adapter") &&
              strlen(g_why) <= 33, "%s: '%s'", t[i].what, g_why);
        CHECK(on || older ? !g_note : g_note && strlen(g_note) < sizeof(((panel_t*)0)->msg) && strstr(g_note, damaged ? "is damaged. Make it again" : "yet. Update it"),
              "%s: '%s'", t[i].what, g_note ? g_note : "nothing");
        CHECK(on || (!g_helper_expected && !g_open), "%s: it is called again, or the link stays open", t[i].what);
    }
    unused = no_uart = 0;
}

int main(void)
{
    older_disc();
    hello("a Lite disc", IGR_WHY_NO_GUARD, SB_CAPS | SB_CAP_MENU, 1);
    hello("a disc a menu launched", IGR_WHY_KEPT, SB_CAPS | SB_CAP_MENU, 0);
    hello("a MiSTer helper with its own folder", IGR_WHY_NO_GUARD, SB_CAPS | SB_CAP_MENU | SB_CAP_LAUNCH, 0);
    hello("a helper that takes no list", IGR_WHY_NO_GUARD, SB_CAPS, 0);
    const uint32_t menu = SB_CAPS | SB_CAP_MENU, mister = menu | SB_CAP_LAUNCH;
    for (int up = 0; up < 2; up++) {
        const char* call = up ? "the call left up" : "dialled";
        boot(call, up, BM, menu, 0, CALL GAME);                     /* a room's or a partner's start */
        boot(call, up, 0, menu, 0, CALL LOBBY);
        boot(call, up, 0xFE60B651u, menu, 0, CALL LOBBY);           /* another disc's start */
        boot(call, up, BM, mister, 0, CALL);                        /* the plain look: no card of Aether's more */
        boot(call, up, 0, mister, 0, CALL);
    }
    boot("the first HELLO lost", 1, BM, menu, 1, CALL GAME);
    boot("the call left up is dead", 1, BM, menu, 2, CALL GAME);
    boot("the call left up is dead", 1, 0, menu, 2, CALL LOBBY);
    for (int start = 0; start < 2; start++) {   /* a call again later on, the look and the name known */
        welcome = start ? BM : 0;
        dcd = 1;
        said[0] = '\0';
        CHECK(helper_boot() && !strcmp(said, start ? CALL GAME : CALL LOBBY), "a call again: '%s'", said);
    }
    boot("the plain look", 0, 0, mister, 0, CALL);
    dcd = 1;
    said[0] = '\0';
    CHECK(helper_boot() && !strcmp(said, "Rejoining the helper...|"), "the plain words: '%s'", said);
    dcd = 0;                            /* nobody answers */
    deaf = 9;
    sbc_helper_caps = 0;
    said[0] = '\0';
    CHECK(!helper_boot() && !strcmp(said, CALL), "no answer: '%s'", said);
    deaf = 0;
    said[0] = '\0';                     /* the same line: drawn if another screen is up or a draw is due */
    say(CALLING);
    CHECK(!said[0], "drawn again: '%s'", said);
    PN.screen = PANEL_S_LOBBY;
    say(CALLING);
    PN.dirty = 1;
    say(CALLING);
    CHECK(!strcmp(said, CALL CALL), "not drawn: '%s'", said);
    for (int k = 0; k < 4; k++) {       /* the pads are read for a card only on a disc with the line, and before panel_ui */
        g_pad_rule = k & 1;
        g_pad_tick = k > 1;
        pad_reads = pad_lines = 0;
        said[0] = '\0';
        say("Looking for the modem");
        say(CALLING);
        CHECK(pad_lines == 2 && pad_reads == (k == 1 ? 2 : 0), "%d: %d reads, %d looks", k, pad_reads, pad_lines);
    }
    printf("test_main_hello: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
