/* menu/app/libupdrows.c -- which of the index's folders changed on the card: each is listed and compared.
 * BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "browse.h"                     /* om_bk_name: the online buckets */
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

#define OM_PATH_LIBCHK "/aether/LIBCHK.BIN"         /* check_cursor: where the next start-up goes on */
#define LATE_SUBFOLDERS 8u                          /* the buckets' subfolders a late start-up lists */
#define CUES_CAP  4096u
#define s_names   ((char *)(STAGE + NAMES_OFF))     /* changed_row's names */
#define NAMES_CAP (STRINGS_OFF - NAMES_OFF)

typedef struct { const char *name; uint16_t len, row; } child;   /* a name in the folder of an index row */

typedef struct {
    const om_libidx *index;
    const uint8_t *keep;                            /* lu_check_rows's */
    uint32_t n_children;
    child *children;
    uint16_t *order, *sort_tmp;                     /* the children by row and name */
    uint16_t *first_child;                          /* row f's: order[first_child[f]] to order[first_child[f + 1]] */
    uint8_t *seen;                                  /* by order: the child is still on the card */
    uint8_t *listed;                                /* by row: LISTED_* */
    char *cues;                                     /* CUES_CAP: the names the folder's .cue files hold */
    om_listing *listing;
} row_check;

enum { NOT_LISTED, LISTED, LISTED_SUBFOLDER };

typedef struct {
    changed_row *change;
    const char *folder;
    uint32_t row, depth, dirs, images, cues_used;
    int cues_read, names_fit;
} comparison;

typedef struct { uint32_t row, subfolder; } check_cursor;   /* both from 0, for row 1 */

const char *g_changed[ROWS_MAX], *g_gone[ROWS_MAX];
uint32_t g_n_changed, g_n_gone;
changed_row g_changes[ROWS_MAX];
static uint32_t s_names_used;

#ifdef __sh__
#define LU_BUDGET_NTSC (30u + 240u - 90u)
#define LU_BUDGET_PAL  (30u + 200u - 75u)
static uint32_t s_deadline;
static void clock_start(void)
{
    s_deadline = om_boot_timing_get()->start_vbl + (om_tv_is_pal() ? LU_BUDGET_PAL : LU_BUDGET_NTSC);
}
static int clock_late(void) { return (int32_t)(om_v2_vblanks() - s_deadline) >= 0; }
#else
uint32_t (*om_lu_now)(void);               /* tests: a clock and its deadline (no clock: no limit) */
uint32_t om_lu_deadline;
static void clock_start(void) { }
static int clock_late(void) { return om_lu_now && (int32_t)(om_lu_now() - om_lu_deadline) >= 0; }
#endif

int lu_is_under(const char *path, const char *dir)
{
    size_t n = strlen(dir);
    return !strncmp(path, dir, n) && (!path[n] || path[n] == '/');
}

static int has_extension(const char *name, const char *ext)
{
    size_t len = strlen(name);
    return len >= 4 && same_ignoring_case(name + len - 4, ext);
}

static int is_image_name(const char *name) { return has_extension(name, ".cue") || has_extension(name, ".iso"); }

static int compare_names(const char *a, uint32_t a_len, const char *b, uint32_t b_len)
{
    int d = memcmp(a, b, a_len < b_len ? a_len : b_len);
    if (d) return d;
    return a_len == b_len ? 0 : a_len < b_len ? -1 : 1;
}

static int by_row_and_name(const void *ctx, uint16_t a, uint16_t b)
{
    const child *x = (const child *)ctx + a, *y = (const child *)ctx + b;
    if (x->row != y->row) return x->row < y->row ? -1 : 1;
    return compare_names(x->name, x->len, y->name, y->len);
}

static int add_name(char kind, const char *name, size_t len)
{
    if (s_names_used + len + 2 > NAMES_CAP) return 0;
    s_names[s_names_used++] = kind;
    memcpy(s_names + s_names_used, name, len);
    s_names[s_names_used + len] = 0;
    s_names_used += (uint32_t)len + 1;
    return 1;
}

static const child *child_at(const row_check *check, uint32_t at) { return &check->children[check->order[at]]; }

static int mark_seen(row_check *check, uint32_t row, const char *name, uint32_t len)
{   /* 0: the index does not have this name in the row */
    uint32_t from = check->first_child[row], end = check->first_child[row + 1], to = end, first;
    while (from < to) {
        uint32_t mid = (from + to) / 2;
        const child *c = child_at(check, mid);
        if (compare_names(c->name, c->len, name, len) < 0) from = mid + 1; else to = mid;
    }
    for (first = from; from < end; from++) {
        const child *c = child_at(check, from);
        if (compare_names(c->name, c->len, name, len)) break;
        check->seen[from] = 1;
    }
    return from > first;
}

static void read_cues(row_check *check, comparison *compare)
{
    const om_scan_fs *card = om_satfs();
    uint32_t i;
    char path[260];
    compare->cues_read = 1;
    for (i = 0; i < check->listing->n; i++) {
        const char *name = om_listing_name(check->listing, i), *end;
        int n;
        if (om_listing_isdir(check->listing, i) || !has_extension(name, ".cue")) continue;
        if (strlen(compare->folder) + 1 + strlen(name) > 255 || compare->cues_used + 260 > CUES_CAP) continue;
        strcpy(path, compare->folder);
        strcat(path, "/");
        strcat(path, name);
        end = check->cues + compare->cues_used;
        n = card->cue_files(card->ctx, path, check->cues + compare->cues_used, CUES_CAP - compare->cues_used);
        while (n-- > 0) end += strlen(end) + 1;
        compare->cues_used = (uint32_t)(end - check->cues);
    }
}

static int is_cue_data(row_check *check, comparison *compare, const char *name)
{   /* an image a .cue of this folder names is its data, no game */
    const char *data;
    if (!compare->cues_read) read_cues(check, compare);
    for (data = check->cues; data < check->cues + compare->cues_used; data += strlen(data) + 1)
        if (same_ignoring_case(data, name)) return 1;
    return 0;
}

static void compare_name(row_check *check, comparison *compare, const char *name, int dir)
{
    uint32_t len = (uint32_t)strlen(name);
    if (!dir && !strcmp(name, "BOX.TGA")) compare->change->has_box = 1;
    if (om_is_hidden_name(name, 0) || (!dir && !is_image_name(name))) return;
    if (!mark_seen(check, compare->row, name, len)) {
        if (dir ? compare->depth >= OM_SCAN_MAXDEPTH : is_cue_data(check, compare, name)) return;   /* never scanned */
        if (!dir && has_extension(name, ".cue")) compare->change->full = 1;
        compare->names_fit &= add_name(dir ? 'd' : 'f', name, len);
        compare->change->n_added++;
    }
    if (dir) compare->dirs++; else compare->images++;
}

static void note_removed(const row_check *check, comparison *compare)
{
    uint32_t i;
    for (i = check->first_child[compare->row]; i < check->first_child[compare->row + 1]; i++) {
        if (check->seen[i]) continue;
        compare->names_fit &= add_name('-', child_at(check, i)->name, child_at(check, i)->len);
        compare->change->n_removed++;
    }
}

static int row_changed(row_check *check, uint32_t row, changed_row *change)
{   /* the row's listing against its children in the index; change is filled even when 0 is returned */
    comparison compare = { .change = change, .folder = lu_row_path(check->index, row), .row = row, .depth = 1,
                           .names_fit = 1 };
    uint32_t names_were = s_names_used, first = check->first_child[row], i;
    const char *p;
    for (p = compare.folder; *p; p++) compare.depth += *p == '/';
    memset(check->seen + first, 0, check->first_child[row + 1] - first);
    memset(change, 0, sizeof *change);
    change->added = s_names + s_names_used;
    for (i = 0; i < check->listing->n; i++)
        compare_name(check, &compare, om_listing_name(check->listing, i), om_listing_isdir(check->listing, i));
    change->removed = s_names + s_names_used;
    note_removed(check, &compare);
    if (!change->n_added && !change->n_removed) { s_names_used = names_were; return 0; }
    if (!compare.names_fit || (!compare.dirs && compare.images <= 1)) change->full = 1;
    return 1;
}

static void check_row(row_check *check, uint32_t row)
{
    const char *path = lu_row_path(check->index, row);
    int rc;
    om_yield();                                     /* a frame between path commands (the loading screen) */
    rc = om_satfs()->list(om_satfs()->ctx, path, check->listing);
    om_lu_last.checked++;
    if (rc == OM_SD_NOFILE || rc == om_sd_err(-5)) { g_gone[g_n_gone++] = path; return; }   /* -5: FR_NO_PATH */
    if (rc || check->listing->overflow) return;     /* cannot tell this time */
    om_listing_sort(check->listing);                /* om_listing_name reads the sorted order */
    if (row_changed(check, row, &g_changes[g_n_changed])) g_changed[g_n_changed++] = path;
}

static int lay_out(row_check *check, const lu_run *run, const uint8_t *keep)
{   /* the tables in the work area's pool; 0: no room (an index this large has a full pool) */
    uint32_t rows = run->card->lib.nfolders, all = run->card->lib.count + rows;
    uint8_t *pool = (uint8_t *)run->bufs->work->pool, *p = pool;
    memset(check, 0, sizeof *check);
    check->index = &run->card->lib;
    check->keep = keep;
    check->listing = &run->bufs->work->b;
    check->children = (child *)(void *)p;           p += (uint32_t)sizeof *check->children * all;
    check->order = (uint16_t *)(void *)p;           p += 2 * all;
    check->sort_tmp = (uint16_t *)(void *)p;        p += 2 * all;
    check->first_child = (uint16_t *)(void *)p;     p += 2 * (rows + 1);
    check->seen = p;                                p += all;
    check->listed = p;                              p += rows;
    check->cues = (char *)p;
    return p + CUES_CAP <= pool + sizeof run->bufs->work->pool;
}

static void add_child(row_check *check, uint32_t row, const char *path)
{   /* path is in row's folder or deeper: the first name after the folder */
    const char *name = row ? path + strlen(lu_row_path(check->index, row)) + 1 : path, *slash = strchr(name, '/');
    child *c = &check->children[check->n_children];
    c->name = name;
    c->len = (uint16_t)(slash ? (size_t)(slash - name) : strlen(name));
    c->row = (uint16_t)row;
    check->order[check->n_children] = (uint16_t)check->n_children;
    check->n_children++;
}

static void gather_children(row_check *check)
{
    const om_libidx *index = check->index;
    uint32_t i, at = 0;
    for (i = 0; i < index->count; i++)
        if (check->keep[i] && lu_entry_row(index, i) < index->nfolders)
            add_child(check, lu_entry_row(index, i), lu_path(index, i));
    for (i = 1; i < index->nfolders; i++)
        if (check->keep[index->count + i] && lu_row_parent(index, i) < index->nfolders)
            add_child(check, lu_row_parent(index, i), lu_row_path(index, i));
    om_msort(check->order, check->n_children, check->sort_tmp, by_row_and_name, check->children);
    for (i = 0; i <= index->nfolders; i++) {
        while (at < check->n_children && child_at(check, at)->row < i) at++;
        check->first_child[i] = (uint16_t)at;
    }
}

static int is_due(const row_check *check, uint32_t row)
{
    if (g_n_changed >= ROWS_MAX || g_n_gone >= ROWS_MAX) return 0;
    return !check->listed[row] && check->keep[check->index->count + row];
}

static void check_buckets(row_check *check)
{   /* the online buckets, late or not: Aether Online needs their new discs */
    uint32_t row;
    for (row = 1; row < check->index->nfolders; row++) {
        int k;
        for (k = 0; k < OM_BK_COUNT && strcmp(lu_row_path(check->index, row), om_bk_name(k)); k++) ;
        if (k == OM_BK_COUNT || !is_due(check, row)) continue;
        check->listed[row] = LISTED;
        check_row(check, row);
    }
}

static void check_subfolders(row_check *check, check_cursor *cursor)
{   /* the buckets' direct subfolders; the next late start-up goes on where a late one stopped */
    uint32_t rows = check->index->nfolders, start = cursor->subfolder % (rows - 1), n_late = 0, i;
    for (i = 0; i < rows - 1; i++) {
        uint32_t row = 1 + (start + i) % (rows - 1), parent = lu_row_parent(check->index, row);
        if (parent >= rows || check->listed[parent] != LISTED || !is_due(check, row)) continue;
        if (clock_late() && n_late++ == LATE_SUBFOLDERS) { cursor->subfolder = row - 1; return; }
        check->listed[row] = LISTED_SUBFOLDER;
        check_row(check, row);
    }
}

static void check_in_turn(row_check *check, check_cursor *cursor)
{   /* every other row, at least one */
    uint32_t rows = check->index->nfolders, start = cursor->row, done = 0, i;
    for (i = 0; i < rows - 1; i++) {
        uint32_t row = 1 + (start + i) % (rows - 1);
        if (!is_due(check, row)) continue;
        if (done && clock_late()) { om_lu_last.cut = 1; return; }
        check->listed[row] = LISTED;
        cursor->row = row % (rows - 1);
        check_row(check, row);
        done++;
    }
}

static void read_cursor(check_cursor *cursor, uint32_t rows)
{   /* 4 B from an older menu: no subfolder; om_sd_read_all wants more room than the file has */
    uint32_t file[3] = { 0, 0, 0 }, len;
    int read = om_sd_read_all(OM_PATH_LIBCHK, file, sizeof file, &len) == 0 && len >= 4;
    cursor->row = read ? file[0] % (rows - 1) : 0;
    cursor->subfolder = file[1];
}

void lu_check_rows(const lu_run *run, const uint8_t *keep)
{
    uint32_t rows = run->card->lib.nfolders;
    row_check check;
    check_cursor cursor;
    g_n_changed = g_n_gone = 0;
    s_names_used = 0;
    clock_start();
    if (rows < 2 || !lay_out(&check, run, keep)) return;
    gather_children(&check);
    read_cursor(&cursor, rows);
    memset(check.listed, NOT_LISTED, rows);
    check_buckets(&check);
    check_subfolders(&check, &cursor);
    check_in_turn(&check, &cursor);
    if (om_lu_last.cut) {
        om_lu_last.next = cursor.row;
        om_sd_write_buf(OM_PATH_LIBCHK, &cursor, sizeof cursor);
    }
    om_lu_last.changed = g_n_changed;
    om_lu_last.gone = g_n_gone;
}

static int is_removed(const changed_row *change, const char *inside)
{   /* inside: a path from the row's folder on */
    const char *slash = strchr(inside, '/'), *removed = change->removed;
    size_t len = slash ? (size_t)(slash - inside) : strlen(inside);
    uint32_t i;
    for (i = 0; i < change->n_removed; i++, removed += strlen(removed) + 1)
        if (strlen(removed + 1) == len && !memcmp(removed + 1, inside, len)) return 1;
    return 0;
}

int lu_is_dropped(const char *path)
{
    uint32_t i;
    for (i = 0; i < g_n_gone; i++) if (lu_is_under(path, g_gone[i])) return 1;
    for (i = 0; i < g_n_changed; i++) {
        size_t row_len = strlen(g_changed[i]);
        if (!lu_is_under(path, g_changed[i])) continue;
        if (g_changes[i].full) return 1;
        if (path[row_len] && is_removed(&g_changes[i], path + row_len + 1)) return 1;   /* the row itself stays */
    }
    return 0;
}
