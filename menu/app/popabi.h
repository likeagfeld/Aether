/* menu/app/popabi.h -- the in-menu popups' overlay. BSD-3-Clause. */
#ifndef OM_POPABI_H
#define OM_POPABI_H
#include <stdint.h>
#include "artpak.h"
#include "gameid.h"
#include "gamesdb.h"
#include "handoff.h"
#include "libidx.h"
#include "tree.h"
#include "uiview.h"

#define OM_POP_MAGIC    "OMSATPOP"
#define OM_POP_VERSION  3u
#define OM_POP_ISO_NAME "POPUP.BIN"         /* in the menu disc's root directory */
#define OM_POP_ISO_PATH "/autoboot.iso"     /* the menu's disc image on the card (install.py, the Card Manager) */
#define OM_DIAG_MAGIC    "OMSATDIA"
#define OM_DIAG_ISO_NAME "DIAG.BIN"

enum { OM_POP_CHEATS = 1, OM_POP_SAVES, OM_POP_SAVES_ALL,   /* Launch Options > Cheats / Manage saves; Settings */
       OM_POP_ABOUT,                                            /* Settings > About (pop/pabout.h) */
       OM_POP_ONLINE };                                         /* the library's Aether Online row (pop/ponline.h):
                                                                 * DIAG.BIN's, not POPUP.BIN's (popup.c) */

/* om_pop_hdr.key's result bits */
#define OM_POP_CLOSED   1u                  /* B on the popup's first page: back to the panel, at once */
#define OM_POP_SAVED    2u                  /* CHEATS.PAK was written (the panel's cheat line may change) */
#define OM_POP_SFX_MOVE 4u
#define OM_POP_SFX_OK   8u
#define OM_POP_SFX_BACK 16u
#define OM_POP_SFX_ERR  32u
#define OM_POP_GO_ONLINE 64u                /* Aether Online: connect, or open the Online screens (with CLOSED) */
#define OM_POP_GO_FOLDER 128u               /* Aether Online: open online folder OM_POP_FOLDER (with CLOSED) */
#define OM_POP_FOLDER(f) (((f) >> 8) & 3u)  /* its browse.h OM_BK_* (om_browse_open_bucket) */

typedef struct {
    uint8_t kind;                           /* OM_POP_* */
    uint8_t cheat_jhl;
    char gid[OM_GID_MAX];                   /* the game's id (saves), "" for Settings > Manage saves */
    char key[17];                           /* its GAMES.DB key (CHEATS.PAK's record) */
    char title[64];                         /* its shown name */
    const om_style *sty;                    /* the theme's colours */
    const om_gamesdb *db;                   /* GAMES.DB (Settings' manager names the folders), or NULL */
    uint8_t *arena;                         /* the card-scan work area, lent while the popup is open (4-aligned) */
    uint32_t arena_cap;
    uint8_t *tables;                        /* the art job's decode canvas (art.h om_art_lend), lent the same way: the */
    uint32_t tables_cap;                    /* lists, the folder names, one game's cheats (4-aligned) */
    uint32_t fps;                           /* x100 (marquees) */
    /* Called at most once a V-blank. */
    int (*pump)(void);
    const om_tree *tree;
    const om_libidx *lib;
    const om_artpak *art;
    uint16_t bucket[3];
    uint8_t online;
} om_pop_req;

/* The caller has closed the art job's files. */
#define OM_POP_TRIP_LINE 64u                  /* a status line (anim.h OM_TOAST_MSG) */
#define OM_POP_TRIP_MSG (2u * OM_POP_TRIP_LINE)  /* a second line at +OM_POP_TRIP_LINE when one does not hold it */
typedef struct { uint8_t *arena; uint32_t arena_cap; uint32_t games; uint8_t loader;
                 uint8_t trip; uint16_t recent; const om_libidx *lib; const om_gamesdb *db; char *trip_msg;
} om_pop_setup_req;
/* the hidden diagnostics screen (menu/pop/pdiag.c, diag.h): area the card's region byte, work the card-scan work area,
 * hw_end the menu's _end (its free HWRAM line) */
typedef struct { uint8_t area; void *work; uint32_t work_cap; uint32_t hw_end; } om_pop_diag_req;

typedef struct {
    char magic[8];
    uint32_t version;
    uint32_t img_len;                       /* bytes of the file: header, code, data */
    uint32_t bss_start, bss_end;            /* zeroed by the menu before open */
    /* < 0: the popup could not open (the caller says why with om_pop_why and stays on the panel) */
    int (*open)(const om_pop_req *r, char *why, uint32_t why_cap);
    /* one frame's fresh presses (SGL PER_DGT_* bits), rep: the D-pad's auto-repeat; OM_POP_* bits */
    uint32_t (*key)(uint16_t press, uint16_t rep);
    /* inside the menu's frame (its V-blank list is open, the safe area applied); vis 0..256 */
    void (*draw)(uint16_t vis, uint32_t frame);
    void (*close)(void);                    /* nothing open, the working folder back to "/" */
    /* DIAG.BIN's: the console setup file, run once and returning at once (no open/close around it): 0 unchanged,
     * 1 written, < 0 an rc (app/setup.h om_su_save) */
    int (*setup)(const om_pop_setup_req *q);
    /* DIAG.BIN's one entry (POPUP.BIN's is 0): the diagnostics, a loop of its own that returns when it is left */
    void (*diag)(const om_pop_diag_req *q);
} om_pop_hdr;
#endif
