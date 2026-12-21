/* menu/pop/ponline.h -- the Aether Online popup's model (popabi.h OM_POP_ONLINE; user request 2026-12-02): A on the
 * library's Aether Online row opens it in place of connecting at once. Its first item, the default, connects (or, when
 * already online, opens the Online screens): what A on the row did before. Below it, the card's three online folders
 * as tiles, in the user's order: Aether Online Games, Classic Online, Online Homebrew (browse.h OM_BK_* order, so a
 * tile's index is its bucket). A folder that is missing or has no games is dimmed: A on it only says so. Pure C,
 * shared by pdraw.c and test_ponline.c. BSD-3-Clause. */
#ifndef OM_PONLINE_H
#define OM_PONLINE_H
#include <stdint.h>

#define OM_PO_NT 3u                         /* the folder tiles */

/* the layout (screen pixels before the safe-area transform, inside pgeom.h's PB_PANEL; test_ponline.c checks it):
 * a header band with the Aether logo and "AETHER" over "ONLINE" (the loading footer's lockup) and the status pill; the
 * connect item; the three tiles,
 * each its folder art (64 x 64, from the 160 x 160 FOLDER art in ART.PAK), its name and its count; the note line; the
 * popups' footer (PB_FOOT) */
#define OM_PO_HDR_Y1   44                   /* the header band: PB_HDR's top and sides, down to here */
#define OM_PO_LOGO_X   20                   /* the loading footer's logo (omlayout.h OM_VRAM_FOOTLOGO, 24 x 15, in VRAM) */
#define OM_PO_LOGO_Y   22
#define OM_PO_MARK_X   50                   /* "AETHER" (om_icon_wordmark_s) over "ONLINE" (om_icon_wordmark_online) */
#define OM_PO_MARK_Y0  19
#define OM_PO_MARK_Y1  31
#define OM_PO_PILL_X1  300                  /* the status pill: right-aligned, its own row above the ring */
#define OM_PO_PILL_Y0  18
#define OM_PO_PILL_Y1  29
#define OM_PO_X0       18                   /* the body's columns */
#define OM_PO_X1       301
#define OM_PO_GO_Y0    49                   /* the connect item */
#define OM_PO_GO_Y1    76
#define OM_PO_ORB      26                   /* its emblem (the Aether mark on an accent tile), at the item's left */
#define OM_PO_GO_TX    52                   /* its line (title face) */
#define OM_PO_TILE_Y0  81
#define OM_PO_TILE_Y1  179
#define OM_PO_TILE_W   90
#define OM_PO_TILE_GAP 7
#define OM_PO_ART      64                   /* a tile's art, square, a multiple of 8 (HWF-06) */
#define OM_PO_ART_DY   4                    /* below the tile's top */
#define OM_PO_NAME_BASE  160                /* a tile's name and count (small face), centred in the tile */
#define OM_PO_COUNT_BASE 174
#define OM_PO_NOTE_BASE  191                /* the note line (small face), centred over the body */
#define OM_PO_ART_BYTES  (OM_PO_ART * OM_PO_ART * 2u)   /* one tile's RGB555 texture in the popups' VDP1 range */
static inline int om_po_tile_x0(uint32_t t) { return OM_PO_X0 + (int)t * (OM_PO_TILE_W + OM_PO_TILE_GAP); }
/* the card folders (the Card Manager's names, exact: OnlineBuckets.cs) and how the popup names them */
extern const char *const om_po_folder[OM_PO_NT];
extern const char *const om_po_name[OM_PO_NT];

typedef struct {
    uint8_t sel;                            /* 0 the connect item, 1 + t folder tile t */
    uint8_t last;                           /* the tile Down returns to */
    uint8_t online;                         /* already online: the first item opens the Online screens */
    uint8_t have[OM_PO_NT];                 /* the card has the folder */
    uint16_t games[OM_PO_NT];               /* its games (a multi-disc set counted once) */
} om_po;

/* keys: SGL PER_DGT_* bits (as pabout.h's), REP with Left/Right: a held repeat (the tiles stop at their ends) */
#define OM_PO_K_R (1u << 15)
#define OM_PO_K_L (1u << 14)
#define OM_PO_K_D (1u << 13)
#define OM_PO_K_U (1u << 12)
#define OM_PO_K_A (1u << 10)
#define OM_PO_K_B (1u << 8)
#define OM_PO_K_REP 1u
/* om_po_key's result */
#define OM_PO_MOVED   1u                    /* the selection moved */
#define OM_PO_CLOSE   2u                    /* the popup closes (B, or a choice below) */
#define OM_PO_CONNECT 4u                    /* A on the first item: connect / open Aether Online */
#define OM_PO_OPEN    8u                    /* A on a tile with games: open folder sel - 1 in the library */
#define OM_PO_DENIED  16u                   /* A on a dimmed tile: nothing to open (the note says why) */

void om_po_open(om_po *p, int online, const uint8_t have[OM_PO_NT], const uint16_t games[OM_PO_NT]);
uint32_t om_po_key(om_po *p, uint16_t k);
int om_po_ready(const om_po *p, uint32_t t);          /* tile t has games */
const char *om_po_title(const om_po *p);              /* the first item's line */
const char *om_po_note(const om_po *p);               /* the line under the tiles: what the selection does */
void om_po_count(const om_po *p, uint32_t t, char out[16]);   /* "12 games", "1 game", "No games yet" */
/* the games inside card folder `folder` (any depth) of LIBRARY.IDX's table (n rows of 32 B: +0x10 the disc, +0x18 the
 * entry's folder) over the tree's parents (nfolders of them): a multi-disc game once (disc 0 or 1), as
 * om_libidx_games counts; 0 for folder 0 (none) */
uint16_t om_po_games(const uint8_t *table, uint32_t n, const uint16_t *parent, uint32_t nfolders, uint16_t folder);
#define OM_PO_EMPTY_NOTE "No games yet. Add some with the Card Manager"
#endif
