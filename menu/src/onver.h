/* menu/src/onver.h -- Aether Online: game versions on the card. A game can be there several times, by region and
 * type; only Aether Online versions are used in rooms, and joining needs the room's exact version. BSD-3-Clause. */
#ifndef OM_ONVER_H
#define OM_ONVER_H
#include <stdint.h>

enum { OM_RG_USA, OM_RG_JAPAN, OM_RG_EUROPE };
enum { OM_OT_AETHER, OM_OT_CLASSIC };
typedef struct { char product[11]; char build[9]; uint8_t region, type; } om_onver;

uint8_t om_onver_choices(const om_onver *card, uint8_t n, const char *product, uint8_t *idx, uint8_t max);
int om_onver_match(const om_onver *card, uint8_t n, const om_onver *room);
int om_onver_why(const om_onver *card, uint8_t n, const om_onver *room);
const char *om_region_name(uint8_t region);
const char *om_type_name(uint8_t type);
#endif
