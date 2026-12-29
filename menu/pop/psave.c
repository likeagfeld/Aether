/* menu/pop/psave.c -- see psave.h: the lists, the keys, a save's options and what they do. BSD-3-Clause. */
#include "psave.h"
#include <string.h>
#include "pgeom.h"
#include "psaveparts.h"

void ps_say(om_ps *saves, uint8_t kind, const char *words, const char *more)
{
    saves->msg_kind = kind;
    om_pd_keys(saves->msg, OM_PS_MSG, words);
    if (more) strncat(saves->msg, more, OM_PS_MSG - 1 - strlen(saves->msg));
}

uint32_t ps_cursor(uint16_t *row, uint16_t *top, uint32_t n_rows, uint16_t shown, uint16_t keys)
{
    uint32_t to = *row;
    int held = (keys & OM_PS_K_REP) != 0;
    if (!n_rows) return 0;
    if (keys & OM_PS_K_U) to = to ? to - 1u : held ? to : n_rows - 1u;
    else to = to + 1u < n_rows ? to + 1u : held ? to : 0;
    if (to == *row) return 0;
    *row = (uint16_t)to;
    if (shown) {
        if (*row < *top) *top = *row;
        if (*row >= *top + shown) *top = (uint16_t)(*row - shown + 1u);
    }
    return OM_PS_MOVED;
}

/* --- the lists --- */
static void list_clamp(om_ps *saves)
{   /* after rows went */
    uint16_t n = saves->n_rows, shown = saves->shown;
    if (saves->row >= n) saves->row = n ? (uint16_t)(n - 1u) : 0;
    if (saves->top > saves->row) saves->top = saves->row;
    if (shown && saves->row >= saves->top + shown) saves->top = (uint16_t)(saves->row - shown + 1u);
    if (saves->top + shown > n) saves->top = n > shown ? (uint16_t)(n - shown) : 0;
}

static om_ps_set *set_add(om_ps *saves, uint32_t set, uint8_t alt)
{   /* NULL: no room */
    om_ps_set *added;
    if (saves->n_sets >= 2u * OM_SV_SETS) return 0;
    added = &saves->sets[saves->n_sets++];
    memset(added, 0, sizeof *added);
    added->set = (uint8_t)set;
    added->alt = alt;
    return added;
}

static om_ps_set *set_find(om_ps *saves, uint8_t set, uint8_t alt)
{
    uint32_t i;
    for (i = 0; i < saves->n_sets; i++)
        if (saves->sets[i].set == set && saves->sets[i].alt == alt) return &saves->sets[i];
    return 0;
}

static int set_before(const om_ps_set *a, const om_ps_set *b)
{   /* newest first; equal: the set order */
    if (a->newest != b->newest) return a->newest > b->newest;
    return a->set != b->set ? a->set < b->set : a->alt < b->alt;
}

static void sets_sort(om_ps *saves)
{
    uint32_t i, k;
    for (i = 1; i < saves->n_sets; i++) {
        om_ps_set moved = saves->sets[i];
        for (k = i; k > 0 && set_before(&moved, &saves->sets[k - 1]); k--) saves->sets[k] = saves->sets[k - 1];
        saves->sets[k] = moved;
    }
}

static void sets_build(om_ps *saves)
{   /* every main set, even an empty one, and the kept copies (alt) there are */
    om_sv *sv = saves->sv;
    uint32_t i;
    saves->n_sets = 0;
    for (i = 0; i < sv->nset; i++) {
        om_ps_set *set = set_add(saves, i, 0);
        if (!set) break;
        set->loaded = (uint8_t)(om_sv_set_loaded(sv, i) != 0);
    }
    for (i = 0; i < sv->n; i++) {
        const om_sv_item *save = &sv->it[i];
        om_ps_set *set = set_find(saves, save->set, save->alt);
        if (!set && !(set = set_add(saves, save->set, save->alt))) continue;
        set->n++;
        if (save->d.date > set->newest) set->newest = save->d.date;
    }
    sets_sort(saves);
}

static int list_open_set(om_ps *saves, om_ps_set was)
{   /* 0: the set is gone */
    const om_sv *sv = saves->sv;
    const om_ps_set *set = set_find(saves, was.set, was.alt);
    uint32_t i;
    if (!set) return 0;
    saves->open_set = (uint16_t)(set - saves->sets);
    for (i = 0; i < sv->n && saves->n_rows < OM_PS_ROWS; i++)
        if (sv->it[i].set == was.set && sv->it[i].alt == was.alt) saves->row_item[saves->n_rows++] = (uint16_t)i;
    return 1;
}

static void relist(om_ps *saves)
{
    om_sv *sv = saves->sv;
    om_ps_set was = { 0 };
    uint32_t n;
    if (saves->in_set && saves->open_set < saves->n_sets) was = saves->sets[saves->open_set];
    saves->n_rows = 0;
    saves->list_rc = om_sv_list(sv, saves->tab);
    if (saves->list_rc) sv->n = 0;
    if (saves->tab == OM_SV_SD) sets_build(saves);
    if (saves->tab == OM_SV_SD && saves->in_set) {
        if (!list_open_set(saves, was)) {
            saves->in_set = 0;
            saves->open_set = 0;
            relist(saves);
            return;
        }
    } else {
        n = saves->tab == OM_SV_SD ? saves->n_sets : sv->n;
        while (saves->n_rows < n && saves->n_rows < OM_PS_ROWS) {
            saves->row_item[saves->n_rows] = saves->n_rows;
            saves->n_rows++;
        }
    }
    list_clamp(saves);
}

void om_ps_open(om_ps *saves, om_sv *sv, int global, char (*folders)[OM_PGS_DIR], uint32_t folders_cap, uint16_t shown)
{
    memset(saves, 0, sizeof *saves);
    saves->sv = sv;
    saves->shown = shown;
    saves->global = (uint8_t)(global != 0);
    saves->folders = folders;
    saves->folders_cap = folders_cap;
    saves->tab = OM_SV_CON;
    if (saves->global) {
        saves->page = OM_PS_GAMES;
        ps_list_folders(saves);
    } else
        relist(saves);
}

void om_ps_row(const om_ps *saves, uint16_t row, const om_sv_item **it, const om_ps_set **st)
{
    *it = 0;
    *st = 0;
    if (row >= saves->n_rows) return;
    if (saves->tab == OM_SV_SD && !saves->in_set) *st = &saves->sets[saves->row_item[row]];
    else *it = &saves->sv->it[saves->row_item[row]];
}

/* --- a save's options --- */
const char *om_ps_act_label(const om_ps *saves, uint16_t i)
{
    static const char *const k_label[OM_PSA_N] = { "Copy to the card", "Copy to the console", "Copy to the cartridge",
                                                   "Back up now", "Delete\xE2\x80\xA6" };
    static char s_again[sizeof "Press \1 again to delete"];        /* the longer of the two: a key is one letter */
    if (i >= saves->n_acts) return "";
    if (i != saves->act_row || !saves->armed) return k_label[saves->acts[i]];
    om_pd_keys(s_again, sizeof s_again,
               saves->acts[i] == OM_PSA_DELETE ? "Press \1 again to delete" : "\1 again replaces it");
    return s_again;
}

static void acts_open(om_ps *saves, const om_sv_item *save)
{
    uint16_t n = 0;
    saves->chosen = *save;
    if (save->dev != OM_SV_SD) saves->acts[n++] = OM_PSA_TO_CARD;
    if (save->dev != OM_SV_CON) saves->acts[n++] = OM_PSA_TO_CON;
    if (save->dev != OM_SV_CART) saves->acts[n++] = OM_PSA_TO_CART;
    if (save->dev == OM_SV_CON) saves->acts[n++] = OM_PSA_BACKUP_ALL;
    saves->acts[n++] = OM_PSA_DELETE;
    saves->n_acts = n;
    saves->act_row = 0;
    saves->armed = 0;
    saves->page = OM_PS_ACT;
}

/* --- the operation that is pending --- */
int om_ps_pending(const om_ps *saves) { return saves->pending; }

static void run_format(om_ps *saves)
{
    int rc = om_sv_format(saves->sv, saves->tab);
    saves->armed = 0;
    if (rc) ps_say(saves, OM_PSM_ERR, om_sv_why(rc), 0);
    else ps_say(saves, OM_PSM_OK, saves->tab == OM_SV_CON ? "Formatted: the console's save memory is empty"
                                                          : "Formatted: the cartridge is empty", 0);
    relist(saves);
}

static int run_copy(om_ps *saves, int to)
{   /* OM_SV_ASK: a save of that name is there; the second A replaces it, backed up first */
    int rc = om_sv_copy(saves->sv, &saves->chosen, to, saves->armed);
    if (rc == OM_SV_ASK) {
        saves->armed = 1;
        ps_say(saves, OM_PSM_ASK, to == OM_SV_CON ? "The console has it: \1 again replaces it"
                                                  : "The cartridge has it: \1 again replaces it", 0);
    } else if (!rc)
        ps_say(saves, OM_PSM_OK, "Copied to ", to == OM_SV_CON ? "the console" : "the cartridge");
    return rc;
}

static int run_act(om_ps *saves, int act)
{
    om_sv *sv = saves->sv;
    uint32_t seq = 0;
    int rc, same = 0;
    switch (act) {
    case OM_PSA_TO_CARD:
        rc = om_sv_backup(sv, &saves->chosen, &seq);
        if (!rc) ps_say(saves, OM_PSM_OK, "Copied to the card (SAVES/_MANAGER)", 0);
        return rc;
    case OM_PSA_TO_CON:
        return run_copy(saves, OM_SV_CON);
    case OM_PSA_TO_CART:
        return run_copy(saves, OM_SV_CART);
    case OM_PSA_BACKUP_ALL:
        rc = om_sv_backup_all(sv, &seq, &same);
        if (!rc) ps_say(saves, OM_PSM_OK, same ? "Already backed up: nothing changed" : "Console memory backed up", 0);
        return rc;
    default:
        rc = om_sv_delete(sv, &saves->chosen);
        if (!rc) ps_say(saves, OM_PSM_OK, saves->chosen.dev == OM_SV_SD ? "Deleted (the older set keeps a copy)"
                                                                       : "Deleted (a copy is on the card)", 0);
        return rc;
    }
}

void om_ps_run(om_ps *saves)
{
    int rc, act;
    if (!saves->pending) return;
    saves->pending = 0;
    if (saves->page == OM_PS_LIST) run_format(saves);
    else if (saves->page == OM_PS_IMP) ps_import_run(saves);
    else {
        act = saves->acts[saves->act_row];
        rc = run_act(saves, act);
        if (rc == OM_SV_ASK && (act == OM_PSA_TO_CON || act == OM_PSA_TO_CART)) return;
        if (rc) ps_say(saves, OM_PSM_ERR, om_sv_why(rc), 0);
        saves->armed = 0;
        if (!rc || act != OM_PSA_BACKUP_ALL) saves->page = OM_PS_LIST;
        relist(saves);
    }
}

/* --- the keys --- */
static uint32_t turn_tab(om_ps *saves, int left)
{
    saves->tab = (uint8_t)((saves->tab + (left ? OM_SV_NDEV - 1u : 1u)) % OM_SV_NDEV);
    saves->in_set = 0;
    saves->armed = 0;
    saves->row = saves->top = 0;
    saves->msg_kind = OM_PSM_NONE;
    relist(saves);
    return OM_PS_MOVED;
}

static uint32_t list_enter(om_ps *saves)
{   /* a set's saves, a save's options, or an unformatted device's Format, which asks twice */
    const om_sv_item *save;
    const om_ps_set *set;
    om_ps_row(saves, saves->row, &save, &set);
    saves->msg_kind = OM_PSM_NONE;
    if (set) {
        saves->open_set = saves->row_item[saves->row];
        saves->in_set = 1;
        saves->row = saves->top = 0;
        relist(saves);
    } else if (save) acts_open(saves, save);
    else if (saves->tab == OM_SV_SD || !om_sv_unformatted(saves->sv, saves->tab)) return 0;
    else if (saves->armed) saves->pending = 1;
    else {
        saves->armed = 1;
        ps_say(saves, OM_PSM_ASK, saves->tab == OM_SV_CON ? "Format the console's save memory? Press \1 again"
                                                          : "Format the cartridge? Press \1 again", 0);
    }
    return OM_PS_OK;
}

static uint32_t list_back(om_ps *saves)
{
    uint16_t was_open = saves->open_set, i;
    int was_armed = saves->armed;
    saves->armed = 0;
    saves->msg_kind = OM_PSM_NONE;
    if (was_armed) return OM_PS_BACK;
    if (saves->tab == OM_SV_SD && saves->in_set) {      /* to the sets, on the one it was in */
        saves->in_set = 0;
        relist(saves);
        for (i = 0; i < saves->n_rows; i++) if (saves->row_item[i] == was_open) saves->row = i;
        list_clamp(saves);
        return OM_PS_BACK;
    }
    if (!saves->global) return OM_PS_CLOSE;
    saves->page = OM_PS_GAMES;
    return OM_PS_BACK;
}

static uint32_t key_list(om_ps *saves, uint16_t keys)
{
    if (keys & PS_UP_DOWN) return ps_cursor(&saves->row, &saves->top, saves->n_rows, saves->shown, keys);
    if (keys & (OM_PS_K_L | OM_PS_K_R)) return turn_tab(saves, (keys & OM_PS_K_L) != 0);
    if (keys & OM_PS_K_A) return list_enter(saves);
    if (keys & OM_PS_K_B) return list_back(saves);
    return 0;
}

static uint32_t key_acts(om_ps *saves, uint16_t keys)
{
    if (keys & PS_UP_DOWN) {
        saves->armed = 0;
        if (saves->msg_kind == OM_PSM_ASK) saves->msg_kind = OM_PSM_NONE;
        return ps_cursor(&saves->act_row, 0, saves->n_acts, 0, keys);
    }
    if (keys & OM_PS_K_A) {
        if (saves->acts[saves->act_row] == OM_PSA_DELETE && !saves->armed) {
            saves->armed = 1;
            ps_say(saves, OM_PSM_ASK, "Delete asks twice and backs up first", 0);
        } else
            saves->pending = 1;
        return OM_PS_OK;
    }
    if (!(keys & OM_PS_K_B)) return 0;
    if (saves->armed) {
        saves->armed = 0;
        saves->msg_kind = OM_PSM_NONE;
    } else
        saves->page = OM_PS_LIST;
    return OM_PS_BACK;
}

static uint32_t import_open(om_ps *saves)
{   /* pending: the view says "Reading the card" before the scan */
    if (!saves->import) {
        ps_say(saves, OM_PSM_ERR, "Import: no memory", 0);
        return OM_PS_OK;
    }
    saves->msg_kind = OM_PSM_NONE;
    saves->page = OM_PS_IMP;
    saves->import_step = OM_PSI_SCAN;
    saves->pending = 1;
    return OM_PS_OK;
}

static uint32_t folder_open(om_ps *saves, uint32_t i)
{
    saves->msg_kind = OM_PSM_NONE;
    if (om_sv_set_folder(saves->sv, saves->folders[i])) {
        ps_say(saves, OM_PSM_ERR, om_sv_why(-1), 0);
        return OM_PS_OK;
    }
    saves->page = OM_PS_LIST;
    saves->tab = OM_SV_SD;
    saves->in_set = 0;
    saves->row = saves->top = 0;
    relist(saves);
    return OM_PS_OK;
}

static uint32_t key_folders(om_ps *saves, uint16_t keys)
{   /* row 0 is the import */
    if (keys & PS_UP_DOWN)
        return ps_cursor(&saves->folder_row, &saves->folder_top, saves->n_folders + 1u, saves->shown, keys);
    if ((keys & OM_PS_K_A) && !saves->folder_row) return import_open(saves);
    if ((keys & OM_PS_K_A) && saves->folder_row <= saves->n_folders) return folder_open(saves, saves->folder_row - 1u);
    return (keys & OM_PS_K_B) ? OM_PS_CLOSE : 0;
}

uint32_t om_ps_key(om_ps *saves, uint16_t keys)
{
    if (saves->pending) return 0;                       /* the view runs it first */
    switch (saves->page) {
    case OM_PS_ACT:   return key_acts(saves, keys);
    case OM_PS_GAMES: return key_folders(saves, keys);
    case OM_PS_IMP:   return ps_key_import(saves, keys);
    default:          return key_list(saves, keys);
    }
}
