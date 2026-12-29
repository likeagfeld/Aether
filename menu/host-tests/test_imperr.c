/* menu/host-tests/test_imperr.c -- the import from Kai and Rings, and the list of what there is to import, with an
 * error at one command: what is said to be done is done. BSD-3-Clause. */
#include "savecard.h"
#include "impscan.h"
#include "pgsbak.h"

#define KAI   "../../SAVES/"
#define RINGS "../../satiator-saves/"

static void sources(void)
{
    wipe();
    on_card("MK-81088[U]", "OWN", 100, 5);
    on_card("_GENERAL", "SAKURA", 100, 6);
    on_card(KAI "BRAM/MK-81088[U]", "KAI_ONE", 200, 10);
    on_card(KAI "BRAM/MK-81088[U]", "KAI_TWO", 300, 11);
    on_card(KAI "BRAM/MK-81088[U]/02", "KAI_SLOT", 300, 12);
    on_card(KAI "BRAM/T-1229G[U]", "KAI_THREE", 300, 13);
    on_card(KAI "LATEST", "SAKURA", 120, 14);
    on_card(KAI "LATEST", "LATEST", 120, 15);
    on_card(RINGS "MK-81088", "RINGS_ONE", 400, 20);
    on_card(RINGS "MK-81088", "KAI_ONE", 200, 21);
    on_card(RINGS "[SLOT12]/T-1229G", "RINGS_HI", 400, 22);
}
#define EVERY_FILE "find . -type f -not -name IMPORT.TXT -exec cksum {} + | sort -k3"

static void imported_or_told(char kind)
{
    static char right[30000];
    char notice[OM_PGS_NOTICE];
    om_pgs_imp r;
    int k, commands = 1, silent = 0, stopped = 0;
    for (k = 0; k <= commands; k++) {
        sources();
        fault(kind, k, 0);
        om_pgs_import(&sc_env, &r, notice);
        if (!k) { commands = fake_cmd_n; CHECK_INT(r.rc, 0); CHECK(r.kai >= 4 && r.rings + r.alternates >= 2); }
        no_fault();
        if (!k) strcpy(right, card_says(EVERY_FILE));
        stopped += notice[0] != 0;
        silent += !notice[0] && strcmp(right, card_says(EVERY_FILE));
    }
    printf("import, '%c': %d commands, %d stopped, %d silent\n", kind ? kind : '*', commands, stopped, silent);
    CHECK_INT(silent, 0);
    CHECK(stopped > 0);
}

static void offered_or_told(void)
{
    static om_isc_row rows[20], right[20];
    static om_isc_name names[256];
    static uint32_t path[64], entry[80];
    uint32_t n, all = 0;
    int k, commands = 1, silent = 0;
    for (k = 0; k <= commands; k++) {
        int rc;
        sources();
        memset(rows, 0, sizeof rows);
        fault(0, k, 0);
        rc = om_isc_scan(rows, 20, &n, names, 256, path, entry, 0);
        if (!k) { commands = fake_cmd_n; all = n; memcpy(right, rows, sizeof rows); CHECK_INT(rc, 0); }
        no_fault();
        silent += !rc && (n != all || memcmp(right, rows, sizeof rows));
    }
    CHECK(all >= 3);
    CHECK_INT(silent, 0);
}

int main(void)
{
    sc_begin();
    offered_or_told();
    imported_or_told('d');
    imported_or_told(0);
    sc_end();
    return th_done("test_imperr");
}
