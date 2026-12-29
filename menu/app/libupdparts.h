/* menu/app/libupdparts.h -- what the parts of the index's update (libupd.h) share. BSD-3-Clause. */
#ifndef OM_LIBUPDPARTS_H
#define OM_LIBUPDPARTS_H
#include "libfix.h"
#include "libupd.h"
#include "omlayout.h"
#include "scan.h"

#ifdef __sh__
#define STAGE ((uint8_t *)OM_CT(OM_LW_STAGE))
#else
extern uint8_t g_stage[];
#define STAGE g_stage
#endif

/* the parts of STAGE; 0..32K: the products */
#define PRODUCTS_MAX  2048u
#define KEEP_OFF      0x8000u               /* 32K..40K: the stale index's keep bytes; a whole scan: libupdkeep.c's */
#define KEEP_MAX      0x2000u
#define NEW_NAMES_OFF 0xA000u               /* 40K..60K: the new root names' listing */
#define NEW_INDEX_OFF 0xF000u               /* 60K..104K: the root names' pointers and sort, then their scan */
#define NAMES_OFF     0x1A000u              /* 104K..112K: the changed rows' names */
#define STRINGS_OFF   0x1C000u              /* 112K..: USEREDIT.INI's strings */
#define NEW_INDEX_END NAMES_OFF
typedef char lu_list_fits[(NEW_NAMES_OFF + sizeof(om_listing) <= NEW_INDEX_OFF) ? 1 : -1];

typedef struct { uint32_t crc; char product[12]; } product_rec;   /* an image's path, its IP.BIN's product number */

static inline int same_ignoring_case(const char *a, const char *b)
{
    for (; *a && *b; a++, b++)
        if ((*a >= 'A' && *a <= 'Z' ? *a + 32 : *a) != (*b >= 'A' && *b <= 'Z' ? *b + 32 : *b)) return 0;
    return *a == *b;
}

/* libupd.c: written unless something did not read */
void lu_save_index(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, uint32_t len);

/* libupdkeep.c */
extern uint32_t g_n_known, g_titles_used;               /* 0: no whole scan over an index with the player's data */
int lu_remember_index(const om_libidx *index);          /* 0: no room for all */
void lu_note_unread(const char *path);                  /* the image did not read in this scan */
const char *lu_kept_title(const char *path);
/* a game that did not read has less in the new index than in the stale one: its path there, NULL when there is none */
const char *lu_game_that_lost(const om_libidx *index);
int lu_a_title_is_gone(const om_libidx *index);         /* a titled game the new index does not have */

/* libupduser.c */
extern om_ds_user g_user[];                             /* the images the player put in a set, or in none */
extern uint32_t g_n_user;
extern int g_user_read, g_user_unread;                  /* unread: the file is there and did not read */
void lu_read_useredit(void);                            /* once a run */
int lu_user_placed(const char *path);
void lu_apply_matches(const om_libidx *index);          /* [MATCH] keys written into the index */

/* libupdrows.c */
#define ROWS_MAX 64u
extern const char *g_changed[ROWS_MAX], *g_gone[ROWS_MAX];   /* rows to scan again, rows gone from the card */
extern uint32_t g_n_changed, g_n_gone;
/* A changed row is scanned again in part: only the names added in it ("d" or "f" + name, NUL-separated);
 * the names gone from it are dropped with all inside them; what stays is kept as it is. */
typedef struct {
    const char *added, *removed;
    uint16_t n_added, n_removed;
    uint8_t full, has_box, lists;                       /* full: scanned again whole; lists: times the scan listed it */
} changed_row;
extern changed_row g_changes[ROWS_MAX];
void lu_check_rows(om_card *card, const om_card_bufs *bufs, const uint8_t *keep);
int lu_is_under(const char *path, const char *dir);     /* dir itself too */
int lu_is_under_any(const char *path, const char *const *list, uint32_t n);
int lu_is_dropped(const char *path);

/* libupdscan.c: om_scan_fs calls over another card, ctx a scan_filter; on: only the changed rows and root are listed */
typedef struct { const om_scan_fs *base; const om_listing *root; uint32_t n_products; int on; } scan_filter;
int lu_filtered_list(void *ctx, const char *path, om_listing *out);
int lu_sysid_noted(void *ctx, const char *path, om_sysid *out);
int lu_cue_files_passed(void *ctx, const char *path, char *out, uint32_t cap);
void lu_progress_passed(void *ctx, uint32_t dirs, uint32_t images);

/* libupdmerge.c: the merge in the work area, copied into bufs->lib with card->lib opened on it; same: nothing changed.
 * n_products: the scan's, in STAGE */
int lu_merge(om_card *card, const om_card_bufs *bufs, const om_libidx *old, const uint8_t *keep,
             const om_libidx *new_index, uint32_t n_products, int root_box, uint32_t *len, int *same);
uint32_t lu_round_up_8(uint32_t n);

/* libupdpart.c */
#define SCAN_WHOLE_CARD 1
int lu_update_index(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, int root_changed);
#endif
