/* menu/host-tests/test_onver.c -- Aether Online: game versions on the card. BSD-3-Clause. */
#include "th.h"
#include "onroom.h"
#include "onver.h"

int main(void)
{
    static const om_onver card[] = {
        { "T-1234H", "51c0aa", OM_RG_USA,   OM_OT_AETHER },    /* Sega Rally Plus, USA */
        { "T-1234G", "51c0ab", OM_RG_JAPAN, OM_OT_AETHER },    /* Sega Rally Plus, Japan */
        { "T-1234H", "stock",  OM_RG_USA,   OM_OT_CLASSIC },   /* NetLink Edition */
        { "T-9999",  "3e9a1c", OM_RG_JAPAN, OM_OT_AETHER },    /* another game */
    };
    om_onver room_jp = { "T-1234G", "51c0ab", OM_RG_JAPAN, OM_OT_AETHER };
    om_onver room_eu = { "T-1234H", "51c0aa", OM_RG_EUROPE, OM_OT_AETHER };
    om_onver room_new = { "T-1234H", "77aa00", OM_RG_USA, OM_OT_AETHER };
    om_onver room_none = { "T-0000", "000000", OM_RG_USA, OM_OT_AETHER };
    uint8_t idx[4];
    CHECK_INT(om_onver_choices(card, 4, "T-1234H", idx, 4), 1);    /* classic never offered for rooms */
    CHECK_INT(idx[0], 0);
    CHECK_INT(om_onver_choices(card, 4, "T-1234G", idx, 4), 1);
    CHECK_INT(om_onver_match(card, 4, &room_jp), 1);
    CHECK_INT(om_onver_why(card, 4, &room_jp), OM_RR_OK);
    CHECK_INT(om_onver_match(card, 4, &room_eu), -1);
    CHECK_INT(om_onver_why(card, 4, &room_eu), OM_RR_OTHER_VERSION);
    CHECK_INT(om_onver_why(card, 4, &room_new), OM_RR_OTHER_VERSION); /* same region, other build */
    CHECK_INT(om_onver_why(card, 4, &room_none), OM_RR_NO_GAME);
    CHECK_STR(om_region_name(OM_RG_JAPAN), "Japan");
    CHECK_STR(om_type_name(OM_OT_CLASSIC), "Classic NetLink");
    CHECK_STR(om_type_name(OM_OT_AETHER), "Aether Online");
    CHECK_STR(om_region_name(9), "");
    return th_done("test_onver");
}
