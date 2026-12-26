/* menu/app/sd.h -- SD-card access through libsatiator (spec §2: <= 2 KB per call; HWF-22). Portable: host tests run
 * it over menu/host-tests/fake_satiator.c. BSD-3-Clause. */
#ifndef OM_SD_H
#define OM_SD_H
#include <stdint.h>
#include "sdwrite.h"
#define OM_PATH_GAMESDB  "/aether/GAMES.DB"
#define OM_PATH_ARTPAK   "/aether/ART.PAK"
#define OM_PATH_LIBIDX   "/aether/LIBRARY.IDX"
#define OM_PATH_LAUNCHER "/aether/LAUNCHER.BIN"
#define OM_PATH_LOADBG   "/aether/LOADBG.BIN"     /* the loading screen's background (SPEC §5.11) */
#define OM_PATH_VRTILES  "/aether/VRTILES.BIN"    /* the virtual root folders' tiles (SPEC §5.18) */
#define OM_PATH_CHEATPAK "/aether/CHEATS.PAK"     /* every game's cheats (SPEC §5.15) */
/* SAT_ETIMEDOUT is menu/lib/satiator/satiator.h's new (non-upstream) sentinel for exec_cmd's bounded-wait
 * cap expiring; this is the value an om_sd_* call (and om_satfs_root_fp/om_card_load) returns for that case. */
#define OM_SD_TIMEOUT (-120)
const char *om_sd_path(const char *p);
int om_sd_err(int fr);   /* libsatiator negative FRESULT -> -100 - FR_xxx (never collides with OM_E_*) */
int om_sd_size(const char *path, uint32_t *size);
int om_sd_exists(const char *path);   /* 1 when om_sd_size finds it, else 0 */
int om_sd_open(const char *path);
int om_sd_read_at(int fd, uint32_t off, void *dst, uint32_t len);
/* Only for an fd no other code reads or seeks. */
#define OM_SD_AT_NONE 0xFFFFFFFFu
int om_sd_read_seq(int fd, uint32_t *at, uint32_t off, void *dst, uint32_t len);
int om_sd_read_all(const char *path, void *dst, uint32_t cap, uint32_t *len);
#define OM_PATH_FAVS     "/aether/FAVS.TXT"
#define OM_PATH_RECENT   "/aether/RECENT.TXT"
#define OM_PATH_SETTINGS "/aether/SETTINGS.INI"
#define OM_PATH_ACTIVE   "/aether/SAVES/ACTIVE.TXT"  /* which game's saves BRAM holds (SPEC §5.17) */
#define OM_PATH_PERGAME  "/aether/PERGAME.INI"    /* per-game choices (SPEC §5.14) */
#define OM_PATH_PERGAME_BAK "/aether/PERGAME.BAK" /* a corrupt PERGAME.INI, kept before it is rewritten */
#define OM_TRIP_DIR      "/aether/trip"
#define OM_TRIP_MARK     "AETHER.TRP"
#define OM_PATH_TRIP     OM_TRIP_DIR "/" OM_TRIP_MARK
/* at boot, right after s_mode(s_api): 1 = the working folder holds the marker (a trip); either way the working folder
 * is "/" afterwards */
int om_sd_trip_probe(void);
#define OM_SD_NOFILE     (-104)          /* om_sd_err(-FR_NO_FILE): a file that is simply absent */
typedef om_sdw_src_fn om_sd_src_fn;
/* One buffer for one card call at a time: the write helpers' 2 KB, satfs.c's file starts. Never kept across a call of
 * either, and never the music's (its refill runs between a write's steps). 4-aligned */
#define OM_SD_SCRATCH (4096u + 4u)
extern uint32_t om_sd_scratch[OM_SD_SCRATCH / 4u];
extern om_sdw_gap_fn om_sd_gap;
extern uint32_t om_sd_gap_late;
int om_sd_write_file(const char *path, om_sd_src_fn src, void *ctx);
int om_sd_write_buf(const char *path, const void *data, uint32_t len);
int om_sd_replace(const char *path, const void *data, uint32_t len);
/* om_sd_replace into a folder that may not exist yet (/aether/SAVES on a card no game has launched from): dir is made
 * first, one level */
int om_sd_replace_in(const char *dir, const char *path, const void *data, uint32_t len);
#endif
