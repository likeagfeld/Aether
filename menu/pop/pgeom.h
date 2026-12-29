/* menu/pop/pgeom.h -- the popups' layout and the view's fixed strings (pure C, shared by pdraw.c and
 * test_popgeom.c): the boxes (screen pixels before the safe-area transform), every footer's hints, and the helpers that
 * format a save's size and date. test_popgeom.c checks that no two text boxes overlap, that each box lies in the panel,
 * and that every fixed string fits the box it is drawn in. BSD-3-Clause. */
#ifndef OM_PGEOM_H
#define OM_PGEOM_H
#include <stdint.h>
#include "omlayout.h"
#include "remap.h"
#include "svmgr.h"
#include "uifont.h"

enum { PB_PANEL, PB_HDR, PB_COVER, PB_LABEL, PB_TITLE, PB_METER_T, PB_METER_B, PB_TABS, PB_LIST_S, PB_LIST_C,
       PB_SIDE_S, PB_SIDE_C, PB_FOOT, PB_N };
typedef struct { int16_t x0, y0, x1, y1; } om_pbox;
extern const om_pbox om_pd_box[PB_N];
#define OM_PD_ROW_H 14                     /* the Launch Options panel's row (layout.h OM_OV_ROW_H): the small face is 14 px */
#define OM_PD_SAVE_ROWS 9u                 /* list rows shown (Manage saves) */
#define OM_PD_CHEAT_ROWS 10u               /* list rows shown (Cheats) */
#define OM_PD_TRACK8 8                     /* the spaced label's letter spacing (1/8 px) */
#define OM_PD_SIDE_PAD 9                   /* a side line: 4 px in, 5 px before the edge */

/* a footer: hints from the left (a key's badge or none, its label), one right-aligned. Each key shows the user's
 * button for it (Settings > Controls), as the popups' keys arrive relabelled (gamelist.c keys_popup) */
enum { OM_PDK_NONE, OM_PDK_OK, OM_PDK_BACK, OM_PDK_X, OM_PDK_Y, OM_PDK_Z, OM_PDK_PGUP, OM_PDK_PGDN };
/* an empty label joins its badge to the next hint's ("[L] [R] Page") */
typedef struct { uint8_t key; const char *label; } om_pd_hint;
typedef struct { const om_pd_hint *left; uint8_t n; om_pd_hint right; } om_pd_footer;
enum { PF_CHEAT_LIST, PF_CHEAT_LIST_SAVE, PF_CHEAT_CODES, PF_CHEAT_NAME, PF_CHEAT_CODE, PF_CHEAT_VARS, PF_SAVE_LIST, PF_SAVE_LIST_B,
       PF_SAVE_SETS, PF_SAVE_SETS_B, PF_SAVE_ACT, PF_SAVE_GAMES, PF_ABOUT, PF_IMP_PICK, PF_IMP_NONE, PF_IMP_RUN,
       PF_IMP_DONE, PF_IMP_SCAN, PF_ONLINE, PF_N };
extern const om_pd_footer om_pd_footers[PF_N];
/* the import's result rows (Manage saves > Import from Rings / Kai), IMPORT.TXT's counts in its order but kai/rings */
#define OM_PD_IMP_N 8
extern const char *const om_pd_imp_lab[OM_PD_IMP_N];
/* the pixels a footer takes: badges (w + 3), labels, 9 px between hints, 4 px margins, the right one included */
int om_pd_footer_w(const om_pd_footer *f);
/* tpl into out with \1 \2 \3 \4 as the letters of the buttons mapped to Play, Back, Filter and Favorite (\1-\3 as
 * layout.c om_ovhint_text) */
static inline void om_pd_keys(char *out, uint32_t cap, const char *tpl)
{
    static const uint8_t act[4] = { OM_ACT_OK, OM_ACT_BACK, OM_ACT_FILTER, OM_ACT_FAV };
    uint32_t o = 0;
    for (; *tpl && o + 1 < cap; tpl++) out[o++] = *tpl >= 1 && *tpl <= 4 ? om_act_letter(act[*tpl - 1]) : *tpl;
    out[o] = 0;
}

/* The popups' text slots: om_pd_slots calls a(ctx, id, i, cap, h) for each, in the order pdraw.c allocates them from
 * the shared VDP1 range (About's own set with about = 1; a nonzero return stops), so test_popslots.c sums exactly what
 * the popup takes; om_pd_slot_bytes is uitext.c om_ut_alloc's layout (cap rounded up to 8, band LUTs from 128 px).
 * om_pd_slots_online: the Aether Online popup's set (DIAG.BIN), its tiles' art after it in the same range (ponline.h
 * OM_PO_ART_BYTES each, 32-aligned; test_ponline.c). */
#define OM_PD_NROW  10                     /* list rows (Cheats' OM_PD_CHEAT_ROWS) */
#define OM_PD_NSIDE 10                     /* side panel lines */
#define OM_PD_NFOOT 6                      /* footer hints */
#define OM_PD_NSMQ  2                      /* side lines wider than the panel: their marquee slots */
#define OM_PD_POOL_BYTES (OM_VRAM_VERTAG_L - OM_VRAM_SAVER)   /* pdraw.c POOL0 .. POOL1 */
enum { PS_LABEL, PS_TITLE, PS_METER, PS_TAB, PS_ROW, PS_RVAL, PS_SIDE, PS_SMQ, PS_FOOT, PS_BADGE, PS_MSG, PS_STAR,
       PS_UP, PS_DN, PS_BIG, PS_ABY, PS_ALINK, PS_AHEAD, PS_AROW, PS_N };
typedef int (*om_pd_slotfn)(void *ctx, int id, int i, int cap, int h);
int om_pd_slots(int about, om_pd_slotfn a, void *ctx);
int om_pd_slots_online(om_pd_slotfn a, void *ctx);
uint32_t om_pd_slot_bytes(int cap, int h);

void om_pd_bup_date(uint32_t minutes, char out[12]);      /* BUP date (minutes since 1980-01-01) -> "11/20 21:04" */
void om_pd_size(const om_sv_item *x, char out[12]);       /* "12 blk" / "3 KB" */
#endif
