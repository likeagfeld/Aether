/* menu/host-tests/test_ldtext.c -- the VDP1 VRAM of the cover cache's fifth slot (2026-12-03). The menu's UI pool
 * (OM_VRAM_UI .. its run-time end) must end at or below OM_VRAM_CACHE2 for art.c om_art_cache_claim to take C2; on the
 * fake build it ended at 0x598C0 (a savestate read by the popup agent), 4,288 B past C2, so the menu ran with 4 cover
 * slots. The loading screen's text slots left the pool for the boot-only range (ldtext.h): checked here with the real
 * face heights -- they fit that range, clear the reflection and the version tag, and free more than the overflow; and
 * the cover slots stack without overlap from the Gouraud tables down to C2, above the pool's own cap. BSD-3-Clause. */
#include "th.h"
#include "ldtext.h"
#include "uifont.h"

#define POOL_END_MEASURED 0x598C0u      /* the fake build's pool end with the loading slots in it (savestate) */

int main(void)
{
    uint32_t hl = (uint32_t)om_uf_height(&om_face_label), hh = (uint32_t)om_uf_height(&om_face_hero);
    uint32_t hs = (uint32_t)om_uf_height(&om_face_small), ld = om_ldt_bytes(hl, hh, hs);
    printf("test_ldtext: faces label %u hero %u small %u; loading slots %u B in [%#x, %#x) (%u B); C2 overflow %u B\n",
           hl, hh, hs, ld, OM_LDT_BASE, OM_LDT_END, OM_LDT_END - OM_LDT_BASE, POOL_END_MEASURED - OM_VRAM_CACHE2);
    CHECK(hl && hh && hs);
    CHECK(OM_LDT_BASE + ld <= OM_LDT_END);                                  /* the range holds them all */
    CHECK(OM_LDT_REFL + OM_LDT_REFL_MAX <= OM_LDT_BASE);                     /* after the reflection's texture */
    CHECK(OM_LDT_END <= OM_VRAM_VERTAG_L && OM_VRAM_VERTAG_L < OM_VRAM_UI);  /* below the tag, the logos and the pool */
    CHECK(OM_LDT_BASE >= OM_VRAM_BOOTANIM && OM_LDT_END <= OM_VRAM_BOOTANIM + 45056u);   /* inside the boot-only range */
    CHECK(POOL_END_MEASURED - ld <= OM_VRAM_CACHE2);                         /* the pool without them: C2 is free */
    /* the cover slots: C0 under the Gouraud tables, C1 under C0, C2 under C1, C2's start at or above the pool's start
     * and C1 at or above the pool's cap (the pool may reach C2 only, which is what om_ut_pool_cap guards) */
    CHECK(OM_VRAM_CACHE0 + OM_VRAM_CACHE_SLOT <= OM_VRAM_GOUR);
    CHECK(OM_VRAM_CACHE1 + OM_VRAM_CACHE_SLOT <= OM_VRAM_CACHE0);
    CHECK(OM_VRAM_CACHE2 + OM_VRAM_CACHE_SLOT <= OM_VRAM_CACHE1);
    CHECK(OM_VRAM_CACHE1 >= OM_VRAM_UI_END && OM_VRAM_CACHE2 > OM_VRAM_UI && OM_VRAM_CACHE2 < OM_VRAM_UI_END);
    CHECK(OM_VRAM_CACHE_SLOT >= 51200u + 2560u);
    /* the slot sizes are uitext.c om_ut_alloc's: a 504 x 21 marquee slot and a 40 x 11 plain one */
    CHECK_INT(om_ldt_slot(504u, 21u), 32 + 5312 + 96);
    CHECK_INT(om_ldt_slot(40u, 11u), 32 + 224);
    return th_done("test_ldtext");
}
