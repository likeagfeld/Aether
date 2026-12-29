/* menu/launcher/pgsset.c -- the saves of one folder, and copying the console's memory into one, see pgsparts.h.
 * BSD-3-Clause. */
#include "pgsparts.h"

#define TAKEN ((const char (*)[OM_PGS_FNAME])g_env->taken)
union held g_held;

uint32_t header_blocks(const uint8_t *hdr)
{
    return om_pgs_blocks(om_be32(hdr + 0x2C), (uint32_t)hdr[0x30] << 8 | hdr[0x31]);
}
static int is_save(const om_pgs_ent *e) { return !e->isdir && ends_with(e->name, ".bup"); }
static void alt_of(char out[OM_PGS_DIR + 4], const char *dir) { put_text(put_text(out, dir), "/" ALT_DIR); }

/* --- a folder's saves with their headers -------------------------------------------------------------------------- */
static int read_header(int op, const char *dir, om_pgs_ent *e, int strict)
{
    char path[PATHMAX], line[OM_PGS_MSG + OM_PGS_ENAME];
    uint32_t len;
    om_bup_dir d;
    int rc;
    card_path(path, dir, e->name);
    rc = card_read(path, g_env->rec, &len);
    if (!rc) rc = om_bup_decode_hdr(g_env->rec, len, &d);
    if (!rc) {
        memcpy(e->hdr, g_env->rec, OM_BUP_HDR);
        e->win = !om_pgs_reserved(d.name);
        return 0;
    }
    if (rc != OM_E_FULL && rc != OM_E_SHORT && rc != OM_E_MAGIC && rc != OM_E_FIELD) return rc;
    if (!strict) return 0;
    put_text(put_text(line, rc == OM_E_FULL ? "SAVES: TOO BIG " : "SAVES: BAD FILE "), e->name);
    return swap_fail(op, rc, line);
}

/* of the files of one record only the one a reader would take stays a winner */
static void drop_duplicates(uint32_t n)
{
    uint32_t i, k;
    for (i = 0; i < n; i++)
        for (k = 0; k < n && g_env->ents[i].win; k++) {
            om_pgs_ent *a = &g_env->ents[i], *b = &g_env->ents[k];
            if (k == i || !b->win || memcmp(a->hdr + 0x10, b->hdr + 0x10, 11)) continue;
            if (!om_bup_prefer(a->hdr, a->name, b->hdr, b->name)) a->win = 0;
        }
}

int set_scan(int op, const char *dir, uint32_t *n, int strict)
{
    uint32_t i;
    int rc;
    if (g_scan.ok && !strcmp(g_scan.dir, dir) && (g_scan.strict || !strict)) { *n = g_scan.n; return 0; }
    if ((rc = card_list(dir, n)) != 0) return rc;
    for (i = 0; i < *n; i++) {
        memset(g_env->ents[i].hdr, 0, OM_BUP_HDR);
        if (is_save(&g_env->ents[i]) && (rc = read_header(op, dir, &g_env->ents[i], strict)) != 0) return rc;
    }
    drop_duplicates(*n);
    if (strlen(dir) < OM_PGS_DIR) {
        strcpy(g_scan.dir, dir);
        g_scan.n = *n;
        g_scan.strict = (uint8_t)strict;
        g_scan.ok = 1;
    }
    return 0;
}

int set_scan_current(int op, const char *dir, uint32_t *n, int strict, char current[OM_PGS_DIR])
{
    int rc;
    if ((rc = current_set(dir, current)) != 0) return rc;
    return set_scan(op, current, n, strict);
}

int set_has_copy(const char *dir, uint32_t len)
{
    char path[PATHMAX];
    uint32_t n, i, got;
    if (card_list(dir, &n)) return 0;
    for (i = 0; i < n; i++) {
        if (!is_save(&g_env->ents[i]) || g_entry_size[i] != len) continue;
        card_path(path, dir, g_env->ents[i].name);
        if (!card_read(path, g_env->chk, &got) && got == len && !memcmp(g_env->chk, g_env->rec, len)) return 1;
    }
    return 0;
}

int set_or_alt_has_copy(const char *dir, uint32_t len)
{
    char alt[OM_PGS_DIR + 4];
    if (set_has_copy(dir, len)) return 1;
    alt_of(alt, dir);
    return set_has_copy(alt, len);
}

/* --- a card version against the console's memory ------------------------------------------------------------------ */
int version_use(uint32_t len, int is_main, version_verdict *v)
{
    char name[12];
    uint32_t n, id;
    int i, rc;
    om_bup_dir d;
    v->torn = 0;
    v->use = VERSION_SKIP;
    if (len < OM_BUP_HDR) return 0;
    if ((rc = bram_list(&n)) != 0) return rc;
    if ((i = bram_find(g_env->rec, n)) < 0) {           /* deleted in the game, or new to the card */
        if (versions_listed() && file_version(g_env->rec, len, &id) && version_was_loaded(id)) return 0;
        v->use = VERSION_FILL;
        return 0;
    }
    rc = bram_read_listed((uint32_t)i, name, &d);
    if (rc == OM_BUP_BROKEN) { v->torn = 1; v->use = is_main ? VERSION_FILL : VERSION_ALTERNATE; return 0; }
    if (rc) return rc;
    if (len == OM_BUP_HDR + d.datasize && om_be32(g_env->rec + 0x28) == d.date
        && !memcmp(g_env->rec + OM_BUP_HDR, g_env->chk, d.datasize))
        return 0;                                       /* the same version */
    if (!file_version(g_env->rec, len, &id)) return 0;
    if (version_was_imported(id)) { v->use = VERSION_ALTERNATE; return 0; }
    if (!versions_listed()) return 0;                   /* no list: taken for the session's own older copy */
    if (!version_was_loaded(id)) v->use = VERSION_ALTERNATE;            /* loaded: the memory's copy is newer */
    return 0;
}

/* those of the listed entries, behind the n that are in */
static uint32_t add_candidates(uint32_t entries, uint32_t n, int alternate)
{
    uint32_t i;
    for (i = 0; i < entries && n < OM_PGS_ENTS; i++) {
        const om_pgs_ent *e = &g_env->ents[i];
        if (!(alternate ? is_save(e) : e->win) || strlen(e->name) >= OM_PGS_FNAME) continue;
        strcpy(g_held.version[n].file, e->name);
        g_held.version[n++].alternate = (uint8_t)alternate;
    }
    return n;
}

int candidates(const char *current, uint32_t *n)
{
    char alt[OM_PGS_DIR + 4];
    uint32_t entries;
    int rc;
    *n = 0;
    if ((rc = set_scan(OM_OP_ARCHIVE_BRAM_TO, current, &entries, 0)) != 0) return rc;
    *n = add_candidates(entries, 0, 0);
    alt_of(alt, current);
    if ((rc = card_list(alt, &entries)) != 0) return rc;
    *n = add_candidates(entries, *n, 1);
    return 0;
}

void candidate_path(char out[PATHMAX], const char *current, uint32_t i)
{
    char alt[OM_PGS_DIR + 4];
    alt_of(alt, current);
    card_path(out, g_held.version[i].alternate ? alt : current, g_held.version[i].file);
}

/* --- copying the memory into a folder ----------------------------------------------------------------------------- */
static void take_name(uint32_t *ntaken, const char *file)
{
    if (*ntaken < OM_PGS_LIST && strlen(file) < OM_PGS_FNAME) strcpy(g_env->taken[(*ntaken)++], file);
}

/* g_env->rec (len) into dir under its record's name, the next free "~n" when that is taken */
static int put_save(const char *dir, const char name[12], uint32_t len, uint32_t *ntaken)
{
    char file[OM_PGS_FNAME];
    int rc;
    if ((rc = om_pgs_file_name(file, name, TAKEN, *ntaken)) != 0) return rc;
    take_name(ntaken, file);
    return card_put_save(dir, file, len);
}

/* one record fills the memory only once: a second version of it is an alternate */
static int fills_already(uint32_t n)
{
    uint32_t i;
    for (i = 0; i < n; i++)
        if (g_held.version[i].use == VERSION_FILL && !memcmp(g_held.version[i].hdr + 0x10, g_env->rec + 0x10, 11))
            return 1;
    return 0;
}

static const char *owner_of(const char *set)
{
    if (!strcmp(set, OM_PGS_GENERAL) || !strncmp(set, OM_PGS_GENERAL "/", sizeof OM_PGS_GENERAL))
        return "GENERAL SAVES";
    return g_journal.s.marker_gid[0] ? g_journal.s.marker_gid : "SAVES";
}

static int carry_version(const char *dir, const char *alt, const char *follows, uint32_t i, uint32_t *ntaken)
{
    candidate *c = &g_held.version[i];
    version_verdict v;
    char path[PATHMAX], name[12];
    uint32_t len, id;
    int rc;
    candidate_path(path, follows, i);
    if ((rc = card_read(path, g_env->rec, &len)) != 0) return rc;
    memcpy(c->hdr, g_env->rec, OM_BUP_HDR);
    if ((rc = version_use(len, !c->alternate, &v)) != 0) return rc;
    if (v.use == VERSION_FILL && fills_already(i)) v.use = VERSION_ALTERNATE;
    c->use = (uint8_t)v.use;
    if (v.use == VERSION_SKIP) return 0;
    if (v.torn && v.use == VERSION_FILL) g_torn_kept++;
    if (v.use == VERSION_ALTERNATE && !c->alternate && file_version(g_env->rec, len, &id) && !version_was_told(id))
        differs_notice(owner_of(follows));
    if (set_has_copy(v.use == VERSION_FILL ? dir : alt, len)) return 0;  /* carried already (a resume) */
    if (v.use == VERSION_ALTERNATE && (rc = card_mkdirs(alt)) != 0) return rc;
    memcpy(name, g_env->rec + 0x10, 11);
    name[11] = 0;
    return put_save(v.use == VERSION_FILL ? dir : alt, name, len, ntaken);
}

/* what the set before (follows) holds and the memory does not: into dir, or into its ALT/ */
static int carry_set(const char *dir, const char *follows, uint32_t *ntaken)
{
    char alt[OM_PGS_DIR + 4];
    uint32_t i, n;
    int rc;
    alt_of(alt, dir);
    if ((rc = card_list(alt, &n)) != 0) return rc;      /* its names are taken too: a resume never renames onto one */
    for (i = 0; i < n; i++) if (!g_env->ents[i].isdir) take_name(ntaken, g_env->ents[i].name);
    if ((rc = candidates(follows, &n)) != 0) return rc;
    for (i = 0; i < n; i++) if ((rc = carry_version(dir, alt, follows, i, ntaken)) != 0) return rc;
    return 0;
}

/* the record in g_env->rec (d; its header not written yet) is one of the n files of dir that were there before */
static int is_there(const char *dir, const char name[12], const om_bup_dir *d, uint32_t n)
{
    char path[PATHMAX];
    uint32_t i, len;
    for (i = 0; i < n; i++) {
        const uint8_t *h = g_env->ents[i].hdr;
        if (!h[0] || memcmp(h + 0x10, name, 11) || om_be32(h + 0x28) != d->date || om_be32(h + 0x2C) != d->datasize)
            continue;
        card_path(path, dir, g_env->ents[i].name);
        if (!card_read(path, g_env->chk, &len) && len == OM_BUP_HDR + d->datasize
            && !memcmp(g_env->chk + OM_BUP_HDR, g_env->rec + OM_BUP_HDR, d->datasize))
            return 1;
    }
    return 0;
}

/* Only adds: files already there stay, and a record already there is not written again, so a resume goes on where a cut
 * stopped. follows: the set before, 0 for none. */
int copy_memory_to(const char *dir, const char *follows)
{
    char name[12];
    uint32_t records, i, ntaken = 0, before = 0;
    int rc;
    om_bup_dir d;
    if ((rc = set_scan(OM_OP_QUARANTINE, dir, &before, 0)) != 0) return rc;
    for (i = 0; i < before; i++) take_name(&ntaken, g_env->ents[i].name);
    if ((rc = bram_list(&records)) != 0) return rc;
    for (i = 0; i < records; i++) {
        if (!om_bup_name_norm(name, g_env->list[i].name)) return OM_E_FIELD;
        if (om_pgs_reserved(name)) continue;
        /* a name the library lists but cannot read back fails here, before anything is cleared */
        rc = record_read(name, g_env->rec + OM_BUP_HDR, OM_PGS_REC - OM_BUP_HDR - 4u, &d);
        if (rc == OM_BUP_BROKEN) { g_torn_seen++; continue; }
        if (rc) return rc;
        if (is_there(dir, name, &d, before)) continue;
        memcpy(d.name, name, 12);
        if ((rc = om_bup_encode_hdr(&d, g_env->rec)) != 0) return rc;
        if ((rc = put_save(dir, name, OM_BUP_HDR + d.datasize, &ntaken)) != 0) return rc;
    }
    return follows ? carry_set(dir, follows, &ntaken) : 0;
}
