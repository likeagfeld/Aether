/* main.c's helper_start and pn_start on the host: run.sh cuts them and what they call into main_start.inc. A START whose
 * shared save did not arrive is not taken: no GO, no launch, the call left up for the helper's next offer; the third says
 * so and the session's STARTs are left alone. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "bupraw.h"
#include "panel/panel.h"
#include "saves.h"
#include "sbc.h"

#define BM 0xBEA659FFu
#define SATURN_IO_STATE_CONNECTED 1

typedef enum { AGREE_OK, AGREE_TIMEOUT } agree_t;

static const struct { uint32_t match_id; } s_p = { BM }, *P = &s_p;
static char     g_save_name[12] = "BOMBERSO_01";
static uint8_t  g_save[BUPRAW_DIR + 64];
static uint32_t g_save_addr = 0x06002EB0u, g_session_seed;
static uint16_t g_save_max = 12;
static int      g_save_len;
static bool     g_save_own, g_helper;
static uint32_t g_fps = 60;
static panel_t  PN;

uint32_t sbc_helper_caps;
int sbc_error;
static int gos, launches, launched_len, launched_own, calls, takes, boxes, waited, checks, fails;
static int take_says;                   /* what saves_take answers */
static bool take_own, go_says, faded;
static char box[100], shown[100];

#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

uint8_t bupraw_internal(uint32_t i) { (void)i; return 0; }
int saves_take(uint8_t (*rd)(uint32_t i), const char* name, uint8_t* save, int max, bool* own)
{
    CHECK(rd == bupraw_internal && name == g_save_name && save == g_save && max == BUPRAW_DIR + 12, "what is asked for");
    CHECK(!faded && !strcmp(shown, "Starting with 2 PLAYERS"), "the card is up while the save is fetched: '%s'", shown);
    takes++;
    *own = take_own && take_says != SAVES_FAILED;
    return take_says;
}
bool sbc_go(uint8_t idx, uint32_t game) { (void)idx; CHECK(game == BM && !faded, "GO's game, the card still up"); gos++; return go_says; }
static int  saturn_io_get_state(void) { return 0; }
static void saturn_io_online(void) {}
static agree_t agree(bool* m, bool d, uint32_t* s, char n[13]) { (void)m; (void)d; (void)s; (void)n; return AGREE_TIMEOUT; }
static const char* agree_name(agree_t a) { (void)a; return "no answer"; }
static void launch(bool master, const char* number, uint32_t seed, const char* peer, bool online, bool keep, bool lockstep)
{
    (void)master; (void)number; (void)seed; (void)peer; (void)online; (void)keep;
    CHECK(lockstep && g_session_seed, "a lockstep launch");
    CHECK(!faded && !strcmp(shown, "Starting with 2 PLAYERS"), "the card stands into the launch: '%s'", shown);
    launches++;
    launched_len = g_save_len;
    launched_own = g_save_own;
}
static bool helper_call(void) { calls++; g_helper = true; return true; }
static void say(const char* c) { snprintf(shown, sizeof(shown), "%s", c); faded = false; }
void screen_fade_out(void);             /* a mutant's */
void screen_fade_out(void) { faded = true; }
static void wait_frames(uint32_t n) { waited += (int)n; }
static void pn_online(void) {}
void panel_busy(panel_t* p, const char* c) { (void)p; (void)c; }
void panel_message(panel_t* p, const char* title, const char* msg)
{
    (void)p; (void)title;
    boxes++;
    snprintf(box, sizeof(box), "%s", msg);
}

#include "main_start.inc"

#define LOST_SAYS "The save didn't arrive. Try again."

static void fresh(int start_only, int save, bool own)
{
    gos = launches = calls = takes = boxes = waited = launched_len = launched_own = 0;
    box[0] = shown[0] = '\0';
    g_helper = true;
    go_says = true;
    PN.start_only = (uint8_t)start_only;
    take_says = save;
    take_own = own;
    sbc_helper_caps = SB_CAP_SAVE;
}

int main(void)
{
    sb_start_t s = { .idx = 1, .master = SB_LOCKSTEP, .game = BM, .seed = 0x4C530602u, .name = "2 PLAYERS", .seed2 = 100 };

    fresh(0, 48, true);                     /* the save came: GO and the launch with it */
    CHECK(!pn_start(&s) && gos == 1 && launches == 1 && launched_len == 48 && launched_own, "a save that came");
    fresh(0, 0, false);                     /* the session has none: the same, without */
    CHECK(!pn_start(&s) && gos == 1 && launches == 1 && !launched_len && !launched_own, "no save in the session");

    for (int only = 0; only < 2; only++)
        for (int caps = 0; caps < 2; caps++) {      /* a helper without SAVE cannot say there is none */
            s.seed2++;
            fresh(only, SAVES_FAILED, true);
            if (caps) sbc_helper_caps = 0;
            for (int i = 1; i < 3; i++) {
                CHECK(!start_lost(&s) && pn_start(&s), "offer %d is offered again", i);
                CHECK(!gos && !launches && !calls && g_helper && !g_save_len && !g_save_own && !boxes && !faded, "offer %d as it was", i);
                CHECK(!start_only_over(2, true), "offer %d: the disc stays", i);
            }
            CHECK(!pn_start(&s) && !gos && !launches && !calls && g_helper && !faded, "the third offer");
            CHECK(!strcmp(only ? shown : box, LOST_SAYS) && boxes == !only && waited == (only ? 240 : 0), "said: '%s' '%s'", shown, box);
            CHECK(start_only_over(2, false) == only, "the disc goes back");
            CHECK(start_lost(&s) && takes == (caps ? 0 : 3), "given up: %d asked", takes);
            s.seed2++;
            CHECK(!start_lost(&s), "the next session's start is taken");
            take_says = 48;
            sbc_helper_caps = SB_CAP_SAVE;
            CHECK(!pn_start(&s) && launches == 1 && launched_len == 48, "the next session plays");
        }

    s.seed2++;                              /* two failed, then it came; the next session has three offers again */
    fresh(1, SAVES_FAILED, false);
    CHECK(pn_start(&s) && pn_start(&s), "two offers");
    take_says = 48;
    CHECK(!pn_start(&s) && launches == 1, "the third offer's save came");
    s.seed2++;
    take_says = SAVES_FAILED;
    CHECK(pn_start(&s) && pn_start(&s) && !pn_start(&s), "three offers for the next session");

    s.seed2++;
    fresh(0, 48, false);                    /* a GO refused: the helper is called again, as ever */
    go_says = false;
    sbc_error = SB_E_NO_MATCH;
    CHECK(!pn_start(&s) && !launches && calls == 1 && !strcmp(box, "Could not start: it was cancelled"), "'%s'", box);

    fresh(0, SAVES_FAILED, false);          /* a disc with no save, a relay's start: nothing is asked for */
    g_save_addr = 0;
    CHECK(!pn_start(&s) && launches == 1 && !takes, "a disc with no save");
    g_save_addr = 1;
    s.master = 0;
    CHECK(!pn_start(&s) && gos == 2 && !takes, "a relay's start");

    PN.start_only = 1;
    g_helper = true;
    CHECK(!start_only_over(1, false) && start_only_over(2, false), "a poll with no START");
    g_helper = false;
    CHECK(start_only_over(0, false) && start_only_over(2, true), "the call ended");
    printf("test_main_start: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
