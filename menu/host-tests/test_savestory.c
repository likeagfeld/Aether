/* menu/host-tests/test_savestory.c -- a player's days with the save swap, launch by launch: which save the game finds,
 * and what is said. BSD-3-Clause. */
#include "savecard.h"
#include "svmgr.h"
#include "uifont.h"

static om_pgs_result r;
static int launch(const char *game) { return om_pgs_run(&sc_env, 1, 0, game, &r); }
static int launch_with_saves_off(void) { return om_pgs_run(&sc_env, 0, 0, GAME, &r); }
/* the game writes a save over the one it has */
static void play(const char *name, uint32_t size, uint32_t date)
{
    fake_bram_del(name);
    in_memory(name, size, date);
}

#define PUT_BACK "GENERAL SAVES PUT BACK FROM THE CARD.   DELETE: MANAGE SAVES, CARD"

/* a notice on both screens: two lines of 166 px broken at a space (lstep.c wrap), and rows of 40 characters */
static int fits(const char *notice)
{
    char line[OM_PGS_NOTICE];
    size_t k, cut = 0;
    strcpy(line, notice);
    for (k = 1; notice[k]; k++) {
        line[k] = 0;
        if (notice[k] == ' ' && om_uf_width(&om_face_small, line) <= 166) cut = k;
        line[k] = notice[k];
    }
    return (strlen(notice) <= 40 || notice[39] == ' ') && om_uf_width(&om_face_small, notice + cut + 1) <= 166;
}

/* --- a record whose head is spoiled ------------------------------------------------------------------------------- */
static void one_good_one_bad(void (*spoil)(const char *))
{
    wipe();
    CHECK_INT(launch(GAME), 0);
    in_memory("GOOD", 300, 100);
    in_memory("BAD", 100, 200);
    spoil("BAD");
}

static void nonsense_size(void)
{
    int before;
    one_good_one_bad(fake_bram_bad_size);
    before = fake_bram_count();
    CHECK_INT(launch(GAME), 0);
    CHECK_STR(r.notice, GAME ": DAMAGED SAVE IN CONSOLE MEMORY, NO COPY ON THE CARD");
    CHECK_INT(fake_bram_count(), before);
    CHECK_INT(launch(OTHER), 0);
    CHECK_STR(r.notice, GAME ": DAMAGED SAVE IN CONSOLE MEMORY, NO COPY ON THE CARD");
    CHECK_INT(atoi(card_says("find _QUARANTINE/DAMAGED -name MEMORY.BKR | wc -l")), 1);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(memory_date("GOOD"), 100);
    CHECK_STR(r.notice, "");
}

static int holds(const char bytes[4])
{
    int i, n = 0;
    for (i = 0; i < fake_bram_count(); i++) n += !memcmp(fake_bram_dir(i)->name, bytes, 4);
    return n == 1;
}

static void bad_tail_and_size(const char *name) { fake_bram_bad_size(name); fake_bram_bad_tail(name); }

/* it stays in the console, whatever is loaded around it */
static void nonsense_name(void (*spoil)(const char *), const char bytes[4])
{
    static const char *const game[] = { GAME, OTHER, GAME, GAME };
    uint32_t i;
    CHECK(fits("SAVE WITH A BAD NAME IN CONSOLE MEMORY: LEFT THERE, NOT COPIED"));
    one_good_one_bad(spoil);
    for (i = 0; i < 4; i++) {
        CHECK_INT(launch(game[i]), 0);
        CHECK_STR(r.notice, "SAVE WITH A BAD NAME IN CONSOLE MEMORY: LEFT THERE, NOT COPIED");
        CHECK_INT(memory_date("GOOD"), strcmp(game[i], GAME) ? 0 : 100);
        CHECK(holds(bytes));
    }
}

/* a cut left two records of one name: the library reaches the first only. The other goes with an image */
static void two_of_one_name(void)
{
    wipe();
    CHECK_INT(launch(GAME), 0);
    in_memory("OPTIONS", 300, 100);
    in_memory("OPTIONS", 200, 200);
    CHECK_INT(launch(OTHER), 0);
    CHECK(strstr(r.notice, "DAMAGED SAVE IN CONSOLE MEMORY") != 0);
    CHECK_INT(atoi(card_says("find _QUARANTINE/DAMAGED -name MEMORY.BKR | wc -l")), 1);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(memory_date("OPTIONS"), 100);
    CHECK_INT(fake_bram_count(), 2);
}

/* --- a game's first days ------------------------------------------------------------------------------------------ */
/* An old save of the game among the general ones; its first launch with saves of its own, a newer save, once with saves
 * off, and back. `cut`: the power goes at that change of the first launch, and the game is started again. */
static void newest_after_general(int cut)
{
    wipe();
    in_memory("PROGRESS", 300, 100);
    fake_mut_n = 0;
    fake_mut_cut = cut;
    launch(GAME);
    fake_mut_cut = -1;
    if (fake_dead) {
        fake_reboot();
        CHECK_INT(launch(GAME), 0);
    }
    CHECK(fake_bram_find("PROGRESS") < 0);
    play("PROGRESS", 300, 200);
    CHECK_INT(launch_with_saves_off(), 0);
    CHECK_INT(memory_date("PROGRESS"), 100);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(memory_date("PROGRESS"), 200);
    CHECK_STR(r.notice, "");
}

static void first_days(void)
{
    int k, changes;
    newest_after_general(-1);
    newest_after_general(100000);
    changes = fake_mut_n;
    CHECK(changes > 5);
    for (k = 1; k <= changes && k <= 60; k++) newest_after_general(k);
}

/* --- the general saves and an empty console ----------------------------------------------------------------------- */
/* a session with the general saves; then `gone` are not in the console any more, and it may have a save from elsewhere */
static void general_session(const char *gone_a, const char *gone_b, const char *from_elsewhere)
{
    wipe();
    in_memory("OLDGAME", 300, 100);
    in_memory("OTHERGAME", 200, 110);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(launch_with_saves_off(), 0);
    CHECK_INT(memory_date("OLDGAME"), 100);
    if (gone_a) fake_bram_del(gone_a);
    if (gone_b) fake_bram_del(gone_b);
    if (from_elsewhere) in_memory(from_elsewhere, 100, 500);
    CHECK_INT(launch(GAME), 0);
    CHECK_STR(r.more[0], "");
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(launch(OTHER), 0);
    CHECK_STR(r.more[0], "");
    CHECK_INT(launch_with_saves_off(), 0);
}

static void empty_console(void)
{
    general_session("OLDGAME", "OTHERGAME", 0);         /* the battery, or a player who deleted all: they come back */
    CHECK_INT(memory_date("OLDGAME"), 100);
    CHECK_INT(memory_date("OTHERGAME"), 110);
    CHECK_STR(r.more[0], PUT_BACK);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(launch_with_saves_off(), 0);
    CHECK_STR(r.more[0], "");                           /* once */
    general_session("OLDGAME", "OTHERGAME", "HISGAME"); /* another console: its save joins them */
    CHECK_INT(memory_date("OLDGAME"), 100);
    CHECK_INT(memory_date("OTHERGAME"), 110);
    CHECK_INT(memory_date("HISGAME"), 500);
    general_session("OLDGAME", "OTHERGAME", "OLDGAME"); /* one with the same game: its own save of it counts */
    CHECK_INT(memory_date("OLDGAME"), 500);
    CHECK_INT(memory_date("OTHERGAME"), 110);
    general_session("OLDGAME", 0, 0);                   /* the other one is as it was left: this one was deleted */
    CHECK_INT(memory_date("OLDGAME"), 0);
    CHECK_INT(memory_date("OTHERGAME"), 110);
    CHECK_STR(r.more[0], "");
    fake_bram_del("OTHERGAME");                         /* a new game that starts with the general saves */
    CHECK_INT(om_pgs_run(&sc_env, 2, 0, "T-7001H@U", &r), 0);
    CHECK_INT(memory_date("OTHERGAME"), 110);
    CHECK_STR(r.more[0], PUT_BACK);
    CHECK(fits(PUT_BACK));
}

/* --- a newer save among the general ones ------------------------------------------------------------------------- */
#define NEWER "GENERAL SAVES MAY HAVE A NEWER SAVE OF  THIS GAME, ITS OWN WAS LOADED"
/* the game's own save, then one with saves off dated `date`, and the game with its own again */
static void saves_off_between(uint32_t date)
{
    wipe();
    CHECK_INT(launch(GAME), 0);
    in_memory("PROGRESS", 300, 200);
    CHECK_INT(launch(OTHER), 0);
    CHECK_INT(launch_with_saves_off(), 0);
    in_memory("PROGRESS", 300, date);
    in_memory("ANOTHER", 100, 900);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(memory_date("PROGRESS"), 200);
    CHECK_STR(r.notice, "");
}

static void newer_among_general(void)
{
    CHECK(fits(NEWER));
    saves_off_between(300);
    CHECK_STR(r.more[0], NEWER);
    CHECK_INT(launch(GAME), 0);
    CHECK_STR(r.more[0], "");
    CHECK_INT(launch(OTHER), 0);
    CHECK_STR(r.more[0], "");
    CHECK_INT(launch(GAME), 0);
    CHECK_STR(r.more[0], "");                           /* not from the general saves */
    saves_off_between(100);
    CHECK_STR(r.more[0], "");
}

/* --- general saves that don't fit --------------------------------------------------------------------------------- */
static uint32_t big[(OM_BUP_HDR + 0x10000u) / 4];
static om_sv_item items[50];
static om_sv v;

static void delete_general(const char *name)
{
    static uint32_t folder[2];
    uint32_t i;
    strcpy((char *)folder, "/aether");
    s_chdir((const char *)folder);
    CHECK_INT(om_sv_open(&v, &sc_env, "", (uint8_t *)big, sizeof big, items, 50, ""), 0);
    CHECK_INT(om_sv_set_folder(&v, "_GENERAL"), 0);
    CHECK_INT(om_sv_list(&v, OM_SV_SD), 0);
    for (i = 0; i < v.n && strncmp(v.it[i].d.name, name, 11); i++) ;
    CHECK(i < v.n);
    if (i < v.n) CHECK_INT(om_sv_delete(&v, &v.it[i]), 0);
}

/* two consoles' general saves: more than 32 KB. Manage saves makes the room, with the game's saves in the console */
static void general_saves_too_big(void)
{
    wipe();
    in_memory("OLDGAME", 17000, 100);
    CHECK_INT(launch(GAME), 0);
    CHECK_INT(launch_with_saves_off(), 0);
    fake_bram_del("OLDGAME");
    in_memory("HISGAME", 15000, 200);
    CHECK_INT(launch(GAME), 0);
    CHECK(launch_with_saves_off() != 0);
    CHECK(strstr(r.line, "DO NOT FIT") != 0);
    CHECK_INT(r.general_full, 1);
    delete_general("OLDGAME");
    CHECK_INT(launch_with_saves_off(), 0);
    CHECK_INT(memory_date("HISGAME"), 200);
    CHECK_INT(memory_date("OLDGAME"), 0);
    CHECK_STR(r.more[0], "");                           /* it was deleted, for good */
    wipe();
    in_memory("OTHERS", 2000, 1);
    on_card(SET, "ONE", 17000, 1);
    on_card(SET, "TWO", 17000, 1);
    CHECK(launch(GAME) != 0);
    CHECK(strstr(r.line, "DO NOT FIT") != 0);
    CHECK_INT(r.general_full, 0);
}

int main(void)
{
    sc_begin();
    nonsense_size();
    nonsense_name(fake_bram_bad_name, "\x83\x91" "D");
    nonsense_name(fake_bram_bad_tail, "B\0\0X");
    nonsense_name(bad_tail_and_size, "B\0\0X");
    two_of_one_name();
    first_days();
    empty_console();
    general_saves_too_big();
    newer_among_general();
    sc_end();
    return th_done("test_savestory");
}
