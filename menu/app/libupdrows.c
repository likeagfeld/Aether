/* menu/app/libupdrows.c -- which of the index's folders changed on the card: each is listed and compared. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "browse.h"                                /* om_bk_name: the online buckets */
#include "msort.h"
#include "satfs.h"
#include "satiator.h"
#include "sd.h"
#include "yield.h"
#ifdef __sh__
#include "boottime.h"
#include "text.h"
#include "vdp2theme.h"
#endif

/* A folder whose names differ is scanned again with its games (only its IP.BIN reads), the rest of the
 * index kept as it is. */
#define OM_PATH_LIBCHK "/aether/LIBCHK.BIN"

#define LATE_SUBFOLDERS 8u /* the buckets' subfolders a late start-up lists: 8, from where the last
                                             * late one stopped (LIBCHK.BIN's second word) */

const char *g_changed[ROWS_MAX];          /* rows scanned again (they changed), and rows gone from the card */
const char *g_gone[ROWS_MAX];
uint32_t g_n_changed, g_n_gone;

/* A changed row is scanned again in part: only the names added in it ("d" or "f" + name, NUL-separated);
 * the names gone from it are dropped with all inside them; what stays is kept as it is. */
#define s_names ((char *)(STAGE + NAMES_OFF))

#define NAMES_CAP (STRINGS_OFF - NAMES_OFF)

static uint32_t s_names_used;

changed_row g_changes[ROWS_MAX];

#ifdef __sh__
#define LU_BUDGET_NTSC (30u + 240u - 90u)
#define LU_BUDGET_PAL  (30u + 200u - 75u)
static uint32_t s_deadline;
static void clock_start(void) { s_deadline = om_boot_timing_get()->start_vbl + (om_tv_is_pal() ? LU_BUDGET_PAL
                                                                      : LU_BUDGET_NTSC); }
static int clock_late(void) { return (int32_t)(om_v2_vblanks() - s_deadline) >= 0; }
#else
uint32_t (*om_lu_now)(void);               /* tests: a clock and its deadline (no clock: no limit) */
uint32_t om_lu_deadline;
static void clock_start(void) { }
static int clock_late(void) { return om_lu_now && (int32_t)(om_lu_now() - om_lu_deadline) >= 0; }
#endif

int lu_is_under(const char *path, const char *dir)
{   /* path is dir or inside it */
    size_t n = strlen(dir);
    return !strncmp(path, dir, n) && (!path[n] || path[n] == '/');
}

int lu_is_under_any(const char *path, const char *const *list, uint32_t n)
{
    uint32_t i;
    for (i = 0; i < n; i++) if (lu_is_under(path, list[i])) return 1;
    return 0;
}

static int is_image_name(const char *n)
{
    size_t k = strlen(n);
    if (k < 4 || n[k - 4] != '.') return 0;
    return ((n[k - 3] | 32) == 'c' && (n[k - 2] | 32) == 'u' && (n[k - 1] | 32) == 'e')
        || ((n[k - 3] | 32) == 'i' && (n[k - 2] | 32) == 's' && (n[k - 1] | 32) == 'o');
}

typedef struct { const char *name; uint16_t len, row; } child;
typedef struct { const child *children; } child_table;

static int by_row_and_name(const void *ctx, uint16_t a, uint16_t b)
{
    const child *x = ((const child_table *)ctx)->children + a, *y = ((const child_table *)ctx)->children + b;
    uint16_t n = x->len < y->len ? x->len : y->len;
    int d;
    if (x->row != y->row) return x->row < y->row ? -1 : 1;
    if ((d = memcmp(x->name, y->name, n)) != 0) return d;
    return x->len == y->len ? 0 : x->len < y->len ? -1 : 1;
}

static const char *row_path(const om_libidx *l, uint32_t f) { return l->pool + om_be32(l->fold + 8 * f); }

static int add_name(char kind, const char *name, size_t nl)
{
    if (s_names_used + nl + 2 > NAMES_CAP) return 0;
    s_names[s_names_used++] = kind;
    memcpy(s_names + s_names_used, name, nl);
    s_names[s_names_used + nl] = 0;
    s_names_used += (uint32_t)nl + 1;
    return 1;
}

/* a row's listing against its children in the index (order[lo..hi), by name): 1 changed (g_changes[slot] filled), 0 the same */
static int row_changed(const om_libidx *index, uint32_t row, const om_listing *listing, const child *children,
                       uint16_t *order, uint32_t lo,
                       uint32_t hi, uint8_t *seen, char *cue, uint32_t cue_cap, uint32_t slot)
{
    const char *folder = row_path(index, row), *q;
    uint32_t i, depth = 1, cue_used = 0, dirs = 0, images = 0, names_were = s_names_used;
    int cues_read = 0, ok = 1, box = 0;
    for (q = folder; *q; q++) depth += *q == '/';
    memset(seen + lo, 0, hi - lo);
    memset(&g_changes[slot], 0, sizeof g_changes[slot]);
    g_changes[slot].added = s_names + s_names_used;
    for (i = 0; i < listing->n; i++) {
        const char *name = om_listing_name(listing, i);
        int dir = om_listing_isdir(listing, i);
        uint32_t from = lo, to = hi;
        size_t name_len = strlen(name);
        if (!dir && !strcmp(name, "BOX.TGA")) box = 1;
        if (om_is_hidden_name(name, 0) || (!dir && !is_image_name(name))) continue;
        while (from < to) {                                      /* the name among the row's children (by name) */
            uint32_t mid = (from + to) / 2;
            const child *c = &children[order[mid]];
            int d = memcmp(c->name, name, c->len < name_len ? c->len : name_len);
            if (!d) d = c->len == name_len ? 0 : c->len < name_len ? -1 : 1;
            if (d < 0) from = mid + 1; else to = mid;
        }
        if (from < hi && children[order[from]].len == name_len && !memcmp(children[order[from]].name, name, name_len)) {
            /* all of its */
            for (; from < hi && children[order[from]].len == name_len && !memcmp(children[order[from]].name, name,
                                                                      name_len); from++) seen[from] = 1;
            if (dir) dirs++; else images++;
            continue;
        }
        if (dir) {
            if (depth >= OM_SCAN_MAXDEPTH) continue;         /* past the scan's depth: not scanned */
        } else {
            if (!cues_read) {                                /* an image a .cue of this folder names is its data */
                uint32_t k;
                char path[260];
                cues_read = 1;
                for (k = 0; k < listing->n; k++) {
                    const char *cue_name = om_listing_name(listing, k);
                    size_t cue_len = strlen(cue_name);
                    int got;
                    if (om_listing_isdir(listing, k) || cue_len < 4 || !same_ignoring_case(cue_name + cue_len - 4,
                                                                      ".cue")) continue;
                    if (strlen(folder) + 1 + cue_len > 255 || cue_used + 260 > cue_cap) continue;
                    strcpy(path, folder); strcat(path, "/"); strcat(path, cue_name);
                    if ((got = om_satfs()->cue_files(om_satfs()->ctx, path, cue + cue_used, cue_cap - cue_used)) > 0) {
                        const char *r = cue;
                        r = cue + cue_used;
                        while (got-- > 0) r += strlen(r) + 1;
                        cue_used = (uint32_t)(r - cue);
                    }
                }
            }
            {
                const char *r = cue;
                int is_data = 0;
                while (r < cue + cue_used && !is_data) { is_data = same_ignoring_case(r, name); r += strlen(r) + 1; }
                if (is_data) continue;
            }
            if (same_ignoring_case(name + name_len - 4, ".cue")) g_changes[slot].full = 1;
        }
        if (dir) dirs++; else images++;
        ok &= add_name(dir ? 'd' : 'f', name, name_len);
        g_changes[slot].n_added++;
    }
    g_changes[slot].removed = s_names + s_names_used;
    for (i = lo; i < hi; i++)
        if (!seen[i]) { ok &= add_name('-', children[order[i]].name, children[order[i]].len);
                        g_changes[slot].n_removed++; }
    if (!g_changes[slot].n_added && !g_changes[slot].n_removed) { s_names_used = names_were; return 0; }
    if (!ok || (!dirs && images <= 1)) g_changes[slot].full = 1;
    g_changes[slot].has_box = (uint8_t)box;
    return 1;
}

/* one folder row listed and compared: changed into s_inc, gone into g_gone */
static void check_row(const om_libidx *index, uint32_t row, om_listing *listing, child *children, uint16_t *order,
                      const uint16_t *lo,
                      uint8_t *seen, char *cue)
{
    int rc;
    om_yield();                                              /* a frame between path commands (the loading screen) */
    rc = om_satfs()->list(om_satfs()->ctx, row_path(index, row), listing);
    om_lu_last.checked++;
    if (rc == OM_SD_NOFILE || rc == om_sd_err(-5)) {         /* FR_NO_PATH: the folder is gone */
        g_gone[g_n_gone++] = row_path(index, row);
        return;
    }
    if (rc || listing->overflow) return;                          /* cannot tell this time */
    om_listing_sort(listing);                                     /* (om_listing_name reads the sorted order) */
    if (row_changed(index, row, listing, children, order, lo[row], lo[row + 1], seen, cue, 4096, g_n_changed) > 0)
        g_changed[g_n_changed++] = row_path(index, row);
}

/* every folder row of the index (but the root), from the cursor on, until the clock's deadline (at least one row):
 * changed rows into s_inc, rows gone into g_gone; keep[] (entries then rows) as before */
void lu_check_rows(om_card *card, const om_card_bufs *bufs, const uint8_t *keep)
{
    const om_libidx *index = &card->lib;
    uint32_t n_rows = index->nfolders, n_entries = index->count, n = 0, i, j, f, start = 0, done = 0, n_late = 0;
    uint8_t *pool = (uint8_t *)bufs->work->pool, *p = pool;
    child *children = (child *)(void *)p;
    uint16_t *order, *tmp, *first_child;
    uint8_t *seen, *listed;
    char *cue;
    om_listing *listing = &bufs->work->b;
    uint32_t cursor[3] = { 0, 0, 0 }, len, sub_start;
    /* LIBCHK.BIN: the round robin's next row, the buckets' subfolders' (8 B;
                                                 * 4 B from an older menu: the second 0); 12: om_sd_read_all's room */
    child_table table;
    g_n_changed = g_n_gone = 0;
    s_names_used = 0;
    clock_start();
    if (n_rows < 2) return;
    p += (uint32_t)sizeof *children * (n_entries + n_rows);
    order = (uint16_t *)(void *)p; p += 2 * (n_entries + n_rows);
    tmp = (uint16_t *)(void *)p; p += 2 * (n_entries + n_rows);
    first_child = (uint16_t *)(void *)p; p += 2 * (n_rows + 1);
    seen = p; p += n_entries + n_rows;
    listed = p; p += n_rows;
    cue = (char *)p;
    if (p + 4096 > pool + sizeof bufs->work->pool) return;    /* (an index this large has a full pool: not checked) */
    for (i = 0; i < n_entries; i++) { /* each entry: the name it has in its row's folder */
        const uint8_t *r = index->table + 32 * i;
        uint16_t f = om_be16(r + 0x18);
        const char *path = index->pool + om_be32(r + 0x14), *rel = path, *sl;
        if (!keep[i] || f >= n_rows) continue;
        if (f) rel = path + strlen(row_path(index, f)) + 1;
        sl = strchr(rel, '/');
        children[n].name = rel; children[n].len = (uint16_t)(sl ? (size_t)(sl - rel) : strlen(rel));
        children[n].row = f;
        order[n] = (uint16_t)n; n++;
    }
    for (i = 1; i < n_rows; i++) {                               /* each row: its name in its parent's folder */
        uint16_t parent = om_be16(index->fold + 8 * i + 4);
        const char *path = row_path(index, i);
        if (!keep[n_entries + i] || parent >= n_rows) continue;
        children[n].name = parent ? path + strlen(row_path(index, parent)) + 1 : path;
        children[n].len = (uint16_t)strlen(children[n].name); children[n].row = parent;
        order[n] = (uint16_t)n; n++;
    }
    table.children = children;
    om_msort(order, n, tmp, by_row_and_name, &table);
    for (i = 0, j = 0; i <= n_rows; i++) {                       /* first_child[f] on: row f's children */
        while (j < n && children[order[j]].row < i) j++;
        first_child[i] = (uint16_t)j;
    }
    if (om_sd_read_all(OM_PATH_LIBCHK, cursor, sizeof cursor, &len) == 0 && len >= 4) start = cursor[0] % (n_rows - 1);
    sub_start = cursor[1] % (n_rows - 1);
    memset(listed, 0, n_rows);
    for (f = 1; f < n_rows; f++) { /* the online buckets first, the deadline or not: Aether
                                                              * Online needs their new discs; not in the cut */
        int k;
        const char *path = row_path(index, f);
        for (k = 0; k < OM_BK_COUNT && strcmp(path, om_bk_name(k)); k++)
            ;
        if (k == OM_BK_COUNT || !keep[n_entries + f] || g_n_changed >= ROWS_MAX || g_n_gone >= ROWS_MAX) continue;
        listed[f] = 1;
        check_row(index, f, listing, children, order, first_child, seen, cue);
    }
    for (j = 0; j < n_rows - 1; j++) { /* then their direct subfolders: late, at most LATE_SUBFOLDERS;
                                                              * the next late start-up goes on where this stopped */
        uint16_t parent;
        f = 1 + (sub_start + j) % (n_rows - 1);
        parent = om_be16(index->fold + 8 * f + 4);
        if (parent >= n_rows || listed[parent] != 1 || listed[f] || !keep[n_entries + f] || g_n_changed >= ROWS_MAX ||
            g_n_gone >= ROWS_MAX) continue;
        if (clock_late() && n_late++ == LATE_SUBFOLDERS) { cursor[1] = f - 1; break; }
        listed[f] = 2;
        check_row(index, f, listing, children, order, first_child, seen, cue);
    }
    for (j = 0; j < n_rows - 1 && g_n_changed < ROWS_MAX && g_n_gone < ROWS_MAX; j++) {
        f = 1 + (start + j) % (n_rows - 1);                      /* every other row in turn */
        if (listed[f] || !keep[n_entries + f]) continue;
        if (done && clock_late()) { om_lu_last.cut = 1; break; }
        listed[f] = 1;
        cursor[0] = (start + j + 1) % (n_rows - 1);
        check_row(index, f, listing, children, order, first_child, seen, cue);
        done++;
    }
    if (om_lu_last.cut) {                                    /* the next start-up goes on from here; no cut: every row
                                                              * was listed, nothing to keep */
        om_lu_last.next = cursor[0];
        om_sd_write_buf(OM_PATH_LIBCHK, cursor, 8);
    }
    om_lu_last.changed = g_n_changed;
    om_lu_last.gone = g_n_gone;
}

/* an entry's or row's path inside a changed row: dropped when the row is scanned again in full, or when the name it
 * has in that row (its first component there) is gone from it; else kept as it is */
int lu_is_dropped(const char *path)
{
    uint32_t i, k;
    for (i = 0; i < g_n_gone; i++) if (lu_is_under(path, g_gone[i])) return 1;
    for (i = 0; i < g_n_changed; i++) {
        size_t row_len = strlen(g_changed[i]), component_len;
        const char *rest, *slash, *removed = g_changes[i].removed;
        if (!lu_is_under(path, g_changed[i])) continue;
        if (g_changes[i].full) return 1;
        if (!path[row_len]) continue; /* the row itself: kept (the scan's copy is the same row) */
        rest = path + row_len + 1;
        slash = strchr(rest, '/');
        component_len = slash ? (size_t)(slash - rest) : strlen(rest);
        for (k = 0; k < g_changes[i].n_removed; k++, removed += strlen(removed) + 1)
            if (strlen(removed + 1) == component_len && !memcmp(removed + 1, rest, component_len)) return 1;
    }
    return 0;
}
