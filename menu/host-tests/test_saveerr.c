/* menu/host-tests/test_saveerr.c -- the save swap when the card or the backup library answers with an error, once:
 * nothing is overwritten or left out without a word. BSD-3-Clause. */
#include <unistd.h>
#include "savecard.h"
#include "pgsbak.h"
#include "svmgr.h"

#define GAME  "MK-81088@U"
#define SET   "MK-81088[U]"
#define OTHER "T-1229G@U"

static om_pgs_result r;
static int launch(const char *game) { return om_pgs_run(&sc_env, 1, 0, game, &r); }

/* an import waits in the set of the game in the memory, which the player has played on */
static void import_waiting_with(const char *versions)
{
    wipe();
    in_memory("PLAYED", 200, 2000);
    session_of(GAME, versions);
    on_card(SET, "PLAYED", 200, 1000);
    on_card(SET, "IMPORTED", 300, 500);
}
static void import_waiting(void)
{
    char loaded[40];
    snprintf(loaded, sizeof loaded, "R %08X\n", version("PLAYED", 200, 1000));
    import_waiting_with(loaded);
}

/* `code` once at each of a launch's reads: the played save stays, and a missing import is told */
static void import_with(int code)
{
    int k, reads, silent = 0;
    import_waiting();
    fault('R', 0, 0);
    CHECK_INT(launch(GAME), 0);
    reads = fake_cmd_n;
    CHECK_INT(memory_date("PLAYED"), 2000);
    CHECK_INT(memory_date("IMPORTED"), 500);
    CHECK(reads > 4);
    for (k = 1; k <= reads; k++) {
        import_waiting();
        fake_fault_lib = code;
        fault('R', k, 0);
        launch(GAME);
        no_fault();
        CHECK_INT(memory_date("PLAYED"), 2000);
        silent += !r.rc && !r.notice[0] && memory_date("IMPORTED") != 500;
    }
    CHECK_INT(silent, 0);
    fake_fault_lib = OM_BUP_NON;
}

/* the library's 1 and 2 are no VERSION_FILL and VERSION_ALTERNATE */
static void a_library_error_is_no_verdict(void)
{
    import_with(OM_BUP_NON);
    import_with(OM_BUP_UNFORMAT);
    import_with(OM_BUP_NOMATCH);
}

/* Kai's marker not read: no word that Kai's saves are there, and no launch either */
static void kais_marker_unread(void)
{
    import_waiting();
    fault('R', 1, 0);
    CHECK(launch(GAME) != 0);
    CHECK_INT(r.paused, 0);
    CHECK_STR(r.notice, "");
}

/* --- the backup of the memory -------------------------------------------------------------------------------------- */
static om_pgs_bak backup;
static char backup_notice[OM_PGS_MSG];
static void back_up(int k, int more)
{
    wipe();
    in_memory("ONE", 900, 10);
    in_memory("TWO", 3001, 20);
    om_bram_init(sc_env.lib, sc_env.work);
    fault('R', k, more);
    om_pgs_backup(&sc_env, "", &backup, backup_notice);
}
static uint32_t backup_sum(void)
{
    const char *sum = card_says("cat $(find _BACKUP -name '*.BKP' 2>/dev/null) </dev/null | cksum");
    return (uint32_t)strtoul(sum, 0, 10);
}

/* a file that counts as a whole backup is one; an error that stays ends it */
static void backup_with(int code)
{
    uint32_t whole;
    int k, reads, spoiled = 0, silent = 0, more;
    back_up(0, 0);
    reads = fake_cmd_n;
    whole = backup_sum();
    CHECK_INT(backup.written, 1);
    CHECK(reads >= 4);
    fake_fault_lib = code;
    for (more = 1; more >= 0; more--)
        for (k = 1; k <= reads; k++) {
            alarm(30);
            back_up(k, more * 2000000000);
            spoiled += backup.written && backup_sum() != whole;
            silent += backup_sum() != whole && !backup_notice[0];
        }
    alarm(0);
    CHECK_INT(spoiled, 0);
    CHECK_INT(silent, 0);
    fake_fault_lib = OM_BUP_NON;
}

/* --- Manage saves ------------------------------------------------------------------------------------------------- */
/* with a session from before ACTIVE.TXT listed versions: svmgr.c takes one that has a list for another menu's */
static uint32_t big[(OM_BUP_HDR + 0x10000u) / 4];
static om_sv_item items[100];
static om_sv v;

static int manage(const char *game)
{
    static uint32_t folder[2];
    strcpy((char *)folder, "/aether");
    s_chdir((const char *)folder);
    return om_sv_open(&v, &sc_env, game, (uint8_t *)big, sizeof big, items, 100, "20261229-120000");
}
static const om_sv_item *listed(int dev, const char *name)
{
    uint32_t i;
    if (om_sv_list(&v, dev)) return 0;
    for (i = 0; i < v.n; i++) if (!strncmp(v.it[i].d.name, name, 11)) return &v.it[i];
    return 0;
}

/* a card's save over the console's newer one, `code` once at each library command: replaced only with a copy made */
static void replaced_with_a_copy(int code)
{
    int k, commands, lost = 0;
    char kind[] = "RUIW", *c;
    for (c = kind; *c; c++)
        for (k = 0, commands = 1; k <= commands; k++) {
            const om_sv_item *x;
            import_waiting_with("");
            CHECK_INT(manage(GAME), 0);
            x = listed(OM_SV_SD, "PLAYED");
            CHECK(x != 0);
            if (!x) return;
            fake_fault_lib = code;
            fault(*c, k, 0);
            if (om_sv_copy(&v, x, OM_SV_CON, 0) == OM_SV_ASK) om_sv_copy(&v, x, OM_SV_CON, 1);
            if (!k) { commands = fake_cmd_n; CHECK_INT(memory_date("PLAYED"), 1000); }
            no_fault();
            if (memory_date("PLAYED") != 2000 && !strstr(card_says("find _MANAGER -name '*.BUP' 2>/dev/null"), "PLAYED")) lost++;
        }
    CHECK_INT(lost, 0);
    fake_fault_lib = OM_BUP_NON;
}

/* whose saves the console holds can't be read: nothing goes there */
static void markers_unread(void)
{
    const om_sv_item *x;
    int k;
    for (k = 1; k <= 2; k++) {
        import_waiting_with("");
        fault('R', k, 0);
        CHECK_INT(manage(GAME), 0);
        no_fault();
        x = listed(OM_SV_SD, "IMPORTED");
        CHECK(x != 0);
        if (x) CHECK(om_sv_copy(&v, x, OM_SV_CON, 0) > OM_SV_ASK);
        CHECK_INT(memory_date("IMPORTED"), 0);
    }
}

int main(void)
{
    sc_begin();
    a_library_error_is_no_verdict();
    kais_marker_unread();
    backup_with(OM_BUP_NON);
    backup_with(OM_BUP_NOMATCH);
    replaced_with_a_copy(OM_BUP_NON);
    replaced_with_a_copy(OM_BUP_NOTFOUND);
    markers_unread();
    sc_end();
    return th_done("test_saveerr");
}
