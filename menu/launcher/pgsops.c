/* menu/launcher/pgsops.c -- the operations of a save swap's plan (pgsplan.h), see pgsparts.h. BSD-3-Clause. */
#include "pgsparts.h"

#define GENERAL_FILES 8u                                /* enough to make its folder the working folder */

/* CHECK_FITS's matches for LOAD_NEWER in the same run (a resume behind CHECK_FITS has none): the general set's files
 * that replace a record of the slot */
#define NEWER_MAX 32u
static struct {
    struct { char file[OM_PGS_FNAME]; uint32_t slot; } match[NEWER_MAX];
    uint32_t n;
    char slot_dir[OM_PGS_DIR];
    uint8_t ok;
} s_newer;
static uint32_t s_nslot;                                /* of g_held.slot */

void ops_begin(void) { s_newer.ok = 0; g_memory_verified = g_memory_imaged = 0; }

/* --- archive ------------------------------------------------------------------------------------------------------ */
/* writes the generation the plan chose and never touches a file that is there; 0: the current set equals the memory */
static int archive(const char *dir)
{
    char made[OM_PGS_DIR], current[OM_PGS_DIR];
    int rc;
    if (!strcmp(dir, OM_PGS_GENERAL)) strcpy(g_set_label, "GENERAL SAVES");
    else strcpy(g_set_label, g_journal.s.marker_gid[0] ? g_journal.s.marker_gid : "SAVES");
    if (!g_journal.g) return 0;
    if ((rc = versions_load(dir)) != 0) return rc;
    if ((rc = current_set(dir, current)) != 0) return rc;
    om_gen_dir(made, dir, g_journal.g);
    if ((rc = card_mkdirs(made)) != 0) return rc;
    card_chdir_set(dir, g_journal.fn);
    return copy_memory_to(made, strcmp(current, made) ? current : 0);
}

int quarantine_memory(const char *dir)
{
    int rc;
    if ((rc = card_mkdirs(dir)) != 0) return rc;
    return copy_memory_to(dir, 0);
}

/* phase 0 checks the archive, phase 1 marks its generation complete: from then on it is the current set */
static int verify(const char *dir, uint8_t phase, uint8_t at)
{
    static const uint8_t nothing[4] = { 0, 0, 0, 0 };
    char made[OM_PGS_DIR], current[OM_PGS_DIR], path[PATHMAX];
    int rc;
    if (phase == 0 && !g_journal.g && g_memory_verified) return 0;      /* plan_generation checked this very set */
    if (phase == 0 && (rc = versions_load(dir)) != 0) return rc;        /* from /aether, before the chdir */
    card_chdir_set(dir, g_journal.fn);
    if ((rc = archived_folder(dir, made)) != 0) return rc;
    if (phase == 0) {
        if (g_journal.g) {
            card_path(path, made, 0);
            if ((rc = card_exists(path)) != 1) return rc < 0 ? rc : OM_E_CRC;
        }
        if ((rc = current_set(dir, current)) != 0) return rc;
        if ((rc = verify_folder(made, current, 0)) != 0) return rc;
        g_memory_verified = 1;
        if (!g_journal.g) return 0;
        if ((rc = journal_write(at, 1, 0)) != 0) return rc;
    }
    card_path(path, made, OM_GEN_DONE);
    current_sets_forget();
    if ((rc = card_exists(path)) != 0) return rc < 0 ? rc : 0;
    return om_sdw_write_file(path, nothing, 0, 0, g_env->scr, g_env->gap, 0);   /* empty: a cut leaves the same file */
}

/* --- does it fit? ------------------------------------------------------------------------------------------------- */
static int load_slot_records(const char *slot_dir)
{
    char current[OM_PGS_DIR];
    uint32_t n, i;
    int rc;
    s_nslot = 0;
    if ((rc = set_scan_current(OM_OP_LOAD_DIR_TO_BRAM, slot_dir, &n, 1, current)) != 0) return rc;
    for (i = 0; i < n; i++) {
        const om_pgs_ent *e = &g_env->ents[i];
        slot_record *r = &g_held.slot[s_nslot];
        if (!e->win) continue;
        memcpy(r->hdr, e->hdr, OM_BUP_HDR);
        put_cut(r->file, e->name, OM_PGS_FNAME);
        r->blocks = header_blocks(e->hdr);
        s_nslot++;
    }
    return 0;
}

/* the slot's record that general entry e is a version of, or -1 */
static int slot_record_of(const om_pgs_ent *e)
{
    uint32_t k;
    for (k = 0; k < s_nslot; k++) if (!memcmp(g_held.slot[k].hdr + 0x10, e->hdr + 0x10, 11)) return (int)k;
    return -1;
}
/* Not over a session's or a foreign memory's records, which are archived; nor in a slot with an archive: it was played
 * on, though OM_PGS_STAMP may be missing (stamp_loaded can't write it while the slot has no folder). */
static int general_replaces(const char *slot_dir, int *does)
{
    char current[OM_PGS_DIR];
    int rc;
    *does = 0;
    if (g_journal.s.has_marker || g_journal.s.foreign) return 0;
    if ((rc = current_set(slot_dir, current)) == 0) *does = !strcmp(current, slot_dir);
    return rc;
}

static void chdir_for_load(const char *dir)
{
    if (!strcmp(dir, OM_PGS_GENERAL)) card_chdir_set(dir, GENERAL_FILES);
}

/* a newer copy's blocks in place of the slot record's */
static int need_of_newer(const char *dir, const char *slot_dir, uint32_t *need)
{
    char current[OM_PGS_DIR];
    uint32_t n, i;
    int rc, k, does;
    if ((rc = general_replaces(slot_dir, &does)) != 0 || !does) return rc;
    card_chdir_home();
    if ((rc = load_slot_records(slot_dir)) != 0) return rc;
    chdir_for_load(dir);
    if ((rc = set_scan_current(OM_OP_CHECK_FITS, dir, &n, 1, current)) != 0) return rc;
    s_newer.n = 0;
    s_newer.ok = strlen(slot_dir) < OM_PGS_DIR;
    for (i = 0; i < n; i++) {
        const om_pgs_ent *e = &g_env->ents[i];
        uint32_t with;
        if (!e->win || (k = slot_record_of(e)) < 0) continue;
        with = *need + header_blocks(e->hdr);
        *need = with > g_held.slot[k].blocks ? with - g_held.slot[k].blocks : 0;
        if (s_newer.n == NEWER_MAX || strlen(e->name) >= OM_PGS_FNAME) s_newer.ok = 0;
        else {
            strcpy(s_newer.match[s_newer.n].file, e->name);
            s_newer.match[s_newer.n++].slot = (uint32_t)k;
        }
    }
    if (s_newer.ok) strcpy(s_newer.slot_dir, slot_dir);
    return 0;
}

static int need_of_folder(const char *dir, uint32_t *need)
{
    char current[OM_PGS_DIR];
    uint32_t n, i;
    int rc;
    if (strcmp(dir, OM_PGS_GENERAL)) card_chdir_home();
    chdir_for_load(dir);
    if ((rc = set_scan_current(OM_OP_CHECK_FITS, dir, &n, 1, current)) != 0) return rc;
    for (i = 0; i < n; i++) if (g_env->ents[i].win) *need += header_blocks(g_env->ents[i].hdr);
    return 0;
}

/* The slot's saves, just listed in g_env->ents, against the general ones in the memory: of one with a later date the
 * player is told, unless LOAD_NEWER loads it. */
static int find_newer_general(const om_pgs_op *ops, uint32_t nops, uint32_t i)
{
    char name[12];
    uint32_t records, k;
    int rc, at, does = 0;
    if (g_journal.s.has_marker || g_journal.s.foreign || !strcmp(ops[i].dir, OM_PGS_GENERAL)) return 0;
    if (i + 1 < nops && ops[i + 1].op == OM_OP_LOAD_NEWER && (rc = general_replaces(ops[i].dir, &does)) != 0) return rc;
    if ((rc = bram_list(&records)) != 0) return rc;
    for (k = 0; k < g_scan.n && !does; k++) {
        const om_pgs_ent *e = &g_env->ents[k];
        if (!e->win || (at = bram_find(e->hdr, records)) < 0) continue;
        if (g_env->list[at].date <= om_be32(e->hdr + 0x28)) continue;
        if (bram_check_listed((uint32_t)at, name)) continue;            /* damaged */
        swap_more("GENERAL SAVES MAY HAVE A NEWER SAVE OF  THIS GAME, ITS OWN WAS LOADED");
        return 0;
    }
    return 0;
}

/* ops: from CHECK_FITS on */
static int check_fits(const om_pgs_op *ops, uint32_t nops)
{
    om_bram_info info;
    char line[OM_PGS_MSG], name[12];
    uint32_t records, i, room, need = 0;
    int rc = 0, marker = 0, has = 0, general = 0;
    om_bup_dir d;
    if ((rc = om_bram_info_get(0, &info)) != 0) return rc;
    if ((rc = bram_list(&records)) != 0) return rc;
    room = info.freeblock;
    for (i = 0; i < records; i++) if (bram_save_name(i, name)) room += g_env->list[i].blocks;
    if (room > info.totalblock) room = info.totalblock;  /* a damaged record's own count may be nonsense */
    for (i = 0; i < nops && !rc; i++) {
        marker |= ops[i].op == OM_OP_WRITE_MARKER;
        if (ops[i].op == OM_OP_LOAD_NEWER && i > 0) rc = need_of_newer(ops[i].dir, ops[i - 1].dir, &need);
        else if (ops[i].op == OM_OP_LOAD_DIR_TO_BRAM) {
            general |= !strcmp(ops[i].dir, OM_PGS_GENERAL);
            if ((rc = need_of_folder(ops[i].dir, &need)) == 0) rc = find_newer_general(ops, nops, i);
        }
    }
    if (rc) return rc;
    if (marker && (rc = record_there(OM_PGS_MARKER, &d, &has)) != 0) return rc;
    if (marker && !has) need += om_pgs_blocks(OM_GID_MAX + 13u, 0);
    if (need <= room) return keep_damaged();            /* here the memory is untouched yet */
    om_pgs_fit_msg(line, sizeof line, need, info.blocksize);
    g_result->general_full = (uint8_t)general;
    return swap_fail(OM_OP_CHECK_FITS, OM_E_FULL, line);
}

/* --- clear and load ----------------------------------------------------------------------------------------------- */
static int clear_memory(void)
{
    char name[12];
    uint32_t records, i;
    int rc, verified = g_memory_verified;
    g_memory_verified = 0;
    if (!verified && (rc = memory_on_card()) != 0) return rc;    /* nothing is deleted that is not on the card */
    if ((rc = keep_damaged()) != 0 || (rc = bram_list(&records)) != 0) return rc;
    for (i = 0; i < records; i++) {
        if (bram_save_name(i, name) && (rc = bram_delete(name)) != 0) return rc;
    }
    g_memory_imaged = 1;                                /* from here on it holds only what the card gave */
    return 0;
}

static int read_save(const char *dir, const char *file, uint32_t *len, om_bup_dir *d)
{
    char path[PATHMAX];
    int rc;
    card_path(path, dir, file);
    if ((rc = card_read(path, g_env->rec, len)) != 0) return rc;
    return om_bup_decode_hdr(g_env->rec, *len, d);
}

static int load_folder(const char *dir)
{
    char current[OM_PGS_DIR];
    uint32_t n, i, len, id;
    int rc, back = 0;
    om_bup_dir d;
    chdir_for_load(dir);
    if ((rc = set_scan_current(OM_OP_LOAD_DIR_TO_BRAM, dir, &n, 1, current)) != 0) return rc;
    for (i = 0; i < n; i++) {
        if (!g_env->ents[i].win) continue;
        if ((rc = read_save(current, g_env->ents[i].name, &len, &d)) != 0) return rc;
        if ((rc = bram_write_save(&d, g_env->rec + OM_BUP_HDR)) != 0) return rc;
        back |= file_version(g_env->rec, len, &id) && put_back_has(id);
    }
    if (strcmp(dir, OM_PGS_GENERAL)) return 0;
    if (back) swap_more("GENERAL SAVES PUT BACK FROM THE CARD.   DELETE: MANAGE SAVES, CARD");
    put_back_done();
    return 0;
}

/* the slot's file in g_env->chk (0 bytes: unreadable) and the general one in g_env->rec are one version */
static int same_version(uint32_t len, uint32_t slot_len)
{
    return slot_len == len && !memcmp(g_env->chk + 0x10, g_env->rec + 0x10, 0x20)
           && !memcmp(g_env->chk + OM_BUP_HDR, g_env->rec + OM_BUP_HDR, len - OM_BUP_HDR);
}

/* a general copy over the slot's record, which stays on the card; the player is told, once */
static int load_newer_copy(const char *dir, const char *file, const char *slot_dir, uint32_t slot)
{
    char path[PATHMAX], slot_current[OM_PGS_DIR];
    uint32_t len, slot_len = 0, id;
    int rc, unread;
    om_bup_dir d;
    if ((rc = read_save(dir, file, &len, &d)) != 0) return rc;
    if ((rc = current_set(slot_dir, slot_current)) != 0) return rc;
    card_path(path, slot_current, g_held.slot[slot].file);
    unread = card_read(path, g_env->chk, &slot_len);
    if (!unread && same_version(len, slot_len)) return 0;
    differs_notice(g_journal.s.want_gid);
    if (file_version(g_env->chk, slot_len, &id)) version_tell(id);
    return bram_write_save(&d, g_env->rec + OM_BUP_HDR);
}

static int load_newer(const char *dir, const char *slot_dir)
{
    char current[OM_PGS_DIR];
    uint32_t n, i;
    int rc, k, known, does;
    if ((rc = general_replaces(slot_dir, &does)) != 0 || !does) return rc;
    if ((rc = load_slot_records(slot_dir)) != 0) return rc;
    known = s_newer.ok && !strcmp(s_newer.slot_dir, slot_dir);
    n = s_newer.n;
    rc = known ? current_set(dir, current) : set_scan_current(OM_OP_LOAD_DIR_TO_BRAM, dir, &n, 1, current);
    for (i = 0; i < n && !rc; i++) {
        const om_pgs_ent *e = &g_env->ents[i];
        if (known) rc = load_newer_copy(current, s_newer.match[i].file, slot_dir, s_newer.match[i].slot);
        else if (e->win && (k = slot_record_of(e)) >= 0) rc = load_newer_copy(current, e->name, slot_dir, (uint32_t)k);
    }
    return rc;
}

/* --- one operation ------------------------------------------------------------------------------------------------ */
/* phase: where VERIFY goes on; undo: the marker written is the last session's again */
int run_operation(const om_pgs_op *ops, uint32_t n, uint32_t i, uint8_t phase, int undo)
{
    const om_pgs_op *op = &ops[i];
    const om_pgs_state *s = &g_journal.s;
    if (op->op == OM_OP_ARCHIVE_BRAM_TO) return archive(op->dir);
    if (op->op == OM_OP_VERIFY_DIR) return verify(op->dir, phase, (uint8_t)i);
    card_chdir_home();
    switch (op->op) {
    case OM_OP_QUARANTINE:               return quarantine_memory(op->dir);
    case OM_OP_ROTATE_GENERAL:           return 0;      /* the archive of _GENERAL is its rotation */
    case OM_OP_CHECK_FITS:               return check_fits(ops + i, n - i);
    case OM_OP_CLEAR_BRAM_EXCEPT_MARKER: return clear_memory();
    case OM_OP_LOAD_DIR_TO_BRAM:         return load_folder(op->dir);
    case OM_OP_LOAD_NEWER:
        return i && ops[i - 1].op == OM_OP_LOAD_DIR_TO_BRAM ? load_newer(op->dir, ops[i - 1].dir) : OM_E_FIELD;
    case OM_OP_WRITE_MARKER:
        return undo ? marker_write(s->marker_gid, s->marker_slot) : marker_write(s->want_gid, s->want_slot);
    case OM_OP_DELETE_MARKER:            return marker_delete();
    }
    return OM_E_FIELD;
}
