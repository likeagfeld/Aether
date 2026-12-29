/* menu/pop/pdraw.h -- the popups' view: one panel over the dimmed menu (boxes: pgeom.h, pabout.h). Its text textures
 * are in OM_VRAM_SAVER, so the menu must hold its saver off while a popup is open. BSD-3-Clause. */
#ifndef OM_PDRAW_H
#define OM_PDRAW_H
#include <stdint.h>
#include "pabout.h"
#include "pcheat.h"
#include "pgeom.h"
#include "ponline.h"
#include "popabi.h"
#include "psave.h"

#define OM_POP_FOLDERS  200u               /* Settings > Manage saves: the save folders listed */
#define OM_POP_BIGMIN   0x10000u           /* the smallest record buffer the saves popup opens with (64 KB) */

typedef struct {
    om_pop_req req;
    uint8_t kind, chdir, saving, save_failed;
    int open_rc;
    uint32_t frames;
    union {                                 /* one popup open at a time: its kind's model only */
        om_pc pc;                           /* Cheats */
        struct { om_sv *sv; om_ps ps; };    /* Manage saves (its om_sv in the lent canvas: pmain.c T_SV) */
        om_pa pa;                           /* About */
    };
    char msg[80];                           /* the last save's result (Cheats) */
} om_pop_state;

/* the Aether Online popup (DIAG.BIN: pon.c): its model, and each folder tile's art -- none (the drawn tile), being
 * read (rows of it in VRAM so far), or whole -- in its 64 x 64 RGB555 texture after the popup's text slots */
enum { OM_PON_NONE, OM_PON_LOADING, OM_PON_READY };
typedef struct {
    om_po m;
    uint8_t art[OM_PO_NT];
    uint8_t rows[OM_PO_NT];                 /* output rows in VRAM (the tile fills in from the top) */
    uint16_t bg;                            /* the panel's colour (a dimmed folder's art is mixed toward it) */
    uint32_t tex[OM_PO_NT];                 /* VDP1 VRAM offsets */
    uint32_t pos[OM_PO_NT];                 /* the hero's byte offset in ART.PAK */
    om_art_entry e[OM_PO_NT];
} om_pon;
int om_pd_online_open(const om_pop_req *r, om_pon *o);   /* its slots and textures; sets tex, bg; 0 or OM_E_FULL */
void om_pd_online_draw(const om_pon *o, uint16_t vis, uint32_t frame);

int om_pd_open(om_pop_state *g);            /* the text slots (About: and its lines, its logo); 0 or OM_E_FULL */
void om_pd_draw(om_pop_state *g, uint16_t vis, uint32_t frame);
#endif
