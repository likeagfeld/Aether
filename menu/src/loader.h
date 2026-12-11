/* menu/src/loader.h -- which loader boots a game. BSD-3-Clause. */
#ifndef OM_LOADER_H
#define OM_LOADER_H
#include <stdint.h>
#include "gamesdb.h"

#define OM_CWX_AVAILABLE 1   /* the launcher has the CWX boot (D-CWX: Kai's self-loader, no S5 dependency) */

enum { OM_LWHY_USER, OM_LWHY_GLOBAL, OM_LWHY_DB, OM_LWHY_DEFAULT, OM_LWHY_NOCWX, OM_LWHY_SET, OM_LWHY_ROOM };
#define OM_LH_SET 4u
uint8_t om_loader_set_hint(uint8_t db_hint, int in_set);   /* OM_LH_SET for OM_LH_NONE in a set, else db_hint */
typedef struct { uint8_t loader, why, bad; } om_loader_choice;   /* bad: the database says both loaders fail */
/* per_game / global: OM_LDR_* (settings.h), OM_LDR_AUTO = no choice; db_hint: OM_LH_* */
om_loader_choice om_loader_pick(uint8_t per_game, uint8_t global, uint8_t db_hint, int cwx_available);
const char *om_loader_why(const om_loader_choice *c);   /* "CWX (auto)", "JHL (database)", "JHL (your choice)" ... */
/* Auto as what auto_pick (om_loader_pick with per_game Auto) resolves to, and why unless it is the plain
 * default: "Auto (CWX)", "Auto (JHL, database)", "Auto (CWX, settings)", "Auto (CWX, database: may fail)". */
const char *om_loader_panel(uint8_t per_game, const om_loader_choice *auto_pick, char *buf, uint32_t cap);
uint8_t om_loader_db_hint(const om_gamesdb *db, int db_ok, const char *key, uint8_t disc_region_bits);
int om_igr_want(int global_on, uint8_t per_game, uint8_t compat_flags);
/* A room's game (room != 0) arms the reset whatever the settings say -- the no-reset return keeps the call
 * up -- unless OM_CF_NOIGR, and never runs cheats; otherwise om_igr_want / om_ch_want. */
int om_launch_igr(int room, int global_on, uint8_t per_game, uint8_t compat_flags);
int om_launch_cheats(int room, int global_on, uint8_t per_game);
const char *om_igr_panel(uint8_t per_game, int global_on, uint8_t compat_flags, char *buf, uint32_t cap);
int om_saves_want(int global_on, uint8_t per_game, int savetool);
/* For tools GAMES.DB does not know; the card's own matches carry OM_CF_SAVETOOL. */
int om_savetool_ip(const char *product, const char *title);
#endif
