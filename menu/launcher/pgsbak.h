/* menu/launcher/pgsbak.h -- the backup of the console's memory (pgsbak.c) and the import of Kai's and Rings' saves
 * (pgsimp.c). BSD-3-Clause. */
#ifndef OM_PGSBAK_H
#define OM_PGSBAK_H
#include <stdint.h>
#include "pgsrun.h"
#include "impscan.h"

#define OM_PGS_IMPORT_TXT  "/aether/SAVES/IMPORT.TXT"
#define OM_PGS_CART        "CART"
#define OM_PGS_BAK_DIR     "/aether/SAVES/_BACKUP"
#define OM_PGS_KAI_ROOT    "/SAVES/BRAM"
#define OM_PGS_RINGS_ROOT  "/satiator-saves"
#define OM_PGS_KAI_LATEST  "/SAVES/LATEST"           /* Kai's saves in no BRAM/<game> folder */
#define OM_PGS_BAK_HDR     64u
#define OM_PGS_BAK_ENT     32u
#define OM_PGS_BAK_MAGIC   "OMSATBKP"
#define OM_PGS_E_CANCEL    (-151)                  /* the import was canceled between two files (om_pgs_env.cancel) */

typedef struct {
    uint8_t ran;                      /* 1 = the sources were read */
    uint16_t kai, rings;              /* files copied from each */
    uint16_t present;                 /* records already in the destination, the same version (left alone) */
    uint16_t skipped;                 /* save files left out (by file, each named in IMPORT.TXT) */
    uint16_t conflicts;               /* records the destination already holds in another version: never written over */
    uint16_t older;                   /* losing copies (an older Kai or Rings version) put in _QUARANTINE/IMPORT */
    uint16_t cart;                    /* saves over 32 KB copied cart-only into <folder>[/0n]/CART */
    uint16_t alternates;              /* Rings [SLOT10-19] saves kept as alternates (every slot full) */
    uint8_t canceled;
    int rc;                           /* 0, or the call that stopped it (run it again) */
} om_pgs_imp;
/* 0 always (a failure is r->rc); notice: "" or "IMPORT STOPPED rc=<n>". */
int om_pgs_import(const om_pgs_env *e, om_pgs_imp *r, char notice[OM_PGS_NOTICE]);
/* 0 always (a failure is r->rc) */
#define OM_PGS_IMP_WORK 58368u
int om_pgs_import_pick(const om_pgs_env *e, void *work, const char *sel, uint32_t len, om_pgs_imp *r,
                       char notice[OM_PGS_NOTICE]);
typedef struct om_pgs_prog {
    uint32_t games_done, games_total, saves_done, saves_total, file_done, file_total, beat;
    char game[24];                    /* the folder being filled, "MK-81042[U]" */
    char file[20];                    /* the save file now */
    uint32_t step, steps;
    char stage[16];
} om_pgs_prog;
/* a text bar of width cells ('#' done, '-' to go) then " nnn%": width + 5 chars + NUL in out */
void om_pgs_bar(char *out, uint32_t width, uint32_t done, uint32_t total);
/* the first save file the last import skipped ("" for none), for the result screen */
const char *om_pgs_import_first_skip(void);

typedef struct {
    uint8_t written;                  /* 1 = a new generation was written */
    uint8_t same;                     /* 1 = BRAM equals the newest generation: nothing written */
    uint16_t records, torn;           /* records in it; torn records left out */
    uint32_t seq;
    int rc;
} om_pgs_bak;
/* the backup library must be initialized (om_bram_init). date: "YYYYMMDD-HHMMSS" or "" (clock not set). 0 always. */
int om_pgs_backup(const om_pgs_env *e, const char *date, om_pgs_bak *r, char notice[OM_PGS_MSG]);
/* 1: the working folder is /aether (a save swap's run took env.rel, pgscard.c): the backup names its folders from
 * there; 0 (the default): absolute */
void om_pgs_backup_rel(int on);

/* pure helpers (host-tested) */
/* "00012-<date><ext>" */
int om_pgs_bak_name(char *out, uint32_t cap, uint32_t seq, const char *date, const char *ext);
uint32_t om_pgs_bak_seq(const char *file, int *complete);   /* the seq of "<seq>[-...].BKP|.TMP"; 0 = not one */
/* om_pgs_imp_folder, om_pgs_rings_slot: impscan.h */
#endif
