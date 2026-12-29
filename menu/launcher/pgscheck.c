/* menu/launcher/pgscheck.c -- the save swap's checks that the console's memory is on the card, see pgsparts.h.
 * BSD-3-Clause. */
#include "pgsparts.h"

#define DAMAGED_DIR OM_PGS_QUAR "/DAMAGED"

/* Cleared by CLEAR (every write to the memory comes after it), by quarantine_foreign and at the start of a run; a
 * resume sets it only by running the check again itself. */
uint8_t g_memory_verified;
static uint8_t s_accounted[OM_PGS_LIST];                /* a listed record found in a file, or needing none */

/* --- a folder against the memory ---------------------------------------------------------------------------------- */
/* reserved and damaged records are never archived: accounted for; *intact counts the others */
static int count_records(uint32_t records, uint32_t *intact)
{
    char name[12];
    uint32_t i;
    int rc;
    *intact = 0;
    memset(s_accounted, 0, sizeof s_accounted);
    for (i = 0; i < records; i++) {
        if (om_pgs_reserved(g_env->list[i].name)) { s_accounted[i] = 1; continue; }
        rc = bram_check_listed(i, name);
        if (rc && rc != OM_BUP_BROKEN) return rc;
        if (rc) s_accounted[i] = 1;
        *intact += !rc;
    }
    return 0;
}

/* g_env->rec, a file (d, len), is a record the memory holds: 1 (then accounted for), 0, or < 0 or a library's error */
static int is_in_memory(const om_bup_dir *d, uint32_t len, uint32_t records, int *found)
{
    char name[12];
    uint32_t i;
    int rc;
    om_bup_dir m;
    *found = 0;
    for (i = 0; i < records && !*found; i++) {
        if (s_accounted[i] || !om_bup_name_norm(name, g_env->list[i].name) || memcmp(name, d->name, 12)) continue;
        if ((rc = record_read(name, g_env->chk, OM_PGS_REC, &m)) != 0) return rc == OM_BUP_BROKEN ? OM_E_CRC : rc;
        if (m.datasize == d->datasize && len == OM_BUP_HDR + d->datasize
            && !memcmp(g_env->chk, g_env->rec + OM_BUP_HDR, d->datasize)
            && !memcmp(m.comment, d->comment, OM_BUP_COMMENT)
            && m.language == d->language && m.date == d->date)
            s_accounted[i] = 1, *found = 1;
    }
    return 0;
}

static int read_checked(const char *dir, const char *file, uint32_t *len)
{
    char path[PATHMAX];
    int rc;
    card_path(path, dir, file);
    rc = card_read(path, g_env->rec, len);
    return rc == OM_E_FULL ? OM_E_CRC : rc;
}

/* each of the n files named in g_env->taken is a copy of one in the set it was carried from */
static int are_copies(const char *dir, const char *follows, uint32_t n)
{
    char file[OM_PGS_FNAME];
    uint32_t i, len;
    int rc;
    for (i = 0; i < n; i++) {
        strcpy(file, g_env->taken[i]);
        if ((rc = read_checked(dir, file, &len)) != 0) return rc;
        if (!set_or_alt_has_copy(follows, len)) return OM_E_CRC;
    }
    return 0;
}

static int alternates_are_copies(const char *dir, const char *follows)
{
    char alt[OM_PGS_DIR + 4];
    uint32_t entries, i, n = 0;
    int rc;
    put_text(put_text(alt, dir), "/" ALT_DIR);
    if ((rc = card_list(alt, &entries)) != 0) return rc;
    for (i = 0; i < entries && n < OM_PGS_LIST; i++) {
        const om_pgs_ent *e = &g_env->ents[i];
        if (!e->isdir && ends_with(e->name, ".bup") && strlen(e->name) < OM_PGS_FNAME)
            strcpy(g_env->taken[n++], e->name);
    }
    return are_copies(alt, follows, n);
}

/* 0 when every intact record of the memory is a file of dir and every other file there was carried from the set before;
 * else OM_E_CRC. unfinished: an archive a cut stopped, so records may be missing. */
int verify_folder(const char *dir, const char *follows, int unfinished)
{
    uint32_t records, files, i, len, intact, matched = 0, carried = 0;
    int rc, found;
    version_verdict v;
    om_bup_dir d;
    if ((rc = bram_list(&records)) != 0) return rc;
    if ((rc = card_list(dir, &files)) != 0) return rc;
    if ((rc = count_records(records, &intact)) != 0) return rc;
    for (i = 0; i < files; i++) {
        const char *file = g_env->ents[i].name;
        if (g_env->ents[i].isdir || !ends_with(file, ".bup")) continue;
        if ((rc = read_checked(dir, file, &len)) != 0) return rc;
        if (om_bup_decode_hdr(g_env->rec, len, &d) != 0 || om_pgs_reserved(d.name)) return OM_E_CRC;
        if ((rc = is_in_memory(&d, len, records, &found)) != 0) return rc;
        if (found) { matched++; continue; }
        if (carried == OM_PGS_LIST || strlen(file) >= OM_PGS_FNAME) return OM_E_CRC;
        if ((rc = version_use(len, 1, &v)) != 0) return rc;
        if (v.use != VERSION_FILL) return OM_E_CRC;
        if ((rc = bram_list(&records)) != 0) return rc;
        strcpy(g_env->taken[carried++], file);           /* checked below, once this listing is read */
    }
    if (!unfinished && matched != intact) return OM_E_CRC;
    if (!strcmp(follows, dir)) return 0;
    if ((rc = are_copies(dir, follows, carried)) != 0) return rc;
    return alternates_are_copies(dir, follows);
}

/* the folder ARCHIVE wrote: the journal's generation of dir, or dir's current set when it wrote nothing */
int archived_folder(const char *dir, char out[OM_PGS_DIR])
{
    if (g_journal.g) { om_gen_dir(out, dir, g_journal.g); return 0; }
    return current_set(dir, out);
}

/* --- the generation an archive writes ----------------------------------------------------------------------------- */
/* the damaged records when nothing is archived: each one's copy in the current set stays current */
static int count_torn(const char *current)
{
    char name[12];
    uint32_t records, i, k, n;
    int rc;
    if ((rc = bram_list(&records)) != 0) return rc;
    for (i = 0; i < records; i++) {
        if (!om_bup_name_norm(name, g_env->list[i].name) || om_pgs_reserved(name)
            || bram_check_listed(i, name) != OM_BUP_BROKEN)
            continue;
        g_torn_seen++;
        if ((rc = set_scan(OM_OP_ARCHIVE_BRAM_TO, current, &n, 0)) != 0) return rc;
        for (k = 0; k < n && !(g_env->ents[k].win && !memcmp(g_env->ents[k].hdr + 0x10, name, 11)); k++) ;
        g_torn_kept += k < n;
    }
    return 0;
}

/* g_journal.g: the next generation, or 0 when the current set already equals the memory */
int plan_generation(const om_pgs_op *ops, uint32_t n)
{
    char current[OM_PGS_DIR], path[PATHMAX];
    uint32_t i, last;
    int rc;
    g_journal.g = 0;
    for (i = 0; i < n && ops[i].op != OM_OP_ARCHIVE_BRAM_TO; i++) ;
    if (i == n) return 0;
    if ((rc = versions_load(ops[i].dir)) != 0) return rc;
    card_chdir_set(ops[i].dir, g_journal.fn);           /* home again at the first journal line */
    if ((rc = current_set(ops[i].dir, current)) != 0) return rc;
    if ((rc = verify_folder(current, current, 0)) == 0) {
        g_memory_verified = 1;
        return count_torn(current);
    }
    if (rc != OM_E_CRC) return rc;
    card_path(path, ops[i].dir, 0);
    if ((rc = om_gen_max(path, &last, &g_gen_scratch)) != 0) return rc;
    if (last >= OM_GEN_MAX) return OM_E_FULL;
    g_journal.g = last + 1u;
    return 0;
}

/* --- before anything is deleted ----------------------------------------------------------------------------------- */
/* accounts for each record that has a copy in the current set of dir; *left: how many have none yet */
static int account_from(const char *dir, uint32_t *left)
{
    char current[OM_PGS_DIR], path[PATHMAX], name[12];
    uint32_t files, records, i, k, len;
    int rc;
    om_bup_dir d;
    if ((rc = set_scan_current(OM_OP_CLEAR_BRAM_EXCEPT_MARKER, dir, &files, 0, current)) != 0) return rc;
    if ((rc = bram_list(&records)) != 0) return rc;
    for (k = 0; k < files && *left; k++) {
        const uint8_t *h = g_env->ents[k].hdr;
        if (!h[0]) continue;
        for (i = 0; i < records; i++) {
            const om_bup_dir *r = &g_env->list[i];
            if (s_accounted[i] || !om_bup_name_norm(name, r->name) || memcmp(name, h + 0x10, 11)
                || r->date != om_be32(h + 0x28) || r->datasize != om_be32(h + 0x2C))
                continue;
            card_path(path, current, g_env->ents[k].name);
            if (card_read(path, g_env->rec, &len) || len != OM_BUP_HDR + r->datasize) continue;
            rc = bram_read_listed(i, name, &d);
            if (rc && rc != OM_BUP_BROKEN) return rc;
            if (!rc && memcmp(g_env->chk, g_env->rec + OM_BUP_HDR, r->datasize)) continue;
            s_accounted[i] = 1;
            (*left)--;
        }
    }
    return 0;
}

uint8_t g_memory_imaged;
int keep_damaged(void)
{
    char dir[OM_PGS_DIR], path[PATHMAX], name[12];
    uint32_t records, i, n;
    int rc = 0;
    if (g_memory_imaged) return 0;
    if ((rc = bram_list(&records)) != 0) return rc;
    for (i = 0; i < records && !rc; i++)
        if (!om_pgs_reserved(g_env->list[i].name)) rc = bram_check_listed(i, name);
    if (rc != OM_BUP_BROKEN) return rc;
    if ((rc = om_bram_image(g_env->rec)) != 0) return rc;
    if ((rc = quarantine_next(DAMAGED_DIR, &n)) != 0) return rc;
    put_num(put_text(dir, DAMAGED_DIR "/"), n, 1);
    if ((rc = card_mkdirs(dir)) != 0) return rc;
    card_path(path, dir, "MEMORY.BKR");
    if ((rc = om_sdw_write_file(path, g_env->rec, OM_BRAM_IMAGE, 1, g_env->scr, g_env->gap, 0)) != 0) return rc;
    g_memory_imaged = 1;
    return 0;
}

static int touches_saves(int op)
{
    return op == OM_OP_ARCHIVE_BRAM_TO || op == OM_OP_QUARANTINE || op == OM_OP_LOAD_DIR_TO_BRAM
           || op == OM_OP_LOAD_NEWER;
}

int memory_on_card(void)
{
    om_pgs_op ops[OM_PGS_MAX_OPS];
    char name[12];
    uint32_t nops, records, i, left = 0;
    int rc;
    if ((rc = om_pgs_plan(&g_journal.s, ops, OM_PGS_MAX_OPS, &nops)) != 0) return rc;
    if ((rc = bram_list(&records)) != 0) return rc;
    for (i = 0; i < records; i++) {
        s_accounted[i] = (uint8_t)om_pgs_reserved(g_env->list[i].name);
        if (s_accounted[i]) continue;
        if (!om_bup_name_norm(name, g_env->list[i].name)) return OM_PGS_E_FOREIGN;
        rc = bram_check_listed(i, name);
        if (rc && rc != OM_BUP_BROKEN) return rc;
        s_accounted[i] = rc != 0;
        left += !rc;
    }
    for (i = 0; i < nops && left; i++)
        if (touches_saves(ops[i].op) && (rc = account_from(ops[i].dir, &left)) != 0) return rc;
    return left ? OM_PGS_E_FOREIGN : 0;
}
