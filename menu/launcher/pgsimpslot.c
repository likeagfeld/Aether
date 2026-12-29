/* menu/launcher/pgsimpslot.c -- the saves of the import's source folders into one slot's folder, see pgsimp.h.
 * BSD-3-Clause. */
#include "pgsimp.h"

/* g_imp_env->ents are the sources' files: isdir is the source's number + 1, win one of these */
enum { LEFT_OUT, FOR_MEMORY, FOR_CARTRIDGE };           /* a save over 32 KB can only go to a cartridge: into CART */

static const import_source *s_from;
static uint32_t s_nfiles;
/* the destination of the saves copied now, and where an older version of one goes */
static struct { const char *path, *older_path; int kind, mode; } s_to;

uint32_t g_ngeneral_id;
uint8_t g_into_general;

/* --- the sources -------------------------------------------------------------------------------------------------- */
typedef struct { uint32_t left_out; uint16_t subfolders; uint8_t source; } listing;
static int add_file(void *ctx, uint32_t len)
{
    listing *l = (listing *)ctx;
    const char *name = ENTRY->name;
    if (ENTRY_IS_DIR) {                                 /* Kai's slot folders 01..09 */
        if (len == 2 && name[0] == '0' && name[1] >= '1' && name[1] <= '9')
            l->subfolders |= (uint16_t)(1u << (name[1] - '0'));
        return 0;
    }
    if (!ends_with(name, ".bup")) return 0;
    if (len >= OM_PGS_ENAME || s_nfiles >= OM_PGS_ENTS) { l->left_out++; return 0; }
    memcpy(g_imp_env->ents[s_nfiles].name, name, len + 1);
    g_imp_env->ents[s_nfiles].isdir = l->source;
    g_imp->size[s_nfiles++] = ENTRY->size;
    return 0;
}

static int list_sources(uint32_t n, uint16_t *subfolders)
{
    listing l;
    uint32_t i;
    int rc;
    memset(&l, 0, sizeof l);
    s_nfiles = 0;
    for (i = 0; i < n; i++) {
        l.source = (uint8_t)(i + 1);
        if ((rc = card_each(s_from[i].path, add_file, &l)) != 0) return rc;
    }
    if (subfolders) *subfolders = l.subfolders;
    if (l.left_out) skip_count(s_from[0].path, "too-many-files", l.left_out);
    return 0;
}

static void source_path(char *out, const om_pgs_ent *e) { put_path(out, s_from[e->isdir - 1].path, e->name); }

static int read_headers(void)
{
    char path[PATHMAX];
    uint32_t i;
    om_bup_dir d;
    int rc;
    for (i = 0; i < s_nfiles; i++) {
        om_pgs_ent *e = &g_imp_env->ents[i];
        uint32_t hdr[OM_BUP_HDR / 4u];
        e->win = LEFT_OUT;
        source_path(path, e);
        rc = card_read_head(path, hdr, OM_BUP_HDR);
        if (rc && rc != OM_E_SHORT) return rc;
        if (rc || om_bup_decode_hdr((const uint8_t *)hdr, g_imp->size[i], &d)) {
            skip_file(path, "not-a-save");
            continue;
        }
        if (om_pgs_reserved(d.name)) { skip_file(path, "reserved"); continue; }
        memcpy(e->hdr, hdr, OM_BUP_HDR);
        e->win = (uint8_t)(g_imp->size[i] + 4u > OM_PGS_REC ? FOR_CARTRIDGE : FOR_MEMORY);
    }
    return 0;
}

static int is_version_of(uint32_t i, uint32_t k)
{
    const om_pgs_ent *a = &g_imp_env->ents[i], *b = &g_imp_env->ents[k];
    return b->win == s_to.kind && !memcmp(a->hdr + 0x10, b->hdr + 0x10, 11);
}

/* the file a reader would take of the record whose first file is `first` */
static uint32_t newest_version(uint32_t first)
{
    const om_pgs_ent *e = g_imp_env->ents;
    uint32_t best = first, k;
    for (k = first + 1; k < s_nfiles; k++)
        if (is_version_of(first, k) && om_bup_prefer(e[k].hdr, e[k].name, e[best].hdr, e[best].name)) best = k;
    return best;
}

/* --- copying ------------------------------------------------------------------------------------------------------ */
static int copy(folder_saves *f, const char *dir, const char name[12], const char *path, uint32_t i)
{
    if (import_stop()) return OM_PGS_E_CANCEL;
    if (s_to.kind == FOR_CARTRIDGE)
        return copy_big_save(f, dir, name, path, OM_BUP_HDR + om_be32(g_imp_env->ents[i].hdr + 0x2C));
    return copy_save(f, dir, name, path, g_imp->size[i]);
}

/* the versions the winner (path) beat: each to the quarantine unless it is the same or there already */
static int keep_older(uint32_t first, uint32_t best, const char name[12], const char *path)
{
    char older[PATHMAX];
    folder_saves *f = &g_imp->older;
    uint32_t k;
    int rc, any;
    for (k = first; k < s_nfiles; k++) {
        const uint8_t *hdr = g_imp_env->ents[k].hdr;
        if (k == best || !is_version_of(best, k)) continue;
        source_path(older, &g_imp_env->ents[k]);
        if ((rc = same_save(path, g_imp_env->ents[best].hdr, older, hdr)) < 0) return rc;
        if (rc) continue;
        if (!f->read && (rc = folder_read(f, s_to.older_path)) != 0) return rc;
        if (f->full) { skip_file(older, "quarantine-full"); continue; }
        if ((rc = folder_has(f, s_to.older_path, name, older, hdr, &any)) < 0) return rc;
        if (rc) continue;
        if ((rc = copy(f, s_to.older_path, name, older, k)) != 0) return rc;
        g_imp_result->older++;
    }
    return 0;
}

void add_general_id(uint32_t id)
{
    uint32_t k;
    for (k = 0; k < g_ngeneral_id && g_imp->general_id[k] != id; k++) ;
    if (k == g_ngeneral_id) g_imp->general_id[g_ngeneral_id++] = id;
}

/* the general set's next archive keeps a version that is listed as imported (GENLIST.TXT, pgsvers.c) */
static int note_general(const char *path)
{
    uint32_t len = 0, id;
    int rc;
    if (!g_into_general || g_ngeneral_id == IMPORTED_MAX) return 0;
    rc = om_sdw_read_file(path, g_imp_env->rec, OM_PGS_REC, &len);
    if (rc) return rc == OM_E_FULL ? 0 : rc;            /* too big for the memory: a cartridge's */
    if (len >= OM_BUP_HDR && file_version(g_imp_env->rec, len, &id)) add_general_id(id);
    return 0;
}

/* a high slot's save the destination holds in another version */
static int copy_to_alternates(uint32_t i, const char name[12], const char *path)
{
    folder_saves *f = &g_imp->alternates;
    int rc, any;
    if (!f->read && (rc = folder_read(f, g_imp->alternates_path)) != 0) return rc;
    if ((rc = folder_has(f, g_imp->alternates_path, name, path, g_imp_env->ents[i].hdr, &any)) < 0) return rc;
    if (rc) { g_imp_result->present++; return 0; }
    if ((rc = copy(f, g_imp->alternates_path, name, path, i)) != 0) return rc;
    g_imp_result->alternates++;
    return 0;
}

static int copy_winner(uint32_t i, const char name[12], const char *path)
{
    om_pgs_imp *r = g_imp_result;
    const om_pgs_ent *e = &g_imp_env->ents[i];
    folder_saves *f = &g_imp->into;
    int rc, any;
    if (!f->read && (rc = folder_read(f, s_to.path)) != 0) return rc;
    if (f->full) { skip_file(path, "destination-full"); return 0; }
    if ((rc = folder_has(f, s_to.path, name, path, e->hdr, &any)) < 0) return rc;
    if (rc) { r->present++; return note_general(path); }
    if (any && s_to.mode == CONFLICT_TO_ALT) return copy_to_alternates(i, name, path);
    if (any && s_to.mode == CONFLICT_COUNTS) { r->conflicts++; return 0; }
    if ((rc = copy(f, s_to.path, name, path, i)) != 0) return rc;
    if (s_to.kind == FOR_CARTRIDGE) { r->cart++; return 0; }
    if ((rc = note_general(path)) != 0) return rc;
    if (s_to.mode == ALL_TO_ALT) r->alternates++;
    else if (s_from[e->isdir - 1].kai) r->kai++;
    else r->rings++;
    if (!(((uint32_t)r->kai + r->rings) & 7u)) import_say_count();
    return 0;
}

/* the listed saves of one kind into path, each record once */
static int copy_saves(int kind, const char *path, const char *older_path, int mode)
{
    char from[PATHMAX], name[12];
    uint32_t i, k, best;
    int rc;
    s_to.kind = kind;
    s_to.path = path;
    s_to.older_path = older_path;
    s_to.mode = mode;
    g_imp->into.read = g_imp->older.read = 0;
    for (i = 0; i < s_nfiles; i++) {
        if (g_imp_env->ents[i].win != kind) continue;
        for (k = 0; k < i && !is_version_of(i, k); k++) ;
        if (k < i) continue;                            /* done with its first file */
        best = newest_version(i);
        source_path(from, &g_imp_env->ents[best]);
        memcpy(name, g_imp_env->ents[best].hdr + 0x10, 11);
        name[11] = 0;
        if (!om_bup_name_norm(name, name)) { skip_file(from, "bad-name"); continue; }
        if ((rc = keep_older(i, best, name, from)) != 0) return rc;
        if ((rc = copy_winner(best, name, from)) != 0) return rc;
    }
    return 0;
}

int import_slot(const char *dest, uint32_t slot, const import_source *from, uint32_t n, uint16_t *subfolders, int mode)
{
    char dir[PATHMAX], older[PATHMAX], current[PATHMAX], *end, *older_end;
    uint32_t generation;
    int rc;
    s_from = from;
    if (subfolders) *subfolders = 0;
    if ((rc = list_sources(n, subfolders)) != 0) return rc;
    if (!s_nfiles) return 0;
    if ((rc = read_headers()) != 0) return rc;
    end = put_text(put_text(dir, OM_CARD_ROOT), dest);
    older_end = put_text(put_text(older, OM_CARD_ROOT OM_PGS_QUAR "/IMPORT/"), dest + 6);     /* behind "SAVES/" */
    if (slot) {
        end = put_num(put_text(end, "/"), slot, 2);
        older_end = put_num(put_text(older_end, "/"), slot, 2);
    }
    if ((rc = om_gen_cur(dir, current, &generation, &g_imp->gen_scratch)) != 0) return rc;
    if (mode == ALL_TO_ALT) strcat(current, "/ALT");
    put_text(put_text(g_imp->alternates_path, current), "/ALT");
    g_imp->alternates.read = 0;
    if ((rc = copy_saves(FOR_MEMORY, current, older, mode)) != 0) return rc;
    put_text(end, "/" OM_PGS_CART);
    put_text(older_end, "/" OM_PGS_CART);
    if ((rc = copy_saves(FOR_CARTRIDGE, dir, older, CONFLICT_COUNTS)) != 0) return rc;
    progress_saves(s_nfiles);                           /* every listed save of these sources is handled */
    return 0;
}
