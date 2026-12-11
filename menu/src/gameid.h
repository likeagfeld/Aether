/* menu/src/gameid.h -- the game id. BSD-3-Clause. */
#ifndef OM_GAMEID_H
#define OM_GAMEID_H
#include <stdint.h>
#define OM_GID_PRODUCT 10u
#define OM_GID_AREAS    8u
#define OM_GID_MAX     20                     /* "<10>@<8>" + NUL */
int om_gameid_ini(const uint8_t product[10], const uint8_t areas[10], char out[OM_GID_MAX]);   /* "MK-81045@U" */
int om_gameid_dir(const char *ini_id, char out[OM_GID_MAX + 1]);                                /* "MK-81045[U]" */
int om_gameid_check(const char *ini_id);      /* OM_OK when ini_id is a well-formed id, else OM_E_FIELD */
#endif
