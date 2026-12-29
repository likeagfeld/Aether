/* menu/pop/psave.h -- the Manage saves popup's model over svmgr.h's operations, whose rules it leaves to them. An
 * operation runs one frame after A (om_ps_run), so the view can show "Working..." first. BSD-3-Clause. */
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
/* the pages: a tab's list (the Card tab's: sets, then a set's saves), a save's options, Settings' save folders, the
 * import. Delete, Format and a copy over a save ask twice (armed); any move or B disarms */
enum { OM_PS_LIST, OM_PS_ACT, OM_PS_GAMES, OM_PS_IMP };
/* the import (pgsbak.h om_pgs_import_pick) stops between two files, never inside one; nothing is imported while a
 * save swap is unfinished (JOURNAL.TXT) */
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
    om_pgs_prog progress;
    om_pgs_imp result;                    /* IMPORT.TXT's counts */
    char first_skipped[48];               /* the first save it skipped, the end of its path ("" none) */
    om_isc_row rows[OM_PS_IROWS];
    char picked[3072];                       /* the ticked games, IMPORT.SEL's form (never written to the card) */
    union {
        struct { om_isc_name names[256]; uint32_t path_words[64], stat_words[80];
                 char title[OM_PS_IROWS][OM_PS_TITLE]; } scan;
        uint32_t work[OM_PGS_IMP_WORK / 4];
    } u;
} om_ps_iwork;

typedef struct {
    om_sv *sv;
    uint8_t page, tab, in_set, armed, global, pending, msg_kind;   /* in_set: the Card tab shows one set's saves */
    uint16_t row, top, shown, n_rows;     /* the list; shown: the rows on screen */
    uint16_t act_row, n_acts, folder_row, folder_top;
    uint8_t acts[OM_PSA_N];
    uint16_t row_item[OM_PS_ROWS];        /* a list row's item (svmgr's sv->it) or set (sets[]) */
    om_ps_set sets[2u * OM_SV_SETS];
    uint16_t n_sets, open_set;
    int list_rc;                          /* the tab's listing: 0, or why it is empty (a refusal or an error) */
    om_sv_item chosen;                    /* the save the options are for (a copy: the list is re-read after) */
    char (*folders)[OM_PGS_DIR];          /* GAMES: the card's save folders */
    char (*folder_names)[OM_PS_TITLE];    /* as shown (om_ps_names), or NULL */
    uint32_t next_unnamed;                /* om_ps_idle's next folder */
    const om_gamesdb *db;                 /* GAMES.DB, or NULL */
    uint32_t n_folders, folders_cap;
    char msg[OM_PS_MSG];
    /* IMPORT */
    om_ps_iwork *import;                  /* om_ps_import_lend; NULL: the import row says there is no memory */
    int (*pump)(void);                    /* while the import runs: the frame; 1 = the user asked it to stop */
    void (*import_gap)(void);             /* between an import write's chunks */
    uint8_t import_step, stop_asked;      /* OM_PSI_* */
    uint16_t pick_row, pick_top, n_games; /* row 0 starts the import; row r is game rows[r - 1] */
    uint32_t n_picked, picked_saves;      /* the ticked games, their save files (the progress total) */
} om_ps;

/* sv: om_sv_open done. global: Settings' manager (the GAMES page first, its folders in the table lent) */
void om_ps_open(om_ps *p, om_sv *sv, int global, char (*folders)[OM_PGS_DIR], uint32_t folders_cap, uint16_t shown);
uint32_t om_ps_key(om_ps *p, uint16_t keys);
/* Settings' manager: the import's buffers (4-aligned) and its pump and write gap (either may be NULL) */
void om_ps_import_lend(om_ps *p, om_ps_iwork *import, int (*pump)(void), void (*gap)(void));
int om_ps_pending(const om_ps *p);        /* an operation is armed to run (the view shows "Working...") */
void om_ps_run(om_ps *p);                 /* runs it; the message says how it went; the lists are read again */
/* the list's rows, for the view: a save (*it set) or a set (*st set); NULL both past the end */
void om_ps_row(const om_ps *p, uint16_t r, const om_sv_item **it, const om_ps_set **st);
const char *om_ps_act_label(const om_ps *p, uint16_t i);   /* "Copy to the card", ..., "Press A again" */
const char *om_ps_folder(const om_ps *p, uint16_t i);      /* save folder i (GAMES row i + 1), or NULL */
/* a game's shown name: from GAMES.DB (match.h om_match), "_GENERAL" as "General saves"; else by its first save,
 * "DEATHTANK (CD0000001)", a picker row by its code. out: OM_PS_TITLE. 1 = named from GAMES.DB */
int om_ps_title(const om_ps *p, const char *code, char out[OM_PS_TITLE]);
/* Settings' manager: GAMES.DB (or NULL) and the folders' names table (folders_cap entries); the names are made now and
 * after each import (the folders read again) */
void om_ps_names(om_ps *p, const om_gamesdb *db, char (*folder_names)[OM_PS_TITLE]);
const char *om_ps_folder_name(const om_ps *p, uint16_t i); /* folder i's shown name (or its code), or NULL */
/* a frame with no key: one folder GAMES.DB cannot name is read for its first save (om_sv_folder_hint), so opening
 * the popup never waits on them all; 1 = one was read */
int om_ps_idle(om_ps *p);
/* the open set's saves count etc. are in sets[]; the device the tab shows (OM_SV_*) */
static inline int om_ps_dev(const om_ps *p) { return p->tab; }
#endif
