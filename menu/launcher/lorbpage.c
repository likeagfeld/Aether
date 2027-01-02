/* menu/launcher/lorbpage.c -- see lorb.h. BSD-3-Clause. */
#include <string.h>
#include "biglogo.h"
#include "istlgeom.h"
#include "lgfx.h"
#include "lorb.h"
#include "lorbpage.h"
#include "om_fmt.h"
#include "omlayout.h"

__asm__(".section .lui.biglogo,\"a\"\n.align 2\n_s_blg: .incbin \"menu/app/assets/BIGLOGO.BIN\"\n_s_blg_end:\n.text\n");
extern const uint8_t s_blg[], s_blg_end[];

#define VRAM16   ((volatile uint16_t *)0x25E00000u)
#define VRAM8    ((volatile uint8_t *)0x25E00000u)
#define CRAM16   ((volatile uint16_t *)0x25F00000u)
#define LW       OM_BIGLOGO_W
#define LH       OM_BIGLOGO_H
#define SCRATCH  ((uint8_t *)OM_LG_FREE)                         /* the decode's indices, 15,352 B */
#define BLEND    ((volatile uint16_t *)OM_CT(OM_LG_FREE + 0x4000u))   /* the blended logo, 30,704 B */
#define ST_LOGO  16u
#define ST_FACE  (ST_LOGO + 76u * 50u * 2u)

const uint8_t *om_orbp_footlogo(void) { return om_biglogo_foot(s_blg, (uint32_t)(s_blg_end - s_blg)); }

static uint16_t s_bg;
static uint16_t backdrop(void *ctx, int x, int y) { (void)ctx; (void)x; (void)y; return s_bg; }

uint16_t om_orbp_bg(int compact)
{   /* every 4th pixel of the frame shown on NBG1 (8 bpp, 512 B a row, palette 1 = CRAM 256-511) */
    uint32_t bank = om_lg_disp ? 0x60000u : 0x40000u, r = 0, gg = 0, b = 0, n = 0;
    int x, y, x0 = compact ? 100 : 56, x1 = compact ? 220 : 264, y0 = compact ? 12 : 46, y1 = compact ? 62 : 146;
    for (y = y0; y <= y1; y += 4)
        for (x = x0; x <= x1; x += 4) {
            uint16_t c = CRAM16[256 + VRAM8[bank + (uint32_t)y * 512u + (uint32_t)x]];
            r += c & 31u; gg += (c >> 5) & 31u; b += (c >> 10) & 31u; n++;
        }
    r /= n; gg /= n; b /= n;                                   /* as shown: dimmed (lorb.h OM_ORB_DIM) */
    r = r > OM_ORB_DIM / 8 ? r - OM_ORB_DIM / 8 : 0;
    gg = gg > OM_ORB_DIM / 8 ? gg - OM_ORB_DIM / 8 : 0;
    b = b > OM_ORB_DIM / 8 ? b - OM_ORB_DIM / 8 : 0;
    return (uint16_t)(0x8000u | (b << 10) | (gg << 5) | r);
}

static void vput(uint32_t off, const void *src, uint32_t n)
{   /* 16-bit writes, as everywhere in VDP2 VRAM here */
    const uint8_t *p = (const uint8_t *)src;
    uint32_t i;
    for (i = 0; i < n; i += 2) VRAM16[(off + i) / 2u] = (uint16_t)((p[i] << 8) | p[i + 1]);
}

static int blend(int x, int y, om_backdrop_fn bg)
{
    const uint8_t *tbl;
    uint32_t tlen;
    int rc = om_biglogo_open(s_blg, (uint32_t)(s_blg_end - s_blg), &tbl, &tlen);
    return rc ? rc : om_biglogo_blend(tbl, tlen, SCRATCH, LW * LH, x, y, bg, 0, BLEND);
}

int om_orbp_planet(om_backdrop_fn bg)
{
    uint32_t x, y;
    int rc = blend(OM_ISTL_CX - (int)LW / 2, OM_ISTL_CY - (int)LH / 2, bg);
    for (y = 0; !rc && y < LH; y++)
        for (x = 0; x < LW; x++) VRAM16[y * 512u + OM_ORB_LOGO_X + x] = BLEND[y * LW + x];
    return rc;
}

/* the logo blended over bg, halved (2x2, transparent counted as bg) into the stash */
static int logo(uint16_t bg)
{
    uint32_t x, y;
    int rc;
    s_bg = bg;
    if ((rc = blend(0, 0, backdrop)) != 0) return rc;
    for (y = 0; y < LH / 2u; y++)
        for (x = 0; x < LW / 2u; x++) {
            uint32_t r = 0, g = 0, b = 0, k, op = 0;
            for (k = 0; k < 4; k++) {
                uint16_t c = BLEND[(2u * y + (k >> 1)) * LW + 2u * x + (k & 1u)];
                if (c & 0x8000u) op = 1; else c = bg;
                r += c & 31u; g += (c >> 5) & 31u; b += (c >> 10) & 31u;
            }
            VRAM16[(OM_ORB_STASH + ST_LOGO) / 2u + y * (LW / 2u) + x] =
                op ? (uint16_t)(0x8000u | ((b / 4u) << 10) | ((g / 4u) << 5) | (r / 4u)) : 0;
        }
    return 0;
}

int om_orbp_stash(uint16_t bg)
{
    static const int faces[OM_ORB_NFACE] = { OM_FACE_LABEL, OM_FACE_ITEM, OM_FACE_SMALL };
    uint32_t off = ST_FACE + OM_ORB_NFACE * sizeof(om_face), i, k;
    int rc;
    if ((rc = logo(bg)) != 0) return rc;
    for (i = 0; i < OM_ORB_NFACE; i++) {
        const om_face *f = om_face_get(faces[i]);
        om_face c = *f;
        uint32_t nb = 0, need;
        for (k = 0; k < OM_UF_NGLYPH; k++) {
            uint32_t e = f->g[k].off + (uint32_t)((f->g[k].w + 1) / 2) * f->g[k].h;
            if (e > nb) nb = e;
        }
        need = OM_UF_NGLYPH * sizeof(om_glyph) + ((nb + 3u) & ~3u);
        if (off + need > 0x8000u) return OM_E_FULL;            /* never past rows 224-255 (B0 follows) */
        c.g = (const om_glyph *)(0x25E00000u + OM_ORB_STASH + off);
        vput(OM_ORB_STASH + off, f->g, OM_UF_NGLYPH * sizeof(om_glyph));
        off += OM_UF_NGLYPH * sizeof(om_glyph);
        c.bits = (const uint8_t *)(0x25E00000u + OM_ORB_STASH + off);
        vput(OM_ORB_STASH + off, f->bits, (nb + 3u) & ~3u);
        off += (nb + 3u) & ~3u;
        vput(OM_ORB_STASH + ST_FACE + i * sizeof(om_face), &c, sizeof c);
    }
    {
        uint32_t h[4] = { 0x4F524231u, off, 0, bg };
        h[2] = om_crc32(0, (const void *)(0x25E00000u + OM_ORB_STASH + ST_LOGO), off - ST_LOGO);
        vput(OM_ORB_STASH, h, sizeof h);
    }
    return 0;
}
