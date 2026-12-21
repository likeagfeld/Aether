/* menu/src/onver.c -- see onver.h. BSD-3-Clause. */
#include "onver.h"
#include "onroom.h"
#include <string.h>

uint8_t om_onver_choices(const om_onver *card, uint8_t n, const char *product, uint8_t *idx, uint8_t max)
{
    uint8_t i, k = 0;
    for (i = 0; i < n && k < max; i++)
        if (card[i].type == OM_OT_AETHER && !strcmp(card[i].product, product)) idx[k++] = i;
    return k;
}

int om_onver_match(const om_onver *card, uint8_t n, const om_onver *room)
{
    uint8_t i;
    for (i = 0; i < n; i++)
        if (card[i].type == OM_OT_AETHER && card[i].region == room->region && !strcmp(card[i].product, room->product)
            && !strcmp(card[i].build, room->build)) return i;
    return -1;
}

int om_onver_why(const om_onver *card, uint8_t n, const om_onver *room)
{
    uint8_t idx[1];
    if (om_onver_match(card, n, room) >= 0) return OM_RR_OK;
    return om_onver_choices(card, n, room->product, idx, 1) ? OM_RR_OTHER_VERSION : OM_RR_NO_GAME;
}

const char *om_region_name(uint8_t region)
{
    static const char *const k[] = { "USA", "Japan", "Europe" };
    return region < 3 ? k[region] : "";
}

const char *om_type_name(uint8_t type)
{
    return type == OM_OT_AETHER ? "Aether Online" : type == OM_OT_CLASSIC ? "Classic NetLink" : "";
}
