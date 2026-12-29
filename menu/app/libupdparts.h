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

typedef struct { om_card *card; const om_card_bufs *bufs; om_status_fn status; void *status_ctx; } lu_run;

static inline int same_ignoring_case(const char *a, const char *b)
{
    for (; *a && *b; a++, b++)
        if ((*a >= 'A' && *a <= 'Z' ? *a + 32 : *a) != (*b >= 'A' && *b <= 'Z' ? *b + 32 : *b)) return 0;
    return *a == *b;
}

/* an index read in place (libidx.h's layout) */
static inline const uint8_t *lu_entry(const om_libidx *index, uint32_t i) { return index->table + 32 * i; }
static inline uint8_t lu_discs(const om_libidx *index, uint32_t i) { return lu_entry(index, i)[0x11]; }
static inline const char *lu_path(const om_libidx *index, uint32_t i)
{ return index->pool + om_be32(lu_entry(index, i) + 0x14); }
static inline uint16_t lu_entry_row(const om_libidx *index, uint32_t i) { return om_be16(lu_entry(index, i) + 0x18); }
static inline uint16_t lu_flags(const om_libidx *index, uint32_t i) { return om_be16(lu_entry(index, i) + 0x1A); }
static inline const char *lu_title(const om_libidx *index, uint32_t i)
{ return index->pool + om_be32(lu_entry(index, i) + 0x1C); }
static inline const char *lu_row_path(const om_libidx *index, uint32_t row)
{ return index->pool + om_be32(index->fold + 8 * row); }
static inline uint16_t lu_row_parent(const om_libidx *index, uint32_t row)
{ return om_be16(index->fold + 8 * row + 4); }
static inline const char *lu_nth_path(const om_libidx *index, uint32_t i)   /* the entries, then the folder rows */
{ return i < index->count ? lu_path(index, i) : lu_row_path(index, i - index->count); }
static inline uint32_t lu_file_len(const uint8_t *file) { return om_be32(file + 0x38) + 4; }

/* libupd.c: written unless something did not read */
void lu_save_index(const lu_run *run, uint32_t len);

/* libupdkeep.c: a whole scan over an index with the player's data */
void lu_forget_index(void);
int lu_remember_index(const om_libidx *index);          /* 0: no room for all */
uint32_t lu_titles_size(void);
void lu_note_unread(const char *path);                  /* the image did not read in this scan */
const char *lu_kept_title(const char *path);
/* a game that did not read has less in the new index than in the stale one: its path there, NULL when there is none */
const char *lu_game_that_lost(const om_libidx *index);
int lu_a_title_is_gone(const om_libidx *index);         /* a titled game the new index does not have */

/* libupduser.c */
extern om_ds_user g_user[];                             /* the images the player put in a set, or in none */
extern uint32_t g_n_user;
extern int g_user_unread;                               /* the file is there and did not read: the sets are not known */
void lu_forget_useredit(void);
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
/* the folder rows of the index listed until the clock runs out; keep: which entries, then rows, are on the card */
void lu_check_rows(const lu_run *run, const uint8_t *keep);
int lu_is_under(const char *path, const char *dir);     /* dir itself too */
int lu_is_dropped(const char *path);                    /* gone, or in what is scanned again */

/* libupdscan.c: the card scanned into out, the player's matches in it. root NULL: the whole card, else only the changed
 * rows and these names of the root (an empty list: none). *n_products: IP.BIN products left in STAGE */
int lu_scan(const lu_run *run, const om_listing *root, uint8_t *out, uint32_t cap, om_libidx *scanned,
            uint32_t *n_products);

/* libupdmerge.c: the merge in the work area, copied into bufs->lib with card->lib opened on it. old, keep: NULL after a
 * whole scan. root_box: 1 the root has a BOX.TGA, -1 unknown. same: nothing changed */
int lu_merge(const lu_run *run, const om_libidx *old, const uint8_t *keep, const om_libidx *scanned,
             uint32_t n_products, int root_box, uint32_t *len, int *same);

/* libupdpart.c */
#define SCAN_WHOLE_CARD 1
int lu_update_index(const lu_run *run, int root_changed);
#endif
