/* menu/pop/psave.h -- the Manage saves popup's model (mockup 2026-11-25, popups.html): the tabs Console / Cartridge /
 * Card over svmgr.h's operations, which it only calls -- every rule stays theirs (the add-only card, the .BKP before a
 * console save goes or is written over, SD -> console only into this game's set or the general one, nothing written
 * while a save swap is unfinished). Pure C over svmgr; host-tested by test_psave.c over fake_bram.c and
 * fake_satiator.c. The view (pdraw.c) only reads it.
 *  - LIST: Left/Right change the tab (Console, Cartridge, Card); Up/Down the row; A on a save turns the side panel
 *    into its options; on the Card tab the rows are first its save sets (newest first, the console's own tagged
 *    "loaded", alternates as their own row), A opens a set, B goes back to the sets. B on the top level closes the
 *    popup (Settings' manager: back to the game list).
 *    An unformatted Console or Cartridge tab (2026-11-27) lists no save: A asks "Press A again", a second A formats
 *    it (svmgr.h om_sv_format: only an unformatted device, so nothing is lost), and the tab shows it empty; any move
 *    or B disarms.
 *  - ACT: the save's options (Copy to the card, Copy to the console / the cartridge, Back up now, Delete...). Delete
 *    asks twice (the row reads "Press A again"); a copy over a save of the same name asks the same way. Any move or
 *    B disarms; B goes back to the list.
 *  - GAMES (Settings > Manage / Import Saves): row 0 is "Import from Rings / Kai" (A: the IMPORT page), then the card's
 *    save folders (grow 1.. is fold[grow - 1]); A opens one (its Card tab), B closes.
 *  - IMPORT (2026-11-27: the Kai / Rings import runs here, in the menu, not as a launcher hand-off): the card is
 *    scanned (impscan.h: a row per game with saves to import, every one ticked; the folder read now and a bar, B stops
 *    it with nothing written), then the picker -- row 0 starts the
 *    import of the ticked games (as Start does), A on a game ticks / unticks it, B goes back with nothing written.
 *    The import is pgsbak.h om_pgs_import_pick, every rule its own (copies only, never over or instead of a save on
 *    the card, IMPORT.TXT last); while it runs the view shows its progress, and the pump (the menu's frame) says when
 *    the user asks it to stop -- it stops between two files, never inside one. The result page has IMPORT.TXT's
 *    counts; A or B goes back to the folders, read again (the new ones listed). With a save swap unfinished
 *    (JOURNAL.TXT) nothing is imported, as nothing else here is written then.
 * An operation runs one frame after A (om_ps_pending / om_ps_run), so the view can show "Working..." first. BSD-3-Clause. */
#ifndef OM_PSAVE_H
#define OM_PSAVE_H
#include <stdint.h>
#include "gamesdb.h"
#include "impscan.h"
#include "pgsbak.h"
#include "svmgr.h"

#define OM_PS_ROWS   300u                 /* list rows (svmgr's items, or sets) */
#define OM_PS_TITLE  40u                  /* a game's shown name (a folder's, a picker row's) */
#define OM_PS_MSG    80u
enum { OM_PS_LIST, OM_PS_ACT, OM_PS_GAMES, OM_PS_IMP };
enum { OM_PSI_SCAN, OM_PSI_PICK, OM_PSI_RUN, OM_PSI_DONE };   /* the IMPORT page's steps */
enum { OM_PSA_TO_CARD, OM_PSA_TO_CON, OM_PSA_TO_CART, OM_PSA_BACKUP_ALL, OM_PSA_DELETE, OM_PSA_N };
enum { OM_PSM_NONE, OM_PSM_OK, OM_PSM_ERR, OM_PSM_ASK };
/* the pad (SGL PER_DGT_*, as chedit.h's OM_CK_*) */
#define OM_PS_K_R (1u << 15)
#define OM_PS_K_L (1u << 14)
#define OM_PS_K_D (1u << 13)
#define OM_PS_K_U (1u << 12)
#define OM_PS_K_S (1u << 11)               /* Start: the picker's import */
#define OM_PS_K_A (1u << 10)
#define OM_PS_K_B (1u << 8)
#define OM_PS_K_REP 1u                    /* with U/D: a held key's repeat (stops at the ends) */
/* om_ps_key's result */
#define OM_PS_CLOSE 1
#define OM_PS_MOVED 2
#define OM_PS_OK    4
#define OM_PS_BACK  8

typedef struct { uint8_t set, alt, loaded; uint16_t n; uint32_t newest; } om_ps_set;   /* a Card-tab set row */

/* the import's buffers and its result, lent while the popup is open (the scan's names share the import's tables:
 * never both) */
#define OM_PS_IROWS 192u
typedef struct {
    om_pgs_prog ip;                       /* the import's progress */
    om_pgs_imp ir;                        /* its result (IMPORT.TXT's counts) */
    char skip[48];                        /* the first save it skipped, the end of its path ("" none) */
    om_isc_row rows[OM_PS_IROWS];
    char sel[3072];                       /* the ticked games, IMPORT.SEL's form (never written to the card) */
    union {
        struct { om_isc_name names[256]; uint32_t al[64], st[80]; char title[OM_PS_IROWS][OM_PS_TITLE]; } scan;
        uint32_t work[OM_PGS_IMP_WORK / 4];
    } u;
} om_ps_iwork;

typedef struct {
    om_sv *v;
    uint8_t page, tab, sdlev, armed, global, pending, msgk;
    uint16_t row, top, vis, nrow, act, nact, grow, gtop;
    uint8_t acts[OM_PSA_N];
    uint16_t map[OM_PS_ROWS];             /* a list row's item (svmgr's v->it) or set (sets[]) */
    om_ps_set sets[2u * OM_SV_SETS];
    uint16_t nsets, cur_set;              /* the open set (sdlev 1) */
    int list_rc;                          /* the tab's listing: 0, or why it is empty (a refusal or an error) */
    om_sv_item sel;                       /* the save the options are for (a copy: the list is re-read after) */
    char (*fold)[OM_PGS_DIR];             /* GAMES: the card's save folders */
    char (*fname)[OM_PS_TITLE];           /* their shown names (om_ps_names), or NULL */
    uint32_t hint;                        /* om_ps_idle's next folder */
    const om_gamesdb *db;                 /* GAMES.DB, or NULL */
    uint32_t nfold, fcap;
    char msg[OM_PS_MSG];
    /* IMPORT */
    om_ps_iwork *iw;                      /* om_ps_import_lend; NULL: the import row says there is no memory */
    int (*pump)(void);                    /* while the import runs: the frame; 1 = the user asked it to stop */
    void (*igap)(void);                   /* between an import write's chunks */
    uint8_t ist, istop;
    uint16_t irow, itop, in;              /* row 0 starts the import; row r is game rows[r - 1] */
    uint32_t ipicked, isaves;             /* the ticked games, their save files (the progress total) */
} om_ps;

/* v: om_sv_open done. global: Settings' manager (fold/fcap: the folder table; the GAMES page first) */
void om_ps_open(om_ps *p, om_sv *v, int global, char (*fold)[OM_PGS_DIR], uint32_t fcap, uint16_t vis);
uint32_t om_ps_key(om_ps *p, uint16_t keys);
/* Settings' manager: the import's buffers (4-aligned) and its pump and write gap (either may be NULL) */
void om_ps_import_lend(om_ps *p, om_ps_iwork *iw, int (*pump)(void), void (*gap)(void));
int om_ps_pending(const om_ps *p);        /* an operation is armed to run (the view shows "Working...") */
void om_ps_run(om_ps *p);                 /* runs it; the message says how it went; the lists are read again */
/* the list's rows, for the view: a save (*it set) or a set (*st set); NULL both past the end */
void om_ps_row(const om_ps *p, uint16_t r, const om_sv_item **it, const om_ps_set **st);
const char *om_ps_act_label(const om_ps *p, uint16_t i);   /* "Copy to the card", ..., "Press A again" */
const char *om_ps_folder(const om_ps *p, uint16_t i);      /* save folder i (GAMES row i + 1), or NULL */
/* 2026-11-27 (folders named by their codes): a game's shown name, as the game list names it -- GAMES.DB through
 * match.h's om_match (the MK- prefix, -50 suffixes, aliases; the area from "[..]"), "_GENERAL" "General saves"; a
 * folder it cannot name reads by its first save, "DEATHTANK (CD0000001)" (svmgr.h om_sv_folder_hint, om_ps_idle), a picker row
 * by its code. out: OM_PS_TITLE. 1 = named from GAMES.DB */
int om_ps_title(const om_ps *p, const char *code, char out[OM_PS_TITLE]);
/* Settings' manager: GAMES.DB (or NULL) and the folders' names table (fcap entries); the names are made now and after
 * each import (the folders read again) */
void om_ps_names(om_ps *p, const om_gamesdb *db, char (*fname)[OM_PS_TITLE]);
const char *om_ps_folder_name(const om_ps *p, uint16_t i); /* folder i's shown name (or its code), or NULL */
/* a frame with no key: one folder GAMES.DB cannot name is read for its first save (om_sv_folder_hint), so opening
 * the popup never waits on them all; 1 = one was read */
int om_ps_idle(om_ps *p);
/* the open set's saves count etc. are in sets[]; the device the tab shows (OM_SV_*) */
static inline int om_ps_dev(const om_ps *p) { return p->tab; }
#endif
