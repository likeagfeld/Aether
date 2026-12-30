/* menu/launcher/pgsrun.h -- the save swap of a launch, see pgsrun.c. BSD-3-Clause. */
#ifndef OM_PGSRUN_H
#define OM_PGSRUN_H
#include <stdint.h>
#include "bram.h"
#include "bupfile.h"
#include "pgsplan.h"
#include "sdwrite.h"

#define OM_PGS_SAVES   "/aether/SAVES"
#define OM_PGS_ACTIVE  "/aether/SAVES/ACTIVE.TXT"
#define OM_PGS_JOURNAL "/aether/SAVES/JOURNAL.TXT"
#define OM_PGS_GENLIST "/aether/SAVES/GENLIST.TXT"   /* the general set's loaded versions */
#define OM_PGS_REC     (OM_BUP_HDR + 32768u + 4u)   /* one .BUP file of a record up to the whole 32 KB, + read slack */
#define OM_PGS_LIST    512u                         /* records listed: 512 blocks, so a full BRAM never overflows */
#define OM_PGS_ENTS    256u                         /* entries of one SD folder (more fails before CLEAR) */
#define OM_PGS_ENAME   96u                          /* longest file name read (a longer one fails before CLEAR) */
#define OM_PGS_MSG     41u
#define OM_PGS_NOTICE  81u                          /* two text rows */
/* The console's internal memory is not formatted: no save is swapped, the launch goes on (Manage saves
 * formats it). */
#define OM_PGS_UNFORMAT_NOTICE "UNFORMATTED SAVE MEMORY, SAVES SKIPPED: FORMAT IN MANAGE SAVES"
#define OM_PGS_E_FOREIGN (-150)                     /* internal: BRAM is not what the journal or the plan expects */

typedef struct { char name[OM_PGS_ENAME]; uint8_t hdr[OM_BUP_HDR]; uint8_t isdir, win; } om_pgs_ent;
struct om_pgs_prog;
/* every buffer 4-aligned; om_pgs_arena_split carves them out of one block of OM_PGS_ARENA bytes */
typedef struct {
    uint8_t *lib, *work;              /* OM_BRAM_LIB_BYTES + OM_BRAM_GUARD, OM_BRAM_WORK_BYTES + OM_BRAM_GUARD */
    om_bup_dir *list;                 /* OM_PGS_LIST */
    char (*taken)[OM_PGS_FNAME];      /* OM_PGS_LIST */
    om_pgs_ent *ents;                 /* OM_PGS_ENTS */
    uint8_t *rec, *chk;               /* OM_PGS_REC each */
    uint8_t *scr;                     /* 2,048 B + 4 */
    om_sdw_gap_fn gap;                /* between SD chunks (launcher: lgap.c), may be NULL */
    void (*say)(const char *line);    /* the step screen's status line, may be NULL */
    uint32_t (*nonce)(void);          /* a new session nonce (launcher: lgap.c om_lnonce); NULL = a counter */
    /* pgsbak.h: 1 = the BRAM backup runs right after the library's Init, before any resume or swap;
     * date = "YYYYMMDD-HHMMSS" or "" (the console clock was not set) */
    uint8_t backup;
    const char *date;
    /* the import's live progress (pgsbak.h om_pgs_prog), may be NULL: called at each game, save and piece */
    void (*prog)(const struct om_pgs_prog *p);
    /* the import's cancel (B held), may be NULL: asked only between files and between games */
    int (*cancel)(void);
    /* The import never sets it. */
    uint8_t rel;
    /* with rel: the fewest records or files an op names for it to s_chdir into that save folder for them (pgscard.c
     * card_chdir_set); 0 = 4, 255 = never (the host tests force it on and off) */
    uint8_t deep;
    uint32_t (*now_us)(void);
} om_pgs_env;
#define OM_PGS_ARENA (OM_BRAM_LIB_BYTES + OM_BRAM_WORK_BYTES + 2u * OM_BRAM_GUARD + OM_PGS_LIST * sizeof(om_bup_dir) \
                      + OM_PGS_LIST * OM_PGS_FNAME + OM_PGS_ENTS * sizeof(om_pgs_ent) + 2u * OM_PGS_REC + 2052u + 64u)
void om_pgs_arena_split(om_pgs_env *e, uint8_t *arena);   /* arena: OM_PGS_ARENA bytes, 4-aligned */

typedef struct {
    int rc;                           /* 0, or the failing call's rc */
    uint8_t op;                       /* the failing op (OM_OP_*) */
    uint8_t ran;                      /* 1 = the backup library was used */
    uint8_t resumed;                  /* 1 = a journal was found and resumed */
    uint8_t undone;                   /* 1 = the failed swap was undone: BRAM is as it was */
    uint8_t foreign;                  /* 1 = BRAM was foreign: quarantined and the general set given back */
    uint8_t paused;                   /* 1 = Kai's PSEUDO_BRAM is in BRAM: no swap this launch */
    uint8_t rel;                      /* 1 = env.rel took: this run named its files from /aether */
    char line[OM_PGS_MSG];            /* the error line ("SAVES: 38 KB DO NOT FIT IN 32 KB BRAM", ...) */
    char notice[OM_PGS_NOTICE];
    uint8_t torn;                     /* torn BRAM records met */
    uint8_t torn_kept;                /* their card copies kept current (carried into the new generation) */
    /* the BRAM backup's outcome (env.backup), and its notice ("" = none) */
    uint8_t bak_written, bak_same;
    uint16_t bak_records;
    uint32_t bak_seq;
    int bak_rc;
    char bak_notice[OM_PGS_MSG];
    /* env.now_us: the whole run (ms), a stat named from the card root and one named from /aether (us); 0 = not timed */
    uint32_t t_ms, t_root_us, t_rel_us;
    char more[2][OM_PGS_NOTICE];      /* said after notice ("" = none): about the general saves, nothing wrong */
    uint8_t general_full;             /* the general saves are among those that do not fit */
} om_pgs_result;

int om_pgs_run(const om_pgs_env *e, uint8_t saves, uint8_t slot, const char *gid, om_pgs_result *r);
#endif
