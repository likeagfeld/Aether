/* menu/src/pgsplan.h -- the per-game-save planner. BSD-3-Clause. */
#ifndef OM_PGSPLAN_H
#define OM_PGSPLAN_H
#include <stdint.h>
#include "gameid.h"

enum { OM_OP_ARCHIVE_BRAM_TO, OM_OP_VERIFY_DIR, OM_OP_ROTATE_GENERAL, OM_OP_CLEAR_BRAM_EXCEPT_MARKER,
       OM_OP_LOAD_DIR_TO_BRAM, OM_OP_WRITE_MARKER, OM_OP_DELETE_MARKER, OM_OP_CHECK_FITS,
       OM_OP_QUARANTINE,                          /* copy BRAM's records into Q, never overwriting */
       OM_OP_LOAD_NEWER,                          /* after a slot's first LOAD, a newer copy
                                                   * of one of its records from the dir (_GENERAL) replaces it */
       OM_OP_COUNT };

#define OM_PGS_DIR      48u
#define OM_PGS_MARKER   "VIBEMENU_PG"            /* 11 characters (above) */
#define OM_PGS_GENERAL  "SAVES/_GENERAL"
#define OM_PGS_QUAR     "SAVES/_QUARANTINE"      /* SAVES/_QUARANTINE/<n>/, n = 1..65535 */
#define OM_PGS_MAX_OPS  12u                       /* the longest plan is 9 ops */
#define OM_PGS_STAMP    "VIBEMENU.TXT"           /* in a slot folder: Aether has loaded this slot */
#define OM_PGS_FNAME    20u                       /* "<11>~9.BUP" + NUL */

typedef struct { uint8_t op; char dir[OM_PGS_DIR]; } om_pgs_op;
typedef struct {
    char marker_gid[OM_GID_MAX]; uint8_t marker_slot; uint8_t has_marker;   /* from BRAM */
    char want_gid[OM_GID_MAX]; uint8_t want_slot; uint8_t want_pgs;          /* this launch */
    uint8_t share;                                                           /* saves_first=share */
    uint8_t slot_exists;                                                     /* want's slot dir exists on SD */
    uint8_t foreign;                                                         /* the foreign plan */
    uint16_t qnum;                                                           /* its quarantine folder number */
    /* Stable across a swap: Aether never creates or removes either folder name while the other one
     * decides. */
    uint8_t want_po, marker_po;
    /* M6 Task 24 fix round 2 (ruling, review minor 1): 1 = the wanted slot's folder exists and Aether
     * never loaded it (no SAVES/<folder>[/0n]/VIBEMENU.TXT, written when a swap that loaded it completes). */
    uint8_t first_load;
} om_pgs_state;

/* OM_E_FIELD: a slot over 9, or a gid that fails om_gameid_check where it is used; OM_E_FULL: over cap. */
int om_pgs_plan(const om_pgs_state *s, om_pgs_op *ops, uint32_t cap, uint32_t *n);
int om_pgs_undo(const om_pgs_state *s, om_pgs_op *ops, uint32_t cap, uint32_t *n);
/* "SAVES/MK-81045[U]" (slot 0), "SAVES/MK-81045[U]/03"; _po with po != 0: "SAVES/MK-81045/03" */
int om_pgs_slot_dir(char out[OM_PGS_DIR], const char *gid, uint32_t slot);
int om_pgs_slot_dir_po(char out[OM_PGS_DIR], const char *gid, uint32_t slot, int po);
/* "SAVES/<product>" for a gid with areas (the folder Kai's rule prefers when it exists); OM_E_FIELD for a
 * gid without areas (its folder already is the product alone) or a bad gid */
int om_pgs_product_dir(char out[OM_PGS_DIR], const char *gid);
int om_pgs_q_dir(char out[OM_PGS_DIR], uint32_t n);  /* "SAVES/_QUARANTINE/<n>"; OM_E_FIELD for 0 or > 65535 */
const char *om_pgs_op_name(uint32_t op);             /* "ARCHIVE", "VERIFY", ... ; "?" past OM_OP_COUNT */

/* The fmt calls return the length, or OM_E_FIELD / OM_E_FULL. */
int om_pgs_marker_fmt(char *out, uint32_t cap, const char *gid, uint32_t slot, uint32_t nonce);
int om_pgs_active_fmt(char *out, uint32_t cap, const char *gid, uint32_t slot, uint32_t nonce, uint32_t fp);
uint32_t om_pgs_rec_id(const char name[12], uint32_t date, uint32_t size, uint32_t data_crc);
int om_pgs_marker_parse(const uint8_t *d, uint32_t n, char gid[OM_GID_MAX], uint8_t *slot, uint32_t *nonce,
                        uint32_t *fp);                                                       /* OM_OK, OM_E_FIELD */

int om_pgs_reserved(const char name[12]);
#define OM_PGS_KAI_MARKER "PSEUDO_BRAM"          /* Kai holds a game's set in BRAM: Aether pauses its swap */
/* Independent of the listing's order. */
uint32_t om_pgs_fp(const void *list, uint32_t n, uint32_t stride, uint32_t *count);
int om_pgs_supersedes(uint32_t new_date, uint32_t old_date, int same);

typedef struct { om_pgs_state s; uint8_t op, ph, undo; uint32_t fp; uint16_t fn; uint32_t g; } om_pgs_journal;
int om_pgs_journal_fmt(char *out, uint32_t cap, const om_pgs_journal *j);        /* length, or OM_E_FULL */
int om_pgs_journal_parse(const char *t, uint32_t n, om_pgs_journal *j);          /* OM_OK, OM_E_FIELD */

/* A record's archive file name: every byte of the name outside A-Z 0-9 _ - becomes '_', then ".BUP"; when
 * that is already in taken (ASCII case-insensitive), "~1".."~9" go before the extension (OM_E_FULL past ~9). */
int om_pgs_file_name(char out[OM_PGS_FNAME], const char name[12], const char (*taken)[OM_PGS_FNAME], uint32_t ntaken);

uint32_t om_pgs_blocks(uint32_t datasize, uint32_t file_blocks);
/* "SAVES: <n> KB DO NOT FIT IN 32 KB BRAM", n = ceil(blocks * block_size / 1024) */
void om_pgs_fit_msg(char *out, uint32_t cap, uint32_t blocks, uint32_t block_size);
#endif
