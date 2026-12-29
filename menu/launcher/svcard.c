/* menu/launcher/svcard.c -- the card's side of the save manager, see svparts.h. BSD-3-Clause. */
#include "svparts.h"

#define SEQ_MAX 99999u
#define ALT "ALT"                                       /* a set's alternates: never loaded */
static om_gen_scr s_gen_scratch;

/* --- single commands ---------------------------------------------------------------------------------------------- */
static int is_dir(const char *path) { return s_stat(aligned_name(path), ENTRY, ENTRY_CAP) >= 0 && ENTRY_IS_DIR; }

static int make_folder(const char *path)
{
    int rc = s_mkdir(aligned_name(path));
    return rc >= 0 || is_dir(path) ? 0 : OM_SDW_ERR(rc);
}

/* an error for one that is there: what goes into it is written over what it holds */
static int make_new_folder(const char *path) { return card_rc(s_mkdir(aligned_name(path))); }

int sv_join(char *out, uint32_t cap, const char *dir, const char *file)
{
    if (strlen(dir) + 1 + strlen(file) + 1 > cap) return OM_E_FULL;
    put_path(out, dir, file);
    return 0;
}

/* --- the card's folders and sets ---------------------------------------------------------------------------------- */
/* "<product>[<areas>]", or "<product>" while only that one is there (pgsplan.h want_po) */
int sv_folder_of(const char *gid, char out[OM_PGS_DIR])
{
    char dir[OM_PGS_DIR], product[OM_PGS_DIR];
    if (om_pgs_slot_dir(dir, gid, 0) != OM_OK) return OM_E_FIELD;
    if (om_pgs_product_dir(product, gid) == OM_OK && !is_dir(dir) && is_dir(product)) strcpy(out, product + 6);
    else strcpy(out, dir + 6);                          /* behind "SAVES/" */
    return 0;
}

/* a slot's folder as the next set; 1: that slot is not there; 2: no more slots fit */
static int add_set(om_sv *v, uint32_t slot)
{
    om_sv_set *set = &v->set[v->nset];
    char dir[OM_PGS_DIR + 8];
    uint32_t generation;
    int rc;
    if (sv_join(dir, sizeof dir, "SAVES", v->folder)) return OM_E_FULL;
    if (slot) put_num(put_text(dir + strlen(dir), "/"), slot, 2);
    if (strlen(dir) >= sizeof set->slot_dir || strlen(dir) + OM_GEN_SUFFIX >= sizeof set->cur) return 2;
    if (!is_dir(dir)) return slot ? 1 : 2;
    strcpy(set->slot_dir, dir);
    if ((rc = om_gen_cur(dir, set->cur, &generation, &s_gen_scratch)) != 0) return rc;
    set->slot = (uint8_t)slot;
    set->general = !strcmp(v->folder, SV_GENERAL);
    v->nset++;
    return set->general ? 2 : 0;                        /* the general set has no slots */
}

int om_sv_set_folder(om_sv *v, const char *folder)
{
    uint32_t slot;
    int rc = 0;
    v->nset = 0;
    v->folder[0] = 0;
    if (folder && folder[0]) strncpy(v->folder, folder, sizeof v->folder - 1);
    else if (v->gid[0] && sv_folder_of(v->gid, v->folder)) v->folder[0] = 0;
    if (!v->folder[0]) return 0;
    for (slot = 0; slot < 10u && rc != 2; slot++) if ((rc = add_set(v, slot)) < 0) return rc;
    return 0;
}

int om_sv_folders(om_sv *v, char (*out)[OM_PGS_DIR], uint32_t cap, uint32_t *n)
{
    int len, rc;
    (void)v;
    *n = 0;
    if (is_dir("SAVES/" SV_GENERAL) && cap) strcpy(out[(*n)++], SV_GENERAL);
    if ((rc = s_opendir(aligned_name("SAVES"))) < 0) return card_absent(rc) ? 0 : OM_SDW_ERR(rc);
    while ((len = card_next_entry()) > 0) {
        if (!ENTRY_IS_DIR || ENTRY->name[0] == '_' || ENTRY->name[0] == '.' || len >= (int)OM_PGS_DIR) continue;
        if (*n < cap) strcpy(out[(*n)++], ENTRY->name);
    }
    return om_sdw_list_end(len);
}

#ifdef OM_SV_POPUP
/* the first save of a folder's current set, "" for none; the listing is read to its end */
static int first_save(const char *folder, char out[OM_SV_PATH + 24])
{
    char dir[OM_PGS_DIR + 8], current[OM_SV_PATH], file[OM_PGS_FNAME + 4] = "";
    uint32_t generation;
    int len;
    if (sv_join(dir, sizeof dir, "SAVES", folder) || strlen(dir) + OM_GEN_SUFFIX + 10 > sizeof current
        || om_gen_cur(dir, current, &generation, &s_gen_scratch) != 0 || s_opendir(aligned_name(current)) < 0)
        return OM_SVR_BAD;
    while ((len = card_next_entry()) > 0)
        if (!file[0] && !ENTRY_IS_DIR && ends_with(ENTRY->name, ".bup") && (uint32_t)len < sizeof file)
            strcpy(file, ENTRY->name);
    return om_sdw_list_end(len) || !file[0] || sv_join(out, OM_SV_PATH + 24, current, file) ? OM_SVR_BAD : 0;
}

/* the record name of a folder's first save, without the '_' and spaces around it */
int om_sv_folder_hint(om_sv *v, const char *folder, char out[12])
{
    char path[OM_SV_PATH + 24];
    const uint8_t *name = v->e->chk + 0x10;
    uint32_t len = 0, from = 0, end = 11, n = 0;
    out[0] = 0;
    if (first_save(folder, path) || om_sdw_read_head(path, v->e->chk, SAVE_HEAD, &len) || len < OM_BUP_HDR)
        return OM_SVR_BAD;
    while (end && (name[end - 1] == 0 || name[end - 1] == '_' || name[end - 1] == ' ')) end--;
    while (from < end && (name[from] == '_' || name[from] == ' ')) from++;
    for (; from < end; from++) {
        if (name[from] < 0x20 || name[from] > 0x7E) return OM_SVR_BAD;
        out[n++] = (char)name[from];
    }
    out[n] = 0;
    return n ? 0 : OM_SVR_BAD;
}
#endif

/* --- the saves of a set ------------------------------------------------------------------------------------------- */
/* the save files' names, their size in d.datasize until the header is read */
static int list_files(om_sv *v, const char *dir, uint32_t set, int alt)
{
    int len, rc;
    if ((rc = s_opendir(aligned_name(dir))) < 0) return card_absent(rc) ? 0 : OM_SDW_ERR(rc);
    while ((len = card_next_entry()) > 0) {
        om_sv_item *x = &v->it[v->n];
        if (v->n >= v->cap || ENTRY_IS_DIR || !ends_with(ENTRY->name, ".bup") || len >= (int)OM_PGS_FNAME) continue;
        memset(x, 0, sizeof *x);
        strcpy(x->file, ENTRY->name);
        x->d.datasize = ENTRY->size;
        x->dev = OM_SV_SD;
        x->set = (uint8_t)set;
        x->alt = (uint8_t)alt;
        x->mine = 1;
        v->n++;
    }
    return om_sdw_list_end(len);
}

/* the file's header into x->d and v->e->rec; is: a save, and no system record's */
static int read_header(om_sv *v, const char *dir, om_sv_item *x, int *is)
{
    char path[OM_SV_PATH + 24];
    uint32_t len, size = x->d.datasize;
    int rc;
    *is = 0;
    if ((rc = sv_join(path, sizeof path, dir, x->file)) != 0
        || (rc = om_sdw_read_head(path, v->e->chk, SAVE_HEAD, &len)) != 0)
        return rc;
    if (len < OM_BUP_HDR || om_bup_decode_hdr(v->e->chk, size, &x->d) != OM_OK || om_pgs_reserved(x->d.name)) return 0;
    om_bup_encode_hdr(&x->d, v->e->rec);
    *is = 1;
    return 0;
}

/* x (its header in v->e->rec) is a second file of a record from `first` on: the one a reader would take stays there */
static int is_duplicate(om_sv *v, uint32_t first, const om_sv_item *x)
{
    uint8_t hdr[OM_BUP_HDR];
    om_sv_item *y;
    for (y = &v->it[first]; y < x; y++) {
        if (memcmp(y->d.name, x->d.name, 12)) continue;
        om_bup_encode_hdr(&y->d, hdr);
        if (om_bup_prefer(v->e->rec, x->file, hdr, y->file)) *y = *x;
        return 1;
    }
    return 0;
}

int sv_list_set(om_sv *v, uint32_t set, int alt)
{
    char dir[OM_SV_PATH], file[OM_PGS_FNAME + 4];
    uint32_t first = v->n, k;
    int rc, is;
    strcpy(dir, v->set[set].cur);
    if (alt && sv_join(dir, sizeof dir, v->set[set].cur, ALT)) return OM_E_FULL;
    if ((rc = list_files(v, dir, set, alt)) != 0) return rc;
    for (k = first; k < v->n; ) {
        om_sv_item *x = &v->it[k];
        if ((rc = read_header(v, dir, x, &is)) != 0) return rc;
        if (!is || (!alt && is_duplicate(v, first, x))) { *x = v->it[--v->n]; continue; }
        if (alt) {
            put_path(file, ALT, x->file);
            strcpy(x->file, file);
        }
        k++;
    }
    return 0;
}

int sv_read_save(om_sv *v, const om_sv_item *x, uint32_t *len, om_bup_dir *d)
{
    char path[OM_SV_PATH + 24];
    int rc;
    if (x->set >= v->nset || sv_join(path, sizeof path, v->set[x->set].cur, x->file)) return OM_E_FIELD;
    rc = om_sdw_read_file(path, v->big, v->bigcap, len);
    if (rc) return rc == OM_E_FULL ? OM_SVR_TOOBIG : rc;
    return om_bup_decode_hdr(v->big, *len, d) == OM_OK ? 0 : OM_SVR_BAD;
}

/* --- SAVES/_MANAGER ----------------------------------------------------------------------------------------------- */
/* a new folder there, numbered one above the highest */
static int new_copy_folder(char out[OM_SV_PATH], uint32_t *seq)
{
    uint32_t last = 0;
    int len, rc;
    if ((rc = make_folder("SAVES")) != 0 || (rc = make_folder(OM_SV_MGR)) != 0) return rc;    /* no game launched yet */
    if ((rc = s_opendir(aligned_name(OM_SV_MGR))) < 0) return OM_SDW_ERR(rc);
    while ((len = card_next_entry()) > 0) {
        const char *c = ENTRY->name;
        uint32_t k, n = 0;
        for (k = 0; c[k] >= '0' && c[k] <= '9' && k < 6u; k++) n = n * 10u + (uint32_t)(c[k] - '0');
        if (k && n > last) last = n;
    }
    if ((rc = om_sdw_list_end(len)) != 0) return rc;
    if (last >= SEQ_MAX) return OM_SVR_GENS;
    *seq = last + 1u;
    put_num(put_text(out, OM_SV_MGR "/"), *seq, 5);
    return make_new_folder(out);
}

/* ".TMP" first, read back, then renamed: a cut never leaves a short ".BUP" */
int sv_write_copy(om_sv *v, uint32_t len, const om_bup_dir *d, uint32_t *seq)
{
    static uint32_t from[(OM_SV_PATH + OM_PGS_FNAME) / 4 + 1], to[(OM_SV_PATH + OM_PGS_FNAME) / 4 + 1];
    char dir[OM_SV_PATH], file[OM_PGS_FNAME], *tmp = (char *)from;
    int rc;
    if ((rc = om_pgs_file_name(file, d->name, 0, 0)) != OM_OK) return rc;
    if ((rc = new_copy_folder(dir, seq)) != 0) return rc;
    if (sv_join((char *)to, OM_SV_PATH + OM_PGS_FNAME, dir, file)) return OM_E_FULL;
    strcpy(tmp, (const char *)to);
    strcpy(tmp + strlen(tmp) - 4, ".TMP");
    if ((rc = om_sdw_write_file(tmp, v->big, len, 1, v->e->scr, v->e->gap, 0)) != 0) return rc;
    rc = s_rename(tmp, (const char *)to);
    return rc < 0 ? OM_SDW_ERR(rc) : 0;
}

/* --- a save deleted from a set: a new generation of the set without it -------------------------------------------- */
static int copy_file(om_sv *v, const char *from, const char *to)
{
    uint32_t len;
    int rc = om_sdw_read_file(from, v->big, v->bigcap, &len);
    if (rc) return rc == OM_E_FULL ? OM_SVR_TOOBIG : rc;
    return om_sdw_write_file(to, v->big, len, 1, v->e->scr, v->e->gap, 0);
}

static int is_file_of(om_sv *v, const char *path, const char *name, int *is)
{
    const uint8_t *hdr = v->e->chk;
    uint32_t len;
    om_bup_dir d;
    int rc;
    if ((rc = om_sdw_read_head(path, v->e->chk, SAVE_HEAD, &len)) != 0) return rc;
    *is = len >= OM_BUP_HDR && memcmp(hdr, OM_BUP_MAGIC, 4) == 0
          && om_bup_decode_hdr(hdr, OM_BUP_HDR + om_be32(hdr + 0x2C), &d) == OM_OK && !memcmp(d.name, name, 12);
    return 0;
}

/* the saves of a folder, but for every file of record skip_name and the file skip_file (0: none) */
static int copy_folder(om_sv *v, const char *from, const char *to, const char *skip_name, const char *skip_file)
{
    om_pgs_ent *ents = v->e->ents;
    uint32_t n = 0, k;
    int len, rc, skip = 0;
    if ((rc = s_opendir(aligned_name(from))) < 0) return card_absent(rc) ? 0 : OM_SDW_ERR(rc);
    while ((len = card_next_entry()) > 0) {
        if (ENTRY_IS_DIR || !ends_with(ENTRY->name, ".bup")) continue;
        if (n >= OM_PGS_ENTS || len >= (int)OM_PGS_ENAME) return OM_SVR_GENS;
        strcpy(ents[n++].name, ENTRY->name);
    }
    if ((rc = om_sdw_list_end(len)) != 0) return rc;
    if (n && (rc = make_folder(to)) != 0) return rc;
    for (k = 0; k < n; k++) {
        char source[OM_SV_PATH + OM_PGS_ENAME], copy[OM_SV_PATH + OM_PGS_ENAME];
        if (skip_file && !strcmp(ents[k].name, skip_file)) continue;
        if (sv_join(source, sizeof source, from, ents[k].name) || sv_join(copy, sizeof copy, to, ents[k].name))
            return OM_E_FULL;
        if (skip_name && (rc = is_file_of(v, source, skip_name, &skip)) != 0) return rc;
        if (skip) continue;
        if ((rc = copy_file(v, source, copy)) != 0) return rc;
    }
    return 0;
}

int sv_delete_from_card(om_sv *v, const om_sv_item *x)
{
    om_sv_set *set = &v->set[x->set];
    char shard[OM_SV_PATH], made[OM_SV_PATH], from[OM_SV_PATH], to[OM_SV_PATH], done[OM_SV_PATH + 12];
    uint32_t last;
    int rc;
    if (strlen(set->slot_dir) + OM_GEN_SUFFIX + 8u >= sizeof made) return OM_E_FULL;
    if ((rc = om_gen_max(set->slot_dir, &last, &s_gen_scratch)) != 0) return rc;
    if (last >= OM_GEN_MAX) return OM_SVR_GENS;
    om_gen_shard(shard, set->slot_dir, last + 1u);
    om_gen_dir(made, set->slot_dir, last + 1u);
    if ((rc = make_folder(shard)) != 0 || (rc = make_new_folder(made)) != 0) return rc;
    if ((rc = copy_folder(v, set->cur, made, x->alt ? 0 : x->d.name, 0)) != 0) return rc;
    if (sv_join(from, sizeof from, set->cur, ALT) || sv_join(to, sizeof to, made, ALT)) return OM_E_FULL;
    if ((rc = copy_folder(v, from, to, 0, x->alt ? x->file + sizeof ALT : 0)) != 0) return rc;
    if (sv_join(done, sizeof done, made, OM_GEN_DONE)) return OM_E_FULL;
    if ((rc = om_sdw_write_file(done, v->big, 0, 1, v->e->scr, v->e->gap, 0)) != 0) return rc;
    return om_gen_cur(set->slot_dir, set->cur, &last, &s_gen_scratch);
}
