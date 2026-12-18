/* menu/host-tests/test_ptrip.c -- DIAG.BIN's part of the cheat trip marker (menu/pop/ptrip.c, 0.2) over the real sd.c
 * and sdwrite.c on fake_satiator.c: the marker made when absent (and left alone when there); after a trip the notice
 * (one line, or the name's line and the reason's) and cheat_trip=1 in the game's PERGAME.INI section, a new section
 * named; the last game not known (om_ptrip's lookup is the menu's own calls: hardware/Mednafen): the generic notice and no write; a corrupt PERGAME.INI: the notice only. BSD-3-Clause. */
#include <stdlib.h>
#include <sys/stat.h>
#include "th.h"
#include "popabi.h"
#include "sd.h"

void om_ptrip_apply(const om_pop_setup_req *q, const char *gid, const char *title);
static uint32_t arena[40000 / 4];
static char root[] = "/tmp/omsat_ptrip_XXXXXX";

static long slurp(const char *rel, char *out, long cap)
{
    char p[512];
    FILE *f;
    long n;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    if (!(f = fopen(p, "rb"))) return -1;
    n = (long)fread(out, 1, (size_t)cap - 1, f);
    fclose(f);
    out[n] = 0;
    return n;
}

static void put(const char *rel, const char *s)
{
    char p[512];
    FILE *f;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    f = fopen(p, "wb");
    fputs(s, f);
    fclose(f);
}

static void run(uint8_t trip, const char *gid, const char *title, char *msg)
{
    om_pop_setup_req q;
    memset(&q, 0, sizeof q);
    memset(msg, 0, OM_POP_TRIP_MSG);
    q.arena = (uint8_t *)arena; q.arena_cap = sizeof arena;
    q.trip = trip; q.trip_msg = msg;
    om_ptrip_apply(&q, gid, title);
}

int main(void)
{
    char p[600], got[4096], msg[OM_POP_TRIP_MSG];
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(p, sizeof p, "%s/aether", root);
    mkdir(p, 0755);

    run(0, "", "", msg);                                   /* an ordinary boot on a card without the marker */
    CHECK(slurp("aether/trip/AETHER.TRP", got, sizeof got) > 20);
    CHECK_INT(msg[0], 0);
    CHECK_INT(slurp("aether/PERGAME.INI", got, sizeof got), -1);
    put("aether/trip/AETHER.TRP", "mine");                 /* there: left alone */
    run(0, "", "", msg);
    CHECK(slurp("aether/trip/AETHER.TRP", got, sizeof got) == 4 && !strcmp(got, "mine"));

    run(1, "T-1G@J", "Zwei!!", msg);                       /* a trip, the game known, a short name: one line */
    CHECK_STR(msg, "Cheats stopped in Zwei!!: the game used their memory.");
    CHECK_INT(msg[OM_POP_TRIP_LINE], 0);
    CHECK(slurp("aether/PERGAME.INI", got, sizeof got) > 0);
    CHECK_STR(got, "[T-1G@J]\ntitle=Zwei!!\ncheat_trip=1\n");

    run(1, "MK-81803@U", "Burning Rangers (USA) Special Edition", msg);   /* a long name: two lines */
    CHECK_STR(msg, "Cheats stopped in Burning Rangers (USA) Special Edition");
    CHECK_STR(msg + OM_POP_TRIP_LINE, "The game used their memory.");
    CHECK(slurp("aether/PERGAME.INI", got, sizeof got) > 0);
    CHECK_STR(got, "[T-1G@J]\ntitle=Zwei!!\ncheat_trip=1\n"
                   "[MK-81803@U]\ntitle=Burning Rangers (USA) Special Edition\ncheat_trip=1\n");

    put("aether/PERGAME.INI", "[MK-81020@U]\ntitle=Mine\nigr=off\n");   /* a section of its own: kept, its name too */
    run(1, "MK-81020@U", "NiGHTS", msg);
    slurp("aether/PERGAME.INI", got, sizeof got);
    CHECK_STR(got, "[MK-81020@U]\ntitle=Mine\nigr=off\ncheat_trip=1\n");

    put("aether/PERGAME.INI", "[A@J]\n");
    run(1, "", "", msg);                                   /* the last game not known: generic, nothing written */
    CHECK_STR(msg, "Cheats stopped last game: the game used their memory.");
    slurp("aether/PERGAME.INI", got, sizeof got);
    CHECK_STR(got, "[A@J]\n");

    {   /* a corrupt file (an embedded NUL): the notice, no write */
        FILE *f;
        snprintf(p, sizeof p, "%s/aether/PERGAME.INI", root);
        f = fopen(p, "wb");
        fwrite("[A@J]\n\0x\n", 1, 9, f);
        fclose(f);
        run(1, "A@J", "A", msg);
        CHECK_STR(msg, "Cheats stopped in A: the game used their memory.");
        CHECK_INT(slurp("aether/PERGAME.INI", got, sizeof got), 9);
    }
    return th_done("test_ptrip");
}
