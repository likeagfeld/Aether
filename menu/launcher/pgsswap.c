/* menu/launcher/pgsswap.c -- a plan run, undone or resumed, see pgsparts.h. BSD-3-Clause. */
#include "pgsparts.h"

/* --- the journal's plan ------------------------------------------------------------------------------------------- */
static int journal_plan(int undo, om_pgs_op *ops, uint32_t *n)
{
    return undo ? om_pgs_undo(&g_journal.s, ops, OM_PGS_MAX_OPS, n) : om_pgs_plan(&g_journal.s, ops, OM_PGS_MAX_OPS, n);
}

/* where the forward plan has op; its length when it has none, OM_PGS_MAX_OPS when there is no plan */
static uint32_t find_op(int op)
{
    om_pgs_op ops[OM_PGS_MAX_OPS];
    uint32_t n = 0, i;
    if (journal_plan(0, ops, &n)) return OM_PGS_MAX_OPS;
    for (i = 0; i < n && ops[i].op != op; i++) ;
    return i;
}

/* the first operation that changes the memory; 0 without a plan */
static uint32_t clear_index(void)
{
    uint32_t i = find_op(OM_OP_CLEAR_BRAM_EXCEPT_MARKER);
    return i == OM_PGS_MAX_OPS ? 0 : i;
}

static int op_at(int undo, uint32_t i)
{
    om_pgs_op ops[OM_PGS_MAX_OPS];
    uint32_t n = 0;
    if (journal_plan(undo, ops, &n)) return 0;
    return i < n ? ops[i].op : 0;
}

/* --- running it --------------------------------------------------------------------------------------------------- */
/* The journal is written before the first operation and before CLEAR; VERIFY writes it once more itself. *at: the
 * operation that failed. */
static int run_plan(int undo, uint32_t from, uint8_t phase, int resumed, uint32_t *at)
{
    om_pgs_op ops[OM_PGS_MAX_OPS];
    uint32_t n, i;
    int rc = journal_plan(undo, ops, &n);
    *at = from;
    if (rc) return rc;
    for (i = from; i < n; i++) {
        *at = i;
        progress_step(i + 1, n, om_pgs_op_name(ops[i].op));
        if (i == from ? !resumed : !undo && ops[i].op == OM_OP_CLEAR_BRAM_EXCEPT_MARKER)
            if ((rc = journal_write((uint8_t)i, 0, (uint8_t)undo)) != 0) return rc;
        if ((rc = run_operation(ops, n, i, i == from ? phase : 0, undo)) != 0) return rc;
    }
    return 0;
}

/* The slot's folder marked as loaded once (pgsplan.h first_load). Best effort: a missing mark only means one more
 * comparison with the general set. */
void stamp_loaded(void)
{
    static const uint8_t nothing[4] = { 0, 0, 0, 0 };
    const om_pgs_state *s = &g_journal.s;
    om_pgs_op ops[OM_PGS_MAX_OPS];
    char dir[OM_PGS_DIR], path[PATHMAX];
    uint32_t n, i;
    if (!s->want_pgs || s->foreign || om_pgs_plan(s, ops, OM_PGS_MAX_OPS, &n)) return;
    if (om_pgs_slot_dir_po(dir, s->want_gid, s->want_slot, s->want_po)) return;
    for (i = 0; i < n && !(ops[i].op == OM_OP_LOAD_DIR_TO_BRAM && !strcmp(ops[i].dir, dir)); i++) ;
    if (i == n && n) return;                            /* n 0: the memory held this slot already */
    if (s->slot_exists && !s->first_load) return;       /* the mark was there at the start */
    card_path(path, dir, OM_PGS_STAMP);
    if (card_exists(path) == 0) om_sdw_write_file(path, nothing, 0, 0, g_env->scr, g_env->gap, 0);
}

/* back to the saves before the swap; the error screen still names the operation that failed */
static int undo_swap(void)
{
    uint8_t failed = g_result->op;
    uint32_t at;
    int rc;
    swap_say("SAVE SWAP FAILED, UNDOING");
    rc = run_plan(1, 0, 0, 0, &at);
    if (rc == 0 && state_delete(OM_PGS_JOURNAL) == 0) g_result->undone = 1;
    g_result->op = failed;
    return rc == OM_PGS_E_FOREIGN ? rc : g_result->rc;
}

/* The swap in g_journal, from operation `from` on. OM_PGS_E_FOREIGN: a CLEAR found a record that is not on the card and
 * deleted nothing; the caller quarantines the memory. A journal that stays is finished by the next launch. */
int run_swap(int undo, uint32_t from, uint8_t phase, int resumed)
{
    uint32_t at;
    int rc;
    if (!undo) g_memory_imaged = 0;
    rc = run_plan(undo, from, phase, resumed, &at);
    if (!rc) {
        if (state_delete(OM_PGS_JOURNAL)) return swap_fail(OM_OP_COUNT, OM_E_FIELD, "SAVES: JOURNAL.TXT NOT DELETED");
        if (!undo) stamp_loaded();                      /* behind the journal: a resume never sees the mark appear */
        return 0;
    }
    if (rc == OM_PGS_E_FOREIGN) return rc;
    swap_fail(op_at(undo, at), rc, 0);
    if (undo) return g_result->rc;                      /* its journal stays */
    if (op_at(undo, at) == OM_OP_VERIFY_DIR && g_journal.ph >= 1) return g_result->rc;  /* half marked: stays */
    if (at < clear_index()) {                           /* the memory is untouched, and the marker right about it */
        state_delete(OM_PGS_JOURNAL);
        return g_result->rc;
    }
    return undo_swap();
}

/* --- a memory Aether did not leave -------------------------------------------------------------------------------- */
int quarantine_next(const char *parent, uint32_t *n)
{
    char path[PATHMAX];
    uint32_t max = 0, k = 0;
    int len = 0, rc;
    card_path(path, parent, 0);
    om_yield();
    if ((rc = s_opendir(aligned_name(path))) < 0) {
        if (!card_absent(rc)) return card_rc(rc);
    } else
        while ((len = card_next_entry()) > 0) {
            const char *c = ENTRY->name;
            uint32_t v = 0;
            if (!(++k & 15u)) om_yield_draw();
            while (*c >= '0' && *c <= '9' && v < 100000u) v = v * 10u + (uint32_t)(*c++ - '0');
            if (!*c && c != ENTRY->name && v > max) max = v;
        }
    if ((rc = om_sdw_list_end(len)) != 0) return rc;
    if (max >= 65535u) return swap_fail(OM_OP_QUARANTINE, OM_E_FULL, "SAVES: _QUARANTINE FULL, CLEAN IT ON A PC");
    *n = max + 1u;
    return 0;
}

/* It is copied to a new quarantine folder, the general set comes back and the marker goes: a plan with a journal like
 * any other. */
int quarantine_foreign(void)
{
    char line[OM_PGS_NOTICE + 8];
    uint32_t q;
    int rc;
    memset(&g_journal, 0, sizeof g_journal);
    g_memory_verified = 0;
    if ((rc = quarantine_next(OM_PGS_QUAR, &q)) != 0) return rc;
    g_journal.s.foreign = 1;
    g_journal.s.qnum = (uint16_t)q;
    if ((rc = bram_fingerprint(&g_journal.fp, &g_journal.fn)) != 0) return swap_fail(OM_OP_COUNT, rc, 0);
    g_result->foreign = 1;
    swap_say("CONSOLE SAVES CHANGED: KEEPING A COPY");
    rc = run_swap(0, 0, 0, 0);
    if (rc == OM_PGS_E_FOREIGN)                         /* cannot happen: the folder holds every readable record */
        return swap_fail(OM_OP_QUARANTINE, rc, "SAVES: QUARANTINE DOES NOT COVER BRAM");
    if (rc) return rc;
    /* two rows of 40 (lseq.c splits there): what happened, then where the copy is */
    put_int(put_text(line, "CONSOLE SAVES CHANGED SINCE LAST TIME.  COPY KEPT ON THE CARD: _QUARANTINE/"), (int)q);
    swap_notice(line);
    return 0;
}

/* --- resuming ----------------------------------------------------------------------------------------------------- */
/* The memory must be the one the journal names. A fingerprint sees names, dates and sizes only: until the archive is
 * verified its files are compared again, and a difference means a foreign memory. */
static int check_before_clear(void)
{
    om_pgs_op ops[OM_PGS_MAX_OPS];
    char made[OM_PGS_DIR], current[OM_PGS_DIR];
    uint32_t n, fp, verify = find_op(OM_OP_VERIFY_DIR);
    uint16_t records;
    int rc;
    if ((rc = bram_fingerprint(&fp, &records)) != 0) return rc;
    if (fp != g_journal.fp || records != g_journal.fn) return OM_PGS_E_FOREIGN;
    if ((rc = journal_plan(0, ops, &n)) != 0 || verify >= n) return 0;
    if (g_journal.op > verify || (g_journal.op == verify && g_journal.ph)) return 0;
    if ((rc = archived_folder(ops[verify].dir, made)) != 0) return rc;
    if ((rc = versions_load(ops[verify].dir)) != 0) return rc;
    if ((rc = current_set(ops[verify].dir, current)) != 0) return rc;
    rc = verify_folder(made, current, g_journal.op < verify && g_journal.g);
    return rc == OM_E_CRC ? OM_PGS_E_FOREIGN : rc;
}

/* Changed since the cut, and not by Aether: a copy is kept and the launch plans afresh. */
static int drop_journal(void)
{
    char dir[OM_PGS_DIR], line[48];
    uint32_t q;
    int rc;
    if ((rc = quarantine_next(OM_PGS_QUAR, &q)) != 0 || (rc = om_pgs_q_dir(dir, q)) != 0
        || (rc = quarantine_memory(dir)) != 0)
        return swap_fail(OM_OP_QUARANTINE, rc, 0);
    if ((rc = state_delete(OM_PGS_JOURNAL)) != 0) return swap_fail(OM_OP_COUNT, rc, "SAVES: JOURNAL.TXT NOT DELETED");
    put_int(put_text(line, "BRAM CHANGED: COPY IN _QUARANTINE/"), (int)q);
    swap_notice(line);
    g_result->foreign = 1;
    return 0;
}

/* only while the memory is what the journal expects */
int resume_swap(void)
{
    int cleared = g_journal.undo || g_journal.op >= clear_index();
    int rc = cleared ? memory_on_card() : check_before_clear();
    if (rc == OM_PGS_E_FOREIGN) return cleared ? quarantine_foreign() : drop_journal();
    if (rc) return swap_fail(OM_OP_COUNT, rc, 0);
    rc = run_swap(g_journal.undo, g_journal.op, g_journal.ph, 1);
    return rc == OM_PGS_E_FOREIGN ? quarantine_foreign() : rc;
}
