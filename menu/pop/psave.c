/* menu/pop/psave.c -- see psave.h. BSD-3-Clause. */
#include <string.h>
#include "match.h"
#include "pgeom.h"
#include "psave.h"

static const char *const k_act_label[OM_PSA_N] = { "Copy to the card", "Copy to the console", "Copy to the cartridge",
                                             "Back up now", "Delete\xE2\x80\xA6" };

/* a list cursor: a fresh press wraps, a held repeat stops at the ends; top keeps the row in the vis rows shown */
static int cursor_move(uint16_t *row, uint16_t *top, uint16_t n_rows, uint16_t shown, int dir, int rep)
{
    uint16_t to = *row;
    if (!n_rows) return 0;
    if (dir < 0) to = to ? (uint16_t)(to - 1u) : rep ? to : (uint16_t)(n_rows - 1u);
    else to = to + 1u < n_rows ? (uint16_t)(to + 1u) : rep ? to : 0;
    if (to == *row) return 0;
    *row = to;
    if (shown) {
        if (*row < *top) *top = *row;
        if (*row >= *top + shown) *top = (uint16_t)(*row - shown + 1u);
    }
    return 1;
}

static void list_clamp(om_ps *p)
{
    if (p->row >= p->n_rows) p->row = p->n_rows ? (uint16_t)(p->n_rows - 1u) : 0;
    if (p->top > p->row) p->top = p->row;
    if (p->shown && p->row >= p->top + p->shown) p->top = (uint16_t)(p->row - p->shown + 1u);
    /* a row deleted */
    if (p->top + p->shown > p->n_rows) p->top = p->n_rows > p->shown ? (uint16_t)(p->n_rows - p->shown) : 0;
}

static void sets_build(om_ps *p)
{
    om_sv *sv = p->sv;
    uint32_t i, k;
    p->n_sets = 0;
    for (i = 0; i < sv->nset && p->n_sets < 2u * OM_SV_SETS; i++) {    /* every main set, even an empty one */
        om_ps_set *set = &p->sets[p->n_sets++];
        memset(set, 0, sizeof *set);
        set->set = (uint8_t)i;
        set->loaded = (uint8_t)(om_sv_set_loaded(sv, i) != 0);
    }
    for (i = 0; i < sv->n; i++) {
        const om_sv_item *save = &sv->it[i];
        om_ps_set *set = 0;
        for (k = 0; k < p->n_sets; k++)
            if (p->sets[k].set == save->set && p->sets[k].alt == save->alt) { set = &p->sets[k]; break; }
        if (!set) {
            if (p->n_sets >= 2u * OM_SV_SETS) continue;
            set = &p->sets[p->n_sets++];
            memset(set, 0, sizeof *set);
            set->set = save->set;
            set->alt = save->alt;
        }
        set->n++;
        if (save->d.date > set->newest) set->newest = save->d.date;
    }
    for (i = 1; i < p->n_sets; i++) {                              /* newest first; equal: the set order */
        om_ps_set moved = p->sets[i];
        for (k = i; k > 0; k--) {
            const om_ps_set *above = &p->sets[k - 1];
            int before = moved.newest > above->newest ||
                         (moved.newest == above->newest && (moved.set < above->set || (moved.set == above->set &&
                                                                      moved.alt < above->alt)));
            if (!before) break;
            p->sets[k] = p->sets[k - 1];
        }
        p->sets[k] = moved;
    }
}

static void relist(om_ps *p)
{
    om_sv *sv = p->sv;
    uint32_t i;
    uint8_t set = 0, alt = 0;
    if (p->in_set && p->open_set < p->n_sets) { set = p->sets[p->open_set].set; alt = p->sets[p->open_set].alt; }
    p->n_rows = 0;
    p->list_rc = om_sv_list(sv, p->tab);
    if (p->list_rc) sv->n = 0;
    if (p->tab != OM_SV_SD) {
        for (i = 0; i < sv->n && i < OM_PS_ROWS; i++) p->row_item[p->n_rows++] = (uint16_t)i;
    } else {
        sets_build(p);
        if (!p->in_set) {
            for (i = 0; i < p->n_sets; i++) p->row_item[p->n_rows++] = (uint16_t)i;
        } else {
            p->open_set = 0xFFFFu;
            for (i = 0; i < p->n_sets; i++)
                if (p->sets[i].set == set && p->sets[i].alt == alt) p->open_set = (uint16_t)i;
            if (p->open_set == 0xFFFFu) { p->in_set = 0; p->open_set = 0; relist(p); return; }   /* the set is gone */
            for (i = 0; i < sv->n && p->n_rows < OM_PS_ROWS; i++)
                if (sv->it[i].set == set && sv->it[i].alt == alt) p->row_item[p->n_rows++] = (uint16_t)i;
        }
    }
    list_clamp(p);
}

static void say(om_ps *p, uint8_t kind, const char *words, const char *more)
{
    p->msg_kind = kind;
    om_pd_keys(p->msg, OM_PS_MSG, words);
    if (more) strncat(p->msg, more, OM_PS_MSG - 1 - strlen(p->msg));
}

void om_ps_open(om_ps *p, om_sv *sv, int global, char (*folders)[OM_PGS_DIR], uint32_t folders_cap, uint16_t shown)
{
    memset(p, 0, sizeof *p);
    p->sv = sv;
    p->shown = shown;
    p->global = (uint8_t)(global != 0);
    p->folders = folders;
    p->folders_cap = folders_cap;
    p->tab = OM_SV_CON;
    if (p->global) {
        p->page = OM_PS_GAMES;
        if (om_sv_folders(sv, folders, folders_cap, &p->n_folders)) p->n_folders = 0;
        if (p->n_folders > folders_cap) p->n_folders = folders_cap;
        return;
    }
    relist(p);
}

void om_ps_row(const om_ps *p, uint16_t r, const om_sv_item **save, const om_ps_set **set)
{
    *save = 0;
    *set = 0;
    if (r >= p->n_rows) return;
    if (p->tab == OM_SV_SD && !p->in_set) *set = &p->sets[p->row_item[r]];
    else *save = &p->sv->it[p->row_item[r]];
}

const char *om_ps_folder(const om_ps *p, uint16_t i) { return i < p->n_folders ? p->folders[i] : 0; }

int om_ps_title(const om_ps *p, const char *code, char out[OM_PS_TITLE])
{
    const char *bracket = strchr(code, '[');
    char area[12];
    uint32_t n = bracket ? (uint32_t)(bracket - code) : (uint32_t)strlen(code), area_len = 0;
    om_keysrc keys;
    om_match_result match;
    om_game game;
    if (!strcmp(code, "_GENERAL")) { strcpy(out, "General saves"); return 1; }
    /* "MK-81035[UT]": area "UT" */
    if (bracket)
        for (bracket++; *bracket && *bracket != ']' && area_len + 1 < sizeof area; bracket++)
            area[area_len++] = *bracket;
    area[area_len] = 0;
    out[0] = 0;
    if (p->db) {
        om_keysrc_gamesdb(&keys, p->db);
        if (om_match(&keys, code, n, area, &match) && match.key[0] && om_gamesdb_find(p->db, match.key, &game) == 1 &&
            game.title_en &&
            game.title_en[0]) {
            strncat(out, game.title_en, OM_PS_TITLE - 2);         /* byte OM_PS_TITLE - 1: names()' mark */
            return 1;
        }
    }
    strncat(out, code, OM_PS_TITLE - 2);
    return 0;
}

static void folders_name(om_ps *p)
{   /* GAMES.DB's names at once (CPU only); a folder it cannot name reads by its code until om_ps_idle reads it */
    uint32_t i;
    for (i = 0; i < p->n_folders; i++)                               /* the last byte: 1 = its save not read yet */
        p->folder_names[i][OM_PS_TITLE - 1] = (char)!om_ps_title(p, p->folders[i], p->folder_names[i]);
    p->next_unnamed = 0;
}

int om_ps_idle(om_ps *p)
{   /* one unnamed folder's first save a call (each listing can take seconds on a big card: never all at once) */
    char first_save[12], *name;
    if (!p->folder_names) return 0;
    for (; p->next_unnamed < p->n_folders && p->folder_names[p->next_unnamed][OM_PS_TITLE - 1] != 1; p->next_unnamed++)
        ;
    if (p->next_unnamed >= p->n_folders) return 0;
    name = p->folder_names[p->next_unnamed];
    name[OM_PS_TITLE - 1] = 0;
    if (!om_sv_folder_hint(p->sv, p->folders[p->next_unnamed], first_save) &&
        strlen(first_save) + strlen(p->folders[p->next_unnamed]) + 4 <= OM_PS_TITLE) {
        strcpy(name, first_save);                                            /* "DEATHTANK (CD0000001)" */
        strcat(name, " (");
        strcat(name, p->folders[p->next_unnamed]);
        strcat(name, ")");
    }
    p->next_unnamed++;
    return 1;
}

void om_ps_names(om_ps *p, const om_gamesdb *db, char (*folder_names)[OM_PS_TITLE])
{
    p->db = db;
    p->folder_names = folder_names;
    folders_name(p);
}

const char *om_ps_folder_name(const om_ps *p, uint16_t i)
{
    if (i >= p->n_folders) return 0;
    return p->folder_names ? p->folder_names[i] : p->folders[i];
}

const char *om_ps_act_label(const om_ps *p, uint16_t i)
{
    if (i >= p->n_acts) return "";
    if (i == p->act_row && p->armed) {
        static char s_words[sizeof "Press \1 again to delete"];     /* a code is one letter: the longest ask fits */
        om_pd_keys(s_words, sizeof s_words, p->acts[i] == OM_PSA_DELETE ? "Press \1 again to delete"
                   : "\1 again replaces it");
        return s_words;
    }
    return k_act_label[p->acts[i]];
}

static void acts_open(om_ps *p, const om_sv_item *save)
{
    p->chosen = *save;
    p->n_acts = 0;
    if (save->dev != OM_SV_SD) p->acts[p->n_acts++] = OM_PSA_TO_CARD;
    if (save->dev != OM_SV_CON) p->acts[p->n_acts++] = OM_PSA_TO_CON;
    if (save->dev != OM_SV_CART) p->acts[p->n_acts++] = OM_PSA_TO_CART;
    if (save->dev == OM_SV_CON) p->acts[p->n_acts++] = OM_PSA_BACKUP_ALL;
    p->acts[p->n_acts++] = OM_PSA_DELETE;
    p->act_row = 0;
    p->armed = 0;
    p->page = OM_PS_ACT;
}

int om_ps_pending(const om_ps *p) { return p->pending; }

void om_ps_import_lend(om_ps *p, om_ps_iwork *import, int (*pump)(void), void (*gap)(void))
{
    p->import = import;
    p->pump = pump;
    p->import_gap = gap;
}

/* --- IMPORT ---------------------------------------------------------------------------------------------------- */
static void picked_count(om_ps *p)
{
    uint32_t i;
    p->n_picked = p->picked_saves = 0;
    for (i = 0; i < p->n_games; i++)
        if (p->import->rows[i].on) { p->n_picked++; p->picked_saves += p->import->rows[i].n; }
}

/* the import's callbacks: the progress for the view, the pump's frame. A stop asked once stays asked, and is taken at
 * the next point between two files */
static om_ps *s_importing;
static int import_pump(void)
{   /* the frames go on after a stop is asked: the file in flight is finished first */
    if (s_importing->pump && s_importing->pump()) s_importing->stop_asked = 1;
    return s_importing->stop_asked;
}
static int scan_progress(const char *path, uint32_t done, uint32_t total)
{   /* the scan's progress (a listing can take seconds on a big card): folder n of N, its name */
    om_pgs_prog *progress = &s_importing->import->progress;
    const char *slash = strrchr(path, '/');
    progress->games_done = done;
    progress->games_total = total;
    progress->game[0] = 0;
    strncat(progress->game, slash ? slash + 1 : path, sizeof progress->game - 1);
    return import_pump();
}

static void import_scan_run(om_ps *p)
{
    om_ps_iwork *import = p->import;
    uint32_t n = 0;
    int rc;
    memset(&import->progress, 0, sizeof import->progress);
    p->stop_asked = 0;
    s_importing = p;
    rc = om_isc_scan(import->rows, OM_PS_IROWS, &n, import->u.scan.names, 256, import->u.scan.path_words,
                     import->u.scan.stat_words, scan_progress);
    s_importing = 0;
    if (rc == OM_ISC_E_STOP) {                                   /* B while it read: back, nothing written */
        p->page = OM_PS_GAMES;
        say(p, OM_PSM_OK, "Import stopped: nothing was copied", 0);
        return;
    }
    p->import_step = OM_PSI_PICK;
    p->pick_row = p->pick_top = 0;
    p->n_games = rc ? 0 : (uint16_t)n;
    if (rc) say(p, OM_PSM_ERR, om_sv_why(rc), 0);
    /* the names are done with */
    for (n = 0; n < p->n_games; n++) om_ps_title(p, import->rows[n].key, import->u.scan.title[n]);
    picked_count(p);
}

static void import_progress(const om_pgs_prog *progress)
{
    s_importing->import->progress = *progress;
    (void)import_pump();
}
static int import_stopped(void) { return import_pump(); }

static void import_run(om_ps *p)
{
    om_ps_iwork *import = p->import;
    om_pgs_env env = *p->sv->e;
    const char *skipped;
    char note[OM_PGS_NOTICE];
    uint32_t crc, n;
    int len = om_isel_fmt(import->rows, p->n_games, import->picked, sizeof import->picked, &crc);
    if (len < 0) { p->import_step = OM_PSI_PICK; say(p, OM_PSM_ERR, "Too many games ticked: untick some", 0); return; }
    env.prog = import_progress;
    env.cancel = import_stopped;
    env.gap = p->import_gap;
    env.say = 0;
    memset(&import->progress, 0, sizeof import->progress);
    p->stop_asked = 0;
    s_importing = p;
    /* the view says it from w->ir */
    om_pgs_import_pick(&env, import->u.work, import->picked, (uint32_t)len, &import->result, note);
    s_importing = 0;
    skipped = om_pgs_import_first_skip();                              /* its folder and file, never cut mid-name: */
    import->first_skipped[0] = 0;                                              /* ".../_BACKUP/ASTRA_SS_01.BUP" */
    if ((n = (uint32_t)strlen(skipped)) != 0) {
        const char *from = strrchr(skipped, '/');
        while (from && from > skipped && from[-1] != '/') from--;                  /* back to the folder's start */
        if (from && from > skipped) strcat(import->first_skipped, "\xE2\x80\xA6/");
        if (!from || from == skipped) from = skipped;
        if (strlen(from) + strlen(import->first_skipped) >= sizeof import->first_skipped) { from = strrchr(skipped,
                                                                      '/'); from = from ? from + 1 : skipped;
                                                                      import->first_skipped[0] = 0; }
        strncat(import->first_skipped, from, sizeof import->first_skipped - 1u - strlen(import->first_skipped));
    }
    p->import_step = OM_PSI_DONE;
    if (om_sv_folders(p->sv, p->folders, p->folders_cap, &p->n_folders)) p->n_folders = 0; /* the new folders listed */
    if (p->n_folders > p->folders_cap) p->n_folders = p->folders_cap;
    if (p->folder_names) folders_name(p);
    if (p->folder_row > p->n_folders) p->folder_row = 0;
    if (p->folder_top > p->folder_row) p->folder_top = p->folder_row;
}

static uint32_t import_start(om_ps *p)
{
    if (!p->n_picked) { say(p, OM_PSM_ERR, "Tick a game first", 0); return OM_PS_OK; }
    if (p->sv->journal) { say(p, OM_PSM_ERR, om_sv_why(OM_SVR_JOURNAL), 0); return OM_PS_OK; }
    p->msg_kind = OM_PSM_NONE;
    p->import_step = OM_PSI_RUN;
    p->pending = 1;
    return OM_PS_OK;
}

static uint32_t key_import(om_ps *p, uint16_t k)
{
    if (p->import_step == OM_PSI_DONE) {
        if (!(k & (OM_PS_K_A | OM_PS_K_B))) return 0;
        p->page = OM_PS_GAMES;
        p->msg_kind = OM_PSM_NONE;
        return OM_PS_BACK;
    }
    if (p->import_step != OM_PSI_PICK) return 0;
    if (k & (OM_PS_K_U | OM_PS_K_D)) {
        if (p->msg_kind == OM_PSM_ERR) p->msg_kind = OM_PSM_NONE;
        return cursor_move(&p->pick_row, &p->pick_top, (uint16_t)(p->n_games + 1u), p->shown, (k & OM_PS_K_U) ? -1 : 1,
                    (k & OM_PS_K_REP) != 0) ? OM_PS_MOVED : 0;
    }
    if ((k & OM_PS_K_S) || ((k & OM_PS_K_A) && !p->pick_row)) return p->n_games ? import_start(p) : 0;
    if ((k & OM_PS_K_A) && p->pick_row <= p->n_games) {
        om_isc_row *game = &p->import->rows[p->pick_row - 1u];
        game->on = (uint8_t)!game->on;
        p->msg_kind = OM_PSM_NONE;
        picked_count(p);
        return OM_PS_OK;
    }
    if (k & OM_PS_K_B) {                                         /* nothing written */
        p->page = OM_PS_GAMES;
        p->msg_kind = OM_PSM_NONE;
        return OM_PS_BACK;
    }
    return 0;
}

static const char *device_name(int d) { return d == OM_SV_CON ? "the console" : d == OM_SV_CART ? "the cartridge"
                                        : "the card"; }

void om_ps_run(om_ps *p)
{
    om_sv *sv = p->sv;
    uint32_t seq = 0;
    int rc, same = 0, op;
    if (!p->pending) return;
    p->pending = 0;
    if (p->page == OM_PS_LIST) {                                 /* Format, asked twice (the list's one operation) */
        rc = om_sv_format(sv, p->tab);
        p->armed = 0;
        if (rc) say(p, OM_PSM_ERR, om_sv_why(rc), 0);
        else say(p, OM_PSM_OK, p->tab == OM_SV_CON ? "Formatted: the console's save memory is empty"
                                                   : "Formatted: the cartridge is empty", 0);
        relist(p);
        return;
    }
    if (p->page == OM_PS_IMP) {
        if (p->import_step == OM_PSI_SCAN) import_scan_run(p);
        else if (p->import_step == OM_PSI_RUN) import_run(p);
        return;
    }
    op = p->acts[p->act_row];
    switch (op) {
    case OM_PSA_TO_CARD:
        rc = om_sv_backup(sv, &p->chosen, &seq);
        if (!rc) say(p, OM_PSM_OK, "Copied to the card (SAVES/_MANAGER)", 0);
        break;
    case OM_PSA_TO_CON:
    case OM_PSA_TO_CART:
        rc = om_sv_copy(sv, &p->chosen, op == OM_PSA_TO_CON ? OM_SV_CON : OM_SV_CART, p->armed);
        if (rc == OM_SV_ASK) {                                    /* that name is there: ask, then back up first */
            p->armed = 1;
            say(p, OM_PSM_ASK, op == OM_PSA_TO_CON ? "The console has it: \1 again replaces it" :
                                                     "The cartridge has it: \1 again replaces it", 0);
            return;
        }
        if (!rc)
            say(p, OM_PSM_OK, "Copied to ", op == OM_PSA_TO_CON ? device_name(OM_SV_CON) : device_name(OM_SV_CART));
        break;
    case OM_PSA_BACKUP_ALL:
        rc = om_sv_backup_all(sv, &seq, &same);
        if (!rc) say(p, OM_PSM_OK, same ? "Already backed up: nothing changed" : "Console memory backed up", 0);
        break;
    default:
        rc = om_sv_delete(sv, &p->chosen);
        if (!rc) say(p, OM_PSM_OK, p->chosen.dev == OM_SV_SD ? "Deleted (the older set keeps a copy)"
                                                          : "Deleted (a copy is on the card)", 0);
        break;
    }
    if (rc) say(p, OM_PSM_ERR, om_sv_why(rc), 0);
    p->armed = 0;
    if (!rc || op != OM_PSA_BACKUP_ALL) p->page = OM_PS_LIST;
    relist(p);
}

static uint32_t key_list(om_ps *p, uint16_t k)
{
    int rep = (k & OM_PS_K_REP) != 0;
    if (k & (OM_PS_K_U | OM_PS_K_D))
        return cursor_move(&p->row, &p->top, p->n_rows, p->shown, (k & OM_PS_K_U) ? -1 : 1, rep) ? OM_PS_MOVED : 0;
    if (k & (OM_PS_K_L | OM_PS_K_R)) {
        p->tab = (uint8_t)((p->tab + ((k & OM_PS_K_L) ? OM_SV_NDEV - 1u : 1u)) % OM_SV_NDEV);
        p->in_set = 0;
        p->armed = 0;
        p->row = p->top = 0;
        p->msg_kind = OM_PSM_NONE;
        relist(p);
        return OM_PS_MOVED;
    }
    if (k & OM_PS_K_A) {
        const om_sv_item *save;
        const om_ps_set *set;
        om_ps_row(p, p->row, &save, &set);
        p->msg_kind = OM_PSM_NONE;
        if (set) {
            p->open_set = p->row_item[p->row];
            p->in_set = 1;
            p->row = p->top = 0;
            relist(p);
            return OM_PS_OK;
        }
        if (save) { acts_open(p, save); return OM_PS_OK; }
        if (p->tab != OM_SV_SD && om_sv_unformatted(p->sv, p->tab)) {   /* an unformatted device: Format, asks twice */
            if (!p->armed) {
                p->armed = 1;
                say(p, OM_PSM_ASK, p->tab == OM_SV_CON ? "Format the console's save memory? Press \1 again"
                                                       : "Format the cartridge? Press \1 again", 0);
                return OM_PS_OK;
            }
            p->pending = 1;
            return OM_PS_OK;
        }
        return 0;
    }
    if (k & OM_PS_K_B) {
        if (p->armed) { p->armed = 0; p->msg_kind = OM_PSM_NONE; return OM_PS_BACK; }
        p->msg_kind = OM_PSM_NONE;
        if (p->tab == OM_SV_SD && p->in_set) {
            uint16_t was_open = p->open_set, i;
            p->in_set = 0;
            relist(p);
            for (i = 0; i < p->n_rows; i++) if (p->row_item[i] == was_open) p->row = i;
            list_clamp(p);
            return OM_PS_BACK;
        }
        if (p->global) { p->page = OM_PS_GAMES; return OM_PS_BACK; }
        return OM_PS_CLOSE;
    }
    return 0;
}

static uint32_t key_acts(om_ps *p, uint16_t k)
{
    if (k & (OM_PS_K_U | OM_PS_K_D)) {
        p->armed = 0;
        if (p->msg_kind == OM_PSM_ASK) p->msg_kind = OM_PSM_NONE;
        return cursor_move(&p->act_row, 0, p->n_acts, 0, (k & OM_PS_K_U) ? -1 : 1, (k & OM_PS_K_REP) != 0)
            ? OM_PS_MOVED : 0;
    }
    if (k & OM_PS_K_A) {
        if (p->acts[p->act_row] == OM_PSA_DELETE && !p->armed) {     /* asks twice */
            p->armed = 1;
            say(p, OM_PSM_ASK, "Delete asks twice and backs up first", 0);
            return OM_PS_OK;
        }
        p->pending = 1;
        return OM_PS_OK;
    }
    if (k & OM_PS_K_B) {
        if (p->armed) { p->armed = 0; p->msg_kind = OM_PSM_NONE; }
        else p->page = OM_PS_LIST;
        return OM_PS_BACK;
    }
    return 0;
}

static uint32_t key_folders(om_ps *p, uint16_t k)
{
    if (k & (OM_PS_K_U | OM_PS_K_D))
        return cursor_move(&p->folder_row, &p->folder_top, (uint16_t)(p->n_folders + 1u), p->shown, (k & OM_PS_K_U)
                           ? -1 : 1,
                    (k & OM_PS_K_REP) != 0) ? OM_PS_MOVED : 0;
    if ((k & OM_PS_K_A) && !p->folder_row) {                          /* row 0: the import (psave.h) */
        if (!p->import) { say(p, OM_PSM_ERR, "Import: no memory", 0); return OM_PS_OK; }
        p->msg_kind = OM_PSM_NONE;
        p->page = OM_PS_IMP;
        p->import_step = OM_PSI_SCAN;
        p->pending = 1;                                          /* the view says "Reading the card" first */
        return OM_PS_OK;
    }
    if ((k & OM_PS_K_A) && p->folder_row <= p->n_folders) {
        p->msg_kind = OM_PSM_NONE;
        if (om_sv_set_folder(p->sv, p->folders[p->folder_row - 1u])) { say(p, OM_PSM_ERR, om_sv_why(-1), 0);
                                                                      return OM_PS_OK; }
        p->page = OM_PS_LIST;
        p->tab = OM_SV_SD;
        p->in_set = 0;
        p->row = p->top = 0;
        relist(p);
        return OM_PS_OK;
    }
    if (k & OM_PS_K_B) return OM_PS_CLOSE;
    return 0;
}

uint32_t om_ps_key(om_ps *p, uint16_t k)
{
    if (p->pending) return 0;                                    /* the view runs it first */
    switch (p->page) {
    case OM_PS_ACT:   return key_acts(p, k);
    case OM_PS_GAMES: return key_folders(p, k);
    case OM_PS_IMP:   return key_import(p, k);
    default:          return key_list(p, k);
    }
}
