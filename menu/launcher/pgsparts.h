/* menu/launcher/pgsparts.h -- what the files of the save swap share; pgsrun.c is the entry. BSD-3-Clause. */
#ifndef OM_PGSPARTS_H
#define OM_PGSPARTS_H
#include <string.h>
#include "om_fmt.h"
#include "pgsbak.h"
#include "pgsrun.h"
#include "pgsutil.h"
#include "savegen.h"
#include "yield.h"

/* pgsrun.c: a launch, from the journal it finds to the swap it needs */
extern const om_pgs_env *g_env;                         /* this run's buffers and hooks */
extern om_pgs_result *g_result;
int swap_fail(int op, int rc, const char *line);        /* the first failure is the one reported; its rc */
void swap_say(const char *line);
void swap_notice(const char *line);
void swap_more(const char *line);                        /* after the notice, when the launch goes on */
void differs_notice(const char *whose);                 /* "IMPORTED SAVE DIFFERS - KEPT BOTH" */
extern char g_set_label[OM_GID_MAX + 16];               /* whose saves were archived, for the damaged-save notice */
extern uint32_t g_torn_seen, g_torn_kept;               /* damaged records met; their card copies kept current */
extern uint32_t g_damaged_left, g_nameless;             /* what the memory still has of them (versions_append) */
extern om_pgs_prog g_progress;
void progress_step(uint32_t step, uint32_t steps, const char *name);
void progress_file(const char *file, uint32_t len, int done);

/* pgscard.c: names, folders and files on the card. A folder is named from below /aether ("SAVES/..."), a state file
 * by its whole name (OM_PGS_ACTIVE) */
void card_begin(void);                                  /* a new run: from the root, or from /aether (env.rel) */
void card_path(char out[PATHMAX], const char *dir, const char *file);
const char *state_file(const char *name);               /* as the card takes it from the working folder */
void card_chdir_home(void);                             /* to /aether */
void card_chdir_set(const char *dir, uint32_t files);   /* into dir when it is worth it for that many files */
int card_unlink(const char *path);                      /* 0 for a file that is gone already */
int card_mkdirs(const char *dir);
int card_mkdir_saves(void);
extern uint32_t g_entry_size[OM_PGS_ENTS];              /* of g_env->ents */
int card_list(const char *dir, uint32_t *n);            /* into g_env->ents; 0 entries for a folder that is not there */
/* Only for files a listing just named: an absent one is an error, never a "no file" answer. */
int card_read(const char *path, uint8_t *buf, uint32_t *len);
int card_put_save(const char *dir, const char *file, uint32_t len);   /* g_env->rec as a new file */
extern om_gen_scr g_gen_scratch;
int current_set(const char *dir, char out[OM_PGS_DIR]); /* the folder of dir's current saves (savegen.h) */
void current_sets_forget(void);
/* g_env->ents holds the saves of g_scan.dir with their headers (pgsset.c set_scan) */
extern struct scan { char dir[OM_PGS_DIR]; uint32_t n; uint8_t ok, strict; } g_scan;

/* pgsbram.c: the console's memory, its listing kept until something is written */
void bram_forget(void);
int bram_list(uint32_t *n);                             /* into g_env->list */
int bram_lists(const char *name, int *listed);
int bram_read(uint32_t i, const char name[12], uint8_t *buf, uint32_t cap, om_bup_dir *d);     /* listed record i */
int bram_write(const om_bup_dir *d, const uint8_t *data);
int bram_write_save(const om_bup_dir *d, const uint8_t *data);          /* a card's, tried twice; a wrong one is taken out */
int bram_delete(const char name[12]);
void bram_name(char out[12], const char *name);
int bram_save_name(uint32_t i, char name[12]);          /* of a listed record; 0: a reserved one, or none can ask for it */
int bram_fingerprint(uint32_t *fp, uint16_t *records);
int bram_read_listed(uint32_t i, char name[12], om_bup_dir *d);        /* into g_env->chk; OM_BUP_BROKEN: damaged */
int bram_check_listed(uint32_t i, char name[12]);       /* 0 or OM_BUP_BROKEN; g_env->chk may stay as it is */
int bram_find(const uint8_t *hdr, uint32_t n);          /* the listed record a save file's header names, or -1 */

/* pgsstate.c: JOURNAL.TXT, ACTIVE.TXT, GENLIST.TXT and the marker in the console's memory */
extern om_pgs_journal g_journal;
void state_begin(void);
int journal_write(uint8_t op, uint8_t phase, uint8_t undo);
int state_delete(const char *name);
int state_read(const char *name, uint32_t *len);        /* ACTIVE.TXT or GENLIST.TXT into g_env->chk */
typedef struct { uint8_t has; char gid[OM_GID_MAX]; uint8_t slot; uint32_t nonce; } session;
int marker_read(session *m);                            /* OM_E_FIELD: there, but not one of ours */
int active_read(session *a);
int marker_write(const char *gid, uint8_t slot);        /* and ACTIVE.TXT with it */
int marker_delete(void);
int active_refresh(void);
extern uint32_t g_last_nonce;                           /* the last session's; 0: none */

/* pgsvers.c: which versions of a folder's saves were loaded, told to the player, or imported and never loaded */
#define TOLD_MAX 64u
void versions_begin(void);
int versions_load(const char *dir);                     /* the folder of the session, or _GENERAL */
int versions_listed(void);                              /* 1: the last session left a list */
int version_was_loaded(uint32_t id);
int version_was_deleted(uint32_t id, int *deleted);     /* of a save the memory lacks; g_env->chk is used */
int version_was_told(uint32_t id);
int version_was_imported(uint32_t id);
void version_add_loaded(uint32_t id);
void version_add_told(uint32_t id);
void version_tell(uint32_t id);                         /* told in this run: for the list it writes */
/* the lists behind the file's first len1 bytes in g_env->rec; keep: with the versions of the list that was read */
/* the general saves missing in the console that did not count as deleted: kept over the games' sessions in ACTIVE.TXT */
void put_back_read(uint32_t len);                       /* from ACTIVE.TXT in g_env->chk */
int put_back_has(uint32_t id);
void put_back_done(void);                               /* the general set was loaded */
int versions_append(uint32_t len1, int keep, uint32_t *len);

/* pgsset.c: the saves of one folder, and copying the console's memory into one */
#define ALT_DIR "ALT"                                   /* a set's alternates: never loaded */
uint32_t header_blocks(const uint8_t *hdr);
int set_scan(int op, const char *dir, uint32_t *n, int strict);
int set_scan_current(int op, const char *dir, uint32_t *n, int strict, char current[OM_PGS_DIR]);
int set_has_copy(const char *dir, uint32_t len);        /* a file with the bytes of g_env->rec */
int set_or_alt_has_copy(const char *dir, uint32_t len);
/* what a save file of a current set is for, given the console's memory now; torn: the memory's own is damaged */
typedef struct { enum { VERSION_SKIP, VERSION_FILL, VERSION_ALTERNATE } use; int torn; } version_verdict;
int version_use(uint32_t len, int is_main, version_verdict *v);         /* the file is in g_env->rec; 0 or an error */
int copy_memory_to(const char *dir, const char *follows);
/* the files a current set and its ALT/ hold (candidates), or a slot's loaded records (slot_records) */
typedef struct { uint8_t hdr[OM_BUP_HDR]; char file[OM_PGS_FNAME]; uint8_t alternate, use; } candidate;
typedef struct { uint8_t hdr[OM_BUP_HDR]; char file[OM_PGS_FNAME]; uint32_t blocks; } slot_record;
extern union held { candidate version[OM_PGS_ENTS]; slot_record slot[OM_PGS_ENTS]; } g_held;
int candidates(const char *current, uint32_t *n);
void candidate_path(char out[PATHMAX], const char *current, uint32_t i);

/* pgscheck.c: is it on the card? */
extern uint8_t g_memory_verified;                       /* the archive holds the console's memory as it is now */
int verify_folder(const char *dir, const char *follows, int unfinished);
int archived_folder(const char *dir, char out[OM_PGS_DIR]);
int plan_generation(const om_pgs_op *ops, uint32_t n);
/* An image of the whole memory on the card when a record in it is damaged: before one is deleted or written over. */
int keep_damaged(void);
extern uint8_t g_memory_imaged;                         /* by this swap */
int memory_on_card(void);                               /* 0, or OM_PGS_E_FOREIGN: a record has no copy there */

/* pgsops.c: the operations of a plan (pgsplan.h) */
void ops_begin(void);
int run_operation(const om_pgs_op *ops, uint32_t n, uint32_t i, uint8_t phase, int undo);
int quarantine_memory(const char *dir);

/* pgsswap.c: a plan run from its first operation or from the journal, and undone when it fails */
int run_swap(int undo, uint32_t from, uint8_t phase, int resumed);
int resume_swap(void);
int quarantine_next(const char *parent, uint32_t *n);   /* the number of a new folder in it */
int quarantine_foreign(void);                           /* the memory is not what Aether left */
void stamp_loaded(void);
#endif
