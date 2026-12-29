/* menu/ui/logo.c -- see logo.h. The header logo (logo.bin, tools/omsat/gen_logo.py; SEGA artwork, CREDITS.md) is
 * blended with the backdrop at upload, so a theme or Safe area change must redo it (om_logo_rebind). BSD-3-Clause. */
#include "sgl.h"
#undef pal                     /* SGL.H's old-texture macro: om_logo_img has a pal field (logoblend.h) */
#include "om_fmt.h"
#include "omlayout.h"
#include "layout.h"
#include "biglogo.h"
#include "logo.h"
#include "logoblend.h"
#include "safearea.h"
#include "v1.h"
#include "vdp2theme.h"

extern Uint8 om_logo[], om_logo_end[];                         /* sbuild embed_blob */
#define LOGO_WORDS (OM_LOGO_W * OM_LOGO_H * 2u)                /* 2,000 B of RGB555, then 500 B of alpha nibbles */
#define LOGO_V2    (LOGO_WORDS + OM_LOGO_W * OM_LOGO_H / 2u)

static int s_ok;

static uint16_t bg_at(void *ctx, int x, int y)
{   /* (x, y) is a design pixel of the LOGO box: the backdrop where the menu's transform puts it (vdp2theme's own
     * transform is not set outside a view's draw group, so the point is mapped here) */
    (void)ctx;
    return om_v2_bg_at(om_safe_xu(&g_om_safe, x), om_safe_yu(&g_om_safe, y));
}

/* EDSR bit 1 = CEF: VDP1 has finished its list, so a texture written now is not read by it
 * (VDP1_Manual.txt:2323-2352). Whether SGL starts a new draw before the next slSynch is not verified */
#define EDSR (*(volatile Uint16 *)0x25D00010)
#define CEF_WAIT_POLLS 2000000u    /* a backstop only, should V-blanks not be counted: the bound is two V-blanks */

static void wait_vdp1_idle(void)
{
    uint32_t n, v0 = om_v2_vblanks();
    for (n = 0; n < CEF_WAIT_POLLS && !(EDSR & 2u) && om_v2_vblanks() - v0 < 2u; n++)
        ;
}

static void upload(om_backdrop_fn bg)
{   /* byte-wise reads (om_be16): objcopy -I binary gives no alignment; VDP1 VRAM writes are 16-bit */
    om_logo_blend_direct(om_logo, om_logo + LOGO_WORDS, (int)OM_LOGO_W, (int)OM_LOGO_H, OM_BX(LOGO)->x0,
                         OM_BX(LOGO)->y0, bg, 0, (volatile uint16_t *)(OM_CT(OM_VDP1_VRAM) + OM_VRAM_LOGO));
}

typedef char om_footlogo_size[OM_FOOTLOGO_W * OM_FOOTLOGO_H * 2u == OM_BIGLOGO_FOOT ? 1 : -1];

/* the loading screen's own footer logo (BIGLOGO.BIN's data region), blended by the generator for that screen's dark
 * scrim */
void om_logo_footer(const uint8_t *file, uint32_t len)
{
    volatile Uint16 *f = (volatile Uint16 *)(OM_CT(OM_VDP1_VRAM) + OM_VRAM_FOOTLOGO);
    const uint8_t *px = om_biglogo_foot(file, len);
    uint32_t i;
    for (i = 0; i < OM_FOOTLOGO_W * OM_FOOTLOGO_H; i++)       /* byte-wise reads, 16-bit writes; none: */
        f[i] = px ? om_be16(px + 2u * i) : 0u;                /* transparent, never the VRAM left there */
}

int om_logo_init(void)
{
    if ((uint32_t)(om_logo_end - om_logo) != LOGO_V2)
        return OM_E_FIELD;
    s_ok = 1;
    upload(0);                                                 /* before om_v2_init: no backdrop yet (black) */
    return OM_OK;
}

void om_logo_rebind(void)
{   /* a theme or Safe area change, with the logo on screen (no write while VDP1 may be drawing it) */
    if (s_ok) {
        wait_vdp1_idle();
        upload(bg_at);
    }
}

void om_logo_draw(void)
{   /* at the LOGO box (the upload's blend position), not a fixed (10,8) */
    om_v1_sprite(OM_BX(LOGO)->x0, OM_BX(LOGO)->y0, OM_VRAM_LOGO, OM_LOGO_W, OM_LOGO_H, 0, 0, OM_Z_HEADER);
}

void om_logo_draw_footer(int x, int y, int z)
{
    om_v1_sprite(x, y, OM_VRAM_FOOTLOGO, OM_FOOTLOGO_W, OM_FOOTLOGO_H, 0, 0, z);
}
