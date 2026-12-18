/* menu/host-tests/test_tripprobe.c -- the cheat trip marker at boot (app/sd.c om_sd_trip_probe, over fake_satiator.c):
 * the in-game reset leaves the working folder in /aether/trip after a trip (igrstub.c), and the menu finds the marker
 * there by a relative open; a boot in "/" or in a game's folder (a lid exit: the BIOS CD player, then the menu) finds
 * none, even with the marker on the card; the working folder is "/" afterwards in every case. BSD-3-Clause. */
#include <stdlib.h>
#include <sys/stat.h>
#include "th.h"
#include "sd.h"
#include "satiator.h"

const char *fake_cwd(void);
static uint32_t s_al[64];
static const char *al(const char *p) { strcpy((char *)s_al, p); return (const char *)s_al; }

static void mk(const char *root, const char *rel)
{
    char p[512];
    snprintf(p, sizeof p, "%s/%s", root, rel);
    mkdir(p, 0755);
}

static void put(const char *root, const char *rel)
{
    char p[512];
    FILE *f;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    f = fopen(p, "wb");
    fputs("x", f);
    fclose(f);
}

int main(void)
{
    char root[] = "/tmp/omsat_trip_XXXXXX";
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    mk(root, "aether");
    mk(root, "Games");
    mk(root, "Games/NiGHTS");
    CHECK_STR(OM_PATH_TRIP, "/aether/trip/AETHER.TRP");

    CHECK_INT(om_sd_trip_probe(), 0);                     /* no folder, no marker, in "/" */
    CHECK_STR(fake_cwd(), "/");
    mk(root, "aether/trip");
    CHECK_INT(s_chdir(al(OM_TRIP_DIR)), 0);               /* the folder without its marker */
    CHECK_INT(om_sd_trip_probe(), 0);
    CHECK_STR(fake_cwd(), "/");

    put(root, "aether/trip/AETHER.TRP");
    CHECK_INT(om_sd_trip_probe(), 0);                     /* an ordinary boot: "/" */
    CHECK_STR(fake_cwd(), "/");
    CHECK_INT(s_chdir(al("/Games/NiGHTS")), 0);           /* a lid exit's boot: the game's folder */
    CHECK_INT(om_sd_trip_probe(), 0);
    CHECK_STR(fake_cwd(), "/");
    CHECK_INT(s_chdir(al(OM_TRIP_DIR)), 0);               /* after a trip */
    CHECK_INT(om_sd_trip_probe(), 1);
    CHECK_STR(fake_cwd(), "/");
    CHECK_INT(om_sd_trip_probe(), 0);                     /* once: the next boot is an ordinary one */
    return th_done("test_tripprobe");
}
