/* menu/host-tests/test_inikeep.c -- Online settings' record (onini.h) as onnet.c writes and reads it (its own
 * functions, onnet_ini.inc): a card's ONLINE.INI, and without a card the save memory's AETHER_ONL. BSD-3-Clause. */
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "bram.h"
#include "card.h"
#include "drive.h"
#include "keep.h"
#include "onini.h"
#include "onui.h"
#include "satiator.h"
#include "sd.h"

void fake_bram_reset(void);
void fake_bram_put(const char *name, const uint8_t *data, uint32_t size, uint32_t date);
int fake_bram_find(const char *name);
const uint8_t *fake_bram_data(int i, int *broken);
extern int fake_bram_writes, fake_bram_unformat, fake_bram_formats;

static const om_drive k_fake_card = { "card", OM_DRV_READS | OM_DRV_WRITES | OM_DRV_STARTS, 0, 0, 0, 0 };
static const om_drive k_none = { "none", OM_DRV_KEEPS, 0, 0, 0, 0 };
const om_drive *om_drive_now;
static om_scan_work s_work;
const om_card_bufs g_bufs = { .work = &s_work };

__typeof__(s_diag) s_diag;                             /* satiator.c's */
static om_onui g_on_ui;
static om_onini g_on_ini;
static uint8_t g_on_ini_ok, g_on_ini_tries, s_players_ask;
static uint32_t s_silent_since, s_next_unasked, g_frames;
static int s_pop, s_said;
static int om_pop_active(void) { return s_pop; }
static int sd_free(void) { return 1; }
static int card_silent(void) { return 0; }
static void card_asked(uint32_t t) { (void)t; }
static void om_art_invalidate(void) { }
static void om_status_soft(const char *t) { (void)t; s_said++; }
#include "onnet_ini.inc"

static void boot(void)
{   /* a power-on: only what was kept is left */
    memset(&g_on_ini, 0xA5, sizeof g_on_ini);
    g_on_ini_tries = 0;
    om_onui_init(&g_on_ui, "GARY");
    prefs_load();
}

static void is(const char *want)
{   /* the record's own bytes, wherever it is */
    char t[OM_INI_MAX + 4] __attribute__((aligned(4))) = { 0 };
    uint32_t n;
    CHECK_INT(om_drive_now->can & OM_DRV_KEEPS ? om_keep_get(OM_KEEP_ONLINE, t, OM_INI_MAX, &n)
                                              : om_sd_read_all(OM_INI_PATH, t, OM_INI_MAX, &n), 0);
    CHECK_INT(n, strlen(want));
    CHECK_STR(t, want);
}

static void both_ways(int always)
{
    boot();
    CHECK_INT(g_on_ui.modem, 0); CHECK_INT(g_on_ini.dte, 8); CHECK_INT(g_on_ini_ok, 1);
    CHECK_INT(g_on_ui.at_start, always ? OM_AT_ALWAYS : 0);
    g_on_ui.modem = 4; g_on_ui.pop_all = 0; g_on_ini_tries = 2;           /* the player's Modem speed */
    prefs_due();
    CHECK_INT(g_on_ini_tries, 0);
    is("at_start=0\npop_all=0\nret=0\ndte=8\nmodem=4\nati=00000000\n");
    g_on_ini.dte = 4; g_on_ini.ati = 0x1234ABCDu; g_on_ini_tries = 1;   /* a call's own (om_nh_report) */
    prefs_due();
    is("at_start=0\npop_all=0\nret=0\ndte=4\nmodem=4\nati=1234ABCD\n");
    boot();
    CHECK_INT(g_on_ui.modem, 4); CHECK_INT(g_on_ui.pop_all, 0); CHECK_INT(g_on_ini.dte, 4); CHECK(g_on_ini.ati == 0x1234ABCDu);
    CHECK_INT(g_on_ui.at_start, always ? OM_AT_ALWAYS : 0);
}

int main(void)
{
    char root[] = "/tmp/omsat_inik_XXXXXX", dir[64], path[80], old[24] __attribute__((aligned(4))) = "at_start=1\npop_all=0\n";
    int w, broken;
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(dir, sizeof dir, "%s/aether", root);
    snprintf(path, sizeof path, "%s/ONLINE.INI", dir);
    fake_bram_reset();

    om_drive_now = &k_none;                                /* no card */
    both_ways(1);
    CHECK_INT(fake_bram_writes, 2);
    CHECK(access(path, F_OK) != 0);
    online_ret_mark();                                     /* leaving with nothing to write writes nothing */
    CHECK_INT(fake_bram_writes, 2);
    g_on_ui.modem = 8; g_on_ini_tries = 2; s_pop = 1;
    prefs_due(); online_ret_mark();                        /* never over an open box's memory */
    CHECK_INT(fake_bram_writes, 2);
    s_pop = 0;
    online_ret_mark();                                     /* left before it was written: not lost */
    boot();
    CHECK_INT(g_on_ui.modem, 8); CHECK_INT(g_on_ini.ret, 0); CHECK_INT(g_on_ini.dte, 4);

    fake_bram_reset();
    fake_bram_put(OM_KEEP_ONLINE, (const uint8_t *)old, 21, 1);   /* the first no-card builds' record */
    boot();
    CHECK_INT(g_on_ui.pop_all, 0); CHECK_INT(g_on_ui.modem, 0); CHECK_INT(g_on_ini.dte, 8); CHECK_INT(g_on_ui.at_start, OM_AT_ALWAYS);
    g_on_ui.modem = 4; g_on_ini_tries = 2;
    prefs_due();
    is("at_start=1\npop_all=0\nret=0\ndte=8\nmodem=4\nati=00000000\n");

    {   /* full: a call's own dte= is not saved and nothing is said; the player's change says it once */
        static uint8_t rest[32768];
        fake_bram_reset();
        fake_bram_put(OM_KEEP_ONLINE, (const uint8_t *)old, 21, 1);
        fake_bram_put("FILLER", rest, 509u * 58u - 4u, 1);
        boot();
        w = fake_bram_writes;
        g_on_ini.dte = 4; g_on_ini_tries = 1; prefs_due(); CHECK_INT(s_said, 0);
        g_on_ui.modem = 4; g_on_ini_tries = 2; prefs_due(); CHECK_INT(s_said, 1);
        g_on_ui.modem = 8; g_on_ini_tries = 2; prefs_due(); CHECK_INT(s_said, 1);
        CHECK_INT(fake_bram_writes, w);
        is("at_start=1\npop_all=0\n");
        s_said = 0;
    }

    fake_bram_unformat = 1;                                /* never formatted; said for the player's change only */
    w = fake_bram_writes;
    boot();
    CHECK_INT(g_on_ui.modem, 0);
    g_on_ini_tries = 1; prefs_due(); CHECK_INT(s_said, 0);
    g_on_ini_tries = 2; prefs_due(); CHECK_INT(s_said, 1);
    CHECK_INT(fake_bram_writes, w); CHECK_INT(fake_bram_formats, 0);
    fake_bram_unformat = 0;
    w = fake_bram_writes;
    CHECK(fake_bram_data(fake_bram_find(OM_KEEP_ONLINE), &broken) != NULL);

    om_drive_now = &k_fake_card;
    CHECK_INT(mkdir(dir, 0755), 0);
    both_ways(0);
    online_ret_mark();
    is("at_start=0\npop_all=0\nret=1\ndte=4\nmodem=4\nati=1234ABCD\n");
    CHECK_INT(fake_bram_writes, w);
    CHECK_INT(unlink(path), 0); CHECK_INT(rmdir(dir), 0); CHECK_INT(rmdir(root), 0);
    return th_done("test_inikeep");
}
