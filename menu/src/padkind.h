/* menu/src/padkind.h -- which kind of pad is plugged in. BSD-3-Clause. */
#ifndef OM_PADKIND_H
#define OM_PADKIND_H
#include <stdint.h>

/* Both values are kept only so this header matches the brief's enum exactly. */
enum { OM_PAD_NONE, OM_PAD_STD, OM_PAD_3D_DIGITAL, OM_PAD_3D_ANALOG, OM_PAD_OTHER, OM_PAD_UNKNOWN };

#define OM_PADKIND_TRUSTED 1

uint8_t om_pad_kind(uint8_t sgl_id, uint8_t data_size);
/* 1 = warn before launch: a 3D Control Pad in analog mode (the only kind SGL can actually tell apart from
 * a standard pad) on a game whose GAMES.DB compat flags (gamesdb.h OM_CF_*) name OM_CF_3DPAD. */
int om_pad_conflict(uint8_t kind, uint8_t compat_flags);
#endif
