/* menu/launcher/pgsimp.c -- the import of Kai's and Rings' saves (pgsbak.h); pgsimp.h says which file has what.
 * BSD-3-Clause. */
#include "pgsimp.h"

#define KAI_CAP   384u
#define RINGS_CAP 192u
#define SLOTS_CAP 192u
#define OWN_CAP   256u
#define NAMES_CAP (KAI_CAP + RINGS_CAP + SLOTS_CAP + OWN_CAP)

import_tables *g_imp;
const om_pgs_env *g_imp_env;
om_pgs_imp *g_imp_result;
_Static_assert(sizeof(import_tables) % 4u == 0, "the names behind the tables stay 4-aligned");
_Static_assert(sizeof(import_tables) + NAMES_CAP * FOLDER_NAME <= OM_PGS_IMP_WORK, "pgsbak.h OM_PGS_IMP_WORK");

folder_list g_kai, g_rings, g_rings_slots, g_own;
/* the games picked (IMPORT.SEL's form, impscan.h), 0 for all of them */
static const char *s_picked;
static uint32_t s_picked_len;
static int is_picked(const char *product) { return !s_picked || om_isel_has(s_picked, s_picked_len, product); }

/* --- what is told ------------------------------------------------------------------------------------------------- */
int import_stop(void) { return g_imp_env->cancel && g_imp_env->cancel(); }

static void say(const char *line) { if (g_imp_env->say) g_imp_env->say(line); }
void import_say_count(void)
{
    char line[48];
    put_num(put_text(line, "SAVES: COPYING KAI/RINGS SAVES "), (uint32_t)g_imp_result->kai + g_imp_result->rings, 1);
    say(line);
}

static om_pgs_prog s_progress;
static void progress_show(void) { if (g_imp_env->prog) g_imp_env->prog(&s_progress); }

void progress_game(const char *folder)
{
    char line[48];
    put_text(put_text(line, "IMPORT: "), folder);
    say(line);
    put_cut(s_progress.game, folder, sizeof s_progress.game);
    s_progress.file[0] = 0;
    s_progress.file_done = s_progress.file_total = 0;
    progress_show();
}

void progress_copy(const char *path, uint32_t total)
{
    const char *file = strrchr(path, '/');
    put_cut(s_progress.file, file ? file + 1 : path, sizeof s_progress.file);
    s_progress.file_done = 0;
    s_progress.file_total = total;
    progress_show();
}

void progress_bytes(uint32_t n)
{
    s_progress.beat++;
    s_progress.file_done += n;
    if (s_progress.file_done > s_progress.file_total) s_progress.file_done = s_progress.file_total;
    progress_show();
}

void progress_saves(uint32_t n)
{
    s_progress.saves_done += n;
    if (s_progress.saves_total && s_progress.saves_done > s_progress.saves_total)
        s_progress.saves_done = s_progress.saves_total;
    progress_show();
}

static void progress_game_done(void)
{
    if (s_progress.games_done < s_progress.games_total) s_progress.games_done++;
    progress_show();
}

/* --- the saves left out ------------------------------------------------------------------------------------------- */
static uint32_t s_skipped_len, s_skipped_more;          /* of g_imp->skipped; the saves that found no room in it */

void skip_count(const char *path, const char *why, uint32_t n)
{
    char *line = g_imp->skipped + s_skipped_len;
    g_imp_result->skipped = (uint16_t)(g_imp_result->skipped + n);
    if (s_skipped_len + strlen(why) + strlen(path) + 24 >= SKIPPED_BYTES) { s_skipped_more += n; return; }
    line = put_text(put_text(put_text(put_text(line, "skipped "), why), " "), path);
    if (n != 1) line = put_num(put_text(line, " x"), n, 1);
    line = put_text(line, "\n");
    s_skipped_len = (uint32_t)(line - g_imp->skipped);
}
void skip_file(const char *path, const char *why) { skip_count(path, why, 1); }

const char *om_pgs_import_first_skip(void)
{   /* "skipped <why> <path>" -> <path> */
    char *line;
    if (!g_imp) return "";
    line = g_imp->first_skipped;
    line[0] = 0;
    if (!s_skipped_len) return line;
    put_cut(line, strchr(strchr(g_imp->skipped, ' ') + 1, ' ') + 1, PATHMAX);
    line[strcspn(line, "\n")] = 0;
    return line;
}

/* a folder that is no game's: each of its saves, and of its sub-folders' with `deep`, is left out */
typedef struct { const char *path, *why; char sub[16][FOLDER_NAME]; uint32_t nsub, more; } left_out;
static int leave_out_entry(void *ctx, uint32_t len)
{
    left_out *l = (left_out *)ctx;
    char path[PATHMAX];
    if (ENTRY_IS_DIR) {
        if (len < FOLDER_NAME && l->nsub < 16) memcpy(l->sub[l->nsub++], ENTRY->name, len + 1);
        else l->more++;
        return 0;
    }
    if (!ends_with(ENTRY->name, ".bup")) return 0;
    put_path(path, l->path, ENTRY->name);
    skip_file(path, l->why);
    return 0;
}
static int leave_out(const char *path, const char *why, int deep)
{
    left_out l;
    char sub[PATHMAX];
    uint32_t i;
    int rc;
    memset(&l, 0, sizeof l);
    l.path = path;
    l.why = why;
    if ((rc = card_each(path, leave_out_entry, &l)) != 0) return rc;
    if (l.more) skip_count(path, "too-many-folders", l.more);
    for (i = 0; deep && i < l.nsub; i++) {
        put_path(sub, path, l.sub[i]);
        if ((rc = leave_out(sub, why, 0)) != 0) return rc;
    }
    return 0;
}
static int leave_out_folder(const char *root, const char *folder, const char *why)
{
    char path[PATHMAX];
    put_path(path, root, folder);
    return leave_out(path, why, 1);
}
static const char *why_no_game(const char *folder)
{
    return folder[0] == '_' ? "general-set-backup" : "not-a-game-folder";
}

/* --- the folders -------------------------------------------------------------------------------------------------- */
void product_of(const char *folder, char out[OM_GID_MAX + 1])
{
    char *areas;
    if (om_pgs_imp_folder(folder, out)) { out[0] = 0; return; }
    if ((areas = strchr(out, '[')) != 0) *areas = 0;
}

static int add_folder(void *ctx, uint32_t len)
{
    folder_list *l = (folder_list *)ctx;
    if (!ENTRY_IS_DIR) return 0;
    if (len >= FOLDER_NAME || l->n >= l->cap) { l->over++; return 0; }
    memcpy(l->name[l->n++], ENTRY->name, len + 1);
    return 0;
}

/* list entry i becomes the n-th */
static void keep_name(folder_list *l, uint32_t i, uint32_t *n)
{
    if (*n != i) memmove(l->name[*n], l->name[i], FOLDER_NAME);
    (*n)++;
}

/* Kai writes its folders' names clean: any other is no game's */
static int list_kai(void)
{
    char clean[OM_GID_MAX + 1];
    uint32_t i, n = 0;
    int rc;
    if ((rc = card_each(OM_PGS_KAI_ROOT, add_folder, &g_kai)) != 0) return rc;
    for (i = 0; i < g_kai.n; i++) {
        const char *folder = g_kai.name[i];
        if (!om_pgs_imp_folder(folder, clean) && !strcmp(clean, folder)) keep_name(&g_kai, i, &n);
        else if ((rc = leave_out_folder(OM_PGS_KAI_ROOT, folder, why_no_game(folder))) != 0) return rc;
    }
    g_kai.n = n;
    return 0;
}

/* the game folders of one [SLOTnn] into g_rings_slots */
static int list_rings_slot(const char *folder, uint32_t slot)
{
    folder_list in = { g_own.name, 0, OWN_CAP, 0 };     /* g_own's room: that one is listed last */
    char path[PATHMAX], clean[OM_GID_MAX + 1];
    uint32_t i;
    int rc;
    put_path(path, OM_PGS_RINGS_ROOT, folder);
    if ((rc = card_each(path, add_folder, &in)) != 0) return rc;
    if (in.over) skip_count(path, "too-many-folders", in.over);
    for (i = 0; i < in.n; i++) {
        if (om_pgs_imp_folder(in.name[i], clean) || strchr(clean, '[') || g_rings_slots.n >= g_rings_slots.cap
            || strlen(in.name[i]) > FOLDER_NAME - 2) {
            if ((rc = leave_out_folder(path, in.name[i], "not-a-game-folder")) != 0) return rc;
            continue;
        }
        g_rings_slots.name[g_rings_slots.n][0] = (char)('0' + slot);
        strcpy(g_rings_slots.name[g_rings_slots.n++] + 1, in.name[i]);
    }
    return 0;
}

static int list_rings(void)
{
    char clean[OM_GID_MAX + 1];
    uint32_t i, n = 0, slot;
    int rc;
    if ((rc = card_each(OM_PGS_RINGS_ROOT, add_folder, &g_rings)) != 0) return rc;
    for (i = 0; i < g_rings.n; i++) {
        const char *folder = g_rings.name[i];
        if ((slot = om_pgs_rings_slot(folder)) != 0 && slot <= 19) rc = list_rings_slot(folder, slot);
        else if (slot) rc = leave_out_folder(OM_PGS_RINGS_ROOT, folder, "no-such-slot");
        else if (om_pgs_imp_folder(folder, clean) || strchr(clean, '['))
            rc = leave_out_folder(OM_PGS_RINGS_ROOT, folder, why_no_game(folder));
        else keep_name(&g_rings, i, &n);
        if (rc) return rc;
    }
    g_rings.n = n;
    return 0;
}

static void empty_list(folder_list *l, uint32_t *used, uint32_t cap)
{
    l->name = g_imp->names + *used;
    l->cap = cap;
    l->n = l->over = 0;
    *used += cap;
}

static int list_folders(void)
{
    uint32_t used = 0;
    int rc;
    empty_list(&g_kai, &used, KAI_CAP);
    empty_list(&g_rings, &used, RINGS_CAP);
    empty_list(&g_rings_slots, &used, SLOTS_CAP);
    empty_list(&g_own, &used, OWN_CAP);
    say("SAVES: READING KAI/RINGS FOLDERS");
    if ((rc = list_kai()) != 0 || (rc = list_rings()) != 0) return rc;
    if ((rc = card_each(OM_PGS_SAVES, add_folder, &g_own)) != 0) return rc;
    if (g_kai.over) skip_count(OM_PGS_KAI_ROOT, "too-many-folders", g_kai.over);
    if (g_rings.over + g_rings_slots.over)
        skip_count(OM_PGS_RINGS_ROOT, "too-many-folders", g_rings.over + g_rings_slots.over);
    return 0;
}

/* --- every game once ---------------------------------------------------------------------------------------------- */
/* folder i of the three lists, one behind the other; 0 past the last */
static const char *source_folder(uint32_t i)
{
    if (i < g_kai.n) return g_kai.name[i];
    i -= g_kai.n;
    if (i < g_rings.n) return g_rings.name[i];
    i -= g_rings.n;
    return i < g_rings_slots.n ? g_rings_slots.name[i] + 1 : 0;
}

/* folder i is the first of its game: 1, and the game */
static int is_new_game(uint32_t i, char product[OM_GID_MAX + 1])
{
    char other[OM_GID_MAX + 1];
    uint32_t k;
    product_of(source_folder(i), product);
    if (!product[0]) return 0;
    for (k = 0; k < i; k++) {
        product_of(source_folder(k), other);
        if (!strcmp(other, product)) return 0;
    }
    return 1;
}

static int import_games(void)
{
    char product[OM_GID_MAX + 1];
    uint32_t i;
    int rc;
    for (i = 0; source_folder(i); i++) if (is_new_game(i, product) && is_picked(product)) s_progress.games_total++;
    if (s_picked && is_picked(OM_ISC_GENERAL)) s_progress.games_total++;
    progress_show();
    for (i = 0; source_folder(i); i++) {
        if (!is_new_game(i, product) || !is_picked(product)) continue;
        if (import_stop()) return OM_PGS_E_CANCEL;
        rc = import_game(product);
        progress_game_done();
        if (rc) return rc;
    }
    return 0;
}

/* --- Kai's saves of no game: into the general set ----------------------------------------------------------------- */
static uint32_t hex_id(const char *digits)
{
    uint32_t v = 0, k;
    for (k = 0; k < 8; k++) v = v << 4 | (uint32_t)(digits[k] >= 'A' ? digits[k] - 'A' + 10 : digits[k] - '0');
    return v;
}

/* GENLIST.TXT with this run's versions and those of its "I" line in one (pgsvers.c reads it); its other lines stay */
static int list_general_ids(void)
{
    const uint8_t *old = g_imp_env->rec;
    uint8_t *text = g_imp_env->chk;
    uint32_t len = 0, n = 0, at, end, k;
    int rc = om_sdw_read_file(OM_PGS_GENLIST, g_imp_env->rec, OM_PGS_REC, &len);
    if (rc && rc != OM_SDW_NOFILE) return rc;
    if (rc) len = 0;
    text[n++] = '\n';
    for (at = 0; at < len; at = end + 1) {
        for (end = at; end < len && old[end] != '\n'; end++) ;
        if (end == at) continue;
        if (old[at] == 'I') {
            for (k = at + 1; k + 9 <= end && old[k] == ' ' && g_ngeneral_id < IMPORTED_MAX; k += 9)
                add_general_id(hex_id((const char *)old + k + 1));
        } else if (n + (end - at) + 1 < OM_PGS_REC / 2) {
            memcpy(text + n, old + at, end - at);
            n += end - at;
            text[n++] = '\n';
        }
    }
    text[n++] = 'I';
    for (k = 0; k < g_ngeneral_id; k++) {
        text[n++] = ' ';
        n = (uint32_t)((uint8_t *)put_hex8((char *)text + n, g_imp->general_id[k]) - text);
    }
    text[n++] = '\n';
    if ((rc = card_mkdir(OM_PGS_SAVES)) != 0) return rc;
    return om_sdw_replace(OM_PGS_GENLIST, text, n, g_imp_env->scr, g_imp_env->gap, 0);
}

static int import_general(void)
{
    import_source latest = { OM_PGS_KAI_LATEST, 1 };
    int rc;
    say("SAVES: KAI'S LATEST SAVES");
    g_ngeneral_id = 0;
    if (!is_picked(OM_ISC_GENERAL)) { g_into_general = 0; return 0; }
    g_into_general = 1;
    if (import_stop()) return OM_PGS_E_CANCEL;
    if (s_picked) { strcpy(s_progress.game, OM_ISC_GENERAL); progress_show(); }
    rc = import_slot(OM_PGS_GENERAL, 0, &latest, 1, 0, CONFLICT_COUNTS);
    g_into_general = 0;
    if (s_picked && s_progress.games_done < s_progress.games_total) progress_game_done();
    if (rc) return rc;
    return g_ngeneral_id ? list_general_ids() : 0;
}

/* --- a run -------------------------------------------------------------------------------------------------------- */
/* IMPORT.TXT: the counts, then every save left out */
static int write_summary(void)
{
    const om_pgs_imp *r = g_imp_result;
    char *text = (char *)g_imp_env->rec, *o = text;
    int rc;
    o = put_num(put_text(o, "kai="), r->kai, 1);
    o = put_num(put_text(o, " rings="), r->rings, 1);
    o = put_num(put_text(o, " present="), r->present, 1);
    o = put_num(put_text(o, " skipped="), r->skipped, 1);
    o = put_num(put_text(o, " conflicts="), r->conflicts, 1);
    o = put_num(put_text(o, " older="), r->older, 1);
    o = put_num(put_text(o, " cart_only="), r->cart, 1);
    o = put_num(put_text(o, " alternates="), r->alternates, 1);
    o = put_text(put_text(o, "\n"), g_imp->skipped);
    if (s_skipped_more) o = put_text(put_num(put_text(o, "skipped-more "), s_skipped_more, 1), "\n");
    if ((rc = card_mkdir(OM_PGS_SAVES)) != 0) return rc;
    return om_sdw_replace(OM_PGS_IMPORT_TXT, g_imp_env->rec, (uint32_t)(o - text), g_imp_env->scr, g_imp_env->gap, 0);
}

static int import_all(void)
{
    int rc;
    if ((rc = list_folders()) != 0) return rc;
    if ((rc = import_games()) != 0) return rc;
    if ((rc = import_general()) != 0) return rc;
    return write_summary();
}

static int run(const om_pgs_env *e, import_tables *tables, om_pgs_imp *r, char notice[OM_PGS_NOTICE])
{
    g_imp_env = e;
    g_imp = tables;
    g_imp_result = r;
    memset(r, 0, sizeof *r);
    memset(&s_progress, 0, sizeof s_progress);
    g_imp->last_made[0] = g_imp->skipped[0] = notice[0] = 0;
    s_skipped_len = s_skipped_more = 0;
    r->ran = 1;
    r->rc = import_all();
    r->canceled = r->rc == OM_PGS_E_CANCEL;             /* what was copied stays; no IMPORT.TXT */
    if (r->canceled) strcpy(notice, "IMPORT CANCELED: RUN IT AGAIN");
    else if (r->rc) put_int(put_text(notice, "IMPORT STOPPED rc="), r->rc);
    return 0;
}

#ifdef __sh__
_Static_assert(NAMES_CAP * FOLDER_NAME <= OM_BRAM_LIB_BYTES + OM_BRAM_WORK_BYTES, "the names in the library's buffers");
#endif
int om_pgs_import(const om_pgs_env *e, om_pgs_imp *r, char notice[OM_PGS_NOTICE])
{
    static import_tables tables;
    tables.names = (char (*)[FOLDER_NAME])e->lib;
    return run(e, &tables, r, notice);
}

int om_pgs_import_pick(const om_pgs_env *e, void *work, const char *sel, uint32_t len, om_pgs_imp *r,
                       char notice[OM_PGS_NOTICE])
{
    import_tables *tables = (import_tables *)work;
    int rc;
    tables->names = (char (*)[FOLDER_NAME])(void *)(tables + 1);
    s_picked = sel;
    s_picked_len = len;
    rc = run(e, tables, r, notice);
    s_picked = 0;
    return rc;
}
