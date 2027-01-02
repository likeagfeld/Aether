/* menu/src/browse.c -- see browse.h. BSD-3-Clause. */
#include <string.h>
#include "browse.h"
#include "discset.h"
#include "msort.h"
#include "om_fmt.h"
#include "settings.h"

static const char *const k_vroot[OM_VR_COUNT] = { "Favorites", "Recently Played", "A-Z", "Genre", "Region" };
static const char *const k_region[5] = { "Japan", "Asia (NTSC)", "North America", "Europe/PAL", "Brazil" };  /* bits J T U E B */


const char *om_vroot_name(uint8_t vr) { return vr < OM_VR_COUNT ? k_vroot[vr] : "?"; }

/* the root's bucket folders, once (the tree does not change under a browser): a name compare each root folder */
static void find_buckets(om_browse *b)
{
    const om_tree *t = b->tree;
    uint32_t i, k;
    for (i = t->start[0]; i < (uint32_t)t->start[0] + t->count[0]; i++)
        for (k = 0; k < OM_BK_COUNT; k++)
            if (t->items[i].kind == 0 && !b->bucket[k] && !strcmp(t->fpath[t->items[i].idx], om_bk_name(k)))
                b->bucket[k] = t->items[i].idx;
    for (i = t->start[0]; i < (uint32_t)t->start[0] + t->count[0]; i++)   /* a card not saved since the rename */
        for (k = 0; k < OM_BK_COUNT; k++)
            if (t->items[i].kind == 0 && !b->bucket[k] && om_bk_old_name(k)
                && !strcmp(t->fpath[t->items[i].idx], om_bk_old_name(k)))
                b->bucket[k] = t->items[i].idx;
}

static int is_bucket(const om_browse *b, uint16_t x)
{
    uint32_t k;
    for (k = 0; k < OM_BK_COUNT; k++)
        if (x && x == b->bucket[k]) return 1;
    return 0;
}

static __attribute__((noinline)) void add(om_browse *b, uint8_t kind, uint16_t idx)   /* noinline: its callers inline it otherwise */
{
    if (b->n < OM_VIEW_CAP) {
        b->view[b->n].kind = kind;
        b->view[b->n].idx = idx;
        b->n++;
    }
}

static int multi(const om_browse *b) { return b->sort_mode == OM_SORT_MULTI; }

static int ok(const om_browse *b, uint16_t e)
{
    return !om_sort_hidden(b->sort, e) && (!multi(b) || om_sort_set_row(b->sort, e)) &&
           om_entry_passes(b->sort, e, b->filter_genre, b->filter_region);
}

/* a set that fills folder x (libsort.h OM_DS_FOLD): its row, listed in x's place; 0xFFFF when x is a folder row */
static uint16_t fold_row(const om_browse *b, uint16_t x)
{
    const om_tree *t = b->tree;
    uint32_t i;
    for (i = t->start[x]; i < (uint32_t)t->start[x] + t->count[x]; i++) {
        uint16_t e = t->items[i].idx;
        uint32_t m = t->items[i].kind == 0 ? OM_DS_NONE : om_sort_set(b->sort, e);
        if (m == OM_DS_NONE) return 0xFFFF;
        if (m == OM_DS_FOLD) return e;
    }
    return 0xFFFF;
}

/* Favorites / Recently Played: each entry as its set's row (a list may name another disc), once, under the filter */
static uint32_t plist_rows(const om_browse *b, const om_plist *p, uint16_t *out)
{
    uint32_t i, j, n = 0;
    for (i = 0; i < p->n; i++) {
        uint16_t e = p->idx[i];
        if (e >= b->sort->n) continue;
        if (om_sort_hidden(b->sort, e)) e = (uint16_t)om_discset_row(b->lib, e);
        if (!ok(b, e)) continue;
        for (j = 0; j < n && out[j] != e; j++) ;
        if (j == n) out[n++] = e;
    }
    return n;
}

uint32_t om_browse_plist_n(om_browse *b, const om_plist *p) { return plist_rows(b, p, b->tmp); }

static void add_games(om_browse *b, uint32_t ng, int sorted)
{
    uint32_t i;
    if (sorted)
        om_sort_entries(b->sort, b->sort_mode, b->scratch, ng, b->tmp);
    for (i = 0; i < ng; i++)
        add(b, OM_IT_GAME, b->scratch[i]);
}

static int in_bucket(const om_browse *b, uint8_t vr, uint16_t arg, uint16_t e)
{
    const om_sortkey *k = &b->sort->key[e];
    if (vr == OM_VR_AZ) return om_title_letter(k->title) == arg;
    if (vr == OM_VR_GENRE) return k->genre == arg;
    if (vr == OM_VR_REGION) return arg == OM_SUB_UNKNOWN ? !(k->region & 0x1Fu) : (k->region >> arg) & 1u;
    return 0;
}

/* A "handle" below is a LIBRARY.IDX index, or OM_MAX_ENTRIES plus a folder index. */
static int cmp_folder(const void *ctx, uint16_t a, uint16_t b)
{
    const om_browse *x = (const om_browse *)ctx;
    const char *na = a >= OM_MAX_ENTRIES ? om_tree_folder_name(x->tree->fpath[a - OM_MAX_ENTRIES]) : x->sort->key[a].title;
    const char *nb = b >= OM_MAX_ENTRIES ? om_tree_folder_name(x->tree->fpath[b - OM_MAX_ENTRIES]) : x->sort->key[b].title;
    return om_name_cmp(na, a >= OM_MAX_ENTRIES ? (uint32_t)strlen(na) : om_sortkey_len(x->sort, a),
                       nb, b >= OM_MAX_ENTRIES ? (uint32_t)strlen(nb) : om_sortkey_len(x->sort, b));
}

static void add_buckets(om_browse *b, uint8_t vr)
{
    uint8_t seen[256];
    uint32_t e, i;
    memset(seen, 0, sizeof seen);
    for (e = 0; e < b->sort->n; e++) {
        const om_sortkey *k = &b->sort->key[e];
        if (!ok(b, (uint16_t)e)) continue;
        if (vr == OM_VR_AZ) seen[om_title_letter(k->title)] = 1;
        else if (vr == OM_VR_GENRE) seen[k->genre] = 1;
        else {
            if (!(k->region & 0x1Fu)) seen[OM_SUB_UNKNOWN] = 1;
            for (i = 0; i < 5; i++) if (k->region & (1u << i)) seen[i] = 1;
        }
    }
    if (vr == OM_VR_AZ) {
        if (seen['#']) add(b, OM_IT_VSUB, '#');
        for (i = 'A'; i <= 'Z'; i++) if (seen[i]) add(b, OM_IT_VSUB, (uint16_t)i);
    } else if (vr == OM_VR_GENRE) {
        for (i = 0; i < b->sort->ngenre; i++) if (seen[b->sort->genre_by_rank[i]]) add(b, OM_IT_VSUB, b->sort->genre_by_rank[i]);
        if (seen[0xFF]) add(b, OM_IT_VSUB, OM_SUB_UNKNOWN);
    } else {
        for (i = 0; i < 5; i++) if (seen[i]) add(b, OM_IT_VSUB, (uint16_t)i);
        if (seen[OM_SUB_UNKNOWN]) add(b, OM_IT_VSUB, OM_SUB_UNKNOWN);
    }
}

static void rebuild(om_browse *b)
{
    uint32_t i, ng = 0;
    b->n = 0;
    if (b->loc.kind == OM_LOC_FILL) {
        b->fill_on = b->fill ? b->fill(b) : 0;
    } else if (multi(b)) {                                 /* the Multi-disc list: every set's row, A-Z */
        for (i = 0; i < b->sort->n; i++)
            if (ok(b, (uint16_t)i)) b->scratch[ng++] = (uint16_t)i;
        add_games(b, ng, 1);
    } else if (b->loc.kind == OM_LOC_CARD) {
        const om_tree *t = b->tree;
        uint16_t f = b->loc.arg;
        uint32_t nother = 0;
        if (f == 0 && b->online) add(b, OM_IT_ONLINE, 0);              /* Aether Online: the first row */
        if (f == 0)
            for (i = 0; i < OM_VR_COUNT; i++) add(b, OM_IT_VROOT, (uint16_t)i);   /* above the card tree */
        for (i = t->start[f]; i < (uint32_t)t->start[f] + t->count[f]; i++) {   /* the folders */
            uint16_t x = t->items[i].idx, r;
            if (t->items[i].kind == 0) {
                if (f == 0 && is_bucket(b, x)) continue;               /* reached from the Online row's popup */
                if ((r = fold_row(b, x)) == 0xFFFF) b->scratch[nother++] = (uint16_t)(OM_MAX_ENTRIES + x);
                else if (ok(b, r)) b->scratch[nother++] = r;        /* a set's own folder: its game, by the folder */
            } else if (om_sort_is_folder(b->sort, x) && ok(b, x)) b->scratch[nother++] = x;
        }
        if (nother > 1)
            om_msort(b->scratch, nother, b->tmp, cmp_folder, b);
        for (i = 0; i < nother; i++) {
            uint16_t h = b->scratch[i];
            add(b, h >= OM_MAX_ENTRIES ? OM_IT_FOLDER : OM_IT_GAME, h >= OM_MAX_ENTRIES ? (uint16_t)(h - OM_MAX_ENTRIES) : h);
        }
        for (i = t->start[f]; i < (uint32_t)t->start[f] + t->count[f]; i++)    /* then the files */
            if (t->items[i].kind != 0 && !om_sort_is_folder(b->sort, t->items[i].idx) && ok(b, t->items[i].idx))
                b->scratch[ng++] = t->items[i].idx;
        add_games(b, ng, 1);
    } else if (b->loc.kind == OM_LOC_VROOT && (b->loc.vroot == OM_VR_FAVS || b->loc.vroot == OM_VR_RECENT)) {
        ng = plist_rows(b, b->loc.vroot == OM_VR_FAVS ? b->favs : b->recent, b->scratch);
        add_games(b, ng, b->loc.vroot == OM_VR_FAVS);                       /* plan Q4: recent stays MRU */
    } else if (b->loc.kind == OM_LOC_VROOT) {
        add_buckets(b, b->loc.vroot);
    } else {
        for (i = 0; i < b->sort->n; i++)
            if (ok(b, (uint16_t)i) && in_bucket(b, b->loc.vroot, b->loc.arg, (uint16_t)i)) b->scratch[ng++] = (uint16_t)i;
        add_games(b, ng, 1);
    }
}

static void clamp(om_browse *b)
{
    if (!b->n) { b->cur = b->top = 0; return; }
    if (b->cur >= b->n) b->cur = (uint16_t)(b->n - 1);
    if (b->view[b->cur].kind == OM_IT_HEAD) b->cur = b->cur + 1u < b->n ? (uint16_t)(b->cur + 1) : (uint16_t)(b->cur - 1);
    if (b->cur < b->top) b->top = b->cur;
    if (b->cur >= b->top + OM_ROWS) b->top = (uint16_t)(b->cur - OM_ROWS + 1);
    if (b->top + OM_ROWS > b->n) b->top = b->n > OM_ROWS ? (uint16_t)(b->n - OM_ROWS) : 0;
}

static uint16_t *slot(om_browse *b, uint16_t **top)
{
    if (b->loc.kind == OM_LOC_CARD) { *top = &b->ctop[b->loc.arg]; return &b->ccur[b->loc.arg]; }
    if (b->loc.kind == OM_LOC_VROOT) { *top = &b->vtop[b->loc.vroot]; return &b->vcur[b->loc.vroot]; }
    *top = &b->vtop[OM_VR_COUNT];
    return &b->vcur[OM_VR_COUNT];
}

static void save(om_browse *b) { uint16_t *t, *c = slot(b, &t); *c = b->cur; *t = b->top; }
static void restore(om_browse *b) { uint16_t *t, *c = slot(b, &t); b->cur = *c; b->top = *t; clamp(b); }

static __attribute__((noinline)) int push(om_browse *b, om_loc nl)
{   /* into nl, B coming back here */
    if (b->depth >= sizeof b->stack / sizeof b->stack[0]) return 0;
    save(b);
    b->stack[b->depth++] = b->loc;
    b->loc = nl;
    rebuild(b);
    restore(b);
    return 1;
}

static void reselect(om_browse *b, om_item want)
{
    uint16_t i;
    for (i = 0; i < b->n; i++)
        if (b->view[i].kind == want.kind && b->view[i].idx == want.idx) { b->cur = i; break; }
    clamp(b);
}

static void to_root(om_browse *b)
{   /* the card root, its cursor at the top */
    b->depth = 0;
    b->loc.kind = OM_LOC_CARD;
    b->loc.arg = 0;
    b->ccur[0] = b->ctop[0] = 0;
    rebuild(b);
    restore(b);
}

/* into folder f of the card folder shown: its row, or at the root a bucket (not listed), entered as a row would be */
static int into(om_browse *b, uint16_t f)
{
    om_item want;
    const om_item *sel;
    if (b->loc.kind == OM_LOC_CARD && !b->loc.arg && !multi(b) && is_bucket(b, f)) {
        om_loc nl = b->loc;
        nl.arg = f;
        return push(b, nl);
    }
    want.kind = OM_IT_FOLDER;
    want.idx = f;
    reselect(b, want);
    sel = om_browse_selected(b);
    return sel && sel->kind == OM_IT_FOLDER && sel->idx == f && om_browse_enter(b) == 1;
}

static uint16_t row_of(const om_browse *b, uint16_t entry)
{   /* another disc of a set: the set's row */
    return entry < b->sort->n && om_sort_hidden(b->sort, entry) ? (uint16_t)om_discset_row(b->lib, entry) : entry;
}

static int select_game(om_browse *b, uint16_t row)
{
    om_item want = { OM_IT_GAME, row };
    const om_item *sel;
    reselect(b, want);
    sel = om_browse_selected(b);
    return sel && sel->kind == OM_IT_GAME && sel->idx == row;
}

int om_browse_reveal(om_browse *b, uint16_t entry)
{
    const om_tree *t = b->tree;
    uint16_t chain[OM_MAX_DEPTH], f, home = 0xFFFF;
    uint32_t i;
    int n = 0, j;
    entry = row_of(b, entry);
    if (entry >= b->lib->count || entry >= b->sort->n || !ok(b, entry)) { to_root(b); return 0; }
    if (multi(b)) home = 0;                                /* the Multi-disc list is flat */
    for (f = 0; f < t->nfolders && home == 0xFFFF; f++)
        for (i = t->start[f]; i < (uint32_t)t->start[f] + t->count[f]; i++)
            if (t->items[i].kind != 0 && t->items[i].idx == entry) { home = f; break; }
    if (home == 0xFFFF) { to_root(b); return 0; }
    if (om_sort_set(b->sort, entry) == OM_DS_FOLD && home && !multi(b)) home = t->parent[home];   /* in its folder's place */
    for (f = home; f != 0; f = t->parent[f]) {
        if (n >= (int)OM_MAX_DEPTH) { to_root(b); return 0; }
        chain[n++] = f;
    }
    to_root(b);
    for (j = n - 1; j >= 0; j--)
        if (!into(b, chain[j])) { to_root(b); return 0; }
    if (!select_game(b, entry)) { to_root(b); return 0; }
    return 1;
}

void om_browse_place(const om_browse *b, char *out, uint32_t cap)
{
    out[0] = 0;
    if (b->loc.kind == OM_LOC_VROOT || b->loc.kind == OM_LOC_VSUB) om_browse_path(b, out, cap);
}

/* into the row that place ("/Genre/Racing", "/Racing") names first; what is left of place, NULL: no such row */
static const char *enter_named(om_browse *b, const char *place)
{
    char name[OM_PLIST_FROM];
    size_t n;
    uint16_t i;
    for (i = 0; *place == '/' && i < b->n; i++) {
        if (b->view[i].kind != OM_IT_VROOT && b->view[i].kind != OM_IT_VSUB) continue;
        om_browse_label(b, &b->view[i], name, sizeof name);
        n = strlen(name) - 1u;                              /* without the label's "/" */
        if (strncmp(place + 1, name, n) || (place[1 + n] && place[1 + n] != '/')) continue;
        b->cur = i;
        return om_browse_enter(b) == 1 ? place + 1 + n : NULL;
    }
    return NULL;
}

int om_browse_return(om_browse *b, const char *place, uint16_t entry)
{
    to_root(b);
    while (place && *place) place = enter_named(b, place);
    return place && b->depth && select_game(b, row_of(b, entry)) ? 1 : om_browse_reveal(b, entry);
}

int om_browse_in_aether(const om_browse *b, uint16_t entry)
{
    uint32_t f;
    if (!b->bucket[OM_BK_AETHER] || entry >= b->lib->count) return 0;
    for (f = om_be16(b->lib->table + 32u * entry + 0x18); f && f < b->tree->nfolders; f = b->tree->parent[f])
        if (f == b->bucket[OM_BK_AETHER]) return 1;      /* LIBRARY.IDX row +0x18: the entry's folder (tree.c) */
    return 0;
}

void om_browse_add(om_browse *b, uint8_t kind, uint16_t idx) { add(b, kind, idx); }

int om_browse_open_fill(om_browse *b, om_browse_fill_fn fill)
{
    om_loc nl = { OM_LOC_FILL, 0, 0 };
    to_root(b);
    if (!b->bucket[OM_BK_AETHER]) return 0;
    b->fill = fill;
    b->vcur[OM_VR_COUNT] = b->vtop[OM_VR_COUNT] = 0;
    return push(b, nl);
}

int om_browse_close_fill(om_browse *b)
{
    if (b->loc.kind != OM_LOC_FILL) return 0;
    to_root(b);
    return 1;
}

int om_browse_off(const om_browse *b, uint16_t row) { return b->loc.kind == OM_LOC_FILL && row >= b->fill_on; }

int om_browse_open_bucket(om_browse *b, uint32_t k)
{
    to_root(b);
    return k < OM_BK_COUNT && b->bucket[k] && into(b, b->bucket[k]);
}

void om_browse_init(om_browse *b, const om_tree *t, const om_libidx *l, const om_sortctx *s, const om_gamesdb *db,
                    const om_plist *favs, const om_plist *recent)
{
    memset(b, 0, sizeof *b);
    b->tree = t; b->lib = l; b->sort = s; b->db = db; b->favs = favs; b->recent = recent;
    b->filter_genre = OM_FILTER_ANY;
    b->loc.kind = OM_LOC_CARD;
    find_buckets(b);
    rebuild(b);
}

void om_browse_refresh(om_browse *b)
{
    om_item want;
    const om_item *sel = om_browse_selected(b);
    want.kind = sel ? sel->kind : 0xFF;
    want.idx = sel ? sel->idx : 0;
    rebuild(b);
    reselect(b, want);
}

void om_browse_set(om_browse *b, uint8_t sort_mode, uint16_t filter_genre, uint8_t filter_region)
{
    int flip = (sort_mode == OM_SORT_MULTI) != multi(b) && b->loc.kind != OM_LOC_FILL;
    b->sort_mode = sort_mode;
    b->filter_genre = filter_genre;
    b->filter_region = filter_region;
    if (flip) to_root(b);                                  /* into or out of the flat Multi-disc list */
    else om_browse_refresh(b);
}

const om_item *om_browse_items(const om_browse *b, uint16_t *n) { *n = b->n; return b->view; }
const om_item *om_browse_selected(const om_browse *b) { return b->n ? &b->view[b->cur] : NULL; }

void om_browse_move(om_browse *b, int delta)
{
    int c = (int)b->cur + delta;
    if (!b->n) return;
    if (c < 0) c = 0;
    if (c > (int)b->n - 1) c = (int)b->n - 1;
    if (b->view[c].kind == OM_IT_HEAD && delta < 0 && c > 0) c--;   /* up past a heading (clamp steps down past it) */
    b->cur = (uint16_t)c;
    clamp(b);
}

void om_browse_step(om_browse *b, int dir, int wrap)
{   /* one row; a fresh press (wrap) past either end goes round to the other */
    if (wrap && b->n && (dir < 0 ? b->cur <= (b->view[0].kind == OM_IT_HEAD) : b->cur + 1 >= b->n))
        dir = dir < 0 ? (int)b->n : -(int)b->n;
    om_browse_move(b, dir);
}

void om_browse_page(om_browse *b, int dir) { om_browse_move(b, dir < 0 ? -(int)OM_ROWS : (int)OM_ROWS); }

int om_browse_enter(om_browse *b)
{
    const om_item *it = om_browse_selected(b);
    om_loc nl;
    if (!it) return 0;
    if (it->kind == OM_IT_GAME) return om_browse_off(b, b->cur) ? 4 : 2;
    if (it->kind == OM_IT_ONLINE) return 3;
    if (it->kind == OM_IT_HEAD) return 0;
    nl = b->loc;
    if (it->kind == OM_IT_FOLDER) { nl.kind = OM_LOC_CARD; nl.arg = it->idx; }
    else if (it->kind == OM_IT_VROOT) { nl.kind = OM_LOC_VROOT; nl.vroot = (uint8_t)it->idx; nl.arg = 0; }
    else { nl.kind = OM_LOC_VSUB; nl.arg = it->idx; b->vcur[OM_VR_COUNT] = b->vtop[OM_VR_COUNT] = 0; }
    return push(b, nl);
}

int om_browse_back(om_browse *b)
{
    if (!b->depth) return 0;
    save(b);
    b->loc = b->stack[--b->depth];
    rebuild(b);
    restore(b);
    return 1;
}

static const char *sub_name(const om_browse *b, uint8_t vr, uint16_t code, char letter[2])
{
    const char *g;
    if (code == OM_SUB_UNKNOWN && vr != OM_VR_AZ) return "Unknown";
    if (vr == OM_VR_AZ) { letter[0] = (char)code; letter[1] = 0; return letter; }
    if (vr == OM_VR_GENRE) { g = b->db ? om_gamesdb_genre(b->db, (uint8_t)code) : NULL; return g ? g : "?"; }
    return code < 5 ? k_region[code] : "?";
}

static uint32_t app(char *out, uint32_t o, uint32_t cap, const char *s)
{
    while (*s && o + 1 < cap) out[o++] = *s++;
    out[o] = 0;
    return o;
}

void om_browse_label(const om_browse *b, const om_item *it, char *out, uint32_t cap)
{
    char letter[2];
    uint32_t o = 0;
    out[0] = 0;
    if (!it || it->kind == OM_IT_GAME) return;              /* games are titled by the view (om_title) */
    if (it->kind == OM_IT_FOLDER) o = app(out, 0, cap, om_tree_folder_name(b->tree->fpath[it->idx]));
    else if (it->kind == OM_IT_VROOT) o = app(out, 0, cap, om_vroot_name((uint8_t)it->idx));
    else if (it->kind == OM_IT_ONLINE) { app(out, 0, cap, "Aether Online"); return; }   /* a row, not a folder */
    else if (it->kind == OM_IT_HEAD) { app(out, 0, cap, "Not everyone has these"); return; }
    else o = app(out, 0, cap, sub_name(b, b->loc.vroot, it->idx, letter));
    app(out, o, cap, "/");                                   /* the folder glyph (ASCII font) */
}

void om_browse_path(const om_browse *b, char *out, uint32_t cap)
{
    char letter[2];
    uint32_t o = app(out, 0, cap, "/");
    if (b->loc.kind == OM_LOC_FILL) { app(out, o, cap, b->tree->fpath[b->bucket[OM_BK_AETHER]]); return; }
    if (multi(b)) { app(out, o, cap, "Multi-disc"); return; }
    if (b->loc.kind == OM_LOC_CARD) { app(out, o, cap, b->tree->fpath[b->loc.arg]); return; }
    o = app(out, o, cap, om_vroot_name(b->loc.vroot));
    if (b->loc.kind == OM_LOC_VSUB) {
        o = app(out, o, cap, "/");
        app(out, o, cap, sub_name(b, b->loc.vroot, b->loc.arg, letter));
    }
}

uint32_t om_browse_games(const om_browse *b)
{
    uint32_t e, n = 0;
    for (e = 0; e < b->lib->count && e < b->sort->n; e++)    /* a set once: its other discs are hidden (ok) */
        if (ok(b, (uint16_t)e)) n++;
    return n;
}
