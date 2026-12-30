/* menu/launcher/pgsrun.c -- see pgsrun.h; pgsparts.h says which file has what. BSD-3-Clause. */
#include "pgsparts.h"

const om_pgs_env *g_env;
om_pgs_result *g_result;
char g_set_label[OM_GID_MAX + 16];
uint32_t g_torn_seen, g_torn_kept, g_damaged_left, g_nameless;

/* --- what the player is told -------------------------------------------------------------------------------------- */
void swap_say(const char *line) { if (g_env->say) g_env->say(line); }

static int is_library_error(int rc)
{
    return (rc >= OM_BUP_NON && rc <= OM_BUP_BROKEN) || (rc <= OM_BRAM_E_NOLIB && rc >= OM_BRAM_E_SMPC);
}

int swap_fail(int op, int rc, const char *line)
{
    char text[64];
    if (g_result->rc) return g_result->rc;
    g_result->rc = rc ? rc : -1;
    g_result->op = (uint8_t)op;
    if (!line && rc == OM_BRAM_E_UNSTEADY) line = "SAVES: NOT READ CLEARLY, TRY AGAIN";
    if (line)
        put_cut(g_result->line, line, OM_PGS_MSG);
    else if (is_library_error(rc))
        om_bup_msg(g_result->line, OM_PGS_MSG, om_pgs_op_name((uint32_t)op), rc);
    else {
        put_int(put_text(put_text(put_text(text, "SAVES: "), om_pgs_op_name((uint32_t)op)), " FAILED rc="), rc);
        put_cut(g_result->line, text, OM_PGS_MSG);
    }
    return g_result->rc;
}

static uint8_t s_only_differs;                          /* the notice is differs_notice's: a damaged save goes before it */

/* the first one of a run; "<whose>:" fills the first row of 40, the rest is the second (lseq.c) */
void differs_notice(const char *whose)
{
    char line[OM_PGS_NOTICE];
    uint32_t n = (uint32_t)strlen(whose);
    if (g_result->notice[0]) return;
    if (n > 38) n = 38;
    memcpy(line, whose, n);
    line[n++] = ':';
    while (n < 40) line[n++] = ' ';
    strcpy(line + 40, "IMPORTED SAVE DIFFERS - KEPT BOTH");
    swap_notice(line);
    s_only_differs = 1;
}

void swap_notice(const char *line)
{
    s_only_differs = 0;
    put_cut(g_result->notice, line, OM_PGS_NOTICE);
}

void swap_more(const char *line)
{
    char (*more)[OM_PGS_NOTICE] = g_result->more;
    if (more[0][0] && !strcmp(more[0], line)) return;
    put_cut(more[more[0][0] != 0], line, OM_PGS_NOTICE);
}

static void torn_notice(void)
{
    char line[OM_PGS_NOTICE + 16];
    if (g_result->notice[0] && !s_only_differs) return;
    if (!g_torn_seen && g_damaged_left) {
        g_torn_seen = g_damaged_left;
        strcpy(g_set_label, g_journal.s.want_gid);
    }
    if (!g_torn_seen) {
        if (g_nameless) swap_notice("SAVE WITH A BAD NAME IN CONSOLE MEMORY: LEFT THERE, NOT COPIED");
        return;
    }
    put_text(put_text(put_text(line, g_set_label[0] ? g_set_label : "SAVES"), ": DAMAGED SAVE IN CONSOLE MEMORY, "),
             g_torn_kept ? "KEPT THE CARD COPY" : "NO COPY ON THE CARD");
    swap_notice(line);
}

om_pgs_prog g_progress;
static void progress_show(void) { if (g_env->prog) g_env->prog(&g_progress); }

void progress_step(uint32_t step, uint32_t steps, const char *name)
{
    g_progress.step = step;
    g_progress.steps = steps;
    put_cut(g_progress.stage, name, sizeof g_progress.stage);
    g_progress.file[0] = 0;
    g_progress.file_done = g_progress.file_total = 0;
    progress_show();
}

void progress_file(const char *file, uint32_t len, int done)
{
    put_cut(g_progress.file, file, sizeof g_progress.file);
    g_progress.file_total = len;
    g_progress.file_done = done ? len : 0;
    g_progress.beat++;
    progress_show();
}

/* --- the wanted slot's folder ------------------------------------------------------------------------------------- */
static int card_unreadable(int rc) { return swap_fail(OM_OP_COUNT, rc, "SAVES: SD CARD UNREADABLE"); }

/* "SAVES/<product>" is the game's folder while "SAVES/<product>[<areas>]" is not there (pgsplan.h want_po) */
static int find_product_only(const char *gid, uint8_t *product_only)
{
    char dir[OM_PGS_DIR], path[PATHMAX];
    int rc;
    *product_only = 0;
    if (!gid[0] || om_pgs_product_dir(dir, gid)) return 0;
    card_path(path, dir, 0);
    if ((rc = card_exists(path)) <= 0) return rc;
    if (om_pgs_slot_dir(dir, gid, 0)) return 0;
    card_path(path, dir, 0);
    if ((rc = card_exists(path)) < 0) return rc;
    *product_only = (uint8_t)!rc;
    return 0;
}

static int resolve_folders(om_pgs_state *s)
{
    int rc = 0;
    s->want_po = 0;
    if (s->want_pgs) rc = find_product_only(s->want_gid, &s->want_po);
    if (rc) return card_unreadable(rc);
    if (s->has_marker && s->want_pgs && !strcmp(s->marker_gid, s->want_gid)) { s->marker_po = s->want_po; return 0; }
    s->marker_po = 0;
    if (s->has_marker) rc = find_product_only(s->marker_gid, &s->marker_po);
    return rc ? card_unreadable(rc) : 0;
}

/* the wanted slot's folder is there and Aether never loaded it: no OM_PGS_STAMP in it */
static int resolve_first_load(om_pgs_state *s)
{
    char dir[OM_PGS_DIR], path[PATHMAX];
    int rc;
    s->first_load = 0;
    if (!s->want_pgs || !s->slot_exists || om_pgs_slot_dir_po(dir, s->want_gid, s->want_slot, s->want_po)) return 0;
    card_path(path, dir, OM_PGS_STAMP);
    if ((rc = card_exists(path)) < 0) return card_unreadable(rc);
    s->first_load = (uint8_t)!rc;
    return 0;
}

/* --- the same slot again ------------------------------------------------------------------------------------------ */
static int load_failed(int rc) { return swap_fail(OM_OP_LOAD_DIR_TO_BRAM, rc, 0); }

/* a version the memory's own won against, when there was no list to say so: from now on it counts as loaded */
static void note_older_version(uint32_t len)
{
    uint32_t records, id;
    if (!bram_list(&records) && bram_find(g_env->rec, records) >= 0 && file_version(g_env->rec, len, &id))
        version_add_loaded(id);
}

/* What each file of the slot's current set is for, now that the memory was played on; *need: the blocks of the records
 * it lacks or holds damaged. */
static int weigh_card_copies(const char *current, uint32_t n, uint32_t *need)
{
    char path[PATHMAX];
    uint32_t i, len, id;
    int rc, had_list = versions_listed();
    version_verdict v;
    *need = 0;
    for (i = 0; i < n; i++) {
        candidate_path(path, current, i);
        if ((rc = card_read(path, g_env->rec, &len)) != 0) return load_failed(rc);
        if ((rc = version_use(len, !g_held.version[i].alternate, &v)) != 0) return load_failed(rc);
        if (v.use == VERSION_ALTERNATE && !g_held.version[i].alternate && file_version(g_env->rec, len, &id)
            && !version_was_told(id)) {
            differs_notice(g_journal.s.want_gid);
            version_add_told(id);
        }
        if (v.use == VERSION_FILL) { *need += header_blocks(g_env->rec); g_torn_seen += (uint32_t)v.torn; }
        else if (!had_list) note_older_version(len);
    }
    return 0;
}

static int write_card_copies(const char *current, uint32_t n)
{
    char path[PATHMAX];
    uint32_t i, len;
    int rc;
    version_verdict v;
    om_bup_dir d;
    for (i = 0; i < n; i++) {
        candidate_path(path, current, i);
        if ((rc = card_read(path, g_env->rec, &len)) != 0) return load_failed(rc);
        if ((rc = version_use(len, !g_held.version[i].alternate, &v)) != 0) return load_failed(rc);
        if (v.use != VERSION_FILL) continue;
        if ((rc = om_bup_decode_hdr(g_env->rec, len, &d)) != 0) return load_failed(rc);
        if ((rc = bram_write_save(&d, g_env->rec + OM_BUP_HDR)) != 0) return load_failed(rc);
    }
    return 0;
}

/* the slot's records the memory lacks (an import) or holds damaged; when they do not fit, the launch goes on */
static int load_card_copies(void)
{
    const om_pgs_state *s = &g_journal.s;
    char dir[OM_PGS_DIR], current[OM_PGS_DIR], line[OM_PGS_MSG];
    om_bram_info info;
    uint32_t n, need;
    int rc;
    if (om_pgs_slot_dir_po(dir, s->want_gid, s->want_slot, s->want_po)) return 0;
    if ((rc = versions_load(dir)) != 0) return load_failed(rc);
    if ((rc = current_set(dir, current)) != 0 || (rc = candidates(current, &n)) != 0) return load_failed(rc);
    if ((rc = weigh_card_copies(current, n, &need)) != 0) return rc;
    if (!need) return 0;
    if ((rc = om_bram_info_get(0, &info)) != 0) return swap_fail(OM_OP_CHECK_FITS, rc, 0);
    if (need > info.freeblock) {                        /* a damaged record's own blocks are not counted as free */
        om_pgs_fit_msg(line, sizeof line, need, info.blocksize);
        swap_notice(line);
        return 0;
    }
    if (g_torn_seen) {                                  /* written over by the card's copies */
        if ((rc = keep_damaged()) != 0) return swap_fail(OM_OP_QUARANTINE, rc, 0);
        strcpy(g_set_label, s->want_gid);
        g_torn_kept = g_torn_seen;
    }
    swap_say("SAVES: LOADING CARD COPIES");
    return write_card_copies(current, n);
}

/* no swap: the memory holds the wanted slot already */
static int same_slot(void)
{
    int rc;
    if ((rc = load_card_copies()) != 0) return rc;
    if ((rc = active_refresh()) != 0) return swap_fail(OM_OP_WRITE_MARKER, rc, 0);
    stamp_loaded();                                     /* a mark a cut may have missed */
    return 0;
}

/* --- a run -------------------------------------------------------------------------------------------------------- */
/* what the launch asks for: saves 0 off, 1 on, 2 on and a new slot starts with the general set */
typedef struct { uint8_t saves, slot; const char *gid; } request;

static int read_journal(int *found)
{
    uint32_t len = 0;
    int rc = om_sdw_read_file(state_file(OM_PGS_JOURNAL), g_env->chk, OM_PGS_REC, &len);
    *found = 0;
    if (rc && rc != OM_SDW_NOFILE) return swap_fail(OM_OP_COUNT, rc, "SAVES: JOURNAL.TXT UNREADABLE");
    *found = rc == 0 && len > 0;
    if (*found && om_pgs_journal_parse((const char *)g_env->chk, len, &g_journal))
        return swap_fail(OM_OP_COUNT, OM_E_FIELD, "SAVES: JOURNAL.TXT BAD (SEE SPEC 5.17)");
    return 0;
}

/* saves are off and no session is open: nothing to swap */
static int is_idle(int journal, const request *want, int *idle)
{
    uint32_t len = 0;
    int rc;
    *idle = 0;
    if (journal || want->saves) return 0;
    rc = state_read(OM_PGS_ACTIVE, &len);
    *idle = rc == OM_SDW_NOFILE;
    return rc && !*idle ? swap_fail(OM_OP_COUNT, rc, "SAVES: ACTIVE.TXT UNREADABLE") : 0;
}

/* the memory as the last session left it, before anything changes it */
static void back_up_memory(void)
{
    om_pgs_bak b;
    swap_say("BRAM BACKUP");
    om_pgs_backup_rel(g_result->rel);
    om_pgs_backup(g_env, g_env->date ? g_env->date : "", &b, g_result->bak_notice);
    om_pgs_backup_rel(0);
    bram_forget();
    g_result->bak_written = b.written;
    g_result->bak_same = b.same;
    g_result->bak_records = b.records;
    g_result->bak_seq = b.seq;
    g_result->bak_rc = b.rc;
}

/* the library's Init and the backup. *stop: the run ends here, by its rc a failure or not */
static int open_memory(int idle, int *stop)
{
    int rc;
    *stop = 1;
    g_result->ran = 1;
    bram_forget();
    if ((rc = om_bram_init(g_env->lib, g_env->work)) == OM_BUP_UNFORMAT) {
        swap_notice(OM_PGS_UNFORMAT_NOTICE);
        return 0;
    }
    if (rc && idle) {                                   /* only the backup was wanted: the launch goes on */
        om_bup_msg(g_result->bak_notice, OM_PGS_MSG, "BACKUP", rc);
        g_result->bak_rc = rc;
        return 0;
    }
    if (rc) return swap_fail(OM_OP_COUNT, rc, 0);
    if (g_env->backup) back_up_memory();
    *stop = g_env->backup && idle;
    return 0;
}

/* *foreign: another menu or a memory manager was here. The marker counts only with its own ACTIVE.TXT, and ACTIVE.TXT
 * without a marker means that the marker is gone. */
static int read_marker_and_active(session *marker, int *foreign)
{
    session active;
    int rc;
    memset(&active, 0, sizeof active);
    *foreign = 0;
    if ((rc = marker_read(marker)) != 0 && rc != OM_E_FIELD) return swap_fail(OM_OP_COUNT, rc, 0);
    if (!rc && (rc = active_read(&active)) != 0 && rc != OM_E_FIELD) return swap_fail(OM_OP_COUNT, rc, 0);
    if (active.has) g_last_nonce = active.nonce;
    if (rc || marker->has != active.has) *foreign = 1;
    else if (marker->has)
        *foreign = strcmp(marker->gid, active.gid) || marker->slot != active.slot || marker->nonce != active.nonce;
    return 0;
}

/* a foreign memory goes to the quarantine, so the marker is asked for twice */
static int read_session(session *marker, int *foreign)
{
    session again;
    int rc, still, listed;
    if ((rc = read_marker_and_active(marker, foreign)) != 0) return rc;
    if ((rc = bram_lists(OM_PGS_MARKER, &listed)) != 0) return swap_fail(OM_OP_COUNT, rc, 0);
    if (listed != marker->has) return swap_fail(OM_OP_COUNT, OM_BRAM_E_UNSTEADY, 0);
    if (!*foreign) return 0;
    if ((rc = read_marker_and_active(&again, &still)) != 0) return rc;
    return still && !memcmp(marker, &again, sizeof again) ? 0 : swap_fail(OM_OP_COUNT, OM_BRAM_E_UNSTEADY, 0);
}

static int describe_launch(const session *marker, const request *want)
{
    om_pgs_state *s = &g_journal.s;
    char dir[OM_PGS_DIR], path[PATHMAX];
    int rc;
    memset(&g_journal, 0, sizeof g_journal);
    s->has_marker = marker->has;
    strcpy(s->marker_gid, marker->gid);
    s->marker_slot = marker->slot;
    s->want_slot = want->slot;
    s->want_pgs = (uint8_t)(want->saves && want->gid && !om_gameid_check(want->gid));
    if (s->want_pgs) strcpy(s->want_gid, want->gid);
    s->share = want->saves == 2;
    if ((rc = resolve_folders(s)) != 0) return rc;
    if (s->want_pgs && om_pgs_slot_dir_po(dir, want->gid, want->slot, s->want_po) == 0) {
        card_path(path, dir, 0);
        if ((rc = card_exists(path)) < 0) return card_unreadable(rc);
        s->slot_exists = (uint8_t)rc;
    }
    return resolve_first_load(s);
}

/* the swap this launch needs, if any; OM_PGS_E_FOREIGN as run_swap */
static int swap_for_launch(const session *marker, const request *want)
{
    om_pgs_op ops[OM_PGS_MAX_OPS];
    uint32_t n;
    int rc;
    if ((rc = describe_launch(marker, want)) != 0) return rc;
    if ((rc = om_pgs_plan(&g_journal.s, ops, OM_PGS_MAX_OPS, &n)) != 0)
        return swap_fail(OM_OP_COUNT, rc, "SAVES: NO PLAN (SLOT/GAME ID)");
    if (!n) return g_journal.s.want_pgs && g_journal.s.has_marker ? same_slot() : 0;
    if ((rc = bram_fingerprint(&g_journal.fp, &g_journal.fn)) != 0) return swap_fail(OM_OP_COUNT, rc, 0);
    if ((rc = plan_generation(ops, n)) != 0)            /* before the first journal line, which names it */
        return swap_fail(OM_OP_ARCHIVE_BRAM_TO, rc, rc == OM_E_FULL ? "SAVES FULL: 99999 GENERATIONS" : 0);
    swap_say("SAVE SWAP - KEEP THE POWER ON");
    return run_swap(0, 0, 0, 0);
}

/* a foreign memory is quarantined, once, and the launch planned again */
static int swap_or_quarantine(const request *want)
{
    session marker;
    int rc, tries, foreign;
    for (tries = 0; tries < 2; tries++) {
        if ((rc = read_session(&marker, &foreign)) != 0) return rc;
        if (foreign && tries) return swap_fail(OM_OP_COUNT, OM_E_FIELD, "SAVES: MARKER STILL FOREIGN");
        if (!foreign) {
            rc = swap_for_launch(&marker, want);
            if (rc != OM_PGS_E_FOREIGN) return rc;
            if (tries) return swap_fail(OM_OP_CLEAR_BRAM_EXCEPT_MARKER, rc, "SAVES: BRAM NOT ON THE CARD");
        }
        if ((rc = quarantine_foreign()) != 0) return rc;
    }
    return 0;
}

static int finish_last_swap(void)
{
    int rc;
    g_result->resumed = 1;
    swap_say("RESUMING SAVE SWAP");
    if ((rc = resolve_folders(&g_journal.s)) != 0 || (rc = resolve_first_load(&g_journal.s)) != 0) return rc;
    return resume_swap();
}

static void begin(const om_pgs_env *e, om_pgs_result *r)
{
    g_env = e;
    g_result = r;
    memset(r, 0, sizeof *r);
    memset(&g_progress, 0, sizeof g_progress);
    g_torn_seen = g_torn_kept = g_damaged_left = g_nameless = 0;
    g_set_label[0] = 0;
    state_begin();
    versions_begin();
    ops_begin();
    card_begin();
}

static int run(const request *want)
{
    int rc, journal, idle, stop, kai;
    if ((rc = read_journal(&journal)) != 0) return rc;
    if ((rc = is_idle(journal, want, &idle)) != 0) return rc;
    if (idle && !g_env->backup) return 0;
    if ((rc = open_memory(idle, &stop)) != 0 || stop) return rc;
    if ((rc = bram_lists(OM_PGS_KAI_MARKER, &kai)) != 0) return swap_fail(OM_OP_COUNT, rc, 0);
    if (kai) {                                          /* Kai holds a game's set in the memory; the journal stays */
        g_result->paused = 1;
        swap_notice("SAVES: KAI'S PSEUDO_BRAM IN BRAM, NO SWAP");
        return 0;
    }
    if (journal && (rc = finish_last_swap()) != 0) return rc;
    return swap_or_quarantine(want);
}

int om_pgs_run(const om_pgs_env *e, uint8_t saves, uint8_t slot, const char *gid, om_pgs_result *r)
{
    request want = { saves, slot, gid };
    int rc;
    uint32_t t0 = e->now_us ? e->now_us() : 0;
    begin(e, r);
    rc = run(&want);
    if (e->now_us) r->t_ms = (e->now_us() - t0) / 1000u;
    torn_notice();
    r->torn = (uint8_t)(g_torn_seen > 255u ? 255u : g_torn_seen);
    r->torn_kept = (uint8_t)(g_torn_kept > 255u ? 255u : g_torn_kept);
    return rc;
}
