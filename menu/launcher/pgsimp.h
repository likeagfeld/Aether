/* menu/launcher/pgsimp.h -- what the files of the import from Kai and Rings share; pgsimp.c is the entry.
 * BSD-3-Clause. */
#ifndef OM_PGSIMP_H
#define OM_PGSIMP_H
#include <string.h>
#include "om_fmt.h"
#include "pgsbak.h"
#include "pgsutil.h"
#include "savegen.h"
#include "yield.h"

/* Of a record Aether has not a save is copied; one it has stays, in whatever version. Of two versions in the sources the
 * one a reader would take is copied, the other put in _QUARANTINE/IMPORT. IMPORT.TXT names every file left out. */

#define FOLDER_NAME 24u                                 /* a folder's name, at most 21 long, with its NUL */
#define SAVES_MAX   256u
typedef struct {
    char file[SAVES_MAX][OM_PGS_FNAME], record[SAVES_MAX][12];
    uint32_t n;
    int read, full;
} folder_saves;
#define SLOT_FILES  48u
typedef struct { char file[SLOT_FILES][OM_PGS_FNAME]; uint32_t n; } slot_files;

#define IMPORTED_MAX  128u
#define SKIPPED_BYTES 4096u
/* the import's tables, in the caller's memory (om_pgs_import_pick) */
typedef struct {
    folder_saves into, older, alternates;               /* the destination, its quarantine folder, its ALT/ */
    char skipped[SKIPPED_BYTES];                        /* "skipped <why> <path>" lines, for IMPORT.TXT */
    slot_files source_slot, own_slot;
    uint32_t size[OM_PGS_ENTS];                         /* of g_imp_env->ents */
    uint32_t general_id[IMPORTED_MAX];                  /* the versions copied into _GENERAL */
    char alternates_path[PATHMAX];
    char last_made[PATHMAX];
    char first_skipped[PATHMAX];
    om_gen_scr gen_scratch;
    char (*names)[FOLDER_NAME];                         /* the pool of the four lists below */
} import_tables;
extern import_tables *g_imp;
extern const om_pgs_env *g_imp_env;
extern om_pgs_imp *g_imp_result;

/* pgsimp.c: the sources' folders, every game of them, and what is told */
typedef struct { char (*name)[FOLDER_NAME]; uint32_t n, cap, over; } folder_list;
extern folder_list g_kai, g_rings, g_rings_slots, g_own; /* g_rings_slots: '0' + the slot, then the folder's name */
void product_of(const char *folder, char out[OM_GID_MAX + 1]);   /* "" for a name that is no game's */
int import_stop(void);                                  /* asked between two files and between two games */
void import_say_count(void);
void progress_game(const char *folder);
void progress_copy(const char *path, uint32_t total);
void progress_bytes(uint32_t n);
void progress_saves(uint32_t n);
void skip_file(const char *path, const char *why);
void skip_count(const char *path, const char *why, uint32_t n);

/* pgsimpgame.c: a game's folders in the sources, and which of Aether's they go to */
int import_game(const char *product);

/* pgsimpslot.c: the saves of up to IMP_SOURCES folders into one slot's folder */
#define IMP_SOURCES 12
typedef struct { char path[PATHMAX]; uint8_t kai; } import_source;
/* a save the slot holds in another version is counted; into its ALT/; or all of them there */
enum { CONFLICT_COUNTS, ALL_TO_ALT, CONFLICT_TO_ALT };
int import_slot(const char *dest, uint32_t slot, const import_source *from, uint32_t n, uint16_t *subfolders, int mode);
extern uint32_t g_ngeneral_id;                          /* of g_imp->general_id */
extern uint8_t g_into_general;                          /* the versions copied now go there */
void add_general_id(uint32_t id);

/* pgsimpfile.c: files compared and copied; a file is read in pieces through g_imp_env->rec and chk */
int same_save(const char *a, const uint8_t *a_hdr, const char *b, const uint8_t *b_hdr);   /* 1, 0, or < 0 */
int folder_read(folder_saves *f, const char *path);
/* 1: a file of f holds that version; *any: f has the record at all */
int folder_has(const folder_saves *f, const char *dir, const char name[12], const char *path, const uint8_t *hdr,
               int *any);
int copy_save(folder_saves *f, const char *dir, const char name[12], const char *from, uint32_t size);
int copy_big_save(folder_saves *f, const char *dir, const char name[12], const char *from, uint32_t size);
#endif
