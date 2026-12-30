/* menu/host-tests/test_saveerr.c -- the save swap when the card or the backup library answers with an error, once:
 * nothing is overwritten or left out without a word. test_svmgrerr.c has Manage saves. BSD-3-Clause. */
#include <unistd.h>
#include "savecard.h"
#include "pgsbak.h"
#include "pgsutil.h"

static om_pgs_result r;
static int launch(const char *game) { return om_pgs_run(&sc_env, 1, 0, game, &r); }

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

/* an import written wrong into the memory `times` times: this launch or the next brings it, whole */
static void import_written_wrong(int times)
{
    int broken;
    import_waiting_with("");
    fake_bram_spoil = times;
    CHECK_INT(launch(GAME) != 0, times > 1);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(memory_date("IMPORTED"), 500);
    CHECK(!memcmp(fake_bram_data(fake_bram_find("IMPORTED"), &broken), sc_bytes(300, 500), 300));
}

/* whose saves the memory holds is asked once more or the launch stops: Kai's are left alone, ours are not called his */
static void kais_memory(char kind, int code)
{
    int kai, k, commands = 1, wrong = 0;
    fake_fault_lib = code;
    for (kai = 0; kai < 2; kai++)
        for (k = 0; k <= commands; k++) {
            import_waiting();
            if (kai) in_memory(OM_PGS_KAI_MARKER, 100, 1);
            fault(kind, k, 0);
            launch(GAME);
            if (!k) { commands = fake_cmd_n; CHECK_INT(r.paused, kai); }
            no_fault();
            wrong += !r.rc && r.paused != kai;
        }
    CHECK_INT(wrong, 0);
    fake_fault_lib = OM_BUP_NON;
}

/* our marker not found, once, and ACTIVE.TXT empty: the memory is not taken for the general set */
static void own_marker_missed(void)
{
    int k, reads = 1, silent = 0;
    fake_fault_lib = OM_BUP_NOTFOUND;
    for (k = 0; k <= reads; k++) {
        import_waiting();
        sc_file("SAVES/ACTIVE.TXT", "", 0);
        fault('R', k, 0);
        launch(OTHER);
        if (!k) { reads = fake_cmd_n; CHECK_INT(r.foreign, 1); }
        no_fault();
        silent += !r.rc && !r.notice[0];
    }
    CHECK_INT(silent, 0);
    fake_fault_lib = OM_BUP_NON;
}

/* --- a card that fails --------------------------------------------------------------------------------------------- */
/* the memory is the other game's; GAME's current set is its third archive, with an import waiting in it */
static void newest_of_three(void)
{
    static const char *const generation[] = { SET "/G000/G00001", SET "/G000/G00002", SET "/G000/G00003" };
    char done[80];
    uint32_t i;
    wipe();
    in_memory("OTHERS", 150, 700);
    session_of(OTHER, "R\n");
    for (i = 0; i < 3; i++) {
        on_card(generation[i], "PLAYED", 200, 1000 + i);
        snprintf(done, sizeof done, "SAVES/%s/" OM_GEN_DONE, generation[i]);
        sc_file(done, "", 0);
    }
    on_card(generation[2], "IMPORTED", 300, 500);
}

/* one save of the next game written wrong twice: the swap is undone, and the memory is as before */
static void next_set_written_wrong(void)
{
    newest_of_three();
    fake_bram_spoil = 2;
    CHECK(launch(GAME) != 0);
    CHECK_INT(r.undone, 1);
    CHECK_INT(r.foreign, 0);
    CHECK_INT(memory_date("OTHERS"), 700);
    CHECK(fake_bram_find("PLAYED") < 0 && fake_bram_find("IMPORTED") < 0);
}

/* the memory's and GAME's current set's records */
static const char *saves_now(void)
{
    static char text[4000];
    static om_gen_scr scratch;
    char dir[] = "/aether/SAVES/" SET, current[100], command[300];
    uint32_t generation;
    int i, n = 0, broken;
    for (i = 0; i < fake_bram_count(); i++) {
        const om_bup_dir *d = fake_bram_dir(i);
        if (om_pgs_reserved(d->name)) continue;
        n += snprintf(text + n, sizeof text - (size_t)n, "%.11s %u", d->name, (unsigned)d->date);
        fake_bram_data(i, &broken);
        n += snprintf(text + n, sizeof text - (size_t)n, broken ? " damaged\n" : "\n");
    }
    om_gen_cur(dir, current, &generation, &scratch);
    snprintf(command, sizeof command, "cd '%s%s' 2>/dev/null && find . -name '*.BUP' -exec cksum {} + | sort", sc_root, current);
    snprintf(text + n, sizeof text - (size_t)n, "%s", card_says(command));
    return text;
}

/* from setup() to `game` with an error at one command: the saves are as without it, or the player is told */
static void told_or_the_same(void (*setup)(void), const char *game, char kind, int rc, int code)
{
    static char right[4000];
    char notice[OM_PGS_NOTICE];
    int k, commands = 1, silent = 0, stopped = 0;
    fake_fault_rc = rc;
    fake_fault_lib = code;
    for (k = 0; k <= commands; k++) {
        setup();
        fault(kind, k, 0);
        launch(game);
        if (!k) { commands = fake_cmd_n; CHECK_INT(r.rc, 0); strcpy(notice, r.notice); }
        no_fault();
        if (!k) strcpy(right, saves_now());
        stopped += r.rc != 0;
        silent += !r.rc && !strcmp(r.notice, notice) && !r.bak_notice[0] && strcmp(right, saves_now());
    }
    printf("%s, '%c' %d/%d: %d commands, %d launches stopped, %d silent\n", game, kind ? kind : '*', rc, code, commands,
           stopped, silent);
    CHECK_INT(silent, 0);
    CHECK(stopped > 0);
    fake_fault_rc = -FR_DISK_ERR;
    fake_fault_lib = OM_BUP_NON;
}

/* a cut-off alternate while the session has no list: neither read past its end nor counted as a version */
static void short_alternate(void)
{
    uint8_t header[OM_BUP_HDR];
    om_bup_dir d;
    uint32_t id;
    memset(&d, 0, sizeof d);
    strcpy(d.name, "PLAYED");
    d.datasize = 200;
    CHECK_INT(om_bup_encode_hdr(&d, header), 0);
    import_waiting_with("");
    sc_file("SAVES/" SET "/ALT/CUT.BUP", header, sizeof header - 1);
    CHECK_INT(file_version(header, sizeof header - 1, &id), 0);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(memory_date("PLAYED"), 2000);
    CHECK_INT(memory_date("IMPORTED"), 500);
}

/* --- a save the library calls damaged ------------------------------------------------------------------------------- */
/* the card has all of the memory but the save made since */
static void new_save(void)
{
    char loaded[40];
    wipe();
    in_memory("OLD", 200, 1000);
    in_memory("NEW", 250, 2000);
    snprintf(loaded, sizeof loaded, "R %08X\n", version("OLD", 200, 1000));
    session_of(GAME, loaded);
    on_card(SET, "OLD", 200, 1000);
}

/* `code` once at a read of a launch to another game: the save stays in the console or is on the card */
static void good_save_called(int code)
{
    char sum[60];
    int k, reads = 1, lost = 0, said = 0;
    new_save();
    CHECK_INT(launch(OTHER), 0);
    snprintf(sum, sizeof sum, "%s", card_says("cat MK-81088*/G000/G00001/NEW.BUP | cksum"));
    CHECK(strstr(sum, " 314") != 0);
    for (k = 0; k <= reads; k++) {
        new_save();
        fake_fault_lib = code;
        fault('R', k, 0);
        launch(OTHER);
        if (!k) reads = fake_cmd_n;
        no_fault();
        said += r.rc && !strcmp(r.line, "SAVES: NOT READ CLEARLY, LAUNCH AGAIN");
        lost += memory_date("NEW") != 2000 && strcmp(sum, card_says("cat $(find . -name 'NEW*.BUP') </dev/null | cksum"));
    }
    CHECK_INT(lost, 0);
    CHECK(said > 0);
    fake_fault_lib = OM_BUP_NON;
}

static void damaged_played(void)
{
    import_waiting();
    fake_bram_tear("PLAYED");
}
#define IMAGES "find _QUARANTINE/DAMAGED -name MEMORY.BKR -size 32768c 2>/dev/null | wc -l"

/* a damaged save blocks nothing, and goes only with an image of the memory on the card */
static void really_damaged(void)
{
    damaged_played();
    CHECK_INT(launch(OTHER), 0);
    CHECK_STR(r.notice, GAME ": DAMAGED SAVE IN CONSOLE MEMORY, KEPT THE CARD COPY");
    CHECK_INT(atoi(card_says(IMAGES)), 1);
    CHECK(fake_bram_find("PLAYED") < 0);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(memory_date("PLAYED"), 1000);
    CHECK_INT(atoi(card_says(IMAGES)), 1);
    damaged_played();
    CHECK_INT(launch(GAME), 0);                         /* the same game: the card's copy over the damaged one */
    CHECK_STR(r.notice, GAME ": DAMAGED SAVE IN CONSOLE MEMORY, KEPT THE CARD COPY");
    CHECK_INT(atoi(card_says(IMAGES)), 1);
    CHECK_INT(memory_date("PLAYED"), 1000);
}

/* no image, nothing deleted: every launch that ends without the damaged save has one on the card */
static void no_image_nothing_deleted(const char *game)
{
    int k, commands = 1, gone = 0;
    for (k = 0; k <= commands; k++) {
        damaged_played();
        fault(0, k, 0);
        launch(game);
        if (!k) commands = fake_cmd_n;
        no_fault();
        gone += (fake_bram_find("PLAYED") < 0 || memory_date("PLAYED")) && !atoi(card_says(IMAGES));
    }
    CHECK_INT(gone, 0);
}

/* --- the backup of the memory -------------------------------------------------------------------------------------- */
static om_pgs_bak backup;
static char backup_notice[OM_PGS_MSG];
static void back_up(int k, int more)
{
    wipe();
    in_memory("ONE", 900, 10);
    in_memory("TWO", 3001, 20);
    session_of(GAME, "");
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
    for (more = code != OM_BUP_BROKEN && code != OM_BUP_NOTFOUND; more >= 0; more--)     /* staying: it is damaged */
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

int main(void)
{
    sc_begin();
    a_library_error_is_no_verdict();
    import_with(OM_BUP_BROKEN);
    import_with(OM_BUP_NOTFOUND);
    import_written_wrong(1);
    import_written_wrong(2);
    next_set_written_wrong();
    kais_memory('R', OM_BUP_NON);
    kais_memory('R', OM_BUP_NOTFOUND);
    kais_memory('L', OM_BUP_NON);
    own_marker_missed();
    good_save_called(OM_BUP_BROKEN);
    good_save_called(OM_BUP_NOTFOUND);
    really_damaged();
    short_alternate();
    no_image_nothing_deleted(OTHER);
    no_image_nothing_deleted(GAME);
    told_or_the_same(newest_of_three, GAME, 'd', -FR_DISK_ERR, OM_BUP_NON);
    told_or_the_same(import_waiting, OTHER, 'd', -FR_NOT_READY, OM_BUP_NON);
    told_or_the_same(newest_of_three, GAME, 0, -FR_DISK_ERR, OM_BUP_NON);
    told_or_the_same(newest_of_three, GAME, 0, SAT_ETIMEDOUT, OM_BUP_BROKEN);
    told_or_the_same(newest_of_three, GAME, 0, -FR_NOT_READY, OM_BUP_NOTFOUND);
    told_or_the_same(import_waiting, OTHER, 0, -FR_DISK_ERR, OM_BUP_NON);
    told_or_the_same(import_waiting, OTHER, 0, SAT_ETIMEDOUT, OM_BUP_BROKEN);
    told_or_the_same(import_waiting, OTHER, 0, -FR_NOT_READY, OM_BUP_NOTFOUND);
    told_or_the_same(import_waiting, GAME, 0, -FR_DISK_ERR, OM_BUP_NON);
    told_or_the_same(import_waiting, GAME, 0, SAT_ETIMEDOUT, OM_BUP_BROKEN);
    told_or_the_same(import_waiting, GAME, 0, -FR_NOT_READY, OM_BUP_NOTFOUND);
    backup_with(OM_BUP_NON);
    backup_with(OM_BUP_NOMATCH);
    backup_with(OM_BUP_BROKEN);
    backup_with(OM_BUP_NOTFOUND);
    sc_end();
    return th_done("test_saveerr");
}
