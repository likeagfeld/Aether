/* menu/host-tests/test_svmgrerr.c -- Manage saves when the card or the backup library answers with an error, once. The
 * session is one from before ACTIVE.TXT listed versions: svmgr.c takes one with a list for another menu's. BSD-3-Clause. */
#include "savecard.h"
#include "svmgr.h"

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

/* three archives, the third the current set; Manage saves deletes ONE from it with `rc` at one command */
static void archives(void)
{
    static const char *const generation[] = { SET "/G000/G00001", SET "/G000/G00002", SET "/G000/G00003" };
    char done[80];
    uint32_t i;
    wipe();
    for (i = 0; i < 3; i++) {
        on_card(generation[i], "ONE", 200, 10 + i);
        on_card(generation[i], "TWO", 300, 20 + i);
        snprintf(done, sizeof done, "SAVES/%s/" OM_GEN_DONE, generation[i]);
        sc_file(done, "", 0);
    }
}
#define EVERY_FILE "find . -type f -exec cksum {} + | sort -k3"

/* every line of `before` is in `now` */
static int all_there(const char *before, const char *now)
{
    char line[300];
    const char *end;
    for (; (end = strchr(before, '\n')) != 0; before = end + 1) {
        snprintf(line, sizeof line, "%.*s", (int)(end - before + 1), before);
        if (!strstr(now, line)) return 0;
    }
    return 1;
}

static void deleted_from_the_card(char kind, int rc)
{
    static char before[60000];
    int k, commands = 1, changed = 0, untrue = 0, refused = 0;
    for (k = 0; k <= commands; k++) {
        const om_sv_item *x;
        int answer;
        archives();
        strcpy(before, card_says(EVERY_FILE));
        CHECK_INT(manage(GAME), 0);
        x = listed(OM_SV_SD, "ONE");
        CHECK(x != 0);
        if (!x) return;
        fake_fault_rc = rc;
        fault(kind, k, 0);
        answer = om_sv_delete(&v, x);
        if (!k) { commands = fake_cmd_n; CHECK_INT(answer, 0); }
        no_fault();
        changed += !all_there(before, card_says(EVERY_FILE));
        refused += answer != 0;
        CHECK_INT(manage(GAME), 0);
        untrue += (!answer && listed(OM_SV_SD, "ONE")) || !listed(OM_SV_SD, "TWO");
    }
    CHECK_INT(changed, 0);
    CHECK_INT(untrue, 0);
    CHECK(refused > 0);
    fake_fault_rc = -FR_DISK_ERR;
}

/* a list with a save missing is an error, not a list */
static void lists(int dev)
{
    int k, commands = 1, whole = 0, short_ones = 0;
    for (k = 0; k <= commands; k++) {
        int rc;
        archives();
        in_memory("ONE", 200, 12);
        CHECK_INT(manage(GAME), 0);
        fault(0, k, 0);
        rc = om_sv_list(&v, dev);
        if (!k) { commands = fake_cmd_n; whole = (int)v.n; CHECK_INT(rc, 0); }
        no_fault();
        short_ones += !rc && (int)v.n != whole;
    }
    CHECK(whole > 0);
    CHECK_INT(short_ones, 0);
}

/* a journal that can't be asked for counts as one: nothing is deleted while a swap may be unfinished */
static void journal_unasked(void)
{
    archives();
    sc_file("SAVES/JOURNAL.TXT", "x", 1);
    fault('s', 1, 0);
    manage(GAME);
    no_fault();
    CHECK(v.journal);
}

int main(void)
{
    sc_begin();
    replaced_with_a_copy(OM_BUP_NON);
    replaced_with_a_copy(OM_BUP_NOTFOUND);
    markers_unread();
    deleted_from_the_card('d', -FR_DISK_ERR);
    deleted_from_the_card('d', -FR_NOT_READY);
    deleted_from_the_card('d', SAT_ETIMEDOUT);
    deleted_from_the_card(0, -FR_DISK_ERR);
    fake_dir_end = -FR_NO_FILE;                         /* as fakesat.c ends a folder */
    deleted_from_the_card('d', -FR_DISK_ERR);
    fake_dir_end = 0;
    lists(OM_SV_SD);
    lists(OM_SV_CON);
    journal_unasked();
    sc_end();
    return th_done("test_svmgrerr");
}
