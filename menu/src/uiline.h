/* menu/src/uiline.h -- the Folders view's text lines in the approved mockup's wording. BSD-3-Clause. */
#ifndef OM_UILINE_H
#define OM_UILINE_H
#include <stdint.h>
#include "gamesdb.h"
#include "libidx.h"
#include "sysid.h"
#include "uifont.h"

#define OM_SEP_DOT "  \xC2\xB7  "            /* "  ·  " */
#define OM_SEP_CRUMB "  \xE2\x80\xBA  "      /* "  ›  " */

void om_meta_line(const om_lib_entry *e, const om_game *g, const char *genre, const om_sysid *ip, char *out,
                  uint32_t cap);
/* A game's area codes in IP.BIN order J T U B K A E L (addendum 6): IP.BIN's area string when known, else
 * the region bits. */
void om_area_codes(const om_lib_entry *e, const om_game *g, const om_sysid *ip, char out[9]);
/* The one flag a game's row shows: its region sort group's area (libsort.h om_region_bits), so the list
 * never shows a flag the Region sort does not group it by */
char om_primary_area(const om_lib_entry *e, const om_game *g, const om_sysid *ip);
const char *om_area_name(char code);
/* path is om_browse_path's "/A/B" ("/" at the root) -> "Games  ›  A  ›  B", whole (the view marquees it). */
void om_crumb(const char *path, char *out, uint32_t cap);
/* "1 game", "12 games"; with no games, "N items" (folders only) or "empty". */
void om_count_line(uint32_t games, uint32_t items, char *out, uint32_t cap);
/* The view keeps that suffix fixed and whole at the right of the strip and marquees only the reason before
 * it when the line is too wide (addendum 3). */
const char *om_split_rc(const char *msg);

void om_load_meta(const om_lib_entry *e, const om_game *g, const char *genre, const om_sysid *ip, char *l1,
                  uint32_t cap1, char *l2, uint32_t cap2);
/* Returns the number of lines; never abbreviates. */
int om_title_wrap(const om_face *f, const char *s, int box_w, char *l1, uint32_t cap1, char *l2, uint32_t cap2);
#endif
