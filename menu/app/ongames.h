/* menu/app/ongames.h -- no drive of our own: the helper's games as this console's library and its ONLINE.IDX. Pure C,
 * host-tested (test_ongames.c). BSD-3-Clause. */
#ifndef OM_ONGAMES_H
#define OM_ONGAMES_H
#include <stdint.h>
#include "gamesdb.h"
#include "libidx.h"
#include "sbc.h"

/* The games the helper can load here (SB_GAME_HERE), written to buf (4-aligned): the library's rows and names, which l
 * then points at, and after them ONLINE.IDX's lines (*idx, *idx_len). A row's key is db's alias of its title's first 16
 * characters (tools/omsat/discdb.py; db NULL: no keys). Returns how many, < 0 when cap is too small. */
int om_ongames(const sb_games_t *g, const om_gamesdb *db, uint8_t *buf, uint32_t cap, om_libidx *l, const char **idx,
               uint32_t *idx_len);
#endif
