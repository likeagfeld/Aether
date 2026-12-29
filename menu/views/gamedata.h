/* menu/views/gamedata.h -- see gamedata.c. BSD-3-Clause. */
#ifndef OM_GAMEDATA_H
#define OM_GAMEDATA_H
#include <stdint.h>
#include "card.h"
#include "gameid.h"
#include "gamesdb.h"
#include "libidx.h"
#include "menuimg.h"
#include "plist.h"
#include "sysid.h"
#include "tree.h"

int game_lookup(const om_card *c, uint16_t idx, om_lib_entry *e, om_game *g);
uint32_t set_disc_count(const om_card *c, uint16_t idx);
void game_title(const om_card *c, uint16_t idx, const om_lib_entry *e, const om_game *g, char *out, uint32_t cap);
uint32_t set_last_disc(const om_card *c, uint16_t row);
uint16_t genre_id(const om_card *c, const char *name);
uint32_t visible_count(const om_plist *p);
void row_label(const om_card *c, const om_item *it, char *out, uint32_t cap);
int is_fav(const om_item *it);
extern char g_saves_gid[OM_GID_MAX];
extern uint8_t g_saves_slot;
void read_saves_held(void);
int compat_note(const om_card *c, const char *key, uint8_t area, const char **note, uint8_t *flags);
void gid_from_ip(const om_sysid *ip, char gid[OM_GID_MAX]);
const om_sysid *read_game_gid(const om_card *c, const om_lib_entry *e, uint16_t idx, char gid[OM_GID_MAX]);
int16_t genre_rank_of(const om_card *c);
const char *genre_name_at(const om_card *c, int16_t rank);
#endif
